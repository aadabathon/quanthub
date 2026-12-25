# Godel's EQS (Screener): every listed company, filtered on size, valuation and growth — the design

**Status: approved 2026-12-23 (D175), all as recommended** (section 14).
**Built the next day,** the data as EQSa (D180) and the page as EQSb
(D181): what building them changed is in sections 17 and 18. The second way
to cash flow (D182) is in section 19, and its second tag (D186) in section
20. EQS is item 9 of
[godel-priority-3-plan.md](godel-priority-3-plan.md) (D137), in its market
tranche. D137 settled what it's built on: the SEC's XBRL frames for every
filer, with S3's stored closes; filters on market cap, trailing P/E, P/S,
P/B and P/CF, revenue growth and the SIC sector; CSV and JSON export; no
forward filters, since no free source has estimates. Each milestone is
planned in full when it's next, so this is that plan. It's built as two
pull requests (section 13), each on the maintainer's go (**do not build
ahead**, AGENTS.md hard rule 5). The examples use MSFT and AAPL.

**Measured 2026-12-23** on real frames, for the 5,159 common stocks that
traded in the store's newest session (section 3). Three findings shape
the design:
- **frames have almost no quarterly cash flow,** so trailing P/CF needs a
  second, slower fetch;
- **the annual net income in a frame is often the proxy statement's,**
  sometimes a thousand times too small or too large, so it's checked
  before it's used;
- **the market cap Movers shows today is missing for about 1,180 of those
  stocks,** some of them among the largest, so the share count gets a
  second source.

Contents:
1. In short
2. What Godel shows, and what's kept
3. What was measured
4. Trailing twelve months from frames
5. Which concept stands for what
6. The share count and the market cap
7. The ratios: shown, hidden or flagged
8. The sector
9. What the screen isn't: look-ahead
10. What's fetched and stored
11. The page
12. The tests
13. The split
14. The answers (approved)
15. What stays out
16. Fit with the hard rules

## 1. In short

- **One row per listed stock,** at the newest stored session's close, with
  its market cap, P/E, P/S, P/B, P/CF, revenue growth, sector, and the
  date its figures run to.
- **Trailing twelve months** are the last fiscal year, plus the quarters
  since, less the same quarters a year before. It's the same number as
  Q4 = FY − Q1 − Q2 − Q3 gives, from fewer pieces (section 4).
- **Two fetches, both on request:**
  - **"Fetch fundamentals":** 118 frames and the SEC's industry codes,
    about 40 seconds;
  - **"Fetch cash flows":** one small file for each company the frames
    can't settle, about 3,800 requests and 13 minutes the first time,
    stoppable. After that, only companies with a newer quarter.
- **A missing value fails a filter on it,** and the page counts how many
  names that dropped, by reason. A screen that hides what it couldn't
  judge misleads.
- **Filters run as you type:** 0.65 ms for five filters over 10,000 rows.
- **It shows what's known today.** It isn't a backtest (section 9).
- **Two pull requests:** EQSa, the data; EQSb, the page.

## 2. What Godel shows, and what's kept

Godel's EQS page (`godelterminal.com/docs/commands/eqs`, read 2026-12-23;
it's marked beta there):

| Godel | Here |
|---|---|
| Range filters: market cap; P/E, P/S, P/B, P/CF, each forward and trailing; forward EPS and revenue | **Kept,** trailing only. Forward ones need estimates (D137). **Added:** revenue growth, which D137 lists and Godel doesn't |
| List filters: Sector, Sub-Sector | **Kept,** as the SIC's division and major group (section 8) |
| List filters: Venue, HQ Country | **Dropped:** D137 left them out. Every name here is US-listed (section 15) |
| Currency | **Dropped:** everything is in US dollars |
| "Show primary listings only" | **Changed:** every name is its US listing. A company with two share classes keeps both rows, marked |
| "Hide results with no trades" | **Not needed:** a row exists only for a stock that traded in the session |
| Add a filter from a search box, then "Run" and "Clear" | **Changed:** the seven filters are always on show, and results follow as you type. "Clear" stays |
| "Export to Excel" as CSV or JSON | **Kept,** as on Financials (D136) |

## 3. What was measured

On 2026-12-23, with the SEC identity in `settings.toml`: about 170 frames,
90 companies' own facts and 41 smaller files of theirs, and parts of four
data-set zips, at about 4 requests a second. The prices, tickers and
splits came from a scratch copy of the store, at its newest session,
2026-12-03. Everything was deleted afterwards, and nothing of it is in the
repository.

1. **How many filers a frame has:**

   | Frame | Net income | Operating cash flow |
   |---|---|---|
   | CY2026Q3 | 4,932 | 350 |
   | CY2026Q2 | 5,010 | 340 |
   | CY2026Q1 | 5,108 | 4,535 |
   | CY2025Q4 | 1,113 | 334 |
   | CY2025 (the year) | 5,741 | 5,825 |

   - **Fourth quarters are mostly absent,** as expected: they aren't
     filed alone.
   - **Second and third quarters' cash flows are absent too,** since most
     10-Qs report cash flow for the year to date only (D135 found AAPL
     does). A six- or nine-month figure fits neither a quarterly nor an
     annual frame, so no frame has it.
