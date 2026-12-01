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

GR2: the spread and cointegration
---------------------------------
**Status: approved 2026-12-01 and built (milestone GR2, D126).** The
choice made in review is marked **Review:**, kept as proposed; what
building added is in "GR2: as built", at the end.

GR1's bands say how far the ratio is from its recent average, not whether
it comes back. GR2 asks that question: is there a long-run relation that
the pair returns to?

GR2.1 The spread, and two betas
-------------------------------
.. math::  e_t = \ln A_t - \beta \ln B_t - \mu,

with :math:`\mu` and :math:`\beta` from OLS of :math:`\ln A` on
:math:`(1, \ln B)`. That :math:`\beta` is the *cointegrating* β, and the
log ratio is the special case :math:`\beta = 1`. The card shows two betas
side by side:
- **the return β:** the regression card's, the one-period
  minimum-variance hedge;
- **the cointegrating β:** the long-run relation, if there is one.

**Spurious regression.** Suppose both log prices are random walks and
aren't cointegrated. Then the levels regression's :math:`R^2` and
t-statistics mean nothing (Granger and Newbold 1974; Phillips 1986): the
t-statistics diverge as T grows, and :math:`R^2` has a random limit, not
zero. So the page never shows them. It shows Engle–Granger instead.

GR2.2 Engle–Granger
-------------------
1. **Step 1:** OLS of :math:`\ln A` on :math:`(1, \ln B)` over
   :math:`T + 1` periods gives :math:`\hat e_t`.
2. **Step 2:** an augmented Dickey–Fuller regression on :math:`\hat e`,
   with no constant, because step 1 already has one (MacKinnon 2010,
   eq. 3):

   .. math::  \Delta\hat e_t = \gamma\,\hat e_{t-1}
              + \sum_{j=1}^{p} \phi_j\,\Delta\hat e_{t-j} + u_t

   - **The lag p** is chosen by AIC from 0 to :math:`p_{max} =
     \lfloor 12(T/100)^{1/4}\rfloor` (Schwert 1989). Every p is fitted on
     the same rows, the ones where all :math:`p_{max}` lags exist, so
     their AICs compare.
   - **The statistic** is :math:`\hat\gamma`'s t. The T in the critical
     value is the number of observations in this regression.
3. **The critical values** are MacKinnon's (2010) response surfaces,
   :math:`C(T) = \beta_\infty + \beta_1/T + \beta_2/T^2 + \beta_3/T^3`.
   They're checked against the paper itself (Queen's working paper 1227,
   read 2026-12-01):

   ========  =====  ==========  =========  ========  =========  ==========
   table     level  β∞          β1         β2        β3         C(500)
   ========  =====  ==========  =========  ========  =========  ==========
   2, N=2    1%     −3.89644    −10.9519   −22.527   —          −3.918
   2, N=2    5%     −3.33613    −6.1101    −6.823    —          −3.348
   2, N=2    10%    −3.04445    −4.2412    −2.720    —          −3.053
   2, N=1    1%     −3.43035    −6.5393    −16.786   −79.433    −3.443
   2, N=1    5%     −2.86154    −2.8903    −4.234    −40.040    −2.867
   2, N=1    10%    −2.56677    −1.5384    −2.809    —          −2.570
   ========  =====  ==========  =========  ========  =========  ==========

   Table 2 is the constant-only case, :math:`\tau_c`. N = 2 is
   Engle–Granger for two series, and N = 1 is each leg's own
   Dickey–Fuller test. The plan's values were right, but it had left out
   the cubic terms of the N = 1 rows; they're in.

   **Found while checking:** statsmodels' transcription of this table
   (``tau_c_2010`` in ``tsa/adfvalues.py``) has −33.527 for N = 2's β2 at
   1%. The paper prints −22.527. At T = 500 the difference moves the
   critical value by only :math:`4\times10^{-5}`, but this module uses the
   paper's figure.
4. **Each leg's own ADF** (N = 1, with a constant) goes beside it.
   Cointegration presumes both legs have a unit root.
5. **No p-value.** Three critical values are enough, and they spare us a
   second table.
6. **Both directions.** A on B and B on A give different statistics in
   finite samples, though they have the same distribution (MacKinnon's
   words). The card shows both.

**Drift.** MacKinnon warns that the constant-only values assume the series
have no drift, and log prices drift. Simulated: 1,000 pairs of
independent random walks at 1% a day, with lags by AIC, rejecting at the
5% critical value.

