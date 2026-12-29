"""Drawing on the Chart page (D205) under a real mouse and real keys: each
tool, selecting, moving and deleting a line, the tags on the axis, and what
the page keeps, takes back and hands to Alerts.

Sizes are set and no text is measured, so the runner's missing Windows fonts
change nothing."""

from __future__ import annotations

import math
import os
import sys
import threading
from datetime import datetime

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QMenu  # noqa: E402

from quant_hub.app import create_app  # noqa: E402
from quant_hub.config import AppConfig  # noqa: E402
from quant_hub.data.chart_marks import MarkRecords, chart_marks  # noqa: E402
from quant_hub.data.drawings import LEVEL, TREND, Surface  # noqa: E402
from quant_hub.data.types import PriceBasis  # noqa: E402
from quant_hub.gui.candle_drawings import RULER  # noqa: E402
from quant_hub.gui.candles import CandleChart  # noqa: E402
from quant_hub.gui.theme import PALETTE  # noqa: E402
from quant_hub.storage.bar_store import InstrumentKey, StorageError  # noqa: E402
from test_chart_page import (  # noqa: E402
    DAYS,
    at,
    destroyed,
    double_click,
    drag,
    draw,
    frame,
    line,
    mouse,
    move,
    open_on,
    settle,
    viewport,
    wait_for,
    watched,
    wheel,
    y_range,
)

PRICES = frame(DAYS)


@pytest.fixture(autouse=True)
def no_error_in_a_handler(monkeypatch):
    """Qt prints an error raised in a slot and carries on; a test must not."""
    raised = []
    monkeypatch.setattr(sys, "excepthook", lambda kind, exc, tb: raised.append(exc))
    yield
    assert not raised


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


class Kept:
    """What the page does with a line: keeps it, and shows them all again."""

    def __init__(self, chart: CandleChart, surface: Surface) -> None:
        self.chart, self.surface = chart, surface
        self.lines, self.changes = {}, []
        chart.tools.changed.connect(self.take)
        chart.tools.show("MSFT", surface, [])

    def take(self, drawing) -> None:
        self.changes.append(drawing)
        self.lines[drawing.key] = drawing
        self.chart.tools.show("MSFT", self.surface, self.now)

    @property
    def now(self) -> list:
        return [d for d in self.lines.values() if d.deleted_at is None]


@pytest.fixture
def chart(app):
    chart = CandleChart()
    chart.resize(966, 640)                 # 900 px of candles: the axis takes 66
    chart.show()
    settle(app)
    yield chart
    destroyed(app, chart)


@pytest.fixture
def kept(chart):
    bars = draw(chart, PRICES, "6M")
    return Kept(chart, Surface(bars))


def spot(chart: CandleChart, slot: float, price: float) -> QPoint:
    """The pixel over ``slot`` at ``price``."""
    box = chart._drawn[0].plot.vb
    y = math.log(price) if chart._log else price
    return chart._canvas.mapFromScene(box.mapViewToScene(QPointF(slot, y)))


def click(app, chart: CandleChart, pos: QPoint, button=Qt.LeftButton) -> None:
    move(app, chart, pos)
    mouse(app, chart, QEvent.MouseButtonPress, pos, button, button)
    mouse(app, chart, QEvent.MouseButtonRelease, pos, button)
    settle(app)


def middle(chart: CandleChart) -> tuple[int, float]:
    """A slot and a price in the middle of the view."""
    first, last = chart.view
    return (first + last) // 2, sum(y_range(chart)) / 2


def per_px(chart: CandleChart) -> float:
    """What a pixel down the pane is worth."""
    low, high = y_range(chart)
    return (high - low) / chart._drawn[0].plot.vb.height()


# ----------------------------------------------------------------- the tools

@pytest.mark.parametrize("log", [False, True])
def test_a_level_takes_one_click_and_turns_its_tool_off(app, chart, kept, log):
    chart.set_scale(log, False)
    slot, _y = middle(chart)
    price = float(PRICES["close"].iloc[slot])
    chart.tools.set_tool(LEVEL)
    before = chart.view
    click(app, chart, spot(chart, slot, price))
    (drawn,) = kept.now
    end = drawn.ends[0]
    assert (drawn.kind, drawn.log, end.day) == (LEVEL, log, DAYS[slot])
    assert end.price == pytest.approx(price, abs=price * 0.004) == round(end.price, 2)
    assert end.close == pytest.approx(PRICES["close"].iloc[slot])
    assert chart.tools.tool == "" and chart.tools.selected == drawn.key and chart.view == before


