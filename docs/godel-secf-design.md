# Godel's SECF (Find): a ticker or a name in Ctrl+K, and every page for it — the design

**Status: approved 2026-12-23 (D176), all as recommended** (section 12),
**and built the same day (D178).** What building it added or changed is in
section 15. SECF is item 10 of
[godel-priority-3-plan.md](godel-priority-3-plan.md) (D137), in its market
tranche. D137 settled its shape: Ctrl+K grows, so typing a ticker or a
name offers every page for it, and there's no separate page. It searches
the stored SEC company and fund ticker maps, the stored price series and
the outside series' catalog. It's one pull request (section 11).
The examples use MSFT, AAPL and SPY.

**Measured 2026-12-23** on the stored lists, 40,026 names (section 3).
Four findings shape the design:
- **Today's search box can't hold the names.** Its matching takes about
  230 ms a keystroke over that many rows. A ranked search in plain Python
  takes about 2 ms.
- **The SEC's fund map has no names,** only tickers and ids. Massive's
  stored list names the ETFs; about 24,000 mutual-fund tickers have no
  name anywhere in the store.
- **Seven of the 24 codes are also tickers** (HP, BETA, FA, CF, SI, DES
  and EVT), so the order between them needs a rule.
- **Two faults in today's Ctrl+K,** which this build fixes (section 7):
  Enter on a highlighted row runs it twice, and five codes typed with
  Enter open another page.

Contents:
1. In short
2. What Godel shows, and what's kept
3. What was measured
4. The names: one list from five sources
5. The ranking
6. Which pages are offered
7. The keyboard, and today's commands
8. Speed, and keeping the list fresh
9. The code, and the guide
10. The tests
11. The split
12. The answers (approved)
13. What stays out
14. Fit with the hard rules
15. As built

## 1. In short

- **Type a ticker or part of a name.** The list shows the names that
  match, each with the page Enter opens. Under an exact ticker, its other
  pages follow.
- **Type a ticker and a code:** "msft fa" and Enter opens Financials on
  MSFT.
- **The order:** an exact code or page name, then an exact ticker, then
  whatever starts with the text: pages, tickers, names (section 5).
- **Only pages that can show something for that kind of name** are
  offered: a company, a fund, or an outside series (section 6).
- **Opening a page never fetches.** It opens from the store, as it does
  from Description's buttons, and says what to fetch when it's empty. The
  two rows that do fetch say "Fetch" (sections 6 and 7).
- **Everything Ctrl+K does today stays:** the codes, the commands and the
  "Guide: <page>" entries.
- **No new page, table or dependency,** and one new command, "Fetch the
  ticker lists".

## 2. What Godel shows, and what's kept

Godel's SECF (`godelterminal.com/docs/commands/secf`, read 2026-12-23;
marked beta there):

| Godel | Here |
|---|---|
| Its own window; `<QUERY> SECF` fills it in | **Ctrl+K instead** (D137) |
| Searches again as you type | **Kept** |
| Clicking a result opens a menu of the commands that take a ticker | **Kept,** as the pages listed for a name |
| Tabs by asset class: equities, bonds, options, crypto, futures, forex, people | **Dropped.** The store knows listed names, funds and outside series |
| Filters by venue and country; "Hide results with no trades" | **Dropped.** Everything in Massive's list is US-listed. The most traded names come first instead |
| Last, change and time columns | **Dropped.** Markets and Movers show prices |
| 50 to 500 rows | **Thirty,** fourteen in view. Another letter narrows it faster than a scroll |

## 3. What was measured

On a scratch copy of the public tables, with nothing from accounts or
positions. Everything was deleted afterwards.

**The names:**

| Source | Rows | What it has |
|---|---|---|
| `sec_tickers`, the SEC's company map | 10,348 | ticker, CIK, name; 7,956 companies |
| `fund_tickers`, the SEC's fund map | 28,676 | ticker and ids, **no name** |
| `market_tickers`, Massive's list (S3) | 13,285 | ticker, name, type, CIK; 6,196 are funds |
| **Together, one row a ticker** | **40,026** | after joining the two spellings (section 4) |
| Stored daily bars | 48 symbols | 59 series, so some symbols have two sources |
| Outside series | 17 | the French factors and Shiller's; FRED's eight once fetched |

