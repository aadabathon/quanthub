# Does GJR-GARCH with Student-t errors forecast better than GARCH(1,1)?

**Status: tested 2026-12-24. Yes, by a rule committed before any real score.
The new voice, `gjr`, was approved and built the same day (D189), all as
recommended in section 6.**

**In short.** Over the US market, 1928 to 2026, on the two years of data the
desk's voice sees (± is a 95% interval):
- **GJR-t beats today's `garch` voice by 3.8 ± 1.5%** on the desk's own
  scores, averaged over six claims (p < 0.001).
- **About half of that isn't the model.** Reading today's GARCH(1,1) off its
  own simulated paths gains 2.1 ± 0.7%. The model adds 1.9 ± 1.4%
  (p = 0.008).
- **The gain is in volatility and the deepest fall.** The return's quantiles
  barely improve, and its best-1-in-20 line gets worse: too low.

## 1. What today's voice does

The desk's `garch` voice (`models/voices.py`, version 2) refits GARCH(1,1)
at every snapshot, on about 500 sessions, with normal errors and no drift.
From the average variance it expects over h days, `v̄_h`, it claims:
- **returns** over 5, 21, 63 and 252 sessions, from a normal law with
  variance `h·v̄_h`, and the chances of −10% in 21 and −20% in 63;
- **volatility** over 21 sessions, from a χ² law around `v̄_21`;
- **the deepest fall** within 21, 63 and 252, from simulated paths.

`models/scoring.py` gives each claim its quantile score at 5, 25, 50, 75 and
95%, or its Brier score. Lower is better. Skill is `1 − mine / theirs`.

## 2. The math

**The variance recursion** (Glosten, Jagannathan and Runkle 1993):

    r_t = c + ε_t,   ε_t = √h_t · z_t,   z_t iid and symmetric,  E z = 0,  E z² = 1
    h_{t+1} = ω + (α + γ·1{ε_t < 0})·ε_t² + β·h_t

An up day adds `α·ε²` to tomorrow's variance, a down day `(α + γ)·ε²`. With
γ = 0 and normal z it's today's model.
- **Positivity:** `ω > 0, α ≥ 0, α + γ ≥ 0, β ≥ 0`. Enough, as no term is
  then negative. Needed, as with a negative slope one large shock of that
  sign makes the next h negative. γ itself may be negative.
- **The asymmetry term's expectation.** `z²·1{z<0}` and `z²·1{z>0}` have the
  same law when z is symmetric, and add up to z². So each has mean **½**, for
  the normal and every t with ν > 2, and `E[1{ε_t<0}·ε_t²] = ½·E h_t`.
- **Stationarity.** So `E h_{t+1} = ω + (α + γ/2 + β)·E h_t`, which settles
  when `p = α + γ/2 + β < 1`, at `V_L = ω / (1 − p)`.

**The Student-t error, scaled to variance one.** Write `T = N·√(ν/W)`, with N
normal and W an independent χ² with ν degrees of freedom. Then
`E T² = ν·E[1/W] = ν/(ν−2)`. `E[1/W]` integrates `w^(ν/2−2)` near zero, which
is finite only when **ν > 2**; below that the error has no variance, so h
couldn't be one. Then `z = T·√((ν−2)/ν)` has density

    f(z) = Γ((ν+1)/2) / (Γ(ν/2)·√(π(ν−2))) · (1 + z²/(ν−2))^(−(ν+1)/2)

and a day's log-likelihood is `ln f(ε_t/√h_t) − ½·ln h_t`. As ν → ∞ it's the
normal's, so GJR-t nests the other three models.

**The forecast over h days.** The same expectation gives
`E h_{t+j+1} − V_L = p·(E h_{t+j} − V_L)`. Summing the geometric series, with
`h_{t+1}` known today:

    V(h) = h·v̄_h = h·V_L + (h_{t+1} − V_L)·(1 − p^h)/(1 − p)

That's today's formula with the new p, and, as the errors are uncorrelated,
the variance of the h-day log return. **Its distribution is not a t:**
- A sum of t's isn't a t, even with h constant, and here h moves too.
- **It's skewed.** For i < j, `E[ε_i·h_j] = p^(j−i−1)·γ·E[ε_i³; ε_i<0]`,
  negative when γ > 0. So `E[(Σε)³] = 3·Σ E[ε_i·ε_j²] < 0`, though each day
  is symmetric (for ν > 3). Simulated, the skew is −0.9 at 21 days.