2. **Trailing sums against the full derivation.** 90 companies drawn at
   random from the 2,691 with a cover-page count, net income and revenue
   in the newest full quarter. Each one's trailing sum from frames was set
   beside D135's, built from its own facts:
   - **revenue:** 68 could be compared; 65 exact, 2 within 1%, and 1 (a
     tiny company) 16% off;
   - **net income:** 77 could be compared; 67 within 1%, and **10 off by
     5% or more, one of them 150-fold.** All ten had an annual figure
     taken from a proxy statement (section 4.4);
   - **not comparable:** on 8 more revenues and 6 more net incomes the
     frames gave a sum where D135 refuses one, so nothing checks those.
3. **The last year's cash flow is a poor stand-in for the trailing one.**
   For the 76 sampled companies partway through a year, it was within 10%
   on 17, within 25% on 36, and had the opposite sign on 6.
4. **Market caps.** Under D142's rule, 3,976 of the 5,159 stocks have one.
   980 have no share count in any frame, 193 are read as having several
   share classes, and 10 have no CIK. Section 6's rules give 4,400.
5. **Coverage of the 4,400 with a market cap,** from frames alone
   ("by cap" is the share of total market cap; a company with two listed
   classes counts twice in it):

   | Ratio | Shown | By cap | Zero or negative | Needs the second fetch | Hidden (banks) | Missing |
   |---|---|---|---|---|---|---|
   | P/E | 2,032 (46%) | 86.1% | 1,454 | 468 | | 446 |
   | P/S | 3,015 (69%) | 87.9% | 27 | | 432 | 926 |
   | P/B | 3,763 (86%) | 93.0% | 376 | | | 261 |
   | P/CF | 431 (10%) | 28.2% | 204 | 3,045 | 432 | 288 |

   Revenue growth can be computed for 2,785 (63%; 76.0% by cap).
6. **Industry codes:** 4,902 of the 5,086 stocks left once notes and
   preferreds are dropped (section 6) have a SIC code: 96%, and 99% by
   cap.
7. **Foreign companies filing yearly** (20-F and 40-F): 730 of the
   stocks. 393 have figures in the frames. The rest mostly report under
   IFRS, and **frames have no IFRS data:** six requests for `ifrs-full`
   concepts, 2023 to 2025, all came back "not found".

## 4. Trailing twelve months from frames

### 4.1 The sum

Let :math:`Y` be a flow's figure for the last completed fiscal year,
:math:`Q_1 \dots Q_k` the quarters reported since (:math:`0 \le k \le 3`),
and :math:`Q'_1 \dots Q'_4` the quarters of the year :math:`Y` covers. The
trailing twelve months are

