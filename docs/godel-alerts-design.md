# Godel's AL (Alerts): your own levels, checked every day — the design

**Status: approved 2026-12-24 (D184), all as recommended** (section 10).
**ALa is built (D187);** what building it settled is in
[DECISIONS.md](../DECISIONS.md). ALb waits for the maintainer's go
(section 9). [godel-priority-4-plan.md](godel-priority-4-plan.md)
had left AL out because "the desk is daily"; D184 adds it. It keeps the
daily clock, and says what that costs. The examples use MSFT, AAPL and SPY.

## 1. In short

- **You set a price, a day's move or a date, with your reason.** The daily
  run checks it against each finished session and tells you when it's met.
- **You hear the next morning, not live.** The free data is one bar a day.
- **An alert is watching, met, or not checked.** One that couldn't be
  checked says so, and since when.
- **A met alert stays in view until you say what you did.** Each is kept,
  so a review can set your exits beside your trades.
- **It only tells you.** No alert says buy or sell, and no order code
  exists.

## 2. What Godel has, and what's kept

Godel's AL (`godelterminal.com/docs/commands/al`, read 2026-12-24, marked
beta there):

| Godel | Here |
|---|---|
| Price, change or change % against a value (>, <, =) | **Price and change %.** A change in dollars is a price |
| Live, in the browser | **Daily** (section 4) |
| Fires once, then clears itself | **Fires once, then waits for your answer** |
| A desktop notification, with a choice of sounds | **The notification** (section 6) |
| Nothing on why, and no history | **Added:** a reason, and a record |

## 3. What can be watched

| In the first version | Met when | Example |
|---|---|---|
| **Price, on the close** | the session closes at or beyond the level | MSFT closes at or below 400 |
| **Price, touched** | the session's low or high reaches it | AAPL trades at or above 300 |
| **A day's move** | the close is at least x% from the close before | SPY falls 3% or more in a day |
| **A date** | the day comes | Review MSFT by 2027-03-15 |

- **A fall from your entry is a price.** Type "10% below 440" and the form
  saves 396.00, showing the sum.
- **A price or a date is met once.** A day's move is met on every session
  that makes it, until the alert ends.
- **It covers** every exchange-listed US stock and fund: Massive's daily
  market summary. Mutual funds, options, crypto, indices and foreign
  listings are refused when you set one, with the reason.

**Left for later:**
- **A fall from a high.** Its level moves, so one missing session can make
  it wrong.
- **A moving-average cross, and volume against its average.** They need
  each ticker's own history, at one more request a ticker.
- **News, filings and earnings.** They aren't prices. Set a date instead.

## 4. When you'd know

- **A close beyond a level:** at the next daily run. It's exact, and in
  time for the next open if the run is.
- **A touch:** the same. The day's low says it happened, not when. The high
  and low are the regular session's: over 505 sessions of SPY, Massive's
  matched IBKR's regular-hours bars within 0.02% on at least 99% of days.
- **A date:** that day. It needs no data.
- **Why not sooner.** Massive's free plan serves a day's bar from 8:15 PM
  New York. To hear the evening before, schedule `alerts check` (section 8)
  after that.
- **The run needs the machine on.** If it was asleep at the set time,
  Windows can start the task when it wakes, which may be after the open.
- **Alerts go first in the run.** The last 15 runs took 2 to 11 minutes.
  The alerts need two requests, so about half a minute.

**The fetch is new.** Today the market summary comes only from a button on
Movers or World. With a price or move alert on, the daily run fetches the
splits and every session since the last one stored:
- It's the same two requests for one alert or fifty.
- Movers starts each day current too, as D137 meant it to.
- **The cost is disk:** 1.2 MB a session, so about 300 MB a year in the
  store, and in each of its daily copies.

**Live, while TWS is connected.** Markets already asks IBKR for quotes, one
name at a time. An alert could too, but only while the app is open and
you've connected by hand. Quotes are delayed without a paid subscription,
and a check every few minutes misses a touch in between. A broker's own
price alerts do this better, with your computer off. So the first version
has none of it (section 10, answer 6). Nothing ever reconnects by itself.

## 5. Being right

**Splits.** A level is on the price scale of the day you set it. For
session `t`, with the alert set on day `b`:

    level_t = level × Π from/to     over the splits executed after b, up to t

A 4-for-1 split turns 400 into 100, and the page shows both. It's the rule
Movers uses for a day's change (D142), on prices as traded.
- **A session is checked only once the split list has been fetched after
  it closed.** Otherwise a split would look like a crash.
