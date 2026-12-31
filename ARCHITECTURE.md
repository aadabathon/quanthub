# ARCHITECTURE.md

How Quant Hub is put together. Design decisions are cited by number (D17,
D31, …) throughout the code and these notes.

## Layers

Imports point strictly downward. `tests/test_layering.py` scans source files
and fails the build on violations.

```
gui/            Qt (PySide6 + pyqtgraph) presentation (D31). Renders state,
                forwards user intent. No math, no data munging, no broker
                calls beyond interfaces. May call pure models/ directly (D26).
services/       Application facade + caching. May import data/, storage/, and
                broker interfaces (broker/base.py, broker/types.py). Never
                the GUI toolkit, never ibapi.
data/           Pure domain: types, generators, statistics, validation,
                interval math. NumPy/pandas only. Imports nothing from any
                other quant_hub package.
models/         Pure quantitative models. May consume data/ contracts; never
                GUI, services, broker, or storage.

broker/         Infrastructure. The ONLY package allowed to import ibapi.
                Never storage.
importers/      File readers (CSV bars and positions): files into data/ types with
                pandas + stdlib. No other layer; services store what they
                read, and the GUI reaches them only through services.
providers/      Online providers (the SEC's companyfacts): fetches into data/
                types with the stdlib only. No other layer; services cache
                and store what they fetch (D47).
storage/        SQLite persistence (stdlib sqlite3). Knows data/ only —
                no broker, no GUI, no services.
visualization/  Matplotlib figures for scripts and notebooks. Never GUI.
```

**CI.** `.github/workflows/tests.yml` runs the whole suite on every pull
request and every push to main: Windows, Python 3.12, offscreen Qt, no
network (D108).

**No orders.** Brokerage access is read-only, and there is no order code.
`tests/test_layering.py` fails the build if `placeOrder`, `cancelOrder` or
`reqGlobalCancel` appears anywhere outside `broker/orders.py`, a module
that doesn't exist.

Cross-cutting modules:

- `config.py` — one frozen `AppConfig` dataclass (IBKR on/off, host, port,
  client id, timeouts, store path, defaults), and `load_config`: the user's
  `~/.quant_hub/settings.toml` over those defaults, every problem reported,
  none fatal (D34, D36). Only `build_core()` without a config reads the
  file; scripts and tests pass an `AppConfig`.
- `events.py` — `EventBus` + `LogEvent` + `EventBusLogHandler`.
- `tasks.py` — `TaskRunner`: one worker thread + a result queue drained on
  the GUI thread. Toolkit-free, so it lives outside `gui/`.
- `core.py` — the GUI-independent half of the composition root:
  `build_core()` wires bus, logging, broker, stores, services and the task
  runner into a `Core`; `Core.shutdown()` tears them down. A script can call
  it alone to get the wired services without any widgets.