=================  =========================  =====================
drift a day        constant only (τ_c), T=500  with trend (τ_ct), T=500
=================  =========================  =====================
0                  4.5%                        4.8%
0.05% (13% a yr)   4.5%                        5.0%
0.1% (25% a yr)    5.9%                        3.4%
0.2% (50% a yr)    5.1%                        4.2%
=================  =========================  =====================

At T = 250 the constant-only rates were 4.0% without drift and 4.7% at
0.05%.

The trend variant puts a trend in step 1. Table 3 of the paper gives its
N = 2 constants: −4.32762, −15.4387, −35.679 at 1%; −3.78057, −9.5106,
−12.074 at 5%; and −3.49631, −7.0815, −7.538, 21.892 at 10%. It costs
power. For a truly cointegrated pair (T = 500, 500 runs) it rejects:

==================  ============  ==========
the spread's AR(1)  constant only  with trend
==================  ============  ==========
φ = 0.90            99.8%         98.8%
φ = 0.95            79%           68%
==================  ============  ==========

**Review (A), approved:** the constant-only test, as planned. At any drift a stock
plausibly has, its level holds, and the trend variant gives up 11 points
of power at φ = 0.95. The alternative is the trend variant, which holds
its level under any drift.

**Power is about the span, not the count** (Shiller and Perron 1985).
Sampling two years daily doesn't lengthen the span, so a "no" from two
years is weak evidence, and the card says so. Crypto against stocks isn't
expected to cointegrate, so the usual answer there will be "no". That's an
answer too: the ratio drifts, and GR1's bands describe it.

GR2.3 The half-life
-------------------
- **Fit** :math:`\hat e_t = \phi\,\hat e_{t-1} + u_t`, with no constant.
  For :math:`0 < \hat\phi < 1`, :math:`HL = -\ln 2/\ln\hat\phi` periods.
  For :math:`\hat\phi \ge 1` there's no half-life: the sample shows no
  reversion.
- **Its error,** by the delta method:
  :math:`\mathrm{se}(HL) = \ln 2\cdot\mathrm{se}(\hat\phi) /
  \bigl(\hat\phi\,(\ln\hat\phi)^2\bigr)`.
- **Its bias.** In short samples :math:`\hat\phi` is biased down, by
  about :math:`(1+3\phi)/T` when the mean is estimated (Kendall 1954), and
  by more on Engle–Granger's residuals, which are themselves estimated.
- **Simulated:** true φ = 0.95, a half-life of 13.5 days, 1,000 runs.

  =====  ===========  ============  =========  ==============  ===========
  T      mean φ̂       Kendall says  median HL  delta-method se  actual sd
  =====  ===========  ============  =========  ==============  ===========
  250    0.921        0.935         8.9        3.0              3.9
  500    0.938        0.942         11.2       2.9              3.2
  =====  ===========  ============  =========  ==============  ===========

  So half-lives come out short, which is optimistic about reversion, and
  the card says so. The delta-method error is fair at T = 500 and too
  small at 250.

GR2.4 The spread's z, in hindsight and causally
-----------------------------------------------
- **In hindsight:** μ and β from the whole window, labelled as hindsight.
  The chart draws this spread with its ±1σ and ±2σ.
- **Causally:** at each t, :math:`\mu_t`, :math:`\beta_t` and the residual
  sd :math:`s_t` come from OLS over the W periods before t. Then
  :math:`z_t = (\ln A_t - \mu_t - \beta_t \ln B_t)/s_t`.
  - Today's causal z is the card's figure.
  - With β forced to 1, it's GR1's z.
- **It's descriptive too.** Simulated, with W = 60 and 120:
  - for two independent random walks, it's beyond ±2σ on 17% of days;
  - for a truly cointegrated pair with φ = 0.9, it's still 8%, not 4.6%.

  The bands describe. Engle–Granger is the test.

**Context, not a rule (D93).** Pairs trading trades these spreads (Gatev,
Goetzmann and Rouwenhorst 2006). The page describes them and proposes
nothing.

GR2: API sketch
---------------
- **``mackinnon_critical(n, level, T)``:** the table above, n = 1 or 2.
- **``adf(series, constant=True) -> ADF``:** t, the lag chosen by AIC, T,
  and the three critical values.
- **``engle_granger(log_a, log_b) -> EngleGranger``:** μ, β, the
  residuals, the ADF on them, and the half-life with its error and φ̂.
- **``causal_spread(log_a, log_b, window) -> pd.DataFrame``:** μ, β, s
  and z, each from the W periods before each date.
