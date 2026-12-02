# A merger-arbitrage voice for the desk: the plan

**Status: proposed 2026-12-01 (D128), for the maintainer's review.**
Planning only: no code has changed. Each milestone needs the
maintainer's go (**do not build ahead**, AGENTS.md hard rule 5). The deal
in the examples is made up; MSFT stands in for a target and AAPL for an
acquirer, and their numbers aren't theirs.

**Where this lives (D127).** The plan and its decision are Quant Hub's:
everything here is general (anyone could run a merger-arbitrage voice on
their own book), so it's written for anyone, and each milestone is one PR
here with its own decision. "You" below is whoever runs Quant Hub.

Contents:
1. Why this voice
2. The strategy, honestly
3. The deal universe from SEC filings
4. The spread, and what it returns
5. The completion probability
6. The voice
7. Tests
8. Milestones
9. Fit with the hard rules
10. Decisions for the maintainer
11. Papers
12. Loose ends found on the way
13. Doc changes on approval

## 1. Why this voice

- **The need:** a simple systematic strategy whose **risk is mostly
  unrelated to the market's**, with a **positive expected-return proxy**,
  that runs **long-only** in accounts that can't short or borrow (a US
  cash account, an IRA), at small size: hundreds of dollars a position.
- **Merger arbitrage fits.** Buy a target after a definitive cash (or
  stock) deal is announced, and earn the spread if it closes. The spread
  is the market's own expected-return proxy.
- **The order:** plan it, then build it one milestone at a time. Like
  every voice, it earns a scored record before anyone should put money
  behind it.
- **What's derived here, before any code:** the deal universe from
  EDGAR; the spread and its annualized return; a completion probability
  against a base rate; the voice's assumption, claims, scoring and
  proposal; tests; milestones.

## 2. The strategy, honestly

**What it earns.** After a cash deal is signed, the target trades below
the offer. If the deal closes, the holder gets the offer; if it breaks,
the target falls back toward where it traded before. The gap pays for
that risk.

**The evidence** (section 11 says how much of each was read):
- **Mitchell and Pulvino (2001):** 4,750 cash and stock deals,
  1963–1998.
  - **The return:** about **4% a year over bills** after transaction
    costs, by a contingent-claims benchmark; 10.3% before costs.
  - **The shape:** in flat and rising months, 0.5% a month over bills
    with **β about 0**. In months the market falls 4% or more, **β 0.50**.
    So it behaves like selling index puts: steady small gains, and rare
    large losses that come with the market's.
  - **For cash deals alone,** the down-market β is **0.77** (stock deals:
    0.15). A long-only book can only hold cash deals (4.4), so that's
    the number that applies.
  - **Why it rises in crashes:** deals fail more after market falls. A 5%
    fall in the market raised the month's ratio of failed to active deals
    from 0.050 to 0.059 (their failure: any deal where the arbitrageur
    lost money, cut terms included).
  - **Timing:** 59.3 trading days on average from announcement to
    resolution: 64.2 for deals that closed, 39.2 for deals that failed.
- **Baker and Savaşoğlu (2002):** 0.6–0.9% a month over 1981–1996,
  which they attribute to limited arbitrage: arbitrage capital is scarce
  next to the risk it would bear, so the spread pays more than the
  risk's fair price.
- **Lin and Ricks, "How Deals Die" (2024):** 5,058 definitive
  agreements with US public targets, 1996–2020. About **9% broke in
  quiet periods and 12% in turbulent ones** (failing to close on the
  announced terms: topping bids and cut prices count).

**What it isn't:**
- **Not market-neutral in a crash.** "Orthogonal" holds in ordinary
  months only. The sleeve is a second, smaller exposure to exactly the
  months a stock book already fears. Section 6.7 sizes for it.
- **Not big money at this size.** At the worked example's numbers (5.7),
  a deal sized to lose $100 on a break expects about $4–5 over bills in
  four months; eight of them, about $110 a year. What it buys is a second
  return stream with a record, and a desk that reads deals.

## 3. The deal universe from SEC filings

### 3.1 What a deal leaves in EDGAR

Form names as EDGAR lists them. M1 checks each against a year of daily
indexes, since EDGAR has renamed some schedules recently.

| Form | Filed by | When | What's in it |
|---|---|---|---|
| **8-K, item 1.01** | target and acquirer | within four business days of signing | the agreement was signed; the merger agreement as exhibit 2.1, the press release as 99.1 |
| **DEFA14A** | target | announcement day, then as the vote nears | the press release and other soliciting material |
| **PREM14A, DEFM14A** | target | weeks after signing; the definitive one before the vote | the merger proxy: terms, the background (with the unaffected date), conditions, expected timing, the meeting date |
| **SC TO-C, SC 14D9-C** | bidder, target | announcement of a tender offer | communications before it starts |
| **SC TO-T** (and /A) | bidder | the offer's start, usually within ten business days of signing; amendments for extensions and results | price, expiration, conditions (minimum tender, antitrust) |
| **SC 14D9** | target | with the offer | the board's recommendation |
| **S-4 / F-4, 425** | acquirer | stock deals | the shares issued; communications |
| **SC 13E3** | the buying group | going-private deals | the affiliates' statement |
| **8-K, item 5.07** | target | after the vote | the result |
| **8-K, items 2.01, 3.01, 5.01** | acquirer, target | at completion | completion, the delisting notice, change of control |
| **25-NSE** | the exchange | at completion | removal from listing |
| **15-12B, 15-15D** | target | after completion | registration ends |
| **8-K, item 1.02** | target | at termination | the agreement was terminated |

### 3.2 What to extract

Each deal is one record, and its **terms** are versioned: a bump, a cut
or a new expected date is a new version, dated by the filing that
announced it.

| Field | Meaning | Where it's found |
|---|---|---|
| target | CIK, name, ticker at announcement | the index line; `sec_tickers` (W5) by CIK |
| acquirer | name, CIK if public | the 8-K, the press release |
| announced | the first public filing's date | the 8-K or DEFA14A |
| **kind** | cash, stock, mixed; CVR or collar flags | the press release |
| **structure** | one-step merger (a vote) or tender offer | DEFA14A vs SC TO-C |
| **O** | cash per share | "…$X per share in cash" |
| k | shares of the acquirer per share (stock deals) | "…X shares of … for each share" |
| collar | floor and cap on the acquirer's price, fixed-value or fixed-ratio | the agreement |
| **window** | expected close as a date range | "expected to close in the second half of 2027" |
| outside date | when either side may walk, and its extensions | the agreement's "Outside Date" or "End Date" |
| conditions | the vote; HSR; foreign antitrust; CFIUS; sector regulators; financing | the press release and the proxy |
| dividends | whether regular dividends continue until closing | the agreement's covenants; often the press release |
| **unaffected date** | the last session before the deal was public (or leaked) | the proxy's background; else the session before the 8-K |
| fees | the target's termination fee and the reverse fee | the agreement |
| sources | each field's filing (accession) and the sentence it came from | — |