.. math:: T = Y + \sum_{j=1}^{k} (Q_j - Q'_j).

**Why:** :math:`Y = Q'_1 + Q'_2 + Q'_3 + Q'_4`, so taking out the first
:math:`k` and adding the new ones leaves
:math:`Q'_{k+1} + \dots + Q'_4 + Q_1 + \dots + Q_k`, the last four
quarters. The fourth quarter never has to be known by itself.

**Against the plan's route,** :math:`Q'_4 = Y - Q'_1 - Q'_2 - Q'_3` and then
four quarters summed: the result is identical, but that route also needs
the quarters after :math:`k` of the year before. This one needs
:math:`2k + 1` figures, seven at most. And each pair :math:`Q_j, Q'_j`
comes from one 10-Q, which prints the quarter beside the year-ago one, so
the two are on the same accounting basis.

**An example,** MSFT's revenue at 2026-09-30, in millions: fiscal 2026 is
331,839; the quarter since is 92,279, and the same quarter a year before
was 77,673. So :math:`T = 331{,}839 + 92{,}279 - 77{,}673 = 346{,}445`.
Twelve months earlier the same sum gives 293,812, so revenue grew 17.9%.

**The order tried,** at the company's newest period end :math:`E`:
1. a fiscal year ending at :math:`E`: its figure;
2. four consecutive quarters ending at :math:`E`: their sum;
3. the sum above;
4. otherwise missing, naming the piece that isn't there.

Across the listed companies, revenue came 544 times from the year, 114
from four quarters and 2,809 from the sum.

### 4.2 Periods are matched by their dates, not the frame's name

A frame's name is a calendar quarter or year. The SEC puts in it, for each
filer, the last-filed fact that fits best: 91 days give or take 30 for a
quarter, 365 give or take 30 for a year. So:
- **a fiscal quarter can sit in a neighbour's frame.** CY2026Q3 holds
  quarters ending from late August to mid-November 2026;
- **a fiscal year's frame depends on a few days.** Years ending 2026-06-30
  are in CY2026 (227 filers), but 52-week years ending a few days earlier
  are in CY2025 (18 filers);
- **stubs get in:** quarters of 45 to 135 days, years of 320 to 405.

So the frames' facts are pooled per company, and matched by their own
start and end dates:
- **a quarter** is 80 to 100 days and **a year** 350 to 380, D135's
  bounds. Anything else isn't used;
- **two periods join** when one starts within 4 days of the day after the
  other ends, which allows for 52- and 53-week calendars. Of 20,241 pairs
  of neighbouring net-income quarters, 16,053 join; 4,088 have a gap of
  one quarter, mostly the fourth; 100 have another gap or an overlap.

### 4.3 What goes wrong, and what the page shows

| Case | What happens | What the page shows |
|---|---|---|
| A fourth quarter never filed alone | Section 4.1's sum doesn't need it | The value |
| A fiscal year off the calendar | Matched by dates (4.2) | The value, with the date it runs to |
| A changed fiscal year, or a stub period | No quarter or year of a normal length at :math:`E` | "—", "no year or quarter ends on <date>" |
| A year restated after its 10-K | A 10-Q's year-ago quarters carry the new basis, and the year still has the old one until the next 10-K. :math:`T` is off by the year's restatement | The value. Frames have no filing dates, so D135's check can't run on them. In the sample, 67 of 68 revenues were within 1%, and every accepted net income within 0.8% |
| A company that reorganised under a new CIK | Its history is under the old one | "—", "fewer than four quarters under this CIK" |
| A tag changed between years | One tag must supply every piece. Mixing would rescue 37 revenue sums and 13 net incomes, and risk adding unlike figures | "—", "its revenue tag changed" |
| A yearly filer | The year's figure, up to a year old | The value, flagged with its date |

### 4.4 Net income: whose figure is it?

**The problem.** A frame keeps the last-filed fact. Proxy statements
(DEF 14A) carry the year's net income in their pay-versus-performance
table, tagged `NetIncomeLoss`, and are filed after the 10-K. So the
year's figure in the frame is often the proxy's. MSFT's fiscal 2026 is:
the same 133,749 million as its 10-K's. But some proxies tag it at the
wrong scale: nine of the sample's ten bad figures were off by exactly a
thousand or a million. The tenth was the figure before minority
interests.

**The rule.** The year's net income is used when either holds:
1. **it comes from the annual report:** its accession number is the one
   behind the company's cash flow, revenue or `ProfitLoss` for the year;
2. **it agrees with EPS:** it's within 3%, plus half a cent a share for
   rounding, of diluted EPS times diluted shares for the same year. Both
   come from the 10-K.

Otherwise it's read from the company's own facts, 10-K and 10-Q only, in
the second fetch (section 10), and until then P/E is "—".

**Measured** over the 4,222 listed companies with an annual
`NetIncomeLoss`: 2,431 pass the first test and 1,278 the second, 88% in
all. On the sample, the
rule accepted 66 companies, every one within 0.8%, and refused 11,
including all ten bad ones.

**Why not just multiply by a thousand?** Only 93 of the 513 refused ones
match EPS after a change of scale. The own-facts fetch settles them all
one way, and it's needed for cash flow anyway (question 2).

### 4.5 Cash flow

**Frames alone** give a trailing operating cash flow only when a fiscal
year just ended, when just the first quarter has been filed since, or for
the few companies that tag each quarter: 862 of 5,093 in December.

**So the rest come from the company's own facts:** the SEC's
`companyconcept` file for `NetCashProvidedByUsedInOperatingActivities`, one
request a company, which has the year-to-date figures. D135's
`quarterly` and `trailing_twelve_months` then do the sum with its
restatement check, exactly as Financials does. Measured: 0.2 seconds and
2.3 KB a request. D182 added a second way, used where it reaches a newer day
(section 19).

The alternatives are the last fiscal year's figure, which section 3 shows
is often far off, or P/CF for 10% of the names (question 1).

## 5. Which concept stands for what

The lists are `data/statements.py`'s, so a company reads the same here as
on Financials. The first tag that gives a value for the whole twelve
months wins. Coverage is of the 5,038 listed companies' annual frames,
with the tags before it included. "By cap" is of those with a market cap
under D142's rule:

| Figure | Tags, in order | Companies | By cap |
|---|---|---|---|
| Revenue | `Revenues` | 32% | 40% |
| | `RevenueFromContractWithCustomerExcludingAssessedTax` | 68% | 91% |
| | `RevenueFromContractWithCustomerIncludingAssessedTax` | 73% | 93% |
| Net income | `NetIncomeLoss` | 83% | 91% |
| | `ProfitLoss` (before minority interests, marked) | 86% | 95% |
| Equity | `StockholdersEquity` | 87% | 90% |
| | the same including minority interests, marked | 91% | 96% |
| Operating cash flow | `NetCashProvidedByUsedInOperatingActivities` | 84% | 95% |

- **`Revenues` comes first because it's the total.** Of the 582 companies
  tagging both, the contract figure equals it on 268, and is under 4% of
  it for the lowest twentieth: lessors and lenders, whose main income
  isn't from contracts. It's more than 1% larger on 32.
- **Two of D135's five revenue tags are dead** (`SalesRevenueNet`,
  `SalesRevenueGoodsNet`): their 2025 frames don't exist, so they aren't
  asked for.
- **The continuing-operations cash flow tag** would add 71 companies
  (0.7% by cap) for 12 more requests. It's left out.
- **Who has no P/S:** of 926 names, 228 are foreign yearly filers, 292
  are US drug developers, most with no sales to tag, and 42 are
  blank-check companies. 338 do tag revenue, but a piece of the twelve
  months isn't in the frames. The page says which, and never shows zero.
- **Banks are the exception,** and section 7 hides their P/S. Of the 289
  banks and lenders that tag net interest income and noninterest income,
  194 tag no revenue at all. Of the other 95, only 25 tag a figure within
  10% of the two added up. The rest tag mostly fee income, typically a
  ninth of the total, so their P/S would read about nine times too high.

