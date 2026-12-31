"""Massive's extras (X, D171): short volume, the free float, peers and IPOs.

On canned replies and synthetic stores, never Massive's live API or its
data (``docs/godel-x-design.md``, section 9):
1. the client: each endpoint's path and query, a reply parsed, a missing
   field read as None, the ratio as served;
2. short volume: the off-exchange share over S3's volume, over the stored
   bars without S3, and none without either;
3. the free float: a second fetch of one effective date stores one row, a
   new date another, and a fresh one isn't fetched again;
4. peers: a peer opens Ratio on the pair; "Overlay all" passes at most
   eight;
5. IPOs: each status; a pending offer fetched again as listed replaces its
   row; how it traded from synthetic sessions (a day, five, 21); "not
   stored" without a session; the EDGAR link with and without a CIK;
6. the store: the schema step from v22, shaped like a new file's.
The pages on an empty store, and their messages, are
``tests/test_guide_empty_states.py``'s; the guide's entry and F1 are
``tests/test_guide.py``'s and ``tests/test_guide_f1.py``'s.
"""

import os
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from quant_hub.data.filings import Filing
from quant_hub.data.free_float import FreeFloat
from quant_hub.data.ipos import (
    NOT_LISTED,
    NOT_STORED,
    Ipo,
    Session,
    due_sessions,
    edgar_url,
    in_window,
    traded,
)
from quant_hub.data.market_summary import DayRow, Split
from quant_hub.data.short_volume import ShortVolume, off_exchange_share, rows
from quant_hub.data.trading_calendar import trading_days
from quant_hub.providers.massive import SOURCE, MassiveError
from quant_hub.services.massive_extras import ExtrasService
from quant_hub.services.not_stored import NotStoredError
from quant_hub.storage.extras_store import ExtrasStore
from quant_hub.storage.fundamentals_store import FundamentalsStore
from quant_hub.storage.market_store import MarketStore
from quant_hub.storage.schema import SCHEMA_VERSION, prepare_store
from test_massive import KEY, Server, client

NOW = datetime(2026, 12, 16, 15, 0)
DAY1, DAY2, DAY3 = date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3)


def volume_row(day: str, short: float, total: float, **extra) -> dict:
    return {"date": day, "ticker": "MSFT", "short_volume": short, "total_volume": total,
            "exempt_volume": 10.0, "short_volume_ratio": round(100 * short / total, 2), **extra}


def ipo_row(ticker: str, status: str, **extra) -> dict:
    row = {"ticker": ticker, "ipo_status": status, "issuer_name": f"{ticker} Inc.",
           "security_type": "CS", "primary_exchange": "XNAS", "currency_code": "USD"}
    row.update(extra)
    return row


# ------------------------------------------------------------------ client
class TestClient:
    def test_short_volume_is_one_ticker_oldest_first_with_the_ratio_as_served(self):
        server = Server((200, {"status": "OK", "results": [
            volume_row("2026-12-02", 300.5, 1000.0), volume_row("2026-12-01", 250.0, 900.0),
            {"date": "2026-12-03", "ticker": "MSFT"}]}))      # no volumes: left out
        days = client(server).short_volume("MSFT")
        url = server.requests[0].full_url
        assert "/stocks/v1/short-volume?" in url and "ticker=MSFT" in url and KEY not in url
        assert [d.day for d in days] == [DAY1, DAY2]
        assert days[1].short == 300.5 and days[1].ratio == 30.05 and days[1].exempt == 10.0

    def test_a_missing_field_is_none(self):
        server = Server((200, {"status": "OK", "results": [
            {"date": "2026-12-01", "short_volume": 5, "total_volume": 20}]}))
        found = client(server).short_volume("MSFT")[0]
        assert (found.exempt, found.ratio) == (None, None)

    def test_the_free_float_is_the_latest_or_none(self):
        server = Server((200, {"status": "OK", "results": [
            {"ticker": "MSFT", "free_float": 1.5e9, "free_float_percent": 92.25,
             "effective_date": "2026-11-04"}]}),
                        (200, {"status": "OK", "results": []}))
        made = client(server)
        assert made.free_float("MSFT") == FreeFloat(date(2026, 11, 4), 1.5e9, 92.25)
        assert made.free_float("AAPL") is None
        assert "/stocks/vX/float?ticker=MSFT" in server.requests[0].full_url

    def test_related_tickers_keep_massives_order_without_the_ticker_or_repeats(self):
        server = Server((200, {"status": "OK", "ticker": "MSFT", "results": [
            {"ticker": "AAPL"}, {"ticker": "msft"}, {"ticker": "BBB"}, {"ticker": "AAPL"}, {}]}))
        assert client(server).related("MSFT") == ["AAPL", "BBB"]
        assert server.requests[0].full_url.endswith("/v1/related-companies/MSFT")

    def test_ipos_ask_by_listing_date_or_by_one_status(self):
        server = Server((200, {"status": "OK", "results": [
            ipo_row("AAA", "history", listing_date="2026-06-01", final_issue_price=10,
                    lowest_offer_price=9, highest_offer_price=11, total_offer_size=1e8,
                    isin="US0000000001", us_code="000000001"),
            {"ticker": "NOSTAT"}]}),                    # no status: left out
                        (200, {"status": "OK", "results": [ipo_row("BBB", "pending")]}))
        made = client(server)
        listed = made.ipos(listed_since=date(2024, 12, 16))
        pending = made.ipos(status="pending")
        first, second = (r.full_url for r in server.requests)
        assert "/vX/reference/ipos?" in first and "listing_date.gte=2024-12-16" in first
        assert "ipo_status" not in first and "limit=1000" in first
        assert "ipo_status=pending" in second and "listing_date" not in second.split("sort")[0]
        offer = listed[0]
        assert (offer.ticker, offer.status, offer.listing_date, offer.final, offer.low,
                offer.high, offer.offer_size) == ("AAA", "history", date(2026, 6, 1), 10.0,
                                                  9.0, 11.0, 1e8)
        assert offer.key == "US0000000001" and offer.kind_name == "Common stock"
        assert [p.ticker for p in pending] == ["BBB"] and pending[0].listing_date is None