The **bold** fields are what the voice needs (sections 4–6). The rest are
context for you and an agent reading the desk.

### 3.3 How, from free EDGAR data

Everything goes through Quant Hub's `SecClient` (W5, D47): your
`[sec] identity` as the User-Agent, requests spaced 0.1 s apart (the SEC's
ten a second), typed errors. No new client.

- **The daily form index:**
  `https://www.sec.gov/Archives/edgar/daily-index/{YYYY}/QTR{q}/form.{YYYYMMDD}.idx`.
  Every filing accepted that day, one line each: form, company, CIK,
  date, path. One request a day. Indexes go back to 1994.
- **The quarterly form index,** `full-index/{YYYY}/QTR{q}/form.idx`: the
  same for a quarter. The backfill (5.5) reads eight of them.
- **A filer's submissions,** `https://data.sec.gov/submissions/CIK{cik:010d}.json`:
  its recent filings with form, date, accession, primary document and,
  for an 8-K, its item numbers. M1 confirms the `items` field.
- **A filing's documents,** under
  `https://www.sec.gov/Archives/edgar/data/{cik}/{accession without dashes}/`,
  listed by its `index.json` (M1 confirms it).
- **Not used:** EDGAR's full-text search. It sits behind the search page
  but isn't a documented API.

**A day's volume:** one index, a submissions file for each new candidate
(about 5) and each tracked deal (about 20), and a few documents (about
10). That's under 40 requests, four seconds of spacing. The two-year
backfill is 8 index files plus about 250 submissions files.

### 3.4 The daily pipeline

A step of the daily run (`python -m quant_hub.snapshot`), before the take,
so the snapshot sees today's registry. A failure keeps yesterday's
registry and records a note, as French's refresh does.

1. **New candidates.** From yesterday's index, the filers of DEFA14A,
   SC TO-C, SC 14D9-C, SC TO-T, SC 14D9, PREM14A, SC 13E3 or 425 that
   aren't tracked yet. These communication forms are how a deal is
   announced, so triggering on them finds deals without reading every
   8-K (about 300 a day).
2. **Is it a deal?** For each candidate, its submissions: an 8-K with
   item 1.01 within five days, or a tender offer. Its press release
   (exhibit 99.1, or the DEFA14A itself) is fetched and parsed (3.5).
   DEFA14A is also used for proxy fights and annual meetings, so a
   candidate with no merger language is dropped and the reason kept.
   A deal announced with an 8-K alone is found at its preliminary
   proxy, a few weeks later.
3. **Tracked deals.** Each one's submissions are read for what's new:
   - **completion:** an 8-K with item 2.01 or 5.01, a 25-NSE, a 15-12B;
   - **termination:** an 8-K with item 1.02;
   - **progress:** the definitive proxy, the vote (5.07), tender
     extensions and results, a new expected date.

   Each becomes a proposed **event** with its filing.
4. **Prices:** confirmed deals' targets join the desk's watched names
   (6.5), priced from Massive with the rest.

### 3.5 What a parser can do, and what needs you

**A parser proposes; you confirm.** Each proposed field carries the
sentence it came from, so checking a deal takes a minute, not a filing.

- **Automated well** (patterns with a test each):
  - finding candidates and following them (forms and item numbers are
    structured);
  - cash per share: "$X per share in cash", "the right to receive $X in
    cash";
  - the exchange ratio;
  - the expected window: "in the first half of 2027", "by the end of
    2027", "in the fourth quarter of 2027", "in early 2027". Each phrase
    maps to a date range;
  - condition flags: Hart-Scott-Rodino, CFIUS, the European Commission,
    "regulatory approvals", "not subject to a financing condition",
    "go-shop";
  - completion and termination, from item numbers and forms.