- **``cointegration(levels, window) -> Cointegration``:** both directions,
  each leg's ADF, the in-hindsight spread and its bands, and the causal
  z now. The Ratio service adds it to its result.

GR2: validation plan (tests)
----------------------------
1. **The constants** equal the paper's table, digit for digit, and
   ``mackinnon_critical`` gives −3.348 at T = 500 (5%, N = 2).
2. **Level** (seeded, binomial bounds): on independent random walks at
   T = 250 and 500, Engle–Granger rejects about 5% at its 5% value.
3. **Power:** it rejects a cointegrated pair with φ = 0.9 at T = 500 in
   more than 95% of runs.
4. **Half-life:** a planted φ = 0.95 gives a half-life within the delta
   method's error of 13.5, with the downward bias visible. φ̂ ≥ 1 gives
   none.
5. **The AIC lag:** every p is fitted on the same rows. A planted AR(2) in
   Δê picks p ≥ 1 most of the time.
6. **The causal spread** reads only the W periods before t: changing
   today's prices leaves μ, β and s unchanged. With β fixed at 1 it equals
   GR1's z.
7. **Both directions** are computed, and they differ.
8. **Rejections:** fewer than 60 periods, and non-positive prices.

GR2: papers
-----------
All joined the canon, with their DOIs checked or a note (D58):
- **In the canon already, gaining this module in ``lives_in``:** Engle
  and Granger (1987); Dickey and Fuller (1979).
- **New:**
  - MacKinnon (2010), a working paper with no DOI, entered with a note;
  - Schwert (1989);
  - Granger and Newbold (1974), and Phillips (1986);
  - Shiller and Perron (1985);
  - Kendall (1954);
  - Gatev, Goetzmann and Rouwenhorst (2006), as context.

GR2: as built (2026-12-01)
--------------------------
- **Review (A), approved:** the constant-only test, as planned.
- **The API is the sketch's:** ``mackinnon_critical``, ``adf``,
  ``ar1_half_life``, ``engle_granger``, ``causal_spread`` and
  ``cointegration``.
  - The constants are ``MACKINNON_C``, and ``LEVELS`` holds the three test
    levels.
  - ``ADF.strongest`` is the smallest level at which a test rejects.
- **The causal spread** uses rolling sums: β is cov/var and μ is the mean
  of A less β times the mean of B, over the W periods before each date.
  ``fixed_beta`` fits only μ, and β = 1 gives GR1's z exactly.
- **Engle–Granger needs 60 periods** (``MIN_PERIODS``, the risk model's
  ``MIN_DAYS``). A shorter window gives the page a reason, not a test.
- **Papers** (D58, checked 2026-12-01):
  - Granger and Newbold (1974), Phillips (1986), Schwert (1989), Kendall
    (1954) and Shiller and Perron (1985), Crossref-checked;
  - MacKinnon (2010), a working paper with no DOI, entered with a note
    saying its tables were read from the PDF;
  - Gatev, Goetzmann and Rouwenhorst (2006), as context, not living in
    any module.
  - Engle and Granger (1987) and Dickey and Fuller (1979) now live here
    too.
- **Tests:** eight more in ``tests/test_ratio.py``, following the plan
  above. The level runs 600 pairs at each T, plus a drifting set; the
  power runs 200 pairs.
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


# --------------------------------------------------------------------------
# GR2: the spread and cointegration
# --------------------------------------------------------------------------

LEVELS = (0.01, 0.05, 0.10)
"""The test levels the card reports (GR2.2)."""
MIN_PERIODS = 60
"""Fewest levels Engle–Granger runs on: models.portfolio's MIN_DAYS, as everywhere."""
MACKINNON_C = {
    1: {0.01: (-3.43035, -6.5393, -16.786, -79.433),
        0.05: (-2.86154, -2.8903, -4.234, -40.040),
        0.10: (-2.56677, -1.5384, -2.809, 0.0)},
    2: {0.01: (-3.89644, -10.9519, -22.527, 0.0),
        0.05: (-3.33613, -6.1101, -6.823, 0.0),
        0.10: (-3.04445, -4.2412, -2.720, 0.0)},
}
"""MacKinnon (2010), Table 2, the constant-only case τ_c, as printed:
β∞, β1, β2, β3 for N = 1 (Dickey–Fuller) and N = 2 (Engle–Granger), a
blank β3 as 0. Read from the paper on 2026-12-01 (GR2.2)."""


