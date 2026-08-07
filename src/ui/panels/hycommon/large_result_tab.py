"""大结果集分析 Tab。

「汇总」：统计卡片（大结果集总数/最大行数/累计行数）。
「明细」：超过阈值的大结果集查询列表。
"""
from __future__ import annotations

from PySide6.QtWidgets import QVBoxLayout, QLabel, QWidget

from ....analysis.hycommon import HyCommonAnalyzers
from ...common.detail_table_view import DetailTableView
from ...common.stats_cards import StatsCards


class LargeResultTab(QWidget):
    def __init__(self, analyzers: HyCommonAnalyzers, parent=None):
        super().__init__(parent)
        self.analyzers = analyzers

        self.cards = StatsCards([
            ("大结果集数", "-"),
            ("最大行数", "-"),
            ("累计行数", "-"),
        ])

        self._table = DetailTableView([
            ("ts", "时间", 150),
            ("threshold", "超过行数", 100),
            ("message", "警告消息", 600),
        ])

        lbl = QLabel("大结果集查询明细（返回行数超过阈值）")
        lbl.setStyleSheet("font-weight:600;")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(8)
        lay.addWidget(self.cards)
        lay.addWidget(lbl)
        lay.addWidget(self._table, 1)

        self.refresh()

    def refresh(self) -> None:
        s = self.analyzers.large.summary()
        self.cards.set_value(0, f"{s['total']:,}")
        self.cards.set_value(1, f"{s['max_rows']:,}")
        self.cards.set_value(2, f"{s['total_rows']:,}")

        rows = self.analyzers.large.details(limit=500)
        # 从消息中解析「超过N」填充 threshold 列
        import re

        for r in rows:
            m = re.search(r"超过(\d+)", r.get("message", "") or "")
            r["threshold"] = int(m.group(1)) if m else ""
        self._table.set_data(rows)
