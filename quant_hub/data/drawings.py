r"""Your own lines on the Chart page's candles, and the ruler (D205;
``docs/chart-page-design.md``, sections 5 and 6).

This module holds the pure parts: what is kept of a line, and where it goes
on the candles drawn now. ``storage/drawing_store.py`` keeps the lines, and
``gui/candle_drawings.py`` draws and moves them. A line is yours. Nothing
here finds one, or says what a price near it means.

What is kept
------------
A level has one end and a trend line two. An end is the day it sits on, its
price :math:`L_0` as traded, and that day's traded close when you drew it,
:math:`C_0`. A trend line also remembers whether it was drawn on a log axis.

Where it goes
-------------
**A split** divides the stored prices before it. With :math:`C` that day's
close as stored now, the end's price on the stored traded candles is

.. math::  L_{\text{now}} = L_0 \, C / C_0,

or :math:`L_0` itself while :math:`|C / C_0 - 1| \le` ``CORRECTION``, which is
a corrected close or another source's, not a split. No list of splits is
needed: the end moves when its candle does. An end whose day has no stored
close takes the other end's :math:`C / C_0`. With neither, the line has no
place (``Surface.place`` gives None).

**Between the ends.** Slots count sessions. Let :math:`s_t` be 1 where the
bars before every later split are already divided by it. Where a source
leaves a split in, :math:`s_t` undoes it, for the candles before
(``chart_marks.Scale.undivided``). The ends go on the last bar's scale,
:math:`v = L_{\text{now}} / s`. The line :math:`v(t)` is straight between
them and beyond the second: in :math:`v` when it was drawn on a plain axis,
in :math:`\ln v` on a log one. A level is constant.

**On the candles drawn,** traded or adjusted,

.. math::  L(t) = f_t \, s_t \, v(t),

with :math:`f_t = A_t / P_t` the adjusted close over the traded one, 1 on
traded candles. As :math:`f_t > 0`, the line touches the same candles on
both: :math:`\text{low}_t \le s_t v(t) \iff f_t \text{low}_t \le f_t s_t
v(t)`. So :math:`f_t s_t` is a staircase, and the line steps with it, half
way between two candles.

With no traded series stored, a line sits on the adjusted prices, and
:math:`C_0` is an adjusted close. When traded ones arrive, :math:`C / C_0`
is what moves it onto them.

The ruler
---------
The change between two points, always from the earlier candle to the later
one, whichever way it was dragged (``measured``). It isn't kept.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

from quant_hub.data.chart_bars import ChartBars
from quant_hub.data.chart_marks import Scale
from quant_hub.data.market_summary import Split
from quant_hub.data.trading_calendar import FIRST_YEAR, trading_days

LEVEL, TREND = KINDS = ("level", "trend")
CORRECTION = 0.005        # a close that moved by less isn't a split (module docstring)
_CURVE = 96               # points along a line that is a curve on the axis shown


@dataclass(frozen=True)
class End:
    """Where a line is fixed (module docstring)."""

    day: date
    price: float
    close: float


@dataclass(frozen=True)
class Drawing:
    """One line as kept. ``key`` names it before it's stored, so it can be
    drawn, moved and deleted without waiting for the store."""

    key: str
    ticker: str
    kind: str
    ends: tuple[End, ...]                  # a trend line's, the earlier first
    log: bool
    made_at: datetime
    deleted_at: datetime | None = None

    def __post_init__(self) -> None:
        if self.kind not in KINDS or len(self.ends) != 1 + (self.kind == TREND):
            raise ValueError(f"not a line: {self.kind} with {len(self.ends)} ends")
        if any(not (math.isfinite(x) and x > 0) for e in self.ends for x in (e.price, e.close)):
            raise ValueError("a line's prices must be above zero")
        if self.kind == TREND and self.ends[0].day >= self.ends[1].day:
            raise ValueError("a trend line's ends are on two days, the earlier first")


@dataclass(frozen=True)
class DrawnLine:
    """A line on the candles drawn. x is in slots, and need not be whole."""

    drawing: Drawing
    slots: tuple[int, ...]                 # each end's; can be off the stored days
    values: tuple[float, ...]              # and its v (module docstring)
    starts: np.ndarray = field(repr=False)     # where each step of f·s begins, in slots
    factors: np.ndarray = field(repr=False)    # and its height

    def value(self, x) -> np.ndarray:
        """v at ``x``: the line on the last bar's traded scale."""
        x = np.asarray(x, dtype=float)
        if self.drawing.kind == LEVEL:
            return np.full(x.shape, self.values[0])
        (a, b), (va, vb) = self.slots, self.values
        share = (x - a) / (b - a)
        if self.drawing.log:
            with np.errstate(over="ignore"):
                return va * np.exp(share * math.log(vb / va))
        return va + share * (vb - va)

    def factor(self, x) -> np.ndarray:
        """f·s at ``x``; NaN before both are known."""
        at = np.searchsorted(self.starts - 0.5, x, side="right") - 1
        return self.factors[np.maximum(at, 0)]

    def at(self, x: float) -> float:
        """The line's price on the candles at ``x``; NaN before it begins."""
        if self.drawing.kind == TREND and x < self.slots[0]:
            return math.nan
        return float(self.value(x) * self.factor(x))

    @property
    def ends(self) -> tuple[tuple[int, float], ...]:
        """Each end's slot, and its price on the candles."""
        return tuple((slot, float(v * self.factor(slot)))
                     for slot, v in zip(self.slots, self.values, strict=True))

    def path(self, left: float, right: float, log: bool) -> tuple[np.ndarray, np.ndarray]:
        """The line from ``left`` to ``right`` as corners to join: x, and the
        price on the candles. ``log`` is the axis shown: a line drawn on the
        other one is a curve there, and gets more points. A trend line starts
        at its first end; a level crosses the whole view."""
        if self.drawing.kind == TREND:
            left = max(left, float(self.slots[0]))
        if left >= right:
            return np.empty(0), np.empty(0)
        steps = self.starts - 0.5
        edges = np.r_[left, steps[(steps > left) & (steps < right)], right]
        straight = self.drawing.kind == LEVEL or self.drawing.log == log
        points = 2 if straight else max(math.ceil(_CURVE / (len(edges) - 1)), 2)
        x = edges[:-1, None] + np.linspace(0.0, 1.0, points) * np.diff(edges)[:, None]
        price = self.value(x) * self.factor((edges[:-1] + edges[1:]) / 2.0)[:, None]
        x, price = x.ravel(), price.ravel()
        shown = np.isfinite(price) & (price > 0 if log else True)
        return x[shown], price[shown]


