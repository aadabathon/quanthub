# The user guide's G5: empty pages that name their fix — the design

**Status: approved 2026-12-05 (D159), every decision as recommended**
(section 10). Question 4, where two approvals differed, was asked again
and settled the same day: reset once. **G5a is built (D160):** the quote
test, `Note(reading=True)` on the 22 explanations, the guide caught up
and the README's links, with no text on a page changed. **G5b is built
(D161):** every empty page names its fix, with the four behaviours of
section 6. **G5c is built (D162):** B1 to B5 of section 5 and item 14,
so G5, and the guide, are done. G5 is the last milestone of the user
guide (D150, [guide-plan.md](guide-plan.md) section 6), and the one that
changes code. It's built as three pull requests, G5a, G5b and G5c,
each on the maintainer's go (**do not build ahead**, AGENTS.md hard rule
5). The examples use MSFT and AAPL; SPY stands for the market.

**What G5 is, from the plan:**
- each page's empty state names the page and button that would fill it,
  with [data.md](guide/data.md) as the checklist;
- the README's page paragraphs become links into the guide;
- a test that the guide quotes each page's empty-store text (amendment c,
  D155);
- the 24 messages, or behaviours, that G2 to G4b found wrong or confusing:
  D155 (5), D156 (6), D157 (7) and D158 (6).

Contents:
1. How this was checked
2. The 24
3. Also found
4. The checklist: which empty pages don't name their fix
5. The behaviours that change a number
6. The behaviours that don't
7. Messages a service shares
8. The quote test
9. The split
10. The answers (approved)
11. Fit with the hard rules

## 1. How this was checked

- **The code:** `origin/main` at `d54b83d` (D158 merged). Each item below
  was found in the code, with its file and line.
