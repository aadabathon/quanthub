"""Putting an export back (D122): the same state comes back, what was there
is moved aside and never deleted, a drill never touches the original, and
anything wrong stops the restore before it changes a thing.

Every test exports a made-up home in ``tmp_path`` (``export_fixtures``);
no test reads the live store or the real home folder.
"""

import os
import sqlite3
from pathlib import Path

import pytest

from export_fixtures import NOW, dump, make_home, make_store, rewrite, tree
from quant_hub import restore as cli
from quant_hub.config import SETTINGS_ENV, AppConfig, load_config, store_path
from quant_hub.data.archive import LEFT_OUT
from quant_hub.services.export import export_everything
from quant_hub.services.restore import (
    RestoreError,
    comment_blanked,
    plan_restore,
    restore,
    with_store_path,
)
from quant_hub.storage.schema import SCHEMA_VERSION

STAMP = "20261130-070512"


def exported(tmp_path: Path):
    settings, config, user = make_home(tmp_path)
    done = export_everything(settings, config, tmp_path / "out", now=NOW, home_dir=user)
    return settings, config, user, done.path


# ------------------------------------------------------------ into another folder
def test_an_export_restored_into_another_folder_is_the_same_state(tmp_path):
    settings, config, user, archive = exported(tmp_path)
    target = tmp_path / "drill" / ".quant_hub"
    plan = restore(plan_restore(archive, target, home_dir=user,
                                include_to=tmp_path / "drill-user", now=NOW))
    assert plan.done and plan.store == target / "market_data.db" and plan.store_path_set
    assert dump(plan.store) == dump(config.db_path)
    before, after = tree(settings.parent), tree(target)
    for name, data in after.items():
        if name not in ("settings.toml", "settings.toml.bak-2026-11-21", "market_data.db"):
            assert data == before[name], name
    assert {"agent/brief.md", "desk/2026-11-27.json"} <= after.keys()
    assert not any(name.startswith("backups/") for name in after)    # never exported
    restored = tmp_path / "drill-user" / "Documents" / "downloads" / "positions.csv"
    assert restored.read_bytes() == (user / "Documents" / "downloads" / "positions.csv").read_bytes()


def test_the_restored_settings_read_cleanly_with_the_keys_to_put_back(tmp_path):
    _, _, user, archive = exported(tmp_path)
    target = tmp_path / "drill" / ".quant_hub"
    plan = restore(plan_restore(archive, target, home_dir=user, now=NOW))
    config, problems = load_config(target / "settings.toml")
    assert problems == [] and config.massive_key == ""
    assert config.db_path == target / "market_data.db"          # set by restore, not the old one
    text = (target / "settings.toml").read_text(encoding="utf-8")
    assert f'# key = "{LEFT_OUT}"   # from massive.com  # left out of the export' in text
    assert plan.keys == (f"[massive] key in {target / 'settings.toml'}",
                         f"[massive] key in {target / 'settings.toml.bak-2026-11-21'}")


def test_restoring_into_another_folder_never_touches_the_original(tmp_path):
    _, _, user, archive = exported(tmp_path)
    before = tree(user)
    plan = restore(plan_restore(archive, tmp_path / "drill" / ".quant_hub", home_dir=user,
                                now=NOW))
    assert tree(user) == before
    # Without a folder named for them, include folders stay in the archive.
    assert any(line.startswith("include/Documents/downloads/") for line in plan.not_restored)


def test_a_store_kept_elsewhere_comes_back_with_what_was_beside_it(tmp_path):
    user = tmp_path / "user"
    (user / ".quant_hub").mkdir(parents=True)
    settings = user / ".quant_hub" / "settings.toml"
    db = tmp_path / "data" / "m.db"
    settings.write_text(f'[store]\npath = "{db.as_posix()}"\n', encoding="utf-8")
    db.parent.mkdir()
    make_store(db)
    (db.parent / "desk").mkdir()
    (db.parent / "desk" / "2026-11-27.json").write_text("{}", encoding="utf-8")
    archive = export_everything(settings, AppConfig(db_path=db), tmp_path / "out", now=NOW,
                                home_dir=user).path
    target = tmp_path / "drill"
    plan = restore(plan_restore(archive, target, home_dir=user, now=NOW))
    assert plan.store == target / "m.db" and dump(plan.store) == dump(db)
    assert (target / "desk" / "2026-11-27.json").read_text() == "{}"
    assert load_config(target / "settings.toml")[0].db_path == target / "m.db"


