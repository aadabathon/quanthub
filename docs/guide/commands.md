# The commands

Nineteen command lines read or keep what the app does, with no window. Each
is `py -3.12 -m quant_hub.<name>`, and `--help` lists its flags. This page
was read from each module's docstring and parser; the module is
`quant_hub/<name>.py`.

- **Text is for reading,** and `--json`, where a command has it, gives an
  agent the same numbers with every unit named.
- **What writes:** `snapshot`, `chains`, `alerts` (all but its `list`), `decide`,
  `liabilities`' `add`, `update` and `remove`, `ideas`' `add`, `forecast`,
  `import` and `resolve`, `look --fetch`, `positioning --fetch`, `trades`' two imports,
  `export` (an archive) and `restore`. The rest only read. None trades.
- `tests/test_guide.py` fails when a command, a subcommand or a flag is
  missing here.

## snapshot

The daily run: what keeps the desk's record growing whether or not the
app is open. Schedule it once a day, before the open (the main README's
"Getting started").

**Does, in order:**
1. checks your [alerts](#alerts), fetching the sessions they need, and
   says which are met, in a Windows notification too unless you turned it
   off on [Alerts](pages/book.md#alerts). With none set it does nothing;
2. scores every claim whose day has passed, and finds out what happened to
   every [idea](#ideas) whose window has ended;
3. takes today's snapshot of the book with every voice's claims, stores
   it, and writes its JSON to `desk/` beside the store;
4. fetches the held names' news since the newest stored, and the
   [futures positioning](#positioning) that changed, once you've fetched
   that a first time;
5. copies the store to `[backup] folder`, keeping the newest
   `[backup] keep`;
6. with `[backup] offsite` set, makes the encrypted copy off the machine.

It prints where each went, and stores what it did, which `desk status`
reads. A step that fails doesn't stop the later ones, and the run then
exits 1. The news and the positioning are only context, so a failure there
is a note and the run still exits 0.

**A run that dies partway** can't store what it did. So the start and the
end of each run also go in `desk/snapshot-runs.jsonl` beside the store,
which needs no store to write, and [`desk status`](#desk) names a run that
died, with the reason. Your scheduler may call such a run a success.

**Flags:**
- `--source massive|ibkr|file`: where the book's prices come from. The
  default is Massive with `[massive] key`, else IBKR when it's on, else
  imported files.
- `--no-backup`: skip both copies of the store.
- `--no-news`: skip the news.
- `--no-alerts`: skip the alerts.

```
py -3.12 -m quant_hub.snapshot
```

## chains

Takes the day's [option-chain snapshots](data.md#option-chain-snapshots)
through TWS or IB Gateway, whether or not the app is open. An option's
quotes can't be fetched again once the day is over, so schedule it.

**Before the first run:**
1. Name the symbols in `settings.toml`, such as
   `[collect] chains = ["SPY", "MSFT"]`. Each takes about a minute.
2. Have TWS or IB Gateway running and logged in, with its read-only API
   on. You log in yourself; set its own auto restart so that it stays up.
3. Schedule the command twice each weekday, at **11:30 and 15:45 New
   York** (Windows Task Scheduler works, in your own time zone).

**Does, in order:**
1. finds the symbols due now. There are two windows a day, midday and near
   the close, and each symbol is taken once in each;
2. connects once, under `[ibkr] client_id` plus 100, so the app can stay
   connected beside it;
3. stores each chain as it arrives. One that fails doesn't stop the rest;
4. disconnects, and stores what it did, which `desk status` reads.

It never tries to connect twice, and stops if the connection drops or the
market closes. It exits 1 when anything due wasn't collected. On a
holiday, before 09:45 or after the close it does nothing, and says so. On
a day that closes at 13:00, only the first run collects.

Its starts and ends go in `desk/chains-runs.jsonl` beside the store, as the
[daily run's](#snapshot) do, so `desk status` can name one that died.

It reads quotes and has no flags.

```
py -3.12 -m quant_hub.chains
```

## desk

Reads the desk, as the Desk page shows it. Every subcommand takes
`--json`.

- `status`: whether the desk is current: the last daily run, the
  snapshot's age, the book's export and history, the backups, the record,
  your alerts: the met, and the ones not checked, and the option chains
  you collect: which of the last five sessions lack them. It exits 1 when
  something is wrong, and says what first. It also names a scheduled run
  that died in the last five sessions:
  - "**died:**" and an error: the run crashed, and that's why.
  - "**never ended**": it was stopped partway (the computer went off, or
    the scheduler's time limit), or it's stuck.
  - "**hasn't ended yet**": it started less than an hour ago, and is
    probably still running.

  A daily run that died is a problem, until a later one reaches its end. An
  option-chain run that died is a note, since the desk doesn't read chains.
- `view [--snapshot N]`: a snapshot (the newest by default): the book,
  the regime, every voice's claims in fractions and dollars, where they
  agree and disagree, each proposal and its reasons.
- `changes [--since N | --since YYYY-MM-DD]`: the newest snapshot against
  an earlier one: the one before, or the newest on or before a date.
- `record [--scored]`: every author's record, overall and by regime;
  `--scored` adds every scored claim.
- `scorecard`: you and an agent against the baseline, and head to head
  with every voice and each other, on the claims you share.
- `whatif --trade "SYM ±units" [--trade ...] [--snapshot N]`: every voice's
  claims on the book after the trades you're weighing, beside the book as
  held, at the snapshot's closes. A trade can be dollars, `"MSFT -$500"`.
  Nothing is stored.

```
py -3.12 -m quant_hub.desk status
py -3.12 -m quant_hub.desk changes --since 2026-11-20
py -3.12 -m quant_hub.desk whatif --trade "MSFT -5" --trade "AAPL -$500"
```

## alerts

Your own levels, day's moves and dates, each with your reason. The daily
run checks them against each finished session, so you hear the next
morning, not live. An alert tells you what happened, never what to do.
They're the ones on the [Alerts page](pages/book.md#alerts).

- `list [--all] [--json]`: every alert that's on: met first, then not
  checked, then watching, with how far the price is from each level.
  `--all` adds the ended ones. It only reads.
- `check`: fetches the sessions the alerts need and checks them, as the
  daily run does. It exits 1 when something couldn't be checked.
- `add "CONDITION" --why "..."`: sets one.
- `answer ID acted|kept|dropped [--why "..."]`: what you did about a met
  one. `kept` needs a `--why`. A price or a date ends with your answer; a
  day's move goes on until you end it.
- `end ID`: stops watching one.

**The conditions:**

| you type | it's met when |
|---|---|
| `"MSFT close <= 400"` | a session closes at or below 400 |
| `"AAPL touch >= 300"` | a session's high reaches 300 |
| `"SPY day <= -3%"` | the close is 3% or more below the close before |
| `"MSFT date 2027-03-15"` | the day comes. Nothing is fetched |

**`add`'s flags:**
- `--why`: your reason, shown when it's met. It's needed.
- `--plan`: what you plan to do then.
- `--until YYYY-MM-DD`: the last day it can be met.
- `--if-met record|wait`: when the price is beyond the level already:
  `record` keeps it as met now, `wait` waits for the price to come back
  first. Without it, `add` says so and sets nothing.
- `--replaces ID`: the alert whose level this changes. That one ends, and
  both stay in the record.

**Reading it:**
- **Met** stays until you answer.
- **Not checked** isn't "not met". A session before today should have been
  judged and wasn't, and the line says why: no run, no key, a failed fetch,
  no trades, or a ticker that now belongs to another company.
- **A level follows splits.** After a 4-for-1 split, 400 is checked at 100.
  A dividend doesn't move it; a met alert says when that day was an
  ex-date, if the dividend is stored.
- **Which tickers:** US-listed stocks and funds, the ones in
  [every US stock's day](data.md#every-us-stocks-day). Prices need
  `[massive] key`; dates don't.

```
py -3.12 -m quant_hub.alerts add "MSFT close <= 400" --why "below here I was wrong"
py -3.12 -m quant_hub.alerts list
py -3.12 -m quant_hub.alerts answer 1 kept --why "the results are Tuesday"
```

## liabilities

What you owe, what paying it down earns, and your net worth. It's for you
alone: no page, routine or `desk status` reads [your debts](data.md#debts),
and there's no `--json`. It never says pay or invest.

- `list`: each debt, the one that paying down earns most on first, then
  the total, the next 12 months' interest and your net worth.
- `add [--margin]`: asks for a debt's figures one by one, shows what it
  read, and keeps it once you say `y`. `--margin` is for your broker's
  margin loan.
- `update ID`: asks the same, and Enter keeps what's in brackets. A new
  balance is a new dated record; anything else corrects the last one. A
  balance of 0 means it's paid off.
- `compare ID [--pay DOLLARS] [--into book|SPY] [--tax PERCENT]`: an amount
  paid down, kept in cash, or invested, a year on.
- `remove ID`: deletes a debt's records, after a backup of the store.

A debt's name and figures are asked for, never typed on the command line,
so they don't stay in your shell's history.

**`compare`'s flags:**
- `--pay`: the amount. It asks when you leave this out.
- `--into`: where it would be invested: your `book`, the default, or `SPY`.
- `--tax`: the tax on what investing earns, 0 by default.

**Reading `list`:**
- **`≈`, with "estimated from" a day,** means the balance was carried
  forward from that day by its monthly payment. Type the real one with
  `update` and the estimate restarts there. A lender that counts days can
  differ by a few dollars.
- **Without a payment** a balance stays as typed, with its day. After 35
  days `list` asks for today's.
- **Net worth** is your book, less the debts, plus what a debt bought when
  you gave its worth. The book is Portfolio's Equity on your newest
  positions, never the example's.
- **A margin loan comes off once.** When your positions file shows it as
  negative cash, or your imported history shows it and matches the file to
  the cent, that figure is used and a balance you typed is set aside. Only
  its rate has to come from you.

**Reading `compare`:**
- **Paying it down** earns the debt's own rate, for certain, as long as
  you'd have carried it. A variable rate is certain only until it changes.
  When the loan ends inside the year, the payments it frees earn cash's
  rate, Portfolio's **Rate %**.
- **Investing it** is each voice's one-year claim in the desk's newest
  snapshot, in dollars, with its chance of ending below what paying down
  earns. `under 5%` and `over 95%` are as far as a voice's claim goes. The
  voices that claim no drift are grouped apart: to them no risk is ever
  paid, so they always favor paying down.
- **The two means** are what an investment needs a year: the first to match
  paying down on average, the second for your net worth to grow as fast.
  The second is higher because keeping a debt magnifies your book's moves.
  Both are in the unit of Portfolio's Sizing card. The second isn't shown
  when you owe as much as you own.

**When something's missing,** it says:
- `No debts entered. Add one to see what paying it down earns:`, and how.
- `no positions imported: import them on Portfolio to see your net worth`.
  The debts still show.
- `the desk has no snapshot, so no voice has a claim: open Desk and take
  one`. Paying down and cash still show.

```
py -3.12 -m quant_hub.liabilities add
py -3.12 -m quant_hub.liabilities list
py -3.12 -m quant_hub.liabilities compare 1 --pay 5000 --tax 15
```

## decide

Records a decision on the desk: what you traded, why, and at least one
claim of what you expect. It cites the newest snapshot, is never changed,
and is scored like a voice under its author's name once its days pass.

**Flags:**
- `--claim`: what you expect, repeatable. A band of quantiles,
  `"MSFT.return@21 q -12%,-4%,1%,6%,15%"`, or a chance,
  `"book.fall@63 >= 10% p 25%"`.
- `--trade`: what you traded, `"MSFT +5"`; repeatable.
- `--why`: your reasoning, in a sentence or two.
- `--author`: who decided; `me` by default, `llm` for an agent.
- `--snapshot N`: cite another snapshot than the newest.
- `--json FILE`: read the decision from a JSON file, the form an agent
  writes. With `--list`, list as JSON.
- `--list [N]`: list the newest N decisions instead (10 by default).

```
py -3.12 -m quant_hub.decide --claim "MSFT.return@21 q -12%,-4%,1%,6%,15%" --trade "MSFT +5" --why "earnings drift"
py -3.12 -m quant_hub.decide --list
```

## ideas

Whether your stock picks, or an agent's, beat the market by more than luck.
You name a stock, held or not, and say it will beat or lag. Each of you
forecasts its return over the market for the next 63 sessions, blind, and
the record counts every idea together. It never says buy or sell.

- `add SYMBOL --beat|--lag --source me|llm|person|screen`: records an idea.
  It fetches a year of closes for the stock and SPY (up to a minute on
  Massive's free plan), fixes the stock's beta, and prints the **no-edge** forecast: what someone with no view would say.
- `forecast NUMBER --author me --q "-15%,-5%,3%,11%,25%"`: five numbers for the
  stock's return less beta times SPY's, at the 5, 25, 50, 75 and 95% points.
  You think it's as likely to land above the middle one as below. Once an
  author, and never changed.
- `list`: the open ideas; `--all` adds the resolved ones.
- `show NUMBER`: one idea, with the forecasts and what happened.
- `record`: how the forecasts did, by author and by source.
- `import FILE`: a forecast written as JSON before you could record it.
- `resolve`: what the daily run does each day. It fetches nothing when no
  idea is due.

**The flags:**
- `--source`: where the idea came from: `me`, an agent (`llm`), another
  `person` or a `screen`.
- `--why`: why it might be mispriced, in a sentence.
- `--prices massive|ibkr|file`: where the closes come from. The default is
  the daily run's: Massive with a key, else IBKR when it's on, else files.
- `--no-imports`, on `record`: leaves out what was imported.
- `--json`, on `list`, `show` and `record`: for an agent. It hides what the
  text hides.

**The window** starts at the close of the next session that hasn't opened
yet, and forecasts are taken until then. An idea recorded over the weekend
starts at Monday's close. A stock has one open idea at a time.

**Blind.** The first forecast is hidden until another is in or the window
starts. An agent should record its own first, since it reads what you type.

**Reading `record`:**
- **Lean** is the number to watch, from −1 to +1: whether you leaned the
  right way, and more when it mattered. Zero is no edge. If the range after
  "give or take" takes in zero, luck could explain it.
- **A verdict comes twice,** at 125 and at 250 resolved ideas. Looking every
  week and stopping at a good one would find an edge that isn't there more
  than one time in five. Nothing is shown before 30.
- **Skill** compares your whole forecast with the no-edge one. It's mostly
  about how wide your range is, so it gets no verdict.
- **By source** follows each idea's direction, whoever forecast it.
- **Forecast stocks you expect to lag, too.** With beats only, one shared
  swing moves every idea, and a real edge takes far longer to show.

**`import`'s file** has `name`, `direction` (`beat` or `lag`; `long` and
`short` read the same), `source`, `author`, `written_at`,
`horizon_sessions` (63) and `quantiles`, as fractions. It gets the window
and no-edge forecast it would have had when it was written, and it's marked
as imported.

**When something's missing,** it says:
- `AAPL has 120 of the 252 sessions a beta needs`: a new listing can't be an
  idea yet, or its bars aren't stored.
- `no close on` a day, in `list` or the daily run: it waits for the source.
  After 10 sessions a stock that stopped trading ends at its last close.

[The design](../idea-record-design.md) has the math and what was measured.

```
py -3.12 -m quant_hub.ideas add AAPL --beat --source me --why "services growth"
py -3.12 -m quant_hub.ideas forecast 1 --author me --q "-15%,-5%,3%,11%,25%"
py -3.12 -m quant_hub.ideas record
```

## look

One short page of facts on a stock, to read before you forecast it. Each
fact has its date and source, and problems that should stop you come first.
It never says whether the idea is good, and it doesn't open your
[ideas](#ideas), so it can't show a hidden forecast.

- **the ticker:** a stock, held or not. It reads what's stored.
- `--fetch`: gets the closes of the stock and SPY, the SEC's filing index and
  the statements, and the short interest first. That's about a minute and a
  half on Massive's free plan. If a part fails, the page shows what's stored,
  says what failed, and exits with 1.
- `--own-share 0.6`, or `60%`: your limit on how much of the stock's movement
  should be its own. The page says above, below, or too close to say.
  Nothing keeps it.
- `--json`: for an agent, each fact with its value, date, source and status,
  or the reason it's missing.

**Reading it:**
- **Stop and read** names a filing from the last 12 months to open before
  anything else: a bankruptcy, past statements that can't be relied on, a
  delisting notice, or merger papers. It isn't a verdict. A delisting notice
  can be a company moving exchanges by choice.
- **Also filed** is a late report, a new auditor, or a debt called early.
- **Diluted shares** compares two columns of the newest report, so a split
  can't fake a change. It's an average over the period: shares sold last
  month barely show yet.
- **Cash** is how many months it lasts at the last year's pace, when
  operations use it up. Banks, brokers and insurers get none.
- **No edge** is the forecast of someone with no view, and what your idea is
  scored against. An idea recorded on the same closes gets the same numbers.
- **Its own moves** is what's left after the market's part. The share comes
  with a range, since a year pins it down only to ±10 points or more near
  one half.
- **One day made most of its own movement,** or **it has gone quiet:** find
  out what happened. A takeover bid does both, and the no-edge range is then
  far too wide.
- **Dated** is the next results, as you typed them on Earnings or estimated
  from last year's, and an annual meeting within 120 days. Court,
  regulatory, drug and contract dates aren't covered.

**What it holds back:** news and what changed in the filings, which it names
at the end for after you forecast. Valuation, price targets and insiders
aren't named either. A number seen first pulls yours toward it.

**When something's missing,** its line says why, and the rest still prints:
- `add --fetch`: it isn't stored yet.
- `--fetch needs [sec] identity`, or `[massive] key`: that source isn't set
  up in `settings.toml`.
- `AAPL has 120 of the 252 sessions this needs`: a new listing. It says about
  when there'll be enough.
- `the newest missing close is` a day: the stored closes have a gap.
- `can't say`: a foreign company or a fund, whose filings don't give this.
- `the fetch didn't bring it`: the source answered without it, or failed. The
  reason is printed after the page.
- `no option chain stored`: the options' move needs one, from
  [Earnings](pages/companies.md#earnings) or the daily [chains](#chains).

[The design](../quick-look-design.md) has the math and what was measured.

```
py -3.12 -m quant_hub.look AAPL --fetch
py -3.12 -m quant_hub.look AAPL --own-share 0.6 --json
```

## trades

Your broker's history, as the Trades and Portfolio pages read it. Every
subcommand takes `--json`.

- `import-activity FILE...`: a transaction history download. Each
  transaction is stored once, however often its file comes back.
- `import-positions FILE...`: one day's positions export, a file per
  account. A file imported before is refused, and nothing is stored.
- `trips [--since YYYY-MM-DD]`: round trips, first in first out, with
  their P&L. `--since` keeps those open or touched since then, and lists
  the trades made since.
- `timing [--source S]`: how well each entry and exit was timed, against
  luck.
- `held [--source S]`: the account's returns as you held it, beside the
  same deposits in SPY.

`timing` and `held` read daily bars through yesterday from `--source`
(`massive`, `ibkr` or `file`; the default as for `snapshot`).

```
py -3.12 -m quant_hub.trades import-activity Accounts_History.csv
py -3.12 -m quant_hub.trades trips --since 2026-11-01
```

## timeline

The Events page's rows, from the store only: each company's filings,
insiders' trades, dividends, splits and short interest in the window, and
what's ahead. What a company lacks is listed last, with the fetch that
fills it.

**Flags:**
- the companies, as tickers or CIKs; or `--watchlist` for the Markets
  page's symbols;
- `--back`: days back, 90 by default; `--ahead`: days ahead, 30 by
  default;
- `--all-insiders`: every insider filing, not only open-market trades;
- `--news`: the stored articles about each company too;
- `--json`.

```
py -3.12 -m quant_hub.timeline MSFT AAPL --back 30
```

## earnings

The Earnings page's figures, from the store only: each company's next
release (estimated, or as typed on the page) and the move the newest
stored chain prices for it, the history of reactions with priced against
moved, and the last releases with their quarter, move, move against SPY
and priced move. What a company lacks is listed last, with the fetch that
fills it. The priced move is what the options price, not a forecast.

**Flags:**
- the companies, as tickers or CIKs; or `--watchlist` for the Markets
  page's symbols;
- `--releases`: how many past releases to list, 8 by default;
- `--json`.

```
py -3.12 -m quant_hub.earnings MSFT AAPL --releases 4
```

## holders

The Holders page's figures, from the store only: the quarter's holders,
institutional share, sole-discretion share, price and how complete the
quarter is; the largest holders with their change from the quarter
before; how many of each kind; and the quarters' holders and
institutional share. What's missing is listed last, with the fetch that
fills it (the page's **Fetch holders**).

**Flags:**
- the ticker;
- `--quarter`: a quarter's last day, the newest kept by default;
- `--top`: how many holders to list, largest first, 25 by default (0 for
  all);
- `--json`.

```
py -3.12 -m quant_hub.holders MSFT --top 10
```

## world

The World page's board, from the store only: each country's, region's and
commodity's fund with its close, its change over a day, a week, a month
and the year to date (distributions counted), and its place in its 52-week
range. It's in dollars, and the page's entry says what a fund gets wrong
([World](pages/markets.md#world)). What's missing is listed last, with
what fills it.

**Flags:**
- `--view indices|commodities`: one of the page's views; both by default;
- `--session`: a stored session, the latest by default;
- `--json`: changes, positions and fees as fractions, with where each
  change runs from and what was paid out.

```
py -3.12 -m quant_hub.world --view indices
```

## filing_compare

Filing compare's lists, from the store only: a company's newest 10-K, or
10-Q, against the one before it. It prints each section's changes or state, every
paragraph added, dropped and reworded, and how many sentences were counted
but not listed. When a report isn't stored, it names it and exits 1.

**Flags:**
- the company, as a ticker or a CIK;
- `--form`: `10-K`, the default, or `10-Q`;
- `--section`: one section's changes: `front`, `business`, `risk`,
  `cyber`, `legal`, `mda`, `market`, `fs`, `notes`, `controls`, `exhibits`
  or `other`;
- `--json`: with both reports' accession numbers and addresses, and each
  change's old and new text. A section whose heading was missed says
  `not_found`, so a gap can't pass for no change.

```
py -3.12 -m quant_hub.filing_compare MSFT --form 10-K --section risk
```

## news

The News page's rows, from the store only: Massive's articles about each
company, newest first, with Massive's label for it. It fetches nothing:
the page's Fetch and the daily run do.

**Flags:**
- the tickers; or `--watchlist` for the Markets page's symbols, or
  `--held` for the newest snapshot's holdings;
- `--days`: days back, 7 by default; `--until YYYY-MM-DD`: the last day
  shown, today by default;
- `--mentions`: every article tagged with them, not only those about
  them;
- `--search WORDS`: words that must all appear;
- `--json`.

```
py -3.12 -m quant_hub.news MSFT --days 7
```

## positioning

Who is crowded in 50 futures markets, and who holds the other side, from
the CFTC's Commitments of Traders with options counted. It needs no key.
There's no page yet.

- **With no flag:** the board, a row a market, in nine groups from stock
  indices to livestock.
- `--market NAME`: one market in full, each group's longs, shorts and week.
  A part of its name is enough: `gold`, `"S&P 500"`, `wti`.
- `--fetch`: asks the CFTC first. The first time it takes every report since
  June 2006, two requests and about 8 MB in the store. After that it asks
  only for what changed, and the daily run does too. It exits 1 if a fetch
  fails, and still shows what's stored.
- `--json`: for an agent, with every unit named.

**Reading the board:**
- **Speculators** are leveraged funds in the financial markets, and managed
  money in the commodities. The figure is their longs less their shorts,
  over the contracts outstanding (open interest).
- **Three years** is where that stands among the last 156 weeks. The 1st is
  their most short, the 100th their most long. So a short position at the
  93rd is a small one for them. An asterisk marks the bottom or top 5%.
- **How many are extreme** comes with how many usually are. Positions move
  slowly, so a usual week has about 8 of the 50 at an extreme. 6 isn't
  news.
- **Bought in a week** is their own buying or selling. The share also moves
  when contracts expire, and that part is left out. `--market` shows both.
- **The other side** is the group that holds the most against them.
- **Top four** is the four largest traders' net positions, long and short.
  A crowd of many and a position of four are different risks.

**What it can't tell you:**
- **What happens next.** For the S&P 500, positioning said nothing about the
  next month ([the design](../positioning-design.md), section 3).
- **Whether a short is a bet.** Many leveraged funds own Treasury bonds and
  sell futures against them.
- **Whether a trader was moved** to another group, which shifts both.
- **London's Brent.** The Brent here is New York's smaller contract.

**When something's missing,** it says:
- `No positioning reports stored`: run it with `--fetch`.
- `The stored reports stay`, after a reason: the CFTC didn't answer, or said
  to slow down. It doesn't try again by itself.
- `The newest positions are from` a day over ten days back: `--fetch`.
- `Needs 150 of the last 156 weeks`: a market too new, or with too many
  weeks missing, has no percentile.
- `not in the newest report`: the CFTC publishes a market only while 20
  large traders hold it. Its last row stays, dated, and isn't counted among
  the extremes.
- `refused`, after a fetch: a row that doesn't add up, or can't be read. It
  isn't stored, and the rest are.

```
py -3.12 -m quant_hub.positioning --fetch
py -3.12 -m quant_hub.positioning --market gold
```

## export

Writes everything git doesn't hold into one zip: the store, every table
as CSV, the state folder, the folders in `[export] include`, a README and
a manifest of every file's SHA-256. It only reads.

**Flags:**
- `--out PATH`: a `.zip` path, or a folder to name it in; your home
  folder by default.
- `--with-keys`: keep the keys in TOML files, which are left out by
  default.
- `--with-backups`: take the store's older copies too.
- `--verify ARCHIVE`: check an archive instead: every file's hash, every
  table's rows and the store's integrity. It exits 1 on any problem.
- `--json`.

```
py -3.12 -m quant_hub.export --out D:/backups
py -3.12 -m quant_hub.export --verify quanthub-export-20261130-070512.zip
```

## restore

Puts an export back, with Quant Hub closed. It checks the archive first
and refuses one with any problem. Whatever is in the way is renamed to
`<name>.before-restore-<time>`, never deleted. An encrypted archive
(`.zip.gpg`) is decrypted first, and gpg asks for the passphrase.

**Flags:**
- the archive, a `.zip` or `.zip.gpg`;
- `--dry-run`: say what it would do, and change nothing;
- `--home DIR`: restore into another folder, for a drill or a look. The
  store goes inside it.
- `--include-to DIR`: put the include folders under this folder instead
  of your home folder. With `--home`, they go back only when it's given;
- `--json`.

```
py -3.12 -m quant_hub.restore quanthub-export-20261130-070512.zip --dry-run
```

## profile

Reads your profile, `profile.toml` beside `settings.toml`: how you want
the agent to work for you. It prints each field, says which are defaults,
and names each problem. A bad field keeps its default; reading changes
nothing.

**Flags:**
- `--template`: print a commented profile of the defaults, to start from;
- `--json`.

```
py -3.12 -m quant_hub.profile --template
```
