"""HyFramework 分析面板：组合原始日志 + 各分析 Tab。

通过 @register_panel 注册到面板注册表，PanelManager 按日志类型自动加载。
"""
from __future__ import annotations

from PySide6.QtWidgets import QTabWidget, QVBoxLayout

from ....analysis.hyframework import HyFrameworkAnalyzers
from ...common.raw_log_tab import RawLogTab
from ..base_panel import BasePanel
from ..panel_registry import register_panel
from .framework_error_tab import FrameworkErrorTab
from .framework_overview_tab import FrameworkOverviewTab
from .param_warn_tab import ParamWarnTab
from .service_call_tab import ServiceCallTab


@register_panel("HyFramework")
class HyFrameworkPanel(BasePanel):
    parser_name = "HyFramework"

    dimension_tabs = {
        "overview": ["分析概览"],
        "service": ["服务调用"],
        "error": ["错误分析"],
        "large": ["配置警告"],
    }

    def build_ui(self) -> None:
        self._analyzers = HyFrameworkAnalyzers(self.engine)
        self._file_id = -1

        self._tabs = QTabWidget()
        self._raw_tab = RawLogTab(self.engine)
        self._tabs.addTab(self._raw_tab, "原始日志")
        self._tabs.addTab(FrameworkOverviewTab(self._analyzers), "分析概览")
        self._tabs.addTab(ServiceCallTab(self._analyzers), "服务调用")
        self._tabs.addTab(FrameworkErrorTab(self._analyzers), "错误分析")
        self._tabs.addTab(ParamWarnTab(self._analyzers), "配置警告")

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
