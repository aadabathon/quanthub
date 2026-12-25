r"""Every US stock's day, kept (S3), and the session's movers (MOST).

**Status: approved 2026-12-02, every review point as proposed, and built
(D142).** What building added is in "As built", at the end. S3 and MOST
are the first
milestone of tranche B in ``docs/godel-priority-3-plan.md`` (D137).
Decision 4 approved keeping every session, with two years backfilled on
request. Godel's MOST lists a session's most active stocks, gainers,
losers and dollar volume. Its columns are last, change, volume, dollar
volume and market cap, with filters for a count, a market-cap range and
a sector.

This module holds the pure parts: the records, the change across a
split, the market cap, and the ranking. The provider fetches, the store
keeps, the service gathers, and the page shows.

1. The data, checked 2026-12-02
-------------------------------
All of these are on Massive's free Stocks plan (two years, five calls a
minute) or the SEC's free APIs.

- **The daily market summary:**
  ``/v2/aggs/grouped/locale/us/market/stocks/{date}``.
  - **One call per session** returns every exchange-listed US stock's
    open, high, low, close, volume, VWAP and trade count. OTC is left out
    by default. That's about 11,000 rows.
  - **``adjusted=false``** gives prices as traded (Review A).
- **Splits:** ``/stocks/v1/splits``. Each split has its execution date,
  ``split_from`` and ``split_to``, and its type (forward, reverse, stock
  dividend). Filtered by ``execution_date.gte``, two years fit in one or
  two calls of 5,000.
- **The ticker list:** ``/v3/reference/tickers?market=stocks``. Each
  ticker has its name, type (``CS`` common stock, ``ADRC`` ADR, ``ETF``…),
  primary exchange and CIK. That's about 12 pages of 1,000 (Review B).
- **The SEC's share counts:**
  ``/api/xbrl/frames/dei/EntityCommonStockSharesOutstanding/shares/CY{y}Q{q}I.json``.
  Each frame has every filer's cover-page count dated within its quarter
  (Review C).
  - **CY2026Q3I** has 4,218 filers.
  - **CY2026Q4I**, the quarter so far, has 399.
  - **Microsoft:** 7,432,377,655 shares on 2025-10-23 (CY2025Q3I).
  - **Missing:** Alphabet and Berkshire Hathaway. Their counts are tagged
    by share class, and frames carry no dimensions.

2. The change across a split (Review A)
---------------------------------------
Prices are kept as traded, so a split between two sessions would read as
a crash or a jump. A split executed on day :math:`e` has every trade from
:math:`e` on at the new scale. The previous close :math:`c_p` (session
:math:`p`), on the scale of session :math:`t`, is

.. math::

   \tilde c_p = c_p \prod_{s:\; p < e_s \le t} \frac{\text{from}_s}{\text{to}_s},

over the ticker's splits executed after :math:`p`, up to and including
:math:`t`. A 4-for-1 split (from 1, to 4) quarters the old close. A
1-for-10 reverse split multiplies it by ten. Then

.. math::

   \Delta = c_t - \tilde c_p, \qquad \Delta\% = \frac{c_t}{\tilde c_p} - 1.

- **The previous session** is the NYSE session before :math:`t`
  (``trading_calendar``). With no row for the ticker that day (a new
  listing, a halt), the change is missing and says why.
- **It's a price change,** as Godel's is. Dividends aren't added back.

3. Dollar volume and market cap (Review C)
------------------------------------------
- **Dollar volume:** :math:`D_t = \overline{p}_t\, v_t`, the VWAP times
  the volume, or :math:`c_t v_t` when Massive gives no VWAP.
- **Market cap:** :math:`M_t = c_t \tilde N`. Here :math:`N` is the filer's
  share count on date :math:`d`: the cover page's, or the stand-in below.
  A 10-K-only filer, such as a foreign company filing a 20-F, appears
  once a year. It's put on the session's scale:

  .. math::

     \tilde N = N \prod_{s:\; d < e_s \le t} \frac{\text{to}_s}{\text{from}_s}.

- **The stand-in (D175, D180).** A cover page that splits its count by
  share class is in no frame, so a company with unlisted super-voting
  shares has no count there. The weighted-average diluted shares cover
  every class, so they stand in, and the cap is marked.
  - **Checked first,** since some filers tag shares a thousandfold too
    large. With :math:`N_p` the diluted shares, :math:`e_p` the diluted
    EPS and :math:`I_p` the net income, all of one period :math:`p`, the
    count is used only when

    .. math:: \tfrac12 \le \frac{e_p N_p}{I_p} \le 2.

  - **The count used is the checked period's own,** the newest that
    passes. An older period that agrees says nothing of a newer count.
  - **A forward split within 100 days after its period** leaves no cap
    until the next count. A filing restates its share figures for a split
    that came before it was filed, and a frame has no filing date, so the
    count may be on either scale.
  - **Filed again in a later year,** it may count any split since. A frame
    keeps a period's last filing, whose year is in its accession number.
    When that's a year after the 100 days, a split between the period's end
    and the end of that year leaves no cap, whichever session is shown.
- **Which count, for a session.** The newest dated on or before it, else
  the first after it: the frames go back five quarters, and Movers can
  show a session two years old. A count from after the session is scaled
  back across the splits between.
- **Several tickers under one CIK (D175, D180):**
  - **Those named as notes, debentures, bonds, preferred or depositary
    shares, or with a coupon in the name, aren't share classes.** Massive
    types many as common stock. They get no market cap. The rule reads
    names only among several tickers, since a bank can have "Preferred"
    in its own.
  - **Classes priced within 1.5 times of each other** in the session each
    show the whole company's cap, from the diluted shares, marked. The
    cover's count may be one class or all of them.
  - **Classes priced further apart have none:** one share isn't worth one
    share.
- **Tickers that aren't stock.** The filer's count is of its own shares.
  A preferred, a structured product, a warrant, a right or an exchange-traded
  note never has a cap from it. A fund or a unit has one only when it's its
  CIK's one ticker (notes and preferreds aside), and the SEC's company map
  gives it the same CIK: Massive puts some funds under a stranger's.
- **A stock under another company's CIK.** When the SEC's map puts another
  listed stock under Massive's CIK, and not this one, this one takes the
  map's CIK, or none when the map doesn't have it.
- **No market cap** (with the reason on hover) when:
  - the ticker has no CIK, or its filer has neither count;
  - **it's an ADR** (``ADRC``): the count is of ordinary shares, not
    ADSs, and the ratio between them isn't in the data;
  - **the count is over 400 days from the session;**
  - **a reverse split falls between the count's date and the session**
    (D175, D180). Companies that keep reverse-splitting also keep issuing
    shares, so an old count scaled down gives a cap near zero. It comes
    back with the first count dated after the split.

4. The lists (Review D)
-----------------------
From one session's rows, after the filters:

==================  ===================================  ===========
List                Ranked by                            Order
==================  ===================================  ===========
Most active         volume :math:`v_t`                   descending
Gainers             :math:`\Delta\%`                     descending
Losers              :math:`\Delta\%`                     ascending
Dollar volume       :math:`D_t`                          descending
==================  ===================================  ===========

- **Ties** go to the larger dollar volume, then the ticker.
- **Gainers and losers** leave out rows with no change.
- **The filters:**
  - **the universe** (Review B): stocks (``CS``, ``ADRC``, ``OS``, ``GDR``,
    ``NYRS``), stocks and funds (adding ``ETF``, ``ETN``, ``ETV``, ``ETS``,
    ``FUND``), or everything. Warrants, rights, units and preferreds only
    show in everything;
  - **a minimum and maximum market cap:** a row with no market cap fails
    any cap filter. The default minimum is $2B (Review D);
  - **the count:** 10, 25, 50 or 100.
- **The columns:** rank, ticker, name, last, change, change %, volume,
  dollar volume, market cap. Each has its note on hover: the previous
  close and any split, the count and its date.

5. The sector filter (Review E)
-------------------------------
The plan had it from S1's SIC codes. But S1 keeps a profile only for a
company someone looked up. A sector for every listed stock needs a bulk
source:
- the SEC's nightly ``submissions.zip`` holds every filer's profile, but
  it's 1.6 GB (checked 2026-12-02);
- the Financial Statement Data Sets' ``sub.txt`` has the SIC of each
  filer that filed that quarter, in a quarterly zip of 65 MB (2026 Q3) to
  128 MB (2025 Q3).

**Proposed:** MOST ships without the sector filter. A Sector column shows
the SIC division where S1 holds a profile. EQS, which needs every
filer's SIC anyway, takes up the bulk source and adds the filter.

**The alternative:** fetch S1 profiles for the rows shown, ten a second.
A filter applied after ranking would still be wrong, since the top 25
would come before the sector.

6. Fetching (Review F)
----------------------
Quant Hub has one worker thread (D9), and the shared Massive client
spaces calls 12.5 s apart. A two-hour backfill on that thread would hold
every page's work behind it. So:

- **One session per task.** The page drives the chain, and a GUI timer
  waits the 12.5 s between tasks, so the worker is free in between. Other
  work interleaves, delayed by one call at most.
- **"Fetch latest"** fetches the sessions after the last one stored, up
  to the latest completed one (NYSE calendar).
  - **A session not yet published,** returned with no rows, isn't
    recorded, so it's fetched next time.
  - **The lists are refreshed first when stale:** the ticker list after
    7 days, splits since 30 days before the last stored or the last fetch
    of them, whichever is older, and the SEC frames after 7 days. The ticker list is 12 Massive calls, about 2.5
    minutes. The splits are one call, and the frames are five SEC calls.
- **"Backfill two years"** fetches every missing session in the plan's two
  years, newest first. It's about 500 calls and 105 minutes.
  - **It can be stopped,** and it resumes where it stopped: only missing
    sessions are fetched.
  - **The status line** says how many are left.
- **Never at launch.** Ctrl+K has "Fetch the market summary" and
  "Backfill the market summary", as the page's buttons do.
- **Each session is stored whole:** a refetch replaces that day's rows.

7. The store (schema v17)
-------------------------
After a backup (D36), as each step:

- ``market_days`` (source, day, ticker, open, high, low, close, volume,
  vwap, trades). The primary key is (source, day, ticker), ``WITHOUT
  ROWID``. Two years is about 5.5 million rows, a few hundred MB
  (decision 4).
- ``market_day_fetches`` (source, day, fetched_at, rows).
- ``stock_splits`` (source, ticker, executed, split_from, split_to, kind).
- ``market_tickers`` (source, ticker, name, type, exchange, cik,
  fetched_at).
- ``sec_frames`` (taxonomy, concept, unit, period, cik, end, value,
  accession, entity, fetched_at). It's general, so EQS can keep its
  frames here too.

**Massive's terms** are as checked for daily bars (D116): stored for
personal use.

8. The page (MOST)
------------------
``gui/pages/movers.py``, "Movers" (Ctrl+K: MOST):
- **The table,** with a segmented control for the four lists.
- **The side panel:**
  - the session (the latest stored, or any stored date);
  - the universe, the cap range and the count;
  - "Fetch latest", "Backfill two years" and "Stop";
  - a coverage note: sessions stored, first to last, missing; when the
    lists were fetched.
- **Changes** are green and red, as on the Prices page. The text keeps
  its sign.
- **Double-clicking a row** opens the Description page on the ticker
  (Review G).

9. Where the code goes
----------------------
- **``data/market_summary.py``** (this module, pure): ``DayRow``,
  ``Split``, ``TickerInfo``, ``FrameFact``; ``split_factor``,
  ``change``, ``market_cap``, ``movers``; the type groups.
- **``providers/massive.py``:** ``market_summary(day)``,
  ``splits(since)``, ``tickers()``.
- **``providers/sec_edgar.py``:** ``SecClient.frame(taxonomy, concept,
  unit, period)``.
- **``storage/market_store.py``:** the five tables. The step is in
  ``storage/schema.py``.
- **``services/market_summary.py``:** ``missing_sessions``,
  ``fetch_session``, ``refresh_lists``, ``movers``.
- **``gui/pages/movers.py``:** the page. ``main_window`` runs the
  backfill chain, as it runs the daily chains (D63).

10. Tests
---------
- **The change:**
  - across a forward split, a reverse split, and two splits;
  - a missing previous row;
  - a split outside the interval, which changes nothing.
- **The market cap:**
  - with a split after the count's date;
  - none for an ADR, for several classes, or for a stale count.
- **The lists:**
  - each ranking and its ties;
  - each filter;
  - rows with no change, left out of gainers and losers.
- **The provider's parsing:** the market summary (VWAP absent), splits and
  tickers across pages; the SEC frame.
- **The store:**
  - the 16 → 17 migration;
  - a session replaced whole;
  - an empty session not recorded.
- **The service:** missing sessions on the calendar (holidays skipped),
  and stale lists refreshed.
- **The page:**
  - the four lists;
  - the filters;
  - a row opening DES;
  - the backfill chain stopping and resuming, on a fake client with no
    real waits.

Review points
-------------
- **A. Prices as traded, with Massive's splits.** A change across a split
  scales the previous close. The alternative is to fetch split-adjusted
  sessions, but those go stale at the next split.
- **B. The universe from Massive's ticker list:** stocks by default, funds
  optional, everything else only under "everything". It's refreshed
  weekly (12 calls).
- **C. Market cap from the SEC's frames:** the latest cover count in five
  quarters, scaled across later splits. There's none for ADRs, share
  classes and counts over 400 days old. **Amended by D180** (approved in
  D175): the diluted stand-in, the notes and preferreds, two classes near
  in price, and the reverse splits of section 3.
- **D. One filter set for all four lists,** with a $2B default minimum
  cap. Without one, gainers and most active fill with sub-dollar stocks.
- **E. No sector filter yet.** It waits for a bulk SIC source, with EQS.
  A Sector column shows what S1 has stored.
- **F. A session per task,** spaced by a GUI timer, so the single worker
  stays free. "Fetch latest" and "Backfill two years" are both on
  request; a backfill can be stopped and resumed, newest first.
- **G. Double-click opens DES** on the ticker.

As built (2026-12-02, D142)
---------------------------
- **One fetch table:** ``market_fetches`` (source, kind, key, fetched_at,
  rows) records the sessions, the ticker list, the splits and each SEC
  frame. It takes the place of the proposed ``market_day_fetches``.
- **The page runs the chain,** not ``main_window``, since the progress and
  "Stop" are the page's. Ctrl+K's two commands open the page and start it.
- **The ticker list is a step per page** (``tickers_page``), so its dozen
  requests leave the worker free too. A refresh stamps every page with
  its start, and the last page prunes tickers the list no longer gives.
- **The edges:**
  - **The backfill starts two days inside** the plan's 730, counted back
    from today, as the plan counts them (``services/massive_source.py``,
    "How far back"). Until 2026-12-24 it counted from the latest session.
    On a Monday that's Friday's until 20:15, so it asked for a day the plan
    refuses (HTTP 403), and the backfill ended in an error.
  - **A session counts as completed** from 20:15 New York, when Massive's
    free plan serves the day. Until then the plan refuses it (HTTP 403),
    which stops the chain. This was 16:30 until 2026-12-23. Massive's help
    page, read that day:
    https://massive.com/knowledge-base/article/on-the-free-basic-plan-when-can-i-pull-the-previous-trading-days-data
  - **A paid plan** serves the day sooner, and waits until 20:15 here too.
    The day's bar runs to 20:00, and a stored session isn't fetched again,
    so one stored earlier would stay unfinished.
- **A failed step:**
  - **It stops the chain** when Massive is unreachable or refuses the key
    or the plan (HTTP 401, 403), or after three failures in a row.
  - **Any other** is noted, and the chain goes on.
- **The first session a fetch stores** is shown at once.
- **The Sector column** shows the SIC division, with the SIC title on
  hover.
- **Tests:** 15 in ``tests/test_market_summary.py`` and 4 in
  ``tests/test_gui_smoke.py``.

As amended (2026-12-24, D180)
-----------------------------
- **"Fetch latest" asks for 32 more frames** when they're a week old: the
  diluted shares, the diluted EPS and the net income (both tags) of five
  quarters and three years. They're what the stand-in and its check read.
- **A frame the SEC doesn't have yet** (HTTP 404) counts as empty. Early
  in a quarter some don't exist.
- **``sec_frames`` has a ``start``** (schema v24), empty for a balance.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta

from quant_hub.data.dividends import Figure

#: Massive's ticker types, grouped for the universe filter (section 4).
STOCK_TYPES = frozenset({"CS", "ADRC", "OS", "GDR", "NYRS"})
FUND_TYPES = frozenset({"ETF", "ETN", "ETV", "ETS", "FUND"})
ADR_TYPES = frozenset({"ADRC"})
STOCKS, STOCKS_AND_FUNDS, EVERYTHING = "Stocks", "Stocks and funds", "Everything"
UNIVERSES = (STOCKS, STOCKS_AND_FUNDS, EVERYTHING)
MOST_ACTIVE, GAINERS, LOSERS, DOLLAR_VOLUME = ("Most active", "Gainers", "Losers",
                                               "Dollar volume")
LISTS = (MOST_ACTIVE, GAINERS, LOSERS, DOLLAR_VOLUME)
COUNTS = (10, 25, 50, 100)
#: A share count further than this many days from the session gives no
#: market cap (section 3).
STALE_COUNT_DAYS = 400
#: The SEC's frame for cover-page shares outstanding (section 1).
SHARES_FRAME = ("dei", "EntityCommonStockSharesOutstanding", "shares")
#: The stand-in's frames, and its check's (section 3).
DILUTED_FRAME = ("us-gaap", "WeightedAverageNumberOfDilutedSharesOutstanding", "shares")
EPS_FRAME = ("us-gaap", "EarningsPerShareDiluted", "USD-per-shares")
INCOME_FRAME = ("us-gaap", "NetIncomeLoss", "USD")
INCOME_BEFORE_MINORITIES_FRAME = ("us-gaap", "ProfitLoss", "USD")
#: How many quarterly frames the market cap reads (section 3), and years.
FRAME_QUARTERS = 5
FRAME_YEARS = 3
#: EPS times diluted shares over net income must be in here (section 3).
EPS_AGREES = (0.5, 2.0)
#: Share classes priced further apart than this have no market cap (section 3).
CLASS_PRICE_RATIO = 1.5
#: A filing's figures may already count a split this many days after its
#: period: the longest a 10-K takes to be filed, with its extension (section 3).
FILING_DAYS = 100
#: Listed things a company's share count doesn't count (section 3).
NOT_SHARES = {"PFD": "a preferred", "SP": "a structured product", "WARRANT": "a warrant",
              "RIGHT": "a right", "ETN": "an exchange-traded note"}
#: What a stand-in's or a two-class cap is marked with.
DILUTED_MARK = "diluted shares"
#: Among one company's several tickers, a name like these isn't a share class.
_NOT_A_CLASS = re.compile(
    r"\b(?:notes?|debentures?|bonds?|preferred|preference|depositary|depository)\b"
    r"|\d\s*%", re.IGNORECASE)


@dataclass(frozen=True)
class DayRow:
    """One ticker's session from the market summary, as traded."""

    ticker: str
    open: float
    high: float
    low: float
    close: float
    volume: float
    vwap: float | None = None
    trades: int | None = None


