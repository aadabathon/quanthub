"""Massive's dividends and short interest, as fetched (S2, D140).

* ``dividends``: a row per dividend per source and ticker, keyed by the
  source's id, with every field it gives (``data/dividends.py``).
* ``short_interest``: a row per report per source and ticker, keyed by
  the settlement date (``data/short_interest.py``).
* ``corporate_fetches``: when each kind was last fetched for a ticker, and
  the earliest day the fetches covered (``covers_from``: the free plan's
  two years back from each fetch, the earliest kept).

A refetch **upserts**: a record the source still serves is replaced with
its latest values, and one it no longer serves (older than its window) is
kept. So the history grows past the plan's two years. Schema v16
(``storage/schema.py``) adds the tables to older files, after the backup.
Every public method holds the connection lock, as the other stores do.
"""

from __future__ import annotations

import sqlite3
import threading
from datetime import date, datetime
from pathlib import Path

from quant_hub.data.dividends import DividendRecord
from quant_hub.data.short_interest import ShortInterest
from quant_hub.storage.bar_store import StorageError

_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
DIVIDENDS, SHORT_INTEREST = "dividends", "short_interest"

# Frozen v16 definitions, also used by the 15 -> 16 migration.
V16_TABLES = (
    "CREATE TABLE IF NOT EXISTS dividends (source TEXT NOT NULL, ticker TEXT NOT NULL, "
    "id TEXT NOT NULL, ex_date TEXT NOT NULL, cash REAL NOT NULL, split_adjusted REAL NOT NULL, "
    "currency TEXT NOT NULL, declared TEXT NOT NULL, record TEXT NOT NULL, paid TEXT NOT NULL, "
    "frequency INTEGER, kind TEXT NOT NULL, PRIMARY KEY (source, ticker, id)) WITHOUT ROWID",
    "CREATE TABLE IF NOT EXISTS short_interest (source TEXT NOT NULL, ticker TEXT NOT NULL, "
    "settled TEXT NOT NULL, shares REAL, avg_daily_volume REAL, days_to_cover REAL, "
    "PRIMARY KEY (source, ticker, settled)) WITHOUT ROWID",
    "CREATE TABLE IF NOT EXISTS corporate_fetches (source TEXT NOT NULL, ticker TEXT NOT NULL, "
    "kind TEXT NOT NULL, fetched_at TEXT NOT NULL, covers_from TEXT NOT NULL, "
    "PRIMARY KEY (source, ticker, kind)) WITHOUT ROWID",
)


def _day(text: str) -> date | None:
    return date.fromisoformat(text) if text else None


class CorporateStore:
    """See module docstring. ``db_path`` may be ``":memory:"`` (tests)."""

    def __init__(self, db_path: str | Path) -> None:
        self._lock = threading.Lock()
        if str(db_path) != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        try:
            self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
            with self._conn:
                for statement in V16_TABLES:
                    self._conn.execute(statement)
        except sqlite3.Error as exc:
            raise StorageError(f"could not open the corporate-actions store: {exc}") from exc

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def save_dividends(self, source: str, ticker: str, records: list[DividendRecord],
                       fetched_at: datetime, covers_from: date) -> None:
        rows = [(source, ticker.upper(), r.id, r.ex_date.isoformat(), r.cash, r.split_adjusted,
                 r.currency, (r.declared or "") and r.declared.isoformat(),
                 (r.record or "") and r.record.isoformat(), (r.paid or "") and r.paid.isoformat(),
                 r.frequency, r.kind) for r in records]
        self._save(DIVIDENDS, source, ticker, fetched_at, covers_from,
                   "INSERT OR REPLACE INTO dividends VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", rows)

    def save_short_interest(self, source: str, ticker: str, reports: list[ShortInterest],
                            fetched_at: datetime, covers_from: date) -> None:
        rows = [(source, ticker.upper(), r.settled.isoformat(), r.shares, r.avg_daily_volume,
                 r.days_to_cover) for r in reports]
        self._save(SHORT_INTEREST, source, ticker, fetched_at, covers_from,
                   "INSERT OR REPLACE INTO short_interest VALUES (?,?,?,?,?,?)", rows)

    def _save(self, kind: str, source: str, ticker: str, fetched_at: datetime,
              covers_from: date, sql: str, rows: list[tuple]) -> None:
        ticker = ticker.upper()
        with self._lock:
            try:
                with self._conn:
                    self._conn.executemany(sql, rows)
                    held = self._conn.execute(
                        "SELECT covers_from FROM corporate_fetches WHERE source=? AND ticker=? "
                        "AND kind=?", (source, ticker, kind)).fetchone()
                    earliest = min(covers_from.isoformat(), held[0]) if held else \
                        covers_from.isoformat()
                    self._conn.execute(
                        "INSERT OR REPLACE INTO corporate_fetches VALUES (?,?,?,?,?)",
                        (source, ticker, kind, fetched_at.strftime(_TIME_FORMAT), earliest))
            except sqlite3.Error as exc:
                raise StorageError(f"could not save {kind} for {ticker}: {exc}") from exc

    def dividends(self, source: str, ticker: str) -> list[DividendRecord]:
        """The ticker's stored dividends, oldest ex-date first."""
        rows = self._read("SELECT id, ex_date, cash, split_adjusted, currency, declared, record, "
                          "paid, frequency, kind FROM dividends WHERE source=? AND ticker=? "
                          "ORDER BY ex_date, id", (source, ticker.upper()))
        return [DividendRecord(i, date.fromisoformat(ex), cash, adjusted, currency, _day(d),
                               _day(r), _day(p), freq, kind)
                for i, ex, cash, adjusted, currency, d, r, p, freq, kind in rows]

    def short_interest(self, source: str, ticker: str) -> list[ShortInterest]:
        """The ticker's stored reports, oldest first."""
        rows = self._read("SELECT settled, shares, avg_daily_volume, days_to_cover FROM "
                          "short_interest WHERE source=? AND ticker=? ORDER BY settled",
                          (source, ticker.upper()))
        return [ShortInterest(date.fromisoformat(s), shares, volume, days)
                for s, shares, volume, days in rows]

    def fetched(self, source: str, ticker: str, kind: str) -> tuple[datetime, date] | None:
        """When ``kind`` was last fetched for the ticker, and the earliest
        day the fetches covered; None if never."""
        rows = self._read("SELECT fetched_at, covers_from FROM corporate_fetches WHERE source=? "
                          "AND ticker=? AND kind=?", (source, ticker.upper(), kind))
        if not rows:
            return None
        return datetime.strptime(rows[0][0], _TIME_FORMAT), date.fromisoformat(rows[0][1])

    def _read(self, sql: str, arguments: tuple = ()) -> list[tuple]:
        with self._lock:
            try:
                return self._conn.execute(sql, arguments).fetchall()
            except sqlite3.Error as exc:
                raise StorageError(f"corporate-actions read failed: {exc}") from exc