def mackinnon_critical(n: int, level: float, observations: int) -> float:
    """:math:`C(T) = \\beta_\\infty + \\beta_1/T + \\beta_2/T^2 + \\beta_3/T^3`
    for ``n`` series at ``level``, T the test regression's observations."""
    if n not in MACKINNON_C or level not in LEVELS:
        raise ValueError(f"critical values exist for n in {tuple(MACKINNON_C)} and levels "
                         f"{LEVELS}, not n={n!r}, level={level!r}")
    if observations < 1:
        raise ValueError("the test regression needs observations")
    b, T = MACKINNON_C[n][level], float(observations)
    return b[0] + b[1] / T + b[2] / T**2 + b[3] / T**3


@dataclass(frozen=True)
class ADF:
    """An augmented Dickey–Fuller t and what it's measured against (GR2.2)."""

    statistic: float
    lags: int                       # p, chosen by AIC
    observations: int               # T of the test regression
    critical: dict[float, float]    # by level

    def rejects(self, level: float = 0.05) -> bool:
        return self.statistic < self.critical[level]

    @property
    def strongest(self) -> float | None:
        """The smallest level at which the unit root is rejected, or None."""
        return next((level for level in LEVELS if self.rejects(level)), None)


def adf(series, *, constant: bool = True, n: int = 1) -> ADF:
    """ADF t for :math:`\\gamma` in :math:`\\Delta y_t = [a +] \\gamma y_{t-1}
    + \\sum_{j\\le p} \\phi_j \\Delta y_{t-j} + u_t`. p is chosen by AIC from
    0 to :math:`\\lfloor 12(T/100)^{1/4}\\rfloor` (Schwert), every p on the
    same rows. ``n`` picks MacKinnon's table: 1 for a series' own test
    (with a constant), 2 for Engle–Granger's residuals (without one)."""
    y = np.asarray(series, dtype=float)
    if y.ndim != 1 or len(y) < MIN_PERIODS:
        raise ValueError(f"{len(y)} periods; a unit-root test needs {MIN_PERIODS}")
    if not np.isfinite(y).all():
        raise ValueError("the series must be finite")
    pmax = int(math.floor(12.0 * (len(y) / 100.0) ** 0.25))
    d = np.diff(y)
    target = d[pmax:]
    T = len(target)
    lagged = y[pmax:-1]
    best = None
    for p in range(pmax + 1):
        columns = ([np.ones(T)] if constant else []) + [lagged] + \
                  [d[pmax - j:len(d) - j] for j in range(1, p + 1)]
        X = np.column_stack(columns)
        coef, _ssr, rank, _sv = np.linalg.lstsq(X, target, rcond=None)
        if rank < X.shape[1]:
            continue
        residuals = target - X @ coef
        ssr = float(residuals @ residuals)
        if ssr <= 0:
            raise ValueError("the series is a perfect fit of its own lags")
        aic = T * math.log(ssr / T) + 2 * X.shape[1]
        if best is None or aic < best[0]:
            s2 = ssr / (T - X.shape[1])
            g = 1 if constant else 0
            se = math.sqrt(s2 * np.linalg.inv(X.T @ X)[g, g])
            best = (aic, coef[g] / se, p)
    if best is None:
        raise ValueError("the series has no variation to test")
    return ADF(float(best[1]), best[2], T,
               {level: mackinnon_critical(n, level, T) for level in LEVELS})


def ar1_half_life(residuals) -> tuple[float, float, float | None, float | None]:
    """GR2.3: :math:`\\hat e_t = \\phi\\,\\hat e_{t-1} + u_t` (no constant),
    and :math:`HL = -\\ln 2/\\ln\\hat\\phi` with its delta-method error, or
    None when :math:`\\hat\\phi \\notin (0, 1)`: no reversion in the sample.
    Returns (φ̂, se(φ̂), HL, se(HL))."""
    e = np.asarray(residuals, dtype=float)
    x, y = e[:-1], e[1:]
    xx = float(x @ x)
    if len(e) < 3 or xx <= 0:
        raise ValueError("the half-life needs a varying series of three or more")
    phi = float(x @ y) / xx
    rest = y - phi * x
    se = math.sqrt(float(rest @ rest) / (len(y) - 1) / xx)
    if not 0.0 < phi < 1.0:
        return phi, se, None, None
    log_phi = math.log(phi)
    return phi, se, -math.log(2.0) / log_phi, math.log(2.0) * se / (phi * log_phi**2)


