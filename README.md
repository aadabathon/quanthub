# Quant Hub

A quantitative research workstation for the desktop. It's a fast Qt
interface over a layered Python core, for pricing, volatility, regimes,
backtests, portfolio risk, and a daily desk of models whose forecasts are
scored. Every model is derived in its docstring and tested against the
closed forms.

![The Markov Lab: hidden volatility regimes, filtered against the true ones](docs/images/markov-lab.png)

- **Desk:** every model's view of your book today, side by side, in
  dollars. Each model is a **voice** that states scorable claims (quantiles
  of the book's and the market's return, volatility and deepest fall, and
  the chances of falls) and what it would change. Nothing is averaged.
  Once a claim's day has passed it's scored against the no-edge baseline,
  so each voice earns a record, by market regime too.
- **Trades:** your broker's own history, imported and replayed against
  your positions exports, holdings and cash, to the cent. It shows every
  round trip, how well each entry and exit was timed against what luck
  produces, and the returns the account really had, time- and
  money-weighted, beside the same dollars in SPY.
- **Research labs:**
  - **Simulator:** GBM and Monte Carlo against the closed forms.
  - **GARCH Lab:** conditional volatility, on synthetic or real history.
  - **Options Lab:** Black–Scholes–Merton, implied vol, multi-leg
    strategies and a Monte Carlo check.
  - **Volatility Lab:** SVI/SSVI implied-vol surfaces with arbitrage
    checks, as a heatmap or a rotatable 3D surface, and the variance
    risk premium: model-free implied variance against GARCH's forecast
    and the variance delivered.
  - **Kalman Lab:** a hidden price level (and trend) filtered from noisy
    closes, with the smoother and maximum-likelihood fits.
  - **Markov Lab:** Gaussian regimes, filtered against hindsight states,
    with forecasts.
- **Research:**
  - six daily strategies with rolling training and refits
  - explicit costs and risk sizing, against matched benchmarks
  - sweeps with the deflated Sharpe ratio
  - exact saved inputs and decisions, with a cash rate that moves day by
    day (French's bills) for century-long tests
  - recorded runs: decisions made outside Research, kept with the same
    evidence as its own
  - a local paper library with PDFs, notes and links to experiments
- **Portfolio:** imported positions with option-aware risk:
  - historical and Gaussian VaR and expected shortfall
  - risk contributions and Kelly with its uncertainty
  - growth by sleeve, and α/β regressions
- **What-if:** weight vectors (typed, built from today's book, or the four
  references: minimum variance, equal risk, equal weight and an in-sample
  max Sharpe) through Portfolio's analysis side by side: β ± SE, vol, VaR,
  ES, drawdown, a century of crashes replayed at each vector's β, effective
  holdings and growth. Nothing trades.
- **Hedge Lab:** puts, spreads, collars, trend, vol targeting and cash on
  the book (a β proxy since 1926, or today's mix), each on one yardstick:
  its cost in calm years against what it saved in every crash.
- **Return histogram:** one stored security's daily, weekly or monthly
  returns against a normal, with the latest move's percentile, the
  tails and a Q-Q view. Ctrl+K finds it as `HRH` too.
- **Prices:** one stored security's daily bars as a table, newest first,
  with each day's change. NYSE holidays are named rows, and a gap in the
  store shows as missing, never filled. Exports to CSV and JSON. Ctrl+K
  finds it as `HP` and `HCP` too.
- **Overlay:** up to eight stored prices on one chart, each from the same
  base date: total return on adjusted closes, or the prices as quoted on
  a log scale, with each series' change, volatility and drawdown over the
  window. Ctrl+K finds it as `HMS` too.
- **Financials:** a company's income statement, balance sheet and cash
  flow from its SEC filings, quarterly or yearly. Quarters a filing
  doesn't report are derived from its year-to-date figures, but only
  from figures restated together. Hover any number for the filing behind
  it; export to CSV or JSON. Ctrl+K finds it as `FA` too.
- **Earnings matrix:** one line of the statements by quarter and fiscal
  year, its growth year over year or quarter over quarter, and trailing
  multiples (P/E, P/S, EV/EBITDA and more) at the latest close and at
  each past year's end. Ctrl+K finds it as `EM` too.
- **Filings:** a company's SEC profile (sector, exchanges, fiscal-year
  end, former names) and every filing it has made, latest first,
  filtered by kind, form or date, each opening on EDGAR. Ctrl+K finds it
  as `CF` too.
- **Dividends and Short interest:** a stock's dividend history with its
  12-month and indicated yields and growth, and FINRA's twice-monthly
  short interest with days to cover, from Massive's free plan, kept so
  the history grows. Ctrl+K finds them as `DVD` and `SI` too.
- **Insiders:** a company's directors, officers and 10% owners buying
  and selling, from their SEC Forms 3, 4 and 5: open-market purchases and
  sales over 3, 6 and 12 months, the share of sales under 10b5-1 plans,
  each month's dollars beside the price, and every transaction, with
  amendments counted once. **Fetch history** loads the SEC's quarterly
  insider files for every company (three years, or back to 2006), for each
  company's history and an **Across companies** view of who's buying.
  Ctrl+K finds it as `INS` too.
- **Events:** companies' filings, insiders' trades, dividends, splits and
  short interest on one dated timeline, for the companies you enter or the
  Markets watchlist, with what's ahead: the next results (estimated from
  last year's, ±7 days in 96% of past releases), declared dividends' dates
  and the annual meeting. Each filing says when the market saw it: before
  the open, during the session or after the close. Ctrl+K finds it as
  `EVT` too; `py -3.12 -m quant_hub.timeline MSFT AAPL` prints the same
  rows (`--json` for an agent).
- **News:** Massive's news about a company or the Markets watchlist,
  stored: the headline, publisher, time in New York with the session that
  saw it, and Massive's sentiment label with its reasoning (Massive's, not
  a voice). "About it" keeps the articles Massive lists the company first
  in. Fetch takes 90 days, then what's new; **Fetch 2 years** takes the
  free plan's reach. The daily run fetches the held names' news. The free
  plan's news is commentary and press releases, not a wire. Ctrl+K finds
  it as `N`, `CN` or `NH`; `py -3.12 -m quant_hub.news MSFT --days 7`
  prints the same rows, and Events shows them as a News category.
