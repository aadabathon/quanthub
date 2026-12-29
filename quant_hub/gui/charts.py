"""Interactive charts on pyqtgraph: price + volume, sparkline, forecast fan,
stacked time series, and histogram with a density overlay. Candles are in
``candles.py``.

Same rules as ``visualization/charts.py``: these widgets render, they never
compute. Every series arrives precomputed (closes, volumes, percentile
bands); the only arithmetic here is presentation — axis limits, converting
dates to epoch seconds, subsampling paths for legibility, and snapping the
crosshair to the nearest bar.

Why pyqtgraph (D31): it draws through Qt's scene graph, so a redraw costs a
few milliseconds instead of matplotlib's ~100 ms Agg rasterization. That is
what makes the crosshair track the mouse at frame rate.

Hover layer: every chart with a plot gets a snapped crosshair and a readout
line above the plot (date + values in text ink), per the data-viz method.
Most are view-only: the page's controls drive the range, and pyqtgraph's own
pan, zoom and context menu are off. The mouse moves two of them, in time only
(``time_view.py``): ``candles.py``'s chart (D183), and ``StackedTimeSeries``
with Ctrl held, since its pages scroll (D204).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd
import pyqtgraph as pg
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QGradient,
    QLinearGradient,
    QPainter,
    QPen,
)
from PySide6.QtWidgets import (
    QGraphicsItem,
    QLabel,
    QSizePolicy,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from quant_hub.data.treemap import Rect, two_level
from quant_hub.gui.components import label
from quant_hub.gui.theme import FONT_UI, PALETTE, SPACE_XS, font_family
from quant_hub.gui.time_view import DateAxis, TimeBox, TimeWindow, pass_wheel

_DAY_S = 86_400
_TICK_FONT_PX = 11
_SHADE_ALPHA = 0.32   # a background tint's opacity at value 1 (Shade)
_STACK_ALPHA = 0.5    # fill opacity of a stacked panel's areas
_MIN_DATES = 10       # the closest zoom of a chart over time
_ENDS = 0.01          # the room at each end of one, of its dates' length
_PANEL_PAD = 0.06     # and above and below what a panel draws


# ----------------------------------------------------------------- helpers

def epoch_seconds(index: pd.DatetimeIndex) -> np.ndarray:
    """Naive session dates -> float seconds, read as UTC so the date axis
    (built with ``utcOffset=0``) shows the same calendar day back."""
    return index.values.astype("datetime64[s]").astype(np.int64).astype(float)


def compact_number(value: float) -> str:
    for threshold, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(value) >= threshold:
            return f"{value / threshold:.1f}".rstrip("0").rstrip(".") + suffix
    return f"{value:.0f}"


def _color(hex_color: str, alpha: float = 1.0) -> QColor:
    color = QColor(hex_color)
    color.setAlphaF(alpha)
    return color


def _vertical_gradient(hex_color: str, top_alpha: float) -> QBrush:
    """Fill that fades from ``top_alpha`` at the series' high to clear at its
    low. ObjectBoundingMode spans the fill path's own bounding box; in item
    coordinates y grows with price, so stop 1 is the top on screen."""
    gradient = QLinearGradient(0, 0, 0, 1)
    gradient.setCoordinateMode(QGradient.ObjectBoundingMode)
    gradient.setColorAt(0.0, _color(hex_color, 0.0))
    gradient.setColorAt(1.0, _color(hex_color, top_alpha))
    return QBrush(gradient)


class _ValueAxis(pg.AxisItem):
    """Value axis formatting: ``price`` (1,234.5), ``money`` ($1,234),
    ``compact`` (300M) or ``percent`` (fractions shown as 12% / 1.5%)."""

    def __init__(self, orientation: str, kind: str = "price") -> None:
        super().__init__(orientation)
        self._kind = kind

    def logTickStrings(self, values, scale, spacing):  # noqa: N802 (pyqtgraph API)
        # Log mode passes exponents. Label whole decades only (10, 100, 1K):
        # the minor ticks between them would otherwise crowd the axis.
        return [compact_number(10 ** v) if abs(v - round(v)) < 1e-6 else "" for v in values]

    def tickStrings(self, values, scale, spacing):  # noqa: N802 (pyqtgraph API)
        if self.logMode:   # pyqtgraph's own tickStrings does this routing
            return self.logTickStrings(values, scale, spacing)
        if self._kind == "money":
            decimals = 0 if spacing >= 1 else 2
            return [f"${v:,.{decimals}f}" if v >= 0 else f"−${-v:,.{decimals}f}"
                    for v in values]
        if self._kind == "compact":
            return [compact_number(v) for v in values]
        if self._kind == "percent":
            decimals = 0 if spacing >= 0.01 else 1
            return [f"{v:.{decimals}%}" for v in values]
        if self._kind == "ln":   # a log-scale panel: the axis holds ln(value)
            # Three significant digits, without e-notation for prices in
            # the thousands (8,100, not 8.1e+03).
            return [f"{np.exp(v):,.0f}" if np.exp(v) >= 100 else f"{np.exp(v):,.3g}"
                    for v in values]
        decimals = 0 if spacing >= 1 else 2
        return [f"{v:,.{decimals}f}" for v in values]


def _style_axis(axis: pg.AxisItem) -> None:
    axis.setPen(pg.mkPen(PALETTE.grid))
    axis.setTextPen(pg.mkPen(PALETTE.muted))
    font = pg.QtGui.QFont(font_family(FONT_UI))
    font.setPixelSize(_TICK_FONT_PX)
    axis.setTickFont(font)
    axis.setStyle(tickLength=0, tickTextOffset=8)


def _view_only(plot: pg.PlotItem) -> None:
    plot.setMouseEnabled(x=False, y=False)
    plot.hideButtons()
    plot.setMenuEnabled(False)
    plot.vb.setDefaultPadding(0.0)
    for name in ("left", "right", "bottom", "top"):
        _style_axis(plot.getAxis(name))


def _crosshair_pen() -> QPen:
    pen = pg.mkPen(_color(PALETTE.text_secondary, 0.45), width=1)
    pen.setStyle(Qt.DashLine)
    return pen


def _ln(values):
    """Natural logs for a log-scale panel; a non-positive value draws as a gap."""
    values = np.asarray(values, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(values > 0, np.log(np.where(values > 0, values, 1.0)), np.nan)


class AxisTag(QGraphicsItem):
    """A filled label on a price axis, at a level: the last close (D200). It
    sits in the axis's own strip, over its labels and beside the plot."""

    HEIGHT = 17

    def __init__(self, axis: pg.AxisItem) -> None:
        super().__init__(axis)
        self._axis = axis
        self._y, self._text = 0.0, ""
        self._fill, self._ink = QColor(PALETTE.raised), QColor(PALETTE.text)

    def put(self, y: float, text: str, fill: str, ink: str) -> None:
        """Show ``text`` centered ``y`` pixels down the axis."""
        self.prepareGeometryChange()
        self._y, self._text = y, text
        self._fill, self._ink = QColor(fill), QColor(ink)
        self.setVisible(True)
        self.update()

    @property
    def text(self) -> str:
        return self._text

    def boundingRect(self) -> QRectF:  # noqa: N802 (Qt override)
        return QRectF(1, self._y - self.HEIGHT / 2, self._axis.width() - 3, self.HEIGHT)

    def paint(self, painter: QPainter, *_args) -> None:
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(self._fill)
        painter.drawRoundedRect(self.boundingRect(), 3, 3)
        painter.setPen(self._ink)
        painter.setFont(_font(_TICK_FONT_PX, True))
        painter.drawText(self.boundingRect().adjusted(5, 0, 0, 0),
                         int(Qt.AlignVCenter | Qt.AlignLeft), self._text)


def _readout_label() -> QLabel:
    """Hover readout above a plot. Rich text can't elide, so it may clip on
    a narrow card instead of widening it."""
    readout = label("", "readout")
    readout.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
    return readout


class _Canvas(pg.GraphicsLayoutWidget):
    """GraphicsLayoutWidget that reports when the mouse leaves it."""

    left = Signal()

    def leaveEvent(self, event) -> None:  # noqa: N802 (Qt override)
        self.left.emit()
        super().leaveEvent(event)


# ------------------------------------------------------------ price chart

class PriceVolumeChart(QWidget):
    """Area chart of closes over linked volume bars, with a last-price tag
    and a snapped crosshair readout."""

    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACE_XS)
        self._readout = _readout_label()
        layout.addWidget(self._readout)

        self._canvas = _Canvas()
        self._canvas.setBackground(PALETTE.surface)
        self._canvas.ci.setContentsMargins(0, 0, 0, 0)
        self._canvas.ci.setSpacing(2)
        layout.addWidget(self._canvas, 1)

        self._price = self._canvas.addPlot(
            row=0, col=0,
            axisItems={"bottom": pg.DateAxisItem("bottom", utcOffset=0),
                       "right": _ValueAxis("right")},
        )
        self._volume = self._canvas.addPlot(
            row=1, col=0,
            axisItems={"bottom": pg.DateAxisItem("bottom", utcOffset=0),
                       "right": _ValueAxis("right", "compact")},
        )
        self._canvas.ci.layout.setRowStretchFactor(0, 4)
        self._canvas.ci.layout.setRowStretchFactor(1, 1)
        for plot in (self._price, self._volume):
            _view_only(plot)
            plot.hideAxis("left")
            plot.showAxis("right")
            plot.getAxis("right").setWidth(58)
            plot.showGrid(x=False, y=True, alpha=0.9)
        self._price.hideAxis("bottom")
        self._volume.setXLink(self._price)

        self._curve = pg.PlotDataItem(pen=pg.mkPen(PALETTE.series, width=2))
        self._price.addItem(self._curve)
        self._bars: pg.BarGraphItem | None = None
        self._last_line = pg.InfiniteLine(
            angle=0, movable=False,
            pen=pg.mkPen(_color(PALETTE.series, 0.55), width=1, style=Qt.DotLine),
            label="", labelOpts={"position": 1.0, "color": "#ffffff",
                                 "fill": PALETTE.series, "anchors": [(1, 0.5), (1, 0.5)]},
        )
        self._price.addItem(self._last_line, ignoreBounds=True)

        pen = _crosshair_pen()
        self._vline = pg.InfiniteLine(angle=90, pen=pen, movable=False)
        self._vline_vol = pg.InfiniteLine(angle=90, pen=pen, movable=False)
        self._hline = pg.InfiniteLine(angle=0, pen=pen, movable=False)
        self._marker = pg.ScatterPlotItem(size=9, brush=pg.mkBrush(PALETTE.series),
                                          pen=pg.mkPen(PALETTE.surface, width=2))
        for item, plot in ((self._vline, self._price), (self._hline, self._price),
                           (self._marker, self._price), (self._vline_vol, self._volume)):
            plot.addItem(item, ignoreBounds=True)
        self._set_crosshair_visible(False)

        self._x = np.empty(0)
        self._close = np.empty(0)
        self._vol: np.ndarray | None = None
        self._dates: pd.DatetimeIndex | None = None
        self._canvas.scene().sigMouseMoved.connect(self._on_mouse_moved)
        self._canvas.left.connect(self._on_leave)

    def set_series(self, dates: pd.DatetimeIndex, close: np.ndarray,
                   volume: np.ndarray | None) -> None:
        self._dates = dates
        self._x = epoch_seconds(dates)
        self._close = np.asarray(close, dtype=float)
        has_volume = volume is not None and np.isfinite(volume).any()
        self._vol = np.asarray(volume, dtype=float) if has_volume else None

        low, high = float(self._close.min()), float(self._close.max())
        pad = max((high - low) * 0.08, high * 0.002)
        floor = low - pad
        self._curve.setData(self._x, self._close, fillLevel=floor,
                            brush=_vertical_gradient(PALETTE.series, 0.38))
        self._price.setYRange(floor, high + pad, padding=0)
        self._price.setXRange(self._x[0], self._x[-1] + _DAY_S, padding=0)
        self._last_line.setPos(self._close[-1])
        self._last_line.label.setFormat(f" {self._close[-1]:,.2f} ")

        if self._bars is not None:
            self._volume.removeItem(self._bars)
            self._bars = None
        self._volume.setVisible(self._vol is not None)
        if self._vol is not None:
            span_days = max((self._x[-1] - self._x[0]) / _DAY_S, 1.0)
            width = _DAY_S * (0.7 if span_days < 400 else 1.2)
            self._bars = pg.BarGraphItem(
                x=self._x, height=np.nan_to_num(self._vol), width=width,
                brush=_color(PALETTE.series, 0.55), pen=pg.mkPen(None),
            )
            self._volume.addItem(self._bars)
            self._volume.setYRange(0, float(np.nanmax(self._vol)) * 1.1, padding=0)
        self._show_readout(len(self._x) - 1)

    # -- hover ---------------------------------------------------------
    def _on_mouse_moved(self, pos: QPointF) -> None:
        if len(self._x) == 0:
            return
        inside = self._price.sceneBoundingRect().contains(pos) or (
            self._vol is not None and self._volume.sceneBoundingRect().contains(pos))
        if not inside:
            self._on_leave()
            return
        x = self._price.vb.mapSceneToView(pos).x()
        i = int(np.clip(np.searchsorted(self._x, x), 1, len(self._x) - 1))
        i = i if abs(self._x[i] - x) < abs(self._x[i - 1] - x) else i - 1
        self._vline.setPos(self._x[i])
        self._vline_vol.setPos(self._x[i])
        self._hline.setPos(self._close[i])
        self._marker.setData([self._x[i]], [self._close[i]])
        self._set_crosshair_visible(True)
        self._show_readout(i)

    def _on_leave(self) -> None:
        self._set_crosshair_visible(False)
        if len(self._x):
            self._show_readout(len(self._x) - 1)

    def _set_crosshair_visible(self, visible: bool) -> None:
        for item in (self._vline, self._vline_vol, self._hline, self._marker):
            item.setVisible(visible)

    def _show_readout(self, i: int) -> None:
        assert self._dates is not None
        parts = [f"<b style='color:{PALETTE.text}'>{self._dates[i]:%b %d, %Y}</b>",
                 f"Close <b style='color:{PALETTE.text}'>{self._close[i]:,.2f}</b>"]
        if i > 0:
            change = self._close[i] / self._close[i - 1] - 1.0
            ink = PALETTE.good if change >= 0 else PALETTE.critical
            parts.append(f"<span style='color:{ink}'>{change:+.2%}</span>")
        if self._vol is not None and np.isfinite(self._vol[i]):
            parts.append(f"Vol <b style='color:{PALETTE.text}'>{compact_number(self._vol[i])}</b>")
        self._readout.setText("&nbsp;&nbsp;·&nbsp;&nbsp;".join(parts))


