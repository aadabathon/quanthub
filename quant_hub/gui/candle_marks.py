"""The marks over the candles (D202): your trades, watched alerts, results
days, dividends and splits, drawn at a fixed size in pixels.

``MarksLayer`` lies over the price pane of ``gui/candles.py``'s
``CandleChart``, which tells it the view after every refit. It paints them
all in one go, since an item for each mark would cost a zoom step far more.
What each mark says, and its place among the prices, come from
``data/chart_marks.py``.

- **Trades** are one neutral color, and the triangle says which way: under
  the low pointing up for shares that arrive, over the high pointing down for
  shares that leave.
- **Results (E), dividends (D) and splits (S)** are badges along the bottom:
  results in one row, the others in the row above. A row whose badges would
  touch is drawn as short ticks.
- **Alerts** are dashed lines, each with its level on the axis. Levels out of
  view leave one tag at that edge of the axis, with an arrow.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Sequence

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPolygonF
from PySide6.QtWidgets import QGraphicsItem

from quant_hub.data.chart_bars import DAY, ChartBars
from quant_hub.data.chart_marks import (
    BUY,
    DIVIDEND,
    RESULT,
    SELL,
    SPLIT,
    CandleMarks,
    ChartMarks,
    by_candle,
    said,
)
from quant_hub.gui.charts import AxisTag, _font
from quant_hub.gui.theme import PALETTE

_LETTERS = {RESULT: "E", DIVIDEND: "D", SPLIT: "S"}
_GAP, _WIDE, _TALL = 4, 9, 7        # a triangle's distance from its candle, and its size
_COUNT_PX = 10                      # the size of a count's text, and of a badge's letter
_BADGE, _ROW = 13, 15               # a badge's side, and the height of its row
_NEAR = 5                           # how close the pointer has to be to an alert's line


def clear_of(y: float, taken: Iterable[float], height: float, end: float) -> float:
    """The nearest place to ``y`` for a tag ``height`` tall that overlaps none
    of ``taken`` and stays on an axis ``end`` long; ``y`` when it's full."""
    taken = list(taken)
    places = [y, *(t + side * height for t in taken for side in (-1, 1))]
    free = [p for p in places if height / 2 <= p <= end - height / 2
            and all(abs(p - t) >= height - 1e-6 for t in taken)]
    return min(free, key=lambda p: abs(p - y), default=y)