# ------------------------------------------------------------ in place
def test_restoring_in_place_moves_what_is_there_aside_and_puts_the_export_back(tmp_path,
                                                                              monkeypatch):
    settings, config, user, archive = exported(tmp_path)
    monkeypatch.setenv(SETTINGS_ENV, str(settings))
    exported_store = dump(config.db_path)
    # Then things go wrong: a row lost, a brief deleted, a download changed.
    conn = sqlite3.connect(str(config.db_path))
    with conn:
        conn.execute("DELETE FROM extra WHERE id = 1")
    conn.close()
    (settings.parent / "agent" / "brief.md").unlink()
    downloads = user / "Documents" / "downloads"
    (downloads / "positions.csv").write_text("changed\n", encoding="utf-8")
    plan = restore(plan_restore(archive, home_dir=user, now=NOW))
    assert plan.home == settings.parent and not plan.store_path_set
    assert dump(config.db_path) == exported_store
    assert (settings.parent / "agent" / "brief.md").is_file()
    assert (downloads / "positions.csv").read_text(encoding="utf-8") == "Symbol,Quantity\nMSFT,1\n"
    # What was there is beside it, renamed, never deleted.
    aside = settings.parent.with_name(f".quant_hub.before-restore-{STAMP}")
    assert not (aside / "agent" / "brief.md").exists()
    assert (aside / "backups").is_dir()                       # never in the export, kept here
    assert (downloads.with_name(f"downloads.before-restore-{STAMP}") / "positions.csv"
            ).read_text(encoding="utf-8") == "changed\n"


def test_an_empty_target_needs_nothing_moved(tmp_path):
    _, _, user, archive = exported(tmp_path)
    (tmp_path / "drill").mkdir()
    plan = plan_restore(archive, tmp_path / "drill", home_dir=user, now=NOW)
    assert plan.moves == ()


# ------------------------------------------------------------ refusals
def test_a_changed_archive_is_refused_before_anything_changes(tmp_path):
    _, _, user, archive = exported(tmp_path)
    broken = tmp_path / "broken.zip"
    rewrite(archive, broken, lambda name, data: data + b"!" if name == "home/agent/brief.md"
            else data)
    with pytest.raises(RestoreError) as refused:
        plan_restore(broken, tmp_path / "drill", home_dir=user)
    assert any("home/agent/brief.md: changed" in p for p in refused.value.problems)
    assert not (tmp_path / "drill").exists()


def test_a_store_from_a_newer_quant_hub_is_refused(tmp_path):
    settings, config, user = make_home(tmp_path)
    conn = sqlite3.connect(str(config.db_path))
    with conn:
        conn.execute("INSERT INTO schema_migrations VALUES (?, 'later', NULL)",
                     (SCHEMA_VERSION + 1,))
    conn.close()
    archive = export_everything(settings, config, tmp_path / "out", now=NOW, home_dir=user).path
    with pytest.raises(RestoreError, match="newer Quant Hub"):
        plan_restore(archive, tmp_path / "drill", home_dir=user)


def test_an_encrypted_archive_is_refused_with_how_to_decrypt_it(tmp_path):
    (tmp_path / "x.zip.gpg").write_bytes(b"ciphertext")
    with pytest.raises(RestoreError, match="gpg --output x.zip --decrypt x.zip.gpg"):
        plan_restore(tmp_path / "x.zip.gpg", tmp_path / "drill")