# -------------------------------------------------------------------- data
class TestShortVolume:
    def test_the_off_exchange_share_is_finras_total_over_the_days_volume(self):
        days = [ShortVolume(DAY1, 40.0, 1.0, 100.0, 40.0),
                ShortVolume(DAY2, 30.0, None, 90.0, 33.33)]
        out = rows(days, {DAY1: 250.0})
        assert out[0].off_exchange == pytest.approx(0.4)
        assert out[0].of_day == pytest.approx(40 / 250)    # φ × ratio ÷ 100
        assert out[0].of_day == pytest.approx(out[0].off_exchange * out[0].volume.ratio / 100)
        assert (out[1].consolidated, out[1].off_exchange, out[1].of_day) == (None, None, None)

    def test_no_share_without_a_positive_volume(self):
        assert off_exchange_share(10.0, 0.0) is None and off_exchange_share(10.0, None) is None


class TestIpos:
    def offer(self, **fields) -> Ipo:
        base = {"ticker": "NEWC", "issuer": "Newco", "status": "history",
                "listing_date": date(2026, 9, 1), "final": 20.0}
        base.update(fields)
        return Ipo(**base)

    def test_due_sessions_count_the_listing_day_as_the_first(self):
        due = due_sessions(date(2026, 9, 1), date(2026, 12, 31))
        assert len(due) == 21 and due[0] == date(2026, 9, 1)
        assert due == tuple(trading_days(date(2026, 9, 1), date(2026, 10, 30))[:21])
        assert due_sessions(date(2026, 9, 1), date(2026, 9, 2)) == (date(2026, 9, 1),
                                                                    date(2026, 9, 2))

    def test_how_it_traded_after_a_day_a_week_and_a_month(self):
        due = due_sessions(date(2026, 9, 1), date(2026, 12, 31))
        stored = {d: Session(20.0 + i, 21.0 + i, 1e6) for i, d in enumerate(due)}
        found = traded(self.offer(), stored, date(2026, 12, 31))
        assert found.first == Session(20.0, 21.0, 1e6) and found.note == ""
        assert found.changes[1] == pytest.approx(21 / 20 - 1)
        assert found.changes[5] == pytest.approx(25 / 20 - 1)
        assert found.changes[21] == pytest.approx(41 / 20 - 1)

    def test_not_stored_without_its_sessions_and_not_listed_before_listing(self):
        assert traded(self.offer(), {}, date(2026, 12, 31)).note == NOT_STORED
        assert traded(self.offer(), {}, date(2026, 12, 31)).first is None
        pending = self.offer(status="pending", listing_date=None)
        assert traded(pending, {}, date(2026, 12, 31)).note == NOT_LISTED
        ahead = self.offer(listing_date=date(2027, 1, 5))
        assert traded(ahead, {}, date(2026, 12, 31)).note == NOT_LISTED

    def test_a_missing_later_session_blanks_only_its_change(self):
        due = due_sessions(date(2026, 9, 1), date(2026, 12, 31))
        stored = {d: Session(20.0, 22.0, 1e6) for d in due[:10]}
        found = traded(self.offer(), stored, date(2026, 12, 31))
        assert found.changes[5] == pytest.approx(0.1) and found.changes[21] is None
        assert found.note == NOT_STORED and len(found.missing) == 11

    def test_no_change_without_a_final_price(self):
        due = due_sessions(date(2026, 9, 1), date(2026, 12, 31))
        stored = {d: Session(20.0, 22.0, 1e6) for d in due}
        found = traded(self.offer(final=None), stored, date(2026, 12, 31))
        assert found.first is not None and set(found.changes.values()) == {None}

    def test_the_key_falls_back_from_isin_to_cusip_to_ticker_and_issuer(self):
        assert self.offer(isin="US1", cusip="C1").key == "US1"
        assert self.offer(cusip="C1").key == "C1"
        assert self.offer().key == "NEWC|Newco"

    def test_the_window_takes_an_upcoming_offer_by_its_newest_date(self):
        today = date(2026, 12, 16)
        stale = self.offer(status="pending", listing_date=None, announced=date(2024, 3, 1),
                           last_updated=date(2025, 3, 1))
        assert not in_window(stale, "1Y", today) and in_window(stale, "2Y", today)
        fresh = self.offer(status="pending", listing_date=None, announced=date(2024, 3, 1),
                           last_updated=date(2026, 12, 1))
        assert in_window(fresh, "1M", today)
        assert in_window(self.offer(status="rumor", listing_date=None), "1M", today)  # undated
        assert not in_window(self.offer(listing_date=date(2026, 9, 1)), "1M", today)
        assert in_window(self.offer(listing_date=date(2026, 9, 1)), "1Y", today)
        assert in_window(self.offer(status="withdrawn", listing_date=None), "1M", today)

    def test_the_edgar_link_prefers_the_final_prospectus_then_a_registration(self):
        filings = [Filing("0001-26-000001", "S-1", "2026-07-01", primary_document="s1.htm"),
                   Filing("0001-26-000002", "424B4", "2026-08-30", primary_document="p.htm")]
        assert edgar_url(123, filings, "Newco").endswith("/123/000126000002/p.htm")
        assert edgar_url(123, filings[:1], "Newco").endswith("/123/000126000001/s1.htm")
        listed = edgar_url(123, [], "Newco")
        assert "action=getcompany" in listed and "CIK=123" in listed and "type=424B4" in listed
        searched = edgar_url(None, [], "Newco Holdings")
        assert "company=Newco+Holdings" in searched and "CIK" not in searched


