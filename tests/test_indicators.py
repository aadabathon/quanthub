"""The Chart page's indicators (G, D183): values worked by hand, first bars,
closed forms on a steady trend, scaling, and a statistical check."""

from __future__ import annotations

import math

import numpy as np
import pytest

from quant_hub.data.indicators import AVERAGES, bollinger, ema, macd, rsi, sma

NAN = math.nan


def first_bar(values: np.ndarray) -> int:
    """The bar, counted from 1, of the first value."""
    return int(np.flatnonzero(np.isfinite(values))[0]) + 1


def random_closes(n: int, seed: int = 3) -> np.ndarray:
    return 100 * np.exp(np.cumsum(np.random.default_rng(seed).normal(0, 0.012, n)))


# ------------------------------------------------------------------ by hand

def test_sma_by_hand():
    # (1+2+6)/3 = 3, (2+6+4)/3 = 4, (6+4+5)/3 = 5
    np.testing.assert_allclose(sma([1, 2, 6, 4, 5], 3), [NAN, NAN, 3, 4, 5])


def test_ema_by_hand():
    # α = 2/(3+1) = 1/2, seeded by (1+2+6)/3 = 3: (4+3)/2 = 3.5, (5+3.5)/2 = 4.25
    np.testing.assert_allclose(ema([1, 2, 6, 4, 5], 3), [NAN, NAN, 3, 3.5, 4.25])


def test_bollinger_by_hand():
    # 2, 4, 4, 4, 5, 5, 7, 9: mean 5, squared deviations 9+1+1+1+0+0+4+16 = 32,
    # 32/8 = 4, so σ = 2 dividing by n (it would be 2.14 by n − 1).
    bands = bollinger([2, 4, 4, 4, 5, 5, 7, 9], n=8, k=2)
    assert (bands.middle[-1], bands.lower[-1], bands.upper[-1]) == pytest.approx((5, 1, 9))
    assert np.isnan(bands.upper[:-1]).all()


def test_rsi_by_hand():
    # Closes 10, 12, 11, 14, 13 change by +2, −1, +3, −1. With n = 2:
    # seed on the first two: G = 1, L = 1/2, so RSI = 100·1/1.5 = 66.67 at bar 3.
    # Then G = (1+3)/2 = 2, L = (1/2+0)/2 = 1/4: 100·2/2.25 = 88.89.
    # Then G = (2+0)/2 = 1, L = (1/4+1)/2 = 5/8: 100·1/1.625 = 61.54.
    np.testing.assert_allclose(rsi([10, 12, 11, 14, 13], 2),
                               [NAN, NAN, 200 / 3, 800 / 9, 800 / 13])


def test_macd_by_hand():
    # Closes 1, 2, 6, 4, 5 with 1 / 2 / 2: the fast EMA is the close itself.
    # Slow, α = 2/3, seeded by 1.5: 1.5 + (2/3)·4.5 = 4.5, then 4.5 − (2/3)·0.5
    # = 25/6, then 25/6 + (2/3)·(5/6) = 85/18.
    # Line from bar 2: 0.5, 1.5, −1/6, 5/18. Signal from bar 3, seeded by 1:
    # 1 + (2/3)(−1/6 − 1) = 2/9, then 2/9 + (2/3)(5/18 − 4/18) = 7/27.
    result = macd([1, 2, 6, 4, 5], fast=1, slow=2, signal=2)
    np.testing.assert_allclose(result.line, [NAN, 0.5, 1.5, -1 / 6, 5 / 18])
    np.testing.assert_allclose(result.signal, [NAN, NAN, 1, 2 / 9, 7 / 27])
    np.testing.assert_allclose(result.histogram, [NAN, NAN, 0.5, -7 / 18, 1 / 54], atol=1e-12)


# --------------------------------------------------------------- first bars

def test_each_indicator_starts_on_its_documented_bar():
    x = random_closes(300)
    assert first_bar(sma(x, 200)) == first_bar(ema(x, 200)) == 200
    assert first_bar(bollinger(x).upper) == 20
    assert first_bar(rsi(x)) == 15
    m = macd(x)
    assert (first_bar(m.line), first_bar(m.signal), first_bar(m.histogram)) == (26, 34, 34)
    for values in (sma(x, 200), rsi(x), m.line, m.signal):   # and never stops again
        assert np.isfinite(values[first_bar(values) - 1:]).all()


@pytest.mark.parametrize("n", [0, 1, 14, 19, 25])
def test_too_few_bars_give_blanks_not_estimates(n):
    x = random_closes(n) if n else np.empty(0)
    m = macd(x)
    for values in (sma(x, 26), ema(x, 26), bollinger(x, 26).lower, m.line, m.signal,
                   rsi(x, 25), m.histogram):
        assert len(values) == n and np.isnan(values).all()


