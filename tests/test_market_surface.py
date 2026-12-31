"""Market surface (C4): a fitted chain as (sigma, r, q) at any strike and
expiry, consistent with the chain; and strategy legs priced from it."""

import math
from datetime import datetime

import numpy as np
import pytest

from quant_hub.data.options import ExpiryCarry, OptionChain, OptionQuote
from quant_hub.models.black_scholes import MarketInputs, price_array
from quant_hub.models.carry import implied_carry
from quant_hub.models.market_surface import MarketSurface, apply_surface
from quant_hub.models.strategy import OptionLeg, Strategy, leg_inputs, strategy_value
from quant_hub.models.svi import RawSVI, SSVISurface, SVIFit
from quant_hub.models.vol_surface import (
    SliceFit,
    SurfaceFit,
    SyntheticChainSpec,
    chain_implied_vols,
    fit_surface,
    synthetic_chain,
)

TRUTH = SSVISurface(v0=0.25**2, v_inf=0.20**2, kappa=2.0, rho=-0.6, eta=1.2)
SPEC = SyntheticChainSpec(rate=0.045, dividend_yield=0.015, noise=0.0, parity_pairs=5)


@pytest.fixture(scope="module")
def surface() -> MarketSurface:
    return MarketSurface(fit_surface(implied_carry(synthetic_chain(TRUTH, SPEC)).chain))


class TestOnTheFittedExpiries:
    def test_points_reproduce_the_truth_and_the_carry(self, surface):
        for s in surface.fit.slices:
            forward = SPEC.spot * math.exp((SPEC.rate - SPEC.dividend_yield) * s.years)
            for strike in (0.9 * forward, forward, 1.05 * forward):
                p = surface.point(strike, s.dte)
                true_iv = float(TRUTH.slice(s.years).implied_vol(math.log(strike / forward),
                                                                 s.years))
                assert p.forward == pytest.approx(forward, rel=1e-9)
                assert p.rate == pytest.approx(SPEC.rate, abs=1e-9)
                assert p.dividend_yield == pytest.approx(SPEC.dividend_yield, abs=1e-9)
                assert p.vol == pytest.approx(true_iv, abs=2e-4)

    def test_pricing_from_the_surface_reproduces_the_quotes(self, surface):
        chain, ivs = surface.fit.chain, surface.fit.ivs
        for i, q in enumerate(chain.quotes):
            if not ivs.usable[i]:
                continue
            p = surface.point(q.strike, q.dte)
            model = float(price_array(surface.spot, q.strike, q.dte, p.rate, p.vol,
                                      q.option_type, p.dividend_yield))
            assert model == pytest.approx(q.mid, abs=max(0.01 * q.half_spread, 2e-4))


class TestBetweenAndBeyond:
    def test_total_variance_is_linear_in_time_at_fixed_moneyness(self, surface):
        front, back = surface.fit.slices[2], surface.fit.slices[3]
        years = 0.3 * front.years + 0.7 * back.years
        lam = (back.years - years) / (back.years - front.years)
        for k in (-0.1, 0.0, 0.05):
            forward = surface.point(100.0, years * 365).forward
            p = surface.point(forward * math.exp(k), years * 365)
            expected = (lam * float(front.fit.params.total_variance(k))
                        + (1 - lam) * float(back.fit.params.total_variance(k)))
            assert p.vol**2 * years == pytest.approx(expected, rel=1e-10)
            assert not p.extrapolated

    def test_carry_interpolates_linearly_in_time(self, surface):
        front, back = surface.fit.slices[0], surface.fit.slices[1]
        years = 0.5 * (front.years + back.years)
        p = surface.point(100.0, years * 365)
        carries = [math.log(s.forward / surface.spot) / s.years for s in (front, back)]
        assert math.log(p.forward / surface.spot) / years == pytest.approx(np.mean(carries))

    @pytest.mark.parametrize("which, factor", [(0, 0.5), (-1, 1.5)])
    def test_vol_is_held_flat_outside_the_fitted_expiries(self, surface, which, factor):
        edge = surface.fit.slices[which]
        dte = edge.dte * factor
        for k in (-0.05, 0.0):
            at_edge = surface.point(edge.forward * math.exp(k), edge.dte)
            beyond = surface.point(surface.point(100.0, dte).forward * math.exp(k), dte)
            assert beyond.vol == pytest.approx(at_edge.vol, rel=1e-10)
            assert beyond.extrapolated

    def test_far_wing_strikes_are_flagged(self, surface):
        s = surface.fit.slices[2]
        assert not surface.point(s.forward, s.dte).extrapolated
        assert surface.point(s.forward * math.exp(s.k_min - 0.5), s.dte).extrapolated

    def test_invalid_requests_rejected(self, surface):
        with pytest.raises(ValueError):
            surface.point(0.0, 30.0)
        with pytest.raises(ValueError):
            surface.point(100.0, -1.0)


