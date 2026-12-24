# Godel's WEI, GLCO and FX (World): countries, commodities and currencies on one board — the design

**Status: approved 2026-12-23 (D177), all as recommended** (section 13).
**The board is built (D179);** section 16 says what differs. FX waits for
the maintainer's go and for section 8.6's calls. World is item 7 of
[godel-priority-3-plan.md](godel-priority-3-plan.md) (D137), in its market
tranche. It's planned as two pull requests (section 12), each on the
maintainer's go (**do not build ahead**, AGENTS.md hard rule 5).

**What World is, from D137** (its decisions 3, 4 and 5, not reopened here):
- **One board** on US-listed ETFs as stand-ins for the indices and the
  futures, priced in dollars, end of day, from S3's stored sessions, and
  labelled as stand-ins.
- **FX** from Massive's free Currencies plan, end of day, once the key is
  confirmed to cover it: a cross matrix through USD, with a converter.
  FRED's H.10 rates are the fallback.
- **History** is S3's: every session kept, and two years backfilled on
  request.

Contents:
1. In short
2. What Godel shows, and what's kept
3. The funds
4. What a stand-in gets wrong
5. The columns
6. Missing history, and fetching
7. The page
8. FX
9. What's stored
10. The guide, the empty states and a read command
11. The tests
12. The split
13. The answers (approved)
14. What stays out
15. Fit with the hard rules
16. As built: the board

## 1. In short

- **51 funds,** one per country or commodity, from the 77 checked: 37 for
  countries and regions, 14 for commodities. Section 3 gives the rule and
  the reason for each choice between near-duplicates.
- **Six numbers a row:** last, day, week, month, year to date, and where
  the price sits in its 52-week range.
- **Changes count distributions.** Taiwan's fund paid 8 to 9% of its price
  on one day this month. On price alone the board would call that a fall.
- **The page says what a stand-in gets wrong,** from section 4's math:
  - it's a dollar return, so it holds the currency's move too;
  - Tokyo closes 14½ hours before New York, so a day's change here and
    the Nikkei's share only about 40% of the same hours;
  - a futures fund loses what its curve charges: 21% in a year at 2% a
    month, with the spot price flat.
- **It works before the backfill.** The changes need only four past
  sessions, so World's own **Fetch** gets them: about 17 requests, 3½
  minutes, today. The 52-week column waits for the year.
- **FX is 13 currencies,** always crossed through USD, so every cell
  agrees with every other. It adds a second view of the countries: the
  same returns in their own currency.
- **No schema step.** The board reads S3's tables and the dividends
  table. FX closes go in the outside-series store.
- **Two pull requests:** the board, then FX once three calls confirm the
  key covers it (section 8.6).

## 2. What Godel shows, and what's kept

Read 2026-12-23 in Godel's public docs (`godelterminal.com/docs`).

**WEI, World Equity Index:** 23 indices in three groups (Americas, EMEA,
Asia/Pacific), with ticker, name, last, change, change %, year to date %
and the quote's delay. A click opens the chart.

**GLCO, Global Commodities:** the same columns, on futures, in five groups:
Energy (crude, natural gas), Metals (gold, silver, platinum, copper,
palladium), Meat (live cattle, feeder cattle, lean hogs), Grain (soybean,
corn) and Softs (coffee, cotton, cocoa, sugar).

**FX:** a converter over a 14 × 14 matrix (USD EUR JPY GBP CHF CAD AUD NZD
HKD NOK SEK CNY RUB INR). Each cell is one unit of the column's currency in
the row's, shaded by the day's change. A rate is the direct pair, else the
inverse, else a cross through USD.

| Godel's | Here |
|---|---|
| Indices and futures | **Changed:** funds that stand in for them (D137) |
| Grouping by region and commodity | **Kept,** with a Regions group, and Africa and the Middle East apart from Europe |
| Last, change %, YTD % | **Kept.** Last is the fund's share price, not an index level |
| Change in dollars | **Moved to the hover:** a dollar change in a fund's share price says nothing about its index |
| Delay | **Dropped:** every row is the same close, named in the header |
| — | **Added:** week, month, 52-week position, distributions, local currency |
| Meat; coffee, cotton, cocoa | **Changed:** no fund in the checked list holds one of them alone. `DBA` holds a basket of farm commodities |
| The matrix and converter | **Kept,** less the ruble (section 8.1) |
| Direct pair, else inverse, else cross | **Changed:** always through USD (section 8.2) |
| Live prices | **Dropped:** the store is end of day |

## 3. The funds

**The candidates** are 77 US-listed ETFs, all in the stored session of
2026-12-03. Each fund's name, index, fee and status was checked on
2026-12-23 at its issuer, except where section 3.4 says otherwise. None of
the pages read had a notice of closing or merging.

**The rule:** a country or a commodity is on the board when
- Godel has it, **or**
- its fund averaged at least 1,000 trades a session over the two stored
  sessions.

One fund each. Trades matter because the board shows a close: in a fund
that hardly trades, the last price can be hours old while its market moved.
Two sessions are a small sample, so this chooses the list only. At run time
the page marks any row with fewer than 1,000 trades **that session** as
thin.

