"""The candle chart (G, D183): one security's candles over its volume and any
indicator panes, on an axis of sessions. ``CandleChart`` is the widget; the
axes, the candles and the mouse are the parts it's made of.

The rules are ``charts.py``'s: it renders and never computes. It's here on
its own for its size, and because it's the only chart of candles.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
import pyqtgraph as pg
from PySide6.QtCore import QLineF, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QGraphicsTextItem, QVBoxLayout, QWidget

from quant_hub.data.chart_bars import DAY, MONTH, Base, ChartBars, unit_for
from quant_hub.data.chart_marks import ChartMarks
from quant_hub.gui.candle_marks import MarksLayer
from quant_hub.gui.charts import (
    _TICK_FONT_PX,
    AxisTag,
    _Canvas,
    _color,
    _crosshair_pen,
    _font,
    _ln,
    _readout_label,
    _ValueAxis,
    _view_only,
    compact_number,
)
from quant_hub.gui.theme import PALETTE, SPACE_XS

_ZOOM_STEP = 0.8          # one notch of the wheel shows 80% of the sessions
_MIN_SLOTS = 10           # the closest zoom, and the least a short series spans
_PAD = 0.06               # room above and below what's drawn
_VALUES_PX = 22           # and at least this above it, for a pane's own values
_TICK_PX = 44             # at least this between two levels on an axis
_DATE_PX = 72             # and between two dates
_BODY = 0.35              # half a body's width, in sessions
_AXIS_PX = 66
_ROOM = 0.03              # the share of the view left free after the last session


def _level_label(value: float, decimals: int, percent: bool) -> str:
    text = f"{value:,.{decimals}%}" if percent else f"{value:,.{decimals}f}"
    zero = not text.strip("-0.,%")
    return text.lstrip("-") if zero else text.replace("-", "−")


def level_ticks(low: float, high: float, px: float, *, log: bool = False,
                base: float | None = None) -> tuple[list[float], list[str]]:
    """Round levels for a price axis, and their labels.

    ``low`` and ``high`` are the axis's ends as drawn: prices, or their
    natural logs when ``log``. With ``base`` the labels are changes from it,
    ``P / base − 1``. The levels are round **in the unit shown**, whatever
    the axis draws, at least ``_TICK_PX`` apart on average:

    - usually even steps of 1, 2, 2.5 or 5 times a power of ten;
    - on a log axis whose ends are more than three times apart, even steps
      would crowd at the top, so the roundest levels are taken first (1, 5,
      2, 3, 7 and 1.5 times each power of ten) while they fit."""
    if not (math.isfinite(low) and math.isfinite(high)) or high <= low or px <= 0:
        return [], []

    def unit(y: float) -> float:
        price = math.exp(y) if log else y
        return price / base - 1.0 if base else price

    def drawn(u: float) -> float:
        price = base * (1.0 + u) if base else u
        return math.log(price) if log else price

    lo, hi = unit(low), unit(high)
    if log and high - low > math.log(3):
        apart = _TICK_PX * (high - low) / px
        powers = range(math.floor(math.log10(max(abs(lo), abs(hi)))) + 1, -4, -1)
        rounds = [0.0] if base else []
        rounds += [s * m * 10.0 ** k for m in (1, 5, 2, 3, 7, 1.5) for k in powers
                   for s in ((1, -1) if base else (1,))]
        chosen: dict[float, float] = {}
        for u in rounds:
            if lo <= u <= hi and all(abs(drawn(u) - y) >= apart for y in chosen.values()):
                chosen[u] = drawn(u)
        levels = sorted(chosen)
        labels = [_level_label(u, 0 if abs(u) >= (0.1 if base else 10) or u == 0 else 2,
                               bool(base)) for u in levels]
        return [chosen[u] for u in levels], labels

    raw = (hi - lo) / max(px // _TICK_PX, 1)
    power = 10.0 ** math.floor(math.log10(raw))
    multiple = next(m for m in (1, 2, 2.5, 5, 10) if m * power >= raw * (1 - 1e-9))
    step = multiple * power
    places = -math.floor(math.log10(step * (100 if base else 1)) + 1e-9) + (multiple == 2.5)
    decimals = max(places, 0) if base else (0 if places <= 0 else max(places, 2))
    levels = np.arange(math.ceil(lo / step - 1e-9), math.floor(hi / step + 1e-9) + 1) * step
    return ([drawn(float(u)) for u in levels],
            [_level_label(float(u), decimals, bool(base)) for u in levels])


class _LevelAxis(pg.AxisItem):
    """A price axis with round labels on any scale (``level_ticks``). The %
    axis only relabels: what's drawn doesn't change with ``base``."""

    def __init__(self) -> None:
        super().__init__("right")
        self._log, self._base = False, None

    def set_scale(self, log: bool, base: float | None) -> None:
        if (log, base) != (self._log, self._base):
            self._log, self._base = log, base
            self.picture = None
            self.update()

    def tickValues(self, minVal, maxVal, size):  # noqa: N802, N803 (pyqtgraph API)
        levels, _labels = level_ticks(minVal, maxVal, size, log=self._log, base=self._base)
        return [(1.0, levels)]

    def tickStrings(self, values, scale, spacing):  # noqa: N802 (pyqtgraph API)
        low, high = self.range
        levels, labels = level_ticks(low, high, self.height(), log=self._log, base=self._base)
        named = {round(y, 9): text for y, text in zip(levels, labels, strict=True)}
        return [named.get(round(v, 9), "") for v in values]


class _SlotAxis(pg.AxisItem):
    """Dates under an axis that counts sessions. A tick marks the first
    session of a day, week, month, quarter, year or five years: the finest
    at least ``_DATE_PX`` apart. January reads as its year, and so does the
    first label in view, whose year nothing else would say."""

    #: (sessions apart, the calendar period, whether labels name a day)
    _STEPS = ((1, "D", True), (5, "W-SUN", True), (21, "M", False), (63, "Q", False),
              (252, "Y", False), (1260, None, False))

    def __init__(self) -> None:
        super().__init__("bottom")
        self._days = pd.DatetimeIndex([])
        self._starts: list[np.ndarray] = []

    def set_days(self, days: pd.DatetimeIndex) -> None:
        self._days = days
        self._starts = []
        for _apart, period, _named in self._STEPS:
            key = (np.asarray(days.year) // 5 if period is None
                   else days.to_period(period).asi8)
            starts = np.flatnonzero(np.r_[True, key[1:] != key[:-1]]) if len(days) else key
            # The first slot rarely begins its month or year.
            self._starts.append(starts if period in ("D", "W-SUN") else starts[1:])
        self.picture = None
        self.update()

    def _step(self, slots: float, size: float) -> int:
        px = size / max(slots, 1e-9)
        return next((i for i, (apart, _p, _n) in enumerate(self._STEPS)
                     if apart * px >= _DATE_PX), len(self._STEPS) - 1)

    def tickValues(self, minVal, maxVal, size):  # noqa: N802, N803 (pyqtgraph API)
        if not self._starts:
            return []
        i = self._step(maxVal - minVal, size)
        starts = self._starts[i]
        return [(float(self._STEPS[i][0]),
                 [float(s) for s in starts if minVal <= s <= maxVal])]

    def tickStrings(self, values, scale, spacing):  # noqa: N802 (pyqtgraph API)
        named = spacing <= 5
        out = []
        for k, value in enumerate(values):
            day = self._days[int(value)]
            if named:
                out.append(f"{day:%b %d, %Y}" if k == 0 else f"{day:%b %d}")
            elif day.month == 1 or spacing >= 252:
                out.append(f"{day:%Y}")
            else:
                out.append(f"{day:%b %Y}" if k == 0 else f"{day:%b}")
        return out


class _TimeBox(pg.ViewBox):
    """A view the mouse moves in time only: the wheel zooms about the
    pointer, a drag (or a sideways wheel) pans, and a double click resets.
    It moves nothing itself: ``CandleChart`` does, for every pane at once."""

    zoomed = Signal(float, float)     # the factor, and the slot under the pointer
    panned = Signal(float)            # in slots
    reset = Signal()

    def _slots(self, px: float) -> float:
        (left, right), _y = self.viewRange()
        return px * (right - left) / max(self.width(), 1.0)

    def wheelEvent(self, event, axis=None) -> None:  # noqa: N802 (Qt override)
        event.accept()                # at the closest zoom too: the page stays put
        if event.orientation() == Qt.Horizontal:
            self.panned.emit(-self._slots(event.delta() / 2.0))
            return
        self.zoomed.emit(_ZOOM_STEP ** (event.delta() / 120.0),
                         self.mapSceneToView(event.scenePos()).x())

    def mouseDragEvent(self, event, axis=None) -> None:  # noqa: N802 (pyqtgraph API)
        if event.button() != Qt.LeftButton:
            event.ignore()
            return
        event.accept()
        self.panned.emit(-self._slots(event.scenePos().x() - event.lastScenePos().x()))

    def mouseClickEvent(self, event) -> None:  # noqa: N802 (pyqtgraph API)
        if event.button() == Qt.LeftButton and event.double():
            event.accept()
            self.reset.emit()


class _CandleItem(pg.GraphicsObject):
    """Candles, painted from arrays: only those in view, in two batches,
    rising then falling. (pyqtgraph's own example records every candle and
    replays them all: 13 ms a step at 5,040 bars, against 2.)"""

    def __init__(self) -> None:
        super().__init__()
        self._arrays: tuple[np.ndarray, ...] = ()
        self._half = _BODY
        self._bounds = QRectF()

    def set_candles(self, center: np.ndarray, sessions: float, open_: np.ndarray,
                    high: np.ndarray, low: np.ndarray, close: np.ndarray) -> None:
        self.prepareGeometryChange()
        self._arrays = (center, open_, high, low, close)
        self._half = _BODY * sessions
        self._bounds = QRectF() if not len(center) else QRectF(
            center[0] - self._half, float(low.min()),
            center[-1] - center[0] + 2 * self._half, float(high.max() - low.min()))
        self.update()

    def boundingRect(self) -> QRectF:  # noqa: N802 (Qt override)
        return self._bounds

    def paint(self, painter: QPainter, *_args) -> None:
        if not self._arrays:
            return
        center, open_, high, low, close = self._arrays
        half, rising = self._half, close >= open_
        for chosen, color in ((rising, PALETTE.good), (~rising, PALETTE.critical)):
            x = center[chosen].tolist()
            if not x:
                continue
            painter.setPen(pg.mkPen(color))
            painter.setBrush(pg.mkBrush(color))
            painter.drawLines([QLineF(a, b, a, t) for a, b, t in
                               zip(x, low[chosen].tolist(), high[chosen].tolist(), strict=True)])
            painter.drawRects([QRectF(a - half, min(o, c), 2 * half, abs(c - o)) for a, o, c in
                               zip(x, open_[chosen].tolist(), close[chosen].tolist(),
                                   strict=True)])


class _BarsItem(pg.GraphicsObject):
    """Bars from zero, one a candle: volume, or MACD's histogram."""

    def __init__(self, color: QColor) -> None:
        super().__init__()
        self._color = color
        self._rects: list[QRectF] = []
        self._bounds = QRectF()

    def set_bars(self, center: np.ndarray, sessions: float, heights: np.ndarray) -> None:
        self.prepareGeometryChange()
        heights, half = np.nan_to_num(heights), _BODY * sessions
        self._rects = [QRectF(x - half, min(h, 0.0), 2 * half, abs(h))
                       for x, h in zip(center.tolist(), heights.tolist(), strict=True)]
        low, high = min(heights.min(initial=0.0), 0.0), max(heights.max(initial=0.0), 0.0)
        self._bounds = QRectF() if not self._rects else QRectF(
            center[0] - half, low, center[-1] - center[0] + 2 * half, high - low)
        self.update()

    def boundingRect(self) -> QRectF:  # noqa: N802 (Qt override)
        return self._bounds

    def paint(self, painter: QPainter, *_args) -> None:
        painter.setPen(Qt.NoPen)
        painter.setBrush(self._color)
        painter.drawRects(self._rects)


