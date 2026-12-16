"""Synthetic worlds with a known release, for ER's tests (D165, D167).

Every world is a mixture of lognormals: ordinary sessions of variance
:math:`v`, plus, at expiries on or after the reacting session, a release
whose log move is a compensated mixture of normals. So every option has a
closed-form price (Black's formula per component). Shared by
``test_earnings_move.py`` and ``test_earnings_page.py``.
"""

import math
from datetime import date, datetime, time
from statistics import NormalDist
from zoneinfo import ZoneInfo

import numpy as np

from quant_hub.data.earnings import sessions
from quant_hub.data.fundamentals import Fact
from quant_hub.data.options import OptionChain, OptionQuote
from quant_hub.data.statements import quarterly

PHI = NormalDist()
NY = ZoneInfo("America/New_York")
V = 0.25**2 / 252                       # an ordinary session at 25% a year
S = 0.05                                # a 5% release
MONDAY_CLOSE = datetime(2026, 11, 16, 16, 0, tzinfo=NY)
THURSDAY = date(2026, 11, 19)           # the reacting session
FRIDAYS = (date(2026, 11, 20), date(2026, 11, 27), date(2026, 12, 4))


def black_call(forward: float, strike: float, total: float) -> float:
    """Undiscounted Black call at total variance ``total``."""
    if total <= 0:
        return max(forward - strike, 0.0)
    sd = math.sqrt(total)
    d1 = math.log(forward / strike) / sd + sd / 2
    return forward * PHI.cdf(d1) - strike * PHI.cdf(d1 - sd)


class Jump:
    """A release's log move: a mixture of normals N(a_i, s_i²) with weights
    p_i, shifted so that E[e^J] = 1 (the compensator)."""

    def __init__(self, *components: tuple[float, float, float]):
        self.p = np.array([c[0] for c in components])
        a = np.array([c[1] for c in components], dtype=float)
        self.s = np.array([c[2] for c in components], dtype=float)
        self.mu = a - math.log(float(np.sum(self.p * np.exp(a + self.s**2 / 2))))

    @property
    def log_contract(self) -> float:
        """2E[e^J - 1 - J] = -2E[J], what the model-free reading reads."""
        return -2.0 * float(np.sum(self.p * self.mu))

    @property
    def second_moment(self) -> float:
        return float(np.sum(self.p * (self.s**2 + self.mu**2)))

    def call(self, forward: float, strike: float, ordinary: float) -> float:
        return float(sum(p * black_call(forward * math.exp(m + s * s / 2), strike, ordinary + s * s)
                         for p, m, s in zip(self.p, self.mu, self.s)))

    def sample(self, rng, n: int) -> np.ndarray:
        which = rng.choice(len(self.p), size=n, p=self.p)
        return self.mu[which] + self.s[which] * rng.standard_normal(n)


NORMAL = Jump((1.0, 0.0, S))
TWO_WAY = Jump((0.5, 0.05, 0.0), (0.5, -0.05, 0.0))
TWO_WAY_WIDE = Jump((0.5, 0.08, 0.0), (0.5, -0.08, 0.0))
FAT = Jump((0.8, 0.0, 0.03), (0.2, 0.0, 0.096))
NONE = Jump((1.0, 0.0, 0.0))


def dte_to(at: datetime, day: date) -> float:
    return (datetime.combine(day, time(16), NY) - at).total_seconds() / 86400.0


def world_chain(at: datetime, expiries, reaction: date, v: float = V, jump: Jump = NORMAL,
                reach=(-8.0, 6.0), strikes: int = 161, spread: float = 0.0, rate: float = 0.0,
                spot: float = 100.0, totals: dict | None = None, symbol: str = "X") -> OptionChain:
    """Calls and puts at every strike, priced in the world (module docstring),
    at ±``spread`` around the price. ``reach`` is the strikes' range in
    each expiry's standard deviations, with a strike at the forward.
    ``totals`` overrides an expiry's total variance with a flat smile."""
    quotes = []
    for day in expiries:
        dte = dte_to(at, day)
        years = dte / 365.0
        forward, discount = spot * math.exp(rate * years), math.exp(-rate * years)
        ordinary = v * sessions(at, day)
        if totals is not None and day in totals:
            world, ordinary = NONE, totals[day]
        else:
            world = jump if day >= reaction else NONE
        sd = math.sqrt(ordinary + world.second_moment)
        grid = forward * np.exp(np.linspace(reach[0] * sd, reach[1] * sd, strikes))
        for strike in sorted({*np.round(grid, 8), forward}):
            call = discount * world.call(forward, float(strike), ordinary)
            put = call - discount * (forward - strike)
            for kind, price in (("call", call), ("put", put)):
                if price > 1e-10:
                    quotes.append(OptionQuote(kind, float(strike), dte, price * (1 - spread),
                                              price * (1 + spread)))
    return OptionChain(symbol, "test", at.astimezone().replace(tzinfo=None), spot, rate, 0.0,
                       tuple(quotes))


# ------------------------------------------------- a quarterly filer
FILED = {2025: ("2025-04-30", "2025-07-30", "2025-10-29", "2026-02-10"),
         2026: ("2026-04-29", "2026-07-29", "2026-10-28", "2027-02-10")}


def fact(concept, start, end, value, filed, form="10-Q", unit="USD"):
    return Fact("us-gaap", concept, unit, start, end, float(value), None, None, form, filed,
                f"{form}-{filed}-{concept}")


def calendar_filer():
    """Revenue 100 a quarter in 2025 and 120 in 2026, year to date as filed;
    diluted EPS 1.00 then 1.50 a quarter, and the year's in the 10-K."""
    facts = []
    for fy, revenue, eps in ((2025, 100, 1.0), (2026, 120, 1.5)):
        starts = (f"{fy}-01-01", f"{fy}-04-01", f"{fy}-07-01", f"{fy}-10-01")
        ends = (f"{fy}-03-31", f"{fy}-06-30", f"{fy}-09-30", f"{fy}-12-31")
        forms = ("10-Q", "10-Q", "10-Q", "10-K")
        for n, (start, end, filed, form) in enumerate(zip(starts, ends, FILED[fy], forms)):
            facts.append(fact("Revenues", f"{fy}-01-01", end, revenue * (n + 1), filed, form))
            if n < 3:
                facts.append(fact("EarningsPerShareDiluted", start, end, eps, filed, form,
                                  "USD/shares"))
        facts.append(fact("EarningsPerShareDiluted", f"{fy}-01-01", f"{fy}-12-31", 4 * eps,
                          FILED[fy][3], "10-K", "USD/shares"))
    return quarterly(facts, 12)
