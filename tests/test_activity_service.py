"""Importing activity (TR1): every file read first, then all stored or none."""

import sqlite3
from contextlib import closing
from datetime import date, timedelta

import pytest

from quant_hub.services.activity import ActivityImportError, ActivityService
from quant_hub.storage.activity_store import ActivityStore, ActivityStoreError

HEADER = "date,account,kind,symbol,quantity,price,commission,fees,amount\n"
MARCH = HEADER + ("2026-03-02,Brokerage,buy,AAA,10,10.00,0,0,-100.00\n"
                  "2026-03-20,Brokerage,sell,AAA,-10,12.00,0,0,120.00\n")
MARCH_APRIL = MARCH + "2026-04-01,Brokerage,deposit,,,,,,50.00\n"


@pytest.fixture
def service():
    store = ActivityStore(":memory:")
    yield ActivityService(store)
    store.close()


def write(tmp_path, name: str, text: str):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_a_file_is_stored_and_read_back(service, tmp_path):
    (result,) = service.import_activity(write(tmp_path, "march.csv", MARCH))
    assert (result.summary.rows, result.summary.added, result.already_stored,
            result.seen_before) == (2, 2, 0, False)
    assert [t.amount for t in service.transactions()] == [-100.0, 120.0]


def test_an_overlapping_export_adds_only_what_is_new(service, tmp_path):
    service.import_activity(write(tmp_path, "march.csv", MARCH))
    (result,) = service.import_activity(write(tmp_path, "march_april.csv", MARCH_APRIL))
    assert (result.summary.added, result.already_stored, result.seen_before) == (1, 2, False)
    assert len(service.transactions()) == 3
    assert service.transactions(start=date(2026, 4, 1))[0].amount == 50.0


def test_the_same_file_again_is_recognized_and_adds_nothing(service, tmp_path):
    path = write(tmp_path, "march.csv", MARCH)
    service.import_activity(path)
    (result,) = service.import_activity(path)
    assert (result.summary.added, result.seen_before) == (0, True)
    assert [i.name for i in service.imports()] == ["march.csv", "march.csv"]


def test_one_bad_row_anywhere_stores_nothing_and_lists_every_problem(service, tmp_path):
    good = write(tmp_path, "good.csv", MARCH)
    bad = write(tmp_path, "bad.csv", HEADER + "2026-03-02,Brokerage,buy,AAA,10,10.00,0,0,-5\n"
                                              "2026-03-03,Brokerage,deposit,,,,,,-1\n")
    with pytest.raises(ActivityImportError) as caught:
        service.import_activity([good, bad])
    assert len(caught.value.problems) == 2
    assert caught.value.problems[0].startswith("bad.csv line 2:")
    assert caught.value.problems[1].startswith("bad.csv line 3:")
    assert "2 problems" in str(caught.value)
    assert service.transactions() == [] and service.imports() == []


def test_an_unreadable_file_stores_nothing(service, tmp_path):
    good = write(tmp_path, "good.csv", MARCH)
    with pytest.raises(ActivityImportError, match="absent.csv"):
        service.import_activity([good, tmp_path / "absent.csv"])
    assert service.transactions() == []


def test_several_files_at_once(service, tmp_path):
    results = service.import_activity([write(tmp_path, "march.csv", MARCH),
                                       write(tmp_path, "march_april.csv", MARCH_APRIL)])
    assert [r.summary.name for r in results] == ["march.csv", "march_april.csv"]
    assert [r.summary.added for r in results] == [2, 1]


