"""The Chart page (G, D183, D200) and the candle chart it draws on: which
candles show, the refit after a zoom or a pan, the axes' round labels, the
readout under a real mouse, the page's words, choices and links, and its
toolbar and watchlist under a real mouse and real keys.

Sizes are set and no text is measured, so the runner's missing Windows fonts
change nothing."""

from __future__ import annotations

import math
import os
import sys
import time
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

import pyqtgraph as pg  # noqa: E402
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent, QWheelEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QScrollArea  # noqa: E402

from quant_hub.app import create_app  # noqa: E402
from quant_hub.config import AppConfig  # noqa: E402
from quant_hub.data.activity import ActivityFile, Kind, Transaction  # noqa: E402
from quant_hub.data.alerts import Alert, parse  # noqa: E402
from quant_hub.data.chart_bars import DAY, MONTH, WEEK, chart_bars  # noqa: E402
from quant_hub.data.chart_marks import ChartMarks, MarkRecords, chart_marks  # noqa: E402
from quant_hub.data.dividends import DividendRecord  # noqa: E402
from quant_hub.data.filings import Filing  # noqa: E402
from quant_hub.data.indicators import bollinger, macd, rsi, sma  # noqa: E402
from quant_hub.data.positions import OptionContract  # noqa: E402
from quant_hub.data.price_table import price_table  # noqa: E402
from quant_hub.data.trading_calendar import trading_days  # noqa: E402
from quant_hub.data.types import PriceBasis, PriceHistory  # noqa: E402
from quant_hub.gui.candles import CandleChart, CandleLine, CandlePane, level_ticks  # noqa: E402
from quant_hub.gui.components import SymbolRow  # noqa: E402
from quant_hub.gui.theme import PALETTE  # noqa: E402
from quant_hub.services.chart_marks import ChartMarksService  # noqa: E402
from quant_hub.storage.bar_store import InstrumentKey  # noqa: E402

DAYS = trading_days(date(2023, 1, 3), date(2025, 12, 31))          # 752 sessions
MISSING = pd.Timestamp("2025-12-10")


def frame(days, seed: int = 5, scale: float = 1.0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    close = scale * 100 * np.exp(np.cumsum(rng.normal(0.0004, 0.012, len(days))))
    open_ = close * np.exp(rng.normal(0, 0.004, len(days)))
    return pd.DataFrame({
        "open": open_, "high": np.maximum(open_, close) * 1.004,
        "low": np.minimum(open_, close) * 0.996, "close": close,
        "volume": rng.integers(1e6, 9e6, len(days)).astype(float)},
        index=pd.DatetimeIndex(days))


def wait_for(app, condition, timeout_s: float = 10.0) -> None:
    deadline = time.perf_counter() + timeout_s
    while not condition():
        assert time.perf_counter() < deadline, "timed out waiting for the GUI"
        app.processEvents()
        time.sleep(0.005)


def marks_of(core) -> ChartMarksService:
    return ChartMarksService(core.activity, core.alerts, core.fundamentals, core.corporate,
                             core.market_store, core.earnings)


def settle(app, rounds: int = 6) -> None:
    for _ in range(rounds):
        app.processEvents()


@pytest.fixture(autouse=True)
def no_error_in_a_handler(monkeypatch):
    """Qt prints an error raised in a slot and carries on; a test must not."""
    raised = []
    monkeypatch.setattr(sys, "excepthook", lambda kind, exc, tb: raised.append(exc))
    yield
    assert not raised


# ------------------------------------------------------------ the mouse, really

def viewport(chart: CandleChart):
    return chart._canvas.viewport()


def at(chart: CandleChart, slot: float, pane: int = 0, height: float = 0.5) -> QPoint:
    """The pixel over ``slot``, ``height`` of the way down a pane."""
    box = chart._drawn[pane].plot.vb
    rect = box.sceneBoundingRect()
    x = box.mapViewToScene(QPointF(slot, 0.0)).x()
    return chart._canvas.mapFromScene(QPointF(x, rect.top() + height * rect.height()))


def wheel(app, chart: CandleChart, pos: QPoint, notches: int = 1) -> bool:
    event = QWheelEvent(QPointF(pos), QPointF(viewport(chart).mapToGlobal(pos)), QPoint(),
                        QPoint(0, 120 * notches), Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase,
                        False)
    app.sendEvent(viewport(chart), event)
    settle(app)
    return event.isAccepted()


def mouse(app, chart: CandleChart, kind, pos: QPoint, button=Qt.NoButton,
          buttons=Qt.NoButton) -> None:
    app.sendEvent(viewport(chart), QMouseEvent(
        kind, QPointF(pos), QPointF(viewport(chart).mapToGlobal(pos)), button, buttons,
        Qt.NoModifier))


def move(app, chart: CandleChart, pos: QPoint, buttons=Qt.NoButton) -> None:
    time.sleep(0.012)                      # pyqtgraph takes 100 moves a second
    mouse(app, chart, QEvent.MouseMove, pos, buttons=buttons)
    settle(app)


def drag(app, chart: CandleChart, start: QPoint, end: QPoint) -> None:
    mouse(app, chart, QEvent.MouseButtonPress, start, Qt.LeftButton, Qt.LeftButton)
    for k in range(1, 9):
        move(app, chart, start + (end - start) * k / 8, Qt.LeftButton)
    mouse(app, chart, QEvent.MouseButtonRelease, end, Qt.LeftButton)
    settle(app)


def double_click(app, chart: CandleChart, pos: QPoint) -> None:
    """The four events Windows sends for one."""
    for kind in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease,
                 QEvent.MouseButtonDblClick, QEvent.MouseButtonRelease):
        down = Qt.NoButton if kind == QEvent.MouseButtonRelease else Qt.LeftButton
        mouse(app, chart, kind, pos, Qt.LeftButton, down)
    settle(app)


# ----------------------------------------------------------------- the axes

def test_levels_are_round_prices_on_a_plain_axis():
    levels, labels = level_ticks(612.0, 787.0, 380.0)
    assert labels == ["625", "650", "675", "700", "725", "750", "775"]
    assert levels == pytest.approx([625, 650, 675, 700, 725, 750, 775])
    assert level_ticks(3.12, 3.31, 200.0)[1] == ["3.15", "3.20", "3.25", "3.30"]


def test_levels_are_round_prices_on_a_log_axis_too():
    levels, labels = level_ticks(math.log(612), math.log(787), 380.0, log=True)
    assert labels == ["625", "650", "675", "700", "725", "750", "775"]
    assert np.exp(levels) == pytest.approx([625, 650, 675, 700, 725, 750, 775])
    # Twenty years: even steps would crowd at the top, so round multiples.
    levels, labels = level_ticks(math.log(38), math.log(980), 300.0, log=True)
    assert {"50", "100", "500"} <= set(labels) and len(labels) >= 4
    assert np.diff(levels).min() * 300 / math.log(980 / 38) >= 44


@pytest.mark.parametrize("log", [False, True])
def test_the_percent_axis_relabels_the_same_heights(log):
    draw = math.log if log else float
    levels, labels = level_ticks(draw(90), draw(125), 400.0, log=log, base=100.0)
    assert labels[0] == "−10%" and "0%" in labels and "20%" in labels
    prices = np.exp(levels) if log else np.asarray(levels)
    assert prices[labels.index("0%")] == pytest.approx(100.0)
    assert prices[labels.index("20%")] == pytest.approx(120.0)


@pytest.mark.parametrize("ends", [(1.0, 1.0), (2.0, 1.0), (math.nan, 1.0)])
def test_an_axis_with_no_height_has_no_labels(ends):
    assert level_ticks(*ends, 300.0) == ([], [])


# ---------------------------------------------------------------- the chart

@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def destroyed(app, widget) -> None:
    """Close and free ``widget`` now. Left to Python, a chart (which refers
    to itself through its signals) can outlive the application, and freeing
    it then crashes the process on its way out."""
    widget.close()
    widget.deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


@pytest.fixture
def chart(app):
    chart = CandleChart()
    chart.resize(966, 640)                 # 900 px of candles: the axis takes 66
    chart.show()
    settle(app)
    yield chart
    destroyed(app, chart)


