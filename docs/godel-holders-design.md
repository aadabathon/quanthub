# Godel's HDS (Holders): who owns a company, from the SEC's 13F data sets — the design

**Status: approved 2026-12-16 (D170), all as recommended** (section 11),
with the full layout for per-holder rows and the median filer's price,
marked as filled in, where no close is stored. **HDSa is built (D172):**
`data/holders.py`, `providers/sec_13f.py`, `storage/holders_store.py`
(schema v22), `services/holders.py` and `services/cusip_map.py`, with
tests 1-10. Rows are kept per filing, so amendments resolve in any order
of import; D172 says what that means for the totals. **HDSb is built
(D174):** the page (`gui/pages/holders.py`, Ctrl+K HDS), Description's
button, `python -m quant_hub.holders`, the guide's entry and tests 11-12;
section 4.6's split warning runs D57's gap test on S3's sessions. HDS is
item 6 of
[godel-priority-4-plan.md](godel-priority-4-plan.md) (D144), the next
Godel milestone on [ROADMAP.md](../ROADMAP.md). D144's decision 7 set what
it stores: only holdings whose CUSIP maps to a ticker Quant Hub knows
(D143's map), eight quarters back on request; D170 keeps per-holder
rows for the newest two of them, and totals for all eight. Each milestone is planned
in full when it's next, so this is that plan, with the rules, the data,
the page and the tests. It's built as two pull requests (section 10),
each on the maintainer's go (**do not build ahead**, AGENTS.md hard
rule 5). The examples use MSFT and AAPL.

**Measured 2026-12-16:** one filing window, downloaded with the
maintainer's leave, measured the sizes, rules and strings this design
had estimated (section 3). Its figures replace the estimates throughout.

**What HDS is, from D144:**
- **The data:** the SEC's Form 13F data sets, joined to tickers through
  D143's CUSIP map.
