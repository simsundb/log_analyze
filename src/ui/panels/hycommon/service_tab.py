"""接口统计 Tab。

「汇总」：统计卡片（接口总数/总调用/总行数/平均耗时/最大耗时）。
「明细」：接口调用次数排行、平均耗时排行、单接口 SQL 明细。
"""
from __future__ import annotations

from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from ....analysis.hycommon import HyCommonAnalyzers
from ...common.chart_widget import ChartWidget
from ...common.detail_table_view import DetailTableView
from ...common.stats_cards import StatsCards


class ServiceTab(QWidget):
    def __init__(self, analyzers: HyCommonAnalyzers, parent=None):
        super().__init__(parent)
        self.analyzers = analyzers

        self.cards = StatsCards([
            ("接口总数", "-"),
            ("总调用数", "-"),
            ("总返回行数", "-"),
            ("平均耗时", "-"),
            ("最大耗时", "-"),
        ])

        self._calls_chart = ChartWidget()

        self._calls_table = DetailTableView([
            ("calls", "调用次数", 90),
            ("avg_latency", "平均耗时", 90),
            ("max_latency", "最大耗时", 90),
            ("total_rows", "返回行数", 90),
            ("url", "接口 URL", 400),
        ])

        self._latency_table = DetailTableView([
            ("avg_latency", "平均耗时", 90),
            ("calls", "调用次数", 90),
            ("max_latency", "最大耗时", 90),
            ("url", "接口 URL", 400),
        ])

        self._url_detail = DetailTableView([
            ("ts", "时间", 150),
            ("latency", "耗时(ms)", 90),
            ("row_count", "数据量", 70),
            ("call_func", "调用函数", 240),
            ("sql", "SQL 语句", 400),
        ])

        calls_lbl = QLabel("热点接口 Top 30（按调用次数）")
        calls_lbl.setStyleSheet("font-weight:600;")
        latency_lbl = QLabel("最慢接口 Top 30（按平均耗时）")
        latency_lbl.setStyleSheet("font-weight:600;")
        detail_lbl = QLabel("选中接口的 SQL 明细（双击上行表格）")
        detail_lbl.setStyleSheet("font-weight:600;")

        top = QHBoxLayout()
        top.addWidget(self._calls_chart, 2)
        left = QVBoxLayout()
        left.addWidget(calls_lbl)
        left.addWidget(self._calls_table)
        top.addLayout(left, 3)

        bottom = QVBoxLayout()
        bottom.addWidget(latency_lbl)
        bottom.addWidget(self._latency_table)
        bottom.addWidget(detail_lbl)
        bottom.addWidget(self._url_detail)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(8)
        lay.addWidget(self.cards)
        lay.addLayout(top, 3)
        lay.addLayout(bottom, 3)

        # 双击热点接口 → 显示其 SQL 明细
        self._calls_table.doubleClicked.connect(self._on_url_double)
        self.refresh()

    def _on_url_double(self, index) -> None:
        row = index.row()
        data = getattr(self._calls_table, "_current_rows", None)
        if not data or row >= len(data):
            return
        url = data[row].get("url")
        if url:
            rows = self.analyzers.service.url_details(url, limit=200)
            self._url_detail.set_data(rows)

    def refresh(self) -> None:
        s = self.analyzers.service.summary()
        self.cards.set_value(0, f"{s['total_urls']:,}")
        self.cards.set_value(1, f"{s['total_calls']:,}")
        self.cards.set_value(2, f"{s['total_rows']:,}")
        self.cards.set_value(3, f"{s['overall_avg_latency']:.0f}ms")
        self.cards.set_value(4, f"{s['max_latency']:,}ms")

        by_calls = self.analyzers.service.by_calls(limit=30)
        self._calls_table._current_rows = by_calls
        self._calls_table.set_data(by_calls)
        if by_calls:
            urls = [u["url"][:30] for u in by_calls[:15]]
            self._calls_chart.bar(urls, [u["calls"] for u in by_calls[:15]],
                                  "热点接口调用次数", "调用次数")

        by_lat = self.analyzers.service.by_latency(limit=30)
        self._latency_table.set_data(by_lat)
