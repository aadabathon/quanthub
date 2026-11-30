"""R1: any series on any others (``models/regression.py``'s R1 sections),
following their validation plan. W2's own tests, in ``test_regression.py``,
are unchanged.

1. W2 unchanged  2. the rule  3. rows and dates  4. the asynchrony
5. simple and log  6. rolling  7. diagnostics  8. Blume  9. rejections
"""

import math
from datetime import time

import numpy as np
import pandas as pd
import pytest

from quant_hub.data.aligned import NEW_YORK, US_CLOSE, Close, Input, Kind, align
from quant_hub.models.portfolio import MIN_DAYS
from quant_hub.models.regression import (
    ALPHA,
    BEYOND_3,
    NEWEY_WEST,
    Z95,
    arch_lm,
    automatic_shifts,
    blocks,
    blume,
    design,
    dfbetas,
    diagnostics,
    lag_name,
    lead_name,
    noise_r2,
    ols,
    portmanteau,
    read_through,
    regress_aligned,
    rolling_regression,
    shift_name,
    vif,
)


def levels(changes, dates):
    """Log levels whose log changes are exactly ``changes``."""
    return pd.Series(np.exp(np.concatenate([[0.0], np.cumsum(changes)])), index=dates)


def fitted(y, x, shifts=None, returns="log", seed_dates="2024-01-01", **extra):
    """Align and fit a target on regressors given as log changes."""
    dates = pd.bdate_range(seed_dates, periods=len(y) + 1)
    target = Input("Y", levels(y, dates), Kind.LEVEL)
    regressors = [Input(name, levels(v, dates), Kind.LEVEL) for name, v in x.items()]
    return regress_aligned(align(target, regressors, returns=returns, **extra), shifts=shifts)


def garch(T, rng, a=0.08, b=0.90, burn=500):
    """GARCH(1,1) variances h_t (unit mean) and the shocks they scale."""
    n = T + burn
    z = rng.standard_normal(n)
    h, e = np.empty(n), np.empty(n)
    h[0] = 1.0
    for t in range(n):
        if t:
            h[t] = (1.0 - a - b) + a * e[t - 1] ** 2 + b * h[t - 1]
        e[t] = math.sqrt(h[t]) * z[t]
    return h[burn:], e[burn:]


def residuals_of(y, x):
    X = np.column_stack([np.ones(len(x)), x])
    return ols(y, X).residuals.to_numpy()


def binomial(p, runs, k=3.0):
    return k * math.sqrt(p * (1 - p) / runs)


# ---------------------------------------------------------- 1. W2 unchanged
def test_dimson_lags_and_the_equivalent_shifts_build_w2s_x():
    rng = np.random.default_rng(0)
    index = pd.bdate_range("2025-01-01", periods=80)
    factors = pd.DataFrame(rng.normal(0, 0.01, (80, 2)), index, columns=["SPY", "QQQ"])
    w2 = pd.DataFrame({ALPHA: 1.0, "SPY": factors["SPY"], "QQQ": factors["QQQ"],
                       lag_name("SPY", 1): factors["SPY"].shift(1),
                       lag_name("SPY", 2): factors["SPY"].shift(2)}).iloc[2:]
    pd.testing.assert_frame_equal(design(factors, dimson_lags=2), w2)
    pd.testing.assert_frame_equal(design(factors, shifts={"SPY": (-1, -2)}), w2)
    plain = pd.DataFrame({ALPHA: 1.0, "SPY": factors["SPY"], "QQQ": factors["QQQ"]})
    pd.testing.assert_frame_equal(design(factors), plain)
    pd.testing.assert_frame_equal(design(factors, shifts={}), plain)


