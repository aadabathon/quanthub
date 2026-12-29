"""Drawing on the candles (D205): a level, a trend line and the ruler.

Two parts, over the price pane of ``gui/candles.py``'s ``CandleChart``:

- ``DrawingTools`` is the state and the mouse. It holds the lines, the tool
  that's on, the line selected and the one being dragged. It lives as long as
  the chart, while the panes are built again for each new set of data.
- ``DrawingLayer`` paints that state, and turns pixels into slots and prices.
  The chart makes one for each new price pane.

Where a line goes, and what is kept of one, is ``data/drawings.py``'s. The
page keeps the lines: ``changed`` hands it each one drawn, moved or deleted.

**The mouse.** A tool takes one gesture and turns itself off:

- **Level:** a click.
- **Trend line:** a click at each end, or a drag from one to the other.
- **Ruler:** a drag. The measure stays until the next click, or ``cancel``.

With no tool, a click on a line selects it, and a drag moves it: an end by
its circle, or all of it. Anywhere else the mouse is the chart's. So
``click`` and ``drag`` say whether they took the event.
"""

from __future__ import annotations

import math
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QObject, QPoint, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPolygonF
from PySide6.QtWidgets import QGraphicsItem

from quant_hub.data.alerts import price as price_text
from quant_hub.data.drawings import (
    LEVEL,
    TREND,
    Drawing,
    DrawnLine,
    End,
    Surface,
    measured,
)
from quant_hub.gui.charts import _color, _font
from quant_hub.gui.theme import PALETTE

RULER = "ruler"
TOOLS = (LEVEL, TREND, RULER)
_NEAR, _NEAR_END = 5, 8             # how close the pointer has to be, in pixels
_END = 4                            # an end's circle: its radius
_WIDE = 1.5                         # a line's width at rest; 2 more when selected
_LABEL_PX, _LABEL_TALL = 11, 20     # the ruler's words


@dataclass
class _Held:
    """The line being dragged: as it was, which end (None: all of it), and
    from where."""

    line: DrawnLine
    end: int | None
    x: float                        # the slot it was taken at
    off: float                      # the line's distance below the pointer, in pixels
    now: Drawing | None = None      # where it is, once moved


