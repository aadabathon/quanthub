r"""Ratio analysis: two series' ratio, its causal bands, its volatility and
their rolling correlation (GR1).

**Status: approved 2026-11-30 and built (milestone GR1, D125).** The
choices settled when the plan was approved (D118) cite their decision.
What building added is in "As built", at the end.

What it answers (Godel's GR), for a security A against another, B:
- How many units of B does one unit of A buy, and how far is that from its
  recent average?
- How much does the ratio move?
- How closely do the two move together?

The spread against a fitted hedge ratio, cointegration and the half-life
are GR2's, not this module's.

Inputs and units
----------------
- **Two prices,** A (Godel's "Buy", the numerator) and B ("Sell", the
  denominator), aligned by ``data/aligned.py``. Their levels sit on their
  common calendar and nothing is filled; the levels come from a new
  ``Aligned.levels``.
  - Both legs must be prices. A ratio of a yield isn't a quantity of
    anything.
  - Both are in dollars, so the ratio's unit is "B per A".
- **The frequency** is a day, a week or a month, with
  :math:`p` = 252, 52 or 12 periods a year.
- **The window** :math:`W` is 20, 60, 120 or 250 periods. It's one window
  for the bands, the rolling volatility and the correlation, 120 by
  default (D118, decision 7).

1. The ratio and its log
------------------------
.. math::  R_t = A_t / B_t, \qquad \ell_t = \ln A_t - \ln B_t,
           \qquad \Delta\ell_t = \ln\frac{A_t}{A_{t^-}} - \ln\frac{B_t}{B_{t^-}}

- :math:`\Delta\ell_t` is A's log return less B's, which is why the page
  works in logs (D118, decision 5).
- **The ratio is drawn on a log scale,** so equal percentage moves look
  equal.
  - The chart plots :math:`\ell_t` and labels its axis and readout in
    :math:`R` itself. That's a small addition to ``gui/charts.py``.
- **Both legs are rebased** to 100 at the window's first common date,
  :math:`100\,A_t/A_{t_0}` and :math:`100\,B_t/B_{t_0}`, and drawn on one
  axis. Godel draws two y axes, which can make any two lines look alike.

2. Causal z-bands
-----------------
Over the :math:`W` levels before :math:`t`, with :math:`t` itself out of
its own window (HRH's rule):

.. math::  m_t = \frac1W \sum_{j=1}^{W} \ell_{t-j}, \qquad
           s_t^2 = \frac{1}{W-1} \sum_{j=1}^{W} (\ell_{t-j} - m_t)^2, \qquad
           z_t = \frac{\ell_t - m_t}{s_t}

- **The bands:** :math:`e^{m_t \pm s_t}` and :math:`e^{m_t \pm 2 s_t}`,
  drawn on the ratio.
- **Today:** :math:`z` now, and its rank, the share of the window's
  :math:`W` levels below :math:`\ell_t`.

**Why the bands aren't a test.** Suppose the log ratio is a random walk
with step :math:`\sigma`: no mean reversion at all. Write
:math:`x_t = \Delta\ell_t`.
- **Today's distance from the mean:**

  .. math::  \ell_t - m_t = \frac1W \sum_{j=1}^{W} (\ell_t - \ell_{t-j})
             = \sum_{i=0}^{W-1} \frac{W - i}{W}\, x_{t-i},

  so :math:`\mathrm{Var}(\ell_t - m_t) = \frac{\sigma^2}{W^2}\sum_{k=1}^{W}
  k^2 = \sigma^2 \frac{(W+1)(2W+1)}{6W}`.
- **The window's own spread:** the sample variance of :math:`W` points of
  a random walk averages :math:`E[s_t^2] = \sigma^2 (W+1)/6`. Two points,
  for instance, differ by one step, and :math:`E[x^2/2] = \sigma^2/2`.
- **Their ratio** is :math:`(2W+1)/W \approx 2`. So :math:`z` behaves like
  a normal with sd :math:`\sqrt 2`, and :math:`|z| > 2` on about
  :math:`2\bigl(1 - \Phi(2/\sqrt{(2W+1)/W})\bigr) \approx 16\%` of days,
  not 4.6%.
- **That rate is the page's "random-walk line".** It's a normal
  approximation, ignoring the noise in :math:`s_t`, and it understates the
  rate a little at small :math:`W`.

**Simulated** (rows: :math:`W`; 200 random-walk paths of 2,000 days, and
100 paths for each AR(1); the share of days with :math:`|z| > 2`). The
variance ratio matched :math:`(2W+1)/W` to 0.2% or better at every
:math:`W`.

======  ===========  ============  ===============  ===============
W       random walk  normal line   AR(1), φ = 0.95  AR(1), φ = 0.8
======  ===========  ============  ===============  ===============
20      17.5%        16.2%         15.4%            11.1%
60      16.2%        15.9%         11.3%            7.1%
120     15.8%        15.8%         8.9%             5.8%
250     15.3%        15.8%         —                —
======  ===========  ============  ===============  ===============

So a ratio outside its ±2σ band is far from its recent average. That
doesn't mean it will come back, and the card says so in a line. Whether it
reverts is GR2's question (Engle–Granger).

3. The ratio's volatility
-------------------------
.. math::  \sigma_{\Delta\ell}^2 = \sigma_A^2 + \sigma_B^2 - 2\rho\,\sigma_A\sigma_B

- **It's the tracking error** of A against B, one dollar of each.
- **It's annualized** by :math:`\sqrt p`, and rolled over the :math:`W`
  changes ending at :math:`t`. Unlike the bands, it includes :math:`t`:
  it describes the recent past, as the Dashboard's rolling volatility
  does.

**A ratio is a regression with β forced to 1.** Regress A's log returns on
B's, :math:`r_A = \alpha + \beta^* r_B + e`, where OLS makes
:math:`\widehat{\mathrm{Cov}}(r_B, \hat e) = 0` exactly in sample. Then

.. math::  r_A - r_B = \alpha + (\beta^* - 1)\, r_B + e, \qquad
           \widehat{\mathrm{Var}}(r_A - r_B) = \widehat{\mathrm{Var}}(\hat e)
           + (1 - \hat\beta^*)^2\, \widehat{\mathrm{Var}}(r_B),

with every sample variance on the same divisor. Checked on 500 simulated
days, the two sides agreed to :math:`5 \times 10^{-20}`.

The card shows the whole decomposition: "ratio vol X%; β-hedged residual
vol Y%; forcing β = 1 costs :math:`(1 - \beta^*)^2\sigma_B^2`".

**Closes at different times inflate a daily ratio's volatility.** The
moves in the gap between the closes don't cancel between the legs, so the
covariance shrinks and the variance grows. The weekly figure is the honest
one for such a pair, and the card shows it beside the daily.

4. Rolling correlation
----------------------
- **Pearson's r** over the :math:`W` changes ending at :math:`t`.
- **Its 95% band** is Fisher's, :math:`\tanh\bigl(\operatorname{atanh} r
  \pm 1.96/\sqrt{W - 3}\bigr)`, as W2's residual correlations use.
  - Simulated under independence: it covered 95.1% (4,000 windows of
    120).
  - It's labelled approximate under volatility clustering, as W2's is.
- **Closes at different times bias r toward zero,** as they bias β (Epps
  1979). Weekly sampling shows how much.

Where it differs from Godel's GR
--------------------------------
1. **No forward fill:** ``data/aligned.py``'s alignment. Forward-filling
   is what gives 0.72 against 1.20 in R1's simulation.
2. **Any two stored prices.** Godel allows only pairs of the same asset
   class.
3. **Both legs rebased to 100,** on one axis.
4. **The bands are causal, and labelled descriptive** (section 2).
5. **The regression card is R1's engine,** in logs, with Newey–West
   errors and leads or lags from the closes (``services/regression.py``).
6. **Added:** the ratio's own volatility and its decomposition (section
   3).

API sketch
----------
- **``RatioAnalysis``** holds:
  - the rebased legs, the ratio and its log;
  - the bands (mean, sd and z, and the ±1σ and ±2σ bands in ratio units);
  - z now, its rank, and the random-walk line;
  - the rolling volatility, and the full-window decomposition;
  - the rolling correlation and its band.
- **``analyze_pair(levels, window, periods_per_year) -> RatioAnalysis``:**
  ``levels`` has two price columns on a common calendar, A first.
- **One function per section,** so each can be tested alone:
  ``causal_bands``, ``ratio_volatility``, ``variance_decomposition``,
  ``rolling_correlation``, and ``random_walk_rate``.

Validation plan (tests)
-----------------------
1. **The ratio and its log** against hand values; the rebased legs start
   at 100.
2. **Causal z:** today is never in its own window, and changing
   :math:`\ell_t` leaves :math:`m_t` and :math:`s_t` as they were.
3. **The random-walk rate** (seeded): at :math:`W = 60`, :math:`|z| > 2`
   on (16 ± 2)% of days, and the variance ratio is :math:`(2W+1)/W` within
   its simulation error.
4. **The decomposition** holds exactly in sample (1e-12, relative).
5. **Fisher bands** cover 95% under independence, within a binomial
   bound.
6. **Rejections:** a window outside the four choices; fewer than
   :math:`W + 1` levels; a non-positive level.

Papers
------
Both joined the canon, with their DOIs checked (D58): Epps (1979), on
correlations shrinking at short horizons; and Fisher (1915), on r's
sampling distribution, behind the z-transform.

As built (2026-11-30)
---------------------
- **The API is the sketch's:** ``analyze_pair``, ``causal_bands``,
  ``ratio_volatility``, ``variance_decomposition``,
  ``rolling_correlation``, ``random_walk_rate`` and ``rebase``.
  - ``Decomposition`` holds the per-period variances, β* and the
    observation count. It gives the cost, :math:`(1-\beta^*)^2\sigma_B^2`,
    and annualizes a variance.
  - ``BAND_WINDOWS`` holds the four choices of W.
- **The bands start W periods into the window.** The page's ratio chart
  starts there too, so every date drawn has its bands.
- **Papers** (D58, Crossref-checked 2026-11-30):
  - Epps (1979);
  - Fisher (1915), on r's sampling distribution. The entry names the 1921
    Metron paper that introduced z = atanh r, which has no DOI. Fisher
    (1915) also lives in ``models/regression.py``, whose W2 residual
    correlations use the same band.
- **Tests:** ``tests/test_ratio.py`` (9), following the plan above.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from statistics import NormalDist

import numpy as np
import pandas as pd

BAND_WINDOWS = (20, 60, 120, 250)
"""The windows W a page offers: about a month, a quarter, half a year, a year."""
BAND_WINDOW = 120
"""One window for the bands, the volatility and the correlation (D118, decision 7)."""
_NORMAL = NormalDist()
Z95 = _NORMAL.inv_cdf(0.975)


@dataclass(frozen=True)
class Decomposition:
    """Section 3's identity on log returns, per period: the ratio's variance
    is the β-hedged residual's plus the cost of forcing β to 1."""

    ratio_var: float       # Var(r_A − r_B)
    residual_var: float    # Var(ê), ê from r_A on r_B
    beta: float            # β*
    b_var: float           # Var(r_B)
    observations: int

    @property
    def cost(self) -> float:
        """:math:`(1 - \\beta^*)^2 \\sigma_B^2`: what forcing β = 1 adds."""
        return (1.0 - self.beta) ** 2 * self.b_var

    def annual_vol(self, variance: float, periods_per_year: int) -> float:
        return math.sqrt(max(variance, 0.0) * periods_per_year)


