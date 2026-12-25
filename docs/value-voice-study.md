# Would a value voice earn a place on the desk?

**Status: tested 2026-12-24. No voice met the rule, which was committed before
any real score. The maintainer left it unbuilt, 2026-12-25 (section 6).**

**In short.** Over the US market, 1926 to 2026 (± is a 95% interval):
- **Valuation isn't shown to improve the year's forecast.** Against a constant
  drift, CAPE scores −0.3 ± 4.5% and the excess CAPE yield +0.8 ± 2.8%. The
  earnings yield at face value gets +5.2 ± 4.4%, which three tries can explain
  (p = 0.07), and at most a point of it is CAPE's doing.
- **Since 1988,** when the idea was published, all three are behind, though
  within the error. At 5 and 21 sessions no interval reaches a 1% gain.
- **What does help is any drift at all.** A constant one beats the baseline by
  16 ± 7% on the year's claim, and the desk's `tail` voice already claims it.

## 1. What the desk says today

The `baseline` claims **no drift**: over h sessions the market's log return is
normal, mean 0, variance `h·σ̂²`, with σ̂ from the last 63 sessions. Two voices
do claim one: `regimes`, from two years of means, and `tail`, the century's
average premium plus today's bill rate. None says it depends on price. The
market has returned about 9% a year, so any positive drift may beat the
baseline. The question about value is what it adds to a **constant** drift, the
average so far.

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
It measures the premium over bonds, so it should predict the return **over**
the bond. The desk claims the return itself, so today's yield goes back in, and
part of the signal cancels: low real yields raise ECY and lower that yield.

**What the regression assumes:** `r′ = a − b·x + u` and `x′ = θ + φ·x + v`,
the same law for a century, with x known on the day. Its traps:

| Trap | Its size | What's done |
|---|---|---|
| **The slope is biased** (Stambaugh 1999): x is persistent, and its shocks are the return's own. `E[b̂ − b] = γ·(1+3φ)/T`, γ the slope of u on v, this month's and the next's | 0.03 a year on ln CAPE, over 145 years: a third of the cap. 0.10 after 45 | Taken out, at every refit |
| **Overlap.** 252-session claims made weekly share 98% of their days | A test that ignores it is wrong in 80% of simulated worlds | Blocks of about five years |
| **Few decades** | The error in b after 45 years is 0.10, above the cap | Shrinkage, and the simulated worlds |
| **Monthly averages** (Working 1960): averaged returns correlate at 0.25 | Would hide some 0.02 a year of the early slope | A month's gap before July 1926, daily closes after |
| **Earnings and yields known later.** Shiller fills months in on a line to the *next* quarter's figure, to the next December's before 1935; bond yields, to the next January's before 1953 | Reported in section 5 | Only figures already out (section 3) |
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

**What was known beforehand.** The literature (change 2): Welch and Goyal
(2008) found that the ten-year earnings yield's gain out of sample depends on
the starting date, and is negative on monthly data. Campbell and Thompson
(2008) found it explains 0.3% of a month's variance and 7.9% of a year's, 1927
to 2004. Also the
predictors' own persistence, and two pilots of 300 simulated worlds of each
kind, run to debug the code. In the second, a slope at the cap met the rule
below in 13% of worlds, and no slope in under 1%. No score on real returns had
been computed when this was committed.

- **Data.** Claims are scored on Ken French's daily US market, `Mkt−RF + RF`,
  1 July 1926 to 30 October 2026. Shiller's monthly file, as stored, gives
  CAPE's parts, and the returns to fit on from April 1881 to May 1926.
- **What a claim may know** on a day in month m:
  - earnings to the last quarter-end (year-end, to 1934: change 1) at least
    three full months before m; the CPI of month m−2;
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

**Changes, made after the results:**
1. *Annual earnings to 1934, not 1926.* The file's quarterly figures start in
   1935, so the committed rule let up to nine months of unpublished earnings
   into 1927–34. As committed, the three skills were −0.3, +0.8 and +5.1, with
   the same verdicts.
2. *Wording.* The literature's summary was too blunt, and γ's definition left
   out the next month's v, which the code always had.

## 4. Does the test work? Simulated worlds

2,000 worlds of each kind, 145 years each, with GJR-t volatility, run with the
same code before the real score. They changed no rule. Skill on the year's
claim against the constant mean, percent, with the middle 90% of worlds:

| World | b | `cape` | Meets parts 1 and 3 | `yield` | Meets parts 1 and 3 |
|---|---|---|---|---|---|
| Nothing to find | 0 | −1.2 [−3.3, +0.6] | 0.3% | −1.2 [−7.6, +2.9] | 1.3% |
| At the cap | 0.08 | +2.3 [−0.3, +4.9] | **14%** | +4.7 [+2.3, +7.7] | **33%** |
| Beyond it | 0.12 | +3.4 [+1.1, +6.0] | 27% | +4.5 [+2.8, +6.9] | 57% |

- **It's rarely fooled, and it's weak:** a century seldom proves even the
  largest effect the identity allows.
- **Fitting costs half the gain.** At the cap a voice told the true b gains
  4.4%, above section 2's 2% as CAPE strays further from its true average.
- **Size.** Of two forecasters with opposite, equally wrong views, it names a
  winner at 5% in 7% of worlds, or 80% if it ignores the overlap.
- **The correction works:** with nothing to find, b averages 0.031 raw and
  0.003 corrected.