# ------------------------------------------------------------------ 2. rule
class TestTheRule:
    dates = pd.bdate_range("2025-01-06", periods=20)

    def test_a_lead_a_lag_or_neither_from_the_closes(self):
        evening = Close(time(20, 0), NEW_YORK)
        shifts = automatic_shifts(evening, {"SPY": US_CLOSE}, self.dates)
        assert shifts["SPY"].offsets == (1,) and shifts["SPY"].gap_hours == pytest.approx(4.0)
        assert "lead" in shifts["SPY"].reason
        assert automatic_shifts(US_CLOSE, {"X": evening}, self.dates)["X"].offsets == (-1,)
        treasury = Close(time(15, 30), NEW_YORK)
        assert automatic_shifts(US_CLOSE, {"DGS2": treasury}, self.dates)["DGS2"].offsets == ()
        hour = Close(time(15, 0), NEW_YORK)                               # exactly an hour
        assert automatic_shifts(US_CLOSE, {"X": hour}, self.dates)["X"].offsets == (1,)

    def test_an_unknown_close_gets_neither(self):
        unknown = automatic_shifts(US_CLOSE, {"X": None}, self.dates)["X"]
        assert unknown.offsets == () and unknown.gap_hours is None and "known" in unknown.reason
        assert automatic_shifts(None, {"X": US_CLOSE}, self.dates)["X"].offsets == ()

    def test_an_answer_that_changes_between_dates_gets_neither(self):
        # 19:30 UTC is 14:30 in a New York winter (1.5 h before the close: a
        # lead) and 15:30 in its summer (half an hour: neither).
        dates = pd.bdate_range("2025-02-24", "2025-03-21")
        utc = Close(time(19, 30), "UTC")
        mixed = automatic_shifts(US_CLOSE, {"X": utc}, dates)["X"]
        assert mixed.offsets == () and "changes" in mixed.reason
        assert automatic_shifts(US_CLOSE, {"X": utc}, dates[:5])["X"].offsets == (1,)


# -------------------------------------------------------- 3. rows and dates
def test_rows_drop_where_a_shift_is_missing_and_keep_their_targets_dates():
    index = pd.bdate_range("2025-03-03", periods=10)
    factors = pd.DataFrame({"A": np.arange(10.0), "B": np.arange(10.0) * 10}, index)
    X = design(factors, shifts={"A": (1,), "B": (-2, 0)})
    assert list(X.columns) == [ALPHA, "A", "B", "A (t+1)", "B (t-2)"]
    assert list(X.index) == list(index[2:9])
    assert X["A (t+1)"].iloc[0] == factors["A"].iloc[3]
    assert X["B (t-2)"].iloc[0] == factors["B"].iloc[0]
    assert list(read_through(factors, shifts={"A": (1,), "B": (-2,)})) == list(index[3:])
    assert blocks(factors, {"A": (1, -1)}) == {"A": ("A", "A (t-1)", "A (t+1)"), "B": ("B",)}
    assert shift_name("A", 2) == lead_name("A", 2) == "A (t+2)"
    assert shift_name("A", -1) == "A (t-1)" and shift_name("A", 0) == "A"


def test_with_a_lead_the_fit_loses_its_last_day_and_windows_are_labelled_a_date_later():
    rng = np.random.default_rng(1)
    x = rng.normal(0, 0.01, 300)
    y = 1.0 * x + 0.3 * np.r_[x[1:], 0.0] + rng.normal(0, 0.01, 300)
    result = fitted(y, {"X": x}, shifts={"X": (1,)})
    calendar = result.aligned.calendar
    assert result.fit.residuals.index[-1] == calendar[-2]
    assert list(result.asof) == list(calendar[2:])
    frame = result.rolling(63)
    assert frame.index[-1] == calendar[-1]
    assert frame.index[0] == result.asof[62]
    assert {"X sum", "X sum se", "r2", "residual sd"} <= set(frame.columns)


