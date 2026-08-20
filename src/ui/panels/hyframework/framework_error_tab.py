"""HyFramework 错误分析 Tab —— 浓缩错误块模型。

解析期已把错误过滤/归一化/分类入库, 这里直接展示各维度聚合:
  * 错误种类(异常链 + 归一化根因) —— 主视图, 点种类看该类错误块, 点错误块
    看公司调用链(入口→根因)/触发SQL/Caused by 链
  * 接口 / SQL / 数据库 / Java文件 四个聚合维度
页面右上角「导出HTML报告 / 导出Excel报告」把当前分析结果导出(文件名取
部署名, 方便直接发给开发人员)。
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ....analysis.hyframework import HyFrameworkAnalyzers
from ...common.detail_table_view import DetailTableView, section_label
from ...common.stats_cards import StatsCards


class FrameworkErrorTab(QWidget):
    def __init__(self, analyzers: HyFrameworkAnalyzers, parent=None):
        super().__init__(parent)
        self.analyzers = analyzers
        self._current_kind: tuple[str, str] | None = None

        # ---------- 顶部: 导出 + 统计卡片 ----------
        self.cards = StatsCards([
            ("错误总数", "-"),
            ("涉及服务", "-"),
            ("涉及Java文件", "-"),
            ("数据库错误", "-"),
        ])

        btn_html = QPushButton("导出HTML报告")
        btn_html.setMinimumHeight(30)
        btn_html.clicked.connect(lambda: self._export("html"))
        btn_excel = QPushButton("导出Excel报告")
        btn_excel.setMinimumHeight(30)
        btn_excel.clicked.connect(lambda: self._export("xlsx"))
        top_row = QHBoxLayout()
        top_row.addWidget(self.cards, 1)
        top_row.addWidget(btn_html)
        top_row.addWidget(btn_excel)

        # ---------- 错误种类主视图 ----------
        self._kind_table = DetailTableView([
            ("count", "次数", 70),
            ("exc_chain", "异常链", 200),
            ("root", "根因（归一化）", 320),
            ("entry_point", "入口方法", 240),
            ("sample_ts", "最近时间", 140),
        ])
        self._kind_table.clicked.connect(self._on_kind_clicked)

        self._block_table = DetailTableView([
            ("ts", "时间", 150),
            ("deployment", "部署", 130),
            ("url_norm", "接口", 220),
            ("exc_chain", "异常链", 180),
            ("root_cause_raw", "根因", 300),
            ("entry_point", "入口", 200),
        ])
        self._block_table.clicked.connect(self._on_block_clicked)

        self._detail_text = QPlainTextEdit()
        self._detail_text.setReadOnly(True)
        self._detail_text.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        from PySide6.QtGui import QFont

        self._detail_text.setFont(QFont("Menlo, Consolas, monospace"))

        detail_split = QSplitter(Qt.Horizontal)
        detail_split.addWidget(self._block_table)
        detail_split.addWidget(self._detail_text)
        detail_split.setStretchFactor(0, 3)
        detail_split.setStretchFactor(1, 2)

        kind_split = QSplitter(Qt.Vertical)
        kind_split.addWidget(section_label("🔍 错误种类（点一行 → 该类的一条代表错误）"))
        kind_split.addWidget(self._kind_table)
        kind_split.addWidget(section_label("📋 该类错误代表样例（仅保留最近一条，右侧为调用链详情）"))
        kind_split.addWidget(detail_split)
        kind_split.setStretchFactor(1, 2)
        kind_split.setStretchFactor(3, 3)

        # ---------- 各维度聚合 ----------
        self._url_table = DetailTableView([
            ("n", "次数", 70),
            ("service", "服务", 140),
            ("url", "接口", 400),
            ("methods", "方法数", 70),
        ])
        self._url_table.clicked.connect(
            lambda idx: self._dim_click(idx, "url", "url"))
        self._sql_table = DetailTableView([
            ("n", "次数", 70),
            ("methods", "方法数", 70),
            ("sql", "SQL（归一化）", 600),
        ])
        self._sql_table.clicked.connect(
            lambda idx: self._dim_click(idx, "sql", "sql"))
        self._db_table = DetailTableView([
            ("n", "次数", 70),
            ("db_err_type", "错误性质", 140),
            ("db_table", "示例表", 200),
            ("methods", "方法数", 70),
        ])
        self._db_table.clicked.connect(
            lambda idx: self._dim_click(idx, "db_err_type", "db"))
        self._file_table = DetailTableView([
            ("n", "错误块数", 80),
            ("file", "Java 文件", 360),
            ("methods", "方法数", 70),
            ("occurrences", "帧出现次数", 90),
        ])
        self._file_table.clicked.connect(
            lambda idx: self._dim_click(idx, "file", "file"))

        self._tabs = QTabWidget()
        self._tabs.addTab(kind_split, "错误种类")
        self._tabs.addTab(self._url_table, "接口")
        self._tabs.addTab(self._sql_table, "SQL")
        self._tabs.addTab(self._db_table, "数据库")
        self._tabs.addTab(self._file_table, "Java文件")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(8)
        lay.addLayout(top_row)
        lay.addWidget(self._tabs, 1)

        self.refresh()

    # ------------------------------------------------------------------
    # 数据装载

    def refresh(self) -> None:
        err = self.analyzers.error
        s = err.summary()
        self.cards.set_value(0, f"{s['total']:,}")
        self.cards.set_value(1, f"{s['services']:,}")
        self.cards.set_value(2, f"{s['java_files']:,}")
        self.cards.set_value(3, f"{s['db_errors']:,}")

        kinds = err.by_kind(limit=100)
        self._kind_table._current_rows = list(kinds)
        self._kind_table.set_data(kinds)

        self._load_dim("url")
        self._load_dim("sql")
        self._load_dim("db")
        self._load_dim("file")

        if kinds and self._current_kind:
            self._load_blocks(self._current_kind)
        else:
            self._block_table.clear()
            self._detail_text.clear()

    def _load_blocks(self, kind: tuple[str, str]) -> None:
        """点错误种类 → 只保留一条代表错误(最近一次), 并直接渲染调用链。"""
        self._current_kind = kind
        rows = self.analyzers.error.details_for_kind(
            kind[0], kind[1], limit=1
        )
        self._block_table._current_rows = list(rows)
        self._block_table.set_data(rows)
        if rows:
            det = self.analyzers.error.block_detail(rows[0]["id"])
            if det:
                self._detail_text.setPlainText(self._render_detail(det))
            else:
                self._detail_text.clear()
        else:
            self._detail_text.clear()

    def _load_dim(self, dim: str) -> None:
        err = self.analyzers.error
        if dim == "url":
            rows = err.by_interface(limit=200)
            self._url_table._current_rows = list(rows)
            self._url_table.set_data(rows)
        elif dim == "sql":
            rows = err.by_sql(limit=200)
            self._sql_table._current_rows = list(rows)
            self._sql_table.set_data(rows)
        elif dim == "db":
            rows = err.by_db(limit=100)
            self._db_table._current_rows = list(rows)
            self._db_table.set_data(rows)
        elif dim == "file":
            rows = err.by_java_file(limit=200)
            self._file_table._current_rows = list(rows)
            self._file_table.set_data(rows)

    # ------------------------------------------------------------------
    # 交互

    def _on_kind_clicked(self, index) -> None:
        row = self._kind_table.source_row_for(index)
        rows = getattr(self._kind_table, "_current_rows", [])
        if row < len(rows):
            k = rows[row]
            self._load_blocks((k["exc_chain"], k["root"]))

    def _on_block_clicked(self, index) -> None:
        row = self._block_table.source_row_for(index)
        rows = getattr(self._block_table, "_current_rows", [])
        if row < len(rows):
            det = self.analyzers.error.block_detail(rows[row]["id"])
            if det:
                self._detail_text.setPlainText(self._render_detail(det))

    def _dim_click(self, index, key: str, dim: str) -> None:
        """点聚合维度的一行 → 切回「错误种类」页并加载一条代表错误。"""
        tables = {
            "url": self._url_table,
            "sql": self._sql_table,
            "db": self._db_table,
            "file": self._file_table,
        }
        table = tables[dim]
        row = table.source_row_for(index)
        rows = getattr(table, "_current_rows", [])
        if row >= len(rows):
            return
        value = rows[row][key]
        err = self.analyzers.error
        if dim == "url":
            blk = err.details_for_url(value, limit=1)
        elif dim == "sql":
            blk = err.details_for_sql(value, limit=1)
        elif dim == "db":
            blk = err.details_for_db(value, limit=1)
        else:
            blk = err.details_for_file(value, limit=1)
        self._block_table._current_rows = list(blk)
        self._block_table.set_data(blk)
        if blk:
            det = err.block_detail(blk[0]["id"])
            if det:
                self._detail_text.setPlainText(self._render_detail(det))
        self._current_kind = None
        for i in range(self._tabs.count()):
            if self._tabs.tabText(i) == "错误种类":
                self._tabs.setCurrentIndex(i)
                break

    @staticmethod
    def _render_detail(det: dict) -> str:
        frames = det.get("frames") or []
        top = det.get("top_frame_count") or 0
        chain = list(reversed(frames[:top])) + frames[top:]

        lines = [
            f"时间: {det.get('ts') or ''}   线程: {det.get('thread') or ''}"
            f"   部署: {det.get('deployment') or '-'}",
            f"接口: {det.get('url_norm') or '-'}",
            f"异常链: {det.get('exc_chain') or '-'}",
            f"入口: {det.get('entry_point') or '-'}",
            f"数据库: {det.get('db_err_type') or '-'}"
            + (f" 表: {det.get('db_table')}" if det.get("db_table") else ""),
            "",
            f"根因: {det.get('root_cause_raw') or '-'}",
        ]

        if chain:
            lines.append("")
            lines.append("公司调用链（入口 → 根因）:")
            n = len(chain)
            for i, f in enumerate(chain):
                short = (f.get("cls") or "").split(".")[-1] or "?"
                loc = f"{f.get('file')}:{f.get('line')}" if f.get("line") else f.get("file")
                mark = "   ← 入口" if i == 0 else ("   ← 根因" if i == n - 1 else "")
                lines.append(f"  {i + 1:>2}. {short}.{f.get('method')}({loc}){mark}")

        if det.get("trigger_sql_raw"):
            lines.append("")
            lines.append("触发 SQL:")
            lines.append(det["trigger_sql_raw"])

        caused = det.get("caused_by") or []
        if caused:
            lines.append("")
            lines.append("Caused by 链:")
            for i, c in enumerate(caused):
                lines.append(f"  [{i + 1}] {c}")

        return "\n".join(lines)

    # ------------------------------------------------------------------
    # 导出

    def _export(self, fmt: str) -> None:
        from PySide6.QtWidgets import QApplication, QMessageBox

        from ....export.report_bundle import (
            export_scope_excel,
            export_scope_html,
            scope_report_name,
        )

        err = self.analyzers.error
        engine = err._engine
        file_ids = err._file_ids
        default = scope_report_name(engine, file_ids) + ("." + fmt)
        if fmt == "html":
            dest, _ = QFileDialog.getSaveFileName(
                self, "导出错误分析HTML", default, "HTML 报告 (*.html)"
            )
        else:
            dest, _ = QFileDialog.getSaveFileName(
                self, "导出错误分析Excel", default, "Excel 文件 (*.xlsx)"
            )
        if not dest:
            return
        if not dest.endswith("." + fmt):
            dest += "." + fmt
        fn = (
            (lambda: export_scope_html(engine, dest, file_ids))
            if fmt == "html"
            else (lambda: export_scope_excel(engine, dest, file_ids))
        )
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            fn()
        except Exception as exc:  # pragma: no cover - 防御
            QMessageBox.critical(self, "导出失败", str(exc))
            QApplication.restoreOverrideCursor()
            return
        QApplication.restoreOverrideCursor()
        QMessageBox.information(self, "导出完成", f"已导出：{dest}")
