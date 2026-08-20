"""HyFramework 分析概览 Tab —— 浓缩错误块模型。

「汇总」: 统计卡片(错误总数/涉及服务/涉及Java文件/数据库错误/时间范围)。
「明细」: 错误种类分布、数据库错误分布、错误时序。
"""
from __future__ import annotations

from datetime import datetime

from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ....analysis.hyframework import HyFrameworkAnalyzers
from ...common.chart_widget import ChartWidget
from ...common.stats_cards import StatsCards


class FrameworkOverviewTab(QWidget):
    def __init__(self, analyzers: HyFrameworkAnalyzers, parent=None):
        super().__init__(parent)
        self.analyzers = analyzers

        self.cards = StatsCards([
            ("错误总数", "-"),
            ("涉及服务", "-"),
            ("涉及Java文件", "-"),
            ("数据库错误", "-"),
            ("时间范围", "-"),
        ])

        self._kind_chart = ChartWidget()
        self._db_chart = ChartWidget()
        self._time_chart = ChartWidget()

        row = QHBoxLayout()
        row.addWidget(self._kind_chart, 1)
        row.addWidget(self._db_chart, 1)
        row.addWidget(self._time_chart, 2)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(8)
        lay.addWidget(self.cards)
        lay.addLayout(row, 1)

        self.refresh()

    def refresh(self) -> None:
        err = self.analyzers.error
        s = err.summary()
        self.cards.set_value(0, f"{s['total']:,}")
        self.cards.set_value(1, f"{s['services']:,}")
        self.cards.set_value(2, f"{s['java_files']:,}")
        self.cards.set_value(3, f"{s['db_errors']:,}")

        flt = err._scope(None)
        where, params = err._where(flt)
        with err._engine._conn() as c:
            row = c.execute(
                f"SELECT MIN(ts_epoch), MAX(ts_epoch) FROM framework_error_blocks b{where}",
                params,
            ).fetchone()
        self.cards.set_value(4, self._time_str(row[0], row[1]))

        kinds = err.by_kind(limit=12)
        if kinds:
            self._kind_chart.bar(
                [(k["exc_chain"] or "（无异常链）")[:18] for k in kinds],
                [k["count"] for k in kinds],
                "错误种类分布",
            )
        else:
            self._kind_chart.bar([], [], "错误种类分布")

        dbs = err.by_db(limit=10)
        if dbs:
            self._db_chart.pie(
                [d["db_err_type"] for d in dbs],
                [d["n"] for d in dbs],
                "数据库错误分布",
            )
        else:
            self._db_chart.pie([], [], "数据库错误分布")

        timeline = self._error_timeline()
        if timeline:
            self._time_chart.bar(
                [h[5:] for h, _ in timeline], [v for _, v in timeline], "错误时序", "错误数"
            )
        else:
            self._time_chart.bar([], [], "错误时序", "错误数")

    def _error_timeline(self) -> list[tuple[str, int]]:
        err = self.analyzers.error
        flt = err._scope(None)
        where, params = err._where(flt)
        sql = (
            "SELECT strftime('%Y-%m-%d %H:00', ts_epoch / 1000, 'unixepoch', "
            "'localtime') h, COUNT(*) n "
            f"FROM framework_error_blocks b{where} GROUP BY h ORDER BY h"
        )
        with err._engine._conn() as c:
            return [(r["h"], r["n"]) for r in c.execute(sql, params)]

    @staticmethod
    def _time_str(t0, t1) -> str:
        if not t0 or not t1:
            return "-"
        return (
            datetime.fromtimestamp(t0 / 1000).strftime("%m-%d %H:%M")
            + " ~ "
            + datetime.fromtimestamp(t1 / 1000).strftime("%m-%d %H:%M")
        )
