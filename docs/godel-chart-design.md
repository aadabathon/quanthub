# Godel's G (Chart): one stored security as candles, with indicators — the design

**Status: approved 2026-12-24 (D183), all as recommended** (section 9),
**and built the same day (D185).** Section 11 has what was measured and
what differs. Chart is item 8 of
[godel-priority-3-plan.md](godel-priority-3-plan.md) (D137), the last of
its market tranche beside World's FX. D137 settled what it is: one stored
security's daily bars as candles, with volume, a log or % axis, range
presets, moving averages, Bollinger bands, RSI and MACD. This settles how.
The examples use MSFT, AAPL and SPY.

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

None of the others draws a day's range, or an indicator. So nothing is
removed, and the links change:
- **Chart links to Prices, and Prices to Chart,** on the same series and
  basis.
- **World's double click opens Chart,** as D177 decided for when G exists.
- **Markets' "Open in market explorer" becomes "Open in Chart".** Ctrl+K's
  "Chart MSFT · stored 1 day" commands open it too.
- **The Dashboard's explorer stays** (decision 5), with an "Open in Chart"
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
  dividing by zero when nothing fell. Fifteen equal closes at the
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

**The seeds stop mattering.** On SPY, our MACD and one on TradingView's
seed differ by $1.31 at bar 34, $0.18 at bar 60 and $0.02 at bar 90, where
MACD is typically about $5.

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

## 6. Drawing

**Across: a slot a session.** The axis counts NYSE sessions and labels
them with their dates. On a calendar axis, weekends would leave gaps and
take about three tenths of the width.

**The candle.** The body runs from open to close, the wick from low to
high. Green closed at or above its open, red below it, in the theme's own
two colours. The change in the readout is from the previous close, so a
green candle can have a negative change after a gap down.

**When days get too narrow.** A candle needs about 3 px to show its body.
Below that the chart draws a candle a week, then one a month (decision 3):
the first open, highest high, lowest low, last close and summed volume.
The subtitle says "weekly candles". The indicators stay daily.

| In view | Sessions | On about 900 px |
|---|---|---|
| 1 year | 252 | days |
| 2 years | 504 | weeks (days on a 1920 px screen) |
| 5 years | 1,260 | weeks |
| 20 years | 5,040 | months |

**The speed.** One item draws only the candles in view, in two batches,
green and red. Prototyped offscreen on made-up prices, 5,040 bars take 2 ms
that way, against 13 the way pyqtgraph's own example does it (record every
candle, then replay them all). With all four panes, a zoom step took 9 ms
at 504 bars, 11 at 1,260 and 24 at 5,040, still drawing volume a bar a day,
which will be grouped with its candles. The target is under 33 ms at 5,040.
The indicators for that many take 4 ms. The longest series stored today has
1,332 bars.

**The mouse** (decision 4):
- **The wheel** zooms about the pointer, from 10 sessions to everything
  stored. **A drag** pans. **A double click** goes back to the preset.
- **The price axis refits** on each step to everything drawn in view:
  candles, averages and bands, with 6% to spare. So a far-off average
  squeezes the candles, and turning it off gives the room back.

**The axis:**
- **Log** draws `ln(price)`, as Overlay and Ratio do, so equal
  percentage moves are equal heights.
- **%** only relabels: a price `P` reads `P/B − 1`. Nothing is redrawn, so
  it works with Log too. `B` is **the close before the first session in
  view**, so 1M reads the same change as on Prices. It moves with a zoom
  or a pan, and the subtitle gives its date and price. With nothing stored
  before the view, it's the first close. On traded prices the change
  leaves dividends out, and the subtitle says so.
- **Labels are round numbers** in the unit shown, on a log axis too.
  Overlay's log axis labels even steps of `ln(price)` instead.

**The panes,** one above another, with one date axis: prices, volume, RSI,
MACD. RSI runs 0 to 100. MACD has its two lines, its histogram and a zero
line. A pane that's off takes no room.

**The crosshair** snaps to a candle and crosses every pane. Its horizontal
line follows the pointer, with the level on the axis, for reading highs and
lows. Above the prices, one line reads the date, open, high, low, close,
change and volume. Each pane's title carries its own values. Off the chart,
they show the last bar.

## 7. The page

- **No side panel,** so the chart has the full width. Two rows of controls
  sit above it:
  - **Series, Prices** (Traded, Adjusted), **Window** (1M, 3M, 6M, YTD, 1Y,
    2Y, 5Y, All), **Log** and **%**;
  - **three averages** (Off, SMA or EMA, and a length from 2 to 400),
    **Bollinger 20, 2**, **RSI 14** and **MACD 12, 26, 9**.
- **The windows** follow Prices' rule (D133), counted back from the last
  stored bar.
- **At 1280 px** the sidebar takes 232, leaving the chart about 900. With
  every pane on it needs about 600 px of height, and the page scrolls if
  the window is shorter.
- **The header** has the last close, its change and its date, and "stored
  daily bars · not live".
- **The choices are saved,** as on the other pages.
- **When empty** it says Prices' "No stored history yet", word for word;
  "No chart yet" / "Pick a stored series above."; or "Couldn't draw the
  chart", with the reason. With one basis stored, the subtitle says
  "adjusted prices not stored, so traded".

