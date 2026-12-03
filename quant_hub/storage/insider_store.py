"""Insiders' ownership filings as filed (schema v19, S4a, D146).

Four tables, keyed by accession (``data/insiders.py``, Review G):

* ``insider_filings``: one row per Form 3, 4 or 5 or amendment: the
  issuer, form, filing and acceptance times (from the index), period,
  an amendment's original date, the 10b5-1 box (null where the form has
  none), remarks, the source ("xml"; the data sets in S4b) and when it was
  fetched.
* ``insider_owners``: its reporting owners, in filed order.
* ``insider_transactions``: its Table I and Table II lines.
* ``insider_footnotes``: its footnotes' text.

``save`` writes a filing whole: its rows in all four tables are replaced,
so a refetch never leaves a stale line behind. Reads are by issuer.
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
_TABLES = ("insider_filings", "insider_owners", "insider_transactions", "insider_footnotes")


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
                for statement in V19_TABLES:
                    self._conn.execute(statement)
        except sqlite3.Error as exc:
            raise StorageError(f"could not open the insider store: {exc}") from exc

    def close(self) -> None:
        with self._lock:
            self._conn.close()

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

    def accessions(self, issuer_cik: int) -> set[str]:
        """The issuer's stored filings, by accession."""
        return {a for (a,) in self._read("SELECT accession FROM insider_filings "
                                         "WHERE issuer_cik=?", (int(issuer_cik),))}

    def fetched(self, issuer_cik: int) -> datetime | None:
        """When the issuer's filings were last fetched; None if never."""
        rows = self._read("SELECT MAX(fetched_at) FROM insider_filings WHERE issuer_cik=?",
                          (int(issuer_cik),))
        return datetime.strptime(rows[0][0], _TIME_FORMAT) if rows and rows[0][0] else None

    def filings(self, issuer_cik: int) -> list[OwnershipFiling]:
        """The issuer's stored filings, oldest first, each whole."""
        cik = int(issuer_cik)
        heads = self._read(
            "SELECT accession, issuer_name, symbol, form, filed, accepted, period, original, box, "
            "remarks, source FROM insider_filings WHERE issuer_cik=? "
            "ORDER BY filed, accepted, accession", (cik,))
        owners: dict[str, list[Owner]] = {}
        for a, owner, name, d, o, t, other, title in self._read(
                "SELECT o.accession, o.owner_cik, o.name, o.director, o.officer, o.ten_percent, "
                "o.other, o.title FROM insider_owners o JOIN insider_filings f "
                "ON f.accession=o.accession WHERE f.issuer_cik=? ORDER BY o.accession, "
                "o.position", (cik,)):
            owners.setdefault(a, []).append(Owner(owner, name, bool(d), bool(o), bool(t),
                                                  bool(other), title))
        lines: dict[str, list[Line]] = {}
        for (a, seq, deriv, security, day, code, shares, price, acquired, after, direct, nature,
             notes) in self._read(
                "SELECT t.accession, t.seq, t.derivative, t.security, t.date, t.code, t.shares, "
                "t.price, t.acquired, t.after, t.direct, t.nature, t.footnotes FROM "
                "insider_transactions t JOIN insider_filings f ON f.accession=t.accession "
                "WHERE f.issuer_cik=? ORDER BY t.accession, t.seq", (cik,)):
            lines.setdefault(a, []).append(Line(
                seq, bool(deriv), security, day, code, shares, price, _bool(acquired), after,
                bool(direct), nature, tuple(n for n in notes.split(",") if n)))
        notes_by: dict[str, list[tuple[str, str]]] = {}
        for a, i, text in self._read(
                "SELECT n.accession, n.id, n.text FROM insider_footnotes n JOIN insider_filings f "
                "ON f.accession=n.accession WHERE f.issuer_cik=? ORDER BY n.accession, n.id",
                (cik,)):
            notes_by.setdefault(a, []).append((i, text))
        return [OwnershipFiling(a, cik, name, symbol, form, filed, period, original, _bool(box),
                                remarks, tuple(owners.get(a, ())), tuple(lines.get(a, ())),
                                tuple(notes_by.get(a, ())), accepted, source)
                for (a, name, symbol, form, filed, accepted, period, original, box, remarks,
                     source) in heads]

    def _read(self, sql: str, arguments: tuple = ()) -> list[tuple]:
        with self._lock:
            try:
                return self._conn.execute(sql, arguments).fetchall()
            except sqlite3.Error as exc:
                raise StorageError(f"insider read failed: {exc}") from exc
