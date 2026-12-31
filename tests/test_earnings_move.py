"""The priced move (``models/earnings_move.py``, D164): the design's tests
1–9, on synthetic chains with a known release.

Every world is a mixture of lognormals: ordinary sessions of variance
:math:`v`, plus, at expiries on or after the reacting session, a release
whose log move is a compensated mixture of normals. So every option has a
closed-form price (Black's formula per component), and Monte Carlo checks
it (test 8).
"""

import math
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from earnings_fixtures import (
    FAT,
    FRIDAYS,
    MONDAY_CLOSE,
    NORMAL,
    NY,
    PHI,
    THURSDAY,
    TWO_WAY,
    TWO_WAY_WIDE,
    Jump,
    S,
    V,
    world_chain,
)
from quant_hub.data import trading_calendar
from quant_hub.data.earnings import reactions, releases, sessions
from quant_hub.data.filings import Filing
from quant_hub.data.options import OptionChain, OptionQuote
from quant_hub.models.earnings_move import (
    AT_THE_MONEY,
    CALENDAR,
    MODEL_FREE,
    NO_EXPIRIES,
    NO_READING,
    NO_RELEASE,
    NO_SUM_NOTE,
    PRICED,
    SPREAD,
    call_wing,
    lognormal_absolute_move,
    priced_move,
    put_wing,
    snapshot_time,
    split,
)

# ------------------------------------------------------- 1. the lognormal world

@pytest.mark.parametrize("at", [MONDAY_CLOSE,                                   # N = 4, 8
                                datetime(2026, 11, 16, 10, 0, tzinfo=NY),       # f = 0.92
                                datetime(2026, 11, 18, 16, 0, tzinfo=NY)])      # N = 2, 6
@pytest.mark.parametrize("rate", [0.0, 0.04])
def test_a_lognormal_world_gives_back_its_release_and_its_ordinary_days(at, rate):
    move = priced_move(world_chain(at, FRIDAYS, THURSDAY, rate=rate), at, THURSDAY)
    assert move.status == PRICED and move.method == MODEL_FREE
    assert move.first.expiry == FRIDAYS[0] and move.second.expiry == FRIDAYS[1]
    # At the money: exact, since the smile is flat.
    assert move.other.release == pytest.approx(S**2, rel=1e-8)
    assert move.other.ordinary == pytest.approx(V, rel=1e-8)
    # Model-free: through the real quote sum, within its discretization.
    assert move.estimate.release == pytest.approx(S**2, rel=5e-3)
    assert move.estimate.ordinary == pytest.approx(V, rel=5e-3)
    assert move.move == pytest.approx(math.sqrt(S**2 + V), rel=3e-3)
    assert move.ordinary_vol == pytest.approx(0.25, rel=3e-3)


def test_the_quote_sums_discretization_is_small_and_measured():
    """The tolerance above, measured: with 161 strikes over −8 to +6
    standard deviations, each expiry's sum is within 0.2% of its total."""
    chain = world_chain(MONDAY_CLOSE, FRIDAYS, THURSDAY)
    move = priced_move(chain, MONDAY_CLOSE, THURSDAY)
    for reading in (move.first, move.second):
        truth = V * reading.sessions + S**2
        assert reading.model_free.mid == pytest.approx(truth, rel=2e-3)
        assert reading.at_the_money.mid == pytest.approx(truth, rel=1e-9)


# ------------------------------------------------------------- 2. the shape

@pytest.mark.parametrize(("jump", "low", "high"), [
    (TWO_WAY, 0.25, 0.50),                # the design: +33% to +41%
    (TWO_WAY_WIDE, 0.35, 0.60),           # +49% to +53%
    (FAT, -0.30, -0.18),                  # about −24%
])
def test_at_the_money_reads_the_shape_and_model_free_doesnt(jump, low, high):
    move = priced_move(world_chain(MONDAY_CLOSE, FRIDAYS, THURSDAY, jump=jump),
                       MONDAY_CLOSE, THURSDAY)
    assert move.estimate.release == pytest.approx(jump.log_contract, rel=5e-3)
    assert low < move.other.release / jump.log_contract - 1 < high


