r"""Regressions of daily returns: α, β and honest errors (W2).

The derivation below was reviewed before the code (2026-10-21), as K1's
was. What it answers, for each holding and for the portfolio:
- How much benchmark (and factor) exposure, β, and how sure are we?
- Is there return beyond it, α, and is it distinguishable from zero?
- Are the streams orthogonal, i.e. are the residuals uncorrelated?

These are the numbers behind a beta band, a cap on any stream's beta to
the core, and a cap on the correlation between streams.

Data and units
--------------
Daily simple returns of adjusted closes (D38), on the days every series
traded: ``portfolio.simple_returns``, the risk model's own input. Simple
rather than log returns, because dollar P&L is linear in them, so a β is a
hedge ratio in dollars.

Returns are in excess of cash at :math:`r/252` a day (the Portfolio page's
*Rate %*, simple daily). Let :math:`R_{i,t}` be a holding's return and
:math:`F_{k,t}` the factors' (the benchmark first; optionally other ETFs in
the store). Then

.. math::  y_t = R_{i,t} - r/252, \qquad f_{k,t} = F_{k,t} - r/252.

The portfolio's series is the replayed P&L of today's holdings divided by
equity (``RiskReport.pnl / equity``), options repriced in full. It's the
series the page's replay chart already shows.

Model and estimator
-------------------
With :math:`x_t = (1, f_{1,t}, \dots, f_{k,t})^\top` and :math:`p = k + 1`
coefficients,

.. math::  y_t = x_t^\top b + e_t, \qquad b = (\alpha, \beta_1, \dots, \beta_k)^\top,

the OLS estimate is :math:`\hat b = (X^\top X)^{-1} X^\top y`. It's computed
by least squares (``numpy.linalg.lstsq``, QR-based), never by inverting
:math:`X^\top X` explicitly. A rank-deficient :math:`X`, e.g. a factor
listed twice, is an error. The condition number is reported, since nearly
collinear factors inflate errors without biasing anything.

- Residuals: :math:`\hat e = y - X\hat b`.
- Residual variance: :math:`s^2 = \hat e^\top \hat e / (T - p)`.
- Fit: :math:`R^2 = 1 - \hat e^\top \hat e / \sum_t (y_t - \bar y)^2`, plus
  adjusted :math:`R^2`.

With one factor, :math:`\hat\beta = \widehat{\mathrm{Cov}}(y, f) /
\widehat{\mathrm{Var}}(f)` and :math:`\hat\alpha = \bar y - \hat\beta \bar f`.
That β is identical to the Portfolio page's beta tile, which regresses raw
rather than excess returns: a constant :math:`r/252` shifts both series, so
it moves only the intercept. The raw intercept is
:math:`\alpha + (1 - \beta)\,r/252`.

**Units:**
- α is a daily excess return, annualized as :math:`252\hat\alpha` (arithmetic;
  W3's growth view handles compounding).
- Its standard error scales the same way.
- Residual vol is :math:`s\sqrt{252}`.

**Why α is nearly unknowable.** :math:`\mathrm{SE}(\hat\alpha) \approx
s/\sqrt T` for daily data, so annualized it's
:math:`\sigma_{e,\text{ann}} / \sqrt{\text{years}}`. Example: a stock with
30% residual vol, over two years, has :math:`\mathrm{SE}(252\hat\alpha)
\approx 21\%` a year. The page shows α with its error first, as it shows
Kelly (D39).

Standard errors
---------------
:math:`\hat b` is unbiased if :math:`E[e_t \mid X] = 0`. Its covariance is
:math:`(X^\top X)^{-1} X^\top \Omega X (X^\top X)^{-1}`,
:math:`\Omega = \mathrm{Cov}(e)`. Three estimates of it, each right under
weaker assumptions than the last:

1. **Classical**, for i.i.d. errors: :math:`\hat V_{\mathrm{cl}} = s^2 (X^\top X)^{-1}`.
2. **White (HC1)**, robust to heteroskedasticity:

   .. math::  \hat V_{\mathrm{W}} = \tfrac{T}{T-p}\,(X^\top X)^{-1}\,\hat\Gamma_0\,(X^\top X)^{-1},
              \qquad \hat\Gamma_0 = \sum_t \hat e_t^2\, x_t x_t^\top .

3. **Newey–West**, also robust to autocorrelation up to lag :math:`L`.
   With :math:`g_t = \hat e_t x_t` and
   :math:`\hat\Gamma_\ell = \sum_{t > \ell} g_t g_{t-\ell}^\top`:

   .. math::  \hat S = \hat\Gamma_0 + \sum_{\ell=1}^{L} \Bigl(1 - \tfrac{\ell}{L+1}\Bigr)
              \bigl(\hat\Gamma_\ell + \hat\Gamma_\ell^\top\bigr), \qquad
              \hat V_{\mathrm{NW}} = \tfrac{T}{T-p}\,(X^\top X)^{-1}\hat S(X^\top X)^{-1}.

   :math:`L = 0` gives White.

**Newey–West is the default.** Classical is shown beside it, so the gap
itself is information.

**Why the Bartlett weights keep** :math:`\hat S` **positive semidefinite.**
Pad :math:`g_t = 0` outside :math:`1..T`, and let :math:`G_s =
\sum_{j=0}^{L} g_{s-j}` be the sum of :math:`L + 1` consecutive terms.
Expanding :math:`\sum_s G_s G_s^\top`, the pairs :math:`(j, j')` with
:math:`j' - j = \ell` number :math:`L + 1 - |\ell|`. So

.. math::  \sum_s G_s G_s^\top = \sum_{|\ell| \le L} (L + 1 - |\ell|)\,\hat\Gamma_\ell
           = (L + 1)\,\hat S

(:math:`\hat\Gamma_{-\ell} = \hat\Gamma_\ell^\top`). That's a sum of outer
products, hence PSD: no standard error can come out imaginary. Truncating
the lags with equal weights instead has no such guarantee.

**The lag.** :math:`L = \lfloor 4 (T/100)^{2/9} \rfloor` (Newey and West,
1994, the usual plug-in rate): 4 for one year, 5 for two, 7 for five. The
page shows it. Daily equity returns are close to serially uncorrelated, so
Newey–West usually lands near White. It earns its place on thinly traded
names, whose stale prices autocorrelate.

When the classical error misleads
---------------------------------
Two closed forms show when the classical error misleads, and the tests
check both.

**Volatility clustering, for β.** With one mean-zero factor, the
asymptotic variance is :math:`\mathrm{Var}(\hat\beta) =
E[f^2 e^2] / (T\, E[f^2]^2)`. The classical estimate converges to
:math:`E[e^2] / (T\, E[f^2])`. Their ratio is

.. math::  \rho = \frac{E[f^2 e^2]}{E[f^2]\,E[e^2]},

so a nominal 95% classical interval covers :math:`2\Phi(1.96/\sqrt\rho) - 1`.

- When factor and residual share a variance process :math:`h_t` (calm and
  turbulent days, the Markov Lab's regimes), :math:`\rho = E[h^2]/E[h]^2 >
  1`.
- Example: 20% of days at nine times the variance gives :math:`\rho = 2.52`
  and coverage 78%. Simulated: 79% classical; 95% White and Newey–West
  (3,000 runs, T = 504).
- GARCH errors are not used for this check. Their :math:`E[h^2]` is driven
  by rare extremes a two-year sample seldom contains: at persistence 0.97
  the formula said 84%, and simulation gave 90%.

**Autocorrelated residuals, for α.** If :math:`e_t` is AR(1) with
coefficient :math:`\phi` and the factor is i.i.d., the long-run variance of
:math:`\bar e` exceeds the i.i.d. one by :math:`(1+\phi)/(1-\phi)`. White's
interval for α then covers :math:`2\Phi\bigl(1.96\sqrt{(1-\phi)/(1+\phi)}\bigr) - 1`.
- At :math:`\phi = 0.3`, that's 85%. Simulated: 85% White, 93% Newey–West.
- Newey–West's shortfall is its known finite-sample bias: the Bartlett
  weights underweight the lags.
- β's error is unaffected, because :math:`E[f_t f_{t-\ell}] = 0`.

Stale prices: the Dimson sum beta (optional)
--------------------------------------------
A thinly traded stock (an OTC listing, a small cap) reacts to the market
partly a day late. Then :math:`y_t = \beta_0 f_t + \beta_1 f_{t-1} + e_t`,
and a plain regression finds only :math:`\beta_0`.

The fix (Dimson, 1979): add :math:`q` lags of the benchmark and report the
sum :math:`\beta_\Sigma = \sum_{j=0}^{q} \beta_j`, with
:math:`\mathrm{SE} = \sqrt{\mathbf 1^\top \hat V_{\beta} \mathbf 1}` over
the lag block. Simulated with :math:`\beta = 0.6 + 0.4` lagged: plain
:math:`\hat\beta = 0.61`, sum :math:`0.61 + 0.40 = 1.00`.

The default is :math:`q = 0`. The page offers 1 and marks holdings whose
lag coefficient is significant.

Several factors
---------------
Replacing the factors by an invertible recombination, :math:`X \to XA`,
changes nothing that's fitted:
- fitted values, residuals and :math:`R^2` are unchanged
- :math:`\hat b \to A^{-1}\hat b`
- every :math:`\hat V \to A^{-1}\hat V A^{-\top}`, since each estimator is
  a sandwich in :math:`X`

So correlated ETF factors can be entered as spreads (QQQ − SPY: a growth
tilt; IWM − SPY: a size tilt). Each coefficient then reads as a tilt on top
of the market, and the condition number drops, without changing the fit.

Rolling β
---------
The regression over the :math:`W` days ending at :math:`t` uses only data
through :math:`t`, so the series is causal: what was knowable that day.
- Each window's Newey–West error uses the lag rule at :math:`W`. The chart
  draws :math:`\hat\beta_t \pm 1.96\,\mathrm{SE}`.
- :math:`W \ge 60` days, the risk model's ``MIN_DAYS``: below about three
  months the estimates are guesses.
- The default is 126 days (half a year).

Orthogonal streams: residual correlation
----------------------------------------
"Orthogonal" is a claim about residuals: once the factors are taken out,
are two holdings' remaining returns uncorrelated? The page shows the
residual correlation matrix.

Under independence, each correlation's sampling error is about
:math:`1/\sqrt T`: :math:`|\hat\rho| < 0.087` is indistinguishable from
zero over two years. Intervals use Fisher's :math:`z`:
:math:`\tanh\bigl(\operatorname{atanh}\hat\rho \pm 1.96/\sqrt{T-3}\bigr)`.
That assumes i.i.d. bivariate normal pairs, so under volatility clustering
it is labelled approximate. The raw correlation of a stream with the core,
:math:`\beta\,\sigma_f/\sigma_y`, is shown beside it.

The portfolio row
-----------------
OLS is linear in :math:`y` with :math:`X` fixed, so for stocks and ETFs
the portfolio's coefficients are the weighted holdings':
:math:`\hat b_p = \sum_i w_i \hat b_i`, exactly. Options break this,
because the replay reprices them in full. So the portfolio row is
regressed on its own series, and its errors come from that series. Errors
don't add across holdings: their residuals covary.

API sketch
----------
- ``ols(y, X, names, lags=None) -> Regression``: coefficients; classical,
  White and Newey–West covariances; :math:`R^2`, adjusted :math:`R^2`;
  residual sd; :math:`T`; :math:`L`; the condition number.
- ``regress_returns(returns, factors, rate, dimson_lags=0) -> dict[str, Regression]``:
  one regression per column, on common days, in excess of cash.
- ``rolling_regression(y, X, window) -> pd.DataFrame``: β and its
  Newey–West error, indexed by window end.
- ``residual_correlation(residuals) -> (corr, lower, upper)``: Fisher
  :math:`z` bounds.

Limitations
-----------
- Linear and constant within a window. β moves with regimes, which is why
  the rolling view exists.
- The errors are asymptotic: Newey–West undercovers a little in finite
  samples (93% at :math:`\phi = 0.3`, T = 504).
- Fisher intervals are approximate under volatility clustering.
- Factors are whatever ETFs the store holds. A factor-return CSV (e.g. Ken
  French's library, once its terms are checked, D34) is a later option.

Validation plan (tests)
-----------------------
1. **Hand cases.** Coefficients equal the normal equations' and
   ``numpy.polyfit``'s. With one factor, :math:`\hat\beta =
   \widehat{\mathrm{Cov}}/\widehat{\mathrm{Var}}`, matching the Portfolio
   tile, with the raw intercept shifted by :math:`(1-\beta)r/252`.
2. **Invariance.** Under :math:`X \to XA`, fitted values and :math:`R^2` are
   unchanged, and :math:`\hat b` and all three :math:`\hat V` transform by
   :math:`A^{-1}` (checked to 1e-12).
3. **Bartlett.** :math:`\hat S` equals the block-sum form to rounding, and
   is PSD on random inputs. :math:`L = 0` equals White. On i.i.d. data the
   three errors agree within sampling error.
4. **Coverage against the closed forms** (seeded, 3,000 runs, binomial
   tolerance):
   - i.i.d.: all three cover 95%
   - two variance regimes (20% at 9×): classical covers
     :math:`2\Phi(1.96/\sqrt\rho) - 1` = 78.4% (±2.3 points), and White and
     Newey–West 95%
   - AR(1) residuals at :math:`\phi = 0.3`: White's α interval covers 85%,
     Newey–West within [92%, 97.5%]
5. **Dimson.** With a planted lagged response, the plain β is biased by the
   lag's share, and the sum beta recovers the total within its error.
6. **Rolling.** Each window equals a full regression on that slice.
   Perturbing data after :math:`t` leaves :math:`\hat\beta_t` unchanged.
7. **Residual correlation.** Under independence, the Fisher intervals cover
   95%.
8. **Portfolio identity.** With stocks only, :math:`\hat b_p = \sum_i w_i
   \hat b_i` to 1e-12.
9. **Rejections.** A rank-deficient :math:`X`, :math:`T \le p`,
   :math:`L \ge T`, non-finite values, a window under ``MIN_DAYS``.

The page (W2's second step, after this module)
----------------------------------------------
A Regressions view on the Portfolio page, on the same holdings, lookback,
benchmark and rate:
- per-holding table: α a year ± SE, β ± SE, :math:`R^2`, residual vol,
  :math:`T`; the portfolio as the last row
- a rolling-β chart for the selected holding, with its band
- the residual correlation heatmap; it needs a diverging ramp in
  ``theme.py``, a new component token
- optional extra factors, entered as tickers or spreads

R1: any series on any others
----------------------------
**Status: approved 2026-11-30 and built (milestone R1, D120).** The
choice made in review is marked **Review:**, and was kept as proposed.
What building added is in "R1: as built", at the end. The sections from
here on extend W2. W2 regressed holdings on a benchmark; R1 regresses
any stored series on any others. They serve the Regression page (R2) and
the Ratio page's regression card (GR1). The inputs are the aligned changes
of ``data/aligned.py``.

**What stays as it is:** everything above.
- ``ols``, its three covariances and the lag rule are reused unchanged.
- ``design(factors, dimson_lags=q)`` builds the same X as before.
- So the Portfolio's numbers don't change.

**What's new around it:**
- **Raw changes by default.** No cash is subtracted, because a rate's
  change isn't a return. A constant rate subtracted from every price moves
  only α (W2's identity above). So "in excess of cash" is a page option
  (R2), offered when every input is a price.
- **Units.** A β on a price regressor is the target's change per 1% of
  the regressor's: in % for a price target, in points for a rate target.
  A β on a rate regressor is per point of it, which is 100 bp for a yield.

R1: closes at different times
-----------------------------
**The setup.** Take a common factor :math:`F` with independent increments,
and write :math:`F(a, b]` for its increment over :math:`(a, b]`. The
regressor closes at :math:`c_t` (a stock); the target closes
:math:`\delta` hours later (crypto), with :math:`\delta` shorter than the
time to the next close:

.. math::  x_t = F(c_{t-1}, c_t], \qquad
           y_t = \beta\, F(c_{t-1} + \delta,\ c_t + \delta] + \varepsilon_t .

Write :math:`V_t = \mathrm{Var}\, x_t`, and :math:`g_t = \mathrm{Var}\,
F(c_t, c_t + \delta]` for the variance that arrives in the gap after day
:math:`t`'s close. The target's interval overlaps :math:`x_t`'s on
:math:`(c_{t-1} + \delta, c_t]` and :math:`x_{t+1}`'s on
:math:`(c_t, c_t + \delta]`, so

.. math::  \mathrm{Cov}(y_t, x_t) = \beta\,(V_t - g_{t-1}), \qquad
           \mathrm{Cov}(y_t, x_{t+1}) = \beta\, g_t .

**Daily OLS is biased toward zero:**

.. math::  \operatorname{plim} \hat\beta = \frac{\sum_t \beta (V_t - g_{t-1})}{\sum_t V_t}
           = \beta\,(1 - \bar s), \qquad \bar s = E[g] / E[V],

where :math:`\bar s` is the gap's share of the regressor's variance,
averaged over the sample. A Monday's :math:`V` spans the weekend.

**A lead of the regressor recovers β.** The increments are independent,
so :math:`x_t` and :math:`x_{t+1}` are uncorrelated. Regress :math:`y_t`
on both, and the two coefficients tend to :math:`\beta(1 - \bar s)` and
:math:`\beta\bar s`. Their sum is β.
- **It's Dimson's (1979) sum,** the one W2 already uses for stale prices
  above. There the stock reacts late, and the sum needs lags of the market.
  Here the target closes late, and it needs a lead of the regressor.
  Scholes and Williams (1977) is the other classic estimator for the same
  problem.
- **When the regressor closes later** (:math:`\delta < 0`), the roles swap:
  the fix is a lag, :math:`x_{t-1}`.
- **The sum costs precision.** Its error is a little under
  :math:`\sqrt 2` times the plain β's (1.33–1.36 simulated). Each of its
  two coefficients carries the residual noise over the regressor's whole
  variance, and the plain fit's residual is only slightly larger. Over two years at
  :math:`\bar s \approx 0.12`, the plain β's bias is about one of its
  standard errors. So the plain interval undercovers (82% below), while
  the sum's holds (94%).

**The rule, from the closes** (``data/aligned.py``'s :math:`\delta_j`).
For each regressor j:
- :math:`\delta_j \ge` 1 hour: add :math:`x_{j,t+1}`, a lead;
- :math:`\delta_j \le -`1 hour: add :math:`x_{j,t-1}`, a lag;
- otherwise neither. That includes an unknown close on either side.
- Under an hour, the bias is at most :math:`1/33.6 = 3\%` on a uniform
  clock (33.6 hours is a weekday's average share of the week's 168).
  That's far inside β's error over two years, and smaller than the sum's
  cost in precision.
- **The override:** 0–2 leads and 0–2 lags per regressor, by hand.

**Weekly changes shrink the bias about five times.** The gap enters once a
week instead of once a day, so :math:`\operatorname{plim}\hat\beta
\approx \beta(1 - \bar s/5)`. That's exact when every weekday's gap
carries the same variance. The weekly error is about :math:`\sqrt 5`
times the daily one.

**Simulated** for the plan (D118): β = 1.2 over two years, 1,000 runs each.
The factor moves 1% a weekday; crypto adds noise of 2.8% a calendar day,
and is sampled at 20:00 every day against the stock's 16:00. Two clocks
spread the factor's variance:
- **uniform:** evenly over the week's 168 hours, so :math:`\bar s \approx
  0.12`;
- **US hours:** six times the variance per hour from 9:30 to 16:00, with
  quiet weekends, so :math:`\bar s \approx 0.07`.

Each cell is the mean of :math:`\hat\beta`, with how often the Newey–West
95% interval covered 1.2 in brackets:

=========================================  ==============  ==============
method                                     uniform         US hours
=========================================  ==============  ==============
daily, plain                               1.06 (82%)      1.12 (91%)
daily, with the lead (the sum)             1.20 (94%)      1.20 (94%)
weekly, Fridays                            1.16 (91%)      1.17 (92%)
crypto's own returns, joined               0.72 (1%)       1.05 (77%)
=========================================  ==============  ==============

Re-run for this docstring on the uniform clock: 1.05, 1.19 and 1.17
(Monte Carlo errors 0.005–0.011), against :math:`\beta(1 - \bar s) =
1.057` and :math:`\beta(1 - \bar s/5) = 1.171`.

**Rows and dates:**
- **What a row reads:** :math:`y_t` and :math:`x_{j,t+k}`, for each
  included offset k. The first rows (as many as the largest lag) and the
  last (as many as the largest lead) lack values, so they're dropped. A
  lead costs the full fit its last day.
- **The full fit** labels each row by its target's date :math:`t`.
- **The rolling chart** labels each window by the latest date any of its
  rows reads. With a lead, that's the date after its last target date. So
  a rolling β is still what was knowable on its date (W2's causality).

**The sums.** Each regressor's coefficients, its shifts included, are
reported as their sum. The error is :math:`\sqrt{\mathbf 1^\top \hat V
\mathbf 1}` over its block, from ``Regression.total``: the Portfolio's
Dimson sum.

R1: rolling β and R²
--------------------
- **New columns:** ``rolling_regression`` gains each window's
  :math:`R^2` and residual sd (``r2``, ``residual sd``).
- **Windows:** 63, 126 (the default) or 252 observations, never under 60.
  On weekly data, 60 weeks leave about 45 windows from two years.
- **The band is pointwise:** :math:`\hat\beta_t \pm 1.96\,\mathrm{SE}` is
  each date's own interval, not a band the whole path stays inside.
- **R² under no relation.** Suppose the slopes are all zero and the errors
  are normal, with :math:`p` columns including the constant. Then
  :math:`\mathrm{ESS}/\sigma^2 \sim \chi^2_{p-1}` and
  :math:`\mathrm{RSS}/\sigma^2 \sim \chi^2_{W-p}`, independent. So
  :math:`R^2 \sim \mathrm{Beta}\bigl(\tfrac{p-1}{2}, \tfrac{W-p}{2}\bigr)`,
  with mean :math:`(p-1)/(W-1)`. At W = 126 that's 0.008 with one
  regressor, and 0.016 with its lead. A dashed line marks it, so a small
  :math:`R^2` reads against what noise gives.

R1: residual diagnostics
------------------------
Each comes with what it means and what to do about it.

**1. A missing lead or lag.** For each regressor j and each
:math:`k = -2, \dots, +2`, the residuals' correlation with its shifted
changes, :math:`r_{jk} = \mathrm{corr}(\hat e_t, x_{j,t+k})`. A bar
outside the band at :math:`k = +1` means a lead is missing. It's the check
of "closes at different times" on the data itself.
- **Zero by construction:** a shift that's already a column of X has
  :math:`r = 0` exactly, by OLS's orthogonality. That includes
  :math:`k = 0`.
- **The band.** Suppose no relation remains, and the products
  :math:`u_t = \hat e_t \tilde x_{t+k}` are serially uncorrelated
  (:math:`\tilde x` demeaned). Then :math:`\mathrm{Var}\sum u_t = \sum
  E[u_t^2]`, so

  .. math::  \mathrm{se}(r_{jk}) = \frac{\sqrt{\sum_t \hat e_t^2\, \tilde x_{t+k}^2}}
             {\sqrt{\sum_t \hat e_t^2 \sum_t \tilde x_{t+k}^2}} .

  With independence and constant variance, this is about
  :math:`1/\sqrt T`, the plan's band. But when the residual and the
  regressor share a variance process, :math:`E[\hat e^2 x^2] > E[\hat
  e^2]\,E[x^2]` (W2's ρ), and :math:`1/\sqrt T` is too narrow.
- **Simulated:** a shared GARCH(1,1) variance, with α = 0.08 and β = 0.90,
  T = 500 and 3,000 runs, no lead in truth. At k = +1 the
  :math:`\pm 1.96/\sqrt T` band rejects 7.9% at a nominal 5%. The robust
  band rejects 5.1%.

**2. Autocorrelation.** :math:`\hat\rho_1, \dots, \hat\rho_m`, with m = 10
for daily data and 5 for weekly or monthly. The regressors are exogenous,
so no degrees of freedom are lost to fitted ARMA terms.
- **Ljung–Box,** :math:`Q_{LB} = T(T+2)\sum_{k=1}^{m} \hat\rho_k^2/(T-k)`
  on :math:`\chi^2_m`, assumes i.i.d. residuals under the null.
- **Under volatility clustering it doesn't hold.** Take the null to be
  that :math:`e_t` is a martingale difference. Then :math:`T^{-1/2}\sum_t
  e_t e_{t-k} \to N\bigl(0, E[e_t^2 e_{t-k}^2]\bigr)`, so :math:`\sqrt T
  \hat\rho_k` has variance :math:`\tau_k = E[e_t^2 e_{t-k}^2]/\sigma^4`.
  That's 1 for i.i.d. errors, and more when calm and wild days cluster.
- **The robust form** divides each term by its own variance:

  .. math::  \tilde Q = T \sum_{k=1}^{m} \frac{\hat\rho_k^2}{\hat\tau_k}, \qquad
             \hat\tau_k = \frac{T \sum_{t > k} \hat e_t^2\, \hat e_{t-k}^2}{\bigl(\sum_t \hat e_t^2\bigr)^2} .

  It's :math:`\chi^2_m` under the null when the :math:`\hat\rho_k` are
  asymptotically uncorrelated across k. Symmetric shocks give that, as
  in GARCH with normal innovations.
- **Simulated:** the residuals of a regression, T = 500, m = 10, 2,000
  runs, rejection rates at 5%:

  ================================================  ==========  =============
  the residuals                                     Ljung–Box   robust Q̃
  ================================================  ==========  =============
  i.i.d.                                            5.9%        5.9%
  GARCH(1,1), α 0.08, β 0.90, no autocorrelation    14.3%       5.9%
  AR(1), φ = 0.15 (power)                           60.2%       57.8%
  ================================================  ==========  =============

  So plain Ljung–Box would report volatility clustering as autocorrelation
  about one time in seven, and the robust form costs almost no power.

**Review (B), approved as written:** robust forms for both checks: the
band in 1, and :math:`\tilde Q` as the verdict in 2, with Ljung–Box shown
beside it. The plan (D118) had written the plain forms,
:math:`1.96/\sqrt T` and Ljung–Box alone. Crypto's and stocks' residuals
cluster, so the robust forms are the honest ones.

**3. Volatility clustering: ARCH-LM** (Engle 1982). Regress
:math:`\hat e_t^2` on a constant and :math:`\hat e_{t-1}^2, \dots, \hat
e_{t-5}^2`; then :math:`LM = (T - 5)R^2` on :math:`\chi^2_5`. When it
rejects, the classical error is wrong in the way W2 derived (ρ > 1). That's
why Newey–West is the default, and why 1 and 2 use their robust forms.

**4. Tails.** Anderson–Darling and Jarque–Bera
(``data/return_distribution.py``) on the standardized residuals
:math:`\hat e_t/s`, plus the count beyond ±3 against the normal's 0.27%
of T. Fat tails don't bias β, but they widen any prediction. Under
clustering these test the pooled residuals, as HRH's caveat says.

**5. Influence.** For each coefficient, the five rows that move it most
when dropped, each with its date and the coefficient without it. Dropping
row i changes :math:`X^\top X` by :math:`-x_i x_i^\top`, and
Sherman–Morrison gives

.. math::  \mathrm{DFBETA}_i = \hat b - \hat b_{(i)}
           = \frac{(X^\top X)^{-1} x_i\, \hat e_i}{1 - h_{ii}} .

With :math:`X = QR`, row i is :math:`x_i^\top = q_i^\top R`. So
:math:`(X^\top X)^{-1}x_i = R^{-1}q_i` and :math:`h_{ii} = \|q_i\|^2`, and
nothing is refitted.
- A regressor's sum moves by the sum of its block's DFBETAs.
- A row with :math:`h_{ii} = 1` determines a coefficient alone, so it has
  no DFBETA (NaN).
- A crash day can carry a β, and this card shows which day.

**6. Stability.** Each sum on the first and second halves, with
:math:`z = (b_1 - b_2)/\sqrt{\mathrm{se}_1^2 + \mathrm{se}_2^2}`, using
Newey–West errors and taking the halves as independent. Chow's and
Andrews' break tests come later.

**7. Collinearity.** Each regressor's :math:`\mathrm{VIF}_j = 1/(1 -
R_j^2)`, where :math:`R_j^2` comes from regressing column j on the others
and the constant. Equivalently, it's the j-th diagonal of the inverse
correlation matrix of the non-constant columns.

**Found while deriving: W2's condition number depends on units.** For
:math:`X = [\mathbf 1, x]` with :math:`\bar x = 0` and sd :math:`\sigma`,
:math:`X^\top X = T\,\mathrm{diag}(1, \sigma^2)`, so :math:`\kappa =
1/\sigma`. That's 100 for a 1% daily return, with nothing collinear. So
the page shows Belsley, Kuh and Welsch's scaled form, each column divided
by its norm first. It's 1 for orthogonal columns. W2's ``condition`` field
stays as it is; no page shows it.

R1: several regressors, and the Blume line
------------------------------------------
- **Up to four regressors,** each with its shifts. Four is the page's
  limit; the math has none.
- **Spreads read as tilts** (W2's invariance, :math:`X \to XA`). QQQ − SPY
  is the growth tilt beyond the market, and it lowers the VIFs.
- **Mixed units are fine:** a price, a yield and the dollar can sit in one
  regression, each coefficient in its own unit.
- **The Blume-adjusted β** (settled at approval, decision 6):
  :math:`0.67\hat\beta + 0.33`, with error :math:`0.67\,\mathrm{SE}`, for a
  single price regressor (its sum, with its shifts).
  - Blume (1971, 1975) found NYSE betas drifting toward 1. These weights
    are that era's average, and Godel and Bloomberg show them.
  - For anything else they're a convention, not an estimate, and the label
    says so.

R1: API sketch
--------------
- **``design(factors, dimson_lags=0, shifts=None)``.** ``shifts`` maps a
  column to its offsets k, from −2 to +2. Offset 0 is always included.
  - A lead (+1) is named ``"SPY (t+1)"``, by a new ``lead_name``; a lag
    (−1) is ``"SPY (t-1)"``, by ``lag_name``.
  - ``dimson_lags=q`` is ``shifts={first: (-1, ..., -q)}``, and builds
    W2's X.
- **``automatic_shifts(target_close, closes, dates)``** returns the offsets
  for each regressor: the rule above.
- **``rolling_regression``** adds ``r2`` and ``residual sd``. It labels
  each window by the latest date its rows read, ``asof``, which is W2's
  index when there are no leads.
- **``Regression.condition_scaled``,** beside W2's ``condition``.
- **``diagnostics(fit, X, changes, frequency) -> Diagnostics``:** 1–7
  above.
- **``blume(beta, se) -> (adjusted, se)``.**
- **``data.stats.chi2_sf``** gives the χ² tails.

R1: validation plan (tests)
---------------------------
1. **W2 unchanged:** its tests pass as they are. ``dimson_lags=q`` and
   the equivalent shifts build the same X.
2. **The rule:**
   - a lead when the target closes at least an hour later;
   - a lag when it closes at least an hour earlier;
   - neither under an hour, or with an unknown close;
   - none when the answer differs between dates.
3. **Rows and dates:**
   - the right rows are dropped;
   - the full fit is labelled by the target's dates;
   - with a lead, a rolling window is labelled one date later, and
     perturbing data after its label leaves it unchanged.
4. **The asynchrony, simulated** (seeded, with binomial tolerances):
   - the plain β's mean is within error of :math:`\beta(1 - \bar s)`;
   - the sum's mean is within error of β, and its Newey–West interval
     covers within [92%, 97.5%];
   - the weekly β's mean is within error of :math:`\beta(1 - \bar s/5)`.
   The factor is simulated by segment (each day's gap, then the rest of
   the day), not hour by hour, so the test stays fast.
5. **Simple and log,** through ``data/aligned.py``: the ratio of the two
   betas matches its formula.
6. **Rolling:**
   - each window's :math:`R^2` and residual sd equal a full fit on that
     slice;
   - under no relation, the windows' mean :math:`R^2` is within error of
     :math:`(p-1)/(W-1)`.
7. **Diagnostics:**
   - :math:`\tilde Q` and Ljung–Box hold their level on i.i.d. residuals;
   - under GARCH residuals without autocorrelation, :math:`\tilde Q` holds
     its level and Ljung–Box overrejects;
   - both reject a planted AR(1);
   - ARCH-LM holds its level on i.i.d. residuals and rejects GARCH;
   - the cross-correlation flags a planted missing lead, and its band
     holds its level under a shared GARCH variance;
   - each DFBETA equals a refit without that row, to 1e-10;
   - VIF equals :math:`1/(1 - R_j^2)` from the auxiliary regressions;
   - the scaled condition number is 1 for orthogonal columns.
8. **Blume,** by hand.
9. **Rejections:**
   - fewer than 60 observations;
   - offsets outside −2…+2;
   - more autocorrelation lags than observations allow.

R1: papers
----------
Each joins the canon before the module ships, with its DOI checked (D58).
- **In the canon already,** gaining this module in ``lives_in``: Ljung
  and Box (1978); Engle (1982).
- **New:**
  - Scholes and Williams (1977) and Dimson (1979), on asynchronous prices;
  - Newey and West (1994), the lag rule W2 already uses;
  - Belsley, Kuh and Welsch (1980), on DFBETA, VIF and the scaled
    condition number;
  - Blume (1971, 1975), the adjusted β;
  - Working (1960), on changes of averages (``data/aligned.py``);
  - for Review B, Lobato, Nankervis and Savin (2001), on the robust
    portmanteau. Diebold (1986) proposed the same correction under ARCH,
    in conference proceedings, so it may have no DOI. The canon's rule
    decides between them.

R1: as built (2026-11-30)
-------------------------
**The API, as it came out:**
- **``regress_aligned(aligned, shifts=None) -> AlignedFit``** fits
  ``data/aligned.py``'s changes. An ``AlignedFit`` holds the fit, y, X,
  each regressor's columns (``blocks``) and ``asof``.
  - ``.sum(regressor)`` gives the sum over a regressor's shifts, with its
    error.
  - ``.rolling(window)`` runs the rolling fit with every sum, labelled by
    ``asof``.
- **``diagnostics(result)``** takes that ``AlignedFit``, in place of the
  sketch's ``(fit, X, changes, frequency)``: it carries all four. Each
  check is also its own function: ``cross_correlation``, ``portmanteau``,
  ``arch_lm``, ``dfbetas`` with ``influence``, ``halves`` and ``vif``.
- **Influence and stability are per regressor,** on its sum. That's the
  coefficient itself when it has no shifts.
- **``rolling_regression``** takes ``asof`` and ``totals`` as keywords, so
  every W2 call reads as before. ``read_through`` gives ``asof``; ``blocks``
  and ``shift_name`` name the columns; ``noise_r2`` draws the dashed line.
- **Changes to W2:** ``design``'s validation now also refuses a
  non-integer ``dimson_lags``. ``Regression`` gains ``condition_scaled``,
  with a default, so code that builds one by position still works.
  Nothing else in W2 changed, and ``tests/test_regression.py`` is untouched.

**Checks** (``tests/test_regression_aligned.py``, 27 tests, about 15
seconds):
- **The asynchrony,** simulated by segment, 1,000 runs of two years. The
  plain β's mean, the sum's and the weekly β's are each within three
  Monte Carlo errors of :math:`\beta(1 - \bar s)`, β and
  :math:`\beta(1 - \bar s/5)`. The sum's Newey–West interval covers inside
  [92%, 97.5%].
- **Simple against log,** on 100,000 lognormal pairs: the ratio of the
  betas is 1.0158 against the formula's 1.0159 (sd 0.0014 across seeds).
- **Levels,** within binomial bounds, 600 runs each:
  - :math:`\tilde Q` and Ljung–Box on i.i.d. residuals;
  - :math:`\tilde Q` under GARCH, where Ljung–Box overrejects;
  - ARCH-LM on i.i.d. residuals;
  - the cross-correlation band under a shared GARCH variance.
- **Power:**
  - ARCH-LM rejects the plan's GARCH(1,1) 86% of the time at T = 500
    (the test asks for 70%);
  - both portmanteaus reject an AR(1) with φ = 0.3.
- **Exact identities:** DFBETA against refits (1e-10), VIF against the
  auxiliary regressions, and the scaled condition number of an orthogonal
  design (1).

**Papers** (D58, Crossref-checked 2026-11-30):
- **Added to the canon:** Scholes and Williams (1977), Dimson (1979),
  Blume (1971, 1975), Newey and West (1994), Belsley, Kuh and Welsch (1980),
  Lobato, Nankervis and Savin (2001), and Working (1960) (for
  ``data/aligned.py``).
- **Already there, now living here too:** Ljung and Box (1978); Engle
  (1982).
- **Diebold (1986) isn't added:** it has no DOI.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from statistics import NormalDist

import numpy as np
import pandas as pd

from quant_hub.data.aligned import Aligned, Close, gap_hours
from quant_hub.data.return_distribution import Frequency, anderson_darling, jarque_bera
from quant_hub.data.stats import chi2_sf
from quant_hub.models.portfolio import MIN_DAYS, TRADING_DAYS

CLASSICAL, WHITE, NEWEY_WEST = "classical", "white", "newey-west"
METHODS = (CLASSICAL, WHITE, NEWEY_WEST)
ALPHA = "alpha"
ROLLING_WINDOW = 126
"""Default rolling window: half a year of sessions (module docstring)."""
ROLLING_WINDOWS = (63, 126, 252)
"""The rolling windows a page offers (R1: rolling β and R²)."""
MAX_SHIFT = 2
"""The furthest lead or lag a regressor takes (R1: the override)."""
SHIFT_HOURS = 1.0
"""The gap between closes from which a lead or lag is added (R1: the rule)."""
CROSS_OFFSETS = (-2, -1, 0, 1, 2)
"""The offsets k of diagnostic 1, corr(ê_t, x_{t+k})."""
ACF_LAGS = {Frequency.DAY: 10, Frequency.WEEK: 5, Frequency.MONTH: 5}
"""m, the autocorrelations diagnostic 2 tests, by frequency."""
ARCH_LAGS = 5
"""The squared-residual lags of ARCH-LM (diagnostic 3)."""
INFLUENTIAL = 5
"""How many of the most influential rows diagnostic 5 lists."""
BLUME_SLOPE, BLUME_PRIOR = 0.67, 0.33
"""The Blume-adjusted β, 0.67β + 0.33 (R1: the Blume line)."""
BEYOND_3 = math.erfc(3.0 / math.sqrt(2.0))
"""A normal's share beyond ±3 sd, 0.27% (diagnostic 4)."""
_EXACT = 1.0 - 1e-12