class DrawingTools(QObject):
    """See module docstring. ``ticker`` and the lines come from ``show``."""

    changed = Signal(object)            # a Drawing: new, moved, or deleted
    tool_changed = Signal(str)          # the tool that's on; "" for none
    state_changed = Signal()            # there is more or less to cancel or delete
    menu_asked = Signal(object, QPoint)     # a DrawnLine right-clicked, and where on screen

    def __init__(self, parent: QObject, now: Callable[[], datetime] = datetime.now) -> None:
        super().__init__(parent)
        self._now = now
        self._layer: DrawingLayer | None = None
        self._surface: Surface | None = None
        self._ticker = ""
        self._log = False
        self._lines: dict[str, DrawnLine] = {}
        self.unplaced = 0                              # lines these candles can't place
        self.tool = ""
        self.selected: str | None = None               # a line's key
        self._start: End | None = None                 # a trend line's first end
        self._held: _Held | None = None
        self._ignored = False                          # the rest of a drag that was cancelled
        self._ruler: tuple[tuple[int, float], tuple[int, float]] | None = None
        self._pointer: QPointF | None = None           # in the pane; None off it

    # -- what's shown ------------------------------------------------------
    def attach(self, layer: DrawingLayer | None) -> None:
        self._layer = layer

    def set_log(self, log: bool) -> None:
        """The axis shown, which a new trend line is straight on."""
        self._log = log

    def show(self, ticker: str, surface: Surface | None, drawings: Sequence[Drawing]) -> None:
        """Draw ``drawings`` on ``surface``. Another ticker drops whatever was
        under way. The same one read again, or on its other basis, keeps the
        tool and a line half drawn, whose first end is a day and a traded
        price. A measure and a drag are in the old candles' terms, so go."""
        if ticker != self._ticker:
            self.cancel()
        elif surface is not self._surface:
            self._ignored = self._ignored or self._held is not None
            self._held = self._ruler = None
        self._ticker, self._surface = ticker, surface
        placed = {} if surface is None else {d.key: surface.place(d) for d in drawings}
        self._lines = {key: line for key, line in placed.items() if line is not None}
        self.unplaced = len(placed) - len(self._lines)
        if self.selected not in self._lines:
            self.selected = None
        self._repaint()
        self.state_changed.emit()

    @property
    def lines(self) -> list[DrawnLine]:
        """The lines as drawn, the one being dragged where it is now."""
        held = self._held.now if self._held else None
        lines = [line for line in self._lines.values() if held is None or line.drawing.key != held.key]
        moved = held and self._surface.place(held)
        rubber = self._rubber()
        return lines + [line for line in (moved, rubber) if line]

    @property
    def levels(self) -> list[float]:
        """Each level's price on the last candle, for its tag on the axis."""
        return [float(line.values[0] * line.factors[-1]) for line in self.lines
                if line.drawing.kind == LEVEL and math.isfinite(line.factors[-1])]

    @property
    def ruler(self) -> tuple[tuple[int, float], tuple[int, float]] | None:
        return self._ruler

    @property
    def measure(self) -> str:
        """What the ruler says; "" with none."""
        return "" if self._ruler is None else measured(*self._ruler)

    @property
    def busy(self) -> bool:
        """Whether ``cancel`` would change anything."""
        return bool(self.tool or self.selected or self._ruler or self._held)

    def _rubber(self) -> DrawnLine | None:
        """The trend line whose first end is down, to the pointer."""
        if self._start is None or self._pointer is None:
            return None
        end = self._end(self._pointer)
        return None if end is None or end.day == self._start.day else \
            self._surface.place(self._trend(end))

    # -- choosing ------------------------------------------------------------
    def set_tool(self, tool: str) -> None:
        """Turn ``tool`` on, or all of them off with ""."""
        if tool and tool not in TOOLS:
            raise ValueError(f"no such tool: {tool}")
        if tool:
            self.selected = None
        self._start = None
        if tool == RULER:
            self._ruler = None
        self._switch(tool)

    def _switch(self, tool: str) -> None:
        if tool != self.tool:
            self.tool = tool
            self.tool_changed.emit(tool)
        self._repaint()
        self.state_changed.emit()

    def cancel(self) -> None:
        """Drop the tool, a line half drawn or half moved, the measure and
        the selection (Esc). A line being dragged goes back."""
        self._ignored = self._ignored or self._held is not None or self._dragging
        self._held = self._start = self._ruler = self.selected = None
        self._switch("")

    def delete(self) -> None:
        """Delete the selected line."""
        line = self._lines.get(self.selected)
        if line is not None and self._held is None:
            self.selected = None
            self.changed.emit(replace(line.drawing, deleted_at=self._now().replace(microsecond=0)))

    # -- the mouse -------------------------------------------------------------
    _dragging = False

    def click(self, event) -> bool:
        """A click on the price pane (a pyqtgraph event); True if it's used."""
        at = self._at(event.scenePos())
        if at is None:
            return False
        if event.button() == Qt.RightButton:
            line = self._line_near(at)
            if line is None or self.tool:
                return False
            self._select(line.drawing.key)
            self.menu_asked.emit(line, event.screenPos().toPoint())
            return True
        if event.button() != Qt.LeftButton:
            return False
        if self.tool == LEVEL:
            self._add_level(at)
        elif self.tool == TREND:
            self._add_end(at)
        elif not self.tool:
            measured_before, self._ruler = self._ruler is not None, None
            line = self._line_near(at)
            self._select(line.drawing.key if line else None)
            return line is not None or measured_before
        return True

    def drag(self, event) -> bool:
        """A drag that began on the price pane; True if it's used."""
        if event.button() != Qt.LeftButton:
            return False
        if event.isStart():
            self._ignored, self._dragging = False, False
            begun = self._at(event.buttonDownScenePos(Qt.LeftButton))
            if begun is None or not self._begin(begun):
                return False
            self._dragging = True
        elif not self._dragging and not self._ignored:
            return False
        if event.isFinish():
            self._dragging = False
        if self._ignored:
            self._ignored = not event.isFinish()
            return True
        self._pointer = at = self._at(event.scenePos(), inside=False)
        if self._held is not None:
            self._move_held(at, event.isFinish())
        elif self.tool == RULER:
            to = self._point(at)
            if to is not None and self._ruler is not None:
                self._ruler = self._ruler[0], to
            if event.isFinish():
                self._switch("")
        elif event.isFinish():
            if self.tool == LEVEL:
                self._add_level(at)
            else:
                self._add_end(at)
        self._repaint()
        return True

    def _begin(self, at: QPointF) -> bool:
        """Take a drag from ``at``, or leave it to the chart."""
        if self.tool == RULER:
            point = self._point(at)
            self._ruler = point and (point, point)
            return True
        if self.tool:
            if self.tool == TREND and self._start is None:
                self._start = self._end(at)
            return True
        line = self._line_near(at)
        if line is None:
            return False
        self._ruler = None
        self._select(line.drawing.key)
        x = self._layer.slot_at(at.x())
        on = self._layer.down(line.at(max(x, line.slots[0]) if line.drawing.kind == TREND else x))
        self._held = _Held(line, self._end_near(line, at), x, on - at.y())
        return True

    def _move_held(self, at: QPointF, over: bool) -> None:
        held, layer = self._held, self._layer
        x = layer.slot_at(at.x())
        if held.end is None:
            start = max(held.x, held.line.slots[0]) if held.line.drawing.kind == TREND else held.x
            moved = self._surface.shifted(held.line, start, x + start - held.x,
                                          layer.price_at(at.y() + held.off))
        else:
            moved = self._surface.with_end(held.line, held.end, x, layer.price_at(at.y()))
        held.now = moved or held.now             # where it can't go, it stays where it was
        if over:
            self._held = None
            if held.now is not None:
                self.changed.emit(held.now)

    def hover(self, scene: QPointF | None) -> str:
        """Follow the pointer: the half-drawn line's free end, and the cursor.
        Returns what the line under it says, or ""."""
        if self._layer is None:
            return ""
        at = None if scene is None else self._at(scene)
        moved = at != self._pointer
        if not self._dragging:
            self._pointer = at
            if moved and self._start is not None:
                self._repaint()
        line = None if at is None or self.tool else self._line_near(at)
        self._layer.set_cursor(self._cursor(line, at))
        if line is None:
            return ""
        if line.drawing.kind == LEVEL:
            return f"your level: {price_text(line.at(self._layer.slot_at(at.x())))}"
        x = max(round(self._layer.slot_at(at.x())), line.slots[0])
        return f"your line: {price_text(line.at(x))} here"

    def _cursor(self, line: DrawnLine | None, at: QPointF | None) -> Qt.CursorShape | None:
        if self.tool:
            return Qt.CrossCursor if at is not None else None
        if line is None:
            return None
        if line.drawing.kind == LEVEL:
            return Qt.SizeVerCursor
        return Qt.SizeAllCursor if self._end_near(line, at) is None else Qt.PointingHandCursor

    # -- a new one ---------------------------------------------------------------
    def _add_level(self, at: QPointF) -> None:
        end = self._surface.level(self._layer.slot_at(at.x()), self._layer.price_at(at.y()))
        if end is not None:
            self._add(Drawing(uuid.uuid4().hex, self._ticker, LEVEL, (end,), self._log,
                              self._now().replace(microsecond=0)))

    def _add_end(self, at: QPointF) -> None:
        """A trend line's first end, or its second. Two on one day aren't a
        line, so the second waits for another."""
        end = self._end(at)
        if end is None or self._start is not None and end.day == self._start.day:
            return
        if self._start is None:
            self._start = end
            self._repaint()
            return
        drawing, self._start = self._trend(end), None
        self._add(drawing)

    def _trend(self, end: End) -> Drawing:
        ends = tuple(sorted((self._start, end), key=lambda e: e.day))
        return Drawing(uuid.uuid4().hex, self._ticker, TREND, ends, self._log,
                       self._now().replace(microsecond=0))

    def _add(self, drawing: Drawing) -> None:
        self.selected = drawing.key              # so Delete takes back a slip
        self._switch("")
        self.changed.emit(drawing)

    # -- where things are ----------------------------------------------------------
    def _at(self, scene: QPointF, inside: bool = True) -> QPointF | None:
        """``scene`` in the pane's pixels; None off it, or with nothing to
        draw on."""
        if self._layer is None or self._surface is None:
            return None
        at = self._layer.mapFromScene(scene)
        return at if not inside or self._layer.boundingRect().contains(at) else None

    def _end(self, at: QPointF) -> End | None:
        return self._surface.end(self._layer.slot_at(at.x()), self._layer.price_at(at.y()))

    def _point(self, at: QPointF) -> tuple[int, float] | None:
        slot = self._surface.nearest(self._layer.slot_at(at.x()))
        return None if slot is None else (slot, self._layer.price_at(at.y()))

    def _line_near(self, at: QPointF) -> DrawnLine | None:
        """The line under ``at``: the selected one first, then the nearest."""
        near = []
        for line in self._lines.values():
            if self._end_near(line, at) is not None:
                distance = 0.0
            elif (distance := self._layer.distance(line, at)) > _NEAR:
                continue
            near.append((line.drawing.key != self.selected, distance, line))
        return min(near, key=lambda n: n[:2], default=(None, None, None))[2]

    def _end_near(self, line: DrawnLine, at: QPointF) -> int | None:
        """The end of a trend line under ``at``."""
        if line.drawing.kind != TREND:
            return None
        gaps = [math.hypot(self._layer.across(slot) - at.x(), self._layer.down(price) - at.y())
                for slot, price in line.ends]
        gap, i = min((gap, i) for i, gap in enumerate(gaps))
        return i if gap <= _NEAR_END else None

    def _select(self, key: str | None) -> None:
        self.selected = key
        self._repaint()
        self.state_changed.emit()

    def _repaint(self) -> None:
        if self._layer is not None:
            self._layer.follow()


