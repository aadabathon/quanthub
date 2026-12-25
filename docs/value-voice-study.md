# Would a value voice earn a place on the desk?

**Status: the test below is fixed, 2026-12-24. No real score has been
computed.**

## 1. What the desk says today

The `baseline` claims **no drift**: over h sessions the market's log return is
normal, mean 0, variance `h·σ̂²`, with σ̂ from the last 63 sessions. Two voices
do claim one: `regimes`, from two years of means, and `tail`, the century's
average premium plus today's bill rate. None says it depends on price. The
market has returned about 9% a year, so there are two questions, and only the
second is about value:
1. What does *any* positive drift gain over the baseline?
2. What does valuation gain over a **constant** drift, the average so far?

## 2. The math

**What valuation can say.** Write a year's log return, to first order, as
`r = k + ρ·p′ + (1−ρ)·d′ − p`, with p and d the log price and dividend, ′ a
year later, and `ρ = 1/(1 + D/P) ≈ 0.96`. Solving forward, with no bubble
(Campbell and Shiller 1988):

    p − d = k/(1−ρ) + E Σ ρ^j·(Δd_{j+1} − r_{j+1})

A high price means fast growth ahead or low returns ahead. **It doesn't say
which.** CAPE is the price over ten years' average real earnings, so
`x = ln CAPE` obeys the same identity, with earnings and the payout in place
of dividends.
- **The slopes share a fixed sum.** Let `x′ − x = −λ·(x − x̄)` on average. If
  a unit of x lowers next year's return by b and raises growth by c, then
  `b + c = λ + (1 − ρ)`: the second term is the lower dividend yield that
  comes with a higher price (Cochrane 2008).
- **That caps b.** CAPE's corrected monthly persistence, 0.997, is λ ≈ 0.035 a
  year. So unless growth goes the wrong way, **b is at most about 0.08**: a
  CAPE twice as high lowers the year's expected return by some 5 points. With
  x's spread of 0.43, that explains about **4%** of a year's variance.

**The excess CAPE yield** is `ECY = 1/CAPE − (y₁₀ − π₁₀)`: the real earnings
yield, less the 10-year Treasury's yield net of the last ten years' inflation.
It measures the *premium* over bonds, so it should predict the return **over**
the bond. The desk claims the return itself, so today's yield goes back in.
Low real yields raise ECY and lower that yield, and part of the signal
cancels.

**What the regression assumes:** `r′ = a − b·x + u` and `x′ = θ + φ·x + v`,
the same law for a century, with x known on the day. Its traps:

| Trap | Its size | What's done |
|---|---|---|
| **The slope is biased** (Stambaugh 1999): x is persistent, and its shocks are the return's own. `E[b̂ − b] = γ·(1+3φ)/T`, γ the slope of u on v | 0.028 a year on ln CAPE, over 145 years: a third of the cap. 0.09 after 45 | Taken out, at every refit |
| **Overlap.** 252-session claims made weekly share 98% of their days | A test that ignores it is wrong in 76% of simulated worlds | Blocks of about five years |
| **Few decades** | The error in b after 45 years is 0.10, above the cap | Shrinkage, and the simulated worlds |
| **Monthly averages** (Working 1960): averaged returns correlate at 0.25 | Would hide some 0.02 a year of the early slope | A month's gap before July 1926, daily closes after |
| **Earnings and yields known later.** Shiller fills months in on a line to the *next* quarter's figure, to the next December's before 1926; bond yields, to the next January's before 1953 | Reported in section 5 | Only figures already out (section 3) |
| **CAPE was found on this data** | Can't be undone | The record since 1988 is reported, and must be positive |

**From a mean to the desk's claims.** Only the drift changes: a voice's μ a
session, with the baseline's σ̂.
- **Return quantiles** `exp(h·μ + z_τ·σ̂·√h) − 1`, and the chance of ending k
  down `Φ((ln(1+k) − h·μ)/(σ̂·√h))`.
- **The deepest fall:** each path is `σ̂·(W_t + (μ/σ̂)·t)`, so its law depends
  on μ/σ̂ alone. It's read off simulated paths on a grid of that ratio.