@dataclass(frozen=True)
class Split:
    """A split as Massive gives it: from ``split_from`` shares to
    ``split_to``, in effect from ``executed`` (section 2)."""

    ticker: str
    executed: date
    split_from: float
    split_to: float
    kind: str = "forward_split"


@dataclass(frozen=True)
class TickerInfo:
    """A ticker from Massive's list: name, type, primary exchange, CIK."""

    ticker: str
    name: str
    type: str = ""
    exchange: str = ""
    cik: int | None = None


@dataclass(frozen=True, slots=True)
class FrameFact:
    """A filer's fact in an SEC frame, the last filed for its period: a
    share count, or one of the Screener's figures (``data/screen.py``)."""

    cik: int
    end: date
    value: float
    accession: str = ""
    entity: str = ""
    period: str = ""                 # the frame's name, "CY2026Q3I"
    start: date | None = None        # None for a balance

    @property
    def days(self) -> int:
        """The period's length as D135 counts it; 0 for a balance."""
        return 0 if self.start is None else (self.end - self.start).days


@dataclass(frozen=True)
class MarketCap(Figure):
    """A market cap or why there's none, with its marks ("diluted
    shares", "2 classes") and its count's date."""

    marks: tuple[str, ...] = ()
    counted: date | None = None


def frame_period(year: int, quarter: int) -> str:
    """The SEC's name for a quarter's instant frame: "CY2026Q3I"."""
    if not 1 <= quarter <= 4:
        raise ValueError("a quarter is 1 to 4")
    return f"CY{year}Q{quarter}I"


