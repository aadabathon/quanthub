r"""Your own price levels, day's moves and dates, checked a session at a time
(AL, D184; ``docs/godel-alerts-design.md``).

This module holds the pure parts: the conditions and their text form, and
the replay that decides when one is met. The store keeps the alerts, the
service fetches the sessions and runs the replay (``services/alerts.py``).
An alert only tells you. Nothing here says buy or sell, or trades.

The conditions
--------------
==================  ==============================  ========================
Kind                Met when                        Text form
==================  ==============================  ========================
``close``           the session closes at or        ``MSFT close <= 400``
                    beyond the level
``touch``           the session's low (``<=``) or   ``AAPL touch >= 300``
                    high (``>=``) reaches it
``day``             the close is at least x% from   ``SPY day <= -3%``
                    the close before
``date``            the day comes                   ``MSFT date 2027-03-15``
==================  ==============================  ========================

``MSFT <= 400``, with no kind, means the close. A price or a date is met
once. A day's move is met on every session that makes it.

The level across a split
------------------------
Prices are as traded (D38, D142), so a level is on the scale of the day it
was set. A split executed on day :math:`e` puts every trade from :math:`e`
on at the new scale. For session :math:`t`, with the level :math:`L` set on
day :math:`b`,

.. math::

   L_t = L \prod_{s:\; b < e_s \le t} \frac{\text{from}_s}{\text{to}_s},

``market_summary.split_factor``, the rule Movers uses for a day's change.
A 4-for-1 split (from 1, to 4) turns 400 into 100. Comparing :math:`c_t`
with :math:`L_t` is the same as comparing the split-adjusted close with a
fixed :math:`L`, since both sides are multiplied by one positive factor;
a test holds the two to the same answer on simulated paths.

**A day's move** is from the ticker's close before, :math:`c_p`, on
:math:`t`'s scale:

.. math::

   m_t = \frac{c_t}{c_p \prod_{s:\; p < e_s \le t} \text{from}_s/\text{to}_s} - 1.

:math:`p` is the last session the ticker traded in. That's the session
before, except after a halt, where the move runs from the last close there
was.

**Dividends don't move a level:** it's a price as traded, the one your
broker shows.

**Equality counts,** as "at or beyond" says. Both comparisons allow
``TOLERANCE``, a relative 1e-9. It absorbs the last bits of a float after a
3-for-2 split, and is far below a hundredth of a cent on any price.

The replay
----------
``replay`` walks the sessions in order from the last one looked at:

- **The first session** (``first_session``) is the first to close after the
  alert was set, or for a touch the first to open after: the day's low
  doesn't say when it was, so a session already under way can't count.
- **A price alert stops at the first session that meets it.** Ten more days
  below the level are still one event, dated by its session and not by the
  run that found it.
- **Waiting.** A price already beyond its level when the alert is set can
  first have to come back: until a session closes on the other side, nothing
  counts. An alert set between the close and Massive's evening update (8:15
  PM) was compared with the day before's, so the first replay reads the close
  before its first session: on the other side, the price has come back.
- **A session the ticker didn't trade in** can't be judged. The replay goes
  past it (``Progress.looked``) without counting it as checked
  (``Progress.checked``), so the gap shows until the ticker trades again.
- **In pieces or at once, the events are the same.** What the next replay
  needs is in ``Progress`` and the close before, so a run that catches up a
  week finds what seven daily runs would have.

**A gap the size of a split, with none listed** (``splits.split_gaps``, D57)
still counts, and says so: holding it back could hide a real fall.

Not modeled: early closes. An alert set after 13:00 on a half day still
takes that day's close as its first.

Units: levels and prices in dollars as traded, a day's move as a fraction
(-0.03 is a 3% fall), times in New York.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta

import pandas as pd

from quant_hub.data.market_summary import DayRow, Split, split_factor
from quant_hub.data.splits import split_gaps
from quant_hub.data.trading_calendar import is_trading_day, trading_days

CLOSE, TOUCH, DAY, DATE = "close", "touch", "day", "date"
PRICE_KINDS = (CLOSE, TOUCH, DAY)              # the ones that need sessions
LEVEL_KINDS = (CLOSE, TOUCH)                   # the ones with a price level
BELOW, ABOVE = "<=", ">="
#: An alert's state. "Not checked" isn't one: it's how far behind the
#: sessions an alert is, so it can't be stored wrong (``behind``).
WATCHING, MET, ENDED = "watching", "met", "ended"
#: Your answers to a met alert.
ACTED, KEPT, DROPPED = "acted", "kept", "dropped"
ANSWERS = (ACTED, KEPT, DROPPED)
#: How an alert ended.
ANSWERED, BY_YOU, REPLACED, EXPIRED = "answered", "by you", "replaced", "end date"

OPENS, CLOSES = time(9, 30), time(16, 0)       # New York
TOLERANCE = 1e-9                               # relative (module docstring)

_TICKER = r"[A-Za-z][A-Za-z0-9./-]*"
_PRICE = re.compile(rf"^({_TICKER})\s+(?:(close|touch|day)\s+)?(<=|>=)\s*"
                    r"([+-]?)\$?(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)\s*(%?)$", re.IGNORECASE)
_PREFERRED = re.compile(r"[A-Z]+p[A-Z]|[A-Z]{2,}p")
_DATE = re.compile(rf"^(?:({_TICKER})\s+)?date\s+(\d{{4}}-\d{{2}}-\d{{2}})$", re.IGNORECASE)
FORMS = ('"MSFT close <= 400", "AAPL touch >= 300", "SPY day <= -3%" or '
         '"MSFT date 2027-03-15"')


def plain(x: float) -> str:
    """A price or a percent as you'd type it: no trailing zeros, and none of
    a float's last bits."""
    return f"{x:.10g}"