- **Needs you:**
  - **confirming each deal before the voice speaks on it** (decision 5);
  - collars, CVRs, mixed consideration, two share classes;
  - the **unaffected date** when the price ran up on rumours (the proxy's
    background says when talks leaked);
  - whether regular dividends continue, when the press release doesn't
    say;
  - a window the text leaves vague ("later this year");
  - the consideration at completion, when the last close isn't within 2%
    of the confirmed terms (decision 5's check).

**The command** (`python -m quant_hub.deals`):
- `candidates`: new deals with their proposed fields and sentences;
- `show ID`: one deal, its terms' versions and events;
- `confirm ID`: accepts the proposed terms, with any field overridden by a
  flag (`--cash 54 --window 2027-01-01..2027-06-30 --unaffected 2026-10-14`);
- `events`: proposed completions and terminations, to confirm.

Listing is a read; confirming is a write, which an agent asks before doing.

### 3.6 Point in time

- Every terms version is **known from** its filing's date, and
  **confirmed at** the time you confirmed it.
- A snapshot as of day t uses only terms known by t and confirmed before
  the take. So a deal confirmed late starts being claimed when you confirm
  it; nothing is claimed backwards.
- The backfill (5.5) uses filing dates alone. It estimates κ, and it's
  never part of the record: a record can't be backfilled honestly (D93).

## 4. The spread, and what it returns

### 4.1 Cash deals

Notation, for one deal on snapshot day t:
- P: the target's close at t;
- O: cash per share, the latest confirmed terms;
- D: dividends per share expected to go ex between t and the close;
- [a, b]: the expected window in sessions from t, with midpoint h̄;
- r: the bill rate, a year;
- τ = h̄/252: the expected time to close, in years.

**The gross spread**, with dividends in (the record resolves on
dividend-adjusted closes, D104):

    s = (O + D − P) / P

**Annualized,** simple and compounded, at the window's midpoint and both
ends:

    s · 252/h̄            (1 + s)^(252/h̄) − 1

Annualizing is very sensitive to the date: ∂(s·252/h)/∂h = −s·252/h².
A 2% spread is 24% a year if it closes in a month and 6% if in four. So
the voice always shows the annualized return at both ends of the window,
never a single number.

**The excess spread,** what's paid over bills if it closes:

    ŝ = (O + D)/P − e^(rτ)

**r** is French's daily bills, averaged over the last 63 sessions. A
single day's rate is stored to 0.01% a day, too coarse to use alone.

### 4.2 Dividends

- **D** is the sum of the regular dividends with ex-dates before the
  expected close, if the agreement lets them continue.
- **The amounts:** a declared dividend from Massive's dividends endpoint;
  otherwise the last regular amount, at the last four ex-dates' spacing.
- **Who gets them:** both outcomes, since a target whose deal breaks
  keeps paying. That's why D cancels in π's denominator (5.1).
- **A special dividend** paid as part of the deal is consideration: it
  goes into O, and you confirm it.

### 4.3 Prices

- **Daily bars from Massive's free plan** (D97): split-adjusted closes
  plus dividends, two years of history, about five requests a minute.
  Quant Hub's cached source stores them, so a target costs one or two
  requests a day once it's stored.
- **The budget:** about 20 watched targets, at two requests each, add
  about eight minutes to the daily run (now about five). So the voice
  watches at most 20 (decision 10). M1 checks whether the free plan's
  grouped-daily call, every US stock for one day in one request, would
  make that one request.
- **Two years is enough for the live voice.** It needs the unaffected
  close and up to 250 sessions before it for β (5.2); a deal rarely runs
  more than a year.
- **Delisted targets:** the backfill (5.5) needs bars for targets
  already bought. M1 checks that Massive serves them, and that a reused
  ticker isn't mistaken for the old company: its ticker-details call
  gives a CIK to match.
- **Closes only.** End-of-day bars have no bid or ask. The entry cost is
  estimated from highs and lows instead (6.6).

### 4.4 Stock deals: the hedge, and why a long-only account can't hold it

At a fixed ratio k, a target share becomes k acquirer shares. The spread
is

    s = (k·P_A − P_T) / P_T

**The hedge:** long one target share, short k acquirer shares. At
completion the target share becomes k acquirer shares, which close the
short exactly. The profit is

    (k·P_A,T − P_T,0) − k·(P_A,T − P_A,0)  =  k·P_A,0 − P_T,0

plus the target's dividends, less the acquirer's owed on the short, plus
any interest on the short's proceeds. P_A,T cancels: whatever the
acquirer does, the hedged position earns the spread it was entered at.

**Without the short,** the target moves with the acquirer:
R_T ≈ (1 + s)·R_A + s, so a long position carries the acquirer's β and
its own risk. That's the exposure this sleeve is meant to avoid.

**Why a long-only account can't hold the hedge:**
- **A cash account can't sell short,** and neither can an IRA, which
  can't borrow shares.
- **Puts on the acquirer** are allowed with options approval, but a
  contract is 100 shares. A hundreds-of-dollars position in the target
  needs a hedge of a few acquirer shares, a small fraction of one
  contract. A put also has a premium that eats the spread, and a delta
  that isn't −1 and moves.

So **stock deals are recorded but not claimed** in version 1
(decision 1).

### 4.5 Mixed deals, collars, CVRs

- **Mixed** (cash c plus k shares): worth c + k·P_A, partly the
  acquirer's risk. Not claimed in v1.
- **A fixed-value collar** pays a fixed value while the acquirer trades
  inside its band, so inside the band it's a cash deal; outside, a
  fixed-ratio stock deal. A later version could claim it as cash with
  the chance of leaving the band, from the acquirer's volatility. Not
  claimed in v1.
- **CVRs** (contingent value rights) pay later on an event. Valued at
  zero in v1, which understates O, and named in the why.

## 5. The completion probability

### 5.1 What the price implies

Take two outcomes at the expected close: the deal completes and pays
O + D, or it breaks and the target is worth its **break price** B, plus
D. A price that's a fair bet at the bill rate gives

    P · e^(rτ) = π (O + D) + (1 − π)(B + D)

so the **market-implied probability** of completion is

    π = (P · e^(rτ) − B − D) / (O − B)

This is the standard spread-implied probability, with the time value
added. Brown and Raymond (1986), on 89 takeover attempts, found that the
probabilities in targets' prices separated the deals that would close
from the ones that would fail (as Mitchell and Pulvino summarize them;
their exact form is checked at M3).
- **It's a risk-neutral probability,** not a forecast. If arbitrageurs
  are paid for the risk (section 2), deals complete more often than π
  says. That gap is the premium.
- **π needs B + D ≤ P·e^(rτ) ≤ O + D.**
  - A price above the terms means the market expects a higher bid, which
    the two-outcome model doesn't have. The voice is silent on that deal
    and says so.
  - A price below the break price means B is wrong, or the market sees
    worse than a break. Also silent, and named.
- **π is very sensitive to B:** ∂π/∂B = −(O − P·e^(rτ))/(O − B)² < 0. A
  lower B means a larger loss on a break, so the same price implies a
  higher chance of completion. The voice reports π at B's center and at
  B ± one standard deviation (5.2).

### 5.2 The break price

If the deal breaks, the target trades on its own again. The estimate is
its unaffected close, moved by the market since:

    B = U · (1 + β_u (M_t/M_u − 1)) · (1 + g)

- **U:** the close on the unaffected date (3.5), and M_u SPY's then.
  Mitchell and Pulvino measure the premium against the close 30 days
  before the announcement, to keep a leak's run-up out. The voice uses
  the confirmed unaffected date, which you set earlier when the proxy's
  background shows a leak.
- **β_u:** the target's β on SPY over up to 250 sessions before U (W2's
  OLS); at least 120, or the deal is left out.
- **g, the revaluation.** Malmendier, Opp and Saidi (2016) find that
  targets of failed **cash** bids were revalued by about +15% on average
  (1980–2008), while targets of failed stock bids went back to their
  pre-announcement prices. Their sample is bids, hostile ones included,
  rather than signed agreements that broke over antitrust.
  - **Recommended for v1: g = 0** (decision 4). It's the larger loss, so
    sizing (6.6) doesn't lean on a revaluation the store hasn't seen.
  - **The alternative:** g = 0.15.
  - The store's own breaks will test it, and a different g is a new
    version.

**How uncertain B is.** Since the announcement, the target's own value
hasn't been observed: the price follows the deal. The market's part of
that drift is in B through β_u. Its own part has diffused unseen, at the
target's residual volatility before the deal, σ_ε,u (from the β fit):

    sd(ln B) = σ_ε,u · √(n since U)

For example, a residual volatility of 1.8% a day (29% a year) and 60
sessions since the unaffected date make 14%. It's derived from the
target's own history, with no constant chosen.

### 5.3 The base rate

What history says about how often definitive deals close:
- **Lin and Ricks (2024):** about 9% of definitive agreements with US
  public targets broke in quiet periods and 12% in turbulent ones,
  1996–2020. Their break includes a topping bid, which pays a long
  holder more, and a cut price, which costs them. So the share that cost
  a holder money is somewhat lower.
- **Mitchell and Pulvino (2001):** each month, 5.0% of active deals
  ended with the arbitrageur losing money, and 5.9% after a 5% market
  fall. That's 1963–1998, with cut terms counted as failures.
- **Hostility matters:** in Mitchell and Pulvino's probit, a hostile
  deal is 12.8 points more likely to fail, and a 5% market fall adds
  2.25 points. The voice claims signed deals only, which are friendly by
  construction.

