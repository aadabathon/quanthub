# The user guide: what each page needs, where to fetch it, and how to read it — the plan

**Status: approved 2026-12-03 (D150), every decision as proposed. G1, the
start page, the first run and what feeds what, is built (D154). G2,
markets and prices, is built (D155), with four amendments approved
2026-12-04 (section 7): the README's long sections move into the guide, a
page of the commands, G5's test of the empty-state text, and G4 split in
two. G3, the companies, is built (D156), G4a, the book (D157), and G4b,
the labs and Research (D158): every page has its entry. G5, the code
changes, is the one milestone left. Its design is approved (D159,
[guide-g5-design.md](guide-g5-design.md)): three pull requests, G5a to
G5c. G5a, the test that the guide quotes each empty state, with the
guide caught up and the README's pages as links, is built (D160), and
G5b, every empty page naming the page and button that fills it, with
four small behaviours (D161), and G5c, the prices behind the numbers:
one default source in place of made-up prices, and four behaviours that
change a number (D162). The guide is done.** Each milestone needed the
maintainer's go (**do not build ahead**, AGENTS.md hard rule 5). The examples use MSFT and AAPL; SPY stands for the market.

**Why (D127).** Quant Hub has 32 pages, and most of them show nothing
until something has been fetched, often on another page. Its documents
are written for developers and agents:
- README.md says in a paragraph what each page is;
- ARCHITECTURE.md says how the code fits together;
- AGENTS.md says how to change it;
- DECISIONS.md says why it is the way it is.

Nothing tells a user, page by page, what a page needs before it shows
anything, which button on which page fetches it, and how to read what it
shows.

The Heatmap shows the gap. Its "Fetch holdings" stores the index fund's
and the sector funds' N-PORT reports and maps their CUSIPs to tickers.
The map still stays empty, saying "no sessions stored: press Fetch
latest", until a session is stored by **Fetch latest on the Movers
page**, a button the Heatmap doesn't have. Other pages lean on each other
the same way:
- the Earnings matrix's multiples, the Ratio page and Description's β read
  daily bars synced on the Regression page;
- the Desk, What-if and the Hedge Lab read the book the Portfolio page
  stores.

Contents:
1. Who it's for
2. The layout
3. A page's entry
4. What the guide leaves to others
5. Keeping it true
6. The milestones
7. The decisions (approved)
8. What stays out
9. Fit with the hard rules

## 1. Who it's for

- **Someone who has installed Quant Hub** and wants each page to show
  something, and to know what it's showing. The guide starts where the
  README's "Getting started" ends.
- **An agent** answering "why is this page empty?" or "where does this
  number come from?". It reads the same files.
- **Not someone changing the code:** that's ARCHITECTURE.md, AGENTS.md and
  the module docstrings.

## 2. The layout

```
docs/guide/
  README.md        the start: what's where, the pages by area, every Ctrl+K code
  first-run.md     the settings, then the first fetches in order, with how long each takes
  data.md          what feeds what: one row per kind of stored data
  commands.md      the nine command lines: what each does, its flags, an example
  pages/
    markets.md     Markets, Movers, Heatmap, Prices, Return histogram, Overlay,
                   Regression, Ratio; and the price bases
    companies.md   Description, Financials, Earnings matrix, Filings, Dividends,
                   Short interest, Insiders, Events, News, Valuation
    book.md        Dashboard, Desk, Portfolio, Trades, What-if, Hedge Lab
    labs.md        Simulator, Options Lab, GARCH Lab, Volatility Lab, Kalman Lab,
                   Markov Lab, Research
```

- **`README.md`**, the guide's start page:
  - what each file holds;
  - the pages by area, a line each, linking to their entries;
  - every Ctrl+K code (`PAGE_ALIASES` in `app.py`) with its page.
- **`first-run.md`**, one walkthrough from a fresh install to every page
  showing something:
  - the settings to set first in `settings.toml`: the SEC identity, the
    Massive key and the FRED key, with IBKR optional;
  - then the fetches, in order, each with its page and button, what it
    stores, and how long it took when measured;
  - what can wait: backfills, the two-year fetches, the century series.
- **`data.md`**, what feeds what. One row per kind of stored data, giving:
  - what it is;
  - where it comes from, with the provider's terms where they limit use;
  - the setting it needs;
  - the button that fetches it, and on which page;
  - the pages that read it;
  - how far back it goes, and how it stays fresh (the daily run, or by
    hand).

  The Data page, which shows what's stored, is described here too.
- **`commands.md`** (amendment b): each `py -3.12 -m quant_hub.<name>`
  command, what it does and prints, its flags and an example, read from
  its module and parser.
- **`pages/`**, an entry per page, grouped by area, not a file per page:
  32 files would be too many and too thin, and an area reads like a
  chapter. The split is prices and the market, then companies (what the
  filings and corporate actions say), then the book, then the labs.