# --------------------------------------------------------------- sparkline

class Sparkline(pg.PlotWidget):
    """A tiny axis-less trend line for table cells."""

    def __init__(self, values: np.ndarray, width: int = 120, height: int = 34) -> None:
        super().__init__(background=None)
        self.setFixedSize(width, height)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        plot = self.getPlotItem()
        _view_only(plot)
        plot.hideAxis("left")
        plot.hideAxis("bottom")
        plot.setContentsMargins(0, 4, 0, 4)
        values = np.asarray(values, dtype=float)
        x = np.arange(len(values), dtype=float)
        floor = float(values.min())
        plot.plot(x, values, pen=pg.mkPen(PALETTE.series, width=1.5),
                  fillLevel=floor, brush=_vertical_gradient(PALETTE.series, 0.30))
        plot.setYRange(floor, float(values.max()), padding=0.05)


# ---------------------------------------------------------------- fan chart

class FanChart(QWidget):
    """A Monte Carlo fan: faint sample paths, 50% and 90% bands, and the
    median path. Optionally preceded by a history line (split by a dashed
    "now" line) and overlaid with named curves on the fan's dates (e.g. the
    closed-form mean, or one highlighted path)."""

    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACE_XS)
        self._readout = _readout_label()
        layout.addWidget(self._readout)
        self._canvas = _Canvas()
        self._canvas.setBackground(PALETTE.surface)
        self._canvas.ci.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._canvas, 1)
        self._plot = self._canvas.addPlot(
            axisItems={"bottom": pg.DateAxisItem("bottom", utcOffset=0),
                       "left": _ValueAxis("left")})
        _view_only(self._plot)
        self._plot.getAxis("left").setWidth(52)
        self._plot.showGrid(x=False, y=True, alpha=0.9)

        self._items: list[pg.GraphicsObject] = []
        self._vline = pg.InfiniteLine(angle=90, pen=_crosshair_pen(), movable=False)
        self._plot.addItem(self._vline, ignoreBounds=True)
        self._vline.setVisible(False)
        self._hist_x = np.empty(0)
        self._fan_x = np.empty(0)
        self._overlays: Sequence[Series] = ()
        self._canvas.scene().sigMouseMoved.connect(self._on_mouse_moved)
        self._canvas.left.connect(self._on_leave)

    def set_fan(self, fan_dates: pd.DatetimeIndex, paths: np.ndarray,
                bands: dict[int, np.ndarray], n_paths: int, *,
                hist_dates: pd.DatetimeIndex | None = None,
                hist_close: np.ndarray | None = None,
                overlays: Sequence[Series] = (), max_drawn: int = 160) -> None:
        for item in self._items:
            self._plot.removeItem(item)
        self._items = []
        has_history = hist_dates is not None and len(hist_dates) > 0
        self._hist_dates = hist_dates if has_history else None
        self._hist_x = epoch_seconds(hist_dates) if has_history else np.empty(0)
        self._hist_close = np.asarray(hist_close, dtype=float) if has_history else np.empty(0)
        self._fan_dates, self._fan_x = fan_dates, epoch_seconds(fan_dates)
        self._bands, self._overlays = bands, overlays

        # Sample paths: one curve item with breaks between paths (fast).
        shown = paths[:max_drawn]
        xs = np.tile(self._fan_x, len(shown))
        connect = np.ones(xs.size, dtype=bool)
        connect[len(self._fan_x) - 1::len(self._fan_x)] = False
        self._add(pg.PlotCurveItem(xs, shown.ravel(), connect=connect,
                                   pen=pg.mkPen(_color(PALETTE.series, 0.10), width=1)))
        for low, high, alpha in ((5, 95, 0.10), (25, 75, 0.16)):
            lo = pg.PlotCurveItem(self._fan_x, bands[low], pen=pg.mkPen(None))
            hi = pg.PlotCurveItem(self._fan_x, bands[high], pen=pg.mkPen(None))
            self._add(lo)
            self._add(hi)
            self._add(pg.FillBetweenItem(lo, hi, brush=_color(PALETTE.series, alpha)))
        self._add(pg.PlotCurveItem(self._fan_x, bands[50],
                                   pen=pg.mkPen(PALETTE.series_light, width=1.8)))
        for series in overlays:
            self._add(pg.PlotCurveItem(self._fan_x, series.values, pen=pg.mkPen(
                series.color, width=series.width,
                style=Qt.DashLine if series.dashed else Qt.SolidLine)))
        if has_history:
            self._add(pg.PlotCurveItem(self._hist_x, self._hist_close,
                                       pen=pg.mkPen(PALETTE.series, width=2)))

        top = float(max(np.max(bands[95]), *(np.nanmax(o.values) for o in overlays),
                        self._hist_close.max() if has_history else -np.inf))
        bottom = float(min(np.min(bands[5]), *(np.nanmin(o.values) for o in overlays),
                           self._hist_close.min() if has_history else np.inf))
        pad = (top - bottom) * 0.06
        self._plot.setYRange(max(bottom - pad, 0.0), top + pad * (3 if has_history else 1),
                             padding=0)
        first = self._hist_x[0] if has_history else self._fan_x[0]
        self._plot.setXRange(first, self._fan_x[-1], padding=0.01)

        if has_history:
            now = pg.InfiniteLine(pos=self._fan_x[0], angle=90, movable=False,
                                  pen=pg.mkPen(_color(PALETTE.text_secondary, 0.6), width=1,
                                               style=Qt.DashLine))
            self._add(now, ignore_bounds=True)
            for text, anchor in (("Historical  ", (1, 0)),
                                 (f"  Forecast · {n_paths:,} paths", (0, 0))):
                tag = pg.TextItem(text, color=PALETTE.text_secondary, anchor=anchor)
                tag.setPos(self._fan_x[0], top + pad * 3)
                self._add(tag, ignore_bounds=True)
        self._show_readout(None)

    def _add(self, item, ignore_bounds: bool = False) -> None:
        self._plot.addItem(item, ignoreBounds=ignore_bounds)
        self._items.append(item)

    def _on_mouse_moved(self, pos: QPointF) -> None:
        if len(self._fan_x) == 0 or not self._plot.sceneBoundingRect().contains(pos):
            self._on_leave()
            return
        x = self._plot.vb.mapSceneToView(pos).x()
        if len(self._hist_x) and x <= self._fan_x[0]:
            i = int(np.clip(np.searchsorted(self._hist_x, x), 0, len(self._hist_x) - 1))
            self._vline.setPos(self._hist_x[i])
            self._show_readout(("hist", i))
        else:
            i = int(np.clip(np.searchsorted(self._fan_x, x), 0, len(self._fan_x) - 1))
            self._vline.setPos(self._fan_x[i])
            self._show_readout(("fan", i))
        self._vline.setVisible(True)

    def _on_leave(self) -> None:
        self._vline.setVisible(False)
        if len(self._fan_x):
            self._show_readout(None)

    def _show_readout(self, at: tuple[str, int] | None) -> None:
        strong = f"color:{PALETTE.text}"
        sep = "&nbsp;&nbsp;·&nbsp;&nbsp;"
        if at is None:
            at = ("fan", len(self._fan_x) - 1)
        kind, i = at
        if kind == "hist":
            self._readout.setText(
                f"<b style='{strong}'>{self._hist_dates[i]:%b %d, %Y}</b>{sep}"
                f"Close <b style='{strong}'>{self._hist_close[i]:,.2f}</b>")
            return
        b = self._bands
        parts = [f"<b style='{strong}'>{self._fan_dates[i]:%b %d, %Y}</b>",
                 f"<span style='color:{PALETTE.series_light}'>━</span> Median "
                 f"<b style='{strong}'>{b[50][i]:,.2f}</b>",
                 f"90% band <b style='{strong}'>{b[5][i]:,.2f} – {b[95][i]:,.2f}</b>"]
        for series in self._overlays:
            parts.append(f"{_swatch(series)} {series.name} "
                         f"<b style='{strong}'>{series.fmt.format(series.values[i])}</b>")
        self._readout.setText(sep.join(parts))

    def clear(self) -> None:
        for item in self._items:
            self._plot.removeItem(item)
        self._items = []
        self._hist_x = self._fan_x = np.empty(0)
        self._readout.setText("")


# ------------------------------------------------------ stacked time series

