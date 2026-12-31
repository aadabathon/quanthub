# The quick look: one page on a stock before you forecast it

**Status: built 2026-12-30 (D207),** with the four questions in section 9
answered as recommended. [D207](../DECISIONS.md#d207--the-quick-look-one-page-on-a-stock-before-you-forecast-it-2026-12-30)
says what building it changed. It's the second piece after [the idea
record](idea-record-design.md) (D197). The AAPL page is made up. The
measurements are real, and each says what it was measured on.

## 1. In short

- **The job:** an idea about a stock gets one short page of facts before
  anyone forecasts it. Problems that should stop you come first.
- **A command,** `python -m quant_hub.look AAPL`. Every fact has its date and
  source. It never says whether the idea is good.
- **Five blocks:** what's on file with the SEC, the no-edge range, how much of
  the stock's movement is its own, what's dated ahead, and short interest.
- **Every idea still gets a forecast,** even one you drop. A record of only
  the survivors would flatter whoever chose them.
- **Mostly assembly.** The new math is one number, the own share, and its
  range.

## 2. What it prints

    > python -m quant_hub.look AAPL --own-share 0.6

    AAPL  $237.16 at the close of Tue Dec 29, 2026   (Massive, 252 sessions)

    On file, last 12 months (SEC, index of Dec 29)
      Stop and read   none: bankruptcy, withdrawn statements, delisting
                      notice, merger papers
      Also filed      none: late report, new auditor, debt called early
      Diluted shares  -2.1% in a year (10-K, Oct 30)
      Cash            operations bring cash in

    No edge, 63 sessions, over the market
       5%      25%     50%     75%     95%
     -18.5%   -8.4%   -0.7%   +7.7%  +20.9%      beta 1.20, give or take 0.17

    Its own moves: about 12% in 63 sessions
      57% of all its movement, likely 45 to 68%
      Your limit of 60%: too close to say
      Its five biggest days made 27% of its own movement: Jan 30, Apr 9, ...

    Dated, next 120 days
      about Jan 28    results: an estimate from last year's date
                      options price ±4.1% for the reaction, one standard
                      deviation, from Monday's chain
      Feb 23          annual meeting (proxy)
      Not covered: court, regulatory, drug and contract dates

    Short: 0.8% of shares, 2.1 days of trading to buy back, as of Dec 15

    After you forecast: python -m quant_hub.filing_compare AAPL
                        python -m quant_hub.news AAPL

The order never changes, and there's no total score.

## 3. What's on file

This is the block that can end an idea in a minute. It reads the filing index
and the company's own statements:

| Line | From | How common |
|---|---|---|
| **Stop and read:** bankruptcy | 8-K item 1.03 | 1% |
| **Stop and read:** past statements can't be relied on | 8-K item 4.02 | 1% |
| **Stop and read:** delisting notice | 8-K item 3.01 | 14% |
| **Stop and read:** merger or tender papers | DEFM14A, PREM14A, DEFM14C, PREM14C, SC TO-T, SC 14D9 | 4% |
| Late report | NT 10-K, NT 10-Q | 11% |
| New auditor | 8-K item 4.01 | 6% |
| Debt called early | 8-K item 2.04 | 2% |
| Diluted shares, against a year before | The newest report's own two columns, so a split can't fake it | 9% grew over a fifth in about 9 months |
| Months of cash, if operations use it up | Cash and short-term investments over 12 months of operating cash flow | 22% had under a year |

- **How common** is from 300 companies drawn at random from those with a
  ticker, over the last 12 months. Any "stop and read" line showed up for
  17%. The last two rows are from all companies with the figures (1,555 and
  3,584). They count splits as growth and cash alone, so the real shares are
  lower.
- **"Stop and read" means read that filing.** A delisting notice can be a
  company moving exchanges by choice, and merger papers may be the buyer's.
