# Godel's ER (Earnings): each release, the reaction, and the priced move — the design

**Status: approved 2026-12-09 (D164), every decision as recommended**
(section 10). **ERa is built (D165):** `models/earnings_move.py` and
`data/earnings.py`, with tests 1–12. It measures the wings in each
strike's own standard deviation (D165 says why). **ERb is built (D167):** the
service, the page (Ctrl+K ER, ERN), the command, the collector's expiries
and the guide. Real chains' quotes stop short of the wings D164 asked for, so
the model-free sum leads with its wings filled at the outermost implied vol
(D167, the maintainer's choice). ER is item 5 of
[godel-priority-4-plan.md](godel-priority-4-plan.md) (D144), the next
milestone on [ROADMAP.md](../ROADMAP.md). D144 asked for its derivation
to be reviewed before any code (decision 8). This is that derivation, with
the data, the page and the tests. It's built as two pull requests, ERa
and ERb (section 9), each on the maintainer's go (**do not build
ahead**, AGENTS.md hard rule 5). The examples use MSFT and AAPL; SPY
stands for the market.

**What ER is, from D144:**
- each results release for a company (a results 8-K, item 2.02);
- the stock's reaction to it, and its move against SPY;
- the move the options price for the next one, from the term structure
  of two expiries after it (Dubinsky, Johannes, Kaeck and Seeger, 2019),
  with the first expiry's straddle as a check.

There are no estimates, so no beat or miss: no free source has them
(D137, D144). The next results date is EVT's estimate (D148).

Contents:
1. In short
2. How this was checked
3. The priced move: the derivation
4. The reaction
5. The quarter's figures
6. The data, and what's missing
7. Where it shows
8. The tests
9. The split
10. The answers (approved)
11. What stays out, and possible later
12. Fit with the hard rules

## 1. In short

- **The estimator is the paper's equation (4)** written in total
  variance: two expiries after the release, each one's total implied
  variance $`w_j`$, and the ordinary days between them, separate the
  release's own variance from an ordinary day's.
- **Each expiry's variance is the model-free one** (the VIX-style quote
  sum Quant Hub already computes, VARIANCE I1), not the paper's
  at-the-money implied vol. On synthetic chains, the at-the-money reading
  is exact only when the release's move is bell-shaped. It overstates a
  two-way move's variance by 30–50% and understates a fat-tailed one's by
  about 25%. The model-free reading is within 0.3% in every case tried
  (section 3.6). The at-the-money reading is shown beside it, as the
  paper's own number.
- **Days are counted as sessions,** not calendar days. Total variance
  doesn't depend on the clock; only the split between the release and the
  ordinary days does. Counting calendar days puts weekend days in that
  split, and overstates the release's variance by up to 14% on ordinary
  calendars (section 3.3).
- **The priced move is one standard deviation of the reaction session's
  return,** the release plus one ordinary day. That's what the reaction
  measures, close to close, and what the paper compares to realized
  moves (its Q-vol against P-vol). Past releases are summarized by their
  root mean square for that comparison, as well as the mean absolute move
  and the largest.
- **The straddle** is the market's "implied move". It is exactly the
  expected absolute move to the first expiry, so it bounds the release's
  expected absolute move from above. It's one-to-one with the first
  expiry's at-the-money variance, so it isn't an independent check of the
  paper's estimator. What it does check is the calendar condition.
- **The expiries must sit right after the release.** With a month
  between the snapshot and the first expiry, a 2-point slope in ordinary
  vol moves the estimate by a third (section 3.7). So question 4 asks
  whether the daily chain collector (D63) should add the expiries after
  the next estimated release.
- **Where:** a page, Ctrl+K ER (ERN as an alias), and a read command,
  `python -m quant_hub.earnings`. No schema step: everything is computed
  from what's stored.
- **Two pull requests:** ERa, the math and the reactions with their
  statistical tests; ERb, the service, page, command, collector and guide.

## 2. How this was checked

- **The code:** `origin/main` at `fc56303` (D162 merged). What ER reuses:
  - `models/implied_variance.py`'s `quote_sum` (VARIANCE I1, the VIX-style
    sum with its bid/ask band);
  - `models/carry.py` (C1b, each expiry's forward and discount factor
    from put–call parity);
  - `data/company_events.py`'s `results_days`, `session` and
    `next_results` (EVT, D148);
  - FA1's statements (`data/statements.py`, D135);
  - the chain store and collector (`storage/chain_store.py`,
    `services/chain_collector.py`, D33, D63);
  - `models/variance_premium.py` for the session windows (VARIANCE I2,
    its decision 6).
