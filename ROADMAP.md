# ROADMAP.md

What Quant Hub is for, where it stands, and what comes next, in order.
It's one page on purpose:
- how each piece was built and why is in [DECISIONS.md](DECISIONS.md)
  and git;
- how each piece was planned is in its plan under `docs/`.

A pull request that finishes or plans a milestone updates this file
(D152).

## The aim

A desktop workstation for quantitative research, **pedagogical and
pragmatic**:
- **Pedagogical:** every model is derived in its docstring and tested
  against a world whose truth is known.
- **Pragmatic:** every page is useful on your own data.

It covers:
- market data, options and volatility, and regimes;
- portfolio risk and backtesting;
- the companies behind the tickers;
- a **desk** of models whose forecasts are scored, beside your own
  decisions.

## Where it stands (2026-12-05)

Version 1.1 has 35 pages and runs on Windows with Python 3.12. The
[README](README.md) says what each page does.
- **The labs and Research.** The Simulator, GARCH, Options, Volatility,
  Kalman and Markov labs each fit a model to a world whose truth is known,
  then to real history. Research's backtests walk forward with explicit
  costs and the deflated Sharpe ratio. The literature canon ties each
  paper to the modules that implement it.
- **Your book.** Portfolio, Trades, What-if, the Hedge Lab and Valuation,
  from your broker's exports.
- **The desk.** Six voices (baseline, garch, gjr, regimes, bootstrap and
  tail), plus any an extension adds, in a daily snapshot.
  - Once a claim's day passes, it's scored against the no-edge baseline,
    overall and by regime. Your own decisions are scored the same way.
  - `py -3.12 -m quant_hub.desk` reads the desk from a terminal, and the
    trading routines read it for an agent (D130).
- **Filing compare:** what a company's newest 10-K or 10-Q changed
  ([the design](docs/filing-compare-design.md), D196).
- **Godel Terminal's commands, rebuilt from its public documentation:**
  - priorities 1 to 3, built ([priority 2](docs/godel-priority-2-plan.md),
    [priority 3](docs/godel-priority-3-plan.md)): Regression, Ratio,
    Prices, Overlay, Financials, the Earnings matrix, Filings, Dividends,
    Short interest, Description, Movers and the Heatmap;
  - priority 4 through the earnings ([plan](docs/godel-priority-4-plan.md)):
    the rates as outside series, Insiders, Events, News and Earnings
    (D145–D149, D164–D167), then Massive's extras: daily short volume on
    SI, the free float and peers on DES, and IPO (D173);
  - from priority 3's market tranche: Find, a ticker or a name in Ctrl+K
    with every page for it (D178), and Chart, daily candles with
    indicators (D185).
- **Data, kept locally:**
  - daily bars from CSV files, Massive or IBKR;
  - companies' SEC filings and facts, and funds' holdings;
  - every US stock's day;
  - French's factors, FRED, Shiller's data and the rates;
  - option-chain snapshots.

  The Data page shows what's stored.
- **Your state, kept safe:** export, restore and an encrypted copy off the
  machine (D121–D123); a profile and `/setup` for the agent (D129–D131).
- **The user guide** ([docs/guide/](docs/guide/README.md); D150's
  [plan](docs/guide-plan.md) and G5's
  [design](docs/guide-g5-design.md)):
  - its start (D154): every page by area with its Ctrl+K codes, a first
    run from a fresh install with each fetch timed, and what feeds what,
    one row per kind of stored data;
  - markets and prices (D155): the eight pages' entries, each empty
    state quoted as found on a scratch store; the price bases; and the
    nine command lines with their flags;
  - companies (D156): the ten pages' entries, found the same way, with
    Valuation's section moved from the README;
  - the book (D157): the six pages' entries, found the same way, with
    the README's desk, trades, portfolio and export sections moved in;
  - the labs and Research (D158): the seven pages' entries, found the
    same way, with the README's research section moved in. Every page
    now has its entry;
  - G5a (D160): a test that opens every page on an empty store and
    finds each message it shows quoted in its entry, and the README's
    pages as a line and a link each;
  - G5b (D161): every empty page names the page and button that would
    fill it, with the guide quoting each new message, and four small
    behaviours: Sync off where it can't store anything, Financials'
    stale subtitle, and the Options Lab's EDITED;
  - G5c (D162), the last: the prices behind the numbers. "Prices from"
    opens on Massive, else IBKR, else `file`, never on made-up prices,
    and your own data priced from `synthetic` says so. Trades' As held
    reads SPY traded where that's all that's stored, the GARCH, Kalman
    and Markov Labs fit a traded-only series, What-if reads the book
    again when it changes, and dividends and short interest count from
    the first record Massive served. The guide is done.

  `tests/test_guide.py` keeps every page, code and command in it, and
  `tests/test_guide_empty_states.py` what each page says when empty.
  In the app, F1 and the "?" beside the search open the page's entry in a
  dock beside it, at "Shows nothing?" when the page is empty, and Ctrl+K
  finds each entry (H1 and H2, D166 and D168). An extension's page can
  name its own entry (H3, D169).