def test_a_rolling_window_never_reads_past_its_label():
    rng = np.random.default_rng(2)
    x = rng.normal(0, 0.01, 300)
    y = 1.0 * x + 0.3 * np.r_[x[1:], 0.0] + rng.normal(0, 0.01, 300)
    before = fitted(y, {"X": x}, shifts={"X": (1,)}).rolling(63)
    label = before.index[100]
    dates = pd.bdate_range("2024-01-01", periods=301)
    cut = int(np.searchsorted(dates, label, side="right")) - 1             # changes dated after the label
    y2, x2 = y.copy(), x.copy()
    y2[cut:] += rng.normal(0, 0.05, len(y2) - cut)
    x2[cut:] += rng.normal(0, 0.05, len(x2) - cut)
    after = fitted(y2, {"X": x2}, shifts={"X": (1,)}).rolling(63)
    pd.testing.assert_series_equal(after.loc[label], before.loc[label], atol=1e-14, rtol=0)
    assert not np.allclose(after.iloc[-1].to_numpy(), before.iloc[-1].to_numpy())


# ---------------------------------------------------------- 4. asynchrony
def asynchronous(rng, beta=1.2, n=505, gap=4.0, weekday_variance=1e-4, noise=0.028):
    """The factor by segment on a uniform clock: the stock closes at 16:00,
    the target ``gap`` hours later. Each day's interval splits into the gap
    after the stock's close and the rest. Returns the aligned levels and s̄."""
    dates = pd.bdate_range("2024-01-01", periods=n)
    hours = np.diff(dates).astype("timedelta64[h]").astype(float)        # stock interval, hours
    per_hour = weekday_variance / np.mean(hours)
    after_close = rng.normal(0, math.sqrt(gap * per_hour), n)            # G_t, after close t
    rest = rng.normal(0, np.sqrt((hours - gap) * per_hour))              # to the next close
    x = after_close[:-1] + rest
    y = beta * (rest + after_close[1:]) + rng.normal(0, noise * np.sqrt(hours / 24.0))
    s_bar = gap / np.mean(hours)
    return (Input("Y", levels(y, dates), Kind.LEVEL), Input("X", levels(x, dates), Kind.LEVEL),
            s_bar)


def test_the_asynchrony_bias_the_lead_and_weekly_sampling():
    rng = np.random.default_rng(3)
    beta, runs = 1.2, 1000
    plain, lead, weekly, covered = [], [], [], 0
    for _ in range(runs):
        target, regressor, s_bar = asynchronous(rng, beta)
        daily = align(target, [regressor], returns="log")
        plain.append(regress_aligned(daily).fit.value("X"))
        total, se = regress_aligned(daily, shifts={"X": (1,)}).sum("X")
        lead.append(total)
        covered += abs(total - beta) <= Z95 * se
        weeks = align(target, [regressor], returns="log", frequency="week")
        weekly.append(regress_aligned(weeks).fit.value("X"))
    for values, expected in ((plain, beta * (1 - s_bar)), (lead, beta),
                             (weekly, beta * (1 - s_bar / 5))):
        values = np.asarray(values)
        assert abs(values.mean() - expected) < 3 * values.std(ddof=1) / math.sqrt(runs)
    assert np.mean(plain) < beta - 0.1                                    # the bias is real
    assert 0.92 <= covered / runs <= 0.975


# ------------------------------------------------------ 5. simple and log
def test_the_ratio_of_simple_to_log_betas_matches_the_lognormal_formula():
    sC, sS, rho, mC, mS = 0.17, 0.045, 0.35, 0.003, 0.001
    cov = np.array([[sC**2, rho * sC * sS], [rho * sC * sS, sS**2]])
    x = np.random.default_rng(4).multivariate_normal([mC, mS], cov, 100_000)
    dates = pd.date_range("1900-01-01", periods=len(x) + 1, freq="D")
    target, regressor = (Input("C", levels(x[:, 0], dates), Kind.LEVEL),
                         Input("S", levels(x[:, 1], dates), Kind.LEVEL))
    betas = {kind: regress_aligned(align(target, [regressor], returns=kind)).fit.value("S")
             for kind in ("simple", "log")}
    sCS = cov[0, 1]
    expected = (math.exp(mC - mS + (sC**2 - sS**2) / 2) * math.expm1(sCS) / math.expm1(sS**2)
                / (sCS / sS**2))
    assert expected == pytest.approx(1.0159, abs=1e-4)
    assert betas["simple"] / betas["log"] == pytest.approx(expected, abs=0.0055)   # sd 0.0014