- **The pages:** a probe built the app on an empty scratch store,
  offscreen, with extensions off, opened all 32 pages and read their text
  from the widgets. Three settings:
  - IBKR off, no keys;
  - IBKR on but never connected, no keys (a fresh clone's default);
  - IBKR off, a fake Massive key and a fake SEC identity.

  Sockets were blocked, so nothing reached the network or a broker. The
  stores were in a scratch folder, never `~/.quant_hub`.
- **What the probe can't see:** messages that need data or a button press.
  G2 to G4b found those with staged stores; their notes are in D155 to
  D158.

## 2. The 24

**Class:**
- **Wording:** only the text changes.
- **Behaviour:** what the page does changes, but no number it shows.
- **Number:** a behaviour that changes a number someone might act on. Each
  has a short design in section 5.

Lines are as of `d54b83d`. Paths are under `quant_hub/`.

| # | Page | Now | Proposed | Class | PR |
|---|---|---|---|---|---|
| 1 | Prices, Return histogram | "Import a CSV of daily bars on the Dashboard, or connect IBKR and use “Sync 1Y history” on the Markets page." (`gui/pages/prices.py:315`, `returns.py:117`). Names neither Massive nor Regression's Sync. | "Sync daily bars on the Regression page (Massive or IBKR), or import a CSV on the Dashboard." That's Overlay's text, so the three read the same. | Wording | G5b |
| 2 | Regression | With neither IBKR nor a Massive key, the Source list is empty. Sync says "Synced from", and the card `<SYM>: "unknown data source ''…"` (`gui/pages/regression.py:394`, `:783`; `services/market_service.py:67`). | With no source, Sync is disabled, and the card says: "Sync needs [massive] key = "…" in settings.toml, or IBKR turned on, then a restart. A CSV goes in from the Dashboard." | Behaviour | G5b |
| 3 | Markets | Sync 1Y history from `synthetic` says "`<SYM>`: 261 bars available … (synthetic)" and stores nothing (D23). The Details still say "Nothing stored for `<SYM>` yet. Sync to fetch …" (`gui/pages/markets.py:386`, `:417`). | Sync is disabled while the source is `synthetic`, and the Details say: "Synthetic prices are made up and never stored: pick another source to sync." | Behaviour | G5b |
| 4 | Movers | Without `[sec] identity`, no row has a market cap, so the $2B default minimum drops every row. The table says "No rows pass the filters" over the session's notes (`gui/pages/movers.py:322`). | When no row has a cap and a minimum is set: "No row has a market cap: caps need [sec] identity. Set Minimum market cap to Any, or add the identity, restart and press Fetch latest." | Wording | G5b |
| 5 | Heatmap | Sized by market cap with no caps (the watchlist always), the map is blank. Only the subtitle says "`<n>` without a market cap not drawn" (`gui/pages/heatmap.py:339`). | An empty state: "No stock has a market cap" / "Caps need [sec] identity, then Fetch latest on the Movers page. Or size by Weight or Equal." | Wording | G5b |
| 6 | Description | Its cards say "press Fetch from SEC" and "press Fetch from Massive". Its own button is **Fetch all** (`services/fundamentals.py:157`, `:195`, `:231`; `services/corporate_actions.py:114`). | The service says what's missing; the page adds its own button: "…: press Fetch all" (section 7). | Wording | G5b |
| 7 | Insiders | "`<SYM>` isn't in the stored SEC ticker map: Fetch from SEC updates it" and "…: press Fetch from SEC". Its **Fetch insiders** stores both (the same service lines, shown at `gui/pages/insiders.py:447`). | "…: press Fetch insiders" (section 7). | Wording | G5b |
| 8 | Events | "no splits stored: Movers' Fetch stores every US stock's splits (Massive)" (`services/company_events.py:147`). The button is **Fetch latest**. | "no splits stored: Fetch latest on the Movers page stores every US stock's splits (Massive)". | Wording | G5b |
| 9 | Valuation | Price from opens on `synthetic` while IBKR is off, even with a Massive key. Get price gives a made-up quote and uses it for the margin of safety (`gui/pages/valuation.py:250`, `:631`). | B1: the one default, and a made-up price says it's made up. | Number | G5c |
| 10 | Financials | After a failed lookup, the card above still names the company shown before. `_on_failed` resets the table, not the subtitle (`gui/pages/financials.py:283`). | A failed lookup clears the card's subtitle. | Behaviour | G5b |
| 11 | Events, News, Insiders | "the Markets watchlist is empty" (`services/company_events.py:126`) beside "the Markets watchlist has no tickers" (`services/news.py:110`); "1 insider filings" (`gui/pages/insiders.py:427`). | One wording, Events': "the Markets watchlist is empty: add symbols on Markets". "1 insider filing". | Wording | G5b |
| 12 | Portfolio | Prices from opens on `synthetic` while IBKR is off. After an import, every risk number for your own holdings is made up; What-if and the Hedge Lab's today's mix inherit it (`gui/pages/portfolio.py:394`, `services/book.py:139`). | B1, and a warning while your own holdings are priced from `synthetic`. | Number | G5c |
| 13 | What-if | Reads the book once, the first time it's shown (`gui/pages/whatif.py:224`). An import or a settings change on Portfolio isn't seen until a restart. | B4: read it again when it has changed; a comparison shown before says it's out of date. | Number | G5c |
| 14 | Portfolio | "No portfolio yet" / "Import a positions CSV, or look at the example." while the example needs the same unconnected `ibkr` (`gui/pages/portfolio.py:232`). | Offer the example only when it can be priced. Otherwise "Import a positions CSV." and what would price the example. It lands with B1, whose default it depends on. | Wording | G5c |
| 15 | Trades | As held reads SPY adjusted, with no fallback. With only traded closes stored it says "No closes for: SPY." (`services/activity.py:277`, `gui/pages/trades.py:451`). | B2: SPY through D38's fallback (adjusted, else traded), and the note says which. | Number | G5c |
| 16 | Dashboard | "Import a CSV of daily bars from the Market data card's menu, or connect IBKR and use “Sync 1Y history” on the Markets page." (`gui/pages/dashboard.py:89`). | "Import a CSV of daily bars from this card's menu, or sync daily bars on the Regression page (Massive or IBKR)." | Wording | G5b |
| 17 | Hedge Lab | Also try holding: "no `<SYM>` bars are stored: sync it on Markets first" (`services/hedge.py:245`). Markets' Sync fetches a year, traded only. | "no `<SYM>` bars are stored: sync it on the Regression page". | Wording | G5b |
| 18 | Desk, What-if, Hedge Lab | `python -m quant_hub.snapshot` (`gui/pages/desk.py:92`; `desk.py:338`, `:343`); "1 claims" (`gui/pages/desk.py:295`); "… Import positions on the Portfolio page" with no period (`services/book.py:179`). | `py -3.12 -m quant_hub.snapshot`, as the README and the guide say; "1 claim"; the period. | Wording | G5b |
| 19 | Markov Lab | "BIC chose `<n>` regimes; this world has `<m>` …" whenever the fit's count isn't the world's, including a count picked by hand (`gui/pages/markov_lab.py:548`). | "You chose `<n>` regimes; …" when the count isn't Auto (BIC). | Wording | G5b |
| 20 | GARCH, Kalman and Markov Labs, Research | Refuse a series stored traded only on their default Adjusted: "`<SYM>` was imported with traded prices only: choose Traded, …" (`services/file_import.py:189`). Prices, Return histogram, Regression and Ratio use traded and say so (`services/regression.py:421`, `gui/pages/prices.py:328`). | B3: the three labs use traded and say so; Research keeps refusing. The maintainer's call. | Number | G5c |
| 21 | Volatility, GARCH, Kalman and Markov Labs | The Volatility Lab's Compare with history opens on `synthetic` whatever is keyed (`gui/pages/volatility_lab.py:145`). The three labs' Market history opens on `synthetic` while IBKR is off (`garch_lab.py:156`, `kalman_lab.py:214`, `markov_lab.py:304`). | B1. | Number | G5c |
| 22 | Volatility Lab, Options Lab | "no saved `<SYM>` chain yet: fetch one from a live source first" (`services/option_chains.py:57`) and "Fetch one in the Volatility Lab (Market chain mode) first." (`gui/pages/options_lab/underlying.py:233`). Neither names IBKR, the only live source. | "no saved `<SYM>` chain yet: fetch one on the Volatility Lab's Market chain with the source ibkr (IBKR on and connected)". | Wording | G5b |
| 23 | Options Lab | After Surface, Flat σ keeps the chain's spot, and a loaded underlying turns EDITED, "edited by hand", though nothing was typed. "Edited" is found by comparing values (`gui/pages/options_lab/underlying.py:250`–`272`). | "Edited" means typed: set by the field's own edit signal. The chain's spot says "spot: the chain's". No number moves. | Behaviour | G5b |
| 24 | Research, Volatility Lab | "Test P&L:2020-12-22" (`gui/pages/research/page.py:344`); "day(s)" (`gui/pages/volatility_lab.py:976`, `services/vol_context.py:252`); "PDF(s)" (`gui/pages/research/library.py:157`); "fit(s)" (`research/page.py:349`). | A space after the colon; singular or plural by the count. | Wording | G5b |

**By class:** 14 wording, 4 behaviours and 6 numbers. Item 14 is wording,
but its text depends on B1's default, so it goes with B1.

## 3. Also found

Not in D155 to D158's lists. Each is small, and each goes with its class.

- **(a) Markets opens on `synthetic` quotes even with a Massive key**
  (D155's "also seen"; `gui/pages/markets.py:126`). It's B1's.
- **(b) "Updated 6 quote(s)" and "Refreshing 6 quote(s)"**
  (`gui/pages/markets.py:247`, `:274`): wording, with item 24.
- **(c) The labs say "not connected to IBKR" and nothing else**
  (`broker/ibkr.py:572`): the GARCH, Kalman and Markov Labs, Research,
  the Options Lab's Load and the Volatility Lab's history. Portfolio adds
  "Press Connect IBKR (top right): TWS being open isn't enough."
  (`gui/pages/portfolio.py:609`). Section 7.
- **(d) French's and FRED's hints name only Ctrl+K:** "french/ff3.mkt_rf
  hasn't been fetched yet (Ctrl+K: Fetch Ken French factors)"
  (`services/external_data.py:254`), on What-if, the Hedge Lab and the
  Desk. Proposed: "(Fetch Ken French on the Data page, or Ctrl+K: …)",
  and the same for FRED.
- **(e) The Desk names no fix twice:** "no holding could be priced from
  `<source>`" (`services/desk.py:340`) and "… Regimes need French's
  market history in the store." (`gui/pages/desk.py:622`). Proposed:
  "…: sync their bars on the Regression page, or pick another Prices
  from" and "… Regimes need French's factors: Fetch Ken French on the
  Data page."
- **(f) Trades' "No closes for: `<SYM>`."** names no fix. Proposed:
  "No closes from `<source>` for: `<SYM>`. Sync them on the Regression
  page." It's item 15's note, so it lands with B2.
- **(g) The Data page has no "Shows nothing?".** Its entry is data.md's
  "The Data page". Empty, its header says "0 outside series · 0 funds ·
  0 chain snapshots · 0 price histories" (`gui/pages/data.py:247`).
  Proposed: with nothing stored, "Nothing stored yet: Fetch Ken French
  needs no setting; each card says what the others need." The entry gains
  the part (G5a).
- **(h) The Earnings matrix's SEC identity note** isn't quoted in its own
  entry, which says "the same as Financials'". Guide only (G5a).
- **(i) Still open from D154:** the Dividends and Short interest reading
  notes say Massive's free plan serves two years; it served more. The
  maintainer's answer (question 7) is B5.

D154's other stale text, the settings' `[sec]` comment, has since been
fixed (`config.py:16`, `:147`).

## 4. The checklist: which empty pages don't name their fix

[data.md](guide/data.md)'s table says, for each kind of data, the button
and page that fetch it. Each page's empty state was set against it.

**Already name their fix,** and stay as they are: Markets' "Nothing
stored …", Movers, Heatmap (D151), Overlay, Regression, Ratio,
Financials, Earnings matrix, Filings, Dividends, Short interest, News,
Valuation, Simulator, Research's "Start with a control", and the
companies' "Enter a ticker" pages.

**Don't, or name the wrong one:**

| Page | Empty, it says | Fixed by |
|---|---|---|
| Dashboard, Prices, Return histogram | IBKR's Sync on Markets only | items 1, 16 |
| Markets | "Updated 6 quote(s) from synthetic": made-up quotes, no fix | B1, (b) |
| Data | "0 outside series · 0 funds · …" | (g) |
| Description, Insiders | buttons they don't have | items 6, 7 |
| Events | "Movers' Fetch" | item 8 |
| Desk | "no holding could be priced from `<source>`"; regimes | (e) |
| Portfolio | the example it can't price | item 14 |
| Trades | "No closes for: SPY." | item 15, (f) |
| What-if, Hedge Lab, Desk | French's and FRED's Ctrl+K only | (d) |
| Hedge Lab | "sync it on Markets first" | item 17 |
| GARCH, Kalman, Markov Labs, Research, Options Lab, Volatility Lab | "not connected to IBKR" | (c) |
| Options Lab, Volatility Lab | "a live source" | item 22 |
| Movers, Heatmap (by market cap) | the filters, a blank map | items 4, 5 |
| Regression (no source) | "unknown data source ''" | item 2 |

## 5. The behaviours that change a number

Each is in G5c, with its test. B1 changes a default a user may have relied
on, so G5c's decision records all five.

### B1. One default for "Prices from" (items 9, 12, 14, 21, and (a))

- **What's wrong:** a source list is `synthetic`, `file`, then `ibkr`
  (when on) and `massive` (when keyed) (`core.py:218`). Five pages open
  on `ibkr`, else the first in the list, so with IBKR off they open on
  `synthetic`, made-up prices:
  - Markets' quotes (`gui/pages/markets.py:126`);
  - Valuation's Get price (`valuation.py:250`);
  - Portfolio's book (`portfolio.py:394`, `services/book.py:139`), and
    with it What-if's and the Hedge Lab's;
  - the GARCH, Kalman and Markov Labs' Market history;
  - the Volatility Lab's Compare with history, `synthetic` always.

  Three pages already don't: the Desk and Regression use
  `services/desk.py:158`'s `default_source` (Massive when keyed, else IBKR
  when on, else `file`), and Trades leaves `synthetic` out
  (`gui/pages/trades.py:199`).
- **The fix:**
  - **one rule,** the Desk's: Massive when keyed, else IBKR when on, else
    `file`. It becomes `MarketService.default_source()`, read from the
    sources the service holds, so it can't name one that isn't there.
    Every page above uses it, and so do the Desk, Regression, Trades and
    the `snapshot` and `trades` commands (question 1).
  - **Only a first open changes.** A saved choice is kept, but for one.
    Portfolio saves its source each time it's hidden
    (`gui/pages/portfolio.py:519`), so a store that opened Portfolio with
    IBKR off already holds `synthetic`. G5c resets that saved `synthetic`
    once to the default (question 4):
    - a saved `synthetic` without G5c's mark is read as no choice, so the
      default applies;
    - the page saves the mark with its next save. `portfolio_settings`
      (`services/book.py:139`) reads the same way, so What-if and the
      Hedge Lab agree with the page before then;
    - a `synthetic` picked after that is kept, and warned.

    The other pages keep a saved choice. Then:
  - **A warning wherever your own data is priced from `synthetic`:**
    Portfolio with an import, Valuation's Get price, What-if's and the
    Hedge Lab's today's book, and the Volatility Lab's premium. For
    example: "Priced from synthetic: made-up prices, not your holdings'.
    Pick massive, ibkr or file in Prices from." The example portfolio on
    `synthetic` isn't warned: it's an example.
  - **`synthetic` stays in each list:** the labs and the example need it.
  - **Item 14:** Portfolio offers the example only when its source can
    price it; otherwise its empty state says what would.
- **What changes:** with a Massive key and IBKR off, Portfolio's risk,
  Valuation's margin of safety, the labs' Market-history fits and the
  Volatility Lab's variance premium come from Massive's bars, not made-up
  ones. With no key and IBKR off, they come from `file`, or say nothing
  is stored and what fills it. Markets with neither shows each row
  UNAVAILABLE, "imported files have no live quotes" (question 2).
- **Its test:** each of the five pages, built three ways: a fake Massive
  key opens on `massive`; IBKR on and no key, `ibkr`; neither, `file`.
  On Portfolio, a `synthetic` saved before G5c opens on the default
  (`portfolio_settings` too), and one picked after is kept and warned.
  On the other pages, a saved `synthetic` is kept, and warned where it
  prices your data. A unit test of `default_source()`.

### B2. Trades' As held reads SPY like Portfolio does (item 15)

- **What's wrong:** As held reads the benchmark adjusted, with no
  fallback (`services/activity.py:277`). A CSV with only `close` loses the
  "same dollars in SPY" line, and the note says "No closes for: SPY."
  Portfolio falls back and says so.
- **The fix:** read SPY through `MarketService.get_return_history`
  (D38: adjusted, else traded). The note says "SPY on traded closes, so
  its dividends show as drops." Your holdings stay as they are: traded,
  valued as held.
- **What changes:** SPY's line appears where it was missing. On traded
  closes it trails SPY's total return by its dividends, and the note says
  so.
- **Its test:** SPY stored traded only: the benchmark is there, with the
  note. SPY stored adjusted: as before.

### B3. A traded-only series on Adjusted (item 20)

- **What's wrong:** the same series and the same Adjusted choice give
  two answers. Prices, Return histogram, Regression and Ratio use traded
  and say "adjusted prices not stored, so traded". The GARCH, Kalman and
  Markov Labs and Research refuse. A CSV with only `close` meets it first.
- **The options:**
  - (a) all fall back, and say so;
  - (b) all refuse, the four pages too;
  - (c) the three labs fall back; Research keeps refusing.
- **Recommended: (c).** A dividend is one small return among hundreds:
  GARCH's σ, the Kalman level and the Markov regimes barely move, and the
  fit's subtitle says traded. Research's P&L is a sum of returns: on
  traded prices a held leg misses every dividend, which is a number you
  act on. Its message already says what to do (question 3).
- **The fix, for (c):** the labs ask for adjusted; on
  `BasisUnavailableError` they ask for traded and add the note, as
  `get_return_history` does for pages with no Prices choice.
- **What changes:** the three labs show a fit on traded prices where they
  showed an error.
- **Its test:** each lab on a `file` series stored traded only, Prices
  Adjusted: it fits, and its subtitle says "adjusted prices not stored, so
  traded". Research still refuses.

### B4. What-if reads the book again when it changes (item 13)

- **What's wrong:** What-if reads today's book only while it has none
  (`gui/pages/whatif.py:224`). An import, or a changed Prices from or
  Lookback on Portfolio, isn't seen until a restart, and nothing says so.
- **The fix:** on each show, a cheap check off the GUI thread: the
  newest positions import, and Portfolio's saved settings. If either has
  changed since the book was read, read it again. What's on screen stays
  until the new read lands, as D151 does for the Heatmap. A comparison
  already shown stays, and says "Today's book has changed since: press
  Compare again." Nothing is recomputed unasked.
- **What changes:** What-if's today's book, and each comparison made
  after, are the book as now imported and set.
- **Its test (GUI smoke):** What-if shown; positions imported and
  Portfolio's source changed; What-if shown again: the context names the
  new book, and the comparison before says it's out of date.

### B5. Dividends and short interest count from what was served ((i), question 7)

Added on approval: question 7 was answered yes.
- **What's wrong:** a fetch records that it covers two years back
  (`services/corporate_actions.py:99`, `PLAN_HISTORY`, D140), whatever
  Massive served. G1 saw MSFT's dividends from 2004 (91) and its short
  interest from 2017-12-29 (214 reports, twice a month). Each looks
  complete. The store keeps them all, yet the pages count from two years
  back:
  - Dividends' 3-year growth says it "needs dividends back to `<date>`";
  - the yield chart starts two years back;
  - Description's 5-year average yield is missing.

  The reading notes say "Massive's free plan serves two years"
  (`gui/pages/dividends.py:61`, `short_interest.py:57`,
  `description.py:89`).
- **The fix:**
  - **A fetch covers from its earliest record,** or two years back,
    whichever is earlier. So it never claims less than D140 did.
  - **A store fetched before** is read the same way: the earliest stored
    record, or the stored `covers_from`, whichever is earlier. Every
    stored record came from a fetch that asked for all of them, so no
    refetch or schema step is needed.
  - **The notes,** and the docstrings that say two years
    (`data/dividends.py:39`, `data/description.py:203`,
    `services/corporate_actions.py:8`), say the history starts at the
    earliest record Massive served.
- **What changes:** where Massive served more than two years, Dividends'
  3-year growth and the yield chart reach back to the first record, and
  Description's 5-year average yield shows.
- **Its test:**
  - a fetch that served records from 2004 covers from the first one;
  - a fetch that served a year of records covers two years back, as now;
  - an old store, holding two years' coverage and records from 2004,
    reads from 2004.

## 6. The behaviours that don't

Each is a few lines, and changes what the page says or offers, not what it
computes. They go in G5b, each with a GUI smoke test.

- **Regression's Sync with no source (item 2):** Sync disabled, the card
  saying what it needs.
- **Markets' Sync on `synthetic` (item 3):** Sync disabled while the
  source is `synthetic`, the Details saying why. After B1, `synthetic` is
  never the default, so this is only met by choice.
- **Financials' subtitle (item 10):** a failed lookup clears it.
- **The Options Lab's EDITED (item 23):** set when you type in Spot or
  Vol, cleared by Load, Surface or Flat σ.

## 7. Messages a service shares

Some messages are written in a service, which several pages use, and name
the button of only one of them. Three changes, all in G5b:
- **"Not stored" messages** (`services/fundamentals.py:157`, `:195`,
  `:231`; `services/corporate_actions.py:114`). They raise a small
  `NotStoredError(ValueError)` that keeps what's missing and the fix
  apart: `str()` gives both, as now, so Financials, Filings, Dividends
  and Short interest read as before. Description and Insiders replace the
  fix with their own button: "no SEC filings stored for MSFT: press
  Fetch all". A plain `ValueError` subclass, so every `except ValueError`
  still catches it.
- **"Not connected to IBKR":** one helper in `gui/pages/base.py` adds
  "press Connect IBKR (top right), or pick another source" to a
  not-connected error. The labs use it, and Portfolio's own hint becomes
  it. The broker's message stays as it is: the `snapshot` and `trades`
  commands show it too, and have no button.
- **French's and FRED's hints** (`services/external_data.py:254`) name the
  Data page's button beside the Ctrl+K command.

## 8. The quote test

`tests/test_guide_empty_states.py`, new, in G5a.

**What it collects.** Each page the app registers (`_sections`) is opened
with `MainWindow.show_page`, then the test waits until every job it
submitted has called back. G4b's probe counted jobs in flight this way:
an empty queue isn't enough, since a job may be running. It then reads
what's visible:
- every `EmptyState`'s title and body;
- the page header's status line;
- every `Note`, except the ones marked as explanations (below).

Card subtitles aren't read: on an empty store they describe the card,
and once there's data they're data. Tooltips aren't read either.

**Explanations aren't messages.** 22 notes on an empty store explain how
to read the page, such as Movers' "Each list ranks one stored session …".
They belong in "Reading it", in the guide's own words. `Note` gains
`reading=True`, set on those 22. A note without it must be quoted, so a
new note is a message unless its author says otherwise (question 5).

**How a message matches.**
- The page's entry is its "Shows nothing?" part, with backticks and
  *(from the code)* taken out and white space made single. The Data page's
  is data.md's "The Data page", which gains the part.
- A message is split at " · ", which the pages put between independent
  notes. Each piece must be found in the entry.
- In the message, a date (`2026-12-05`, `Dec 05, 2026`), a time, a number
  (`2,520`, `4.00%`), a capitalised word of up to five letters (`SPY`,
  `MSFT`) or a source's name (`synthetic`, `file`, `ibkr`, `massive`,
  `stored`) may be in the guide as itself, or as any placeholder in angle
  brackets: `<date>`, `<n>`, `<SYM>`, `<source>`.