## Next, in order

1. **Godel, the rest of priority 4** (D144,
   [plan](docs/godel-priority-4-plan.md)).
   - **S6 + HDS, Holders:** the SEC's 13F data sets, quarter by quarter.
     Designed and approved (D170, [the design](docs/godel-holders-design.md)).
     **HDSa, the data, is built (D172):** the 13F windows read, the rules,
     the store (schema v22) and the service, and "Fetch fund holdings…"
     maps a fund's names. **HDSb is built (D174):** the Holders page
     (Ctrl+K HDS) with its treemap, Description's button,
     `python -m quant_hub.holders` and the guide. HDS is done.
   - **X, Massive's extras:** daily short volume, float and peers, and
     IPOs. Designed (D171, [the design](docs/godel-x-design.md)) and built
     (D173): SI's short volume, DES's free float and peers, the IPO page.
2. **Godel, the rest of priority 3's market tranche** (D137,
   [plan](docs/godel-priority-3-plan.md)): World (WEI, GLCO, FX), EQS
   (Screener), SECF (Find), then G (Chart). Each is planned in full when
   it's next.
   - **World:** designed (D177, [the design](docs/godel-world-design.md)).
     **The board is built (D179):** countries, regions and commodities
     through US-listed funds (WEI, GLCO), its own Fetch, and
     `python -m quant_hub.world`. **FX** is a second pull request, on the
     maintainer's go. It waits for Massive's free Currencies plan and three
     calls that confirm it.
   - **EQS:** designed (D175, [the design](docs/godel-eqs-design.md)).
     and built: the ratios, their two fetches and one market cap for the
     app (D180), then the page, saved screens and export (D181). A second
     way to cash flow (D182) gives 78 more companies a P/CF, and the
     SEC's second cash-flow tag (D186) 44 more.
   - **SECF:** designed (D176, [the design](docs/godel-secf-design.md))
     and built (D178): Ctrl+K finds a ticker or a name and lists every
     page for it.
   - **G (Chart):** designed (D183,
     [the design](docs/godel-chart-design.md)) and built (D185): one
     stored security's daily candles, with volume, averages, Bollinger
     bands, RSI and MACD.
3. **The user guide inside the app** (D163,
   [plan](docs/in-app-guide-plan.md)). The guide opens in a dock beside
   the page it describes. F1 opens the active page's entry, at "Shows
   nothing?" when the page is empty, and Ctrl+K finds each entry. Qt
   renders the Markdown, so nothing new is needed. Three pull requests:
   - **H1, the dock:** built (D166), moved ahead of this order on
     2026-12-09 to run beside ER;
   - **H2,** F1 and each page's entry: built (D168);
   - **H3,** an extension's own entry: built (D169). The in-app guide is
     done.
4. **Alerts** (Godel's AL): designed (D184,
   [the design](docs/godel-alerts-design.md)) and built. Your own levels,
   day's moves and dates, checked by the daily run, with a reason on each
   and a record of what you did. Two pull requests:
   - **ALa (D187):** the checks, the store (schema v25), the daily run,
     `python -m quant_hub.alerts`, `desk status` and `/morning`;
   - **ALb (D190):** the page, the count, the Windows notification, Find,
     `/consider` and `/review`.
5. **The last of Godel** (NOTE, HALT and CALC): designed and approved
   ([the design](docs/godel-last-design.md)), which also says where all 49
   commands stand. Two pull requests:
   - **What you've said (D192):** built. A card on Description with your
     alerts and decisions on a stock, instead of notes, and a link to
     Nasdaq's halt search on Alerts, instead of a halts page;
   - **CALC (D193):** built. A calculator inside Ctrl+K that knows your
     stocks' last closes: type `=MSFT-10%`.

