# Does GJR-GARCH with Student-t errors forecast better than GARCH(1,1)?

**Status: the test is fixed (sections 1 to 4), nothing scored yet.** A study
for the roadmap's "GARCH with asymmetry and fat tails (GJR-t), once it beats
GARCH(1,1) out of sample". No app code.

## 1. What today's voice does

The desk's `garch` voice (`models/voices.py`, version 2) refits GARCH(1,1)
at every snapshot, on about 500 sessions of closes, with normal errors. It
claims no drift. From the fit's average variance over h days, `v̄_h`:
- **returns** over 5, 21, 63 and 252 sessions, from a normal law with
  variance `h·v̄_h`, and the chances of −10% in 21 and −20% in 63;
- **volatility** over 21 sessions, from a χ² law around `v̄_21`;
- **the deepest fall** within 21, 63 and 252 sessions, from 20,000
  simulated paths.

`models/scoring.py` scores each claim: the quantile score at 5, 25, 50, 75
and 95%, or the Brier score for an event. Lower is better, and skill is
`1 − (sum of my scores) / (sum of theirs)`.

## 2. The math

### The variance recursion

    r_t = c + ε_t,   ε_t = √h_t · z_t,   z_t iid and symmetric,  E z = 0,  E z² = 1
    h_{t+1} = ω + (α + γ·1{ε_t < 0})·ε_t² + β·h_t

An up day adds `α·ε²` to tomorrow's variance and a down day `(α + γ)·ε²`
(Glosten, Jagannathan and Runkle 1993). With γ = 0 and normal z it's
today's model.

- **Positivity:** `ω > 0, α ≥ 0, α + γ ≥ 0, β ≥ 0`. Enough, because no term
  is then negative. Needed, because with a negative slope one large shock
  of that sign makes the next h negative. γ itself may be negative.
- **The asymmetry term's expectation:** `z²·1{z<0}` and `z²·1{z>0}` have the
  same law when z is symmetric, and they add up to z². So each has mean
  `κ = ½`, for the normal and for every t with ν > 2. As z_t is independent
  of h_t, `E[1{ε_t<0}·ε_t²] = ½·E h_t`.
- **Stationarity:** taking expectations, `E h_{t+1} = ω + (α + γ/2 + β)·E h_t`.
  So the variance is finite and constant when `p = α + γ/2 + β < 1`, and
  then it's `V_L = ω / (1 − p)`.

### The Student-t error, scaled to variance one

Write `T = N·√(ν/W)`, with N normal and W an independent χ² with ν degrees of
freedom. Then `E T² = ν·E[1/W] = ν/(ν−2)`. `E[1/W]` integrates `w^(ν/2−2)`
near zero, which is finite only when **ν > 2**. At or below 2 the error has
no variance, so h couldn't be one. Scaling, `z = T·√((ν−2)/ν)`, has density

    f(z) = Γ((ν+1)/2) / (Γ(ν/2)·√(π(ν−2))) · (1 + z²/(ν−2))^(−(ν+1)/2)

and a day's log-likelihood is `ln f(ε_t/√h_t) − ½·ln h_t`. As ν → ∞ it tends
to the normal's, so all four models here are nested in GJR-t. Fatter tails
don't move every quantile outward: at ν = 6 the 1% quantile is −2.57 against
the normal's −2.33, but the 5% quantile is −1.59 against −1.64.

### The forecast over h days

For j ≥ 1, the same expectation gives `E h_{t+j+1} − V_L = p·(E h_{t+j} − V_L)`.
Summing the geometric series, with `h_{t+1}` known today:

    V(h) = h·v̄_h = h·V_L + (h_{t+1} − V_L)·(1 − p^h)/(1 − p)

It's today's formula with the new p. The errors are uncorrelated, so V(h) is
also the variance of the h-day log return. Asymmetry enters through
`h_{t+1}`; after that the forecast decays the same way whatever the sign.

**The h-day return is not a t.** Three reasons:
- Even with h constant, a sum of t's isn't a t. Its excess kurtosis is one
  day's divided by the number of days.