## 6. The share count and the market cap

**D142's rule** is the close times the cover page's share count, from the
frames, and none for an ADR, several share classes, or a count over 400
days old. For a screener, which filters on market cap first, three things
go wrong:

1. **A company with unlisted super-voting shares has no count.** Its cover
   page splits the count by class, and frames leave out anything split.
   980 stocks have no count, several of the largest US companies among
   them. A cap filter would drop them silently.
   - **The fix:** the filing's weighted-average diluted shares, which
     cover every class, marked as a stand-in. The Earnings matrix already
     does this (D138, Review A).
   - **How close:** where both exist, the diluted count is within 5% of
     the cover's for 76% of names, and within 10% for 84%.
   - **It's checked first,** since some filers tag shares a thousandfold
     too large. The count used is from the newest period, at most 400 days
     old, where EPS times shares is between half and twice net income. Two
     small companies would otherwise have come out worth hundreds of
     billions.
2. **Listed notes and preferreds are typed as common stock** in Massive's
   list. A company with a listed bond then looks like it has several
   share classes, and loses its market cap.
   - **The fix:** among one company's several tickers, those named as
     notes, debentures, bonds, preferred or depositary shares, or with a
     coupon in the name, aren't share classes. It settles 40 of the 83
     companies with several, and drops 73 rows that aren't stocks. It's
     applied only among several tickers, since a bank can have
     "Preferred" in its own name.
   - **Two real classes** within 1.5 times of each other in price each
     show the whole company's cap, from diluted shares, marked. Classes
     priced further apart have none: one share isn't worth one share.
3. **A reverse split after the count's date.** Companies that keep
   reverse-splitting also keep issuing shares, so an old count scaled down
   leaves a market cap near zero, and a P/B near zero with it. 72 of the
   102 names with a P/B under 0.05 had one.
   - **The fix:** no market cap until a count dated after the split. It
     removes 166 names. None of the 174 names with such a split was worth
     $300M or more.

**The count and the price have different dates.** The cover count is
dated weeks after the quarter, and the price can be months later. Splits
between them are scaled (D142). Buybacks and issuance aren't: the count's
date is on hover.

**What's left without a market cap:** 683 of 5,086 stocks. 465 have no
count of either kind. 57 US filers among the 1,939 stocks trading over
$20M that day are in this group, a few of them very large: they split
both their cover count and their EPS by class. The page names them as
such (question 3).

**One market cap for the whole app.** The rule lives in
`data/market_summary.market_cap`, so Movers and the Heatmap change with it
(question 3).

## 7. The ratios: shown, hidden or flagged

**The arithmetic is the Earnings matrix's** (D138), with :math:`M` the
market cap: P/E is :math:`M` over net income, P/S over revenue, P/B over
equity, P/CF over operating cash flow. Never price over a summed EPS.
Growth is the trailing revenue over the trailing revenue a year before,
less 1, where the earlier one is positive.

| Case | Decision | What the cell says |
|---|---|---|
| A zero or negative denominator | **Hidden** | "n/m", as on the Earnings matrix. It fails any range filter: a P/E under 15 shouldn't find a loss |
| A tiny positive one | **Shown.** 69 names have a P/E over 200; a maximum removes them | The number |
| An improbably low ratio: P/E under 2, P/S under 0.05 or P/B under 0.1 | **Flagged** "check": sorting by cheapness brings every data error to the top. 124 names, 11 of them worth $300M or more | The number, marked |
| Banks and lenders (SIC 6000–6199) | **P/S and P/CF hidden:** the revenue tag is mostly fees, and a bank's cash flow moves with its loans and deposits. P/E and P/B shown | "—", "not meaningful for a bank" |
| Insurers (6300–6499) | **Shown.** They tag their total revenue: all 113 have a P/S | The number |
| REITs (6798) | **P/E shown, flagged:** depreciation understates what a property earns, and funds from operations isn't a tagged concept | The number, marked "REIT" |
| Blank-check companies (6770) | **Hidden by default,** with a switch: their income is interest on the trust | |
| Two listed classes | **Shown twice,** each with the whole company's cap | Marked "2 classes" |
| An ADR | **No market cap,** so no ratios (D142): the count is of ordinary shares | "—", "an ADR" |
| A yearly or late filer: figures over 140 days old | **Shown, flagged** with the date. 300 names | "to 2025-12-31" |
| Figures over 400 days old | **Hidden** | "—", "last figures to <date>" |
| A share count from diluted shares | **Shown, marked** | "diluted shares" |

- **Marks are words, in a Notes column,** never color alone.
- **Every cell explains itself on hover:** the pieces summed, their dates
  and tags, the share count, or why it's missing.

## 8. The sector

**The source D142 left to EQS.** Every filer's SIC code is in `sub.txt`,
one of the files in the SEC's quarterly Financial Statement Data Sets.
D142 counted that as a 65 to 128 MB zip a quarter. **It needn't be
downloaded whole:** the SEC's server gives parts of a file, and a zip's
index is at its end. So one request finds the size, one reads the index,
and one reads `sub.txt`: 1.1 MB and 1.3 seconds a quarter, measured on
four. Four quarters cover a yearly filer too: 7,293 filers.