def recent_periods(today: date, quarters: int = FRAME_QUARTERS) -> list[str]:
    """The quarter ``today`` is in and the ``quarters`` − 1 before it,
    latest first (section 3)."""
    year, quarter = today.year, (today.month - 1) // 3 + 1
    periods = []
    for _ in range(quarters):
        periods.append(frame_period(year, quarter))
        year, quarter = (year, quarter - 1) if quarter > 1 else (year - 1, 4)
    return periods


def flow_periods(today: date, quarters: int, years: int) -> list[str]:
    """The names of a flow's frames: the ``quarters`` up to the one
    ``today`` is in, then the ``years`` up to this one, latest first."""
    return [p.removesuffix("I") for p in recent_periods(today, quarters)] + [
        f"CY{today.year - n}" for n in range(years)]


def cap_frames(today: date) -> list[tuple[str, str, str, str]]:
    """The frames the market cap reads (section 3), as (taxonomy, concept,
    unit, period): the cover counts, then the stand-in's and its check's."""
    flows = flow_periods(today, FRAME_QUARTERS, FRAME_YEARS)
    return ([(*SHARES_FRAME, p) for p in recent_periods(today, FRAME_QUARTERS)]
            + [(*frame, p) for frame in (DILUTED_FRAME, EPS_FRAME, INCOME_FRAME,
                                         INCOME_BEFORE_MINORITIES_FRAME) for p in flows])


