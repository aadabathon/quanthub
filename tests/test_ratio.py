"""Ratio analysis (GR1), following ``models/ratio.py``'s validation plan:
the ratio and its log, causal z, the random-walk rate, the variance
decomposition, Fisher bands, rejections."""

import math

import numpy as np
import pandas as pd
import pytest

from quant_hub.models.ratio import (
    BAND_WINDOW,
    LEVELS,
    MACKINNON_C,
    adf,
    analyze_pair,
    ar1_half_life,
    causal_bands,
    causal_spread,
    cointegration,
    engle_granger,
    mackinnon_critical,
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


# ======================================================================
# GR2: the spread and cointegration (its validation plan)
# ======================================================================

def _walks(rng, T, drift=0.0):
    index = pd.bdate_range("2000-01-03", periods=T + 1)
    a = pd.Series(np.cumsum(drift + rng.normal(0, 0.01, T + 1)), index, name="A")
    b = pd.Series(np.cumsum(drift + rng.normal(0, 0.01, T + 1)), index, name="B")
    return a, b


def _planted(rng, T=500, phi=0.9, beta=1.2):
    """A cointegrated pair: B a random walk, the spread an AR(1)."""
    index = pd.bdate_range("2000-01-03", periods=T + 1)
    b = np.cumsum(rng.normal(0, 0.01, T + 1))
    u = rng.normal(0, 0.01, T + 1)
    s = np.zeros(T + 1)
    for t in range(1, T + 1):
        s[t] = phi * s[t - 1] + u[t]
    return (pd.Series(0.5 + beta * b + s, index, name="A"), pd.Series(b, index, name="B"))


def _bound(p, runs):
    return 3 * math.sqrt(p * (1 - p) / runs)


# 1. the constants
def test_mackinnons_constants_are_the_papers():
    assert MACKINNON_C[2][0.01] == (-3.89644, -10.9519, -22.527, 0.0)
    assert MACKINNON_C[2][0.05] == (-3.33613, -6.1101, -6.823, 0.0)
    assert MACKINNON_C[2][0.10] == (-3.04445, -4.2412, -2.720, 0.0)
    assert MACKINNON_C[1][0.01] == (-3.43035, -6.5393, -16.786, -79.433)
    assert MACKINNON_C[1][0.05] == (-2.86154, -2.8903, -4.234, -40.040)
    assert MACKINNON_C[1][0.10] == (-2.56677, -1.5384, -2.809, 0.0)
    assert round(mackinnon_critical(2, 0.05, 500), 3) == -3.348
    assert round(mackinnon_critical(2, 0.01, 500), 3) == -3.918
    assert round(mackinnon_critical(1, 0.05, 500), 3) == -2.867
    assert LEVELS == (0.01, 0.05, 0.10)


# 2. level
def test_engle_granger_holds_its_level_on_independent_random_walks():
    rng = np.random.default_rng(10)
    runs = 600
    for T in (250, 500):
        rejected = sum(engle_granger(*_walks(rng, T)).test.rejects(0.05) for _ in range(runs))
        assert abs(rejected / runs - 0.05) < _bound(0.05, runs), T
    drifting = sum(engle_granger(*_walks(rng, 500, 0.0005)).test.rejects(0.05)
                   for _ in range(runs))                       # stock-like drift, 13% a year
    assert abs(drifting / runs - 0.05) < _bound(0.05, runs)


# 3. power
def test_engle_granger_finds_a_cointegrated_pair():
    rng = np.random.default_rng(11)
    runs = 200
    found = sum(engle_granger(*_planted(rng)).test.rejects(0.05) for _ in range(runs))
    assert found / runs > 0.95
    fit = engle_granger(*_planted(rng))
    assert fit.beta == pytest.approx(1.2, abs=0.1)
    assert fit.dependent == "A" and fit.regressor == "B"


# 4. the half-life
def test_the_half_life_of_a_planted_ar1_is_short_but_within_its_error():
    rng = np.random.default_rng(12)
    lives, errors = [], []
    for _ in range(200):
        fit = engle_granger(*_planted(rng, phi=0.95))
        if fit.half_life is not None:
            lives.append(fit.half_life)
            errors.append(fit.half_life_se)
    true = -math.log(2.0) / math.log(0.95)                     # 13.5
    assert len(lives) >= 195
    assert abs(np.median(lives) - true) < 2 * np.median(errors)
    assert np.mean(lives) < true                               # Kendall's bias, and more
    phi, se, life, life_se = ar1_half_life(1.01 ** np.arange(100))
    assert phi >= 1 and life is None and life_se is None


# 5. the AIC lag
def test_adf_fits_every_lag_on_the_same_rows_and_finds_a_planted_ar2():
    rng = np.random.default_rng(13)
    n, picked = 501, 0
    pmax = int(12 * (n / 100) ** 0.25)
    for _ in range(100):
        u = rng.standard_normal(n)
        e = np.zeros(n)
        for t in range(2, n):
            e[t] = e[t - 1] - 0.05 * e[t - 1] + 0.5 * (e[t - 1] - e[t - 2]) + u[t]
        test = adf(e, constant=False, n=2)
        assert test.observations == n - 1 - pmax
        picked += test.lags >= 1
    assert picked >= 90


# 6. the causal spread
def test_the_causal_spread_reads_only_the_window_before_today():
    rng = np.random.default_rng(14)
    a, b = _planted(rng, T=300)
    spread = causal_spread(a, b, 60)
    t = 200
    X = np.column_stack([np.ones(60), b.iloc[t - 60:t]])
    coef = np.linalg.lstsq(X, a.iloc[t - 60:t].to_numpy(), rcond=None)[0]
    rest = a.iloc[t - 60:t].to_numpy() - X @ coef
    row = spread.loc[a.index[t]]
    assert row["beta"] == pytest.approx(coef[1], rel=1e-8)
    assert row["mu"] == pytest.approx(coef[0], rel=1e-8)
    assert row["sd"] == pytest.approx(math.sqrt(rest @ rest / 58), rel=1e-8)
    moved = a.copy()
    moved.iloc[t] += 1.0                                       # a wild day today
    again = causal_spread(moved, b, 60).loc[a.index[t]]
    for key in ("beta", "mu", "sd"):
        assert again[key] == pytest.approx(row[key], rel=1e-12)
    assert again["z"] > row["z"] + 10
    fixed = causal_spread(a, b, 60, fixed_beta=1.0)
    assert np.allclose(fixed["z"].to_numpy(), causal_bands(a - b, 60)["z"].to_numpy(), atol=1e-9)


# 7. both directions, each leg
def test_both_directions_and_each_leg():
    rng = np.random.default_rng(15)
    a, b = _planted(rng)
    result = cointegration(pd.DataFrame({"A": np.exp(a), "B": np.exp(b)}), window=60)
    assert result.a_on_b.dependent == "A" and result.b_on_a.dependent == "B"
    assert result.a_on_b.test.statistic != result.b_on_a.test.statistic
    assert result.leg_a.observations == result.leg_b.observations
    assert result.spread_sd == pytest.approx(result.a_on_b.residuals.std(ddof=2))
    assert result.causal_z_now == pytest.approx(result.causal["z"].iloc[-1])
    assert result.window == 60


# 8. rejections
def test_gr2_rejections():
    levels = pair(n=40)
    with pytest.raises(ValueError, match="needs 60"):
        cointegration(levels, window=20)
    with pytest.raises(ValueError, match="positive"):
        cointegration(pair().assign(B=-pair()["B"]), window=20)
    with pytest.raises(ValueError, match="critical values exist"):
        mackinnon_critical(3, 0.05, 100)
    with pytest.raises(ValueError, match="needs 60"):
        adf(np.arange(30.0))
