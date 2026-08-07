"""Matplotlib chart widget embedded in a Qt layout.

Analysis tabs draw small charts here. All drawing happens through helper
functions so tabs stay declarative; the widget owns the figure so export code
can reuse the same figures later.
"""
from __future__ import annotations

from typing import Optional

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtWidgets import QSizePolicy, QVBoxLayout, QWidget

_FIGSIZE = (6.2, 3.4)
_DPI = 100

#: shared qualitative palette (colorblind-friendly)
PALETTE = ["#4c72b0", "#dd8452", "#55a868", "#c44e52", "#8172b3",
           "#937860", "#da8bc3", "#8c8c8c", "#ccb974", "#64b5cd"]


class ChartWidget(QWidget):
    """A QWidget wrapping one matplotlib figure with a fixed aspect."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.figure = Figure(figsize=_FIGSIZE, dpi=_DPI)
        self.figure.subplots_adjust(left=0.10, right=0.97, top=0.92, bottom=0.16)
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.canvas.setSizePolicy(
            QSizePolicy.Expanding, QSizePolicy.Expanding
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.canvas)

    def clear(self) -> None:
        self.figure.clear()
        self.figure.subplots_adjust(left=0.10, right=0.97, top=0.92, bottom=0.16)
        self.canvas.draw_idle()

    # -- convenience plotters ----------------------------------------------

    def bar(self, labels, values, title="", ylabel="", color=None):
        self.clear()
        ax = self.figure.add_subplot(111)
        ax.bar(labels, values, color=color or PALETTE[0])
        ax.set_title(title, fontsize=10)
        ax.set_ylabel(ylabel, fontsize=9)
        for lbl in ax.get_xticklabels():
            lbl.set_rotation(30)
            lbl.set_horizontalalignment("right")
        self.canvas.draw_idle()

    def pie(self, labels, values, title=""):
        self.clear()
        ax = self.figure.add_subplot(111)
        colors = [PALETTE[i % len(PALETTE)] for i in range(len(labels))]
        ax.pie(values, labels=labels, colors=colors, autopct="%1.1f%%",
               startangle=90, textprops={"fontsize": 8})
        ax.set_title(title, fontsize=10)
        self.canvas.draw_idle()

    def table_chart(self, headers, rows, title="", col_widths=None):
        """Draw a compact data table inside the figure (for exports that
        need a self-contained visual)."""
        self.clear()
        ax = self.figure.add_subplot(111)
        ax.axis("off")
        ax.set_title(title, fontsize=10)
        table = ax.table(cellText=rows, colLabels=headers, loc="center",
                         colWidths=col_widths)
        table.auto_set_font_size(False)
        table.set_fontsize(8)
        table.scale(1.0, 1.3)
        self.canvas.draw_idle()