def frame_facts(doc: Mapping, period: str = "") -> list[FrameFact]:
    """An SEC frame's rows; malformed rows are skipped."""
    facts = []
    for row in doc.get("data") or []:
        try:
            start = row.get("start")
            facts.append(FrameFact(int(row["cik"]), date.fromisoformat(row["end"]),
                                   float(row["val"]), str(row.get("accn") or ""),
                                   str(row.get("entityName") or ""),
                                   period or str(doc.get("ccp") or ""),
                                   date.fromisoformat(start) if start else None))
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
    return facts


# ------------------------------------------------ section 3, the share counts
def by_filer(facts: Iterable[FrameFact]) -> dict[int, tuple[FrameFact, ...]]:
    """Each filer's facts, oldest first (by end, then by the frame)."""
    found: dict[int, list[FrameFact]] = defaultdict(list)
    for f in facts:
        found[f.cik].append(f)
    return {cik: tuple(sorted(fs, key=lambda f: (f.end, f.period))) for cik, fs in found.items()}


def count_for(counts: Sequence[FrameFact], day: date) -> FrameFact | None:
    """The count a session on ``day`` uses, from one filer's, oldest first:
    the newest dated on or before it, else the first after (section 3). A
    cover page that says zero shares is a blank, not a count."""
    counts = [c for c in counts if c.value > 0]
    before = [c for c in counts if c.end <= day]
    return before[-1] if before else (counts[0] if counts else None)