- **The code** scores as the app does, and no claim moves when every figure not
  yet published is disturbed.
- **A blind rebuild** by a separate agent, from the rules without the code,
  matched the committed run within 0.02 points at every horizon, and found
  change 1's leak too. It noted that a month had some 24 sessions before 1952,
  not 21: allowing for that, `yield` gains 4.9.

## 5. The results

In percent, on 5,209 claims on the year's return since September 1926. **Any
drift beats the baseline:** the constant mean by 0.7 ± 0.3, 2.5 ± 1.0, 5.9 ± 2.5
and **16.2 ± 7.2** at 5, 21, 63 and 252 sessions, and the voices by 16.0 to 20.6
at 252. Against the constant mean:

| | 5 | 21 | 63 | **252** | Holm's p | To 1987 | Since 1988 |
|---|---|---|---|---|---|---|---|
| `cape` | −0.05 ± 0.12 | −0.15 ± 0.44 | −0.3 ± 1.1 | **−0.3 ± 4.5** | 1.00 | +2.6 | −7.1 ± 10.7 |
| `ecy` | 0.00 ± 0.10 | 0.00 ± 0.32 | 0.0 ± 0.8 | **+0.8 ± 2.8** | 1.00 | +1.8 | −1.5 ± 5.9 |
| `yield` | +0.09 ± 0.13 | +0.36 ± 0.47 | +1.2 ± 1.3 | **+5.2 ± 4.4** | 0.07 | +8.0 | −1.3 ± 6.5 |

**None meets the rule:** all three fail parts 1 and 3. At a year the intervals
reach past 1%: *not shown*. At 5 and 21 sessions they end below it: *no*.

**Where `yield`'s 5.2 comes from** (worked out after the results): 2.1 ± 1.2
from a higher level, as the average yield plus inflation tops the average
return; 2.7 ± 2.6 from following the last ten years' inflation; and **0.3 ± 3.1
from following CAPE,** or 1.0 ± 3.4 if that's counted before inflation.

**By era,** at 252, against the constant mean:

| | 1926–45 | 1946–65 | 1966–87 | 1988–2007 | 2008–26 |
|---|---|---|---|---|---|
| `cape` | +1.1 | +0.4 | +6.9 | −8.7 | −5.3 |
| `ecy` | −0.2 | +1.4 | +5.6 | +1.6 | −5.1 |
| `yield` | +9.1 | +7.5 | +6.3 | +1.8 | −4.8 |

From 1988 to 2007 CAPE was high, and `cape` claimed 4.8% a year. It got 11.1%.

**Is there a signal at all?** Perhaps, before 1988. Clark and West's test finds
one only in `yield` (p = 0.001; 0.35 since 1988), which explains 8.5% of the
year's variance out of sample, near Campbell and Thompson's figure. Among the
worlds, `cape`'s −0.3 is four times likelier with nothing to find than at the
cap. `yield` on CAPE alone gains 3.1, three times likelier at the cap, but 0.4%
of those worlds fall as far behind since 1988, and 30% with nothing to find.

**The desk's other claims.** On the two return events no voice's interval
against the constant mean reaches 0.4%. **On the deepest fall a drift hurts:**
the constant mean scores 6.3 ± 4.8% below the baseline on the year's. Real falls
passed the baseline's 95% line in 16% of years, and a drift's in 23%. But 27% of
years *ended* above the baseline's 95% line, and 14% above the constant mean's.

**What the traps cost.** `cape` without correction, shrinkage or limit scores
−0.6 ± 8.5, and −15 since 1988: caution halves the damage. With the bill rate
as the floor, −0.1 ± 3.4. On CAPE as stored, −1.1 ± 0.9: looking ahead doesn't
flatter it, as the month's own average hides the slope.

**What a reader would see.** $100,000 of the market for a year from
29 October 2026, at a CAPE of 41:

| | Worst 1 in 20 | Middle | Best 1 in 20 |
|---|---|---|---|
| Baseline | −$16,800 | $0 | +$20,100 |
| Constant mean | −$9,100 | +$9,200 | +$31,100 |
| `cape` | −$11,900 | +$5,800 | +$27,100 |

On a median day `cape` moves the year's middle line by $2,400, and the
21-session one by $190. One standard deviation is $12,000 and $3,500.

**How long the desk's live record would need,** at one year's claim a year, to
expect t = 2: a constant drift against the baseline, 23 years. Value against a
constant drift, if b is at the cap, 220 (`cape`) or 100 (`yield`). **But `cape`
against the baseline, only 21, on its drift alone:** its record would come to
look good for a reason that isn't value.

**`tail` already has the drift** (added after the results). Its law for the
market, rebuilt from the history to each day since 1943, beats the baseline by
22 ± 15% on the year's claim, and matches the constant mean (+1.0 ± 8.5%).

**Not settled here:** revised earnings, and one country in a good century.

## 6. Recommendation: don't build it

Its claims would differ from a constant drift's by less than the desk could
check in a lifetime, and they've been behind since 1988.

**Questions:**
1. **Leave the value voice unbuilt?** Recommended: yes. **Decided 2026-12-25:
   yes.** The roadmap lists it as not planned.
2. **Add a constant-drift voice as a control?** Recommended: no. `tail` makes
   that claim, and its record is running.
3. **Should any later study of a voice with a view on direction use `tail` as an
   opponent too?** Recommended: yes. Any positive drift beats the baseline.
