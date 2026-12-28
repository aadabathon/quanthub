r"""Do your stock picks beat the market by more than luck? (D197)

The design, its simulations and why each choice was made are in
``docs/idea-record-design.md``. This is the math.

1. The result
-------------
For one idea, with the stock's and SPY's adjusted closes on the window's
sessions :math:`0 \dots h` (h = 63), :math:`V_t = P_t / P_0` and
:math:`M_t` the same for SPY:

.. math::  y = (V_h - 1) - \beta\,(M_h - 1)

what a dollar of the stock earned with :math:`\beta` dollars of SPY sold
against it, neither touched since. β is fixed when the idea is recorded, by
least squares on the last ``BETA_SESSIONS`` = 252 daily simple total returns:
:math:`r_t = a + \beta m_t + e_t`.

2. The yardstick: no edge
-------------------------
With :math:`\hat\sigma^2 = \sum e_t^2 / (252 - 2)`, the stock's **usual
move** over the window is :math:`s = \hat\sigma \sqrt h`, and with no edge

.. math::  \ln(1 + y) \sim N(-s^2/2,\; s^2), \qquad
           q_\tau = e^{\,z_\tau s - s^2/2} - 1.

The :math:`-s^2/2` makes :math:`E[y] = 0`: no edge means no **average**
gain. The median is then a little below zero, since a few big winners carry
the average. A yardstick with a zero median would pay anyone who merely
leaned low.

It ignores fat tails, volatility clustering, the error in β and cash
interest (a stock with β = 1.3 should lag this y by 0.3 of the bill rate's
quarter).

3. The lean, and the record's main number
------------------------------------------
A forecast's **lean** is how far its median sits from the yardstick's, in
usual moves, clipped so one bold call can't decide the record. An idea's
result is in the same units:

.. math::  u_i = \mathrm{clip}\Bigl(\frac{q_{0.5} - q^0_{0.5}}{s_i}, -1, 1\Bigr),
           \qquad z_i = y_i / s_i, \qquad
           c = \frac{\sum u_i z_i}{\sqrt{\sum u_i^2 \sum z_i^2}}

c is a correlation about **zero**, not about the averages: picks that all
lean up and all win are an edge, and the ordinary correlation can't see it.
For an idea's **source** the lean is its direction, +1 or −1.

4. Is it luck? Count days, not ideas
------------------------------------
Windows overlap and stocks move together, so ideas aren't independent
draws. But y is a sum over days. The gain of idea i on day t is

.. math::  g_{i,t} = (V_{i,t} - V_{i,t-1}) - \beta_i (M_{i,t} - M_{i,t-1}),
           \qquad \sum_t g_{i,t} = y_i \text{ exactly.}

Add up every idea open on day t, each weighted by a lean that was fixed
before its window began:

.. math::  G_t = \sum_i \frac{u_i}{s_i} g_{i,t}, \qquad \sum_t G_t = \sum_i u_i z_i,
           \qquad T = \frac{\sum_t G_t}{\sqrt{\sum_t G_t^2}}.

With no edge, :math:`E[G_t \mid \text{the past}] \approx 0`: a martingale
difference. Days don't overlap, and what stocks shared on a day is already
inside :math:`G_t`. So T is close to N(0, 1) by the martingale central limit
theorem, with no covariance to estimate. That's the calendar-time portfolio
of Jaffe (1974), by day. The error range on c is

.. math::  \pm 1.96\, \frac{\sqrt{\sum_t G_t^2}}{\sqrt{\sum u_i^2 \sum z_i^2}}
           = \pm 1.96\,|c / T|.

5. When it's read
-----------------
Looking every week at 1.96 finds an edge that isn't there more than one time
in five. So a verdict is given at ``READS`` only: the first 125 ideas an
author has resolved, then the first 250, each at O'Brien and Fleming's
(1979) bound :math:`1.977\sqrt{2/k}`, k = 1, 2. Together they're wrong about
5% of the time. A verdict at the first read stands. After the second there
are no more: the numbers go on, and another verdict would need its own plan.

6. The whole forecast
---------------------
The desk's quantile score (``models/scoring.py``) over each idea's usual
move, against the yardstick's:

.. math::  \text{skill} = 1 - \frac{\sum_i S_i / s_i}{\sum_i S^0_i / s_i}.

It has no verdict. It mixes the lean with the width, and the width is the
louder part: a perfectly stated edge of c = 0.2 is worth 2%, about what
changing the volatility window alone was worth on real stocks.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from statistics import NormalDist

import numpy as np

from quant_hub.data.desk import LEVELS
from quant_hub.data.ideas import (
    HORIZON,
    Forecast,
    Idea,
    IdeaError,
    Outcome,
    Yardstick,
    window,
)
from quant_hub.models.scoring import quantile_score

BETA_SESSIONS = 252
MOST_LEAN = 1.0
READS = ((125, 2.797), (250, 1.977))    # ideas resolved, and the bound on |T| (section 5)
FEWEST = 30                             # resolved ideas before any number is shown
RANGE_Z = NormalDist().inv_cdf(0.975)
_Z = np.array([NormalDist().inv_cdf(tau) for tau in LEVELS])


# ------------------------------------------------------------ 1, 2: one idea
def yardstick(stock: Sequence[float], market: Sequence[float], through: date) -> Yardstick:
    """Sections 1 and 2, from ``BETA_SESSIONS`` + 1 adjusted closes of each,
    on the same sessions, the last on ``through``."""
    p, q = np.asarray(stock, dtype=float), np.asarray(market, dtype=float)
    if p.shape != (BETA_SESSIONS + 1,) or q.shape != p.shape:
        raise IdeaError(f"a beta needs {BETA_SESSIONS + 1} closes of each, not {len(p)} and "
                        f"{len(q)}")
    if not (np.isfinite(p).all() and np.isfinite(q).all() and (p > 0).all() and (q > 0).all()):
        raise IdeaError("a beta needs finite closes above zero")
    r, m = p[1:] / p[:-1] - 1.0, q[1:] / q[:-1] - 1.0
    dm = m - m.mean()
    spread = float(dm @ dm)
    if not spread > 0:
        raise IdeaError("the market's closes don't move")
    beta = float(dm @ r) / spread
    left = r - r.mean() - beta * dm
    sigma = math.sqrt(float(left @ left) / (BETA_SESSIONS - 2))
    if not sigma > 1e-9:
        raise IdeaError("the stock only follows the market: nothing of its own to forecast")
    s = sigma * math.sqrt(HORIZON)
    return Yardstick(beta, sigma / math.sqrt(spread), s, no_edge(s), through)


def no_edge(usual: float) -> tuple[float, ...]:
    """The no-edge quantiles for a usual move ``usual`` (section 2)."""
    return tuple(float(x) for x in np.expm1(_Z * usual - usual * usual / 2.0))


def daily_gains(closes: Sequence[float], market: Sequence[float], beta: float) -> np.ndarray:
    """:math:`g_t` on each session after the first (section 4)."""
    p, q = np.asarray(closes, dtype=float), np.asarray(market, dtype=float)
    if len(p) != len(q) or len(p) < 2:
        raise ValueError(f"{len(p)} closes of the stock and {len(q)} of the market")
    return np.diff(p / p[0]) - beta * np.diff(q / q[0])


def result(closes: Sequence[float], market: Sequence[float], beta: float) -> float:
    """y (section 1)."""
    return float((closes[-1] / closes[0] - 1.0) - beta * (market[-1] / market[0] - 1.0))


def lean(quantiles: Sequence[float], yard: Yardstick) -> float:
    """u (section 3)."""
    middle = LEVELS.index(0.5)
    return float(np.clip((quantiles[middle] - yard.quantiles[middle]) / yard.usual,
                         -MOST_LEAN, MOST_LEAN))


# ------------------------------------------------------------ 3, 4: many
@dataclass(frozen=True)
class Leaned:
    """One resolved idea as the record counts it: a lean and what followed."""

    lean: float
    usual: float
    days: np.ndarray                   # each session after the start, as ordinals
    gains: np.ndarray                  # g on those days


def leaned(idea: Idea, outcome: Outcome, u: float) -> Leaned:
    gains = daily_gains(outcome.closes, outcome.market, idea.yardstick.beta)
    days = np.array([d.toordinal() for d in window(idea.start, idea.end)[1:len(gains) + 1]])
    return Leaned(u, idea.yardstick.usual, days, gains)


@dataclass(frozen=True)
class Lean:
    """The main number over ``n`` ideas (sections 3 and 4). ``c``, ``give``
    and ``t`` are None when nobody leaned, or nothing moved."""

    n: int
    c: float | None                    # the correlation from zero
    give: float | None                 # c is give or take this, 95%
    t: float | None                    # T


def lean_record(rows: Sequence[Leaned]) -> Lean:
    if not rows:
        return Lean(0, None, None, None)
    u = np.array([r.lean for r in rows])
    z = np.array([r.gains.sum() / r.usual for r in rows])
    size = math.sqrt(float(u @ u) * float(z @ z))
    days = np.concatenate([r.days for r in rows])
    gains = np.concatenate([r.lean / r.usual * r.gains for r in rows])
    daily = np.bincount(days - days.min(), weights=gains)
    spread = math.sqrt(float(daily @ daily))
    if not size > 0 or not spread > 0:
        return Lean(len(rows), None, None, None)
    total = float(u @ z)
    return Lean(len(rows), total / size, RANGE_Z * spread / size, total / spread)


@dataclass(frozen=True)
class Verdict:
    """What a planned read found (section 5)."""

    at: int                            # ideas resolved
    t: float | None
    bound: float

    @property
    def found(self) -> bool:
        return self.t is not None and abs(self.t) > self.bound

    @property
    def says(self) -> str:
        if not self.found:
            return "can't be told from luck"
        return "better than luck" if self.t > 0 else "worse than luck"


def verdicts(rows: Sequence[Leaned]) -> tuple[Verdict, ...]:
    """The reads reached so far, on an author's ideas in the order they
    resolved. One that finds an edge is the last."""
    given = []
    for at, bound in READS:
        if len(rows) < at:
            break
        given.append(Verdict(at, lean_record(rows[:at]).t, bound))
        if given[-1].found:
            break
    return tuple(given)


# ------------------------------------------------------------ 6: the forecast
@dataclass(frozen=True)
class Whole:
    """The second number over ``n`` forecasts, and how honest the ranges were."""

    n: int
    skill: float | None
    middle: float | None               # share of results inside the 25–75% range
    wide: float | None                 # and inside 5–95%


def whole_record(rows: Sequence[tuple[Idea, Forecast, Outcome]]) -> Whole:
    if not rows:
        return Whole(0, None, None, None)
    mine = none = 0.0
    middle = wide = 0
    for idea, forecast, outcome in rows:
        y, s = outcome.result, idea.yardstick.usual
        mine += quantile_score(forecast.quantiles, y) / s
        none += quantile_score(idea.yardstick.quantiles, y) / s
        q = forecast.quantiles
        middle += q[1] <= y <= q[3]
        wide += q[0] <= y <= q[4]
    n = len(rows)
    return Whole(n, 1.0 - mine / none if none > 0 else None, middle / n, wide / n)
