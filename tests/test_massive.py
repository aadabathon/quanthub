"""Massive's daily bars (D97): the client, the dividend adjustment, the cache."""

import io
import json
import urllib.error
from datetime import UTC, date, datetime, timedelta

import pandas as pd
import pytest

from quant_hub.data.sources import SourceOfflineError
from quant_hub.data.trading_calendar import trading_days
from quant_hub.data.types import PriceBasis
from quant_hub.providers.massive import (
    Bar,
    Dividend,
    MassiveClient,
    MassiveError,
    MassiveUnreachable,
)
from quant_hub.services.cached_source import CachedSource
from quant_hub.services.massive_source import (
    MassiveSource,
    dividend_adjusted,
    years_before,
)
from quant_hub.storage.bar_store import BarStore

KEY = "k" * 32


def ms(day: str) -> int:
    """Midnight in New York, as Massive stamps a daily bar (05:00 UTC in winter)."""
    return int(datetime.fromisoformat(f"{day}T05:00:00").replace(tzinfo=UTC).timestamp() * 1000)


def bar_rows(days_closes, scale=1.0):
    return [{"t": ms(d), "o": c * scale, "h": c * scale, "l": c * scale, "c": c * scale,
             "v": 1000, "n": 10} for d, c in days_closes]


class Server:
    """Answers each request from a list of (status, body) and records it."""

    def __init__(self, *replies):
        self.replies, self.requests = list(replies), []

    def __call__(self, request, timeout):
        self.requests.append(request)
        status, body = self.replies.pop(0)
        if status == "down":
            raise urllib.error.URLError("no route to host")
        if status != 200:
            raise urllib.error.HTTPError(request.full_url, status, "err", {}, io.BytesIO(b"{}"))
        return io.BytesIO(json.dumps(body).encode())


def client(server, sleeps=None):
    clock = iter(range(0, 1000, 1))
    return MassiveClient(KEY, opener=server, sleep=(sleeps.append if sleeps is not None
                                                    else lambda s: None),
                         clock=lambda: float(next(clock)))


class TestClient:
    def test_bars_are_read_by_session_and_the_key_stays_out_of_urls(self):
        server = Server((200, {"status": "OK", "results": bar_rows([("2026-11-19", 10.0),
                                                                    ("2026-11-20", 11.0)])}))
        bars = client(server).bars("AAA", date(2026, 11, 19), date(2026, 11, 20))
        assert [(b.day, b.close) for b in bars] == [(date(2026, 11, 19), 10.0),
                                                    (date(2026, 11, 20), 11.0)]
        request = server.requests[0]
        assert "/v2/aggs/ticker/AAA/range/1/day/2026-11-19/2026-11-20" in request.full_url
        assert "adjusted=true" in request.full_url and KEY not in request.full_url
        assert request.get_header("Authorization") == f"Bearer {KEY}"

    def test_a_summer_session_keeps_its_date(self):
        row = {"t": int(datetime(2026, 7, 2, 4, tzinfo=UTC).timestamp() * 1000),
               "o": 1, "h": 1, "l": 1, "c": 1, "v": 0}
        server = Server((200, {"status": "OK", "results": [row]}))
        (bar,) = client(server).bars("AAA", date(2026, 7, 2), date(2026, 7, 2))
        assert bar.day == date(2026, 7, 2)

    def test_pages_are_followed_and_requests_paced(self):
        sleeps = []
        page2 = "https://api.massive.com/v2/aggs/ticker/AAA/range/1/day/x/y?cursor=abc"
        server = Server((200, {"status": "OK", "results": bar_rows([("2026-11-19", 10.0)]),
                               "next_url": page2}),
                        (200, {"status": "OK", "results": bar_rows([("2026-11-20", 11.0)])}))
        bars = client(server, sleeps).bars("AAA", date(2026, 11, 1), date(2026, 11, 20))
        assert len(bars) == 2 and server.requests[1].full_url == page2
        assert sleeps == [pytest.approx(11.5)]          # 12.5 s apart, 1 s already gone

    def test_a_next_page_elsewhere_is_refused(self):
        server = Server((200, {"status": "OK", "results": [], "next_url": "https://evil.test/x"}))
        with pytest.raises(MassiveError, match="outside"):
            client(server).bars("AAA", date(2026, 11, 1), date(2026, 11, 20))

    @pytest.mark.parametrize("status, message", [(401, "check \\[massive\\] key"),
                                                 (429, "rate limit"), (500, "HTTP 500")])
    def test_a_refusal_says_what_to_do_without_the_key(self, status, message):
        with pytest.raises(MassiveError, match=message) as caught:
            client(Server((status, None))).bars("AAA", date(2026, 11, 1), date(2026, 11, 2))
        assert KEY not in str(caught.value)

    def test_no_answer_is_unreachable(self):
        with pytest.raises(MassiveUnreachable):
            client(Server(("down", None))).bars("AAA", date(2026, 11, 1), date(2026, 11, 2))

    def test_a_reply_that_isnt_ok_is_refused(self):
        with pytest.raises(MassiveError, match="status 'ERROR'"):
            client(Server((200, {"status": "ERROR"}))).bars("AAA", date(2026, 11, 1),
                                                            date(2026, 11, 2))

    def test_dividends(self):
        server = Server((200, {"status": "OK", "results": [
            {"ex_dividend_date": "2026-11-20", "cash_amount": 1.0,
             "split_adjusted_cash_amount": 0.5, "ticker": "AAA"}]}))
        (d,) = client(server).dividends("AAA", date(2026, 1, 1), date(2026, 11, 24))
        assert d == Dividend(date(2026, 11, 20), 0.5)
        url = server.requests[0].full_url
        assert "/stocks/v1/dividends?ticker=AAA" in url and "ex_dividend_date.lte=2026-11-24" in url

    def test_a_key_that_cant_be_one_is_refused(self):
        with pytest.raises(MassiveError, match=r"\[massive\] key"):
            MassiveClient("short")