# ------------------------------------------------------------------- store
class TestStore:
    def test_a_float_per_effective_date_and_a_refetch_of_one_stores_one(self, tmp_path):
        store = ExtrasStore(tmp_path / "s.db")
        store.save_free_float(SOURCE, "msft", FreeFloat(date(2026, 11, 4), 1e9, 90.0), NOW)
        store.save_free_float(SOURCE, "MSFT", FreeFloat(date(2026, 11, 4), 1e9, 90.0),
                              NOW + timedelta(days=8))
        assert len(store.free_floats(SOURCE, "MSFT")) == 1
        store.save_free_float(SOURCE, "MSFT", FreeFloat(date(2026, 12, 4), 1.1e9, 91.0), NOW)
        assert [f.effective for f, _ in store.free_floats(SOURCE, "MSFT")] == [
            date(2026, 12, 4), date(2026, 11, 4)]
        store.close()

    def test_related_lists_are_replaced_and_ipos_upserted_by_key(self, tmp_path):
        store = ExtrasStore(tmp_path / "s.db")
        store.save_related(SOURCE, "MSFT", ["AAPL", "BBB"], NOW)
        store.save_related(SOURCE, "MSFT", ["BBB"], NOW)
        assert store.related(SOURCE, "MSFT") == (["BBB"], NOW)
        assert store.related(SOURCE, "AAPL") is None
        pending = Ipo("NEWC", "Newco", "pending", isin="US9")
        store.save_ipos(SOURCE, [pending], NOW)
        listed = Ipo("NEWC", "Newco", "history", listing_date=date(2026, 12, 10), final=15.0,
                     isin="US9")
        store.save_ipos(SOURCE, [listed], NOW + timedelta(days=1))
        assert store.ipos(SOURCE) == [listed]
        assert store.ipos_fetched(SOURCE) == NOW + timedelta(days=1)
        store.close()

    def test_short_volume_is_upserted_by_day(self, tmp_path):
        store = ExtrasStore(tmp_path / "s.db")
        store.save_short_volume(SOURCE, "MSFT", [ShortVolume(DAY1, 1.5, None, 4.0, 37.5)], NOW)
        store.save_short_volume(SOURCE, "MSFT", [ShortVolume(DAY1, 2.0, 0.5, 4.0, 50.0),
                                                 ShortVolume(DAY2, 1.0, None, 4.0, 25.0)], NOW)
        assert store.short_volume(SOURCE, "MSFT") == [ShortVolume(DAY1, 2.0, 0.5, 4.0, 50.0),
                                                      ShortVolume(DAY2, 1.0, None, 4.0, 25.0)]
        assert store.short_volume_fetched(SOURCE, "MSFT") == NOW
        assert store.short_volume_fetched(SOURCE, "AAPL") is None
        store.close()