It has no closed form, so every claim would be read off simulated paths.

**The fit** is joint maximum likelihood over (c, ω, α, γ, β, ν).
- **Free coordinates,** where every point is a valid model: `c/s`, `ln(ω/s²)`,
  `logit p`, `(β, α/2, (α+γ)/2) = p·softmax(x₃, x₄, 0)` and
  `ν = 2.05 + e^x₅` up to 500, with s the sample's standard deviation.
- **The app's own Nelder–Mead,** from three fixed starts and today's fit,
  restarted from its best point until the gain is below 10⁻⁶.
- **No variance targeting.** Today's fit has none, so it'd mix two changes.
- **Nothing fails silently.** A fit is used as it is, as today's is, and
  reports whether it converged and which bounds it sits on: α at zero,
  p above 0.9995, or ν above 200 (as good as normal).

**Checked by simulation** (α 0.02, γ 0.14, β 0.89, ν 6):
- **The expectations.** The ½ and the t's variance are exact by quadrature.
  V(h) is within 0.8% of a million paths, 1 to 252 days, 2.2 standard errors
  at worst.
- **Recovery,** 600 samples each, median and middle 80%:

| Sessions | α (0.02) | γ (0.14) | β (0.89) | ν (6) | V_L / true |
|---|---|---|---|---|---|
| 500 | 0.01 [0, 0.05] | 0.13 [0.07, 0.20] | 0.89 [0.84, 0.93] | 6.3 [4.8, 10.1] | 0.83 [0.52, 1.77] |
| 2,520 | 0.02 [0, 0.03] | 0.14 [0.11, 0.17] | 0.89 [0.87, 0.91] | 6.1 [5.3, 7.1] | 0.94 [0.72, 1.47] |

Two years show the asymmetry, and little about the long-run variance.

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

Run with the same code before the real data was scored.

**Size.** Two forecasters with equally wrong, persistent errors in the true
variance: neither is better. Over 2,800 centuries, five-year blocks called a
winner at 5% in 4.6%, and a t-test that ignores the overlap in 30%.

**The right winner.** One century from each model. Pooled skill, percent:

| Truth | Asymmetry adds | Fat tails add | GJR-t against GARCH-normal, simulated |
|---|---|---|---|
| GARCH-normal | −0.24 ± 0.17 | 0.00 ± 0.04 | −0.25 ± 0.19 |
| GARCH-t | −0.09 ± 0.31 | **+1.31 ± 0.41** | +1.26 ± 0.46 |
| GJR-normal | **+2.15 ± 0.77** | +0.06 ± 0.08 | +2.30 ± 0.85 |
| GJR-t | **+1.43 ± 0.57** | **+1.16 ± 0.47** | +2.70 ± 0.57 |

Each addition helps only where it's true. The harness reproduces the app's
fits, claims and scores, and a claim doesn't move when later returns do.

## 5. The results

5,172 claim days, March 1928 to October 2026, in 21 five-year blocks. Skills
are in percent, ± the 95% half-width.

**The rule is met:**

| GJR-t against | Pooled skill | To 1976 | From 1977 | Claims significantly worse |
|---|---|---|---|---|
| today's voice | **+3.8 ± 1.5**, p < 0.001 | +3.1 | +4.7 | none |
| GARCH-normal, simulated | **+1.9 ± 1.4**, p = 0.008 | +1.0 | +2.9 | none |

The first half's +1.0 passes, but alone it could be luck (p = 0.37). The 1.9
clears the 1% bar, though its interval starts at 0.5.

| Claim | Simulating today's fit adds | GJR-t adds to that | Holm's p |
|---|---|---|---|
| Return, 5 / 21 / 63 | −0.05 / −0.05 / −0.15 | +0.4 ± 0.3 / +0.2 ± 0.7 / −0.2 ± 1.0 | 0.09 / 0.86 / 0.86 |
| **Volatility, 21** | **+12.6** | **+5.1 ± 3.5** | 0.04 |
| **Deepest fall, 21** | 0 (already simulated) | **+3.1 ± 1.8** | 0.007 |
| Deepest fall, 63 | 0 (already simulated) | +2.7 ± 3.1 | 0.13 |