### 3.1 The board

| Group | Funds |
|---|---|
| Regions (4) | `ACWI` world · `EFA` developed, without the US and Canada · `EEM` emerging · `EZU` euro area |
| Americas (6) | `SPY` US · `EWC` Canada · `EWW` Mexico · `EWZ` Brazil · `ECH` Chile · `ARGT` Argentina |
| Europe (11) | `EWU` UK · `EWG` Germany · `EWQ` France · `EWI` Italy · `EWP` Spain · `EWL` Switzerland · `EWN` Netherlands · `EWD` Sweden · `EWK` Belgium · `EPOL` Poland · `TUR` Turkey |
| Asia-Pacific (13) | `EWJ` Japan · `MCHI` China · `EWH` Hong Kong · `EWT` Taiwan · `EWY` South Korea · `INDA` India · `EWA` Australia · `ENZL` New Zealand · `EWS` Singapore · `EWM` Malaysia · `EIDO` Indonesia · `THD` Thailand · `VNM` Vietnam |
| Africa and Middle East (3) | `EZA` South Africa · `KSA` Saudi Arabia · `UAE` |
| Commodities, broad (1) | `DBC` |
| Energy (3) | `USO` WTI crude · `BNO` Brent crude · `UNG` natural gas |
| Metals (5) | `GLD` gold · `SLV` silver · `PPLT` platinum · `PALL` palladium · `CPER` copper |
| Agriculture (5) | `DBA` basket · `CORN` · `WEAT` wheat · `SOYB` soybeans · `CANE` sugar |

**Five are in on Godel's list alone** and trade thinly: `EWK`, `ENZL`,
`CORN`, `SOYB` and `CANE`.

### 3.2 The choices between near-duplicates

- **The regions are all MSCI's: `ACWI`, `EFA`, `EEM`.** They fit together:
  the world is the US and Canada, plus `EFA`, plus `EEM`, with no country
  counted twice and none missed. The countries are nearly all MSCI's too.
  - **Vanguard's `VT`, `VEA` and `VWO` follow FTSE,** which counts South
    Korea as developed. Beside MSCI's country rows they'd put Korea in the
    wrong region.
  - **This year that's about six points.** `EEM` returned 5.45% to December
    22, and `VWO` −0.62% to December 23 (each issuer's NAV return for
    2026). `EWY`, South Korea, returned 43.76%.
  - **`IEMG`** is MSCI's too and far cheaper (0.09% against `EEM`'s
    0.72%), but it adds small companies, which `ACWI` and `EFA` don't
    have.
- **The euro area is `EZU`,** not Vanguard's Europe, `VGK`. Godel's row is
  the Euro STOXX 50, a euro index, and one currency makes the
  local-currency view possible. The UK, Switzerland and Sweden have rows.
- **`ILF` and `AAXJ` are out:** Latin America's 40 largest and Asia without
  Japan repeat the countries below them.
- **China is `MCHI`,** the whole market. `FXI` is 50 large companies, and
  `ASHR` mainland shares alone.
- **The US is `SPY` alone:** Movers and Heatmap cover it in full.
- **Gold is `GLD`,** by far the more traded. `IAU` holds the same metal
  for 0.25% a year against 0.40%, a difference of 0.15% a year.
- **Broad commodities are `DBC`:**
  - **`PDBC`** must pay out its commodity gains each December. Invesco
    lists two ex-dates this month, the 3rd and the 21st, and the price
    drops by each;
  - **`GSG`** follows the S&P GSCI, which is mostly energy.
- **Oil is `USO` and `BNO`:** WTI and Brent, not a duplicate.
- **Copper is `CPER`,** since Godel's row is copper. `DBB` mixes aluminum,
  zinc and copper, and just misses the trade rule.
- **The energy and precious-metals baskets, `DBE` and `DBP`, are out:** each
  part has its own row, and both trade thinly. So is `UGA`, gasoline.
- **Out on the trade rule:** Peru, Denmark, Norway, Finland, Austria,
  Ireland, Greece, the Philippines, Qatar and Israel.

### 3.3 What each row carries

A table in `data/world.py`: ticker, group, the row's name ("Japan"), the
index or the holding, the kind (equity, metal held, futures), the currency
for section 8.5, and Godel's row it stands in for. The page and the read
command both read it.

- **The indices aren't the headline ones.** `EWJ` follows MSCI Japan, not
  the Nikkei 225; `EWU` MSCI United Kingdom, not the FTSE 100. The detail
  card (section 7) names both.
- **Many are capped** ("25/50": no holding over 25%, and those over 5% no
  more than half together), so one giant company weighs less than in its
  market.
- **Two follow a wider idea than a country.** `ARGT` holds companies with
  economic exposure to Argentina, most of them listed in the US.
  `VNM`'s index is MarketVector's, not MSCI's.