def test_a_trend_line_takes_a_click_at_each_end_and_follows_the_pointer(app, chart, kept):
    slot, price = middle(chart)
    chart.tools.set_tool(TREND)
    click(app, chart, spot(chart, slot + 20, price))
    assert not kept.changes and chart.tools.tool == TREND
    move(app, chart, spot(chart, slot + 30, price * 1.01))
    (rubber,) = chart.tools.lines                          # drawn to the pointer already
    assert rubber.slots == (slot + 20, slot + 30)
    double_click(app, chart, spot(chart, slot + 20, price * 1.02))
    assert not kept.changes and chart.tools.tool == TREND          # two on one day aren't a line
    click(app, chart, spot(chart, slot - 20, price * 0.99))        # back in time
    (drawn,) = kept.now
    assert [e.day for e in drawn.ends] == [DAYS[slot - 20], DAYS[slot + 20]]
    assert [e.price for e in drawn.ends] == pytest.approx([price * 0.99, price], rel=0.004)
    assert chart.tools.tool == ""


def test_a_trend_line_can_be_dragged_out_too_and_the_chart_stays(app, chart, kept):
    slot, price = middle(chart)
    before = chart.view
    chart.tools.set_tool(TREND)
    drag(app, chart, spot(chart, slot - 30, price), spot(chart, slot + 10, price * 1.01))
    (drawn,) = kept.now
    assert [e.day for e in drawn.ends] == [DAYS[slot - 30], DAYS[slot + 10]]
    chart.tools.set_tool(LEVEL)                          # a click that slips is a level still
    drag(app, chart, spot(chart, slot, price), spot(chart, slot, price) + QPoint(12, 0))
    assert [d.kind for d in kept.now] == [TREND, LEVEL] and chart.view == before


def test_the_ruler_measures_a_drag_and_is_never_kept(app, chart, kept):
    slot, price = middle(chart)
    before = chart.view
    chart.tools.set_tool(RULER)
    drag(app, chart, spot(chart, slot - 10, price), spot(chart, slot + 13, price * 1.02))
    (a, was), (b, now) = chart.tools.ruler
    assert (a, b) == (slot - 10, slot + 13) and chart.tools.tool == "" and chart.view == before
    assert chart.tools.measure.endswith("23 sessions")
    assert now / was == pytest.approx(1.02, abs=0.002)
    wheel(app, chart, spot(chart, slot, price))
    assert chart.tools.measure                           # it stays through a zoom
    click(app, chart, spot(chart, slot, price * 0.99))
    assert chart.tools.measure == "" and not kept.changes


def test_a_tool_leaves_the_wheel_and_the_other_panes_alone(app, chart, kept):
    slot, price = middle(chart)
    chart.tools.set_tool(LEVEL)
    width = chart.view[1] - chart.view[0]
    wheel(app, chart, spot(chart, slot, price))
    assert chart.view[1] - chart.view[0] < width
    click(app, chart, at(chart, slot, pane=1))
    assert not kept.changes and chart.tools.tool == LEVEL
    assert viewport(chart).cursor().shape() != Qt.CrossCursor
    move(app, chart, spot(chart, slot, price))
    assert viewport(chart).cursor().shape() == Qt.CrossCursor


# ------------------------------------------------------ selecting and moving

def add_level(app, chart, slot, price) -> None:
    chart.tools.set_tool(LEVEL)
    click(app, chart, spot(chart, slot, price))


def add_trend(app, chart, a: tuple, b: tuple) -> None:
    chart.tools.set_tool(TREND)
    for end in (a, b):
        click(app, chart, spot(chart, *end))


def test_a_click_selects_a_line_and_one_elsewhere_lets_it_go(app, chart, kept):
    slot, price = middle(chart)
    add_level(app, chart, slot, price)
    click(app, chart, spot(chart, slot + 20, price * 1.03))
    assert chart.tools.selected is None
    click(app, chart, spot(chart, slot + 40, kept.now[0].ends[0].price) + QPoint(0, 3))
    assert chart.tools.selected == kept.now[0].key
    double_click(app, chart, spot(chart, slot + 40, price * 1.03))       # goes back, as before
    assert chart.view == chart._bars.window("6M") and len(kept.changes) == 1