@dataclass(frozen=True)
class CandleLine:
    """A line with one value a stored bar, NaN before its first."""

    name: str
    values: np.ndarray = field(repr=False)
    color: str = PALETTE.series
    width: float = 1.5
    dashed: bool = False
    fmt: str = "{:,.2f}"


@dataclass(frozen=True)
class CandlePane:
    """A pane under the prices, on the same sessions. ``histogram`` draws as
    bars from zero, one a candle: its value on the candle's last day.
    ``y_range`` fixes the axis; ``references`` are dotted levels."""

    lines: Sequence[CandleLine]
    histogram: CandleLine | None = None
    y_range: tuple[float, float] | None = None
    references: Sequence[float] = ()
    stretch: int = 1


@dataclass
class _Drawn:
    """One pane on screen."""

    plot: pg.PlotItem
    vline: pg.InfiniteLine
    hline: pg.InfiniteLine
    level: QGraphicsTextItem          # the pointer's, on the axis
    values: QGraphicsTextItem
    lines: Sequence[CandleLine]
    histogram: CandleLine | None = None
    bars: _BarsItem | None = None
    y_range: tuple[float, float] | None = None


class CandleChart(QWidget):
    """One security's candles over its volume and any indicator panes, on an
    axis of sessions (``data/chart_bars.py``).

    The one chart here the mouse moves: see ``_TimeBox``. Each step refits
    every pane to what's drawn in view, and redraws the candles as days,
    weeks or months, whichever is the finest wide enough to see
    (``unit_for``). Lines stay daily, and thin to 1 px once the candles are
    weeks or months: Qt strokes a wider antialiased line much more slowly,
    which took most of a 56 ms step at 5,040 bars, against 13 when thin.

    **The last close** has a tag on the axis and a dotted line across, green
    or red by its day's change, while its level is in view. A view that
    reaches the last session leaves ``_ROOM`` after it, off the axis (D200).

    **Your marks** lie over the price pane (``gui/candle_marks.py``, D202).
    The candles make room for the badges and triangles, and for nothing else:
    an alert out of view is only a tag on the axis.

    ``set_data`` gives it the bars, the lines over the prices, an optional
    shaded band between two of them, the panes and the marks. ``set_marks``
    changes the marks alone. ``show_slots`` sets the
    view a double click returns to. ``set_scale`` chooses log and %.
    ``view_changed`` fires after every refit; ``view``, ``unit`` and ``base``
    then say what's shown."""

    view_changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACE_XS)
        self._readout = _readout_label()
        layout.addWidget(self._readout)
        self._canvas = _Canvas()
        # A click's focus goes to this widget, and on to its focus proxy: the
        # page gives it the watchlist, so the arrows step after either.
        self._canvas.setFocusPolicy(Qt.NoFocus)
        self.setFocusPolicy(Qt.ClickFocus)
        self._canvas.setBackground(PALETTE.surface)
        self._canvas.ci.setContentsMargins(0, 0, 0, 0)
        self._canvas.ci.setSpacing(4)
        layout.addWidget(self._canvas, 1)

        self._bars: ChartBars | None = None
        self._lines: Sequence[CandleLine] = ()
        self._band: tuple[CandleLine, CandleLine] | None = None
        self._panes: Sequence[CandlePane] = ()
        self._log = self._percent = False
        self._home = (0.0, 1.0)            # the edges a double click returns to
        self._edges = (0.0, 1.0)           # the edges shown, in slots
        self._unit = DAY
        self._base: Base | None = None
        self._drawn: list[_Drawn] = []
        self._curves: list[tuple[pg.PlotDataItem, CandleLine]] = []
        self._thin = False
        self._pointer: QPointF | None = None        # the mouse, in the scene; None off it
        self._candles: _CandleItem | None = None
        self._last_line: pg.InfiniteLine | None = None      # the last close, and its tag
        self._last_tag: AxisTag | None = None
        self._marks = ChartMarks()
        self._layer: MarksLayer | None = None               # draws them
        self._canvas.scene().sigMouseMoved.connect(self._on_mouse_moved)
        self._canvas.left.connect(self._on_leave)

    # -- what's shown ----------------------------------------------------
    @property
    def view(self) -> tuple[int, int]:
        """The first and last slot in view."""
        assert self._bars is not None
        left, right = self._edges
        last = len(self._bars.days) - 1
        return max(math.ceil(left), 0), min(math.floor(right), last)

    @property
    def unit(self) -> str:
        """What one candle is: a day, week or month."""
        return self._unit

    @property
    def base(self) -> Base | None:
        """What the % axis counts from."""
        return self._base

    # -- setting it --------------------------------------------------------
    def set_data(self, bars: ChartBars, lines: Sequence[CandleLine] = (),
                 band: tuple[CandleLine, CandleLine] | None = None,
                 panes: Sequence[CandlePane] = (), marks: ChartMarks | None = None) -> None:
        self._bars, self._lines, self._band, self._panes = bars, lines, band, panes
        self._marks = marks or ChartMarks()
        self._edges = self._fitted(*self._edges)      # a shorter series ends sooner
        self._build()

    def set_marks(self, marks: ChartMarks) -> None:
        """Draw ``marks`` in place of the ones shown; the view stays."""
        self._marks = marks
        if self._layer is not None:
            self._layer.set_marks(self._bars, marks)
            self._refit()

    def set_scale(self, log: bool, percent: bool) -> None:
        rebuild = log != self._log and self._bars is not None
        self._log, self._percent = log, percent
        if rebuild:
            self._build()
        self._refit()

    def show_slots(self, first: int, last: int) -> None:
        """Show slots ``first`` to ``last``; a double click comes back here."""
        width = last - first + 1.0
        if last == len(self._bars.days) - 1:
            width /= 1.0 - _ROOM                    # its room comes on top
        self._home = self._fitted(first - 0.5, first - 0.5 + width)
        self._move(*self._home)

    def clear(self) -> None:
        self._canvas.ci.clear()
        self._bars, self._drawn, self._curves = None, [], []
        self._candles = self._base = self._last_line = self._last_tag = self._layer = None
        self._readout.setText("")

    # -- building ----------------------------------------------------------
    def _y(self, values) -> np.ndarray:
        return _ln(values) if self._log else np.asarray(values, dtype=float)

    def _build(self) -> None:
        bars = self._bars
        self._canvas.ci.clear()
        self._drawn, self._curves = [], []
        has_volume = np.isfinite(bars.candles[DAY].volume).any()
        rows = len(self._panes) + (2 if has_volume else 1)

        price = self._add_pane(0, rows, 5, _LevelAxis(), self._lines)
        if self._band is not None:
            x = bars.slot.astype(float)
            ys = [self._y(line.values) for line in self._band]
            for line, y in zip(self._band, ys, strict=True):
                if np.isfinite(y).any():
                    price.plot.addItem(pg.PlotCurveItem(
                        x, y, connect="finite", pen=pg.mkPen(_color(line.color, 0.7), width=1)))
            # Filled only where both edges are: the lower one can pass zero, off a log axis.
            both = np.isfinite(ys[0]) & np.isfinite(ys[1])
            if both.any():
                edges = [pg.PlotCurveItem(x, np.where(both, y, np.nan), connect="finite")
                         for y in ys]
                price.plot.addItem(pg.FillBetweenItem(
                    *edges, brush=_color(self._band[0].color, 0.10)))
        for slot, _text in bars.splits:
            price.plot.addItem(pg.InfiniteLine(
                pos=slot - 0.5, angle=90, movable=False,
                pen=pg.mkPen(PALETTE.warning, width=1, style=Qt.DotLine)))
        if bars.closes_only:                  # nothing but closes: a line
            self._candles = None
            price.plot.addItem(pg.PlotDataItem(bars.slot.astype(float), self._y(bars.close),
                                               pen=pg.mkPen(PALETTE.text, width=1.4)))
        else:
            self._candles = _CandleItem()
            price.plot.addItem(self._candles)
        self._add_lines(price)
        self._add_last(price)
        self._layer = MarksLayer(price.plot.vb, price.plot.getAxis("right"))
        self._layer.set_marks(bars, self._marks)
        price.values.setZValue(20)

        if has_volume:
            volume = self._add_pane(1, rows, 1, _ValueAxis("right", "compact"), ())
            volume.bars = _BarsItem(_color(PALETTE.series, 0.55))
            volume.plot.addItem(volume.bars)
        for i, pane in enumerate(self._panes, rows - len(self._panes)):
            drawn = self._add_pane(i, rows, pane.stretch, _ValueAxis("right"), pane.lines)
            drawn.y_range, drawn.histogram = pane.y_range, pane.histogram
            for level in (*pane.references, *((0.0,) if pane.histogram else ())):
                drawn.plot.addItem(pg.InfiniteLine(
                    pos=level, angle=0, movable=False,
                    pen=pg.mkPen(_color(PALETTE.text_secondary, 0.6), width=1,
                                 style=Qt.DotLine)))
            if pane.histogram is not None:
                drawn.bars = _BarsItem(_color(pane.histogram.color, 0.6))
                drawn.plot.addItem(drawn.bars)
            self._add_lines(drawn)
        price.plot.vb.sigResized.connect(lambda _vb: self._refit())

    def _add_pane(self, row: int, rows: int, stretch: int, axis: pg.AxisItem,
                  lines: Sequence[CandleLine]) -> _Drawn:
        box, dates = _TimeBox(enableMenu=False), _SlotAxis()
        dates.set_days(self._bars.days)
        plot = self._canvas.addPlot(row=row, col=0, viewBox=box,
                                    axisItems={"bottom": dates, "right": axis})
        _view_only(plot)
        plot.disableAutoRange()
        plot.hideAxis("left")
        plot.showAxis("right")
        axis.setWidth(_AXIS_PX)
        plot.showGrid(x=False, y=True, alpha=0.9)
        axis.setZValue(-1000)                # its gridlines go under the candles
        if row != rows - 1:
            plot.hideAxis("bottom")
        self._canvas.ci.layout.setRowStretchFactor(row, stretch)
        box.zoomed.connect(self._zoom)
        box.panned.connect(self._pan)
        box.reset.connect(lambda: self._move(*self._home))
        pen = _crosshair_pen()
        vline = pg.InfiniteLine(angle=90, pen=pen, movable=False)
        hline = pg.InfiniteLine(angle=0, pen=pen, movable=False)
        for item in (vline, hline):
            item.setZValue(30)
            item.setVisible(False)
            plot.addItem(item, ignoreBounds=True)
        # Text over the pane and its axis, outside the layout, so a new value
        # never lays the chart out again.
        level, values = QGraphicsTextItem(axis), QGraphicsTextItem(box)
        for item in (level, values):
            item.setFont(_font(_TICK_FONT_PX))
        values.setPos(2, -2)
        level.setVisible(False)
        drawn = _Drawn(plot, vline, hline, level, values, lines)
        self._drawn.append(drawn)
        return drawn

    def _add_last(self, price: _Drawn) -> None:
        self._last_line = pg.InfiniteLine(
            pos=float(self._y(self._bars.close[-1])), angle=0, movable=False,
            pen=pg.mkPen(self._last_color(), width=1, style=Qt.DotLine))
        price.plot.addItem(self._last_line, ignoreBounds=True)
        self._last_tag = AxisTag(price.plot.getAxis("right"))
        self._last_tag.setZValue(1)              # over the alerts' tags,
        price.level.setZValue(2)                 # and the pointer's level over both

    def _last_color(self) -> str:
        close = self._bars.close
        return PALETTE.good if len(close) < 2 or close[-1] >= close[-2] else PALETTE.critical

    def _place_tags(self) -> None:
        """Put the last close's tag beside its line, in the axis's own unit;
        neither shows while the level is out of view. Then the alerts' tags,
        clear of it."""
        box, close = self._drawn[0].plot.vb, float(self._bars.close[-1])
        (_left, _right), (bottom, top) = box.viewRange()
        y = float(self._y(close))
        shown = bottom <= y <= top
        self._last_line.setVisible(shown)
        self._last_tag.setVisible(shown)
        down = box.height() * (top - y) / (top - bottom) if shown else None
        if shown:
            self._last_tag.put(down, self._axis_text(close), self._last_color(), PALETTE.tag_ink)
        self._layer.place_tags(self._axis_text, down)

    def _axis_text(self, price: float) -> str:
        """A price in the axis's own unit."""
        return f"{price / self._base.close - 1:+,.2%}" if self._percent else f"{price:,.2f}"

    def _add_lines(self, drawn: _Drawn) -> None:
        draw = self._y if drawn is self._drawn[0] else np.asarray
        for line in drawn.lines:
            shown = np.isfinite(line.values)      # only the first bars are blank
            curve = pg.PlotDataItem(self._bars.slot[shown].astype(float),
                                    draw(line.values[shown]), pen=self._pen(line))
            self._curves.append((curve, line))
            drawn.plot.addItem(curve)
            curve.setClipToView(True)             # only once parented (StackedTimeSeries)
            curve.setDownsampling(auto=True, method="peak")

    def _pen(self, line: CandleLine) -> QPen:
        return pg.mkPen(line.color, width=1 if self._thin else line.width,
                        style=Qt.DashLine if line.dashed else Qt.SolidLine)

    # -- moving -------------------------------------------------------------
    def _fitted(self, left: float, right: float) -> tuple[float, float]:
        """The nearest view that's at least ``_MIN_SLOTS`` wide and stays on
        the stored sessions and the room after them. A series shorter than
        that sits in the middle."""
        n = len(self._bars.days)
        width = min(max(right - left, float(_MIN_SLOTS)), self._widest())
        spare = max(_MIN_SLOTS - n, 0) / 2.0
        low, high = -0.5 - spare, n - 0.5 + (spare or _ROOM * width)
        left = (left + right - width) / 2.0
        left = min(max(left, low), high - width)
        return left, left + width

    def _widest(self) -> float:
        """Every session, in the ``1 − _ROOM`` of the view that isn't room."""
        return max(len(self._bars.days) / (1.0 - _ROOM), float(_MIN_SLOTS))

    def _move(self, left: float, right: float) -> None:
        if self._bars is None:
            return
        self._edges = self._fitted(left, right)
        self._refit()

    def _zoom(self, factor: float, about: float) -> None:
        """Scale the width by ``factor``, keeping ``about`` where it is."""
        if self._bars is None:
            return
        left, right = self._edges
        width = min(max((right - left) * factor, float(_MIN_SLOTS)), self._widest())
        share = (about - left) / (right - left)
        self._move(about - share * width, about + (1.0 - share) * width)

    def _pan(self, slots: float) -> None:
        left, right = self._edges
        self._move(left + slots, right + slots)

    def _refit(self) -> None:
        """Fit every pane to what it draws in view (class docstring)."""
        if self._bars is None or not self._drawn:
            return
        bars, (left, right) = self._bars, self._edges
        price = self._drawn[0]
        self._unit = unit_for(price.plot.vb.width() / (right - left))
        if (self._unit != DAY) != self._thin:
            self._thin = self._unit != DAY
            for curve, line in self._curves:
                curve.setPen(self._pen(line))
        candles = bars.candles[self._unit]
        shown = candles.between(left + 0.5, right - 0.5)
        center = candles.center[shown]
        sessions = float(np.median(candles.last - candles.first + 1))
        lo, hi = np.searchsorted(bars.slot, (left, right))
        self._base = bars.base(self.view[0])
        price.plot.getAxis("right").set_scale(
            self._log, self._base.close if self._percent else None)

        low, high = self._y(candles.low[shown]), self._y(candles.high[shown])
        if self._candles is not None:
            self._candles.set_candles(center, sessions, self._y(candles.open[shown]), high, low,
                                      self._y(candles.close[shown]))
        over = [*self._lines, *(self._band or ())]
        self._fit_y(price, [low, high, *(self._y(line.values[lo:hi]) for line in over)],
                    room=self._layer.room)
        for drawn in self._drawn[1:]:
            heights = (candles.volume[shown] if drawn.histogram is None and drawn.bars
                       else drawn.histogram.values[candles.end[shown]] if drawn.histogram
                       else None)
            if drawn.bars is not None:
                drawn.bars.set_bars(center, sessions, heights)
            zero = [np.zeros(1)] if drawn.bars is not None else []
            self._fit_y(drawn, [*zero, *([] if heights is None else [heights]),
                                *(line.values[lo:hi] for line in drawn.lines)],
                        floor=0.0 if drawn.bars is not None and drawn.histogram is None else None)
        for drawn in self._drawn:
            drawn.plot.setXRange(left, right, padding=0)
        self._layer.place(self._unit, _BODY * sessions, (left, right),
                          tuple(price.plot.vb.viewRange()[1]), self._y)
        self._place_tags()
        self._read()
        self.view_changed.emit()

    @staticmethod
    def _fit_y(drawn: _Drawn, values: Sequence[np.ndarray], floor: float | None = None,
               room: tuple[int, int] = (0, 0)) -> None:
        """The pane's range: its fixed one, or its values' with room to spare,
        and enough above them for the line of text at the top. ``room`` is
        what the marks need above and below, in pixels."""
        if drawn.y_range is not None:
            drawn.plot.setYRange(*drawn.y_range, padding=0)
            return
        every = np.concatenate(values) if values else np.empty(0)
        every = every[np.isfinite(every)]
        low, high = (float(every.min()), float(every.max())) if len(every) else (0.0, 1.0)
        span = high - low or max(abs(high) * 0.02, 1e-6)
        height = max(drawn.plot.vb.height(), 1.0)
        above = max(_PAD, min((_VALUES_PX + room[0]) / height, 0.4))
        below = min(room[1] / height, 0.3)
        whole = span / (1 - above - below)          # the pane, in the values' own unit
        bottom = floor if floor is not None else low - max(_PAD * span, below * whole)
        drawn.plot.setYRange(bottom, high + above * whole, padding=0)

    # -- hover ----------------------------------------------------------------
    def _on_mouse_moved(self, pos: QPointF) -> None:
        self._pointer = pos
        self._read()

    def _on_leave(self) -> None:
        self._pointer = None
        self._read()

    def _read(self) -> None:
        """The crosshair and the values under the pointer, wherever a move or
        a refit has left it; the last bar in view when it's off the panes."""
        if self._bars is None:
            return
        pos = self._pointer
        under = None if pos is None else next(
            (d for d in self._drawn if d.plot.vb.sceneBoundingRect().contains(pos)), None)
        if under is None:
            for drawn in self._drawn:
                for item in (drawn.vline, drawn.hline, drawn.level):
                    item.setVisible(False)
            self._layer.point_at(None)
            self._show_values(None)
            return
        point = under.plot.vb.mapSceneToView(pos)
        first, last = self.view
        slot = min(max(round(point.x()), first), last)
        candles = self._bars.candles[self._unit]
        i = candles.at(slot)
        x = float(slot) if i is None else float(candles.center[i])
        for drawn in self._drawn:
            drawn.vline.setPos(x)
            drawn.vline.setVisible(True)
            drawn.hline.setVisible(drawn is under)
            drawn.level.setVisible(drawn is under)
        under.hline.setPos(point.y())
        under.level.setHtml(f"<div style='background-color:{PALETTE.border_strong}; "
                            f"color:{PALETTE.text}'>{self._level_text(under, point.y())}</div>")
        middle = under.plot.getAxis("right").mapFromScene(pos).y()
        under.level.setPos(2, middle - under.level.boundingRect().height() / 2)
        self._layer.point_at(x)
        self._show_values(slot, self._layer.alert_at(slot, middle)
                          if under is self._drawn[0] else "")

    def _level_text(self, drawn: _Drawn, y: float) -> str:
        """The level under the pointer: a price and, on the % axis, its
        change from the base above it; elsewhere the pane's own value."""
        if drawn is not self._drawn[0]:
            return compact_number(y) if drawn.bars and not drawn.histogram else f"{y:,.2f}"
        price = math.exp(y) if self._log else y
        text = f"{price:,.2f}"
        return f"{price / self._base.close - 1:+,.2%}<br>{text}" if self._percent else text

    def _show_values(self, slot: int | None, alert: str = "") -> None:
        """The candle at ``slot`` in the readout with its marks and the
        ``alert`` pointed at, and each pane's own values; the last candle in
        view when None."""
        bars, candles = self._bars, self._bars.candles[self._unit]
        if slot is None:
            shown = candles.between(self._edges[0] + 0.5, self._edges[1] - 0.5)
            i = shown.stop - 1 if shown.stop > shown.start else None
            slot = self.view[1] if i is None else int(candles.last[i])
        else:
            i = candles.at(slot)
        strong = f"color:{PALETTE.text}"
        day = bars.days[slot]
        x = float(slot) if i is None else float(candles.center[i])
        marks = [f"<span style='{strong}'>{text}</span>"
                 for text in (*self._layer.said_at(x), alert) if text]
        if i is None:
            self._readout.setText("&nbsp;&nbsp;·&nbsp;&nbsp;".join(
                [f"<b style='{strong}'>{day:%a %b %d, %Y}</b>", "no stored bar", *marks]))
            for drawn in self._drawn:
                drawn.values.setHtml("")
            return
        when = {DAY: f"{day:%a %b %d, %Y}", MONTH: f"{day:%B %Y}"}.get(
            self._unit, f"Week of {bars.days[candles.first[i]]:%b %d, %Y}")
        end = int(candles.end[i])
        prices = [("Close", candles.close[i])]
        if not bars.closes_only:
            prices = [("O", candles.open[i]), ("H", candles.high[i]), ("L", candles.low[i]),
                      ("C", candles.close[i])]
        parts = [f"<b style='{strong}'>{when}</b>",
                 "&nbsp;&nbsp;".join(f"{name} <b style='{strong}'>{value:,.2f}</b>"
                                     for name, value in prices)]
        if i > 0:
            change = candles.close[i] / candles.close[i - 1] - 1.0
            ink = PALETTE.good if change >= 0 else PALETTE.critical
            parts.append(f"<span style='color:{ink}'>{change:+.2%}</span>")
        parts += marks                       # before the volume: a narrow page cuts the end
        if np.isfinite(candles.volume[i]):
            parts.append(f"Vol <b style='{strong}'>{compact_number(candles.volume[i])}</b>")
        self._readout.setText("&nbsp;&nbsp;·&nbsp;&nbsp;".join(parts))
        for drawn in self._drawn:
            drawn.values.setHtml(self._pane_text(drawn, i, end))

    def _pane_text(self, drawn: _Drawn, i: int, end: int) -> str:
        """One pane's values on the stored bar ``end``, candle ``i``'s last."""
        shown = list(drawn.lines)
        if drawn is self._drawn[0] and self._band is not None:
            shown += self._band
        if drawn.histogram is not None:
            shown.append(drawn.histogram)
        parts = []
        for line in shown:
            value = line.values[end]
            text = "—" if not np.isfinite(value) else line.fmt.format(value)
            parts.append(f"<span style='color:{line.color}'>{line.name}</span> "
                         f"<span style='color:{PALETTE.text}'>{text}</span>")
        if drawn.bars is not None and drawn.histogram is None:
            parts.append(f"<span style='color:{PALETTE.text_secondary}'>Volume</span>")
        # Backed by the surface, for where a line runs behind it.
        return (f"<span style='background-color:{PALETTE.surface}'>"
                f"{'&nbsp;&nbsp;&nbsp;'.join(parts)}</span>")
