"""Daily chain snapshots (D63, D195): due only on trading days after 09:45 New
York, once per symbol per window (midday, near the close), with the wide
request; failures don't stop the rest; and which finished sessions lack them."""
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from quant_hub.data.options import OptionChain, OptionQuote
from quant_hub.services.chain_collector import (
    MIDDAY,
    NEAR_CLOSE,
    VARIANCE_REQUEST,
    ChainCollector,
    window,
)
from quant_hub.services.option_chains import ChainService
from quant_hub.storage.chain_store import ChainStore

NY = ZoneInfo("America/New_York")
MONDAY_10AM = datetime(2026, 11, 9, 10, 0, tzinfo=NY)


class FakeSource:
    name = "ibkr"

    def __init__(self, clock, failing=()):
        self.clock, self.failing, self.requests = clock, set(failing), []

    def get_chain(self, symbol, request):
        self.requests.append((symbol, request))
        if symbol in self.failing:
            raise TimeoutError(f"{symbol}: TWS didn't answer")
        as_of = self.clock["now"].astimezone().replace(tzinfo=None)    # the store's convention
        return OptionChain(symbol, "ibkr", as_of, 100.0, 0.04, 0.0, (
            OptionQuote("call", 100.0, 30.0, 2.0, 2.1), OptionQuote("put", 95.0, 30.0, 1.0, 1.1)))


@pytest.fixture
def setup():
    store = ChainStore(":memory:")
    clock = {"now": MONDAY_10AM}
    source = FakeSource(clock)
    collector = ChainCollector(ChainService([source], store), store, ["spx", "SPY", "spx"],
                               now=lambda: clock["now"])
    yield collector, source, clock, store
    store.close()


def test_a_trading_day_after_the_open_collects_each_symbol_once(setup):
    collector, source, _, store = setup
    assert collector.watchlist == ("SPX", "SPY") and collector.due() == ["SPX", "SPY"]
    outcomes = collector.run()
    assert [(o.symbol, o.ok, o.quotes) for o in outcomes] == [("SPX", True, 2), ("SPY", True, 2)]
    assert all(request is VARIANCE_REQUEST for _, request in source.requests)
    assert VARIANCE_REQUEST.k_range_sd == (-6.0, 3.0) and VARIANCE_REQUEST.strikes_per_expiry == 41
    assert collector.due() == [] and collector.run() == []          # a second connection: nothing
    assert len(store.snapshots()) == 2


@pytest.mark.parametrize("now", [
    datetime(2026, 11, 9, 9, 44, tzinfo=NY),       # before the quotes settle
    datetime(2026, 11, 8, 12, 0, tzinfo=NY),       # a Sunday
    datetime(2026, 11, 26, 12, 0, tzinfo=NY),      # Thanksgiving
])
def test_nothing_is_due_before_the_open_or_on_a_closed_day(setup, now):
    collector, _, clock, _ = setup
    clock["now"] = now
    assert collector.due() == []


def test_the_next_trading_day_is_due_again_and_the_evening_still_counts(setup):
    collector, _, clock, _ = setup
    collector.run()
    clock["now"] = datetime(2026, 11, 10, 20, 30, tzinfo=NY)        # Tuesday evening
    assert collector.due() == ["SPX", "SPY"]


def test_a_failed_symbol_is_reported_and_the_rest_still_run(setup):
    collector, source, _, _ = setup
    source.failing = {"SPX"}
    outcomes = {o.symbol: o for o in collector.run()}
    assert not outcomes["SPX"].ok and "didn't answer" in outcomes["SPX"].message
    assert outcomes["SPY"].ok
    assert collector.due() == ["SPX"]                               # retried on the next connection


def test_no_watchlist_or_no_live_source_means_nothing_to_do():
    store = ChainStore(":memory:")
    assert ChainCollector(ChainService([], store), store, ["SPX"]).due() == []
    assert ChainCollector(ChainService([FakeSource({"now": MONDAY_10AM})], store), store,
                          [], now=lambda: MONDAY_10AM).due() == []
    store.close()


# ------------------------------------------------------- two windows (D195)
@pytest.mark.parametrize("now, expected", [
    (datetime(2026, 11, 9, 9, 44, tzinfo=NY), None),
    (datetime(2026, 11, 9, 9, 45, tzinfo=NY), MIDDAY),
    (datetime(2026, 11, 9, 15, 14, tzinfo=NY), MIDDAY),
    (datetime(2026, 11, 9, 15, 15, tzinfo=NY), NEAR_CLOSE),
    (datetime(2026, 11, 9, 20, 0, tzinfo=NY), NEAR_CLOSE),
    (datetime(2026, 12, 24, 12, 14, tzinfo=NY), MIDDAY),          # closes at 13:00
    (datetime(2026, 12, 24, 12, 15, tzinfo=NY), NEAR_CLOSE),
    (datetime(2026, 12, 25, 12, 0, tzinfo=NY), None),
    (datetime(2026, 11, 9, 14, 45, tzinfo=ZoneInfo("America/Chicago")), NEAR_CLOSE),
])
def test_the_window_follows_new_york_and_that_days_close(now, expected):
    assert window(now) == expected


def test_each_window_collects_once(setup):
    collector, _, clock, store = setup
    collector.run()
    clock["now"] = datetime(2026, 11, 9, 14, 0, tzinfo=NY)
    assert collector.due() == []                                    # still midday
    clock["now"] = datetime(2026, 11, 9, 15, 45, tzinfo=NY)
    assert [o.ok for o in collector.run()] == [True, True]
    assert collector.due() == [] and len(store.snapshots("SPY")) == 2


def test_a_snapshot_from_before_the_quotes_settle_doesnt_count(setup):
    collector, source, clock, _ = setup
    clock["now"] = datetime(2026, 11, 9, 9, 35, tzinfo=NY)
    collector.collect("SPY")                                        # fetched by hand
    clock["now"] = MONDAY_10AM
    assert collector.due() == ["SPX", "SPY"]
    clock["now"] = datetime(2026, 11, 10, 7, 0, tzinfo=NY)
    assert collector.coverage().never == ("SPX", "SPY")             # nor for that day


# ------------------------------------------------------------ coverage (D195)
def test_coverage_names_the_sessions_and_symbols_that_are_missing(setup):
    collector, _, clock, _ = setup
    assert collector.coverage().missing == ()                       # nothing to count yet
    assert collector.coverage().never == ("SPX", "SPY")
    collector.collect("SPY")                                        # Monday the 9th
    clock["now"] = datetime(2026, 11, 11, 15, 45, tzinfo=NY)
    collector.run()                                                 # Wednesday: both
    clock["now"] = datetime(2026, 11, 13, 7, 0, tzinfo=NY)          # Friday, before the open
    found = collector.coverage()
    assert found.never == () and found.last_run is None
    # SPX counts from Wednesday, its first; Friday isn't finished.
    assert found.missing == ((date(2026, 11, 9), ()), (date(2026, 11, 10), ("SPY",)),
                             (date(2026, 11, 11), ()), (date(2026, 11, 12), ("SPX", "SPY")))
    assert found.complete == 2


def test_coverage_keeps_to_the_last_five_sessions_across_a_holiday(setup):
    collector, _, clock, _ = setup
    collector.run()
    clock["now"] = datetime(2026, 11, 30, 7, 0, tzinfo=NY)          # after Thanksgiving week
    assert [d for d, _ in collector.coverage().missing] == [
        date(2026, 11, d) for d in (20, 23, 24, 25, 27)]