**The levels:**
- **the division,** as Movers shows it: ten or so names;
- **the major group,** the code's first two digits: 69 groups among these
  stocks. Divisions alone are too coarse, since "Manufacturing" is 1,919
  of the 5,159 and holds drug makers, chip makers and car makers alike.

**It isn't GICS.** The codes are assigned by the SEC when a company
registers and rarely revised, so some look odd. The Heatmap's sectors come
from the sector funds, which cover only the S&P 500, so the two pages can
disagree about a company. The page says so.

`sub.txt` also gives each filer's form types, which is how a yearly filer
is recognised. Movers' Sector column can read the same table, so it fills
for every stock.

## 9. What the screen isn't: look-ahead

**The screener shows what's known today.** Filtering today's figures and
then looking at how those stocks did over the past year isn't a backtest,
for four reasons:
1. **The figures weren't known then.** A quarter ending in September is
   filed in October or November. Frames give the period, not the filing
   date.
2. **They've been revised.** A frame holds the last-filed value, so a
   restated year has replaced what was first reported.
3. **The failures are gone.** Today's ticker list leaves out what was
   delisted since, so past returns look better than they were.
4. **Today's price is in the ratio.** A stock that fell is cheap now
   because it fell.

The page carries this as a reading note (`Note(reading=True)`, D160).

**What a point-in-time version would need:**
- **each value as first filed, with its filing date.** The same quarterly
  data sets have both, back to 2009, in their larger files (43 to 69 MB a
  quarter). They keep every filing as it was, so nothing is lost by not
  storing it now;
- **the listed names of each day,** with their CIKs. S3's sessions keep
  the tickers that traded; the ticker list, which links them to a CIK, is
  pruned (D142), so past versions would have to be kept;
- **returns through a delisting,** which no free source here has.

That's a Research milestone of its own, not this page.

**Two dates on the page.** The price is from the newest stored session,
and the figures from the last fetch. The header shows both, since a store
last synced three weeks ago prices today's figures at an old close.

## 10. What's fetched and stored

**"Fetch fundamentals", 131 requests, about 40 seconds:**

| What | Frames |
|---|---|
| Revenue: 3 tags, 13 quarters and 4 years (growth needs the year before) | 51 |
| Net income: 2 tags, 9 quarters and 3 years | 24 |
| Operating cash flow: 1 tag, 9 quarters and 3 years | 12 |
| Equity: 2 tags, 5 quarter ends | 10 |
| Diluted EPS and diluted shares: 5 quarters and 3 years each | 16 |
| Cover-page shares, as Movers fetches them | 5 |
| **Frames in all** | **118** |
| The industry codes: the listing page, and 3 requests for each of 4 quarters | 13 requests |

- **Measured:** 123 frames took 31 seconds, at 4 a second. The SEC allows
  10.
- **All of them again after 7 days,** as Movers does with its share
  counts: a new 10-Q also restates the year-ago quarter, so older frames
  change too.
- **A frame that doesn't exist yet counts as empty.** Early in a quarter
  some tags have none, and the SEC answers "not found" (HTTP 404).

**"Fetch cash flows", one request a company:**
- **Who:** companies whose trailing cash flow the frames can't give
  (3,257), and those whose net income was refused (502): 3,759 requests
  over 3,342 companies, about 13 minutes and 9 MB.
- **One request a task,** through `StepChain` (D142), so other pages keep
  working. It can be stopped, and it resumes with what's missing.
- **After the first time,** only companies whose newest quarter in the
  frames is newer than their stored figures.

**Nothing is fetched at launch.** Ctrl+K gets both as commands, as it has
Movers' two.

**Stored: schema v24,** after a backup (D36), or the next free number:
- **`sec_frames` gains a `start` column,** empty for balances. D142 made
  the table general so EQS could use it, but a quarter needs its start
  date. The frames measured are 219,148 rows and 31.8 MiB in that layout
  (question 9).
- **`sec_company_facts`:** the second fetch's facts: CIK, concept, start,
  end, value, form, filing date, accession. About 130,000 rows and 15 MiB,
  estimated from the sample. It's apart from `sec_facts`, which holds a
  company's whole set and tells Financials it's been fetched.
- **`filer_industries`:** CIK, SIC code, name, form types and the data set
  it came from. About 7,300 rows.

**The time to build the screen,** on the worker: about a second, of which
0.4 is reading the frames. It's kept in memory until a fetch or a new
session changes it. **A filter** then takes 0.65 ms over 10,000 rows, so
it runs as you type.

## 11. The page

**Screener** (Ctrl+K: EQS), in the markets area, after Heatmap.

**The filters,** in the side panel:
- **market cap,** a minimum and a maximum, $300M by default;
- **P/E, P/S, P/B, P/CF** and **revenue growth,** each a minimum and a
  maximum, empty by default;
- **sector:** divisions, and the major groups under them, any number;
- **"Show blank-check companies"** and **"Clear".**

**Why $300M:** 2,836 of the 4,400 pass it. Below it, share counts and
tags are at their worst: 113 of the 124 names flagged "check" are there.

**The count line,** above the table, for example: "214 of 4,400 match. 61
were left out because a value you filter on is missing: 38 need Fetch cash
flows, 23 have no revenue tagged."

