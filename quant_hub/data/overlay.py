r"""Several stored series on one chart: Godel's HMS (M1 of
``docs/godel-priority-2-plan.md``).

The inputs
----------
Up to ``MAX_SERIES`` series of positive levels, each on its own dates:
daily bars, or a monthly outside series dated the 1st of its month. Each
comes as two series of levels:

- **adjusted:** for splits and dividends, so its changes are total
  returns. Every change, volatility and drawdown here uses these (D38).
- **traded:** the prices as quoted, for the Value view and the last price.

An outside series (an index, Shiller's price) is the same series twice.
Nothing is filled, ever: a series has a value only on the dates it has.

The window
----------
Let :math:`E` be the latest date any series reaches. The window's start
is :math:`s = E - L` for a calendar length :math:`L` (1M, 3M, 6M, 1Y, 5Y),
January 1 of :math:`E`'s year for YTD, and none for All. A series whose
last date is before :math:`s` can't be compared over the window, and is
refused by name.

The base date
-------------
The *common dates* :math:`C` are the dates every series has. The base
:math:`d_0` is where every line starts at zero:

- **All:** :math:`d_0 = \min C`.
- **Otherwise** :math:`d_0 = \max\{c \in C : c \le s\}`, the last date
  every series has on or before the start. So "1M" runs from the close a
  month back, as the Prices page's change does (D133).
- **When no such date exists,** because a series starts after :math:`s`,
  :math:`d_0 = \min\{c \in C : c \ge s\}`, and the series that start late
  are named: the comparison can start no earlier than they do.

With no common date at all, the series can't share a baseline, and that's
refused.

Per series
----------
For series :math:`i` with adjusted levels :math:`v_i` on its own dates
:math:`t \in [d_0, E]`, and :math:`T_i` its last date:

- **Change %:** :math:`c_i(t) = v_i(t) / v_i(d_0) - 1`.
- **Value:** its traded level on each of its dates in :math:`[d_0, E]`.
- **Change over the window:** :math:`c_i(T_i)`.
- **Annualized volatility:** the sample standard deviation of
  :math:`\ln v_i(t_k) / v_i(t_{k-1})` over its consecutive dates in the
  window, times :math:`\sqrt{P}`, with :math:`P` = 252 for a daily series
  and 12 for a monthly one (``data.stats.annualized_volatility``).
- **Maximum drawdown:** :math:`\min_t v_i(t) / \max_{u \le t} v_i(u) - 1`
  over the window (``data.stats.max_drawdown``).

The chart's dates
-----------------
The union of every series' dates in :math:`[d_0, E]`. On it a series is
NaN where it has no value. Each line is drawn through its own dates (a
monthly series among daily ones would otherwise draw nothing), and the
readout shows "—" where a series has no value. No value is filled.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from quant_hub.data.stats import (
    TRADING_DAYS_PER_YEAR,
    annualized_volatility,
    max_drawdown,
)

MAX_SERIES = 8
#: The page's windows, shortest first.
WINDOWS = ("1M", "3M", "6M", "YTD", "1Y", "5Y", "All")
_OFFSETS: dict[str, pd.DateOffset] = {
    "1M": pd.DateOffset(months=1),
    "3M": pd.DateOffset(months=3),
    "6M": pd.DateOffset(months=6),
    "1Y": pd.DateOffset(years=1),
    "5Y": pd.DateOffset(years=5),
}
MONTHS_PER_YEAR = 12


@dataclass(frozen=True)
class OverlayInput:
    """One series: its adjusted and traded levels on its own dates, and
    how many of its periods make a year."""

    key: str
    adjusted: pd.Series = field(repr=False)
    traded: pd.Series = field(repr=False)
    periods_per_year: int = TRADING_DAYS_PER_YEAR


@dataclass(frozen=True)
class OverlayLine:
    """One series over the window (module docstring, "Per series")."""

    key: str
    change: pd.Series = field(repr=False)    # adjusted, rebased at d0, its dates in [d0, E]
    value: pd.Series = field(repr=False)     # traded levels, its dates in [d0, E]
    first: pd.Timestamp                      # its own first stored date
    last: pd.Timestamp                       # its own last date, at most E
    total_change: float
    volatility: float
    max_drawdown: float
    last_value: float                        # traded
    starts_late: bool                        # it starts after s, so d0 does too


@dataclass(frozen=True)
class Overlay:
    window: str
    start: pd.Timestamp | None               # s; None for All
    base: pd.Timestamp                       # d0
    end: pd.Timestamp                        # E
    dates: pd.DatetimeIndex = field(repr=False)   # the union in [d0, E]
    lines: tuple[OverlayLine, ...] = field(repr=False)

    def changes(self) -> pd.DataFrame:
        """Every line's change on the union of dates, NaN where it has none."""
        return pd.DataFrame({ln.key: ln.change.reindex(self.dates) for ln in self.lines},
                            index=self.dates)

    def values(self) -> pd.DataFrame:
        """Every line's traded level on the union of dates, NaN where it has none."""
        return pd.DataFrame({ln.key: ln.value.reindex(self.dates) for ln in self.lines},
                            index=self.dates)


