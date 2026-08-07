"""错误分析 Tab。

「汇总」：统计卡片（错误总数/堆栈行数）。
「明细」：错误类型分布饼图、错误分组列表（每条错误 + 堆栈行数）、
         双击错误分组 → 下方显示完整堆栈。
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


class ErrorTab(QWidget):
    def __init__(self, analyzers: HyCommonAnalyzers, parent=None):
        super().__init__(parent)
        self.analyzers = analyzers

        self.cards = StatsCards([
            ("错误总数", "-"),
            ("堆栈行数", "-"),
        ])

        self._type_chart = ChartWidget()

        self._type_table = DetailTableView([
            ("count", "次数", 90),
            ("type", "错误类型", 320),
            ("sample", "示例消息", 380),
        ])

        self._group_table = DetailTableView([
            ("stack_lines", "堆栈行数", 90),
            ("ts", "时间", 150),
            ("message", "错误消息", 420),
        ])

        self._stack_table = DetailTableView([
            ("line_no", "行号", 70),
            ("message", "内容", 700),
        ])

        type_lbl = QLabel("错误类型分布（按异常类型聚合）")
        type_lbl.setStyleSheet("font-weight:600;")
        group_lbl = QLabel("错误分组（双击查看完整堆栈）")
        group_lbl.setStyleSheet("font-weight:600;")
        stack_lbl = QLabel("完整堆栈")
        stack_lbl.setStyleSheet("font-weight:600;")

        top = QHBoxLayout()
        top.addWidget(self._type_chart, 2)
        right = QVBoxLayout()
        right.addWidget(type_lbl)
        right.addWidget(self._type_table)
        top.addLayout(right, 3)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(8)
        lay.addWidget(self.cards)
        lay.addLayout(top, 3)
        lay.addWidget(group_lbl)
        lay.addWidget(self._group_table, 2)
        lay.addWidget(stack_lbl)
        lay.addWidget(self._stack_table, 2)

        self._group_table.doubleClicked.connect(self._on_group_double)
        self.refresh()

    def _on_group_double(self, index) -> None:
        row = index.row()
        data = getattr(self._group_table, "_current_rows", None)
        if not data or row >= len(data):
            return
        gid = data[row].get("id")
        if gid:
            stacks = self.analyzers.error.stack(gid, limit=2000)
            self._stack_table.set_data(stacks)

    def refresh(self) -> None:
        s = self.analyzers.error.summary()
        self.cards.set_value(0, f"{s['total']:,}")
        self.cards.set_value(1, f"{s['stack_lines']:,}")

        by_type = self.analyzers.error.by_type(limit=20)
        self._type_table.set_data(by_type)
        if by_type:
            self._type_chart.pie(
                [t["type"][:20] for t in by_type[:8]],
                [t["count"] for t in by_type[:8]],
                "错误类型分布",
            )

        groups = self.analyzers.error.groups(limit=50)
        self._group_table._current_rows = groups
        self._group_table.set_data(groups)
        self._stack_table.clear()
