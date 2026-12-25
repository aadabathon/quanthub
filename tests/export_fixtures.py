"""A made-up home for the export and restore tests (D121, D122).

Every builder works in the folder it's given: a state folder with a
settings file whose ``[store] path`` points at a store made here. Nothing
reads the live store or the real home folder.
"""

import math
import shutil
import sqlite3
import zipfile
from datetime import date, datetime
from pathlib import Path

from quant_hub.config import AppConfig, load_config
from quant_hub.core import build_core
from quant_hub.data.liabilities import Liability

KEY = "madeup0key0123456789abcdef"      # a made-up key, never a real one
NOW = datetime(2026, 11, 30, 7, 5, 12)
DEBT = Liability("Loan A", date(2026, 11, 1), 20_000.0, 0.07, NOW, payment=396.02)
VALUES = [(1, 0.1, "plain", 2**62),
          (2, 1e-300, 'a "quoted", comma', -7),
          (3, 2 / 3, "two\nlines\r\nand β", 0),
          (4, -0.0, "", None),
          (5, math.inf, None, 1)]


def make_store(db: Path) -> None:
    """Every table a new store has, a made-up debt (D191), plus tables of
    our own: values that are hard to write exactly, a keyed table filled out
    of order, one with no key at all, and one field past the csv module's
    128 KB default (a desk snapshot's JSON can be that long)."""
    core = build_core(AppConfig(db_path=db, ibkr_enabled=False, extensions_enabled=False))
    core.liability_store.add(DEBT)
    core.shutdown()
    conn = sqlite3.connect(str(db))
    with conn:
        conn.execute("CREATE TABLE extra (id INTEGER PRIMARY KEY, r REAL, s TEXT, n INTEGER)")
        conn.executemany("INSERT INTO extra VALUES (?, ?, ?, ?)", VALUES)
        conn.execute("CREATE TABLE keyed (a TEXT, b INTEGER, v REAL, PRIMARY KEY (a, b)) "
                     "WITHOUT ROWID")
        conn.executemany("INSERT INTO keyed VALUES (?, ?, ?)",
                         [("b", 2, 0.5), ("b", 1, 0.25), ("a", 9, 1.0)])
        conn.execute("CREATE TABLE loose (x TEXT)")
        conn.executemany("INSERT INTO loose VALUES (?)", [("z",), ("y",), ("x",)])
        conn.execute("CREATE TABLE big (id INTEGER PRIMARY KEY, payload TEXT)")
        conn.execute("INSERT INTO big VALUES (1, ?)", ('{"x": "' + "y" * 300_000 + '"}',))
    conn.close()


def make_home(tmp_path: Path) -> tuple[Path, AppConfig, Path]:
    """A home folder with a state folder in it: settings with a key, the
    store, the desk's JSON, a brief, a copy of the settings, backups, a
    stray copy of the store, an earlier export; and two include folders,
    one outside the home folder. Returns the settings file, what it says,
    and the home folder."""
    user = tmp_path / "user"
    state = user / ".quant_hub"
    state.mkdir(parents=True)
    db = state / "market_data.db"
    make_store(db)
    downloads = user / "Documents" / "downloads"
    downloads.mkdir(parents=True)
    (downloads / "positions.csv").write_text("Symbol,Quantity\nMSFT,1\n", encoding="utf-8")
    (tmp_path / "elsewhere").mkdir()
    settings = state / "settings.toml"
    settings.write_text(
        f'[store]\npath = "{db.as_posix()}"\n\n'
        f'[massive]\nkey = "{KEY}"   # from massive.com\n\n'
        '[backup]\nkeep = 14\n\n'
        f'[export]\ninclude = ["{downloads.as_posix()}", "{(tmp_path / "elsewhere").as_posix()}"]\n',
        encoding="utf-8")
    config, problems = load_config(settings)
    assert problems == [] and config.db_path == db
    (state / "settings.toml.bak-2026-11-21").write_text(f'[massive]\nkey = "{KEY}"\n',
                                                         encoding="utf-8")
    (state / "desk").mkdir()
    (state / "desk" / "2026-11-27.json").write_text('{"as_of": "2026-11-27"}', encoding="utf-8")
    (state / "agent").mkdir()
    (state / "agent" / "brief.md").write_text("# a brief\n", encoding="utf-8")
    (state / "backups").mkdir()
    shutil.copy(db, state / "backups" / "market_data.v13.20261126-070000.db")
    shutil.copy(db, state / "market_data.db.bak-2026-10-15")
    (state / "quanthub-export-20260101-000000.zip").write_bytes(b"PK an old one")
    return settings, config, user


def contents(path: Path) -> dict[str, bytes]:
    """Each file in the archive by its path under the top folder."""
    with zipfile.ZipFile(path) as archive:
        return {name.split("/", 1)[1]: archive.read(name) for name in archive.namelist()}


def rewrite(path: Path, target: Path, change) -> None:
    """A copy of the archive with ``change(name, data)`` applied to each
    file: new bytes, or None to drop it."""
    with zipfile.ZipFile(path) as source, zipfile.ZipFile(target, "w") as out:
        for name in source.namelist():
            data = change(name.split("/", 1)[1], source.read(name))
            if data is not None:
                out.writestr(name, data)


def table_names(db: Path) -> set[str]:
    conn = sqlite3.connect(str(db))
    try:
        return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' "
                                           "AND name NOT LIKE 'sqlite_%'")}
    finally:
        conn.close()


def tree(folder: Path) -> dict[str, bytes]:
    """Every file under ``folder`` by its relative path, and its bytes."""
    return {p.relative_to(folder).as_posix(): p.read_bytes()
            for p in sorted(folder.rglob("*")) if p.is_file()}


def dump(db: Path) -> list[str]:
    """The store as SQL, row by row: two stores holding the same are equal."""
    conn = sqlite3.connect(str(db))
    try:
        return list(conn.iterdump())
    finally:
        conn.close()