class DrawingLayer(QGraphicsItem):
    """See module docstring. ``box`` is the price pane's view, ``canvas`` the
    widget whose cursor changes. ``moved`` is called when a level does, for
    the tags on the axis."""

    def __init__(self, box: pg.ViewBox, canvas: pg.GraphicsLayoutWidget, tools: DrawingTools,
                 moved: Callable[[], None]) -> None:
        super().__init__(box)
        self._box, self._canvas, self._tools, self._moved = box, canvas, tools, moved
        self.setZValue(16)                        # over the marks, under the pane's text
        self._edges, self._ends = (0.0, 1.0), (0.0, 1.0)      # in slots, and as drawn
        self._log = self._thin = False
        self._size = (1.0, 1.0)
        self._lines: list[tuple[DrawnLine, QPolygonF]] = []
        self._levels: list[float] = []

    # -- the view --------------------------------------------------------------
    def place(self, edges: tuple[float, float], ends: tuple[float, float], log: bool,
              thin: bool) -> None:
        """Follow the view: ``edges`` in slots, ``ends`` the pane's bottom and
        top as drawn. ``thin`` draws every line 1 px wide."""
        self.prepareGeometryChange()
        self._size = max(self._box.width(), 1.0), max(self._box.height(), 1.0)
        self._edges, self._ends, self._log, self._thin = edges, ends, log, thin
        self._trace()

    def follow(self) -> None:
        """The tools' state changed, and the view didn't."""
        self._trace()
        levels = self._tools.levels
        if levels != self._levels:
            self._levels = levels
            self._moved()

    def _trace(self) -> None:
        self._lines = []
        for line in self._tools.lines:
            x, price = line.path(*self._edges, self._log)
            if len(x):
                self._lines.append((line, self._polygon(x, price)))
        self.update()

    def _polygon(self, x: np.ndarray, price: np.ndarray) -> QPolygonF:
        left, right = self._edges
        bottom, top = self._ends
        across = (x - left) / (right - left) * self._size[0]
        y = np.log(price) if self._log else price
        down = (top - y) / (top - bottom) * self._size[1]
        return QPolygonF([QPointF(a, d) for a, d in zip(across.tolist(), down.tolist(),
                                                       strict=True)])

    def across(self, slot: float) -> float:
        left, right = self._edges
        return (slot - left) / (right - left) * self._size[0]

    def down(self, price: float) -> float:
        bottom, top = self._ends
        y = price if not self._log else math.log(price) if price > 0 else -math.inf
        return (top - y) / (top - bottom) * self._size[1]

    def slot_at(self, across: float) -> float:
        left, right = self._edges
        return left + across / self._size[0] * (right - left)

    def price_at(self, down: float) -> float:
        bottom, top = self._ends
        y = top - down / self._size[1] * (top - bottom)
        return math.exp(y) if self._log else y

    def distance(self, line: DrawnLine, at: QPointF) -> float:
        """How far ``at`` is from the line, in pixels."""
        x, price = line.path(self.slot_at(at.x() - 2 * _NEAR), self.slot_at(at.x() + 2 * _NEAR),
                             self._log)
        if len(x) < 2:
            return math.inf
        points = np.array([(p.x(), p.y()) for p in self._polygon(x, price)])
        points -= (at.x(), at.y())
        a, step = points[:-1], np.diff(points, axis=0)
        long = np.maximum((step ** 2).sum(axis=1), 1e-12)
        share = np.clip(-(a * step).sum(axis=1) / long, 0.0, 1.0)
        return float(np.hypot(*(a + share[:, None] * step).T).min())

    def set_cursor(self, shape: Qt.CursorShape | None) -> None:
        view = self._canvas.viewport()
        if shape is None:
            view.unsetCursor()
        elif view.cursor().shape() != shape:
            view.setCursor(shape)

    # -- painting ----------------------------------------------------------------
    def boundingRect(self) -> QRectF:  # noqa: N802 (Qt override)
        return QRectF(0, 0, *self._size)

    def shape(self) -> QPainterPath:
        return QPainterPath()                     # the mouse goes to the pane under it

    def paint(self, painter: QPainter, *_args) -> None:
        painter.setClipRect(self.boundingRect())
        painter.setBrush(Qt.NoBrush)
        for line, polygon in self._lines:
            chosen = line.drawing.key == self._tools.selected
            wide = 1.0 if self._thin else _WIDE + chosen / 2
            painter.setRenderHint(QPainter.Antialiasing, line.drawing.kind == TREND)
            painter.setPen(pg.mkPen(PALETTE.drawing, width=wide))
            painter.drawPolyline(polygon)
            if chosen or line.drawing.kind == TREND:
                self._paint_ends(painter, line, chosen)
        self._paint_ruler(painter)

    def _paint_ends(self, painter: QPainter, line: DrawnLine, chosen: bool) -> None:
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(pg.mkPen(PALETTE.drawing, width=1.5))
        painter.setBrush(QColor(PALETTE.drawing if chosen else PALETTE.surface))
        for slot, price in line.ends:
            if math.isfinite(price):
                painter.drawEllipse(QPointF(self.across(slot), self.down(price)), _END, _END)
        painter.setBrush(Qt.NoBrush)

    def _paint_ruler(self, painter: QPainter) -> None:
        ruler = self._tools.ruler
        if ruler is None:
            return
        (a, was), (b, now) = ruler
        box = QRectF(QPointF(self.across(a), self.down(was)),
                     QPointF(self.across(b), self.down(now)))
        whole = box.normalized()
        painter.setRenderHint(QPainter.Antialiasing, False)
        painter.setPen(pg.mkPen(PALETTE.drawing, width=1, style=Qt.DashLine))
        painter.setBrush(_color(PALETTE.series, 0.12))
        painter.drawRect(whole)
        text = self._tools.measure
        font = _font(_LABEL_PX, True)
        painter.setFont(font)
        wide = painter.fontMetrics().horizontalAdvance(text) + 16
        # Past the end it was dragged to, inside the pane.
        x = min(max(whole.center().x() - wide / 2, 2.0), self._size[0] - wide - 2)
        below = box.height() > 0
        y = whole.bottom() + 6 if below else whole.top() - 6 - _LABEL_TALL
        y = min(max(y, 2.0), self._size[1] - _LABEL_TALL - 2)
        label = QRectF(x, y, wide, _LABEL_TALL)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(PALETTE.drawing_tag))
        painter.drawRoundedRect(label, 3, 3)
        painter.setPen(QColor(PALETTE.text))
        painter.drawText(label, int(Qt.AlignCenter), text)
