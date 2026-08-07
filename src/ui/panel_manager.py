"""Manages the current analysis panel and swaps it on log-type change."""
from __future__ import annotations

from PySide6.QtWidgets import QStackedWidget

from ..storage.query_engine import QueryEngine
from .panels.panel_registry import panel_for
from .panels.base_panel import BasePanel
from .common.raw_log_tab import RawLogTab


class PanelManager(QStackedWidget):
    """Holds all panels in a stack, one per (parser_name, engine).

    When no panel exists for a parser yet, a default is created with just the
    shared raw-log tab. Subclass panels are looked up in the panel registry.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._panels: dict[str, BasePanel] = {}
        self._default_raw: dict[str, RawLogTab] = {}
        self._engine: QueryEngine | None = None

    def set_engine(self, engine: QueryEngine) -> None:
        self._engine = engine
        # Rebuild stack: panel instances cache engine state, so recreate on
        # new index to avoid stale analysis.
        self._reset_stack()

    def current_parser_name(self) -> str | None:
        w = self.currentWidget()
        if isinstance(w, BasePanel):
            return w.parser_name
        for name, raw in self._default_raw.items():
            if raw is w:
                return name
        return None

    def show_parser(self, parser_name: str) -> None:
        for i in range(self.count()):
            w = self.widget(i)
            name = getattr(w, "parser_name", None)
            if name == parser_name:
                self.setCurrentIndex(i)
                return
        # not in stack yet -> build on demand
        panel = self._build(parser_name)
        if panel is not None:
            self.addWidget(panel)
            self.setCurrentWidget(panel)

    def refresh_current(self) -> None:
        w = self.currentWidget()
        if isinstance(w, BasePanel):
            w.refresh()
        elif isinstance(w, RawLogTab):
            w.refresh()

    def set_file_scope(self, file_id: int) -> None:
        """Route a file selection change to the current panel."""
        w = self.currentWidget()
        if isinstance(w, BasePanel):
            w.set_file_scope(file_id)
        elif isinstance(w, RawLogTab):
            w.set_file_ids([file_id] if file_id >= 0 else None)

    # ------------------------------------------------------------------

    def _reset_stack(self) -> None:
        self._panels.clear()
        self._default_raw.clear()
        while self.count():
            self.removeWidget(self.widget(0))

    def _build(self, parser_name: str) -> BasePanel | None:
        if self._engine is None:
            return None
        cls = panel_for(parser_name)
        if cls is None:
            # default panel: raw-log tab only
            raw = RawLogTab(self._engine)
            self._default_raw[parser_name] = raw
            return raw  # raw is a QWidget, BasePanel-compatible enough
        return cls(self._engine)