- Nothing else is loose. A quote is the whole message, so where the guide
  shortens one with "…" today, G5a writes it out.
- Messages with straight quotes inside, such as `[massive] key = "…"`,
  match as they are: the test searches the entry for the message, rather
  than cutting the entry into quotes.

**The settings it runs.** Two builds, each once per test module:
- IBKR off, no keys;
- IBKR on and never connected, no keys: a fresh clone's default.

A third, with a fake key and identity, showed nothing new on an empty
store: it only hides the setup notes. Sockets are blocked inside the test,
so a page that fetches as it opens can't reach the network.

**How long it takes,** measured on this machine:
- 3 s to build the app;
- 16 to 17 s to open the 32 pages, of which the Markov Lab's first fit is
  3.7 s and waiting for quiet is about 10 s;
- with a shorter wait for quiet (0.1 s, not 0.3 s), about 10 s a build.

So about 25 to 40 s for both builds. The suite takes about 19 minutes on CI
(`windows-latest`, under a 30-minute limit).

**Pages that need a fetch to show anything** show their empty state, and
that's what's tested. The messages after a fetch, or with data, are G2 to
G4b's lists, kept by review and the AGENTS.md rule, as the plan says. A
later stage could seed the suite's fixtures (G3 and G4a's probes did), but
that's not in G5.

