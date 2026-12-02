# Godel's next four commands: Prices, Overlay, Financials — the plan

**Status: approved 2026-12-01 (D132), every decision as recommended.
All four are built: P1, the Prices page (D133); M1, the Overlay page
(D134); FA1, the statements' data (D135); and FA2, the Financials page
(D136).**
Planning only: no code has changed. Each milestone needs the maintainer's
go (**do not build ahead**, AGENTS.md hard rule 5). The examples use MSFT
and AAPL; SPY stands for the market.

**Where this lives (D127).** Quant Hub is rebuilding the commands of Godel
Terminal (a browser-based market terminal) one at a time, from Godel's
public documentation. The regression and ratio tools are built: the
Regression page (D120, D124) and the Ratio page with its spread and
cointegration card (D125, D126). This plan covers the next four commands,
HP, HCP, HMS and FA, all of them on data Quant Hub already stores or
fetches. Everything here is general, so it's written for anyone, and each
milestone is one PR here with its own decision.

Contents:
1. What Godel shows
2. HP and HCP: one page, "Prices"
3. HMS: "Overlay"
4. FA: "Financials", as two milestones
5. The order
6. The decisions (approved)
7. Fit with the hard rules

## 1. What Godel shows

Godel's docs for each command were read on 2026-12-01 (in a browser; a
scripted fetch meets a bot check). Nothing was taken from Godel's app or
its data API.

- **HCP:** a daily table, one row per trading day.
  - **Columns:** change and change % against the prior close (green or
    red), open, high, low, close, and volume (K, M, B).
  - **Range:** presets of 1W to 1Y, or a custom range, 100 rows a page.
- **HP:** the OHLCV table, daily or intraday. Intraday (1H, 1M) needs a
  paid entitlement.
  - **A summary bar:** rows, the period's high and low, the change from
    the first to the last close, and the mean close.
  - **The high and low rows are colored,** and a closed weekday shows as a
    grayed row so the calendar reads continuously.
  - **Export** to Excel or JSON.
- **HMS:** several securities on one chart, over 1M, 3M, 6M, YTD, 1Y, 5Y
  or All. A metric toggle switches between Change % and $ Value.
- **FA:** the income statement, balance sheet and cash flow, quarterly or
  yearly, exported to Excel or JSON.

## 2. HP and HCP: one page, "Prices"

HCP's columns contain HP's, so one table serves both. Ctrl+K finds the
page as HP and HCP (decision 1).
- **Rows:** one per NYSE trading day in the window, read from the store
  (`WorkstationService.history`). The page says "stored daily closes · not
  live".
- **Columns:** date, open, high, low, close, volume, change and change %.
  The period's high and low are colored, as at Godel.
- **The calendar:**
  - **An NYSE holiday** (`data/trading_calendar.py`) shows as a gray row
    with its name, so the calendar reads continuously.
  - **A trading day with no stored bar** shows as "missing". Godel doesn't
    tell the two apart; here a gap in the store is visible.
- **Splits:** on Traded prices, a split day's change % is the split, not a
  move. D57's split-gap flags name that row.
  - The page opens on Traded, since a level table wants the quoted prices
    (D38), with Adjusted one click away.
- **The summary bar:** rows, the high and low with their dates, the change
  from the first to the last close, and the mean close.
- **The window:** 1W, 1M, 3M, 6M, YTD, 1Y, 5Y, All, or two dates.
- **Export:** CSV and JSON of the rows shown (stdlib `csv` and `json`).
  Excel opens the CSV. A true Excel file would need a new dependency
  (decision 5).
- **No paging:** the table scrolls. Five years is about 1,260 rows; if
  the plain table widget turns out slow, the build switches to a
  model/view table.
- **Not planned: intraday.** The store keeps daily bars, and the desk is
  daily. IBKR's intraday bars would be a new kind of data.

**The math is arithmetic,** stated in the module's docstring:
change = C_t − C_prev and change % = C_t / C_prev − 1. C_prev is the
previous *stored* close, so after a missing day the change spans the gap,
and the row says so.

**As built (D133):** the summary's change runs from the close *before* the
window to the last close, so "1M" is the month's move and the rows'
changes add up to it. The plain table widget was fast enough once its
refill was fixed, so no model/view table.

## 3. HMS: "Overlay"