- **Description:** a company at a glance: its SEC profile, the cover
  page's shares and public float, price, valuation (the Earnings matrix's
  trailing multiples), dividends, β on SPY, short interest and six months
  of insiders' trades, with a button to each page beside it. Ctrl+K finds
  it as `DES` too.
- **Movers:** a session's most active stocks, gainers, losers and dollar
  volume, with market caps from the SEC's share counts, from every US
  stock's day kept in the store (Massive's free plan; two years
  backfilled on request). Ctrl+K finds it as `MOST` too.
- **Heatmap:** the S&P 500, the Dow or your watchlist as a treemap by
  sector, sized by index weight (from the fund's SEC filings) or market
  cap, colored by the session's change, with a sector zoom, a table and
  the day's movers. Ctrl+K finds it as `HMAP` or `IMAP` too.
- **Valuation:** a discounted cash flow from a company's SEC filings.
- **Market data:** daily history is validated and kept in a local SQLite
  store through a coverage-aware cache. Data comes from CSV imports or,
  optionally, Interactive Brokers.
- **Free data, kept locally:** Ken French's factors, FRED's series, the
  Treasury curve, inflation, labor and funding rates from Massive, your
  copy of Shiller's monthly data, funds' holdings from SEC N-PORT, and a
  daily option-chain snapshot. The **Data** page shows what's stored,
  where it came from and how fresh it is.

The synthetic labs know the true process, so they show the truth and the
estimate side by side. **Quant Hub never places orders.** Brokerage access
is read-only, and there is no order code.

## Clone it, and an agent is ready

Open a [Claude Code](https://claude.com/claude-code) chat in this
repository and its routines are there. The agent runs Quant Hub's own
commands, never analytics of its own, and you make every trade.

| type | when | what you get |
|---|---|---|
| `/setup` | first | an interview that writes your profile: how you want the agent to work |
| `/morning` | before the open | the desk's health, what moved, today's events |
| `/week` | once a week | every voice in your units, the record, the news, the questions to settle |
| `/consider trim MSFT by 5` | before a trade | the desk on it, your record on trades like it, the strongest case against |
| `/review` | after trades | each trade beside what the desk said that day and what you expected |
| `/scorecard` | monthly | you, the agent and every model against a no-edge baseline, on the same claims |

- **The agent is a voice too.** Its forecasts are recorded and scored
  like the models', and so are yours when you record them.
- **Your profile** (below) is how it talks to you, never what you hold.
- **What carries between chats is in files:** its briefs and claims go to
  `~/.quant_hub/agent/`, outside the repository. [TRADING_CHAT.md](TRADING_CHAT.md)
  is the brief it follows.

| | |
|---|---|
| ![Simulator](docs/images/simulator.png) | ![Volatility Lab](docs/images/volatility-lab.png) |
| ![Options Lab](docs/images/options-lab.png) | ![Markov Lab](docs/images/markov-lab.png) |

## Getting started

On Windows, install Python 3.12, then run:

```bash
git clone https://github.com/aadabathon/quanthub.git
cd quanthub
py -3.12 -m pip install -e ".[dev]"
py -3.12 -m quant_hub          # or the quant-hub launcher (windowed)
py -3.12 -m pytest -q          # no display or network required
```

**No broker is needed.** The synthetic labs and Research work as soon as
the app opens:
- In Research, press **Run** for a random-walk control.
- Then choose **Planted trend** and a short momentum lookback, to test
  whether a rule can find a known mechanism.

These are simulated worlds, not forecasts. To use your own daily
histories, import them with Dashboard → Import CSV…, then select `file`
and its price basis in Research.

**The desk runs best daily.** `py -3.12 -m quant_hub.snapshot` scores
what's due, takes the day's snapshot and copies the store to a dated
backup, with no window. Schedule it once a day (Windows Task Scheduler
works), and each voice's record grows whether or not the app is open. Before
the open is a good time: Massive's free plan serves a day's bar the next
morning, so a run after the close prices the day before. Each run records what it did, so `py -3.12 -m quant_hub.desk status`
can tell you whether last night's run worked.

**Brokerage support is optional.** Install it with
`py -3.12 -m pip install -e ".[dev,ibkr]"` and follow the IBKR setup
below. The app never connects or reconnects on its own.

**Then read the [user guide](docs/guide/README.md).** Most pages show
nothing until something is fetched, often on another page. The guide
says which button on which page fills each one, and its first run
takes a fresh install to every page showing something.

## Architecture

Imports point strictly downward; `tests/test_layering.py` enforces this.

```
gui/            PySide6 (Qt) presentation with pyqtgraph charts: renders
                state, forwards intent. No math, no broker calls.
services/       Application facade (MarketService), cache/sync layer,
                page-facing data assembly. Never the GUI toolkit or ibapi.
models/         Pure quantitative models (Black-Scholes, strategies, GARCH,
                SVI/vol surfaces, Monte Carlo, shared optimizer).
data/           Pure domain: PriceHistory/Quote/OptionChain types, GBM
                generator, simulation, return/risk analytics, validation.
                Usable from notebooks/scripts with zero GUI machinery.
broker/         Infrastructure. The ONLY package that imports ibapi.
                Read-only: there is no order code.
storage/        SQLite persistence (stdlib sqlite3) for acquired bars and
                per-page UI state; DB at ~/.quant_hub/market_data.db.
visualization/  Matplotlib figures for scripts and notebooks.
events.py       Thread-safe bus: background threads publish, GUI drains.
tasks.py        TaskRunner: one worker thread; results land on the GUI thread.
core.py, app.py Composition root: the one place everything is wired.
```

### Concurrency model

Two rules produce the whole design:

1. **Only the GUI thread touches widgets.** Background work re-enters the
   GUI through one 16 ms `QTimer` pump (`MainWindow._pump`) that drains the
   event bus and the task-result queue.
2. **ibapi's callback/threading model never leaves `broker/ibkr.py`.** The
   network thread's callbacks fill per-request buffers and set
   `threading.Event`s; callers see plain blocking methods with timeouts that
   raise `BrokerError`. The GUI invokes those via `tasks.py`
   (`submit(fn, on_done, on_error)` — callbacks run on the GUI thread).

### Data flow

```
page action ── TaskRunner (worker thread)
    ├─ synthetic experiment (GBM, GARCH, SSVI chain) ── true process known
    └─ MarketService ── named source (no global "active" source)
         ├─ SyntheticSource ── GBM generator ──► PriceHistory
         └─ CachedSource ── SQLite hit? ──────► PriceHistory
              └─ miss/partial: IBKRSource ── IBKRBroker ── TWS
                 └─ validate ── persist ── serve from store
    then pure models/analytics ──► one immutable result
    └─ queued ── pump ── every chart and stat on the page renders from it
```

Every consumer works from the same validated `PriceHistory`, so code is
source-agnostic.

[ARCHITECTURE.md](ARCHITECTURE.md) has the full module map, the page
responsibilities and the GUI conventions.

## Settings

The first run writes `~/.quant_hub/settings.toml`, a commented file of the
defaults. Edit it and restart. It sets:
- where the market-data store lives
- whether and how to reach Interactive Brokers
- your SEC identity, for anything fetched from the SEC: companies' filings,
  insiders, funds' holdings and share counts
- your free FRED key, for the VIX, the bill rates, breakevens, real yields
  and the dollar index
- your free Massive key, for daily bars without TWS and the economy data
- where the daily run copies the store, and how many copies it keeps
- which option chains to snapshot each trading day
- whether installed extensions add their pages
- which other folders an export takes along

**Don't use IBKR?** Set `enabled = false` under `[ibkr]`, and its controls
and sources disappear. The app is complete on synthetic data without it.

**A mistake in the file never stops the app.** It's reported in the log,
and that setting keeps its default.
`QUANT_HUB_SETTINGS=path/to/other.toml` uses another file.

**The store is versioned.** Before an update changes its schema, the app
copies the whole database into `~/.quant_hub/backups/`. It never deletes
those copies itself.

## Your profile

The agent's routines read `~/.quant_hub/profile.toml`, beside the
settings: what to call you, how much to explain, your goals in your
words, your schedule, how blunt to be, and what risk you've said you'd
accept, which the agent argues with but never enforces. Every field is
optional, and it never holds holdings, balances or account numbers; the
desk reads those from your broker's files. Your thesis goes in
`thesis.md` beside it.

```bash
py -3.12 -m quant_hub.profile --template   # a commented profile of the defaults: save it as profile.toml, in UTF-8
py -3.12 -m quant_hub.profile              # check yours: each problem, and which fields are defaults
```

**A guard for your commits.** Once your profile names your download
folders, turn on the holdings scan for your clone. Every commit is then
checked against the symbols, account ids and balances in your own
downloads, read fresh each time and never written down, and refused if it
carries any of them. `/setup` offers it.

```bash
git config core.hooksPath .githooks
```

## Exporting everything

Git holds the code. Everything else, including the desk's record, your
decisions and your imports, lives in `~/.quant_hub`, and none of it can be
rebuilt. **Export everything…** (on the Data page, or in Ctrl+K) writes it
all into one zip:

| in the zip | what |
|---|---|
| `store/` | the store, copied consistently while the app runs |
| `tables/` | every table as CSV, with `schema.sql` to recreate them in any SQLite |
| `home/` | the state folder as it is on disk |
| `include/` | the folders in `[export] include`, such as your broker downloads |
| `README.md` | what each part is, what was left out, and how to read it without Quant Hub |
| `MANIFEST.json` | every file's size and SHA-256, and every table's rows |

```bash
py -3.12 -m quant_hub.export                       # into your home folder
py -3.12 -m quant_hub.export --out D:/backups      # or a folder, or a .zip path
py -3.12 -m quant_hub.export --verify quanthub-export-20261130-070512.zip
```

- **What's left out by default:** keys in TOML files (fetch them again
  from their provider; `--with-keys` keeps them) and the store's older
  copies (`--with-backups` takes them). The README lists everything that
  was left out, and why.
- **It only reads.** The store is copied through SQLite's online backup,
  so the app and the daily run can keep it open.
- **It holds your data.** Keep the archive as private as a bank
  statement.

**Restore puts it back,** with Quant Hub closed:

```bash
py -3.12 -m quant_hub.restore quanthub-export-20261130-070512.zip --dry-run   # what it would do
py -3.12 -m quant_hub.restore quanthub-export-20261130-070512.zip             # do it
py -3.12 -m quant_hub.restore quanthub-export-20261130-070512.zip --home D:/drill --include-to D:/drill-home
```

- **It checks first.** An archive with any problem, or a store from a
  newer Quant Hub, is refused before anything changes.
- **It never deletes.** Whatever is in the way is renamed to
  `<name>.before-restore-<time>` beside it. If the app still has the store
  open, that rename fails, every rename is undone, and nothing changes.
- **`--home` restores into another folder,** for a drill or a look. The
  store stays inside that folder, whatever the restored settings said, and
  include folders go back only with `--include-to`, so nothing else is
  touched.
- **Keys** come back commented out; it lists each one to put back.

**Off the machine, every day, encrypted.** A copy on the same disk doesn't
survive the disk. With `[backup] offsite` set, each daily run also exports
everything, encrypts it with gpg (Git for Windows ships one), and puts it
in a folder a cloud drive syncs, keeping the newest 14 and one a month for
24 months. The run holds no secret: the archive is encrypted to a key's
public half, and its secret half lives off the machine. Setting it up, once:

1. **Make the key,** with a passphrase of its own:
   `gpg --quick-generate-key "Quant Hub backup" default default never`
   (`never`: an expired key would stop the daily copy).
2. **Keep its secret half off the machine:**
   `gpg --export-secret-keys --armor <fingerprint>` into your password
   manager, and onto a USB stick or paper; then delete the exported file.
   **Without it no copy can be opened.**
3. **Set** `offsite` and `recipient` (the fingerprint, from
   `gpg --list-keys`) under `[backup]` in `settings.toml`.
4. **Run the daily run once** (`py -3.12 -m quant_hub.snapshot`) and see the
   `.zip.gpg` arrive; `python -m quant_hub.desk status` shows its age.
5. **Prove it:** on a scratch keyring, import the key from its stored copy
   and restore the cloud copy into another folder:
   `py -3.12 -m quant_hub.restore <the .zip.gpg> --home D:/drill`. gpg asks
   for the passphrase. Until that works, there's no backup.

## Free data

Each source's terms were read before it was added, and each series is
stored as fetched, with its citation and the file's SHA-256. The Data
page lists them, and Ctrl+K fetches each one on the worker thread:

| Source | What | How |
|---|---|---|
| Ken French's data library | daily Fama–French factors and momentum, from 1926 | **Fetch Ken French factors**; refetched when a week old |
| FRED | eight daily series: the VIX (`VIXCLS`), the 3-month bill and the 3-month Treasury, the 5- and 10-year breakevens and inflation-indexed yields, and the broad dollar index | **Fetch FRED series**, with a free key in `[fred] key` |
| Robert Shiller's data | monthly S&P price, dividends, earnings, CPI, the 10-year yield and CAPE, from 1871 | download `ie_data.xls`, save its Data sheet as CSV, then **Import Shiller CSV…** |
| SEC N-PORT | a fund's full holdings as filed | **Fetch fund holdings…**, with `[sec] identity` |
| Interactive Brokers | a snapshot of each option chain in `[collect] chains` | once a trading day, when TWS connects after the open |
| Massive (formerly Polygon) | daily stock bars without TWS, two years back on the free plan | choose **massive** as a page's source, with a free key in `[massive] key` |
| Massive's economy data | the Treasury curve (daily, from 1962), inflation and its expectations, labor, and the funding rates (effective fed funds, SOFR, IORB): 32 series, each matched to its FRED series, with its publisher cited | **Fetch economy data**, with the same `[massive] key`; five calls, about a minute |

**On the terms:** FRED asks for its credit line ("This product uses the
FRED® API but is not endorsed or certified by the Federal Reserve Bank of
St. Louis"), and its third-party series are for personal use. Cboe's
terms don't allow storing its VIX file, so the VIX comes from FRED.
Shiller's data is read from your own download and never redistributed.
Massive's terms allow personal, non-commercial use, including storing the
data. They don't allow redistributing it or using it to train an AI or
machine-learning model, and stored copies must be deleted within 30 days
if the license ends. Its bars are kept under their own source name, so
they can be removed alone.

## Importing data

The Dashboard's Market data card imports CSV files of daily bars (its menu:
Import CSV…). Imported bars are validated like any other provider's and
stored under the source `file`, which every page can then use. The generic
layout:

```text
date,open,high,low,close,volume,adj_close
2024-01-02,472.16,473.67,470.49,472.65,123623700,466.71
```

- **Columns:** any case and order, and other columns are ignored.
  - `close` is the price as traded; `adj_close`, adjusted for dividends
    too.
  - A file needs at least one of the two, and stores the bases it has.
  - `open`, `high`, `low` and `volume` are optional.
- **Dates** are YYYY-MM-DD.
- **Symbols:** a `symbol` column lets one file hold several. Without one,
  the file name is the symbol (`SPY.csv`), or the app asks.
- **Bad rows** fail validation and are dropped and reported.

Stooq downloads use this layout as they are. Nasdaq.com and Yahoo Finance
downloads are recognized by their headers.

## The desk

The Desk page reads the stored snapshots; nothing on it changes one.

- **A snapshot** freezes today's book (the newest positions export rolled
  forward by your history), priced on the last day every holding has a
  close, with SPY beside it, and every voice's claims. It's canonical JSON
  with a SHA-256, stored once, and written beside the store for you or an
  LLM to read. There's one per data day.
