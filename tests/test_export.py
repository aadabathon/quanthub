"""Export everything git doesn't hold (D118): what an archive holds, what
it leaves out and why, every value read back exactly, and verify.

Every test builds its own home in ``tmp_path``: a state folder with a
settings file whose ``[store] path`` points at a store made here. No test
reads the live store.
"""

import csv
import hashlib
import io
import json
import math
import shutil
import sqlite3
import zipfile
from datetime import datetime
from pathlib import Path

import pytest

from quant_hub import export as cli
from quant_hub.config import SETTINGS_ENV, AppConfig, load_config
from quant_hub.core import build_core
from quant_hub.data.archive import LEFT_OUT, MANIFEST, README
from quant_hub.services import export as service
from quant_hub.services.export import (
    TABLE_NOTES,
    blank_secrets,
    export_everything,
    verify,
)
from quant_hub.storage.schema import SCHEMA_VERSION

KEY = "madeup0key0123456789abcdef"      # a made-up key, never a real one
NOW = datetime(2026, 11, 30, 7, 5, 12)
VALUES = [(1, 0.1, "plain", 2**62),
          (2, 1e-300, 'a "quoted", comma', -7),
          (3, 2 / 3, "two\nlines\r\nand β", 0),
          (4, -0.0, "", None),
          (5, math.inf, None, 1)]


def make_store(db: Path) -> None:
    """Every table a new store has, plus three of our own: values that are
    hard to write exactly, a keyed table filled out of order, and one with
    no key at all."""
    build_core(AppConfig(db_path=db, ibkr_enabled=False, extensions_enabled=False)).shutdown()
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
        # One field past the csv module's 128 KB default, as a desk
        # snapshot's JSON can be: verify must still read it.
        conn.execute("CREATE TABLE big (id INTEGER PRIMARY KEY, payload TEXT)")
        conn.execute("INSERT INTO big VALUES (1, ?)", ('{"x": "' + "y" * 300_000 + '"}',))
    conn.close()


def make_home(tmp_path: Path) -> tuple[Path, AppConfig, Path]:
    """A home folder with a state folder in it: settings with a key, the
    store, the desk's JSON, a brief, a copy of the settings, backups, a
    stray copy of the store, an earlier export; and two include folders,
    one outside the home folder."""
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


def run_export(tmp_path: Path, **options):
    settings, config, user = make_home(tmp_path)
    done = export_everything(settings, config, tmp_path / "out", now=NOW, home_dir=user,
                             **options)
    return done, contents(done.path)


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


# ------------------------------------------------------------ what's in it
def test_an_export_holds_the_store_its_tables_and_the_state_folder(tmp_path):
    done, files = run_export(tmp_path)
    assert done.path == tmp_path / "out" / "quanthub-export-20261130-070512.zip"
    tables = table_names(tmp_path / "user" / ".quant_hub" / "market_data.db")
    assert {"extra", "keyed", "loose", "desk_claims"} <= tables
    expected = ({"store/market_data.db", "tables/schema.sql", README, MANIFEST,
                 "home/settings.toml", "home/settings.toml.bak-2026-11-21",
                 "home/desk/2026-11-27.json", "home/agent/brief.md",
                 "include/Documents/downloads/positions.csv"}
                | {f"tables/{name}.csv" for name in tables})
    assert set(files) == expected
    m = done.manifest
    assert m.schema == SCHEMA_VERSION and m.store_file == "store/market_data.db"
    assert {t.name for t in m.tables} == tables
    manifest, problems = verify(done.path)
    assert problems == [] and manifest == m
    assert json.loads(files[MANIFEST])["files"][0]["path"] == "README.md"


def test_keys_are_left_out_and_said_so(tmp_path):
    done, files = run_export(tmp_path)
    assert not any(KEY.encode() in data for data in files.values())
    assert f'key = "{LEFT_OUT}"   # from massive.com' in files["home/settings.toml"].decode()
    assert done.manifest.blanked == ("home/settings.toml: [massive] key",
                                     "home/settings.toml.bak-2026-11-21: [massive] key")