@pytest.mark.parametrize(("jump", "words"), [
    (NORMAL, "agree within the quotes' spread"),
    (TWO_WAY, "a move either way"),
    (FAT, "fat tail"),
])
def test_the_shape_sentence(jump, words):
    move = priced_move(world_chain(MONDAY_CLOSE, FRIDAYS, THURSDAY, jump=jump, spread=0.01),
                       MONDAY_CLOSE, THURSDAY)
    assert words in move.shape


# ------------------------------------------------------------- 3. the clock

def test_sessions_split_exactly_and_calendar_days_by_the_designs_formula():
    """Over Thanksgiving: Monday's close to Friday is 3 sessions and 4
    days; to the next Friday, 8 sessions and 11 days."""
    at = datetime(2026, 11, 23, 16, 0, tzinfo=NY)
    expiries = (date(2026, 11, 27), date(2026, 12, 4))
    reaction = date(2026, 11, 24)
    move = priced_move(world_chain(at, expiries, reaction), at, reaction)
    first, second = move.first, move.second
    assert (first.sessions, second.sessions) == (3, 8)
    assert move.other.release == pytest.approx(S**2, rel=1e-8)
    w1, w2 = first.at_the_money.mid, second.at_the_money.mid
    calendar = split(w1, w2, first.dte, second.dte)
    error = V * (first.sessions - (second.sessions - first.sessions) * first.dte
                 / (second.dte - first.dte))
    assert calendar.release - S**2 == pytest.approx(error, rel=1e-6)
    assert error / V == pytest.approx(3 - 5 * 4 / 7, rel=1e-6)    # 0.14 of a session


def test_the_clock_across_new_year_matches_a_hand_count():
    """From the close on Friday, December 29, by hand: January 1 is a
    holiday, so the sessions to January 5 are the 2nd, 3rd, 4th and 5th (4).
    The 8th to the 12th add 5 (9). The totals are given, not built from a
    count, so v = (0.00475 - 0.00350) / 5 = 0.00025 and
    s² = 0.00350 - 4 * 0.00025 = 0.00250."""
    year = date.today().year + 1
    while date(year, 1, 1).weekday() != 0:            # the next Monday New Year
        year += 1
    at = datetime(year - 1, 12, 29, 16, 0, tzinfo=NY)
    reaction = date(year, 1, 2)
    expiries = (date(year, 1, 5), date(year, 1, 12))
    chain = world_chain(at, expiries, reaction, symbol="MSFT",
                        totals={expiries[0]: 0.00350, expiries[1]: 0.00475})
    move = priced_move(chain, at, reaction)
    assert move.status == PRICED and move.method == MODEL_FREE
    assert (move.first.expiry, move.second.expiry) == expiries
    assert (move.first.sessions, move.second.sessions) == (4, 9)
    # At the money: exact, since the smile is flat.
    assert move.other.ordinary == pytest.approx(0.00025, rel=1e-8)
    assert move.other.release == pytest.approx(0.00250, rel=1e-8)
    # Model-free: through the real quote sum, within its discretization.
    assert move.estimate.ordinary == pytest.approx(0.00025, rel=5e-3)
    assert move.estimate.release == pytest.approx(0.00250, rel=5e-3)


@pytest.mark.parametrize(("c1", "n1", "c2", "n2", "days", "share"), [
    (7, 5, 14, 10, 0.0, 0.0),             # Friday, to the next two Fridays
    (1, 1, 8, 6, 0.29, 0.028),            # Thursday, to Friday and the next
    (2, 2, 9, 7, 0.57, 0.057),            # Wednesday
    (4, 4, 11, 9, 1.14, 0.113),           # Monday
    (4, 4, 18, 13, 1.43, 0.142),          # Monday, two weeks on over a holiday
])
def test_the_designs_clock_table(c1, n1, c2, n2, days, share):
    w1, w2 = V * n1 + S**2, V * n2 + S**2
    assert split(w1, w2, n1, n2).release == pytest.approx(S**2, rel=1e-12)
    error = split(w1, w2, c1, c2).release - S**2
    assert error / V == pytest.approx(days, abs=0.005)
    assert error / S**2 == pytest.approx(share, abs=0.0005)


