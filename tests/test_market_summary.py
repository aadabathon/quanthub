"""Every US stock's day and its movers (S3, MOST): the change across a split,
the market cap, the lists, the providers' parsing, the store, and the
service, on fakes."""
import sqlite3
from datetime import date, datetime, time

import pytest

from quant_hub.data.filings import profile_from_submissions
from quant_hub.data.market_summary import (
    DOLLAR_VOLUME,
    EVERYTHING,
    GAINERS,
    LOSERS,
    MOST_ACTIVE,
    STOCKS,
    STOCKS_AND_FUNDS,
    DayRow,
    Session,
    ShareCount,
    Split,
    TickerInfo,
    annotate,
    change,
    dollar_volume,
    latest_counts,
    market_cap,
    rank,
    recent_periods,
    share_counts,
    sic_division,
    split_factor,
)
from quant_hub.providers.massive import MassiveError, MassiveUnreachable
from quant_hub.providers.sec_edgar import SecClient
from quant_hub.services.market_summary import NEW_YORK, MarketSummaryService, fatal
from quant_hub.services.massive_source import years_before
from quant_hub.storage.fundamentals_store import FundamentalsStore
from quant_hub.storage.market_store import MarketStore
from quant_hub.storage.schema import SCHEMA_VERSION, prepare_store
from test_filings import Opener, submissions
from test_massive import Server, client

DAY, BEFORE = date(2026, 11, 27), date(2026, 11, 25)       # Thanksgiving between


def row(ticker, close, volume=1e6, vwap=None):
    return DayRow(ticker, close, close, close, close, volume, vwap, 100)


# ------------------------------------------------------------------ change
def test_a_change_across_a_forward_a_reverse_and_two_splits():
    forward = change(110.0, 400.0, BEFORE, DAY, [Split("X", DAY, 1, 4)])
    assert (forward.previous, forward.value) == (100.0, 10.0)
    assert forward.pct == pytest.approx(0.10)
    assert forward.note == ("from 400 on 2026-11-25; 4-for-1 split on 2026-11-27, so 100 on "
                            "today's scale")
    reverse = change(4.5, 0.5, BEFORE, DAY, [Split("X", DAY, 10, 1)])
    assert reverse.previous == 5.0 and reverse.pct == pytest.approx(-0.10)
    two = [Split("X", date(2026, 11, 26), 1, 2), Split("X", DAY, 1, 3)]
    assert change(12.0, 60.0, BEFORE, DAY, two).previous == pytest.approx(10.0)
    outside = [Split("X", BEFORE, 1, 2), Split("X", date(2026, 11, 30), 1, 2)]
    assert split_factor(outside, BEFORE, DAY) == 1.0
    assert change(12.0, 10.0, BEFORE, DAY, outside).note == "from 10 on 2026-11-25"


def test_a_change_needs_the_previous_close():
    assert change(10.0, None, BEFORE, DAY).note == ("no close on 2026-11-25: a new listing, or "
                                                     "no trades that day")
    assert change(10.0, 9.0, None, DAY).note == "no previous session stored"
    assert change(10.0, None, BEFORE, DAY).pct is None


# -------------------------------------------------------------- market cap
def test_market_cap_across_a_split_and_why_there_is_none():
    info = TickerInfo("X", "X Corp", "CS", "XNAS", 1)
    count = ShareCount(1, date(2026, 10, 20), 1e9)
    cap = market_cap(50.0, DAY, info, count, [Split("X", date(2026, 11, 2), 1, 2)])
    assert cap.value == pytest.approx(50.0 * 2e9)
    assert cap.note == "50.00 × 2,000,000,000 shares (cover page, 2026-10-20, scaled across a " \
                       "split by 2)"
    assert market_cap(50.0, DAY, info, count).value == 5e10
    adr = TickerInfo("Y", "Y plc", "ADRC", "XNYS", 2)
    assert market_cap(50.0, DAY, adr, count).note.startswith("an ADR")
    assert market_cap(50.0, DAY, info, count, classes=2).note.startswith(
        "the filer lists 2 share classes")
    stale = ShareCount(1, date(2025, 10, 1), 1e9)
    assert market_cap(50.0, DAY, info, stale).note == ("the latest count is from 2025-10-01, "
                                                       "422 days before")
    assert market_cap(50.0, DAY, None, count).note == "not in the stored ticker list"
    assert market_cap(50.0, DAY, TickerInfo("X", "X"), count).note == "no CIK in the ticker list"
    assert market_cap(50.0, DAY, info, None).value is None


