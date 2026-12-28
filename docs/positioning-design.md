# Futures positioning: who is crowded, and who holds the other side

**Status: part one built 2026-12-28 (D198):** the data, the math, the command
and the weekly brief.
[D198](../DECISIONS.md#d198--futures-positioning-part-one-the-data-the-math-and-the-command-2026-12-28)
has what was settled on the way. Part two, the page, waits for the
maintainer's go. Every figure here is from the CFTC's own data, fetched on
2026-12-24.

## 1. In short

- **The question:** in 50 futures markets, which side are the speculators
  on, how unusual is that, and who is on the other side?
- **The source:** the CFTC's Commitments of Traders. It's public domain,
  needs no key, and goes back to June 2006.
- **You get** a page, Positioning (Ctrl+K: `COT`), a command, and a few
  lines in your weekly brief.
- **Two things other sites' charts leave out:** how many markets look
  extreme in a usual week, and how much of a move was only expiry.
- **It changed this month.** The CFTC now reports twice a week, not once.
  A "last 156 reports" window, meant as three years, would shrink to 18
  months. So this counts weeks.
- **It describes and doesn't predict.** For the S&P 500, positioning said
  nothing about the next month (section 3).

## 2. The source

Two of the CFTC's [reports](https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm),
each with options counted (question 2, answered):

| | Markets | The five groups |
|---|---|---|
| **Financial** (`yw9f-hn96`) | 27: stock indices and the VIX, rates, currencies, Bitcoin and Ether | Dealers, asset managers, **leveraged funds,** others, small traders |
| **Commodities** (`kh3c-gbw2`) | 23: energy, metals, grains, softs, livestock | Producers and merchants, swap dealers, **managed money,** others, small traders |

"Speculators" below means the group in bold.

- **Terms:** public domain, with credit asked
  ([policy](https://www.cftc.gov/WebPolicy/index.htm)). No token needed.
- **When:** Monday's positions come out on Wednesday, and Wednesday's on
  Friday, at 15:30 New York; a holiday can add a day or two
  ([schedule](https://www.cftc.gov/MarketReports/CommitmentsofTraders/ReleaseSchedule/index.htm)).
  The first Monday report was 2026-12-14.
- **What's published:** only markets where at least 20 large traders hold
  positions.
- **Older history is softer.** The CFTC sorted 2006's traders by what they
  were years later, and says accuracy falls the further back you go
  ([notes](https://www.cftc.gov/sites/default/files/idc/groups/public/@commitmentsoftraders/documents/file/tfmexplanatorynotes.pdf)).

## 3. The math

**The nets sum to zero.** Group $g$ is long $L_g$ and short $S_g$, and
holds $P_g$ of both sides at once (spreads). Each contract has one buyer
and one seller, so both sides add up to the open interest $O$:

$$\sum_g (L_g + P_g) = O = \sum_g (S_g + P_g) \quad\Rightarrow\quad \sum_g N_g = 0, \qquad N_g = L_g - S_g.$$

So a crowd's other side is always in the same row. All 48,706 rows
balance to within 4 contracts.

**The share,** $n = N/O$, lets corn and the S&P 500 share one scale.

**What the group bought.** From report $s$ to report $t$, exactly:

$$n_t - n_s = \frac{N_t - N_s}{O_s} - n_t\,\frac{O_t - O_s}{O_s}.$$

- The first part is the group's own buying, which the page shows.
- The second is open interest moving under it. In a quarterly expiry week
  the stock indices' falls 21% (the median since 2017).
- **The S&P 500, December 16 to 21:** the share went from −4.0% to −13.0%.
  Of those 9.0 points, 5.3 were selling (145,303 longs cut, 60,805
  shorts added) and 3.7 were expiry.

**How unusual.** Take the last report of each of the past 156 weeks. With
$b$ of the $m$ weeks below today and $e$ equal to it, the percentile is
$(b + e/2)/m$. It needs $m \ge 150$, else the page shows "—".

**How often "extreme" happens anyway.** Call the bottom or top 5% extreme.
If weeks were independent, 10% of readings would be. But one week's
correlation with the next is 0.96 to 0.97, and simulated series like that
sit at an extreme 16 to 18% of the time. The real ones: 16% for the
financial markets, 20% for commodities. So the page always says:

> 6 of 50 markets are at a three-year extreme. A usual week has 8, and nine
> weeks in ten have 4 to 13.

**Does it predict?** For the S&P 500, the percentile's rank correlation
with the market's next four weeks is 0.02 at most for the three main
groups, with an error of 0.08 (174 separate periods). Over 13 weeks it
runs from −0.16 to 0.07, with an error of 0.14. Other markets weren't
tested: there are no free futures prices here.

## 4. What the page shows

**The board,** one row a market, in nine groups from stock indices to
livestock:

| Market | Speculators, net | Three years | Bought in a week | The other side | Top four |
|---|---|---|---|---|---|
| S&P 500 | −13.0% | 30th | −6.1 | Asset managers +32.7% | 6% long, 18% short |

- **Three years** is a strip from 0 to 100 with a mark for today.
- **A week** runs from the last report at least seven days before.
- **Top four** is what the four largest traders hold on each side. A crowd
  of many and a position of four are different risks.

**The market you pick:** each group's longs, shorts and net as bars; its
net share since 2006, with the speculators' usual range shaded; and the
last week's longs added or cut, and shorts added or covered.

**At the top:** "Positions of Mon Dec 21, published Wed Dec 23."

**What the guide warns about:**
- **A leveraged fund's short isn't always a bet.** In the 10-year note
  they're short 36% of open interest. Many such funds own the bonds and
  sell futures against them
  ([OFR paper 21-01](https://www.financialresearch.gov/working-papers/2021/04/01/hedge-funds-and-the-treasury-cash-futures-disconnect/)).
- **A trader moved to another group** shifts both with no trade made.
- **Brent here is New York's contract,** not London's larger one.

## 5. Fetching and storing

- **The first Fetch** is two requests: 48,706 rows, 16 MB, about 4 seconds
  when tested. The store grows by about 7 MB, and so does each backup.
- **After that,** the daily run fetches (question 3, answered), and so does
  Fetch when you press it. Each asks only for rows changed since the last
  fetch, about 50 a report. That catches the CFTC's revisions too.
- **One new table,** at the store's next free schema number: a row per
  market and report, with every figure the page shows and when the CFTC
  changed it.
- **Markets are matched by the CFTC's code,** since one has had five
  names. The Russell 2000 traded elsewhere from 2008 to 2017, so its line
  breaks there.
- **Where the code goes:** `providers/cftc.py`, `data/positioning.py` (the
  math and the 50 markets), `storage/positioning_store.py`,
  `services/positioning.py`, the page, and
  `python -m quant_hub.positioning [--market] [--fetch] [--json]`.

## 6. When something's missing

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

## 7. The guide and the tests

- **The guide:** the page's entry with each message above, its rows in the
  data and first-run files, the command, and the `COT` code.
- **The weekly brief** (`/week`) reads the command: the extremes against a
  usual week, and the biggest moves. It draws no trade from them.
- **Tests,** on made-up reports:
  - a row that doesn't balance is refused, past the CFTC's rounding;
  - buying plus expiry equals the change in share, on random reports;
  - weekly history followed by twice-weekly still gives a three-year
    window, with one reading a week;
  - ties, a gap, and 149 weeks give the right percentile or "—";
  - independent weeks land at an extreme 10% of the time, and persistent
    ones more;
  - a revised row replaces the old one, and a failed fetch changes nothing.

## 8. What's left out, and in how many pull requests

- **Left out:** signals, a desk voice, dollar values and a price line
  (there are no free futures prices), the older two-group report, and use
  in Regression, which takes daily or monthly series.
- **Two pull requests:**
  1. the data, the math, the command and the weekly brief, useful alone;
  2. the page and its guide entry.

## 9. The questions

Question 1, the ranking, is answered: positioning first
([feature map](feature-map.md#question-1-the-ranking)).

2. **Should options count?** Answered 2026-12-25: yes.
   - **Recommended: yes.** The CFTC turns each option into its futures
     equivalent, as Portfolio does with yours. It's the fuller picture.
   - **Or futures only.** The usual gap is 0.4 points for the financial
     markets and 1.5 for commodities, but 6 for gold.
3. **What keeps it current?** Answered 2026-12-25: the daily run.
   - **Recommended: the daily run fetches it,** two small requests, as it
     does the news. Your Saturday brief fetches Friday's report itself.
   - **Or only you do,** with Fetch.

## 10. Not verified

- **The twice-weekly schedule** is on the CFTC's schedule page and in the
  data, but its main page still says weekly. Counting weeks works either
  way.
- **The API's limit without a token** isn't published, and I haven't seen
  a real revision, only that rows carry the time they changed.
- **The commodity report's explanatory notes** are gone from their old
  address, so its groups are named from the data's own fields.
