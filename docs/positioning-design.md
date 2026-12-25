# Futures positioning: who is crowded, and who holds the other side

**Status: a design, 2026-12-24, waiting for the maintainer's answers**
(section 10). Nothing is built. It's first in the
[feature map](feature-map.md). Every figure is from the CFTC's own data,
fetched that day.

## 1. In short

- **The question:** in 50 futures markets, which side are the speculators
  on, how unusual is that, and who is on the other side?
- **The source:** the CFTC's Commitments of Traders. It's public domain,
  needs no key, and goes back to June 2006.
- **You get** a page, Positioning (Ctrl+K: `COT`), a command, and a few
  lines in your weekly brief.
- **It changed this month.** The CFTC now reports twice a week, not once.
  A "last 156 reports" window, meant as three years, would shrink to 18
  months. So this counts weeks.
- **It describes and doesn't predict.** For the S&P 500, positioning said
  nothing about the next month (section 4).

## 2. What others show, and what's kept

| Elsewhere | Here |
|---|---|
| Net position by group, one market at a time | **Kept,** with all 50 on one board |
| An index from 0 to 100 between the window's low and high | **A percentile.** One freak week sets a low or a high for three years |
| "Commercials" against "speculators" | **The five newer groups,** which split dealers from hedge funds |
| "Extreme" flags, with no base rate | **How many markets are usually extreme,** beside today's count |
| The change in the share of open interest | **What the group really bought,** apart from expiry (section 4) |

## 3. The source

Two of the CFTC's [reports](https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm),
each with options counted (question 2):

| | Markets | The five groups |
|---|---|---|
| **Financial** (`yw9f-hn96`) | 27: stock indices and the VIX, rates, currencies, Bitcoin and Ether | Dealers, asset managers, **leveraged funds,** others, small traders |
| **Commodities** (`kh3c-gbw2`) | 23: energy, metals, grains, softs, livestock | Producers and merchants, swap dealers, **managed money,** others, small traders |

"Speculators" below means the group in bold.