def test_version_22_gains_the_extras_tables_shaped_like_a_new_files(tmp_path):
    from test_schema import clock, seeded_store
    from test_schema import rows as sql_rows
    old, new = tmp_path / "old.db", tmp_path / "new.db"
    seeded_store(old, version=22)
    result = prepare_store(old, clock)
    assert (result.migrated_from, result.version) == (22, SCHEMA_VERSION)
    assert result.backup.is_file()
    prepare_store(new, clock)
    ExtrasStore(new).close()
    sql = ("SELECT type, name, sql FROM sqlite_master WHERE name IN ('short_volume', "
           "'free_floats', 'related_tickers', 'ipos') ORDER BY name")
    shapes = [sql_rows(p, sql) for p in (old, new)]
    assert shapes[0] == shapes[1] and len(shapes[0]) == 4


# ----------------------------------------------------------------- service
class FakeMassive:
    """Massive's extras from canned values; records what was asked."""

    def __init__(self, volumes=(), floats=None, related=None, ipos=None, fail=False):
        self.volumes, self.floats = list(volumes), floats or {}
        self.related_lists, self.offers = related or {}, ipos or {}
        self.fail, self.asked = fail, []

    def _ask(self, what):
        self.asked.append(what)
        if self.fail:
            raise MassiveError("Massive returned HTTP 429 for the test")

    def short_volume(self, ticker):
        self._ask(("short_volume", ticker))
        return self.volumes

    def free_float(self, ticker):
        self._ask(("free_float", ticker))
        return self.floats.get(ticker)

    def related(self, ticker):
        self._ask(("related", ticker))
        return self.related_lists.get(ticker, [])

    def ipos(self, listed_since=None, status=None):
        self._ask(("ipos", status or "listed"))
        return self.offers.get(status or "listed", [])


class FakeWorkstation:
    def __init__(self, volumes=None):
        self.volumes = volumes

    def quoted_volumes(self, ticker):
        if self.volumes is None:
            return None, f"no stored daily bars for {ticker}"
        return self.volumes, f"{ticker}'s volume from IBKR's daily bars"


@pytest.fixture
def stores(tmp_path):
    db = tmp_path / "s.db"
    made = ExtrasStore(db), MarketStore(db), FundamentalsStore(db)
    yield made
    for store in made:
        store.close()


def service(stores, massive=None, volumes=None, now=NOW):
    extras, market, fundamentals = stores
    clock = [now]
    made = ExtrasService(extras, massive, market, fundamentals, FakeWorkstation(volumes),
                         now=lambda: clock[0])
    made.clock = clock
    return made


