r"""The move the options price for a results release (ER, D164).

ERa of ``docs/godel-er-design.md`` (approved as D164). The derivation was
written and reviewed before the code; its numbers are the design's
section 3. Dubinsky, Johannes, Kaeck and Seeger (2019) is the paper.

1. The model
------------
Count time in NYSE sessions (``data/earnings.py``, section 1):
:math:`N(T)` from the snapshot :math:`t_0` to the close of day :math:`T`.
The release reacts in session :math:`R`. Under the pricing measure,

.. math::  \ln\frac{S_T}{F_T} = -\tfrac12\left(v\,N(T) + s^2\,\mathbf 1[T \ge R]\right)
           + \sqrt v \sum_{d \le N(T)} \varepsilon_d + \mathbf 1[T \ge R]\,s\,\eta,
           \qquad \varepsilon_d, \eta \sim N(0, 1)\ \text{i.i.d.}

:math:`v` is an ordinary session's variance, the same in every session up
to the second expiry. :math:`s^2` is the release's own variance: what its
session carries beyond an ordinary one. The first term is the compensator,
so :math:`E[S_T] = F_T`, the forward from parity (``models/carry.py``).
This is the paper's eq. (2) in business time. A sum of independent
normals is normal, so :math:`S_T` is lognormal, and every strike is priced
by Black's formula at the total variance

.. math::  w(T) = v\,N(T) + s^2\,\mathbf 1[T \ge R].

2. The estimator
----------------
Two expiries after the release, :math:`T_1 < T_2` with :math:`T_j \ge R`
(``data.earnings.choose_expiries``), give

.. math::  \hat v = \frac{w_2 - w_1}{N_2 - N_1}, \qquad
           \hat s^2 = w_1 - \hat v N_1 = \frac{N_2 w_1 - N_1 w_2}{N_2 - N_1}.

With :math:`w_j = \sigma_j^2 T_j` and :math:`N_j` replaced by :math:`T_j`,
the second is the paper's eq. (4). **The priced move** is the reacting
session's whole variance, the release plus one ordinary session, as one
standard deviation of its log return (decision 3):

.. math::  \hat\sigma_R^2 = \hat s^2 + \hat v
           = \frac{(N_2 - 1)\,w_1 - (N_1 - 1)\,w_2}{N_2 - N_1}.

The reaction is measured close to close, so it carries the same ordinary
session; the paper compares the same pair (implied 8.22% against realized
7.42%). Under the model :math:`E[r^2] = \hat\sigma_R^2`, whatever the
jump's shape.

**The clock** enters only the split. An option's price fixes
:math:`w = \sigma^2 T` on whatever clock it was inverted with, so
:math:`w_j` is the chain's own. Counting calendar days instead of sessions
would add :math:`v\,(N_1 - (N_2 - N_1)\,C_1/(C_2 - C_1))` to
:math:`\hat s^2` (:math:`C_j` calendar days): up to 14% of a 5% release
at 25% vol on ordinary calendars (decision 2).

3. Each expiry's total variance: two readings
---------------------------------------------
**Model-free** (it leads, D164's decision 1 and D167). ``quote_sum``'s
sum of out-of-the-money quotes (VARIANCE I1, section 3), with its wings
filled (below), reads

.. math::  w^{MF} = -2E\!\left[\ln\frac{S_T}{F}\right]
           = E\!\left[\textstyle\int\sigma^2\right] + 2E\left[e^J - 1 - J\right],

and :math:`2(e^J - 1 - J) = J^2 + J^3/3 + \dots`. It adds over time for
any jump distribution, which is all the estimator assumes, so
:math:`\hat s^2_{MF}` estimates :math:`2E[e^J - 1 - J]` whatever the
jump's shape.

**The wings, filled** (D167). The sum covers only the strikes quoted with a
bid, and real bids stop at the tick: on MSFT's and AAPL's chains, at
:math:`z` of 1.4 to 2.8 below the forward (D167). Past the sum's last
strips the smile is held flat at the outermost strikes' implied total
variances, :math:`w_{lo}` (the lowest strike's put) and :math:`w_{hi}`
(the highest's call). That is Jiang and Tian's (2005) flat extrapolation.
Each wing's part of the log contract then has a closed form. In the
smile's units (VARIANCE I1, section 2), with the edges where the sum's end
strips stop,

.. math::  a = \ln\frac{K_{min} - \Delta K_{min}/2}{F}, \qquad
           b = \ln\frac{K_{max} + \Delta K_{max}/2}{F},

and :math:`X = \ln(S_T/F) \sim N(-w/2, w)` under each wing's lognormal,

.. math::  2\int_{-\infty}^{a} e^{-k} p(k, w_{lo})\,dk
           = 2E\left[\mathbf 1\{X < a\}\left(a - X + e^{X - a} - 1\right)\right]
           = 2\left[s\left(\alpha\Phi(\alpha) + \varphi(\alpha)\right)
             + e^{-a}\Phi(\alpha - s) - \Phi(\alpha)\right],

.. math::  2\int_{b}^{\infty} e^{-k} c(k, w_{hi})\,dk
           = 2E\left[\mathbf 1\{X > b\}\left(e^{X - b} - 1 - (X - b)\right)\right]
           = 2\left[e^{-b}\Phi(s - \beta) - \Phi(-\beta)
             - s\left(\varphi(\beta) - \beta\Phi(-\beta)\right)\right],

with :math:`s = \sqrt w`, :math:`\alpha = (a + w/2)/s` and
:math:`\beta = (b + w/2)/s` (each edge's :math:`z`). The steps:
:math:`(K - S)^+/K^2` integrates over :math:`K` to the bracket, and
:math:`E[e^X\mathbf 1\{X < a\}] = \Phi(\alpha - s)` since :math:`E[e^X] = 1`.
**Checks:** from :math:`a = b = 0` the two sum to :math:`w`, the whole log
contract; each matches the integral numerically.

**What it costs:** a flat smile is filled exactly. A skew that keeps
steepening past the last quote is filled short, and one that flattens is
filled long. So the **fill's share** of each expiry's variance is shown
beside the number: a large share means the estimate leans on the
extrapolation. The band adds the fill at the outermost strikes' bid and ask
implied variances to the sums at bids and asks. ``wings`` reports how far
the summed strikes reach, each in its own :math:`z = -d_2`.

**At the money** (the paper's; shown beside it, and leading only when the
quotes can't make a sum at both expiries). At each strike the call's and put's implied total
variances at their mids are averaged (either alone if only one is
quoted). Then the total variance is interpolated linearly in
:math:`k = \ln(K/F)` to :math:`k = 0` between the strikes that bracket
the forward. At :math:`K = F` the call fixes it:
:math:`C/(DF) = 2\Phi(\sqrt{w}/2) - 1`. That is the variance a lognormal
would need to give the at-the-money price. It's right only when the move
to expiry is lognormal. On the design's synthetic chains it overstates a
two-way move's variance by 30–50%, and understates a fat-tailed one's by
about 25%. The model-free reading is within 0.3% in each case.

Their gap names the shape, when the two readings' bands from the quotes
don't overlap: at the money above, the options price a move either way
more than a bell curve would; below, small moves are likelier, with a fat
tail. Overlapping bands say nothing either way.

SVI's fitted smiles aren't used. Raw SVI is convex in :math:`k`, and a
smile before a release can be concave near the money.

4. The straddle
---------------
For European options at :math:`K = F`, :math:`C = P` and

.. math::  \frac{C(F) + P(F)}{DF} = E\left|\frac{S_{T_1}}{F} - 1\right|,

with no model. It's read from the mids at the strikes bracketing
:math:`F`, each completed by parity, and interpolated linearly in strike.
Convexity makes that an overstatement, small within a percent of
:math:`F`. By Jensen, :math:`E|X_R + X_O| \ge E|X_R|` for the other
sessions' independent :math:`X_O`, so it bounds the release's expected
absolute move from above, not its standard deviation. It is one-to-one
with :math:`w_1^{ATM}`, so against the at-the-money estimator it only
restates :math:`\hat v \ge 0`. In the lognormal world it's
``lognormal_absolute_move(w_1)``, :math:`2(2\Phi(\sqrt{w}/2) - 1)`.

5. Assumptions, and when it fails
---------------------------------
- **One release before** :math:`T_2`, and no other jump priced.
- **Ordinary variance flat to** :math:`T_2`. A slope costs
  :math:`(v_{0,1} - v_{1,2})N_1`: ±5–8% of a 5% release's variance at 3–5
  sessions for 2 vol points; about a third at a month. Hence the first
  expiries after the release.
- **European quotes,** read through each expiry's parity carry, as
  everywhere in Quant Hub (C1b).
- :math:`\hat v < 0` **(** :math:`w_2 < w_1` **):** the calendar check
  fails. It's shown only if :math:`\hat v \ge 0` is reachable inside the
  quotes' band, and then it's marked so (``SPREAD``). Otherwise nothing is
  shown (``CALENDAR``).
- :math:`\hat s^2 < 0` **:** the paper's error dates. If the release
  really comes after :math:`T_1`, then
  :math:`\hat s^2 = -N_1 s^2/(N_2 - N_1)`. Not shown; the note asks
  whether the date is right (``NO_RELEASE``).

**The band.** Each reading has a low and a high total variance per
expiry (bid and ask). :math:`\hat\sigma_R^2` and :math:`\hat s^2` are
linear in :math:`(w_1, w_2)`, so their bands are the extremes over the
four corners.

Units
-----
Total variances of log returns, unannualized. ``dte`` is calendar days as
the chain stores it; :math:`N` is sessions. :math:`\hat v` annualized is
:math:`252\,\hat v`, as ``ordinary_vol`` shows it.

Validation (``tests/test_earnings_move.py``)
--------------------------------------------
1. A lognormal world recovers :math:`s^2` and :math:`v`, both readings.
2. Two-way and fat-tailed worlds: model-free within 0.5% of
   :math:`2E[e^J - 1 - J]`; at the money off with the design's signs.
3. The clock: sessions exact, calendar days off by the formula above.
4. The failures, each with its status and note.
5. The band contains the mid and the truth.
6. The straddle identity, against Monte Carlo in the mixtures.
7. The slope's cost.
8–9. Simulated releases: Monte Carlo prices match, and the reactions'
   mean square covers :math:`\hat\sigma_R^2`.
10. The wings: the closed forms against the integral and the :math:`w`
    identity; quotes stopping at :math:`z` of 1.4 to 2.8 below, filled
    back to the truth on a flat smile and close to it on the others.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from statistics import NormalDist

import numpy as np

from quant_hub.data.earnings import (
    MIN_GAP_SESSIONS,
    NEW_YORK,
    choose_expiries,
    expiry_day,
    sessions,
)
from quant_hub.data.options import OptionChain, OptionQuote
from quant_hub.models.black_scholes import implied_volatility
from quant_hub.models.implied_variance import QuoteSum, quote_sum

DAYS_PER_YEAR = 365.0
"""Calendar days per year, as the chain's ``dte`` counts them."""

