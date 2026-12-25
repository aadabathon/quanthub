# Debts on Portfolio: the design

**Status: approved 2026-12-24,** with every recommendation in section 9.
Part one is built (D191, which lists what differs): the math, the table and
the command. The card and the routines' switch are part two. Every money
figure is made up: a $60,000 book, and a $20,000 loan at 7% with 60 months
left.

## 1. In short

- **You type each debt once.** A Debts card on Portfolio shows them beside
  your holdings, with your net worth.
- **Paying one down earns its own rate, for certain.** $5,000 off the 7%
  loan is worth $361 after a year.
- **Investing it might earn more or less.** The card gives each voice's
  range, and its chance of ending below that $361.
- **Keeping the debt also magnifies your book.** Here the book is 1.5 times
  your own money. So investing has to average about 10.7% a year, not 7%,
  for your net worth to grow as fast.
- **Nothing else changes:** not Portfolio's risk numbers, nor the desk's
  claims and scores.

## 2. The math

### What paying down earns

A loan at annual rate `a`, compounded `m` times a year, adds `i = a/m` each
period. After a payment `P`, the balance goes from `B` to `B(1 + i) − P`.

Take the same loan twice, one with `X` less owed today, and subtract. The
payments cancel, and the gap grows by `1 + i` each period, whatever the
payment. So a dollar paid down earns the loan's own rate:

    r = (1 + a/m)^m − 1        7% monthly: 7.23% a year; daily: 7.25%

- **It's riskless,** because no market outcome enters it, for as long as
  you'd otherwise have carried the debt. Refinancing or selling ends it.
- **Two exceptions:** a variable rate is certain only until it next
  changes, and paying a debt that would have been forgiven earns nothing.
- **After tax:** if each dollar of interest cuts your tax by `d`, use
  `i(1 − d)`. At 22%, 7.23% becomes 5.60%.

### Prepaying, worked through

The $20,000 loan costs $396.02 a month. Pay $5,000 today and keep the
payment:

| | As it is | $5,000 paid today |
|---|---|---|
| Months left | 60 | 43 |
| Interest still to pay | $3,761 | $2,000 |

It saves about $1,760, 35% of the $5,000. **That isn't the return:** the
money comes back only from month 43 on, as payments you no longer make. A
balance is what its remaining payments are worth at its own rate, so those
payments are worth exactly $5,000 today at 7%. The return is 7.23% a year.

The card uses one year, the voices' longest claim. If the loan would end
sooner, the payments you're freed from earn cash's rate for the rest of it.

### What investing has to beat

**In the year:** a return above `r / (1 − t)`, with `t` the tax on it.
That's 7.23%, or 8.50% at 15%.

**With the risk counted:** let `V` be the book, `D` the debts and
`N = V − D` your net worth (question 1 may add to it). The book is
`w = V/N` = 1.5 times your own money, so its 1% fall is your 1.5% fall.
With `μ` and `σ` the book's mean return and volatility and `ρ = ln(1 + r)`,
net worth grows at

    g(w) = ρ + w(μ − ρ) − ½w²σ²

