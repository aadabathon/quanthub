# Godel's X (Massive's extras): short volume, the free float, peers and IPOs — the design

**Status: approved 2026-12-16 (D171), all as recommended** (section 10).
**Built (D173):** SI's short volume, DES's free float and peers, and the IPO
page; D173 says what the build found and changed (four requests for the
IPOs, the window for upcoming offers, the EDGAR button). X is item 7 of
[godel-priority-4-plan.md](godel-priority-4-plan.md) (D144), the last of
priority 4 on [ROADMAP.md](../ROADMAP.md). The plan sized it small, said
it "can go anywhere in the order", and its decision 9 put IPO in it. Each
milestone is planned in full when it's next, so this is that plan: what
Massive gives, what each page shows, what's stored, the tests and the
questions. It's one pull request, on the maintainer's go (**do not build
ahead**, AGENTS.md hard rule 5). The examples use MSFT and AAPL.

**Checked 2026-12-16:** five calls to Massive for MSFT, with the
maintainer's leave and key, confirmed the fields and sizes, and the
stored cover page settled MSFT's 100.0% free float (section 3). One
check is left before the build: the peers list a day or more apart.

**What X is, from D144:**
- **SI gets the daily short volume** beside the twice-monthly short
  interest, labelled: short volume counts short-sale trades, market
  makers' included, not positions.
- **DES gets Massive's float** beside the filed public float (its
  definition checked here), and Massive's related tickers as peers, each
  opening the Ratio or Overlay page.
- **IPO** (Ctrl+K IPO): Massive's IPOs, upcoming and two years back; how
  each traded over its first day, week and month, from S3's stored days;
  a row opens the filer's prospectus on EDGAR.

Contents:
1. In short
2. What Massive gives (checked 2026-12-16)
3. What the checks showed (2026-12-16)
4. SI: the daily short volume
5. DES: the free float and peers
6. IPO: the page
7. What's stored
8. The guide
9. The tests
10. The questions
11. What stays out
12. Fit with the hard rules

## 1. In short

- **Four endpoints, all on Massive's free plan,** at its 5 calls a
  minute, shared through the one `MassiveClient` (D140): short volume,
  the free float, related tickers and IPOs.
- **Short volume is off-exchange only.** It's FINRA's daily file of short
  sales reported to its trade reporting facilities, so its ratio is short
  volume over the volume reported there, not over the day's whole volume.
  SI shows the ratio with that label, and beside it how much of the day's
  volume was reported off exchange, so the ratio's reach is plain.
- **Massive's float is a free float, not the filed public float.** It
  drops 5% holders, insiders and strategic holders, and is a share count
  with a percent, as of an effective date. The 10-K's public float is the
  dollar value of shares held by non-affiliates, once a year. DES shows
  both, side by side, each with its definition, and derives neither from
  the other.
- **Peers are Massive's related tickers,** "identified through an
  analysis of news coverage and returns data", an unranked list. DES lists
  them; each opens Ratio against the company, and "Overlay all" opens them
  together.
- **IPO is a new page** in the markets area: the offers, their status and
  terms, and how each traded, from S3's stored sessions. A row opens the
  filer's EDGAR filings, prospectus first.
- **Stored, as the rest of Massive's data is:** a schema step with four
  small tables. Fetched on request, from each page's button.
- **One pull request,** about the size of S2's.

## 2. What Massive gives (checked 2026-12-16)

From each endpoint's documentation page on `massive.com/docs`, and the
plan's terms check (D144, section 3).

**Short volume, `GET /stocks/v1/short-volume`:**
- **Per ticker and day:** `short_volume`, `exempt_volume`,
  `non_exempt_volume`, `total_volume`, and `short_volume_ratio`, short
  over total times 100. The venue split names FINRA's facilities: the ADF,
  and the NYSE and Nasdaq (Carteret, Chicago) trade reporting facilities,
  each with its exempt part. The calls confirmed them (section 3).
- **What it covers:** short sales reported to FINRA from off-exchange
  venues and alternative trading systems. The page calls `total_volume`
  the volume "across all venues"; the venues are FINRA's facilities, so
  that's the off-exchange volume. Section 3 confirms it: about 35 to 40%
  of the day's consolidated volume, on the days checked.
- **History:** from 2024-02-06, two years on the free plan; daily.
- **Calls:** `limit` up to 50,000, so a ticker's two years is one call:
  MSFT's was 718 days.

**Free float, `GET /stocks/vX/float`:**
- **Per ticker:** `free_float` (shares), `free_float_percent` (of shares
  outstanding, to two decimals), `effective_date`.
