r"""The Screener's figures: every listed company's size, valuation and growth (EQS).

**Status: designed in** ``docs/godel-eqs-design.md`` **(D175), and built:**
the data as EQSa (D180), the page as EQSb (D181, ``gui/pages/screener.py``),
the second way to twelve months of cash flow (D182, section 4), and its
second tag (D186, section 4).

This module holds the pure parts: twelve trailing months from the SEC's
frames, the check on a year's net income, the ratios, what's hidden or
flagged, and the filters. The market cap is ``data/market_summary.py``'s,
shared with Movers and the Heatmap. ``services/screener.py`` gathers and
fetches, and ``data/screen_export.py`` writes a screen out.

1. Twelve trailing months
-------------------------
Let :math:`Y` be a flow's figure for the last completed fiscal year,
:math:`Q_1 \dots Q_k` the quarters reported since (:math:`0 \le k \le 3`),
and :math:`Q'_1 \dots Q'_4` the quarters of the year :math:`Y` covers. Then

.. math:: T = Y + \sum_{j=1}^{k} (Q_j - Q'_j).

**Why:** :math:`Y = Q'_1 + Q'_2 + Q'_3 + Q'_4`. Taking out the first
:math:`k` and adding the new ones leaves
:math:`Q'_{k+1} + \dots + Q'_4 + Q_1 + \dots + Q_k`, the last four quarters.
The fourth quarter is never needed by itself, and it's rarely filed alone.
D135's route, :math:`Q'_4 = Y - Q'_1 - Q'_2 - Q'_3` and four quarters
summed, gives the same number from more figures.

**The order tried,** at the company's newest period end :math:`E`:

1. a fiscal year ending at :math:`E`: its figure;
2. four consecutive quarters ending at :math:`E`: their sum;
3. the sum above;
4. otherwise it's missing, naming the piece that isn't there.

**Periods are matched by their dates,** never by a frame's name. A frame
holds, for each filer, the last-filed fact that fits a calendar period
best, so a fiscal quarter can sit in a neighbour's frame, and stubs get in.

- **A quarter** is 80 to 100 days and **a year** 350 to 380, D135's bounds.
  Nothing else is summed.
- **Two periods join** when one starts within 4 days of the day after the
  other ends, which allows for 52- and 53-week calendars.
- :math:`Q'_1` **starts with** :math:`Y`, by the same 4 days, and each later
  :math:`Q'_j` joins the one before.

**What it assumes:** :math:`Y` and the :math:`Q'_j` are on one accounting
basis. A frame has no filing dates, so a year restated since its 10-K can't
be seen: :math:`T` is then off by the year's restatement (measured: 67 of
68 sampled revenues within 1%).

2. One tag for all the pieces
-----------------------------
Each figure has a list of tags (``data/statements.py``'s, less the two dead
ones). The first tag that gives all of :math:`T` wins. Pieces of two tags
are never added: when only that would give a value, the reason says the tag
changed.

3. Whose net income is it?
--------------------------
A frame keeps the last-filed fact, and a proxy statement carries the year's
net income after the 10-K does, sometimes a thousand or a million times
off. So a year's ``NetIncomeLoss`` :math:`I` is used only when either holds:

1. **it's the annual report's:** its accession number is the one behind the
   year's cash flow, revenue or ``ProfitLoss``. A proxy can carry
   ``ProfitLoss`` too, so on its word alone EPS must not disagree;
2. **it agrees with EPS.** With :math:`e` the year's diluted EPS and
   :math:`N` its diluted shares, both the 10-K's,

   .. math:: |I - eN| \le 0.03\,|eN| + 0.005\,N,

   the last term being half a cent a share, the EPS's rounding.

Otherwise P/E waits for the company's own 10-K and 10-Q figures, the
second fetch. A year of ``ProfitLoss`` can't be set against EPS, which is
after minority interests. So a P/E that rests on one whose accession number
isn't the cash flow's or revenue's is marked to check.

4. The company's own figures
----------------------------
Most 10-Qs report cash flow for the year to date, which fits no frame. So
the cash flow the frames can't settle, and the net income refused above,
come from the company's own facts. ``data/statements.py`` turns them into
quarters and sums four, with its restatement check, as Financials does.
They're asked for once per period end: again when the frames show a newer
one. Until then the ratio stands on the older figures, and the row says
how far they run.

**The second way, for cash flow only** (D182). Four quarters need every
year-to-date figure of both years, and the restatement check can refuse one
over a small revision. Three figures can do instead. Let
:math:`Y` be the last fiscal year, :math:`U` this year to date, ending at
:math:`E`, and :math:`U'` the same months a year before. Then

.. math:: T = Y + U - U' .

*Why it's twelve months:* :math:`Y` runs from :math:`S` to :math:`S_1`, and
:math:`U'` from :math:`S` to :math:`E'`. So :math:`R = Y - U'` is the rest of
last year, the day after :math:`E'` to :math:`S_1`. :math:`U` starts the day
after :math:`S_1` and ends at :math:`E`. The two join, and :math:`T = R + U`
runs from the day after :math:`E'` to :math:`E`.

*Which is used:* the way that reaches the newest day. One missing half year
can stop the four quarters months before this one. When both end on the same
day it's the four quarters, so the figure is Financials' own. A sum refused
below leaves the older figure, and the row says how far that runs.

*What must line up,* or there's no figure:

- :math:`E` is the newest period end in the filings, so an older sum never
  stands in for a newer one that can't be made;
- :math:`U` starts the day after :math:`S_1` and :math:`U'` starts with
  :math:`Y`, each within the 4 days of section 1;
- :math:`E - E'` is 350 to 380 days. A 53rd week is inside that, and counts
  as it does in a fiscal year. Quarters can have any length: 12 and 16
  weeks, which D135's bounds refuse, are fine here;
- **a changed fiscal year end** works while the new year starts where a full
  one ended. After a stub period no year ends where :math:`U` starts, so
  there's no figure until the first full year.

*What a restatement does.* The latest version of each figure is used.
:math:`U'` is printed again beside :math:`U`, but :math:`Y` only in the next
annual report. So when :math:`U'` is revised by :math:`\delta`, :math:`Y`'s
own revision :math:`\eta` isn't known yet, and :math:`T` is off by exactly
:math:`\eta`:

- cash moved between the year's own quarters: :math:`\eta = 0`, and
  :math:`T` is exact;
- the rest of the year didn't change: :math:`\eta = \delta`;
- anything between: the error is at most :math:`|\delta|`.

Either figure can be the revised one, or both in step, so the doubt is how
far the rest of the year has moved since the two were last on one basis,

.. math:: B = |(Y - U') - (Y_0 - U'_0)| ,

with :math:`U'_0` as it stood when :math:`Y`'s value was first filed, and
:math:`Y_0` the first year filed on or after that :math:`U'_0`. With only
:math:`U'` revised, :math:`B = |\delta|`. **It's a bound only while**
:math:`\eta` **is between 0 and** :math:`\delta`: a revision that reaches
further into the year than its first months can exceed it.

*The limits,* set on 10,891 past sums of 2,744 companies, each against the
same sum once the next annual report had revised the year (2026-12-24):

====================  ======  ===========  ============  ==============
B, as a share of |T|    sums  over 1% off  over 10% off  so the figure
====================  ======  ===========  ============  ==============
nothing revised       10,161         1.1%          0.7%  is shown
to 1%                    262         6.5%          2.7%  is shown
1% to 10%                110        24.5%          4.5%  is marked
over 10%                 155        40.0%         37.4%  is refused
no version to check      203         5.4%          3.0%  is marked
====================  ======  ===========  ============  ==============

The error stayed within :math:`B` for 78% of the 527 revised sums. The last
row is a company whose :math:`U'` was first filed after :math:`Y`, as in its
first year of 10-Qs: there's nothing to compare, so the page says to check it.
The first row is what no check can see, a year revised without warning.

**The second tag, for cash flow only** (D186). Some companies file the cash
flow of continuing operations under a tag of its own,
``NetCashProvidedByUsedInOperatingActivitiesContinuingOperations``, and no
total, or one in some reports only. With :math:`C` its twelve months and :math:`D` the discontinued
operations',

.. math:: T = C + D ,

and the figure used is :math:`C`. :math:`D` has a third tag, and adding it
would be adding two tags' figures, which section 2 rules out.

- *When:* only where the first tag gives nothing to show: no twelve months
  either way, or none to within 400 days, as when a company changed tags. It
  never replaces a figure that's shown, not even an older one.
- *How:* the same two ways, on the second tag's figures alone. A :math:`Y` of
  one tag less a :math:`U'` of the other would be off by :math:`D`'s part of
  it, so the two are never added (section 2).
- *Who is asked for it:* a company whose first tag was asked for and didn't
  settle it, and one without a quarter or a year of the first tag in the
  frames. Both ways need one or the other, so asking for the first would be
  a request for nothing.
- *How far off it is:* of the 44 companies this gave a P/CF (2026-12-24),
  :math:`|D|` was over 1% of :math:`|C|` for 23 in their last fiscal year,
  and over 10% for 15. So Notes says "P/CF: continuing operations", and the
  hover text and the JSON say what's left out. It isn't marked "check": the
  figure isn't in doubt, it covers less. While :math:`D > 0`, P/CF reads
  higher than it would on the total.

5. The ratios
-------------
With :math:`M` the market cap: P/E is :math:`M` over net income, P/S over
revenue, P/B over equity, P/CF over operating cash flow (never a price over
a summed EPS). Growth is :math:`T / T_{-1} - 1`, where :math:`T_{-1}` is the
same tag's twelve months to a year before :math:`E`, and is positive.

- **A zero or negative denominator is "n/m",** and fails any filter.
- **Banks and lenders** (SIC 6000 to 6199) have no P/S or P/CF: their
  revenue tag is mostly fees, and their cash flow moves with their loans.
- **Figures over 400 days old** are hidden, and over 140 days marked.
- **Marked "check":** a P/E under 2, a P/S under 0.05 or a P/B under 0.1,
  and a P/CF whose cash flow is in doubt (section 4). Sorting by cheapness
  brings every data error to the top.
- **Equity** is the balance at :math:`E`, else the newest before it.

6. The filters
--------------
Each range includes its bounds. **A missing value fails a filter on it,**
and ``Selection.missing`` counts, by reason, the names that failed for that
alone. "n/m" fails too, but as an answer, not a gap. Missing values and
"n/m" sort last, whichever way.

**It shows what's known today.** The figures weren't known at their period
ends, they've been revised since, and the names delisted since are gone. So
a screen's past returns aren't a backtest.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from types import MappingProxyType

import numpy as np

from quant_hub.data.fundamentals import Fact
from quant_hub.data.market_summary import (
    ADR_TYPES,
    DILUTED_FRAME,
    EPS_FRAME,
    INCOME_BEFORE_MINORITIES_FRAME,
    INCOME_FRAME,
    STOCK_TYPES,
    FrameFact,
    MarketCap,
    Mover,
    cap_frames,
    flow_periods,
    recent_periods,
    sic_division,
    sic_group,
)
from quant_hub.data.statements import (
    CONCEPT_NOTES,
    LINES,
    QUARTER_DAYS,
    YEAR_DAYS,
    Cell,
    Status,
    quarterly,
    trailing_twelve_months,
    yearly,
)

#: The tags in order (section 2), from data/statements.py less the two whose
#: frames ended years ago.
_DEAD = ("SalesRevenueNet", "SalesRevenueGoodsNet")
REVENUE = tuple(c for c in LINES["revenue"].concepts if c not in _DEAD)
NET_INCOME = (INCOME_FRAME[1], INCOME_BEFORE_MINORITIES_FRAME[1])
CASH_FLOW = LINES["operating_cash_flow"].concepts[:1]
#: Cash flow's second tag, for the companies the first doesn't settle (section 4).
CONTINUING = LINES["operating_cash_flow"].concepts[1]
EQUITY = LINES["equity"].concepts
WITH_MINORITIES = EQUITY[1]
#: What the second tag's figure says of itself, on hover and in the JSON.
CONTINUING_NOTE = "continuing operations only, so any discontinued ones' cash flow is left out"
#: How many frames each figure needs (the design's section 10): growth's year
#: before takes revenue back 13 quarters and 4 years.
REVENUE_SPAN, FLOW_SPAN, EQUITY_QUARTERS = (13, 4), (9, 3), 5
#: Two periods join within this many days (section 1).
JOIN_DAYS = 4
#: A year's net income against EPS × shares (section 3).
EPS_TOLERANCE, EPS_ROUNDING = 0.03, 0.005
#: The second way's doubt B, as a share of the sum: over the first the figure
#: is marked, over the second refused (section 4).
DOUBT_MARKED, DOUBT_REFUSED = 0.01, 0.10
#: Figures older than these many days are marked, and hidden (section 5).
OLD_DAYS, STALE_DAYS = 140, 400
#: Ratios under these are marked "check" (section 5).
CHECK_UNDER = MappingProxyType({"pe": 2.0, "ps": 0.05, "pb": 0.1})
BANKS, REIT, BLANK_CHECK = range(6000, 6200), 6798, 6770

#: What can be filtered on and sorted by, in the page's order.
MEASURES = MappingProxyType({"cap": "Market cap", "pe": "P/E", "ps": "P/S", "pb": "P/B",
                             "pcf": "P/CF", "growth": "Revenue growth"})

# Why a value is missing: what the count line groups by.
NM = "n/m"
NO_CAP = "have no market cap"
NOT_TAGGED = "aren't tagged"
TAG_CHANGED = "changed tags"
NEW_FILER = "have too few quarters under their CIK"
ODD_PERIOD = "have no quarter or year of a normal length"
NO_PIECE = "lack a quarter or a year in the frames"
NEEDS_FETCH = "need Fetch cash flows"
NOT_IN_FILINGS = "aren't settled by their own filings"
BANK = "are banks or lenders"
STALE = "have figures over 400 days old"


@dataclass(frozen=True)
class FilerIndustry:
    """A filer in one of the SEC's quarterly data sets: its SIC code ("" when
    it has none), its name, and the forms it filed."""

    cik: int
    sic: str
    name: str = ""
    forms: tuple[str, ...] = ()
    dataset: str = ""


@dataclass(frozen=True)
class Trailing:
    """A flow's twelve months to ``through``, or why there's none. Each piece
    is a sign and the fact it's of. ``check``: it may be off (section 4)."""

    value: float | None
    through: date | None = None
    concept: str = ""
    pieces: tuple[tuple[int, FrameFact | Fact], ...] = ()
    note: str = ""
    reason: str = ""                 # one of the reasons above, when missing
    check: bool = False