**The table:**
- **the columns:** ticker, name, sector, close, market cap, P/E, P/S, P/B,
  P/CF, revenue growth, figures to, notes;
- **sorted** by market cap, or by any column. "n/m" and "—" sort last,
  whichever way;
- **the first 500 rows of the sort.** 500 rows fill in 16 ms and 5,000 in
  191 ms, which would be felt on every key. The export has them all.

**A double-click opens Description** on the ticker, as Movers' rows do.
From there every other page is a button away.

**Presets** (question 8): none are built in. What counts as cheap or
growing is the user's call, and a shipped "Value" screen would look like
Quant Hub's view. The page remembers its last filters, and **"Save
screen…"** keeps a named set.

**The export:** every match, as CSV or JSON. Values are unscaled. The
JSON also has each value's pieces, dates, tags and notes, and the
session, the fetch dates and the filters used.

**What it says when empty,** each naming its fix (D159), so the guide can
quote it:
- no session: "No session stored: press Fetch latest on Movers";
- no frames: "No fundamentals stored: press Fetch fundamentals";
- no identity: "The SEC's data needs [sec] identity = "Your Name
  you@example.com" in settings.toml, then a restart";
- P/CF filtered before the second fetch: "P/CF needs each company's cash
  flows: press Fetch cash flows (about 13 minutes the first time)";
- nothing passes: "No company passes the filters", with the count line's
  reasons.

**The guide:** "## Screener" in `docs/guide/pages/markets.md` in its five
parts, its place in `guide.AREAS`, EQS among the start page's codes, and
rows in `data.md` for the fundamentals, the cash flows and the industry
codes. Movers' entry changes with the market cap (question 3).

## 12. The tests

On made-up frames and responses, never the SEC's live API:
1. **The sum:** each of the four ways, by hand; :math:`k` of 0 to 3; equal
   to the plan's route when every quarter is present.
2. **Periods:** a frame not found, read as empty; a 53-week year; a quarter in the neighbouring frame; a
   year ending June 28 against one ending June 30; a stub refused.
3. **Each row of section 4.3,** with its reason.
4. **Net income:** the annual report's accepted; a proxy's equal figure
   accepted through EPS; one off by a thousand refused, and settled by
   the company's own facts; a loss; an EPS near zero.
5. **On the recorded excerpt** (`tests/data/sec_facts_excerpt.json`): sums
   built from frames made of MSFT's and AAPL's facts equal D135's.
6. **Cash flow:** a year-to-date filer missing from frames alone, right
   after the second fetch.
7. **The share count:** the cover's first; the diluted one marked; one a
   thousandfold too large refused, though an older period agrees; a
   company whose other tickers are notes; two classes near in price and
   far apart; a reverse split after the count.
8. **The ratios:** every row of section 7, at its bounds.
9. **Filters:** a missing value fails and is counted under its reason;
   "n/m" fails; each bound included; sort order with missing values.
10. **The parts of a zip:** `sub.txt` read through a fake server that
    answers ranges; one that ignores them is refused, not downloaded
    whole.
11. **The store:** v23 to v24 with its backup; Movers' share counts read
    as before.
12. **Movers and the Heatmap** with the new market cap.
13. **The page,** offscreen: the filters, the count line, a row opening
    Description, a saved screen, the export, each empty message, and the
    width within 1,280 px.
14. **Speed:** a filter over 10,000 made-up rows, under a generous bound.
15. **The guide:** its entry, code and F1 (`tests/test_guide.py`,
    `test_guide_empty_states.py`, `test_guide_f1.py`).

## 13. The split

- **EQSa, the data:** the sums and ratios (`data/screen.py`), the share
  count (`data/market_summary.py`), the SEC client's `concept` and the
  zip reader (`providers/`), schema v24, the service with its two fetch
  plans, and Movers and the Heatmap on the new market cap. Tests 1 to 12.
- **EQSb, the page:** the page, Ctrl+K, the saved screens, the export and
  the guide. Tests 13 to 15.

## 14. The answers (approved)

Approved 2026-12-23, all as recommended (D175).

1. **Trailing cash flow, for P/CF.** Frames give it for about a sixth of
   companies (section 4.5).
   - **Approved:** a second fetch, one small request a company, about
     13 minutes the first time and stoppable.
   - **The alternatives:** the last fiscal year's cash flow, which was
     within 25% of the trailing one for only 36 of 76 companies; or P/CF
     only where the frames give it.
2. **Annual net income that comes from a proxy** (section 4.4).
   - **Approved:** use it when it's from the annual report or agrees
     with EPS; otherwise read the company's own facts in the same second
     fetch.
   - **The alternative:** correct it by a thousand or a million when that
     matches EPS. It needs no request, but settles only 93 of the 513.
3. **The market cap** (section 6).
   - **Approved:** add the diluted-share stand-in, the notes and
     preferreds rule, and the reverse-split rule, **in the shared
     function,** so Movers and the Heatmap show the same cap. It amends
     D142's Review C.
   - **The alternatives:** the same rules on the Screener only, so two
     pages disagree about one company; or D142's rule as it is, which
     leaves about 1,180 stocks out of every screen.
4. **Banks' P/S and P/CF** (section 7).
   - **Approved:** hidden, with the reason.
   - **The alternative:** a bank's revenue as net interest income plus
     noninterest income: 34 more frames, for 289 of the 432 banks.
