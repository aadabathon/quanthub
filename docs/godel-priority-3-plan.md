# Godel's remaining commands: a company workbench, then the market — the plan

**Status: approved 2026-12-02 (D137), every decision as recommended. EM
(D138), S1 with CF (D139), S2 with DVD and SI (D140), and DES (D141) are
built: tranche A is done. Tranche B's S3 with MOST (D142) and HMAP (D143)
are built. World, EQS and SECF are designed (D175 to D177); SECF (D178),
World's board (D179) and EQS (D180 to D182) are built. G is designed
(D183).**
G is built too (D185). Each milestone needs the maintainer's go (**do not build
ahead**, AGENTS.md hard rule 5). The examples use MSFT and AAPL; SPY
stands for the market.

**Where this lives (D127).** Quant Hub rebuilds Godel Terminal's commands
from Godel's public documentation, one at a time. Priority 1 (the
regression and ratio tools, D120–D126) and priority 2 (Prices, Overlay,
Financials, D132–D136) are built. The original map marked 15 more
commands "later": each needed a new source, a terms check or real work.
This plan reads Godel's docs for all 15 (2026-12-02, in a browser, since
scripted fetches meet a bot check), checks the data each needs, and
proposes an order.

Contents:
1. What changed since the map
2. What Godel shows
3. The data, checked
4. The commands, one by one
5. The foundations they share
6. The order: two tranches
7. The decisions (approved)
8. Fit with the hard rules
9. A note for the crypto decision

## 1. What changed since the map

- **The SEC statements are built** (FA1, FA2). EM's history, DES's
  valuation ratios and EQS's fundamentals were all waiting on them.
- **Two free SEC APIs** cover what the map called "real work":
  - **submissions** gives a company's profile and its filing index;
  - **frames** gives one concept for every filer in one call.
- **Massive's free plans include more than daily bars:**
  - every US stock's day in one call (the daily market summary);
  - dividends;
  - FINRA's short interest;
  - end-of-day forex and crypto (a separate free plan).

So 14 of the 15 now have a free source. HDS still needs a second one
(section 4).

## 2. What Godel shows

**Company:**
- **DES (Description):**
  - market info (exchange, currency, float);
  - company stats (employees, insider and institutional ownership);
  - valuation ratios (P/S, P/B, EV/EBITDA, EV/R, enterprise value,
    trailing and forward P/E);
  - dividends (trailing, forward and 5-year yield, payout, the dates);
  - risk (β, short interest, short ratio).
- **EM (Earnings Matrix):** one metric as a matrix.
  - **The metrics:** sales, EBITDA, net income, EPS, total and current
    assets, current liabilities, equity, and the three cash flows.
  - **The values table:** quarters Q1–Q4 and the year are rows, fiscal
    years are columns.
  - **A growth table:** year over year or period over period, and a chart.
  - **Multiples:** P/E, P/B, P/S, P/CF, EV/EBITDA, EV/Sales, EV/CF,
    EV/FCF and the dividend yield, trailing and forward.
  - **Estimates** in a lighter color.
- **DVD (Dividend Yield):** the 12-month and indicated yield, 1- and
  3-year dividend growth, the payment frequency, a yield chart, and the
  history (declaration, ex, record and pay dates, amount, type).
- **SI (Short Interest):** FINRA's twice-monthly short interest, days to
  cover and average daily volume, charted over a year or more.
- **CF (Filings):** a company's SEC filings since inception, filtered by
  type, opening in Godel or on EDGAR. With no ticker, every company's
  recent filings.
- **HDS (Holders):** institutional owners from 13F filings: name, market
  value, shares, change and change %, as a table or a treemap.

**Market:**
- **MOST (Most Active):** the session's most active, gainers, losers and
  dollar volume.
  - **Columns:** last, change, volume, dollar volume, market cap.
  - **Filters:** a count, minimum and maximum cap, sector.
- **IMAP (Intraday Market Map):** the S&P 500 or the Dow as a sector
  wheel colored by the day's change, drilling into sub-industries, with
  top gainers and losers and a table.