- **The voices:**

  | Voice | What it assumes |
  |---|---|
  | baseline | no edge: a driftless random walk at recent volatility; every other voice is scored against it |
  | garch | volatility clusters (GARCH(1,1)); proposes less risk when the next month looks rougher than usual |
  | regimes | the market has states (a hidden Markov model), each with its own drift |
  | bootstrap | the tails are what they've been: history resampled in blocks |
  | tail | the next year is one of the market's last hundred, scaled by your book's β |

- **The page:** each voice's 90% range, middle half and median for 5, 21,
  63 or 252 sessions in dollars; where they agree and disagree; what each
  would do, and what that change does under every voice's claims; each
  voice's reasoning and the papers it rests on.
- **The record:** once a claim's day has passed, what happened is fetched
  and the claim scored (quantile score for bands, Brier for chances). Each
  voice's skill is the share of the baseline's lost points it saves, and a
  t-test on claims whose windows don't overlap says whether that's more
  than luck. Calibration shows how often each band line was crossed. All
  of it again within calm, middling and stormy markets.
- **Your decisions:** on the Desk page, or from a terminal or an agent,
  record what you decided and at least one claim of what you expect. It's
  scored like a voice under your name:

  ```bash
  py -3.12 -m quant_hub.decide --claim "MSFT.return@21 q -12%,-4%,1%,6%,15%" \
      --claim "book.fall@63 >= 10% p 25%" --trade "MSFT +5" --why "earnings drift"
  py -3.12 -m quant_hub.decide --json decision.json     # the form an agent writes
  py -3.12 -m quant_hub.decide --list
  ```

  A decision cites the newest snapshot's hash and is never changed.
