"""通用分析明细表格：列定义 + 数据，供各分析 Tab 复用。

与原始日志表格不同，这是「完整结果」表格——分析结果的明细行数有限
（几百到几千），一次加载进 QStandardItemModel 即可，无需虚拟滚动。

长内容展示策略：
  * 悬停单元格显示完整内容 tooltip（超长文本不截断信息）
  * 双击行弹出详情对话框，展示该行所有列的完整内容（可滚动、可复制）
  * 列宽可手动拖动（Interactive）
"""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QTableView,
    QVBoxLayout,
)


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

        # 双击行 → 完整内容详情对话框
        self.doubleClicked.connect(self._on_double_click)

    def set_data(self, rows: list[dict[str, Any]]) -> None:
        self._model.setRowCount(0)
        self._model.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, (key, _t, _w) in enumerate(self._columns):
                value = row.get(key, "")
                if value is None:
                    value = ""
                item = QStandardItem(str(value))
                item.setToolTip(str(value))  # 悬停显示完整内容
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

    # ------------------------------------------------------------------

    def _on_double_click(self, index) -> None:
        row = index.row()
        if row < 0 or row >= self._model.rowCount():
            return
        data: dict[str, str] = {}
        for c, (key, title, _w) in enumerate(self._columns):
            item = self._model.item(row, c)
            data[title] = item.text() if item else ""
        _DetailDialog(self, data).exec()


class _DetailDialog(QDialog):
    """显示一行所有列完整内容的对话框，支持滚动与复制。"""

    def __init__(self, parent, data: dict[str, str]):
        super().__init__(parent)
        self.setWindowTitle("明细详情")
        self.resize(720, 520)

        lay = QVBoxLayout(self)

        for title, value in data.items():
            lay.addWidget(QLabel(f"<b>{title}</b>"))
            # 短内容用单行标签，长内容用可滚动文本框
            if len(value) <= 200:
                lbl = QLabel(value)
                lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
                lbl.setWordWrap(True)
                lay.addWidget(lbl)
            else:
                txt = QPlainTextEdit()
                txt.setPlainText(value)
                txt.setReadOnly(True)
                txt.setMaximumHeight(180)
                lay.addWidget(txt)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        btn_close = QPushButton("关闭")
        btn_close.clicked.connect(self.accept)
        btn_row.addWidget(btn_close)
        lay.addLayout(btn_row)