def test_dollar_volume_uses_the_vwap():
    assert dollar_volume(row("X", 10.0, 1000, vwap=9.5)) == 9500.0
    assert dollar_volume(row("X", 10.0, 1000)) == 10000.0


# ------------------------------------------------------------------- lists
def session(rows, previous, tickers, counts=None, splits=None):
    return Session(DAY, BEFORE, tuple(rows), previous, tickers, counts or {}, splits or {})


TICKERS = {"AAA": TickerInfo("AAA", "Alpha", "CS", "XNAS", 1),
           "BBB": TickerInfo("BBB", "Beta", "CS", "XNYS", 2),
           "CCC": TickerInfo("CCC", "Gamma", "CS", "XNAS", 3),
           "ETF": TickerInfo("ETF", "A Fund", "ETF", "ARCX", None),
           "WWW": TickerInfo("WWW", "A Warrant", "WARRANT", "XNAS", None),
           "NEW": TickerInfo("NEW", "New Listing", "CS", "XNAS", 4)}
COUNTS = {1: ShareCount(1, date(2026, 10, 1), 1e9), 2: ShareCount(2, date(2026, 10, 1), 1e8),
          3: ShareCount(3, date(2026, 10, 1), 1e7), 4: ShareCount(4, date(2026, 10, 1), 1e9)}


def movers():
    rows = [row("AAA", 100.0, 5e6), row("BBB", 50.0, 9e6), row("CCC", 10.0, 9e6),
            row("ETF", 400.0, 2e7), row("WWW", 1.0, 5e7), row("NEW", 20.0, 1e6)]
    previous = {"AAA": 90.0, "BBB": 50.0, "CCC": 12.5, "ETF": 396.0, "WWW": 0.5}
    return annotate(session(rows, previous, TICKERS, COUNTS))


def test_the_lists_rank_and_break_ties_by_dollar_volume():
    every = movers()
    tickers = lambda ms: [m.ticker for m in ms]                         # noqa: E731
    assert tickers(rank(every, MOST_ACTIVE, universe=EVERYTHING)) == [
        "WWW", "ETF", "BBB", "CCC", "AAA", "NEW"]      # BBB before CCC: more dollars
    assert tickers(rank(every, DOLLAR_VOLUME, universe=EVERYTHING))[:3] == ["ETF", "AAA", "BBB"]
    assert tickers(rank(every, GAINERS, universe=EVERYTHING)) == ["WWW", "AAA", "ETF", "BBB",
                                                                  "CCC"]   # NEW: no change
    assert tickers(rank(every, LOSERS, universe=EVERYTHING))[:2] == ["CCC", "BBB"]
    with pytest.raises(ValueError, match="the list is one of"):
        rank(every, "Biggest", universe=EVERYTHING)