def price(x: float) -> str:
    """A price as shown: cents, or four decimals under a dollar."""
    return f"{x:,.2f}" if abs(x) >= 1.0 else f"{x:,.4f}"


# -------------------------------------------------------------- conditions
@dataclass(frozen=True)
class Condition:
    """What an alert watches for (module docstring). ``level`` is dollars
    for a price and a fraction for a day's move."""

    kind: str
    ticker: str = ""
    op: str = ""
    level: float | None = None
    day: date | None = None

    def __post_init__(self) -> None:
        if self.kind == DATE:
            if self.day is None or self.op or self.level is not None:
                raise ValueError("a date alert has a day, and no level")
            return
        if self.kind not in PRICE_KINDS:
            raise ValueError(f"no condition {self.kind!r}: try {FORMS}")
        if not self.ticker or self.day is not None:
            raise ValueError("a price alert has a ticker, and no day")
        if self.op not in (BELOW, ABOVE):
            raise ValueError("a level is met at or below it (<=) or at or above it (>=)")
        if self.level is None or not math.isfinite(self.level):
            raise ValueError("a price alert needs a level")
        if self.kind == DAY:
            if self.op == BELOW and not -1.0 < self.level < 0.0:
                raise ValueError("a day's fall is below zero and above -100%, as in "
                                 '"SPY day <= -3%"')
            if self.op == ABOVE and not self.level > 0.0:
                raise ValueError('a day\'s rise is above zero, as in "SPY day >= 3%"')
        elif not self.level > 0.0:
            raise ValueError("a price level is above zero")

    @property
    def text(self) -> str:
        """The form ``parse`` reads back."""
        if self.kind == DATE:
            return f"{self.ticker} date {self.day}".strip()
        level = f"{plain(self.level * 100)}%" if self.kind == DAY else plain(self.level)
        return f"{self.ticker} {self.kind} {self.op} {level}"

    @property
    def words(self) -> str:
        """The same, as a sentence."""
        if self.kind == DATE:
            return f"{self.ticker} on {self.day}" if self.ticker else f"on {self.day}"
        side = "at or below" if self.op == BELOW else "at or above"
        if self.kind == DAY:
            what = "falls" if self.op == BELOW else "rises"
            return f"{self.ticker} {what} {plain(abs(self.level) * 100)}% or more in a day"
        verb = "closes" if self.kind == CLOSE else "trades"
        return f"{self.ticker} {verb} {side} {plain(self.level)}"


def parse(text: str) -> Condition:
    """A condition from its text form (module docstring)."""
    line = " ".join(text.split())
    found = _DATE.match(line)
    if found:
        try:
            day = date.fromisoformat(found.group(2))
        except ValueError as exc:
            raise ValueError(f"{found.group(2)} isn't a day: {exc}") from None
        return Condition(DATE, _ticker(found.group(1) or ""), day=day)
    found = _PRICE.match(line)
    if not found:
        raise ValueError(f"can't read {text!r}: try {FORMS}")
    ticker, kind, op, sign, digits, percent = found.groups()
    kind = (kind or CLOSE).lower()
    if bool(percent) != (kind == DAY):
        raise ValueError(f"{text!r}: a day's move is a percent, and a price isn't: try {FORMS}")
    level = float(digits.replace(",", "")) * (-1.0 if sign == "-" else 1.0)
    return Condition(kind, _ticker(ticker), op, level / 100.0 if percent else level)


