# The last of Godel: NOTE, HALT and CALC

**Status: approved 2026-12-24, all as recommended** (section 7). The card
and the halt link are built (D192), and so is CALC (D193). These are the
last of Godel's commands that Quant Hub could still rebuild. Section 6 says
where all 49 stand, which closes the teardown. The examples use MSFT, AAPL
and SPY.

## 1. In short

| | Recommended | Why |
|---|---|---|
| **NOTE** | **No notes.** Instead, a card on Description that shows what you've already written about that name | An alert's reason, a decision's "why" and your own files already hold the thought. What's missing is seeing it when you look at the name |
| **HALT** | **No page and no feed.** Instead, a link to Nasdaq's halt search where an alert's stock didn't trade | Most halts last minutes, and a daily bar can't show them |
| **CALC** | **Build it inside Ctrl+K,** not as a page: type `=` and a sum | It's small, and it knows your stocks' last closes. It's a convenience: if you wouldn't use it weekly, skip it |

That's two small pull requests, with no new table, source or dependency.

## 2. NOTE

**Godel's** (`godelterminal.com/docs/commands/note`, read 2026-12-24) is a
rich-text editor in tabs, saved every ten seconds. A note can be linked to
a security. No search or history is mentioned.

**Where a thought about MSFT goes today:**

| Where | What it says | What happens to it |
|---|---|---|
| **An alert's reason and plan** | why a level or a date matters | shown when it's met; you answer; never edited |
| **A decision's "why"** | why you traded or held, and what you expect | its claims are scored; never edited |
| **Your own files,** in the state folder | a thesis, or the plan for a position | you edit them; the export and the copy off the machine carry them |

A note would be a fourth place for the same thought. Nothing would check
it, score it or remind you of it. Two copies of one exit can also
disagree, and only the alert would be watched.

**What's missing is the other direction.** Description on MSFT shows
nothing you've ever written about MSFT. So:

**The card, "What you've said",** on Description, newest first:

| Date | What | Your words | Now |
|---|---|---|---|
| Dec 24 | Alert: MSFT close <= 400 | below here I was wrong | watching |
| Dec 2 | Decision: MSFT +5 | cloud growth is underpriced | 1 claim, resolves Jan 4 |

- **Alerts** on that ticker, ended ones too, with your answer.
- **Decisions** that trade it or make a claim on it, yours and the agent's,
  each with its author. One about the whole book isn't shown.
- **A row opens** Alerts or Desk. The card edits nothing.
- **Empty:** "Nothing yet. Set an alert, or record a decision."
- **A question or an idea with no level and no claim** stays in your own
  files. If it matters by a day, set a date alert: "Review MSFT by
  2027-03-15".

**If you'd rather have notes** (question 1), this is the version to build:

| | |
|---|---|
| **A note** | a ticker or none, a day, a kind (idea, question or thesis) and plain text |
| **Where it shows** | its own page (`NOTE`), the card above, Find ("msft note"), and a mark on Chart on its day |
| **Search** | by word, ticker and kind |
| **Editing** | an edit saves a new version and keeps the old one. Removing a note hides it |
| **Storage** | one table, schema v27. Debts' design takes v26; whichever lands first takes the next free number. The backups and the export then carry it |
| **The agent** | reads it by a command. Whatever it reads goes to the model's provider |
| **The cost** | a page, a table, a command and a guide entry, in two pull requests |

## 3. HALT

**Godel's** (`…/commands/halt`, read 2026-12-24, in beta) lists today's
halts from Nasdaq's feed, with a reason code and the time trading resumed.

**The sources,** each read on its own site on 2026-12-24. This is a careful
reading, not legal advice.

