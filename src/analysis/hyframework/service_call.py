"""HyFramework 服务调用分析器。

针对 hy.framework 的 DEBUG 远程服务调用日志，分析各服务的调用次数、
耗时分布、慢调用等。
"""
from __future__ import annotations

from typing import Any

from ...storage.query_engine import Filters, QueryEngine


class ServiceCallAnalyzer:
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
        rows = self._by_app(f, limit=100000)
        total_calls = sum(r["calls"] for r in rows)
        latencies = []
        for r in rows:
            latencies.extend([r["avg_latency"]] * r["calls"])
        avg = sum(latencies) / len(latencies) if latencies else 0
        return {
            "total_apps": len(rows),
            "total_calls": total_calls,
            "avg_latency": avg,
            "max_latency": max((r["max_latency"] for r in rows), default=0),
        }

    # ------------------------------------------------------------------
    # 明细

    def by_app(self, filters: Filters | None = None, limit: int = 30) -> list[dict[str, Any]]:
        """按服务应用聚合调用次数/平均耗时/最大耗时。"""
        return self._by_app(self._scope(filters), limit=limit)

    def slow_calls(self, filters: Filters | None = None, min_ms: int = 1000, limit: int = 50) -> list[dict[str, Any]]:
        """慢调用：耗时超过 min_ms 的远程调用明细。"""
        f = self._scope(filters)
        where, params = self._ext_where(f, extra="d.kind='remote_call' AND d.call_latency >= ?")
        params.append(min_ms)
        sql = (
            "SELECT e.ts, d.service_app, d.call_latency "
            "FROM entries e JOIN hyframework d ON d.entry_id = e.id "
            f"{where} ORDER BY d.call_latency DESC LIMIT ?"
        )
        with self._engine._conn() as c:
            return [dict(r) for r in c.execute(sql, params + [limit])]

    # ------------------------------------------------------------------

    def _by_app(self, f: Filters, limit: int) -> list[dict[str, Any]]:
        where, params = self._ext_where(f, extra="d.kind='remote_call'")
        sql = (
            "SELECT COALESCE(NULLIF(d.service_app,''),'(未知)') app, "
            "COUNT(*) calls, COALESCE(AVG(d.call_latency),0) avg_latency, "
            "COALESCE(MAX(d.call_latency),0) max_latency "
            "FROM entries e JOIN hyframework d ON d.entry_id = e.id "
            f"{where} GROUP BY d.service_app "
            "ORDER BY calls DESC LIMIT ?"
        )
        with self._engine._conn() as c:
            return [dict(r) for r in c.execute(sql, params + [limit])]

    @staticmethod
    def _ext_where(f: Filters, extra: str) -> tuple[str, list[Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if f.file_ids:
            clauses.append("e.file_id IN (" + ",".join("?" * len(f.file_ids)) + ")")
            params.extend(f.file_ids)
        if f.time_start_epoch is not None:
            clauses.append("e.ts_epoch >= ?")
            params.append(f.time_start_epoch)
        if f.time_end_epoch is not None:
            clauses.append("e.ts_epoch < ?")
            params.append(f.time_end_epoch)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        where = where + " AND " + extra if where else " WHERE " + extra
        return where, params