SESSIONS_PER_YEAR = 252
"""Sessions per year, to show an ordinary session's variance as a vol."""

MODEL_FREE, AT_THE_MONEY = "model-free", "at the money"
PRICED, SPREAD, CALENDAR, NO_RELEASE, NO_EXPIRIES, NO_READING = (
    "priced", "inside the quotes' spread", "calendar", "no release", "no expiries", "no reading")
SHOWN = frozenset({PRICED, SPREAD})

CALENDAR_NOTE = ("The two expiries' quotes put less variance in the later one, so they can't "
                 "separate the release from the ordinary days. Nothing is shown.")
SPREAD_NOTE = ("At the mid prices the later expiry carries less variance; inside the quotes' "
               "spread it needn't. Read it loosely.")
NO_SUM_NOTE = ("The quotes can't make a model-free sum at both expiries, so the at-the-money "
               "reading leads.")

_PHI = NormalDist()


def snapshot_time(as_of: datetime) -> datetime:
    """A stored snapshot's moment in New York. The chain store stamps local
    time without a zone (``storage/chain_store.py``), as the collector reads
    it."""
    return (as_of if as_of.tzinfo else as_of.astimezone()).astimezone(NEW_YORK)


def put_wing(edge: float, total: float) -> float:
    r""":math:`2\int_{-\infty}^{a} e^{-k} p(k, w)\,dk`: a flat smile's part of
    the log contract below log-strike ``edge`` (module docstring, 3)."""
    if not (math.isfinite(edge) and math.isfinite(total) and total > 0):
        raise ValueError("the edge must be finite and the total variance positive")
    s = math.sqrt(total)
    alpha = (edge + total / 2.0) / s
    return 2.0 * (s * (alpha * _PHI.cdf(alpha) + _PHI.pdf(alpha))
                  + math.exp(-edge) * _PHI.cdf(alpha - s) - _PHI.cdf(alpha))