@pytest.mark.parametrize("log", [False, True])
def test_a_level_dragged_follows_the_pointer_and_the_view_stays(app, chart, kept, log):
    chart.set_scale(log, False)
    slot, _ = middle(chart)
    price = float(PRICES["close"].iloc[slot])
    add_level(app, chart, slot, price)
    was, before = kept.now[0], chart.view
    start = spot(chart, slot + 25, was.ends[0].price) + QPoint(0, 2)     # taken off its center
    drag(app, chart, start, start + QPoint(30, 40))
    now = kept.now[0]
    assert (now.key, now.ends[0].day, now.made_at) == (was.key, was.ends[0].day, was.made_at)
    down = spot(chart, slot, was.ends[0].price).y() - spot(chart, slot, now.ends[0].price).y()
    assert down == pytest.approx(-40, abs=1.5) and chart.view == before
    assert len(kept.changes) == 2                        # one a drag, not one a step


def test_a_trend_line_moves_by_an_end_or_whole(app, chart, kept):
    slot, price = middle(chart)
    add_trend(app, chart, (slot - 20, price), (slot + 20, price * 1.01))
    first, second = kept.now[0].ends
    target = spot(chart, slot + 32, price * 0.98)
    drag(app, chart, spot(chart, slot + 20, second.price), target)
    moved = kept.now[0].ends
    assert moved[0] == first and moved[1].day == DAYS[slot + 32]
    assert moved[1].price == pytest.approx(price * 0.98, abs=1.5 * per_px(chart))
    # All of it, by its middle: both ends go the same way.
    shown = chart.tools.lines[0]
    start = spot(chart, slot, shown.at(slot))
    shift = spot(chart, slot + 8, price) - spot(chart, slot, price)
    drag(app, chart, start, start + QPoint(shift.x(), -30))
    after = kept.now[0].ends
    assert [e.day for e in after] == [DAYS[slot - 12], DAYS[slot + 40]]
    rises = [b.price - a.price for a, b in zip(moved, after, strict=True)]
    assert rises == pytest.approx([30 * per_px(chart)] * 2, abs=1.5 * per_px(chart))


def test_a_drag_beside_a_line_pans(app, chart, kept):
    slot, price = middle(chart)
    add_level(app, chart, slot, price)
    before = chart.view
    start = spot(chart, slot, price * 1.02)
    drag(app, chart, start, start + QPoint(120, 0))
    assert chart.view[0] < before[0] and len(kept.changes) == 1


def test_escape_in_a_drag_puts_the_line_back_and_the_chart_does_not_pan(app, chart, kept):
    slot, price = middle(chart)
    add_level(app, chart, slot, price)
    was, before = kept.now[0], chart.view
    start = spot(chart, slot, was.ends[0].price)
    mouse(app, chart, QEvent.MouseButtonPress, start, Qt.LeftButton, Qt.LeftButton)
    for down in (10, 20, 30):
        move(app, chart, start + QPoint(0, down), Qt.LeftButton)
    assert chart.tools.lines[0].drawing != was
    chart.tools.cancel()
    move(app, chart, start + QPoint(60, 40), Qt.LeftButton)
    mouse(app, chart, QEvent.MouseButtonRelease, start + QPoint(60, 40), Qt.LeftButton)
    settle(app)
    assert kept.now == [was] and len(kept.changes) == 1 and chart.view == before
    drag(app, chart, spot(chart, slot, price * 1.02), spot(chart, slot + 15, price * 1.02))
    assert chart.view != before                          # and the next drag pans


def test_pointing_at_a_line_says_it_and_changes_the_cursor(app, chart, kept):
    slot, price = middle(chart)
    add_level(app, chart, slot, price)
    kept_price = kept.now[0].ends[0].price
    move(app, chart, spot(chart, slot + 10, kept_price) + QPoint(0, 2))
    assert f"your level: {kept_price:,.2f}" in chart._readout.text()
    assert viewport(chart).cursor().shape() == Qt.SizeVerCursor
    move(app, chart, spot(chart, slot + 10, price * 1.03))
    assert "your level" not in chart._readout.text()
    assert viewport(chart).cursor().shape() == Qt.ArrowCursor
    add_trend(app, chart, (slot - 20, price * 1.02), (slot + 20, price * 1.03))
    move(app, chart, spot(chart, slot, price * 1.025))
    assert "your line: " in chart._readout.text()
    assert viewport(chart).cursor().shape() == Qt.SizeAllCursor
    move(app, chart, spot(chart, slot + 20, price * 1.03))
    assert viewport(chart).cursor().shape() == Qt.PointingHandCursor


