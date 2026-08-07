"""HyFramework 错误分析器。

hy.framework 的错误有四种结构化形式：请求错误(req_error)、资源请求错误
(res_error)、结构化 JSON 错误(json_error)、普通 ERROR(error)。
按错误类别、URL、异常类型等维度聚合。
"""
from __future__ import annotations

import re
from typing import Any

from ...storage.query_engine import Filters, QueryEngine
from .service_call import ServiceCallAnalyzer


class FrameworkErrorAnalyzer:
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
        where, params = ServiceCallAnalyzer._ext_where(
            f, extra="d.kind IN ('req_error','res_error','json_error','error')"
        )
        sql = (
            "SELECT COUNT(*) total FROM entries e "
            "JOIN hyframework d ON d.entry_id = e.id "
            f"{where}"
        )
        with self._engine._conn() as c:
            total = c.execute(sql, params).fetchone()[0]
        # 各类别计数
        kinds = self.by_kind(f)
        return {
            "total": total,
            "by_kind": kinds,
        }

    def by_kind(self, filters: Filters | None = None) -> list[tuple[str, int]]:
        """错误按类别计数。"""
        f = self._scope(filters)
        where, params = ServiceCallAnalyzer._ext_where(
            f, extra="d.kind IN ('req_error','res_error','json_error','error')"
        )
        sql = (
            "SELECT d.kind, COUNT(*) n FROM entries e "
            "JOIN hyframework d ON d.entry_id = e.id "
            f"{where} GROUP BY d.kind ORDER BY n DESC"
        )
        with self._engine._conn() as c:
            return [(r["kind"], r["n"]) for r in c.execute(sql, params)]

    # ------------------------------------------------------------------
    # 明细

    def details(self, filters: Filters | None = None, limit: int = 200) -> list[dict[str, Any]]:
        """错误明细（按类别 + URL + 消息）。"""
        f = self._scope(filters)
        where, params = ServiceCallAnalyzer._ext_where(
            f, extra="d.kind IN ('req_error','res_error','json_error','error')"
        )
        sql = (
            "SELECT e.id, e.ts, d.kind, d.req_url, d.err_msg, d.res_url, "
            "d.res_detail, d.json_service_url, d.json_err_msg, d.error_head "
            "FROM entries e JOIN hyframework d ON d.entry_id = e.id "
            f"{where} ORDER BY e.ts_epoch DESC LIMIT ?"
        )
        with self._engine._conn() as c:
            return [dict(r) for r in c.execute(sql, params + [limit])]

    def by_url(self, filters: Filters | None = None, limit: int = 20) -> list[dict[str, Any]]:
        """按请求/资源 URL 聚合错误次数。"""
        f = self._scope(filters)
        where, params = ServiceCallAnalyzer._ext_where(
            f, extra="d.kind IN ('req_error','res_error','json_error')"
        )
        sql = (
            "SELECT COALESCE(NULLIF(d.req_url,''), NULLIF(d.res_url,''), "
            "NULLIF(d.json_service_url,''), '(未知)') url, "
            "COUNT(*) n FROM entries e JOIN hyframework d ON d.entry_id = e.id "
            f"{where} GROUP BY url ORDER BY n DESC LIMIT ?"
        )
        with self._engine._conn() as c:
            return [dict(r) for r in c.execute(sql, params + [limit])]

    def by_errmsg(self, filters: Filters | None = None, limit: int = 20) -> list[dict[str, Any]]:
        """按错误消息聚合（归一化：去掉数字/实例细节）。"""
        f = self._scope(filters)
        rows = self.details(f, limit=5000)
        # 归一化消息：截取异常类型/关键词
        agg: dict[str, dict[str, Any]] = {}
        for r in rows:
            msg = r.get("err_msg") or r.get("res_detail") or r.get("error_head") or ""
            key = _normalize_err(msg)
            if key not in agg:
                agg[key] = {"msg": key, "count": 0, "sample": msg[:200]}
            agg[key]["count"] += 1
        return sorted(agg.values(), key=lambda x: x["count"], reverse=True)[:limit]

    def stack(self, error_id: int, limit: int = 2000) -> list[dict[str, Any]]:
        """取一条错误的完整堆栈（头部 + 所有堆栈行）。"""
        return self._engine.error_stacks(error_id, limit=limit)

    def groups(self, filters: Filters | None = None, limit: int = 20) -> list[dict[str, Any]]:
        """错误分组：按 error_head 聚合 + 堆栈行数。"""
        f = self._scope(filters)
        err_f = Filters(
            levels=f.levels,
            kinds=["error", "req_error", "res_error", "json_error"],
            file_ids=f.file_ids,
            time_start_epoch=f.time_start_epoch,
            time_end_epoch=f.time_end_epoch,
            keyword=f.keyword,
        )
        return self._engine.error_groups(err_f, limit=limit)


def _normalize_err(msg: str) -> str:
    """从错误消息中提取可聚合的关键词（异常类型/摘要），归一化数字。"""
    msg = re.sub(r"\b\d+\b", "#", msg)
    msg = re.sub(r"[\"'][^\"']*[\"']", "'?'", msg)
    # 提取第一行或最长的一句话
    if len(msg) > 120:
        msg = msg[:120] + "..."
    return msg