@dataclass(frozen=True)
class Series:
    """One line in a ``Panel``. ``fmt`` formats its value in the readout.

    ``bridge`` draws the line through dates where it has no value (NaN), for
    a series on its own calendar among others: a monthly series among daily
    ones would otherwise draw nothing. The readout still shows "—" there.
    ``detail`` is a second value the readout shows after the first, in
    ``detail_fmt`` (the Overlay page's price beside its change)."""

    name: str
    values: np.ndarray
    color: str = PALETTE.series
    width: float = 1.6
    dashed: bool = False
    fmt: str = "{:,.2f}"
    fill: bool = False      # shade between the line and zero (drawdowns)
    bridge: bool = False
    detail: np.ndarray | None = None
    detail_fmt: str = "{:,.2f}"


@dataclass(frozen=True)
class Band:
    """A shaded interval in a ``Panel`` (a confidence band), drawn under the
    lines and read out as ``lower – upper``."""

    name: str
    lower: np.ndarray
    upper: np.ndarray
    color: str = PALETTE.series
    fmt: str = "{:,.2f}"


@dataclass(frozen=True)
class Shade:
    """A background tint in a ``Panel``: each date's column is ``color`` at
    an opacity proportional to its value in ``values`` (0–1), such as a
    regime's probability. Tints of several shades blend. Not in the
    readout: another panel carries the values."""

    values: np.ndarray
    color: str


@dataclass(frozen=True)
class Bars:
    """Bars in a ``Panel`` on their own dates: one a month of insider
    purchases, say (S4a, D146). Each bar is centered on its date,
    ``width_days`` wide, from zero to its value; the readout shows the bar
    under the crosshair, if any. A line would draw slopes between dates
    that aren't there. ``readout_magnitude`` reads out a bar drawn below
    zero by its size (sales drawn down, read as dollars sold)."""

    name: str
    dates: pd.DatetimeIndex
    values: np.ndarray
    color: str = PALETTE.series
    width_days: float = 20.0
    fmt: str = "{:,.2f}"
    readout_magnitude: bool = False


@dataclass(frozen=True)
class Panel:
    """One row of a ``StackedTimeSeries``: a title, its lines, the axis
    format, a relative height, and optional horizontal reference lines
    ``(label, value)`` drawn dotted with their label at the right.

    ``y_range`` fixes the value axis instead of fitting everything drawn,
    for a scale of its own.

    ``y_limits`` is the widest the value axis goes: the unzoomed chart shows
    all of it, and a zoomed one fits what's in view inside it. ``y_range``
    stays as it is at any zoom, for a scale that means something whole
    (a probability's 0 to 1).

    ``stacked`` draws the series as stacked areas, each on top of the ones
    before (shares that sum to one, such as regime probabilities), while
    the readout still shows each series' own value. ``shades`` tint the
    background behind everything.

    ``marks`` are dates drawn as faint dotted vertical lines, under the
    lines and outside the readout: events on another calendar, such as short
    interest's settlement dates beside daily short volume (X, D171).

    ``log_scale`` draws the panel's series, bands, references and range as
    their natural logs, so equal percentage moves look equal (a ratio), and
    labels the axis with the values themselves; the readout shows them too.
    The logs are drawn directly rather than through pyqtgraph's log mode,
    which ``PlotCurveItem`` ignores. Values must be positive."""

    title: str
    series: Sequence[Series]
    axis: str = "price"
    stretch: int = 1
    zero_line: bool = False
    references: Sequence[tuple[str, float]] = ()
    bands: Sequence[Band] = ()
    y_range: tuple[float, float] | None = None
    stacked: bool = False
    shades: Sequence[Shade] = ()
    log_scale: bool = False
    bars: Sequence[Bars] = ()
    marks: Sequence[pd.Timestamp] = ()
    y_limits: tuple[float, float] | None = None


def _days(dte: float) -> str:
    """Days to expiry as a label: real expiries are fractional (they run to
    16:00 New York), so 6.93 shows as "7d"."""
    return f"{dte:.0f}d"


def _swatch(series: Series) -> str:
    glyph = "╍" if series.dashed else "━"
    return f"<span style='color:{series.color}'>{glyph}</span>"


class _PanelAxis(_ValueAxis):
    """A value axis whose wheel is the chart's, or the page's."""

    def wheelEvent(self, event) -> None:  # noqa: N802 (Qt override)
        pass_wheel(self, event)


@dataclass
class _Fit:
    """What sets a zoomed panel's height: values as drawn, on their dates.
    ``joined`` for a line, which is also in view between two dates."""

    x: np.ndarray
    y: np.ndarray
    joined: bool = True

    def between(self, left: float, right: float) -> np.ndarray:
        shown = self.y[np.searchsorted(self.x, left):np.searchsorted(self.x, right, "right")]
        if not self.joined or not len(self.x):
            return shown
        ends = [x for x in (left, right) if self.x[0] <= x <= self.x[-1]]
        return np.r_[shown, np.interp(ends, self.x, self.y)]