class TestKnownAnswer:
    """One point between two expiries whose carry, rate and smile all differ,
    worked by hand from the fixture's constants (T = 0.2, 0.4 and 0.6 years):

    * halfway in time, so carry = (0.01 + 0.05)/2 = 0.03, r = (0.02 + 0.08)/2
      = 0.05, q = 0.05 - 0.03 = 0.02 and F = 100 exp(0.03 * 0.4) = 100 exp(0.012);
    * K = 100 exp(0.112), so k = 0.112 - 0.012 = 0.10;
    * sqrt(0.10^2 + 0.075^2) = 0.125, so w = 0.004 + 0.032 * 0.125 = 0.008 in
      front and 0.024 + 0.096 * 0.125 = 0.036 behind;
    * w(0.4) = (0.008 + 0.036)/2 = 0.022, so vol = sqrt(0.022/0.4) = sqrt(0.055).
    """

    @pytest.fixture
    def uneven(self) -> MarketSurface:
        front = self._slice(73.0, 0.2, 100.0 * math.exp(0.01 * 0.2), a=0.004, b=0.032)
        back = self._slice(219.0, 0.6, 100.0 * math.exp(0.05 * 0.6), a=0.024, b=0.096)
        # The flat rate and yield are deliberately wrong: each expiry has its own carry.
        chain = OptionChain(
            "X", "test", datetime.now(), 100.0, 0.5, 0.3,
            tuple(OptionQuote("call", 110.0, s.dte, 1.0, 1.1) for s in (front, back)),
            carry={73.0: ExpiryCarry(front.forward, math.exp(-0.02 * 0.2)),
                   219.0: ExpiryCarry(back.forward, math.exp(-0.08 * 0.6))})
        # w_back - w_front = 0.020 + 0.064 sqrt(k^2 + 0.075^2), least at k = 0.09.
        gap = 0.020 + 0.064 * math.hypot(0.09, 0.075)
        return MarketSurface(SurfaceFit(chain, chain_implied_vols(chain), (front, back), (), (gap,)))

    @staticmethod
    def _slice(dte: float, years: float, forward: float, a: float, b: float) -> SliceFit:
        params = RawSVI(a=a, b=b, rho=0.0, m=0.0, sigma=0.075)
        fit = SVIFit(params, chi2_per_point=1.0, rmse_vol=0.0, n_points=5, converged=True,
                     iterations=1)
        k_min, k_max = 0.09, 0.11
        g = float(params.butterfly_g(np.linspace(k_min, k_max, 21)).min())
        return SliceFit(dte, years, forward, fit, k_min, k_max, min_butterfly_g=g)

    def test_a_point_between_expiries_matches_the_hand_calculation(self, uneven):
        p = uneven.point(100.0 * math.exp(0.112), 146.0)
        assert p.forward == pytest.approx(100.0 * math.exp(0.012), rel=1e-12)
        assert p.rate == pytest.approx(0.05, rel=1e-12)
        assert p.dividend_yield == pytest.approx(0.02, rel=1e-12)
        assert p.vol == pytest.approx(math.sqrt(0.055), rel=1e-12)
        assert not p.extrapolated


class TestStrategiesOnTheSurface:
    def test_legs_take_the_surface_inputs(self, surface):
        strategy = Strategy((OptionLeg("put", 95.0, 60.0, -1), OptionLeg("call", 105.0, 91.0, 1)))
        priced = apply_surface(strategy, surface)
        market = MarketInputs(surface.spot, 0.0, 0.5, 0.0)    # deliberately wrong flat inputs
        value = 0.0
        for leg in priced.legs:
            p = surface.point(leg.strike, leg.dte)
            assert leg_inputs(leg, market) == (p.vol, p.rate, p.dividend_yield)
            value += leg.quantity * priced.multiplier * float(price_array(
                surface.spot, leg.strike, leg.dte, p.rate, p.vol, leg.option_type,
                p.dividend_yield))
        got = strategy_value(priced, market, np.array([surface.spot]))[0]
        assert got == pytest.approx(value, rel=1e-12)

    def test_legs_without_overrides_use_the_market(self):
        leg = OptionLeg("call", 100.0, 30.0, 1)
        market = MarketInputs(100.0, 0.03, 0.2, 0.01)
        assert leg_inputs(leg, market) == (0.2, 0.03, 0.01)

    @pytest.mark.parametrize("kwargs", [{"vol": 0.0}, {"vol": math.nan}, {"rate": math.inf}])
    def test_invalid_leg_inputs_rejected(self, kwargs):
        with pytest.raises(ValueError):
            OptionLeg("call", 100.0, 30.0, 1, **kwargs)

    def test_a_surface_needs_a_fitted_expiry(self, surface):
        from dataclasses import replace
        with pytest.raises(ValueError):
            MarketSurface(replace(surface.fit, slices=(), calendar_gaps=()))