def draw(chart: CandleChart, table: pd.DataFrame, window: str = "All", panes: bool = False):
    bars = chart_bars(PriceHistory("MSFT", "file", table, basis=PriceBasis.TRADED))
    lines = [CandleLine("SMA 50", sma(bars.close, 50))]
    below = []
    if panes:
        m = macd(bars.close)
        below = [CandlePane([CandleLine("RSI 14", rsi(bars.close), fmt="{:.1f}")],
                            y_range=(0, 100), references=(30, 70)),
                 CandlePane([CandleLine("MACD", m.line), CandleLine("Signal", m.signal)],
                            CandleLine("Histogram", m.histogram))]
    chart.set_data(bars, lines, panes=below)
    chart.show_slots(*bars.window(window))
    settle(QApplication.instance())
    return bars


def y_range(chart: CandleChart, pane: int = 0) -> list[float]:
    return chart._drawn[pane].plot.vb.viewRange()[1]


def test_candles_become_weeks_then_months_as_days_narrow(chart):
    bars = draw(chart, frame(DAYS), "1Y")
    assert chart.unit == DAY and chart.view == bars.window("1Y")
    chart.show_slots(*bars.window("All"))              # 752 sessions on 900 px
    assert chart.unit == WEEK
    long = trading_days(date(2000, 1, 3), date(2025, 12, 31))
    bars = draw(chart, frame(long))
    assert chart.unit == MONTH and chart.view == (0, len(long) - 1)
    # The candles drawn are the candles in view, on their middles.
    assert len(chart._candles._arrays[0]) == len(bars.candles[MONTH])


def test_the_price_axis_fits_what_is_drawn_in_view(app, chart):
    bars = draw(chart, frame(DAYS), "3M")
    first, last = chart.view
    shown = slice(first, last + 1)                     # no missing day: slots are bars
    day = bars.candles[DAY]
    average = sma(bars.close, 50)[shown]
    low = min(day.low[shown].min(), average.min())
    high = max(day.high[shown].max(), average.max())
    bottom, top = y_range(chart)
    assert bottom < low < high < top
    assert (top - bottom) < 1.25 * (high - low)        # and no more room than that
    before = y_range(chart)
    wheel(app, chart, at(chart, (first + last) / 2), 3)
    assert y_range(chart) != before


def test_the_wheel_zooms_about_the_pointer_and_stops_at_both_ends(app, chart):
    draw(chart, frame(DAYS), "1Y")
    first, last = chart.view
    slot = first + 60
    pos = at(chart, slot)
    assert wheel(app, chart, pos)
    left, right = chart._edges
    # A year and its room after the last session: 3% of the view.
    assert right - left == pytest.approx(0.8 * (last - first + 1) / 0.97)
    box = chart._drawn[0].plot.vb
    under = box.mapSceneToView(chart._canvas.mapToScene(pos)).x()
    assert under == pytest.approx(slot, abs=1.0)       # the same day is under the pointer
    for _ in range(30):
        assert wheel(app, chart, pos)                  # taken at the closest zoom too
    assert chart._edges[1] - chart._edges[0] == pytest.approx(10.0)
    for _ in range(40):
        assert wheel(app, chart, pos, -1)
    assert chart.view == (0, len(DAYS) - 1)


def test_a_drag_pans_and_a_double_click_goes_back(app, chart):
    bars = draw(chart, frame(DAYS), "3M")
    home = chart.view
    middle = at(chart, sum(home) / 2)
    drag(app, chart, middle, middle + QPoint(300, 0))
    first, last = chart.view
    moved = 300 * (home[1] - home[0] + 1) / 900
    # As wide as before, with sessions where the room after the last one was.
    assert last - first == pytest.approx((home[1] - home[0] + 1) / 0.97 - 1, abs=1)
    assert home[0] - first == pytest.approx(moved, abs=1.5)
    drag(app, chart, middle + QPoint(300, 0), middle - QPoint(400, 0))
    drag(app, chart, middle + QPoint(300, 0), middle - QPoint(400, 0))
    assert chart.view[1] == len(bars.days) - 1         # never past the last bar
    wheel(app, chart, middle, 4)
    double_click(app, chart, middle)
    assert chart.view == home


def test_the_readout_follows_the_mouse_across_every_pane(app, chart):
    table = frame(DAYS).drop(MISSING)
    bars = draw(chart, table, "1M", panes=True)
    assert "Wed Dec 31, 2025" in chart._readout.text()     # off the chart: the last bar
    day = pd.Timestamp("2025-12-04")
    slot = bars.days.get_loc(day)
    row, before = table.loc[day], table["close"].shift(1).loc[day]
    for pane in range(4):
        move(app, chart, at(chart, slot, pane))
        text = chart._readout.text()
        assert "Thu Dec 04, 2025" in text and f"{row['close']:,.2f}" in text
        assert f"{row['close'] / before - 1:+.2%}" in text
        assert all(d.vline.isVisible() and d.vline.value() == slot for d in chart._drawn)
        on = [i == pane for i in range(4)]
        assert [d.hline.isVisible() for d in chart._drawn] == on
        assert [d.level.isVisible() for d in chart._drawn] == on
    end = bars.stored(slot)
    assert f"{rsi(bars.close)[end]:.1f}" in chart._drawn[2].values.toPlainText()
    assert f"{macd(bars.close).histogram[end]:,.2f}" in chart._drawn[3].values.toPlainText()
    move(app, chart, at(chart, bars.days.get_loc(MISSING)))
    assert "Wed Dec 10, 2025" in chart._readout.text()
    assert "no stored bar" in chart._readout.text()
    app.sendEvent(chart._canvas, QEvent(QEvent.Leave))
    settle(app)
    assert "Wed Dec 31, 2025" in chart._readout.text()
    assert not any(d.vline.isVisible() for d in chart._drawn)


def test_the_readout_stays_under_the_pointer_through_a_zoom_and_a_drag(app, chart):
    bars = draw(chart, frame(DAYS), "1Y")
    slot = chart.view[0] + 80
    pos = at(chart, slot)
    move(app, chart, pos)
    wheel(app, chart, pos, 4)
    assert f"{bars.days[slot]:%b %d, %Y}" in chart._readout.text()
    drag(app, chart, pos, pos + QPoint(200, 0))         # the day comes along
    assert f"{bars.days[slot]:%b %d, %Y}" in chart._readout.text()
    assert chart._drawn[0].vline.value() == slot


def test_the_level_under_the_pointer_is_on_the_axis(app, chart):
    draw(chart, frame(DAYS), "3M")
    for log, percent in ((False, False), (True, True)):
        chart.set_scale(log, percent)
        settle(app)
        pos = at(chart, sum(chart.view) / 2, height=0.3)
        move(app, chart, pos)
        price = chart._drawn[0]
        y = price.plot.vb.mapSceneToView(chart._canvas.mapToScene(pos)).y()
        shown = math.exp(y) if log else y
        lines = price.level.toPlainText().split("\n")
        assert float(lines[-1].replace(",", "")) == pytest.approx(shown, abs=0.006)
        assert not percent or lines[0] == f"{shown / chart.base.close - 1:+,.2%}"
        where = price.level.sceneBoundingRect()
        assert where.left() >= price.plot.vb.sceneBoundingRect().right()   # no candle under it
        assert where.center().y() == pytest.approx(chart._canvas.mapToScene(pos).y(), abs=1.0)


def test_a_week_reads_as_its_week(app, chart):
    bars = draw(chart, frame(DAYS), "All")
    week = bars.candles[WEEK]
    i = len(week) // 2
    move(app, chart, at(chart, week.center[i]))
    text = chart._readout.text()
    assert f"Week of {bars.days[week.first[i]]:%b %d, %Y}" in text
    assert f"{week.high[i]:,.2f}" in text and f"{week.close[i] / week.close[i - 1] - 1:+.2%}" in text


def test_log_redraws_and_percent_only_relabels(chart):
    bars = draw(chart, frame(DAYS), "6M")
    plain, view = y_range(chart), chart.view
    chart.set_scale(False, True)
    assert y_range(chart) == plain and chart.view == view
    assert chart.base == bars.base(view[0]) and not chart.base.in_view
    chart.set_scale(True, True)
    assert chart.view == view
    low, high = np.exp(y_range(chart))
    day = bars.candles[DAY]
    shown = slice(view[0], view[1] + 1)
    assert low < day.low[shown].min() and high > day.high[shown].max()