5. **Section 7's table,** as a whole.
   - **Approved:** as written: losses "n/m", improbably low ratios
     flagged, blank-check companies hidden by default.
   - **The alternative:** every ratio that can be computed, unmarked.
6. **The sector** (section 8).
   - **Approved:** the SIC division and major group, read from part of
     the SEC's zips.
   - **The alternative:** divisions only.
7. **A missing value** (section 11).
   - **Approved:** it fails a filter on it, as on Movers, and the page
     counts what was dropped and why.
   - **The alternative:** keep such rows, marked. It's safer against
     missing a name, but a P/E screen would list hundreds with no P/E.
8. **The starting filters, and presets** (section 11).
   - **Approved:** a $300M minimum; no built-in presets; your last
     filters remembered, and named screens you save.
   - **The alternatives:** $2B, as on Movers (1,728 names); or a few
     built-in screens.
9. **The frames' table** (section 10).
   - **Approved:** a `start` column on `sec_frames`: one table and a
     one-line step, 32 MiB.
   - **The alternative:** a compact table for the same rows, 12 MiB, with
     the shares moved into it.
10. **The split** (section 13).
    - **Approved:** two pull requests, EQSa and EQSb.
    - **The alternative:** one.

## 15. What stays out

- **Forward P/E, EPS and revenue:** no free source (D137).
- **Venue and country filters:** D137 left them out. Both could be added
  from what's stored: Massive's list has the exchange, and `sub.txt` the
  country.
- **EV multiples, margins, returns on equity and dividend yield:** each
  needs more frames. The two fetches would carry them later.
- **Funds and ADRs' ratios:** funds file no such statements, and an ADR's
  share ratio isn't in the data.
- **IFRS filers' ratios:** frames don't have them.
- **Ranking or scoring names:** the page filters; it doesn't recommend.
- **A desk voice, or a backtest, built on the screen:** section 9.
- **A read command** for the terminal: the export covers it until a
  routine needs one.

## 16. Fit with the hard rules

1. **No orders:** EQS reads public filings and stored prices.
2. **Layering:** the sums, ratios and rules in `data/`, pure; the requests
   in `providers/`, stdlib only; the tables in `storage/`; the fetch plans
   in `services/`; the page in `gui/`.
3. **The GUI thread:** every fetch is a worker task, one request each. The
   filters run on the GUI thread, since they take under a millisecond.
4. **Quant modules:** section 4's derivation goes in `data/screen.py`'s
   docstring, with its tests.
5. **Do not build ahead:** EQSa, then EQSb, each on the maintainer's go.
6. **For anyone:** public data under each user's own SEC identity; the
   examples are MSFT and AAPL.

## 17. As built: the data (EQSa)

Built as designed (D180), with these differences:
- **Movers' "Fetch latest" fetches the stand-in's frames,** 32 of the 118:
  the diluted shares, EPS and net income. The Screener's fetch then skips
  them for a week. Without this, the new caps would have waited for EQSb.
