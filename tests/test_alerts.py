"""Alerts' checks: the conditions, the level across a split, and the replay
(AL, D184; ``data/alerts.py``). The store, the service and the command are
in ``test_alerts_service.py``."""

import random
from datetime import date, datetime, timedelta

import numpy as np
import pytest

from quant_hub.data.alerts import (
    ABOVE,
    BELOW,
    CLOSE,
    DATE,
    DAY,
    TOUCH,
    Alert,
    Condition,
    Progress,
    already_met,
    behind,
    expired,
    first_session,
    parse,
    replay,
    sessions_due,
)
from quant_hub.data.market_summary import DayRow, Split
from quant_hub.data.trading_calendar import trading_days

MON = date(2026, 11, 2)                        # five ordinary sessions from here
WEEK = trading_days(MON, MON + timedelta(days=4))
SET = date(2026, 10, 30)                       # the Friday before


def row(close, low=None, high=None, open_=None, ticker="MSFT"):
    opened = close if open_ is None else open_
    return DayRow(ticker, opened, max(close, opened) if high is None else high,
                  min(close, opened) if low is None else low, close, 1e6)


def run(text, rows, splits=(), previous=(SET, 410.0), progress=Progress(), days=WEEK):
    return replay(parse(text), SET, progress, list(zip(days, rows)), splits, previous)


# -------------------------------------------------------------- conditions
@pytest.mark.parametrize("text, kind, ticker, op, level", [
    ("MSFT close <= 400", CLOSE, "MSFT", BELOW, 400.0),
    ("MSFT <= 400", CLOSE, "MSFT", BELOW, 400.0),            # a price means the close
    ("aapl TOUCH >= $1,300.50", TOUCH, "AAPL", ABOVE, 1300.5),
    ("  SPY   day <= -3% ", DAY, "SPY", BELOW, -0.03),
    ("SPY day >= 2.5%", DAY, "SPY", ABOVE, 0.025),
    ("BRK-B close >= 500", CLOSE, "BRK.B", ABOVE, 500.0),    # Massive's spelling
])
def test_a_condition_reads_from_its_text_and_back(text, kind, ticker, op, level):
    condition = parse(text)
    assert (condition.kind, condition.ticker, condition.op) == (kind, ticker, op)
    assert condition.level == pytest.approx(level)
    assert parse(condition.text) == condition


def test_a_date_reads_with_a_ticker_or_without():
    assert parse("MSFT date 2027-03-15") == Condition(DATE, "MSFT", day=date(2027, 3, 15))
    assert parse("date 2027-03-15").text == "date 2027-03-15"


@pytest.mark.parametrize("text, says", [
    ("MSFT", "can't read"),
    ("MSFT close < 400", "can't read"),
    ("MSFT close <= -400", "above zero"),
    ("MSFT close <= 0", "above zero"),
    ("MSFT close <= 5%", "a day's move is a percent"),
    ("SPY day <= -3", "a day's move is a percent"),
    ("SPY day <= 3%", "a day's fall is below zero"),        # met on almost every day
    ("SPY day <= -100%", "above -100%"),
    ("SPY day >= -3%", "a day's rise is above zero"),
    ("MSFT date 2027-02-30", "isn't a day"),
])
def test_a_condition_that_cant_be_meant_is_refused(text, says):
    with pytest.raises(ValueError, match=says):
        parse(text)


def test_a_condition_says_itself_in_words():
    assert parse("MSFT close <= 400").words == "MSFT closes at or below 400"
    assert parse("AAPL touch >= 300").words == "AAPL trades at or above 300"
    assert parse("SPY day <= -3%").words == "SPY falls 3% or more in a day"
    assert parse("MSFT date 2027-03-15").words == "MSFT on 2027-03-15"


# ------------------------------------------------- just short, at, beyond
@pytest.mark.parametrize("text, short, at, past", [
    ("MSFT close <= 400", row(400.01, low=399), row(400.0), row(399.99)),
    ("MSFT close >= 420", row(419.99, high=421), row(420.0), row(420.01)),
    ("MSFT touch <= 400", row(405, low=400.01), row(405, low=400.0), row(405, low=399.0)),
    ("MSFT touch >= 420", row(405, high=419.99), row(405, high=420.0), row(405, high=421.0)),
    ("MSFT day <= -10%", row(369.01), row(369.0), row(368.0)),          # from 410
    ("MSFT day >= 10%", row(450.99), row(451.0), row(452.0)),
])
def test_each_condition_short_of_at_and_beyond_its_level(text, short, at, past):
    assert run(text, [short]).events == ()
    for met in (at, past):
        (event,) = run(text, [met]).events
        assert event.day == MON and event.close == met.close