- **HMAP (Market Heatmap):** an index or any watchlist as a
  market-cap-weighted treemap by sector, with a movers panel and a table.
- **WEI (World Equity Index):** major world indices, live.
- **GLCO (Global Commodity Futures):** commodity futures by group
  (energy, metals, meat, grains, softs), live.
- **FX (Forex Pairs):** a cross-rate matrix of 14 currencies, colored by
  the day's change, with a converter. The rates are direct, inverted or
  crossed through USD.

**Tools:**
- **G (Chart):** TradingView candles, intraday to daily, with indicators,
  drawings, log and % axes, and range presets (5d–5y).
- **EQS (Equity Screener):** filters on market cap, trailing and forward
  P/E, P/S, P/B, P/CF, venue, country, sector; export.
- **SECF (Securities Finder):** search every instrument and person by
  type, venue and country.

## 3. The data, checked (2026-12-02)

| Source | What it gives | Access |
|---|---|---|
| **SEC submissions** (`data.sec.gov/submissions/CIK….json`) | A company's SIC code and description, exchanges, tickers, fiscal-year end, addresses, former names, and its filing index (form, dates, document); MSFT's recent index holds 1,002 filings, with older ones in further files | free, the SEC's identity and 10 requests a second, as companyfacts |
| **SEC frames** (`data.sec.gov/api/xbrl/frames/…`) | One concept for every filer and period: 2,515 companies' 2024 `Revenues`, 4,556 share counts at mid-2025 | the same |
| **SEC 13F data sets** | Every institution's holdings, quarterly, as filed, keyed by CUSIP | free bulk files |
| **Massive, Stocks Basic** (the free plan Quant Hub uses) | The daily market summary (every US stock's day in one call); dividends (dates, amount, frequency, type); FINRA's short interest (twice a month, days to cover); all 2 years back | 5 calls a minute; Massive's terms as checked for daily bars |
| **Massive, Currencies Basic** | End-of-day forex and crypto, 2 years | a separate free plan: whether the existing key covers it is to be confirmed |
| **Massive, Indices Basic** | End-of-day values of a "limited" set of index tickers, 1 year or more | which indices isn't said |

**Still no free source:**
- forward estimates (EM's and EQS's forward fields, DES's forward P/E);
- employee counts, and insider and institutional percentages;
- live quotes for world indices and commodity futures, without
  Interactive Brokers' market-data subscriptions.

## 4. The commands, one by one

Each is end of day: the store and the desk are daily.

**Company (on the statements, plus two small sources):**
- **EM, "Earnings matrix":** FA1's statements as Godel lays them out.
  - **The grid:** quarters Q1–Q4 and the year as rows, fiscal years as
    columns.
  - **The metrics:** a dropdown over the catalog's lines. EBITDA is
    computed as operating income + D&A, and labelled.
  - **Growth:** a table, year over year or period over period, and a
    chart.
  - **Trailing multiples:** P/E, P/S, P/B, P/CF, EV/EBITDA, EV/Sales,
    EV/FCF and the dividend yield. They're built from the statements'
    trailing twelve months, the stored close, and the filing's shares
    outstanding (`dei:EntityCommonStockSharesOutstanding`, already
    fetched).
  - **No forward columns:** there's no free source for estimates.
  - **Size:** small. No new data.
- **CF, "Filings":** a company's filing index from SEC submissions.
  - **The table:** form, filing date, report date, description; filtered
    by form (10-K, 10-Q, 8-K, proxies, 13F, all); each opens on EDGAR in
    the browser.
  - **Not planned:** the market-wide feed of everyone's filings (EDGAR's
    own page does that).
  - **Size:** small, on foundation S1.
- **DVD, "Dividends":** Massive's dividends.
  - **The history:** declaration, ex, record and pay dates, amount,
    type.
  - **The figures:** trailing and indicated yield over the stored close,
    1- and 3-year growth, the frequency, and a yield chart.
  - **Beyond Massive's 2 years:** the SEC's dividends-per-share facts
    give a longer annual history.
  - **Size:** small, on foundation S2.
- **SI, "Short interest":** Massive's FINRA short interest.
  - **The figures:** shares short, days to cover and average daily
    volume, with the stored close on the same chart.
  - **Size:** small, on S2.
- **DES, "Description":** one page that gathers the rest.
  - **The profile** (S1): name, SIC sector, exchange, fiscal-year end,
    address, former names.
  - **Size:** shares outstanding and public float, from the cover page
    (`dei`).
  - **Valuation:** market cap, enterprise value, P/S, P/B, trailing P/E
    and EV/EBITDA (EM's arithmetic).
  - **Dividends:** the yield (DVD).
  - **Short interest:** as of the last report (SI).
  - **β:** against SPY, from the Regression service.
  - **Shortcuts** to FA, EM, DVD, SI, CF, Prices and the Regression page.
  - **What no free source gives** is named once on the page, not shown
    as empty rows.
  - **Size:** medium; it comes last in the tranche.

**Market (on foundation S3, the daily market summary):**
- **MOST, "Movers":** the latest stored session's most active, gainers,
  losers and dollar volume, as at Godel.
  - **Market cap** is the close times the shares outstanding: one SEC
    frames call covers every filer.
  - **The sector filter** uses the SIC division, from S1.
  - **Size:** small.
- **HMAP, "Heatmap":** a treemap of an index or a watchlist, with IMAP
  folded in (decision 2).
  - **Tiles:** sized by weight or market cap, grouped by sector, colored
    by the day's change.
  - **Panels:** a movers panel, and a table view.
  - **Constituents and weights** come from the index fund's N-PORT
    (SPY, DIA; stored, D62), and sectors from S1.
  - **Size:** medium. A squarified treemap is new chart code.
- **"World": WEI, GLCO and FX on one board** (decision 3).
  - **Indices:** country and regional ETFs.
  - **Commodities:** commodity ETFs, grouped as Godel groups futures.
  - **Both are stand-ins:** US-listed ETFs priced in dollars, end of
    day, from S3, and the board says so.
  - **FX:** Massive's end-of-day forex as the cross matrix with a
    converter (decision 5), crossing through USD as Godel does.
  - **Size:** medium.

**Tools:**
- **G, "Chart":** one stored security as candles, with volume, a log or %
  axis, range presets, and indicators.
  - **The indicators:** moving averages, Bollinger bands, RSI and MACD,
    each with its formula in the module's docstring.
  - **The candles** are a new item in `gui/charts.py`.
  - **Size:** medium. Daily only, as the store.
- **EQS, "Screener":** the SEC frames for every filer, with S3's closes.
  - **Filters:** market cap, trailing P/E, P/S, P/B, P/CF, revenue
    growth, and the SIC sector.
  - **Export:** CSV and JSON.
  - **No forward filters:** there's no free source for estimates.
  - **Size:** medium. A frame per concept and quarter, kept in the store.
- **SECF, "Find":** search every name Quant Hub knows.
  - **What it searches:** the SEC's company and fund ticker maps
    (stored), the stored price series, and the outside series' catalog.
  - **It opens** the result on the right page.
  - **Size:** small. It could grow Ctrl+K instead of being a page
    (decision 6).

**Later:**
- **HDS, "Holders":** the SEC's 13F data sets are free, but they're
  keyed by CUSIP. A ticker's CUSIP needs a mapping source whose terms
  aren't checked yet (OpenFIGI is the candidate). The files are large
  and quarterly.

## 5. The foundations they share

- **S1, SEC submissions in the store:** a provider call through the
  existing SEC client (its identity and throttle), and a table of
  profiles and filing indexes. It's a schema step, after a backup (D36).
  Refreshed on request, as companyfacts is.
- **S2, Massive's company data:** dividends and short interest, per
  ticker, on request, stored beside the bars. Massive's 5 calls a minute
  are shared with daily-bar syncs, so requests queue.
- **S3, the daily market summary in the store:** one call a trading day
  for every US stock (about 11,000 rows a day).
  - **Fetched** on request, or by the daily routine.
  - **Backfill:** two years is about 500 calls, about two hours at
    Massive's free rate, as a background job (decision 4).

## 6. The order: two tranches

**Tranche A, the company workbench** (on FA's data):
1. **EM** (no new data). **Built (D138).**
2. **S1 + CF.** **Built (D139).**
3. **S2 + DVD + SI.** **Built (D140).**
4. **DES**, which gathers them. **Built (D141).**

**Tranche B, the market:**
5. **S3 + MOST.** **Built (D142).**
6. **HMAP** (with IMAP). **Built (D143).**
7. **World** (WEI, GLCO, FX). Designed and approved (D177,
   [the design](godel-world-design.md)). **The board is built (D179);** FX
   is next.
8. **G.** Designed (D183, [the design](godel-chart-design.md)). **Built
   (D185).**
9. **EQS.** Designed and approved (D175,
   [the design](godel-eqs-design.md)). **Built (D180 to D182).**
10. **SECF.** Designed (D176, [the design](godel-secf-design.md)).
    **Built (D178).**

Each is one PR here with its own decision, and each is planned in full
(its design reviewed, any math derived first) when it's next.

**Why this order:**
- **Tranche A first:** it builds on what was just built, and on the data
  a shareholder reads first.
- **Inside it:** EM needs nothing new, and DES needs the other three.
- **Tranche B needs S3,** the store's largest addition yet.
- **Inside it:** G, EQS and SECF need nothing from each other, so their
  order can follow whatever's most wanted.

## 7. The decisions (approved 2026-12-02)

1. **The two tranches, company first.**
   - **Approved:** tranche A, then B, in the order above.
   - **The alternative:** the market first (MOST, HMAP, World), for the
     day's overview.
2. **IMAP.**
   - **Approved:** folded into HMAP as one heatmap page. A treemap
     grouped by sector shows the sector wheel's information, and more.
   - **The alternative:** a separate sector-wheel page.
3. **WEI and GLCO.**
   - **Approved:** one "World" board on US-listed ETFs as stand-ins,
     with FX, labelled as such.
   - **The alternative:** wait for the indices and futures themselves,
     through IBKR market-data subscriptions.
4. **The daily market summary.**
   - **Approved:** store every session from now on, and backfill two
     years on request (about 500 calls, about two hours, a few hundred MB
     in the store), as the option chains are kept (data is kept).
   - **The alternative:** fetch only the latest two sessions, store
     nothing.
5. **The FX source.**
   - **Approved:** Massive's free Currencies plan, end of day, once
     it's confirmed the key covers it.
   - **The alternative:** FRED's H.10 rates, when the FRED key arrives
     (noon New York buying rates, fewer pairs).
6. **SECF.**
   - **Approved:** grow Ctrl+K, so typing a ticker or a name offers
     every page for it.
   - **The alternative:** a separate "Find" page, as Godel has.
7. **HDS.**
   - **Approved:** later, once a CUSIP mapping source's terms are
     checked.
   - **The alternative:** match 13F issuer names to the SEC's company
     names, which is error-prone.

## 8. Fit with the hard rules

- **No orders, read-only.** Every source here is read. The SEC and
  Massive are reached only on request or by the daily routine.
- **No new dependency.** Everything uses the standard library, pandas,
  numpy and pyqtgraph.
- **Layering:** providers fetch, `data/` holds the pure parts (EM's
  matrix, the indicators, the treemap's layout, the screen's arithmetic),
  services gather, pages show.
- **Quant modules:** the indicators and the treemap's layout get their
  definitions in their docstrings, with tests.
- **Privacy:** nothing here reads or shows a person's holdings. HMAP's
  watchlist mode reads the Markets watchlist as it is.

## 9. A note for the crypto decision

Crypto daily bars (C0, C1 in the original map) wait on choosing a source.
Massive's free Currencies plan carries end-of-day crypto, under the same
Massive terms Quant Hub already follows for daily bars. It wasn't among
the candidates checked then, because the Stocks key returned 404 for
crypto. It belongs on that list when the crypto section is next. Nothing
here builds it.

**Since then (2026-12-24, D188):** the sources' terms are compared and
crypto is designed, in [crypto-bars-design.md](crypto-bars-design.md).
Massive's free Currencies plan is the source.
