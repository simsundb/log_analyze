"""Reusable stat-card strip showing key numbers at the top of a tab."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget


class StatCard(QFrame):
    def __init__(self, title: str, value: str, parent=None):
        super().__init__(parent)
        self.setObjectName("statCard")
        self.setFrameShape(QFrame.StyledPanel)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(4)

        self._title = QLabel(title)
        self._title.setObjectName("statCardTitle")
        self._title.setAlignment(Qt.AlignLeft)

        self._value = QLabel(value)
        self._value.setObjectName("statCardValue")
        self._value.setAlignment(Qt.AlignLeft)

        lay.addWidget(self._title)
        lay.addWidget(self._value)

    def set_value(self, value: str) -> None:
        self._value.setText(value)


class StatsCards(QWidget):
    def __init__(self, items: list[tuple[str, str]], parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self._cards: list[StatCard] = []
        for title, value in items:
            card = StatCard(title, value)
            self._cards.append(card)
            lay.addWidget(card, 1)

    def set_value(self, index: int, value: str) -> None:
        self._cards[index].set_value(value)