def is_preferred(ticker: str) -> bool:
    """Whether it's Massive's spelling of a preferred, "TpC". In capitals it can
    be another company's stock."""
    return _PREFERRED.fullmatch(ticker) is not None


def _ticker(text: str) -> str:
    """Massive's spelling: BRK-B and BRK/B are BRK.B."""
    if is_preferred(text):
        raise ValueError(f"{text} is a preferred, and alerts don't cover those")
    return re.sub(r"[/-]", ".", text.upper())


# ----------------------------------------------------------------- records
@dataclass(frozen=True)
class Progress:
    """How far an alert has been replayed (module docstring)."""

    looked: date | None = None       # the last session replayed
    checked: date | None = None      # the last one that could be judged
    waiting: bool = False            # the price has to come back first


@dataclass(frozen=True)
class Event:
    """An alert met in one session, or on its date, and your answer.
    ``level`` is on the session's scale; a day's move has the close that
    would just have made it."""

    day: date
    level: float | None = None
    open: float | None = None
    high: float | None = None
    low: float | None = None
    close: float | None = None
    note: str = ""
    found_at: datetime | None = None
    notified: bool | None = None     # whether Windows took its notification; None: not asked
    answer: str = ""
    answer_why: str = ""
    answered_at: datetime | None = None


@dataclass(frozen=True)
class Alert:
    """One alert as kept. ``why`` and ``plan`` are your own words: Quant Hub
    never writes either. ``set_at`` is New York's time."""

    condition: Condition
    set_at: datetime
    why: str
    plan: str = ""
    until: date | None = None
    state: str = WATCHING
    progress: Progress = Progress()
    problem: str = ""                # why the last check couldn't finish
    cik: int | None = None           # the company when it was set
    replaces: int | None = None      # the alert this one changed
    ended_at: datetime | None = None
    ended: str = ""
    id: int | None = None

    @property
    def set_day(self) -> date:
        """The day whose scale the level is on."""
        return self.set_at.date()


# ---------------------------------------------------------------- sessions
def first_session(kind: str, set_at: datetime) -> date:
    """The first session an alert set at ``set_at`` (New York) can be met
    in (module docstring)."""
    day, edge = set_at.date(), OPENS if kind == TOUCH else CLOSES
    if is_trading_day(day) and set_at.time() < edge:
        return day
    return next_session(day)


def next_session(day: date) -> date:
    """The NYSE session after ``day``."""
    day += timedelta(days=1)
    while not is_trading_day(day):
        day += timedelta(days=1)
    return day


def sessions_due(alert: Alert, through: date) -> list[date]:
    """The sessions still to replay, oldest first, up to ``through`` or the
    alert's end date."""
    start = first_session(alert.condition.kind, alert.set_at)
    if alert.progress.looked is not None:
        start = max(start, alert.progress.looked + timedelta(days=1))
    return trading_days(start, through if alert.until is None else min(through, alert.until))


def behind(alert: Alert, through: date) -> list[date]:
    """The sessions up to ``through`` this alert should have been judged in
    and wasn't: not fetched, not run, or no trades. Any makes it "not
    checked"."""
    start = first_session(alert.condition.kind, alert.set_at)
    if alert.progress.checked is not None:
        start = max(start, alert.progress.checked + timedelta(days=1))
    return trading_days(start, through if alert.until is None else min(through, alert.until))


def expired(alert: Alert) -> bool:
    """Whether every session up to the end date has been replayed."""
    return (alert.until is not None and alert.progress.looked is not None
            and next_session(alert.progress.looked) > alert.until)


# ------------------------------------------------------------------ levels
def level_on(condition: Condition, set_day: date, day: date, splits: Iterable[Split]) -> float:
    """The level on ``day``'s scale: :math:`L_t` (module docstring). For a
    day before it was set, the splits between are undone."""
    if day >= set_day:
        return condition.level * split_factor(splits, set_day, day)
    return condition.level / split_factor(splits, day, set_day)


def beyond(op: str, value: float, level: float) -> bool:
    """Whether ``value`` is at or beyond ``level`` on ``op``'s side."""
    slack = TOLERANCE * abs(level)
    return value <= level + slack if op == BELOW else value >= level - slack


