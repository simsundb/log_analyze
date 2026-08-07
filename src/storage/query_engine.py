"""Read-only query helpers over an indexed database.

All analysis/UI queries go through here so filtering logic lives in one place.
The engine opens its own short-lived read-only connection per query batch;
callers pass filters and get plain dicts/lists back.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class Filters:
    """Common filters shared by the raw-log viewer and analyzers."""

    levels: Optional[list[str]] = None
    kinds: Optional[list[str]] = None
    #: restrict to specific file ids (from the ``files`` table); None = all
    file_ids: Optional[list[int]] = None
    time_start_epoch: Optional[int] = None
    time_end_epoch: Optional[int] = None
    keyword: str = ""
    #: SQL LIKE pattern against message/raw
    message_like: str = ""
    #: maximum number of rows to return; None for unlimited
    limit: Optional[int] = None
    offset: int = 0
    #: column to order by ("" = default file/line order)
    order_by: str = ""

    @property
    def is_active(self) -> bool:
        return bool(
            self.levels
            or self.kinds
            or self.file_ids
            or self.time_start_epoch is not None
            or self.time_end_epoch is not None
            or self.keyword
            or self.message_like
        )


def _where(f: Filters, prefix: str = "") -> tuple[str, list[Any]]:
    """Build WHERE from filters. ``prefix`` qualifies column names (e.g. "e.")
    for queries that join entries and need disambiguation."""
    clauses: list[str] = []
    params: list[Any] = []
    if f.levels:
        clauses.append(f"{prefix}level IN (" + ",".join("?" * len(f.levels)) + ")")
        params.extend(f.levels)
    if f.kinds:
        clauses.append(f"{prefix}kind IN (" + ",".join("?" * len(f.kinds)) + ")")
        params.extend(f.kinds)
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
        clauses.append(f"({prefix}message LIKE ? OR {prefix}raw LIKE ?)")
        params.append(f"%{f.keyword}%")
        params.append(f"%{f.keyword}%")
    if f.message_like:
        clauses.append(f"{prefix}message LIKE ?")
        params.append(f.message_like)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    return where, params


def _where_ext(
    f: Filters, extra: str, prefix: str = ""
) -> tuple[str, list[Any]]:
    """Combined WHERE for queries that add a mandatory extra clause.

    ``extra`` must not contain the word WHERE (e.g. ``"e.kind='dbcall'"``).
    ``prefix`` qualifies filter columns for joined queries.
    """
    where, params = _where(f, prefix=prefix)
    if where:
        return f"{where} AND {extra}", params
    return f" WHERE {extra}", params


class QueryEngine:
    def __init__(self, db_path: str):
        self.db_path = db_path

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        return conn

    # --------------------------------------------------------------

    def count(self, filters: Optional[Filters] = None) -> int:
        f = filters or Filters()
        where, params = _where(f)
        with self._conn() as c:
            return c.execute(f"SELECT COUNT(*) FROM entries{where}", params).fetchone()[0]

    def level_counts(self, filters: Optional[Filters] = None) -> list[tuple[str, int]]:
        f = filters or Filters()
        where, params = _where(f)
        with self._conn() as c:
            return [
                (r["level"], r["n"])
                for r in c.execute(
                    f"SELECT level, COUNT(*) n FROM entries{where} "
                    "GROUP BY level ORDER BY n DESC",
                    params,
                )
            ]

    def kind_counts(self, filters: Optional[Filters] = None) -> list[tuple[str, int]]:
        f = filters or Filters()
        where, params = _where(f)
        with self._conn() as c:
            return [
                (r["kind"], r["n"])
                for r in c.execute(
                    f"SELECT kind, COUNT(*) n FROM entries{where} "
                    "GROUP BY kind ORDER BY n DESC",
                    params,
                )
            ]

    def time_range(self, filters: Optional[Filters] = None) -> tuple[Optional[int], Optional[int]]:
        f = filters or Filters()
        where, params = _where(f)
        with self._conn() as c:
            row = c.execute(
                f"SELECT MIN(ts_epoch), MAX(ts_epoch) FROM entries{where}",
                params,
            ).fetchone()
        return row[0], row[1]

    def total_bytes(self) -> int:
        with self._conn() as c:
            return c.execute("SELECT COALESCE(SUM(size),0) FROM files").fetchone()[0]

    def file_count(self) -> int:
        with self._conn() as c:
            return c.execute("SELECT COUNT(*) FROM files").fetchone()[0]

    def files(self) -> list[dict[str, Any]]:
        """List all indexed files with their id, path, size and entry count."""
        with self._conn() as c:
            return [
                dict(r)
                for r in c.execute(
                    "SELECT f.id, f.path, f.size, f.parser_name, "
                    "COUNT(e.id) AS entries "
                    "FROM files f LEFT JOIN entries e ON e.file_id = f.id "
                    "GROUP BY f.id ORDER BY f.path"
                )
            ]

    # --------------------------------------------------------------
    # Raw browsing

    def page(
        self,
        filters: Optional[Filters] = None,
        order: str = "ASC",
    ) -> list[dict[str, Any]]:
        f = filters or Filters()
        where, params = _where(f)
        # 白名单校验排序列，防止注入
        _ALLOWED_ORDER = {"ts_epoch", "line_no", "id", "level", "thread", "logger", "kind"}
        if f.order_by in _ALLOWED_ORDER:
            order_col = f.order_by
        else:
            order_col = "ts_epoch"
            order = "ASC"
        order = "ASC" if order.upper() == "ASC" else "DESC"
        # ``id`` tiebreaker keeps OFFSET pagination stable on equal timestamps.
        sql = (
            f"SELECT id, line_no, ts, level, thread, logger, kind, message, "
            f"raw FROM entries{where} ORDER BY {order_col} {order}, id {order} "
        )
        if f.limit is not None:
            sql += "LIMIT ? OFFSET ?"
            params += [f.limit, f.offset]
        with self._conn() as c:
            return [dict(r) for r in c.execute(sql, params)]

    def max_line_no(self, filters: Optional[Filters] = None) -> int:
        f = filters or Filters()
        where, params = _where(f)
        with self._conn() as c:
            return c.execute(
                f"SELECT COALESCE(MAX(line_no),0) FROM entries{where}", params
            ).fetchone()[0]

    def min_line_no(self, filters: Optional[Filters] = None) -> int:
        f = filters or Filters()
        where, params = _where(f)
        with self._conn() as c:
            return c.execute(
                f"SELECT COALESCE(MIN(line_no),0) FROM entries{where}", params
            ).fetchone()[0]

    # --------------------------------------------------------------
    # Analysis (HyCommon structured fields live in the extend table)

    def sql_latency_rows(
        self,
        filters: Optional[Filters] = None,
        min_latency: int = 0,
        limit: int = 1000,
    ) -> list[dict[str, Any]]:
        """Recent DBCall rows with latency >= min_latency, newest first."""
        f = filters or Filters()
        where, params = _where_ext(f, "e.kind='dbcall' AND d.latency >= ?")
        params = params + [min_latency]
        sql = (
            "SELECT e.id, e.ts, e.level, e.message, "
            "d.latency, d.row_count, d.params, d.call_func, d.api_url, d.trace_id, d.sql "
            "FROM entries e JOIN hycommon d ON d.entry_id = e.id"
            f"{where}"
            " ORDER BY d.latency DESC LIMIT ?"
        )
        params = params + [limit]
        with self._conn() as c:
            return [dict(r) for r in c.execute(sql, params)]

    def sql_summary(self, filters: Optional[Filters] = None) -> dict[str, Any]:
        f = filters or Filters()
        where, params = _where_ext(f, "e.kind='dbcall'")
        sql = (
            "SELECT COUNT(*) n, COALESCE(AVG(d.latency),0) avg_latency, "
            "COALESCE(MAX(d.latency),0) max_latency, "
            "COALESCE(SUM(d.row_count),0) total_rows "
            "FROM entries e JOIN hycommon d ON d.entry_id = e.id"
            f"{where}"
        )
        with self._conn() as c:
            row = c.execute(sql, params).fetchone()
        return dict(row) if row else {}

    def latency_percentiles(self, filters: Optional[Filters] = None) -> list[tuple[int, int]]:
        """(percentile, latency) pairs for 50/90/95/99.

        Uses ``COUNT`` + ``ORDER BY ... LIMIT 1 OFFSET`` which the SQLite
        engine resolves with a merge walk — no full column load.
        """
        f = filters or Filters()
        where, params = _where_ext(f, "e.kind='dbcall'")
        with self._conn() as c:
            total = c.execute(
                f"SELECT COUNT(*) FROM entries e JOIN hycommon d "
                f"ON d.entry_id = e.id{where}",
                params,
            ).fetchone()[0]
            if total == 0:
                return []
            out = []
            for pct in (50, 90, 95, 99):
                off = max(int(total * pct / 100.0) - 1, 0)
                row = c.execute(
                    f"SELECT d.latency FROM entries e JOIN hycommon d "
                    f"ON d.entry_id = e.id{where} "
                    "ORDER BY d.latency LIMIT 1 OFFSET ?",
                    params + [off],
                ).fetchone()
                out.append((pct, row[0] if row else -1))
            return out

    def top_urls(
        self,
        filters: Optional[Filters] = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        f = filters or Filters()
        where, params = _where_ext(f, "e.kind='dbcall'")
        sql = (
            "SELECT COALESCE(NULLIF(d.api_url,''),'(none)') url, COUNT(*) calls, "
            "COALESCE(AVG(d.latency),0) avg_latency, COALESCE(MAX(d.latency),0) max_latency, "
            "COALESCE(SUM(d.row_count),0) total_rows "
            "FROM entries e JOIN hycommon d ON d.entry_id = e.id"
            f"{where}"
            " GROUP BY url ORDER BY calls DESC LIMIT ?"
        )
        with self._conn() as c:
            return [dict(r) for r in c.execute(sql, params + [limit])]

    def top_funcs(
        self,
        filters: Optional[Filters] = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        f = filters or Filters()
        where, params = _where_ext(f, "e.kind='dbcall'")
        sql = (
            "SELECT COALESCE(NULLIF(d.call_func,''),'(none)') func, COUNT(*) calls, "
            "COALESCE(AVG(d.latency),0) avg_latency, COALESCE(MAX(d.latency),0) max_latency "
            "FROM entries e JOIN hycommon d ON d.entry_id = e.id"
            f"{where}"
            " GROUP BY func ORDER BY calls DESC LIMIT ?"
        )
        with self._conn() as c:
            return [dict(r) for r in c.execute(sql, params + [limit])]

    def large_results(
        self,
        filters: Optional[Filters] = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        f = filters or Filters()
        where, params = _where_ext(f, "kind='large_result'")
        sql = (
            "SELECT id, ts, level, message, raw FROM entries"
            f"{where}"
            " ORDER BY ts_epoch DESC LIMIT ?"
        )
        with self._conn() as c:
            return [dict(r) for r in c.execute(sql, params + [limit])]

    def errors(
        self,
        filters: Optional[Filters] = None,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        f = filters or Filters()
        where, params = _where_ext(f, "kind='error'")
        sql = (
            "SELECT id, ts, level, message, raw FROM entries"
            f"{where}"
            " ORDER BY ts_epoch DESC LIMIT ?"
        )
        with self._conn() as c:
            return [dict(r) for r in c.execute(sql, params + [limit])]

    def error_stacks(
        self, error_id: int, limit: int = 1000
    ) -> list[dict[str, Any]]:
        with self._conn() as c:
            return [
                dict(r)
                for r in c.execute(
                    "SELECT id, line_no, message, raw FROM entries "
                    "WHERE error_id=? ORDER BY line_no LIMIT ?",
                    (error_id, limit),
                )
            ]

    def error_groups(self, filters: Optional[Filters] = None, limit: int = 100) -> list[dict[str, Any]]:
        """Group ERROR entries by their first message line + count stacks."""
        f = filters or Filters()
        # self-join means filter columns must be qualified on e
        where, params = _where_ext(f, "e.kind='error'", prefix="e.")
        sql = (
            "SELECT e.id, e.ts, e.message, COUNT(s.id) AS stack_lines "
            "FROM entries e LEFT JOIN entries s ON s.error_id = e.id "
            "AND s.id <> e.id "
            f"{where} GROUP BY e.id "
            "ORDER BY stack_lines DESC LIMIT ?"
        )
        with self._conn() as c:
            return [dict(r) for r in c.execute(sql, params + [limit])]
