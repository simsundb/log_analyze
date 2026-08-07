"""SQL 性能分析 Tab。

「汇总」：统计卡片（调用数/平均/最大耗时/P50/P90/P95/P99）。
「明细」：慢 SQL Top 排行表、耗时分布直方图、逐条 SQL 调用明细表。
"""
from __future__ import annotations

from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from ....analysis.hycommon import HyCommonAnalyzers
from ...common.chart_widget import ChartWidget
from ...common.detail_table_view import DetailTableView
from ...common.stats_cards import StatsCards


class SqlPerfTab(QWidget):
    def __init__(self, analyzers: HyCommonAnalyzers, parent=None):
        super().__init__(parent)
        self.analyzers = analyzers

        self.cards = StatsCards([
            ("SQL 调用数", "-"),
            ("平均耗时", "-"),
            ("最大耗时", "-"),
            ("总返回行数", "-"),
            ("P50", "-"),
            ("P90", "-"),
            ("P95", "-"),
            ("P99", "-"),
        ])

        self._hist = ChartWidget()

        self._slow_table = DetailTableView([
            ("max_latency", "最大耗时", 100),
            ("avg_latency", "平均耗时", 100),
            ("calls", "调用次数", 80),
            ("total_rows", "返回行数", 80),
            ("sql", "SQL 语句", 520),
        ])

        self._detail_table = DetailTableView([
            ("ts", "时间", 150),
            ("latency", "耗时(ms)", 90),
            ("row_count", "数据量", 70),
            ("call_func", "调用函数", 260),
            ("api_url", "接口URL", 240),
            ("sql", "SQL 语句", 420),
        ])

        hist_lbl = QLabel("耗时分布")
        hist_lbl.setStyleSheet("font-weight:600;")

        top = QVBoxLayout()
        top.addWidget(hist_lbl)
        top.addWidget(self._hist)

        slow_lbl = QLabel("慢 SQL 排行 (Top 20)")
        slow_lbl.setStyleSheet("font-weight:600;")

        upper = QHBoxLayout()
        upper.addLayout(top, 2)
        upper.addWidget(self._slow_table, 3)

        detail_lbl = QLabel("SQL 调用明细 (最近 500 条)")
        detail_lbl.setStyleSheet("font-weight:600;")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(8)
        lay.addWidget(self.cards)
        lay.addLayout(upper, 3)
        lay.addWidget(detail_lbl)
        lay.addWidget(self._detail_table, 2)

        self.refresh()

    def refresh(self) -> None:
        s = self.analyzers.sql.summary()
        self.cards.set_value(0, f"{s['total_calls']:,}")
        self.cards.set_value(1, f"{s['avg_latency']:.0f}ms")
        self.cards.set_value(2, f"{s['max_latency']:,}ms")
        self.cards.set_value(3, f"{s['total_rows']:,}")
        self.cards.set_value(4, f"{s['p50']}ms")
        self.cards.set_value(5, f"{s['p90']}ms")
        self.cards.set_value(6, f"{s['p95']}ms")
        self.cards.set_value(7, f"{s['p99']}ms")

        hist = self.analyzers.sql.latency_histogram()
        if hist:
            self._hist.bar([b for b, _ in hist], [v for _, v in hist],
                           "耗时分布（毫秒）", "条数")

        slow = self.analyzers.sql.slow_sql(limit=20)
        self._slow_table.set_data(slow)

        details = self.analyzers.sql.details(limit=500)
        self._detail_table.set_data(details)