def screen_frames(today: date) -> list[tuple[str, str, str, str]]:
    """The 118 frames the Screener reads, as (taxonomy, concept, unit,
    period): the market cap's 37, then what only the ratios need."""
    frames = cap_frames(today)
    frames += [("us-gaap", c, "USD", p) for c in REVENUE for p in flow_periods(
        today, *REVENUE_SPAN)]
    frames += [("us-gaap", c, "USD", p) for c in (*NET_INCOME, *CASH_FLOW)
               for p in flow_periods(today, *FLOW_SPAN)]
    frames += [("us-gaap", c, "USD", p) for c in EQUITY
               for p in recent_periods(today, EQUITY_QUARTERS)]
    return list(dict.fromkeys(frames))


# ------------------------------------------------- section 1, twelve months
class Flow:
    """One filer's figures for one tag: its quarters and years, by date."""

    def __init__(self, facts: Iterable[FrameFact]) -> None:
        spans = {(f.start, f.end): f for f in facts if f.start is not None}
        self.facts = tuple(sorted(spans.values(), key=lambda f: (f.end, f.start)))
        self.quarters = tuple(f for f in self.facts
                              if QUARTER_DAYS[0] <= f.days <= QUARTER_DAYS[1])
        self.years = tuple(f for f in self.facts if YEAR_DAYS[0] <= f.days <= YEAR_DAYS[1])

    @property
    def end(self) -> date | None:
        return self.facts[-1].end if self.facts else None

    def without(self, refused: FrameFact) -> Flow:
        return Flow(f for f in self.facts if f is not refused)


