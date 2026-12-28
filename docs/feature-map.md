# What other market software does that Quant Hub doesn't

**Status: a proposal, 2026-12-24.** The maintainer chose the first one on
2026-12-25: futures positioning, designed in
[positioning-design.md](positioning-design.md). Its data and command are
built (D198), and nothing else here is.

- **Surveyed,** from public pages only: Bloomberg, Koyfin, Finviz,
  TradingView, Barchart, StockCharts, Portfolio Visualizer, testfol,
  OpenBB, WhaleWisdom, Quiver, CreditRiskMonitor and the Fed banks' own
  tools. TIKR's help pages refused to load.
- **Ranked by three things:** does it say who is crowded, what regime this
  is, whether you'd survive it, or whether your bets are separate; are the
  source's terms clear; and does it change from week to week.
- **Terms** were read on each source's own site on 2026-12-24. † marks a
  product seen only in search results.

## The map

| # | Feature | What it answers for you | Best at it | Quant Hub today | Free source, and its terms | Size |
|---|---|---|---|---|---|---|
| 1 | **Futures positioning** | Who is crowded in 50 markets, and who holds the other side? | Barchart†, CME† | Nothing on futures | [CFTC](https://www.cftc.gov/WebPolicy/index.htm): public domain, no key | Medium |
| 2 | **Long-run survival** | Over 60 years, with money going in and out, how often does a plan fail? | [Portfolio Visualizer](https://www.portfoliovisualizer.com/faq), [FIRECalc](https://firecalc.com/dev/faq.php) | The crash replay; made-up paths in the Simulator | [French](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html), stored: your own analysis, no sharing | Medium |
| 3 | **Stress and funding** | Is the system tightening, and where: credit, funding, volatility? | [OFR](https://www.financialresearch.gov/financial-stress-index/) | Nothing | [OFR](https://www.financialresearch.gov/legal-notices/): no copyright. [NY Fed](https://www.newyorkfed.org/privacy/termsofuse): storing allowed. No keys | Small |
| 4 | **Yield curve** | What do rates say, against a month and a year ago? | [Koyfin](https://www.koyfin.com/blog/best-platform-yield-curve-monitoring/), TradingView | The yields, only as series to regress on | Massive's economy data, which the app already fetches | Small |
| 5 | **Correlation in calm and in stress** | Do my separate bets stay separate when it matters? | [Portfolio Optimizer](https://portfoliooptimizer.io/blog/the-effective-number-of-bets-measuring-portfolio-diversification/) | Links between holdings beyond the market, over one lookback | Stored bars; French | Medium |
| 6 | **Debt wall and distance to default** | When must this company refinance, and how close is it to failing? | [CreditRiskMonitor](https://pages.creditriskmonitor.com/hubfs/Fact%20Sheets/Fact_Sheet_FRISK_Score.pdf), Bloomberg DDIS | The balance sheet | [SEC](https://www.sec.gov/files/privacy.htm) facts: public. About 1,600 companies tag next year's maturities | Medium |
| 7 | **Scenarios** | If I shock one or two things, what does my book do? | [BlackRock](https://www.blackrock.com/us/financial-professionals/tools/scenarios-methodology), Bloomberg PORT | Crashes, through β alone | French; stored bars | Medium |
| 8 | **Market breadth** | Is the market held up by a few names? | [StockCharts](https://chartschool.stockcharts.com/table-of-contents/market-indicators/percent-above-moving-average) | One session's movers | Massive's market days, stored; needs the two-year backfill first | Small |
| 9 | **Segments and big customers** | What is this company made of, and who does it depend on? | [Bloomberg SPLC](https://prod.libraries.emory.edu/sites/default/files/migrated-documents/db-pages/bloomberg-splc.pdf) | Whole-company figures | SEC's Notes data sets: public, 300 to 800 MB a file | Large |
| 10 | **People and shared boards** | Who runs it, since when, and where else do they sit? | BoardEx†, Bloomberg MGMT | Insiders' trades, by company | [SEC's insider data sets](https://www.sec.gov/files/insider_transactions_readme.pdf), from 2006: public | Medium |
| 11 | **Stakes over 5%** | Who took a big stake, and do they want a fight? | [WhaleWisdom](https://whalewisdom.com/help/whale_university) | Listed among a company's filings | SEC's 13D and 13G forms, XML since 2024-12-18: public | Medium |
| 12 | **Crowded funds** | Which stocks do the same managers all hold, and could they get out? | [WhaleWisdom](https://whalewisdom.com/report/heat_map), MSCI | Holders, one company at a time | SEC's 13F data sets, already read here | Medium |
| 13 | **Worst stretches** | How bad was any 1, 5 or 20 years, and how long to recover? | [testfol](https://testfol.io/help), [Portfolio Charts](https://portfoliocharts.com/charts/drawdowns/) | The worst falls at your β | French, stored | Small |
| 14 | **Fund overlap** | Are two funds the same bet? | [ETF Research Center](https://www.etfrc.com/funds/overlap.php) | Funds' holdings, for the Heatmap | SEC's N-PORT, already read here | Small |
| 15 | **The rate path priced in** | What does the market expect the Fed to do, and how sure is it? | [Atlanta Fed](https://www.atlantafed.org/research-and-data/data/market-probability-tracker/what-to-know) | The current rate | Unclear: its history file says personal use, but the [site's terms](https://www.atlantafed.org/terms-of-use) bar building on it | Small |
| 16 | **Release calendar** | What data lands next week? | Bloomberg ECO | Company dates only | [BEA](https://www.bea.gov/news/schedule)'s file works. The BLS (jobs, CPI) refuses automated reads | Small |
| 17 | **Government money** | How much of it rides on Washington? | [Quiver](https://www.quiverquant.com/datasources) | Nothing | USAspending: terms only partly read. [Lobbying](https://lda.gov/api/tos/): allowed, with a notice | Medium |
| 18 | **Failed deliveries** | Are shares short of delivery in this name? | [Ortex](https://public.ortex.com/short-interest) | Short interest and short volume | SEC, twice a month since 2004: public | Small |
| 19 | **Attention** | Is the story hot or forgotten? | Google Trends (no open access) | News, by company | [Wikipedia page views](https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/documentation/access-policy.html): free of rights, but each request must carry a contact address | Small |
| 20 | **Seasonality** | Is this month's pattern real? | StockCharts†, TradingView | Nothing | French, stored | Small |
| 21 | **Sector rotation** | Which sectors are gaining on the market? | [StockCharts](https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-types/relative-rotation-graphs-rrg-charts) | Ratio, one pair at a time | French's industries. Their formula is unpublished, so ours would differ | Small |
| 22 | **Implied vol's rank** | Is protection dear against its own year? | Barchart† | Today's surface | Your saved option chains, once there's a year of them | Small |

**Being designed already,** so not ranked: trading halts, notes and a
calculator, comparing a company's filings, debts on Portfolio, and a value
voice.

## Ruled out

- **Analysts' estimates and targets, transcripts, the live tape, venues'
  quotes:** no free source, as found before.
- **Margin debt and dark-pool volume:** [FINRA's site](https://www.finra.org/terms-of-use)
  bars storing its data.
- **Put/call ratios, SKEW and implied correlation:** [Cboe](https://www.cboe.com/terms)
  bars keeping its files. The options clearing house's site refused to load.
- **The Chicago Fed's conditions index:** its [terms](https://www.chicagofed.org/utilities/legal-notices)
  don't clearly allow computing from it. The OFR's index does the job.
- **Futures curves and spreads, credit ratings, default swaps:** no free
  source found.
- **Valuation bands over ten years:** the free prices go back two.
- **Monthly fund flows:** funds start publishing monthly in November 2027.
- **Sentiment surveys (AAII, NAAIM):** members only, or paid since August.
- **Portfolio optimizers:** they turn noisy averages into exact weights.
  What-if shows the trade-off instead.
- **Timing models, composite ratings, squeeze scores, members of
  Congress's trades:** they signal, grade or copy.
- **Max pain and chart replay:** neither says much about the market's state.

## Question 1: the ranking

**Answered 2026-12-25: futures positioning first.** The choice was:

- **Recommended: build futures positioning first.** It's the only one here
  that shows both sides of a trade. It covers markets you can't see in
  Quant Hub today, changes twice a week, and needs nothing from you.
- **Or long-run survival first.** It answers the bigger question and runs
  on data already stored. But you'd use it a few times a year, and its
  answer leans on one country's lucky century.

Questions 2 and 3, both answered, are in the
[design](positioning-design.md#9-the-questions).
