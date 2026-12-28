"""The Chart page (G, D183) and the candle chart it draws on: which candles
show, the refit after a zoom or a pan, the axes' round labels, the readout
under a real mouse, and the page's words, choices and links.

Sizes are set and no text is measured, so the runner's missing Windows fonts
change nothing."""

from __future__ import annotations

import math
import os
import sys
import time
from datetime import date

import numpy as np
import pandas as pd
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

import pyqtgraph as pg  # noqa: E402
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent, QWheelEvent  # noqa: E402
from PySide6.QtWidgets import QApplication, QScrollArea  # noqa: E402

from quant_hub.app import create_app  # noqa: E402
from quant_hub.config import AppConfig  # noqa: E402
from quant_hub.data.chart_bars import DAY, MONTH, WEEK, chart_bars  # noqa: E402
from quant_hub.data.indicators import bollinger, macd, rsi, sma  # noqa: E402
from quant_hub.data.price_table import price_table  # noqa: E402
from quant_hub.data.trading_calendar import trading_days  # noqa: E402
from quant_hub.data.types import PriceBasis, PriceHistory  # noqa: E402
from quant_hub.gui.candles import CandleChart, CandleLine, CandlePane, level_ticks  # noqa: E402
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
    assert right - left == pytest.approx(0.8 * (last - first + 1))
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
    assert last - first == pytest.approx(home[1] - home[0], abs=1)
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
             and "Reading" not in page._header._status.full_text())
    settle(app)
    return page


def subtitle(page) -> str:
    return page._card.subtitle.full_text()


def test_the_page_opens_on_a_year_of_traded_prices_with_two_averages(app, window):
    page = open_on(app, window)
    assert page.bars.basis == "traded" and page.chart.view == page.bars.window("1Y")
    assert [line.name for line in page.chart._lines] == ["SMA 50", "SMA 200"]
    assert page.chart._panes == [] and page.chart._band is None
    # The averages use the whole store, so they cover the year's first day.
    end = page.bars.stored(page.chart.view[0])
    assert np.isfinite(page.chart._lines[1].values[end])
    close = page.bars.close
    assert page._header._status.full_text() == (
        f"MSFT {close[-1]:,.2f} · {close[-1] / close[-2] - 1:+.2%} · Dec 31, 2025")
    assert subtitle(page) == ("MSFT · MASSIVE · traded · Jan 02, 2025 – Dec 31, 2025 · "
                              "stored daily bars, not live")
    assert page._notes.full_text() == "1 trading day with no stored bar"


def test_the_wheel_over_the_chart_leaves_the_page_where_it_is(app, window):
    page = open_on(app, window)
    window.resize(1280, 700)
    settle(app)
    bar = page.findChild(QScrollArea).verticalScrollBar()
    assert bar.maximum() > 0
    bar.setValue(40)
    settle(app)
    before = page.chart.view
    middle = at(page.chart, sum(before) / 2)
    for _ in range(25):                                # on past the closest zoom
        assert wheel(app, page.chart, middle)
    assert bar.value() == 40 and page.chart.view != before


def test_the_percent_base_is_the_one_prices_counts_from(app, window):
    page = open_on(app, window)
    page._percent.setChecked(True)
    page._on_window("1M")
    history = PriceHistory("MSFT", "massive", frame(DAYS).drop(MISSING), basis=PriceBasis.TRADED)
    summary = price_table(history, "1M").summary
    base, close = page.chart.base, page.bars.close[-1]
    assert close / base.close - 1 == pytest.approx(summary.change_pct)
    assert (f" · % from {base.close:,.2f} on {base.day:%b %d, %Y}, dividends left out · "
            in subtitle(page))
    page._on_window("All")                             # nothing stored before it
    assert "% from the first close, " in subtitle(page) and "weekly candles" in subtitle(page)


