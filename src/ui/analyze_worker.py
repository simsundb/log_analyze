"""Background worker that runs the SQLite indexer off the UI thread.

Emits progress/file-finished signals; supports cancellation between files.
"""
from __future__ import annotations

from PySide6.QtCore import QThread, Signal

from ..parsers.base_parser import BaseParser
from ..storage.indexer import Indexer


class AnalyzeWorker(QThread):
    #: (done_files, total_files, filename)
    file_done = Signal(int, int, str)
    #: (entries, errors, skipped) after all files complete
    finished_ok = Signal(int, int, int)
    #: error message
    failed = Signal(str)

    def __init__(
        self,
        db_path: str,
        parser_cls: type,
        file_paths: list[str],
        max_workers: int = 0,
        parent=None,
    ):
        super().__init__(parent)
        self._indexer = Indexer(db_path, parser_cls)
        self._file_paths = file_paths
        self._max_workers = max_workers

    def cancel(self) -> None:
        self._indexer.cancel()

    def run(self) -> None:
        try:
            result = self._indexer.run(
                self._file_paths,
                progress=lambda i, n, p: self.file_done.emit(i, n, p),
                max_workers=self._max_workers,
            )
            if self._indexer._cancel:
                return
            self.finished_ok.emit(result.entries, result.errors, result.skipped)
        except Exception as exc:  # pragma: no cover - defensive
            self.failed.emit(str(exc))