- **A gap the size of a split, with none listed,** still counts as met, and
  says "this may be an unlisted split" (D57's test). Holding it back could
  hide a real fall.
- **A spin-off isn't in the split list,** so it can look like a fall.

**Dividends don't move a level.** It's a price as traded (D38), the one
your broker shows. A large payment can take a price through a level with
nothing lost, so a met alert says when that day was an ex-date, if the
dividend is stored.

**One alert for each crossing.** The check replays the sessions in order:
- **It's met on the first session that meets it,** and dated by that
  session, not by the run that found it. Then it stops: ten more days below
  are still one event.
- **"Set again" waits for the price to come back** across the level first.
- **Already met when you set it?** The form says so and asks: record it as
  met now, or wait for the price to come back.
- **A gap through the level** shows the open: "opened at 380.10, already
  below 400". The level itself never traded.
- **The first session** is the first to close after you set it, or for a
  touch, the first to open after.

**When it can't be checked:**

| What happened | What you see |
|---|---|
| No run, or a failed fetch | "Not checked since Dec 18: 3 sessions", and why. The next run checks each missed session in turn, 40 at most |
| The ticker has no row in a stored session | "MSFT has no trades on Dec 22". After five: "it may be delisted or renamed", naming the company's new ticker when the stored ticker list has it (by CIK) |
| The ticker now belongs to another company | The check stops and says so |
| No Massive key | Only dates can be set, and the form says why |

- **An end date is optional.** An alert that reaches it unmet says so once.
- **Changing a level ends the alert and starts a new one.** Both stay in
  the record, so an exit that was moved can be seen to have moved.

## 6. How it reaches you

1. **The page:** met first, then not checked, then watching, with the
   distance to each level.
2. **In the app:** the sidebar's Alerts row counts the met and the
   unchecked, and the status bar says so at launch. Launching fetches
   nothing (D142).
3. **The daily run** prints each one and keeps it in the run's notes. A
   failed fetch is one of the run's problems.
4. **`desk status`** gains an `alerts` part. An unchecked alert is a
   problem there, so it's on the first line of every routine.
5. **`/morning`** lists the met and the unchecked before anything else, and
   offers `alerts check` when some are unchecked.
6. **A Windows notification** from the daily run, with the app closed.

**The notification was tested** with a harmless message, from a temporary
scheduled task set up like the daily run's (Windows 11):

| Way | Result |
|---|---|
| Windows' own notification, through the PowerShell that ships with it | Accepted with no error, **but not delivered: notifications are off in Windows on that machine** |
| The older tray balloon, through `ctypes` | Reports success, with no way to tell whether it showed |
| A plain message window, through `ctypes` | Stayed open its four seconds, with notifications off |

- **None needs a new dependency,** and nothing leaves the machine.
- **"Sent" doesn't mean "seen".** The first way can ask Windows whether
  notifications are on. So the run asks first, and the run's notes and the
  page both say when they're off.
- **It carries the ticker and the condition only,** since it can show on a
  locked screen. Your reason stays in the app.
- **The page has a switch and "Send a test".** The notification says
  "Windows PowerShell". To say "Quant Hub", Windows needs one per-user
  registry entry. **It isn't written** (D190): that's the maintainer's
  choice.
- **What it can't do:** a task set to run while signed out can't show
  anything. And if the run never happens, nothing tells you until the next
  launch or `/morning`.

## 7. Your reason, and the record

**Each alert has a reason** ("below here I was wrong") and, optionally,
what you plan to do. Both are shown when it's met. Quant Hub never writes
either.

**Each time one is met, a row is kept:** the session, the level on its
scale, the open, high, low and close, when the run found it, and whether
the notification was accepted. Then your answer, with its date:
- **Acted:** you did what you planned.
- **Kept it:** you didn't, and one line says why.
- **Dropped:** it no longer mattered.

It's a record, not a grade. `/review` sets each one beside your next trade
in that name from the imported history, or says there was none.

**Exits you wrote elsewhere.** Quant Hub doesn't read your notes. When you
give a price or a date to get out in `/consider`, the routine offers the
alert, shows the exact line, and adds it only on your OK, as it does with
claims (section 10, answer 5).

## 8. Where it lives

**The page, "Alerts"** (Ctrl+K: `AL`, not a ticker in Massive's list), sits
after Desk. It has the met alerts with their three answers, the rest in a
table, the form, the history, and "Check now". **Find (D176)** offers it
for any listed stock or fund: "msft al" opens the form on MSFT.

**The command,** `py -3.12 -m quant_hub.alerts`:

| | |
|---|---|
| `list [--all] [--json]` | reads them. The only one a routine may run without asking |
| `check` | fetches what's missing, and checks |
| `add "MSFT close <= 400" --why "…" [--plan "…"] [--until DATE]` | also `touch >= 300`, `day <= -3%`, `date 2027-03-15` |
| `answer ID acted\|kept\|dropped [--why "…"]`, `end ID` | the page's buttons |

**The code:**

| Where | What |
|---|---|
| `data/alerts.py`, new, pure | the conditions, their text form, and section 5's replay |
| `storage/alerts_store.py`, new | two tables, schema v25 or the next free number |
| `services/alerts.py`, new | fetches through the market summary's own steps, checks, answers |
| `services/notify.py`, new | the Windows notification, and whether it's on |
| `snapshot.py`, `services/desk_report.py` | the run's first step (`--no-alerts` skips it), and `status`'s part |
| `gui/pages/alerts.py`, `sidebar.py`, `name_pages.py` | the page, the count, Find |

**The tables:** `alerts` (ticker, CIK, condition, level, the day set, the
end date, both texts, state, last session checked, any problem) and
`alert_events`, one row an alert and session, so a rerun can't add a
second. The store's copies and the export carry them.

**Empty states:** "No alerts yet. Type a ticker and a level."; "Price
alerts need Massive's free key: `[massive] key` in settings.toml. Dates
work without it."; and "Nothing is checking these: schedule the daily run,
or press Check now."

**The guide:** an entry in `pages/book.md`, a row in `data.md`,
`commands.md`, and the `AL` code.

## 9. The tests, and the split

1. **Each condition** just short of, at and beyond its level, both ways,
   and set before, during and after a session.
2. **Splits:** forward, reverse, two in a row, one on the day set and one
   the day after. No check before the split list is in.
3. **One event a crossing:** "Set again", a rerun, already met when set, a
   gap; and catching up gives the same events as running every day.
4. **Never silent:** a missed run, a failed fetch, a missing row and a
   reused ticker each give "not checked", never "watching".
5. **The run:** alerts first, a failure doesn't stop the snapshot, and with
   only dates set nothing is fetched. The notification off, on and failed,
   with a stand-in for Windows.
6. **The page** at 1280 px, its empty states, the count, `AL`, "msft al";
   the command's JSON; the migration.

**Two pull requests:**
- **ALa:** the checks, the store, the daily run, the command, `desk status`
  and `/morning`. It's useful alone.
- **ALb:** the page, the count, the notification, Find, `/consider` and
  `/review`.

## 10. The answers (approved)

Approved 2026-12-24, all as recommended (D184).

1. **Which conditions first?**
   - **Approved:** price, a day's move and a date. They need one or two
     sessions, so they're right from the first day.
   - **The alternative:** also a fall from a high and a moving-average
     cross, in a third pull request, with each ticker's history.
2. **What does a price alert mean unless you say otherwise?**
   - **Approved:** the close: one clear number a day, known before the
     next open.
   - **The alternative:** a touch, which is met sooner and more often. On
     SPY since August 2021, with a level 5% below each day's close, 48% of
     first touches also closed below that day, and 79% did by five sessions
     later. (One fund, overlapping windows: a rough guide.)
3. **How should the daily run reach you when the app is closed?**
   - **Approved:** a Windows notification. You'd turn notifications on
     in Windows' settings first.
   - **The alternatives:** a message window that ignores that setting and
     stays until you close it. Or neither: the app and `/morning` only.
4. **What happens to a met alert you haven't answered?**
   - **Approved:** it notifies once, then stays at the top of the page
     and in every `/morning` until you answer. "Kept it" needs a reason.
   - **The alternative:** it's said once and goes to the history, and the
     answer is optional.
5. **May a routine add an alert?**
   - **Approved:** yes, from an exit you state in `/consider`, on your
     OK of the exact line.
   - **The alternative:** only you, on the page or by the command.
6. **Live checks while TWS is connected?**
   - **Approved:** no. Use your broker's alert for a live warning, and
     this one for the reason and the record.
   - **The alternative:** a later pull request that checks every five
     minutes while the app is open and connected, marked "seen live". The
     daily check still decides.

## 11. What stays out

- **Orders of any kind,** or a word on what to do.
- **Email, text messages and push services:** nothing leaves the machine.
- **Alerts a model sets** (models have the desk), a second process that
  watches all day, and levels drawn on Chart (easy once both exist).
