r"""Who owns a company, from the SEC's Form 13F data sets: the rules (HDSa,
D170; the design is ``docs/godel-holders-design.md``, section 4).

A manager with $100 million or more in 13(f) securities files Form 13F
within 45 days of each quarter's end, listing what it held at the quarter's
close. The SEC flattens every filing into seven tab-separated tables, one
zip per filing *window* (``providers/sec_13f.py``). This module is the
arithmetic that turns those filings into holders: pure, no I/O, each rule
with its tests (``tests/test_holders.py``).

Notation: a filer :math:`f` (its CIK), a report period :math:`q` (a quarter
end), a CUSIP :math:`c`, a filing :math:`x`, and a filing's lines
:math:`\ell`, each with an amount :math:`a_\ell` (``SSHPRNAMT``), a unit
(``SH`` or ``PRN``), a put or call mark, a discretion (``SOLE``, ``DFND``,
``OTR``) and a filed value :math:`V_\ell`.

1. Which filings count (section 4.1)
------------------------------------
- **Reports with lines:** ``REPORTTYPE`` "13F HOLDINGS REPORT" or "13F
  COMBINATION REPORT", originals (``SUBMISSIONTYPE`` 13F-HR) and
  amendments (13F-HR/A). The kind is read from these strings, as
  measured: ``ISAMENDMENT`` is ``Y``, ``N`` or empty, so it can't tell.
- **Notices** ("13F NOTICE", 13F-NT and 13F-NT/A) carry no lines: another
  manager reports the holdings. They're kept, so such a filer isn't taken
  for one that sold out (rule 5).

2. A filer's report for a quarter: amendments (section 4.2)
-----------------------------------------------------------
For one filer and period, let :math:`O` be its originals, :math:`R` its
restatements (``AMENDMENTTYPE`` "RESTATEMENT"), :math:`N` its "NEW
HOLDINGS" amendments and :math:`U` its amendments with no type. Order
filings by

.. math::  \kappa(x) = (\text{filing date},\ \text{amendment number},\
           \text{accession}),

the accession last so the order is total. The **base** is the latest
restatement, else the latest original:

.. math::  b = \begin{cases} \arg\max_\kappa R & R \ne \emptyset \\
                             \arg\max_\kappa O & R = \emptyset,\ O \ne \emptyset \\
                             \text{none} & \text{otherwise} \end{cases}

and the filings that **stand** are the base and every new-holdings
amendment filed after it:

.. math::  S = \{b\} \cup \{n \in N : b = \text{none} \lor \kappa(n) > \kappa(b)\}.

:math:`U` is logged and skipped (the measured window had none). Two
originals (a refiling) keep the later, which is the same rule.

**Why the order of import doesn't matter.** Adding filings to :math:`O`,
:math:`R` or :math:`N` can only move :math:`b` to a later filing, never an
earlier one, and a later :math:`b` only drops amendments from :math:`S`.
So a filing that leaves :math:`S` never comes back: its lines can be
discarded once it's out, and every order in which windows are imported
reaches the same :math:`S` once the same filings are known. The store
keeps one row per filing and CUSIP (``storage/holders_store.py``), so the
per-holder rows follow :math:`S` exactly.

3. A holding: a filer's lines for one CUSIP, summed (section 4.4)
-----------------------------------------------------------------
Over the lines :math:`L` of the standing filings for :math:`(f, q, c)`:

.. math::  s = \sum_{\ell \in L:\ \mathrm{SH},\ \text{no put or call}} a_\ell, \qquad
           p = \sum_{\ell:\ \text{Put}} a_\ell, \qquad
           k = \sum_{\ell:\ \text{Call}} a_\ell,

each with its sole part (the same sum over lines under ``SOLE``
discretion). ``PRN`` lines are principal amounts (bonds and notes) and are
left out. Puts and calls are in shares of the underlying and are never
added to :math:`s`: an option isn't ownership. The **filed value** is the
share lines' value, in dollars:

.. math::  v = m \sum_{\ell:\ \mathrm{SH},\ \text{no put or call}} V_\ell, \qquad
           m = \begin{cases} 1000 & \text{filed before 2023-01-03} \\
                             1 & \text{otherwise,} \end{cases}

since ``VALUE`` was in thousands of dollars until the SEC's change of
2023-01-03.

4. Value (section 4.5)
----------------------
One price per CUSIP and quarter, so every holder's value compares:

.. math::  \text{value}_f = s_f \cdot P(q).

:math:`P(q)` is the quarter-end close: the last stored session on or
before :math:`q`, no more than ``CLOSE_REACH_DAYS`` = 7 calendar days
back. A quarter that ends on a weekend or a holiday has its last session
at most four days before (Good Friday before a Sunday 31 March); a
session further back isn't the quarter's close. Without one, :math:`P` is
**the median filer's price**, marked as filled in (D170):

.. math::  \tilde P(q) = \operatorname{median}\{v_f / s_f : s_f > 0,\ v_f > 0\},

over at least ``MEDIAN_MIN_FILERS`` = 5 filers, the threshold the design's
measurement used (section 3). It's robust to the filers who still write
thousands, whose :math:`v_f/s_f` sits near :math:`P/1000`: the median's
breakdown point is one half, and those filers were 273 of about 10,800 in
the window measured, on 4% of the mapped lines. Where both could be
compared, :math:`\tilde P` equalled the traded close to the cent.

5. The change from the quarter before (section 4.6)
---------------------------------------------------
Last quarter's shares are put on this quarter's scale with every split
executed after the previous period's end, up to and including this one's
(S3's ``stock_splits``; a split from :math:`a` shares to :math:`b`
multiplies a holding by :math:`b/a`):

.. math::  s'_{q-1} = s_{q-1} \prod_{q-1 < t_j \le q} \frac{b_j}{a_j}, \qquad
           \Delta = s_q - s'_{q-1}, \qquad \Delta\% = \Delta / s'_{q-1}.

So a 2-for-1 split reads as unchanged, not as every holder doubling. The
kind:

- **new:** :math:`s'_{q-1} = 0`, :math:`s_q > 0`;
- **added**, **trimmed** or **unchanged:** both positive, by the sign of
  :math:`\Delta` (unchanged within floating point, since a reverse split's
  :math:`b/a = 0.1` isn't exact in binary);
- **sold out:** :math:`s'_{q-1} > 0`, :math:`s_q = 0`, and the filer has
  filed a report for :math:`q`. A combination report counts as filed: it
  says it reports some holdings itself;
- **reported by another:** as sold out, but the filer filed a notice;
- **not yet filed:** as sold out, but nothing is filed for :math:`q` yet.
  It's listed apart with last quarter's shares, and not counted as
  selling;
- **not compared:** the store doesn't hold :math:`q-1`'s holders, so
  :math:`s'_{q-1}` isn't known, and nobody's change is.

6. The quarter's figures (section 4.7)
--------------------------------------
- **Holders:** :math:`H_q = |\{f : s_f > 0\}|`, filers with shares, not
  only options.
- **The institutional share** and **the sole-discretion share:**

  .. math::  I_q = \frac{\sum_f s_f}{N(q)}, \qquad
             I^{\text{sole}}_q = \frac{\sum_f s^{\text{sole}}_f}{N(q)},

  where :math:`N(q)` is the cover page's shares outstanding
  (``dei:EntityCommonStockSharesOutstanding``) with the latest as-of date
  on or before :math:`q`, times rule 5's :math:`\prod b_j/a_j` over the
  splits from then to :math:`q`, so both sums are on the quarter's
  scale. A count over 200 days before :math:`q` isn't used, nor is a 20-F's
  (``data/share_count.py``, D208), and then neither share is given.
  :math:`I_q` isn't capped: shares under shared
  discretion can be reported by two managers, and lent shares are held by
  the lender and by the buyer, so it can pass 1. :math:`I^{\text{sole}}_q
  \le I_q` undercounts instead (36% of the mapped shares were under sole
  discretion, section 3). Both are shown (D170, answer 6).
- **How complete the quarter is:** of last quarter's holders
  :math:`H_{q-1}`, how many have filed for :math:`q`, a report or a
  notice. A quarter read before its 45-day deadline reads as partial.

7. Quarters and windows (section 4.3)
-------------------------------------
A window is three months of filings, by filing date. Its **main period**
is the quarter whose 45-day deadline falls inside it: the latest quarter
end on or before the window's last day less 45 days (30 November → 16
October → 30 September; ``2023q4``'s 31 December → 16 November → 30
September). 92.5% of the measured window's filings were for it.

8. The treemap (section 8, D170 answer 10)
------------------------------------------
A name has a median of 1,235 holders and up to 6,365, too many tiles to
read. So the map draws the ``TREEMAP_TILES`` = 100 largest holders, and
the rest as one "Others" tile (D170, answer 10). A tile's area is its
shares. With one price for the quarter (rule 4), that's in proportion to
its value, and it still holds when there's no price at all.

A tile's color is its change in shares from the quarter before (rule 5),
in the Heatmap's nine diverging steps (``PALETTE.diverging``, D143), at
edges set for a quarter's holding rather than a day's price:

.. math::  \Delta\% \in (-\infty, -50\%], (-50, -20], (-20, -5], (-5, -0.5],
           (-0.5, 0.5), [0.5, 5), [5, 20), [20, 50), [50\%, \infty).

- **±0.5%** reads as unchanged in color: an index fund's flows move its
  holding a little every quarter. The kind (rule 5) stays exact.
- **5%** and **20%** split ordinary flows from a manager adding or
  trimming.
- **50%** marks a holding doubled, or halved and more.
- **A new holder** is in the top step: an infinite rise. Holders with no
  shares now (sold out, not yet filed, reported by another) have no area,
  so they're in the table, not on the map.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from quant_hub.data.fundamentals import Fact
from quant_hub.data.market_summary import Split, split_factor
from quant_hub.data.share_count import cover_count

# ``REPORTTYPE`` and ``SUBMISSIONTYPE`` as the SEC writes them (section 3).
HOLDINGS_REPORT = "13F HOLDINGS REPORT"
COMBINATION_REPORT = "13F COMBINATION REPORT"
NOTICE_REPORT = "13F NOTICE"
ORIGINAL = "13F-HR"
AMENDMENT = "13F-HR/A"
NOTICE_FORMS = frozenset({"13F-NT", "13F-NT/A"})
RESTATEMENT = "RESTATEMENT"
NEW_HOLDINGS = "NEW HOLDINGS"
SOLE = "SOLE"
SHARES_UNIT = "SH"
PUT, CALL = "PUT", "CALL"

#: The SEC's ``VALUE`` was in thousands of dollars for filings before this day.
DOLLARS_FROM = date(2023, 1, 3)
THOUSANDS = 1000.0
#: Section 4: a manager files within 45 days of the quarter's end.
DEADLINE_DAYS = 45
#: Rule 4: the furthest a stored session may sit before the quarter's end.
CLOSE_REACH_DAYS = 7
#: Rule 4: the fewest filers whose prices make a median filer's price.
MEDIAN_MIN_FILERS = 5
#: Rule 8: the treemap's largest holders; the rest are one tile (D170, answer 10).
TREEMAP_TILES = 100
OTHERS = "Others"
#: Rule 8: the change bins' edges, as fractions of last quarter's shares.
CHANGE_BIN_EDGES = (-0.5, -0.2, -0.05, -0.005, 0.005, 0.05, 0.2, 0.5)
CHANGE_BIN_LABELS = ("≤ −50%", "−50 to −20%", "−20 to −5%", "−5 to −0.5%", "±0.5%",
                     "0.5 to 5%", "5 to 20%", "20 to 50%", "≥ 50%, new")

# Rule 5's kinds, as the page words them.
NEW, ADDED, TRIMMED, UNCHANGED = "new", "added", "trimmed", "unchanged"
SOLD_OUT, NOT_YET_FILED, REPORTED_BY_ANOTHER = "sold out", "not yet filed", "reported by another"
NOT_COMPARED = "not compared"
# A filer's status for a quarter (rule 5).
FILED, NOTICE, NOT_FILED = "filed", "notice", "not filed"
# Where a quarter's price came from (rule 4).
CLOSE, MEDIAN = "close", "median filer"


# ------------------------------------------------------------- quarters
_LAST_DAY = {3: 31, 6: 30, 9: 30, 12: 31}       # each quarter's last month and day


def _end(year: int, month: int) -> date:
    return date(year, month, _LAST_DAY[month])


def _end_before(year: int, month: int) -> date:
    """The quarter end before the one ending in ``month`` of ``year``."""
    return _end(year - 1, 12) if month == 3 else _end(year, month - 3)


def quarter_end(day: date) -> date:
    """The latest calendar quarter end on or before ``day``."""
    month = (day.month - 1) // 3 * 3 + 3           # 3, 6, 9 or 12
    end = _end(day.year, month)
    return end if end <= day else _end_before(day.year, month)


def is_quarter_end(day: date) -> bool:
    return _LAST_DAY.get(day.month) == day.day


def previous_quarter(period: date) -> date:
    """The quarter end before ``period``, itself a quarter end."""
    if not is_quarter_end(period):
        raise ValueError(f"{period} isn't a quarter end")
    return _end_before(period.year, period.month)


def quarters_back(period: date, count: int) -> list[date]:
    """``period`` and the ``count - 1`` quarter ends before it, newest first."""
    if count < 1:
        raise ValueError(f"count must be at least 1, got {count}")
    out = [period]
    while len(out) < count:
        out.append(previous_quarter(out[-1]))
    return out


def window_period(last_day: date) -> date:
    """A filing window's main period (rule 7)."""
    return quarter_end(last_day - timedelta(days=DEADLINE_DAYS))


