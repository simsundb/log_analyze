"""Left sidebar: log-type selector, file list, dimension selection, analyze button."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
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
    #: emitted when the currently focused file changes (empty = none)
    file_selection_changed = Signal(int)  # file_id or -1 for none
    #: emitted when the checked analysis dimensions change
    dimensions_changed = Signal()
    #: export the currently focused file's report
    export_current_requested = Signal()
    #: export all files' reports (two-level zip)
    export_all_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(300)
        self._files: list[str] = []
        #: path -> file_id (filled after indexing)
        self._path_to_id: dict[str, int] = {}
        #: display name -> (key, enabled) for dimension checkboxes
        self._dims: list[tuple[str, str, bool]] = []

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(10)

        # --- log type ---
        lay.addWidget(_title("日志类型"))
        self._type_combo = QComboBox()
        self._type_combo.setMinimumHeight(32)
        self._type_combo.currentIndexChanged.connect(self._on_type_changed)
        lay.addWidget(self._type_combo)

        # --- file list (single select) ---
        lay.addWidget(_title("日志文件（可多选，点击某文件查看其独立报告）"))
        self._file_list = QListWidget()
        self._file_list.setSelectionMode(QListWidget.ExtendedSelection)
        self._file_list.setAlternatingRowColors(True)
        self._file_list.itemSelectionChanged.connect(self._on_selection_changed)
        self._file_list.currentItemChanged.connect(self._on_current_item_changed)
        lay.addWidget(self._file_list, 1)

        # --- add / clear ---
        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        self._add_btn = QPushButton("添加文件")
        self._add_btn.setMinimumHeight(32)
        self._select_all_btn = QPushButton("全选")
        self._select_all_btn.setMinimumHeight(32)
        self._clear_btn = QPushButton("清空")
        self._clear_btn.setMinimumHeight(32)
        self._add_btn.clicked.connect(self._pick_files)
        self._select_all_btn.clicked.connect(self._select_all_files)
        self._clear_btn.clicked.connect(self.clear_files)
        btn_row.addWidget(self._add_btn)
        btn_row.addWidget(self._select_all_btn)
        btn_row.addWidget(self._clear_btn)
        lay.addLayout(btn_row)

        # --- analysis dimensions ---
        lay.addWidget(_title("分析维度（可多选）"))
        self._dim_layout = QVBoxLayout()
        self._dim_layout.setSpacing(4)
        self._dim_checks: dict[str, QCheckBox] = {}
        lay.addLayout(self._dim_layout)

        # --- analyze ---
        self._analyze_btn = QPushButton("开始分析")
        self._analyze_btn.setObjectName("primary")
        self._analyze_btn.setMinimumHeight(36)
        self._analyze_btn.setEnabled(False)
        self._analyze_btn.clicked.connect(self.analyze_requested.emit)
        lay.addWidget(self._analyze_btn)

        # --- export ---
        self._export_current_btn = QPushButton("导出当前文件报告")
        self._export_current_btn.setMinimumHeight(32)
        self._export_current_btn.setEnabled(False)
        self._export_current_btn.clicked.connect(self.export_current_requested.emit)
        lay.addWidget(self._export_current_btn)

        self._export_all_btn = QPushButton("导出所有文件报告")
        self._export_all_btn.setMinimumHeight(32)
        self._export_all_btn.setEnabled(False)
        self._export_all_btn.clicked.connect(self.export_all_requested.emit)
        lay.addWidget(self._export_all_btn)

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

    # -- dimensions -------------------------------------------------------

    def set_dimensions(self, dims: list[tuple[str, str, bool]]) -> None:
        """dims: list of (key, label, default_checked)."""
        self._dims = list(dims)
        # clear old checks
        while self._dim_layout.count():
            item = self._dim_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        self._dim_checks.clear()
        for key, label, checked in self._dims:
            cb = QCheckBox(label)
            cb.setChecked(checked)
            cb.setMinimumHeight(26)
            cb.toggled.connect(lambda _=False: self.dimensions_changed.emit())
            self._dim_checks[key] = cb
            self._dim_layout.addWidget(cb)

    def enabled_dimensions(self) -> list[str]:
        """Return keys of all checked dimensions (all = empty list)."""
        return [k for k, cb in self._dim_checks.items() if cb.isChecked()]

    # -- files --------------------------------------------------------------

    def selected_files(self) -> list[str]:
        """Files selected for analysis (or all loaded if none selected)."""
        sel = self._file_list.selectedItems()
        if sel:
            return [s.data(Qt.UserRole) for s in sel]
        return list(self._files)

    def current_file_id(self) -> int:
        """file_id of the currently focused file, -1 if none."""
        item = self._file_list.currentItem()
        if item is None:
            return -1
        path = item.data(Qt.UserRole)
        return self._path_to_id.get(path, -1)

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
            size_txt = self._size_text(p)
            item = QListWidgetItem(f"{os.path.basename(p)}  [{size_txt}]")
            item.setData(Qt.UserRole, p)
            item.setToolTip(p)
            self._file_list.addItem(item)
        self._analyze_btn.setEnabled(bool(self._files))
        # auto-select first file for instant single-file report
        if self._file_list.count() == len(self._files) and len(self._files) == 1:
            self._file_list.setCurrentRow(0)

    @staticmethod
    def _size_text(path: str) -> str:
        """返回文件大小的可读文本（KB / MB）。"""
        try:
            size = os.path.getsize(path)
            if size >= 1024 * 1024:
                return f"{size / 1024 / 1024:.1f}MB"
            if size >= 1024:
                return f"{size / 1024:.0f}KB"
            return f"{size}B"
        except OSError:
            return "?"

    def _select_all_files(self) -> None:
        """全选左侧列表所有文件（用于并行分析全部文件）。"""
        if self._file_list.count() == 0:
            return
        # 先聚焦第一个文件（不改变选择），再全选
        if self._file_list.currentRow() < 0:
            self._file_list.setCurrentRow(0)
        self._file_list.selectAll()
        self._emit_selection()

    def set_file_ids(self, id_map: dict[str, int]) -> None:
        self._path_to_id = id_map
        # auto-focus the first file if nothing focused yet, so a per-file
        # report shows immediately
        if self._file_list.currentRow() < 0 and self._file_list.count() > 0:
            self._file_list.setCurrentRow(0)
        else:
            self._emit_selection()

    def update_file_stats(self, stats: dict[str, int]) -> None:
        """分析完成后更新文件列表项，追加记录数。stats: path -> entries"""
        for i in range(self._file_list.count()):
            item = self._file_list.item(i)
            path = item.data(Qt.UserRole)
            size_txt = self._size_text(path)
            entries = stats.get(path)
            if entries is not None:
                item.setText(f"{os.path.basename(path)}  [{size_txt} · {entries:,}条]")
            else:
                item.setText(f"{os.path.basename(path)}  [{size_txt}]")

    def clear_files(self) -> None:
        self._files.clear()
        self._file_list.clear()
        self._path_to_id.clear()
        self._analyze_btn.setEnabled(False)
        self._emit_selection()

    def _on_selection_changed(self) -> None:
        # selection changed but focus item unchanged -> still refresh report
        self._emit_selection()

    def _on_current_item_changed(self, _cur, _prev) -> None:
        self._emit_selection()

    def _emit_selection(self) -> None:
        self.file_selection_changed.emit(self.current_file_id())


def _title(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setStyleSheet("font-weight:600; color:#444;")
    return lbl