def test_keys_go_in_only_when_asked(tmp_path):
    _, files = run_export(tmp_path, with_keys=True)
    assert KEY.encode() in files["home/settings.toml"]


def test_backups_stray_copies_earlier_exports_and_far_folders_are_left_out(tmp_path):
    done, files = run_export(tmp_path)
    left = {Path(x.what).name: x for x in done.manifest.left_out}
    assert left["backups"].flag == "--with-backups"
    assert left["market_data.db.bak-2026-10-15"].flag == "--with-backups"
    assert "earlier export" in left["quanthub-export-20260101-000000.zip"].why
    assert "outside your home folder" in left["elsewhere"].why
    assert not any(name.startswith("home/backups") for name in files)


def test_backups_go_in_only_when_asked(tmp_path):
    _, files = run_export(tmp_path, with_backups=True)
    assert "home/backups/market_data.v13.20261126-070000.db" in files
    assert "home/market_data.db.bak-2026-10-15" in files
    assert "home/quanthub-export-20260101-000000.zip" not in files


def test_a_store_kept_elsewhere_brings_what_quant_hub_writes_beside_it(tmp_path):
    user = tmp_path / "user"
    (user / ".quant_hub").mkdir(parents=True)
    settings = user / ".quant_hub" / "settings.toml"
    settings.write_text("", encoding="utf-8")
    db = tmp_path / "data" / "m.db"
    db.parent.mkdir()
    make_store(db)
    (db.parent / "desk").mkdir()
    (db.parent / "desk" / "2026-11-27.json").write_text("{}", encoding="utf-8")
    (db.parent / "unrelated.txt").write_text("not ours", encoding="utf-8")
    done = export_everything(settings, AppConfig(db_path=db), tmp_path / "out", now=NOW,
                             home_dir=user)
    files = contents(done.path)
    assert {"store/m.db", "store/desk/2026-11-27.json", "home/settings.toml"} <= set(files)
    assert not any("unrelated" in name for name in files)
    assert verify(done.path)[1] == []


def test_the_live_store_is_only_read(tmp_path):
    settings, config, user = make_home(tmp_path)
    before = hashlib.sha256(config.db_path.read_bytes()).hexdigest()
    export_everything(settings, config, tmp_path / "out", now=NOW, home_dir=user)
    assert hashlib.sha256(config.db_path.read_bytes()).hexdigest() == before


# ------------------------------------------------------------ the values
def test_every_value_reads_back_exactly(tmp_path):
    done, files = run_export(tmp_path)
    rows = list(csv.reader(io.StringIO(files["tables/extra.csv"].decode("utf-8"), newline="")))
    assert rows[0] == ["id", "r", "s", "n"]
    # Against what the store holds, which isn't always what went in: SQLite
    # itself keeps -0.0 as 0.0.
    conn = sqlite3.connect(str(tmp_path / "user" / ".quant_hub" / "market_data.db"))
    stored = conn.execute("SELECT id, r, s, n FROM extra ORDER BY id").fetchall()
    conn.close()
    assert [row[0] for row in stored] == [v[0] for v in VALUES]
    for (i, r, s, n), row in zip(stored, rows[1:], strict=True):
        assert int(row[0]) == i
        assert float(row[1]) == r and math.copysign(1, float(row[1])) == math.copysign(1, r)
        assert row[2] == (s or "")             # NULL and empty text are both empty
        assert row[3] == ("" if n is None else str(n)) and (n is None or int(row[3]) == n)
    assert stored[1][2] == 'a "quoted", comma' and stored[2][2] == "two\nlines\r\nand β"
    assert stored[0][3] == 2**62 and stored[4][1] == math.inf