# --------------------------------------------------------------- filings
@dataclass(frozen=True)
class Filing:
    """One 13F filing's cover, as the data sets give it (rule 1). Dates are
    ISO. ``entries`` is the summary page's line count; ``window`` names the
    window it came from."""

    accession: str
    cik: int
    manager: str
    period: str
    filed: str
    submission_type: str
    report_type: str
    amendment_type: str = ""
    amendment_no: int = 0
    entries: int = 0
    confidential_omitted: bool = False
    window: str = ""

    @property
    def has_lines(self) -> bool:
        """A holdings or combination report, original or amended."""
        return (self.report_type in (HOLDINGS_REPORT, COMBINATION_REPORT)
                and self.submission_type in (ORIGINAL, AMENDMENT))

    @property
    def is_notice(self) -> bool:
        return self.report_type == NOTICE_REPORT or self.submission_type in NOTICE_FORMS

    @property
    def order(self) -> tuple[str, int, str]:
        """Rule 2's :math:`\\kappa`."""
        return (self.filed, self.amendment_no, self.accession)

    @property
    def is_base(self) -> bool:
        """An original or a restatement: a filing that can be the base."""
        return self.submission_type == ORIGINAL or (
            self.submission_type == AMENDMENT and self.amendment_type == RESTATEMENT)

    @property
    def is_addition(self) -> bool:
        return self.submission_type == AMENDMENT and self.amendment_type == NEW_HOLDINGS


