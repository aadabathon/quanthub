"""The World board (WEI, GLCO, D179): the list, the anchors, the change with
distributions, the 52-week position, the colors, section 4's numbers by
simulation, the one-call distributions, the fetch plan and the command."""
import json
import math
from datetime import date, datetime, time, timedelta
from urllib.parse import parse_qs, urlparse

import numpy as np
import pandas as pd
import pytest

from quant_hub.data import world as w
from quant_hub.data.dividends import DividendRecord
from quant_hub.data.market_summary import DayRow, Split
from quant_hub.data.trading_calendar import is_trading_day, last_session, trading_days
from quant_hub.providers.massive import MassiveError, MassiveUnreachable
from quant_hub.services.corporate_actions import CorporateActionsService
from quant_hub.services.market_summary import NEW_YORK, SPACING_S, MarketSummaryService
from quant_hub.services.not_stored import NotStoredError
from quant_hub.services.workstation import WorkstationService
from quant_hub.services.world import WorldService, known_through
from quant_hub.storage.bar_store import BarStore, InstrumentKey
from quant_hub.storage.corporate_store import CorporateStore
from quant_hub.storage.market_store import MarketStore
from quant_hub.storage.schema import prepare_store
from test_market_summary import run_all
from test_massive import Server, client

T = date(2026, 12, 22)                          # a Tuesday
D2, D3 = date(2026, 12, 2), date(2026, 12, 3)
READ_AT = datetime(2026, 12, 4, 9, 0)


def paid(ex, cash, currency="USD"):
    return DividendRecord(f"{ex}", ex, cash, cash, currency)


# ---------------------------------------------------------------- the list
def test_the_list_is_whole():
    assert len(w.FUNDS) == 51 and len(set(w.TICKERS)) == 51
    assert [len(w.funds_in(v)) for v in w.VIEWS] == [37, 14]
    groups = [g for view in w.VIEWS.values() for g in view]
    assert {f.group for f in w.FUNDS} == set(groups)
    assert [f.group for f in w.FUNDS] == sorted((f.group for f in w.FUNDS), key=groups.index)
    for f in w.FUNDS:
        assert f.name and f.title and f.holds and f.kind in (w.EQUITY, w.HELD, w.FUTURES)
        assert 0.0 < f.fee < 0.03, f.ticker
        assert f.currency == "" or (len(f.currency) == 3 and f.currency.isupper())
        assert (f.kind == w.EQUITY) == (f.group in w.VIEWS[w.INDICES]), f.ticker
        # SPY is the one fund with nothing to warn of: dollars, New York's hours
        assert bool(w.caveats(f)) == (f.ticker not in ("SPY", "ARGT")), f.ticker


def test_what_each_fund_gets_wrong():
    by = {f.ticker: f for f in w.FUNDS}
    assert w.caveats(by["EWJ"]) == (
        "In dollars, so it holds JPY's move too.",
        "Its market closes hours before New York, so a day here isn't its day.")
    assert w.caveats(by["EWZ"]) == ("In dollars, so it holds BRL's move too.",)
    assert w.caveats(by["ACWI"])[0] == "In dollars, so it holds its currencies' moves too."
    assert "rolls futures" in w.caveats(by["USO"])[0]
    assert "less metal each year" in w.caveats(by["GLD"])[0]


# ------------------------------------------------------------- the anchors
@pytest.mark.parametrize("day, horizon, expected", [
    (T, w.DAY, date(2026, 12, 21)),
    (T, w.WEEK, date(2026, 12, 15)),
    (T, w.MONTH, date(2026, 11, 20)),                    # Nov 22 is a Sunday
    (T, w.YTD, date(2025, 12, 31)),
    (date(2026, 12, 3), w.WEEK, date(2026, 11, 25)),     # a week back is Thanksgiving
    (date(2026, 3, 31), w.MONTH, date(2026, 2, 27)),     # Feb 28 is a Saturday
    (date(2026, 1, 2), w.YTD, date(2025, 12, 31)),       # the year's first session
    (date(2026, 1, 2), w.DAY, date(2025, 12, 31)),
    (date(2022, 1, 3), w.YTD, date(2021, 12, 31)),       # a year that ended on a Friday
    (date(2023, 6, 1), w.YTD, date(2022, 12, 30)),       # and one on a Saturday
])
def test_the_anchors(day, horizon, expected):
    assert w.anchor(day, horizon) == expected
    assert is_trading_day(expected)