- **The paper,** read 2026-12-09 in a browser. Crossref gives DOI
  10.1093/rfs/hhy060: *The Review of Financial Studies* 32(2), 646–687,
  online 2018-05-22, in print February 2019. The published version is
  open in the VU Research Portal. What ER takes from it:
  - **The model** (its eq. 2–3): constant diffusive volatility, and a
    normal log jump on each announcement date, compensated so the price
    stays a martingale. Prices are lognormal, and the Black–Scholes
    implied variance is $`\sigma^2 + T^{-1}\sum_j \sigma_{Q,j}^2`$.
  - **The term structure estimator** (its eq. 4), from two maturities
    after the announcement:

    ```math
    \sigma_{Q,\text{term}}^2 = \frac{\sigma_{t,T_1}^2 - \sigma_{t,T_2}^2}{T_1^{-1} - T_2^{-1}}.
    ```

  - **Its data choices** (section 2): at-the-money means the strike
    nearest the forward ($`K/F`$), averaging the call's and put's implied
    vols; options with less than 3 days to expiry are dropped; the term
    structure tests use the first two maturities available.
  - **Failures:** it counts the announcements where the first maturity's
    implied vol is below the second's as error dates. They're
    concentrated in companies with small announcement moves, and many of
    the most actively traded companies have none.
  - **Robustness:** its main bias is mean reversion in the diffusive
    variance. With maturities of 2 and 6 weeks and spot variance twice
    its long-run level, an 8% jump volatility reads 8.48%.
  - **Priced against realized:** on announcement days, the options'
    expected one-day volatility (the jump plus one day's diffusion)
    averaged 8.22%, against 7.42% realized: a premium of 80 basis points.
  - **The clock:** the parts read don't state the day count. Its worked
    example (at-the-money vols of 75.28% and 54.37%, at 8 and 15 days as
    stated, giving 10.26%) matches 7 and 14 calendar days (10.20% over 365,
    10.27% over 360) or 5 and 10 sessions (10.37%). 8 and 15 calendar
    days give 11.28%, with a negative forward variance between them. So
    on the paper's own example, the clock moves the answer by a point.
  - It cites Patell and Wolfson (1979, 1981), who used the same tests of
    implied volatility around announcements.
- **Massive,** read 2026-12-09 while signed in: the pricing page and the
  options aggregates documentation. The account has **Options Basic**
  (free, marked "Your plan" in the docs):
  - **Included:** all US options tickers, 5 calls a minute, 2 years of
    history (records from 2014-06-02), end of day only, reference data,
    and daily and minute aggregates.
  - **The aggregates are trades:** built only from qualifying trades. A
    contract that didn't trade has no bar that day.
  - **Not included:** quotes (Options Advanced, $199 a month), current
    Greeks and implied vols, open interest and snapshots (Options
    Starter, $29 a month and up).
  - Earnings dates and estimates are partner data (Benzinga, $99 a month
    a dataset). Nothing on the free plan has them.
- **The numbers in this document** come from a scratch script (numpy and
  the standard library's `NormalDist`). Its cases become ERa's tests
  (section 8). Prices in the synthetic worlds are closed forms
  (mixtures of lognormals), and Monte Carlo confirms them.

## 3. The priced move: the derivation

This is what `models/earnings_move.py`'s docstring will say, in
`data/synthetic.py`'s form: the model, the estimator, the clock, the
assumptions and units, when it fails, and the closed forms the tests
check.

### 3.1 The model

Let $`t_0`$ be the snapshot's time. Count time in **sessions** (section
3.3): $`N(T)`$ is the number of sessions between $`t_0`$ and the close of
day $`T`$. The release reacts in session $`R`$ (EVT's rule, section 4).
Under the pricing measure, the log return from $`t_0`$ to an expiry
$`T`$ is

```math
\ln\frac{S_T}{F_T} = -\tfrac12\Big(v\,N(T) + s^2\,\mathbf 1[T \ge R]\Big)
  + \sqrt{v}\sum_{d \le N(T)} \varepsilon_d + \mathbf 1[T \ge R]\, s\,\eta,
\qquad \varepsilon_d,\ \eta \ \text{i.i.d.}\ N(0,1).
```

- $`v`$ is an ordinary session's variance, the same for every session
  up to the second expiry.
- $`s^2`$ is the release's own variance: what its session carries
  **beyond** an ordinary session's.
- The $`-\tfrac12(\cdot)`$ term is the compensator. It makes
  $`E[S_T] = F_T`$, the forward from parity.

This is the paper's eq. (2) with business time in place of calendar time.
The sum of independent normals is normal, so $`S_T`$ is lognormal. A
European option on it, at any strike, is priced by Black's formula with
total variance

```math
w(T) = v\,N(T) + s^2\,\mathbf 1[T \ge R].
```

The smile is flat, so the at-the-money and the model-free readings agree
exactly. Section 3.6 drops the normal jump.

### 3.2 The estimator

Take two expiries after the release, $`T_1 < T_2`$, both with
$`T_j \ge R`$: the first, and the next at least 4 sessions later
(section 3.8). Their total variances are $`w_1`$ and $`w_2`$. Then

```math
w_2 - w_1 = v\,(N_2 - N_1), \qquad w_1 = v\,N_1 + s^2,
```

so

```math
\hat v = \frac{w_2 - w_1}{N_2 - N_1}, \qquad
\hat s^2 = w_1 - \hat v\,N_1 = \frac{N_2\,w_1 - N_1\,w_2}{N_2 - N_1}.
```

With $`w_j = \sigma_j^2 T_j`$ and $`N_j`$ replaced by $`T_j`$, the
second is exactly the paper's eq. (4).

**The priced move** is the reaction session's whole variance, the release
plus one ordinary session, as a standard deviation of the log return:

```math
\hat\sigma_R^2 = \hat s^2 + \hat v = \frac{(N_2 - 1)\,w_1 - (N_1 - 1)\,w_2}{N_2 - N_1}.
```

The reaction (section 4) is measured close to close, so it carries the
same ordinary session. The paper compares the same pair (its Table 9:
the jump volatility with one day's diffusive volatility added, against
realized).

**A worked example.** A stock with 25% ordinary vol and a 5% release.
Snapshot Monday at 10:00. Release Wednesday after the close, so the
reaction session is Thursday. Expiries this Friday and next.
- $`N_1 = 0.923 + 4 = 4.923`$ (the rest of Monday, section 3.3, then
  Tuesday to Friday), $`N_2 = 9.923`$.
- $`w_1 = 0.003721`$, $`w_2 = 0.004961`$; quoted as implied vols on the
  chain's calendar clock, 56.5% and 40.1%.
- $`\hat s = 5.00\%`$, $`\hat v`$ is 25% a year, and
  $`\hat\sigma_R = 5.24\%`$. The same quotes on calendar days give
  $`\hat s = 5.45\%`$.

### 3.3 The clock

**Total variance doesn't depend on the clock.** An option's price fixes
$`w = \sigma^2 T`$, whatever $`T`$ is measured in: inverting a price on
a 365-day clock and multiplying back by the same $`T`$ returns the same
$`w`$. The clock only enters the split between $`s^2`$ and the ordinary
days, through $`N_1`$ and $`N_2`$.

**Sessions, because ordinary variance arrives in sessions.** Quant Hub
already counts realized variance over NYSE sessions
(`models/variance_premium.py`, section 1). On a calendar-day clock the
weekend days enter $`N`$, and the error in $`\hat s^2`$ is

```math
v\left(N_1 - (N_2 - N_1)\frac{C_1}{C_2 - C_1}\right)
```

for calendar days $`C_j`$ and sessions $`N_j`$. With 25% vol, a 5%
release, and the snapshot at the close:

| Snapshot | Expiries | Error in $`\hat s^2`$, in ordinary days and as a share | $`\hat s`$ |
|---|---|---|---|
| Friday | the next two Fridays | 0 | 5.00% |
| Thursday | Friday (1 day), and the next | +0.29 days, +2.8% | 5.07% |
| Wednesday | Friday, and the next | +0.57 days, +5.7% | 5.14% |
| Monday | Friday, and the next | +1.14 days, +11.3% | 5.28% |
| Monday | Friday, and two weeks on, over a holiday | +1.43 days, +14.2% | 5.34% |

**The sessions:** $`N(T) = f + n(T)`$.
- $`n(T)`$ counts the NYSE sessions after the snapshot's day, up to and
  including the expiry's day (`data/trading_calendar.py`). Equity options
  expire at that day's close.
- $`f`$ is the share of the snapshot day's session still to come:
  $`(16{:}00 - t_0)/6.5\text{ h}`$, clipped to $`[0, 1]`$, and 0 on a
  day without a session.

VARIANCE I2's windows leave the rest of the snapshot's day out. Here that
would add $`f\,v`$ to $`\hat s^2`$, up to 9.5% of it for a 5% release at
25% vol, so it's counted. Counting it evenly over the session's hours
ignores the overnight share of a day's variance. The error that leaves
is a fraction of one ordinary session's variance, at most.

Early closes (13:00) aren't modelled, as in EVT.

### 3.4 Units and the shown number

- $`w_j`$, $`\hat s^2`$, $`\hat v`$ and $`\hat\sigma_R^2`$ are variances
  of log returns, unannualized: totals over their sessions.
- **Shown:** $`\pm\hat\sigma_R`$ as a percent, "priced ±5.2% (one
  standard deviation of the reaction day)". $`\hat v`$ is shown
  annualized, $`\sqrt{252\,\hat v}`$, as "ordinary days: 25%", for
  comparison with the chain's vols.
- **Log returns against percent moves:** at 5% they differ by an eighth
  of a point ($`e^{0.05} - 1 = 5.13\%`$). Reactions are log returns
  wherever they're compared with the priced move, and percent moves in
  the table.

### 3.5 Each expiry's variance: model-free, with the at-the-money reading beside it

**The model-free reading** is `quote_sum`'s `mid` for the expiry: the
VIX-style sum of out-of-the-money quotes (VARIANCE I1, section 3). It
reads

```math
w^{MF} = -2\,E\!\left[\ln\frac{S_T}{F}\right]
= E\!\left[\textstyle\int\sigma^2\right] + 2\,E\!\left[e^{J} - 1 - J\right]
```

(VARIANCE I1, section 5). For a jump $`J`$, $`2(e^J - 1 - J) = J^2 +
J^3/3 + \dots`$, so this is the release's $`E[J^2]`$ up to the skewness
term. For a symmetric jump the cubic term cancels.

**Variance adds over time in this reading for any distribution.** That's
exactly what the estimator assumes. It needs no normal jump: only that
the ordinary sessions carry the same variance. So $`\hat s^2_{MF}`$
estimates $`2E[e^J - 1 - J]`$ for any jump shape.

**The at-the-money reading** is the paper's. ER takes it the paper's
way, from the call and put implied vols averaged at each strike. It
interpolates total variance linearly in $`k = \ln(K/F)`$ to $`k = 0`$
between the two strikes that bracket the forward, rather than taking the
nearest strike. At $`K = F`$ the call's price alone fixes it:

```math
\frac{C(F)}{D\,F} = 2\,\Phi\!\left(\tfrac12\sqrt{w^{ATM}}\right) - 1
\quad\Longleftrightarrow\quad
w^{ATM} = \left[2\,\Phi^{-1}\!\left(\tfrac12 + \frac{C(F)}{2DF}\right)\right]^2 .
```

It reads the variance a lognormal would need to give the at-the-money
price. That's right only when the move to expiry is lognormal.

**Not SVI's smile.** The fitted SVI slices (`fit_surface`) aren't used for
the release's expiries. Raw SVI is convex in $`k`$. Before a release the
smile can be concave near the money, the shape of a two-way move, and SVI
can't follow that. Both readings come from the quotes directly.

### 3.6 Why the model-free reading leads: the shape of the move

The release's move needn't be normal. The market may price a jump either
way (two-way: a bimodal move) or mostly small moves with a fat tail. Each
world below is a mixture of lognormals, so every option has a closed-form
price: 25% ordinary vol, expiries $`N_1, N_2`$ sessions out. The
"true" column is $`\sqrt{E[J^2]}`$.

| The release's move | Sessions | True | At the money | Model-free |
|---|---|---|---|---|
| Normal, 5% | 3, 8 | 5.00% | 5.00% (−0.1% in variance) | 5.00% (−0.06%) |
| Two-way, ±5% | 3, 8 | 5.00% | 5.93% (+40.7%) | 5.00% (−0.10%) |
| Two-way, ±5% | 5, 10 | 5.00% | 5.76% (+32.6%) | 5.00% (−0.10%) |
| Two-way, ±5% with a 1% spread | 5, 10 | 5.10% | 5.80% (+29.5%) | 5.10% (−0.10%) |
| Two-way, ±8% | 5, 10 | 8.01% | 9.79% (+49.4%) | 8.00% (−0.27%) |
| Fat-tailed: 80% N(0, 3%), 20% N(0, 9.6%) | 5, 10 | 5.06% | 4.43% (−23.4%) | 5.07% (+0.04%) |

- **At the money, the shape leaks into the number.** A two-way move puts
  more weight near ±a than a normal of the same variance, so the
  at-the-money option is dearer and the reading is higher. A fat tail
  does the opposite.
- **The gap between the two readings tells the shape.** At the money
  above model-free: the options price a move either way more than a bell
  curve would. Below: small moves are likelier, with a fat tail. The page
  shows both, with that sentence (question 1).
- **The model-free reading costs quotes.** It needs the wings. The daily
  collector's chains are wide for exactly this reason (VARIANCE I3: −6 to
  +3 at-the-money standard deviations, up to 41 strikes). A narrow chain
  (the default request, −2.5 to +1.5) leaves out up to a quarter of the
  variance on a steep skew (VARIANCE I1, section 4). The model-free
  reading is used when both expiries' quoted strikes reach at least 3
  standard deviations below the forward and 2 above (a flat smile misses
  under 2.5% of its variance there). Otherwise the page leads with the
  at-the-money reading and says why.