- **Volatility** is unchanged. Half of a gap in CAPE closes in some 20
  years, so within one year μ is held constant.

**What a better mean is worth.** At the true quantile a level's expected score
is `σ·φ(z_τ)`, and it curves by `φ(z_τ)/σ`. So a mean closer by δ gains the
fraction **½·(δ/σ)²** at every level: half the variance it explains. At the
cap that's 2% on the year's claim, 0.2% on 21 sessions and 0.04% on five,
before any error in b.

**How long to notice.** Per independent window that gain is 0.48·δ/σ standard
errors. Shorter claims don't help: δ/σ grows as √h and the windows shrink as
1/h. So **t = 0.48·√(years·R²)**, and at R² = 4% it takes 430 years to expect
t = 2.

## 3. The test, fixed before any real score

**What was known beforehand.** The literature: Welch and Goyal (2008) found
valuation ratios no better than the average out of sample, and Campbell and
Thompson (2008) a small gain once the forecast is limited. Also the
predictors' own persistence, and two pilots of 300 simulated worlds of each
kind, run to debug the code. In the second, a slope at the cap met the rule
below in 13% of worlds, and no slope in under 1%. No score on real returns had
been computed when this was committed.

- **Data.** Claims are scored on Ken French's daily US market, `Mkt−RF + RF`,
  1 July 1926 to 30 October 2026. Shiller's monthly file, as stored, gives
  CAPE's parts, and the returns to fit on from April 1881 to May 1926.
- **What a claim may know** on a day in month m:
  - earnings to the last quarter-end (year-end, to 1926) at least three full
    months before m; the CPI of month m−2;
  - the 10-year yield of month m−1, and before April 1953 only January
    values already past;
  - the price that day: month m−1's average, carried forward by French's
    index.
- **The split.** Expanding. Each voice is refitted monthly on every finished
  month since 1881, and claims at every fifth session from September 1926.
- **Three voices,** the same but for μ:
  - **`cape`:** the monthly return on ln CAPE;
  - **`ecy`:** the return over the 10-year yield, on ECY, plus today's yield;
  - **`yield`:** the earnings yield at face value, `ln(1 + 1/CAPE + π₁₀)`.
    Nothing is fitted.
- **Shrinkage, for the two fits:** the corrected slope is multiplied by
  `w = T·R₀/(1 + T·R₀)`, the posterior weight under a prior centred on no
  slope, with a typical monthly R² of `R₀ = 0.3%`, the cap's. T is in months,
  so w is 0.62 in 1926 and 0.84 now.
- **The limit, for all three:** μ stays between zero, the baseline's, and
  twice the constant mean.
- **Two opponents:** the desk's **baseline**, and the **constant mean**, the
  average monthly return since 1881 on the same months.
- **The headline:** the quantile score of the **return over 252 sessions**,
  where value has most to say. Skill is `1 − mine/theirs`.
- **The error bars.** The claim days are cut into 20 equal runs, about five
  years each, and the test is a plain t on their mean differences.
- **A voice beats if all three hold:**
  1. it's ahead of the constant mean, two-sided p < 0.05 after Holm's
     correction over the three voices;
  2. it's ahead of the baseline, p < 0.05;
  3. it's ahead of the constant mean both to 1987 and since 1988, the year
     Campbell and Shiller published.
- **It's worth building if** it also gains at least **1%** on the constant
  mean, the bar the GJR study set.
- **How a failure is read.** If the 95% interval's top is under 1%, the answer
  is *no*. If not, it's *not shown*: the test is weak, as the pilots say. The
  real skills are then set against the simulated worlds, to say which kind
  they look like. Either way nothing is built, as it's for the voice to show
  its worth.
- **Also reported,** not decisive: 5, 21 and 63 sessions; the two return
  events; the deepest falls; how often the 5, 50 and 95% lines were crossed;
  eras (1926–45, 1946–65, 1966–87, 1988–2007, 2008–26); Clark and West's
  (2007) test for a signal, whatever the score; the desk's own test on
  non-overlapping claims; and `cape` without the correction, without shrinkage
  and the limit, with the Treasury bill's rate as the floor, and on CAPE as
  stored.
