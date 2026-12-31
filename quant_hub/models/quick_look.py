r"""How much of a stock's movement is its own, and how surely (D207).

The design, and what was measured, is ``docs/quick-look-design.md``. The idea
record (``models/ideas.py``) scores what's left of a stock's return after
:math:`\beta` times SPY's. This says how much that is of all the stock does,
over the same ``BETA_SESSIONS`` = 252 daily simple returns.

1. The own share
----------------
Least squares, :math:`r_t = a + \beta m_t + e_t`, splits the stock's variance
into the market's part and its own. With :math:`\rho` the correlation of
:math:`r` and :math:`m`,

.. math::  w = \frac{\sum e_t^2}{\sum (r_t - \bar r)^2} = 1 - \rho^2.

The slope's error is :math:`\mathrm{se}(\beta)^2 =
\frac{\sum e_t^2 / (n-2)}{\sum (m_t - \bar m)^2}`, so :math:`t_\beta^2 =
(n-2)\,\rho^2/(1-\rho^2)` and

.. math::  w = \frac{n-2}{t_\beta^2 + n - 2}.

So w follows from the β and the error the yardstick already gives, and on the
same closes the two can't disagree (a test holds them together). It's usually
large: Roll (1988) explained about a fifth of large stocks' daily moves by the
market and the industry together.

2. How surely
-------------
Let :math:`u_t` and :math:`v_t` be the market's and the stock's returns, each
less its average and over its standard deviation. :math:`\rho =
S_{rm}/\sqrt{S_{rr} S_{mm}}`, so to first order a day moves it by its own
:math:`u_t v_t` in the numerator, less half of :math:`\rho` times what it adds
to each variance:

.. math::  \psi_t = u_t v_t - \tfrac{\rho}{2}\,(u_t^2 + v_t^2), \qquad
           \hat\rho - \rho \approx \frac1n \sum_t \psi_t.

:math:`\sum_t \psi_t = 0` at the estimate. Nothing here assumes bell-shaped
days. Busy days come in runs, which ties neighbouring :math:`\psi` together,
so the error is Newey and West's (1987), with their plug-in L = 4 lags at
n = 252:

.. math::  \mathrm{se}(\rho) = \frac1n \sqrt{\sum_t \psi_t^2
           + 2 \sum_{k=1}^{L} \Bigl(1 - \frac{k}{L+1}\Bigr)
             \sum_{t>k} \psi_t \psi_{t-k}}.

The range is taken on :math:`z = \operatorname{artanh}\rho`, where it can't
leave (−1, 1). Since :math:`dz/d\rho = 1/(1-\rho^2)`,

.. math::  z \pm 1.96\, \frac{\mathrm{se}(\rho)}{1 - \rho^2},

turned back into ρ, then into w. w falls as :math:`|\rho|` grows, so the ends
swap; and if the range of ρ takes in 0, the top of w's is 1.

**Why not on w itself:** its error is :math:`2|\rho|\,\mathrm{se}(\rho)`,
which vanishes with ρ. For a stock that ignores the market, a range built on w
collapsed or blew up (0.9% to 100% in one simulated year).

**Coverage** of the 95% range, 6,000 simulated years each: fat-tailed days 92
to 96%, busy spells 93 to 98%, quarterly results 90 to 95%. It describes the
year's share, not the next year's.

3. Against a limit
------------------
A share over the limit is "above" only if the whole range is, and "below" only
if the whole range is. Otherwise it's too close to say: near the limit, a bare
number lands on the wrong side up to a third of the time.

4. A few days, or a bid
-----------------------
The biggest :math:`e_t^2` over their sum say whether a few days made the year:
the top five are 14% of it for bell-shaped days, about 44% with four results
days among them. Two signs that a year of returns no longer describes the
stock, each of which a takeover bid leaves:

- **a jump:** one day is over half of the sum (``JUMP``);
- **gone quiet:** the last ``RECENT`` = 63 days' own standard deviation is
  under half of the year's (``QUIET``).

And closes that often don't change (``UNCHANGED``) are of a stock that hardly
trades. Its price follows the market late, which reads as movement of its own.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from quant_hub.models.ideas import BETA_SESSIONS, RANGE_Z
from quant_hub.models.regression import newey_west_lags

BIGGEST = 5                             # days named
RECENT = 63
JUMP = 0.5                              # of the year's own squared moves, in one day
QUIET = 0.5                             # of the year's own standard deviation
UNCHANGED = 0.1                         # of the year's days
ABOVE, BELOW, CLOSE = "above", "below", "too close to say"


@dataclass(frozen=True)
class OwnShare:
    """Sections 1, 2 and 4, as fractions."""

    share: float
    low: float
    high: float
    biggest: tuple[int, ...]            # the biggest own days, largest first, from 0 = first return
    biggest_share: float                # those days' part of the own squared moves
    jump: float                         # the single biggest day's part
    recent: float                       # the last RECENT days' own deviation over the year's
    unchanged: int                      # days the close didn't change

    @property
    def jumped(self) -> bool:
        return self.jump > JUMP

    @property
    def quiet(self) -> bool:
        return self.recent < QUIET

    @property
    def stale(self) -> bool:
        return self.unchanged >= UNCHANGED * BETA_SESSIONS


def own_share(stock: Sequence[float], market: Sequence[float]) -> OwnShare:
    """From ``BETA_SESSIONS`` + 1 adjusted closes of each on the same sessions,
    as ``models.ideas.yardstick`` takes them. Raises ``ValueError`` when
    either doesn't move, or the stock only follows the market."""
    p, q = np.asarray(stock, dtype=float), np.asarray(market, dtype=float)
    if p.shape != (BETA_SESSIONS + 1,) or q.shape != p.shape:
        raise ValueError(f"{BETA_SESSIONS + 1} closes of each are needed, not {len(p)} and "
                         f"{len(q)}")
    if not (np.isfinite(p).all() and np.isfinite(q).all() and (p > 0).all() and (q > 0).all()):
        raise ValueError("the closes must be finite and above zero")
    r, m = p[1:] / p[:-1] - 1.0, q[1:] / q[:-1] - 1.0
    if not (r.std() > 1e-9 and m.std() > 1e-9):
        raise ValueError("the closes don't move")
    u, v = (m - m.mean()) / m.std(), (r - r.mean()) / r.std()
    rho = float(u @ v) / len(r)
    if not 1.0 - rho * rho > 1e-9:
        raise ValueError("the stock only follows the market: it has no movement of its own")
    low, high = _range(rho, _error(rho, u, v))
    own = (v - rho * u) ** 2                             # e² in units of the stock's variance
    order = np.argsort(own)[::-1]
    whole = float(own.sum())
    return OwnShare(
        1.0 - rho * rho, low, high, tuple(int(i) for i in order[:BIGGEST]),
        float(own[order[:BIGGEST]].sum()) / whole, float(own[order[0]]) / whole,
        math.sqrt(float(own[-RECENT:].mean()) / float(own.mean())),
        int(np.count_nonzero(p[1:] == p[:-1])))


