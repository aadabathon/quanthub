# Godel's G (Chart): one stored security as candles, with indicators — the design

**Status: for the maintainer's review, 2026-12-24.** Planning only: no
code changes. Chart is item 8 of
[godel-priority-3-plan.md](godel-priority-3-plan.md) (D137), the last of
its market tranche beside World's FX. D137 settled what it is: one stored
security's daily bars as candles, with volume, a log or % axis, range
presets, moving averages, Bollinger bands, RSI and MACD. This settles how.
The examples use MSFT, AAPL and SPY. **Five questions are in section 9.**

Contents:
1. In short
2. What Godel shows, and what's kept
3. Where it sits
4. The indicators
5. Prices: basis, splits, missing days, few bars
6. Drawing
7. The page
8. The code, the tests and the guide
9. The questions
10. What stays out

## 1. In short

- **A new page, "Chart"** (Ctrl+K: `G`, `GP`), which reads the store only.
- **It opens on** a year of traded prices with volume and the 50- and
  200-day averages. Bollinger bands, RSI and MACD are a click each.
- **Every indicator is computed on the whole stored history,** then cut to
  what's in view. So a 3-month view has its full 200-day average.
- **One slot a trading day.** Weekends take no room, and a missing day is
  an empty slot.
- **The wheel zooms and a drag pans,** and the price axis refits. It's the
  first chart here that the mouse moves.
- **The indicators describe.** Nothing is marked as a buy or a sell.

## 2. What Godel shows, and what's kept

Godel's G (`godelterminal.com/docs/commands/g`, read 2026-12-24) is a
TradingView chart in a window.

| Godel | Here |
|---|---|
| Candles from 1 minute to 1 day, and longer | **Daily** (D137), grouped into weeks and months when days get too narrow (section 6) |
| Eleven chart styles (bars, line, Renko, …) | **Candles only.** Overlay draws lines |
| TradingView's whole indicator library | **Four** (D137) |
| Presets from 1d to 5y; go to a date | **1M to All.** Drag to a date |
| `%`, `log` and `auto` on the axis | **Kept,** and % and log work together. The axis always fits |
| Scroll zooms, drag pans | **Kept** |
| Price, change and volume in the header, live | **Kept,** from the last stored bar |
| Drawing tools, alerts, snapshots, undo | **Left out** (section 10) |
| Colour-linked windows | **Left out.** Ctrl+K opens any page on a ticker |

## 3. Where it sits

| Page | Its question |
|---|---|
| Prices | What exactly was each day's bar? A table, with exports |
| Overlay | How did up to eight compare from one date? Lines of closes |
| Dashboard's explorer | What does the store hold? One close line at a glance, beside the watchlist and the sandbox |
| **Chart** | **What did one security's price do, bar by bar?** Open, high, low, close, volume and indicators |

None of the others shows a day's range, or an indicator. So nothing is
removed, and the links change:
- **Chart links to Prices, and Prices to Chart,** on the same series and
  basis.
- **World's double click opens Chart,** as D177 decided for when G exists.
- **Markets' button that opens the explorer opens Chart instead,** and so
  do Ctrl+K's "Chart MSFT · stored 1 day" commands.
- **The Dashboard's explorer stays** (question 5), with an "Open in Chart"
  button.
- **Description's shortcuts gain Chart,** when bars are stored.
- **For a name in Ctrl+K (D176),** Chart comes first among the pages that
  need daily bars. An outside series isn't offered it, having no open,
  high or low. `G` and `GP` typed alone open the page, by D176's rule that
  a code comes before a ticker.

## 4. The indicators

`C_t` is the close of stored bar `t`, counted from the first bar stored.
Each indicator counts bars, not days, and the first bars it can't cover
are blank, never estimated.

**Moving averages.** Up to three lines, each simple (SMA) or exponential
(EMA):

    SMA_t = (C_t + C_{t-1} + … + C_{t-n+1}) / n          from bar n
    EMA_t = α·C_t + (1 − α)·EMA_{t-1},  α = 2/(n+1)      from bar n
    EMA_n = SMA_n                                        the seed

- **Why α = 2/(n+1).** Unrolled, the EMA weights the close `k` bars back
  by `α(1−α)^k`, so its average age is `(1−α)/α` bars. An SMA's is
  `(n−1)/2`. Setting them equal gives `α = 2/(n+1)`: both lag a steady
  trend by the same `(n−1)/2` bars.
