"""Left sidebar: log-type selector, file list, and analysis start button."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class FilePanel(QWidget):
    #: emitted when the user requests analysis with the selected files
    analyze_requested = Signal()
    #: emitted when the selected log type changes
    type_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(280)
        self._files: list[str] = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(8)

        # --- log type ---
        lay.addWidget(QLabel("日志类型"))
        self._type_combo = QComboBox()
        self._type_combo.setMinimumWidth(200)
        self._type_combo.currentIndexChanged.connect(self._on_type_changed)
        lay.addWidget(self._type_combo)

        # --- file list ---
        lay.addWidget(QLabel("日志文件"))
        self._file_list = QListWidget()
        self._file_list.setSelectionMode(QListWidget.ExtendedSelection)
        self._file_list.setAlternatingRowColors(True)
        lay.addWidget(self._file_list, 1)

        # --- buttons ---
        btn_row = QHBoxLayout()
        self._add_btn = QPushButton("添加文件")
        self._clear_btn = QPushButton("清空")
        self._add_btn.clicked.connect(self._pick_files)
        self._clear_btn.clicked.connect(self.clear_files)
        btn_row.addWidget(self._add_btn)
        btn_row.addWidget(self._clear_btn)
        lay.addLayout(btn_row)

        self._analyze_btn = QPushButton("开始分析")
        self._analyze_btn.setEnabled(False)
        self._analyze_btn.clicked.connect(self.analyze_requested.emit)
        lay.addWidget(self._analyze_btn)

    # -- log types --------------------------------------------------------

    def set_log_types(self, names: list[str], current: str = "") -> None:
        self._type_combo.blockSignals(True)
        self._type_combo.clear()
        self._type_combo.addItems(names)
        if current and current in names:
            self._type_combo.setCurrentText(current)
        self._type_combo.blockSignals(False)
        if self._type_combo.currentText() != current and current in names:
            self._type_combo.setCurrentText(current)

    def current_type(self) -> str:
        return self._type_combo.currentText()

    def _on_type_changed(self) -> None:
        self.type_changed.emit(self.current_type())

    # -- files --------------------------------------------------------------

    def selected_files(self) -> list[str]:
        sel = self._file_list.selectedItems()
        if sel:
            return [s.data(Qt.UserRole) for s in sel]
        return list(self._files)  # no selection -> all loaded

    def _pick_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "选择日志文件",
            os.getcwd(),
            "日志文件 (*.log *.txt);;所有文件 (*)",
        )
        if not paths:
            return
        self.add_files(paths)

    def add_files(self, paths: list[str]) -> None:
        for p in paths:
            if p in self._files:
                continue
            self._files.append(p)
            item = QListWidgetItem(os.path.basename(p))
            item.setData(Qt.UserRole, p)
            item.setToolTip(p)
            self._file_list.addItem(item)
        self._analyze_btn.setEnabled(bool(self._files))

    def clear_files(self) -> None:
        self._files.clear()
        self._file_list.clear()
        self._analyze_btn.setEnabled(False)
