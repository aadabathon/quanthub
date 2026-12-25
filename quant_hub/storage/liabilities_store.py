"""Your debts, as you typed them (D191).

``liabilities`` holds a row per dated record (``data/liabilities.py``): a
debt's name, the day its balance was right, the balance, the rate, and
what's optional. ``debt`` says which debt a row is about.

- **No row is ever edited.** A new balance, and a correction, are new rows,
  and the last one typed is what holds. The earlier ones say what you knew
  then.
- **Removing a debt deletes its rows,** after a backup of the whole file, as
  deleting a snapshot does. That backup and older ones keep them.

An empty text and an empty number are "none". Schema v26
(``storage/schema.py``) adds the table to older files, after the backup.
Every public method holds the connection lock, as the other stores do. No
error or log line here holds a name or a figure.
"""

from __future__ import annotations

import logging
import sqlite3
import threading
from datetime import date, datetime
from pathlib import Path

from quant_hub.data.liabilities import Liability
from quant_hub.storage.bar_store import StorageError

_logger = logging.getLogger(__name__)
_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"

# Frozen v26 definition, also used by the 25 -> 26 migration.
V26_TABLES = (
    "CREATE TABLE IF NOT EXISTS liabilities (id INTEGER PRIMARY KEY, debt INTEGER NOT NULL, "
    "entered_at TEXT NOT NULL, as_of TEXT NOT NULL, name TEXT NOT NULL, kind TEXT NOT NULL, "
    "balance REAL, rate REAL NOT NULL, compounds TEXT NOT NULL, variable INTEGER NOT NULL, "
    "payment REAL, ends TEXT NOT NULL, interest_from TEXT NOT NULL, tax_saved REAL NOT NULL, "
    "worth REAL)",
)

_COLUMNS = ("debt, entered_at, as_of, name, kind, balance, rate, compounds, variable, payment, "
            "ends, interest_from, tax_saved, worth")


def _text(value: date | None) -> str:
    return value.isoformat() if value else ""


def _day(text: str) -> date | None:
    return date.fromisoformat(text) if text else None


def _liability(row: tuple) -> Liability:
    (number, debt, entered_at, as_of, name, kind, balance, rate, compounds, variable, payment,
     ends, interest_from, tax_saved, worth) = row
    return Liability(name, date.fromisoformat(as_of), balance, rate,
                     datetime.strptime(entered_at, _TIME_FORMAT), kind, compounds, bool(variable),
                     payment, _day(ends), _day(interest_from), tax_saved, worth, debt, number)


class LiabilityStore:
    """See module docstring. ``db_path`` may be ``":memory:"`` (tests)."""

    def __init__(self, db_path: str | Path) -> None:
        self._lock = threading.Lock()
        self._path = None if str(db_path) == ":memory:" else Path(db_path)
        if self._path is not None:
            self._path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
            with self._conn:
                for statement in V26_TABLES:
                    self._conn.execute(statement)
        except sqlite3.Error as exc:
            raise StorageError(f"could not open the debts store: {exc}") from exc

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def current(self) -> list[Liability]:
        """Each debt as last typed, in the order they were added."""
        return self._read("WHERE id IN (SELECT MAX(id) FROM liabilities GROUP BY debt) "
                          "ORDER BY debt")

    def records(self, debt: int) -> list[Liability]:
        """Every record of one debt, in the order they were typed."""
        return self._read("WHERE debt=? ORDER BY id", (debt,))

    def add(self, record: Liability) -> Liability:
        """Keep ``record``: a new debt when its ``debt`` is None, else that
        debt's newest record. Returns it with its numbers."""
        with self._lock:
            try:
                with self._conn:
                    debt = record.debt
                    if debt is None:
                        debt = self._conn.execute(
                            "SELECT COALESCE(MAX(debt), 0) + 1 FROM liabilities").fetchone()[0]
                    elif not self._known(debt):
                        raise StorageError(f"no debt #{debt}")
                    number = self._conn.execute(
                        f"INSERT INTO liabilities ({_COLUMNS}) VALUES "
                        "(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (debt, record.entered_at.strftime(_TIME_FORMAT), _text(record.as_of),
                         record.name, record.kind, record.balance, record.rate, record.compounds,
                         int(record.variable), record.payment, _text(record.ends),
                         _text(record.interest_from), record.tax_saved, record.worth)).lastrowid
            except sqlite3.Error as exc:
                raise StorageError(f"could not save the debt: {exc}") from exc
        return record.changed(debt=debt, id=number)

    def remove(self, debt: int, at: datetime) -> Path | None:
        """Delete a debt's records, after a backup of the whole file.
        Returns the backup's path (None for an in-memory store)."""
        from quant_hub.storage.schema import backup_file
        with self._lock:
            try:
                if not self._known(debt):
                    raise StorageError(f"no debt #{debt}")
                backup = (None if self._path is None else
                          backup_file(self._conn, self._path, f"before-removing-debt-{debt}", at))
                with self._conn:
                    self._conn.execute("DELETE FROM liabilities WHERE debt=?", (debt,))
            except sqlite3.Error as exc:
                raise StorageError(f"could not remove debt #{debt}: {exc}") from exc
        _logger.info("removed debt #%d; the store was backed up to %s", debt, backup)
        return backup

    def _known(self, debt: int) -> bool:
        return self._conn.execute("SELECT 1 FROM liabilities WHERE debt=? LIMIT 1",
                                  (debt,)).fetchone() is not None

    def _read(self, where: str, arguments: tuple = ()) -> list[Liability]:
        with self._lock:
            try:
                rows = self._conn.execute(f"SELECT id, {_COLUMNS} FROM liabilities {where}",
                                          arguments).fetchall()
            except sqlite3.Error as exc:
                raise StorageError(f"the debts store couldn't be read: {exc}") from exc
        return [_liability(row) for row in rows]
