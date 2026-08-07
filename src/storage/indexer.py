"""SQLite-backed streaming indexer.

The indexer walks files line by line through a :class:`BaseParser`, stores a
generic row in the ``entries`` table plus (optionally) a per-format row in an
extension table, and commits in batches so memory stays bounded even for
multi-GB logs.

Design notes:
  * One connection, owned by the thread that calls :meth:`run` (the indexer is
    not thread-safe; the UI must invoke it from a worker QThread).
  * ``ts_epoch`` stores integer milliseconds since epoch for fast range scans.
  * Stack-trace continuation lines are grouped under the ERROR headline via
    ``error_id`` so error analysis can pull whole stacks with one query.
"""
from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass, field
from typing import Callable, Optional

from ..models.log_entry import LogEntry
from ..parsers.base_parser import BaseParser

_BATCH = 10_000

_SCHEMA = """
CREATE TABLE IF NOT EXISTS files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    path TEXT UNIQUE,
    size INTEGER,
    parser_name TEXT
);
CREATE TABLE IF NOT EXISTS entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_id INTEGER NOT NULL,
    line_no INTEGER NOT NULL,
    ts TEXT,
    ts_epoch INTEGER,
    level TEXT,
    thread TEXT,
    logger TEXT,
    kind TEXT,
    message TEXT,
    raw TEXT,
    error_id INTEGER,
    UNIQUE (file_id, line_no)
);
CREATE INDEX IF NOT EXISTS idx_entries_file_line ON entries(file_id, line_no);
CREATE INDEX IF NOT EXISTS idx_entries_ts ON entries(ts_epoch);
CREATE INDEX IF NOT EXISTS idx_entries_level ON entries(level);
CREATE INDEX IF NOT EXISTS idx_entries_kind ON entries(kind);
CREATE INDEX IF NOT EXISTS idx_entries_error ON entries(error_id);
"""


@dataclass
class IndexResult:
    files: list[str] = field(default_factory=list)
    entries: int = 0
    errors: int = 0
    skipped: int = 0


