"""Ratio analysis (GR1), following ``models/ratio.py``'s validation plan:
the ratio and its log, causal z, the random-walk rate, the variance
decomposition, Fisher bands, rejections."""

import math

import numpy as np
import pandas as pd
import pytest

from quant_hub.models.ratio import (
    BAND_WINDOW,
    analyze_pair,
    causal_bands,
    random_walk_rate,
    ratio_volatility,
    rebase,
    rolling_correlation,
    variance_decomposition,
)


def pair(n=400, seed=0, vol_a=0.015, vol_b=0.01, beta=0.8):
    rng = np.random.default_rng(seed)
    rb = rng.normal(0, vol_b, n)
    ra = beta * rb + rng.normal(0, vol_a, n)
    dates = pd.bdate_range("2024-01-01", periods=n)
    return pd.DataFrame({"A": 50 * np.exp(np.cumsum(ra)), "B": 100 * np.exp(np.cumsum(rb))},
                        index=dates)


# ---------------------------------------------------- 1. the ratio and its log
def test_the_ratio_its_log_and_the_rebased_legs_by_hand():
    dates = pd.bdate_range("2025-01-01", periods=130)
    a = np.linspace(10, 20, 130)
    b = np.linspace(5, 5.5, 130)
    result = analyze_pair(pd.DataFrame({"A": a, "B": b}, index=dates), window=20)
    assert result.ratio.iloc[0] == pytest.approx(2.0)
    assert result.ratio.iloc[-1] == pytest.approx(20 / 5.5)
    assert np.allclose(result.log_ratio, np.log(a) - np.log(b))
    assert (result.rebased.iloc[0] == 100.0).all()
    assert result.rebased.iloc[-1, 0] == pytest.approx(200.0)
    assert result.names == ("A", "B") and result.window == 20


# ------------------------------------------------------------- 2. causal z
def test_today_is_never_in_its_own_window():
    rng = np.random.default_rng(1)
    level = pd.Series(np.cumsum(rng.normal(0, 0.01, 300)),
                      index=pd.bdate_range("2024-01-01", periods=300))
    bands = causal_bands(level, 60)
    t = 150
    window = level.iloc[t - 60:t]
    row = bands.loc[level.index[t]]
    assert row["mean"] == pytest.approx(window.mean())
    assert row["sd"] == pytest.approx(window.std(ddof=1))
    assert row["z"] == pytest.approx((level.iloc[t] - window.mean()) / window.std(ddof=1))
    assert row["rank"] == pytest.approx((window < level.iloc[t]).mean())
    assert row["upper2"] == pytest.approx(math.exp(row["mean"] + 2 * row["sd"]))
    moved = level.copy()
    moved.iloc[t] += 5.0                       # a wild day today
    again = causal_bands(moved, 60).loc[level.index[t]]
    assert again["mean"] == row["mean"] and again["sd"] == row["sd"]
    assert again["z"] > 100


# ------------------------------------------------------ 3. the random walk
def test_a_random_walk_ratio_crosses_its_bands_about_16_percent_of_days():
    rng = np.random.default_rng(2)
    W, hits, total, deviations, spreads = 60, 0, 0, [], []
    for _ in range(100):
        level = pd.Series(np.cumsum(rng.standard_normal(2000)),
                          index=pd.bdate_range("2000-01-03", periods=2000))
        bands = causal_bands(level, W)
        hits += int((bands["z"].abs() > 2).sum())
        total += len(bands)
        deviations.append(((level.iloc[W:].to_numpy() - bands["mean"].to_numpy()) ** 2).mean())
        spreads.append((bands["sd"] ** 2).mean())
    assert abs(hits / total - 0.16) < 0.02
    assert np.mean(deviations) / np.mean(spreads) == pytest.approx((2 * W + 1) / W, rel=0.03)
    assert random_walk_rate(120) == pytest.approx(0.158, abs=0.001)
    assert random_walk_rate(20) < 0.175                        # the line understates at small W


# ------------------------------------------------- 4. the decomposition
def test_the_ratio_variance_decomposes_exactly_in_sample():
    rng = np.random.default_rng(3)
    for beta in (0.3, 1.0, 1.7):
        rb = rng.normal(0, 0.01, 500)
        ra = 0.0002 + beta * rb + rng.normal(0, 0.02, 500)
        d = variance_decomposition(ra, rb)
        assert d.ratio_var == pytest.approx(d.residual_var + d.cost, rel=1e-12)
        assert d.ratio_var == pytest.approx(np.var(ra - rb, ddof=1), rel=1e-12)
        assert d.beta == pytest.approx(np.polyfit(rb, ra, 1)[0], rel=1e-10)
        assert d.annual_vol(d.ratio_var, 252) == pytest.approx(math.sqrt(d.ratio_var * 252))


def test_the_volatility_rolls_over_the_window_ending_today():
    result = analyze_pair(pair(), window=60)
    changes = result.log_ratio.diff().iloc[1:]
    assert result.volatility.iloc[-1] == pytest.approx(changes.iloc[-60:].std() * math.sqrt(252))
    assert result.volatility.index[0] == changes.index[59]
    assert result.volatility_window == pytest.approx(changes.std() * math.sqrt(252))
    weekly = ratio_volatility(changes, 20, 52)
    assert weekly.iloc[-1] == pytest.approx(changes.iloc[-20:].std() * math.sqrt(52))


# -------------------------------------------------------- 5. Fisher bands
def test_fisher_bands_cover_zero_under_independence():
    rng = np.random.default_rng(4)
    runs, covered = 2000, 0
    for _ in range(runs):
        x = pd.Series(rng.standard_normal(120))
        y = pd.Series(rng.standard_normal(120))
        c = rolling_correlation(x, y, 120).iloc[-1]
        covered += c["lower"] <= 0 <= c["upper"]
    assert abs(covered / runs - 0.95) < 3 * math.sqrt(0.05 * 0.95 / runs)


def test_the_rolling_correlation_is_pearsons_r_over_the_window():
    result = analyze_pair(pair(), window=60)
    ra = np.log(pair()["A"]).diff().iloc[1:]
    rb = np.log(pair()["B"]).diff().iloc[1:]
    assert result.correlation["r"].iloc[-1] == pytest.approx(
        np.corrcoef(ra.iloc[-60:], rb.iloc[-60:])[0, 1])
    assert (result.correlation["lower"] <= result.correlation["r"]).all()


def test_the_whole_analysis_hangs_together():
    result = analyze_pair(pair(), window=BAND_WINDOW)
    assert result.z_now == pytest.approx(result.bands["z"].iloc[-1])
    assert 0 <= result.rank_now <= 1
    assert result.random_walk_rate == pytest.approx(random_walk_rate(BAND_WINDOW))
    assert result.bands.index[0] == pair().index[BAND_WINDOW]
    assert len(rebase(pair())) == 400


# ----------------------------------------------------------- 6. rejections
def test_rejections():
    levels = pair(n=100)
    with pytest.raises(ValueError, match="window is one of"):
        analyze_pair(levels, window=30)
    with pytest.raises(ValueError, match="too few"):
        analyze_pair(levels, window=120)
    with pytest.raises(ValueError, match="positive"):
        analyze_pair(levels.assign(B=-levels["B"]), window=20)
    with pytest.raises(ValueError, match="two columns"):
        analyze_pair(levels[["A"]], window=20)
    with pytest.raises(ValueError, match="increasing"):
        analyze_pair(levels.iloc[::-1], window=20)
    with pytest.raises(ValueError, match="no variance"):
        variance_decomposition(np.ones(10), np.ones(10))
