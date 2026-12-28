"""The debts table (D191): what's kept, what a removal leaves, schema v26 on
an older file, and every copy Quant Hub makes. Made-up figures."""

import csv
import io
import logging
import sqlite3
from datetime import date, datetime

import pytest

from export_fixtures import DEBT, NOW, contents, dump, make_home
from quant_hub.data.liabilities import DAILY, MARGIN, Liability
from quant_hub.services.export import export_everything
from quant_hub.services.restore import plan_restore, restore
from quant_hub.storage.bar_store import StorageError
from quant_hub.storage.liabilities_store import V26_TABLES, LiabilityStore
from quant_hub.storage.schema import SCHEMA_VERSION, prepare_store
from test_schema import clock, rows, seeded_store

AT = datetime(2026, 11, 1, 9, 30)


def loan(**fields) -> Liability:
    return Liability("Loan A", date(2026, 11, 1), 20_000.0, 0.07, AT, **fields)


@pytest.fixture
def store(tmp_path):
    store = LiabilityStore(tmp_path / "market_data.db")
    yield store
    store.close()


def test_every_field_comes_back_as_typed(store):
    full = loan(compounds=DAILY, variable=True, ends=date(2031, 11, 1),
                interest_from=date(2027, 3, 1), tax_saved=0.22, worth=15_000.0)
    margin = Liability("Margin", date(2026, 11, 1), None, 0.08, AT, MARGIN)
    kept = [store.add(full), store.add(margin), store.add(loan(payment=396.02))]
    assert [(r.debt, r.id) for r in kept] == [(1, 1), (2, 2), (3, 3)]
    assert store.current() == kept
    assert kept[0] == full.changed(debt=1, id=1)


def test_a_new_balance_and_a_correction_are_new_rows_and_the_last_typed_holds(store):
    first = store.add(loan())
    store.add(loan().changed(name="Loan B"))
    second = store.add(first.changed(balance=19_500.0, as_of=date(2026, 12, 1),
                                     entered_at=datetime(2026, 12, 2)))
    # The balance was from November 30: an earlier day, typed later, holds.
    third = store.add(second.changed(as_of=date(2026, 11, 30), entered_at=datetime(2026, 12, 3)))
    assert store.records(1) == [first, second, third]
    assert [r.id for r in store.current()] == [third.id, 2]
    with pytest.raises(StorageError, match="no debt #9"):
        store.add(loan(debt=9))


def test_removing_a_debt_backs_the_file_up_first(store, tmp_path, caplog):
    first = store.add(loan())
    store.add(first.changed(balance=19_500.0))
    other = store.add(loan().changed(name="Loan B"))
    with caplog.at_level(logging.DEBUG):
        backup = store.remove(1, datetime(2026, 12, 1, 8, 0))
    assert backup == tmp_path / "backups" / "market_data.before-removing-debt-1.20261201-080000.db"
    assert store.current() == [other] and store.records(1) == []
    assert rows(backup, "SELECT debt FROM liabilities ORDER BY id") == [(1,), (1,), (2,)]
    assert "removed debt #1" in caplog.text
    assert not any(s in caplog.text for s in ("Loan", "20000", "19500", "0.07"))
    with pytest.raises(StorageError, match="no debt #1"):
        store.remove(1, datetime(2026, 12, 1, 8, 0))
    memory = LiabilityStore(":memory:")
    memory.add(loan())
    assert memory.remove(1, AT) is None and memory.current() == []


# -------------------------------------------------------------- schema v26
def test_version_25_gains_the_table_and_keeps_every_row(tmp_path):
    old, new = tmp_path / "old" / "market_data.db", tmp_path / "new.db"
    old.parent.mkdir()
    count = seeded_store(old, version=25)
    before = dump(old)
    result = prepare_store(old, clock)
    assert (result.migrated_from, result.version) == (25, SCHEMA_VERSION)
    assert result.backup.is_file() and dump(result.backup) == before
    assert rows(old, "SELECT COUNT(*) FROM bars") == [(count,)]
    after = dump(old)
    assert set(before) <= set(after)                              # no row gone or changed
    # The debts table, and what later versions add, each with its own row: one
    # table a version, but three at 29.
    added = [line for line in after if line not in before]
    assert len(added) == 2 * (SCHEMA_VERSION - 25) + 2
    assert all(any(name in line for line in added)
               for name in ("liabilities", "schema_migrations"))
    prepare_store(new, clock)
    LiabilityStore(new).close()
    sql = "SELECT type, name, sql FROM sqlite_master WHERE name='liabilities'"
    assert rows(old, sql) == rows(new, sql) and len(V26_TABLES) == len(rows(old, sql)) == 1
    # Running it again changes nothing, and copies nothing.
    again = prepare_store(old, clock)
    assert (again.migrated_from, again.backup) == (None, None) and dump(old) == after


# ---------------------------------------------------------- every copy of it
def test_the_export_and_a_restore_carry_the_debts(tmp_path):
    settings, config, user = make_home(tmp_path)
    done = export_everything(settings, config, tmp_path / "out", now=NOW, home_dir=user)
    kept = list(csv.DictReader(io.StringIO(
        contents(done.path)["tables/liabilities.csv"].decode("utf-8"))))
    assert [(r["name"], float(r["balance"]), float(r["rate"])) for r in kept] == [
        ("Loan A", 20_000.0, 0.07)]
    target = tmp_path / "drill" / ".quant_hub"
    plan = restore(plan_restore(done.path, target, home_dir=user, now=NOW))
    back = LiabilityStore(plan.store)
    try:
        assert back.current() == [DEBT.changed(debt=1, id=1)]
    finally:
        back.close()


def test_a_damaged_store_says_so_without_a_figure(tmp_path):
    db = tmp_path / "market_data.db"
    store = LiabilityStore(db)
    store.add(loan())
    with sqlite3.connect(db) as conn:
        conn.execute("DROP TABLE liabilities")
    conn.close()
    for broken in (store.current, lambda: store.add(loan()), lambda: store.remove(1, AT)):
        with pytest.raises(StorageError) as failed:
            broken()
        assert not any(s in str(failed.value) for s in ("Loan", "20000", "0.07"))
    store.close()
