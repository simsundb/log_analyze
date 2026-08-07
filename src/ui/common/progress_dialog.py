"""Modal progress dialog used while indexing large files."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)


class ProgressDialog(QDialog):
    def __init__(self, title="处理中", parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(420)

        lay = QVBoxLayout(self)

        self._label = QLabel("准备中...")
        self._label.setWordWrap(True)
        lay.addWidget(self._label)

        self._bar = QProgressBar()
        self._bar.setRange(0, 0)  # indeterminate until files are known
        lay.addWidget(self._bar)

        self._file_label = QLabel("")
        lay.addWidget(self._file_label)

        self._cancel_btn = QPushButton("取消")
        lay.addWidget(self._cancel_btn)

        self._cancel_btn.clicked.connect(self.reject)

    def set_total_files(self, n: int) -> None:
        if n > 0:
            self._bar.setRange(0, n)
        else:
            self._bar.setRange(0, 0)

    def set_file_progress(self, current: int, total: int, name: str = "") -> None:
        if total > 0:
            self._bar.setRange(0, total)
            self._bar.setValue(current)
            self._label.setText(f"正在解析文件 {current}/{total}")
            self._file_label.setText(name)
        else:
            self._label.setText("解析中...")
            self._file_label.setText(name)

    def set_done(self, summary: str) -> None:
        self._bar.setRange(0, 1)
        self._bar.setValue(1)
        self._label.setText(summary)