- **Terms:** public domain, with credit asked
  ([web policy](https://www.cftc.gov/WebPolicy/index.htm)). The API needs
  no token unless it's overused.
- **When:** Monday's positions come out on Wednesday, and Wednesday's on
  Friday, at 15:30 New York; a holiday can add a day or two
  ([schedule](https://www.cftc.gov/MarketReports/CommitmentsofTraders/ReleaseSchedule/index.htm)).
  The first Monday report was 2026-12-14. Your Saturday brief gets
  positions three days old.
- **What's published:** only markets where at least 20 large traders hold
  positions. A group's number of traders is withheld when it's under four.
- **Older history is softer.** The CFTC sorted 2006's traders by what they
  were years later, and says accuracy falls the further back you go
  ([notes](https://www.cftc.gov/sites/default/files/idc/groups/public/@commitmentsoftraders/documents/file/tfmexplanatorynotes.pdf)).

## 4. The math

**The nets sum to zero.** Group $g$ is long $L_g$ and short $S_g$, and
holds $P_g$ of both sides at once (spreads). Each contract has one buyer
and one seller, so both sides add up to the open interest $O$:

$$\sum_g (L_g + P_g) = O = \sum_g (S_g + P_g) \quad\Rightarrow\quad \sum_g N_g = 0, \qquad N_g = L_g - S_g.$$

So a crowd's other side is always in the same row. All 48,706 rows
balance within 4 contracts, which is the CFTC's rounding.

**The share,** $n = N/O$, lets corn and the S&P 500 share one scale.

**What the group bought.** From report $s$ to report $t$, exactly:

$$n_t - n_s = \frac{N_t - N_s}{O_s} - n_t\,\frac{O_t - O_s}{O_s}.$$

- The first part is the group's own buying. The page shows that one.
- The second is open interest moving under it. In a quarterly expiry week
  the stock indices' open interest falls 21% (the median since 2017), and
  the share jumps with nobody trading much.
- **The S&P 500, December 16 to 21:** the share went from −4.0% to −13.0%.
  Of those 9.0 points, 5.3 were selling and 3.7 were expiry.
- The buying splits again into longs added or cut, and shorts added or
  covered. That week: 145,303 longs cut, 60,805 shorts added.

**How unusual.** Take the last report of each of the past 156 weeks. With
$b$ of the $m$ weeks below today and $e$ equal to it, the percentile is
$(b + e/2)/m$. It needs $m \ge 150$, else the page shows "—".

**How often "extreme" happens anyway.** Call the bottom or top 5% extreme.
If weeks were independent, 10% of readings would be. But positions persist:
one week's correlation with the next is about 0.97, and simulated series
that persistent sit at an extreme 18% of the time. The real ones: 16% for
the financial markets, 20% for commodities. So the page always says:

> 6 of 50 markets are at a three-year extreme. A usual week has 8, and nine
> weeks in ten have 4 to 13.

**Does it predict?** The S&P 500's percentile against the market's return
over the next four weeks, 174 separate periods: a rank correlation between
−0.00 and 0.02 for the three main groups, with an error of 0.08. Over 13
weeks, nothing past its error by much (53 periods). Other markets weren't
tested: there are no free futures prices here.

## 5. What the page shows

**The board,** one row a market, in ten groups from stock indices to
livestock:

| Market | Speculators, net | Three years | Bought in a week | The other side | Top four |
|---|---|---|---|---|---|
| S&P 500 | −13.0% | 30th | −6.1 | Asset managers +32.7% | 6% long, 18% short |

- **Three years** is a strip from 0 to 100 with a mark for today, so 50
  markets read at a glance. Click a heading to sort by it.
- **Top four** is the share of open interest the four largest traders hold
  on each side. A crowd of many and a position of four are different risks.
- **A week** runs from the last report at least seven days before.

**The market you pick:**
- **Who holds what:** each group's longs, shorts and net, as bars that sum
  to zero;
- **the history** since 2006, each group's net share, with the
  speculators' usual range shaded;
- **the last week:** longs added or cut, and shorts added or covered.

**At the top:** "Positions of Mon Dec 21, published Wed Dec 23."

**What the guide warns about:**
- **A leveraged fund's short isn't always a bet.** In the 10-year note
  they're short 36% of open interest. Many such funds own the bonds and
  sell futures against them
  ([OFR paper 21-01](https://www.financialresearch.gov/working-papers/2021/04/01/hedge-funds-and-the-treasury-cash-futures-disconnect/)).
- **Dealers mostly mirror their clients.** Read them as the other side.
- **A trader moved to another group** shifts both with no trade made.
- **Brent here is New York's contract,** not London's larger one.

## 6. Fetching and storing

- **The first Fetch** is two requests: 48,706 rows, 16 MB, about 4 seconds
  when tested. The store grows by about 7 MB, and so does each backup.
- **After that,** it asks only for rows changed since the last fetch, about
  50 a report. That catches the CFTC's revisions too.
- **One new table,** at the store's next free schema number: a row per
  market and report, with each group's long, short and spread, the
  speculators' trader counts, the top four's shares, and when the CFTC
  changed it.
- **Markets are matched by the CFTC's code,** never by name: names changed
  up to five times. The Russell 2000 traded elsewhere from 2008 to 2017, so
  its line breaks there.
- **Where the code goes:** `providers/cftc.py`, `data/positioning.py` (the
  math and the 50 markets), `storage/positioning_store.py`,
  `services/positioning.py`, the page, and
  `python -m quant_hub.positioning [--market] [--fetch] [--json]`.

## 7. When something's missing

- **Nothing stored:** "No positioning reports stored. Press Fetch: every
  report since June 2006, two requests, no key."
- **The CFTC doesn't answer, or says to slow down:** the reason, and "The
  stored reports stay." It doesn't try again by itself.
- **The newest report is over ten days old:** "The newest positions are
  from `<date>`: press Fetch."
- **A percentile of "—":** "Needs 150 of the last 156 weeks; this market
  has `<n>`."
- **A market left out of the newest report:** its last row stays, dated,
  and isn't counted among the extremes.
- **A trader count of "—":** "Fewer than four traders: the CFTC withholds
  the number."

## 8. The guide and the tests

- **The guide:** the page's entry with each message above, a row in "what
  feeds what", the first run, the command, and the `COT` code.
- **The weekly brief** (`/week`) reads the command: the extremes against a
  usual week, and the biggest moves. It draws no trade from them.
- **Tests,** on made-up reports:
  - the nets sum to zero, and a row that doesn't balance is refused;
  - buying plus expiry equals the change in share, on random reports;
  - weekly history followed by twice-weekly still gives a three-year
    window, with one reading a week;
  - ties, a gap, and 149 weeks give the right percentile or "—";
  - simulated persistent series land at the extremes as often as derived;
  - a revised row replaces the old one, and a failed fetch changes nothing;
  - every message is quoted in the guide.

## 9. What's left out, and in how many pull requests

- **Left out:** signals, a desk voice, dollar values and a price line
  (there are no free futures prices), the older two-group report, and use
  in Regression, which takes daily or monthly series.
- **Two pull requests:**
  1. the data, the math, the command and the weekly brief, useful alone;
  2. the page and its guide entry.

## 10. The questions

Question 1, the ranking, is in the [feature map](feature-map.md#question-1-the-ranking).

2. **Should options count?**
   - **Recommended: yes.** The CFTC turns each option into its futures
     equivalent, as Portfolio does with yours. It's the fuller picture.
   - **Or futures only.** The usual gap is 0.4 points for the financial
     markets and 1.5 for commodities, but 6 for gold.
3. **What keeps it current?**
   - **Recommended: the daily run fetches it,** two small requests, as it
     does the news. Your Saturday brief fetches Friday's report itself.
   - **Or only you do,** with Fetch.

## 11. Not verified

- **The twice-weekly schedule** is on the CFTC's schedule page and in the
  data, but its main page still says weekly. Counting weeks works either
  way.
- **The API's limit without a token** isn't published.
- **A real revision** hasn't been seen, only that new rows carry the time
  they changed.
- **Barchart's and CME's own pages** didn't load, so section 2 rests on
  search results for them.
- **The commodity report's explanatory notes** are gone from their old
  address. Its groups are named from the data's own fields.
