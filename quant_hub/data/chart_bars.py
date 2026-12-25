r"""One security's daily bars laid out for a candle chart: a slot a session,
and the week and month candles built from the days (the Chart page, G;
``docs/godel-chart-design.md``, D183).

Slots
-----
The chart's horizontal axis counts **sessions**, not calendar days, so
weekends and holidays take no room. ``ChartBars.days`` lists the slots:
every NYSE trading day from the first stored bar to the last, and any
stored bar the calendar calls closed. A trading day with no stored bar
keeps its slot, empty: a gap in the store is shown, never filled (as on
Prices, D133). Before 1998, where the calendar isn't modeled, only stored
bars have slots.

``ChartBars.slot[i]`` is the slot of stored bar ``i``. Everything computed
on bars (the indicators) is drawn at those slots.

Bars with only a close
----------------------
A CSV can hold closes alone. Such a bar becomes a flat one at its close, so
it draws as a dash: a missing open is the close, a missing high the larger
of open and close, a missing low the smaller. ``only_close`` marks them, and
``closes_only`` says no bar had more, where the chart draws a line instead.

Candles of a week or a month
----------------------------
When a day is too narrow to draw (``unit_for``), the days of a calendar week
(Monday on) or month become one candle:

.. math::

    O = O_{\text{first}}, \quad H = \max_i H_i, \quad L = \min_i L_i,
    \quad C = C_{\text{last}}, \quad V = \sum_i V_i

over its stored bars. The candle spans the slots of its own sessions, so it
sits where its days would. Volume is NaN when no day has any. A period with
no stored bar has no candle.

The width a candle needs is :math:`w \cdot p \ge` ``MIN_CANDLE_PX``, where
:math:`p` is pixels a slot and :math:`w` is 1, 5 or 21 sessions. The finest
unit that satisfies it is drawn, and months when none does.

The % axis's base
-----------------
A price :math:`P` reads :math:`P/B - 1`, with :math:`B` the last stored
close **before** the first session in view. So a window's last close reads
the window's change exactly as Prices' summary has it (D133). With nothing
stored before the view, :math:`B` is the first close in it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import numpy as np
import pandas as pd

from quant_hub.data.price_table import window_bounds
from quant_hub.data.trading_calendar import FIRST_YEAR, trading_days
from quant_hub.data.types import PriceHistory

#: The page's windows, shortest first (Prices' rule for each, D133).
WINDOWS = ("1M", "3M", "6M", "YTD", "1Y", "2Y", "5Y", "All")

DAY, WEEK, MONTH = "day", "week", "month"
SESSIONS = {DAY: 1, WEEK: 5, MONTH: 21}
"""About how many sessions a full candle of each unit spans."""

MIN_CANDLE_PX = 3.0
"""The narrowest candle that still shows its body beside its wick."""


@dataclass(frozen=True)
class Candles:
    """Candles of one unit, oldest first, one entry each."""

    unit: str
    first: np.ndarray = field(repr=False)     # the candle's first slot
    last: np.ndarray = field(repr=False)      # and its last
    open: np.ndarray = field(repr=False)
    high: np.ndarray = field(repr=False)
    low: np.ndarray = field(repr=False)
    close: np.ndarray = field(repr=False)
    volume: np.ndarray = field(repr=False)    # NaN where none is stored
    end: np.ndarray = field(repr=False)       # the stored bar (its index) it closes on

    def __len__(self) -> int:
        return len(self.first)

    @property
    def center(self) -> np.ndarray:
        return (self.first + self.last) / 2.0

    def between(self, left: float, right: float) -> slice:
        """The candles any part of which lies in slots ``left`` to ``right``."""
        lo = int(np.searchsorted(self.last, left - 0.5, side="left"))
        hi = int(np.searchsorted(self.first, right + 0.5, side="right"))
        return slice(lo, max(lo, hi))

    def at(self, slot: int) -> int | None:
        """The candle over ``slot``, or None: a missing day, or a week or
        month with nothing stored."""
        i = int(np.searchsorted(self.first, slot, side="right")) - 1
        return i if i >= 0 and slot <= self.last[i] else None


@dataclass(frozen=True)
class Base:
    """What the % axis counts from (module docstring)."""

    day: date
    close: float
    in_view: bool          # the view's own first close: nothing is stored before it


@dataclass(frozen=True)
class ChartBars:
    """One series on its slots (module docstring)."""

    symbol: str
    source: str
    basis: str
    days: pd.DatetimeIndex = field(repr=False)     # one a slot
    slot: np.ndarray = field(repr=False)           # one a stored bar, increasing
    close: np.ndarray = field(repr=False)          # one a stored bar
    only_close: np.ndarray = field(repr=False)     # one a stored bar
    candles: dict[str, Candles] = field(repr=False)    # by unit
    splits: tuple[tuple[int, str], ...] = ()       # (slot, "×0.50 on Jun 21, 2000 (2:1)")

    @property
    def missing(self) -> int:
        """Trading days with no stored bar."""
        return len(self.days) - len(self.slot)

    @property
    def closes_only(self) -> bool:
        return bool(self.only_close.all())

    def stored(self, slot: int) -> int | None:
        """The stored bar at ``slot``, or None for a missing day."""
        i = int(np.searchsorted(self.slot, slot))
        return i if i < len(self.slot) and self.slot[i] == slot else None

    def window(self, name: str) -> tuple[int, int]:
        """The first and last slot of a window ending on the last bar."""
        first, last = self.days[0].date(), self.days[-1].date()
        start, _end = window_bounds(name, first, last)
        lo = int(self.days.searchsorted(pd.Timestamp(start), side="left"))
        return min(lo, len(self.days) - 1), len(self.days) - 1

    def base(self, slot: int) -> Base:
        """The % axis's base for a view starting at ``slot``."""
        i = int(np.searchsorted(self.slot, slot, side="left"))
        in_view = i == 0
        i = 0 if in_view else i - 1
        return Base(self.days[self.slot[i]].date(), float(self.close[i]), in_view)