def _ending(facts: Sequence[FrameFact], end: date) -> FrameFact | None:
    return next((f for f in facts if f.end == end), None)


def _before(facts: Sequence[FrameFact | Filed], start: date) -> FrameFact | Filed | None:
    """The one that joins ``start``: it ends the day before, within 4 days."""
    near = [f for f in facts if abs((start - f.end).days - 1) <= JOIN_DAYS]
    return min(near, key=lambda f: abs((start - f.end).days - 1), default=None)


def _from(facts: Sequence[FrameFact | Filed], start: date) -> FrameFact | Filed | None:
    """The one that starts on ``start``, within 4 days."""
    near = [f for f in facts if abs((f.start - start).days) <= JOIN_DAYS]
    return min(near, key=lambda f: abs((f.start - start).days), default=None)


def _signed(end: date, pieces: Sequence[tuple[int, FrameFact]]) -> Trailing:
    return Trailing(sum(sign * f.value for sign, f in pieces), end, "", tuple(pieces))


def twelve_months(flow: Flow, end: date) -> Trailing:
    """Section 1's :math:`T` at ``end``, by the first of its ways that has
    every piece, or the piece that isn't there."""
    year = _ending(flow.years, end)
    if year is not None:
        return _signed(end, [(1, year)])
    last = _ending(flow.quarters, end)
    if last is None:
        return Trailing(None, note=f"no year or quarter ends on {end}", reason=ODD_PERIOD)
    chain = [last]                                       # newest first
    while len(chain) < 4 and (earlier := _before(flow.quarters, chain[-1].start)) is not None:
        chain.append(earlier)
    if len(chain) == 4:
        return _signed(end, [(1, q) for q in reversed(chain)])
    for k, first in enumerate(chain, start=1):           # k quarters since a year's end
        year = _before(flow.years, first.start)
        if year is None:
            continue
        since, start, ago = list(reversed(chain[:k])), year.start, []
        for _ in since:
            same = _from(flow.quarters, start)
            if same is None:
                return Trailing(None, note=f"no quarter from about {start}, to take out of the "
                                           f"year to {year.end}", reason=NO_PIECE)
            ago.append(same)
            start = same.end + timedelta(days=1)
        return _signed(end, [(1, year), *((1, q) for q in since), *((-1, q) for q in ago)])
    if not flow.years:
        return Trailing(None, note="fewer than four quarters under this CIK", reason=NEW_FILER)
    return Trailing(None, note=f"no year ends the day before {chain[-1].start}, where the "
                               f"{len(chain)} quarters to {end} begin", reason=NO_PIECE)


