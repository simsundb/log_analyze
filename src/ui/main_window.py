"""Main application window: layout, menus, and the analyze pipeline."""
from __future__ import annotations

import os
import tempfile

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QMainWindow,
    QMessageBox,
    QSplitter,
    QStatusBar,
)

from ..parsers.parser_registry import ParserRegistry
from ..storage.query_engine import QueryEngine
from .analyze_worker import AnalyzeWorker
from .common.progress_dialog import ProgressDialog
from .file_panel import FilePanel
from .panel_manager import PanelManager


class MainWindow(QMainWindow):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("日志分析工具")
        self.resize(1400, 900)

        self._db_path: str | None = None
        self._engine: QueryEngine | None = None
        self._worker: AnalyzeWorker | None = None

        self._parser_types = [
            p.display_name for p in ParserRegistry.all()
        ] or ["HyCommon"]

        self._file_panel = FilePanel()
        self._file_panel.analyze_requested.connect(self._start_analysis)
        self._file_panel.type_changed.connect(self._on_type_changed)
        self._file_panel.set_log_types(self._parser_types)

        self._panel_manager = PanelManager()

        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(self._file_panel)
        splitter.addWidget(self._panel_manager)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([300, 1100])
        self.setCentralWidget(splitter)

        self._progress = None

        self.setStatusBar(QStatusBar())
        self.statusBar().showMessage("请选择日志文件并点击「开始分析」")
        self._build_menus()

    # ------------------------------------------------------------------

    def _build_menus(self) -> None:
        mb = self.menuBar()

        m_file = mb.addMenu("文件(&F)")
        act_add = m_file.addAction("添加日志文件...")
        act_add.triggered.connect(self._file_panel._pick_files)
        m_file.addSeparator()
        act_quit = m_file.addAction("退出")
        act_quit.triggered.connect(QApplication.quit)

        m_export = mb.addMenu("导出(&E)")
        # Phase 3 wires real exporters; placeholders keep the menu discoverable.
        act_html = m_export.addAction("导出 HTML 报告...")
        act_html.triggered.connect(lambda: self._not_ready("HTML 导出"))
        act_excel = m_export.addAction("导出 Excel...")
        act_excel.triggered.connect(lambda: self._not_ready("Excel 导出"))

    def _not_ready(self, feature: str) -> None:
        QMessageBox.information(self, feature, f"{feature} 将在后续版本提供。")

    # ------------------------------------------------------------------

    def _on_type_changed(self, name: str) -> None:
        if self._engine is not None:
            self._panel_manager.show_parser(name)

    def _start_analysis(self) -> None:
        files = self._file_panel.selected_files()
        if not files:
            QMessageBox.warning(self, "提示", "请先添加日志文件。")
            return
        parser_name = self._file_panel.current_type()
        parser_cls = ParserRegistry.by_name(parser_name)
        if parser_cls is None:
            QMessageBox.critical(self, "错误", f"未知的日志类型: {parser_name}")
            return

        # fresh temporary db per analysis run (cache/incremental comes later)
        fd, db_path = tempfile.mkstemp(suffix=".db", prefix="logidx_")
        os.close(fd)
        self._db_path = db_path

        parser = parser_cls()
        self._worker = AnalyzeWorker(db_path, parser, files)
        self._worker.file_started.connect(self._on_file_started)
        self._worker.finished_ok.connect(self._on_finished)
        self._worker.failed.connect(self._on_failed)

        self._progress = ProgressDialog("正在分析日志", self)
        self._progress.set_total_files(len(files))
        self._progress.show()

        self._worker.start()

    def _on_file_started(self, cur: int, total: int, name: str) -> None:
        if self._progress is not None:
            self._progress.set_file_progress(cur, total, name)

    def _on_finished(self, entries: int, errors: int, skipped: int) -> None:
        if self._progress is not None:
            self._progress.set_done(f"解析完成：{entries:,} 条记录，{errors:,} 个错误")
            self._progress.close()
            self._progress = None

        self._engine = QueryEngine(self._db_path)
        parser_name = self._file_panel.current_type()
        self._panel_manager.set_engine(self._engine)
        self._panel_manager.show_parser(parser_name)

        mb = self._engine.total_bytes()
        nfiles = self._engine.file_count()
        self.statusBar().showMessage(
            f"已加载 {nfiles} 个文件（{mb/1024/1024:.1f} MB），"
            f"共 {entries:,} 条记录，{errors:,} 个错误"
        )
        self._worker = None

    def _on_failed(self, message: str) -> None:
        if self._progress is not None:
            self._progress.close()
            self._progress = None
        QMessageBox.critical(self, "分析失败", message)
        self._worker = None

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(3000)
        super().closeEvent(event)
