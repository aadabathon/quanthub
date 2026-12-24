# Godel, priority 4: a company's events, its insiders and holders, the news, and the rates — the plan

**Status: approved 2026-12-02 (D144), every decision as recommended. F1,
the rates, is built (D145); S4a and S4b, the insiders, are built (D146,
D147); EVT, the events, is built (D148); S5 + N, the news, is built (D149);
ER, the earnings, is built (D164, D165, D167); HDS, the holders, is
designed and approved (D170), and built (D172, D174); X,
Massive's extras, is built (D171, D173).**
Planning only: no code has changed. Each milestone needs the maintainer's
go (**do not build ahead**, AGENTS.md hard rule 5). The examples use MSFT
and AAPL; SPY stands for the market.

**Where this lives (D127).** Quant Hub rebuilds Godel Terminal's commands
from Godel's public documentation, one at a time. Priorities 1 to 3 are
built or planned (D120–D143). The original map marked about twenty
commands as having no free source, or as live only. This plan rereads
Godel's docs for those commands (2026-12-02, in a browser, since scripted
fetches meet a bot check). It checks what the free sources now give, and
proposes a fourth set. Nothing was taken from Godel's app or its data API.

Contents:
1. What changed since D137
2. What Godel shows
3. The data, checked
4. The commands, one by one
5. The foundations they share
6. The order
7. The decisions (approved)
8. What stays out
9. Fit with the hard rules

## 1. What changed since D137

- **The store grew** (D138–D143). It now holds:
  - every filer's filing index, on request (S1), with each 8-K's items
    and each filing's acceptance time;
  - dividends and short interest (S2);
  - every US stock's day (S3);
  - a CUSIP-to-ticker map (D143).
- **Massive's free plan grew.** Its docs, read while signed in to a free
  key, list as included:
  - news;
  - IPOs;
  - daily short volume, float and related tickers;
  - the Federal Reserve's economy data.
  
  They also list a set of SEC-derived endpoints marked "early-access
  beta" (section 3).
- **So five blockers are gone:**
  - **N, news:** Massive's news.
  - **IPO:** Massive's IPOs, plus S3's days for how each traded.
  - **EVT, company events:** still "coming soon" at Godel. It's
    buildable from what S1 and S2 store, plus the insider filings.
  - **ERN's history half:** S1's results dates and the stored bars
    (estimates still have no free source).
  - **HDS, holders:** D143's CUSIP map was the missing piece.
- **And the FRED regressors** (from the original map) no longer wait on a
  FRED key: Massive's economy data carries the same series.

## 2. What Godel shows

Read 2026-12-02. Godel's docs still list 48 commands. TRAN is renamed
"Earnings Hub" and EVT is still "coming soon".

- **EVT (Company Events):** "a consolidated real-time feed of company
  events: filings, trades, and news in one timeline". Not yet available
  at Godel.
- **N (News):** real-time and historical news.
  - **Per-window filters:** a search query, a ticker or watchlist, "before
    a date".
  - **Account-wide filters:** sources, categories, languages, up to 20
    include and 20 exclude keywords, and a class-action filter.
  - **Columns:** headline, date, time, ticker, source.
  - **Extras:** a reader pane, breaking-news banners, and text-to-speech.
- **ERN (Earnings Estimates):**
  - **Estimates:** for each period, the number of analysts, the low, high
    and average EPS estimate, the forward P/E and EPS growth.
  - **History:** each report's filing date, estimate, actual, and the beat
    or miss in dollars and percent.
- **HDS (Holders):** institutional owners from 13F filings: name, market
  value, shares, change and change %, as a table or a treemap.
- **IPO (Initial Public Offerings):**
  - **Columns:** ticker, date, status, exchange, offer size, price,
    shares, the first day's open, close and volume, and the change after
    a day, a week and a month.
  - **Rows:** upcoming ones are tinted, and a row opens the S-1.
- **TRAN (Earnings Hub):** full-text earnings-call transcripts, taken
  from N's news feed.
