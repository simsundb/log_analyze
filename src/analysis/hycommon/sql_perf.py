"""SQL 性能分析器：慢 SQL 排行、耗时分布、接口/函数聚合。

每个查询都返回「汇总」(summary) + 「明细」(details) 两部分，
供界面 Tab 直接渲染。所有聚合在 SQLite 完成，Python 层不做遍历。
"""
from __future__ import annotations

import re
from typing import Any

from ...storage.query_engine import Filters, QueryEngine

# SQL 归一化：把字面量（数字、引号字符串）替换为占位符，
# 让同一条 SQL 的不同参数变体聚合到一组。
_STR_LIT = re.compile(r"'[^']*'")
_NUM_LIT = re.compile(r"\b\d+\b")


def normalize_sql(sql: str) -> str:
    s = _STR_LIT.sub("?", sql)
    s = _NUM_LIT.sub("?", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


# ---------------------------------------------------------------------------
# SQL 参数回填：把 SQL 里的 ? 占位符替换成具体参数，生成「带参数 SQL」供人工查看。
# 日志里参数以空格分隔保存，但日期时间值（如 2026-08-06 00:00:00.0）本身含空格，
# 直接按空格切分会错位，需先把日期时间识别为单个参数。
_DATETIME = re.compile(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(?:\.\d+)?")
_NUMERIC = re.compile(r"^-?\d+(?:\.\d+)?$")
_SENTINEL = "\x00"


def split_params(params: str) -> list[str]:
    """把空格分隔的参数列表切成单个参数；日期时间（含内部空格）作为一个整体。

    如 ``"0306% 2026-08-06 00:00:00.0 1"`` → ``["0306%", "2026-08-06 00:00:00.0", "1"]``。
    """
    if not params:
        return []
    # 先把日期时间内部空格换成哨兵字符，再按空格切分，最后还原
    s = _DATETIME.sub(lambda m: m.group(0).replace(" ", _SENTINEL), params)
    return [t.replace(_SENTINEL, " ") for t in s.split()]


def _quote_param(p: str) -> str:
    """数字原样返回，其余包单引号（转义内部单引号），便于阅读还原后的 SQL。"""
    if _NUMERIC.match(p):
        return p
    return "'" + p.replace("'", "''") + "'"


def sql_with_params(sql: str, params: str) -> str:
    """把 SQL 中的 ? 占位符逐个替换为具体参数，返回带参数 SQL。

    尽力而为：参数个数与占位符不一致时（日志参数被截断、或参数里仍含未识别
    的空格），在较短一侧停止，剩余 ? 保持原样；界面可同时展示原始参数串核对。
    """
    tokens = split_params(params)
    if not tokens:
        return sql
    it = iter(tokens)
    parts = sql.split("?")
    out = parts[0]
    for part in parts[1:]:
        try:
            p = next(it)
        except StopIteration:
            out += "?" + part
        else:
            out += _quote_param(p) + part
    return out


def _join_where(f: Filters) -> tuple[str, list[Any]]:
    """公共 WHERE：JOIN entries 后叠加用户筛选（文件/级别/时间/关键词）。"""
    clauses: list[str] = []
    params: list[Any] = []
    if f.file_ids:
        clauses.append("e.file_id IN (" + ",".join("?" * len(f.file_ids)) + ")")
        params.extend(f.file_ids)
    if f.levels:
        clauses.append("e.level IN (" + ",".join("?" * len(f.levels)) + ")")
        params.extend(f.levels)
    if f.time_start_epoch is not None:
        clauses.append("e.ts_epoch >= ?")
        params.append(f.time_start_epoch)
    if f.time_end_epoch is not None:
        clauses.append("e.ts_epoch < ?")
        params.append(f.time_end_epoch)
    if f.keyword:
        clauses.append("d.sql LIKE ?")
        params.append(f"%{f.keyword}%")
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    return where, params


class SqlPerfAnalyzer:
    def __init__(self, engine: QueryEngine):
        self._engine = engine
        self._file_ids: list[int] | None = None

    def set_scope(self, file_ids: list[int] | None) -> None:
        """Restrict subsequent queries to specific files (None = all)."""
        self._file_ids = file_ids

    def _scope(self, f: Filters | None) -> Filters:
        f = f or Filters()
        if self._file_ids:
            f.file_ids = self._file_ids
        return f

    # ------------------------------------------------------------------
    # 汇总

    def summary(self, filters: Filters | None = None) -> dict[str, Any]:
        """总体指标：SQL 调用数、平均/最大耗时、总返回行数、百分位。"""
        f = self._scope(filters)
        s = self._engine.sql_summary(f)
        pcts = self._engine.latency_percentiles(f)
        pct_map = {p: v for p, v in pcts}
        return {
            "total_calls": s.get("n", 0),
            "avg_latency": s.get("avg_latency", 0),
            "max_latency": s.get("max_latency", 0),
            "total_rows": s.get("total_rows", 0),
            "p50": pct_map.get(50, -1),
            "p90": pct_map.get(90, -1),
            "p95": pct_map.get(95, -1),
            "p99": pct_map.get(99, -1),
        }

    def slow_sql(self, filters: Filters | None = None, limit: int = 20) -> list[dict[str, Any]]:
        """慢 SQL 排行：按归一化 SQL 聚合，统计次数/平均/最大耗时。

        （归一化在 Python 层按 `d.sql` 做，因为 SQLite 内做正则成本高；
         SQL 行数通常远小于 entries 总数，这里先按原始 sql 聚合，再合并。）
        """
        f = self._scope(filters)
        where, params = _join_where(f)
        sql = (
            "SELECT d.sql, "
            "(SELECT d2.params FROM hycommon d2 JOIN entries e2 ON e2.id = d2.entry_id "
            " WHERE d2.sql = d.sql AND e2.file_id = e.file_id "
            "   AND d2.latency >= 0 "
            " ORDER BY d2.latency DESC LIMIT 1) AS sample_params, "
            # 同一归一化 SQL 会被不同参数执行多次，返回行数也随之不同——
            # 单纯累加（total_rows）会把「执行次数 × 单次行数」混在一起。
            # 额外给出单次最大行数及其对应参数，方便定位把结果集拉爆的那组入参。
            "(SELECT d2.params FROM hycommon d2 JOIN entries e2 ON e2.id = d2.entry_id "
            " WHERE d2.sql = d.sql AND e2.file_id = e.file_id "
            "   AND d2.row_count >= 0 "
            " ORDER BY d2.row_count DESC, d2.latency DESC LIMIT 1) AS max_rows_params, "
            "COUNT(*) calls, "
            "COALESCE(AVG(d.latency),0) avg_latency, "
            "COALESCE(MAX(d.latency),0) max_latency, "
            "COALESCE(SUM(d.row_count),0) total_rows, "
            "COALESCE(MAX(d.row_count),0) max_rows, "
            "COALESCE(AVG(d.row_count),0) avg_rows "
            "FROM entries e JOIN hycommon d ON d.entry_id = e.id "
            f"{where} AND d.latency >= 0 "
            "GROUP BY d.sql ORDER BY max_latency DESC"
        )
        with self._engine._conn() as c:
            rows = [dict(r) for r in c.execute(sql, params)]

        # 归一化合并：把同一 SQL 不同参数合并为一组
        merged: dict[str, dict[str, Any]] = {}
        for r in rows:
            key = normalize_sql(r["sql"])
            if key in merged:
                m = merged[key]
                m["calls"] += r["calls"]
                m["total_rows"] += r["total_rows"]
                m["max_latency"] = max(m["max_latency"], r["max_latency"])
                # 平均耗时按调用次数加权
                m["avg_latency"] = (
                    m["avg_latency"] * (m["calls"] - r["calls"])
                    + r["avg_latency"] * r["calls"]
                ) / m["calls"] if m["calls"] else 0
                # 平均返回行数同样按调用次数加权；最大行数取各变体最大值，
                # 并记录达到最大行数的那组入参。
                m["avg_rows"] = (
                    m["avg_rows"] * (m["calls"] - r["calls"])
                    + r["avg_rows"] * r["calls"]
                ) / m["calls"] if m["calls"] else 0
                if r["max_rows"] >= m["max_rows"]:
                    m["max_rows"] = r["max_rows"]
                    if r.get("max_rows_params"):
                        m["max_rows_params"] = r["max_rows_params"]
                m["sql"] = key
                m["sample"] = m.get("sample") or r["sql"]
                if not m.get("sample_params"):
                    m["sample_params"] = r.get("sample_params", "")
            else:
                merged[key] = {
                    "sql": key,
                    "sample": r["sql"],
                    "sample_params": r.get("sample_params", ""),
                    "max_rows_params": r.get("max_rows_params", ""),
                    "calls": r["calls"],
                    "avg_latency": r["avg_latency"],
                    "max_latency": r["max_latency"],
                    "total_rows": r["total_rows"],
                    "max_rows": r["max_rows"],
                    "avg_rows": r["avg_rows"],
                }
        return sorted(merged.values(), key=lambda x: x["max_latency"], reverse=True)[:limit]

    def latency_histogram(self, filters: Filters | None = None) -> list[tuple[str, int]]:
        """耗时分布直方图（毫秒分桶）。"""
        f = self._scope(filters)
        where, params = _join_where(f)
        sql = (
            "SELECT "
            "CASE "
            "  WHEN d.latency < 10 THEN '0-10ms' "
            "  WHEN d.latency < 50 THEN '10-50ms' "
            "  WHEN d.latency < 100 THEN '50-100ms' "
            "  WHEN d.latency < 500 THEN '100-500ms' "
            "  WHEN d.latency < 1000 THEN '500ms-1s' "
            "  WHEN d.latency < 5000 THEN '1-5s' "
            "  ELSE '>5s' END AS bucket, COUNT(*) n "
            "FROM entries e JOIN hycommon d ON d.entry_id = e.id "
            f"{where} AND d.latency >= 0 "
            "GROUP BY bucket ORDER BY MIN(d.latency)"
        )
        with self._engine._conn() as c:
            return [(r["bucket"], r["n"]) for r in c.execute(sql, params)]

    # ------------------------------------------------------------------
    # 明细

    def details(self, filters: Filters | None = None, limit: int = 500) -> list[dict[str, Any]]:
        """明细：最近 N 条 SQL 调用（含 SQL/耗时/行数/函数/URL/traceId）。"""
        return self._engine.sql_latency_rows(self._scope(filters), min_latency=0, limit=limit)

    def by_url(self, filters: Filters | None = None, limit: int = 30) -> list[dict[str, Any]]:
        """接口聚合（按 URL）。"""
        return self._engine.top_urls(self._scope(filters), limit=limit)

    def by_func(self, filters: Filters | None = None, limit: int = 30) -> list[dict[str, Any]]:
        """函数聚合（按调用函数）。"""
        return self._engine.top_funcs(self._scope(filters), limit=limit)
