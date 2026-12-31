"""The quick look's math (D207): the own share, its range, and the signs
that a year of closes no longer describes the stock."""

import math

import numpy as np
import pytest

from quant_hub.models import ideas, quick_look
from quant_hub.models.quick_look import ABOVE, BELOW, CLOSE, against, own_share

N = ideas.BETA_SESSIONS


def closes(returns) -> np.ndarray:
    return 100 * np.concatenate([[1.0], np.cumprod(1 + np.asarray(returns))])


def market(seed=0, n=N) -> np.ndarray:
    return np.random.default_rng(seed).normal(0.0004, 0.01, n)


def test_the_share_is_one_less_r_squared_by_hand():
    """Four kinds of day, 63 of each: m = ±1%, e = ±1%, β = 1. Half is its own."""
    m = np.tile([0.01, 0.01, -0.01, -0.01], 63)
    e = np.tile([0.01, -0.01, 0.01, -0.01], 63)
    got = own_share(closes(m + e), closes(m))
    assert got.share == pytest.approx(0.5, abs=1e-12)
    # ψ is uv − ρ(u² + v²)/2, with u = ±1 and v = √2 or 0: 0.35 or −0.35 on
    # days that alternate. Its lagged sums at 1 to 4 are −251, 250, −249, 248.
    psi2 = (math.sqrt(2) - math.sqrt(0.5) * 1.5) ** 2
    total = psi2 * (252 + 2 * (-251 * .8 + 250 * .6 - 249 * .4 + 248 * .2))
    half = ideas.RANGE_Z * math.sqrt(total) / 252 / 0.5
    z = math.atanh(math.sqrt(0.5))
    assert got.low == pytest.approx(1 - math.tanh(z + half) ** 2, abs=1e-12)
    assert got.high == pytest.approx(1 - math.tanh(z - half) ** 2, abs=1e-12)
    assert got.biggest_share == pytest.approx(5 / 252) and got.jump == pytest.approx(1 / 252)
    assert got.recent == pytest.approx(1.0) and got.unchanged == 126       # r is 0 half the time


@pytest.mark.parametrize("seed, beta, own", [(1, 1.2, .015), (2, -.6, .004), (3, 0, .02),
                                             (4, 1.0, .0005)])
def test_it_agrees_with_the_idea_records_beta_and_its_error(seed, beta, own):
    m = market()
    r = beta * m + np.random.default_rng(seed).normal(0, own, N)
    yard = ideas.yardstick(closes(r), closes(m), None)
    t = yard.beta / yard.beta_error
    got = own_share(closes(r), closes(m))
    assert got.share == pytest.approx((N - 2) / (t * t + N - 2), rel=1e-9)
    assert 0 <= got.low <= got.share <= got.high <= 1


def test_size_and_direction_dont_change_it():
    """Twice the moves, or the opposite bet: the same share and range."""
    m, e = market(), np.random.default_rng(5).standard_t(4, N) * .01
    a, b = own_share(closes(m + e), closes(m)), own_share(closes(-2 * (m + e)), closes(m))
    assert (a.share, a.low, a.high, a.biggest) == (
        pytest.approx(b.share), pytest.approx(b.low), pytest.approx(b.high), b.biggest)


# ------------------------------------------------- does the range hold the truth?
def _garch(g, years):
    """Unit-variance days whose volatility comes in spells, and each day's variance."""
    x, var = np.empty((years, N)), np.empty((years, N))
    h = np.ones(years)
    for t in range(-200, N):
        shock = np.sqrt(h) * g.standard_normal(years)
        if t >= 0:
            x[:, t], var[:, t] = shock, h
        h = .02 + .08 * shock * shock + .90 * h
    return x, var


