# The book

The seven pages about what you hold: the Dashboard, the Desk, Alerts,
Portfolio, Trades, What-if and the Hedge Lab. Each entry has five parts (the
[plan](../../guide-plan.md#3-a-pages-entry)): For, Needs, Using it,
Reading it, Shows nothing?

- **Your book comes from your broker's files.** Portfolio imports a
  positions export (or reads IBKR's accounts), and Trades imports the
  transaction history. Nothing is fetched from a broker on its own, and
  nothing on these pages trades.
- **Two books, built two ways:**
  - **Portfolio's** is the newest snapshot stored on Portfolio, imported
    or read **From IBKR**. With none stored, it's a $100,000 example
    portfolio. What-if and the Hedge Lab read this book, with Portfolio's
    saved settings (`services/book.py`).
  - **The Desk's** is the newest positions *export*, rolled forward by
    every trade Trades has imported since its day. A snapshot read From
    IBKR doesn't count, and there's no example: without an export, the
    Desk has no book.
- **Prices come from the page's "Prices from" source,** as
  [daily bars](../data.md#daily-bars). `ibkr` and `massive` store what
  they fetch and fetch only the days the store lacks; `file` reads your
  CSV imports; `synthetic` makes prices up, for any symbol. Each source's
  bars are kept under its own name.
  - **The default,** on every page, is `massive` when it's keyed, else
    `ibkr` when it's on, else `file` (D162). A saved choice is kept, but
    for one: a `synthetic` Portfolio saved before D162 counts once as no
    choice, since the page saved it by itself whenever IBKR was off.
  - **`synthetic` is never the default.** Pick it, and your own holdings
    are warned: "Priced from synthetic: made-up prices, not your
    holdings'.". The example portfolio isn't: it's an example.
  - **IBKR not connected:** `ibkr` serves the bars it stored before, and
    says so. With none stored, the page says "not connected to IBKR".
- **An extension can supply the book, and add voices** (D86–D89). This
  guide covers what a fresh clone gets.
- **"Needs"** links the rows of [data.md](../data.md), which say where
  each kind of data comes from and how it stays fresh.
  [first-run.md](../first-run.md#3-your-book) puts the imports in order.
- **"Shows nothing?"** quotes each message as the page shows it. They were
  found on 2026-12-04 by opening each page on an empty scratch store, then
  again as each kind of data was added from the test suite's made-up
  book: a positions export, daily bars, a transaction history and
  French's factors. Once with IBKR off, and once with it on but never
  connected; no socket could reach the network. A message marked *(from
  the code)* was read there, not seen. Words in angle brackets, like
  `<SYM>`, stand for what changes.

## Dashboard

**Ctrl+K:** its name.

**For:** what the store holds, at a glance: a stored security's chart, a
watchlist of every stored series, a model sandbox, and the import of CSV
files of daily bars.

**Needs:** [daily bars](../data.md#daily-bars), from any source. It reads
the store only, never the network, so it's the same with IBKR connected
or not. **Import CSV…** on its Market data card stores
[CSV files](../data.md#csv-files) under the source `file`.

**Using it:**
- **Market explorer:** pick a stored symbol and a window (1M to ALL).
  Windows end at the last stored bar, not today. **Open in Chart** draws
  it as candles, with indicators.
- **Watchlist:** every stored series; click one to chart it.
- **Model sandbox:** GBM fitted to a year of the explorer's symbol, fanned
  forward. **Launch simulator** opens the Simulator.
- **Market data:** every stored series with its bars, dates and source.
  Its menu has **Import CSV…** and **Refresh**.
- **Research tools:** shortcuts to the labs, Portfolio and Research.

**Reading it:**
- **The tiles:** tracked instruments, stored bars and the last sync.
- **The fan** is the fitted model's spread, not a forecast: a year's
  drift is about as uncertain as the volatility itself, so the page says
  "illustrative". The fit and the paths are in
  [`services/workstation.py`](../../../quant_hub/services/workstation.py),
  with GBM in [`data/synthetic.py`](../../../quant_hub/data/synthetic.py).

**Shows nothing?**
- "No stored history yet" / "Import a CSV of daily bars from the Market
  data card's menu, or sync daily bars on the Regression page (Massive or
  IBKR).": store some bars, either way.
- "No forecast yet" / "Pick a stored symbol to fit and simulate.": pick
  one in the explorer.
- "Couldn't read the local store" and "Couldn't fit a forecast", each
  with its reason *(from the code)*.
- "Import failed: `<reason>`" and "Nothing imported" *(from the code)*:
  the file's problem is named. The layout is in
  [CSV files](../data.md#csv-files).

## Desk

**Ctrl+K:** its name.

**For:** every voice's view of your book today, side by side, in dollars.
Each model is a **voice** that states scorable claims about the book and
the market, and what it would change. Nothing is averaged. Once a claim's
day has passed it's scored against the no-edge baseline, so each voice
earns a record, and so do your own decisions. (This was the README's
"The desk" section.)

**Needs:**
- **A snapshot** ([desk snapshots and
  decisions](../data.md#desk-snapshots-and-decisions)): **Take a snapshot
  now** on this page, or the daily run, `py -3.12 -m quant_hub.snapshot`.
  One a data day.
- **For its book,** a [positions](../data.md#positions) export imported
  with **Import…** on Portfolio, rolled forward by the
  [transaction history](../data.md#transaction-history) imported on
  Trades. **From IBKR** doesn't count.
- **For its prices,** each holding's [daily bars](../data.md#daily-bars),
  at least 63 sessions, from the source in **Prices from**. A holding
  with too few is left out, and named. SPY's too, for the market's
  claims: without them, the voices speak about the book alone.
- **For the tail voice and the regimes,**
  [French's factors](../data.md#frenchs-factors): **Fetch Ken French** on
  Data. Each take fetches them again when they're a week old.

**Using it:**
- **Horizon:** 5, 9, 21, 63 or 252 sessions, for every card. Only returns
  are claimed at 5 and 9.
- **Snapshot:** the newest, or any stored one. **Take a snapshot now**
  does what the daily run does, from **Prices from**: today's book, every
  voice's claims, stored once and written as JSON to `desk/` beside the
  store. On the same prices, nothing new is stored.
- **How each voice has done:** the claim (`book.return`, `book.fall`,
  `book.vol` and SPY's), overall or within calm, middling and stormy
  markets. **Resolve due claims** does what the daily run does first.
- **Your decisions:** who, your trades, why, and at least one claim of
  what you expect, one a line, then **Record decision**. Claims are
  written `MSFT.return@21 q -12%,-4%,1%,6%,15%` (a band of quantiles) or
  `book.fall@63 >= 10% p 25%` (a chance). A decision cites the newest
  snapshot and is never changed. To be compared with the voices, claim a
  return at one of their horizons: at any other there's a score and
  nothing to set it against.
- **Why:** pick a voice for its reasoning, its parameters and the papers
  it rests on; **Open source** opens a paper.
- **From a terminal or an agent:** `py -3.12 -m quant_hub.desk` reads it
  all, `whatif` weighs trades on the book, and `py -3.12 -m
  quant_hub.decide` records a decision. Each takes `--json`
  ([commands.md](../commands.md#desk)).

**Reading it:**
- **A snapshot** freezes the book (the newest export rolled forward by
  your history), priced on the last day every holding has a close, with
  SPY beside it, and every voice's claims. It's canonical JSON with a
  SHA-256, stored once.
- **The voices,** each differing from the baseline in one assumption, and
  gjr from garch in two:

  | Voice | What it assumes |
  |---|---|
  | baseline | no edge: a driftless random walk at recent volatility; every other voice is scored against it |
  | garch | volatility clusters (GARCH(1,1)); proposes less risk when the next month looks rougher than usual |
  | gjr | as garch, but a down day raises volatility more than an up day, and single days have fat tails (GJR-GARCH with Student-t errors); proposes holding |
  | regimes | the market has states (a hidden Markov model), each with its own drift |
  | bootstrap | the tails are what they've been: history resampled in blocks |
  | tail | the next year is one of the market's last hundred, scaled by your book's β |

- **gjr's known weaknesses.** Its best 1 in 20 over 21 sessions is too
  low: in [its study](../../gjr-garch-study.md) the US market beat that
  line about 1 time in 8. And it was tested on that market only, never on
  a single stock or a portfolio.
- **gjr can go silent.** When its fit has no long-run level or didn't
  converge, it makes no claim that day, and `desk status` says why. In its
  study that was 1 day in 23, usually for about two weeks at a time, once
  for 18 months.
- **The voices, side by side:** each voice's 90% range (the thin line),
  middle half (the bar) and median (the tick) for the book in dollars, and
  its worst 1 in 20 against the baseline's.
- **Where they agree and disagree:** every claim the voices share, lowest
  to highest, and how far apart. The book's in dollars, SPY's as
  fractions.
- **What each would do:** each voice's proposal in dollars, and what it
  changes against holding under every voice's claims.
- **How each voice has done:** once a claim's day has passed, it's scored
  (the quantile score for bands, Brier for chances). Skill is the share
  of the baseline's lost points a voice saved on the same snapshots; a
  t-test on claims whose windows don't overlap says whether that's more
  than luck. **Crossed** shows how often the outcome fell at or below each
  band line: an honest voice crosses 5, 25, 50, 75 and 95%.
- **Regimes** are the market's 63-session volatility at each snapshot
  against the century's thirds.
- How and why: D1, D2, D2b, D2c, D3, D4, D96, D108 and D189, cited by number as
  the code cites them. The voices' math is in
  [`models/baseline.py`](../../../quant_hub/models/baseline.py),
  [`models/voices.py`](../../../quant_hub/models/voices.py),
  [`models/gjr_garch.py`](../../../quant_hub/models/gjr_garch.py) and
  [`models/tail.py`](../../../quant_hub/models/tail.py); the dollars in
  [`models/comparison.py`](../../../quant_hub/models/comparison.py); the
  scoring in [`models/scoring.py`](../../../quant_hub/models/scoring.py);
  a trade weighed in [`models/weighing.py`](../../../quant_hub/models/weighing.py);
  the snapshot in [`services/desk.py`](../../../quant_hub/services/desk.py).

**Shows nothing?**
- "No snapshot yet: take one from the side panel." and "No snapshot yet.
  Take one here, or let the daily run take it (py -3.12 -m
  quant_hub.snapshot, once a day).": press **Take a snapshot now**, or run
  `py -3.12 -m quant_hub.snapshot`.
- **Take a snapshot now** says why it can't:
  - "no positions export imported on Portfolio to start from": **Import…**
    an export on Portfolio. A From IBKR snapshot isn't one.
  - "no holding could be priced from `<source>`: sync their bars on the
    Regression page, or pick another Prices from": no holding has bars
    from that source. Do either; for `file`, **Import CSV…** on the
    Dashboard stores them too. With `ibkr`, connect first.
  - "no holding has enough history to price the book" *(from the code)*:
    fewer than 63 sessions for every holding. Sync more history.
- "Snapshot #`<n>` stored, written to `<path>`. Silent: tail: French's
  market history isn't stored: french/ff3.mkt_rf hasn't been fetched yet
  (Fetch Ken French on the Data page, or Ctrl+K: Fetch Ken French
  factors)": the snapshot is stored without the tail voice. Fetch it,
  then take the next one.
- "Left out, never guessed: `<SYM>` (an option); …": options, and holdings
  with too little history, aren't priced. The rest of the book is.
- "Nothing new: this book on these prices is already snapshot #`<n>`.":
  the book and its prices haven't changed since. Not an error.
- "No claim has reached its day yet. The first resolves on `<date>`.": the
  record fills as claims come due.
- "… Regimes need French's factors: Fetch Ken French on the Data page.":
  calm, middling and stormy stay empty until French's factors are
  stored.
- **Record decision** says "Not recorded: …":
  - "a decision needs at least one claim of what you expect, so it can be
    scored": write a claim.
  - "no snapshot to decide on yet: take one first": take one.
  - "'`<line>`': after the target, q and five quantiles, or an event and
    its chance, e.g. >= 10% p 25%": the claim's form is wrong.

## Alerts

**Ctrl+K:** `AL`, its name, or a US-listed ticker and `al` ("msft al"),
which opens the form on that ticker.

**For:** your own prices, day's moves and dates, each with your reason,
checked against every finished session. An alert says what happened, never
what to do, and nothing here trades.

**Needs:**
- **For a price or a day's move,**
  [every US stock's day](../data.md#every-us-stocks-day), with
  `[massive] key`. Setting one fetches the newest session if it isn't
  stored: up to two requests, half a minute.
- **For a date,** nothing.
- **To be checked every day,** the [daily
  run](../commands.md#snapshot), scheduled. Otherwise press **Check now**.

What you set is kept in [your alerts](../data.md#alerts).

**Using it:**
- **Set an alert:** the ticker, when it's met, the level, and your reason.
  Your plan and a last day are optional. If the price is beyond the level
  already, it asks: **Record it as met now**, or **Wait for the price to
  come back** across the level first. Right-clicking a level you drew on
  [Chart](markets.md#chart) fills in the ticker and the level.
- **Met:** say what you did. **Acted**, **Kept it**, which needs a line
  saying why, or **Dropped**, when it no longer mattered. It stays here,
  and at the top of every `/morning`, until you answer. A price or a date
  ends with your answer. A day's move goes on until you stop it.
- **Watching:** select a row, then **Change** sets another in its place,
  or **Stop watching** ends it. Both stay in the history.
- **History:** **Set again** fills the form from the selected row.
- **Check now** does what the daily run does first: it fetches the sessions
  your alerts lack, a request at a time, and shows how far it's got. The
  other pages work meanwhile. **Stop**, or closing the app, loses nothing:
  the next check carries on.
- **Look for a halt** shows when an alert's stock had no trades on a
  session. It opens Nasdaq's halt search (nasdaqtrader.com) in your
  browser, where you type the ticker. Quant Hub never reads that site.
- **Windows notification:** on, the daily run shows one when an alert is
  met, with the app closed. It carries the ticker and the condition, never
  your reason, since it can show on a locked screen. **Send a test** shows
  a harmless one. Turn notifications on in Windows' settings first.
- **From a terminal or an agent:** `py -3.12 -m quant_hub.alerts`
  ([commands.md](../commands.md#alerts)). `/consider` offers to set the
  exit you state, and `/review` sets each met alert beside your next trade
  in that name.

**Reading it:**
- **Closes** counts the day's close, once a day. **Trades** counts its high
  or low, so it's met sooner and more often, and many of those days don't
  close there. **A day's move** is from the close before.
- **It isn't live.** Massive has a session from about 20:15 New York that
  evening, so with a run before the open you hear the next morning. Use
  your broker's alert for a live warning.
- **To the level** is how far the price must go from its newest stored
  close: -9.3% is 9.3% down.
- **"not checked"** isn't "not met". A session before today should have
  been judged and wasn't. Hover it for why.
- **"waits to come back"**: the price was beyond the level when you set it.
- **A stock with no trades** may be halted, delisted or renamed, or nobody
  may have traded it. Nasdaq's search gives a halt's code, which the same
  site's "Trade Halt Codes" page spells out:
  - **T12, H4, H9, H10, H11** can stop a stock for days: more information
    asked of the company, a listing rule broken, late filings, suspended by
    the SEC, or halted by another regulator;
  - **T1, T2, T3** are news pending, news out, and the time trading
    resumes. **M1** is a corporate action;
  - **LUDP** and **M** are pauses of minutes after a sharp move. They
    don't cost a stock its day.
- **A split moves the level with the price;** a dividend doesn't. After a
  4-for-1 split, 400 is checked at 100.
- **The count** beside Alerts in the sidebar is the met plus the not
  checked. It's read from the store, every 10 minutes and whenever this
  page reads them.
- **The notification says "Windows PowerShell",** which Quant Hub shows it
  through. "Windows took it" doesn't mean you saw it: do not disturb and a
  locked screen can hide it. One that couldn't be shown is tried again by
  each daily run until you answer.
- How and why: D184, D187 and D190. The rules are in
  [`data/alerts.py`](../../../quant_hub/data/alerts.py), the checks in
  [`services/alerts.py`](../../../quant_hub/services/alerts.py), and the
  notification in
  [`services/notify.py`](../../../quant_hub/services/notify.py).

**Shows nothing?**
- "No alerts yet", "Type a ticker and a level.": you haven't set one. "No
  alerts on" *(from the code)*: they've all ended. "Nothing else is on",
  "The met ones wait for your answer above." *(from the code)*: answer
  them.
- "Price alerts need Massive's free key: [massive] key in settings.toml.
  Dates work without it.": [add the key](../first-run.md#1-the-settings).
- "Nothing is checking these: schedule the daily run (py -3.12 -m
  quant_hub.snapshot), or press Check now." *(from the code)*: no daily run
  is recorded since the last session.
- "Alert #`<n>` `<SYM>` not checked since `<date>`: `<n>` sessions; `<why>`."
  *(from the code)*: the reason says what to do. Mostly, press **Check
  now**.
- "`<SYM>` closed at `<price>` on `<date>`, so "`<alert>`" is met already."
  *(from the code)*: record it as met, wait for the price to come back, or
  change the level.
- "`<SYM>` isn't in Massive's session of `<date>`. Alerts cover US-listed
  stocks and funds: …" *(from the code)*: check the ticker.
- "The daily run can't show one: `<why>`. A met alert still shows here, and
  in py -3.12 -m quant_hub.desk status." *(from the code)*: usually
  "notifications are off in Windows (Settings, System, Notifications)".
  Turn them on there, then **Send a test**.

## Portfolio

**Ctrl+K:** its name.

**For:** what today's holdings could lose, and where the risk sits: VaR
and expected shortfall, each holding's share of the risk, today's mix
replayed, Kelly with its error, growth by sleeve, and α and β by
regression. (This was the README's "Portfolio" section, with "Optional
IBKR setup"'s "Your accounts".)

**Needs:**
- [Positions](../data.md#positions): **Import…** on this page, or **From
  IBKR** (shown only with `[ibkr]` on). Until one is stored, the page
  analyses a $100,000 example portfolio of six stocks and funds, priced
  from the same source.
- **Each holding's and the benchmark's** [daily
  bars](../data.md#daily-bars), over the lookback, from **Prices from**.
  `ibkr` and `massive` fetch the days they lack; `file` reads your CSV
  imports. It opens on the default above. On `synthetic` every price is
  made up, your holdings' too, and the page says so.
- **For As held,** the [transaction
  history](../data.md#transaction-history): **Import history…** on
  Trades.

**The files it reads:**
- **Fidelity's downloads, as they are:**
  - the Portfolio Positions download, one account per row;
  - the Positions view's download, which has no account column, so all
    its rows count as the view's account (e.g. "All Accounts").

  To keep accounts apart, export each account from the Positions view and
  select all of the day's files in one import. They become one snapshot,
  with the accounts in the Account selector.
- **Any other broker, through the generic layout:**

  ```text
  symbol,quantity,price,cost_basis,account
  AAPL,50,227.52,7500,Brokerage
  -AAPL260116C250,-1,4.15,,Brokerage
  CASH,1250,,,Brokerage
  ```

  - Options are `ROOT YYMMDD C|P STRIKE`, contracts negative when short.
  - A file with no date in it is dated the day it's imported.
- **Imports are kept as dated snapshots.** A file imported twice is caught
  by its hash before it's stored: the page names the earlier import and
  asks, since a second copy of an older file would become the newest
  snapshot and read as trades that never happened.
- **Deleting a snapshot** (**Delete…** under Imported snapshots) backs
  the store up first.
- **From IBKR** reads the login's accounts, positions and balances,
  read-only, and keeps them as a snapshot like a file import:
  - stocks, ETFs and US equity options are modelled, and each account's
    cash comes from its balances;
  - anything else, and anything not in USD, is left out and named;
  - positions are valued at the price source's last close.

  It needs `[ibkr]` on, TWS running and **Connect IBKR** pressed. The
  `ibapi` version it needs is in the main README's "Optional IBKR setup".

**Using it:**
- **Holdings:** Imported or Example; **Account**, one or all.
- **Prices from, Benchmark, Lookback** (calendar days, at least 120) and
  **Rate %** (cash's yield), then **Analyse**. **Lagged β** adds one day's
  lag (the Dimson sum, for stale prices); **Extra factors** regresses on
  up to three more ETFs.
- **The book, replayed:** Today's mix, or **As held** once the history is
  imported.
- **Growth:** pick a sleeve for its read-only what-if at a scale.
- **Regressions:** click a row for its rolling β.
- What-if and the Hedge Lab read this page's settings, as last saved.

**Reading it:**
- **The headline:** equity; annual volatility; one-day VaR at 95% and
  expected shortfall at 99%, historical and Gaussian; β to the
  benchmark; and the worst drawdown today's mix would have had over the
  lookback.
- **Holdings by risk:** each holding's share of the value beside its
  share of the risk (its risk contribution), sorted by risk. Amber is risk
  well above weight. Options count by their delta.
- **The book, replayed:** today's weights held over the lookback, against
  the benchmark. **As held** is the account's own holdings and cash day
  by day, chained time-weighted.
- **One-day P&L:** the replay's days with options repriced in full, the
  VaR marks, and a Gaussian of the same vol, so fat tails show.
- **Sizing:** the mix's mean and drag, and Kelly leverage with its
  standard error. Read the error first.
- **Growth:** growth, CAGR and vol drag from the replay. Each sleeve's
  contribution and verdict (adds, oversized, undersized or costs), its
  minimum-variance size (the hedge ratio, well estimated) and its
  growth-optimal size (with its much larger error). The options book's
  greeks and carry.
- **Regressions:** each holding's and the portfolio's α and β with
  Newey–West errors; the residual links between holdings, strongest
  first: are the streams orthogonal?
- **Days that decide the numbers:** a day that outweighs the rest is
  flagged, never removed, with the numbers beside the same without it.
- **A note under the inputs** says when prices are traded rather than
  adjusted, when the source is offline, and what was left out.
- How and why: P1, P3, W2, W3, D53 and TR6, cited by number as the code
  cites them. The math is in
  [`models/portfolio.py`](../../../quant_hub/models/portfolio.py) (VaR,
  expected shortfall, risk contributions, Kelly),
  [`models/growth.py`](../../../quant_hub/models/growth.py),
  [`models/regression.py`](../../../quant_hub/models/regression.py) and
  [`models/held.py`](../../../quant_hub/models/held.py) (As held); the
  files in [`importers/positions_csv.py`](../../../quant_hub/importers/positions_csv.py).

**Shows nothing?**
- "No positions imported yet: this is the example portfolio. Import a
  broker's positions CSV (Fidelity, or symbol,quantity,price).": the
  example, until an import, priced from **Prices from**.
- "example portfolio · as of `<date>` · `<n>` holdings in the model", in
  the header: the example is modelled. After an import, the header names
  your snapshot in its place.
- "No rolling β yet", on the Rolling β card: nothing is modelled yet, for
  one of the reasons below. It fills once the portfolio is.
- "The example portfolio: $100,000 in a plain stock and ETF mix." *(from
  the code)*: Example is chosen.
- "No portfolio yet" / "Import a positions CSV. The example can't be
  priced from `<source>`: pick synthetic in Prices from to see it on
  made-up prices.": nothing is imported, and **Prices from** has no
  prices for the example. The header says why:
  - "no imported `<SYM>` bars from `<date>` to `<date>`: import a CSV from
    the Dashboard's Market data card": **Prices from** is `file`, where it
    opens with neither a Massive key nor IBKR. Import your positions, or
    pick `synthetic` to see the example.
  - "not connected to IBKR": **Prices from** is `ibkr` and nothing is
    stored. Press **Connect IBKR**, or pick another source.
- "No portfolio yet" / "Import a positions CSV.": before the first
  analysis lands, or when your import can't be modelled. The header says
  why:
  - "No holding's price history loaded from `<source>`, so there's nothing
    to model. `<SYM>`: no history from `<source>` (not connected to IBKR).
    Press Connect IBKR (top right): TWS being open isn't enough.": IBKR
    not connected, for your holdings.
  - "this account holds only cash: there's no market risk to model" *(from
    the code)*.
  - "Lookback (calendar days) must be at least 120" *(from the code)*, or
    another field's problem.
- "IBKR: not connected to IBKR: press Connect IBKR (top right), or import
  a positions CSV.": **From IBKR** before connecting. TWS being open
  isn't enough: the app connects only when asked.
- **Notes about what was used:**
  - "Priced from synthetic: made-up prices, not your holdings'. Pick
    massive, ibkr or file in Prices from." *(from the code; it names the
    sources you have)*: your import, on `synthetic`. Pick a real source.
  - "Some prices are traded, not adjusted, so dividends show as drops.":
    the source had no adjusted bars, such as a CSV with only `close`.
  - "`<SYM>` has an overnight gap the size of a stock split: ×`<n>` on
    `<date>` (1:`<n>`). Some older IBKR history isn't split-adjusted, so
    check before trusting numbers that include it.": check that day's bar.
  - "`<source>` is offline (`<reason>`), so prices are the stored bars,
    through `<date>` …" *(from the code)*: connect, or read it as of then.
  - "`<SYM>`: no history from `<source>` (`<reason>`)" and "`<SYM>`: only
    `<n>` days of history from `<source>` in the lookback; the model needs
    `<n>`" *(from the code)*: that holding is left out.
- "No imports yet", under Imported snapshots: nothing imported.
- "Not imported: `<reason>`": a file imported before, and you said no.

## Trades

**Ctrl+K:** its name.

**For:** your broker's history, replayed against your positions exports:
every round trip, how well each entry and exit was timed against luck,
and the returns the account really had. (This was the README's "Your
trades" section.)

**Needs:**
- [Transaction history](../data.md#transaction-history): **Import
  history…** on this page.
- **For the check,** [positions](../data.md#positions) exports imported on
  Portfolio.
- **For timing and returns,** each traded symbol's and SPY's
  [daily bars](../data.md#daily-bars) from **Prices from**. The first run
  fetches them, slowly on a free plan; later runs read the store.

**The files it reads:** Fidelity's Activity & Orders download as it is,
or this generic layout:

```text
date,account,kind,symbol,quantity,price,commission,fees,amount
2026-03-02,Brokerage,buy,AAPL,10,180.00,0,0,-1800.00
```

- `date`, `kind` and `amount` are required; the rest, and `settle_date`,
  are optional.
- Quantity is the change in shares (a sale is negative), and amount the
  change in cash (a buy is negative), net of costs.
- The kinds are buy, sell, short, cover, reinvest, dividend, interest,
  deposit, withdrawal, fee, split, transfer in and out, expire, assign,
  exercise, journal and other.
- **Overlapping downloads are fine:** each transaction is stored once.
- The full layout is in
  [`importers/activity_csv.py`](../../../quant_hub/importers/activity_csv.py).

**Using it:**
- **Import history…:** one file or several. Each file's rows and how many
  were new are listed.
- **Round trips:** select one for its pieces.
- **Measure timing** and **Measure returns**, each from its **Prices
  from**.
- **From a terminal or an agent:** `py -3.12 -m quant_hub.trades`
  imports, and prints the trips, the timing and the returns, with `--json`
  ([commands.md](../commands.md#trades)).

**Reading it:**
- **Checked against your exports:** the history replayed to every
  positions export, the newest import of each day. Every holding is
  checked, and every export's cash **to the cent**. An export's cash line
  is the core money-market fund only, so short-sale proceeds, unsettled
  trades and a margin loan don't show in it, and the check accounts for
  each. FIFO and average cost are checked against the exports' basis.
- **Round trips:** FIFO, flat to flat, each account and symbol, with P&L
  from the cash.
- **How well you got in and out:** for each entry and exit, how many days
  around it were a better price, against the exact law of luck (half, on
  average); what the stock did 1, 5 and 20 sessions after, beyond the
  market; and where the P&L came from: the market, the stock, your fills
  and costs.
- **As you held it:** the account's value day by day, its time-weighted
  return (your choices) and money-weighted return (your dollars, timing
  included), beside the same deposits put into SPY. SPY's line is on
  its adjusted closes, its total return, else on traded ones, and the
  note says so.
- How and why: TR1 to TR6, D90, D92, D94, D95 and D100, cited by number
  as the code cites them. The math is in
  [`models/ledger.py`](../../../quant_hub/models/ledger.py) (the replay),
  [`models/lots.py`](../../../quant_hub/models/lots.py) (the round trips),
  [`models/timing.py`](../../../quant_hub/models/timing.py) and
  [`models/held.py`](../../../quant_hub/models/held.py) (time- and
  money-weighted returns).

**Shows nothing?**
- "No history yet: import your broker's activity." and "No history yet.
  Import your broker's activity: Fidelity's Activity & Orders download, or
  a CSV in the generic layout (date, account, kind, symbol, quantity,
  price, commission, fees, amount).": press **Import history…**.
- "no history imported yet": **Measure timing** or **Measure returns**
  before an import.
- "none imported on Portfolio", under Exports replayed: nothing to check
  against. **Import…** an export on Portfolio.
- "`<n>` transactions, `<n>` round trips. Some holdings aren't explained:
  see Checked against your exports." Its lines say which:
  - "At the first export (`<date>`): `<SYM>` held `<n>`, the history
    reaches `<n>`": the history starts after the position was opened.
    Import older history.
  - "`<date>` → `<date>`: `<SYM>` `<n>` → `<n>`, traded `<n>`, unexplained
    `<n>`" *(from the code)*: a trade between two exports is missing or
    read as the wrong kind.
- "Nothing was imported. `<problems>`" *(from the code)*: each row's
  problem is named, and nothing is stored.
- "0 of 0 pieces and 0 of `<n>` decisions measured. …": nothing is closed
  yet, or its closes aren't stored.
- "… No closes from `<source>` for: `<SYM>`. Sync them on the Regression
  page.": that symbol has no bars from the source. **Sync** them on
  Regression, or pick another **Prices from**.
- "… SPY on traded closes, so its dividends show as drops.": SPY is
  stored with traded closes only, such as a CSV with only `close`, so
  the same dollars in SPY trail its total return by its dividends (D38,
  D162). Store its adjusted closes for the total return.
- "No returns: `<reason>`." and "No stretch of history could be priced."
  *(from the code)*: no stretch of the history has prices for what was
  held.
- "the rate is outside −99% to +1,000% a year", for the money-weighted
  return: the window is too short for an annual rate to mean anything.

## What-if

**Ctrl+K:** its name.

**For:** weight vectors run through Portfolio's analysis, side by side:
today's book, your own, or the four references. Nothing trades, and no
vector is stored as positions.

**Needs:**
- **Today's book,** Portfolio's: its newest
  [positions](../data.md#positions) snapshot, with Portfolio's Prices
  from, benchmark, lookback and rate. Until one is stored, the example
  portfolio.
- **Every name's** [daily bars](../data.md#daily-bars) from that source.
- **For the crash stress,** [French's factors](../data.md#frenchs-factors):
  **Fetch Ken French** on Data.
- **For saved sets,** nothing: they're kept in the store
  ([what-if's sets](../data.md#what-ifs-saved-sets)).

**Using it:**
- **Typed:** one holding a line (`MSFT 30`), with a name, then **Add to
  the comparison** or **Save typed**.
- **Builder,** then **Build and add:** Today; Today, picks to a total;
  Index and cash; Picks netted into the core (the benchmark, here) at a
  target β; or The four references: minimum variance, equal risk, equal
  weight and max Sharpe, labelled in-sample.
- **Compare** runs every vector. Select one in The vectors and
  **Remove** it.
- **Saved sets:** Load, Save typed, Delete.
- **The book is read when the page opens,** and again on a later show
  if an import on Portfolio, or a change to its saved settings, has
  changed it since (D162). A comparison made before stays, marked out of
  date: press **Compare** again. The Today vector becomes the new book's.
  An extension's book is read once, unless it says how to tell it has
  changed.

**Reading it:**
- **The comparison,** a column per vector: β ± SE, vol, VaR 95 and ES 99
  (a day), the lookback's drawdown, the crash stress with its band, the
  effective number of holdings, the top risk share and growth.
- **Crash stress** replays the vector's β through every crash in
  French's century of the market.
- **Risk shares:** each name's share of each vector's volatility.
- **Max Sharpe is in-sample:** fitted on the same history it's judged on,
  so it flatters itself, and the notes say so.
- **An extension's grader** adds Fails and Warns rows. Without one, they
  aren't shown.
- How and why: A2, A3, D72, D73 and D89, cited by number as the code cites
  them. The math is in [`models/whatif.py`](../../../quant_hub/models/whatif.py)
  (the builders and references) and
  [`models/stress.py`](../../../quant_hub/models/stress.py) (the crash
  stress), through [`services/whatif.py`](../../../quant_hub/services/whatif.py).

**Shows nothing?**
- "Today's book is loaded. Add vectors, then Compare.", in the header:
  the book is read. Add a vector, then press **Compare**.
- "Today's book is the example portfolio: import yours on the Portfolio
  page. Every vector is analysed as it is: `<source>` history, `<SYM>` as
  the benchmark, a `<n>`-day lookback, cash at `<rate>`.": no positions
  stored yet, and Portfolio's **Prices from** priced the example. After
  an import, it says "Today's book is `<name>`, the newest snapshot on
  Portfolio." *(from the code)*.
- "Priced from synthetic: made-up prices, not your holdings'. Pick
  massive, ibkr or file in Portfolio's Prices from." *(from the code)*:
  your import is priced from `synthetic`. Pick a real source on
  Portfolio.
- "Today's book can't be read: no positions are stored, and the example
  portfolio needs ibkr history (not connected to IBKR). Import positions
  on the Portfolio page.": IBKR is on but not connected, so Portfolio's
  Prices from is `ibkr`. Import, connect, or pick another source on
  Portfolio.
- "Today's book can't be read: no positions are stored, and the example
  portfolio needs file history (no imported `<SYM>` bars from `<date>` to
  `<date>`: import a CSV from the Dashboard's Market data card). Import
  positions on the Portfolio page.": neither a Massive key nor IBKR, so
  Portfolio's Prices from is `file`. Import positions, or pick
  `synthetic` on Portfolio to see the example.
- "Today's book can't be read: `<reason>`", with other reasons:
  - "No holding's price history loaded from `<source>`, so there's nothing
    to model. …": as on Portfolio.
  - "Portfolio's Benchmark is empty: set one on the Portfolio page",
    "Portfolio's Lookback must be a whole number of days, at least 120:
    fix it on the Portfolio page" and "Portfolio's Rate % isn't a number:
    fix it on the Portfolio page" *(from the code)*.
- "Load today's book and add at least one vector first.": **Compare**
  before the book loaded, or with no vector.
- "Today's book changed, so it was read again. Add vectors, then
  Compare." *(from the code)*, in the header, and "Today's book has
  changed since: press Compare again.", under a comparison made before:
  an import or Portfolio's settings changed while the page was hidden.
  Press **Compare**.
- "Today's book isn't loaded yet.": **Build and add** before it loaded.
- "A vector needs a name and at least one holding.": type both.
- "Crash stress needs Ken French's daily market: french/ff3.mkt_rf hasn't
  been fetched yet (Fetch Ken French on the Data page, or Ctrl+K: Fetch
  Ken French factors).": do either.
- "No β to replay: the benchmark has no history, or its returns don't
  vary.", "no β for the core `<SYM>`: it isn't held today, or the benchmark
  gives it none" and "no returns over the lookback for the references"
  *(from the code)*.

## Hedge Lab

**Ctrl+K:** its name.

**For:** puts, spreads, collars, trend, vol targeting and cash on the
book, each on one yardstick: what it cost in calm years against what it
saved in every crash. It doesn't pick a hedge.

**Needs:**
- **For the β proxy since 1926,** [French's
  factors](../data.md#frenchs-factors): **Fetch Ken French** on Data.
- **For today's mix,** Portfolio's book, as What-if reads it: its
  [positions](../data.md#positions) and [daily
  bars](../data.md#daily-bars).
- **For the option programs** (the puts, spreads and collar), FRED's VIX
  ([FRED's series](../data.md#freds-series)): `[fred] key`, then **Fetch
  FRED** on Data.
- **For today's surface,** the newest stored [option
  chain](../data.md#option-chain-snapshots) of SPX, else SPY. Without one
  the smile is flat.
- **For Also try holding,** each symbol's stored
  [daily bars](../data.md#daily-bars).

**Using it:**
- **Book:** β proxy since 1926, at the **β** you type; or Today's mix.
- **Smile:** today's surface, or flat.
- **Also try holding:** symbols to try as hedges, such as a Treasury
  fund.
- **Book value $,** optional: turns each option hedge into whole
  contracts.
- **Run every hedge,** then select a row: the frontier, the growth chart
  and the crash table follow it.

**Reading it:**
- **Every hedge:** each candidate at 25, 50 and 100%, on the days it has
  data for: Δ log growth ± SE, its cost a year in calm times, what it
  saved per crash, and the deepest fall.
- **The frontier:** cost against the average crash loss saved, dominated
  hedges dimmed. Nothing is optimized: the best-looking dot is flattered
  by being picked.
- **The crashes:** each window the market fell 15% or more, with the book
  unhedged and hedged.
- **The β proxy** holds every crash since 1926. **Today's mix** is exact
  but covers only Portfolio's lookback, which may hold no crash.
- **Today's cost** of a put or spread, with its percentile in history:
  is protection cheap or dear right now?
- How and why: HEDGE U1 to U4, D70 and D71, cited by number as the code
  cites them. The math is in [`models/hedge.py`](../../../quant_hub/models/hedge.py),
  through [`services/hedge.py`](../../../quant_hub/services/hedge.py).

**Shows nothing?**
- "french/ff3.mkt_rf hasn't been fetched yet (Fetch Ken French on the Data
  page, or Ctrl+K: Fetch Ken French factors)": the β proxy needs
  French's. Do either.
- "Not run: `<the option programs>`. FRED's VIX isn't stored for these
  days (Fetch FRED on the Data page, or Ctrl+K: Fetch FRED series).": the
  puts, spreads and collar need the VIX. The rest ran.
- "Option marks: flat smile, ρ = 1, no costs: no stored SPX or SPY
  chain.": no chain is stored, so the puts are priced off the VIX alone.
- "no positions are stored, and the example portfolio needs ibkr history
  (not connected to IBKR). Import positions on the Portfolio page.", and
  the other reasons What-if gives: Today's mix can't read the book.
- "Priced from synthetic: made-up prices, not your holdings'. Pick
  massive, ibkr or file in Portfolio's Prices from." *(from the code)*:
  Today's mix ran on your import priced from `synthetic`. Pick a real
  source on Portfolio, and run again.
- "`<SYM>`'s returns don't vary, so today's mix has no β to size a hedge
  with: change Portfolio's Benchmark" *(from the code)*: the benchmark's
  price never moves, or grows at a fixed rate. Pick another on Portfolio.
- "`<n>` windows, each the market down 15% or more; …", with 0: the
  window holds no crash. Use the β proxy.
- "no `<SYM>` bars are stored: sync it on the Regression page" and
  "`<SYM>`'s history doesn't overlap the book's" *(from the code)*: Also
  try holding needs that symbol's bars, over the book's days. **Sync** it
  on Regression, with **Back** long enough to cover them.
