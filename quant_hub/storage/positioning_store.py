"""SQLite store for futures positioning (D198).

``positioning_reports``: one row a market and report day, in contracts.

* ``code`` is the CFTC's, and says which of its two reports the row is from
  (``data/positioning.MARKETS``).
* ``long1`` to ``long5``, ``short1`` to ``short5`` and ``spread1`` to ``spread5``
  are the five groups in that report's order (``data/positioning.GROUPS``). A
  group with no spreads has 0.
* ``top_long`` and ``top_short`` are the four largest net positions, over the
  open interest.
* ``posted`` and ``changed`` are when the CFTC posted the row and last changed
  it, as it writes them. The newest ``changed`` is where the next fetch
  starts, so no other table is needed.

The CFTC revises, so a row fetched again replaces the one held. A fetch is one
transaction: all of it is kept, or none.

Schema v30 (``storage/schema.py``) adds the table to older files, after the
backup. Every public method holds the connection lock, as the other stores do.
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from quant_hub.data.positioning import OLDEST_BASE, SPECULATORS, Report
from quant_hub.storage.bar_store import StorageError

_SIDES = ("long", "short", "spread")
_FIGURES = ("open_interest", *(f"{side}{n}" for side in _SIDES for n in range(1, 6)),
            "top_long", "top_short")
_COLUMNS = ("code", "day", *_FIGURES, "posted", "changed")

# Frozen v30 definition, also used by the 29 -> 30 migration.
V30_TABLES = (
    "CREATE TABLE IF NOT EXISTS positioning_reports (code TEXT NOT NULL, day TEXT NOT NULL, "
    "open_interest INTEGER NOT NULL, "
    "long1 INTEGER NOT NULL, long2 INTEGER NOT NULL, long3 INTEGER NOT NULL, "
    "long4 INTEGER NOT NULL, long5 INTEGER NOT NULL, "
    "short1 INTEGER NOT NULL, short2 INTEGER NOT NULL, short3 INTEGER NOT NULL, "
    "short4 INTEGER NOT NULL, short5 INTEGER NOT NULL, "
    "spread1 INTEGER NOT NULL, spread2 INTEGER NOT NULL, spread3 INTEGER NOT NULL, "
    "spread4 INTEGER NOT NULL, spread5 INTEGER NOT NULL, "
    "top_long REAL, top_short REAL, posted TEXT NOT NULL, changed TEXT NOT NULL, "
    "PRIMARY KEY (code, day)) WITHOUT ROWID",
)


@dataclass(frozen=True)
class Saved:
    new: int                 # rows not held before
    revised: int             # rows held, whose figures changed


def _values(r: Report) -> tuple:
    return (r.code, r.day.isoformat(), r.open_interest, *r.longs, *r.shorts, *r.spreads,
            r.top_long, r.top_short, r.posted, r.changed)


def _report(row: tuple) -> Report:
    code, day, interest, *figures = row
    top_long, top_short, posted, changed = figures[15:]
    return Report(code, date.fromisoformat(day), interest, tuple(figures[:5]),
                  tuple(figures[5:10]), tuple(figures[10:15]), top_long, top_short, posted,
                  changed)


class PositioningStore:
    """See module docstring. ``db_path`` may be ``":memory:"`` (tests)."""

    def __init__(self, db_path: str | Path) -> None:
        self._lock = threading.Lock()
        if str(db_path) != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        try:
            self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
            with self._conn:
                for statement in V30_TABLES:
                    self._conn.execute(statement)
        except sqlite3.Error as exc:
            raise StorageError(f"could not open the positioning store: {exc}") from exc

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def save(self, reports: Iterable[Report]) -> Saved:
        """Keep each report, replacing the one held for its market and day."""
        new = revised = 0
        marks = ",".join("?" * len(_COLUMNS))
        with self._lock:
            try:
                with self._conn:
                    for r in reports:
                        values = _values(r)
                        held = self._conn.execute(
                            f"SELECT {', '.join(_FIGURES)} FROM positioning_reports "
                            "WHERE code=? AND day=?", values[:2]).fetchone()
                        new += held is None
                        revised += held is not None and held != values[2:-2]
                        self._conn.execute(
                            f"INSERT OR REPLACE INTO positioning_reports "
                            f"({', '.join(_COLUMNS)}) VALUES ({marks})", values)
            except sqlite3.Error as exc:
                raise StorageError(f"could not save the positioning reports: {exc}") from exc
        return Saved(new, revised)

    def changed_through(self, codes: Sequence[str]) -> str | None:
        """The newest ``changed`` held for ``codes``: where their next fetch
        starts. None, for all of history, when any of them has no row: a
        market added to the list later has its past still to come."""
        marks = ",".join("?" * len(codes))
        held, newest = self._read(
            f"SELECT COUNT(DISTINCT code), MAX(changed) FROM positioning_reports "
            f"WHERE code IN ({marks})", tuple(codes))[0]
        return newest if held == len(codes) else None

    def is_empty(self) -> bool:
        return not self._read("SELECT 1 FROM positioning_reports LIMIT 1")

    def recent(self) -> dict[str, list[Report]]:
        """Each market's newest report and those up to ``OLDEST_BASE`` days
        before it, oldest first: what a board needs."""
        out: dict[str, list[Report]] = {}
        for row in self._read(
                f"SELECT {', '.join(f'r.{c}' for c in _COLUMNS)} FROM positioning_reports r "
                "JOIN (SELECT code, MAX(day) AS newest FROM positioning_reports GROUP BY code) n "
                "ON n.code = r.code AND r.day >= date(n.newest, ?) ORDER BY r.code, r.day",
                (f"-{OLDEST_BASE} days",)):
            report = _report(row)
            out.setdefault(report.code, []).append(report)
        return out

    def speculator_shares(self) -> list[tuple[str, date, float]]:
        """The speculators' net over the open interest in every report held:
        ``(code, day, share)``, what ``data.positioning.panel`` takes."""
        n = SPECULATORS + 1
        return [(code, date.fromisoformat(day), net / interest)
                for code, day, net, interest in self._read(
                    f"SELECT code, day, long{n} - short{n}, open_interest "
                    "FROM positioning_reports ORDER BY code, day")]

    def _read(self, sql: str, arguments: tuple = ()) -> list[tuple]:
        with self._lock:
            try:
                return self._conn.execute(sql, arguments).fetchall()
            except sqlite3.Error as exc:
                raise StorageError(f"the positioning store couldn't be read: {exc}") from exc
