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
cash's rate until then.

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