Z95 = NormalDist().inv_cdf(0.975)
"""The two-sided 95% normal quantile, 1.96: every interval on the page."""


@dataclass(frozen=True)
class Regression:
    """One OLS fit (module docstring). Coefficients and errors are daily."""

    names: tuple[str, ...]
    coef: np.ndarray
    covariance: dict[str, np.ndarray]     # by method: classical, white, newey-west
    lags: int                             # Newey–West L
    observations: int                     # T
    r2: float
    r2_adjusted: float
    residual_sd: float                    # s, daily
    condition: float                      # of X, as it is (unit-dependent)
    residuals: pd.Series
    condition_scaled: float = float("nan")  # of X with unit-length columns (R1)

    def standard_errors(self, method: str = NEWEY_WEST) -> np.ndarray:
        if method not in self.covariance:
            raise ValueError(f"method must be one of {METHODS}, not {method!r}")
        return np.sqrt(np.clip(np.diag(self.covariance[method]), 0.0, None))

    def value(self, name: str) -> float:
        return float(self.coef[self._index(name)])

    def error(self, name: str, method: str = NEWEY_WEST) -> float:
        return float(self.standard_errors(method)[self._index(name)])

    def total(self, names: tuple[str, ...], method: str = NEWEY_WEST) -> tuple[float, float]:
        """A sum of coefficients and its error, sqrt(1' V 1) over them: the
        Dimson sum beta (module docstring)."""
        idx = [self._index(n) for n in names]
        block = self.covariance[method][np.ix_(idx, idx)]
        return float(self.coef[idx].sum()), math.sqrt(max(float(block.sum()), 0.0))

    @property
    def alpha_annual(self) -> float:
        return TRADING_DAYS * self.value(ALPHA)

    def alpha_error_annual(self, method: str = NEWEY_WEST) -> float:
        return TRADING_DAYS * self.error(ALPHA, method)

    @property
    def residual_vol_annual(self) -> float:
        return self.residual_sd * math.sqrt(TRADING_DAYS)

    def _index(self, name: str) -> int:
        try:
            return self.names.index(name)
        except ValueError:
            raise KeyError(f"no coefficient {name!r}; have {self.names}") from None


