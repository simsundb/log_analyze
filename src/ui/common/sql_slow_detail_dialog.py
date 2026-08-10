"""慢 SQL 明细对话框：带「带参数 SQL」Tab 的 SQL 详情查看。

慢 SQL 排行表里的 SQL 是归一化 SQL（字面量被 ? 占位符替换，同一 SQL 的
不同参数变体聚合为一组）。本对话框展示该行的完整信息，并新增一个
「带参数 SQL」Tab：把日志里记录的具体参数逐个回填进 ? 占位符，生成
可直接阅读的完整 SQL，方便人工核对实际执行的语句。

布局约束（长文本防撑爆窗口）：
  * 所有提示标签 wordWrap，禁止无换行超长标签把布局宽度顶到上万像素；
  * SQL / 参数等长文本一律放进可滚动只读文本框，内部自带滚动条；
  * 对话框最大尺寸钳制到屏幕可用区域，横向绝不超出屏幕。
"""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ...analysis.hycommon.sql_perf import sql_with_params


def _mono_text() -> QPlainTextEdit:
    """等宽字体的只读文本框（长文本内部滚动，不撑爆窗口）。"""
    txt = QPlainTextEdit()
    txt.setReadOnly(True)
    txt.setLineWrapMode(QPlainTextEdit.WidgetWidth)
    txt.setFont(QFont("Menlo, Consolas, monospace"))
    return txt


def _hint(text: str) -> QLabel:
    """灰色小字提示（必须 wordWrap，否则超长内容会把窗口宽度顶爆）。"""
    lbl = QLabel(text)
    lbl.setWordWrap(True)
    lbl.setStyleSheet("color:#6b7078; font-size:11px;")
    return lbl


def _field_name(text: str) -> QLabel:
    """汇总页网格里的字段名（浅灰小字）。"""
    lbl = QLabel(text)
    lbl.setStyleSheet("color:#6b7078; font-size:12px;")
    return lbl


def _section_title(text: str) -> QLabel:
    """分节标题（深色加粗，防超长自动换行）。"""
    lbl = QLabel(f"<b>{text}</b>")
    lbl.setWordWrap(True)
    lbl.setStyleSheet("color:#2b3a55; font-size:12px;")
    return lbl


def _scrollable(widget: QWidget) -> QScrollArea:
    """把内容包进垂直滚动区（内容超出视口时出现滚动条）。"""
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QScrollArea.NoFrame)
    area.setWidget(widget)
    return area


def _truncate(value: Any, n: int = 80) -> str:
    value = str(value)
    if len(value) <= n:
        return value
    return value[:n] + "…"