# ----------------------------------------------------------- 4. the failures

def test_a_release_after_the_first_expiry_reads_negative_and_asks_about_the_date():
    actual = date(2026, 11, 23)                       # after Friday the 20th
    chain = world_chain(MONDAY_CLOSE, FRIDAYS, actual)
    move = priced_move(chain, MONDAY_CLOSE, THURSDAY)
    n1, n2 = move.first.sessions, move.second.sessions
    assert move.status == NO_RELEASE and not move.shown and move.move is None
    assert move.other.release == pytest.approx(-n1 * S**2 / (n2 - n1), rel=1e-8)
    assert "no release before 2026-11-20: is the date right?" in move.note


def test_less_variance_in_the_later_expiry_is_the_calendar_failure_unless_the_spread_allows_it():
    totals = {FRIDAYS[0]: 0.0060, FRIDAYS[1]: 0.0058}
    tight = priced_move(world_chain(MONDAY_CLOSE, FRIDAYS[:2], THURSDAY, totals=totals),
                        MONDAY_CLOSE, THURSDAY)
    assert tight.status == CALENDAR and tight.move is None and tight.band is None
    assert "can't separate the release from the ordinary days" in tight.note
    loose = priced_move(world_chain(MONDAY_CLOSE, FRIDAYS[:2], THURSDAY, totals=totals,
                                    spread=0.05), MONDAY_CLOSE, THURSDAY)
    assert loose.status == SPREAD and loose.shown and loose.move is not None
    assert "inside the quotes' spread" in loose.note


def test_no_two_expiries_after_the_release():
    chain = world_chain(MONDAY_CLOSE, FRIDAYS, THURSDAY)
    move = priced_move(chain, MONDAY_CLOSE, date(2026, 12, 7))
    assert move.status == NO_EXPIRIES and "no stored expiry on or after 2026-12-07" in move.note


def test_quotes_without_bids_give_no_reading():
    chain = world_chain(MONDAY_CLOSE, FRIDAYS, THURSDAY)
    bidless = OptionChain(chain.symbol, chain.source, chain.as_of, chain.spot, chain.rate,
                          chain.dividend_yield,
                          tuple(OptionQuote(q.option_type, q.strike, q.dte, 0.0, q.ask)
                                for q in chain.quotes))
    assert priced_move(bidless, MONDAY_CLOSE, THURSDAY).status == NO_READING


def test_short_wings_are_filled_and_model_free_still_leads():
    chain = world_chain(MONDAY_CLOSE, FRIDAYS, THURSDAY, reach=(-1.5, 1.5), strikes=21)
    move = priced_move(chain, MONDAY_CLOSE, THURSDAY)
    assert move.method == MODEL_FREE and move.status == PRICED and move.note == ""
    assert move.first.wings[0] < 3
    assert move.estimate.release == pytest.approx(S**2, rel=0.01)   # a flat smile: filled back
    assert all(share > 0.01 for share in move.fill_shares)
    assert move.other.release == pytest.approx(S**2, rel=1e-8)


def test_with_only_puts_below_the_fill_carries_the_whole_call_side():
    chain = world_chain(MONDAY_CLOSE, FRIDAYS, THURSDAY)
    puts_below = OptionChain(chain.symbol, chain.source, chain.as_of, chain.spot, chain.rate,
                             chain.dividend_yield,
                             tuple(q for q in chain.quotes
                                   if q.option_type == "put" and q.strike < chain.forward(q.dte)))
    move = priced_move(puts_below, MONDAY_CLOSE, THURSDAY)
    assert move.method == MODEL_FREE and move.first.at_the_money is None
    assert move.first.fill_share > 0.3            # the estimate leans on the fill, and says so
    assert move.estimate.release == pytest.approx(S**2, rel=0.02)