def _world(name, share, years=500):
    """Years of the stock's and SPY's returns whose true own share is ``share``."""
    g = np.random.default_rng(sum(map(ord, name)) + int(100 * share))
    if name == "busy":
        (m, vm), (e, ve) = _garch(g, years), _garch(g, years)
        ratio = ve.sum(1) / vm.sum(1)
    else:
        m, e = (g.standard_t(4, (years, N)) / math.sqrt(2) for _ in range(2))
        ratio = np.ones(years)
        if name == "results":                     # four days are 40% of the own variance
            for day in (30, 93, 156, 219):
                e[:, day] += math.sqrt(N / 4 * .4 / .6) * g.standard_normal(years)
            ratio = np.full(years, 1 / .6)
    beta = np.sqrt((1 - share) / share * ratio)[:, None]
    return .005 * (beta * m + e), .005 * m


@pytest.mark.parametrize("name", ["fat", "busy", "results"])
@pytest.mark.parametrize("share", [.2, .5, .8, .99, 1.0])
def test_the_range_holds_the_years_share_about_nine_times_in_ten_or_more(name, share):
    """1.0 is a stock with no link to the market, where a range built on the
    share itself broke. 500 years: 88% is two errors under 90.5%."""
    r, m = _world(name, share)
    got = [own_share(closes(a), closes(b)) for a, b in zip(r, m, strict=True)]
    held = np.mean([o.low <= share <= o.high for o in got])
    assert held > .88
    if share >= .99:                              # and it's never in doubt against one half
        assert np.mean([against(o, .5) == ABOVE for o in got]) > .99


def test_a_limit_near_the_share_is_too_close_to_say():
    r, m = _world("fat", .55)
    got = [against(own_share(closes(a), closes(b)), .5) for a, b in zip(r, m, strict=True)]
    assert .75 < got.count(CLOSE) / len(got) < .92 and got.count(BELOW) / len(got) < .02


def test_against_needs_the_whole_range_on_one_side():
    m = market()
    o = own_share(closes(m + np.random.default_rng(1).normal(0, .01, N)), closes(m))
    assert against(o, o.low - .01) == ABOVE and against(o, o.high + .01) == BELOW
    assert against(o, o.low) == against(o, o.high) == against(o, o.share) == CLOSE
    for limit in (0, 1, -.2, 50):
        with pytest.raises(ValueError, match="between 0 and 1"):
            against(o, limit)


# ------------------------------------------------------- the signs of a bid
def test_a_bid_shows_as_a_jump_and_then_quiet():
    m, e = market(), np.random.default_rng(3).normal(0, .015, N)
    usual = own_share(closes(m + e), closes(m))
    assert not usual.jumped and not usual.quiet and not usual.stale
    bid = m + e
    bid[150] = .35
    bid[151:] = np.random.default_rng(4).normal(0, .002, N - 151)
    got = own_share(closes(bid), closes(m))
    assert got.jumped and got.quiet and got.biggest[0] == 150


def test_an_old_jump_out_of_the_last_quarter_doesnt_need_a_quiet_one():
    m, e = market(), np.random.default_rng(3).normal(0, .015, N)
    e[200] += .5
    got = own_share(closes(m + e), closes(m))
    assert got.jumped and not got.quiet


def test_closes_that_rarely_change_are_counted():
    m, r = market(), market(1)
    r[::4] = 0
    got = own_share(closes(r), closes(m))
    assert got.unchanged == 63 and got.stale


@pytest.mark.parametrize("stock, says", [
    (np.zeros(N), "don't move"), (market() * 1.0, "only follows the market"),
    (market()[:100], "253 closes")])
def test_what_it_cant_work_out(stock, says):
    with pytest.raises(ValueError, match=says):
        own_share(closes(stock), closes(market()))


def test_bad_closes_are_refused():
    good = closes(market())
    for bad in (0.0, math.nan):
        spoiled = good.copy()
        spoiled[7] = bad
        with pytest.raises(ValueError, match="finite and above zero"):
            own_share(spoiled, good)


def test_the_documented_lags():
    assert quick_look.newey_west_lags(N) == 4