def test_an_archive_inside_what_would_move_is_refused(tmp_path, monkeypatch):
    settings, config, user = make_home(tmp_path)
    monkeypatch.setenv(SETTINGS_ENV, str(settings))
    archive = export_everything(settings, config, settings.parent, now=NOW, home_dir=user).path
    with pytest.raises(RestoreError, match="move the archive out"):
        plan_restore(archive, home_dir=user, now=NOW)


def test_a_move_that_fails_undoes_every_move_and_changes_nothing(tmp_path, monkeypatch):
    settings, _, user, archive = exported(tmp_path)
    monkeypatch.setenv(SETTINGS_ENV, str(settings))
    plan = plan_restore(archive, home_dir=user, now=NOW)
    assert len(plan.moves) == 2                       # the state folder, the downloads
    before = tree(user)
    real, calls = Path.rename, []
    def rename(self, target):
        calls.append(self)
        if len(calls) == 2:
            raise PermissionError(13, "in use by another process")
        return real(self, target)
    monkeypatch.setattr(Path, "rename", rename)
    with pytest.raises(RestoreError, match="nothing was changed"):
        restore(plan)
    assert tree(user) == before


@pytest.mark.skipif(os.name != "nt", reason="Windows refuses to rename a folder in use")
def test_a_store_held_open_stops_an_in_place_restore(tmp_path, monkeypatch):
    settings, config, user, archive = exported(tmp_path)
    monkeypatch.setenv(SETTINGS_ENV, str(settings))
    plan = plan_restore(archive, home_dir=user, now=NOW)
    before = tree(user)
    conn = sqlite3.connect(str(config.db_path))       # as the app holds it
    try:
        conn.execute("SELECT COUNT(*) FROM extra").fetchone()
        with pytest.raises(RestoreError, match="Close Quant Hub"):
            restore(plan)
    finally:
        conn.close()
    assert tree(user) == before


# ------------------------------------------------------------ the pieces
def test_a_dry_run_says_what_it_would_do_and_changes_nothing(tmp_path, capsys):
    _, _, user, archive = exported(tmp_path)
    target = tmp_path / "drill"
    assert cli.main([str(archive), "--home", str(target), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "would restore" in out and "nothing changed (dry run)" in out
    assert "put back: [massive] key" in out
    assert not target.exists()


def test_the_command_line_restores_and_says_where(tmp_path, capsys):
    _, _, user, archive = exported(tmp_path)
    target = tmp_path / "drill"
    assert cli.main([str(archive), "--home", str(target), "--include-to",
                     str(tmp_path / "drill-user"), "--json"]) == 0
    import json
    doc = json.loads(capsys.readouterr().out)
    assert doc["done"] and doc["store"] == str(target / "market_data.db")
    assert (target / "settings.toml").is_file()
    assert cli.main([str(tmp_path / "missing.zip"), "--home", str(target)]) == 1


def test_a_settings_file_can_be_pointed_at_a_store(tmp_path):
    settings = tmp_path / "settings.toml"
    store = tmp_path / "home" / "m.db"
    for text in ('[store]\npath = "~/old.db"\n\n[ibkr]\nport = 7497\n',     # replaced
                 "[store]\n# no path yet\n[ibkr]\nport = 7497\n",           # added
                 "[ibkr]\nport = 7497\n",                                   # a table put first
                 ""):
        changed = with_store_path(text, store)
        assert store_path(changed, settings) == store
        assert ("port = 7497" in changed) == ("port = 7497" in text)


def test_left_out_keys_are_commented_out_and_nothing_else():
    text = f'[massive]\r\nkey = "{LEFT_OUT}"   # from massive.com\r\n[backup]\r\nkeep = 14\r\n'
    changed = comment_blanked(text)
    assert changed == (f'[massive]\r\n# key = "{LEFT_OUT}"   # from massive.com  # left out of '
                       "the export: put it back\r\n[backup]\r\nkeep = 14\r\n")
    assert comment_blanked(changed) == changed                 # commented lines stay as they are
