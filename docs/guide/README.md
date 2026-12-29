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

- **This page:** the pages by area, how Ctrl+K finds a company or a page,
  every code, and its calculator.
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
- **[commands.md](commands.md):** the command lines, `py -3.12 -m
  quant_hub.<name>`: what each does and prints, its flags, and an
  example.

The math is in the module docstrings, and the reasons are in
[DECISIONS.md](../../DECISIONS.md). The guide links to them rather than
repeating them.

## The pages by area

Quant Hub has 40 pages. An installed extension adds its own, which its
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
- **Screener:** every listed company, filtered on market cap, valuation,
  growth and sector.
- **World:** countries, regions and commodities through US-listed funds:
  each one's change over a day, a week, a month and the year.
- **Chart:** one stored security's daily candles, with volume, averages,
  Bollinger bands, RSI and MACD.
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
  what you've said about it, and a button to each page beside it.
- **Financials:** the income statement, balance sheet and cash flow from
  the SEC filings, quarterly or yearly.
- **Earnings matrix:** one line of the statements by quarter and year,
  its growth, and trailing multiples.
- **Earnings:** each results release, the stock's reaction, and the move
  the options price for the next one.
- **Filings:** a company's SEC profile and every filing it has made.
- **Filing compare:** what a company's newest 10-K or 10-Q added, dropped
  and reworded against the one before.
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
- **Alerts:** your own prices, day's moves and dates, checked after each
  session, with your reason and what you did about it.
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

## The mouse on a chart

**On a chart over time,** on Overlay, Ratio, the labs and most other pages:
- **Hold Ctrl and turn the wheel** to zoom about the pointer. The plain wheel
  scrolls the page.
- **Drag** to move along once you've zoomed. **Double-click** to see all of
  it again.
- **Point at it** for each date's values. Off the chart, the line above it
  gives the last date in view.
- **The height follows** what's in view, except on a scale of its own, such
  as a probability's 0 to 1.
- **Charts of the same dates move together,** with one crosshair: Ratio's
  five, and Portfolio's replay and rolling β.
- Changing an input that keeps the same dates keeps your zoom. Other dates
  start whole.