def window_start(window: str, end: pd.Timestamp) -> pd.Timestamp | None:
    """:math:`s` for a window ending at :math:`E` (module docstring)."""
    if window not in WINDOWS:
        raise ValueError(f"unknown window {window!r}; one of {WINDOWS}")
    if window == "All":
        return None
    if window == "YTD":
        return pd.Timestamp(end.year, 1, 1)
    return end - _OFFSETS[window]


def overlay(inputs: Sequence[OverlayInput], window: str = "1Y") -> Overlay:
    """The overlay of ``inputs`` over ``window`` (module docstring)."""
    if not 1 <= len(inputs) <= MAX_SERIES:
        raise ValueError(f"an overlay takes 1 to {MAX_SERIES} series, got {len(inputs)}")
    keys = [item.key for item in inputs]
    if len(set(keys)) != len(keys):
        raise ValueError("each series can be chosen once")
    adjusted = {item.key: _levels(item.key, item.adjusted) for item in inputs}
    traded = {item.key: _levels(item.key, item.traded) for item in inputs}

    end = max(s.index[-1] for s in adjusted.values())
    start = window_start(window, end)
    if start is not None:
        stale = [f"{k} ends {s.index[-1]:%b %d, %Y}" for k, s in adjusted.items()
                 if s.index[-1] < start]
        if stale:
            raise ValueError(f"{'; '.join(stale)}, before the {window} window starts "
                             f"({start:%b %d, %Y}): sync it, or choose a longer window")
    base = _base(adjusted, start)

    lines = []
    for item in inputs:
        v = adjusted[item.key]
        own = v[(v.index >= base) & (v.index <= end)]
        trd = traded[item.key]
        shown = trd[(trd.index >= base) & (trd.index <= end)]
        change = own / own.iloc[0] - 1.0
        log_changes = np.log(own / own.shift(1)).dropna()
        lines.append(OverlayLine(
            key=item.key, change=change, value=shown,
            first=v.index[0], last=own.index[-1],
            total_change=float(change.iloc[-1]),
            volatility=annualized_volatility(log_changes, item.periods_per_year),
            max_drawdown=max_drawdown(own),
            last_value=float(shown.iloc[-1]) if len(shown) else math.nan,
            starts_late=start is not None and v.index[0] > start,
        ))
    dates = pd.DatetimeIndex(sorted(set().union(*(ln.change.index for ln in lines),
                                                *(ln.value.index for ln in lines))))
    return Overlay(window=window, start=start, base=base, end=end, dates=dates,
                   lines=tuple(lines))


def _levels(key: str, values: pd.Series) -> pd.Series:
    if not isinstance(values, pd.Series) or not isinstance(values.index, pd.DatetimeIndex):
        raise ValueError(f"{key}: levels must be a pandas Series on a DatetimeIndex")
    values = values.dropna().astype(float)
    if values.empty:
        raise ValueError(f"{key}: no values")
    if not values.index.is_monotonic_increasing or values.index.has_duplicates:
        raise ValueError(f"{key}: dates must be strictly increasing")
    if (values <= 0).any():
        raise ValueError(f"{key}: levels must be positive to be rebased")
    return values


def _base(adjusted: dict[str, pd.Series], start: pd.Timestamp | None) -> pd.Timestamp:
    """:math:`d_0` (module docstring, "The base date")."""
    common = None
    for series in adjusted.values():
        common = series.index if common is None else common.intersection(series.index)
    if common is None or common.empty:
        spans = "; ".join(f"{k} {s.index[0]:%Y-%m-%d} → {s.index[-1]:%Y-%m-%d}"
                          for k, s in adjusted.items())
        raise ValueError(f"the series share no date, so they can't start from one ({spans})")
    if start is None:
        return common[0]
    before = common[common <= start]
    if len(before):
        return before[-1]
    return common[0]       # every common date is after s: a series starts late