@dataclass(frozen=True)
class Resolution:
    """Rule 2 over a set of filings: which stand, and what was skipped."""

    standing: frozenset[str]                         # accessions that stand
    bases: Mapping[tuple[int, str], str]             # (cik, period) -> the base's accession
    untyped: tuple[str, ...]                         # amendments without a type, skipped
    notices: frozenset[tuple[int, str]]              # (cik, period) with a notice


def resolve(filings: Iterable[Filing]) -> Resolution:
    """Rule 2 for every filer and period among ``filings``."""
    groups: dict[tuple[int, str], list[Filing]] = {}
    notices: set[tuple[int, str]] = set()
    untyped: list[str] = []
    for f in filings:
        if f.is_notice:
            notices.add((f.cik, f.period))
        elif f.has_lines:
            if f.submission_type == AMENDMENT and not (f.is_base or f.is_addition):
                untyped.append(f.accession)
            else:
                groups.setdefault((f.cik, f.period), []).append(f)
    standing: set[str] = set()
    bases: dict[tuple[int, str], str] = {}
    for key, group in groups.items():
        restated = [f for f in group if f.submission_type == AMENDMENT and f.is_base]
        originals = [f for f in group if f.submission_type == ORIGINAL]
        pool = restated or originals
        base = max(pool, key=lambda f: f.order) if pool else None
        if base is not None:
            bases[key] = base.accession
            standing.add(base.accession)
        standing |= {f.accession for f in group
                     if f.is_addition and (base is None or f.order > base.order)}
    return Resolution(frozenset(standing), bases, tuple(sorted(untyped)), frozenset(notices))


