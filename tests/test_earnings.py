"""ER's pure part (``data/earnings.py``, D164): the session clock, the
reactions, the history and its interval, the quarter, and the expiries.

The design's tests 3 (the clock), 4 (the expiries' rules), 10 (the
reaction rules), 11 (the quarter) and 12 (the history). The acceptance
times are the SEC's own, as EVT's tests record them; closes and facts are
synthetic.
"""

import math
from dataclasses import replace
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from quant_hub.data.company_events import AFTER_CLOSE, BEFORE_OPEN, CLOSED, DURING
from quant_hub.data.earnings import (
    FILING_LAG_DAYS,
    NOT_FILED,
    NOT_STORED,
    Q4_EPS,
    choose_expiries,
    expiry_day,
    history,
    previous_session,
    priced_against_moved,
    quarter_for,
    reactions,
    releases,
    rest_of_session,
    rms_interval,
    sessions,
)
from quant_hub.data.filings import Filing
from quant_hub.data.fundamentals import Fact
from quant_hub.data.statements import Status, quarterly

NY = ZoneInfo("America/New_York")


def ny(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime.combine(day, time(hour, minute), NY)


# ------------------------------------------------------------- 3. the clock

@pytest.mark.parametrize(("clock", "share"), [
    (time(8, 0), 1.0),                    # before the open: the whole session is ahead
    (time(9, 30), 1.0),
    (time(12, 45), 0.5),                  # 3¼ of 6½ hours left
    (time(16, 0), 0.0),
    (time(18, 0), 0.0),                   # after the close
])
def test_the_rest_of_a_session(clock, share):
    assert rest_of_session(datetime.combine(date(2026, 11, 30), clock, NY)) == pytest.approx(share)


def test_a_day_without_a_session_has_none_left():
    assert rest_of_session(ny(date(2026, 11, 28), 10)) == 0.0         # a Saturday
    assert rest_of_session(ny(date(2026, 11, 26), 10)) == 0.0         # Thanksgiving


def test_the_clock_needs_a_zone():
    with pytest.raises(ValueError, match="zone"):
        rest_of_session(datetime(2026, 11, 30, 10))
    with pytest.raises(ValueError, match="zone"):
        expiry_day(datetime(2026, 11, 30, 10), 4.0)


def test_sessions_count_trading_days_and_the_rest_of_today():
    monday = date(2026, 11, 23)
    # Tuesday, Wednesday and Friday: Thanksgiving is closed.
    assert sessions(ny(monday, 16), date(2026, 11, 27)) == 3
    assert sessions(ny(monday, 10), date(2026, 11, 27)) == pytest.approx(3 + 6 / 6.5)
    assert sessions(ny(monday, 16), monday) == 0
    # A UTC time is read in New York: 21:00Z on Monday is 16:00 there.
    assert sessions(datetime(2026, 11, 23, 21, tzinfo=ZoneInfo("UTC")), date(2026, 11, 27)) == 3
    with pytest.raises(ValueError, match="before"):
        sessions(ny(monday, 10), date(2026, 11, 20))


def test_an_expirys_day_from_its_days_to_expiry():
    at = ny(date(2026, 11, 30), 10)
    friday_close = ny(date(2026, 12, 4), 16)
    dte = (friday_close - at).total_seconds() / 86400
    assert expiry_day(at, dte) == date(2026, 12, 4)
    # Across the clocks changing (2026-11-01), the instant still lands on 16:00.
    at = ny(date(2026, 10, 30), 10)
    dte = (ny(date(2026, 11, 6), 16) - at).total_seconds() / 86400
    assert expiry_day(at, dte) == date(2026, 11, 6)


# ----------------------------------------------------- 4. choosing expiries

FRIDAYS = [date(2026, 11, 20), date(2026, 11, 27), date(2026, 12, 4), date(2026, 12, 11)]


def test_the_first_expiry_on_or_after_the_reaction_then_one_four_sessions_on():
    choice = choose_expiries(FRIDAYS, date(2026, 11, 19))
    assert choice.found
    assert (choice.first, choice.second) == (date(2026, 11, 20), date(2026, 11, 27))


def test_an_expiry_on_the_reaction_day_is_used_and_one_before_it_never_is():
    assert choose_expiries(FRIDAYS, date(2026, 11, 20)).first == date(2026, 11, 20)
    assert choose_expiries(FRIDAYS, date(2026, 11, 23)).first == date(2026, 11, 27)


def test_expiries_closer_than_four_sessions_are_skipped():
    # Monday, Wednesday and Friday expiries: from Monday the 30th, Wednesday
    # is 2 sessions on and Friday 4.
    listed = [date(2026, 11, 30), date(2026, 12, 2), date(2026, 12, 4), date(2026, 12, 7)]
    choice = choose_expiries(listed, date(2026, 11, 30))
    assert (choice.first, choice.second) == (date(2026, 11, 30), date(2026, 12, 4))
    # Over Thanksgiving, Friday to Friday is only 4 sessions: still enough.
    assert choose_expiries([date(2026, 11, 20), date(2026, 11, 27)],
                           date(2026, 11, 20)).second == date(2026, 11, 27)


def test_without_two_expiries_it_says_why():
    none = choose_expiries(FRIDAYS, date(2026, 12, 14))
    assert not none.found and "no stored expiry on or after 2026-12-14" in none.note
    one = choose_expiries(FRIDAYS, date(2026, 12, 11))
    assert not one.found and one.first == date(2026, 12, 11)
    assert "4 sessions after 2026-12-11" in one.note
    with pytest.raises(ValueError):
        choose_expiries(FRIDAYS, date(2026, 11, 19), min_gap=0)


# ------------------------------------------------------- 10. the reactions

def results(accepted: str, filed: str, accession: str, items: str = "2.02,9.01",
            form: str = "8-K") -> Filing:
    return Filing(accession=accession, form=form, filed=filed, accepted=accepted, items=items)


RECORDED = [
    results("2026-10-28T20:04:44.000Z", "2026-10-28", "a1"),      # MSFT, after the close
    results("2026-07-30T20:30:28.000Z", "2026-07-30", "a2"),      # AAPL, after the close
    results("2026-11-05T16:34:35.000Z", "2026-11-05", "a3"),      # during the session
    results("2026-11-27T21:05:00Z", "2026-11-27", "a4"),          # a Friday, after the close
    results("2026-11-26T14:00:00Z", "2026-11-26", "a5"),          # Thanksgiving
    results("2026-10-13T10:30:38.000Z", "2026-10-13", "a6"),      # before the open
]


def test_releases_are_results_8ks_one_a_day_with_their_sessions():
    noise = [results("2026-10-28T20:30:00Z", "2026-10-28", "dup"),              # same day
             results("2026-09-04T12:00:00Z", "2026-09-04", "x", items="5.02"),  # no 2.02
             results("2026-08-01T12:00:00Z", "2026-08-01", "y", form="8-K/A")]  # amendment
    found = releases(RECORDED + noise)
    assert [r.seen for r in found] == sorted(r.seen for r in found)
    by_day = {r.seen: r for r in found}
    assert len(found) == len(RECORDED)
    assert by_day[date(2026, 10, 28)].accession == "a1"            # the earliest that day
    expected = {date(2026, 10, 28): (AFTER_CLOSE, date(2026, 10, 29)),
                date(2026, 7, 30): (AFTER_CLOSE, date(2026, 7, 31)),
                date(2026, 11, 5): (DURING, date(2026, 11, 5)),
                date(2026, 11, 27): (AFTER_CLOSE, date(2026, 11, 30)),
                date(2026, 11, 26): (CLOSED, date(2026, 11, 27)),
                date(2026, 10, 13): (BEFORE_OPEN, date(2026, 10, 13))}
    for day, (label, reacting) in expected.items():
        assert by_day[day].session.label == label
        assert by_day[day].reacting == reacting


def business_closes(start: date, end: date, seed: int = 0, base: float = 100.0) -> pd.Series:
    days = pd.bdate_range(start, end)
    rng = np.random.default_rng(seed)
    values = base * np.exp(np.cumsum(rng.normal(0, 0.01, len(days))))
    return pd.Series(values, index=days)


def test_a_reaction_is_the_reacting_sessions_log_return_and_against_spy():
    stock = business_closes(date(2026, 7, 1), date(2026, 12, 31), seed=1)
    spy = business_closes(date(2026, 7, 1), date(2026, 12, 31), seed=2, base=600)
    found = {r.release.seen: r for r in reactions(releases(RECORDED), stock, spy, "MSFT")}
    msft = found[date(2026, 10, 28)]
    expected = math.log(stock[pd.Timestamp("2026-10-29")] / stock[pd.Timestamp("2026-10-28")])
    market = math.log(spy[pd.Timestamp("2026-10-29")] / spy[pd.Timestamp("2026-10-28")])
    assert msft.stock == pytest.approx(expected)
    assert msft.against == pytest.approx(expected - market)
    assert msft.move == pytest.approx(math.expm1(expected))
    # During the session: that session against the close before.
    during = found[date(2026, 11, 5)]
    assert during.stock == pytest.approx(
        math.log(stock[pd.Timestamp("2026-11-05")] / stock[pd.Timestamp("2026-11-04")]))
    # Friday after the close reacts Monday, against Friday's close.
    friday = found[date(2026, 11, 27)]
    assert friday.stock == pytest.approx(
        math.log(stock[pd.Timestamp("2026-11-30")] / stock[pd.Timestamp("2026-11-27")]))
    # Thanksgiving's release reacts Friday, against Wednesday's close.
    assert previous_session(date(2026, 11, 27)) == date(2026, 11, 25)
    assert found[date(2026, 11, 26)].stock == pytest.approx(
        math.log(stock[pd.Timestamp("2026-11-27")] / stock[pd.Timestamp("2026-11-25")]))


def test_a_missing_bar_leaves_the_reaction_blank_and_named():
    stock = business_closes(date(2026, 7, 1), date(2026, 12, 31), seed=1)
    stock = stock.drop(pd.Timestamp("2026-10-28"))
    spy = business_closes(date(2026, 7, 1), date(2026, 12, 31), seed=2).drop(
        pd.Timestamp("2026-11-05"))
    found = {r.release.seen: r for r in reactions(releases(RECORDED), stock, spy, "MSFT")}
    assert found[date(2026, 10, 28)].stock is None
    assert "no MSFT bar for 2026-10-29 or the session before" in found[date(2026, 10, 28)].note
    during = found[date(2026, 11, 5)]
    assert during.stock is not None and during.market is None and during.against is None
    assert "no SPY bar" in during.note
    assert all(r.market is None for r in reactions(releases(RECORDED), stock))


def test_a_split_sized_move_is_named_and_left_out_of_the_history():
    stock = business_closes(date(2026, 7, 1), date(2026, 12, 31), seed=1)
    stock[stock.index >= pd.Timestamp("2026-10-29")] /= 2.0         # a 2:1 left in
    found = reactions(releases(RECORDED), stock)
    split = next(r for r in found if r.release.seen == date(2026, 10, 28))
    assert split.split_sized and not split.usable
    assert "2:1 split-sized move on 2026-10-29" in split.note
    figures = history(found)
    assert figures.left_out == 1
    assert figures.count == sum(1 for r in found if r.usable)


def test_a_release_without_a_time_has_no_reaction():
    stock = business_closes(date(2026, 7, 1), date(2026, 12, 31))
    found = reactions(releases([results("", "2026-10-28", "z")]), stock)
    assert found[0].stock is None and "acceptance time" in found[0].note


# ---------------------------------------------------------- 12. the history

def test_the_historys_figures_on_known_reactions():
    stock = business_closes(date(2026, 1, 1), date(2026, 12, 31))
    found = reactions(releases(RECORDED[:4]), stock)
    moves = [0.05, -0.03, 0.10, -0.02]
    found = [replace(r, stock=m) for r, m in zip(found, moves)]
    figures = history(found)
    assert figures.count == 4
    assert figures.mean_absolute == pytest.approx(0.05)
    assert figures.rms == pytest.approx(math.sqrt((0.05**2 + 0.03**2 + 0.10**2 + 0.02**2) / 4))
    assert figures.largest.stock == 0.10
    assert figures.up_share == 0.5
    assert history([]) is None


@pytest.mark.parametrize(("count", "low", "high"), [(8, 0.58, 1.39), (20, 0.74, 1.25),
                                                    (40, 0.81, 1.18)])
def test_the_rms_interval_is_the_designs_table(count, low, high):
    got = rms_interval(count)
    assert got == pytest.approx((low, high), abs=0.006)


def test_the_rms_interval_matches_simulated_normal_reactions():
    rng = np.random.default_rng(3)
    for count in (8, 40):
        ratios = np.sqrt(np.mean(rng.standard_normal((20000, count)) ** 2, axis=1))
        assert np.percentile(ratios, [5, 95]) == pytest.approx(rms_interval(count), abs=0.01)
    with pytest.raises(ValueError):
        rms_interval(0)


def test_priced_against_moved_averages_priced_moves_in_variance():
    result = priced_against_moved([(0.0025, 0.05), (0.0009, -0.03), (None, 0.1)])
    assert result.count == 2
    assert result.priced == pytest.approx(math.sqrt((0.0025 + 0.0009) / 2))
    assert result.moved == pytest.approx(math.sqrt((0.0025 + 0.0009) / 2))
    assert priced_against_moved([]) is None
    with pytest.raises(ValueError):
        priced_against_moved([(-0.1, 0.0)])


# ---------------------------------------------------------- 11. the quarter

FILED = {2025: ("2025-04-30", "2025-07-30", "2025-10-29", "2026-02-10"),
         2026: ("2026-04-29", "2026-07-29", "2026-10-28", "2027-02-10")}


def fact(concept, start, end, value, filed, form="10-Q", unit="USD"):
    return Fact("us-gaap", concept, unit, start, end, float(value), None, None, form, filed,
                f"{form}-{filed}-{concept}")


def calendar_filer():
    """Revenue 100 a quarter in 2025 and 120 in 2026, year to date as filed;
    diluted EPS 1.00 then 1.50 a quarter, and the year's in the 10-K."""
    facts = []
    for fy, revenue, eps in ((2025, 100, 1.0), (2026, 120, 1.5)):
        starts = (f"{fy}-01-01", f"{fy}-04-01", f"{fy}-07-01", f"{fy}-10-01")
        ends = (f"{fy}-03-31", f"{fy}-06-30", f"{fy}-09-30", f"{fy}-12-31")
        forms = ("10-Q", "10-Q", "10-Q", "10-K")
        for n, (start, end, filed, form) in enumerate(zip(starts, ends, FILED[fy], forms)):
            facts.append(fact("Revenues", f"{fy}-01-01", end, revenue * (n + 1), filed, form))
            if n < 3:
                facts.append(fact("EarningsPerShareDiluted", start, end, eps, filed, form,
                                  "USD/shares"))
        facts.append(fact("EarningsPerShareDiluted", f"{fy}-01-01", f"{fy}-12-31", 4 * eps,
                          FILED[fy][3], "10-K", "USD/shares"))
    return quarterly(facts, 12)


def test_a_release_reports_the_latest_quarter_before_it_with_its_change():
    figures = quarter_for(date(2026, 10, 28), calendar_filer(), today=date(2026, 12, 10))
    assert figures.period.label == "Q3 FY2026"
    assert figures.revenue.value == pytest.approx(120)
    assert figures.revenue_change == pytest.approx(0.2)
    assert figures.eps.value == pytest.approx(1.5)
    assert figures.eps_change == pytest.approx(0.5)
    assert figures.note == ""


def test_the_fourth_quarters_eps_is_missing_and_says_why():
    figures = quarter_for(date(2027, 1, 28), calendar_filer(), today=date(2027, 3, 1))
    assert figures.period.label == "Q4 FY2026"
    assert figures.revenue.status is Status.DERIVED
    assert figures.revenue_change == pytest.approx(0.2)
    assert figures.eps.status is Status.MISSING and figures.eps_change is None
    assert figures.note == Q4_EPS


def test_a_quarter_not_yet_filed_and_one_not_stored():
    statements = calendar_filer()
    release = date(2027, 4, 28)                              # Q1 2027: no facts yet
    soon = quarter_for(release, statements, today=release + timedelta(days=FILING_LAG_DAYS))
    assert soon.period is None and soon.note == NOT_FILED
    later = quarter_for(release, statements, today=release + timedelta(days=FILING_LAG_DAYS + 1))
    assert later.note == NOT_STORED
    # A quarter's end more than 100 days before the release isn't its quarter.
    year_end = date(2026, 12, 31)
    edge = quarter_for(year_end + timedelta(days=100), statements, date(2027, 9, 1))
    assert edge.period.label == "Q4 FY2026"
    past = quarter_for(year_end + timedelta(days=101), statements, date(2027, 9, 1))
    assert past.period is None and past.note == NOT_STORED


def test_the_quarter_needs_the_quarterly_view():
    from quant_hub.data.statements import yearly
    with pytest.raises(ValueError, match="quarterly"):
        quarter_for(date(2026, 10, 28), yearly([], 5), date(2026, 12, 10))
