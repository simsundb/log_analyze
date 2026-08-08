"""Shared helpers for the block-based Java error parsing.

HyCommon and HyFramework logs print Java stack traces the same way:

    <timestamp> ... ERROR <logger> - <headline>     # the ERROR head
    <exception class>: <message>                    # top-level exception line
    \tat com.example.Foo.bar(Foo.java:1)            # stack frames
    Caused by: <class>: <message>                   # cause #1 (message may
        <message continues, e.g. a multi-line SQL>  #   span lines until the
    \tat ...                                        #   next frame / Caused by)
    ... N common frames omitted
    <next timestamp line>                           # block ends here

Everything between two timestamps is ONE error block. For statistics we only
want the *key* content — the head, the top exception and each Caused-by —
never the ``at ...`` frames. :class:`ErrorBlock` accumulates one block and
extracts ``top_exception`` / ``root_cause`` / ``trigger_sql`` onto the head.
"""
from __future__ import annotations

import re
from typing import Callable, Optional

#: a Caused-by headline begins a new cause (its message may span following lines)
_CAUSED_RE = re.compile(r"^\s*Caused by:\s*(.*)$")
#: pure stack noise — kept for the detail view but never counted in stats
_FRAME_RE = re.compile(r"^\s*(at \S.*|\.\.\. \d+ common frames omitted)")

# GaussDB / Postgres driver noise found inside exception messages
_QQQNA_RE = re.compile(r"\?\?\?N/A")
_QQQN_RE = re.compile(r"\?\?\?\d+")
_IPBRACKET_RE = re.compile(r"\[\d+\.\d+\.\d+\.\d+:\d+(?:[/\d.:]*)?\]")
_IPBARE_RE = re.compile(r"\d+\.\d+\.\d+\.\d+:\d+")


def clean_noise(msg: str) -> str:
    """Strip GaussDB driver / connection noise from an exception message."""
    msg = _QQQNA_RE.sub("", msg)
    msg = _QQQN_RE.sub("", msg)
    msg = msg.replace("\\N", " ")
    msg = _IPBRACKET_RE.sub("", msg)
    msg = _IPBARE_RE.sub("", msg)
    return re.sub(r"\s+", " ", msg).strip()


def root_cause_from_body(body: str) -> str:
    """Turn the deepest Caused-by body into a short, greppable root cause.

    Handles the two GaussDB native formats (``ERROR: ...`` and
    ``Error Msg = ...``) and falls back to the cleaned message.
    """
    text = clean_noise(body)
    m = re.search(r"ERROR:\s*(.*)$", text)
    if m and m.group(1).strip():
        return m.group(1).strip()[:300]
    m = re.search(r"Error Msg\s*=\s*(.*)$", text)
    if m and m.group(1).strip():
        return m.group(1).strip()[:300]
    return text[:300]


def extract_sql(causes: list[str]) -> str:
    """Extract the trigger SQL from a list of Caused-by bodies.

    Two formats are recognized: ``... executing SQL [<sql>]`` and the
    GaussDB ``Sql = <sql>, Error Msg = ...``. The deepest body wins.
    """
    for body in reversed(causes):
        m = re.search(r"executing SQL \[(.*?)\](?:$|\[)", body, re.S)
        if m and m.group(1).strip():
            return m.group(1).strip()[:500]
        m = re.search(r"Sql\s*=\s*(.*?), Error Msg\s*=", body, re.S)
        if m and m.group(1).strip():
            return m.group(1).strip()[:500]
    return ""


class ErrorBlock:
    """State for one open error block (headline + buffered continuation lines).

    ``stack_factory(line, line_no)`` builds a ``stack_line`` entry from a raw
    continuation line; the parser supplies it so this stays format-agnostic.
    """

    def __init__(self, head, stack_factory: Callable[[str, int], object]):
        #: the ERROR headline entry — extend fields live on this object
        self.head = head
        self._stack_factory = stack_factory
        #: buffered stack_line entries (headline first, then continuation lines)
        self.stack: list = []
        self._top_exc: str = ""
        self._causes: list[str] = []
        self._current: Optional[list[str]] = None
        self._in_caused = False

    def add_line(self, line: str, line_no: int) -> None:
        """Feed one continuation line (no timestamp prefix) into the block."""
        self.stack.append(self._stack_factory(line, line_no))
        stripped = line.strip()
        if not stripped:
            return
        m = _CAUSED_RE.match(stripped)
        if m:
            self._close_cause()
            self._current = [m.group(1).strip()]
            self._in_caused = True
            return
        if _FRAME_RE.match(stripped):
            self._in_caused = False
            return
        # bare line: continuation of the current Caused-by, or the top exception
        if self._in_caused and self._current is not None:
            self._current.append(stripped)
        elif not self._top_exc:
            self._top_exc = stripped

    def finalize(self) -> list:
        """Close the block, attach chain fields to the head, return all rows."""
        self._close_cause()
        if self._top_exc:
            self.head.top_exception = self._top_exc[:500]
        if self._causes:
            self.head.root_cause = root_cause_from_body(self._causes[-1])
            self.head.trigger_sql = extract_sql(self._causes)
        elif self._top_exc:
            self.head.root_cause = clean_noise(self._top_exc)[:300]
        if not self.head.root_cause:
            # 无 Caused by / 异常行（如单独一行 JSON 错误头）→ 回退到头部消息
            head_msg = getattr(self.head, "error_head", "") or getattr(
                self.head, "message", ""
            )
            self.head.root_cause = clean_noise(head_msg)[:300]
        batch = [self.head] + self.stack
        self.stack = []
        return batch

    def _close_cause(self) -> None:
        if self._current is not None:
            self._causes.append("\n".join(self._current))
            self._current = None
        self._in_caused = False
