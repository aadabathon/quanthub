# The first run

From a fresh install to every page showing something: the settings, then
the fetches in order, then what can wait. [data.md](data.md) says what
each fetch stores and which pages read it.

**In the app,** F1 on any page opens its entry beside it. On a page with
nothing to show yet, that's at the entry's "Shows nothing?": each message
the page can show there, with the button or setting that fills it.

The times were measured on 2026-12-04, on an empty scratch store, with
Massive's and the SEC's free access. They're there to plan by: yours
depend on the network, and on how much the market and the companies have
filed since.

## 1. The settings

The first launch writes `~/.quant_hub/settings.toml`, a commented file of
the defaults (`QUANT_HUB_SETTINGS` names another file). Edit it, then
restart the app: it reads the file at startup.

```toml
[sec]
identity = "Jane Doe jane@example.com"

[massive]
key = "…"

[fred]
key = "…"

[ibkr]
enabled = false
```

- **`[sec] identity`:** your name and email. The SEC asks every program
  that downloads its filings to say who is asking. It's needed for the
  companies' facts, profiles, filings and insiders, funds' holdings, and
  the share counts behind market caps.
- **`[massive] key`:** a free key from massive.com. It's needed for daily
  bars without TWS (two years back on the free plan), every US stock's
  day, dividends, short interest, the news and the economy data.
- **`[fred] key`:** a free key from fredaccount.stlouisfed.org, 32
  lower-case letters and digits. It's needed for the VIX, the bill rates
  and FRED's other series.
