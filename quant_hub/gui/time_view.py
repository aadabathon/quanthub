"""The mouse on a chart over time, and the dates under it (D204).

Three parts, shared by ``candles.py``'s ``CandleChart`` and ``charts.py``'s
``StackedTimeSeries``. None of them knows what a chart draws:

- ``TimeBox`` turns the wheel, a drag and a double click into signals;
- ``PeriodAxis`` puts dates under a chart. ``DateAxis`` is the one for charts
  whose x is seconds. Its ticks are found once per stretch of dates and then
  looked up, where pyqtgraph's own axis works them out on every step: 32 ms a
  step at 20 years, more than eight lines cost;
- ``TimeWindow`` holds what one chart, or several of the same dates, show: the
  stretch in view and the date pointed at. A chart asks it to move, and it
  tells every chart it holds.
"""

from __future__ import annotations

from typing import Protocol

import numpy as np
import pandas as pd
import pyqtgraph as pg
from PySide6.QtCore import QObject, Qt, QTimer, Signal

ZOOM_STEP = 0.8           # one notch of the wheel shows 80% of what's in view
_DATE_PX = 72             # at least this between two dates
_DAY_S = 86_400
_REST_MS = 150            # this long after the last step, the lines get their width back


class TimeBox(pg.ViewBox):
    """A view the mouse moves in time only: the wheel zooms about the
    pointer, a drag (or a sideways wheel) pans, and a double click resets.
    It moves nothing itself: its chart does, for every pane at once.

    With ``ctrl``, for a chart on a page that scrolls, the wheel zooms only
    with Ctrl held, and is otherwise left to the page. There ``movable`` says
    whether a drag has anywhere to go: it doesn't until the chart is zoomed."""

    zoomed = Signal(float, float)     # the factor, and the x under the pointer
    panned = Signal(float)            # in the x axis's own unit
    reset = Signal()

    def __init__(self, ctrl: bool = False) -> None:
        super().__init__(enableMenu=False)
        self._ctrl = ctrl
        self.movable = not ctrl

    def _across(self, px: float) -> float:
        (left, right), _y = self.viewRange()
        return px * (right - left) / max(self.width(), 1.0)

    def wheelEvent(self, event, axis=None) -> None:  # noqa: N802 (Qt override)
        sideways = event.orientation() == Qt.Horizontal
        held = bool(event.modifiers() & Qt.ControlModifier)
        if not self.movable if sideways else self._ctrl and not held:
            event.ignore()            # the page's
            return
        event.accept()                # at the closest zoom too: the page stays put
        if sideways:
            self.panned.emit(-self._across(event.delta() / 2.0))
            return
        self.zoomed.emit(ZOOM_STEP ** (event.delta() / 120.0),
                         self.mapSceneToView(event.scenePos()).x())

    def mouseDragEvent(self, event, axis=None) -> None:  # noqa: N802 (pyqtgraph API)
        if event.button() != Qt.LeftButton or not self.movable:
            event.ignore()
            return
        event.accept()
        self.panned.emit(-self._across(event.scenePos().x() - event.lastScenePos().x()))

    def mouseClickEvent(self, event) -> None:  # noqa: N802 (pyqtgraph API)
        if event.button() == Qt.LeftButton and event.double():
            event.accept()
            self.reset.emit()


class PeriodAxis(pg.AxisItem):
    """Dates under a chart. A tick marks the first day of a day, week, month,
    quarter, year or five years: the finest at least ``_DATE_PX`` apart.
    January reads as its year, and so does the first label in view, whose
    year nothing else would say.

    A subclass says how far apart each step is in its own x (``_APART``),
    and which day an x is (``_day``)."""

    _PERIODS = ("D", "W-SUN", "M", "Q", "Y", None)
    _APART: tuple[float, ...] = ()

    def __init__(self) -> None:
        super().__init__("bottom")
        self._starts: list[np.ndarray] = []

    def _day(self, x: float) -> pd.Timestamp:
        raise NotImplementedError

    def _find(self, days: pd.DatetimeIndex, at: np.ndarray) -> None:
        """Where each period begins, among ``days`` at ``at``."""
        self._starts = []
        for period in self._PERIODS:
            key = (np.asarray(days.year) // 5 if period is None
                   else days.to_period(period).asi8)
            starts = np.flatnonzero(np.r_[True, key[1:] != key[:-1]]) if len(days) else key
            # The first day rarely begins its month or year.
            self._starts.append(at[starts if period in ("D", "W-SUN") else starts[1:]])

    def _step(self, across: float, size: float) -> int:
        px = size / max(across, 1e-9)
        return next((i for i, apart in enumerate(self._APART) if apart * px >= _DATE_PX),
                    len(self._APART) - 1)

    def tickValues(self, minVal, maxVal, size):  # noqa: N802, N803 (pyqtgraph API)
        if not self._starts:
            return []
        i = self._step(maxVal - minVal, size)
        low, high = np.searchsorted(self._starts[i], (minVal, np.nextafter(maxVal, np.inf)))
        return [(self._APART[i], self._starts[i][low:high].astype(float).tolist())]

    def tickStrings(self, values, scale, spacing):  # noqa: N802 (pyqtgraph API)
        out = []
        for k, value in enumerate(values):
            day = self._day(value)
            if spacing <= self._APART[1]:                    # days or weeks
                out.append(f"{day:%b %d, %Y}" if k == 0 else f"{day:%b %d}")
            elif day.month == 1 or spacing >= self._APART[4]:
                out.append(f"{day:%Y}")
            else:
                out.append(f"{day:%b %Y}" if k == 0 else f"{day:%b}")
        return out