- **Up to eight stored series:** bars, or outside series that are levels
  (an index, Shiller's price). Yields aren't offered: their change isn't a
  percentage.
- **The timeframe:** 1M, 3M, 6M, YTD, 1Y, 5Y or All.
- **The metric:**
  - **Change %:** each series rebased.
  - **Value:** the prices themselves, on a log scale by default. Tickers
    differ by orders of magnitude, and the Ratio page's log panel (D125)
    handles that.
- **The calendar:** each series keeps its own dates, and nothing is
  filled. The chart's dates are the union of them all, so a series absent
  on a date draws a gap. A crypto series sits beside a stock honestly.
- **The baseline (decision 2):** Change % starts every series at 0 on the
  window's first common date, the first date every series has, so the
  lines are comparable from one point. A series that starts after the
  window's first date is listed with its own start.
- **Total return or price (decision 3):**
  - **Change %** uses Adjusted closes: the total return, with dividends
    in, which is what an investor earned. Return math uses Adjusted prices
    (D38).
  - **Value** uses Traded closes: the prices as quoted.
  - Godel doesn't say which it shows.
- **The readout and the table under the chart:** each series' change and
  value at the hovered date. Over the window, each series' change, its
  annualized volatility and its maximum drawdown, all from `data/stats.py`.

**As built (D134):**
- The base date is the last date every series has on or before the
  window's start, so "1M" is the month's move, as on the Prices page.
  When it's more than a week before the start (a monthly series has one
  date a month), the chart says why.
- Each line is drawn through its own dates instead of breaking at dates
  it lacks. A monthly series among daily ones would otherwise draw
  nothing. No value is filled, and the readout shows "—" where a series
  has none.

## 4. FA: "Financials", as two milestones

**What's stored today:**
- **The provider:** the SEC provider (`providers/sec_edgar.py`) fetches
  each filer's companyfacts, every XBRL fact filed. It keeps the facts of
  about 20 concepts the DCF reads, from every form, 10-Qs included.
- **The mapping:** `history_from_facts` maps them to fiscal years, from
  10-K, 20-F and 40-F filings only (D47).
- **What FA needs:** about 45 lines, and quarters.

**FA1, the statements' data** (one PR). Its derivation goes into the
docstring first, for review.
- **A statement catalog** (`data/`): each line has its statement, its
  label, its sign, and a priority list of us-gaap concepts. The DCF's rule
  applies: the first concept with a fact for the period wins, so a tag
  that changes between years is followed.
  - **Income statement (about 15 lines):** revenue, cost of revenue,
    gross profit, R&D, SG&A, operating income, interest expense, pretax
    income, tax, net income, basic and diluted EPS, and basic and diluted
    weighted shares.
  - **Balance sheet (about 16):** cash, short-term investments,
    receivables, inventory, current assets, net PP&E, goodwill,
    intangibles, total assets, payables, current debt, current
    liabilities, long-term debt, total liabilities, equity, and
    liabilities plus equity.
  - **Cash flow (about 12):** operating cash flow, D&A, stock
    compensation, capex, acquisitions, investing cash flow, dividends
    paid, buybacks, debt issued, debt repaid, and financing cash flow.
  - **Free cash flow:** computed as operating cash flow less capex, and
    labelled as computed.
- **The store keeps more concepts.** The provider's wanted set grows to
  the catalog. The table is unchanged (schema v4), so a refetch fills it.
- **Quarters, derived (the math):**
  - **Classing a period:** a flow is classed by its length: about 91 days
    is a quarter, 182 a half, 273 nine months, and 365 a year, within the
    provider's tolerances.
  - **What each filing reports:**
    - 10-Q income statements report the quarter itself.
    - 10-Q cash-flow statements report year-to-date only (6 and 9
      months).
    - The 10-K reports the year, and no filing reports Q4 alone.
  - **The derivations:** Q2 = H1 − Q1 and Q3 = 9M − H1 when only the
    year-to-date figures are filed, and Q4 = FY − 9M always. Each derived
    cell says it's derived, and from what.
  - **The pieces must share a fiscal year's start date.** Otherwise the
    cell is missing, with the reason (the loud-failure contract of
    `data/fundamentals.py`).
  - **Per-share lines don't subtract.** Q4 EPS isn't the year's EPS less
    the nine months', because share counts change. It's missing for a
    derived quarter, with that reason.
  - **Balance-sheet lines** are instants at each quarter end. Nothing is
    derived.
  - **Restatements:** the latest-filed fact for each period wins, as now.
  - **A check:** where a filer reports both the quarter and the
    year-to-date, the derived quarter must equal the reported one. A test
    plants both.
  - **Trailing twelve months:** the last four quarters' sum, for flows.