# ------------------------------------------------------------- 6. rolling
def test_each_windows_r2_and_residual_sd_equal_a_fit_on_that_slice():
    rng = np.random.default_rng(5)
    x = rng.normal(0, 0.01, 250)
    result = fitted(1.1 * x + rng.normal(0, 0.012, 250), {"X": x}, shifts={"X": (1,)})
    frame = result.rolling(63)
    for i in (0, 77, len(frame) - 1):
        rows = slice(i, i + 63)
        fit = ols(result.y.to_numpy()[rows], result.X.to_numpy()[rows], tuple(result.X.columns))
        assert frame["r2"].iloc[i] == pytest.approx(fit.r2, abs=1e-12)
        assert frame["residual sd"].iloc[i] == pytest.approx(fit.residual_sd, abs=1e-15)
        assert frame["X sum"].iloc[i] == pytest.approx(fit.total(result.blocks["X"])[0], abs=1e-12)


def test_r2_under_no_relation_averages_p_minus_one_over_w_minus_one():
    rng = np.random.default_rng(6)
    W, runs = 126, 3000
    for p in (2, 3):
        r2 = np.array([ols(rng.standard_normal(W),
                           np.column_stack([np.ones(W), rng.standard_normal((W, p - 1))])).r2
                       for _ in range(runs)])
        assert abs(r2.mean() - noise_r2(p, W)) < 3 * r2.std(ddof=1) / math.sqrt(runs)
    assert noise_r2(2, 126) == pytest.approx(0.008)


# --------------------------------------------------------- 7. diagnostics
class TestPortmanteau:
    runs, T = 600, 500

    def rates(self, simulate, seed):
        rng = np.random.default_rng(seed)
        robust = ljung_box = 0
        for _ in range(self.runs):
            x, e = simulate(rng)
            result = portmanteau(residuals_of(1.2 * x + e, x), 10)
            robust += result.p < 0.05
            ljung_box += result.ljung_box_p < 0.05
        return robust / self.runs, ljung_box / self.runs

    def test_both_hold_their_level_on_iid_residuals(self):
        robust, lb = self.rates(lambda rng: (rng.standard_normal(self.T),
                                             rng.standard_normal(self.T)), 7)
        assert abs(robust - 0.05) < binomial(0.05, self.runs)
        assert abs(lb - 0.05) < binomial(0.05, self.runs)

    def test_under_clustering_the_robust_q_holds_and_ljung_box_overrejects(self):
        def clustered(rng):
            h, _ = garch(self.T, rng)
            sd = np.sqrt(h)
            return sd * rng.standard_normal(self.T), sd * rng.standard_normal(self.T)
        robust, lb = self.rates(clustered, 8)
        assert abs(robust - 0.05) < binomial(0.05, self.runs)
        assert lb > 0.09

    def test_both_reject_a_planted_ar1(self):
        def ar1(rng):
            u = rng.standard_normal(self.T)
            e = np.empty(self.T)
            e[0] = u[0]
            for t in range(1, self.T):
                e[t] = 0.3 * e[t - 1] + u[t]
            return rng.standard_normal(self.T), e
        robust, lb = self.rates(ar1, 9)
        assert robust > 0.95 and lb > 0.95

    def test_by_hand(self):
        e = np.array([1.0, -2.0, 0.5, 1.5, -1.0, 0.0])
        c = e - e.mean()
        rho1 = (c[1:] @ c[:-1]) / (c @ c)
        tau1 = 6 * np.sum(c[1:] ** 2 * c[:-1] ** 2) / (c @ c) ** 2
        result = portmanteau(e, 1)
        assert result.acf[0] == pytest.approx(rho1)
        assert result.statistic == pytest.approx(6 * rho1**2 / tau1)
        assert result.ljung_box == pytest.approx(6 * 8 * rho1**2 / 5)


