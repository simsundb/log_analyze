"""Parser for the HyFramework (hy.framework) log format.

The line prefix matches HyCommon (timestamp / thread / level / logger), but the
logger is ``hy.framework`` and the message bodies describe framework-level
activity:

  * 请求出错(ERROR):     "请求[/path]出错，errCode=-1，errMsg=<msg>"
  * 资源请求出错(ERROR): "资源请求【<url>】出错，错误详情：<detail>"
  * 结构化 JSON 错误:    单行 JSON 含 serviceUrl/errMsg/errStack/chainId...
  * ERROR + Java 堆栈（多行）

以下框架噪音日志被直接丢弃，不再处理：
  * 应用参数未配置警告  "没有配置指定的应用参数：<name>，将使用默认的配置"
  * 远程服务调用(DEBUG) "调用远程服务:,服务应用:<app>,..."

两个时间戳之间的一切内容视为**一个错误块**：时间戳行是错误头，其后
无时间戳的续行（``at`` 堆栈帧 / ``Caused by:`` 链 / 多行异常消息）全部归入
该块。块在下一个时间戳行到来（或 :meth:`flush`）时整体产出，错误头此时
携带 ``top_exception`` / ``root_cause`` / ``trigger_sql``，供统计层快速聚合。
"""
from __future__ import annotations

import json
import re
from typing import Optional

from ..models.hyframework_entry import HyFrameworkEntry
from ..utils.exc_chain import ErrorBlock
from ..utils.timeparse import parse_ts
from .base_parser import BaseParser
from .parser_registry import ParserRegistry

_PREFIX_RE = re.compile(
    r"^(?P<ts>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3})"
    r" \[(?P<thread>[^\]]*)\]"
    r" (?P<level>[A-Z]+)"
    r"\s+(?P<logger>\S+)\s+-\s+(?P<msg>.*)$"
)

# 请求[/path]出错，errCode=-1，errMsg=xxx
_REQ_ERR_RE = re.compile(
    r"请求\[(?P<url>[^\]]+)\]出错，errCode=(?P<code>[^，,]+)，errMsg=(?P<msg>.*)$"
)

# 资源请求【url】出错，错误详情：xxx
_RES_ERR_RE = re.compile(
    r"资源请求【(?P<url>[^】]+)】出错，错误详情：(?P<detail>.*)$"
)