def test_the_filters_universe_cap_and_count():
    every = movers()
    tickers = lambda ms: {m.ticker for m in ms}                         # noqa: E731
    assert tickers(rank(every, MOST_ACTIVE, universe=STOCKS)) == {"AAA", "BBB", "CCC", "NEW"}
    assert "ETF" in tickers(rank(every, MOST_ACTIVE, universe=STOCKS_AND_FUNDS))
    assert "WWW" not in tickers(rank(every, MOST_ACTIVE, universe=STOCKS_AND_FUNDS))
    # caps: AAA 100B, BBB 5B, CCC 100M, NEW 20B; the ETF has none
    assert tickers(rank(every, MOST_ACTIVE, universe=EVERYTHING, min_cap=2e9)) == {
        "AAA", "BBB", "NEW"}
    assert tickers(rank(every, MOST_ACTIVE, universe=EVERYTHING, max_cap=1e10)) == {"BBB", "CCC"}
    assert len(rank(every, MOST_ACTIVE, count=2, universe=EVERYTHING)) == 2


def test_frames_periods_and_sic_divisions():
    assert recent_periods(date(2026, 12, 2)) == ["CY2026Q4I", "CY2026Q3I", "CY2026Q2I",
                                                 "CY2026Q1I", "CY2025Q4I"]
    doc = {"ccp": "CY2025Q3I", "data": [
        {"accn": "0001193125-25-256321", "cik": 789019, "end": "2025-10-23",
         "entityName": "MICROSOFT CORPORATION", "loc": "US-WA", "val": 7432377655},
        {"cik": 1, "end": "bad", "val": 1}]}
    (msft,) = share_counts(doc)
    assert (msft.cik, msft.end, msft.value, msft.period) == (789019, date(2025, 10, 23),
                                                             7432377655.0, "CY2025Q3I")
    newer = ShareCount(789019, date(2026, 10, 20), 7.43e9, period="CY2026Q4I")
    assert latest_counts([msft, newer])[789019] is newer
    assert (sic_division("7372"), sic_division("6022"), sic_division("")) == (
        "Services", "Finance", "")


# --------------------------------------------------------------- providers
def test_the_provider_reads_a_session_the_splits_and_the_ticker_list():
    server = Server(
        (200, {"status": "OK", "resultsCount": 2, "results": [
            {"T": "AAA", "o": 1, "h": 2, "l": 0.5, "c": 1.5, "v": 1000, "vw": 1.4, "n": 12},
            {"T": "BBB", "o": 3, "h": 3, "l": 3, "c": 3, "v": 10},
            {"T": "BAD"}]}),
        (200, {"status": "OK", "results": [
            {"ticker": "AAA", "execution_date": "2026-11-02", "split_from": 1, "split_to": 4,
             "adjustment_type": "forward_split"}],
               "next_url": "https://api.massive.com/stocks/v1/splits?cursor=2"}),
        (200, {"status": "OK", "results": [{"ticker": "BBB", "execution_date": "2026-11-03"}]}),
        (200, {"status": "OK", "results": [
            {"ticker": "AAA", "name": "Alpha", "type": "CS", "primary_exchange": "XNAS",
             "cik": "0000000001"}, {"name": "no ticker"}],
               "next_url": "https://api.massive.com/v3/reference/tickers?cursor=p2"}))
    massive = client(server)
    rows = massive.market_summary(DAY)
    assert [(r.ticker, r.vwap, r.trades) for r in rows] == [("AAA", 1.4, 12), ("BBB", None, None)]
    assert "/v2/aggs/grouped/locale/us/market/stocks/2026-11-27?adjusted=false" in \
        server.requests[0].full_url
    (split,) = massive.splits(date(2024, 11, 29))
    assert (split.ticker, split.split_from, split.split_to) == ("AAA", 1.0, 4.0)
    assert "execution_date.gte=2024-11-29" in server.requests[1].full_url
    infos, following = massive.tickers_page()
    assert infos == [TickerInfo("AAA", "Alpha", "CS", "XNAS", 1)]
    assert following == "https://api.massive.com/v3/reference/tickers?cursor=p2"
    assert "market=stocks" in server.requests[3].full_url
    with pytest.raises(MassiveError, match="outside"):
        massive.tickers_page("https://elsewhere.example/tickers")


