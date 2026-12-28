# The idea record: can you pick stocks that beat the market?

**Status: built 2026-12-28 (D197),** as approved (section 11).
[D197](../DECISIONS.md#d197--the-idea-record-do-your-stock-picks-beat-the-market-2026-12-28)
has what was settled on the way. The examples use AAPL and SPY with made-up
figures. The measurements are from simulations and from 32
US stocks with enough stored history.

## 1. In short

- **The question:** when you, or an agent, say a stock will beat the market,
  is that better than luck?
- **An idea** is a stock, a direction (beat or lag) and where it came from.
  You don't have to own it.
- **A forecast** is five quantiles of the stock's return over the market for
  the next 63 sessions. You and the agent each write one, without seeing the
  other's.
- **The record** counts every idea together and says how well the forecasts
  lined up with what happened, by who forecast and by where ideas came from.
- **It gives a verdict twice,** after 125 and 250 resolved ideas, and not in
  between.
- **You get** a command, `python -m quant_hub.ideas`. The daily run resolves
  what's due. A page comes later. Nothing here trades.

**Why the desk's record can't do it.** The desk scores a claim only against a
baseline on the same snapshot, and the baseline covers your holdings for 21
sessions, not other stocks. The desk also tests each stock alone. One
forecast a stock would read "too few" for good.

## 2. What's scored

The stock's total return $R$ less beta times SPY's, from the idea's start to
63 sessions later, dividends in:

```math
y = R_{\text{stock}} - \beta\,R_{\text{SPY}}.
```

That's what you'd earn on one dollar of the stock with β dollars of SPY sold
against it, left alone for the quarter.

- **Beta is fixed when the idea is recorded,** from a regression on the last
  252 sessions' daily returns: $r_t = a + \beta m_t + e_t$.
- **The start is the close of the next session that hasn't opened yet.** An
  idea recorded on Saturday starts at Monday's close, and so does one
  recorded before Monday's open. One recorded during Monday's session starts
  at Tuesday's. Forecasts are taken until the start, so nobody can forecast
  a move that has already happened.
- **Always 63 sessions.** One horizon keeps the record in one piece, and
  leaves no choosing the length that flatters.

## 3. The yardstick: no edge

Each idea gets a no-edge forecast, fixed when it's recorded. With $\sigma$
the daily volatility of the regression's leftover $e_t$, the stock's **usual
move** over the window is $s = \sigma\sqrt{63}$, and

```math
\ln(1 + y) \sim N\left(-\tfrac{s^2}{2},\, s^2\right), \qquad
q_\tau = e^{\,z_\tau s - s^2/2} - 1.
```

**It averages zero, so its middle is a little below zero.** A volatile stock
has a few big winners that carry the average, so the typical result is
negative. At 45% a year of its own volatility, the median is −2.5% over 63
sessions. A yardstick centered on zero would hand 0.6% of skill to anyone
who merely knew that, and 1.3% at 65%. A real edge is worth about 2%
(section 5).

**On real stocks** (138 windows, 32 stocks):

| | Expected | Found |
|---|---|---|
| Below the 5% line | 5% | 7% |
| In the middle half | 50% | 50% |
| Above the 95% line | 5% | 9% |

So its tails are a bit thin. The stocks are ones somebody chose to store, in
a mostly rising market, so this is a check and not a proof.

## 4. The main number: did you lean the right way?

**Your lean** on idea $i$ is how far your median sits from the yardstick's,
in usual moves, held to between −1 and 1. **The result** is $z_i = y_i/s_i$.
The record's main number is their correlation, measured from zero:

```math
c = \frac{\sum_i u_i z_i}{\sqrt{\sum_i u_i^2\,\sum_i z_i^2}}, \qquad
u_i = \mathrm{clip}\left(\frac{\text{your median} - \text{its median}}{s_i},\,-1,\,1\right).
```

- **From zero, not from the averages:** if you only name winners and they all
  win, that's an edge, and an ordinary correlation wouldn't see it.
- **Held to ±1** so one bold call can't decide the record. In simulations
  with a few very bold calls, that raised the chance of seeing a real edge
  from 80% to 88%.

**An example.** AAPL has a beta of 1.2 and a usual move of 12%.

| | 5% | 25% | 50% | 75% | 95% |
|---|---|---|---|---|---|
| No edge | −18.5% | −8.4% | −0.7% | +7.7% | +20.9% |
| You | −15% | −5% | +3% | +11% | +25% |

Your lean is (3.0 + 0.7) / 12 = 0.31. AAPL then returns 9% and SPY 4%, so
$y$ = 9 − 1.2 × 4 = 4.2%, and $z$ = 0.35. The idea adds 0.31 × 0.35 = 0.11.

**Is it luck?** Ideas overlap: at five a week, 63 or so are open at once. And
stocks still move together after the market is taken out. Over the 32 real
stocks, the average correlation left between two of them is 0.05. Counting
each idea as independent then finds an edge that isn't there 24% of the time
when every idea is a "beat".

So the test counts **days, not ideas**. Follow each idea's hedged dollar day
by day, with $V$ and $M$ the stock's and SPY's value since the start. Then
add up every idea open that day:

```math
G_t = \sum_{i\ \text{open}} \frac{u_i}{s_i}
\bigl[(V_{i,t} - V_{i,t-1}) - \beta_i (M_{i,t} - M_{i,t-1})\bigr],
\qquad T = \frac{\sum_t G_t}{\sqrt{\sum_t G_t^2}}.
```

- **It's the same sum:** the daily gains add up to $y$ exactly, so
  $\sum_t G_t = \sum_i u_i z_i$.
- **Why it's fair:** with no edge, each day's gain averages about zero
  whatever came before. Days don't overlap, and stocks that moved together
  are already added up within the day. $T$ is then close to a standard
  normal.
- **The error range** on $c$ is $\pm 1.96 \times \lvert c/T \rvert$, shown beside it.

This is the calendar-time portfolio of [Jaffe
(1974)](https://doi.org/10.1086/295655), by day.

**Why only two verdicts.** Checking every week against the usual 1.96 finds a
false edge 21 to 27% of the time. So the record gives one at 125 resolved
ideas, if $T$ is beyond ±2.797, and one at 250, if it's beyond ±1.977
([O'Brien and Fleming, 1979](https://doi.org/10.2307/2530245)).
Together they're wrong about 5% of the time.

**What to expect,** at five ideas a week. 125 have resolved after 38 weeks
and 250 after 63:

| The truth | Mix of ideas | Verdict by 125 | Verdict by 250 |
|---|---|---|---|
| No edge | half beat, half lag | 0.4% | 5% |
| No edge | all beat | 0.7% | 6% |
| Correlation 0.20 | half and half | 24% | **85%** |
| Correlation 0.20 | three in four beat | 16% | 71% |
| Correlation 0.20 | all beat | 7% | **45%** |
| Correlation 0.10 | half and half | 4% | 34% |
| Correlation 0.05 | half and half | 1% | 11% |

- **Record stocks you think will lag, too.** With beats only, one shared
  swing moves every idea the same way, and the odds of seeing a real edge
  fall by half. A forecast needs no trade.
- **A small edge won't show.** At 0.05, not in a year, nor in several.

## 5. The second number: the whole forecast

The desk's quantile score, divided by each idea's usual move so a volatile
stock doesn't count more, against the yardstick's:

```math
\text{skill} = 1 - \frac{\sum_i S_i/s_i}{\sum_i S^{\text{no edge}}_i/s_i}.
```

In the example you score 0.110 and the yardstick 0.141, and lower is better.

**It has no verdict, on purpose.** It mixes leaning the right way with
getting the width right, and the width is the louder part. A perfectly
stated edge of 0.20 earns 2.0% of skill. On the real stocks, only changing
the volatility window from 252 sessions to 63 earned 1.9%, with no view on
any stock.

Beside it, the share of results inside your middle half and your 5–95% band
says whether your ranges are honest.

## 6. Who, and from where

| | What it is | How it's scored |
|---|---|---|
| **Author** | Who wrote the forecast: `me`, `llm`, or a name | Sections 4 and 5, with verdicts |
| **Source** | Where the idea came from: `me`, `llm`, `person` or `screen` | Section 4 with the idea's direction, +1 or −1, as the lean |

- **Each idea counts once for its source,** however many forecast it.
- **A source gets a number and its error range, never a verdict.** With four
  of them, one would pass by luck about a fifth of the time.
- **Two authors are compared** side by side on the ideas both forecast.
- **Every author is also shown by source,** so you can see whether you do
  better on your own ideas than on someone else's.

**Blind.** The first forecast is hidden until the second is in or the window
starts. An agent should record its own first, since it reads what you type.
It's a reminder, not a lock: the store is a file on your machine.

## 7. The command

    python -m quant_hub.ideas add AAPL --beat --source screen --why "..."
    python -m quant_hub.ideas forecast 12 --author me --q "-15%,-5%,3%,11%,25%"
    python -m quant_hub.ideas list | show 12 | record   [--json]
    python -m quant_hub.ideas import forecast.json

- **`add`** fetches a year of closes for the stock and SPY, fixes the
  yardstick and prints it, with the start and the day it resolves.
- **`record`** prints, for example (made-up figures):

      me    84 resolved, 61 open.  Lean +0.09, give or take 0.21.
            Skill +0.4%.  46% of results in your middle half, 86% in 5–95%.
            First verdict at 125 resolved.
      llm   84 resolved, 61 open.  Lean +0.02, give or take 0.22. ...
      By source: person 31, +0.12 give or take 0.35; screen 53, ...

- **`import`** takes forecasts written before this exists: one JSON file with
  `name`, `direction`, `source`, `author`, `written_at`, `horizon_sessions`
  and `quantiles`. A direction of long or short reads as beat or lag. It works out the start and the yardstick from `written_at`
  by the same rules, keeps the file's hash, and marks the forecast **entered
  later**, since nothing can prove when a file was written. `record
  --no-imports` leaves those out. A forecast whose window has already ended
  is refused.

## 8. Storing and resolving

**Three append-only tables,** at the store's next free schema number. Nothing
can be edited or deleted, as on the desk.

| Table | One row holds |
|---|---|
| `ideas` | Stock, direction, source, why, when recorded, start, resolve day, price source, beta and its error, usual move, the yardstick's five quantiles |
| `idea_forecasts` | Idea, author, five quantiles, when written, and the file's hash if imported. One an author |
| `idea_outcomes` | Idea, status, $y$, and the 64 closes of the stock and of SPY |

- **Why not on the desk's snapshots:** they're frozen and hashed, and price
  only your book.
- **Why keep the closes:** the test needs each day, and the record mustn't
  move when a provider revises a price later. It's about 1 KB an idea.
- **The daily run resolves ideas** right after the desk's claims, in one
  price series per stock fetched then. A missing close waits, up to 10
  sessions, as on the desk.
- **If a stock stops trading,** a takeover say, both legs end at its last
  close, marked "ended early". Dropping it would hide the best and worst
  results.
- **Where the code goes:** `data/ideas.py` (the types), `models/ideas.py`
  (sections 2 to 5, with the derivation), `storage/idea_store.py`,
  `services/ideas.py`, `ideas.py` (the command), and a line in `snapshot.py`.
  The two papers in section 4 join the literature canon.

## 9. When it says no

- **Less than a year of closes:** "AAPL has 120 of the 252 sessions a beta
  needs." So new listings can't be ideas yet.
- **One already open:** "AAPL already has an open idea, #12, until March 31."
- **Too late:** "#12 started at Monday's close: no more forecasts."
- **A second forecast by one author:** "me already forecast #12."
- **Quantiles out of order,** or not five of them.
- **No price source** serves the stock. Crypto isn't covered: it waits for its
  own [daily prices](crypto-bars-design.md).
- **Fewer than 30 resolved:** the record shows counts only.

## 10. What it leaves out

- **Cash interest.** With bills at 4%, a stock with a beta of 1.3 should lag
  this measure by 0.3% a quarter. That moves $c$ by about 0.01.
- **Sectors.** Two chip stocks can both win because chips did. The error
  range allows for it, but the record doesn't separate it.
- **Costs, taxes and position size.** It scores forecasts, not trades.
- **Beta's own error,** ±0.3 at the median on the real stocks. It adds noise
  and doesn't favor anyone.
- **A page,** a buy or sell score, and any order.

**The build's tests** would include the no-edge simulation above, that the
daily gains add up to $y$, and the example in section 4 by hand.

**Not verified:** what Massive serves for a stock after it's delisted; and
the simulations' stocks are drawn from formulas (fat-tailed days, shared
moves, changing volatility, beta error), not from history.

## 11. The questions

All five were answered as recommended on 2026-12-28.

1. **When does the window start?** *Recommended:* the close of the next
   session that hasn't opened. You could trade near that price, and weekend
   news can't be forecast after the fact. *Or:* the last close before you
   write, as the desk does, which lets that news in.
2. **What's the main number?** *Recommended:* the lean's correlation. It
   answers the picking question. *Or:* the skill score, which matches the
   desk but mostly measures width.
3. **When does it give a verdict?** *Recommended:* at 125 and 250 resolved
   ideas, about 9 and 15 months at five a week. *Or:* once, at 250, with
   slightly better odds then and nothing before.
4. **Take forecasts written before it's built?** *Recommended:* yes, marked
   "entered later". *Or:* no, and the record starts the day it's installed.
5. **Show the no-edge numbers before you forecast?** *Recommended:* yes. You
   then say where you differ, and don't lose points guessing a stock's
   usual range. *Or:* hide them until you've written yours, which tests your
   sense of the range too.