def year_before(flow: Flow, end: date) -> date | None:
    """The end of the period a year before ``end``: 350 to 380 days back."""
    ends = [f.end for f in (*flow.quarters, *flow.years)
            if YEAR_DAYS[0] <= (end - f.end).days <= YEAR_DAYS[1]]
    return min(ends, key=lambda e: abs((end - e).days - 365), default=None)


def first_tag(flows: Mapping[str, Flow], concepts: Sequence[str], end: date, name: str
              ) -> Trailing:
    """Section 2: the first tag that gives twelve months to ``end``, or why
    none does."""
    tried: list[Trailing] = []
    held = [c for c in concepts if c in flows]
    for concept in held:
        found = twelve_months(flows[concept], end)
        if found.value is not None:
            return Trailing(found.value, found.through, concept, found.pieces,
                            CONCEPT_NOTES.get(concept, ""))
        tried.append(found)
    if not held:
        return Trailing(None, note=f"no {name} tagged", reason=NOT_TAGGED)
    if len(held) > 1:
        mixed = Flow(f for c in reversed(held) for f in flows[c].facts)
        if twelve_months(mixed, end).value is not None:
            return Trailing(None, note=f"its {name} tag changed", reason=TAG_CHANGED)
    # the reason of the tag that got nearest: one with a quarter at ``end``
    return next((t for t in tried if t.reason != ODD_PERIOD), tried[0])


# --------------------------------------------- section 3, whose net income
def income_accepted(income: FrameFact, companions: Iterable[FrameFact],
                    eps: float | None, shares: float | None) -> bool:
    """Whether a year's net income is the annual report's, or agrees with
    EPS (section 3). ``companions`` are the year's cash flow, revenue and
    ``ProfitLoss``."""
    if income.accession and any(income.accession == c.accession for c in companions):
        return True
    if eps is None or shares is None or not shares > 0:
        return False
    implied = eps * shares
    return abs(income.value - implied) <= EPS_TOLERANCE * abs(implied) + EPS_ROUNDING * shares


def net_income(flows: Mapping[str, Flow], end: date, eps: Mapping[tuple, float],
               shares: Mapping[tuple, float]) -> Trailing:
    """The twelve months' net income (section 3): a year that fails the
    check is left out, and if only it was missing, the second fetch settles
    it. ``eps`` and ``shares`` are the filer's by (start, end)."""
    flow = flows.get(NET_INCOME[0])
    if flow is None:
        return _vouched(first_tag(flows, NET_INCOME, end, "net income"), flows)
    beside = _annual(flows)
    before_minorities = flows[NET_INCOME[1]].years if NET_INCOME[1] in flows else ()
    checked = flow
    for year in flow.years:
        span = (year.start, year.end)
        known = eps.get(span) is not None and (shares.get(span) or 0.0) > 0
        companions = beside if known else [*beside, *before_minorities]
        if not income_accepted(year, (f for f in companions if (f.start, f.end) == span),
                               eps.get(span), shares.get(span)):
            checked = checked.without(year)
    found = twelve_months(checked, end)
    if found.value is None and twelve_months(flow, end).value is not None:
        return Trailing(None, note="the year's net income in the frames isn't the annual "
                        "report's and doesn't agree with EPS: press Fetch cash flows, which "
                        "reads the company's own filings", reason=NEEDS_FETCH)
    return _vouched(first_tag({**flows, NET_INCOME[0]: checked}, NET_INCOME, end, "net income"),
                    flows)


def _annual(flows: Mapping[str, Flow]) -> list[FrameFact]:
    """The years of cash flow and revenue, which only an annual report has."""
    return [f for c in (*CASH_FLOW, *REVENUE) if c in flows for f in flows[c].years]


def _vouched(income: Trailing, flows: Mapping[str, Flow]) -> Trailing:
    """``income``, marked to check when it rests on a ``ProfitLoss`` year
    that no annual figure shares its accession number with (section 3)."""
    if income.value is None or income.concept != NET_INCOME[1]:
        return income
    filed = {(f.start, f.end, f.accession) for f in _annual(flows)}
    alone = any(YEAR_DAYS[0] <= f.days <= YEAR_DAYS[1]
                and (not f.accession or (f.start, f.end, f.accession) not in filed)
                for _, f in income.pieces)
    return income if not alone else replace(
        income, check=True, note=f"{income.note}; its year was filed apart from the annual "
                                 "report's cash flow and revenue")


# ------------------------------------------------ section 4, its own figures
def own_twelve_months(facts: Sequence[Fact], line: str) -> Trailing:
    """Twelve months from the company's own facts (section 4): a year that
    ends its figures, else D135's four quarters with its restatement check."""
    only = (LINES[line],)
    years, quarters = yearly(facts, 1, only), quarterly(facts, 4, only)
    last_year = years.periods[-1].end if years.periods else None
    last_quarter = quarters.periods[-1].end if quarters.periods else None
    if last_year is not None and (last_quarter is None or last_year >= last_quarter):
        cell, through, way = years.row(line)[-1], last_year, "the year as filed"
        summed = (cell,)
    elif last_quarter is not None:
        cell, through = trailing_twelve_months(quarters, line), last_quarter
        summed, way = quarters.row(line), "four quarters summed"
    else:
        return Trailing(None, note="its own filings have no quarter or year of it",
                        reason=NOT_IN_FILINGS)
    if cell.value is None:
        return Trailing(None, through, note=f"in its own filings, {cell.note}",
                        reason=NOT_IN_FILINGS)
    note = cell.note.removeprefix("computed: ")
    return Trailing(cell.value, through, cell.facts[0].concept if cell.facts else "",
                    tuple(piece for c in summed for piece in _pieces(c)),
                    f"from its own filings, {way}" + (f", {note}" if note else ""))