def test_exactly_enough_bars_give_one_value():
    assert np.isfinite(sma(random_closes(50), 50)).sum() == 1
    assert np.isfinite(rsi(random_closes(15))).sum() == 1
    assert np.isfinite(macd(random_closes(34)).signal).sum() == 1


# ------------------------------------------------------------- flat and one-way

def test_flat_prices():
    x = np.full(60, 41.3)
    np.testing.assert_allclose(sma(x, 20)[19:], 41.3)
    np.testing.assert_allclose(ema(x, 20)[19:], 41.3)
    bands = bollinger(x)
    np.testing.assert_allclose(bands.upper[19:], bands.lower[19:])     # no width
    np.testing.assert_allclose(macd(x).histogram[33:], 0, atol=1e-12)
    assert np.isnan(rsi(x)).all()                                      # 0/0: undefined


def test_rsi_starts_once_a_flat_series_moves():
    x = np.r_[np.full(30, 50.0), 51.0, 50.5]
    values = rsi(x)
    assert np.isnan(values[:30]).all()
    assert values[30] == 100.0                            # one gain, no loss yet
    assert values[31] == pytest.approx(100 * (1 / 14 * 13 / 14)
                                       / (1 / 14 * 13 / 14 + 0.5 / 14))


def test_rsi_at_its_ends():
    up = np.arange(1.0, 40.0)
    assert (rsi(up)[14:] == 100).all() and (rsi(up[::-1])[14:] == 0).all()


# --------------------------------------------------------------- closed forms

def test_a_steady_trend_gives_the_documented_lags():
    b, x = 0.5, 100 + 0.5 * np.arange(600)
    for average in AVERAGES.values():
        for n in (20, 50):
            np.testing.assert_allclose((x - average(x, n))[n - 1:], b * (n - 1) / 2)
    m = macd(x)
    np.testing.assert_allclose(m.line[25:], 7 * b)       # the lags' difference
    np.testing.assert_allclose(m.histogram[33:], 0, atol=1e-10)
    bands = bollinger(x)                                  # Var of n even steps: (n²−1)/12
    np.testing.assert_allclose((bands.upper - bands.middle)[19:],
                               2 * b * math.sqrt((20 ** 2 - 1) / 12))


def test_the_emas_seed_fades_as_documented():
    x = random_closes(700)
    other = x.copy()
    other[:20] += 10.0                                    # the seed moves by exactly 10
    for k, share in ((0, 1.0), (46, (19 / 21) ** 46), (47, (19 / 21) ** 47)):
        moved = (ema(other, 20) - ema(x, 20))[19 + k] / 10
        assert moved == pytest.approx(share)
    for n, bars in ((20, 47), (50, 116), (200, 461)):
        beta = (n - 1) / (n + 1)
        assert beta ** bars < 0.01 <= beta ** (bars - 1)


def test_scaling_every_price_scales_all_but_the_rsi():
    x = random_closes(300)                                # what a split adjustment does
    np.testing.assert_allclose(ema(x / 4, 50), ema(x, 50) / 4)
    np.testing.assert_allclose(bollinger(x / 4).lower, bollinger(x).lower / 4)
    np.testing.assert_allclose(macd(x / 4).signal, macd(x).signal / 4)
    np.testing.assert_allclose(rsi(x / 4), rsi(x))


def test_an_unadjusted_split_stays_in_an_average_for_n_bars():
    # A 2:1 split the source didn't adjust: the fake −50% day (D57).
    x = np.r_[np.full(100, 80.0), np.full(100, 40.0)]
    average = sma(x, 20)
    assert average[99] == 80 and average[100] == pytest.approx(78) and average[119] == 40
    assert rsi(x)[100] == 0                               # a loss like any other


def test_rsi_averages_fifty_when_up_and_down_are_alike():
    # On symmetric independent changes G and L have the same law, so
    # E[G/(G+L)] = 1/2 exactly. One value per independent path.
    rng = np.random.default_rng(11)
    last = np.array([rsi(1000 + np.cumsum(rng.normal(0, 1, 60)))[-1] for _ in range(1500)])
    assert abs(last.mean() - 50) < 4 * last.std(ddof=1) / math.sqrt(len(last))


# --------------------------------------------------------------------- inputs

def test_inputs_are_checked():
    with pytest.raises(ValueError, match="finite"):
        sma([1.0, NAN, 2.0], 2)
    with pytest.raises(ValueError, match="one-dimensional"):
        ema(np.ones((3, 2)), 2)
    with pytest.raises(ValueError, match="whole number"):
        sma([1.0, 2.0], 1.5)
    with pytest.raises(ValueError, match="at least 1"):
        rsi([1.0, 2.0], 0)
    with pytest.raises(ValueError, match="shorter than slow"):
        macd([1.0, 2.0], fast=26, slow=12)
    with pytest.raises(ValueError, match="positive"):
        bollinger([1.0, 2.0], k=0)
