"""GJR-GARCH(1,1) with Student-t errors (``models/gjr_garch.py``), against its
definition, closed forms, GARCH(1,1), and simulated worlds whose truth is known."""

import math

import numpy as np
import pytest

from quant_hub.models import garch
from quant_hub.models.gjr_garch import (
    MAX_PERSISTENCE,
    MIN_OBSERVATIONS,
    GJRFit,
    GJRParameters,
    _decode,
    _encode,
    fit_gjr,
    gjr_steps,
    gjr_variances,
    log_density,
    negative_log_likelihood,
    simulate_gjr,
    t_shocks,
)

TRUTH = GJRParameters(mean=0.0003, omega=3e-6, alpha=0.03, gamma=0.14, beta=0.87, nu=6.0)


def within(sample: np.ndarray, truth: float, errors: float = 4.0) -> bool:
    """Whether a sample mean is within ``errors`` standard errors of ``truth``."""
    return abs(sample.mean() - truth) < errors * sample.std(ddof=1) / math.sqrt(sample.size)


def moment(f, nu: float) -> float:
    """The integral of ``f`` against the density, on a grid fine at zero and
    wide enough for a t's tails."""
    z = np.sinh(np.linspace(-12, 12, 400_001))
    return float(np.trapezoid(f(z) * np.exp(log_density(z, nu)), z))


class TestParameters:
    def test_persistence_and_the_long_run(self):
        assert TRUTH.persistence == pytest.approx(0.03 + 0.07 + 0.87)
        assert TRUTH.unconditional_variance == pytest.approx(3e-6 / 0.03)

    def test_gamma_may_be_negative_down_to_minus_alpha(self):
        GJRParameters(0.0, 1e-6, 0.1, -0.1, 0.8, 8.0)
        with pytest.raises(ValueError, match="non-negative"):
            GJRParameters(0.0, 1e-6, 0.1, -0.11, 0.8, 8.0)

    @pytest.mark.parametrize("change", [
        {"omega": 0.0}, {"alpha": -0.01}, {"beta": -0.01}, {"gamma": 0.3}, {"nu": 2.0},
        {"mean": math.nan}, {"nu": math.inf}])
    def test_invalid_parameters_rejected(self, change):
        with pytest.raises(ValueError):
            GJRParameters(**{"mean": 0.0, "omega": 1e-6, "alpha": 0.05, "gamma": 0.1,
                             "beta": 0.85, "nu": 8.0, **change})


class TestDensity:
    @pytest.mark.parametrize("nu", [4.5, 8.0, 200.0])
    def test_it_is_a_law_with_variance_one_split_evenly(self, nu):
        assert moment(np.ones_like, nu) == pytest.approx(1, abs=1e-6)
        assert moment(np.square, nu) == pytest.approx(1, abs=1e-4)
        assert moment(lambda z: z ** 2 * (z < 0), nu) == pytest.approx(0.5, abs=1e-4)

    def test_it_becomes_the_normals(self):
        z = np.linspace(-4, 4, 9)
        normal = -0.5 * np.log(2 * np.pi) - 0.5 * z ** 2
        assert log_density(z, 1e6) == pytest.approx(normal, abs=1e-4)

    def test_draws_have_variance_one(self):
        z = t_shocks(8.0, 200_000, np.random.default_rng(1))
        assert within(z, 0.0) and within(z ** 2, 1.0) and within(z ** 2 * (z < 0), 0.5)

    def test_no_variance_at_two(self):
        with pytest.raises(ValueError, match="above 2"):
            log_density(np.zeros(1), 2.0)