def checked_diluted(shares: Iterable[FrameFact], eps: Iterable[FrameFact],
                    income: Iterable[FrameFact], income_before_minorities: Iterable[FrameFact]
                    ) -> tuple[dict[int, tuple[FrameFact, ...]], dict[int, str]]:
    """Each filer's diluted counts that agree with the EPS and the net
    income of the same period (section 3), oldest first; and for a filer
    with none, why."""
    def by_period(facts: Iterable[FrameFact]) -> dict[tuple, float]:
        return {(f.cik, f.start, f.end): f.value for f in facts}

    earned = by_period(eps)
    profit = by_period(income_before_minorities) | by_period(income)
    kept: dict[int, list[FrameFact]] = defaultdict(list)
    why: dict[int, str] = {}
    for f in shares:
        key = (f.cik, f.start, f.end)
        if f.value <= 0 or f.start is None:
            continue
        if key not in earned or not profit.get(key):
            why.setdefault(f.cik, "its diluted shares can't be checked: the frames have no EPS "
                                  "and net income beside them")
        elif EPS_AGREES[0] <= earned[key] * f.value / profit[key] <= EPS_AGREES[1]:
            kept[f.cik].append(f)
        else:
            why[f.cik] = "its diluted shares don't agree with its EPS and net income"
    return by_filer(f for fs in kept.values() for f in fs), {
        cik: text for cik, text in why.items() if cik not in kept}


def named_as_other(name: str) -> bool:
    """Whether a ticker's name says it's a note, a bond, a preferred or a
    depositary share, not a share class (section 3). Only asked among one
    company's several tickers."""
    return _NOT_A_CLASS.search(name) is not None


def share_classes(tickers: Mapping[str, TickerInfo]
                  ) -> tuple[dict[int, tuple[str, ...]], frozenset[str]]:
    """Each filer's share classes, by ticker, and the tickers that are its
    notes and preferreds (section 3)."""
    listed: dict[int, list[TickerInfo]] = defaultdict(list)
    funds = set()                        # a trust typed as a fund lists notes of its own too
    for info in tickers.values():
        if info.cik is not None and info.type in STOCK_TYPES:
            listed[info.cik].append(info)
        elif info.cik is not None and info.type not in NOT_SHARES:
            funds.add(info.cik)
    classes, others = {}, set()
    for cik, infos in listed.items():
        # An ADR's "depositary" is its ordinary shares', and it has its own reason.
        other = {i.ticker for i in infos if named_as_other(i.name)
                 and i.type not in ADR_TYPES} if len(infos) > 1 or cik in funds else set()
        classes[cik] = tuple(sorted(i.ticker for i in infos if i.ticker not in other))
        others |= other
    return classes, frozenset(others)


def own_ciks(tickers: Mapping[str, TickerInfo], registry: Mapping[str, int]
             ) -> dict[str, TickerInfo]:
    """The ticker list with each stock on its own company's CIK (section 3).

    ``registry`` is the SEC's company map, by Massive's tickers. Only a
    stock whose CIK the map gives to another listed stock, and not to it,
    is moved: elsewhere the two lists differ over one business's filers."""
    owners = {info.cik for info in tickers.values() if info.cik is not None
              and info.type in STOCK_TYPES and registry.get(info.ticker) == info.cik}
    return {ticker: replace(info, cik=registry.get(ticker))
            if (info.type in STOCK_TYPES and info.cik in owners
                and registry.get(ticker) != info.cik and not named_as_other(info.name)) else info
            for ticker, info in tickers.items()}