def test_without_a_sum_at_both_expiries_at_the_money_leads():
    chain = world_chain(MONDAY_CLOSE, FRIDAYS, THURSDAY)
    first = min(chain.expiries)
    no_puts = OptionChain(chain.symbol, chain.source, chain.as_of, chain.spot, chain.rate,
                          chain.dividend_yield,
                          tuple(q for q in chain.quotes
                                if not (q.dte == first and q.option_type == "put")))
    move = priced_move(no_puts, MONDAY_CLOSE, THURSDAY)
    assert move.method == AT_THE_MONEY and move.note == NO_SUM_NOTE
    assert move.fill_shares is None and move.shape == ""
    assert move.estimate.release == pytest.approx(S**2, rel=1e-8)


# ----------------------------------------------------------- 10. the wings

def wing_integral(low: float, high: float, total: float, call: bool) -> float:
    """2∫ e^(-k) b(k, w) dk by the trapezoid rule, the closed forms' check."""
    k = np.linspace(low, high, 200_001)
    sd = math.sqrt(total)
    d1 = -k / sd + sd / 2
    calls = np.array([PHI.cdf(x) for x in d1]) - np.exp(k) * np.array(
        [PHI.cdf(x - sd) for x in d1])
    prices = calls if call else calls - (1 - np.exp(k))
    return float(np.trapezoid(2 * np.exp(-k) * prices, k))


@pytest.mark.parametrize("total", [0.0035, 0.012, 0.05])
def test_the_wings_closed_forms_are_the_integral(total):
    sd = math.sqrt(total)
    for z in (-1.4, -2.0, -2.8):
        assert put_wing(z * sd, total) == pytest.approx(
            wing_integral(-40 * sd, z * sd, total, call=False), rel=1e-6)
    for z in (1.8, 2.5):
        assert call_wing(z * sd, total) == pytest.approx(
            wing_integral(z * sd, 40 * sd, total, call=True), rel=1e-6)
    # From the forward, the two wings are the whole log contract.
    assert put_wing(0.0, total) + call_wing(0.0, total) == pytest.approx(total, rel=1e-12)
    with pytest.raises(ValueError):
        put_wing(0.0, 0.0)
    with pytest.raises(ValueError):
        call_wing(math.inf, total)


@pytest.mark.parametrize("below", [-1.4, -2.0, -2.8])
def test_quotes_stopping_where_real_ones_do_are_filled_back(below):
    """The measured case (D167): bids stopping at z of 1.4 to 2.8 below the
    forward. On a flat smile the fill brings the sum back to the truth."""
    chain = world_chain(MONDAY_CLOSE, FRIDAYS, THURSDAY, reach=(below, 2.0), strikes=41)
    move = priced_move(chain, MONDAY_CLOSE, THURSDAY)
    first, second = move.first, move.second
    assert first.wings[0] == pytest.approx(-below, abs=0.05)
    unfilled = split(first.quoted, second.quoted, first.sessions, second.sessions).release
    assert move.estimate.release == pytest.approx(S**2, rel=5e-3)
    assert abs(move.estimate.release - S**2) < abs(unfilled - S**2)
    assert 0 < first.fill_share < 0.05


def test_a_fat_tail_past_the_quotes_is_filled_short():
    """Fat tails curve the smile up past the last quote, so a flat fill is
    short (module docstring, 3). It still halves the miss."""
    chain = world_chain(MONDAY_CLOSE, FRIDAYS, THURSDAY, jump=FAT, reach=(-1.4, 2.0),
                        strikes=41)
    move = priced_move(chain, MONDAY_CLOSE, THURSDAY)
    first, second = move.first, move.second
    truth = FAT.log_contract
    unfilled = split(first.quoted, second.quoted, first.sessions, second.sessions).release
    filled = move.estimate.release
    assert unfilled < filled < truth
    assert truth - filled < 0.6 * (truth - unfilled)