- **The fees,** from 0.09% (`SPY`) to 2.6% (`SOYB`), are shown on the
  detail card with the date they were checked. (Corrected in the build: the
  design had 1.17%, before Teucrium's four were found.)

### 3.4 What couldn't be checked at the issuer

- **`EWY`'s index was due to change.** A prospectus supplement of
  2026-10-23 moves it from the MSCI Korea 25/50 to that index's "Daily 25
  Capped" version, on or about 2026-11-09. The fund's page doesn't name its
  index, and its fact sheet is from September, so the build checks it.
- **Teucrium's four** (`CORN`, `WEAT`, `SOYB`, `CANE`): their pages name
  what the funds hold, and no fee was found in the part read.
- **`PPLT` and `PALL`:** aberdeen's own pages didn't load, so the 0.60%
  fee is from their September 2026 10-Qs at the SEC.

## 4. What a stand-in gets wrong

The page's reading note carries each of these in a line, and the module's
docstring carries the math.

### 4.1 It's a dollar return

A share of a foreign company trades at P in its own currency, and that
currency is worth e dollars. In dollars it's worth V = P·e, so over any
interval

    V₁/V₀ = (P₁/P₀)·(e₁/e₀),   or   1 + r_usd = (1 + r_local)(1 + r_fx).

- **The dollar return is the sum plus a cross term:**
  r_usd = r_local + r_fx + r_local·r_fx. A market up 30% whose currency
  fell 10% is up 17% here, not 20%.
- **On a day the cross term is tiny** (2% and −1.5% make −0.03%). Over a
  year it isn't, so the local view divides and never subtracts.
- **It holds for a fund** with one currency, less the fee and what the fund
  misses of its index. For a region of many currencies there's no single
  r_fx.
- **It needs one interval.** Both returns must run between the same two
  moments (section 8.5).

### 4.2 Its day isn't its market's day

The fund closes at 16:00 in New York. Its market closed earlier: Tokyo at
15:30 local time, which is 01:30 in New York in winter, 14½ hours before;
London at 16:30, which is 11:30, 4½ hours before. After its market shuts,
the fund goes on trading on news, so its price is a guess at tomorrow's
open.

**How far a day differs.** Suppose news arrives evenly through the 24
hours, so the log price is a random walk with daily standard deviation σ,
and let g be the gap in hours. The fund's day and the market's day share
24 − g hours. So:

- **their correlation** is (24 − g)/24: **40% for Tokyo, 81% for London**;
- **their difference** is one g-hour stretch less another, so its standard
  deviation is σ·√(2g/24): **1.10σ for Tokyo, 0.61σ for London**. Tokyo's
  one-day gap is as large as a typical day.

**It doesn't grow with the horizon.** Over k sessions the shared hours
grow, but the two ends stay g hours each, while the move itself grows as
σ√k. So the difference as a share of the move is √(2g/24)/√k:

| | Day | Week (5) | Month (21) | Year (252) |
|---|---|---|---|---|
| Tokyo | 1.10 | 0.49 | 0.24 | 0.07 |
| London | 0.61 | 0.27 | 0.13 | 0.04 |

**What it means:** don't compare a day here with the Nikkei's day. A month
or a year compares well. News doesn't arrive evenly (more comes in trading
hours), so these are sizes, not estimates, and the page says "about".

### 4.3 Futures funds roll

`USO`, `BNO`, `UNG`, `CPER`, `DBC`, `DBA` and Teucrium's four hold futures,
not the thing. Say the spot price is S and a contract maturing in τ years
costs F = S·e^{cτ}. Here c is what the curve charges a year: positive in
contango (later months cost more), negative in backwardation.

- **As time passes with c steady,** ln F changes by Δln S − c·Δt: the
  contract slides down the curve to the spot price.
- **The fund** also earns interest i on its cash and pays its fee f:

      Δln V = Δln S − c·Δt + (i − f)·Δt.

- **Rolling itself loses nothing** but the trading cost: the fund sells one
  contract and buys the same dollars of the next. The loss is the slide,
  every day, which is why it doesn't show on the roll day.
- **The size:** contango of 2% a month with spot flat for a year gives
  1.02⁻¹² − 1 = **−21%**. Backwardation of 1% a month gives +13%.
- **So a quoted oil price up 10% for the year** can sit beside a fund that's
  flat. A front-month price series also jumps at each roll, and nobody
  earns the jump.
- **The interest shows too:** `DBC`'s NAV returned 31.34% in 2026 to
  November 30, against 28.16% for its index without interest: 2.5% more,
  after the fee.
- **Teucrium's four hold several months out,** so they move less than the
  front month.

**The metals held** (`GLD`, `SLV`, `PPLT`, `PALL`) don't roll. A share
stands for a little less metal each year, by the fee.

### 4.4 Fees

A fee of f a year leaves e^{−fT} of the value after T years. `EEM`'s 0.72%
is 0.003% a day and 0.7% a year. It never shows in a day, and over a year
it's 1.2% for `UNG` and 2.6% for `SOYB`.

### 4.5 Its close can be stale

A close is the last trade. In a thin fund that can be from hours before
16:00. The row says "thin" when the session had fewer than 1,000 trades,
with the count on hover.

## 5. The columns