class TestService:
    def test_the_days_volume_comes_from_s3_then_the_bars_then_none(self, stores):
        _, market, _ = stores
        market.save_session(SOURCE, DAY1, [DayRow("MSFT", 1, 1, 1, 1, 250.0)], NOW)
        bars = pd.Series([180.0], index=pd.DatetimeIndex([pd.Timestamp(DAY2)]))
        massive = FakeMassive([ShortVolume(d, 40.0, None, 100.0, 40.0) for d in (DAY1, DAY2,
                                                                                DAY3)])
        data = service(stores, massive, bars).short_volume("msft", refresh=True)
        assert [r.consolidated for r in data.rows] == [250.0, 180.0, None]
        assert data.rows[0].off_exchange == pytest.approx(0.4)
        assert data.rows[2].off_exchange is None
        assert "S3's stored sessions for 1 days" in data.volume_note
        assert "IBKR's daily bars for 1" in data.volume_note
        assert "none stored for 1" in data.volume_note

    def test_bars_rescaled_by_a_split_give_no_off_exchange_share(self, stores):
        # 200 traded each day; a 10-for-1 on DAY3 has the bars say 2,000 before it.
        _, market, _ = stores
        market.save_splits(SOURCE, [Split("MSFT", DAY3, 1, 10)], NOW)
        market.save_session(SOURCE, DAY1, [DayRow("MSFT", 1, 1, 1, 1, 200.0)], NOW)
        bars = pd.Series([2000.0, 2000.0, 2000.0],
                         index=pd.DatetimeIndex([pd.Timestamp(d) for d in (DAY1, DAY2, DAY3)]))
        massive = FakeMassive([ShortVolume(DAY1, 40.0, None, 100.0, 40.0),
                               ShortVolume(DAY2, 40.0, None, 100.0, 40.0),
                               ShortVolume(DAY3, 400.0, None, 1000.0, 40.0)])
        data = service(stores, massive, bars).short_volume("MSFT", refresh=True)
        assert [r.off_exchange for r in data.rows] == [0.5, None, 0.5]       # not 5% on DAY2
        assert ("not from the daily bars for 1 before the split of 2026-12-03, which rescaled "
                "them, so their off-exchange share is blank") in data.volume_note
        assert "none stored" not in data.volume_note

    def test_short_volume_unstored_says_what_fetches_it(self, stores):
        with pytest.raises(NotStoredError, match="press Fetch from Massive"):
            service(stores).short_volume("MSFT")
        with pytest.raises(MassiveError, match="massive"):
            service(stores).short_volume("MSFT", refresh=True)       # no key
        # Massive answers with no days: fetching again wouldn't help.
        served = service(stores, FakeMassive()).short_volume("MSFT", refresh=True)
        assert (served.rows, served.note, served.volume_note) == ((), "", "")

    def test_a_failed_fetch_serves_the_stored_days_with_a_note(self, stores):
        made = service(stores, FakeMassive([ShortVolume(DAY1, 1.0, None, 2.0, 50.0)]))
        made.short_volume("MSFT", refresh=True)
        failing = service(stores, FakeMassive(fail=True))
        data = failing.short_volume("MSFT", refresh=True)
        assert len(data.rows) == 1 and "fetch failed" in data.note

    def test_a_fresh_float_and_fresh_peers_are_not_fetched_again(self, stores):
        massive = FakeMassive(floats={"MSFT": FreeFloat(date(2026, 11, 4), 1e9, 90.0)},
                              related={"MSFT": ["AAPL", "BBB"]})
        made = service(stores, massive)
        assert made.free_float("MSFT", refresh=True).latest.shares == 1e9
        assert made.peers("MSFT", refresh=True).tickers == ("AAPL", "BBB")
        made.clock[0] = NOW + timedelta(days=6)
        made.free_float("MSFT", refresh=True)
        made.peers("MSFT", refresh=True)
        assert massive.asked == [("free_float", "MSFT"), ("related", "MSFT")]
        made.clock[0] = NOW + timedelta(days=8)
        made.free_float("MSFT", refresh=True)
        made.peers("MSFT", refresh=True)
        assert massive.asked[-1] == ("free_float", "MSFT")        # peers: under 30 days
        made.clock[0] = NOW + timedelta(days=31)
        made.peers("MSFT", refresh=True)
        assert massive.asked[-1] == ("related", "MSFT")

    def test_none_from_massive_is_said_plainly(self, stores):
        made = service(stores, FakeMassive())
        with pytest.raises(ValueError, match="Massive has no free float for MSFT"):
            made.free_float("MSFT", refresh=True)
        with pytest.raises(ValueError, match="Massive lists no related tickers for MSFT"):
            made.peers("MSFT", refresh=True)
        with pytest.raises(NotStoredError, match="no peers stored for MSFT: press Fetch all"):
            service(stores).peers("MSFT")

    def test_ipos_fetch_the_listings_then_each_upcoming_status(self, stores):
        _, market, fundamentals = stores
        listed = Ipo("NEWC", "Newco", "history", listing_date=date(2026, 9, 1), final=20.0,
                     isin="US1")
        pending = Ipo("NEXT", "Nextco", "pending", isin="US2")
        massive = FakeMassive(ipos={"listed": [listed], "pending": [pending]})
        for i, day in enumerate(due_sessions(date(2026, 9, 1), NOW.date())[:5]):
            market.save_session(SOURCE, day, [DayRow("NEWC", 20, 23, 19, 21.0 + i, 1e6)], NOW)
        fundamentals.save_tickers({"NEWC": (4242, "Newco")}, NOW)
        view = service(stores, massive).ipos(refresh=True)
        assert [a for a in massive.asked] == [("ipos", "listed"), ("ipos", "rumor"),
                                              ("ipos", "pending"), ("ipos", "postponed")]
        by = {r.ipo.ticker: r for r in view.rows}
        assert by["NEWC"].traded.changes[5] == pytest.approx(25 / 20 - 1)
        assert by["NEWC"].traded.changes[21] is None and by["NEWC"].cik == 4242
        assert "CIK=4242" in by["NEWC"].url
        assert by["NEXT"].traded.note == NOT_LISTED and "company=Nextco" in by["NEXT"].url
        assert view.sessions == 5

    def test_an_upcoming_offer_massive_no_longer_lists_is_dropped(self, stores):
        def shown(view):
            return {r.ipo.key: r.ipo.status for r in view.rows}

        withdrawn = Ipo("GONE", "Goneco", "pending", announced=date(2026, 12, 1))
        unnumbered = Ipo("NEXT", "Nextco", "pending", announced=date(2026, 12, 1))
        waiting = Ipo("KEEP", "Keepco", "pending", isin="US9")
        old = Ipo("OLD", "Oldco", "history", listing_date=date(2024, 12, 2), isin="US8")
        massive = FakeMassive(ipos={"listed": [old], "pending": [withdrawn, unnumbered, waiting]})
        made = service(stores, massive)
        assert len(shown(made.ipos(refresh=True))) == 4
        # GONE is withdrawn; NEXT listed, now with an ISIN; OLD passed the two years.
        massive.offers = {"listed": [Ipo("NEXT", "Nextco", "history", isin="US7",
                                         listing_date=date(2026, 12, 10))], "pending": [waiting]}
        failing = FakeMassive(fail=True)
        assert len(shown(service(stores, failing).ipos(refresh=True))) == 4     # nothing dropped
        assert shown(made.ipos(refresh=True)) == {"US9": "pending", "US7": "history",
                                                  "US8": "history"}

    def test_ipos_unstored_says_what_fetches_them(self, stores):
        with pytest.raises(NotStoredError, match="no IPOs stored: press Fetch IPOs"):
            service(stores).ipos()