- **ANR (Analyst Ratings):** firm, analyst, rating, price target, date.
- **HALT (Market Halts):** today's halts from the Nasdaq Trader feed,
  live.

## 3. The data, checked (2026-12-02)

**Massive, free ("Stocks Basic", 5 calls a minute):**

| What | Gives | History, refresh |
|---|---|---|
| **Economy** (`/fed/v1/…`, "included in all plans", not beta) | **Treasury yields:** 1, 3 and 6 months; 1, 2, 3, 5, 7, 10, 20 and 30 years<br>**Inflation expectations:** 5- and 10-year breakevens, the 5-year rate 5 years forward, the Cleveland Fed's model<br>**Inflation:** CPI, core CPI, PCE, core PCE<br>**Labor:** unemployment, participation, hourly earnings, job openings<br>**Funding:** effective fed funds and the target range, IORB, SOFR, OBFR, the Fed's repo and reverse repo, 90-day commercial paper | **All history:** yields from 1962-01-02, expectations from 1982, CPI from 1947, labor from 1948, funding from 1954<br>**Updated:** daily |
| **News** (`/v2/reference/news`) | **Article:** headline, publisher, time, tickers, URL, description, keywords<br>**Per ticker:** a sentiment label with its reasoning | 2 years (records from 2016-06-22), updated hourly, 1,000 a page |
| **IPOs** (`/vX/reference/ipos`) | **Status:** rumor, pending, new, history, postponed, withdrawn, direct listing<br>**The offer:** price range, final price, shares, size<br>**IDs:** listing date, CUSIP, ISIN | 2 years (records from 2008-12-11), daily |
| **Short volume** (`/stocks/v1/short-volume`) | FINRA's daily off-exchange short-sale volume, by venue, and its ratio to all volume | 2 years (records from 2024-02-06), daily |
| **Float, related tickers, ticker events** | **Float:** a float figure<br>**Related tickers:** "identified through … news coverage and returns"<br>**Ticker events:** ticker changes | included |
| **Beta, SEC-derived** | **Form 3 and 4**<br>**Daily insider activity:** per issuer, split into 10b5-1 and other<br>**13F holdings:** filtered by the filer, not by the holding<br>**8-K events:** in a three-tier taxonomy<br>**10-K sections and risk factors** | Marked "free to use during the early-access beta period … may change or move to different plans later" |
| **Not free** | financials and ratios (a paid add-on), snapshots, trades, quotes | — |

Minute bars are also on the free plan (2 years). They're noted for later,
since the desk is daily (section 8).

**Massive's terms, reread:**
- **The Individuals terms** were updated 2026-11-24. They allow personal,
  non-commercial use, including building "your own personal applications
  and analyses". They defer to the Market Data terms for the data itself.
- **The Market Data terms** (2026-11-03) are unchanged since Quant Hub
  first stored Massive's bars.
  - **5(c):** no sharing or redistribution. But "a tool or service that
    processes Information only on your behalf … is not anyone else".
  - **5(g):** no training, fine-tuning or distilling an AI or ML model,
    and no letting an AI tool use the data "for its own purposes". "Any
    otherwise permitted use of Information with AI tools remains subject
    to applicable source-specific licensing".
  - **4.5:** other sources may carry their own supplements. None is
    presented for news on the free plan.

**The SEC (free, its identity and 10 requests a second, as S1):**
- **The filing index** S1 already stores:
  - **MSFT's newest file** holds 1,002 filings, 2020-09-11 to 2026-12-01.
  - **The forms:** 730 Form 4s, 60 8-Ks, 46 Form 144s, 41 PX14A6Gs,
    19 10-Qs, 10 Form 3s, 8 SC 13G/As, 7 DEF 14As and 6 10-Ks.
  - **The results 8-Ks** (items 2.02 and 9.01) were filed 2026-01-28,
    04-29, 07-29 and 10-28. An officer change (5.02) was filed 11-05.
