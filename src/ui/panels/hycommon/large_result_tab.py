"""大结果集分析 Tab。

「汇总」：统计卡片（大结果集总数/最大行数/累计行数）。
「明细」：超过阈值的大结果集查询列表，支持按「最低行数」过滤。
"""
from __future__ import annotations

import re

from PySide6.QtWidgets import QVBoxLayout, QWidget

from ....analysis.hycommon import HyCommonAnalyzers
from ...common.detail_table_view import DetailTableView, section_label
from ...common.filter_bar import FilterBar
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

        self._filter = FilterBar("只显示超过行数", suffix=" 行", default=1000)
        self._filter.changed.connect(self.refresh)

        self._table = DetailTableView([
            ("ts", "时间", 150),
            ("threshold", "超过行数", 100),
            ("message", "警告消息", 600),
        ])

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(8)
        lay.addWidget(self.cards)
        lay.addWidget(self._filter)
        lay.addWidget(section_label("📦 大结果集查询明细（返回行数超过阈值）"))
        lay.addWidget(self._table, 1)

        self.refresh()

    def refresh(self) -> None:
        rows = self.analyzers.large.details(limit=2000)
        # 从消息中解析「超过N」填充 threshold 列
        for r in rows:
            m = re.search(r"超过(\d+)", r.get("message", "") or "")
            r["threshold"] = int(m.group(1)) if m else 0

        # 按阈值过滤
        min_rows = self._filter.threshold()
        if min_rows is not None:
            rows = [r for r in rows if r["threshold"] >= min_rows]

        self._table.set_data(rows)
        # 统计卡片基于过滤后的数据
        self.cards.set_value(0, f"{len(rows):,}")
        self.cards.set_value(1, f"{max((r['threshold'] for r in rows), default=0):,}")
        self.cards.set_value(2, f"{sum(r['threshold'] for r in rows):,}")