def test_a_price_stops_at_its_first_session_and_a_days_move_goes_on():
    lower = [row(p) for p in (405, 395, 390, 398, 401)]
    found = run("MSFT close <= 400", lower)
    assert [e.day for e in found.events] == [WEEK[1]] and found.progress.looked == WEEK[1]
    swings = [row(p) for p in (390, 391, 370, 371, 350)]    # -4.9%, +0.3%, -5.4%, +0.3%, -5.7%
    found = run("MSFT day <= -4%", swings)
    assert [e.day for e in found.events] == [WEEK[0], WEEK[2], WEEK[4]]
    assert found.progress == Progress(WEEK[4], WEEK[4])
    assert found.events[0].note == "-4.9% from 410.00 on 2026-10-30"


def test_a_gap_through_the_level_shows_the_open():
    (event,) = run("MSFT close <= 400", [row(385, open_=380.1, low=378)]).events
    assert event.note == "opened at 380.10, already below 400"
    (event,) = run("MSFT touch >= 420", [row(431, open_=430)]).events
    assert event.note == "opened at 430.00, already above 420"
    assert run("MSFT close <= 400", [row(395, open_=405)]).events[0].note == ""


# ------------------------------------------------------------------ splits
def four_for_one(day):
    return Split("MSFT", day, 1, 4)


def test_a_level_follows_a_split_executed_after_the_day_it_was_set():
    split = (four_for_one(WEEK[1]),)
    after = [row(410), row(102.5), row(101), row(99.5, open_=100.5)]
    found = run("MSFT close <= 400", after, split)
    (event,) = found.events
    assert event.day == WEEK[3] and event.level == pytest.approx(100.0)
    assert event.note == "400 is 100.00 since the split" and found.warnings == ()
    # Executed on the day it was set: the level is on the new scale already.
    assert run("MSFT close <= 100", [row(101), row(99)], (four_for_one(SET),),
               previous=(SET, 102.0)).events[0].level == pytest.approx(100.0)


def test_a_reverse_split_and_two_in_a_row():
    reverse = (Split("MSFT", WEEK[0], 10, 1),)                       # 1-for-10
    (event,) = run("MSFT close >= 5", [row(49.9), row(50)], reverse, previous=(SET, 4.5)).events
    assert (event.day, event.level) == (WEEK[1], pytest.approx(50.0))
    two = (four_for_one(WEEK[0]), Split("MSFT", WEEK[2], 2, 3))      # 4-for-1, then 3-for-2
    rows = [row(102.5), row(102), row(68), row(400 / 6)]
    (event,) = run("MSFT close <= 400", rows, two).events
    assert event.day == WEEK[3] and event.level == pytest.approx(400 / 6)


def test_a_split_isnt_a_days_move():
    split = (four_for_one(WEEK[0]),)
    assert run("MSFT day <= -3%", [row(102)], split).events == ()
    assert len(run("MSFT day <= -3%", [row(99)], split).events) == 1


def test_an_unlisted_split_still_counts_and_says_so():
    (event,) = run("MSFT close <= 400", [row(102.5, open_=102.6)]).events
    assert "the size of a 4:1 split, and none is listed" in event.note
    # The other way it would hide a rise: the gap is said, though nothing's met.
    found = run("MSFT close >= 420", [row(102.5, open_=102.6)])
    assert found.events == () and "may be an unlisted split" in found.warnings[0]