def call_wing(edge: float, total: float) -> float:
    r""":math:`2\int_{b}^{\infty} e^{-k} c(k, w)\,dk`: a flat smile's part of
    the log contract above log-strike ``edge`` (module docstring, 3)."""
    if not (math.isfinite(edge) and math.isfinite(total) and total > 0):
        raise ValueError("the edge must be finite and the total variance positive")
    s = math.sqrt(total)
    beta = (edge + total / 2.0) / s
    return 2.0 * (math.exp(-edge) * _PHI.cdf(s - beta) - _PHI.cdf(-beta)
                  - s * (_PHI.pdf(beta) - beta * _PHI.cdf(-beta)))


def lognormal_absolute_move(total: float) -> float:
    r""":math:`E|S/F - 1|` for a lognormal of total variance ``total``:
    :math:`2(2\Phi(\sqrt w/2) - 1)` (module docstring, 4)."""
    if not (math.isfinite(total) and total >= 0):
        raise ValueError("total variance must be finite and non-negative")
    return 2.0 * (2.0 * _PHI.cdf(math.sqrt(total) / 2.0) - 1.0)


# --------------------------------------------------------- 3. one expiry

@dataclass(frozen=True)
class Reading:
    """One expiry's total variance by one method: ``low`` and ``high`` from
    the bids and asks (None where a price can't be inverted)."""

    mid: float
    low: float | None
    high: float | None

    @property
    def band(self) -> tuple[float, float] | None:
        return None if self.low is None or self.high is None else (self.low, self.high)


