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

from PySide6.QtCore import QSortFilterProxyModel, Qt
from PySide6.QtGui import QColor, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QTableView,
    QVBoxLayout,
)


class _SortableProxy(QSortFilterProxyModel):
    """排序代理：数值列按数值排，文本列按字符串排。"""

    def lessThan(self, left, right):  # noqa: N802
        li = self.sourceModel().item(left.row(), left.column())
        ri = self.sourceModel().item(right.row(), right.column())
        if li is None or ri is None:
            return False
        lv = li.data(Qt.UserRole)
        rv = ri.data(Qt.UserRole)
        try:
            return float(lv) < float(rv)
        except (TypeError, ValueError):
            return str(lv) < str(rv)


def section_label(text: str) -> QLabel:
    """美化的小节标题（带图标前缀，用于各分析 Tab 的分段标题）。"""
    lbl = QLabel(text)
    lbl.setStyleSheet(
        "font-weight:600; font-size:13px; color:#2b3a55;"
        "border-left:3px solid #4c72b0; padding-left:6px; margin-top:4px;"
    )
    return lbl


class DetailTableView(QTableView):
    """结果表格。构造时传入列定义与数据，支持点击列名排序。"""

    #: 数值列（排序时按数值而非文本）
    _NUM_KEYS = (
        "latency", "row_count", "calls", "total_rows", "avg_latency",
        "max_latency", "threshold", "n", "count", "stack_lines",
    )

    #: 自定义双击明细对话框工厂；callable(table, row_index, row_dict)。
    #: 不设置时使用默认的通用明细对话框。
    detail_factory = None

    #: 全局最大展示行数（任何窗口最多 100 条）
    _MAX_ROWS = 100

    def __init__(self, columns: list[tuple[str, str, int]], parent=None,
                 sortable: bool = True):
        """columns: (key, title, width)。key 为数据 dict 的字段名。"""
        super().__init__(parent)
        self._columns = columns
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setAlternatingRowColors(True)
        self.verticalHeader().setVisible(False)

        self._model = QStandardItemModel(self)
        self._model.setHorizontalHeaderLabels([c[1] for c in columns])
        if sortable:
            self._proxy = _SortableProxy(self)
            self._proxy.setSourceModel(self._model)
            self.setModel(self._proxy)
            self.setSortingEnabled(True)
        else:
            self._proxy = None
            self.setModel(self._model)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.horizontalHeader().setStretchLastSection(True)
        for i, (_k, _t, w) in enumerate(columns):
            self.setColumnWidth(i, w)

        # 双击行 → 完整内容详情对话框
        self.doubleClicked.connect(self._on_double_click)

        # 底部提示（数据超过上限时显示）——覆盖在表格 viewport 右下角
        self._hint = QLabel(self.viewport())
        self._hint.setStyleSheet(
            "color:#b07810; background:rgba(255,252,240,0.92);"
            "font-size:11px; padding:2px 8px; border:1px solid #e8c86a;"
            "border-radius:3px;"
        )
        self._hint.hide()
        self._hint.raise_()

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        if hasattr(self, "_hint"):
            self._hint.adjustSize()
            self._hint.move(
                self.viewport().width() - self._hint.width() - 6,
                self.viewport().height() - self._hint.height() - 6,
            )

    def set_hint(self, text: str) -> None:
        """设置并显示表格右下角提示（空串隐藏）。"""
        if text:
            self._hint.setText(text)
            self._hint.adjustSize()
            self._hint.move(
                self.viewport().width() - self._hint.width() - 6,
                self.viewport().height() - self._hint.height() - 6,
            )
            self._hint.show()
            self._hint.raise_()
        else:
            self._hint.hide()

    def _update_hint(self, total: int) -> None:
        if total > self._MAX_ROWS:
            self.set_hint(f"仅显示前 {self._MAX_ROWS} 条（共 {total} 条）")
        else:
            self.set_hint("")

    def set_data(self, rows: list[dict[str, Any]]) -> None:
        # 全局限制：任何窗口最多展示 100 条，避免数据过多看不过来
        total = len(rows)
        rows = rows[: self._MAX_ROWS]
        self._update_hint(total)
        # 填充数据期间临时关闭排序，避免空行触发 lessThan
        sorting = self.isSortingEnabled()
        if sorting:
            self.setSortingEnabled(False)
        self._model.setRowCount(0)
        self._model.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, (key, _t, _w) in enumerate(self._columns):
                value = row.get(key, "")
                if value is None:
                    value = ""
                item = QStandardItem(str(value))
                item.setToolTip(str(value))  # 悬停显示完整内容
                if key in self._NUM_KEYS:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                    # UserRole 存数值，供排序代理按数值比较
                    try:
                        item.setData(float(value), Qt.UserRole)
                    except (TypeError, ValueError):
                        pass
                else:
                    item.setData(str(value), Qt.UserRole)
                self._model.setItem(r, c, item)
        # 简单着色：ERROR 行红字
        for r, row in enumerate(rows):
            level = row.get("level", "")
            if level == "ERROR":
                for c in range(len(self._columns)):
                    it = self._model.item(r, c)
                    if it:
                        it.setForeground(QColor("#c62828"))
        if sorting:
            self.setSortingEnabled(True)
            # 重置为默认顺序（无排序指示器）
            self._proxy.sort(-1, Qt.AscendingOrder)

    def clear(self) -> None:
        self._model.setRowCount(0)

    def source_row_for(self, index) -> int:
        """把视图行号（可能经排序代理）映射为源模型行号。"""
        if self._proxy is not None:
            return self._proxy.mapToSource(index).row()
        return index.row()

    # ------------------------------------------------------------------

    def _on_double_click(self, index) -> None:
        # index 来自视图模型（可能是排序代理），映射回源模型行
        if self._proxy is not None:
            src = self._proxy.mapToSource(index)
            row = src.row()
        else:
            row = index.row()
        if row < 0 or row >= self._model.rowCount():
            return
        data: dict[str, str] = {}
        for c, (key, title, _w) in enumerate(self._columns):
            item = self._model.item(row, c)
            data[title] = item.text() if item else ""
        # 若设了自定义明细对话框工厂，交给它处理（可拿到当前行原始数据）
        rows = getattr(self, "_current_rows", None)
        if self.detail_factory is not None:
            row_data = rows[row] if rows and row < len(rows) else data
            self.detail_factory(self, row, row_data)
            return
        _DetailDialog(self, data).exec()


