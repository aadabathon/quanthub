# Quant Hub

A quantitative research workstation for the desktop. It's a fast Qt
interface over a layered Python core, for pricing, volatility, regimes,
backtests, portfolio risk, and a daily desk of models whose forecasts are
scored. Every model is derived in its docstring and tested against the
closed forms.

![The Markov Lab: hidden volatility regimes, filtered against the true ones](docs/images/markov-lab.png)

**Its 40 pages,** a line each. Each name links the page's entry in the
[user guide](docs/guide/README.md): what the page needs, which button on
which page fetches it, and how to read what it shows. In the app, F1 or
the **?** beside the search opens the page's entry beside it.

**Your book**
- **[Desk](docs/guide/pages/book.md#desk):** every model's view of your
  book today, in dollars. Each model is a voice whose claims are scored
  against a no-edge baseline, so each earns a record.
- **[Alerts](docs/guide/pages/book.md#alerts):** your own prices, day's
  moves and dates, checked after each session, with your reason and what
  you did about it.
- **[Portfolio](docs/guide/pages/book.md#portfolio):** your imported
  positions with option-aware risk: VaR, expected shortfall, risk
  contributions, Kelly and α/β.
- **[Trades](docs/guide/pages/book.md#trades):** your broker's history,
  replayed against your positions exports to the cent, with each round
  trip's timing against luck and the returns the account really had.
- **[What-if](docs/guide/pages/book.md#what-if):** weight vectors through
  Portfolio's analysis side by side, with a century of crashes replayed at
  each one's β. Nothing trades.
- **[Hedge Lab](docs/guide/pages/book.md#hedge-lab):** puts, spreads,
  collars, trend, vol targeting and cash on the book, each costed against
  what it saved in every crash.
- **[Dashboard](docs/guide/pages/book.md#dashboard):** what the store
  holds, a stored security's chart and a model sandbox. It imports CSV
  files of daily bars.

**The labs and Research**
- **[Simulator](docs/guide/pages/labs.md#simulator):** GBM and Monte
  Carlo against the closed forms.
- **[Options Lab](docs/guide/pages/labs.md#options-lab):**
  Black–Scholes–Merton, implied vol, multi-leg strategies and a Monte
  Carlo check.
- **[GARCH Lab](docs/guide/pages/labs.md#garch-lab):** conditional
  volatility, on synthetic or real history.
- **[Volatility Lab](docs/guide/pages/labs.md#volatility-lab):** SVI/SSVI
  implied-vol surfaces with arbitrage checks, as a heatmap or in 3D, and
  the variance risk premium.
- **[Kalman Lab](docs/guide/pages/labs.md#kalman-lab):** a hidden price
  level, and trend, filtered from noisy closes.
- **[Markov Lab](docs/guide/pages/labs.md#markov-lab):** Gaussian regimes,
  filtered against the true states, with forecasts.
- **[Research](docs/guide/pages/labs.md#research):** backtests that walk
  forward with explicit costs, sweeps with the deflated Sharpe ratio,
  saved runs that replay exactly, and a library of papers.

**Markets and prices**
- **[Markets](docs/guide/pages/markets.md#markets):** your watchlist's
  quotes, each with its source and time, and what the store holds.
- **[Movers](docs/guide/pages/markets.md#movers):** a session's most
  active stocks, gainers, losers and dollar volume, from every US stock's
  day.
- **[IPO](docs/guide/pages/markets.md#ipo):** the offers, upcoming and two
  years back, and how each traded over its first day, week and month.
- **[Heatmap](docs/guide/pages/markets.md#heatmap):** the S&P 500, the
  Dow or your watchlist as tiles by sector, colored by the session's
  change.
- **[Screener](docs/guide/pages/markets.md#screener):** every listed
  company, filtered on market cap, P/E, P/S, P/B, P/CF, revenue growth and
  sector, from the SEC's filings.
- **[World](docs/guide/pages/markets.md#world):** countries, regions and
  commodities through US-listed funds, with each one's change over a day,
  a week, a month and the year, and its place in the year's range.
- **[Chart](docs/guide/pages/markets.md#chart):** one stored security's
  daily candles over volume, with moving averages, Bollinger bands, RSI
  and MACD; the wheel zooms and a drag pans.
- **[Prices](docs/guide/pages/markets.md#prices):** one stored security's
  daily bars as a table, newest first, with gaps shown and never filled.
- **[Return histogram](docs/guide/pages/markets.md#return-histogram):** one
  stored security's returns against a normal, with the latest move's
  percentile.
- **[Overlay](docs/guide/pages/markets.md#overlay):** up to eight stored
  prices on one chart, from the same base date.
- **[Regression](docs/guide/pages/markets.md#regression):** a security's
  returns on up to four others or outside series, with β by sampling and
  the diagnostics.
- **[Ratio](docs/guide/pages/markets.md#ratio):** two stored prices as a
  ratio, with its bands, its correlation and a regression of one on the
  other.

**Companies,** from their SEC filings and Massive
- **[Description](docs/guide/pages/companies.md#description):** a company
  at a glance, with its free float and peers, and a button to each page
  beside it.
- **[Financials](docs/guide/pages/companies.md#financials):** the income
  statement, balance sheet and cash flow, quarterly or yearly, each number
  traced to its filing.
- **[Earnings matrix](docs/guide/pages/companies.md#earnings-matrix):** one
  line of the statements by quarter and year, its growth, and trailing
  multiples.
- **[Earnings](docs/guide/pages/companies.md#earnings):** each results
  release, the stock's reaction to it, and the move the options price for
  the next one.
- **[Filings](docs/guide/pages/companies.md#filings):** a company's SEC
  profile and every filing it has made.
- **[Filing compare](docs/guide/pages/companies.md#filing-compare):** what a
  company's newest 10-K or 10-Q added, dropped and reworded.
- **[Dividends](docs/guide/pages/companies.md#dividends):** a stock's
  dividend history, its yields and its growth.
- **[Short interest](docs/guide/pages/companies.md#short-interest):**
  FINRA's twice-monthly short interest, with days to cover, and the daily
  short volume off exchange.
- **[Insiders](docs/guide/pages/companies.md#insiders):** directors',
  officers' and 10% owners' buying and selling, and who's buying across
  companies.
- **[Holders](docs/guide/pages/companies.md#holders):** who owns a company, from
  managers' 13F filings: each manager's change from the quarter before,
  and the institutional share.
- **[Events](docs/guide/pages/companies.md#events):** filings, insiders'
  trades, dividends, splits and short interest on one dated timeline,
  with what's ahead.
- **[News](docs/guide/pages/companies.md#news):** Massive's news about a
  company or your watchlist, with the session that saw it.
- **[Valuation](docs/guide/pages/companies.md#valuation):** a discounted
  cash flow from a company's SEC filings, with a screen and saved
  valuations.

**The store**
- **[Data](docs/guide/data.md#the-data-page):** what's stored, where it
  came from and how fresh it is. Daily bars come from CSV files, Massive
  or IBKR, beside French's factors, FRED's series, Massive's economy
  data, Shiller's, funds' holdings and option-chain snapshots, all kept
  in a local SQLite store.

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

**The desk runs best daily.** `py -3.12 -m quant_hub.snapshot` checks
your [alerts](docs/guide/commands.md#alerts), scores what's due, takes the day's snapshot and copies the store to a dated
backup, with no window. Schedule it once a day (Windows Task Scheduler
works), and each voice's record grows whether or not the app is open. Before
the open is a good time: Massive's free plan serves a day's bar the next
morning, so a run after the close prices the day before. Each run records what it did, so `py -3.12 -m quant_hub.desk status`
can tell you whether last night's run worked.

**Brokerage support is optional.** Install it with
`py -3.12 -m pip install -e ".[dev,ibkr]"` and follow the IBKR setup
below. The app never connects or reconnects on its own. One command does
connect, once each time you schedule it, to keep the day's option chains:
[`python -m quant_hub.chains`](docs/guide/commands.md#chains).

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

Backtests that walk forward with explicit costs, sweeps with the deflated
Sharpe ratio, saved runs that replay exactly, and a library of papers.
Its forms, what a saved run keeps, where your PDFs go and the engine from
Python are in the guide's [Research](docs/guide/pages/labs.md#research).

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
command name already taken is refused. "Guide" is taken by the window's
own dock, the user guide (D166). Quant Hub never imports an extension:
`tests/test_layering.py` fails if it does.

A page can name its **entry in the guide**, `guide`: the absolute path of
a Markdown file the extension ships, such as
`Path(__file__).with_name("guide.md")`. F1 on the page opens it in the
guide's dock, at the heading named after the page (`## My page`), and
Ctrl+K lists it as "Guide: My page". Without one, F1 opens the guide's
start page with a note that the extension documents the page (D169).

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
