"""HyCommon 分析器门面：统一暴露所有分析维度。

UI 面板通过这一个类访问全部分析能力，方便未来在菜单/导出中复用。
"""
from __future__ import annotations

from ...storage.query_engine import QueryEngine
from .error_stats import ErrorStatsAnalyzer
from .large_result import LargeResultAnalyzer
from .service_stats import ServiceStatsAnalyzer
from .sql_perf import SqlPerfAnalyzer
from .time_series import TimeSeriesAnalyzer


class HyCommonAnalyzers:
    """聚合所有 HyCommon 分析器。每个分析器提供 summary() + details()。"""

    def __init__(self, engine: QueryEngine):
        self.sql = SqlPerfAnalyzer(engine)
        self.service = ServiceStatsAnalyzer(engine)
        self.error = ErrorStatsAnalyzer(engine)
        self.time = TimeSeriesAnalyzer(engine)
        self.large = LargeResultAnalyzer(engine)

    def set_scope(self, file_ids: list[int] | None) -> None:
        """Restrict all analyzers to specific files (None = all files)."""
        for a in (self.sql, self.service, self.error, self.time, self.large):
            a.set_scope(file_ids)

    def refresh(self) -> None:
        """刷新所有缓存（当前无缓存，占位便于后续优化）。"""