**What the maps don't agree on:**
- **Fund names:** Massive's list names 4,656 of the fund map's tickers.
  Another 24,020 have no name in any stored list; nearly all are
  mutual-fund share classes (five letters ending in X).
- **Spelling:** 530 of Massive's tickers write a share class, preferred,
  warrant, unit or right its own way ("BRK.B", where the SEC has
  "BRK-B"). Five rules turn all 530 into a ticker the SEC's map has.
- **Different CIKs for one ticker:** 13. Nearly all are the same business
  under a parent, a successor or a subsidiary, so the name shown is right
  either way. EP isn't: Massive has it on Kinder Morgan's CIK, and it's
  Empire Petroleum (found 2026-12-25; `own_ciks` in
  `data/market_summary.py` puts such a stock on its own).
- **In both SEC maps:** 4 tickers, each a company and a fund under
  different CIKs. Massive's type says which one is listed.
- **Rubbish rows:** 5 in the fund map, such as "N/A" and "(NWAGX)". The
  list skips any ticker with other characters than letters, digits, dots
  and hyphens.

**The speed,** a keystroke at a time through 12 typed names (123
keystrokes) over all 40,026:

| Step | Time |
|---|---|
| Match and rank, plain Python | median 2.2 ms, 95th percentile 2.6, worst 3.4 |
| Fill and draw the list, 14 rows | median 2.3 ms |
| Today's `QCompleter` over as many rows | about 230 ms for most keystrokes, 470 for the first |
| Read the lists and build the index | 23 ms and about 45 ms, off the GUI thread |
| Memory for the index | 7.6 MB |

**The ranking,** on the 500 most-traded listed names:
- typing the ticker puts it in the first row for all 500;
- typing the name's first letters lists it after 2 letters (the median),
  and puts it first after 4. All 500 are listed. Five weren't first within
  25 letters, each an ETF below a sister fund with nearly the same name.

## 4. The names: one list from five sources

**A row** is a ticker, its name, its kind, and whether daily bars are
stored. The sources, in the order they win:
1. **Massive's list,** when Movers has stored it: the better-written name,
   and the type (common stock, ADR, ETF, preferred, …).
2. **The SEC's company map:** the name and CIK, and over-the-counter
   companies Massive's list doesn't have (2,726 tickers).
3. **The SEC's fund map:** funds that neither of those has.
4. **The stored daily bars,** for symbols in none of them.
5. **The outside series' catalog,** by id and title.

D137 names the last four. Massive's list is the addition (question 3).

**Two spellings, one row.** Both find it, and so does the ticker without
punctuation: "BRK.B", "BRK-B", "BRK/B" and "brkb". Seven pairs of tickers
become the same text that way (BC-PC and BCPC); both rows show, the exact
spelling first.

**Which spelling a page gets:** the store's, which is Massive's (BRK.B).
The SEC's pages look the ticker up in the SEC's map, so today BRK.B finds
nothing there. `FundamentalsService._resolve` will try the SEC's spelling
too, as D173's extras already do (question 8).

**Ambiguous names** are never guessed at. "Alphabet" lists GOOGL and GOOG
as two rows, each with the share class in its name. 458 listed names are
shared by several tickers, and each row shows its ticker first.

**Dead tickers.** Both lists hold only what's listed now: a refresh
replaces the SEC's map and prunes Massive's. So a company that delists
drops out, while whatever was stored for it stays. The rules:
- **Something stored keeps a name findable.** A symbol with daily bars
  stays by its ticker, and a company with stored SEC filings or facts by
  its name. Its row says "not in today's lists", and its SEC pages open
  by CIK, which they already accept.
- **Old bars say so.** When the stored bars end more than ten days before
  the newest stored series does, the row says "bars end 2025-05-02". That
  covers a ticker since given to another company: the name is today's,
  and the date shows the bars aren't.
- **Nothing stored, nothing listed.** There'd be no page to open. The SEC
  pages still find a delisted company by its CIK.

## 5. The ranking

Each group follows the one above, and a row appears once:

| | Group | Example |
|---|---|---|
| 1 | An exact code or page name | "si" → Short interest; "news" → News |
| 2 | An exact ticker, either spelling | "msft" → MSFT |
| 3 | Pages and commands with a word starting with the text, the page's first word first | "fin" → Financials; "fetch" → the fetches |
| 4 | The exact ticker's other pages | "msft" → "MSFT: Financials (FA)", … |
| 5 | Tickers starting with the text, six at most when names match too | "msf" → MSFT |
| 6 | Names where every typed word starts a word | "bank of am" → Bank of America |
| 7 | Outside series, by id or title | "cape" → Shiller's CAPE |
| 8 | Any other command containing the text, then the "Guide: …" entries | "holders" → "Guide: Holders", last |

**Inside groups 5 and 6:**
1. **The kind:** common shares, ADRs and funds; then preferreds,
   warrants, units and rights; then mutual-fund share classes. Without
   this, "bank of america" lists its preferreds above its common shares.
2. **In group 6, a name that starts with the text** before one that has
   it later.
3. **Dollars traded** in the newest stored session (S3's price times
   volume), so the name most likely meant comes first. With no session
   stored, the shorter ticker first, then the alphabet.

**The text rules for names:**
- **Case and the marks & ' . don't count,** so "s&p 500" and "sp 500"
  find the same funds, and "j.p. morgan" finds JPMorgan.
- **Words also match run together,** so "jp morgan" finds JPMorgan. In
  the first trial it found only the ETFs.
- **Text with a space, an "&" or an apostrophe isn't tried as a ticker,**
  except for section 7's ticker and code.
- **One letter searches tickers only.** As a word's beginning, "s" alone
  matches 6,800 names.

**What it can't find:** a brand or an old name that isn't in the
company's name today ("google" finds two ETFs, not GOOGL; "goog" does),
and a misspelling ("microsft" finds nothing).

**Why an exact code beats an exact ticker:** codes are what Ctrl+K does
today, and the ticker is in the next row. "SI" and Enter opens Short
interest; Down and Enter opens the company with the ticker SI.

**Why an exact ticker beats a page's beginning:** D137 puts it first, but
it has a cost. Of the 250 ways to type the start of a page's name (two
letters or more), 38 are also a ticker, among them "hold", "port", "earn"
and "dash". There the page is the row after the ticker (question 2).

## 6. Which pages are offered

Only pages that can show that kind of name, each through its existing
opener (`show_ticker`, `select_series`, `select_pair`,
`select_tickers`):

| Kind | How it's known | Pages |
|---|---|---|
| **A listed company** | Massive's common stock or ADR; or, with no Massive list, in the SEC's company map | Description (DES), Financials (FA), Earnings matrix (EM), Earnings (ER), Filings (CF), Insiders (INS), Holders (HDS), Events (EVT), News (N), Dividends (DVD), Short interest (SI) |
| **A company not in Massive's list,** mostly over the counter | in the SEC's map only | the SEC's: Description, Financials, Earnings matrix, Earnings, Filings, Insiders, Events |
| **A preferred, warrant, unit or right** | Massive's type, or the SEC's suffix | the same seven, for the company behind it |
| **An ETF or closed-end fund** | Massive's type | Description, Events, News, Dividends, Short interest; Filings when the SEC's company map has it, as it has SPY; Holders when the CUSIP map has it |
| **A mutual-fund share class** | in the fund map only | none shows one, so the row runs today's "Fetch fund holdings…" for it (question 4) |
| **Any name with daily bars stored** | the store | the above, plus Prices (HP), Return histogram (HRH), Regression on SPY (HRA), Ratio over SPY (GR), Overlay (HMS), and today's "Chart MSFT" on the Dashboard |
| **An outside series** | the catalog | Regression on SPY; Overlay and Ratio when it's a price or a level |

- **No bars stored:** the price pages are left out, and the last row says
  so: "No daily bars for MSFT: sync them on Regression". It opens that
  page and fetches nothing (question 5).
- **Regression and Ratio against SPY** need SPY's bars too, and aren't
  offered for SPY itself.
- **Holders** is offered for every listed company. The CUSIP map covers
  about 500 names so far (D170), and for the others the page says how to
  add them.