- **A Form 4's XML** sits beside its styled copy (`xslF345X06/form4.xml`
  is the index's document; `form4.xml` is the raw one). Schema X0609
  gives:
  - **the insider:** the reporting owner, and their relationship
    (director, officer and title, 10% owner);
  - **each transaction:** date, code, shares, price, acquired or disposed,
    shares owned after;
  - **the 10b5-1 box** (`aff10b5One`).
- **Insider Transactions Data Sets:** Forms 3, 4 and 5 as filed, in
  flat tables, quarterly, from 2006 Q1 to 2026 Q3. A quarter is
  7.9–13.2 MB zipped (2025 Q4 7.92 MB, 2026 Q1 13.23 MB).
- **Form 13F Data Sets:** quarterly by filing window, July 2013 to August
  2026. A window is 82–96 MB zipped (June–August 2026: 96.05 MB).

**Already stored:**
- **S1:** the filing index.
- **S2:** dividends and short interest.
- **S3:** every stock's day.
- **D143:** CUSIP to ticker, through OpenFIGI.
- **D63:** the daily option-chain snapshots, from Interactive Brokers.

## 4. The commands, one by one

Each is end of day: the store and the desk are daily.

**F1, "Rates": the FRED regressors, from Massive's economy data.**
- **What's stored:** the Treasury curve, breakevens and the 5y5y,
  CPI and PCE, the labor series and the funding rates. They're outside
  series, as French's, Shiller's and FRED's are, so the Regression page
  lists them with the rest.
- **The 10-year real yield** is the nominal yield less the breakeven,
  since FRED defines its breakeven (T10YIE) as that difference. It's
  stored as a derived series and labelled. F1 checks the identity
  against FRED's own pages in a browser first.
- **Units:** percent, as published. Monthly series (CPI, PCE, labor) are
  marked monthly, as Shiller's are.
- **Each series names its FRED counterpart** for its citation:
  - Massive's funding fields name their FRED ids (DFF, IORB…);
  - its yield fields carry FRED's titles ("Market Yield on U.S. Treasury
    Securities at 10-Year Constant Maturity…").
- **Refreshed:** on request, and by the daily run when a day old (as
  FRED's are).
- **Still FRED's:** the VIX and the broad dollar index. The 3-month bill
  is in Massive's curve.
- **Size:** small. No schema step: the outside-series tables hold them.
- **As built (D145):** checking the replies changed three things.
  - **The breakevens are monthly averages,** so the real yields are
    derived monthly. The daily ones come with FRED's key: FRED's catalog
    gained T10YIE, T5YIE, DFII10, DFII5 and DTWEXBGS.
  - **The refresh is on request only:** FRED's series aren't refreshed by
    the daily run either.
  - **Each series carries its own timing:** the curve closes at 15:30 New
    York, and the funding rates are averages of the day's trades.

**S4 + INS, "Insiders":**
- **The data:** each Form 3 and 4 in a company's stored index (S1),
  fetched once as XML and parsed.
  - **The fields:** the insider and their role; each transaction's date,
    code (in words: P open-market purchase, S open-market sale, A grant,
    M option exercise, F tax withholding, G gift…), shares, price, value
    and shares after; the 10b5-1 box.
  - **The first fetch:** the 730 Form 4s in MSFT's newest index file
    alone take about 75 seconds at the SEC's 10 a second (its older files
    hold more). Then only new filings are fetched.
- **History for every issuer** comes from the SEC's quarterly data sets,
  on request (decision 4).
- **The page** (Ctrl+K INS, a name of our own: Godel has no insider
  command):
  - **The table:** each transaction. Open-market purchases and sales only
    by default, since grants, exercises and tax withholding aren't
    decisions to trade.
  - **Monthly net buying in dollars**, under the stored price.
  - **Totals over 3, 6 and 12 months:** buyers, sellers, net dollars, and
    the share of sales made under 10b5-1 plans (the form has had that box
    since 2023, so older sales show as unmarked).
  - **Form 144s** (notices of a proposed sale) as index rows.