## 8. The code, the tests and the guide

**The code.** No new dependency, table or fetch:
- `data/indicators.py`: the four indicators, on arrays, with section 4 in
  its docstring.
- `data/chart_bars.py`: the slots, the weekly and monthly candles, and the
  % base.
- `gui/charts.py`: the candle item, the two axes, and the chart that holds
  the panes.
- `gui/pages/chart.py`, its codes, and section 3's links.

**Threading.** One background job reads the whole series and computes the
indicators. Presets, zoom, Log and % then only redraw, on the GUI thread.
A result that a newer choice has replaced is dropped, as on Prices.

**The tests:**
- **By hand:** a short series worked out for each indicator, with each
  first value on its bar and blanks before it.
- **Against closed forms:** on a steady rise of `b` a bar, SMA and EMA both
  lag `(n−1)/2` bars, MACD is `7b`, σ is `b·sqrt((n²−1)/12)` and RSI is 100.
- **Scaling:** every price times ten scales all but RSI by ten.
- **Statistical:** on symmetric random changes, RSI averages 50 within its
  sampling error.
- **The chart and page:** weeks and months rebuilt from days, a missing day,
  a split-sized gap, one bar, closes only, the refit after a zoom, the %
  base against Prices' change, each empty state, the links, and 1280 px.

**The guide.** A "Chart" entry beside Prices, its rows in `data.md` and
`first-run.md`, and the changed links in the entries of section 3's pages.

**One pull request.** The indicators mean nothing without the chart, and
D137 has each command as one. Its commits go in reading order: the
indicators, the candles, the page, the links.

## 9. The answers (approved)

Approved 2026-12-24, all as recommended (D183).

1. **What does it open with?**
   - **Approved:** a year, traded, with volume and the 50- and 200-day
     simple averages. The rest is off until you turn it on, then remembered.
   - **The alternative:** other averages (20 and 50, say), or bare candles.
2. **How much can you adjust?**
   - **Approved:** the three averages' type and length. Bollinger, RSI
     and MACD keep their textbook numbers, so a reading means what it does
     elsewhere.
   - **The alternative:** every number editable.
3. **When days are too narrow to draw?**
   - **Approved:** weekly candles, then monthly, named in the subtitle.
   - **The alternative:** always days, as thin lines beyond a year or so.
4. **What does the wheel do over the chart?**
   - **Approved:** it zooms, as at Godel, and scrolls the page anywhere
     else.
   - **The alternative:** Ctrl and the wheel zooms, so scrolling never
     catches on the chart.
5. **Does the Dashboard keep its explorer?**
   - **Approved:** yes, as the glance that feeds the sandbox, with "Open
     in Chart". Markets and Ctrl+K go to Chart.
   - **The alternative:** replace it with a link, and give its room to the
     watchlist.

## 10. What stays out

- **Signals and alerts.** No crossing, level or pattern is marked or
  announced. A rule that trades on one belongs in Research, with costs and
  a walk-forward test.
- **Drawing tools.** Lines would need storing, editing, and moving when a
  dividend rescales an adjusted series.
- **Intraday bars,** and so Godel's `GIP` alias. They need a timezone policy
  first (the roadmap's "Later").
- **Other chart styles, a second security, and a hundred more indicators.**
  Overlay compares, and Ratio divides.
- **Earnings and dividend marks** on the candles. Events and Dividends hold
  them, and they're a natural next step if you miss them.
- **Volume by price, or VWAP.** Both need intraday trades to be right.

## 11. As built (D185)

Built as approved. What the design left to check, on the finished page:

| | At 1280 px | At 1920 px |
|---|---|---|
| Width for the candles | 888 px | 1,528 px |
| Two years are drawn as | weeks | days |
| A zoom step at 2 years, 501 sessions | 17 ms | 23 ms |
| at 5 years, 1,254 | 18 ms | 24 ms |
| at 20 years, 5,040 | 21 ms | 27 ms |

These are medians with every pane on, on Windows' own renderer with the
window kept off the screen. The slowest single step was 29 ms, against the
33 ms target. Reading the longest series and computing its indicators takes
0.13 s, in the background.

**What differs, or was settled while building:**
- **The lines thin to 1 px** once candles are weeks or months. Stroking
  1.5 px lines, not drawing candles, was the main cost: a 56 ms step.
- **What to know about the bars in view has its own line** above the chart:
  a late start, a missing day, a split, closes only. The subtitle had no
  room for it at 1280 px.
- **The readout stays under the pointer** through a zoom and a pan.
- **"stored daily bars, not live"** is in the card's subtitle, and the last
  close, its change and its date are in the header.
- **In Ctrl+K, a name's Chart row is its "Chart MSFT · stored 1 day"
  command,** so the page isn't listed twice. The Dashboard stays, last.
- **Prices, Return histogram and Chart share one copy** of the code that
  lists the stored series and falls back to the basis stored
  (`gui/pages/base.py`). The first two each had their own.
- **It isn't the first chart the mouse moves,** as section 1 says. The
  literature timeline pans and zooms too (D58).

**Not checked:** how the wheel and the drag feel under a real mouse or a
touchpad, and the speed on a high-density screen, which has more pixels to
fill. The tests send the window real wheel, drag and hover events.