@ParserRegistry.register
class HyFrameworkParser(BaseParser):
    display_name = "HyFramework"
    file_patterns = ("*hyframework*.log", "*.log")
    entry_type = HyFrameworkEntry

    #: 这些结构化错误类型后面也跟 Java 堆栈，需作为错误块 leader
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
        ("top_exception", "TEXT"),
        ("root_cause", "TEXT"),
        ("trigger_sql", "TEXT"),
    )

    def __init__(self) -> None:
        self._block: Optional[ErrorBlock] = None

    def reset(self) -> None:
        self._block = None

    def can_parse(self, sample_line: str) -> bool:
        m = _PREFIX_RE.match(sample_line)
        if not m:
            return False
        return m.group("logger") == "hy.framework"

    # ------------------------------------------------------------------

    def parse_line(self, line: str, line_no: int) -> Optional[list[HyFrameworkEntry]]:
        m = _PREFIX_RE.match(line)
        if not m:
            # 无时间戳续行 → 归入当前错误块（at / Caused by / 多行消息）
            if self._block is not None:
                self._block.add_line(line, line_no)
            return None

        # 时间戳行：先关掉并产出上一个未完成的错误块，再处理当前行
        out: list[HyFrameworkEntry] = []
        if self._block is not None:
            out.extend(self._block.finalize())
            self._block = None

        entry = self._make_entry(m, line, line_no)
        if entry is not None:
            if entry.kind in self.error_group_kinds:
                # 错误头暂存在块内，随 finalize/flush 连同续行整体产出一次
                self._block = ErrorBlock(entry, self._stack_factory)
            else:
                out.append(entry)
        return out or None

    def flush(self) -> list[HyFrameworkEntry]:
        """文件/分块结束：产出仍未关闭的错误块。"""
        if self._block is not None:
            out = self._block.finalize()
            self._block = None
            return out
        return []

    # ------------------------------------------------------------------

    def _make_entry(
        self, m: re.Match, line: str, line_no: int
    ) -> Optional[HyFrameworkEntry]:
        """从一条时间戳行构造错误头；返回 None 表示整行丢弃。"""
        ts_raw = m.group("ts")
        ts, ts_epoch = parse_ts(ts_raw)

        entry = HyFrameworkEntry(
            line_no=line_no,
            kind="plain",
            timestamp=ts,
            timestamp_raw=ts_raw,
            ts_epoch=ts_epoch,
            thread=m.group("thread"),
            level=m.group("level"),
            logger=m.group("logger"),
            message=m.group("msg"),
            raw=line,
        )

        msg = entry.message
        level = entry.level

        # 框架噪音：远程服务调用（DEBUG）与应用参数警告——直接丢弃
        if msg.startswith("调用远程服务"):
            return None
        if msg.startswith("没有配置指定的应用参数"):
            return None

        # 1) 请求出错
        if msg.startswith("请求["):
            self._parse_req_err(entry, msg)
        # 2) 资源请求出错
        elif msg.startswith("资源请求"):
            self._parse_res_err(entry, msg)
        # 3) 结构化 JSON 错误（ERROR 且看起来是 JSON）
        elif level == "ERROR" and msg.lstrip().startswith("{"):
            self._parse_json_error(entry, msg)
        # 4) 普通 ERROR（含堆栈）
        elif level == "ERROR":
            entry.kind = "error"
            entry.error_head = msg
        else:
            entry.kind = "plain"

        return entry

    def _stack_factory(self, line: str, line_no: int) -> HyFrameworkEntry:
        return HyFrameworkEntry(line_no=line_no, kind="stack_line", message=line.strip())

    def _parse_req_err(self, entry: HyFrameworkEntry, msg: str) -> None:
        m = _REQ_ERR_RE.match(msg)
        if not m:
            entry.kind = "error"
            entry.error_head = msg
            return
        entry.kind = "req_error"
        entry.req_url = m.group("url").strip()
        entry.err_code = m.group("code").strip()
        entry.err_msg = m.group("msg").strip()

    def _parse_res_err(self, entry: HyFrameworkEntry, msg: str) -> None:
        m = _RES_ERR_RE.match(msg)
        if not m:
            entry.kind = "error"
            entry.error_head = msg
            return
        entry.kind = "res_error"
        entry.res_url = m.group("url").strip()
        entry.res_detail = m.group("detail").strip()

    def _parse_json_error(self, entry: HyFrameworkEntry, msg: str) -> None:
        # 只解析开头的第一个 JSON 对象；对象之后可能跟额外堆栈文本。
        try:
            start = msg.index("{")
            data, _ = json.JSONDecoder().raw_decode(msg[start:])
        except (ValueError, json.JSONDecodeError):
            entry.kind = "error"
            entry.error_head = msg[:200]
            return
        if not isinstance(data, dict):
            entry.kind = "error"
            entry.error_head = msg[:200]
            return
        entry.kind = "json_error"
        entry.json_service_url = _as_str(data.get("serviceUrl"))
        entry.json_err_msg = _as_str(data.get("errMsg"))
        entry.json_err_stack = _as_str(data.get("errStack"))
        entry.json_chain_id = _as_str(data.get("chainId"))
        entry.json_request_param = _as_str(data.get("requestParam"))
        entry.json_func_name = _as_str(data.get("funcName"))
        entry.error_head = entry.json_err_msg or (entry.json_func_name or "")[:200]


def _as_str(v) -> str:
    if v is None:
        return ""
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False)
    return str(v)
