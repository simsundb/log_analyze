"""错误分析器：错误类型分类、错误时间线、异常堆栈查看。

汇总：错误总数、按错误头部分类统计、错误随时间分布。
明细：每条错误记录（含完整堆栈行数）。
"""
from __future__ import annotations

from typing import Any

from ...storage.query_engine import Filters, QueryEngine


class ErrorStatsAnalyzer:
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
        """错误总数 + 涉及堆栈行数。"""
        f = self._scope(filters)
        # 错误总数：error kind 的条目数
        err_f = Filters(
            levels=f.levels,
            kinds=["error"],
            file_ids=f.file_ids,
            time_start_epoch=f.time_start_epoch,
            time_end_epoch=f.time_end_epoch,
            keyword=f.keyword,
        )
        total = self._engine.count(err_f)
        # 堆栈行数：stack_line kind 的条目数
        stk_f = Filters(
            levels=f.levels,
            kinds=["stack_line"],
            file_ids=f.file_ids,
            time_start_epoch=f.time_start_epoch,
            time_end_epoch=f.time_end_epoch,
            keyword=f.keyword,
        )
        stack_lines = self._engine.count(stk_f)
        return {"total": total, "stack_lines": stack_lines}

    def by_type(self, filters: Filters | None = None, limit: int = 20) -> list[dict[str, Any]]:
        """错误按头部消息分类统计（去掉包名前缀，提取异常类型）。"""
        f = self._scope(filters)
        err_f = Filters(
            levels=f.levels,
            kinds=["error"],
            file_ids=f.file_ids,
            time_start_epoch=f.time_start_epoch,
            time_end_epoch=f.time_end_epoch,
            keyword=f.keyword,
        )
        errors = self._engine.errors(err_f, limit=100000)
        # 在 Python 层按「异常类型」聚合：取 ERROR 头部消息，去掉具体实体名
        by_type: dict[str, dict[str, Any]] = {}
        for e in errors:
            msg = e.get("message", "") or ""
            # 提取类型：优先取 "实体类别:xxx" 的类别，否则取整条消息前缀
            typ = _error_type(msg)
            key = typ
            if key not in by_type:
                by_type[key] = {"type": typ, "count": 0, "sample": msg[:200]}
            by_type[key]["count"] += 1
        return sorted(by_type.values(), key=lambda x: x["count"], reverse=True)[:limit]

    def timeline(self, filters: Filters | None = None, bucket: str = "hour") -> list[tuple[str, int]]:
        """错误随时间分布（按小时/分钟）。"""
        f = self._scope(filters)
        err_f = Filters(
            levels=f.levels,
            kinds=["error"],
            file_ids=f.file_ids,
            time_start_epoch=f.time_start_epoch,
            time_end_epoch=f.time_end_epoch,
            keyword=f.keyword,
        )
        errors = self._engine.errors(err_f, limit=100000)
        from datetime import datetime

        buckets: dict[str, int] = {}
        for e in errors:
            ts = e.get("ts") or ""
            if not ts:
                continue
            try:
                dt = datetime.strptime(ts, "%Y-%m-%d %H:%M:%S.%f")
            except ValueError:
                continue
            if bucket == "minute":
                key = dt.strftime("%H:%M")
            else:
                key = dt.strftime("%H:00")
            buckets[key] = buckets.get(key, 0) + 1
        return sorted(buckets.items())

    # ------------------------------------------------------------------
    # 明细

    def details(self, filters: Filters | None = None, limit: int = 200) -> list[dict[str, Any]]:
        """错误明细：最近 N 条 ERROR 记录（含错误消息）。"""
        f = self._scope(filters)
        err_f = Filters(
            levels=f.levels,
            kinds=["error"],
            file_ids=f.file_ids,
            time_start_epoch=f.time_start_epoch,
            time_end_epoch=f.time_end_epoch,
            keyword=f.keyword,
        )
        return self._engine.errors(err_f, limit=limit)

    def stack(self, error_id: int, limit: int = 2000) -> list[dict[str, Any]]:
        """取一条错误的完整堆栈（头部 + 所有堆栈行）。"""
        return self._engine.error_stacks(error_id, limit=limit)

    def groups(self, filters: Filters | None = None, limit: int = 50) -> list[dict[str, Any]]:
        """错误分组：每条 ERROR 作为一个组，含堆栈行数。

        error_groups 内部已过滤 e.kind='error'，因此这里不能传 kinds，
        否则自连接中未加前缀的 kind 列会产生歧义。
        """
        f = self._scope(filters)
        clean = Filters(
            levels=f.levels,
            file_ids=f.file_ids,
            time_start_epoch=f.time_start_epoch,
            time_end_epoch=f.time_end_epoch,
            keyword=f.keyword,
        )
        return self._engine.error_groups(clean, limit=limit)


def _error_type(msg: str) -> str:
    """从错误消息中提取可读的类型标签。

    优先匹配：
      * "实体类别:com.xxx.ClassName" → 取 ClassName
      * 含 "Exception"/"Error" 的关键词
      * 否则截取前 60 字符
    """
    import re

    m = re.search(r"实体类别:[\w.]*\.(\w+)", msg)
    if m:
        return "查询实体失败:" + m.group(1)
    m = re.search(r"([\w.]+Exception(?:[:：]|$))", msg)
    if m:
        return m.group(1).rstrip(":：")
    m = re.search(r"([\w.]+Error(?:[:：]|$))", msg)
    if m:
        return m.group(1).rstrip(":：")
    return msg[:60] + ("..." if len(msg) > 60 else "")
