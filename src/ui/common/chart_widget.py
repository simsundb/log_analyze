"""Matplotlib chart widget embedded in a Qt layout.

Design goals:
  * Category caps — never draw more than ``MAX_CATEGORIES`` slices/bars;
    the rest are aggregated into "其他".
  * Readable labels — x-tick rotation + truncation, legends instead of
    overlapping inline labels.
  * A consistent, modern qualitative palette and light grid.
"""
from __future__ import annotations

from typing import Optional

import matplotlib

matplotlib.rcParams["font.sans-serif"] = [
    "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei",
    "Noto Sans CJK SC", "WenQuanYi Micro Hei", "Arial",
]
matplotlib.rcParams["axes.unicode_minus"] = False

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtWidgets import QSizePolicy, QVBoxLayout, QWidget

_FIGSIZE = (6.6, 3.6)
_DPI = 100

#: max slices/bars shown; excess folds into "其他"
MAX_CATEGORIES = 10
#: max label length (chars) before truncation
MAX_LABEL = 14
#: aggregated label for excess categories
OTHER_LABEL = "其他"

#: qualitative palette (colorblind-friendly)
PALETTE = [
    "#4c72b0", "#dd8452", "#55a868", "#c44e52", "#8172b3",
    "#937860", "#da8bc3", "#64b5cd", "#f4b8a8", "#8fbfa8",
]

_GRID_COLOR = "#e3e6ea"


def cap_categories(labels: list, values: list) -> tuple[list, list, list]:
    """Return (labels, values, colors) with excess folded into 其他.

    Keeps the top ``MAX_CATEGORIES`` by value; sums the rest under
    OTHER_LABEL. Input lengths must match.
    """
    if len(labels) <= MAX_CATEGORIES:
        return list(labels), list(values), [PALETTE[i % len(PALETTE)] for i in range(len(labels))]
    pairs = sorted(zip(labels, values), key=lambda p: p[1], reverse=True)
    top = pairs[: MAX_CATEGORIES - 1]
    rest = pairs[MAX_CATEGORIES - 1 :]
    labels_out = [str(l) for l, _ in top] + [OTHER_LABEL]
    values_out = [v for _, v in top] + [sum(v for _, v in rest)]
    colors = [PALETTE[i % len(PALETTE)] for i in range(len(labels_out))]
    return labels_out, values_out, colors


def _truncate(label: str, maxlen: int = MAX_LABEL) -> str:
    label = str(label)
    return label if len(label) <= maxlen else label[: maxlen - 1] + "…"


def _style_ax(ax) -> None:
    ax.grid(axis="y", color=_GRID_COLOR, linewidth=0.7, alpha=0.8)
    ax.set_axisbelow(True)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    for spine in ("left", "bottom"):
        ax.spines[spine].set_color("#c8ccd3")


class ChartWidget(QWidget):
    """A QWidget wrapping one matplotlib figure with a fixed aspect."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.figure = Figure(figsize=_FIGSIZE, dpi=_DPI)
        self.figure.subplots_adjust(left=0.11, right=0.98, top=0.90, bottom=0.24)
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.canvas.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.canvas)

    def clear(self) -> None:
        self.figure.clear()
        self.figure.subplots_adjust(left=0.11, right=0.98, top=0.90, bottom=0.24)
        self.canvas.draw_idle()

    # -- convenience plotters ----------------------------------------------

    def bar(self, labels, values, title="", ylabel="", color=None):
        """Vertical bars with a category cap and truncated tick labels."""
        labels, values, colors = cap_categories(labels, values)
        if not values:
            self.clear()
            ax = self.figure.add_subplot(111)
            ax.text(0.5, 0.5, "无数据", ha="center", va="center",
                    fontsize=10, color="#999")
            ax.set_title(title, fontsize=10, fontweight="bold")
            ax.set_xticks([]); ax.set_yticks([])
            self.canvas.draw_idle()
            return
        self.clear()
        ax = self.figure.add_subplot(111)
        bars = ax.bar(
            range(len(values)),
            values,
            color=colors,
            width=0.62,
            edgecolor="white",
            linewidth=0.5,
        )
        ax.set_xticks(range(len(labels)))
        ax.set_xticklabels([_truncate(l) for l in labels], rotation=30,
                           ha="right", fontsize=8)
        ax.set_title(title, fontsize=10, fontweight="bold")
        ax.set_ylabel(ylabel, fontsize=9)
        _style_ax(ax)
        # value labels on top of bars (skip tiny ones to avoid clutter)
        for bar, v in zip(bars, values):
            if v > 0:
                ax.text(bar.get_x() + bar.get_width() / 2, v,
                        f"{v:g}", ha="center", va="bottom", fontsize=7,
                        color="#555")
        self.canvas.draw_idle()

    def pie(self, labels, values, title=""):
        """Donut pie with a category cap and a side legend for long labels."""
        labels, values, colors = cap_categories(labels, values)
        if not values or sum(values) == 0:
            self.clear()
            ax = self.figure.add_subplot(111)
            ax.text(0.5, 0.5, "无数据", ha="center", va="center",
                    fontsize=10, color="#999")
            ax.set_title(title, fontsize=10, fontweight="bold")
            ax.set_xticks([]); ax.set_yticks([])
            self.canvas.draw_idle()
            return
        self.clear()
        ax = self.figure.add_subplot(111)
        wedges, _texts, autotexts = ax.pie(
            values,
            labels=None,
            colors=colors,
            autopct="%1.0f%%",
            startangle=90,
            counterclock=False,
            wedgeprops=dict(width=0.42, edgecolor="white", linewidth=1),
            pctdistance=0.78,
            textprops=dict(fontsize=8, color="#333"),
        )
        for at in autotexts:
            at.set_fontsize(7.5)
        ax.set_title(title, fontsize=10, fontweight="bold")
        # legend with full (truncated) labels + percentages
        pct = [(v / sum(values)) * 100 if sum(values) else 0 for v in values]
        legend_labels = [
            f"{_truncate(l)}  {p:.0f}%"
            for l, p in zip(labels, pct)
        ]
        ax.legend(
            wedges,
            legend_labels,
            loc="center left",
            bbox_to_anchor=(1.0, 0.5),
            fontsize=7.5,
            frameon=False,
            title=title,
        )
        self.figure.subplots_adjust(right=0.62)
        self.canvas.draw_idle()

    def table_chart(self, headers, rows, title="", col_widths=None):
        """Compact data table inside the figure (for self-contained exports)."""
        self.clear()
        ax = self.figure.add_subplot(111)
        ax.axis("off")
        ax.set_title(title, fontsize=10, fontweight="bold")
        table = ax.table(cellText=rows, colLabels=headers, loc="center",
                         colWidths=col_widths)
        table.auto_set_font_size(False)
        table.set_fontsize(8)
        table.scale(1.0, 1.4)
        self.canvas.draw_idle()
