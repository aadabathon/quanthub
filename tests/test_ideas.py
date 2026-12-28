"""The idea record's rules and math (D197): the window, what's typed, the
yardstick, the lean, the test that counts days, and the planned reads."""

import json
from datetime import date, datetime

import numpy as np
import pytest

from quant_hub.data.desk import resolves_on
from quant_hub.data.ideas import (
    BEAT,
    HORIZON,
    LAG,
    NEW_YORK,
    RESOLVED,
    Forecast,
    Idea,
    IdeaError,
    Outcome,
    Yardstick,
    closing,
    last_finished,
    parse_direction,
    parse_quantiles,
    parse_source,
    read_written,
    starts_on,
    window,
)
from quant_hub.models import ideas as model
from quant_hub.models.ideas import BETA_SESSIONS, Leaned, lean_record, verdicts

MONDAY, TUESDAY = date(2026, 12, 28), date(2026, 12, 29)


def ny(*parts) -> datetime:
    return datetime(*parts, tzinfo=NEW_YORK)


# ---------------------------------------------------------------- the window
@pytest.mark.parametrize("at, start, finished", [
    (ny(2026, 12, 26, 12), MONDAY, date(2026, 12, 24)),             # Saturday
    (ny(2026, 12, 28, 9, 29), MONDAY, date(2026, 12, 24)),          # before the open
    (ny(2026, 12, 28, 9, 30), TUESDAY, date(2026, 12, 24)),         # it has opened
    (ny(2026, 12, 28, 16, 0), TUESDAY, MONDAY),                     # it has closed
    (ny(2026, 12, 24, 13, 0), MONDAY, date(2026, 12, 24)),          # an early close
    (ny(2026, 12, 24, 12, 59), MONDAY, date(2026, 12, 23)),
])
def test_a_window_starts_at_the_next_session_that_hasnt_opened(at, start, finished):
    assert starts_on(at) == start and last_finished(at) == finished


def test_times_are_read_in_new_york():
    central = datetime.fromisoformat("2026-12-28T08:29:00-06:00")        # 9:29 in New York
    assert starts_on(central) == MONDAY
    assert starts_on(datetime.fromisoformat("2026-12-28T08:30:00-06:00")) == TUESDAY
    assert closing(date(2026, 12, 24)) == ny(2026, 12, 24, 13)


def test_a_window_is_63_sessions_after_its_start():
    end = resolves_on(MONDAY, HORIZON)
    assert end == date(2027, 3, 31) and len(window(MONDAY, end)) == HORIZON + 1


# ------------------------------------------------------------------- typed
def test_quantiles_are_percents_or_fractions():
    assert parse_quantiles("-15%,-5%,3%,11%,25%") == pytest.approx((-.15, -.05, .03, .11, .25))
    assert parse_quantiles("-0.15, -0.05, 0.03, 0.11, 0.25") == (-.15, -.05, .03, .11, .25)


@pytest.mark.parametrize("typed, says", [
    ("-15,-5,3,11,25", "-15 reads as -1,500%"),
    ("1%,2%", "5 numbers"),
    ("5%,4%,6%,7%,8%", "can't fall"),
    ("a,b,c,d,e", "isn't a number"),
    ("nan,0,0,0,0", "isn't a finite number"),
])
def test_quantiles_that_cant_be_right_are_refused(typed, says):
    with pytest.raises(IdeaError, match=says):
        parse_quantiles(typed)


def test_a_direction_and_a_source_are_from_short_lists():
    assert [parse_direction(d) for d in ("beat", "Long", "lag", " short ")] == [BEAT, BEAT, LAG,
                                                                              LAG]
    with pytest.raises(IdeaError, match="beat, long, lag, short"):
        parse_direction("up")
    with pytest.raises(IdeaError, match="me, llm, person, screen"):
        parse_source("a friend")


WRITTEN = {"name": "aapl", "direction": "long", "source": "me", "author": "LLM",
           "written_at": "2026-12-27T14:15:28-06:00", "horizon_sessions": 63,
           "levels": [0.05, 0.25, 0.5, 0.75, 0.95], "quantiles": [-.15, -.05, .03, .11, .25],
           "as_of": "2026-12-24", "measure": "ignored"}


def test_a_file_is_read_and_its_other_fields_ignored():
    w = read_written(json.dumps(WRITTEN))
    assert (w.symbol, w.direction, w.source, w.author, w.why) == ("AAPL", BEAT, "me", "llm", "")
    assert w.quantiles == (-.15, -.05, .03, .11, .25) and starts_on(w.written_at) == MONDAY


@pytest.mark.parametrize("change, says", [
    ({"quantiles": [-.15, None, .03, None, .25]}, "isn't filled in: no number at 25%, 75%"),
    ({"quantiles": None}, "it has no quantiles"),
    ({"author": ""}, "it has no author"),
    ({"horizon_sessions": 21}, "horizon is 21 sessions"),
    ({"levels": [0.1, 0.25, 0.5, 0.75, 0.9]}, "levels aren't 5%"),
    ({"quantiles": ["-15%", 0, 0, 0, 0]}, "must be numbers"),
    ({"quantiles": [-.15, -.05]}, "5 numbers"),
    ({"written_at": "Sunday"}, "isn't a date and time"),
    ({"direction": "long (held)"}, "a direction is"),
])
def test_a_file_that_cant_be_taken_says_why(change, says):
    with pytest.raises(IdeaError, match=says):
        read_written(json.dumps(WRITTEN | change))


