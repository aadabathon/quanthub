# Companies

The thirteen pages about the companies behind the tickers: Description,
Financials, the Earnings matrix, Earnings, Filings, Filing compare,
Dividends, Short interest, Insiders, Holders, Events, News and Valuation. Each entry has five parts (the
[plan](../../guide-plan.md#3-a-pages-entry)): For, Needs, Using it,
Reading it, Shows nothing?

- **Each page takes a ticker or a CIK.** **Show** reads the store, with
  no network. The page's fetch button fetches first, then shows.
  Valuation's **Load** is the exception: it fetches when no facts are
  stored, or they're a day old.
- **Two sources, two settings.** The SEC, with `[sec] identity`, gives the
  facts, the profiles and filings, the insiders and the 13F holders. Massive, with
  `[massive] key`, gives the dividends, the short interest and the news.
  What's stored shows without either.
- **Ctrl+K opens any of these pages on a company** by its ticker or name:
  "msft fa" is Financials on MSFT
  ([how](../README.md#finding-a-company-or-a-fund)).
- **A ticker needs the SEC's ticker map** to find its company. Every SEC
  fetch stores the map, and a week-old one is fetched again. Until the
  first, Show says the ticker "isn't in the stored SEC ticker map": fetch,
  or type the CIK.
- **Prices come from stored daily bars,** from any source: **Sync** on
  Regression. These pages never fetch bars themselves.
- **"Needs"** links the rows of [data.md](../data.md), which say where
  each kind of data comes from and how it stays fresh.
  [first-run.md](../first-run.md) times each fetch.
- **"Shows nothing?"** quotes each message as the page shows it. They were
  found on 2026-12-04 by opening each page on an empty scratch store, then
  again as each kind of data was added from the test suite's fixtures.
  No fetch reached the network: the fetch buttons were pressed only
  without their settings. A message marked *(from the code)* was read
  there, not seen. Words in angle brackets, like `<SYM>`, stand for what
  changes.

## Description

**Ctrl+K:** `DES`, or its name.

**For:** a company at a glance: its price, valuation, dividends, risk and
six months of insiders' trades, with its SEC profile and size, Massive's
free float and peers, what you've said about it, and a button to each page
beside it.

**Needs:** each card reads its own data, and shows without the rest.
- **Valuation, Size, Profile and the payout ratio:** [companies'
  facts](../data.md#companies-facts) and [profiles and
  filings](../data.md#companies-profiles-and-filings): `[sec] identity`,
  then **Fetch all** on this page.
- **Dividends, and Risk's short interest:** [dividends](../data.md#dividends)
  and [short interest](../data.md#short-interest): `[massive] key`, then
  **Fetch all.** It took 25 s for AAPL's SEC and Massive parts
  ([first-run.md](../first-run.md)).
- **Price, the multiples and the yields:** the ticker's
  [daily bars](../data.md#daily-bars), as quoted: **Sync** on
  Regression.
- **β on SPY:** two years of the ticker's and SPY's daily bars: Sync both
  on Regression, **Back** 2Y.
- **Insiders:** [insiders' filings](../data.md#insiders-filings): **Fetch
  insiders** on the Insiders page. Fetch all doesn't fetch them.
- **What you've said:** nothing to fetch. It reads [your
  alerts](../data.md#alerts) and [your
  decisions](../data.md#desk-snapshots-and-decisions).
- **The free float and peers:** [free floats](../data.md#free-floats) and
  [peers](../data.md#peers): `[massive] key`, then **Fetch all**, which
  fetches them again when the free float is a week old and the peers 30
  days old.
- **A peer's Ratio, and Overlay all:** each ticker's
  [daily bars](../data.md#daily-bars): **Sync** on Regression.

**Using it:**
- **Ticker or CIK,** then **Show** (the store) or **Fetch all** (the SEC
  and Massive first; Massive spaces its calls, so about half a minute).
- **Open:** this company on Financials, the Earnings matrix, Dividends,
  Short interest, Filings, Insiders, Holders, Chart (once its daily bars
  are stored), Prices or Regression (the ticker on SPY). **Latest 10-K** opens it on EDGAR: its Item 1 is the business
  overview.
- **Peers:** a peer opens Ratio with this company over it. **Overlay
  all** opens Overlay with the company and its peers, up to eight.
- **What you've said:** hover a row for all of it, and click it to open
  Alerts or the Desk, where it's kept. Nothing can be changed here.
- Hover a figure for its source, or why it's missing.

**Reading it:**
- **Price:** the last close, the 52-week high and low, and the 1-year
  change, on the closes as quoted, with a year's chart.
- **What you've said:** your alerts on this stock, ended ones too, and the
  decisions that trade it, or an option on it, or make a claim on it. Each
  has its day, who decided, your words, and how it stands now. A decision
  about the whole book isn't here. "was due" means the claim's day has
  passed; the Desk's record has its score.
- **Valuation:** the Earnings matrix's "Last 4Q" column: the last four
  quarters at the last close. It's all "—" when no share count can be used,
  as for BRK.B: [Earnings matrix](#earnings-matrix) says when.
- **Dividends:** the yields, the frequency and the dates, as on
  Dividends. The payout ratio is the last four quarters' dividends paid
  over their net income.
- **Risk:** β on SPY from two years of weekly returns on adjusted closes,
  with its Newey–West error; the Blume-adjusted β; R². Then the latest
  short interest, as a share of the cover page's shares outstanding, and
  days to cover. There's no share when the newest count is over 200 days
  older (as for a company with two classes of shares, like BRK.B), or comes
  from a foreign company's 20-F.
- **Insiders:** six months of open-market purchases and sales, counted
  as on Insiders.
- **Size:** the cover page's shares outstanding and public float, as
  filed, each with its date. **Shares as of** can be years back for a
  company that counts each class of its shares: the SEC's data leaves those
  counts out, and BRK.B's newest is class A's alone, from 2011. Float shares are the float over the close on its date, so
  approximate. Then Massive's **free float**: the shares that trade
  freely, leaving out insiders, strategic and long-term holders, and
  anyone holding 5% or more, with its percent of shares outstanding and
  its date. The public float is the dollar value of shares held by
  non-affiliates, so a 5% holder that isn't an affiliate is in it and not
  in the free float. Neither is derived from the other, and a gap between
  them is information. MSFT's free float was 99.97% of its filed count,
  which Massive served as 100.0%.
- **Peers:** Massive's related tickers, "identified through an analysis
  of news coverage and returns data", unranked. They can name two share
  classes of one company.
- **Not shown:** what no free source gives, and why.
- How and why: [D141](../../../DECISIONS.md#d141--the-description-page-des-a-company-at-a-glance-2026-12-02),
  [`data/description.py`](../../../quant_hub/data/description.py) and
  [`services/description.py`](../../../quant_hub/services/description.py).

**Shows nothing?** Each card says why in its subtitle, and hovering a
"—" says it again.
- "No company yet" / "Enter a ticker or CIK on the right.": enter one.
- "Nothing yet. Set an alert, or record a decision." *(from the code)*, on
  What you've said: you have no alert on this stock and no decision about
  it. Set one on Alerts, or record one on the Desk.
- "`<SYM>` isn't in the stored SEC ticker map: press Fetch all, or use the
  CIK": on Valuation, Size and Insiders. Press **Fetch all**, which stores
  the map, or type the CIK.
- "no SEC filings stored for `<SYM>`: press Fetch all" (Valuation) and
  "No SEC filing index stored for `<SYM>`: press Fetch all" (Profile):
  press it; it fetches both.
- "no stored daily closes for `<SYM>`: sync them on the Regression page",
  with "No stored closes" on the chart: **Sync** the ticker on
  Regression. The multiples say "Missing. No stored close for the date".
- "No β", hovering "No stored daily bars for `<SYM>`: sync them on the
  Regression page" or "SPY isn't stored: sync it on the Regression page":
  sync what it names.
- "… β needs two years of weekly returns (sync more history on the
  Regression page)" *(from the code)*: fewer than 60 weeks are stored.
  Sync **Back** 2Y.
- "no dividends stored for `<SYM>`: press Fetch all", and hovering Risk's
  short interest, "No short interest stored for `<SYM>`: press Fetch
  all": press it; it fetches both.
- "Open market, 6 months · none stored", hovering "No insider filings
  stored: press Fetch insiders on INS": press **Fetch insiders** on the
  Insiders page.
- "No public float in the stored facts: Fetch all adds it, if the filer
  tags it" *(from the code)*: Fetch all; some filers don't tag it.
- "no ticker for this company: look it up by ticker" *(from the code)*: a
  CIK whose ticker isn't known. Dividends, short interest, the free float,
  peers, the closes and β are kept by ticker, so type the ticker.
- Hovering Free float "No free float stored for `<SYM>`: press Fetch
  all", and on Peers "No peers stored for `<SYM>`: press Fetch all": press
  it. "Massive has no free float for `<SYM>`" or "Massive lists no related
  tickers for `<SYM>`" *(from the code)*: Massive has none for it.
- After a peer or Overlay all: Ratio says "`<SYM>` isn't stored: sync its
  daily bars on the Regression page", and Overlay ends its status with
  "not stored, so left out: `<SYM>` (sync their daily bars on the
  Regression page)" *(from the code)*: **Sync** them on Regression.
- "Fetching: the SEC part needs [sec] identity = "Your Name
  you@example.com"; the Massive part needs [massive] key = "…" (free at
  massive.com), in settings.toml, then a restart. What's stored shows
  without them.": the note while either is missing.
- **Fetch all without them:** the SEC's cards say "set [sec] identity =
  "Your Name you@example.com" in settings.toml, then restart: the SEC
  asks programs that download its filings to say who is asking". With
  facts stored, the note says "SEC facts: refresh failed (`<reason>`);
  serving the copy fetched `<date>`." With dividends stored and no key,
  it says "Dividends: not fetched: set [massive] key …" *(from the
  code)*.

## Financials

**Ctrl+K:** `FA`, or its name.

**For:** a company's income statement, balance sheet and cash flow from
its SEC filings, quarterly or yearly, every cell traced to the facts
behind it.

**Needs:** [companies' facts](../data.md#companies-facts):
`[sec] identity`, then **Fetch from SEC** on this page. It took 0.4 s for
MSFT ([first-run.md](../first-run.md)). Facts fetched on the Earnings
matrix, Description or Valuation serve here too.

**Using it:**
- **Ticker or CIK,** then **Show** (the store) or **Fetch from SEC** (the
  SEC first).
- **Income statement, Balance sheet** or **Cash flow;** **Quarterly**
  (the last 12 quarters) or **Yearly** (the last 10 years).
- **Hover any cell** for the facts behind it: the concept, period, value,
  form, filing date and accession, or why it's missing.
- **Export CSV…** writes the statement shown; **Export JSON…** adds every
  cell's provenance.

**Reading it:**
- **Values are as filed,** in millions of the filing's currency; EPS in
  the currency, share counts in millions. Payments (capex, dividends,
  buybacks, debt repaid) show as outflows, negative.
- **Lighter cells are derived or computed.** A quarter the company didn't
  report alone comes from its year-to-date figures (Q2 = half − Q1, Q4 =
  year − nine months), and only from figures restated together. "—" is
  missing; hover for why.
- **TTM,** on the quarterly flow statements, is the last four quarters.
- **Ratios** under the statement: the gross, operating and net margins,
  and revenue growth year over year, each computed from the lines above.
- How and why: [D135](../../../DECISIONS.md#d135--financial-statements-from-sec-facts-quarters-across-restatements-2026-12-01) and [D136](../../../DECISIONS.md#d136--the-financials-page-fa-three-statements-every-cell-traced-2026-12-02),
  [`data/statements.py`](../../../quant_hub/data/statements.py).

**Shows nothing?**
- "No company yet" / "Enter a ticker or CIK on the right.": enter one.
- "Couldn't show the statements", with the reason:
  - "`<SYM>` isn't in the stored SEC ticker map: Fetch from SEC updates
    it, or use the CIK": press **Fetch from SEC**, or type the CIK.
  - "no SEC filings stored for `<SYM>`: press Fetch from SEC": press it.
  - Pressing Fetch from SEC without the identity: "set [sec] identity =
    "Your Name you@example.com" in settings.toml, then restart: the SEC
    asks programs that download its filings to say who is asking". Add
    it, then restart.
- "Fetching filings needs your SEC identity: add [sec] identity = "Your
  Name you@example.com" to settings.toml and restart. Stored filings show
  without it.": the note while the identity is missing.
- "refresh failed (`<reason>`); serving the copy fetched `<date>`": the
  fetch failed, and the page shows the stored facts.
- "the facts stored on `<date>` hold only what the DCF reads: Fetch from
  SEC to fill the statements" *(from the code)*: facts Valuation stored
  before the statements existed. Fetch from SEC.
- "No quarterly statements" or "No yearly statements", with the reason
  *(from the code)*: the stored facts have no period for that view.
- **A failed lookup leaves the last company's subtitle:** after "Couldn't
  show the statements", the card above it still names the company shown
  before.

## Earnings matrix

**Ctrl+K:** `EM`, or its name.

**For:** one line of the statements by quarter and fiscal year, its
growth, and the trailing multiples at the stored closes.

**Needs:**
- [Companies' facts](../data.md#companies-facts): `[sec] identity`,
  then **Fetch from SEC** on this page or on Financials.
- **For the multiples,** the ticker's [daily bars](../data.md#daily-bars),
  as quoted: **Sync** on Regression. The past years' multiples need a
  close at each year's end, so sync as far back as the years you want.

**Using it:**
- **Ticker or CIK,** then **Show** or **Fetch from SEC,** as on
  Financials.
- **The metric** (revenue, EBITDA, net income, EPS, the balance-sheet
  totals, the cash flows and more), **Values** or **Growth**, and growth
  **YoY** (year over year) or **PoP** (period over period).
- **Hover any cell** for its provenance. **Export CSV…** writes the
  matrix shown; **Export JSON…** writes everything, with provenance.

**Reading it:**
- **The matrix:** Q1 to Q4 and the year as rows, the last six fiscal years
  as columns, latest first. Quarters are as Financials shows them; the
  year is the year's own figure; a balance-sheet line's year is its
  year-end balance.
- **Growth** is x ÷ base − 1. From a zero or negative base it's "n/m".
- **The chart:** the metric's quarters over time. A missing quarter is a
  gap.
- **The multiples:** market cap (the close × the shares outstanding) and
  enterprise value (market cap + debt − cash −
  short-term investments), then P/E, P/S, P/B, P/CF, EV/EBITDA,
  EV/Sales, EV/CF, EV/FCF and the dividend yield. "Last 4Q" is at the
  latest stored close over the last four quarters; each past year is at
  its year-end close. There are no forward estimates.
- **The shares outstanding** are the cover page's newest count, if it's at
  most 200 days older than the close, or for a past year its 10-K's. Without
  one, the weighted-average diluted shares stand in, and hovering the market
  cap says so. A company that counts each class of its shares has only an old
  count in the SEC's data, or none.
- **No market cap, so no multiples ("—"),** when neither can be used:
  - the diluted shares are filed by class too, as BRK.B's are;
  - the latest quarter is the fiscal year's fourth, for which filings give
    no diluted shares, and there's no recent count;
  - the company files a 20-F. It counts ordinary shares, and what trades here
    is often an ADR that holds several. Some 20-F companies' own shares trade
    here, and they have none either: the SEC's data doesn't tell them apart.
- How and why: [D138](../../../DECISIONS.md#d138--the-earnings-matrix-em-one-metric-by-quarter-and-year-its-growth-trailing-multiples-2026-12-02),
  [`data/earnings_matrix.py`](../../../quant_hub/data/earnings_matrix.py).

**Shows nothing?**
- "No company yet" / "Enter a ticker or CIK on the right.": enter one.
- "Fetching filings needs your SEC identity: add [sec] identity = "Your
  Name you@example.com" to settings.toml and restart. Stored filings show
  without it.": the note while the identity is missing, as on Financials.
  Add it, then restart.
- "Couldn't build the matrix", with the reason, the same as Financials':
  the ticker isn't in the stored map, no filings are stored, or the
  identity is missing. Do as there.
- "No stored daily closes for `<SYM>`: sync them on the Regression page
  for the multiples.": the matrix shows, and the multiples are "—".
  **Sync** the ticker on Regression. Hovering a multiple says "Missing.
  No stored close for the date".
- Hovering a market cap or a multiple says "No share count: …" *(from the
  code)*: no count can be used, and the rest says why. If the newest is too
  old because the filings haven't been fetched lately, **Fetch from SEC**.
- "Refresh failed (`<reason>`); serving the copy fetched `<date>`.": as
  on Financials.
- "No fiscal years", with the reason *(from the code)*: the stored facts
  have no fiscal year for the matrix.

## Earnings

**Ctrl+K:** `ER`, `ERN`, or its name.

**For:** a company's results releases (its results 8-Ks), the stock's
reaction to each, the quarter each reports, and the move the options
price for the next one. Godel's ERN has estimates and beats; no free
source has estimates, so this is ERN without them.

**Needs:** for the company, what it reads from the store:
- its [filing index](../data.md#companies-profiles-and-filings), whose
  results 8-Ks are the releases, and its
  [facts](../data.md#companies-facts) for each quarter's revenue and EPS:
  `[sec] identity`;
- its and SPY's [daily bars](../data.md#daily-bars), for the moves;
- its [option-chain snapshots](../data.md#option-chain-snapshots), for the
  priced moves: `[ibkr]` with TWS;
- its [dividends](../data.md#dividends), for an ex-date between the
  expiries (optional).

**Fetch** on this page fetches the filing index and the facts. The bars
come from **Sync** on Regression, and the chains from the Volatility
Lab, the daily collection, or this page's **Fetch the release's chain**.

**Using it:**
- **Ticker or CIK,** then **Show** (the store) or **Fetch.** A fetch runs
  in steps, with its progress under the buttons; **Stop** stops after the
  step running now.
- **Fetch the release's chain** (IBKR on, TWS connected) saves a chain
  with the expiries right after the next release: the first on or after
  its reacting session, the next weeklies, and those past the estimate's
  week of margin.
- **Announced date** and **Session,** then **Use the date:** the date the
  company announced replaces the estimate, for this page and for the daily
  collection. Empty, it goes back to the estimate; so does a date whose
  release is out, or more than 7 days past. Typed dates are kept with
  the page, not in the store.
- **Double-click a release** (or **Open on EDGAR**): its 8-K on EDGAR.
- `py -3.12 -m quant_hub.earnings MSFT` prints the same figures
  ([commands.md](../commands.md#earnings)).

**Reading it:**
- **A release** is a results 8-K (item 2.02). Its acceptance time in New
  York says which session reacts: before 09:30 that day's, after 16:00
  the next. The table shows the session it was seen in.
- **The move** is the reacting session's close against the one before:
  adjusted closes where stored, so an ex-dividend isn't a fall. **Against
  SPY** subtracts SPY's move that session.
- **The quarter** is the latest that ended before the release.
  Revenue and diluted EPS come with their change from the same quarter a
  year before. A `*` marks a derived figure: the year less three quarters.
  The fourth quarter's EPS is "—": a 10-K reports the year's.
- **The priced move** is one standard deviation of the reaction day's
  move, read from two expiries after the release. Their variance in excess
  of the ordinary days' is the release's own; one ordinary day is added
  back, since the move is close to close (Dubinsky, Johannes, Kaeck and
  Seeger, 2019).
  - **It's what the options price,** not a forecast. Past studies found
    it above the moves that followed, on average.
  - **The model-free reading leads:** each expiry's variance is the
    VIX-style sum of its quotes. Past the last quotes, the strikes
    without a bid are filled at the outermost strikes' implied vol
    (Jiang and Tian 2005).
    - **Fill** says how much of each expiry's variance comes from that
      fill. A large share means the number leans on it. A fat tail past
      the quotes makes it read low.
    - **At the money** is the paper's own reading. It's exact only when
      the move is bell-shaped. Higher than model-free means the options
      price a move either way; lower, a fat tail. It leads only when the
      quotes can't make a sum at both expiries.
  - **The band** is the same reading at the bids and the asks.
- **The straddle** is the move to the first expiry that the market quotes
  ("the implied move"). It includes the ordinary days before that expiry,
  so it's above the release's own expected move.
- **Ordinary days** is the vol the options price for the sessions without
  a release, a year's worth.
- **Next release:** the date the company announced, if typed, else EVT's
  estimate: last year's results 8-K plus 52 weeks. For an estimate, the
  first expiry is the first a week past it, since 96% of releases come
  within 7 days of the estimate.
- **A past release** is priced from the newest chain stored before it,
  within 5 sessions.
- **History:**
  - the mean absolute move, the root mean square and the largest;
  - priced against moved, both as root mean squares;
  - how wide the sample leaves them. With eight releases (two years), the
    root mean square is within ×0.58–1.39 of the truth 90% of the time.
- **Not stored** names what the company lacks, and the fetch that fills
  it.
- How and why:
  - the design, [godel-er-design.md](../../godel-er-design.md);
  - [D164](../../../DECISIONS.md#d164--er-earnings-designed-the-priced-move-from-two-expiries-after-the-release-and-the-reactions-2026-12-09)
    to D167;
  - [`models/earnings_move.py`](../../../quant_hub/models/earnings_move.py)
    and [`data/earnings.py`](../../../quant_hub/data/earnings.py).

**Shows nothing?**
- "No company yet" / "Enter a ticker or CIK on the right.": enter one.
  "Enter a ticker or CIK." says the same after **Show** with none.
- "No reactions yet" / "They need the releases and the stored closes.":
  the moves need both. **Not stored** says which is missing.
- "Fetching needs [sec] identity = "Your Name you@example.com" in
  settings.toml (then restart). What's stored shows either way.": add the
  identity to fetch the index and the facts.
- "Fetch the release's chain needs IBKR on in settings.toml and TWS
  connected; stored chains show either way.": turn IBKR on to fetch
  chains here. A stored chain still prices.
- "No results releases stored" / "Fetch reads the company's SEC filing
  index." and "`<SYM>`: no results releases stored": press **Fetch.**
- "No next release" / "It's estimated from a results release a year back:
  Fetch, or type the announced date.": fewer than a year of releases is
  stored; fetch, or type the date.
- **Not stored** names each gap, such as:
  - "no SEC filing index stored: Fetch (needs [sec] identity)";
  - "no stored daily closes for `<SYM>`: sync them on the Regression
    page", and "(for the move against it)" when it's SPY's;
  - "no statements stored: Fetch (or Fetch from SEC on Financials)";
  - "no option chain stored: Fetch & fit on the Volatility Lab with TWS
    connected, or add it to [collect] chains".
- **Next release** may say:
  - "The quotes price no release before `<date>`: is the date right?":
    the first expiry's variance is below its ordinary days'. Either the
    release comes after it, or the quotes are noisy;
  - "The two expiries' quotes put less variance in the later one, so they
    can't separate the release from the ordinary days. Nothing is
    shown.";
  - "At the mid prices the later expiry carries less variance; inside the
    quotes' spread it needn't. Read it loosely.";
  - "no stored expiry on or after `<date>`" or "no stored expiry 4 sessions
    after `<date>`": the chain lacks the expiries after the release.
    **Fetch the release's chain**;
  - "the newest chain is after the release";
  - "the newest chain is from before the last release (`<date>`), so it
    prices that one too: fetch a newer chain": its expiries hold both
    releases' moves. **Fetch the release's chain**;
  - "The quotes can't make a model-free sum at both expiries, so the
    at-the-money reading leads.": one expiry lacks two-sided puts at or
    below the forward.
- A past release's **Priced** is "—" when there was "no chain in the week
  before" it (in its tooltip).
- "Not a date: `<text>` (YYYY-MM-DD)": type the date as 2027-01-27.
- "The chain wasn't fetched: `<reason>`": TWS isn't connected, or
  "no next release to fetch the chain for: type its date".
- "Fetching from the SEC: Couldn't start: fetching needs [sec] identity in
  settings.toml (then restart)": add the identity.

## Filings

**Ctrl+K:** `CF`, or its name.

**For:** a company's SEC profile and every filing it has made, latest
first, each one a double-click from EDGAR.

**Needs:** [companies' profiles and
filings](../data.md#companies-profiles-and-filings): `[sec] identity`,
then **Fetch from SEC** on this page. It took 0.4 s for MSFT's 4,550
filings ([first-run.md](../first-run.md)). **Fetch all** on Description,
**Fetch insiders** on Insiders and **Fetch** on Events store the same
index.

**Using it:**
- **Ticker or CIK,** then **Show** (the store) or **Fetch from SEC** (the
  SEC first).
- **Filter,** applied as you choose: **Forms** (annual and quarterly,
  current reports, proxies, insiders and holders, registrations and
  offerings, other), **Form contains** (such as `10-K`), and **Filed in
  the last** (1, 5 or 10 years).
- **Double-click a filing,** or **Open on EDGAR**, for its main document;
  **Open the index** lists every document in it.
- **Compare** opens [Filing compare](#filing-compare) on the 10-K or 10-Q
  selected.
- **Export CSV…** writes the filings shown, with their EDGAR addresses.

**Reading it:**
- **The profile:** name, CIK, entity type and filer category; tickers,
  exchanges and the SIC sector; fiscal-year end, state of incorporation
  and EIN; address, phone and website; and former names.
- **Each filing:** its date, form, what it is (an 8-K by its items'
  names), the period or event date, its size and whether it has XBRL.
- How and why: [D139](../../../DECISIONS.md#d139--sec-profiles-and-filing-indexes-in-the-store-and-the-filings-page-cf-2026-12-02),
  [`data/filings.py`](../../../quant_hub/data/filings.py).

**Shows nothing?**
- "No company yet" / "Enter a ticker or CIK on the right.": enter one.
- "Couldn't show the filings", with the reason:
  - "`<SYM>` isn't in the stored SEC ticker map: Fetch from SEC updates
    it, or use the CIK": press **Fetch from SEC**, or type the CIK.
  - "no SEC filing index stored for `<SYM>`: press Fetch from SEC": press
    it.
  - Pressing Fetch from SEC without the identity: "set [sec] identity =
    "Your Name you@example.com" in settings.toml, then restart: the SEC
    asks programs that download its filings to say who is asking".
- "Fetching filings needs your SEC identity: add [sec] identity = "Your
  Name you@example.com" to settings.toml and restart. A stored index
  shows without it.": the note while the identity is missing.
- "refresh failed (`<reason>`); serving the copy fetched `<date>`"
  *(from the code)*: the fetch failed, and the page shows the stored
  index.

## Filing compare

**Ctrl+K:** `FC`, or its name.

**For:** what a company's 10-K changed against last year's, or its 10-Q
against last quarter's: each paragraph added, dropped or reworded.

**Needs:** [reports' text](../data.md#reports-text) and the company's
[filing index](../data.md#companies-profiles-and-filings): `[sec]
identity`, then **Fetch from SEC** on this page. It took 5 s for MSFT's five
reports.

**Using it:**
- **Ticker or CIK,** then **Show** (the store) or **Fetch from SEC** (the
  index, then the reports that aren't stored). **Stop** ends a fetch after
  the report it's on.
- **Report:** the newest first; pick an older one to compare that. **Compare**
  on [Filings](#filings) opens the one selected there.
- **Click a change** to read it below: the new words underlined, and the old
  text with its dropped words struck through. **In context** adds the
  paragraphs around it.
- **Click a section** to narrow the list, and **All sections** to widen it.
  **Most changed** or **As filed** orders it.
- **Click a count** under Counted, not listed, to read its sentences.
- **Open on SEC.gov** opens the report, at the section when its contents
  table links to it.

**Reading it:**
- **Words:** `+35 −12` is 35 words added and 12 dropped. Most changed comes
  first, which is a rough guide to what matters and no more.
- **Sections:** how many paragraphs changed in each. "not found", in amber,
  means the program missed its heading. Its text is still compared, under
  the section before it.
- **Counted, not listed:** sentences where only a figure or a date changed,
  that moved, that were cut differently, or that an earlier report already
  said. The figures that moved outside the accounts, such as a headcount,
  have a row of their own.
- **A 10-Q is checked against three reports:** last quarter's, the same
  quarter's a year ago and the last 10-K, so what comes back each season
  isn't listed as new.
- **It compares words, not tables,** and doesn't say what a change means.
  Amendments (10-K/A, 10-Q/A) are named and not compared.
- How and why: [D196](../../../DECISIONS.md#d196--filing-compare-what-a-companys-newest-report-changed-fc-2026-12-25),
  [`data/filing_compare.py`](../../../quant_hub/data/filing_compare.py).

**Shows nothing?**
- "No company yet" / "Enter a ticker or CIK on the right.": enter one.
- "Nothing to compare yet", with the reason:
  - "`<SYM>` isn't in the stored SEC ticker map: Fetch from SEC updates
    it, or use the CIK": press **Fetch from SEC**, or type the CIK.
  - "no SEC filing index stored for `<SYM>`: press Fetch from SEC": press
    it.
  - "the text of `<SYM>`'s `<reports>` isn't stored: press Fetch from
    SEC": press it.
  - "`<company>` has filed no 10-K or 10-Q" *(from the code)*: a fund, or a
    foreign company that files a 20-F, which isn't compared.
  - "no earlier report under this filer" *(from the code)*: its first
    report, or an earlier one is under another CIK.
  - "Fetching `<SYM>`: Stopped at" or "Finished, but" *(from the code)*:
    the fetch failed, with the reason. What was stored is compared if it's
    enough, and the reason shows under Company.
- "No paragraph changed", or "No paragraph changed in `<section>`" /
  "Sentences where only a figure or a date changed are under Counted, not
  listed.": nothing to list there. Click **All sections**.
- "Fetching reports needs your SEC identity: add [sec] identity = "Your
  Name you@example.com" to settings.toml and restart. Stored reports show
  without it.": the note while the identity is missing.
- "The `<reports>` isn't stored, so more may show as new than is. Fetch from
  SEC gets what can be read." *(from the code)*: the note when a 10-Q is
  missing one of the two reports it's also checked against.

## Dividends

**Ctrl+K:** `DVD`, or its name.

**For:** a stock's dividend history, its yields and its growth.

**Needs:**
- [Dividends](../data.md#dividends): `[massive] key`, then **Fetch from
  Massive** on this page. It took 12 s for MSFT
  ([first-run.md](../first-run.md)). **Fetch all** on Description and
  **Fetch** on Events store the same records.
- **For the yields, the last close and the chart,** the ticker's
  [daily bars](../data.md#daily-bars), as quoted: **Sync** on
  Regression.

**Using it:**
- **Ticker,** then **Show** (the store) or **Fetch from Massive** (Massive
  first).
- Hover a figure for what it's made of, or why it's missing.

**Reading it:**
- **Amounts are cash per share.** The figures use each one on today's
  split scale, the scale of the closes as quoted.
- **The 12-month yield** is every dividend gone ex in the last 365 days
  over the last close. **The indicated yield** is the latest regular
  dividend times its payments a year, over the same close.
- **Growth,** over 1 and 3 years, compares regular dividends only. A rate
  needs its base year inside the span the fetches covered, which starts
  at the earliest dividend Massive served, or two years back if that's
  later (D162). Massive served MSFT's from 2004 on 2026-12-04 (D154), so
  both rates show. A store fetched before D162 reads the same way, with
  no fetch again. The header says "covering from `<date>`".
- **The chart:** the 12-month yield and the trailing dividends per share,
  at each month's last close.
- **The history,** latest first: the ex, declaration, record and pay
  dates, the amount as declared and on today's split scale where a split
  changed it, the currency, the type (any but recurring in lighter
  ink) and the frequency.
- How and why: [D140](../../../DECISIONS.md#d140--dividends-and-short-interest-from-massive-kept-the-dvd-and-si-pages-2026-12-02),
  [`data/dividends.py`](../../../quant_hub/data/dividends.py).

**Shows nothing?**
- "No ticker yet" / "Enter a ticker on the right.": enter one.
- "Couldn't show the dividends", with "no dividends stored for `<SYM>`:
  press Fetch from Massive": press it.
- Pressing Fetch from Massive without the key: "set [massive] key = "…"
  in settings.toml (a free key from massive.com) and restart to fetch".
- "Fetching needs a Massive key: add [massive] key = "…" to settings.toml
  (free at massive.com) and restart. Stored dividends show without it.":
  the note while the key is missing.
- "No yield to chart" / "no stored daily closes for `<SYM>`: sync them on
  the Regression page": the history shows, and the yields and the last
  close are "—" ("no stored close"). **Sync** the ticker on Regression.
- "No yield to chart" / "The stored history doesn't cover a whole year
  yet." *(from the code)*: fetch again in time; the store keeps every
  record.
- "No dividends for `<SYM>`" / "None in the stored data, which covers
  from `<date>`." *(from the code)*: Massive has none for it in that
  span.
- 3-year growth "—", "needs dividends back to `<date>`; the stored
  history covers from `<date>`": the base year is before what the fetches
  covered.

## Short interest

**Ctrl+K:** `SI`, or its name.

**For:** a stock's short interest over time, from FINRA's twice-monthly
reports, with days to cover; and its daily short volume off exchange.

**Needs:**
- [Short interest](../data.md#short-interest): `[massive] key`, then
  **Fetch from Massive** on this page. It took 13 s for MSFT
  ([first-run.md](../first-run.md)). **Fetch all** on Description and
  **Fetch** on Events store the same reports.
- **For each report's close,** the ticker's
  [daily bars](../data.md#daily-bars), as quoted: **Sync** on
  Regression.
- **The daily short volume:** [short volume](../data.md#short-volume):
  the same **Fetch from Massive**, one more request for the two years. For
  its off-exchange share, the day's volume from [every US stock's
  day](../data.md#every-us-stocks-day) (Movers), else the ticker's daily
  bars.

**Using it:**
- **Ticker,** then **Show** (the store) or **Fetch from Massive** (Massive
  first).
- **The short volume's window:** 3M, 6M, 1Y or 2Y.
- Hover the charts for each date's values.

**Reading it:**
- **Short interest** is the shares sold short and not yet covered, as of
  a settlement date, collected by FINRA from broker-dealers twice a month.
- **Days to cover** is short interest over the period's average daily
  volume: how many days of ordinary trading buying them back would take.
- **The latest report:** shares short, the change since the report
  before, days to cover, average daily volume and the settlement date.
- **The chart,** by settlement date: shares short, days to cover, and the
  stored close on or before each date. **The reports,** latest first,
  with each one's change.
- **The history** starts at the earliest report Massive served: MSFT's
  from 2017, on 2026-12-04 (D162).
- **Daily short volume** is FINRA's daily file of short sales reported
  off exchange, market makers' included. It isn't short interest: a short
  sale can be covered the same day, and a market maker's often is, so it
  counts trades, not positions.
- **The ratio** is short volume over the volume reported off exchange
  (the table's **FINRA total**), as served, not over the day's. **The off-exchange share** is that
  volume over the day's: MSFT's was 35% and 40% on two December days.
  Their product, **short, of the day,** is short sales as a share of the
  whole day. The chart's dotted lines are the reports' settlement dates.
- How: [D173](../../../DECISIONS.md#d173--x-massives-extras-built-daily-short-volume-on-si-the-free-float-and-peers-on-des-and-the-ipo-page-2026-12-16),
  [`data/short_volume.py`](../../../quant_hub/data/short_volume.py).
- How and why: [D140](../../../DECISIONS.md#d140--dividends-and-short-interest-from-massive-kept-the-dvd-and-si-pages-2026-12-02),
  [`data/short_interest.py`](../../../quant_hub/data/short_interest.py).

**Shows nothing?**
- "No ticker yet" / "Enter a ticker on the right.": enter one.
- "Couldn't show the short interest", with "no short interest stored for
  `<SYM>`: press Fetch from Massive": press it.
- Pressing Fetch from Massive without the key: "set [massive] key = "…"
  in settings.toml (a free key from massive.com) and restart to fetch".
- "Fetching needs a Massive key: add [massive] key = "…" to settings.toml
  (free at massive.com) and restart. Stored reports show without it.":
  the note while the key is missing.
- "No stored daily closes for `<SYM>`: sync them on the Regression
  page.": the reports show, and Close is "—". **Sync** the ticker on
  Regression.
- "No short interest for `<SYM>`" / "None in the stored reports." *(from
  the code)*: Massive has none for it.
- The short volume: "Couldn't show the short volume", with "no short
  volume stored for `<SYM>`: press Fetch from Massive": press it. "No
  short volume for `<SYM>`" / "Massive served no days for it." *(from the
  code)*: Massive has none for it.
- "The day's volume from S3's stored sessions for `<n>` days; `<SYM>`'s
  volume from `<source>`'s daily bars for `<n>`; none stored for `<n>`, so
  their off-exchange share is blank." *(from the code)*: where the day's
  volume came from. For the blank ones, press **Backfill two years** on
  Movers, or **Sync** the ticker on Regression.

## Insiders

**Ctrl+K:** `INS`, or its name.

**For:** a company's directors', officers' and 10% owners' buying and
selling, from their SEC Forms 3, 4 and 5, and who's buying across
companies.

**Needs:**
- [Insiders' filings](../data.md#insiders-filings): `[sec] identity`,
  then **Fetch insiders** on this page. It refreshes the company's
  [filing index](../data.md#companies-profiles-and-filings), then fetches
  the insider filings of the last two years it doesn't have: 27 s for
  MSFT's 259 ([first-run.md](../first-run.md)). **Fetch** on Events does
  the same.
- **For Across companies,** **Fetch history** on this page: the SEC's
  quarterly insider files, every company's trades, for three years, or
  back to 2006 with **Back to 2006**.
- **For the chart's prices,** the ticker's
  [daily bars](../data.md#daily-bars): **Sync** on Regression.

**Using it:**
- **Ticker or CIK,** then **Show** (the store) or **Fetch insiders.** A
  fetch runs in steps, with its progress under the buttons; **Stop**
  stops after the step running now.
- **Transactions shown:** Open market, or All (with Form 3s and the
  Form 144 notices).
- **Double-click a transaction,** or **Open on EDGAR**, for its filing;
  hover it for the filing's footnotes.
- **Across companies:** **Window** (30, 90 or 180 days), **Companies**
  (listed, or all) and a minimum number of **Buyers.** Double-click a
  company to show it above.

**Reading it:**
- **Counted:** open-market purchases (P) and sales (S) of shares. Grants,
  exercises, tax withholding and gifts aren't decisions to trade.
- **A sale is planned** when its Rule 10b5-1 box is ticked or the filing
  says so. Before the box existed (2023) it's often unknown.
- **An amendment replaces its original,** and a joint filing (a fund and
  its partner) counts once.
- **Activity:** over 3, 6 and 12 months, the lines, buyers, sellers,
  dollars bought and sold, the net, and the planned and unknown shares of
  sales.
- **The chart:** the stored closes, and below them each month's
  open-market dollars: purchases up in blue, sales down in red.
- How and why: [D146](../../../DECISIONS.md#d146--insiders-s4a-ins-each-companys-forms-3-4-and-5-counted-once-with-the-planned-sales-named-2026-12-03) and [D147](../../../DECISIONS.md#d147--insiders-history-s4b-the-secs-quarterly-files-for-every-company-and-whos-buying-across-companies-2026-12-03),
  [`data/insiders.py`](../../../quant_hub/data/insiders.py).

**Shows nothing?**
- "No company yet" / "Enter a ticker or CIK on the right.": enter one.
- "Couldn't show the insiders", with the reason:
  - "`<SYM>` isn't in the stored SEC ticker map: press Fetch insiders, or
    use the CIK" or "no SEC filing index stored for `<SYM>`: press Fetch
    insiders": press it, which stores both, or type the CIK.
- "`<n>` insider filings since `<date>` aren't stored: press Fetch
  insiders", or for one, "1 insider filing since `<date>` isn't stored:
  press Fetch insiders": the company's index lists filings the store
  lacks. Press it.
  While none are stored, the chart says "No open-market trades stored
  since `<month>`".
- "… no stored daily closes for `<SYM>`: sync them on the Regression
  page": the chart has no prices. **Sync** the ticker on Regression.
- "No quarterly files loaded" / "Fetch history loads the SEC's quarterly
  insider files: every company's trades.": Across companies is empty
  until **Fetch history**. Once a company's own filings are stored, it
  lists them and says "no quarterly files: per-company filings only".
- "Fetching insiders: Couldn't start: fetching insiders needs your SEC
  identity: add [sec] identity = "Your Name you@example.com" to
  settings.toml and restart." (Fetch insiders) and "Loading quarterly
  files: Couldn't start: …" (Fetch history): add the identity, then
  restart.
- "Fetching needs your SEC identity: add [sec] identity = "Your Name
  you@example.com" to settings.toml and restart. What's stored shows
  without it.": the note while the identity is missing.
- "… no SEC ticker map stored, so every company shows (Fetch from SEC on
  Filings stores it)" *(from the code)*: Across companies can't tell
  listed companies yet. Any SEC fetch stores the map.

## Holders

**Ctrl+K:** `HDS`, or its name.

**For:** who owns a company: the managers who report it on their 13F
filings with the SEC, each one's change from the quarter before, and the
institutional share over the quarters.

**Needs:**
- [Managers' holdings (13F)](../data.md#managers-holdings-13f):
  `[sec] identity`, then **Fetch holders** on this page. It reads the
  SEC's two newest filing windows, about 200 MiB to download once and
  some 120 MiB stored, in about 80 s ([first-run.md](../first-run.md)).
  **Fetch 8 quarters** reads six more windows for the over-the-quarters
  card.
- **The company in the CUSIP map:** a 13F names a stock by CUSIP, and
  [the map](../data.md#tickers-for-the-holdings) turns it into a ticker.
  **Fetch holdings** on the Heatmap maps the S&P 500, the Dow and the
  sector funds' names; Ctrl+K's **Fetch fund holdings…** maps any fund's.
- **For the institutional share,** the company's
  [facts](../data.md#companies-facts): **Fetch from SEC** on Financials,
  for the cover page's shares outstanding.
- **For values at the quarter's close,** a close on or within a week
  before the quarter's last day: [every US stock's
  day](../data.md#every-us-stocks-day) (**Backfill two years** on Movers)
  or the ticker's [daily bars](../data.md#daily-bars). Without one, the
  median filer's price stands in, marked filled in. It does too when only
  the bars have a close and the stock has split since the quarter ended:
  bars are rescaled at a split, and a 13F's shares aren't.

**Using it:**
- **Ticker,** then **Show** (the store) or **Fetch holders.** A fetch
  runs one window a step, with its progress under the buttons; **Stop**
  stops after the window under way. A ticker, not a CIK: the 13F names
  the stock, not the company.
- **Quarter:** the newest kept, or the one before. Holders are kept for
  two quarters; the totals for eight. So the older one shows its holders
  as **not compared:** the quarter before it isn't kept.
- **Table or Treemap.** The table lists every manager by value; the
  treemap draws the 100 largest by shares, and the rest as one
  **Others** tile. **Kind** filters both; **Columns** adds the puts and
  calls.
- **Double-click a row,** click a tile, or **Open on EDGAR,** for the
  manager's 13F.

**Reading it:**
- **Who files:** managers with $100 million or more in 13(f) securities,
  within 45 days of each quarter's end. So a quarter fills in over the
  next one: **Filed** counts last quarter's holders who have filed.
- **A manager's report** is its latest restatement, else its original,
  plus every new-holdings amendment filed after it. A holding is its
  lines for the stock summed, shares apart from puts and calls.
- **Value** is shares at the quarter's last close. Where none is stored,
  the median filer's value over shares stands in, marked filled in: it
  matched the close to the cent wherever it could be checked.
- **The change** puts last quarter's shares on this quarter's scale with
  the stored splits. **Sold out** needs the manager to have filed for the
  quarter; one that hasn't is **not yet filed**, and one that filed a
  notice is **reported by another.**
- **The institutional share** is the holders' shares over the cover
  page's shares outstanding, and it can pass 100%: a holding under shared
  discretion can be reported by two managers. **Sole discretion** beside
  it undercounts instead. Both are "—" when the newest count by the
  quarter's end is over 200 days older, as for BRK.B, or comes from a 20-F.
- **The treemap's colors** are the change in shares, in nine steps from
  down 50% or more (red) to up 50% or more, or new (blue); gray is within
  ±0.5%.
- **Over the quarters:** holders and the institutional share. A quarter
  whose own window isn't read holds only late filings: it's marked "late
  filings only" and isn't drawn.
- How and why: [D170](../../../DECISIONS.md#d170--hds-holders-designed-who-owns-a-company-from-the-secs-13f-data-sets-2026-12-16), [D172](../../../DECISIONS.md#d172--hdss-data-hdsa-the-secs-13f-windows-read-the-rules-the-store-and-the-service-2026-12-16) and [D174](../../../DECISIONS.md#d174--hdss-page-hdsb-the-holders-page-descriptions-button-python--m-quant_hubholders-and-the-guide-2026-12-18),
  [`data/holders.py`](../../../quant_hub/data/holders.py).

**Shows nothing?**
- "No company yet" / "Enter a ticker on the right.": enter one.
- "Couldn't show the holders", with the reason:
  - "No 13F data stored: press Fetch holders": press it.
  - "`<SYM>` isn't in the CUSIP map: fetch the S&P 500's holdings on the
    Heatmap, or a fund that holds it with Ctrl+K's Fetch fund holdings…":
    the stock isn't among the names mapped. Fetch a fund that holds it,
    then **Fetch holders** to read its holders.
- "`<SYM>` was mapped after this quarter was read: press Fetch holders to
  read it again": its holders weren't kept when the window was read.
  **Fetch holders** reads it again.
- "Changes aren't shown: `<date>`'s holders haven't been read: press Fetch
  holders": only the newest window is read (a fetch was stopped after it),
  so nobody can be called new or sold out yet.
- "Changes aren't shown: holders are kept for two quarters, and
  `<date>`'s aren't among them": you're on the older quarter. The newest
  shows its changes.
- "No close stored near the quarter's end and too few filers for a median
  price, so values are left out: the filed values stand": values need a
  price. Backfill the sessions on Movers, or sync the ticker's bars.
- "No cover-page share count stored: Fetch from SEC on Financials": the
  institutional share needs it.
- "The newest cover-page share count stored is from `<date>`, too old to use
  on `<date>` (…), so the institutional share is left out" *(from the code)*:
  **Fetch from SEC** on Financials may bring a newer one. If it doesn't, the
  company counts each class of its shares, and the SEC's data has no newer
  count. Hover a quarter for its own reason.
- "The closes show a `<ratio>` split on `<date>` that isn't stored, so last
  quarter's shares aren't adjusted for it: press Fetch latest on the
  Movers page, which stores the splits": the changes read the split as
  every holder doubling (or halving) until the split is stored.
- "No quarters stored" / "Fetch holders, then Fetch 8 quarters for the
  totals." *(from the code)*: nothing to draw over the quarters.
- "Fetching holders: Couldn't start: fetching 13F holdings needs your SEC
  identity: add [sec] identity = "Your Name you@example.com" to
  settings.toml and restart." (Fetch holders) and "Fetching 8 quarters:
  Couldn't start: …" (Fetch 8 quarters): add the identity, then restart.
- "Fetching needs your SEC identity: add [sec] identity = "Your Name
  you@example.com" to settings.toml and restart. What's stored shows
  without it.": the note while the identity is missing.

## Events

**Ctrl+K:** `EVT`, or its name.

**For:** companies' filings, insiders' trades, dividends, splits, short
interest and news on one dated timeline, with what's ahead: the next
results (estimated), dividend dates, the annual meeting and any split.

**Needs:** for each company, what it reads from the store:
- its [filing index](../data.md#companies-profiles-and-filings) and its
  [insiders' filings](../data.md#insiders-filings): `[sec] identity`;
- its [dividends](../data.md#dividends), [short
  interest](../data.md#short-interest) and [news](../data.md#news):
  `[massive] key`;
- the [splits](../data.md#every-us-stocks-day), which **Fetch latest** on
  Movers stores for every US stock.

**Fetch** on this page fetches all but the splits, company by company,
and skips a part whose setting is missing. Or fetch each on its own page.
**The Markets watchlist** is a choice of companies:
[its symbols](../data.md#the-watchlist), on the Markets page.

**Using it:**
- **Show:** Companies entered (tickers or CIKs) or the Markets watchlist,
  then **Show** (the store) or **Fetch.** A fetch runs in steps, with its
  progress under the buttons; **Stop** stops after the step running now.
- **Back** (7 to 365 days) and **Ahead** (30 or 90 days); **Insiders:**
  open-market trades or every filing; the category button above the
  timeline picks the categories. News is unticked until chosen.
- **Double-click a row:** an insider row opens Insiders, a news row the
  article, any other its filing on EDGAR.
- `py -3.12 -m quant_hub.timeline MSFT AAPL` prints the same rows
  ([commands.md](../commands.md#timeline)).

**Reading it:**
- **Times are EDGAR's acceptance times,** in New York, with the session
  that saw them: before 09:30 the open reacts, after 16:00 the next
  session.
- **One row per filing,** under its weightiest 8-K item. Prospectuses are
  one row a day. Insiders are one row per Form 4, amendments in place of
  their originals.
- **Ahead rows** say "ahead". **Estimated** results are last year's
  results 8-K plus 52 weeks. Warnings are tinted.
- **Not stored** names what each company lacks, and the fetch that fills
  it.
- How and why: [D148](../../../DECISIONS.md#d148--events-evt-companies-filings-insiders-dividends-and-whats-ahead-on-one-timeline-2026-12-03),
  [`data/company_events.py`](../../../quant_hub/data/company_events.py).

**Shows nothing?**
- "No companies yet" / "Enter tickers or CIKs on the right, or pick the
  Markets watchlist." and "Nothing ahead stored" / "Enter companies on
  the right, or Fetch.": enter some.
- "Nothing stored in the window" / "Fetch adds what's missing (see Not
  stored).": nothing for these companies in the window. **Not stored**
  names each gap, such as:
  - "`<SYM>`: no SEC filing index stored: Fetch (needs [sec] identity)";
  - "`<SYM>`: no dividends stored: Fetch (needs [massive] key)", and the
    same for short interest and news;
  - "`<SYM>`: `<n>` insider filing in the window not stored: Fetch";
  - "no splits stored: Fetch latest on the Movers page stores every US
    stock's splits (Massive)": press it there.

  Without the setting in brackets, press **Fetch**; with it, add the
  setting first.
- "the Markets watchlist is empty: add symbols on Markets": **Add** them
  on the Markets page.
- "Fetching events: Couldn't start: fetching needs [sec] identity for the
  SEC's parts and [massive] key for Massive's: add either to
  settings.toml and restart.": Fetch had neither.
- "Fetching needs [sec] identity = "Your Name you@example.com" and
  [massive] key = "…" in settings.toml (then restart); Fetch skips the
  parts without theirs. What's stored shows either way.": the note while
  either is missing.
- "No rows in the chosen categories" / "`<n>` rows in others: the filter
  above picks." *(from the code)*: tick more categories.
- "Enter a ticker or CIK, or pick the Markets watchlist." *(from the
  code)*: Show with nothing entered.

## News

**Ctrl+K:** `N`, `CN`, `NH`, or its name.

**For:** Massive's news about a company or the Markets watchlist, stored:
the headline, publisher and time, with Massive's sentiment label.

**Needs:**
- [News](../data.md#news): `[massive] key`, then **Fetch** on this page:
  90 days the first time, then what's new. 13 s for MSFT's 1,211 articles
  ([first-run.md](../first-run.md)). **Fetch** on Events and the daily
  run fetch it too.
- **For the watchlist,** [its symbols](../data.md#the-watchlist), on the
  Markets page.

**Using it:**
- **Show:** Tickers entered or the Markets watchlist, then **Show** (the
  store), **Fetch** or **Fetch 2 years** (the free plan's reach). A fetch
  runs in steps; **Stop** stops after the step running now.
- **Filters:** **Window** (7, 30 or 90 days, or two years); **About it**
  or **Mentions it**; the publishers, from the button above the table;
  **Words**, each at the start of a word in the title, description or
  keywords; **Up to** a day.
- **Select an article** for the reader; double-click it, or **Open
  article**, to open it in the browser.
- `py -3.12 -m quant_hub.news MSFT --days 7` prints the same rows
  ([commands.md](../commands.md#news)).

**Reading it:**
- **About it** keeps the articles Massive lists the company first in.
  Their titles name the company in about 60% of them, against 6% of the
  rest.
- **Times** are the publishers', in New York, with the session that saw
  them.
- **The label** is Massive's sentiment for the ticker, with its
  reasoning in the reader: Massive's, not a voice.
- **The free plan's news** is commentary and press releases, not a wire.
- **Not stored** names what each ticker's fetches haven't covered.
- How and why: [D149](../../../DECISIONS.md#d149--news-s5--n-massives-news-per-ticker-stored-on-a-page-a-command-and-evt-2026-12-03),
  [`data/news.py`](../../../quant_hub/data/news.py).

**Shows nothing?**
- "No tickers yet" / "Enter tickers on the right, or pick the Markets
  watchlist.": enter some.
- "No articles in the window" / "Fetch adds what's new (see Not stored),
  or widen the window.": **Not stored** says why:
  - "`<SYM>`: no news stored: Fetch (needs [massive] key)": add the key,
    restart, then press **Fetch**. With the key, it ends at "Fetch".
  - "`<SYM>`: stored from `<date>`: Fetch 2 years reaches further"
    *(from the code)*: press **Fetch 2 years**, or narrow the window.
- "the Markets watchlist is empty: add symbols on Markets": **Add** them
  on the Markets page.
- "Fetching news: Couldn't start: fetching news needs [massive] key =
  "…" in settings.toml (a free key from massive.com); restart after
  adding it.": add the key, then restart.
- "Fetching needs [massive] key = "…" in settings.toml (a free key from
  massive.com), then a restart. What's stored shows without it.": the
  note while the key is missing.
- "Up to: a date as YYYY-MM-DD, or blank for today." and "Enter a ticker,
  or pick the Markets watchlist." *(from the code)*: fix the field.

## Valuation

**Ctrl+K:** its name.

**For:** a discounted cash flow from a company's SEC filings, seeded
from its own history, with what today's price implies, a screen of many
companies, and saved valuations. (This was the README's "Valuation"
section.)

**Needs:**
- [Companies' facts](../data.md#companies-facts): `[sec] identity`,
  then **Load** on this page. Load fetches the facts when none are
  stored or they're a day old, and **Refresh** fetches at once. Facts already stored work
  without the identity. The SEC asks every program that downloads its
  filings to say who is asking:

  ```toml
  [sec]
  identity = "Your Name you@example.com"
  ```
- **For a price,** the source in **Price from:** its quote, else its last
  close from [daily bars](../data.md#daily-bars). Or type one.
- **For Holdings in the screen,** an imported
  [positions](../data.md#positions) export: **Import…** on Portfolio.

**Using it:**
- **Company:** a ticker or CIK, then **Load** or **Refresh**. Every gap in
  the filings is named with its reason, never filled in.
- **Assumptions:** revenue growth, EBIT margin, tax rate, D&A and capex
  as a share of revenue, and working capital as a share of the revenue
  change. Each is one number for every year, or one per year
  (`12, 10, 8, 6, 5`). Load seeds the first five from the company's own
  trailing averages; **Seed from history** does it again. Years, WACC
  and terminal growth stay yours, and net debt, shares and base revenue
  can be overridden.
- **The conventions are choices:** **Terminal flow** (last year, the
  original modeler's, or steady state), **Value as of** (the fiscal year
  end or today) and **Marketable securities** (netted or not).
- **Price:** **Price from** a source, then **Get price**, or type it, for
  the margin of safety and the reverse DCF. **Save valuation** keeps the
  result.
- **Screen:** type tickers, or **Holdings** for your latest import's
  stocks, then **Run screen.** Each company is seeded from its own
  filings, valued with this page's WACC, terminal growth, working capital
  and conventions, and ranked cheapest first. **Export CSV…** writes it.
- **Saved valuations:** immutable records. Click one to reopen it against
  today's filings: it says whether they've changed since.

**Reading it:**
- **The tiles:** value per share, the price, the margin of safety, and
  the terminal value's share of enterprise value, flagged above 75% as
  "most of the value is past the horizon".
- **The result:** the EV bridge, from the projection's and the terminal
  value's present values to equity and per share, and the projection
  year by year.
- **Sensitivity:** value per share across ±2 points of WACC and ±1 point
  of terminal growth, blank where growth reaches WACC.
- **What the price implies:** every growth rate and WACC that gives the
  price with the rest held fixed, and whether there can be only one.
- **Limits:** an unlevered DCF is the wrong model for banks, insurers and
  REITs, and IFRS filers aren't mapped yet.
- How and why: D43, D46, D47 and D48, cited by number as the code cites
  them. The math is in [`models/dcf.py`](../../../quant_hub/models/dcf.py),
  and the mapping from the filings in
  [`providers/sec_edgar.py`](../../../quant_hub/providers/sec_edgar.py).

**Shows nothing?**
- "Load a company by ticker or CIK.": on each result card until a
  company loads.
- "set [sec] identity = "Your Name you@example.com" in settings.toml,
  then restart: the SEC asks programs that download its filings to say
  who is asking": Load found no stored facts, and had no identity to
  fetch them with. Add it, then restart.
- "Fetching filings needs your SEC identity: add [sec] identity = "Your
  Name you@example.com" to settings.toml and restart. Stored filings work
  without it.": the note while the identity is missing.
- "… refresh failed (`<reason>`); serving the copy fetched `<date>`", in
  the header: the fetch failed, and the stored facts serve. Without the
  identity, every Load after a day says so.
- "Missing from the filings: …": the inputs the filings don't give, each
  with its reason. Seeding uses what's there.
- "The DCF refuses: `<the missing inputs>`. Override the missing input,
  or pick another company." *(from the code)*: type the override (net
  debt, shares or base revenue).
- "Fetch or type a price to see what it implies.": **Get price**, or type
  one.
- "Every cell has terminal growth at or above WACC." *(from the code)*:
  lower terminal growth or raise WACC.
- "No imported positions: import them on the Portfolio page, or type
  tickers.": Holdings needs a positions import.
- "Type tickers to screen, or use Holdings.", "Run a screen first." and
  "Value a company first." *(from the code)*: do that first.
- A screen row with "—" and a note: that company failed, and the note
  says why, such as the missing identity.
- "Priced from synthetic: made-up prices, not `<SYM>`'s. Pick massive,
  ibkr or file in Price from." *(from the code; it names the sources you
  have)*: **Get price** on `synthetic`, which Price from opens on only if
  you picked it (D162). A screen on `synthetic` adds "not the
  companies'" to its header. Pick a real source, or type the price.
