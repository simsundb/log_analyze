"""通用分析明细表格：列定义 + 数据，供各分析 Tab 复用。

与原始日志表格不同，这是「完整结果」表格——分析结果的明细行数有限
（几百到几千），一次加载进 QStandardItemModel 即可，无需虚拟滚动。
"""
from __future__ import annotations

from typing import Any

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QTableView,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QStandardItemModel, QStandardItem


class DetailTableView(QTableView):
    """结果表格。构造时传入列定义与数据。"""

    def __init__(self, columns: list[tuple[str, str, int]], parent=None):
        """columns: (key, title, width)。key 为数据 dict 的字段名。"""
        super().__init__(parent)
        self._columns = columns
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setAlternatingRowColors(True)
        self.verticalHeader().setVisible(False)

        self._model = QStandardItemModel(self)
        self._model.setHorizontalHeaderLabels([c[1] for c in columns])
        self.setModel(self._model)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.horizontalHeader().setStretchLastSection(True)
        for i, (_k, _t, w) in enumerate(columns):
            self.setColumnWidth(i, w)

    def set_data(self, rows: list[dict[str, Any]]) -> None:
        self._model.setRowCount(0)
        self._model.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, (key, _t, _w) in enumerate(self._columns):
                value = row.get(key, "")
                if value is None:
                    value = ""
                item = QStandardItem(str(value))
                if key in ("latency", "row_count", "calls", "total_rows", "avg_latency", "max_latency", "threshold", "n"):
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self._model.setItem(r, c, item)
        # 简单着色：ERROR 行红字
        for r, row in enumerate(rows):
            level = row.get("level", "")
            if level == "ERROR":
                for c in range(len(self._columns)):
                    it = self._model.item(r, c)
                    if it:
                        it.setForeground(QColor("#c62828"))

    def clear(self) -> None:
        self._model.setRowCount(0)