def test_the_scaled_level_agrees_with_adjusted_prices_on_simulated_paths():
    """The invariance in the docstring: as-traded prices against the scaled
    level give the same first session as split-adjusted prices against the
    level as set, with splits on random days."""
    rng, pick = np.random.default_rng(184), random.Random(184)
    days = trading_days(MON, MON + timedelta(days=364))
    met = 0
    for _ in range(200):
        adjusted = 100 * np.exp(np.cumsum(rng.normal(-0.02**2 / 2, 0.02, len(days))))
        lows = adjusted * np.exp(-np.abs(rng.normal(0, 0.01, len(days))))
        splits = [Split("MSFT", days[i], *pick.choice([(1, 2), (2, 3), (1, 4), (10, 1)]))
                  for i in sorted(pick.sample(range(len(days)), pick.randint(0, 3)))]
        scale = np.ones(len(days))                    # as traded = adjusted x scale
        for s in splits:
            scale[days.index(s.executed):] *= s.split_from / s.split_to
        level = pick.uniform(70, 98)
        kind = pick.choice([CLOSE, TOUCH])
        traded = [DayRow("MSFT", c * k, c * k, lo * k, c * k, 1.0)
                  for c, lo, k in zip(adjusted, lows, scale)]
        found = replay(Condition(kind, "MSFT", BELOW, level), SET, Progress(),
                       list(zip(days, traded)), splits)
        fixed = adjusted if kind == CLOSE else lows
        expected = next((d for d, x in zip(days, fixed) if x <= level), None)
        assert (found.events[0].day if found.events else None) == expected
        met += bool(found.events)
    assert 60 < met < 200                             # both answers were tried


# ----------------------------------------------------- catching up, waiting
@pytest.mark.parametrize("text", ["MSFT close <= 395", "MSFT touch >= 415", "MSFT day <= -2%"])
def test_catching_up_gives_the_events_of_running_every_day(text):
    rng = np.random.default_rng(7)
    days = trading_days(MON, MON + timedelta(days=60))
    closes = 410 * np.exp(np.cumsum(rng.normal(0, 0.015, len(days))))
    rows = [None if i % 11 == 5 else row(c, low=c * 0.99, high=c * 1.01)
            for i, c in enumerate(closes)]
    splits = (Split("MSFT", days[20], 2, 3),)
    rows = [r if r is None or d < days[20] else
            DayRow("MSFT", *(x * 2 / 3 for x in (r.open, r.high, r.low, r.close)), 1.0)
            for d, r in zip(days, rows)]
    whole = run(text, rows, splits, days=days)
    progress, previous, events = Progress(), (SET, 410.0), []
    for d, r in zip(days, rows):
        if events and " day " not in text:
            break
        found = replay(parse(text), SET, progress, [(d, r)], splits, previous)
        progress, previous = found.progress, (d, r.close) if r else previous
        events += found.events
    assert tuple(events) == whole.events and whole.events
    assert progress == whole.progress


def test_already_beyond_waits_for_the_price_to_come_back():
    below = parse("MSFT close <= 400")
    assert already_met(below, SET, SET, 395.0, ()) and not already_met(below, SET, SET, 401.0, ())
    waiting = Progress(waiting=True)
    rows = [row(395), row(390), row(405), row(406), row(399)]
    beyond = (SET, 395.0)                             # the close it was set against
    found = run("MSFT close <= 400", rows, progress=waiting, previous=beyond)
    assert [e.day for e in found.events] == [WEEK[4]] and not found.progress.waiting
    assert run("MSFT close <= 400", rows[:2], progress=waiting, previous=beyond
               ).progress == Progress(WEEK[1], WEEK[1], True)
    # A touch comes back on a close too, and that session itself doesn't count.
    found = run("MSFT touch <= 400", [row(405, low=390), row(404, low=399)], progress=waiting,
                previous=beyond)
    assert [e.day for e in found.events] == [WEEK[1]]


def test_a_close_that_came_in_after_it_was_set_can_be_the_price_coming_back():
    # Set after the close and before Massive has it, so against the day before's.
    waiting = Progress(waiting=True)
    found = run("MSFT close <= 400", [row(399)], progress=waiting, previous=(SET, 405.0))
    assert [e.day for e in found.events] == [WEEK[0]]
    # Only the first replay asks: later ones have their own sessions to go by.
    later = Progress(WEEK[0], WEEK[0], True)
    assert run("MSFT close <= 400", [row(399)], progress=later, previous=(WEEK[0], 405.0),
               days=WEEK[1:]).events == ()


def test_already_met_puts_the_close_on_the_scale_of_the_day_its_set():
    split = (four_for_one(MON),)                      # the newest close is from before it
    assert already_met(parse("MSFT close <= 105"), MON, SET, 410.0, split)
    assert not already_met(parse("MSFT close <= 100"), MON, SET, 410.0, split)
    assert not already_met(parse("SPY day <= -3%"), MON, SET, 410.0, ())