That's Kelly's growth with the debt's rate in place of cash's (`kelly1956`
and `merton1969`, both in the canon). Paying `X` out of the book moves `w`
to `w' = (V − X)/N`, here 1.375. Both grow equally fast at `g(w) = g(w')`:

    μ* = ρ + ½(w + w')σ²  =  7.0% + 3.7%  =  10.7%        (σ = 16%)

So investing matches paying down at a mean of 7.0% a year on average, and
at 10.7% in growth. The 3.7 points pay for the extra risk. (Both are in
Sizing's unit, 252 times the daily mean, where 7.23% a year reads as 7.0%.)
A simulation agrees: at 10.7%, both grow 9.62% a year.

### The chance of falling short

Each voice already claims the book's and SPY's return over 252 sessions, as
five quantiles. The card joins them on a normal scale and reads off the
chance of ending below `r / (1 − t)`. That's exact for a normal voice, and
within 3 points on the US market since 1926.

- **Four voices claim no drift, on purpose:** `baseline`, `garch`,
  `bootstrap` and `gjr` (in review). To them no risk is ever paid, so at
  16% volatility they say 67%. That's their assumption, not evidence, and
  the card groups them apart.
- **`regimes` and `tail` claim one.** The market itself, since 1926 and
  with bills at 4%, ended below 7.23% in 35% of one-year stretches.
- **The card also says** that no one-year claim has a score yet (the first
  come due a year after your first snapshot), and that a claim counts the
  book's cash as earning nothing.
- **Longer than a year isn't shown,** as no voice claims it. Over five years
  the market fell short 30% of the time, on only about 20 separate stretches.

### What paying down gives up

- **Cash you could need.** A loan doesn't hand the money back. The card
  prices that: $5,000 in cash at 4% earns $200, so having it to hand costs
  $161 a year.
- **An employer match.** A 50% match is 50% on the day, which this loan
  takes 5.8 years to earn. Quant Hub can't see your plan, so the card lists
  it as not counted.
- **A low fixed rate.** Inflation shrinks both sides' dollars alike, so it
  drops out. What matters is the debt's rate against cash's. A 3% loan with
  cash at 4%, or one with no interest until a date, costs nothing to keep
  while cash earns more.

## 3. What a debt is

| Field | | |
|---|---|---|
| Name | needed | your own words: "car loan" |
| Balance, and the day it was right | needed | dollars; today by default |
| Annual rate | needed | percent, as the lender states it |
| Compounds | monthly | or daily, or yearly |
| Rate is | fixed | or variable: the card then says "at today's rate" |
| Payment a month, or the last one's month | optional | either gives the other |
| No interest until | optional | a date |
| Tax saved on interest | 0% | what your tax falls by per dollar of interest |
| What it bought is worth | optional | a house, a car (question 1) |

- **With a payment,** the balance is carried forward month by month and
  marked: "≈ $16,538, estimated from Dec 1". Typing the real one adds a
  dated record, and the estimate restarts there.
- **Without one** (a credit card, say), it stays as typed, with its age,
  amber after 35 days. A card you clear every month isn't a debt here.

## 4. What the page shows

A **Debts** card under Growth, here with the made-up example:

**Net worth** $40,000 · **Debts** $20,000 · **Book ÷ net worth** 1.50× ·
**Interest, next 12 months** $1,290

| Debt | Balance | Rate | Earns if paid down | Payment | Paid off |
|---|---|---|---|---|---|
| Loan A | $20,000 | 7.00%, fixed | 7.23% a year | $396 | Dec 2031 |

You pick the debt, the amount, your book or SPY, and the tax on what it
earns:

| $5,000, after a year | Pay it down | Keep it in cash | Invest it in your book |
|---|---|---|---|
| Gain | +$361 | +$200 | by voice, below |
| How sure | certain, while you'd carry the loan | certain, and still yours to use | a range |
| Book ÷ net worth | 1.38× | 1.50× | 1.50× |

| Voice | 5% to 95% of outcomes | Ends below $361 |
|---|---|---|
| *No drift:* `baseline`, `garch`, `gjr`, `bootstrap` | −$1,157 to +$1,505 | 67% |
| *Claims a drift:* `regimes` | −$900 to +$2,180 | 47% |
| *Claims a drift:* `tail` | −$1,440 to +$2,470 | 42% |

> Investing matches paying down at a mean of 7.0% a year on average, and at
> 10.7% for your net worth to grow as fast. The book's replayed mean is 12%
> ± 11%. The $5,000 is taken out of your book. Not counted: an employer
> match, tax on selling to pay, and your future pay, which would make the
> 10.7% lower.

- **It never says pay or invest.** Debts are listed by what paying them
  earns, highest first.
- **The inputs are the page's own:** cash's rate is **Rate %**, and the
  volatility and mean are the book's. The claims are the newest snapshot's,
  cited by number. Each voice gets its own row.
- **Net worth covers every account.** It isn't shown on the example book,
  nor are the leverage and the 10.7% once you owe as much as you own.

## 5. What it doesn't touch

**Debts enter the card, its command and the export, and nothing else:** not
Portfolio's Equity, weights, VaR, β, replay, As held, Growth or Kelly; not
What-if or the Hedge Lab; not the desk's snapshots, claims or scores. Those
are about the invested book. A loan payment out of your brokerage account
is a withdrawal, which As held already leaves out.

**A margin loan is counted once:**

| Your broker's file | Portfolio's Equity today | The card |
|---|---|---|
| Shows negative cash (IBKR, the generic layout) | already less the loan | shows it, subtracts nothing |
| Leaves it out (Fidelity); the imported history matches the file's cash to the cent | too high by the loan | takes it from the history, subtracts it once |
| Leaves it out, with no such history | too high, and nothing shows it | you type it as a margin loan; it's set aside once a file or the history shows it |

From the history, it's how far each account's settled cash and margin sit
below zero: `cash_lines` in `models/ledger.py`, mirrored. You type only its
rate, which no file gives.

**Found on the way, not fixed here:** in the last two rows, Portfolio's own
weights and volatility are too low. The desk gets it right when the history
matches. That needs its own change.

## 6. Storage and privacy

- **One table, `liabilities`,** in the local store: a dated row for each
  balance or change, none edited. It takes the next schema step, v26.
- **No request to a provider carries a debt,** and no log line holds a name
  or a figure. `desk status` doesn't mention them.
- **Copies:** export and restore already take every table. The off-machine
  copy is encrypted. The daily copies and a manual export are plain, as
  they are for your holdings.
- **Removing a debt** deletes its rows, after a backup. Older copies keep
  them until you delete those.
- **No logins, no account numbers.** A name with four digits in a row, a
  year aside, is refused.
- **The commit guard** (`tools/holdings_scan.py`), which reads only your
  broker's downloads today, learns this table's amounts too.

## 7. Entering, and finding it

- **On the card:** "Add debt…", "Update…" and "Remove…". Ctrl+K's "Debts"
  opens Portfolio at the card.
- **`python -m quant_hub.liabilities`:** `list`, `add`, `update`, `compare`
  and `remove`. `add` and `update` ask for the figures one by one, so they
  don't stay in your shell's history.
- **No debts:** "No debts entered. Add one to see what paying it down earns."
- **No positions:** the debts and their rates, without net worth.
- **No snapshot:** the two certain columns, and the button that takes one.

## 8. The build

**Two pull requests,** each on your go: first the math, the table and the
command, then the card and question 2's answer. Each brings its part of the
guide, with every empty message quoted.

**Tests,** on made-up figures:
- the saved payments are worth `X` at the loan's rate, both sides grow
  equally fast at `μ*`, and the chance is exact on a normal voice;
- each row of the margin table is subtracted exactly once;
- **with debts entered, Portfolio's numbers and the desk's book and claims
  are the same as without;**
- a v25 store and a restored export keep every row, and no log line or
  request holds a name or a figure.

**Left out:** splitting money across several debts, refinancing, deferred
interest charged back to the purchase, a house's own ups and downs, debts
not in dollars, and reading balances from a lender.

## 9. The questions

1. **What counts in net worth?**
   - **Recommended: the book, less the debts, plus what a debt bought when
     you give its worth.** Otherwise a mortgage shows with no house beside
     it, and the leverage is nonsense.
   - **Or the book less the debts only.** One figure fewer to keep current,
     and wrong for anyone with a mortgage.
2. **May the trading routines read your debts?** What a routine reads goes
   to the model's provider, as your holdings do now.
   - **Recommended: only if you turn it on** in the profile
     (`[agent] debts`). Then `/consider` and `/week` can set new money
     beside what paying down earns.
   - **Or never:** the card and the command are for you alone.
3. **Should the card show the growth hurdle,** 10.7% in the example?
   - **Recommended: yes, beside the plain 7.0%.** It's the one figure that
     prices the risk of investing while you owe. It's strict, since it
     can't see your future pay.
   - **Or only the 7.0% and the chances.** Simpler, without that price.

## 10. Not verified

- **A real margin loan in a broker's file.** Those rules come from the
  code; no account's file was opened.
- **Lenders' own arithmetic.** Some count days, not months, so an estimate
  can be a few dollars off the statement.
- **Real voices' answers.** The 47% and 42% are made up. No desk was read.
