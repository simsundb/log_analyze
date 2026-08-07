"""Raw log browsing tab: search bar + virtualized table.

This tab is shared by every log type — it needs no format knowledge beyond the
base columns provided by :meth:`QueryEngine.page`.
"""
from __future__ import annotations

from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from ...storage.query_engine import Filters, QueryEngine
from .log_table_view import LogTableModel, LogTableView
from .search_bar import SearchBar

_COLUMNS = [
    ("line_no", "行号"),
    ("ts", "时间"),
    ("level", "级别"),
    ("thread", "线程"),
    ("kind", "类型"),
    ("message", "内容"),
]

_WIDTHS = {"line_no": 70, "ts": 170, "level": 60, "thread": 160, "kind": 90}


class RawLogTab(QWidget):
    """原始日志浏览。

    默认只显示 ERROR 级别；若当前文件没有 ERROR，则回退显示最近 50 条。
    用户可通过搜索栏切换筛选（此时按用户设置显示）。
    """

    #: 无 ERROR 时回退显示的最大条数
    _FALLBACK_LIMIT = 50
    #: 默认 ERROR-only 时也限制最多条数（避免太多看不过来）
    _ERROR_LIMIT = 100

    def __init__(self, engine: QueryEngine, parent=None):
        super().__init__(parent)
        self.engine = engine
        self._file_ids: list[int] | None = None
        self._default_error_only = True
        self.model = LogTableModel(engine, _COLUMNS)
        self.table = LogTableView()
        self.table.setModel(self.model)
        self.table.auto_size_columns(_WIDTHS)

        self.search = SearchBar(levels=["ERROR", "WARN", "INFO", "DEBUG"])
        self.search.filters_changed.connect(self._apply_filters)

        self._count_label = QLabel("")
        self._apply_filters()

        top = QWidget()
        tl = QHBoxLayout(top)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.addWidget(self.search, 1)
        tl.addWidget(self._count_label)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(6)
        lay.addWidget(top)
        lay.addWidget(self.table, 1)

    def set_file_ids(self, file_ids: list[int] | None) -> None:
        self._file_ids = file_ids
        self._apply_filters()

    def _apply_filters(self) -> None:
        f = self.search.filters()
        f.file_ids = self._file_ids
        limit = None
        hint = ""
        # 默认只显示 ERROR；无 ERROR 时回退到 50 条；ERROR 多时也限 100 条
        if self._default_error_only and not self._user_has_override():
            err_count = self.engine.count(Filters(
                levels=["ERROR"], file_ids=self._file_ids,
                time_start_epoch=f.time_start_epoch,
                time_end_epoch=f.time_end_epoch,
            ))
            if err_count > 0:
                f.levels = ["ERROR"]
                limit = self._ERROR_LIMIT
                hint = f"默认仅显示 ERROR（最多 {self._ERROR_LIMIT} 条）"
            else:
                limit = self._FALLBACK_LIMIT
                hint = f"无 ERROR，显示最近 {self._FALLBACK_LIMIT} 条"
        self.model.set_filters(f, limit=limit)
        self._count_label.setText(
            f"共 {self.model.rowCount():,} 条"
            + (f" · {hint}" if hint else "")
        )

    def _user_has_override(self) -> bool:
        """用户是否在搜索栏设置了显式筛选（级别/关键词/时间/类型）。"""
        return bool(
            self.search._level_box.currentData()
            or self.search._kind_box.currentData()
            or self.search._keyword.text().strip()
            or self.search._use_time.isChecked()
        )

    def refresh(self) -> None:
        self._apply_filters()