def test_inputs_are_checked():
    chain = world_chain(MONDAY_CLOSE, FRIDAYS, THURSDAY)
    with pytest.raises(ValueError, match="zone"):
        priced_move(chain, MONDAY_CLOSE.replace(tzinfo=None), THURSDAY)
    with pytest.raises(ValueError, match="after the session"):
        priced_move(chain, MONDAY_CLOSE, date(2026, 11, 13))
    with pytest.raises(ValueError, match="0 < N1 < N2"):
        split(0.003, 0.004, 5, 5)
    with pytest.raises(ValueError, match="finite"):
        split(math.nan, 0.004, 1, 5)
    with pytest.raises(ValueError):
        lognormal_absolute_move(-1.0)


def test_a_stored_snapshots_local_stamp_is_read_in_new_york():
    chain = world_chain(MONDAY_CLOSE, FRIDAYS, THURSDAY)
    assert snapshot_time(chain.as_of) == MONDAY_CLOSE


# -------------------------------------------------------------- 5. the band

def test_the_quotes_band_holds_the_estimate_and_the_truth():
    chain = world_chain(MONDAY_CLOSE, FRIDAYS, THURSDAY, spread=0.02)
    move = priced_move(chain, MONDAY_CLOSE, THURSDAY)
    low, high = move.day_band
    assert low <= move.estimate.day <= high
    assert low <= S**2 + V <= high
    assert move.release_band[0] <= S**2 <= move.release_band[1]
    assert move.band[0] <= move.move <= move.band[1]
    assert 0.01 < (high - low) / (S**2 + V) < 0.5     # a band, not a point or everything


# ---------------------------------------------------------- 6. the straddle

def test_the_straddle_is_the_lognormal_expected_absolute_move():
    move = priced_move(world_chain(MONDAY_CLOSE, FRIDAYS, THURSDAY, rate=0.04),
                       MONDAY_CLOSE, THURSDAY)
    w1 = V * move.first.sessions + S**2
    assert move.first.straddle == pytest.approx(lognormal_absolute_move(w1), rel=1e-9)
    # It bounds the reacting session's expected absolute move, not its sd.
    assert lognormal_absolute_move(move.estimate.day) < move.first.straddle < move.move


@pytest.mark.parametrize("jump", [TWO_WAY, FAT])
def test_in_the_mixtures_the_straddle_is_the_simulated_absolute_move(jump):
    move = priced_move(world_chain(MONDAY_CLOSE, FRIDAYS, THURSDAY, jump=jump),
                       MONDAY_CLOSE, THURSDAY)
    ordinary = V * move.first.sessions
    rng = np.random.default_rng(5)
    n = 400_000
    x = jump.sample(rng, n) - ordinary / 2 + math.sqrt(ordinary) * rng.standard_normal(n)
    moves = np.abs(np.expm1(x))
    se = float(np.std(moves)) / math.sqrt(n)
    assert abs(move.first.straddle - float(np.mean(moves))) < 3 * se


def test_the_designs_worked_example():
    """Monday at 10:00; the release Wednesday after the close, so Thursday
    reacts; expiries this Friday and next (the design's section 3.2)."""
    at = datetime(2026, 11, 30, 10, 0, tzinfo=NY)
    expiries = (date(2026, 12, 4), date(2026, 12, 11))
    move = priced_move(world_chain(at, expiries, date(2026, 12, 3)), at, date(2026, 12, 3))
    assert move.first.sessions == pytest.approx(4.923, abs=5e-4)
    assert move.second.sessions == pytest.approx(9.923, abs=5e-4)
    assert move.other.release == pytest.approx(S**2, rel=1e-8)
    assert math.sqrt(move.other.day) == pytest.approx(0.0524, abs=5e-5)
    assert move.first.straddle == pytest.approx(0.0487, abs=5e-5)
    first, second = move.first.at_the_money.mid, move.second.at_the_money.mid
    calendar = split(first, second, move.first.dte, move.second.dte)
    assert math.sqrt(calendar.release) == pytest.approx(0.0545, abs=5e-5)


# ------------------------------------------------------------- 7. the slope

@pytest.mark.parametrize(("n1", "n2", "up", "down"), [
    (3, 8, 0.0487, 0.0511), (5, 10, 0.0479, 0.0519), (21, 42, 0.0404, 0.0574)])