- **DES gets a card:** six months of open-market buying and selling.
- **Size:** medium; a schema step.
- **As built: split in two** (D146; the review points are in
  `data/insiders.py`).
  - **S4a, built:** each company's filings from their XML, two years back
    on the first fetch, plus the page and DES's card. Amendments replace
    their originals. A sale is "planned" by the box or the filing's words,
    else "unknown" before the box.
  - **S4b, built (D147):** the quarterly files for every issuer, three
    years or back to 2006, with a view across companies on INS.
    - **The box:** the 2026 files carry the 10b5-1 box (the PDF readme
      omits it). 2015's don't, so the words decide there.
    - **Dollars:** need a guard against prices typed as totals.

**EVT, "Events": one dated timeline per company, or across a list.**
- **The rows:**
  - **Filings (S1):** each 8-K's items in words (results 2.02,
    agreements 1.01, completed deals 2.01, terminations 1.02, officers
    and directors 5.02, votes 5.07…); 10-Ks, 10-Qs and proxies;
    Schedules 13D and 13G (holders of 5% or more); Form 144s.
  - **Insiders (S4):** open-market trades.
  - **Corporate actions:** dividends' declared, ex, record and pay dates
    (S2); splits (S3).
  - **Short interest (S2):** each report.
  - **News (S5, once built):** a toggle.
- **Results days** are the 2.02 8-Ks. The acceptance time says whether
  the market saw them before the open, during the session or after the
  close.
- **Ahead:**
  - dividends already declared;
  - the next results date, estimated as last year's same quarter plus 52
    weeks (the same weekday). It's labelled "estimated" and dropped when
    the 8-K arrives (decision 6). The rule's error is measured on S1's
    history at EVT.
- **The scope:** one company, or a list (the Markets watchlist or any
  list). The default window is 90 days back and 30 ahead, filtered by
  category.
- **A read command** gives the same rows as text or JSON, for scripts and
  agents. Where it lives is EVT's design.
- **Size:** medium. No new data beyond S4.
- **Built (D148):** `python -m quant_hub.timeline` is the read command.
  Prospectuses are one row a company a day: JPMorgan files thousands a
  quarter.

**S5 + N, "News":**
- **The data:** Massive's news per ticker, stored:
  - **each article:** headline, publisher, time, tickers, URL,
    description, keywords;
  - **Massive's sentiment label:** shown as Massive's, not as a voice.