def bars(days_closes):
    return [Bar(date.fromisoformat(d), c, c, c, c, 100.0) for d, c in days_closes]


class TestDividendAdjustment:
    def test_a_dividend_scales_every_earlier_price(self):
        traded = bars([("2026-11-18", 100.0), ("2026-11-19", 100.0), ("2026-11-20", 99.0)])
        adjusted = dividend_adjusted(traded, [Dividend(date(2026, 11, 20), 1.0)])
        f = 1 - 1.0 / 100.0
        assert [b.close for b in adjusted] == [pytest.approx(100 * f), pytest.approx(100 * f),
                                               99.0]
        # The return across the ex-date carries the dividend: (99 + 1) / 100 - 1 = 0.
        assert adjusted[2].close / adjusted[1].close - 1 == pytest.approx(0.0)

    def test_a_split_after_a_dividend_keeps_the_factor_on_one_scale(self):
        # $1.00 paid before a later 2:1 split: on today's scale, $0.50 on a $50 close.
        traded = bars([("2026-11-17", 50.0), ("2026-11-18", 49.5), ("2026-11-19", 49.5)])
        adjusted = dividend_adjusted(traded, [Dividend(date(2026, 11, 18), 0.5)])
        assert adjusted[0].close == pytest.approx(50.0 * 0.99)      # 1 − 0.50 / 50, as 1 − 1/100
        assert adjusted[1].close == pytest.approx(49.5)

    def test_a_dividend_before_the_data_is_skipped_and_a_bad_one_refused(self):
        traded = bars([("2026-11-18", 100.0), ("2026-11-19", 100.0)])
        assert dividend_adjusted(traded, [Dividend(date(2026, 11, 18), 1.0)]) == traded
        with pytest.raises(MassiveError, match="not below"):
            dividend_adjusted(traded, [Dividend(date(2026, 11, 19), 150.0)])

    def test_a_dividend_not_yet_ex_changes_nothing(self):
        # Declared for after the last bar: today's prices stay on today's scale.
        traded = bars([("2026-11-23", 100.0), ("2026-11-24", 101.0)])
        assert dividend_adjusted(traded, [Dividend(date(2026, 12, 2), 1.0)]) == traded

    def test_payouts_on_one_ex_date_make_one_factor_from_their_sum(self):
        # MSFT closes at $1,000, then goes ex $100 and $200 on one day and closes
        # at $700: f = 1 - 300/1000 = 0.7, and the return is (700 + 300)/1000 - 1 = 0.
        ex = date.today() - timedelta(days=1)
        before = ex - timedelta(days=1)
        traded = [Bar(before, 900.0, 1100.0, 800.0, 1000.0, 5000.0),
                  Bar(ex, 700.0, 700.0, 700.0, 700.0, 6000.0)]
        first, second = dividend_adjusted(traded, [Dividend(ex, 100.0), Dividend(ex, 200.0)])
        assert first.close == pytest.approx(700.0) and second.close == pytest.approx(700.0)
        assert second.close / first.close - 1 == pytest.approx(0.0)
        assert (first.open, first.high, first.low) == pytest.approx((630.0, 770.0, 560.0))
        assert (first.volume, second.volume) == (5000.0, 6000.0)

    @pytest.mark.parametrize(("close", "first", "second", "total"), [
        (1000.0, 600.0, 400.0, "1000.0"),
        (1000.0, 600.0, 500.0, "1100.0"),
        (0.80, 0.10, 0.70, "0.8"),
    ])
    def test_payouts_together_at_or_above_the_close_before_are_refused(
            self, close, first, second, total):
        ex = date.today() - timedelta(days=1)
        traded = bars([((ex - timedelta(days=1)).isoformat(), close), (ex.isoformat(), close)])
        with pytest.raises(MassiveError, match=f"a dividend of {total} on .* not below"):
            dividend_adjusted(traded, [Dividend(ex, first), Dividend(ex, second)])

    def test_payouts_just_below_the_close_before_keep_a_positive_factor(self):
        ex = date.today() - timedelta(days=1)
        before = ex - timedelta(days=1)
        # The decimal difference is 4e-17, even though the float sum equals the close.
        traded = bars([(before.isoformat(), 0.30000000000000004), (ex.isoformat(), 0.10)])
        adjusted = dividend_adjusted(traded, [Dividend(ex, 0.10), Dividend(ex, 0.20)])
        assert adjusted[0].close == pytest.approx(4e-17, abs=0)

    def test_dividends_on_distinct_dates_keep_distinct_factors(self):
        day = [date.today() - timedelta(days=n) for n in (3, 2, 1)]
        traded = bars([(day[0].isoformat(), 1000.0), (day[1].isoformat(), 800.0),
                       (day[2].isoformat(), 600.0)])
        adjusted = dividend_adjusted(traded, [Dividend(day[1], 100.0), Dividend(day[2], 200.0)])
        # Factors 1 - 100/1000 = 0.9 and 1 - 200/800 = 0.75.
        assert [b.close for b in adjusted] == pytest.approx([1000 * 0.9 * 0.75, 800 * 0.75, 600.0])