**Where it starts.** On today's code, with IBKR off, 38 texts aren't
quoted: the 22 explanations, and 16 messages. These are:
- the labs' and the Simulator's first-run headers, such as "Fitted
  `<n>` returns in `<n>` iterations";
- Data's empty state, its header and three setup notes;
- Markets' "Updated `<n>` quote(s) from synthetic at `<time>`";
- the example portfolio's header;
- What-if's header and its note;
- the Earnings matrix's identity note.

IBKR on adds two: Portfolio's "No rolling β yet" and What-if's "Today's
book can't be read: …". G5a quotes them all, so the test passes on the
code as it is, before G5b changes any text.

**When it fails,** it names the page, the setting and the message, and
says: quote it in the entry's "Shows nothing?" with its parts as
placeholders, or mark the note `reading=True` if it explains rather than
reports.

## 9. The split

Three pull requests, each with its own decision, in this order:

1. **G5a: the quote test, with the guide caught up, and the README's
   links.** No text on a page changes. It adds the test, `reading=True`
   on 22 notes, the 18 quotes the guide lacks, Data's "Shows nothing?",
   and the README's page paragraphs as a line and a link each.
   `tests/test_guide.py` gains a check that the README links each page's
   entry.
   - **Why first:** each later change to a page's text then fails until its
     guide entry says the same.
   - **Why the README here:** it's documents only, like the rest of G5a,
     and its check sits beside the test.