- **The page** (Ctrl+K HDS):
  - **the latest quarter's holders:** shares, value, the share of shares
    outstanding (the cover page's count, as DES uses), and the change from
    the quarter before (new, added, trimmed, sold out);
  - **over the quarters:** the number of holders, and the institutional
    share;
  - **views:** a table, or HMAP's treemap.
- **The caveats, named on the page:**
  - only managers with $100M or more in 13(f) securities file;
  - shares under shared discretion can be counted twice;
  - put and call rows are kept apart;
  - filings come up to 45 days after the quarter.

Contents:
1. In short
2. What the SEC gives (checked 2026-12-16)
3. What one window measured (2026-12-16)
4. From filings to holders: the rules
5. Which names: the CUSIP map
6. What's stored
7. Fetching
8. The page, and a read command
9. The tests
10. The split
11. The answers (approved)
12. What stays out
13. Fit with the hard rules

## 1. In short

- **The source is the SEC's quarterly 13F data sets:** seven
  tab-separated tables per filing window, flattened from every 13F's XML,
  free and kept back to 2013. A window is three months of filings: the
  newest, September to November 2026, is 109 MB zipped (the SEC's page
  says 104.09 MB: binary megabytes).
- **A window is by filing date, not by quarter.** A quarter's reports
  mostly arrive in the window after it, and late filings and amendments
  in later ones. So holders are kept by **report period**, gathered from
  every window imported, and the page says how complete a quarter is: how
  many of last quarter's holders have filed for it.
- **A filer's report for a quarter is its original, replaced by its latest
  restatement,** with every later "new holdings" amendment added. Notices
  (13F-NT) carry no holdings: they say another manager reports them.
- **A holding is a filer's lines for one CUSIP, summed:** shares only
  (principal amounts are bonds), with put and call rows kept apart.
- **Value is shares times the quarter-end close,** where the store has
  it, else the median filer's price, marked as filled in (D170), rather
  than the filed value alone, whose unit changed from thousands to
  dollars in 2023 (section 4.5). The filed value is kept beside it.
- **Changes are split-adjusted,** and "sold out" needs the filer to have
  filed for the quarter: one that hasn't filed yet is "not yet filed",
  not sold out.
- **The institutional share** is the summed shares over the cover page's
  count. It can pass 100%: shared discretion counts some shares twice,
  and lent shares are held by two owners. It's shown as it is, with the
  sole-discretion share beside it.
- **The names covered are the map's:** the S&P 500, the Dow and the
  sector funds' holdings, as HMAP maps them. A name outside it gets a
  page that says so and names the fix (question 5).
- **Storage, measured (section 3):** the map's names have about 765,000
  per-holder rows a quarter, 52 MiB in section 6's layout or 26 MiB in a
  compact one. Eight quarters are about 420 MiB (205 MiB compact), two
  about 105 MiB (52 MiB); the totals for every CUSIP are 2 MiB a quarter.
  D170 keeps per-holder rows for the newest two quarters, in the full
  layout (about 105 MiB), and the totals for eight; older quarters can be
  imported again from the SEC.
- **Two pull requests:** HDSa, the data, the rules and the store, with
  their tests; HDSb, the page, the read command and the guide.

## 2. What the SEC gives (checked 2026-12-16)

**The listing page** (`sec.gov/data-research/sec-markets-data/
form-13f-data-sets`, last reviewed by the SEC 2026-11-30):
- **Windows of three months of filings,** published soon after each
  quarter's 13F deadline: since March 2024 they run after February, May,
  August and November. The newest is `01sep2026-30nov2026_form13f.zip`.
  Before that, one zip a calendar quarter (`2023q4_form13f.zip`), back to
  2013 Q2.
- **Sizes:** 78 to 104 MiB zipped a window since mid-2024: 104.09 for
  September to November 2026, 96.05 for June to August 2026. The page
  says "MB", but they're binary megabytes: the newest is 109,149,889
  bytes. Eight windows are about 730 MiB to download.
- **The links aren't one pattern,** as S4b found for the insider data
  sets (D147): the two newest are under
  `files/datastandardsinnovation/data/…`, the rest under
  `files/structureddata/data/…`. So they're read from the listing page
  each time, never built.
- **A cut-off:** a filing made after 5:30 pm on a quarter's last business
  day goes in the next window.
- **Refreshes:** in March 2024 every data set was rebuilt in the 2023
  format, which also restored some missing holdings lines.

**The readme** (`sec.gov/files/form_13f_readme.pdf`), in short:
- **Seven tables,** tab-separated, UTF-8, keyed by `ACCESSION_NUMBER`
  (the zip also holds `FORM13F_metadata.json` and the readme as HTML);
  dates are `DD-MON-YYYY`. Filings are "as filed", amendments included,
  so they "may contain redundancies, inconsistencies, and discrepancies".
- **`SUBMISSION`:** accession, `FILING_DATE`, `SUBMISSIONTYPE` (13F-HR,
  13F-HR/A, 13F-NT, 13F-NT/A), the filer's `CIK`, `PERIODOFREPORT`.
- **`COVERPAGE`:** the quarter (`REPORTCALENDARORQUARTER`),
  `ISAMENDMENT`, `AMENDMENTNO`, `AMENDMENTTYPE` (a restatement, or new
  holdings entries), the confidential-treatment fields,
  `FILINGMANAGER_NAME` and address, `REPORTTYPE` (holdings report,
  notice, or combination report).
- **`SUMMARYPAGE`:** the number of other included managers, the table's
  line count and value total, and whether confidential lines were left
  out.
- **`OTHERMANAGER2`:** the other managers included in the report, each
  with a sequence number. **`OTHERMANAGER`** lists the managers reporting
  for this one; **`SIGNATURE`**, who signed.
- **`INFOTABLE`, one line a holding:** `NAMEOFISSUER`, `TITLEOFCLASS`,
  `CUSIP` (nine characters), `FIGI` (optional), `VALUE`, `SSHPRNAMT` with
  `SSHPRNAMTTYPE` (SH for shares, PRN for a principal amount), `PUTCALL`,
  `INVESTMENTDISCRETION`, `OTHERMANAGER` (the sequence numbers of the
  managers it shares discretion with), and `VOTING_AUTH_SOLE`, `_SHARED`
  and `_NONE`.
- **`VALUE`'s unit changed:** "rounded to the nearest dollar" from
  2023-01-03; before that, thousands of dollars.

**From Form 13F's own rules** (what the plan's caveats rest on):
- a manager files once it has $100 million or more in 13(f) securities,
  within 45 days of each quarter's end;