# -------------------------------------------------------------- holdings
@dataclass(frozen=True)
class Holding:
    """A filing's lines for one CUSIP, summed (rule 3): shares, puts and
    calls, each with its sole-discretion part, and the shares' filed value
    in dollars."""

    cusip: str
    shares: float = 0.0
    shares_sole: float = 0.0
    puts: float = 0.0
    puts_sole: float = 0.0
    calls: float = 0.0
    calls_sole: float = 0.0
    value: float = 0.0

    @property
    def is_empty(self) -> bool:
        """No shares, options or value: lines all left out, or all zero."""
        return not (self.shares or self.puts or self.calls or self.value)

    def __add__(self, other: Holding) -> Holding:
        if other.cusip != self.cusip:
            raise ValueError(f"can't add {other.cusip}'s holding to {self.cusip}'s")
        return Holding(self.cusip, self.shares + other.shares,
                       self.shares_sole + other.shares_sole, self.puts + other.puts,
                       self.puts_sole + other.puts_sole, self.calls + other.calls,
                       self.calls_sole + other.calls_sole, self.value + other.value)


class HoldingSum:
    """Rule 3, one line at a time: a streaming parse adds a filing's lines
    for one CUSIP here, then takes the ``Holding``. Kept mutable so a pass
    over four million lines makes one object a holding, not one a line."""

    __slots__ = ("cusip", "totals")

    def __init__(self, cusip: str) -> None:
        self.cusip = cusip
        self.totals = [0.0] * 7      # shares, sole, puts, puts sole, calls, calls sole, value

    def add(self, unit: str, put_call: str, discretion: str, amount: float,
            value: float, multiplier: float = 1.0) -> bool:
        """Add one line; False for a line rule 3 leaves out (a principal
        amount). ``multiplier`` is rule 3's :math:`m` for the filing."""
        if unit.strip().upper() != SHARES_UNIT:
            return False
        sole = discretion.strip().upper() == SOLE
        kind = put_call.strip().upper()
        t = self.totals
        if kind == PUT:
            t[2] += amount
            t[3] += amount if sole else 0.0
        elif kind == CALL:
            t[4] += amount
            t[5] += amount if sole else 0.0
        else:
            t[0] += amount
            t[1] += amount if sole else 0.0
            t[6] += value * multiplier
        return True

    def holding(self) -> Holding:
        return Holding(self.cusip, *self.totals)