- **Reading the desk** without the window, yourself or through an agent:

  ```bash
  py -3.12 -m quant_hub.desk status              # is it current? if not, why
  py -3.12 -m quant_hub.desk view                # the Desk page, in a terminal
  py -3.12 -m quant_hub.desk changes --since 2026-11-20   # what moved since then
  py -3.12 -m quant_hub.desk record              # everyone's record, yours too
  ```

  `status` checks the last daily run, the snapshot's age, the book's
  export and history, and the backup, and exits 1 when something's wrong.
  `whatif --trade "MSFT -5"` (or `"MSFT -$500"`, repeatable) shows every
  voice's claims on the book after trades you're weighing, beside the book
  as held, at the snapshot's closes. Nothing is stored. `scorecard` sets
  you, and an agent recording decisions, against the baseline and head to
  head with every voice and each other, on only the claims you share.
  Add `--json` to any of them, or to `decide --list`, for an agent: the
  same numbers, every unit named, so it reads what the desk computed
  rather than computing its own.

## Your trades

The Trades page imports your broker's transaction history: Fidelity's
Activity & Orders download as it is, or this generic layout.

```text
date,account,kind,symbol,quantity,price,commission,fees,amount,settle_date
2026-03-02,Brokerage,buy,AAPL,10,227.52,0,0,-2275.20,2026-03-03
```

