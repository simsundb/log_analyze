"""HyFramework 应用参数配置警告分析器。

统计「没有配置指定的应用参数」的出现次数，帮助发现缺失的配置项。
"""
from __future__ import annotations

from typing import Any

from ...storage.query_engine import Filters, QueryEngine
from .service_call import ServiceCallAnalyzer


class ParamWarnAnalyzer:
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

    def summary(self, filters: Filters | None = None) -> dict[str, Any]:
        f = self._scope(filters)
        where, params = ServiceCallAnalyzer._ext_where(f, extra="d.kind='param_warn'")
        sql = (
            "SELECT COUNT(*) total, COUNT(DISTINCT d.param_name) distinct_params "
            "FROM entries e JOIN hyframework d ON d.entry_id = e.id "
            f"{where}"
        )
        with self._engine._conn() as c:
            row = c.execute(sql, params).fetchone()
        return {"total": row[0], "distinct_params": row[1]}

    def by_param(self, filters: Filters | None = None, limit: int = 30) -> list[dict[str, Any]]:
        f = self._scope(filters)
        where, params = ServiceCallAnalyzer._ext_where(f, extra="d.kind='param_warn'")
        sql = (
            "SELECT COALESCE(NULLIF(d.param_name,''),'(未知)') param, COUNT(*) n "
            "FROM entries e JOIN hyframework d ON d.entry_id = e.id "
            f"{where} GROUP BY d.param_name ORDER BY n DESC LIMIT ?"
        )
        with self._engine._conn() as c:
            return [dict(r) for r in c.execute(sql, params + [limit])]

    def timeline(self, filters: Filters | None = None, bucket: str = "hour") -> list[tuple[str, int]]:
        f = self._scope(filters)
        where, params = ServiceCallAnalyzer._ext_where(f, extra="d.kind='param_warn'")
        if bucket == "minute":
            fmt = "strftime('%Y-%m-%d %H:%M', e.ts_epoch/1000, 'unixepoch', 'localtime')"
        else:
            fmt = "strftime('%Y-%m-%d %H:00', e.ts_epoch/1000, 'unixepoch', 'localtime')"
        sql = (
            f"SELECT {fmt} t, COUNT(*) n FROM entries e "
            f"JOIN hyframework d ON d.entry_id = e.id {where} "
            "GROUP BY t ORDER BY t"
        )
        with self._engine._conn() as c:
            return [(r["t"], r["n"]) for r in c.execute(sql, params)]
