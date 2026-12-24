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
  latest cover-page count, on date :math:`d`, from the last five quarterly
  frames. A 10-K-only filer, such as a foreign company filing a 20-F,
  appears once a year. It's put on the session's scale:

  .. math::

     \tilde N = N \prod_{s:\; d < e_s \le t} \frac{\text{to}_s}{\text{from}_s}.

- **No market cap** (with the reason on hover) when:
  - the ticker has no CIK, or its filer has no count in five quarters;
  - **it's an ADR** (``ADRC``): the count is of ordinary shares, not
    ADSs, and the ratio between them isn't in the data;
  - **one CIK lists several tickers of a stock type** (share classes,
    FOXA and FOX): the count may be one class or all of them;
  - **the count is over 400 days old.**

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
    7 days, splits since 30 days before the last stored, and the SEC
    frames after 7 days. The ticker list is 12 Massive calls, about 2.5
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
  ``Split``, ``TickerInfo``, ``ShareCount``; ``split_factor``,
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
  classes and counts over 400 days old.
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
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date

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
#: A share count older than this many days gives no market cap (section 3).
STALE_COUNT_DAYS = 400
#: The SEC's frame for cover-page shares outstanding (section 1).
SHARES_FRAME = ("dei", "EntityCommonStockSharesOutstanding", "shares")
#: How many quarterly frames the market cap reads (section 3).
FRAME_QUARTERS = 5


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


@dataclass(frozen=True)
class ShareCount:
    """A filer's cover-page shares outstanding from an SEC frame."""

    cik: int
    end: date
    value: float
    accession: str = ""
    entity: str = ""
    period: str = ""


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


def share_counts(doc: Mapping, period: str = "") -> list[ShareCount]:
    """An SEC frame's rows as share counts; malformed rows are skipped."""
    counts = []
    for row in doc.get("data") or []:
        try:
            counts.append(ShareCount(int(row["cik"]), date.fromisoformat(row["end"]),
                                     float(row["val"]), str(row.get("accn") or ""),
                                     str(row.get("entityName") or ""),
                                     period or str(doc.get("ccp") or "")))
        except (KeyError, TypeError, ValueError):
            continue
    return counts


def latest_counts(counts: Iterable[ShareCount]) -> dict[int, ShareCount]:
    """Each filer's latest count (the latest date, then the latest frame)."""
    best: dict[int, ShareCount] = {}
    for c in counts:
        held = best.get(c.cik)
        if held is None or (c.end, c.period) > (held.end, held.period):
            best[c.cik] = c
    return best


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


def market_cap(close: float, day: date, info: TickerInfo | None, count: ShareCount | None,
               splits: Sequence[Split] = (), classes: int = 1) -> Figure:
    """The close times the filer's count on the session's scale, or why
    not (section 3)."""
    if info is None:
        return Figure(None, "not in the stored ticker list")
    if info.type in ADR_TYPES:
        return Figure(None, "an ADR: the SEC's count is of ordinary shares, and the ADS ratio "
                            "isn't in the data")
    if info.cik is None:
        return Figure(None, "no CIK in the ticker list")
    if classes > 1:
        return Figure(None, f"the filer lists {classes} share classes; its count may be one "
                            "class or all")
    if count is None:
        return Figure(None, "no cover-page count in the last five quarters' frames")
    age = (day - count.end).days
    if age > STALE_COUNT_DAYS:
        return Figure(None, f"the latest count is from {count.end}, {age} days before")
    factor = 1.0 / split_factor(splits, count.end, day)
    shares = count.value * factor
    note = f"{close:,.2f} × {shares:,.0f} shares (cover page, {count.end}"
    note += ")" if factor == 1.0 else f", scaled across a split by {factor:g})"
    return Figure(close * shares, note)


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
    cap: Figure
    cik: int | None = None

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
    counts: Mapping[int, ShareCount] = field(repr=False, default_factory=dict)
    splits: Mapping[str, tuple[Split, ...]] = field(repr=False, default_factory=dict)


def annotate(session: Session) -> list[Mover]:
    """Every row with its change, dollar volume and market cap (sections
    2 and 3), in the rows' order."""
    classes = Counter(info.cik for info in session.tickers.values()
                      if info.cik is not None and info.type in STOCK_TYPES)
    out = []
    for row in session.rows:
        info = session.tickers.get(row.ticker)
        splits = session.splits.get(row.ticker, ())
        cik = info.cik if info is not None else None
        out.append(Mover(
            row, info.name if info is not None else "", info.type if info is not None else "",
            change(row.close, session.previous_closes.get(row.ticker), session.previous_day,
                   session.day, splits),
            dollar_volume(row),
            market_cap(row.close, session.day, info,
                       session.counts.get(cik) if cik is not None else None, splits,
                       classes.get(cik, 0) if info is not None and info.type in STOCK_TYPES
                       else 1),
            cik))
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