def value_multiplier(filed: str) -> float:
    """Rule 3's :math:`m`: 1000 for a filing made before 2023-01-03."""
    return THOUSANDS if date.fromisoformat(filed) < DOLLARS_FROM else 1.0


# ----------------------------------------------------------------- value
@dataclass(frozen=True)
class Price:
    """A quarter's price for a CUSIP (rule 4): the close, or the median
    filer's price, marked as filled in."""

    value: float
    source: str                     # CLOSE or MEDIAN
    note: str

    @property
    def filled_in(self) -> bool:
        return self.source == MEDIAN


def median_price(holdings: Iterable[tuple[float, float]],
                 min_filers: int = MEDIAN_MIN_FILERS) -> float | None:
    """Rule 4's :math:`\\tilde P` over ``(shares, filed value)`` pairs, one a
    filer; None with fewer than ``min_filers`` usable ones."""
    if min_filers < 1:
        raise ValueError(f"min_filers must be at least 1, got {min_filers}")
    prices = [v / s for s, v in holdings if s > 0 and v > 0]
    return statistics.median(prices) if len(prices) >= min_filers else None


def close_on(closes: Mapping[date, float], period: date,
             reach_days: int = CLOSE_REACH_DAYS) -> tuple[date, float] | None:
    """The last close on or before ``period``, at most ``reach_days`` back
    (rule 4); None without one."""
    earliest = period - timedelta(days=reach_days)
    days = [d for d, c in closes.items() if earliest <= d <= period and c > 0]
    if not days:
        return None
    day = max(days)
    return day, closes[day]