class FakeClient:
    def __init__(self, unreachable=False):
        self.unreachable, self.calls = unreachable, []

    def bars(self, ticker, start, end):
        self.calls.append(("bars", start, end))
        if self.unreachable:
            raise MassiveUnreachable("couldn't reach Massive: offline")
        return [Bar(d.date(), 10.0, 10.0, 10.0, 10.0, 5.0) for d in pd.bdate_range(start, end)]

    def dividends(self, ticker, since, until):
        self.calls.append(("dividends", since, until))
        return [Dividend(date(2026, 11, 18), 0.2)]


class TestSource:
    def test_traded_is_one_request_and_adjusted_two(self):
        fake = FakeClient()
        source = MassiveSource(fake, today=lambda: date(2026, 11, 24))
        traded = source.fetch_bars("aaa", datetime(2026, 11, 16), datetime(2026, 11, 20))
        assert len(fake.calls) == 1 and traded["close"].iloc[0] == 10.0
        adjusted = source.fetch_bars("AAA", datetime(2026, 11, 16), datetime(2026, 11, 20),
                                     basis=PriceBasis.ADJUSTED)
        assert [c[0] for c in fake.calls[1:]] == ["bars", "dividends"]
        assert fake.calls[1][2] == date(2026, 11, 24)            # through today
        assert list(adjusted.index.date) == [date(2026, 11, d) for d in range(16, 21)]
        f = 1 - 0.2 / 10.0                                       # cash over the close before
        assert adjusted["close"].iloc[0] == pytest.approx(10.0 * f)
        assert adjusted["close"].iloc[-1] == pytest.approx(10.0)

    def test_unreachable_is_offline_so_the_store_can_answer(self):
        source = MassiveSource(FakeClient(unreachable=True))
        with pytest.raises(SourceOfflineError):
            source.fetch_bars("AAA", datetime(2026, 11, 16), datetime(2026, 11, 20))

    def test_cached_like_ibkr(self, tmp_path):
        store = BarStore(tmp_path / "s.db")
        cached = CachedSource(MassiveSource(FakeClient(), today=lambda: date(2026, 11, 24)),
                              store)
        history = cached.get_history("AAA", datetime(2026, 11, 2), datetime(2026, 11, 20))
        assert history.source == "massive" and len(history.frame) == 15
        store.close()

    def test_no_live_quote(self):
        from quant_hub.broker.types import NoMarketDataError
        with pytest.raises(NoMarketDataError, match="end of day"):
            MassiveSource(FakeClient()).get_quote("AAA")


