"""通用分析明细表格：列定义 + 数据，供各分析 Tab 复用。

与原始日志表格不同，这是「完整结果」表格——分析结果的明细行数有限
（几百到几千），一次加载进 QStandardItemModel 即可，无需虚拟滚动。

长内容展示策略：
  * 悬停单元格显示完整内容 tooltip（超长文本不截断信息）
  * 双击行弹出详情对话框，展示该行所有列的完整内容（可滚动、可复制）
  * 列宽可手动拖动（Interactive）
"""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QTabWidget,
    QTableView,
    QVBoxLayout,
)


def section_label(text: str) -> QLabel:
    """美化的小节标题（带图标前缀，用于各分析 Tab 的分段标题）。"""
    lbl = QLabel(text)
    lbl.setStyleSheet(
        "font-weight:600; font-size:13px; color:#2b3a55;"
        "border-left:3px solid #4c72b0; padding-left:6px; margin-top:4px;"
    )
    return lbl


class DetailTableView(QTableView):
    """结果表格。构造时传入列定义与数据。"""

    def __init__(self, columns: list[tuple[str, str, int]], parent=None):
        """columns: (key, title, width)。key 为数据 dict 的字段名。"""
        super().__init__(parent)
        self._columns = columns
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setAlternatingRowColors(True)
        self.verticalHeader().setVisible(False)

        self._model = QStandardItemModel(self)
        self._model.setHorizontalHeaderLabels([c[1] for c in columns])
        self.setModel(self._model)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.horizontalHeader().setStretchLastSection(True)
        for i, (_k, _t, w) in enumerate(columns):
            self.setColumnWidth(i, w)

        # 双击行 → 完整内容详情对话框
        self.doubleClicked.connect(self._on_double_click)

    def set_data(self, rows: list[dict[str, Any]]) -> None:
        self._model.setRowCount(0)
        self._model.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, (key, _t, _w) in enumerate(self._columns):
                value = row.get(key, "")
                if value is None:
                    value = ""
                item = QStandardItem(str(value))
                item.setToolTip(str(value))  # 悬停显示完整内容
                if key in ("latency", "row_count", "calls", "total_rows", "avg_latency", "max_latency", "threshold", "n"):
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self._model.setItem(r, c, item)
        # 简单着色：ERROR 行红字
        for r, row in enumerate(rows):
            level = row.get("level", "")
            if level == "ERROR":
                for c in range(len(self._columns)):
                    it = self._model.item(r, c)
                    if it:
                        it.setForeground(QColor("#c62828"))

    def clear(self) -> None:
        self._model.setRowCount(0)

    # ------------------------------------------------------------------

    def _on_double_click(self, index) -> None:
        row = index.row()
        if row < 0 or row >= self._model.rowCount():
            return
        data: dict[str, str] = {}
        for c, (key, title, _w) in enumerate(self._columns):
            item = self._model.item(row, c)
            data[title] = item.text() if item else ""
        _DetailDialog(self, data).exec()


class _DetailDialog(QDialog):
    """显示一行所有列完整内容的对话框。

    布局：短字段用紧凑网格展示在顶部；长字段（SQL/错误/堆栈）各自占一个
    Tab，独占最大空间，可滚动、可复制。
    """

    #: 超过该长度的字段进入 Tab 页（长内容），其余走紧凑网格
    _LONG_THRESHOLD = 120

    def __init__(self, parent, data: dict[str, str]):
        super().__init__(parent)
        self.setWindowTitle("明细详情")
        self.resize(900, 680)
        self.setMinimumSize(700, 500)

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        # ---- 顶部：短字段紧凑网格 ----
        short = {k: v for k, v in data.items() if len(v) <= self._LONG_THRESHOLD}
        long = {k: v for k, v in data.items() if len(v) > self._LONG_THRESHOLD}

        if short:
            grid = QGridLayout()
            grid.setHorizontalSpacing(12)
            grid.setVerticalSpacing(4)
            row = 0
            col = 0
            for title, value in short.items():
                # 每个字段：左侧标题（右对齐小字），右侧值
                lbl_title = QLabel(title + "：")
                lbl_title.setStyleSheet("color:#6b7078; font-size:11px;")
                lbl_title.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
                lbl_val = QLabel(value)
                lbl_val.setTextInteractionFlags(Qt.TextSelectableByMouse)
                lbl_val.setWordWrap(True)
                grid.addWidget(lbl_title, row, col * 2)
                grid.addWidget(lbl_val, row, col * 2 + 1)
                col += 1
                if col >= 2:  # 每行两个字段
                    col = 0
                    row += 1
            grid.setColumnStretch(1, 1)
            grid.setColumnStretch(3, 1)
            root.addLayout(grid)

        # ---- 长内容：每个字段一个 Tab，独占空间 ----
        if long:
            tabs = QTabWidget()
            tabs.setDocumentMode(True)
            for title, value in long.items():
                txt = QPlainTextEdit()
                txt.setPlainText(value)
                txt.setReadOnly(True)
                txt.setLineWrapMode(QPlainTextEdit.WidgetWidth)
                tabs.addTab(txt, title)
            root.addWidget(tabs, 1)  # stretch: 长内容占满剩余空间

        # ---- 底部按钮 ----
        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        btn_close = QPushButton("关闭")
        btn_close.setMinimumWidth(80)
        btn_close.clicked.connect(self.accept)
        btn_row.addWidget(btn_close)
        root.addLayout(btn_row)
