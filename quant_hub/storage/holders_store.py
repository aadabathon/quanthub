"""The SEC's 13F filings, the mapped names' holdings and every CUSIP's
totals (schema v22, HDSa, D170; ``data/holders.py`` has the rules).

Four tables (the design's section 6):

* ``thirteenf_windows``: each filing window imported: its name, link, main
  report period, size, SHA-256, filings, lines and when.
* ``thirteenf_filings``: every filing of every window imported, holdings
  reports and notices: the filer, the manager's name, the period, the
  filing date, the strings rule 2 reads, the line count, whether
  confidential lines were left out, and the window it came from. Two
  flags: ``standing`` (rule 2 says it stands, as far as the store knows)
  and ``counted`` (its lines are in ``thirteenf_totals``). Small: 11,821
  filings a window, about 1 MiB.
* ``thirteenf_holdings``: one row per standing filing and mapped CUSIP
  (rule 3): shares, puts and calls, the sole part of each, the shares'
  filed value, keyed by CUSIP, period, filer and accession. The full
  layout (D170, answer 1): the accession lets a holder's row open its 13F.
  A filer's holding is its rows' sum: its report, plus any new-holdings
  amendments. Kept for the newest two periods only (``prune``).
* ``thirteenf_totals``: one row per CUSIP and period, **every CUSIP**: the
  issuer and class as first filed, holders, shares, sole shares, puts and
  calls, summed over the counted filings. Kept for eight periods.

Rows are written by ``save_rows`` in batches, so an import never holds a
window's 800,000 rows in memory. An import first clears the rows of the
filings it writes (``clear_rows``), then adds: so a window read twice
stores once, and a filing whose lines came in two runs sums them. The
same transaction drops the window's record, which ``finish`` writes back:
an import that stops in between (the app closed, a file that goes bad
midway) leaves the window unread, so the next fetch reads it again.
Everything else about an import (the filings and their flags, the totals,
the rows of filings that no longer stand, the prune and the window's
record) is one transaction, ``finish``: a failed import leaves no totals
counted twice, and running it again completes it.

Every public method holds the connection lock, as the other stores do.
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from quant_hub.data.holders import Filing, Holding
from quant_hub.storage.bar_store import StorageError

_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
_CHUNK = 500                     # values an IN (…) list carries

# Frozen v22 definitions, also used by the 21 -> 22 migration.
V22_TABLES = (
    "CREATE TABLE IF NOT EXISTS thirteenf_windows (name TEXT PRIMARY KEY, url TEXT NOT NULL, "
    "period TEXT NOT NULL, bytes INTEGER NOT NULL, sha256 TEXT NOT NULL, "
    "filings INTEGER NOT NULL, lines INTEGER NOT NULL, fetched_at TEXT NOT NULL) WITHOUT ROWID",
    "CREATE TABLE IF NOT EXISTS thirteenf_filings (accession TEXT PRIMARY KEY, "
    "cik INTEGER NOT NULL, manager TEXT NOT NULL, period TEXT NOT NULL, filed TEXT NOT NULL, "
    "submission_type TEXT NOT NULL, report_type TEXT NOT NULL, amendment_type TEXT NOT NULL, "
    "amendment_no INTEGER NOT NULL, entries INTEGER NOT NULL, "
    "confidential_omitted INTEGER NOT NULL, window_name TEXT NOT NULL, "
    "standing INTEGER NOT NULL, counted INTEGER NOT NULL) WITHOUT ROWID",
    "CREATE INDEX IF NOT EXISTS thirteenf_filings_by_period ON thirteenf_filings (period, cik)",
    "CREATE TABLE IF NOT EXISTS thirteenf_holdings (cusip TEXT NOT NULL, period TEXT NOT NULL, "
    "cik INTEGER NOT NULL, accession TEXT NOT NULL, shares REAL NOT NULL, "
    "shares_sole REAL NOT NULL, puts REAL NOT NULL, puts_sole REAL NOT NULL, "
    "calls REAL NOT NULL, calls_sole REAL NOT NULL, value REAL NOT NULL, "
    "PRIMARY KEY (cusip, period, cik, accession)) WITHOUT ROWID",
    "CREATE TABLE IF NOT EXISTS thirteenf_totals (cusip TEXT NOT NULL, period TEXT NOT NULL, "
    "issuer TEXT NOT NULL, class TEXT NOT NULL, holders INTEGER NOT NULL, "
    "shares REAL NOT NULL, shares_sole REAL NOT NULL, puts REAL NOT NULL, calls REAL NOT NULL, "
    "PRIMARY KEY (cusip, period)) WITHOUT ROWID",
)


@dataclass(frozen=True)
class StoredWindow:
    """A window imported, as recorded."""

    name: str
    url: str
    period: str
    bytes: int
    sha256: str
    filings: int
    lines: int
    fetched_at: datetime


@dataclass(frozen=True)
class StoredFiling:
    """A filing with its two flags (module docstring)."""

    filing: Filing
    standing: bool
    counted: bool


@dataclass(frozen=True)
class Row:
    """A holdings row: one standing filing's holding of one CUSIP, with
    the filing's cover (for the holder's name, and its base)."""

    period: str
    cik: int
    holding: Holding
    filing: Filing


@dataclass(frozen=True)
class Total:
    """A CUSIP's totals for a period, over the counted filings."""

    cusip: str
    period: str
    issuer: str
    title: str
    holders: int
    shares: float
    shares_sole: float
    puts: float
    calls: float


