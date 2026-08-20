"""Main application window: layout, menus, and the analyze pipeline."""
from __future__ import annotations

import os
import tempfile

from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QMainWindow,
    QMessageBox,
    QSplitter,
    QStatusBar,
)

from ..parsers.parser_registry import ParserRegistry
from ..export import export_all, export_scope_excel, export_single
from ..export.report_bundle import deployment_prefix
from ..storage.query_engine import QueryEngine
from ..utils import app_log
from .analyze_worker import AnalyzeWorker
from .common.progress_dialog import ProgressDialog
from .file_panel import FilePanel
from .panel_manager import PanelManager


class MainWindow(QMainWindow):
    APP_TITLE = "资源管控中心-日志分析工具V1.0"
    APP_AUTHOR = "作者：SunZH"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"{self.APP_TITLE}")
        self.resize(1400, 900)

        self._db_path: str | None = None
        self._engine: QueryEngine | None = None
        self._worker: AnalyzeWorker | None = None

        self._parser_types = [
            p.display_name for p in ParserRegistry.all()
        ] or ["HyCommon"]

        # 初始在屏幕可用区域居中显示
        self._center_on_screen()

        self._file_panel = FilePanel()
        self._file_panel.analyze_requested.connect(self._start_analysis)
        self._file_panel.type_changed.connect(self._on_type_changed)
        self._file_panel.file_selection_changed.connect(self._on_file_selection)
        self._file_panel.dimensions_changed.connect(self._on_dimensions_changed)
        self._file_panel.export_current_requested.connect(self._export_current)
        self._file_panel.export_all_requested.connect(self._export_all)
        self._file_panel.set_log_types(self._parser_types)
        self._file_panel.set_dimensions([
            ("overview", "分析概览", True),
            ("sql", "SQL 性能", True),
            ("service", "接口统计", True),
            ("error", "错误分析", True),
            ("large", "大结果集", True),
        ])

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

    def _center_on_screen(self) -> None:
        """将窗口初始位置移到当前屏幕可用区域（不含任务栏）的中心。

        若窗口大于可用区域，则先等比收缩到区域内，避免部分窗口在屏幕外。
        """
        screen = self.screen()
        if screen is None:
            return
        geo = screen.availableGeometry()
        # 收缩保护：窗口不超过可用区域的 95%
        max_w = int(geo.width() * 0.95)
        max_h = int(geo.height() * 0.95)
        if self.width() > max_w or self.height() > max_h:
            self.resize(min(self.width(), max_w), min(self.height(), max_h))
        self.move(
            geo.x() + (geo.width() - self.width()) // 2,
            geo.y() + (geo.height() - self.height()) // 2,
        )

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
        act_html = m_export.addAction("导出当前文件报告...")
        act_html.triggered.connect(self._export_current)
        act_excel = m_export.addAction("导出当前文件Excel...")
        act_excel.triggered.connect(self._export_current_excel)
        act_all = m_export.addAction("导出所有文件报告...")
        act_all.triggered.connect(self._export_all)

        m_help = mb.addMenu("帮助(&H)")
        act_help = m_help.addAction("使用手册")
        act_help.setShortcut("F1")
        act_help.triggered.connect(self._show_help)
        m_help.addSeparator()
        act_about = m_help.addAction("关于")
        act_about.triggered.connect(self._show_about)

    def _show_help(self) -> None:
        from .common.help_dialog import HelpDialog

        HelpDialog(self).exec()

    def _show_about(self) -> None:
        QMessageBox.about(
            self,
            "关于",
            f"<b>{self.APP_TITLE}</b><br><br>"
            f"{self.APP_AUTHOR}<br><br>"
            "基于 Python + PySide6 的日志分析工具。<br>"
            "支持多文件并行分析、多维统计与 HTML 报告导出。",
        )

    # ------------------------------------------------------------------

    def _on_type_changed(self, name: str) -> None:
        if self._engine is None:
            return
        # 当前引擎可能来自另一种日志类型的分析结果；切换类型时若数据
        # 不匹配，提示用户重新添加对应类型的文件，避免构建错误面板崩溃。
        current_type = self._engine_parser_name()
        if current_type and current_type != name:
            self.statusBar().showMessage(
                f"当前分析的是 {current_type} 日志，请添加 {name} 日志文件后重新分析"
            )
            return
        self._panel_manager.show_parser(name)

    def _engine_parser_name(self) -> str | None:
        """当前引擎对应的日志类型名（从 files 表 parser_name 推断）。"""
        if self._engine is None:
            return None
        for f in self._engine.files():
            if f.get("parser_name"):
                return f["parser_name"]
        return None

    def _on_file_selection(self, file_id: int) -> None:
        if self._engine is not None:
            self._panel_manager.set_file_scope(file_id)
            self._update_status()

    def _on_dimensions_changed(self) -> None:
        """Rebuild the panel with the selected dimensions, keeping scope."""
        if self._engine is None:
            return
        parser_name = self._file_panel.current_type()
        self._panel_manager.set_engine(self._engine)  # resets stack
        self._panel_manager.show_parser(parser_name)
        self._apply_dimensions()
        self._on_file_selection(self._file_panel.current_file_id())

    def _apply_dimensions(self) -> None:
        """Hide analysis tabs not selected in the left panel."""
        panel = self._panel_manager.currentWidget()
        if not hasattr(panel, "_tabs"):
            return
        dims = self._file_panel.enabled_dimensions()
        # 每个面板定义自己的维度→Tab 映射；未定义时用默认映射
        mapping = getattr(panel, "dimension_tabs", None)
        if not mapping:
            mapping = {
                "overview": ["分析概览"],
                "sql": ["SQL 性能"],
                "service": ["接口统计"],
                "error": ["错误分析"],
                "large": ["大结果集"],
            }
        keep: set[str] = set()
        for k in dims:
            keep.update(mapping.get(k, []))
        to_remove = []
        for i in range(panel._tabs.count()):
            label = panel._tabs.tabText(i)
            if label != "原始日志" and label not in keep:
                to_remove.append(i)
        removed = []
        for i in sorted(to_remove, reverse=True):
            w = panel._tabs.widget(i)
            panel._tabs.removeTab(i)
            if w is not None:
                removed.append(w)
        for w in removed:
            w.deleteLater()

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

        self._worker = AnalyzeWorker(db_path, parser_cls, files)
        self._worker.file_done.connect(self._on_file_done)
        self._worker.finished_ok.connect(self._on_finished)
        self._worker.failed.connect(self._on_failed)

        self._progress = ProgressDialog("正在分析日志", self)
        self._progress.set_total_files(len(files))
        self._progress.show()

        self._worker.start()

    def _on_file_done(self, cur: int, total: int, name: str) -> None:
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

        # map loaded paths to their file ids so per-file reports work
        id_map = {}
        stats = {}
        for f in self._engine.files():
            id_map[f["path"]] = f["id"]
            stats[f["path"]] = f["entries"]
        self._file_panel.set_file_ids(id_map)
        self._file_panel.update_file_stats(stats)

        self._apply_dimensions()
        self._on_file_selection(self._file_panel.current_file_id())
        self._update_status()
        self._file_panel._export_current_btn.setEnabled(True)
        self._file_panel._export_all_btn.setEnabled(True)
        self._worker = None

    def _export_current(self) -> None:
        """导出当前选中文件的报告为独立 HTML 文件(文件名取部署名前缀)。"""
        if self._engine is None:
            QMessageBox.warning(self, "提示", "请先分析日志。")
            return
        fid = self._file_panel.current_file_id()
        if fid < 0:
            QMessageBox.warning(self, "提示", "请先在文件列表中选择一个文件。")
            return
        info = next((f for f in self._engine.files() if f["id"] == fid), None)
        if info is None:
            return
        default_name = deployment_prefix(info["path"]) + ".html"
        dest, _ = QFileDialog.getSaveFileName(
            self, "导出当前文件报告", default_name, "HTML 报告 (*.html)"
        )
        if not dest:
            return
        if not dest.endswith(".html"):
            dest += ".html"
        self._run_export(lambda: export_single(self._engine, fid, dest),
                         f"报告已导出：{dest}")

    def _export_current_excel(self) -> None:
        """导出当前选中文件的错误分析为 Excel(文件名取部署名前缀)。"""
        if self._engine is None:
            QMessageBox.warning(self, "提示", "请先分析日志。")
            return
        fid = self._file_panel.current_file_id()
        if fid < 0:
            QMessageBox.warning(self, "提示", "请先在文件列表中选择一个文件。")
            return
        info = next((f for f in self._engine.files() if f["id"] == fid), None)
        if info is None:
            return
        default_name = deployment_prefix(info["path"]) + ".xlsx"
        dest, _ = QFileDialog.getSaveFileName(
            self, "导出当前文件Excel", default_name, "Excel 文件 (*.xlsx)"
        )
        if not dest:
            return
        if not dest.endswith(".xlsx"):
            dest += ".xlsx"
        self._run_export(lambda: export_scope_excel(self._engine, dest, [fid]),
                         f"Excel已导出：{dest}")

    def _export_all(self) -> None:
        """导出所有已分析文件的报告，两层压缩包。"""
        if self._engine is None or self._engine.file_count() == 0:
            QMessageBox.warning(self, "提示", "请先分析日志。")
            return
        dest, _ = QFileDialog.getSaveFileName(
            self, "导出所有文件报告", "all_reports.zip", "压缩包 (*.zip)"
        )
        if not dest:
            return
        if not dest.endswith(".zip"):
            dest += ".zip"
        self._run_export(lambda: export_all(self._engine, dest),
                         f"全部报告已导出：{dest}")

    def _run_export(self, fn, done_msg: str) -> None:
        """Run an export in a worker thread with a progress dialog."""
        class _ExportWorker(QThread):
            result = Signal(object)
            error = Signal(str)

            def run(self):  # noqa: N802
                try:
                    self.result.emit(fn())
                except Exception as exc:
                    self.error.emit(str(exc))

        worker = _ExportWorker(self)
        self._export_worker = worker
        worker.error.connect(lambda msg: (
            self._close_export_dialog(),
            QMessageBox.critical(self, "导出失败", msg),
        ))
        worker.result.connect(
            lambda _: (self._close_export_dialog(),
                       QMessageBox.information(self, "导出完成", done_msg))
        )
        self._progress = ProgressDialog("正在导出报告", self)
        self._progress.set_total_files(0)
        self._progress._label.setText("正在生成 HTML 报告...")
        self._progress.show()
        worker.start()

    def _close_export_dialog(self) -> None:
        if self._progress is not None:
            self._progress.close()
            self._progress = None
        """Hide analysis tabs not selected in the left panel."""
        panel = self._panel_manager.currentWidget()
        if not hasattr(panel, "_tabs"):
            return
        dims = self._file_panel.enabled_dimensions()
        mapping = {
            "overview": "分析概览",
            "sql": "SQL 性能",
            "service": "接口统计",
            "error": "错误分析",
            "large": "大结果集",
        }
        keep = {mapping[k] for k in dims}
        # collect indices to remove first (stable removal), then delete widgets
        to_remove = []
        for i in range(panel._tabs.count()):
            label = panel._tabs.tabText(i)
            if label != "原始日志" and label not in keep:
                to_remove.append(i)
        removed_widgets = []
        for i in sorted(to_remove, reverse=True):
            w = panel._tabs.widget(i)
            panel._tabs.removeTab(i)
            if w is not None:
                removed_widgets.append(w)
        for w in removed_widgets:
            w.deleteLater()

    def _update_status(self) -> None:
        if self._engine is None:
            return
        mb = self._engine.total_bytes()
        nfiles = self._engine.file_count()
        fid = self._file_panel.current_file_id()
        if fid >= 0:
            info = next((f for f in self._engine.files() if f["id"] == fid), None)
            if info:
                size_mb = info.get("size", 0) / 1024 / 1024
                size_txt = f"{size_mb:.1f} MB" if size_mb >= 1 else f"{info.get('size', 0)/1024:.0f} KB"
                self.statusBar().showMessage(
                    f"当前文件：{info['path']}（{size_txt}，{info['entries']:,} 条记录）"
                )
                return
        self.statusBar().showMessage(
            f"已加载 {nfiles} 个文件（{mb/1024/1024:.1f} MB）— 分析全部文件"
        )

    def _on_failed(self, message: str) -> None:
        if self._progress is not None:
            self._progress.close()
            self._progress = None
        app_log.setup_logging().error("分析失败: %s", message)
        QMessageBox.critical(self, "分析失败", message)
        self._worker = None

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(3000)
        app_log.setup_logging().info("=== 日志分析工具退出 ===")
        super().closeEvent(event)