class TestRecursion:
    def test_matches_the_definition(self):
        world = simulate_gjr(TRUTH, 200, seed=9)
        h = TRUTH.unconditional_variance
        for r, simulated in zip(world.returns, world.conditional_variances):
            assert simulated == pytest.approx(h)
            e = r - TRUTH.mean
            h = TRUTH.omega + (0.03 + 0.14 * (e < 0)) * e ** 2 + 0.87 * h
        filtered = gjr_variances(world.returns, TRUTH)
        assert filtered[:-1] == pytest.approx(world.conditional_variances)
        assert filtered[-1] == pytest.approx(h)

    def test_a_down_day_adds_more_than_the_same_up_day(self):
        up, down = (gjr_variances(np.array([TRUTH.mean + s * 0.02]), TRUTH)[-1] for s in (1, -1))
        assert down - up == pytest.approx(TRUTH.gamma * 0.02 ** 2)

    def test_same_seed_same_world(self):
        a, b, c = (simulate_gjr(TRUTH, 50, seed=s).returns for s in (3, 3, 4))
        assert np.array_equal(a, b) and not np.array_equal(a, c)

    def test_long_run_variance(self):
        returns = simulate_gjr(TRUTH, 200_000, seed=5).returns
        blocks = ((returns - TRUTH.mean) ** 2).reshape(200, -1).mean(axis=1)   # near independent
        assert within(blocks, TRUTH.unconditional_variance)


class TestForecast:
    def paths(self, p, h, days=21, paths=100_000):
        steps = gjr_steps(p, h, np.random.default_rng(11), paths, days)
        return np.stack(list(steps), axis=1)

    @pytest.mark.parametrize("ratio", [0.3, 4.0])
    def test_the_closed_form_is_the_paths_variance(self, ratio):
        p = GJRParameters(0.0, 3e-6, 0.03, 0.14, 0.87, 10.0)
        h = ratio * p.unconditional_variance
        expected = garch.average_variance_forecast(p, h, np.array([21]))[0] * 21
        assert within(self.paths(p, h).sum(axis=1) ** 2, expected)

    def test_bad_news_skews_the_sum_by_the_formula(self):
        # Two days: E[(e1 + e2)^3] = 3 E[e1 e2^2] = 3 gamma h^1.5 E[z^3; z<0].
        h = 1e-4
        for gamma in (0.14, 0.0):
            p = GJRParameters(0.0, 3e-6, 0.03, gamma, 0.87, 10.0)
            e = self.paths(p, h, days=2, paths=400_000)
            third = moment(lambda z: z ** 3 * (z < 0), 10.0)
            assert within(e[:, 0] * e[:, 1] ** 2, gamma * h ** 1.5 * third)
            total = e.sum(axis=1) ** 3
            assert (total.mean() < -4 * total.std() / math.sqrt(total.size)) == (gamma > 0)

    def test_refuses_a_variance_of_zero(self):
        with pytest.raises(ValueError, match="positive"):
            next(gjr_steps(TRUTH, 0.0, np.random.default_rng(1), 10, 1))


class TestGarchIsTheSpecialCase:
    """At gamma = 0 and a large nu the model is ``models/garch.py``'s."""

    plain = garch.GARCH11Parameters(0.0002, 4e-6, 0.08, 0.88)
    nested = GJRParameters(0.0002, 4e-6, 0.08, 0.0, 0.88, 1e6)

    def test_the_same_variances_forecast_and_likelihood(self):
        r = garch.simulate_garch11(self.plain, 600, seed=3).returns
        h = gjr_variances(r, self.nested)
        assert h[:-1] == pytest.approx(garch.conditional_variances(r, self.plain), rel=1e-12)
        assert h[-1] == pytest.approx(
            garch.next_variance(self.plain, float(r[-1]), float(h[-2])), rel=1e-12)
        days = np.array([1, 21, 252])
        assert np.array_equal(garch.average_variance_forecast(self.nested, 3e-4, days),
                              garch.average_variance_forecast(self.plain, 3e-4, days))
        fit = garch.fit_garch11(r)
        q = fit.parameters
        same = GJRParameters(q.mean, q.omega, q.alpha, 0.0, q.beta, 1e6)
        assert negative_log_likelihood(r, same) == pytest.approx(
            fit.negative_log_likelihood, abs=2e-3)

    def test_on_a_garch_world_the_fit_gains_no_more_than_chance(self):
        r = garch.simulate_garch11(self.plain, 1500, seed=8).returns
        gain = (garch.fit_garch11(r).negative_log_likelihood
                - fit_gjr(r).negative_log_likelihood)
        assert -1e-3 < gain < 6.9          # twice it is about chi-squared(2): 13.8 is 1 in 1,000


