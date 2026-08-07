"""时序分析器：请求量随时间分布（按小时/分钟），识别峰值时段。

汇总：覆盖时间范围、总请求数、峰值时段。
明细：每个时间桶的请求数。
"""
from __future__ import annotations

from typing import Any

from ...storage.query_engine import Filters, QueryEngine


class TimeSeriesAnalyzer:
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
        t0, t1 = self._engine.time_range()
        total = self._engine.count(f)
        return {
            "total": total,
            "time_start": t0,
            "time_end": t1,
            "duration_sec": (t1 - t0) / 1000 if (t0 and t1) else 0,
        }

    # ------------------------------------------------------------------
    # 明细

    def requests_over_time(self, filters: Filters | None = None, bucket: str = "hour") -> list[tuple[str, int]]:
        """请求量时序（按小时/分钟）。所有 kind 计入（含堆栈行除外）。"""
        f = self._scope(filters)
        where, params = self._ts_where(f, extra="kind != 'stack_line'")
        if bucket == "minute":
            fmt = "strftime('%Y-%m-%d %H:%M', ts_epoch/1000, 'unixepoch', 'localtime')"
        else:
            fmt = "strftime('%Y-%m-%d %H:00', ts_epoch/1000, 'unixepoch', 'localtime')"
        sql = (
            f"SELECT {fmt} AS t, COUNT(*) n FROM entries "
            f"{where} "
            "GROUP BY t ORDER BY t"
        )
        with self._engine._conn() as c:
            return [(r["t"], r["n"]) for r in c.execute(sql, params)]

    def sql_over_time(self, filters: Filters | None = None, bucket: str = "hour") -> list[tuple[str, int, float]]:
        """SQL 调用时序（每桶调用数 + 平均耗时）。"""
        f = self._scope(filters)
        where, params = self._ts_where(f, extra="e.kind='dbcall'", prefix="e.")
        if bucket == "minute":
            fmt = "strftime('%Y-%m-%d %H:%M', e.ts_epoch/1000, 'unixepoch', 'localtime')"
        else:
            fmt = "strftime('%Y-%m-%d %H:00', e.ts_epoch/1000, 'unixepoch', 'localtime')"
        sql = (
            f"SELECT {fmt} AS t, COUNT(*) n, COALESCE(AVG(d.latency),0) avg_ms "
            "FROM entries e JOIN hycommon d ON d.entry_id = e.id "
            f"{where} "
            "GROUP BY t ORDER BY t"
        )
        with self._engine._conn() as c:
            return [(r["t"], r["n"], r["avg_ms"]) for r in c.execute(sql, params)]

    # ------------------------------------------------------------------

    @staticmethod
    def _ts_where(
        f: Filters, extra: str = "", prefix: str = ""
    ) -> tuple[str, list[Any]]:
        """构造 WHERE。``extra`` 为必选附加条件；``prefix`` 用于 entries 表列名前缀。"""
        clauses: list[str] = []
        params: list[Any] = []
        if f.file_ids:
            clauses.append(f"{prefix}file_id IN (" + ",".join("?" * len(f.file_ids)) + ")")
            params.extend(f.file_ids)
        if f.time_start_epoch is not None:
            clauses.append(f"{prefix}ts_epoch >= ?")
            params.append(f.time_start_epoch)
        if f.time_end_epoch is not None:
            clauses.append(f"{prefix}ts_epoch < ?")
            params.append(f.time_end_epoch)
        if f.keyword:
            clauses.append(f"{prefix}message LIKE ?")
            params.append(f"%{f.keyword}%")
        if extra:
            clauses.append(extra)
        return (" WHERE " + " AND ".join(clauses)) if clauses else "", params
