"""接口/服务分析器：按接口 URL 聚合调用次数、耗时，识别热点接口。

汇总：接口总数、总调用数、平均耗时 Top 接口。
明细：每个接口的调用次数/平均/最大耗时/总返回行数，可按调用次数或耗时排序。
"""
from __future__ import annotations

from typing import Any

from ...storage.query_engine import Filters, QueryEngine


class ServiceStatsAnalyzer:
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

    # ------------------------------------------------------------------
    # 汇总

    def summary(self, filters: Filters | None = None) -> dict[str, Any]:
        f = self._scope(filters)
        urls = self._engine.top_urls(f, limit=100000)
        total_calls = sum(u["calls"] for u in urls)
        total_latency = sum(u["avg_latency"] * u["calls"] for u in urls)
        total_rows = sum(u["total_rows"] for u in urls)
        return {
            "total_urls": len(urls),
            "total_calls": total_calls,
            "total_rows": total_rows,
            "overall_avg_latency": total_latency / total_calls if total_calls else 0,
            "max_latency": max((u["max_latency"] for u in urls), default=0),
        }

    # ------------------------------------------------------------------
    # 明细

    def by_calls(self, filters: Filters | None = None, limit: int = 50) -> list[dict[str, Any]]:
        """接口按调用次数排序（热点接口）。"""
        urls = self._engine.top_urls(self._scope(filters), limit=limit)
        return urls

    def by_latency(self, filters: Filters | None = None, limit: int = 50) -> list[dict[str, Any]]:
        """接口按平均耗时排序（最慢接口）。"""
        urls = self._engine.top_urls(self._scope(filters), limit=100000)
        urls.sort(key=lambda u: u["avg_latency"], reverse=True)
        return urls[:limit]

    def url_details(
        self, url: str, filters: Filters | None = None, limit: int = 200
    ) -> list[dict[str, Any]]:
        """单接口明细：属于该 URL 的所有 SQL 调用。"""
        f = self._scope(filters)
        where, params = self._url_where(f, url)
        sql = (
            "SELECT e.ts, d.latency, d.row_count, d.call_func, d.trace_id, d.sql "
            "FROM entries e JOIN hycommon d ON d.entry_id = e.id "
            f"{where} ORDER BY d.latency DESC LIMIT ?"
        )
        with self._engine._conn() as c:
            return [dict(r) for r in c.execute(sql, params + [limit])]

    # ------------------------------------------------------------------

    @staticmethod
    def _url_where(f: Filters, url: str) -> tuple[str, list[Any]]:
        clauses = ["d.api_url = ?"]
        params: list[Any] = [url]
        if f.file_ids:
            clauses.append("e.file_id IN (" + ",".join("?" * len(f.file_ids)) + ")")
            params.extend(f.file_ids)
        if f.time_start_epoch is not None:
            clauses.append("e.ts_epoch >= ?")
            params.append(f.time_start_epoch)
        if f.time_end_epoch is not None:
            clauses.append("e.ts_epoch < ?")
            params.append(f.time_end_epoch)
        return " WHERE " + " AND ".join(clauses), params