def _pieces(cell: Cell) -> tuple[tuple[int, Fact], ...]:
    """A cell's facts, signed: a derived quarter is a longer year-to-date
    figure less a shorter one."""
    signs = (1, -1) if cell.status is Status.DERIVED else (1,) * len(cell.facts)
    return tuple(zip(signs, cell.facts, strict=True))


@dataclass(frozen=True)
class Filed:
    """One period's figure in a company's own filings: every version, the
    first filed first."""

    start: date
    end: date
    versions: tuple[Fact, ...]

    @property
    def days(self) -> int:
        return (self.end - self.start).days

    @property
    def value(self) -> float:
        return self.versions[-1].value

    @property
    def since(self) -> str:
        """The day the value it has now was first filed."""
        return next(f.filed for f in self.versions if f.value == self.value)

    def on(self, day: str) -> Fact | None:
        """The version that stood on ``day``."""
        return next((f for f in reversed(self.versions) if f.filed <= day), None)


def by_period(facts: Iterable[Fact]) -> list[Filed]:
    """One concept's flows, each period with its versions. The period filed
    last comes first, so of two dated a day or so apart it's the one used
    (``_latest``)."""
    versions: dict[tuple[str, str], list[Fact]] = defaultdict(list)
    for f in sorted(facts, key=lambda f: (f.filed, f.accession)):
        if f.start is not None:
            versions[f.start, f.end].append(f)
    periods = [Filed(date.fromisoformat(start), date.fromisoformat(end), tuple(found))
               for (start, end), found in versions.items()]
    return sorted(periods, key=lambda p: p.versions[-1].filed, reverse=True)


def _latest(periods: Sequence[Filed], near: Filed | None) -> Filed | None:
    """The last filed of the periods dated within a day or so of ``near``:
    a company may date the same months a day apart when it files them again."""
    return near and next(p for p in periods if abs((p.start - near.start).days) <= JOIN_DAYS
                         and abs((p.end - near.end).days) <= JOIN_DAYS)


def _doubt(year: Filed, ago: Filed) -> float | None:
    """Section 4's :math:`B`, or None when the year-ago figure was first
    filed after the year."""
    stood = ago.on(year.since)
    if stood is None:
        return None
    beside = next(f for f in year.versions if f.filed >= stood.filed)
    return abs((year.value - ago.value) - (beside.value - stood.value))


def year_to_date_sum(facts: Iterable[Fact]) -> Trailing:
    """Section 4's second way, :math:`T = Y + U - U'`, at the newest period
    end filed; or the piece that isn't there, or the doubt that refuses it."""
    periods = by_period(facts)
    if not periods:
        return Trailing(None, note="nothing is filed", reason=NOT_IN_FILINGS)
    end = max(p.end for p in periods)
    years = [p for p in periods if YEAR_DAYS[0] <= p.days <= YEAR_DAYS[1]]
    joined = [(p, year) for p in periods
              if p.end == end and QUARTER_DAYS[0] <= p.days < YEAR_DAYS[0]
              and (year := _latest(years, _before(years, p.start))) is not None]
    if not joined:
        return Trailing(None, end, note=f"no year to date to {end} starts where a fiscal year "
                                        "ended", reason=NOT_IN_FILINGS)
    now, year = max(joined, key=lambda pair: pair[0].days)
    before = [p for p in periods if YEAR_DAYS[0] <= (end - p.end).days <= YEAR_DAYS[1]]
    ago = _latest(before, _from(before, year.start))
    if ago is None:
        return Trailing(None, end, note=f"no figure from {year.start} to a year before {end}",
                        reason=NOT_IN_FILINGS)
    value, doubt = year.value + now.value - ago.value, _doubt(year, ago)
    note = ("from its own filings, the last fiscal year plus this year to date, less the same "
            "months a year before")
    if doubt is None:
        note += ("; the year-ago figure was first filed after the year, so a revision between "
                 "them wouldn't show")
    elif doubt > DOUBT_REFUSED * abs(value):
        return Trailing(None, end, note=f"last year's figures were revised by {doubt:,.0f} since "
                        f"they were first filed, too much for a sum of {value:,.0f}",
                        reason=NOT_IN_FILINGS)
    elif doubt:
        note += (f"; last year's figures were revised since, so it may be off by about "
                 f"{doubt:,.0f} ({doubt / abs(value):.1%})")
    return Trailing(value, end, now.versions[-1].concept,
                    ((1, year.versions[-1]), (1, now.versions[-1]), (-1, ago.versions[-1])), note,
                    check=doubt is None or doubt > DOUBT_MARKED * abs(value))


def own_cash_flow(facts: Sequence[Fact]) -> Trailing:
    """Twelve months of cash flow from the company's own facts, by whichever
    way reaches the newest day: Financials' route when both do."""
    first = own_twelve_months(facts, "operating_cash_flow")
    second = year_to_date_sum(facts)
    if second.value is not None and (first.value is None or second.through > first.through):
        return second
    if first.value is not None or not facts:
        return first
    return Trailing(None, first.through, note=f"{first.note}; and by the year to date, "
                                              f"{second.note}", reason=NOT_IN_FILINGS)


def settles(cash: Trailing, day: date) -> bool:
    """Whether the first tag is enough on ``day``: it gives twelve months,
    not so old that they're hidden (section 5)."""
    return cash.value is not None and (day - cash.through).days <= STALE_DAYS