**A base rate alone is the wrong model for the voice.** It gives every
deal the same chance. The deals with the widest spreads are wide because
the market sees trouble (a second request from the antitrust agencies, a
hostile shareholder), and a uniform base rate would rate them the most
attractive. So the voice keeps **the market's ranking** of deals, and
uses history for **the level** (5.4).

### 5.4 The voice's assumption: break hazards scaled by κ

**The model.** Breaks arrive with a hazard: the chance per session that a
pending deal breaks. Let λ* be the hazard the price implies, and λ the
real one. The voice's one assumption:

    λ = κ · λ*,   the same κ for every deal

- **κ = 1:** the market's odds are right; no premium. That's the twin
  (6.1).
- **κ < 1:** deals break less often than spreads imply. That's the
  limited-arbitrage premium, in one number.

**What κ does to the expected return.** With completion at the window's
midpoint h̄, P(complete) = e^(−κλ*h̄) = π^κ. To first order in the break
chance, that's p = 1 − κ(1 − π), and the expected price at the close is

    E[P_T] = p (O + D) + (1 − p)(B + D)
           = P·e^(rτ) + (1 − κ)(1 − π)(O − B)

and (1 − π)(O − B) = O + D − P·e^(rτ), from 5.1's identity. So

    E[R] = (e^(rτ) − 1) + (1 − κ) · ŝ

**The expected return over bills is (1 − κ) times the excess spread,
whatever B is.** B changes the odds, the shape of the outcomes and the
loss on a break, but not the mean. So:
- the spread really is the expected-return proxy, scaled by one number;
- κ is the one thing the voice must get right, and the one thing the
  record tests;
- a deal whose excess spread is negative has a negative expected excess
  return for any κ < 1, and is never proposed.

**What a constant κ implies.** Under equal-loss sizing (6.6), a line's
expected gain over bills is b(1 − κ)ŝ/L. Since ŝ/L ≈ (1 − π)/π, a
constant κ ranks deals by their implied odds of failure: the riskiest
deals are the best bets. That's what a proportional premium means, and
it's not proven. The premium could sit mostly in the safest deals (the
longshot bias of betting markets) or the riskiest. **Review:** the
backfill estimates κ in three bins of π as well (5.5). If the bins
differ by more than their errors, the shape is a decision of its own
before v1; if not, one κ.

### 5.5 Estimating κ

**From the deals the store can see:** every cash deal pending at any time
in the last two years, found in EDGAR's quarterly indexes (3.3), priced
from Massive (if M1 shows it serves delisted targets).

**Each deal-day is an exposure.** From each day's close, the implied
hazard over the remaining window, λ*_i,d (5.6). Breaks are the events;
completions, and deals still pending at the end, end the exposure without
one. With the hazard κλ*, the log-likelihood is

    ℓ(κ) = N_breaks · ln κ + Σ ln λ*  −  κ · Σ_i Σ_d λ*_i,d

so the maximum is

    κ̂ = N_breaks / E*,     E* = Σ_i Σ_d λ*_i,d,     se(κ̂) ≈ κ̂ / √N_breaks

**κ̂ is the breaks that happened over the breaks the market expected,
E*.** It uses every day of every deal, deals that started before the
window or were still pending at its end included. N_breaks is Poisson
with mean κE*, so the exact 95% interval is Garwood's:

    [ χ²_{2N, 0.025} / 2 ,  χ²_{2N+2, 0.975} / 2 ] / E*

with the χ² quantiles the baseline already computes exactly (D96).

- **What counts as a break:** termination with no higher signed deal for
  the target. A topping bid isn't one: it pays the holder more. A cut
  price that closes is a loss the return claims see, but not a break.
- **The error:** if about 250 cash deals were pending over two years and
  about 20 broke, se(κ̂)/κ̂ ≈ 1/√20 ≈ 22%. M1 counts them.
- **The check against history:** the deals' average modelled break
  chance at κ̂ is set beside Lin and Ricks' 9–12%. A large gap is shown
  to you before v1 is frozen.
- **κ is frozen in the version.** A new estimate is a new version, never
  a silent swap, so the record knows which κ made each claim.
- **If κ̂ ≥ 1,** the last two years paid no premium. The voice then
  proposes nothing (its expected excess is negative), and still claims.
  It's an honest result, and the record will say whether it lasts.
- **If Massive can't serve delisted targets,** there's no κ̂ from the
  store. The fallback is a literature-anchored κ: the one that makes the
  backfill's deals break at Lin and Ricks' quiet-period rate, from
  EDGAR's filings alone (decision 2's alternative).

### 5.6 Timing

**When it completes:** at a session T_c drawn uniformly from the
remaining window [a, b], the confirmed expected close. Uniform is the
least-informed spread over a window the filings give as a range.

**When it breaks:** with hazard λ a session, independent of T_c. It
completes if no break comes first.