class TestArchLM:
    def test_it_holds_its_level_on_iid_and_rejects_garch(self):
        rng = np.random.default_rng(10)
        runs = 600
        iid = sum(arch_lm(rng.standard_normal(500)).p < 0.05 for _ in range(runs)) / runs
        assert abs(iid - 0.05) < binomial(0.05, runs)
        power = sum(arch_lm(garch(500, rng)[1]).p < 0.05 for _ in range(200)) / 200
        assert power > 0.7                                                    # 86% simulated

    def test_by_hand(self):
        rng = np.random.default_rng(11)
        e = rng.standard_normal(80)
        u = e**2
        Z = np.column_stack([np.ones(75), *(u[5 - j:80 - j] for j in range(1, 6))])
        r2 = ols(u[5:], Z).r2
        assert arch_lm(e).statistic == pytest.approx(75 * r2, abs=1e-10)


class TestCrossCorrelation:
    def test_it_flags_a_missing_lead_and_a_column_in_x_has_none(self):
        rng = np.random.default_rng(12)
        x = rng.normal(0, 0.01, 600)
        y = x + 0.4 * np.r_[x[1:], 0.0] + rng.normal(0, 0.01, 600)
        plain = diagnostics(fitted(y, {"X": x})).cross[0]
        assert 1 in plain.outside()
        assert abs(plain.r[plain.offsets.index(0)]) < 1e-12
        led = diagnostics(fitted(y, {"X": x}, shifts={"X": (1,)})).cross[0]
        assert led.in_design == (False, False, True, True, False)
        assert abs(led.r[led.offsets.index(1)]) < 1e-12
        assert 1 not in led.outside()

    def test_its_band_holds_its_level_under_a_shared_variance(self):
        rng = np.random.default_rng(13)
        runs, T, rejected = 600, 500, 0
        for _ in range(runs):
            h, _ = garch(T + 1, rng)
            sd = np.sqrt(h)
            x, e = sd * rng.standard_normal(T + 1), sd * rng.standard_normal(T + 1)
            cross = diagnostics(fitted(1.2 * x[:-1] + e[:-1], {"X": x[:-1]})).cross[0]
            rejected += 1 in cross.outside()
        assert abs(rejected / runs - 0.05) < binomial(0.05, runs)


class TestInfluenceAndCollinearity:
    def test_each_dfbeta_equals_a_refit_without_that_row(self):
        rng = np.random.default_rng(14)
        x = rng.normal(0, 0.01, 150)
        y = 1.3 * x + rng.standard_t(3, 150) * 0.01
        result = fitted(y, {"X": x}, shifts={"X": (1,)})
        every = dfbetas(result.X, result.fit.residuals)
        X, yv = result.X.to_numpy(), result.y.to_numpy()
        for i in (0, 40, len(yv) - 1):
            keep = np.arange(len(yv)) != i
            refit = np.linalg.lstsq(X[keep], yv[keep], rcond=None)[0]
            assert np.allclose(result.fit.coef - refit, every[i], atol=1e-10)
        top = diagnostics(result).influence["X"]
        moves = every[:, 1:].sum(axis=1)
        assert top[0].dfbeta == pytest.approx(moves[np.argmax(np.abs(moves))])
        assert top[0].without == pytest.approx(result.sum("X")[0] - top[0].dfbeta)
        assert len(top) == 5

    def test_vif_matches_the_auxiliary_regressions(self):
        rng = np.random.default_rng(15)
        F = rng.standard_normal((300, 3)) @ np.array([[1, 0.7, 0.2], [0, 0.5, 0.6], [0, 0, 0.4]])
        X = pd.DataFrame(np.column_stack([np.ones(300), F]), columns=[ALPHA, "a", "b", "c"])
        vifs = vif(X)
        for j, name in enumerate(("a", "b", "c")):
            others = np.column_stack([np.ones(300), np.delete(F, j, axis=1)])
            r2 = ols(F[:, j], others).r2
            assert vifs[name] == pytest.approx(1 / (1 - r2), rel=1e-10)

    def test_the_scaled_condition_number_is_one_for_orthogonal_columns(self):
        base = np.array([[1, 1, 1], [1, -1, 1], [1, 1, -1], [1, -1, -1]], dtype=float)
        X = np.tile(base, (25, 1)) * [1.0, 0.01, 0.003]
        fit = ols(np.random.default_rng(16).standard_normal(100), X)
        assert fit.condition_scaled == pytest.approx(1.0, abs=1e-12)
        assert fit.condition == pytest.approx(1 / 0.003, rel=1e-12)

    def test_tails_halves_and_the_whole_report(self):
        rng = np.random.default_rng(17)
        x = rng.normal(0, 0.01, 400)
        result = fitted(1.0 * x + rng.normal(0, 0.01, 400), {"X": x})
        report = diagnostics(result)
        z = result.fit.residuals.to_numpy() / result.fit.residual_sd
        assert report.tails.beyond_3 == int(np.sum(np.abs(z) > 3))
        assert report.tails.expected_beyond_3 == pytest.approx(len(z) * BEYOND_3)
        assert BEYOND_3 == pytest.approx(0.0026998, abs=1e-7)
        half = len(z) // 2
        first = ols(result.y.to_numpy()[:half], result.X.to_numpy()[:half],
                    tuple(result.X.columns)).total(("X",))
        stable = report.stability[0]
        assert stable.first == pytest.approx(first)
        assert stable.z == pytest.approx((stable.first[0] - stable.second[0])
                                         / math.hypot(stable.first[1], stable.second[1]))
        assert report.autocorrelation.lags == 10 and report.arch.lags == 5
        assert report.vif == {"X": 1.0}


