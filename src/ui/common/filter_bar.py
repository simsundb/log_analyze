"""通用过滤栏：数值阈值过滤（如最低耗时 / 最小调用次数 / 最低行数）。

用于分析 Tab 顶部的条件过滤，通过 :attr:`changed` 信号通知外层重新加载数据。
"""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QWidget,
)


class FilterBar(QWidget):
    """带启用开关的数值阈值过滤栏。

    启用后返回设定的阈值，未启用返回 None。
    """

    #: 用户调整过滤条件（含启用/值/清除）后触发
    changed = Signal()

    def __init__(
        self,
        label: str,
        suffix: str = "",
        default: int = 0,
        min_value: int = 0,
        max_value: int = 1_000_000_000,
        parent=None,
    ):
        super().__init__(parent)
        self._label_text = label
        self._suffix = suffix

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        self._enable = QCheckBox(label)
        self._enable.setMinimumHeight(28)
        self._enable.toggled.connect(self._on_toggle)
        lay.addWidget(self._enable)

        self._spin = QSpinBox()
        self._spin.setMinimumHeight(28)
        self._spin.setRange(min_value, max_value)
        self._spin.setValue(default)
        self._spin.setEnabled(False)
        self._spin.setSuffix(suffix)
        self._spin.valueChanged.connect(lambda _v: self.changed.emit())
        lay.addWidget(self._spin)

        self._btn = QPushButton("清除")
        self._btn.setMinimumHeight(28)
        self._btn.setEnabled(False)
        self._btn.clicked.connect(self.reset)
        lay.addWidget(self._btn)

        lay.addStretch(1)

    def threshold(self) -> int | None:
        """当前生效的阈值；未启用时返回 None。"""
        return self._spin.value() if self._enable.isChecked() else None

    def reset(self) -> None:
        self._enable.blockSignals(True)
        self._spin.blockSignals(True)
        self._enable.setChecked(False)
        self._spin.setEnabled(False)
        self._btn.setEnabled(False)
        self._enable.blockSignals(False)
        self._spin.blockSignals(False)
        self.changed.emit()

    def _on_toggle(self, on: bool) -> None:
        self._spin.setEnabled(on)
        self._btn.setEnabled(on)
        self.changed.emit()