@dataclass(frozen=True)
class ExpiryReading:
    """One expiry: its day, its sessions from the snapshot, and its readings."""

    dte: float
    expiry: date
    sessions: float
    forward: float
    discount: float
    model_free: Reading | None
    at_the_money: Reading | None
    straddle: float | None
    """:math:`E|S_T/F - 1|` from the straddle at the forward (module docstring, 4)."""
    wings: tuple[float, float] | None
    """How far the model-free sum's outermost strikes reach: (below, above),
    each as :math:`|z|` in that strike's own standard deviations (module
    docstring, 3). None if either can't be inverted."""
    quoted: float | None = None
    """The quote sum's mid alone, before the wings are filled."""
    fill: float | None = None
    """The wings' fill at the mids (module docstring, 3)."""

    @property
    def fill_share(self) -> float | None:
        """The fill's share of the model-free total variance."""
        if self.fill is None or self.model_free is None or not self.model_free.mid > 0:
            return None
        return self.fill / self.model_free.mid

    def reading(self, method: str) -> Reading | None:
        return self.model_free if method == MODEL_FREE else self.at_the_money


def _quotes(chain: OptionChain, dte: float) -> dict[tuple[str, float], OptionQuote]:
    return {(q.option_type, q.strike): q for q in chain.quotes if q.dte == dte}


def _total(chain: OptionChain, quote: OptionQuote, price: float) -> float | None:
    """The total implied variance at ``price``, or None if it can't be inverted."""
    try:
        with np.errstate(over="ignore", divide="ignore", invalid="ignore"):
            # A far wing's vega underflows; the search then bisects (black_scholes).
            sigma = implied_volatility(price, chain.spot, quote.strike, quote.dte,
                                       chain.rate_at(quote.dte), quote.option_type,
                                       chain.dividend_yield_at(quote.dte))
    except (ValueError, RuntimeError):
        return None
    return sigma**2 * quote.dte / DAYS_PER_YEAR


def _strike_total(chain: OptionChain, quotes: dict, strike: float) -> tuple[float, ...] | None:
    """The call's and put's implied total variances at one strike, averaged,
    at (bid, mid, ask); NaN where one can't be inverted. None without a
    two-sided quote whose mid inverts."""
    rows = []
    for kind in ("call", "put"):
        q = quotes.get((kind, strike))
        if q is None or not q.bid > 0:
            continue
        mid = _total(chain, q, q.mid)
        if mid is None:
            continue
        rows.append((_total(chain, q, q.bid), mid, _total(chain, q, q.ask)))
    if not rows:
        return None
    return tuple(math.nan if any(r[i] is None for r in rows) else sum(r[i] for r in rows) / len(rows)
                 for i in range(3))


