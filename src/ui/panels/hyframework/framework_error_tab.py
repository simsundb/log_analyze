"""HyFramework 错误分析 Tab。

按维度分 Tab，避免页面拥挤：
  * 根因分析：错误类别分布 + 根因聚合（Caused by 最深层 + 触发 SQL）
  * 错误明细：按 URL 聚合 + 错误列表（双击查看完整堆栈）
  * 完整堆栈：双击明细后展示的完整堆栈
"""
from __future__ import annotations

from PySide6.QtWidgets import (
    QHBoxLayout,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ....analysis.hyframework import HyFrameworkAnalyzers
from ....analysis.hyframework.framework_error import clean_noise, extract_root_cause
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

        # ---------- 根因分析页 ----------
        self._kind_chart = ChartWidget()
        self._root_table = DetailTableView([
            ("count", "次数", 80),
            ("root", "根因", 400),
            ("sql", "触发SQL", 340),
        ])

        root_page = QWidget()
        rl = QVBoxLayout(root_page)
        rl.setContentsMargins(6, 6, 6, 6)
        rl.setSpacing(8)
        rl.addWidget(self.cards)
        chart_row = QHBoxLayout()
        chart_row.addWidget(section_label("错误类别分布"), 0)
        chart_row.addStretch(1)
        rl.addLayout(chart_row)
        rl.addWidget(self._kind_chart, 2)
        rl.addWidget(section_label("🔍 错误根因聚合（Caused by 最深层 + 触发 SQL）"))
        rl.addWidget(self._root_table, 3)

        # ---------- 错误明细页 ----------
        self._url_table = DetailTableView([
            ("n", "次数", 80),
            ("url", "URL", 520),
        ])
        self._list_table = DetailTableView([
            ("count", "次数", 70),
            ("ts", "时间", 150),
            ("kind", "类型", 90),
            ("req_url", "URL", 200),
            ("err_msg", "错误消息", 320),
        ])
        self._list_table.doubleClicked.connect(self._on_double)

        detail_page = QWidget()
        dl = QVBoxLayout(detail_page)
        dl.setContentsMargins(6, 6, 6, 6)
        dl.setSpacing(8)
        dl.addWidget(section_label("🎯 错误按 URL 聚合"))
        dl.addWidget(self._url_table, 1)
        dl.addWidget(section_label("📋 错误明细（按根因去重，双击查看完整堆栈）"))
        dl.addWidget(self._list_table, 3)

        # ---------- 完整堆栈页 ----------
        self._stack_table = DetailTableView([
            ("line_no", "行号", 70),
            ("message", "内容", 700),
        ])
        stack_page = QWidget()
        sl = QVBoxLayout(stack_page)
        sl.setContentsMargins(6, 6, 6, 6)
        sl.addWidget(section_label("🧾 完整堆栈（在错误明细页双击某条错误查看）"))
        sl.addWidget(self._stack_table)

        # 组装 Tab
        self._tabs = QTabWidget()
        self._tabs.addTab(root_page, "根因分析")
        self._tabs.addTab(detail_page, "错误明细")
        self._tabs.addTab(stack_page, "完整堆栈")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self._tabs)

        self.refresh()

    def _on_double(self, index) -> None:
        row = self._list_table.source_row_for(index)
        data = getattr(self._list_table, "_current_rows", None)
        if not data or row >= len(data):
            return
        eid = data[row].get("id")
        if eid:
            rows = self.analyzers.error.stack(eid, limit=5000)
            self._stack_table.set_data(rows)
            # 自动切到堆栈页
            for i in range(self._tabs.count()):
                if self._tabs.tabText(i) == "完整堆栈":
                    self._tabs.setCurrentIndex(i)
                    break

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

        # 根因聚合（重点）
        roots = self.analyzers.error.by_root_cause(limit=20)
        self._root_table.set_data(roots)

        urls = self.analyzers.error.by_url(limit=20)
        self._url_table.set_data(urls)

        rows = self.analyzers.error.details(limit=500)
        # 按根因去重：相同根因只保留一条代表错误，并统计出现次数
        # （扫描窗口有限，避免对每条错误都查一次堆栈）
        by_root: dict[str, dict] = {}
        for r in rows:
            stack = self.analyzers.error.stack(r["id"], limit=5000) if r["id"] else []
            msgs = [s.get("message", "") for s in stack]
            root = extract_root_cause(msgs)
            key = root if root else "（无根因）"
            if key not in by_root:
                url = r.get("req_url") or r.get("json_service_url") or r.get("res_url") or ""
                by_root[key] = {
                    "id": r["id"],
                    "count": 0,
                    "ts": r["ts"],
                    "kind": _KIND_NAMES.get(r["kind"], r["kind"]),
                    "req_url": clean_noise(url),
                    "err_msg": clean_noise(
                        r.get("err_msg") or r.get("res_detail") or r.get("error_head") or ""
                    ),
                }
            by_root[key]["count"] += 1

        list_rows = sorted(by_root.values(), key=lambda x: x["count"], reverse=True)
        self._list_table._current_rows = list(list_rows)
        self._list_table.set_data(list_rows)
        self._stack_table.clear()