def test_rows_go_in_key_order_and_the_same_state_exports_the_same_tables(tmp_path):
    settings, config, user = make_home(tmp_path)
    first = export_everything(settings, config, tmp_path / "a", now=NOW, home_dir=user)
    second = export_everything(settings, config, tmp_path / "b", now=datetime(2026, 12, 1),
                               home_dir=user)
    files = contents(first.path)
    keyed = list(csv.reader(io.StringIO(files["tables/keyed.csv"].decode(), newline="")))
    assert [row[:2] for row in keyed[1:]] == [["a", "9"], ["b", "1"], ["b", "2"]]
    loose = list(csv.reader(io.StringIO(files["tables/loose.csv"].decode(), newline="")))
    assert loose[1:] == [["z"], ["y"], ["x"]]            # no key: rowid order
    def tables(done):
        return {f.path: f.sha256 for f in done.manifest.files if f.path.startswith("tables/")}
    assert tables(first) == tables(second)


def test_every_table_a_new_store_creates_has_a_sentence_for_the_readme(tmp_path):
    db = tmp_path / "fresh.db"
    build_core(AppConfig(db_path=db, ibkr_enabled=False, extensions_enabled=False)).shutdown()
    assert table_names(db) == set(TABLE_NOTES)


def test_the_readme_says_what_each_part_is_and_what_was_left_out(tmp_path):
    done, files = run_export(tmp_path)
    text = files[README].decode("utf-8")
    assert "Keep it as private as a bank statement" in text.splitlines()[2]
    for table in done.manifest.tables:
        assert f"| `{table.name}` | {table.rows:,} |" in text
    assert TABLE_NOTES["desk_claims"] in text
    assert "- `home/agent/brief.md`" in text.split("Files Quant Hub didn't write")[1]
    assert "home/desk" not in text.split("Files Quant Hub didn't write")[1]
    assert "home/settings.toml: [massive] key" in text
    assert "elsewhere" in text.split("## Left out")[1]


# ------------------------------------------------------------ secrets
def test_secrets_are_blanked_line_by_line_and_the_rest_is_kept():
    text = ('# settings\n[massive]\nkey = "abc"  # a note\n\n[backup]\nkeep = 14\n'
            "[a]\napi_key = 'xyz'\nb.token = \"t\"\nempty_password = \"\"\nmonkey = \"m\"\n"
            '[[accounts]]\ntoken = "u"\n')
    result, names = blank_secrets(text)
    assert names == ["[massive] key", "[a] api_key", "[a] b.token", "[accounts] token"]
    assert 'key = "<left out>"  # a note' in result
    for kept in ("# settings", "keep = 14", 'empty_password = ""', 'monkey = "m"'):
        assert kept in result
    assert not any(secret in result for secret in ('"abc"', "'xyz'", '"t"', '"u"'))


@pytest.mark.parametrize("text", [
    'massive = { key = "abc" }\n',          # an inline table
    'password = 1234\n',                    # not a string
    'key = """abc"""\n',                    # a multi-line string, on one line
    'key = """\nabc\n"""\n',                # and on several
    '"key" = "abc"\n',                      # a quoted key
    "[massive\nkey = 'abc'\n",              # not TOML at all
])
def test_a_secret_that_cant_be_blanked_leaves_the_file_out_whole(text):
    assert blank_secrets(text) is None


def test_a_file_whose_secrets_cant_be_blanked_is_left_out_of_the_archive(tmp_path):
    settings, config, user = make_home(tmp_path)
    (settings.parent / "other.toml").write_text(f'massive = {{ key = "{KEY}" }}\n',
                                                encoding="utf-8")
    done = export_everything(settings, config, tmp_path / "out", now=NOW, home_dir=user)
    files = contents(done.path)
    assert "home/other.toml" not in files
    assert not any(KEY.encode() in data for data in files.values())
    (left,) = [x for x in done.manifest.left_out if x.what.endswith("other.toml")]
    assert left.flag == "--with-keys"