class Surface:
    """The candles as something to draw on: puts a kept line on them, and
    turns a point on them into an end to keep. ``quoted`` is the traded
    series when ``bars`` is the ``adjusted`` one, or None when it isn't
    stored; ``splits`` are the stored ones."""

    def __init__(self, bars: ChartBars, splits: Sequence[Split] = (),
                 quoted: ChartBars | None = None, adjusted: bool = False) -> None:
        self.unscaled = adjusted and quoted is None
        self._days = bars.days
        scale = Scale(bars, splits, quoted)
        self._ratio, self._undivided = scale.ratio, scale.undivided
        traded = bars if quoted is None else quoted
        self._closes = pd.Series(traded.close, index=traded.days[traded.slot])
        # An end sits on a day with a candle here and a traded close to keep.
        self._ends = bars.slot[bars.days[bars.slot].isin(self._closes.index)]
        factor = self._ratio * self._undivided
        steps = np.flatnonzero(np.r_[True, ~_same(factor[1:], factor[:-1])])
        self._starts, self._factors = steps, factor[steps]

    # -- a kept line on the candles -----------------------------------------
    def place(self, drawing: Drawing) -> DrawnLine | None:
        """``drawing`` on these candles, or None when they can't say where."""
        moved = [self._moved(end) for end in drawing.ends]
        known = [m for m in moved if m is not None]
        slots = tuple(self._slot(end.day) for end in drawing.ends)
        if not known or len(set(slots)) < len(slots):
            return None
        last = len(self._days) - 1
        values = tuple(
            end.price * (known[0] if m is None else m)
            / float(self._undivided[min(max(slot, 0), last)])
            for end, m, slot in zip(drawing.ends, moved, slots, strict=True))
        return DrawnLine(drawing, slots, values, self._starts, self._factors)

    def _moved(self, end: End) -> float | None:
        """C / C₀, or None when the day has no stored close."""
        now = self._closes.get(pd.Timestamp(end.day))
        if now is None:
            return None
        ratio = float(now) / end.close
        return 1.0 if abs(ratio - 1.0) <= CORRECTION else ratio

    def _slot(self, day: date) -> int:
        """The day's slot, counted on past either end of the stored days."""
        first, last = self._days[0].date(), self._days[-1].date()
        if day < first:
            since = max(day, date(FIRST_YEAR, 1, 1))
            return -len(trading_days(since, first - timedelta(days=1)))
        if day > last:
            return len(self._days) - 1 + len(trading_days(last + timedelta(days=1), day))
        return int(self._days.searchsorted(pd.Timestamp(day)))

    # -- a point on the candles as an end ------------------------------------
    def nearest(self, x: float) -> int | None:
        """The slot nearest ``x`` that an end can sit on, or None."""
        if not len(self._ends):
            return None
        i = int(np.searchsorted(self._ends, x))
        near = self._ends[max(i - 1, 0):i + 1]
        return int(min(near, key=lambda slot: abs(slot - x)))

    def end(self, x: float, price: float) -> End | None:
        """An end at ``price``, as drawn, on the candle nearest ``x``."""
        slot = self.nearest(x)
        if slot is None or not (math.isfinite(price) and price > 0):
            return None
        return self._end(slot, price / float(self._ratio[slot]))

    def _end(self, slot: int, traded: float) -> End:
        day = self._days[slot]
        return End(day.date(), traded, float(self._closes[day]))

    def level(self, x: float, price: float) -> End | None:
        """The same for a level, in whole cents from $1 up: what the axis
        shows is what's kept."""
        end = self.end(x, price)
        return end and replace(end, price=round(end.price, 2 if end.price >= 1 else 4))

    # -- moving one ------------------------------------------------------------
    def with_end(self, line: DrawnLine, i: int, x: float, price: float) -> Drawing | None:
        """The line with end ``i`` moved to a point, or None where it can't
        go. A trend line's end can pass the other one."""
        if line.drawing.kind == LEVEL:
            end = self.level(line.slots[0], price)
            return end and replace(line.drawing, ends=(end,))
        end, other = self.end(x, price), self._kept(line, 1 - i)
        if end is None or other is None or end.day == other.day:
            return None
        return replace(line.drawing, ends=tuple(sorted((end, other), key=lambda e: e.day)))

    def _kept(self, line: DrawnLine, i: int) -> End | None:
        """End ``i`` as it is, on today's scale: both ends are then kept with
        closes of one time."""
        slot = line.slots[i]
        return self.end(slot, line.ends[i][1]) if self.nearest(slot) == slot else line.drawing.ends[i]

    def shifted(self, line: DrawnLine, start: float, x: float, price: float) -> Drawing | None:
        """The whole line moved so that the point of it at ``start`` comes to
        ``price`` at ``x``, parallel to itself on the axis it was drawn on. It
        stops where either end would leave the stored days."""
        if line.drawing.kind == LEVEL:
            target = price * float(line.factor(line.slots[0]) / line.factor(x))
            return self.with_end(line, 0, x, target)
        if not len(self._ends) or not (math.isfinite(price) and price > 0):
            return None
        first, last = int(self._ends[0]), int(self._ends[-1])
        low, high = first - line.slots[0], last - line.slots[1]
        if low > high:                         # an end is off the stored days already
            return None
        by = min(max(round(x - start), low), high)
        was, now = float(line.value(start)), price / float(line.factor(x))
        ends = []
        for slot in line.slots:
            at = self.nearest(slot + by)       # a day with no bar takes the next one,
            v = float(line.value(at - by))     # and the line itself doesn't move for it
            v = v * now / was if line.drawing.log else v + now - was
            if not (math.isfinite(v) and v > 0):
                return None
            ends.append(self._end(at, v * float(self._undivided[at])))
        if ends[0].day >= ends[1].day:
            return None
        return replace(line.drawing, ends=tuple(ends))


def _same(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return (a == b) | (np.isnan(a) & np.isnan(b))


def measured(a: tuple[int, float], b: tuple[int, float]) -> str:
    """The change between two points, each a slot and a price, in words. From
    the earlier one; two on one candle go from ``a`` to ``b``."""
    (first, was), (last, now) = sorted((a, b), key=lambda point: point[0])
    n, change = last - first, now - was
    size = abs(change)
    text = f"{size:,.2f}" if max(was, now) >= 1 else f"{size:,.4f}"
    sign = "" if not text.strip("0.,") else "+" if change > 0 else "−"
    percent = f"{abs(now / was - 1):,.2%}"
    return (f"{sign}${text}  {sign if percent.strip('0.,%') else ''}{percent}  "
            f"{n:,} session{'' if n == 1 else 's'}")