def newey_west_lags(observations: int) -> int:
    """L = floor(4 (T/100)^(2/9)): Newey and West (1994)'s plug-in rate."""
    if observations < 1:
        raise ValueError("observations must be positive")
    return int(math.floor(4.0 * (observations / 100.0) ** (2.0 / 9.0)))


def ols(y, X, names: tuple[str, ...] | None = None, lags: int | None = None,
        index: pd.Index | None = None) -> Regression:
    """OLS of ``y`` on the columns of ``X`` with all three covariances
    (module docstring). ``X`` carries its own constant column; ``lags``
    defaults to the plug-in rate."""
    y = np.asarray(y, dtype=float)
    X = np.asarray(X, dtype=float)
    if y.ndim != 1 or X.ndim != 2 or X.shape[0] != len(y):
        raise ValueError("y must be a vector and X a matrix with one row per observation")
    T, p = X.shape
    if T <= p:
        raise ValueError(f"{T} observations can't fit {p} coefficients")
    if not (np.isfinite(y).all() and np.isfinite(X).all()):
        raise ValueError("y and X must be finite")
    names = tuple(names) if names is not None else tuple(f"x{j}" for j in range(p))
    if len(names) != p:
        raise ValueError(f"{len(names)} names for {p} columns")
    L = newey_west_lags(T) if lags is None else int(lags)
    if not 0 <= L < T:
        raise ValueError(f"Newey–West lags must be in [0, {T}), not {L}")

    coef, _ssr, rank, singular = np.linalg.lstsq(X, y, rcond=None)
    if rank < p:
        raise ValueError(f"the regressors are collinear (rank {rank} of {p}): a factor is "
                         "repeated, or constant beside the intercept")
    residuals = y - X @ coef
    ssr = float(residuals @ residuals)
    s2 = ssr / (T - p)

    # (X'X)^-1 from X = QR without forming X'X: R^-1 R^-T.
    r_inverse = np.linalg.inv(np.linalg.qr(X, mode="r"))
    bread = r_inverse @ r_inverse.T
    g = X * residuals[:, None]
    gamma0 = g.T @ g
    S = gamma0.copy()
    for lag in range(1, L + 1):
        gamma = g[lag:].T @ g[:-lag]
        S += (1.0 - lag / (L + 1.0)) * (gamma + gamma.T)
    small_sample = T / (T - p)
    covariance = {
        CLASSICAL: s2 * bread,
        WHITE: small_sample * bread @ gamma0 @ bread,
        NEWEY_WEST: small_sample * bread @ S @ bread,
    }
    centered = y - y.mean()
    tss = float(centered @ centered)
    r2 = 1.0 - ssr / tss if tss > 0 else float("nan")
    r2_adjusted = 1.0 - (1.0 - r2) * (T - 1) / (T - p)
    scaled = np.linalg.svd(X / np.linalg.norm(X, axis=0), compute_uv=False)
    return Regression(names, coef, covariance, L, T, r2, r2_adjusted, math.sqrt(s2),
                      float(singular[0] / singular[-1]),
                      pd.Series(residuals, index=index if index is not None else pd.RangeIndex(T)),
                      float(scaled[0] / scaled[-1]))


