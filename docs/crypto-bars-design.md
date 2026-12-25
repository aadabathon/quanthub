# Crypto daily prices: the source, and the design

**Status: approved 2026-12-24 (D188), all as recommended** (section 9).
Nothing is built. The build waits for the maintainer's go, and for
Massive's free Currencies plan on their account. The examples use BTC-USD,
MSFT, AAPL and SPY.

## 1. In short

- **The source: Massive's free Currencies plan.** Its terms are the only
  ones read that plainly allow all four uses: storing the bars, showing
  them, computing from them, and having an AI agent read the results.
- **You'd add that plan to your Massive account first.** It's free, and
  separate from the Stocks plan. World's FX waits for the same step.
- **You get** two years of daily candles with volume. Regression, Ratio,
  Overlay, Prices and Chart can then use `BTC-USD` beside your stocks.
- **A crypto day ends 3 or 4 hours after the stocks' close.** Regression
  already corrects for that. The other pages say so.
- **The runner-up is Coin Metrics:** no key, and Bitcoin back to 2010, but
  one price a day and no volume, on a non-commercial license.

## 2. Whose terms allow keeping the data?

Each was read on its own site on 2026-12-24. This is a careful reading,
not legal advice.

| | Store on your computer | Show in the app | Regressions and ratios | An AI agent reads the results |
|---|---|---|---|---|
| **Massive,** Currencies Basic | **Yes** (Market Data Terms §1) | **Yes,** to you only (§5(c)) | **Yes** (§1) | **Yes,** on your behalf; no training (§5(c), §5(g)) |
| **Coin Metrics,** community data | **Yes,** non-commercial (CC BY-NC 4.0 §2(a)) | **Yes** | **Yes** | **Not mentioned** in that license |
| **Coinbase,** public candles | Not forbidden | **Yes,** to you only | **Yes,** but no valuations or benchmarks | **No** |
| **Kraken,** public candles | **Unclear** | **Unclear** | **Unclear** | **Unclear** |
| **CoinGecko** ([API terms](https://www.coingecko.com/en/api_terms), "Data Caching and Storage") | **No:** a stored copy must be refreshed daily | not pursued | | |

**Massive** ([Market Data Terms](https://massive.com/legal/market-data-terms-of-service),
[Individuals Terms](https://massive.com/legal/individuals-terms-of-service)):
- **§1** licenses you to "access, download, store and use" what your plan
  includes, for personal and non-business use. It names your own research
  and investing as personal use.
- **§5(c)** bars sharing the data. A tool that works only for you isn't
  sharing (Individuals §7). You keep your own results, if the prices can't
  be rebuilt from them.
- **§5(d)** bars making an index or a reference price from it.
- **§8, on exit:** delete the data within 30 days of the plan ending, and
  let backups expire within 90.
- **Attribution:** none asked for, beyond leaving its marks in place.

**Coin Metrics** (now Talos):
- **The license:** its [community data page](https://kb.talostrading.com/coinmetrics/packages/coin-metrics-community-data)
  offers the data under "the Creative Commons license" without saying
  which. Its [GitHub archive](https://github.com/coinmetrics/data) of the
  same data says CC BY-NC 4.0, but was last updated on 2026-05-24.
- **What CC BY-NC 4.0 means here:** the permission can't be withdrawn
  while you keep to it, you credit them if you share (§3(a)), and nothing
  has to be deleted on exit.
- **Two doubts:**
  - "Non-commercial" (§1(i)) turns on whether the use is mainly for
    money. The license doesn't say where trading your own account falls.
  - The [Master Terms](https://www.talos.com/legals/terms) bar any use
    with an AI system (§5.2(ix)). They bind customers who signed an order
    form, and never mention community data.

**Coinbase** ([Market Data Terms](https://www.coinbase.com/legal/market_data),
updated 2026-08-07, sections unnumbered): "Restrictions and
Responsibilities" bars any use tied to the "operation of artificial
intelligence technologies". It also bars valuing any asset with the data.
There's no deletion clause, and the license can be withdrawn.

**Kraken** ([Global Terms](https://www.kraken.com/legal/global-terms),
updated 2026-12-02): §8 allows use for your own benefit. §9 bars
extracting data, and third-party apps, without written consent. Its older
[developer page](https://docs-legacy.kraken.com/api/docs/guides/global-intro/)
asks for permission only for commercial use. The two don't agree.

## 3. What each really gives for free

| | History | Coins | A day's data | The day ends | Limit | Key |
|---|---|---|---|---|---|---|
| **Massive** | 2 years | all it lists | open, high, low, close, volume | midnight UTC, by its docs | 5 a minute | yes, plus the free plan |
| **Coin Metrics** `PriceUSD` | from 2010-07-18 (BTC), 2015-08-08 (ETH) | 993 with a price this week | **one price** | midnight UTC | 10 per 6 seconds | no |
| **Coin Metrics** 16:00 New York rate | **the last 7 days only** | | one price | 16:00 New York | same | no |
| **Coinbase** | not checked | its own pairs | candles, volume | not checked | 10 a second | no |
| **Kraken** | the last 720 days | its own pairs | candles, volume | not checked | not checked | no |

- **The Coin Metrics rows were tested** with eleven small public requests.
- **An earlier sketch counted on its 16:00 New York rate,** which would
  match the stocks' close exactly. But the free history is seven days even
  at daily frequency, so it can't be the source.
- **The other rows are from each source's documentation.** Massive needs
  the plan first (question 4). Coinbase's terms count using the data as
  agreeing to them, so it wasn't called. Nor was Kraken.

## 4. What you get, page by page

| Page | Today, given crypto bars | What it needs |
|---|---|---|
| **Regression** | Makes no correction: it doesn't know when the day ends | The closing time (section 5) |
| **Ratio** | Works for a coin and a stock | The two closes named on the data line; a 365-day year for two coins |
| **Overlay** | Shows volatility 17% too low | A 365-day year |
| **Prices** | Marks each weekend bar "stored on a closed day", and doesn't flag a missing Saturday | Every calendar day expected |
| **Chart** | Leaves no slot for a missing Saturday | The same, with weeks of 7 days and months of 30 |

- **The year.** Where the dates in use include weekends, a year is 365
  days; otherwise 252. BTC-USD against SPY uses only the days both have,
  so it stays at 252. Returns and the Dashboard list every stored series,
  so they follow the same rule.
- **Chart** draws candles, with volume in coins, not dollars. Its 200-day
  average covers 200 calendar days, about 29 weeks, against a stock's 40.
- **If a source gives one price a day,** Chart already draws a line, as it
  does for a CSV of closes, and leaves volume out.
- **Prices are as traded.** Crypto pays no dividends, so there's no
  adjusted series, and pages fall back to traded (D85).

## 5. Lining up with the stocks' close

Massive's documentation puts the end of a crypto day at midnight UTC.
That's 19:00 in New York in winter and 20:00 in summer.

- **The date:** the bar that ends on the evening of December 23 in New
  York is stored as December 23, beside that day's stock close.
- **Regression** pairs each crypto day with that day's stock return and
  the next one's, because news after 16:00 reaches the stock a day later.
  β is the sum of the two (`models/regression.py`).
- **One fix is needed first.** Today's table of closing times can't say
  "midnight at the end of the day". Entered as 00:00 UTC, it reads as 21
  hours *before* the stocks' close, and the rule picks the wrong
  neighbour. So `Close` gets a day offset.
- **Measured** on made-up prices with a true β of 1.20 (two years, 200
  runs, error about 0.02): 1.09 with no correction, 1.09 with the wrong
  neighbour and 1.22 with the right one.
- **The cost:** β's error is about a third larger than an uncorrected
  fit's. Weekly returns shrink the problem about five times.
- **Ratio isn't corrected.** Its two prices are 3 or 4 hours apart. For a
  coin that moves 2.8% a day, that's about 1% of noise in each day's
  ratio, and it doesn't build up.
- **What the pages say,** on the data line: "BTC-USD's day ends at
  midnight UTC, 3 or 4 hours after the stocks' close."

## 6. Fetching and storing

- **Its own source name, `massive-crypto`.** The Currencies plan can end
  while the Stocks plan goes on (§8), so these bars must be removable
  alone. The same tables hold them: no schema change.
- **Pairs are written `BTC-USD`.** `BTC` and `ETH` alone are the tickers
  of two US funds.
- **"Sync crypto…"** is in Ctrl+K and on the Data page's Price history
  card. It asks for pairs, filled in with those stored, or `BTC-USD` the
  first time. There's no new setting.
- **The cost:** one request a pair, for two years or for the days since
  the last sync. It uses the existing key and shares its 5 a minute.
- **"Remove crypto bars…"** sits beside it, for when the plan ends. It
  names what it will delete and asks first.
- **It isn't offered under "Prices from".** Those lists price your
  holdings, and valuing crypto holdings is left out (section 8).
- **A small fix to offline reading:** a gap that holds only a weekend
  counts as no gap today. For crypto it's two missing days.
- **Regression's own Sync,** given `BTC-USD`, points to "Sync crypto…".

**When something's missing,** the message names the fix:
- no key: add `[massive] key`;
- the plan isn't on the account (HTTP 403): add the free Currencies plan;
- no such pair: check the spelling, as in `BTC-USD`;
- nothing stored: "Sync crypto…" on the Data page.

**Find:** `BTC` lists the fund first, then `BTC-USD` as "crypto". A pair
opens Chart, Prices, Regression, Ratio and Overlay, not company pages.

## 7. The guide and the tests

- **The guide:** a "Crypto daily bars" row and section on the Data page's
  entry, each message above quoted, and a line in each page's entry on
  the day's end and the 365-day year.
- **Tests,** on made-up prices only:
  - the reply read into bars, and a 403 or unknown pair explained;
  - the date and the gap to 16:00 on both sides of a clock change;
  - Regression picks the later day, and recovers a known β;
  - 365 for two coins, 252 for a coin and a stock;
  - a missing Saturday shows on Prices and Chart, and MSFT and SPY are
    unchanged;
  - removing `massive-crypto` leaves `massive` untouched.
- **No crypto price goes into a pull request, a test or the guide,** since
  §5(c) bars sharing.

It's one pull request.

## 8. What's left out

- Intraday prices.
- Valuing crypto holdings on Portfolio or the desk. Massive's terms don't
  bar it, so it can be its own decision later.
- Alerts on crypto, and a crypto voice on the desk.
- Finding a coin by name ("bitcoin"), and pairs not priced in dollars.
- Joining two sources into one longer history.

## 9. The questions (approved, each as recommended)

1. **Which source?**
   - **Recommended: Massive's free Currencies plan.** The clearest terms,
     and candles with volume. It's two years, as Massive's stock bars are,
     and the store keeps older days as they pass.
   - **Or Coin Metrics:** Bitcoin since 2010, with no key and nothing for
     you to do. Chart shows a line without volume, and you accept section
     2's two doubts. The rest of this design holds.
2. **When does a crypto day end?**
   - **Recommended: midnight UTC,** the source's own daily bar.
   - **Or 16:00 New York,** built from hourly bars. It matches the stocks
     exactly and needs no shift. But a pair's first two years take about
     22 requests (5 minutes), and the candles match no other site's.
3. **What keeps it current?**
   - **Recommended: you do,** with "Sync crypto…". It fills any days
     missed, up to two years.
   - **Or the daily run** also fetches each stored pair, one request each.
4. **May the build make three calls with your key,** once the plan is on
   your account?
   - **Recommended: yes,** once each: BTC-USD's two years by day, two of
     its days by hour, and the list of pairs. They confirm that the plan
     covers crypto, that weekends are there, and when the day ends.
     Massive's text says UTC, but its sample reply starts at midnight New
     York.
   - **Or no:** the first sync finds out, and section 5 could change after
     the build.

## 10. Not verified

- **Massive's crypto data itself:** its history, its day's end, and whether
  volume is in coins. Question 4 settles these.
- **Which license version covers Coin Metrics' live data,** and whether
  Talos would apply its AI ban to it. Only Talos can say.
- **FRED's Coinbase series** wasn't read again. On 2026-11-29 its note
  barred copying the data.