## 3. A page's entry

Every entry has the same five parts, under the page's name and its Ctrl+K
codes:
- **For:** what the page is for, in a sentence or two.
- **Needs:** the settings and stored data, each with the button and page
  that fetch it, linking its row in `data.md`. A page that needs nothing,
  such as the Simulator, says so.
- **Using it:** the controls, briefly.
- **Reading it:** what the numbers, sizes and colors mean, and the
  caveats. It links to the decision and to the module whose docstring
  holds the math, rather than repeating them.
- **Shows nothing?** Each empty or error message the page can show, quoted
  as the page shows it, with what to do.

The Heatmap's, as an example, with the facts as of D149 (D151 and D153
have since changed two of its messages; the entry as built is in
[pages/markets.md](guide/pages/markets.md#heatmap)):

> ### Heatmap · Ctrl+K `HMAP`, `IMAP`
>
> **For:** the S&P 500, the Dow or the Markets watchlist as tiles by
> sector, sized by index weight or market cap, colored by the session's
> change.
>
> **Needs:**
> - the SEC identity, then **Fetch holdings** on this page: the index
>   fund's N-PORT (SPY or DIA) and the eleven Select Sector funds', then
>   OpenFIGI's tickers for their CUSIPs, ten a request, 2.4 s apart. About
>   500 CUSIPs the first time: some two minutes.
> - the Massive key, then **Fetch latest on the Movers page**: with no
>   session stored, the latest two. The weights move with each price since
>   the fund's report date, which needs a session on or before it:
>   **Backfill** on Movers. Without one, the weights are as filed.
> - for the watchlist: its symbols, on the Markets page.
>
> **Using it:** Universe; Size by (weight, market cap or equal); Session.
> Click a sector's name to zoom in, a tile to open Description; Map or
> Table.
>
> **Reading it:** a tile's area is its weight in the index (the fund's
> latest N-PORT, moved by each price since) or its market cap. Its color
> is the session's change in nine steps, gray within ±0.5%. Sectors are the
> Select Sector funds' holdings. Why and how: D143, `data/heatmap.py`.
>
> **Shows nothing?**
> - "no SPY holdings stored for the S&P 500: press Fetch holdings":
>   press it (it needs the SEC identity).
> - "no sessions stored: press Fetch latest": Fetch latest on the Movers
>   page.
> - "N CUSIPs have no ticker yet": Fetch holdings again, which maps the
>   rest.

## 4. What the guide leaves to others

- **The math** stays in the module docstrings (hard rule 4) and **the
  reasons** in DECISIONS.md. The guide links to them.
- **The README stays the front door:** what Quant Hub is, installing, the
  settings, the agent's routines. At G5 its per-page paragraphs become a
  line each with a link into the guide, so nothing is said in two places.
- **The README's long sections move into the guide** (amendment a), each
  with the milestone of its area, leaving its heading, a line and a link:
  - **G2, done:** "Price bases" to `pages/markets.md`; "Importing data"
    and "Free data" to `data.md`, beside the rows they describe.
  - **G3, done:** "Valuation" to the Valuation entry in
    `pages/companies.md`.
  - **G4a, done:** "The desk", "Your trades" and "Portfolio" to their
    entries in `pages/book.md`, with "Optional IBKR setup"'s "Your
    accounts" (From IBKR on Portfolio). "Exporting everything" goes to
    `data.md`'s Data page, whose button it is, beside the daily run's
    backups.
  - **G4b, done:** "Research workspace" to the Research entry in
    `pages/labs.md`, with where your PDFs go beside the row of
    `data.md` that keeps them.
  - **They stay:** "Clone it, and an agent is ready", "Getting started",
    "Settings", "Your profile" and the rest of "Optional IBKR setup" are
    the front door; "Architecture", "Extending Quant Hub" and
    "Quantitative code conventions" are for someone changing the code.
- **An extension documents its own pages** in its own repository, in the
  same five parts if it likes. The guide covers what a fresh clone gets.

## 5. Keeping it true

- **A test, `tests/test_guide.py`,** fails when:
  - a page the app registers (`_sections` in `app.py`) isn't read by any
    row of `data.md` (from G1), or has no entry in `pages/` (from each
    area's milestone on);
  - a Ctrl+K code in `PAGE_ALIASES` isn't in the guide's start page, or,
    in a written area, under its page's entry;
  - a page in a written area has no entry in the five parts, or its
    Needs links no row of `data.md` (G2's `AREAS` map; each area's
    milestone adds its file);
  - a command line, a subcommand or a flag isn't in `commands.md` (from
    G2);
  - a relative link in the guide doesn't resolve.

  The suite runs with extensions off (`tests/conftest.py`), so the test
  sees Quant Hub's own pages only.
