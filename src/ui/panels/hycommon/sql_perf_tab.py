"""SQL 性能分析 Tab。

「汇总」：统计卡片（调用数/平均/最大耗时/P50/P90/P95/P99）。
「明细」：慢 SQL Top 排行表（支持按最低耗时过滤）、耗时分布直方图、逐条 SQL 调用明细。
"""
from __future__ import annotations

from PySide6.QtWidgets import (
    QHBoxLayout,
    QVBoxLayout,
    QWidget,
)

from ....analysis.hycommon import HyCommonAnalyzers
from ...common.chart_widget import ChartWidget
from ...common.detail_table_view import DetailTableView, section_label
from ...common.filter_bar import FilterBar
from ...common.sql_slow_detail_dialog import SqlSlowDetailDialog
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

        # 慢 SQL 过滤：只显示耗时 >= 阈值的
        self._filter = FilterBar("只显示耗时 ≥", suffix=" ms", default=100)
        self._filter.changed.connect(self.refresh)

        self._hist = ChartWidget()

        # 同一归一化 SQL 会被不同参数执行多次、返回行数不同：
        # 显示单次最大/平均行数（而非累加和），并给出达到最大行数的那组参数。
        self._slow_table = DetailTableView([
            ("max_latency", "最大耗时", 90),
            ("avg_latency", "平均耗时", 90),
            ("calls", "调用次数", 75),
            ("max_rows", "最大行数", 70),
            ("avg_rows", "平均行数", 70),
            ("param_count", "参数数量", 70),
            ("max_rows_params", "最大行数参数", 160),
            ("sql", "SQL 语句", 440),
        ])
        # 双击慢 SQL 行 → 专属明细对话框（含「带参数 SQL」Tab）
        self._slow_table.detail_factory = _open_slow_detail

        self._detail_table = DetailTableView([
            ("ts", "时间", 140),
            ("latency", "耗时(ms)", 80),
            ("row_count", "数据量", 65),
            ("param_count", "参数数量", 70),
            ("params", "调用参数", 200),
            ("call_func", "调用函数", 190),
            ("api_url", "接口URL", 190),
            ("sql", "SQL 语句", 380),
        ])

        hist_box = QVBoxLayout()
        hist_box.addWidget(section_label("⏱ 耗时分布"))
        hist_box.addWidget(self._hist)

        slow_box = QVBoxLayout()
        slow_box.addWidget(section_label("🐢 慢 SQL 排行（Top 20 · 双击查看明细/带参数 SQL）"))
        slow_box.addWidget(self._slow_table)

        upper = QHBoxLayout()
        upper.addLayout(hist_box, 2)
        upper.addLayout(slow_box, 3)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(8)
        lay.addWidget(self.cards)
        lay.addWidget(self._filter)
        lay.addLayout(upper, 3)
        lay.addWidget(section_label("📋 SQL 调用明细（最近 500 条）"))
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

        # 慢 SQL 排行（按最低耗时过滤）
        min_ms = self._filter.threshold()
        slow = self.analyzers.sql.slow_sql(limit=50)
        if min_ms is not None:
            slow = [r for r in slow if r["max_latency"] >= min_ms]
        for r in slow:
            r["param_count"] = _param_count(r.get("max_rows_params", ""))
        self._slow_table._current_rows = slow[:20]
        self._slow_table.set_data(slow[:20])

        details = self.analyzers.sql.details(limit=500)
        # 去重：按 SQL + 参数 合并相同调用
        dedup: dict[tuple, dict] = {}
        for d in details:
            key = (d.get("sql"), d.get("params"))
            if key not in dedup:
                dedup[key] = dict(d)
        for d in dedup.values():
            d["param_count"] = _param_count(d.get("params", ""))
        self._detail_table.set_data(list(dedup.values()))


def _open_slow_detail(table, row: int, row_data: dict) -> None:
    """双击慢 SQL 排行行 → 弹出含「带参数 SQL」Tab 的明细对话框。"""
    SqlSlowDetailDialog(table, row_data).exec()


def _param_count(params: str) -> int:
    """统计调用参数的数量（空格分隔）。空参数返回 0。"""
    if not params:
        return 0
    return len([p for p in params.split() if p.strip()])
