r"""Earnings (ER, D164): each results release, the stock's reaction to it,
and the session clock the priced move counts in.

ERa of ``docs/godel-er-design.md`` (approved as D164). This module is the
pure part: filings, closes and statements in, releases, reactions and
their history out. The priced move itself is ``models/earnings_move.py``,
which counts its sessions here.

1. The session clock (design 3.3)
---------------------------------
Total implied variance doesn't depend on the clock. The split between a
release and the ordinary days does, and ordinary variance arrives in NYSE
sessions (as VARIANCE I2's realized windows count it). From a moment
:math:`t_0` in New York to the close of day :math:`T`,

.. math::  N(T) = f + n(T)

- :math:`n(T)` counts the sessions after :math:`t_0`'s day, up to and
  including :math:`T` (``data/trading_calendar.py``). Equity options
  expire at that day's close, 16:00.
- :math:`f` is the share of :math:`t_0`'s own session still to come,
  :math:`(16{:}00 - t_0)/6.5\,\mathrm{h}`, clipped to :math:`[0, 1]`: 1
  before the open, 0 after the close, and 0 on a day without a session.

Counting the rest of the day evenly over the session's hours ignores the
overnight share of a day's variance. The error that leaves is a fraction
of one ordinary session's variance. Leaving the rest of the day out, as
VARIANCE I2 does, would add up to a whole one. Early closes (13:00)
aren't modelled, as in EVT.

2. The reaction (design 4)
--------------------------
A release is a results 8-K (item 2.02; amendments aren't releases), one a
day. EVT's ``session`` reads its acceptance time in New York: before the
open, that session reacts; during the session, that session; after the
close, or on a day without one, the next session. The reaction is the log
return over the reacting session, close to close,

.. math::  r = \ln\frac{C_R}{C_{R^-}}, \qquad r - r_{SPY},

where :math:`R^-` is the session before :math:`R` and the second is the
move against SPY over the same session (:math:`\beta = 1`, decision 6).

- **Both closes are needed.** A missing bar for either session leaves the
  reaction blank and names it (as VARIANCE I2 does).
- **A split-sized move** (``data/splits.py``, D57) is named and left out
  of the history. Adjusted closes (D38) have none; traded ones may.
- **Log returns** are compared with the priced move, which is a variance
  of log returns. The table shows percent moves, :math:`e^r - 1`.

3. The history, and how little a few releases say
-------------------------------------------------
Over the releases with a reaction: the count, the mean absolute move, the
root mean square, the largest, and the share that moved up. The root mean
square is what's set against the priced move (decision 3): under the
model, :math:`E[r^2] = s^2 + v` whatever the jump's shape.

**Its sampling error.** For :math:`n` normal reactions with mean 0 and
standard deviation :math:`\sigma`, :math:`n\,\mathrm{RMS}^2/\sigma^2 \sim
\chi^2_n`. Wilson and Hilferty's cube root makes it nearly normal:
:math:`(\chi^2_n/n)^{1/3} \approx N\!\left(1 - \tfrac{2}{9n},
\tfrac{2}{9n}\right)`. So the RMS over the true standard deviation lies,
with probability :math:`1 - 2\alpha`, in

.. math::  \left[1 - \tfrac{2}{9n} \mp z_{1-\alpha}\sqrt{\tfrac{2}{9n}}\right]^{3/2}.

At the 5th and 95th percentiles that's 0.58 to 1.39 for 8 releases (two
years), 0.74 to 1.25 for 20 and 0.81 to 1.18 for 40 (the exact
:math:`\chi^2` quantiles agree to 0.002 at 8). Fatter tails widen it. Two
years can't tell a 20% gap between priced and moved.

4. The quarter a release reports (design 5)
-------------------------------------------
The latest fiscal quarter in FA1's quarterly statements (D135) that ended
before the release, within ``QUARTER_DAYS`` of it. Its revenue and
diluted EPS, and each one's change from the same quarter a year before,
:math:`x/b - 1` for :math:`b > 0` (EM's growth rule).

- **Not yet filed:** a 10-Q or 10-K can come days after the 8-K. With no
  quarter stored and the release under ``FILING_LAG_DAYS`` old, the note
  says the filing may not be out yet; older, it says to fetch.
- **The fourth quarter's EPS** is missing for most companies: a 10-K
  reports the year's EPS, and FA1 never derives per-share figures.

5. Choosing the expiries (design 3.8 and 7)
-------------------------------------------
Two stored expiries after the release: :math:`T_1`, the first on or after
the reacting session (an expiry that day includes the whole session); and
:math:`T_2`, the first at least ``MIN_GAP_SESSIONS`` sessions after
:math:`T_1`. Quote errors in the release's variance are amplified by
:math:`N_2/(N_2 - N_1)` and :math:`N_1/(N_2 - N_1)`, so expiries one or
two sessions apart are skipped.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from statistics import NormalDist
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from quant_hub.data import trading_calendar
from quant_hub.data.company_events import Session, session
from quant_hub.data.filings import Filing
from quant_hub.data.splits import split_gaps
from quant_hub.data.statements import Cell, Period, Statements, Status

NEW_YORK = ZoneInfo("America/New_York")
MARKET_OPEN, MARKET_CLOSE = time(9, 30), time(16, 0)
SESSION_HOURS = 6.5
"""09:30 to 16:00: the hours over which the rest of a day is counted."""

MIN_GAP_SESSIONS = 4
"""Fewest sessions between the two expiries (module docstring, 5)."""

QUARTER_DAYS = 100
"""Most days from a quarter's end to the release that reports it. Results
come within about 45 days of a quarter and 60 of a year; a 10-K is due 60
to 90 days after the year ends."""

FILING_LAG_DAYS = 45
"""How long after a release its 10-Q or 10-K may still be pending: a
large filer's 10-Q is due 40 days after the quarter, and the release comes
first."""

INTERVAL_LEVEL = 0.90
"""The RMS interval's coverage: its 5th to 95th percentiles."""

