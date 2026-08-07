"""Background worker that runs the SQLite indexer off the UI thread.

Emits progress/file-finished signals; supports cancellation via the indexer's
cancel flag.
"""
from __future__ import annotations

from PySide6.QtCore import QThread, Signal

from ..parsers.base_parser import BaseParser
from ..storage.indexer import Indexer


class AnalyzeWorker(QThread):
    #: (current_file, total_files, filename)
    file_started = Signal(int, int, str)
    #: (entries, errors, skipped) after all files complete
    finished_ok = Signal(int, int, int)
    #: error message
    failed = Signal(str)

    def __init__(self, db_path: str, parser: BaseParser, file_paths: list[str], parent=None):
        super().__init__(parent)
        self._indexer = Indexer(db_path, parser)
        self._file_paths = file_paths

    def cancel(self) -> None:
        self._indexer.cancel()

    def run(self) -> None:
        try:
            result = self._indexer.run(
                self._file_paths,
                progress=lambda i, n: self.file_started.emit(
                    i + 1, n, self._file_paths[i]
                ),
            )
            if self._indexer._cancel:
                return
            self.finished_ok.emit(result.entries, result.errors, result.skipped)
        except Exception as exc:  # pragma: no cover - defensive
            self.failed.emit(str(exc))