Let t be the session shown, c its close, and p the session a column
compares with, its **anchor**.

| Column | The anchor p |
|---|---|
| Last | none: t's close, in dollars |
| Day | the session before t |
| Week | the last session on or before t less 7 days |
| Month | the last session on or before t less a month |
| YTD | the last session of the year before |
| 52-week | no anchor: every session after t less a year, up to t |

The anchors follow the Prices page's windows (D133), so "1M" means the same
on both.

### 5.1 A change counts distributions

A fund's price drops by its distribution on the ex-date, though its holder
lost nothing. With D_e the cash that went ex on day e, and s(a, b) S3's
split factor from a to b (D142), the change from p to t is

    r = (c_t + Σ D_e·s(e, t)) / (c_p·s(p, t)) − 1,   over p < e ≤ t.

- **The cash counts once and isn't reinvested.** Reinvesting adds about the
  yield times the growth since the ex-date: 0.8% for an 8% payment
  followed by a 10% rise, and near nothing for the usual 1 or 2%. Kept as
  cash, it needs no price but the anchor's.
- **Why the cash as paid, scaled by S3's splits:** Massive's own
  split-adjusted amount is on today's scale. An older session needs its
  own.
- **Why it matters:** `EWT` went ex $7.45 on 2026-12-15, 8 to 9% of its
  price. `EWT` and `EWY` pay once a year, in December, and `EWZ` and `EZA`
  yield 4 to 8%.
- **The hover** gives both, such as "+2.7%, of which +8.3% was paid out".
- **Until distributions are fetched,** the changes are price only, and the
  note says so.

Splits are real here too: `PPLT` split 10 for 1 and `PALL` 5 for 1 in May
2026, so their YTD needs s(p, t).

### 5.2 The 52-week position

On the same footing, each past close less the cash paid since:
x_s = c_s·s(s, t) − Σ D_e·s(e, t) over s < e ≤ t. Then

    position = (x_t − min x) / (max x − min x),

0% at the year's low and 100% at its high. It's of closes, not intraday
prices, as Description's range is (D141). The hover gives the high, the
low and their days.

**It needs the whole year.** A missing session may hold the high or the
low. If m of N sessions are missing and any is as likely as another to
hold it, the chance of having missed one of the two is about 2m/N. So the
column shows only when **at most 5** of the year's 251 or so sessions are
missing (about 4%), and says how many are.

### 5.3 What isn't computed

**No group average, and no index of our own.** Massive's terms (5(d)) bar
using its data to "create, calculate or publish an index". The regions are
funds with their own prices.

## 6. Missing history, and fetching

**The maintainer's store** holds two sessions today, December 2 and 3.

| Column | Now | After World's Fetch | After the backfill |
|---|---|---|---|
| Last, Day | shown, for December 3 | the latest session | any session |
| Week, Month, YTD | "—" | shown | any session with its anchor |
| 52-week | "—" | "—" | shown |

**A missing anchor shows "—",** never a nearer session's change under the
wrong name. Its hover names the session and the fix: "Needs the session of
2025-12-31: press Fetch".

### 6.1 World's Fetch

One chain through `StepChain`, as Movers' is:
1. the splits;
2. **every session after the last stored,** as Movers' "Fetch latest" does.
   Fetching only the newest would leave a hole that "Fetch latest" would
   never fill, since it starts after the last one stored;
3. the anchors still missing: week, month and YTD;
4. the 51 funds' distributions, in one request (section 9).

- **Today that's 17 requests, about 3½ minutes:** 13 sessions (December 4
  to 22), two anchors (November 20 and 2025-12-31), the splits and the
  distributions. The week's anchor, December 15, is among the 13.
- **After that, a day is three or four:** the splits, the session, the
  distributions, and the month's anchor until the stored sessions reach
  back a month.
- **It doesn't refresh the ticker list** or the SEC's share counts: World
  uses neither, and Movers does it when stale.

### 6.2 The two-year backfill

A card, **History**, says what's stored: "17 of the year's 251 sessions.
The 52-week column needs the rest." Its button, **Backfill two years**,
opens Movers and starts the backfill there, exactly as Ctrl+K's "Backfill
the market summary" does.

- **It's Movers' chain, not a second one:** one place shows the progress,
  and one Stop stops it.
- **It says the cost first:** 498 requests, about an hour and three
  quarters. It can be stopped and picked up later.
- **It runs newest first.** The month's sessions are in after about 4
  minutes, and the year's after about 52. World reads again whenever it's
  shown.
- **The card goes** when no more than 5 of the year's sessions are missing.

### 6.3 When a session arrives

Massive's free plan serves a session from 8:15 pm New York, and S3 asks for
it from then on. (It asked from 4:30 pm until this design found the
mismatch. The fix was a pull request of its own.) World's Fetch follows the
same rule, so before 8:15 pm its latest session is the one before.

## 7. The page

**World,** in the Markets area. Ctrl+K: `WEI`, `GLCO`, `FX` or its name.
WEI and GLCO open it on their view, and FX on its own once it's built.