def test_a_slope_in_ordinary_vol_costs_the_designs_table(n1, n2, up, down):
    for later, expected in ((0.27, up), (0.23, down)):
        early, late = 0.25**2 / 252, later**2 / 252
        w1 = early * n1 + S**2
        w2 = early * n1 + late * (n2 - n1) + S**2
        assert math.sqrt(split(w1, w2, n1, n2).release) == pytest.approx(expected, abs=5e-5)


# ----------------------------------------------- 8–9. simulated releases

def simulate_to(rng, n_paths: int, at: datetime, day: date, reaction: date, jump: Jump = NORMAL):
    """log(S_T/F_T) along daily paths, in log space as ``data/synthetic.py``
    steps: the rest of today, each session after it, and the release in its
    session. Each piece is exact, so the sum is."""
    f = sessions(at, at.astimezone(NY).date())
    pieces = [f * V] + [V] * len(trading_calendar.trading_days(
        at.astimezone(NY).date() + timedelta(days=1), day))
    x = np.zeros(n_paths)
    for variance in pieces:
        x += -variance / 2 + math.sqrt(variance) * rng.standard_normal(n_paths)
    if day >= reaction:
        x += jump.sample(rng, n_paths)
    return x


@pytest.mark.parametrize("moneyness", [1.0, 1.05, 0.95])
def test_simulated_paths_price_what_the_closed_form_prices(moneyness):
    rng = np.random.default_rng(8)
    x = simulate_to(rng, 400_000, MONDAY_CLOSE, FRIDAYS[0], THURSDAY)
    payoff = np.maximum(np.exp(x) - moneyness, 0.0)
    expected = NORMAL.call(1.0, moneyness, V * sessions(MONDAY_CLOSE, FRIDAYS[0]))
    se = float(np.std(payoff)) / math.sqrt(len(payoff))
    assert abs(float(np.mean(payoff)) - expected) < 3 * se


def test_simulated_reactions_are_priced_by_the_chain():
    """Forty quarterly releases over ten years of simulated closes, each
    measured by the reaction rules. The 95% interval of their mean square
    holds what a chain in the same world prices."""
    days = trading_calendar.trading_days(date(2014, 1, 2), date(2024, 12, 31))
    rng = np.random.default_rng(9)
    log_returns = -V / 2 + math.sqrt(V) * rng.standard_normal(len(days))
    release_days = days[30::63][:40]
    filings = []
    for i, day in enumerate(release_days):
        accepted = datetime.combine(day, time(16, 5), NY).astimezone(ZoneInfo("UTC"))
        filings.append(Filing(accession=f"r{i}", form="8-K", filed=day.isoformat(),
                              accepted=accepted.isoformat().replace("+00:00", "Z"),
                              items="2.02,9.01"))
        reacting = days.index(day) + 1                   # after the close: the next session
        log_returns[reacting] += NORMAL.sample(rng, 1)[0]
    closes = pd.Series(100 * np.exp(np.cumsum(log_returns)), index=pd.DatetimeIndex(days))
    found = [r.stock for r in reactions(releases(filings), closes)]
    assert len(found) == 40 and None not in found
    squares = np.array(found) ** 2
    priced = priced_move(world_chain(MONDAY_CLOSE, FRIDAYS, THURSDAY), MONDAY_CLOSE, THURSDAY)
    half = 1.96 * float(np.std(squares, ddof=1)) / math.sqrt(len(squares))
    assert abs(float(np.mean(squares)) - priced.estimate.day) < half


def test_the_mean_squares_interval_covers_the_truth_about_95_percent():
    """The scratch run in the design: 91% with 40 releases, low because r²
    is skewed. So the band allows for it."""
    rng = np.random.default_rng(10)
    truth = S**2 + V
    covered = 0
    reps = 2000
    for _ in range(reps):
        r = -truth / 2 + math.sqrt(truth) * rng.standard_normal(40)
        half = 1.96 * float(np.std(r**2, ddof=1)) / math.sqrt(40)
        covered += abs(float(np.mean(r**2)) - truth) <= half
    assert 0.87 <= covered / reps <= 0.97