- **`[ibkr]`:** optional. Leave `enabled = true` only if you use
  Interactive Brokers. Then TWS runs with its read-only API, and **Connect
  IBKR** at the top of the window connects; the app never connects on its
  own. IBKR alone brings option chains, your live accounts, and history
  deeper than two years. `[collect] chains` names the chains to snapshot
  each trading day, and [`chains`](commands.md#chains), on a schedule,
  takes them without the app.

Keep the keys out of any repository. A mistake in the file never stops
the app: the log names it, and that setting keeps its default.

## 2. The fetches, in order

Massive's free plan allows five requests a minute, and every Massive
fetch shares that pace: two at once queue behind each other. So the order
below runs one at a time, and the no-key fetches go first.

| # | Page: button | Needs | Stores | Took |
|---|---|---|---|---|
| 1 | Data: **Fetch Ken French** | nothing | French's daily factors since 1926 | 1.5 s |
| 2 | Data: **Fetch FRED** | `[fred] key` | the VIX, the bill rates and six more series | not measured |
| 3 | Data: **Fetch economy** | `[massive] key` | the Treasury curve, inflation, labor and the funding rates | 51 s |
| 4 | Movers: **Fetch latest** | `[massive] key`, and `[sec] identity` for the caps | the latest two sessions of every US stock, the ticker list, the splits and five quarters of share counts | 3 min 32 s; about 7 s more since D180, for the diluted shares |
| 5 | Heatmap: **Fetch holdings** | `[sec] identity` | SPY's and the eleven sector funds' N-PORT reports (1,051 lines), and each holding's ticker (503) | 2 min 19 s |
| 6 | Regression: **Sync**, `SPY MSFT AAPL`, Massive, 2Y | `[massive] key` | 499 sessions of daily bars for each, on both bases | 1 min 40 s |
| 7 | Financials: **Fetch from SEC**, `MSFT` | `[sec] identity` | the company's facts (8,215) | 0.4 s |
| 8 | Filings: **Fetch from SEC**, `MSFT` | `[sec] identity` | its profile and filing index (4,550 filings) | 0.4 s |
| 9 | Dividends: **Fetch from Massive**, `MSFT` | `[massive] key` | its dividends: 91, from 2004 | 12 s |
| 10 | Short interest: **Fetch from Massive**, `MSFT` | `[massive] key` | its short interest: 214 reports, from 2017 | 13 s |
| 11 | Insiders: **Fetch insiders**, `MSFT` | `[sec] identity` | two years of its insiders' filings (259) | 27 s |
| 12 | News: **Fetch**, `MSFT` | `[massive] key` | 90 days of the articles naming it (1,211) | 13 s |
| 13 | Description: **Fetch all**, `AAPL` | both | steps 7 to 10 for one more company | 25 s |
| 14 | Holders: **Fetch holders** | `[sec] identity` | the SEC's two newest 13F windows: 23,673 filings, 1,519,723 holdings of the mapped names, and every security's totals | 1 min 20 s |

From step 4 on, Ctrl+K finds any US company or ETF by its ticker or its
name, and lists the pages for it
([how](README.md#finding-a-company-or-a-fund)).

FRED wasn't measured: the machine had no FRED key. It fetches eight
series. After the first thirteen steps the store was 39 MB; step 14,
measured on 2026-12-18, adds about 118 MiB.

**What each step makes show:**
- **1** feeds Regression's factors, the Hedge Lab's β proxy, What-if's
  crash stress and the Desk's tail voice.
- **2** and **3** feed Regression, and Ratio and Overlay where a series is
  a level.
- **4** fills Movers, and World's Last and Day. With **5**, the Heatmap
  shows its tiles, colored by the latest session. The Heatmap's weights
  move with each price since the fund's report date, which needs a session
  in the week up to it (Backfill, in section 5).
- **6** fills Chart, Prices, Return histogram, Regression, Ratio and
  Overlay for those symbols, and the closes for the Earnings matrix's multiples,
  Description's β on SPY, and the yields on Dividends.
- **7** fills Financials and the Earnings matrix (its **Show** needs no
  fetch of its own). **8** fills Filings.
- **6** to **12** together fill Description and Events for MSFT. Events'
  own **Fetch** takes what it reads (steps 8 to 12) for each company you
  enter, or for the watchlist.
- **6**, **7** and **8** fill Earnings for MSFT: its releases, their moves
  and quarters. Its priced moves need option chains from IBKR (section
  4's chains, or the page's **Fetch the release's chain**), and its next
  release needs a release a year back in the index.
- **13** is the quick way for one company: one button for its SEC and
  Massive parts. Its insiders come from the Insiders page's own fetch.
- **14** fills Holders for every name **5** mapped: MSFT's 6,361
  managers, for instance. Its institutional share needs the company's
  facts (step **7**, or **13**).
- **Valuation:** **Load** a ticker. It fetches the facts when they're a
  day old, so after step 7 MSFT loads at once.
- **Markets:** **Add** symbols to the watchlist, then **Refresh**. Quotes
  come from the page's source: IBKR's need TWS, and Massive's free plan
  has none, so its rows say so. **Sync 1Y history** stores a symbol's year.

## 3. Your book

These read your broker's files, so they weren't timed; each import is
local.

1. **Portfolio: Import…** your broker's positions export (one file per
   account, from the same day), or **From IBKR**. Then **Analyse** fetches
   the holdings' bars it lacks from the source you pick. Until an import,
   Portfolio, What-if and the Hedge Lab use an example portfolio, and say
   so.
2. **Trades: Import history…** your broker's transaction history. Then
   **Measure timing** and **Measure returns**.
3. **Desk: Take a snapshot now.** The Desk's book is the newest positions
   export, rolled forward by every trade imported since its day. So it
   needs an export; the history keeps it current. A snapshot read **From
   IBKR** doesn't count.
4. **The daily run:** schedule `py -3.12 -m quant_hub.snapshot` once a day,
   before the open (the main README's "Getting started"). It checks your
   [alerts](commands.md#alerts), if you've set any, scores what's due, takes the day's snapshot, fetches the held names' news and,
   once you've started it, the [futures positioning](commands.md#positioning), and backs
   up the store.

What-if and the Hedge Lab then read the book as Portfolio analyses it.

## 4. Pages that need nothing

- **The Simulator** runs from its own parameters.
- **The labs and Research** each offer a synthetic world, where the truth
  is known: the GARCH, Kalman and Markov labs, the Volatility Lab's
  **Generate & fit**, the Options Lab's manual inputs, and Research's
  worlds. On a real symbol they read daily bars, fetching what they lack
  from the source you pick.
- **The Volatility Lab and the Options Lab** read option chains, which
  need IBKR: **Fetch & fit** with the source `ibkr`. The Hedge Lab's
  "today's shape" reads the newest stored chain of SPX, else SPY, with the
  VIX from step 2.

Each lab's entry, with what it reads on which source, is in
[pages/labs.md](pages/labs.md).

## 5. What can wait

- **Backfill two years** on Movers: every missing session in the plan's
  two years, newest first, one request each at Massive's pace. About 500
  requests at 12.5 s is some 1¾ hours (estimated from the spacing, not
  measured). The Heatmap only needs a session in the week up to its
  fund's report date: **Stop** once the backfill is past it, and run it
  again later to resume. World's 52-week column needs the newest year,
  about 52 minutes. On this run, SPY's newest report was dated
  2026-09-30, 44 sessions before the two fetched: about nine minutes.
- **Fetch** on World: the few older sessions its changes run from, the
  splits and its funds' distributions. After step 4 that's five
  requests, about a minute.
- **Fetch history** on Insiders: the SEC's quarterly insider files for
  every company, three years; **Back to 2006** takes them all. It feeds
  the **Across companies** view.
- **Fetch 2 years** on News: the free plan's whole reach, for the
  companies entered.
- **Fetch 8 quarters** on Holders: six more 13F windows, about 510 MiB to
  download, for each security's holders and institutional share over
  eight quarters.
- **Longer daily bars:** Regression's **Sync** at 5Y or 10Y needs IBKR;
  Massive's free plan stops at two years. Ctrl+K's **Sync index history
  from IBKR** brings SPX and the VIX as deep as IBKR serves them.
- **The century series:** French's are step 1 already. **Import Shiller
  CSV…** on Data reads your download of Shiller's `ie_data.xls`, from 1871.
- **Futures positioning:** `py -3.12 -m quant_hub.positioning --fetch`
  ([the command](commands.md#positioning)) takes every CFTC report since
  2006, with no key, in about 8 seconds. The daily run then keeps it
  current.
- **Option chains each day:** set `[collect] chains`, and each trading
  day's first connection after 09:45 New York snapshots them.
