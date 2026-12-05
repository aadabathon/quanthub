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
rebuilt. **Export everything…** writes it all into one zip, `quant_hub.restore`
puts it back, and the daily run can keep an encrypted copy off the machine.
What's in the zip, restoring, and the one-time key steps for the copy off
the machine are in the guide's
[exporting everything](docs/guide/data.md#exporting-everything).

## Free data

Ken French's factors, FRED's series, Massive's daily bars and economy
data, your copy of Shiller's data, funds' holdings from the SEC, and the
option chains IBKR serves: what each gives, its terms, the setting it
needs and the button that fetches it are in the guide's
[what feeds what](docs/guide/data.md). The Data page shows what's stored.

## Importing data

The Dashboard imports CSV files of daily bars (Import CSV… on its Market
data card). The layout, and the downloads read as they are, are in the
guide's [CSV files](docs/guide/data.md#csv-files).

## The desk

Every voice's view of your book, frozen once a day and scored, and your
own decisions scored beside them. What it needs, how to read it and the
voices are in the guide's [Desk](docs/guide/pages/book.md#desk); reading
it from a terminal is in [commands.md](docs/guide/commands.md#desk).

## Your trades

The Trades page replays your broker's history against your positions
exports. Its layout, its checks and how to read it are in the guide's
[Trades](docs/guide/pages/book.md#trades).

## Portfolio

The Portfolio page imports your positions and shows their risk. The
files it reads, its numbers and how to read them are in the guide's
[Portfolio](docs/guide/pages/book.md#portfolio).

## Valuation

A discounted cash flow from a company's SEC filings, with a screen and
saved valuations. What it needs, its controls and its conventions are
in the guide's [Valuation](docs/guide/pages/companies.md#valuation).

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

Every series is traded or adjusted (D38). What each means, and which
pages use which, is in the guide's
[price bases](docs/guide/pages/markets.md#price-bases).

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
accounts, positions and balances, read-only. What it keeps and what it
leaves out are in the guide's [Portfolio](docs/guide/pages/book.md#portfolio).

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