NOT_FILED = "in the 10-Q or 10-K, not yet filed or fetched: Fetch from SEC on Financials"
NOT_STORED = "the quarter isn't in the stored statements: Fetch from SEC on Financials"
Q4_EPS = "a 10-K reports the year's EPS, not the fourth quarter's"


# ------------------------------------------------------- 1. the session clock

def rest_of_session(at: datetime) -> float:
    """:math:`f`: the share of ``at``'s session still to come (module
    docstring, 1). ``at`` must carry its time zone."""
    if at.tzinfo is None:
        raise ValueError("the time needs its zone")
    local = at.astimezone(NEW_YORK)
    if not trading_calendar.is_trading_day(local.date()):
        return 0.0
    close = datetime.combine(local.date(), MARKET_CLOSE, NEW_YORK)
    left = (close - local).total_seconds() / 3600.0 / SESSION_HOURS
    return min(max(left, 0.0), 1.0)


def sessions(at: datetime, day: date) -> float:
    """:math:`N(T) = f + n(T)`: sessions from ``at`` to ``day``'s close."""
    start = at.astimezone(NEW_YORK).date()
    if day < start:
        raise ValueError(f"{day} is before {start}")
    whole = len(trading_calendar.trading_days(start + timedelta(days=1), day))
    return rest_of_session(at) + whole


def expiry_day(at: datetime, dte: float) -> date:
    """The day an expiry ``dte`` calendar days after ``at`` falls on. IBKR's
    ``dte`` runs to 16:00 New York that day (``broker/option_chain.py``)."""
    if at.tzinfo is None:
        raise ValueError("the time needs its zone")
    return (at + timedelta(days=dte)).astimezone(NEW_YORK).date()


@dataclass(frozen=True)
class ExpiryChoice:
    """The two expiries a priced move uses, or why there aren't two."""

    first: date | None
    second: date | None
    note: str = ""

    @property
    def found(self) -> bool:
        return self.first is not None and self.second is not None


def choose_expiries(expiries: Iterable[date], reaction: date,
                    min_gap: int = MIN_GAP_SESSIONS) -> ExpiryChoice:
    """:math:`T_1` and :math:`T_2` (module docstring, 5)."""
    if min_gap < 1:
        raise ValueError("the gap must be at least one session")
    after = sorted({d for d in expiries if d >= reaction})
    if not after:
        return ExpiryChoice(None, None, f"no stored expiry on or after {reaction}")
    first = after[0]
    for second in after[1:]:
        if len(trading_calendar.trading_days(first + timedelta(days=1), second)) >= min_gap:
            return ExpiryChoice(first, second)
    return ExpiryChoice(first, None, f"no stored expiry {min_gap} sessions after {first}")