# --------------------------------------------------------------- 8. Blume
def test_blume_by_hand():
    assert blume(1.2, 0.1) == pytest.approx((0.67 * 1.2 + 0.33, 0.067))
    assert blume(1.0, 0.0) == pytest.approx((1.0, 0.0))


# ---------------------------------------------------------- 9. rejections
class TestRejections:
    def test_too_few_observations(self):
        rng = np.random.default_rng(18)
        x = rng.normal(0, 0.01, MIN_DAYS)
        with pytest.raises(ValueError, match=f"needs {MIN_DAYS}"):
            fitted(x + rng.normal(0, 0.01, MIN_DAYS), {"X": x}, shifts={"X": (1,)})
        fitted(x + rng.normal(0, 0.01, MIN_DAYS), {"X": x})                 # exactly 60 is enough

    def test_shifts(self):
        factors = pd.DataFrame({"A": np.zeros(10)}, pd.bdate_range("2025-01-01", periods=10))
        with pytest.raises(ValueError, match="-2 to \\+2"):
            design(factors, shifts={"A": (3,)})
        with pytest.raises(ValueError, match="-2 to \\+2"):
            design(factors, shifts={"A": (0.5,)})
        with pytest.raises(ValueError, match="isn't a factor"):
            design(factors, shifts={"B": (1,)})
        with pytest.raises(ValueError, match="not both"):
            design(factors, dimson_lags=1, shifts={"A": (1,)})
        with pytest.raises(ValueError, match="negative"):
            design(factors, dimson_lags=-1)

    def test_diagnostics(self):
        with pytest.raises(ValueError, match="autocorrelations"):
            portmanteau(np.random.default_rng(19).standard_normal(10), 9)
        with pytest.raises(ValueError, match="ARCH-LM"):
            arch_lm(np.ones(11))
        x = np.random.default_rng(20).normal(0, 0.01, 100)
        with pytest.raises(ValueError, match="exact fit"):
            diagnostics(fitted(2.0 * x, {"X": x}))
        y = pd.Series(x)
        X = pd.DataFrame(np.column_stack([np.ones(100), x]))
        with pytest.raises(ValueError, match="asof"):
            rolling_regression(y, X, 63, asof=pd.RangeIndex(99))
        assert rolling_regression(y, X, 63)["r2"].notna().all()
        assert NEWEY_WEST in ols(x, X.to_numpy()).covariance