class StackedTimeSeries(QWidget):
    """Panels sharing one date axis, with a single crosshair across all of
    them and a readout of every series at the hovered date.

    **The mouse moves it in time** (D204): Ctrl and the wheel zoom about the
    pointer, a drag pans once zoomed, and a double click shows all of it
    again. The plain wheel is the page's. Each step refits every panel to
    what's in view, except one with a ``y_range``. ``link_time`` gives several
    charts of the same dates one zoom and one crosshair. Drawing the same
    dates again keeps the zoom; other dates start whole.

    Lines are 1 px wide while it moves and get their width back at rest: Qt
    strokes a wider antialiased line much more slowly.

    ``readout_per_panel`` gives each panel its own readout line, for charts
    with more values than one line holds. ``readout_columns`` breaks a
    panel's readout after every that many series (0: never), for a panel of
    many lines (the Overlay page's eight)."""

    def __init__(self, readout_per_panel: bool = False, readout_columns: int = 0) -> None:
        super().__init__()
        self._per_panel = readout_per_panel
        self._columns = readout_columns
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACE_XS)
        self._readout = _readout_label()
        layout.addWidget(self._readout)
        self._canvas = _Canvas()
        self._canvas.setBackground(PALETTE.surface)
        self._canvas.ci.setContentsMargins(0, 0, 0, 0)
        self._canvas.ci.setSpacing(6)
        layout.addWidget(self._canvas, 1)
        self._plots: list[pg.PlotItem] = []
        self._vlines: list[pg.InfiniteLine] = []
        self._panels: Sequence[Panel] = ()
        self._x = np.empty(0)
        self._dates: pd.DatetimeIndex | None = None
        self._fits: list[list[_Fit]] = []           # a panel's, for its height
        self._wide: list[tuple[pg.PlotDataItem, QPen, QPen]] = []   # its pens at rest, moving
        self._thin = False
        self._pointer: QPointF | None = None        # the mouse, in the scene; None off it
        self._time = TimeWindow(self)
        self._time.add(self)
        self._canvas.scene().sigMouseMoved.connect(self._on_mouse_moved)
        self._canvas.left.connect(self._on_leave)

    def set_panels(self, dates: pd.DatetimeIndex, panels: Sequence[Panel]) -> None:
        same = self._dates is not None and self._dates.equals(dates)
        self._canvas.ci.clear()
        self._plots, self._vlines, self._fits, self._wide = [], [], [], []
        self._thin = False
        self._panels, self._dates, self._x = panels, dates, epoch_seconds(dates)
        last = len(panels) - 1
        for row, panel in enumerate(panels):
            draw = _ln if panel.log_scale else np.asarray
            box = TimeBox(ctrl=True)
            box.zoomed.connect(lambda factor, about: self._time.zoom(self, factor, about))
            box.panned.connect(lambda by: self._time.pan(by))
            box.reset.connect(lambda: self._time.reset())
            plot = self._canvas.addPlot(
                row=row, col=0, viewBox=box,
                axisItems={"bottom": DateAxis(),
                           "right": _PanelAxis("right", "ln" if panel.log_scale else panel.axis)})
            _view_only(plot)
            plot.vb.setDefaultPadding(_PANEL_PAD)
            fits: list[_Fit] = []
            self._fits.append(fits)
            plot.hideAxis("left")
            plot.showAxis("right")
            plot.getAxis("right").setWidth(58)
            plot.showGrid(x=False, y=True, alpha=0.9)
            plot.setTitle(panel.title, color=PALETTE.text_secondary, size="9pt", justify="left")
            if row != last:
                plot.hideAxis("bottom")
            if row > 0:
                plot.setXLink(self._plots[0])
            if panel.zero_line:
                plot.addItem(pg.InfiniteLine(pos=0.0, angle=0, pen=pg.mkPen(PALETTE.border_strong)),
                             ignoreBounds=True)
            self._add_shades(plot, panel)
            for mark in epoch_seconds(pd.DatetimeIndex(panel.marks)) if panel.marks else ():
                plot.addItem(pg.InfiniteLine(
                    pos=float(mark), angle=90, movable=False,
                    pen=pg.mkPen(_color(PALETTE.text_secondary, 0.45), width=1, style=Qt.DotLine)),
                    ignoreBounds=True)
            for band in panel.bands:
                lower = pg.PlotCurveItem(self._x, draw(band.lower), pen=pg.mkPen(None))
                upper = pg.PlotCurveItem(self._x, draw(band.upper), pen=pg.mkPen(None))
                plot.addItem(lower)
                plot.addItem(upper)
                plot.addItem(pg.FillBetweenItem(lower, upper, brush=_color(band.color, 0.18)))
                fits += [_Fit(self._x, draw(band.lower)), _Fit(self._x, draw(band.upper))]
            for bars in panel.bars:
                plot.addItem(pg.BarGraphItem(
                    x=epoch_seconds(bars.dates), height=np.asarray(bars.values, dtype=float),
                    width=bars.width_days * _DAY_S, brush=_color(bars.color, 0.85),
                    pen=pg.mkPen(None)))
                fits += [_Fit(epoch_seconds(bars.dates), np.asarray(bars.values, dtype=float),
                              joined=False), _Fit(self._x, np.zeros(len(self._x)))]
            if panel.stacked:
                fits += self._add_stack(plot, panel)
            for series in () if panel.stacked else panel.series:
                style = Qt.DashLine if series.dashed else Qt.SolidLine
                pen = pg.mkPen(series.color, width=series.width, style=style)
                x, y = self._x, draw(series.values)
                if series.bridge:
                    drawn = np.isfinite(y)
                    x, y = x[drawn], y[drawn]
                curve = pg.PlotDataItem(x, y, pen=pen)
                if series.fill:
                    curve.setFillLevel(0.0)
                    curve.setBrush(_color(series.color, 0.22))
                    fits.append(_Fit(self._x, np.zeros(len(self._x))))
                plot.addItem(curve)
                # Enable clipping/downsampling only once parented: pyqtgraph
                # 0.14 adds an item to the scene before its ViewBox, and a
                # clipToView item queried in that window crashes.
                curve.setClipToView(True)
                curve.setDownsampling(auto=True, method="peak")
                fits.append(_Fit(x, y))
                if series.width > 1:
                    self._wide.append((curve, pen, pg.mkPen(series.color, width=1, style=style)))
            # References after the series, so their labels paint on top.
            for name, value in panel.references:
                plot.addItem(pg.InfiniteLine(
                    pos=float(draw(value)), angle=0, movable=False,
                    pen=pg.mkPen(_color(PALETTE.text_secondary, 0.7), width=1, style=Qt.DotLine),
                    label=name, labelOpts={"position": 0.99, "color": PALETTE.text_secondary,
                                           "fill": _color(PALETTE.surface, 0.85),
                                           "anchors": [(1, 1), (1, 1)]}))
            vline = pg.InfiniteLine(angle=90, pen=_crosshair_pen(), movable=False)
            vline.setVisible(False)
            plot.addItem(vline, ignoreBounds=True)
            self._plots.append(plot)
            self._vlines.append(vline)
            self._canvas.ci.layout.setRowStretchFactor(row, panel.stretch)
        if same:
            self.show_window()
        else:
            self._time.new_dates()

    # -- moving (``TimeWindow`` calls these) ---------------------------------
    def time_span(self) -> tuple[float, float] | None:
        if len(self._x) < 2:
            return None
        room = _ENDS * (self._x[-1] - self._x[0])
        return self._x[0] - room, self._x[-1] + room

    def closest(self) -> float:
        """``_MIN_DATES`` dates, at their usual spacing."""
        apart = self._x[_MIN_DATES - 1:] - self._x[:len(self._x) - _MIN_DATES + 1]
        return float(np.median(apart)) if len(self._x) > _MIN_DATES else np.inf

    def show_window(self) -> None:
        if not self._plots or not len(self._x):
            return
        edges = self._time.edges
        if self._time.moving and not self._thin:
            self._set_thin(True)
        if edges is None:
            self._plots[0].setXRange(self._x[0], self._x[-1], padding=_ENDS)
        else:
            self._plots[0].setXRange(*edges, padding=0)
        for plot, panel, fits in zip(self._plots, self._panels, self._fits, strict=True):
            plot.vb.movable = edges is not None
            draw = _ln if panel.log_scale else np.asarray
            fixed = panel.y_range or (panel.y_limits if edges is None else None)
            if fixed is not None:
                plot.setYRange(*(float(draw(v)) for v in fixed), padding=0.0)
            elif edges is None:
                plot.enableAutoRange(axis="y")
            else:
                self._fit(plot, fits, edges, None if panel.y_limits is None else
                          tuple(float(draw(v)) for v in panel.y_limits))
        if self._pointer is not None:
            self._on_mouse_moved(self._pointer)      # another date may be under it now
        else:
            self.show_pointer()

    @staticmethod
    def _fit(plot: pg.PlotItem, fits: Sequence[_Fit], edges: tuple[float, float],
             limits: tuple[float, float] | None) -> None:
        """The panel's height, for what it draws between ``edges``. With
        nothing there it stays as it was. A reference doesn't hold it open."""
        values = np.concatenate([fit.between(*edges) for fit in fits] or [np.empty(0)])
        values = values[np.isfinite(values)]
        if not len(values):
            return
        low, high = float(values.min()), float(values.max())
        if limits is not None:
            low, high = np.clip((low, high), *limits)
        if high <= low:
            half = max(abs(high) * 0.01, 1e-6)
            low, high = low - half, high + half
        plot.setYRange(low, high, padding=_PANEL_PAD)

    def at_rest(self) -> None:
        if self._thin:
            self._set_thin(False)

    def _set_thin(self, thin: bool) -> None:
        self._thin = thin
        for curve, wide, narrow in self._wide:
            curve.setPen(narrow if thin else wide)

    def _add_shades(self, plot: pg.PlotItem, panel: Panel) -> None:
        """One image with a pixel per calendar day, each holding its latest
        date's tint, so weekends and holidays don't shift columns and no
        seams show between them. The shades composite in order ("over"),
        each at ``_SHADE_ALPHA`` × its value. The image is as tall as the
        panel's data and then some: the view clips it, and it doesn't count
        toward the autorange."""
        if not panel.shades or not len(self._x):
            return
        x = self._x
        days = int(round((x[-1] - x[0]) / _DAY_S)) + 1
        grid = x[0] + np.arange(days) * _DAY_S
        latest = np.clip(np.searchsorted(x, grid + _DAY_S / 2, side="right") - 1, 0, len(x) - 1)
        premultiplied, alpha = np.zeros((days, 3)), np.zeros(days)
        for shade in panel.shades:
            values = np.clip(np.nan_to_num(np.asarray(shade.values, dtype=float)), 0, 1)
            a = (_SHADE_ALPHA * values[latest])[:, None]
            rgb = np.array(_color(shade.color).getRgbF()[:3])
            premultiplied = rgb * a + premultiplied * (1 - a)
            alpha = a[:, 0] + alpha * (1 - a[:, 0])
        rgba = np.zeros((days, 1, 4), dtype=np.ubyte)
        rgba[:, 0, :3] = np.round(255 * np.divide(
            premultiplied, alpha[:, None], out=np.zeros_like(premultiplied),
            where=alpha[:, None] > 0))
        rgba[:, 0, 3] = np.round(255 * alpha)
        if panel.y_range is not None:
            low, high = panel.y_range
        else:
            values = np.concatenate([np.asarray(s.values, dtype=float) for s in panel.series])
            values = values[np.isfinite(values)]
            low, high = (float(values.min()), float(values.max())) if len(values) else (0.0, 1.0)
        span = max(high - low, abs(high) * 1e-6, 1e-12)
        image = pg.ImageItem(rgba, levels=(0, 255))   # image[x, y]: one row, a column a day
        image.setRect(QRectF(grid[0] - _DAY_S / 2, low - span, days * _DAY_S,
                             high - low + 2 * span))
        plot.addItem(image, ignoreBounds=True)

    def _bar_text(self, bars: Bars, i: int) -> str:
        """The value of the bar under date ``i``, or "—"."""
        if not len(bars.dates):
            return "—"
        centers = epoch_seconds(bars.dates)
        j = int(np.argmin(np.abs(centers - self._x[i])))
        if abs(centers[j] - self._x[i]) > bars.width_days * _DAY_S / 2:
            return "—"
        value = float(bars.values[j])
        if not np.isfinite(value):
            return "—"
        return bars.fmt.format(abs(value) if bars.readout_magnitude else value)

    def _add_stack(self, plot: pg.PlotItem, panel: Panel) -> list[_Fit]:
        base = np.zeros(len(self._x))
        fits = [_Fit(self._x, base)]
        for series in panel.series:
            top = base + np.nan_to_num(np.asarray(series.values, dtype=float))
            lower = pg.PlotCurveItem(self._x, base, pen=pg.mkPen(None))
            upper = pg.PlotCurveItem(self._x, top, pen=pg.mkPen(series.color, width=1))
            plot.addItem(lower)
            plot.addItem(upper)
            fill = _color(series.color, _STACK_ALPHA)
            plot.addItem(pg.FillBetweenItem(lower, upper, brush=fill))
            fits.append(_Fit(self._x, top))
            base = top
        return fits

    def clear(self) -> None:
        self._canvas.ci.clear()
        self._plots, self._vlines, self._panels = [], [], ()
        self._fits, self._wide, self._dates = [], [], None
        self._x = np.empty(0)
        self._readout.setText("")

    # -- hover ----------------------------------------------------------------
    def _in_view(self) -> tuple[int, int] | None:
        """The first and last date in view, or None when none is."""
        if not len(self._x):
            return None
        left, right = self._time.edges or (self._x[0], self._x[-1])
        first = int(np.searchsorted(self._x, left))
        last = int(np.searchsorted(self._x, right, "right")) - 1
        return (first, last) if first <= last else None

    def _on_mouse_moved(self, pos: QPointF) -> None:
        plot = next((p for p in self._plots if p.sceneBoundingRect().contains(pos)), None)
        view = self._in_view()
        if plot is None or view is None:
            self._on_leave()
            return
        self._pointer = pos
        i = self._nearest(plot.vb.mapSceneToView(pos).x())
        self._time.point(float(self._x[min(max(i, view[0]), view[1])]))

    def _on_leave(self) -> None:
        self._pointer = None
        self._time.point(None)

    def _nearest(self, x: float) -> int:
        i = int(np.clip(np.searchsorted(self._x, x), 1, max(len(self._x) - 1, 1)))
        return i - 1 if i >= len(self._x) or x - self._x[i - 1] <= self._x[i] - x else i

    def show_pointer(self) -> None:
        """The crosshair on the date nearest the one pointed at here or on a
        linked chart, and its values. Off the chart, or on a date this one
        doesn't reach, it's the last date in view."""
        at, view = self._time.at, self._in_view()
        i = None
        if at is not None and view is not None:
            i = self._nearest(at)
            near = np.diff(self._x[max(i - 1, 0):i + 2]).max(initial=0.0)
            if abs(self._x[i] - at) > near or not view[0] <= i <= view[1]:
                i = None
        for vline in self._vlines:
            if i is not None:
                vline.setPos(self._x[i])
            vline.setVisible(i is not None)
        if i is None:
            i = view[1] if view is not None else len(self._x) - 1
        self._show_readout(i)

    def _show_readout(self, i: int) -> None:
        if self._dates is None or not len(self._x):
            return
        strong = f"color:{PALETTE.text}"
        sep = "&nbsp;&nbsp;·&nbsp;&nbsp;"
        lines = []
        for panel in self._panels:
            parts = []
            for series in panel.series:
                value = series.values[i]
                text = "—" if not np.isfinite(value) else series.fmt.format(value)
                if series.detail is not None and np.isfinite(value) \
                        and np.isfinite(series.detail[i]):
                    text += f" · {series.detail_fmt.format(series.detail[i])}"
                parts.append(f"{_swatch(series)} {series.name} <b style='{strong}'>{text}</b>")
            for bars in panel.bars:
                parts.append(f"<span style='color:{bars.color}'>▮</span> {bars.name} "
                             f"<b style='{strong}'>{self._bar_text(bars, i)}</b>")
            for band in panel.bands:
                parts.append(f"<span style='color:{band.color}'>▮</span> {band.name} "
                             f"<b style='{strong}'>{band.fmt.format(band.lower[i])} – "
                             f"{band.fmt.format(band.upper[i])}</b>")
            if self._columns:
                rows = [parts[k:k + self._columns] for k in range(0, len(parts), self._columns)]
                lines.append("<br>".join(sep.join(row) for row in rows))
            else:
                lines.append(sep.join(parts))
        date = f"<b style='{strong}'>{self._dates[i]:%b %d, %Y}</b>{sep}"
        self._readout.setText(date + ("<br>" if self._per_panel else sep).join(lines))


def link_time(*charts: StackedTimeSeries) -> None:
    """One zoom and one crosshair for ``charts``, whose dates are the same or
    nearly: call it once, when they're built."""
    shared = TimeWindow(charts[0])
    for chart in charts:
        chart._time = shared
        shared.add(chart)


# --------------------------------------------------------------- histogram

#: A log-count axis starts here, below one observation, so a bin of one
#: shows as a bar (HRH, D85).
_LOG_COUNT_FLOOR = 0.5