def design(factors: pd.DataFrame, dimson_lags: int = 0,
           shifts: Mapping[str, Sequence[int]] | None = None) -> pd.DataFrame:
    """X with its constant first, then the factors, then shifted copies:
    lags of the first factor (the benchmark) for the Dimson sum beta
    (``dimson_lags``, W2), or any factor's leads and lags (``shifts``, R1:
    offsets k from -2 to +2, the column :math:`x_{t+k}`). Rows that lack a
    shifted value are dropped, so each row keeps its target's date."""
    offsets = _offsets(factors, dimson_lags, shifts)
    columns = {ALPHA: pd.Series(1.0, index=factors.index)}
    columns.update({str(name): factors[name] for name in factors.columns})
    for name, ks in offsets.items():
        for k in ks:
            columns[shift_name(name, k)] = factors[name].shift(-k)
    first, last = _edges(offsets)
    return pd.DataFrame(columns).iloc[first:len(factors.index) - last]


def read_through(factors: pd.DataFrame, dimson_lags: int = 0,
                 shifts: Mapping[str, Sequence[int]] | None = None) -> pd.DatetimeIndex:
    """For each row of ``design``'s X, the latest date it reads: its
    target's date, or later with a lead (R1, "Rows and dates"). Rolling
    windows are labelled by it, so they stay causal."""
    first, last = _edges(_offsets(factors, dimson_lags, shifts))
    return factors.index[first + last:]