- `app.py` — the composition root proper: `build_core()` plus the window and
  its page registry. Every class takes dependencies as constructor
  arguments; `core.py` and `app.py` are the only places that wire them.
  That is the entire DI story. `create_app()` builds everything without
  entering the event loop (smoke tests, screenshots); `main()` runs it.
  Launch: `python -m quant_hub` or the `quant-hub` launcher (the desktop
  shortcut's target).

## File map

```
quant_hub/
├── core.py                    build_core(): non-GUI wiring + logging; Core
├── app.py                     composition root: window + page registry, main()
├── tasks.py                   TaskRunner: worker thread + result queue
├── gui/
│   ├── theme.py               design tokens (navy palette, fonts, spacing),
│   │                          generated stylesheet, icon(), pyqtgraph config
│   ├── components.py          Card, KpiTile, MetricTile, PageHeader (+ status
│   │                          line), SegmentedControl, Select, Field (inline
│   │                          or captioned)/SelectField + form_grid, StatTable
│   │                          (TRUE | FIT, signed tones), Badge, Note
│   │                          (critical or info tone),
│   │                          DataTable (balanced columns, a fill column, filled cells),
│   │                          PageStack (sizes to the visible page), NavRow,
│   │                          EmptyState
│   ├── charts.py              pyqtgraph, render only: PriceVolumeChart,
│   │                          Sparkline, FanChart (optional history and
│   │                          overlays), StackedTimeSeries (Panel/Series/Band,
│   │                          one crosshair, optional fill, fixed y range,
│   │                          per-panel readout lines, stacked areas, Shade
│   │                          background tints), Histogram (markers),
│   │                          CurveChart (y vs numeric/log x: profiles, P&L
│   │                          with signed shading, MC convergence + band,
│   │                          markers / point-only series), SmileGrid (small
│   │                          multiples), Heatmap (sequential ramp + color bar),
│   │                          QuantileBands (rows of 5–95% bands: the desk's
│   │                          voices side by side, D101), AxisTag (a filled label
│   │                          on a price axis, D200)
│   ├── time_view.py           the mouse on a chart over time (TimeBox), the
│   │                          dates under it (DateAxis), and the stretch
│   │                          several charts show together (TimeWindow, D204)
│   ├── candles.py             CandleChart: candles over volume and indicator
│   │                          panes, on sessions; zooms and pans (D185)
│   ├── candle_marks.py        MarksLayer: your trades, alerts, results and
│   │                          dividends over the candles, in pixels (D202)
│   ├── candle_drawings.py     DrawingTools: a level, a trend line and the
│   │                          ruler under the mouse, and the layer that
│   │                          paints them (D205)
│   ├── timeline.py            TimelineChart: the literature on strand lanes
│   │                          over a squeezed year axis, chips by level of
│   │                          detail, links on selection; the one chart that
│   │                          pans and zooms, along time only (Lit-2, D58)
│   ├── surface3d.py           3D vol surface (D32): SurfaceMesh → Plotly figure
│   │                          dict → local plotly.js in Qt WebEngine; draws
│   │                          only when shown, warm-up on load, Plotly.react
│   ├── app_icon.py            the α app icon: painted from the palette, packed
│   │                          into assets/quanthub.ico (window, taskbar and
│   │                          desktop shortcut), taskbar AppUserModelID
│   ├── main_window.py         shell + THE PUMP (QTimer, 16 ms)
│   ├── workspace.py           pages as docks: tabs, splits, floating; the
│   │                          saved layout (D55); panels beside them (D166)
│   ├── guide_viewer.py        the user guide in its dock: Back, Start, On
│   │                          GitHub, every link routed (D166)
│   ├── sidebar.py / top_bar.py / status_bar.py   shell pieces (nav, search
│   │                          + IBKR control, status + log drawer)
│   ├── command_search.py      Ctrl+K: names, pages and commands in one ranked
│   │                          list, and its keys (SECF, D178)
│   ├── name_pages.py          which pages each kind of name gets, and how each
│   │                          opens on it (D178)
│   └── pages/                 base.py (Page, ScrollPage, FillPage, Shell, debounce),
│                              dashboard.py, desk.py (D101, record D105), alerts.py (AL, D190), markets.py, movers.py (MOST, D142), heatmap.py (HMAP, IMAP, D143), screener.py (EQS, D181), world.py (WEI, GLCO, D179), prices.py (HP, HCP, D133), returns.py (HRH), regression.py (HRA, D124), ratio.py (GR, D125), overlay.py (HMS, D134), description.py (DES, D141), financials.py (FA, D136), earnings_matrix.py (EM, D138), earnings.py (ER, ERN, D167), filings.py (CF, D139), dividends.py (DVD, D140), short_interest.py (SI, D140), insiders.py (INS, D146),
│                              data.py (D64), trades.py (D95, timing D100, as held D107), whatif.py (D73),
│                              hedge_lab.py (D71),
│                              garch_lab.py,
│                              simulator.py, options_lab/ (page, underlying,
│                              pricer, strategy, monte_carlo), volatility_lab.py,
│                              kalman_lab.py, markov_lab.py, valuation.py,
│                              research/ (page, history, timeline, library)
├── config.py                  AppConfig
├── events.py                  EventBus (thread-safe), LogEvent, log handler
├── broker/
│   ├── base.py                Broker protocol, ConnectionState, ConnectionEvent
│   ├── types.py               ContractSpec, HistoricalBar, BrokerError tree
│   │                          (incl. InvalidContract/NoHistoricalData/Pacing)
│   ├── ibkr.py                IBKRBroker: callbacks → blocking calls;
│   │                          bar-size whitelist, error-code classification
│   ├── market_source.py       IBKRSource: Broker → DataSource + BarSource
│   │                          adapter (volume lots→shares per D21)
│   └── option_chain.py        IBKROptionChainSource: two-pass chain fetch
│                              (parity pairs, then OTM wings), per-day strike
│                              cache, dte to 16:00 New York (C1)
├── data/
│   ├── types.py               PriceHistory (validated), Quote
│   ├── sources.py             DataSource + BarSource protocols, SyntheticSource
│   ├── bars.py                canonical OHLCV validation for ACQUIRED data
│   │                          (structural raise vs row-drop + report)
│   ├── fundamentals.py        YearData/FinancialHistory: a filer's statements
│   │                          with provenance and null reasons (the loud-
│   │                          failure contract); FundamentalsSource (D46)
│   ├── literature.py          the literature canon: CanonPaper/Link/Strand/
│   │                          Era, the time rule, DAG and source checks,
│   │                          short labels (Lit-1, D58)
│   ├── canon/                 the canon itself, package data: timeline.json
│   │                          (strands, eras) + one JSON file per strand
│   ├── positions.py           Position/OptionContract/PositionSnapshot: what an
│   │                          account holds, broker-agnostic (D39);
│   │                          combine_snapshots: one export per account, one
│   │                          snapshot (D43)
│   ├── options.py             OptionQuote/OptionChain: the chain contract
│   │                          (synthetic today, IBKR adapter later)
│   ├── ranges.py              DateRange (closed session-date intervals),
│   │                          merge/subtract — coverage arithmetic
│   ├── synthetic.py           GBM generator (the quant-module exemplar)
│   ├── simulation.py          GBMSimulationResult, run_gbm_simulation,
│   │                          monte_carlo_summary, path_percentiles (fan
│   │                          bands; closed forms documented)
│   └── stats.py               full analytics layer: returns/CAGR/rolling vol/
│                              drawdown/moments, GBM estimation (μ̂, σ̂),
│                              ReturnStats + SeriesAnalysis bundles; χ² tails
│                              in closed form (R1, D120)
├── models/
│   ├── backtest.py            daily self-financing portfolio accounting,
│   │                          explicit decision/earning dates, drift-aware
│   │                          turnover, causal walk-forward callbacks (R1)
│   ├── backtest_stats.py      net-return metrics, Sharpe + IID standard error,
│   │                          probabilistic and deflated Sharpe (D41)
│   ├── optimize.py            shared NumPy-only Nelder–Mead minimizer
│   │                          (MinimizeResult); callers reparameterize
│   ├── garch.py               stationary GARCH(1,1): simulation, Gaussian
│   │                          QMLE fit, conditional variance diagnostics
│   ├── gjr_garch.py           GJR-GARCH(1,1) with Student-t errors: ML fit
│   │                          that says when it's no use, simulated paths (D189)
│   ├── dcf.py                 unlevered-FCF DCF (an earlier modeler, ported):
│   │                          projection, terminal conventions, valuation
│   │                          date, sensitivity, multiples, margin of safety,
│   │                          reverse DCF with every root, seeding (D46)
│   ├── black_scholes.py       Black-Scholes-Merton (dividend yield q):
│   │                          MarketInputs, vectorized price/Greeks (D25
│   │                          scaling), no-arbitrage bounds, bracketed-Newton IV
│   ├── strategy.py            OptionLeg/Strategy, value/P&L/greeks at a
│   │                          horizon, exact expiry profile, templates
│   ├── option_monte_carlo.py  risk-neutral MC pricing (antithetic), running
│   │                          estimate + SE vs the closed form
│   ├── svi.py                 raw SVI (derivatives, density g(k)), SSVI
│   │                          surface, spread-weighted SVI fit
│   ├── carry.py               per-expiry forward and discount factor from
│   │                          put–call parity (weighted regression, fixed-rate
│   │                          fallback, Student-t dof) (C1b)
│   ├── vol_surface.py         chain → IVs + weights → per-expiry SVI →
│   │                          butterfly/calendar checks; synthetic chains;
│   │                          surface_mesh (total variance linear in T at
│   │                          fixed k, checked between expiries)
│   ├── market_surface.py      MarketSurface: a fit → (σ, r, q) at any (K, T),
│   │                          extrapolation flagged; apply_surface fills
│   │                          strategy legs (sticky strike) (C4)
│   ├── kalman.py              linear Gaussian state space: Joseph-form filter,
│   │                          RTS smoother, simulation; local level / local
│   │                          linear trend MLE (zero-variance reporting)
│   ├── portfolio.py           portfolio risk: vol, Euler risk contributions,
│   │                          beta, historical (options repriced) and
│   │                          Gaussian VaR/ES, drawdown of today's mix,
│   │                          N_eff, Kelly with its error (D39); the days
│   │                          that decide the numbers (D50, D53)
│   ├── growth.py              growth from the replay's per-position series:
│   │                          exact attribution, hurdles and verdicts,
│   │                          min-variance and growth-optimal sleeve sizes
│   │                          with errors, what-if, book greeks (W3, D45)
│   ├── ratio.py               a pair's ratio: causal z-bands (descriptive: a random
│   │                          walk crosses ±2σ ~16% of days), its volatility and
│   │                          its exact decomposition, rolling correlation (GR1, D125);
│   │                          the spread, Engle–Granger on MacKinnon's 2010 values,
│   │                          each leg's ADF, the half-life (GR2, D126)
│   ├── regression.py          OLS of daily excess returns: classical, White
│   │                          and Newey–West errors, Dimson sum beta, causal
│   │                          rolling fits, Fisher-z residual correlations
│   │                          (W2, D44); any series on any others: leads and
│   │                          lags from the closes, rolling R², robust
│   │                          diagnostics, the Blume line (R1, D120)
│   ├── strategies.py          six causal daily rules, rolling fits and
│   │                          capped portfolio risk sizing (D42)
│   ├── research_worlds.py     seeded null, trend and reversion controls
│   └── markov.py              Gaussian HMM on returns: scaled filter, Kim
│                              smoother, Viterbi, multi-start EM with a
│                              variance floor, BIC over K, forecasts (M1)
├── services/
│   ├── market_service.py      source registry + get_history/get_quote facade; default_source (D162)
│   ├── underlying.py          any source → spot (quote, else last close) +
│   │                          realized vol, with provenance (D28)
│   ├── vol_context.py         any source → trailing realized vols + GARCH
│   │                          expected-vol term structure (D30)
│   ├── workstation.py         local-store overview, windowed history, GBM
│   │                          forecast fan (the Dashboard's data, D31)
│   ├── option_chains.py       ChainService: chains by named source, every
│   │                          live fetch saved; "stored" = latest snapshot
│   ├── accounts.py            AccountService: IBKR accounts, positions and
│   │                          balances, read-only, as a snapshot (E1, D54)
│   ├── portfolio.py           PortfolioService: positions imports kept,
│   │                          holdings valued, options priced, risk run,
│   │                          regressions on the benchmark (D44), growth
│   │                          and book greeks (D45); gaps
│   │                          named; the example portfolio
│   ├── research.py            exact experiment snapshots/replay, matched
│   │                          tests, sweep manifests and paper imports (D42)
│   ├── valuation.py           the Valuation page's data: companies, prices
│   │                          (quote else last close), the screen ranked
│   │                          cheapest first, saved records, CSV (D48)
│   ├── fundamentals.py        ticker/CIK → FinancialHistory: SEC facts kept a
│   │                          day, refetched on demand, mapped offline (D47)
│   ├── file_import.py         CSV bars validated into the store under
│   │                          "file" (all or nothing per file); FileSource
│   │                          serves them; FileImportService for the GUI
│   ├── sync.py                SyncStatus/SyncPlan: FULL_HIT/PARTIAL_HIT/MISS
│   └── cached_source.py       CachedSource: BarSource + BarStore → DataSource
├── importers/bar_csv.py       CSV daily bars: the generic layout, Nasdaq.com
│                              and Yahoo presets detected by header, raw
│                              frames by symbol (D37)
├── importers/positions_csv.py positions CSV: generic layout + Fidelity
│                              presets (Portfolio Positions; Positions view,
│                              no account column, D43), option symbols parsed
│                              (D39)
├── providers/sec_edgar.py     SEC companyfacts through the stdlib: the client
│                              (identity, gzip, 10/s, typed errors), facts as
│                              filed, and the mapping to FinancialHistory (D47);
│                              a download streamed to a file (D172); one
│                              concept of one filer, and part of a file (D180)
├── providers/sec_datasets.py  the SEC's quarterly Financial Statement Data
│                              Sets: their listing, and each filer's SIC code
│                              from three parts of a zip, not all of it (D180)
├── storage/valuation_store.py  saved valuations, immutable records with a
│                              filing-data fingerprint (schema v5, D48)
├── storage/market_store.py   every US stock's day as traded, the splits, the
│                              ticker list, SEC frames, what was fetched when
│                              (schema v17, D142); each CUSIP's ticker from
│                              OpenFIGI (cusip_tickers, schema v18, D143);
│                              each frame figure's start date, companies' own
│                              figures and industry codes (sec_company_facts,
│                              filer_industries, schema v24, D180)
├── storage/fundamentals_store.py  SEC facts as filed, filers, the ticker map
│                              (schema v4, D47)
├── storage/position_store.py  imported position snapshots, kept (D39)
├── storage/research_store.py  immutable research payloads, mutable notes
│                              and paper metadata; local PDF copies (D42)
├── storage/canon_store.py     load_canon: reads and checks data/canon/; your
│                              fields on canon papers stay in research_store,
│                              merged by id in services/research.py (D58)
├── storage/bar_store.py       SQLite schema (instruments/bars/coverage),
│                              upsert with counts, range queries, coverage
├── storage/chain_store.py     option-chain snapshots (option_chains /
│                              option_quotes, order kept), same database
├── storage/schema.py          prepare_store: the file's schema version
│                              (schema_migrations), an online backup before
│                              any migration, newer files refused (D36)
└── visualization/charts.py    matplotlib, for scripts/notebooks (the app
                               uses gui/charts.py): ChartStyle + compositions:
                               plot_price_history, plot_lab_overview (price/
                               drawdown/distribution/rolling vol),
                               plot_monte_carlo (fan + terminal dist),
                               plot_garch_overview, plot_option_profile,
                               plot_strategy_pnl, plot_monte_carlo_pricing,
                               plot_smiles, plot_vol_term_structure,
                               plot_vol_heatmap
```

## Added since 1.0

Layer by layer. Each module's docstring has the detail.

- `extensions.py` — installed extensions' pages and Ctrl+K commands: load, place, shut down (D86, D87); an extension's book and grader, the first of each kept (`merge_book`, D89); its desk voices (`VoiceSpec`, `merge_voices`), added to the desk by `extend_desk` in the app and the command lines (D2e)
- `data/series.py` — SeriesMeta/FetchedSeries/StoredSeries: outside series as fetched, with unit, citation and vintage; fractions for returns (D60)
- `data/holdings.py` — Holding/FundHoldings: one N-PORT report as filed; weights as fractions of net assets (D62)
- `data/trading_calendar.py` — NYSE holidays by rule from 1998 (Easter, observed days, special closures); trading_days (D63); each closure's name, `holiday_names` (D133); the 13:00 closes, `closes_at`, from 2013 (D195)
- `data/aligned.py` — the regression's inputs: mixed series (prices, compounded returns, rates in points, monthly averages) as changes over common periods, never filled; the close-time table and δ between closes (R1, D120); a series' own `Timing` (its close, whether it's an average, a monthly release lag) and Treasury's 15:30 close (F1, D145)
- `data/return_distribution.py` — HRH's math: period returns and windows, tails, the latest move's rank, A-D and JB on a non-overlapping sample, FD bins, the Q-Q band with fitted parameters (H1, D84)
- `data/overlay.py` — HMS's math: up to eight series of levels on their own dates, the base date (the last date all have on or before the window's start), each one's change, annualized volatility and maximum drawdown on adjusted levels, the union of dates, nothing filled (M1, D134)
- `data/treemap.py` — squarified treemaps (Bruls, Huizing and van Wijk, 2000): rows along the shorter side while the worst aspect ratio doesn't rise; two levels, groups then items below a header strip (D143)
- `data/heatmap.py` — HMAP: an index fund's N-PORT equity lines as constituents, weights drifted by price since the report date, sectors from the Select Sector funds' holdings by CUSIP, the nine change bins (D143)
- `data/world.py` — WEI and GLCO: 51 US-listed funds standing in for countries, regions and commodities, each with its index, fee and caveats; what a stand-in gets wrong (dollars, the closing hours, rolled futures); a change with distributions counted as cash across splits, its anchors, the 52-week position (none with more than 5 sessions missing), and the Heatmap's bins widened by √sessions (D177, D179)
- `data/market_summary.py` — S3 and MOST: a session's rows, splits, tickers and share counts; the change across a split (the previous close × Π from/to), dollar volume (VWAP × volume), market cap (close × the cover page's count, scaled across splits, else the diluted shares where EPS × shares agrees with net income, marked; one cap for two classes priced alike; none for ADRs, classes priced apart, stale counts, or after a reverse split until a newer count), the four lists and their filters, SIC divisions and major groups (D142, D180)
- `data/screen.py` — EQS's math: twelve months from the SEC's frames (a year, four quarters, or the year plus the quarters since less the year-ago ones, joined by date), a year's net income accepted only from the annual report or when it agrees with EPS, a company's own figures through `data/statements.py` for what the frames can't settle, and for cash flow, where it reaches a newer day, the year plus the year to date less the year-ago one, marked or refused by how far last year was revised (D182), and where the first cash-flow tag gives nothing, the second, continuing operations', by the same ways and said so in Notes (D186); the ratios, what's hidden or marked and each missing value's reason; the filters over arrays, with the rows a missing value dropped counted by reason (D180)
- `data/screen_export.py` — a screen as CSV or as JSON with each value's reason and the figures behind it, and a cell's hover text (D181)
- `data/share_count.py` — which cover-page share count can be used on a day: the newest, if it's at most 200 days older and not a 20-F's, else why not; for market cap, short interest and the institutional share (D208)
- `data/description.py` — DES's own figures: the price summary (last close, 52-week range of the closes, 1-year change), the public float as filed with its implied shares (≈), the payout ratio (dividends paid ÷ net income, trailing twelve months; n/m on a loss), short interest over the cover page's shares outstanding, the next or latest dividend's dates (D141)
- `data/dividends.py` — DVD's figures on split-adjusted amounts: the 12-month and indicated yields, 1- and 3-year growth of recurring dividends (the base year inside the stored history; n/m from zero), the monthly yield series (D140)
- `data/short_interest.py` — FINRA's short-interest reports, each with its change and the close on or before its settlement date (D140)
- `data/short_volume.py` — FINRA's daily short volume off exchange: the ratio as served, the off-exchange share (FINRA's total over the day's consolidated volume) and short sales as a share of the day (D173)
- `data/free_float.py` — Massive's free float, and both floats' definitions for DES's tooltips; neither derived from the other (D173)
- `data/ipos.py` — an IPO as Massive gives it, its key (ISIN, else CUSIP, else ticker and issuer), how it traded 1, 5 and 21 sessions from listing on S3's stored sessions, the window (upcoming offers by their newest date), and its EDGAR link (424B4, else S-1 or F-1, else a list or a search) (D173)
- `data/insiders.py` — insiders' ownership filings: owners, lines, the codes in words; the planned rule (the 10b5-1 box, or the filing's words), amendments in place of their originals, open-market totals by owner set over a window, monthly dollars (S4a, D146); across companies by window, and the price guard that sets typed totals aside (S4b, D147)
- `data/holders.py` — HDS's rules from the SEC's 13F data sets: which filings count, a filer's report for a quarter (the latest restatement, else the latest original, plus new-holdings amendments filed after it), a holding's lines summed (shares, puts and calls apart, each with its sole part; principal amounts out; values before 2023 in thousands), the quarter's price (the close within a week, else the median filer's, filled in), the change split-adjusted (sold out only once filed), holders, the institutional and sole-discretion shares, how complete a quarter is, windows' main periods (HDSa, D172)
- `data/company_events.py` — EVT's rules: a filing's category by its weightiest 8-K item (warnings first), the session that saw it (EDGAR's UTC acceptance time in New York, the reacting session from the NYSE calendar), the next results estimated as last year's plus 52 weeks, the meeting from a proxy's report date, and every source's rows in a window, prospectuses one a day (D148)
- `data/news.py` — S5 + N's rules: an article (Massive's, less its images; each tagged ticker's label and reasoning), "about it" as Massive listing the ticker first, the filters (tickers, publishers, words at a word's start, the window), tickers from names (D149)
- `data/filings.py` — a company's SEC profile and filing index from the submissions API (recent plus older files, each accession once), a filing's title (8-K items by name, form names), EDGAR addresses, the filter groups, CSV (S1, D139)
- `data/filing_text.py`, `data/filing_sections.py` — a 10-K or 10-Q's HTML to blocks (paragraphs, headings, table rows; running heads aside), and each block's section, with each section's state: found, points elsewhere, in the notes, absent or not found (D196)
- `data/filing_compare.py` — two reports' sentences paired: added, dropped, reworded, and what's only counted (figures or dates, moved, recut, small words, repeated, said in another earlier report); paragraphs, sections' counts and the figures that moved. The math is in its docstring (D196)
- `data/earnings.py` — ER's rules: NYSE sessions from a moment to a close (the rest of today's session counted), releases (results 8-Ks, one a day) and their reactions by EVT's session rule against SPY, the history and its RMS interval (Wilson–Hilferty), priced against moved, the quarter a release reports, the two expiries after a release, and the next release (typed, or EVT's estimate with a week's margin) with the days the collector asks for (D165, D167)
- `data/earnings_matrix.py` — EM: a metric (Godel's eleven, then the catalog; EBITDA = operating income + D&A) as a matrix of Q1–Q4 and the year by fiscal year, growth YoY or PoP (n/m from a base ≤ 0), and multiples over market cap (close × cover shares, else the diluted shares, labelled; none without a usable count, D208) and EV (+ debt − cash − short-term investments) at the latest close and each past year-end; CSV and JSON with provenance (D138)
- `data/statements.py` — FA's statements from SEC facts: the catalog (three statements, concept priority lists, the DCF's shared lists), quarters reported or derived (Q2 = half − Q1 … Q4 = year − nine months) only from pieces restated together (current-since dates 0–365 days apart, in order), per-share never derived, every cell reported/derived/computed/missing with its facts; real facts under test in `tests/data/sec_facts_excerpt.json` (FA1, D135)
- `data/indicators.py` — SMA, EMA, Bollinger bands, Wilder's RSI and MACD on an array of closes, each recursion and its seed derived; blank before its first full bar (G, D183)
- `data/chart_bars.py` — a stored series laid out for Chart: a slot a NYSE session with missing days empty, week and month candles, the windows as slots, the close the % axis counts from, unadjusted splits; `unit_for`, the finest candle a width allows (G, D183)
- `data/drawings.py` — your lines on Chart and the ruler (D205): what's kept of a line (each end's day, traded price and that day's close), where it goes on the candles drawn after a dividend or a split on either axis, and moving one
- `data/chart_marks.py` — what's marked on Chart's candles (D202): where a price from one day belongs on the candles drawn, across splits (read off the stored bars) and dividends (the ratio of the two stored closes), what each mark says, and the marks of one candle gathered with a count
- `data/alerts.py` — AL's rules: a condition (a close, a touch, a day's move, a date) and its text form; the level carried through splits (level × Π from/to over the splits after the day it was set); which sessions are due, by the moment it was set; `replay`, which walks stored sessions in order and gives the same events however they're batched: a price stops at its first, a day's move goes on, and a session the ticker didn't trade is looked at but not judged (AL, D187)
- `data/liabilities.py` — a debt as typed: one dated record (balance and its day, rate, compounding, payment or last month, what it bought is worth), its checks, and the readers for typed dollars, percents, days and months; no error or repr holds a name or a figure (D191)
- `data/ideas.py` — an idea about a stock against the market, its forecasts and outcome; the window (from the close of the next session that hasn't opened, New York time, 63 sessions), what may be typed, and the reader for a forecast written as JSON (D197)
- `data/quick_look.py` — what the quick look reads from filings and statements: which 8-K items and forms mean "stop and read" or are worth knowing, the share count's change within one report, months of cash, the next annual meeting; `Missing`, a fact that can't be given, with its reason (D207)
- `data/positioning.py` — futures positioning: the 50 markets by the CFTC's code, one report's five groups and the balance it must keep, a week's move split into buying and open interest changing, the percentile over the last report of each of 156 weeks, and how many markets are extreme in a usual week (D198)
- `data/price_table.py` — HP/HCP's table: a stored series' bars over a window on the NYSE calendar (holidays named, missing days shown, never filled), each change against the previous stored close, the summary from the close before the window, CSV and JSON exports (P1, D133)
- `models/earnings_move.py` — the move the options price for a release: two expiries after it split into the release's variance and an ordinary session's (Dubinsky, Johannes, Kaeck and Seeger 2019, in total variance and sessions), each expiry read model-free (the quote sum, its wings past the last quotes filled at the outermost implied vol in closed form, Jiang & Tian 2005, with the fill's share) and at the money, the quotes' band, the straddle, the shape, and the failures (D165, D167)
- `models/implied_variance.py` — model-free implied variance: the fitted smile's K_var (quoted range + wings), the VIX-style quote sum and its bid/ask band, constant- maturity tenors, forward variances (D75)
- `models/variance_premium.py` — realized variance over NYSE trading-day windows, GARCH's expected total, the three premiums, ex-post series + Newey–West mean (D76)
- `models/hedge.py` — hedges on the book: cash, streams, trend, vol targeting, rolled puts / spreads / collars at VIX·ρ·smile; the yardstick: crash windows by rule, cost, Δ log growth ± NW, convexity (U1)
- `models/stress.py` — crash stress: a constant-β replay through French's market from 1926, its worst falls (A2, D67)
- `models/whatif.py` — what-if vectors: parse, a transient snapshot, the builders, min variance / equal risk / equal weight / max Sharpe by softmax (A3, D72)
- `services/external_data.py` — outside series: Ken French's files refreshed when a week old, each failure keeping its stored copy; Shiller CSV imports (D61); Massive's economy data on request, then the monthly real yields derived; each series' timing (F1, D145); reads served offline (D60)
- `services/fund_holdings.py` — ticker → latest N-PORT report: checked monthly, new filings kept beside old, offline (D62)
- `data/calc.py` — CALC (D193), a sum typed in Ctrl+K: its own parser (never Python's), the percent rules, the loan and return formulas (`FUNCTIONS`, `rate` with both answers), `Closes`, a ticker's newest stored close by either spelling, and `calculate`, the answer with how it was read; pure
- `data/names.py` — every name Ctrl+K searches (SECF, D176, D178): Massive's list, the SEC's company and fund maps, the stored bars and the companies with stored filings joined to one row a ticker, both spellings (`sec_spelling`); the kinds; `NameIndex.search`, exact tickers, tickers, names and outside series, each ranked by kind and dollars traded
- `services/names.py` — reads those lists on the worker and builds the index again only when a stamp changed (at launch, and each time the box gets the focus), with each ticker's newest stored close for CALC (D193); `fetch_lists`, the SEC's two maps, for "Fetch the ticker lists" (D178)
- `services/security_ids.py` — held symbols' ISINs: stored, else IBKR's when connected (D66)
- `services/chain_collector.py` — the watchlist's chains in two windows each trading day, midday from 09:45 NY and the last 45 minutes, wide band, one symbol per task (D63, D195), plus the expiries after a release within three weeks (D167); `coverage`, which of the last five sessions lack which symbols
- `services/book.py` — today's book for What-if and the Hedge Lab: `Book` (the analysed snapshot, its settings, sleeves and core), the `BookSource` and `Grader` protocols, `Grades`, and `PortfolioBook`: the newest Portfolio snapshot with the Portfolio page's own settings record, the example portfolio before any import (D89); `portfolio_source` (the one default, a pre-D162 `synthetic` reset once), `Book.made_up` and `fingerprint`, which What-if compares to read the book again (D162)
- `services/whatif.py` — the What-if job: today's context from the book source, builders, references, each vector analysed, crash-replayed and (with a grader) graded; named sets (A3, D72, D89)
- `services/massive_source.py` — Massive as a BarSource under CachedSource, like IBKR: traded = split-adjusted bars; adjusted = traded × Π f_e over later ex-dates, f = 1 − D/P_before, both on one split scale; unreachable is offline; `serves_from` is the plan's limit, two years back plus two days' margin, and nothing older is asked for (D97)
- `services/regression.py` — the Regression page's work: stored bars and outside series read and aligned, spreads, leads and lags from the closes, every fit the page draws in one `RegressionResult`, α over a constant cash rate; `sync`, the page's only network path, fetches daily bars through `MarketService` on request (R2, D124)
- `services/heatmap.py` — the Heatmap's tiles for the S&P 500, the Dow or the Markets watchlist on a stored session; "Fetch holdings" as steps: each fund's N-PORT, then OpenFIGI for the CUSIPs to map (D143; the mapping is `services/cusip_map.py`'s since D172)
- `services/world.py` — the World board from the store: S3's sessions, the splits and the funds' distributions, a missing anchor named and never replaced; its Fetch as steps: the splits, every session since the last stored, the missing anchors, the 51 funds' distributions in one request (D179)
- `services/market_summary.py` — the market summary's fetch steps (one request each: the ticker list's pages, the splits, the SEC frames, each session) for "Fetch latest" and "Backfill two years", on the NYSE calendar; a stored session annotated for the Movers page (S3, D142); the frames' steps, which the Screener's fetch shares (D180)
- `services/screener.py` — the Screener's data from the store: Movers' newest session and caps with the frames' figures, kept until something new is stored; its two fetches as `StepChain` steps: the stale frames and missing industry codes, and one request for each figure the frames can't settle, largest companies first, resuming from what was asked (D180), with cash flow's second tag asked for right after a first that settles nothing (D186)
- `services/description.py` — DES's parts, each on its own (`Part`: a value, or why not): the statements with the cover page's shares and public float (`dei:EntityPublicFloat`, kept since D141) and the filing index from `FundamentalsService`, dividends and short interest from `CorporateActionsService`, the quoted closes, and β on SPY from `RegressionService` (2 years, weekly, no shifts); "Fetch all" fetches the SEC and Massive first (D141)
- `services/insiders.py` — a company's insiders from the store (`load`), and the fetch as `StepChain` steps: the index refreshed, then the window's missing XML filings 25 a step, newest first, each stored whole (`insider_filings`, `insider_owners`, `insider_transactions`, `insider_footnotes`, schema v19; `insider_datasets` and the date index, v20) (S4a, D146); the quarterly files as steps (listing, then each missing quarter newest first, three years or back to 2006), the view across companies, and a company known only from those files (S4b, D147)
- `services/holders.py` — Holders' data: "Fetch holders" (the newest two windows) and "Fetch 8 quarters" as `StepChain` steps, each window downloaded to a temporary file, imported (rows per standing filing and mapped CUSIP for two quarters, totals for every CUSIP for eight, counted once) and deleted; a ticker's holders from the store (`view`): each filer's change and kind, the value at the quarter's price, the figures and the quarters (HDSa, D172); the warning when the closes show a split that isn't stored: D57's gap test on S3's sessions and traded bars (HDSb, D174)
- `services/cusip_map.py` — the CUSIP map's OpenFIGI steps for the identifiers due a mapping (none, 90 days old, or a ticker gone from the session), shared by the Heatmap and Ctrl+K's "Fetch fund holdings…", which maps the fund's names too (D143, D172)
- `services/news.py` — the news from the store (`load`: the filters, every publisher in the window, what each ticker's fetches cover), the fetch as `StepChain` steps (90 days first, two years on request, then from the newest less a day; a page of 1,000 a step), the daily run's `refresh` for held names, and EVT's stored articles (D149)
- `services/company_events.py` — EVT's timeline from the store (the index, stored insider filings, dividends, short interest, splits) for companies or the Markets watchlist, with what each lacks; "Fetch" as `StepChain` steps: the SEC's index and insiders, then Massive's dividends and short interest (D148)
- `services/drawings.py` — `DrawingService`: your lines on Chart, read and written by ticker under any spelling (D205)
- `services/chart_marks.py` — one ticker's trades, watched alerts, results releases, dividends and splits from the store, for Chart's marks (D202); fetches nothing, and names each kind that has none with the page that gets it
- `services/corporate_actions.py` — dividends and short interest for a ticker: the store with no network, or fetched from Massive first through the one shared `MassiveClient`; the ticker's closes from `WorkstationService.quoted_closes`; stored in `dividends`, `short_interest`, `corporate_fetches` (schema v16, upserted so history accumulates); covered from the earliest record served, or two years back if that's later (S2, D140, D162); many tickers' dividends in one request, for World (D179)
- `services/massive_extras.py` — SI's short volume with the day's volume from S3, else the stored bars; DES's free float (refetched at a week) and peers (at 30 days); IPO's offers, fetched as two years of listings then each upcoming status, with how each traded, its CIK and its EDGAR link (D173)
- `services/not_stored.py` — `NotStoredError(ValueError)`: what isn't stored, kept apart from the button that fills it, so Description and Insiders name their own buttons in a message the SEC and Massive services share; `str()` reads as before (G5b, D161)
- `FundamentalsService.filings` (`services/fundamentals.py`) — a filer's profile and filing index: the store with no network, or fetched first (`SecClient.submissions`: the main document and each older file); stored in `sec_profiles` and `sec_filings` (schema v15) (S1, D139)
- `services/filing_compare.py` — which reports are compared (a 10-K with last year's; a 10-Q with last quarter's, then the year-ago 10-Q and the last 10-K), from the store; "Fetch from SEC" as `StepChain` steps, the index then only what isn't stored (D196)
- `services/earnings.py` — ER's work from the store: the releases (the SEC index), their reactions (adjusted closes where stored, and SPY's), their quarters (FA1), the priced moves from stored chains (implied carry first), the next release with a typed date from the page's state; "Fetch" as `StepChain` steps (the index, the facts); "Fetch the release's chain" from IBKR; the collector's `collection_dtes` (D167)
- `services/earnings_matrix.py` — the Earnings matrix's work: FundamentalsService.statements (with the cover page's share counts) and the ticker's stored closes as quoted, the source reaching latest (D138)
- `services/overlay.py` — the Overlay page's work: prices only, each bar series read on adjusted (changes) and traded (values) prices through the Regression service, notes for a basis not stored and for Shiller's monthly averages (M1, D134)
- `services/ratio.py` — the Ratio page's work: two stored prices read through the Regression service, aligned in logs, `analyze_pair`, the weekly volatility beside a daily request, and the regression card (A on B in logs) from the Regression service (GR1, D125)
- `services/hedge.py` — hedges on stored data: the β proxy and a mix's book, today's shape (ρ, smile, spread), every candidate at every size, today's prices; offline (D70)
- `importers/shiller_csv.py` — Shiller's ie_data Data sheet saved as CSV → monthly series by header label; Oct = 1871.1, provisional last month dropped (T1, D61)
- `providers/ken_french.py` — Ken French's daily FF3, FF5 and momentum zips through the stdlib: client + pure parser, percent → fraction, terms in the docstring (D60)
- `providers/massive.py` — Massive's (formerly Polygon's) daily bars, split-adjusted, and dividends (every field, for DVD), short interest (D140), the daily market summary as traded, splits and the ticker list (D142), the economy endpoints whole with their bytes' SHA-256 (D145), a page of a ticker's news (D149) through the stdlib: the key only in an Authorization header, requests paced for the free plan, pages followed, typed errors, a session's date from its New York-midnight timestamp (D97); short volume, the free float, related tickers, and IPOs by listing date or one status (D173)
- `providers/fred.py` — FRED's API: VIXCLS, DTB3, DGS3MO as published; the key never logged, the credit line cited (D69); the daily breakevens, real yields and broad dollar for when a key is set (D145)
- `providers/massive_economy.py` — Massive's economy data (`/fed/v1/`): the catalog of 32 series, each with its FRED match, publisher and timing; parsing, nulls left out; the monthly real yields as the month's average yield less its breakeven (F1, D145)
- `providers/openfigi.py` — OpenFIGI's mapping API: CUSIPs to US tickers, ten a request, 2.4 s apart, a 429 waited out once, "BRK/B" as "BRK.B"; no key, no identity (D143)
- `providers/sec_nport.py` — funds' N-PORT: the fund ticker map, the EDGAR Atom feed, primary_doc.xml → FundHoldings (D62)
- `providers/sec_insiders.py` — a Form 3, 4 or 5's raw XML (the index's styled name without its `xslF345X0n/` folder) → OwnershipFiling: owners, Tables I and II, footnotes, remarks, the 10b5-1 box (S4a, D146)
- `providers/sec_insider_datasets.py` — the SEC's quarterly Insider Transactions Data Sets: the listing page's links (two folders), a quarter's zip as the open-market filings with their 10b5-1 footnotes, DD-MON-YYYY dates, the box as filed (absent before 2023) (S4b, D147)
- `providers/sec_13f.py` — the SEC's Form 13F data sets: the listing page's windows (two folders, two name shapes, binary megabytes), a window's filings (submission, cover and summary joined), its holdings lines streamed one filing at a time and summed by CUSIP; a header without a needed column refused (HDSa, D172)
- `providers/cftc.py` — the CFTC's Commitments of Traders, both reports with options counted, through its public API: no key; each column spelled out, a full page asks for the next, a row that can't be right refused by name, and an error when every row is (D198)
- `storage/series_store.py` — outside series as fetched: ext_series (meta, fetched_at, file SHA-256) + ext_values, replaced whole per fetch (schema v7, D60)
- `storage/holdings_store.py` — fund ticker map + every N-PORT report date kept (schema v8, D62); held symbols' ISINs (v9, D66) (position_store: each import's file hash, v10, and delete after a backup, D74)
- `storage/holders_store.py` — thirteenf_windows, thirteenf_filings (each filing with its standing and counted flags), thirteenf_holdings (a row per standing filing and mapped CUSIP, keyed by CUSIP, period, filer and accession; two quarters), thirteenf_totals (every CUSIP, eight quarters); rows written in batches, the rest of an import one transaction (schema v22, D172)

