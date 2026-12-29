r"""Your marks on the Chart page's candles: your trades, the alerts you're
watching, results days, dividends and splits (D202;
``docs/chart-page-design.md``, sections 4 and 5).

This module holds the pure parts: what each mark says, which candle it sits
on, and where a price from one day belongs on the candles drawn. The service
gathers the records from the store (``services/chart_marks.py``), and
``gui/candles.py`` draws them. A mark says what happened. None says what to do.

A price on the candles
----------------------
A trade's price and an alert's level are as traded on their own day :math:`a`.
The candles may be on another scale, for two reasons.

**Splits.** Let split :math:`e` multiply prices by :math:`k_e`, from/to: 1/4
for a 4-for-1. On day :math:`t`'s own scale the price is
``alerts.level_on``'s (D184):

.. math::  L_t = L \prod_{a < e \le t} k_e,

with the splits undone instead when :math:`t < a`. A store's bars from
before a split are usually already divided by it. Then the candle at
:math:`t` is on a later day's scale, and needs those splits as well:

.. math::  L^{\text{traded}}_t = L_t \prod_{e \in S,\ e > t} k_e,

where :math:`S` is the splits up to the last stored bar whose earlier bars
are already divided. Whether they are is read off the bars, not assumed. The
gap over the split is :math:`x = \ln(O_e / C_{e-1})`. It's near
:math:`\ln k_e` where the source left the split in, and near 0 where it
didn't, so :math:`e \in S` when :math:`|x| \le |x - \ln k_e|`. The line then
moves when the candles do, even if the store catches up a day late.

That reading needs the split to be larger than an ordinary night's move,
about 1.5%. At :math:`|\ln k_e| = 0.10` the halfway point is more than three
of those away; at a 3% stock dividend's 0.03 it's one, a coin toss. So under
``_READABLE`` the bars are taken as divided, which is what the sources say
they do. A level is then off by the stock dividend at most, if they didn't.

**Dividends.** Adjusted candles are the traded ones times

.. math::  f_t = A_t / P_t,

the ratio of the two stored closes, so the level there is
:math:`f_t L^{\text{traded}}_t`. As :math:`f_t > 0`, it touches exactly the
same candles on both. A level becomes a staircase, one step a dividend.

- :math:`f_t` is held until it moves by more than two closes rounded to the
  cent could move it, :math:`0.01 / \min(A_t, P_t)`. Otherwise the rounding
  would draw a step a day. So a level is within about a cent of the rule.
- It's carried over a day only one of the two series has, and unknown before
  the first day both have. Nothing is drawn there.
- With no traded series stored, a price sits on the adjusted candles as it
  is (``ChartMarks.unscaled``), and the page says so.

A trade's dash
--------------
A trade sits at its candle's low or high, which no rescaling can misplace.
Its own price is drawn when you point at it, unless it's more than 1%
outside that day's range. That happens when a split is missing from the
store, so the text says so. A bar with only a close has no range to check.

Marks on one candle
-------------------
Marks of one shape on one candle are one, with a count (``by_candle``):
two buys in a day, or a month's three dividends. Their text adds the shares
and averages the price, :math:`\sum q_i p_i / \sum q_i`. When a split came
between a trade and the last bar, shares and prices are both put on the new
scale first, which leaves each :math:`q_i p_i` as it was.
"""

from __future__ import annotations

import math
import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date

import numpy as np
import pandas as pd

from quant_hub.data.activity import Kind, Transaction
from quant_hub.data.alerts import Alert, level_on, price
from quant_hub.data.chart_bars import DAY, Candles, ChartBars
from quant_hub.data.dividends import DividendRecord
from quant_hub.data.earnings import NextRelease, Release
from quant_hub.data.market_summary import Split, split_factor

TRADES, ALERTS, RESULTS, DIVIDENDS = KINDS = ("trades", "alerts", "results", "dividends")
"""The kinds the page turns on or off. Splits go with the dividends."""

BUY, SELL, RESULT, DIVIDEND, SPLIT = "buy", "sell", "result", "dividend", "split"
"""A mark's shape."""

_SHAPES = {Kind.BUY: BUY, Kind.COVER: BUY, Kind.SELL: SELL, Kind.SHORT: SELL}
_VERBS = {Kind.BUY: "bought", Kind.COVER: "covered", Kind.SELL: "sold",
          Kind.SHORT: "sold short"}
_KIND_OF = {BUY: TRADES, SELL: TRADES, RESULT: RESULTS, DIVIDEND: DIVIDENDS, SPLIT: DIVIDENDS}
_READABLE = 0.10          # |ln k| from which a split shows in the bars over it
_OUTSIDE = 0.01           # how far outside its day's range a trade's price may fall


