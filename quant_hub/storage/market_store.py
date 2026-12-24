"""Every US stock's day, the splits, the ticker list and SEC frames (S3, D142).

* ``market_days``: a row per source, session and ticker, as traded, from
  the daily market summary (``data/market_summary.py``). A session is
  stored whole: a refetch replaces that day's rows.
* ``market_fetches``: what was fetched when: each session (kind
  ``session``, key the day), the ticker list (``tickers``), the splits
  (``splits``), each SEC frame (source ``sec``, kind ``frame``, key the
  period). ``rows`` says how many came.
* ``stock_splits``: each split per source, ticker and execution date,
  upserted.
* ``market_tickers``: Massive's ticker list, upserted page by page. When a
  refresh ends, a ticker the list no longer gives is pruned.
* ``sec_frames``: one SEC concept for every filer in a period, as the
  frames API gives it. A refetch replaces the period's rows. It's
  general: the share counts are the first concept kept.
* ``cusip_tickers`` (schema v18, HMAP, D143): each CUSIP's ticker from
  OpenFIGI, "" when it has none, and when it was mapped.

Schema v17 (``storage/schema.py``) adds the tables to older files, after
the backup. Every public method holds the connection lock, as the other
stores do.
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from quant_hub.data.market_summary import DayRow, ShareCount, Split, TickerInfo
from quant_hub.storage.bar_store import StorageError

_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
SESSION, TICKERS, SPLITS, FRAME = "session", "tickers", "splits", "frame"
SEC = "sec"

# Frozen v17 definitions, also used by the 16 -> 17 migration.
V17_TABLES = (
    "CREATE TABLE IF NOT EXISTS market_days (source TEXT NOT NULL, day TEXT NOT NULL, "
    "ticker TEXT NOT NULL, open REAL NOT NULL, high REAL NOT NULL, low REAL NOT NULL, "
    "close REAL NOT NULL, volume REAL NOT NULL, vwap REAL, trades INTEGER, "
    "PRIMARY KEY (source, day, ticker)) WITHOUT ROWID",
    "CREATE TABLE IF NOT EXISTS market_fetches (source TEXT NOT NULL, kind TEXT NOT NULL, "
    "key TEXT NOT NULL, fetched_at TEXT NOT NULL, rows INTEGER NOT NULL, "
    "PRIMARY KEY (source, kind, key)) WITHOUT ROWID",
    "CREATE TABLE IF NOT EXISTS stock_splits (source TEXT NOT NULL, ticker TEXT NOT NULL, "
    "executed TEXT NOT NULL, split_from REAL NOT NULL, split_to REAL NOT NULL, "
    "kind TEXT NOT NULL, PRIMARY KEY (source, ticker, executed)) WITHOUT ROWID",
    "CREATE TABLE IF NOT EXISTS market_tickers (source TEXT NOT NULL, ticker TEXT NOT NULL, "
    "name TEXT NOT NULL, type TEXT NOT NULL, exchange TEXT NOT NULL, cik INTEGER, "
    "fetched_at TEXT NOT NULL, PRIMARY KEY (source, ticker)) WITHOUT ROWID",
    "CREATE TABLE IF NOT EXISTS sec_frames (taxonomy TEXT NOT NULL, concept TEXT NOT NULL, "
    "unit TEXT NOT NULL, period TEXT NOT NULL, cik INTEGER NOT NULL, end TEXT NOT NULL, "
    "value REAL NOT NULL, accession TEXT NOT NULL, entity TEXT NOT NULL, "
    "fetched_at TEXT NOT NULL, PRIMARY KEY (taxonomy, concept, unit, period, cik)) "
    "WITHOUT ROWID",
)


# Frozen v18 definitions, also used by the 17 -> 18 migration.
V18_TABLES = (
    "CREATE TABLE IF NOT EXISTS cusip_tickers (cusip TEXT PRIMARY KEY, ticker TEXT NOT NULL, "
    "name TEXT NOT NULL, figi TEXT NOT NULL, fetched_at TEXT NOT NULL) WITHOUT ROWID",
)


@dataclass(frozen=True)
class CusipTicker:
    """An identifier's mapped ticker ("" for none) and when it was mapped.
    The identifier is a CUSIP, or an ISIN for a holding filed without one
    (D153); the column keeps its first name, ``cusip``."""

    cusip: str
    ticker: str
    name: str
    figi: str
    fetched_at: datetime


@dataclass(frozen=True)
class Coverage:
    """The sessions stored for a source: how many, the first and last."""

    sessions: int
    first: date | None
    last: date | None


class MarketStore:
    """See module docstring. ``db_path`` may be ``":memory:"`` (tests)."""

    def __init__(self, db_path: str | Path) -> None:
        self._lock = threading.Lock()
        if str(db_path) != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        try:
            self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
            with self._conn:
                for statement in (*V17_TABLES, *V18_TABLES):
                    self._conn.execute(statement)
        except sqlite3.Error as exc:
            raise StorageError(f"could not open the market store: {exc}") from exc

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # ------------------------------------------------------------ sessions
    def save_session(self, source: str, day: date, rows: Iterable[DayRow],
                     fetched_at: datetime) -> int:
        """Replace the session's rows with ``rows`` and record the fetch;
        returns how many were stored."""
        values = [(source, day.isoformat(), r.ticker, r.open, r.high, r.low, r.close, r.volume,
                   r.vwap, r.trades) for r in rows]
        with self._lock:
            try:
                with self._conn:
                    self._conn.execute("DELETE FROM market_days WHERE source=? AND day=?",
                                       (source, day.isoformat()))
                    self._conn.executemany(
                        "INSERT OR REPLACE INTO market_days VALUES (?,?,?,?,?,?,?,?,?,?)", values)
                    self._record(source, SESSION, day.isoformat(), fetched_at, len(values))
            except sqlite3.Error as exc:
                raise StorageError(f"could not save the session of {day}: {exc}") from exc
        return len(values)

    def sessions(self, source: str) -> list[date]:
        """The sessions stored with rows, oldest first."""
        rows = self._read("SELECT key FROM market_fetches WHERE source=? AND kind=? AND rows>0 "
                          "ORDER BY key", (source, SESSION))
        return [date.fromisoformat(r[0]) for r in rows]

    def coverage(self, source: str) -> Coverage:
        days = self.sessions(source)
        return Coverage(len(days), days[0] if days else None, days[-1] if days else None)

    def session_rows(self, source: str, day: date) -> list[DayRow]:
        """The session's rows, by ticker."""
        rows = self._read("SELECT ticker, open, high, low, close, volume, vwap, trades FROM "
                          "market_days WHERE source=? AND day=? ORDER BY ticker",
                          (source, day.isoformat()))
        return [DayRow(*r) for r in rows]

    def ticker_rows(self, source: str, ticker: str, days: Iterable[date]) -> dict[date, DayRow]:
        """The ticker's rows in the stored sessions among ``days``, by day:
        a point read per day (the key leads with the day), so it's quick for
        a few hundred days (X: SI's volumes, IPO's first sessions)."""
        wanted = sorted({d.isoformat() for d in days})
        found: dict[date, DayRow] = {}
        for start in range(0, len(wanted), 500):
            chunk = wanted[start:start + 500]
            marks = ",".join("?" * len(chunk))
            for day, *values in self._read(
                    "SELECT day, ticker, open, high, low, close, volume, vwap, trades FROM "
                    f"market_days WHERE source=? AND day IN ({marks}) AND ticker=?",
                    (source, *chunk, ticker.upper())):
                found[date.fromisoformat(day)] = DayRow(*values)
        return found

    def closes(self, source: str, day: date) -> dict[str, float]:
        """Each ticker's close in the session."""
        return dict(self._read("SELECT ticker, close FROM market_days WHERE source=? AND day=?",
                               (source, day.isoformat())))

    def dollar_volumes(self, source: str, day: date) -> dict[str, float]:
        """Each ticker's dollars traded in the session: its VWAP, or its
        close without one, times its volume (``data/market_summary.py``'s
        ``dollar_volume``)."""
        return dict(self._read("SELECT ticker, COALESCE(vwap, close) * volume FROM market_days "
                               "WHERE source=? AND day=?", (source, day.isoformat())))

    def ticker_days(self, source: str, ticker: str, start: date,
                    end: date) -> list[tuple[date, float, float]]:
        """One ticker's sessions in ``[start, end]``, oldest first, as
        ``(day, open, close)``, as traded (Holders' split check, HDSb)."""
        return [(date.fromisoformat(d), o, c) for d, o, c in self._read(
            "SELECT day, open, close FROM market_days WHERE source=? AND day BETWEEN ? AND ? "
            "AND ticker=? ORDER BY day", (source, start.isoformat(), end.isoformat(), ticker))]

    # --------------------------------------------------------------- lists
    def save_splits(self, source: str, splits: Iterable[Split], fetched_at: datetime) -> int:
        values = [(source, s.ticker, s.executed.isoformat(), s.split_from, s.split_to, s.kind)
                  for s in splits]
        with self._lock:
            try:
                with self._conn:
                    self._conn.executemany(
                        "INSERT OR REPLACE INTO stock_splits VALUES (?,?,?,?,?,?)", values)
                    self._record(source, SPLITS, "", fetched_at, len(values))
            except sqlite3.Error as exc:
                raise StorageError(f"could not save the splits: {exc}") from exc
        return len(values)

    def splits(self, source: str) -> dict[str, tuple[Split, ...]]:
        """Each ticker's splits, oldest first."""
        out: dict[str, list[Split]] = {}
        for ticker, executed, split_from, split_to, kind in self._read(
                "SELECT ticker, executed, split_from, split_to, kind FROM stock_splits WHERE "
                "source=? ORDER BY ticker, executed", (source,)):
            out.setdefault(ticker, []).append(
                Split(ticker, date.fromisoformat(executed), split_from, split_to, kind))
        return {ticker: tuple(splits) for ticker, splits in out.items()}

    def save_tickers(self, source: str, infos: Iterable[TickerInfo], fetched_at: datetime) -> int:
        """Upsert a page of the ticker list."""
        stamp = fetched_at.strftime(_TIME_FORMAT)
        values = [(source, t.ticker, t.name, t.type, t.exchange, t.cik, stamp) for t in infos]
        with self._lock:
            try:
                with self._conn:
                    self._conn.executemany(
                        "INSERT OR REPLACE INTO market_tickers VALUES (?,?,?,?,?,?,?)", values)
            except sqlite3.Error as exc:
                raise StorageError(f"could not save the ticker list: {exc}") from exc
        return len(values)

    def finish_tickers(self, source: str, started: datetime, fetched_at: datetime) -> int:
        """End a refresh: prune tickers the list no longer gave (stamped
        before ``started``) and record it; returns how many are kept."""
        with self._lock:
            try:
                with self._conn:
                    self._conn.execute("DELETE FROM market_tickers WHERE source=? AND "
                                       "fetched_at<?", (source, started.strftime(_TIME_FORMAT)))
                    kept = self._conn.execute("SELECT COUNT(*) FROM market_tickers WHERE "
                                              "source=?", (source,)).fetchone()[0]
                    self._record(source, TICKERS, "", fetched_at, kept)
            except sqlite3.Error as exc:
                raise StorageError(f"could not finish the ticker list: {exc}") from exc
        return kept

    def tickers(self, source: str) -> dict[str, TickerInfo]:
        return {t: TickerInfo(t, name, kind, exchange, cik) for t, name, kind, exchange, cik in
                self._read("SELECT ticker, name, type, exchange, cik FROM market_tickers WHERE "
                           "source=?", (source,))}

    def save_frame(self, taxonomy: str, concept: str, unit: str, period: str,
                   counts: Iterable[ShareCount], fetched_at: datetime) -> int:
        """Replace the period's rows of the concept's frame."""
        stamp = fetched_at.strftime(_TIME_FORMAT)
        values = [(taxonomy, concept, unit, period, c.cik, c.end.isoformat(), c.value,
                   c.accession, c.entity, stamp) for c in counts]
        with self._lock:
            try:
                with self._conn:
                    self._conn.execute("DELETE FROM sec_frames WHERE taxonomy=? AND concept=? "
                                       "AND unit=? AND period=?", (taxonomy, concept, unit, period))
                    self._conn.executemany(
                        "INSERT OR REPLACE INTO sec_frames VALUES (?,?,?,?,?,?,?,?,?,?)", values)
                    self._record(SEC, FRAME, f"{taxonomy}/{concept}/{unit}/{period}", fetched_at,
                                 len(values))
            except sqlite3.Error as exc:
                raise StorageError(f"could not save the frame {period}: {exc}") from exc
        return len(values)

    def frame_rows(self, taxonomy: str, concept: str, unit: str) -> list[ShareCount]:
        """Every stored period's rows of the concept's frame."""
        return [ShareCount(cik, date.fromisoformat(end), value, accession, entity, period)
                for cik, end, value, accession, entity, period in self._read(
                    "SELECT cik, end, value, accession, entity, period FROM sec_frames WHERE "
                    "taxonomy=? AND concept=? AND unit=?", (taxonomy, concept, unit))]

    def save_cusips(self, rows: Iterable[CusipTicker]) -> int:
        """Upsert CUSIPs' and ISINs' tickers (HMAP, D143, D153)."""
        values = [(r.cusip, r.ticker, r.name, r.figi, r.fetched_at.strftime(_TIME_FORMAT))
                  for r in rows]
        with self._lock:
            try:
                with self._conn:
                    self._conn.executemany(
                        "INSERT OR REPLACE INTO cusip_tickers VALUES (?,?,?,?,?)", values)
            except sqlite3.Error as exc:
                raise StorageError(f"could not save the CUSIP map: {exc}") from exc
        return len(values)

    def cusips(self) -> dict[str, CusipTicker]:
        return {c: CusipTicker(c, t, n, f, datetime.strptime(at, _TIME_FORMAT))
                for c, t, n, f, at in self._read(
                    "SELECT cusip, ticker, name, figi, fetched_at FROM cusip_tickers")}

    def cusips_stamp(self) -> tuple:
        """What changes when ``cusips`` does: how many, and the newest fetch."""
        return self._read("SELECT COUNT(*), MAX(fetched_at) FROM cusip_tickers")[0]

    def fetched(self, source: str, kind: str, key: str = "") -> datetime | None:
        """When ``kind`` (and ``key``) was last fetched, if ever."""
        rows = self._read("SELECT fetched_at FROM market_fetches WHERE source=? AND kind=? AND "
                          "key=?", (source, kind, key))
        return datetime.strptime(rows[0][0], _TIME_FORMAT) if rows else None

    # ------------------------------------------------------------ internals
    def _record(self, source: str, kind: str, key: str, fetched_at: datetime, rows: int) -> None:
        self._conn.execute("INSERT OR REPLACE INTO market_fetches VALUES (?,?,?,?,?)",
                           (source, kind, key, fetched_at.strftime(_TIME_FORMAT), rows))

    def _read(self, sql: str, arguments: tuple = ()) -> list[tuple]:
        with self._lock:
            try:
                return self._conn.execute(sql, arguments).fetchall()
            except sqlite3.Error as exc:
                raise StorageError(f"market store read failed: {exc}") from exc