def test_a_file_that_isnt_a_forecast_says_so():
    with pytest.raises(IdeaError, match="isn't JSON"):
        read_written("AAPL up")
    with pytest.raises(IdeaError, match="isn't one forecast"):
        read_written("[]")


# ----------------------------------------------------------- the yardstick
def closes_of(returns) -> np.ndarray:
    return 100 * np.concatenate([[1.0], np.cumprod(1 + np.asarray(returns))])


def test_the_yardstick_is_the_regressions():
    rng = np.random.default_rng(5)
    m = rng.normal(0.0004, 0.01, BETA_SESSIONS)
    r = 0.0002 + 1.4 * m + rng.normal(0, 0.02, BETA_SESSIONS)
    y = model.yardstick(closes_of(r), closes_of(m), MONDAY)
    design = np.column_stack([np.ones(BETA_SESSIONS), m])
    (a, beta), *_ = np.linalg.lstsq(design, r, rcond=None)
    left = r - a - beta * m
    var = left @ left / (BETA_SESSIONS - 2)
    assert y.beta == pytest.approx(beta)
    assert y.usual == pytest.approx(np.sqrt(var * HORIZON))
    assert y.beta_error == pytest.approx(np.sqrt(var * np.linalg.inv(design.T @ design)[1, 1]))
    assert y.through == MONDAY


def test_no_edge_averages_zero_and_its_middle_is_below_zero():
    s = 0.3
    y = np.exp(s * np.random.default_rng(1).standard_normal(2_000_000) - s * s / 2) - 1
    q = model.no_edge(s)
    assert abs(y.mean()) < 0.001 and q[2] == pytest.approx(np.exp(-s * s / 2) - 1)
    assert [np.mean(y <= x) for x in q] == pytest.approx([.05, .25, .5, .75, .95], abs=0.002)


def test_a_yardstick_that_cant_be_worked_out_says_why():
    flat, up = np.full(BETA_SESSIONS + 1, 100.0), closes_of(np.tile([.01, -.01], 126))
    with pytest.raises(IdeaError, match="market's closes don't move"):
        model.yardstick(up, flat, MONDAY)
    with pytest.raises(IdeaError, match="nothing of its own"):
        model.yardstick(up, up, MONDAY)
    with pytest.raises(IdeaError, match="needs 253 closes"):
        model.yardstick(up[1:], up[1:], MONDAY)
    with pytest.raises(IdeaError, match="above zero"):
        model.yardstick(np.where(np.arange(253) == 9, 0.0, up), up, MONDAY)


# ---------------------------------------------------------- one idea by hand
def the_example():
    """The design's: beta 1.2, a usual move of 12%, AAPL +9%, SPY +4%."""
    yard = Yardstick(1.2, 0.1, 0.12, model.no_edge(0.12), date(2026, 12, 24))
    idea = Idea("AAPL", BEAT, "me", "", ny(2026, 12, 26, 12), ny(2026, 12, 26, 12), MONDAY,
                resolves_on(MONDAY, HORIZON), "file", yard, id=1)
    outcome = Outcome(1, RESOLVED, 0.042, tuple(np.linspace(100, 109, 64)),
                      tuple(np.linspace(500, 520, 64)), "", ny(2027, 4, 1, 7))
    forecast = Forecast(1, "me", (-.15, -.05, .03, .11, .25), ny(2026, 12, 26, 13),
                        ny(2026, 12, 26, 13))
    return idea, forecast, outcome


def test_the_designs_example_by_hand():
    idea, forecast, outcome = the_example()
    assert model.result(outcome.closes, outcome.market, 1.2) == pytest.approx(0.042)
    u = model.lean(forecast.quantiles, idea.yardstick)
    row = model.leaned(idea, outcome, u)
    assert round(u, 2) == 0.31 and round(row.gains.sum() / 0.12, 2) == 0.35
    assert len(row.days) == HORIZON and date.fromordinal(int(row.days[0])) == TUESDAY
    whole = model.whole_record([(idea, forecast, outcome)])
    assert whole.skill == pytest.approx(1 - 0.110 / 0.141, abs=0.005)
    assert (whole.middle, whole.wide) == (1.0, 1.0)


def test_a_bold_call_leans_no_more_than_one_usual_move():
    idea, *_ = the_example()
    assert model.lean((0, .5, .9, 1, 2), idea.yardstick) == 1.0
    assert model.lean((-1, -.9, -.8, -.5, 0), idea.yardstick) == -1.0