- **Overlapping downloads are fine:** each transaction is stored once.
- **Checked against your exports:** the history is replayed to every
  positions snapshot imported on Portfolio. Every holding is checked, and
  every export's cash is checked **to the cent**: a cash line is the core
  money-market fund only, so short-sale proceeds, unsettled trades and a
  margin loan don't show in it, and the check accounts for each.
- **Round trips:** FIFO, flat to flat, P&L from the cash, with the lots'
  basis checked against your broker's.
- **How well you got in and out:** for each entry and exit, how many days
  around it would have been better, against the exact law of luck; what
  the stock did after, beyond the market; and where the P&L came from:
  the market, the stock, your fills and costs.
- **As you held it:** the account's value day by day, its time-weighted
  return (your choices) and money-weighted return (your dollars, timing
  included), beside the same deposits put into SPY. The Portfolio page
  can replay its history this way too.
- **From a terminal or an agent:**

  ```bash
  py -3.12 -m quant_hub.trades import-activity Accounts_History.csv
  py -3.12 -m quant_hub.trades import-positions Portfolio_Positions.csv
  py -3.12 -m quant_hub.trades trips --since 2026-11-01   # and the trades since
  py -3.12 -m quant_hub.trades timing                     # against luck
  py -3.12 -m quant_hub.trades held                       # returns as held
  ```

  `--json` gives an agent the same numbers, every unit named. An export
  imported before is refused, and nothing is stored.