- **A bid is news before it's a merger paper.** Its first filing is usually an
  8-K item 1.01, but 63% of companies filed one of those, so it can't be a
  warning. The prices can catch it instead: one day made most of the year's
  own movement, or the last 63 days are under half as volatile as the year.
  The page then names the day and says to find out what happened, because after
  a bid the no-edge range would be far too wide.
- **For a bank or an insurer** the cash line is left out, since their
  operating cash flow means something else.

## 4. Its own share

A stock moves partly because the market does. The idea record scores what's
left after beta, so two things matter: how big those own moves are, and how
much of the stock's movement they make up. The first is already in the
record's yardstick. The second is new:

```math
w = 1 - \rho^2 = \frac{n-2}{t_\beta^2 + n - 2},
\qquad t_\beta = \beta / \mathrm{se}(\beta),
```

with $\rho$ the correlation of the stock's daily returns with SPY's over the
last $n = 252$ sessions. The second form uses the beta and error the record
already prints, so on the same closes the two can't disagree.

**One year pins it down only loosely.** With $u_t$ and $v_t$ the market's and
the stock's returns, each less its average and over its standard deviation, one
day moves $\rho$ by about $\psi_t / n$. Busy days come in runs, so the error
adds four days' neighbours, as [Newey and West
(1987)](https://doi.org/10.2307/1913610) do:

```math
\psi_t = u_t v_t - \tfrac{\rho}{2}(u_t^2 + v_t^2), \qquad
\mathrm{se}(\rho) = \frac{1}{n}\sqrt{\sum_t \psi_t^2
  + 2\sum_{k=1}^{4}\Bigl(1-\tfrac{k}{5}\Bigr)\sum_t \psi_t\psi_{t-k}}.
```

The range is $\operatorname{artanh}\rho \pm 1.96\,\mathrm{se}(\rho)/(1-\rho^2)$,
turned back into $\rho$ and then into $w$. If it crosses $\rho = 0$, the top
of the range is 100%. In three made-up worlds (fat-tailed days, busy spells,
quarterly results), it held the year's true share 90 to 98% of the time.

**So a limit gets three answers.** Near one half, where the range is widest, at
±10 to ±16 points:

| The true share is | Bare number, wrong side | Above / too close / below |
|---|---|---|
| 5 points under the limit | 12 to 27% | 0 to 1 / 83 to 86 / 14 to 17% |
| 5 points over | 14 to 34% | 8 to 16 / 84 to 91 / 0 to 2% |
| 15 points over | 0 to 6% | 44 to 84 / 16 to 56 / 0% |

Near the line it nearly always says "too close". Treat that as not ruled out.

**It seldom rules a stock out.** On the ten stocks with a year of closes here,
the middle one's share was 94% and the lowest was above one half. [Roll
(1988)](https://doi.org/10.1111/j.1540-6261.1988.tb04591.x) found the market
and industry explained about a fifth of large stocks' daily moves.

**The five biggest days** say whether a few days made the year: 14% with
bell-shaped days, about 44% with quarterly results among them.

## 5. What it holds back until you've forecast

Price targets, consensus, valuation, news, changes in the filings, insiders and
the other author's forecast aren't on the page.

- **A number seen first pulls yours toward it** ([Tversky and Kahneman,
  1974](https://doi.org/10.1126/science.185.4157.1124)). The no-edge range
  does too, and that's wanted: it's what the record scores you against.
- **More facts raise confidence more than accuracy.** Eight horse-race
  handicappers did no better on average with 40 facts than with the five each
  chose, though two of them did, and their confidence rose ([Slovic,
  1973](https://hdl.handle.net/1794/23607)). It's one small study.
- **The cost:** a forecast made without valuation or news may simply be worse.
  What you get is two forecasts made from the same page, so the record
  compares judgment, not reading.
- **It takes a ticker and nothing else about the idea.** It never opens the
  idea record, so it can't show a direction, a reason or a hidden forecast.

## 6. When a fact is missing

Every line is a value or a reason, never blank or zero:

- "No short interest stored: add `--fetch`", or "fetched, and there is none".
- "No filing index: `--fetch` needs `[sec] identity` in settings.toml."
- "No option chain stored for AAPL."
- "No results 8-K a year back to estimate from." Funds and most foreign
  companies always read this.
- "120 of the 252 sessions it needs, so no range and no own share until about
  July 12, 2027." The rest still prints.
- "40 of 252 days had no change in price: the own share may read too high."
  Thinly traded closes lag the market.

## 7. The command

    python -m quant_hub.look AAPL [--fetch] [--own-share 0.6] [--json]

- **By default it only reads the store.** `--fetch` first gets the closes of
  the stock and SPY, the filing index and statements, and short interest. On
  the free Massive plan that's about a minute and a half. If part of it
  fails, the page still prints what's stored, says so, and exits with 1.
- **`--json`** gives an agent each fact with its value, date, source and
  status, or the reason it's missing. To make both forecasts from the same
  page, the agent saves it.
- **It keeps nothing of its own:** no table, no schema change, and no record of
  the limit you passed.

**Where the code goes:** `models/quick_look.py` (section 4, derived in its
docstring), `data/quick_look.py` (what a fact is, and section 3's rules),
`services/quick_look.py` (asks each service, one block at a time) and
`look.py`.

**What has to change around it:**
- **Stored closes.** Nothing reads them today by the idea record's rules
  (its price source, finished sessions only) without asking the network. The
  look needs that read, and the record's step that lines up the two series.
- **Your typed results date** is lost when no filing index is stored. The look
  reads it directly.
- **Merger papers** need their forms recognized.

**The build's tests** include: the share from the returns equals the one from
beta and its error; the range's coverage in the three worlds, and for a stock
with no link to the market; a failed source costs only its own lines; nothing
from an open idea is ever printed; and the page above, worked by hand.

## 8. What it leaves out

- **A verdict, a page in the app, and any order.**
- **Position size.** It depends on what you can lose, which belongs with the
  trade, not the forecast.
- **Dividends and splits ahead.** Quant Hub drops a dividend until its
  ex-date, and neither often decides an idea.
- **Who's on the other side, and which date would prove you wrong.** Nearly
  every company reports within about three months, so "something is dated"
  says little. Only you can name the date that matters.
- **The industry.** A chip stock's own share includes what every chip stock
  did.
- **The rest of the routine:** when to run it, your rules, and whose forecast
  goes first. That's the third piece.

**Not verified:**
- The three worlds are formulas, and the ten stocks were stored by choice, not
  drawn at random.
- The share describes the past year only. In simulations, a stock with a
  long-run 50% showed 26 to 77% in nine years of ten, as markets calmed and
  didn't.
- The results estimate lands within 7 days 96% of the time, but that comes
  from 12 large companies.
- The price check for a bid was tried only on made-up prices.
- Share classes such as BRK.B are spelled differently by each source, and
  nothing here was tried on one.

## 9. The questions

All four were answered as recommended on 2026-12-30.

1. **What shows before you forecast?** *Recommended:* the five blocks, with
   news and filing changes named for after. *Or:* everything Quant Hub has on
   the stock, in one long page.
2. **Which filings say "stop and read"?** *Recommended:* the four in section 3:
   bankruptcy, withdrawn statements, a delisting notice and merger papers.
   *Or:* late reports, new auditors and debt called early too, which would
   mark more companies.
3. **What does your limit go on?** *Recommended:* the own share, answered
   above, below or too close to say, with the size of its own moves printed
   beside it. The share is what you feel if you hold the stock without
   hedging. *Or:* the size of its own moves, which is what a forecast is
   scored on. They can disagree: a beta of 1.8 with a 12% usual move has a 38%
   share, and a beta of 0.5 with a 6% one has 63%.
4. **Where does position size go?** *Recommended:* on the trade ticket, not
   here. *Or:* a sixth block when you pass a loss you'd accept.