def test_a_pane_that_is_off_takes_no_room(app, chart):
    draw(chart, frame(DAYS), "1Y")
    settle(app)
    assert len(chart._drawn) == 2
    alone = chart._drawn[0].plot.vb.height()
    draw(chart, frame(DAYS), "1Y", panes=True)
    settle(app)
    assert len(chart._drawn) == 4 and chart._drawn[0].plot.vb.height() < alone
    assert y_range(chart, 2) == [0, 100]
    # One date axis, under the last pane.
    assert [d.plot.getAxis("bottom").isVisible() for d in chart._drawn] == [False] * 3 + [True]


def test_no_volume_no_pane_and_closes_alone_are_a_line(app, chart):
    closes = frame(DAYS)[["close"]]
    draw(chart, closes, "3M")
    assert len(chart._drawn) == 1 and chart._candles is None
    assert "Close <b" in chart._readout.text() and "Vol" not in chart._readout.text()


def test_a_shorter_series_is_never_read_past_its_end(chart):
    draw(chart, frame(DAYS), "1Y")                     # slots 502 to 751
    short = chart_bars(PriceHistory("AAPL", "file", frame(DAYS[-84:], 7)))
    views = []
    chart.view_changed.connect(lambda: views.append(chart.view))
    chart.set_data(short)
    chart.set_scale(True, True)
    chart.show_slots(*short.window("1M"))
    assert views and all(0 <= first <= last < 84 for first, last in views)


def test_one_bar_sits_in_the_middle(app, chart):
    draw(chart, frame(DAYS[:1]))
    left, right = chart._edges
    assert (left + right) / 2 == pytest.approx(0.0) and right - left == pytest.approx(10.0)
    wheel(app, chart, QPoint(300, 200), 2)
    wheel(app, chart, QPoint(300, 200), -5)
    assert chart.view == (0, 0) and chart._edges == (left, right)


def test_flat_prices_still_have_an_axis(chart):
    table = pd.DataFrame({c: np.full(60, 50.0) for c in ("open", "high", "low", "close")},
                         index=pd.DatetimeIndex(DAYS[:60]))
    draw(chart, table)
    bottom, top = y_range(chart)
    assert bottom < 50.0 < top


# ------------------------------------------------------------------ the page

@pytest.fixture
def window(app, tmp_path):
    # Filled once the app has made its store: a bare BarStore's file predates
    # versioning, and its migration takes one basis a series.
    _app, window = create_app(AppConfig(db_path=tmp_path / "market_data.db"), argv=["test"])
    store = window._core.store
    table = frame(DAYS)
    store.insert_bars(InstrumentKey("MSFT"), "massive", "1 day", table.drop(MISSING))
    adjusted = table * [0.97, 0.97, 0.97, 0.97, 1.0]
    store.insert_bars(InstrumentKey("MSFT"), "massive", "1 day", adjusted.drop(MISSING),
                      PriceBasis.ADJUSTED)
    store.insert_bars(InstrumentKey("SPY"), "massive", "1 day", frame(DAYS, 6, 5.0))
    store.insert_bars(InstrumentKey("AAPL"), "massive", "1 day", frame(DAYS[-84:], 7))
    window.resize(1280, 900)
    window.show()
    yield window
    app.aboutToQuit.emit()
    destroyed(app, window)


def open_on(app, window, symbol: str = "MSFT", basis: str | None = None):
    page = window.show_page("Chart")
    page.select_series(symbol, basis)
    wait_for(app, lambda: page.bars is not None and page.bars.symbol == symbol
             and not page._reading and page._asked is None)
    settle(app)
    return page


def line(page) -> str:
    """The line under the chart."""
    return page._facts_line.full_text()


def said(page) -> str:
    """A page's status: Chart's line under the chart, or another's header."""
    return line(page) if hasattr(page, "_facts_line") else page._header._status.full_text()


def test_the_page_opens_on_a_year_of_traded_prices_with_two_averages(app, window):
    page = open_on(app, window)
    assert page.bars.basis == "traded" and page.chart.view == page.bars.window("1Y")
    assert [line.name for line in page.chart._lines] == ["SMA 50", "SMA 200"]
    assert page.chart._panes == [] and page.chart._band is None
    # The averages use the whole store, so they cover the year's first day.
    end = page.bars.stored(page.chart.view[0])
    assert np.isfinite(page.chart._lines[1].values[end])
    assert line(page) == ("MSFT · MASSIVE · traded · Jan 02, 2025 – Dec 31, 2025 · "
                          "stored daily bars, not live · 1 trading day with no stored bar")


def test_the_page_fills_the_window_and_never_scrolls(app, window):
    page = open_on(app, window)
    for control in (page._rsi, page._macd):
        control.setChecked(True)
    assert page.findChildren(QScrollArea) == []
    for height in (700, 1000):
        window.resize(1280, height)
        settle(app)
        bottom = page._facts_line.mapTo(page, page._facts_line.rect().bottomLeft()).y()
        assert bottom < page.height() and page._facts_line.isVisibleTo(page)
        assert [d.plot.vb.height() > 20 for d in page.chart._drawn] == [True] * 4
    middle = at(page.chart, sum(page.chart.view) / 2)
    for _ in range(25):                                # on past the closest zoom
        assert wheel(app, page.chart, middle)


def test_the_percent_base_is_the_one_prices_counts_from(app, window):
    page = open_on(app, window)
    page._percent.setChecked(True)
    page._on_window("1M")
    history = PriceHistory("MSFT", "massive", frame(DAYS).drop(MISSING), basis=PriceBasis.TRADED)
    summary = price_table(history, "1M").summary
    base, close = page.chart.base, page.bars.close[-1]
    assert close / base.close - 1 == pytest.approx(summary.change_pct)
    assert (f" · % from {base.close:,.2f} on {base.day:%b %d, %Y}, dividends left out · "
            in line(page))
    page._on_window("All")                             # nothing stored before it
    assert "% from the first close, " in line(page) and "weekly candles" in line(page)


def test_adjusted_and_the_basis_that_is_not_stored(app, window):
    page = open_on(app, window, "MSFT", "Adjusted")
    assert page.bars.basis == "adjusted"
    page._percent.setChecked(True)
    assert "dividends counted" in line(page)
    page = open_on(app, window, "SPY")
    assert page.bars.basis == "traded" and line(page).startswith(
        "SPY · MASSIVE · traded · adjusted prices not stored, so traded · ")


def test_an_indicator_keeps_the_zoom_and_uses_the_basis_drawn(app, window):
    page = open_on(app, window, "MSFT", "Adjusted")
    middle = at(page.chart, sum(page.chart.view) / 2)
    wheel(app, page.chart, middle, 3)
    view = page.chart.view
    for control in (page._bands, page._rsi, page._macd):
        control.setChecked(True)
    settle(app)
    assert page.chart.view == view and len(page.chart._drawn) == 4
    lower, upper = page.chart._band
    np.testing.assert_allclose(lower.values, bollinger(page.bars.close).lower)
    np.testing.assert_allclose(page.chart._panes[0].lines[0].values, rsi(page.bars.close))
    assert upper.values[-1] > lower.values[-1]


def test_an_average_changes_without_moving_the_view(app, window):
    page = open_on(app, window)
    wheel(app, page.chart, at(page.chart, sum(page.chart.view) / 2), 3)
    view = page.chart.view
    pick, bars = page._averages[2]
    pick.select.set_current("EMA")
    wait_for(app, lambda: [line.name for line in page.chart._lines]
             == ["SMA 50", "SMA 200", "EMA 20"])
    bars.edit.setText("9")
    bars.edit.editingFinished.emit()
    wait_for(app, lambda: page.chart._lines[-1].name == "EMA 9")
    assert page.chart.view == view
    bars.edit.editingFinished.emit()                   # leaving the field, nothing changed
    assert not page._reading and page._asked is None


@pytest.mark.parametrize("typed", ["1", "401", "2.5", "x", ""])
def test_a_length_that_is_not_one_says_so_and_changes_nothing(app, window, typed):
    page = open_on(app, window)
    _pick, bars = page._averages[0]
    bars.edit.setText(typed)
    bars.edit.editingFinished.emit()
    settle(app)
    assert line(page).startswith("Bars must be") and "MSFT" in line(page)
    assert page._facts_line.property("role") == "statusError"
    assert [line.name for line in page.chart._lines] == ["SMA 50", "SMA 200"]


def test_a_line_that_cannot_start_says_why(app, window):
    page = open_on(app, window, "AAPL")                # 84 bars
    first = page.bars.days[49]
    assert line(page).endswith(f" · SMA 50 from {first:%b %d, %Y} · "
                               "SMA 200 needs 200 bars; 84 stored")
    page._macd.setChecked(True)
    assert "MACD from " in line(page)