def test_a_session_with_no_trades_isnt_checked_and_a_halt_is_bridged():
    halted = [row(408), None, None, row(300)]
    found = run("MSFT day <= -20%", halted)
    (event,) = found.events
    assert event.day == WEEK[3] and event.note == "-26.5% from 408.00 on 2026-11-02"
    gap = run("MSFT close <= 400", halted[:3]).progress
    assert (gap.looked, gap.checked) == (WEEK[2], WEEK[0])
    # With no close before it, a day's move can't be judged.
    first = run("MSFT day <= -3%", [row(408), row(300)], previous=None)
    assert [e.day for e in first.events] == [WEEK[1]]
    assert run("MSFT day <= -3%", [row(408)], previous=None).progress.checked is None


def test_sessions_are_replayed_once_in_order():
    with pytest.raises(ValueError, match="once each, in order"):
        run("MSFT close <= 400", [row(1), row(2)], days=[WEEK[1], WEEK[0]])
    with pytest.raises(ValueError, match="once each, in order"):
        run("MSFT close <= 400", [row(410)], progress=Progress(WEEK[0], WEEK[0]))


# ---------------------------------------------------------------- sessions
@pytest.mark.parametrize("kind, at, first", [
    (CLOSE, datetime(2026, 11, 2, 8, 0), WEEK[0]),        # before the open
    (TOUCH, datetime(2026, 11, 2, 8, 0), WEEK[0]),
    (CLOSE, datetime(2026, 11, 2, 11, 0), WEEK[0]),       # during it: the close is ahead
    (TOUCH, datetime(2026, 11, 2, 11, 0), WEEK[1]),       # its low may be past
    (DAY, datetime(2026, 11, 2, 16, 0), WEEK[1]),         # after the close
    (CLOSE, datetime(2026, 11, 7, 12, 0), date(2026, 11, 9)),       # a Saturday
    (CLOSE, datetime(2026, 11, 25, 17, 0), date(2026, 11, 27)),     # over Thanksgiving
])
def test_the_first_session_an_alert_can_be_met_in(kind, at, first):
    assert first_session(kind, at) == first


def test_what_is_due_what_is_behind_and_when_it_ends():
    alert = Alert(parse("MSFT close <= 400"), datetime(2026, 10, 30, 18, 0), "why")
    assert sessions_due(alert, WEEK[2]) == behind(alert, WEEK[2]) == WEEK[:3]
    halted = Alert(alert.condition, alert.set_at, "why", progress=Progress(WEEK[2], WEEK[0]))
    assert sessions_due(halted, WEEK[4]) == WEEK[3:] and behind(halted, WEEK[4]) == WEEK[1:]
    ending = Alert(alert.condition, alert.set_at, "why", until=WEEK[1])
    assert sessions_due(ending, WEEK[4]) == WEEK[:2] and not expired(ending)
    done = Alert(alert.condition, alert.set_at, "why", until=date(2026, 11, 8),
                 progress=Progress(WEEK[4], WEEK[4]))
    assert expired(done) and sessions_due(done, date(2026, 11, 20)) == []


@pytest.mark.parametrize("typed, level", [("1,250.50", 1250.5), ("$1,250", 1250.0),
                                          ("3500", 3500.0), (".5", 0.5)])
def test_a_comma_is_only_between_thousands(typed, level):
    assert parse(f"MSFT close <= {typed}").level == level


@pytest.mark.parametrize("typed", ["3,5", "10,00", "0,5", "1,2500", "1250,50"])
def test_a_decimal_comma_is_refused_not_read_as_ten_times_more(typed):
    with pytest.raises(ValueError, match="can't read"):
        parse(f"MSFT close <= {typed}")


def test_a_preferred_isnt_read_as_the_stock_its_capitals_spell():
    for typed in ("TpC", "BCpC", "XYZp"):
        with pytest.raises(ValueError, match=f"{typed} is a preferred"):
            parse(f"{typed} close <= 20")
    for typed in ("msft", "Msft", "MSFT", "App", "SPY"):
        assert parse(f"{typed} close <= 20").ticker == typed.upper()