def test_the_key_setting_adds_the_source(tmp_path):
    from quant_hub.config import AppConfig, load_config
    from quant_hub.core import build_core
    settings = tmp_path / "settings.toml"
    settings.write_text(f'[massive]\nkey = "{KEY}"\n', encoding="utf-8")
    config, problems = load_config(settings)
    assert problems == [] and config.massive_key == KEY
    settings.write_text('[massive]\nkey = "x"\n', encoding="utf-8")
    assert any("Massive API key" in p for p in load_config(settings)[1])
    core = build_core(AppConfig(db_path=tmp_path / "s.db", ibkr_enabled=False, massive_key=KEY))
    try:
        assert "massive" in core.market_service.source_names
    finally:
        core.shutdown()
    core = build_core(AppConfig(db_path=tmp_path / "t.db", ibkr_enabled=False))
    try:
        assert "massive" not in core.market_service.source_names
    finally:
        core.shutdown()


def test_todays_session_not_yet_published_is_no_bars_not_a_failure():
    class Refusing(FakeClient):
        def bars(self, ticker, start, end):
            raise MassiveError("Massive returned HTTP 403 for AAA: not on your plan", 403)

    source = MassiveSource(Refusing(), today=lambda: date(2026, 11, 25))
    today = source.fetch_bars("AAA", datetime(2026, 11, 25), datetime(2026, 11, 25, 13, 50))
    assert len(today) == 0
    with pytest.raises(MassiveError, match="403"):           # an older window is a real refusal
        source.fetch_bars("AAA", datetime(2026, 11, 2), datetime(2026, 11, 25))



class PlanClient(FakeClient):
    """Massive's free plan as it answered live (2026-11-28): a window wholly
    before two years back is refused (HTTP 403), and one that straddles
    that day comes back cut to it, with nothing said."""

    def __init__(self, today):
        super().__init__()
        self.today = today

    def bars(self, ticker, start, end):
        self.calls.append(("bars", start, end))
        first = years_before(self.today(), 2)
        if end < first:
            raise MassiveError(f"Massive returned HTTP 403 for {ticker}: not on your plan", 403)
        return [Bar(d.date(), 10.0, 10.0, 10.0, 10.0, 5.0)
                for d in pd.bdate_range(max(start, first), end)]