def blocks(factors: pd.DataFrame, shifts: Mapping[str, Sequence[int]] | None = None
           ) -> dict[str, tuple[str, ...]]:
    """Each factor's columns in ``design``'s X: itself, then its shifts. Its
    sum is ``Regression.total`` over them."""
    offsets = _offsets(factors, 0, shifts)
    return {str(name): (str(name), *(shift_name(name, k) for k in offsets.get(name, ())))
            for name in factors.columns}


def lag_name(factor: str, lag: int) -> str:
    return f"{factor} (t-{lag})"


def lead_name(factor: str, lead: int) -> str:
    return f"{factor} (t+{lead})"


def shift_name(factor: str, offset: int) -> str:
    """The column :math:`x_{t+k}`: a lead for k > 0, a lag for k < 0."""
    if offset == 0:
        return str(factor)
    return lead_name(factor, offset) if offset > 0 else lag_name(factor, -offset)


def _offsets(factors: pd.DataFrame, dimson_lags: int,
             shifts: Mapping[str, Sequence[int]] | None) -> dict[str, tuple[int, ...]]:
    """The validated shifts, each factor's lags first, then its leads."""
    if isinstance(dimson_lags, bool) or not isinstance(dimson_lags, (int, np.integer)) \
            or dimson_lags < 0:
        raise ValueError("dimson_lags must be a whole number, not negative")
    if factors.shape[1] == 0:
        raise ValueError("at least one factor is needed")
    if dimson_lags and shifts:
        raise ValueError("give dimson_lags or shifts, not both")
    if dimson_lags:
        return {factors.columns[0]: tuple(-j for j in range(1, dimson_lags + 1))}
    out = {}
    for name, ks in (shifts or {}).items():
        if name not in factors.columns:
            raise ValueError(f"shifts name {name!r}, which isn't a factor; have {list(factors.columns)}")
        chosen = set()
        for k in ks:
            if isinstance(k, bool) or not isinstance(k, (int, np.integer)) \
                    or not -MAX_SHIFT <= k <= MAX_SHIFT:
                raise ValueError(f"{name}: offsets run from -{MAX_SHIFT} to +{MAX_SHIFT}, not {k!r}")
            if k:
                chosen.add(int(k))
        if chosen:
            out[name] = tuple(sorted(chosen, key=lambda k: (k > 0, abs(k))))
    return out