- **Two sources for one symbol:** the pages get the one whose bars reach
  latest (D194). As built, they got the first by name.
- **Outside series that aren't daily or monthly** open the Data page:
  Regression's pickers don't list them.
- **Not offered:** Valuation, because opening a company there can fetch
  from the SEC. The Options and Volatility Labs have no opener, and their
  chains need a fetch.
- **Chart (G),** when it's built, joins the price pages.

**The page Enter opens** on a name is the page in front, when it takes
that name; otherwise Description. Prices opens for a symbol with only
bars, and Regression for an outside series. The row always spells it out:
"MSFT · Microsoft Corp → Financials" (question 1).

## 7. The keyboard, and today's commands

| Key | What it does |
|---|---|
| Ctrl+K | Focus the box and select its text, as today |
| Typing | A new list at every letter |
| Enter | Runs the highlighted row, or the first when none is |
| Down, Up | Move the highlight. The box shows the row's ticker, and Up from the first row brings back what was typed |
| Tab | Lists the pages of the highlighted name, or of the first |
| A ticker, a space, then a code or part of a page's name | That name's pages, filtered: "msft fa", "msft hold" |
| Esc | Closes the list |

- **Typing on from a highlight works.** Down to MSFT, then "fin", lists
  MSFT's Financials: a highlighted name puts "MSFT " in the box.
- **A space after an exact ticker lists its pages first,** and names
  still follow. A company whose name starts with a ticker is still found
  by its name.
- **All of this was tried** in an offscreen prototype with Qt's own
  completer popup, so the list keeps today's look.

**Today's commands stay as they are:** their names, "Go to …", the codes,
the fetches, "Guide: …", the Dashboard's "Chart …", an extension's own,
and `Shell.run(name)`. Only the order they're found in changes:
- **A page is matched by its own name,** not the words "Go to".
- **A page shows once,** as its code's row when the code was typed.

**Two faults in today's box, fixed here:**
- **Enter on a highlighted row runs it twice.** Qt sends both "return
  pressed" and "activated", and the box acts on each. Opening a page
  twice does no harm, but "Export everything…" and the fetches are asked
  for twice. Tested on today's `CommandSearch`, offscreen.
- **Five codes open another page** when typed with Enter and nothing
  highlighted, because the first command containing the letters wins:

  | Typed | Opens today | Should open |
  |---|---|---|
  | SI | Regression ("Regres**si**on") | Short interest |
  | DES | Desk | Description |
  | N | Return histogram | News |
  | ER | Movers | Earnings |
  | GR | Return histogram | Ratio |

**When nothing matches,** or no list is stored yet, one row says so with
the lists' dates: "ABCD isn't in the stored lists (SEC 2026-12-21):
Fetch the ticker lists". Enter runs that new command: the SEC's two maps,
two requests, with the SEC identity setting. Massive's list still comes
with Movers' "Fetch latest". Without an identity, the row says to set it.

## 8. Speed, and keeping the list fresh

- **Matching runs on the GUI thread.** At 2 to 3 ms, sending it to the
  worker would cost more than it saves, and the worker runs one job at a
  time, so a long fetch would freeze the list.
- **How it's fast:** the tickers are sorted, so a beginning is found by
  bisection. Names are matched by looking for " " + word in one prepared
  text a name. Only the rows shown are sorted (`heapq.nsmallest`).
- **Building runs on the worker,** once at launch: about 70 ms. Until it
  arrives, Ctrl+K works as it does today, for pages and commands.
- **Freshness:** each time the box gets the focus, a small job compares
  five stamps (when each list was last fetched, the stored series, and
  the newest stored session). If one changed, it builds a new list and
  swaps it in whole. The old one serves meanwhile.
- **It never fetches by itself.** The SEC's maps refresh as they do
  today: when an SEC fetch finds them a week old, or now by the command.

## 9. The code, and the guide