- **A rule in AGENTS.md** (from G1): a change to what a page needs, or to
  what it says when it's empty, updates its guide entry in the same pull
  request. The test can tell that an entry exists, not that it's still
  true; the rule and review cover that.
- **The "Shows nothing?" lines are found, not guessed.** Each page is
  opened against an empty scratch store, then again as each kind of data
  is added, and its messages are recorded. Never against a user's store.

## 6. The milestones

One pull request each, with its own decision:
1. **G1, the start, the first run and what feeds what:** the guide's
   `README.md`, `first-run.md` and `data.md`; the test, with every page
   read by some row of `data.md`; the AGENTS.md rule; a link to the guide
   from the README. The first run's timings are measured on a scratch
   store.
2. **G2, markets and prices** (built, D155): `pages/markets.md`, eight
   pages and the price bases; `commands.md`; the README's "Price bases",
   "Importing data" and "Free data" moved into the guide. Its empty-store
   runs found five messages for G5 (D155).
3. **G3, companies** (built, D156): `pages/companies.md`, ten pages; the
   README's "Valuation"; the SEC's ticker map as a row of `data.md`. Its
   empty-store runs found six messages for G5 (D156).
4. **G4a, the book** (built, D157): `pages/book.md`: Dashboard, Desk,
   Portfolio, Trades, What-if and Hedge Lab, six pages; the README's "The
   desk", "Your trades", "Portfolio" and "Exporting everything". Its
   empty-store runs found seven messages for G5 (D157).
5. **G4b, the labs and Research** (built, D158): `pages/labs.md`: the
   Simulator, the Options, GARCH, Volatility, Kalman and Markov Labs, and
   Research, seven pages; the README's "Research workspace". With it,
   every page has an entry, and the test checks all 32. Its empty-store
   runs found six messages, or behaviours, for G5 (D158).
6. **G5, empty pages point to their fix.** With G1's table as the
   checklist, each page's empty state names the page and button that
   would fill it. The README's page paragraphs become links. This is the
   one milestone that changes code: page by page, with tests.
   - **A test that the guide quotes each empty state exactly**
     (amendment c). It opens each page offscreen on an empty scratch
     store, as G2's runs did, collects the text the page shows (its empty
     states, notes and header), and fails when a message isn't quoted in
     the page's "Shows nothing?". A message with a date, a count or a
     symbol in it is matched with those parts as placeholders, the
     `<date>` and `<SYM>` the entries already use. Messages seen only
     after data is added stay with review.
   - **Its first list** is D155's, D156's, D157's and D158's: the
     messages G2, G3, G4a and G4b found wrong or confusing.

The Heatmap's empty state, which prompted this plan, is fixed on its own
before G1. G5 does the same for the rest.

## 7. The decisions (approved)

- **Where:** Markdown in the repository, under `docs/guide/`, changed in
  the same pull request as the code it describes. It renders where the
  code is read, and needs nothing new.
- **The shape:** the start page, the first run, what feeds what, and the
  page entries by area, every entry in the same five parts (section 3).
- **Kept true** by the test (coverage and links) and by the AGENTS.md rule
  (what the test can't see).
- **No new screenshots.** They go stale, and a screenshot of a real store
  can show a user's holdings (hard rule 6). The images in `docs/images/`
  stay. One added later is made from synthetic or example data.
- **The order:** G1 to G5, one pull request each.

**Amended, approved 2026-12-04 (D155):**
- **(a) The README's long sections move into the guide,** over G2 to G4,
  each with its area (section 4 lists which milestone takes which).
- **(b) `commands.md`,** the nine command lines, built with G2.
- **(c) G5 adds a test** that the guide quotes each page's empty-state
  text exactly (section 6).
- **(d) G4 splits** into G4a, the book, and G4b, the labs and Research:
  thirteen pages were too many for one pull request a reader checks line
  by line.

## 8. What stays out

- **In-app help,** such as F1 opening the page's entry: a later decision,
  once the guide exists. It's now planned in
  [in-app-guide-plan.md](in-app-guide-plan.md).
- **A documentation site or generator:** no new dependencies.
- **Teaching the math:** the docstrings and the papers in the literature
  canon do that.
- **An extension's pages** (section 4).

## 9. Fit with the hard rules

1. **No orders:** the guide describes reading. The only brokerage it
   mentions is the read-only IBKR connection.
2. **Layering** and 3. **the GUI thread:** G1 to G4b change no code. G5
   changes text on pages and in services' messages, within their layers.
4. **Quant modules:** the guide links to the docstrings instead of
   restating the math.
5. **Do not build ahead:** one milestone at a time, each on the
   maintainer's go.
6. **For anyone:** the examples use MSFT and AAPL; nothing about one
   person's accounts; no screenshots of a real store.