- **The definition:** shares available for public trading, after
  removing strategic and long-term holders: founders, officers, directors
  and employees, controlling and affiliated holders, private equity and
  venture capital, sovereign funds and governments (pensions aside),
  employee plans and trusts, restricted and locked-up shares, cross
  holdings, and **any holder of 5% or more**. Pension funds, mutual funds,
  ETFs and other diversified holders count as float. It can lag ownership
  changes, since it's built from public disclosures.
- **Only the latest,** "updated as needed". Its path is `vX`, the
  prefix Massive gives endpoints not yet versioned, so its shape may
  change. The page doesn't mark it beta.

**Related tickers, `GET /v1/related-companies/{ticker}`:**
- **A list of tickers,** no order or score; updated daily; no history.

**IPOs, `GET /vX/reference/ipos`:**
- **Status:** `rumor`, `pending`, `new` (the listing day), `history`
  after it, `postponed`, `withdrawn`, `direct_listing_process`.
- **The offer:** `lowest_offer_price`, `highest_offer_price`,
  `final_issue_price`, `min_shares_offered`, `max_shares_offered`,
  `total_offer_size`, `shares_outstanding`, `lot_size`, `currency_code`.
- **Dates:** `announced_date`, `listing_date` (the first trading day),
  `last_updated`.
- **Identifiers:** `ticker`, `isin`, `us_code` (the CUSIP),
  `issuer_name`, `security_type`, `security_description`,
  `primary_exchange` (a MIC, such as XNAS).
- **History:** records from 2008-12-11, two years on the free plan;
  daily; up to 1,000 a page. Two years of listings were 681 records, one
  page (section 3).

**The terms** (D144, reread 2026-11-24): personal, non-commercial use,
storing allowed; no sharing, and no training an AI model on the data.
Nothing here changes that.

## 3. What the checks showed (2026-12-16)

With the maintainer's leave, four calls with their `[massive] key`, for
MSFT, spaced at the free plan's rate, and after the approval (D171,
question 8) a fifth, the peers list again, hours after the first. The
float was set against the cover page's share count already in the
store. The replies were read and deleted: nothing of them is in the
repository.
1. **Short volume:**
   - **one call** gave 718 days, 2024-02-06 to 2026-12-15, in date
     order, none repeated;
   - **the fields as documented,** with `ticker` and `date`. The volumes
     can be fractional (a `non_exempt_volume` of 2566489.858156), so
     they're stored as reals;
   - **the ratio** is short over total volume times 100, to two
     decimals, on every day; it ranged from 14.55 to 62.54;
   - **`total_volume` is off exchange:** on the two days S3 had stored,
     it was 34.7% and 40.1% of the day's consolidated volume, and short
     volume was 11.2% and 13.9% of the whole day.
2. **The float:** `free_float` 7,423,966,695 shares, `free_float_percent`
   100.0, `effective_date` 2026-11-04. **Against the filed count:**
   MSFT's cover page dated 2026-10-22
   (`dei:EntityCommonStockSharesOutstanding`, stored by an SEC fetch on
   2026-12-03) gives 7,426,194,552 shares, so the free float is 99.97%
   of it: 2,227,857 shares are left out. MSFT's largest holders are
   diversified fund managers, which Massive counts as float, and its
   insiders hold little, so the 100.0 is near that, rounded or against
   Massive's own count of the date, not an error. It changes no decision
   (question 3).
3. **Related tickers:** ten, unranked, with no score; two of them are
   two share classes of one company. **The second call,** about five
   hours after the first, the same day, returned the same ten in the
   same order. **A day apart** (before the build, D173): a third call on
   2026-12-17 at 03:43 UTC, a later UTC day and 7 h 22 m after the first,
   returned the same ten in the same order.
4. **IPOs:** **one call** (`listing_date.gte` two years back, up to
   1,000) gave 681 records, with no next page:
   - **statuses:** `history` 660, `direct_listing_process` 18, `new` 2,
     `withdrawn` 1. It returned no `rumor`, `pending` or `postponed`
     offer, and no listing date after the day of the call: upcoming
     offers are fetched by status too (section 6);
   - **kinds** (`security_type`): `CS` 367, `SP` 290 (blank-check
     companies, SPACs), `ADRC` 20, `UNIT` 4;
   - **exchanges:** `XNAS` 522, `XNYS` 121, `XASE` 31, `OTCM` 6,
     `TXSE` 1;
   - **keys:** an ISIN on 679; 2 have neither an ISIN nor a CUSIP; one
     ticker appears twice;
   - 9 `history` records have no final price;
   - 431 of the 661 listed tickers are in S3's stored sessions, which
     held two days when checked;
   - **how statuses change over time** (a pending offer becoming new,
     then history) needs fetches some days apart: one call can't show
     it.

## 4. SI: the daily short volume