def test_the_sec_client_fetches_a_frame():
    url = ("https://data.sec.gov/api/xbrl/frames/dei/EntityCommonStockSharesOutstanding/shares/"
           "CY2026Q3I.json")
    opener = Opener({url: {"ccp": "CY2026Q3I", "data": []}})
    sec = SecClient("Test Person test@example.com", opener=opener, sleep=lambda s: None)
    assert sec.frame("dei", "EntityCommonStockSharesOutstanding", "shares",
                     "CY2026Q3I")["ccp"] == "CY2026Q3I"
    assert opener.urls == [url]


# ------------------------------------------------------------------- store
def test_version_16_gains_the_market_tables_shaped_like_a_new_files(tmp_path):
    from test_schema import clock, seeded_store
    from test_schema import rows as sql_rows
    old, new = tmp_path / "old.db", tmp_path / "new.db"
    seeded_store(old, version=16)
    result = prepare_store(old, clock)
    assert (result.migrated_from, result.version) == (16, SCHEMA_VERSION) and result.backup.is_file()
    prepare_store(new, clock)
    MarketStore(new).close()
    sql = ("SELECT type, name, sql FROM sqlite_master WHERE name IN ('market_days', "
           "'market_fetches', 'stock_splits', 'market_tickers', 'sec_frames') ORDER BY name")
    shapes = [sql_rows(p, sql) for p in (old, new)]
    assert shapes[0] == shapes[1] and len(shapes[0]) == 5
    with sqlite3.connect(old) as conn:
        assert conn.execute("SELECT COUNT(*) FROM market_days").fetchone() == (0,)


def test_a_session_is_stored_whole_and_the_lists_are_upserted():
    store = MarketStore(":memory:")
    at = datetime(2026, 11, 28, 9, 0)
    store.save_session("massive", DAY, [row("AAA", 1.0), row("BBB", 2.0)], at)
    store.save_session("massive", DAY, [row("AAA", 1.5)], at)
    assert store.closes("massive", DAY) == {"AAA": 1.5}
    assert store.sessions("massive") == [DAY]
    assert store.coverage("massive").sessions == 1
    store.save_tickers("massive", [TickerInfo("OLD", "Gone")], datetime(2026, 11, 1))
    store.save_tickers("massive", [TickerInfo("AAA", "Alpha", "CS", "XNAS", 1)], at)
    assert store.finish_tickers("massive", at, at) == 1
    assert list(store.tickers("massive")) == ["AAA"]
    store.save_splits("massive", [Split("AAA", DAY, 1, 2)], at)
    store.save_splits("massive", [Split("AAA", DAY, 1, 4)], at)
    assert store.splits("massive")["AAA"] == (Split("AAA", DAY, 1, 4),)
    count = ShareCount(1, date(2026, 10, 1), 1e9, "a", "Alpha", "CY2026Q4I")
    store.save_frame("dei", "C", "shares", "CY2026Q4I", [count], at)
    store.save_frame("dei", "C", "shares", "CY2026Q4I", [count], at)
    assert store.frame_rows("dei", "C", "shares") == [count]
    assert store.fetched("massive", "session", DAY.isoformat()) == at
    store.close()


# ----------------------------------------------------------------- service
class FakeMassive:
    """Two sessions with a split between them, a two-page ticker list, and
    a session not published yet."""

    def __init__(self, fail_after=None):
        self.calls = []
        self.fail_after = fail_after

    def _call(self, what):
        self.calls.append(what)
        if self.fail_after is not None and len(self.calls) > self.fail_after:
            raise MassiveUnreachable("couldn't reach Massive: offline")

    def market_summary(self, day):
        self._call(f"session {day}")
        closes = {BEFORE: {"AAA": 400.0, "BBB": 50.0}, DAY: {"AAA": 110.0, "BBB": 45.0}}
        return [row(t, c, 1e6, c) for t, c in closes.get(day, {}).items()]

    def splits(self, since):
        self._call(f"splits {since}")
        return [Split("AAA", DAY, 1, 4)]

    def tickers_page(self, url=None):
        self._call(f"tickers {url}")
        if url is None:
            return [TickerInfo("AAA", "Alpha", "CS", "XNAS", 1)], "page-2"
        return [TickerInfo("BBB", "Beta", "CS", "XNYS", 2)], None