def not_its_shares(tickers: Mapping[str, TickerInfo], registry: Mapping[str, int]
                   ) -> dict[str, str]:
    """Why its CIK's share count isn't of this ticker's own shares, for
    each one outside ``STOCK_TYPES`` that has a CIK (section 3)."""
    listed: dict[int, int] = defaultdict(int)
    for info in tickers.values():
        if info.cik is not None and info.type not in NOT_SHARES and not named_as_other(info.name):
            listed[info.cik] += 1
    why = {}
    for ticker, info in tickers.items():
        if info.cik is None or info.type in STOCK_TYPES:
            continue
        others = listed[info.cik] - (not named_as_other(info.name))
        if info.type in NOT_SHARES:
            why[ticker] = f"{NOT_SHARES[info.type]}: the SEC's count is of the company's shares"
        elif others:
            why[ticker] = (f"its CIK has {others} other ticker{'s' * (others > 1)}, so the SEC's "
                           "count may not be this one's")
        elif not registry:
            why[ticker] = ("the SEC's company map isn't stored, so nothing confirms that its CIK "
                           "is its own")
        elif registry.get(ticker) != info.cik:
            why[ticker] = ("the SEC's company map doesn't give it this CIK, so the count may be "
                           "another company's")
    return why


# ------------------------------------------------------------- section 2
def split_factor(splits: Iterable[Split], after: date, through: date) -> float:
    """The product of from/to over splits executed after ``after``, up to
    and including ``through``: the factor that puts a price from
    ``after`` on ``through``'s scale (section 2)."""
    factor = 1.0
    for s in splits:
        if after < s.executed <= through and s.split_to > 0:
            factor *= s.split_from / s.split_to
    return factor


@dataclass(frozen=True)
class Change:
    """A session's change from the previous close on its scale."""

    value: float | None
    pct: float | None
    previous: float | None       # the previous close, scaled
    note: str


def change(close: float, previous: float | None, previous_day: date | None, day: date,
           splits: Sequence[Split] = ()) -> Change:
    """Δ and Δ% from the previous session's close, scaled across any split
    executed after it up to ``day`` (section 2)."""
    if previous_day is None:
        return Change(None, None, None, "no previous session stored")
    if previous is None or not previous > 0:
        return Change(None, None, None, f"no close on {previous_day}: a new listing, or no "
                                        "trades that day")
    factor = split_factor(splits, previous_day, day)
    scaled = previous * factor
    note = f"from {previous:,.4g} on {previous_day}"
    if factor != 1.0:
        moved = [s for s in splits if previous_day < s.executed <= day]
        note += "; " + ", ".join(f"{s.split_to:g}-for-{s.split_from:g} split on {s.executed}"
                                 for s in moved) + f", so {scaled:,.4g} on today's scale"
    return Change(close - scaled, close / scaled - 1.0, scaled, note)


# ------------------------------------------------------------- section 3
def dollar_volume(row: DayRow) -> float:
    """VWAP × volume, or close × volume without a VWAP (section 3)."""
    return (row.vwap if row.vwap is not None else row.close) * row.volume


def _unusable(count: FrameFact, day: date, splits: Sequence[Split]) -> str:
    """Why a count can't price the session: too far from it, or a reverse
    split between them (section 3). "" when it can."""
    age = (day - count.end).days
    if abs(age) > STALE_COUNT_DAYS:
        return (f"the latest count is from {count.end}, {age} days before" if age > 0 else
                f"the first count is from {count.end}, {-age} days after")
    first, last = sorted((count.end, day))
    reverse = [s for s in splits if first < s.executed <= last and s.split_from > s.split_to]
    if reverse:
        s = reverse[-1]
        return (f"a {s.split_to:g}-for-{s.split_from:g} reverse split on {s.executed} came "
                f"between the count's date, {count.end}, and this session: the shares issued "
                "around it aren't in the count")
    return ""


def _either_scale(diluted: FrameFact, day: date, splits: Sequence[Split]) -> str:
    """Why a stand-in's scale isn't known: a forward split so soon after its
    period that the filing may already count it, or any split before a later
    year's filing of it (section 3). "" when it is."""
    first_filed = diluted.end + timedelta(days=FILING_DAYS)
    year = accession_year(diluted.accession)
    if year is not None and year > first_filed.year:
        since = [s for s in splits if diluted.end < s.executed <= date(year, 12, 31)]
        return "" if not since else (
            f"the period to {diluted.end} was filed again in {year}, so the filing may already "
            f"count the {since[0].split_to:g}-for-{since[0].split_from:g} split on "
            f"{since[0].executed}")
    last = min(max(day, diluted.end), first_filed)
    soon = [s for s in splits if diluted.end < s.executed <= last and s.split_to > s.split_from]
    return "" if not soon else (
        f"a {soon[0].split_to:g}-for-{soon[0].split_from:g} split on {soon[0].executed} came "
        f"soon after their period, to {diluted.end}, so the filing may already count it")


def accession_year(accession: str) -> int | None:
    """The year in an SEC accession number, 0000789019-26-000012's 2026."""
    parts = accession.split("-")
    if len(parts) != 3 or len(parts[1]) != 2 or not parts[1].isdigit():
        return None
    year = int(parts[1])
    return year + (1900 if year >= 90 else 2000)