def same_ticker(text: str) -> str:
    """One spelling of a ticker, Massive's: ABC-B, ABC/B and ABC B are ABC.B."""
    return re.sub(r"[ /-]", ".", text.strip().upper())


# ----------------------------------------------------------------- records
@dataclass(frozen=True)
class MarkRecords:
    """What the store holds for one ticker. ``trades`` includes the options
    on it. ``missing`` says why a kind has nothing, and where to get it."""

    trades: tuple[Transaction, ...] = ()
    alerts: tuple[Alert, ...] = ()               # watched, with a price level
    releases: tuple[Release, ...] = ()
    dividends: tuple[DividendRecord, ...] = ()
    splits: tuple[Split, ...] = ()
    next_release: NextRelease | None = None
    missing: Mapping[str, str] = field(default_factory=dict)      # by kind


@dataclass(frozen=True)
class Mark:
    """One thing that happened, on the slot of its day."""

    shape: str
    slot: int
    day: date
    text: str                      # on a day's own candle
    verb: str = ""                 # a trade's, with its shares and price below
    shares: float = 0.0            # on the last bar's split scale
    paid: float = math.nan         # a share, on the same scale
    split: bool = False            # whether a split moved those two
    level: float | None = None     # a trade's price on its candle; None: not drawn
    cash: float = math.nan         # a dividend's, in dollars


@dataclass(frozen=True)
class AlertLine:
    """An alert's level from the day it was set: ``levels[i]`` from slot
    ``starts[i]`` until the next start, the last one from there on."""

    text: str
    starts: np.ndarray = field(repr=False)
    levels: np.ndarray = field(repr=False)

    def at(self, slot: float) -> float:
        """The level on ``slot``; NaN before the line starts."""
        i = int(np.searchsorted(self.starts, slot, side="right")) - 1
        return float(self.levels[i]) if i >= 0 else math.nan


@dataclass(frozen=True)
class ChartMarks:
    """One series' marks, oldest first, and what isn't drawn."""

    marks: tuple[Mark, ...] = ()
    alerts: tuple[AlertLine, ...] = ()
    options: tuple[date, ...] = ()         # the days of trades in its options
    unplaced: int = 0                      # trades on a day with no stored bar
    unscaled: bool = False                 # adjusted candles, with no traded ones stored
    next_release: NextRelease | None = None
    missing: Mapping[str, str] = field(default_factory=dict)

    def only(self, kinds: Collection[str]) -> ChartMarks:
        """The marks of ``kinds`` alone."""
        return replace(self, marks=tuple(m for m in self.marks if _KIND_OF[m.shape] in kinds),
                       alerts=self.alerts if ALERTS in kinds else ())


# ------------------------------------------------------------------- scale
class Scale:
    """Puts a price as traded on some day onto the candles drawn (module
    docstring). ``quoted`` is the traded series when ``bars`` is the adjusted
    one, or None when the store has none."""

    def __init__(self, bars: ChartBars, splits: Sequence[Split] = (),
                 quoted: ChartBars | None = None) -> None:
        traded = quoted if quoted is not None else bars
        self._days = bars.days
        self._splits = tuple(splits)
        self._last = traded.days[-1].date()
        self._divided = tuple(s for s in self._splits if _already_divided(traded, s))
        self._ratio = np.ones(len(bars.days)) if quoted is None else _ratio(bars, quoted)

    @property
    def ratio(self) -> np.ndarray:
        """f, one a slot: 1 on traded candles, NaN before it's known."""
        return self._ratio

    @property
    def undivided(self) -> np.ndarray:
        """One a slot: what a price on the last bar's scale is multiplied by
        on the stored traded candle there. 1, but before a split the bars
        aren't divided by."""
        out = np.ones(len(self._days))
        for split in self._splits:
            if (split not in self._divided and split.executed <= self._last
                    and split.split_from > 0 and split.split_to > 0):
                before = int(self._days.searchsorted(pd.Timestamp(split.executed)))
                out[:before] *= split.split_to / split.split_from
        return out

    def split(self, day: date) -> float:
        """What a price from ``day`` is multiplied by to reach the last
        stored bar's scale."""
        if day <= self._last:
            return split_factor(self._splits, day, self._last)
        return 1.0 / split_factor(self._splits, self._last, day)

    def place(self, value: float, day: date, slot: int) -> float:
        """``value``, a price of ``day``, on the candle at ``slot``."""
        shown = self._days[slot].date()
        moved = (split_factor(self._splits, day, shown) if day <= shown
                 else 1.0 / split_factor(self._splits, shown, day))
        return value * moved * self._later(shown) * float(self._ratio[slot])

    def line(self, alert: Alert) -> tuple[np.ndarray, np.ndarray]:
        """An alert's level as steps, from the day it was set: each step's
        first slot, and its level."""
        n = len(self._days)
        start = min(int(self._days.searchsorted(pd.Timestamp(alert.set_day))), n - 1)
        cuts = {start} | {int(self._days.searchsorted(pd.Timestamp(s.executed)))
                          for s in self._splits}
        cuts = sorted(c for c in cuts if start <= c < n)
        levels = np.empty(n - start)
        for lo, hi in zip(cuts, [*cuts[1:], n], strict=True):
            day = self._days[lo].date()
            levels[lo - start:hi - start] = (
                level_on(alert.condition, alert.set_day, day, self._splits) * self._later(day))
        levels *= self._ratio[start:]
        known = np.flatnonzero(np.isfinite(levels))
        if not len(known):
            return np.empty(0, dtype=int), np.empty(0)
        levels, start = levels[known[0]:], start + int(known[0])
        steps = np.flatnonzero(np.r_[True, levels[1:] != levels[:-1]])
        return steps + start, levels[steps]

    def _later(self, day: date) -> float:
        """The splits after ``day`` that its stored bar is already divided by."""
        return split_factor(self._divided, day, self._last)