The desk's other claims mostly lean the same way: −0.9 ± 1.2 on the year's
return, +2.7 ± 5.2 on its deepest fall, and between +0.6 and +7.5 on all
seven events (the chance of −10% in 21 sessions: +0.9 ± 0.8).

**Which addition helps.** Of the 3.8, simulating is 2.1 ± 0.7, fat tails
1.0 ± 0.7 (p = 0.008) and asymmetry 0.8 ± 1.0 (p = 0.08). GARCH-t alone gets
71% of the model's gain and GJR-normal 57%, both short of the 80% that would
make it the one to build. But GJR-t's lead over GARCH-t isn't established:
+0.6 ± 1.2, p = 0.28.

**The variance forecast itself** is better at 1 and 5 days (QLIKE 2.8% and
6.4% lower, p = 0.001 each), and no different at 21 (p = 0.83) or 63
(p = 0.24). At 21 the gain is a more honest band, not a better centre:

| Share of days, percent | Should be | Today's | GJR-t |
|---|---|---|---|
| Below the 1% line, 1 / 5 / 21 days | 1 | 2.0 / 2.6 / 3.0 | **1.3 / 1.8 / 1.9** |
| Below the 5% line, 1 / 5 / 21 days | 5 | 5.4 / 6.2 / 6.5 | 5.9 / 6.1 / 6.2 |
| Inside the 90% volatility band | 90 | 57 | **87** (today's fit, simulated: 78) |
| Above the 95% line, 21 days | 5 | 8.7 | **12.6** |

The last row is GJR-t's weakness: its skew lowers the upside, it claims no
drift, and the market rose 0.9% in an average 21 sessions.

**By period,** against GARCH-normal, simulated:
- **Decades:** ahead in 10 of 11, by 0.1 (1930s, 1960s) to 4.8 (2010s), and
  4.5 behind in 1928–29. Asymmetry earns 2.3 to 2.9 since 2000, under 1 before.
- **Regimes:** calm +2.3 ± 1.7, middling +2.1 ± 1.2, stormy +1.5 ± 1.4.
- **Ten years of data:** +2.7 ± 1.4. Ten don't beat two (GJR-t −0.3 ± 1.4).
- **SPY,** 166 claim days since August 2023: +6.5, too short to test.

**What a reader would see.** On a median day the worst 1 in 20 over 21
sessions is a loss of about $5,800 on $100,000 of the market, and GJR-t moves
it by $340 either way. After 4 April 2025 (−5.9%) it said −19.2% to today's
−15.5%, and volatility of 23 to 68% to today's 26 to 44%. The desk's own
record would need some 11 years to show GJR-t ahead on volatility.

**Notes.**
- **Chosen after the results:** without volatility, the gain is +1.2 ± 1.2.
- **The regimes and the ten-year run** weigh each block by its claim days, as
  some hold only a few. Done that way, the 1.9 has ± 1.1.
- **GJR-t's fits:** 1 of 5,172 didn't converge (today's: 96). α sat at zero in
  67%, ν above 200 in 10%, p above 0.9995 in 4%.
- **Not tested:** a book or a single stock.

## 6. Recommendation: a new voice, beside `garch`

Build **`gjr`, version 1**, and leave `garch` as it is: its record keeps its
meaning, and it stays the control. The pull request would hold:
- **`models/gjr_garch.py`:** section 2 as its docstring and tests, matching
  `fit_garch11` at γ = 0 and a large ν. A fit takes about 0.8 s a target.
- **The voice:** every claim read off its paths by `path_claims`, and the
  fit's flags in its parameters.
- **The canon and the guide,** with Bollerslev (1987) for the t.

**Questions:**
1. **Build `gjr` as above?** Recommended: yes.
2. **Should `garch` read its volatility claim off its own paths,** as version
   3? Recommended: only if `gjr` isn't built. It's half the gain.
3. **What should `gjr` propose?** Recommended: holding. This study tested
   claims, not `garch`'s rule for scaling risk.
