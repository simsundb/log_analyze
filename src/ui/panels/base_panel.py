"""Abstract analysis panel. Subclass per log type."""
from __future__ import annotations

from PySide6.QtWidgets import QWidget

from ...storage.query_engine import QueryEngine


class BasePanel(QWidget):
    """One analysis workspace for a single log format.

    Subclasses implement :meth:`build_ui` to construct the inner tabs. The
    panel is (re)built by the manager each time the user switches log type or
    loads a new index, so it must not cache engine state across builds.
    """

    #: which parser this panel serves
    parser_name: str = ""

    #: 分析维度 key → 对应的 Tab 名（用于维度勾选过滤）。
    #: 面板子类覆盖此映射，维度 key 需与左侧「分析维度」勾选项一致。
    dimension_tabs: dict[str, list[str]] = {}

    def __init__(self, engine: QueryEngine, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.build_ui()

    def build_ui(self) -> None:
        """Create child widgets. Override in subclasses."""

    def refresh(self) -> None:
        """Re-run all analysis queries against current engine state.
        Called by the manager after new files finish indexing, so the panel
        reflects the latest data even if it is already open."""

    def set_file_scope(self, file_id: int) -> None:
        """Restrict analysis to one file (``-1`` = all files).
        Default no-op; log-type panels that support per-file reports override it."""