- **The page** (Ctrl+K N, with Godel's aliases CN and NH):
  - **Filters:** a ticker or a watchlist, a text search over the stored
    articles, publishers included or excluded, "before a date".
  - **A row** opens the article in the browser.
- **Not built:** a live feed, banners, text-to-speech, a curated source
  list.
- **Refreshed:** on request and by the daily run, for listed names. It
  costs one call a name, shared with Massive's other calls.
- **A read command:** as EVT's.
- **Terms:** personal use. Articles never go into commits, docs or test
  fixtures (synthetic ones stand in). An agent may read them on the
  user's behalf under 5(c) and 5(g) as quoted above.
- **Size:** small to medium; a schema step.
- **Built (D149):** schema v21, the News page, `python -m quant_hub.news`,
  the daily run's step and EVT's News category. "About it" is Massive
  listing the ticker first. The free plan's news is commentary and press
  releases, not a wire.

**ER, "Earnings": ERN without estimates.**
- **No estimates, so no beat or miss:** there's no free consensus source.
- **Each results release** (a 2.02 8-K) gets a row:
  - the quarter's revenue and diluted EPS from FA1's statements, and
    their change from a year before;
  - the stock's reaction, and its move against SPY. The reaction runs
    from the last close before the release to the first close after. The
    acceptance time picks the session: before the open, that day; after
    the close, the next.
- **The history of reactions:** a dot plot, the mean absolute move, and
  the largest.
- **The priced move:**
  - **The source:** a stored chain taken before the next release, with
    two expiries after it.
  - **The method:** the release's own variance, from the term structure
    (Dubinsky, Johannes, Kaeck and Seeger, 2019, *Review of Financial
    Studies*).
  - **The check:** the first expiry's straddle, an upper bound.
  - **Shown as:** "priced ±x%; past releases moved ±y% on average".
  - **Without a stored chain:** the history only.
- **The derivation is reviewed first** (decision 8). The paper enters the
  canon with its DOI checked.
- **Size:** medium.
- **Designed and approved (D164):**
  [godel-er-design.md](godel-er-design.md), the derivation, the data,
  the page and the tests. **ERa built (D165):** the priced move and the
  reactions. **ERb built (D167):** the page, the command and the
  collection.

**S6 + HDS, "Holders":** designed in full in
[godel-holders-design.md](godel-holders-design.md), approved as D170.
**HDSa built (D172):** the data, the rules, the store and the service.
**HDSb built (D174):** the page, Description's button, the command and the
guide.
- **The data:** the SEC's 13F data sets, joined to tickers through
  D143's CUSIP map.
- **The page** (Ctrl+K HDS):
  - **The latest quarter's holders:** shares, value, the share of shares
    outstanding (cover-page shares, as DES), and the change from the
    quarter before (new, added, trimmed, sold out);
  - **Over the quarters:** the number of holders and the institutional
    share;
  - **Views:** a table, or HMAP's treemap.
- **Caveats, named on the page:**
  - only managers with $100M or more in 13(f) securities file;
  - shares under shared discretion can be counted twice;
  - put and call rows are kept apart;
  - filings come up to 45 days after the quarter.
- **Storage:** decision 7.
- **Size:** medium to large.

**X, Massive's extras (one PR):** designed in full in
[godel-x-design.md](godel-x-design.md), approved as D171, built as D173.
- **SI gets the daily short volume** beside the twice-monthly short
  interest. It's labelled: short volume counts short-sale trades,
  market makers' included, not positions.
- **DES gets Massive's float** beside the filed public float (its
  definition checked at X), and Massive's related tickers as peers.
  Each peer opens the Ratio or Overlay page.
- **IPO** (Ctrl+K IPO):
  - **The rows:** Massive's IPOs, upcoming and two years back;
  - **How each traded:** the first day's, week's and month's change,
    from S3's stored days;
  - **A row** opens the filer's prospectus on EDGAR.
- **Size:** small. It needs nothing else here, so it can go anywhere in
  the order.

## 5. The foundations they share

- **S4, the insiders' filings:** a table of transactions and one of
  insiders, from the Form XMLs and the data sets.
- **S5, news:** a table of articles and one linking them to tickers.
- **S6, 13F holdings:** filings and holdings (decision 7).
- **Each is a schema step, after a backup** (D36). F1 needs none.
- **Rate limits are shared:**
  - **Massive:** the one `MassiveClient` (D140) spaces every call to stay
    under 5 a minute.
  - **The SEC:** goes through `SecClient`'s identity and throttle.
- **Refresh:** on request, or by the daily run for listed names. Never at
  launch.

## 6. The order

**Priority 4:**
1. **F1**, the rates. Small, and it fills the Regression page's gap.
   **Built (D145).**
2. **S4 + INS**, the insiders. **S4a built (D146); S4b built (D147).**
3. **EVT**, which needs S4's rows. **Built (D148).**
4. **S5 + N**, the news. **Built (D149).**
5. **ER**, the earnings, its derivation reviewed first.
6. **S6 + HDS**, the holders.
7. **X**, Massive's extras (it can go anywhere).

**Then the rest of tranche B (D137):** World, EQS, SECF, then G (decision
1).

Each is one PR here with its own decision, and each is planned in full
(its design reviewed, any math derived first) when it's next.

**Why this order:**
- **F1 first:** the smallest, and its blocker is gone.
- **Insiders before EVT:** EVT's trade rows need them.
- **News after EVT:** EVT is the dated record. News adds context, and
  joins EVT as a toggle.
- **ER after both:** it reuses EVT's results days.
- **HDS late:** it's the biggest data, and holders change quarterly.
- **G last of all:** charting tools elsewhere already do candles and
  drawings well, and the store's bars are daily.

## 7. The decisions (approved 2026-12-02)