| | [Nasdaq Trader's feed](https://www.nasdaqtrader.com/Trader.aspx?id=TradeHaltRSS) | [NYSE's page](https://www.nyse.com/trade/trading-halts) |
|---|---|---|
| **Covers** | stocks on Nasdaq and the other exchanges | not checked |
| **From a program** | **Yes:** free, no key, at most once a minute | **No:** its [terms](https://www.ice.com/privacy-security-center/terms-of-use) ("Permissible Use") bar software agents and extraction without written permission |
| **Keeping it** | **Unclear.** The [feed's terms](https://m.nasdaqtrader.com/content/administrationsupport/agreementstrading/THRSSFeedTermsCond.pdf) don't say. The [site's](https://www.nasdaqtrader.com/Trader.aspx?id=CopyDisclaimMain) allow one personal, non-commercial copy, and bar storing for later use | **No:** no databases |
| **Past halts** | one day at a time (`haltdate=mmddyyyy`), or a [search by symbol](https://www.nasdaqtrader.com/Trader.aspx?id=TradingHaltSearch) over the last year | one year, on its page |
| **An AI agent reading it** | not mentioned | barred, as above |

- **Fetching the feed accepts its terms,** so it wasn't called for this
  design. Its fields come from Nasdaq's documentation: the symbol, name,
  market, reason code, pause price, and when it was halted and resumed.
- **NYSE's isn't needed.** Nasdaq's feed covers its stocks.

**The codes that matter to you,** from [Nasdaq's list](https://www.nasdaqtrader.com/Trader.aspx?id=TradeHaltCodes):

| Code | Means | On daily data |
|---|---|---|
| LUDP, M | a pause after a sharp move | invisible |
| T1, T2, T3 | news pending, out, and trading times set | usually invisible |
| T12 | Nasdaq has asked the company for more information | can cost whole days |
| H4, H9, H10, H11 | breaks a listing rule, late filings, suspended by the SEC, another regulator's halt | can cost whole days |
| M1 | a corporate action | often overnight |

**One day, looked at by hand:** Nasdaq's page for December 23 lists 39
halts in 21 names.
- 31 were volatility pauses, which lasted 5 to 15 minutes.
- All 39 had ended by 17:05 that day, so none cost a stock a session.
- One of the 21 names was among the 5,000 most traded in the newest stored
  session.

It's one day, not a rate.

**So a page isn't worth it.** Today's halts are news for someone trading
live. Movers already shows the move, and Nasdaq's own page is free and
current.

**What is useful** is the rare case Alerts already catches: "MSFT has no
trades on Dec 22". There, the page gets a button, **"Look for a halt"**. It
opens Nasdaq's search in your browser, where you type the ticker. The guide
explains the codes above.
- **Quant Hub fetches and stores nothing.** You use Nasdaq's site as anyone
  does.
- **The search fits better than the feed.** By Nasdaq's own example, the
  feed holds only that day's halts, so a stock halted on Monday wouldn't be
  in Thursday's. The search goes back a year.

**If you'd rather have the page** (question 2): "Halts" (`HALT`), one
request when you press Fetch, never on a loop. It has Godel's columns, each
code spelled out, and a filter for the names on your Markets list. Nothing
is stored, so it's empty at each launch. Your first Fetch accepts Nasdaq's
terms, and the page says so beside the button.

## 4. CALC

**Godel's** (`…/commands/calc`, read 2026-12-24) is a calculator with a
finance mode: present value, rate, payment, future value and periods.

**What you have today:** Python and Windows' calculator do any sum, the
Options Lab does options, and Ctrl+K finds pages. None of them knows a
stock's last close or has these formulas ready.

**In Ctrl+K,** text that starts with `=` is a sum. The answer is the first
row, as you type, and Enter copies it. No ticker or page starts with `=`,
so nothing else changes. The code `CALC` types the `=` for you.

| You type | The row says (the price is made up) |
|---|---|
| `=MSFT-10%` | 440.00 − 10% of 440.00 = 396.00 (MSFT closed at 440.00 on Dec 23) |
| `=1.2%*sqrt(252)` | 0.1905, or 19.05% |

- **A ticker is its newest stored close,** as traded, with the date. It's
  never live, and nothing is fetched. With none stored, the row says so.
- **After + or −, a percent is of what's before it:** 440 − 10% is 396.
  Anywhere else, 10% is 0.10. The row spells out how it was read.
- **A name before "(" is a function;** any other name is a ticker.
- **Inside a function, commas separate,** so write 10000, not 10,000.

**The functions,** the first five in Excel's order and with its signs:

| You type | Gives | Formula |
|---|---|---|
| `pmt(6%/12, 360, 200000)` | −1,199.10 a month | the identity below |
| `nper(9%/12, -500, 10000)` | 21.75 months | the same |
| `rate(24, -500, 10000)*12` | 18.16% a year | the same, solved by bisection |
| `pv(…)`, `fv(…)` | what it's worth today, or at the end | the same |
| `ear(6%, 12)` | 6.17% | (1 + a/m)^m − 1 |
| `annual(5%, 90)` | 21.88% | (1 + R)^(365/days) − 1 |
| `cagr(100, 150, 3)` | 14.47% a year | (end/start)^(1/years) − 1 |
| `regain(20%)` | 25% to get back to even | L / (1 − L) |
| `hitrate(60, 40)` | 40% of trades must win to break even | loss / (win + loss) |
| `shares(500, 440, 396)` | 11 shares | risk / \|entry − exit\|, rounded down |

**The identity.** For a rate r a period and n periods, with money you
receive positive and money you pay negative:

    PV·(1+r)ⁿ + PMT·k·((1+r)ⁿ − 1)/r + FV = 0,    k = 1 + r·b

b is 1 when payments come at the start of each period, else 0. At r = 0 it
is PV + PMT·n + FV = 0. Solving for n:

    (1+r)ⁿ = (PMT·k − FV·r) / (PMT·k + PV·r)

**Where an answer could mislead, the row says so:**
- **`rate` can have two answers.** Receive 1,000, pay 300 for 8 years, then
  receive 1,200: both −14.1% and 12.3% fit. Both are shown.
- **`nper` can have none.** At 9%, $50 a month never covers the $75 of
  interest on $10,000.
- **`annual` under a year** assumes the rest of the year repeats.
- **`shares` assumes you get out at your exit.** A stock can open below it.

**Not included:** memory, saved sums, taxes, and currency conversion, which
is World's FX. Whether to pay down a debt or invest is the
[debts design](liabilities-design.md)'s question; this only does the sum.
`shares` works from the loss you choose, and suggests none.

## 5. The build

**Two pull requests,** each on the maintainer's go. No schema step.

| | What | Where | Tests |
|---|---|---|---|
| **1** | "What you've said", and "Look for a halt" | `services/description.py` reads the alerts and the decisions; `gui/pages/description.py`, `gui/pages/alerts.py`; the guide | alerts and decisions on MSFT show and AAPL's don't; BRK.B's two spellings; a decision on the book only; the empty text; the button appears only when a stock didn't trade |
| **2** | CALC | `data/calc.py`, new and pure: a small parser, never Python's `eval`, and the formulas; `gui/command_search.py`; `services/names.py` loads the closes with the names, off the GUI thread; the guide | each formula against its identity and the examples above; both roots of `rate`; the percent rule; bad text gives a message, never an error; every search without `=` unchanged |

## 6. What's left of Godel

Its [documentation](https://godelterminal.com/docs) lists the same 48
commands as in November. HRH, in the app only, makes 49.

| | Commands | Why |
|---|---|---|
| **Built: 29** | DES, FA, ERN, EM, SI, GR, EVT, DVD, QM, HCP, WEI, IMAP, HMAP, GLCO, MOST, HDS, N, SECF, EQS, OMON, OVME, G, HMS, HP, CF, IPO, HELP, AL, HRH | On daily data where Godel's is live. ERN and EM without estimates; WEI and GLCO through US funds |
| **Done another way: 3** | BROK, PDF, CHANGE | Your broker's files, `settings.toml`, and DECISIONS.md |
| **Waiting: 1** | FX | Massive's free Currencies plan. Crypto prices, which aren't a Godel command, wait for it too |
| **This design: 3** | NOTE, HALT, CALC | Section 7 |
| **Ruled out, no free source: 3** | ANR, TRAN, TOP | Analysts' ratings, call transcripts, Reuters' headlines |
| **Ruled out, live only: 4** | TAS, ALLQ, FOCUS, WEIF | They need real-time subscriptions, and the desk is daily |
| **Ruled out, Godel's own: 6** | TREND, WJI, CHAT, AUM, ACM, ENT | About its users and their accounts |

## 7. The questions

**Answered 2026-12-24: all as recommended.** No notes, the link, and CALC
in Ctrl+K with your stocks' last closes.

1. **NOTE: what do you want?**
   - **Recommended: no notes,** and the "What you've said" card.
   - **Or notes,** as in section 2's last table. **Or neither.**
2. **HALT: a link or a page?**
   - **Recommended: the link,** where an alert's stock didn't trade.
   - **Or the page,** fetched when you ask. You'd accept Nasdaq's feed
     terms by using it.
3. **CALC: build it in Ctrl+K?**
   - **Recommended: yes,** after the card.
   - **Or skip it.** Windows' calculator and Python cover the sums.
4. **If CALC is built, should it know your stocks' last closes?**
   - **Recommended: yes.** `=MSFT-10%` is the one thing the others can't do.
   - **Or no:** you type every price, and the names loader stays as it is.

## 8. Not verified

- **The feed itself:** its exact format, how far back `haltdate` goes, and
  whether a halt still on from an earlier day appears. It wasn't called.
- **The date of the feed's terms.** They carry none, and name NASDAQ OMX,
  the company's old name.
- **Whether trading your own account is "non-commercial"** under Nasdaq's
  site terms. It matters only for the page.
- **How often a halt costs a stock a whole session.** The store holds two
  market sessions so far, too few to count from.