2. **G5b: every empty page names its fix.** Items 1 to 8, 10, 11, 16 to
   19 and 22 to 24, and (b) to (h). Fourteen are wording, and four are the
   small behaviours of section 6. Each changes the code's text, the
   guide's quote and a test, in the same commit.
   - **Why with the behaviours:** they too change what a page says or
     offers, each in a few lines.
3. **G5c: the prices behind the numbers.** B1 to B5, and item 14. Its
   decision records the default, what B3 chose, and B5's coverage.
   - **Why alone:** these change numbers. A reader checks them apart from
     text, with the tests that pin each number's source.

If G5b reads too long, its four behaviours can be their own pull request.

## 10. The answers (approved)

Approved 2026-12-05 (D159), in two chats: "yes to all eight, as
recommended" and "Yes, as recommended". The two agreed except on question
4, which was asked again the same day and settled: reset once.
1. **The default for Prices from:** one rule, Massive first, as the Desk,
   Regression and Trades already do (B1).
2. **Markets with no key and IBKR off** opens on `file`. Every row says
   imported files have no live quotes.
3. **A traded-only series on Adjusted:** the GARCH, Kalman and Markov
   Labs use traded and say so; Research keeps refusing (B3).
4. **A saved `synthetic` on Portfolio is reset once** to the default,
   by G5c, with the warning when someone picks `synthetic` on purpose
   afterwards. It was saved automatically whenever Portfolio opened with
   IBKR off, so it was rarely a choice. This design had recommended
   keeping it with the warning; the two approvals differed, and asked
   again, the maintainer chose the reset.
5. **Explanations** are marked in the code, `Note(reading=True)`, where
   the note is.
6. **The quote test** runs in the default suite.
7. **D154's two years:** yes. The notes and `covers_from` say what
   Massive served (B5, in G5c).
8. **The split:** three pull requests, G5a, G5b and G5c (section 9).

## 11. Fit with the hard rules

1. **No orders:** nothing here touches the broker beyond its existing
   read-only connection. Nothing reconnects by itself.
2. **Layering:** `NotStoredError` is in `services/`; the IBKR hint is in
   the GUI. Each layer keeps its imports.
3. **The GUI thread:** B4's check and every new read run through the
   TaskRunner, guarded by a token as D151's read is.
4. **Quant modules:** no model changes. B3 changes which prices a fit
   reads, and says so; the math is the same.
5. **Do not build ahead:** this is the design. G5a starts on the
   maintainer's go, and each of G5b and G5c after the one before is
   merged.
6. **For anyone:** the examples use MSFT and AAPL; nothing here reads a
   user's store.
