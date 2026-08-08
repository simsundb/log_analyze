"""Base log entry model shared by all log types."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class LogEntry:
    """A single parsed log line.

    All log types derive from this. Fields are stored raw (as parsed);
    the SQLite indexer decides how to persist them.
    """

    #: absolute line number in the source file (1-based)
    line_no: int
    #: parsed timestamp, None if the line has no timestamp
    timestamp: Optional[datetime] = None
    #: raw timestamp string as it appeared in the log
    timestamp_raw: str = ""
    #: logging level, upper-cased (INFO / WARN / ERROR / ...)
    level: str = ""
    #: thread name inside [brackets]
    thread: str = ""
    #: raw message body after the "logger -" separator
    message: str = ""
    #: name of the logger (e.g. "hy.common")
    logger: str = ""
    #: source file path (filled by the indexer, not the parser)
    file_path: str = ""
    #: raw full line text (kept for the raw-log viewer / export)
    raw: str = field(default="", repr=False)
    #: integer epoch millis (local-time convention, matches the old
    #: ``strptime`` + ``.timestamp()`` path). Computed by the parser via a
    #: fast fixed-width parse; ``None`` when the line has no timestamp.
    ts_epoch: Optional[int] = None

    def to_dict(self) -> dict:
        return {
            "line_no": self.line_no,
            "timestamp": self.timestamp,
            "timestamp_raw": self.timestamp_raw,
            "level": self.level,
            "thread": self.thread,
            "logger": self.logger,
            "message": self.message,
            "file_path": self.file_path,
            "raw": self.raw,
        }
