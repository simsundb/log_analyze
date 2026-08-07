"""分析概览 Tab：总体统计 + 级别分布 + 请求量时序。

「汇总」：顶部统计卡片（总记录数/文件数/时间范围/错误数）。
「明细」：级别分布饼图、请求量时序曲线、消息类型分布。
"""
from __future__ import annotations

from datetime import datetime

from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from ....analysis.hycommon import HyCommonAnalyzers
from ....storage.query_engine import Filters
from ...common.chart_widget import ChartWidget
from ...common.stats_cards import StatsCards


def _fmt_ms(ms) -> str:
    if ms is None:
        return "-"
    return f"{ms:,}ms"


class OverviewTab(QWidget):
    def __init__(self, analyzers: HyCommonAnalyzers, parent=None):
        super().__init__(parent)
        self.analyzers = analyzers

        self.cards = StatsCards([
            ("总记录数", "-"),
            ("文件数", "-"),
            ("错误数", "-"),
            ("时间范围", "-"),
            ("SQL 调用数", "-"),
            ("平均耗时", "-"),
        ])

        self._level_chart = ChartWidget()
        self._time_chart = ChartWidget()
        self._kind_chart = ChartWidget()

        charts_row = QHBoxLayout()
        charts_row.addWidget(self._level_chart, 1)
        charts_row.addWidget(self._kind_chart, 1)
        charts_row.addWidget(self._time_chart, 2)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(8)
        lay.addWidget(self.cards)
        lay.addLayout(charts_row, 1)

        self.refresh()

    def refresh(self) -> None:
        eng = self.analyzers.sql._engine
        # build a scope filter (current file only) for engine-level queries
        scope = Filters()
        if self.analyzers.sql._file_ids:
            scope.file_ids = self.analyzers.sql._file_ids
        total = eng.count(scope)
        nfiles = len(eng.files()) if scope.file_ids is None else 1
        t0, t1 = eng.time_range(scope)

        s = self.analyzers.sql.summary()
        err = self.analyzers.error.summary()

        self.cards.set_value(0, f"{total:,}")
        self.cards.set_value(1, f"{nfiles}")
        self.cards.set_value(2, f"{err['total']:,}")
        self.cards.set_value(3, self._time_str(t0, t1))
        self.cards.set_value(4, f"{s['total_calls']:,}")
        self.cards.set_value(5, _fmt_ms(s['avg_latency']))

        # 级别分布
        levels = eng.level_counts(scope)
        if levels:
            self._level_chart.pie(
                [k or "?" for k, _ in levels],
                [v for _, v in levels],
                "日志级别分布",
            )
        # 类型分布
        kinds = eng.kind_counts(scope)
        if kinds:
            self._kind_chart.pie(
                [k for k, _ in kinds],
                [v for _, v in kinds],
                "消息类型分布",
            )
        # 请求量时序
        series = self.analyzers.time.requests_over_time()
        if series:
            labels = [t[11:] for t, _ in series]
            self._time_chart.bar(labels, [v for _, v in series],
                                 "请求量时序（每小时）", "请求数")

    @staticmethod
    def _time_str(t0, t1) -> str:
        if not t0 or not t1:
            return "-"
        s0 = datetime.fromtimestamp(t0 / 1000).strftime("%m-%d %H:%M")
        s1 = datetime.fromtimestamp(t1 / 1000).strftime("%m-%d %H:%M")
        return f"{s0} ~ {s1}"