## Waiting on something

- **The insurance-price voice,** the option market's price of volatility
  from FRED's VIX, needs a FRED key in `settings.toml`.
- **Each trade beside that day's desk,** what every voice said the day you
  traded, needs trades made after the first snapshots.
- **A merger-arbitrage voice** (D128,
  [plan](docs/merger-arbitrage-plan.md)) needs the maintainer's review of
  its decisions.
- **Crypto daily prices:** designed (D188,
  [the design](docs/crypto-bars-design.md)). It waits for Massive's free
  Currencies plan, as World's FX does, then three calls that confirm it,
  and the maintainer's go.

## Later, not yet ordered

- **What other market software does that Quant Hub doesn't:** 22 features,
  ranked, each with its free source ([the map](docs/feature-map.md)). The
  maintainer chose **futures positioning** from the CFTC's reports to come
  first ([the design](docs/positioning-design.md)). Two pull requests:
  - **part one (D198), built:** the data, the math, the store (schema v30),
    `python -m quant_hub.positioning`, and its lines in `/week`;
  - **part two:** the page and Ctrl+K's `COT`, on the maintainer's go.
- **The idea record:** forecasts of a stock against the market, held or not,
  scored together by who made them and where the idea came from
  ([the design](docs/idea-record-design.md)). The command and the scoring are
  built (D197). Its page is later, once there's a record to show.
- **The quick look:** one short page of facts on a stock before you forecast
  it, as a command ([the design](docs/quick-look-design.md)). Its questions are
  answered, and it waits for the maintainer's go.
- **The Chart page, redesigned:** a chart that fills the page, a watchlist,
  your trades and alert levels on the candles, drawing tools, and one mouse for
  every chart over time ([the design](docs/chart-page-design.md)). Four
  parts, each on the maintainer's go:
  - **the layout (D200), built:** one toolbar, a chart that fills the page,
    the watchlist, and the last close's tag;
  - **your marks (D202), built:** trades, alert levels, results and
    dividends, and the next results day;
  - **the same mouse (D204), built:** zoom, pan and one crosshair on the
    other charts over time;
  - **drawing (D205), built:** a level, a trend line and a ruler. Your lines
    are kept by ticker (schema v31).
- **Liabilities on Portfolio,** as a general section: your debts beside the
  book, and what paying one down is worth against investing
  ([the design](docs/liabilities-design.md)). Two pull requests, each on the
  maintainer's go:
  - **part one (D191), built:** the math, the store (schema v26) and
    `python -m quant_hub.liabilities`;
  - **part two:** the Debts card on Portfolio, Ctrl+K's "Debts", and the
    profile switch, off by default, that lets the routines read them.
- **The literature canon grows:**
  - a resolver for new papers, from Crossref, arXiv and OpenAlex, each
    terms-checked first;
  - proposed papers checked into an inbox;
  - what's new;
  - reading paths.
- **More voices, from models still to build:**
  - macro covariates for the regime models.
- **Every lab as a lens on your book.**
- **Option-strategy backtests** on the stored chain snapshots.
- **Heston and FFT pricing,** when a voice needs them.
- **Intraday bars and streaming quotes,** which need a timezone policy
  first.

## Not planned

- **Orders of any kind:** no paper or live execution, no runner. No order
  code exists (AGENTS.md hard rule 1). Trading loops belong in other
  projects, which read the desk's snapshots.
- **A value voice.** Tested and left unbuilt: CAPE isn't shown to improve on
  a constant drift out of sample, and it's been behind since 1988
  ([the study](docs/value-voice-study.md)).
- **Rule sets that grade your decisions.** Models are voices with records,
  not verdicts.
- **A web deployment, a server or cloud infrastructure.** Quant Hub is a
  desktop app on a local SQLite store.
- **A documentation site or generator** (D150).

## Keeping this file true

- **A pull request that finishes a milestone** updates "Where it stands"
  and takes the milestone out of "Next".
- **A pull request that plans one** adds it, with links to its plan and
  its decision.
- **Done work leaves this file.** DECISIONS.md and each plan's status line
  keep the record, so this stays one page.
- **`tests/test_roadmap.py` fails** when a plan under `docs/` isn't linked
  here, or a link here doesn't resolve.
