"""Insiders' ownership filings as filed (schema v19, S4a, D146; v20, S4b,
D147).

Four tables, keyed by accession (``data/insiders.py``, Review G):

* ``insider_filings``: one row per Form 3, 4 or 5 or amendment: the
  issuer, form, filing and acceptance times (from the index), period,
  an amendment's original date, the 10b5-1 box (null where the form has
  none), remarks, the source ("xml", or "data set" from the SEC's
  quarterly files) and when it was fetched.
* ``insider_owners``: its reporting owners, in filed order.
* ``insider_transactions``: its Table I and Table II lines, indexed by date
  since v20 (the view across companies reads a window of dates).
* ``insider_footnotes``: its footnotes' text.

And ``insider_datasets`` (v20): each quarterly file loaded, with its
address, hash and what it gave, so a history fetch resumes.

``save`` writes a filing whole: its rows in all four tables are replaced,
so a refetch never leaves a stale line behind. Reads are by issuer, or by
a window of trade dates across issuers (``activity_between``).
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path

from quant_hub.data.insiders import Line, Owner, OwnershipFiling
from quant_hub.storage.bar_store import StorageError

_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
XML = "xml"

# Frozen v19 definitions, also used by the 18 -> 19 migration.
V19_TABLES = (
    "CREATE TABLE IF NOT EXISTS insider_filings (accession TEXT PRIMARY KEY, "
    "issuer_cik INTEGER NOT NULL, issuer_name TEXT NOT NULL, symbol TEXT NOT NULL, "
    "form TEXT NOT NULL, filed TEXT NOT NULL, accepted TEXT NOT NULL, period TEXT NOT NULL, "
    "original TEXT NOT NULL, box INTEGER, remarks TEXT NOT NULL, source TEXT NOT NULL, "
    "fetched_at TEXT NOT NULL) WITHOUT ROWID",
    "CREATE INDEX IF NOT EXISTS insider_filings_by_issuer ON insider_filings (issuer_cik, filed)",
    "CREATE TABLE IF NOT EXISTS insider_owners (accession TEXT NOT NULL, "
    "owner_cik INTEGER NOT NULL, position INTEGER NOT NULL, name TEXT NOT NULL, "
    "director INTEGER NOT NULL, officer INTEGER NOT NULL, ten_percent INTEGER NOT NULL, "
    "other INTEGER NOT NULL, title TEXT NOT NULL, PRIMARY KEY (accession, owner_cik)) "
    "WITHOUT ROWID",
    "CREATE TABLE IF NOT EXISTS insider_transactions (accession TEXT NOT NULL, "
    "seq INTEGER NOT NULL, derivative INTEGER NOT NULL, security TEXT NOT NULL, "
    "date TEXT NOT NULL, code TEXT NOT NULL, shares REAL, price REAL, acquired INTEGER, "
    "after REAL, direct INTEGER NOT NULL, nature TEXT NOT NULL, footnotes TEXT NOT NULL, "
    "PRIMARY KEY (accession, seq)) WITHOUT ROWID",
    "CREATE TABLE IF NOT EXISTS insider_footnotes (accession TEXT NOT NULL, id TEXT NOT NULL, "
    "text TEXT NOT NULL, PRIMARY KEY (accession, id)) WITHOUT ROWID",
)
# Frozen v20 definitions (S4b, D147), also used by the 19 -> 20 migration.
V20_TABLES = (
    "CREATE TABLE IF NOT EXISTS insider_datasets (quarter TEXT PRIMARY KEY, url TEXT NOT NULL, "
    "fetched_at TEXT NOT NULL, sha256 TEXT NOT NULL, filings INTEGER NOT NULL, "
    "lines INTEGER NOT NULL) WITHOUT ROWID",
    "CREATE INDEX IF NOT EXISTS insider_transactions_by_date ON insider_transactions (date)",
)
_TABLES = ("insider_filings", "insider_owners", "insider_transactions", "insider_footnotes")
_CHUNK = 500                     # accessions an IN (…) list carries


def _bool(value) -> bool | None:
    return None if value is None else bool(value)


class InsiderStore:
    """See module docstring. ``db_path`` may be ``":memory:"`` (tests)."""

    def __init__(self, db_path: str | Path) -> None:
        self._lock = threading.Lock()
        if str(db_path) != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        try:
            self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
            with self._conn:
                for statement in (*V19_TABLES, *V20_TABLES):
                    self._conn.execute(statement)
        except sqlite3.Error as exc:
            raise StorageError(f"could not open the insider store: {exc}") from exc

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # --------------------------------------------------------------- write
    def save(self, filings: Iterable[OwnershipFiling], fetched_at: datetime) -> int:
        """Write each filing whole, replacing any stored copy; how many."""
        stamp = fetched_at.strftime(_TIME_FORMAT)
        saved = 0
        with self._lock:
            try:
                with self._conn:
                    for f in filings:
                        for table in _TABLES:
                            self._conn.execute(f"DELETE FROM {table} WHERE accession=?",
                                               (f.accession,))
                        self._conn.execute(
                            "INSERT INTO insider_filings VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            (f.accession, f.issuer_cik, f.issuer_name, f.symbol, f.form,
                             f.filed, f.accepted, f.period, f.original,
                             None if f.box is None else int(f.box), f.remarks, f.source, stamp))
                        self._conn.executemany(
                            "INSERT INTO insider_owners VALUES (?,?,?,?,?,?,?,?,?)",
                            [(f.accession, o.cik, i, o.name, int(o.director), int(o.officer),
                              int(o.ten_percent), int(o.other), o.title)
                             for i, o in enumerate(f.owners)])
                        self._conn.executemany(
                            "INSERT INTO insider_transactions VALUES "
                            "(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                            [(f.accession, ln.seq, int(ln.derivative), ln.security, ln.date,
                              ln.code, ln.shares, ln.price,
                              None if ln.acquired is None else int(ln.acquired), ln.after,
                              int(ln.direct), ln.nature, ",".join(ln.footnotes))
                             for ln in f.lines])
                        self._conn.executemany(
                            "INSERT INTO insider_footnotes VALUES (?,?,?)",
                            [(f.accession, i, text) for i, text in f.footnotes])
                        saved += 1
            except sqlite3.Error as exc:
                raise StorageError(f"could not save insider filings: {exc}") from exc
        return saved

    def record_quarter(self, quarter: str, url: str, fetched_at: datetime, sha256: str,
                       filings: int, lines: int) -> None:
        """Note a quarterly file as loaded (S4b, Review I)."""
        with self._lock:
            try:
                with self._conn:
                    self._conn.execute(
                        "INSERT OR REPLACE INTO insider_datasets VALUES (?,?,?,?,?,?)",
                        (quarter, url, fetched_at.strftime(_TIME_FORMAT), sha256, filings,
                         lines))
            except sqlite3.Error as exc:
                raise StorageError(f"could not record quarter {quarter}: {exc}") from exc

    # ---------------------------------------------------------------- read
    def accessions(self, issuer_cik: int) -> set[str]:
        """The issuer's stored filings, by accession."""
        return {a for (a,) in self._read("SELECT accession FROM insider_filings "
                                         "WHERE issuer_cik=?", (int(issuer_cik),))}

    def xml_accessions(self) -> set[str]:
        """Every filing stored from its XML (S4a): a data set's copy of one is
        skipped (S4b, Review C)."""
        return {a for (a,) in self._read("SELECT accession FROM insider_filings WHERE source=?",
                                         (XML,))}

    def quarters(self) -> dict[str, tuple[datetime, int, int]]:
        """Each quarterly file loaded: {"2026q3": (fetched at, filings, lines)}."""
        return {q: (datetime.strptime(at, _TIME_FORMAT), filings, lines)
                for q, at, filings, lines in self._read(
                    "SELECT quarter, fetched_at, filings, lines FROM insider_datasets")}

    def fetched(self, issuer_cik: int) -> datetime | None:
        """When the issuer's filings were last fetched; None if never."""
        rows = self._read("SELECT MAX(fetched_at) FROM insider_filings WHERE issuer_cik=?",
                          (int(issuer_cik),))
        return datetime.strptime(rows[0][0], _TIME_FORMAT) if rows and rows[0][0] else None

    def issuer_for_symbol(self, symbol: str) -> int | None:
        """The issuer whose latest stored filing gives ``symbol``, as filed."""
        rows = self._read("SELECT issuer_cik FROM insider_filings WHERE symbol=? "
                          "ORDER BY filed DESC LIMIT 1", (symbol.strip().upper(),))
        return int(rows[0][0]) if rows else None

    def latest_filed(self) -> str | None:
        """The latest filing date stored, from any source, ISO."""
        rows = self._read("SELECT MAX(filed) FROM insider_filings")
        return rows[0][0] if rows and rows[0][0] else None

    def filings(self, issuer_cik: int) -> list[OwnershipFiling]:
        """The issuer's stored filings, oldest first, each whole."""
        return self._load([a for (a,) in self._read(
            "SELECT accession FROM insider_filings WHERE issuer_cik=?", (int(issuer_cik),))])

    def activity_between(self, start: str, end: str) -> list[OwnershipFiling]:
        """What the view across companies needs (S4b, Review J): every filing
        with an open-market line dated in (start, end], and, for their
        issuers, every amendment and every filing an amendment could replace
        (same issuer and period, filed on its original date), whenever filed."""
        window = [a for (a,) in self._read(
            "SELECT DISTINCT accession FROM insider_transactions WHERE date > ? AND date <= ? "
            "AND derivative = 0 AND code IN ('P', 'S')", (start, end))]
        if not window:
            return []
        issuers: set[int] = set()
        for chunk in _chunks(window):
            issuers |= {c for (c,) in self._read(
                f"SELECT DISTINCT issuer_cik FROM insider_filings WHERE accession IN "
                f"({','.join('?' * len(chunk))})", tuple(chunk))}
        wanted = set(window)
        amendments: list[tuple[str, int, str, str]] = []
        for chunk in _chunks(sorted(issuers)):
            amendments += self._read(
                f"SELECT accession, issuer_cik, period, original FROM insider_filings WHERE "
                f"form LIKE '%/A' AND issuer_cik IN ({','.join('?' * len(chunk))})", tuple(chunk))
        for accession, cik, period, original in amendments:
            wanted.add(accession)
            if original:
                wanted |= {a for (a,) in self._read(
                    "SELECT accession FROM insider_filings WHERE issuer_cik=? AND period=? AND "
                    "(filed=? OR original=?)", (cik, period, original, original))}
        return self._load(sorted(wanted))

    # ------------------------------------------------------------ internal
    def _load(self, accessions: list[str]) -> list[OwnershipFiling]:
        """Those filings, each whole, oldest first."""
        heads, owners, lines, notes = [], {}, {}, {}
        for chunk in _chunks(accessions):
            marks = ",".join("?" * len(chunk))
            args = tuple(chunk)
            heads += self._read(
                "SELECT accession, issuer_cik, issuer_name, symbol, form, filed, accepted, "
                f"period, original, box, remarks, source FROM insider_filings WHERE accession "
                f"IN ({marks})", args)
            for a, owner, name, d, o, t, other, title in self._read(
                    "SELECT accession, owner_cik, name, director, officer, ten_percent, other, "
                    f"title FROM insider_owners WHERE accession IN ({marks}) "
                    "ORDER BY accession, position", args):
                owners.setdefault(a, []).append(Owner(owner, name, bool(d), bool(o), bool(t),
                                                      bool(other), title))
            for (a, seq, deriv, security, day, code, shares, price, acquired, after, direct,
                 nature, ids) in self._read(
                    "SELECT accession, seq, derivative, security, date, code, shares, price, "
                    "acquired, after, direct, nature, footnotes FROM insider_transactions "
                    f"WHERE accession IN ({marks}) ORDER BY accession, seq", args):
                lines.setdefault(a, []).append(Line(
                    seq, bool(deriv), security, day, code, shares, price, _bool(acquired),
                    after, bool(direct), nature, tuple(n for n in ids.split(",") if n)))
            for a, i, text in self._read(
                    f"SELECT accession, id, text FROM insider_footnotes WHERE accession IN "
                    f"({marks}) ORDER BY accession, id", args):
                notes.setdefault(a, []).append((i, text))
        heads.sort(key=lambda h: (h[5], h[6], h[0]))
        return [OwnershipFiling(a, cik, name, symbol, form, filed, period, original, _bool(box),
                                remarks, tuple(owners.get(a, ())), tuple(lines.get(a, ())),
                                tuple(notes.get(a, ())), accepted, source)
                for (a, cik, name, symbol, form, filed, accepted, period, original, box, remarks,
                     source) in heads]

    def _read(self, sql: str, arguments: tuple = ()) -> list[tuple]:
        with self._lock:
            try:
                return self._conn.execute(sql, arguments).fetchall()
            except sqlite3.Error as exc:
                raise StorageError(f"insider read failed: {exc}") from exc


def _chunks(items: list) -> Iterable[list]:
    for i in range(0, len(items), _CHUNK):
        yield items[i:i + _CHUNK]
