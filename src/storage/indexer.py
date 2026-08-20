"""SQLite-backed streaming indexer.

The indexer walks files line by line through a :class:`BaseParser`, stores a
generic row in the ``entries`` table plus (optionally) a per-format row in an
extension table, and commits in batches so memory stays bounded even for
multi-GB logs.

Design notes:
  * Reading is streaming (``for line in fh``) — memory never grows with file
    size; only the SQLite writes are batched.
  * Files larger than :data:`_CHUNK_MIN_SIZE` are split into line-aligned byte
    ranges and parsed in parallel by one process per chunk, so a single huge
    log uses all cores instead of one.
  * Indexes are built **after** the bulk copy (temp DBs keep tables only), so
    every insert doesn't pay incremental index maintenance.
  * ``ts_epoch`` stores integer milliseconds since epoch for fast range scans.
  * Stack-trace continuation lines are grouped under the ERROR headline via
    ``error_id`` so error analysis can pull whole stacks with one query.
"""
from __future__ import annotations

import json
import math
import os
import sqlite3
import tempfile
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable, Optional

from ..models.framework_block import FrameworkErrorBlock
from ..models.log_entry import LogEntry
from ..parsers.base_parser import BaseParser

_BATCH = 10_000

#: files at/above this size are chunked across worker processes
_CHUNK_MIN_SIZE = 200 * 1024 * 1024  # 200 MB