def test_an_unadjusted_split_is_named_while_it_is_in_view(app, window):
    days = DAYS[-200:]
    table = frame(days, 8)
    halved = table.copy()
    halved.iloc[150:, :4] /= 2.0
    window._core.store.insert_bars(InstrumentKey("OLD"), "ibkr", "1 day", halved)
    page = open_on(app, window, "OLD")
    day = pd.Timestamp(days[150])
    assert line(page).startswith("split-sized gap ×0.5")      # before all the rest
    assert f"on {day:%b %d, %Y} (2:1): averages across it mislead" in line(page)
    page._on_window("1M")
    assert "split" not in line(page)


def test_closes_alone_say_they_are_a_line(app, window):
    window._core.store.insert_bars(InstrumentKey("CSV"), "file", "1 day",
                                   frame(DAYS)[["close"]])
    page = open_on(app, window, "CSV")
    assert "closes only, so a line" in line(page)


def test_a_newer_choice_replaces_an_older_answer(app, window):
    page = open_on(app, window)
    page.select_series("SPY")
    page.select_series("AAPL")
    wait_for(app, lambda: page.bars.symbol == "AAPL")
    for _ in range(20):
        settle(app)
        time.sleep(0.005)
    assert page.bars.symbol == "AAPL" and line(page).startswith("AAPL ")


def test_the_choices_are_saved(app, window):
    page = open_on(app, window, "SPY")
    page._on_window("6M")
    for control in (page._log, page._percent, page._rsi):
        control.setChecked(True)
    page._averages[1][0].select.set_current("EMA")
    window.show_page("Dashboard")                      # hides the page, which saves it
    page.on_hide()
    from quant_hub.gui.pages.chart import ChartPage
    core = window._core
    again = ChartPage(window, core.workstation, core.tasks, core.state_store, list,
                      marks_of(core), core.drawings)
    again.on_show()
    wait_for(app, lambda: again.bars is not None)
    assert again.bars.symbol == "SPY" and again._window == "6M"
    assert again._log.isChecked() and again._percent.isChecked() and again._rsi.isChecked()
    assert not again._macd.isChecked()
    assert [line.name for line in again.chart._lines] == ["SMA 50", "EMA 200"]
    destroyed(app, again)


def test_a_saved_choice_that_is_not_one_falls_back(app, window):
    from quant_hub.gui.pages.chart import DEFAULT_AVERAGES, ChartPage, _saved_averages
    assert _saved_averages({}) == list(DEFAULT_AVERAGES)
    assert _saved_averages({"averages": [["EMA", "9"], ["WMA", "5"], ["SMA", "9999"]]}) == [
        ("EMA", 9), DEFAULT_AVERAGES[1], DEFAULT_AVERAGES[2]]
    core = window._core
    core.state_store.save("chart", {"window": "7W", "basis": "x", "averages": "no"})
    page = ChartPage(window, core.workstation, core.tasks, core.state_store, list,
                      marks_of(core), core.drawings)
    assert page._window == "1Y" and page._basis.current() == "Traded"
    destroyed(app, page)


# -------------------------------------------------------------- empty states

def test_an_empty_store_and_a_series_that_is_not_there(app, window, tmp_path, monkeypatch):
    page = window.show_page("Chart")
    page._on_series([])
    assert page._empty.isVisibleTo(page) and page.bars is None
    assert line(page) == " "
    page = open_on(app, window)
    page.select_series("ZZZZ")
    wait_for(app, lambda: "ZZZZ isn't stored" in line(page))
    assert page.bars.symbol == "MSFT"                  # what's shown stays

    def broken(*_args):
        raise OSError("disk I/O error")
    monkeypatch.setattr(window._core.workstation, "history", broken)
    page.select_series("SPY")
    wait_for(app, lambda: page._empty.isVisibleTo(page))
    assert page._empty._body.text() == "disk I/O error" and page.bars is None


# --------------------------------------------------------------------- links

def test_g_and_gp_open_the_page(window):
    for code in ("G", "GP"):
        window.show_page("Dashboard")
        window._top.search._commands[f"{code}: go to Chart"]()
        assert window._active == "Chart"


def test_chart_and_prices_open_each_other_on_the_same_series_and_basis(app, window):
    page = open_on(app, window, "MSFT", "Adjusted")
    page.open_prices()
    assert window._active == "Prices"
    prices = window._pages["Prices"]
    wait_for(app, lambda: prices.table is not None and prices.table.symbol == "MSFT")
    assert prices._basis.current() == "Adjusted" and prices._run.summary.basis.value == "adjusted"
    prices.select_series("MSFT", "Traded")
    wait_for(app, lambda: prices._run.summary.basis.value == "traded")
    prices.open_chart()
    assert window._active == "Chart"
    wait_for(app, lambda: page.bars.basis == "traded")
    assert page._basis.current() == "Traded"


@pytest.mark.parametrize("name", ["Chart", "Prices", "Return histogram", "Dashboard"])
def test_a_plain_ticker_opens_its_newest_source(app, window, name):
    """SPY's older IBKR bars opened, first by name, with Massive's stored to
    three weeks later. Picked by its own key, the other still opens."""
    window._core.store.insert_bars(InstrumentKey("SPY"), "ibkr", "1 day", frame(DAYS[:-15], 6, 5.0))
    page = window.show_page(name)
    chosen = ((lambda: page._symbol) if name == "Dashboard"
              else (lambda: page._run and page._run.summary.source))
    ask = page.select_symbol if name == "Dashboard" else page.select_series
    ask("SPY")
    wait_for(app, lambda: "massive" in (chosen() or ""))
    settle(app, 30)
    assert "massive" in chosen()
    ask("SPY · ibkr")
    wait_for(app, lambda: "ibkr" in chosen())


def test_the_dashboard_and_markets_open_a_symbol_in_chart(app, window):
    dash = window.show_page("Dashboard")
    wait_for(app, lambda: dash._symbol is not None)
    dash.select_symbol("SPY")
    dash.open_chart()
    page = window._pages["Chart"]
    wait_for(app, lambda: page.bars is not None and page.bars.symbol == "SPY")
    markets = window.show_page("Markets")
    markets._selected = "AAPL"
    markets._open_chart()
    assert window._active == "Chart"
    wait_for(app, lambda: page.bars.symbol == "AAPL")


# -------------------------------------------------- bars synced since, and links
NEW = trading_days(date(2026, 1, 1), date(2026, 1, 12))


def sync(window, symbol: str) -> None:
    window._core.store.insert_bars(InstrumentKey(symbol), "massive", "1 day", frame(NEW, 8))


@pytest.mark.parametrize("name", ["Chart", "Prices", "Return histogram"])
def test_bars_synced_since_show_on_the_next_visit_and_when_asked_for(app, window, name):
    """A sync on another page left these at the last date they'd listed, with
    nothing to say so, until the app was opened again."""
    page = window.show_page(name)
    wait_for(app, lambda: page._run is not None)
    page.select_series("AAPL")
    wait_for(app, lambda: page._run.summary.symbol == "AAPL")
    window.show_page("Dashboard")
    sync(window, "AAPL")
    window.show_page(name)
    wait_for(app, lambda: page._run.summary.last.date() == NEW[-1])
    sync(window, "SPY")
    page.select_series("SPY")                                # asked for, without leaving
    wait_for(app, lambda: page._run.summary.symbol == "SPY"
             and page._run.summary.last.date() == NEW[-1])
    before = page._run
    window.show_page("Dashboard")
    window.show_page(name)
    settle(app, 12)
    assert page._run is before                               # nothing new, nothing rebuilt


@pytest.mark.parametrize("name", ["Chart", "Prices", "Return histogram"])
def test_a_link_to_a_symbol_that_isnt_stored_never_shows_another(app, window, name):
    """World's double click on a fund with no bars opened Chart on AAPL, with
    AAPL's ordinary status."""
    window.show_page("Dashboard")
    page = window.show_page(name)
    page.select_series("EEM")
    wait_for(app, lambda: "EEM isn't stored" in said(page))
    settle(app, 12)
    assert page._run is None and "EEM isn't stored" in said(page)
    page.select_series("SPY")
    wait_for(app, lambda: page._run is not None and page._run.summary.symbol == "SPY")
    # from another page, with SPY drawn: what's shown stays, and the message too
    window.show_page("Dashboard")
    window.show_page(name).select_series("EEM")
    wait_for(app, lambda: "EEM isn't stored" in said(page))
    settle(app, 12)
    assert page._run.summary.symbol == "SPY"
    assert "EEM isn't stored" in said(page)