@dataclass(frozen=True)
class RatioAnalysis:
    """Everything the Ratio page draws about one pair (module docstring)."""

    names: tuple[str, str]           # A (the numerator), B
    rebased: pd.DataFrame            # both legs, 100 at the first date
    ratio: pd.Series                 # A / B
    log_ratio: pd.Series
    bands: pd.DataFrame              # mean, sd, z, rank; center, ±1σ and ±2σ in ratio units
    z_now: float
    rank_now: float                  # the share of the window's levels below today's
    random_walk_rate: float          # the share of days a random walk is beyond ±2σ
    volatility: pd.Series            # rolling, annualized
    volatility_window: float         # the whole sample, annualized
    decomposition: Decomposition
    correlation: pd.DataFrame        # r, lower, upper
    window: int
    periods_per_year: int


def random_walk_rate(window: int) -> float:
    """:math:`2(1 - \\Phi(2/\\sqrt{(2W+1)/W}))`: how often a random-walk
    ratio sits beyond its causal ±2σ band (section 2, a normal
    approximation)."""
    _validated_window(window)
    return 2.0 * (1.0 - _NORMAL.cdf(2.0 / math.sqrt((2 * window + 1) / window)))


def causal_bands(log_ratio: pd.Series, window: int) -> pd.DataFrame:
    """Section 2: each date's mean and sd over the ``window`` levels before
    it (the date itself left out), its z, its rank among them, and the
    ±1σ and ±2σ bands in ratio units."""
    _validated_window(window)
    values = log_ratio.to_numpy(dtype=float)
    if len(values) < window + 1:
        raise ValueError(f"{len(values)} levels are too few for a {window}-period window; "
                         f"it needs {window + 1}")
    past = np.lib.stride_tricks.sliding_window_view(values[:-1], window)
    now = values[window:]
    mean = past.mean(axis=1)
    sd = past.std(axis=1, ddof=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        z = np.where(sd > 0, (now - mean) / sd, np.nan)
    rank = (past < now[:, None]).mean(axis=1)
    return pd.DataFrame({
        "mean": mean, "sd": sd, "z": z, "rank": rank, "center": np.exp(mean),
        "lower1": np.exp(mean - sd), "upper1": np.exp(mean + sd),
        "lower2": np.exp(mean - 2 * sd), "upper2": np.exp(mean + 2 * sd),
    }, index=log_ratio.index[window:])


def ratio_volatility(log_changes: pd.Series, window: int, periods_per_year: int) -> pd.Series:
    """Section 3: the sd of the ``window`` changes ending at each date
    (the date included), annualized by :math:`\\sqrt p`."""
    _validated_window(window)
    if periods_per_year < 1:
        raise ValueError("periods_per_year must be at least 1")
    if len(log_changes) < window:
        raise ValueError(f"{len(log_changes)} changes are fewer than the {window}-period window")
    rolled = log_changes.rolling(window, min_periods=window).std(ddof=1)
    return (rolled * math.sqrt(periods_per_year)).dropna()


def variance_decomposition(r_a, r_b) -> Decomposition:
    """Section 3's identity, exact in sample: regress ``r_a`` on ``r_b``
    (OLS with a constant), then Var(r_A − r_B) = Var(ê) + (1 − β*)² Var(r_B),
    every variance on the divisor n − 1."""
    a, b = np.asarray(r_a, dtype=float), np.asarray(r_b, dtype=float)
    if a.shape != b.shape or a.ndim != 1 or len(a) < 3:
        raise ValueError("the decomposition needs two equal-length series of three or more")
    if not (np.isfinite(a).all() and np.isfinite(b).all()):
        raise ValueError("returns must be finite")
    b_var = float(np.var(b, ddof=1))
    if b_var <= 0:
        raise ValueError("the denominator's returns have no variance")
    X = np.column_stack([np.ones(len(b)), b])
    coef = np.linalg.lstsq(X, a, rcond=None)[0]
    residuals = a - X @ coef
    return Decomposition(float(np.var(a - b, ddof=1)), float(np.var(residuals, ddof=1)),
                         float(coef[1]), b_var, len(a))


def rolling_correlation(x: pd.Series, y: pd.Series, window: int) -> pd.DataFrame:
    """Section 4: Pearson's r over the ``window`` changes ending at each
    date, with Fisher's 95% band, tanh(atanh r ± 1.96/√(W − 3))."""
    _validated_window(window)
    if not x.index.equals(y.index):
        raise ValueError("the two series must share their dates")
    if len(x) < window:
        raise ValueError(f"{len(x)} changes are fewer than the {window}-period window")
    r = x.rolling(window, min_periods=window).corr(y).dropna()
    half = Z95 / math.sqrt(window - 3)
    z = np.arctanh(r.clip(-1 + 1e-15, 1 - 1e-15))
    return pd.DataFrame({"r": r, "lower": np.tanh(z - half), "upper": np.tanh(z + half)},
                        index=r.index)


def rebase(levels: pd.DataFrame) -> pd.DataFrame:
    """Each column as 100 times its level over its first."""
    return levels / levels.iloc[0] * 100.0


def analyze_pair(levels: pd.DataFrame, window: int = BAND_WINDOW,
                 periods_per_year: int = 252) -> RatioAnalysis:
    """Sections 1–4 for ``levels``: two price columns on a common calendar,
    the numerator first."""
    levels = _validated_levels(levels)
    _validated_window(window)
    a_name, b_name = (str(c) for c in levels.columns)
    a, b = levels.iloc[:, 0], levels.iloc[:, 1]
    log_a, log_b = np.log(a), np.log(b)
    log_ratio = (log_a - log_b).rename("log ratio")
    bands = causal_bands(log_ratio, window)
    r_a, r_b = log_a.diff().iloc[1:], log_b.diff().iloc[1:]
    changes = (r_a - r_b).rename("change")
    return RatioAnalysis(
        names=(a_name, b_name), rebased=rebase(levels), ratio=(a / b).rename("ratio"),
        log_ratio=log_ratio, bands=bands, z_now=float(bands["z"].iloc[-1]),
        rank_now=float(bands["rank"].iloc[-1]), random_walk_rate=random_walk_rate(window),
        volatility=ratio_volatility(changes, window, periods_per_year),
        volatility_window=float(changes.std(ddof=1)) * math.sqrt(periods_per_year),
        decomposition=variance_decomposition(r_a.to_numpy(), r_b.to_numpy()),
        correlation=rolling_correlation(r_a, r_b, window), window=window,
        periods_per_year=periods_per_year)


def _validated_window(window: int) -> int:
    if window not in BAND_WINDOWS:
        raise ValueError(f"the window is one of {BAND_WINDOWS}, not {window!r}")
    return window


def _validated_levels(levels: pd.DataFrame) -> pd.DataFrame:
    if not isinstance(levels, pd.DataFrame) or levels.shape[1] != 2:
        raise ValueError("levels must be a DataFrame of two columns, the numerator first")
    if not isinstance(levels.index, pd.DatetimeIndex) or not levels.index.is_monotonic_increasing \
            or levels.index.has_duplicates:
        raise ValueError("levels need strictly increasing dates")
    values = levels.to_numpy(dtype=float)
    if not np.isfinite(values).all() or (values <= 0).any():
        raise ValueError("a ratio needs positive, finite prices on every date")
    return levels.astype(float)
