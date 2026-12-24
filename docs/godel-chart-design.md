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
