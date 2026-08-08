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
            "d.res_detail, d.json_service_url, d.json_err_msg, d.error_head, "
            "d.top_exception, d.root_cause, d.trigger_sql "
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
        """按错误消息聚合（归一化：去掉数字/实例细节/噪声）。"""
        f = self._scope(filters)
        rows = self.details(f, limit=5000)
        agg: dict[str, dict[str, Any]] = {}
        for r in rows:
            msg = r.get("err_msg") or r.get("res_detail") or r.get("error_head") or ""
            key = _normalize_err(clean_noise(msg))
            if key not in agg:
                agg[key] = {"msg": key, "count": 0, "sample": clean_noise(msg)[:200]}
            agg[key]["count"] += 1
        return sorted(agg.values(), key=lambda x: x["count"], reverse=True)[:limit]

    def by_root_cause(self, filters: Filters | None = None, limit: int = 20) -> list[dict[str, Any]]:
        """按错误根因聚合。

        解析阶段已把每块错误的「最深层 Caused by / 异常行」清洗后写入
        ``root_cause`` 列，这里直接 GROUP BY 该列即可，无需再逐条重读
        5000 行堆栈。同时取该根因下第一条触发 SQL（``trigger_sql``）。
        """
        f = self._scope(filters)
        where, params = ServiceCallAnalyzer._ext_where(
            f, extra="d.kind IN ('req_error','res_error','json_error','error')"
        )
        sql = (
            "SELECT COALESCE(NULLIF(d.root_cause,''), '（无根因）') root, "
            "COUNT(*) n, "
            "MIN(CASE WHEN d.trigger_sql != '' THEN d.trigger_sql END) sql "
            "FROM entries e JOIN hyframework d ON d.entry_id = e.id "
            f"{where} GROUP BY root ORDER BY n DESC LIMIT ?"
        )
        with self._engine._conn() as c:
            rows = c.execute(sql, params + [limit])
            return [
                {"root": r["root"], "count": r["n"], "sql": (r["sql"] or "")[:300]}
                for r in rows
            ]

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


def extract_sql(stack_lines: list[str]) -> str:
    """从堆栈中捕获触发错误的 SQL 语句。

    规则：取 ``Caused by: ... SQLGrammarException: JDBC exception executing
    SQL [<sql>]`` 或 ``Caused by: ErrorCode : ..., Sql = <sql>`` 里的 SQL。
    同一错误的多层 Caused by 中取第一条含 SQL 的。
    """
    for line in stack_lines:
        line = line.strip()
        if not line.startswith("Caused by:"):
            continue
        body = line[len("Caused by:"):].strip()
        # 形式1: SQLGrammarException: JDBC exception executing SQL [xxx]
        m = re.search(r"executing SQL \[(.*?)\](?:$|\[)", body, re.S)
        if m and m.group(1).strip():
            return m.group(1).strip()
        # 形式2: ErrorCode : xxx, Sql = xxx, Error Msg = ...
        m = re.search(r"Sql\s*=\s*(.*?), Error Msg\s*=", body, re.S)
        if m and m.group(1).strip():
            return m.group(1).strip()
    return ""


def clean_noise(msg: str) -> str:
    """清洗日志中的噪声占位符：\\N、???N/A、???数字、IP:端口 等。

    这些是 GaussDB 驱动/连接信息，对分析根因无意义。
    """
    msg = re.sub(r"\?\?\?N/A", "", msg)
    msg = re.sub(r"\?\?\?\d+", "", msg)
    msg = msg.replace("\\N", " ")
    # 去掉 [ip:port/ip:port] 连接信息
    msg = re.sub(r"\[\d+\.\d+\.\d+\.\d+:\d+[/\d\.:]*\]", "", msg)
    # 去掉独立的 ip:port
    msg = re.sub(r"\d+\.\d+\.\d+\.\d+:\d+", "", msg)
    msg = re.sub(r"\s+", " ", msg).strip()
    return msg


def extract_root_cause(stack_lines: list[str]) -> str:
    """从完整堆栈中提取根因。

    规则：取「最后一层 Caused by」作为根因（最深层才是真正问题，
    如表不存在 / 权限不足 / SQL 错误）。若没有 Caused by，则回退到
    错误头部消息。对 GaussDB 的 ErrorCode / PSQLException 根因，
    提取其中的 ``ERROR: ...`` / ``Error Msg = ...`` 作为可读错误原因。
    """
    caused_rows: list[str] = []
    for line in stack_lines:
        line = line.strip()
        if line.startswith("Caused by:"):
            caused_rows.append(clean_noise(line[len("Caused by:"):].strip()))
    if caused_rows:
        raw = caused_rows[-1]
        # GaussDB ERROR: xxx 根因
        m = re.search(r"ERROR:\s*(.*)$", raw)
        if m and m.group(1).strip():
            return m.group(1).strip()[:200]
        # ErrorCode 根因：Error Msg = xxx
        m = re.search(r"Error Msg\s*=\s*(.*)$", raw)
        if m and m.group(1).strip():
            return m.group(1).strip()[:200]
        return raw[:200]
    # 无 Caused by：回退到错误头（堆栈首行）
    if stack_lines:
        head = clean_noise(stack_lines[0].strip())
        # 若是 JSON，取 errMsg
        if head.startswith("{"):
            import json as _json

            try:
                data = _json.loads(head)
                if isinstance(data, dict) and data.get("errMsg"):
                    head = str(data["errMsg"])
            except Exception:
                pass
        return head[:200]
    return ""


def _normalize_err(msg: str) -> str:
    """从错误消息中提取可聚合的关键词（异常类型/摘要），归一化数字。"""
    msg = re.sub(r"\b\d+\b", "#", msg)
    msg = re.sub(r"[\"'][^\"']*[\"']", "'?'", msg)
    # 提取第一行或最长的一句话
    if len(msg) > 120:
        msg = msg[:120] + "..."
    return msg
