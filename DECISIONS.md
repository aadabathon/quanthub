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

## D129 — Your profile: how you want the agent to work for you (2026-12-01)

The agent's routines need to know who they're working for:
- what to call you;
- how much to explain, and how far to derive;
- your goals, in your words;
- your schedule;
- how blunt to be, and whether to teach.

None of that should be written into the routines themselves, or they'd
serve one person. So each user gets a profile: `~/.quant_hub/profile.toml`,
beside the settings, outside git. It's read and checked by
`python -m quant_hub.profile [--json] [--template]`.

**Decided:**
- **TOML, checked as the settings are** (D34). Every field is optional.
  An unknown section or key, a wrong type, or a value out of range is
  reported, and that field keeps its default. A missing file reads as
  every default with `exists: false`. Reading writes nothing.
- **It never holds holdings, balances, loan amounts or account numbers.**
  The desk reads what you hold from your broker's files; the profile is
  only how you want to work. Account kinds are words (`roth`), never
  names or numbers. Needs for cash are dates and what for, never amounts.
- **`[risk]` is context, never a rule.** It's what you've said you'd
  accept: the agent argues with it, and nothing enforces it. There are no
  rule sets and no orders.
- **Your thesis is a file of its own,** `thesis.md` beside the profile, in
  your words, since prose doesn't belong in TOML.
- **Schema 1:** the fields are listed in `quant_hub/profile.py`'s
  docstring. `--template` prints a commented profile of the defaults; a
  test holds every example in it valid and every field named.
- **The command exits 1 when the file has a problem,** so a routine can
  say so before it starts.
- **Claim forms are checked against the desk's targets:** a target, a
  horizon in sessions, and an optional event threshold (`book.return@21`,
  `book.fall@63>=10%`).

**What it rules out:**
- **Markdown with a header block:** friendlier, but nothing can check it.
- **A section of `settings.toml`:** that mixes the app's settings with the
  agent's.
- **A profile committed to the repository:** it's one person's, so it
  stays in their state folder (hard rule 6).

**Next:** the agent's routines move into this repository and read the
profile. Then `/setup`, which writes it by interviewing you.

## D130 — The trading routines, for anyone, in this repository (2026-12-01)

A clone of Quant Hub is now the app and its agent environment. Open a
Claude Code chat in the repository, and six routines are there, as skills
in `.claude/skills/`:
- `/setup`, the interview that writes the profile (D129);
- `/morning`, `/week`, `/consider`, `/review` and `/scorecard`.

The brief they follow is `TRADING_CHAT.md`. They were first written for one
person, then generalized: everything that was that person's now comes from
the profile.

**Decided:**
- **Every routine starts with the profile** (`quant_hub.profile --json`):
  - what to call the user, how much to explain, how far to derive;
  - tone, disclaimers, units, teaching, and whether and what to claim;
  - the open and the weekly day;
  - the broker's download steps and folders;
  - goals, risk and thesis, as context to argue with, never rules.

  With no profile, a routine says so, offers `/setup`, and runs on the
  defaults.
- **What stays the same for everyone:**
  - **The user trades.** No order code exists, and the agent gives no buy
    or sell instruction.
  - **Models are voices with records.**
  - **The agent reads Quant Hub's commands,** and never computes analytics
    of its own.
  - **Claims are recorded so they can be scored.** The agent's go under
    "llm"; the user's go under "me", only with their OK of the exact
    lines.
  - **Web searches carry public tickers only.**
  - **The record lives in files** under `~/.quant_hub/agent/`.
- **The agent never reads `settings.toml`,** which holds the user's API
  keys. `/setup` shows the lines for the user to add themselves.
- **The routines can't drift from the code.**
  `tests/test_agent_routines.py` reads the brief and every skill. Every
  command they name must have a `main`, every subcommand must be one its
  parser takes (asked of the parser itself), every flag must be declared
  in its source, and every profile field must be in the schema.
- **The hygiene test** stops treating the brief's name as private, scans
  `.claude/` (other worktrees aside), and refuses any file named like a
  user's personal state (`profile.toml`, `thesis.md`, `directions.md`,
  `*-estate.md`). `.gitignore` lists them too, with `.claude/worktrees/`
  and `.claude/settings.local.json`.
- **`.claude/settings.json` allows the read-only commands** without
  asking: the profile, the desk, three of `trades`, and `decide --list`.
  Importing, snapshots, recording a decision, web searches and writing a
  brief still ask, outside auto mode, unless the user allows them.

**What it rules out:**
- routines that encode one person's schedule, broker or tone;
- an agent that reads keys, or writes the profile without the user's OK
  of its exact text;
- a brief that names a command the code doesn't have.

## D131 — The holdings scan, in the repository, for anyone (2026-12-01)

A clone that's used for real trading carries a risk: someone pastes a
real ticker, an account id or a balance into an example, a test or a doc,
and commits it. Quant Hub's maintainer has guarded against that with a
script of their own outside the repository. Now every clone gets the same
guard, over its own user's downloads.

**Decided:**
- **`tools/holdings_scan.py`.**
  - It reads every CSV under the profile's `[accounts] positions_folder`
    and `activity_folder` (D129).
  - It collects the symbols held or traded there (2 to 6 capitals, less a
    few generic ones such as SPY), account-like ids (6 to 12 digits, or
    masked like `X1234`), and money amounts of $100 or more.
  - A commit that adds any of them is refused. Only the matching tokens
    are printed, never a row.
- **The list is never written down.** It's read from the user's files each
  time and forgotten, so the guard itself can't leak what it guards.
- **`--public` also refuses the private marks** the hygiene test refuses
  (D113). The patterns are built from pieces, so the tool doesn't match
  itself.
- **The standard library only,** run with `-I`. So the hook works in a
  fresh clone before anything is installed. It finds the profile as Quant
  Hub does: beside the file `QUANT_HUB_SETTINGS` names, else in
  `~/.quant_hub`.
- **`.githooks/pre-commit` runs it,** and a clone turns it on with
  `git config core.hooksPath .githooks`. `/setup` offers that, once the
  folders are set. Git never turns a repository's hooks on by itself, and
  it shouldn't.
- **With no profile, or no folders in it,** it says so in one line and lets
  the commit through. Blocking every commit until `/setup` would push a
  newcomer to bypass it.
- **Checked against the maintainer's own script,** on the maintainer's
  real downloads through a scratch profile: the same 43 symbols, 16
  account ids and 455 amounts, nothing in only one of them. (Counts only;
  no token was printed.)

**What it rules out:**
- a guard only one person has;
- a guard that stores what it guards;
- a hook that needs Quant Hub installed, or that blocks a newcomer before
  they've set it up.

## D132 — Godel's next four commands, planned: Prices, Overlay, Financials (2026-12-01)

**Approved, every decision as recommended:**
[docs/godel-priority-2-plan.md](docs/godel-priority-2-plan.md). Planning
only: no code changes. Quant Hub rebuilds Godel Terminal's commands one at
a time from its public docs; the regression and ratio tools are built
(D120, D124–D126). This plans the next four, HP, HCP, HMS and FA, on data
already stored or fetched.

**Decided:**
- **One "Prices" page for HP and HCP** (Ctrl+K finds it by both names): a
  daily OHLCV table with change and change %, a summary bar, NYSE holidays
  as named gray rows and missing bars shown as missing, split days named
  (D57), Traded prices by default (D38).
- **An "Overlay" page for HMS:** up to eight stored series, nothing
  filled. Change % rebases every series at the window's first common
  date, on Adjusted closes (total return); Value shows Traded prices, on a
  log scale by default.
- **"Financials" for FA, in two milestones.** FA1 builds the statements'
  data: a catalog of about 45 lines with concept priority lists, and
  quarters derived from the filings. FA2 is the page, with each cell's
  provenance.
- **Exports are CSV and JSON,** with no new dependency.
- **The order:** P1 (Prices), M1 (Overlay), FA1, FA2, one PR each, each
  with the maintainer's go.

**The one derivation, FA1's quarters:** 10-Q cash-flow statements report
year-to-date figures only, and no filing reports a fourth quarter. So
Q2 = H1 − Q1, Q3 = 9M − H1 and Q4 = FY − 9M, from pieces that share the
fiscal year's start date, each derived cell labelled. Per-share lines
don't subtract (share counts change), so a derived quarter's EPS is
missing, with the reason. That 10-Q cash flows are year-to-date only is
verified at FA1, on a recorded companyfacts sample.

**What it rules out:** intraday prices (the store and the desk are
daily), Excel files through a new dependency, a non-US filer's quarters
(20-F filers file annually), and estimates (no free source).

## D133 — The Prices page (HP, HCP), and tables that refill fast (2026-12-01)

P1 of [docs/godel-priority-2-plan.md](docs/godel-priority-2-plan.md)
(D132), built as planned, with one refinement and one fix found on the
way.

**Decided:**
- **One page, "Prices"** (`gui/pages/prices.py`; Ctrl+K: HP, HCP), on
  `data/price_table.py`: one stored series' daily bars, newest first,
  with each day's change and change %. It reads the store only, and says
  "stored daily bars · not live".
- **The calendar shows, and nothing is filled.** Every weekday from the
  window's start to its last stored bar gets a row:
  - a stored bar;
  - an NYSE holiday, gray and named. `trading_calendar.holiday_names` is
    new: each closure by its rule's name, "(observed)" where the rule
    moved it, special closures by name;
  - "missing": a trading day with no stored bar.
  A stored bar on a closed day stays, with a note. Before 1998, where the
  calendar isn't modeled, only the bars appear.
- **Each change is against the previous stored close,** from before the
  window too, so the first row has one. After missing days it spans them,
  and the row's note says how many.
- **The summary's change runs from the close before the window** to the
  last close. The plan had it from the first row's close, as at Godel,
  which drops the first day's move. This way "1M" is the month's move,
  and the rows' changes add up to it. Where nothing earlier is stored, it
  runs from the first close, and the tile says so.
- **Windows count back from the last stored bar,** and a day is in one
  when it's after the last day less the offset. So "1W" ending on a
  Friday is Monday to Friday, measured from the Friday before. YTD, All
  and two dates (both ends included) are as planned.
- **Split-sized gaps (D57) are named on their rows,** and the table's
  subtitle counts them. Nothing is rescaled.
- **Traded by default (D38),** with Adjusted a click away. A series
  stored only on the other basis falls back to it, and says so.
- **Exports:** CSV and JSON of the rows shown, newest first, through the
  standard library. The JSON carries the summary. Missing numbers are
  blank in the CSV and null in the JSON.
- **`DataTable.set_rows` drops the old rows before refilling,** instead
  of clearing their cells.
  - **Why:** refilling rows the view has already laid out re-measured
    every resize-to-contents column on every cell. That's quadratic: 48 s
    for the Prices page's 521 rows (two years of QQQ), and 8 s for 260
    rows in isolation.
  - **Now:** 0.02 s for those 521 rows, with the same column widths, and
    1,300 rows refill in 0.04 s. The scroll position is kept.
  - **Every `DataTable` refills this way,** so other long tables should
    stop paying for it too. A test fails on the old code.
  - The model/view table the plan held in reserve isn't needed.

**What it rules out:** paging (the table scrolls) and intraday prices, as
planned.

**Checks:** 16 tests of the table (`tests/test_price_table.py`: the rows,
the changes, the summary, the windows, the exports and the holidays'
names) and 6 of the page (`tests/test_gui_smoke.py`: the table, two dates
and the basis fallback, the exports, HP and HCP, the formats, the
refill). The full suite passes: 2,431 tests. It was rendered on a scratch copy of a real store (QQQ,
two years of daily bars) at 1920 and 1280 px. At 1280 the side panels
drop between the cards, as on every page with a side panel.

## D134 — The Overlay page (HMS): eight prices from one base date (2026-12-01)

M1 of [docs/godel-priority-2-plan.md](docs/godel-priority-2-plan.md)
(D132), built as planned, with two refinements found on a real store.

**Decided:**
- **One page, "Overlay"** (`gui/pages/overlay.py`; Ctrl+K: HMS), on
  `data/overlay.py` and `services/overlay.py`. It shows up to eight stored
  prices: daily bars, or outside series that are levels, such as
  Shiller's price. It reads them through the Regression service, as the
  Ratio page does.
- **Change % draws total returns on adjusted closes;** Value draws traded
  prices, on a log scale by default (decision 3, D38). In both views the
  readout shows each series' change and its price at the hovered date.
- **A table over the window:** each series' change, annualized volatility
  and maximum drawdown (on adjusted closes, from `data/stats.py`), its
  last traded price, the dates it's stored from and through, and notes: a
  basis that isn't stored, Shiller's monthly averages, a series stored
  from later, one with no later values.
- **The base date is the last date every series has on or before the
  window's start.** The plan said "the window's first common date". This
  way "1M" is the month's move, measured as the Prices page measures it
  (D133). A series stored from later moves the base to its start, and is
  named. All starts at the first common date.
- **When the base is more than a week before the start, the chart says
  why.** Found on a real store: Shiller's price is dated the 1st of each
  month, so with it in the set, a 1Y overlay ending Nov 27, 2026 had its
  last common date on Oct 1, 2025, 57 days before the window's start.
- **Each line is drawn through its own dates, and nothing is filled.** The
  plan had a series absent on a date draw a gap. On the union of daily and
  monthly dates, a monthly series would then draw nothing (each point
  sits between gaps), and a daily series would break at every month's
  1st that isn't a trading day. Where a series has no value, the readout
  shows "—", and no number uses a filled value.
- **Eight colors:** `PALETTE.categorical` keeps slots 1–3 and adds the
  data-viz reference palette's dark yellow, magenta, green, violet and
  red, in its fixed order.
  - **Checked as lines (adjacent pairs) on the card surface `#0f1522`:**
    worst CVD ΔE 8.5, normal-vision ΔE 20.7, every slot at least 3:1.
  - **Beyond three, not every pair passes** (orange and yellow), so the
    readout and the table always name each line.
  - **A line's color follows its picker slot,** so clearing one series
    never repaints the others.
- **The chart gains three small pieces** (`gui/charts.py`):
  - `Series.bridge` draws through dates without a value.
  - `Series.detail` is a second value in the readout.
  - `StackedTimeSeries(readout_columns=…)` breaks the readout every few
    series, four for the Overlay.
  - The log axis now labels prices of 100 and up without e-notation
    (8,100, not 8.1e+03).

**What it rules out:** filling a series to a common calendar, and
counting a monthly average as a close (the table names Shiller's).

**Checks:** 13 tests of the overlay and its service
(`tests/test_overlay.py`):
- the base date: before the start, a missing date, a late start, All,
  YTD;
- the refusals;
- volatility, drawdown and the last price;
- adjusted against traded prices;
- a monthly series among daily ones;
- what's offered, and the notes.

There are 5 more in `tests/test_gui_smoke.py`: the page and its
defaults, colors by slot and the Value view, HMS, the bridged line and
the readout's rows, and the log axis's labels. The full suite passes: 2,448 tests. It was rendered on
a scratch copy of a real store: QQQ, SPY from two sources and Shiller's
price, at 1920 px.

## D135 — Financial statements from SEC facts: quarters across restatements (2026-12-01)

FA1 of [docs/godel-priority-2-plan.md](docs/godel-priority-2-plan.md)
(D132): the data behind Godel's FA. The derivation was reviewed first and
approved, every review point as proposed. FA2 is the page.

**Decided:**
- **`data/statements.py`:** a catalog of three statements, built from
  stored SEC facts. Pure: facts in, statements out.
  - 14 income-statement lines, 16 balance-sheet lines and 12 cash-flow
    lines.
  - Each line has a priority list of us-gaap concepts. The first with a
    fact for the period wins, as in the DCF.
  - The views are `quarterly(facts)` (the last 12 quarters) and
    `yearly(facts)` (the last 10 years), with `trailing_twelve_months`.
  - Every cell is reported, derived, computed or missing, with its source
    facts, or with its reason.
- **Checked on real filings first** (the SEC's companyconcept API, MSFT
  and AAPL). The plan assumed 10-Q cash flows are year-to-date only.
  AAPL's are, but MSFT's 10-Qs report the quarter too. So a reported
  quarter is used where it exists, and derived only where it doesn't:
  Q2 = half − Q1, Q3 = nine months − half, Q4 = year − nine months.
- **Restatements decide which version of each piece:**
  - *Latest-filed pieces can mix bases.* MSFT's 2018 10-K restated fiscal
    2016's net income, and nothing restated that year's nine months. So
    Q4 came out 6,863M against the 3,122M reported.
  - *First-filed pieces fail the other way,* at AAPL's 2009 start of XBRL
    (164M against 1,229M).
  - **The rule:** each piece is its latest version, and its
    current-since date is the first filing carrying that value. For
    X = B − A, with A the shorter period, X is derived only when B's date
    is 0 to 365 days after A's. Otherwise the cell is missing: "its pieces
    come from different restatements".
  - **Tested on both filers,** 17 lines: of 612 checkable derivations
    accepted, 610 were exact, and 2 AAPL dividend quarters were 0.5–0.7%
    off. In both, the reported quarter was never restated and the year to
    date was. 16 derivations were refused, 11 of which would have been
    exact.
- **A reported quarter wins.** Where a derivation disagrees with it, the
  cell says "the year-to-date figures imply …".
- **Per-share figures and share counts are never derived,** and are
  missing with the reason.
- **Signs:** values are kept as filed. `Line.outflow` and `Line.shown`
  print the five payment lines as outflows. Free cash flow is the one
  computed line: operating cash flow − capex. Gross profit and total
  liabilities appear only where the filer tags them.
- **One list each:** the DCF's concept lists (revenue, pretax income,
  D&A, capex, the debt parts) moved to `data/statements.py`, and the SEC
  provider imports them. Its `WANTED` grows to every catalog concept (77
  pairs). A refetch fills a filer's statements, and the store's table is
  unchanged (schema v4).
- **Real facts under test:** `tests/data/sec_facts_excerpt.json` holds 126
  public facts from the SEC: MSFT's fiscal 2016–2017 net income and
  fiscal 2017 revenue under two tags, and AAPL's fiscal 2009 net income,
  fiscal 2016–2017 dividends and fiscal 2023 operating cash flow. The
  restatement rule is tested where it was found to matter.

**What it rules out:** deriving across restatements, derived per-share
figures, computing a line the filer doesn't tag (other than free cash
flow), and IFRS filers' statements (named as missing, as in the DCF).

**Checks:**
- 21 tests in `tests/test_statements.py`: 15 synthetic and 6 on the real
  excerpt.
- The SEC provider's tests, with the flattening test's unread example now
  a concept nothing reads.
- The full suite passes: 2,468 tests (and the Volatility Lab's 3D test skipped, as it does when offscreen WebGL can't compile shaders).

## D136 — The Financials page (FA): three statements, every cell traced (2026-12-02)

FA2 of [docs/godel-priority-2-plan.md](docs/godel-priority-2-plan.md)
(D132), on FA1's statements (D135). With it, the plan's four milestones
are built.

**Decided:**
- **One page, "Financials"** (`gui/pages/financials.py`; Ctrl+K: FA): a
  company by ticker or CIK, three statements, quarterly (the last 12) or
  yearly (the last 10). Lines are rows and periods are columns, latest
  first.
- **"Show" reads the store with no network; "Fetch from SEC" fetches
  first,** as the plan said.
  - `FundamentalsService.statements` resolves a ticker through the stored
    map alone, unless fetching: the Valuation page's lookup refreshes a
    week-old map, and this one doesn't.
  - Without stored filings, it says to press Fetch from SEC.
  - A failed fetch serves the stored copy and says so.
  - **Facts stored before FA1** hold only the DCF's concepts. The page
    then says a fetch will fill the statements (only when reading the
    store, and only for a us-gaap filer).
- **Values** are shown in millions of the filing's currency, with EPS in
  the currency and share counts in millions. Payments show as outflows,
  negative.
  - The quarterly view of a flow statement opens with the trailing twelve
    months.
  - Derived and computed cells are in lighter ink, and a missing cell is
    "—".
- **Every cell's provenance on hover:** each fact behind it (concept,
  period, value, form, filing date and accession), with the derivation
  or the reason it's missing. `DataTable.set_rows` gains per-cell
  tooltips for this.
- **Ratios under the statement,** each computed (`data.statements.ratios`):
  - gross, operating and net margin, over positive revenue (gross margin
    only where gross profit is tagged, per D135's Review D);
  - revenue growth against the same quarter, or year, a year before.
  - The service builds four more quarters and one more year than the
    page shows, so the oldest columns have their comparison.
- **Exports** write the statement shown, latest first, outflows negative,
  unscaled: CSV of the values, or JSON with every cell's status, note and
  source facts.

**What it rules out:** a non-US filer's quarters (20-F filers file
annually, and the page says so), ETFs (no statements), and estimates (no
free source), as planned.

**Checks:**
- In `tests/test_fundamentals_service.py`:
  - "Show" never touches the network, even with a stale map;
  - Fetch from SEC builds both views;
  - the pre-FA1 note;
  - a failed fetch serving the stored copy.
- In `tests/test_statements.py`: `last`, the ratios and the exports.
- In `tests/test_gui_smoke.py`, on MSFT's recorded SEC facts:
  - the table and its hover;
  - the trailing twelve months;
  - the ratios;
  - the views and statements;
  - both exports;
  - an unknown ticker;
  - FA;
  - the formats.
- The full suite passes: 2,481 tests. The first-visit window test caught the identity note being shown before it had a parent (a stray window); it's attached first now.
- It was rendered on a scratch store holding MSFT's recorded facts, at
  1920 px.

## D137 — Godel's remaining commands, planned: a company workbench, then the market (2026-12-02)

**Approved, every decision as recommended:**
[docs/godel-priority-3-plan.md](docs/godel-priority-3-plan.md). Planning
only: no code changes. The original map left 15 of Godel's commands
"later". Godel's docs for each were read, and the data each needs was
checked (2026-12-02).

**Found:**
- **Two free SEC APIs:** submissions (a company's profile and filing
  index) and frames (one concept for every filer in one call).