For a horizon h, with n = b − a + 1 sessions in the window:

    P(completed by h) = (1/n) Σ_{j=a}^{min(b,h)} e^(−λj)
    P(pending at h)   = (#{j > h}/n) · e^(−λh)
    P(broken by h)    = 1 − P(completed by h) − P(pending at h)

**Calibrating λ*:** π from 5.1 is a completion probability over the whole
window, so λ* solves (1/n) Σ_{j=a}^{b} e^(−λ*·j) = π. The sum falls as λ*
rises, so bisection finds it. Then λ = κλ*.

**A check:** with a constant hazard, a deal that fails does so on average
about halfway through. Mitchell and Pulvino's failed deals resolved in
39.2 days against 64.2 for completed ones: a little later than half, so
the constant hazard is a fair first model.

**When the window passes** with the deal still pending, the model has no
date. The voice goes silent on that deal ("the expected close has passed:
confirm a new window") until a new window is confirmed. A filing usually
gives one.

### 5.7 A worked example (made up)

MSFT, the target, is to be bought by AAPL for $50 a share in cash.

| Input | Value |
|---|---|
| P, today's close | $48.50 |
| O, the cash | $50.00 |
| D, one dividend before the close | $0.25 |
| window | 63 to 105 sessions; midpoint 84 |
| r | 4% a year, so e^(rτ) − 1 = 1.34% |
| U, the unaffected close; β_u; SPY since | $38.00; 1.1; +3% |
| sessions since U | 60 |
| daily volatility: pending σ_pend; before the deal σ_u, its own part σ_ε,u | 0.4%; 2.2%; 1.8% |
| κ | 0.6 (an illustration, not an estimate) |

| Output | Value |
|---|---|
| s, the gross spread | 3.61% |
| annualized, simple | 10.8% at the midpoint; 8.7% to 14.4% across the window |
| ŝ, the excess spread | 2.27% |
| B = 38 × (1 + 1.1 × 0.03) | $39.25 |
| π, implied completion | 89.8% (a 10.2% chance of a break) |
| p = π^κ, the voice's completion | 93.7% (a 6.3% chance of a break) |
| E[R] at the close | 2.22%: 1.34% bills plus 0.88% excess (first order: 0.4 × 2.27% = 0.91%) |
| the twin's E[R] (κ = 1) | 1.34%: exactly the bill |
| L, the loss on a break, (P − B)/P | 19.1% |
| sd(ln B) = 1.8% × √60; with 21 sessions of σ_u | 13.9%; 17.2% |
| the 21-session return's quantiles (5%, 25%, 50%, 75%, 95%) | −2.4%, −0.4%, +0.8%, +2.1%, +4.0% |

The deal's chances by horizon, under the voice's λ:

| h | completed | pending | broken |
|---|---|---|---|
| 5 | 0% | 99.6% | 0.4% |
| 21 | 0% | 98.4% | 1.6% |
| 63 | 2.2% | 93.0% | 4.7% |
| 126 | 93.7% | 0% | 6.3% |

All of these were computed by a scratch script (the quantiles by
simulation, 2 million paths of the 6.2 law), and every one becomes a
test (section 7).

## 6. The voice

### 6.1 Its one assumption, against the baseline and its twin

**The assumption:** a signed cash deal breaks at κ times the hazard its
price implies, with κ estimated once from the store's deals (5.4, 5.5).
Everything else (the terms, the window, the break price, the pending
price's noise) is read from filings and prices, and the same in both
voices below.

**Against the baseline.** The desk's no-edge voice claims a target as a
driftless random walk at its last 63 sessions' volatility. For a deal
target that's the wrong shape twice:
- its σ̂ spans the announcement jump for three months, so its bands are
  far too wide;
- it ignores the deal: the pull toward O, and the cliff to B.

The merger voice should beat it easily on the claims they share, and
that proves little.

**So a twin speaks beside it: `merger-implied`,** the same code at
κ = 1, the market's own odds.
- Its expected return is exactly the bill (5.7). It's the no-edge view in
  the deal's own shape.
- **Head to head with the twin** (A5's `head_to_head`, on every claim
  they share) is the real test of the premium: does κ < 1 beat the
  market's odds out of sample?
- **The evidence points both ways,** which is why the test matters.
  Brown and Raymond, and Samuelson and Rosenthal (1986, cash tender
  offers), found targets' prices fair forecasts of the outcome: κ near
  1. Mitchell and Pulvino's 4% a year after costs, and Baker and
  Savaşoğlu's limited arbitrage, say the spread pays more than the risk:
  κ below 1.
- The cost is a second set of claims from the same code (decision 3).

**Names and versions:** `merger` and `merger-implied`, version 1, κ̂ and g
in each one's parameters.

### 6.2 What it claims, per deal

**Which deals:** confirmed (3.6), cash, pending, priced on `as_of`, with
B + D < P·e^(rτ) < O + D and a current window. The others are named in
the why.

**The law of the return over h sessions** is a mixture of the three
states of 5.6:
- **Completed** (by h): the cash, (O + D_c)/P − 1, a point. D_c counts the
  dividends gone ex before the close.
- **Pending:** the price the market would set with the remaining window,
  at its own hazard λ*:

      P_h = e^(−r(h̄−h)/252) · [π_h (O + D) + (1 − π_h)(B + D)],
      π_h = (1/#{j > h}) Σ_{j>h} e^(−λ*(j−h))

  times lognormal noise with daily volatility σ_pend. σ_pend is the
  sample deviation of the target's daily log returns since five sessions
  after the announcement (at least 10 sessions, or the deal is left
  out). That noise includes the pending price's small market exposure.
  - Conditional on no break, the target earns the spread's accrual:
    +0.87% over 21 sessions in the example, against the bill's 0.33%.
- **Broken:** lognormal around B with variance sd(ln B)² + σ_u²·h. σ_u is
  the target's total daily volatility before the deal: once it's
  trading on its own, it moves as it did. Using all of h is an upper
  bound, since the break comes partway through.

**Its quantiles** are found by bisection on the mixture's CDF, which is a
point mass plus two lognormals in closed form. **Review:** while the break
mass is under 5% (21 sessions in the example), the five quantiles are set
almost entirely by the pending part, and the break shows only in the
events. That's 6.6's point about sizing.

**The claims, per deal** (8):

| Claim | Form |
|---|---|
| `MSFT.return@5`, `@21`, `@63` | quantiles |
| `MSFT.deal@21 >= 1`, `@63 >= 1`, `@126 >= 1` | completed by then |
| `MSFT.deal@21 <= -1`, `@63 <= -1` | broken by then |

The return horizons are the desk's, so `@21` pairs with the baseline. The
deal horizons cover the usual windows. At 15 deals that's 120 claims a
day per voice, 240 with the twin; the store takes them.

### 6.3 The grammar: one new target, and cash-outs

**Why the grammar must change.** A claim resolves from the target's
closes on every session to its day (D104). A target bought for cash stops
trading on the day it closes, so every claim past that day has missing
bars, stays pending, and ten sessions later is stored as
**unresolvable**. Today, the deal completing (the event the voice is
about) would erase its record. The same happens to **a held name acquired
for cash**: the book's claims go unresolvable (12).

**Change 1, a cash-out at resolution.** When a name's closes end before
the resolve day, and the registry has a confirmed completion for it on or
before the first missing session, the path is extended at the
consideration:

    V_d = O / P_0^adj,   for every session from the completion on

P_0^adj is the adjusted close at `as_of` from the same series, so the
dividends paid before the close are already in it (D104's one-series
rule): no dividend goes ex after the last close, so the last adjusted
close and O are on the same scale. The path is flat after the close, so
cash earns nothing, as it does in the book's claims. This is the
holder's real value, from a filing, not a fill. It works for `book`
claims too.
- **Stock deals,** later: the path continues as k times the acquirer's
  adjusted closes.
- **No confirmed completion:** nothing changes. Missing bars mean
  pending, then unresolvable, as now.

**Change 2, a new target kind, `SYM.deal`.** It resolves from the
registry alone, to:
- **+1:** the target was bought (on any terms, by any buyer) by the
  resolve day;
- **−1:** its agreement was terminated, with no other signed deal
  pending, by then;
- **0:** still pending.

It's claimed only as events (`>= 1`, `<= -1`), so `parse_claim` reads
`MSFT.deal@63 >= 1 p 94%` unchanged; `Claim` refuses quantiles on it.
- A **topping bid** moves the record to the new agreement and stays
  pending, then +1. Defined by the target rather than the agreement, a
  rival's win isn't scored as a break when the holder gained.
- **It waits for EDGAR.** Completion and termination 8-Ks are due within
  four business days, so a `deal` claim resolves only once the registry
  has been read through five sessions past its day. The ten-session
  give-up comes later.
- **Storage:** `desk_outcomes` gains a `deal` column, at the next schema
  step (15 today, unless another change takes it first).

### 6.4 How the claims are scored

**The rules are the desk's own** (D104), unchanged:
- quantiles by the pinball loss;
- events by Brier and the log score;
- skill against the baseline where they share a claim (`SYM.return@21`);
- head to head against the twin on everything they share;
- calibration of every event: claimed against happened;
- all of it by the market's regime, too. Mitchell and Pulvino's
  down-market failures should show up as "stormy".

**One addition: a pooled series for deal targets.** The record groups by
(target, horizon, form), so each deal is its own series, and a deal
lives three to six months: three to six 21-session windows, under the
five the test needs. The addition:
- on each snapshot, average a voice's score over all the deal targets
  both voices claimed;
- then run the luck test (D104) on that one number per snapshot,
  non-overlapping windows as now.
- **Review:** deals are correlated within a window in a crash. That
  doesn't break the test, which uses one average per window and
  independent windows; it costs power.
- **When it says anything:** five independent 21-session windows,
  about five months after the voice starts; 63-session claims, about
  fifteen.

### 6.5 What the desk must learn

All general, in Quant Hub:

1. **Watched names.** The snapshot prices names it doesn't hold, from a
   list a service supplies (here, the deal registry's confirmed targets),
   as it prices the market:
   - `Book.watched`: (symbol, close) at `as_of`. They're not in the
     book's value or weights;
   - their log returns join the frame, as `whatif` already joins a name
     not held;
   - **they never move `as_of`.** A watched name without a close that
     day (halted, or bought) is left out of that snapshot and named in a
     note. Otherwise one stale target would freeze the desk;
   - the baseline claims each watched name's `return@21`, as it does a
     holding's;
   - `whatif` rebuilds them as `take` did (A3).
2. **The cash-out and `SYM.deal`** (6.3), with the schema step.
3. **The pooled deal series** in the record (6.4).
4. **Wiring,** as the tail voice's: `voices=(*VOICES, tail, merger,
   merger-implied)`, each reading the registry through the service.
   Silent with a reason when there's no confirmed deal; a silent voice
   is a note, not a problem (A1).

- **Review:** adding watched columns must leave every existing voice's
  claims unchanged. A test checks all of them, the extension's included,
  on a frame with and without extra columns.
- **Review:** `Book` gains a field, so a snapshot stored before it
  hashes differently once loaded again. Snapshots are already cited by
  their stored hash (D113's lesson), so nothing breaks.

### 6.6 Its proposal: which deals, and how big

**How big: the same loss on every break.** A book sized by an equal bad
month gives each line the same 21-session 5% loss in dollars, b. For a
stock that's the baseline's band. For a deal, the 5% quantile
is blind:
- while the break chance within 21 sessions is under 5% (1.6% in the
  example), the 5% quantile sits in the pending part: −2.4% in the
  example;
- sizing to b there would put $4,192 into the example deal, which loses
  $799 if it breaks;
- the expected shortfall at 5% (the average of the worst 5%) is 8.3%:
  $1,202, losing $229 on a break.

**Recommended: size each deal so a break costs b** (decision 6):

    dollars_i = b / L_i,   L_i = (P_i − B_i)/P_i

In the example, $525 for b = $100, about 10.8 shares. It's simple, it
explains itself ("if this breaks tomorrow, you lose b"), and it's more
cautious per line than a stock sized to b: a stock line loses b about one
month in twenty, and the example deal one month in sixty.

**b** is the book's own number: the median held line's 21-session 5%
dollar loss under the baseline, which the voice computes from its
inputs. In a book sized at equal risk, that's the line budget, with no
new setting. A user setting could override it later.

**Which deals:**
- those with a positive expected excess after the entry cost:
  (1 − κ)ŝ − c > 0, where c is half the estimated bid-ask spread;
- ranked by expected excess dollars per line, b·((1 − κ)ŝ − c)/L;
- the best 10 at most. Fewer than 5 qualifying: it proposes those and
  says the sleeve is thin;
- **no margin:** if the lines cost more than the book's cash, all are
  scaled down together, and the why says so;
- a target already held is topped up to its size, or held.

**The entry cost c,** from daily highs and lows (Corwin and Schultz 2012):
over two days with ranges ln(H/L),

    β_hl = Σ_{j=0,1} ln(H_j/L_j)²,     γ = ln(H_{0,1}/L_{0,1})²
    α    = (√(2β_hl) − √β_hl)/(3 − 2√2) − √(γ/(3 − 2√2))
    S    = 2(e^α − 1)/(1 + e^α)

averaged over the last 21 sessions, negatives set to zero; c = S/2.
**Review:** it's an estimate made for ordinary stocks. A pending target's
range is narrow, so it may read low. It's checked against the paper at
M3, and it's in the proposal only: claims are close to close, as the
record resolves them.

**The proposal** is `Proposal(hold=False, weights=…)`: the book's lines as
they are, plus each deal at dollars_i/V, funded from cash. The why lists
each deal: spread, annualized range, π, p, L, dollars, expected excess,
cost, and the window. The Desk page shows its trades, but not their effect,
as for any proposal that changes the mix (D101). The deals' own claims
are their effect.

**Taxes, a fact rather than advice:** a deal held under a year pays
short-term gains, taxed as ordinary income in a taxable account and not
in a tax-free one. The voice doesn't choose the account.

### 6.7 What it doesn't do

- **The crash.** v1's hazard doesn't rise when the market falls, so its
  claims understate the sleeve's down-market β (0.77 for cash deals,
  section 2). It's in the why with the paper's numbers. The record by
  regime will show whether that matters, and a hazard that depends on
  the market's last month would be a version 2.
- **The sleeve's size against the book.** N deals each sized to b put
  about N·b at risk in the worst case, all breaking together, which is
  what a crash brings closer. With 8 deals at the example's chance, at
  least one break comes in about one month in eight. Two at once are rare
  in calm markets and less rare in crashes. The why states this each
  day.
- **No claim on the book or SPY.** It has no view on either.
- **No order, no rule.** It claims and proposes; you trade by hand
  (D93).

## 7. Tests

In the `data/synthetic.py` style: closed forms first, then statistics
against simulation, seeded, with binomial or Monte Carlo tolerances.

**Closed forms:**
1. **The spread:** s, both annualizations and ŝ for the example, to 1e-12;
   the window's ends bracket the midpoint's.
2. **π round trip:** P·e^(rτ) = π(O + D) + (1 − π)(B + D) at the computed
   π. A price above O + D, or below B + D, is refused with the reason.
3. **The mean identity:** under the linear form p = 1 − κ(1 − π),
   E[R] = (e^(rτ) − 1) + (1 − κ)ŝ exactly, for any B. Under the hazard
   form, to first order: the example's 0.88% against 0.91%. The twin's
   E[R] is exactly the bill.
4. **Timing:** the three states sum to 1 at every h; λ* reproduces π
   over the window to 1e-12; a window of one session gives p = e^(−λa).
5. **The mixture's quantiles:** at a horizon before the window opens,
   with the parts well apart (a break price far below, little spread in
   it) and the break mass m under 5%, all
   five equal the pending lognormal's at the levels (τ − m)/(1 − m), in
   closed form. In every case, the CDF at each quantile returns its level
   to 1e-10.
6. **The cash-out:** a target whose bars end on its completion day
   resolves `return@63` from the cash, with vol and fall from the flat
   path; with no confirmed completion it stays pending.
7. **`SYM.deal`:** +1, −1 and 0 from registry events; a topping bid isn't
   −1; `Claim` refuses quantiles on it; `parse_claim` reads the events.
8. **Sizing:** dollars·L = b exactly; scaling to the cash keeps the ratios;
   a negative expected excess is never proposed.
9. **Corwin–Schultz:** the estimator against a hand computation from the
   paper's formula, S = 0 on a constant price, and negatives set to 0.

**Against simulation:**
10. **The law:** 200,000 paths of the model (uniform completion, the
    break hazard, pending noise, the break price's spread). Each claimed
    quantile's coverage and each event's probability within Monte Carlo
    error.
11. **κ̂:** 2,000 simulated two-year books of 250 deals, with known κ
    (0.6 and 1.0) and π drawn from a Beta. κ̂'s mean is within error of κ,
    and Garwood's interval covers at least 95% of the time, less two
    binomial standard errors.
12. **The score prefers the truth:** in a world with κ = 1 the voice
    (κ = 0.6) loses to the twin on mean Brier, and in a world with
    κ = 0.6 it wins, each beyond Monte Carlo error. That's the proper
    rule doing its job on these claims.
13. **The pooled test:** with no edge, it rejects 3.5–6.5% at 5%, as the
    desk's test does (D104).

**Data and wiring:**
14. **Parsers,** on fixtures written for the tests (made-up companies,
    no copied filings): a daily index's fixed-width lines; a submissions
    JSON with 8-K items; each pattern of 3.5, with a sentence it must
    catch and one it must not.
15. **Point in time:** terms filed after `as_of`, or confirmed after the
    take, are invisible; a confirmation never adds claims backwards.
16. **Watched names:** every existing voice gives the same claims with
    and without them; a watched name without a close never moves
    `as_of`.
17. **The schema step** on a copy of a v14 store: the column appears,
    every row survives.
18. **Layering:** the new modules import only their own and lower layers;
    no order call (the test that already exists).

## 8. Milestones

One at a time, each with the maintainer's go. Every derivation goes into
its module's docstring first, for review ("Approve, build it"), as for
every voice.

**M0. This plan.**
- **What:** this file and D128.
- **Done when:** the maintainer approves, as written or amended.
- **The maintainer's:** the decisions in section 10.

**M1. The checks, read-only** (a scratch script, nothing committed, the
store untouched).
- **EDGAR:**
  - the daily and quarterly index layouts;
  - each form name of 3.1 counted over the last year;
  - the submissions JSON's `items`;
  - a filing folder's `index.json`;
  - the number of cash deals pending today, and over two years.
- **Massive:**
  - bars and dividends for three targets bought in the last two years;
  - the ticker-details call's CIK;
  - whether grouped daily is on the free plan.
- **Done when:** a one-page note goes to you, with every count, and any
  plan change it forces.
- **The maintainer's:** the go. It uses the `[sec] identity` and Massive key, as
  the app's own fetches do.

**M2. The registry** (Quant Hub, one PR).
- **What:**
  - `data/deals.py` (Deal, Terms, DealEvent);
  - `storage/deal_store.py` (append-only, at the next schema step);
  - `providers/sec_deals.py` (the index, submissions and press-release
    parsers, through `SecClient`);
  - `services/deals.py`;
  - `python -m quant_hub.deals`;
  - the daily run's EDGAR step;
  - tests 14, 15 and 17.
- **Done when:**
  - the suite and ruff pass;
  - on a scratch copy of the store, a run finds today's deals with
    their proposed terms and sentences;
  - you've confirmed three to five.

**M3. The math** (Quant Hub, one PR): `models/merger.py`.
- **What:** sections 4–6.2 and 6.6 as functions: the spread, π, B and its
  spread, λ* and the states, the mixture law and its claims, κ̂, the
  sizing, Corwin–Schultz. Tests 1–5 and 8–13.
- **Done when:** the docstring is approved, then the suite passes. No
  wiring yet.

**M4. The backfill and κ̂** (a one-off run on a scratch copy, then a
number frozen in code).
- **What:** two years of cash deals from the quarterly indexes, their
  bars (about an hour at Massive's pace, in the background), every
  deal-day's λ*, κ̂ with its error, and the three-bin check (5.4).
- **Done when:** you've seen κ̂, its error, the bins, and the comparison
  with Lin and Ricks, and chosen v1's κ. That's a decision made with the
  result in hand.

**M5. The desk** (Quant Hub, one PR).
- **What:** watched names, the cash-out, `SYM.deal`, the pooled series,
  and the two voices wired in. Tests 6, 7 and 16.
- **Done when:**
  - both suites pass (this package's too, against it);
  - on a scratch copy, the daily run takes a snapshot with both voices'
    deal claims, the baseline's watched-name claims, and no problem;
  - a synthetic completed deal resolves through its cash-out;
  - then, live, the next 7:00 run.
- **From here the record runs.** The voice proposes from its first day;
  no money follows until you say so, on the record (6.4 says when it
  first means anything).

**M6. The pages and the routines.**
- **Quant Hub:** the Desk page's deal card (deals, their claims and
  proposal side by side with the twin), the record's pooled series, and a
  Ctrl+K "Deals" for the registry.
- **The read surface:** `desk view` and `desk status` list deal events
  since the last run and the candidates waiting to be confirmed, so an
  agent reading the desk sees them with no change of its own.

**Order:** M2 needs a schema step; if another change takes 15 first, it
takes the next.

## 9. Fit with the hard rules

- **No orders (D93).** The voice claims and proposes. You trade by hand;
  no order code exists, and the layering test still fails on any.
- **No rule sets.** The voice's scope (cash, signed, confirmed) and its
  sizing are its model, published, versioned and scored. Nothing says
  "buy when the spread exceeds X". A proposal is a voice's view, which
  you weigh.
- **A voice before money.** Its record starts at M5. The backfill fixes κ
  but isn't the record.
- **Layering:** data (`deals.py`), models (`merger.py`), providers
  (`sec_deals.py`), storage (`deal_store.py`), services (`deals.py`,
  the desk), then gui (M6).
- **Threads:** the EDGAR step runs in the daily run or on the TaskRunner;
  the page reads stored results.
- **The exemplar:** the math in `merger.py`'s docstring first; validated
  inputs; closed forms and simulation (section 7); the papers in the
  canon with DOIs checked (section 11, D58).
- **No new dependency:** the standard library (`re`, `json`,
  `html.parser`), numpy and pandas.
- **Data terms:**
  - EDGAR is public, under the fair-access policy, at most ten requests
    a second with your declared identity;
  - Massive's terms allow storing for personal use (D97). The deals'
    bars are stored like any other, and the same deletion rule applies.
- **For anyone (hard rule 6):** made-up examples with MSFT and AAPL;
  nothing about anyone's book. The registry is public filings.

## 10. Decisions for the maintainer

Each has a recommendation, so "approve as proposed" settles them all.

1. **Cash deals only in v1.**
   - **Recommended:** claim and propose signed cash deals. Stock, mixed,
     collared and CVR deals are recorded with a reason (4.4, 4.5).
   - **The alternative:** fixed-value collars inside their band as cash
     deals from v1. That needs the band-exit chance first.
2. **The one assumption.**
   - **Recommended:** break hazards scaled by one κ, estimated from the
     store's two years of deals (5.4, 5.5), frozen per version.
   - **The alternatives:** a uniform base rate for every deal (it rates
     the riskiest deals best, 5.3); or κ set from the literature's break
     rate, if M1 shows the store can't price old deals.
3. **The twin, `merger-implied` (κ = 1).**
   - **Recommended:** yes. It's the null that tests the premium; the
     baseline can't (6.1).
   - **The alternative:** the baseline alone, and calibration.
4. **The break price.**
   - **Recommended:** the unaffected close moved by β_u times the market
     since, g = 0, with its uncertainty from the target's own risk
     (5.2).
   - **The alternative:** g = +15% (Malmendier, Opp and Saidi).
5. **Confirmation by hand.**
   - **Recommended:** the voice speaks only on deals you've confirmed. A
     completion is recorded automatically when the filings show it and
     the last close is within 2% of the confirmed cash; otherwise it
     waits for you.
   - **The alternative:** accept a deal's terms automatically when two
     filings agree (the press release and the proxy or offer).
6. **Sizing.**
   - **Recommended:** each deal sized so that a break costs b, the
     book's median line's 21-session 5% dollar loss (6.6).
   - **The alternatives:** expected shortfall at 5% (about 2.3 times
     the break loss in the example); the 5% quantile is ruled out,
     because it can't see a break.
7. **The desk's changes** (6.3–6.5): watched names, the cash-out, the
   `deal` target, the pooled series.
   - **Recommended:** all four, in Quant Hub. The cash-out also keeps a
     held name that's acquired from erasing the book's claims.
   - **The alternative:** the voice fetches its own prices and claims
     only `SYM.deal`. That's simpler, but there are no return claims, no
     baseline pairing, and the held-name gap stays.
8. **The order.**
   - **Recommended:** one PR per milestone, each with its decision, in
     the order of section 8.
   - **The alternative:** M2 and M3 together, since the registry is
     useless without the math. They're kept apart so each is reviewable
     on its own.
9. **Horizons.**
   - **Recommended:** returns at 5, 21 and 63 sessions; deal events at 21,
     63 and 126 (6.2).
   - **The alternative:** the desk's 252 too. Few deals live a year.
10. **The data budget.**
    - **Recommended:** at most 20 watched targets, the best by expected
      excess, until M1 shows whether grouped daily makes it one request.
    - **The alternative:** every confirmed deal, at about 25 seconds of
      the daily run each.

## 11. Papers

Each joins the canon before its module ships, with its DOI checked when
it's written (D58). Read for this plan (2026-11-30): Mitchell and Pulvino
in full; the others' abstracts or summaries.

- **Mitchell, M., and T. Pulvino (2001).** Characteristics of risk and
  return in risk arbitrage. *Journal of Finance* 56(6), 2135–2175.
  doi:10.1111/0022-1082.00401. The returns, the down-market β, the
  failure probit, the durations.
- **Baker, M., and S. Savaşoğlu (2002).** Limited arbitrage in mergers
  and acquisitions. *Journal of Financial Economics* 64(1), 91–115.
  doi:10.1016/S0304-405X(02)00072-7. Why the premium exists.
- **Brown, K. C., and M. V. Raymond (1986).** Risk arbitrage and the
  prediction of successful corporate takeovers. *Financial Management*
  15(3), 54–63. The spread-implied probability (5.1).
- **Samuelson, W., and L. Rosenthal (1986).** Price movements as
  indicators of tender offer success. *Journal of Finance* 41(2),
  481–499. Prices forecast tender-offer outcomes.
- **Malmendier, U., M. M. Opp and F. Saidi (2016).** Target revaluation
  after failed takeover attempts: cash versus stock. *Journal of
  Financial Economics* 119(1), 92–106. The break price's g (5.2).
- **Lin, D., and M. Ricks (2024).** How deals die. SSRN 4934752. The base
  rate (5.3). Its published version is checked at M3.
- **Corwin, S. A., and P. Schultz (2012).** A simple way to estimate
  bid-ask spreads from daily high and low prices. *Journal of Finance*
  67(2), 719–760. The entry cost (6.6).

**Already in the canon:** Gneiting and Raftery (2007), the proper
scores; Diebold and Mariano (1995), the luck test.

## 12. Loose ends found on the way

- **A held name acquired for cash erases the book's claims.** Resolution
  needs a close for every holding on every session, and a cash-out leaves
  none, so ten sessions later every book claim spanning the close is
  unresolvable. 6.3's cash-out fixes it, for any held name with a
  confirmed completion. Until M5 it's a gap in today's desk.
- **The baseline's σ̂ on a newly announced target** spans the
  announcement jump for 63 sessions, so its bands on deal targets are
  very wide (6.1). That's the baseline doing its job; it's why the twin
  exists.
- **French's bills lag two months.** The voice uses them anyway, as
  the tail voice does; a FRED bill (with a key) would serve every voice
  better.

## 13. Doc changes on approval

None with the approval itself: this file is the plan.

Then, as each milestone lands, in its PR:
- **ARCHITECTURE.md:** the modules and the desk's new pieces.
- **DECISIONS.md:** an entry per milestone, at the next free number.
- **This file:** a "Where it stands" line under the milestone.