def _edges(offsets: dict[str, tuple[int, ...]]) -> tuple[int, int]:
    """How many rows the lags cost at the start, and the leads at the end."""
    ks = [k for group in offsets.values() for k in group]
    return max((-k for k in ks if k < 0), default=0), max((k for k in ks if k > 0), default=0)


def regress_returns(returns: pd.DataFrame, factors: pd.DataFrame, rate: float, *,
                    dimson_lags: int = 0, lags: int | None = None) -> dict[str, Regression]:
    """Each column of ``returns`` on ``factors``, both daily simple returns,
    in excess of cash at ``rate``/252 a day, on their common days."""
    if not math.isfinite(rate):
        raise ValueError("rate must be finite")
    common = returns.index.intersection(factors.index)
    returns, factors = returns.loc[common], factors.loc[common]
    if returns.isna().any().any() or factors.isna().any().any():
        raise ValueError("returns and factors must be complete on their common days")
    cash = rate / TRADING_DAYS
    X = design(factors - cash, dimson_lags)
    if len(X) < MIN_DAYS:
        raise ValueError(f"{len(X)} common days; a regression needs {MIN_DAYS}")
    names = tuple(X.columns)
    return {str(column): ols(returns.loc[X.index, column] - cash, X.to_numpy(), names, lags,
                             index=X.index)
            for column in returns.columns}


def rolling_regression(y: pd.Series, X: pd.DataFrame, window: int = ROLLING_WINDOW,
                       total: tuple[str, ...] = (), *, asof: pd.Index | None = None,
                       totals: Mapping[str, Sequence[str]] | None = None) -> pd.DataFrame:
    """Each coefficient over the ``window`` days ending at each date, with
    its Newey–West error (``<name> se``): causal, as the module docstring says.
    With ``total``, also the sum of those coefficients (``total``, ``total se``),
    e.g. the Dimson sum beta.

    R1 adds each window's ``r2`` and ``residual sd``; ``totals``, several
    sums by label (``<label> sum``, ``<label> sum se``); and ``asof``, the
    latest date each row reads (``read_through``), which labels the windows.
    Without it they're labelled by ``y``'s index, as in W2."""
    if window < MIN_DAYS:
        raise ValueError(f"a rolling window needs at least {MIN_DAYS} days, not {window}")
    if len(y) != len(X) or not y.index.equals(X.index):
        raise ValueError("y and X must share their index")
    if len(y) < window:
        raise ValueError(f"{len(y)} days are fewer than the {window}-day window")
    labels = y.index if asof is None else pd.Index(asof)
    if len(labels) != len(y):
        raise ValueError(f"asof has {len(labels)} dates for {len(y)} rows")
    totals = {str(label): tuple(group) for label, group in (totals or {}).items()}
    names = tuple(X.columns)
    values, targets = X.to_numpy(dtype=float), y.to_numpy(dtype=float)
    lags = newey_west_lags(window)
    rows = []
    for end in range(window, len(y) + 1):
        fit = ols(targets[end - window:end], values[end - window:end], names, lags)
        rows.append([*fit.coef, *fit.standard_errors(NEWEY_WEST),
                     *(fit.total(total) if total else ()),
                     *(v for group in totals.values() for v in fit.total(group)),
                     fit.r2, fit.residual_sd])
    columns = [*names, *(f"{name} se" for name in names), *(("total", "total se") if total else ()),
               *(c for label in totals for c in (f"{label} sum", f"{label} sum se")),
               "r2", "residual sd"]
    return pd.DataFrame(rows, index=labels[window - 1:], columns=columns)