class TestThePlansLimit:
    """How far back (``services/massive_source.py``)."""

    def test_two_years_back_and_a_margin(self):
        source = MassiveSource(FakeClient(), today=lambda: date(2026, 11, 28))
        assert source.serves_from() == date(2024, 11, 30)
        leap = MassiveSource(FakeClient(), today=lambda: date(2028, 2, 29))
        assert leap.serves_from() == date(2026, 3, 2)                 # from 28 February
        longer = MassiveSource(FakeClient(), today=lambda: date(2026, 11, 28), plan_years=5)
        assert longer.serves_from() == date(2021, 11, 30)
        with pytest.raises(ValueError, match="plan_years"):
            MassiveSource(FakeClient(), plan_years=0)

    def test_a_window_before_it_is_refused_without_asking(self):
        fake = FakeClient()
        source = MassiveSource(fake, today=lambda: date(2026, 11, 28))
        with pytest.raises(MassiveError, match="serves daily bars from 2024-11-30 only"):
            source.fetch_bars("MSFT", datetime(2024, 11, 20), datetime(2024, 11, 25))
        assert fake.calls == []

    def test_a_straddling_window_is_asked_for_from_it(self):
        fake = FakeClient()
        source = MassiveSource(fake, today=lambda: date(2026, 11, 28))
        traded = source.fetch_bars("MSFT", datetime(2024, 11, 20), datetime(2024, 12, 6))
        assert fake.calls[0][1] == date(2024, 11, 30)
        assert traded.index[0] == pd.Timestamp("2024-12-02")
        source.fetch_bars("MSFT", datetime(2024, 12, 2), datetime(2024, 12, 6),
                          basis=PriceBasis.ADJUSTED)
        assert fake.calls[1][1] == date(2024, 11, 30)    # the week's lead, cut at it too

    def test_the_request_that_failed_live_is_served_from_the_store(self, tmp_path):
        # 2026-11-26: the daily snapshot stores two years back from its today.
        # 2026-11-28: held asks from a week before those bars. The head gap
        # lies wholly before the plan's limit; asked for, it was refused, and
        # the whole history failed with it, for every symbol.
        day = {"today": date(2026, 11, 26)}
        client = PlanClient(lambda: day["today"])
        store = BarStore(tmp_path / "s.db")
        try:
            cached = CachedSource(
                MassiveSource(client, today=lambda: day["today"]), store,
                now=lambda: datetime.combine(day["today"], datetime.min.time())
                + timedelta(hours=12))
            cached.get_history("MSFT", datetime(2024, 11, 26), datetime(2026, 11, 25))
            day["today"] = date(2026, 11, 28)
            client.calls.clear()
            history = cached.get_history("MSFT", datetime(2024, 11, 20), datetime(2026, 11, 27))
            assert client.calls == [("bars", date(2026, 11, 26), date(2026, 11, 27))]
            assert history.start == datetime(2024, 11, 28)     # kept from two days ago
            assert history.served_from == date(2024, 11, 30)
        finally:
            store.close()


class UnpublishedClient(FakeClient):
    """Massive's free plan on 2026-12-28, a Monday before its close was
    published, as it answered live for AAPL: a range holding no published
    session was refused (HTTP 403), over a weekend and over Christmas alike;
    one that held a session came back with it, and nothing for the rest."""

    def __init__(self, today, published_today=False):
        super().__init__()
        self.today, self.published_today = today, published_today

    def bars(self, ticker, start, end):
        self.calls.append(("bars", start, end))
        last = self.today() if self.published_today else self.today() - timedelta(days=1)
        days = trading_days(start, min(end, last))
        if not days:
            raise MassiveError(f"Massive returned HTTP 403 for {ticker}: not on your plan", 403)
        prices = [10.0 + d.day / 100 for d in days]             # each day's says which it is
        return [Bar(d, p, p, p, p, 5.0) for d, p in zip(days, prices, strict=True)]