# -------------------------------------------------------------------- pages
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def extras_app(tmp_path):
    """SPY, QQQ and MSFT's bars, MSFT's extras and two offers, stored."""
    pytest.importorskip("PySide6")
    pytest.importorskip("pyqtgraph")
    pytest.importorskip("qtawesome")
    from quant_hub.app import create_app
    from quant_hub.config import AppConfig
    from quant_hub.storage.bar_store import BarStore, InstrumentKey
    from test_gui_smoke import _close
    db = tmp_path / "market_data.db"
    prepare_store(db)
    store = BarStore(db)
    days = pd.DatetimeIndex(trading_days(date(2025, 1, 2), date(2026, 12, 4)))
    for seed, symbol in enumerate(("SPY", "QQQ", "MSFT")):
        closes = 100 * np.exp(np.cumsum(np.random.default_rng(seed).normal(0, 0.01, len(days))))
        frame = pd.DataFrame({"open": closes, "high": closes, "low": closes, "close": closes,
                              "volume": np.full(len(days), 2e6)}, index=days)
        store.insert_bars(InstrumentKey(symbol), "ibkr", "1 day", frame)
    store.close()
    extras, market = ExtrasStore(db), MarketStore(db)
    extras.save_free_float(SOURCE, "MSFT", FreeFloat(date(2026, 11, 4), 1.5e9, 92.25), NOW)
    peers = ["QQQ", "SPY", "AAA", "BBB", "CCC", "DDD", "EEE", "FFF", "GGG"]
    extras.save_related(SOURCE, "MSFT", peers, NOW)
    extras.save_short_volume(SOURCE, "MSFT", [ShortVolume(d.date(), 4e5, 1e3, 1e6, 40.0)
                                              for d in days[-30:]], NOW)
    market.save_session(SOURCE, days[-1].date(), [DayRow("MSFT", 1, 1, 1, 1, 2.5e6)], NOW)
    listed = Ipo("NEWC", "Newco", "history", listing_date=days[-25].date(), final=10.0,
                 kind="CS", exchange="XNAS", isin="US1")
    spac = Ipo("SPAC", "Blank Check", "history", listing_date=days[-40].date(), final=10.0,
               kind="SP", exchange="XNYS", isin="US2")
    gone = Ipo("GONE", "Gone Corp", "withdrawn", kind="CS", isin="US3")
    extras.save_ipos(SOURCE, [listed, spac, gone], NOW)
    for i, d in enumerate(days[-25:-20]):
        market.save_session(SOURCE, d.date(), [DayRow("NEWC", 10, 13, 9, 11.0 + i, 5e5)], NOW)
    extras.close()
    market.close()
    app, window = create_app(AppConfig(db_path=db, default_symbol="SPY"), argv=["test"])
    window.show()
    yield app, window
    _close(app, window)


