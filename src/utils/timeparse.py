"""Fast parsing of the fixed-width log timestamp.

Format (guaranteed by the parser prefix regex): ``YYYY-MM-DD HH:MM:SS.mmm``.
Slicing fixed positions + ``time.mktime`` is several times faster than
``datetime.strptime`` + ``.timestamp()`` and matters at millions of lines.
"""
from __future__ import annotations

import time
from datetime import datetime
from typing import Optional


def parse_ts(ts_raw: str) -> tuple[Optional[datetime], Optional[int]]:
    """Parse ``ts_raw`` into ``(datetime, epoch_millis)``.

    ``epoch_millis`` uses local-time semantics (``time.mktime``), identical to
    the previous ``strptime`` -> naive ``datetime.timestamp()`` path. Returns
    ``(None, None)`` when the fields don't form a valid date, mirroring the old
    ``strptime`` ``ValueError`` fallback.
    """
    y = int(ts_raw[0:4])
    mo = int(ts_raw[5:7])
    d = int(ts_raw[8:10])
    h = int(ts_raw[11:13])
    mi = int(ts_raw[14:16])
    s = int(ts_raw[17:19])
    ms = int(ts_raw[20:23])
    try:
        dt = datetime(y, mo, d, h, mi, s, ms * 1000)
    except ValueError:
        return None, None
    epoch = int(time.mktime((y, mo, d, h, mi, s, 0, 0, -1))) * 1000 + ms
    return dt, epoch