class FreePlan(FakeMassive):
    """Massive's free plan at ``now`` on DAY: it refuses the day until 20:15
    New York (its help page; data/market_summary.py, as built)."""

    def __init__(self, now):
        super().__init__()
        self.now = now

    def market_summary(self, day):
        if day == DAY and self.now < time(20, 15):
            raise MassiveError(f"Massive returned HTTP 403 for {day}: not on your plan", 403)
        return super().market_summary(day)


class FakeSec:
    def __init__(self):
        self.periods = []

    def frame(self, taxonomy, concept, unit, period):
        self.periods.append(period)
        rows = [{"cik": 1, "end": "2026-10-20", "val": 1e9, "accn": "a"},
                {"cik": 2, "end": "2026-10-20", "val": 2e8, "accn": "b"}]
        return {"ccp": period, "data": rows if period == "CY2026Q4I" else []}


def service(store, massive=None, identity="Test Person test@example.com", sec=None,
            hour=21, minute=0, plan_days=10, fundamentals=None):
    return MarketSummaryService(
        store, massive, identity, fundamentals, sec_factory=lambda _i: sec or FakeSec(),
        now=lambda: datetime(2026, 11, 27, hour, minute, tzinfo=NEW_YORK), plan_days=plan_days)


def run_all(steps):
    """Run the steps as the page does, each in turn, with any found next."""
    queue, notes = list(steps), []
    while queue:
        step = queue.pop(0)
        result = step.run()
        notes.append(result.note)
        queue[:0] = result.more
    return notes


def test_the_sessions_follow_the_nyse_calendar():
    store = MarketStore(":memory:")
    svc = service(store, FakeMassive())
    assert svc.latest_session() == DAY                  # Friday after Thanksgiving, past 20:15
    assert service(store, hour=12).latest_session() == BEFORE
    assert svc.missing_sessions() == [DAY, BEFORE, date(2026, 11, 24), date(2026, 11, 23),
                                      date(2026, 11, 20), date(2026, 11, 19),
                                      date(2026, 11, 18), date(2026, 11, 17)]   # 10 days back
    store.save_session("massive", BEFORE, [row("AAA", 1.0)], datetime(2026, 11, 26))
    assert BEFORE not in svc.missing_sessions()


@pytest.mark.parametrize("plan", ["latest_steps", "backfill_steps"])
@pytest.mark.parametrize("now, newest", [(time(16, 30), BEFORE), (time(20, 14), BEFORE),
                                         (time(20, 15), DAY)])
def test_a_day_is_asked_for_once_the_free_plan_serves_it(plan, now, newest):
    # A refusal raises out of run_all here, and stops the page's chain (``fatal``).
    store = MarketStore(":memory:")
    svc = service(store, FreePlan(now), hour=now.hour, minute=now.minute)
    run_all(getattr(svc, plan)())
    assert svc.latest_session() == store.sessions("massive")[-1] == newest


@pytest.mark.parametrize("now", [
    datetime(2026, 12, 21, 12, 0, tzinfo=NEW_YORK),      # a Monday: the latest session is Friday's
    datetime(2026, 12, 21, 21, 0, tzinfo=NEW_YORK),      # that evening: Monday's own
    datetime(2026, 9, 8, 12, 0, tzinfo=NEW_YORK),        # the Tuesday after Labor Day
    datetime(2026, 12, 20, 12, 0, tzinfo=NEW_YORK)])     # a Sunday
