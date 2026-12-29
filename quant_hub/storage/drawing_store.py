"""Your lines on the Chart page (D205).

``drawings`` holds a row per line (``data/drawings.py``): its ticker and
kind, each end's day, price and that day's close when you drew it, whether
the axis was a log one, and when it was made and deleted. A level's second
end is empty.

- **Moving a line rewrites its row:** where it was isn't kept.
- **A deleted line keeps its row,** with the time, and is no longer read. So
  undoing a delete writes it back as it was.

``key`` is a random name given when the line is drawn, before it's stored.
``save`` writes the whole row under it, so saving twice is the same as once.

Schema v31 (``storage/schema.py``) adds the table to older files, after the
backup. Every public method holds the connection lock, as the other stores do.
"""

from __future__ import annotations

import sqlite3
import threading
from datetime import date, datetime
from pathlib import Path

from quant_hub.data.drawings import Drawing, End
from quant_hub.storage.bar_store import StorageError

_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"

# Frozen v31 definition, also used by the 30 -> 31 migration.
V31_TABLES = (
    "CREATE TABLE IF NOT EXISTS drawings (key TEXT PRIMARY KEY, ticker TEXT NOT NULL, "
    "kind TEXT NOT NULL, day TEXT NOT NULL, price REAL NOT NULL, close REAL NOT NULL, "
    "day2 TEXT NOT NULL, price2 REAL, close2 REAL, log INTEGER NOT NULL, "
    "made_at TEXT NOT NULL, deleted_at TEXT NOT NULL) WITHOUT ROWID",
)

_COLUMNS = "key, ticker, kind, day, price, close, day2, price2, close2, log, made_at, deleted_at"


def _drawing(row: tuple) -> Drawing:
    key, ticker, kind, day, price, close, day2, price2, close2, log, made_at, deleted_at = row
    ends = [End(date.fromisoformat(day), price, close)]
    if day2:
        ends.append(End(date.fromisoformat(day2), price2, close2))
    return Drawing(key, ticker, kind, tuple(ends), bool(log),
                   datetime.strptime(made_at, _TIME_FORMAT),
                   datetime.strptime(deleted_at, _TIME_FORMAT) if deleted_at else None)


class DrawingStore:
    """See module docstring. ``db_path`` may be ``":memory:"`` (tests)."""

    def __init__(self, db_path: str | Path) -> None:
        self._lock = threading.Lock()
        if str(db_path) != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        try:
            self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
            with self._conn:
                for statement in V31_TABLES:
                    self._conn.execute(statement)
        except sqlite3.Error as exc:
            raise StorageError(f"could not open the drawings store: {exc}") from exc

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def of(self, ticker: str) -> tuple[Drawing, ...]:
        """``ticker``'s lines that aren't deleted, oldest first."""
        with self._lock:
            try:
                rows = self._conn.execute(
                    f"SELECT {_COLUMNS} FROM drawings WHERE ticker=? AND deleted_at='' "
                    "ORDER BY made_at, key", (ticker,)).fetchall()
            except sqlite3.Error as exc:
                raise StorageError(f"drawings store read failed: {exc}") from exc
        return tuple(_drawing(row) for row in rows)

    def save(self, drawing: Drawing) -> None:
        """Write the whole line under its key, new or not."""
        d, first = drawing, drawing.ends[0]
        second = d.ends[1] if len(d.ends) > 1 else None
        with self._lock:
            try:
                with self._conn:
                    self._conn.execute(
                        f"INSERT OR REPLACE INTO drawings ({_COLUMNS}) VALUES "
                        "(?,?,?,?,?,?,?,?,?,?,?,?)",
                        (d.key, d.ticker, d.kind, first.day.isoformat(), first.price, first.close,
                         second.day.isoformat() if second else "",
                         second.price if second else None, second.close if second else None,
                         int(d.log), d.made_at.strftime(_TIME_FORMAT),
                         d.deleted_at.strftime(_TIME_FORMAT) if d.deleted_at else ""))
            except sqlite3.Error as exc:
                raise StorageError(f"could not save the line: {exc}") from exc
