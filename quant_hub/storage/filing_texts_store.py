"""The text of the 10-Ks and 10-Qs you compared, labelled by section (FC,
D196).

``filing_texts`` holds one row a report: its accession number, the version of
the reader that read it, when it was fetched, and the text itself
(``data/filing_sections.FilingText``). Whose report it is stands in
``sec_filings``, under the same accession number.

- **A report never changes once filed,** so a row is written once and never
  fetched again, unless a newer reader would read it differently.
- **A row from another reader version counts as not stored.** Two versions may
  cut the same text differently, which would show as changes no one made.
  Fetching the report again replaces the row.
- **The text is JSON, compressed with zlib, in base64.** The base64 costs a
  third more room, and keeps an export's promise that every table reads back
  exactly from its CSV (``storage/export.py``), which bytes wouldn't.

A 10-K takes about 160 KB here and a 10-Q 60. Schema v27
(``storage/schema.py``) adds the table to older files, after the backup.
Every public method holds the connection lock, as the other stores do.
"""

from __future__ import annotations

import base64
import binascii
import sqlite3
import threading
import zlib
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path

from quant_hub.data.filing_sections import FilingText
from quant_hub.data.filing_text import READER_VERSION
from quant_hub.storage.bar_store import StorageError

_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"

# Frozen v27 definition, also used by the 26 -> 27 migration.
V27_TABLES = (
    "CREATE TABLE IF NOT EXISTS filing_texts (accession TEXT PRIMARY KEY, "
    "reader INTEGER NOT NULL, fetched_at TEXT NOT NULL, text TEXT NOT NULL)",
)


class FilingTextStore:
    """See module docstring. ``db_path`` may be ``":memory:"`` (tests)."""

    def __init__(self, db_path: str | Path) -> None:
        self._lock = threading.Lock()
        if str(db_path) != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        try:
            self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
            with self._conn:
                for statement in V27_TABLES:
                    self._conn.execute(statement)
        except sqlite3.Error as exc:
            raise StorageError(f"could not open the filing texts: {exc}") from exc

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def save(self, accession: str, filing: FilingText, fetched_at: datetime) -> None:
        """Keep a report's text, in place of what another reader made of it."""
        if not accession:
            raise ValueError("a report's text is kept under its accession number")
        packed = base64.b64encode(zlib.compress(filing.to_json().encode("utf-8"), 9))
        with self._lock:
            try:
                with self._conn:
                    self._conn.execute(
                        "INSERT OR REPLACE INTO filing_texts VALUES (?,?,?,?)",
                        (accession, filing.version, fetched_at.strftime(_TIME_FORMAT),
                         packed.decode("ascii")))
            except sqlite3.Error as exc:
                raise StorageError(f"could not save the text of {accession}: {exc}") from exc

    def load(self, accession: str) -> FilingText | None:
        """A report's text, or None when this reader version hasn't read it."""
        rows = self._read("SELECT text FROM filing_texts WHERE accession=? AND reader=?",
                          (accession, READER_VERSION))
        if not rows:
            return None
        try:
            return FilingText.from_json(
                zlib.decompress(base64.b64decode(rows[0][0], validate=True)).decode("utf-8"))
        except (binascii.Error, zlib.error, ValueError, KeyError, TypeError) as exc:
            raise StorageError(f"the stored text of {accession} is damaged: {exc}") from exc

    def stored(self, accessions: Iterable[str]) -> dict[str, datetime]:
        """Which of these reports ``load`` would give, and when each was
        fetched."""
        wanted = set(accessions)
        rows = self._read("SELECT accession, fetched_at FROM filing_texts WHERE reader=?",
                          (READER_VERSION,))
        return {a: datetime.strptime(at, _TIME_FORMAT) for a, at in rows if a in wanted}

    def _read(self, sql: str, arguments: tuple) -> list[tuple]:
        with self._lock:
            try:
                return self._conn.execute(sql, arguments).fetchall()
            except sqlite3.Error as exc:
                raise StorageError(f"the filing texts couldn't be read: {exc}") from exc
