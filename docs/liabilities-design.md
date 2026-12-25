# Debts on Portfolio: the design

**Status: proposed 2026-12-24.** Nothing is built. Section 9 has three
questions. Every money figure is made up: a $60,000 book, and a $20,000
loan at 7% with 60 months left.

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

Take the same loan twice, one with `X` less owed today. Subtract them: the
payments cancel, and the gap grows by `1 + i` each period. After `k`
periods you owe `X(1 + i)^k` less, whatever the payment. So a dollar paid
down earns the loan's own rate:

    r = (1 + a/m)^m − 1        7% monthly: 7.23% a year; daily: 7.25%

- **Why it's riskless:** no market outcome enters it.
- **For how long:** as long as you'd otherwise have carried the debt.
  Paying it off or refinancing sooner ends it there.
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

It saves $1,762, which is 35% of the $5,000. **That isn't the return.** The
money comes back only from month 43 on, as payments you no longer make.
A balance is the value of its remaining payments at its own rate, so those
payments are worth exactly $5,000 today at 7%. The return is 7.23% a year.

Some lenders lower the payment instead. The money then comes back sooner,
and earns the same rate while it's in.

**The card uses one year,** the voices' longest claim: `X·r`, here $361. If
the loan would end within the year, the payments you're freed from earn
cash's rate for the rest of it.

### What investing has to beat

**In the year.** With `t` the tax on the return, investing wins when the
return is above `r / (1 − t)`: 7.23%, or 8.50% at 15% tax.

**With the risk counted.** Let `V` be the book, `D` the debts and
`N = V − D`. The book is `w = V/N` times your own money: 60,000 / 40,000 =
1.5. A 1% fall in the book is then a 1.5% fall in net worth. With `μ` and
`σ` the book's mean return and volatility, and `ρ = ln(1 + r)`, net worth
grows at

    g(w) = ρ + w(μ − ρ) − ½w²σ²

