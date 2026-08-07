"""HyFramework 分析概览 Tab。

「汇总」：统计卡片（总记录/服务调用/错误/参数警告）。
「明细」：级别分布、消息类别分布、服务调用时序。
"""
from __future__ import annotations

from datetime import datetime

from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ....analysis.hyframework import HyFrameworkAnalyzers
from ....storage.query_engine import Filters
from ...common.chart_widget import ChartWidget
from ...common.stats_cards import StatsCards


class FrameworkOverviewTab(QWidget):
    def __init__(self, analyzers: HyFrameworkAnalyzers, parent=None):
        super().__init__(parent)
        self.analyzers = analyzers

        self.cards = StatsCards([
            ("总记录数", "-"),
            ("服务调用", "-"),
            ("错误数", "-"),
            ("参数警告", "-"),
            ("时间范围", "-"),
        ])

        self._level_chart = ChartWidget()
        self._kind_chart = ChartWidget()
        self._time_chart = ChartWidget()

        row = QHBoxLayout()
        row.addWidget(self._level_chart, 1)
        row.addWidget(self._kind_chart, 1)
        row.addWidget(self._time_chart, 2)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(8)
        lay.addWidget(self.cards)
        lay.addLayout(row, 1)

        self.refresh()

    def refresh(self) -> None:
        eng = self.analyzers.service._engine
        scope = Filters()
        if self.analyzers.service._file_ids:
            scope.file_ids = self.analyzers.service._file_ids
        total = eng.count(scope)
        t0, t1 = eng.time_range(scope)

        svc = self.analyzers.service.summary()
        err = self.analyzers.error.summary()
        param = self.analyzers.param.summary()

        self.cards.set_value(0, f"{total:,}")
        self.cards.set_value(1, f"{svc['total_calls']:,}")
        self.cards.set_value(2, f"{err['total']:,}")
        self.cards.set_value(3, f"{param['total']:,}")
        self.cards.set_value(4, self._time_str(t0, t1))

        levels = eng.level_counts(scope)
        if levels:
            self._level_chart.pie([k or "?" for k, _ in levels],
                                  [v for _, v in levels], "日志级别分布")
        else:
            self._level_chart.pie([], [], "日志级别分布")

        # 消息类别分布（用扩展表 kind）
        kinds = self._kind_counts(scope)
        if kinds:
            self._kind_chart.pie([k for k, _ in kinds], [v for _, v in kinds],
                                 "消息类别分布")
        else:
            self._kind_chart.pie([], [], "消息类别分布")

        # 服务调用时序
        timeline = self.analyzers.param.timeline()
        if timeline:
            self._time_chart.bar([t[5:] for t, _ in timeline],
                                 [v for _, v in timeline],
                                 "配置警告时序", "次数")

    def _kind_counts(self, scope: Filters):
        where, params = self._ext_where(scope)
        sql = (
            "SELECT d.kind, COUNT(*) n FROM entries e "
            "JOIN hyframework d ON d.entry_id = e.id "
            f"{where} GROUP BY d.kind ORDER BY n DESC"
        )
        with self.analyzers.service._engine._conn() as c:
            return [(r["kind"], r["n"]) for r in c.execute(sql, params)]

    @staticmethod
    def _ext_where(f: Filters):
        clauses = []
        params = []
        if f.file_ids:
            clauses.append("e.file_id IN (" + ",".join("?" * len(f.file_ids)) + ")")
            params.extend(f.file_ids)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        return where, params

    @staticmethod
    def _time_str(t0, t1) -> str:
        if not t0 or not t1:
            return "-"
        return (
            datetime.fromtimestamp(t0 / 1000).strftime("%m-%d %H:%M")
            + " ~ "
            + datetime.fromtimestamp(t1 / 1000).strftime("%m-%d %H:%M")
        )