- investment discretion is `SOLE`, `DFND` (shared, as defined in the
  instructions: with a controlled or controlling manager) or `OTR`
  (shared, other). A holding with shared discretion can be reported by
  each manager sharing it, or by one for all;
- a notice (13F-NT) says all the manager's holdings are reported by
  another manager; a combination report has some reported here and some
  by others.

## 3. What one window measured (2026-12-16)

With the maintainer's leave, `01sep2026-30nov2026_form13f.zip` was
downloaded once with the SEC identity, read, and deleted: nothing of it
is in the repository. Section 4's rules were applied to it in a scratch
store, and section 6's tables were built and sized (SQLite files after
`VACUUM`; a MiB is 2^20 bytes).

1. **The counts:**
   - 11,821 filings from 10,833 filers, filed 2026-09-01 to 11-30;
   - 4,234,472 holdings lines from 9,819 filings, over 30,586 CUSIPs,
     every CUSIP nine characters, no line malformed;
   - **the lines come grouped by filing,** each filing's together, so
     they can be summed one filing at a time;
   - all 475 of the map's CUSIPs appear, on 1,339,421 lines (31.6%).
2. **The sizes:**
   - **per-holder rows** for the map's names, in section 6's layout:
     764,592 for the quarter just ended, 52.5 MiB (72 bytes a row), or
     849,811 and 58.3 MiB with the window's late filings for older
     quarters;
   - **a compact layout** of the same rows takes 25.8 MiB (35 bytes a
     row). It stores the CIK and the period as integers and puts and
     calls as empty unless there are some (18,862 rows have any), and
     drops the puts' and calls' sole parts and the accession;
   - **so eight quarters** of rows are about 420 MiB (205 MiB compact),
     and **two** about 105 MiB (52 MiB);
   - **the totals** for every CUSIP: 27,565 rows a quarter, 2.0 MiB, so
     16 MiB for eight;
   - **the filings:** 1.15 MiB a window;
   - **holders per name:** a median of 1,235 managers, and up to 6,365.
3. **The periods:** 10,937 filings (92.5%) report the quarter just ended
   (2026-09-30), 217 the quarter before, and the rest older quarters,
   back to 2000. `PERIODOFREPORT` always equals the cover page's quarter.
4. **The value unit,** in the quarter just ended: each share line's
   filed value over its shares, against the median of every filer's for
   that CUSIP (CUSIPs with five filers or more):
   - for the map's names, 1,074,661 lines are near the median; **47,423
     lines from 273 filers are near a thousandth of it,** filers still
     writing thousands; 1,915 lines from 231 filers are off otherwise;
     14 lines are a thousand times it;
   - **the median is the close:** for the 12 mapped names with a stored
     daily close on 2026-09-30, the median filer's price equals the
     traded close to the cent;
   - **the store measured had no S3 session near that date,** so most
     names had no stored close for the quarter's end (question 2).
5. **Shared discretion,** the map's names' shares in the quarter just
   ended:
   - 36.1% are reported under `SOLE`, 62.5% under `DFND` and 1.4% under
     `OTR`; 58.8% are on lines naming other managers;
   - **the same holding in two filers' reports,** where it can be traced
     (a line names an included manager, by its CIK or file number, that
     reports the same CUSIP itself): 0.71% of shares, in 20,165 of
     761,221 holdings. It's a floor: 54,826 of the lines' references to
     other managers don't resolve, and `OTHERMANAGER` holds placeholders
     (`-`, `0`, `N/A`) and zero-padded numbers (`01`).
6. **The parse:** one pass over the holdings table, read as a stream
   from the zip, takes 9 s at a peak of 24 MiB; loading the standing
   filings' 4.1 million lines into SQLite took 16 s.
7. **The exact strings:**
   - `SUBMISSIONTYPE`: `13F-HR` (9,387), `13F-NT` (1,971), `13F-HR/A`
     (432), `13F-NT/A` (31);
   - `REPORTTYPE`: `13F HOLDINGS REPORT` (9,342), `13F NOTICE` (2,002),
     `13F COMBINATION REPORT` (477);
   - `AMENDMENTTYPE`: `RESTATEMENT` (342) or `NEW HOLDINGS` (123), empty
     on originals; **no amendment lacks one;**
   - `PUTCALL`: `Put`, `Call` or empty; `INVESTMENTDISCRETION`: `SOLE`,
     `DFND` or `OTR`; `SSHPRNAMTTYPE`: `SH` or `PRN` (20,196 lines);
   - `ISAMENDMENT` is `Y`, `N` or empty, so a filing's kind is read from
     `SUBMISSIONTYPE`; `ISCONFIDENTIALOMITTED` is `Y` on 94 filings.