## Portfolio

The Portfolio page imports a broker's positions CSV (Import positions…)
and shows its risk.

- **Headline:** volatility, one-day VaR and expected shortfall (historical
  and Gaussian), beta to a benchmark, and the worst drawdown today's mix
  would have had over the lookback.
- **Holdings table:** each holding's share of the value beside its share of
  the risk, sorted by risk.
- **Sizing:** Kelly leverage, shown with its standard error.
- **Growth:** today's mix's growth rate, CAGR and vol drag, from the
  replay with options repriced in full.
  - Each sleeve's contribution and verdict: adds, oversized, undersized
    or costs.
  - Its minimum-variance size (the hedge ratio, well estimated) and its
    growth-optimal size (shown with its much larger error).
  - A read-only what-if, and the options book's greeks and annual carry.
- **Regressions:**
  - each holding's and the portfolio's α and β on the benchmark, and on up
    to three extra factor ETFs
  - Newey–West errors, and optionally the Dimson sum β for stale prices
  - a rolling β for any row
  - the residual links between holdings, strongest first: are the streams
    orthogonal?

**Fidelity's downloads are read as they are:**
- the Portfolio Positions download, one account per row
- the Positions view's download, which has no account column, so all its
  rows count as the view's account (e.g. "All Accounts")

To keep accounts apart, export each account from the Positions view and
select all of the day's files in one import. They become one snapshot,
with the accounts in the account selector.