# ----------------------------------------------------------- what's on screen

def test_a_levels_tag_is_grey_and_shares_an_edge_with_the_alerts(app, chart, kept):
    slot, price = middle(chart)
    add_level(app, chart, slot, price)
    (tag,) = chart._layer.tags
    assert tag.text == f"{kept.now[0].ends[0].price:,.2f}"
    assert tag._fill.name() == PALETTE.drawing_tag
    before = y_range(chart)
    far = kept.now[0].ends[0].price * 3
    lines = [kept.surface.level(slot, far), kept.surface.level(slot, 2 * far)]
    from dataclasses import replace
    for i, end in enumerate(lines):
        kept.take(replace(kept.now[0], key=f"far{i}", ends=(end,)))
    assert [t.text for t in chart._layer.tags][0] == "▲ 2 lines"
    records = MarkRecords(alerts=(watched(f"MSFT close >= {far:.2f}", DAYS[-60]),))
    chart.set_marks(chart_marks(chart._bars, records))
    top = chart._layer.tags[0]
    assert top.text == "▲ 3 levels" and top._fill.name() == PALETTE.alert
    assert y_range(chart) == before                      # and none of them squeezes the candles


def test_a_line_is_painted_where_it_is_on_either_axis_even_a_steep_one(app, chart, kept):
    slot, price = middle(chart)
    low, high = y_range(chart)
    add_trend(app, chart, (slot, low + 0.1 * (high - low)), (slot + 3, low + 0.9 * (high - low)))
    chart.tools.cancel()
    for log in (False, True):
        chart.set_scale(log, False)
        settle(app)
        image = chart._canvas.grab().toImage()
        shown = chart.tools.lines[0]
        for share in (0.25, 0.5, 0.75):
            pos = spot(chart, slot + 3 * share, shown.at(slot + 3 * share))
            around = [image.pixelColor(pos.x() + d, pos.y()).lightness() for d in range(-3, 4)]
            assert max(around) > 170


def test_the_lines_and_the_tool_stay_when_a_pane_is_added(app, chart, kept):
    slot, price = middle(chart)
    add_level(app, chart, slot, price)
    chart.tools.set_tool(TREND)
    click(app, chart, spot(chart, slot - 5, price))
    chart.set_data(chart._bars, chart._lines)
    settle(app)
    assert len(chart._layer.tags) == 1 and chart.tools.tool == TREND
    click(app, chart, spot(chart, slot + 9, price))
    assert [d.kind for d in kept.now] == [LEVEL, TREND]


# ------------------------------------------------------------------ the page

@pytest.fixture
def window(app, tmp_path):
    _app, window = create_app(AppConfig(db_path=tmp_path / "market_data.db"), argv=["test"])
    store = window._core.store
    for symbol, table, basis in (
            ("MSFT", PRICES, PriceBasis.TRADED),
            ("MSFT", PRICES * [0.9, 0.9, 0.9, 0.9, 1.0], PriceBasis.ADJUSTED),
            ("SPY", frame(DAYS, 6, 5.0), PriceBasis.TRADED),
            ("AAPL", PRICES, PriceBasis.ADJUSTED)):
        store.insert_bars(InstrumentKey(symbol), "massive", "1 day", table, basis)
    window.resize(1280, 900)
    window.show()
    yield window
    app.aboutToQuit.emit()
    destroyed(app, window)


def stored(window, symbol: str = "MSFT") -> list:
    return list(window._core.drawings.of(symbol))


def press(app, page, tool: str) -> None:
    QTest.mouseClick(page._tool_buttons[tool], Qt.LeftButton)
    settle(app)


def lit(page) -> list[str]:
    return [tool for tool, control in page._tool_buttons.items() if control.isChecked()]


def draw_level(app, window, page, share: float = 0.5) -> object:
    """A level drawn through the toolbar, once the store has it."""
    before = stored(window)
    press(app, page, LEVEL)
    chart = page.chart
    slot, _ = middle(chart)
    low, high = y_range(chart)
    click(app, chart, spot(chart, slot, low + share * (high - low)))
    wait_for(app, lambda: len(stored(window)) == len(before) + 1)
    return next(d for d in stored(window) if d not in before)