class Indexer:
    def __init__(self, db_path: str, parser: BaseParser):
        self.db_path = db_path
        self.parser = parser
        self._cancel = False
        self._extend_table = getattr(parser, "extend_table", "")
        self._extend_cols = list(getattr(parser, "extend_columns", ()))

    def cancel(self) -> None:
        self._cancel = True

    # ------------------------------------------------------------------

    def run(
        self,
        file_paths: list[str],
        progress: Optional[Callable[[int, int], None]] = None,
    ) -> IndexResult:
        """Index all files. ``progress(current_file_index, total_files)`` is
        invoked before each file is processed. Returns a summary.
        """
        self._cancel = False
        os.makedirs(os.path.dirname(self.db_path) or ".", exist_ok=True)
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=OFF")
            conn.execute("PRAGMA cache_size=-65536")  # 64MB page cache
            conn.executescript(_SCHEMA)
            self._ensure_extend_table(conn)

            result = IndexResult()
            for i, path in enumerate(file_paths):
                if self._cancel:
                    break
                if progress:
                    progress(i, len(file_paths))
                result.files.append(path)
                r = self._index_one(conn, path)
                result.entries += r[0]
                result.errors += r[1]
                result.skipped += r[2]
            return result
        finally:
            conn.close()

    # ------------------------------------------------------------------

    def _ensure_extend_table(self, conn: sqlite3.Connection) -> None:
        if not self._extend_table or not self._extend_cols:
            return
        cols = ", ".join(
            f"{name} {typ}" for name, typ in self._extend_cols
        )
        conn.execute(
            f"CREATE TABLE IF NOT EXISTS {self._extend_table} "
            f"(entry_id INTEGER PRIMARY KEY REFERENCES entries(id), {cols})"
        )

    def _index_one(
        self, conn: sqlite3.Connection, path: str
    ) -> tuple[int, int, int]:
        self.parser.reset()
        cur = conn.cursor()
        file_id = self._file_id(cur, path)

        inserted = 0
        errors = 0
        skipped = 0
        current_error_id: Optional[int] = None
        #: (ts_raw, ts_epoch) of the current error headline, inherited by its
        #: stack lines so they sort chronologically adjacent to the error.
        current_error_ts: Optional[tuple[Optional[str], Optional[int]]] = None
        line_no = 0
        batch = 0

        with open(path, encoding="utf-8", errors="replace") as fh:
            for raw_line in fh:
                if self._cancel:
                    break
                line_no += 1
                line = raw_line.rstrip("\n").rstrip("\r")
                entry = self.parser.parse_line(line, line_no)
                if entry is None:
                    skipped += 1
                    continue
                entry.file_path = path
                if entry.kind == "stack_line" and current_error_ts is not None:
                    entry.timestamp_raw = current_error_ts[0]
                    entry.timestamp = current_error_ts[1]
                entry_id = self._insert_entry(
                    cur, file_id, entry, current_error_id
                )
                if entry.kind == "error":
                    # group leader: point its own row at itself so
                    # ``WHERE error_id = X`` returns headline + stack
                    cur.execute(
                        "UPDATE entries SET error_id=? WHERE id=?",
                        (entry_id, entry_id),
                    )
                    current_error_id = entry_id
                    current_error_ts = (
                        entry.timestamp_raw,
                        entry.timestamp,
                    )
                    errors += 1
                inserted += 1
                batch += 1
                if batch >= _BATCH:
                    conn.commit()
                    batch = 0

        conn.commit()
        return inserted, errors, skipped

    def _insert_entry(
        self,
        cur: sqlite3.Cursor,
        file_id: int,
        entry: LogEntry,
        current_error_id: Optional[int],
    ) -> int:
        ts = entry.timestamp
        ts_epoch = None
        ts_raw = ""
        if ts is not None:
            ts_epoch = int(ts.timestamp() * 1000)
            ts_raw = ts.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        elif entry.timestamp_raw:
            ts_raw = entry.timestamp_raw

        kind = getattr(entry, "kind", "") or "plain"
        # For stack-line continuations the current ERROR headline's id is
        # written immediately; the caller re-points it after insert so the
        # group always lands on the headline's own row id.
        group_id = current_error_id

        cur.execute(
            "INSERT INTO entries (file_id, line_no, ts, ts_epoch, level, "
            "thread, logger, kind, message, raw, error_id) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                file_id,
                entry.line_no,
                ts_raw,
                ts_epoch,
                entry.level,
                entry.thread,
                entry.logger,
                kind,
                entry.message,
                entry.raw,
                group_id,
            ),
        )
        entry_id = cur.lastrowid
        self._insert_extend(cur, entry_id, entry)
        return entry_id

    def _insert_extend(
        self, cur: sqlite3.Cursor, entry_id: int, entry: LogEntry
    ) -> None:
        if not self._extend_table or not self._extend_cols:
            return
        row = entry.extend_row() if hasattr(entry, "extend_row") else {}
        if not row:
            return
        names = list(self._extend_cols)
        col_sql = ", ".join(n for n, _ in names)
        ph = ", ".join("?" for _ in names)
        vals = [row.get(n, None) for n, _ in names]
        cur.execute(
            f"INSERT INTO {self._extend_table} (entry_id, {col_sql}) "
            f"VALUES (?, {ph})",
            [entry_id] + vals,
        )

    @staticmethod
    def _file_id(cur: sqlite3.Cursor, path: str) -> int:
        cur.execute("SELECT id FROM files WHERE path=?", (path,))
        row = cur.fetchone()
        if row:
            return row[0]
        size = os.path.getsize(path)
        cur.execute(
            "INSERT INTO files (path, size) VALUES (?, ?)", (path, size)
        )
        return cur.lastrowid