class Histogram(QWidget):
    """Density histogram with an optional normal-density overlay, or
    precomputed bins drawn as counts (``set_counts``, HRH).

    Presentation math only: binning (``np.histogram``) and the normal pdf
    drawn from supplied moments, exactly as ``visualization.charts`` does.
    ``set_counts`` draws bins and expected counts computed elsewhere
    (``data/return_distribution.py``) and does no arithmetic but log10.

    ``clip`` bounds the drawn range so one extreme value can't squeeze the
    rest into a few bars (V0). Values beyond it are counted in the readout,
    never dropped: densities stay per *all* values, so the bars' area is the
    share inside the range and a density overlay still matches.
    """

    def __init__(self, axis: str = "number", bin_fmt: str = "{:+.2f}") -> None:
        """``axis``: ``number``, ``percent`` or ``price`` tick labels;
        ``bin_fmt`` formats bin edges in the hover readout."""
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACE_XS)
        self._readout = _readout_label()
        layout.addWidget(self._readout)
        self._canvas = _Canvas()
        self._canvas.setBackground(PALETTE.surface)
        self._canvas.ci.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._canvas, 1)
        self._bin_fmt = bin_fmt
        self._markers: Sequence[tuple[Series, float]] = ()
        bottom = pg.AxisItem("bottom") if axis == "number" else _ValueAxis("bottom", axis)
        self._count_axis = _ValueAxis("right", "compact")
        self._plot = self._canvas.addPlot(axisItems={"bottom": bottom, "right": self._count_axis})
        _view_only(self._plot)
        self._plot.vb.setDefaultPadding(0.02)
        self._plot.hideAxis("left")
        self._plot.hideAxis("right")
        self._items: list[pg.GraphicsObject] = []
        self._edges = np.empty(0)
        self._density = np.empty(0)
        self._counts = np.empty(0)
        self._total = 0
        self._beyond = (np.empty(0), np.empty(0))     # below, above the clip range
        self._normal: tuple[float, float] | None = None
        self._normal_name = ""
        # What a bar's highlight covers: its drawn top and the bars' base
        # (densities from 0; counts from 0, or log10 counts from the floor).
        self._heights = np.empty(0)
        self._base = 0.0
        self._expected: np.ndarray | None = None      # counts mode: the normal's
        self._count_mode = False
        self._highlight = pg.BarGraphItem(x0=[0], x1=[0], height=[0],
                                          brush=_color(PALETTE.series_light, 0.95), pen=pg.mkPen(None))
        self._highlight.setVisible(False)
        self._plot.addItem(self._highlight)
        self._canvas.scene().sigMouseMoved.connect(self._on_mouse_moved)
        self._canvas.left.connect(self._on_leave)

    def set_data(self, values: np.ndarray, normal: tuple[float, float] | None = None,
                 normal_name: str = "Normal", bins: int | None = None,
                 markers: Sequence[tuple[Series, float]] = (),
                 clip: tuple[float, float] | None = None) -> None:
        """``markers``: vertical reference lines ``(style, x)``; the style's
        name and ``fmt`` label it in the readout legend, not on the plot, so
        close markers (mean vs. expectation) never collide. ``clip``: the
        drawn range, ``(low, high)`` (class docstring)."""
        self._clear_items()
        self._set_count_axis(False, log_y=False)
        values = np.asarray(values, dtype=float)
        values = values[np.isfinite(values)]
        shown = values
        self._beyond = (np.empty(0), np.empty(0))
        if clip is not None:
            low, high = clip
            if not low < high:
                raise ValueError(f"clip range must have low < high, got {clip}")
            inside = (values >= low) & (values <= high)
            shown = values[inside]
            self._beyond = (values[values < low], values[values > high])
        bins = bins or min(60, max(10, len(shown) // 8))
        self._edges = np.histogram_bin_edges(shown, bins=bins, range=clip)
        self._counts = np.histogram(shown, bins=self._edges)[0]
        self._total = len(values)
        self._density = self._counts / (self._total * np.diff(self._edges))
        self._heights, self._base, self._expected = self._density, 0.0, None
        self._normal, self._normal_name = normal, normal_name
        width = self._edges[1] - self._edges[0]
        gap = width * 0.08     # a hairline of surface between adjacent bars
        bars = pg.BarGraphItem(x0=self._edges[:-1] + gap / 2, x1=self._edges[1:] - gap / 2,
                               height=self._density, brush=_color(PALETTE.series, 0.85),
                               pen=pg.mkPen(None))
        self._plot.addItem(bars)
        self._items.append(bars)
        if normal is not None:
            mean, sd = normal
            x = np.linspace(self._edges[0], self._edges[-1], 240)
            pdf = np.exp(-0.5 * ((x - mean) / sd) ** 2) / (sd * math.sqrt(2.0 * math.pi))
            curve = pg.PlotDataItem(x, pdf, pen=pg.mkPen(PALETTE.text_secondary, width=1.5,
                                                         style=Qt.DashLine))
            self._plot.addItem(curve)
            self._items.append(curve)
        self._markers = markers
        for style, x in markers:
            line = pg.InfiniteLine(pos=x, angle=90, movable=False, pen=pg.mkPen(
                style.color, width=style.width,
                style=Qt.DashLine if style.dashed else Qt.SolidLine))
            self._plot.addItem(line)
            self._items.append(line)
        self._plot.setXRange(self._edges[0], self._edges[-1], padding=0.02)
        self._plot.setYRange(0, float(self._density.max()) * 1.12, padding=0)
        self._show_readout(None)

    def set_counts(self, edges: np.ndarray, counts: np.ndarray, *,
                   expected: np.ndarray | None = None, expected_name: str = "Normal",
                   markers: Sequence[tuple[Series, float]] = (), log_y: bool = False,
                   signed: bool = False, x_range: tuple[float, float] | None = None) -> None:
        """Draw precomputed bins as counts on a right-hand count axis.

        ``expected``: the reference's count per bin (the normal's), drawn as
        a dashed line through the bin centres. ``log_y``: counts on a log
        axis from ``_LOG_COUNT_FLOOR``, empty bins left out. ``signed``:
        bins centred below zero in the loss color, the rest in the gain
        color; the axis shows the sign too, so color is never the only
        signal. ``markers`` as in ``set_data``. ``x_range`` widens the view,
        to show a marker beyond the bins."""
        edges = np.asarray(edges, dtype=float)
        counts = np.asarray(counts, dtype=float)
        if len(edges) != len(counts) + 1 or len(counts) == 0:
            raise ValueError("need one more edge than counts, and at least one bin")
        self._clear_items()
        self._set_count_axis(True, log_y)
        self._edges, self._counts, self._total = edges, counts, int(round(counts.sum()))
        self._density = np.empty(0)
        self._beyond = (np.empty(0), np.empty(0))
        self._normal, self._normal_name = None, expected_name
        self._expected = None if expected is None else np.asarray(expected, dtype=float)
        if log_y:
            self._base = math.log10(_LOG_COUNT_FLOOR)
            with np.errstate(divide="ignore"):
                self._heights = np.where(counts > 0, np.log10(counts), np.nan)
        else:
            self._base, self._heights = 0.0, counts
        drawn = np.isfinite(self._heights)
        gap = (edges[1] - edges[0]) * 0.08
        centres = (edges[:-1] + edges[1:]) / 2
        brushes = [_color(PALETTE.critical if signed and c < 0 else
                          PALETTE.good if signed else PALETTE.series, 0.85)
                   for c in centres[drawn]]
        bars = pg.BarGraphItem(x0=edges[:-1][drawn] + gap / 2, x1=edges[1:][drawn] - gap / 2,
                               y0=self._base, height=self._heights[drawn] - self._base,
                               brushes=brushes, pen=pg.mkPen(None))
        self._plot.addItem(bars)
        self._items.append(bars)
        top = float(np.nanmax(self._heights)) if drawn.any() else self._base + 1.0
        if self._expected is not None:
            if log_y:
                floor = self._base - 1.0         # off the bottom, so the line runs out of view
                with np.errstate(divide="ignore"):
                    y = np.maximum(np.log10(np.maximum(self._expected, 1e-300)), floor)
            else:
                y = self._expected
            top = max(top, float(np.max(y)))
            curve = pg.PlotDataItem(centres, y, pen=pg.mkPen(PALETTE.text_secondary, width=1.5,
                                                             style=Qt.DashLine))
            self._plot.addItem(curve)
            self._items.append(curve)
        self._markers = markers
        for style, x in markers:
            line = pg.InfiniteLine(pos=x, angle=90, movable=False, pen=pg.mkPen(
                style.color, width=style.width,
                style=Qt.DashLine if style.dashed else Qt.SolidLine))
            self._plot.addItem(line)
            self._items.append(line)
        low, high = x_range if x_range is not None else (edges[0], edges[-1])
        self._plot.setXRange(low, high, padding=0.02)
        if log_y:
            self._plot.setYRange(self._base, top + 0.12, padding=0)
        else:
            self._plot.setYRange(0, top * 1.12, padding=0)
        self._show_readout(None)

    def _clear_items(self) -> None:
        for item in self._items:
            self._plot.removeItem(item)
        self._items = []
        self._highlight.setVisible(False)

    def _set_count_axis(self, shown: bool, log_y: bool) -> None:
        """The count axis's visibility and log labels. The flag is set on the
        axis alone: ``AxisItem.setLogMode`` would also put the view in log
        mode, and the bars here arrive already in log10."""
        self._count_mode = shown
        self._count_axis.logMode = log_y
        self._count_axis.picture = None
        self._count_axis.update()
        if shown:
            self._plot.showAxis("right")
            self._count_axis.setWidth(40)
        else:
            self._plot.hideAxis("right")

    def _on_mouse_moved(self, pos: QPointF) -> None:
        if not len(self._edges) or not self._plot.sceneBoundingRect().contains(pos):
            self._on_leave()
            return
        x = self._plot.vb.mapSceneToView(pos).x()
        i = int(np.clip(np.searchsorted(self._edges, x) - 1, 0, len(self._edges) - 2))
        height = self._heights[i]
        if np.isfinite(height):
            self._highlight.setOpts(x0=[self._edges[i]], x1=[self._edges[i + 1]],
                                    y0=[self._base], height=[height - self._base])
            self._highlight.setVisible(True)
        else:
            self._highlight.setVisible(False)
        self._show_readout(i)

    def _on_leave(self) -> None:
        self._highlight.setVisible(False)
        if len(self._edges):
            self._show_readout(None)

    def _show_readout(self, i: int | None) -> None:
        strong = f"color:{PALETTE.text}"
        total = self._total
        sep = "&nbsp;&nbsp;·&nbsp;&nbsp;"
        if i is None:
            # With markers the legend needs the room; the card names the sample.
            parts = [] if self._markers else [f"{total:,} observations · hover a bar"]
            if self._count_mode and self._expected is not None:
                parts.append(f"<span style='color:{PALETTE.text_secondary}'>╍</span> "
                             f"{self._normal_name}")
            below, above = self._beyond
            if len(below):
                parts.append(f"<b style='{strong}'>{len(below)}</b> below the chart, lowest "
                             f"<b style='{strong}'>{self._bin_fmt.format(below.min())}</b>")
            if len(above):
                parts.append(f"<b style='{strong}'>{len(above)}</b> above the chart, highest "
                             f"<b style='{strong}'>{self._bin_fmt.format(above.max())}</b>")
            if self._normal is not None:
                parts.append(f"<span style='color:{PALETTE.text_secondary}'>╍</span> "
                             f"{self._normal_name}")
            for style, x in self._markers:
                parts.append(f"{_swatch(style)} {style.name} "
                             f"<b style='{strong}'>{style.fmt.format(x)}</b>")
            self._readout.setText(sep.join(parts))
            return
        lo, hi = self._edges[i], self._edges[i + 1]
        share = self._counts[i] / total if total else 0.0
        lo_text, hi_text = self._bin_fmt.format(lo), self._bin_fmt.format(hi)
        if self._count_mode:
            expected = ("" if self._expected is None else
                        f"{sep}{self._normal_name.lower()} expects "
                        f"<b style='{strong}'>{self._expected[i]:,.1f}</b>")
            self._readout.setText(
                f"<b style='{strong}'>[{lo_text}, {hi_text})</b>{sep}"
                f"<b style='{strong}'>{int(self._counts[i]):,}</b> of {total:,} "
                f"({share:.1%}){expected}")
            return
        self._readout.setText(
            f"<b style='{strong}'>[{lo_text}, {hi_text})</b>&nbsp;&nbsp;·&nbsp;&nbsp;"
            f"<b style='{strong}'>{int(self._counts[i]):,}</b> obs ({share:.1%})&nbsp;&nbsp;·&nbsp;&nbsp;"
            f"density <b style='{strong}'>{self._density[i]:.3f}</b>")


# ------------------------------------------------------------ curve chart

@dataclass(frozen=True)
class Curve:
    """One y(x) line. ``fill``: None, ``"zero"`` (shade to zero in the line's
    color) or ``"signed"`` (profit green above zero, loss red below)."""

    name: str
    x: np.ndarray
    y: np.ndarray
    color: str = PALETTE.series
    width: float = 1.8
    dashed: bool = False
    fmt: str = "{:,.2f}"
    fill: str | None = None
    marker: str | None = None   # pyqtgraph symbol at each point ("o", "d")
    line: bool = True           # False: points only
    readout: bool = True        # False: leave out of the hover readout
                                # (sparse points that shouldn't be interpolated)
    hollow: Sequence[bool] = ()  # per point: True draws its marker as an outline
                                 # (a value that's mostly extrapolated)


class CurveChart(QWidget):
    """Lines over a numeric x axis (spot, path count): option profiles, P&L
    diagrams, Monte Carlo convergence. Hover snaps to the x grid of the first
    curve and reads every curve there (interpolated when grids differ).

    Extras: labelled vertical reference lines (spot, strike), a zero line,
    labelled points on the axis (breakevens), and a shaded band between two
    y arrays (a confidence interval), read out with ``band_fmt``."""

    def __init__(self, x_axis: str = "price", y_axis: str = "price", log_x: bool = False,
                 x_name: str = "S", x_fmt: str = "{:,.2f}", band_fmt: str = "{:,.4f}") -> None:
        """``band_fmt`` formats the band's bounds in the readout."""
        super().__init__()
        self._band_fmt = band_fmt
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACE_XS)
        self._readout = _readout_label()
        layout.addWidget(self._readout)
        self._canvas = _Canvas()
        self._canvas.setBackground(PALETTE.surface)
        self._canvas.ci.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._canvas, 1)
        self._plot = self._canvas.addPlot(axisItems={
            "bottom": _ValueAxis("bottom", x_axis), "right": _ValueAxis("right", y_axis)})
        _view_only(self._plot)
        self._plot.vb.setDefaultPadding(0.02)
        self._plot.hideAxis("left")
        self._plot.showAxis("right")
        self._plot.getAxis("right").setWidth(64)
        self._plot.showGrid(x=False, y=True, alpha=0.9)
        self._log_x = log_x
        if log_x:
            self._plot.setLogMode(x=True, y=False)
        self._x_name, self._x_fmt = x_name, x_fmt
        self._items: list[pg.GraphicsObject] = []
        self._curves: Sequence[Curve] = ()
        self._band: tuple[np.ndarray, np.ndarray, np.ndarray, str] | None = None
        self._band_fmt = "{:,.4f}"
        self._vline = pg.InfiniteLine(angle=90, pen=_crosshair_pen(), movable=False)
        self._vline.setVisible(False)
        self._plot.addItem(self._vline, ignoreBounds=True)
        self._dots = pg.ScatterPlotItem(size=8, pen=pg.mkPen(PALETTE.surface, width=2))
        self._plot.addItem(self._dots, ignoreBounds=True)
        self._canvas.scene().sigMouseMoved.connect(self._on_mouse_moved)
        self._canvas.left.connect(self._on_leave)

    def _xv(self, x):
        """Data x -> view x (log10 in log mode)."""
        return np.log10(x) if self._log_x else x

    def set_axes(self, x_axis: str, y_axis: str, x_name: str, x_fmt: str) -> None:
        """Change what the axes and the readout's x mean, for a chart whose
        units follow the data (the Regression page's scatter: a % change or
        a yield's points). Takes effect at the next ``set_curves``."""
        self._plot.getAxis("bottom")._kind = x_axis
        self._plot.getAxis("right")._kind = y_axis
        self._x_name, self._x_fmt = x_name, x_fmt

    def set_curves(self, curves: Sequence[Curve], *, vlines: Sequence[tuple[str, float]] = (),
                   zero_line: bool = False, points: Sequence[tuple[float, str]] = (),
                   band: tuple[np.ndarray, np.ndarray, np.ndarray, str] | None = None,
                   band_fmt: str = "{:,.4f}", band_color: str = PALETTE.series) -> None:
        for item in self._items:
            self._plot.removeItem(item)
        self._items = []
        self._curves, self._band, self._band_fmt = curves, band, band_fmt
        if zero_line:
            self._add(pg.InfiniteLine(pos=0.0, angle=0, pen=pg.mkPen(PALETTE.border_strong)), True)
        if band is not None:
            bx, lo, hi, _name = band
            # PlotCurveItem (unlike PlotDataItem) ignores the plot's log mode,
            # so the band's x goes in already transformed.
            lo_item = pg.PlotCurveItem(self._xv(bx), lo, pen=pg.mkPen(None))
            hi_item = pg.PlotCurveItem(self._xv(bx), hi, pen=pg.mkPen(None))
            self._add(lo_item)
            self._add(hi_item)
            self._add(pg.FillBetweenItem(lo_item, hi_item, brush=_color(band_color, 0.18)))
        for curve in curves:
            if curve.fill == "zero":
                self._add(pg.PlotDataItem(curve.x, curve.y, pen=pg.mkPen(None), fillLevel=0.0,
                                          brush=_color(curve.color, 0.14)))
            elif curve.fill == "signed":
                for part, ink in ((np.maximum(curve.y, 0.0), PALETTE.good),
                                  (np.minimum(curve.y, 0.0), PALETTE.critical)):
                    self._add(pg.PlotDataItem(curve.x, part, pen=pg.mkPen(None), fillLevel=0.0,
                                              brush=_color(ink, 0.13)))
            if curve.line:
                self._add(pg.PlotDataItem(curve.x, curve.y, pen=pg.mkPen(
                    curve.color, width=curve.width,
                    style=Qt.DashLine if curve.dashed else Qt.SolidLine)))
            if curve.marker:
                hollow = list(curve.hollow) or [False] * len(curve.x)
                self._add(pg.ScatterPlotItem(
                    self._xv(np.asarray(curve.x, dtype=float)), curve.y,
                    symbol=curve.marker, size=9,
                    brush=[pg.mkBrush(PALETTE.surface if h else curve.color) for h in hollow],
                    pen=[pg.mkPen(curve.color if h else PALETTE.surface, width=1.5)
                         for h in hollow]))
        for name, x in vlines:
            self._add(pg.InfiniteLine(
                pos=self._xv(x), angle=90, movable=False,
                pen=pg.mkPen(_color(PALETTE.text_secondary, 0.55), width=1, style=Qt.DotLine),
                label=name, labelOpts={"position": 0.9, "color": PALETTE.text_secondary,
                                       "fill": _color(PALETTE.surface, 0.85),
                                       "anchors": [(0.5, 1), (0.5, 1)]}), True)
        if points:
            xs = np.array([x for x, _ in points], dtype=float)
            dots = pg.ScatterPlotItem(self._xv(xs), np.zeros_like(xs), size=9,
                                      brush=pg.mkBrush(PALETTE.text),
                                      pen=pg.mkPen(PALETTE.surface, width=2))
            self._add(dots, True)
            for x, text in points:
                tag = pg.TextItem(text, color=PALETTE.text_secondary, anchor=(0.5, -0.4))
                tag.setPos(self._xv(x), 0.0)
                self._add(tag, True)
        first = curves[0].x if curves else (band[0] if band is not None else np.array([0, 1]))
        self._plot.setXRange(self._xv(first[0]), self._xv(first[-1]), padding=0.01)
        self._plot.enableAutoRange(axis="y")
        self._show_readout(None)

    def _add(self, item, ignore_bounds: bool = False) -> None:
        self._plot.addItem(item, ignoreBounds=ignore_bounds)
        self._items.append(item)

    def _grid(self) -> np.ndarray:
        if self._curves:
            return self._curves[0].x
        return self._band[0] if self._band is not None else np.empty(0)

    def _on_mouse_moved(self, pos: QPointF) -> None:
        grid = self._grid()
        if not len(grid) or not self._plot.sceneBoundingRect().contains(pos):
            self._on_leave()
            return
        xv = self._plot.vb.mapSceneToView(pos).x()
        x = 10 ** xv if self._log_x else xv
        i = int(np.clip(np.searchsorted(grid, x), 1, len(grid) - 1))
        i = i if abs(grid[i] - x) < abs(grid[i - 1] - x) else i - 1
        self._vline.setPos(self._xv(grid[i]))
        self._vline.setVisible(True)
        shown = [c for c in self._curves if c.readout]
        ys = [float(np.interp(grid[i], c.x, c.y)) for c in shown]
        self._dots.setData([self._xv(grid[i])] * len(ys), ys,
                           brush=[pg.mkBrush(c.color) for c in shown])
        self._show_readout(i)

    def _on_leave(self) -> None:
        self._vline.setVisible(False)
        self._dots.setData([], [])
        if len(self._grid()):
            self._show_readout(None)

    def _show_readout(self, i: int | None) -> None:
        strong = f"color:{PALETTE.text}"
        sep = "&nbsp;&nbsp;·&nbsp;&nbsp;"
        grid = self._grid()
        if i is None:
            parts = ["hover for values"]
            parts += [f"{_curve_swatch(c)} {c.name}" for c in self._curves]
            self._readout.setText(sep.join(parts))
            return
        x = grid[i]
        parts = [f"{self._x_name} <b style='{strong}'>{self._x_fmt.format(x)}</b>"]
        for curve in (c for c in self._curves if c.readout):
            y = float(np.interp(x, curve.x, curve.y))
            parts.append(f"{_curve_swatch(curve)} {curve.name} "
                         f"<b style='{strong}'>{curve.fmt.format(y)}</b>")
        if self._band is not None:
            bx, lo, hi, name = self._band
            fmt = self._band_fmt
            parts.append(f"{name} <b style='{strong}'>{fmt.format(float(np.interp(x, bx, lo)))}"
                         f" – {fmt.format(float(np.interp(x, bx, hi)))}</b>")
        self._readout.setText(sep.join(parts))

    def clear(self) -> None:
        for item in self._items:
            self._plot.removeItem(item)
        self._items, self._curves, self._band = [], (), None
        self._readout.setText("")