def test_the_daily_gains_add_up_to_the_result():
    rng = np.random.default_rng(2)
    p, q = closes_of(rng.normal(0, .03, 63)), closes_of(rng.normal(0, .01, 63))
    assert model.daily_gains(p, q, 1.3).sum() == pytest.approx(model.result(p, q, 1.3))
    with pytest.raises(ValueError):
        model.daily_gains(p, q[1:], 1.3)


# ------------------------------------------------------------------- many
def rows_of(rng, n, *, edge=0.0, shared=0.0, beats=False, per_week=5):
    """``n`` made-up ideas at five a week: overlapping windows, a common move
    of correlation ``shared``, and an edge of ``edge`` along each lean."""
    weeks = -(-n // per_week)
    common = rng.standard_normal(weeks * 5 + HORIZON)
    leans = 0.3 * rng.standard_normal(n)
    if beats:
        leans = np.abs(leans)
    rms = np.sqrt((leans ** 2).mean())
    own = np.sqrt(1 - shared) * rng.standard_normal((n, HORIZON))
    out = []
    for i, u in enumerate(leans):
        days = np.arange(HORIZON) + 5 * (i // per_week)
        moves = own[i] + np.sqrt(shared) * common[days] + edge * u / rms / np.sqrt(HORIZON)
        out.append(Leaned(u, 0.2, days + 740_000, moves * 0.2 / np.sqrt(HORIZON)))
    return out


def test_the_record_is_the_sums_written_out():
    rows = rows_of(np.random.default_rng(3), 40)
    u = np.array([r.lean for r in rows])
    z = np.array([r.gains.sum() / r.usual for r in rows])
    by_day: dict[int, float] = {}
    for r in rows:
        for day, g in zip(r.days, r.gains):
            by_day[int(day)] = by_day.get(int(day), 0.0) + r.lean / r.usual * g
    daily = np.array(list(by_day.values()))
    got = lean_record(rows)
    size = np.sqrt((u @ u) * (z @ z))
    assert got.n == 40 and got.c == pytest.approx((u @ z) / size)
    assert got.t == pytest.approx(daily.sum() / np.sqrt(daily @ daily))
    assert got.give == pytest.approx(1.95996 * abs(got.c / got.t), rel=1e-4)


def test_picks_that_all_lean_up_and_all_win_are_an_edge():
    days = np.arange(HORIZON) + 740_000
    rows = [Leaned(0.3, 0.2, days + 70 * i, np.full(HORIZON, 0.001)) for i in range(30)]
    assert lean_record(rows).c == pytest.approx(1.0)


def test_no_lean_or_no_ideas_is_no_number():
    days = np.arange(HORIZON) + 740_000
    assert lean_record([]) == model.Lean(0, None, None, None)
    assert lean_record([Leaned(0.0, 0.2, days, np.full(HORIZON, 0.001))]).c is None
    assert model.whole_record([]).skill is None


def test_counting_days_isnt_fooled_by_stocks_that_move_together():
    """With no edge, every pick a beat, and own moves correlated 0.1, the
    ordinary test on ideas finds an edge about a third of the time. Counting
    days stays near 5% (600 records: a standard error of 0.9 points)."""
    rng = np.random.default_rng(11)
    ideas = days = 0
    for _ in range(600):
        rows = rows_of(rng, 100, shared=0.1, beats=True)
        g = np.array([r.lean * r.gains.sum() / r.usual for r in rows])
        ideas += abs(g.mean() / (g.std(ddof=1) / 10)) > 1.96
        days += abs(lean_record(rows).t) > 1.96
    assert ideas / 600 > 0.2
    assert 0.02 < days / 600 < 0.085


def test_a_real_edge_shows_by_the_second_read_most_of_the_time():
    """The design's 0.20, half beats and half lags: 85% by 250."""
    rng = np.random.default_rng(12)
    found = [any(v.found and v.t > 0 for v in verdicts(rows_of(rng, 250, edge=0.2, shared=0.05)))
             for _ in range(120)]
    assert 0.74 < np.mean(found) < 0.97


# ------------------------------------------------------------ the planned reads
def test_a_verdict_comes_at_125_and_250_and_not_between():
    rows = rows_of(np.random.default_rng(4), 260)
    assert verdicts(rows[:124]) == ()
    (first,) = verdicts(rows[:125])
    assert (first.at, first.bound) == (125, 2.797) and first.t == lean_record(rows[:125]).t
    assert verdicts(rows[:249]) == (first,)                    # it doesn't move with later ideas
    both = verdicts(rows)
    assert [v.at for v in both] == [125, 250] and both[1].t == lean_record(rows[:250]).t
    assert {v.says for v in both} == {"can't be told from luck"}


def test_a_verdict_that_finds_an_edge_is_the_last():
    rng = np.random.default_rng(6)
    (good,) = verdicts(rows_of(rng, 250, edge=1.0))
    assert good.at == 125 and good.says == "better than luck"
    (bad,) = verdicts(rows_of(rng, 250, edge=-1.0))
    assert bad.says == "worse than luck"


def test_the_bounds_are_obrien_and_flemings():
    (n1, b1), (n2, b2) = model.READS
    assert n2 == 2 * n1 and b1 == pytest.approx(b2 * np.sqrt(2), abs=0.002)
