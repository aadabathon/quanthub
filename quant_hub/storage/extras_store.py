"""Massive's extras, as fetched (X, D171): short volume, free floats,
related tickers and IPOs.

* ``short_volume``: a row per day per source and ticker, as served, with
  when it was fetched (``data/short_volume.py``). A refetch **upserts**, so
  days older than the plan's window stay.
* ``free_floats``: a row per distinct effective date per source and
  ticker (``data/free_float.py``). Massive serves only the latest, so the
  history builds up from the first fetch; a refetch of the same date only
  moves its fetch time.
* ``related_tickers``: Massive's list for a ticker, in its order
  (``position``), **replaced** on each fetch. A ticker whose list came back
  empty has no rows, and reads as never fetched.
* ``ipos``: a row per offer per source, keyed by ``Ipo.key`` (its ISIN,
  else its CUSIP, else its ticker and issuer, ``data/ipos.py``), every
  field Massive gives, **replaced** on each fetch: a status change updates
  the row.

Each table is a few kilobytes to a few hundred. Schema v23
(``storage/schema.py``) adds them to older files, after the backup. Every
public method holds the connection lock, as the other stores do.
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Collection, Iterable, Sequence
from datetime import date, datetime
from pathlib import Path

from quant_hub.data.free_float import FreeFloat
from quant_hub.data.ipos import Ipo
from quant_hub.data.short_volume import ShortVolume
from quant_hub.storage.bar_store import StorageError

_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"

# Frozen v23 definitions, also used by the 22 -> 23 migration.
V23_TABLES = (
    "CREATE TABLE IF NOT EXISTS short_volume (source TEXT NOT NULL, ticker TEXT NOT NULL, "
    "day TEXT NOT NULL, short REAL NOT NULL, exempt REAL, total REAL NOT NULL, ratio REAL, "
    "fetched_at TEXT NOT NULL, PRIMARY KEY (source, ticker, day)) WITHOUT ROWID",
    "CREATE TABLE IF NOT EXISTS free_floats (source TEXT NOT NULL, ticker TEXT NOT NULL, "
    "effective TEXT NOT NULL, shares REAL NOT NULL, percent REAL, fetched_at TEXT NOT NULL, "
    "PRIMARY KEY (source, ticker, effective)) WITHOUT ROWID",
    "CREATE TABLE IF NOT EXISTS related_tickers (source TEXT NOT NULL, ticker TEXT NOT NULL, "
    "related TEXT NOT NULL, position INTEGER NOT NULL, fetched_at TEXT NOT NULL, "
    "PRIMARY KEY (source, ticker, related)) WITHOUT ROWID",
    "CREATE TABLE IF NOT EXISTS ipos (source TEXT NOT NULL, key TEXT NOT NULL, "
    "ticker TEXT NOT NULL, issuer TEXT NOT NULL, status TEXT NOT NULL, listing_date TEXT, "
    "announced TEXT, last_updated TEXT, isin TEXT NOT NULL, cusip TEXT NOT NULL, low REAL, "
    "high REAL, final REAL, min_shares REAL, max_shares REAL, offer_size REAL, "
    "shares_outstanding REAL, lot_size REAL, currency TEXT NOT NULL, exchange TEXT NOT NULL, "
    "kind TEXT NOT NULL, description TEXT NOT NULL, fetched_at TEXT NOT NULL, "
    "PRIMARY KEY (source, key)) WITHOUT ROWID",
)


def _iso(day: date | None) -> str | None:
    return None if day is None else day.isoformat()


def _date(text: str | None) -> date | None:
    return date.fromisoformat(text) if text else None


def _time(text: str | None) -> datetime | None:
    return datetime.strptime(text, _TIME_FORMAT) if text else None


class ExtrasStore:
    """See module docstring. ``db_path`` may be ``":memory:"`` (tests)."""

    def __init__(self, db_path: str | Path) -> None:
        self._lock = threading.Lock()
        if str(db_path) != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        try:
            self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
            with self._conn:
                for statement in V23_TABLES:
                    self._conn.execute(statement)
        except sqlite3.Error as exc:
            raise StorageError(f"could not open the extras store: {exc}") from exc

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # ------------------------------------------------------- short volume
    def save_short_volume(self, source: str, ticker: str, volumes: Iterable[ShortVolume],
                          fetched_at: datetime) -> int:
        """Upsert the days; returns how many were given."""
        stamp = fetched_at.strftime(_TIME_FORMAT)
        rows = [(source, ticker.upper(), v.day.isoformat(), v.short, v.exempt, v.total, v.ratio,
                 stamp) for v in volumes]
        self._write("INSERT OR REPLACE INTO short_volume VALUES (?,?,?,?,?,?,?,?)", rows,
                    f"short volume for {ticker}")
        return len(rows)

    def short_volume(self, source: str, ticker: str) -> list[ShortVolume]:
        """The ticker's stored days, oldest first."""
        rows = self._read("SELECT day, short, exempt, total, ratio FROM short_volume WHERE "
                          "source=? AND ticker=? ORDER BY day", (source, ticker.upper()))
        return [ShortVolume(date.fromisoformat(d), s, e, t, r) for d, s, e, t, r in rows]

    def short_volume_fetched(self, source: str, ticker: str) -> datetime | None:
        """When the ticker's short volume was last fetched; None if never."""
        rows = self._read("SELECT MAX(fetched_at) FROM short_volume WHERE source=? AND "
                          "ticker=?", (source, ticker.upper()))
        return _time(rows[0][0]) if rows else None

    # --------------------------------------------------------- free float
    def save_free_float(self, source: str, ticker: str, found: FreeFloat,
                        fetched_at: datetime) -> None:
        self._write("INSERT OR REPLACE INTO free_floats VALUES (?,?,?,?,?,?)",
                    [(source, ticker.upper(), found.effective.isoformat(), found.shares,
                      found.percent, fetched_at.strftime(_TIME_FORMAT))],
                    f"the free float for {ticker}")

    def free_floats(self, source: str, ticker: str) -> list[tuple[FreeFloat, datetime]]:
        """Each stored free float with when it was last fetched, newest
        effective date first."""
        rows = self._read("SELECT effective, shares, percent, fetched_at FROM free_floats "
                          "WHERE source=? AND ticker=? ORDER BY effective DESC",
                          (source, ticker.upper()))
        return [(FreeFloat(date.fromisoformat(e), s, p), _time(f)) for e, s, p, f in rows]

    # ----------------------------------------------------------- related
    def save_related(self, source: str, ticker: str, related: list[str],
                     fetched_at: datetime) -> None:
        """Replace the ticker's list with ``related``, in its order."""
        ticker = ticker.upper()
        stamp = fetched_at.strftime(_TIME_FORMAT)
        with self._lock:
            try:
                with self._conn:
                    self._conn.execute("DELETE FROM related_tickers WHERE source=? AND ticker=?",
                                       (source, ticker))
                    self._conn.executemany(
                        "INSERT OR REPLACE INTO related_tickers VALUES (?,?,?,?,?)",
                        [(source, ticker, r.upper(), i, stamp) for i, r in enumerate(related)])
            except sqlite3.Error as exc:
                raise StorageError(f"could not save related tickers for {ticker}: {exc}") from exc

    def related(self, source: str, ticker: str) -> tuple[list[str], datetime] | None:
        """The ticker's stored list in Massive's order, and when it was
        fetched; None if none is stored."""
        rows = self._read("SELECT related, fetched_at FROM related_tickers WHERE source=? AND "
                          "ticker=? ORDER BY position", (source, ticker.upper()))
        if not rows:
            return None
        return [r for r, _ in rows], _time(rows[0][1])

    # -------------------------------------------------------------- IPOs
    def save_ipos(self, source: str, offers: Iterable[Ipo], fetched_at: datetime) -> int:
        """Replace each offer's row; returns how many were given."""
        stamp = fetched_at.strftime(_TIME_FORMAT)
        rows = [(source, i.key, i.ticker, i.issuer, i.status, _iso(i.listing_date),
                 _iso(i.announced), _iso(i.last_updated), i.isin, i.cusip, i.low, i.high,
                 i.final, i.min_shares, i.max_shares, i.offer_size, i.shares_outstanding,
                 i.lot_size, i.currency, i.exchange, i.kind, i.description, stamp)
                for i in offers]
        self._write("INSERT OR REPLACE INTO ipos VALUES "
                    "(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows, "the IPOs")
        return len(rows)

    def drop_ipos(self, source: str, statuses: Sequence[str], keep: Collection[str]) -> int:
        """Delete the offers stored with one of ``statuses`` whose key isn't
        in ``keep``; returns how many."""
        marks = ",".join("?" * len(statuses))
        gone = [(source, row[0]) for row in self._read(
            f"SELECT key FROM ipos WHERE source=? AND status IN ({marks})",
            (source, *statuses)) if row[0] not in keep]
        self._write("DELETE FROM ipos WHERE source=? AND key=?", gone, "the IPOs")
        return len(gone)

    def ipos(self, source: str) -> list[Ipo]:
        """Every stored offer, newest day first."""
        rows = self._read("SELECT ticker, issuer, status, listing_date, announced, last_updated, "
                          "isin, cusip, low, high, final, min_shares, max_shares, offer_size, "
                          "shares_outstanding, lot_size, currency, exchange, kind, description "
                          "FROM ipos WHERE source=?", (source,))
        offers = []
        for row in rows:
            ticker, issuer, status, listed, announced, updated, isin, cusip = row[:8]
            numbers, texts = row[8:16], row[16:]     # low … lot_size; currency … description
            offers.append(Ipo(ticker, issuer, status, _date(listed), _date(announced),
                              _date(updated), isin, cusip, *numbers, *texts))
        return sorted(offers, key=lambda i: (i.day or date.min, i.ticker), reverse=True)

    def ipos_fetched(self, source: str) -> datetime | None:
        """When the IPOs were last fetched; None if never."""
        rows = self._read("SELECT MAX(fetched_at) FROM ipos WHERE source=?", (source,))
        return _time(rows[0][0]) if rows else None

    # ----------------------------------------------------------- helpers
    def _write(self, sql: str, rows: list[tuple], what: str) -> None:
        with self._lock:
            try:
                with self._conn:
                    self._conn.executemany(sql, rows)
            except sqlite3.Error as exc:
                raise StorageError(f"could not save {what}: {exc}") from exc

    def _read(self, sql: str, arguments: tuple = ()) -> list[tuple]:
        with self._lock:
            try:
                return self._conn.execute(sql, arguments).fetchall()
            except sqlite3.Error as exc:
                raise StorageError(f"extras read failed: {exc}") from exc