**On [Chart](pages/markets.md#chart)** the plain wheel zooms, since that page
doesn't scroll. The Dashboard's price chart, the forecast fans, and charts over
price, strike or days to expiry don't zoom.

## Ctrl+K

Ctrl+K finds a company or a fund with every page for it, any page by its
name, and the commands below.

### Finding a company or a fund

Type a ticker or part of a name, and Enter opens the first row
(`quant_hub/gui/command_search.py`, D176, D178).
- **A name's own row says what it opens:** "MSFT · Microsoft Corp →
  Financials". That's the page in front when it takes the name, else
  Description. Going through companies on one page is then Ctrl+K, the
  ticker, Enter.
- **Under an exact ticker, its other pages follow,** each with its code.
  Only pages that can show that kind of name are listed.
- **A ticker, a space, then a code** opens that page on it: "msft fa".
  Part of the page's name works too: "msft hold".
- **Either spelling of a share class works:** BRK.B, BRK-B or brkb.
- **Opening a page reads the store and never fetches.** The page says what
  to fetch when it has nothing.

**The keys:**

| Key | What it does |
|---|---|
| Down, Up | highlight a row; the box shows its ticker, and typing on asks for its pages |
| Enter | runs the highlighted row, or the first |
| Tab | lists the pages of the highlighted name, or of the first |
| Esc | closes the list |

**What's searched** is only what's stored
([data.md](data.md#the-secs-ticker-map)): the SEC's lists of companies and
funds, Massive's list of every US ticker, the symbols with daily bars, and
the outside series by id or title.

**The order:** an exact code or page name, an exact ticker, pages and
commands starting with the text, that ticker's other pages, more tickers,
names, series, then the rest. Within names, common shares and funds come
before preferreds, and the most traded first. So "si" opens Short
interest, and the company with that ticker is the next row.

**What a row can say:**
- "“`<text>`” isn't in the stored lists (SEC `<date>`): Fetch the ticker
  lists": nothing matches. Enter fetches the SEC's two lists again, for a
  new listing. It can also be a brand or a misspelling, which the lists
  don't have: try part of the company's name.
- "… set [sec] identity in settings.toml": the same, and the fetch needs
  that setting first ([first-run.md](first-run.md)).
- "No ticker list is stored yet: …": **Fetch the ticker lists** brings the
  SEC's, and **Fetch latest** on Movers brings Massive's, with the ETFs'
  names.
- "No daily bars for `<SYM>`: sync them on Regression": the price pages
  need daily bars. Enter opens Regression, where **Sync** fetches them.
- "`<SYM>` has no page for “`<text>`”": no page or code by that name takes
  it.
- "not in today's lists": the name is no longer listed, and something is
  still stored for it. The SEC pages open by its CIK.
- "bars end `<date>`": its stored bars stop more than ten days before the
  newest stored ones. The ticker may be another company's by now.
- "mutual fund … → Fetch fund holdings…": no page shows a mutual fund.
  Enter fetches its holdings from the SEC.

### The codes

These find a page too (Godel Terminal's command names, `PAGE_ALIASES` in
`quant_hub/app.py`):

| Code | Page |
|---|---|
| `G` | Chart |
| `GP` | Chart |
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
| `FC` | Filing compare |
| `DVD` | Dividends |
| `SI` | Short interest |
| `DES` | Description |
| `MOST` | Movers |
| `HMAP` | Heatmap |
| `IMAP` | Heatmap |
| `EQS` | Screener |
| `WEI` | World |
| `GLCO` | World |
| `INS` | Insiders |
| `HDS` | Holders |
| `EVT` | Events |
| `N` | News |
| `CN` | News |
| `NH` | News |
| `AL` | Alerts |

`WEI` opens World on its indices, `GLCO` on its commodities. `CALC` opens
no page: it types the `=` of a sum.

### A sum

Text that starts with `=` is a sum (`quant_hub/data/calc.py`, D193). The
first row is the answer, with the sum as it was read, and Enter copies the
number. `CALC` and Enter types the `=` and lists the functions.

| You type | The answer (the prices are made up) |
|---|---|
| `=MSFT-10%` | 396.00: 10% under MSFT's last stored close, 440.00 |
| `=1.2%*sqrt(252)` | 0.1905, or 19.05%: a day's volatility as a year's |
| `=shares(500, MSFT, MSFT-10%)` | 11: how many shares lose at most 500 there |

- **A ticker is its newest stored close,** as traded. The row under the
  answer says from which day. It's never live, and nothing is fetched. A
  close more than five sessions old isn't used, nor is a day still open.
- **After + or −, a percent is of what's before it:** 440 − 10% is 396.
  Anywhere else 10% is 0.10, and 5% + 3% is 8%. Where it could mean either,
  the row says how to write each.
- **Commas:** 1,000 is fine by itself. Inside a function commas separate, so
  write 1000.
- **A share class takes a dot,** BF.B, since `-` subtracts here.
- **`^` is a power,** and `sqrt`, `ln` and `exp` are there too.

**The functions.** In the first five, money you receive is positive and
money you pay is negative, as in Excel. `fv` and `type` may be left out;
`type` is 1 when payments come at the start of each period.

| You type | Gives |
|---|---|
| `pmt(6%/12, 360, 200000)` | −1,199.10: the payment a month |
| `nper(9%/12, -500, 10000)` | 21.75: how many months |
| `rate(24, -500, 10000)*12` | 18.16%: the rate a year |
| `pv(rate, periods, payment)` | what it's worth today |
| `fv(rate, periods, payment)` | what it's worth at the end |
| `ear(6%, 12)` | 6.17%: a yearly rate with its monthly compounding |
| `annual(5%, 90)` | 21.88%: 90 days' return as a year's |
| `cagr(100, 150, 3)` | 14.47%: the growth a year over 3 years |
| `regain(20%)` | 25%: the gain that undoes a 20% loss |
| `hitrate(60, 40)` | 40%: the share of trades that must win to break even, when a win makes 60 and a loss costs 40 |
| `shares(500, 440, 396)` | 11: how many shares lose 500 between 440 and 396 |

**What a row can say:**
- "No recent close is stored for `<SYM>`" and "`<SYM>`'s newest stored close is
  `<n>` sessions old": **Fetch latest** on Movers brings every US ticker's,
  or type the price itself.
- "Two rates fit these payments, so there are two answers": both are right.
  It happens when money comes in, goes out, then comes in again. Highlight
  the second to copy it.
- "No answer: 50.00 a period never covers the 75.00 of interest": the debt
  only grows.
- "The rate is 600% a period: 6 is 600%, and 6% is 0.06": a % is missing.
- "It assumes the rest of the year repeats these days": `annual` on less
  than a year is a guess about the rest of it.
- "It assumes you get out at your exit, and a stock can open past it":
  `shares` can lose more than the amount you gave.

### The commands

Ctrl+K also runs the fetches that have no page of their own
(`quant_hub/gui/main_window.py`):
- **Fetch Ken French factors**, **Fetch FRED series**, **Fetch economy
  data** and **Import Shiller CSV…**, the Data page's buttons;
- **Fetch fund holdings…**, which asks for a fund's ticker, then maps
  its holdings' CUSIPs to tickers for Holders;
- **Fetch the ticker lists:** the SEC's companies and funds, which Ctrl+K
  itself searches: two requests, with the SEC identity;
- **Collect today's chains**, with IBKR;
- **Fetch the market summary** and **Backfill the market summary**, the
  Movers page's buttons;
- **Fetch fundamentals** and **Fetch cash flows**, the Screener's;
- **Sync index history from IBKR:** SPX and the VIX, as deep as IBKR
  serves them;
- **Export everything…**;
- **Guide:** this guide, beside the page; **Guide:** with a page's name,
  that page's entry; and **Guide: the first run**, **Guide: what feeds
  what** and **Guide: the commands**, those files;
- **Reset layout** and **Reset this page's cards**.

What each fetch stores, and which pages read it, is in
[data.md](data.md).