### 3.7 Assumptions, and what each costs

1. **One release between the snapshot and $`T_2`$,** and no other jump
   priced (no other company event, no index event). An ex-dividend date
   before $`T_2`$ is no jump, since the forward carries it, but it's
   named on the card (S2's stored dividends). American calls may carry
   an early-exercise premium ahead of one.
2. **Ordinary variance is the same in every session up to $`T_2`$.** The
   cost is the slope of ordinary vol between $`[t_0, T_1]`$ and
   $`[T_1, T_2]`$: an error of $`(v_{0,1} - v_{1,2})\,N_1`$. For a 5%
   release at 25% vol, against a 2-point slope:

   | $`N_1`$, $`N_2`$ | Vol 25% → 27% | Vol 25% → 23% |
   |---|---|---|
   | 3, 8 | 4.87% (−5% in variance) | 5.11% (+5%) |
   | 5, 10 | 4.79% (−8%) | 5.19% (+8%) |
   | 21, 42 (monthly expiries) | 4.04% (−35%) | 5.74% (+32%) |

   **So the expiries must be the first after the release,** with the
   snapshot close to it. The paper's own bias check (maturities of 2 and
   6 weeks, spot variance twice its long-run level) gives 8.48% for 8%,
   12% in variance. That's between the middle row and the bottom one, as
   its first maturity is.