class HoldersStore:
    """See module docstring. ``db_path`` may be ``":memory:"`` (tests)."""

    def __init__(self, db_path: str | Path) -> None:
        self._lock = threading.Lock()
        if str(db_path) != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        try:
            self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
            with self._conn:
                for statement in V22_TABLES:
                    self._conn.execute(statement)
        except sqlite3.Error as exc:
            raise StorageError(f"could not open the 13F store: {exc}") from exc

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # --------------------------------------------------------------- write
    def clear_rows(self, accessions: Iterable[str], window: str) -> None:
        """Delete those filings' rows and the record of ``window``, theirs
        (its own transaction): before an import writes them again."""
        with self._lock:
            try:
                with self._conn:
                    self._delete_rows(accessions)
                    self._conn.execute("DELETE FROM thirteenf_windows WHERE name = ?", (window,))
            except sqlite3.Error as exc:
                raise StorageError(f"could not clear 13F holdings: {exc}") from exc

    def save_rows(self, rows: Iterable[tuple[str, int, str, Holding]]) -> int:
        """Add ``(period, cik, accession, holding)`` rows to the stored ones
        on the same key (its own transaction); how many."""
        values = [(h.cusip, period, cik, accession, h.shares, h.shares_sole, h.puts, h.puts_sole,
                   h.calls, h.calls_sole, h.value) for period, cik, accession, h in rows]
        with self._lock:
            try:
                with self._conn:
                    self._conn.executemany(
                        "INSERT INTO thirteenf_holdings VALUES (?,?,?,?,?,?,?,?,?,?,?) "
                        "ON CONFLICT (cusip, period, cik, accession) DO UPDATE SET "
                        "shares = shares + excluded.shares, "
                        "shares_sole = shares_sole + excluded.shares_sole, "
                        "puts = puts + excluded.puts, puts_sole = puts_sole + excluded.puts_sole, "
                        "calls = calls + excluded.calls, "
                        "calls_sole = calls_sole + excluded.calls_sole, "
                        "value = value + excluded.value", values)
            except sqlite3.Error as exc:
                raise StorageError(f"could not save 13F holdings: {exc}") from exc
        return len(values)

    def finish(self, window: StoredWindow, filings: Iterable[StoredFiling],
               totals: Iterable[Total], dropped: Iterable[str],
               holdings_periods: Sequence[str], totals_periods: Sequence[str]) -> None:
        """An import's one transaction (module docstring): ``filings``
        written with their flags (this window's, and stored ones whose flags
        changed); ``totals`` added to the stored ones; the rows of the
        ``dropped`` accessions (filings that no longer stand) deleted; rows
        and totals outside the periods kept pruned; the window recorded."""
        values = [(f.filing.accession, f.filing.cik, f.filing.manager, f.filing.period,
                   f.filing.filed, f.filing.submission_type, f.filing.report_type,
                   f.filing.amendment_type, f.filing.amendment_no, f.filing.entries,
                   int(f.filing.confidential_omitted), f.filing.window, int(f.standing),
                   int(f.counted)) for f in filings]
        added = [(t.cusip, t.period, t.issuer, t.title, t.holders, t.shares, t.shares_sole,
                  t.puts, t.calls) for t in totals]
        gone = set(dropped)
        with self._lock:
            try:
                with self._conn:
                    self._conn.executemany(
                        "INSERT OR REPLACE INTO thirteenf_filings VALUES "
                        "(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", values)
                    self._conn.executemany(
                        "INSERT INTO thirteenf_totals VALUES (?,?,?,?,?,?,?,?,?) "
                        "ON CONFLICT (cusip, period) DO UPDATE SET "
                        "holders = holders + excluded.holders, shares = shares + excluded.shares, "
                        "shares_sole = shares_sole + excluded.shares_sole, "
                        "puts = puts + excluded.puts, calls = calls + excluded.calls, "
                        "issuer = CASE WHEN issuer = '' THEN excluded.issuer ELSE issuer END, "
                        "class = CASE WHEN class = '' THEN excluded.class ELSE class END", added)
                    self._delete_rows(gone)
                    self._prune("thirteenf_holdings", holdings_periods)
                    self._prune("thirteenf_totals", totals_periods)
                    self._conn.execute(
                        "INSERT OR REPLACE INTO thirteenf_windows VALUES (?,?,?,?,?,?,?,?)",
                        (window.name, window.url, window.period, window.bytes, window.sha256,
                         window.filings, window.lines,
                         window.fetched_at.strftime(_TIME_FORMAT)))
            except sqlite3.Error as exc:
                raise StorageError(f"could not finish the 13F window {window.name}: {exc}") from exc

    def _delete_rows(self, accessions: Iterable[str]) -> None:
        """Those filings' rows, in one pass over the table (the key starts
        with the CUSIP, so a list of accessions is joined, not looked up)."""
        gone = [(a,) for a in set(accessions)]
        if not gone:
            return
        self._conn.execute("CREATE TEMP TABLE IF NOT EXISTS thirteenf_gone "
                           "(accession TEXT PRIMARY KEY) WITHOUT ROWID")
        self._conn.execute("DELETE FROM thirteenf_gone")
        self._conn.executemany("INSERT OR IGNORE INTO thirteenf_gone VALUES (?)", gone)
        self._conn.execute("DELETE FROM thirteenf_holdings WHERE accession IN "
                           "(SELECT accession FROM thirteenf_gone)")
        self._conn.execute("DELETE FROM thirteenf_gone")

    def _prune(self, table: str, periods: Sequence[str]) -> None:
        marks = ",".join("?" * len(periods))
        self._conn.execute(f"DELETE FROM {table} WHERE period NOT IN ({marks})", tuple(periods))

    # ---------------------------------------------------------------- read
    def windows(self) -> dict[str, StoredWindow]:
        """Each window imported, by name."""
        return {name: StoredWindow(name, url, period, size, sha, filings, lines,
                                   datetime.strptime(at, _TIME_FORMAT))
                for name, url, period, size, sha, filings, lines, at in self._read(
                    "SELECT name, url, period, bytes, sha256, filings, lines, fetched_at "
                    "FROM thirteenf_windows")}

    def filings(self, periods: Iterable[str]) -> list[StoredFiling]:
        """Every stored filing for those periods, with its flags."""
        out: list[StoredFiling] = []
        for chunk in _chunks(sorted(set(periods))):
            out += [StoredFiling(Filing(a, cik, manager, period, filed, sub, report, amend, no,
                                        entries, bool(conf), window), bool(standing),
                                 bool(counted))
                    for (a, cik, manager, period, filed, sub, report, amend, no, entries, conf,
                         window, standing, counted) in self._read(
                        "SELECT accession, cik, manager, period, filed, submission_type, "
                        "report_type, amendment_type, amendment_no, entries, "
                        "confidential_omitted, window_name, standing, counted FROM "
                        f"thirteenf_filings WHERE period IN ({','.join('?' * len(chunk))})",
                        tuple(chunk))]
        return out

    def rows(self, cusips: Iterable[str], periods: Iterable[str]) -> list[Row]:
        """The rows of standing filings for those CUSIPs and periods."""
        cusips, periods = sorted(set(cusips)), sorted(set(periods))
        if not cusips or not periods:
            return []
        out: list[Row] = []
        marks = ",".join("?" * len(periods))
        for chunk in _chunks(cusips):
            for (cusip, period, cik, accession, shares, sole, puts, puts_sole, calls, calls_sole,
                 value, manager, filed, sub, report, amend, no, entries, conf,
                 window) in self._read(
                    "SELECT h.cusip, h.period, h.cik, h.accession, h.shares, h.shares_sole, "
                    "h.puts, h.puts_sole, h.calls, h.calls_sole, h.value, f.manager, f.filed, "
                    "f.submission_type, f.report_type, f.amendment_type, f.amendment_no, "
                    "f.entries, f.confidential_omitted, f.window_name FROM thirteenf_holdings h "
                    "JOIN thirteenf_filings f ON f.accession = h.accession WHERE f.standing = 1 "
                    f"AND h.cusip IN ({','.join('?' * len(chunk))}) AND h.period IN ({marks})",
                    (*chunk, *periods)):
                out.append(Row(period, cik, Holding(cusip, shares, sole, puts, puts_sole, calls,
                                                    calls_sole, value),
                               Filing(accession, cik, manager, period, filed, sub, report, amend,
                                      no, entries, bool(conf), window)))
        return out

    def totals(self, cusips: Iterable[str]) -> list[Total]:
        """Those CUSIPs' totals, every period stored."""
        out: list[Total] = []
        for chunk in _chunks(sorted(set(cusips))):
            out += [Total(*r) for r in self._read(
                "SELECT cusip, period, issuer, class, holders, shares, shares_sole, puts, calls "
                f"FROM thirteenf_totals WHERE cusip IN ({','.join('?' * len(chunk))})",
                tuple(chunk))]
        return out

    def unread(self, cusips: Iterable[str], period: str) -> list[str]:
        """Those CUSIPs held in ``period`` (they have totals) without its
        holders' rows: mapped after the period's own window was read (the
        design's section 7). The rows count as missing when they're under
        half the totals' holders, not only when there are none: a later
        window brings late filings for the quarter before (a few percent of
        its holders), and those alone aren't the quarter. Rows and totals
        otherwise agree to a few filers."""
        out: list[str] = []
        for chunk in _chunks(sorted(set(cusips))):
            out += [c for (c,) in self._read(
                "SELECT t.cusip FROM thirteenf_totals t WHERE t.period = ? AND t.holders > 0 "
                f"AND t.cusip IN ({','.join('?' * len(chunk))}) AND t.holders > 2 * (SELECT "
                "COUNT(*) FROM thirteenf_holdings h WHERE h.cusip = t.cusip AND "
                "h.period = t.period AND h.shares > 0)",
                (period, *chunk))]
        return out

    def counts(self) -> dict[str, int]:
        """How many rows each table holds (the real-data check, the tests)."""
        return {table: self._read(f"SELECT COUNT(*) FROM {table}")[0][0]
                for table in ("thirteenf_windows", "thirteenf_filings", "thirteenf_holdings",
                              "thirteenf_totals")}

    # ------------------------------------------------------------ internal
    def _read(self, sql: str, arguments: tuple = ()) -> list[tuple]:
        with self._lock:
            try:
                return self._conn.execute(sql, arguments).fetchall()
            except sqlite3.Error as exc:
                raise StorageError(f"13F read failed: {exc}") from exc


def _chunks(items: Sequence) -> Iterable[Sequence]:
    for i in range(0, len(items), _CHUNK):
        yield items[i:i + _CHUNK]