- h moves along the path, so the sum is a mixture over variance paths.
- **It's skewed.** For i < j, `E[ε_i·h_j] = p^(j−i−1)·γ·E[ε_i³; ε_i<0]`,
  which is negative when γ > 0. So `E[(Σε)³] = 3·Σ E[ε_i·ε_j²] < 0`, though
  every single day is symmetric (this needs ν > 3).

No closed form exists, so the voice would read every claim off simulated
paths, as `regimes` and `bootstrap` do. The log return has mean zero and a
median above zero. (Under a t the simple return has no finite mean; the
voice claims quantiles and chances, which don't need one.)

### The fit

- **Joint maximum likelihood** over (c, ω, α, γ, β, ν), starting the
  recursion at V_L, as today's fit does.
- **Free coordinates,** in which every point is a valid model:
  `c/s`, `ln(ω/s²)`, `logit p`, `(β, α/2, (α+γ)/2) = p·softmax(x₃, x₄, 0)`,
  `ν = 2.05 + e^x₅` up to 500, with s the sample's standard deviation.
- **The app's own Nelder–Mead** (`models/optimize.py`), from three fixed
  starts and today's GARCH(1,1) fit, then restarted from its best point
  until the gain is below 10⁻⁶.
- **No variance targeting.** It would fix V_L at the sample's variance.
  Today's fit doesn't, so using it here would mix two changes.
- **Nothing fails silently.** A fit reports whether it converged and which
  bounds it sits on: α at zero, p above 0.9995, ν above 200 (as good as
  normal). It's used as it is, as today's is, and the study counts them.

### Checked by simulation

True α 0.02, γ 0.14, β 0.89, ν 6, a long-run volatility of 1% a day.

| Check | Result |
|---|---|
| The density (quadrature; ν 2.5 to 10) | integrates to 1, variance 1, `E[z²; z<0]` = ½, kurtosis `3(ν−2)/(ν−4)` |
| Mean h over V_L (40 runs of 500,000 days) | 0.988 ± 0.006 with t errors, 0.996 ± 0.003 with normal ones |
| `E[ε²; ε<0]` over `E h` | 0.498 ± 0.001 |
| V(h) against a million paths, 1 to 252 days, from half and twice the usual volatility | within 0.8% everywhere, 2.2 standard errors at worst |
| Skew of the h-day return, 5, 21 and 63 days | −0.4, −0.9, −1.5 (zero when γ = 0) |
| Its 1% quantile at 21 days, in standard deviations | −2.92 (normal −2.33, the one-day t −2.57) |

The fourth moment isn't finite at these parameters, which is why the first
two rows settle slowly. **Recovery,** 600 samples each, median and middle 80%:

| Sessions | α (0.02) | γ (0.14) | β (0.89) | p (0.98) | ν (6) | V_L / true | α at 0 |
|---|---|---|---|---|---|---|---|
| 500 | 0.010 [0, 0.05] | 0.13 [0.07, 0.20] | 0.89 [0.84, 0.93] | 0.975 [0.94, 0.99] | 6.3 [4.8, 10.1] | 0.83 [0.52, 1.77] | 34% |
| 2,520 | 0.018 [0, 0.03] | 0.14 [0.11, 0.17] | 0.89 [0.87, 0.91] | 0.979 [0.97, 0.99] | 6.1 [5.3, 7.1] | 0.94 [0.72, 1.47] | 4% |

So two years are enough to see the asymmetry, but they say little about the
long-run variance. For GARCH(1,1) too: V_L / true is 0.91 [0.64, 1.63].

## 3. The test, fixed before any result

**What was known beforehand.** An earlier one-split look (parameters fitted
to 2015, scored 2016 to 2026) had GJR-t ahead at one day and not at 21. No
score below had been computed when this was committed.

- **Data.** Ken French's daily US market, `Mkt−RF + RF`, 1 July 1926 to
  30 October 2026: 26,360 daily log returns. SPY's stored bars start in
  August 2021, which leaves about three years after the first window. It's
  reported, and decides nothing.
- **The split.** Rolling. At every fifth session each model is refitted on
  the last **500 sessions**, what the desk's voice sees, and claims what
  follows. Nothing after the claim's day is used. A second run gives each
  model **2,520 sessions** (ten years).
- **The voices compared:**
  - *today's*, exactly as section 1, and the desk's *baseline*;
  - *GARCH-normal, simulated*: today's fit, with every claim read off its
    own paths. It separates the change of law from the change of model;
  - *GARCH-t, GJR-normal* and *GJR-t*, simulated the same way: 20,000 paths,
    the same random draws for every model at a claim's day.
- **Six headline claims:** the return over 5, 21 and 63 sessions, volatility
  over 21, and the deepest fall within 21 and 63, by the desk's quantile
  score. The **pooled skill** is the average of the six skills against
  today's voice.
- **Also reported,** not decisive: the desk's other claims (252 sessions and
  the events); QLIKE, `RV/V − ln(RV/V) − 1`, at 1, 5, 21 and 63 days; how
  often the 1% and 5% quantiles were crossed at 1, 5 and 21 days.