3. **European quotes.** As everywhere in Quant Hub (C1b), the quotes are
   read as European, with each expiry's forward and discount factor
   from parity. Both readings use out-of-the-money options, or average
   the call and the put, where the early-exercise premium is smallest.
4. **The release date is right** (section 3.8).
5. **No risk premium is removed.** The number is what the options
   **price**, not a forecast of the move. The paper found the priced move
   above the realized one on average (8.22% against 7.42%). ER shows the
   two side by side and never mixes them.

### 3.8 When it fails, and what the page says

- **Negative ordinary variance ($`w_2 < w_1`$).** The calendar check
  (VARIANCE I1, section 6) fails: $`\hat v < 0`$. Then $`\hat s^2 >
  w_1`$: the release would carry more than the whole first expiry. The
  page says: "The two expiries' quotes put less variance in the later
  one, so they can't separate the release from the ordinary days.
  Nothing is shown." The bid/ask band is checked first. If
  $`\hat v \ge 0`$ somewhere inside it, the number is shown, marked
  "inside the quotes' spread".
- **Negative release variance ($`\hat s^2 < 0`$).** The front expiry
  carries less than its share of ordinary days: in implied vols, the
  first expiry's is below the second's. These are the paper's "error
  dates". Either the quotes are noisy (the paper's explanation, for
  companies with small releases), there's no release before $`T_1`$, or
  the date is wrong. If the release actually comes after $`T_1`$ (and
  before $`T_2`$), then

  ```math
  \hat s^2 = -\frac{N_1\,s^2}{N_2 - N_1} < 0,
  ```

  so a negative estimate also flags a wrong date. The page says: "The
  quotes price no release before {T1}: is the date right?"
- **An expiry before the release.** Not used: both expiries must have
  $`T_j \ge R`$. An expiry on the reaction day itself is used. It
  includes the whole reaction session, since it expires at its close.
- **Expiries too close together.** The quotes' error in $`\hat s^2`$ is
  amplified by $`N_2/(N_2 - N_1)`$ from $`w_1`$ and by $`N_1/(N_2 -
  N_1)`$ from $`w_2`$. So $`T_2`$ is the first stored expiry at least 4
  sessions after $`T_1`$. With Monday, Wednesday and Friday expiries
  listed, that skips the ones two sessions apart.
- **Fewer than 3 days to the first expiry.** The paper drops these, for
  their microstructure. ER keeps the collector's own floor (2 calendar
  days, `ChainRequest.min_dte`) and shows the days.
- **No two-sided quotes near the money,** or a quote sum that can't be
  formed (`quote_sum` returns None). The at-the-money reading is used if
  it exists; else nothing, with the reason.
