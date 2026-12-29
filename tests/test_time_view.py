"""The mouse on the charts over time (D204): zoom, pan, the shared crosshair
and the dates below, with the events Windows sends."""

import os
import sys
import time

import numpy as np
import pandas as pd
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent, QWheelEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QScrollArea, QVBoxLayout, QWidget  # noqa: E402

from quant_hub.gui.charts import (  # noqa: E402
    Band,
    Bars,
    Panel,
    Series,
    StackedTimeSeries,
    epoch_seconds,
    link_time,
)
from quant_hub.gui.time_view import DateAxis  # noqa: E402

DAYS = pd.bdate_range("2024-01-02", periods=600)
DAY = 86_400.0


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def no_error_in_a_handler(monkeypatch):
    raised = []
    monkeypatch.setattr(sys, "excepthook", lambda kind, exc, tb: raised.append(exc))
    yield
    assert not raised


def walk(n: int, seed: int = 3) -> np.ndarray:
    return 100 * np.exp(np.cumsum(np.random.default_rng(seed).normal(0, 0.012, n)))


def line(values, **more) -> Panel:
    return Panel("Made up", [Series("A", np.asarray(values, dtype=float))], **more)


@pytest.fixture
def page(app):
    """Three charts on a page taller than its window, as the app's are."""
    area, content = QScrollArea(), QWidget()
    column = QVBoxLayout(content)
    area.charts = [StackedTimeSeries() for _ in range(3)]
    for chart in area.charts:
        chart.setFixedHeight(300)
        column.addWidget(chart)
    area.setWidget(content)
    area.setWidgetResizable(True)
    area.resize(1000, 700)
    area.show()
    settle(app)
    yield area
    area.close()
    area.deleteLater()
    settle(app)


@pytest.fixture
def chart(app, page):
    chart = page.charts[0]
    chart.set_panels(DAYS, [line(walk(600))])
    settle(app)
    return chart


def settle(app) -> None:
    for _ in range(4):
        app.processEvents()


def at(chart: StackedTimeSeries, day, height: float = 0.5, panel: int = 0) -> QPoint:
    """The pixel over ``day``, ``height`` of the way down a panel."""
    box = chart._plots[panel].vb
    rect = box.sceneBoundingRect()
    x = box.mapViewToScene(QPointF(pd.Timestamp(day).timestamp(), 0.0)).x()
    return chart._canvas.mapFromScene(QPointF(x, rect.top() + height * rect.height()))


def wheel(app, chart, pos: QPoint, notches: int = 1, held=Qt.ControlModifier,
          sideways: bool = False) -> None:
    """Through the window, as Windows sends it: what the chart leaves goes on
    to the page."""
    window = chart.window()
    turn = QPoint(120 * notches, 0) if sideways else QPoint(0, 120 * notches)
    QTest.wheelEvent(window.windowHandle(),
                     QPointF(chart._canvas.viewport().mapTo(window, pos)), turn, QPoint(), held)
    settle(app)


def mouse(app, chart, kind, pos: QPoint, button=Qt.NoButton, buttons=Qt.NoButton) -> None:
    port = chart._canvas.viewport()
    app.sendEvent(port, QMouseEvent(kind, QPointF(pos), QPointF(port.mapToGlobal(pos)), button,
                                    buttons, Qt.NoModifier))


def move(app, chart, pos: QPoint, buttons=Qt.NoButton) -> None:
    time.sleep(0.012)                      # pyqtgraph takes 100 moves a second
    mouse(app, chart, QEvent.MouseMove, pos, buttons=buttons)
    settle(app)