class TestFit:
    @pytest.fixture(scope="class")
    def world(self):
        return simulate_gjr(TRUTH, 5000, seed=21).returns

    @pytest.fixture(scope="class")
    def fit(self, world):
        return fit_gjr(world)

    def test_recovers_the_truth(self, fit):
        p = fit.parameters
        assert fit.converged and not fit.refusal and not fit.notes
        assert p.alpha == pytest.approx(TRUTH.alpha, abs=0.025)
        assert p.gamma == pytest.approx(TRUTH.gamma, abs=0.05)
        assert p.beta == pytest.approx(TRUTH.beta, abs=0.03)
        assert p.persistence == pytest.approx(TRUTH.persistence, abs=0.02)
        assert p.nu == pytest.approx(TRUTH.nu, abs=1.2)

    def test_it_is_the_likelihoods_best_and_consistent(self, world, fit):
        assert fit.negative_log_likelihood == pytest.approx(
            negative_log_likelihood(world, fit.parameters), abs=1e-6)
        assert fit.negative_log_likelihood <= negative_log_likelihood(world, TRUTH)
        assert np.array_equal(np.append(fit.conditional_variances, fit.next_variance),
                              gjr_variances(world, fit.parameters))

    def test_the_mirror_image_swaps_up_and_down(self, world):
        # A world where good news is what raises variance has gamma < 0.
        p, q = (fit_gjr(s * world[:1500]).parameters for s in (1, -1))
        assert q.alpha == pytest.approx(p.alpha + p.gamma, abs=2e-3)
        assert q.gamma == pytest.approx(-p.gamma, abs=2e-3)
        assert q.mean == pytest.approx(-p.mean, abs=1e-5)

    def test_units_and_repeats_change_nothing(self, world):
        r = world[:500]
        a, b, percent = fit_gjr(r), fit_gjr(r), fit_gjr(100 * r)
        assert a.parameters == b.parameters
        assert percent.parameters.persistence == pytest.approx(a.parameters.persistence, abs=2e-3)
        assert percent.next_variance == pytest.approx(1e4 * a.next_variance, rel=5e-3)

    def test_coordinates_round_trip(self):
        for p in (TRUTH, GJRParameters(0.0, 1e-6, 0.1, -0.08, 0.85, 3.0)):
            back = _decode(_encode(p, 0.01), 0.01)
            assert [back.mean, back.omega, back.alpha, back.gamma, back.beta, back.nu] == (
                pytest.approx([p.mean, p.omega, p.alpha, p.gamma, p.beta, p.nu], rel=1e-9))

    @pytest.mark.parametrize("returns, message", [
        (np.zeros(MIN_OBSERVATIONS - 1), "at least"),
        (np.zeros(MIN_OBSERVATIONS), "positive variance"),
        (np.full(MIN_OBSERVATIONS, np.nan), "finite"),
        (np.zeros((MIN_OBSERVATIONS, 2)), "one-dimensional")])
    def test_refuses_what_it_cant_fit(self, returns, message):
        with pytest.raises(ValueError, match=message):
            fit_gjr(returns)


class TestWhenAFitIsNoUse:
    def fit(self, converged=True, **change):
        p = GJRParameters(**{"mean": 0.0, "omega": 1e-6, "alpha": 0.05, "gamma": 0.1,
                             "beta": 0.85, "nu": 8.0, **change})
        return GJRFit(p, 0.0, np.ones(1), 1.0, converged, 1)

    def test_an_ordinary_fit_is_used(self):
        assert self.fit().refusal == "" and self.fit().notes == ()

    def test_refusals(self):
        assert "converge" in self.fit(converged=False).refusal
        assert "never fade" in self.fit(beta=MAX_PERSISTENCE - 0.0999).refusal
        assert "no variance" in self.fit(nu=2.06).refusal

    def test_ordinary_bounds_are_noted_not_refused(self):
        fit = self.fit(alpha=0.0, nu=400.0)
        assert fit.refusal == ""
        assert len(fit.notes) == 2 and "up days" in fit.notes[0] and "normal" in fit.notes[1]

    def test_one_iteration_doesnt_converge(self):
        fit = fit_gjr(simulate_gjr(TRUTH, 300, seed=2).returns, max_iterations=1)
        assert not fit.converged and fit.refusal