def test_a_write_failure_rolls_back_the_batch_and_allows_retry(tmp_path):
    db = tmp_path / "activity.db"
    today = date.today()
    first = write(tmp_path, "first.csv", HEADER + f"{today},Brokerage,buy,MSFT,1,100,0,0,-100\n")
    second = write(tmp_path, "second.csv", HEADER + f"{today},Brokerage,buy,AAPL,1,200,0,0,-200\n")
    prior = write(tmp_path, "prior.csv", HEADER
                  + f"{today - timedelta(days=1)},Brokerage,deposit,,,,,,300\n")
    with closing(ActivityStore(db)) as store, closing(sqlite3.connect(db)) as conn:
        service = ActivityService(store)
        service.import_activity(prior)
        activity_rows = "SELECT * FROM activity ORDER BY row_key, occurrence"
        import_rows = "SELECT * FROM activity_imports ORDER BY id"
        activity_before = conn.execute(activity_rows).fetchall()
        imports_before = conn.execute(import_rows).fetchall()
        conn.execute("""
            CREATE TRIGGER reject_aapl BEFORE INSERT ON activity
            WHEN NEW.symbol = 'AAPL'
            BEGIN
                SELECT RAISE(ABORT, 'test write failure');
            END
        """)

        with pytest.raises(ActivityStoreError, match=r"second\.csv: test write failure"):
            service.import_activity([first, second])

        assert conn.execute(activity_rows).fetchall() == activity_before
        assert conn.execute(import_rows).fetchall() == imports_before

        conn.execute("DROP TRIGGER reject_aapl")
        results = service.import_activity([first, second])
        assert [(r.summary.name, r.summary.added, r.seen_before) for r in results] == [
            ("first.csv", 1, False), ("second.csv", 1, False),
        ]
        assert conn.execute(
            "SELECT symbol, quantity, price FROM activity WHERE kind = 'buy' ORDER BY import_id"
        ).fetchall() == [
            ("MSFT", 1, 100), ("AAPL", 1, 200),
        ]
        assert conn.execute("SELECT name, added FROM activity_imports ORDER BY id").fetchall() == [
            ("prior.csv", 1), ("first.csv", 1), ("second.csv", 1),
        ]


def test_the_same_file_twice_in_one_batch_is_recognized(service, tmp_path):
    path = write(tmp_path, "same.csv", HEADER + f"{date.today()},Brokerage,buy,MSFT,1,100,0,0,-100\n")
    results = service.import_activity([path, path])
    assert [(r.summary.name, r.summary.added, r.seen_before) for r in results] == [
        ("same.csv", 1, False), ("same.csv", 0, True),
    ]
    assert len(service.transactions()) == 1
    assert len(service.imports()) == 2


def test_no_files_is_an_error(service):
    with pytest.raises(ActivityImportError, match="no files"):
        service.import_activity([])


def test_a_fidelity_download_names_the_wording_it_kept_as_other(service, tmp_path):
    from tests.test_activity_csv import FIDELITY
    (result,) = service.import_activity(write(tmp_path, "history.csv", FIDELITY.lstrip("﻿")))
    assert (result.summary.source, result.summary.added) == ("Fidelity", 7)
    assert result.unrecognized[1] == "YOU BOUGHT US TREASURY NOTE (91282CAB7) (Cash)"
    assert len(result.unrecognized) == 2


def test_reconcile_uses_file_snapshots_one_per_day(tmp_path):
    from datetime import datetime

    from quant_hub.data.positions import Holding, Position, PositionSnapshot
    from quant_hub.storage.position_store import PositionStore

    def snapshot(day: int, shares: float, name: str, source: str = "Generic") -> PositionSnapshot:
        return PositionSnapshot((Position("AAA", Holding.EQUITY, shares, "Brokerage"),),
                                datetime(2026, 3, day), source, name)

    store, positions = ActivityStore(":memory:"), PositionStore(":memory:")
    service = ActivityService(store, positions)
    service.import_activity(write(tmp_path, "march.csv", MARCH))     # +10 on the 2nd, -10 on the 20th
    positions.save(snapshot(10, 10.0, "old.csv"), datetime(2026, 3, 10, 9), "aa")
    positions.save(snapshot(10, 99.0, "wrong.csv"), datetime(2026, 3, 10, 8), "bb")  # older import
    positions.save(snapshot(25, 0.0, "late.csv"), datetime(2026, 3, 25, 9), "")  # before hashes
    positions.save(snapshot(26, 7.0, "IBKR positions", "IBKR"),
                   datetime(2026, 3, 26, 9), "")                                    # live, not a file
    result = service.reconcile()
    assert result.reconciled and [i.end_name for i in result.intervals] == ["late.csv"]
    assert result.intervals[0].start_name == "old.csv"
    with pytest.raises(ValueError, match="no positions store"):
        ActivityService(store).reconcile()
    store.close(), positions.close()