def _cells(table) -> list[list[str]]:
    return [[table.item(r, c).text() if table.item(r, c) else ""
             for c in range(table.columnCount())] for r in range(table.rowCount())]


def test_des_shows_the_free_float_beside_the_filed_one_and_the_peers(extras_app):
    from test_gui_smoke import wait_for
    app, window = extras_app
    page = window.show_page("Description")
    page.show_ticker("MSFT")
    wait_for(app, lambda: page.data is not None and page.data.ticker == "MSFT", 20)
    size = {row[0]: row[1] for row in _cells(page._size)}
    assert size["Free float (Massive)"] == "1.50B · 92.25%"
    assert size["Free float as of"] == "2026-11-04" and "Public float" in size
    row = list(size).index("Free float (Massive)")
    assert "5% or more" in page._size.item(row, 1).toolTip()
    assert page.peers[:3] == ["QQQ", "SPY", "AAA"] and len(page.peers) == 9


def test_a_peer_opens_ratio_on_the_pair_and_overlay_all_takes_eight(extras_app):
    from test_gui_smoke import wait_for
    app, window = extras_app
    page = window.show_page("Description")
    page.show_ticker("MSFT")
    wait_for(app, lambda: page.data is not None and page.data.peers.value is not None, 20)
    page.open_peer("QQQ")
    ratio = window.show_page("Ratio")
    wait_for(app, lambda: ratio._result is not None
             and ratio._result.request.numerator == "MSFT"
             and ratio._result.request.denominator == "QQQ", 20)
    page = window.show_page("Description")
    page.overlay_all()
    overlay = window.show_page("Overlay")
    wait_for(app, lambda: overlay.result is not None
             and len(overlay.result.overlay.lines) == 3, 20)
    assert [p.current() for p in overlay._pickers[:3]] == ["MSFT", "QQQ", "SPY"]
    status = overlay._header._status.full_text()
    assert "not stored, so left out: AAA, BBB, CCC, DDD, EEE" in status   # eight asked, 3 stored
    assert "FFF" not in status                                             # past the eight


def test_the_tickers_left_out_are_named_on_their_own_overlay(extras_app):
    from test_gui_smoke import wait_for
    app, window = extras_app
    page = window.show_page("Overlay")
    wait_for(app, lambda: page.result is not None, 20)
    status = page._header._status.full_text
    page.select_tickers(["AAA", "BBB"])                       # neither stored
    wait_for(app, lambda: page.result is None, 20)
    assert status() == ("Not stored, so left out: AAA, BBB (sync their daily bars on the "
                        "Regression page)")
    page.select_series(["SPY"])                               # the next one leaves none out
    wait_for(app, lambda: page.result is not None, 20)
    assert status().startswith("1 series · ") and "left out" not in status()


def test_a_peer_synced_since_the_pages_opened_is_found(extras_app):
    from quant_hub.storage.bar_store import BarStore, InstrumentKey
    from test_gui_smoke import wait_for
    app, window = extras_app
    overlay, ratio = window.show_page("Overlay"), window.show_page("Ratio")
    wait_for(app, lambda: overlay.result is not None and ratio._result is not None, 20)
    days = pd.DatetimeIndex(trading_days(date(2025, 1, 2), date(2026, 12, 4)))
    closes = np.linspace(50.0, 60.0, len(days))
    store = BarStore(window._core.config.db_path)             # as Regression's Sync does
    store.insert_bars(InstrumentKey("AAA"), "ibkr", "1 day", pd.DataFrame(
        {"open": closes, "high": closes, "low": closes, "close": closes, "volume": closes},
        index=days))
    store.close()
    overlay.select_tickers(["MSFT", "AAA"])
    wait_for(app, lambda: [p.current() for p in overlay._pickers[:2]] == ["MSFT", "AAA"]
             and len(overlay.result.overlay.lines) == 2, 20)
    assert "left out" not in overlay._header._status.full_text()
    ratio.select_pair("MSFT", "AAA")
    wait_for(app, lambda: ratio._result.request.denominator == "AAA", 20)


def test_overlay_all_passes_at_most_eight():
    calls = []

    class Page:
        def select_tickers(self, tickers):
            calls.append(tickers)

    class Shell:
        def navigate(self, name):
            assert name == "Overlay"
            return Page()

    from quant_hub.data.overlay import MAX_SERIES
    from quant_hub.gui.pages.description import DescriptionPage
    from quant_hub.services.description import Part
    from quant_hub.services.massive_extras import PeersData

    class Data:
        ticker, identifier = "MSFT", "MSFT"
        peers = Part(PeersData("MSFT", tuple(f"P{i}" for i in range(12)), NOW))

    fake = type("Fake", (), {"_data": Data(), "_shell": Shell()})()
    DescriptionPage.overlay_all(fake)
    assert calls == [["MSFT", *[f"P{i}" for i in range(MAX_SERIES - 1)]]]