def test_the_calendar_and_the_sessions_a_change_covers():
    assert last_session(date(2026, 11, 26)) == date(2026, 11, 25)
    assert last_session(T) == T
    assert w.sessions_after(date(2026, 12, 21), T) == 1
    assert w.sessions_after(date(2026, 12, 15), T) == 5
    with pytest.raises(ValueError, match="a horizon is one of"):
        w.anchor(T, "Decade")


# -------------------------------------------------------------- the change
def test_a_change_with_no_distribution_one_and_two():
    a = date(2026, 12, 15)
    plain = w.move(110.0, T, 100.0, a)
    assert (plain.pct, plain.price, plain.paid) == (pytest.approx(0.10), pytest.approx(0.10), 0.0)
    # 100 to 94 with 8 paid: the price fell 6%, the holder gained 2%
    one = w.move(94.0, T, 100.0, a, [paid(date(2026, 12, 17), 8.0)])
    assert one.pct == pytest.approx(0.02) and one.price == pytest.approx(-0.06)
    assert one.paid == pytest.approx(0.08) and one.cash == 8.0
    two = w.move(94.0, T, 100.0, a, [paid(date(2026, 12, 17), 8.0), paid(T, 1.0)])
    assert two.pct == pytest.approx(0.03)


def test_the_anchors_own_payment_doesnt_count_and_the_sessions_does():
    a = date(2026, 12, 15)
    assert w.move(94.0, T, 100.0, a, [paid(a, 8.0)]).pct == pytest.approx(-0.06)
    assert w.move(94.0, T, 100.0, a, [paid(T, 8.0)]).pct == pytest.approx(0.02)
    after = [paid(T + timedelta(days=1), 8.0)]
    assert w.move(94.0, T, 100.0, a, after).pct == pytest.approx(-0.06)


def test_a_change_across_a_split_scales_the_cash_too():
    a, day = date(2026, 12, 15), date(2026, 12, 17)
    split = [Split("X", day, 1, 4)]
    # 400 is 100 after the split. 8 paid the day before is 2 on the new scale.
    before = w.move(103.0, T, 400.0, a, [paid(date(2026, 12, 16), 8.0)], split)
    assert before.pct == pytest.approx(0.05) and before.cash == 2.0 and before.split == 0.25
    # On the split's own day the cash is a new share's: nothing scales it.
    same = w.move(103.0, T, 400.0, a, [paid(day, 2.0)], split)
    assert same.pct == pytest.approx(0.05)


def test_a_change_needs_positive_closes_and_an_earlier_anchor():
    with pytest.raises(ValueError, match="positive"):
        w.move(0.0, T, 100.0, date(2026, 12, 15))
    with pytest.raises(ValueError, match="before the session"):
        w.move(100.0, T, 100.0, T)


def test_a_fund_that_pays_out_changes_as_one_that_keeps_the_cash():
    """The first day after: a fund holding assets worth V, one paying D and
    one keeping it. Both holders end with the same money."""
    rng = np.random.default_rng(179)
    a, day = date(2026, 12, 21), T
    for start, r, d in zip(rng.uniform(20, 200, 50), rng.normal(0, 0.03, 50),
                           rng.uniform(0, 0.1, 50), strict=True):
        cash = d * start
        kept = start * (1 + r)
        payer = kept - cash                              # it left at the open, as cash
        assert w.move(payer, day, start, a, [paid(day, cash)]).pct == pytest.approx(
            w.move(kept, day, start, a).pct, abs=1e-12)


# ---------------------------------------------------- the 52-week position
def year_of(values):
    days = w.year_sessions(T)
    return dict(zip(days, values(len(days)), strict=True))


