"""The store's part of an export: its tables as CSV, its schema as SQL (D118).

The export first copies the store with ``backup.copy_database`` (SQLite's
online backup), so the copy is one consistent moment even while the app or
the daily run has the file open. Everything here reads that copy, never the
live file. So the CSVs and the copied store describe the same moment.

**Exact values.** The store holds SQLite's INTEGER, REAL, TEXT and NULL; no
table has a BLOB column. Each reads back from its CSV exactly:

* an integer is written in full;
* a float is written by ``str``, Python's shortest round-trip form, so
  ``float(str(x)) == x`` for every double (``inf`` included; SQLite stores
  no NaN, which becomes NULL);
* text is UTF-8, quoted when it holds a comma, a quote or a line break
  (RFC 4180, ``csv.QUOTE_MINIMAL``), so it reads back character for
  character;
* NULL is an empty field, and so is empty text. That's the one thing a CSV
  can't tell apart. The store's copy can, and Restore reads the copy.

A value that's none of these (a BLOB) can't go into a CSV exactly. That
table's CSV is then left out, and the export says so; the store's copy
still has it.

**Order.** Rows go in primary-key order: the declared key's columns, then
the rowid for an ordinary table (one with a rowid can hold NULLs in a key
that isn't an integer). A table with no declared key goes in rowid order.
Tables go by name. So two exports of the same state give byte-identical
CSVs, and what changed between two archives is a comparison of hashes.

SQLite's own tables (``sqlite_sequence``, the counter behind AUTOINCREMENT)
are left to the store's copy: they're its bookkeeping, not data, and
``schema.sql`` can't create them.
"""

from __future__ import annotations

import csv
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from quant_hub.data.archive import TableEntry

SCHEMA_FILE = "schema.sql"
_HEADER = b"SQLite format 3\x00"
_KINDS = {"table": 0, "index": 1, "view": 2, "trigger": 3}


@dataclass(frozen=True)
class TablesWritten:
    tables: tuple[TableEntry, ...]
    left_out: tuple[tuple[str, str], ...]     # (table, why)


def is_sqlite(path: Path) -> bool:
    """Whether ``path`` is a SQLite database, by its 16-byte header."""
    try:
        with path.open("rb") as file:
            return file.read(len(_HEADER)) == _HEADER
    except OSError:
        return False


def _read_only(db_path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"{Path(db_path).resolve().as_uri()}?mode=ro", uri=True)


def _quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def tables(conn: sqlite3.Connection) -> list[str]:
    """The store's own tables, by name: SQLite's are left out."""
    return [row[0] for row in conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite\\_%' "
        "ESCAPE '\\' ORDER BY name")]


def schema_sql(conn: sqlite3.Connection) -> str:
    """Every CREATE statement, tables first, then indexes, views and
    triggers, each group by name: run it in an empty SQLite file and the
    CSVs load into it. Indexes SQLite makes itself have no SQL."""
    rows = conn.execute(
        "SELECT type, name, sql FROM sqlite_master WHERE sql IS NOT NULL "
        "AND name NOT LIKE 'sqlite\\_%' ESCAPE '\\'").fetchall()
    rows.sort(key=lambda row: (_KINDS.get(row[0], len(_KINDS)), row[1]))
    return "".join(f"{sql.strip()};\n" for _, _, sql in rows)


def _has_rowid(conn: sqlite3.Connection, table: str) -> bool:
    try:
        conn.execute(f"SELECT rowid FROM {_quote(table)} LIMIT 0")
    except sqlite3.OperationalError:          # WITHOUT ROWID: no such column
        return False
    return True


def _order(conn: sqlite3.Connection, table: str) -> str:
    info = conn.execute(f"PRAGMA table_info({_quote(table)})").fetchall()
    key = [row[1] for row in sorted(info, key=lambda row: row[5]) if row[5] > 0]
    return ", ".join([_quote(c) for c in key] + (["rowid"] if _has_rowid(conn, table) else []))


def write_tables(db_path: Path, folder: Path) -> TablesWritten:
    """Write ``schema.sql`` and each table of the store at ``db_path`` as
    ``<table>.csv`` in ``folder``: a header of column names, then the rows in
    key order (module docstring)."""
    folder.mkdir(parents=True, exist_ok=True)
    written: list[TableEntry] = []
    left_out: list[tuple[str, str]] = []
    conn = _read_only(db_path)
    try:
        with (folder / SCHEMA_FILE).open("w", encoding="utf-8", newline="\n") as file:
            file.write(schema_sql(conn))
        for name in tables(conn):
            cursor = conn.execute(f"SELECT * FROM {_quote(name)} ORDER BY {_order(conn, name)}")
            columns = tuple(d[0] for d in cursor.description)
            path = folder / f"{name}.csv"
            rows, exact = 0, True
            with path.open("w", encoding="utf-8", newline="") as file:
                writer = csv.writer(file)
                writer.writerow(columns)
                for row in cursor:
                    if any(isinstance(value, bytes) for value in row):
                        exact = False
                        break
                    writer.writerow(row)
                    rows += 1
            if exact:
                written.append(TableEntry(name, columns, rows))
            else:
                path.unlink()
                left_out.append((name, "it holds binary values a CSV can't hold exactly; "
                                       "the store's copy has them"))
    finally:
        conn.close()
    return TablesWritten(tuple(written), tuple(left_out))


def row_counts(db_path: Path) -> dict[str, int]:
    """Each of the store's own tables and its number of rows."""
    conn = _read_only(db_path)
    try:
        return {name: conn.execute(f"SELECT COUNT(*) FROM {_quote(name)}").fetchone()[0]
                for name in tables(conn)}
    finally:
        conn.close()


def integrity(db_path: Path) -> list[str]:
    """SQLite's ``integrity_check`` of the file: nothing when it's sound,
    else each problem it found."""
    conn = _read_only(db_path)
    try:
        found = [row[0] for row in conn.execute("PRAGMA integrity_check")]
    except sqlite3.DatabaseError as exc:
        return [f"not a sound SQLite file: {exc}"]
    finally:
        conn.close()
    return [] if found == ["ok"] else found