class DateAxis(PeriodAxis):
    """Dates under a chart whose x is seconds, on the calendar. It finds the
    ticks of whole years at a time, and more only when the view leaves them."""

    _APART = tuple(days * _DAY_S for days in (1, 7, 30.4, 91.3, 365.25, 1826.25))

    def __init__(self) -> None:
        super().__init__()
        self._covered = (np.inf, -np.inf)

    def _day(self, x: float) -> pd.Timestamp:
        return pd.Timestamp(x, unit="s")

    def tickValues(self, minVal, maxVal, size):  # noqa: N802, N803 (pyqtgraph API)
        low, high = self._covered
        if minVal < low or maxVal > high:
            low, high = min(low, minVal), max(high, maxVal)
            # From a year before, whose first day begins nothing, to the last one's end.
            days = pd.date_range(f"{self._day(low).year - 1}-12-31",
                                 f"{self._day(high).year}-12-31")
            at = days.values.astype("datetime64[s]").astype(np.int64)
            self._find(days, at)
            self._covered = (float(at[1]), float(at[-1]))
        return super().tickValues(minVal, maxVal, size)

    def wheelEvent(self, event) -> None:  # noqa: N802 (Qt override)
        pass_wheel(self, event)


def pass_wheel(axis: pg.AxisItem, event) -> None:
    """The wheel over an axis goes to its chart, which may leave it to the
    page. pyqtgraph's own handler then keeps it, and the page stops there."""
    box = axis.linkedView()
    if box is None or box.sceneBoundingRect().contains(event.scenePos()):
        event.ignore()                # over the plot itself, whose box is next
    else:
        box.wheelEvent(event)


class TimeChart(Protocol):
    """What a ``TimeWindow`` needs of a chart."""

    def time_span(self) -> tuple[float, float] | None:
        """The whole of it: the edges it shows unzoomed; None when empty."""

    def closest(self) -> float:
        """The narrowest it zooms to."""

    def show_window(self) -> None:
        """Draw the window's ``edges``, or all of it when they're None."""

    def show_pointer(self) -> None:
        """Mark the window's ``at``, or nothing when it's None."""

    def at_rest(self) -> None:
        """The mouse has stopped moving it."""


class TimeWindow(QObject):
    """The stretch of time that one chart shows, or several of the same dates
    together, and the date pointed at on any of them.

    ``edges`` is None until a zoom: then each chart shows all of its own
    dates, which can start a little apart (a rolling line starts a window
    later than its prices). Zoomed, they all show the same stretch, and stay
    within the dates of all of them together. Zooming out past that, or a
    double click, is None again.

    ``owner`` is the chart it's deleted with, so a step's timer never calls
    a chart that's gone."""

    def __init__(self, owner: QObject) -> None:
        super().__init__(owner)
        self._charts: list[TimeChart] = []
        self.edges: tuple[float, float] | None = None
        self.at: float | None = None
        self._rest = QTimer(self)
        self._rest.setSingleShot(True)
        self._rest.setInterval(_REST_MS)
        self._rest.timeout.connect(self._at_rest)

    def add(self, chart: TimeChart) -> None:
        self._charts.append(chart)

    @property
    def moving(self) -> bool:
        """Whether a step came within the last ``_REST_MS``."""
        return self._rest.isActive()

    def zoom(self, chart: TimeChart, factor: float, about: float) -> None:
        """Scale the width by ``factor``, keeping ``about`` where it is."""
        own = chart.time_span()
        if own is None or self.edges is None and factor >= 1.0:
            return
        left, right = self.edges or own
        closest = min(chart.closest(), right - left)
        width = max((right - left) * factor, closest)
        share = (about - left) / (right - left)
        self._show(about - share * width, about + (1.0 - share) * width)

    def pan(self, by: float) -> None:
        if self.edges is not None:
            self._show(self.edges[0] + by, self.edges[1] + by)

    def reset(self) -> None:
        if self.edges is not None:
            self._move(None)

    def point(self, at: float | None) -> None:
        if at is None and self.at is None:
            return
        self.at = at
        for chart in self._charts:
            chart.show_pointer()

    def new_dates(self) -> None:
        """A chart has other dates now: all of them start whole again."""
        self.edges = None
        for chart in self._charts:
            chart.show_window()

    def _show(self, left: float, right: float) -> None:
        spans = [span for chart in self._charts if (span := chart.time_span()) is not None]
        low, high = min(s[0] for s in spans), max(s[1] for s in spans)
        width = right - left
        if width >= high - low:
            self.reset()
            return
        left = min(max(left, low), high - width)
        self._move((left, left + width))

    def _move(self, edges: tuple[float, float] | None) -> None:
        self.edges = edges
        self._rest.start()
        for chart in self._charts:
            chart.show_window()

    def _at_rest(self) -> None:
        for chart in self._charts:
            chart.at_rest()

