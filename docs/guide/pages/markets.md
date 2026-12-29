# Markets and prices

The ten pages that read prices and the market: Markets, Movers, IPO, the
Heatmap, World, Prices, Return histogram, Overlay, Regression and Ratio.
Each entry has five parts (the [plan](../../guide-plan.md#3-a-pages-entry)):
For, Needs, Using it, Reading it, Shows nothing?

- **Six of them fetch.** Markets fetches quotes and a symbol's year,
  Movers every US stock's day, IPO the offers, the Heatmap the funds'
  holdings, World the sessions its changes need, and Regression's **Sync**
  daily bars for itself and the others.
- **The rest read the store only,** so they show the same with IBKR
  connected or not, and say "not live".
- **"Needs"** links the rows of [data.md](../data.md), which say where
  each kind of data comes from and how it stays fresh.
- **"Shows nothing?"** quotes each message as the page shows it. They were
  found on 2026-12-04 by opening each page on an empty scratch store, then
  again as each kind of data was added. A message marked *(from the
  code)* was read there, not seen. Words in angle brackets, like `<date>`, stand for
  what changes.

## Price bases

Every series is either **traded** (as it traded, split-adjusted) or
**adjusted** (for dividends too, so returns are total returns), D38
([`data/types.py`](../../../quant_hub/data/types.py)). Decisions before D127 are cited by number, as
the code cites them: [DECISIONS.md](../../../DECISIONS.md) starts there.
- **Pages that show prices** open on traded: Chart, Prices, and Overlay's
  Value. Pages that compute returns open on adjusted: Return histogram,
  Overlay's Change %, Regression and Ratio. Each has a Prices choice,
  except Overlay, whose two views set it.
- **A series stored on one basis only** is used on that one, and the page
  says so: "adjusted prices not stored, so traded".
- **A symbol stored from two sources** is listed as "SPY · massive" and
  "SPY · ibkr". Opened by its ticker, from Ctrl+K or another page, it's
  the one whose bars reach latest, even when the other goes back further.
  To use the other, pick it in the page's list (D194).
- **The GARCH, Kalman and Markov Labs** have the same choice, adjusted
  by default, and use a series stored traded only as traded, saying so
  too (D162). **Research** refuses it: on traded prices its P&L would
  miss every dividend, so it says "choose Traded" ([the labs](labs.md)).
- **From IBKR,** adjusted prices are fetched again whole once a day,
  since every dividend rescales the past. **From Massive,** a sync stores
  both bases at once.
- **A split after the store took a symbol** is detected and repaired.

## Markets

**Ctrl+K:** its name.

**For:** your watchlist's quotes, each with its source, its time and what
kind of quote it is, and what the store holds for each symbol.

**Needs:**
- Nothing to open. **Source** opens on `massive` when it's keyed, else
  `ibkr` when it's on, else `file` (D162). On `massive` or `file` every
  row is UNAVAILABLE, since neither has quotes, but Stored 1Y and the
  Details still show what's stored. `synthetic`, whose quotes are made up
  and say so, is there to pick.
- **Live or delayed quotes** need IBKR: `[ibkr]` on, TWS running, and
  **Connect IBKR** at the top of the window. Massive's free plan has no
  quotes, and imported files have none.
- **Stored 1Y and the Details' history** read
  [daily bars](../data.md#daily-bars). **Sync 1Y history** on this page
  fetches a year of the selected symbol from the page's source, `ibkr` or
  `massive`.
- [The watchlist](../data.md#the-watchlist) is kept with the page. It
  starts with six symbols; the Heatmap and News read it too.

**Using it:**
- **Source** sets where every row's quote comes from.
- **Add** a symbol, then **Refresh**. Delete removes the selected row.
- **Select a row** for its Details: the quote, where and when it came
  from, the stored history, **Sync 1Y history**, **Open in Chart**
  (once its bars are stored) and **Remove from watchlist**.

**Reading it:**
- **Mode** is the quote's kind, in IBKR's words: LIVE, DELAYED, FROZEN or
  DELAYED-FROZEN (the last price while the market is shut), or SYNTHETIC.
  PENDING isn't fetched yet, and UNAVAILABLE has its reason in Details.
  The badge names it; its color only repeats it.
- **As of** is the quote's time today, else its date.
- **Stored 1Y** is a sparkline of the stored closes over the trailing year.
- Why: D22 and D23, each page names its source and nothing changes it
  behind your back ([`gui/pages/markets.py`](../../../quant_hub/gui/pages/markets.py)).

**Shows nothing?**
- "Updated `<n>` quotes from `<source>` at `<time>`" (or "1 quote"), in the
  header:
  every row has its quote. From `synthetic`, which the page opens on
  only if you picked it, the quotes are made up, and each row's Mode
  says SYNTHETIC. For real quotes, turn IBKR on and connect (Needs).
- "Select a symbol" / "Pick a row to see its quote, provenance and stored
  history.": select a row.
- "`<n>` of `<n>` unavailable from `<source>` — select a row for the
  reason": a row says UNAVAILABLE. Its Details give why:
  - "`<SYM>`: imported files have no live quotes": the source `file` has
    no quotes. It's where the page opens with neither a Massive key nor
    IBKR. Choose another source.
  - "Massive's free plan is end of day: no live quote" *(from the code)*:
    the same for `massive`.
  - "not connected to IBKR" *(from the code)*: press **Connect IBKR** at
    the top of the window. TWS running isn't enough.
- "Nothing stored for `<SYM>` yet. Sync to fetch a year of daily bars into
  the local store.": press **Sync 1Y history** with the source `ibkr` or
  `massive`.
  - From `file`, it says "Sync failed: no imported `<SYM>` bars from
    `<date>` to `<date>`: import a CSV from the Dashboard's Market data
    card".
- "Synthetic prices are made up and never stored: pick another source to
  sync.": the source is `synthetic`, so **Sync 1Y history** is off. Pick
  another source.

## Movers

**Ctrl+K:** `MOST`, or its name.

**For:** a session's most active stocks, gainers, losers and dollar
volume, with market caps and sectors, from every US stock's day in the
store.

**Needs:**
- [Every US stock's day](../data.md#every-us-stocks-day): `[massive] key`,
  then **Fetch latest** on this page. On an empty store it stores the
  latest two sessions, in about 3½ minutes
  ([first-run.md](../first-run.md)).
- **For market caps,** [share counts](../data.md#share-counts):
  `[sec] identity`. Fetch latest fetches them in its chain.
- **For sectors,** each company's
  [SEC profile](../data.md#companies-profiles-and-filings): **Fetch from
  SEC** on Filings, or **Fetch all** on Description. Or the
  [industry codes](../data.md#industry-codes), for every company at once:
  **Fetch fundamentals** on the Screener.

**Using it:**
- **The lists:** Most active, Gainers, Losers, Dollar volume.
- **Session:** the latest, or any stored one.
- **Universe:** stocks (common stocks and ADRs), stocks and funds (ETFs
  and ETNs too), or everything.
- **Minimum and maximum market cap,** and **Rows** (10 to 100).
- **Double-click a row** for its Description.
- **Fetch latest** takes the sessions after the newest stored. **Backfill
  two years** takes every missing one in the free plan's two years,
  newest first, one request each, 12.5 s apart. **Stop** stops after the
  request running now.
- **Today's session** is fetched from 8:15 pm New York, when Massive's free
  plan serves it. Before then, both buttons end at the session before.

**Reading it:**
- **Most active** ranks by shares traded, **dollar volume** by VWAP ×
  volume.
- **Change** runs from the session before. A split between the two scales
  the earlier close.
- **Market cap** is the close times the company's latest cover-page share
  count.
- **"≈" before a market cap** marks one from the company's
  weighted-average diluted shares instead. It's used in two cases:
  - the cover page splits its count by class, so the SEC's data has no
    total. The diluted count covers every class. It's used only where it
    agrees with the company's own earnings per share;
  - two listed classes are priced within 1.5 times of each other. Each
    shows the whole company's cap, so don't add the two.
- **No market cap ("—"):** ADRs, classes priced further apart, counts over
  400 days old, and a reverse split since the count's date, until a newer
  count. Preferreds, warrants, rights and notes have none, nor does a fund
  that shares its SEC number with others or isn't on the SEC's company map
  under it. **A row with none fails any cap filter.** Hover it for the reason.
- **The sector** is the SEC's SIC division.
- Hover a cell for where it came from. The side panel's note says how
  many sessions are stored and how many are missing.
- How: [D142](../../../DECISIONS.md#d142--every-us-stocks-day-in-the-store-s3-and-the-movers-page-most-2026-12-02) and [D180](../../../DECISIONS.md#d180--the-screeners-data-eqsa-built-and-one-market-cap-for-the-app-2026-12-24), [`data/market_summary.py`](../../../quant_hub/data/market_summary.py).

**Shows nothing?**
- "No session to show" / "no sessions stored: press Fetch latest": press
  **Fetch latest**. It needs the Massive key.
- "Fetching needs a Massive key: add [massive] key = "…" to settings.toml
  (free at massive.com) and restart. Stored sessions show without it.":
  add the key, then restart.
- "Fetching the latest sessions: Couldn't start: fetching needs [massive]
  key = "…" in settings.toml (a free key from massive.com), then a
  restart.": the same, after pressing Fetch latest.
- "No rows pass the filters", with the session's notes under it, or
  "Widen the market-cap range or the universe." when there are none: no
  stock passes the Universe and market-cap filters.
- "No rows pass the filters" / "No row has a market cap: caps need [sec]
  identity. Set Minimum market cap to Any, or add the identity, restart
  and press Fetch latest.": without `[sec] identity` no row has a cap,
  so the default minimum, $2B, drops every one. Do either.
- "The session before, `<date>`, isn't stored, so there are no changes":
  Change is "—". Press **Backfill two years**, and **Stop** once it has
  that session.
- "The splits were last fetched on `<date>`, before this session closed, so
  a split since would read as a move: press Fetch latest": the sessions
  arrived without the splits, so a stock that split since then shows a
  false gain or loss. World and the Heatmap say it too.
- "The SEC's share counts need [sec] identity = "Your Name
  you@example.com" in settings.toml, then a restart; market caps are
  missing without them": Market cap is "—". Add the identity, restart, and
  press Fetch latest.
- Sector "—": no SEC profile or industry code is stored for the company.
  Hovering says "No industry code stored: open it on the Description page"
  *(from the code)*.

## IPO

**Ctrl+K:** its name.

**For:** the offers, upcoming and two years back, with their terms, and
how each traded on its first day and over its first week and month.

**Needs:**
- [IPOs](../data.md#ipos): `[massive] key`, then **Fetch IPOs** on this
  page: four requests, about 40 s.
- **For how each traded,** [every US stock's
  day](../data.md#every-us-stocks-day): **Backfill two years** on Movers.
  Until the listing's sessions are stored, it reads "not stored".
- **For the prospectus link,** [the SEC's ticker
  map](../data.md#the-secs-ticker-map), and for the document itself the
  filer's [filing index](../data.md#companies-profiles-and-filings):
  **Fetch from SEC** on Filings.

**Using it:**
- **Status:** upcoming and listed (the default), upcoming, listed, direct
  listings, postponed or withdrawn, or everything.
- **Window:** the last month, quarter or year, or two years. An upcoming
  offer counts by its newest date, announced or last updated: Massive's
  pending list holds offers that never priced, some untouched since 2024.
- **Exchange, Offer size** and **Kind** (common stock, SPAC, ADR, unit).
  SPACs show unless Kind sets them apart.
- **Double-click a row** for its Description. **Prospectus on EDGAR**
  opens the selected row's filer: its 424B4, the final prospectus, else its
  S-1 or F-1, from the stored filing index; with no index, EDGAR's list of
  its 424B4s; with no CIK, EDGAR's search on its name.
- **Fetch IPOs** takes two years of listings, then the rumored, pending
  and postponed offers, one request each, 12.5 s apart. An upcoming offer
  that Massive no longer lists (withdrawn, most often) is dropped.

**Reading it:**
- **Status** is Massive's: rumored and pending before pricing, listing
  today, listed, postponed, withdrawn, or a direct listing. Upcoming rows
  are in the accent color. Hover a ticker for its exchange.
- **Final** is the final issue price; hover it for the price range.
  **Offer size** is the offer in dollars; hover it for the shares offered.
- **First close** is the listing day's close; hover it for its open and
  volume.
- **1 day, 1 week, 1 month:** the close 1, 5 and 21 sessions from the
  listing day (counted as the first) over the final price. After one
  session it's the first day's pop. Closes are as traded, so a split in
  the first month would show as a move.
- **A SPAC** lists at $10 by custom and holds its cash in trust, so it
  reads differently from an operating company.
- How and why: [D171](../../../DECISIONS.md#d171--x-massives-extras-designed-daily-short-volume-the-free-float-peers-and-ipos-2026-12-16),
  [D173](../../../DECISIONS.md#d173--x-massives-extras-built-daily-short-volume-on-si-the-free-float-and-peers-on-des-and-the-ipo-page-2026-12-16),
  [`data/ipos.py`](../../../quant_hub/data/ipos.py).

**Shows nothing?**
- "No IPOs to show" / "no IPOs stored: press Fetch IPOs", or before the
  store is read, "No IPOs stored" / "Press Fetch IPOs on the right (it
  needs a Massive key).": press **Fetch IPOs**. It needs the Massive key.
- "Fetching needs a Massive key: add [massive] key = "…" to settings.toml
  (free at massive.com) and restart. Stored offers show without it.": add
  the key, then restart.
- Pressing Fetch IPOs without the key: "set [massive] key = "…" in
  settings.toml (a free key from massive.com) and restart to fetch".
- "No offers pass the filters" / "Widen the window, or set the other
  filters to Any.": no offer passes the filters.
- "not stored" in First close and the changes, and in the
  subtitle "`<n>` of `<n>` listings have no stored first session": S3
  hasn't stored the listing's sessions. "S3 holds `<n>` sessions. How a
  listing traded needs its first day and the 21 sessions after: Backfill
  two years on Movers fills them." Press **Backfill two years** on Movers.
- A change of "—": no final price, or the session isn't due yet. Hovering
  says "No final price, so no change" or "That session hasn't happened
  yet" *(from the code)*.
- "fetching the pending offers failed (`<reason>`); serving what's
  stored" *(from the code)*: a later request failed; what came before it
  is stored. Press Fetch IPOs again.

## Heatmap

**Ctrl+K:** `HMAP`, `IMAP`, or its name.

**For:** the S&P 500, the Dow or the Markets watchlist as tiles by sector,
sized by index weight or market cap, colored by the session's change.

**Needs:**
- [Funds' holdings](../data.md#funds-holdings) and
  [their tickers](../data.md#tickers-for-the-holdings): `[sec] identity`,
  then **Fetch holdings** on this page. It takes the index fund's N-PORT
  (SPY for the S&P 500, DIA for the Dow) and the eleven Select Sector
  funds', then OpenFIGI's tickers for their identifiers: about 2¼ minutes
  the first time.
- **For the colors,** a session of
  [every US stock's day](../data.md#every-us-stocks-day): **Fetch latest
  on the Movers page**. **Open Movers** on this page goes there while no
  session is stored.
- **For the weights to move with prices,** a session in the week up to the
  fund's report date: **Backfill two years** on Movers, stopped once it's
  past that date (about nine minutes on 2026-12-04).
- **To size by market cap,** [share counts](../data.md#share-counts):
  `[sec] identity`, then Fetch latest on Movers.
- **For the watchlist,** [its symbols](../data.md#the-watchlist), on the
  Markets page.

**Using it:**
- **Universe, Size by** (Weight, Market cap or Equal) and **Session.** The
  watchlist has no index weights, so it sizes by market cap.
- **Map** or **Table.** Click a sector's name to zoom in, and again (or
  "All sectors") to come back. Click a tile for its Description; hover
  for its numbers.
- **Fetch holdings** and **Stop.** The Movers card lists the session's
  five best and worst.
- The page reads the store again each time it's shown, so a session
  fetched on Movers shows on coming back.

**Reading it:**
- **A tile's area** is its weight in the index: the fund's latest N-PORT,
  moved by each price since the report date. Or it's the stock's market
  cap, or equal. The caps are [Movers'](#movers), "≈" included: a company
  with two listed classes has a tile for each, each sized by the whole
  company.
- **Its color** is the session's change from the one before, in nine
  steps: blue up, red down, gray within ±0.5%. With no session, every tile
  is gray.
- **Sectors** are the Select Sector funds' holdings.
- **Tickers** come from OpenFIGI's map of the filings' CUSIPs, or ISINs
  for companies filed without one. A tile not yet mapped reads "CUSIP …"
  or "ISIN …".
- How and why: [D143](../../../DECISIONS.md#d143--the-heatmap-hmap-with-imap-an-index-as-a-squarified-treemap-2026-12-02), [D151](../../../DECISIONS.md#d151--the-heatmap-without-a-session-and-read-again-on-every-show-2026-12-03) and [D153](../../../DECISIONS.md#d153--the-heatmaps-lines-filed-without-a-cusip-go-by-their-isin-2026-12-03),
  [`data/heatmap.py`](../../../quant_hub/data/heatmap.py) and [`data/treemap.py`](../../../quant_hub/data/treemap.py).

**Shows nothing?**
- "Nothing to show" / "no SPY holdings stored for the S&P 500: press
  Fetch holdings": press **Fetch holdings**. For the Dow it says DIA.
- "Fetching needs [sec] identity = "Your Name you@example.com" in
  settings.toml, then a restart. Stored holdings show without it.": add the
  identity, then restart. Pressing Fetch holdings without it says
  "Fetching holdings: Couldn't start: set [sec] identity = "Your Name
  you@example.com" in settings.toml, then restart: the SEC asks programs
  that download its filings to say who is asking."
- Gray tiles, a header that says "no session stored", and "No market
  session stored, so there are no prices or colors: press Fetch latest on
  the Movers page": press **Open Movers**, then **Fetch latest** there.
- "`<n>` stocks have no ticker yet: press Fetch holdings": press it again;
  it maps the rest. A few companies delisted since the report stay
  unmapped until the next one drops them ([D153](../../../DECISIONS.md#d153--the-heatmaps-lines-filed-without-a-cusip-go-by-their-isin-2026-12-03)).
- "no sector funds' holdings stored, so every stock is Unclassified: press
  Fetch holdings" *(from the code)*: press it.
- "weights as filed on `<date>`: no session stored from the week before it
  (backfill on the Movers page)": the tiles are sized as filed. Backfill on
  Movers past that date.
- "… sized by market cap · `<n>` without a market cap not drawn": those
  stocks have no market cap; hover one in the Table for why. Choose **Size by** Equal, or add
  `[sec] identity` and press Fetch latest on Movers.
- "No stock has a market cap" / "Caps need [sec] identity, then Fetch
  latest on the Movers page. Or size by Weight or Equal." (the watchlist:
  "Or size by Equal."): sized by market cap, no stock has one, so
  nothing would be drawn. Do either.
- "the Markets watchlist is empty: add symbols on Markets" *(from the
  code)*: **Add** them on the Markets page.
- "not in the session: `<SYM>`, …": those watchlist symbols have no row
  in that session. Check the spelling: the session holds US stocks and
  funds, not indexes.

## Screener

**Ctrl+K:** `EQS`, or its name.

**For:** every listed US company, filtered on market cap, P/E, P/S, P/B,
P/CF, revenue growth and sector.

**Needs:**
- [Every US stock's day](../data.md#every-us-stocks-day), for the prices,
  and [share counts](../data.md#share-counts), for the market caps: **Fetch
  latest** on Movers.
- [Every company's fundamentals](../data.md#every-companys-fundamentals)
  and the [industry codes](../data.md#industry-codes): `[sec] identity`,
  then **Fetch fundamentals** on this page, about 30 s.
- **For P/CF, and P/E for some companies,** their
  [own cash flows](../data.md#companies-own-cash-flows): **Fetch cash
  flows** on this page, about 12 minutes the first time. The largest
  companies come first. **Stop** stops after the request running now, and
  the next press resumes.

**Using it:**
- **The filters** apply as you type. Write a market cap as 300M or 2B, and
  growth in percent. An empty box is no limit. It starts at a $300M
  minimum; **Clear** takes that off too.
- **Every sector** lists the divisions, each with its major groups. Choose
  any number: a company in any of them passes.
- **In a narrow window** Sector, Last and Figures to are hidden: hover the
  name for them. The filters are below the table.
- **Click a heading** to sort by it, and again to turn it round.
- **Double-click a row** for its Description.
- **Save screen…** keeps the filters under a name. The last ones used are
  remembered anyway.
- **CSV** and **JSON** export every match, not only the 500 listed. The
  JSON also has the figures behind each ratio.

**Reading it:**
- **P/E, P/S, P/B and P/CF** are the market cap over net income, revenue,
  equity and operating cash flow. The flows are the last twelve months'.
  Hover one for the figures summed, their dates and their tag.
- **A P/CF from a company's own filings** sums four quarters, as Financials
  does. Where a quarter can't be worked out, it's the last fiscal year plus
  this year to date, less the same months a year before. The hover says
  which. If last year's figures were revised since by over 10% of that sum,
  it isn't used: you see an older P/CF, dated in Notes, or none.
- **Some companies file only continuing operations' cash flow,** without
  what they're selling or have sold. Where there's no total, the P/CF uses
  that, and Notes says so. It can be far from the total.
- **Growth** is the last twelve months' revenue over the twelve before.
- **The market cap** is [Movers'](#movers), "≈" included.
- **"n/m"** is a zero or negative figure, such as a loss. **"—"** is a
  missing one. Hover it for why. Both fail a filter on them, and the line
  above the table counts the missing ones by reason. Hover it for them all.
- **Notes** says what to check:
  - "check P/E": under 2 (P/S under 0.05, P/B under 0.1), so low that it's
    often a filing error. Or it rests on a year's net income before minority
    interests that wasn't filed with the annual report's other figures;
  - "check P/CF": last year's cash flow was revised by 1% to 10% of the sum,
    or a revision wouldn't show. Hover the P/CF for which;
  - "P/CF: continuing operations": the cash flow leaves out discontinued
    operations;
  - "to `<date>`": figures over 140 days old. Over 400, they're hidden;
  - "2 classes": each listed class shows the whole company;
  - "REIT": depreciation understates what a property earns.
- **Banks have no P/S or P/CF,** and ADRs no market cap, so no ratios.
  Blank-check companies are hidden unless you tick their box.
- **It isn't a backtest.** The figures are today's, some revised since, and
  companies delisted since are gone.
- How: [D175](../../../DECISIONS.md#d175--eqs-screener-designed-every-listed-company-filtered-on-size-valuation-and-growth-2026-12-23), [D180](../../../DECISIONS.md#d180--the-screeners-data-eqsa-built-and-one-market-cap-for-the-app-2026-12-24), [D181](../../../DECISIONS.md#d181--the-screener-page-eqsb-built-2026-12-24), [D182](../../../DECISIONS.md#d182--the-screeners-second-way-to-twelve-months-of-cash-flow-2026-12-24) and [D186](../../../DECISIONS.md#d186--the-screener-reads-cash-flows-second-tag-2026-12-24), [`data/screen.py`](../../../quant_hub/data/screen.py).

**Shows nothing?**
- "No session stored" / "Press Fetch latest on Movers.": press **Fetch
  latest** there. The page's status says "No session stored: press Fetch
  latest on Movers".
- "No fundamentals stored" / "Press Fetch fundamentals.": press it. The
  status says "No fundamentals stored: press Fetch fundamentals".
- "The SEC's data needs [sec] identity = "Your Name you@example.com" in
  settings.toml, then a restart.": add the identity, then restart. Without
  it a fetch says "Couldn't start", with the same words.
- "No company passes the filters", with who was left out and why, or
  "Widen a range, or choose more sectors.": do that, or **Clear**.
- "P/CF needs each company's cash flows: press Fetch cash flows (`<n>`
  requests, about `<n>` minutes).": press it.
- "Market cap: write an amount like 300M or 2B", or a box outlined in red:
  the table keeps the last filters until it's fixed.

## World

**Ctrl+K:** `WEI` (countries and regions), `GLCO` (commodities), or its
name.

**For:** what moved around the world: 37 countries and regions and 14
commodities, each through a US-listed fund that stands in for it. Each has
its change over a day, a week, a month and the year to date, and where it
sits in its year.

**Needs:**
- Sessions of [every US stock's day](../data.md#every-us-stocks-day):
  `[massive] key`, then **Fetch** on this page. It takes the splits, every
  session since the last one stored, the older sessions the changes run
  from, and the funds' [distributions](../data.md#dividends), one request
  each. From a fortnight behind that's about 17 requests, 3½ minutes; the
  next day, three or four.
- **For the 52-week column,** the year's sessions: **Backfill two years**
  on the History card. It opens Movers and starts the backfill there. The
  year is in after some 250 requests, about 52 minutes.
- **For a double click to show anything on Chart,** the fund's
  [daily bars](../data.md#daily-bars), which are stored apart: **Sync** on
  Regression.

**Using it:**
- **Indices** or **Commodities.** The numbers are the session's: the
  latest, or any stored one from **Session.**
- **Click a heading** to sort within the groups; again reverses it, and a
  third click is the list's own order.
- **Hover** a change for the close it runs from, and how much of it was
  paid out. A "—" says there what it needs.
- **Click a row** for **This fund**: its index, what it stands in for,
  what it gets wrong, its fee, each change's starting close, and its
  year as a line. **Double-click** it for Chart.
- **Fetch** and **Stop.** The page reads the store again each time it's
  shown.

**Reading it:**
- **A row is a fund, not the index.** EWJ follows MSCI Japan, not the
  Nikkei 225, and its price is a share's, not an index level.
- **It's in dollars,** so a foreign fund holds its currency's move too: a
  market up 30% whose currency fell 10% is up 17% here.
- **A day here isn't the market's day.** Tokyo closes 14½ hours before New
  York, so the two days share about 40% of their hours; London's, about
  81%. A month or a year compares well.
- **Changes count distributions,** as cash. Taiwan's fund paid $7.45 a
  share on 2026-12-15, 8 to 9% of its price: on price alone that reads as
  a fall.
- **A futures fund** (crude, gas, copper, the farm rows) loses what its
  curve charges: about 21% in a year at 2% a month, with the spot price
  flat. The gold, silver, platinum and palladium funds hold the metal.
- **Colors** are the Heatmap's nine steps for a day, and wider for a
  longer column, by the square root of its sessions. So a deep blue is an
  equally unusual move in each. A heading's hover gives its steps.
- **52-week** is the close between the year's low close (0%) and high
  (100%), on closes less the cash paid since.
- **"thin"** marks a fund with under 1,000 trades that session: its close,
  the last trade, can be hours old.
- How and why: [D177](../../../DECISIONS.md#d177--world-wei-glco-fx-designed-countries-commodities-and-currencies-on-one-board-2026-12-23) and [D179](../../../DECISIONS.md#d179--world-the-board-built-countries-regions-and-commodities-2026-12-24),
  [the design](../../godel-world-design.md) and [`data/world.py`](../../../quant_hub/data/world.py).

**Shows nothing?**
- "No sessions stored" / "Press Fetch: the latest sessions and the ones
  the changes need, one request each. It needs a Massive key.", with "no
  sessions stored: press Fetch" at the top: press **Fetch**.
- "Fetching needs a Massive key: add [massive] key = "…" to settings.toml
  (free at massive.com) and restart. Stored sessions show without it.":
  add the key, then restart. Pressing Fetch without it says "Fetching:
  Couldn't start: fetching needs [massive] key = "…" in settings.toml (a
  free key from massive.com), then a restart."
- A change of "—", hovering "Needs the session of `<date>`: press Fetch.":
  the session it runs from isn't stored, and no nearer one is used in its
  place. Press **Fetch** with that session on screen.
- "Needs the session of `<date>`, older than Massive's two years.": the
  free plan no longer serves it. Pick a later session.
- "`<n>` of the year's `<n>` sessions are stored: Backfill two years.", on
  a 52-week "—": press **Backfill two years**. It shows once no more than 5
  of the year's sessions are missing. For an old session it ends ", and the
  others are older than Massive's two years.": there's nothing to fetch.
- "Changes are price only: press Fetch for the funds' distributions.", "…
  for `<n>` of the funds: …" or "Changes are price only since `<date>`:
  …": press **Fetch**. Until then a payment since that day looks like a
  fall.
- "No trade in this session. The fund may have closed or changed its
  ticker.": every cell of the row is "—". Check the fund at its issuer.
- "No trade on `<date>`, so there's no change from it." and "It traded in
  `<n>` of the year's `<n>` sessions." *(from the code)*: the fund itself
  didn't trade then, as a new one wouldn't have. Nothing to fetch.
- "No daily bars stored, so Chart can't show it: Sync it on Regression,
  or press Sync 1Y history on Markets.": do either, then double-click the
  row.

## Chart

**Ctrl+K:** `G`, `GP`, or its name.

**For:** one stored security's price, bar by bar: daily candles over
volume, with moving averages, Bollinger bands, RSI and MACD, and your
trades, alert levels, results days and dividends marked on them. You can
draw your own lines on it. The chart fills the page, and your watchlist sits beside it.

**Needs:** [daily bars](../data.md#daily-bars), stored from any source:
**Sync** on Regression, **Sync 1Y history** on Markets, or **Import
CSV…** on the Dashboard. It never fetches. The 200-day average needs 200
bars, so sync two years to have it across the last one. The marks come
from what other pages stored: Trades, Alerts, Filings, Dividends and
Movers (splits).

**Using it:**
- **The wheel** over the chart zooms about the pointer, from 10 sessions
  to everything stored. **Drag** to pan. **Double-click** to go back to
  the window. The page itself doesn't scroll.
- **The toolbar** has the series, Traded or Adjusted, and the window (1M to
  All), counted back from the last stored bar. In a narrow window the
  windows become one menu.
- **Log** gives equal percentage moves equal heights. **%** labels the
  axis with the change since the close before the first session in view.
  They work together.
- **Indicators** opens a menu, and its button counts what's on. **Three
  averages,** each simple (SMA), exponential (EMA) or off, over 2 to 400
  bars. **Bollinger 20, 2**, **RSI 14** and **MACD 12, 26, 9** are on or
  off, with their usual lengths.
- **Marks** opens a menu that turns each kind on or off, all on at first.
  Under a kind with nothing for this name, it says why, and which page
  gets it.
- **Three tools,** at the right. Each turns itself off after one use, and
  **Esc** turns it off sooner:
  - **Level:** click once.
  - **Trend line:** click its two ends, or drag from one to the other. It
    runs on to the right.
  - **Ruler:** drag from one candle to another for the change in dollars, in
    percent and in sessions. It isn't kept: the next click clears it.
- **Change a line** by dragging it, or a trend line's end. Click one to
  select it, then **Delete** removes it. **Ctrl+Z** takes back your last
  change to this name's lines, until you pick another name.
- **Right-click a level** for **New alert at…**, which opens
  [Alerts](book.md#alerts) with the level filled in. You add the reason and
  set it there.
- **Point at a candle** and the line above the chart says its marks, such
  as "bought 10 at 741.20". A dash shows your price on it. Point at an
  alert's line to read the alert.
- **The watchlist** is the one on [Markets](#markets), with each name's
  last stored close and its change on the day. Click a name, or click the
  list or the chart and **step with the up and down arrows**. Hold one down
  and only the last name is drawn. With no watchlist saved, it lists what's
  stored.
- **The list button,** at the right, shows or hides the watchlist. Until
  you press it, the list shows in windows 1600 px wide or more, and folds
  when another page is docked beside Chart. After that your choice is kept.
- **Hover** to read a bar: the line above the chart, and each pane's own
  values at its top left. The dashed line's level is on the right.
- **⋯** has **Open in Prices**, for the same series and basis as a table,
  and **Refresh series**.

**Reading it:**
- **A candle's** body runs from open to close, its wick from low to high.
  Green closed at or above its open, red below. The change in the readout
  is from the previous close, so a green candle can have a fall.
- **The tag on the axis** is the last stored close, with a dotted line
  across: green if it's at or above the close before it, red if below. It
  isn't a live price. With % on, the tag is a change too. It goes when its
  level is out of view.
- **Your trades** are white triangles: up under the low for a buy or a
  cover, down over the high for a sale or a short. They record what you
  did, and say nothing about what to do. Every account's are shown
  together.
- **Your alerts** are dashed yellow lines from the day you set each, with
  the level on the axis. Only those still being watched, on a close or a
  touch, are drawn. A level out of view is an arrow at that edge.
- **E, D and S** along the bottom are results, on the session that reacted
  to them, ex-dividend days and splits. When there's no room for the
  letters they're short ticks: zoom in to read them.
- **A number beside a mark** counts several on one candle: two buys in a
  day, or a month's on a monthly candle. The line above adds up the shares
  and averages the price.
- **Across a split,** your prices and levels move to the scale of the
  candles, and the text gives both. **On adjusted candles** a level is a
  small staircase, a step at each dividend, so it touches the same candles
  as on traded ones.
- **Your lines** are white, and a level has a grey tag on the axis. They're
  kept by ticker, whichever source or basis you look at. They never squeeze
  the candles, and nothing watches them: set an alert for that.
- **A line keeps its candles.** It's kept as a traded price. So on adjusted
  candles it steps at each dividend, as an alert's does, and after a split it
  moves when the stored prices do. A line drawn with Log on is straight
  there, and a curve with it off.
- **The next results day** is under the chart: the date you typed on
  Earnings, or an estimate from last year's.
- **The line under the chart** says what's drawn: the source, the basis and
  the dates, then any missing day or average that starts late. A gap the
  size of a split comes first. If it's cut short, point at it.
- **When days are too narrow to draw,** each candle is a week, then a
  month, and that line says "weekly candles". The averages and the other
  indicators stay daily.
- **An empty slot** is a trading day with no stored bar: a gap in the
  store, shown and not filled. Weekends and holidays take no room.
- **It opens on traded prices,** where a dividend is a drop on its ex-date
  that the indicators count. Choose Adjusted to leave dividends out of
  them ([Price bases](#price-bases)). The watchlist's closes stay as quoted.
- **The indicators use every stored bar,** not only those in view. They
  describe the closes, and nothing is marked as a buy or a sell. MACD is
  in dollars, so its size can't be compared between securities.
- **Another program's numbers** can differ on the first bars, where each
  starts its averages in its own way. By 90 bars they agree to cents.
- How and why: [D183](../../../DECISIONS.md#d183--g-chart-designed-one-stored-security-as-daily-candles-with-indicators-2026-12-24), [D185](../../../DECISIONS.md#d185--chart-g-gp-built-2026-12-24)
  [D200](../../../DECISIONS.md#d200--the-chart-page-redesigned-part-one-the-layout-2026-12-28)
  [D202](../../../DECISIONS.md#d202--the-chart-page-redesigned-part-two-your-marks-2026-12-28)
  and [D205](../../../DECISIONS.md#d205--the-chart-page-redesigned-part-four-drawing-2026-12-28),
  [the first design](../../godel-chart-design.md) and [the redesign](../../chart-page-design.md),
  [`data/indicators.py`](../../../quant_hub/data/indicators.py)
  (each formula derived), [`data/chart_bars.py`](../../../quant_hub/data/chart_bars.py),
  [`data/chart_marks.py`](../../../quant_hub/data/chart_marks.py)
  and [`data/drawings.py`](../../../quant_hub/data/drawings.py).

**Shows nothing?**
- "No stored history yet" / "Sync daily bars on the Regression page
  (Massive or IBKR), or import a CSV on the Dashboard.": no daily bars
  are stored. Do either.
- "No chart yet" / "Pick a stored series above." *(from the code)*: pick
  one.
- "1 of your lines not drawn: its days aren't stored here", under the chart:
  this source has no bar for the days the line sits on. Sync more history, or
  choose the source you drew it on.
- "your lines sit on the adjusted prices: no traded ones stored": sync the
  traded prices, and they move onto those.
- "SMA 200 needs 200 bars; `<n>` stored", under the chart: the line can't
  start. Sync more history on Regression. "SMA 200 from `<date>`" is when
  one starts inside the view.
- "`<n>` trading days with no stored bar": sync the series again. Days
  its source doesn't have stay empty.
- "split-sized gap ×0.50 on `<date>` (2:1): averages across it mislead":
  the bars before the dotted line weren't adjusted for a split. Nothing
  is rescaled. Sync the series from Massive, whose bars are.
- "closes only, so a line", or "`<n>` bars have only a close, drawn as
  dashes": the file had no open, high or low.
- "`<SYM>` · FILE · traded · adjusted prices not stored, so traded · …":
  the series is stored on one basis only, and the chart uses it.
- "`<SYM>` isn't stored: sync it on the Regression page", in red under the
  chart: the watchlist, another page or Ctrl+K asked for a symbol with no
  daily bars. What was drawn stays. Such a name is grey in the watchlist.
- "Couldn't read the watchlist's closes", with the reason *(from the
  code)*: the names still work. **⋯ → Refresh series** tries again.
- "None imported: import them on Trades", "No filings stored: fetch them
  on Filings", "No dividends stored: fetch them on Dividends", "No splits
  stored: Fetch latest on Movers" and "None watched on `<SYM>`: set one on
  Alerts", in the Marks menu: do that, and come back to Chart. "None in
  `<SYM>`" is trades stored, but not in this name.
- "`<n>` option trades not drawn", under the chart: their prices aren't on
  this axis.
- "`<n>` trades on a day with no stored bar, not drawn": usually older than
  the first bar. Sync more history on Regression.
- "outside the day's range: a split may be missing", after a trade: its
  price doesn't fit that day's candle. **Fetch latest** on Movers stores the
  last two years' splits, and syncing the series again rewrites its bars. For
  an older split there's nothing to press: the triangle is still on the right
  candle, without the dash.
- "your levels are as traded, on adjusted candles: no traded prices stored
  to scale them by" *(from the code)*: older levels sit a little high. Sync
  the traded prices too.
- "Bars must be at most 400" (or "at least 2") *(from the code)*: an
  average's length. The chart keeps the last good one.
- "Couldn't draw the chart" or "Couldn't read the local store", with the
  reason *(from the code)*: the reason says what failed.

## Prices

**Ctrl+K:** `HP`, `HCP`, or its name.

**For:** one stored security's daily bars as a table, newest first, with
each day's change, on the NYSE calendar.

**Needs:** [daily bars](../data.md#daily-bars), stored from any source:
**Sync** on Regression, **Sync 1Y history** on Markets, or **Import
CSV…** on the Dashboard. It never fetches.

**Using it:**
- **Series**, **Prices** (Traded or Adjusted) and **Window** (1W to All,
  or Dates, with From and To).
- **Export CSV…** and **Export JSON…** write the rows shown.
- **Open in Chart** draws the same series and basis as candles.

**Reading it:**
- **The summary** gives the window's change from the close before it, its
  high, low and mean close, and its bars. The rows' changes add up to it.
- **Gray rows** are NYSE holidays.
- **A "missing" row** is a trading day with no stored bar: a gap in the
  store, shown and not filled. After one, the change runs from the last
  stored close, and the note says how many days it spans.
- **On traded prices,** a split day's change is the split, and the note
  names the gap.
- It opens on traded prices: a table of levels wants prices as quoted
  ([Price bases](#price-bases)).
- How: [D133](../../../DECISIONS.md#d133--the-prices-page-hp-hcp-and-tables-that-refill-fast-2026-12-01), [`data/price_table.py`](../../../quant_hub/data/price_table.py) and
  [`data/trading_calendar.py`](../../../quant_hub/data/trading_calendar.py).

**Shows nothing?**
- "No stored history yet" / "Sync daily bars on the Regression page
  (Massive or IBKR), or import a CSV on the Dashboard.": no daily bars
  are stored. Do either.
- "No table yet" / "Pick a stored series on the right." *(from the code)*:
  pick one.
- "`<SYM>` · FILE · traded · … · adjusted prices not stored, so traded":
  the series is stored on one basis only, and the table uses it.
- "Couldn't build the table" or "Couldn't read the local store", with the
  reason *(from the code)*: the reason says what failed.

## Return histogram

**Ctrl+K:** `HRH`, or its name.

**For:** one stored security's returns against a normal, with the latest
move's percentile, the tails and a Q-Q view.

**Needs:** [daily bars](../data.md#daily-bars), as for Prices. It never
fetches.

**Using it:**
- **Series**, **Prices** (Adjusted by default), **Window** (6M to All).
- **Returns of** (Daily, Weekly, Monthly), **Periods per return**,
  **Kind** (Simple or Log), **Bins**, and the normality tests' **Test
  level**.
- **Histogram** or **Q-Q**, and **Log y**.

**Reading it:**
- **The latest move** is the return ending at the last stored bar, ranked
  against the window it isn't part of: its z-score, how many returns were
  at least that far, and how many a normal expects.
- **The moments, extremes and quantiles** are the window's.
- **The tails** set the count beyond ±1σ to ±4σ beside the normal's.
  **Normality** is Anderson–Darling and Jarque–Bera at the test level.
- **Volatility clusters:** calm and wild stretches pool into fat tails,
  so a "not normal" verdict is the usual one.
- Split-sized gaps are named on the data line and kept in the sample.
- How: D84, [`data/return_distribution.py`](../../../quant_hub/data/return_distribution.py).

**Shows nothing?**
- "No stored history yet" / "Sync daily bars on the Regression page
  (Massive or IBKR), or import a CSV on the Dashboard.": as for Prices.
- "No distribution yet" / "Pick a stored series on the right." *(from the
  code)*: pick one.
- "No Q-Q view" / "Too few returns to plot." *(from the code)*: choose a
  longer window or a higher frequency.
- "Couldn't compute the distribution", with the reason *(from the code)*,
  such as "the `<window>` window holds `<n>` returns; need 2" or "`<n>`
  weekly closes can't make a latest `<h>`-period return": choose a longer
  window, a higher frequency or fewer periods per return.
- "… · adjusted prices not stored, so traded": the series is stored on
  one basis only, and the returns use it.

## Overlay

**Ctrl+K:** `HMS`, or its name.

**For:** up to eight stored prices on one chart, each from the same base
date, as total return or as the prices themselves.

**Needs:**
- [Daily bars](../data.md#daily-bars), as for Prices.
- **Outside series that are levels,** such as an index or a price:
  [FRED's](../data.md#freds-series) dollar index, the price indexes in
  [Massive's economy data](../data.md#massives-economy-data), and
  [Shiller's](../data.md#shillers-data) price.

**Using it:**
- **Series 1 to 8,** each once, and **Window** (1M to All).
- **Change %** or **Value,** and **Log scale** for Value.
- Hover for each line's change and price on that date.
- **Zoom** with Ctrl and the wheel, drag to move along, and double-click to
  see all of it: [the mouse on a chart](../README.md#the-mouse-on-a-chart).

**Reading it:**
- **Every line starts at zero on the base date:** the last date all the
  series have on or before the window's start, so "1M" is the month's
  move. A series stored from later moves the base to its start, and the
  subtitle names it.
- **Change %** is total return on adjusted closes. **Value** is the
  prices as quoted, on a log scale by default.
- **The table** gives each series' change, volatility and deepest
  drawdown over the window, on adjusted closes.
- **Nothing is filled:** where a series has no value, the readout shows
  "—".
- How: [D134](../../../DECISIONS.md#d134--the-overlay-page-hms-eight-prices-from-one-base-date-2026-12-01), [`data/overlay.py`](../../../quant_hub/data/overlay.py).

**Shows nothing?**
- "Nothing stored yet" / "Sync daily bars on the Regression page (Massive
  or IBKR), or import a CSV on the Dashboard.": do either.
- "No overlay yet" / "Pick stored series on the right." and "No series
  chosen" / "Pick up to eight stored series on the right." *(from the
  code)*: pick one or more.
- "Each series can be chosen once." *(from the code)*: clear the repeat.
- "Couldn't overlay these series", with the reason *(from the code)*,
  such as "`<SYM>` ends `<date>`, before the `<window>` window starts
  (`<date>`): sync it, or choose a longer window": do that.
- "Every line from zero on `<date>` (`<SYM>` stored from then)": not an
  error. That series starts later, so the base moved to its start.

## Regression

**Ctrl+K:** `HRA`, `BETA`, or its name.

**For:** a series' changes on up to four others, with honest errors, β by
sampling, rolling fits, the residuals' diagnostics and the days that
move β most.

**Needs:**
- [Daily bars](../data.md#daily-bars): **Sync** on this page fetches
  them, with `[massive] key` (two years on the free plan) or IBKR (years).
  Syncing MSFT, AAPL and SPY over two years took 1 min 40 s.
- **Outside series,** any of them: [French's
  factors](../data.md#frenchs-factors), [FRED's](../data.md#freds-series),
  [Massive's economy data](../data.md#massives-economy-data) and
  [Shiller's](../data.md#shillers-data), each fetched on the Data page.

**Using it:**
- **Target,** then up to four **Regressors,** each with an optional
  **minus** for a spread.
- **Window** (6M to All), **Changes of** (Daily, Weekly, Monthly),
  **Kind** (Simple or Log) and **Prices** (Adjusted).
- **Leads and lags:** Automatic, None, or By hand with each regressor's
  offsets.
- **Rolling window** (63, 126 or 252) and **Cash rate %** for α over cash.
- **Sync history:** **Symbols**, **Source** (`ibkr` or `massive`),
  **Back** (1Y to 10Y). After a fit, Symbols holds the fit's stock
  symbols.

**Reading it:**
- **Fit:** each regressor's β, summed over its shifts, with its
  Newey–West error, the classical one beside it, and t; then α, R², T and
  the residual sd. The Blume line is a convention, not an estimate.
- **β by sampling:** daily plain, daily with the shifts, and weekly. The
  gap between the rows is the asynchrony between closes, measured. When
  the closes match, the middle row says "no shift needed".
- **Shifts:** a lead or lag is added when the closes differ in time. A
  series whose close time isn't known, such as an imported file, gets
  none: the Data card says "the target's close isn't known: no automatic
  lead or lag".
- **Rolling:** each β with its ±1.96 SE band, and R² with a dotted line at
  what noise alone gives.
- **Diagnostics:** each check with what it means and what to do;
  **Influence:** the five days that move each β most.
- How and why: D120 and D124, [`models/regression.py`](../../../quant_hub/models/regression.py) and
  [`services/regression.py`](../../../quant_hub/services/regression.py).

**Shows nothing?**
- "Nothing stored yet" / "Sync daily bars on the right (Massive or IBKR),
  or fetch French's factors on the Data page.": do either.
- "No fit yet" / "Pick a target and a regressor on the right." and "No
  regressor" / "Pick at least one regressor on the right." *(from the
  code)*: pick them.
- "Couldn't fit", with the reason:
  - "`<n>` observations; a regression needs 60: choose a longer window or
    a higher frequency, or sync more history (IBKR serves years of daily
    bars; Massive's plan two)": do one of those.
  - "`<SYM>` is the target; it can't be a regressor too": pick another.
- "Sync needs [massive] key = "…" in settings.toml, or IBKR turned on,
  then a restart. A CSV goes in from the Dashboard.", in the Sync history
  card: with neither, there's no source to sync from, so **Sync** is
  off. Add the key or turn IBKR on, then restart; or import a CSV on the
  Dashboard.
- "Name a symbol to sync" *(from the code)*: type one in Symbols.
- "`<SYM>` isn't stored" *(from the code)*: Ratio's **Open in Regression**
  named a series this page doesn't have. Sync it.

## Ratio

**Ctrl+K:** `GR`, or its name.

**For:** two stored prices as a ratio, with its bands, its volatility,
the legs' correlation, a cointegration test and a regression of one on
the other.

**Needs:**
- [Daily bars](../data.md#daily-bars) for both legs. This page has no
  Sync: Regression's fetches them.
- **Or outside series that are levels,** as for Overlay.

**Using it:**
- **Buy (A, the numerator)** and **Sell (B, the denominator).**
- **Window** (6M to All), **Changes of**, **Band window W** (20, 60, 120
  or 250) and **Prices** (Adjusted).
- **Open in Regression** carries the pair over: A as the target, B as the
  regressor.
- **Zoom** with Ctrl and the wheel, drag to move along, and double-click to
  see all of it: [the mouse on a chart](../README.md#the-mouse-on-a-chart).
  The five charts move as one.

**Reading it:**
- **Prices:** both legs rebased to 100 at the window's first common date.
- **The ratio,** on a log scale, with each date's mean and ±1σ and ±2σ
  bands from the W days before it, never itself.
- **Where it is now:** z, its rank in the window, and how often a random
  walk would be beyond ±2σ. Far from its recent average isn't a forecast
  that it comes back.
- **Volatility:** the ratio's, and the part a β-hedge would leave.
- **Correlation,** rolling, with Fisher's band. Closes at different times
  pull it toward zero.
- **Spread and cointegration:** Engle–Granger both ways and each leg's
  ADF. Two years is short, so a "no" is weak evidence. The page proposes
  no trade.
- How and why: D125, [`models/ratio.py`](../../../quant_hub/models/ratio.py).

**Shows nothing?**
- "Two stored prices needed" / "Sync daily bars on the Regression page
  (Massive or IBKR).": sync two symbols there.
- "No ratio yet" / "Pick two stored prices on the right." *(from the
  code)*: pick them.
- "Couldn't compare them", with the reason:
  - "a ratio needs two different series": pick another B.
  - "`<n>` days in the window are too few: W needs `<W + 1>`; choose a
    smaller W, a longer window or a higher frequency, or sync more history
    on the Regression page": do one of those.
- "Short history? Sync more on the Regression page.", on the Data card:
  a hint, shown with every fit.