def settled_cash_flow(own: Mapping[str, Sequence[Fact]], first: Trailing, tagged: bool,
                      day: date) -> tuple[Trailing, tuple[str, ...]]:
    """Twelve months of cash flow from the company's own figures by tag, and
    the tags to ask for: the second only where the first doesn't settle it,
    and never added to it (section 4). ``first`` is what the frames gave, and
    ``tagged`` whether they have the first tag at all. Without a quarter or a
    year there, its own filings have no twelve months of it either."""
    tags = CASH_FLOW if tagged else ()
    if tagged:
        if CASH_FLOW[0] not in own:
            return Trailing(None, note="most 10-Qs report cash flow for the year to date, which "
                            "no frame has: press Fetch cash flows", reason=NEEDS_FETCH), tags
        first = own_cash_flow(own[CASH_FLOW[0]])
        if settles(first, day):
            return first, tags
    tags = (*tags, CONTINUING)
    if CONTINUING not in own:
        why = first.note if first.value is None else f"last figures to {first.through}"
        return Trailing(None, first.through, note=f"{why}; its cash flow from continuing "
                        "operations may be filed: press Fetch cash flows", reason=NEEDS_FETCH), tags
    second = own_cash_flow(own[CONTINUING])
    if second.value is not None and (first.value is None or second.through > first.through):
        return replace(second, note=f"{second.note}; {CONTINUING_NOTE}"), tags
    if first.value is not None or not own[CONTINUING]:
        return first, tags
    return Trailing(None, second.through, note=f"{first.note}; and its figures for continuing "
                    "operations don't give twelve months", reason=NOT_IN_FILINGS), tags


# ----------------------------------------------------- section 5, the ratios
@dataclass(frozen=True)
class Figures:
    """One filer's figures, whatever its price."""

    through: date | None             # E, the newest period end in the frames
    revenue: Trailing
    revenue_before: Trailing         # the twelve months to a year earlier
    net_income: Trailing
    cash_flow: Trailing
    equity: Trailing                 # one piece, a balance
    unsettled: tuple[str, ...] = ()  # the tags the frames can't settle (section 4)


@dataclass(frozen=True)
class Value:
    """One cell: its number, or why there's none (``reason``, "n/m" or one of
    the reasons above), its note on hover, and its marks."""

    value: float | None
    reason: str = ""
    note: str = ""
    marks: tuple[str, ...] = ()


@dataclass(frozen=True)
class ScreenRow:
    """One listed stock."""

    ticker: str
    name: str
    cik: int | None
    close: float
    values: Mapping[str, Value] = field(repr=False)        # by MEASURES' keys
    figures: Figures | None = field(repr=False)
    cap: MarketCap = field(repr=False)
    sic: str = ""
    division: str = ""
    group: str = ""
    blank_check: bool = False
    notes: tuple[str, ...] = ()                            # the Notes column, in words

    @property
    def through(self) -> date | None:
        return self.figures.through if self.figures is not None else None


def _code(sic: str) -> int:
    return int(sic) if sic.isdigit() else 0


def _equity(facts: Mapping[str, Sequence[FrameFact]], end: date | None) -> Trailing:
    """The balance at ``end``, else the newest before it; without either
    tag, why not (section 5)."""
    held = [(f.end, -i, c, f) for i, c in enumerate(EQUITY) for f in facts.get(c, ())
            if end is None or f.end <= end]
    if not held:
        return Trailing(None, note="no equity tagged", reason=NOT_TAGGED)
    day, _, concept, fact = max(held, key=lambda h: h[:2])
    return Trailing(fact.value, day, concept, ((1, fact),),
                    "includes noncontrolling interests" if concept == WITH_MINORITIES else "")


def figures(facts: Mapping[str, Sequence[FrameFact]], own: Mapping[str, Sequence[Fact]],
            day: date) -> Figures:
    """One filer's figures on ``day``, from its frames' facts by tag and its
    own figures by tag (sections 1 to 4)."""
    flows = {c: Flow(facts[c]) for c in (*REVENUE, *NET_INCOME, *CASH_FLOW) if facts.get(c)}
    flows = {c: f for c, f in flows.items() if f.facts}
    end = max((f.end for f in flows.values()), default=None)
    equity = _equity(facts, end)
    if end is None:
        none = Trailing(None, note="no figures in the SEC's frames (an IFRS filer has none)",
                        reason=NOT_TAGGED)
        return Figures(None, none, none, none, none, equity)

    def spans(concept: str) -> dict[tuple, float]:
        return {(f.start, f.end): f.value for f in facts.get(concept, ())}

    revenue = first_tag(flows, REVENUE, end, "revenue")
    before = Trailing(None, note="no revenue to compare with", reason=revenue.reason)
    if revenue.value is not None:
        flow = flows[revenue.concept]
        then = year_before(flow, end)
        before = (twelve_months(flow, then) if then is not None else
                  Trailing(None, note=f"no period ends a year before {end}", reason=NO_PIECE))
        if before.value is None and any(
                (d := year_before(flows[c], end)) and twelve_months(flows[c], d).value is not None
                for c in REVENUE if c in flows and c != revenue.concept):
            before = Trailing(None, note="its revenue tag changed", reason=TAG_CHANGED)
    unsettled = []
    income = net_income(flows, end, spans(EPS_FRAME[1]), spans(DILUTED_FRAME[1]))
    if income.reason == NEEDS_FETCH:
        unsettled.append(NET_INCOME[0])
        if NET_INCOME[0] in own:
            income = own_twelve_months(own[NET_INCOME[0]], "net_income")
    cash = first_tag(flows, CASH_FLOW, end, "operating cash flow")
    if cash.value is None:
        cash, tags = settled_cash_flow(own, cash, CASH_FLOW[0] in flows, day)
        unsettled += tags
    return Figures(end, revenue, before, income, cash, equity, tuple(unsettled))


def _ratio(key: str, cap: MarketCap, figure: Trailing, name: str, day: date) -> Value:
    """M over ``figure``, with section 5's cases."""
    if cap.value is None:
        return Value(None, NO_CAP, f"no market cap: {cap.note}")
    if figure.value is None:
        return Value(None, figure.reason, figure.note)
    age = (day - figure.through).days
    if age > STALE_DAYS:
        return Value(None, STALE, f"last figures to {figure.through}")
    source = f" ({figure.note})" if figure.note else ""
    if not figure.value > 0:
        return Value(None, NM, f"{name}, {figure.value:,.0f} to {figure.through}, is zero or "
                               f"negative{source}")
    value = cap.value / figure.value
    doubtful = figure.check or value < CHECK_UNDER.get(key, 0.0)
    return Value(value, "", f"market cap ÷ {name}, {figure.value:,.0f} to {figure.through}{source}",
                 ("check",) if doubtful else ())