class MarksLayer(QGraphicsItem):
    """See module docstring. ``box`` is the price pane's view, ``axis`` its
    price axis."""

    def __init__(self, box: pg.ViewBox, axis: pg.AxisItem) -> None:
        super().__init__(box)
        self._box, self._axis = box, axis
        self.setZValue(15)                        # over the candles, under the pane's text
        self._bars: ChartBars | None = None
        self._marks = ChartMarks()
        self._groups: dict[str, list[CandleMarks]] = {}       # by unit
        self._centers: dict[str, np.ndarray] = {}
        self._unit = DAY
        self._edges, self._ends = (0.0, 1.0), (0.0, 1.0)      # in slots, and as drawn
        self._y: Callable = np.asarray            # a price as drawn: itself, or its log
        self._shown: list[CandleMarks] = []
        self._ticks: set[int] = set()             # the rows drawn as ticks
        self._pointed: float | None = None        # the center of the candle pointed at
        self._half = 0.0                          # half a candle's width, in pixels
        self._size = (0.0, 0.0)
        self._tags: list[AxisTag] = []

    # -- setting it --------------------------------------------------------
    def set_marks(self, bars: ChartBars, marks: ChartMarks) -> None:
        self._bars, self._marks = bars, marks
        self._groups = {unit: by_candle(marks.marks, candles)
                        for unit, candles in bars.candles.items()}
        self._centers = {unit: np.array([g.x for g in groups])
                         for unit, groups in self._groups.items()}

    @property
    def room(self) -> tuple[int, int]:
        """The pixels the marks need above the highest candle and below the
        lowest. By the series, not the view, so panning past a mark doesn't
        move the candles."""
        shapes = {m.shape for m in self._marks.marks}
        trade = _GAP + _TALL + _COUNT_PX
        rows = (RESULT in shapes) + bool(shapes & {DIVIDEND, SPLIT})
        return trade * (SELL in shapes), trade * (BUY in shapes) + _ROW * rows + 3 * bool(rows)

    def place(self, unit: str, half: float, edges: tuple[float, float],
              ends: tuple[float, float], y: Callable) -> None:
        """Follow the view: ``edges`` in slots, ``ends`` the pane's bottom and
        top as drawn by ``y``, and ``half`` a candle's half width in slots."""
        self.prepareGeometryChange()
        self._size = self._box.width(), self._box.height()
        self._unit, self._edges, self._ends, self._y = unit, edges, ends, y
        self._half = max(half * self._size[0] / (edges[1] - edges[0]), _WIDE / 2)
        centers = self._centers.get(unit, np.empty(0))
        lo, hi = np.searchsorted(centers, edges)
        self._shown = self._groups[unit][lo:hi] if len(centers) else []
        self._ticks = {row for row in (0, 1) if self._crowded(row)}
        self.update()

    def _crowded(self, row: int) -> bool:
        xs = np.unique([g.x for g in self._shown if self._row(g.shape) == row])
        if len(xs) < 2:
            return False
        widest = max(self._badge_width(g) for g in self._shown if self._row(g.shape) == row)
        left, right = self._edges
        return float(np.diff(xs).min()) * self._size[0] / (right - left) < widest + 1

    def _row(self, shape: str) -> int | None:
        """The row of badges, from the bottom; None for a trade. Dividends
        take the bottom one when there are no results."""
        if shape not in _LETTERS:
            return None
        return int(shape != RESULT and any(m.shape == RESULT for m in self._marks.marks))

    @staticmethod
    def _badge_width(group: CandleMarks) -> int:
        return _BADGE + (6 if len(group.marks) > 1 else 0)

    # -- the axis ------------------------------------------------------------
    def place_tags(self, label: Callable[[float], str], last: float | None,
                   levels: Sequence[float] = ()) -> None:
        """Each alert's level on the axis, and each of your own ``levels``
        (D205), in its unit, clear of the others and of the last close's tag
        at ``last`` pixels. The ones out of view share a tag at each edge, in
        the alerts' color when one of them is an alert."""
        height, (bottom, top) = self._size[1], self._ends
        alerts = [float(line.levels[-1]) for line in self._marks.alerts]
        drawn = [(float(self._y(level)), level, fill, ink) for some, fill, ink in (
            (alerts, PALETTE.alert, PALETTE.tag_ink),
            (levels, PALETTE.drawing_tag, PALETTE.text)) for level in some]
        half = AxisTag.HEIGHT / 2
        wanted: list[tuple[float, str, str, str]] = []
        for arrow, out, edge in (("▲", [d for d in drawn if d[0] > top], half),
                                 ("▼", [d for d in drawn if d[0] < bottom], height - half)):
            if out:
                kinds = {fill for _y, _level, fill, _ink in out}
                word = ("levels" if len(kinds) > 1 else
                        "alerts" if PALETTE.alert in kinds else "lines")
                wanted.append((edge, f"{arrow} {label(out[0][1])}" if len(out) == 1
                               else f"{arrow} {len(out)} {word}", *out[0][2:]))
        taken = [y for y, *_rest in wanted] + ([] if last is None else [last])
        inside = [(self._down(y), *rest) for y, *rest in drawn if bottom <= y <= top]
        for y, level, fill, ink in sorted(inside, key=lambda d: abs(d[0] - (last or 0.0))):
            at = clear_of(y, taken, AxisTag.HEIGHT, height)
            taken.append(at)
            wanted.append((at, label(level), fill, ink))
        while len(self._tags) < len(wanted):
            self._tags.append(AxisTag(self._axis))
        for tag, (at, text, fill, ink) in zip(self._tags, wanted, strict=False):
            tag.put(at, text, fill, ink)
        for tag in self._tags[len(wanted):]:
            tag.setVisible(False)

    @property
    def tags(self) -> list[AxisTag]:
        """The alerts' and levels' tags on the axis now."""
        return [t for t in self._tags if t.isVisible()]

    # -- pointing ------------------------------------------------------------
    def point_at(self, x: float | None) -> None:
        """The candle under the pointer, by its center: its trades' own prices
        get a dash."""
        if x != self._pointed:
            self._pointed = x
            self.update()

    def said_at(self, x: float) -> list[str]:
        """What the marks on the candle centered at ``x`` say."""
        groups, centers = self._groups.get(self._unit, []), self._centers.get(self._unit)
        if not groups:
            return []
        lo, hi = np.searchsorted(centers, x, side="left"), np.searchsorted(centers, x, "right")
        order = (BUY, SELL, RESULT, DIVIDEND, SPLIT)
        return [said(g.marks, days=self._unit != DAY)
                for g in sorted(groups[lo:hi], key=lambda g: order.index(g.shape))]

    def alert_at(self, slot: float, down: float) -> str:
        """The alert whose line passes nearest ``down`` pixels at ``slot``, in
        words; "" when none is close."""
        near = [(abs(self._down(float(self._y(level))) - down), line.text)
                for line in self._marks.alerts if math.isfinite(level := line.at(slot))]
        distance, text = min(near, default=(math.inf, ""))
        return text if distance <= _NEAR else ""

    # -- painting ------------------------------------------------------------
    def _across(self, slot: float) -> float:
        left, right = self._edges
        return (slot - left) / (right - left) * self._size[0]

    def _down(self, y: float) -> float:
        bottom, top = self._ends
        return (top - y) / (top - bottom) * self._size[1]

    def boundingRect(self) -> QRectF:  # noqa: N802 (Qt override)
        return QRectF(0, 0, *self._size)

    def shape(self) -> QPainterPath:
        return QPainterPath()                     # the mouse goes to the pane under it

    def paint(self, painter: QPainter, *_args) -> None:
        if self._bars is None:
            return
        painter.setClipRect(self.boundingRect())
        self._paint_alerts(painter)
        for group in self._shown:
            if group.shape in _LETTERS:
                self._paint_badge(painter, group)
        painter.setRenderHint(QPainter.Antialiasing)
        for group in self._shown:
            if group.shape not in _LETTERS:
                self._paint_trade(painter, group)

    def _paint_alerts(self, painter: QPainter) -> None:
        painter.setPen(pg.mkPen(PALETTE.alert, width=1, style=Qt.DashLine))
        wide = self._size[0]
        for line in self._marks.alerts:
            across = [self._across(s - 0.5) for s in line.starts.tolist()] + [wide]
            down = [self._down(float(self._y(v))) for v in line.levels.tolist()]
            points = [QPointF(x, d) for i, d in enumerate(down)
                      for x in (across[i], max(across[i + 1], across[i]))]
            painter.drawPolyline(QPolygonF(points))

    def _paint_badge(self, painter: QPainter, group: CandleMarks) -> None:
        x, row = self._across(group.x), self._row(group.shape)
        bottom = self._size[1] - 2 - _ROW * row
        if row in self._ticks:
            painter.setPen(pg.mkPen(PALETTE.text_secondary, width=1))
            painter.drawLine(QPointF(x, bottom), QPointF(x, bottom - 6))
            return
        wide = self._badge_width(group)
        box = QRectF(x - wide / 2, bottom - _BADGE, wide, _BADGE)
        painter.setPen(pg.mkPen(PALETTE.muted, width=1))
        painter.setBrush(QColor(PALETTE.raised))
        painter.drawRoundedRect(box, 2, 2)
        painter.setPen(QColor(PALETTE.text))
        painter.setFont(_font(_COUNT_PX, True))
        count = len(group.marks)
        painter.drawText(box, int(Qt.AlignCenter),
                         _LETTERS[group.shape] + (str(count) if count > 1 else ""))

    def _paint_trade(self, painter: QPainter, group: CandleMarks) -> None:
        x, up = self._across(group.x), group.shape == BUY
        way = 1 if up else -1                     # down the pane from a low, up from a high
        tip = self._down(float(self._y(group.beside))) + way * _GAP
        base = tip + way * _TALL
        painter.setPen(pg.mkPen(PALETTE.surface, width=1))
        painter.setBrush(QColor(PALETTE.trade))
        painter.drawPolygon(QPolygonF([QPointF(x, tip), QPointF(x - _WIDE / 2, base),
                                       QPointF(x + _WIDE / 2, base)]))
        painter.setPen(QColor(PALETTE.trade))
        if len(group.marks) > 1:
            painter.setFont(_font(_COUNT_PX))
            painter.drawText(QRectF(x - 20, base if up else base - _COUNT_PX - 1, 40,
                                    _COUNT_PX + 1), int(Qt.AlignCenter), str(len(group.marks)))
        if self._pointed is not None and group.x == self._pointed:
            for down in self.dashes(group.marks):        # on whole pixels, so it's crisp
                painter.fillRect(QRectF(round(x - self._half - 3), round(down) - 1,
                                        round(2 * self._half + 6), 2), QColor(PALETTE.trade))

    def dashes(self, marks: Sequence) -> list[float]:
        """How far down each trade's own price is, for those that have one."""
        return [self._down(float(self._y(m.level))) for m in marks if m.level is not None]