def _curve_swatch(curve: Curve) -> str:
    if not curve.line:   # points only: show the marker, not a line
        glyph = "◆" if curve.marker == "d" else "●"
    else:
        glyph = "╍" if curve.dashed else "━"
    return f"<span style='color:{curve.color}'>{glyph}</span>"


# -------------------------------------------------------------- smile grid

class SmileGrid(QWidget):
    """Small multiples, one smile per expiry (implied vol vs log-moneyness).

    Per panel: the bid–ask IV range (muted bars), mid IVs (dots), the true
    smile when known (dashed) and the fitted SVI smile (series line). Each
    panel owns its y-scale: short expiries sit far higher, and a shared scale
    would flatten them. Takes ``models.vol_surface.SmileCurves``.
    """

    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACE_XS)
        self._readout = _readout_label()
        layout.addWidget(self._readout)
        self._canvas = _Canvas()
        self._canvas.setBackground(PALETTE.surface)
        self._canvas.ci.setContentsMargins(0, 0, 0, 0)
        self._canvas.ci.setSpacing(10)
        layout.addWidget(self._canvas, 1)
        self._panels: list[tuple[pg.PlotItem, pg.InfiniteLine, object]] = []
        self._has_truth = False   # whether any panel draws a true smile
        self._canvas.scene().sigMouseMoved.connect(self._on_mouse_moved)
        self._canvas.left.connect(self._on_leave)

    def set_smiles(self, curves: Sequence, max_panels: int = 6) -> None:
        self._canvas.ci.clear()
        self._panels = []
        shown = list(curves)[:max_panels]
        self._has_truth = any(curve.true_iv is not None for curve in shown)
        cols = min(3, len(shown)) or 1
        muted_pen = pg.mkPen(_color(PALETTE.muted, 0.9), width=1.6)
        for i, curve in enumerate(shown):
            plot = self._canvas.addPlot(row=i // cols, col=i % cols,
                                        axisItems={"left": _ValueAxis("left", "percent")})
            _view_only(plot)
            plot.vb.setDefaultPadding(0.06)
            plot.getAxis("left").setWidth(42)
            plot.showGrid(x=False, y=True, alpha=0.9)
            plot.setTitle(_days(curve.dte), color=PALETTE.text_secondary, size="9pt",
                          justify="left")
            plot.addItem(pg.InfiniteLine(pos=0.0, angle=90, pen=pg.mkPen(PALETTE.border_strong)),
                         ignoreBounds=True)
            low = np.where(np.isnan(curve.quote_iv_bid), curve.quote_iv, curve.quote_iv_bid)
            high = np.where(np.isnan(curve.quote_iv_ask), curve.quote_iv, curve.quote_iv_ask)
            bars_x = np.repeat(curve.quote_k, 2)
            bars_y = np.column_stack([low, high]).ravel()
            plot.addItem(pg.PlotCurveItem(bars_x, bars_y, connect="pairs", pen=muted_pen))
            if curve.true_iv is not None:
                plot.addItem(pg.PlotDataItem(curve.k_grid, curve.true_iv, pen=pg.mkPen(
                    PALETTE.text_secondary, width=1.2, style=Qt.DashLine)))
            if curve.fitted_iv is not None:
                plot.addItem(pg.PlotDataItem(curve.k_grid, curve.fitted_iv,
                                             pen=pg.mkPen(PALETTE.series, width=2.0)))
            plot.addItem(pg.ScatterPlotItem(curve.quote_k, curve.quote_iv, size=5,
                                            brush=pg.mkBrush(PALETTE.text), pen=pg.mkPen(None)))
            vline = pg.InfiniteLine(angle=90, pen=_crosshair_pen(), movable=False)
            vline.setVisible(False)
            plot.addItem(vline, ignoreBounds=True)
            self._panels.append((plot, vline, curve))
        self._show_readout(None, 0)

    def _on_mouse_moved(self, pos: QPointF) -> None:
        hit = next(((p, v, c) for p, v, c in self._panels if p.sceneBoundingRect().contains(pos)),
                   None)
        if hit is None:
            self._on_leave()
            return
        plot, vline, curve = hit
        k = plot.vb.mapSceneToView(pos).x()
        i = int(np.clip(np.searchsorted(curve.k_grid, k), 0, len(curve.k_grid) - 1))
        for _p, other, _c in self._panels:
            other.setVisible(other is vline)
        vline.setPos(curve.k_grid[i])
        self._show_readout(curve, i)

    def _on_leave(self) -> None:
        for _p, vline, _c in self._panels:
            vline.setVisible(False)
        self._show_readout(None, 0)

    def _show_readout(self, curve, i: int) -> None:
        strong = f"color:{PALETTE.text}"
        sep = "&nbsp;&nbsp;·&nbsp;&nbsp;"
        legend = [f"<span style='color:{PALETTE.muted}'>┃</span> bid–ask IV",
                  f"<span style='color:{PALETTE.text}'>●</span> mid IV",
                  *([f"<span style='color:{PALETTE.text_secondary}'>╍</span> true"]
                    if self._has_truth else []),
                  f"<span style='color:{PALETTE.series}'>━</span> SVI fit"]
        if curve is None:
            self._readout.setText(sep.join(["hover a smile"] + legend))
            return
        k = curve.k_grid[i]
        parts = [f"<b style='{strong}'>{_days(curve.dte)}</b>",
                 f"k <b style='{strong}'>{k:+.3f}</b>"]
        if curve.fitted_iv is not None:
            parts.append(f"<span style='color:{PALETTE.series}'>━</span> SVI "
                         f"<b style='{strong}'>{curve.fitted_iv[i]:.2%}</b>")
        if curve.true_iv is not None:
            parts.append(f"<span style='color:{PALETTE.text_secondary}'>╍</span> true "
                         f"<b style='{strong}'>{curve.true_iv[i]:.2%}</b>")
        j = int(np.argmin(np.abs(curve.quote_k - k)))
        parts.append(f"nearest quote k {curve.quote_k[j]:+.3f}: mid "
                     f"<b style='{strong}'>{curve.quote_iv[j]:.2%}</b>")
        self._readout.setText(sep.join(parts))

    def clear(self) -> None:
        self._canvas.ci.clear()
        self._panels = []
        self._readout.setText("")


