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
import tempfile
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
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
    def __init__(self, db_path: str, parser_cls: type):
        """``parser_cls`` is the parser *class*; each worker thread instantiates
        its own copy (parsers are stateful and not thread-safe)."""
        self.db_path = db_path
        self.parser_cls = parser_cls
        self._cancel = False
        self._last_error: str | None = None
        self._extend_table = getattr(parser_cls, "extend_table", "")
        self._extend_cols = list(getattr(parser_cls, "extend_columns", ()))

    def cancel(self) -> None:
        self._cancel = True

    # ------------------------------------------------------------------

    def run(
        self,
        file_paths: list[str],
        progress: Optional[Callable[[int, int], None]] = None,
        max_workers: int = 0,
    ) -> IndexResult:
        """Index all files, parsing in parallel.

        Each file is parsed by its own worker thread into a private temporary
        DB, then all temp DBs are merged into :attr:`db_path`. This keeps
        SQLite writes conflict-free while parallelising the CPU-heavy parse.

        ``max_workers`` defaults to min(4, cpu_count). Set to 1 to disable
        parallelism (useful for small files where thread overhead dominates).
        """
        self._cancel = False
        os.makedirs(os.path.dirname(self.db_path) or ".", exist_ok=True)

        n = len(file_paths)
        if max_workers <= 0:
            import multiprocessing

            max_workers = max(1, min(4, multiprocessing.cpu_count()))
        max_workers = min(max_workers, n) if n else 1

        # temp per-file dbs
        tmp_dbs: list[str] = []
        for i in range(n):
            fd, tmp = tempfile.mkstemp(suffix=".db", prefix="logtmp_")
            os.close(fd)
            tmp_dbs.append(tmp)

        result = IndexResult()
        done = 0

        try:
            # ProcessPool gives real parallelism for the GIL-bound parsing
            # (each worker process has its own GIL and parser instance).
            # Threads don't speed up pure-Python regex parsing.
            pool_cls = ThreadPoolExecutor if max_workers == 1 else ProcessPoolExecutor
            with pool_cls(max_workers=max_workers) as pool:
                futs = {
                    pool.submit(
                        _parse_file_task,
                        self.parser_cls,
                        self._extend_table,
                        self._extend_cols,
                        file_paths[i],
                        tmp_dbs[i],
                    ): i
                    for i in range(n)
                }
                for fut in futs:
                    i = futs[fut]
                    path = file_paths[i]
                    if progress:
                        done += 1
                        progress(done, n, path)
                    try:
                        ins, err, skp = fut.result()
                    except Exception as exc:
                        ins, err, skp = 0, 0, 0
                        self._last_error = f"{path}: {exc}"
                    result.files.append(path)
                    result.entries += ins
                    result.errors += err
                    result.skipped += skp
                    if self._cancel:
                        pool.shutdown(wait=False, cancel_futures=True)
                        break

            # merge temp dbs into the main db
            if not self._cancel:
                self._merge(tmp_dbs)
        finally:
            for tmp in tmp_dbs:
                for suf in ("", "-wal", "-shm"):
                    p = tmp + suf
                    if os.path.exists(p):
                        try:
                            os.remove(p)
                        except OSError:
                            pass
        return result

    # ------------------------------------------------------------------

    def _merge(self, tmp_dbs: list[str]) -> None:
        """Create the main DB and merge each temp DB's tables into it.

        Entries keep their original ``file_id`` (sequential per temp db in
        file order), so per-file scoping works after the merge.
        """
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=OFF")
            conn.execute("PRAGMA cache_size=-65536")
            conn.executescript(_SCHEMA)
            self._ensure_extend_table(conn)
            for tmp in tmp_dbs:
                if not os.path.exists(tmp) or os.path.getsize(tmp) == 0:
                    continue
                try:
                    conn.execute("ATTACH DATABASE ? AS src", (tmp,))
                    # assign a fresh global file_id for this temp db
                    src_file = conn.execute(
                        "SELECT id, path, size, parser_name FROM src.files "
                        "ORDER BY id LIMIT 1"
                    ).fetchone()
                    if src_file is None:
                        continue
                    _old_id, path, size, parser_name = src_file
                    cur = conn.execute(
                        "INSERT INTO files (path, size, parser_name) VALUES (?,?,?)",
                        (path, size, parser_name),
                    )
                    new_file_id = cur.lastrowid
                    # 先插入 entries（error_id 暂留空），随后回填——
                    # 各临时库的 error_id 是局部 id，直接拷入会导致跨文件串扰。
                    conn.execute(
                        "INSERT INTO entries "
                        "(file_id, line_no, ts, ts_epoch, level, thread, "
                        "logger, kind, message, raw, error_id) "
                        "SELECT ?, line_no, ts, ts_epoch, level, thread, "
                        "logger, kind, message, raw, NULL FROM src.entries "
                        "WHERE file_id = ?",
                        (new_file_id, _old_id),
                    )
                    # 回填 error_id：对每条 src 记录，若其 error_id 指向某
                    # 错误头行（src 局部 id），则把主库同 file_id + 同 line_no
                    # 的新行的 error_id 指向该错误头行在主库的新 id。
                    conn.execute(
                        "UPDATE entries SET error_id = ("
                        "  SELECT ml.id FROM src.entries s "
                        "  JOIN src.entries s_leader ON s_leader.id = s.error_id "
                        "  JOIN entries ml ON ml.file_id = ? "
                        "    AND ml.line_no = s_leader.line_no "
                        "  WHERE s.file_id = ? AND s.line_no = entries.line_no "
                        ") WHERE file_id = ? AND error_id IS NULL AND EXISTS ("
                        "  SELECT 1 FROM src.entries s "
                        "  WHERE s.file_id = ? AND s.line_no = entries.line_no "
                        "    AND s.error_id IS NOT NULL"
                        ")",
                        (new_file_id, _old_id, new_file_id, _old_id),
                    )
                    if self._extend_table:
                        # map src entry ids to new main-db entry ids via the
                        # unique (file_id, line_no) key
                        cols = ", ".join(c for c, _ in self._extend_cols)
                        conn.execute(
                            f"INSERT INTO {self._extend_table} "
                            f"(entry_id, {cols}) "
                            f"SELECT e.id, d.{cols} "
                            f"FROM src.{self._extend_table} d "
                            f"JOIN src.entries se ON se.id = d.entry_id "
                            f"JOIN entries e ON e.file_id = ? "
                            f"AND e.line_no = se.line_no "
                            f"WHERE se.file_id = ?",
                            (new_file_id, _old_id),
                        )
                    conn.commit()
                finally:
                    conn.execute("DETACH DATABASE src")
                conn.commit()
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