def _growth(revenue: Trailing, before: Trailing, day: date) -> Value:
    for figure in (revenue, before):
        if figure.value is None:
            return Value(None, figure.reason, figure.note)
    if (day - revenue.through).days > STALE_DAYS:
        return Value(None, STALE, f"last figures to {revenue.through}")
    if not before.value > 0:
        return Value(None, NM, f"revenue to {before.through} was zero or negative")
    return Value(revenue.value / before.value - 1.0, "",
                 f"revenue, {revenue.value:,.0f} to {revenue.through} over {before.value:,.0f} "
                 f"to {before.through}")


def screen_row(mover: Mover, found: Figures, industry: FilerIndustry | None, day: date
               ) -> ScreenRow:
    """One stock's row: its ratios, and what its Notes column says."""
    sic = industry.sic if industry is not None else ""
    code, cap = _code(sic), mover.cap
    adr = mover.kind in ADR_TYPES
    values = {
        "cap": Value(cap.value, "" if cap.value is not None else NO_CAP, cap.note, cap.marks),
        "pe": _ratio("pe", cap, found.net_income, "net income", day),
        "ps": _ratio("ps", cap, found.revenue, "revenue", day),
        "pb": _ratio("pb", cap, found.equity, "equity", day),
        "pcf": _ratio("pcf", cap, found.cash_flow, "operating cash flow", day),
        "growth": _growth(found.revenue, found.revenue_before, day),
    }
    if code in BANKS and cap.value is not None:
        for key in ("ps", "pcf"):
            values[key] = Value(None, BANK, "not meaningful for a bank")
    if code == REIT and values["pe"].value is not None:
        pe = values["pe"]
        values["pe"] = Value(pe.value, "", pe.note + "; a REIT: depreciation understates what a "
                             "property earns", (*pe.marks, "REIT"))
    notes = ["an ADR"] if adr else list(cap.marks)
    shown = {k: v for k, v in values.items() if v.value is not None and k != "cap"}
    checks = [MEASURES[k] for k, v in shown.items() if "check" in v.marks]
    if checks:
        notes.append("check " + ", ".join(checks))
    if any("REIT" in v.marks for v in shown.values()):
        notes.append("REIT")
    used = {"pe": found.net_income, "ps": found.revenue, "pb": found.equity,
            "pcf": found.cash_flow}
    through = found.through or found.equity.through      # a company with a balance alone
    if through is not None and shown and (day - through).days > OLD_DAYS:
        notes.append(f"to {through}")
    names = {"pe": "net income", "pb": "equity", "pcf": "cash flow"}
    notes += [f"{names[k]} to {used[k].through}" for k in names
              if k in shown and found.through is not None and used[k].through < found.through]
    if any(k in shown and used[k].concept in CONCEPT_NOTES or
           k in shown and used[k].concept == WITH_MINORITIES for k in ("pe", "pb")):
        notes.append("before minority interests")
    if "pcf" in shown and found.cash_flow.concept == CONTINUING:
        notes.append("P/CF: continuing operations")
    return ScreenRow(mover.ticker, mover.name, mover.cik, mover.row.close,
                     MappingProxyType(values), found, cap, sic, sic_division(sic), sic_group(sic),
                     code == BLANK_CHECK, tuple(notes))


# ---------------------------------------------------- section 6, the filters
@dataclass(frozen=True)
class Filters:
    """What a row must pass. ``ranges`` are (minimum, maximum) by measure,
    None for an open end. No division or group chosen means every sector;
    a row in any chosen one passes."""

    ranges: Mapping[str, tuple[float | None, float | None]] = field(default_factory=dict)
    divisions: frozenset[str] = frozenset()
    groups: frozenset[str] = frozenset()
    blank_checks: bool = False

    def __post_init__(self) -> None:
        unknown = set(self.ranges) - set(MEASURES)
        if unknown:
            raise ValueError(f"a range is on one of {tuple(MEASURES)}, not {sorted(unknown)}")

    def saved(self) -> dict:
        """The filters as plain values, to store or export."""
        return {"ranges": {k: list(r) for k, r in self.ranges.items() if r != (None, None)},
                "divisions": sorted(self.divisions), "groups": sorted(self.groups),
                "blank_checks": self.blank_checks}

    @classmethod
    def from_saved(cls, saved: Mapping) -> Filters:
        """``saved``'s filters again. Raises ``ValueError`` for anything that
        isn't one, such as a store edited by hand."""
        try:
            ranges = {k: (None if low is None else float(low), None if high is None else
                          float(high)) for k, (low, high) in saved["ranges"].items()}
            return cls(ranges, frozenset(map(str, saved["divisions"])),
                       frozenset(map(str, saved["groups"])), bool(saved["blank_checks"]))
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"not a saved screen: {exc}") from None


#: What the page starts with (approved in D175).
DEFAULT_FILTERS = Filters({"cap": (3e8, None)})


def _agree(n: int, reason: str) -> str:
    """``reason``, written for many ("have no …"), for ``n`` of them."""
    verb, _, rest = reason.partition(" ")
    one = {"have": "has", "are": "is", "aren't": "isn't", "need": "needs", "lack": "lacks"}
    return f"{one.get(verb, verb)} {rest}" if n == 1 else reason


@dataclass(frozen=True)
class Selection:
    """The rows that pass, as indices into ``Screen.rows``, and by measure
    and reason how many failed only because a value is missing."""

    rows: np.ndarray
    missing: Mapping[tuple[str, str], int]

    def left_out(self, most: int | None = None) -> str:
        """Who was left out for a missing value, by reason: "61 were left out
        because a value you filter on is missing: 38 need Fetch cash flows
        (P/CF), …". "" when no one was. ``most`` names only the commonest
        reasons, and counts the rest together."""
        total = sum(self.missing.values())
        if not total:
            return ""
        found = sorted(self.missing.items(), key=lambda kv: -kv[1])
        # Naming all but one reason would save nothing.
        named = found if most is None or len(found) <= most + 1 else found[:most]
        parts = [f"{n:,} {_agree(n, reason)}" + ("" if reason == NO_CAP else
                                                 f" ({MEASURES[key]})")
                 for (key, reason), n in named]
        if len(named) < len(found):
            parts.append(f"{total - sum(n for _, n in named):,} for other reasons")
        return (f"{total:,} {'was' if total == 1 else 'were'} left out because a value you "
                "filter on is missing: " + ", ".join(parts) + ".")