def test_the_dashboard_charts_a_symbol_synced_since_its_overview(app, window):
    dash = window.show_page("Dashboard")
    wait_for(app, lambda: dash._symbol is not None)
    settle(app, 30)                                          # no overview still on its way
    sync(window, "EEM")
    dash.select_symbol("EEM")                                # Ctrl+K, with the page in view
    wait_for(app, lambda: dash._symbol is not None and "EEM" in dash._symbol)


def test_the_last_of_two_links_wins(app, window):
    page = open_on(app, window, "MSFT")
    sync(window, "EEM")
    page.select_series("EEM")                                # not listed yet: it waits
    page.select_series("SPY")
    wait_for(app, lambda: page.bars.symbol == "SPY")
    settle(app, 30)
    assert page.bars.symbol == "SPY"


def test_a_length_put_right_draws_the_series_chosen_meanwhile(app, window):
    """With a bad length in the box, choosing AAPL left MSFT drawn under it, and
    putting the length right changed nothing."""
    page = open_on(app, window, "MSFT")
    _pick, bars = page._averages[0]
    bars.set_text("1")
    page.select_series("AAPL")
    settle(app)
    assert page.bars.symbol == "MSFT" and "Bars" in said(page)
    bars.set_text("50")
    page._on_averages()
    wait_for(app, lambda: page.bars.symbol == "AAPL")
    settle(app)
    # and on AAPL's own year, not on MSFT's slots
    assert page.chart.view == page.bars.window("1Y")


def test_leaving_before_the_list_arrives_keeps_the_saved_series(app, window):
    page = open_on(app, window, "SPY")
    page.on_hide()
    page._saved = window._core.state_store.load("chart")
    page._picker.set_items([], None)             # as it is before the list
    page.on_hide()
    assert "SPY" in window._core.state_store.load("chart")["series"]


def test_a_band_that_passes_zero_leaves_a_gap_on_a_log_axis(chart):
    """After a threefold day the lower band is below zero for weeks; on Log a
    straight line bridged them."""
    table = frame(DAYS)
    table.iloc[120:, :4] *= 4.0
    bars = chart_bars(PriceHistory("MSFT", "file", table, basis=PriceBasis.TRADED))
    band = bollinger(bars.close)
    low, high = (CandleLine(n, v) for n, v in (("Lower", band.lower),
                                                               ("Upper", band.upper)))
    assert (band.lower[np.isfinite(band.lower)] <= 0).any()
    chart.set_scale(True, False)
    chart.set_data(bars, (), (low, high), ())
    plot = chart._drawn[0].plot
    edge, whole = [i for i in plot.items if type(i) is pg.PlotCurveItem][:2]
    def pieces(item):
        return sum(len(p) > 1 for p in item.getPath().toSubpathPolygons())
    assert pieces(edge) == 2 and pieces(whole) == 1
    (fill,) = [i for i in plot.items if isinstance(i, pg.FillBetweenItem)]
    assert [pieces(c) for c in fill.curves] == [2, 2]


# -------------------------------------------------- the last close, and its room

def test_the_last_close_has_a_tag_in_the_axis_unit_and_a_line_at_its_level(app, chart):
    bars = draw(chart, frame(DAYS), "1Y")
    close = bars.close[-1]
    for log, percent in ((False, False), (True, False), (True, True)):
        chart.set_scale(log, percent)
        settle(app)
        box, axis = chart._drawn[0].plot.vb, chart._drawn[0].plot.getAxis("right")
        level = math.log(close) if log else close
        assert chart._last_line.value() == pytest.approx(level) and chart._last_line.isVisible()
        tag = chart._last_tag.sceneBoundingRect()
        assert tag.center().y() == pytest.approx(
            box.mapViewToScene(QPointF(0, level)).y(), abs=1.0)
        assert tag.left() >= box.sceneBoundingRect().right()           # no candle under it
        assert tag.right() <= axis.sceneBoundingRect().right()
        assert chart._last_tag.text == (f"{close / chart.base.close - 1:+,.2%}" if percent
                                        else f"{close:,.2f}")


@pytest.mark.parametrize(("last", "color"), [(1.01, PALETTE.good), (1.0, PALETTE.good),
                                             (0.99, PALETTE.critical)])
def test_the_last_close_is_colored_by_its_day(chart, last, color):
    table = frame(DAYS[:60])
    table.iloc[-1, :4] = table["close"].iloc[-2] * last
    draw(chart, table)
    assert chart._last_line.pen.color().name() == color
    assert chart._last_tag._fill.name() == color


def test_a_last_close_out_of_view_shows_no_tag_and_squeezes_nothing(app, chart):
    table = frame(DAYS)
    table.iloc[-1, :4] *= 3.0                          # far over last year's prices
    bars = draw(chart, table)
    chart.show_slots(0, 100)
    assert not chart._last_line.isVisible() and not chart._last_tag.isVisible()
    assert y_range(chart)[1] < bars.close[-1]
    chart.show_slots(*bars.window("1Y"))
    assert chart._last_line.isVisible() and chart._last_tag.isVisible()


def test_a_little_room_is_left_after_the_last_session_only(app, chart):
    bars = draw(chart, frame(DAYS), "1Y")
    n = len(bars.days)
    for window in ("1M", "1Y", "All"):
        chart.show_slots(*bars.window(window))
        left, right = chart._edges
        assert right - (n - 0.5) == pytest.approx(0.03 * (right - left))
        assert chart.view == bars.window(window)       # and the window is still whole
    chart.show_slots(100, 200)
    assert chart._edges == (99.5, 200.5)
    # The pointer in the room reads the last bar.
    chart.show_slots(*bars.window("1M"))
    edge = chart._drawn[0].plot.vb.sceneBoundingRect().right()
    move(app, chart, QPoint(int(edge) - 3, 200))
    assert f"{bars.days[-1]:%b %d, %Y}" in chart._readout.text()


def test_the_tags_text_is_readable():
    from test_guide_viewer import contrast
    assert contrast(PALETTE.tag_ink, PALETTE.good) >= 4.5
    assert contrast(PALETTE.tag_ink, PALETTE.critical) >= 4.5


# --------------------------------------------------------------- the toolbar

def test_the_windows_fold_into_a_menu_when_the_toolbar_is_narrow(app, window):
    page = open_on(app, window)
    bar = page._windows.parentWidget()
    wide, narrow = bar.needed(0), bar.needed(1)
    assert narrow < wide and bar.minimumSizeHint().width() == narrow     # folded or not
    for width, folded in ((wide + 200, False), (wide - 1, True), (wide, False)):
        bar.setMaximumWidth(width)
        bar.setMinimumWidth(width)
        settle(app)
        assert page._windows.folded is folded and bar.minimumSizeHint().width() == narrow
        assert not folded or all(c.geometry().right() <= width for c in bar._controls)
    page._on_window("1Y")
    bar.setMaximumWidth(wide - 1)
    bar.setMinimumWidth(narrow)
    settle(app)
    page._windows._select._menu.actions()[0].trigger()                  # 1M, from the menu
    assert page.chart.view == page.bars.window("1M")
    bar.setMaximumWidth(wide + 50)
    bar.setMinimumWidth(wide + 50)
    settle(app)
    buttons = page._windows._buttons._buttons
    assert buttons["1M"].isChecked()                                    # both say the same
    QTest.mouseClick(buttons["6M"], Qt.LeftButton)
    assert page.chart.view == page.bars.window("6M") and page._windows._select.current() == "6M"


def test_a_length_typed_in_the_indicators_menu_counts_when_it_closes(app, window):
    page = open_on(app, window)
    assert page._indicators._label.text() == "Indicators 2"
    QTest.mouseClick(page._indicators, Qt.LeftButton)
    settle(app)
    menu, (_pick, bars) = page._indicators.menu(), page._averages[0]
    assert menu.isVisible() and bars.edit.isVisible()
    bars.edit.setFocus()
    bars.edit.selectAll()
    QTest.keyClicks(bars.edit, "30")
    menu.close()
    wait_for(app, lambda: page.chart._lines[0].name == "SMA 30")
    page._rsi.setChecked(True)
    assert page._indicators._label.text() == "Indicators 3"


