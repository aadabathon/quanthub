# DECISIONS.md — why Quant Hub is the way it is

Numbered, append-only. Each entry is a decision, why it was made, and what
it rules out. To change one, add a later entry that says why; never edit
an old one silently. The code cites these numbers (`D127`), so an agent
or a reader can find the reasoning behind a line.

**Numbers below D127.** The code also cites D1–D126. Those decisions were
kept in the maintainer's private notes before this log existed, and
aren't published here. The code and ARCHITECTURE.md say what each one
decided where it matters. A summary of each may be added later.

**Numbering.** One sequence, in this file only. Before you number a new
entry, check the newest number on `main` and in open pull requests. If two
entries race for one number, whichever merges second takes the next free
one, in its code citations too.

## D127 — Design decisions are recorded here, in the open (2026-12-01)

Until now Quant Hub's design decisions lived in its maintainer's private
notes, beside notes about one person's accounts and choices. So every
change to Quant Hub needed a second change in a private place, just for
its notes. Parallel agents numbering entries there raced each other, and
a stranger who clones the code couldn't read the reasoning it cites.

**Decided:**
- **Decisions about the software are recorded here, in full, from D127
  on.** That includes design, mathematics, data, layering, the desk, the
  agent's routines, and how the repository works.
- **Nothing about one person goes here, ever:** accounts, holdings,
  returns, debts, a thesis, a choice about one's own money (hard rule 6).
  Those stay in the person's private notes, and a user's settings and data
  stay in their state folder.
- **A change and its decision go in one pull request** in this repository.

**What it rules out:**
- a second, private place that must change in step with this one;
- numbers taken in two logs at once.

## D128 — A merger-arbitrage voice for the desk, planned (2026-12-01)

**Proposed, for the maintainer's review:**
[docs/merger-arbitrage-plan.md](docs/merger-arbitrage-plan.md). Planning
only: no code changes. The need: a systematic strategy whose risk is
mostly unrelated to the market's, with a positive expected-return proxy,
that runs long-only in accounts that can't short or borrow (a US cash
account, an IRA) at a few hundred dollars a position. Merger arbitrage
fits, and like every voice it earns a scored record before anyone should
put money behind it.

**The evidence, read for the plan:**
- **Mitchell and Pulvino (2001),** 4,750 deals 1963–1998: about 4% a
  year over bills after costs (10.3% before). β about 0 in flat and
  rising months; 0.50 in months the market falls 4% or more, and **0.77
  for cash deals**. Deals fail more after market falls. So the risk is
  unrelated to the market's in ordinary months only: the strategy is like
  selling index puts.
- **Lin and Ricks (2024),** 5,058 definitive agreements with US public
  targets 1996–2020: about 9% broke in quiet periods and 12% in
  turbulent ones.
- **Malmendier, Opp and Saidi (2016):** failed cash targets were revalued
  about +15%; failed stock targets went back to their old price.

**The derivations:**
- **The universe from EDGAR,** through `SecClient` under the fair-access
  policy. The daily form index triggers on the announcement forms
  (DEFA14A, SC TO-C, SC 14D9-C, SC TO-T, PREM14A, SC 13E3, 425). Each
  filer's submissions JSON then follows its deal to completion (8-K 2.01,
  25-NSE, 15-12B) or termination (8-K 1.02). That's under 40 requests a
  day. A parser proposes the terms with the sentence each came from, and
  a person confirms each deal before the voice speaks on it. Terms are
  versioned and dated by filing, so nothing is claimed backwards.
- **The spread,** s = (O + D − P)/P, annualized at both ends of the
  expected window, since annualizing is very sensitive to the date. The
  excess spread is ŝ = (O + D)/P − e^(rτ).
- **Stock deals need a short** (k acquirer shares per target share). A
  cash account and an IRA can't hold one, and a 100-share put can't hedge
  a few shares. So v1 claims cash deals only.
- **The implied probability,** π = (P·e^(rτ) − B − D)/(O − B).
  - The break price B is the unaffected close, moved by β times the
    market since.
  - B's uncertainty comes from the target's own risk, unseen since the
    announcement.
- **The voice's one assumption:** deals break at κ times the hazard their
  price implies.
  - Then the expected return over bills is (1 − κ)·ŝ to first order,
    whatever B is. The spread is the expected-return proxy, scaled by
    one number.
  - κ̂ = (breaks) / (breaks the market expected), over every deal-day of
    two years the store can price, with Garwood's exact interval. It's
    frozen per version.
- **Timing:** completion is uniform over the confirmed window and breaks
  come at a constant hazard, checked against Mitchell and Pulvino's
  durations.
- **Sizing:** the 5% quantile can't see a break. In the example, sizing
  by it would lose eight times the budget on a break. So each deal is
  sized to lose the per-line budget if it breaks.

**The voice:** `merger`, with a twin, `merger-implied` (κ = 1, the
market's own odds). The twin is there because beating the desk's
random-walk baseline on a deal target proves little. Per deal, the voice
claims the return's quantiles at 5, 21 and 63 sessions, and completion
and break events at 21, 63 and 126.

**Found: the claims grammar can't survive a completed deal.** Resolution
needs a close every session, and a cash-out leaves none, so every claim
past the close goes unresolvable. The same happens today to **the book's
claims when a held name is acquired for cash.** Proposed:
- a **cash-out** at resolution, from a confirmed completion's
  consideration;
- one new target, **`SYM.deal`** (+1 bought, −1 terminated, 0 pending),
  claimed as events;
- **watched names** in the snapshot: priced like the market, never
  moving `as_of`, and claimed by the baseline;
- a **pooled record** across deal targets, since one deal lives too few
  windows for the luck test.

**Milestones:**
- M1, read-only checks: EDGAR's fields, and whether Massive serves
  delisted targets;
- M2, the registry;
- M3, the math;
- M4, the backfill and κ̂;
- M5, the desk and the two voices live;
- M6, the pages and the read surface.

**Decisions:** ten, in the plan's section 10, each with a recommendation.

**Next:** the maintainer's review. Then M1, on their go.
