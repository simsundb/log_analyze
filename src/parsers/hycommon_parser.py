"""Parser for the HyCommon log format.

Format (tab-separated-ish prefix, 4 fields then a message):

    2026-08-06 11:32:04.944 [http-nio-8280-exec-1] WARN  hy.common - <message>

The message is one of:
  * ``#M:DBCall# sql:...,耗时:..,[参数:..,]数据量:..,调用函数:..,接口traceId:..,接口URL:.. #M:END#``
  * a large-result warning:  "查询语句：...返回的记录数过大,超过{N}！..."
  * an ERROR headline, followed by Java stack-trace continuation lines
  * anything else (heartbeat checks, plain logs)

Stack-trace continuation lines have no timestamp prefix and are classified as
``kind="stack_line"`` so the indexer can count/aggregate them per error.
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Optional

from ..models.hycommon_entry import HyCommonEntry
from .base_parser import BaseParser
from .parser_registry import ParserRegistry

_TS_FORMAT = "%Y-%m-%d %H:%M:%S.%f"

# 2026-08-06 11:32:04.944 [http-nio-8280-exec-1] WARN  hy.common - msg
_PREFIX_RE = re.compile(
    r"^(?P<ts>\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3})"
    r" \[(?P<thread>[^\]]*)\]"
    r" (?P<level>[A-Z]+)"
    r"\s+(?P<logger>\S+)\s+-\s+(?P<msg>.*)$"
)

# Fields of a #M:DBCall# record. sql may contain commas, so the trailing
# known-field markers are matched anchored at the end.
_DBCALL_RE = re.compile(
    r"#M:DBCall#\s+sql:(?P<sql>.*?),耗时:(?P<latency>\d+),"
    r"(?:参数:(?P<params>.*?),)?"
    r"数据量:(?P<rows>\d+),"
    r"调用函数:(?P<func>.*?),"
    r"接口traceId:(?P<trace>.*?),"
    r"接口URL:(?P<url>.*?)\s*#M:END#"
)

# 查询语句：<sql>返回的记录数过大,超过<N>！查询参数为：<params>。查询共耗时：<n>毫秒
_LARGE_RE = re.compile(
    r"查询语句：(?P<sql>.*?)返回的记录数过大,超过(?P<threshold>\d+)！"
    r"查询参数为：(?P<params>[^。]*)。查询共耗时：(?P<latency>\d+)毫秒"
)

_STACK_LINE_RE = re.compile(r"^\s*(at |Caused by:|\.\.\. \d+ common frames omitted)")


@ParserRegistry.register
class HyCommonParser(BaseParser):
    display_name = "HyCommon"
    file_patterns = ("*hycommon*.log", "*.log")
    entry_type = HyCommonEntry

    #: extension table the indexer creates for structured fields
    extend_table = "hycommon"
    extend_columns = (
        ("sql", "TEXT"),
        ("latency", "INTEGER"),
        ("row_count", "INTEGER"),
        ("params", "TEXT"),
        ("call_func", "TEXT"),
        ("trace_id", "TEXT"),
        ("api_url", "TEXT"),
        ("threshold", "INTEGER"),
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
        # Be a bit strict so we don't claim arbitrary logs with timestamps:
        # the logger is "hy.common" on essentially every line.
        return m.group("logger") == "hy.common"

    # ------------------------------------------------------------------

    def parse_line(self, line: str, line_no: int) -> Optional[HyCommonEntry]:
        m = _PREFIX_RE.match(line)
        if not m:
            # Continuation line (stack trace) attached to the current error,
            # or unrelated garbage — classify and let the indexer decide.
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
        if msg.startswith("#M:DBCall#"):
            self._parse_dbcall(entry, msg)
        elif msg.startswith("查询语句：") and "返回的记录数过大" in msg:
            self._parse_large(entry, msg)
        elif entry.level == "ERROR":
            entry.kind = "error"
            entry.error_head = msg
            self._in_error = True
        else:
            entry.kind = "plain"
            self._in_error = False

        return entry

    # ------------------------------------------------------------------

    def _parse_dbcall(self, entry: HyCommonEntry, msg: str) -> None:
        m = _DBCALL_RE.search(msg)
        if not m:
            entry.kind = "plain"  # malformed DBCall, keep raw message
            return
        entry.kind = "dbcall"
        entry.sql = m.group("sql").strip()
        entry.latency = _int_or(m.group("latency"))
        entry.params = (m.group("params") or "").strip()
        entry.row_count = _int_or(m.group("rows"))
        entry.call_func = (m.group("func") or "").strip()
        entry.trace_id = (m.group("trace") or "").strip()
        entry.api_url = (m.group("url") or "").strip()
        self._in_error = False

    def _parse_large(self, entry: HyCommonEntry, msg: str) -> None:
        m = _LARGE_RE.search(msg)
        if not m:
            entry.kind = "plain"
            return
        entry.kind = "large_result"
        entry.sql = m.group("sql").strip()
        entry.threshold = _int_or(m.group("threshold"))
        entry.params = m.group("params").strip()
        entry.latency = _int_or(m.group("latency"))
        self._in_error = False

    @staticmethod
    def _mk(line_no: int, **kw) -> HyCommonEntry:
        entry = HyCommonEntry(line_no=line_no)
        for k, v in kw.items():
            setattr(entry, k, v)
        return entry


def _int_or(s: Optional[str]) -> int:
    try:
        return int(s)
    except (TypeError, ValueError):
        return -1