def already_met(condition: Condition, set_day: date, day: date, close: float,
                splits: Iterable[Split]) -> bool:
    """Whether the close of ``day``, on or before the day the alert is set,
    is beyond the level already."""
    return (condition.kind in LEVEL_KINDS
            and beyond(condition.op, close, level_on(condition, set_day, day, splits)))


# ------------------------------------------------------------------ replay
@dataclass(frozen=True)
class Replay:
    """What a replay found: where it got to, each event, and any
    split-sized gap in a session that didn't meet the condition."""

    progress: Progress
    events: tuple[Event, ...] = ()
    warnings: tuple[str, ...] = ()


def replay(condition: Condition, set_day: date, progress: Progress,
           sessions: Sequence[tuple[date, DayRow | None]], splits: Sequence[Split] = (),
           previous: tuple[date, float] | None = None) -> Replay:
    """Walk ``sessions`` in order (module docstring). Each is a day with the
    ticker's row, None when it didn't trade. ``previous`` is its last close
    before them, with its day, as traded then."""
    if condition.kind not in PRICE_KINDS:
        raise ValueError("a date needs no replay")
    days = [d for d, _ in sessions]
    if days != sorted(set(days)) or (days and progress.looked and days[0] <= progress.looked):
        raise ValueError("sessions are replayed once each, in order")
    if progress.waiting and progress.looked is None and previous is not None:
        progress = replace(progress, waiting=beyond(
            condition.op, previous[1], level_on(condition, set_day, previous[0], splits)))
    events, warnings = [], []
    for day, row in sessions:
        progress = replace(progress, looked=day)
        if row is None:
            continue
        base = None if previous is None else (
            previous[0], previous[1] * split_factor(splits, previous[0], day))
        previous = (day, row.close)
        if condition.kind == DAY and base is None:
            continue                                   # no close before it to move from
        progress = replace(progress, checked=day)
        gap = _split_sized(base, day, row)
        event, progress = _judge(condition, set_day, progress, day, row, splits, base)
        if event is None:
            warnings += [f"{condition.ticker} {gap}"] if gap else []
            continue
        events.append(replace(event, note="; ".join(p for p in (event.note, gap) if p)))
        if condition.kind != DAY:
            break
    return Replay(progress, tuple(events), tuple(warnings))


def _judge(condition: Condition, set_day: date, progress: Progress, day: date, row: DayRow,
           splits: Sequence[Split], base: tuple[date, float] | None
           ) -> tuple[Event | None, Progress]:
    """One session against the condition: the event if it's met, and the
    progress, which stops waiting once the price has come back."""
    if condition.kind == DAY:
        level = base[1] * (1.0 + condition.level)
        if not beyond(condition.op, row.close, level):
            return None, progress
        note = f"{row.close / base[1] - 1.0:+.1%} from {price(base[1])} on {base[0]}"
        return _event(day, level, row, note), progress
    level = level_on(condition, set_day, day, splits)
    if progress.waiting:
        came_back = not beyond(condition.op, row.close, level)
        return None, replace(progress, waiting=not came_back)
    reached = (row.close if condition.kind == CLOSE else
               row.low if condition.op == BELOW else row.high)
    if not beyond(condition.op, reached, level):
        return None, progress
    notes, shown = [], plain(condition.level)
    if not math.isclose(level, condition.level, rel_tol=TOLERANCE):
        notes.append(f"{shown} is {price(level)} since the split")
        shown = price(level)
    if row.open < level if condition.op == BELOW else row.open > level:
        side = "below" if condition.op == BELOW else "above"
        notes.append(f"opened at {price(row.open)}, already {side} {shown}")
    return _event(day, level, row, "; ".join(notes)), progress


def _event(day: date, level: float, row: DayRow, note: str) -> Event:
    return Event(day, level, row.open, row.high, row.low, row.close, note)


def _split_sized(base: tuple[date, float] | None, day: date, row: DayRow) -> str:
    """What to say of an overnight gap the size of a split when the listed
    splits don't explain it (D57), else ""."""
    if base is None:
        return ""
    gaps = split_gaps(pd.DataFrame({"open": [base[1], row.open], "close": [base[1], row.close]},
                                   index=pd.DatetimeIndex([base[0], day])))
    return "" if not gaps else (f"opened {day} at {gaps[0].gap:.2f} times the close before, the "
                                f"size of a {gaps[0].ratio} split, and none is listed: this may "
                                "be an unlisted split")