def _already_divided(traded: ChartBars, split: Split) -> bool:
    """Whether the bars before ``split`` are on the scale after it, read off
    the gap over it (module docstring)."""
    if not (split.split_from > 0 and split.split_to > 0):
        return False
    slot = int(traded.days.searchsorted(pd.Timestamp(split.executed)))
    i = int(np.searchsorted(traded.slot, slot))        # the first bar on or after it
    if not 0 < i < len(traded.slot):
        return False
    size = math.log(split.split_from / split.split_to)
    gap = math.log(traded.candles[DAY].open[i] / traded.close[i - 1])
    return abs(size) < _READABLE or abs(gap) <= abs(gap - size)


def _ratio(adjusted: ChartBars, traded: ChartBars) -> np.ndarray:
    """f, one a slot of ``adjusted``, as held steps (module docstring)."""
    known = pd.Series(traded.close, index=traded.days[traded.slot])
    quoted = known.reindex(adjusted.days[adjusted.slot]).to_numpy()
    held, out = math.nan, np.full(len(adjusted.days), math.nan)
    for slot, a, p in zip(adjusted.slot.tolist(), adjusted.close.tolist(), quoted.tolist(),
                          strict=True):
        if math.isfinite(p):
            f = a / p
            if not abs(f - held) <= 0.01 / min(a, p):     # true while nothing is held
                held = f
        out[slot] = held
    return pd.Series(out).ffill().to_numpy()


# ------------------------------------------------------------------- marks
def chart_marks(bars: ChartBars, records: MarkRecords,
                quoted: ChartBars | None = None, adjusted: bool = False) -> ChartMarks:
    """``records`` on ``bars``. ``quoted`` is the traded series when they're
    ``adjusted``, or None when it isn't stored."""
    scale = Scale(bars, records.splits, quoted)
    marks: list[Mark] = []
    options, unplaced = [], 0
    for trade in records.trades:
        if trade.option is not None:
            options.append(trade.trade_date)
        elif trade.kind in _SHAPES:
            mark = _trade(trade, bars, scale)
            unplaced += mark is None
            marks += [] if mark is None else [mark]
    for release in records.releases:
        day = release.reacting or release.seen
        if (slot := _slot(bars, day)) is not None:
            when = f", {release.session.label}" if release.session else ""
            marks.append(Mark(RESULT, slot, day, f"results {release.seen:%b %d}{when}"))
    for paid in records.dividends:
        if (slot := _slot(bars, paid.ex_date)) is not None:
            word = f"{paid.kind} dividend" if paid.kind in ("special", "supplemental") \
                else "dividend"
            dollars = paid.currency == "USD"
            cash = _cash(paid.cash)
            marks.append(Mark(DIVIDEND, slot, paid.ex_date,
                              f"{word} ${cash}" if dollars else f"{word} {cash} {paid.currency}",
                              cash=paid.cash if dollars else math.nan))
    for split in records.splits:
        if (slot := _slot(bars, split.executed)) is not None:
            word = "reverse split" if split.split_to < split.split_from else "split"
            marks.append(Mark(SPLIT, slot, split.executed,
                              f"{word} {split.split_to:g}-for-{split.split_from:g}"))
    lines = []
    for alert in records.alerts:
        starts, levels = scale.line(alert)
        if len(starts):
            lines.append(AlertLine(_alert_text(alert, scale), starts, levels))
    return ChartMarks(tuple(sorted(marks, key=lambda m: m.slot)), tuple(lines), tuple(options),
                      unplaced, adjusted and quoted is None, records.next_release,
                      records.missing)