# ------------------------------------------------------------ verify
def test_verify_finds_a_changed_file_a_missing_one_and_one_not_listed(tmp_path):
    done, _ = run_export(tmp_path)
    broken = tmp_path / "broken.zip"
    rewrite(done.path, broken, lambda name, data: data + b"1,2\r\n"
            if name == "tables/keyed.csv" else None if name == "home/agent/brief.md" else data)
    with zipfile.ZipFile(broken, "a") as archive:
        archive.writestr("quanthub-export-20261130-070512/home/planted.py", b"print('hi')")
    _, problems = verify(broken)
    assert any(p.startswith("tables/keyed.csv: changed") for p in problems)
    assert any(p.startswith("missing:") and p.endswith("home/agent/brief.md") for p in problems)
    assert any(p.startswith("not in the manifest:") and p.endswith("planted.py")
               for p in problems)


def test_verify_checks_the_rows_against_the_store_itself(tmp_path):
    done, _ = run_export(tmp_path)
    def fewer_rows(name, data):
        if name != MANIFEST:
            return data
        doc = json.loads(data)
        for table in doc["tables"]:
            if table["name"] == "extra":
                table["rows"] = 4
        return json.dumps(doc).encode()
    altered = tmp_path / "altered.zip"
    rewrite(done.path, altered, fewer_rows)
    _, problems = verify(altered)
    assert "tables/extra.csv: 5 rows, not 4" in problems
    assert "store/market_data.db: extra has 5 rows, not 4" in problems


def test_verify_refuses_what_isnt_an_export(tmp_path):
    (tmp_path / "x.zip").write_bytes(b"not a zip")
    assert verify(tmp_path / "x.zip")[1][0].startswith("not a zip archive")
    with zipfile.ZipFile(tmp_path / "two.zip", "w") as archive:
        archive.writestr("a/x", b"1")
        archive.writestr("b/y", b"2")
    assert "one top folder" in verify(tmp_path / "two.zip")[1][0]


def test_a_failed_export_leaves_nothing_behind(tmp_path, monkeypatch):
    settings, config, user = make_home(tmp_path)
    calls = []
    real = service._write
    def failing(archive, top, entry):
        calls.append(entry.path)
        if len(calls) == 3:
            raise RuntimeError("the disk filled up")
        return real(archive, top, entry)
    monkeypatch.setattr(service, "_write", failing)
    with pytest.raises(RuntimeError):
        export_everything(settings, config, tmp_path / "out", now=NOW, home_dir=user)
    assert list((tmp_path / "out").iterdir()) == []


# ------------------------------------------------------------ the command line
def test_the_command_line_exports_and_verifies(tmp_path, monkeypatch, capsys):
    settings, _, _ = make_home(tmp_path)
    monkeypatch.setenv(SETTINGS_ENV, str(settings))
    assert cli.main(["--out", str(tmp_path / "out"), "--json"]) == 0
    doc = json.loads(capsys.readouterr().out)
    assert Path(doc["archive"]).is_file() and doc["store"] is True
    assert "home/settings.toml: [massive] key" in doc["keys_left_out"]
    assert cli.main(["--verify", doc["archive"]]) == 0
    assert "sound" in capsys.readouterr().out
    rewrite(Path(doc["archive"]), tmp_path / "bad.zip",
            lambda name, data: data[:-1] if name == "home/agent/brief.md" else data)
    assert cli.main(["--verify", str(tmp_path / "bad.zip")]) == 1
    assert "home/agent/brief.md: changed" in capsys.readouterr().out


def test_without_a_settings_file_the_command_line_writes_none(tmp_path, monkeypatch):
    missing = tmp_path / "nowhere" / "settings.toml"
    monkeypatch.setenv(SETTINGS_ENV, str(missing))
    path, config = cli._settings()
    assert path == missing and config == AppConfig() and not missing.exists()