# ---------------------------------------------------------- 2. the reaction

@dataclass(frozen=True)
class Release:
    """One results release: the day the market saw it, and its session."""

    seen: date
    session: Session | None
    accession: str = ""

    @property
    def reacting(self) -> date | None:
        return self.session.reacting if self.session else None


def releases(filings: Iterable[Filing]) -> list[Release]:
    """A company's results releases, oldest first: its 8-Ks with item 2.02,
    one a day (the earliest accepted)."""
    found: dict[date, Release] = {}
    for filing in sorted(filings, key=lambda f: (f.accepted or f.filed, f.accession)):
        if filing.form.upper() != "8-K" or "2.02" not in {i.strip() for i in
                                                         filing.items.split(",")}:
            continue
        seen = session(filing.accepted)
        day = seen.at.date() if seen else date.fromisoformat(filing.filed)
        found.setdefault(day, Release(day, seen, filing.accession))
    return [found[d] for d in sorted(found)]


def closes_by_day(closes: pd.Series) -> dict[date, float]:
    """Daily closes keyed by session date (time zones dropped)."""
    index = pd.DatetimeIndex(closes.index)
    return {stamp.date(): float(value) for stamp, value in zip(index, closes.to_numpy())
            if math.isfinite(float(value)) and float(value) > 0}


def previous_session(day: date) -> date:
    """The trading day before ``day``."""
    day -= timedelta(days=1)
    while not trading_calendar.is_trading_day(day):
        day -= timedelta(days=1)
    return day


def session_return(closes: Mapping[date, float], day: date) -> float | None:
    """:math:`\\ln(C_R / C_{R^-})`, or None without both bars."""
    before = previous_session(day)
    if day not in closes or before not in closes:
        return None
    return math.log(closes[day] / closes[before])


@dataclass(frozen=True)
class Reaction:
    """A release's reaction (module docstring, 2), in log returns."""

    release: Release
    stock: float | None
    market: float | None
    note: str = ""
    split_sized: bool = False

    @property
    def against(self) -> float | None:
        """The move against SPY, :math:`r - r_{SPY}`."""
        if self.stock is None or self.market is None:
            return None
        return self.stock - self.market

    @property
    def move(self) -> float | None:
        """As a percent move, :math:`e^r - 1`."""
        return None if self.stock is None else math.expm1(self.stock)

    @property
    def usable(self) -> bool:
        """Counts in the history: measured, and not split-sized."""
        return self.stock is not None and not self.split_sized


def reactions(found: Sequence[Release], closes: pd.Series,
              market: pd.Series | None = None, symbol: str = "the stock",
              benchmark: str = "SPY") -> list[Reaction]:
    """Each release's reaction from ``closes``, and SPY's from ``market``."""
    stock = closes_by_day(closes)
    spy = closes_by_day(market) if market is not None else {}
    frame = pd.DataFrame({"close": closes.astype(float)})
    frame.index = pd.DatetimeIndex(frame.index).tz_localize(None).normalize()
    gaps = {g.day.date(): g.ratio for g in split_gaps(frame)} if len(frame) > 1 else {}
    out = []
    for release in found:
        day = release.reacting
        if day is None:
            out.append(Reaction(release, None, None, "no acceptance time to find its session by"))
            continue
        r = session_return(stock, day)
        m = session_return(spy, day) if spy else None
        notes = []
        if r is None:
            notes.append(f"no {symbol} bar for {day} or the session before")
        if m is None and r is not None:
            notes.append(f"no {benchmark} bar for {day} or the session before")
        split = day in gaps
        if split:
            notes.append(f"a {gaps[day]} split-sized move on {day}: left out of the history")
        out.append(Reaction(release, r, m, "; ".join(notes), split))
    return out


# ----------------------------------------------------------- 3. the history

@dataclass(frozen=True)
class History:
    """The reactions' figures (module docstring, 3), in log returns."""

    count: int
    mean_absolute: float
    rms: float
    largest: Reaction
    up_share: float
    left_out: int

    @property
    def interval(self) -> tuple[float, float]:
        return rms_interval(self.count)


