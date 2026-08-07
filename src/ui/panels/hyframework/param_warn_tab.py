"""HyFramework 应用参数配置警告 Tab。

「汇总」：统计卡片（警告总数/涉及参数数）。
「明细」：按参数名聚合警告次数 + 时序。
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
from ...common.stats_cards import StatsCards


class ParamWarnTab(QWidget):
    def __init__(self, analyzers: HyFrameworkAnalyzers, parent=None):
        super().__init__(parent)
        self.analyzers = analyzers

        self.cards = StatsCards([
            ("警告总数", "-"),
            ("涉及参数数", "-"),
        ])

        self._chart = ChartWidget()
        self._timeline_chart = ChartWidget()

        self._table = DetailTableView([
            ("n", "次数", 90),
            ("param", "参数名", 300),
        ])

        top = QHBoxLayout()
        top.addWidget(self._chart, 2)
        right = QVBoxLayout()
        right.addWidget(section_label("⚙️ 未配置的应用参数"))
        right.addWidget(self._table)
        top.addLayout(right, 3)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(8)
        lay.addWidget(self.cards)
        lay.addLayout(top, 3)
        lay.addWidget(section_label("📈 配置警告时序（每小时）"))
        lay.addWidget(self._timeline_chart, 2)

        self.refresh()

    def refresh(self) -> None:
        s = self.analyzers.param.summary()
        self.cards.set_value(0, f"{s['total']:,}")
        self.cards.set_value(1, f"{s['distinct_params']:,}")

        by_param = self.analyzers.param.by_param(limit=20)
        self._table.set_data(by_param)
        if by_param:
            self._chart.bar(
                [r["param"][:20] for r in by_param[:12]],
                [r["n"] for r in by_param[:12]],
                "未配置参数警告次数", "次数",
            )
        else:
            self._chart.pie([], [], "未配置参数警告次数")

        timeline = self.analyzers.param.timeline()
        if timeline:
            self._timeline_chart.bar(
                [t[5:] for t, _ in timeline],
                [v for _, v in timeline],
                "配置警告时序", "次数",
            )
