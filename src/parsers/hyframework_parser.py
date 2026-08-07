"""Parser for the HyFramework (hy.framework) log format.

The line prefix matches HyCommon (timestamp / thread / level / logger), but the
logger is ``hy.framework`` and the message bodies describe framework-level
activity:

  * 应用参数未配置警告:  "没有配置指定的应用参数：<name>，将使用默认的配置"
  * 远程服务调用(DEBUG): "调用远程服务:,服务应用:<app>,服务耗时:<ms>ms"
  * 请求出错(ERROR):     "请求[/path]出错，errCode=-1，errMsg=<msg>"
  * 资源请求出错(ERROR): "资源请求【<url>】出错，错误详情：<detail>"
  * 结构化 JSON 错误:    单行 JSON 含 serviceUrl/errMsg/errStack/chainId...
  * ERROR + Java 堆栈（多行）

多行堆栈的处理方式与 HyCommon 相同：无时间戳的续行归类为 stack_line。
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Optional

from ..models.hyframework_entry import HyFrameworkEntry
from .base_parser import BaseParser
from .parser_registry import ParserRegistry

_TS_FORMAT = "%Y-%m-%d %H:%M:%S.%f"

_PREFIX_RE = re.compile(
    r"^(?P<ts>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3})"
    r" \[(?P<thread>[^\]]*)\]"
    r" (?P<level>[A-Z]+)"
    r"\s+(?P<logger>\S+)\s+-\s+(?P<msg>.*)$"
)

_STACK_LINE_RE = re.compile(r"^\s*(at |Caused by:|\.\.\. \d+ common frames omitted)")

# 调用远程服务:,服务应用:xxx,服务耗时:123ms
_REMOTE_RE = re.compile(
    r"服务应用:(?P<app>[^,]+),服务耗时:(?P<ms>\d+)ms"
)

# 请求[/path]出错，errCode=-1，errMsg=xxx
_REQ_ERR_RE = re.compile(
    r"请求\[(?P<url>[^\]]+)\]出错，errCode=(?P<code>[^，,]+)，errMsg=(?P<msg>.*)$"
)

# 资源请求【url】出错，错误详情：xxx
_RES_ERR_RE = re.compile(
    r"资源请求【(?P<url>[^】]+)】出错，错误详情：(?P<detail>.*)$"
)

# 应用参数未配置警告
_PARAM_WARN_RE = re.compile(
    r"没有配置指定的应用参数：(?P<name>[^，,]+)"
)


@ParserRegistry.register
class HyFrameworkParser(BaseParser):
    display_name = "HyFramework"
    file_patterns = ("*hyframework*.log", "*.log")
    entry_type = HyFrameworkEntry

    #: 这些结构化错误类型后面也跟 Java 堆栈，需作为堆栈分组 leader
    error_group_kinds = ("error", "req_error", "res_error", "json_error")

    #: extension table the indexer creates for structured fields
    extend_table = "hyframework"
    extend_columns = (
        ("kind", "TEXT"),
        ("service_app", "TEXT"),
        ("call_latency", "INTEGER"),
        ("req_url", "TEXT"),
        ("err_code", "TEXT"),
        ("err_msg", "TEXT"),
        ("res_url", "TEXT"),
        ("res_detail", "TEXT"),
        ("json_service_url", "TEXT"),
        ("json_err_msg", "TEXT"),
        ("json_err_stack", "TEXT"),
        ("json_chain_id", "TEXT"),
        ("json_request_param", "TEXT"),
        ("json_func_name", "TEXT"),
        ("param_name", "TEXT"),
        ("error_head", "TEXT"),
    )

    def __init__(self) -> None:
        self._in_error = False

    def reset(self) -> None:
        self._in_error = False

    def can_parse(self, sample_line: str) -> bool:
        m = _PREFIX_RE.match(sample_line)
        if not m:
            return False
        return m.group("logger") == "hy.framework"

    # ------------------------------------------------------------------

    def parse_line(self, line: str, line_no: int) -> Optional[HyFrameworkEntry]:
        m = _PREFIX_RE.match(line)
        if not m:
            if self._in_error and _STACK_LINE_RE.match(line):
                return self._mk(line_no, kind="stack_line", message=line.strip())
            return None

        ts_raw = m.group("ts")
        try:
            ts = datetime.strptime(ts_raw, _TS_FORMAT)
        except ValueError:
            ts = None

        entry = self._mk(
            line_no,
            kind="plain",
            timestamp=ts,
            timestamp_raw=ts_raw,
            thread=m.group("thread"),
            level=m.group("level"),
            logger=m.group("logger"),
            message=m.group("msg"),
            raw=line,
        )

        msg = entry.message
        level = entry.level

        # 1) 远程服务调用
        if msg.startswith("调用远程服务"):
            self._parse_remote(entry, msg)
        # 2) 请求出错
        elif msg.startswith("请求["):
            self._parse_req_err(entry, msg)
        # 3) 资源请求出错
        elif msg.startswith("资源请求"):
            self._parse_res_err(entry, msg)
        # 4) 应用参数未配置警告
        elif msg.startswith("没有配置指定的应用参数"):
            m2 = _PARAM_WARN_RE.search(msg)
            if m2:
                entry.kind = "param_warn"
                entry.param_name = m2.group("name").strip()
        # 5) 结构化 JSON 错误（ERROR 且看起来是 JSON）
        elif level == "ERROR" and msg.lstrip().startswith("{"):
            self._parse_json_error(entry, msg)
        # 6) 普通 ERROR（含堆栈）
        elif level == "ERROR":
            entry.kind = "error"
            entry.error_head = msg
            self._in_error = True
        else:
            entry.kind = "plain"
            self._in_error = False

        return entry

    # ------------------------------------------------------------------

    def _parse_remote(self, entry: HyFrameworkEntry, msg: str) -> None:
        m = _REMOTE_RE.search(msg)
        if not m:
            entry.kind = "plain"
            return
        entry.kind = "remote_call"
        entry.service_app = m.group("app").strip()
        entry.call_latency = _int_or(m.group("ms"))
        self._in_error = False

    def _parse_req_err(self, entry: HyFrameworkEntry, msg: str) -> None:
        m = _REQ_ERR_RE.match(msg)
        if not m:
            entry.kind = "error"
            entry.error_head = msg
            self._in_error = True
            return
        entry.kind = "req_error"
        entry.req_url = m.group("url").strip()
        entry.err_code = m.group("code").strip()
        entry.err_msg = m.group("msg").strip()
        self._in_error = True  # 后面通常跟堆栈

    def _parse_res_err(self, entry: HyFrameworkEntry, msg: str) -> None:
        m = _RES_ERR_RE.match(msg)
        if not m:
            entry.kind = "error"
            entry.error_head = msg
            self._in_error = True
            return
        entry.kind = "res_error"
        entry.res_url = m.group("url").strip()
        entry.res_detail = m.group("detail").strip()
        self._in_error = True  # 后面通常跟堆栈

    def _parse_json_error(self, entry: HyFrameworkEntry, msg: str) -> None:
        # 只解析开头的第一个 JSON 对象；对象之后可能跟额外堆栈文本。
        try:
            start = msg.index("{")
            data, _ = json.JSONDecoder().raw_decode(msg[start:])
        except (ValueError, json.JSONDecodeError):
            entry.kind = "error"
            entry.error_head = msg[:200]
            self._in_error = True
            return
        if not isinstance(data, dict):
            entry.kind = "error"
            entry.error_head = msg[:200]
            self._in_error = True
            return
        entry.kind = "json_error"
        entry.json_service_url = _as_str(data.get("serviceUrl"))
        entry.json_err_msg = _as_str(data.get("errMsg"))
        entry.json_err_stack = _as_str(data.get("errStack"))
        entry.json_chain_id = _as_str(data.get("chainId"))
        entry.json_request_param = _as_str(data.get("requestParam"))
        entry.json_func_name = _as_str(data.get("funcName"))
        entry.error_head = entry.json_err_msg or (entry.json_func_name or "")[:200]
        self._in_error = True

    @staticmethod
    def _mk(line_no: int, **kw) -> HyFrameworkEntry:
        entry = HyFrameworkEntry(line_no=line_no)
        for k, v in kw.items():
            setattr(entry, k, v)
        return entry


def _int_or(s: Optional[str]) -> int:
    try:
        return int(s)
    except (TypeError, ValueError):
        return -1


def _as_str(v) -> str:
    if v is None:
        return ""
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False)
    return str(v)