| Where | What |
|---|---|
| `quant_hub/data/names.py`, new, pure | the two spellings, the kinds, the index and section 5's groups 2, 5, 6 and 7, with the rules in the docstring |
| `quant_hub/services/names.py`, new | reads the lists, builds the index, checks the stamps, fetches the two SEC maps |
| `quant_hub/gui/command_search.py`, new | `CommandSearch`, moved out of `top_bar.py`: the groups together, the list and the keys |
| `quant_hub/gui/main_window.py` | which pages each kind gets, and opening one; the launch and focus jobs |
| `quant_hub/services/fundamentals.py` | `_resolve` tries the SEC's spelling (question 8) |
| `quant_hub/gui/pages/returns.py` | `select_series` waits for its list. Today it drops a symbol asked for before the list has loaded |

- **`_commands` keeps its shape,** so the tests that run a command by its
  name stay as they are.
- **The box stays 360 px wide.** The list opens wider, 560 px, since many
  ETF names are long. Its placeholder becomes "Search a ticker, a name or
  a page…".
- **The guide:** `docs/guide/README.md`'s Ctrl+K section gains "Finding a
  company or a fund": what's searched, the order, "msft fa", the keys,
  and each message with what to do. `first-run.md` gains one line, and
  `data.md` says what each list feeds.
- **No code named SECF:** there's no page for it to open.

## 10. The tests

`tests/test_names.py`, with a small made-up list and no network:
1. **Spelling:** each of the five rules both ways, and "BRK.B", "BRK-B",
   "BRK/B" and "brkb" all find one row.
2. **Order:** section 5's groups, so "hold" gives HOLD, Holders, then
   HOLD's pages. Common shares before preferreds, a name starting with
   the text first, then dollars traded; and the order with no session
   stored.
3. **Text:** "s&p 500", "jp morgan", "j.p. morgan", one letter, a space
   only, and marks only.
4. **Joining:** one row a ticker, Massive's name winning, a rubbish row
   skipped, and a ticker in both SEC maps listed by Massive's type (as the
   company without it).
5. **Kinds:** each row of section 6's table, with and without Massive's
   list.
6. **Dead tickers:** a symbol with only bars, a company with only stored
   filings (opened by CIK), and old bars' end date.
7. **Speed:** 40,000 made-up names, every keystroke under 50 ms. That's
   far above what was measured, so a busy machine doesn't fail it, and
   far below what a person notices.
8. **The service:** a changed stamp rebuilds and an unchanged one
   doesn't; an empty store gives an empty list.

`tests/test_gui_smoke.py`:

9. **Every code with Enter opens its own page,** all 24, so a new code
   can't break one unnoticed.
10. **One run a press:** Enter on a highlighted row, and on none.
11. **The keys:** Down and Enter, Tab, typing on from a highlight,
    "msft fa", and Esc.
12. **Every page in section 6's table opens on its name,** also when the
    page hadn't been opened before, and nothing touches the network.
13. **Today's commands,** the guide entries and an extension's are still
    found.

`test_layering.py` covers the new modules as it does every other, and
`test_guide.py` checks the guide's codes.

## 11. The split

**One pull request.** Its parts are small and none is useful alone: about
250 lines for the names, 200 for the box, and the tests. It needs nothing
from World, Screener or Chart, and they need nothing from it. Their codes
and pages join as each is built.

**The two faults** (section 7) are fixed in it, with tests 9 and 10
(question 9).

## 12. The answers (approved)

Approved 2026-12-23, all as recommended (D176).

1. **The page Enter opens on a name.**
   - **Approved:** the page in front, when it takes that name;
     otherwise Description. Going through names on Financials is then
     Ctrl+K, ticker, Enter, and the row says which page opens.
   - **The alternative:** always Description, so the same keys always do
     the same thing.
2. **When letters mean both a page and a ticker.**
   - **Approved:** an exact code or page name first, then an exact
     ticker, then the start of a page's name. "si" opens Short interest;
     "hold" opens the ticker HOLD, with Holders in the next row.
   - **The alternative:** pages always first, so "hold" and Enter still
     opens Holders. 33 tickers are then a row lower.
3. **Massive's stored list, beside D137's four sources.**
   - **Approved:** use it. It has the ETFs' names, tells a common
     share from a preferred, and with S3's sessions puts the most traded
     first. It's already stored, and it's only shown inside the app, as
     Movers does.
   - **The alternative:** D137's four only. ETFs are then found by ticker
     and not by name, and names that match equally go by the alphabet.