- **The error bars.** Claims made days apart overlap, and share one
  volatility. So the mean difference over each **five calendar years** is one
  observation, and the test is a plain t over about 20 of them. (Change 1.)
- **GJR-t beats GARCH(1,1) if all three hold** at 500 sessions, against
  today's voice **and against GARCH-normal, simulated** (change 2):
  1. its pooled skill is above zero, p < 0.05, two-sided;
  2. it's above zero in both halves, to 1976 and from 1977;
  3. none of the six claims is worse at p < 0.05 after Holm's correction.
- **It's worth building if** it also gains at least **1%** pooled over
  GARCH-normal, simulated. That's a judgment: a smaller gain wouldn't change
  a claim enough to act on.
- **Which addition helps:** the asymmetry's effect is the average of GJR-n −
  GARCH-n and GJR-t − GARCH-t, and the tails' that of GARCH-t − GARCH-n and
  GJR-t − GJR-n, all simulated. If one gives at least 80% of GJR-t's gain,
  the smaller model is the one to build.
- **By period:** each decade, and calm, middling and stormy days by the
  desk's own rule (the last 63 sessions' volatility against the century's
  terciles). These describe where a gain comes from. They don't decide.

**Two changes, made after the simulated worlds and before any real score:**
1. *Five-year blocks, not one-year.* With no difference to find, one-year
   blocks called a winner 6.3% of the time and five-year ones 4.6%.
2. *GARCH-normal, simulated, as a second opponent.* In a simulated world,
   reading today's fit off its own paths gained 12% on the volatility claim
   with no change of model. GJR-t could have passed on that alone.

## 4. Does the test work? Simulated worlds

Run before the real data was scored, with the same code.

**Size.** Two forecasters with equally wrong, persistent errors in the true
variance, in a GJR-t world: neither is better. Over 2,800 centuries,
five-year blocks called a winner at 5% in 4.6% of them, one-year blocks in
6.3%, and a t-test that ignores the overlap in 30%.

**The right winner.** One century from each model, with the parameters above
(α 0.09 where γ = 0). Pooled skill in percent, ± its 95% half-width:

| Truth | Asymmetry adds | Fat tails add | GJR-t against GARCH-normal, simulated |
|---|---|---|---|
| GARCH-normal | −0.24 ± 0.17 | 0.00 ± 0.04 | **−0.25 ± 0.19** |
| GARCH-t | −0.09 ± 0.31 | **+1.31 ± 0.41** | +1.26 ± 0.46 |
| GJR-normal | **+2.15 ± 0.77** | +0.06 ± 0.08 | +2.30 ± 0.85 |
| GJR-t | **+1.43 ± 0.57** | **+1.16 ± 0.47** | +2.70 ± 0.57 |

Each addition helps only where it's true. Where GARCH-normal is the truth,
GJR-t loses a little: the price of two parameters it didn't need.

The harness was also checked against the app: its GARCH(1,1) fits match
`fit_garch11` on 40 windows of real history (log-likelihood to 1e-9), today's
claims match `voices.py`'s, and the scores match `scoring.py`'s to rounding.
Changing every return after a claim's day leaves that day's claim unchanged.
