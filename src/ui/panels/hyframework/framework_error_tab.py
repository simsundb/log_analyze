"""HyFramework 错误分析 Tab。

「汇总」：统计卡片（错误总数 + 各类别计数）。
「明细」：错误类别分布图、按 URL 聚合、按消息聚合、错误列表。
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

_KIND_NAMES = {
    "req_error": "请求错误",
    "res_error": "资源错误",
    "json_error": "JSON错误",
    "error": "普通错误",
}


class FrameworkErrorTab(QWidget):
    def __init__(self, analyzers: HyFrameworkAnalyzers, parent=None):
        super().__init__(parent)
        self.analyzers = analyzers

        self.cards = StatsCards([
            ("错误总数", "-"),
            ("请求错误", "-"),
            ("资源错误", "-"),
            ("普通错误", "-"),
        ])

        self._kind_chart = ChartWidget()

        # 根因聚合表（重点：Caused by 最深层根因 + 触发SQL）
        self._root_table = DetailTableView([
            ("count", "次数", 80),
            ("root", "根因", 380),
            ("sql", "触发SQL", 360),
        ])

        self._url_table = DetailTableView([
            ("n", "次数", 80),
            ("url", "URL", 480),
        ])

        self._msg_table = DetailTableView([
            ("count", "次数", 80),
            ("msg", "错误消息", 480),
        ])

        self._list_table = DetailTableView([
            ("ts", "时间", 150),
            ("kind", "类型", 90),
            ("req_url", "URL", 220),
            ("err_msg", "错误消息", 320),
        ])

        self._stack_table = DetailTableView([
            ("line_no", "行号", 70),
            ("message", "内容", 700),
        ])

        top = QHBoxLayout()
        top.addWidget(self._kind_chart, 2)
        right = QVBoxLayout()
        right.addWidget(section_label("🎯 错误按 URL 聚合"))
        right.addWidget(self._url_table)
        top.addLayout(right, 3)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(8)
        lay.addWidget(self.cards)
        lay.addWidget(section_label("🔍 错误按根因聚合（Caused by 最深层，重点）"))
        lay.addWidget(self._root_table, 2)
        lay.addLayout(top, 3)
        lay.addWidget(section_label("🧩 错误按消息聚合"))
        lay.addWidget(self._msg_table, 2)
        lay.addWidget(section_label("📋 错误明细（双击查看完整堆栈）"))
        lay.addWidget(self._list_table, 2)
        lay.addWidget(section_label("🧾 完整堆栈"))
        lay.addWidget(self._stack_table, 2)

        self._list_table.doubleClicked.connect(self._on_double)

        self.refresh()

    def _on_double(self, index) -> None:
        row = self._list_table.source_row_for(index)
        data = getattr(self._list_table, "_current_rows", None)
        if not data or row >= len(data):
            return
        eid = data[row].get("id")
        if eid:
            rows = self.analyzers.error.stack(eid, limit=2000)
            self._stack_table.set_data(rows)

    def refresh(self) -> None:
        s = self.analyzers.error.summary()
        by_kind = {k: v for k, v in s["by_kind"]}
        self.cards.set_value(0, f"{s['total']:,}")
        self.cards.set_value(1, f"{by_kind.get('req_error', 0):,}")
        self.cards.set_value(2, f"{by_kind.get('res_error', 0):,}")
        self.cards.set_value(3, f"{by_kind.get('error', 0):,}")

        # 类别分布图
        if s["by_kind"]:
            labels = [_KIND_NAMES.get(k, k) for k, _ in s["by_kind"]]
            values = [v for _, v in s["by_kind"]]
            self._kind_chart.pie(labels, values, "错误类别分布")
        else:
            self._kind_chart.pie([], [], "错误类别分布")

        urls = self.analyzers.error.by_url(limit=20)
        self._url_table.set_data(urls)

        # 根因聚合（重点）
        roots = self.analyzers.error.by_root_cause(limit=20)
        self._root_table.set_data(roots)

        msgs = self.analyzers.error.by_errmsg(limit=20)
        self._msg_table.set_data(msgs)

        rows = self.analyzers.error.details(limit=200)
        # 补全显示字段：优先请求URL，其次服务URL/资源URL
        show_rows = []
        for r in rows:
            url = r.get("req_url") or r.get("json_service_url") or r.get("res_url") or ""
            show_rows.append({
                "id": r["id"],
                "ts": r["ts"],
                "kind": _KIND_NAMES.get(r["kind"], r["kind"]),
                "req_url": url,
                "err_msg": r.get("err_msg") or r.get("res_detail") or r.get("error_head") or "",
            })
        self._list_table._current_rows = rows
        self._list_table.set_data(show_rows)
        self._stack_table.clear()