```
World                                       Close of Tue 2026-12-22 · dollars
[ Indices | Commodities | FX ]                              (made-up numbers)
              Fund     Last     Day    Week   Month     YTD   52-week
Regions
  World       ACWI   120.10   +0.4%   +1.1%   +2.0%  +14.2%     97%
  ...
Asia-Pacific
  Japan       EWJ     80.25   −0.6%   +0.3%   +1.9%  +11.5%     88%
  Taiwan      EWT     84.10   +0.2%   +2.7%   +3.4%  +30.1%     92%
  New Zealand ENZL    45.02   +0.1%   −0.4%   +0.8%   −2.6%     41%   thin
```

- **The table** takes 9 of the grid's 12 columns, the side panel 3, as
  Movers does, so it fits 1280 px. Groups are heading rows, in section
  3.1's order. Clicking a column's heading sorts within the groups.
- **Color:** the change cells are tinted with D143's nine blue-to-red
  bins, with the sign always printed. Day uses D143's edges (±0.5, 1, 2
  and 3%). A random walk's spread grows with the square root of time, so a
  column over k sessions uses those edges times √k: for a month (21), ±2.3,
  4.6, 9.2 and 13.7%. So a deep blue means an equally unusual move in every
  column. The legend gives Day's edges, and each column's are on its
  heading's hover. `DataTable` gains a fill for a cell, which it lacks.
- **That's the heat strip.** Read down a column, or across a row.
- **No world map:**
  - it sizes a market by its land, so Hong Kong, Singapore and Taiwan
    vanish while Canada fills the top;
  - regions and commodities have no place on it;
  - it needs border data and new drawing code, to show 33 numbers the
    table already shows.
- **The side panel:**
  - **Session:** the latest, or any stored one;
  - **Fetch** and Stop;
  - **History** (section 6.2);
  - **This fund** (below);
  - the reading note (section 4, in lines).
- **A click on a row** fills **This fund**: its name and index, what it
  stands in for, what it gets wrong, its fee, the anchors' dates and
  closes, the distributions counted, and its stored closes as a line, on
  section 5.2's footing, with gaps left as gaps.
- **A double click opens Prices** on the fund, the nearest thing to Godel's
  chart. Prices reads daily bars, which are stored apart from S3's
  sessions, so the card says when none are stored and where to sync them.
  When G (Chart) is built, the row opens that.
  - **Not Description,** which Movers' rows open: it's built on a
    company's SEC filings, and a fund has none of those.

## 8. FX

### 8.1 The currencies

**The matrix has 13:** Godel's 14 less the ruble. H.10 has no ruble rate,
and sanctions split its market, so an outside quote may not be a rate
anyone can trade at.

**Fifteen more are kept for section 8.5 and the converter:** MXN BRL CLP
PLN TRY TWD KRW SGD IDR THB MYR VND ZAR SAR AED. So 27 pairs with USD.

### 8.2 Crossing through USD

Let u_X be the dollars one unit of X buys: `EURUSD` as quoted, and
1/`USDJPY` for the yen. One unit of A in B is

    rate(A→B) = u_A / u_B.

- **Every cell agrees with every other:** rate(A→B)·rate(B→C) = rate(A→C)
  exactly, and rate(B→A) is the inverse. Godel's direct pairs, each quoted
  on its own, needn't.
- **The change:** with g_X the change in u_X, a cell's is
  (1 + g_A)/(1 + g_B) − 1. USD's g is 0.