def test_the_backfill_stays_within_the_plans_two_years(now):
    class TwoYears(FakeMassive):
        """The free plan refuses a day over two years before today
        (services/massive_source.py, How far back)."""

        def market_summary(self, day):
            if day < years_before(now.date(), 2):
                raise MassiveError(f"Massive returned HTTP 403 for {day}: not on your plan", 403)
            return [row("AAA", 1.0)]

    svc = MarketSummaryService(MarketStore(":memory:"), TwoYears(), now=lambda: now)
    run_all(svc.backfill_steps())                    # a refusal raises, and stops the page's chain
    assert svc.missing_sessions() == []


def test_fetch_latest_refreshes_stale_lists_then_new_sessions():
    store, massive, sec = MarketStore(":memory:"), FakeMassive(), FakeSec()
    svc = service(store, massive, sec=sec)
    steps = svc.latest_steps()
    assert [s.label for s in steps] == [
        "the ticker list, page 1", "the splits", *(f"the SEC's share counts, {p}" for p in
                                                   recent_periods(DAY)),
        "the session of 2026-11-25", "the session of 2026-11-27"]
    assert [s.spacing_s for s in steps][:3] == [12.5, 12.5, 0.0]
    notes = run_all(steps)
    assert notes[0] == "the ticker list, page 1: 1" and notes[1] == "the ticker list: 2 tickers"
    assert massive.calls[:2] == ["tickers None", "tickers page-2"]
    assert notes[-1] == "2026-11-27: 2 stocks"
    again = svc.latest_steps()                       # lists fresh, sessions stored
    assert [s.label for s in again] == ["the splits"]
    assert svc.fetch_session(date(2026, 11, 30)).note.startswith("2026-11-30: no rows yet")
    assert date(2026, 11, 30) not in store.sessions("massive")


def test_the_view_annotates_a_stored_session(tmp_path):
    store = MarketStore(":memory:")
    fundamentals = FundamentalsStore(":memory:")
    doc = submissions()
    doc.update(cik="0000000001", name="Alpha", sic="7372")
    fundamentals.save_submissions(profile_from_submissions(doc), [], datetime(2026, 11, 28))
    svc = service(store, FakeMassive(), fundamentals=fundamentals)
    run_all(svc.latest_steps())
    view = svc.view()
    assert (view.day, view.previous_day, view.sessions) == (DAY, BEFORE, (BEFORE, DAY))
    by = {m.ticker: m for m in view.movers}
    assert by["AAA"].change.pct == pytest.approx(110 / 100 - 1)      # 4-for-1 on the day
    assert by["AAA"].cap.value == pytest.approx(110 * 4e9)           # the count scaled too
    assert by["BBB"].cap.value == pytest.approx(45 * 2e8)
    assert view.sectors[1] == ("Services", "Services-Prepackaged Software")
    assert view.note == "" and view.missing == 6        # 8 sessions in 10 days, 2 stored
    with pytest.raises(ValueError, match="the session of 2026-11-20 isn't stored"):
        svc.view(date(2026, 11, 20))


def test_without_a_key_an_identity_or_the_session_before():
    store = MarketStore(":memory:")
    keyless = service(store, None, identity="")
    with pytest.raises(MassiveError, match=r"\[massive\] key"):
        keyless.latest_steps()
    with pytest.raises(ValueError, match="no sessions stored: press Fetch latest"):
        keyless.view()
    store.save_session("massive", DAY, [row("AAA", 1.0)], datetime(2026, 11, 28))
    view = keyless.view()
    assert view.note.startswith("the session before, 2026-11-25, isn't stored")
    assert "[sec] identity" in view.note and "no ticker list stored" in view.note
    assert not [s for s in service(store, FakeMassive(), identity="").list_steps()
                if "SEC" in s.label]
    assert fatal(MassiveUnreachable("offline")) and fatal(MassiveError("x", 403))
    assert not fatal(MassiveError("x", 429)) and not fatal(ValueError("x"))