**Any other broker works through the generic layout:**

```text
symbol,quantity,price,cost_basis,account
AAPL,50,227.52,7500,Brokerage
-AAPL260116C250,-1,4.15,,Brokerage
CASH,1250,,,Brokerage
```

- Options are `ROOT YYMMDD C|P STRIKE`, contracts negative when short.
- Imports are kept as dated snapshots.
- **A file imported twice is caught before it's stored,** by its hash.
  The page names the earlier import and asks: a second copy of an older
  file would become the newest snapshot, and the change would read as
  trades that never happened.
- **Deleting a snapshot backs the store up first.**
- Before any import, the page shows a $100,000 example portfolio.

## Valuation

A discounted cash flow from a company's SEC filings.

- **Company:** type a ticker or CIK. Its 10-K facts come from the SEC's free
  companyfacts API and are kept in the local store; Refresh refetches.
  Every gap in the filings is named with its reason, never filled in.
- **Assumptions:** seeded from the company's own trailing averages, and
  editable as one number for every year, or one per year
  (`12, 10, 8, 6, 5`).
  - The conventions are choices: the terminal cash flow (last-year or
    steady-state), value as of the year end or today, and netting
    marketable securities.
- **Result:** value per share, the EV bridge with the terminal value's share
  of it, the projection, a WACC × terminal-growth grid, and what the price
  implies: every growth rate and WACC that gives it, and whether there can
  be only one.
- **Price:** from a source (its quote, else its last close) or typed, for the
  margin of safety.
- **Screen:** your holdings or a list of tickers, each seeded from its own
  filings, ranked cheapest first, exported as CSV.
- **Saved valuations:** immutable records. Reopening one says whether the
  filings have changed since.

The SEC asks every program that downloads its filings to say who is asking,
so add your name and email to `settings.toml`:

```toml
[sec]
identity = "Your Name you@example.com"
```

**Limits:**
- Filings already in the store work without an identity.
- An unlevered DCF is the wrong model for banks, insurers and REITs.
- IFRS filers aren't mapped yet.

## Research workspace

**Experiments** has Data, Rule and Costs forms.
- **Windows:** training prices precede each test block, and reported
  returns exclude the warm-up.
- **Rules:** momentum, mean reversion, Kalman trend and level, GARCH
  volatility targeting, and Markov calm-regime.
  - They use equal asset budgets with a volatility target and a long/cash
    exposure cap.
  - Model rules refit on rolling training windows and use forward filters.
- **The benchmark** enters an equal-weight buy-and-hold basket on the same
  dates, with the same costs. Its exposure is 100%, whatever the risk
  target.

**What you can inspect:** equity, drawdown, rolling Sharpe, exposure,
trade notionals, fees and fit windows. Each rule's threshold is explained.

**Sweeps** vary the signal or risk window and the threshold. GARCH uses
individual experiments instead.
- All trials and the sweep manifest are saved.
- The deflated Sharpe ratio assumes IID returns and an effective
  independent-trial count that you choose.
- A selected test window is **not an untouched holdout**. Searches you ran
  outside the grid still count when you weigh the evidence.

**Saved runs** replay the exact captured prices and target weights. They
don't fetch newer bars or refit.
- Each run keeps its configuration, provenance, fitted parameters,
  software source fingerprint, statistics and an editable conclusion.
- Reopening one warns if the implementation has changed.
- The close-t execution convention is idealized. Impact, taxes, borrow
  costs and serial-dependence corrections are outside v1.

**Papers** keeps your reading next to your experiments.
- **What it holds:** PDF imports, source-only references, metadata,
  topics, reading status, searchable notes, and links to experiments.
- **Five foundational references** seed the catalog. Their PDFs aren't
  bundled: import your own files, or attach a PDF to an existing
  reference.
- **Where the files go:** imported copies live in `market_data.papers/`
  beside the SQLite store, named by content hash.
- **Back up both** the database and that folder: schema backups copy the
  database only.
- **Attach PDF…** can repair a missing file without replacing its notes.

The pure engine also runs from Python. Target weights use decision dates
and earn the following session's return. Costs include entry and
drift-driven rebalancing, paid from equity.

```python
import pandas as pd
from quant_hub.models.backtest import BacktestConfig, backtest
from quant_hub.models.backtest_stats import performance_summary

dates = pd.bdate_range("2025-01-02", periods=4)
prices = pd.DataFrame({"ASSET": [100, 110, 99, 105]}, index=dates)
targets = pd.DataFrame({"ASSET": [0.0, 1.0, 1.0]}, index=dates[:-1])
run = backtest(prices, targets, BacktestConfig(half_spread_bps=2, commission_bps=1))
report = performance_summary(run.net_returns, turnover=run.turnover)
# The first 10% jump was observed before entering: the strategy does not earn it.
print(run.equity)
```