def _nearest(chain: OptionChain, quotes: dict, strikes: Sequence[float]):
    """The first of ``strikes`` (walking out from the forward) with a reading."""
    for strike in strikes:
        found = _strike_total(chain, quotes, strike)
        if found is not None:
            return strike, found
    return None


def _at_the_money(chain: OptionChain, dte: float, forward: float) -> Reading | None:
    """Module docstring, 3: interpolated in :math:`k` between the nearest
    strikes on each side of the forward that have a reading."""
    quotes = _quotes(chain, dte)
    strikes = sorted({k for _, k in quotes})
    below = _nearest(chain, quotes, [k for k in reversed(strikes) if k <= forward])
    above = _nearest(chain, quotes, [k for k in strikes if k >= forward])
    if below is None or above is None:
        return None
    (low_k, low), (high_k, high) = below, above
    if low_k == high_k:
        values = low
    else:
        a, b = math.log(low_k / forward), math.log(high_k / forward)
        weight = (0.0 - a) / (b - a)
        values = tuple(low[i] + weight * (high[i] - low[i]) for i in range(3))
    bid, mid, ask = (None if math.isnan(x) else x for x in values)
    return None if mid is None else Reading(mid, bid, ask)


def _bracket(strikes: Sequence[float], forward: float) -> tuple[float, float] | None:
    below = [k for k in strikes if k <= forward]
    above = [k for k in strikes if k >= forward]
    if not below or not above:
        return None
    return max(below), min(above)


def _edge_totals(chain: OptionChain, quotes: dict, strike: float,
                 kinds: Sequence[str]) -> tuple[float, float, float] | None:
    """An outermost strike's implied total variance at its bid, mid and ask,
    from the first of ``kinds`` quoted with a bid; a bid or ask that won't
    invert takes the mid's."""
    for kind in kinds:
        q = quotes.get((kind, strike))
        if q is None or not q.bid > 0:
            continue
        mid = _total(chain, q, q.mid)
        if mid is None or not mid > 0:
            continue
        bid, ask = _total(chain, q, q.bid), _total(chain, q, q.ask)
        return (bid if bid and bid > 0 else mid, mid, ask if ask and ask > 0 else mid)
    return None


def _fill(chain: OptionChain, dte: float, summed: QuoteSum, forward: float
          ) -> tuple[float, float, float] | None:
    """The wings' fill at bids, mids and asks (module docstring, 3), or None
    if an outermost strike's price won't invert."""
    strikes = summed.strikes
    quotes = _quotes(chain, dte)
    low = _edge_totals(chain, quotes, float(strikes[0]), ("put", "call"))
    high = _edge_totals(chain, quotes, float(strikes[-1]), ("call", "put"))
    if low is None or high is None:
        return None
    low_edge = float(strikes[0] - (strikes[1] - strikes[0]) / 2.0)
    high_edge = float(strikes[-1] + (strikes[-1] - strikes[-2]) / 2.0)
    b = math.log(high_edge / forward)
    out = []
    for w_low, w_high in zip(low, high):
        below = put_wing(math.log(low_edge / forward), w_low) if low_edge > 0 else 0.0
        out.append(below + call_wing(b, w_high))
    return out[0], out[1], out[2]


def _reach(chain: OptionChain, quotes: dict, strike: float, kind: str,
           forward: float) -> float | None:
    """:math:`z = k/\\sqrt{w(K)} + \\sqrt{w(K)}/2` at an outermost summed strike
    (module docstring, 3), or None if its mid doesn't invert."""
    q = quotes.get((kind, strike))
    total = None if q is None else _total(chain, q, q.mid)
    if total is None or not total > 0:
        return None
    sd = math.sqrt(total)
    return math.log(strike / forward) / sd + sd / 2


def _straddle(chain: OptionChain, dte: float, forward: float, discount: float) -> float | None:
    """The straddle's mid at the forward over :math:`DF`, each strike's
    missing side filled by parity, :math:`C - P = D(F - K)`."""
    quotes = _quotes(chain, dte)
    straddles: dict[float, float] = {}
    for strike in {k for _, k in quotes}:
        call, put = quotes.get(("call", strike)), quotes.get(("put", strike))
        parity = discount * (forward - strike)
        if call is not None and put is not None and call.bid > 0 and put.bid > 0:
            straddles[strike] = call.mid + put.mid
        elif put is not None and put.bid > 0:
            straddles[strike] = 2.0 * put.mid + parity
        elif call is not None and call.bid > 0:
            straddles[strike] = 2.0 * call.mid - parity
    pair = _bracket(list(straddles), forward)
    if pair is None:
        return None
    low_k, high_k = pair
    value = straddles[low_k] if low_k == high_k else (
        straddles[low_k] + (forward - low_k) / (high_k - low_k)
        * (straddles[high_k] - straddles[low_k]))
    return value / (discount * forward)


