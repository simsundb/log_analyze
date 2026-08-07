"""HyFramework 服务调用分析 Tab。

「汇总」：统计卡片（服务数/调用数/平均耗时/最大耗时）。
「明细」：按服务应用聚合调用次数/耗时，慢调用列表。
"""
from __future__ import annotations

from PySide6.QtWidgets import (
    QHBoxLayout,
    QVBoxLayout,
    QWidget,
)

from ....analysis.hyframework import HyFrameworkAnalyzers
from ...common.chart_widget import ChartWidget
from ...common.detail_table_view import DetailTableView, section_label
from ...common.filter_bar import FilterBar
from ...common.stats_cards import StatsCards


class ServiceCallTab(QWidget):
    def __init__(self, analyzers: HyFrameworkAnalyzers, parent=None):
        super().__init__(parent)
        self.analyzers = analyzers

        self.cards = StatsCards([
            ("服务应用数", "-"),
            ("调用次数", "-"),
            ("平均耗时", "-"),
            ("最大耗时", "-"),
        ])

        self._filter = FilterBar("只显示慢调用耗时 ≥", suffix=" ms", default=1000)
        self._filter.changed.connect(self.refresh)

        self._chart = ChartWidget()

        self._app_table = DetailTableView([
            ("calls", "调用次数", 90),
            ("avg_latency", "平均耗时", 100),
            ("max_latency", "最大耗时", 100),
            ("app", "服务应用", 260),
        ])

        self._slow_table = DetailTableView([
            ("ts", "时间", 150),
            ("call_latency", "耗时(ms)", 100),
            ("service_app", "服务应用", 260),
        ])

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(8)
        lay.addWidget(self.cards)
        lay.addWidget(self._filter)

        top = QHBoxLayout()
        top.addWidget(self._chart, 2)
        right = QVBoxLayout()
        right.addWidget(section_label("🌐 服务应用调用统计"))
        right.addWidget(self._app_table)
        top.addLayout(right, 3)
        lay.addLayout(top, 3)

        lay.addWidget(section_label("🐌 慢调用明细（超过阈值）"))
        lay.addWidget(self._slow_table, 2)

        self.refresh()

    def refresh(self) -> None:
        s = self.analyzers.service.summary()
        self.cards.set_value(0, f"{s['total_apps']:,}")
        self.cards.set_value(1, f"{s['total_calls']:,}")
        self.cards.set_value(2, f"{s['avg_latency']:.0f}ms")
        self.cards.set_value(3, f"{s['max_latency']:,}ms")

        by_app = self.analyzers.service.by_app(limit=30)
        self._app_table.set_data(by_app)
        if by_app:
            self._chart.bar(
                [r["app"][:24] for r in by_app[:15]],
                [r["calls"] for r in by_app[:15]],
                "服务调用次数", "次数",
            )

        min_ms = self._filter.threshold() or 0
        slow = self.analyzers.service.slow_calls(min_ms=min_ms, limit=100)
        self._slow_table.set_data(slow)