# ------------------------------------------------------------- the watchlist

def watching(app, window, names=("MSFT", "SPY", "AAPL", "ZZZZ")):
    """The page with ``names`` on Markets' watchlist and the list open."""
    window._core.state_store.save("markets", {"symbols": list(names)})
    page = open_on(app, window)
    if page._watch.isHidden():
        QTest.mouseClick(page._watch_button, Qt.LeftButton)
    wait_for(app, lambda: len(page._quotes) and not page._reading)
    settle(app)
    return page


def cells(page) -> list[list[str]]:
    table = page._watch._table
    return [[table.item(r, c).text() for c in range(3)] for r in range(table.rowCount())]


def test_the_watchlist_is_markets_with_each_last_stored_close(app, window):
    page = watching(app, window)
    expected = []
    for symbol, table in (("MSFT", frame(DAYS).drop(MISSING)), ("SPY", frame(DAYS, 6, 5.0)),
                          ("AAPL", frame(DAYS[-84:], 7))):
        close = table["close"].to_numpy()
        expected.append([symbol, f"{close[-1]:,.2f}", f"{close[-1] / close[-2] - 1:+.2%}"])
    assert cells(page) == [*expected, ["ZZZZ", "—", "—"]]
    table = page._watch._table
    assert table.item(3, 0).foreground().color().name() == PALETTE.muted
    assert table.item(3, 0).toolTip() == "No stored daily bars"
    assert table.item(0, 0).foreground().color().name() == PALETTE.text
    assert page._watch.current() == "MSFT"
    page._basis.set_current("Adjusted")                # its closes stay as quoted
    wait_for(app, lambda: page.bars.basis == "adjusted")
    assert cells(page)[0] == expected[0]


def test_with_no_watchlist_it_lists_what_is_stored(app, window):
    window._core.store.insert_bars(InstrumentKey("SPY"), "ibkr", "1 day",
                                   frame(DAYS[:-15], 6, 5.0))
    page = watching(app, window, ())
    assert page._watch._table.horizontalHeaderItem(0).text() == "Stored"
    assert page._watch.names == ["AAPL", "MSFT", "SPY"]             # a symbol once
    page.select_series("SPY · ibkr")
    wait_for(app, lambda: page.bars.source == "ibkr")
    assert page._watch.current() is None               # its row is the newest source's


@pytest.mark.parametrize("focus", ["list", "chart"])
def test_the_arrows_step_through_the_watchlist(app, window, focus):
    page = watching(app, window)
    window.activateWindow()
    table = page._watch._table
    if focus == "list":
        QTest.mouseClick(table.viewport(), Qt.LeftButton, pos=table.visualItemRect(
            table.item(1, 0)).center())
        wait_for(app, lambda: page.bars.symbol == "SPY")
    else:                                              # a click on the candles
        QTest.mouseClick(viewport(page.chart), Qt.LeftButton,
                         pos=at(page.chart, sum(page.chart.view) / 2))
    assert app.focusWidget() is table
    start = page._watch.names.index(page._watch.current())
    QTest.keyClick(app.focusWidget(), Qt.Key_Down)
    name = page._watch.names[start + 1]
    wait_for(app, lambda: page.bars.symbol == name)
    assert page._picker.current() == name and page._watch.current() == name
    QTest.keyClick(app.focusWidget(), Qt.Key_Up)
    wait_for(app, lambda: page.bars.symbol == page._watch.names[start])


def test_a_held_arrow_draws_only_the_last_name(app, window, monkeypatch):
    page = watching(app, window, ("MSFT", "SPY", "AAPL", "MSFT2", "SPY2", "AAPL2"))
    for name in ("MSFT", "SPY", "AAPL"):
        window._core.store.insert_bars(InstrumentKey(name + "2"), "massive", "1 day",
                                       frame(DAYS, len(name)))
    page.refresh()
    wait_for(app, lambda: all(page._named.values()) and not page._reading)
    settle(app)
    read, drawn, lists = [], [], []
    work = window._core.workstation
    history, listed = work.history, work.stored_series
    monkeypatch.setattr(work, "history", lambda s, w: read.append(s.symbol) or history(s, w))
    monkeypatch.setattr(work, "stored_series", lambda *a: lists.append(a) or listed(*a))
    show = page.chart.set_data
    monkeypatch.setattr(page.chart, "set_data",
                        lambda bars, *a: drawn.append(bars.symbol) or show(bars, *a))
    page._watch.setFocus()
    for _ in range(5):                                 # faster than one can be read
        QTest.keyClick(page._watch._table, Qt.Key_Down)
    wait_for(app, lambda: not page._reading)
    settle(app)
    assert drawn == ["AAPL2"] and page.bars.symbol == "AAPL2"
    assert read == ["SPY", "AAPL2"]                    # the first, wasted, and the last
    assert lists == []                                 # and the store isn't listed again


def test_a_name_with_no_bars_says_so_and_the_next_one_draws(app, window):
    page = watching(app, window, ("MSFT", "ZZZZ", "SPY"))
    page._watch.setFocus()
    QTest.keyClick(page._watch._table, Qt.Key_Down)
    settle(app)
    assert line(page).startswith("ZZZZ isn't stored: sync it on the Regression page · MSFT")
    assert page.bars.symbol == "MSFT" and page._watch.current() == "ZZZZ"
    QTest.keyClick(page._watch._table, Qt.Key_Down)
    wait_for(app, lambda: page.bars.symbol == "SPY")
    assert line(page).startswith("SPY") and page._facts_line.property("role") == "muted"


def test_a_name_with_no_bars_stays_said_when_an_earlier_read_ends(app, window):
    page = watching(app, window, ("MSFT", "SPY", "ZZZZ"))
    for _ in range(2):                                 # SPY is still being read
        QTest.keyClick(page._watch._table, Qt.Key_Down)
    assert page._reading
    wait_for(app, lambda: page.bars.symbol == "SPY")
    settle(app)
    assert line(page).startswith("ZZZZ isn't stored") and page._watch.current() == "ZZZZ"


def test_a_failed_read_does_not_stop_the_next(app, window, monkeypatch):
    page = open_on(app, window)
    work, history = window._core.workstation, window._core.workstation.history

    def broken(summary, window_):
        if summary.symbol == "SPY":
            raise OSError("disk I/O error")
        return history(summary, window_)
    monkeypatch.setattr(work, "history", broken)
    page.select_series("SPY")
    page.select_series("AAPL")                         # asked while SPY's fails
    wait_for(app, lambda: page.bars is not None and page.bars.symbol == "AAPL")
    settle(app)
    assert page._stack.currentWidget() is page.chart


def test_the_watchlist_opens_by_the_width_until_its_button_is_pressed(app, window):
    page = open_on(app, window)
    assert page._watch.isHidden() and not page._watch_button.isChecked()      # 1280
    assert page._quotes == {}                          # folded, it reads nothing
    for width, shown in ((1600, True), (1599, False), (1700, True)):
        window.resize(width, 900)
        settle(app)
        assert page._watch.isVisibleTo(page) is shown
        assert page._watch_button.isChecked() is shown
    QTest.mouseClick(page._watch_button, Qt.LeftButton)
    window.resize(1800, 900)
    settle(app)
    assert page._watch.isHidden()                      # the choice is kept
    page.on_hide()
    from quant_hub.gui.pages.chart import ChartPage
    core = window._core
    again = ChartPage(window, core.workstation, core.tasks, core.state_store, list,
                      marks_of(core), core.drawings)
    again.resize(1900, 900)
    again.show()
    again.on_show()
    settle(app)
    assert again._watch.isHidden()
    destroyed(app, again)


def test_bars_synced_since_change_the_watchlists_closes(app, window):
    page = watching(app, window)
    before = cells(page)
    window.show_page("Dashboard")
    sync(window, "SPY")
    window.show_page("Chart")
    wait_for(app, lambda: cells(page)[1] != before[1] and cells(page)[1][1] != "—")
    assert cells(page)[1][1] == f"{frame(NEW, 8)['close'].iloc[-1]:,.2f}"
    assert cells(page)[0] == before[0]


def test_new_rows_keep_the_name_selected_and_choose_nothing(app, window):
    page = watching(app, window)
    chosen = []
    page._watch.chosen.connect(chosen.append)
    page._watch.set_rows([SymbolRow("SPY", 1.0, 0.0), SymbolRow("MSFT", 2.0, float("nan"))])
    assert page._watch.current() == "MSFT" and chosen == []
    assert cells(page) == [["SPY", "1.00", "+0.00%"], ["MSFT", "2.00", "—"]]
    page._watch.set_rows([SymbolRow("SPY")])
    assert page._watch.current() is None and chosen == []