def _error(rho: float, u: np.ndarray, v: np.ndarray) -> float:
    """:math:`\\mathrm{se}(\\rho)` (section 2)."""
    psi = u * v - rho / 2.0 * (u * u + v * v)
    lags = newey_west_lags(len(psi))
    total = float(psi @ psi) + 2.0 * sum(
        (1.0 - k / (lags + 1)) * float(psi[k:] @ psi[:-k]) for k in range(1, lags + 1))
    return math.sqrt(max(total, 0.0)) / len(psi)


def _range(rho: float, error: float) -> tuple[float, float]:
    """The 95% range of w (section 2)."""
    z, half = math.atanh(rho), RANGE_Z * error / (1.0 - rho * rho)
    a, b = math.tanh(z - half), math.tanh(z + half)
    far, near = max(a * a, b * b), min(a * a, b * b)
    return 1.0 - far, 1.0 if a <= 0.0 <= b else 1.0 - near


def against(own: OwnShare, limit: float) -> str:
    """``ABOVE``, ``BELOW`` or ``CLOSE`` (section 3)."""
    if not 0.0 < limit < 1.0:
        raise ValueError("a limit on the own share is between 0 and 1, like 0.4")
    return ABOVE if own.low > limit else BELOW if own.high < limit else CLOSE
