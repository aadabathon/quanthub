"""A copy of the store is whole or absent, and only whole ones count (D108)."""

import os
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta

import pytest

from quant_hub.storage import backup
from quant_hub.storage.backup import backup_store, copy_database

NOW = datetime.now().replace(microsecond=0)
ROWS = 5_000


def day(n):
    return NOW + timedelta(days=n)


def files(folder):
    return {p.name: p.read_bytes() for p in folder.iterdir()}


def assert_whole(path):
    with closing(sqlite3.connect(path)) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert conn.execute("SELECT count(*) FROM t").fetchone() == (ROWS,)


@pytest.fixture
def store(tmp_path):
    path = tmp_path / "market_data.db"
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("CREATE TABLE t (x INTEGER)")
        conn.executemany("INSERT INTO t VALUES (?)", ((i,) for i in range(ROWS)))
    return path


@pytest.fixture
def folder(tmp_path):
    return tmp_path / "daily"


def cut_short(store):
    """Leave only the store's first three pages; returns the whole file."""
    whole = store.read_bytes()
    store.write_bytes(whole[:12_288])
    return whole


class TestAFailedCopy:
    def test_leaves_the_folder_as_it_was(self, store, folder):
        for n in (0, 1):
            backup_store(store, folder, day(n), keep=2)
        before = files(folder)
        cut_short(store)
        with pytest.raises(sqlite3.DatabaseError, match="malformed"):
            backup_store(store, folder, day(2), keep=2)
        assert files(folder) == before

    def test_doesnt_cost_a_good_copy_on_the_next_run(self, store, folder):
        first, second = (backup_store(store, folder, day(n), keep=2) for n in (0, 1))
        whole = cut_short(store)
        with pytest.raises(sqlite3.DatabaseError):
            backup_store(store, folder, day(2), keep=2)
        store.write_bytes(whole)
        newest = backup_store(store, folder, day(3), keep=2)
        assert sorted(folder.iterdir()) == [second, newest]
        assert not first.exists()
        for copy in (second, newest):
            assert_whole(copy)

    def test_leaves_a_copy_already_at_the_target(self, store, tmp_path):
        target = copy_database(store, tmp_path / "copy.db")
        before = target.read_bytes()
        cut_short(store)
        with pytest.raises(sqlite3.DatabaseError):
            copy_database(store, target)
        assert target.read_bytes() == before

    def test_a_refused_rename_removes_nothing_else(self, store, folder, monkeypatch):
        for n in (0, 1):
            backup_store(store, folder, day(n), keep=2)
        before = files(folder)

        def refuse(source, target):
            raise PermissionError("in use")

        monkeypatch.setattr(backup.os, "replace", refuse)
        with pytest.raises(PermissionError, match="in use"):
            backup_store(store, folder, day(2), keep=2)
        assert files(folder) == before

    def test_its_error_survives_a_partial_file_that_cant_be_removed(self, store, tmp_path,
                                                                    monkeypatch):
        cut_short(store)

        def refuse(path, missing_ok=False):
            if path.exists():
                raise PermissionError("in use")

        monkeypatch.setattr(backup.Path, "unlink", refuse)
        with pytest.raises(sqlite3.DatabaseError, match="malformed"):
            copy_database(store, tmp_path / "copy.db")
        assert not (tmp_path / "copy.db").exists()

    @pytest.mark.skipif(os.name != "nt", reason="only Windows refuses to replace an open file")
    def test_an_open_target_is_left_whole(self, store, tmp_path):
        target = copy_database(store, tmp_path / "copy.db")
        with target.open("rb"), pytest.raises(PermissionError):
            copy_database(store, target)
        assert_whole(target)
        assert sorted(tmp_path.iterdir()) == [target, store]


class TestALeftoverPartialFile:
    def test_doesnt_stop_the_next_copy(self, store, folder):
        folder.mkdir()
        name = f"market_data-{NOW:%Y%m%d-%H%M%S}.db"
        (folder / ".backup-interrupted.partial").write_bytes(b"junk")
        (folder / f"{name}.partial").write_bytes(b"junk" * 5_000)
        (folder / f"{name}.partial-journal").write_bytes(b"junk" * 500)
        before = files(folder)
        copy = backup_store(store, folder, NOW)
        assert_whole(copy)
        assert files(folder) == {**before, name: copy.read_bytes()}
        assert list(folder.glob("*.db")) == [copy]

    def test_isnt_counted_as_a_copy(self, store, folder):
        first = backup_store(store, folder, day(0), keep=2)
        leftover = folder / f"market_data-{day(1):%Y%m%d-%H%M%S}.db.partial"
        leftover.write_bytes(b"junk")
        second = backup_store(store, folder, day(2), keep=2)
        assert sorted(folder.glob("*.db")) == [first, second]
        for copy in (first, second):
            assert_whole(copy)


def test_overlapping_copies_can_publish_to_the_same_target(store, folder, monkeypatch):
    replace = os.replace
    staged = []

    def publish(source, target):
        staged.append(source)
        if len(staged) == 1:
            # Run another attempt while the first is paused just before publishing.
            assert list(folder.glob("*.db")) == []
            assert backup_store(store, folder, NOW) == target
            assert_whole(target)
        replace(source, target)

    monkeypatch.setattr(backup.os, "replace", publish)
    copy = backup_store(store, folder, NOW)
    assert len(set(staged)) == 2
    assert list(folder.iterdir()) == [copy]
    assert_whole(copy)


def test_overlapping_backups_can_prune_the_same_old_copy(store, folder, monkeypatch):
    oldest = backup_store(store, folder, day(0), keep=2)
    second = backup_store(store, folder, day(1), keep=2)
    unlink = backup.Path.unlink
    inner_copies = []

    def prune(path, missing_ok=False):
        if path == oldest:
            monkeypatch.setattr(backup.Path, "unlink", unlink)
            inner_copies.append(backup_store(store, folder, day(2), keep=2))
        return unlink(path, missing_ok=missing_ok)

    monkeypatch.setattr(backup.Path, "unlink", prune)
    newest = backup_store(store, folder, day(2), keep=2)
    assert inner_copies == [newest]
    assert sorted(folder.iterdir()) == [second, newest]
    for copy in (second, newest):
        assert_whole(copy)


def test_a_store_in_wal_mode_copies_to_one_file(store, folder):
    with closing(sqlite3.connect(store)) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("DELETE FROM t WHERE x = 0")
        conn.execute("INSERT INTO t VALUES (0)")
        conn.commit()
        copy = backup_store(store, folder, NOW)      # while it's open
        assert list(folder.iterdir()) == [copy]
    assert_whole(copy)
