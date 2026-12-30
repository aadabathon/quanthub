"""Prices and the Dashboard draw a bar that was stored again with a new close.

Today's bar synced before the close and again after it keeps the series' dates
and its number of bars, so neither can say that the prices moved. Each page
reads the bars again when it's shown, and redraws only what changed.
"""

import os
import time

import numpy as np
import pandas as pd
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")
pytest.importorskip("qtawesome")

from quant_hub.app import create_app  # noqa: E402
from quant_hub.config import AppConfig  # noqa: E402
from quant_hub.gui.pages import dashboard as dashboard_page  # noqa: E402
from quant_hub.storage.bar_store import BarStore, InstrumentKey  # noqa: E402

DAYS = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=259)


def wait_for(app, condition, timeout_s: float = 10.0) -> None:
    deadline = time.perf_counter() + timeout_s
    while not condition():
        assert time.perf_counter() < deadline, "timed out waiting for the GUI"
        app.processEvents()
        time.sleep(0.005)


def store_bars(store: BarStore, last_close: float) -> None:
    """Every close at 100 but the last. No volume, so the table holds NaN."""
    closes = np.full(len(DAYS), 100.0)
    closes[-1] = last_close
    frame = pd.DataFrame({"open": closes, "high": closes, "low": closes, "close": closes},
                         index=DAYS)
    store.insert_bars(InstrumentKey("MSFT"), "massive", "1 day", frame)


@pytest.fixture
def msft(tmp_path):
    db = tmp_path / "market_data.db"
    store = BarStore(db)
    store_bars(store, 110.0)
    store.close()
    app, window = create_app(AppConfig(db_path=db, default_symbol="MSFT"), argv=["test"])
    window.show()
    yield app, window
    app.aboutToQuit.emit()
    window.close()
    window.deleteLater()
    from PySide6.QtCore import QCoreApplication, QEvent
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


@pytest.fixture
def fits(monkeypatch):
    """The last close of each history the sandbox was fitted on."""
    seen: list[float] = []
    real = dashboard_page.gbm_forecast

    def counted(history):
        seen.append(float(history.closes.iloc[-1]))
        return real(history)

    monkeypatch.setattr(dashboard_page, "gbm_forecast", counted)
    return seen


def come_back(page) -> None:
    page.on_hide()
    page.on_show()


def count_reads(window, monkeypatch) -> list[str]:
    """The window of each history read that has finished, in order."""
    workstation, done = window._core.workstation, []
    real = workstation.history

    def counted(summary, span):
        history = real(summary, span)
        done.append(span)
        return history

    monkeypatch.setattr(workstation, "history", counted)
    return done


def flush(app, window) -> None:
    """Wait until every job submitted so far has delivered its result."""
    delivered: list[bool] = []
    window._core.tasks.submit(lambda: True, on_done=delivered.append)
    wait_for(app, lambda: bool(delivered))


def test_prices_shows_a_revised_close_on_the_next_visit(msft):
    app, window = msft
    page = window.show_page("Prices")
    wait_for(app, lambda: page.table is not None)
    assert page._grid_table.item(0, 4).text() == "110.00"
    assert page._change.value_text() == "+10.00%"

    store_bars(window._core.store, 90.0)
    come_back(page)
    wait_for(app, lambda: page._grid_table.item(0, 4).text() == "90.00")
    assert page.table.rows[-1].close == 90.0
    assert page.table.rows[-1].change < 0
    assert page._change.value_text() == "-10.00%"


def test_the_dashboard_charts_and_fits_a_revised_close_on_the_next_visit(msft, fits):
    app, window = msft
    dash = window.show_page("Dashboard")
    wait_for(app, lambda: dash._sandbox_stack.currentWidget() is dash._fan)
    assert dash._price_chart._close[-1] == 110.0

    store_bars(window._core.store, 90.0)
    come_back(dash)
    wait_for(app, lambda: dash._price_chart._close[-1] == 90.0)
    assert dash._watchlist.item(0, 1).text() == "90.00"
    wait_for(app, lambda: fits[-1] == 90.0)


@pytest.mark.parametrize("window_choice", ["3M", "All"])       # All has a first bar: no change
def test_prices_keeps_its_scroll_and_header_when_nothing_changed(msft, monkeypatch,
                                                                 window_choice):
    app, window = msft
    page = window.show_page("Prices")
    wait_for(app, lambda: page.table is not None)
    if window_choice != page._window.current():
        page._window.select.set_current(window_choice)
        wait_for(app, lambda: page.table.window == window_choice)
    flush(app, window)
    bar = page._grid_table.verticalScrollBar()
    wait_for(app, lambda: bar.maximum() > 0)
    bar.setValue(bar.maximum() // 2)
    before = bar.value()
    assert before > 0
    page._header.set_status("Exported msft.csv.")

    reads = count_reads(window, monkeypatch)
    come_back(page)
    wait_for(app, lambda: bool(reads))                         # it did look
    flush(app, window)
    assert bar.value() == before
    assert page._header._status.full_text() == "Exported msft.csv."

    page.refresh()                                             # says what it's reading
    wait_for(app, lambda: len(reads) == 2)
    flush(app, window)
    assert bar.value() == before
    assert "bars ·" in page._header._status.full_text()


def test_prices_header_settles_when_a_visit_overtakes_a_choice(msft):
    """A choice says "Reading…"; a visit's own read then replaces it and finds
    the table already shown."""
    app, window = msft
    page = window.show_page("Prices")
    wait_for(app, lambda: page.table is not None)
    flush(app, window)
    page._build()
    assert page._header._status.full_text() == "Reading MSFT…"
    come_back(page)
    wait_for(app, lambda: "bars ·" in page._header._status.full_text())


def test_the_dashboard_does_not_fit_again_when_nothing_changed(msft, fits, monkeypatch):
    app, window = msft
    dash = window.show_page("Dashboard")
    wait_for(app, lambda: dash._sandbox_stack.currentWidget() is dash._fan)
    flush(app, window)
    fitted = list(fits)

    reads = count_reads(window, monkeypatch)
    come_back(dash)
    wait_for(app, lambda: len(reads) >= 2)                     # the chart's and the sandbox's
    flush(app, window)
    assert fits == fitted
    assert dash._sandbox_stack.currentWidget() is dash._fan
    assert dash._explorer_stack.currentWidget() is dash._price_chart