class TestNoFinishedSession:
    """What's missing on a Monday (``services/massive_source.py``, D199)."""

    MONDAY = date(2026, 12, 28)              # after a Christmas on the Friday

    def cached(self, store, client, day):
        return CachedSource(MassiveSource(client, today=lambda: day["today"]), store,
                            now=lambda: datetime.combine(day["today"], datetime.min.time())
                            + timedelta(hours=12))

    @pytest.fixture
    def day(self):
        return {"today": self.MONDAY}

    @pytest.fixture
    def store(self, tmp_path):
        store = BarStore(tmp_path / "s.db")
        yield store
        store.close()

    @pytest.mark.parametrize("basis", list(PriceBasis))
    @pytest.mark.parametrize("through", [28, 29])       # the snapshot's request, and resolve's
    def test_a_monday_after_a_weekend_run_is_served_from_the_store(self, store, day, basis,
                                                                   through):
        # What failed on 2026-12-14 and 2026-12-28: the last run was on the
        # Saturday, so only the weekend and today were missing.
        client = UnpublishedClient(lambda: day["today"])
        cached = self.cached(store, client, day)
        day["today"] = date(2026, 12, 26)
        cached.get_history("MSFT", datetime(2026, 11, 2), datetime(2026, 12, 26), basis)
        day["today"] = self.MONDAY
        client.calls.clear()
        history = cached.get_history("MSFT", datetime(2026, 11, 2), datetime(2026, 12, through),
                                     basis)
        assert history.end == datetime(2026, 12, 24)               # the last close there is
        assert history.offline_reason is None and len(history) == 38
        assert client.calls[0] == ("bars", self.MONDAY, date(2026, 12, through))
        # The weekend is covered now, so the next request asks for today alone.
        client.calls.clear()
        cached.get_history("MSFT", datetime(2026, 11, 2), datetime(2026, 12, 28))
        assert client.calls[0] == ("bars", self.MONDAY, self.MONDAY)

    def test_a_normal_monday_gets_fridays_close(self, store, day):
        # The last run was on the Friday morning, so Friday's close is missing.
        client = UnpublishedClient(lambda: day["today"])
        cached = self.cached(store, client, day)
        day["today"] = date(2026, 12, 11)
        assert cached.get_history("MSFT", datetime(2026, 11, 2),
                                  datetime(2026, 12, 11)).end == datetime(2026, 12, 10)
        day["today"] = date(2026, 12, 14)
        client.calls.clear()
        history = cached.get_history("MSFT", datetime(2026, 11, 2), datetime(2026, 12, 14))
        assert client.calls == [("bars", date(2026, 12, 11), date(2026, 12, 14))]
        assert history.end == datetime(2026, 12, 11)
        assert history.closes.iloc[-1] == pytest.approx(10.11)

    def test_a_monday_evening_gets_mondays_close(self, day):
        source = MassiveSource(UnpublishedClient(lambda: day["today"], published_today=True),
                               today=lambda: day["today"])
        frame = source.fetch_bars("MSFT", datetime(2026, 12, 26), datetime(2026, 12, 28, 21))
        assert list(frame.index) == [pd.Timestamp("2026-12-28")]

    @pytest.mark.parametrize("basis", list(PriceBasis))
    @pytest.mark.parametrize("start, end, today", [
        (date(2026, 12, 26), date(2026, 12, 27), date(2026, 12, 27)),     # a weekend
        (date(2026, 12, 25), date(2026, 12, 27), date(2026, 12, 28)),     # Christmas on
        (date(2027, 1, 18), date(2027, 1, 18), date(2027, 1, 18)),        # a holiday Monday
    ])
    def test_a_window_with_no_session_asks_for_nothing(self, basis, start, end, today):
        client = UnpublishedClient(lambda: today)
        source = MassiveSource(client, today=lambda: today)
        at = datetime.min.time()
        assert len(source.fetch_bars("MSFT", datetime.combine(start, at),
                                     datetime.combine(end, at), basis=basis)) == 0
        assert client.calls == []

    @pytest.mark.parametrize("basis", list(PriceBasis))
    def test_a_refusal_with_a_finished_session_in_it_is_still_raised(self, store, day, basis):
        """A key the plan refuses: from the source, and through the cache."""
        class Refusing(FakeClient):
            def bars(self, ticker, start, end):
                raise MassiveError("Massive returned HTTP 403 for MSFT: not on your plan", 403)

        source = MassiveSource(Refusing(), today=lambda: self.MONDAY)
        with pytest.raises(MassiveError, match="403"):      # Thursday's session is in it
            source.fetch_bars("MSFT", datetime(2026, 12, 24), datetime(2026, 12, 28),
                              basis=basis)
        with pytest.raises(MassiveError, match="403"):
            self.cached(store, Refusing(), day).get_history(
                "MSFT", datetime(2026, 11, 2), datetime(2026, 12, 28), basis)

    def test_an_adjusted_refusal_is_raised_even_for_today_alone(self):
        # It reads a week before the window, sessions the plan does serve.
        class Refusing(FakeClient):
            def bars(self, ticker, start, end):
                raise MassiveError("Massive returned HTTP 403 for MSFT: not on your plan", 403)

        source = MassiveSource(Refusing(), today=lambda: self.MONDAY)
        with pytest.raises(MassiveError, match="403"):
            source.fetch_bars("MSFT", datetime(2026, 12, 28), datetime(2026, 12, 28),
                              basis=PriceBasis.ADJUSTED)