# -------------------------------------------------------- your marks (D202)
# Beside the last close of a year's view, at 966 x 640, with made-up trades.

def bought(day, shares: float, paid: float, symbol: str = "MSFT") -> Transaction:
    kind = Kind.BUY if shares > 0 else Kind.SELL
    return Transaction(day, kind, -shares * paid, "SECRET-1234", symbol, shares, paid)


def watched(text: str, day) -> Alert:
    return Alert(parse(text), datetime.combine(day, datetime.min.time()), "my own reason")


def marked(chart: CandleChart, records: MarkRecords, window: str | None = None):
    """The made-up year with ``records`` on it."""
    bars = draw(chart, frame(DAYS), window or "1Y")
    chart.set_marks(chart_marks(bars, records))
    return bars


def pixel(chart: CandleChart, slot: float, y: float, down: int = 0) -> str:
    """The color ``down`` pixels below the price ``y`` at ``slot``."""
    box = chart._drawn[0].plot.vb
    pos = chart._canvas.mapFromScene(box.mapViewToScene(QPointF(slot, y)))
    return viewport(chart).grab().toImage().pixelColor(pos.x(), pos.y() + down).name()


@pytest.mark.parametrize("log", [False, True])
def test_a_buy_points_up_under_its_low_and_a_sell_down_over_its_high(app, chart, log):
    k = len(DAYS) - 40
    chart.set_scale(log, False)
    bars = marked(chart, MarkRecords(trades=(bought(DAYS[k], 10, 100.0),
                                             bought(DAYS[k + 9], -10, 100.0))))
    settle(app)
    ink = PALETTE.trade
    drawn = math.log if log else float
    day = bars.candles[DAY]
    low, high = drawn(day.low[k]), drawn(day.high[k + 9])
    assert pixel(chart, k, low, 9) == ink and pixel(chart, k, low, 2) != ink
    assert pixel(chart, k + 9, high, -9) == ink and pixel(chart, k + 9, high, -2) != ink
    chart.set_marks(ChartMarks())
    assert pixel(chart, k, low, 9) != ink


def test_the_candles_make_room_for_the_marks_and_never_for_an_alert(app, chart):
    k = len(DAYS) - 40
    close = marked(chart, MarkRecords()).close[-1]
    plain = y_range(chart)
    chart.set_marks(chart_marks(chart._bars, MarkRecords(alerts=(
        watched(f"MSFT close >= {close * 9:.0f}", DAYS[k]),))))
    assert y_range(chart) == plain
    lowest = int(np.argmin(chart._bars.candles[DAY].low[chart.view[0]:])) + chart.view[0]
    chart.resize(966, 420)                              # small enough for the room to matter
    settle(app)
    marked(chart, MarkRecords(
        trades=(bought(DAYS[lowest], 1, 100.0), bought(DAYS[lowest], 1, 100.0)),
        dividends=(DividendRecord("a", DAYS[lowest], 0.5, 0.5),)))
    settle(app)
    box, layer = chart._drawn[0].plot.vb, chart._layer
    low = float(chart._bars.candles[DAY].low[lowest])
    under = box.height() - layer._down(low)             # pixels from the low to the bottom
    assert under >= 4 + 7 + 10 + 15                     # a triangle, its count, a badge


def test_pointing_at_a_candle_says_its_marks_and_dashes_your_price(app, chart):
    k = len(DAYS) - 40
    bars = marked(chart, MarkRecords(dividends=(DividendRecord("a", DAYS[k], 0.83, 0.83),)))
    paid = round(float(bars.candles[DAY].low[k]) * 1.004, 2)
    chart.set_marks(chart_marks(bars, MarkRecords(
        trades=(bought(DAYS[k], 10, paid),),
        dividends=(DividendRecord("a", DAYS[k], 0.83, 0.83),))))
    move(app, chart, at(chart, k))
    text = chart._readout.text()
    assert f"bought 10 at {paid:,.2f}" in text and "dividend $0.83" in text
    assert text.index("bought") < text.index("dividend") < (
        text.index("Vol") if "Vol" in text else len(text))
    assert "SECRET" not in text
    assert pixel(chart, k + 0.9, paid) == PALETTE.trade         # past the candle's body
    move(app, chart, at(chart, k + 5))
    assert "bought" not in chart._readout.text()
    assert pixel(chart, k + 0.9, paid) != PALETTE.trade


def test_a_mark_on_a_day_with_no_bar_is_said_too(app, chart):
    k = DAYS.index(MISSING.date())
    bars = draw(chart, frame(DAYS).drop(MISSING), "1Y")
    chart.set_marks(chart_marks(bars, MarkRecords(
        dividends=(DividendRecord("a", DAYS[k], 0.83, 0.83),))))
    move(app, chart, at(chart, k))
    assert "no stored bar" in chart._readout.text() and "dividend $0.83" in chart._readout.text()


@pytest.mark.parametrize(("log", "percent"), [(False, False), (True, True)])
def test_an_alert_is_a_line_from_its_day_with_its_level_on_the_axis(app, chart, log, percent):
    k = len(DAYS) - 60
    bars = marked(chart, MarkRecords())
    level = round(float(bars.close[-60:].min()) * 1.01, 2)
    chart.set_scale(log, percent)
    chart.set_marks(chart_marks(bars, MarkRecords(
        alerts=(watched(f"MSFT close <= {level}", DAYS[k]),))))
    settle(app)
    y = math.log(level) if log else level
    # Dashed: some of the pixels along it, and none of them before it was set.
    after = {pixel(chart, s, y) for s in np.linspace(k + 1, len(DAYS) + 3, 40)}
    before = {pixel(chart, s, y) for s in np.linspace(chart.view[0], k - 1, 40)}
    assert PALETTE.alert in after and PALETTE.alert not in before
    tag, = chart._layer.tags
    assert tag.text == (f"{level / chart.base.close - 1:+,.2%}" if percent else f"{level:,.2f}")
    box = chart._drawn[0].plot.vb
    assert tag.sceneBoundingRect().center().y() == pytest.approx(
        box.mapViewToScene(QPointF(0, y)).y(), abs=1.0)


def test_pointing_at_an_alert_says_it(app, chart):
    k = len(DAYS) - 60
    bars = marked(chart, MarkRecords())
    level = round(float(bars.close[-60:].min()) * 1.01, 2)
    chart.set_marks(chart_marks(bars, MarkRecords(
        alerts=(watched(f"MSFT close <= {level}", DAYS[k]),))))
    box = chart._drawn[0].plot.vb
    rect = box.sceneBoundingRect()
    share = (box.mapViewToScene(QPointF(0, level)).y() - rect.top()) / rect.height()
    move(app, chart, at(chart, k + 20, 0, share))
    text = chart._readout.text()
    assert f"your alert: closes at or below {level:g}, set {DAYS[k]:%b %d, %Y}" in text
    assert "my own reason" not in text
    for slot, pane, height in ((k + 20, 0, share + 0.1), (k - 20, 0, share), (k + 20, 1, 0.5)):
        move(app, chart, at(chart, slot, pane, height))
        assert "your alert" not in chart._readout.text()


def test_levels_out_of_view_are_an_arrow_at_that_edge(app, chart):
    bars = marked(chart, MarkRecords())
    close, k = bars.close[-1], len(DAYS) - 60
    far = [watched(f"MSFT close >= {close * m:.0f}", DAYS[k]) for m in (3, 4)]
    under = watched(f"MSFT close <= {close * 0.2:.0f}", DAYS[k])
    chart.set_marks(chart_marks(bars, MarkRecords(alerts=(far[0], under))))
    assert [t.text for t in chart._layer.tags] == [f"▲ {round(close * 3):,}.00",
                                                   f"▼ {round(close * 0.2):,}.00"]
    chart.set_marks(chart_marks(bars, MarkRecords(alerts=tuple(far))))
    tag, = chart._layer.tags
    assert tag.text == "▲ 2 alerts"
    axis = chart._drawn[0].plot.getAxis("right").sceneBoundingRect()
    assert axis.top() - 1 <= tag.sceneBoundingRect().top() <= axis.top() + 1


