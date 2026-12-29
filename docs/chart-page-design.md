# The Chart page, redesigned: the look the rest of the app can follow

**Status: a design, 2026-12-28, its five questions answered the same day**
(section 11). All four parts are built: the layout, your marks, the shared
mouse and drawing (D200, D202, D204, D205). Every
price in the pictures is made up. The "after" pictures are a rough mock in
the app's real theme and fonts, not the build.

## 1. In short

- **The chart fills the page.** At 1920 × 1080 the price pane grows from 384
  to 690 px tall. One row of controls replaces a title, a card header and two
  rows.
- **A watchlist beside it.** The up and down arrows step through your names.
- **Your own marks on the candles:** your trades, your alert levels, results
  days and dividends.
- **Three drawing tools:** a level, a trend line and a ruler. A line keeps its
  place when a dividend or a split rescales the prices.
- **The same mouse on every chart over time:** zoom, pan and a shared
  crosshair on 22 more pages.
- **Four pull requests,** no new dependency, and nothing here says buy or
  sell.

## 2. What it looks like

**Today, at 1920 × 1080:**

![The Chart page today: a title, two rows of controls, and candles in the lower half](images/chart-page-before-1920.png)

**Proposed:**

![The mock: one toolbar, candles filling the page, marks and lines on them, and a watchlist](images/chart-page-after-1920.png)

**At 1280 × 900.** Today the volume is below the bottom of the window, and you
have to scroll to it:

![The Chart page today at 1280: the volume pane is cut off](images/chart-page-before-1280.png)

![The mock at 1280: everything fits, and the watchlist is folded away](images/chart-page-after-1280.png)

| | Today | Proposed |
|---|---|---|
| Price pane at 1920 × 1080 | 1,528 × 384 px | 1,334 × 690 px, beside the watchlist |
| Price pane at 1280 × 900 | 888 × 384 px, volume cut off | 938 × 522 px, volume shown |

**The layout as built** (D200), on made-up prices. Marks and drawing come with
their own parts:

