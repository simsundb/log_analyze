"""HyFramework 分析器门面：统一暴露所有分析维度。"""
from __future__ import annotations

from ...storage.query_engine import QueryEngine
from .framework_error import FrameworkErrorAnalyzer
from .param_warn import ParamWarnAnalyzer
from .service_call import ServiceCallAnalyzer


class HyFrameworkAnalyzers:
    def __init__(self, engine: QueryEngine):
        self.service = ServiceCallAnalyzer(engine)
        self.error = FrameworkErrorAnalyzer(engine)
        self.param = ParamWarnAnalyzer(engine)

    def set_scope(self, file_ids: list[int] | None) -> None:
        for a in (self.service, self.error, self.param):
            a.set_scope(file_ids)