def market_cap(close: float, day: date, info: TickerInfo | None, count: FrameFact | None,
               splits: Sequence[Split] = (), classes: Mapping[str, float | None] | None = None,
               diluted: FrameFact | None = None, no_diluted: str = "", other: bool = False,
               not_shares: str = "") -> MarketCap:
    """The close times the filer's count on the session's scale, or why
    not (section 3).

    ``count`` is the cover page's and ``diluted`` the checked stand-in
    (``no_diluted`` says why there's none). ``classes`` are the closes in
    the session of the filer's share classes, by ticker, None for one that
    didn't trade. ``other`` marks a listed note or preferred, and
    ``not_shares`` is ``not_its_shares``' reason."""
    classes = classes or {}
    if info is None:
        return MarketCap(None, "not in the stored ticker list")
    if info.type in ADR_TYPES:
        return MarketCap(None, "an ADR: the SEC's count is of ordinary shares, and the ADS "
                               "ratio isn't in the data")
    if info.cik is None:
        return MarketCap(None, "no CIK of its own in the ticker list")
    if not_shares:
        return MarketCap(None, not_shares)
    if other:
        return MarketCap(None, "a listed note or preferred, by its name: not one of the "
                               "company's shares")
    missing = "no cover-page count in the last five quarters' frames"
    marks: tuple[str, ...] = ()
    if len(classes) > 1:
        untraded = sorted(t for t, c in classes.items() if c is None or not c > 0)
        if untraded:
            return MarketCap(None, f"the filer lists {len(classes)} share classes, and "
                                   f"{', '.join(untraded)} didn't trade in the session, so "
                                   "their prices can't be compared")
        apart = max(classes.values()) / min(classes.values())
        if apart > CLASS_PRICE_RATIO:
            return MarketCap(None, f"the filer lists {len(classes)} share classes priced "
                                   f"{apart:,.1f} times apart: one share isn't worth one share")
        count = None                       # it may be one class or all of them
        missing = (f"the filer lists {len(classes)} share classes, and its cover page's count "
                   "may be one or all")
        marks = (f"{len(classes)} classes",)
    if count is not None:
        problem = _unusable(count, day, splits)
        if not problem:
            return _cap(close, day, count, splits, "cover page", marks)
        missing = problem
    if diluted is None:
        return MarketCap(None, f"{missing}; " + (
            no_diluted or "the frames have no diluted shares to stand in for it either"))
    problem = _unusable(diluted, day, splits) or _either_scale(diluted, day, splits)
    if problem:
        return MarketCap(None, f"{missing}; the diluted shares can't stand in: {problem}")
    return _cap(close, day, diluted, splits, "weighted-average diluted, a stand-in for the "
                "cover page's count: the quarter or year to", (*marks, DILUTED_MARK))


def _cap(close: float, day: date, count: FrameFact, splits: Sequence[Split], source: str,
         marks: tuple[str, ...]) -> MarketCap:
    factor = (1.0 / split_factor(splits, count.end, day) if count.end <= day
              else split_factor(splits, day, count.end))
    shares = count.value * factor
    where = f"{source}, {count.end}" if source == "cover page" else f"{source} {count.end}"
    note = f"{close:,.2f} × {shares:,.0f} shares ({where}"
    note += ")" if factor == 1.0 else f", scaled across a split by {factor:g})"
    if len(marks) > 1:
        note += "; the whole company's, on each class"
    return MarketCap(close * shares, note, marks, count.end)


# ------------------------------------------------------------- section 4
def group_of(kind: str) -> str:
    """A Massive type's group: "stock", "fund" or "other"."""
    if kind in STOCK_TYPES:
        return "stock"
    if kind in FUND_TYPES:
        return "fund"
    return "other"


def in_universe(kind: str, universe: str) -> bool:
    if universe == EVERYTHING:
        return True
    group = group_of(kind)
    return group == "stock" or (universe == STOCKS_AND_FUNDS and group == "fund")


@dataclass(frozen=True)
class Mover:
    """One row of the lists, with everything they show."""

    row: DayRow
    name: str
    kind: str
    change: Change
    dollar_volume: float
    cap: MarketCap
    cik: int | None = None
    other: bool = False              # a listed note or preferred (section 3)

    @property
    def ticker(self) -> str:
        return self.row.ticker


@dataclass(frozen=True)
class Session:
    """What one session's lists are built from (the service reads it)."""

    day: date
    previous_day: date | None
    rows: tuple[DayRow, ...] = field(repr=False)
    previous_closes: Mapping[str, float] = field(repr=False, default_factory=dict)
    tickers: Mapping[str, TickerInfo] = field(repr=False, default_factory=dict)
    counts: Mapping[int, FrameFact] = field(repr=False, default_factory=dict)
    splits: Mapping[str, tuple[Split, ...]] = field(repr=False, default_factory=dict)
    diluted: Mapping[int, FrameFact] = field(repr=False, default_factory=dict)
    no_diluted: Mapping[int, str] = field(repr=False, default_factory=dict)
    registry: Mapping[str, int] = field(repr=False, default_factory=dict)   # the SEC's map