- **A new card, "Daily short volume (off exchange)":**
  - a chart of the ratio by day, over the window chosen, with the
    twice-monthly short interest's settlement dates marked;
  - beside it, the **off-exchange share**: FINRA's total volume over the
    day's consolidated volume from S3 (or the ticker's stored bars), so a
    40% ratio on 45% of the day's volume reads as what it is;
  - a table: date, short volume, exempt, total off-exchange volume, the
    ratio, the off-exchange share.
- **The label, as D144 asks:** "Short volume counts short-sale trades
  reported to FINRA off exchange, market makers' included. It isn't
  short interest: a short sale can be covered the same day, and a market
  maker's often is." It's a reading note (`Note(reading=True)`, D160).
- **Fetched with SI's "Fetch from Massive",** one more call, which
  holds the two years (718 days for MSFT).
- **Nothing is derived from it** for the desk: a voice on short volume
  would be its own milestone.

## 5. DES: the free float and peers

**The free float:**
- **A row beside the filed public float,** in DES's size card:
  - "Free float (Massive): <shares>, <percent>% of shares outstanding, as
    of <date>";
  - "Public float (filed): $<dollars>, as of <date>" as today (D141).
- **Each with its definition** in its tooltip. They answer different
  questions: the free float, how many shares trade freely; the public
  float, the value of shares not held by affiliates.
- **Neither is derived from the other.** Their definitions differ (a 5%
  holder is float in the filing, not in Massive's), so a gap between them
  is information, not an error.
- **Each fetched value is kept** with its effective date, so a history
  builds up over time, though Massive serves only the latest.
- **From the checks:** MSFT's free float came back as 100.0%, and it's
  99.97% of the filed share count (section 3): its large holders are
  diversified funds, which Massive counts as float.

**Peers:**
- **A "Peers" row** on DES: Massive's related tickers, as links, with
  "from Massive: related through news coverage and returns".
- **A peer opens Ratio** with the company against it (GR1's
  `select_pair`), and **"Overlay all"** opens Overlay with the company and
  its peers, up to Overlay's eight (M1).
- **Kept** with when they were fetched, and fetched again after 30 days.
- **From the calls:** the list can name two share classes of one
  company, as MSFT's did. Two calls hours apart matched; a day apart is
  still to check before the build (section 3).

**Fetched with DES's "Fetch all",** two more calls (about 25 s more at the
free spacing), skipped while the stored ones are fresh: a float less
than a week old, peers less than 30 days old.

## 6. IPO: the page

**The page, IPO** (Ctrl+K IPO), in the markets area, after Movers
(question 5):
- **The rows:** every IPO from two years back and upcoming:
  - ticker, issuer, status, exchange, listing date;
  - the price range and final price, shares offered, offer size;
  - **how it traded,** from S3's stored sessions: the first day's open,
    close and volume, and the change from the final price to the close
    after a day, five sessions and 21 sessions (a week and a month);
  - upcoming rows (rumor, pending) tinted, postponed and withdrawn behind
    a filter.
- **The filters:** status, window (the last month, quarter, year, two
  years), exchange, offer size, and kind (common stock, SPAC, ADR,
  unit): SPACs were 290 of the two years' 681 offers (question 9).
- **A row opens the filer on EDGAR:** the company's filings by its CIK
  from the SEC's ticker map (stored by any SEC fetch, `data.md`'s row), at
  its 424B4 (the final prospectus), else its S-1 or F-1. A filer not yet
  in the map opens EDGAR's company search on its name.
- **A ticker opens DES** (a double-click), as Movers' rows do (D142).
- **"Fetch IPOs":** two calls, a few seconds: two years by listing date
  (681 offers when checked, one page), and the upcoming ones by status
  (rumor, pending, postponed), which the listing-date query didn't
  return (section 3).

**How it traded needs S3's sessions:** a listing day with no stored
session reads "not stored: Backfill two years on Movers". The page says
how many rows lack one.

**Most of the two years will read "not stored" at first:** S3 held two
days of sessions when checked, and how a listing traded needs its first
day and the 21 sessions after. Rows fill in as sessions build up or are
back-filled on Movers.

## 7. What's stored

A schema step, after a backup (D36): v22, or the next free version if
HDSa's step (godel-holders-design.md) lands first. It landed first, so X's
step is v23 (D173). Four tables:
- **`short_volume`:** ticker, day, short, exempt and total volume, the
  ratio as served, when fetched; the volumes as reals, since they can be
  fractional. About 720 rows a ticker for two years (718 for MSFT).
- **`free_floats`:** ticker, effective date, shares, percent, when
  fetched; a row per distinct effective date.
- **`related_tickers`:** ticker, related ticker, when fetched; the list
  replaced on each fetch.