def _slot(bars: ChartBars, day: date) -> int | None:
    """The slot of ``day``, or None when the chart has none."""
    i = int(bars.days.searchsorted(pd.Timestamp(day)))
    return i if i < len(bars.days) and bars.days[i].date() == day else None


def _trade(trade: Transaction, bars: ChartBars, scale: Scale) -> Mark | None:
    """A trade on its day's bar, or None when none is stored."""
    slot = _slot(bars, trade.trade_date)
    i = None if slot is None else bars.stored(slot)
    if i is None:
        return None
    shares, verb = abs(trade.quantity), _VERBS[trade.kind]
    factor = scale.split(trade.trade_date)
    moved = not math.isclose(factor, 1.0, rel_tol=1e-9)
    text = f"{verb} {_count(shares)} at {price(trade.price)}"
    if moved:
        text += f" ({_count(shares / factor)} at {price(trade.price * factor)} after splits)"
    level = scale.place(trade.price, trade.trade_date, slot)
    day = bars.candles[DAY]
    if not math.isfinite(level):
        level = None
    elif not bars.only_close[i] and not (
            day.low[i] * (1.0 - _OUTSIDE) <= level <= day.high[i] * (1.0 + _OUTSIDE)):
        level = None
        text += ", outside the day's range: a split may be missing"
    return Mark(_SHAPES[trade.kind], slot, trade.trade_date, text, verb, shares / factor,
                trade.price * factor, moved, level)


def _alert_text(alert: Alert, scale: Scale) -> str:
    words = alert.condition.words.removeprefix(f"{alert.condition.ticker} ")
    factor = scale.split(alert.set_day)
    now = ("" if math.isclose(factor, 1.0, rel_tol=1e-9)
           else f" ({price(alert.condition.level * factor)} after splits)")
    return f"your alert: {words}{now}, set {alert.set_day:%b %d, %Y}"


def _count(shares: float) -> str:
    return f"{shares:,.4f}".rstrip("0").rstrip(".")


def _cash(value: float) -> str:
    """At least two decimals, and up to four: 0.83, 0.205."""
    text = f"{value:,.4f}"
    return text[:-2] + text[-2:].rstrip("0")


# --------------------------------------------------------------- on candles
@dataclass(frozen=True)
class CandleMarks:
    """The marks of one shape on one candle."""

    shape: str
    x: float                       # the candle's center, in slots
    beside: float                  # its low for a buy, its high for a sell; else NaN
    marks: tuple[Mark, ...]


def by_candle(marks: Sequence[Mark], candles: Candles) -> list[CandleMarks]:
    """``marks`` gathered on their candles, left to right. A results day or a
    dividend on a day with no stored bar keeps its own slot."""
    found: dict[tuple[str, float], list[Mark]] = {}
    beside: dict[tuple[str, float], float] = {}
    centers = candles.center
    for mark in marks:
        i = candles.at(mark.slot)
        key = mark.shape, float(mark.slot) if i is None else float(centers[i])
        found.setdefault(key, []).append(mark)
        beside[key] = (math.nan if i is None or mark.shape not in (BUY, SELL)
                       else float(candles.low[i] if mark.shape == BUY else candles.high[i]))
    return sorted((CandleMarks(shape, x, beside[shape, x], tuple(some))
                   for (shape, x), some in found.items()), key=lambda c: c.x)


def said(marks: Sequence[Mark], days: bool) -> str:
    """The marks of one shape on one candle, in words. ``days`` adds the day,
    for a candle that has several."""
    if len(marks) > 1 and marks[0].verb:
        return "; ".join(_trades_text([m for m in marks if m.verb == verb], days)
                         for verb in dict.fromkeys(m.verb for m in marks))
    if len(marks) > 1 and marks[0].shape == DIVIDEND:
        total = sum(m.cash for m in marks)
        return f"{len(marks)} dividends" + (f", ${_cash(total)} in all" if total == total else "")
    dated = days and marks[0].shape != RESULT          # a results mark names its day itself
    return "; ".join(f"{m.text}, {m.day:%b %d}" if dated else m.text for m in marks)


def _trades_text(trades: Sequence[Mark], days: bool) -> str:
    if len(trades) == 1:
        return said(trades, days)
    shares = sum(t.shares for t in trades)
    average = sum(t.shares * t.paid for t in trades) / shares
    after = " after splits" if any(t.split for t in trades) else ""
    return (f"{trades[0].verb} {_count(shares)} in {len(trades)} trades, "
            f"averaging {price(average)}{after}")