def key(app, page, *keys) -> None:
    """Keys as they arrive after a click on the chart."""
    page.chart.setFocus()
    for one, held in keys:
        QTest.keyClick(QApplication.focusWidget(), one, held)
    settle(app)


UNDO, DELETE, ESCAPE = ((Qt.Key_Z, Qt.ControlModifier), (Qt.Key_Delete, Qt.NoModifier),
                        (Qt.Key_Escape, Qt.NoModifier))


def test_one_tool_is_on_at_a_time_and_escape_turns_it_off(app, window):
    page = open_on(app, window)
    press(app, page, LEVEL)
    press(app, page, RULER)
    assert lit(page) == [RULER] and page.chart.tools.tool == RULER
    key(app, page, ESCAPE)
    assert lit(page) == [] and page.chart.tools.tool == ""
    press(app, page, TREND)
    press(app, page, TREND)                              # pressed again: off
    assert lit(page) == []


def test_a_line_is_kept_deleted_and_brought_back(app, window):
    page = open_on(app, window)
    first = draw_level(app, window, page)
    assert lit(page) == [] and first.ticker == "MSFT"
    key(app, page, DELETE)
    wait_for(app, lambda: not stored(window))
    assert page.chart.tools.lines == []
    key(app, page, UNDO)
    wait_for(app, lambda: stored(window) == [first])
    assert [x.drawing for x in page.chart.tools.lines] == [first]
    # The line itself goes with one more, and there is nothing left to undo.
    key(app, page, UNDO, UNDO)
    wait_for(app, lambda: not stored(window))
    assert not page._keys[2].isEnabled()


def test_ctrl_z_puts_a_moved_line_back(app, window):
    page = open_on(app, window)
    first = draw_level(app, window, page)
    start = spot(page.chart, middle(page.chart)[0], first.ends[0].price)
    drag(app, page.chart, start, start + QPoint(0, 50))
    wait_for(app, lambda: stored(window) != [first])
    assert stored(window)[0].ends[0].price < first.ends[0].price
    key(app, page, UNDO)
    wait_for(app, lambda: stored(window) == [first])


def test_the_lines_come_back_with_their_ticker_and_follow_the_basis(app, window):
    page = open_on(app, window)
    first = draw_level(app, window, page)
    page = open_on(app, window, "SPY")
    assert page.chart.tools.lines == [] and not page._undo
    page = open_on(app, window, "MSFT", "Adjusted")
    (shown,) = page.chart.tools.lines
    assert shown.at(300) == pytest.approx(0.9 * first.ends[0].price, rel=1e-4)
    second = draw_level(app, window, page, share=0.3)        # drawn there, kept as traded
    low, high = y_range(page.chart)
    assert second.ends[0].price == pytest.approx((low + 0.3 * (high - low)) / 0.9, rel=0.005)
    assert "your lines sit" not in line(page)


def test_lines_on_adjusted_prices_alone_and_ones_with_no_place_are_said(app, window):
    page = open_on(app, window, "AAPL", "Adjusted")
    assert "your lines sit" not in line(page)
    press(app, page, LEVEL)
    click(app, page.chart, spot(page.chart, *middle(page.chart)))
    assert "your lines sit on the adjusted prices" in line(page)
    from quant_hub.data.drawings import Drawing, End
    away = Drawing("away", "SPY", LEVEL, (End(DAYS[0].replace(year=2001), 9.0, 9.0),), False,
                   datetime(2026, 1, 2))
    window._core.drawings.save(away)
    page = open_on(app, window, "SPY", "Traded")
    assert page.chart.tools.lines == []
    assert "1 of your lines not drawn: its days aren't stored here" in line(page)


def test_a_line_drawn_while_a_read_is_under_way_is_not_lost(app, window, monkeypatch):
    page = open_on(app, window)
    looked, drawn, of = threading.Event(), threading.Event(), window._core.drawings.of

    def slow(symbol):
        found = of(symbol)                               # nothing: it isn't drawn yet
        looked.set()
        assert drawn.wait(10)
        return found

    monkeypatch.setattr(window._core.drawings, "of", slow)
    page._averages[2][0].select.set_current("EMA")       # reads the series again
    assert looked.wait(10) and page._reading
    press(app, page, LEVEL)
    click(app, page.chart, spot(page.chart, *middle(page.chart)))
    drawn.set()
    wait_for(app, lambda: not page._reading)
    assert len(page.chart.tools.lines) == 1 == len(page._drawings)