# ----------------------------------------------------------------- heatmap

class Heatmap(QWidget):
    """Values over (numeric x, ordered row categories), colored along the
    validated sequential ramp, with a color bar and a hover readout."""

    def __init__(self, x_name: str = "x", x_fmt: str = "{:+.2f}",
                 value_fmt: str = "{:.2%}", value_axis: str = "percent",
                 value_name: str = "IV") -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACE_XS)
        self._readout = _readout_label()
        layout.addWidget(self._readout)
        self._canvas = _Canvas()
        self._canvas.setBackground(PALETTE.surface)
        self._canvas.ci.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._canvas, 1)
        self._x_name, self._x_fmt, self._value_fmt = x_name, x_fmt, value_fmt
        self._value_name = value_name
        self._plot = self._canvas.addPlot(row=0, col=0)
        _view_only(self._plot)
        self._bar = self._canvas.addPlot(row=0, col=1,
                                         axisItems={"right": _ValueAxis("right", value_axis)})
        _view_only(self._bar)
        self._bar.hideAxis("left")
        self._bar.hideAxis("bottom")
        self._bar.showAxis("right")
        self._bar.setFixedWidth(64)
        self._canvas.ci.layout.setColumnStretchFactor(0, 1)
        colors = [QColor(c) for c in PALETTE.sequential]
        self._cmap = pg.ColorMap(np.linspace(0.0, 1.0, len(colors)), colors)
        self._image = pg.ImageItem()
        self._image.setLookupTable(self._cmap.getLookupTable(nPts=256))
        self._plot.addItem(self._image)
        self._bar_image = pg.ImageItem()
        self._bar_image.setLookupTable(self._cmap.getLookupTable(nPts=256))
        self._bar.addItem(self._bar_image)
        self._zero = pg.InfiniteLine(pos=0.0, angle=90, pen=pg.mkPen(PALETTE.surface, width=1.5))
        self._plot.addItem(self._zero, ignoreBounds=True)
        self._cell = pg.PlotCurveItem(pen=pg.mkPen(PALETTE.text, width=1.5))
        self._plot.addItem(self._cell, ignoreBounds=True)
        self._x = np.empty(0)
        self._rows: Sequence[str] = ()
        self._values = np.empty((0, 0))
        self._canvas.scene().sigMouseMoved.connect(self._on_mouse_moved)
        self._canvas.left.connect(self._on_leave)

    def set_grid(self, x: np.ndarray, rows: Sequence[str], values: np.ndarray) -> None:
        """``values[r, j]`` is the value of row ``r`` at ``x[j]``."""
        self._x, self._rows, self._values = np.asarray(x, dtype=float), list(rows), values
        low, high = float(np.nanmin(values)), float(np.nanmax(values))
        if high <= low:
            high = low + 1e-9
        dx = (self._x[-1] - self._x[0]) / max(len(self._x) - 1, 1)
        # ImageItem indexes image[x, y]; rows are equal-height categories.
        self._image.setImage(values.T, levels=(low, high))
        self._image.setRect(QRectF(self._x[0] - dx / 2, -0.5, self._x[-1] - self._x[0] + dx,
                                   len(self._rows)))
        self._plot.getAxis("left").setTicks([[(i, r) for i, r in enumerate(self._rows)]])
        self._plot.setXRange(self._x[0] - dx / 2, self._x[-1] + dx / 2, padding=0)
        self._plot.setYRange(-0.5, len(self._rows) - 0.5, padding=0)
        ramp = np.linspace(low, high, 256).reshape(1, -1)
        self._bar_image.setImage(ramp, levels=(low, high))
        self._bar_image.setRect(QRectF(0, low, 1, high - low))
        self._bar.setXRange(0, 1, padding=0)
        self._bar.setYRange(low, high, padding=0)
        self._show_readout(None)

    def _on_mouse_moved(self, pos: QPointF) -> None:
        if not len(self._x) or not self._plot.sceneBoundingRect().contains(pos):
            self._on_leave()
            return
        point = self._plot.vb.mapSceneToView(pos)
        r = int(np.clip(round(point.y()), 0, len(self._rows) - 1))
        j = int(np.argmin(np.abs(self._x - point.x())))
        dx = (self._x[-1] - self._x[0]) / max(len(self._x) - 1, 1)
        x0, x1, y0, y1 = self._x[j] - dx / 2, self._x[j] + dx / 2, r - 0.5, r + 0.5
        self._cell.setData([x0, x1, x1, x0, x0], [y0, y0, y1, y1, y0])
        self._cell.setVisible(True)
        self._show_readout((r, j))

    def _on_leave(self) -> None:
        self._cell.setVisible(False)
        if len(self._x):
            self._show_readout(None)

    def _show_readout(self, at: tuple[int, int] | None) -> None:
        strong = f"color:{PALETTE.text}"
        sep = "&nbsp;&nbsp;·&nbsp;&nbsp;"
        if at is None:
            low, high = float(np.nanmin(self._values)), float(np.nanmax(self._values))
            self._readout.setText(
                f"hover a cell{sep}range <b style='{strong}'>{self._value_fmt.format(low)}</b> – "
                f"<b style='{strong}'>{self._value_fmt.format(high)}</b>")
            return
        r, j = at
        self._readout.setText(
            f"<b style='{strong}'>{self._rows[r]}</b>{sep}{self._x_name} "
            f"<b style='{strong}'>{self._x_fmt.format(self._x[j])}</b>{sep}"
            f"{self._value_name} <b style='{strong}'>{self._value_fmt.format(self._values[r, j])}</b>")


# ------------------------------------------------------------ quantile bands

@dataclass(frozen=True)
class BandRow:
    """One row of ``QuantileBands``: quantiles at 5, 25, 50, 75 and 95%."""

    name: str
    quantiles: tuple[float, float, float, float, float]
    color: str = PALETTE.series