class _DetailDialog(QDialog):
    """显示一行所有列完整内容的对话框。

    布局：短字段用紧凑网格（字段名小标签 + 值），长内容（SQL/错误/堆栈）
    用等宽字体的只读文本框占满剩余空间。窗口尺寸按内容自适应：
    内容少 → 小窗，内容多 → 大窗。
    """

    #: 超过该长度的字段视为长内容（等宽文本框）
    _LONG_THRESHOLD = 120
    #: 网格中每行显示的短字段对数
    _COLS = 3

    def __init__(self, parent, data: dict[str, str]):
        super().__init__(parent)
        self.setWindowTitle("明细详情")
        # 防横向拉伸：长文本由内部文本框滚动，窗口宽度钳制到屏幕可用区域
        screen = self.screen()
        if screen is not None:
            avail = screen.availableGeometry()
            self.setMaximumSize(avail.width(), avail.height())

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        short = {k: v for k, v in data.items() if len(v) <= self._LONG_THRESHOLD}
        long = {k: v for k, v in data.items() if len(v) > self._LONG_THRESHOLD}

        # ---- 顶部：短字段紧凑网格 ----
        if short:
            grid = QGridLayout()
            grid.setHorizontalSpacing(14)
            grid.setVerticalSpacing(6)
            n = self._COLS
            items = list(short.items())
            for idx, (title, value) in enumerate(items):
                row, col = divmod(idx, n)
                title_w = QLabel(f"<span style='color:#6b7078'>{title}</span>")
                title_w.setTextInteractionFlags(Qt.TextSelectableByMouse)
                val_w = QLabel(value)
                val_w.setTextInteractionFlags(Qt.TextSelectableByMouse)
                val_w.setWordWrap(True)
                grid.addWidget(title_w, row * 2, col)
                grid.addWidget(val_w, row * 2 + 1, col)
            # 每列给权重，值列可伸展
            for c in range(n):
                grid.setColumnStretch(c, 1)
            root.addLayout(grid)

        # ---- 长内容：等宽文本框占满剩余空间 ----
        if long:
            # 标题小标签 + 只读文本框
            for title, value in long.items():
                title_lbl = QLabel(f"<b>{title}</b>")
                title_lbl.setStyleSheet("color:#2b3a55; font-size:12px;")
                root.addWidget(title_lbl)
                txt = QPlainTextEdit()
                txt.setPlainText(value)
                txt.setReadOnly(True)
                txt.setLineWrapMode(QPlainTextEdit.WidgetWidth)
                # 等宽字体
                from PySide6.QtGui import QFont

                txt.setFont(QFont("Menlo, Consolas, monospace"))
                root.addWidget(txt, 1)
                # 长内容之间用分隔
                if title != list(long.keys())[-1]:
                    root.addSpacing(2)

        # ---- 底部按钮 ----
        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        btn_close = QPushButton("关闭")
        btn_close.setMinimumWidth(72)
        btn_close.clicked.connect(self.accept)
        btn_row.addWidget(btn_close)
        root.addLayout(btn_row)

        # 自适应尺寸：根据内容多少确定窗口大小
        self._auto_resize(len(short), len(long))

    def _auto_resize(self, n_short: int, n_long: int) -> None:
        """根据字段数量自适应窗口尺寸。"""
        # 短字段：每行3个，约28px/行
        h_short = ((n_short + self._COLS - 1) // self._COLS) * 30
        # 长内容：每个文本框至少 160px
        h_long = n_long * 160
        total_h = 60 + h_short + h_long + 40  # 边距+按钮
        # 宽：长内容宽则大窗，否则紧凑
        has_long = n_long > 0
        w = 620 if not has_long else min(900, 480 + n_long * 140)
        self.resize(w, max(200, min(total_h, 720)))