4. **Mutual funds' 24,020 share classes.**
   - **Approved:** found by ticker, listed last, with the one thing
     Quant Hub does with a fund, "Fetch fund holdings…".
   - **The alternatives:** fetch the SEC's yearly file of fund names
     (0.8 MB; it names 23,450 of them, and a keystroke takes 0.7 ms
     longer), once some page shows a mutual fund. Or leave them out.
5. **Price pages for a name with no stored bars.**
   - **Approved:** left out, with one row saying where to sync them.
   - **The alternative:** always listed; the page then says it isn't
     stored.
6. **Dead tickers.**
   - **Approved:** findable while something is stored for them, and
     marked "not in today's lists".
   - **The alternative:** keep every ticker the lists drop, with the date
     it went. That needs a table and a schema version, and those names
     would have no page to open.
7. **"msft fa", a ticker then a code.**
   - **Approved:** yes. It's Godel's own way of asking, and the
     quickest once the codes are known.
   - **The alternative:** only the list, with Tab for a name's pages.
8. **BRK.B on the SEC's pages.**
   - **Approved:** fix it in `_resolve`, so every page that takes a
     ticker accepts both spellings, whether it's opened by Ctrl+K or
     typed there.
   - **The alternative:** Ctrl+K hands each page its own spelling.
     Description, Events and Earnings read both sources, so they'd still
     miss one.
9. **The split.**
   - **Approved:** one pull request.
   - **The alternative:** the two faults first, on their own.

## 13. What stays out

- **People, bonds, options, crypto, futures and forex:** no stored list
  has them. World's FX pairs can join when they're stored.
- **Brands, former names and misspellings** (section 5). The SEC gives
  former names only in a company's own file, one request each.
- **Searching the web or a provider while typing.** Only the store is
  searched.
- **Prices in the list,** and filters by venue or country.
- **Recent names** when the box is empty. It's an easy addition later, if
  the list proves worth opening that way.
- **An extension's own pages for a name.** Its commands are found as
  today; offering its pages needs a new part in the extension hook.

## 14. Fit with the hard rules

- **No orders** (D93): it opens pages.
- **Layering:** `data/names.py` is pure, the service reads the store, and
  only the GUI knows the pages.
- **Threads:** the lists are read and built on the worker; only the GUI
  thread touches the box, and matching there stays under 5 ms.
- **The network:** none, except on a row that says "Fetch": the ticker
  lists, and a mutual fund's holdings.
- **No new dependency,** no table and no schema version.
- **Massive's terms:** its list and sessions stay in the maintainer's own
  store, for personal use, and nothing here exports them.

## 15. As built

Built as designed (D178), with these differences:
- **The box drives Qt's list itself.** Handed over to the text field, Qt
  marks the first row that starts with the text, in the same case, as the
  current one. "S" in capitals and Enter would have run a row further
  down.
- **The list ends where the box does,** and opens to its left: the box is
  near the window's right edge, so 560 px to the right would leave it.
- **Which pages a kind gets** is in its own module,
  `quant_hub/gui/name_pages.py`, so `main_window.py` only connects it.
- **Four pages, not one, could miss a symbol** (section 9 named only
  Return histogram). Prices, Return histogram and Regression now read
  their list of stored series again when it lacks the symbol asked for,
  since its bars may have been synced after. The Dashboard remembers the
  symbol until its list arrives.
- **When nothing matches, the row gives one date,** the SEC lists' (or
  Massive's without them). With both, what to do was cut off the row's
  end.
- **Without SPY's bars,** Regression and Ratio are left out, and the last
  row says "No daily bars for SPY: sync them on Regression".
- **A company known only by its CIK** is shown, and found, as "CIK1234".
- **A code matches by its beginning too:** "hm" lists HMS and HMAP, after
  the pages and commands.
- **The freshness check compares nine stamps, not five:** also when the
  newest session was fetched, the CUSIP map, the companies with stored
  filings, and the outside series.
- **Building the list took 160 ms the first time,** not 70, in the app's
  own worker. A check that finds nothing new takes 2 ms.
