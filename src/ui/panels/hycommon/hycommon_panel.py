"""HyCommon 分析面板：组合原始日志 + 5 个分析 Tab。

通过 @register_panel 注册到面板注册表，PanelManager 按日志类型自动加载。

支持「一个文件一个报告」：set_file_scope(file_id) 把全部分析维度和原始日志
都限定到指定文件；file_id = -1 时分析所有已加载文件。
"""
from __future__ import annotations

from PySide6.QtWidgets import QTabWidget, QVBoxLayout

from ....analysis.hycommon import HyCommonAnalyzers
from ...common.raw_log_tab import RawLogTab
from ..base_panel import BasePanel
from ..panel_registry import register_panel
from .error_tab import ErrorTab
from .large_result_tab import LargeResultTab
from .overview_tab import OverviewTab
from .service_tab import ServiceTab
from .sql_perf_tab import SqlPerfTab


@register_panel("HyCommon")
class HyCommonPanel(BasePanel):
    parser_name = "HyCommon"

    dimension_tabs = {
        "overview": ["分析概览"],
        "sql": ["SQL 性能"],
        "service": ["接口统计"],
        "error": ["错误分析"],
        "large": ["大结果集"],
    }

    def build_ui(self) -> None:
        self._analyzers = HyCommonAnalyzers(self.engine)
        self._file_id = -1

        self._tabs = QTabWidget()
        self._raw_tab = RawLogTab(self.engine)
        self._tabs.addTab(self._raw_tab, "原始日志")
        self._tabs.addTab(OverviewTab(self._analyzers), "分析概览")
        self._tabs.addTab(SqlPerfTab(self._analyzers), "SQL 性能")
        self._tabs.addTab(ServiceTab(self._analyzers), "接口统计")
        self._tabs.addTab(ErrorTab(self._analyzers), "错误分析")
        self._tabs.addTab(LargeResultTab(self._analyzers), "大结果集")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self._tabs)

    def set_file_scope(self, file_id: int) -> None:
        self._file_id = file_id
        ids = [file_id] if file_id >= 0 else None
        self._analyzers.set_scope(ids)
        self._raw_tab.set_file_ids(ids)
        self.refresh()

    def refresh(self) -> None:
        for i in range(self._tabs.count()):
            w = self._tabs.widget(i)
            if w is not self._raw_tab and hasattr(w, "refresh"):
                w.refresh()