def quarter_price(close: tuple[date, float] | None, median: float | None) -> Price | None:
    """Rule 4: the close where there is one, else the median filer's
    price, filled in; None without either."""
    if close is not None:
        return Price(close[1], CLOSE, f"the close of {close[0].isoformat()}")
    if median is not None:
        return Price(median, MEDIAN, "filled in: the median filer's value over shares")
    return None


# --------------------------------------------------------------- changes
def share_factor(splits: Sequence[Split], before: date, period: date) -> float:
    """Rule 5's :math:`\\prod b_j/a_j` over splits executed after ``before``
    up to and including ``period``: what last quarter's shares are
    multiplied by. ``split_factor`` is the price's factor, its inverse."""
    return 1.0 / split_factor(splits, before, period)


@dataclass(frozen=True)
class Change:
    """One holder's change from the quarter before (rule 5); ``before`` is
    split-adjusted. ``delta`` and ``pct`` are None where they mean
    nothing (new: no percent; not yet filed: no change yet)."""

    kind: str
    before: float
    delta: float | None
    pct: float | None


def change(now: float, before: float, status: str) -> Change:
    """Rule 5 for shares ``now`` and split-adjusted shares ``before``
    (zero for none), and the filer's ``status`` for the quarter."""
    if status not in (FILED, NOTICE, NOT_FILED):
        raise ValueError(f"status is one of {FILED!r}, {NOTICE!r}, {NOT_FILED!r}, "
                         f"not {status!r}")
    if now < 0 or before < 0:
        raise ValueError("shares can't be negative")
    if now > 0 and not before > 0:
        return Change(NEW, 0.0, now, None)
    if now > 0:
        delta = now - before
        if math.isclose(now, before, rel_tol=1e-9, abs_tol=1e-6):
            return Change(UNCHANGED, before, 0.0, 0.0)
        return Change(ADDED if delta > 0 else TRIMMED, before, delta, delta / before)
    if not before > 0:
        raise ValueError("a holder needs shares in one of the two quarters")
    if status == FILED:
        return Change(SOLD_OUT, before, -before, -1.0)
    if status == NOTICE:
        return Change(REPORTED_BY_ANOTHER, before, None, None)
    return Change(NOT_YET_FILED, before, None, None)


def filing_status(cik: int, period: str, filed: set[tuple[int, str]],
                  notices: set[tuple[int, str]]) -> str:
    """A filer's status for a quarter: a report wins over a notice."""
    if (cik, period) in filed:
        return FILED
    if (cik, period) in notices:
        return NOTICE
    return NOT_FILED


# --------------------------------------------------------------- figures
@dataclass(frozen=True)
class Outstanding:
    """The cover page's shares outstanding used for a quarter (rule 6), on
    the quarter's scale."""

    shares: float
    as_of: date


