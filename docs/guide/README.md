# The user guide

What each page needs before it shows anything, which button on which page
fetches it, and how to read what it shows (D150,
[the plan](../guide-plan.md)). It starts where the main
[README](../../README.md)'s "Getting started" ends.

**In the app,** F1 opens the entry of the page you're on, in a dock
beside it, and the **?** beside the search does the same. On a page that
has nothing to show yet, it opens at the entry's "Shows nothing?", which
quotes each message the page can show with what to do. Ctrl+K's **Guide**
opens this page, and **Guide:** with a page's name, such as **Guide:
Heatmap**, that page's entry. A link to another of the guide's files opens
in the dock, and a link to the code or the decisions opens on GitHub.
**Back**, or Alt+Left, returns.

## What's where

- **This page:** the pages by area, and every Ctrl+K code.
- **[first-run.md](first-run.md):** from a fresh install to every page
  showing something. The settings first, then the fetches in order, each
  with how long it took, then what can wait.
- **[data.md](data.md):** what feeds what. One row per kind of stored
  data: where it comes from, the setting it needs, the button that fetches
  it, the pages that read it, how far back it goes and how it stays fresh.
  It describes the Data page too.
- **`pages/`:** an entry per page, by area, each in five parts: For,
  Needs, Using it, Reading it, Shows nothing?
  - [pages/markets.md](pages/markets.md): markets and prices, with the
    price bases (G2).
  - [pages/companies.md](pages/companies.md): the companies, from their
    SEC filings and Massive (G3).
  - [pages/book.md](pages/book.md): your book, from your broker's files
    (G4a).
  - [pages/labs.md](pages/labs.md): the labs and Research, each on a
    synthetic world first, then on real history (G4b).
- **[commands.md](commands.md):** the nine command lines, `py -3.12 -m
  quant_hub.<name>`: what each does and prints, its flags, and an
  example.

The math is in the module docstrings, and the reasons are in
[DECISIONS.md](../../DECISIONS.md). The guide links to them rather than
repeating them.

## The pages by area

Quant Hub has 35 pages. An installed extension adds its own, which its
repository documents. F1 on one opens its entry when the extension names
a file for it.

**Markets and prices** ([pages/markets.md](pages/markets.md))
- **Markets:** your watchlist's quotes, each with its source and time,
  and what the store holds for each symbol.
- **Movers:** a session's most active stocks, gainers, losers and dollar
  volume, from every US stock's day.
- **IPO:** the offers, upcoming and two years back, and how each traded
  over its first day, week and month.
- **Heatmap:** the S&P 500, the Dow or your watchlist as tiles by sector,
  colored by the session's change.
- **Prices:** one stored security's daily bars as a table, newest first.
- **Return histogram:** one stored security's returns against a normal,
  with the latest move's percentile.
- **Overlay:** up to eight stored prices on one chart, from the same base
  date.
- **Regression:** a security's returns on up to four others or outside
  series, with β by sampling and the diagnostics.
- **Ratio:** two stored prices as a ratio, with its bands, its
  correlation and a regression of one on the other.

**Companies** ([pages/companies.md](pages/companies.md))
- **Description:** a company at a glance, with its free float and peers,
  and a button to each page beside it.
- **Financials:** the income statement, balance sheet and cash flow from
  the SEC filings, quarterly or yearly.
- **Earnings matrix:** one line of the statements by quarter and year,
  its growth, and trailing multiples.
- **Earnings:** each results release, the stock's reaction, and the move
  the options price for the next one.
- **Filings:** a company's SEC profile and every filing it has made.
- **Dividends:** a stock's dividend history, its yields and its growth.
- **Short interest:** FINRA's twice-monthly short interest, with days to
  cover, and the daily short volume off exchange.
- **Insiders:** directors', officers' and 10% owners' buying and
  selling, and who's buying across companies.
- **Holders:** who owns a company, from managers' 13F filings: each
  manager's change from the quarter before, and the institutional share.
- **Events:** filings, insiders' trades, dividends, splits, short
  interest and news on one dated timeline, with what's ahead.
- **News:** Massive's news about a company or the watchlist.
- **Valuation:** a discounted cash flow from a company's SEC filings, and
  a screen.

**The book** ([pages/book.md](pages/book.md))
- **Dashboard:** what the store holds, a stored security's chart, and a
  model sandbox. It imports CSV files of daily bars.
- **Desk:** every voice's view of your book today, in dollars, and each
  voice's record.
- **Portfolio:** your imported positions with option-aware risk.
- **Trades:** your broker's history, replayed against your positions,
  with each round trip's timing and the returns the account had.
- **What-if:** weight vectors through Portfolio's analysis, side by side.
  Nothing trades.
- **Hedge Lab:** puts, spreads, collars, trend, vol targeting and cash on
  the book, each costed against what it saved in every crash.

**The labs** ([pages/labs.md](pages/labs.md))
- **Simulator:** GBM and Monte Carlo against the closed forms.
- **Options Lab:** Black–Scholes–Merton, implied vol, multi-leg
  strategies and a Monte Carlo check.
- **GARCH Lab:** conditional volatility, on a synthetic or real history.
- **Volatility Lab:** implied-vol surfaces with arbitrage checks, and the
  variance risk premium.
- **Kalman Lab:** a hidden price level, and trend, filtered from noisy
  closes.
- **Markov Lab:** Gaussian regimes, filtered against the true states.
- **Research:** backtests that walk forward with explicit costs, and a
  paper library.

**The store**
- **Data:** what's stored, where it came from and how fresh it is
  ([data.md](data.md#the-data-page)).

## Ctrl+K

Ctrl+K finds any page by its name. These codes find one too (Godel
Terminal's command names, `PAGE_ALIASES` in `quant_hub/app.py`):

| Code | Page |
|---|---|
| `HP` | Prices |
| `HCP` | Prices |
| `HRH` | Return histogram |
| `HRA` | Regression |
| `BETA` | Regression |
| `GR` | Ratio |
| `HMS` | Overlay |
| `FA` | Financials |
| `EM` | Earnings matrix |
| `ER` | Earnings |
| `ERN` | Earnings |
| `CF` | Filings |
| `DVD` | Dividends |
| `SI` | Short interest |
| `DES` | Description |
| `MOST` | Movers |
| `HMAP` | Heatmap |
| `IMAP` | Heatmap |
| `INS` | Insiders |
| `HDS` | Holders |
| `EVT` | Events |
| `N` | News |
| `CN` | News |
| `NH` | News |

Ctrl+K also runs the fetches that have no page of their own
(`quant_hub/gui/main_window.py`):
- **Fetch Ken French factors**, **Fetch FRED series**, **Fetch economy
  data** and **Import Shiller CSV…**, the Data page's buttons;
- **Fetch fund holdings…**, which asks for a fund's ticker, then maps
  its holdings' CUSIPs to tickers for Holders;
- **Collect today's chains**, with IBKR;
- **Fetch the market summary** and **Backfill the market summary**, the
  Movers page's buttons;
- **Sync index history from IBKR:** SPX and the VIX, as deep as IBKR
  serves them;
- **Export everything…**;
- **Guide:** this guide, beside the page; **Guide:** with a page's name,
  that page's entry; and **Guide: the first run**, **Guide: what feeds
  what** and **Guide: the commands**, those files;
- **Reset layout** and **Reset this page's cards**.

What each fetch stores, and which pages read it, is in
[data.md](data.md).