def history(found: Iterable[Reaction]) -> History | None:
    """The figures over the usable reactions, or None without any."""
    found = list(found)
    usable = [r for r in found if r.usable]
    if not usable:
        return None
    moves = np.array([r.stock for r in usable], dtype=float)
    largest = max(usable, key=lambda r: abs(r.stock))
    return History(count=len(usable), mean_absolute=float(np.mean(np.abs(moves))),
                   rms=float(np.sqrt(np.mean(moves**2))), largest=largest,
                   up_share=float(np.mean(moves > 0)),
                   left_out=sum(1 for r in found if r.stock is not None and r.split_sized))


def rms_interval(count: int, level: float = INTERVAL_LEVEL) -> tuple[float, float]:
    """Where the RMS of ``count`` normal reactions falls, over the true
    standard deviation, with probability ``level`` (Wilson–Hilferty,
    module docstring 3)."""
    if count < 1:
        raise ValueError("needs at least one reaction")
    if not 0 < level < 1:
        raise ValueError("the level must be between 0 and 1")
    z = NormalDist().inv_cdf(0.5 + level / 2)
    c = 2.0 / (9.0 * count)
    low = max(1.0 - c - z * math.sqrt(c), 0.0)
    return low**1.5, (1.0 - c + z * math.sqrt(c)) ** 1.5


@dataclass(frozen=True)
class PricedAgainstMoved:
    """The priced moves' RMS against the reactions' RMS, over releases with
    both (decision 3). Priced moves are averaged in variance."""

    count: int
    priced: float
    moved: float

    @property
    def interval(self) -> tuple[float, float]:
        return rms_interval(self.count)


def priced_against_moved(pairs: Iterable[tuple[float, float]]) -> PricedAgainstMoved | None:
    """``pairs`` are (priced variance of the reacting session, its log
    reaction). None without any."""
    pairs = [(v, r) for v, r in pairs if v is not None and r is not None]
    if not pairs:
        return None
    variances = np.array([v for v, _ in pairs], dtype=float)
    if np.any(variances < 0):
        raise ValueError("a priced variance can't be negative")
    moves = np.array([r for _, r in pairs], dtype=float)
    return PricedAgainstMoved(len(pairs), float(np.sqrt(np.mean(variances))),
                              float(np.sqrt(np.mean(moves**2))))


# ---------------------------------------------------------- 4. the quarter

@dataclass(frozen=True)
class QuarterFigures:
    """The quarter a release reports, with revenue and diluted EPS and their
    change from a year before; ``note`` says what's missing."""

    period: Period | None
    revenue: Cell | None = None
    revenue_change: float | None = None
    eps: Cell | None = None
    eps_change: float | None = None
    note: str = ""


def _change(cell: Cell | None, base: Cell | None) -> float | None:
    if cell is None or base is None or cell.value is None or base.value is None:
        return None
    if cell.status is Status.MISSING or base.status is Status.MISSING or not base.value > 0:
        return None
    return cell.value / base.value - 1.0


def quarter_for(release: date, statements: Statements, today: date) -> QuarterFigures:
    """Module docstring, 4. ``statements`` is FA1's quarterly view."""
    if statements.view != "quarterly":
        raise ValueError("needs the quarterly statements")
    candidates = [(i, p) for i, p in enumerate(statements.periods)
                  if p.quarter and p.end < release and (release - p.end).days <= QUARTER_DAYS]
    if not candidates:
        recent = (today - release).days <= FILING_LAG_DAYS
        return QuarterFigures(None, note=NOT_FILED if recent else NOT_STORED)
    index, period = max(candidates, key=lambda c: c[1].end)
    before = next((i for i, p in enumerate(statements.periods)
                   if p.quarter == period.quarter and p.fiscal_year == period.fiscal_year - 1),
                  None)

    def cells(key: str) -> tuple[Cell | None, Cell | None]:
        if key not in statements.rows:
            return None, None
        row = statements.row(key)
        return row[index], (row[before] if before is not None else None)

    revenue, revenue_before = cells("revenue")
    eps, eps_before = cells("eps_diluted")
    note = Q4_EPS if (period.quarter == 4 and (eps is None or eps.status is Status.MISSING)) else ""
    return QuarterFigures(period, revenue, _change(revenue, revenue_before), eps,
                          _change(eps, eps_before), note)
