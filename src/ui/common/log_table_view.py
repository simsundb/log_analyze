"""Virtual-scrolling log table: QTableView + paged QAbstractTableModel.

The model lazily fetches rows from SQLite in blocks, so the UI only ever holds
a handful of rows in memory regardless of the result size (millions of rows).
"""
from __future__ import annotations

from typing import Any, Optional

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QTableView, QAbstractItemView

from ...storage.query_engine import Filters, QueryEngine

#: how many rows the model fetches per SQL round-trip
_BLOCK = 500

_LEVEL_COLORS = {
    "ERROR": QColor("#fdecea"),
    "WARN": QColor("#fff8e1"),
}


class LogTableModel(QAbstractTableModel):
    def __init__(
        self,
        engine: QueryEngine,
        columns: list[tuple[str, str]],
        filters: Optional[Filters] = None,
        parent=None,
    ):
        """``columns`` is a list of (key, title) where key is a column name
        from :meth:`QueryEngine.page` (plus ``sql``/``api_url``... which are
        only resolved when a structured row needs them)."""
        super().__init__(parent)
        self._engine = engine
        self._columns = columns
        self._filters = filters or Filters()
        self._cache: dict[int, list[dict[str, Any]]] = {}
        self._total = -1  # unknown until first rowCount()
        #: 最多显示多少行；None = 不限
        self._limit: int | None = None

    # -- filter handling --------------------------------------------------

    @property
    def filters(self) -> Filters:
        return self._filters

    def set_filters(self, filters: Filters, limit: int | None = None) -> None:
        self.beginResetModel()
        self._filters = filters
        self._limit = limit
        self._cache.clear()
        self._total = -1
        self.endResetModel()

    def refresh(self) -> None:
        self.beginResetModel()
        self._cache.clear()
        self._total = -1
        self.endResetModel()

    # -- Qt model interface ----------------------------------------------

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        if parent.isValid():
            return 0
        if self._total < 0:
            self._total = self._engine.count(self._filters)
            if self._limit is not None:
                self._total = min(self._total, self._limit)
        return self._total

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return len(self._columns)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return self._columns[section][1]
        return None

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        row = index.row()
        block = self._block_containing(row)
        if block is None:
            return None
        rec = block[row % _BLOCK]
        key = self._columns[index.column()][0]
        if role in (Qt.DisplayRole, Qt.ToolTipRole):
            value = rec.get(key, "")
            if value is None:
                value = ""
            if role == Qt.ToolTipRole and key == "message":
                return value
            return str(value)
        if role == Qt.BackgroundRole:
            level = rec.get("level", "")
            if level in _LEVEL_COLORS:
                return _LEVEL_COLORS[level]
        if role == Qt.ForegroundRole:
            level = rec.get("level", "")
            if level == "ERROR":
                return QColor("#c62828")
        if role == Qt.TextAlignmentRole:
            key = self._columns[index.column()][0]
            if key in ("line_no", "latency", "row_count"):
                return int(Qt.AlignRight | Qt.AlignVCenter)
        return None

    def _block_containing(self, row: int) -> Optional[list[dict[str, Any]]]:
        # 不超过 limit 限制
        if self._limit is not None and row >= self._limit:
            return None
        blk = row // _BLOCK
        if blk in self._cache:
            return self._cache[blk]
        off = blk * _BLOCK
        # 分页到 limit 时截断
        if self._limit is not None and off >= self._limit:
            return []
        f = Filters(
            levels=self._filters.levels,
            kinds=self._filters.kinds,
            time_start_epoch=self._filters.time_start_epoch,
            time_end_epoch=self._filters.time_end_epoch,
            keyword=self._filters.keyword,
            message_like=self._filters.message_like,
            limit=_BLOCK,
            offset=off,
            order_by=self._filters.order_by,
        )
        rows = self._engine.page(f, order="ASC")
        if self._limit is not None:
            rows = rows[: self._limit - off]
        if not rows and off == 0:
            return []
        self._cache[blk] = rows
        return rows

    def entry_id_at(self, row: int) -> Optional[int]:
        block = self._block_containing(row)
        if block is None:
            return None
        return block[row % _BLOCK].get("id")


class LogTableView(QTableView):
    """QTableView pre-configured for virtualized log browsing."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setAlternatingRowColors(True)
        self.setWordWrap(False)
        self.verticalHeader().setVisible(False)
        self.horizontalHeader().setStretchLastSection(True)
        self.setSortingEnabled(False)

    def auto_size_columns(self, widths: Optional[dict[str, int]] = None) -> None:
        widths = widths or {}
        header = self.horizontalHeader()
        for i, (key, _title) in enumerate(self.model()._columns):
            if key in widths:
                header.resizeSection(i, widths[key])