def outstanding_for(cover: Iterable[Fact], period: date,
                    splits: Sequence[Split] = ()) -> tuple[Outstanding | None, str]:
    """Rule 6's :math:`N(q)`: the cover-page count with the latest as-of date
    on or before ``period`` (the latest filed among equals), scaled across
    any split since; None and why without one that can be used."""
    count, why = cover_count((f for f in cover if f.end <= period.isoformat()), period)
    if count is None:
        return None, why
    as_of = date.fromisoformat(count.end)
    return Outstanding(count.value * share_factor(splits, as_of, period), as_of), ""


@dataclass(frozen=True)
class Figures:
    """A quarter's figures (rule 6). The shares are sums over holders; the
    shares outstanding may be missing, and so then are the two shares:
    ``no_count`` says why."""

    period: date
    holders: int
    shares: float
    shares_sole: float
    puts: float
    calls: float
    outstanding: Outstanding | None = None
    no_count: str = ""

    @property
    def institutional(self) -> float | None:
        """:math:`I_q`, uncapped."""
        return self.shares / self.outstanding.shares if self.outstanding else None

    @property
    def sole(self) -> float | None:
        """:math:`I^{\\text{sole}}_q`."""
        return self.shares_sole / self.outstanding.shares if self.outstanding else None


def figures(period: date, holdings: Iterable[Holding],
            outstanding: Outstanding | None = None, no_count: str = "") -> Figures:
    """Rule 6 over one holding a filer (each filer's lines already summed)."""
    held = list(holdings)
    return Figures(period, sum(1 for h in held if h.shares > 0), sum(h.shares for h in held),
                   sum(h.shares_sole for h in held), sum(h.puts for h in held),
                   sum(h.calls for h in held), outstanding, no_count)


@dataclass(frozen=True)
class Completeness:
    """How many of last quarter's holders have filed for this one (rule 6)."""

    filed: int
    of: int

    @property
    def share(self) -> float | None:
        return self.filed / self.of if self.of else None


def completeness(last_holders: Iterable[int], period: str, filed: set[tuple[int, str]],
                 notices: set[tuple[int, str]]) -> Completeness:
    """Of the filers who held shares last quarter, how many filed a report
    or a notice for ``period``."""
    held = set(last_holders)
    done = sum(1 for cik in held if (cik, period) in filed or (cik, period) in notices)
    return Completeness(done, len(held))


# --------------------------------------------------------------- treemap
def change_bin(c: Change) -> int | None:
    """Rule 8's step, 0 (down 50% or more) to 8 (up 50% or more, or new),
    of a holder's change; None for a holder with no shares now. The lower
    arm's bins include their upper edge and the upper arm's their lower
    edge, so the middle step is the open interval (-0.5%, 0.5%), as the
    Heatmap's bins are."""
    if c.kind == NEW:
        return 8
    if c.pct is None or c.kind not in (ADDED, TRIMMED, UNCHANGED):
        return None
    lower, upper = CHANGE_BIN_EDGES[:4], CHANGE_BIN_EDGES[4:]
    for i, edge in enumerate(lower):
        if c.pct <= edge:
            return i
    for i, edge in enumerate(reversed(upper)):
        if c.pct >= edge:
            return 8 - i
    return 4


@dataclass(frozen=True)
class MapSlice:
    """What the treemap draws (rule 8): the largest holders, as indexes into
    the list given, and the rest summed into one tile."""

    largest: tuple[int, ...]
    others_shares: float
    others_count: int


def map_slice(shares: Sequence[float], tiles: int = TREEMAP_TILES) -> MapSlice:
    """The ``tiles`` largest positive holdings among ``shares`` (one a
    holder), largest first, ties by position; the rest summed."""
    if tiles < 1:
        raise ValueError(f"tiles must be at least 1, got {tiles}")
    held = sorted((i for i, s in enumerate(shares) if s > 0), key=lambda i: (-shares[i], i))
    rest = held[tiles:]
    return MapSlice(tuple(held[:tiles]), sum(shares[i] for i in rest), len(rest))