- **The band from the quotes.** Every $`w_j`$ has a bid and an ask sum
  (`quote_sum`'s band, model-free). $`\hat\sigma_R^2`$ rises with
  $`w_1`$ and falls with $`w_2`$, so its band is

  ```math
  \Big[\hat\sigma_R^2(w_1^{bid}, w_2^{ask}),\ \hat\sigma_R^2(w_1^{ask}, w_2^{bid})\Big].
  ```

  The same bounds apply to $`\hat s`$. For a true $`s`$ of 5%, with
  implied vols of 52% and 38% three and eight sessions out (on a
  252-session year), $`\hat s`$'s band for a half-spread at each expiry
  of:
  - half a vol point gives 4.83–5.17%;
  - one point, 4.65–5.33%;
  - two points, 4.26–5.64%.

### 3.9 The straddle, and what it checks

**The straddle at the forward is the expected absolute move, exactly.**
For European options at $`K = F`$, $`C = P`$ by parity, and

```math
\frac{C(F) + P(F)}{D\,F} = E\left|\frac{S_{T_1}}{F} - 1\right| .
```

No model is involved. Quotes sit at listed strikes, so ER interpolates
the straddle's mid linearly in strike between the two strikes that
bracket $`F`$. Its convexity makes that an overstatement, which is small
for strikes within a percent of the forward.

**It bounds the release's expected absolute move from above.** Write the
move to $`T_1`$ as the reaction session's $`X_R`$ plus the other
sessions' $`X_O`$, independent with mean about 0. By Jensen's inequality,
given $`X_R`$,

```math
E|X_R + X_O| \ \ge\ E|X_R| .
```

So the straddle overstates the release's move by the other sessions'
share: in the worked example, 4.87% to Friday against 4.18% for the
reaction day alone, under a normal jump.

**It bounds the expected absolute move, not the standard deviation.**
$`E|X| \le \sqrt{E[X^2]}`$ always, so the straddle can sit below
$`\hat\sigma_R`$ without anything being wrong: 4.87% against 5.24% in
the worked example.

**It's one-to-one with the first expiry's at-the-money variance**
(section 3.5's formula). So against the paper's estimator it's no
independent check: in the at-the-money reading, the release's move is
below the straddle exactly when $`\hat v \ge 0`$. What the straddle
gives the page:
- the market's own "implied move", the number traders quote, and how
  much of it the ordinary days take;
- the calendar condition, in its plainest words.

The independent checks are the other reading (section 3.6), the quotes'
band (section 3.8), and the record of priced against realized moves
(section 4).

### 3.10 Closed forms for the tests

- **The lognormal world:** $`\hat s^2 = s^2`$ and $`\hat v = v`$
  exactly, at any sessions, for both readings.
- **Two-way and fat-tailed worlds:** the model-free $`\hat s^2`$ equals
  $`2E[e^J - 1 - J]`$, which is $`2\ln\cosh a`$ for a compensated jump
  of ±a. The at-the-money reading is off by section 3.6's amounts.
- **A wrong date:** $`\hat s^2 = -N_1 s^2/(N_2 - N_1)`$.
- **The straddle:** at $`K = F`$, $`2(2\Phi(\sqrt{w}/2) - 1)`$ in the
  lognormal world; in the mixtures, equal to a Monte Carlo
  $`E|S_T/F - 1|`$ within three standard errors.
- **The clock:** on a calendar with a weekend and a holiday, sessions
  give $`s^2`$ exactly, and calendar days give the error formula of
  section 3.3.

## 4. The reaction

**The session** is EVT's rule (D148, review point C). The results 8-K's
acceptance time in New York says when the market saw it:
- **before the open:** that day's session reacts;
- **during the session:** that session (the move includes the hours
  before the release);
- **after the close, or on a day without a session:** the next session.

**The reaction** is the reaction session's close against the close
before it:

```math
r = \ln\frac{C_R}{C_{R^-}}, \qquad
r - r_{SPY} \ \ \text{(against SPY, the same session)} .
```

- **The closes:** the stock's and SPY's stored daily bars. Adjusted
  closes (D38) when stored, so an ex-dividend on the reaction session
  isn't read as a fall. Else traded closes, and a split-sized gap (D57)
  leaves the release out of the averages, named.
- **A missing bar** for the reaction session or the one before leaves
  the reaction blank, named.
- **Against SPY:** the difference, $`\beta = 1`$ (question 6). On a
  release day the stock's move dwarfs the market's, and a fitted beta
  adds a window to choose.
- **The 8-K's time stands for the release's.** A company whose press
  release went out before the open, but whose 8-K was accepted after
  17:30, would have its reaction read a session late. ERb measures this
  on the stored history, as EVT measured its estimate: how often the
  largest move among the three sessions around a release is the one EVT
  picks.

**The history,** over the releases with a reaction:
- the count, and how many have a priced move;
- the mean absolute move, the root mean square, and the largest (with
  its date);
- the share of releases that moved up;
- a dot plot of the reactions over time, with each release's priced
  $`\pm\hat\sigma_R`$ where a stored chain existed before it.

**Priced against moved.** For releases with both, the page sets the
priced moves' root mean square (averaged in variance) against the
reactions' root mean square. In
variance, $`E[r^2] = s^2 + v`$ under the model, whatever the jump's
shape, so they're comparable without a shape assumption (question 3).
**The sample is small,** and the page says so:

| Releases | The root mean square over the true standard deviation, 5th to 95th percentile |
|---|---|
| 8 (two years) | 0.58 to 1.39 |
| 20 (five years) | 0.74 to 1.25 |
| 40 (ten years) | 0.81 to 1.18 |

Normal moves; fatter tails widen it. So two years can't tell a 20% gap
between priced and moved, and the page doesn't claim one. The note under
the comparison gives the interval for its count.

## 5. The quarter's figures

Each release's row shows the quarter it reports. The figures come from
FA1's quarterly statements (D135), as on the Financials and Earnings
matrix pages:
- **revenue** and **diluted EPS**, and each one's change from the same
  quarter a year before;
- **the quarter** is the latest fiscal quarter that ended before the
  release, within 100 days of it;
- **not yet filed:** the 10-Q or 10-K can come days after the 8-K. Until
  its facts are stored the cells say "in the 10-Q, not yet filed".
- **The fourth quarter's EPS** is missing for most companies: a 10-K
  reports the year's EPS, and FA1 never derives per-share figures (EM's
  review point). The cell says so. Q4 revenue is FA1's derived cell
  (the year less three quarters), marked derived as on Financials.

The 8-K's own exhibit (99.1) isn't parsed. It's a press release, with no
tagged figures.

## 6. The data, and what's missing

**What feeds ER (all stored already):**

| What | Table, through | From | Fills it |
|---|---|---|---|
| Results days and their sessions | the filing index, `FundamentalsService` (S1) | the SEC | Fetch on EVT, or ER's own Fetch |
| The next release's date | estimated from the results days (EVT, D148) | — | as above |
| Revenue and diluted EPS | FA1's facts (D135) | the SEC | Fetch from SEC on Financials, or ER's Fetch |
| The stock's and SPY's closes | `bars` (D38) | IBKR, Massive, or another bar source | sync on the Regression page |
| Option chains | `option_chains`, `option_quotes` (D33) | IBKR, with TWS | Fetch & fit on the Volatility Lab; Collect today's chains on Data; the daily collector (`[collect] chains`, D63) |
| Dividends ahead (a note) | S2's dividends | Massive | Fetch on Dividends or EVT |

**No schema step.** Nothing new is stored. Each priced move is computed
from its snapshot when the page or command asks. Two expiries' quote sums
take milliseconds.

**What the free plans don't give:**
- **No option quotes from Massive's free plan.** Options Basic gives trade
  bars only, end of day, 2 years. Quotes, implied vols and snapshots are
  paid. So **the priced move needs IBKR's chains**, and only exists for
  days the app ran connected: nothing is backfilled (D63).
- **No earnings calendar:** the next date is EVT's estimate, ±7 days in
  96% of past releases. Question 5 adds a date the user types.
- **No estimates,** so no beat or miss (D137, D144).
- **History is as long as both the filings and the closes.** The results
  8-Ks go back as far as S1's stored index (EVT measured its estimate on
  releases from 2012). The closes go as far as the stored bars
  (Massive's free plan: 2 years).

**What the page says when something is missing.** Each message names its
fix (G5, D159), and the guide's entry quotes it (the quote test, D160):

| Missing | The page says |
|---|---|
| No SEC identity | "Fetching needs `[sec] identity = "Your Name you@example.com"` in settings.toml (then restart). What's stored shows either way." (EVT's wording) |
| No results 8-Ks stored | "No results releases stored for MSFT: Fetch reads its SEC filing index." |
| No closes for the stock or SPY | "No stored daily closes for MSFT: sync them on the Regression page." The releases are listed without reactions. |
| No statements | Revenue and EPS cells: "Fetch from SEC on Financials." |
| No stored chain | "No option chain stored for MSFT: Fetch & fit on the Volatility Lab with TWS connected, or add MSFT to `[collect] chains`." The history still shows. |
| A chain, but no usable expiries | "The newest MSFT chain (Dec 8, 10:02) has no two expiries after Jan 28 at least 4 sessions apart." With question 4's collection, this should be rare for collected names. |
| No estimate (under a year of results) | "No results day a year back to estimate the next from: type the date if it's announced." |
| A past release with no chain before it | Its Priced cell is blank, "no chain in the week before". |
| A failure of section 3.8 | Its sentence, with the expiries and their vols. |

## 7. Where it shows

**The page,** Ctrl+K **ER**, with **ERN** as an alias (Godel's code; ours
has no estimates, and the page's title says "Earnings (no estimates)").
One company at a time, by ticker or name, as EVT and DES look them up.
On the card grid (D56):
- **Next release:**
  - the date: EVT's estimate, labelled with its ±7 days, or a date typed
    in with its session (question 5);
  - **priced ±x%** with the band, the reading it came from, and the
    at-the-money reading beside it with the shape sentence;
  - the straddle's implied move to the first expiry, and how many
    ordinary sessions it holds;
  - the chain used: the snapshot's time, the two expiries, their vols
    and sessions;
  - any note from section 3.8, and an ex-dividend date between the
    expiries.
- **Releases,** a table, newest first: the date and session, the
  quarter, revenue and EPS with their changes, the reaction, against
  SPY, and the priced move where a chain existed. A row's double-click
  opens the 8-K on EDGAR, as EVT's do.
- **History** (side panel): section 4's figures, and priced against
  moved with its interval.
- **Reactions** (chart): section 4's dot plot.
- **Fetch:** the SEC index (EVT's step) and the statements (FA1's), as
  one `StepChain`. Closes and chains are named with their own fixes,
  since they come from elsewhere. With TWS connected, "Fetch the
  release's chain" asks IBKR for the expiries ER needs (question 4).

**The read command:** `python -m quant_hub.earnings MSFT AAPL
[--watchlist] [--releases 8] [--json]`. It gives the next release and its
priced move, the history's figures and the last releases, as text or
JSON, for scripts and agents, as `timeline` and `news` do (D148, D149).

**The past releases' priced moves** come from the newest stored snapshot
before each release's acceptance time, within 5 sessions of it. Further
back, assumption 2's error grows (section 3.7).

**Choosing the expiries:**
- **For the next release,** on EVT's estimate: $`T_1`$ is the first
  stored expiry on or after the session that would react to a release 7
  days past the estimate. Then 96% of releases fall before it. On a typed date: the
  first expiry on or after its reaction session.
- **For a past release:** its known session.
- **Then $`T_2`$:** the first stored expiry at least 4 sessions after
  $`T_1`$.

**Collection (question 4).** The collector's chains target 7, 30, 60, 91,
182 and 365 days. A release more than a week away therefore gets a
month-out first expiry, the bottom row of section 3.7's table.
- **The change:** for each `[collect] chains` name with an estimated (or
  typed) release within 21 days, the request also asks for the listed
  expiries ER would choose: the first on or after the estimate's reaction
  session, the first a week past it, and the first 4 sessions after
  that.
- **Its cost:** at most three more expiries a name, on the days before a
  release.
- **Where:** a pure rule in `data/options.py` (`expiries_after`), beside
  `select_expiries`.

**The layers:**
- **`data/earnings.py`** (pure): the reaction rules, the history's
  figures, matching a release to its quarter, and choosing the expiries.
- **`models/earnings_move.py`:** section 3, on `quote_sum`, `carry` and
  the implied-vol inversion. Hence `models/`: D144's plan put the priced
  move in `data/`, but `data/` can't import `models/`, and VARIANCE I1
  and C1b live there.
- **`services/earnings.py`:** gathers the filings, statements, closes and
  chains, on the task worker.
- **`gui/pages/earnings.py`:** shows.
- **`earnings.py`** (the read command, beside `timeline.py`).

**Threading:** the service runs on the TaskRunner's worker (database
reads, and the network on a fetch). The page only renders what it
returns. A chain fetch goes through `ChainService`, as the Volatility
Lab's does.

**The canon:** Dubinsky, Johannes, Kaeck and Seeger (2019) enters
`data/canon/derivatives.json`, verified through Crossref,
`lives_in` `models/earnings_move.py`. It builds on Merton (1976), whose
jumps its model times to the announcement, and sits beside the variance
papers the model-free reading uses (Carr & Madan 1998, Britten-Jones &
Neuberger 2000), all already in the canon.

## 8. The tests

**ERa: the math and the reactions** (`tests/test_earnings_move.py`,
`tests/test_earnings.py`), all on synthetic data.

The priced move, in closed form:
1. **The lognormal world:** chains priced by Black's formula with
   $`w = vN + s^2`$, at several session pairs. The at-the-money reading
   recovers $`s^2`$ and $`v`$ to $`10^{-10}`$. The model-free one goes
   through the real `quote_sum` on dense strikes, so its tolerance is
   that sum's discretization error, measured in the test first.
2. **The shape:** two-way (±5%, ±8%) and fat-tailed mixtures. The
   model-free $`\hat s^2`$ is within 0.5% of $`2E[e^J - 1 - J]`$; the
   at-the-money reading is off by section 3.6's amounts, with the sign
   asserted.
3. **The clock:** a calendar with a weekend and a holiday. Sessions give
   $`s^2`$ exactly. Calendar days give section 3.3's error formula. The
   fraction $`f`$ before the open, during the session and after the
   close.
4. **The failures:** the wrong date gives $`-N_1 s^2/(N_2 - N_1)`$ and
   its message; $`w_2 < w_1`$ the calendar message; an expiry before the
   release is never chosen; expiries closer than 4 sessions are skipped.
5. **The band:** bid and ask chains around a known world. The band
   contains the mid estimate, and the truth when the quotes bracket the
   true prices.
6. **The straddle:** the identity at $`K = F`$ in the lognormal world,
   and against Monte Carlo in the mixtures (three standard errors). The
   bound $`E|X_R| \le`$ the straddle's move, and the worked example's
   4.87% against 5.24%.
7. **The slope:** section 3.7's table reproduced.

Statistical, with a known jump:

8. **The simulator first.** Daily paths with session variance $`v`$ and
   one release of standard deviation $`s`$, simulated in log space as
   `synthetic.py` does. Their Monte Carlo option prices match the closed
   form within three standard errors, so the simulated world is the
   priced one.
9. **Priced against moved:** many simulated releases, each with its
   chain priced on the same $`(v, s)`$. The 95% interval of the
   reactions' mean $`r^2`$ contains $`\hat\sigma_R^2`$. Over repeated
   samples the interval covers the truth about 95% of the time
   (the scratch run: 91% with 40 releases, from the skew of $`r^2`$; the
   test's band allows for it). The root mean square's spread matches
   section 4's table.
10. **The reaction rules:** the recorded acceptance times EVT's tests
    already hold (MSFT and AAPL, summer and winter), a Friday
    after-close release reacting Monday, a holiday, and a release during
    the session. Against SPY; a missing bar; a split-sized gap.
11. **The quarter:** matching a release to its quarter, not yet filed,
    and Q4's EPS note.
12. **The history's figures** on small known vectors.

**ERb: the service, the page, the command:**

13. **The service:** the newest snapshot before the acceptance time,
    within 5 sessions; the expiries' rule on estimated and typed dates;
    each missing piece's message.
14. **The collector:** the extra expiries asked within 21 days of a
    release, and not otherwise.
15. **The page:** a smoke test at 1280 px with Windows fonts, and the
    guide's quote test (`tests/test_guide_empty_states.py`) on its empty
    states.
16. **The command:** text and JSON.
17. **The guide and the roadmap:** the page's entry in
    `docs/guide/pages/companies.md`, its rows in `data.md` and
    `first-run.md`; `tests/test_guide.py` and `tests/test_roadmap.py`.
18. **The layering and the canon:** `tests/test_layering.py`,
    `tests/test_literature.py`.

**Rendering:** at 1920 and 1280 px, on a scratch store with MSFT's real
filings and closes, and synthetic chains (a real chain if one is
stored).

## 9. The split

ER is "medium" in D144's plan. Two pull requests, each on the
maintainer's go:
- **ERa:** `models/earnings_move.py`, `data/earnings.py`, the canon
  entry, tests 1–12. No page, so the derivation can be read against its
  code and tests alone.
- **ERb:** the service, the page, the command, the collector's expiries,
  the guide and the roadmap, tests 13–18.

## 10. The answers (approved)

Approved 2026-12-09, all nine as recommended (D164). The questions as
they were asked:

1. **Each expiry's variance.**
   - **Recommended:** model-free (the VIX-style quote sum, VARIANCE I1)
     leads. The paper's at-the-money reading is shown beside it, with the
     shape sentence. When the wings are too short (section 3.6), the
     at-the-money reading leads, and the page says so.
   - **The alternative:** the paper's at-the-money reading alone. It's
     simpler and uses only the most liquid quotes, but section 3.6 shows
     it off by 25–50% in variance whenever the move isn't bell-shaped.
2. **The clock.**
   - **Recommended:** NYSE sessions, with the rest of the snapshot's
     session counted (section 3.3). It's consistent with VARIANCE I2's
     realized windows.
   - **The alternative:** the chain's calendar days over 365, as the
     paper's formula is usually read. Up to 14% high in variance on
     ordinary calendars.
3. **The priced move's units.**
   - **Recommended:** one standard deviation of the reaction session,
     $`\sqrt{\hat s^2 + \hat v}`$, against the past reactions' root mean
     square: the paper's Q-vol against P-vol. It needs no assumption
     about the move's shape. The history still shows the mean absolute
     move and the largest, as D144's plan has it.
   - **The alternative:** the expected absolute move,
     $`\sqrt{2/\pi}\,\hat\sigma_R`$, against the mean absolute reaction.
     It's closer to the straddle's "implied move", but right only for a
     normal move.
4. **Collecting the expiries ER needs.**
   - **Recommended:** yes, in ERb. For each `[collect] chains` name with
     a release within 21 days, the daily collector adds the expiries
     after it. ER also gets a "Fetch the release's chain" button when TWS
     is connected.
   - **The alternative:** ER reads what's stored as it is. A release more
     than a week away then gets month-out expiries, and section 3.7's
     error of a third.
5. **The next release's date.**
   - **Recommended:** EVT's estimate, with the first expiry a week past
     it (so 96% of releases fall before it). Plus a date field for the
     date the company announced, used as given. The typed date is kept
     with the page's saved state, not in the store.
   - **The alternative:** the estimate only.
6. **Against SPY.**
   - **Recommended:** the stock's log return less SPY's over the same
     session ($`\beta = 1`$).
   - **The alternative:** less $`\hat\beta\,r_{SPY}`$, with $`\hat\beta`$
     from a year of daily returns ending before the release (a market
     model, as event studies use).
7. **Where it shows.**
   - **Recommended:** a page (Ctrl+K ER, ERN as an alias) and the read
     command `python -m quant_hub.earnings`.
   - **The alternative:** the page only. A DES card and an EVT column
     are left for later either way.
8. **Past priced moves from Massive's free options bars.** Options Basic
   has two years of daily trade bars for every contract. From them, the
   priced move of the last eight releases could be estimated now, rather
   than waiting for snapshots to accrue.
   - **Recommended:** later, as its own milestone after ER, if at all.
     Trade closes aren't quotes: each prints at its own time, often not
     at the stock's close, and an untraded contract has no bar. About
     eight calls a release at 5 a minute is fine. But the estimator
     amplifies price errors (section 3.8), so the noise needs measuring
     against stored IBKR chains first.
   - **The alternatives:** in ERb, or never.
9. **The split.**
   - **Recommended:** two pull requests, ERa and ERb (section 9).
   - **The alternative:** one.

## 11. What stays out, and possible later

- **Stays out:**
  - estimates, beat or miss, and guidance (no free source);
  - transcripts (TRAN);
  - the 8-K exhibit's text;
  - a forecast of the move. The priced move is what the options price,
    shown beside what happened, never a voice's claim.
- **Possible later:**
  - **The market's own date.** Fit every stored expiry at once,
    $`w_j = v N_j + s^2 \mathbf 1[T_j \ge R]`$, by least squares over
    the candidate sessions $`R`$. The best $`R`$ is the date the options
    price, and the residual checks assumption 2. It needs weekly
    expiries on both sides of the release.
  - **An expiry before the release,** to measure $`v`$ over
    $`[t_0, T_0]`$ rather than $`[T_1, T_2]`$. It's a special case of
    the fit above.
  - **A priced move on EVT's Next up** and a DES card.
  - **Massive's options bars for past releases** (question 8).

## 12. Fit with the hard rules

- **No orders.** ER reads stored data, the SEC and, on request, IBKR's
  quotes, as the Volatility Lab already does.
- **Layering:** section 7. `data/` imports nothing above it; the priced
  move is in `models/`; the page calls the service on the worker.
- **Only the GUI thread touches widgets:** the service runs on the
  TaskRunner; the page renders its result.
- **The GBM exemplar:** section 3 is the docstring. Inputs are validated
  (positive variances, ordered expiries, sessions at least 1). Every
  constant is named and explained: 7 days of the estimate's 96% band, 4
  sessions between expiries, 5 sessions to a past release's snapshot, 21
  days ahead for collection, 3 and 2 standard deviations for the wings,
  and 100 days from a quarter's end to its release (a 10-K is due 60 to
  90 days after the year ends).
  The tests include statistical ones against closed forms.
- **No new dependency:** numpy, pandas and the standard library;
  pyqtgraph for the plot.
- **For anyone:** one company at a time, or the user's own
  `[collect] chains` list. Nothing names a person's holdings.
- **Terms:**
  - Massive's data never goes in commits, docs or fixtures. The tests'
    chains and closes are synthetic.
  - The SEC's public filings may be recorded as fixtures, as EVT's are.