def test_adjusted_and_the_basis_that_is_not_stored(app, window):
    page = open_on(app, window, "MSFT", "Adjusted")
    assert page.bars.basis == "adjusted"
    page._percent.setChecked(True)
    assert "dividends counted" in subtitle(page)
    page = open_on(app, window, "SPY")
    assert page.bars.basis == "traded" and subtitle(page).startswith(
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
    token = page._token
    bars.edit.editingFinished.emit()                   # leaving the field, nothing changed
    assert page._token == token


@pytest.mark.parametrize("typed", ["1", "401", "2.5", "x", ""])
def test_a_length_that_is_not_one_says_so_and_changes_nothing(app, window, typed):
    page = open_on(app, window)
    _pick, bars = page._averages[0]
    bars.edit.setText(typed)
    bars.edit.editingFinished.emit()
    settle(app)
    assert page._header._status.full_text().startswith("Bars must be")
    assert [line.name for line in page.chart._lines] == ["SMA 50", "SMA 200"]


def test_a_line_that_cannot_start_says_why(app, window):
    page = open_on(app, window, "AAPL")                # 84 bars
    first = page.bars.days[49]
    assert page._notes.full_text() == (f"SMA 50 from {first:%b %d, %Y} · "
                                       "SMA 200 needs 200 bars; 84 stored")
    page._macd.setChecked(True)
    assert "MACD from " in page._notes.full_text()


def test_an_unadjusted_split_is_named_while_it_is_in_view(app, window):
    days = DAYS[-200:]
    table = frame(days, 8)
    halved = table.copy()
    halved.iloc[150:, :4] /= 2.0
    window._core.store.insert_bars(InstrumentKey("OLD"), "ibkr", "1 day", halved)
    page = open_on(app, window, "OLD")
    day = pd.Timestamp(days[150])
    assert page._notes.full_text().startswith("split-sized gap ×0.5")
    assert f"on {day:%b %d, %Y} (2:1): averages across it mislead" in page._notes.full_text()
    page._on_window("1M")
    assert "split" not in page._notes.full_text()


def test_closes_alone_say_they_are_a_line(app, window):
    window._core.store.insert_bars(InstrumentKey("CSV"), "file", "1 day",
                                   frame(DAYS)[["close"]])
    page = open_on(app, window, "CSV")
    assert "closes only, so a line" in page._notes.full_text()


def test_a_newer_choice_replaces_an_older_answer(app, window):
    page = open_on(app, window)
    page.select_series("SPY")
    page.select_series("AAPL")
    wait_for(app, lambda: page.bars.symbol == "AAPL")
    for _ in range(20):
        settle(app)
        time.sleep(0.005)
    assert page.bars.symbol == "AAPL" and page._header._status.full_text().startswith("AAPL ")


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
    again = ChartPage(window, core.workstation, core.tasks, core.state_store)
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
    page = ChartPage(window, core.workstation, core.tasks, core.state_store)
    assert page._window == "1Y" and page._basis.current() == "Traded"
    destroyed(app, page)


# -------------------------------------------------------------- empty states

def test_an_empty_store_and_a_series_that_is_not_there(app, window, tmp_path, monkeypatch):
    page = window.show_page("Chart")
    page._on_series([])
    assert page._empty.isVisibleTo(page) and page.bars is None
    assert subtitle(page) == "Stored daily bars · not live"
    page = open_on(app, window)
    page.select_series("ZZZZ")
    wait_for(app, lambda: "ZZZZ isn't stored" in page._header._status.full_text())
    assert page.bars.symbol == "MSFT"                  # what's shown stays

    def broken(*_args):
        raise OSError("disk I/O error")
    monkeypatch.setattr(window._core.workstation, "history", broken)
    page.select_series("SPY")
    wait_for(app, lambda: page._empty.isVisibleTo(page))
    assert page._header._status.full_text() == "disk I/O error" and page.bars is None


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
    wait_for(app, lambda: "EEM isn't stored" in page._header._status.full_text())
    settle(app, 12)
    assert page._run is None and "EEM isn't stored" in page._header._status.full_text()
    page.select_series("SPY")
    wait_for(app, lambda: page._run is not None and page._run.summary.symbol == "SPY")
    # from another page, with SPY drawn: what's shown stays, and the message too
    window.show_page("Dashboard")
    window.show_page(name).select_series("EEM")
    wait_for(app, lambda: "EEM isn't stored" in page._header._status.full_text())
    settle(app, 12)
    assert page._run.summary.symbol == "SPY"
    assert "EEM isn't stored" in page._header._status.full_text()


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
    assert page.bars.symbol == "MSFT" and "Bars" in page._header._status.full_text()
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
    page._series_field.select.set_items([], None)             # as it is before the list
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