- **The seed fades.** After `k` more bars it still has weight `(1−α)^k`.
  That falls below 1% after 47 bars for n = 20, 116 for 50, and 461 for
  200. Two years is about 500 bars, so a 200-day EMA there still carries
  some seed. An SMA has none, which is why the defaults are SMAs.

**Bollinger bands** (n = 20, k = 2):

    middle = SMA_t
    σ_t    = sqrt( Σ (C_{t-i} − SMA_t)² / n ),  i = 0 … n−1
    bands  = SMA_t ± k·σ_t                               from bar 20

- **The population deviation, dividing by n.** The window is described,
  not used to estimate anything. Dividing by n − 1 widens the bands by
  `sqrt(20/19)`, 2.6%.
- **What it isn't:** a 95% band. Closes in a window aren't independent
  draws around its mean, so the page never quotes a probability.

**RSI** (n = 14, Wilder's):

    U_t = max(C_t − C_{t-1}, 0),   D_t = max(C_{t-1} − C_t, 0)
    G_t = G_{t-1} + (U_t − G_{t-1})/n,   L_t likewise from D
    RSI_t = 100·G_t / (G_t + L_t)                        from bar 15

- **The seed** is the plain mean of the first 14 gains, and of the first
  14 losses. It takes 15 closes, and falls below 1% after 63 more bars.
- **Wilder's α is 1/n, not 2/(n+1).** So a 14-day RSI remembers as long as
  a 27-day EMA does.
- **It's the usual formula** `100 − 100/(1 + G/L)` rewritten, which avoids
  dividing by zero when nothing fell. Fourteen unchanged closes from the
  start leave `0/0`, shown blank.
- **Dotted lines at 30 and 70,** with no words. Over SPY's last two years
  it was above 70 on 7% of days and below 30 on 2%.

**MACD** (12, 26, 9):

    MACD_t      = EMA12_t − EMA26_t                      from bar 26
    signal_t    = 9-bar EMA of MACD                      from bar 34
    histogram_t = MACD_t − signal_t                      from bar 34

- **It's in dollars.** On a price rising `b` a bar it settles at
  `b·(26 − 12)/2 = 7b`. So its size can't be compared between securities,
  or across years in which the price multiplied.

**What other software does differently,** so a mismatch isn't a mystery:

| | Here | Elsewhere |
|---|---|---|
| EMA's seed | the first n closes' mean | **TradingView:** the first close. **TA-Lib:** the mean, with the first close as an option |
| MACD's fast EMA | seeded on bars 1–12 | **TA-Lib:** seeded on bars 15–26, so both averages start together |
| Bollinger's σ | population | **TradingView:** the same. **pandas:** the sample's, unless told |
| RSI's smoothing | Wilder's | **TradingView and TA-Lib:** the same. A version on simple means differs from it by 4.5 points on SPY's median day, and by 30 at most |

Once the seeds fade the EMAs and MACD agree. On a two-year store that's
about the third month on, except for long EMAs.

## 5. Prices: basis, splits, missing days, few bars

**The basis (D38).** Chart opens on traded prices, since a candle's high
and low are levels to read. Adjusted is a click away. The indicators
always use the basis drawn, so each line sits on its own candles.

**A dividend** drops a traded price on its ex-date without a loss, and the
indicators count that drop. Adjusting scales every earlier bar by one
factor, open to close alike (checked on SPY's stored bars). Measured on
SPY, traded against adjusted:

| | Two years | Five years |
|---|---|---|
| 200-day average, today | 0.6% higher | 0.3% higher |
| RSI, largest difference | 1.8 points | 4.5 points |
| MACD, largest difference | $0.77 | $1.00, on a price of $739 |

That's small for SPY and larger for a high yield or a special dividend.
The page's reading note says so, and names Adjusted as the remedy.

**A split** changes nothing when the source has adjusted for it, as
Massive and IBKR do: scaling every price by one number scales the averages,
the bands and MACD, and leaves RSI as it was. **An unadjusted split** in
old IBKR history (D57) is marked with a dotted line and named in the
subtitle: "split-sized gap on Jun 21, 2000: averages across it mislead".
Nothing is rescaled, as on Prices.

**A missing day** is an empty slot, from the NYSE calendar. The readout
says "no stored bar". Indicators run on the stored bars and their lines
cross the gap, as Prices' change does. Before 1998, where the calendar
isn't modelled, only stored bars have slots.

**Few bars.** A line that can't start says why: "200-day average needs 200
bars; 84 stored". One that starts inside the view says from when. A bar
with only a close (a CSV) draws as a dash at it, and a series of nothing
else as a line, with the subtitle saying which.