class QuantileBands(QWidget):
    """Rows of quantile bands on one value axis, first row on top: a thin
    line from the 5% to the 95% quantile, a thick bar over the middle half,
    a tick at the median, and a line at zero. The desk's voices side by side
    (D3). Hover a row to read its five values."""

    _ROW_PX = 40

    def __init__(self, x_axis: str = "money", value_text=lambda q: f"{q:,.0f}") -> None:
        """``value_text`` writes a value for the readout."""
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACE_XS)
        self._readout = _readout_label()
        self._readout.setTextFormat(Qt.RichText)     # the resting line has no tags to detect
        layout.addWidget(self._readout)
        self._canvas = _Canvas()
        self._canvas.setBackground(PALETTE.surface)
        self._canvas.ci.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._canvas, 1)
        self._plot = self._canvas.addPlot(axisItems={"bottom": _ValueAxis("bottom", x_axis)})
        _view_only(self._plot)
        self._plot.vb.setDefaultPadding(0.04)
        self._plot.invertY(True)
        self._plot.getAxis("left").setWidth(84)
        self._text = value_text
        self._rows: Sequence[BandRow] = ()
        self._items: list[pg.GraphicsObject] = []
        self._hover = pg.LinearRegionItem(orientation="horizontal", movable=False,
                                          brush=_color(PALETTE.text_secondary, 0.08),
                                          pen=pg.mkPen(None))
        self._hover.setVisible(False)
        self._plot.addItem(self._hover, ignoreBounds=True)
        self._canvas.scene().sigMouseMoved.connect(self._on_mouse_moved)
        self._canvas.left.connect(self._on_leave)

    def set_rows(self, rows: Sequence[BandRow]) -> None:
        for item in self._items:
            self._plot.removeItem(item)
        self._items, self._rows = [], list(rows)
        self.setMinimumHeight(64 + self._ROW_PX * max(len(self._rows), 1))
        if not self._rows:
            self._readout.setText("")
            return
        self._add(pg.InfiniteLine(pos=0.0, angle=90, pen=pg.mkPen(PALETTE.border_strong)), True)
        for y, row in enumerate(self._rows):
            q05, q25, q50, q75, q95 = row.quantiles
            self._add(pg.PlotCurveItem([q05, q95], [y, y],
                                       pen=pg.mkPen(_color(row.color, 0.75), width=2)))
            self._add(pg.BarGraphItem(x0=[q25], width=[q75 - q25], y=[y], height=0.42,
                                      brush=_color(row.color, 0.55), pen=pg.mkPen(row.color)))
            self._add(pg.ScatterPlotItem([q50], [y], symbol="|", size=22,
                                         pen=pg.mkPen(PALETTE.text, width=2.5)))
        self._plot.getAxis("left").setTicks([[(i, r.name) for i, r in enumerate(self._rows)]])
        low = min(min(r.quantiles[0], 0.0) for r in self._rows)
        high = max(max(r.quantiles[-1], 0.0) for r in self._rows)
        self._plot.setXRange(low, high, padding=0.06)
        self._plot.setYRange(-0.6, len(self._rows) - 0.4, padding=0)
        self._show_readout(None)

    def _add(self, item, ignore_bounds: bool = False) -> None:
        self._plot.addItem(item, ignoreBounds=ignore_bounds)
        self._items.append(item)

    def _on_mouse_moved(self, pos: QPointF) -> None:
        if not self._rows or not self._plot.sceneBoundingRect().contains(pos):
            self._on_leave()
            return
        y = self._plot.vb.mapSceneToView(pos).y()
        i = int(np.clip(round(y), 0, len(self._rows) - 1))
        self._hover.setRegion((i - 0.5, i + 0.5))
        self._hover.setVisible(True)
        self._show_readout(i)

    def _on_leave(self) -> None:
        self._hover.setVisible(False)
        if self._rows:
            self._show_readout(None)

    def _show_readout(self, i: int | None) -> None:
        strong = f"color:{PALETTE.text}"
        sep = "&nbsp;&nbsp;·&nbsp;&nbsp;"
        if i is None:
            self._readout.setText(sep.join(["hover a row", "thin: 90% of outcomes",
                                            "thick: the middle half", "tick: the median"]))
            return
        row = self._rows[i]
        parts = [f"<span style='color:{row.color}'>━</span> <b style='{strong}'>{row.name}</b>"]
        for name, q in zip(("5%", "25%", "median", "75%", "95%"), row.quantiles):
            parts.append(f"{name} <b style='{strong}'>{self._text(q)}</b>")
        self._readout.setText(sep.join(parts))

    def clear(self) -> None:
        self.set_rows([])


# --------------------------------------------------------------------------
# Treemap (HMAP, D143)
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class TreemapTile:
    """One tile: its group, its area value, the text it shows, its colors
    (``fill`` "" draws the "no value" fill) and its hover text."""

    key: str
    group: str
    value: float
    label: str
    detail: str = ""
    fill: str = ""
    ink: str = ""
    tip: str = ""


def _font(px: int, bold: bool = False) -> QFont:
    font = QFont(font_family(FONT_UI))
    font.setPixelSize(px)
    font.setBold(bold)
    return font


class Treemap(QWidget):
    """A two-level squarified treemap (``data/treemap.py``): the groups by
    their totals, then each group's tiles below a strip with its name.

    Painted directly: a treemap has no axes, ticks or zoom for pyqtgraph to
    give. Tiles keep a 2 px surface gap; a tile wide and tall enough shows
    its label, and below it its detail, in its own ink. Hovering a tile
    outlines it and shows its tip; clicking a tile emits ``tile_clicked``
    and a group's strip ``group_clicked``."""

    tile_clicked = Signal(str)
    group_clicked = Signal(str)
    HEADER = 18          # px: a group's name strip
    GAP = 1              # px inset on each side: 2 px between fills

    def __init__(self) -> None:
        super().__init__()
        self.setMouseTracking(True)
        self.setMinimumHeight(240)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._tiles: list[TreemapTile] = []
        self._rects: list[tuple[QRectF, TreemapTile]] = []
        self._headers: list[tuple[QRectF, str]] = []
        self._hover: str | None = None
        self._empty = ""
        self._label_font, self._detail_font = _font(12, True), _font(11)
        self._header_font = _font(11, True)

    # ---------------------------------------------------------------- data
    def set_tiles(self, tiles: Sequence[TreemapTile], empty: str = "") -> None:
        """Lay out ``tiles`` (groups in the order they first appear)."""
        self._tiles = [t for t in tiles if t.value > 0]
        self._empty = empty
        self._hover = None
        self._relayout()
        self.update()

    @property
    def tiles(self) -> list[TreemapTile]:
        return list(self._tiles)

    def tile_rect(self, key: str) -> QRectF | None:
        return next((r for r, t in self._rects if t.key == key), None)

    def header_rect(self, group: str) -> QRectF | None:
        return next((r for r, g in self._headers if g == group), None)

    # -------------------------------------------------------------- layout
    def _relayout(self) -> None:
        groups: dict[str, dict[str, float]] = {}
        by_key = {}
        for t in self._tiles:
            groups.setdefault(t.group, {})[t.key] = t.value
            by_key[t.key] = t
        width, height = max(self.width(), 1), max(self.height(), 1)
        layout = two_level(groups, Rect(0.0, 0.0, float(width), float(height)), self.HEADER)
        self._rects, self._headers = [], []
        for group, placed in layout.items():
            if placed.header is not None:
                h = placed.header
                self._headers.append((QRectF(h.x, h.y, h.w, h.h), group))
            for key, r in placed.items.items():
                inner = r.inset(self.GAP)
                self._rects.append((QRectF(inner.x, inner.y, inner.w, inner.h), by_key[key]))

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt override)
        super().resizeEvent(event)
        self._relayout()

    # ------------------------------------------------------------- drawing
    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt override)
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(PALETTE.surface))
        if not self._rects:
            painter.setPen(QColor(PALETTE.muted))
            painter.setFont(self._detail_font)
            painter.drawText(self.rect(), int(Qt.AlignCenter), self._empty)
            return
        label_metrics = QFontMetrics(self._label_font)
        detail_metrics = QFontMetrics(self._detail_font)
        for rect, tile in self._rects:
            painter.fillRect(rect, QColor(tile.fill or PALETTE.raised))
            ink = QColor(tile.ink or PALETTE.muted)
            line = label_metrics.height()
            if rect.width() >= label_metrics.horizontalAdvance(tile.label) + 6 and \
                    rect.height() >= line + 4:
                two = (tile.detail and rect.height() >= line + detail_metrics.height() + 6
                       and rect.width() >= detail_metrics.horizontalAdvance(tile.detail) + 6)
                block = line + (detail_metrics.height() if two else 0)
                top = rect.top() + (rect.height() - block) / 2
                painter.setPen(ink)
                painter.setFont(self._label_font)
                painter.drawText(QRectF(rect.left(), top, rect.width(), line),
                                 int(Qt.AlignHCenter | Qt.AlignVCenter), tile.label)
                if two:
                    painter.setFont(self._detail_font)
                    painter.drawText(QRectF(rect.left(), top + line, rect.width(),
                                            detail_metrics.height()),
                                     int(Qt.AlignHCenter | Qt.AlignVCenter), tile.detail)
            if tile.key == self._hover:
                painter.setPen(QPen(QColor(PALETTE.text), 2))
                painter.drawRect(rect.adjusted(1, 1, -1, -1))
        header_metrics = QFontMetrics(self._header_font)
        painter.setFont(self._header_font)
        painter.setPen(QColor(PALETTE.text_secondary))
        for rect, group in self._headers:
            text = header_metrics.elidedText(group.upper(), Qt.ElideRight,
                                             max(int(rect.width()) - 8, 0))
            painter.drawText(rect.adjusted(4, 0, -4, 0), int(Qt.AlignLeft | Qt.AlignVCenter), text)

    # --------------------------------------------------------- interaction
    def _tile_at(self, pos) -> TreemapTile | None:
        return next((t for r, t in self._rects if r.contains(pos)), None)

    def _group_at(self, pos) -> str | None:
        return next((g for r, g in self._headers if r.contains(pos)), None)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 (Qt override)
        pos = event.position()
        tile = self._tile_at(pos)
        key = tile.key if tile is not None else None
        if key != self._hover:
            self._hover = key
            self.update()
        group = self._group_at(pos)
        tip = tile.tip if tile is not None else (f"{group}: click to zoom in or out"
                                                 if group else "")
        if tip:
            QToolTip.showText(event.globalPosition().toPoint(), tip, self)
        else:
            QToolTip.hideText()

    def leaveEvent(self, _event) -> None:  # noqa: N802 (Qt override)
        if self._hover is not None:
            self._hover = None
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 (Qt override)
        if event.button() != Qt.LeftButton:
            return
        pos = event.position()
        tile = self._tile_at(pos)
        if tile is not None:
            self.tile_clicked.emit(tile.key)
            return
        group = self._group_at(pos)
        if group is not None:
            self.group_clicked.emit(group)


class DivergingLegend(QWidget):
    """The diverging scale's bins as swatches with their labels below, and
    an optional "no value" swatch after them (HMAP, D143)."""

    SWATCH = 14

    def __init__(self, labels: Sequence[str], none_label: str = "") -> None:
        super().__init__()
        if len(labels) != len(PALETTE.diverging):
            raise ValueError("a label per diverging step")
        self._labels = list(labels)
        self._none = none_label
        self._font = _font(11)
        self.setFixedHeight(self.SWATCH + QFontMetrics(self._font).height() + 6)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt override)
        painter = QPainter(self)
        painter.setFont(self._font)
        steps = [(c, label) for c, label in zip(PALETTE.diverging, self._labels, strict=True)]
        if self._none:
            steps.append((PALETTE.raised, self._none))
        width = self.width() / len(steps)
        for i, (color, text) in enumerate(steps):
            x = i * width
            gap = 3 if self._none and i == len(steps) - 1 else 1
            painter.fillRect(QRectF(x + gap, 0, width - 2 * gap, self.SWATCH), QColor(color))
            painter.setPen(QColor(PALETTE.text_secondary))
            painter.drawText(QRectF(x, self.SWATCH + 3, width, self.height() - self.SWATCH - 3),
                             int(Qt.AlignHCenter | Qt.AlignTop), text)