def noise_r2(columns: int, observations: int) -> float:
    """The mean :math:`R^2` when no relation exists, :math:`(p-1)/(W-1)`,
    with ``columns`` = p counting the constant (R1: rolling β and R²)."""
    if columns < 1 or observations <= columns:
        raise ValueError(f"{observations} observations can't fit {columns} columns")
    return (columns - 1) / (observations - 1)


def blume(beta: float, se: float) -> tuple[float, float]:
    """The Blume-adjusted β and its error: :math:`0.67\\hat\\beta + 0.33`,
    :math:`0.67\\,\\mathrm{SE}`. A convention, not an estimate (R1)."""
    return BLUME_SLOPE * beta + BLUME_PRIOR, BLUME_SLOPE * se


# --------------------------------------------------------------------------
# R1: any series on any others
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class AutoShift:
    """The rule's answer for one regressor (R1: "The rule, from the closes")."""

    offsets: tuple[int, ...]       # (1,) a lead, (-1,) a lag, () neither
    gap_hours: float | None        # the median δ; None when a close is unknown
    reason: str


def automatic_shifts(target_close: Close | None, closes: Mapping[str, Close | None],
                     dates) -> dict[str, AutoShift]:
    """Each regressor's lead or lag from the closes, checked on every date:
    a lead when the target closes at least ``SHIFT_HOURS`` later, a lag when
    it closes that much earlier, otherwise neither."""
    dates = pd.DatetimeIndex(dates)
    if len(dates) == 0:
        raise ValueError("the rule needs the window's dates")
    out = {}
    for name, close in closes.items():
        if target_close is None or close is None:
            whose = "the target's" if target_close is None else "its"
            out[name] = AutoShift((), None, f"{whose} close isn't known: no automatic lead or lag")
            continue
        delta = gap_hours(target_close, close, dates)
        answer = np.where(delta >= SHIFT_HOURS, 1, np.where(delta <= -SHIFT_HOURS, -1, 0))
        typical = float(np.median(delta))
        if len(set(answer.tolist())) > 1:
            out[name] = AutoShift((), typical, "the closes' order changes within the window: "
                                               "no automatic lead or lag")
        elif answer[0] == 1:
            out[name] = AutoShift((1,), typical, f"closes {typical:.1f} h before the target: a lead")
        elif answer[0] == -1:
            out[name] = AutoShift((-1,), typical, f"closes {-typical:.1f} h after the target: a lag")
        else:
            out[name] = AutoShift((), typical, "closes within an hour of the target: no lead or lag")
    return out


@dataclass(frozen=True)
class AlignedFit:
    """A regression of ``data/aligned.py``'s changes: the target on the
    regressors with their shifts."""

    aligned: Aligned
    fit: Regression
    y: pd.Series
    X: pd.DataFrame
    blocks: dict[str, tuple[str, ...]]     # each regressor's columns
    asof: pd.DatetimeIndex                 # the latest date each row reads
    shifts: dict[str, tuple[int, ...]]     # each regressor's offsets
    factors: pd.DataFrame                  # each regressor's changes, unshifted (R2: spreads)

    @property
    def regressors(self) -> tuple[str, ...]:
        """The regressors as fitted: the aligned ones, or spreads built from them."""
        return tuple(str(name) for name in self.factors.columns)

    def sum(self, regressor: str, method: str = NEWEY_WEST) -> tuple[float, float]:
        """A regressor's coefficients summed over its shifts, and the error."""
        try:
            group = self.blocks[regressor]
        except KeyError:
            raise KeyError(f"no regressor {regressor!r}; have {tuple(self.blocks)}") from None
        return self.fit.total(group, method)

    def rolling(self, window: int = ROLLING_WINDOW) -> pd.DataFrame:
        """Rolling coefficients, each regressor's sum, R² and residual sd,
        labelled by the latest date each window reads."""
        return rolling_regression(self.y, self.X, window, asof=self.asof, totals=self.blocks)


def regress_aligned(aligned: Aligned, shifts: Mapping[str, Sequence[int]] | None = None,
                    lags: int | None = None, factors: pd.DataFrame | None = None) -> AlignedFit:
    """OLS of the target's changes on the regressors' and their shifts, with
    W2's three covariances. Needs ``MIN_DAYS`` observations at any frequency.

    ``factors`` replaces the aligned regressors with columns built from them
    on the same calendar, such as a spread QQQ − SPY (R2); by default they're
    the aligned regressors' changes."""
    if factors is None:
        factors = aligned.changes[list(aligned.regressors)]
    elif not factors.index.equals(aligned.changes.index):
        raise ValueError("factors must be on the aligned calendar")
    elif aligned.target in factors.columns or factors.columns.has_duplicates:
        raise ValueError("each factor needs a name of its own, not the target's")
    X = design(factors, shifts=shifts)
    if len(X) < MIN_DAYS:
        raise ValueError(f"{len(X)} observations; a regression needs {MIN_DAYS}")
    y = aligned.changes[aligned.target].loc[X.index]
    fit = ols(y.to_numpy(), X.to_numpy(), tuple(X.columns), lags, index=X.index)
    offsets = _offsets(factors, 0, shifts)
    return AlignedFit(aligned, fit, y, X, blocks(factors, shifts),
                      read_through(factors, shifts=shifts),
                      {str(name): offsets.get(name, ()) for name in factors.columns}, factors)


def added_variable(result: AlignedFit, column: str) -> tuple[np.ndarray, np.ndarray]:
    """The scatter behind one coefficient (R2, Frisch–Waugh–Lovell): the
    column and the target, each with every other column of X taken out
    (their OLS residuals). Regressing the second on the first gives exactly
    the column's coefficient, with the full fit's residuals."""
    names = list(result.X.columns)
    if column == ALPHA or column not in names:
        raise ValueError(f"no regressor column {column!r}; have {names[1:]}")
    X = result.X.to_numpy(dtype=float)
    j = names.index(column)
    others = np.delete(X, j, axis=1)
    y = result.y.to_numpy(dtype=float)

    def residual(v: np.ndarray) -> np.ndarray:
        return v - others @ np.linalg.lstsq(others, v, rcond=None)[0]

    return residual(X[:, j]), residual(y)


def excess_alpha(alpha: float, price_beta: float, cash: float) -> float:
    """α in excess of a constant cash rate ``cash`` per period, from the raw
    fit (W2's identity): :math:`\\alpha - (1 - \\sum \\beta_\\text{price})c`,
    where ``price_beta`` sums the price regressors' coefficients over their
    shifts. Exact when the target is a price; no refit."""
    return alpha - (1.0 - price_beta) * cash


@dataclass(frozen=True)
class CrossCorrelation:
    """Diagnostic 1 for one regressor: corr(ê_t, x_{t+k}) with robust errors."""

    regressor: str
    offsets: tuple[int, ...]
    r: np.ndarray
    se: np.ndarray
    in_design: tuple[bool, ...]    # this shift is a column of X, so r = 0

    def outside(self) -> tuple[int, ...]:
        """The offsets whose correlation is beyond its 95% band."""
        return tuple(k for k, r, se, used in zip(self.offsets, self.r, self.se, self.in_design)
                     if not used and abs(r) > Z95 * se)


@dataclass(frozen=True)
class Portmanteau:
    """Diagnostic 2: the residuals' autocorrelations, the robust Q̃ (the
    verdict) and Ljung–Box beside it."""

    lags: int
    acf: np.ndarray
    statistic: float
    p: float
    ljung_box: float
    ljung_box_p: float


@dataclass(frozen=True)
class ArchLM:
    """Diagnostic 3: Engle's LM test for ARCH in the residuals."""

    lags: int
    statistic: float
    p: float


@dataclass(frozen=True)
class Tails:
    """Diagnostic 4: the standardized residuals against a normal."""

    anderson_darling: float
    anderson_darling_p: float
    p_is_bound: bool
    jarque_bera: float
    jarque_bera_p: float
    beyond_3: int
    expected_beyond_3: float


@dataclass(frozen=True)
class Influential:
    """Diagnostic 5: one row and how much dropping it moves a regressor's sum."""

    date: pd.Timestamp
    dfbeta: float
    without: float


@dataclass(frozen=True)
class Halves:
    """Diagnostic 6: a regressor's sum on each half, and their z."""

    regressor: str
    first: tuple[float, float]
    second: tuple[float, float]
    z: float


@dataclass(frozen=True)
class Diagnostics:
    """Diagnostics 1–7 of a fit (R1: residual diagnostics)."""

    cross: tuple[CrossCorrelation, ...]
    autocorrelation: Portmanteau
    arch: ArchLM
    tails: Tails
    influence: dict[str, tuple[Influential, ...]]
    stability: tuple[Halves, ...]
    vif: dict[str, float]
    condition_scaled: float