@dataclass(frozen=True)
class EngleGranger:
    """Engle–Granger for one direction: ``dependent`` on ``regressor``."""

    dependent: str
    regressor: str
    mu: float
    beta: float                     # the cointegrating β
    residuals: pd.Series            # the spread in hindsight
    test: ADF
    phi: float
    phi_se: float
    half_life: float | None
    half_life_se: float | None


def engle_granger(log_y: pd.Series, log_x: pd.Series) -> EngleGranger:
    """GR2.2: OLS of ``log_y`` on (1, ``log_x``), then the ADF on the
    residuals without a constant, against MacKinnon's N = 2 values; and the
    residuals' AR(1) half-life (GR2.3)."""
    if not log_y.index.equals(log_x.index):
        raise ValueError("the two series must share their dates")
    if len(log_y) < MIN_PERIODS:
        raise ValueError(f"{len(log_y)} periods; Engle–Granger needs {MIN_PERIODS}")
    X = np.column_stack([np.ones(len(log_x)), log_x.to_numpy(dtype=float)])
    coef = np.linalg.lstsq(X, log_y.to_numpy(dtype=float), rcond=None)[0]
    residuals = log_y - (coef[0] + coef[1] * log_x)
    phi, phi_se, hl, hl_se = ar1_half_life(residuals.to_numpy())
    return EngleGranger(str(log_y.name), str(log_x.name), float(coef[0]), float(coef[1]),
                        residuals.rename("spread"), adf(residuals.to_numpy(), constant=False, n=2),
                        phi, phi_se, hl, hl_se)


def causal_spread(log_a: pd.Series, log_b: pd.Series, window: int,
                  fixed_beta: float | None = None) -> pd.DataFrame:
    """GR2.4: each date's μ, β and residual sd from OLS of ``log_a`` on
    (1, ``log_b``) over the ``window`` periods before it, and its spread and
    z. With ``fixed_beta`` only μ is fitted, and β = 1 gives GR1's z."""
    _validated_window(window)
    if len(log_a) < window + 1:
        raise ValueError(f"{len(log_a)} levels are too few for a {window}-period window")
    a, b = log_a.astype(float), log_b.astype(float)
    if fixed_beta is None:
        mean_a = a.rolling(window).mean().shift(1)
        mean_b = b.rolling(window).mean().shift(1)
        cov = a.rolling(window).cov(b).shift(1)
        var_a = a.rolling(window).var().shift(1)
        var_b = b.rolling(window).var().shift(1)
        beta = cov / var_b
        mu = mean_a - beta * mean_b
        sd = np.sqrt((window - 1) * (var_a - beta * cov) / (window - 2))
    else:
        level = a - fixed_beta * b
        beta = pd.Series(float(fixed_beta), index=a.index)
        mu = level.rolling(window).mean().shift(1)
        sd = level.rolling(window).std(ddof=1).shift(1)
    spread = a - mu - beta * b
    with np.errstate(divide="ignore", invalid="ignore"):
        z = spread / sd
    frame = pd.DataFrame({"mu": mu, "beta": beta, "sd": sd, "spread": spread, "z": z})
    return frame.iloc[window:]


@dataclass(frozen=True)
class Cointegration:
    """GR2 for one pair: both Engle–Granger directions, each leg's own ADF,
    the spread in hindsight with its sd, and the causal spread."""

    a_on_b: EngleGranger
    b_on_a: EngleGranger
    leg_a: ADF
    leg_b: ADF
    spread_sd: float                # the hindsight spread's sd (two fitted parameters)
    causal: pd.DataFrame
    window: int

    @property
    def causal_z_now(self) -> float:
        return float(self.causal["z"].iloc[-1])


def cointegration(levels: pd.DataFrame, window: int = BAND_WINDOW) -> Cointegration:
    """GR2 on two price columns on a common calendar, the numerator first."""
    levels = _validated_levels(levels)
    if len(levels) < MIN_PERIODS:
        raise ValueError(f"{len(levels)} periods; Engle–Granger needs {MIN_PERIODS}")
    log_a = np.log(levels.iloc[:, 0]).rename(str(levels.columns[0]))
    log_b = np.log(levels.iloc[:, 1]).rename(str(levels.columns[1]))
    a_on_b = engle_granger(log_a, log_b)
    return Cointegration(
        a_on_b, engle_granger(log_b, log_a), adf(log_a.to_numpy()), adf(log_b.to_numpy()),
        float(a_on_b.residuals.std(ddof=2)), causal_spread(log_a, log_b, window), window)
