"""Search bar: keyword input + level/kind selectors + time range.

Uses a two-row layout with comfortably sized controls and clear labels.
"""
from __future__ import annotations

from PySide6.QtCore import QDate, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QWidget,
)

from ...storage.query_engine import Filters


class SearchBar(QWidget):
    """Filter controls. Emits :attr:`filters_changed` on every change."""

    filters_changed = Signal()

    def __init__(self, levels: list[str] | None = None, parent=None):
        super().__init__(parent)
        self._levels = levels or ["ERROR", "WARN", "INFO", "DEBUG"]

        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)

        # ---- row 0: keyword (stretches) ----
        self._keyword = QLineEdit()
        self._keyword.setPlaceholderText("搜索关键词...")
        self._keyword.setClearButtonEnabled(True)
        self._keyword.setMinimumHeight(30)
        self._keyword.textChanged.connect(self._emit)
        grid.addWidget(self._keyword, 0, 0, 1, 4)

        # ---- row 1: level | kind | time range | apply ----
        self._level_box = QComboBox()
        self._level_box.setMinimumHeight(30)
        self._level_box.setMinimumWidth(110)
        self._level_box.addItem("全部级别", None)
        for lv in self._levels:
            self._level_box.addItem(lv, lv)
        self._level_box.currentIndexChanged.connect(self._emit)
        grid.addWidget(QLabel("级别"), 1, 0)
        grid.addWidget(self._level_box, 1, 1)

        self._kind_box = QComboBox()
        self._kind_box.setMinimumHeight(30)
        self._kind_box.setMinimumWidth(110)
        self._kind_box.addItem("全部类型", None)
        self._kind_box.addItem("SQL调用", "dbcall")
        self._kind_box.addItem("大结果集", "large_result")
        self._kind_box.addItem("错误", "error")
        self._kind_box.addItem("堆栈", "stack_line")
        self._kind_box.currentIndexChanged.connect(self._emit)
        grid.addWidget(QLabel("类型"), 1, 2)
        grid.addWidget(self._kind_box, 1, 3)

        self._use_time = QCheckBox("时间范围")
        self._use_time.setMinimumHeight(30)
        self._use_time.toggled.connect(self._toggle_time)
        grid.addWidget(self._use_time, 1, 4)

        self._start = QDateEdit()
        self._start.setCalendarPopup(True)
        self._start.setMinimumHeight(30)
        self._start.setMinimumWidth(120)
        self._start.setDate(QDate.currentDate().addDays(-1))
        self._start.setEnabled(False)
        self._start.dateChanged.connect(self._emit)
        grid.addWidget(self._start, 1, 5)

        self._end = QDateEdit()
        self._end.setCalendarPopup(True)
        self._end.setMinimumHeight(30)
        self._end.setMinimumWidth(120)
        self._end.setDate(QDate.currentDate())
        self._end.setEnabled(False)
        self._end.dateChanged.connect(self._emit)
        grid.addWidget(self._end, 1, 6)

        self._btn = QPushButton("应用筛选")
        self._btn.setMinimumHeight(30)
        self._btn.setMinimumWidth(90)
        self._btn.clicked.connect(self._emit)
        grid.addWidget(self._btn, 1, 7)

        grid.setColumnStretch(0, 0)
        grid.setColumnStretch(3, 1)

    def _toggle_time(self, on: bool) -> None:
        self._start.setEnabled(on)
        self._end.setEnabled(on)
        if on:
            self._emit()

    def _emit(self) -> None:
        self.filters_changed.emit()

    def filters(self) -> Filters:
        f = Filters()
        kw = self._keyword.text().strip()
        if kw:
            f.keyword = kw
        lv = self._level_box.currentData()
        if lv:
            f.levels = [lv]
        kd = self._kind_box.currentData()
        if kd:
            f.kinds = [kd]
        if self._use_time.isChecked():
            start = self._start.date().startOfDay()
            end = self._end.date().addDays(1).startOfDay()
            f.time_start_epoch = int(start.toSecsSinceEpoch() * 1000)
            f.time_end_epoch = int(end.toSecsSinceEpoch() * 1000)
        return f

    def set_keyword(self, text: str) -> None:
        self._keyword.setText(text)