def test_round_trips_and_basis_from_the_stored_history(tmp_path):
    from datetime import datetime

    from quant_hub.data.positions import Holding, Position, PositionSnapshot
    from quant_hub.storage.position_store import PositionStore

    store, positions = ActivityStore(":memory:"), PositionStore(":memory:")
    service = ActivityService(store, positions)
    service.import_activity(write(tmp_path, "march.csv", MARCH))     # +10 at 10, -10 at 12
    (trip,) = service.round_trips()
    assert (trip.side, trip.closed is not None, trip.realized) == ("long", True, 20.0)
    held = PositionSnapshot((Position("AAA", Holding.EQUITY, 10.0, "Brokerage", cost_basis=100.0),),
                            datetime(2026, 3, 10), "Generic", "mid.csv")
    positions.save(held, datetime(2026, 3, 10, 9), "aa")
    (check,) = service.basis_checks()
    assert check.fifo_matches and check.snapshot == "mid.csv"
    store.close(), positions.close()


def test_timing_reads_bars_and_names_what_it_couldnt_get(service, tmp_path):
    import numpy as np
    import pandas as pd

    from quant_hub.data.types import PriceHistory
    from quant_hub.services.market_service import MarketService

    class Source:
        name = "test"

        def get_history(self, symbol, start, end, basis):
            if symbol not in ("AAA", "SPY"):
                raise ValueError(f"no bars for {symbol}")
            index = pd.bdate_range("2026-01-02", "2026-04-30")
            closes = np.linspace(10, 12, len(index)) if symbol == "AAA" else \
                np.linspace(400, 420, len(index))
            return PriceHistory(symbol, "test", pd.DataFrame(
                {"open": closes, "high": closes, "low": closes, "close": closes,
                 "volume": np.full(len(index), 1e6)}, index=index), basis)

        def get_quote(self, symbol):
            raise NotImplementedError

    service.import_activity(write(tmp_path, "march.csv", MARCH + "2026-03-24,Brokerage,buy,ZZZ,1,5.00,0,0,-5.00\n"))
    report, missing = service.timing(MarketService([Source()]), "test")
    assert "ZZZ" in missing and "AAA" not in missing
    assert len(report.pieces) == 1 and report.pieces[0].entry_fill is not None
    assert report.windows[(True, 5)].n == 1 and report.windows[(False, 5)].n == 1
    with pytest.raises(ValueError, match="no history"):
        ActivityService(ActivityStore(":memory:")).timing(MarketService([Source()]), "test")


@pytest.mark.parametrize("stored, basis", [("traded", "traded"), ("both", "adjusted")])
def test_as_held_reads_the_market_adjusted_else_traded(service, tmp_path, stored, basis):
    # B2 (D162): SPY stored with traded closes only (a CSV with only close)
    # still gets its line, through D38's fallback, and the report says which
    # closes it is on. Stored adjusted, it reads adjusted, as before.
    from datetime import datetime

    import numpy as np
    import pandas as pd

    from quant_hub.data.sources import BasisUnavailableError
    from quant_hub.data.types import PriceBasis, PriceHistory
    from quant_hub.services.market_service import MarketService

    class Source:
        name = "file"

        def get_history(self, symbol, start, end, basis):
            if symbol == "SPY" and stored == "traded" and basis is PriceBasis.ADJUSTED:
                raise BasisUnavailableError("SPY was imported with traded prices only")
            index = pd.bdate_range("2026-01-02", "2026-04-30")
            closes = np.linspace(10, 12, len(index)) if symbol == "AAA" else \
                np.linspace(400, 420, len(index))
            return PriceHistory(symbol, "file", pd.DataFrame(
                {"open": closes, "high": closes, "low": closes, "close": closes,
                 "volume": np.full(len(index), 1e6)}, index=index), basis)

        def get_quote(self, symbol):
            raise NotImplementedError

    service.import_activity(write(tmp_path, "march.csv", HEADER
                                  + "2026-02-27,Brokerage,deposit,,,,,,1000.00\n" + MARCH[len(HEADER):]))
    report, missing = service.held(MarketService([Source()]), "file", now=datetime(2026, 5, 1))
    assert "SPY" not in missing
    assert report.market is not None and report.market.symbol == "SPY"
    assert report.market_basis is PriceBasis(basis)