1. **The order.**
   - **Approved:** priority 4 before the rest of tranche B, in section
     6's order, with G last.
   - **The alternative:** finish tranche B first (World, G, EQS, SECF), as
     D137 ordered it.
2. **F1's source.**
   - **Approved:** Massive's economy data, now, with no new key. FRED's
     key stays the way to the VIX and the broad dollar.
   - **The alternative:** wait for the FRED key and take FRED's own series.
3. **The source of record for filings data.**
   - **Approved:** the SEC (free, permanent). Massive's beta filings
     endpoints aren't used.
   - **The alternative:** Massive's insider activity and 8-K categories,
     faster to build but free only during their beta.
4. **Insider history.**
   - **Approved:** current filings per company from the Form 4 XMLs.
     On request, every issuer's open-market purchases and sales from the
     SEC's quarterly data sets (2006 on). That makes market-wide insider
     buying testable later, as a voice.
   - **The alternative:** per company only, from its Form 4s.
5. **News.**
   - **Approved:** stored, for the names asked and the daily run's
     names. The page and the read command read the store.
   - **The alternative:** fetched live each time, never stored.
6. **The next results date.**
   - **Approved:** estimated from last year's (the same quarter plus
     52 weeks), labelled, its error measured on history at EVT.
   - **The alternative:** no forward results dates.
7. **What HDS stores.**
   - **Approved:** only holdings whose CUSIP maps to a ticker Quant
     Hub knows (D143's map), eight quarters back on request. D170
     narrowed it: per-holder rows for the newest two quarters, and
     per-name totals for all eight.
   - **The alternative:** every holding in every file (about 90 MB zipped
     a quarter).
8. **ER's priced move.**
   - **Approved:** the release's variance from the term structure
     (two expiries after it), with the first expiry's straddle as a check.
   - **The alternative:** the straddle alone. It's simpler, but it
     overstates the move by the ordinary days' variance up to the expiry.
9. **IPO.**
   - **Approved:** in X, since S3 already holds how each traded.
   - **The alternative:** left out.

## 8. What stays out

- **No free source:**
  - ANR (analysts' ratings and targets);
  - ERN's estimates and beat or miss;
  - TRAN (transcripts);
  - TOP (Reuters' top headlines).
- **Live only:** TAS, ALLQ, HALT, FOCUS, WEIF, and N's live feed,
  banners and text-to-speech.
- **Not market data:** TREND, WJI, CHAT (Godel's own users).
- **Different by design:** BROK and AUM (Quant Hub reads a broker's
  exports and links no logins), CALC and NOTE. AL was here too, since
  the desk is daily; it's now designed on that daily clock (D184,
  [the design](godel-alerts-design.md)).
- **Possible later:**
  - **Massive's minute bars** (free, 2 years, 5 calls a minute), for an
    intraday chart or HP;
  - **Massive's 8-K categories and risk factors**, if they stay free
    after the beta.

## 9. Fit with the hard rules

- **No orders, read-only.** Every source here is read. The SEC and
  Massive are reached only on request or by the daily run.
- **No new dependency:**
  - the standard library's `zipfile`, `csv` and `xml.etree` (N-PORT's
    provider already parses XML with it);
  - pandas, numpy and pyqtgraph.
- **Layering:**
  - **providers:** fetch and parse (Form XMLs, data sets, news, economy);
  - **`data/`:** the pure parts (insider summaries, the timeline's rules,
    the reaction and the priced move, holder changes);
  - **storage:** keeps;
  - **services:** gather;
  - **pages:** show.
- **Quant modules:** ER's priced move is derived in its docstring, with
  tests, and its paper goes in the canon. Insider studies enter the canon
  only when a model uses them.
- **For anyone:**
  - names come from the user's own lists (the Markets watchlist, the
    book's names in the daily run);
  - nothing here names a person's holdings.
- **Terms:**
  - Massive's data never goes in commits, docs or fixtures; synthetic
    stand-ins are used.
  - The SEC's public data may be recorded as fixtures, as FA1's facts
    were.
