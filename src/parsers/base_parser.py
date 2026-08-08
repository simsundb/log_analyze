"""Abstract parser interface and detection helpers."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional

from ..models.log_entry import LogEntry


class BaseParser(ABC):
    """Streaming line parser for one log format.

    A parser is stateful per file: the indexer calls :meth:`reset` before each
    file, then :meth:`parse_line` for every line in order. Multi-line records
    (e.g. Java stack traces) are handled by classifying continuation lines and
    carrying context between calls.

    Subclasses must set :attr:`display_name` and implement
    :meth:`can_parse` / :meth:`parse_line`.
    """

    #: human-readable name shown in the UI dropdown
    display_name: str = "Unknown"

    #: glob patterns used by the file picker, e.g. ("*.log",)
    file_patterns: tuple[str, ...] = ("*",)

    #: dataclass type produced by :meth:`parse_line`
    entry_type: type[LogEntry] = LogEntry

    #: kinds treated as error group leaders (stack continuation lines get
    #: grouped under these). Subclasses may extend, e.g. framework parsers
    #: with structured error kinds.
    error_group_kinds: tuple[str, ...] = ("error",)

    @abstractmethod
    def can_parse(self, sample_line: str) -> bool:
        """Return True if this parser recognises ``sample_line`` (first
        non-empty line of a file). Cheap and heuristic-only.

        May raise for non-text files.
        """

    def reset(self) -> None:
        """Called before each new file. Clear any per-file state."""

    @abstractmethod
    def parse_line(self, line: str, line_no: int) -> Optional[list[LogEntry]]:
        """Parse one raw line (without trailing newline).

        Return a list of entries (block-based parsers emit the buffered error
        block here) or ``None`` to skip the line entirely. ``line_no`` is
        1-based and monotonic.
        """

    def flush(self) -> list[LogEntry]:
        """Emit any entries still buffered at end of file/chunk.

        Called once after the last :meth:`parse_line`. Default returns ``[]``;
        block-based parsers override it to release their open error block.
        """