- **`ipos`:** one row per offer, keyed by its ISIN, else its CUSIP, else
  its ticker and issuer (2 of the 681 checked had neither); every field
  above, and when it was last fetched. A fetch replaces each offer's row,
  so a status change updates it (one call couldn't show how often:
  section 3). 681 rows for two years' listings when checked.

Each is a few kilobytes to a few hundred kilobytes.

## 8. The guide

- **IPO's entry,** "## IPO" in `pages/markets.md`, in five parts, with its
  place in `guide.AREAS` (D168) and on the start page with its code;
  `tests/test_guide.py` fails otherwise.
- **SI's and DES's entries** gain the short volume, the free float and
  peers, with their "Shows nothing?" messages quoted
  (`tests/test_guide_empty_states.py`).
- **`data.md`:** rows for short volume, the free float, related tickers
  and IPOs: where each comes from, the button that fetches it, the pages
  that read it, how far back and how fresh.
- **The README's page list** gains IPO.

## 9. The tests

On canned responses, as S2's are, never Massive's live API:
1. **The client:** each endpoint's path and query; a page of results
   parsed; a missing field read as none; fractional volumes kept as
   reals; the ratio as served.
2. **Short volume:** the off-exchange share over S3's volume, and over
   the stored bars without S3; none without either.
3. **The float:** both floats shown with their dates; a second fetch of
   the same effective date stores one row, a new date another.
4. **Peers:** a peer opens Ratio with the pair; "Overlay all" passes at
   most eight.
5. **IPOs:** each status; a pending offer fetched again as new replaces
   its row; how it traded from synthetic sessions (a day, five, 21);
   "not stored" without a session; the EDGAR link with and without a CIK.
6. **The store:** the schema step with its backup.
7. **The pages,** offscreen on an empty store: each empty message names
   its fix and is quoted in the guide; every page within a 1,280 px
   window.
8. **The guide:** IPO in `AREAS` with its entry; F1 on IPO lands
   (`tests/test_guide_f1.py`).

## 10. The answers (approved)

Approved 2026-12-16, all as recommended (D171).

1. **Short volume, stored.**
   - **Approved:** stored, fetched with SI's button, as short interest
     is.
   - **The alternative:** fetched live on each show.
2. **The off-exchange share.**
   - **Approved:** shown beside the ratio. FINRA's volume was 35 to 40%
     of the day's on the days checked (section 3).
   - **The alternative:** the ratio alone, with its label.
3. **The free float.**
   - **Approved:** beside the filed public float, each with its
     definition, neither derived from the other, each fetched value
     kept.
   - **The alternative:** Massive's figure in place of the filed float's
     derived shares.
4. **Peers.**
   - **Approved:** Massive's list on DES, a peer opening Ratio, and
     "Overlay all".
   - **The alternative:** the list without links.
5. **IPO's place.**
   - **Approved:** the markets area, after Movers: it's a market-wide
     list.
   - **The alternative:** the companies area.
6. **How each traded.**
   - **Approved:** from S3's stored sessions, as decision 9 approved,
     with "not stored" where a session is missing. Most of the two years
     will read "not stored" until sessions build up or are back-filled
     (section 6).
   - **The alternative:** each listing's bars fetched from Massive, a
     call per row.
7. **The prospectus.**
   - **Approved:** EDGAR's filings for the filer's CIK, 424B4 first,
     else a name search.
   - **The alternative:** nothing opened.
8. **The checks still open.**
   - **Approved:** both before the build. The float is done: it's 99.97%
     of the filed share count, so its 100.0 isn't an error (section 3).
     The peers list matched a second call hours later; the same check a
     day or more apart is still to make before the build.
   - **The alternative:** both checked at the build.
9. **SPACs on IPO.**
   - **Approved:** shown, with the kind filter to hide them.
   - **The alternative:** hidden unless the filter asks for them.

## 11. What stays out

- **Intraday short sales** and the exchanges' own short volume: FINRA's
  daily file is what's free.
- **A float history before Quant Hub's first fetch:** Massive serves only
  the latest.
- **Ranking peers,** or computing peers from Quant Hub's own returns: a
  possible later, with Overlay and Regression already there.
- **Lock-up expiries and S-1 parsing:** Massive doesn't give the first,
  and the second is a filing reader of its own.
- **A short-volume voice** on the desk: its own milestone, if wanted.

## 12. Fit with the hard rules

1. **No orders:** X reads public data.
2. **Layering:** the client in `providers/massive.py` (stdlib only), the
   tables in `storage/`, the reading in `services/`, the pages in `gui/`.
3. **The GUI thread:** every call is a worker task, spaced by
   `MassiveClient`.
4. **Quant modules:** none; the off-exchange share and the changes after
   listing are plain arithmetic, each with a test.
5. **Do not build ahead:** one pull request, on the maintainer's go.
6. **For anyone:** public data under each user's own key; the examples
   are MSFT and AAPL.