- **A stand-in with a forward split within 100 days after its period has
  no cap** (section 6 didn't cover it). A filing restates its share
  figures for a split made before it's filed, and a frame has no filing
  date, so the count could be on either scale.
- **An old session uses the count on or before it,** else the first after
  it, scaled back across the splits between. World (D179) and the backfill
  store sessions far older than the newest count.
- **A cover page that says zero shares is a blank,** not a $0 cap.
- **"≈" marks a stand-in's cap** on Movers and the Heatmap, with the count
  on hover. The design left the mark open.
- **Movers' Sector column reads the industry codes** once they're stored.
  A stored SEC profile comes first, since it has the SIC's own title.
- **"Fetch cash flows" skips companies without a market cap, and banks'
  cash flows:** nothing would show them. 3,442 requests, not 3,759.
- **A company's own figures can be a quarter behind the frames.** The row
  then says "cash flow to" and the date, and the next fetch asks again.
- **Opening the screen takes 3.4 s** with every company's own figures
  stored, 1.9 s without, not about one. It's on the worker, and kept until
  something new is stored.
- **Movers' Name column has a least width,** since a sector on every row
  squeezed it out at 1,280 px.
- **`filer_industries` is keyed by data set and CIK,** so each quarter is
  replaced whole, and the newest four are kept.
- **A frame the SEC doesn't have counts as empty only if none of its rows
  are stored.** Otherwise the step fails, and the rows stay.

**The measurements again,** with the build's code, the frames of
2026-12-24 and section 3's session:

| | Design | Built |
|---|---|---|
| Notes and preferreds dropped | 73 | 79 |
| Stocks with a market cap | 4,400 of 5,086 | 4,407 of 5,080 |
| P/E, by cap | 2,032, 86.1% | 2,054, 86.6% |
| P/S, by cap | 3,015, 87.9% | 3,009, 87.9% |
| P/B, by cap | 3,763, 93.0% | 3,766, 93.0% |
| P/CF from frames, by cap | 431, 28.2% | 419, 27.9% |
| P/CF after the second fetch, by cap | not measured | 2,172, 84.3% |
| Revenue growth, by cap | 2,785, 76.0% | 2,997, 80.4% |
| Annual net income accepted | 88% | 88% |
| Sampled net incomes over 1% off | 0 of 66 | 2 of 75 |
| Marked "check" | 124 | 130 |

- **Growth covers 212 more,** and why isn't known: the design's measuring
  script wasn't kept. MSFT's figures equal section 4.2's exactly.
- **The two net incomes further off** aren't bad annual figures (D180).

## 18. As built: the page (EQSb)

Built as designed (D181), with these differences:
- **The count is of every listed stock,** 5,454 in the measured session,
  ADRs included, not the 4,400 with a market cap. So the line also counts
  the ones left out for having none.
- **The Sector column shows the major group,** "Electronics" where Movers
  shows "Manufacturing". The division and the code are on hover.
- **A saved screen replaces one of the same name,** and the page says so.
  Changing a filter un-names the screen shown.
- **Clear takes off the $300M minimum too.**
- **The screen is read again when a fetch ends or is stopped,** not after
  each request: building it takes seconds.
- **In a narrow window** (the table under 1,000 px) Sector, Last and Figures
  to are hidden and Notes elides, since twelve columns don't fit 1,280 px.
  The name's hover text has them. The side panel goes below the table
  there, as on Movers.
- **A keystroke takes about 50 ms** with 500 rows listed, not 16: each cell
  has its hover text. The filter itself is under a millisecond, as designed.

## 19. The second way to cash flow (D182)

This amends section 4.5 and question 1. The math, what must line up and the
limits are in `data/screen.py`, section 4: `year_to_date_sum` is the sum,
and `own_cash_flow` uses it where it reaches a newer day than D135's route,
or that route gives nothing.

**Measured 2026-12-24** on a scratch store, the session of 2026-12-03, after
both fetches (3,442 requests, none failed):

| | Before | After |
|---|---|---|
| Stocks with a P/CF | 2,172 | 2,251 |
| P/CF, by cap | 84.3% | 87.0% |
| "n/m" | 1,158 | 1,223 |

**The 302 companies without a P/CF,** 81 of them $2B or more:

| | Companies | $2B or more |
|---|---|---|
| Now have a P/CF | 55 | 28 |
| Now have one, marked "check P/CF" | 23 | 14 |
| Now "n/m": the cash flow is negative | 66 | 5 |
| Refused: revised by over 10% of the sum | 34 | 2 |
| Hidden: the figures are over 400 days old | 2 | 0 |
| Still nothing: a figure isn't filed | 122 | 32 |

**The 12 companies D180 found over 1% apart** aren't disagreements. Its list
wasn't kept; the same comparison finds 12 again, and in all of them the
present route's twelve months are older: DOW's run to March 2026, with
September filed. Where both routes end on the same day, for 2,665
companies, 2 are over 1% apart, both small with negative cash flow. In one,
the filing tags nine months' cash flow as a quarter's, and the second way is
the right one. In the other, last year's nine months were revised.

**Why those 12 are older:**
- **ten have a gap:** the SEC's data has no half year from this summer's
  10-Q, so the quarters after the first can't be placed (IDA has no first
  quarter either);
- **ACI's** first quarter is 16 weeks, longer than D135's bounds;
- **FDXF** is moving its year end from May to December.

**So the newer sum is used,** and 17 companies' figures moved. Nothing else
that was shown changed:
- **the 12:** DOW's P/CF goes from 10.3 to 4.6, SMTC's from 56.1 to 45.8,
  URI's from 13.7 to 11.7. FDXF's, 119.1, is now "n/m";
- **FDX and AAT,** also behind, by under 1%. FDX is marked;
- **three small ones that read "n/m"** on an older loss. CHRN and INTT now
  have a P/CF, and NIKI is still "n/m".

## 20. The second tag for cash flow (D186)

The math and the rules are in `data/screen.py`, section 4:
`settled_cash_flow` chooses the tag, and D182's two ways do the sum.

**Measured 2026-12-24** on a scratch store, the session of 2026-12-03:

| | Before | After |
|---|---|---|
| Stocks with a P/CF | 2,251 | 2,296 |
| P/CF, by cap | 87.0% | 87.6% |
| "n/m" | 1,223 | 1,241 |
| Requests, the first press | 3,442 | 3,724 |

No P/CF or "n/m" shown before changed, nor any other measure or note on
those rows. **The 282 companies asked for the second tag,** and what they
show now:

| The first tag | Asked | P/CF | $2B or more | "n/m" |
|---|---|---|---|---|
| Asked for, and gives no twelve months | 156 | 16 | 12 | 6 |
| Not in the frames | 98 | 19 | 11 | 2 |
| Gives only figures over 400 days old | 28 | 9 | 2 | 10 |
| **All** | **282** | **44** | **25** | **18** |

- **The other 220:** 208 never file the second tag. For 6 it gives no
  twelve months: DD's and TFX's sums are refused, since last year was revised
  by over 10% of them. The last 6 have only figures over 400 days old, SKYD
  among them.
- **16 of the 44 stand on an older period** than their other figures, 11 of
  them $2B or more. GEHC's and XPO's annual reports use the second tag and
  their 2026 quarterly ones the first, so the newest twelve months would take
  both. Notes dates them: "cash flow to 2025-12-31".
- **A first press was replayed offline** from the stored answers, stopped
  halfway and resumed: 3,724 requests, none twice, and the same screen.