# Tables only — indexes are deferred until after the bulk copy (see _INDEXES),
# so bulk inserts don't pay per-row index maintenance.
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
"""

# Created once, after the merge copies all rows.
_INDEXES = """
CREATE INDEX IF NOT EXISTS idx_entries_file_line ON entries(file_id, line_no);
CREATE INDEX IF NOT EXISTS idx_entries_ts ON entries(ts_epoch);
CREATE INDEX IF NOT EXISTS idx_entries_level ON entries(level);
CREATE INDEX IF NOT EXISTS idx_entries_kind ON entries(kind);
CREATE INDEX IF NOT EXISTS idx_entries_error ON entries(error_id);
"""

#: 浓缩错误块表(仅 HyFramework block_mode 使用):一块一条记录 + 公司帧逐行拆表。
_BLOCK_SCHEMA = """
CREATE TABLE IF NOT EXISTS framework_error_blocks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_id INTEGER NOT NULL,
    line_no INTEGER NOT NULL,
    ts TEXT,
    ts_epoch INTEGER,
    thread TEXT,
    kind TEXT,
    service TEXT,
    deployment TEXT,
    url_norm TEXT,
    url_raw TEXT,
    error_head TEXT,
    exc_chain TEXT,
    root_cause_raw TEXT,
    root_cause_kind TEXT,
    trigger_sql_norm TEXT,
    trigger_sql_raw TEXT,
    entry_point TEXT,
    db_err_type TEXT,
    db_table TEXT,
    caused_by TEXT,
    frame_count INTEGER,
    top_frame_count INTEGER
);
CREATE TABLE IF NOT EXISTS framework_error_frames (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    block_id INTEGER NOT NULL,
    seq INTEGER NOT NULL,
    cls TEXT,
    method TEXT,
    file TEXT,
    line INTEGER
);
"""

_BLOCK_INDEXES = """
CREATE INDEX IF NOT EXISTS idx_feb_file ON framework_error_blocks(file_id, ts_epoch);
CREATE INDEX IF NOT EXISTS idx_feb_ts ON framework_error_blocks(ts_epoch);
CREATE INDEX IF NOT EXISTS idx_feb_kind ON framework_error_blocks(exc_chain, root_cause_kind);
CREATE INDEX IF NOT EXISTS idx_feb_url ON framework_error_blocks(url_norm);
CREATE INDEX IF NOT EXISTS idx_feb_sql ON framework_error_blocks(trigger_sql_norm);
CREATE INDEX IF NOT EXISTS idx_feb_db ON framework_error_blocks(db_err_type);
CREATE INDEX IF NOT EXISTS idx_fef_block ON framework_error_frames(block_id);
CREATE INDEX IF NOT EXISTS idx_fef_file ON framework_error_frames(file);
"""


@dataclass
class IndexResult:
    files: list[str] = field(default_factory=list)
    entries: int = 0
    errors: int = 0
    skipped: int = 0


def _detect_encoding(path: str) -> str:
    """Guess the file encoding from a few byte samples across the file.

    Chinese Windows server logs are usually GBK. A head-only check is
    unreliable: a GBK log whose opening is ASCII-heavy (timestamps, SQL) can
    pass a UTF-8 probe while Chinese appears later in the file, garbling it.
    So probe the head, middle and tail — if any sample contains invalid UTF-8
    sequences, read the whole file as GBK. ``errors="replace"`` still guards
    stray bytes.
    """
    size = os.path.getsize(path)
    with open(path, "rb") as fh:
        # 文件头：从偏移 0 直接取样（小文件单行也能覆盖）。
        if not _sample_is_utf8(fh.read(64 * 1024)):
            return "gbk"
        # 中部/尾部：seek 后先丢弃半行对齐到行首，避免切断多字节字符。
        for pos in (0.5, 0.9):
            fh.seek(int(size * pos))
            fh.readline()
            if not _sample_is_utf8(fh.read(64 * 1024)):
                return "gbk"
    return "utf-8"


def _sample_is_utf8(data: bytes) -> bool:
    """True if ``data`` strictly decodes as UTF-8 (empty counts as valid)."""
    try:
        data.decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


def _deployment_of(path: str) -> str:
    """部署名 = 日志文件名第一个 ``_`` 之前的部分(用户约定: 部署名_原始日志名)。"""
    base = os.path.basename(path or "")
    head = base.split("_", 1)[0]
    return head or base.rsplit(".", 1)[0]


def _plan_chunks(path: str, max_workers: int) -> list[tuple[str, int, int, int]]:
    """Split a file into line-aligned byte ranges for parallel parsing.

    Returns ``(path, start_byte, end_byte, start_line_no)`` tuples. ``end_byte``
    is exclusive and always sits just after a newline; ``start_byte`` is the
    first byte of the chunk's first full line (0 or the previous ``end_byte``),
    so a worker can ``seek(start)`` and read aligned lines directly.
    ``start_line_no`` is the absolute 1-based line number of that first line.

    This scans the file once in binary mode counting lines — a cheap pass
    (~1 s per GB) relative to the regex parse that follows.
    """
    size = os.path.getsize(path)
    if size < _CHUNK_MIN_SIZE or max_workers <= 1:
        return [(path, 0, size, 1)]
    num = min(max_workers, max(1, math.ceil(size / _CHUNK_MIN_SIZE)))
    if num <= 1:
        return [(path, 0, size, 1)]
    target = size / num
    chunks: list[tuple[str, int, int, int]] = []
    start = 0
    line_no = 1
    with open(path, "rb") as fh:
        while start < size:
            chunk_start_line = line_no
            consumed = 0
            while consumed < target:
                raw = fh.readline()
                if not raw:
                    break
                consumed += len(raw)
                line_no += 1
            end = start + consumed
            if consumed == 0 or end >= size:
                chunks.append((path, start, size, chunk_start_line))
                break
            chunks.append((path, start, end, chunk_start_line))
            start = end
    return chunks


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
        #: 浓缩错误块模式(仅 HyFramework):错误块写入 framework_error_* 表
        self._block_mode = bool(getattr(parser_cls, "block_mode", False))

    def cancel(self) -> None:
        self._cancel = True

    # ------------------------------------------------------------------

    def run(
        self,
        file_paths: list[str],
        progress: Optional[Callable[[int, int, str], None]] = None,
        max_workers: int = 0,
        max_tasks_per_batch: int = 0,
    ) -> IndexResult:
        """Index all files, parsing in parallel, in bounded batches.

        Large files are split into line-aligned chunks so a single multi-GB log
        uses every core. Each chunk is parsed by its own worker into a private
        temporary DB, then the chunk DBs are merged into :attr:`db_path`.
        A single small file is written straight to the main DB (no merge).

        Selecting *many* files at once is handled by batching: the parse plan is
        cut into batches of at most ``max_tasks_per_batch`` chunk tasks
        (default ``max_workers * 4``). Only the current batch's temp DBs exist
        on disk at a time, and each batch is merged (plus a WAL checkpoint)
        before the next starts — so disk usage, temp-DB count and the merge WAL
        stay bounded no matter how many files are selected. Indexes are built
        once, after the final batch.

        ``max_workers`` defaults to min(8, cpu_count). Set to 1 to disable
        parallelism (useful for tiny files where process overhead dominates).
        ``progress(done_files, total_files, name)`` fires once per *file*.
        """
        self._cancel = False
        os.makedirs(os.path.dirname(self.db_path) or ".", exist_ok=True)

        if max_workers <= 0:
            import multiprocessing

            max_workers = max(1, min(8, multiprocessing.cpu_count()))
        if max_tasks_per_batch <= 0:
            max_tasks_per_batch = max_workers * 4

        # Direct fast path: a single small file → parse straight into the main
        # DB, skipping the temp-DB + merge double write.
        if len(file_paths) == 1 and os.path.getsize(file_paths[0]) < _CHUNK_MIN_SIZE:
            encoding = _detect_encoding(file_paths[0])
            worker = _FileWorker(
                self.parser_cls, self._extend_table, self._extend_cols
            )
            ins, err, skp = worker.parse_to_db(
                file_paths[0], self.db_path, encoding=encoding, temp_db=False
            )
            return IndexResult(
                files=[file_paths[0]], entries=ins, errors=err, skipped=skp
            )

        # 轻量切块计划（小文件不读内容直接单块，仅大文件扫描一次数行），
        # 再按 chunk 任务数切成多个小批次，一批解析完就合并入库、清理临时库，
        # 再做下一批——文件再多也不会一次性撑满磁盘/内存。
        # 浓缩块模式(block_mode)整文件解析,不切块——错误块跨越 chunk 边界
        # 会断帧,而实际日志(≤几百 MB)整文件解析并行度已足够。
        encodings = {p: _detect_encoding(p) for p in file_paths}
        plan: list[tuple[str, int, int, int]] = []
        if self._block_mode:
            plan = [(p, 0, os.path.getsize(p), 1) for p in file_paths]
        else:
            for p in file_paths:
                plan.extend(_plan_chunks(p, max_workers))
        if not plan:
            return IndexResult()
        batches = [
            plan[i : i + max_tasks_per_batch]
            for i in range(0, len(plan), max_tasks_per_batch)
        ]

        file_order = list(dict.fromkeys(p for p, _, _, _ in plan))
        remaining: dict[str, int] = {
            p: sum(1 for pp, _, _, _ in plan if pp == p) for p in file_order
        }
        done_files = 0
        result = IndexResult()

        # 主库 schema 只建一次；各批只合并数据，索引在全部批次结束后统一建。
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=OFF")
            conn.execute("PRAGMA cache_size=-65536")
            conn.executescript(_SCHEMA)
            self._ensure_extend_table(conn)
            if self._block_mode:
                conn.executescript(_BLOCK_SCHEMA)
            conn.commit()

            # ProcessPool gives real parallelism for the GIL-bound parsing
            # (each worker process has its own GIL and parser instance).
            pool_cls = ThreadPoolExecutor if max_workers == 1 else ProcessPoolExecutor
            with pool_cls(max_workers=max_workers) as pool:
                for batch in batches:
                    if self._cancel:
                        break
                    tmp_dbs: list[str] = []
                    for _ in range(len(batch)):
                        fd, tmp = tempfile.mkstemp(suffix=".db", prefix="logtmp_")
                        os.close(fd)
                        tmp_dbs.append(tmp)
                    try:
                        futs = {}
                        for k, (path, start, end, sln) in enumerate(batch):
                            if start == 0 and end >= os.path.getsize(path):
                                fn, args = _parse_file_task, (
                                    self.parser_cls,
                                    self._extend_table,
                                    self._extend_cols,
                                    path,
                                    encodings[path],
                                    tmp_dbs[k],
                                )
                            else:
                                fn, args = _parse_chunk_task, (
                                    self.parser_cls,
                                    self._extend_table,
                                    self._extend_cols,
                                    path,
                                    start,
                                    end,
                                    sln,
                                    encodings[path],
                                    tmp_dbs[k],
                                )
                            futs[pool.submit(fn, *args)] = k

                        # progress fires once per *file* (all its chunks done,
                        # possibly across batches for a very large file).
                        for fut in futs:
                            k = futs[fut]
                            path = batch[k][0]
                            try:
                                ins, err, skp = fut.result()
                            except Exception as exc:
                                ins, err, skp = 0, 0, 0
                                self._last_error = f"{path}: {exc}"
                            result.entries += ins
                            result.errors += err
                            result.skipped += skp
                            remaining[path] -= 1
                            if remaining[path] == 0:
                                done_files += 1
                                if progress:
                                    progress(done_files, len(file_order), path)
                            if self._cancel:
                                pool.shutdown(wait=False, cancel_futures=True)
                                break

                        if not self._cancel:
                            self._merge(conn, tmp_dbs)
                            # 每批合并后强制 checkpoint，限制 WAL 峰值大小
                            try:
                                conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                            except sqlite3.OperationalError:
                                pass
                    finally:
                        for tmp in tmp_dbs:
                            for suf in ("", "-wal", "-shm"):
                                p = tmp + suf
                                if os.path.exists(p):
                                    try:
                                        os.remove(p)
                                    except OSError:
                                        pass
                    if self._cancel:
                        break

            # 全部批次完成：最后统一建索引 + 跨块错误回填
            if not self._cancel:
                conn.executescript(_INDEXES)
                if self._block_mode:
                    conn.executescript(_BLOCK_INDEXES)
                self._fixup_cross_chunk_errors(conn)
                conn.commit()
        finally:
            conn.close()

        result.files = file_order
        return result

    # ------------------------------------------------------------------

    def _merge(self, conn: sqlite3.Connection, tmp_dbs: list[str]) -> None:
        """Merge each temp DB's tables into the open main connection.

        Schema and indexes are managed by :meth:`run` (schema once up front,
        indexes after the final batch), so this only copies rows. Chunks of the
        same physical file share one ``files`` row (path lookup instead of one
        row per temp DB). Entries keep their absolute ``line_no``, so per-file
        scoping works after the merge. Stack lines that straddled a chunk
        boundary get their ``error_id`` backfilled by the later
        ``_fixup_cross_chunk_errors`` pass.
        """
        for tmp in tmp_dbs:
            if not os.path.exists(tmp) or os.path.getsize(tmp) == 0:
                continue
            try:
                conn.execute("ATTACH DATABASE ? AS src", (tmp,))
                src_file = conn.execute(
                    "SELECT id, path, size, parser_name FROM src.files "
                    "ORDER BY id LIMIT 1"
                ).fetchone()
                if src_file is None:
                    continue
                _old_id, path, size, parser_name = src_file
                # Chunk temp DBs of the same file reuse one files row.
                existing = conn.execute(
                    "SELECT id FROM files WHERE path=?", (path,)
                ).fetchone()
                if existing:
                    new_file_id = existing[0]
                else:
                    cur = conn.execute(
                        "INSERT INTO files (path, size, parser_name) "
                        "VALUES (?,?,?)",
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
                if self._block_mode:
                    # 浓缩块: 复制 blocks(换 file_id), 再按 (file_id, line_no)
                    # 主键重映射 block_id 复制 frames。
                    conn.execute(
                        "INSERT INTO framework_error_blocks "
                        "(file_id, line_no, ts, ts_epoch, thread, kind, service, "
                        " deployment, url_norm, url_raw, error_head, exc_chain, "
                        " root_cause_raw, root_cause_kind, trigger_sql_norm, "
                        " trigger_sql_raw, entry_point, db_err_type, db_table, "
                        " caused_by, frame_count, top_frame_count) "
                        "SELECT ?, line_no, ts, ts_epoch, thread, kind, service, "
                        " deployment, url_norm, url_raw, error_head, exc_chain, "
                        " root_cause_raw, root_cause_kind, trigger_sql_norm, "
                        " trigger_sql_raw, entry_point, db_err_type, db_table, "
                        " caused_by, frame_count, top_frame_count "
                        "FROM src.framework_error_blocks WHERE file_id = ?",
                        (new_file_id, _old_id),
                    )
                    conn.execute(
                        "INSERT INTO framework_error_frames "
                        "(block_id, seq, cls, method, file, line) "
                        "SELECT mb.id, f.seq, f.cls, f.method, f.file, f.line "
                        "FROM src.framework_error_frames f "
                        "JOIN src.framework_error_blocks sb "
                        "  ON sb.id = f.block_id AND sb.file_id = ? "
                        "JOIN framework_error_blocks mb "
                        "  ON mb.file_id = ? AND mb.line_no = sb.line_no "
                        "WHERE sb.file_id = ?",
                        (_old_id, new_file_id, _old_id),
                    )
                conn.commit()
            finally:
                conn.execute("DETACH DATABASE src")

    def _fixup_cross_chunk_errors(self, conn: sqlite3.Connection) -> None:
        """Attach stack lines whose error headline landed in another chunk.

        The per-temp-DB backfill only sees leaders inside the same chunk; this
        catches the few lines straddling a chunk boundary. Error leaders are
        rows whose ``error_id`` points at themselves.
        """
        conn.execute(
            "UPDATE entries SET error_id = ("
            "  SELECT leader.id FROM entries leader "
            "  WHERE leader.file_id = entries.file_id "
            "    AND leader.error_id IS NOT NULL AND leader.id <> entries.id "
            "    AND leader.line_no < entries.line_no "
            "  ORDER BY leader.line_no DESC LIMIT 1"
            ") WHERE kind = 'stack_line' AND error_id IS NULL"
        )
        conn.commit()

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
    encoding: str,
    tmp_db: str,
) -> tuple[int, int, int]:
    """Module-level task for ProcessPoolExecutor (must be picklable).

    Parses one whole file into a private temp DB, returning (entries, errors,
    skipped). Each process gets its own parser instance and GIL.
    """
    worker = _FileWorker(parser_cls, extend_table, extend_cols)
    return worker.parse_to_db(path, tmp_db, encoding=encoding, temp_db=True)


def _parse_chunk_task(
    parser_cls: type,
    extend_table: str,
    extend_cols: list,
    path: str,
    start: int,
    end: int,
    start_line_no: int,
    encoding: str,
    tmp_db: str,
) -> tuple[int, int, int]:
    """Parse one line-aligned byte range of a large file into a temp DB."""
    worker = _FileWorker(parser_cls, extend_table, extend_cols)
    return worker.parse_chunk_to_db(
        path, start, end, start_line_no, encoding, tmp_db
    )


class _FileWorker:
    """Parses a file (or one chunk of it) into its own temp DB.

    Each worker owns its SQLite connection and parser instance, so parsing
    and writing for different chunks run in parallel with no lock contention.
    The main DB is assembled afterwards by :meth:`Indexer._merge`.
    """

    def __init__(self, parser_cls: type, extend_table: str, extend_cols: list):
        self._parser = parser_cls()
        self._parser_name = getattr(parser_cls, "display_name", "")
        self._error_group_kinds = getattr(parser_cls, "error_group_kinds", ("error",))
        self._extend_table = extend_table
        self._extend_cols = extend_cols
        self._block_mode = bool(getattr(parser_cls, "block_mode", False))

    def parse_to_db(
        self,
        path: str,
        db_path: str,
        encoding: str = "utf-8",
        temp_db: bool = True,
    ) -> tuple[int, int, int]:
        """Parse a whole file into ``db_path``.

        ``temp_db=True`` (default) writes to a throwaway DB: MEMORY journaling,
        tables only, no indexes — the merge copies the data and builds indexes
        once. ``temp_db=False`` is the direct-to-main path and also builds the
        indexes at the end.
        """
        conn = sqlite3.connect(db_path)
        try:
            conn.execute(
                "PRAGMA journal_mode=" + ("MEMORY" if temp_db else "WAL")
            )
            conn.execute("PRAGMA synchronous=OFF")
            conn.execute("PRAGMA cache_size=-65536")
            self._schema(conn)
            self._ensure_extend_table(conn)
            res = self._index_one(conn, path, encoding)
            if not temp_db:
                conn.executescript(_INDEXES)
                if self._block_mode:
                    conn.executescript(_BLOCK_INDEXES)
            return res
        finally:
            conn.close()

    def parse_chunk_to_db(
        self,
        path: str,
        start: int,
        end: int,
        start_line_no: int,
        encoding: str,
        db_path: str,
    ) -> tuple[int, int, int]:
        """Parse one byte range ``[start, end)`` of ``path`` into ``db_path``."""
        conn = sqlite3.connect(db_path)
        try:
            conn.execute("PRAGMA journal_mode=MEMORY")
            conn.execute("PRAGMA synchronous=OFF")
            conn.execute("PRAGMA cache_size=-65536")
            self._schema(conn)
            self._ensure_extend_table(conn)
            return self._index_chunk(conn, path, start, end, start_line_no, encoding)
        finally:
            conn.close()

    def _schema(self, conn: sqlite3.Connection) -> None:
        conn.executescript(_SCHEMA)
        if self._block_mode:
            conn.executescript(_BLOCK_SCHEMA)

    def _ensure_extend_table(self, conn: sqlite3.Connection) -> None:
        if not self._extend_table or not self._extend_cols:
            return
        cols = ", ".join(f"{name} {typ}" for name, typ in self._extend_cols)
        conn.execute(
            f"CREATE TABLE IF NOT EXISTS {self._extend_table} "
            f"(entry_id INTEGER PRIMARY KEY REFERENCES entries(id), {cols})"
        )

    def _index_one(
        self, conn: sqlite3.Connection, path: str, encoding: str
    ) -> tuple[int, int, int]:
        """Index a whole file (streaming) into an already-open connection."""
        self._parser.reset()
        cur = conn.cursor()
        file_id = self._file_id(cur, path)

        inserted = 0
        errors = 0
        skipped = 0
        state = {"current_error_id": None, "current_error_ts": None}
        line_no = 0
        batch = 0

        with open(path, encoding=encoding, errors="replace") as fh:
            for raw_line in fh:
                line_no += 1
                line = raw_line.rstrip("\n").rstrip("\r")
                entries = self._parser.parse_line(line, line_no)
                if not entries:
                    skipped += 1
                    continue
                i, e, _ = self._insert_entries(cur, file_id, path, entries, state)
                inserted += i
                errors += e
                batch += i
                if batch >= _BATCH:
                    conn.commit()
                    batch = 0
            # 文件末尾：产出尚未关闭的错误块（否则最后一条错误会丢失）
            entries = self._parser.flush()
            if entries:
                i, e, _ = self._insert_entries(cur, file_id, path, entries, state)
                inserted += i
                errors += e

        conn.commit()
        return inserted, errors, skipped

    def _index_chunk(
        self,
        conn: sqlite3.Connection,
        path: str,
        start: int,
        end: int,
        start_line_no: int,
        encoding: str,
    ) -> tuple[int, int, int]:
        """Index one line-aligned byte range ``[start, end)`` of ``path``."""
        self._parser.reset()
        cur = conn.cursor()
        file_id = self._file_id(cur, path)

        inserted = 0
        errors = 0
        skipped = 0
        state = {"current_error_id": None, "current_error_ts": None}
        # 每行处理前先 +1（与 _index_one 一致），故首行须从 start-1 起步
        line_no = start_line_no - 1
        batch = 0

        # Binary mode: ``BufferedReader.tell()`` reports the position after the
        # last consumed line, so ``seek(start)`` + this check lands chunk
        # boundaries exactly on newlines without double-reading a line.
        with open(path, "rb") as fh:
            fh.seek(start)
            while True:
                if end and fh.tell() >= end:
                    break
                raw_line = fh.readline()
                if not raw_line:
                    break
                line_no += 1
                line = (
                    raw_line.rstrip(b"\n")
                    .rstrip(b"\r")
                    .decode(encoding, errors="replace")
                )
                entries = self._parser.parse_line(line, line_no)
                if not entries:
                    skipped += 1
                    continue
                i, e, _ = self._insert_entries(cur, file_id, path, entries, state)
                inserted += i
                errors += e
                batch += i
                if batch >= _BATCH:
                    conn.commit()
                    batch = 0
            # 分块末尾：产出块内尚未关闭的错误块（含本块最后的错误头）
            entries = self._parser.flush()
            if entries:
                i, e, _ = self._insert_entries(cur, file_id, path, entries, state)
                inserted += i
                errors += e

        conn.commit()
        return inserted, errors, skipped

    def _insert_entries(
        self,
        cur: sqlite3.Cursor,
        file_id: int,
        path: str,
        entries,
        state: dict,
    ) -> tuple[int, int, int]:
        """Insert one batch from :meth:`parse_line` and update error state.

        ``state`` holds ``current_error_id`` / ``current_error_ts`` across
        batches. Error group leaders set both so following ``stack_line`` rows
        in the same (buffered) block link to the right head and inherit its
        timestamp.
        """
        inserted = 0
        errors = 0
        for entry in entries:
            # 浓缩错误块: 走 framework_error_* 表, 不再逐行入 entries
            if isinstance(entry, FrameworkErrorBlock):
                entry.file_path = path
                inserted += self._insert_block(cur, file_id, entry)
                errors += 1
                continue
            entry.file_path = path
            if (
                entry.kind == "stack_line"
                and state["current_error_ts"] is not None
            ):
                entry.timestamp_raw, entry.timestamp, entry.ts_epoch = (
                    state["current_error_ts"]
                )
            entry_id = self._insert_entry(
                cur, file_id, entry, state["current_error_id"]
            )
            if entry.kind in self._error_group_kinds:
                cur.execute(
                    "UPDATE entries SET error_id=? WHERE id=?",
                    (entry_id, entry_id),
                )
                state["current_error_id"] = entry_id
                state["current_error_ts"] = (
                    entry.timestamp_raw,
                    entry.timestamp,
                    entry.ts_epoch,
                )
                errors += 1
            inserted += 1
        return inserted, errors, 0

    def _insert_block(self, cur: sqlite3.Cursor, file_id: int, blk: FrameworkErrorBlock) -> int:
        """写入一条浓缩错误块: 错误头进 entries(供原始日志浏览), 块与公司帧
        分别进 framework_error_blocks / framework_error_frames。返回写入行数。"""
        ts_epoch = blk.ts_epoch
        if ts_epoch is None and blk.timestamp is not None:
            ts_epoch = int(blk.timestamp.timestamp() * 1000)

        # 错误头行: 让「原始日志」Tab 仍能看到每条错误的头部
        cur.execute(
            "INSERT INTO entries (file_id, line_no, ts, ts_epoch, level, "
            "thread, logger, kind, message, raw, error_id) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,NULL)",
            (
                file_id,
                blk.line_no,
                blk.timestamp_raw,
                ts_epoch,
                "ERROR",
                blk.thread,
                "hy.framework",
                blk.kind,
                blk.error_head or blk.head_raw,
                blk.head_raw,
            ),
        )

        cur.execute(
            "INSERT INTO framework_error_blocks "
            "(file_id, line_no, ts, ts_epoch, thread, kind, service, "
            " deployment, url_norm, url_raw, error_head, exc_chain, "
            " root_cause_raw, root_cause_kind, trigger_sql_norm, trigger_sql_raw, "
            " entry_point, db_err_type, db_table, caused_by, frame_count, "
            " top_frame_count) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                file_id,
                blk.line_no,
                blk.timestamp_raw,
                ts_epoch,
                blk.thread,
                blk.kind,
                blk.service,
                _deployment_of(getattr(blk, "file_path", "") or ""),
                blk.url_norm,
                blk.url_raw,
                blk.error_head,
                blk.exc_chain,
                blk.root_cause_raw,
                blk.root_cause_kind,
                blk.trigger_sql_norm,
                blk.trigger_sql_raw,
                blk.entry_point,
                blk.db_err_type,
                blk.db_table,
                json.dumps(blk.caused_by, ensure_ascii=False),
                blk.frame_count,
                blk.top_frame_count,
            ),
        )
        block_id = cur.lastrowid

        for i, f in enumerate(blk.frames):
            cur.execute(
                "INSERT INTO framework_error_frames "
                "(block_id, seq, cls, method, file, line) VALUES (?,?,?,?,?,?)",
                (block_id, i, f.cls, f.method, f.file, f.line),
            )
        return 2 + len(blk.frames)  # 头行 + 块行 + 帧行

    def _insert_entry(
        self,
        cur: sqlite3.Cursor,
        file_id: int,
        entry: LogEntry,
        current_error_id: Optional[int],
    ) -> int:
        ts_raw = entry.timestamp_raw or ""
        ts_epoch = entry.ts_epoch
        if ts_epoch is None and entry.timestamp is not None:
            ts_epoch = int(entry.timestamp.timestamp() * 1000)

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