class SqlSlowDetailDialog(QDialog):
    """慢 SQL 排行双击明细对话框。

    布局：
      * 「SQL 语句」Tab：归一化 SQL（? 占位符版本，与原有明细一致）。
      * 「带参数 SQL」Tab：把 sample_params 回填进 SQL 的具体参数版本 + 参数原文。
      * 「汇总」Tab：该行其余字段（耗时/调用次数/参数等），长参数可滚动。
    """

    def __init__(self, parent, row: dict[str, Any]):
        super().__init__(parent)
        self.setWindowTitle("慢 SQL 明细")
        self.resize(760, 540)
        # 窗口宽度钳制到屏幕可用区域：长文本由 Tab 内部滚动，而不是撑爆窗口
        screen = self.screen()
        if screen is not None:
            avail = screen.availableGeometry()
            self.setMaximumSize(avail.width(), avail.height())

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 10)
        root.setSpacing(6)

        # 顶部：关键指标一行
        self._summary = QLabel()
        self._summary.setWordWrap(True)
        self._summary.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self._summary.setText(self._build_summary_text(row))
        root.addWidget(self._summary)

        tabs = QTabWidget()
        tabs.addTab(self._build_sql_tab(row), "SQL 语句")
        tabs.addTab(self._build_param_sql_tab(row), "带参数 SQL")
        tabs.addTab(self._build_fields_tab(row), "汇总")
        root.addWidget(tabs, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        btn_close = QPushButton("关闭")
        btn_close.setMinimumWidth(72)
        btn_close.clicked.connect(self.accept)
        btn_row.addWidget(btn_close)
        root.addLayout(btn_row)

    # ------------------------------------------------------------------

    def _build_summary_text(self, row: dict[str, Any]) -> str:
        parts = []
        for key, label in (
            ("max_latency", "最大耗时"),
            ("avg_latency", "平均耗时"),
            ("calls", "调用次数"),
            ("max_rows", "最大行数"),
            ("avg_rows", "平均行数"),
        ):
            v = row.get(key)
            if v is not None and v != "":
                parts.append(f"{label}: {v}")
        if row.get("max_rows_params"):
            # 长参数只截取预览，完整内容在「汇总」Tab 可滚动查看
            parts.append(f"最大行数参数: {_truncate(row['max_rows_params'])}")
        return " · ".join(parts)

    def _build_sql_tab(self, row: dict[str, Any]) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(6)
        lay.addWidget(_hint("归一化 SQL（? 为参数占位符，同一 SQL 不同参数聚合为一组）"))
        txt = _mono_text()
        txt.setPlainText(row.get("sql", "") or "")
        lay.addWidget(txt, 1)
        return page

    def _build_param_sql_tab(self, row: dict[str, Any]) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(6)

        # 优先用 sample（日志里的原始 SQL，字面量如 1=1 / '%' 已在文中，? 只对应
        # 真实绑定参数，个数与 sample_params 一致）；缺失时退化为归一化 sql。
        # 归一化 sql 把所有字面量都换成 ?，? 数多于参数数，回填后必然残留占位符，
        # 仅作兜底。
        sql = row.get("sql") or ""
        raw = (row.get("sample") or "").strip()
        src = raw if raw.count("?") else sql
        params = row.get("sample_params", "") or ""
        filled = sql_with_params(src, params)

        lay.addWidget(_hint(
            "把日志记录的具体参数回填进 ? 占位符后的完整 SQL"
            "（参数与占位符数量不一致时，剩余的 ? 保持原样）"
        ))
        sql_box = _mono_text()
        sql_box.setPlainText(filled)
        lay.addWidget(sql_box, 3)

        if params:
            lay.addWidget(_section_title(f"参数（{len(_param_tokens(params))} 个）"))
            param_box = _mono_text()
            param_box.setPlainText(params)
            param_box.setMinimumHeight(80)
            lay.addWidget(param_box, 2)
        return page

    def _build_fields_tab(self, row: dict[str, Any]) -> QWidget:
        """汇总页：标量字段两列网格 + 长参数可滚动文本框，整体可滚动。"""
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(8)

        scalars = [
            ("最大耗时(ms)", row.get("max_latency", "")),
            ("平均耗时(ms)", row.get("avg_latency", "")),
            ("调用次数", row.get("calls", "")),
            ("最大返回行数", row.get("max_rows", "")),
            ("平均返回行数", row.get("avg_rows", "")),
            ("总返回行数", row.get("total_rows", "")),
            ("参数数量", row.get("param_count", "")),
        ]
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)
        for i, (name, value) in enumerate(scalars):
            grid.addWidget(_field_name(name), i, 0, Qt.AlignRight | Qt.AlignVCenter)
            val_lbl = QLabel(str(value))
            val_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
            val_lbl.setWordWrap(True)
            grid.addWidget(val_lbl, i, 1)
        grid.setColumnStretch(0, 0)
        grid.setColumnStretch(1, 1)
        lay.addLayout(grid)

        # 长参数值：放进可滚动文本框，避免把窗口撑高/撑宽
        for title, key in (("最大行数参数", "max_rows_params"),
                           ("参数样本", "sample_params")):
            value = str(row.get(key, "") or "")
            if not value:
                continue
            lay.addWidget(_section_title(title))
            box = _mono_text()
            box.setPlainText(value)
            box.setMinimumHeight(90)
            lay.addWidget(box)

        lay.addStretch(1)
        return _scrollable(page)


def _param_tokens(params: str) -> list[str]:
    return [p for p in params.split() if p.strip()]