- **`walk_forward_targets`** passes only training history to fitting, and
  history through the decision date to prediction.
- **Sharpe inference** assumes independent returns. The deflated Sharpe
  ratio also needs the recorded trial Sharpes and an explicit
  independent-trial count.
- **The derivations** for the accounting and the statistics are in the two
  modules' docstrings.

## Price bases

Every series is either **traded** (as it traded, split-adjusted) or
**adjusted** (for dividends too, so returns are total returns).
- The GARCH, Kalman and Markov Labs have a Prices choice, Adjusted by
  default. Price displays use traded prices.
- From IBKR, adjusted prices are refetched whole once a day, since every
  dividend rescales the past.
- A split after the cache stored a symbol is detected and repaired.

## Optional IBKR setup

Run TWS or IB Gateway with API access enabled (Configure → API → Settings →
"Enable ActiveX and Socket Clients").
- **Ports:** the default settings target live TWS on `127.0.0.1:7496`.
  Paper TWS is 7497, and IB Gateway is 4001 (live) or 4002 (paper): set
  `port` in settings.toml.
- **Enable TWS's Read-Only API.** The app contains no order code, so a
  read-only socket loses nothing.
- **TWS is optional.** The app works fully on synthetic data without it.

**Your accounts.** Portfolio's **From IBKR** button reads the login's
accounts, positions and balances. The read is read-only, and is kept as a
snapshot like a file import.
- Stocks, ETFs and US equity options are modelled. Each account's cash
  comes from its balances.
- Anything else, and anything not in USD, is left out and named.
- Positions are valued at the price source's last close.

**The `ibapi` version.** PyPI's `ibapi` is the old 9.81 build. Reading
accounts needs IBKR's current 10.x API, which isn't on PyPI.
1. Download the TWS API from IBKR's site (it asks you to accept its
   license).
2. Install its Python client:

       py -3.12 -m pip install "<the unpacked folder>/IBJts/source/pythonclient"

3. Check the version: `py -3.12 -m pip show ibapi`.

The broker code reads both versions. It checks the installed `error()`
signature, because 10.33 inserted a timestamp before the error code.

## Extending Quant Hub

Another package can add pages and Ctrl+K commands without editing Quant
Hub. It declares an entry point in its `pyproject.toml`:

```toml
[project.entry-points."quant_hub.extensions"]
mine = "my_package.app:contribute"
```

At startup Quant Hub calls `contribute(core)` with its wired services, and
gets back an `Extension`: the pages (each with a sidebar title, an icon,
a section and the page it follows), the commands, and a `shutdown`. An
editable install (`pip install -e`) is all the setup it needs. One that
fails is logged and skipped, never stopping the app, and a title or
command name already taken is refused. Quant Hub never imports an
extension: `tests/test_layering.py` fails if it does.

An extension can also supply **today's book**: what What-if and the Hedge
Lab analyse, with its own history source, benchmark, lookback, rate,
sleeves and core. Without one they read the newest Portfolio snapshot with
Portfolio's settings. It can supply a **grader** too, which grades every
What-if vector against its own rules and adds Fails and Warns to the
comparison. `quant_hub/services/book.py` defines both.

An extension can add **voices to the desk** too, each a `VoiceSpec`: a
name, a function from the book and its daily returns to the voice's
claims, and its papers from the canon. The desk runs them after its own,
wherever its own run: the app's takes, `python -m quant_hub.snapshot`
and `python -m quant_hub.desk whatif`. Their claims are journaled and
scored like any voice's. A name already on the desk is refused, and a
voice that raises is silent for that snapshot, with the reason, instead
of stopping it.

`[extensions] enabled = false`, or `QUANT_HUB_NO_EXTENSIONS=1` for one
run, turns them off. `quant_hub/extensions.py` has the details.

## Quantitative code conventions

`data/synthetic.py` (GBM) is the exemplar every model follows:
- the mathematical description and its discretization in the module
  docstring
- assumptions and units stated
- validated inputs
- tests that include statistical checks against closed-form moments

Models never import GUI or broker code. Each paper a model implements is
in the literature canon (`quant_hub/data/canon/`), with its DOI checked.

## Status

Version 1.1 runs on Windows with Python 3.12. The suite needs no display
and no network. What comes next, in order, is in
[ROADMAP.md](ROADMAP.md).

## License

MIT. See [LICENSE](LICENSE).