def annotate(session: Session) -> list[Mover]:
    """Every row with its change, dollar volume and market cap (sections
    2 and 3), in the rows' order."""
    tickers = own_ciks(session.tickers, session.registry)
    not_shares = not_its_shares(tickers, session.registry)
    classes, others = share_classes(tickers)
    closes = {row.ticker: row.close for row in session.rows}
    out = []
    for row in session.rows:
        info = tickers.get(row.ticker)
        splits = session.splits.get(row.ticker, ())
        cik = info.cik if info is not None else None
        out.append(Mover(
            row, info.name if info is not None else "", info.type if info is not None else "",
            change(row.close, session.previous_closes.get(row.ticker), session.previous_day,
                   session.day, splits),
            dollar_volume(row),
            market_cap(row.close, session.day, info, session.counts.get(cik), splits,
                       {t: closes.get(t) for t in classes.get(cik, ())}
                       if info is not None and info.type in STOCK_TYPES else None,
                       session.diluted.get(cik), session.no_diluted.get(cik, ""),
                       row.ticker in others, not_shares.get(row.ticker, "")),
            cik, row.ticker in others))
    return out


def rank(movers: Iterable[Mover], which: str, count: int = 25, universe: str = STOCKS,
         min_cap: float | None = None, max_cap: float | None = None) -> list[Mover]:
    """The top ``count`` by ``which`` after the filters (section 4). A
    row with no market cap fails any cap filter; gainers and losers leave
    out rows with no change."""
    if which not in LISTS:
        raise ValueError(f"the list is one of {LISTS}, not {which!r}")
    if universe not in UNIVERSES:
        raise ValueError(f"the universe is one of {UNIVERSES}, not {universe!r}")

    def kept(m: Mover) -> bool:
        if not in_universe(m.kind, universe):
            return False
        if min_cap is not None or max_cap is not None:
            if m.cap.value is None:
                return False
            if min_cap is not None and m.cap.value < min_cap:
                return False
            if max_cap is not None and m.cap.value > max_cap:
                return False
        return which not in (GAINERS, LOSERS) or m.change.pct is not None

    def key(m: Mover) -> tuple:
        """The list's measure, then the larger dollar volume, then the ticker."""
        measure = {MOST_ACTIVE: -m.row.volume, DOLLAR_VOLUME: -m.dollar_volume,
                   GAINERS: -(m.change.pct or 0.0), LOSERS: m.change.pct or 0.0}[which]
        return measure, -m.dollar_volume, m.ticker

    return sorted((m for m in movers if kept(m)), key=key)[:count]


# ------------------------------------------------------------- section 5
#: The SIC divisions, by the code's range (the SEC's SIC manual).
SIC_DIVISIONS = ((100, 999, "Agriculture"), (1000, 1499, "Mining"),
                 (1500, 1799, "Construction"), (2000, 3999, "Manufacturing"),
                 (4000, 4999, "Transportation & utilities"), (5000, 5199, "Wholesale trade"),
                 (5200, 5999, "Retail trade"), (6000, 6799, "Finance"),
                 (7000, 8999, "Services"), (9100, 9729, "Public administration"),
                 (9900, 9999, "Nonclassifiable"))


def sic_division(code: str) -> str:
    """A SIC code's division ("7372" is Services), or "" if it has none."""
    try:
        number = int(code)
    except (TypeError, ValueError):
        return ""
    return next((name for low, high, name in SIC_DIVISIONS if low <= number <= high), "")


#: The SIC major groups, by the code's first two digits (the SIC manual).
SIC_GROUPS = {
    1: "Crops", 2: "Livestock", 7: "Agricultural services", 8: "Forestry",
    9: "Fishing and hunting", 10: "Metal mining", 12: "Coal mining", 13: "Oil and gas extraction",
    14: "Nonmetallic minerals", 15: "Building construction", 16: "Heavy construction",
    17: "Special trade contractors", 20: "Food products", 21: "Tobacco products",
    22: "Textile mill products", 23: "Apparel", 24: "Lumber and wood products",
    25: "Furniture and fixtures", 26: "Paper products", 27: "Printing and publishing",
    28: "Chemicals and drugs", 29: "Petroleum refining", 30: "Rubber and plastics",
    31: "Leather products", 32: "Stone, clay and glass", 33: "Primary metals",
    34: "Fabricated metals", 35: "Industrial machinery and computers",
    36: "Electronics", 37: "Transportation equipment", 38: "Instruments",
    39: "Miscellaneous manufacturing", 40: "Railroads", 41: "Passenger transit",
    42: "Trucking and warehousing", 43: "Postal service", 44: "Water transportation",
    45: "Air transportation", 46: "Pipelines", 47: "Transportation services",
    48: "Communications", 49: "Electric, gas and sanitary services", 50: "Wholesale, durable goods",
    51: "Wholesale, nondurable goods", 52: "Building materials stores",
    53: "General merchandise stores", 54: "Food stores", 55: "Auto dealers and gas stations",
    56: "Apparel stores", 57: "Home furnishings stores", 58: "Restaurants",
    59: "Miscellaneous retail", 60: "Banks", 61: "Nondepository credit",
    62: "Securities brokers", 63: "Insurance carriers", 64: "Insurance agents",
    65: "Real estate", 67: "Holding and investment offices", 70: "Hotels and lodging",
    72: "Personal services", 73: "Business services and software", 75: "Auto repair and parking",
    76: "Miscellaneous repair", 78: "Motion pictures", 79: "Amusement and recreation",
    80: "Health services", 81: "Legal services", 82: "Educational services",
    83: "Social services", 84: "Museums and gardens", 86: "Membership organizations",
    87: "Engineering and management services", 88: "Private households",
    89: "Services not elsewhere classified", 99: "Nonclassifiable establishments"}


def sic_group(code: str) -> str:
    """A SIC code's major group ("7372" is Business services and software),
    or "" if it has none."""
    try:
        return SIC_GROUPS.get(int(code) // 100, "")
    except (TypeError, ValueError):
        return ""