def read_expiry(chain: OptionChain, dte: float, at: datetime) -> ExpiryReading:
    """Both readings of one expiry, and its straddle (module docstring, 3–4)."""
    if dte not in chain.expiries:
        raise ValueError(f"no quotes at {dte} days")
    forward, discount = chain.forward(dte), chain.discount(dte)
    summed: QuoteSum | None = quote_sum(chain, dte)
    model_free = fill = None
    if summed is not None:
        filled = _fill(chain, dte, summed, forward)
        if filled is not None:
            fill = filled[1]
            model_free = Reading(summed.mid + filled[1], summed.bid + filled[0],
                                 summed.ask + filled[2])
        else:                                   # an edge that won't invert: unfilled
            model_free = Reading(summed.mid, summed.bid, summed.ask)
    atm = _at_the_money(chain, dte, forward)
    wings = None
    if summed is not None:
        quotes = _quotes(chain, dte)
        low = _reach(chain, quotes, float(summed.strikes.min()), "put", forward)
        high = _reach(chain, quotes, float(summed.strikes.max()), "call", forward)
        if low is not None and high is not None:
            wings = (-low, high)
    day = expiry_day(at, dte)
    return ExpiryReading(dte=dte, expiry=day, sessions=sessions(at, day), forward=forward,
                         discount=discount, model_free=model_free, at_the_money=atm,
                         straddle=_straddle(chain, dte, forward, discount), wings=wings,
                         quoted=summed.mid if summed is not None else None, fill=fill)


# ------------------------------------------------------- 2. the estimator

@dataclass(frozen=True)
class Split:
    """:math:`\\hat s^2`, :math:`\\hat v` and :math:`\\hat\\sigma_R^2` (module docstring, 2)."""

    release: float
    ordinary: float

    @property
    def day(self) -> float:
        """:math:`\\hat\\sigma_R^2 = \\hat s^2 + \\hat v`."""
        return self.release + self.ordinary


def split(w1: float, w2: float, n1: float, n2: float) -> Split:
    """The term-structure estimator: two expiries' total variances and
    their sessions from the snapshot."""
    for value in (w1, w2, n1, n2):
        if not math.isfinite(value):
            raise ValueError("inputs must be finite")
    if not 0 < n1 < n2:
        raise ValueError(f"need 0 < N1 < N2, got {n1} and {n2}")
    ordinary = (w2 - w1) / (n2 - n1)
    return Split(release=w1 - ordinary * n1, ordinary=ordinary)


def _corners(low1, high1, low2, high2, n1, n2) -> list[Split] | None:
    if None in (low1, high1, low2, high2):
        return None
    return [split(a, b, n1, n2) for a in (low1, high1) for b in (low2, high2)]


# -------------------------------------------------------- the priced move