- **Tests,** on recorded synthetic companyfacts, never stored data:
  - the catalog's priority;
  - Q4's derivation, and cash flows filed year-to-date only;
  - mismatched start dates refused, and derived EPS missing;
  - a restatement;
  - a 20-F filer, annual only;
  - a filer with none of a line.
- **To verify at FA1:** that real 10-Q cash-flow facts are year-to-date
  only, on a recorded companyfacts sample. It couldn't be checked against
  stored filings while planning.

**As built (FA1, D135):**
- **Not always year-to-date only.** AAPL's 10-Q cash flows are, but
  MSFT's report the quarter too. So a reported quarter is used where it
  exists, and derived only where it doesn't.
- **Restatements needed a rule of their own:** pieces must have been
  restated together, or the cell is missing (`data/statements.py`,
  section 4).
- **126 real SEC facts are under test.**
- **The catalog has 14, 16 and 12 lines** (the plan said about 15, 16
  and 12).

**FA2, the page** (one PR): "Financials" (Ctrl+K: FA).
- **The company:** by ticker or CIK, through the stored SEC ticker map.
  - "Fetch from SEC" fetches companyfacts on request, as the Valuation
    page does, with the provider's identity setting and its ten requests
    a second.
  - Otherwise the page reads the store.
- **Three tabs:** the income statement, balance sheet and cash flow, each
  quarterly (the last 12) or yearly (the last 10). Lines are rows and
  periods are columns, latest first.
- **Each cell's provenance on hover:** the concept, form, filing date and
  accession. A derived cell shows its parts, and a missing cell its
  reason.
- **A few ratios beside the statements,** labelled as computed: gross,
  operating and net margin, and year-over-year growth.
- **Export:** CSV and JSON of the statement shown. The JSON includes the
  provenance.
- **Not planned:**
  - a non-US filer's quarters (20-F filers file annually);
  - ETFs, which have no statements;
  - estimates (Godel's ERN has no free source).

## 5. The order

1. **P1, the Prices page** (HP and HCP): the smallest, on bars already
   stored. **Built (D133).**
2. **M1, the Overlay page** (HMS). **Built (D134).**
3. **FA1, the statements' data,** its derivation reviewed first.
   **Built (D135).**
4. **FA2, the Financials page.** **Built (D136).**

Each is one PR here, with the maintainer's go (decision 4). The FRED
regressors still wait on a FRED key, and crypto daily bars on a crypto
source being chosen; either can go first when its blocker clears.

## 6. The decisions (approved 2026-12-01)

Each was approved as recommended.

1. **HP and HCP as one page.**
   - **Approved:** one page, "Prices", which Ctrl+K finds by both names.
   - **The alternative:** two pages, as Godel has them.
2. **HMS's baseline.**
   - **Approved:** every series from the window's first common date.
   - **The alternative:** each series from its own first date.
3. **HMS's prices.**
   - **Approved:** Change % on Adjusted closes (total return), and Value
     on Traded.
   - **The alternative:** Traded prices (price return) for both, as
     quoted.
4. **The order.**
   - **Approved:** P1, M1, FA1, FA2.
   - **The alternative:** FA first, the largest and most useful for
     valuation.
5. **Exports.**
   - **Approved:** CSV and JSON, with no new dependency.
   - **The alternative:** true Excel files, through `openpyxl`, a new
     dependency (AGENTS.md).

## 7. Fit with the hard rules

- **No orders, read-only.** The pages read the store, and touch the
  network only on an explicit fetch (the SEC, as today).
- **No new dependency** (decision 5).
- **Layering:** the catalog and the derivation sit in `data/` and the SEC
  provider's mapping, then the services, then the pages.
- **Quant modules:** FA1's derivation goes into its docstring first. The
  others add no math beyond arithmetic, and their docstrings state the
  definitions.
- **Nothing about one person:** the examples are MSFT and AAPL.