def diagnostics(result: AlignedFit) -> Diagnostics:
    """Diagnostics 1–7 of ``result`` (R1: residual diagnostics)."""
    fit = result.fit
    if not fit.r2 < _EXACT:
        raise ValueError("an exact fit leaves no residuals to diagnose")
    residuals = fit.residuals.to_numpy()
    return Diagnostics(
        cross=tuple(cross_correlation(result, name) for name in result.regressors),
        autocorrelation=portmanteau(residuals, ACF_LAGS[result.aligned.frequency]),
        arch=arch_lm(residuals, ARCH_LAGS),
        tails=_tails(residuals, fit.residual_sd),
        influence=influence(result),
        stability=halves(result),
        vif=vif(result.X),
        condition_scaled=fit.condition_scaled,
    )


def cross_correlation(result: AlignedFit, regressor: str) -> CrossCorrelation:
    """Diagnostic 1: :math:`\\mathrm{corr}(\\hat e_t, x_{j,t+k})` for
    k = -2…+2 on the rows where the shift exists, each with its
    heteroskedasticity-robust error."""
    changes = result.factors[regressor]
    index = result.X.index
    residuals = result.fit.residuals.to_numpy()
    columns = set(result.X.columns)
    rs, ses, used = [], [], []
    for k in CROSS_OFFSETS:
        shifted = changes.shift(-k).reindex(index).to_numpy(dtype=float)
        present = np.isfinite(shifted)
        e = residuals[present] - residuals[present].mean()
        x = shifted[present] - shifted[present].mean()
        scale = math.sqrt(float(e @ e) * float(x @ x))
        rs.append(float(e @ x) / scale if scale > 0 else math.nan)
        ses.append(math.sqrt(float(np.sum(e * e * x * x))) / scale if scale > 0 else math.nan)
        used.append(shift_name(regressor, k) in columns)
    return CrossCorrelation(regressor, CROSS_OFFSETS, np.array(rs), np.array(ses), tuple(used))


def portmanteau(residuals, lags: int) -> Portmanteau:
    """Diagnostic 2: :math:`\\hat\\rho_1 … \\hat\\rho_m`, the robust
    :math:`\\tilde Q = T\\sum \\hat\\rho_k^2/\\hat\\tau_k` and Ljung–Box, each
    on :math:`\\chi^2_m`."""
    e = np.asarray(residuals, dtype=float)
    T = len(e)
    if isinstance(lags, bool) or not isinstance(lags, (int, np.integer)) or not 1 <= lags < T - 1:
        raise ValueError(f"{T} residuals can't test {lags!r} autocorrelations")
    e = e - e.mean()
    denominator = float(e @ e)
    if denominator <= 0:
        raise ValueError("the residuals have no variance")
    k = np.arange(1, lags + 1)
    acf = np.array([float(e[j:] @ e[:-j]) / denominator for j in k])
    tau = np.array([T * float(np.sum(e[j:] ** 2 * e[:-j] ** 2)) / denominator**2 for j in k])
    robust = float(T * np.sum(acf**2 / tau))
    ljung_box = float(T * (T + 2) * np.sum(acf**2 / (T - k)))
    return Portmanteau(int(lags), acf, robust, chi2_sf(robust, lags),
                       ljung_box, chi2_sf(ljung_box, lags))


def arch_lm(residuals, lags: int = ARCH_LAGS) -> ArchLM:
    """Diagnostic 3: regress :math:`\\hat e_t^2` on a constant and its
    ``lags`` lags; :math:`LM = (T - q)R^2` on :math:`\\chi^2_q`."""
    u = np.asarray(residuals, dtype=float) ** 2
    T = len(u)
    if isinstance(lags, bool) or not isinstance(lags, (int, np.integer)) or lags < 1 \
            or T - lags <= lags + 1:
        raise ValueError(f"{T} residuals can't fit an ARCH-LM with {lags!r} lags")
    target = u[lags:]
    Z = np.column_stack([np.ones(T - lags), *(u[lags - j:T - j] for j in range(1, lags + 1))])
    coef = np.linalg.lstsq(Z, target, rcond=None)[0]
    rest = target - Z @ coef
    centered = target - target.mean()
    tss = float(centered @ centered)
    r2 = 1.0 - float(rest @ rest) / tss if tss > 0 else 0.0
    statistic = (T - lags) * r2
    return ArchLM(int(lags), statistic, chi2_sf(statistic, lags))


def _tails(residuals: np.ndarray, sd: float) -> Tails:
    z = residuals / sd
    a_star, p_ad, bound = anderson_darling(z)
    jb, p_jb = jarque_bera(z)
    return Tails(a_star, p_ad, bound, jb, p_jb, int(np.sum(np.abs(z) > 3.0)), len(z) * BEYOND_3)


def dfbetas(X: pd.DataFrame, residuals) -> np.ndarray:
    """:math:`\\hat b - \\hat b_{(i)}` for every row at once: row i is
    :math:`R^{-1}q_i\\,\\hat e_i/(1 - \\|q_i\\|^2)` from X = QR, so nothing is
    refitted. NaN where :math:`h_{ii} = 1`."""
    values = X.to_numpy(dtype=float)
    Q, R = np.linalg.qr(values)
    leverage = np.sum(Q**2, axis=1)
    effect = np.linalg.solve(R, Q.T).T        # row i: (X'X)^-1 x_i
    e = np.asarray(residuals, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = effect * (e / (1.0 - leverage))[:, None]
    out[leverage >= _EXACT] = np.nan
    return out


def influence(result: AlignedFit) -> dict[str, tuple[Influential, ...]]:
    """Diagnostic 5: for each regressor's sum, the ``INFLUENTIAL`` rows
    that move it most when dropped."""
    names = list(result.X.columns)
    every = dfbetas(result.X, result.fit.residuals)
    out = {}
    for regressor, group in result.blocks.items():
        moves = every[:, [names.index(c) for c in group]].sum(axis=1)
        total = result.fit.total(group)[0]
        size = np.abs(moves)
        size[~np.isfinite(size)] = -np.inf
        order = np.argsort(-size, kind="stable")[:INFLUENTIAL]
        out[regressor] = tuple(Influential(result.X.index[i], float(moves[i]),
                                           total - float(moves[i]))
                               for i in order if np.isfinite(moves[i]))
    return out


def halves(result: AlignedFit) -> tuple[Halves, ...]:
    """Diagnostic 6: each regressor's sum on the first and second halves,
    Newey–West errors, :math:`z = (b_1 - b_2)/\\sqrt{se_1^2 + se_2^2}`."""
    y, X = result.y.to_numpy(), result.X.to_numpy()
    names = tuple(result.X.columns)
    half = len(y) // 2
    first, second = ols(y[:half], X[:half], names), ols(y[half:], X[half:], names)
    out = []
    for regressor, group in result.blocks.items():
        a, b = first.total(group), second.total(group)
        spread = math.sqrt(a[1] ** 2 + b[1] ** 2)
        out.append(Halves(regressor, a, b, (a[0] - b[0]) / spread if spread > 0 else math.nan))
    return tuple(out)


def vif(X: pd.DataFrame) -> dict[str, float]:
    """Diagnostic 7: each non-constant column's
    :math:`\\mathrm{VIF}_j = 1/(1 - R_j^2)`, the diagonal of the inverse of
    their correlation matrix."""
    if X.columns[0] != ALPHA:
        raise ValueError("X must carry its constant first, as design builds it")
    rest = X.drop(columns=[ALPHA])
    if rest.shape[1] == 1:
        return {str(rest.columns[0]): 1.0}
    inverse = np.linalg.inv(np.corrcoef(rest.to_numpy(dtype=float), rowvar=False))
    return {str(name): float(inverse[j, j]) for j, name in enumerate(rest.columns)}


def residual_correlation(residuals: pd.DataFrame
                         ) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """The residuals' correlations with Fisher-z 95% bounds (approximate under
    volatility clustering; module docstring). A residual with no variance
    has no correlation: NaN."""
    T = len(residuals)
    if T <= 3:
        raise ValueError("Fisher intervals need more than three observations")
    corr = residuals.corr()
    half = Z95 / math.sqrt(T - 3)
    z = np.arctanh(corr.clip(-1 + 1e-15, 1 - 1e-15))
    lower, upper = np.tanh(z - half), np.tanh(z + half)
    for i in range(len(corr)):
        lower.iat[i, i] = upper.iat[i, i] = corr.iat[i, i]     # exactly 1 (or NaN)
    return corr, lower, upper