def drag(app, chart, start: QPoint, across: int) -> None:
    mouse(app, chart, QEvent.MouseButtonPress, start, Qt.LeftButton, Qt.LeftButton)
    for k in range(1, 9):
        move(app, chart, start + QPoint(across * k // 8, 0), Qt.LeftButton)
    mouse(app, chart, QEvent.MouseButtonRelease, start + QPoint(across, 0), Qt.LeftButton)
    settle(app)


def double_click(app, chart, pos: QPoint) -> None:
    for kind in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease,
                 QEvent.MouseButtonDblClick, QEvent.MouseButtonRelease):
        down = Qt.NoButton if kind == QEvent.MouseButtonRelease else Qt.LeftButton
        mouse(app, chart, kind, pos, Qt.LeftButton, down)
    settle(app)


def view(chart, panel: int = 0) -> tuple[float, float, float, float]:
    """The edges in days from the first date, and the height."""
    (left, right), (low, high) = chart._plots[panel].vb.viewRange()
    first = chart._x[0]
    return (left - first) / DAY, (right - first) / DAY, low, high


def zoom_to(app, chart, day, notches: int = 6) -> None:
    for _ in range(notches):
        wheel(app, chart, at(chart, day))


# ------------------------------------------------------------- one chart

def test_the_plain_wheel_scrolls_the_page_and_leaves_the_chart(app, page, chart):
    before, bar = view(chart), page.verticalScrollBar()
    axes = [chart._canvas.mapFromScene(chart._plots[0].getAxis(side).sceneBoundingRect().center())
            for side in ("right", "bottom")]
    for pos in (at(chart, DAYS[300]), *axes):
        bar.setValue(0)
        wheel(app, chart, pos, -1, Qt.NoModifier)
        assert bar.value() > 0
    assert view(chart) == before


def test_ctrl_and_the_wheel_zoom_about_the_pointer_and_hold_the_page(app, page, chart):
    left, right, *_ = view(chart)
    pos = at(chart, DAYS[400])
    wheel(app, chart, pos)
    near, far, *_ = view(chart)
    assert far - near == pytest.approx(0.8 * (right - left))
    assert abs((at(chart, DAYS[400]) - pos).x()) <= 1
    for _ in range(30):                            # past the closest zoom too
        wheel(app, chart, pos)
    near, far, *_ = view(chart)
    assert far - near == pytest.approx(13)         # ten weekdays, end to end
    assert page.verticalScrollBar().value() == 0
    for _ in range(40):
        wheel(app, chart, pos, -1)
    assert view(chart)[:2] == pytest.approx((left, right))
    assert page.verticalScrollBar().value() == 0


def test_a_drag_pans_only_once_zoomed_and_stops_at_the_ends(app, chart):
    whole = view(chart)
    drag(app, chart, at(chart, DAYS[300]), 200)
    assert view(chart) == whole
    zoom_to(app, chart, DAYS[300])
    before, start = view(chart), at(chart, DAYS[300])
    drag(app, chart, start, 120)
    after = view(chart)
    assert after[1] - after[0] == pytest.approx(before[1] - before[0]) and after[0] < before[0]
    assert abs((at(chart, DAYS[300]) - start).x() - 120) <= 2      # it follows the hand
    for _ in range(12):
        drag(app, chart, start, 300)
    assert view(chart)[0] == pytest.approx(whole[0])


def test_a_sideways_wheel_pans_once_zoomed(app, chart):
    whole, port = view(chart), chart._canvas.viewport()
    pos = at(chart, DAYS[300])
    left = QWheelEvent(QPointF(pos), QPointF(port.mapToGlobal(pos)), QPoint(), QPoint(-120, 0),
                       Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
    app.sendEvent(port, left)
    assert view(chart) == whole and not left.isAccepted()          # the page's, until then
    zoom_to(app, chart, DAYS[300])
    before = view(chart)[0]
    wheel(app, chart, at(chart, DAYS[300]), -1, Qt.NoModifier, sideways=True)
    assert view(chart)[0] > before


def test_a_double_click_shows_all_of_it_again(app, chart):
    whole = view(chart)
    zoom_to(app, chart, DAYS[300])
    drag(app, chart, at(chart, DAYS[300]), 90)
    double_click(app, chart, at(chart, DAYS[300]))
    QTest.qWait(250)                               # the lines' width counts in the height
    settle(app)
    assert view(chart) == pytest.approx(whole)


def test_ten_dates_or_fewer_do_not_zoom(app, page):
    chart = page.charts[0]
    for n in (1, 2, 10):
        chart.set_panels(DAYS[:n], [line(walk(n))])
        settle(app)
        whole = view(chart)
        wheel(app, chart, chart._canvas.rect().center())
        assert view(chart) == pytest.approx(whole)


# ------------------------------------------------------------- the height

def test_each_step_fits_the_height_to_what_is_in_view(app, page):
    values = np.r_[np.linspace(100, 110, 300), np.linspace(500, 900, 300)]
    chart = page.charts[0]
    chart.set_panels(DAYS, [line(values, references=[("the start", 100.0)]),
                            line(values / 900, y_range=(0.0, 1.0))])
    settle(app)
    zoom_to(app, chart, DAYS[60], 8)
    left, right, low, high = view(chart)
    assert 100 <= low < high < 112
    assert view(chart, 1)[2:] == pytest.approx((0.0, 1.0))         # a scale of its own
    inside = np.interp(np.array([left, right]) * DAY + chart._x[0], chart._x, values)
    span = inside[1] - inside[0]
    assert (low, high) == pytest.approx((inside[0] - 0.06 * span, inside[1] + 0.06 * span))


def test_limits_hold_the_whole_view_and_let_a_closer_one_fit_inside(app, page):
    values = np.r_[np.full(20, 1e6), 1.0 + 0.001 * np.arange(580)]
    chart = page.charts[0]
    chart.set_panels(DAYS, [line(values, y_limits=(0.0, 4.0))])
    settle(app)
    assert view(chart)[2:] == pytest.approx((0.0, 4.0))
    zoom_to(app, chart, DAYS[400], 10)
    _l, _r, low, high = view(chart)
    assert 1.2 < low < high < 1.6
    double_click(app, chart, at(chart, DAYS[400]))
    zoom_to(app, chart, DAYS[2], 8)                # where the values run off the top
    assert view(chart)[3] <= 4.0 + 0.06 * 4.0


def test_what_is_drawn_from_zero_keeps_zero_in_view(app, page):
    k = np.arange(600)
    chart = page.charts[0]
    chart.set_panels(DAYS, [
        Panel("Filled", [Series("D", -0.2 - 0.0001 * k, fill=True)]),
        Panel("Bars", (), bars=(Bars("B", DAYS[::10], np.full(60, 5.0)),)),
        Panel("Stacked", [Series("P", np.full(600, 0.3)), Series("Q", np.full(600, 0.4))],
              stacked=True)])
    settle(app)
    zoom_to(app, chart, DAYS[300], 5)
    for panel, (least, most) in enumerate(((-0.2589, 0.0), (0.0, 5.0), (0.0, 0.7))):
        _l, _r, low, high = view(chart, panel)
        assert low <= least + 0.03 and high >= most
        assert high - low < 1.4 * (most - least)


def test_a_log_panel_and_its_band_fit_in_logs(app, page):
    values = walk(600)
    chart = page.charts[0]
    chart.set_panels(DAYS, [line(values, log_scale=True,
                                 bands=[Band("b", values * 0.5, values * 2)])])
    settle(app)
    zoom_to(app, chart, DAYS[300], 8)
    left, right, low, high = view(chart)
    shown = (chart._x >= left * DAY + chart._x[0]) & (chart._x <= right * DAY + chart._x[0])
    assert low < np.log(values[shown].min() * 0.5) and high > np.log(values[shown].max() * 2)
    assert high - low < 1.2 * np.log(values[shown].max() / values[shown].min() * 4)


def test_a_line_between_two_far_dates_is_still_fitted(app, page):
    monthly = np.full(600, np.nan)
    monthly[::100] = np.arange(6) * 10.0
    chart = page.charts[0]
    chart.set_panels(DAYS, [Panel("p", [Series("M", monthly, bridge=True)])])
    settle(app)
    zoom_to(app, chart, DAYS[250], 14)             # 50 dates from either value, and 14 in view
    _l, _r, low, high = view(chart)
    assert 23 < low < 25 < high < 27


# ------------------------------------------------------------ the pointer

def test_off_the_chart_the_values_are_the_last_date_in_view(app, chart):
    assert f"{DAYS[-1]:%b %d, %Y}" in chart._readout.text()
    zoom_to(app, chart, DAYS[100], 8)
    app.sendEvent(chart._canvas, QEvent(QEvent.Leave))
    settle(app)
    right = view(chart)[1]
    last = DAYS[DAYS <= DAYS[0] + pd.Timedelta(days=right)][-1]
    assert f"{last:%b %d, %Y}" in chart._readout.text() and last < DAYS[-1]
    assert not chart._vlines[0].isVisible()


def test_zooming_under_a_still_mouse_keeps_its_date(app, chart):
    move(app, chart, at(chart, DAYS[222]))
    said = chart._readout.text()
    assert f"{DAYS[222]:%b %d, %Y}" in said
    zoom_to(app, chart, DAYS[222], 5)
    assert chart._readout.text() == said and chart._vlines[0].isVisible()


def test_lines_are_thin_while_it_moves_and_wide_again_at_rest(app, chart):
    curve = chart._plots[0].listDataItems()[0]
    assert curve.opts["pen"].widthF() == pytest.approx(1.6)
    wheel(app, chart, at(chart, DAYS[300]))
    assert curve.opts["pen"].widthF() == 1.0
    QTest.qWait(250)
    assert curve.opts["pen"].widthF() == pytest.approx(1.6)


def test_the_same_dates_drawn_again_keep_the_zoom_and_others_start_whole(app, chart):
    zoom_to(app, chart, DAYS[300])
    before = view(chart)[:2]
    chart.set_panels(DAYS, [line(walk(600, 8))])
    settle(app)
    assert view(chart)[:2] == pytest.approx(before)
    chart.set_panels(DAYS[1:], [line(walk(599))])
    settle(app)
    assert view(chart)[0] < 0 and view(chart)[1] > (DAYS[-1] - DAYS[1]).days
    drag(app, chart, at(chart, DAYS[300]), 100)    # whole again, so nothing to pan
    assert view(chart)[0] < 0


# ------------------------------------------------------- several as one

@pytest.fixture
def linked(app, page):
    """The second starts 60 dates later, as a rolling line does."""
    a, b, c = page.charts
    link_time(a, b)
    a.set_panels(DAYS, [line(walk(600))])
    b.set_panels(DAYS[60:], [line(walk(540, 5))])
    c.set_panels(DAYS, [line(walk(600, 6))])
    settle(app)
    return a, b, c


def stretch(chart) -> tuple[float, float]:
    return tuple(chart._plots[0].vb.viewRange()[0])


def test_linked_charts_share_one_zoom_and_go_back_to_their_own_dates(app, linked):
    a, b, c = linked
    whole = [stretch(x) for x in linked]
    assert whole[0] != whole[1]
    zoom_to(app, b, DAYS[300], 4)
    assert stretch(a) == pytest.approx(stretch(b)) and stretch(b) != whole[1]
    assert stretch(c) == whole[2]                  # not linked
    drag(app, a, at(a, DAYS[300]), 80)
    assert stretch(a) == pytest.approx(stretch(b))
    double_click(app, b, at(b, DAYS[300]))
    assert [stretch(x) for x in linked] == [pytest.approx(w) for w in whole]


def test_zooming_out_from_the_whole_moves_nothing(app, linked):
    a, b, _c = linked
    b.set_panels(DAYS[250:], [line(walk(350))])    # far shorter: a step out is still inside a
    settle(app)
    whole = stretch(a), stretch(b)
    wheel(app, b, at(b, DAYS[400]), -1)
    assert (stretch(a), stretch(b)) == whole


def test_a_chart_that_starts_later_can_show_the_time_before_it(app, linked):
    a, b, _c = linked
    zoom_to(app, a, DAYS[5], 12)
    assert stretch(b) == pytest.approx(stretch(a)) and stretch(b)[1] < b._x[0]
    double_click(app, a, at(a, DAYS[5]))
    assert stretch(b)[1] > b._x[-1]


def test_linked_charts_share_one_crosshair(app, linked):
    a, b, c = linked
    move(app, a, at(a, DAYS[300]))
    for chart in (a, b):
        assert chart._vlines[0].isVisible()
        assert chart._vlines[0].value() == DAYS[300].timestamp()
        assert f"{DAYS[300]:%b %d, %Y}" in chart._readout.text()
    assert not c._vlines[0].isVisible()
    move(app, a, at(a, DAYS[20]))                  # before the second one begins
    assert a._vlines[0].isVisible() and not b._vlines[0].isVisible()
    app.sendEvent(a._canvas, QEvent(QEvent.Leave))
    settle(app)
    assert not a._vlines[0].isVisible()


def test_new_dates_on_one_start_every_linked_chart_whole(app, linked):
    a, b, _c = linked
    whole = stretch(b)
    zoom_to(app, a, DAYS[300], 5)
    a.set_panels(DAYS[:-1], [line(walk(599))])
    settle(app)
    assert stretch(b) == pytest.approx(whole)
    a.clear()                                      # and an empty one holds up nothing
    zoom_to(app, b, DAYS[300], 3)
    assert stretch(b)[0] > whole[0]


# --------------------------------------------------------------- the dates

def labels(first: str, last: str, px: float) -> list[str]:
    axis = DateAxis()
    low, high = epoch_seconds(pd.DatetimeIndex([first, last]))
    (spacing, ticks), = axis.tickValues(low, high, px)
    assert all(low <= t <= high for t in ticks)
    return axis.tickStrings(ticks, 1.0, spacing)


@pytest.mark.parametrize(("first", "last", "px", "expected"), [
    ("2026-03-02", "2026-03-06", 500, ["Mar 02, 2026", "Mar 03", "Mar 04", "Mar 05", "Mar 06"]),
    ("2026-02-25", "2026-03-24", 500, ["Mar 02, 2026", "Mar 09", "Mar 16", "Mar 23"]),
    ("2025-11-10", "2026-03-24", 500, ["Dec 2025", "2026", "Feb", "Mar"]),
    ("2025-06-10", "2026-08-24", 500, ["Jul 2025", "Oct", "2026", "Apr", "Jul"]),
    ("2021-06-10", "2025-08-24", 500, ["2022", "2023", "2024", "2025"]),
    ("2003-06-10", "2026-08-24", 500, ["2005", "2010", "2015", "2020", "2025"])])
def test_dates_sit_on_the_first_day_of_each_period(first, last, px, expected):
    assert labels(first, last, px) == expected


def test_the_dates_are_found_once_until_the_view_leaves_them(monkeypatch):
    axis, found = DateAxis(), []
    whole = DateAxis._find
    monkeypatch.setattr(DateAxis, "_find", lambda *a: (found.append(1), whole(*a)))
    x = epoch_seconds(pd.DatetimeIndex(["2020-03-02", "2024-03-01", "2027-01-05"]))
    axis.tickValues(x[0], x[1], 800)
    axis.tickValues(x[0] + 1e6, x[1] - 1e6, 800)
    assert len(found) == 1
    (_spacing, ticks), = axis.tickValues(x[1], x[2], 800)
    assert len(found) == 2 and ticks[-1] <= x[2]


# --------------------------------------------------------------- the pages

def test_the_pages_with_charts_of_the_same_dates_link_them(app, tmp_path):
    from quant_hub.app import create_app
    from quant_hub.config import AppConfig
    _app, window = create_app(AppConfig(db_path=tmp_path / "market_data.db"), argv=["test"])
    try:
        ratio = window.show_page("Ratio")
        assert len({id(c._time) for c in (ratio._prices, ratio._ratio, ratio._vol, ratio._corr,
                                          ratio._spread)}) == 1
        portfolio = window.show_page("Portfolio")
        assert portfolio._replay._time is portfolio._rolling._time is not ratio._prices._time
    finally:
        _app.aboutToQuit.emit()                    # the shutdown a real quit runs
        window.close()
        window.deleteLater()
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        settle(app)