@dataclass(frozen=True)
class PricedMove:
    """What the options price for a release's reacting session."""

    status: str
    note: str = ""
    method: str | None = None
    first: ExpiryReading | None = None
    second: ExpiryReading | None = None
    estimate: Split | None = None
    day_band: tuple[float, float] | None = None
    release_band: tuple[float, float] | None = None
    other: Split | None = None
    """The other reading's split, when both expiries have it."""
    other_band: tuple[float, float] | None = None
    """The other reading's :math:`\\hat s^2` band from the quotes."""

    @property
    def shown(self) -> bool:
        return self.status in SHOWN

    @property
    def move(self) -> float | None:
        """:math:`\\hat\\sigma_R`, one standard deviation of the reacting
        session's log return, when it's shown."""
        if not self.shown or self.estimate is None or self.estimate.day < 0:
            return None
        return math.sqrt(self.estimate.day)

    @property
    def band(self) -> tuple[float, float] | None:
        """``move``'s band from the quotes."""
        if not self.shown or self.day_band is None:
            return None
        low, high = self.day_band
        return math.sqrt(max(low, 0.0)), math.sqrt(max(high, 0.0))

    @property
    def ordinary_vol(self) -> float | None:
        """:math:`\\sqrt{252\\,\\hat v}`, the ordinary sessions as an annual vol."""
        if self.estimate is None or self.estimate.ordinary < 0:
            return None
        return math.sqrt(SESSIONS_PER_YEAR * self.estimate.ordinary)

    @property
    def other_move(self) -> float | None:
        if not self.shown or self.other is None or self.other.day < 0:
            return None
        return math.sqrt(self.other.day)

    @property
    def fill_shares(self) -> tuple[float | None, float | None] | None:
        """Each expiry's fill share, when the model-free reading leads."""
        if self.method != MODEL_FREE or self.first is None or self.second is None:
            return None
        return self.first.fill_share, self.second.fill_share

    @property
    def shape(self) -> str:
        """What the readings' gap says (module docstring, 3), when the
        model-free reading leads and both exist."""
        if self.method != MODEL_FREE or self.other is None or self.estimate is None:
            return ""
        low, high = self.release_band or (self.estimate.release,) * 2
        other_low, other_high = self.other_band or (self.other.release,) * 2
        if other_low > high:
            return ("At the money reads higher: the options price a move either way more "
                    "than a bell curve would.")
        if other_high < low:
            return ("At the money reads lower: small moves are likelier than a bell curve "
                    "has them, with a fat tail.")
        return "The two readings agree within the quotes' spread: a bell-shaped move."


def _method(first: ExpiryReading, second: ExpiryReading) -> tuple[str | None, str]:
    """Model-free whenever both expiries have a sum (D167); else at the money."""
    if first.model_free is not None and second.model_free is not None:
        return MODEL_FREE, ""
    if first.at_the_money is not None and second.at_the_money is not None:
        return AT_THE_MONEY, NO_SUM_NOTE
    return None, ""


def priced_move(chain: OptionChain, at: datetime, reaction: date,
                min_gap: int = MIN_GAP_SESSIONS) -> PricedMove:
    """The priced move for a release that reacts in session ``reaction``,
    from ``chain`` taken at ``at`` (aware; ``snapshot_time`` for a stored
    one), which must be before the release."""
    if at.tzinfo is None:
        raise ValueError("the snapshot time needs its zone")
    if reaction < at.astimezone(NEW_YORK).date():
        raise ValueError(f"the chain at {at:%Y-%m-%d} is after the session {reaction}")
    days: dict[date, float] = {}
    for dte in chain.expiries:
        days.setdefault(expiry_day(at, dte), dte)
    choice = choose_expiries(days, reaction, min_gap)
    if not choice.found:
        return PricedMove(NO_EXPIRIES, choice.note)
    first = read_expiry(chain, days[choice.first], at)
    second = read_expiry(chain, days[choice.second], at)
    method, note = _method(first, second)
    if method is None:
        return PricedMove(NO_READING, "Neither reading can be taken at both expiries.",
                          first=first, second=second)
    one, two = first.reading(method), second.reading(method)
    n1, n2 = first.sessions, second.sessions
    estimate = split(one.mid, two.mid, n1, n2)
    corners = _corners(one.low, one.high, two.low, two.high, n1, n2)
    day_band = release_band = None
    if corners is not None:
        day_band = (min(c.day for c in corners), max(c.day for c in corners))
        release_band = (min(c.release for c in corners), max(c.release for c in corners))
    other_method = AT_THE_MONEY if method == MODEL_FREE else MODEL_FREE
    o1, o2 = first.reading(other_method), second.reading(other_method)
    other = other_band = None
    if o1 is not None and o2 is not None:
        other = split(o1.mid, o2.mid, n1, n2)
        o_corners = _corners(o1.low, o1.high, o2.low, o2.high, n1, n2)
        if o_corners is not None:
            other_band = (min(c.release for c in o_corners), max(c.release for c in o_corners))
    if estimate.ordinary < 0:
        reachable = corners is not None and max(c.ordinary for c in corners) >= 0
        status, why = (SPREAD, SPREAD_NOTE) if reachable else (CALENDAR, CALENDAR_NOTE)
    elif estimate.release < 0:
        status, why = NO_RELEASE, (f"The quotes price no release before {first.expiry}: "
                                   "is the date right?")
    else:
        status, why = PRICED, ""
    return PricedMove(status, " ".join(t for t in (why, note) if t), method, first, second,
                      estimate, day_band, release_band, other, other_band)