- **Massive's bars are built from bids alone.** If each pair's bid is a
  fraction h below its mid, then u is low by h for a pair quoted in
  dollars (`EURUSD`) and high by h for one that's inverted (`USDJPY`). The
  worst case crosses one of each, euro to yen, and is off by h_A + h_B:
  small in the majors, more in thinly traded currencies (not measured:
  quotes aren't on the free plan). In a change it cancels, unless the
  spread itself moved.

### 8.3 Rounding

- **Cells show five significant figures,** and every calculation uses the
  unrounded numbers. That's at most 0.005% off.
- **Fixed decimals don't work here.** At 157.24 yen to the dollar, a yen is
  0.0063597 dollars. Godel's four decimals show 0.0064, which is 0.6% off,
  more than most days' moves.
- **The converter** multiplies unrounded, and shows cents, or whole units
  for the yen, won, rupiah, dong and Chilean peso.

### 8.4 The date shown

- **Massive's FX day is a UTC day.** It ends at 19:00 New York in winter
  and 20:00 in summer, 3 or 4 hours after the stocks' close. The header
  says "FX to 2026-12-22, 19:00 New York".
- **Sunday's bar is dropped:** it's the first two hours or so of Monday's
  trading, and Monday's own change then runs from Friday.
- **A missing weekday** (2025-04-18 is one in Massive's own list) isn't
  filled. The change runs from the last stored day, and the hover says how
  many days it spans.
- **The matrix's changes** can be the day's, week's, month's or YTD's, on
  section 5's anchors. Currencies move less than stocks, so the day's
  color edges are ±0.1, 0.25, 0.5 and 1%, widened by √k as before.

### 8.5 The local-currency view

A switch on Indices, **Dollars | Local currency**. From section 4.1,

    r_local = (1 + r_usd) / (1 + g_X) − 1,

the fund's return measured in currency X.

- **Not for Day.** The FX day ends 3 or 4 hours after the fund's, so the
  two returns cover different hours. By section 4.2 that's half a typical
  currency day, or more. Day shows "—" in this view. By the week it's about
  a quarter of the currency's move, and it shrinks from there.
- **Which currency:** the one its holdings mostly trade in. So `MCHI`
  uses Hong Kong dollars, not yuan. `ACWI`, `EFA`, `EEM` and `ARGT` have no
  single one and show "—".
- **What it answers:** whether Japan rose, or the yen did.

### 8.6 The source, and the calls that would confirm it

Read 2026-12-23 in Massive's docs, help pages and terms. **Only call 4 has
been made** (below).

- **Currencies Basic is free:** end of day, two years, 5 calls a minute.
  It's a separate subscription from Stocks, on the same account. A key
  without it gets HTTP 403. So the free plan probably has to be added first
  (massive.com/pricing, Currencies).
- **The terms** (2026-11-03) allow personal, non-commercial use and
  storing. They bar sharing the data, training models on it, and making an
  index or a reference price from it. The matrix is for one person's
  screen, so it's fine. The data must be deleted within 30 days of the
  license ending.

**Four calls settle it,** each run once. The maintainer has allowed them
(D177). Call 4 is done, and calls 1 to 3 wait for the Currencies plan:

| | Call | What it settles |
|---|---|---|
| 1 | `GET /v3/reference/tickers?market=fx&active=true&limit=1000` | whether all 27 pairs exist, and which way round each is quoted (over 1,000 pairs, so a second page) |
| 2 | `GET /v2/aggs/ticker/C:USDJPY/range/1/day/2024-12-24/2026-12-22?sort=asc&limit=50000` | whether the key covers FX (403 if not), the two years, the Sunday bars, the missing weekdays |
| 3 | `GET /v2/aggs/grouped/locale/global/market/fx/2026-12-22` | whether one call brings every pair, whether its yen close equals call 2's, and whether the small currencies traded |
| 4 | `GET /stocks/v1/dividends?ticker.any_of=EWT,EWY,SPY&sort=ex_dividend_date.desc&limit=5000` | whether one call serves many funds, and whether `EWT`'s December 15 payment matches iShares' $7.451998 |

**Call 4, run 2026-12-23,** is on the Stocks plan the key already has, and
it's for the board, not FX:
- **One call serves many funds:** 139 rows for the three, in one page.
- **`EWT`'s December 15 payment matches** iShares' figure exactly, and no
  fund had two rows for one day.
- **The history isn't cut at two years.** `SPY`'s goes back to 2003. So the
  board asks from a start date (section 9), or 51 funds' whole histories
  could pass the 5,000 rows a page holds.

**If FX isn't covered, H.10:** the Federal Reserve's noon buying rates,
through FRED, which needs a FRED key. They're noon rates, published weekly
on Mondays for the week before. They have all 13 of the matrix's
currencies, but not CLP, PLN, TRY, IDR, VND, SAR or AED, so seven countries
would have no local view.

### 8.7 Fetching FX

Two ways in, and the page picks the one with fewer requests:
- **by day:** one grouped call brings every pair for one day;
- **by pair:** one call brings a pair's two years.

So the first fetch is 27 calls, under 6 minutes, and each day after is one.

## 9. What's stored

**No schema step.** The store stays at v23.

- **Prices:** S3's `market_days` and `splits`, as they are.
- **Distributions:** the `dividends` table (S2, v16), as the Dividends page
  keeps them. The request is new: `ticker.any_of` with all 51 funds, and
  ex-dates from two years back, saved fund by fund, so the Dividends page
  has them too. A fund with none is recorded as fetched, from that date.
- **FX closes:** the outside-series store (`ext_series`, `ext_values`), one
  series a pair, as Massive quotes it.
  - **It's 27 series of about 520 days,** 14,000 small rows.
  - **Regression, Ratio and Overlay list every stored level,** so they get
    the pairs for a label's worth of code. The series' note says its day
    ends at 00:00 UTC.
  - **A new `merge`:** today a fetch replaces a series whole, and
    Massive's two-year window moves, so replacing would lose the oldest
    days. The store's docstring left this "decided with that source".
    `merge` adds and updates, and deletes nothing.
  - **Closes only.** The highs and lows come from single bids, and one
    wide quote can set them. World uses neither.
- **Nothing of Massive's is published:** the store is local, as before.

## 10. The guide, the empty states and a read command

**The guide:** World's entry in `docs/guide/pages/markets.md` after
Heatmap, in the five parts, with its place in `guide.AREAS`; the page's row
under "Every US stock's day" and "Dividends" in `docs/guide/data.md`; the
page codes and the README's list. FX adds "Exchange rates" to `data.md`.

**The empty states,** quoted in the entry's "Shows nothing?":

| When | The page says |
|---|---|
| No session stored | "No sessions stored" / "Press Fetch on the right: the latest sessions and the ones the changes need, one request each. It needs a Massive key." |
| No key | "Fetching needs a Massive key: add [massive] key = "…" to settings.toml (free at massive.com) and restart. Stored sessions show without it." |
| An anchor missing | "—", with "Needs the session of `<date>`: press Fetch" on hover |
| The year incomplete | "—", with "`<n>` of the year's `<N>` sessions are stored: Backfill two years" on hover |
| Distributions not fetched, or fetched before this session | "Changes are price only since `<date>`: press Fetch for the funds' distributions." |
| A fund not in the session | the row stays, all "—": "No trade in this session. The fund may have closed or changed its ticker." |
| No FX stored | "No exchange rates stored" / "Press Fetch rates." |
| The key doesn't cover FX | "Massive refused: this key has no Currencies plan. Add the free one at massive.com, then try again." |

**A read command:** `python -m quant_hub.world` prints the board as the
page shows it, with `--view indices`, `commodities` or `fx`, and
`--session`. It reads the store and never fetches. It earns its place
because the morning routine asks what moved, and today it has no answer
from outside the US.

## 11. The tests

**The board:**
1. **The list:** no ticker twice, every group filled, every row complete,
   and 51 rows.
2. **Anchors,** on dates worked by hand: a week back landing on
   Thanksgiving, a month back on a weekend and from the 31st, a YTD in the
   first session of January, a year end on a Friday.
3. **The change:** by hand with no distribution, one, two, a split between,
   and a split and a distribution on the same day. A payment on the
   anchor's own day doesn't count; one on t does.
4. **Consistency:** a synthetic fund that pays out has the same change as
   one that keeps the cash, on the first day after, to rounding.
5. **The 52-week position:** 0 at the low, 1 at the high, no answer for a
   flat year, and none with 6 sessions missing.
6. **Strictness:** a missing anchor gives nothing and names the session,
   and no nearer one is used.
7. **The fetch plan:** section 6.1's 17 requests from a store holding only
   December 2 and 3; no hole left between the last stored and the newest;
   nothing asked for twice.
8. **Section 4's numbers,** by simulation on synthetic paths, as the
   exemplar's tests do: the correlation and spread at a gap g, and a rolled
   fund's −21%.
9. **The one-call distributions:** many funds in one reply split to their
   own rows, a second page, a fund with none.
10. **The page,** offscreen: every empty state above, the hover texts, the
    thin mark, no overflow at 1280 px, and the click and double click.
11. **The read command:** the same numbers as the page, on an empty store
    too.

**FX:**
12. **Crossing:** the matrix's triangle and inverse identities to 1e-12;
    a cell's change against the rates it came from.
13. **Quoting:** `EURUSD` and `USDJPY` both land the right way up.
14. **Days:** UTC bars to dates in January and in July; Sunday dropped;
    Monday from Friday; a missing weekday spanned and said.
15. **Rounding:** five figures from 0.00004 to 25,000, and the converter's
    whole units.
16. **The local view:** 30% and −10% come back from 17%; Day is "—".
17. **`merge`:** older days survive a newer window, a revised day updates,
    and `save` still replaces.

## 12. The split

- **Wa, the board:** the list and the math in `data/world.py`, the
  one-call distributions in the Massive client, `services/world.py`, the
  page with Indices and Commodities, the read command, the guide entry and
  tests 1 to 11. It needs nothing new from anyone.
- **Wb, FX:** `data/fx.py`, the two FX calls, `merge`, the FX view and
  converter, the local-currency switch, and tests 12 to 17. It waits for
  section 8.6's calls.

## 13. The answers (approved)

Approved 2026-12-23, all as recommended (D177).

1. **The funds.**
   - **Approved:** section 3's 51: what Godel shows, and any other
     country whose fund averaged 1,000 trades a session. Thin rows are
     marked.
   - **The alternative:** drop the five thin ones, for 46. Belgium, New
     Zealand, corn, soybeans and sugar would go, and `DBA` would stand for
     the last three.
2. **The regions.**
   - **Approved:** MSCI's `ACWI`, `EFA` and `EEM`, which add up with the
     country rows.
   - **The alternative:** Vanguard's `VT`, `VEA` and `VWO`: far cheaper to
     hold, but they file South Korea with the developed markets, six points
     of difference this year. The board shows them, it doesn't hold them,
     so the fee matters little.
3. **Distributions.**
   - **Approved:** changes count them, as cash (section 5.1).
   - **The alternative:** price only, as Godel shows it: simpler, and
     Taiwan reads 8 to 9% too low this month.
4. **Before the backfill.**
   - **Approved:** World's own Fetch gets the sessions its changes need
     (17 requests today), and a missing one shows "—".
   - **The alternative:** World fetches nothing and sends you to Movers.
     YTD would then wait about 50 minutes for the backfill to reach last
     December.
5. **The two-year backfill.**
   - **Approved:** a button that opens Movers and starts it there, with
     the cost beside it. The 52-week column waits until at most 5 of the
     year's sessions are missing.
   - **The alternative:** run it on World itself, a second copy of the
     same two-hour job.
6. **What a row opens.**
   - **Approved:** a click fills "This fund" beside the table; a double
     click opens Prices, and G once it's built.
   - **The alternative:** Description, as on Movers, which is nearly empty
     for a fund.
7. **A map or a heat strip.**
   - **Approved:** neither as a drawing: the change cells are tinted,
     with edges that widen by √k.
   - **The alternative:** a world map, which needs border data and new
     chart code, and can't show regions or commodities.
8. **The currencies.**
   - **Approved:** 13 in the matrix, without the ruble, and 15 more for
     the converter and the local-currency view, always crossed through USD.
   - **The alternative:** the 13 alone, and no local-currency view.
9. **FX storage.**
   - **Approved:** closes only, in the outside-series store with a
     `merge`, so there's no schema step and Regression, Ratio and Overlay
     get the pairs.
   - **The alternative:** a table of its own with highs and lows, schema
     v24.
10. **Confirming the key.**
    - **Approved:** the maintainer adds Massive's free Currencies plan
      to their account, and allows section 8.6's four calls with their key.
      Call 4 is for the board, so it can run before the plan is added
      (it has: section 8.6).
    - **The alternative:** H.10 through FRED: a free FRED key, noon rates,
      a week behind, and seven fewer currencies.
11. **A read command.**
    - **Approved:** `python -m quant_hub.world`, read only.
    - **The alternative:** the page only.
12. **The split.**
    - **Approved:** two pull requests, the board first. It doesn't wait
      for the key.
    - **The alternative:** one, after the four calls.

## 14. What stays out

- **The indices and futures themselves.** D137 chose stand-ins. Found while
  designing, for a later decision: Massive also lists a free **Futures**
  plan (CME, CBOT, NYMEX and COMEX, with settlement prices) and a free
  **Indices** plan with a limited list it doesn't spell out. The first
  could one day replace GLCO's funds, and end section 4.3's problem.
- **Live prices,** and Godel's index-futures board (WEIF).
- **Each market's closing hours, row by row:** they change (Tokyo's did in
  November 2024), and the note's two worked cases make the point.
- **Averages and indices of our own** (section 5.3).
- **Editing the list on the page.** Each row carries checked text, so a new
  fund is a small change to `data/world.py`. The Markets page's watchlist
  takes any ticker.
- **Spot metals from the FX plan** (`XAUUSD`, `XAGUSD`): the funds cover
  them.

## 15. Fit with the hard rules

1. **No orders:** World reads prices.
2. **Layering:** the list and the math in `data/`, the calls in
   `providers/`, `merge` in `storage/`, the services in `services/`, the
   page in `gui/`.
3. **The GUI thread:** every request is its own worker task through
   `StepChain`, and reading is a TaskRunner job.
4. **Quant modules:** sections 4, 5 and 8's math is in the docstrings, with
   tests against hand-worked cases and simulation.
5. **Do not build ahead:** Wa, then Wb, each on the maintainer's go.
6. **For anyone:** the funds are chosen by a rule about markets and
   trading, and nothing here is about one person's holdings.
7. **No new dependencies.**

## 16. As built: the board

Built as designed (D179), with these differences:
- **The facts section 3.4 left open:**
  - `EWY`'s new index is taken from the supplement, in effect about
    2026-11-09. The fund's own page still doesn't name one.
  - **Teucrium's four cost more than the design said any fund did.** Their
    10-Q for September 2026 gives annualized expense ratios, for the nine
    months, of 2.07% (`CORN`), 2.32% (`WEAT`), 2.60% (`SOYB`) and 2.03%
    (`CANE`). Sections 3.3 and 4.4 are corrected.
- **Fetch also takes the anchors of the session on screen,** not only the
  latest one's. Otherwise "Needs the session of `<date>`: press Fetch"
  would be false on an older session.
- **On an empty store it takes the latest session first and alone.** A
  fetch stopped after an anchor would otherwise leave an old session as
  the last stored, and the next fetch would start from there.
- **How far a fetch of distributions reaches** is the latest session
  complete when it ran, so the note knows which sessions it covers.
- **A distribution already ex without Massive's split-adjusted amount** is
  kept at its declared amount. Whether Massive leaves it out on the
  ex-date itself wasn't seen either way.
- **Lone sessions reached two other pages.** World stores sessions with
  none around them, such as last December 31, which nothing did before:
  - the Heatmap would have moved September's filed weights by the prices
    since December. It now uses only a session in the week up to the
    report date;
  - Holders' split check would have read weeks between two sessions as
    one night. It now cuts there.
- **A filled cell paints itself.** The theme styles every table cell, and
  a styled cell ignores its own background, so `DataTable` draws filled
  ones with a delegate. Selecting or hovering a row leaves their color.
- **The side panel** drops below the table on a window under about 1,700
  px, as Movers' does. So the empty message says "Press Fetch", without
  "on the right".
- **`EFA`'s row** is "Developed, ex US", so every column fits at 1280 px.
  Its card adds that the index leaves out Canada too.