- **Massive's free Stocks plan,** the one Quant Hub already uses, also
  has the daily market summary (every US stock's day in one call),
  dividends and FINRA's short interest, 2 years back.
- **Its free Currencies plan** has end-of-day forex and crypto.

So 14 of the 15 now have a free source.

**Decided:**
- **Two tranches, the company first:**
  - **A:** EM (the earnings matrix, on FA's statements); SEC submissions
    and CF (filings); Massive's dividends and short interest, with DVD
    and SI; then DES, which gathers them.
  - **B:** the daily market summary in the store, then MOST, HMAP,
    World, G, EQS and SECF.
- **IMAP is folded into HMAP:** one heatmap page, a treemap grouped by
  sector.
- **WEI and GLCO** are one "World" board on US-listed ETFs as stand-ins,
  labelled as such, with FX.
- **The daily market summary is kept:** every session from now on, with
  two years' backfill on request (about 500 calls at Massive's free
  rate).
- **FX** comes from Massive's free Currencies plan, once the key is
  confirmed to cover it.
- **SECF** grows Ctrl+K instead of being a page.
- **HDS waits** for a CUSIP mapping source whose terms are checked.
- **Each milestone** is one PR with its own decision, planned in full
  when it's next.

**What it rules out:** forward estimates, employee counts, and insider
and institutional percentages (no free source), and live world indices
and commodity futures without IBKR market-data subscriptions.

**For the crypto decision (C0):** Massive's free Currencies plan joins
the candidates. It wasn't checked before because the Stocks key returned
404 for crypto. Nothing here builds it.

## D138 — The Earnings matrix (EM): one metric by quarter and year, its growth, trailing multiples (2026-12-02)

EM, the first milestone of
[docs/godel-priority-3-plan.md](docs/godel-priority-3-plan.md) (D137), on
FA1's statements (D135). Its design was reviewed first and approved,
every review point as proposed.

**Decided:**
- **The page** "Earnings matrix" (`gui/pages/earnings_matrix.py`; Ctrl+K:
  EM), on `data/earnings_matrix.py` and `services/earnings_matrix.py`.
  - **A metric:** Godel's eleven first, then every catalog line.
  - **As a matrix:** Q1–Q4 and the year as rows, fiscal years as columns,
    latest first.
  - **Its growth:** year over year, or period over period.
  - **A chart** of its quarters.
  - **The multiples.**
- **EBITDA** is operating income + D&A, computed and labelled (Review E).
- **The year row** is the year's own figure, not the sum of its quarters,
  which differ when a year is restated: MSFT's fiscal 2016 shows a 3,122M
  Q4 beside a restated 20,539M year. A balance-sheet line's year is its
  year-end balance (Review F).
- **Growth from a zero or negative base is "n/m"** (Review C), and so is a
  multiple over a zero or negative denominator.
- **The multiples are built on market cap and enterprise value**
  (Reviews A and B):
  - market cap is the close as quoted × the cover page's shares
    outstanding, with weighted diluted shares as a labelled stand-in;
  - EV is market cap + current and long-term debt − cash − short-term
    investments;
  - P/E is market cap ÷ net income, not price ÷ a summed EPS, which FA1
    can't always give.
  - **EV is missing** when none of its balance-sheet parts is tagged.
- **No forward estimates** (no free source). One column per past fiscal
  year, at its year-end close, stands in for them (Review D). A filer
  reporting in another currency than its closes has no multiples: no FX
  rate is stored.
- **The closes** are the ticker's stored daily bars as quoted, from
  whichever source reaches latest. Without any, the note says to sync
  them on the Regression page.

**What it rules out:** estimates, summed quarterly EPS, and preferred
stock and noncontrolling interests in EV (not in the catalog).

**Checks:**
- 14 tests of the data and the service (`tests/test_earnings_matrix.py`),
  with hand-computed multiples.
- 5 of the page (`tests/test_gui_smoke.py`), on MSFT's recorded SEC
  facts.
- The full suite passes: 2,500 tests.
- It was rendered on a scratch store holding MSFT's recorded facts, at
  1920 px.

## D139 — SEC profiles and filing indexes in the store, and the Filings page (CF) (2026-12-02)

S1 and CF of [docs/godel-priority-3-plan.md](docs/godel-priority-3-plan.md)
(D137): the first new source of tranche A, and the page on it.

**Decided:**
- **The SEC's submissions API** (`data.sec.gov/submissions/CIK….json`)
  is read through the existing SEC client, with its identity and its
  throttle.
  - **One request** for the main document, then one for each older file
    it names. Its `filings.recent` holds about the latest 1,000 filings,
    and the older files hold the rest in the same arrays. MSFT's three
    hold 1,002, 2,009 and 1,539 filings, back to 1994.
  - **Parsed by `data/filings.py`:** the profile (name, entity type, SIC
    and its description, tickers, exchanges, fiscal-year end, state of
    incorporation, EIN, filer category, business address, phone, website,
    former names) and every filing.
  - **Each filing:** accession, form, filing and report dates, acceptance
    time, 8-K items, primary document and its description, size, XBRL.
    Each accession is kept once, and a row missing an accession, a form
    or a date is skipped.
- **Schema v15** adds `sec_profiles` (the profile, as a JSON document)
  and `sec_filings` (a row per accession), after the usual backup.
  - A refetch replaces a filer's whole profile and index, as companyfacts
    does.
  - The export's README names both tables.
- **`FundamentalsService.filings`:** "Show" reads the store with no
  network (the ticker resolves through the stored map), and "Fetch from
  SEC" fetches first. A failed fetch serves the stored copy and says so,
  as on the Financials page.
- **The page "Filings"** (`gui/pages/filings.py`; Ctrl+K: CF):
  - **The profile,** in two columns, with former names below.
  - **Every filing, latest first:** filing date, form, what it is,
    period, size, XBRL. "What it is" names an 8-K's items (from Form
    8-K's own list) or a form, else gives the document's description.
  - **Filters:** by group (annual and quarterly, current reports, proxies,
    insiders and holders, registrations and offerings, other), by form
    and by date.
  - **Opening:** a double-click or "Open on EDGAR" opens the primary
    document in the browser, and "Open the index" lists every document
    in the filing.
  - **CSV** of the filings shown, with their EDGAR addresses.
  - The profile feeds DES later.

**What it rules out:** a market-wide feed of every company's filings
(EDGAR's own page does that), and reading filings inside Quant Hub: they
open on EDGAR, as filed.

**Checks:**
- 10 tests in `tests/test_filings.py` on rows from MSFT's real index
  (2026-12-02):
  - the profile;
  - recent and older filings, each once;
  - titles and URLs;
  - the filters;
  - the export;
  - the store;
  - the 14 → 15 migration shaped like a new file;
  - the client fetching older files;
  - "Show" offline, and Fetch;
  - a failed fetch.
- 5 tests of the page: the profile and the filings, the filters and
  opening on EDGAR (captured, not opened), the export and CF, what isn't
  stored, and sizes.
- The schema and export tests now expect v15 and the two tables.
- The full suite passes: 2,515 tests.
- It was rendered on a scratch store holding those rows, at 1920 px.

## D140 — Dividends and short interest from Massive, kept; the DVD and SI pages (2026-12-02)

S2, DVD and SI of [docs/godel-priority-3-plan.md](docs/godel-priority-3-plan.md)
(D137): Massive's free plan's dividends and FINRA's short interest, kept
in the store, with a page each.

**Decided:**
- **Two of Massive's free endpoints:**
  - `/stocks/v1/dividends`: every field (id, cash as declared and
    split-adjusted, currency, declaration, ex, record and pay dates,
    frequency, type), where the bar source kept only two;
  - `/stocks/v1/short-interest`: settlement date, shares short, average
    daily volume, days to cover.
- **One Massive client for all of it:** core builds a single
  `MassiveClient` and the bar source and the new service share it, so its
  spacing keeps every Massive request under the free plan's five a minute.
- **Schema v16** adds `dividends`, `short_interest` and
  `corporate_fetches` (`storage/corporate_store.py`).
  - **A refetch upserts:** a record still served is replaced, and one past
    the plan's two years is kept, so the history grows.
  - **`covers_from`** keeps the earliest day the fetches covered (two years
    back from each).
- **`services/corporate_actions.py`:** "Show" reads the store with no
  network; "Fetch from Massive" fetches first, and a failed fetch serves
  the stored copy and says so. Without a key, stored records still show.
- **The ticker's closes as quoted** come from
  `WorkstationService.quoted_closes`: the Earnings matrix's lookup, moved
  so three pages share it.
- **The figures** (`data/dividends.py`), on split-adjusted amounts (the
  scale of the closes as quoted):
  - the 12-month yield: every dividend gone ex in the last 365 days, over
    the close;
  - the indicated yield: the latest recurring dividend × its payments a
    year, over the close;
  - 1- and 3-year growth of the recurring dividends only. A rate needs
    its base year inside the stored history, and from a zero base it's
    "n/m".
- **The pages:**
  - **Dividends** (`gui/pages/dividends.py`; Ctrl+K: DVD): the yields,
    growth, frequency and last close; a chart of the 12-month yield and
    the trailing dividends at each month's last close; the history,
    latest first, specials marked.
  - **Short interest** (`gui/pages/short_interest.py`; Ctrl+K: SI): the
    latest report and its change; a chart of shares short, days to cover
    and the close by settlement date; every report.
- **Short interest's changes aren't colored.** Whether more short sellers
  is good or bad news is a judgment, and status colors mean state.

**What it rules out:**
- more than two years of history on the free plan, except as fetches
  accumulate;
- a 3-year growth rate until then (it says why);
- coloring a short-interest change as good or bad.

**Checks:**
- 12 tests in `tests/test_corporate_actions.py`:
  - the yields, the frequency and growth, with hand-computed values;
  - the base year's coverage, including an off-by-one found and fixed
    while writing them;
  - n/m;
  - no close or no recurring dividend;
  - the yield chart;
  - short-interest changes;
  - the provider's parsing of both endpoints;
  - upserts that keep history;
  - the 15 → 16 migration;
  - the service, without a key and with a failed fetch.
- 4 tests of the pages.
- The Earnings matrix's tests pass on the moved lookup.
- The full suite passes: 2,530 tests (and the Volatility Lab's 3D test skipped, as it does when offscreen WebGL can't compile shaders).
- Both pages were rendered on a scratch store, at 1920 px.

## D141 — The Description page (DES): a company at a glance (2026-12-02)

DES of [docs/godel-priority-3-plan.md](docs/godel-priority-3-plan.md)
(D137), the last milestone of tranche A. One page gathers the SEC's
profile, the statements and cover page, Massive's dividends and short
interest, and the stored closes. Its design was approved as proposed
(review points A–H in `data/description.py`).

**Decided:**
- **Most figures are another page's,** computed by the same function, so
  the pages agree:
  - valuation is EM's "Last 4Q" column (`multiples`);
  - the yields are DVD's (`summarize`);
  - the latest short-interest report is SI's.
- **β (A):** two years of weekly simple returns on adjusted closes, the
  stock on SPY, with no leads or lags, through the Regression service.
  - **Shown:** raw with its Newey–West error, and Blume-adjusted beside
    it.
  - **Under 60 weeks** it's missing and says to sync more history. No
    daily figure stands in.
- **The payout ratio (B):** dividends paid over net income, both over the
  trailing twelve months. It's n/m on a loss, and 0% with none paid.
- **The public float (C):** `dei:EntityPublicFloat` joins the SEC facts
  kept.
  - **Shown as filed:** dollars, dated the second fiscal quarter's last
    business day, with the shares it implies at that day's close,
    marked ≈.
  - **No affiliate share:** filers round the float. Microsoft's latest is
    $3.6 trillion, so ±1.4%.
- **Short interest as a share of shares outstanding (D),** both dates
  named.
- **One "Fetch all" (E):** the SEC's facts and filing index, then
  Massive's dividends and short interest.
  - **Each part fails on its own** and says why.
  - **Without a key,** the stored Massive parts show, and the note says
    the fetch was skipped.
- **A one-year price chart (F),** with the last close, the 52-week range
  of the closes and the 1-year change.
- **The shortcuts (G):**
  - FA, EM, CF, DVD and SI gain `show_ticker`;
  - Prices' `select_series` waits for its list;
  - Regression fits the ticker on SPY;
  - the latest 10-K opens on EDGAR.
- **One note (H)** names what no free source gives.
- **The code:**
  - **The page** (`gui/pages/description.py`; Ctrl+K: DES): Price,
    Valuation, Dividends, Risk, Profile and Size, with the company field,
    Open and Not shown at the side.
  - **The service** (`services/description.py`): `DescriptionService.load`,
    one `Part` per source.

**What it rules out:**
- an insider-ownership figure derived from the float;
- a daily β standing in for two years of weekly returns;
- employee counts, ownership and forward P/E (no free source).

**Checks:**
- 15 tests in `tests/test_description.py`.
  - **The figures:**
    - the price summary, and a short history;
    - the float and its implied shares, without a close or the fact, and
      kept by the provider;
    - the payout ratio: n/m, 0% and missing;
    - short interest as a share;
    - the dividend dates.
  - **The service:**
    - every part from the store with no network;
    - β equal to the Regression service's fit, and near the planted 1.2;
    - β's reasons: no SPY, under 60 weeks;
    - each part failing on its own;
    - a failed Massive fetch served from the store;
    - a CIK finding its ticker.
- 5 tests of the page:
  - every section from the store;
  - valuation equal to EM's "Last 4Q";
  - what isn't stored, and what a fetch skipped;
  - every shortcut opening its page on the company;
  - the formats.
- The full suite passes: 2,549 tests (and the Volatility Lab's two WebGL tests skipped, as they are when offscreen WebGL can't compile shaders).
- It was rendered on a scratch store, at 1920 and 1280 px.

## D142 — Every US stock's day in the store (S3), and the Movers page (MOST) (2026-12-02)

S3 and MOST of [docs/godel-priority-3-plan.md](docs/godel-priority-3-plan.md)
(D137), the first milestone of tranche B. Massive's daily market summary
is kept, a session at a time, with the splits, the ticker list and the
SEC's share counts. The Movers page ranks a stored session. Its design
was approved as proposed (review points A–G in `data/market_summary.py`).

**Decided:**
- **Four free sources, checked 2026-12-02:**
  - Massive's market summary: every exchange-listed stock's session in
    one call;
  - Massive's splits;
  - Massive's ticker list: name, type, exchange, CIK;
  - the SEC's frames of cover-page share counts, about 4,200–4,500 filers
    a quarter.
- **Prices as traded, with Massive's splits (A).** A change across a split
  scales the previous close by the product of from/to over the splits
  executed after it, up to the session. Split-adjusted sessions would go
  stale at the next split.
- **The universe (B):** stocks (common stock, ADRs and their kin) by
  default, funds optional, everything else only under "everything", from
  Massive's ticker types.
- **Market cap (C):** the close times the filer's latest cover-page count
  in five quarterly frames, scaled across later splits.
  - **None** for ADRs (the count is of ordinary shares), for a filer with
    several share classes, and for a count over 400 days old.
  - **A row with none** fails any cap filter.
- **One filter set for all four lists (D),** with a $2B default minimum
  cap; the count is 10, 25, 50 or 100.
- **No sector filter yet (E):** S1 keeps a profile only for a company
  someone looked up, and the bulk sources are 1.6 GB (`submissions.zip`)
  or quarterly zips of 65–128 MB (the Financial Statement Data Sets).
  - **A Sector column** shows the SIC division where a profile is stored.
  - **EQS** takes up the bulk source.
- **One request per task (F).** The page runs the chain, and between two
  Massive requests a GUI timer waits the client's 12.5 s, so the single
  worker (D9) is free for other pages.
  - **"Fetch latest":** the stale lists, then the sessions since the last
    stored.
  - **"Backfill two years":** every missing session, newest first. It can
    be stopped, and it resumes with what's missing.
  - **Never at launch.** Ctrl+K has "Fetch the market summary" and
    "Backfill the market summary".
- **Double-clicking a row** opens the Description page on it (G).
- **Schema v17:** `market_days` (`WITHOUT ROWID`), `market_fetches`,
  `stock_splits`, `market_tickers` and `sec_frames`. Two years is about
  5.5 million rows, a few hundred MB (decision 4).
- **The code:**
  - `data/market_summary.py`;
  - `providers/massive.py` (`market_summary`, `splits`, `tickers_page`) and
    `SecClient.frame`;
  - `storage/market_store.py`;
  - `services/market_summary.py`;
  - `gui/pages/movers.py` (Ctrl+K: MOST).

**What it rules out:**
- split-adjusted sessions in the store;
- a market cap for ADRs, share classes and stale counts;
- a sector filter before a bulk SIC source;
- fetching at launch, or holding the worker through a backfill.

**Checks:**
- 15 tests in `tests/test_market_summary.py`.
  - **The change:** across a forward split, a reverse split, two splits,
    and splits outside the interval; a missing previous close.
  - **The market cap:** across a split, and each reason there's none.
  - **The lists:** each ranking with its ties, and the filters.
  - **The parsing:** frames, periods, SIC divisions; the provider's
    session, splits and ticker pages; the SEC client's frame.
  - **The store:** the 16 → 17 migration; a session replaced whole; the
    lists upserted.
  - **The service:**
    - the calendar;
    - stale lists, then new sessions;
    - an unpublished session not recorded;
    - the annotated view;
    - no key, no identity, no session before.
- 4 tests of the page:
  - the lists and filters;
  - a row opening DES, and Ctrl+K;
  - a backfill that runs, stops and resumes with only what's missing;
  - no key.
- The full suite passes: 2,569 tests (and the Volatility Lab's WebGL test skipped, as it is when offscreen WebGL can't compile shaders).
- It was rendered on a scratch store of 400 made-up tickers, at 1920 and
  1280 px.

## D143 — The Heatmap (HMAP, with IMAP): an index as a squarified treemap (2026-12-02)

HMAP of [docs/godel-priority-3-plan.md](docs/godel-priority-3-plan.md)
(D137), tranche B's second milestone, with IMAP folded in (decision 2).
An index or the Markets watchlist as a treemap: sectors, then stocks,
sized by weight or market cap, colored by the session's change. Its
design was approved as proposed (review points A–H in
`data/heatmap.py`).

**Found while designing (checked 2026-12-02):**
- **SPY's N-PORT** (filed 2026-11-25, as of 2026-09-30) lists 504 holdings
  by CUSIP and ISIN, with no tickers.
- **S1 has profiles** only for companies someone looked up, so it has no
  sectors for the whole index.

**Decided:**
- **Weights (A):** the index fund's newest N-PORT, its common-equity lines
  renormalized, then drifted by each price since the report date:
  :math:`w_i \propto w_i(r)\, c_i(t) / \tilde c_i(r)`, the earlier close
  split-scaled.
  - **It's exact** for fixed share counts.
  - **A name without both closes** keeps its filed share.
  - **Market cap** is the other "Size by".
- **Tickers (B):** OpenFIGI's mapping API (`providers/openfigi.py`).
  - **Its terms:** FIGIs are public domain.
  - **Its pace:** 250 CUSIPs a minute without a key, so SPY maps in about
    two minutes.
  - **Kept** in `cusip_tickers` (schema v18), remapped after 90 days or
    when a ticker leaves the session.
  - **"BRK/B" becomes "BRK.B".**
  - **The same map serves HDS** later.
- **Sectors (C):** the 11 Select Sector SPDR funds' N-PORT holdings, by
  CUSIP. Anything else is "Unclassified" (index changes between reports)
  or "Other" (watchlist names outside the S&P 500).
- **The layout (D):** a squarified treemap (Bruls, Huizing and van Wijk,
  2000) in two levels (`data/treemap.py`). The paper's example is
  reproduced exactly.
- **Color (E):** blue up, red down, gray within ±0.5%, in nine bins at
  ±0.5, 1, 2 and 3% (`PALETTE.diverging`).
  - **Each red step** matches its blue step's OKLab lightness (0.43 to
    0.72).
  - **Matched pairs pass CVD** at ΔE ≥ 15.5.
  - **A tile big enough** shows its ticker and signed change in an ink
    that clears 4.5:1.
- **The universes (F):** the S&P 500 (SPY), the Dow (DIA), the Markets
  watchlist. Clicking a sector zooms into it, in place of IMAP's
  sub-industries.
- **The page (G):** a Map | Table switch, the five best and worst movers,
  and a click on a tile, row or mover opens DES.
- **Fetching (H):** "Fetch holdings" checks each fund's N-PORT at the
  SEC's pace, then maps the CUSIPs that need it, ten a request, 2.4 s
  apart. Prices come from S3. Nothing is fetched at launch.

**As built:**
- **The chain is shared:** `gui/step_chain.py` runs a plan's steps for
  both Movers and the Heatmap, and a step carries its own `spacing_s`.
- **The treemap is painted** (`gui/charts.py`'s `Treemap`), since it has
  no axes or zoom for pyqtgraph to give; `DivergingLegend` sits under
  it.
- **`FundHoldingsService.stored`** reads a report with no network.

**What it rules out:**
- name-matching N-PORT holdings to tickers;
- a sector tree below the funds' sectors;
- green for up.

**Checks:**
- 13 tests in `tests/test_heatmap.py`.
  - **The treemap:** the paper's example, areas and tiling, one value,
    zeros, two levels.
  - **The data:** constituents, sectors, the drifted weights by hand
    (across a split, and with a filed share kept), the bins at each edge.
  - **OpenFIGI:** tickers, "BRK/B", no match, two matches, a 429 waited
    out.
  - **The store:** the 17 → 18 migration.
  - **The service:**
    - an index from stored reports;
    - the fetch plan, and the mapping of what's missing and of what's
      90 days old;
    - the watchlist.
- 3 tests of the page:
  - the map by sector, the zoom and the movers;
  - the table, clicks on a header and a tile, and Ctrl+K;
  - the watchlist sized by market cap, and no identity.
- The Movers page's tests pass on the shared chain.
- The full suite passes: 2,585 tests (and the Volatility Lab's WebGL test skipped, as it is when offscreen WebGL can't compile shaders).
- It was rendered on a scratch store of a made-up 500-stock index, at 1920
  and 1280 px.

## D144 — Godel, priority 4, planned: a company's events, its insiders and holders, the news, and the rates (2026-12-02)

**Approved, every decision as recommended:**
[docs/godel-priority-4-plan.md](docs/godel-priority-4-plan.md). Planning
only: no code changes. The original map left about twenty of Godel's
commands with no free source, or as live only. Godel's docs for them were
reread, and the free sources were checked again (2026-12-02).

**Found:**
- **Massive's free plan grew.** It now includes:
  - news (2 years, updated hourly, tagged by ticker);
  - IPOs (upcoming and 2 years back);
  - FINRA's daily short volume, float and related tickers;
  - the Federal Reserve's economy data, all history: the Treasury curve
    from 1962, breakevens and the 5y5y, CPI and PCE, labor, funding
    rates.
- **Massive's SEC-derived endpoints** (insiders, 13F, 8-K categories) are
  free only "during the early-access beta period".
- **Massive's terms:**
  - The Market Data terms (2026-11-03) are unchanged. 5(c) and 5(g) allow
    a tool, an AI tool included, to process the data on the user's
    behalf, but not to train a model on it or use it for its own purposes.
  - The Individuals terms were updated 2026-11-24 and defer to them.
- **The SEC:**
  - Each Form 4's XML gives the insider, each transaction's code, shares
    and price, and the 10b5-1 box.
  - The insider data sets cover 2006 on, at 8–13 MB zipped a quarter.
  - The 13F data sets cover 2013 on, at 82–96 MB a quarter.
- **What that unblocks:** N, IPO, EVT (still "coming soon" at Godel), ERN's
  history half, and HDS (D143's CUSIP map). The FRED regressors no longer
  wait on a FRED key.

**Decided:**
- **The order:**
  - **Priority 4:** F1 (the rates), S4 + INS (insiders), EVT (events),
    S5 + N (news), ER (earnings without estimates), S6 + HDS (holders),
    and X (short volume, float, peers, IPO), which can go anywhere.
  - **Then the rest of tranche B (D137):** World, EQS, SECF, and G last.
- **F1's source:** Massive's economy data, with no new key. FRED's key
  stays the way to the VIX and the broad dollar. The 10-year real yield
  is the nominal yield less the breakeven, checked against FRED's
  definition at F1.
- **The SEC is the source of record for filings data.** Massive's beta
  endpoints aren't used.
- **Insiders:**
  - current filings per company, from each Form 4's XML;
  - on request, every issuer's open-market purchases and sales from the
    SEC's quarterly data sets.
- **News is stored**, for the names asked and the daily run's. Articles
  never go into commits, docs or fixtures.
- **The next results date** is estimated from last year's (the same
  quarter plus 52 weeks), labelled, and its error measured at EVT.
- **HDS stores** only holdings whose CUSIP maps to a known ticker, eight
  quarters back on request.
- **ER's priced move** comes from the term structure (two expiries after
  the release; Dubinsky, Johannes, Kaeck and Seeger, 2019), with the
  straddle as a check. Its derivation is reviewed first.
- **IPO** is in X.
- **Each milestone** is one PR with its own decision, planned in full
  when it's next.

**What it revises:** D137 ruled out insider and institutional
percentages, for want of a free source. The SEC's Form 4s and 13F data
sets are that source.

**What it rules out:**
- **No free source:** analysts' ratings (ANR), estimates and beat or
  miss, transcripts (TRAN), Reuters' headlines (TOP).
- **Live only:** TAS, ALLQ, HALT, FOCUS, WEIF, and N's live feed.

## D145 — Rates and the economy from Massive (F1): the Treasury curve, inflation, labor and funding as outside series (2026-12-02)

F1 of [docs/godel-priority-4-plan.md](docs/godel-priority-4-plan.md)
(D144), the first milestone of priority 4. Massive's economy data, with
the key Quant Hub already has, stored as outside series, so the
Regression page takes the curve, inflation and the funding rates as
regressors. Its design was approved as proposed (review points A–F in
`providers/massive_economy.py`).

**Found while designing (checked 2026-12-02, one call per endpoint and
FRED's own data tables):**
- **Each endpoint came back whole in one reply.** Each is "included in
  all plans", not beta, with all history: the curve from 1962, CPI from
  1947, labor from 1948, the funding rates from 1954.
- **The breakevens and the 5y5y are monthly averages** (FRED's T10YIEM),
  not daily as D144's plan said. So Massive gives no daily real yield.
- **Massive's docs and replies differ:**
  - the 6-month, 3-, 7- and 20-year yields are listed but not sent;
  - `cpi` is the seasonally adjusted CPIAUCSL, though the docs say not
    adjusted;
  - `cpi_year_over_year` stops at 2025-04.
- **Treasury's curve is quoted "at or near 3:30 PM"** (its methodology,
  revised 2025-02-18). That fills the close `data/aligned.py` had left
  "unknown until F1".

**Decided (as proposed):**
- **A, per-series timing:** each series carries a `Timing`: its close
  (or none), whether it's an average, and a monthly value's release lag.
  `ExternalDataService.timing` serves it, falling back to the source's
  row. The curve closes at 15:30 New York, under the hour at which the
  regression shifts. The funding rates are averages of the day's trades,
  with no close. CPI, PCE and the market breakevens are averages
  (Working's caveat). FRED's DGS3MO gets the same 15:30 close.
- **B, 32 series:**
  - **daily:** 7 maturities of the curve; 7 funding rates (effective fed
    funds, the target range's bounds, IORB, SOFR, two commercial-paper
    rates);
  - **monthly:** 7 inflation expectations (3 market averages, the
    Cleveland Fed's 4); 5 inflation series; 4 labor series; 2 derived
    real yields.
  
  Volumes, repo amounts and the stale year-over-year CPI are left out.
- **C, the names:** Massive's field names as ids, under source
  `massive-economy` (shown as "Economy"), so Massive's data stays apart
  under its terms. Each series' note names its FRED counterpart.
- **D, the real yields:** derived monthly, as the month's average nominal
  yield less its breakeven, labelled. FRED's catalog gains T10YIE, T5YIE,
  DFII10, DFII5 and DTWEXBGS, which come in daily once a FRED key is set.
- **E, release lags:** monthly series are dated by the month they
  measure, as FRED dates them. Each note gives its usual lag (CPI about
  two weeks, PCE about four), and the regression's data line repeats it.
- **F, fetching:** on request only, from the Data page or Ctrl+K "Fetch
  economy data". It takes five calls, about a minute. The plan said the
  daily run refreshes them "as FRED's are", but FRED's aren't refreshed
  by the daily run. The daily run gains this when a desk voice first
  reads a rate.

**As built:**
- **Every catalog entry matches FRED** on its latest observations.
- **The derived real yields** are within 0.0082 points of FRED's FII10,
  and 0.0050 of FII5, over 14 months. Two roundings allow 0.01.
- **The New York Fed's terms ask only for attribution,** in its own form,
  so SOFR stays.
- **The real-data check** ran on a scratch store, through the Regression
  page's service: 494 daily changes over two years.
  - **IEF on the 10-year:** β = -0.0704 (Newey–West se 0.0008), R² 0.95.
    iShares gives a 6.93-year duration, which predicts -0.069.
  - **TLT on the 30-year:** β = -0.155, R² 0.95, against a 14.88-year
    duration.
  - **SPY on the 10-year:** +0.001 ± 0.018.
- **The β-by-sampling note** now says "each close is within an hour of
  the target's, or isn't known". It had said "the closes match", also
  for FRED's series, whose close isn't known.
- **No Massive values are in the repository:** the tests' replies are
  synthetic.

**Checks:**
- 39 new tests (`tests/test_massive_economy.py`), and the FRED tests
  extended.
- The full suite passes: 2,626 tests.
- It was rendered at 1920 and 1280 px on the scratch store: the Data page
  (preview, citation, note) and the Regression page (IEF on the 10-year).
  The Data page's button reads "Fetch economy", so four buttons fit at
  1280.

## D146 — Insiders (S4a, INS): each company's Forms 3, 4 and 5, counted once, with the planned sales named (2026-12-03)

S4a of [docs/godel-priority-4-plan.md](docs/godel-priority-4-plan.md)
(D144). A company's insider filings from their XML on EDGAR, stored
whole, and the Insiders page (Ctrl+K INS; Godel has no insider command),
with a card on DES. The design was approved as proposed (review points
A–I in `data/insiders.py`).

**Found while designing (checked 2026-12-02 in a browser):**
- **MSFT's index:** 3,344 Forms 3, 4 and 5 since 1999, 3,244 of them as
  XML (mid-2003 on), about 115–140 a year. There are also 46 Form 144s.
- **The XML:** a filing's raw XML is the index's styled document without
  its `xslF345X0n/` folder.
- **The 10b5-1 box** (`aff10b5One`) is on the form since 2023.
  - The CFO's 2026 sales tick it, and say so in the remarks.
  - A 2022 officer's sale has no box and no words: whether it was planned
    can't be told.
- **An amendment repeats its original:** MSFT's 4/A 0001062993-24-019893
  re-files 0001062993-24-019890 whole, for a power of attorney. Summed
  naively, the line would count twice.
- **The SEC's Insider Transactions Data Sets** (2006 on, 8–13 MB a
  quarter) have no 10b5-1 column.

**Decided (as proposed):**
- **A, a split:**
  - **S4a, now:** each company's filings, the page and the card.
  - **S4b, next:** the quarterly data sets for every issuer.
- **B, the window:** a company's first fetch takes its last two years
  (about 260 filings for MSFT). Later fetches take only new filings.
- **C, what counts:** the totals and the chart count only open-market
  purchases and sales (P and S). The table lists every line.
- **D, planned or not:** three states.
  - **Planned:** the box is ticked, or the remarks or the line's footnote
    say Rule 10b5-1 (not "not … 10b5-1").
  - **Not planned:** the box is unticked.
  - **Unknown:** neither.
  
  The unknown share is shown beside the planned one.
- **E, amendments:** an amendment replaces the latest earlier filing with
  the same issuer, reporting owners and period, filed on the amendment's
  original date. An amendment with no such filing counts as filed.
- **F, joint filings:** they count once. Buyers and sellers are counted
  by owner set.
- **G, the store:** schema v19, four tables (`insider_filings`,
  `insider_owners`, `insider_transactions`, `insider_footnotes`), each
  filing written whole.
- **H, fetching:** the index first, then the missing XMLs, newest first,
  25 a step through `StepChain`, with Stop. It needs `[sec] identity`,
  and never runs at launch.
- **I, the page:**
  - totals over 3, 6 and 12 months;
  - monthly bars under the close;
  - the transactions, with the Form 144 notices.
  
  DES gets six months.

**As built:**
- **The real-data check ran in a browser.** No SEC identity is set, and
  the maintainer chose not to send one, so MSFT's 2024-12-02 to
  2026-12-02 filings were fetched in Chrome and counted by the same rules,
  written again in JavaScript:
  - **The filings:** 262 (257 Form 4s, 3 Form 3s, a 3/A, a 4/A), and 21
    Form 144s.
  - **Amendments:** both matched, none unmatched.
  - **The lines:** 312, 128 derivative. By code: A 186, F 62, S 54, G 7,
    P 2, J 1.
  - **The box:** ticked 5 times, unticked 252, absent 3.
  - **6 months:** $84.9M sold by 4 sellers, 85% planned, no purchases.
  - **12 months:** one purchase ($1.99M), and $99.0M sold, 73% planned.
  
  The app's own fetch end to end waits for an identity.
- **The bars** are `charts.Bars` on `Panel.bars`, on their own monthly
  dates, not a `Series` option. A sale, drawn down, reads out as dollars
  sold.
- **The table fits at 1920 px:**
  - "Purchase (open market)" and "Sale (open market)";
  - roles without titles, the titles in the row's tooltip;
  - balanced columns.
  
  At 1280 the side cards drop between the main ones (D56), and the table
  scrolls sideways.
- **The parser** reads children through `_children`, since an empty XML
  element is falsy.
- **The chain's stop rule** excludes `OwnershipError`: an unreadable
  filing is noted, never fatal.

**Checks:**
- 28 new tests (`tests/test_insiders.py`), on four recorded MSFT filings
  (fetched in a browser, matched to EDGAR's length) and synthetic ones.
  The schema tests now reach v19.
- The full suite passes: 2,654 tests.
- It was rendered at 1920 and 1280 px on a scratch store: INS (activity,
  bars under the close, the transactions in both views) and DES's
  Insiders card, which matches INS's 6-month column.

## D147 — Insiders' history (S4b): the SEC's quarterly files for every company, and who's buying across companies (2026-12-03)

S4b of [docs/godel-priority-4-plan.md](docs/godel-priority-4-plan.md)
(D144, D146's Review A). The SEC's Insider Transactions Data Sets, one
quarter a file back to 2006, give each company's history on INS and a
view across companies; Godel has nothing like the latter. The design was
approved as proposed (review points A–J in
`providers/sec_insider_datasets.py`).

**Found while designing (one quarter downloaded with leave, 2026-12-03):**
- **The listing:** 83 files, 2006 Q1 to 2026 Q3, 887 MB, in two folders.
  So links are read from the listing page, never built.
- **2026 Q3:**
  - 38,152 filings filed July to September, from 2,847 companies with
    open-market trades;
  - 59,885 Table I lines, 30,625 of them open-market purchases or sales;
  - 93,807 footnotes, 27 MB of text.
- **The 10b5-1 box is in the file** (`AFF10B5ONE`: "0", "false", "1",
  "true" or blank), though the SEC's PDF readme omits it. The readme in
  the zip documents it.
- **Symbols are as filed:** 78 issuers had blank or "NONE" (non-traded
  funds, employee-owned companies).
- **Keeping only filings with open-market trades** and their 10b5-1
  footnotes: 8.8 MB a quarter.

**Decided (as proposed):**
- **A, what's kept:** open-market filings, their owners and lines, the
  remarks, and only the footnotes that cite Rule 10b5-1.
- **B, how far back:** "Fetch history" loads three years (12 quarters,
  about 105 MB). "Back to 2006" loads the rest (about 1 GB).
- **C, overlap:** keyed by accession, and the XML (S4a) wins.
- **D, planned or not:** S4a's rule, with the files' box read the same
  way.
- **E, links:** from the listing page.
- **F, freshness:** the view says how recent the newest file is.
- **G, the view across companies:** a card on INS: a window of 30, 90 or
  180 days, companies ranked by distinct buyers then dollars bought,
  listed only by default, a double-click opening the company.
- **H, tickers:** from the SEC's map by CIK. The filed symbol is the
  fallback, marked "as filed".
- **I, fetching:** one `StepChain` step per missing quarter, newest
  first, resuming.
- **J, the store:** schema v20 adds `insider_datasets` and an index on
  `insider_transactions (date)`. Amendments are matched to originals in
  any quarter.

**As built:**
- **2026 Q3 through the app's code** reproduced the counts: 12,961 filings,
  30,625 lines, 2,847 companies, 0 skipped, 1.3 s, 10.2 MB. The 90-day
  view reads in 0.4 s.
- **2015 Q3** (downloaded with leave) has no box column. It imports
  cleanly (14,703 filings, 30,203 lines). Its sales are 1% planned by the
  words, 99% unknown.
- **Amendments come late:** a median of 23 days after the original, but
  the 99th percentile is 1,093 days. So originals are found by exact match
  (issuer, owners, period, original date), with no time limit.
- **A price guard** (`data/insiders.implausible_prices`):
  - **Why:** as filed, 2026 Q3 holds a $1.6 quadrillion "purchase" (40M
    shares at $40M), and 2015 Q3 holds $9.6 trillion in lines over $1B.
  - **The rule:**
    - a line more than 20 times off the median of *other insiders'*
      prices for the company within 90 days is set aside;
    - with none to compare, a price of $10,000 or more is set aside.
    
    Set-aside lines count as trades. Their dollars are left out, and pages
    say how many.
  - **The result:** 2026 Q3 has $7.8B bought and $44.3B sold. NVR,
    AutoZone and Diamondback's $1.86B sale are kept.
  - **Its limit:** a shell's single filer typing about $990 a share
    passes. It only inflates that shell's own row.
- **A company known only from the quarterly files** opens on INS by CIK
  or symbol, and says that "Fetch insiders" adds its index and latest
  months.
- **With no SEC ticker map stored,** the view shows every company and says
  why.
- **Two renames:**
  - the 10b5-1 test is `cites_rule_10b5_1`, so the public-hygiene check
    doesn't read it as a private document's name;
  - the page reads the data-set source through the service (layering).

**Checks:**
- 13 new tests (`tests/test_insider_datasets.py`), on synthetic quarters
  in the SEC's layout. The schema tests now reach v20.
- The full suite passes: 2,665 tests (two Volatility Lab WebGL tests
  skip offscreen).
- It was rendered at 1920 and 1280 px on the real 2026 Q3 scratch store:
  the Across companies card, and MSFT known only from the file.

## D148 — Events (EVT): companies' filings, insiders, dividends and what's ahead, on one timeline (2026-12-03)

EVT of [docs/godel-priority-4-plan.md](docs/godel-priority-4-plan.md)
(D144). Godel lists EVT as "a consolidated real-time feed of company
events" and marks it "coming soon". Quant Hub already stored the parts
(S1's filing index, S2's dividends and short interest, S3's splits, S4's
insiders), so EVT puts them on one dated list, for one company or the
Markets watchlist, with what's ahead. The design was approved as proposed
(review points A–I in `data/company_events.py`).

**Found while designing (checked in a browser, 2026-12-03):**
- **Acceptance times are UTC,** daylight saving included. JPMorgan's
  results 8-Ks came at 06:30 or 06:41 New York, before the open;
  Microsoft's at 16:04 and Apple's at 16:30, after the close.
- **The next results date:** last year's results 8-K plus 52 weeks. Over
  768 results 8-Ks from 12 companies (2012–2026), it was exact in 55%,
  within 3 days in 75%, within 7 in 96% and within 14 in 99%.
- **A proxy's report date is the annual meeting** when it's after the
  filing date (AAPL, MSFT, KO; each matches its vote-results 8-K).
  JPM's equals its filing date, so its meeting can't be told.

**Decided (as proposed):**
- **A, sources:** the store only. What a company lacks is named, with the
  fetch that fills it.
- **B, categories:** one row per filing, under its weightiest 8-K item:
  Warnings (1.03, 1.05, 2.04, 2.06, 3.01, 4.01, 4.02, NT 10-K/10-Q),
  Results, Deals, People, Governance, Capital, Holders (13D/13G, both
  spellings), Insiders, Reports, Dividends, Splits, Short interest, Other.
- **C, the session:** the acceptance time in New York says before the
  open, during the session or after the close, and which session reacts
  (`trading_calendar`).
- **D, ahead:** the next results (estimated, "±7 days in 96% of past
  releases", merged within 30 days, dropped once a 2.02 lands), declared
  dividends' dates, and the annual meeting.
- **E, insiders:** one row per Form 4, amendments in place, open-market
  only by default; the price guard applies. Form 144s and Form 3s are rows
  of their own.
- **F, scope:** companies entered, or the Markets watchlist; 7, 30, 90 or
  365 days back and 30 or 90 ahead (90 and 30 by default).
- **G, fetching:** "Fetch" runs each company's SEC index and insiders,
  then Massive's dividends and short interest, as one `StepChain`. A part
  without its setting is skipped with a note.
- **H, the read command:** `python -m quant_hub.timeline MSFT AAPL
  [--watchlist] [--back 90] [--ahead 30] [--all-insiders] [--json]`
  (`events.py` is the GUI's bus).
- **I, the page:** Ctrl+K EVT: Next up, the timeline (ahead rows marked,
  warnings tinted, a double-click opening EDGAR or INS), the filters, and
  Not stored.

**As built:**
- **Prospectuses are one row a company a day,** under Capital (B had them
  in Other, a row each). In the 90 days to 2026-12-03, JPMorgan filed
  6,354 of them (424B2, 424B3, FWP) on 61 days, for its structured notes;
  MSFT and AAPL two or three. Without this, a bank on the watchlist
  buries every other row.
- **A filing's day is its acceptance day in New York;** EDGAR dates one
  accepted after 17:30 on the next business day.
- **Forms 4 and 5 in the index aren't rows,** the stored filings are; the
  index's unstored ones are counted under Not stored.
- **An estimate not yet filed** stays up to 7 days past its date (the 96%
  band) before it's dropped.
- **Two small reads:** `InsiderService.stored(cik)` and
  `CorporateActionsService.stored(ticker)`, the store without the index or
  the closes.
- **Limits:**
  - early closes aren't modeled;
  - a company's own Forms 4 as another company's owner count as not stored
    (as on INS, where Fetch insiders asks for them again);
  - at 1280 px the timeline card is narrow (D56), so What and Detail are
    cut short, whole on hover.

**Checks:**
- 49 new tests (`tests/test_company_events.py`):
  - the categories and every 8-K item;
  - the recorded acceptance times (JPM, MSFT, AAPL, summer and winter),
    Friday and holiday-eve releases, Good Friday;
  - the estimate (merging, landing, the grace week, no history);
  - the recorded proxies;
  - the timeline on MSFT's recorded index and its CFO's Form 4, with
    synthetic dividends, splits and short interest;
  - the service, the fetch chain, the command's text and JSON, and the
    page.
- The full suite passes: 2,715 tests, one skipped (a Volatility Lab
  WebGL test offscreen). `ruff check .` is clean.
- **Real filings** (the SEC's submissions for JPM, MSFT and AAPL, read in
  a browser): their 8-K items, acceptance times and prospectus counts.
- **Rendering:** at 1920 and 1280 px, for MSFT and for a three-company
  watchlist, on a seeded scratch store.

## D149 — News (S5 + N): Massive's news per ticker, stored, on a page, a command and EVT (2026-12-03)

S5 + N of [docs/godel-priority-4-plan.md](docs/godel-priority-4-plan.md)
(D144, decision 5). Godel's N is "real-time and historical news". Quant
Hub stores Massive's news for the names asked and the daily run's held
names, and reads it from the store on the News page (Ctrl+K N, CN, NH),
from `python -m quant_hub.news`, and on EVT as a News category. The
design was approved as proposed (review points A–G in `data/news.py`).

**Found while designing** (Massive's documentation, and one call for each
of MSFT, AAPL and KO through the app's client, counts only):
- **The endpoint:** `/v2/reference/news` is on the free plan: hourly, two
  years back, 1,000 articles a page.
- **Volume:** 15.4 articles a day for MSFT, 7.4 for AAPL, 1.5 for KO.
- **It's commentary and press releases, not a wire:** The Motley Fool
  wrote 63–82% of the articles, Zacks most of the rest, GlobeNewswire the
  press releases. No Reuters, AP or Bloomberg.
- **A tag is broad:** a median of 4 to 6 tickers an article.
  - **Listed first** is the signal for "about it": titles name the
    company in 50–65% of first-listed articles against 5–7% of the rest.
  - **The alternatives measured worse:** "3 tickers or fewer" (37–48%),
    and Massive's non-neutral label (19–29%).

**Decided (as proposed):**
- **A, what's stored:** each article once by Massive's id, its tickers in
  Massive's order, and each ticker's label and reasoning; not its images.
  Schema v21 (`news_articles`, `news_tickers`, `news_fetches`).
  Articles never go into the repository.
- **B, about it:** Massive lists the ticker first; "Mentions it" shows
  every tagged article.
- **C, fetching:** a page of 1,000 a step, 12.5 s apart. 90 days on a
  first fetch; "Fetch 2 years" for the plan's reach; later, from the
  newest stored less a day, kept by id.
- **D, the daily run:** `python -m quant_hub.snapshot` fetches the held
  names' news after the snapshot, before the backup. A failure is a note,
  not a problem. `--no-news` skips it.
- **E, the page:** tickers or the Markets watchlist; the window, about or
  mentions, publishers, words and the last day; the table with Massive's
  label tinted; a reader with Massive's reasoning, headed "Massive's
  sentiment, not a voice"; no chart of labels.
- **F, EVT:** a News category, about the company only, unticked by
  default. `timeline --news` includes it, and EVT's Fetch refreshes each
  company's news.
- **G, the read command:** `python -m quant_hub.news MSFT AAPL
  [--watchlist | --held] [--days 7] [--mentions] [--search WORDS]
  [--json]`.

**As built:**
- **Real fetches** (a scratch store, counts only):
  - MSFT's 90 days came in two pages (1,202 articles, 167 about it);
  - KO's 90 days in one page (277); its older part, "Fetch 2 years", in
    one more (793), back to 2024-12-04;
  - 25 s for the three pages. A second fetch asked only from the newest
    less a day.
- **Storage is 3.2 KB an article.**
  - **The first build** took 10.2 MB for those 1,479 articles: Massive's
    64-character ids repeated in every ticker row and index, and ~1 KB
    rows overflowing `WITHOUT ROWID` pages.
  - **An integer article key in ordinary tables** took 4.7 MB.
  - **MSFT's two years** would be about 35 MB.
- **Massive's "Not Specified" author** is shown as none.
- **Words match at a word's start:** "AI" doesn't find "said".
- **The table's sessions are short,** whole on hover. The publisher column
  is capped.

**Checks:**
- **Tests:** 15 new tests (`tests/test_news.py`), all on synthetic
  articles:
  - Massive's documented reply shape;
  - "about it" and the filters;
  - the store and the v20 → v21 step;
  - the fetch plan and the daily run;
  - EVT's News rows;
  - the command and the page.

  The schema tests reach v21. The nine tests that migrate an older file
  now expect `SCHEMA_VERSION`, not a pinned 20, so the next schema step
  doesn't break them.
- **The full suite** passes: 2,731 tests. `ruff check .` is clean.
- **Rendering:** at 1920 and 1280 px, on the scratch store of real news
  (MSFT, and a watchlist of MSFT and KO).

## D150 — A user guide, planned: what each page needs, where to fetch it, and how to read it (2026-12-03)

**Approved, every decision as proposed:**
[docs/guide-plan.md](docs/guide-plan.md). Planning only: no code changes.

**Found:**
- **Quant Hub's documents are written for developers and agents.** The
  README says in a paragraph what each of the 32 pages is; ARCHITECTURE.md,
  AGENTS.md and this log say how the code fits, how to change it and why.
  None says, page by page, what a page needs before it shows anything,
  which button on which page fetches it, or how to read it.
- **Pages lean on each other, unsaid.** After "Fetch holdings" the Heatmap
  stays empty until Fetch latest on the Movers page has stored a session.
  The Earnings matrix's multiples, the Ratio page and Description's β read
  daily bars synced on the Regression page. The Desk, What-if and the
  Hedge Lab read the book the Portfolio page stores.

**Decided:**
- **A user guide in the repository,** under `docs/guide/`, in Markdown,
  changed in the same pull request as the code it describes:
  - a start page, with every Ctrl+K code;
  - `first-run.md`: the settings, then the first fetches in order;
  - `data.md`: one row per kind of stored data, with its source, setting,
    button, page and readers;
  - the page entries by area (markets, companies, the book, the labs),
    each in five parts: For, Needs, Using it, Reading it, Shows nothing?
- **The math and the reasons stay where they are** (the docstrings, this
  log); the guide links to them. The README stays the front door, and its
  page paragraphs become links at G5.
- **Kept true:**
  - `tests/test_guide.py` fails when a page the app registers has no
    entry, a Ctrl+K code isn't listed, or a link doesn't resolve;
  - AGENTS.md gains the rule that a change to what a page needs, or to
    what it says when empty, updates its entry in the same pull request;
  - the "Shows nothing?" lines are recorded from each page opened against
    an empty scratch store, never a user's.
- **No new screenshots:** they go stale, and one of a real store can show
  a user's holdings (hard rule 6).
- **The order,** one pull request each: G1 (start, first run, what feeds
  what, the test), G2 (markets), G3 (companies), G4 (the book and the
  labs), G5 (each empty page names the page and button that fills it).

**What it rules out:**
- in-app help for now (a later decision, once the guide exists);
- a documentation site or generator (no new dependencies);
- an extension's pages, which its own repository documents.

## D151 — The Heatmap without a session, and read again on every show (2026-12-03)

**Found** (reported in use): "Fetch holdings" finished, and the Heatmap
stayed empty, twice.
- **No session stored.** The view asked for a stored session before
  anything else and refused without one: "no sessions stored: press Fetch
  latest", naming a button on another page. The holdings it had just
  fetched were never drawn.
- **After Fetch latest on the Movers page, still empty.** The page read the
  store only the first time it was shown in a run, against `base.py`'s
  "refresh on show". Coming back kept the empty state from before.

**Decided:**
- **With no session stored, the map is the holdings alone.**
  `HeatmapService.view` returns `day` None and:
  - the weights as filed (`drifted_weights` with no closes keeps every
    filed share, so the math is unchanged);
  - the sectors;
  - no closes, changes or market caps.

  Its note, `NO_SESSION`, says to press Fetch latest on the Movers page. A
  session asked for by date must still be stored.
- **The page:**
  - the header says "no session stored";
  - the tiles take the "no value" fill;
  - "Open Movers" shows in the Holdings card until a session is stored;
  - sized by market cap with no session, the map says caps need one.
- **The page reads every time it's shown.** That's 0.17 s for the S&P
  500's 475 stocks on a real store, off the GUI thread and guarded by its
  token. The map on screen stays until the new read lands.

**What it rules out:**
- **A second Fetch latest on the Heatmap.** The Movers page owns the
  sessions; the link goes there.

**Not handled:** with the Movers page and the Heatmap shown side by side,
a session fetched on Movers shows on the Heatmap's next show, not at once.
Movers, News and Description keep the same read-once guard; G5 of the
user guide (D150) reviews each page's empty state.

**Checks:**
- **Tests:**
  - `tests/test_heatmap.py`: the holdings alone with no session (filed
    weights, sectors, no prices, the note), the watchlist, the Dow still
    refused, a session asked by date still refused, and a stored session
    taking over.
  - `tests/test_gui_smoke.py`: the gray map, the header, the note, Open
    Movers going to Movers, then a session stored while away showing on
    return. With the old read-once guard back, it times out.
- **Rendering:** at 1920 and 1280 px, on a scratch copy of a real store,
  with its sessions hidden and then restored: 475 gray tiles, then the
  colored map.
- **The full suite** passes: 2,731 tests, 2 skipped. `ruff check .` is clean.

## D152 — A roadmap in the open: one page, kept with the work (2026-12-03)

**Found:**
- **What comes next for Quant Hub had no public home.** It was spread
  over four plans under `docs/` and a two-item list at the end of the
  README. Nothing said which plan was next, or what waited on what.
- **Its old roadmap, in the maintainer's private notes, had stopped at
  D126.** It ran to 800 lines, mostly the history this log and git already
  keep, so a reader couldn't find the next step in it.

**Decided:**
- **`ROADMAP.md` at the root,** one page: the aim, where it stands, the
  next milestones in order, what waits on something, what's later and not
  yet ordered, and what isn't planned.
- **Done work leaves it.** This log and each plan's status line keep the
  record, so the roadmap never grows into a history.
- **Kept with the work:** a pull request that finishes or plans a
  milestone updates it in the same pull request (AGENTS.md, CLAUDE.md).
  The README's Status points to it.
- **`tests/test_roadmap.py`** fails when a plan under `docs/` isn't linked
  from it, a link in it doesn't resolve, or the README, AGENTS.md or
  CLAUDE.md stops pointing to it.
- **The order it records:** the user guide (D150) first, now that
  D151's Heatmap fix has landed; the rest of Godel's priority 4 (D144)
  beside it, since G1 to G4 change no code; then the rest of priority
  3's market tranche (D137).

**What it rules out:**
- a dated log in the roadmap: that's this file;
- each milestone's detail in the roadmap: that's its plan;
- a second roadmap that must change in step with this one.

## D153 — The heatmap's lines filed without a CUSIP go by their ISIN (2026-12-03)

**Found** on a real store, after D151: one tile, "CUSIP 000000000", 2.7%
of SPY, under Materials.
- **N-PORT gives a security with no CUSIP the placeholder `000000000`.**
  - SPY's report of 2026-09-30 does it for 29 companies domiciled outside
    the US: Linde, Eaton, Accenture, Medtronic, Chubb and others.
  - The Select Sector funds' reports do the same for those companies.
  - Every such line has a valid ISIN.
- **`constituents` summed the lines that share a CUSIP.** That was meant
  for one stock filed twice. So the 29 became one tile, and the companies
  were missing from the map: 475 tiles for 503 lines.
- **`sector_map` did the same:** the merged placeholder took the sector
  where it weighed most, Materials (Linde, in XLB).
- **OpenFIGI maps an ISIN** with `"idType": "ID_ISIN"` and `exchCode` "US".
  Each of eight tried gave its US ticker, and on the real store all 29
  mapped.
- **Separately, four CUSIPs stay unmapped:** OpenFIGI has no entry for
  them ("No identifier found"). They're companies delisted since the
  report, which the next N-PORT drops.

**Decided:**
- **A line's identifier** (`data/heatmap.py`'s `line_id`):
  - its CUSIP, when that's nine letters and digits, not all zeros;
  - otherwise its ISIN, when that's valid;
  - a line with neither is left out.
- **Everything keyed by CUSIP is keyed by the identifier:** the
  constituents, the sectors, the ticker map, and the tile ("ISIN …" while
  unmapped).
- **A sector fund's line is recorded under its identifier and its ISIN,**
  so a stock one filing names by CUSIP and another by ISIN alone still
  meets its sector.
- **OpenFIGI:** `map_cusips` becomes `map_ids`. A valid ISIN goes as
  `ID_ISIN`, and anything else as `ID_CUSIP`.
- **The map keeps ISINs in `cusip_tickers`,** whose column keeps its name.
  Twelve characters never meet nine, and only the heatmap reads the table,
  so there's no schema step.
- **On a store fetched before D153,** the 29 show as gray "ISIN …" tiles in
  their sectors until the next "Fetch holdings" maps them. That's three
  OpenFIGI requests, about 7 s, and the note asks for it.

**What it rules out:**
- renaming the table's column, which would be a schema step for a name;
- guessing a ticker from a name for a line with neither identifier.

**Extensions:** `Constituent.cusip`, `Tile.cusip` and `FigiMatch.cusip`
are now `ident`, and `OpenFigiClient.map_cusips` is `map_ids`. A fund
`Holding` keeps its `cusip`.

**Checks:**
- **Tests:** 4 new in `tests/test_heatmap.py`:
  - the identifier rule;
  - the sectors, by CUSIP or ISIN;
  - OpenFIGI's ISIN jobs;
  - the service end to end: tiles keyed by ISIN, mapped, then drawn
    apart in their own sectors.

  The messages' tests now say "identifiers" and "stocks".
- **On real data:** a scratch copy of a store with SPY's and the sector
  funds' reports, mapped through OpenFIGI:
  - 503 tiles, 29 of them by ISIN, all mapped;
  - none unclassified;
  - 4 unmapped, the delisted companies.

  The copy was deleted after.
- **The full suite** passes: 2,736 tests, 1 skipped. `ruff check .` is clean.

## D154 — The user guide's start: the pages, the first run, and what feeds what (G1) (2026-12-04)

**Built:** G1 of the user guide (D150, [docs/guide-plan.md](docs/guide-plan.md)):
- [docs/guide/README.md](docs/guide/README.md): what each guide file
  holds, the 32 pages by area, a line each, and every Ctrl+K code;
- [docs/guide/first-run.md](docs/guide/first-run.md): the settings, then
  thirteen fetches in order, each timed, then the book, the pages that
  need nothing, and what can wait;
- [docs/guide/data.md](docs/guide/data.md): what feeds what, 23 rows, and
  the Data page;
- `tests/test_guide.py`, the AGENTS.md rule, and links from the README,
  CLAUDE.md and ROADMAP.md.

No code changes.

**Found** (each row read from the page's constructor in `_sections`, then
its services and their stores):
- **23 kinds of data feed the 32 pages,** from eight providers (Massive,
  IBKR, CSV files, Ken French, FRED, Shiller, the SEC and OpenFIGI), your
  broker's two exports, and what Quant Hub makes itself.
- **The three dependencies D150 named, checked:**
  - **The Heatmap,** as D150 and D151 say. It needs a session on or before
    the fund's report date only to move the weights, so a Backfill can stop
    once it's past that date.
  - **The Earnings matrix's multiples, Ratio, Overlay and Description's β**
    read stored daily bars from any source, not only Regression's Sync.
    Description's β needs SPY's bars too. Ratio and Overlay also read the
    outside series that are levels.
  - **What-if and the Hedge Lab** read the book as Portfolio analyses it.
    **The Desk doesn't:** its book is the newest positions export rolled
    forward by Trades' history, and a snapshot read From IBKR doesn't
    count.
- **The Simulator reads nothing stored,** and no lab stores its synthetic
  worlds (D23's "persistence is for acquired observations only").
- **The Data page lists outside series, fund holdings, chains and bars,**
  not every US stock's day, the companies' data or the news.
- **Timings,** on an empty scratch store with Massive's and the SEC's free
  access: French 1.5 s; the economy data 51 s; Movers' Fetch latest
  3 min 32 s; the Heatmap's Fetch holdings 2 min 19 s, with 503 tickers
  mapped; Regression's Sync of three symbols 1 min 40 s; each company
  fetch 0.4 to 27 s. FRED wasn't measured, for want of a key, and IBKR
  wasn't connected. Movers' Backfill is estimated from Massive's
  spacing: some 1¾ hours for two years, nine minutes back to SPY's
  report date.
- **Two texts are out of date,** left for their own change:
  - the settings template and `config.py` say the SEC identity is needed
    "only for the Valuation page's company data"; ten pages fetch with it;
  - the README's Free data table names three of FRED's eight series.
- **Massive serves more than D140's two years** of dividends and short
  interest: on this run, MSFT's dividends from 2004 (91) and its short
  interest from 2017-12-29 (214 reports). The store keeps them all;
  `covers_from` still counts two years back from each fetch. Whether to
  widen that is the maintainer's call; the guide states what was
  served.
- **A Massive sync stores both price bases,** so Regression's Sync gives
  the Earnings matrix its closes as quoted.

**Decided:**
- **`data.md` is a table, then a section per row.** The table gives each
  kind's setting, buttons and readers; each section its provider, the
  terms where they limit use, its reach and how it stays fresh.
- **A page is named in "Read by" as the app names it,** with a note in
  brackets for what it reads, so a test can parse the column.
- **Synthetic worlds are a row,** though they're never stored: they're
  what the Simulator, and each lab's synthetic source, read.
- **The start page doesn't link to `pages/` yet.** The entries come with
  G2 to G4; a link before then wouldn't resolve.
- **`tests/test_guide.py`** fails when:
  - a page the app registers isn't in data.md's "Read by", or a name
    there isn't a page;
  - a page isn't on the start page;
  - a Ctrl+K code isn't listed with its page;
  - a relative link in the guide, or its #anchor, doesn't resolve;
  - the README stops linking the guide.

  The parsers have tests of their own, and each check was seen to fail
  on a gap made on purpose.
- **The rule** (AGENTS.md, CLAUDE.md): a change to what a page needs, or
  to what it says when empty, updates the guide in the same pull request.

**What it rules out:**
- timing a fetch on a user's store;
- a guide entry per page before its area's milestone.

**Checks:**
- **`tests/test_guide.py`:** 10 tests. Each check was seen to fail on a
  gap made on purpose (a page dropped from its row, a misspelt name, a
  code removed, a page renamed, an anchor and a link broken), then the
  file was restored.
- **The timings:** on an empty scratch store in a temporary folder,
  through the same service calls as the buttons; the store was deleted
  after.
- **The full suite** passes: 2,751 tests. `ruff check .` is clean.

## D155 — The user guide's markets and prices (G2), the commands, and four amendments to the plan (2026-12-04)

**Built:** G2 of the user guide (D150, [docs/guide-plan.md](docs/guide-plan.md)):
- [docs/guide/pages/markets.md](docs/guide/pages/markets.md): Markets,
  Movers, the Heatmap, Prices, Return histogram, Overlay, Regression and
  Ratio, each in the five parts, and the price bases they share;
- [docs/guide/commands.md](docs/guide/commands.md): the nine command
  lines, what each does and prints, every flag, and an example;
- the README's "Price bases", "Importing data" and "Free data" moved into
  the guide, each leaving its heading, a line and a link;
- `tests/test_guide.py` checks the written areas and the commands.

No code changes.

**The amendments, approved 2026-12-04** ("yes to all four"):
- **(a) The README's long sections move into the guide,** over G2 to G4,
  each with the milestone of its area. The plan's section 4 says which
  takes which; "Architecture", "Extending Quant Hub" and the code
  conventions stay, since they're for someone changing the code.
- **(b) `commands.md`,** with G2.
- **(c) G5 adds a test** that the guide quotes each page's empty-state
  text exactly: each page opened offscreen on an empty scratch store, its
  text matched against its "Shows nothing?", with dates, counts and
  symbols as placeholders.
- **(d) G4 splits** into G4a, the book (six pages), and G4b, the labs and
  Research (seven).

**Found:** each page was opened offscreen on an empty scratch store, then
again as each kind of data was added: daily bars on both bases and on
one, a 15-day series, one session and then two, a fund's holdings dated
before the sessions and after them, their tickers, and French's factors.
Settings without keys, then with fake ones, to see the notes that
depend on them. Each page's text was read from its widgets, not
screenshots. The stores were in a scratch folder outside the
repository, never `~/.quant_hub`.
- **Five messages are wrong or confusing, for G5:**
  - **Prices and Return histogram, empty,** say "Import a CSV of daily
    bars on the Dashboard, or connect IBKR and use “Sync 1Y history” on
    the Markets page." Neither names Massive, nor Regression's Sync, where
    the first run syncs.
  - **Regression's Sync with neither IBKR nor a Massive key:** the Source
    field is hidden and empty. Pressing Sync says "Synced from" in the
    header, and the card says `MSFT: "unknown data source ''; available:
    ['synthetic', 'file']"`. It should say Sync needs a Massive key or
    IBKR.
  - **Markets' Sync 1Y history from `synthetic`** says "SPY: 261 bars
    available … (synthetic)" and stores nothing (D23), while the Details
    still say "Nothing stored for SPY yet. Sync to fetch …".
  - **Movers without `[sec] identity`:** no row has a market cap, so the
    default minimum, $2B, drops every one. The table says "No rows pass
    the filters" over the session's notes; "Widen the market-cap range or
    the universe." shows only when there are none.
  - **The Heatmap sized by market cap with no caps,** as the watchlist
    always is: the map is blank with no empty state. Only the subtitle
    says "N without a market cap not drawn".
- **Also seen:** with IBKR off, Markets opens on `synthetic` quotes even
  with a Massive key (the default is `ibkr`, else the first source), and
  says so in each row's badge.
- **The plan's Heatmap example** quotes two messages that D151 and D153
  have since changed; the plan now points to the entry as built.
- **TRADING_CHAT.md pointed to the README's "Importing data"** for the
  positions and activity layouts. That section is the daily bars' CSV;
  the layouts are in "Portfolio" and "Your trades".

**Decided:**
- **An entry's heading is the page's name** as the app registers it, with
  its Ctrl+K codes on the line under it. The anchors stay short, and the
  test finds the entry by name.
- **The price bases are a section of `markets.md`,** before the entries:
  every page there has a Prices choice or two views that set it.
- **"Shows nothing?" quotes what was seen.** A message read in the code
  but not seen is marked *(from the code)*; the parts that change are in
  angle brackets.
- **"Reading it" names the decision and links the module.** Decisions
  before D127 aren't in this file, so those are cited by number, as the
  code cites them.
- **The moved README sections go beside what they describe:** "Price
  bases" to `markets.md`; "Importing data" to `data.md`'s daily bars, as
  "CSV files"; "Free data" into `data.md`'s rows, which already held most
  of it. The facts only the README had (the FRED credit line, the 32
  economy series, the citation and SHA-256 kept with each series) moved
  with it. The setup skill and TRADING_CHAT.md now point to where each
  thing is.
- **`commands.md` is read from each module's docstring and parser.** Its
  test asks each command's own `--help` for its subcommands and flags, so
  a flag added to the code and not to the page fails.
- **`tests/test_guide.py`** gains an `AREAS` map, the written areas only,
  which G3, G4a and G4b extend. For each, it fails when:
  - the start page's list for the area differs from the map, or names a
    page the app doesn't register;
  - a page has no entry, its five parts are missing or out of order, or
    its Needs links no row of `data.md`;
  - a page's Ctrl+K code isn't under its name.

  It also fails when a command line, a subcommand or a flag isn't in
  `commands.md`.

**What it rules out:**
- guessing an empty state, or finding one on a user's store;
- saying a section's content in the README and the guide both, once it's
  moved;
- fixing the five messages here: G5 changes the pages' text, with tests.

**Checks:**
- **`tests/test_guide.py`:** 16 tests. Each new check was seen to fail on
  a gap made on purpose (an entry renamed, a part renamed, a code removed,
  a Needs unlinked, an anchor broken, a flag and a subcommand unwritten, a
  page moved out of its area), then the file was restored.
- **The empty-store runs:** nine stages on one scratch store and eight on
  another, through `create_app(AppConfig(db_path=...))` with extensions
  off, offscreen; no fetch reached the network.
- **The full suite** passes: 2,757 tests. `ruff check .` is clean.

## D156 — The user guide's companies (G3), with Valuation's section and the SEC's ticker map (2026-12-04)

**Built:** G3 of the user guide (D150, [docs/guide-plan.md](docs/guide-plan.md)):
- [docs/guide/pages/companies.md](docs/guide/pages/companies.md):
  Description, Financials, the Earnings matrix, Filings, Dividends, Short
  interest, Insiders, Events, News and Valuation, each in the five parts;
- the README's "Valuation" moved into Valuation's entry (amendment a),
  leaving its heading, a line and a link;
- [docs/guide/data.md](docs/guide/data.md) gains a row, the SEC's ticker
  map;
- `tests/test_guide.py` checks the companies area.

No code changes.

**Found:** each page was opened offscreen on an empty scratch store, with
MSFT typed and **Show** pressed, then again as each kind of data was
added from the test suite's fixtures: the SEC's ticker map, a company's
facts, its profile and filing index, its daily bars, SPY's, dividends,
short interest, splits, an insider's Form 4, an article, and the Markets
watchlist. Then with fake keys, to see the notes that depend on them. A
second store held dividends and short interest with no bars. The fetch
buttons were pressed only without their settings, and sockets were
blocked, so nothing reached the network. Each page's text was read from
its widgets, not screenshots. The stores were in a scratch folder
outside the repository, never `~/.quant_hub`.
- **What the pages read and fetch with, checked in the code:**
  - **Description's β and the Earnings matrix's multiples** read stored
    daily bars from any source, as G1 found: the multiples the closes as
    quoted, β the adjusted closes of the ticker and SPY over two years.
  - **Financials, Filings and Description fetch with the SEC identity;**
    what's stored shows without it.
  - **Dividends, Short interest and News fetch with the Massive key.**
  - **Insiders has Fetch history** for the SEC's quarterly files: three
    years, or back to 2006.
  - **Events reads** the filing index, the insiders, the dividends, the
    splits, the short interest and the news.
- **The SEC's ticker map had no row in `data.md`.** Every company page
  but Dividends, Short interest and News finds a ticker through it, and
  any SEC fetch on those pages stores it. Until then, Show says the
  ticker "isn't in the stored SEC ticker map". It's now a row.
- **Six messages are wrong or confusing, for G5:**
  - **Description names buttons it doesn't have.** Its cards say
    "press Fetch from SEC" (the ticker map, the facts, the filing index)
    and "press Fetch from Massive" (dividends, short interest). Its own
    **Fetch all** does each.
  - **Insiders does the same:** "`<SYM>` isn't in the stored SEC ticker
    map: Fetch from SEC updates it" and "no SEC filing index stored for
    `<SYM>`: press Fetch from SEC". Its own **Fetch insiders** stores
    both.
  - **Events' splits note** says "Movers' Fetch stores every US stock's
    splits". The button is **Fetch latest**.
  - **Valuation's Price from opens on `synthetic`** while IBKR is off,
    even with a Massive key (the default is `ibkr`, else the first
    source). **Get price** then gives a made-up quote and uses it for the
    margin of safety, saying "Priced from synthetic (quote · synthetic).".
    It's D155's Markets default again.
  - **Financials keeps the last company's subtitle after a failed
    lookup:** "Couldn't show the statements" for AAPL sits under a card
    that still names MSFT.
  - **Small wording:** Events says "the Markets watchlist is empty", News
    "the Markets watchlist has no tickers"; Insiders says "1 insider
    filings" for one.
- **Still open from D154:** the Dividends and Short interest pages'
  reading notes say Massive's free plan serves two years. It served more.
  The entries say what was served and how the page counts it.

**Decided:**
- **The entries follow G2's:** the page's name as the heading, its Ctrl+K
  codes under it, then the five parts. "Reading it" names the decision
  and links the module; Valuation's decisions are before D127, so they're
  cited by number.
- **Valuation's README section is its entry,** split into the five parts.
  The `[sec] identity` snippet moved with it, under Needs.
- **The area's intro says what the ten share:** Show reads the store, a
  fetch button fetches first, the two settings, the ticker map, and that
  prices come from Regression's Sync. Each entry then says only its own.
- **A message that names another page's button is quoted as shown,** and
  the entry says which button on the page does it. G5 changes the text.
- **The ticker map is a row of `data.md`,** with its own section under
  Companies: it's stored data a page needs before it shows anything.

**What it rules out:**
- guessing an empty state, or finding one on a user's store;
- saying Valuation's controls in the README and the guide both;
- fixing the six messages here: G5 changes the pages' text, with tests.

**Checks:**
- **`tests/test_guide.py`:** 16 tests. The companies area was seen to
  fail on a gap made on purpose (an entry renamed, a code removed), then
  the file was restored.
- **The empty-store runs:** fourteen stages on one scratch store and two
  on another, through `create_app(AppConfig(db_path=...))` with
  extensions off, offscreen; no fetch reached the network.
- **The full suite** passes: 2,757 tests. `ruff check .` is clean.

## D157 — The user guide's book (G4a), with the README's desk, trades, portfolio and export sections (2026-12-04)

**Built:** G4a of the user guide (D150, [docs/guide-plan.md](docs/guide-plan.md)):
- [docs/guide/pages/book.md](docs/guide/pages/book.md): the Dashboard,
  the Desk, Portfolio, Trades, What-if and the Hedge Lab, each in the five
  parts;
- the README's "The desk", "Your trades" and "Portfolio", with "Optional
  IBKR setup"'s "Your accounts", moved into their entries; "Exporting
  everything" moved to [data.md](docs/guide/data.md#exporting-everything)'s
  Data page, beside a new note on the store's copies. Each leaves its
  heading, a line and a link (amendment a);
- [data.md](docs/guide/data.md) gains a row, What-if's saved sets, and
  says the Desk reads French's for its regimes too;
- `tests/test_guide.py` checks the book area;
- TRADING_CHAT.md and the `/setup` routine point to the guide where they
  pointed to the moved sections.

No code changes.

**Found:** each page was opened offscreen on an empty scratch store, then
again as each kind of data was added from the test suite's made-up book:
a positions export, daily bars under `file`, Portfolio's Prices from set
to `file`, a transaction history, and French's factors. On each, every
button was pressed: Take a snapshot now, Resolve due claims, Record
decision (empty, malformed and well formed), Measure timing, Measure
returns, Compare, Build and add, Add to the comparison, and Run every
hedge on both books. A second store ran the first three stages with IBKR
on but never connected, a fresh clone's default, with From IBKR pressed.
Sockets were blocked, so nothing reached the network or a broker. Each
page's text was read from its widgets, not screenshots. The stores were in
a scratch folder outside the repository, never `~/.quant_hub`.
- **The Desk's book isn't Portfolio's,** as G1 found. It's the newest
  positions export rolled forward by the history
  (`ActivityService.current_holdings`), with no example: without an
  export, Take says "no positions export imported on Portfolio to start
  from". A From IBKR snapshot doesn't count. What-if and the Hedge Lab
  read Portfolio's book (`PortfolioBook`), with its saved settings, and
  the example portfolio when none is stored. The entries and the area's
  intro say so.
- **What a fresh clone shows depends on IBKR's setting.** On (the
  default) but not connected, Portfolio shows "No portfolio yet" and
  What-if "Today's book can't be read". Off, the sources are `synthetic`
  and `file`, and Portfolio opens on `synthetic`.
- **Seven messages, or behaviours, are wrong or confusing, for G5:**
  - **Portfolio prices your own holdings from `synthetic` while IBKR is
    off** (its default is `ibkr`, else the first source). After an
    import, every risk number for the book is made up, and only the
    replay's subtitle says "synthetic". What-if and the Hedge Lab's
    today's mix inherit it. It's D155's Markets default and D156's
    Valuation default again, on the user's own book.
  - **What-if reads the book once,** the first time it opens. An import
    on Portfolio, or a change to its settings, isn't seen until a
    restart, and nothing says so.
  - **Portfolio's empty state offers the example when it can't be
    priced:** "Import a positions CSV, or look at the example." while the
    example needs the same unconnected `ibkr`.
  - **Trades' As held says "No closes for: SPY." when SPY has closes,**
    only not adjusted ones: it reads the benchmark adjusted, with no
    fallback, so a CSV with only `close` hits it. Portfolio falls back to
    traded and says so.
  - **The Dashboard's empty state names only IBKR:** "connect IBKR and use
    “Sync 1Y history” on the Markets page". Massive and Regression's Sync
    work too (D155's Prices note again).
  - **The Hedge Lab's Also try holding says "sync it on Markets first"**
    (from the code): Markets' Sync fetches a year, traded; Regression's
    Sync fetches more, on both bases.
  - **Small wording:** the Desk's empty note says `python -m
    quant_hub.snapshot`, where the README and the guide say `py -3.12 -m`;
    "Decision #1 recorded …: 1 claims"; What-if's and the Hedge Lab's
    "… Import positions on the Portfolio page" has no closing period.
- **`data.md` had no row for What-if's saved sets,** which are stored.
  It has now.

**Decided:**
- **The entries follow G2's and G3's:** the page's name, its Ctrl+K line
  (these six have no codes, so "its name"), then the five parts. The
  decisions are before D127, so they're cited by number, with the module
  whose docstring holds the math linked.
- **The area's intro says what the six share:** where the book comes
  from, that there are two books, built two ways, and how Prices from
  works, its defaults and IBKR unconnected. Each entry then says only its
  own.
- **The moved sections are split into the five parts,** like Valuation's
  in D156. The files Portfolio and Trades read sit under their own bold
  heading inside Needs: they're what a user needs to have. The desk's
  terminal commands stay in [commands.md](docs/guide/commands.md#desk),
  linked, not repeated.
- **Exporting everything goes beside the store's copies:** the daily run's
  and the schema update's, which had no place in the guide. Restore's and
  export's flags stay in commands.md.
- **What-if's saved sets are a row of `data.md`:** stored data a page
  reads.

**What it rules out:**
- guessing an empty state, or finding one on a user's store or exports;
- saying the desk, the trades or the portfolio in the README and the
  guide both;
- fixing the seven here: G5 changes the pages' text, with tests.

**Checks:**
- **`tests/test_guide.py`:** 16 tests. The book area was seen to fail on
  gaps made on purpose (an entry renamed, a link broken), then the file
  was restored.
- **The empty-store runs:** seven stages on one scratch store and three on
  another, through `create_app(AppConfig(db_path=...))` with extensions
  off, offscreen; no fetch reached the network.
- **The full suite** passes: 2,757 tests. `ruff check .` is clean.

## D158 — The user guide's labs and Research (G4b): every page has its entry (2026-12-05)

**Built:** G4b of the user guide (D150, [docs/guide-plan.md](docs/guide-plan.md)):
- [docs/guide/pages/labs.md](docs/guide/pages/labs.md): the Simulator,
  the Options Lab, the GARCH, Volatility, Kalman and Markov Labs, and
  Research, each in the five parts;
- the README's "Research workspace" moved into the Research entry,
  leaving its heading, a line and a link (amendment a). Where your PDFs
  go, and that the store's copies don't take them, moved beside
  [data.md](docs/guide/data.md#research-runs-and-papers)'s row for
  research runs and papers. The section's "five foundational references
  seed the catalog" was out of date: the canon (D58) is the catalog now,
  256 papers, and the entry says so;
- `tests/test_guide.py` checks the labs area, and a new test that every
  page has an entry: 31 in an area, and the Data page in data.md;
- data.md says which part of the Volatility and Options Labs reads the
  chains; markets.md's price bases say the labs refuse a series stored
  traded only; the guide's start page and first-run.md link the new
  entries.

No code changes.

**Found:** each lab was opened offscreen on an empty scratch store, then
again with the test suite's made-up daily bars under `file`, then with a
synthetic option chain stored as an IBKR snapshot. Each button was
pressed on each source: Run simulation; Load, Surface, the Pricer, the
Strategy and Monte Carlo tabs; every lab's Synthetic and Market history
fits, with the Markov Lab's counts and worlds; the Volatility Lab's
Load, 3D and Market chain on each chain source; and Research's Run, Run
grid and its four tabs. A second store ran the same three stages with
IBKR on but never connected, the bars stored as IBKR's too (traded
only). Sockets were blocked, so nothing reached the network or a broker.
Text was read from the widgets; the Volatility Lab's 3D view was checked
from its state (a mesh built, no problem reported), not a screenshot.
The stores were in a scratch folder outside the repository, never
`~/.quant_hub`. Each lab fits itself the first time it's shown, in under
two seconds; the Markov Lab's Auto takes about four, and eight on its
two-regime world. Nothing needed a long wait.
- **The labs keep their mode.** A lab left on Market history, or the
  Volatility Lab left on Market chain, fits that again when next shown.
  A Volatility Lab left on Market chain, with no chain stored, reopens on
  "Fit failed: …" under "No fit yet". The intro and the entry say so.
- **Six messages, or behaviours, are wrong or confusing, for G5:**
  - **The Markov Lab says "BIC chose 2 regimes" when you chose them.**
    The note appears whenever the fit's count differs from the synthetic
    world's, including a count picked by hand.
  - **The GARCH, Kalman and Markov Labs and Research refuse a series
    stored traded only** on their default Adjusted: "SPY was imported
    with traded prices only: choose Traded, or import a file with an
    adj_close column". Prices, Return histogram, Regression and Ratio
    have the same choice, and use traded and say so ("adjusted prices not
    stored, so traded"). A CSV with only `close` meets it first. The
    message is clear; the difference between pages isn't. (The Options
    and Volatility Labs have no Prices choice, and use traded, D38.)
  - **Made-up prices by default, again.** The Volatility Lab's Compare
    with history opens on `synthetic` whatever is connected or keyed, so
    a real chain's variance premium is priced against made-up SPY bars
    until the source is changed; only "against SPY bars from synthetic"
    says so. The GARCH, Kalman and Markov Labs' Market history opens on
    `synthetic` whenever IBKR is off, even with a Massive key. It's
    D155's, D156's and D157's default again.
  - **The chain messages don't name IBKR:** "no saved SPY chain yet:
    fetch one from a live source first", and the Options Lab's "Fetch one
    in the Volatility Lab (Market chain mode) first". With IBKR off,
    `stored` is the only chain source, so there's no live source to pick.
  - **The Options Lab calls the chain's spot an edit.** After Surface,
    Flat σ keeps the chain's spot, and a loaded underlying turns EDITED,
    "edited by hand", though nothing was typed.
  - **Small wording:** Research's "Test P&L:2020-12-22" has no space
    after the colon; "1 stored day(s)", "PDF(s)" and "fit(s)".

**Decided:**
- **The entries follow G2's to G4a's:** the page's name, its Ctrl+K line
  (these seven have no codes, so "its name"), then the five parts.
  Decisions before D127 are cited by number, with the module whose
  docstring holds the math linked.
- **The area's intro says what the seven share:** a synthetic world
  first, then real history from a named source; each lab's default
  source; Prices on Adjusted; IBKR on but not connected; and that each
  lab keeps its mode. The field errors every lab can show are said once,
  there.
- **"Reading it" names the papers** by author and year, with the canon
  file that holds them (`quant_hub/data/canon/<strand>.json`): the papers
  whose `lives_in` names the lab's modules. Research's Timeline tab shows
  each one, with its question and its links.
- **The README's section is split into the five parts,** like the book's
  in D157. Its Python example moved whole, and was run again. Where the
  PDFs go moved to data.md, beside the row of what it describes, as
  "Exporting everything" did in D157.
- **Every page has an entry, and the test says so.** The Data page's is
  data.md's "The Data page", and the new test fails on a page in no area.

**What it rules out:**
- guessing an empty state, or finding one on a user's store;
- saying the research workspace in the README and the guide both;
- fixing the six here: G5 changes the pages' text, with tests.

**Checks:**
- **`tests/test_guide.py`:** 17 tests. The labs area was seen to fail on
  gaps made on purpose (an entry renamed, a link broken, a page left out
  of the areas), then the files were restored.
- **The empty-store runs:** three stages on each of two scratch stores,
  through `create_app(AppConfig(db_path=...))` with extensions off,
  offscreen; no fetch reached the network.
- **The full suite** passes: 2,758 tests. `ruff check .` is clean.

## D159 — The user guide's G5, designed: empty pages that name their fix, a test of their text, and the prices behind the numbers (2026-12-05)

**Approved, every decision as recommended** ("yes to all eight, as
recommended"; "Yes, as recommended"), with question 4 asked again and
settled (below):
[docs/guide-g5-design.md](docs/guide-g5-design.md).
Planning only: no code changes.

**Found** (the code on `d54b83d`, and all 32 pages opened offscreen on
empty scratch stores, three ways: IBKR off, IBKR on but unconnected, fake
keys; sockets blocked, never `~/.quant_hub`):
- **The 24 items D155 to D158 listed,** each in the code with its file
  and line: 14 are wording, 4 are behaviours that change no number, and 6
  change a number someone might act on.
- **Five pages open on made-up prices while IBKR is off.** A source list
  starts with `synthetic`, and Markets, Valuation, Portfolio (with What-if
  and the Hedge Lab), the GARCH, Kalman and Markov Labs' Market history,
  and the Volatility Lab's Compare with history fall back to the first.
  The Desk, Regression and Trades don't: they use Massive, else IBKR, else
  `file`.
- **Nine smaller things,** among them the labs' bare "not connected to
  IBKR", French's and FRED's hints naming only Ctrl+K, and the Data page
  having no "Shows nothing?".
- **Messages written in a service name one page's button,** shown on
  pages without it: "press Fetch from SEC" on Description and Insiders.
- **The quote test's prototype,** on today's code: 3 s to build the app,
  16 to 17 s to open the 32 pages. With IBKR off, 38 texts aren't quoted:
  22 explanations and 16 messages. IBKR on adds two.

**Decided:**
- **Three pull requests, in order, each with its own decision:**
  - **G5a:** the quote test, the guide caught up so it passes on today's
    text, and the README's page paragraphs as links;
  - **G5b:** every empty page names its fix: the wording items, four
    small behaviours and the smaller finds;
  - **G5c:** the behaviours that change numbers.
- **The quote test** opens each page offscreen and reads its empty
  states, its header's status and its notes. It searches the page's
  "Shows nothing?" for each message, with dates, times, numbers, tickers
  and source names allowed as placeholders. It runs with IBKR off and with
  IBKR on but unconnected, in the default suite.
- **Explanations aren't messages:** a note that explains how to read a
  page is marked `Note(reading=True)` in the code, and the test skips it.
- **One default for Prices from:** Massive when keyed, else IBKR when on,
  else `file`, on every page. A page pricing your own data from
  `synthetic` says the prices are made up. Markets with neither key nor
  IBKR opens on `file`.
- **Portfolio's saved `synthetic` is reset once** to that default
  (question 4, below). A `synthetic` picked after the reset is kept, with
  the warning. Other pages keep a saved choice.
- **A series stored traded only, with Prices on Adjusted:** the GARCH,
  Kalman and Markov Labs use traded and say so, as Prices and Regression
  do. Research keeps refusing: its P&L would miss every dividend.
- **Trades' As held reads SPY** adjusted, else traded, and says which.
- **What-if reads the book again** when the import or Portfolio's
  settings change, and marks a comparison made before as out of date.
- **Dividends and short interest count from what Massive served**
  (D154's open question): from the earliest record, or two years back,
  whichever is earlier. The notes say so.
- **A service's "not stored" message** keeps what's missing apart from
  its fix, so each page names its own button.

**What it rules out:**
- quoting messages seen only with data in the test: review and the
  AGENTS.md rule keep them, as the plan says;
- changing the broker's "not connected" message: the commands show it
  too, and have no button.

**Question 4, settled:** Portfolio's saved `synthetic` is reset once to
the default, by G5c, with the warning when someone picks `synthetic` on
purpose afterwards. The approval came in two chats that differed on this
answer alone:
- kept, with the warning (the design's recommendation);
- reset once.

Asked again on 2026-12-05, the maintainer chose to reset once: the
saved `synthetic` was written automatically whenever Portfolio opened
with IBKR off, so it was rarely a choice.

**Checks:** `tests/test_guide.py`, `tests/test_roadmap.py` and
`tests/test_public_hygiene.py` pass. `ruff check .` is clean.

## D160 — The user guide's G5a: a test that the guide quotes each empty page, and the README's pages as links (2026-12-05)

**Built:** G5a, the first of G5's three pull requests (D159,
[docs/guide-g5-design.md](docs/guide-g5-design.md) section 9). No text a
page shows has changed.
- **The quote test,** `tests/test_guide_empty_states.py`, in the default
  suite (D159's answer 6). It builds the app on an empty scratch store,
  opens each of the 32 pages and waits until every job the page submitted
  has called back. Then it reads what's visible: each empty state's title
  and body, the header's status and each note. Each message must be
  found in the page's "Shows nothing?", split at " · ". Dates, times,
  numbers, tickers and source names may be `<…>` placeholders there;
  nothing else is loose. It runs twice: IBKR off, and IBKR on but never
  connected. Sockets are blocked, and the settings file is a scratch one.
- **`Note(reading=True)`** (`gui/components.py`, answer 5) marks a note
  that explains how to read the page, rather than reports what's
  missing. It changes nothing on screen, and the test skips it. It's set
  on the 22 notes the design lists. A new note counts as a message unless
  its author marks it.
- **The guide caught up:** the 18 messages it didn't quote (16 with IBKR
  off, two more with it on), among them the labs' first-fit headers, and
  a "Shows nothing?" for the Data page in data.md. What-if's two quotes
  that ended in "…" are written out.
- **The README's page paragraphs** became a line and a link each, 32
  pages by area. It had no line for Markets, Regression, Ratio or the
  Dashboard. `tests/test_guide.py` checks that the README links every
  page's entry, and that its links resolve.
- **AGENTS.md's guide rule** names the new test and the flag.

**Found:**
- **The design's count held** on `main` at `36f90fc`: with IBKR off, 38
  texts weren't quoted, 22 explanations and 16 messages; IBKR on added
  two.
- **Six of the 22 explanations show a result later,** after a button:
  Regression's Sync note, the Desk's decision note, Trades' timing and As
  held notes, and Events' and News' notes of what's missing. The flag
  marks the note, not its text. The test never meets those results,
  since it reads each page only as it opens, so they stay with review,
  like every message seen after a button.
- **How long it takes:** about 15 s a setting (3 s to build the app, 12 s
  to open the pages, the Markov Lab's first fit the longest), some 30 s
  in all.

**Decided:**
- **When a page has settled:** every `TaskRunner.submit` is counted until
  its callback runs, as G4b's probe counted. The test counts at the
  class, so a job submitted while the window is built counts too. A page
  is read once no job is in flight and nothing has happened for 0.2 s,
  longer than a page's 150 ms debounce.
- **"…" stands for nothing.** The design's prototype let an ellipsis in
  the guide stand for a variable part; the test doesn't, as section 8
  says: a quote is the whole message.
- **A "Shows nothing?" part ends at the next heading,** of any level. The
  Data page's then ends before its subsections, the store's copies and
  exporting.
- **The README's areas lead with the book,** as its list did. The guide's
  start page has the same pages in its own order.

**What it rules out:**
- changing any page's text here: G5b does, with its quote in the guide,
  and from now on the test makes the two agree;
- quoting in the test what a page says only with data or after a button
  (D159).

**Checks:**
- **The quote test** failed on gaps made on purpose: a quote changed
  (the GARCH Lab's header) and an explanation unmarked (Movers'). It
  passed once they were restored. The README check failed on a link
  taken out and on an anchor that doesn't resolve.
- **The full suite** passes, and `ruff check .` is clean.

## D161 — The user guide's G5b: every empty page names its fix (2026-12-05)

**Built:** G5b, the second of G5's three pull requests (D159,
[docs/guide-g5-design.md](docs/guide-g5-design.md) section 9): items 1 to
8, 10, 11, 16 to 19 and 22 to 24 of section 2, and (b) to (e) and (g) of
section 3. One commit each, with the page's text, the guide's quote and
a test together. No number a page shows has changed.
- **Wording:** each empty page, and each message the design listed,
  names the page and button that fill it. Prices, Return histogram, the
  Dashboard and the Hedge Lab send you to Regression's Sync; Movers and
  the Heatmap say when no stock has a market cap; Events names Movers'
  Fetch latest; a missing chain names the Volatility Lab's Market chain
  with `ibkr`; the Desk says `py -3.12 -m quant_hub.snapshot`, and its
  two messages with no fix now have one; the Data page's empty header
  says where to start; counts say one or many.
- **Messages a service shares (section 7):**
  - `services/not_stored.py`'s `NotStoredError(ValueError)` keeps what
    isn't stored apart from its fix. `str()` reads as before, so
    Financials, Filings, Dividends and Short interest don't change.
    Description says "press Fetch all", and Insiders "press Fetch
    insiders".
  - `connect_hint` in `gui/pages/base.py` adds "press Connect IBKR (top
    right), or pick another source" to a not-connected error, on the
    GARCH, Kalman, Markov, Volatility and Options Labs and Research. The
    broker's message stays as it is, for the commands.
  - French's and FRED's hints name the Data page's button beside Ctrl+K.
- **The four behaviours (section 6):**
  - Regression's Sync is off with no source, and a note says what turns
    it on;
  - Markets' Sync 1Y history is off while the source is `synthetic`;
  - a failed lookup on Financials clears the card's subtitle;
  - the Options Lab's EDITED means typed.

**Decided, where the design left room or was wrong:**
- **The Dashboard keeps "the Market data card's menu".** The design said
  "this card's menu", but the message sits in the Market explorer card.
- **Massive first, five times:** item 1 gave "(Massive or IBKR)" as
  Overlay's text, which said "(IBKR or Massive)". Overlay, Ratio and
  Regression now put Massive first too, so all five read the same.
- **The ticker map's other way round** ("or use the CIK") is kept by
  `NotStoredError`'s `alternative`, so Insiders says "press Fetch
  insiders, or use the CIK".
- **Description's fix is set in `services/description.py`,** whose only
  caller is that page: its parts reach the page as text.
- **Portfolio's From IBKR** says "or import a positions CSV", its own
  other way round, not "pick another source". "TWS being open isn't
  enough" moved to the guide.
- **The Heatmap on the watchlist** says "Or size by Equal.": the
  watchlist has no weights. Its "the Markets watchlist is empty" gains
  the fix too, with News', in Events' words.
- **(d) covers French and FRED,** as the design says. Shiller's import and
  the economy data keep their Ctrl+K hints.
- **The Options Lab records where Spot came from:** loaded, the chain's,
  or typed. The design had Flat σ clear EDITED too; it doesn't, since
  Flat σ replaces no value, and a Spot typed before it is still typed.
- **(f), Trades' "No closes for: SPY.", stays for G5c,** with B2, as
  section 3 says; section 9's "(b) to (h)" took it in by range. (h) was
  G5a's, and needed nothing here.

**Checks:**
- **Each message after a button** has a unit or smoke test of its new
  text, but three plurals: the Volatility Lab's stored days, Research's
  "fits did not converge" and its PDF import. They need stored chains or
  a Research run, so review checks them, as D160 left such messages.
- **The quote test** passes with both settings, IBKR off now meeting
  Regression's new note.
- **The full suite** passes (2,779 tests), and `ruff check .` is clean.
  It caught the one slip: Regression's new note was shown before it had
  a parent, so for a moment it was a window of its own.
- **Also seen, not changed:** Movers' table subtitle says "1 rows".

## D162 — The user guide's G5c: the prices behind the numbers, and the guide done (2026-12-05)

**Built:** G5c, the last of G5's three pull requests (D159,
[docs/guide-g5-design.md](docs/guide-g5-design.md) sections 5 and 9): B1
to B5, with item 14 and (f). One commit each, with its tests and the
guide's quotes. These change numbers, so each B's says which, and from
what source.
- **B1, one default for "Prices from":** `MarketService.default_source()`
  is Massive when keyed, else IBKR when on, else `file`, read from the
  sources the service holds. Markets, Valuation, Portfolio (and so
  What-if and the Hedge Lab), the GARCH, Kalman and Markov Labs' Market
  history and the Volatility Lab's Compare with history open on it. The
  Desk, Regression, Trades and the `snapshot` and `trades` commands use
  it too, in place of `services/desk.py`'s `default_source`. With
  neither key nor IBKR, Markets opens on `file`, every row saying
  imported files have no live quotes (D159's answer 2).
  - **A saved choice is kept, but Portfolio's `synthetic` is reset
    once** (answer 4). A saved `synthetic` without the mark
    `source_since_d162` reads as no choice. The page saves the mark with
    its next save, and `portfolio_settings` reads the same way, so
    What-if and the Hedge Lab agree before then. A `synthetic` picked
    after is kept.
  - **Your own data priced from `synthetic` says so:** "Priced from
    synthetic: made-up prices, not your holdings'. Pick massive, ibkr or
    file in Prices from.", naming only the sources you have. On
    Portfolio with an import, What-if's and the Hedge Lab's book,
    Valuation's Get price and a market chain's variance premium. The
    example portfolio isn't warned.
  - **Item 14:** with nothing imported and no prices for the example,
    Portfolio says "Import a positions CSV. The example can't be priced
    from `<source>`: pick synthetic in Prices from to see it on made-up
    prices.", rather than offering it.
- **B2, Trades' As held:** SPY is read adjusted, else traded (D38).
  Stored with traded closes only, it now has its line, which trails its
  total return by its dividends, and the note says "SPY on traded
  closes, so its dividends show as drops." Portfolio's As held, the same
  report, says it in its subtitle. (f): "No closes from `<source>` for:
  `<SYM>`. Sync them on the Regression page."
- **B3, a traded-only series on Adjusted** (answer 3, option (c)): the
  GARCH, Kalman and Markov Labs fit it on traded closes and say
  "adjusted prices not stored, so traded", as Prices and Regression do.
  Research keeps refusing: a held leg's P&L would miss every dividend.
  The reasoning, with its sizes, is in `gui/pages/base.py`'s
  `lab_history`.
- **B4, What-if reads the book again:** on each show, a check on the
  worker of the newest import and Portfolio's settings
  (`PortfolioBook.fingerprint`). When either has changed, the book is
  read again, and a comparison made before says "Today's book has
  changed since: press Compare again." Nothing is recomputed unasked.
- **B5, dividends and short interest** (answer 7): a fetch covers from
  its earliest record, or two years back, whichever is earlier. A store
  fetched before reads the same way, from its records, with no fetch
  again and no schema step. The notes say the history starts at the
  earliest record Massive served.

**Decided, where the design left room or was wrong:**
- **The rule reads names, not settings.** Core registers `massive` only
  with a key and `ibkr` only when on, so the two agree, and the default
  can't name a source that isn't there. A service built without `file`
  falls back to its first source.
- **A saved source no longer registered** (`ibkr` after turning IBKR
  off) falls back to the default on every page, not to the list's
  first, which was `synthetic`.
- **Valuation's screen is warned too.** The design named Get price; a
  screen prices each row from the same field, so its header says the
  same, "not the companies'".
- **The Volatility Lab warns only for a market chain.** A synthetic chain
  against synthetic history is a made-up world, labelled as one.
- **The warning for What-if and the Hedge Lab comes with the book**
  (`Book.made_up`), set by `PortfolioBook`. An extension's book carries
  none unless it sets one: only it knows where its settings live.
- **B4's check is optional:** `fingerprint` isn't part of `BookSource`,
  a runtime-checked protocol, so an extension's source without it still
  passes, and What-if reads that book once, as before. The Today vector
  becomes the new book's. A read that fails drops the old book, so
  Compare asks for it again.
- **B3 falls back only from Adjusted.** A series stored adjusted only, on
  Traded, is still refused: the design spoke of traded-only series, and
  levels on adjusted prices would be wrong.
- **The 5-year average yield** was listed as "not shown" on Description
  for want of history, and the design expected it to show. It's computed
  nowhere, so B5 doesn't make it show. Its note now says it isn't
  computed yet. Building it is new work (AGENTS.md hard rule 5).

**What someone with a store sees, the first time:**
- **Portfolio,** if it was ever opened with IBKR off, held `synthetic`.
  It opens on `massive` with a key, else `ibkr` when on, else `file`. On
  `file` with no imported bars, nothing is priced, and the page says so.
  Every number on Portfolio, and in What-if and the Hedge Lab's today's
  mix, is then from real bars, or there is none.
- **Every other page** keeps its saved choice, and one never opened
  opens on the default. Markets, Valuation, the labs' Market history and
  the Volatility Lab saved their source by themselves too, so a store
  that opened them with IBKR off keeps `synthetic` there, as answer 4
  decided only for Portfolio. Valuation's Get price and a market chain's
  premium now say the prices are made up; Markets' rows and the labs'
  subtitles say `synthetic`, as before. Pick a source once.
- **Dividends** read from the first record fetched: MSFT's 3-year growth
  shows, and the yield chart reaches back.

**What it rules out:** removing `synthetic` from the lists. The labs and
the example need it, and picking it is now warned.

**Checks:**
- **The full suite** passes (2,798 tests, one skipped), and `ruff check
  .` is clean. Its first run found eleven older tests leaning on the old
  default: Portfolio's smoke tests saved `synthetic` without the mark,
  the Volatility Lab's premium test loaded from the source it opened on,
  and a faked `Core` had no sources. They now say where their prices
  come from.
- **Each number's source is pinned:** unit tests of `default_source()`,
  the reset, the warning, B2's two bases, B4's version and B5's
  coverage; smoke tests of the pages built three ways (a fake Massive
  key, IBKR on, neither), the reset, the warnings, item 14, the labs on
  a traded-only series, As held and What-if's re-read.
- **The quote test** passes with both settings. With IBKR off,
  Portfolio and What-if now meet `file`'s messages, which the guide
  quotes.
- **Checked by review only:** the Volatility Lab's premium warning needs
  a stored market chain, and the Hedge Lab's a century's run. Both show
  text tested elsewhere (`made_up_warning`, `Book.made_up`).
- **The holdings scan** over the added lines: no hits.

## D163 — The user guide inside the app, planned: a dock beside the page, and F1 opening its entry (2026-12-09)

**Approved, every decision as recommended:**
[docs/in-app-guide-plan.md](docs/in-app-guide-plan.md). Planning only: no
code changes. D150 put in-app help off until the guide existed, and D162
finished the guide.

**Found** (the plan's section 2): Qt's own Markdown,
`QTextBrowser.setMarkdown`, renders all eight of the guide's files with
no new dependency. Their five tables, every list item at its depth, every
code span and all 257 links come through, in 0.6 to 2.4 ms a file. Six
things render badly, each with its fix:
- headings get no anchors;
- links are `#0000ff`, about 2:1 on the card surface;
- code is only a change of font;
- tables have gray outset borders;
- headings run together;
- left to Qt, a link to a `.py` file loads the source into the viewer.

**Decided:**
- **Where it lives:** a dock in the workspace, owned by the window. It
  opens beside the active page, not tabbed with it, and is saved with the
  layout like any page. F1, Ctrl+K ("Guide", and "Guide: <page>" for
  every page) and a "?" button beside the search open it. Not a sidebar
  page, which would hide the page it describes, and not a dialog, which
  the workspace doesn't know.
- **Packaging:** the app reads the clone's `docs/guide/`. When it's
  missing, it opens the same file and heading on GitHub. The guide doesn't
  move into the package; that's the step to take if Quant Hub is ever
  installed without a clone.
- **Links:**
  - to another guide file: it opens in the viewer;
  - to any other file in the repository: it opens on GitHub, at `main`;
  - a web address: it opens in the browser.

  Not files on disk: on Windows, opening a `.py` through the system runs
  it.
- **F1 on an empty page** opens the entry at "Shows nothing?". A page is
  empty when it shows an `EmptyState`, or a `Note` not marked `reading`,
  as the quote test reads them. A page with no entry opens the start page,
  with a note.
- **Extensions:** H3 adds an optional `PageSpec.guide`, a path to a
  Markdown file the extension ships, `None` by default. The hook's surface
  changes twice, each said in its pull request: H1 takes the title
  "Guide", and H3 adds the field.
- **Threading:** the guide is read on the GUI thread. It's one local file
  of at most 38 KB, parsed in a few milliseconds, with no service and no
  network, so it's within hard rule 3. The TaskRunner's one worker would
  make help wait behind a running fetch.
- **Styling goes through `theme.py`:** one function styles a loaded
  document from the palette and the spacing scale, and `apply_theme` sets
  the link colors.
- **The map from page to entry** (`AREAS`, `DATA_PAGE` and the slug)
  moves from `tests/test_guide.py` into a new module, `quant_hub/guide.py`.
  It's toolkit-free, and the app and the tests share it.
- **The order:** third in the roadmap's "Next", after the rest of Godel's
  priority 4 and priority 3's market tranche. Three pull requests, each
  with its own decision: H1, the dock; H2, F1 and the entries; H3, an
  extension's own entry.

**Ruled out** (the plan's section 9): search inside the guide, a
documentation site, a Markdown library or WebEngine, help on each
control, showing code or the plans in the app, editing the guide in the
app, and images.

## D164 — ER (Earnings), designed: the priced move from two expiries after the release, and the reactions (2026-12-09)

**Approved, every decision as recommended:**
[docs/godel-er-design.md](docs/godel-er-design.md). Planning only: no
code changes. ER is item 5 of the priority-4 plan (D144), whose decision
8 asked for the derivation to be reviewed before any code.

**Found** (the design's sections 2 and 3):
- **The paper** (Dubinsky, Johannes, Kaeck and Seeger, 2019, *Review of
  Financial Studies* 32(2), 646–687, DOI 10.1093/rfs/hhy060, checked
  through Crossref):
  - Its model is a normal log jump on the announcement day over constant
    diffusive volatility, so prices stay lognormal.
  - Its term-structure estimator (eq. 4) uses two maturities after the
    announcement. In total variance it reads
    $`\hat s^2 = (N_2 w_1 - N_1 w_2)/(N_2 - N_1)`$.
  - It compares the jump plus one day's diffusion with realized moves:
    8.22% priced against 7.42% realized.
- **The at-the-money reading depends on the move's shape.** On synthetic
  chains with closed-form prices it is exact only for a bell-shaped move.
  It overstates a two-way move's variance by 30–50%, and understates a
  fat-tailed one's by about 25%. The model-free quote sum (VARIANCE I1)
  is within 0.3% in every case.
- **The clock moves the split, not the total.** Calendar days overstate
  the release's variance by up to 14% on ordinary calendars. On the
  paper's own worked example, the day count moves the answer by a point.
- **The straddle at the forward is exactly the expected absolute move to
  the first expiry.** It is one-to-one with that expiry's at-the-money
  variance. So against the paper's estimator it checks only that the
  later expiry carries more variance.
- **The expiries must sit right after the release.** With a month to the
  first expiry, a 2-point slope in ordinary vol moves the estimate by
  about a third; with 3 to 5 sessions, by 5–8%.
- **Massive's free options plan** (Options Basic, on the account) has
  end-of-day trade bars only, 2 years back: no quotes, implied vols or
  snapshots. So the priced move needs IBKR's stored chains (D33, D63).

**Decided** (the design's section 10):
1. **Each expiry's variance:** the model-free quote sum leads, with the
   paper's at-the-money reading beside it and a sentence on what their
   gap says about the move's shape. The at-the-money reading leads when
   the quoted wings are too short (under 3 standard deviations below the
   forward or 2 above), and the page says so.
2. **The clock:** NYSE sessions, counting the rest of the snapshot's
   session.
3. **The priced move:** one standard deviation of the reaction session,
   $`\sqrt{\hat s^2 + \hat v}`$. It is compared with past reactions' root
   mean square, which needs no assumption about the move's shape. The
   mean absolute move and the largest are shown too.
4. **Collection:** in ERb, the daily collector adds the expiries right
   after a release within 21 days, for its `[collect] chains` names. ER
   also gets a button that fetches the release's chain when TWS is
   connected.
5. **The next release's date:** EVT's estimate, with the first expiry a
   week past it, so 96% of releases fall before it. A field takes the
   date the company announced. It is kept with the page's saved state,
   not in the store.
6. **Against SPY:** the stock's log return less SPY's over the same
   session ($`\beta = 1`$).
7. **Where:** a page (Ctrl+K ER, with ERN as an alias) and
   `python -m quant_hub.earnings`.
8. **Past priced moves from Massive's options trade bars:** later, as
   their own milestone, if at all. Trade closes aren't quotes, and the
   estimator amplifies price errors.
9. **Two pull requests:**
   - **ERa:** the math and the reactions, with their tests;
   - **ERb:** the service, page, command, collector and guide.

**Ruled out** (the design's section 11):
- estimates, beat or miss, and guidance, for which there is no free source;
- transcripts;
- the 8-K exhibit's text;
- any forecast of the move. The priced move is what the options price,
  shown beside what happened, never a voice's claim.

## D165 — ER's math and reactions (ERa): the priced move from two expiries, and each release's reaction (2026-12-10)

ERa of ER's design (D164, `docs/godel-er-design.md`, section 9): the
pure part, with no page. ERb (the service, page, command, collector and
guide) is next, on the maintainer's go.

**Built:**
- **`models/earnings_move.py`:**
  - **The derivation** in its docstring: the model, the estimator, the
    clock, the two readings, the straddle, and the failures.
  - **`priced_move(chain, at, reaction)`** chooses the two expiries and
    reads both of them. It returns the reacting session's priced
    variance, $`\hat\sigma_R^2 = \hat s^2 + \hat v`$, with:
    - its band from the quotes;
    - the other reading's split;
    - the shape sentence;
    - the first expiry's straddle;
    - a status: priced, inside the quotes' spread, calendar, no release,
      no expiries, or no reading.
- **`data/earnings.py`:**
  - the session clock, $`N = f + n`$;
  - releases (results 8-Ks, one a day) and their reactions by EVT's
    session rule, against SPY, with missing bars and split-sized moves
    named;
  - the history's figures, and the RMS interval (Wilson–Hilferty);
  - priced against moved;
  - the quarter a release reports, with the not-yet-filed and Q4 EPS
    notes;
  - choosing the expiries.
- **The canon:** Dubinsky, Johannes, Kaeck and Seeger (2019) in
  `derivatives.json`, checked through Crossref, building on Merton
  (1976), `lives_in` `models/earnings_move.py`.

**As built, one refinement of D164's decision 1.** D164 measured the
wings in at-the-money standard deviations: the model-free reading leads
when both expiries' quoted strikes reach 3 below the forward and 2 above.
ERa measures each outermost summed strike in its own
$`z = k/\sqrt{w(K)} + \sqrt{w(K)}/2`$, VARIANCE I1's variable.
$`\Phi(-|z|)`$ is roughly the pricing probability left beyond the strike.
- **The thresholds are unchanged.** For a flat smile, the measure is the
  approved one shifted by $`\sqrt w/2`$.
- **Why:**
  - The at-the-money standard deviation is inflated by the very shape
    it's meant to judge.
  - On a ±8% two-way release, the quotes stop where almost no
    probability is left. On the first expiry that's 2.7 at-the-money
    standard deviations out, but 6.2 in $`z`$.
  - The old measure handed the lead to the at-the-money reading, which
    is 50% high there, while the model-free one was exact.
- **Still open, for ERb to measure on real chains:** real bids stop
  where a put is worth less than a tick. On a lower-priced stock that may
  be short of $`z = -3`$, and then the at-the-money reading leads, and
  the page says so.

**Checks:**
- **68 new tests,** all on synthetic data:
  - `tests/test_earnings_move.py`, the design's tests 1–9:
    - lognormal worlds at three snapshot times and two rates;
    - two-way and fat-tailed mixtures: model-free within 0.5% of
      $`2E[e^J - 1 - J]`$, and at the money off by the design's amounts;
    - the shape sentence;
    - the clock, with the design's whole table;
    - each failure and its note;
    - the band;
    - the straddle, against the lognormal identity and Monte Carlo;
    - the design's worked example (5.24% priced, a 4.87% straddle, 5.45%
      on calendar days);
    - the slope table;
    - simulated paths against the closed form;
    - forty simulated releases measured by the reaction rules and priced
      by a chain;
    - the mean square's coverage.
  - `tests/test_earnings.py`, tests 3, 4 and 10–12:
    - the clock's fractions and holidays;
    - the expiries' rules;
    - the SEC's recorded acceptance times for MSFT and AAPL, a Friday
      after the close, Thanksgiving, and during the session;
    - against SPY, missing bars and a split-sized move;
    - the quarter, not yet filed, Q4's EPS and the 100-day edge;
    - the history, the RMS interval against the design's table and
      simulation, and priced against moved.
- **The full suite:** 2,866 passed, one skipped. `ruff check .` is clean.

## D166 — The user guide inside the app's H1: the guide in a dock beside the page (2026-12-10)

**Built:** H1, the first of D163's three pull requests
([docs/in-app-guide-plan.md](docs/in-app-guide-plan.md), section 8, item
1). **Moved ahead of D163's order:** D163 put the in-app guide third in
the roadmap's "Next", after the rest of Godel's priority 4 and priority
3's market tranche. On 2026-12-09 the maintainer moved H1 ahead, to be
built in parallel with ER (D164). H2 and H3 keep D163's order.
- **`quant_hub/guide.py`, toolkit-free:**
  - the guide's folder, the clone's `docs/guide/`, or `None` without the
    clone;
  - a file's and a heading's GitHub address, at `main`;
  - GitHub's anchors: `slug`, moved from `tests/test_guide.py`, and
    `anchors`, which numbers a repeated heading as GitHub does;
  - `route`, where each link goes (the plan's section 3).

  `AREAS` and `DATA_PAGE` stay in the test until H2 needs them.
- **The viewer,** `gui/guide_viewer.py`:
  - one file at a time, read and rendered on the GUI thread, each heading
    named with its GitHub anchor;
  - `setOpenLinks(False)`, so every click goes through `route`;
  - Back (also Alt+Left), Start, and On GitHub, which opens the file at
    the heading nearest the top of the view;
  - its file and heading saved on hide, so a restored dock opens there.
- **The theme:**
  - `style_document` styles a loaded document from the palette and the
    spacing scale: headings, code, tables, paragraphs and the margin;
  - `apply_theme` sets the palette's link colors, visited or not, to
    `accent_hover`: 5.5:1 on the surface, 5.1:1 on a table's header row;
  - `GUIDE_WIDTH`, 480 px, is the dock's narrowest and its width on
    opening.
- **The workspace's panels:** the guide is the window's own dock, not a
  page.
  - It opens in the dock area on the right, beside every docked page, at
    its narrowest. It takes that width from the active page.
  - When the screen has no room for it there, it opens as a tab in front
    of the active page.
  - It's never the active page, and it can always be closed.
- **The window:** `open_guide`, Ctrl+K's "Guide", and a "?" beside the
  search with the tooltip "Guide (F1)". Without the clone's `docs/guide/`,
  the same file and heading open on GitHub.
- **The guide's start page** says how to open it, and so does the
  README's list of pages.

**Decided, where the plan left room or was wrong:**
- **The right dock area, not a split beside the page.** The plan said
  "docked to the right of the active page". Qt can't split a dock beside
  a tab group: `splitDockWidget` on a page that's a tab nests the new
  dock inside that tab. AGENTS.md names that trap for back tabs, and it
  holds for the front tab too. The right area is beside every docked page:
  - beside the active page when it's alone or in a tab group;
  - to the right of the pages when they're side by side.
- **Its width comes from the active page.** The workspace's central
  widget is hidden. So Qt shares the width the docks don't ask for equally
  between the left and right areas, and the guide opened at half the
  workspace. The workspace now sizes both: the page it opens beside gives
  up the guide's width and a separator's.
- **Room is decided before the guide is placed,** from the window's
  narrowest plus the guide's and a separator. Left to the fit check, a
  guide with no room grew the window past the screen one event-loop turn
  after the check had made it a tab, and the window stayed that wide: 1,399
  px on a 1,280 px screen.
- **The guide is never the active page.** Focusing it or picking its tab
  leaves the active page as it was. The sidebar and the top bar keep
  naming the page the guide sits beside, pages opened later tab with that
  page, and H2's F1 will have a page to look up.
- **The last page can't be closed; the guide always can.** The rule was
  "the last open dock". The guide would otherwise make a lone page
  closable and then be left alone.
- **Scrolling to a heading lays the whole file out first.** Qt lays a
  long document out lazily, and `scrollToAnchor` stopped short of a
  heading far down: the plan's trial was a heading near the top. The
  viewer asks for the last block's place, which lays the file out, then
  scrolls. It does that one event-loop turn after the open, once the dock
  has its width.
- **Paragraphs get `SPACE_S` above them.** Qt leaves none, so a bold lead
  such as "Needs:" ran on from the list above it. The plan's fixes named
  only the headings.
- **The tooltip names F1 already,** as asked, though F1 is H2's. Until H2
  merges, the key does nothing.

**For an extension (AGENTS.md hard rule 6):** the hook's surface changes.
- **A page titled "Guide" is refused** and reported: "the title 'Guide'
  is the window's own, the user guide's, so this page is skipped". A
  title keys the workspace's docks and the saved layout.
- **A Ctrl+K command named "Guide" is skipped,** as any of the window's
  own names is.

Nothing else changes for an extension.

**Checks:**
- **The full suite** passes (2,829 tests), and `ruff check .` is clean.
- **Without a display** (`tests/test_guide_routes.py`): the slug's cases,
  moved, and a decision's heading as the guide links it; a repeated
  heading's numbers; the folder, and GitHub without it; each kind of link.
- **Offscreen** (`tests/test_guide_viewer.py`):
  - each of the eight files has GitHub's anchor on every heading;
  - every link in them comes through with its target as written, and
    opens a guide file at a heading that's there, or a GitHub address of a
    file that's there; none goes nowhere;
  - real clicks: a guide link changes the file, and a code link hands the
    faked opener its GitHub address and leaves the file;
  - Back, by its button and by Alt+Left, to the same place;
  - a heading far down is scrolled to its top;
  - the link ink is `accent_hover` and 4.5:1 or more, on the surface's
    own pixel;
  - `style_document`'s sizes, fonts, fills, borders and spacing;
  - the window: beside the page, a tab in front without room, never the
    active page, always closable, the "?", saved with the layout, and
    GitHub without the clone.
- **The startup test** opens the guide too: no window flashes, and the
  native window isn't recreated.
- **Rendered offscreen with Windows' fonts,** from a fresh store, read
  back as geometry and images:
  - at 1,920 px the guide sits beside Markets at 480 px, the page at 973,
    and lands on its Heatmap heading;
  - beside the Options Lab, the widest page (1,024 px), the window grows
    to 1,744;
  - at 1,280 px it's a tab in front of the page, and the window stays
    1,126 wide.

  No sideways scroll at either width.
- **The holdings scan** over the added lines: no hits.

## D167 — ER's page, command and collection (ERb): the Earnings page, `python -m quant_hub.earnings`, and the expiries after a release (2026-12-10)

ERb of ER's design (D164, `docs/godel-er-design.md`, section 9), on ERa's
math (D165). ER, the earnings, is done.

**Built:**
- **`services/earnings.py`:** the company's view from the store:
  - its releases, from the SEC index;
  - their reactions, on adjusted closes where stored, and SPY's;
  - their quarters, from FA1;
  - each past release's priced move, from the newest chain stored
    before it within 5 sessions, implied carry first;
  - the next release, typed or estimated, priced from the newest chain;
  - an ex-date before the second expiry.

  What's missing is named with its fetch. It also has:
  - "Fetch", as `StepChain` steps: the index, then the facts;
  - "Fetch the release's chain": one IBKR chain, the collector's wide
    request plus the release's expiries;
  - `collection_dtes` for the collector.
- **`EarningsService` is a field of `Core` (`core.earnings`).** It's
  built before the collector, which takes its hook. A field is added and
  none removed, so extensions keep working.
- **`data/earnings.py`, the next release (decision 5):**
  - **The date:** typed, or EVT's estimate.
  - **The session:** typed, or the one the release a year back was seen
    in.
  - **The first expiry:** the first on or after the reacting session.
    For an estimate, the first on or after the session reacting 7 days
    past it.
  - **For the collector:** the first listed expiry on or after each of the
    reacting session, a week past it, the margin's session, and a week
    past that.
- **`data/options.py`:** `ChainRequest.after_dtes` (each adds the first
  listed expiry at least that many days out), honoured by
  `select_expiries`, so the broker needs no change.
- **`services/chain_collector.py` (decision 4):** `targets(symbol)` adds
  the release's expiries to the wide request when the release is within
  21 days. A failed lookup is logged, and the plain request runs.
- **The page, Ctrl+K ER and ERN** ("Earnings", after the Earnings matrix):
  - **Next release:** the date, the priced move and its band, the other
    reading with the shape sentence, the straddle, the ordinary days and
    the chain.
  - **Reactions:** a bar per release, with the priced ±move behind.
  - **Releases:** session, quarter, revenue and EPS with their changes,
    the move, vs SPY, priced. A double-click opens EDGAR.
  - **History**, **Not stored** and **How it reads.**
  - **Company:** Show, Fetch, Stop, "Fetch the release's chain", and the
    announced date with its session. Typed dates are kept under the
    page's state key `earnings`, which the collector reads too.
- **`python -m quant_hub.earnings MSFT AAPL [--watchlist] [--releases 8]
  [--json]`.**
- **The guide:**
  - the page's entry in `docs/guide/pages/companies.md`;
  - its rows in `data.md` and `first-run.md`;
  - `commands.md`'s `earnings`;
  - the start page's list and codes;
  - the README's link;
  - 33 pages where it said 32.

**Found: real chains don't reach the wings D164 and D165 ask for.** Cboe's
delayed quotes for MSFT and AAPL at the close of 2026-12-10, 31 expiries
in all (read in a browser; the numbers aren't kept):
- **None reached** $`z \ge 3`$ below the forward and 2 above. Bids stop
  at the tick: below the forward, at $`z`$ of 1.4 to 2.8.
- **The weekly right after each company's late-January release** was
  newly listed, with 29 strikes. Its reach is set by the listing.
- **So under D165's rule the at-the-money reading leads on real chains,**
  and the page says so.
- **What model-free would miss there.** With implied vol held flat past the
  last quote, the quote sum would miss a median 10% of each expiry's
  variance on MSFT and 4.5% on AAPL, 2.6% to 37% in all.
- **The options put to the maintainer:**
  - **A:** keep the rule;
  - **B:** model-free always leads, its reach shown;
  - **C:** model-free leads, with the wings filled at the outermost
    implied vol (Jiang & Tian 2005);
  - **D:** lower the bar to $`z \ge 2`$, which 21 of the 31 expiries
    pass.
- **The one stored real chain** (SPY, 2026-11-30) came from the default
  request (−2.5 to +1.5 standard deviations), whose strikes stop before
  any bid does.

**Decided (the maintainer, "C: fill the wings"): model-free leads, its
wings filled.** This replaces D164's and D165's wing rule. 0 of 31 real
expiries met that rule, so it would have handed the lead to the
at-the-money reading on every real chain.
- **The fill.** Past the quote sum's last strips (half a strike spacing
  beyond the outermost strikes), the smile is held flat at the outermost
  strikes' implied total variances: Jiang and Tian's (2005) flat
  extrapolation. Each wing's part of the log contract then has a closed
  form, under a lognormal $`X = \ln(S_T/F) \sim N(-w/2, w)`$, with
  $`s = \sqrt w`$ and each edge's $`z`$, $`\alpha = (a + w/2)/s`$ and
  $`\beta = (b + w/2)/s`$:

  ```math
  2\left[s\left(\alpha\Phi(\alpha) + \varphi(\alpha)\right) + e^{-a}\Phi(\alpha - s) - \Phi(\alpha)\right]
  \quad\text{and}\quad
  2\left[e^{-b}\Phi(s - \beta) - \Phi(-\beta) - s\left(\varphi(\beta) - \beta\Phi(-\beta)\right)\right].
  ```

  The derivation is in `models/earnings_move.py`, section 3.
  - **Checks:** both match the integral to $`10^{-6}`$ or better. From the
    forward, the two sum to $`w`$, the whole log contract.
- **The fill's share** of each expiry's variance is shown on the page
  ("Fill") and in the command. A large share means the estimate leans on
  the extrapolation.
- **The band** adds the fill at the outermost strikes' bid and ask implied
  variances to the sums at bids and asks.
- **At the money** stays beside it. It leads only when the quotes can't
  make a sum at both expiries.
- **On synthetic chains cut where real bids stop** ($`z`$ of 1.4 to 2.8
  below the forward):
  - **a flat smile:** the fill brings the release's variance back to within
    0.5% of the truth, from up to 3% short;
  - **a fat-tailed move:** it halves the miss, −6% instead of −12% at
    $`z`$ 1.4. It's still short, since the smile curves up past the last
    quote;
  - **a two-way move** barely needs it.

  In each case the fill's share is 0 to 5%.

**As built:**
- **The shape sentence** compares the two readings' bands from the
  quotes, and speaks only when they don't overlap. ERa compared one
  reading's value to the other's band, so with tight quotes a 0.1%
  discretization difference read as a fat tail.
- **The RMS interval** is given from 4 releases on (`MIN_INTERVAL`).
  Wilson–Hilferty is poor below that: at one release it gives ×0.0001
  for the exact ×0.063.
- **The releases table** shows short session words ("after close"), with
  EVT's in the tooltip, and "vs SPY", so it fits at 1280 px.
- **The test worlds** moved into `tests/earnings_fixtures.py`, shared by
  ERa's tests and ERb's.

**Checks:**
- **The fill's tests** (`tests/test_earnings_move.py`):
  - the closed forms against the integral, and the $`w`$ identity;
  - quotes stopping at $`z`$ of 1.4, 2.0 and 2.8 below, filled back to
    the truth;
  - a fat tail filled short but closer;
  - short wings, and only puts below (the fill carrying the whole call
    side, its share over 30%);
  - at the money leading without a sum.

  The two tests of the old rule are replaced.
- **15 new tests** (`tests/test_earnings_page.py`):
  - the reacting session, the estimate and its margin, a typed date, the
    collection days, EDGAR links and `after_dtes`;
  - the service on staged worlds: releases, reactions, quarters, past and
    next priced moves, the ex-date, what's missing, Fetch's steps, the
    collector's days, the chain fetch;
  - the collector's request, and its failure;
  - the command's text and JSON;
  - the page: rows, next, history, EDGAR, the typed date saved for the
    collector, Ctrl+K ER and ERN, and a typed date that isn't one.
- **The guide's tests and the empty-state quote test** pass with the new
  entry (33 pages, both settings).
- **The full suite:** 2,919 passed, one skipped. `ruff check .` is clean.
- **A real-data run** on a scratch copy of the store: MSFT's SEC index
  (4,564 filings, 91 results releases), 44 quarters of facts, and two
  years of MSFT's and SPY's bars from Massive, with synthetic MSFT chains
  (there's no real one without TWS).
  - **The command** lists eight measured releases: mean absolute move
    6.4%, root mean square 7.5%, the largest +15.5%, 38% up.
  - **The next release** is estimated for Jan 27, 2027, after the close.
  - **Rendered at 1920 and 1280 px,** no card is short of its minimum
    and no table is wider than its view. At 1280 the side column flows
    below Next, as EVT's does.

## D168 — The user guide inside the app's H2: F1 opens the page's entry (2026-12-16)

**Built:** H2, the second of D163's three pull requests
([docs/in-app-guide-plan.md](docs/in-app-guide-plan.md), section 8, item
2), on the maintainer's go. H3 keeps D163's order.
- **The map moves into `quant_hub/guide.py`:** `AREAS` and `DATA_PAGE`,
  from `tests/test_guide.py`, and `entry(page)`, each page's entry as a
  file and a heading, or `None` for an extension's page. All 33 pages have
  one, the Earnings page (D167) included. `tests/test_guide.py` and the
  quote test read them from there.
- **F1** opens the active page's entry, beside the page:
  - at its "Shows nothing?" when the page is empty: it shows an
    `EmptyState`, or a `Note` not marked `reading`
    (`components.is_empty`, what the quote test reads, less the header's
    status line, which also carries good news);
  - at its heading otherwise;
  - on a page with no entry, an extension's, at the start page, with a
    note above it: "<page> has no entry in Quant Hub's guide: the
    extension that added it documents it."
- **The viewer names each entry's "Shows nothing?" line,** the first
  paragraph after the entry's heading that starts with it, as
  `<anchor>:shows-nothing` (`guide.shows_nothing`).
- **Ctrl+K:** "Guide: <page>" for every page opens its entry at the
  heading. "Guide: the first run", "Guide: what feeds what" and "Guide:
  the commands" open those files. "Guide" still opens the start page.
- **The "?" beside the search does what F1 does.** Its tooltip, "Guide
  (F1)", is now true.
- **The guide's start page and `first-run.md` say F1,** and so does the
  README.

**Decided, where the plan left room:**
- **F1 is an application shortcut,** so it works from a floating page,
  which is a window of its own. Qt doesn't fire it behind a modal dialog,
  so F1 in a file dialog opens nothing.
- **The line's name has a colon,** `heatmap:shows-nothing`. A slug never
  has one, so no heading can take the name. GitHub has no such anchor, so
  without the clone F1 opens the entry's heading there (`guide.heading`).
  On GitHub and the saved state name only headings.
- **"Guide: <page>" opens the heading even on an empty page.** The plan
  says Ctrl+K opens the entry; F1 is the one that reads the page.
- **The "?" follows F1,** where H1 opened the start page. The tooltip
  names the key, so the button does the key's work. The start page stays
  one Ctrl+K away.
- **`is_empty` is the app's, and the quote test keeps its own reading.**
  The F1 test works out where each page should land from the page's
  widgets, as the quote test reads them, rather than calling
  `is_empty`, so the two are checked against each other on all 33 pages.
- **The note is for one open.** It names the page but not the extension:
  the window gets the pages merged, without who added each. Any later open
  (a link, Start or Back) drops it.
- **An extension's page has no "Guide: <page>"** until H3 gives it an
  entry to open.

**For an extension (AGENTS.md hard rule 6):** the window takes more Ctrl+K
names: "Guide: <page>" for each of Quant Hub's pages, and the three file
names. An extension's command with one of them is skipped, as any of the
window's own names is. The hook itself doesn't change. An extension's
page gets F1, which opens the start page with the note.

**Checks:**
- **The full suite** passes (2,928 tests, two skipped), and `ruff check .` is clean.
- **Without a display:**
  - every registered page's F1 target exists: its file, its heading, and
    its "Shows nothing?" (`tests/test_guide.py`);
  - `entry`, `shows_nothing` and `heading` (`tests/test_guide_routes.py`).
- **Offscreen, on an empty scratch store, sockets blocked**
  (`tests/test_guide_f1.py`):
  - F1, pressed on each of the 33 pages, lands where the page's own
    widgets say: at "Shows nothing?" on the empty ones, at the heading on
    the rest. Both kinds occur, the Data page opens `data.md`'s entry, and
    Earnings its own;
  - every entry's line is named, and nothing in the files' introductions;
  - F1 scrolls to the line;
  - F1 works from a floating page;
  - on a stand-in extension's page, F1 opens the start page with the note,
    which the next open drops;
  - Ctrl+K's "Guide: <page>" for every page, and the three files;
  - without the clone, GitHub at the entry's heading.

  The "?" test now expects the active page's entry.
- **Rendered offscreen with Windows' fonts,** from a fresh store:
  - at 1,920 px, F1 on the empty Heatmap opens the guide beside it, at its
    "Shows nothing?", which quotes the message the page shows;
  - on the Simulator, which shows a synthetic world, F1 opens at its
    heading;
  - at 1,280 px, F1 on the empty Earnings page opens a tab in front of it,
    at its "Shows nothing?", and the window stays 1,256 px wide.
- **The holdings scan** over the added lines: no hits.

## D169 — The user guide inside the app's H3: an extension's page names its own entry (2026-12-16)

**Built:** H3, the last of D163's three pull requests
([docs/in-app-guide-plan.md](docs/in-app-guide-plan.md), sections 6 and 8,
item 3). The maintainer asked for the roadmap to go on while they were
away. The in-app guide is done.
- **`PageSpec.guide`,** optional and `None` by default: the absolute path
  of a Markdown file the extension ships, such as
  `Path(__file__).with_name("guide.md")`. `PageSpec` refuses one that isn't
  a Markdown file's absolute path. `extensions.py` stays free of Qt: it's a
  path.
- **`page_guides`** returns the placed pages' files by title. It follows
  `merge_pages`' own rule (not "Guide", and the first with its title), so
  a refused page's file never stands for the page that kept the title.
  `app.py` hands the result to the window beside the Ctrl+K codes.
- **F1 on such a page opens its file** in the guide's dock, at the heading
  named after the page (`## My page`). On an empty page it opens at that
  heading's "Shows nothing?" when the file has one. Ctrl+K lists it as
  "Guide: My page".
- **Links in it:** a Markdown file beside it opens in the dock, and a web
  address in the browser (`guide.route_beside`). Anything else is logged
  and left: Quant Hub doesn't know the extension's repository.
- **A file that's missing** gives the note F1 gives a page with no entry,
  and a warning in the log.
- **The README's "Extending Quant Hub",** `extensions.py`'s docstring and
  the guide's start page say so.

**Decided, where the plan left room:**
- **The path must be absolute.** A relative one would depend on the
  folder the app was started in.
- **`page_guides` restates `merge_pages`' title rule** rather than matching
  the merged sections by factory. Two pages can share a factory, and the
  suite's own stand-ins do, so matching by factory could hand a refused
  page's file to the page that kept the title. A test pins that the two
  functions place the same pages.
- **The viewer names an extension's file by its absolute path,** and
  Quant Hub's from the guide's folder, so the two can't be confused.
  On GitHub is off for an extension's file, since it isn't in Quant Hub's
  repository. The file opens without Quant Hub's clone too, since it's on
  disk.
- **A place the file lacks falls back:** a "Shows nothing?" line to its
  heading, and a heading to the file's top. For Quant Hub's own files a
  missing heading is still logged; for an extension's it isn't, since the
  plan allows a file with no heading for the page.
- **Disabled ghost buttons now look disabled.** The theme's ghost rule
  came after `:disabled` and won, so a disabled Back looked like an enabled
  one, and so did On GitHub on an extension's file. One rule,
  `QPushButton[variant="ghost"]:disabled`, gives them `muted`, for every
  ghost button.

**For an extension (AGENTS.md hard rule 6):** the hook's surface changes:
`PageSpec` gains `guide`, optional. An extension that doesn't set it
works as before, and its page's F1 opens the start page with the note
(D168). One that sets a value that isn't a Markdown file's absolute path
fails to build its `PageSpec`, so its `contribute` fails, which is
reported and skips that extension as any other failure would.

**Checks:**
- **The full suite** passes (2,938 tests), and `ruff check .` is clean.
- **Without a display:**
  - `PageSpec` takes a Markdown file's absolute path, as text or a
    `Path`, and refuses a relative one, another kind of file, a folder or
    a number (`tests/test_extensions.py`);
  - only placed pages keep their files, and they're the pages
    `merge_pages` places;
  - `route_beside`: a Markdown file beside it, in a subfolder too, and a
    web address go somewhere; code, a missing file, a scheme or a path
    not beside it go nowhere (`tests/test_guide_routes.py`).
- **Offscreen** (`tests/test_guide_f1.py`), with a stand-in extension's
  page and its file in a scratch folder:
  - F1 on the empty page opens the file at its "Shows nothing?", with On
    GitHub off;
  - on a page that isn't empty, F1 and Ctrl+K's "Guide: Stand-in" open
    the heading;
  - a web link opens in the browser, a link to a `.py` file opens nothing,
    and a Markdown file beside it opens in the dock, with Back and Start
    working;
  - a file without the page's heading opens at its top, unlogged;
  - a missing file gives the note and the warning;
  - without Quant Hub's clone, the extension's file still opens in the
    dock.
- **Rendered offscreen with Windows' fonts:** at 1,920 px the stand-in's
  file opens beside its page, 480 px wide, styled as the guide is. At
  1,280 px it's a tab in front, and the window stays 1,126 px wide.
- **The holdings scan** over the added lines: no hits.

## D170 — HDS (Holders), designed: who owns a company, from the SEC's 13F data sets (2026-12-16)

**Approved, all as recommended:**
[docs/godel-holders-design.md](docs/godel-holders-design.md). Planning
only: no code changes. HDS is item 6 of the priority-4 plan (D144); this
narrows that plan's decision 7 (what HDS stores). For the two parts the
recommendations left open, the maintainer took the full layout and the
median filer's price, marked as filled in.

**Found** (the design's sections 2 and 3, from one window,
`01sep2026-30nov2026_form13f.zip`, downloaded once with the maintainer's
leave, measured in a scratch store and deleted):
- **The data sets are by filing window, not by quarter.** 92.5% of the
  window's 11,821 filings report the quarter just ended; the rest are
  late filings and amendments, back to 2000. So holders are kept by report
  period, gathered from every window imported.
- **The size:** 4,234,472 holdings lines over 30,586 CUSIPs, a third of
  them for the 475 mapped CUSIPs. That's about 765,000 per-holder rows a
  quarter: 52.5 MiB in the full layout, 25.8 MiB in a compact one that
  drops the accession and the options' sole parts. Totals for every CUSIP
  take 2.0 MiB a quarter.
- **The value's unit changed** from thousands to dollars on 2023-01-03,
  and 273 filers still write thousands, about 4% of the mapped lines.
  The median filer's value over shares equals the traded close to the
  cent, for every mapped name with a stored close at the quarter's end.
- **Shared discretion is most of it:** 62.5% of the mapped shares are
  reported under `DFND` and 1.4% under `OTR`, only 36.1% under `SOLE`.
  The same holding in two filers' reports, where it can be traced, is
  0.71% of shares, a floor.
- **The exact strings:** `13F HOLDINGS REPORT`, `13F NOTICE` and `13F
  COMBINATION REPORT`; `RESTATEMENT` and `NEW HOLDINGS`, and no amendment
  without one; `Put` and `Call`; `SOLE`, `DFND` and `OTR`.
- **The parse:** the lines come grouped by filing; one streamed pass over
  them takes 9 s at 24 MiB.
- **The SEC's sizes are binary megabytes,** and its links sit in two
  folders, so they're read from the listing page each time (as D147
  found for the insider data sets).

**Decided** (the design's section 11):
1. **What's kept:** per-holder rows for the newest two quarters, in the
   full layout (about 105 MiB), and per-name totals for all eight
   quarters, every CUSIP (16 MiB). The accession stays, so a holder's
   row opens its 13F. Older quarters can be imported again from the SEC.
2. **Value:** shares times the quarter-end close, with the filed value
   beside it. Where no close is stored, the median filer's value over
   shares stands in, marked as filled in.
3. **Splits:** last quarter's shares are split-adjusted from S3's
   splits, so a split isn't read as everyone doubling their stake.
4. **Sold out** only when the filer has filed for the quarter, else "not
   yet filed".
5. **A name outside the map:** the page says so and names the fix, and
   HDSa maps the CUSIPs of every fund that "Fetch fund holdings…"
   stores, so a broad fund widens the map.
6. **Shared discretion:** the summed institutional share as it is, with
   the sole-discretion share beside it.
7. **A read command:** `python -m quant_hub.holders`, read only.
8. **The download** was allowed before the approval, and measured
   (above).
9. **Two pull requests:**
   - **HDSa:** the data, the rules, the store (a schema step: v22, or
     the next free) and the service;
   - **HDSb:** the page, Description's button, the command and the
     guide.
10. **The treemap:** the 100 largest holders by value, and the rest as
    one "Others" tile.

**Ruled out** (the design's section 12):
- every holding of every security;
- 13D and 13G filings;
- managers' pages;
- quarters before the eight.

## D171 — X (Massive's extras), designed: daily short volume, the free float, peers and IPOs (2026-12-16)

**Approved, all as recommended:**
[docs/godel-x-design.md](docs/godel-x-design.md). Planning only: no code
changes. X is item 7 of the priority-4 plan (D144), whose decision 9 put
IPO in it.

**Found** (the design's sections 2 and 3; five calls to Massive for MSFT
with the maintainer's leave and key, the replies read and deleted):
- **Short volume is off exchange only.** FINRA's daily file covers short
  sales reported to its facilities. MSFT's `total_volume` was 35 to 40%
  of the day's consolidated volume. Two years come in one call (718
  days). The ratio is short over total times 100, and the volumes can be
  fractional.
- **Massive's float is a free float.** It leaves out insiders, strategic
  holders and anyone holding 5% or more, and counts diversified funds.
  MSFT's 7,423,966,695 shares are 99.97% of its filed share count
  (7,426,194,552 on the 2026-10-22 cover page), so its 100.0% isn't an
  error. The filed public float is a different measure: the dollar value
  of shares held by non-affiliates.
- **Peers are an unranked list** of ten for MSFT, two share classes of
  one company among them. A second call hours later matched; a check a
  day or more apart is still to make before the build.
- **IPOs:** two years of listings were 681 records in one page: 290
  SPACs, 18 direct listings and 2 with neither an ISIN nor a CUSIP. A
  listing-date query returned no upcoming offer, so those are fetched by
  status.
- **How a listing traded needs S3's sessions,** and S3 held two days
  when checked, so most of the two years read "not stored" until sessions
  build up or are back-filled.

**Decided** (the design's section 10):
1. **Short volume:** stored, fetched with SI's "Fetch from Massive".
2. **SI shows the off-exchange share** beside the ratio, with D144's
   label: short volume isn't short interest.
3. **DES shows the free float** beside the filed public float, each with
   its definition, neither derived from the other, each fetched value
   kept.
4. **Peers on DES:** a peer opens Ratio, and "Overlay all" opens Overlay.
5. **IPO** (Ctrl+K IPO) is a page in the markets area, after Movers.
6. **How each traded:** from S3's stored sessions, "not stored" where a
   session is missing.
7. **A row opens the filer on EDGAR,** its 424B4 first, else a name
   search.
8. **The checks before the build:** the float is done; the peers check a
   day or more apart is left.
9. **SPACs are shown,** with a kind filter to hide them.
- **One pull request,** with a schema step (v22, or the next free).

**Ruled out** (the design's section 11):
- intraday short sales;
- a float history before the first fetch;
- ranking peers;
- lock-up expiries and S-1 parsing;
- a short-volume voice on the desk.

## D172 — HDS's data (HDSa): the SEC's 13F windows read, the rules, the store and the service (2026-12-16)

HDSa of the Holders design (D170, `docs/godel-holders-design.md`,
section 10): the data, with nothing on screen. HDSb (the page,
Description's button, `python -m quant_hub.holders` and the guide) is
next, on the maintainer's go.

**Built:**
- **`data/holders.py`:** section 4's rules, with the math in its
  docstring:
  - which filings count;
  - a filer's report for a quarter: the latest restatement, else the
    latest original, with every new-holdings amendment filed after it.
    The docstring proves the order of import doesn't matter;
  - a holding: shares, puts and calls, each with its sole part, and the
    value in dollars (times 1,000 before 2023-01-03);
  - the quarter's price, the change split-adjusted, the figures, how
    complete a quarter is, and each window's main period.
- **`providers/sec_13f.py`:**
  - the listing page's windows: two folders, two name shapes, the sizes
    in binary megabytes;
  - a window's filings;
  - its holdings lines, streamed one filing at a time.
- **`SecClient.download`:** a file written as it arrives, with its SHA-256.
  A window is 105 MiB, too large to hold.
- **`storage/holders_store.py`:** schema v22, after a backup (D36):
  `thirteenf_windows`, `thirteenf_filings`, `thirteenf_holdings` and
  `thirteenf_totals`.
- **`services/holders.py`:**
  - "Fetch holders" and "Fetch 8 quarters" as `StepChain` steps, each
    window downloaded to a temporary file, imported and deleted;
  - `import_window`;
  - `view`, a ticker's holders from the store.
- **`services/cusip_map.py`:** the Heatmap's OpenFIGI mapping, moved out
  and shared. Ctrl+K's "Fetch fund holdings…" now runs as a chain: the
  fund's N-PORT, then its equity CUSIPs mapped (D170, answer 5). Its
  batches wait 2.4 s apart on a GUI timer, so the worker is free in
  between.
- **`FundamentalsService.cover_shares`:** the cover page's counts, from the
  store only.
- **`Core` gains** `cusip_map`, `holders_store` and `holders`. These are
  additions only, so no extension breaks.

**As built, what the design left to the build:**
1. **Rows per filing, not per filer.** The key is (CUSIP, period, filer,
   accession), and a filer's holding is its rows' sum: its report, plus
   any additions.
   - **Why:** a filing that leaves rule 2's standing set never returns.
     So with a filing's own rows, the per-holder rows follow rule 2
     exactly, whatever order windows are read in.
   - **The accession stays** (D170, answer 1), so a row still opens its
     13F.
2. **Totals are counted once, and never taken out.** They cover every
   CUSIP, so a filing's lines for an unmapped CUSIP aren't kept to
   subtract.
   - **The rule:** a base is counted unless another base of its filer and
     quarter already is; an addition is counted when it stands.
   - **Exact** within a window, and across windows read newest first,
     which both plans do.
   - **The exception:** a restatement that arrives in a later window than
     its report. Its rows replace the report's; the totals keep the
     report.
   - **The view** reads the two kept quarters from the rows, so their
     figures are exact.
3. **The close's reach:** a session at most 7 calendar days before the
   quarter's end. A quarter that ends on a weekend or holiday has its last
   session at most four days before. The median filer's price needs 5
   filers, section 3's threshold.
4. **A quarter without its own window** is marked (`own_window`). Late
   filings found in later windows would otherwise draw a quarter of a few
   percent of its holders.
5. **Read again:** "Fetch holders" reads a window again when a CUSIP
   mapped since it was read is held in its quarter and has no rows (the
   design's section 7).

**The real-data check** (2026-12-16): scratch copies of the store; the two
newest windows downloaded once with the SEC identity, read through the
app's own code, and deleted.
- **The rules reproduce the design's count:**
  - 11,821 filings, 9,705 standing;
  - no amendment without a type;
  - 16,674 principal lines left out.
- **The cost:**
  - about 35 s a window, at a peak working set of 179 MiB for the whole
    process (83 MiB before);
  - the store grew 118 MiB for two quarters: 1,519,723 rows (761,990 for
    Q3, 757,733 for Q2) and 97,973 totals.
- **Either order** gave identical rows. Read oldest first, 64 late
  restatements were kept "as counted": Q2's summed shares differed by
  0.09% across 30,204 CUSIPs.
- **Additions counted as new holdings** put 4 filers twice in MSFT's Q2
  totals, and 4 in AAPL's, of about 6,290 holders each. The shares agree
  exactly.
- **MSFT, Q3 2026:**
  - 6,361 holders;
  - the median filer's price, $512.90, filled in (no close stored at the
    quarter's end);
  - with the cover page's count fetched, 73.6% institutional and 25.2%
    under sole discretion;
  - 6,174 of last quarter's 6,289 holders have filed;
  - 298 new, 2,829 added, 2,842 trimmed, 392 unchanged, 107 sold out,
    115 not yet filed, 4 reported by another.
- **AAPL:** 6,169 holders, 64.9% institutional, 22.3% sole.
- **Rule 4:** for all 12 mapped names with a stored close on 2026-09-30,
  the median filer's price equals the close to the cent.
- **"Fetch 8 quarters"** then plans six more windows, about 510 MiB.

**Left for HDSb:** the page with its empty states, Description's button,
the command and the guide. Also section 4.6's warning when the closes show
a split that isn't stored, and the treemap's 100 largest holders.

**Checks:**
- **20 new tests** in `tests/test_holders.py`, the design's tests 1-10,
  all on synthetic windows:
  - the parse;
  - which filings count, and amendments in any order;
  - a holding;
  - the value, with the median's robustness tested statistically;
  - the changes and a split;
  - the figures;
  - the map;
  - the links;
  - the store's step and a window read twice;
  - the view and its empty states;
  - the fetch plans and reading again;
  - the download;
  - "Fetch fund holdings…" mapping a fund.
- **The schema tests** that pinned v21 now read v22.

## D173 — X (Massive's extras), built: daily short volume on SI, the free float and peers on DES, and the IPO page (2026-12-16)

X as D171 approved it ([docs/godel-x-design.md](docs/godel-x-design.md)),
in one pull request: Massive's daily short volume on Short interest, its
free float and peers on Description, and a new page, IPO, after Movers.
Quant Hub now has 34 pages.

**Checked before the build** (D171, question 8):
- **The free float:** MSFT's 100.0% is 99.97% of its filed share count,
  so not an error (D171).
- **The peers a day apart:** the first call was on 2026-12-16 at about
  20:21 UTC, the second on 2026-12-17 at 03:43 UTC: a later UTC day,
  7 hours 22 minutes on. Both returned the same ten tickers in the same
  order. No decision changes.

**As built:**
- **The provider** (`providers/massive.py`) reads the four endpoints:
  short volume, the free float, related tickers, and IPOs by listing date
  or by one status.
- **The rules** are in `data/`:
  - `data/short_volume.py`: the off-exchange share, FINRA's total over
    the day's consolidated volume, and short sales as a share of the day;
  - `data/free_float.py`: the free float and both floats' definitions;
  - `data/ipos.py`: an offer's key, how it traded after 1, 5 and 21
    sessions from S3's stored sessions, the window, and the EDGAR link.
- **The store** is `storage/extras_store.py`: schema v23, four tables
  (`short_volume`, `free_floats`, `related_tickers`, `ipos`).
- **The service** is `services/massive_extras.py`, for SI, DES and IPO.
  It fetches only on request, serves what's stored when a fetch fails,
  and refetches a free float a week old and peers 30 days old.
- **SI** gains "Daily short volume (off exchange)":
  - the ratio by day, with short interest's settlement dates dotted;
  - the off-exchange share beside it, and the days, latest first;
  - D144's label, as a reading note;
  - a window: 3M, 6M, 1Y or 2Y.
- **DES:**
  - Massive's free float sits in the size card beside the filed public
    float, each with its definition in its tooltip;
  - a Peers card: a peer opens Ratio with the company over it, and
    "Overlay all" opens Overlay with the company and its peers, up to
    eight.
- **IPO** (Ctrl+K: its name) has filters for status, window, exchange,
  offer size and kind. SPACs are shown, with Kind to set them apart.
  Double-click a row for its Description.
- **Beside them:**
  - Ratio gains `select_pair` and Overlay `select_tickers`, which open by
    ticker, so a peer can open them;
  - a chart panel gains `marks`, dates dotted under the lines;
  - `MarketStore.ticker_rows` reads one ticker's stored sessions;
  - `WorkstationService.quoted_volumes` reads stored volumes.

**Found in the build, and what changed from the design:**
1. **Fetch IPOs takes four requests, not two.** Massive documents
   `ipo_status` as one status a request. So it takes two years of
   listings, then the rumored, pending and postponed offers one at a
   time: about 40 s.
2. **Upcoming offers are many, and many are stale.** On 2026-12-17
   Massive listed 688 pending offers and 97 rumored, and 314 of the
   pending were last updated in 2024.
   - So the window applies to an upcoming offer too, by its newest date:
     listing, announced or last updated.
   - An offer with no date at all is never hidden.
3. **The EDGAR link is a button,** "Prospectus on EDGAR", for the selected
   row. A click selects a row, so a stray click opens no browser, and a
   double-click opens Description, as on Movers.
   - The S-1 or F-1 fallback needs the filer's stored filing index:
     **Fetch from SEC** on Filings.
   - With only a CIK, it opens EDGAR's list of the filer's 424B4s.
   - With no CIK, it opens EDGAR's search on the issuer's name.
4. **The table has eleven columns.** The price range, the first day's open
   and volume, and the exchange are in tooltips. Too narrow a window
   scrolls the table sideways rather than clip the changes.
5. **S3 rarely has the day's volume for short volume.** It had 2 of the
   719 days on the scratch copy. So the stored daily bars fill in, and
   the tiles show the latest day that has the day's volume, naming it.
6. **The schema step is v23.** HDSa (#87, D172) also added v22 and merged
   first, so this branch was rebased onto it and X's step became 22 → 23,
   with its tests (2026-12-18).

**A real-data run** (a scratch copy of the store, outside both
repositories, deleted after; seven requests to Massive):
- **short volume:** MSFT's 719 days, 2024-02-06 to 2026-12-16;
- **the free float and peers:** MSFT's free float effective 2026-11-04,
  and ten peers;
- **IPOs:** 1,497 offers stored:
  - by status: 660 listed, 688 pending, 97 rumored, 31 postponed, 18
    direct listings, 2 listing that day, 1 withdrawn;
  - 666 have a CIK in the SEC's ticker map;
  - 1 of the 682 listings has its first session stored (S3 held 2).

**Checks:**
- **Tests:** 31 new tests in `tests/test_massive_extras.py`, on canned
  replies and synthetic stores:
  - the client;
  - the off-exchange share, from S3, from the bars, and without either;
  - the free float's history and its freshness;
  - peers into Ratio and Overlay, at most eight;
  - IPOs: each status, a pending offer replaced as listed, how it
    traded, "not stored", the window, and the EDGAR link with and without
    a CIK;
  - the store, and the v22 → v23 step;
  - the three pages on a seeded store.

  The page count is 34 in the guide's tests. The schema tests reach v23,
  and the news step's test no longer pins 21, nor HDSa's its 22.
- **The full suite:** on the branch rebased onto HDSa (schema v23), 2,987 passed and 2 skipped. The first run, before the rebase, had found one gap: the export's README needed a sentence for each new table, now added. `ruff check .` is clean.
- **Rendering:** IPO, SI and DES at 1920 and 1280 px, on the scratch copy
  with real data, Windows' fonts, within the window at both widths.
- **The holdings scan** over the added lines: no hits.

## D174 — HDS's page (HDSb): the Holders page, Description's button, `python -m quant_hub.holders` and the guide (2026-12-18)

HDSb of the Holders design (D170, `docs/godel-holders-design.md`,
section 10), on HDSa's data (D172). HDS is done.

**Built:**
- **The Holders page** (`gui/pages/holders.py`, Ctrl+K `HDS`), in the
  companies area after Insiders:
  - the quarter's tiles: holders, the institutional share with the
    sole-discretion share beside it, the price, and how many of last
    quarter's holders have filed;
  - the holders as a table by value, or as a treemap of the 100 largest
    and one "Others" tile (D170, answer 10). **Kind** filters both;
    **Columns** adds the puts and calls. A row or tile opens the
    manager's 13F on EDGAR;
  - over the quarters: holders as bars, the institutional and sole shares
    as lines, and a table;
  - "Fetch holders", "Fetch 8 quarters" and "Stop" through a `StepChain`;
  - the caveats as a reading note.
- **Description's Open card** gains "Holders (HDS)".
- **`python -m quant_hub.holders MSFT`:** text or `--json`, with
  `--quarter` and `--top`. Only reads. `/consider` reads it for who owns
  the name, as context: it's quarterly, and up to 45 days late.
- **The guide:**
  - Holders' entry in `pages/companies.md`, quoting its empty states;
  - a row and a section for managers' 13F holdings in `data.md`;
  - step 14 in `first-run.md`, and "Fetch 8 quarters" under what can
    wait;
  - the command in `commands.md`;
  - `HDS` on the start page;
  - the page in `guide.AREAS`.
  - Also two lines HDSa should have changed: Ctrl+K's "Fetch fund
    holdings…" now maps the fund's names, and the tickers' row now says
    so.

**As built, what the design left to the build:**
1. **The treemap's tiles are sized by shares,** not value. One price
   serves every holder in a quarter, so the order is the same, and it
   holds when no price is known. **The color is the change in shares,** in
   the Heatmap's nine steps at quarter-sized edges: ±0.5% (an index
   fund's flows read as unchanged), 5%, 20% and 50% (`data/holders.py`,
   rule 8). A new holder is in the top step. A holder with no shares now
   has no area, so it's in the table and not on the map. A tile shows
   the manager's first words (up to 20 letters), since the map draws a
   label only when it fits, and its tip gives the full name.
2. **The split warning (section 4.6)** runs D57's gap test over the
   ticker's closes between the two quarter ends, when no split is stored
   there: S3's sessions, which are as traded, and any traded daily bars.
   Massive's daily bars are split-adjusted, so S3's sessions are what can
   show one. The note names the day and the ratio, and Movers' Fetch
   latest, which stores the splits.
3. **A quarter without its own window** is in the table, marked "late
   filings only", and isn't drawn. Read alone, the newest windows' late
   filings make a Q1 of 194 MSFT holders.
4. **The table lists every holder.** MSFT's 6,587 rows were read and drawn
   in 0.65 s.
5. **The manager's column takes the width the others leave**
   (`DataTable.fill_column`, new). Names elide in a 1280 px window and
   show whole at 1920. At both widths the columns filled the viewport
   exactly.
6. **A ticker, not a CIK:** a 13F names the stock, by CUSIP, and the map
   gives its ticker.

**The real-data check** (2026-12-18): a scratch copy of the store, with
the two windows downloaded through the page's own steps and deleted
after.
- **"Fetch holders"** took 80 s end to end, and the store grew 118 MiB.
- **MSFT:** 6,361 holders, 73.6% institutional, 25.2% sole, $512.90 the
  median filer's price, filled in.
- **The renders**, at 1920 and 1280 px with Windows fonts: the table, the
  treemap and over the quarters. At 1280 the side panel sits below the
  first card, as Insiders' does: the card grid gives a 340 px panel five
  of twelve columns there (D56).

**Checks:**
- **9 new tests** in `tests/test_holders_page.py`, all synthetic:
  - the treemap's steps and its 100 largest;
  - the split warning;
  - the page end to end, its empty states and the map with 6,000
    holders;
  - short names and decimals;
  - the command, and a name mapped later.
- **HDSa's synthetic world** moved to `tests/holders_fixtures.py`, shared
  by both test files.
- **The guide's counts** moved to 35 pages (with X's IPO, D173) and 11 commands.

## D175 — EQS (Screener), designed: every listed company, filtered on size, valuation and growth (2026-12-23)

**Approved, all as recommended:**
[docs/godel-eqs-design.md](docs/godel-eqs-design.md). Planning only: no
code changes. EQS is item 9 of the priority-3 plan (D137), which settled
its base: the SEC's frames for every filer, with S3's stored closes, and
no forward filters.

**Found** (the design's section 3; about 320 requests to the SEC, for the
5,159 common stocks in the store's newest session, everything deleted
afterwards):
- **Frames have almost no quarterly cash flow.** Most 10-Qs report it for
  the year to date, which fits no frame: 350 filers have a third-quarter
  figure, against 4,932 for net income.
- **A frame's annual net income is often the proxy statement's,**
  sometimes off by a thousand or a million. Unchecked, 10 of 77 sampled
  trailing figures were 5% or more off. The rule below accepted 66, all
  within 0.8%, and refused all ten.
- **D142's market cap is missing for about 1,180 of the stocks,** mostly
  because a cover page split by class is in no frame. The rules below
  give 4,400 of 5,086 one.
- **The industry codes don't need the SEC's whole zips:** the SEC
  serves parts of a file, so a quarter takes 3 requests and 1.1 MB.

**Decided** (the design's section 14):
1. **Trailing cash flow** comes from a second fetch, one small request a
   company, stoppable, about 13 minutes the first time.
2. **Annual net income** is used when it's from the annual report or
   agrees with EPS; otherwise it's read from the company's own facts, in
   that same fetch.
3. **The market cap** gains three rules: diluted shares as a marked
   stand-in, listed notes and preferreds not counted as share classes,
   and none after a reverse split until a newer count. They go in the
   shared function, so Movers and the Heatmap show the same cap. When
   EQSa is built, this amends D142's market-cap rule (Review C in
   `data/market_summary.py`).
4. **Banks' P/S and P/CF** are hidden, with the reason.
5. **What's shown, hidden or flagged** is the design's section 7: losses
   "n/m", improbably low ratios flagged, blank-check companies hidden by
   default.
6. **The sector** is the SIC division and major group.
7. **A missing value fails a filter on it,** and the page counts what was
   dropped, by reason.
8. **It starts at a $300M minimum,** with no built-in presets: the last
   filters are remembered, and screens can be saved by name.
9. **The frames' table** gains a `start` column: one table, a one-line
   schema step (v24, or the next free).
10. **Two pull requests,** each on the maintainer's go: EQSa, the data,
    then EQSb, the page.

**Ruled out** (the design's section 15):
- forward P/E, EPS and revenue;
- venue and country filters;
- ratios for funds, ADRs and IFRS filers;
- ranking or scoring names;
- a desk voice or a backtest built on the screen, since it shows only
  what's known today.

## D176 — SECF (Find), designed: a ticker or a name in Ctrl+K, and every page for it (2026-12-23)

**Approved, all as recommended:**
[docs/godel-secf-design.md](docs/godel-secf-design.md). Planning only: no
code changes. SECF is item 10 of the priority-3 plan (D137), whose
decision 6 made it part of Ctrl+K, not a page.

**Found** (the design's section 3, on the stored lists):
- **40,026 names** together, one row a ticker. Today's search box would
  take about 230 ms a keystroke over that many; a ranked search in plain
  Python takes about 2.
- **The SEC's fund map has no names.** Massive's stored list names the
  ETFs, and 24,020 mutual-fund tickers have no name in any stored list.
- **Seven of the 24 codes are also tickers.**
- **Two faults in today's Ctrl+K:** Enter on a highlighted row runs it
  twice, and five codes typed with Enter (SI, DES, N, ER, GR) open
  another page.

**Decided** (the design's section 12):
1. **Enter on a name** opens the page in front when it takes that name,
   otherwise Description. The row says which.
2. **Letters that mean both a page and a ticker:** an exact code or page
   name first, then an exact ticker, then the start of a page's name.
3. **Massive's stored list** joins D137's four sources: it has the ETFs'
   names and each ticker's type, and with S3's sessions puts the most
   traded first.
4. **Mutual-fund share classes** are found by ticker, listed last, with
   "Fetch fund holdings…".
5. **Price pages** are left out for a name with no stored bars, with one
   row saying where to sync them.
6. **Dead tickers** stay findable while something is stored for them,
   marked "not in today's lists".
7. **A ticker, then a code,** opens that page on it: "msft fa".
8. **Both spellings of a share class** (BRK.B, BRK-B) work on every page
   that takes a ticker, through `FundamentalsService._resolve`.
9. **One pull request,** on the maintainer's go, with both faults fixed
   in it, each with its test.

**Ruled out** (the design's section 13):
- people, bonds, options, crypto, futures and forex;
- brands, former names and misspellings;
- searching a provider while typing;
- prices, or venue and country filters, in the list;
- a table or a schema version for it.

## D177 — World (WEI, GLCO, FX), designed: countries, commodities and currencies on one board (2026-12-23)

**Approved, all as recommended:**
[docs/godel-world-design.md](docs/godel-world-design.md). Planning only: no
code changes. World is item 7 of the priority-3 plan (D137), whose decisions
3 to 5 set its base: US-listed ETFs as stand-ins, from S3's sessions, and
FX from Massive's free Currencies plan.

**Found** (the design's sections 3, 4 and 8):
- **FTSE and MSCI disagree on South Korea,** which moved the two
  emerging-market funds about six points apart in 2026. One family for
  every region avoids it.
- **Distributions can't be left out.** Taiwan's fund paid 8 to 9% of its
  price on one day in December.
- **Tokyo's day shares about 40% of its hours with New York's,** London's
  about 81%, so a day here isn't the market's day.
- **One request brings many funds' distributions** (checked with one call).
  Its history goes back further than two years.
- **Not confirmed:** that the key covers FX. It needs the free Currencies
  plan first, then three calls.

**Decided** (the design's section 13):
1. **51 funds,** one per country or commodity: what Godel shows, and any
   other country whose fund averaged 1,000 trades a session. Thinly traded
   rows are marked.
2. **The regions** are MSCI's: `ACWI`, `EFA` and `EEM`.
3. **Changes count distributions,** as cash, not reinvested.
4. **World's own Fetch** gets the sessions its changes need. A missing one
   shows "—", never a nearer session's change.
5. **The two-year backfill** is a button that starts it on Movers. The
   52-week column waits until at most 5 of the year's sessions are missing.
6. **A click on a row** fills a card about the fund; a double click opens
   Prices, and G once it's built.
7. **No map:** the change cells are tinted, with edges that widen by the
   square root of the column's sessions.
8. **FX:** 13 currencies in the matrix, without the ruble, and 15 more for
   the converter and a local-currency view, always crossed through USD.
9. **FX closes** go in the outside-series store, with a `merge`. No schema
   step.
10. **The key's coverage:** the maintainer adds the Currencies plan and
    allows four calls. If it isn't covered, FRED's H.10.
11. **A read command,** `python -m quant_hub.world`, read only.
12. **Two pull requests,** each on the maintainer's go: the board, then FX.

**Ruled out** (the design's section 14):
- the indices and futures themselves, for now: Massive's free Futures and
  Indices plans are noted for a later decision;
- live prices;
- averages or indices of our own, which Massive's terms bar;
- editing the list on the page.

## D178 — SECF (Find), built: a ticker or a name in Ctrl+K, and every page for it (2026-12-23)

Built as D176 approved. The differences are in the design's section 15
([docs/godel-secf-design.md](docs/godel-secf-design.md)).

**What it does:**
- Ctrl+K searches the 40,026 names in the stored lists as you type, and
  lists each name with the page Enter opens, then its other pages.
- "msft fa" opens Financials on MSFT. Tab lists a name's pages.
- Every command, code and "Guide: …" entry is still there.
- One new command, **"Fetch the ticker lists"**: the SEC's two maps, two
  requests. Nothing else in Ctrl+K fetches unless its row says so.

**Both faults of the old box are fixed,** each with its test: Enter on a
highlighted row runs it once, and each of the 24 codes opens its own page.

**Decided while building:**
1. **The box drives Qt's completer** (`setWidget`) and isn't handed to it
   (`setCompleter`). Handed over, Qt makes the first row starting with the
   text the current one, in the same case, so "S" and Enter could run
   another row than the first.
2. **Prices, Return histogram and Regression read their list of stored
   series again when it lacks the symbol asked for,** since its bars may
   have been synced after. The Dashboard remembers the symbol until its
   list arrives.
3. **BRK.B now works on every page that asks the SEC's map,** typed or
   opened: `FundamentalsService` tries the ticker as given, then the SEC's
   spelling.
4. **`Core` gains `names`,** the service. An extension's own commands are
   found as before. Its pages aren't offered for a name (D176).

**Measured** on the stored lists, a scratch copy:
- a search: 2.1 ms a keystroke (median), 4.8 at worst; the design's
  prototype took 2.2 and 3.4;
- the first build: 160 ms, on the worker; a check that finds nothing new,
  2 ms;
- the 500 most traded tickers, typed: each is the first name listed.

**Not built,** as D176 ruled out: people, bonds, options and currencies;
brands and misspellings; prices in the list; a new table.

## D179 — World, the board, built: countries, regions and commodities (2026-12-24)

The first of D177's two pull requests, built as approved. The differences
are in the design's section 16
([docs/godel-world-design.md](docs/godel-world-design.md)). FX is the
second, and isn't built.

**What it does:**
- **The World page** (Ctrl+K WEI, GLCO): 37 countries and regions and 14
  commodities, each through a US-listed fund. Each row has its close, its
  change over a day, a week, a month and the year to date, and its place
  in its 52-week range.
- **Its own Fetch** gets the splits, the sessions since the last stored,
  the older ones the changes run from, and the 51 funds' distributions in
  one request. The two-year backfill stays Movers'.
- **`python -m quant_hub.world`** prints the same board, text or `--json`,
  from the store only.
- **No schema step:** S3's tables and the dividends table.

**Decided while building:**
1. **A missing anchor's message is always true:** Fetch asks for the
   anchors of the session on screen too, inside the plan's two years.
2. **Lone sessions are new to the store,** and two pages assumed none. The
   Heatmap now moves its weights only from a session in the week up to the
   report date, else it says they're as filed. Holders' split check cuts
   where a session between two is missing. Each has a test.
3. **`DataTable` cells can have a fill,** drawn by a delegate, since the
   theme's cell style hides an ordinary background. A test reads the
   pixels. Tables without fills are drawn as before.
4. **`Page.show_code`:** a page that several codes share opens on the part
   the code names. Other pages do nothing with it.
5. **The fees** run to 2.6% a year, for Teucrium's soybean fund, not the
   design's 1.2%.

**Measured** offscreen, on a year of made-up sessions: the board reads and
draws in 0.12 s.

**Not verified:** a fetch against Massive itself. The tests use fakes. The
one-request distributions were checked with one real call on 2026-12-23.

## D180 — The Screener's data (EQSa), built, and one market cap for the app (2026-12-24)

The first of D175's two pull requests, built as approved. The differences
are in the design's section 17
([docs/godel-eqs-design.md](docs/godel-eqs-design.md)). The page, EQSb, is
the second, and isn't built.

**This amends D142's market-cap rule** (Review C in
`data/market_summary.py`), for Movers, the Heatmap and the Screener alike:
1. **Diluted shares stand in** where the cover page's count is split by
   class and so in no frame, only when EPS × shares is between half and
   twice net income. The cap is marked "≈".
2. **Listed notes and preferreds aren't share classes,** by their names,
   among one company's several tickers.
3. **Two classes priced within 1.5 times of each other** each show the
   whole company's cap, marked. Priced further apart, neither has one.
4. **No cap after a reverse split** until a count dated after it.

**What it does:**
- **Movers and the Heatmap** show the new caps, after the next "Fetch
  latest". Rules 2 and 4 don't wait for it.
- **`data/screen.py`:** P/E, P/S, P/B, P/CF and revenue growth for every
  listed company, each missing value with its reason, and the filters.
- **`services/screener.py`:** the screen from the store, and two fetches.
  "Fetch fundamentals" is 118 frames and the industry codes. "Fetch cash
  flows" is one request for each figure the frames can't settle.
  **Neither has a button until EQSb.**
- **Schema v24,** after a backup: `sec_frames.start`, `sec_company_facts`
  and `filer_industries`.

**Decided while building:**
1. **Movers' "Fetch latest" fetches the stand-in's 32 frames too,** about
   7 s a week. Nothing else in the app could until EQSb.
2. **A stand-in has no cap when a forward split comes within 100 days
   after its period.** The filing may already count the split, and a frame
   has no filing date to say so. One company today.
3. **An old session uses the count of its own time,** the newest on or
   before it. D142 used the newest whatever its date.
4. **A cover page that says zero shares is a blank.** It gave a $0 cap.
5. **"Fetch cash flows" skips what no cell would show:** companies without
   a cap, and banks' cash flows.
6. **Movers' Name column has a least width,** 90 px. With a sector on
   every row it shrank to 30 px in a 1,280 px window; the table now
   scrolls sideways there.
7. **An answer with no figures is recorded** for that period end, so it
   isn't asked again until the company's next quarter. An empty answer
   never replaces stored figures: that step fails, and says so.

**Measured** on a scratch copy of the store, session 2026-12-03:
- **Market caps:** 3,979 of 5,533 stocks and ADRs before, 4,407 after. 535
  appear, 225 of them $2B or more. 107 disappear: 105 for a reverse split
  (the largest $224M), and 2 that read $0. In the S&P 500's 503 tiles, 416
  before and 461 after; none is lost.
- **Coverage by market cap,** from the frames: P/E 86.6%, P/S 87.9%, P/B
  93.0%, P/CF 27.9%. After the second fetch: P/E 88.8%, P/CF 84.3%.
- **Against Financials' figures,** 90 sampled companies: revenue within 1%
  for 76 of 77, net income within 0.8% for 73 of 75. The design's sample
  had none further off. The two are 2.2% and 10.5% apart. In the first,
  Financials' fourth quarter includes minority interests and the frames'
  sum doesn't. In the second, the company tagged one quarter twice, with
  two values.
- **Time:** the frames and codes take 27 s, the cash flows 3,442 requests in
  10.8 minutes, none failed, and the screen opens in 3.4 s on the worker.
- **The store** grows from 35 to 85 MiB with both fetches. The step from
  v21 to v24 took 0.3 s: the backup equals the original, the integrity
  check passes, and no table lost a row.

**Open, for EQSb or after:** 302 companies have no P/CF even after the
second fetch, 81 of them $2B or more. Over half lack a quarter on D135's
route, which Financials takes too: its restatement check can refuse one
because a half-year figure was refiled $1M different. The year plus this
year's year-to-date figure, less the year-ago one, would settle 179 of the
302. It's within 1% of the present route for 1,734 of the 1,746 companies
where both work. D175 chose Financials' route, so nothing was changed.

**Not verified:** the two fetches in the app itself, since no button runs
them yet. They ran through the service, against the SEC, on the copy.

## D181 — The Screener page (EQSb), built (2026-12-24)

The second of D175's two pull requests, on D180's data. The differences are
in the design's section 18
([docs/godel-eqs-design.md](docs/godel-eqs-design.md)).

**What it does:** the Screener page (Ctrl+K EQS), after the Heatmap.
- **Filters** on market cap, P/E, P/S, P/B, P/CF, growth and sector, applied
  as they're typed. The line above the table says how many match, and how
  many a missing value left out, by reason.
- **The first 500 matches,** sorted by any heading clicked. Hovering a ratio
  shows the figures summed; a double click opens Description.
- **Saved screens,** in the state store, and the last filters remembered.
- **The export:** every match as CSV, or as JSON with each value's figures.
- **The two fetches,** as buttons and in Ctrl+K.

**Decided while building:**
1. **An invalid box changes nothing:** it's outlined, the line says why, and
   the table keeps the last filters. A half-typed number shouldn't empty the
   table.
2. **The count is of every listed stock,** so the ones without a market cap
   are counted as left out, not dropped unseen.
3. **In the CSV a missing value and an "n/m" are blank.** The JSON has the
   reason.
4. **The page reads the store each time it's shown,** since Movers may have
   stored a session. An unchanged store costs nothing.

## D182 — The Screener's second way to twelve months of cash flow (2026-12-24)

**This amends D175's first answer,** and settles what D180 left open. D175
took trailing cash flow from the companies' own filings by Financials' route
(D135): four quarters, with a restatement check. That left 302 companies
without a P/CF, 81 of them $2B or more, because it needs every year-to-date
figure of both years, and its check refuses a quarter over a revision of any
size.

**The second way needs three figures:** the last fiscal year, plus this year
to date, less the same months a year before. The derivation, the periods
that must line up and the limits are in `data/screen.py`, section 4.

**Decided:**
1. **The way that reaches the newest day is used,** and Financials' route
   when both end on the same one, so the two pages agree there. The brief was
   a fallback only, changing no figure already shown. The maintainer chose
   the newer sum once the 12 companies below turned out to be months behind.
   A sum refused for its revisions leaves the older figure, dated in Notes.
   Financials itself doesn't change.
2. **The newest version of each figure is used.** When the year-ago months
   are revised, the next annual report leaves the year alone in 60% of past
   cases, so the newest version is the exact one more often than the
   version the year was filed beside (60% against 5%).
3. **A revision sets the doubt:** how far the rest of last year, the year
   less those months, has moved since the two were last on one basis. If
   only one was refiled that's the difference between its two versions. If
   both moved in step it's near zero.
4. **Up to 1% of the sum it's shown, to 10% marked "check P/CF", over 10%
   refused.** On 10,891 past sums, each against the same sum once the next
   annual report had revised the year, 0.7% were over 10% off with nothing
   revised, 2.7% with a doubt up to 1%, 4.5% to 10%, and 37.4% beyond.
5. **It's not a strict bound.** It holds when the year's own revision is
   between nothing and the months' one, and the error stayed within it for
   78% of past revisions. So the limits rest on the measured errors.
6. **A year-ago figure first filed after the year is marked too:** there's
   no earlier version to compare, as in a company's first year of 10-Qs.
   Such past sums were over 10% off 3.0% of the time.
7. **The hover text and the JSON name the way used** and list the periods
   summed. An "n/m" says so too.

**Fixed with it:** the hover text and the JSON listed every figure behind an
own-filings sum with a plus, though a derived quarter subtracts one. For
1,736 of 1,753 P/CFs the list didn't add up to the figure. The ratios were
right.

**Measured:** 78 companies gain a P/CF, 42 of them $2B or more. LLY and PEP
are the largest. 66 more turn from missing to "n/m". 23 of the 78 are marked,
and 34 are refused, 2 of them $2B or more. P/CF covers 87.0% of market cap,
from 84.3%.

**17 companies' figures moved to a newer twelve months.** They include the
12 D180 found over 1% apart, whose older figures stopped in March or April,
or at their last fiscal year. DOW's P/CF goes from 10.3 to 4.6, and FDXF's
from 119.1 to "n/m". Nothing else that was shown changed. The tables are in
the design's section 19
([docs/godel-eqs-design.md](docs/godel-eqs-design.md)).

**Open: the second cash-flow tag isn't read.** Of the 32 companies of $2B or
more still without a P/CF, 13 (BDX, GEHC and XPO are the largest) file their
cash flow as "continuing operations", and that tag alone settles all 13. The
other 19 have no annual figure under either tag: 17 first filed a cash flow
in 2026.

## D183 — G (Chart), designed: one stored security as daily candles, with indicators (2026-12-24)

**Approved, all as recommended:**
[docs/godel-chart-design.md](docs/godel-chart-design.md). Planning only: no
code changes. G is item 8 of the priority-3 plan (D137), which settled what
it shows: daily candles with volume, a log or % axis, range presets, moving
averages, Bollinger bands, RSI and MACD.

**Found** (the design's sections 4 to 6):
- **Software disagrees on an EMA's first value.** TradingView starts from
  the first close, TA-Lib from the first n closes' mean. On SPY that moves
  MACD by $1.31 at bar 34 and $0.02 at bar 90, where it's typically $5.
- **Dividends move the indicators a little.** On SPY's last two years, RSI
  differs by at most 1.8 points between traded and adjusted prices.
- **Drawing only the candles in view** takes 2 ms at 5,040 bars, against 13
  for pyqtgraph's own example (a prototype, offscreen, on made-up prices).

**Decided** (the design's section 9):
1. **It opens on** a year of traded prices, with volume and the 50- and
   200-day simple averages. The rest is off until turned on, then
   remembered.
2. **Adjustable:** three averages, each simple or exponential, 2 to 400
   bars. Bollinger (20, 2), RSI (14) and MACD (12, 26, 9) are fixed.
3. **Days too narrow to draw** (under about 3 px) become weekly candles,
   then monthly, and the subtitle says so. The indicators stay daily.
4. **The wheel zooms over the chart,** a drag pans, and a double click goes
   back to the preset. Every other chart stays view-only.
5. **The Dashboard keeps its explorer,** with "Open in Chart". Markets',
   World's and Ctrl+K's chart links open Chart.

**Settled in the design:**
- **Indicators run on the whole stored history,** on the basis drawn, then
  are cut to the view. An EMA and Wilder's averages start from a plain
  mean, and Bollinger's deviation divides by n.
- **The axis has a slot a session.** A missing day is an empty slot, and an
  unadjusted split is marked, not repaired (D57).
- **The % axis** counts from the close before the first session in view, as
  Prices does (D133), and works on a log axis too.
- **One pull request,** on the maintainer's go.

**Ruled out** (the design's section 10):
- signals and alerts on the chart, drawing tools and intraday bars;
- other chart styles, and a second security;
- earnings and dividend marks, for now.

## D184 — AL (Alerts), designed: your own levels, checked every day (2026-12-24)

**Approved, all as recommended:**
[docs/godel-alerts-design.md](docs/godel-alerts-design.md). Planning only:
no code changes. The priority-4 plan (D144) had left AL out because the
desk is daily. This adds it, on that daily clock.

**Found:**
- **The free data makes it a morning-after alert.** A day's bar comes from
  8:15 PM New York, and its high and low say a level was touched, not when.
- **Nothing fetches the market summary on a schedule.** It comes only from
  a button on Movers or World.
- **A Windows notification can be sent from the scheduled run with no new
  dependency,** but Windows accepts one without an error even when
  notifications are off, and delivers nothing.
- **Closed and touched differ.** On SPY since August 2021, with a level 5%
  below each day's close, 48% of first touches also closed below that day.

**Decided** (the design's section 10):
1. **The first conditions:** a price, a day's move and a date.
2. **A price alert means the close** unless you say touched.
3. **With the app closed, a Windows notification.** The run asks Windows
   first, and says when notifications are off.
4. **A met alert notifies once, then stays** on the page and in `/morning`
   until you answer: acted, kept it (with a reason), or dropped.
5. **A routine may add an alert** from an exit you state in `/consider`,
   on your OK of the exact line.
6. **No live checks** through TWS.

**Settled in the design:**
- **Three states:** watching, met, not checked. An alert that couldn't be
  checked says so and since when, and `desk status` calls it a problem.
- **The daily run fetches the splits and each new session** while a price
  or move alert is on, as its first step: two requests, and 1.2 MB a
  session in the store and in each copy of it.
- **Levels are prices as traded** (D38), on the scale of the day they were
  set, moved by splits (D142's rule) and not by dividends.
- **One event a crossing,** dated by its session. A changed level is a new
  alert, and both stay in the record.
- **Two pull requests,** each on the maintainer's go: ALa (the checks, the
  store, the run, the command) and ALb (the page, the notification, Find
  and the routines).

**Ruled out:**
- orders, and any word on what to do;
- email, text messages and push services;
- alerts a model sets;
- a process that watches all day, and any automatic reconnect.

**Later, if wanted:** a fall from a high, a moving-average cross, and
volume against its average, which need each ticker's own history.

## D185 — Chart (G, GP), built (2026-12-24)

D183's design, built as approved in one pull request. What was measured and
what differs is in its section 11
([docs/godel-chart-design.md](docs/godel-chart-design.md)).

**What it does:**
- **The Chart page** (Ctrl+K G, GP): one stored security's daily candles
  over volume, with three averages, Bollinger bands, RSI and MACD. The
  wheel zooms, a drag pans, and a double click goes back to the window.
- **The links:** World's double click, Markets' button, the Dashboard's
  new one, Description's, Prices' and Ctrl+K's "Chart MSFT" open it.
- **No new dependency, table or fetch.** It reads the store only.

**How the code fits together,** in reading order:
1. `data/indicators.py`: each formula derived, on an array of closes.
2. `data/chart_bars.py`: bars on slots, and weeks and months from days.
3. `gui/charts.py`'s `CandleChart`: every wheel notch, drag, window and
   resize ends in `_refit`. It picks the candle's unit, hands the candles
   in view to their item, and fits each pane.
4. `gui/pages/chart.py`: the inputs, one background job, and the words.

**What it assumes:**
- **A stored bar is one NYSE session.** A bar on a closed day gets its own
  slot. Before 1998 the calendar isn't modelled, so a gap there is unseen.
- **Bars are in order, one a day,** as the store guarantees.
- **The source adjusted for splits.** Massive and IBKR do. A gap that looks
  like an unadjusted one is marked, never repaired (D57).
- **The indicators count stored bars,** so one after a missing day treats
  its two neighbours as adjacent.

**Decided while building:**
1. **Lines are 1 px over weekly and monthly candles,** 1.5 px over daily
   ones. Qt strokes the wider line much more slowly, which made a step 56 ms.
2. **A refit reads the bar under the pointer again,** rather than the last.
3. **One copy of the series-picking code** for Prices, Return histogram and
   Chart, in `gui/pages/base.py`.

**Measured** on the finished page, with every pane on: a zoom step takes 17
to 27 ms from two years to twenty, at 1280 and 1920 px.

**Not verified:** the feel of the wheel and the drag under a real mouse, and
the speed on a high-density screen.

## D186 — The Screener reads cash flow's second tag (2026-12-24)

**This settles what D182 left open.** The Screener read only the first of
the two cash-flow tags Financials has. Some companies file the second,
`NetCashProvidedByUsedInOperatingActivitiesContinuingOperations`, and no
total. The rules and the math are in `data/screen.py`, section 4.

**Decided:**
1. **Only where the first tag gives nothing to show:** no twelve months, or
   none to within 400 days, as when a company changed tags. No figure shown
   before changes.
2. **All twelve months come from the second tag,** by D182's two ways. The
   two tags' figures are never added.
3. **It's asked for one company at a time,** in "Fetch cash flows", right
   after a first tag that didn't settle it. That's 282 requests more on a
   first press, 3,724 in all. Asking everyone up front would add 3,027.
4. **A company whose frames lack the first tag is asked for the second
   alone.** Asking for the first would find nothing. D182 didn't count these
   98: their P/CF read "aren't tagged".
5. **Notes says "P/CF: continuing operations",** and the hover text and the
   JSON say that discontinued operations are left out. That part was over
   10% of the figure for 15 of the 44 companies in their last fiscal year:
   45% for JCI, 24% for BDX. It isn't "check": the figure isn't in doubt.

Financials doesn't change.

**Measured:** 44 companies gain a P/CF, 25 of them $2B or more. JCI, BDX,
GEHC, DOV, DRI and DLTR are the largest. 18 more turn to "n/m". P/CF covers
87.6% of market cap, from 87.0%. The tables are in the design's section 20
([docs/godel-eqs-design.md](docs/godel-eqs-design.md)).

**Open:**
- **An older figure under the first tag still beats a newer one under the
  second,** for 2 companies. PNR's P/CF would go from 14.4, to March, to
  15.6, to September.
- **11 of the 25 large companies' cash flows stop before their other
  figures:** ten at the last fiscal year, CR's in March. GEHC and XPO are
  the largest. Their annual reports use the second tag and their 2026
  quarterly ones the first. Notes dates them.
- **XOM still has no P/CF.** It files under a new CIK, which has no annual
  report yet.

## D187 — Alerts' checks (ALa), built (2026-12-24)

The first of the two pull requests in D184's design
([docs/godel-alerts-design.md](docs/godel-alerts-design.md)): the checks,
the store, the daily run, the command, `desk status` and `/morning`. The
page and the Windows notification are the second, ALb.

**What it does:** you set a price, a day's move or a date with your reason,
from `python -m quant_hub.alerts`. The daily run checks it first, before the
claims and the snapshot, and `/morning` starts with what's met and what
couldn't be checked.

**How the code fits together,** in reading order:
1. `data/alerts.py`, pure: a condition, the level across splits, which
   sessions are due, and `replay`.
2. `storage/alerts_store.py`: `alerts` and `alert_events` (schema v25).
3. `services/alerts.py`: fetches the sessions, replays, keeps what's found.
4. `alerts.py`, `snapshot.py` and `services/desk_report.py`: what you see.

**The math:** with an alert set on day `b` at level `L`, session `t` is
judged against `L × Π from/to` over the splits executed after `b`, up to
`t`. The tests check on 200 simulated price paths that this gives the same
days as a fixed level on split-adjusted prices.

**Threading:** a check runs on its caller's thread, which is a command's
own here. The app and the daily run are two processes on one file, so a
check is written only if the alert is still as it was read. The one that
finishes second writes nothing.

**What it assumes:**
- **Massive's grouped day is the session.** A ticker missing from it didn't
  trade.
- **The split list is complete once fetched after the close.** A gap the
  size of a split with none listed still counts, and says so.
- **A CIK is the company.** Funds and other tickers without one can't be
  caught changing hands.

**Decided while building:**
1. **Sessions before today only.** An alert is "not checked" when a session
   before today went unjudged, as `desk status` counts it. Tonight's is
   tomorrow's run's.
2. **The run also fills the gaps** among the last 40 sessions back to the
   first stored. Movers' "Fetch latest" starts from the newest stored, so
   it would otherwise step over what the run skipped.
3. **A day with no rows is skipped only once a later session has some.**
   Until then it may not be published yet. The check says it skipped one.
4. **A day's move needs the session before.** Without it, the last close on
   file could be weeks old, and its drift would read as one day's move.
5. **A day's move can be met several times.** One answer covers them all.
   Past its end date, it ends with that answer.
6. **The agent's allowed commands don't change.** The design let a routine
   run `alerts list` without asking. `desk status --json` already carries
   the alerts, so nothing was added to `.claude/settings.json`.

**Measured** on a scratch copy of a real store: the migration and start-up
took 0.3 s, and checking three price alerts over one session 0.07 s.
**Each session adds 1.20 MB,** about 300 MB a year, and each of the 14
daily copies carries it: about 4 GB more of copies after a year. A usual
day's step is two requests, 13 s; the first run, up to 41, 8½ minutes.
**Against Massive itself,** on a new store: four alerts set with two
requests, then two sessions checked with three, 51 s in all at the free
plan's pace. A second check asked for nothing.

**Not verified:** the scheduled daily run with alerts on, and a real split.
The tests stand in for both.

## D188 — Crypto daily prices, designed: Massive's free Currencies plan (2026-12-24)

**Approved, all as recommended:**
[docs/crypto-bars-design.md](docs/crypto-bars-design.md). Planning only:
no code changes. It settles the source that D137 left open.

**Found,** reading each source's own terms on 2026-12-24:
- **Massive's terms plainly allow all four uses:** storing the bars,
  showing them to you, computing from them, and an AI agent reading the
  results for you. They bar sharing and training models. The data goes
  within 30 days of the plan ending.
- **Coin Metrics' 16:00 New York rate** reaches back only seven days for
  free. Its one price a day at midnight UTC goes back to 2010 for Bitcoin,
  on a Creative Commons license whose version its page doesn't name.
- **Coinbase's terms** bar any use tied to running AI. Kraken's pages
  disagree with each other. CoinGecko's copies must be refreshed daily.
- **The closing-time table can't say "midnight at the end of the day".**
  Entered plainly, Regression would correct with the wrong neighbouring
  day: 1.09 for a true β of 1.20 on made-up prices, against 1.22.

**Decided** (the design's section 9):
1. **The source is Massive's free Currencies plan:** two years of daily
   candles with volume. The maintainer adds it to their account first.
2. **A crypto day ends at midnight UTC,** the source's own daily bar.
   Regression adds the next day's stock return, as R1's rule does.
3. **It's fetched on request,** with "Sync crypto…", not by the daily run.
4. **Three calls are allowed,** once each, when the plan is on the
   account: BTC-USD's two years by day, two of its days by hour, and the
   list of pairs.

**Settled in the design:**
- **Its own source name, `massive-crypto`,** so its bars can be removed
  alone. It isn't offered under "Prices from".
- **A year is 365 days** where the dates in use include weekends, else 252.
- **Prices and Chart expect every calendar day** of a crypto series.

**Ruled out:** intraday prices, valuing crypto holdings, alerts on crypto,
and joining two sources into one history.

**Not verified:** Massive's crypto data. Its docs say the day ends at
midnight UTC, but their sample reply starts at midnight New York. The
three calls settle it, and the second decision is read again if they
disagree.

## D189 — The gjr voice: GARCH with bad news and fat tails (2026-12-24)

**Approved, all as recommended:** section 6 of
[docs/gjr-garch-study.md](docs/gjr-garch-study.md). Over the US market since
1928, on two years of data at a time, GJR-GARCH with Student-t errors beats
the `garch` voice by 3.8 ± 1.5% on the desk's own scores. The gain is in
volatility and the deepest fall, hardly in returns.

**Decided:**
1. **A new voice, `gjr`, version 1, beside `garch`.** Its record starts now.
2. **`garch` doesn't change:** same name, version and claims, so its record
   keeps its meaning and it stays the control.
3. **`gjr` proposes holding.** The study tested claims, not a rule for
   scaling risk.

**How the code fits together,** in reading order:
1. `models/gjr_garch.py`: the math, the fit, the simulated days, and
   `GJRFit.refusal`, which says when a fit is no use.
2. `models/voices.py`, `gjr`: fits the book and SPY, simulates 20,000 paths
   of 252 days for each, and reads every claim off them with `path_claims`,
   as the regimes and the bootstrap do.
3. `services/desk.py`: one name in `VOICES`. The record, the scorecard, the
   page and the routines read voices by name, so they needed nothing.

**The same inputs give the same claims.** The fit has no randomness, and
each target's paths come from a new generator with the desk's fixed seed.
So the book's claims don't depend on whether SPY was priced.

**What it assumes:** one set of parameters for the two years, no drift, no
jumps, and an error that's symmetric within a day. The skew over weeks comes
from bad days raising the days after.

**Settled while building:**
1. **Three kinds of fit make no claim:** one that didn't converge, one whose
   persistence is above 0.9995, so it has no long-run level, and one whose
   errors have almost no variance (ν at its floor). In the study that was
   4.4% of days, nearly all for persistence, and `gjr` gained little there.
   The other days alone give the same result: +3.9 ± 1.4%.
2. **Two bounds are ordinary answers, and only noted:** α = 0, up days add
   nothing (67% of the study's fits), and ν above 200, errors as good as
   normal (10%). Both still beat GARCH(1,1). Refusing α = 0 would have
   silenced the voice two days in three.
3. **A year of history is enough,** the 250 sessions every voice asks for.
   The study run again on 250 gives +4.1 ± 1.6%.
4. **If only SPY's fit is unusable,** only SPY's claims are left out.
5. **The voice states its two weaknesses each time it speaks:** its best 1 in
   20 over 21 sessions was beaten 12.6% of the time, not 5%, and it was
   tested on the market alone, never on a single stock or a portfolio.
6. **The Desk page's voices table grows with the voices.** It showed five
   rows, so the last ones needed a scroll.

**Measured,** on a scratch copy of a real store:
- **`garch` and the other four voices are unchanged:** all 80 of their
  outputs, on the 16 stored books, are the same byte for byte.
- **A take goes from 3.9 s to 5.0 s,** of the daily run's 30 minutes. It has
  two targets, the book and SPY, whatever the number of holdings. A what-if,
  two books, goes from 7.1 s to 9.3 s.
- **The voice is the study's model:** on 160 of its days (three refused) the claims agree
  within the simulation's noise.

**What to expect:**
- **A silent day is a problem in `desk status`,** as for any voice, and it
  exits 1. The study's refusals came in spells: two weeks was typical, and
  one lasted 18 months. None of the 16 stored books was refused.
- **A what-if on a snapshot taken before this** lists `gjr` among the voices
  that differ from the stored claims, because it wasn't there.

**Not verified:** whether it helps on a portfolio or a single stock, which
its record will show, and the scheduled daily run with it.

## D190 — Alerts' page, notification and routines (ALb), built (2026-12-24)

The second and last of the two pull requests in D184's design
([docs/godel-alerts-design.md](docs/godel-alerts-design.md)). D187 built the
checks.

**What it does:**
- **The Alerts page** (Ctrl+K: `AL`, or "msft al" for the form on MSFT):
  what's met, with your reason and three answers; what's watched, and how
  far off; the form; the history; "Check now".
- **A Windows notification** from the daily run, with the app closed.
- **The count** of met and unchecked, beside Alerts in the sidebar and in
  the status bar.
- **`/consider`** offers an alert for an exit you state. **`/review`** sets
  each met alert beside your next trade in that name.

**How the code fits together,** in reading order:
1. `services/notify.py`: asks Windows whether notifications are on, and
   shows one, through the PowerShell that ships with Windows.
2. `services/alerts.py`: `check` is now `plan()`, the requests, then
   `judge()`, the check on what's stored. The daily run does both at once.
   The page does a request a task.
3. `gui/pages/alerts.py`: the page.
4. `events.py`, `gui/main_window.py`, `gui/sidebar.py`,
   `gui/status_bar.py`: the count.

**Threading:** each read, write and request is a job on the one worker, so
"Check now" holds the other pages up for one step at most. The wait
between requests is a timer. Each session is stored as it comes, so stopping
or closing the app loses nothing, and the next check carries on.

**What it assumes:**
- **Windows accepting a notification isn't you seeing it.** Do not disturb
  can keep it in the notification center. The page and the run say
  "couldn't be shown" only when Windows says so, or can't be asked.
- **The daily run is another process,** so the window rereads the count from
  the store every 10 minutes. It fetches nothing.

**Decided while building:**
1. **One notification a run,** naming up to three alerts, then "and N more".
   A bad day is one message, not ten.
2. **One that couldn't be shown is tried again** by each run until you
   answer. "Notifies once" (D184) means once shown.
3. **The run says when it couldn't show one,** as a note and not a failure:
   the alert was checked, and it's in `desk status`.
4. **No registry entry.** The design had the switch add one, so that the
   notification says "Quant Hub". It isn't written: it says "Windows
   PowerShell" until the maintainer chooses otherwise.
5. **The switch is Quant Hub's own,** in its saved view state, on by default.
   Nothing in Windows is changed.
6. **"Nothing is checking these"** shows when no daily run is recorded since
   the last session, the rule `desk status` uses.
7. **A routine never suggests a level.** `/consider` offers an alert only
   for a price, a move or a date the user gave, and adds it on their OK of
   the exact line. It's still asked for: `.claude/settings.json` is
   unchanged.

**Rendered** at 1920 and 1280 px with Windows fonts, on a made-up store. The
form stays beside the table at both.

**Not verified:**
- **A notification appearing.** Windows was asked, read-only, on one
  machine: notifications are off there. The tests stand in for Windows.
- **The scheduled daily run** showing one, or running while signed out.

## D191 — Debts beside your book, part one: the math, the store and the command (2026-12-25)

The first of the two pull requests in the debts design
([docs/liabilities-design.md](docs/liabilities-design.md)). The maintainer
approved it on 2026-12-24 with every recommendation:
1. **Net worth** counts what a debt bought, when you give its worth.
2. **The routines read debts only if you turn that on** in the profile.
3. **The growth hurdle shows** beside the plain one.

**What it does:** `python -m quant_hub.liabilities` keeps what you owe and
sets paying it down beside the alternatives.
- `add`, `update` and `remove` keep the debts. They ask for the figures one
  by one, so none is left in your shell's history.
- `list` shows each debt, what paying it down earns, and your net worth.
- `compare` sets an amount paid down beside the same in cash and in your
  book or SPY, a year on.

**Not built yet:** the card on Portfolio, Ctrl+K's "Debts" and the profile's
switch are part two. Until then nothing gives a routine or `desk status` a
debt.

**How the code fits together,** in reading order:
1. `data/liabilities.py`: one dated record of a debt, its checks, and the
   readers for typed text. A record prints as its number and day only.
2. `models/liabilities.py`: the math, each formula derived in the docstring.
   A loan month by month, the year's gain from paying down, the return and
   the mean investing has to beat, and a voice's chance of falling short.
3. `storage/liabilities_store.py`: one table, schema v26. No row is edited:
   the last typed holds.
4. `services/liabilities.py`: the debts beside Portfolio's own analysis and
   the desk's newest snapshot. It reads both and writes neither.
5. `liabilities.py`: the command.
6. `models/ledger.py`: `margin_lines`, what `cash_lines` leaves out.
7. `tools/holdings_scan.py`: the commit guard reads the debts' amounts too.

**What it assumes:**
- **One payment a month,** on the day of the month the balance was typed
  for. Interest runs by the month.
- **The return is certain only while you'd have carried the debt.**
- **What the interest saves you in tax goes onto the loan,** in both of the
  loans a comparison runs.
- **For the growth hurdle:** the borrowing stays in proportion to the book
  through the year, volatility is constant, and a loss brings no tax relief.
- **A Fidelity file leaves a margin loan out,** and an IBKR or generic one
  shows it as negative cash.

**What differs from the design:**
1. **The book is what you hold, before any margin loan,** however the loan
   is told. The design's leverage used Portfolio's Equity, which is after
   the loan in one of its three cases and before it in the others, so the
   same book read two ways. A borrowing book's volatility and claims are put
   on the same footing.
2. **A loan's last cents join its last payment.** A payment is rounded to
   the cent, so a 60-month loan would otherwise show a 61st.
3. **SPY needs its covariance with your book,** so its growth hurdle has its
   own formula, and Portfolio's Benchmark must be SPY.
4. **Debts are ordered by what paying them earns over the next 12 months,**
   so one with no interest yet comes later.
5. **What a debt bought stays in net worth once it's paid off,** until you
   remove the debt.
6. **An extension's voice is grouped apart,** as whether it claims a drift
   isn't known.
7. **The commit guard also catches whole dollars,** from $1,000 and not a
   round hundred, which any example might use.

**Nothing else changed.** On a scratch copy of a real store, with the
network blocked and three made-up debts entered, a debts-free run, this one
and the version before it gave the same Portfolio analysis, the same fresh
snapshot from six voices, the same scores and the same `desk status`, value
for value. The schema step backed the file up, lost no row, and changed
nothing when run again.

**Not verified:**
- **A real margin loan in a broker's file.** The three cases are tested on
  made-up files.
- **A lender's own statement.** Some count days, so an estimate can differ
  by a few dollars.
- **The command with real debts.** Every figure used was made up.

## D192 — What you've said on Description, and a link for halts, built (2026-12-24)

Godel's NOTE and HALT, by
[the last of Godel's design](docs/godel-last-design.md). The maintainer
approved that design on 2026-12-24, all as recommended: no notes, a link
instead of a halts page, and a calculator in Ctrl+K (D193, the second pull
request).

**What it does:**
- **"What you've said",** a card on Description under Price: your alerts on
  the stock and the decisions about it, newest first. Each has its day,
  where it came from, your words, and how it stands now. A row opens Alerts
  or the Desk.
- **"Look for a halt",** a button on Alerts. It shows only when an alert's
  stock had no trades, and opens Nasdaq's halt search in your browser.

**How the code fits together,** in reading order:
1. `services/said.py`, new: `about(ticker, alerts, decisions, today)` picks
   what's about the stock and words how it stands. It takes what the two
   services already return, and has no store of its own.
2. `services/description.py`: one more part, `said`. `app.py` hands it the
   reading, so Description doesn't depend on the desk.
3. `gui/pages/description.py`: the card.
4. `services/alerts.py`: `AlertView.not_traded`, and `how_it_ended`, moved
   from the page so both pages say it the same way.
5. `gui/pages/alerts.py`: the button.

**What it assumes:**
- **The same stock is the one Ctrl+K would find:** a share class with a
  dot, a dash or neither, and a warrant in either spelling. Among 13,285
  listed tickers, two pairs differ only by a small letter for a preferred
  share. Alerts don't cover preferreds.
- **A renamed company is two.** What you said under the old ticker shows
  under the old ticker.
- **"No trades" is what the last check said.** The button follows the
  reason kept with the alert, so it can't show before a check.

**Decided while building:**
1. **Nothing said is one line under the card's title,** so it costs little
   room on a stock you've never mentioned.
2. **A claim whose day has passed says "was due",** not "resolved". The
   Desk's record knows whether it was scored.
3. **An option's trade counts as its stock's.** The design didn't say.
4. **A failure to read them costs only the card.** The rest of the page
   shows, and the card says why.
5. **Your files in the state folder aren't read.** The app doesn't know
   they exist.

**Rendered** at 1920 and 1280 px with Windows fonts, on a scratch copy of a
store with made-up entries. At 1280 px the side column widens, as it did
before, so the card sits below the Open card.

**Not verified:** Nasdaq's search page from the app. The link was tested
with a stand-in for the browser.

## D193 — CALC, a sum in Ctrl+K, built (2026-12-25)

Godel's CALC, by [the last of Godel's design](docs/godel-last-design.md),
section 4, approved on 2026-12-24. It's the last of Godel's commands Quant
Hub rebuilds.

**What it does.** Text that starts with `=` is a sum: `=MSFT-10%` gives
396.00 on a close of 440.00, and says which day's close it is. Enter copies
the number. `CALC` types the `=` and lists the functions, which cover loans,
returns, break-evens and how many shares a loss allows.

**How the code fits together,** in reading order:
1. `data/calc.py`, new and pure: the grammar and its parser, the percent
   rules, the formulas, and `calculate(text, close_of, today)`. The math is
   in its docstring.
2. `services/names.py`: the closes come with the names, on the worker.
   `BarStore.last_closes` and `MarketStore.last_closes` read them.
3. `gui/command_search.py`: `rows_for` hands text with a `=` to the
   calculator before it searches anything.

**What it assumes:**
- **The last stored close is close enough** for a sum. It's never live, so
  the row gives its day and how many sessions ago that was.
- **Five sessions is the oldest close used.** Older, the price may have
  moved or the ticker may be another company's. The number is a judgment.
- **The newest close is the right one,** whichever source it's from: a
  market session or a stored series. Description reads it so too.
- **A percent after + or − is of what's before it,** as on a pocket
  calculator. The row spells it out.

**Decided while building:**
1. **It never runs text as Python.** A sum has at most 200 characters, 20
   levels and exponents to 100,000, and works in ordinary decimals, so none
   can take long.
2. **What could be read two ways is refused,** with both ways to write it:
   `rate(…)*12 - 5%`, a price less `regain(20%)`, and `200,000` inside a
   function.
3. **A bar synced while its day was still open isn't a close.** The store
   keeps such bars, and its coverage stops the day before. On a copy of a
   real store, six series ended in one.
4. **`rate` gives both answers when two fit.** Payments change sign at most
   twice, so there are never more (Descartes' rule).
5. **`CALC` is a row only for that whole word,** since a company has that
   ticker too. Its row comes second, as with any page's code.
6. **The answer comes first in its row,** so a long sum is cut at its end.
   The design had it last.

**Checked:**
- **The formulas:** 4,000 random loans solve the identity to 13 digits, and
  `rate` finds the same roots as numpy's polynomial solver in 1,500 cases.
- **The searches:** 451 without a `=`, on a copy of a real store, give the
  same rows as before. Opening the box takes as long as it did, 6 to 8 ms.
  Reading the names again takes the worker 15 to 60 ms more.
- **Rendered** at 1920 and 1280 px with Windows fonts.

**Not included:** memory, saved sums, taxes and currencies.

## D194 — A plain ticker opens its newest source (2026-12-25)

**Asked** after the review of everything since #92 (PR #117), which left it
for the maintainer. It changes D176's "Two sources for one symbol: the pages
get the first source listed".

**Why.** The first by name is IBKR. Where Massive's bars are stored too, they
usually reach later, so SPY opened on bars that stopped weeks before the
store's newest. The page showed the date and the source, so it was old, not
mislabelled. D138's rule, "whichever source reaches latest", was already the
one for the Earnings matrix, Dividends, Short interest and Description's β:
the same company could be read from one source there and another on Chart.

**Now** `newest_first` (`services/workstation.py`) orders the stored series:
by symbol, then the source reaching the latest day. The pages still take the
first listed, so it holds for Chart, Prices, Return histogram, Regression,
Ratio, Overlay, the Dashboard and Ctrl+K's own row.
- **The day decides, not the hour.** Two sources that reach the same day stay
  in the order of their names, as before.
- **A source you pick stays picked,** and so does the one a page saved.

**The cost:**
- **Less history by default.** Massive's free plan serves two years, and IBKR
  may hold more, so "5Y" and "All" can be shorter. The longer one is in the
  list.
- **The basis isn't weighed.** If the newest source has no adjusted prices, a
  page that computes returns uses its traded ones and says so (D38), even
  when the older source has adjusted ones.

**Ruled out:** joining two sources into one series, whose scales and
corrections differ; and choosing by length, which would open old bars again.

## D195 — The day's option chains on a schedule, without the app (2026-12-25)

Option chains were collected only when someone opened the app and
connected TWS (D63). Their quotes can't be fetched again later, so each day
that didn't happen is missing. In its first 19 sessions of collecting, one
real store got one snapshot.

**What it does.** `python -m quant_hub.chains` takes the watchlist's chains
with no window open, and a scheduler runs it twice a day. `desk status`
says which of the last five sessions are missing, and why the last run
failed.

**How the code fits together,** in reading order:
1. `data/trading_calendar.py`: `closes_at(day)`, 16:00 or 13:00 New York.
2. `services/chain_collector.py`: `window(now)` names the window that's
   open, `due` asks what it lacks, and `coverage` looks back.
3. `chains.py`, new: `collect_once` connects, collects each due symbol and
   says what happened; `main` builds the core and stores the run.
4. `storage/chain_store.py`: `chain_runs`, a row per run (schema v27).
5. `services/desk_report.py`: `chain_lines`, and `status`'s `chains` part.

**A program may now connect to TWS by itself, once.** The app still never
does, and nothing reconnects:
- Scheduling the command is the choice to connect, made once by the user.
- It tries one time. If TWS isn't there, or drops, the run ends and says
  so, and the next attempt is the scheduler's next run.
- It reads quotes. There's no order code to reach (hard rule 1).
- Logging in to TWS stays with the user; nothing here handles it.

**Two windows a day,** midday (09:45 until 45 minutes before the close)
and near the close:
- A missed run doesn't lose the day.
- The app follows them too. Connecting at 10:00 and again at 15:30 now
  stores two snapshots where it stored one.
- What reads the history by day, the Volatility Lab's premium history,
  already takes each day's first snapshot. So a day whose midday run failed
  is read near the close instead, at another time of day.

**What it assumes:**
- **The early closes follow a rule:** July 3, the Friday after
  Thanksgiving and December 24, when they're trading days. It gives the
  NYSE's published dates for 2024 to 2028. An unscheduled one would have to
  be added.
- **A minute a symbol,** so about ten fit between 15:45 and the close. The
  first real runs will measure it, and none is started after the close.
- **Client id + 100 is free.** TWS refuses an id already in use.

**Decided while building:**
1. **A gap is a note, not a problem.** Nothing can fill it, and the desk
   reads no chains, so `status` still exits 0.
2. **A symbol counts from its first snapshot.** Otherwise adding one would
   make the last five sessions look missing.
3. **A run with nothing due isn't stored,** and doesn't connect.

**Ruled out:**
- **Retrying until TWS answers:** that's reconnecting by another name.
- **Keeping one connection open all day:** two short ones collect the same.
- **ThetaData's free end-of-day chains:** its terms bar archiving.

**Not verified:** a run against a live TWS. The tests use a stand-in
broker.

**Not included:** volume, open interest, and whether a quote was live or
delayed. None is stored yet.

## D196 — Filing compare: what a company's newest report changed (FC, 2026-12-25)

**Asked** by the maintainer, who approved the five recommendations of
[the design](docs/filing-compare-design.md) (PR #114).

**What it does.** A company's newest 10-K beside last year's, or its newest
10-Q beside last quarter's: every paragraph added, dropped or reworded.
Sentences where only a figure or a date changed are counted apart.

**How it's built:**
1. `data/filing_text.py` reads a report's HTML into blocks: paragraphs,
   headings and table rows, with running heads and page numbers set aside.
2. `data/filing_sections.py` labels each block with its section. A label
   never decides whether text is compared, so a missed heading costs a label
   and can't hide a change.
3. `data/filing_compare.py` pairs the sentences of the two reports. The math
   and its limits are in its docstring.
4. `storage/filing_texts_store.py` keeps the labelled text (schema v28,
   `filing_texts`), and `services/filing_compare.py` picks the reports and
   fetches what's missing.
5. The page (`gui/pages/filing_compare.py`), "Compare" on Filings, and
   `python -m quant_hub.filing_compare`.

**The design's three fixes, all kept.** Each was written on the design's 45
companies, frozen, then measured on 16 others it had never seen (32
comparisons). "Flagged" is a sentence listed as added, dropped or reworded.

| Fix | Before, on the 16 | After |
|---|---|---|
| Ignore an exhibit's number | 5 exhibits flagged for a new number alone | 0 |
| Keep an accounting standard's number | 6 sentences that name another standard passed as "only a figure changed" | flagged, and all 6 rightly |
| Leave out headings and table rows that read like sentences | 646 of them flagged | 0 |

- **Flagged in all:** 15,590 before, 15,097 after (reworded 5,863 to 5,679,
  added 4,743 to 4,596, dropped 4,984 to 4,822). On the 45: 42,384 to 41,208.
- **What the third fix leaves out** was read, 150 headings and 150 rows. All
  were what they were called, but for about three bullets in bold, which
  are now kept.
- **Two changes came after the 16 had been seen,** so those counts aren't
  quite blind: that one for bullets, and matching two identical exhibit rows
  before ignoring their numbers.

**Edits planted in real reports,** with the finished code:

| Planted | 13 companies | The 16 unseen |
|---|---|---|
| A sentence added | 260 of 260 | 320 of 320 |
| A paragraph added | 260 of 260 | 320 of 320 |
| A sentence reworded, by one word or a third of them | 780 of 780 | 960 of 960 |
| A sentence dropped | 259 of 260 | 314 of 320 |
| A sentence split in two: left unflagged | 228 of 260 | 286 of 320 |
| No change but figures and order: wrongly flagged | 5 of 25,783 | 6 of 35,006 |

- **The six drops missed** on the 16 are said elsewhere in the report too.
- **Before the fixes,** the drops were 255 and 318, the splits 221 and 276,
  and the wrong flags 3 of 28,005 and 10 of about 38,100. The sentences to
  edit are drawn from those compared, so the draws aren't the same ones.
- **A report against itself** shows nothing, in all 29.

**What it assumes:**
- **The company's own last report is the right comparison.** Reports filed
  under an earlier registrant aren't looked for.
- **A 10-Q repeats itself by season,** so text already in the year-ago 10-Q
  or the last 10-K is counted, not listed. If either isn't stored, the page
  says more may show as new than is.
- **More words changed means more worth reading.** That's a rough order, not
  a judgement of what matters. The design's section 5 has how rough.

**Decided while building:**
1. **The text is stored as base64,** since the export writes every table as
   CSV and must read back exactly. It costs a third more: a 10-K averages
   166 KB (the largest 453) and a 10-Q 67 KB, so 20 companies are about
   11 MB, not the design's 7.5.
2. **A better reader reads again.** Each row has its reader's version, and
   one from another version counts as not stored.
3. **The change sits in the list's card.** In a card of its own, a 1280 px
   window put the side column between the two.
4. **A contents row without a link has none.** The prototype gave it the next
   row's, at times another section's: 10 wrong of 1,981 links on 305
   reports.
5. **Dropped sentences stay with their paragraph** when its other sentences
   were only cut differently.

**Checked:**
- **The upgrade** to v28, from v27, v26 and five older versions straight
  through, with the backup, and an export and restore of the table.
- **Fetched for real,** MSFT and AAPL: nine requests for the first company
  and seven for the second, then only the index on a second press. Each
  comparison took half a second or less. On the 61 companies tried, 0.2 to
  3.2 seconds.
- **Four section links on SEC.gov,** in MSFT's and AAPL's reports, open at
  the section.
- **Rendered** at 1920 and 1280 px with Windows fonts.

**Not included:** comparing tables, a line in the daily run about new
reports, and foreign filers (20-F, 6-K).

**Not checked:** no person has judged the flagged sentences. The design's
readers were models, and so was this build's.

## D197 — The idea record: do your stock picks beat the market? (2026-12-28)

**Asked** by the maintainer, who approved the five recommendations of
[the design](docs/idea-record-design.md) (PR #123). It has the math, the
simulations and what each choice rests on.

**What it does.** `python -m quant_hub.ideas` records an idea, a stock that
should beat or lag the market. You and an agent each forecast its return
over the market for 63 sessions, blind. The record says whether the leans
were right by more than luck, over every idea together. It never says buy
or sell.

**How it's built,** in reading order:
1. `data/ideas.py`: what an idea, a forecast and an outcome are, the window,
   and what may be typed.
2. `models/ideas.py`: the math, derived in its docstring.
3. `storage/idea_store.py`: three tables that are only added to (schema
   v29). An outcome keeps the closes it was read from.
4. `services/ideas.py`: `IdeaService` fetches closes, hides forecasts,
   resolves and counts.
5. `ideas.py`: the command. `snapshot.py` calls `resolve` after the desk's
   own.

**What it assumes:**
- **No edge means an average gain of zero.** So the no-edge middle is a
  little below zero, and a forecast of 0% is a small lean up.
- **Beta and the usual move hold for the window** as the year before had
  them. Both are fixed at the start.
- **On a day with no edge, the open ideas' combined gain averages zero,**
  whatever the stocks shared. That's what lets the test count days.
- **Prices come from one source an idea,** the one named when it's
  recorded, dividends included.

**Decided while building:**
1. **A session that's still open isn't read.** IBKR serves a bar for today
   before the close, and a beta would have taken it as a close.
2. **A stock can have a new idea once its window ends,** even while the old
   one waits for its result.
3. **A price source that fails or is offline never ends an idea.** Only a
   source that answers, without the stock's closes, can.
4. **`record --no-imports` gives no verdict.** It would be a second set of
   reads, and a second chance to find an edge that isn't there.
5. **The hint under a new idea can't be pasted as it is.** A forecast can't
   be changed, so an example's numbers must not become yours.
6. **`long` and `short` read as `beat` and `lag`,** and nothing longer does.
   A forecast file that says more is refused, with the words it may use.

**Ruled out:**
- **Counting each idea as one independent draw:** with no edge and every
  pick a beat, it finds one a quarter to a third of the time.
- **A verdict whenever you look:** more than one time in five.
- **Putting ideas in the desk's record:** the desk scores claims about what
  you hold, and an idea is about a stock you may not.

**Checked:**
- The false-alarm rate and the power, by simulation, in the tests.
- On real closes: an idea dated 2026-09-20, resolved now, gives the beta,
  usual move and result that a separate calculation gives.

**Not verified:** that anyone's picks have an edge. At five ideas a week the
first verdict is 38 weeks away. No real stock that stopped trading has been
resolved; the tests use a made-up one.

**Not included:** a page, a weekly routine, an agent that finds ideas, and
any order.

## D198 — Futures positioning, part one: the data, the math and the command (2026-12-28)

**Asked** by the maintainer, who chose it first from the feature map and
answered the three questions of [the design](docs/positioning-design.md)
(PR #112): options count, and the daily run keeps it current.

**What it does.** `python -m quant_hub.positioning` reads the CFTC's
Commitments of Traders for 50 futures markets. For each one it says which
side the speculators are on, where that stands in three years, what they
bought in a week, who holds the other side, and how concentrated it is. It
describes and doesn't predict.

**How it's built,** in reading order:
1. `data/positioning.py`: the 50 markets, and the math, derived in its
   docstring.
2. `providers/cftc.py`: one query a report, and the reply read column by
   column.
3. `storage/positioning_store.py`: one table (schema v30), a row a market
   and report day.
4. `services/positioning.py`: `PositioningService` fetches what changed, and
   reads the board.
5. `positioning.py`: the command. `snapshot.py` calls `daily` between the
   news and the store's copy.

**What it assumes:**
- **A group is who the CFTC says it is.** Moving a trader to another group
  shifts both with no trade made.
- **Speculators are leveraged funds or managed money.** A short isn't always
  a bet: many leveraged funds own Treasuries and sell futures against them.
- **A row that's out by more than 5 contracts is wrong.** Ten rounded figures
  can be out by 5; the most in 48,706 real rows is 4.
- **A usual week's count compares like with like.** Over the ten years, 44 to
  50 of the markets had a percentile (49 in the middle week), so the older
  counts can run slightly low.

**Decided while building:**
1. **The fetch keeps no record of itself.** It asks for rows changed at or
   after the newest change it holds. Asking again for that moment's rows,
   about 50, completes a report read while it was being posted.
2. **"The newest report" is each CFTC report's own.** Otherwise a day when
   only one of the two arrived would mark every market of the other as left
   out.
3. **The daily run waits for a first `--fetch`.** The first one is 16 MB and
   grows the store by 8 MB, so it isn't taken for someone who never asked.
4. **A failed fetch is a note, not a problem,** as the news is: the desk's
   record doesn't rest on it, so the run still exits 0. Positions over ten
   days old say so whenever you look.
5. **A "week" is 7 to 14 days.** After a longer hole there's no figure,
   instead of a month's buying called a week's.
6. **The table also keeps when the CFTC first posted a row.** That's the
   "published" day.
7. **A percentile is shown rounded up,** so the extremes are exactly the 1st
   to 5th and the 96th to 100th.
8. **A minus is a plain hyphen** in the command's text. An agent's console on
   Windows printed "−" as "?", which lost the sign.

**Ruled out:**
- **Counting reports instead of weeks:** 156 reports became 18 months when
  the CFTC went to two a week.
- **A count of extremes alone:** 6 of 50 sounds like news, and a usual week
  has 8.
- **The change in share as "what they bought":** in an expiry week it's
  partly open interest falling.

**Checked** on 2026-12-28, after a live fetch into a scratch store: all 50
markets' positions, open interest and shares equal the CFTC's own published
pages for December 21, and every percentile and week equals a separate
calculation.

**Not verified:** a live run on the schedule, a real revision arriving, and
the CFTC's limit for requests without a token, which it doesn't publish.

**Not included:** the page and its `COT` code (part two), signals, a desk
voice, and any order.

## D199 — Two scheduled jobs at once, and the daily run on a Monday (2026-12-28)

Two failures on the same day, both in the jobs that run without the app.

**1. Two jobs upgraded the store together.** The computer started late, so
the daily run and the option-chain job began at the same second. Both read
the store as v28, both copied it, and both ran the step to v29. The second
to finish crashed on a version already recorded, and took no chains. Its
message said the file was unchanged at v28, when it was at v29.

The cause: `prepare_store` read the version, and acted on it later, with
nothing to stop another program in between.

**What changed** (`storage/schema.py`):
- **The version is read again under the write lock.** `BEGIN IMMEDIATE`
  lets one program at a time hold it. The second waits, finds the file up
  to date, and goes on.
- **The lock is held from that read to the last step,** so there's one
  backup, and nothing is written between the backup and the upgrade.
- **An upgrade is all or nothing. This changes D36,** where each step was
  kept on its own and a failure left the file at the last good version. A
  file left halfway was no use to anyone: the new Quant Hub couldn't open
  it, and the old one refused it as newer. Now it stays as it was, and "the
  file is unchanged" is always true.
- **A wait has an end,** 60 seconds, and then says that another program has
  the file and nothing was changed.

Two jobs creating a new store together crashed the same way, and are fixed
by the same lock. So is a full disk, whose error was hidden by a failed
rollback.

**2. Every price request was refused on a Monday.** The last run had been
at the weekend, so what was missing was Saturday to Monday. Massive's free
plan refuses a window holding no published session (HTTP 403, "not on your
plan"), and one refusal fails the whole request, though the store had every
close there was. No snapshot was taken on 2026-12-14 or 2026-12-28.

**What changed** (`services/massive_source.py`): when no session in the
window has finished, it's asked for from its first trading day, which is
today, and a refusal of that already meant "not published yet". With no
trading day in it at all, nothing is asked. The rule is the NYSE's
calendar, not the weekend: Friday to Monday was refused too, that Friday
being Christmas.

**A real refusal still fails the request.** A window with a finished
session in it is asked for whole, as before. An adjusted request always
reads the finished week before its window, so its refusal is now raised
even for today alone, where it used to count as "no bars yet".

**What it assumes:**
- **The calendar knows every closure.** An unscheduled one must be added
  (D63). Until it is, the day after it can fail as Mondays did.
- **Today is this computer's date.** East of New York, yesterday's session
  may not be published in the morning, and that refusal is raised.
- **60 seconds is enough.** Upgrading a 39 MB store took half a second.
- **A migration step touches only the store,** through the connection it's
  given, as all 30 do. One that couldn't be rolled back wouldn't fit.

**What isn't known** is Massive's exact rule. On 2026-12-28 it answered
Saturday alone with no bars, and on 2026-11-30 Sunday to Monday the same
way, where it refused that range a month later. Neither has bars to give,
so the fix doesn't depend on it.

**Ruled out:**
- **Reading any 403 as "no bars":** a plan or key that stopped working would
  pass for a quiet day.
- **A lock file beside the store:** one left behind by a crash blocks every
  start after it. SQLite's lock goes when its program does.
- **Starting the two jobs at different times:** the app can start at any
  time too.

**Still open: a crash like this is invisible.** The option-chain job died
before it could record a run, and the scheduler showed success, because
`conhost --headless` returns 0 whatever its command did. `desk status`
would have said only, a day later, that the day's chains were missing. The
fix would be a line in a file beside the store when a job starts and
another when it ends, for `desk status` to compare. It isn't built here: D201
builds it.

## D200 — The Chart page redesigned, part one: the layout (2026-12-28)

**Asked** by the maintainer, who answered the five questions of
[the design](docs/chart-page-design.md) (PR #125) as recommended and chose
this first of its four parts. The design has the reasons and the pictures.

**What it does.** The chart fills the page under one toolbar, with the
watchlist beside it. The price pane at 1920 × 1080 goes from 1,528 × 384 px to
1,334 × 685, and at 1280 × 900 the volume no longer falls off the bottom.

**The code, in reading order:**
1. `gui/candles.py`: `CandleChart`, moved from `gui/charts.py` in a commit of
   its own that changes nothing. Then the last close's line and tag, and the
   room after the last session.
2. `gui/charts.py`: `AxisTag`, a filled label on a price axis. Alert levels
   and drawings will use it too.
3. `gui/components.py`: `Toolbar` folds its `FoldingChoice`s into menus when
   it's narrow, `PanelButton` opens a menu of controls, and `SymbolList` is the
   watchlist.
4. `gui/pages/base.py`: `FillPage`, which fills the window and never scrolls.
5. `gui/pages/chart.py`: the page, rebuilt from those.

**What it assumes:**
- **A name on the watchlist is its newest source** (D194), as in Ctrl+K. When
  the chart is on an older source, no row is selected.
- **The list's closes are as quoted,** even with the chart on Adjusted.
- **One read at a time is fast enough.** Reading 20 years with every
  indicator takes about 0.1 s.

**Decided while building:**
1. **A choice made during a read waits, and a newer one takes its place.**
   Before, every choice queued its own read, so a held arrow would have left
   them all to finish. Now at most one read is wasted.
2. **Stepping doesn't list the store again,** which a link from another page
   does. New bars show on the next visit or with Refresh series.
3. **A click on the chart gives the keyboard to the watchlist,** so the arrows
   work after either.
4. **Errors go first in the line under the chart, in red,** and a gap the size
   of a split comes next. The page has no header to hold them, and a narrow
   window cuts the line's end.
5. **"Reading MSFT…" is gone.** It would flash on every step.
6. **The room is 3% of the view, and comes on top of the window.** A year is
   still a whole year.
7. **The tag goes when its level is out of view.** The axis still fits what's
   drawn, so a last close far away never squeezes the candles.
8. **The watchlist opens by the page's own width,** 1,368 px, which is a
   1600 px window's. Docked beside another page, it folds.
9. **Open in Prices and Refresh series share a "⋯" menu,** which the design
   didn't place.

**Changed from the design:** the next results day under the chart moves to
part two, which reads the same filings for its marks. `CandleChart` and its
parts are now imported from `gui/candles.py`: only Chart used them.

**This reopens** D183's "no side panel" and, for this page, D56's card grid.
Its saved card sizes are no longer read.

**Checked:** the tests send real wheel, key and mouse events. On the same
machine by turns, a zoom step with every pane on takes 14 to 21 ms, the same
as before (2, 5 and 20 years at 1920 px), and a new name 0.12 s at 20 years.

**Not verified:** how it feels under a real hand, and on a high-density
screen.

**Not included:** the Marks menu and the drawing tools (parts two and four),
which get no button until they work, the same mouse on other charts (part
three), signals, and any order.

## D201 — A scheduled job that dies says so in `desk status` (2026-12-28)

On 2026-12-28 the option-chain job crashed while the store was being
upgraded (D199). A job records what it did in the store, and last, so this
one left nothing. The scheduler showed success, because `conhost
--headless` returns 0 whatever its command did. `desk status` would have
said, a day later, that the day's chains were missing, and not why.

**What changed:**
- **Each job writes two lines outside the store** (`storage/job_log.py`):
  one before it opens the store, one when it ends, with the exit code and,
  if an exception ended it, its type and message.
- **`desk status` compares them** (`services/desk_report.py`). It names a
  run an exception ended, with the exception, and a start that never got an
  end. `--json` has the same under `jobs`.
- **A daily run that can't store its record now dies of it.** It used to
  print why and exit 1, which nothing kept.

**The file** is `desk/snapshot-runs.jsonl` or `desk/chains-runs.jsonl`
beside the store, one JSON object a line. `desk/` is already there, and an
export already takes it. A line is plain text because the file has to work
when SQLite doesn't.
- **One file a job, not one for both.** A computer that was off starts
  every missed job in the same second. Two programs appending to one file
  on Windows can write over each other: in a test where both wrote without
  a pause, 158 to 228 of 6,000 lines were lost.
- **It stays short.** At a start, a file past 200 lines is cut to its
  newest 100, which is 25 days of two runs a day. A message is cut at 500
  characters.
- **It never stops a job.** A line that can't be written is said on stderr,
  and the job goes on.

**Running or dead?** A start with no end is "hasn't ended yet", a note, for
an hour. After that it's dead. The longest of the 18 daily runs recorded so
far took 11 minutes, and a chain takes about one.

**Problem or note?**
- **A daily run that died is a problem,** and `status` exits 1, until a
  later run reaches its end. Then it's a note: the later run did the work,
  but a crash that went away is still worth reading.
- **An option-chain run that died is a note,** as missing chains are
  (D195). A problem means the desk can't be relied on today, and the desk
  doesn't read chains.
- **Both are named for five sessions,** as long as the missing chains are:
  one line a job, the newest death, and how many more there were.

**What it assumes:**
- **The job got as far as its first line.** One the scheduler never
  started, a mistyped flag or a broken install leaves no line. Then there's
  only what there was before: no run since a date, or chains missing.
- **`desk status` can open the store itself.** When it can't, it fails with
  the reason, as before.
- **No run takes an hour.** A longer one would be called dead until it
  ends, and then not.
- **Two runs of one job don't overlap.** The scheduler doesn't start a
  second. One started by hand beside it could cost a line, at worst a false
  "never ended".
- **A computer that sleeps mid-run** makes a run look dead until it wakes
  and finishes.

**Ruled out:**
- **Asking whether the process is still there:** its number is used again
  by other programs, a stuck run still has one, and Python's usual check,
  `os.kill(pid, 0)`, isn't a harmless one on Windows.
- **A lock the job holds while it runs:** exact, but the code differs
  between Windows and the rest, and a stuck run would look healthy.
- **Reading the text the scheduled command prints to a file:** where that
  goes, if anywhere, is each user's own choice.
- **A second SQLite file:** it can fail in the ways the first one does.

**Not verified:** a real scheduled run writing its lines, which needs this
merged and installed.

## D202 — The Chart page redesigned, part two: your marks (2026-12-28)

**Asked** by the maintainer, after part one merged (D200, PR #128). The second
of the four parts of [the design](docs/chart-page-design.md): sections 4 and 5
have the reasons and the rule for the prices.

**What it does.** The candles carry your trades, the alerts you're watching,
results days, dividends and splits. A Marks menu turns each kind on or off. The
line under the chart gives the next results day. It reads the store, fetches
nothing, and says nothing about what to do.

**The code, in reading order:**
1. `data/chart_marks.py`: the math in its docstring, then `Scale`, which puts a
   price from one day on the candles drawn, `chart_marks`, which makes the
   marks, and `by_candle` and `said`, which gather and word them.
2. `services/chart_marks.py`: `ChartMarksService.read`, one ticker's records.
   With it, `AlertService.levels` and `MarketStore.splits_of`.
3. `gui/candle_marks.py`: `MarksLayer`, which paints them all over the price
   pane in one go, and places the alerts' tags on the axis.
4. `gui/candles.py`: where the layer follows each refit, and the readout.
5. `gui/pages/chart.py`: the menu, the read, and what isn't drawn, in words.

**What it assumes:**
- **A stock's stored bars before a split are either all divided by it or not
  at all.** Which one is read off the gap over the split.
- **One ticker is one company.** A trade in a ticker that has since passed to
  another company would show on the new one's chart.
- **A results release is an 8-K with item 2.02** (EVT's rule), so funds and
  foreign filers have none.

**Decided while building:**
1. **A split is read off the bars, not assumed.** The gap over it is nearer
   either to nothing or to the split's own ratio. So a level moves when the
   candles do, whether or not the source rewrote its history. It works for a
   5-for-4, which the split guard (D57) doesn't look for. Under about 10%, an
   ordinary night decides it, as a real 3% stock dividend showed. There the
   bars are taken as already divided.
2. **The dividend ratio is held until it moves by more than a cent's rounding
   could move it.** Otherwise a level on adjusted candles would step every day.
3. **The whole candle answers the pointer,** not only the mark. A triangle is
   9 px wide, and the crosshair already snaps to the candle.
4. **Badges that would touch become ticks.** At 20 years a quarterly letter
   has 16 px, and a monthly one 5.
5. **Tags on the axis never cover each other:** each takes the nearest free
   place. Levels out of view share one arrow an edge, with a count.
6. **The candles make room for badges and triangles by the series, not the
   view,** so panning past a mark doesn't move them.
7. **The marks are read again on every visit,** and only them, so an alert just
   set shows on the way back.
8. **No account is shown,** nor your reason for an alert. Every account's
   trades are together.
9. **What can't be read costs its own kind of mark,** never the chart.

**Changed from the design:** nothing left out. The next results day uses the
date typed on Earnings when there is one, which the design didn't mention.

**This reopens** D183's "no earnings or dividend marks" and "no alerts on the
chart", as the design said it would.

**Checked:** on random prices, a level touches the same days on both scales.
The tests cover splits the source divided out, left in, or hasn't caught up
with, and send real wheel, drag, click and pointer events. With 100 trades, 80
dividends and 5 alerts, a zoom step with every pane on takes 21 to 26 ms at 2,
5 and 20 years (1920 px), against 16 to 24 without marks, by turns on one
machine. The target is 33.

**Checked on real records,** read-only: trades land inside their own day's
candle, except across a split older than the stored list, where the text says
so. A real reverse split was read correctly from both Massive and IBKR.

**A limit:** the stored splits start two years back, which is as far as
Movers asks Massive for (S3). A trade from before an older split gets its
triangle, and no dash.

**Not verified:** a real split the source left in, how it feels under a real
hand, and a high-density screen.

**Not included:** drawing tools (part four), the same mouse on other charts
(part three), option trades and reinvested dividends, setting an alert from the
chart, signals, and any order.

## D203 — The voices claim the return over 9 sessions too (2026-12-28)

The maintainer wants a claim on the book every second Saturday, scored in
two weeks instead of a month. The voices claimed returns at 5, 21, 63 and
252 sessions. A claim at any other horizon gets a score and no skill,
because the baseline has nothing there to compare it with.

**What changed:** 9 joins `HORIZONS` (`models/baseline.py`), so every voice
claims the book's and SPY's return over 9 sessions. The Desk page's picker
has it, and `desk record` and `desk scorecard` score it. An extension's
voice that reads `HORIZONS` claims it too.

**Why 9 and not 10.** Two weeks hold ten sessions, or nine with a market
holiday. The test keeps only claims whose windows don't overlap, so across
a holiday a 10-session claim costs the one before it. Twelve years of
claims, 2016 to 2027, one every second Saturday, by the scoring's own rule:

| Sessions | Claims kept, of 312 |
|---|---|
| 10 | 219 |
| 9 | 307 |

The five lost at 9 are the fortnights with both Christmas and New Year's
Day in them, which can have eight sessions. Eight would keep them all, and
give up a session of every other claim for one lost every two or three
years.

**The voices' versions stay as they are.** D102 raised every voice to 2
when it added a horizon, but it also added the falls. Here no other claim
moves by a digit: the paths already ran to 252 sessions, and 9 is read off
them (a test holds this for the baseline and four voices). The record lists
version changes, so a new number would suggest that the 5- and 21-session
claims had changed.

**What it assumes:**
- **The claim is made on the last close before its Saturday.** One made a
  few days late can overlap the next.
- **It isn't independent of the others.** The 5-, 9- and 21-session claims
  made on one day share their first week. Each horizon is tested on its
  own, as before, and three good ones aren't three pieces of evidence.

**What it doesn't do:** falls, volatility and the holdings' own returns
aren't claimed at 9. Snapshots already stored don't gain the claim: they
aren't edited, so the record at 9 starts with the first snapshot taken
after this is installed.

## D204 — The Chart page redesigned, part three: the same mouse (2026-12-28)

**Asked** by the maintainer, once part two merged (D202, PR #130). The third of
the four parts of [the design](docs/chart-page-design.md): sections 7 and 8.
D203 is another change's number.

**What it does.** `StackedTimeSeries`, the chart on 22 pages, zooms with Ctrl
and the wheel, pans with a drag once zoomed, and goes back with a double click.
Each step refits the height to what's in view. Ratio's five charts share one
zoom and one crosshair, and so do Portfolio's replay and rolling β.

**The code, in reading order:**
1. `gui/time_view.py`: `TimeBox` turns the mouse into signals, and was
   `candles.py`'s. `PeriodAxis` and `DateAxis` put dates below. `TimeWindow`
   holds the stretch in view and the date pointed at, for one chart or several.
   This is the part to read closely.
2. `gui/charts.py`: `StackedTimeSeries`. `show_window` draws a stretch, `_fit`
   sets a height, `show_pointer` marks a date. `link_time` joins charts.
3. `gui/candles.py`: the Chart page's own chart on the shared mouse and axis.
   Nothing it does changes.
4. `pages/ratio.py`, `portfolio.py` and `kalman_lab.py`: a line or two each.

**Decided while building:**
1. **"The same dates" allows a late start.** A rolling line begins a window
   after its prices. Unzoomed, each chart shows its own dates, as before.
   Zoomed, all show the same stretch, blank where one has nothing.
2. **Short interest's two charts aren't linked.** One holds years of twice-a-
   month reports and the other the last months, so sharing a zoom would empty one.
3. **Drawing the same dates again keeps the zoom,** so a page that refreshes
   doesn't undo it. Other dates start whole.
4. **A fixed scale stays fixed,** as on Chart. Kalman Lab's drift had one only
   to keep its first weeks from flattening the rest, so it's now `y_limits`, a new
   optional field of `Panel`: the most the axis shows, inside which a zoom fits.
5. **A reference line doesn't hold the height open** once zoomed. "100" on
   prices now at 250 would flatten them.
6. **The closest zoom is ten dates,** as on Chart, at the chart's own spacing.
7. **The dates below read as Chart's do.** That's the only change to a chart
   nobody has zoomed: the rest is the same, pixel for pixel, on eight kinds of
   panel.

**Fixed on the way:** the page didn't scroll while the pointer was over a
chart's dates. pyqtgraph's axis kept the wheel.

**What the design got wrong:**
- **The cost.** It gave the lines most of it. Measured again, the date axis was
  about 32 of the 40 ms one line took at 20 years.
- **The count.** Two more charts are over time: the Dashboard's
  `PriceVolumeChart` and `FanChart`. They're not changed here.

**Checked:** real wheel events through the window, with drags, moves and double
clicks, on a page that scrolls. Twelve deliberate mistakes in copies of the code
were each caught. By turns with the version before, at 1920 px:

| A zoom step | Before | Now |
|---|---|---|
| Eight lines, 5 years | 14 ms | 7 ms |
| Eight lines, 20 years | 34 ms | 8 ms |
| The Ratio page, 5 years | 39 ms | 18 ms |
| The Ratio page, 20 years | 87 ms | 18 ms |

The target is 33. Pointing at Ratio now moves two crosshairs: 31 to 34 ms at 5
years, against 17, and 22 to 24 at 20 years, against 27.

**Not verified:** how it feels under a real hand, a touchpad's pinch, and a
high-density screen.

**Not included:** drawing (part four), the new layout on other pages, and the
two charts above.

## D205 — The Chart page redesigned, part four: drawing (2026-12-28)

**Asked** by the maintainer, with the merge of part three (D204, PR #132). The
last of the four parts of [the design](docs/chart-page-design.md): sections 5
and 6.

**What it does.** Three tools on Chart: a level, a trend line and a ruler.
Lines can be selected, dragged, deleted and brought back, and are kept by ticker.
A right-click on a level opens Alerts with the level filled in.

**The code, in reading order:**
1. `data/drawings.py`: the math, derived in its docstring. `Surface` puts a kept
   line on the candles drawn, and turns a point on them into an end to keep.
   `DrawnLine` is the result. This is the part to read closely.
2. `gui/candle_drawings.py`: `DrawingTools` holds the state and the mouse.
   `DrawingLayer` paints it, and turns pixels into slots and prices.
3. `storage/drawing_store.py`: one table, `drawings` (schema v31).
4. `gui/pages/chart.py`: "your lines". It shows a change at once and writes it
   after.
5. Small changes: `candles.py` gives the tools a click or a drag first,
   `candle_marks.py` tags levels beside the alerts, and `alerts.py` gains
   `propose`.

**What it assumes:**
- A line belongs to traded prices. An end keeps its day's close, and moves by
  that close's change since, if it's over 0.5%.
- An end sits on a day with a stored bar, the nearest to where you clicked.
- One writer. Two copies of the app open at once would each show their own
  changes until the page is visited again.

**Decided while building:**
1. **A tool turns itself off after one use,** so the next drag pans again.
2. **A trend line can be dragged out,** as well as clicked. A click that slips a
   few pixels still counts: otherwise it would pan the chart.
3. **Ctrl+Z takes back any change,** and not only a delete. It covers the name
   shown, since it was picked. A new line is selected, so Delete takes back a slip.
4. **A split left in the bars steps the line.** The design assumed bars already
   divided by it. Where a source leaves it in, the line changes scale there, by
   the stored split.
5. **The ruler reads the pointer's own prices,** not the candles' closes, so you
   can measure from a low to a high. It always runs from the earlier candle to
   the later.
6. **A level is kept in whole cents,** so its tag is what's kept.
7. **The alert offered is a close,** on the far side of the last stored close.
   Nothing is set until you say why, on Alerts.
8. **A line's key is made on the page,** before it's stored, so you can move one
   before the write ends.
9. **A failed write says so, and the page shows what the store has.**
10. **Lines aren't thinned while the mouse moves,** except on weekly and monthly
    candles, as the averages are. The design expected to need it. Measured, 23
    lines add 3 to 7 ms.

**Found on the way:** a read ending while a tool was on turned the tool off, on
every return to the page. A tool and a half-drawn line now go on, on the same name.

**Checked:** real clicks, drags, right-clicks and keys, for each tool. A line
touches the same candles on both scales, on six random price paths with
dividends, for a level and both kinds of trend line. Of eighteen deliberate
mistakes in copies of the code, the tests caught fifteen. Three tests were
strengthened, and all are caught. By turns with the version before, at 1,528 px
with RSI and MACD on, against a target of 33 ms:

| A zoom step | Before | No lines | 3 lines | 23 lines |
|---|---|---|---|---|
| 2 years | 18 ms | 18 ms | 19 ms | 22 ms |
| 5 years | 14 ms | 15 ms | 15 ms | 18 ms |
| 20 years | 17 ms | 17 ms | 18 ms | 21 ms |

**Not verified:** how it feels under a real hand, a touchpad, a high-density
screen, and a real split: that rule is tested on made-up prices.

**Not included:** rectangles, Fibonacci levels, text notes, a line shared between
tickers, an alert set from the chart, the new layout on other pages, signals, and
any order.

## D207 — The quick look: one page on a stock before you forecast it (2026-12-30)

**Asked** by the maintainer, who merged [the design](docs/quick-look-design.md)
(PR #141) with its four questions answered as recommended. It's the second piece
of the weekly search for stock ideas, after the idea record (D197).

**What it does.** `python -m quant_hub.look AAPL` prints five blocks, each fact
with its date and source: what's on file with the SEC, the no-edge range, how
much of the stock's movement is its own, what's dated ahead, and short interest.
It reads the store, and `--fetch` gets what's missing first. It never says
whether the idea is good.

**The code, in reading order:**
1. `models/quick_look.py`: the only new math, derived in its docstring. The own
   share is 1 − ρ² against SPY, with a 95% range. This is the part to read
   closely.
2. `data/quick_look.py`: which filings mean "stop and read", the share count's
   change, and months of cash. `Missing` is a fact that can't be given, with
   its reason.
3. `services/paired_closes.py`: the idea record's step that lines a stock up with
   SPY, moved out of `services/ideas.py`, which now calls it. It can also read
   the store alone.
4. `services/quick_look.py`: asks each service in turn. One that fails costs
   only its own lines.
5. `look.py`: the page as text and as JSON.
6. Small changes: `cached_source.py` and `market_service.py` gain a read that
   never asks the network, and `data/description.py` refuses two kinds of share
   count (below).

**What it assumes:**
- The last 252 sessions describe the stock. The range covers the year's own
  luck, not a change in the business.
- An 8-K's item numbers and a filing's form say what it's about. No filing is
  opened.
- A year of operating cash flow is the pace the next one keeps.
- SPY is the market, as in the idea record.

**Decided while building:**
1. **The page and the record read closes through the same code,** so an idea
   recorded on the same closes gets the range you saw. A test holds them
   together.
2. **The share count's change needs both columns from one report.** If the
   newest report has none for the year before, the line says so instead of
   reaching into an older report, which may be from before a split.
3. **A foreign company never reads as clean.** Its 6-Ks carry no item numbers,
   so the page says it can't say.
4. **The signs of a bid name the day and say to find out what happened.** The
   design said to look for a bid. But on 107 real stock-years, many overlapping,
   one day made most of 14 and 7 had gone quiet, and a bid can't be behind them
   all.
5. **Read from the store alone, the closes end a day before the last fetch.** A
   bar stored on its own day may not be the final one.
6. **The two information statements for mergers** (DEFM14C, PREM14C) count as
   merger papers too.

**Found on the way:** the first runs on real companies showed a wrong number that
Description shows too. Shares short were divided by the newest share count in
the SEC's data, however old. BRK.B's is from 2011 and counts one class, so it
read 1,804% of shares short. A count over 200 days older than the report isn't
used now. Nor is one from a foreign company's 20-F: TSM's counts ordinary shares,
and what's sold short here are ADRs of five. Market cap on Description and
Earnings matrix, and the institutions' share on Holders, use the same counts and
aren't changed here.

**Checked:** the command on a copy of the store, fetching AAPL, MSFT, BRK.B, TSM,
QQQ and a ticker that doesn't exist, 76 seconds each. AAPL's and MSFT's betas
and errors, own shares, biggest days, share counts and short interest match a
separate calculation from the raw rows. Of 32 deliberate mistakes in copies of
the code, the tests caught 30. Two tests were added, and all are caught.

**Not verified:** a real takeover bid, a real company running out of cash, and a
page read by an agent before a forecast. The own share's range was tested on
made-up worlds only.

**Not included:** a page in the app, position size, dividends and splits ahead,
the industry's part, a verdict, and any order. When to run it, and whose forecast
goes first, are the third piece.

## D208 — No market cap or institutional share from a years-old share count (2026-12-30)

**Why.** D207 found the same fault in short interest, and named these two as not
fixed.

**The fault.** A company with several classes of shares gives a count for each on
its filings' covers, and the SEC's companyfacts leaves those out. The newest
count there is from before it did so. Earnings matrix and Description priced it
whatever its age, and Holders divided by it. BRK.B's is 941,481, class A's alone,
from 2011-04-29: a market cap of about half a billion dollars.

**How common.** Of 24 companies with several classes, picked by hand, 13 had such
an old count and 11 had none. One's was a seventh of its shares today.

**What it does now.** One rule, in `data/share_count.py`: the newest count is used
if it's at most 200 days older than the day it's used on, and never from a 20-F.
It's D207's rule, moved there. Short interest, market cap and the institutional
share all call it. It assumes a company that counts its shares once does so on
every 10-Q. One that files once a year on a 40-F has no count for the part of its
year past 200 days.

- **Market cap** falls back to the weighted-average diluted shares, as it did
  before for a company with no count, if their quarter also ended within 200
  days. Hovering says it's a stand-in, and why.
- **With neither, there's no market cap,** so no EV and no multiple, and each
  says why.
- **The institutional share** has no fallback. It's left out, with the reason.
- **Description's Size card** still shows the count, as filed, now with its date.

**Why the stand-in is safe here.** It would be wrong for a company whose classes
aren't worth the same, if its diluted shares were in the dearer class's units.
Of the 42 companies with several listed classes in a stored session, five had
classes priced over 1.5 times apart, D180's limit. None of the five has a recent
company-wide diluted count in the SEC's data: they file it by class. BRK.B is one,
so it's blank. That's an observation on five companies, not a check the code makes.

**Why a 20-F's shares are refused in the past years' columns too.** Those used the
diluted shares, which are ordinary shares as well. One company whose ADR holds
four of them showed four times its market cap. The cost: a 20-F company whose own
shares trade here loses a market cap that was right, because the SEC's data
doesn't tell the two apart. Massive's ticker list does, and Movers reads it.
That's a later change.

**Found on the way:** two filings can carry a count for the same date, and sorting
them raised an error. AAPL's 10-K for 2009 and its amendment do, so the multiples,
which Earnings matrix and Description both build, failed on AAPL's real filings.
The later filed is used now.

**Movers, Heatmap and Screener don't have the fault.** They share one market cap,
from the SEC's last five quarterly frames. A count over 400 days old, an ADR, and
classes priced far apart already have none (D142, D180).

**Checked:** 31 companies' real filings through the old code and the new. Only
old counts and 20-F companies changed. MSFT's and AAPL's caps use their counts of
October 2026.

**Not included:**
- Valuation's DCF falls back to the newest cover count whatever its age when a
  year has no diluted shares, so its value per share has the same fault.
- A past year before a split multiplies a split-adjusted close by the shares as
  counted then, so its market cap is too small by the split: a tenth, on one
  stock's stored bars from before its 10-for-1.
- After a 10-K, the latest quarter has no diluted shares, so a company with no
  recent count has no "Last 4Q" cap until its next 10-Q. The year's could stand in.
- A company that files a 10-K and trades here as an ADR.