def unit_for(px_per_slot: float) -> str:
    """The finest unit whose candle is at least ``MIN_CANDLE_PX`` wide."""
    for unit, sessions in SESSIONS.items():
        if sessions * px_per_slot >= MIN_CANDLE_PX:
            return unit
    return MONTH


def chart_bars(history: PriceHistory) -> ChartBars:
    """``history``'s daily bars on their slots, with every unit's candles."""
    frame = history.frame
    stored = pd.DatetimeIndex(frame.index).normalize()
    days = _slots(stored)
    slot = days.get_indexer(stored)

    def column(name: str) -> np.ndarray:
        if name not in frame:
            return np.full(len(frame), np.nan)
        return frame[name].to_numpy(dtype=float)

    close = column("close")
    raw_open, raw_high, raw_low = column("open"), column("high"), column("low")
    only_close = np.isnan(raw_open) & np.isnan(raw_high) & np.isnan(raw_low)
    open_ = np.where(np.isnan(raw_open), close, raw_open)
    high = np.where(np.isnan(raw_high), np.maximum(open_, close), raw_high)
    low = np.where(np.isnan(raw_low), np.minimum(open_, close), raw_low)
    volume = column("volume")

    monday = days - pd.to_timedelta(days.weekday, unit="D")
    month = days.year * 12 + days.month
    keys = {DAY: np.arange(len(days)), WEEK: monday.asi8, MONTH: np.asarray(month)}
    candles = {unit: _candles(unit, key, slot, open_, high, low, close, volume)
               for unit, key in keys.items()}
    splits = tuple((int(days.get_loc(pd.Timestamp(gap.day).normalize())),
                    f"×{gap.gap:.2f} on {gap.day:%b %d, %Y} ({gap.ratio})")
                   for gap in history.split_gaps)
    return ChartBars(history.symbol, history.source, history.basis.value, days, slot, close,
                     only_close, candles, splits)


def _slots(stored: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Every trading day from the first stored bar to the last, and every
    stored bar (module docstring)."""
    first = max(stored[0].date(), date(FIRST_YEAR, 1, 1))
    calendar = pd.DatetimeIndex(trading_days(first, stored[-1].date()))
    return stored.union(calendar)


def _candles(unit: str, key: np.ndarray, slot: np.ndarray, open_: np.ndarray, high: np.ndarray,
             low: np.ndarray, close: np.ndarray, volume: np.ndarray) -> Candles:
    """One candle for each value of ``key`` (one a slot, in runs) that has a
    stored bar. ``reduceat`` reduces each run of bars at once."""
    own = key[slot]                                   # each stored bar's period
    start = np.flatnonzero(np.r_[True, own[1:] != own[:-1]])
    end = np.r_[start[1:], len(own)] - 1
    period = own[start]
    has_volume = np.maximum.reduceat(np.isfinite(volume), start)
    total = np.add.reduceat(np.nan_to_num(volume), start)
    return Candles(
        unit,
        first=np.searchsorted(key, period, side="left"),
        last=np.searchsorted(key, period, side="right") - 1,
        open=open_[start],
        high=np.maximum.reduceat(high, start),
        low=np.minimum.reduceat(low, start),
        close=close[end],
        volume=np.where(has_volume, total, np.nan),
        end=end,
    )