This is Kelly's growth rate with the debt's rate in place of cash's
(`kelly1956` and `merton1969`, both in the canon). Paying `X` down moves
`w` to `w' = (V − X)/N`, here 1.375. Setting `g(w) = g(w')` gives the mean
return at which the two grow equally fast:

    μ* = ρ + ½(w + w')σ²  =  7.0% + 3.7%  =  10.7%        (σ = 16%)

- **On average,** investing matches paying down at 7.0% a year.
- **In growth,** at 10.7%. The 3.7 points pay for the extra risk.
- **Checked by simulation:** at 10.7%, both grow 9.62% a year.
- **What it leaves out:** your future pay. Counting it would make the
  leverage, and this hurdle, smaller (question 3).

### The chance of falling short

Each voice already claims the book's and SPY's return over 252 sessions, as
five quantiles. The card joins them on a normal scale and reads off the
chance of ending below `r / (1 − t)`. That's exact for a normal voice.
On the US market since 1926 it was within 3 points of the true share.

- **Four voices claim no drift, on purpose:** `baseline`, `garch`,
  `bootstrap` and `gjr` (in review). To them, no risk is ever paid. At 16%
  volatility they say 67%. That's their assumption, not evidence, so the
  card keeps them in their own group.
- **Two claim one:** `regimes` and `tail`. The market itself, since 1926
  and with bills at 4%, ended below 7.23% in 35% of one-year stretches.
- **No one-year claim has a score yet.** The first come due a year after
  your first snapshot, and the card says so.
- **Cash in the book earns nothing in a claim,** so the voices are slightly
  low on a book that holds some.
- **Longer than a year isn't shown.** No voice claims it, and it changes
  little: over five years the market fell short 30% of the time, on only
  about 20 separate stretches.

### What paying down gives up

- **Cash you could need.** A loan doesn't hand the money back. The card
  prices that: $5,000 kept in cash at 4% earns $200, so having it to hand
  costs $161 a year.
- **An employer match.** A 50% match is 50% on the day, what this loan
  takes 5.8 years to earn. Quant Hub can't see your plan, so the card lists
  it as not counted.
- **A low fixed rate.** Inflation shrinks both sides' dollars alike, so it
  drops out. What matters is the debt's rate against cash's. A 3% loan with
  cash at 4% costs less than the cash earns, so waiting to pay is free. The
  same holds for a debt with no interest until a date.

## 3. What a debt is

| Field | | |
|---|---|---|
| Name | needed | your own words: "car loan" |
| Balance, and the day it was right | needed | dollars; today by default |
| Annual rate | needed | percent, as the lender states it |
| Compounds | monthly | or daily, or yearly |
| Rate is | fixed | or variable: the card then says "at today's rate" |
| Payment a month, or the last payment's month | optional | either one gives the other |
| No interest until | optional | a date |
| Tax saved on interest | 0% | what your tax falls by per dollar of interest |
| What it bought is worth | optional | a house, a car (question 1) |

- **With a payment,** the balance is carried forward month by month and
  marked: "≈ $16,538, estimated from Dec 1". Typing the real one adds a
  dated record, and the estimate restarts from it.
- **Without one** (a credit card, say), the balance stays as typed, with
  its age. After 35 days, a statement and a bit, the age turns amber.
- **A payment smaller than the interest** lets the balance grow, and the
  card says so.
- **A card you clear every month** isn't a debt here: it costs nothing.

## 4. What the page shows

A **Debts** card under Growth, with the example's made-up figures:

**Net worth** $40,000 · **Debts** $20,000 · **Book ÷ net worth** 1.50× ·
**Interest, next 12 months** $1,290

| Debt | Balance | Rate | Earns if paid down | Payment | Paid off |
|---|---|---|---|---|---|
| Loan A | $20,000 | 7.00%, fixed | 7.23% a year | $396 | Dec 2031 |

Then the comparison. You pick the debt, the amount, what you'd invest in
(your book or SPY) and the tax on what it earns:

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

> Investing matches paying down at a mean return of 7.0% a year on average,
> and at 10.7% for your net worth to grow as fast. The book's replayed mean
> is 12% ± 11%.
>
> Not counted: an employer match, tax on selling to pay, your future pay,
> and anything you own that isn't on this page.

- **Each voice gets its own row.** The four share one here because the
  example gives them all 16%.
- **It never says pay or invest.** Debts are listed by what paying them
  earns, highest first, which is a fact about their rates.
- **Cash's rate** is the page's own **Rate %**. The volatility and the mean
  are the page's too, and the claims are the newest snapshot's, cited by
  number.
- **Net worth covers every account,** whichever one is selected. On the
  example portfolio there's none, since that book isn't yours.
- **Debts at or above what you own:** the leverage and the 10.7% have no
  meaning then. The card says so and shows the rest.

## 5. What it doesn't touch

**Debts enter** the card, its command, and the export. **They enter nothing
else:**
- on Portfolio: Equity, weights, VaR, β, the replay, As held, Growth, Kelly
  and the regressions;
- What-if and the Hedge Lab;
- the desk: its snapshots, claims, proposals and scores.

All of those are about the invested book. A loan payment taken from your
brokerage account is a withdrawal, which As held already leaves out.

**A margin loan is counted once.** It depends on what your broker's file
says:

| The file | Portfolio's Equity today | The card |
|---|---|---|
| Shows negative cash (IBKR, the generic layout) | already less the loan | shows the loan, doesn't subtract it again |
| Leaves it out (Fidelity), and the imported history matches the file's cash to the cent | too high by the loan | takes the loan from the history, subtracts it once |
| Leaves it out, with no such history | too high, and nothing shows it | you type it as a margin loan; it's set aside once a file or the history shows it |

The history's rule is the mirror of `cash_lines` in `models/ledger.py`: per
account, how far settled cash and margin sit below zero. You type only the
loan's rate, which no file gives.

**Found on the way, not fixed here:** in the last two rows, Portfolio's own
Equity is too high, so its weights and volatility are too low. The desk
gets it right when the history matches. That needs its own change.