def test_a_line_half_drawn_goes_on_when_the_page_is_read_again(app, window):
    page = open_on(app, window)
    chart = page.chart
    slot, price = middle(chart)
    press(app, page, TREND)
    click(app, chart, spot(chart, slot - 20, price))
    window.show_page("Dashboard")
    surface = page._surface
    window.show_page("Chart")
    wait_for(app, lambda: page._surface is not surface)
    assert lit(page) == [TREND]
    click(app, chart, spot(chart, slot + 20, price))
    (shown,) = chart.tools.lines
    assert [e.day for e in shown.drawing.ends] == [DAYS[slot - 20], DAYS[slot + 20]]
    press(app, page, TREND)
    click(app, chart, spot(chart, slot - 20, price * 1.01))
    page = open_on(app, window, "SPY")                   # another ticker's prices: dropped
    assert lit(page) == [] and chart.tools.lines == []


def test_a_change_that_is_not_saved_says_so_and_shows_what_is_stored(app, window, monkeypatch):
    page = open_on(app, window)
    first = draw_level(app, window, page)

    def full(_line):
        raise StorageError("the disk is full")

    monkeypatch.setattr(window._core.drawings._store, "save", full)
    key(app, page, DELETE)
    wait_for(app, lambda: "wasn't saved: the disk is full" in line(page) and page._drawings)
    assert [x.drawing for x in page.chart.tools.lines] == [first] == stored(window)
    assert not page._undo


def test_lines_that_cannot_be_read_never_cost_the_chart(app, window, monkeypatch):
    def broken(_ticker):
        raise StorageError("a bad page")

    monkeypatch.setattr(window._core.drawings._store, "of", broken)
    page = open_on(app, window)
    assert "Couldn't read your lines: a bad page" in line(page)
    assert page._stack.currentWidget() is page.chart


@pytest.mark.parametrize(("share", "kind"), [(0.93, "Closes at or above"),
                                             (0.07, "Closes at or below")])
def test_a_right_click_on_a_level_opens_alerts_with_it_filled_in(app, window, share, kind):
    page = open_on(app, window)
    chart = page.chart
    drawn = draw_level(app, window, page, share)
    price = drawn.ends[0].price
    click(app, chart, spot(chart, middle(chart)[0], price), Qt.RightButton)
    menu = next(m for m in page.findChildren(QMenu) if m.isVisible())
    names = [a.text() for a in menu.actions()]
    assert names == [f"New alert at {price:,.2f}…", "Delete"]
    menu.actions()[0].trigger()
    menu.close()
    alerts = window.show_page("Alerts")
    assert (alerts._ticker.text(), alerts._kind.current()) == ("MSFT", kind)
    assert float(alerts._level.text()) == price and alerts._why.text() == ""
    assert window._core.alerts.levels("MSFT") == ()      # nothing is set yet


def test_a_right_click_on_a_trend_line_only_deletes(app, window):
    page = open_on(app, window)
    chart = page.chart
    slot, price = middle(chart)
    press(app, page, TREND)
    for end in ((slot - 30, price), (slot + 30, price * 1.02)):
        click(app, chart, spot(chart, *end))
    click(app, chart, spot(chart, slot - 10, price * 1.06), Qt.RightButton)
    assert not [m for m in page.findChildren(QMenu) if m.isVisible()]     # off every line
    click(app, chart, spot(chart, slot, chart.tools.lines[0].at(slot)), Qt.RightButton)
    menu = next(m for m in page.findChildren(QMenu) if m.isVisible())
    assert [a.text() for a in menu.actions()] == ["Delete"]
    menu.actions()[0].trigger()
    menu.close()
    wait_for(app, lambda: not stored(window))


def test_with_nothing_drawn_the_tools_do_nothing(app, window):
    page = window.show_page("Chart")
    page.select_series("ZZZZ")
    wait_for(app, lambda: "isn't stored" in line(page))
    press(app, page, LEVEL)
    assert lit(page) == [] and page.chart.tools.tool == ""


def test_the_tools_fit_beside_the_rest_at_1280(app, window):
    page = open_on(app, window)
    bar = page._tool_buttons[LEVEL].parentWidget()
    assert bar.needed(1) <= bar.width()
    right = max(c.geometry().right() for c in page._tool_buttons.values())
    assert right < page._watch_button.geometry().left() and right < bar.width()