## 4. From filings to holders: the rules

### 4.1 Which filings count

- **Holdings reports** (`13F-HR`, `13F HOLDINGS REPORT` in
  `REPORTTYPE`) and **combination reports** (`13F COMBINATION REPORT`),
  and their amendments (`13F-HR/A`): the strings as measured (section 3).
- **Notices** (13F-NT and 13F-NT/A) carry no lines. They're counted, so a
  filer whose holdings another manager reports isn't taken for one that
  sold out.
- **Confidential treatment:** a filer may leave lines out while its
  request is pending (`ISCONFIDENTIALOMITTED`), and file them later as an
  amendment once it's denied or expires. Those arrive as "new holdings"
  amendments, and section 4.2 adds them.

### 4.2 A filer's report for a quarter: amendments

For each filer (`CIK`) and report period:
1. **start from the original** holdings report;
2. **a restatement** (`AMENDMENTTYPE`'s first kind) replaces it whole;
   the latest restatement, by filing date then amendment number, wins;
3. **a "new holdings" amendment** (its second kind) adds its lines to
   whichever report stands, if it was filed after it;
4. **an amendment without a type** is logged and skipped: the measured
   window had none (section 3), so the line-count guess an earlier draft
   proposed isn't needed.

A filer with two originals for one period (refiled rather than amended)
keeps the later.

**In the measured window:** 91 restatements replaced an original; 115
"new holdings" amendments were added, and 4 dropped as filed before the
restatement; 283 filer-quarters had amendments whose original came in an
earlier window; 8 had two originals.

### 4.3 Quarters and the filing windows

- **Holders are kept by report period,** `PERIODOFREPORT`, gathered from
  every window imported. A window holds whatever was filed in it: mostly
  the quarter before, plus late filings and amendments for older ones.
  In the measured window, 92.5% of filings were for the quarter just
  ended.
- **A quarter is complete once the window after its deadline is in**,
  give or take late filers. The page says, for the quarter shown, "<n>
  of the <m> managers who held it last quarter have filed", so a quarter
  read in mid-November reads as partial.
- **Importing an older window after a newer one** changes nothing that's
  already right: amendments are applied by filing date, whatever order
  the windows came in (section 4.2).

### 4.4 A holding: the lines summed

A filer often reports one security on several lines: one per discretion
and per group of other managers. **A holding is a filer's lines for one
CUSIP and quarter, summed,** kept as three:
- **shares** (`SH` lines with no put or call);
- **puts** and **calls** (lines with `PUTCALL`), in shares of the
  underlying, never added to the shares: an option isn't ownership;
- with, for each, the shares under **sole** discretion, so the page can
  show how much of a total is shared.

`PRN` lines (20,196 of the window's 4.2 million) are principal amounts,
bonds and notes, and are left out: HDS is about owners of a stock.

### 4.5 Shares and value

- **Value is shares times the quarter-end close**, from the store: S3's
  session on or before the period's last day (HMAP's rule), else the
  ticker's stored daily bars. It's one price for every holder, so values
  compare.
- **The filed value is kept beside it.** It's the filer's own number. Its
  unit changed on 2023-01-03 from thousands to dollars, so a filing made
  before that date has its value multiplied by 1,000 on import. Eight
  quarters back from 2026 are all after it.
- **A filer still writing thousands after 2023** shows up as a filed
  value near a thousandth of shares times the close: 273 filers, on
  about 4% of the map's lines in the measured window (section 3). The
  shown value doesn't depend on them.
- **Without a stored close** for the quarter's end, the value is the
  median filer's value over shares for the CUSIP, **marked as filled
  in** (D170, question 2). It equals the close to the cent wherever it
  could be checked, and the store measured had no close near the
  quarter's end for most names (section 3).

### 4.6 The change from the quarter before

For each holder, its shares this quarter against the last:
- **new:** none last quarter, some now;
- **added** or **trimmed:** some in both, more or fewer, by how many and
  what percent;
- **unchanged;**
- **sold out:** some last quarter, none now, **and** the filer has filed
  for this quarter. A filer that hasn't is **not yet filed**: it's listed
  apart, with last quarter's shares, and not counted as selling;
- **reported by another:** the filer filed a notice this quarter
  (section 4.1).

**Splits:** last quarter's shares are multiplied by every split between
the two period ends, from S3's stored splits (`market_store.splits`), so a
2-for-1 split isn't read as everyone doubling their stake. Without a
stored split where the closes say there was one (D57's gap test), the
page warns.

### 4.7 The quarter's figures: holders and the institutional share

- **Holders:** the filers with shares (not only options) in the quarter.
- **The institutional share:** the summed shares over the cover page's
  shares outstanding (`dei:EntityCommonStockSharesOutstanding`, the fact
  dated nearest before the period's end, as DES reads it). It isn't
  capped. It can pass 100% because:
  - a holding under shared discretion can be reported by two managers;
  - lent shares are held by the lender and by the buyer of the borrowed
    shares.
- **The sole-discretion share** is shown beside it, the same sum over
  sole-discretion shares only. It undercounts, as the other overcounts,
  but not by as much: for the map's names, 36% of shares are under sole
  discretion, and the double counting that can be traced is 0.7% of
  shares, a floor (section 3). Both are shown (D170, question 6).
- **Without a cover-page count** (the company's facts not fetched), the
  share isn't shown, and the page names the button: Fetch from SEC on
  Financials.

## 5. Which names: the CUSIP map

- **A 13F names a security by CUSIP**, and D143's map, `cusip_tickers`,
  turns CUSIPs into tickers through OpenFIGI. HMAP fills it from the
  S&P 500's, the Dow's and the eleven sector funds' holdings: about 500
  names (D153 counted 503 tiles).
- **A ticker's CUSIPs are the map's rows for it.** A CUSIP changes with
  some corporate actions (a reverse split, a reorganization), so a ticker
  can have more than one across eight quarters, and its holdings are
  summed over them.
- **The whole 13F universe can't be mapped as it's read:** 27,565
  CUSIPs held in the measured quarter, at OpenFIGI's free 250 a minute,
  is nearly two hours.
- **A name outside the map** gets a page that says so (question 5).
  Ctrl+K's "Fetch fund holdings…" stores any fund's N-PORT (D62) but
  maps nothing today. HDSa maps its CUSIPs as HMAP does (D170), so fetching a
  broad fund's holdings widens HDS to its names.

## 6. What's stored

A schema step (v22, after a backup, D36), with four tables:
- **`thirteenf_filings`:** one row a filing, all filings of the windows
  imported: accession, filer CIK, the manager's name, report period,
  filing date, type, amendment type and number, line count, and whether
  confidential lines were left out. Small: 11,821 filings in the
  measured window, 1.15 MiB.
- **`thirteenf_holdings`:** one row per holding (section 4.4) of a mapped
  CUSIP: period, filer CIK, CUSIP, shares, puts, calls, the sole-discretion
  part of each, the filed value, and the accession it came from: 52.5
  MiB a quarter as listed, 25.8 MiB in section 3's compact layout.
  **It keeps the newest two quarters, in this full layout** (D170,
  question 1): the accession lets a holder's row open its 13F. A new
  quarter's rows replace the oldest's.
- **`thirteenf_totals`:** one row per CUSIP and period, **every CUSIP**,
  mapped or not: the issuer's name and class as filed, holders, summed
  shares, sole-discretion shares, puts and calls: 27,565 rows in the
  measured quarter, 2.0 MiB.
- **`thirteenf_windows`:** each window imported: its name, link, size,
  SHA-256 and when.

**Why totals for every CUSIP:** they make the over-the-quarters card work
for a name mapped later (question 5) without downloading eight windows
again. Only the newest quarter's per-holder table would need its window
again.

## 7. Fetching

- **On request only:** the data sets come quarterly, so nothing runs at
  launch or in the daily run.
- **"Fetch holders"** imports the newest window not yet stored, and the
  one before if the last quarter's holders aren't there, so changes have
  something to compare to: about 200 MiB the first time.
- **"Fetch 8 quarters"** imports the windows back to eight report
  periods, for the totals; per-holder rows stay the newest two quarters'
  (D170): about 730 MiB the first time.
- **One window a task on the worker,** through `StepChain` (D142): read
  the listing page, download the zip to a temporary file through
  `SecClient`'s identity and throttle, read its members as streams, store,
  delete the file. The zip is never kept. Measured, a window's pass
  takes about 10 s at 24 MiB, besides the download (section 3).
- **The CUSIP map isn't refetched** by HDS: it reads what HMAP (and the
  fund holdings, question 5) mapped. A CUSIP mapped after its window was
  read has totals but no per-holder rows until its window is read again;
  the page says so.

## 8. The page, and a read command

**The page, Holders** (Ctrl+K HDS), in the companies area, after Insiders:
- **The header:** the ticker, the quarter (the latest stored, or picked),
  "Fetch holders", "Fetch 8 quarters", and its status.
- **The quarter's figures** (tiles): holders, the institutional share
  with the sole-discretion share, new and sold-out holders, and how
  complete the quarter is (section 4.3).
- **The holders** (a table, or HMAP's treemap by value):
  - each manager's name, shares, value, % of shares outstanding, the
    change in shares and in percent, and its kind (new, added, trimmed,
    unchanged, sold out, not yet filed, reported by another);
  - puts and calls in their own columns, hidden unless asked for;
  - a row opens the filing on EDGAR;
  - a name has a median of 1,235 holders and up to 6,365 (section 3), so
    the table is sorted by value, and the treemap shows the 100 largest
    and the rest as one "Others" tile (D170, question 10).
- **Over the quarters:** holders and the institutional share, a chart and
  a table, from the totals.
- **The caveats** as a reading note (`Note(reading=True)`, D160): who
  files, the 45 days, shared discretion, options apart, value at the
  quarter-end close.
- **Description gets a Holders button**, as it has for FA, EM and the
  rest (D141).
- **What it says when empty,** each message naming its fix, so the guide
  can quote it (D159):
  - no window imported: "No 13F data stored: press Fetch holders";
  - the name not in the map: "<SYM> isn't in the CUSIP map: fetch the
    S&P 500's holdings on the Heatmap, or a fund that holds it with
    Ctrl+K's Fetch fund holdings…";
  - mapped after its window was read: "<SYM> was mapped after this
    quarter was read: press Fetch holders to read it again".

**A read command, `python -m quant_hub.holders`** (question 7): a
ticker's holders for a quarter and its quarters' figures, from the store
only, as text or `--json`, as `timeline` (D148) and `earnings` (D167)
are. It lets the trading routines (`/consider`) read who owns a name.

## 9. The tests

Built on small synthetic data sets (a zip of the seven tables, a few
filings each, made in the test), never the SEC's:
1. **The parse:** every table read, tab-separated UTF-8, dates
   `DD-MON-YYYY`; a header with a column the readme doesn't name is
   accepted, a missing one refused.
2. **Which filings:** holdings and combination reports kept, notices
   counted but lineless.
3. **Amendments:** a restatement replaces, a later one replaces it, a
   "new holdings" amendment adds, one filed before the restatement is
   dropped, and windows imported out of order give the same result.
4. **A holding:** lines summed; puts and calls apart; `PRN` left out;
   the sole part kept.
5. **Value:** a pre-2023 filing's value times 1,000; shares times the
   quarter-end close; without a close, the median filer's price, marked
   as filled in, with the page's words for it.
6. **Changes:** each kind, including not yet filed and reported by
   another; a 2-for-1 split between the quarters reads as unchanged.
7. **The figures:** holders counted with shares only; the institutional
   share over the cover count, past 100% allowed; the sole share.
8. **The map:** a ticker over two CUSIPs summed; an unmapped CUSIP in
   the totals and not in the holdings.
9. **The links** read from a saved copy of the listing page's markup,
   both folders.
10. **The store:** the schema step from v21 with its backup; a window
    imported twice stores once.
11. **The page,** offscreen on an empty store: each empty message, which
    the guide quotes (`tests/test_guide_empty_states.py`), and the page
    within a 1,280 px window.
12. **The guide:** Holders in `guide.AREAS` (D168) with its entry in
    `pages/companies.md`, a row in `data.md`, and HDS in the start page's
    codes; `tests/test_guide.py` fails otherwise.

## 10. The split

- **HDSa, the data:** the provider (listing, download, parse), the rules
  of section 4 in `data/`, the store and schema step, the service, and
  tests 1–10. Nothing on screen.
- **HDSb, the page:** the page, Description's button, the read command,
  the empty states, the guide entry and tests 11–12.

## 11. The answers (approved)

Approved 2026-12-16, all as recommended (D170). Question 8 was settled
before, when the maintainer allowed the download. For the two parts the
recommendations left open, the maintainer took the full layout
(question 1) and the median filer's price, marked as filled in
(question 2).

1. **How much per-holder history to keep.**
   - **Approved:** per-holder rows for the newest **two** quarters
     (enough for the changes), in section 6's full layout, about
     105 MiB; and the per-name totals for all **eight**, 16 MiB. The
     full layout keeps the accession, so a holder's row opens its 13F.
     Quarters before the two can be imported again from the SEC.
   - **The alternatives:** decision 7 as written, per-holder rows for
     eight quarters, about 420 MiB (205 MiB compact); and the compact
     layout, which halves the rows but drops the puts' and calls' sole
     parts and the accession (section 3).
2. **Value.**
   - **Approved:** shares times the quarter-end close, with the filed
     value beside it. Where no close is stored, the median filer's value
     over shares, **marked as filled in**: it equals the close to the
     cent wherever it could be checked (section 3).
   - **The alternative:** the filed value alone, in dollars after 2023,
     as each filer wrote it. 273 filers still write thousands, about 4%
     of the map's lines.
3. **Splits.**
   - **Approved:** last quarter's shares split-adjusted from S3's
     splits.
   - **The alternative:** the shares compared as filed.
4. **Sold out.**
   - **Approved:** only when the filer has filed for the quarter; "not
     yet filed" otherwise.
   - **The alternative:** every missing holder called sold out.
5. **A name outside the map.**
   - **Approved:** the page says so and names the fix, and HDSa maps the
     CUSIPs of every fund Ctrl+K's "Fetch fund holdings…" stores, so a
     broad fund widens the map.
   - **The alternative:** HMAP's funds only.
6. **Shared discretion.**
   - **Approved:** the summed share as it is, with the sole-discretion
     share beside it.
   - **The alternative:** `DFND` and `OTR` lines dropped entirely, which
     undercounts: they're 64% of the map's names' shares. The double
     counting that can be traced is 0.7% of shares, a floor (section 3).
7. **A read command.**
   - **Approved:** `python -m quant_hub.holders`, read only.
   - **The alternative:** the page only.
8. **The download.** Settled before the approval: the maintainer allowed
   it, and section 3 holds what one window measured (2026-12-16).
9. **The split.**
   - **Approved:** two pull requests, HDSa and HDSb.
   - **The alternative:** one.
10. **The treemap with thousands of holders.**
    - **Approved:** the 100 largest holders by value as tiles, and the
      rest as one "Others" tile.
    - **The alternative:** the table alone.

## 12. What stays out

- **Every holding of every security:** about 100 MB zipped a quarter
  (decision 7's alternative). The totals cover every CUSIP instead.
- **Owners below $100 million,** individuals, and short positions: 13F
  doesn't have them. Insiders (INS) and short interest (SI) are their own
  pages.
- **Funds' own holdings,** N-PORT, which HMAP reads for its funds.
- **13D and 13G** (5% holders' own filings): a later milestone if
  wanted; their data is in EDGAR's full-text filings, not a data set.
- **Managers' pages** (all of one manager's holdings): the store keeps
  only the map's names, so a manager's page would be partial.
- **Quarters before the eight:** possible later, from the same data sets
  (values in thousands before 2023, handled by section 4.5).

## 13. Fit with the hard rules

1. **No orders:** HDS reads public filings.
2. **Layering:** the provider in `providers/` (stdlib only), the rules in
   `data/`, the tables in `storage/`, the service in `services/`, the page
   in `gui/`.
3. **The GUI thread:** every download and parse is a worker task, one
   window each, through `StepChain`.
4. **Quant modules:** the rules of section 4 are plain arithmetic, each
   with a test; there's no model.
5. **Do not build ahead:** HDSa, then HDSb, each on the maintainer's go,
   with section 3's download done.
6. **For anyone:** public data; the examples are MSFT and AAPL; nothing
   about one person's holdings.