class Screen:
    """Every row, with its measures as arrays so a filter is a comparison."""

    def __init__(self, rows: Iterable[ScreenRow]) -> None:
        self.rows = tuple(rows)
        self._values = {k: np.array([np.nan if r.values[k].value is None else r.values[k].value
                                     for r in self.rows], dtype=float) for k in MEASURES}
        self._gaps = {k: np.array([r.values[k].value is None and r.values[k].reason != NM
                                   for r in self.rows], dtype=bool) for k in MEASURES}
        self._division = np.array([r.division for r in self.rows], dtype=object)
        self._group = np.array([r.group for r in self.rows], dtype=object)
        self._blank = np.array([r.blank_check for r in self.rows], dtype=bool)
        self._tickers = np.array([r.ticker for r in self.rows], dtype=object)
        self._numbers = self._values | {
            "close": np.array([r.close for r in self.rows], dtype=float),
            "through": np.array([np.nan if r.through is None else r.through.toordinal()
                                 for r in self.rows], dtype=float)}
        self._texts = {"ticker": self._tickers, "sector": np.array(
            [r.group or r.division for r in self.rows], dtype=object),
            "name": np.array([r.name.casefold() for r in self.rows], dtype=object)}

    def sectors(self) -> dict[str, tuple[str, ...]]:
        """The divisions among the rows, each with its major groups."""
        found: dict[str, set[str]] = defaultdict(set)
        for r in self.rows:
            if r.division:
                found[r.division].update({r.group} - {""})
        return {d: tuple(sorted(found[d])) for d in sorted(found)}

    @property
    def with_cap(self) -> int:
        return int(np.isfinite(self._values["cap"]).sum())

    def select(self, filters: Filters) -> Selection:
        """The rows that pass every filter (section 6)."""
        possible = np.ones(len(self.rows), dtype=bool)     # passes, or only lacks a value
        if not filters.blank_checks:
            possible &= ~self._blank
        if filters.divisions or filters.groups:
            possible &= (np.isin(self._division, list(filters.divisions))
                         | np.isin(self._group, list(filters.groups)))
        asked = [(k, low, high) for k, (low, high) in filters.ranges.items()
                 if low is not None or high is not None]
        lacking = np.zeros(len(self.rows), dtype=bool)
        for key, low, high in asked:
            values = self._values[key]
            passes = ~np.isnan(values)
            if low is not None:
                passes &= values >= low
            if high is not None:
                passes &= values <= high
            possible &= passes | self._gaps[key]
            lacking |= self._gaps[key]
        missing: Counter = Counter()
        for i in np.flatnonzero(possible & lacking):
            key = next(k for k, _, _ in asked if self._gaps[k][i])
            missing[key, self.rows[i].values[key].reason] += 1
        return Selection(np.flatnonzero(possible & ~lacking), missing)

    def order(self, rows: np.ndarray, key: str = "cap", descending: bool = True) -> np.ndarray:
        """``rows`` sorted by a measure, "close" or "through", or by the text
        of "ticker", "name" or "sector". Missing and "n/m" come last either
        way; ties go by ticker."""
        rows = np.asarray(rows, dtype=int)
        by_ticker = rows[np.argsort(self._tickers[rows].astype(str), kind="stable")]
        if key == "ticker":
            return by_ticker[::-1] if descending else by_ticker
        if key in self._texts:
            texts = self._texts[key][by_ticker].astype(str)
            _, rank = np.unique(texts, return_inverse=True)
            values = np.where(texts == "", np.nan, rank.astype(float))
        else:
            values = self._numbers[key][by_ticker]
        # a stable sort of the values, or of their negatives; NaN goes last in both
        return by_ticker[np.argsort(-values if descending else values, kind="stable")]


# --------------------------------------------------------------- the screen
def group_facts(facts: Iterable[tuple[str, Iterable[FrameFact]]]
                ) -> dict[int, dict[str, list[FrameFact]]]:
    """Frames' facts, given by tag, as each filer's by tag."""
    found: dict[int, dict[str, list[FrameFact]]] = defaultdict(dict)
    for concept, rows in facts:
        for f in rows:
            found[f.cik].setdefault(concept, []).append(f)
    return found


def build(movers: Iterable[Mover], facts: Mapping[int, Mapping[str, Sequence[FrameFact]]],
          own: Mapping[int, Mapping[str, Sequence[Fact]]],
          industries: Mapping[int, FilerIndustry], day: date) -> Screen:
    """A row for each stock that traded in the session of ``day``, less the
    notes and preferreds listed beside a company's shares."""
    held: dict[int | None, Figures] = {}
    rows = []
    for m in movers:
        if m.kind not in STOCK_TYPES or m.other:
            continue
        if m.cik not in held:
            held[m.cik] = figures(facts.get(m.cik, {}), own.get(m.cik, {}), day)
        rows.append(screen_row(m, held[m.cik], industries.get(m.cik), day))
    return Screen(rows)


def own_figures_needed(screen: Screen, asked: Mapping[tuple[int, str], date]
                       ) -> list[tuple[int, str, date]]:
    """What the second fetch asks for, as (CIK, tag, the end its figures run
    to), the largest companies first: a cash flow or a net income the frames
    can't settle, not yet ``asked`` for at that end, where a ratio would show
    it. A company without a market cap, or a bank's cash flow, would show
    nothing. Cash flow's second tag waits for the first one's answer at that
    end, which may settle it."""
    needed: dict[tuple[int, str], date] = {}
    for i in screen.order(np.arange(len(screen.rows))):
        row = screen.rows[i]
        if row.cap.value is None or row.cik is None or row.through is None:
            continue
        for concept in row.figures.unsettled:
            if concept != NET_INCOME[0] and row.values["pcf"].reason == BANK:
                continue
            if concept == CONTINUING and (row.cik, CASH_FLOW[0]) in needed:
                continue
            if asked.get((row.cik, concept), date.min) < row.through:
                needed[row.cik, concept] = row.through
    return [(cik, concept, through) for (cik, concept), through in needed.items()]