### The desk (D93)

Models as voices: each states scorable claims about today's book and the
market, every day, and is scored once their day has passed. Nothing
trades.

- `data/desk.py` — the record: `Claim` (quantiles at 5/25/50/75/95%, or an event's probability, about a target's `.return`, `.vol` or `.fall` over a horizon in NYSE sessions), `Book` (priced holdings, cash, what was left out, the market's close), `Proposal`, `VoiceOutput`, `Snapshot` (canonical JSON, SHA-256), `Decision` (cites a snapshot's hash, states what it expects as claims), `Outcome` (D96, D102, D104)
- `models/baseline.py` — the no-edge voice every other is scored against: a driftless random walk at the last 63 sessions' volatility; return quantiles, ending-down odds, realized-vol quantiles from the exact χ², the deepest fall simulated on daily closes (`deepest_falls`) (D96, D102)
- `models/voices.py` — garch, gjr, regimes and bootstrap, each the baseline's claims with one assumption changed, about the book and the market; garch and regimes propose volatility-managed risk; gjr, garch with bad news and fat tails (`models/gjr_garch.py`), reads every claim off simulated paths and proposes holding (D99, D102, D189)
- `models/liabilities.py` — a loan month by month (the payment a last month implies, a payment too small, the last cents, no interest until a day), the year's gain from paying down with freed payments at cash's rate, the return investing has to beat, Kelly's growth hurdle with the debt's rate in place of cash's, a chance read off five quantiles, and net worth (D191)
- `models/ideas.py` — the idea record's math: a stock's beta and no-edge quantiles from a year of returns, the lean's correlation from zero, its test by day over every open idea (Jaffe 1974), the two planned reads (O'Brien and Fleming 1979), and the quantile score over each usual move (D197)
- `models/quick_look.py` — how much of a stock's movement is its own (1 − ρ², the same as from the yardstick's beta and its error), its 95% range (Newey–West on the correlation, Fisher's transform), a limit answered above, below or too close to say, and the signs that a year of returns no longer describes it: one day that made most of it, gone quiet, rarely trades (D207)
- `models/tail.py` — the tail voice: the book's β and own risk beside SPY, applied to 20,000 windows of French's market since 1926 at today's bill rate (D103)
- `models/comparison.py` — the voices side by side: the book's claims in dollars, every shared claim lowest to highest, nothing averaged; proposals as trades, and a uniform-scale proposal read under every voice's law (D101)
- `models/scoring.py` — what happened to each claim's target, from one adjusted series fetched at resolution; quantile, Brier and log scores; skill against the baseline, tested on non-overlapping claims only; calibration; regimes by the century's volatility terciles; head to head between any two authors on the claims both made (D104, D112)
- `services/desk.py` — `take` (the book rolled forward and priced on one day, SPY beside it, every voice, stored once per data day, JSON beside the store), `resolve`, `record`, `view` for the page, `record_decision`, `record_run` and `runs`; refreshes French's files before a take when a week old; `extend` adds an extension's voices, each guarded so it can't stop a take (D96, D101–D105, D109, D2e)
- `services/alerts.py` — `AlertService`: `check` (`plan`, the requests as steps, then `judge`; the page runs the steps a task each, D190) fetches what the alerts lack through the market summary's own steps (the splits, the sessions, 40 a run), replays each one and keeps what it found; `board`, each alert with the sessions it should have been judged in and wasn't, and why; `add`, `answer`, `end` (AL, D187)
- `services/said.py` — `about`: your alerts on a stock and the decisions that trade it or make a claim on it, newest first, each with its day, where it's kept, your words and how it stands; pure, for Description's card (NOTE, D192)
- `services/liabilities.py` — `LiabilityService`: `board` (the debts, a margin loan counted once from the file, the history or as typed, and net worth on Portfolio's own analysis) and `compare` (paid down, in cash, or invested at each voice's one-year claim); it reads the book and the desk's stored snapshot and writes neither (D191)
- `services/ideas.py` — `IdeaService`: records an idea and its yardstick, takes forecasts blind until the window starts, resolves each once from closes fetched then (a stock that stopped trading ends at its last close; a source that failed or was offline waits), imports files, and counts the record by author and source (D197)
- `services/paired_closes.py` — `PairedCloses`: a stock's closes and SPY's on the same 253 sessions, asked for or from the store only; the idea record and the quick look both read them here, so their no-edge ranges can't differ (D197, D207)
- `services/quick_look.py` — `QuickLookService`: `fetch`, the SEC's parts and the short interest, each failing alone; `load`, the page, every fact a value or a `Missing`; it's never given the idea record (D207)
- `services/positioning.py` — `PositioningService`: `fetch` asks for each of the CFTC's two reports' rows changed since the newest held, each kept or failing alone; `daily`, the same once a first fetch has been made; `board` and `detail` from the store, each market judged against its own report's newest day (D198)
- `services/notify.py` — `Notifier`: whether Windows shows notifications, asked read-only, and one shown, both through the PowerShell that ships with Windows; the text goes in as environment variables, never as code; `Answer.taken` means accepted, not seen; your switch in the view state; no registry entry (AL, D190)
- `services/desk_report.py` — the desk as plain data, every unit named: `status` (the last run, the snapshot's age in sessions, the book's export and history, the backup, the record, and the alerts: an unchecked one is a problem, a met one a note, D187; and the scheduled runs that died, from `storage/job_log.py`, D201), `view`, `changes` between two snapshots, `record`, `decisions`; a snapshot cited by its stored hash (D109)
- `storage/desk_store.py` — desk_snapshots, desk_claims (each with its resolve day), desk_decisions, desk_outcomes, desk_runs; append only (schema v12, v13, v14)
- `storage/news_store.py` — news_articles (an integer key, Massive's id unique), news_tickers (each tagged ticker's place, label and reasoning, keyed by ticker and time), news_fetches (what each ticker's fetches covered); a refetch replaces an article (schema v21, D149)
- `storage/alerts_store.py` — alerts (the level as typed, the reason, how far it's checked, any problem) and alert_events (one a session, with its prices and your answer); a check is written only if the alert is still as it was read, so the app and the daily run can't both record it (schema v25, D187)
- `storage/liabilities_store.py` — liabilities: a row per dated record, none edited, the last typed holding; removing a debt backs the file up first (schema v26, D191)
- `storage/idea_store.py` — ideas, idea_forecasts, idea_outcomes (with the closes each was read from); append only (schema v29, D197)
- `storage/drawing_store.py` — drawings: a row per line on Chart, written whole under its key; a deleted one keeps its row, marked (schema v31, D205)
- `storage/positioning_store.py` — positioning_reports: a row a market and report day, in contracts, with when the CFTC posted and last changed it; a row fetched again replaces the old one, a fetch in one transaction (schema v30, D198)
- `storage/filing_texts_store.py` — filing_texts: a report's labelled text by accession number, compressed, as text so the CSV export is exact; a row from another version of the reader counts as not stored (schema v28, D196)
- `storage/extras_store.py` — short_volume (upserted by day), free_floats (a row per effective date), related_tickers (replaced on each fetch, in Massive's order), ipos (replaced by key) (schema v23, D173)
- `gui/pages/desk.py` — the Desk page: the voices' bands in dollars, where they disagree, what each would do and its effect under every voice's law, each voice's record, the snapshot and its book, each voice's reasoning and papers (D101, D105)
- `snapshot.py` — `python -m quant_hub.snapshot`: checks the alerts (`--no-alerts` skips them, D187), resolves what's due, takes the day's snapshot, then copies the store (`storage/backup.py`), each step going ahead when an earlier one fails; then records the run; for a scheduled daily run. Installed extensions' voices speak in it, and a problem loading them is one of the run's (D96, D104, D108, D109, D2e). Between the snapshot and the backup it fetches the held names' news, a note either way (`--no-news` skips it, D149), then the futures positioning that changed, also a note (D198). Its start and end go in the job log too (D201)
- `chains.py` — `python -m quant_hub.chains`: one scheduled collection of the watchlist's chains: connects to TWS once under its own client id, never again, stores each due symbol, records the run (`chain_runs`, schema v27) and disconnects (D195). Its start and end go in the job log too (D201)
- `alerts.py` — `python -m quant_hub.alerts list / check / add / answer / end`: your alerts, `list` as text or `--json`; `run_lines` words a check for the daily run too (AL, D187)
- `liabilities.py` — `python -m quant_hub.liabilities list / add / update / compare / remove`: asks for a debt's figures one by one, so none is an argument; no `--json` (D191)
- `ideas.py` — `python -m quant_hub.ideas add / forecast / import / list / show / record / resolve`; `list`, `show` and `record` as text or `--json`, which hides what the text hides; `text_found` words what the daily run resolved (D197)
- `look.py` — `python -m quant_hub.look AAPL [--fetch] [--own-share 0.6] [--json]`: one page of facts on a stock before you forecast it, text or JSON; exits with 1 when part of a fetch failed (D207)
- `positioning.py` — `python -m quant_hub.positioning [--market] [--fetch] [--json]`: the board or one market, text or JSON; `text_fetched` words a fetch for the daily run too (D198)
- `decide.py` — `python -m quant_hub.decide`: records a decision, its trades, reasoning and claims, on the newest snapshot, from flags or an agent's JSON; `--list`, with `--json` for an agent (D108, D109)
- `desk.py` — `python -m quant_hub.desk status / view / changes / record / scorecard / whatif`, text or `--json`; only reads; `view` and `whatif` load extensions' voices first (D109, D111, D112, D2e)
- `timeline.py` — `python -m quant_hub.timeline MSFT AAPL` or `--watchlist`: the Events page's rows from the store, text or `--json`; only reads (D148)
- `earnings.py` — `python -m quant_hub.earnings MSFT AAPL` or `--watchlist`: the Earnings page's figures from the store (the next release and its priced move, the history, the last releases), text or `--json`; only reads (D167)
- `holders.py` — `python -m quant_hub.holders MSFT`: the Holders page's figures from the store (the quarter's holders, institutional and sole shares, price, how complete; the largest holders with their change; the kinds; the quarters), text or `--json`, `--quarter`, `--top`; only reads (HDSb, D174)
- `world.py` — `python -m quant_hub.world`, `--view`, `--session`: the World page's board from the store, text or `--json`; only reads (D179)
- `news.py` — `python -m quant_hub.news MSFT AAPL`, `--watchlist` or `--held`: the News page's rows from the store, text or `--json`; only reads (D149)
- `filing_compare.py` — `python -m quant_hub.filing_compare MSFT`, with `--form`, `--section` and `--json`: Filing compare's lists from the store; names a report that isn't stored and exits 1; only reads (D196)
- `models/weighing.py` — a trade weighed on the desk: the book after it at the snapshot's close (value unchanged, cash the other side), shorts and margin flagged (D111). `DeskService.whatif` runs every voice on both books from the returns `take` built (D111)
- `trades.py` — `python -m quant_hub.trades import-activity / import-positions / trips / timing / held`, text or `--json` (`services/trades_report.py`); the imports only append (D110)
- `console.py` — `safe_console()`: every command line's first call, so a redirected Windows console (cp1252) prints "?" for what it can't show instead of crashing the run (D113)
- `profile.py` — `python -m quant_hub.profile [--json] [--template]`: your profile beside the settings, how you want the agent to work, read over its defaults and checked field by field as the settings are; never holdings or numbers (D129)
- `TRADING_CHAT.md`, `.claude/skills/*/SKILL.md`, `.claude/settings.json` — the agent environment (D130): the brief, the six routines (`/setup`, `/morning`, `/week`, `/consider`, `/review`, `/scorecard`), each starting from the profile and reading only Quant Hub's commands; the read-only commands allowed without asking. `tests/test_agent_routines.py` holds every command, subcommand, flag and profile field they name to the code
- `tools/holdings_scan.py`, `.githooks/pre-commit` — the holdings scan (D131): the symbols, account ids and amounts of $100 or more in the CSVs under the profile's two download folders, and the amounts in your debts (D191), read fresh on each commit and never written down; a commit adding any is refused, and with `--public` so is a private mark. Standard library only, run with `-I`, so it works before anything is installed; on once `git config core.hooksPath .githooks` is set (`/setup` offers)
- `storage/backup.py` — the store copied with SQLite's online backup to dated files, the newest `[backup] keep` kept (D108)
- `storage/job_log.py` — each scheduled job's start and end, in `desk/<job>-runs.jsonl` beside the store and not in it, so a job that dies before the store opens still leaves a trace (D201)

### Your trades

A broker's own history, replayed against its exports to the cent, as
round trips, as timing against luck, and as the returns the account
really had.

- `data/activity.py` — `Transaction` (quantity = change in shares, amount = change in cash, each kind's rules, its account type from its wording), `ActivityFile`, the key and occurrence numbers that let overlapping exports count a row once (D90, D91, D106)
- `importers/activity_csv.py` — the generic layout, and Fidelity's history download by its header: an action map holding only wording seen in real exports, everything else kept as other; a bad row named with its line (D90–D92)
- `models/ledger.py` — the history replayed against the positions exports: each holding's residual, same-day trades placed either way, opening gaps; each export's cash checked to the cent (`cash_lines`: settled cash and margin types, short cash aside, no line for a margin loan; `margin_lines` is that loan) (D92, D106, D191)
- `models/lots.py` — FIFO lots and round trips flat to flat, P&L from the cash, income beside it; the open lots' basis against an export's (D94)
- `models/timing.py` — how well each trade was timed: the exact P&L split, better days in ±5/±10 sessions against the exact null (the arcsine law convolved), markouts net of β with a sign test, MFE/MAE/capture (D100)
- `models/held.py` — returns as held: units and all the cash day by day, value at traded closes, external flows, time- and money-weighted returns, the same flows in SPY, growth of $1 and its drawdown (D106, D107); the book replayed from the history's first day, the window from the first session 90% priced by closes where SPY has a close too, and `unpriced` naming the stretch before it and why
- `services/activity.py` — imports (every file read first, then all stored or none), `reconcile`, `round_trips`, `basis_checks`, `timing`, `held`, and `current_holdings` (the newest export rolled forward, its cash from the history when it reconciles) (D90–D107)
- `storage/activity_store.py` — activity_imports + activity, keyed by (row key, occurrence) with INSERT OR IGNORE (schema v11). The table isn't `trades`: an extension may own that name in the same file
- `gui/pages/heatmap.py` — the Heatmap page (Ctrl+K: HMAP, IMAP): the treemap by sector colored in nine bins, a sector zoom, a table, the movers, "Fetch holdings"; a click opens DES (D143)
- `gui/pages/alerts.py` — the Alerts page (Ctrl+K: AL): the met ones with their answers, the table, the form, the history, "Check now" through `StepChain`, the notification's switch and test; each read announces `events.AlertCount`, which the sidebar and the status bar show, and `MainWindow.count_alerts` rereads it from the store at launch and every 10 minutes (AL, D190)
- `gui/pages/screener.py` — the Screener page (Ctrl+K: EQS): filters applied as typed, the count line with who a missing value left out, the first 500 matches sorted by a clicked heading, saved screens in the state store, the export, the two fetches as `StepChain`s (D181)
- `gui/pages/world.py` — the World page (Ctrl+K: WEI, GLCO, each on its view through `Page.show_code`): the board by group with tinted changes, the session and Fetch, the year's history with Movers' backfill, a card on the fund clicked; a double click opens Chart (D179, D185)
- `gui/step_chain.py` — `StepChain`: a plan's steps one per task, a GUI timer between steps that share a spacing, stop and resume (Movers, the Heatmap; D142, D143)
- `gui/pages/movers.py` — the Movers page (Ctrl+K: MOST): most active, gainers, losers, dollar volume for a stored session, filtered by universe, cap and count; "Fetch latest" and "Backfill two years" run a step per task, a GUI timer spacing Massive's requests; double-click opens DES (D142)
- `gui/pages/ipos.py` — the IPO page: the offers with their terms and how each traded, filters (status, window, exchange, offer size, kind), double-click for Description, "Prospectus on EDGAR", "Fetch IPOs" (D173)
- `gui/pages/description.py` — the Description page (Ctrl+K: DES): price, valuation (EM's Last 4Q), dividends, risk (β, short interest), profile, size; buttons open FA, EM, DVD, SI, CF, INS, HDS, Chart, Prices and Regression on the company (`show_ticker`, `select_series`, `select_pair`) and the latest 10-K on EDGAR (D141); Massive's free float beside the filed public float, and a Peers card whose peers open Ratio, with "Overlay all" (D173); "What you've said", your alerts and decisions on it, each row opening its page (D192)
- `gui/pages/dividends.py` — the Dividends page (Ctrl+K: DVD): yields, growth, frequency, the yield chart, the history (D140)
- `gui/pages/short_interest.py` — the Short interest page (Ctrl+K: SI): the latest report, the chart by settlement date, every report (D140); the daily short volume off exchange: the ratio with the settlement dates dotted, the off-exchange share, the days, D144's label (D173)
- `gui/pages/insiders.py` — the Insiders page (Ctrl+K: INS): activity over 3, 6 and 12 months, monthly bars under the close (`charts.Bars`), every transaction and Form 144 notice, "Fetch insiders" through `StepChain` (S4a, D146)
- `gui/pages/holders.py` — the Holders page (Ctrl+K: HDS): the quarter's tiles (holders, the institutional share with the sole-discretion share, the price, how complete the quarter is), the holders as a table by value or a treemap of the 100 largest and one Others tile colored by the change, Kind and the puts and calls, a row or tile opening its 13F; over the quarters as bars and lines and a table; "Fetch holders" and "Fetch 8 quarters" through a `StepChain` (HDSb, D174)
- `gui/pages/company_events.py` — the Events page (Ctrl+K: EVT): Next up, the timeline (date, time and session, company, category, what, detail; ahead rows marked, warnings tinted), categories, window and insider filters, Not stored, "Fetch" through `StepChain` (D148)
- `gui/pages/news.py` — the News page (Ctrl+K: N, CN, NH): the articles with Massive's label tinted, the reader with Massive's reasoning, the window, about-or-mentions, publisher and word filters, Not stored, "Fetch" and "Fetch 2 years" through `StepChain` (D149)
- `gui/pages/filings.py` — the Filings page (Ctrl+K: CF): the profile; every filing latest first, filtered by group, form and date; open on EDGAR (the document or the index); CSV (S1, D139)
- `gui/pages/filing_compare.py` — the Filing compare page (Ctrl+K: FC): the changed paragraphs, the one selected beside its old text (or above it, when narrow), in context, on SEC.gov; the sections with their counts or states; what's counted and not listed; "Fetch from SEC" through `StepChain`; opened from Filings' "Compare" too (D196)
- `gui/pages/earnings.py` — the Earnings page (Ctrl+K: ER, ERN): the next release (priced move and band, the fill's share, the other reading and the shape, the straddle, the chain), the reactions as bars with the priced ±move behind, the releases (session, quarter, revenue and EPS, move, vs SPY, priced), the history, the typed date, "Fetch" through `StepChain` and "Fetch the release's chain" (D167)
- `gui/pages/earnings_matrix.py` — the Earnings matrix page (Ctrl+K: EM): the metric's matrix, values or growth, a quarterly chart, the multiples table, provenance on hover, CSV and JSON (D138)
- `gui/pages/financials.py` — the Financials page (Ctrl+K: FA): three statements, quarterly (with the trailing twelve months) or yearly, latest first, in millions; derived and computed cells lighter; every cell's provenance on hover (`DataTable.set_rows` tooltips); the ratios; CSV and JSON exports. "Show" reads the store with no network, "Fetch from SEC" fetches first (`FundamentalsService.statements`) (FA2, D136)
- `gui/pages/overlay.py` — the Overlay page (Ctrl+K: HMS): Change % (adjusted) or Value (traded, log scale), the readout's change and price, the table over the window, colors by picker slot from `PALETTE.categorical` (eight, checked as lines); `Series.bridge` and `.detail` and `readout_columns` in `charts.py` (M1, D134)
- `gui/pages/chart.py` — the Chart page (Ctrl+K: G, GP), a `FillPage`: one background job reads the whole series and computes its indicators, one at a time, so an arrow held on the watchlist draws only the last name; the window, zoom, Log and % only redraw. `candles.CandleChart` draws it: linked panes on an axis of sessions, days, weeks or months by the width, every pane refitted to what's in view, round labels on a log or % axis, the last close's tag, your marks (`gui/candle_marks.py`) and your lines (`gui/candle_drawings.py`), shown at once and written after; the wheel zooms and a drag pans (D185, D200, D202, D205)
- `gui/components.py` — `Toolbar`, `FoldingChoice`, `PanelButton` and `SymbolList` (D200): a row of controls that folds into menus before it clips, a menu holding a panel of controls, and a list of names the arrow keys step through; made for Chart and usable by any page that's mostly one chart
- `gui/pages/prices.py` — the Prices page (Ctrl+K: HP, HCP): the daily table newest first, the summary tiles, Traded or Adjusted, the windows or two dates, CSV and JSON export (P1, D133). `DataTable.set_rows` drops old rows before refilling, since refilling laid-out rows was quadratic (D133)
- `gui/pages/regression.py` — the Regression page (Ctrl+K: HRA, BETA): the fit, β by sampling, the added-variable scatter, rolling β and R², diagnostics, influence, Sync history, the data line (R2, D124)
- `gui/pages/ratio.py` — the Ratio page (Ctrl+K: GR): both legs rebased, the ratio on a log scale with causal ±1σ/±2σ bands, where it is now against a random walk's rate, its volatility and decomposition, rolling correlation, the spread and cointegration (GR2, D126), the regression card and "Open in Regression" (GR1, D125)
- `gui/pages/trades.py` — the Trades page: imports, round trips and their pieces, the check against the exports, timing, and returns as held (D95, D100, D107)

### Exporting everything (D121)

Everything git doesn't hold, in one zip you can read without Quant Hub:
the store (by SQLite's online backup), every table as CSV from that same
copy, the state folder, the folders in `[export] include`, a generated
README and a manifest of every file's SHA-256. Keys in TOML files and the
store's older copies are left out unless asked for. It only reads.

- `data/archive.py` — the manifest: `FileEntry`, `TableEntry`, `LeftOut`, `Manifest`; its JSON, sorted so the same state writes the same text; every path checked so a restore can't leave its target; a newer format refused
- `storage/export.py` — every table of a store's copy as CSV in key order, each value exact (integers in full, floats in their shortest round-trip form, RFC 4180 text; only NULL and empty text look alike), `schema.sql`, row counts, `integrity_check`; a table holding a BLOB is left to the store's copy
- `storage/backup.py` — `copy_database`, the online backup both the daily copy and the export use
- `services/export.py` — `export_everything`: what's collected and what's left out, secrets blanked line by line and the result parsed again (a file it can't prove clean is left out whole), written to `.partial` and renamed when complete, the README with a sentence per table; `verify`: every name, size, hash, header and row count, and the store's integrity
- `export.py` — `python -m quant_hub.export [--out] [--with-keys] [--with-backups] [--json]`, and `--verify ARCHIVE`
- `gui/main_window.py`, `gui/pages/data.py` — Ctrl+K's "Export everything…" and the Data page's Everything card, on the worker

Restore puts an archive back, with the app closed (D122). It never
deletes: whatever is in the way is renamed aside first, and if a rename
fails (Windows refuses one while the app holds the store), every rename
is undone and nothing has changed.

- `services/restore.py` — `plan_restore` (only reads): verify, refuse a newer schema or a `.gpg` archive, decide where each part goes (into another folder, the store stays inside it and the settings' `[store] path` is set to it, and include folders go back only under `include_to`), what moves aside, each file checked to stay in its place; `restore`: the moves, undone on a failure, then the unpacking, with left-out keys commented out
- `config.py` — `store_path`: where a settings text puts the store, as `load_config` reads it, before the file exists
- `restore.py` — `python -m quant_hub.restore ARCHIVE [--home] [--include-to] [--dry-run] [--json]`; a `.zip.gpg` is decrypted first, into a temporary folder (D123)

The copy off the machine (D123): each daily run, after its local copy,
exports everything, encrypts it with gpg to a public key whose secret half
lives off the machine, and puts it in a folder a cloud drive syncs. The
run holds no secret, and the cloud only ever holds ciphertext.

- `data/archive.py` — `archive_time` (an archive's time, from its name) and `retained`: the newest `keep` and the newest of each of the last `months` months, at most `keep + months`
- `services/offsite.py` — `find_gpg` (settings, the path, then Git for Windows'), `encrypt` (to `.partial`, renamed when whole), `decrypt`, `prune` (only an export's names, and stale partials), `copy_offsite`: export to the state folder, encrypt, delete the plaintext whatever happened, prune; an MSYS2 gpg gets its keyring path in its own form
- `snapshot.py` — the step after the local copy; its archive is one of the run's notes, a failure one of its problems; `--no-backup` skips it too
- `services/desk_report.py` — `status`'s off-machine line: the newest archive and its age in sessions; a problem when none, or older than five sessions; a note when none is set up
- `config.py` — `[backup] offsite`, `recipient` (a fingerprint, spaces allowed), `offsite_keep`, `offsite_months`, `gpg`

The user guide inside the app (H1 to H3; D163, D166, D168, D169): the
guide's Markdown, read from the clone and rendered by Qt, in a dock beside
the page, and F1 opening the page's entry, an extension's page's too.

- `guide.py` — toolkit-free: the guide's folder (`docs/guide/` in the clone, else `None`), its GitHub address at `main`, GitHub's anchors (`slug`, `anchors`), and where each link goes (`route`: a guide file, GitHub or the web, or nowhere); the window's title `"Guide"`, which `extensions.merge_pages` refuses to a page
- `gui/guide_viewer.py` — `GuideViewer`: a file at a time on the GUI thread, its headings named, `theme.style_document` applied; `setOpenLinks(False)`, so each click goes through `route`; Back (Alt+Left), Start, On GitHub; the file and heading saved on hide
- `gui/theme.py` — `style_document` (headings, code, tables from the palette and the spacing scale), `GUIDE_WIDTH`, and the palette's link colors, `accent_hover`
- `gui/workspace.py` — panels: a dock opened in the right area, beside every docked page, at its narrowest; never the active page; always closable
- `gui/main_window.py`, `gui/top_bar.py` — `open_guide` (GitHub when the clone's folder is missing), Ctrl+K's "Guide", the "?" beside the search
- `guide.py` (H2) — `AREAS` and `DATA_PAGE`, moved from `tests/test_guide.py`, and `entry(page)`: each page's entry as a file and a heading, or `None` for an extension's; `FILES`, the three Ctrl+K opens; `shows_nothing(anchor)`, the name of an entry's "Shows nothing?" line, and `heading()`, the heading GitHub can open instead
- `gui/guide_viewer.py` (H2) — each entry's "Shows nothing?" line named after its heading; a note above the file for one open (`open(..., note=)`)
- `gui/components.py` — `is_empty(page)`: a visible `EmptyState`, or a visible `Note` not marked `reading`, as the quote test reads a page's messages less its header's status
- `gui/main_window.py` (H2) — F1, an application shortcut, so it works from a floating page, and the "?": `guide_to_page`, the active page's entry at its "Shows nothing?" when it `is_empty`, else at its heading, or the start page with a note for a page with no entry; Ctrl+K's "Guide: <page>" and the three files
- `extensions.py` (H3) — `PageSpec.guide`, an extension page's own entry, a Markdown file's absolute path, optional; `page_guides`, the placed pages' files by title, by `merge_pages`' rule, which `app.py` hands the window
- `guide.py` (H3) — `route_beside`: in an extension's file, a Markdown file beside it opens in the viewer and a web address in the browser; nothing else
- `gui/guide_viewer.py`, `gui/main_window.py` (H3) — an extension's file named by its absolute path; On GitHub off for it; a missing line falls back to its heading, a missing heading to the top; a missing file gives the no-entry note and a warning

## Concurrency model

Threads that exist: **GUI/main** (the Qt event loop), **task-worker** (one,
in `TaskRunner`), **ibkr-network** (created per connect, runs
`EClient.run()`).

Two seams confine all threading:

1. **Inside `broker/ibkr.py`** — ibapi is callback-based on the network
   thread. Each request registers a `_Pending` slot (a `threading.Event` +
   buffers) keyed by request id; the caller blocks on `event.wait(timeout)`;
   callbacks fill the buffer and set the event. Callers therefore see plain
   blocking methods that raise `BrokerError` subclasses. Nothing
   callback-shaped escapes this file.
2. **`tasks.py` + the pump** — the GUI never calls blocking methods
   directly; it calls `tasks.submit(fn, on_done, on_error)`. The worker runs
   `fn`, queues the result, and `MainWindow._pump` (a 16 ms `QTimer`, one
   60 Hz frame) invokes the callback **on the GUI thread**. The same pump drains the
   EventBus, which is how broker state changes (`ConnectionEvent`) and log
   records (`LogEvent`) reach widgets. Push events = bus; request/response =
   TaskRunner.

Why not asyncio (D1): the official ibapi is thread-based, and threads +
queues is the smallest correct model. It carried over unchanged from the
original Tk front end to Qt (D31).

## Page responsibilities and data flow (M6, D23/D24)

```
Dashboard  = workstation overview: store KPIs, market explorer, watchlist,
             GBM forecast sandbox, store table, research shortcuts
Markets    = real market observations: explicit source, provenance columns
Returns    = one stored security's return histogram (HRH): the latest move's
             rank, tails, A-D and JB, a Q-Q view (D84, D85)
Data       = what the store holds, by kind: outside series with a preview and
             citation, fund holdings, chain snapshots, price history (D64)
Trades     = your broker's history imported (Fidelity's download or the generic
             layout), replayed against every positions export, cost basis checked,
             round trips and their FIFO pieces, every transaction (TR5a, D95)
What-if    = weight vectors (typed, built from today's book, or the four references)
             through Portfolio's analysis side by side, with the crash replay and
             risk shares; saved sets; nothing trades (A3, D72–D73, D89)
Hedge Lab  = every hedge on the book (β proxy since 1926, or today's mix): the
             frontier, growth and drawdown, the crash table, the selected hedge's
             card with today's price (HEDGE U1–U4, D71, D89)
Simulator  = controlled stochastic experiments (the GBM/Monte Carlo lab)
Options Lab= pricing/IV, multi-leg strategies, MC check over one MarketInputs
GARCH Lab  = conditional-volatility fit: synthetic GARCH or explicit source history
Vol Lab    = implied-vol surface from an OptionChain; GARCH/realized overlay;
             heatmap or rotatable 3D surface (D32); the variance premium (D77)
Kalman Lab = local level / local linear trend on log prices: synthetic or source history
Markov Lab = hidden volatility regimes in returns (Gaussian HMM, BIC over 1–3):
             synthetic worlds or source history
Portfolio  = imported positions (or the example): risk first: VaR/ES, risk
             contributions, beta, the replayed drawdown, Kelly with its error;
             then growth by sleeve with hedge sizes and the options book
             (D45), α/β regressions, rolling β and residual links (D44)
Valuation  = a DCF from SEC filings: seeded assumptions,
             EV bridge, projection, WACC × g grid, reverse DCF with every
             root, a screen, saved valuations (D46–D48)
RESEARCH…  = GARCH Lab, Vol Lab, Kalman Lab, Markov Lab, Research
```

**No global source state.** ``MarketService.get_history/get_quote`` take a
required ``source`` argument; each page owns and displays its choice
(Markets' selector; Simulator is synthetic by construction). GARCH Lab names
its market source per fit; `ibkr` therefore traverses the existing
SQLite-first `CachedSource` path. Every fit runs as one TaskRunner job, so
both the fitted parameters and every chart panel describe the same returns.
The Options Lab (D28) owns a source selector in its underlying card:
`manual` inputs, or `services/underlying.load_underlying` on a named source
(one TaskRunner job: history → realized vol, quote → spot, falling back to
the last close when the quote is unavailable). Every tab then prices off the
single resulting ``MarketInputs``. The models never know the source.
In Surface mode (C4) the card also holds a ``MarketSurface``, fitted from
the newest saved chain on one TaskRunner job. The Pricer and Strategy tabs
take each contract's σ, r and q from it (``OptionLeg.vol/rate/
dividend_yield``), and spot is the chain's own. The
Simulator keeps the D15 invariant: one TaskRunner job → one immutable
``(sim, analysis, mc)`` triple → every chart/stat renders from it.

**Quotes carry provenance** (``Quote.mode: MarketDataMode`` — live/frozen/
delayed/delayed-frozen/synthetic/unknown; timestamp = trade time when the
source provides it). Inside ``broker/ibkr.py`` (D22): quote requests
stream briefly and self-cancel; live+delayed tick ids and the
``marketDataType`` callback are normalized; entitlement advisories
(10167/10089) never fail the request or touch connection state; no usable
price within ``quote_timeout_s`` raises ``NoMarketDataError`` with the
advisory as the reason, which Markets renders as an UNAVAILABLE row with
the reason in its inspector. Connection health and per-instrument
entitlement are therefore fully independent states.

Historical series flow ``MarketService → CachedSource`` into the store;
the Dashboard's market explorer and watchlist read it back through
``services/workstation.py`` (Markets' "Sync 1Y history" fills it). A richer
historical-research surface is a later milestone.

`PriceHistory` (sorted unique DatetimeIndex; `close` required, finite, > 0;
OHLCV passed through when present) is the contract that makes every consumer
source-agnostic. Validation lives there once — future models must not
re-validate defensively.

## Market-data persistence (Milestone 4)

Real (IBKR) history flows through a caching pipeline that synthetic data
deliberately bypasses (experiments are reproducible from parameters;
persistence is for acquired observations):

```
IBKRBroker ──► IBKRSource.fetch_bars (raw frame, volume lots→shares)
                  ▲ only when the sync plan says fetch
CachedSource.get_history            (services/cached_source.py, task-worker)
  1  BarStore.coverage ──► plan_sync ──► FULL_HIT | PARTIAL_HIT | MISS
  2  fetch only missing ranges  ──► validate_ohlcv_frame (data/bars.py)
  3  BarStore.insert_bars (upsert; inserted/replaced counted + logged)
  4  record coverage, capped at YESTERDAY (today's bar is provisional)
  5  BarStore.query_bars over the full window ──► PriceHistory
```

Key properties (decisions D17–D21):

- **Store**: SQLite via stdlib `sqlite3`, default `~/.quant_hub/
  market_data.db` (`AppConfig.db_path`). Three tables — `instruments`
  (identity: symbol/sec_type/exchange/currency), `bars` (PK: instrument,
  source, bar_size, ts; CHECK constraints on OHLC sanity; re-insert
  replaces), `coverage` (synced date intervals, merged on write).
  Uniqueness is database-enforced, never Python-only.
- **Coverage ≠ bar existence**: weekends/holidays make "no bar" ambiguous,
  so cache decisions come from explicit coverage intervals; the arithmetic
  is pure (`data/ranges.py`, `services/sync.py`) and every decision logs as
  full-hit / partial-hit / miss with fetch ranges and insert counts.
- **Time**: daily/weekly/monthly bars are naive exchange session dates
  stored as ISO text (lexicographic = chronological). Intraday bar sizes
  are rejected at the broker boundary until a timezone policy exists (D19),
  and the analytics annualization (252/yr) assumes daily anyway.
  `CachedSource` accepts daily bars only: its coverage rule is a daily one.
- **Price bases** (D38): every request names traded or adjusted. Traded
  bars cache as above. Adjusted ones are refetched whole on the first
  adjusted request of a day, since every ex-date rescales the past. That
  daily refetch runs the split guard (adjusted/traded must be a dividend
  step function), which refetches traded history that straddles a split.
  It can't see a split IBKR left unadjusted in both bases, as it did in
  much of its pre-2006 history. `PriceHistory.split_gaps`
  (`data/splits.py`, D57) names those overnight gaps, and pages show them.
  Nothing repairs them.
  `bars` keys on the basis (schema v2), and `refreshes` records each
  series' last full refetch.
- **Schema and backups** (D36): `build_core` runs
  `storage/schema.prepare_store` before any store opens the file. It reads
  the version from `schema_migrations`, copies the whole file into
  `backups/` with SQLite's online backup API before any migration step,
  applies the steps in order, and refuses a file from a newer app. Each
  store's `CREATE TABLE IF NOT EXISTS` still defines the current schema for
  a new file; migration steps change old ones.
  - All of it happens in one transaction that holds the file's write lock
    (D199), so a failed step leaves the file as it was.
  - A second program that finds the same old file waits for the lock (up
    to a minute), reads the version again, and goes on. An up-to-date file
    is never locked.
- **Same-day bars**: never marked covered; a request ending "now" refetches
  exactly today's bar each time, upserting the provisional value.
- **Failure**: a failed fetch fails the whole request (no silently partial
  series); `BrokerError` subclasses distinguish not-connected / invalid
  contract / no data / pacing / timeout, and the GUI shows the message.
- **Offline (D50)**: the exception is `SourceOfflineError` (TWS closed, no
  network; `NotConnectedError` is one).
  - The cache then serves the stored, covered bars, as long as they form
    one stretch inside the request. A real interior gap still fails.
  - The history carries `offline_reason`, and every page that shows the
    result says so.
- **What the source doesn't serve**: a provider may serve only so far
  back, a limit that moves forward daily (Massive's free plan: two years,
  D97). `BarSource.serves_from` says where it is today. `plan_sync` lists
  the missing ranges before it as unserved, and nothing there is fetched.
  Massive refuses a window wholly before it (HTTP 403, which used to fail
  the whole request) and quietly cuts one that straddles it (which used to
  be recorded as coverage the store never got). The store's older bars
  still serve, and the history carries `served_from` so a caller can say
  why its series starts late.
- **Days with nothing to serve** (D199): Massive also refuses (HTTP 403) a
  window that holds no published session, such as a weekend and the Monday
  still open. `MassiveSource` asks only from the window's first trading day
  when nothing in it has finished, and for nothing when it holds none. A
  refusal of a window with a finished session in it is still raised.
- **Fetch semantics**: D11 stands — IBKR requests end "now" with a duration;
  the adapter slices. A leading/interior coverage gap therefore fetches
  from the gap to now; harmless, because inserts upsert and coverage merges.

## GUI conventions (`gui/`, D31)

- **Design system.** `theme.py` holds every token (navy surfaces, ink,
  accent, validated series and status colors, fonts, spacing, radii) and
  generates the one application stylesheet. Widgets declare *what* they
  are via `role`/`variant` dynamic properties (`card`, `pageTitle`,
  `primary`, `segment`, …); the stylesheet decides how that looks. No hex
  constants, font sizes, or `setStyleSheet` calls in pages (a `StatusDot`
  coloring itself from a palette token is the one documented exception).
- **Pages are assembled from `components.py`**, never from raw styled
  widgets; a new visual pattern becomes a component first. Long text that
  could widen a card uses `ElidedLabel`. Pages that can outgrow the window
  subclass `ScrollPage` (scroll, never clip) and reflow on resize. A page
  that's mostly one chart subclasses `FillPage` instead (D200): it fills the
  window and never scrolls, so the wheel is the chart's, and its controls go
  in one `Toolbar`, which folds when it's narrow.
- **Charts** are pyqtgraph widgets in `charts.py` (candles in
  `candles.py`): render-only, precomputed
  inputs, view-only ranges driven by page controls, and a snapped
  crosshair + readout as the hover layer. Three pan and zoom
  along time: `timeline.py` (D58), because 221 papers don't fit one view,
  `CandleChart` (D185), to read years of bars one at a time, and
  `StackedTimeSeries` (D204), with Ctrl held, since its pages scroll.
  `link_time` gives charts of the same dates one zoom and one crosshair. Matplotlib is not used in pages
  (a future research figure may embed it via the QtAgg backend).
- **Status colors** (good/warning/critical) mean *state* — connection
  health, signed values, check results — and are never chart series
  colors. State is always color + text (or sign), never color alone.
- **Lifecycle.** Pages normally build on first navigation and stay alive.
  The Volatility Lab and its WebEngine widget are prepared before the main
  window is shown (D40), so Qt establishes its graphics surface up front.
  Preparation does not run jobs: `on_show` refreshes on visits, and
  `on_hide` persists via `ViewStateStore`. Pages reach the shell
  only through `Shell` (`navigate`, `publish_commands` for Ctrl+K).
- **Card grid (D56).** A page lays its cards on `CardGrid` (`gui/card_grid.py`,
  imported from `components`): `add(name, card, x, y, w, h)` or
  `add_column(...)` with default places on 12 columns, then
  `pages.base.saved_grid(grid, store, "<key>.cards")`. The user drags
  and resizes cards; the grid keeps each at least its minimum size,
  collapses hidden cards, and saves the layout.
- **Docks (D55).** Each page sits in one dock of `gui/workspace.py`, a
  `QMainWindow` nested in the shell. Pages tab together, split side by
  side, or float, and cards stay inside their page. `on_show`/`on_hide`
  follow whether a page can be seen, so several can be shown at once.
  Navigation opens a closed page as a tab of the active one. At shutdown
  every shown page gets `on_hide`, and the layout plus the window's
  geometry are saved under the view-state key `workspace`. Ctrl+K's "Reset
  layout" goes back to the first page alone. The user guide is a *panel*
  (D166): the window's own dock, opened beside the pages rather than
  tabbed, never the active page, and always closable.
- **Async results carry a token** when the user can supersede a request
  (e.g. switching symbols); stale results are dropped, not painted.
- **Consistent sizing.** Every control is `CONTROL_HEIGHT` tall; fields use
  `FIELD_S/M/L`; every page's right-hand inspector is `SIDE_PANEL_WIDTH`
  (inputs + stats on labs, selection details on Markets). Forms put the
  caption above the input; `Field.number()` parses, flags the field red and
  raises a message the page shows in its header status line.
- **Header status vs. card subtitle.** The `PageHeader` status line is for
  transient messages and errors; what a chart *shows* (source, sample,
  seed) lives in its card subtitle, so an error never leaves a chart
  unlabeled.
- **Replacing widgets.** Hide a widget before replacing it (`DataTable`
  does this for cell widgets): Qt deletes replaced widgets only on the next
  event-loop pass, and until then they paint over their replacement.
- **Showing widgets.** Attach children to their parent before calling
  `show` or `setVisible(True)`. A parentless widget is a desktop window;
  even a brief show during construction flashes a taskbar entry.
- **Live recalculation.** Closed-form pages recompute as you type through
  `pages.base.debounce` (150 ms after the last keystroke); Enter commits at
  once. Anything that blocks or simulates stays on the TaskRunner and is
  only *marked stale* by input edits, never re-run automatically.
- **Sizing rules.** `ScrollPage` fills the viewport and scrolls only below
  the content's minimum (its body layout opts out of height-for-width,
  which would otherwise size pages to their *preferred* height). It never
  scrolls sideways, so it asks for its content's minimum width instead,
  and the window's minimum width is the sidebar plus the widest page built.
  Only the window's minimum height is fixed, so the sidebar's page list
  scrolls when the window is shorter than it. Tabbed content uses
  `PageStack`, which sizes to the visible page, not the tallest.

## Quant-module conventions (follow the GBM exemplar)

Every future quantitative module (`data/synthetic.py` is the template):
mathematical description + discretization in the module docstring;
assumptions and units stated; inputs validated in `__post_init__`/entry;
no unexplained numerical constants; diagnostics where meaningful; tests
covering determinism (seeded), shape, domain invariants, invalid-input
rejection, and statistical validation against closed forms when they exist.
Models never import GUI, broker, or service code.