def test_the_position_is_zero_at_the_low_and_one_at_the_high():
    days = w.year_sessions(T)
    assert days[0] == date(2025, 12, 23) and days[-1] == T
    rising, falling = year_of(lambda n: np.arange(1.0, n + 1)), year_of(
        lambda n: np.arange(n, 0.0, -1))
    top, bottom = w.position(rising, T), w.position(falling, T)
    assert (top.value, top.high_day, top.low_day) == (1.0, T, days[0])
    assert (bottom.value, bottom.high_day, bottom.low_day) == (0.0, days[0], T)
    assert top.of == len(days) == top.stored and top.missing == 0
    middle = {**rising, T: rising[days[len(days) // 2]]}
    assert 0.45 < w.position(middle, T).value < 0.55


def test_no_position_for_a_flat_year_or_with_six_sessions_missing():
    flat = w.position(year_of(lambda n: np.full(n, 50.0)), T)
    assert flat.value is None and flat.high == flat.low == 50.0
    rising, days = year_of(lambda n: np.arange(1.0, n + 1)), w.year_sessions(T)
    five = {d: v for d, v in rising.items() if d not in days[10:15]}
    assert w.position(five, T).value == 1.0 and w.position(five, T).missing == 5
    six = {d: v for d, v in rising.items() if d not in days[10:16]}
    assert w.position(six, T).value is None and w.position(six, T).missing == 6
    assert w.position({d: v for d, v in rising.items() if d != T}, T).value is None


def test_the_footing_takes_out_the_cash_paid_since():
    """A fund at 100 that pays 8 and trades at 92 hasn't fallen: on the
    footing both are 92, so the year is flat."""
    ex = date(2026, 12, 15)
    closes = {d: 100.0 if d < ex else 92.0 for d in w.year_sessions(T)}
    levels = w.footing(closes, T, [paid(ex, 8.0)])
    assert set(levels.values()) == {92.0}
    assert w.position(levels, T).value is None
    split = w.footing({date(2026, 12, 1): 400.0, T: 100.0}, T,
                      [paid(date(2026, 12, 2), 8.0)], [Split("X", date(2026, 12, 3), 1, 4)])
    assert split == {date(2026, 12, 1): 98.0, T: 100.0}
    assert w.footing({T + timedelta(days=1): 5.0}, T) == {}


# -------------------------------------------------------------- the colors
def test_the_colors_widen_with_the_square_root_of_the_sessions():
    assert w.tint(None, 1) is None and w.tint(0.0, 21) == 4
    assert w.tint(0.031, 1) == 8 and w.tint(-0.031, 1) == 0
    assert w.tint(0.031, 21) == 5                        # 3.1% in a month is one step
    assert [round(100 * e, 1) for e in w.edges(21)] == [2.3, 4.6, 9.2, 13.7]
    with pytest.raises(ValueError):
        w.tint(0.01, 0)
    with pytest.raises(ValueError):
        w.edges(0)


# ------------------------------------------------- section 4, by simulation
@pytest.mark.parametrize("gap", [4.5, 14.5])
def test_the_days_overlap_as_derived(gap):
    """News arriving evenly, half an hour at a time. The market closes
    ``gap`` hours before New York."""
    rng = np.random.default_rng(int(gap * 10))
    days, steps, lag = 20_000, 48, int(gap * 2)
    log = np.concatenate([[0.0], np.cumsum(rng.normal(0, 1 / math.sqrt(steps), days * steps))])
    ends = np.arange(1, days) * steps
    fund = np.diff(log[ends])
    market = np.diff(log[ends - lag])
    assert np.corrcoef(fund, market)[0, 1] == pytest.approx(w.overlap_correlation(gap), abs=0.02)
    assert np.std(fund - market) == pytest.approx(w.gap_spread(gap), abs=0.02)
    k = 21                                               # a month's difference is no wider
    far = (log[ends[k:]] - log[ends[:-k]]) - (log[ends[k:] - lag] - log[ends[:-k] - lag])
    month = math.sqrt(k)
    assert np.std(far) / month == pytest.approx(w.gap_spread(gap, k), abs=0.02)


def test_the_overlap_at_its_ends():
    assert w.overlap_correlation(0) == 1.0 and w.gap_spread(0) == 0.0
    assert w.overlap_correlation(14.5) == pytest.approx(0.396, abs=1e-3)
    assert w.gap_spread(14.5) == pytest.approx(1.10, abs=0.005)
    with pytest.raises(ValueError):
        w.overlap_correlation(25)
    with pytest.raises(ValueError):
        w.gap_spread(5, 0)


def test_a_rolled_fund_loses_what_the_curve_charges():
    """Spot flat, each contract 2% dearer than the one before it: bought at
    1.02, it converges to 1.00, twelve times."""
    value = 1.0
    for _month in range(12):
        value *= 1.00 / 1.02
    curve = 12 * math.log(1.02)
    assert w.rolled_return(0.0, curve, 1.0) == pytest.approx(value - 1.0)
    assert value - 1.0 == pytest.approx(-0.2115, abs=1e-4)
    # interest less the fee adds back; the curve downward earns
    assert w.rolled_return(0.0, 0.0, 1.0, interest=0.04, fee=0.01) == pytest.approx(
        math.exp(0.03) - 1)
    assert w.rolled_return(0.1, -0.05, 1.0) > 0.1
    with pytest.raises(ValueError):
        w.rolled_return(-1.0, 0.0, 1.0)


# ------------------------------------------------ the one-call distributions
def body(rows, next_url=None):
    return {"status": "OK", "results": rows, **({"next_url": next_url} if next_url else {})}


def dividend_row(ticker, ex, cash, adjusted=None, **extra):
    return {"id": f"{ticker}{ex}", "ticker": ticker, "ex_dividend_date": ex, "cash_amount": cash,
            "currency": "USD", **({} if adjusted is None else
                                  {"split_adjusted_cash_amount": adjusted}), **extra}


def test_one_request_reads_many_funds_dividends():
    server = Server(
        (200, body([dividend_row("EWT", "2025-12-16", 5.0, 5.0),
                    dividend_row("SPY", "2026-09-18", 1.9, 1.9)],
                   "https://api.massive.com/stocks/v1/dividends?cursor=abc")),
        (200, body([dividend_row("EWT", "2026-12-15", 7.45),           # ex, not adjusted yet
                    dividend_row("SPY", "2027-03-19", 1.9),            # only declared
                    dividend_row("MSFT", "2026-11-19", 0.91, 0.91)])))  # not asked for
    found = client(server).dividends_of(["ewt", "SPY", "GLD"], date(2024, 12, 24), T)
    assert {t: [(r.ex_date.isoformat(), r.cash, r.split_adjusted) for r in rows]
            for t, rows in found.items()} == {
        "EWT": [("2025-12-16", 5.0, 5.0), ("2026-12-15", 7.45, 7.45)],
        "SPY": [("2026-09-18", 1.9, 1.9)], "GLD": []}
    query = parse_qs(urlparse(server.requests[0].full_url).query)
    assert query["ticker.any_of"] == ["EWT,SPY,GLD"] and "ticker" not in query
    assert query["ex_dividend_date.gte"] == ["2024-12-24"]
    assert len(server.requests) == 2
    with pytest.raises(ValueError, match="at least one"):
        client(Server()).dividends_of([], date(2024, 12, 24), T)


# ------------------------------------------------------------- the service
class FakeMassive:
    """Every session asked for, each fund at 100 plus the day of the month,
    and EWT's payment on 2026-12-15."""

    def __init__(self, fail_after=None, paid_out=True):
        self.calls, self.fail_after, self.paid_out = [], fail_after, paid_out

    def _call(self, what):
        self.calls.append(what)
        if self.fail_after is not None and len(self.calls) > self.fail_after:
            raise MassiveUnreachable("couldn't reach Massive: offline")

    def market_summary(self, day):
        self._call(f"session {day}")
        return fund_rows(day)

    def splits(self, since):
        self._call("splits")
        return []

    def dividends_of(self, tickers, since, through):
        self._call(f"dividends of {len(tickers)} since {since} through {through}")
        found = {t: [] for t in tickers}
        if self.paid_out:
            found["EWT"] = [paid(date(2026, 12, 15), 8.0)]
        return found


def fund_rows(day, tickers=w.TICKERS, trades=5000):
    c = 100.0 + day.day
    return [DayRow(t, c, c, c, c, 1e6, c, trades) for t in tickers]


class Rig:
    """The service on one scratch file, at 21:00 New York on ``day``."""

    def __init__(self, path, massive=None, day=T, stored=(), plan_days=728, hour=21):
        prepare_store(path)
        self.market = MarketStore(path)
        for d in stored:
            self.market.save_session("massive", d, fund_rows(d), READ_AT)
        if stored:                                       # as a fetch leaves them
            self.market.save_splits("massive", [], datetime.combine(max(stored), time(20, 20)))
        self.corporate = CorporateStore(path)
        self.bars = BarStore(path)
        self.massive = massive
        workstation = WorkstationService(self.bars)
        at = datetime(day.year, day.month, day.day, hour, 0, tzinfo=NEW_YORK)
        summary = MarketSummaryService(self.market, massive, "", now=lambda: at,
                                       plan_days=plan_days)
        self.service = WorldService(
            summary, self.market,
            CorporateActionsService(self.corporate, massive, workstation,
                                    now=lambda: at.astimezone().replace(tzinfo=None)),
            workstation)

    def close(self):
        for store in (self.market, self.corporate, self.bars):
            store.close()


@pytest.fixture
def rig(tmp_path):
    made = []

    def make(*args, **kwargs):
        made.append(Rig(tmp_path / f"store{len(made)}.db", *args, **kwargs))
        return made[-1]
    yield make
    for r in made:
        r.close()


def test_the_fetch_asks_for_seventeen_things_from_december_2_and_3(rig):
    """The design's section 6.1, to the request."""
    massive = FakeMassive()
    r = rig(massive, stored=(D2, D3))
    steps = r.service.steps()
    assert len(steps) == 17 and all(s.spacing_s == SPACING_S for s in steps)
    run_all(steps)
    new = trading_days(date(2026, 12, 4), T)
    assert len(new) == 13
    assert massive.calls == ["splits", *(f"session {d}" for d in new), "session 2026-11-20",
                             "session 2025-12-31",
                             "dividends of 51 since 2024-12-24 through 2026-12-22"]
    stored = r.market.sessions("massive")
    assert [d for d in trading_days(D2, T) if d not in stored] == []     # no hole
    view = r.service.view()
    assert view.day == T and all(a.stored for a in view.anchors.values()) and view.note == ""
    again = [x.label for x in r.service.steps()]               # the same evening
    assert again == ["the splits", "the funds' distributions"]


def test_a_day_later_it_asks_for_three_or_four(rig, tmp_path):
    first = rig(FakeMassive(), stored=(D2, D3))
    run_all(first.service.steps())
    massive = FakeMassive()
    next_day = Rig(tmp_path / "store0.db", massive, day=date(2026, 12, 23))
    try:
        run_all(next_day.service.steps())
        assert massive.calls == ["splits", "session 2026-12-23", "session 2026-11-23",
                                 "dividends of 51 since 2024-12-25 through 2026-12-23"]
    finally:
        next_day.close()


def test_an_empty_store_gets_the_latest_session_first(rig):
    """Stopped after any step, the newest session is still the last stored,
    so Movers' Fetch latest leaves no hole."""
    massive = FakeMassive()
    r = rig(massive)
    run_all(r.service.steps())
    assert massive.calls[:2] == ["splits", "session 2026-12-22"]
    assert massive.calls[2:-1] == ["session 2026-12-21", "session 2026-12-15",
                                   "session 2026-11-20", "session 2025-12-31"]


def test_the_session_shown_gets_its_anchors_within_the_plan(rig):
    r = rig(FakeMassive(), stored=[D3, *trading_days(date(2026, 12, 4), T)])
    asked = [s.label for s in r.service.steps(D3)]
    for day in ("2026-12-02", "2026-11-25", "2026-11-03", "2025-12-31"):   # D3's
        assert any(day in label for label in asked), day
    old = rig(FakeMassive(), stored=[D3], plan_days=10)
    assert not any("2025-12-31" in s.label for s in old.service.steps(D3))
    assert old.service.view().rows[0].moves[w.YTD].why == (
        "Needs the session of 2025-12-31, older than Massive's two years")


def test_before_the_evening_the_latest_session_is_the_one_before(rig):
    r = rig(FakeMassive(), stored=[date(2026, 12, 18)], hour=12)
    assert not any("2026-12-22" in s.label for s in r.service.steps())


def test_without_a_key_it_reads_but_doesnt_fetch(rig):
    r = rig(None, stored=(D2, D3))
    assert not r.service.has_key and r.service.view().day == D3
    with pytest.raises(MassiveError, match=r"\[massive\] key"):
        r.service.steps()


def test_a_missing_anchor_is_named_and_no_nearer_one_is_used(rig):
    r = rig(None, stored=(date(2025, 12, 30), D2, D3))         # a day off the YTD anchor
    row = r.service.view().rows[0]
    assert row.moves[w.DAY].pct == pytest.approx(103 / 102 - 1)
    for horizon, day in ((w.WEEK, "2026-11-25"), (w.MONTH, "2026-11-03"), (w.YTD, "2025-12-31")):
        assert row.moves[horizon].pct is None
        assert row.moves[horizon].why == f"Needs the session of {day}: press Fetch"
    assert row.position.value is None
    assert row.why == "3 of the year's 251 sessions are stored: Backfill two years"
    with pytest.raises(ValueError, match="2026-12-01 isn't stored"):
        r.service.view(date(2026, 12, 1))


def test_an_empty_store_says_so(rig):
    with pytest.raises(NotStoredError, match="no sessions stored: press Fetch"):
        rig(None).service.view()


def test_the_changes_count_the_stored_distributions(rig):
    r = rig(FakeMassive(), stored=trading_days(date(2026, 12, 14), T))
    before = r.service.view()
    assert before.note == "Changes are price only: press Fetch for the funds' distributions."
    by = {x.ticker: x for x in before.rows}
    assert by["EWT"].moves[w.WEEK].pct == pytest.approx(122 / 115 - 1)
    run_all(r.service.steps())
    after = {x.ticker: x for x in r.service.view().rows}
    # ex on the 15th: inside the month's change, and the week's anchor itself
    assert after["EWT"].moves[w.WEEK].pct == pytest.approx(122 / 115 - 1)
    assert after["EWT"].moves[w.MONTH].pct == pytest.approx(130 / 120 - 1)
    assert after["EWT"].moves[w.MONTH].paid == pytest.approx(8 / 120)
    assert after["EWJ"].moves[w.MONTH].pct == pytest.approx(122 / 120 - 1)
    assert r.corporate.fetched("massive", "GLD", "dividends") is not None    # none paid, asked


def test_the_note_says_how_far_the_distributions_reach(rig):
    r = rig(None, stored=trading_days(date(2026, 12, 14), T))
    for t in w.TICKERS:
        r.corporate.save_dividends("massive", t, [], datetime(2026, 12, 19, 12), D2)   # Saturday
    assert r.service.view().note == ("Changes are price only since 2026-12-19: press Fetch for "
                                     "the funds' distributions.")
    assert r.service.view(date(2026, 12, 18)).note == ""
    fresh = rig(None, stored=(D2, D3))
    fresh.corporate.save_dividends("massive", "SPY", [], datetime(2026, 12, 19, 12), D2)
    assert fresh.service.view().note.startswith("Changes are price only for 50 of the funds: ")
    # the funds never fetched don't hide the ones fetched before the session
    late = rig(None, stored=trading_days(date(2026, 12, 14), T))
    late.corporate.save_dividends("massive", "SPY", [], datetime(2026, 12, 19, 12), D2)
    assert late.service.view().note.startswith(
        "Changes are price only for 50 of the funds, and since 2026-12-19 for 1 more: ")


def test_the_note_says_when_the_splits_are_older_than_the_session(rig):
    first = date(2026, 12, 14)
    r = rig(None, stored=trading_days(first, T))
    r.market.save_splits("massive", [], datetime.combine(first, time(20, 20)))
    assert r.service.view().note.startswith(
        f"The splits were last fetched on {first}, before this session closed, so a split since "
        "would read as a move: press Fetch. Changes are price only: ")
    assert r.service.view(first).note.startswith("Changes are price only")


def test_a_fetch_knows_ex_dates_through_the_latest_complete_session():
    def at(day, hour):
        return datetime(2026, 12, day, hour, 30, tzinfo=NEW_YORK)
    assert known_through(at(22, 9)) == date(2026, 12, 21)
    assert known_through(at(22, 20)) == T
    assert known_through(at(19, 9)) == date(2026, 12, 19)            # a Saturday


def test_a_whole_year_gives_a_position_and_a_fund_that_stopped_says_so(rig):
    days = [*trading_days(date(2025, 12, 23), T)]
    r = rig(None, stored=days)
    view = r.service.view()
    assert view.year_why == "" and view.year_stored == 251
    row = view.rows[0]
    assert row.position.value == pytest.approx((122 - 101) / (131 - 101)) and row.why == ""
    r.market.save_session("massive", T, fund_rows(T, [t for t in w.TICKERS if t != "EWK"]),
                          READ_AT)
    gone = next(x for x in r.service.view().rows if x.ticker == "EWK")
    assert gone.row is None and gone.moves[w.DAY].pct is None
    assert gone.why == gone.moves[w.DAY].why == (
        "No trade in this session. The fund may have closed or changed its ticker.")


def test_the_year_before_the_plan_cant_be_backfilled(rig):
    view = rig(None, stored=(D2, D3), plan_days=30).service.view()
    assert not view.year_reachable
    assert view.year_why == ("2 of the year's 251 sessions are stored, and the others are older "
                             "than Massive's two years")


def test_a_fund_with_daily_bars_can_open_on_prices(rig):
    r = rig(None, stored=(D2, D3))
    closes = pd.Series([600.0, 601.0], index=pd.DatetimeIndex(["2026-12-02", "2026-12-03"]))
    r.bars.insert_bars(InstrumentKey("SPY"), "massive", "1 day", pd.DataFrame(
        {"open": closes, "high": closes, "low": closes, "close": closes, "volume": 1e6}))
    assert [x.ticker for x in r.service.view().rows if x.has_bars] == ["SPY"]


# ------------------------------------------------------------- the command
@pytest.fixture
def command(tmp_path, monkeypatch, capsys):
    """``quant_hub.world`` on a scratch store holding ``stored``."""
    from quant_hub import config, world

    def run(*argv, stored=()):
        db = tmp_path / "command.db"
        prepare_store(db)
        store = MarketStore(db)
        for d in stored:
            store.save_session("massive", d, fund_rows(d, trades=12), READ_AT)
        store.close()
        settings = tmp_path / "settings.toml"
        settings.write_text(f'[store]\npath = "{db.as_posix()}"\n', encoding="utf-8")
        monkeypatch.setenv(config.SETTINGS_ENV, str(settings))
        code = world.main(list(argv))
        out = capsys.readouterr()
        return code, out.out, out.err
    return run


def test_the_command_prints_the_board(command):
    code, out, _err = command("--view", "indices", stored=(D2, D3))
    assert code == 0 and out.startswith(
        "World, close of Thu 2026-12-03 (US-listed funds, in dollars)")
    line = next(x for x in out.splitlines() if "EWJ" in x)
    assert line.split() == ["Japan", "EWJ", "103.00", "+0.98%", "—", "—", "—", "—", "thin"]
    assert "GLD" not in out and "Asia-Pacific" in out
    assert "Needs the session of 2025-12-31: press Fetch" in out
    assert "52-week: 2 of the year's 251 sessions are stored: Backfill two years" in out
    code, out, _err = command("--json", "--session", "2026-12-02")
    assert code == 0
    data = json.loads(out)
    assert data["session"] == "2026-12-02" and set(data["views"]) == {"indices", "commodities"}
    gold = next(x for x in data["views"]["commodities"] if x["ticker"] == "GLD")
    assert gold["close_usd"] == 102.0 and gold["fee_per_year"] == 0.004
    assert gold["changes"]["Day"]["why_none"].startswith("Needs the session of 2026-12-01")


def test_the_command_on_an_empty_store(command):
    code, out, err = command()
    assert code == 1 and out == ""
    assert err.endswith("nothing to show: no sessions stored: press Fetch\n")