def test_the_axis_tags_do_not_cover_each_other(app, chart):
    bars = marked(chart, MarkRecords())
    close, k = bars.close[-1], len(DAYS) - 60
    chart.set_marks(chart_marks(bars, MarkRecords(alerts=tuple(
        watched(f"MSFT close <= {close * m:.2f}", DAYS[k])
        for m in (0.985, 0.995, 0.999, 1.001, 9.0)))))
    settle(app)
    tops = sorted(t.sceneBoundingRect().top() for t in (*chart._layer.tags, chart._last_tag))
    assert len(tops) == 6 and np.diff(tops).min() >= chart._last_tag.HEIGHT - 0.01


@pytest.mark.parametrize(("y", "taken", "at"), [
    (50, [], 50), (50, [50], 40), (50, [55], 45), (50, [44, 64], 54), (2, [], 2),
    (4, [5], 15), (15, [5, 15, 25], 15)])                 # the last: a full axis
def test_a_tag_takes_the_nearest_free_place(y, taken, at):
    from quant_hub.gui.candle_marks import clear_of
    assert clear_of(y, taken, 10, 30 if len(taken) == 3 else 100) == at


def test_badges_that_would_touch_are_ticks_and_letters_again_up_close(app, chart):
    monthly = tuple(DividendRecord(str(k), DAYS[k], 0.5, 0.5) for k in range(5, len(DAYS), 8))
    marked(chart, MarkRecords(dividends=monthly), "All")
    assert chart._layer._ticks == {0}
    chart.show_slots(len(DAYS) - 60, len(DAYS) - 1)
    assert chart._layer._ticks == set()


def test_the_mouse_reaches_the_chart_through_the_marks(app, chart):
    k = len(DAYS) - 40
    bars = marked(chart, MarkRecords(trades=(bought(DAYS[k], 10, 100.0),)))
    low = float(bars.candles[DAY].low[k])
    rect = chart._drawn[0].plot.vb.sceneBoundingRect()
    share = (chart._drawn[0].plot.vb.mapViewToScene(QPointF(0, low)).y() + 8
             - rect.top()) / rect.height()
    width = chart.view[1] - chart.view[0]
    assert wheel(app, chart, at(chart, k, 0, share)) and chart.view[1] - chart.view[0] < width
    first = chart.view[0]
    start = at(chart, k, 0, share)
    drag(app, chart, start, start + QPoint(80, 0))
    assert chart.view[0] < first


# ------------------------------------------------- the marks on the page

@pytest.fixture
def with_marks(window):
    """MSFT with a trade, an option trade, an alert and a dividend stored."""
    core, k = window._core, len(DAYS) - 40
    close = float(frame(DAYS)["close"].iloc[k])
    call = Transaction(DAYS[k], Kind.BUY, -200.0, "SECRET-1234", "MSFT CALL", 1, 2.0,
                       option=OptionContract("MSFT", "call", 100.0, DAYS[-1]))
    core.activity._store.save(ActivityFile((bought(DAYS[k], 10, round(close, 2)), call),
                                           "Generic", "made-up.csv"))
    core.alerts._store.add(watched(f"MSFT close <= {close:.2f}", DAYS[k]))
    core.corporate._store.save_dividends(
        "massive", "MSFT", [DividendRecord("a", DAYS[k + 5], 0.83, 0.83)],
        datetime(2026, 1, 2), DAYS[0])
    return window


def shapes(page) -> tuple[list[str], int]:
    marks = page.chart._marks
    return [m.shape for m in marks.marks], len(marks.alerts)


def test_the_page_draws_what_is_stored_and_counts_what_it_does_not(app, with_marks):
    page = open_on(app, with_marks)
    assert shapes(page) == (["buy", "dividend"], 1)
    assert "1 option trade not drawn" in line(page) and "SECRET" not in line(page)
    page._on_window("1M")                                # the option trade is before it
    assert "option" not in line(page)
    page = open_on(app, with_marks, "SPY")
    assert shapes(page) == ([], 0)


def test_adjusted_candles_scale_the_levels_by_the_stored_ratio(app, with_marks):
    traded = open_on(app, with_marks).chart._marks
    page = open_on(app, with_marks, "MSFT", "Adjusted")
    assert page.bars.basis == "adjusted"
    marks = page.chart._marks
    assert marks.alerts[0].levels == pytest.approx(traded.alerts[0].levels * 0.97)
    assert marks.marks[0].level == pytest.approx(traded.marks[0].level * 0.97)
    assert "as traded" not in line(page)


def test_adjusted_prices_alone_say_the_levels_are_not_scaled(app, with_marks):
    core = with_marks._core
    core.store.insert_bars(InstrumentKey("ONLY"), "massive", "1 day", frame(DAYS),
                           PriceBasis.ADJUSTED)
    page = open_on(app, with_marks, "ONLY")
    assert "as traded" not in line(page)                 # nothing of yours on it
    core.alerts._store.add(watched("ONLY close <= 90", DAYS[-30]))
    page.refresh()
    wait_for(app, lambda: shapes(page)[1] == 1)
    assert "your levels are as traded, on adjusted candles" in line(page)


def test_the_marks_menu_turns_each_kind_off_and_says_why_one_is_empty(app, with_marks):
    page = open_on(app, with_marks)
    view = page.chart.view
    assert page._marks_button._label.text() == "Marks 4"
    QTest.mouseClick(page._marks_button, Qt.LeftButton)
    settle(app)
    menu = page._marks_button.menu()
    assert menu.isVisible()
    notes = {kind: note.text() for kind, (_c, note) in page._marks.items() if not note.isHidden()}
    assert notes == {"results": "No filings stored: fetch them on Filings",
                     "dividends": "No splits stored: Fetch latest on Movers"}
    QTest.mouseClick(page._marks["trades"][0], Qt.LeftButton)
    QTest.mouseClick(page._marks["alerts"][0], Qt.LeftButton)
    settle(app)
    assert menu.isVisible()                              # it stays open to choose more
    assert shapes(page) == (["dividend"], 0) and page.chart.view == view
    assert page._marks_button._label.text() == "Marks 2" and "option" not in line(page)
    menu.close()
    page.on_hide()
    from quant_hub.gui.pages.chart import ChartPage
    core = with_marks._core
    again = ChartPage(with_marks, core.workstation, core.tasks, core.state_store, list,
                      marks_of(core), core.drawings)
    assert again._kinds() == ["results", "dividends"]
    destroyed(app, again)


def test_an_alert_set_on_another_page_shows_on_the_way_back(app, with_marks):
    page = open_on(app, with_marks)
    wheel(app, page.chart, at(page.chart, sum(page.chart.view) / 2), 3)
    run, view = page._run, page.chart.view
    with_marks.show_page("Dashboard")
    with_marks._core.alerts._store.add(watched("MSFT touch >= 120", DAYS[-20]))
    with_marks.show_page("Chart")
    wait_for(app, lambda: shapes(page)[1] == 2)
    assert page._run is run and page.chart.view == view  # nothing else is read or moved


def test_marks_that_fail_never_cost_the_chart(app, with_marks, monkeypatch, caplog):
    page = with_marks.show_page("Chart")

    def broken(symbol: str) -> None:
        raise RuntimeError("no such table")
    monkeypatch.setattr(page._marks_service, "read", broken)
    page = open_on(app, with_marks)
    assert page.bars.symbol == "MSFT" and shapes(page) == ([], 0)
    assert page._marks["trades"][1].text() == "Couldn't be placed: no such table"


def test_the_next_results_day_is_under_the_chart(app, with_marks, monkeypatch):
    from types import SimpleNamespace
    page = with_marks.show_page("Chart")
    core, asked = with_marks._core, date.today() - timedelta(days=354)
    accepted = f"{asked}T15:00:00.000Z"
    filing = Filing("a", "8-K", str(asked), "", accepted, "2.02", "", "", 0, False)
    monkeypatch.setattr(core.fundamentals, "filings",
                        lambda ticker, refresh: SimpleNamespace(filings=(filing,)))
    page = open_on(app, with_marks)
    coming = asked + timedelta(days=364)
    assert f" · next results about {coming:%b %d} (an estimate) · " in line(page)
    core.state_store.save("earnings", {"announced": {
        "MSFT": {"date": str(date.today() + timedelta(days=5)), "session": "after the close"}}})
    page.refresh()
    wait_for(app, lambda: ", after the close" in line(page))
    page._marks["results"][0].setChecked(False)
    assert "next results" not in line(page)
