"""HyFramework (hy.framework) 日志解析 —— 浓缩错误块模型。

解析期直接做「先过滤、后压缩」:
  * 只保留 ERROR 时间戳行作为错误块头(请求出错/资源请求出错/JSON错误/
    普通错误);
  * WARN/INFO/DEBUG 噪音(应用参数警告、远程调用...)整行丢弃;
  * 块内只保留公司包(com.haiyisoft / com.csg)的堆栈帧、全部 Caused by 链
    与触发 SQL;框架帧(Spring/Tomcat/JDK/cvicse/过滤器链/AOP)丢弃;
  * 块闭合时产出 :class:`FrameworkErrorBlock` —— 一块一条浓缩记录,
    并完成归一化(根因/触发SQL/接口URL)与数据库错误分类。

indexer 检测 ``block_mode`` / ``__block_marker__`` 走浓缩块写入路径
(``framework_error_blocks`` + ``framework_error_frames``),不再逐行入库。
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from ..models.framework_block import FrameworkErrorBlock, FrameworkFrame
from ..utils.exc_chain import clean_noise, root_cause_from_body
from ..utils.normalize import (
    build_exc_chain,
    classify_db_error,
    exc_class_full,
    normalize_message,
    normalize_sql,
    normalize_url_path,
    parse_frame,
    service_from_url,
    should_keep_frame,
)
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
# errCode=-1，errMsg=xxx
_ERRCODE_RE = re.compile(r"errCode=(?P<code>[^，,]+)，errMsg=(?P<msg>.*)$")

#: SQL 提取模式: 前两种按行提取(SQL 不会跨行), 第三种 GaussDB 格式正文可能跨行
_SQL_RE_BRACKET = re.compile(r"executing SQL \[(.*?)\]")
_SQL_RE_BARE = re.compile(r"SQL \[(.*?)\]")
_SQL_RE_GAUSS = re.compile(r"Sql\s*=\s*(.*?), Error Msg\s*=", re.S)


def _as_str(v) -> str:
    if v is None:
        return ""
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False)
    return str(v)


def _extract_sql(text: str) -> str:
    """从错误块整段文本中提取触发 SQL(取匹配到的最长一条)。

    按行扫描 ``executing SQL [...]`` / ``SQL [...]``(截到首个 ``]``,避免
    被连接信息 ``[[ip:port] ...`` 吞掉), 再对全文搜索 GaussDB 的
    ``Sql = ... , Error Msg = ...``。
    """
    best = ""
    for pat in (_SQL_RE_BRACKET, _SQL_RE_BARE):
        for ln in text.split("\n"):
            for m in pat.finditer(ln):
                cand = m.group(1).strip()
                if len(cand) > len(best):
                    best = cand
    m = _SQL_RE_GAUSS.search(text)
    if m:
        cand = m.group(1).strip()
        if len(cand) > len(best):
            best = cand
    return best[:2000]


@dataclass
class _Head:
    """一条 ERROR 时间戳行的解析结果(错误块头)。"""

    line_no: int
    timestamp: Optional[datetime]
    timestamp_raw: str
    ts_epoch: Optional[int]
    thread: str
    message: str
    raw: str
    kind: str = "error"
    url: str = ""
    detail: str = ""
    err_stack: str = ""


class _BlockAccum:
    """缓存一个错误块的所有续行,块闭合时解析成 :class:`FrameworkErrorBlock`。"""

    def __init__(self, head: _Head) -> None:
        self.head = head
        self._lines: list[str] = []
        if head.err_stack:
            # JSON 错误的完整堆栈内嵌在 errStack 里,按行展开当续行处理
            for ln in head.err_stack.split("\n"):
                self._lines.append(ln)

    def add(self, line: str, _line_no: int) -> None:
        self._lines.append(line)

    def finalize(self) -> Optional[FrameworkErrorBlock]:
        head = self.head
        lines = self._lines
        self._lines = []

        # ---- 单遍扫描: 抽顶层异常 / Caused by 链 / 公司帧 ----
        top_exc = ""
        cause_groups: list[list[str]] = []
        current: Optional[list[str]] = None
        in_cause_block = False
        frames: list[FrameworkFrame] = []
        top_frame_count = 0
        for ln in lines:
            s = ln.strip()
            if not s:
                continue
            if s.startswith("Caused by:"):
                current = [s[len("Caused by:"):].strip()]
                cause_groups.append(current)
                in_cause_block = True
                continue
            fm = parse_frame(s)
            if fm is not None:
                if should_keep_frame(fm["cls"]):
                    frames.append(FrameworkFrame(**fm))
                    if not in_cause_block:
                        top_frame_count += 1
                continue
            if s.startswith("at ") or s.startswith("..."):
                continue
            # 裸文本: Caused by 的正文续行(如多行 SQL) 或 顶层异常行
            if in_cause_block and current is not None:
                current.append(s)
            elif not top_exc:
                top_exc = s

        causes = ["\n".join(g).strip() for g in cause_groups]
        block_text = head.message + "\n" + "\n".join(lines)

        # ---- 根因 / SQL / 分类 ----
        if causes:
            root_raw = root_cause_from_body(causes[-1])
        elif top_exc:
            root_raw = clean_noise(top_exc)
        else:
            root_raw = clean_noise(head.detail or head.message)
        root_kind = normalize_message(root_raw)

        sql_raw = _extract_sql(block_text)
        sql_norm = normalize_sql(sql_raw) if sql_raw else ""

        # 数据库分类用「未清洗」的异常正文(顶层异常 + 各层 Caused by 拼接)——
        # ERROR: / could not execute statement 等 DB 标记在清洗
        # (root_cause_from_body 提取 ERROR: 后)会丢失, 且最深层可能是
        # 无 ERROR: 标记的同一条消息, 所以聚合全部异常正文再判断。
        exc_text = "\n".join(t for t in [top_exc] + causes if t)
        db_type, db_table = classify_db_error(exc_text)

        # ---- 是否保留: 有公司帧 / 公司异常类 / 公司接口 URL ----
        company_exc = (
            should_keep_frame(exc_class_full(top_exc))
            if top_exc
            else any(should_keep_frame(exc_class_full(c)) for c in causes)
        )
        if not (frames or company_exc or head.url):
            return None

        url_raw = head.url
        url_norm = normalize_url_path(url_raw)
        service = service_from_url(url_raw)
        chain = build_exc_chain(top_exc, causes)

        # 入口 = 顶层异常栈里最外层(离请求入口最近)的公司帧
        top_frames = frames[:top_frame_count]
        entry_frame = top_frames[-1] if top_frames else (frames[0] if frames else None)
        entry_point = entry_frame.display() if entry_frame else ""

        if head.kind == "json_error":
            err_head = clean_noise(head.detail)[:300] or clean_noise(head.message)[:200]
        elif head.detail:
            err_head = clean_noise(head.detail)[:500]
        else:
            err_head = clean_noise(head.message)[:500]

        return FrameworkErrorBlock(
            line_no=head.line_no,
            timestamp=head.timestamp,
            timestamp_raw=head.timestamp_raw,
            ts_epoch=head.ts_epoch,
            thread=head.thread,
            kind=head.kind,
            error_head=err_head,
            head_raw=head.raw,
            url_raw=url_raw,
            url_norm=url_norm,
            service=service,
            exc_chain=chain,
            root_cause_raw=root_raw[:400],
            root_cause_kind=root_kind,
            trigger_sql_raw=sql_raw,
            trigger_sql_norm=sql_norm,
            entry_point=entry_point,
            db_err_type=db_type,
            db_table=db_table,
            caused_by=[clean_noise(c)[:500] for c in causes],
            frames=frames,
            frame_count=len(frames),
            top_frame_count=top_frame_count,
        )


@ParserRegistry.register
class HyFrameworkParser(BaseParser):
    display_name = "HyFramework"
    file_patterns = ("*hyframework*.log", "*.log")
    block_mode = True  #: indexer 走浓缩块写入路径

    def __init__(self) -> None:
        self._block: Optional[_BlockAccum] = None

    def reset(self) -> None:
        self._block = None

    def can_parse(self, sample_line: str) -> bool:
        m = _PREFIX_RE.match(sample_line)
        if not m:
            return False
        return m.group("logger") == "hy.framework"

    # ------------------------------------------------------------------

    def parse_line(self, line: str, line_no: int) -> Optional[list[FrameworkErrorBlock]]:
        m = _PREFIX_RE.match(line)
        if not m:
            # 无时间戳续行 → 归入当前错误块
            if self._block is not None:
                self._block.add(line, line_no)
            return None

        # 时间戳行: 先关掉并产出上一个未完成的错误块
        out: list[FrameworkErrorBlock] = []
        if self._block is not None:
            blk = self._block.finalize()
            self._block = None
            if blk is not None:
                out.append(blk)

        # 只把 ERROR 级别行当作错误块头, 其余(WARN/INFO/DEBUG)整行丢弃
        if m.group("level") != "ERROR":
            return out or None

        head = self._make_head(m, line, line_no)
        if head is None:
            return out or None
        self._block = _BlockAccum(head)
        return out or None

    def flush(self) -> list[FrameworkErrorBlock]:
        if self._block is not None:
            blk = self._block.finalize()
            self._block = None
            return [blk] if blk is not None else []
        return []

    # ------------------------------------------------------------------

    def _make_head(self, m: re.Match, line: str, line_no: int) -> _Head:
        ts_raw = m.group("ts")
        ts, ts_epoch = parse_ts(ts_raw)
        msg = m.group("msg")
        h = _Head(
            line_no=line_no,
            timestamp=ts,
            timestamp_raw=ts_raw,
            ts_epoch=ts_epoch,
            thread=m.group("thread"),
            message=msg,
            raw=line,
        )
        if msg.startswith("资源请求"):
            mm = _RES_ERR_RE.match(msg)
            if mm:
                h.kind = "res_error"
                h.url = mm.group("url").strip()
                h.detail = mm.group("detail").strip()
            else:
                h.kind = "error"
        elif msg.startswith("请求["):
            mm = _REQ_ERR_RE.match(msg)
            if mm:
                h.kind = "req_error"
                h.url = mm.group("url").strip()
                h.detail = mm.group("msg").strip()
            else:
                h.kind = "error"
        elif msg.lstrip().startswith("{"):
            self._parse_json_head(h, msg)
        elif msg.startswith("errCode="):
            mm = _ERRCODE_RE.match(msg)
            if mm:
                h.detail = mm.group("msg").strip()
        # 其余 ERROR 行按普通错误处理
        return h

    def _parse_json_head(self, h: _Head, msg: str) -> None:
        try:
            start = msg.index("{")
            data, _ = json.JSONDecoder().raw_decode(msg[start:])
        except (ValueError, json.JSONDecodeError):
            h.kind = "error"
            return
        if not isinstance(data, dict):
            h.kind = "error"
            return
        h.kind = "json_error"
        h.url = _as_str(data.get("serviceUrl"))
        h.detail = _as_str(data.get("errMsg"))
        h.err_stack = _as_str(data.get("errStack"))
