"""HyFramework-specific log entry.

与 HyCommon 不同，hy.framework 日志聚焦「框架层」调用：远程服务调用、
请求错误、资源请求错误、应用参数配置警告、以及结构化的 JSON 错误记录。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .log_entry import LogEntry


@dataclass
class HyFrameworkEntry(LogEntry):
    """一条解析后的 hy.framework 日志行。

    ``kind`` 表示消息类别：
      * "param_warn"  — 应用参数未配置警告
      * "remote_call" — 远程服务调用（DEBUG，含服务应用/耗时）
      * "req_error"   — 请求出错（含 URL / errCode / errMsg）
      * "res_error"   — 资源请求出错（含 URL）
      * "json_error"  — 结构化 JSON 错误（含 serviceUrl/errMsg/errStack/chainId...）
      * "error"       — 普通 ERROR（含异常堆栈）
      * "plain"       — 其他
    """

    kind: str = ""

    # --- 远程服务调用 (kind == "remote_call") ---
    service_app: str = ""       # 服务应用名
    call_latency: int = -1      # 服务耗时(ms)

    # --- 请求错误 (kind == "req_error") ---
    req_url: str = ""           # 请求 URL
    err_code: str = ""          # errCode
    err_msg: str = ""           # errMsg

    # --- 资源请求错误 (kind == "res_error") ---
    res_url: str = ""           # 资源请求 URL
    res_detail: str = ""        # 错误详情

    # --- 结构化 JSON 错误 (kind == "json_error") ---
    json_service_url: str = ""
    json_err_msg: str = ""
    json_err_stack: str = ""
    json_chain_id: str = ""
    json_request_param: str = ""
    json_func_name: str = ""

    # --- 应用参数警告 (kind == "param_warn") ---
    param_name: str = ""

    # --- 错误字段 ---
    error_head: str = ""

    # --- 错误块链字段（解析时提取，供快速聚合） ---
    #: 首层异常类型行（如 ``java.lang.RuntimeException: xxx``）
    top_exception: str = ""
    #: 最深层 Caused by 的可读根因（统计按此分组）
    root_cause: str = ""
    #: 触发错误的 SQL（从 Caused by 链中提取）
    trigger_sql: str = ""

    #: 完整异常堆栈（由 indexer 从后续 stack_line 重组）
    stack: list[str] = field(default_factory=list, repr=False)

    def extend_row(self) -> dict:
        """Row payload for the ``hyframework`` extension table.

        结构化类型（remote_call / req_error / res_error / json_error / error）
        以及 param_warn（用于配置参数聚合）都会写入；只有 plain 不建扩展行。
        """
        # stack_line 无结构化字段，也跳过，避免扩展表大量全 NULL 行
        if self.kind in ("plain", "stack_line"):
            return {}
        return {
            "kind": self.kind,
            "service_app": self.service_app,
            "call_latency": self.call_latency if self.call_latency >= 0 else None,
            "req_url": self.req_url,
            "err_code": self.err_code,
            "err_msg": self.err_msg,
            "res_url": self.res_url,
            "res_detail": self.res_detail,
            "json_service_url": self.json_service_url,
            "json_err_msg": self.json_err_msg,
            "json_err_stack": self.json_err_stack,
            "json_chain_id": self.json_chain_id,
            "json_request_param": self.json_request_param,
            "json_func_name": self.json_func_name,
            "param_name": self.param_name,
            "error_head": self.error_head,
            "top_exception": self.top_exception,
            "root_cause": self.root_cause,
            "trigger_sql": self.trigger_sql,
        }