![The real page at 1920: one toolbar, the candles, the last close's tag and the watchlist](images/chart-page-layout-1920.png)

![The real page at 1280: the windows are one menu, and the watchlist is folded](images/chart-page-layout-1280.png)

## 3. The layout

- **One toolbar:** the series, Traded or Adjusted, the window, Log and %, then
  **Indicators** and **Marks** as menus, the three tools, and the watchlist's
  switch. The averages' types and lengths move into the Indicators menu.
- **When it's narrow,** the eight window buttons become one menu. With them,
  the toolbar needs 1,190 px, and a 1280 px window has 1,024.
- **The page doesn't scroll,** so the wheel is always the chart's.
- **The last close** has a tag on the axis and a dotted line across, green or
  red by the day's change.
- **A little room on the right,** about 3% of the view, so the last candle
  isn't against the axis.
- **One line under the chart** keeps today's facts: source, basis, dates, "not
  live", and any gap, split or late average, worst first. It adds the next results
  day, marked as an estimate.
- **"Reading the chart"** moves to the guide, which F1 opens.

**The watchlist** is the one on Markets, with each name's last stored close and
day's change.
- **The arrows step through it.** Hold one down and only the last name is
  drawn, as with any newer choice today.
- **With no watchlist,** it lists the stored series instead.
- **It opens shown at 1600 px and wider,** and folded below. Your choice is
  kept.

## 4. Your marks

The chart reads what's already stored and fetches nothing. The Marks menu
turns each kind on or off.

| Mark | Drawn as | From |
|---|---|---|
| **Your trades** | A triangle under the low for a buy, over the high for a sell | Trades' activity: buys, sells, shorts and covers |
| **Your alerts** | A dashed line from the day you set it, with its level on the axis | Alerts being watched, closes and touches |
| **Results** | **E** along the bottom, on the session that reacted | The stored 8-K filings |
| **Dividends, splits** | **D** on the ex-date, **S** on the day | Stored dividends and splits |

- **Point at a mark** and the line above the chart says it: "bought 10 at
  741.20", "dividend $0.83".
- **Trades are one neutral color.** The shape says which way, so a trade can't
  be read as a signal.
- **On weekly and monthly candles,** marks on one candle become one, with a
  count.
- **A level out of view** shows as an arrow at the axis's edge. Lines and
  alerts never squeeze the candles.
- **Not drawn:** option trades and reinvested dividends. The line under the
  chart counts the option trades.

**As built** (D202), with made-up prices, trades and levels:

![The real page: triangles for trades, dashed alert levels with their tags, and E and D badges](images/chart-page-marks-1920.png)

![Pointing at a trade: the line above the chart says it, and a dash marks its price](images/chart-page-marks-pointing.png)

## 5. Keeping a line on its candles

Two things rewrite old prices, and a line has to follow both.

**The two scales.** Let $P_t$ be a session's traded close and $A_t$ its
adjusted one. Their ratio is the dividends paid since:

```math
f_t = \frac{A_t}{P_t} = \prod_{e > t} \left(1 - \frac{D_e}{P_{e-1}}\right),
```

over later ex-dates $e$. It's 1 today and steps down at each dividend going
back.

**The rule.** A line belongs to traded prices, $L(t)$. On adjusted candles,
draw $f_t L(t)$. Since $f_t > 0$,

```math
\text{low}_t \le L(t) \iff f_t \cdot \text{low}_t \le f_t \cdot L(t),
```

so it touches exactly the same candles on both scales. A flat level becomes
a small staircase:

![The same level on traded and adjusted candles, moved by f and left flat](images/chart-page-adjusted-line.png)

*Made-up prices with a 4.6% yield. The white line follows the rule. Left flat
(red), it would touch 95 days instead of the true 61.*

**How much it matters,** measured on SPY's stored bars, which yield about 1%:

| A level left flat is too high by | One year back | Two years | Five years |
|---|---|---|---|
| SPY | 1.1% | 2.3% | 6.9% |

- **Each step is small:** 0.3% for SPY's median dividend.
- **Trend lines too.** Joining the two moved ends with a straight line strays
  by up to 0.44% between ends a year apart. In 12 of 166 cases it changed the
  first day the price crossed the line.

**A split** divides every earlier price by $k$. So each end keeps the day it
sits on, its price and **that day's close when you drew it**, $C_0$. To draw
it, compare with the close stored now:

```math
L_{\text{now}} = L_0 \times \frac{C_{\text{now}}}{C_0}.
```

- **An example:** a level at 400 with that day's close at 410. After a 4-for-1
  split the stored close is 102.50, so the level is at 100.
- **No list of splits is needed.** The line moves when the candles do, even if
  the store catches up a day late.
- **A change under 0.5% is ignored,** as a provider's correction or another
  source's close. A 5% stock dividend, small for a split, is 4.8%.

**Log and plain axes.** A straight line on one is a curve on the other. Each
line remembers the axis it was drawn on. Between ends 20% apart in price the
two differ by at most 0.4%, and at double the price by 6%.

**Alerts** already have a rule (D184): the level moves with splits, by the
stored list, and not with dividends. The chart uses that same function, then
$f_t$ on adjusted candles.

**Trades** sit at the candle's low or high, so no rescaling can misplace them.
Pointing at one draws a dash at its own price, times the splits since and
$f_t$. A dash that would fall over 1% outside the day's range isn't drawn, and
the text says "outside the day's range: a split may be missing".

## 6. Drawing

- **Level:** click once. **Trend line:** click twice, and it runs on to the
  right.
- **Ruler:** drag from one candle to another for the change, in dollars, in
  percent and in sessions. It isn't kept.
- **Change one** by dragging an end, or the line itself. **Delete** removes the
  one selected, **Ctrl+Z** brings it back and **Esc** cancels.
- **Lines are kept by ticker,** whichever source draws the candles.
- **Right-click a level** for "New alert at 741…". It opens Alerts with the
  level filled in. You add the reason and set it there, as now.

**One new table,** at the store's next free schema number: the ticker, the
kind, each end's day, price and close, the axis, and when it was made and
deleted. Backups and exports pick it up as they do every table.

**As built** (D205), with made-up prices: a level, a trend line and the ruler.

![The real page: a white level with its grey tag, a trend line through two lows, and the ruler's box with its change](images/chart-page-drawing-1920.png)

The same lines on adjusted candles, two years by the week. Each step is a
dividend:

![The same level and trend line on adjusted candles, as small staircases](images/chart-page-drawing-adjusted.png)

- **Ctrl+Z takes back any change,** a move or a new line too, and not only a
  delete.
- **A split the bars aren't divided by** steps the line as well, so it stays on
  its candles on both sides. Section 5 covered only bars already divided.

## 7. The same mouse everywhere

`StackedTimeSeries` draws 28 charts on 22 pages, from Overlay and Ratio to the
labs. All of them only watch the mouse today.

- **Ctrl and the wheel** zoom about the pointer. The plain wheel
  still scrolls those pages, which are taller than the window.
- **A drag** pans once you've zoomed, and **a double click** goes back.
- **One crosshair and one zoom** across charts of the same dates on a page,
  such as Ratio's five.
- **Each step refits the height** to what's in view, as Chart does.
- **Not changed:** charts over price, strike or days to expiry, whose axis
  isn't time.

**As built** (D204), with made-up prices. One zoom and one crosshair move both
charts:

![Ratio zoomed to eight months: the prices and the ratio show the same dates, with one crosshair](images/shared-mouse-ratio.png)

- **Fixed scales stay.** A probability's 0 to 1 doesn't refit.
- **Also over time, and not changed:** the Dashboard's price chart and the
  forecast fans, which this section didn't count.

## 8. The speed

A step has to stay under 33 ms. D185 measured Chart's at 17 to 27. I timed the
mock on Windows' renderer, taking turns with today's chart so that load on the
machine hit both. The machine was busy, so read these against each other, not
against D185.

| A zoom step, every pane on, 1,528 px | Today | With marks and three lines |
|---|---|---|
| 2 years | 27 ms | 32 ms |
| 5 years | 31 ms | 37 ms |
| 20 years | 34 ms | 39 ms |

- **Marks add about 5 ms.** On D185's quieter machine that's about 22 to 32
  ms: inside the target, with little to spare at 20 years.
- **A crowded chart** (100 trades and 23 lines) added 20 ms at 5 years, and
  only 4 with the lines at 1 px. So lines thin to 1 px while it moves.

**The other charts need two fixes first.** Eight lines, as on Overlay:

| A zoom step, 1,500 px | 5 years | 20 years |
|---|---|---|
| As drawn today | 51 ms | 153 ms |
| Lines at 1 px while moving | 22 ms | 59 ms |
| And without pyqtgraph's date axis | 12 ms | 11 ms |

- **The lines** go back to full width when the mouse rests.
- **The date axis** costs more than eight lines at 20 years. Chart's own axis
  finds its dates once per series, so the others get one like it. The last row
  has no axis at all, so the real figure will be a little higher.

**As built** (D204), measured again by turns: the date axis was nearly all of
it, about 32 ms a chart at 20 years, so Ratio paid it five times over. A step on
that page went from about 87 to 18 ms at 20 years, with two charts in view.

**Drawing, as built** (D205), by turns with the version before, with RSI and MACD
on: a step took 14 to 18 ms before. Three lines add about 1 ms, and 23 lines 3
to 7. So lines go thin only on weekly and monthly candles, as the averages do.

## 9. What's shared, and what's Chart's

This is the part the rest of the app can follow.

| Where | What it gets | Who else can use it |
|---|---|---|
| `components.py` | `Toolbar`, which folds groups into menus when narrow; `SymbolList`, the watchlist | Overlay, Ratio, Prices, Regression |
| `pages/base.py` | `FillPage`, a page that fills the window and doesn't scroll | Any page that's mostly one chart |
| `theme.py` | The toolbar's height, and colors for marks, alerts and axis tags | Every chart |
| `charts.py` | The zoom and pan box, the shared time view, the light date axis, axis tags, event badges | Every chart over time |
| Chart only | Trades, alerts and drawings on candles: `gui/candles.py`, `data/chart_marks.py`, `data/drawings.py`, `storage/drawing_store.py` | |

- **`charts.py` is 2,546 lines.** The candle chart, about 700 of them, moves to
  `gui/candles.py` first, in a commit that only moves it.
- **Extensions keep working:** nothing they can import changes its name, and
  their charts over time gain the same mouse.
- **Colors:** alerts are the palette's yellow, 6.6:1 on the chart. The axis
  tags' text is 6.0:1 or better.
- **Moving other pages to the new layout isn't part of this.** Each would be
  its own small change once you've lived with Chart's.

**Decisions this reopens:**

| Decided | Now | Why |
|---|---|---|
| D183: no drawing tools, since lines need storing, editing and moving | Three tools | Section 5 settles the moving |
| D183: no earnings or dividend marks "for now" | Shown | The design called them a natural next step |
| D183: every other chart stays view-only | Zoom and pan | You asked for one feel everywhere |
| D183: no side panel, for the width | A watchlist that folds | The chart still gains 57% in area |
| D183: no alerts on the chart | Your own levels only | Alerts came after it (D184). Nothing is announced here |
| D56: cards you can move and resize | Chart leaves the card grid | One chart fills the page, and its saved card sizes are dropped |

**What stays as decided:** no signal, pattern or crossing is marked; daily bars
only; candles only; four indicators, described and not judged.

## 10. When something's missing, the guide and the tests

**When something's missing:**
- **Nothing stored, or a name that isn't:** today's messages, word for word,
  with the watchlist still there. A name with no bars is grey in it.
- **No trades imported, no filings or no dividends stored:** that row of the
  Marks menu says so and names the page that fetches it.
- **A trade on a day with no bar:** counted under the chart, not drawn.
- **Only adjusted prices stored:** lines sit on those, and the line under the
  chart says so.
- **A line whose days aren't stored:** it uses its other end's close. With
  neither, it isn't drawn, and the line under the chart says so.

**The guide:** Chart's entry rewritten with the reading note in it, a section
on lines and dividends, its rows in the data file, and one paragraph on the
shared mouse.

**The tests:**
- the touch rule on random prices and dividends: the same days on both scales;
- a split, a late refetch, and a corrected close, for each end of a line;
- a line drawn on a log axis passes the same candles on a plain one;
- alerts on the chart equal `alerts.level_on` on every day;
- trades before and after a split, two on one candle, and one on a missing day;
- real wheel, drag and key events for each tool, and the wheel over a page that
  scrolls;
- a held arrow draws only the last name;
- every page still fits 1280 px, and the toolbar folds.

**Left out:** intraday and live prices, more indicators, rectangles, Fibonacci
and text notes, alerts set by dragging, lines shared between tickers, and one
crosshair across pages side by side.

**Four pull requests,** each useful alone:
1. **The layout:** the toolbar, the page that fills, the watchlist and the last
   price's tag.
2. **Your marks.**
3. **The same mouse** on the other charts, with the two speed fixes.
4. **Drawing.**

## 11. The questions

All five were answered as recommended on 2026-12-28.

1. **Should the chart take over the page?**
   - **Recommended: yes,** as pictured, with the watchlist on the right.
   - **Or keep the title and cards,** and only merge the controls into one row.
     It matches the other pages, and gains much less height.
2. **What should the wheel do on the other pages?**
   - **Recommended: Ctrl and the wheel zooms.** Those pages scroll, and a plain
     wheel would catch on every chart on the way down.
   - **Or the plain wheel zooms everywhere,** the same as on Chart.
3. **How should a line look on adjusted candles?**
   - **Recommended: in small steps at each dividend,** so it touches the same
     candles as on traded ones.
   - **Or straight on whichever it was drawn on.** It looks cleaner there, but
     then it steps on the other.
4. **Which marks are on at first?**
   - **Recommended: all of them.** It's your own screen, and one menu turns
     them off.
   - **Or your trades start off,** so a screenshot you share doesn't show them
     by accident.
5. **Are three drawing tools enough?**
   - **Recommended: yes,** a level, a trend line and the ruler.
   - **Or add rectangles and Fibonacci levels.** Each needs its own editing and
     rescaling, so it would be a fifth pull request.

## 12. Not verified

- **How it feels.** The pictures are still. Nobody has zoomed, dragged or drawn
  on the mock with a real mouse.
- **The speed on a quiet machine or a high-density screen.** Section 8's D185
  comparison is scaled, not measured.
- **Dividends beyond SPY,** and a real split: the split rule is worked out on
  paper only.
- **How quickly the arrows step.** D185 read the longest series in 0.13 s; I
  haven't timed a step from the list.