def _parse_file_task(
    parser_cls: type,
    extend_table: str,
    extend_cols: list,
    path: str,
    tmp_db: str,
) -> tuple[int, int, int]:
    """Module-level task for ProcessPoolExecutor (must be picklable).

    Parses one file into a private temp DB, returning (entries, errors,
    skipped). Each process gets its own parser instance and GIL.
    """
    worker = _FileWorker(parser_cls, extend_table, extend_cols)
    return worker.parse_to_db(path, tmp_db)


class _FileWorker:
    """Parses a single file into its own temp DB (called from a pool thread).

    Each worker owns its SQLite connection and parser instance, so parsing
    and writing for different files run in parallel with no lock contention.
    The main DB is assembled afterwards by :meth:`Indexer._merge`.
    """

    def __init__(self, parser_cls: type, extend_table: str, extend_cols: list):
        self._parser = parser_cls()
        self._parser_name = getattr(parser_cls, "display_name", "")
        self._error_group_kinds = getattr(parser_cls, "error_group_kinds", ("error",))
        self._extend_table = extend_table
        self._extend_cols = extend_cols

    def parse_to_db(self, path: str, db_path: str) -> tuple[int, int, int]:
        conn = sqlite3.connect(db_path)
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=OFF")
            self._schema(conn)
            self._ensure_extend_table(conn)
            return self._index_one(conn, path)
        finally:
            conn.close()

    def _schema(self, conn: sqlite3.Connection) -> None:
        conn.executescript(_SCHEMA)

    def _ensure_extend_table(self, conn: sqlite3.Connection) -> None:
        if not self._extend_table or not self._extend_cols:
            return
        cols = ", ".join(f"{name} {typ}" for name, typ in self._extend_cols)
        conn.execute(
            f"CREATE TABLE IF NOT EXISTS {self._extend_table} "
            f"(entry_id INTEGER PRIMARY KEY REFERENCES entries(id), {cols})"
        )

    def _index_one(self, conn: sqlite3.Connection, path: str) -> tuple[int, int, int]:
        self._parser.reset()
        cur = conn.cursor()
        file_id = self._file_id(cur, path)

        inserted = 0
        errors = 0
        skipped = 0
        current_error_id: Optional[int] = None
        current_error_ts: Optional[tuple[Optional[str], Optional[int]]] = None
        line_no = 0
        batch = 0

        with open(path, encoding="utf-8", errors="replace") as fh:
            for raw_line in fh:
                line_no += 1
                line = raw_line.rstrip("\n").rstrip("\r")
                entry = self._parser.parse_line(line, line_no)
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
                if entry.kind in self._error_group_kinds:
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
        # 只有 stack_line（异常堆栈续行）才归属当前错误组；
        # 普通行（param_warn / remote_call / plain 等）的 error_id 应为 NULL，
        # 否则会污染错误分组查询。
        group_id = current_error_id if kind == "stack_line" else None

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

    def _file_id(self, cur: sqlite3.Cursor, path: str) -> int:
        cur.execute("SELECT id FROM files WHERE path=?", (path,))
        row = cur.fetchone()
        if row:
            return row[0]
        size = os.path.getsize(path)
        cur.execute(
            "INSERT INTO files (path, size, parser_name) VALUES (?, ?, ?)",
            (path, size, self._parser_name),
        )
        return cur.lastrowid