def test_si_shows_the_daily_short_volume_with_the_off_exchange_share(extras_app):
    from test_gui_smoke import wait_for
    app, window = extras_app
    page = window.show_page("Short interest")
    page.show_ticker("MSFT")
    wait_for(app, lambda: page.volume is not None, 20)
    table = _cells(page._volume_table)
    assert len(table) == 30 and table[0][4] == "40.00%"
    assert table[0][5] == "40.0%"                 # 1M of the session's 2.5M
    assert table[1][5] == "50.0%"                 # 1M of the bars' 2M
    assert "S3's stored sessions for 1 days" in page.volume.volume_note


def test_si_leaves_nothing_of_the_last_tickers_short_volume(extras_app):
    from test_gui_smoke import wait_for
    app, window = extras_app
    page = window.show_page("Short interest")
    page.show_ticker("MSFT")
    wait_for(app, lambda: page.volume is not None, 20)
    assert page._volume_card.subtitle.full_text().startswith("30 of 30 days stored")
    page.show_ticker("QQQ")                       # none stored
    wait_for(app, lambda: page.volume is None, 20)
    assert page._volume_card.subtitle.full_text() == "FINRA's daily file, from Massive"
    assert page._ratio_tile._value.full_text() == "—" and page._volume_table.rowCount() == 0
    # Fetched, and Massive has none: the card says that, not "press Fetch" again.
    page._extras._client = FakeMassive()
    page.show(refresh=True)
    wait_for(app, lambda: page.volume is not None, 20)
    assert page._volume_empty._title.text() == "No short volume for QQQ"


def test_a_session_that_hasnt_happened_isnt_called_not_stored(extras_app):
    from quant_hub.services.massive_extras import IpoRow
    app, window = extras_app
    page = window.show_page("IPO")
    today = date(2026, 12, 16)

    def cells(listed: date, stored: dict):
        offer = Ipo("NEWC", "Newco", "history", listing_date=listed, final=10.0)
        texts, tips = page._cells(IpoRow(offer, traded(offer, stored, today), None, ""))
        return [t[0] if isinstance(t, tuple) else t for t in texts[7:]], tips[8:]

    # Two sessions so far, none stored: only the first is due.
    texts, tips = cells(date(2026, 12, 15), {})
    assert texts == ["not stored", "not stored", "—", "—"]
    assert tips == ["Not stored: Backfill two years on Movers",
                    *["That session hasn't happened yet"] * 2]
    # The first stored, the second not: still nothing to backfill for the week.
    texts, _tips = cells(date(2026, 12, 15), {date(2026, 12, 15): Session(10, 11, 1e6)})
    assert texts == ["$11.00", "+10.0%", "—", "—"]
    # A month on, all three are due.
    assert cells(date(2026, 11, 2), {})[0] == ["not stored"] * 4


def test_ipo_lists_the_offers_how_each_traded_and_opens_its_rows(extras_app):
    from test_gui_smoke import wait_for
    app, window = extras_app
    page = window.show_page("IPO")
    wait_for(app, lambda: page.view is not None, 20)
    shown = {r.ipo.ticker: r for r in page.shown}
    assert set(shown) == {"NEWC", "SPAC"}                     # withdrawn: set aside
    newc = shown["NEWC"]
    assert newc.traded.changes[1] == pytest.approx(0.1)
    assert newc.traded.changes[5] == pytest.approx(0.5) and newc.traded.changes[21] is None
    cells = {row[0]: row for row in _cells(page._table)}
    assert cells["NEWC"][8] == "+10.0%" and cells["NEWC"][10] == "not stored"
    assert cells["NEWC"][7] == "$11.00" and cells["SPAC"][7] == "not stored"
    assert page._table.item(0, 0).toolTip().startswith("NEWC on Nasdaq")
    page._status.select._choose("Everything")         # as a click does
    wait_for(app, lambda: {r.ipo.ticker for r in page.shown} == {"NEWC", "SPAC", "GONE"})
    page._kind.select._choose("SPAC")
    wait_for(app, lambda: [r.ipo.ticker for r in page.shown] == ["SPAC"])
    opened = []
    page._open_url = opened.append
    page._table.selectRow(0)
    page.open_selected()
    assert opened and "company=Blank+Check" in opened[0]
    page.open_description(0)
    assert window._active == "Description"
