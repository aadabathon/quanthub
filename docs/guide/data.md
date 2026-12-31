# What feeds what

Every kind of data Quant Hub keeps, with the button that fetches it and
the pages that read it. Each row was read from the code: the page's
constructor in `_sections` (`quant_hub/app.py`), then its services and
their stores. [first-run.md](first-run.md) puts the fetches in order.

Everything is kept in one SQLite file, `~/.quant_hub/market_data.db`
unless `[store] path` in `settings.toml` says otherwise (D17). Pages read
it without the network, and fetch only when you press a button, or when a
page whose source is `massive` or `ibkr` needs bars it doesn't have.

- **The table** gives each kind's setting, its buttons and its readers.
- **The rows below it** give each kind's provider, with the terms where
  they limit use, how far back it goes, and how it stays fresh.
- **The Data page** is at the end.

`tests/test_guide.py` fails when a page the app registers isn't in the
"Read by" column. A page is named there as the app names it, and a note
in brackets after it says what the page reads.

## The table

| Data | Needs | Fetch it with | Read by |
|---|---|---|---|
| [Daily bars](#daily-bars) | `[massive] key`, or `[ibkr]` with TWS; CSV files need nothing | **Sync** on Regression; **Sync 1Y history** on Markets; **Import CSV…** on the Dashboard; any page whose source is `massive` or `ibkr`, when it runs; the [`look`](commands.md#look) command's `--fetch` | Dashboard, Markets, Chart, Prices, Return histogram, Regression, Ratio, Overlay, Description (closes, and β on SPY), Earnings matrix (the multiples), Dividends (the yields), Short interest (each report's close, and the day's volume S3 hasn't stored), Insiders (the price beside each month), Earnings (each release's move, and SPY's), Valuation (Get price), Portfolio, Trades, What-if, Hedge Lab, Desk, Options Lab, GARCH Lab, Volatility Lab, Kalman Lab, Markov Lab, Research, Data, Holders (the quarter's close) |
| [Option-chain snapshots](#option-chain-snapshots) | `[ibkr]` with TWS; `[collect] chains` for the daily ones | **Fetch & fit** on the Volatility Lab, source `ibkr`; **Collect today's chains** on Data; **Fetch the release's chain** on Earnings | Volatility Lab (Market chain, and the premium history), Options Lab (Surface), Hedge Lab (today's shape), Earnings (the priced moves), Data |
| [French's factors](#frenchs-factors) | nothing | **Fetch Ken French** on Data | Regression, What-if (the crash stress), Hedge Lab (the β proxy), Desk (the tail voice and the regimes), Data |
| [FRED's series](#freds-series) | `[fred] key` | **Fetch FRED** on Data | Regression, Ratio (the dollar index), Overlay (the dollar index), Hedge Lab (the VIX), Data |
| [Massive's economy data](#massives-economy-data) | `[massive] key` | **Fetch economy** on Data | Regression, Ratio (the price indexes), Overlay (the price indexes), Data |
| [Shiller's data](#shillers-data) | your download of `ie_data.xls` | **Import Shiller CSV…** on Data | Regression, Ratio (the price), Overlay (the price), Data |
| [Every US stock's day](#every-us-stocks-day) | `[massive] key` | **Fetch latest** and **Backfill two years** on Movers; **Fetch** on World; **Check now** on Alerts; the daily run, while a price alert is on | Movers, Heatmap (the session), Screener (the closes), World, Events (the splits), Short interest (the day's volume), IPO (how each traded), Holders (the quarter's close, and the split check), Alerts |
| [IPOs](#ipos) | `[massive] key` | **Fetch IPOs** on IPO | IPO |
| [Share counts](#share-counts) | `[sec] identity` | **Fetch latest** on Movers | Movers (market caps), Heatmap (market caps), Screener (market caps) |
| [Every company's fundamentals](#every-companys-fundamentals) | `[sec] identity` | **Fetch fundamentals** on the Screener | Screener |
| [Companies' own cash flows](#companies-own-cash-flows) | `[sec] identity` | **Fetch cash flows** on the Screener | Screener (P/CF, and some P/E) |
| [Industry codes](#industry-codes) | `[sec] identity` | **Fetch fundamentals** on the Screener | Screener, Movers (the sectors) |
| [Funds' holdings](#funds-holdings) | `[sec] identity` | **Fetch holdings** on the Heatmap; **Fetch holdings…** on Data | Heatmap, Data |
| [Tickers for the holdings](#tickers-for-the-holdings) | nothing | **Fetch holdings** on the Heatmap; Ctrl+K's **Fetch fund holdings…** | Heatmap, Holders (which names it covers) |
| [Futures positioning](#futures-positioning) | nothing | the [`positioning`](commands.md#positioning) command's `--fetch`; after the first, the daily run | (no page yet, only that command) |
| [The SEC's ticker map](#the-secs-ticker-map) | `[sec] identity` | any SEC fetch on a company page: **Fetch from SEC**, **Fetch all**, **Fetch insiders**, **Fetch** on Events or Earnings, **Load** on Valuation; Ctrl+K's **Fetch the ticker lists**; the [`look`](commands.md#look) command's `--fetch` | Description, Financials, Earnings matrix, Earnings, Filings, Filing compare, Insiders (and who's buying across companies), Events, Valuation, IPO (each filer's CIK) |
| [Companies' facts](#companies-facts) | `[sec] identity` | **Fetch from SEC** on Financials or the Earnings matrix; **Fetch all** on Description; **Fetch** on Earnings; **Load** on Valuation; the [`look`](commands.md#look) command's `--fetch` | Financials, Earnings matrix, Earnings (each quarter's revenue and EPS), Description, Valuation, Holders (the shares outstanding) |
| [Companies' profiles and filings](#companies-profiles-and-filings) | `[sec] identity` | **Fetch from SEC** on Filings or Filing compare; **Fetch all** on Description; **Fetch insiders** on Insiders; **Fetch** on Events or Earnings; the [`look`](commands.md#look) command's `--fetch` | Filings, Filing compare, Description, Insiders, Events, Earnings (the releases), Movers (the sectors), IPO (the prospectus) |
| [Reports' text](#reports-text) | `[sec] identity` | **Fetch from SEC** on Filing compare | Filing compare |
| [Insiders' filings](#insiders-filings) | `[sec] identity` | **Fetch insiders** and **Fetch history** on Insiders; **Fetch** on Events | Insiders, Description (six months), Events |
| [Managers' holdings (13F)](#managers-holdings-13f) | `[sec] identity` | **Fetch holders** and **Fetch 8 quarters** on Holders | Holders |
| [Dividends](#dividends) | `[massive] key` | **Fetch from Massive** on Dividends; **Fetch all** on Description; **Fetch** on Events; **Fetch** on World (its funds') | Dividends, Description, Events, Earnings (an ex-date between the expiries), World (its funds' changes) |
| [Short interest](#short-interest) | `[massive] key` | **Fetch from Massive** on Short interest; **Fetch all** on Description; **Fetch** on Events; the [`look`](commands.md#look) command's `--fetch` | Short interest, Description, Events |
| [Short volume](#short-volume) | `[massive] key` | **Fetch from Massive** on Short interest | Short interest |
| [Free floats](#free-floats) | `[massive] key` | **Fetch all** on Description | Description |
| [Peers](#peers) | `[massive] key` | **Fetch all** on Description | Description |
| [News](#news) | `[massive] key` | **Fetch** and **Fetch 2 years** on News; **Fetch** on Events; the daily run | News, Events |
| [Positions](#positions) | your broker's positions export, or `[ibkr]` | **Import…** or **From IBKR** on Portfolio | Portfolio, Trades, What-if, Hedge Lab (today's mix), Desk, Valuation (Holdings) |
| [Transaction history](#transaction-history) | your broker's history export | **Import history…** on Trades | Trades, Portfolio (returns as held), Desk |
| [Desk snapshots and decisions](#desk-snapshots-and-decisions) | positions, and bars from the run's source | **Take a snapshot now** and **Record decision** on the Desk; the daily run | Desk, News (the held names), Description (what you've said) |
| [Alerts](#alerts) | `[massive] key` for prices; dates need nothing | **Set the alert** on Alerts, or the `alerts` command; checked by the daily run and **Check now** | Alerts, Description (what you've said) |
| [Your lines](#your-lines) | [daily bars](#daily-bars) for the name | the level and trend line tools on Chart | Chart |
| [Debts](#debts) | nothing | the [`liabilities`](commands.md#liabilities) command: `add` and `update` | (no page yet, only that command) |
| [Ideas](#ideas) | bars for the stock and SPY, a year of them | the [`ideas`](commands.md#ideas) command; resolved by the daily run | (no page yet, only that command) |
| [Saved valuations](#saved-valuations) | nothing | **Save valuation** on Valuation | Valuation |
| [What-if's saved sets](#what-ifs-saved-sets) | nothing | **Save typed** on What-if | What-if |
| [Research runs and papers](#research-runs-and-papers) | nothing | **Run**, **Run grid** and **Import PDFs…** on Research | Research |
| [The watchlist](#the-watchlist) | nothing | **Add** on Markets | Markets, Heatmap (its universe), Events, News |
| [Synthetic worlds](#synthetic-worlds) | nothing: never stored | each page's own run button | Simulator, Options Lab, GARCH Lab, Volatility Lab, Kalman Lab, Markov Lab, Research |

## Prices and chains

### Daily bars

Open, high, low, close and volume for a stock, fund or index, one bar a
day, on two bases: as traded, and adjusted for dividends too (D38).
- **From:**
  - **Massive** (formerly Polygon), with `[massive] key` (D97). Its terms
    allow personal, non-commercial use, including storing the data. They
    don't allow redistributing it or training an AI or machine-learning
    model on it, and stored copies go within 30 days if the license ends
    (`providers/massive.py`).
  - **IBKR,** with `[ibkr]` on and TWS running, read-only.
  - **Your CSV files,** stored under the source `file`
    ([below](#csv-files)).

  Each source's bars are kept under its own name, so one can be removed
  alone. A Massive fetch stores both bases at once.
- **Sync on Regression** fetches the symbols you type, from the source
  and span you pick (1, 2, 5 or 10 years), adjusted where the source has
  them. **Sync 1Y history on Markets** fetches a year of the selected
  symbol, as traded, from the page's source. Ctrl+K's **Sync index
  history from IBKR** fetches SPX and the VIX.
- **A page whose source is `massive` or `ibkr`** (Portfolio, Trades, the
  labs, Research, the Desk's snapshot) fetches the days it lacks when it
  runs, and stores them (`services/cached_source.py`). Chart,
  Prices, Return histogram, Regression, Ratio and Overlay read the store
  only.
- **How far back:** Massive's free plan serves two years, a limit that
  moves forward each day. IBKR serves as deep as it has. A file holds what
  it holds.
- **Fresh:** the daily run fetches the book's names and SPY from its
  source. The rest, by hand.
- **Traded or adjusted:** [price bases](pages/markets.md#price-bases).

#### CSV files

**Import CSV…** on the Dashboard's Market data card reads CSV files of
daily bars. They're validated like any provider's, and stored under the
source `file`, which every page can then use. The generic layout:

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

### Option-chain snapshots

Each fetch of an option chain is kept as a dated snapshot, quotes and all
(D33).
- **From:** IBKR only, with TWS running and option market data.
- **Fetched by:**
  - **Fetch & fit** on the Volatility Lab, with its chain source `ibkr`;
  - **Collect today's chains** on Data, for each symbol in `[collect]
    chains` not yet snapshotted in the window that's open;
  - the same collection, on its own, when TWS connects after 09:45 New
    York on a trading day (D63);
  - [`python -m quant_hub.chains`](commands.md#chains), the same
    collection on a schedule, without the app (D195);
  - for a symbol whose next results release is within three weeks, all
    three also ask for the expiries right after the release (D167);
  - **Fetch the release's chain** on Earnings, for one company.
- **How far back:** from your first snapshot. Nothing is backfilled, and
  a day nothing collected is missing. `desk status` names the ones missing
  from the last five sessions.
- **Fresh:** up to twice a trading day: at midday, and in the last 45
  minutes before the close.
- The source `stored` serves the newest snapshot without a connection.

## Outside series

The Regression page reads every outside series. Ratio and Overlay read
only those that are levels, such as an index or a price, because they
need prices.

Each source's terms were read before it was added. Each series is stored
as fetched, with its citation and the file's SHA-256, and the Data page
lists them.

### French's factors

Fama–French's daily three and five factors, momentum, and the bill rate,
from 1926 (D60).
- **From:** Kenneth French's Data Library, with no key. It states no
  license, so the files are used locally, never redistributed, and cited
  where they're shown (`providers/ken_french.py`).
- **How far back:** 1926-07-01 for the three factors, 1963-07-01 for the
  five.
- **Fresh:** the Desk's snapshot fetches a copy more than a week old.
  **Fetch Ken French** fetches now. The library rebuilds the files
  monthly.

### FRED's series

The VIX, the 3-month bill rates, breakeven inflation, the inflation-indexed
yields and the dollar index (`providers/fred.py`, D69).
- **From:** FRED, with a free key in `[fred] key`. Its third-party series
  are for personal use, and it asks for its credit line: "This product
  uses the FRED® API but is not endorsed or certified by the Federal
  Reserve Bank of St. Louis". The VIX comes from FRED because Cboe's own
  terms don't allow storing it.
- **How far back:** each series' whole history.
- **Fresh:** by hand.

### Massive's economy data

The Treasury curve, inflation and its expectations, labor and the funding
rates (effective fed funds, SOFR and IORB): 32 series, each matched to its
FRED series (F1, D145, `providers/massive_economy.py`).
- **From:** Massive, with the same `[massive] key`, on Massive's terms.
  The New York Fed's rates are cited as its terms ask.
- **How far back:** the curve from 1962, inflation from 1947, labor from
  1948, the fed funds rate from 1954; some series start later.
- **Fresh:** by hand. Each fetch replaces the series whole, since the Fed
  and the BLS revise.

### Shiller's data

Robert Shiller's monthly S&P price, dividends, earnings, CPI, the 10-year
yield and CAPE, from 1871 (D61).
- **From:** the `ie_data.xls` you download, its Data sheet saved as CSV.
  It's read from your copy and never redistributed.
- **How far back:** 1871.
- **Fresh:** import a newer download. Each import replaces the series,
  since Shiller revises.

## The market

### Every US stock's day

Every US stock's open, high, low, close and volume for a session, with
the ticker list and the splits (S3, D142).
- **From:** Massive's free plan, one request a session, on Massive's
  terms.
- **Fetch latest** fetches the sessions after the newest stored, up to the
  latest complete one: today's from 8:15 pm New York, when the free plan
  serves it. On an empty store, that's the latest two.
  **Backfill two years** fetches every missing session in the plan's two
  years, newest first. Each fetch takes the splits again, and the ticker
  list when it's a week old.
- **Fetch on World** takes the same sessions as Fetch latest, and the few
  older ones its changes run from, such as last year's final session. It
  leaves the ticker list alone. So a session can be stored with none
  around it: the Heatmap's weights and Holders' split check don't use one
  across such a gap (D179).
- **The daily run,** while you have a [price alert](#alerts), fetches the
  sessions missing among the last 40, back to the first stored, and the
  splits. One alert costs the same requests as fifty.
- **Size:** about 1.2 MB a session, so 300 MB a year when it's fetched
  every day. Each daily copy of the store carries it too.
- **How far back:** two years.
- **Fresh:** by hand, with Fetch latest; or by the daily run, while a price
  alert is on.
- **Ctrl+K's sums use its closes** (D193): `=MSFT-10%` is on the newest one
  stored ([the page on Ctrl+K](README.md#a-sum)).
- **Ctrl+K reads it too** (D178): the ticker list gives it the ETFs' names
  and each ticker's type, and the newest session puts the most traded
  names first.

### IPOs

The offers, upcoming and two years back: status, terms and identifiers
(X, D171).
- **From:** Massive's free plan, on Massive's terms. **Fetch IPOs** asks
  for two years of listings (681 offers on 2026-12-16, one request), then
  the rumored, pending and postponed offers, one request each.
- **Kept:** each offer by its ISIN, else its CUSIP, else its ticker and
  issuer; a fetch replaces its row, so a status change updates it.
- **Fresh:** by hand.

### Share counts

Each company's shares outstanding, from the SEC's frames, for the market
caps (S3, D142). With them come the weighted-average diluted shares, and
the earnings per share and net income that check them, for companies whose
cover page has no single count (D180).
- **From:** the SEC, with `[sec] identity`. It asks every program to say
  who is asking (its fair-access policy).
- **Fetched** in Fetch latest's chain on Movers: 37 small requests, about
  7 s. Without the identity, the caps are missing.
- **Fresh:** each quarter's figures are fetched again when they're a week
  old.

### Every company's fundamentals

Revenue, net income, operating cash flow, equity and diluted EPS for every
company that files with the SEC, by quarter and year (EQS, D180).
- **From:** the SEC's frames, with `[sec] identity`: one request gives one
  figure and one period for every company. 118 of them, about 25 s.
- **How far back:** three to four years, enough for twelve months and the
  twelve before.
- **Fresh:** by hand. A press fetches those over a week old again.
- **Size:** about 40 MB.

### Companies' own cash flows

Operating cash flow, and for some companies net income, from their own
filings, where the frames can't give twelve months (EQS, D180). Most
quarterly reports give cash flow for the year to date, which no frame has.
Where a company's cash flow doesn't add up to twelve months, or it files
none, its continuing operations' is asked for too (D186).
- **From:** the SEC, with `[sec] identity`, one request a figure: 3,724
  the first time, about 12 minutes. It can be stopped, and resumes.
- **Kept:** about three years, 10 MB.
- **Fresh:** by hand. A press asks only for companies with a newer quarter.

### Industry codes

Every filer's SIC code, from the SEC's quarterly Financial Statement Data
Sets, for the sectors (EQS, D180).
- **From:** the SEC, with `[sec] identity`. Only the list of filings inside
  each quarter's zip is read: three small requests a quarter.
- **Kept:** the newest four quarters.
- **Fetched** by the Screener's Fetch fundamentals, once a quarter's zip
  is new.

### Funds' holdings

A fund's full holdings as filed in its N-PORT report: each line's
identifiers, shares and weight (D62).
- **From:** the SEC, with `[sec] identity`.
- **Fetch holdings on the Heatmap** checks the index fund (SPY for the
  S&P 500, DIA for the Dow) and the eleven Select Sector funds. **Fetch
  holdings… on Data** asks for any fund's ticker.
- **How far back:** every report fetched is kept beside the older ones.
  Public reports come quarterly.
- **Fresh:** each fetch checks for a newer report.

### Tickers for the holdings

Each holding's ticker, mapped from its CUSIP, or from its ISIN when it was
filed without one (D143, D153). Holders reads managers' 13F filings for
the names mapped here (D170).
- **Mapped by** **Fetch holdings** on the Heatmap (the S&P 500, the Dow
  and the sector funds), and by Ctrl+K's **Fetch fund holdings…**, which
  maps the fund's stocks after storing its report (D172): a broad fund
  widens Holders to its names.
- **From:** OpenFIGI, with no key. FIGIs are in the public domain.
  Requests go ten identifiers at a time, 2.4 s apart.
- **Fresh:** a mapping is asked again when it's 90 days old, or when its
  ticker has no row in the latest session.

### Futures positioning

How many contracts each kind of trader is long and short in 50 futures
markets (D198).
- **From:** the CFTC's Commitments of Traders, its financial and its
  disaggregated report, with each option counted as its equivalent in
  futures. It's public domain, with credit asked. No key.
- **Fetched with** `py -3.12 -m quant_hub.positioning --fetch`
  ([the command](commands.md#positioning)): every report the first time,
  then the rows the CFTC added or changed.
- **How far back:** June 2006 for most. The S&P 500's combined contract starts
  in 2010, Bitcoin in 2018 and Ether in 2021. The Russell 2000 traded
  elsewhere from 2008 to 2017, so it has a gap.
- **Kept:** a row a market and report day, about 48,700 rows and 8 MB. A
  row the CFTC revises replaces the old one.
- **Fresh:** the daily run, once you've fetched it a first time. The CFTC
  publishes Monday's positions on Wednesday, and Wednesday's on Friday, at
  15:30 New York.

## Companies

### The SEC's ticker map

Every listed ticker with its company's CIK, from the SEC's list (W5,
D47).
- **Why:** the company pages take a ticker, and the SEC files by CIK.
  **Show** finds a ticker through the stored map, with no network.
- **Fetched** by any SEC fetch on a company page, when the map lacks the
  ticker or is a week old. Until the first, a ticker "isn't in the stored
  SEC ticker map", and a CIK works instead.
- **Either spelling of a share class** finds it: Massive's BRK.B is the
  SEC's BRK-B (D178).
- **Ctrl+K searches it** by ticker and by name, with the SEC's list of
  fund tickers beside it, which has no names. **Fetch the ticker lists**
  there fetches both at once, two requests.
- **From:** the SEC, with `[sec] identity`.

### Companies' facts

Each company's XBRL facts as filed: the statements, and the cover page's
shares and public float (W5, FA2, D136).
- **From:** the SEC, with `[sec] identity`. With facts stored, the pages
  work without it.
- **Fetched by** the buttons in the table. **Show** on Financials and the
  Earnings matrix reads the store only.
- **How far back:** everything the company has filed in XBRL.
- **Fresh:** a fetch takes the latest. Valuation's **Load** fetches when
  the stored facts are a day old, and its **Refresh** at once.

### Companies' profiles and filings

Each company's SEC profile (sector, exchanges, fiscal year, former names)
and its index of filings (S1, D139).
- **From:** the SEC, with `[sec] identity`.
- **How far back:** every filing the SEC lists for the company.
- **Fresh:** a fetch takes the latest.

### Reports' text

The words of a company's 10-Ks and 10-Qs, by section, without their layout
(D196).
- **From:** the SEC, with `[sec] identity`.
- **Fetched by** **Fetch from SEC** on Filing compare: up to five reports a
  company, and only those not stored.
- **How far back:** the reports you compare. A report filed as plain text,
  as most were before about 2001, can't be read.
- **Fresh:** a report doesn't change once filed. An update that reads
  reports better asks for them again.
- **Size:** about half a megabyte a company.

### Insiders' filings

Directors', officers' and 10% owners' Forms 3, 4 and 5, counted once
across amendments (S4a, S4b, D146, D147).
- **From:** the SEC, with `[sec] identity`, at its pace of ten requests a
  second.
- **Fetch insiders** takes one company's filings of the last two years.
  **Fetch history** takes the SEC's quarterly insider files, every
  company's at once: three years, or back to 2006 with **Back to 2006**.
- **Fresh:** a fetch adds what's missing. Nothing fetches at launch.

### Managers' holdings (13F)

Each manager's holdings of the mapped names, from the SEC's Form 13F data
sets, and every security's totals (HDSa, D170, D172).
- **From:** the SEC, with `[sec] identity`. A data set is three months of
  filings (a "window"), about 100 MiB zipped. It's downloaded to a
  temporary file, read and deleted: the zip is never kept.
- **Fetch holders** reads the two newest windows: holders for the newest
  quarter and the one before, about 120 MiB stored. **Fetch 8 quarters**
  reads six more, for each security's totals over eight quarters (about
  510 MiB to download, 12 MiB stored).
- **How far back:** holders for two quarters, totals for eight. A new
  quarter's holders replace the oldest's.
- **Fresh:** the SEC publishes a window after each quarter's 45-day
  deadline. **Fetch holders** reads the newest it doesn't have, and a
  window again when a name was mapped after it was read. Nothing fetches
  at launch.

### Dividends

Each dividend's dates, amount, frequency and type (S2, D140).
- **From:** Massive's free plan, on Massive's terms.
- **How far back:** what the plan serves, which was more than D140's two
  years: on 2026-12-04, MSFT's dividends from 2004. Every record is
  kept. The stored history counts as complete from the earliest record
  served, or two years back if that's later, and the growth rates need
  their base year inside that (D162).
- **World's 51 funds** come together, in one request, from two years back
  (D179).
- **Fresh:** by hand.

### Short interest

FINRA's twice-monthly short interest, with days to cover (S2, D140).
- **From:** Massive's free plan, on Massive's terms.
- **How far back:** what the plan serves: on 2026-12-04, MSFT's reports
  from 2017. Every report is kept.
- **Fresh:** by hand.

### Short volume

FINRA's daily short volume off exchange, per ticker (X, D171).
- **From:** Massive's free plan, on Massive's terms: from 2024-02-06, a
  ticker's two years in one request (718 days for MSFT).
- **Kept:** every day fetched; a later fetch adds the new days.
- **Fresh:** by hand.

### Free floats

Massive's free float: shares, percent of shares outstanding, and its
effective date (X, D171).
- **From:** Massive's free plan, on Massive's terms. It serves only the
  latest, so the store keeps each one fetched, and a history builds up.
- **Fresh:** Fetch all on Description fetches it again when it's a week
  old.

### Peers

Massive's related tickers for a company, "identified through an analysis
of news coverage and returns data" (X, D171).
- **From:** Massive's free plan, on Massive's terms. An unranked list,
  kept in Massive's order and replaced on each fetch.
- **Fresh:** Fetch all on Description fetches it again when it's 30 days
  old.

### News

Massive's articles about a company: headline, publisher, time and
Massive's sentiment label (S5, D149).
- **From:** Massive's free plan. The articles are for personal use, and
  never go into commits, documents or tests.
- **Fetch** takes 90 days the first time, then what's new. **Fetch 2
  years** takes the plan's reach.
- **Fresh:** the daily run fetches the held names' news. The rest, by
  hand.

## Your book

### Positions

A dated snapshot of your accounts' holdings and cash (P2).
- **From:** your broker's positions export (one file per account, from
  the same day, make one snapshot), or IBKR's live accounts.
- **Fetch:** **Import…** or **From IBKR** on Portfolio. Before any import,
  Portfolio, What-if and the Hedge Lab use an example portfolio, and say
  so. It's priced from Portfolio's **Prices from**: `massive`, else
  `ibkr`, else `file`, where it needs imported bars; or `synthetic`,
  made-up prices, if you pick it ([Portfolio](pages/book.md#portfolio)).
- **The files:** the layouts it reads are in
  [Portfolio](pages/book.md#portfolio).
- **How far back:** every snapshot is kept, by date.
- **Fresh:** import each new export.

### Transaction history

Your broker's transaction history (TR1, D90).
- **From:** your broker's history export. Exports that overlap add only
  what's new.
- **How far back:** as far as your exports go.
- **Fresh:** import each new export.
- **The files:** the layouts it reads are in
  [Trades](pages/book.md#trades).

## Made in Quant Hub

### Desk snapshots and decisions

Each day's book with every voice's claims, frozen, and your decisions with
theirs (D1, D96, D108).
- **The book** is the newest positions export, rolled forward by every
  trade imported since its day. It needs an export, not one read From
  IBKR; the history keeps it current.
- **Taken by** the daily run, `py -3.12 -m quant_hub.snapshot`, or **Take
  a snapshot now** on the Desk. Each snapshot is also written as JSON to
  `desk/` beside the store. The scheduled commands keep their starts and
  ends there too, in `snapshot-runs.jsonl` and `chains-runs.jsonl`, so
  that `desk status` can name one that died.
- **Decisions:** **Record decision** on the Desk, or `py -3.12 -m
  quant_hub.decide`.
- **Fresh:** one a data day. The daily run also scores the claims whose
  day has passed.

### Alerts

Your own levels, day's moves and dates, each with your reason, and every
time one was met with what you did about it (AL, D184, D187).
- **Set on** [Alerts](pages/book.md#alerts), or with `py -3.12 -m
  quant_hub.alerts` ([the command](commands.md#alerts)).
- **Checked by** the daily run, against
  [every US stock's day](#every-us-stocks-day), or by **Check now** and
  the command's `check`.
- **Needs:** `[massive] key` for prices. Dates need nothing.
- **Kept:** all of them, ended ones too. The level is as you typed it, and
  the splits since are applied when it's checked.

### Your lines

The levels and trend lines you draw on Chart (D205): each end's day, its
traded price and that day's close when you drew it, and when the line was made.
- **Drawn on** [Chart](pages/markets.md#chart). Nothing else reads them, and
  nothing watches them.
- **Kept:** by ticker. A line you delete keeps its record, marked with the
  time. Moving one replaces where it was.
- **The ruler** isn't kept.

### Debts

What you owe, as you type it: each debt's name, balance and the day it was
right, its rate, and if you like its monthly payment and what it bought is
worth (D191).
- **Typed with** `py -3.12 -m quant_hub.liabilities add`
  ([the command](commands.md#liabilities)). Nothing is fetched from a
  lender, and Quant Hub never asks for a login or an account number. A name
  with four digits in a row, a year aside, is refused.
- **Read by** that command alone. No debt enters Portfolio's figures, the
  desk's book, a claim, a score, `desk status` or a routine. No request
  carries one, and no log line holds its name or a figure.
- **Kept:** every record, by the day you typed it. The last one typed is
  what holds.
- **Fresh:** a debt with a payment is carried forward each month, and marked
  as an estimate with the day it's from. One without a payment stays as you
  typed it, so update it each month.
- **Copies:** the [export](#exporting-everything) and
  [the store's copies](#the-stores-copies) carry your debts, as they do
  your positions, and aren't encrypted; the copy sent off this machine is.
  Removing a debt deletes its records after a backup, and that backup and
  older copies keep them until you delete those.
- **The commit guard** (`tools/holdings_scan.py`) reads these amounts too,
  so a commit can't carry one.

### Ideas

Your ideas about a stock against the market, the forecasts of each and what
happened (D197).
- **Recorded with** `py -3.12 -m quant_hub.ideas add` and `forecast`
  ([the command](commands.md#ideas)).
- **Needs:** a year of daily closes for the stock and SPY, which `add`
  fetches from Massive, IBKR or your imported files.
- **Read by** that command alone. No idea enters the desk's record, a voice
  or a page.
- **Kept:** all of them, never edited or deleted. A resolved idea keeps the
  64 closes it was read from, about 1 KB, so its record can't move when a
  provider revises a price.
- **Resolved by** the daily run, once the window's last session has closed.

### Saved valuations


Each saved valuation, kept as it was, with a fingerprint of the filings
it used (W6).

### What-if's saved sets

Named weight vectors, saved on What-if with **Save typed**. They're
weights only, never positions (A3).

### Research runs and papers

Every completed run, with its exact inputs, and your papers' notes, PDFs
and links to runs. The literature canon ships with Quant Hub
(`quant_hub/data/canon/`): 258 papers, listed with their sources, but
not their PDFs.
- **Your PDFs** are copied into `market_data.papers/` beside the store
  (`<store>.papers/` if you renamed it), each named by a hash of its
  contents, so one file is kept once. **Import PDFs…** and **Attach
  PDF…** on Research put them there.
- **The store's copies don't take that folder:** the daily run's and the
  schema update's copy the database only
  ([below](#the-stores-copies)). **Export everything…** takes both.

### The watchlist

The symbols you add on Markets, kept with the page's own state.

### Synthetic worlds

The labs and Research can make a world from parameters you set, seeded,
where the truth is known. It's never stored: the parameters reproduce it.
The Simulator needs nothing else.

## The Data page

The Data page shows what's stored, where it came from and how fresh it is:
- **Outside series:** French's, FRED's, Massive's economy data and
  Shiller's, each with its source and citation. Pick one to plot it.
- **Fund holdings:** each fund's newest N-PORT report.
- **Option chains:** the snapshots per symbol, and the `[collect]
  chains` list.
- **Price history:** the daily bars per symbol, source and basis.
- **Everything:** **Export everything…** writes the store, its tables as
  CSV and your files to one zip, with the keys left out (D121,
  [below](#exporting-everything)).

Its buttons are the fetches in the table: **Fetch Ken French**, **Fetch
FRED**, **Fetch economy**, **Import Shiller CSV…**, **Fetch holdings…**
and **Collect today's chains**. A note says when a fetch lacks its
setting.

It doesn't list every US stock's day, the companies' data or the news.
Their pages show what they hold.

**Shows nothing?**
- "Nothing stored yet: Fetch Ken French needs no setting; each card says
  what the others need.", in the header: a fresh install. Press **Fetch
  Ken French**; each row of [the table](#the-table) says what the others
  need. Under each empty table, a line says what fills it.
- "`<n>` outside series · `<n>` funds · `<n>` chain snapshots · `<n>`
  price histories", in the header: what's stored, once anything is.
- "Select a series" / "Pick a row in Outside series to plot it here.":
  the preview, until you select a row. With none stored, fetch a series
  first.
- "FRED (the VIX, bill rates, breakevens, real yields and the dollar
  index) needs [fred] key = "…" in settings.toml: a free key from
  fredaccount.stlouisfed.org.": add the key, then restart. **Fetch FRED**
  needs it.
- "Economy data (the Treasury curve, inflation, labor and the funding
  rates, from Massive) needs [massive] key = "…" in settings.toml: a free
  key from massive.com.": add the key, then restart. **Fetch economy**
  needs it.
- "Fetching needs [sec] identity = "Your Name you@example.com" in
  settings.toml (the SEC's fair-access policy).", under Fund holdings:
  add your name and email, then restart. **Fetch holdings…** needs it.

### The store's copies

Two kinds of copy are made without asking:
- **The daily run** (`py -3.12 -m quant_hub.snapshot`) copies the whole
  store to `[backup] folder`, `backups/daily` beside the store by
  default, keeping the newest `[backup] keep` (14).
- **Before an update changes the store's schema,** the app copies it
  into `~/.quant_hub/backups/`, and never deletes those copies itself.

Both stay on the same disk. The export below is what leaves it.

### Exporting everything

(This was the main README's section of the same name.) Git holds the
code. Everything else, including the desk's record, your decisions and
your imports, lives in `~/.quant_hub`, and none of it can be rebuilt.
**Export everything…** (on this page, or in Ctrl+K) writes it all into
one zip:

| in the zip | what |
|---|---|
| `store/` | the store, copied consistently while the app runs |
| `tables/` | every table as CSV, with `schema.sql` to recreate them in any SQLite |
| `home/` | the state folder as it is on disk |
| `include/` | the folders in `[export] include`, such as your broker downloads |
| `README.md` | what each part is, what was left out, and how to read it without Quant Hub |
| `MANIFEST.json` | every file's size and SHA-256, and every table's rows |

- **What's left out by default:** keys in TOML files (fetch them again
  from their provider; `--with-keys` keeps them) and the store's older
  copies (`--with-backups` takes them). The zip's README lists everything
  left out, and why.
- **It only reads.** The store is copied through SQLite's online backup,
  so the app and the daily run can keep it open.
- **It holds your data.** Keep the archive as private as a bank
  statement.
- **From a terminal:** `py -3.12 -m quant_hub.export`, with `--out` and
  `--verify` ([commands.md](commands.md#export)).

**Restore puts it back,** with Quant Hub closed:
`py -3.12 -m quant_hub.restore <archive>`, with `--dry-run` first to see
what it would do ([commands.md](commands.md#restore)).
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
   `.zip.gpg` arrive; `py -3.12 -m quant_hub.desk status` shows its age.
5. **Prove it:** on a scratch keyring, import the key from its stored copy
   and restore the cloud copy into another folder:
   `py -3.12 -m quant_hub.restore <the .zip.gpg> --home D:/drill`. gpg asks
   for the passphrase. Until that works, there's no backup.
