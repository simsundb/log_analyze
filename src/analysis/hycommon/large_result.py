"""大结果集分析器：返回行数超过阈值的查询识别。

汇总：大结果集总数、最大返回行数、涉及 SQL 数量。
明细：每条大结果集记录（SQL/行数/耗时/时间）。
"""
from __future__ import annotations

from typing import Any

from ...storage.query_engine import Filters, QueryEngine


class LargeResultAnalyzer:
    def __init__(self, engine: QueryEngine):
        self._engine = engine
        self._file_ids: list[int] | None = None

    def set_scope(self, file_ids: list[int] | None) -> None:
        self._file_ids = file_ids

    def _scope(self, f: Filters | None) -> Filters:
        f = f or Filters()
        if self._file_ids:
            f.file_ids = self._file_ids
        return f

    def summary(self, filters: Filters | None = None) -> dict[str, Any]:
        f = self._scope(filters)
        rows = self._engine.large_results(f, limit=100000)
        total = len(rows)
        # 从消息中解析「超过N」的行数阈值
        import re

        thresholds = []
        for r in rows:
            m = re.search(r"超过(\d+)", r.get("message", "") or "")
            if m:
                thresholds.append(int(m.group(1)))
        return {
            "total": total,
            "max_rows": max(thresholds) if thresholds else 0,
            "total_rows": sum(thresholds),
        }

    def details(self, filters: Filters | None = None, limit: int = 500) -> list[dict[str, Any]]:
        """大结果集明细。"""
        return self._engine.large_results(self._scope(filters), limit=limit)
