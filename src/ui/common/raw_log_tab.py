"""Raw log browsing tab: search bar + virtualized table.

This tab is shared by every log type — it needs no format knowledge beyond the
base columns provided by :meth:`QueryEngine.page`.
"""
from __future__ import annotations

from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from ...storage.query_engine import QueryEngine
from .log_table_view import LogTableModel, LogTableView
from .search_bar import SearchBar

_COLUMNS = [
    ("line_no", "行号"),
    ("ts", "时间"),
    ("level", "级别"),
    ("thread", "线程"),
    ("kind", "类型"),
    ("message", "内容"),
]

_WIDTHS = {"line_no": 70, "ts": 170, "level": 60, "thread": 160, "kind": 90}


class RawLogTab(QWidget):
    def __init__(self, engine: QueryEngine, parent=None):
        super().__init__(parent)
        self.engine = engine
        self._file_ids: list[int] | None = None
        self.model = LogTableModel(engine, _COLUMNS)
        self.table = LogTableView()
        self.table.setModel(self.model)
        self.table.auto_size_columns(_WIDTHS)

        self.search = SearchBar(levels=["ERROR", "WARN", "INFO", "DEBUG"])
        self.search.filters_changed.connect(self._apply_filters)

        self._count_label = QLabel("")
        self._apply_filters()

        top = QWidget()
        tl = QHBoxLayout(top)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.addWidget(self.search, 1)
        tl.addWidget(self._count_label)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(6)
        lay.addWidget(top)
        lay.addWidget(self.table, 1)

    def set_file_ids(self, file_ids: list[int] | None) -> None:
        self._file_ids = file_ids
        self._apply_filters()

    def _apply_filters(self) -> None:
        f = self.search.filters()
        f.file_ids = self._file_ids
        self.model.set_filters(f)
        self._count_label.setText(f"共 {self.model.rowCount():,} 条")

    def refresh(self) -> None:
        self.model.refresh()
        self._count_label.setText(f"共 {self.model.rowCount():,} 条")
