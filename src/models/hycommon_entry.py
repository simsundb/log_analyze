"""HyCommon-specific log entry with structured SQL call fields."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .log_entry import LogEntry


@dataclass
class HyCommonEntry(LogEntry):
    """One parsed HyCommon log line.

    For ``#M:DBCall#`` lines the structured fields (sql, latency, ...) are
    populated; for plain warning/error lines only the base fields are set and
    :attr:`kind` tells what the message was.
    """

    #: what kind of message this is
    kind: str = ""  # "dbcall" | "large_result" | "error" | "stack_line" | "plain"

    # --- structured DBCall fields (kind == "dbcall") ---
    sql: str = ""
    #: latency in milliseconds (耗时), parsed to int; -1 when absent
    latency: int = -1
    #: row count returned (数据量), parsed to int; -1 when absent
    row_count: int = -1
    #: raw 参数 value (space-separated list, unparsed)
    params: str = ""
    #: calling method (调用函数)
    call_func: str = ""
    #: trace id (接口traceId)
    trace_id: str = ""
    #: API url (接口URL)
    api_url: str = ""

    # --- large-result warning fields (kind == "large_result") ---
    #: threshold value from "超过{N}！"
    threshold: int = -1

    # --- error fields (kind == "error" / "stack_line") ---
    #: first line of an exception message (the "Caused by"/exception headline)
    error_head: str = ""

    # --- 错误块链字段（解析时提取，供快速聚合） ---
    #: 首层异常类型行（如 ``java.lang.RuntimeException: xxx``）
    top_exception: str = ""
    #: 最深层 Caused by 的可读根因（统计按此分组）
    root_cause: str = ""
    #: 触发错误的 SQL（从 Caused by 链中提取）
    trigger_sql: str = ""

    #: full multi-line exception block, re-assembled by the indexer from
    #: consecutive stack_line entries (optional; memory-heavy for huge logs)
    stack: list[str] = field(default_factory=list, repr=False)

    def extend_row(self) -> dict:
        """Row payload for the ``hycommon`` extension table.

        Only structured kinds (dbcall / large_result / error) produce a row;
        plain lines and stack continuations return an empty dict so the
        indexer skips them.
        """
        if self.kind not in ("dbcall", "large_result", "error"):
            return {}
        return {
            "sql": self.sql,
            "latency": self.latency if self.latency >= 0 else None,
            "row_count": self.row_count if self.row_count >= 0 else None,
            "params": self.params,
            "call_func": self.call_func,
            "trace_id": self.trace_id,
            "api_url": self.api_url,
            "threshold": self.threshold if self.threshold >= 0 else None,
            "error_head": self.error_head,
            "top_exception": self.top_exception,
            "root_cause": self.root_cause,
            "trigger_sql": self.trigger_sql,
        }

    def to_dict(self) -> dict:
        d = super().to_dict()
        d.update(
            {
                "kind": self.kind,
                "sql": self.sql,
                "latency": self.latency,
                "row_count": self.row_count,
                "params": self.params,
                "call_func": self.call_func,
                "trace_id": self.trace_id,
                "api_url": self.api_url,
                "threshold": self.threshold,
                "error_head": self.error_head,
            }
        )
        return d
