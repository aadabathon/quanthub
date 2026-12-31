"""Smoke tests of the assembled application, headless.

Runs on Qt's ``offscreen`` platform (no display, no window manager), against
a temporary store — never the user's database. It drives the real wiring:
the pump delivers TaskRunner results, the Dashboard renders a stored series
and its forecast, every nav entry builds, and the Ctrl+K commands work.
"""

import os
import re
import time

import numpy as np
import pandas as pd
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")
pytest.importorskip("qtawesome")

from quant_hub.app import create_app  # noqa: E402
from quant_hub.config import SETTINGS_ENV, AppConfig  # noqa: E402
from quant_hub.services.export import verify  # noqa: E402
from quant_hub.storage.bar_store import BarStore, InstrumentKey  # noqa: E402


def wait_for(app, condition, timeout_s: float = 10.0) -> None:
    deadline = time.perf_counter() + timeout_s
    while not condition():
        assert time.perf_counter() < deadline, "timed out waiting for the GUI"
        app.processEvents()
        time.sleep(0.005)


@pytest.fixture
def qt_app(tmp_path):
    db = tmp_path / "market_data.db"
    seed_store = BarStore(db)
    dates = pd.bdate_range("2025-01-02", periods=300)
    closes = 50 * np.exp(np.cumsum(np.random.default_rng(2).normal(0, 0.012, len(dates))))
    frame = pd.DataFrame({"open": closes, "high": closes * 1.01, "low": closes * 0.99,
                          "close": closes, "volume": np.full(len(dates), 2e6)}, index=dates)
    for symbol in ("AAA", "BBB"):
        seed_store.insert_bars(InstrumentKey(symbol), "ibkr", "1 day", frame)
    seed_store.close()

    app, window = create_app(AppConfig(db_path=db, default_symbol="BBB"), argv=["test"])
    window.show()
    yield app, window
    _close(app, window)


def _close(app, window) -> None:
    app.aboutToQuit.emit()      # the same shutdown sequence a real quit runs
    window.close()
    window.deleteLater()
    # deleteLater only runs inside an event loop; flush it, or every test's
    # window would stay alive (and slow each later test down).
    from PySide6.QtCore import QCoreApplication, QEvent
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


def test_the_store_is_versioned_and_backed_up_before_the_stores_open(qt_app, tmp_path):
    # The fixture's store predates versioning, so startup copied it first (F1).
    backups = list((tmp_path / "backups").iterdir())
    assert len(backups) == 1 and backups[0].name.startswith("market_data.v0.")


def test_ibkr_turned_off_leaves_no_controls_or_sources(tmp_path):
    # D34: someone who doesn't use IBKR sets enabled = false in settings.toml.
    app, window = create_app(AppConfig(db_path=tmp_path / "s.db", ibkr_enabled=False),
                             argv=["test"])
    try:
        window.show()
        core = window._core
        assert core.market_service.source_names == ["synthetic", "file"]
        assert core.chains.source_names == ["stored"]
        assert not window._top._button.isVisibleTo(window)
        assert not window.status._ibkr.isVisibleTo(window)
        lab = window.show_page("Kalman Lab")
        assert lab._source.current() == "file"          # D162: never synthetic by default
        assert core.accounts is None
        assert not hasattr(window.show_page("Portfolio"), "_broker_button")   # E1
        # A1 part 2: the ISIN bridge asks nothing of a broker that's off.
        assert core.security_ids.isins(["AAA"]) == ({}, {"AAA": "IBKR is off in settings"})
        assert "Sync index history from IBKR" not in window._top.search._commands   # U2
    finally:
        _close(app, window)


def test_dashboard_renders_store_and_forecast(qt_app):
    app, window = qt_app
    dash = window.show_page("Dashboard")
    wait_for(app, lambda: dash._sandbox_stack.currentWidget() is dash._fan)
    assert dash._kpi_series._value.text() == "2"
    assert dash._kpi_bars._value.text() == "600"
    assert dash._symbol_box.current() == "BBB"          # config default honored
    assert dash._watchlist.rowCount() == 2
    assert dash._store_table.rowCount() == 2
    assert dash._explorer_stack.currentWidget() is dash._price_chart
    assert "BBB" in dash._sandbox.subtitle.full_text()


def test_dashboard_imports_a_csv_beside_the_same_symbol_from_ibkr(qt_app, tmp_path):
    # F2: the fixture stores AAA and BBB from ibkr; a file of AAA sits beside
    # them under "file", and the explorer charts the import.
    app, window = qt_app
    dash = window.show_page("Dashboard")
    wait_for(app, lambda: dash._store_table.rowCount() == 2)
    dates = pd.bdate_range("2024-01-02", periods=60)
    closes = 20 * np.exp(np.cumsum(np.random.default_rng(5).normal(0, 0.01, len(dates))))
    path = tmp_path / "aaa.csv"
    pd.DataFrame({"Date": dates.strftime("%Y-%m-%d"), "Close": closes}).to_csv(path, index=False)
    dash.import_files([path])
    wait_for(app, lambda: "Imported AAA" in dash._header._status.full_text())
    wait_for(app, lambda: dash._store_table.rowCount() == 3)
    assert "60 bars" in dash._header._status.full_text()
    wait_for(app, lambda: dash._symbol_box.current() == "AAA · file")
    from quant_hub.data.types import PriceBasis
    history = window._core.market_service.get_history(
        "AAA", dates[0].to_pydatetime(), dates[-1].to_pydatetime(), source="file",
        basis=PriceBasis.TRADED)
    assert len(history.closes) == 60


def test_window_and_symbol_changes_rerender(qt_app):
    app, window = qt_app
    dash = window.show_page("Dashboard")
    wait_for(app, lambda: dash._sandbox_stack.currentWidget() is dash._fan)
    dash._on_window_chosen("1M")
    wait_for(app, lambda: len(dash._price_chart._x) < 30)
    dash.select_symbol("AAA")
    wait_for(app, lambda: "AAA" in dash._sandbox.subtitle.full_text())
    assert dash._symbol_box.current() == "AAA"


def test_every_page_builds(qt_app):
    app, window = qt_app
    for name in list(window._factories):
        page = window.show_page(name)
        app.processEvents()
        assert window._active == name
        assert window._workspace.shown() == [name]       # tabbed: the others are behind it
        assert page.isVisible()


def test_no_page_clips_at_the_windows_minimum_width(qt_app):
    # Pages scroll only vertically, so content wider than the page would
    # lose its right edge. Each page asks for its content's width instead,
    # and the window can't shrink below the widest page built.
    from PySide6.QtWidgets import QScrollArea, QWidget

    from quant_hub.gui.components import Toolbar
    from quant_hub.gui.pages.base import FillPage
    app, window = qt_app
    for name in list(window._factories):
        window.show_page(name)
        app.processEvents()
    window.resize(window.minimumSize())
    app.processEvents()
    for name, page in window._pages.items():
        window.show_page(name)
        app.processEvents()
        if isinstance(page, FillPage):       # nothing scrolls: it has to fit as it is (D200)
            assert page.minimumSizeHint().width() <= page.width(), name
            assert page.minimumSizeHint().height() <= page.height(), name
            for bar in page.findChildren(Toolbar):
                assert all(c.geometry().right() < bar.width() for c in bar._controls), name
            continue
        body = page.findChild(QWidget, "pageBody")
        viewport = page.findChild(QScrollArea, "pageScroll").viewport()
        assert body.width() <= viewport.width(), name


_MIN_WIDTH = r"""
import sys, time
from pathlib import Path
import numpy as np, pandas as pd
from quant_hub.app import create_app
from quant_hub.config import AppConfig
from quant_hub.storage.bar_store import BarStore, InstrumentKey
folder = Path(sys.argv[1])
store = BarStore(folder / "market_data.db")
dates = pd.bdate_range("2025-01-02", periods=300)
closes = np.linspace(50.0, 60.0, len(dates))
store.insert_bars(InstrumentKey("AAA"), "ibkr", "1 day", pd.DataFrame(
    {"open": closes, "high": closes, "low": closes, "close": closes,
     "volume": np.full(len(dates), 2e6)}, index=dates))
store.close()
app, window = create_app(AppConfig(db_path=folder / "market_data.db", ibkr_enabled=False,
                                   default_symbol="AAA"),
                         argv=["test"])
window.show()
dash = window._pages["Dashboard"]
deadline = time.perf_counter() + 30
while not dash._series_meta.full_text():
    if time.perf_counter() > deadline:
        print("timed out"); sys.exit(1)
    app.processEvents(); time.sleep(0.005)
for name in list(window._factories):
    window.show_page(name)          # all tabs of one group: its minimum is the widest page's
app.processEvents()
print(f"RESULT: {window.minimumSizeHint().width()}")
app.aboutToQuit.emit()
"""


def _with_windows_fonts(script: str, folder) -> str:
    """What ``script`` prints after "RESULT: ", run on ``folder`` in its own
    process with Windows' fonts; skips the test where there are none. Only
    real fonts give real widths: offscreen without them, as CI runs, Qt
    draws a wide box for each letter."""
    import subprocess
    import sys
    from pathlib import Path

    fonts = Path("C:/Windows/Fonts")
    if not fonts.is_dir():
        pytest.skip("needs the Windows fonts")
    result = subprocess.run(
        [sys.executable, "-c", script, str(folder)],
        capture_output=True, text=True, timeout=180,
        env={**os.environ, "QT_QPA_PLATFORM": "offscreen", "QT_QPA_FONTDIR": str(fonts)})
    found = next((line[len("RESULT: "):] for line in result.stdout.splitlines()
                  if line.startswith("RESULT: ")), None)
    assert found is not None, result.stdout + result.stderr
    return found


def test_every_page_fits_a_1280_px_window_with_windows_fonts(tmp_path):
    # 1280 px is half of a 2560 px monitor, so a window snapped to half the
    # screen shows every page whole. The Dashboard charts a stored series
    # (its meta line once set the width), then every page opens as a tab.
    width = int(_with_windows_fonts(_MIN_WIDTH, tmp_path))
    assert width <= 1280


# ------------------------------------------------------- docked pages (D55)

def _settle(app, rounds: int = 5) -> None:
    for _ in range(rounds):
        app.processEvents()


def _record(page, name: str, calls: list) -> None:
    """Note a page's on_show/on_hide calls instead of running them."""
    page.on_show = lambda: calls.append(("show", name))
    page.on_hide = lambda: calls.append(("hide", name))


def _wide_screen(monkeypatch) -> None:
    # The offscreen screen is 800 px wide and its fallback font makes every
    # page wider than that, so the fit check would undo any split.
    from quant_hub.gui.workspace import Workspace
    monkeypatch.setattr(Workspace, "_room", lambda self: 100_000)


def _side_by_side(app, window, left: str, right: str) -> None:
    from PySide6.QtCore import Qt
    window.show_page(left)
    window.show_page(right)                               # a tab in front of the left page
    ws = window._workspace
    ws.splitDockWidget(ws._docks[left], ws._docks[right], Qt.Horizontal)
    _settle(app)


def _open(db):
    app, window = create_app(AppConfig(db_path=db, ibkr_enabled=False), argv=["test"])
    window.show()
    _settle(app)
    return app, window


def test_two_pages_side_by_side_are_both_shown_once_each(qt_app, monkeypatch):
    _wide_screen(monkeypatch)
    app, window = qt_app
    ws = window._workspace
    dash, markets = window.show_page("Dashboard"), window.show_page("Markets")
    assert ws.shown() == ["Markets"]
    calls = []
    _record(dash, "Dashboard", calls)
    _record(markets, "Markets", calls)
    from PySide6.QtCore import Qt
    ws.splitDockWidget(ws._docks["Dashboard"], ws._docks["Markets"], Qt.Horizontal)
    _settle(app)
    assert ws.shown() == ["Dashboard", "Markets"]
    assert calls == [("show", "Dashboard")]               # Markets never stopped showing


def test_a_tab_switch_hides_a_page_and_saves_its_state(qt_app):
    app, window = qt_app
    sim = window.show_page("Simulator")
    sim._s0.set_text("123")
    window.show_page("Markets")                           # opens as a tab in front
    assert window._workspace.shown() == ["Markets"]
    assert window._core.state_store.load("simulator")["s0"] == "123"


def test_redocking_a_page_does_not_refresh_it(qt_app):
    app, window = qt_app
    ws = window._workspace
    dash = window.show_page("Dashboard")
    calls = []
    _record(dash, "Dashboard", calls)
    dock = ws._docks["Dashboard"]
    dock.setFloating(True)
    _settle(app)
    assert ws.shown() == ["Dashboard"]
    dock.setFloating(False)
    _settle(app)
    assert calls == []
    assert ws.shown() == ["Dashboard"] and not dock.isFloating()


def test_a_redocked_page_comes_to_the_front(qt_app):
    app, window = qt_app
    ws = window._workspace
    window.show_page("Markets")
    window.show_page("Valuation")
    ws._docks["Markets"].setFloating(True)
    _settle(app)
    ws._docks["Markets"].setFloating(False)               # back into the tab group
    _settle(app)
    assert ws.shown() == ["Markets"] and window._active == "Markets"


def test_a_split_wider_than_the_screen_becomes_a_tab(qt_app):
    # Qt would grow the window past its screen to fit both pages. The
    # workspace makes the page a tab instead (the offscreen screen is narrow).
    app, window = qt_app
    _side_by_side(app, window, "Dashboard", "Markets")
    ws = window._workspace
    assert ws._docks["Markets"] in ws.tabifiedDockWidgets(ws._docks["Dashboard"])
    assert len(ws.shown()) == 1


def test_a_dock_never_squeezes_a_page_below_its_content(qt_app, monkeypatch):
    from PySide6.QtWidgets import QScrollArea, QWidget
    _wide_screen(monkeypatch)
    app, window = qt_app
    _side_by_side(app, window, "Dashboard", "Markets")
    window.resize(window.minimumSize())
    _settle(app)
    assert window._workspace.shown() == ["Dashboard", "Markets"]
    for name in ("Dashboard", "Markets"):
        page = window._pages[name]
        body = page.findChild(QWidget, "pageBody")
        viewport = page.findChild(QScrollArea, "pageScroll").viewport()
        assert body.width() <= viewport.width(), name


def test_shutdown_saves_every_visible_page(qt_app, monkeypatch):
    _wide_screen(monkeypatch)
    app, window = qt_app
    _side_by_side(app, window, "Dashboard", "Markets")
    calls = []
    for name in ("Dashboard", "Markets"):
        _record(window._pages[name], name, calls)
    window.shutdown()
    assert sorted(calls) == [("hide", "Dashboard"), ("hide", "Markets")]


def test_reset_layout_puts_the_first_page_back_alone(qt_app, monkeypatch):
    _wide_screen(monkeypatch)
    app, window = qt_app
    ws = window._workspace
    _side_by_side(app, window, "Dashboard", "Markets")
    window.show_page("Simulator")
    ws._docks["Simulator"].setFloating(True)
    _settle(app)
    window._top.search._commands["Reset layout"]()
    _settle(app)
    assert ws.shown() == ["Dashboard"] and window._active == "Dashboard"
    assert all(dock.isHidden() and not dock.isFloating()
               for name, dock in ws._docks.items() if name != "Dashboard")
    window.show_page("Markets")                           # opens as a tab again
    assert ws._docks["Markets"] in ws.tabifiedDockWidgets(ws._docks["Dashboard"])


def test_the_layout_round_trips_through_the_store(tmp_path, monkeypatch):
    from quant_hub.storage.state_store import ViewStateStore
    _wide_screen(monkeypatch)
    db = tmp_path / "market_data.db"
    app, window = _open(db)
    try:
        _side_by_side(app, window, "Dashboard", "Markets")
        window.show_page("Valuation")                     # a tab in front of Markets
        _settle(app)
        assert window._workspace.shown() == ["Dashboard", "Valuation"]
    finally:
        _close(app, window)
    store = ViewStateStore(db)
    saved = store.load("workspace")
    store.save("workspace", {**saved, "pages": [*saved["pages"], "Gone"]})  # a page since removed
    store.close()
    app, window = _open(db)
    try:
        ws = window._workspace
        assert "Gone" not in ws._docks
        assert ws.shown() == ["Dashboard", "Valuation"]
        assert window._active == "Valuation"
        assert ws._docks["Markets"] in ws.tabifiedDockWidgets(ws._docks["Valuation"])
        assert window._pages.keys() == {"Dashboard", "Valuation", "Volatility Lab"}  # the rest wait
    finally:
        _close(app, window)


def test_a_layout_from_another_version_falls_back_to_the_default(tmp_path):
    from quant_hub.storage.state_store import ViewStateStore
    db = tmp_path / "market_data.db"
    app, window = _open(db)
    window.show_page("Markets")
    _close(app, window)
    store = ViewStateStore(db)
    store.save("workspace", {**store.load("workspace"), "version": 99})
    store.close()
    app, window = _open(db)
    try:
        assert window._workspace.shown() == ["Dashboard"]
    finally:
        _close(app, window)


def test_a_window_saved_off_screen_comes_back_on_one(tmp_path):
    # A monitor unplugged since: Qt moves the restored window onto a screen.
    from PySide6.QtGui import QGuiApplication
    db = tmp_path / "market_data.db"
    app, window = _open(db)
    window.move(20_000, 20_000)
    _settle(app)
    _close(app, window)
    app, window = _open(db)
    try:
        assert QGuiApplication.screenAt(window.frameGeometry().center()) is not None
    finally:
        _close(app, window)


# ---------------------------------------------------------- card grids (D56)

def _cards_fit(page) -> bool:
    """Every visible grid's shown cards: none overlapping, none smaller than
    its content."""
    from quant_hub.gui.components import CardGrid
    grids = [g for g in page.findChildren(CardGrid) if g.isVisible()]
    for grid in grids:
        names = [n for n in grid._order if grid.shown_place(n) is not None]
        places = [grid.shown_place(n) for n in names]
        if any(a.overlaps(b) for i, a in enumerate(places) for b in places[i + 1:]):
            return False
        for card_name in names:
            card, hint = grid._cards[card_name], grid._cards[card_name].minimumSizeHint()
            if card.width() < hint.width() or card.height() < hint.height():
                return False
    return bool(grids)


def test_every_page_lays_its_cards_on_a_grid(qt_app):
    # Every module's cards but Chart's can be dragged and resized: each sits on a grid,
    # none overlaps another, and none is smaller than its content.
    from quant_hub.gui.components import CardGrid
    from quant_hub.gui.pages.base import FillPage
    app, window = qt_app
    for name in list(window._factories):
        page = window.show_page(name)
        _settle(app)
        if isinstance(page, FillPage):       # one chart, and no cards (D200)
            assert name == "Chart" and not page.findChildren(CardGrid)
            continue
        # A page's own load (the Trades page's history, say) can land on any
        # pass of the event loop and grow a card; the grid re-lays itself out
        # on the next pass. So wait for it to settle, then check, so a slow
        # machine doesn't catch it in between. A real overflow never settles,
        # and the checks below name the card.
        try:
            wait_for(app, lambda page=page: _cards_fit(page), timeout_s=10.0)
        except AssertionError:
            pass
        grids = [g for g in page.findChildren(CardGrid) if g.isVisible()]
        assert grids, name
        for grid in grids:
            names = [n for n in grid._order if grid.shown_place(n) is not None]
            places = [grid.shown_place(n) for n in names]
            assert not any(a.overlaps(b) for i, a in enumerate(places) for b in places[i + 1:]), name
            for card_name in names:
                card = grid._cards[card_name]
                hint = card.minimumSizeHint()
                assert card.width() >= hint.width() and card.height() >= hint.height(), \
                    (name, card_name)


def test_a_moved_card_stays_moved_after_a_restart(tmp_path):
    db = tmp_path / "market_data.db"
    app, window = _open(db)
    try:
        window._pages["Dashboard"]._grid.move_card("watchlist", 0, 3)
    finally:
        _close(app, window)
    app, window = _open(db)
    try:
        place = window._pages["Dashboard"]._grid.place("watchlist")
        assert (place.x, place.y) == (0, 3)
    finally:
        _close(app, window)


def test_reset_this_pages_cards(qt_app):
    app, window = qt_app
    grid = window.show_page("Dashboard")._grid
    default = grid.place("watchlist")
    grid.move_card("watchlist", 0, 3)
    assert grid.place("watchlist") != default
    window._top.search._commands["Reset this page's cards"]()
    assert grid.place("watchlist") == default


_FLOAT_VOL = r"""
import sys, time
from pathlib import Path
from quant_hub.app import create_app
from quant_hub.config import AppConfig
folder = Path(sys.argv[1])
app, window = create_app(AppConfig(db_path=folder / "market_data.db", ibkr_enabled=False), argv=["test"])
window.show()
native_id = window.winId()
lab = window.show_page("Volatility Lab")
def wait(condition, seconds):
    deadline = time.perf_counter() + seconds
    while not condition() and time.perf_counter() < deadline:
        app.processEvents(); time.sleep(0.005)
wait(lambda: lab._fit is not None, 90)
surface = lab._surface3d
results = []
on_rendered = surface._on_rendered
surface._on_rendered = lambda result: (results.append(result), on_rendered(result))
lab._on_view("Surface")
lab._on_surface_mode("3D")
wait(lambda: results, 60)
dock = window._workspace._docks["Volatility Lab"]
for floating in (True, False):
    dock.setFloating(floating)
    wait(lambda: False, 1.0)
    count = len(results)
    surface.set_mesh(lab._mesh)
    wait(lambda: len(results) > count, 30)
print("KEPT:", window.winId() == native_id)
print("FRONT:", window._workspace.shown() == ["Volatility Lab"])
print("RESULT: " + " | ".join(" ".join(str(r).split()) for r in results))
app.aboutToQuit.emit()
"""


def test_the_vol_lab_floats_and_docks_back(tmp_path):
    # D55: the Volatility Lab may float only if its WebEngine view survives
    # it. Floating makes a new native window (D40's trouble case): the main
    # window must not be recreated, and the surface must draw floating and
    # docked again. A fresh process, like the 3D test, and it skips the same
    # way when offscreen WebGL can't compile shaders.
    import subprocess
    import sys

    result = subprocess.run(
        [sys.executable, "-c", _FLOAT_VOL, str(tmp_path)],
        capture_output=True, text=True, timeout=240,
        env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
    lines = dict(line.split(": ", 1) for line in result.stdout.splitlines()
                 if line.startswith(("KEPT: ", "FRONT: ", "RESULT: ")))
    assert {"KEPT", "FRONT", "RESULT"} <= lines.keys(), result.stdout + result.stderr
    assert lines["KEPT"] == "True", "floating the Volatility Lab recreated the main window"
    assert lines["FRONT"] == "True"
    if lines["RESULT"] != "ok | ok | ok" and ("WebGL" in lines["RESULT"]
                                               or "shader" in lines["RESULT"]
                                               or "no-webgl" in lines["RESULT"]):
        pytest.skip(f"no working WebGL offscreen here: {lines['RESULT'][:120]}")
    assert lines["RESULT"] == "ok | ok | ok"


def test_research_runs_saves_reopens_and_retains_the_whole_grid(qt_app):
    app, window = qt_app
    page = window.show_page("Research")
    for key, value in {"train_size": "60", "lookback": "10", "observations": "180"}.items():
        page._fields[key].set_text(value)
    page._run()
    wait_for(app, lambda: page._run_result is not None)
    original = page._run_result
    assert original.payload["summary"]["observations"] == 119
    assert page._chart_stack.currentWidget() is page._chart
    assert page._fits.rowCount() > 0 and page._trades.rowCount() > 0
    page._notes.setPlainText("Reject pending an untouched holdout")
    page._save_conclusion()
    wait_for(app, lambda: page._header._status.full_text() == "Research notes saved")
    page._tab("Saved runs")
    wait_for(app, lambda: len(page._history._shown) == 1)
    page.open_run(original.id)
    wait_for(app, lambda: not page._busy)
    assert page._notes.toPlainText().startswith("Reject")
    assert page._stack.currentIndex() == 0
    page._grid_lookbacks.set_text("5, 10")
    page._grid_thresholds.set_text("0, 0.02")
    page._independent.set_text("3")
    page._sweep()
    wait_for(app, lambda: not page._busy)
    assert "sweep" in page._run_result.payload
    assert page._detail.currentIndex() == 2
    assert "not an untouched" in page._selection.text()
    assert len(window._core.research.list_runs()) == 6


def test_research_opens_a_run_recorded_outside_it(qt_app):
    # Q3a: decisions made elsewhere, with a moving cash rate and
    # the series behind them, open from the log without an experiment form.
    from quant_hub.models.backtest import BacktestConfig
    from tests.test_research import recorded_inputs
    app, window = qt_app
    market, beta, bills, signal = recorded_inputs()
    run = window._core.research.record("Regime β · test", market, beta,
                                       costs=BacktestConfig(half_spread_bps=1), cash=bills,
                                       series={"signal": signal},
                                       details={"model": "a planted signal"})
    page = window.show_page("Research")
    before = page._fields["lookback"].text()
    page.open_run(run.id)
    wait_for(app, lambda: not page._busy and page._run_result is not None)
    assert page._run_result.payload["kind"] == "recorded"
    assert page._fields["lookback"].text() == before          # the form is untouched
    assert page._chart_stack.currentWidget() is page._chart
    text = page._provenance.text()
    assert "Recorded outside Research: a planted signal" in text
    assert "signal (1999-01-04 →" in text and "stored cash series" in text
    assert page._fits.rowCount() == 0 and page._trades.rowCount() > 0


def test_research_library_imports_notes_and_links_to_experiments(qt_app, tmp_path):
    app, window = qt_app
    page = window.show_page("Research")
    for key, value in {"train_size": "60", "lookback": "10", "observations": "180"}.items():
        page._fields[key].set_text(value)
    page._run()
    wait_for(app, lambda: page._run_result is not None)
    page._tab("Papers")
    library = page._library
    canon = len(window._core.research.canon.papers)
    wait_for(app, lambda: len(library._papers) == canon)
    library._search.set_text("Common risk factors")
    assert len(library._shown) == 1
    library._select(0)
    assert library._title.edit.isReadOnly()      # the canon owns its metadata
    library._notes.setPlainText("Replicate the factor construction")
    library._link()
    wait_for(app, lambda: not library._busy)
    assert library._selected["run_ids"] == [page._run_result.id]
    assert library._selected["notes"] == "Replicate the factor construction"
    library._open_link()
    wait_for(app, lambda: not page._busy)
    assert page._stack.currentIndex() == 0
    path = tmp_path / "Research fixture.pdf"
    path.write_bytes(b"%PDF-1.4\n% fixture")
    library.import_paths([str(path)])
    wait_for(app, lambda: not library._busy)
    wait_for(app, lambda: len(library._papers) == canon + 1)
    assert any(p["title"] == "Research fixture" and p["pdf"] for p in library._papers)


def test_research_timeline_selects_follows_links_finds_and_saves(qt_app):
    from PySide6.QtWidgets import QLabel
    app, window = qt_app
    page = window.show_page("Research")
    page._tab("Timeline")
    timeline, chart = page._timeline, page._timeline._chart
    canon = window._core.research.canon
    wait_for(app, lambda: len(chart._nodes) == len(canon.papers))
    assert any(label.isVisible() for label in chart._labels.values())

    def inspector_text():
        return " ".join(w.text() for w in timeline.findChildren(QLabel) if w.isVisibleTo(timeline))

    chart._activate("bollerslev1986", double=False)            # a click on its chip or dot
    assert chart.current() == "bollerslev1986"
    # New widgets show on the next event-loop pass (QLayout queues it).
    wait_for(app, lambda: "Generalized autoregressive" in inspector_text())
    assert "models/garch.py" in inspector_text() and "Pick a paper" not in inspector_text()
    assert chart._labels["engle1982"].isVisible()               # its links get their labels
    timeline._go("engle1982")                                    # a link in the inspector
    assert chart.current() == "engle1982"
    wait_for(app, lambda: "Autoregressive Conditional" in inspector_text())
    timeline._save("engle1982", {"status": "Read"})
    wait_for(app, lambda: timeline._papers.get("engle1982", {}).get("status") == "Read")
    assert chart._by_id["engle1982"].read and chart.current() == "engle1982"
    timeline._search.set_text("GARCH")
    assert "bollerslev1986" in chart._lit and "markowitz1952" not in chart._lit
    timeline._search.set_text("")
    assert chart._lit is None


def test_startup_and_first_visits_do_not_show_temporary_windows(tmp_path, monkeypatch):
    from PySide6.QtCore import QEvent, QObject
    from PySide6.QtWidgets import QApplication, QWidget

    from quant_hub.gui.pages.volatility_lab import VolatilityLabPage

    # Observe Show events, not just allWindows() after construction: the
    # unwanted subtitle windows lasted only a few milliseconds.
    shown = []

    class WindowShows(QObject):
        def eventFilter(self, widget, event):
            if event.type() == QEvent.Show and isinstance(widget, QWidget) and widget.isWindow():
                shown.append(type(widget).__name__)
            return False

    runs = []
    run = VolatilityLabPage._run

    def record_run(page):
        runs.append(True)
        run(page)

    monkeypatch.setattr(VolatilityLabPage, "_run", record_run)
    app = QApplication.instance() or QApplication(["test"])
    observer = WindowShows()
    app.installEventFilter(observer)
    window = None
    try:
        app, window = create_app(AppConfig(db_path=tmp_path / "startup.db", ibkr_enabled=False))
        window.show()
        app.processEvents()
        assert window._active == "Dashboard"
        assert runs == []     # preparing the browser must not start acquisition or a fit
        native_id = window.winId()
        # Vol first, so its fit finishes before the other labs queue work.
        lab = window.show_page("Volatility Lab")
        wait_for(app, lambda: lab._fit is not None)
        assert runs == [True]
        for name in window._factories:
            window.show_page(name)
            app.processEvents()
            assert window.winId() == native_id
        # The guide's dock (D166): its viewer joins the workspace before it shows.
        window.open_guide()
        app.processEvents()
        assert window.winId() == native_id
        assert shown == ["MainWindow"]
    finally:
        app.removeEventFilter(observer)
        if window is not None:
            _close(app, window)


def test_a_short_window_scrolls_the_sidebar_instead_of_squeezing_it(qt_app):
    # The window's minimum height is fixed, not the sum of the sidebar's
    # buttons. In a window that short a plain layout squeezed every button
    # until its label was cut in half; the list scrolls instead.
    app, window = qt_app
    window.resize(1280, window.minimumHeight())
    _settle(app)
    sidebar = window._sidebar
    assert all(button.height() >= button.sizeHint().height()
               for button in sidebar._buttons.values())
    assert sidebar._scroll.verticalScrollBar().maximum() > 0      # the list is longer
    # A page opened from Ctrl+K scrolls its button into sight.
    last = list(sidebar._buttons)[-1]
    window.show_page(last)
    _settle(app)
    button, viewport = sidebar._buttons[last], sidebar._scroll.viewport()
    top = button.mapTo(viewport, button.rect().topLeft()).y()
    assert 0 <= top and top + button.height() <= viewport.height()


def test_command_search_navigates(qt_app):
    app, window = qt_app
    window.show_page("Dashboard")                        # which lists the stored symbols
    wait_for(app, lambda: any(k.startswith("Chart AAA")
                              for k in window._top.search._commands))
    commands = window._top.search._commands
    commands["Go to Volatility Lab"]()
    assert window._active == "Volatility Lab"
    next(action for name, action in commands.items() if name.startswith("Chart AAA"))()
    assert window._active == "Chart"
    wait_for(app, lambda: window._pages["Chart"].bars is not None)
    assert window._pages["Chart"].bars.symbol == "AAA"


def test_ctrl_k_fetches_ken_french_on_the_worker(qt_app, monkeypatch):
    app, window = qt_app
    calls = []
    # No network in tests: the service's fetch is replaced, the wiring is real.
    monkeypatch.setattr(window._core.external_data, "refresh_french",
                        lambda force=False: calls.append(force) or [])
    window._top.search._commands["Fetch Ken French factors"]()
    wait_for(app, lambda: calls == [True])



def test_ctrl_k_fetches_fred_and_syncs_the_indices_on_the_worker(qt_app, monkeypatch):
    # HEDGE U2 (D69): no network in tests; the wiring is real.
    app, window = qt_app
    fred = []
    monkeypatch.setattr(window._core.external_data, "refresh_fred",
                        lambda force=False: fred.append(force) or [])
    window._top.search._commands["Fetch FRED series"]()
    wait_for(app, lambda: fred == [True])
    asked = []

    def history(symbol, start, end, source, *, basis):
        asked.append((symbol, start.year, source, basis.value))
        frame = pd.DataFrame({"close": [100.0, 101.0]},
                             index=pd.to_datetime(["1990-01-02", "1990-01-03"]))
        return type("History", (), {"frame": frame})()
    monkeypatch.setattr(window._core.market_service, "get_history", history)
    window._top.search._commands["Sync index history from IBKR"]()
    wait_for(app, lambda: len(asked) == 2)
    assert asked == [("SPX", 1980, "ibkr", "traded"), ("VIX", 1980, "ibkr", "traded")]
    page = window.show_page("Data")
    wait_for(app, lambda: page._header._status.full_text().endswith("price histories"))
    assert page._fred_note.isVisibleTo(page)                  # the tests set no [fred] key


def test_ctrl_k_imports_a_shiller_csv_on_the_worker(qt_app, monkeypatch):
    app, window = qt_app
    paths = []
    monkeypatch.setattr(window._core.external_data, "import_shiller", paths.append)
    assert "Import Shiller CSV…" in window._top.search._commands
    window.import_shiller("C:/somewhere/ie_data.csv")       # the dialog's answer, given
    wait_for(app, lambda: paths == ["C:/somewhere/ie_data.csv"])


def test_ctrl_k_exports_everything_on_the_worker(qt_app, tmp_path, monkeypatch):
    # D121: a scratch settings file names the state folder; the store is the
    # fixture's, which the app has open while it's copied.
    app, window = qt_app
    settings = tmp_path / "home" / "settings.toml"
    settings.parent.mkdir()
    settings.write_text("", encoding="utf-8")
    monkeypatch.setenv(SETTINGS_ENV, str(settings))
    assert "Export everything…" in window._top.search._commands
    target = tmp_path / "everything.zip"
    window.export_everything(str(target))                    # the dialog's answer, given
    wait_for(app, target.is_file)
    manifest, problems = verify(target)
    assert problems == [] and manifest.store_file == "store/market_data.db"
    assert {t.name for t in manifest.tables} >= {"bars", "instruments"}
    from PySide6.QtWidgets import QPushButton
    page = window.show_page("Data")
    assert "Export everything…" in [b.text() for b in page.findChildren(QPushButton)]


def test_ctrl_k_fetches_fund_holdings_on_the_worker(qt_app, monkeypatch):
    app, window = qt_app
    asked = []
    monkeypatch.setattr(window._core.fund_holdings, "holdings",
                        lambda fund, refresh=False: asked.append((fund, refresh)))
    assert "Fetch fund holdings…" in window._top.search._commands
    window.fetch_fund_holdings("SPY")                    # the dialog's answer, given
    wait_for(app, lambda: asked == [("SPY", True)])


def test_a_second_fund_asked_for_while_one_is_fetched_is_said(qt_app, monkeypatch, caplog):
    import threading
    app, window = qt_app
    release = threading.Event()

    def holdings(fund, refresh=False):
        release.wait(10)
        raise LookupError(f"no fund {fund}")
    monkeypatch.setattr(window._core.fund_holdings, "holdings", holdings)
    window.fetch_fund_holdings("SPY")
    window.fetch_fund_holdings("qqq")
    release.set()
    assert ("QQQ's holdings weren't fetched: SPY's holdings are still being fetched"
            in caplog.text)
    wait_for(app, lambda: not window._fund_chain.running)


def test_connecting_starts_the_daily_chains_one_symbol_per_task(qt_app, monkeypatch):
    from quant_hub.broker.base import ConnectionEvent, ConnectionState
    app, window = qt_app
    collector = window._core.chain_collector
    collected = []
    monkeypatch.setattr(collector, "_watchlist", ("SPX", "SPY"))
    monkeypatch.setattr(collector, "due", lambda: ["SPX", "SPY"])
    monkeypatch.setattr(collector, "collect", collected.append)
    window._on_connection(ConnectionEvent(ConnectionState.DISCONNECTED))
    assert not window._collecting
    window._on_connection(ConnectionEvent(ConnectionState.CONNECTED))
    wait_for(app, lambda: collected == ["SPX", "SPY"] and not window._collecting)
    assert "Collect today's chains" in window._top.search._commands



def test_the_data_page_says_where_to_start_on_an_empty_store(tmp_path):
    # G5b (g): a fresh install's header says what to press, not four zeros.
    app, window = create_app(AppConfig(db_path=tmp_path / "market_data.db"), argv=["test"])
    window.show()
    try:
        page = window.show_page("Data")
        wait_for(app, lambda: page._header._status.full_text().startswith("Nothing stored"))
        assert page._header._status.full_text() == (
            "Nothing stored yet: Fetch Ken French needs no setting; each card says what the "
            "others need.")
    finally:
        _close(app, window)


def test_the_data_page_lists_the_store_and_its_buttons_run_the_commands(qt_app, monkeypatch):
    from datetime import datetime

    from PySide6.QtWidgets import QPushButton

    from quant_hub.data.series import FetchedSeries, SeriesMeta
    from tests.test_chain_store import chain
    app, window = qt_app
    core = window._core
    meta = SeriesMeta("french", "ff3.mkt_rf", "Market minus risk-free", "fraction", "daily",
                      "Courtesy of Kenneth R. French.")
    core.series_store.save([FetchedSeries(meta, ("2026-10-01", "2026-10-02"), (0.01, -0.02))],
                           datetime(2026, 11, 3, 9), "sha")
    core.chain_store.save(chain("SPY"))
    page = window.show_page("Data")
    wait_for(app, lambda: page._series_rows and page._bars.rowCount() == 2)
    assert page._series.item(0, 1).text() == "ff3.mkt_rf"
    assert page._chain_table.item(0, 0).text() == "SPY"
    assert page._holdings.rowCount() == 0 and page._empty_hints[page._holdings].isVisibleTo(page)
    assert not page._empty_hints[page._series].isVisibleTo(page)
    assert page._identity_note.isVisibleTo(page)              # the tests set no [sec] identity
    assert "1 outside series" in page._header._status.full_text()

    page._series.selectRow(0)
    wait_for(app, lambda: page._preview_stack.currentIndex() == 1)
    assert page._citation._text.text() == "Courtesy of Kenneth R. French."
    plotted = page._preview_chart._panels[0].series[0].values
    assert plotted[-1] == pytest.approx(np.log(1.01) + np.log(0.98))   # Σ ln(1 + r)

    # The buttons run the Ctrl+K commands themselves (Shell.run).
    calls = []
    monkeypatch.setattr(core.external_data, "refresh_french",
                        lambda force=False: calls.append(force) or [])
    fetch = next(b for b in page.findChildren(QPushButton) if b.text() == "Fetch Ken French")
    fetch.click()
    wait_for(app, lambda: calls == [True])
    with pytest.raises(KeyError, match="no command named"):
        window._run_command("Nothing like this")


# ------------------------------------------------------- Prices from (D162)

def _no_network(*_args, **_kwargs):
    raise OSError("this test reaches no network")


def _block_sockets(monkeypatch) -> None:
    import socket
    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"),
                        (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, _no_network)


# Each page that prices from a source, and the source it opens on.
_OPENS_ON = {
    "Markets": lambda page: page._source_name,
    "Valuation": lambda page: page._source.current(),
    "Portfolio": lambda page: page._source.current(),
    "GARCH Lab": lambda page: page._source.current(),
    "Kalman Lab": lambda page: page._source.current(),
    "Markov Lab": lambda page: page._source.current(),
    "Volatility Lab": lambda page: page._source.current(),
    "Desk": lambda page: page._take_source.current(),
    "Trades": lambda page: page._timing_source.current(),
}


@pytest.mark.parametrize("ibkr, key, default", [
    (False, "k" * 32, "massive"),       # a (fake) Massive key, IBKR off
    (True, "", "ibkr"),                 # IBKR on, no key: a fresh clone
    (False, "", "file"),                # neither
])
def test_every_prices_from_opens_on_the_one_default(tmp_path, monkeypatch, ibkr, key, default):
    # D162: Massive when keyed, else IBKR when on, else file; never synthetic.
    # The pages are built, not shown, so nothing is fetched (and nothing can be).
    _block_sockets(monkeypatch)
    app, window = create_app(AppConfig(db_path=tmp_path / "s.db", ibkr_enabled=ibkr,
                                       massive_key=key), argv=["test"])
    try:
        assert window._core.market_service.default_source() == default
        for name, opens_on in _OPENS_ON.items():
            assert opens_on(window._build_page(name)) == default, name
        assert window._pages["Trades"]._held_source.current() == default
        regression = window._build_page("Regression")
        if default != "file":            # with neither, Sync is off (G5b's item 2)
            assert regression._sync_source.current() == default
    finally:
        _close(app, window)


def test_a_saved_choice_is_kept_but_portfolios_synthetic_is_reset_once(tmp_path, monkeypatch):
    from quant_hub.services.book import SOURCE_MARK, portfolio_settings
    _block_sockets(monkeypatch)
    app, window = create_app(AppConfig(db_path=tmp_path / "s.db", ibkr_enabled=False),
                             argv=["test"])
    try:
        core = window._core
        names = core.market_service.source_names
        # Saved before D162: Portfolio saved synthetic by itself while IBKR was off.
        core.state_store.save("portfolio", {"source": "synthetic", "lookback": "365"})
        core.state_store.save("garch_lab", {"source": "synthetic"})
        portfolio = window._build_page("Portfolio")
        assert portfolio._source.current() == "file"
        assert portfolio_settings(core.state_store, names).source == "file"   # What-if agrees
        assert window._build_page("GARCH Lab")._source.current() == "synthetic"   # kept
        portfolio.on_hide()                                    # its next save carries the mark
        saved = core.state_store.load("portfolio")
        assert (saved["source"], saved[SOURCE_MARK]) == ("file", True)
        # synthetic picked after the reset is kept, on the page and for What-if.
        core.state_store.save("portfolio", {**saved, "source": "synthetic"})
        assert portfolio_settings(core.state_store, names).source == "synthetic"
        again = window._factories["Portfolio"](window._shell)
        assert again._source.current() == "synthetic"
        again.deleteLater()
    finally:
        _close(app, window)


def test_your_own_data_priced_from_synthetic_says_so(tmp_path, monkeypatch):
    from quant_hub.services.book import SOURCE_MARK
    _block_sockets(monkeypatch)
    app, window = create_app(AppConfig(db_path=tmp_path / "s.db", ibkr_enabled=False),
                             argv=["test"])
    try:
        window.show()
        core = window._core
        core.state_store.save("portfolio", {"source": "synthetic", SOURCE_MARK: True})
        core.state_store.save("valuation", {"price_source": "synthetic"})
        portfolio = window.show_page("Portfolio")
        wait_for(app, lambda: portfolio._view is not None)
        assert portfolio._view.snapshot.source == "Example"
        assert not portfolio._warning.isVisibleTo(portfolio)      # an example isn't warned
        path = tmp_path / "positions.csv"
        path.write_text("symbol,quantity,price,cost_basis,account\nMSFT,10,400,,Brokerage\n"
                        "AAPL,20,200,,Brokerage\nCASH,1000,,,Brokerage\n", encoding="utf-8")
        portfolio.import_files([path])
        wait_for(app, lambda: portfolio._view.snapshot.source != "Example")
        assert portfolio._warning.isVisibleTo(portfolio)
        assert portfolio._warning._text.text().startswith(
            "Priced from synthetic: made-up prices, not your holdings'. Pick file in "
            "Prices from.")
        whatif = window.show_page("What-if")
        wait_for(app, lambda: whatif._ctx is not None)
        assert whatif._made_up.isVisibleTo(whatif)
        assert whatif._made_up._text.text() == (
            "Priced from synthetic: made-up prices, not your holdings'. Pick file in "
            "Portfolio's Prices from.")
        valuation = window.show_page("Valuation")
        assert valuation._source.current() == "synthetic"         # a saved choice is kept
        valuation._identifier.set_text("MSFT")
        valuation._get_price()
        wait_for(app, lambda: "MSFT's" in valuation._header._status.full_text())
        assert valuation._header._status.full_text() == (
            "Priced from synthetic: made-up prices, not MSFT's. Pick file in Price from.")
    finally:
        _close(app, window)


def test_portfolio_says_what_would_price_the_example(tmp_path, monkeypatch):
    # Item 14: on file with nothing imported, the example can't be priced, so
    # the empty state doesn't offer it: it says what would price it.
    _block_sockets(monkeypatch)
    app, window = create_app(AppConfig(db_path=tmp_path / "s.db", ibkr_enabled=False),
                             argv=["test"])
    try:
        window.show()
        portfolio = window.show_page("Portfolio")
        wait_for(app, lambda: "no imported" in portfolio._header._status.full_text())
        assert portfolio._replay_stack.currentWidget() is portfolio._replay_empty
        assert portfolio._replay_empty._body.text() == (
            "Import a positions CSV. The example can't be priced from file: pick synthetic "
            "in Prices from to see it on made-up prices.")
        portfolio._source.select.set_current("synthetic")
        portfolio._analyse()
        wait_for(app, lambda: portfolio._view is not None)
        assert portfolio._view.snapshot.source == "Example"
    finally:
        _close(app, window)


# ------------------------------------------- A traded-only series (B3, D162)

def test_the_labs_fit_a_traded_only_series_on_adjusted_and_say_so(qt_app):
    # A CSV with only close is stored traded. On Prices Adjusted the GARCH,
    # Kalman and Markov Labs used to refuse it; now they fit it on traded
    # closes, and the subtitle says so, as Prices and Regression do.
    app, window = qt_app
    today = pd.Timestamp.today().normalize()
    dates = pd.bdate_range(end=today - pd.Timedelta(days=1), periods=600)
    closes = 300 * np.exp(np.cumsum(np.random.default_rng(5).normal(0, 0.012, len(dates))))
    frame = pd.DataFrame({"open": closes, "high": closes, "low": closes, "close": closes,
                          "volume": np.full(len(dates), 2e6)}, index=dates)
    window._core.store.insert_bars(InstrumentKey("MSFT"), "file", "1 day", frame)
    for name, card in (("GARCH Lab", "_vol_card"), ("Kalman Lab", "_level_card"),
                       ("Markov Lab", "_chart_card")):
        lab = window.show_page(name)
        wait_for(app, lambda lab=lab: lab._run_result is not None, timeout_s=30)  # first fit
        lab._modes.set_current("Market history")
        lab._on_mode("Market history")
        lab._source.select.set_current("file")
        lab._symbol.set_text("MSFT")
        lab._lookback.set_text("900")
        assert lab._basis.current() == "Adjusted"
        lab._fit()
        subtitle = getattr(lab, card).subtitle
        wait_for(app, lambda s=subtitle: "MSFT" in s.full_text(), timeout_s=30)
        text = subtitle.full_text()
        assert "MSFT · file · traded · " in text, name
        assert " · adjusted prices not stored, so traded" in text, name
        assert not lab._header._status.full_text().startswith("MSFT was imported"), name


# ----------------------------------------------------------------- GARCH Lab

def test_garch_synthetic_fit_shows_truth(qt_app):
    app, window = qt_app
    lab = window.show_page("GARCH Lab")
    lab._days.set_text("400")
    lab._fit()
    wait_for(app, lambda: lab._stats.value_text("observations") == "400")
    assert lab._vol_stack.currentWidget() is lab._series_chart
    assert lab._stats._truth_header.isVisibleTo(lab)          # TRUE column shown
    names = [s.name for p in lab._series_chart._panels for s in p.series]
    assert names == ["Return", "True σ", "Fitted σ"]


def test_garch_market_history_on_synthetic_source(qt_app):
    app, window = qt_app
    lab = window.show_page("GARCH Lab")
    lab._modes.set_current("Market history")
    lab._on_mode("Market history")
    lab._source.select.set_current("synthetic")
    lab._symbol.set_text("SPY")
    lab._lookback.set_text("400")
    lab._fit()
    wait_for(app, lambda: "SPY" in lab._vol_card.subtitle.full_text())
    assert not lab._stats._truth_header.isVisibleTo(lab)      # no truth for real data
    assert not lab._groups["Synthetic"].isVisibleTo(lab)


def test_garch_invalid_input_is_flagged(qt_app):
    app, window = qt_app
    lab = window.show_page("GARCH Lab")
    lab._alpha.set_text("abc")
    lab._fit()
    assert lab._alpha.edit.property("invalid") is True
    assert "must be a number" in lab._header._status.full_text()


# ---------------------------------------------------------------- Kalman Lab

def _kalman_fit(app, lab, days="300"):
    lab._days.set_text(days)
    lab._fit()
    wait_for(app, lambda: lab._run_result is not None
             and len(lab._run_result.log_prices) == int(days))


def test_kalman_local_level_shows_truth_and_ewma(qt_app):
    app, window = qt_app
    lab = window.show_page("Kalman Lab")
    _kalman_fit(app, lab)
    table = lab._stats["Local level"]
    assert table.isVisibleTo(lab) and not lab._stats["Local trend"].isVisibleTo(lab)
    assert table._truth_header.isVisibleTo(lab)               # TRUE column shown
    assert table.value_text("observations") == "300"
    gain = lab._run_result.fit.parameters.steady_state_gain
    assert table.value_text("gain") == f"{gain:.4f}"
    names = [s.name for p in lab._series_chart._panels for s in p.series]
    assert names == ["Close", "True level", "Smoothed (hindsight)", "Filtered level"]
    assert [b.name for b in lab._series_chart._panels[0].bands] == ["95% band"]
    # The chart shows a trailing window; the fit used every close.
    assert len(lab._series_chart._x) == 252
    lab._on_window("ALL")
    assert len(lab._series_chart._x) == 300


def test_kalman_trend_adds_drift_panel(qt_app):
    app, window = qt_app
    lab = window.show_page("Kalman Lab")
    lab._models.set_current("Local trend")
    lab._on_model("Local trend")
    assert lab._slope_sd.isVisibleTo(lab)
    _kalman_fit(app, lab, days="400")
    panels = lab._series_chart._panels
    assert [p.title.split(" ·")[0] for p in panels] == ["Price", "Slope"]
    low, high = lab._series_chart._plots[1].vb.viewRange()[1]
    assert (low, high) == pytest.approx(panels[1].y_limits)      # not the filter's wide start
    assert lab._stats["Local trend"].isVisibleTo(lab)
    assert lab._stats["Local trend"].value_text("drift").endswith("%")


def test_kalman_market_history_on_synthetic_source(qt_app):
    app, window = qt_app
    lab = window.show_page("Kalman Lab")
    wait_for(app, lambda: lab._run_result is not None)        # the first-show fit
    lab._modes.set_current("Market history")
    lab._on_mode("Market history")
    lab._source.select.set_current("synthetic")
    lab._symbol.set_text("SPY")
    lab._lookback.set_text("400")
    lab._fit()
    wait_for(app, lambda: "SPY" in lab._level_card.subtitle.full_text())
    assert not lab._stats["Local level"]._truth_header.isVisibleTo(lab)
    names = [s.name for p in lab._series_chart._panels for s in p.series]
    assert "True level" not in names


def test_kalman_zero_noise_note(qt_app):
    from quant_hub.gui.pages.kalman_lab import _Run
    from quant_hub.models.kalman import fit_local_level, rts_smoother

    app, window = qt_app
    lab = window.show_page("Kalman Lab")
    wait_for(app, lambda: lab._run_result is not None)
    assert not lab._zero_note.isVisibleTo(lab)
    # Positively autocorrelated changes: the fit puts the noise at zero.
    shocks = np.random.default_rng(9).normal(scale=0.01, size=400)
    changes = np.empty_like(shocks)
    changes[0] = shocks[0]
    for t in range(1, len(shocks)):
        changes[t] = 0.3 * changes[t - 1] + shocks[t]
    y = 4.6 + np.cumsum(changes)
    fit = fit_local_level(y)
    assert fit.zero_variances == ("noise_variance",)
    lab._on_done(_Run(pd.bdate_range("2024-01-02", periods=len(y)), y, fit,
                      rts_smoother(fit.filtered), None, None, None, "AR changes"))
    assert lab._zero_note.isVisibleTo(lab)
    assert "Noise σ fit to zero" in lab._zero_note._text.text()
    assert lab._stats["Local level"].value_text("noise_sd") == "≈ 0"
    assert lab._stats["Local level"].value_text("q") == "∞"


def test_kalman_invalid_noise_is_flagged(qt_app):
    app, window = qt_app
    lab = window.show_page("Kalman Lab")
    lab._noise_sd.set_text("0")
    lab._fit()
    assert lab._noise_sd.edit.property("invalid") is True
    assert "must be positive" in lab._header._status.full_text()


# ---------------------------------------------------------------- Markov Lab
def _markov_lab(app, window, **state):
    """The Markov Lab with small inputs saved before its first fit (fits are
    the slow part: the default 2,520-day BIC sweep takes ~4 s)."""
    window._core.state_store.save("markov_lab", {
        "days": "400", "count": "2 regimes", "world": "Two regimes", **state})
    lab = window.show_page("Markov Lab")
    wait_for(app, lambda: lab._run_result is not None, timeout_s=30)
    return lab


def test_markov_lab_synthetic_fit_shows_truth_and_views(qt_app):
    app, window = qt_app
    lab = _markov_lab(app, window)
    run = lab._run_result
    assert run.fit.model.n_regimes == 2 and len(run.returns) == 400
    table = lab._stats[2]
    assert table.isVisibleTo(lab) and table._truth_header.isVisibleTo(lab)
    assert table.value_text("vol1").endswith("%")
    assert table.value_text("bic1") == "not fitted"           # one count, no sweep
    panels = lab._chart._panels
    assert [p.title.split(" ·")[0] for p in panels] == [
        "Price", "Filtered probabilities", "True regime"]
    assert panels[1].stacked and len(panels[0].shades) == 1   # calm isn't tinted
    np.testing.assert_allclose(panels[1].series[1].values, run.filtered.filtered[:, 1])
    # The hindsight views swap the probabilities, never the fit.
    lab._on_view("Smoothed")
    np.testing.assert_allclose(lab._chart._panels[1].series[1].values, run.smoothed[:, 1])
    lab._on_view("Viterbi")
    assert set(np.unique(lab._chart._panels[1].series[0].values)) <= {0.0, 1.0}
    assert lab._run_result is run
    assert lab._transitions.rowCount() == 2 and "(" in lab._transitions.item(0, 1).text()
    assert lab._odds.rowCount() == 2
    # The chart shows a trailing window; the fit used every return.
    lab._on_window("1Y")
    assert len(lab._chart._x) == 252


def test_a_not_connected_error_names_connect_ibkr():
    # G5b (c): the labs, Research and Portfolio say what to press; any other
    # error reads as it is.
    from quant_hub.broker.types import NotConnectedError
    from quant_hub.gui.pages.base import connect_hint
    assert connect_hint(NotConnectedError("not connected to IBKR")) == (
        "not connected to IBKR: press Connect IBKR (top right), or pick another source")
    offline = ("ibkr is offline (not connected to IBKR) and has no stored adjusted MSFT bars "
               "for 2026-01-02..2026-12-04")
    assert connect_hint(offline, "import a positions CSV") == (
        f"{offline}: press Connect IBKR (top right), or import a positions CSV")
    assert connect_hint(ValueError("enter a symbol")) == "enter a symbol"


def test_markov_lab_names_who_chose_the_count(qt_app):
    # G5b item 19: a count picked by hand isn't BIC's.
    app, window = qt_app
    lab = _markov_lab(app, window, count="3 regimes")
    assert "You chose 3 regimes; this world has 2, so " in lab._finding._text.text()


def test_markov_lab_auto_on_market_history(qt_app):
    # The synthetic source's history is GBM: no regimes, so BIC keeps one.
    app, window = qt_app
    lab = _markov_lab(app, window, mode="Market history", count="Auto (BIC)",
                      source="synthetic", symbol="SPY", lookback="600")
    run = lab._run_result
    k = run.fit.model.n_regimes
    assert [f.model.n_regimes for f in run.fits] == [1, 2, 3] and run.truth is None
    table = lab._stats[k]
    assert table.isVisibleTo(lab) and not table._truth_header.isVisibleTo(lab)
    assert "lowest" in table.value_text(f"bic{k}")
    assert [p.title.split(" ·")[0] for p in lab._chart._panels] == [
        "Price", "Filtered probabilities"]
    assert "SPY" in lab._chart_card.subtitle.full_text()
    assert "adjusted" in lab._chart_card.subtitle.full_text()     # the default basis (D38)
    assert lab._transitions.rowCount() == k


def test_markov_lab_fits_the_chosen_price_basis(qt_app):
    app, window = qt_app
    lab = _markov_lab(app, window, mode="Market history", source="synthetic", symbol="SPY",
                      lookback="400", basis="Traded")
    assert lab._basis.current() == "Traded"
    assert " traded " in lab._chart_card.subtitle.full_text()
    lab.on_hide()
    assert window._core.state_store.load("markov_lab")["basis"] == "Traded"


def test_markov_lab_notes(qt_app):
    from dataclasses import replace

    from quant_hub.models.markov import fit_hmm

    app, window = qt_app
    # Two regimes fitted to the three-regime world: no TRUE column to line up.
    lab = _markov_lab(app, window, world="Three regimes")
    assert lab._finding.isVisibleTo(lab) and "this world has 3" in lab._finding._text.text()
    assert not lab._stats[2]._truth_header.isVisibleTo(lab)
    assert not lab._warning.isVisibleTo(lab)
    # EM stopped short, and a regime on the variance floor.
    run = lab._run_result
    stopped = replace(fit_hmm(run.returns, 2, max_iterations=2), at_floor=(0,))
    assert not stopped.converged
    lab._on_done(replace(run, fit=stopped, fits=(stopped,)))
    assert lab._warning.isVisibleTo(lab) and "without converging" in lab._warning._text.text()
    assert "variance floor" in lab._finding._text.text()
    assert lab._stats[2].value_text("iterations").endswith("(stopped)")


# ----------------------------------------------------------------- Portfolio
def _portfolio(app, window, **state):
    """The Portfolio page priced from the synthetic source (no IBKR in tests),
    picked on purpose: saved with D162's mark, so it isn't reset."""
    from quant_hub.services.book import SOURCE_MARK
    window._core.state_store.save("portfolio", {"source": "synthetic", SOURCE_MARK: True,
                                                **state})
    page = window.show_page("Portfolio")
    wait_for(app, lambda: page._view is not None, timeout_s=30)
    return page


def test_portfolio_shows_the_example_before_any_import(qt_app):
    app, window = qt_app
    page = _portfolio(app, window)
    view = page._view
    assert view.snapshot.source == "Example"
    assert page._finding.isVisibleTo(page) and "example portfolio" in page._finding._text.text()
    assert page._tiles["var"]._value.full_text().startswith("$")
    assert page._table.rowCount() == len(view.rows) + 1             # and a cash line
    shares = [float(page._table.item(r, 4).text().rstrip("%")) for r in range(len(view.rows))]
    assert shares == sorted(shares, reverse=True)                   # led by risk


def test_portfolio_regressions_rolling_beta_and_links(qt_app):
    app, window = qt_app
    page = _portfolio(app, window, lags="Off")
    reg = page._view.regressions
    assert reg is not None and reg.dimson_lags == 0
    table = page._regress_table
    assert table.rowCount() == len(reg.fits)
    assert table.item(table.rowCount() - 1, 0).text() == "Portfolio"
    assert table.columnCount() == 5                                  # fits at 1280 px
    assert not page._exposure_table.isVisibleTo(page)                # no factors, no lag
    assert page._rolling_stack.currentWidget() is page._rolling      # the portfolio's
    page._on_regression_row(0)
    assert page._rolling_key == page._regression_keys[0]
    n = len(page._view.report.symbols)
    assert page._links.rowCount() == n * (n - 1) // 2
    page._lags.select.set_current("1 day")
    wait_for(app, lambda: page._view.regressions.dimson_lags == 1, timeout_s=30)
    others = page._exposure_table
    assert others.isVisibleTo(page) and others.horizontalHeaderItem(1).text() == "Lag β"
    assert others.item(0, 1).text() != "—"
    assert page._rolling_key == page._regression_keys[0]             # the choice is kept


def test_portfolio_growth_sleeves_and_what_if(qt_app):
    app, window = qt_app
    page = _portfolio(app, window)
    growth = page._view.growth
    assert growth is not None
    assert page._sleeves.rowCount() == len(growth.sleeves)
    assert page._growth_tiles["growth"].value_text().endswith("%")
    assert not page._book_card.isVisibleTo(page)                     # the example holds no options
    page._on_sleeve_row(1)
    assert page._what_sleeve.current() == page._sleeve_names[1]
    assert "today's size" in page._what_result.text()
    page._what_scale.set_text("lots")
    page._what_scale.committed.emit()
    assert "must be a number" in page._what_result.text()


def test_portfolio_options_book_appears_with_options(qt_app, tmp_path):
    app, window = qt_app
    page = _portfolio(app, window)
    path = tmp_path / "book.csv"
    path.write_text("symbol,quantity,price,account\nSPY,10,500,Brokerage\n"
                    "-SPY271217P450,2,12.50,Brokerage\n", encoding="utf-8")
    page.import_file(path)
    wait_for(app, lambda: page._view.snapshot.name == "book.csv", timeout_s=30)
    assert page._book_card.isVisibleTo(page)
    assert page._view.book.contracts == 1 and page._view.book.delta < 0
    assert page._book_tiles["carry"].value_text().endswith("%")


def test_portfolio_extra_factors_add_beta_columns(qt_app):
    app, window = qt_app
    page = _portfolio(app, window, lags="Off")
    table = page._regress_table
    page._factors.set_text("tlt, gld")
    page._factors.committed.emit()
    wait_for(app, lambda: page._view.regressions.factors == ("TLT", "GLD"), timeout_s=30)
    assert table.horizontalHeaderItem(2).text() == "β SPY"
    others = page._exposure_table
    assert [others.horizontalHeaderItem(c).text() for c in range(others.columnCount())] == [
        "Holding", "β TLT", "β GLD"]                                 # lag off: no lag column
    assert others.rowCount() == table.rowCount()
    page._factors.set_text("QQQ TLT GLD IWM")
    page._factors.committed.emit()
    assert "at most 3" in page._header._status.full_text()


def test_portfolio_imports_a_fidelity_file_and_splits_accounts(qt_app, tmp_path):
    from test_positions_csv import FIDELITY
    app, window = qt_app
    page = _portfolio(app, window)
    path = tmp_path / "Portfolio_Positions.csv"
    path.write_text(FIDELITY, encoding="utf-8")
    page.import_file(path)
    wait_for(app, lambda: page._view.snapshot.source == "Fidelity", timeout_s=30)
    assert page._header._status.full_text().startswith("Imported Portfolio_Positions.csv")
    assert page._warning.isVisibleTo(page) and "expired" in page._warning._text.text()
    page._accounts.select.set_current("ROTH IRA")
    wait_for(app, lambda: page._view.account == "ROTH IRA", timeout_s=30)
    assert [r.symbol for r in page._view.rows] == ["QQQ"]


def test_portfolio_imports_one_export_per_account_together(qt_app, tmp_path):
    from test_positions_csv import view_export
    app, window = qt_app
    page = _portfolio(app, window)
    paths = []
    for name, account in (("ind.csv", "Individual"), ("roth.csv", "ROTH IRA")):
        paths.append(tmp_path / name)
        paths[-1].write_text(view_export(account), encoding="utf-8")
    page.import_files(paths)
    wait_for(app, lambda: page._view.snapshot.name == "ind.csv + roth.csv", timeout_s=30)
    assert page._header._status.full_text().startswith("Imported ind.csv + roth.csv")
    assert "in 2 accounts" in page._header._status.full_text()
    page._accounts.select.set_current("ROTH IRA")
    wait_for(app, lambda: page._view.account == "ROTH IRA", timeout_s=30)

def test_portfolio_offline_uses_the_store_and_flags_a_deciding_day(tmp_path):
    """V0 end to end: IBKR isn't connected, so the page runs on the stored,
    covered bars and says so; one planted +300% day is flagged, the numbers
    without it shown, and the histogram counts it at its edge."""
    from quant_hub.data.ranges import DateRange
    db = tmp_path / "market_data.db"
    store = BarStore(db)
    dates = pd.bdate_range("2025-01-02", periods=300)
    rng = np.random.default_rng(5)
    for symbol in ("AAA", "BBB", "SPY"):
        log_returns = rng.normal(0.0, 0.012, len(dates))
        if symbol == "BBB":
            log_returns[150] = np.log(4.0)
        closes = 50 * np.exp(np.cumsum(log_returns))
        frame = pd.DataFrame({"open": closes, "high": closes, "low": closes, "close": closes,
                              "volume": np.full(len(dates), 1e6)}, index=dates)
        store.insert_bars(InstrumentKey(symbol), "ibkr", "1 day", frame)
        store.add_coverage(InstrumentKey(symbol), "ibkr", "1 day",
                           DateRange(dates[0], dates[-1]))
    store.close()
    app, window = create_app(AppConfig(db_path=db), argv=["test"])
    window.show()
    try:
        window._core.state_store.save("portfolio", {"source": "ibkr", "mode": "Imported"})
        page = window.show_page("Portfolio")
        positions = tmp_path / "positions.csv"
        positions.write_text("symbol,quantity,price\nAAA,100,50\nBBB,10,50\n", encoding="utf-8")
        page.import_file(positions)
        wait_for(app, lambda: page._view is not None
                 and page._view.snapshot.source != "Example", timeout_s=30)
        view = page._view
        assert view.offline_reason == "not connected to IBKR"
        assert view.report.pnl.index[-1] == dates[-1]
        assert view.sessions_missed > 0                       # the bars end months ago
        assert "offline" in page._warning._text.text()
        (day,) = view.report.influence.flagged
        assert day.driver == "BBB" and day.date == dates[150]
        assert page._without.isVisibleTo(page)
        assert "BBB" in page._influence_text.text()
        below, above = page._losses._beyond
        assert len(below) + len(above) == 1
    finally:
        _close(app, window)


def test_portfolio_names_a_split_left_in_the_history(tmp_path):
    """D57: a stored series with an unadjusted 2:1 split is analysed as it is,
    and the page's warning names the holding, the day and the ratio."""
    from quant_hub.data.ranges import DateRange
    db = tmp_path / "market_data.db"
    store = BarStore(db)
    dates = pd.bdate_range("2025-01-02", periods=300)
    rng = np.random.default_rng(6)
    for symbol in ("AAA", "BBB", "SPY"):
        closes = 50 * np.exp(np.cumsum(rng.normal(0.0, 0.012, len(dates))))
        if symbol == "AAA":
            closes[200:] /= 2
        frame = pd.DataFrame({"open": closes, "high": closes, "low": closes, "close": closes,
                              "volume": np.full(len(dates), 1e6)}, index=dates)
        store.insert_bars(InstrumentKey(symbol), "ibkr", "1 day", frame)
        store.add_coverage(InstrumentKey(symbol), "ibkr", "1 day",
                           DateRange(dates[0], dates[-1]))
    store.close()
    app, window = create_app(AppConfig(db_path=db), argv=["test"])
    window.show()
    try:
        window._core.state_store.save("portfolio", {"source": "ibkr", "mode": "Imported"})
        page = window.show_page("Portfolio")
        positions = tmp_path / "positions.csv"
        positions.write_text("symbol,quantity,price\nAAA,100,25\nBBB,10,50\n", encoding="utf-8")
        page.import_file(positions)
        wait_for(app, lambda: page._view is not None
                 and page._view.snapshot.source != "Example", timeout_s=30)
        assert list(page._view.split_gaps) == ["AAA"]
        text = page._warning._text.text()
        assert "AAA has an overnight gap the size of a stock split" in text
        assert f"on {dates[200]:%b %d, %Y} (2:1)" in text
    finally:
        _close(app, window)



# ----------------------------------------------------------------- Valuation
def _valuation(app, window, **state):
    """The Valuation page over a stored filer (no SEC identity in tests, so the
    store serves): the made-up DEMO filings, ten shares."""
    from datetime import datetime

    from quant_hub.providers.sec_edgar import facts_from_companyfacts
    from test_sec_edgar import companyfacts, flow
    core = window._core
    now = datetime.now()
    shares = {"WeightedAverageNumberOfDilutedSharesOutstanding": {"shares": [
        flow(2025, 10.0, "A25")]}}
    core.fundamentals_store.save_tickers({"DEMO": (1234, "DEMO Corp")}, now)
    core.fundamentals_store.save_facts(1234, "DEMO Corp",
                                       facts_from_companyfacts(companyfacts(**shares)), now)
    core.state_store.save("valuation", {"price_source": "synthetic", **state})
    page = window.show_page("Valuation")
    page._identifier.set_text("DEMO")
    page._load(False)
    wait_for(app, lambda: page._result is not None, timeout_s=30)
    return page


def test_valuation_loads_values_prices_saves_and_reopens(qt_app):
    app, window = qt_app
    page = _valuation(app, window)
    assert page._identity_note.isVisibleTo(page)                      # no identity here
    assert page._tiles["value"].value_text().startswith("$")
    assert page._filings.rowCount() == 6                               # five years + trailing
    assert page._projection.rowCount() == 6                            # five years + terminal
    assert page._fields["growth"].text() == "5.7"                      # seeded: the CAGR
    page._get_price()
    wait_for(app, lambda: page._tiles["margin"].value_text() != "—", timeout_s=30)
    assert page._price.text() and "synthetic" in page._price_caption.text()
    assert page._implied.rowCount() == 2
    assert page._implied.item(0, 0).text() == "Flat revenue growth"
    assert page._sources.isVisibleTo(page)                             # provenance, side panel
    page._save()
    wait_for(app, lambda: page._saved.rowCount() == 1 and page._saved_ids, timeout_s=30)
    page._fields["growth"].set_text("1")
    page._reopen(0)
    wait_for(app, lambda: page._saved_note.isVisibleTo(page), timeout_s=30)
    assert "unchanged" in page._saved_note._text.text()
    assert page._fields["growth"].text() == "5.7"                      # the saved assumption


def test_valuation_per_year_paths_overrides_and_bad_input(qt_app):
    app, window = qt_app
    page = _valuation(app, window)
    page._fields["growth"].set_text("10, 8, 6, 4, 2")
    page._recompute()
    assert page._assumed.revenue_growth == pytest.approx([0.10, 0.08, 0.06, 0.04, 0.02])
    before = page._result.value_per_share
    page._fields["net_debt"].set_text("0")
    page._recompute()
    assert page._result.value_per_share > before                       # net debt was 130
    page._fields["growth"].set_text("10 8")
    page._recompute()
    assert "2 values for 5 years" in page._header._status.full_text()


def test_valuation_screen_and_export(qt_app, tmp_path):
    app, window = qt_app
    page = _valuation(app, window)
    page._screen_list.set_text("DEMO NOPE")
    page._run_screen()
    wait_for(app, lambda: page._screen.rowCount() == 2, timeout_s=30)
    assert page._screen.item(0, 0).text() == "DEMO"
    path = tmp_path / "screen.csv"
    page.export_screen(path)
    wait_for(app, lambda: path.exists(), timeout_s=30)
    assert path.read_text(encoding="utf-8").splitlines()[0].startswith("ticker,company")

def test_portfolio_from_ibkr_while_disconnected_says_how_to_connect(qt_app):
    """E1: the button reads the login's accounts; without a connection the
    page says to connect rather than failing quietly."""
    app, window = qt_app
    page = _portfolio(app, window)
    assert page._broker_button.isVisibleTo(page)
    page.load_from_broker()
    wait_for(app, lambda: page._broker_button.isEnabled()
             and "IBKR" in page._header._status.full_text(), timeout_s=30)
    status = page._header._status.full_text()
    assert status == ("IBKR: not connected to IBKR: press Connect IBKR (top right), or import a "
                      "positions CSV.")                        # G5b (c)


def test_portfolio_from_ibkr_keeps_and_analyses_the_read(qt_app):
    """E1 end to end through a stand-in for the account service: the read is
    kept as a snapshot, analysed, and what IBKR's read left out is named."""
    from datetime import datetime

    from quant_hub.broker.types import AccountSummary, BrokerPosition
    from quant_hub.services.accounts import broker_snapshot

    class StandIn:
        def snapshot(self):
            positions = [BrokerPosition("DU0000001", "AAA", "STK", 100, 20.0, 1, "USD"),
                         BrokerPosition("DU0000001", "ESZ6", "FUT", 1, 1.0, 3, "USD")]
            return broker_snapshot(["DU0000001"], positions,
                                   [AccountSummary("DU0000001", "USD", 9_000.0, 1_000.0,
                                                   8_000.0)], datetime.now())

    app, window = qt_app
    page = _portfolio(app, window)
    page._broker_accounts = StandIn()
    page.load_from_broker()
    wait_for(app, lambda: page._view is not None and page._view.snapshot.source == "IBKR",
             timeout_s=30)
    assert page._header._status.full_text().startswith("Read from IBKR: 2 positions")
    assert "net liquidation $9,000" in page._header._status.full_text()
    assert [r.symbol for r in page._view.rows] == ["AAA"]
    assert page._warning.isVisibleTo(page) and "ESZ6" in page._warning._text.text()


# ------------------------------------------------------------------- Markets

def test_markets_synthetic_quotes_add_and_remove(qt_app):
    app, window = qt_app
    markets = window.show_page("Markets")
    markets._source.set_current("synthetic")
    wait_for(app, lambda: all(o is not None for o in markets._outcomes.values()))
    assert markets._table.rowCount() == len(markets._symbols)
    wait_for(app, lambda: markets._header._status.full_text().startswith("Updated "))
    assert markets._header._status.full_text().startswith(   # G5b (b): not "quote(s)"
        f"Updated {len(markets._symbols)} quotes from synthetic at ")
    markets._add_edit.setText("ZZZ")
    markets._add_symbol()
    wait_for(app, lambda: markets._outcomes.get("ZZZ") is not None)
    assert markets._selected == "ZZZ"
    assert markets._d_symbol.text() == "ZZZ" and markets._d_price.text() != "—"
    # G5b item 3: synthetic prices are never stored, so Sync is off and says so.
    assert not markets._sync_button.isEnabled()
    assert markets._d_stored.text() == ("Synthetic prices are made up and never stored: pick "
                                        "another source to sync.")
    markets._source.set_current("ibkr")
    assert markets._sync_button.isEnabled()
    assert markets._d_stored.text().startswith("Nothing stored for ZZZ yet.")
    markets._source.set_current("synthetic")
    markets._remove_selected()
    assert "ZZZ" not in markets._symbols
    assert markets._table.rowCount() == len(markets._symbols)


def test_markets_unavailable_reason_and_stored_history(qt_app):
    app, window = qt_app
    markets = window.show_page("Markets")
    markets._source.set_current("ibkr")                       # not connected in tests
    markets._add_edit.setText("AAA")                          # stored in the temp db
    markets._add_symbol()
    wait_for(app, lambda: isinstance(markets._outcomes.get("AAA"), Exception)
             and "AAA" in markets._stored)
    assert markets._d_badge.text() == "UNAVAILABLE"
    assert markets._d_note.isVisibleTo(markets)
    assert "300 daily bars" in markets._d_stored.text()
    assert markets._chart_button.isVisibleTo(markets)


# --------------------------------------------------------- Return histogram

def _hrh(app, window):
    page = window.show_page("Return histogram")
    wait_for(app, lambda: page._run is not None)
    return page


def test_return_histogram_renders_a_stored_series(qt_app):
    app, window = qt_app
    page = _hrh(app, window)
    d = page._run.distribution
    assert page._series_field.select._menu.actions()[0].text() == "AAA"
    assert page._series_field.current() in ("AAA", "BBB")
    assert f"{d.n:,} daily simple returns" in page._header._status.full_text()
    # The fixture stores traded bars only, so Adjusted falls back and says so.
    assert "adjusted prices not stored, so traded" in page._chart_card.subtitle.full_text()
    assert page._chart_stack.currentWidget() is page._histogram
    assert int(page._histogram._counts.sum()) == d.n
    assert page._stats.value_text("tested") == f"{d.test_n:,}"
    assert page._stats.value_text("verdict").endswith("(JB)")
    assert page._latest_count.value_text() == f"{d.latest.count:,} of {d.n:,}"
    assert page._tails.value_text("t1").startswith(f"{d.tails[0].observed:,} · ")
    assert not page._tests_note.isVisibleTo(page)


def test_return_histogram_settings_rerender(qt_app):
    from quant_hub.data.return_distribution import Frequency, ReturnKind
    app, window = qt_app
    page = _hrh(app, window)
    page._frequency.select.set_current("Weekly")
    wait_for(app, lambda: page._run.distribution.frequency is Frequency.WEEK)
    page._horizon.set_text("2")
    page._horizon.committed.emit()
    page._kind.select.set_current("Log")
    wait_for(app, lambda: page._run.distribution.horizon == 2
             and page._run.distribution.kind is ReturnKind.LOG)
    assert page._stats.value_text("tested").endswith("non-overlapping")
    page._on_view("Q-Q")
    assert page._chart_stack.currentWidget() is page._qq
    assert not page._log_button.isEnabled()
    page._on_view("Histogram")
    page._log_button.setChecked(False)
    assert page._chart_stack.currentWidget() is page._histogram
    assert page._histogram._base == 0.0                       # linear counts now


def test_return_histogram_flags_a_bad_horizon_and_a_short_test_sample(qt_app):
    app, window = qt_app
    page = _hrh(app, window)
    page._horizon.set_text("0")
    page._analyze()
    assert page._horizon.edit.property("invalid")
    assert "at least 1" in page._header._status.full_text()
    page._horizon.set_text("1")
    page._frequency.select.set_current("Monthly")
    page._window.select.set_current("6M")
    wait_for(app, lambda: page._tests_note.isVisibleTo(page))
    assert "need at least 8" in page._tests_note._text.text()
    assert page._stats.value_text("verdict") == "—"


def test_hrh_is_in_the_command_search(qt_app):
    app, window = qt_app
    window._top.search._commands["HRH: go to Return histogram"]()
    assert window._active == "Return histogram"


# -------------------------------------------------------------- Regression

@pytest.fixture
def regression_app(tmp_path):
    """Three related stored series (a market, a growth tilt, a stock), so the
    fits aren't exact as the qt_app fixture's identical bars would be."""
    db = tmp_path / "market_data.db"
    store = BarStore(db)
    dates = pd.bdate_range("2025-01-02", periods=300)
    rng = np.random.default_rng(5)
    market = rng.normal(0, 0.01, len(dates))
    for symbol, r in (("SPY", market), ("QQQ", 1.1 * market + rng.normal(0, 0.005, len(dates))),
                      ("MSFT", 1.2 * market + rng.normal(0, 0.01, len(dates)))):
        closes = 100 * np.exp(np.cumsum(r))
        frame = pd.DataFrame({"open": closes, "high": closes * 1.01, "low": closes * 0.99,
                              "close": closes, "volume": np.full(len(dates), 2e6)}, index=dates)
        store.insert_bars(InstrumentKey(symbol), "ibkr", "1 day", frame)
    store.close()
    app, window = create_app(AppConfig(db_path=db, default_symbol="SPY"), argv=["test"])
    window.show()
    yield app, window
    _close(app, window)


def _regression(app, window):
    page = window.show_page("Regression")
    wait_for(app, lambda: page._result is not None)
    return page


def test_regression_fits_the_stored_series_and_fills_every_card(regression_app):
    app, window = regression_app
    page = _regression(app, window)
    r = page._result
    assert page._target.current() == "MSFT" and page._regressors[0].current() == "SPY"
    assert page._fit_table.rowCount() == 1 and page._fit_table.item(0, 0).text() == "SPY"
    b, se = r.fit.sum("SPY")
    assert page._fit_table.item(0, 1).text() == f"{b:.3f}"
    assert page._fit_table.item(0, 2).text() == f"{se:.3f}"
    assert page._fit_stats.value_text("obs") == f"{r.fit.fit.observations:,}"
    assert page._fit_stats.value_text("blume").startswith(f"{r.blume[0]:.3f}")
    assert page._sampling.rowCount() == 3
    assert page._sampling.item(1, 2).text().startswith("no shift needed")
    assert page._diagnostics.value_text("q") != "—"
    assert page._cross.rowCount() == 1 and page._cross.item(0, 3).text() == "in the fit"
    assert page._influence.rowCount() == 5
    assert page._scatter_stack.currentWidget() is page._scatter
    assert page._scatter_pick.current() == "SPY"
    assert "nothing filled" in page._data_note._text.text()
    assert "daily simple changes" in page._header._status.full_text()


def test_regression_takes_a_spread_and_offsets_by_hand(regression_app):
    app, window = regression_app
    page = _regression(app, window)
    page._minus[1].select.set_current("SPY")
    page._regressors[1].select.set_current("QQQ")
    wait_for(app, lambda: "QQQ − SPY" in page._result.fit.regressors)
    assert page._fit_table.rowCount() == 2
    assert page._sampling.columnCount() == 4
    page._shift_mode.select.set_current("By hand")
    assert page._offsets_box.isVisibleTo(page)
    page._offsets[0].set_text("+1")
    page._offsets[0].committed.emit()
    wait_for(app, lambda: page._result.fit.shifts.get("SPY") == (1,))
    assert page._fit_table.item(0, 5).text() == "+1"
    assert "its β adds the shifts" in page._scatter_card.subtitle.full_text()
    page._offsets[0].set_text("one")
    page._run()
    assert page._offsets[0].edit.property("invalid")
    assert "offsets are whole numbers" in page._header._status.full_text()


def test_regression_drops_a_superseded_result_and_explains_a_refusal(regression_app):
    app, window = regression_app
    page = _regression(app, window)
    shown = page._result
    page._on_done(page._token - 1, None)                        # an older request's result
    assert page._result is shown
    page._window.select.set_current("6M")
    page._frequency.select.set_current("Weekly")
    wait_for(app, lambda: page._result is None)
    assert "sync more history" in page._header._status.full_text()
    assert page._scatter_stack.currentWidget() is page._scatter_empty


def test_regression_is_in_the_command_search_as_hra_and_beta(regression_app):
    app, window = regression_app
    for alias in ("HRA", "BETA"):
        window.show_page("Dashboard")
        window._top.search._commands[f"{alias}: go to Regression"]()
        assert window._active == "Regression"


def test_regression_syncs_only_when_asked(regression_app):
    app, window = regression_app
    page = window.show_page("Regression")
    calls = []

    def sync(symbols, source, years):
        calls.append((symbols, source, years))
        return [f"{s}: 5 adjusted bars ({source})" for s in symbols]

    page._service.sync = sync
    wait_for(app, lambda: page._result is not None)
    assert calls == []                                          # showing and fitting never fetch
    assert page._sync_symbols.text() == "MSFT, SPY"             # the chosen bars, prefilled
    page._sync_span.select.set_current("5Y")
    page._sync_button.click()
    wait_for(app, lambda: calls and page._sync_button.isEnabled())
    assert calls == [(["MSFT", "SPY"], page._sync_source.current(), 5)]
    assert "MSFT: 5 adjusted bars" in page._sync_note._text.text()
    assert not page._no_source.isVisibleTo(page)                # IBKR is on: a source


def test_regression_without_a_source_turns_sync_off(tmp_path):
    # G5b item 2: neither IBKR nor a Massive key; Sync is off and says why.
    app, window = create_app(AppConfig(db_path=tmp_path / "market_data.db",
                                       ibkr_enabled=False), argv=["test"])
    window.show()
    try:
        page = window.show_page("Regression")
        assert page._sync_source.current() in (None, "")
        assert not page._sync_button.isEnabled()
        assert page._no_source.isVisibleTo(page)
        assert page._no_source._text.text().startswith('Sync needs [massive] key = "…"')
    finally:
        _close(app, window)


def test_regression_offsets_parse_and_refuse():
    from quant_hub.gui.pages.regression import parse_offsets
    assert parse_offsets("") == ()
    assert parse_offsets("+1") == (1,)
    assert parse_offsets("-1, +1") == (-1, 1)
    assert parse_offsets(" -2 2 ") == (-2, 2)
    with pytest.raises(ValueError, match="whole numbers"):
        parse_offsets("+1.5")


# ------------------------------------------------------------------- Ratio

def _ratio(app, window):
    page = window.show_page("Ratio")
    wait_for(app, lambda: page._result is not None)
    return page


def test_ratio_draws_the_pair_on_every_card(regression_app):
    app, window = regression_app
    page = _ratio(app, window)
    r = page._result
    assert page._buy.current() == "MSFT" and page._sell.current() == "SPY"
    assert page._ratio_stack.currentWidget() is page._ratio
    assert page._now_z.value_text() == f"{r.analysis.z_now:+.2f}σ"
    assert page._now_walk.value_text() == f"{r.analysis.random_walk_rate:.0%}"
    assert page._vol_stats.value_text("beta") == f"{r.analysis.decomposition.beta:.3f}"
    assert page._reg_stats.value_text("beta").startswith(f"{r.regression.fit.sum('SPY')[0]:.3f}")
    assert "nothing filled" in page._data_note._text.text()
    assert "W = 120" in page._header._status.full_text()
    assert "log scale" in page._ratio._plots[0].titleLabel.text


def test_ratio_swaps_its_legs_and_reruns_on_its_settings(regression_app):
    app, window = regression_app
    page = _ratio(app, window)
    before = page._result.analysis.ratio.iloc[-1]
    page.swap()
    wait_for(app, lambda: page._result.request.numerator == "SPY")
    assert page._result.analysis.ratio.iloc[-1] == pytest.approx(1 / before)
    page._band_window.select.set_current("20")
    wait_for(app, lambda: page._result.analysis.window == 20)
    page._frequency.select.set_current("Weekly")
    wait_for(app, lambda: page._result.request.frequency.value == "week")
    assert page._result.weekly_volatility is None              # a weekly request has no extra
    shown = page._result
    page._on_done(page._token - 1, None)                        # an older request's result
    assert page._result is shown


def test_ratio_opens_the_pair_in_regression(regression_app):
    app, window = regression_app
    page = _ratio(app, window)
    page.open_in_regression()
    assert window._active == "Regression"
    regression = window.show_page("Regression")
    wait_for(app, lambda: regression._result is not None
             and regression._result.request.target == "MSFT"
             and regression._result.fit.regressors == ("SPY",))
    assert regression._regressors[1].current() == "—"


def test_ratio_tests_the_pair_for_cointegration(regression_app):
    app, window = regression_app
    page = _ratio(app, window)
    c = page._result.cointegration
    assert c is not None
    assert page._coint_stats.value_text("ab").startswith(f"{c.a_on_b.test.statistic:+.2f}")
    assert page._coint_stats.value_text("beta") == f"{c.a_on_b.beta:.3f}"
    assert page._coint_stats.value_text("z") == f"{c.causal_z_now:+.2f}σ"
    assert "in hindsight" in page._spread._plots[0].titleLabel.text
    assert not page._spread_reason.isVisibleTo(page)
    if c.a_on_b.half_life is not None and not c.a_on_b.test.rejects():
        assert "not a reversion speed" in page._coint_stats._truths["half"].text()


def test_ratio_is_in_the_command_search_as_gr(regression_app):
    app, window = regression_app
    window._top.search._commands["GR: go to Ratio"]()
    assert window._active == "Ratio"


def test_a_log_scale_panel_labels_its_axis_with_the_values(qt_app):
    from quant_hub.gui.charts import _ValueAxis
    axis = _ValueAxis("right", "ln")
    assert axis.tickStrings([0.0, np.log(2.0), np.log(0.5)], 1.0, 0.1) == ["1", "2", "0.5"]
    assert axis.tickStrings([np.log(8103.0), np.log(665.2), np.log(42.25)], 1.0, 0.1) == [
        "8,103", "665", "42.2"]                       # no e-notation for prices


def test_histogram_counts_on_a_log_axis_read_out_the_normal(qt_app):
    import numpy as np

    from quant_hub.gui.charts import Histogram
    chart = Histogram(axis="percent", bin_fmt="{:+.2%}")
    chart.set_counts(np.array([-0.02, -0.01, 0.0, 0.01, 0.02]), np.array([3, 0, 10, 1]),
                     expected=np.array([2.5, 4.0, 4.0, 2.5]), log_y=True, signed=True)
    assert np.isnan(chart._heights[1])                        # an empty bin isn't drawn
    assert chart._heights[2] == 1.0                           # log10(10)
    assert chart._count_axis.logMode and chart._plot.getAxis("right").isVisible()
    chart._show_readout(0)
    assert "3</b> of 14" in chart._readout.text() and "expects" in chart._readout.text()
    chart.set_data(np.random.default_rng(1).normal(size=200))   # back to densities
    assert not chart._count_mode and not chart._count_axis.logMode


# -------------------------------------------------------------------- charts

def test_stacked_chart_hover_moves_readout(qt_app):
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication

    app, window = qt_app
    lab = window.show_page("GARCH Lab")
    lab._days.set_text("300")
    lab._fit()
    wait_for(app, lambda: lab._stats.value_text("observations") == "300")
    _settle(app)                      # the card grid lays out once more after a render
    chart = lab._series_chart
    before = chart._readout.text()
    viewport = chart._canvas.viewport()
    point = QPointF(viewport.width() * 0.3, viewport.height() * 0.7)
    QApplication.sendEvent(viewport, QMouseEvent(
        QEvent.MouseMove, point, QPointF(viewport.mapToGlobal(point.toPoint())),
        Qt.NoButton, Qt.NoButton, Qt.NoModifier))
    assert chart._readout.text() != before
    assert all(line.isVisible() for line in chart._vlines)


# ----------------------------------------------------------------- Simulator

def _hover(widget, fx: float, fy: float) -> None:
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication

    viewport = widget.viewport()
    point = QPointF(viewport.width() * fx, viewport.height() * fy)
    QApplication.sendEvent(viewport, QMouseEvent(
        QEvent.MouseMove, point, QPointF(viewport.mapToGlobal(point.toPoint())),
        Qt.NoButton, Qt.NoButton, Qt.NoModifier))


def _run_small_simulation(app, sim_page, days="60", paths="200"):
    sim_page._days.set_text(days)
    sim_page._paths.set_text(paths)
    sim_page._run()
    wait_for(app, lambda: sim_page._sim is not None and sim_page._sim.n_days == int(days)
             and sim_page._sim.n_paths == int(paths))


def test_simulator_run_renders_one_consistent_state(qt_app):
    app, window = qt_app
    page = window.show_page("Simulator")
    _run_small_simulation(app, page)
    sim, analysis = page._sim, page._analysis
    assert analysis.history is sim.history                     # D15: same draw everywhere
    assert page._stats.value_text("n_observations") == "61"
    assert page._stats._truth_header.isVisibleTo(page)
    assert page._path_stack.currentWidget() in (page._series_chart, page._fan)
    assert "200 paths" in page._path_card.subtitle.full_text()


def test_simulator_reanalyze_keeps_the_draw(qt_app):
    app, window = qt_app
    page = window.show_page("Simulator")
    _run_small_simulation(app, page)
    sim = page._sim
    page._window.set_text("10")
    page._reanalyze()
    wait_for(app, lambda: page._analysis.vol_window == 10)
    assert page._sim is sim                                    # no re-simulation
    assert "10-day window" in page._header._status.full_text()


def test_simulator_views_and_return_kind(qt_app):
    app, window = qt_app
    page = window.show_page("Simulator")
    _run_small_simulation(app, page)
    page._views.set_current("Monte Carlo")
    page._on_view("Monte Carlo")
    assert page._path_stack.currentWidget() is page._fan
    assert not page._window.isVisibleTo(page)                  # vol window only for the path
    _hover(page._fan._canvas, 0.7, 0.5)
    assert "Sample path" in page._fan._readout.text()
    page._on_returns_kind("Simple")
    assert "simple returns" in page._returns_card.subtitle.full_text()


def test_simulator_invalid_paths_flagged(qt_app):
    app, window = qt_app
    page = window.show_page("Simulator")
    page._paths.set_text("1")
    page._run()
    assert page._paths.edit.property("invalid") is True
    assert "at least 2" in page._header._status.full_text()


# --------------------------------------------------------------- Options Lab

def _manual_lab(app, window, spot="100", vol="20", rate="4"):
    lab = window.show_page("Options Lab")
    u = lab._underlying
    u._source.select.set_current("manual")
    u._spot.set_text(spot)
    u._vol.set_text(vol)
    u._rate.set_text(rate)
    u._edited()
    app.processEvents()
    return lab


def test_options_pricer_prices_and_inverts(qt_app):
    app, window = qt_app
    lab = _manual_lab(app, window)
    pricer = lab._pricer
    pricer._strike.set_text("100")
    pricer._dte.set_text("30")
    pricer._on_mode("Price from σ")
    model_price = float(pricer._hero.text())
    assert 2.0 < model_price < 3.5                      # ATM 30d call, σ 20%, r 4%
    assert pricer._tiles["delta"].value_text().startswith("+0.5")
    # Invert the model's own price: the solver must recover σ = 20%.
    pricer._quote.set_text(f"{model_price:.6f}")
    pricer._on_mode("σ from price")
    assert pricer._hero.text() == "20.00%"


def test_options_lab_prices_from_a_saved_chain_surface(qt_app):
    # C4 offline: a saved chain (synthetic, with parity pairs) becomes the
    # surface every contract is priced from.
    import math

    from quant_hub.models.black_scholes import price_array
    from quant_hub.models.svi import SSVISurface
    from quant_hub.models.vol_surface import SyntheticChainSpec, synthetic_chain

    app, window = qt_app
    truth = SSVISurface(v0=0.25**2, v_inf=0.20**2, kappa=2.0, rho=-0.6, eta=1.2)
    chain = synthetic_chain(truth, SyntheticChainSpec(rate=0.045, dividend_yield=0.015,
                                                      noise=0.0, parity_pairs=5))
    window._core.chain_store.save(chain)
    lab = _manual_lab(app, window)
    card = lab._underlying
    card._symbol.set_text("SYNTH")
    card._vol_modes.set_current("Surface")
    card._on_vol_mode("Surface")
    wait_for(app, lambda: card.surface() is not None)
    assert card._badge.text() == "SURFACE" and not card._vol.isEnabled()
    assert card._spot.text() == "100.00"

    pricer = lab._pricer
    pricer._strike.set_text("95")
    pricer._dte.set_text("91")
    pricer._on_mode("Price from σ")
    point = card.surface().point(95.0, 91.0)
    years = 91 / 365
    true_vol = float(truth.slice(years).implied_vol(math.log(95.0 / point.forward), years))
    assert point.vol == pytest.approx(true_vol, abs=2e-4)
    expected = float(price_array(100.0, 95.0, 91.0, point.rate, point.vol, "call",
                                 point.dividend_yield))
    assert float(pricer._hero.text()) == pytest.approx(expected, abs=1e-4)
    assert "surface" in pricer._stats.value_text("vol")

    lab._on_tab("Strategy")
    strategy = lab._strategy
    strategy.refresh()
    sigmas = [strategy._table.item(r, 4).text() for r in range(strategy._table.rowCount())]
    assert sigmas and all(s.endswith("%") for s in sigmas)
    # A new symbol's surface re-centres the legs, so none sits in a far wing.
    surface = card.surface()
    assert all(not surface.point(leg.strike, leg.dte).extrapolated for leg in strategy._legs)

    card._vol_modes.set_current("Flat σ")
    card._on_vol_mode("Flat σ")
    assert card.surface() is None and card._vol.isEnabled()


def test_options_lab_surface_recentres_strikes_built_at_another_price(qt_app):
    # Live C4 finding: the saved state said "centred on SPY", but that was
    # synthetic SPY at $385, and the real chain's SPY is at $771. A same-name
    # surface far from the strikes' spot must still re-centre them.
    from quant_hub.models.strategy import OptionLeg
    from quant_hub.models.svi import SSVISurface
    from quant_hub.models.vol_surface import SyntheticChainSpec, synthetic_chain

    app, window = qt_app
    truth = SSVISurface(v0=0.25**2, v_inf=0.20**2, kappa=2.0, rho=-0.6, eta=1.2)
    window._core.chain_store.save(synthetic_chain(truth, SyntheticChainSpec(parity_pairs=5)))
    lab = _manual_lab(app, window, spot="385")
    card, strategy = lab._underlying, lab._strategy
    strategy._apply_template()                      # strikes built around $385
    card._centred_on, card._centred_at = "SYNTH", 385.0
    card._symbol.set_text("SYNTH")

    def load_surface():
        card._vol_modes.set_current("Surface")
        card._on_vol_mode("Surface")
        wait_for(app, lambda: card.surface() is not None)
        lab._on_tab("Strategy")
        strategy.refresh()

    load_surface()
    surface = card.surface()
    assert all(0.8 * surface.spot < leg.strike < 1.2 * surface.spot for leg in strategy._legs)
    assert all(not surface.point(leg.strike, leg.dte).extrapolated for leg in strategy._legs)
    assert "strikes re-centred on spot" in lab._header._status.full_text()

    # A far-wing leg is priced, and its vol is flagged as extrapolated.
    strategy._legs.append(OptionLeg("put", 40.0, 30.0, 1))
    strategy.refresh()
    flagged = strategy._table.item(strategy._table.rowCount() - 1, 4)
    assert flagged.text().endswith(" *") and "Extrapolated" in flagged.toolTip()
    assert not strategy._table.item(0, 4).text().endswith("*")

    # Reloading the same symbol at the same spot keeps the user's strikes.
    card._vol_modes.set_current("Flat σ")
    card._on_vol_mode("Flat σ")
    load_surface()
    assert strategy._legs[-1].strike == 40.0
    assert "re-centred" not in lab._header._status.full_text()


def test_options_lab_surface_without_a_saved_chain_says_where_to_get_one(qt_app):
    app, window = qt_app
    lab = _manual_lab(app, window)
    card = lab._underlying
    card._symbol.set_text("QQQ")
    card._on_vol_mode("Surface")
    wait_for(app, lambda: "Volatility Lab" in lab._header._status.full_text())
    assert card.surface() is None


def test_options_pricer_live_update_and_error_card(qt_app):
    app, window = qt_app
    lab = _manual_lab(app, window)
    pricer = lab._pricer
    pricer._on_mode("Price from σ")
    pricer._strike.edit.setText("110")
    pricer._strike.edit.textEdited.emit("110")         # typing, not Enter
    wait_for(app, lambda: "K=110" in pricer._chart_card.subtitle.full_text())
    pricer._quote.set_text("150")                       # above the call's bound S·e^(−qT)
    pricer._on_mode("σ from price")
    assert pricer._chart_stack.currentWidget() is pricer._error
    assert lab._header._status.property("role") == "statusError"


def test_options_strategy_template_slider_and_legs(qt_app):
    app, window = qt_app
    lab = _manual_lab(app, window)
    lab._tabs.set_current("Strategy")
    lab._on_tab("Strategy")
    strategy = lab._strategy
    strategy._template.select.set_current("Iron condor")
    assert len(strategy._legs) == 4 and strategy._table.rowCount() == 4
    assert strategy._tiles["max_loss"].value_text().startswith("-")
    strategy._slider.setValue(10)
    assert strategy._horizon_label.text() == "T + 10d"
    assert len(strategy._chart._curves) == 2            # expiry + T+10d
    strategy._new_strike.set_text("120")
    strategy._add_leg()
    assert len(strategy._legs) == 5
    strategy._table.selectRow(4)
    strategy._remove_leg()
    assert len(strategy._legs) == 4


def test_options_monte_carlo_runs_and_goes_stale(qt_app):
    app, window = qt_app
    lab = _manual_lab(app, window)
    lab._pricer._on_mode("Price from σ")
    mc = lab._monte_carlo
    mc._paths = "10K"
    mc.run()
    wait_for(app, lambda: mc._result is not None)
    assert mc._badge.text() in ("CONSISTENT", "OUTSIDE 95%")
    assert mc._stack.currentWidget() is mc._chart
    lab._underlying._spot.set_text("101")
    lab._underlying._edited()
    assert mc._badge.text() == "STALE"


def test_options_load_recentres_and_flags_edits(qt_app):
    app, window = qt_app
    lab = window.show_page("Options Lab")
    u = lab._underlying
    u._symbol.set_text("SPY")
    u._source.select.set_current("synthetic")          # triggers a load
    wait_for(app, lambda: u._snapshot is not None)
    spot = u._snapshot.spot
    assert u._badge.text() == "LOADED"
    assert abs(float(lab._pricer._strike.text()) - spot) <= spot * 0.05   # re-centred
    # G5b item 23: EDITED means typed. A value the page sets isn't.
    u._spot.set_text(f"{spot + 1:.2f}")
    u._edited()
    assert u._badge.text() == "LOADED"
    from PySide6.QtTest import QTest
    QTest.keyClicks(u._spot.edit, "5")
    u._edited()
    assert u._badge.text() == "EDITED"
    u._on_loaded(u._snapshot)                          # Load clears it
    assert u._badge.text() == "LOADED"



def test_options_lab_flat_after_surface_keeps_the_chains_spot(qt_app):
    # G5b item 23: Flat σ after Surface moves no number, and nothing reads as
    # typed: the subtitle names the chain's spot.
    from quant_hub.models.svi import SSVISurface
    from quant_hub.models.vol_surface import SyntheticChainSpec, synthetic_chain
    app, window = qt_app
    truth = SSVISurface(v0=0.25**2, v_inf=0.20**2, kappa=2.0, rho=-0.6, eta=1.2)
    window._core.chain_store.save(synthetic_chain(truth, SyntheticChainSpec(
        rate=0.045, dividend_yield=0.015, noise=0.0, parity_pairs=5)))
    u = window.show_page("Options Lab")._underlying
    u._source.select.set_current("synthetic")
    u._symbol.set_text("SYNTH")
    u._load()
    wait_for(app, lambda: u._snapshot is not None and u._snapshot.symbol == "SYNTH")
    u._vol_modes.set_current("Surface")
    u._on_vol_mode("Surface")
    wait_for(app, lambda: u.surface() is not None)
    assert u._badge.text() == "SURFACE"
    u._vol_modes.set_current("Flat σ")
    u._on_vol_mode("Flat σ")
    assert u._spot.text() == "100.00"                          # the chain's, kept
    assert u._badge.text() == "LOADED"
    assert "spot: the chain's" in u.subtitle.full_text()

def test_options_state_round_trip_keeps_saved_shape(qt_app):
    """The saved shape predates the Qt UI; keeping it keeps users' inputs."""
    app, window = qt_app
    lab = _manual_lab(app, window)
    lab.on_hide()
    saved = lab._state_store.load("options_lab")
    assert set(saved) == {"market", "pricer", "strategy", "monte_carlo", "tab"}
    assert saved["pricer"]["mode"] in ("price from vol", "vol from price")
    assert saved["monte_carlo"]["paths"] in ("10,000", "100,000", "1,000,000")


# ------------------------------------------------------------ Volatility Lab

def _fitted_vol_lab(app, window):
    lab = window.show_page("Volatility Lab")              # fits the defaults on first show
    wait_for(app, lambda: lab._fit is not None)
    return lab


def test_vol_lab_fit_fills_every_view_and_diagnostics(qt_app):
    app, window = qt_app
    lab = _fitted_vol_lab(app, window)
    assert lab._table.rowCount() == len(lab._fit.slices) == 6
    assert lab._checks.value_text("butterfly").startswith("ok")
    assert lab._checks.value_text("calendar").startswith("ok")
    assert len(lab._smiles._panels) == 6
    assert lab._surface._values.shape[0] == 6
    for view, widget in (("Term structure", lab._term), ("Surface", lab._surface_view),
                         ("Smiles", lab._smiles)):
        lab._on_view(view)
        assert lab._stack.currentWidget() is widget
    assert lab._surface_stack.currentWidget() is lab._surface   # heatmap by default
    _hover(lab._surface._canvas, 0.4, 0.5)
    assert "IV" in lab._surface._readout.text() and "k/√θ" in lab._surface._readout.text()


def test_vol_lab_3d_toggle(qt_app):
    # Wiring only: Chromium's drawing is checked in a fresh process below.
    app, window = qt_app
    lab = _fitted_vol_lab(app, window)
    assert lab._mesh is not None and lab._mesh.true_iv is not None
    assert lab._checks.value_text("mesh_butterfly").startswith("ok")
    assert lab._checks.value_text("mesh_calendar").startswith("ok")
    lab._on_view("Surface")
    lab._surface_modes.set_current("3D")
    lab._on_surface_mode("3D")
    surface = lab._surface3d
    assert surface is not None and lab._surface_stack.currentWidget() is surface
    assert "fitted expiries" in lab._mesh_label.text()
    lab._on_surface_mode("Heatmap")
    assert lab._surface_stack.currentWidget() is lab._surface


def test_vol_lab_prices_a_synthetic_fits_variance(qt_app):
    # VARIANCE I4: √K_var on the term structure, and the premium cards
    # priced against the history the overlay loads, fit by fit (D15).
    from dataclasses import replace

    from quant_hub.gui.pages.volatility_lab import _NOT_LOADED, _Priced
    app, window = qt_app
    lab = _fitted_vol_lab(app, window)
    names = [c.name for c in lab._term_chart._curves]
    assert "√K_var (fit)" in names and lab._term_chart._band is not None
    kvar = lab._term_chart._curves[names.index("√K_var (fit)")]
    assert list(kvar.y) == [e.smile.vol for e in lab._variance.expiries]
    assert not any(kvar.hollow)                       # ~20% from the wings at 21 strikes
    lab._on_view("Term structure")
    _hover(lab._term_chart._canvas, 0.5, 0.5)
    readout = lab._term_chart._readout.text()
    assert "√K_var (fit)" in readout and "Quote sum bid–ask" in readout
    assert readout.count("%") >= 4                    # the band reads in percent too
    assert lab._premium_stack.currentWidget() is lab._premium_empty
    assert lab._premium_empty._title.text() == _NOT_LOADED[0]

    lab._source.set_current("synthetic")              # picked: the default is ibkr (D162)
    lab._premium_load.click()                         # the overlay's source: synthetic SPY
    wait_for(app, lambda: lab._premium is not None, timeout_s=30)
    assert lab._premium_inputs == ("SPY", "synthetic", 1825)
    view = lab._premium
    assert lab._context is view.context is not None   # one GARCH: the chart's is the card's
    assert "GARCH forecast · SPY" in [c.name for c in lab._term_chart._curves]
    assert (view.symbol, view.realized_symbol) == ("SYNTH", "SPY")
    assert lab._premium_stack.currentWidget() is lab._premium_body
    assert lab._premium_table.rowCount() == len(lab._fit.slices) == 6
    for key in ("kvar", "quotes"):
        assert lab._premium_tiles[key].value_text().endswith("%")
    for key in ("garch", "trailing"):
        assert lab._premium_tiles[key].value_text().endswith("pts")
    assert lab._history_stack.currentWidget() is lab._history_empty
    assert "synthetic chain has no history" in lab._history_empty._body.text()

    # A late result for a replaced fit is dropped.
    lab._on_priced(_Priced(replace(lab._fit), None, "stale"))
    assert lab._premium is view and lab._premium_stack.currentWidget() is lab._premium_body

    # A refit is repriced against the same history, and blank until then.
    before = lab._fit
    lab._on_method("SSVI")
    wait_for(app, lambda: lab._fit is not before and lab._premium is not None, timeout_s=30)
    assert [e.implied.total for e in lab._premium.expiries] == [
        e.smile.total for e in lab._variance.expiries]
    assert lab._premium is not view and lab._context is lab._premium.context


def test_vol_lab_prices_stored_chains_against_another_symbols_bars(tmp_path):
    # SPX's stored chains, a snapshot a day, against SPY's stored bars (decision
    # 3), offline: the newest snapshot on the page, and the history filled.
    from dataclasses import replace
    from datetime import date, datetime, time

    from quant_hub.data.ranges import DateRange
    from quant_hub.data.trading_calendar import trading_days
    from quant_hub.models.svi import SSVISurface
    from quant_hub.models.vol_surface import SyntheticChainSpec, synthetic_chain
    from quant_hub.storage.chain_store import ChainStore

    db = tmp_path / "market_data.db"
    bars = BarStore(db)
    dates = pd.bdate_range("2024-01-02", "2025-12-31")
    closes = 450 * np.exp(np.cumsum(np.random.default_rng(3).normal(0, 0.009, len(dates))))
    frame = pd.DataFrame({"open": closes, "high": closes, "low": closes, "close": closes,
                          "volume": np.full(len(dates), 1e6)}, index=dates)
    bars.insert_bars(InstrumentKey("SPY"), "ibkr", "1 day", frame)
    bars.add_coverage(InstrumentKey("SPY"), "ibkr", "1 day", DateRange(dates[0], dates[-1]))
    bars.close()
    chains = ChainStore(db)
    surface = SSVISurface(v0=0.16**2, v_inf=0.18**2, kappa=2.0, rho=-0.7, eta=1.0)
    days = trading_days(date(2025, 6, 2), date(2025, 9, 30))
    for i, day in enumerate(days):
        spec = SyntheticChainSpec(spot=6000, seed=i, k_range_sd=(-6, 3), strikes_per_expiry=31)
        chain = synthetic_chain(surface, spec, as_of=datetime.combine(day, time(10)))
        chains.save(replace(chain, symbol="SPX", source="ibkr"))
    chains.close()

    app, window = create_app(AppConfig(db_path=db), argv=["test"])
    window.show()
    try:
        lab = window._pages["Volatility Lab"]          # built at launch (D55), not shown yet
        lab._on_mode("Market chain")
        lab._chain_source.select.set_current("stored")
        lab._fields["chain_symbol"].set_text("SPX")
        lab._source.set_current("ibkr")
        lab._symbol.set_text("SPY")
        lab._lookback.set_text("730")
        window.show_page("Volatility Lab")             # fits the newest stored SPX chain
        wait_for(app, lambda: lab._fit is not None, timeout_s=30)
        assert lab._snapshot is not None and lab._fit.chain.as_of.date() == days[-1]
        lab._premium_load.click()
        wait_for(app, lambda: lab._premium is not None, timeout_s=60)
        view = lab._premium
        assert (view.symbol, view.realized_symbol, view.source) == ("SPX", "SPY", "ibkr")
        assert view.days_with_snapshots == len(days)
        # The overlay is as of the chain's day, not the bars' December end.
        assert lab._context is view.context
        assert lab._context.history_end.date() == days[-1]
        assert "2025-09-30" in lab._context_label.text()
        assert any("not connected to IBKR" in n for n in view.notes)
        # The bars reach back past the longest expiry's trailing window.
        assert view.expiries[-1].dte == 365
        assert all(e.garch is not None and e.trailing is not None for e in view.expiries)
        assert lab._premium_table.rowCount() == 6

        # Every window has closed (the bars run to December), so the history
        # is complete, with its mean, and today ranks among the earlier days.
        assert len(view.ex_post.points) == len(days) and view.ex_post.pending == 0
        assert lab._history_stack.currentWidget() is lab._history_body
        assert len(lab._history_chart._panels) == 2
        assert lab._history_tiles["mean"].value_text().endswith("pts")
        assert lab._history_tiles["percentile"].value_text()[:-2].isdigit()
        assert lab._history_tiles["windows"].value_text() == f"{len(days)} complete"
        _hover(lab._history_chart._canvas, 0.5, 0.3)
        assert "Realized after" in lab._history_chart._readout.text()
    finally:
        _close(app, window)


def test_curve_chart_draws_hollow_points(qt_app):
    # A point that's mostly extrapolated is an outline: the surface inside it.
    import pyqtgraph as pg

    from quant_hub.gui.charts import Curve, CurveChart
    from quant_hub.gui.theme import PALETTE
    chart = CurveChart()
    chart.set_curves([Curve("K", np.array([7.0, 30.0]), np.array([0.2, 0.21]),
                            PALETTE.series_2, marker="o", hollow=(True, False))])
    (scatter,) = [i for i in chart._items if isinstance(i, pg.ScatterPlotItem)]
    fills = [p.brush().color().name() for p in scatter.points()]
    assert fills == [PALETTE.surface.lower(), PALETTE.series_2.lower()]


_DRAW_3D = """
import sys, time
from pathlib import Path
from quant_hub.app import create_app
from quant_hub.config import AppConfig

app, window = create_app(AppConfig(db_path=Path(sys.argv[1])), argv=["test"])
window.show()
native_id = window.winId()
lab = window.show_page("Volatility Lab")
deadline = time.perf_counter() + 90
def wait(condition):
    while not condition():
        if time.perf_counter() > deadline:
            print("timed out"); sys.exit(1)
        app.processEvents(); time.sleep(0.005)
wait(lambda: lab._fit is not None)
lab._on_view("Surface")
lab._on_surface_mode("3D")
surface = lab._surface3d
drawn = []
surface.rendered.connect(lambda: drawn.append(True))
wait(lambda: drawn or not surface._loading._title.text().startswith("Loading"))
assert window.winId() == native_id, "first 3D view recreated the main window"
outcome = "drawn" if drawn else surface._loading._body.text()
print("RESULT: " + " ".join(outcome.split()))
app.aboutToQuit.emit()
"""


def test_vol_lab_3d_draws_in_a_fresh_process(tmp_path):
    # Offscreen Chromium is most reliable for the first web view in a
    # process (later views in a long test run can lose WebGL), so the real
    # draw runs in its own process; the app itself has one window. Even then,
    # offscreen WebGL sometimes can't compile shaders: that's the test
    # environment, so it skips with the reason. A hang, or any other plotly
    # error, fails.
    import subprocess
    import sys

    result = subprocess.run(
        [sys.executable, "-c", _DRAW_3D, str(tmp_path / "market_data.db")],
        capture_output=True, text=True, timeout=180,
        env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
    outcome = next((line[len("RESULT: "):] for line in result.stdout.splitlines()
                    if line.startswith("RESULT: ")), None)
    assert outcome is not None, result.stdout + result.stderr      # e.g. timed out
    if outcome != "drawn" and ("WebGL" in outcome or "shader" in outcome):
        pytest.skip(f"no working WebGL offscreen here: {outcome[:120]}")
    assert outcome == "drawn"


def test_vol_lab_3d_needs_two_expiries(qt_app):
    app, window = qt_app
    lab = _fitted_vol_lab(app, window)
    first = lab._fit
    lab._fields["expiries"].set_text("30")
    lab._run()
    wait_for(app, lambda: lab._fit is not first)
    assert lab._mesh is None
    lab._on_view("Surface")
    lab._on_surface_mode("3D")
    assert lab._surface_stack.currentWidget() is lab._surface_empty
    assert "two fitted expiries" in lab._surface_empty._body.text()
    assert lab._checks.value_text("mesh_butterfly") == "—"


def test_surface_figure_is_plain_json():
    import json

    from quant_hub.gui.surface3d import surface_figure
    from quant_hub.models.svi import SSVISurface
    from quant_hub.models.vol_surface import (
        SyntheticChainSpec,
        fit_surface,
        surface_mesh,
        synthetic_chain,
    )
    truth = SSVISurface(v0=0.25**2, v_inf=0.20**2, kappa=2.0, rho=-0.6, eta=1.2)
    mesh = surface_mesh(fit_surface(synthetic_chain(truth, SyntheticChainSpec(seed=2))), truth)
    figure = surface_figure(mesh)
    text = json.dumps(figure, allow_nan=False)      # NaN would not be valid JSON
    assert [t["name"] for t in figure["data"]] == [
        "SVI surface", "Fitted expiries", "True SSVI", "Bid–ask", "Quotes (mid)"]
    surface = figure["data"][0]
    assert len(surface["z"]) == len(mesh.dte) and len(surface["z"][0]) == len(mesh.z)
    assert figure["layout"]["scene"]["uirevision"] == "surface"
    assert len(text) < 400_000


def test_vol_lab_market_chain_from_stored_snapshot(qt_app):
    # Market mode end to end without a broker: a saved snapshot (here a
    # synthetic chain with parity pairs and provider IVs) through "stored".
    from dataclasses import replace

    from quant_hub.models.svi import SSVISurface
    from quant_hub.models.vol_surface import SyntheticChainSpec, synthetic_chain

    app, window = qt_app
    truth = SSVISurface(v0=0.25**2, v_inf=0.20**2, kappa=2.0, rho=-0.6, eta=1.2)
    chain = synthetic_chain(truth, SyntheticChainSpec(parity_pairs=5, dividend_yield=0.02))
    chain = replace(chain, quotes=tuple(replace(q, reference_iv=0.2) for q in chain.quotes))
    snapshot = window._core.chain_store.save(chain)

    lab = _fitted_vol_lab(app, window)
    lab._on_mode("Market chain")
    assert lab._groups["Market chain"].isVisibleTo(lab)
    assert not lab._groups["Synthetic"].isVisibleTo(lab)
    lab._chain_source.select.set_current("stored")
    lab._fields["chain_symbol"].set_text("SYNTH")
    first = lab._fit
    lab._run()
    wait_for(app, lambda: lab._fit is not first)
    assert lab._truth is None and lab._snapshot == snapshot
    assert lab._table.horizontalHeaderItem(2).text() == "IBKR"
    assert lab._table.item(0, 2).text() == "20.00%"
    assert lab._carry_card.isVisibleTo(lab) and lab._carry_table.rowCount() == 6
    assert "snapshot #" in lab._header._status.full_text()
    assert lab._checks.value_text("itm") == "30"            # 6 expiries x 5 ITM sides
    assert lab._mesh is not None and lab._mesh.true_iv is None

    lab._on_mode("Synthetic")
    second = lab._fit
    lab._run()
    wait_for(app, lambda: lab._fit is not second)
    assert lab._table.horizontalHeaderItem(2).text() == "True"
    assert not lab._carry_card.isVisibleTo(lab)


def test_vol_lab_fit_method_toggle_refits_the_same_chain(qt_app):
    app, window = qt_app
    lab = _fitted_vol_lab(app, window)
    assert lab._method == "SVI" and lab._fit.method == "svi"     # the default (D35)
    chain = lab._fit.chain
    lab._methods.set_current("SSVI")
    lab._on_method("SSVI")
    wait_for(app, lambda: lab._fit.method == "ssvi")
    assert lab._fit.chain is chain                                # refit, not refetched
    assert lab._fit_card.subtitle.full_text().startswith("Joint SSVI")
    assert lab._fit.butterfly_free and lab._fit.calendar_free
    lab._on_method("SVI")
    wait_for(app, lambda: lab._fit.method == "svi")
    assert lab._fit_card.subtitle.full_text().startswith("Independent SVI")


def test_vol_lab_stored_without_snapshot_says_so(qt_app):
    app, window = qt_app
    lab = _fitted_vol_lab(app, window)
    lab._on_mode("Market chain")
    lab._chain_source.select.set_current("stored")
    lab._fields["chain_symbol"].set_text("QQQ")
    lab._run()
    wait_for(app, lambda: "no saved QQQ chain" in lab._header._status.full_text())
    assert all(w.isEnabled() for w in lab._run_buttons())


def test_vol_lab_rejects_bad_expiries(qt_app):
    app, window = qt_app
    lab = _fitted_vol_lab(app, window)
    lab._fields["expiries"].set_text("7, thirty")
    lab._run()
    assert lab._fields["expiries"].edit.property("invalid") is True
    assert "comma-separated" in lab._header._status.full_text()


def test_vol_lab_history_overlay(qt_app):
    app, window = qt_app
    lab = _fitted_vol_lab(app, window)
    lab._source.set_current("synthetic")
    lab._symbol.set_text("SPY")
    lab._lookback.set_text("800")
    lab._load_history()
    wait_for(app, lambda: lab._context is not None)
    names = [c.name for c in lab._term_chart._curves]
    assert any(name.startswith("GARCH forecast") for name in names)
    assert "GARCH" in lab._context_label.text()


def test_vol_lab_heavy_noise_still_renders(qt_app):
    app, window = qt_app
    lab = _fitted_vol_lab(app, window)
    lab._fields["spread"].set_text("40")
    lab._fields["noise"].set_text("2")
    first = lab._fit
    lab._run()
    wait_for(app, lambda: lab._fit is not first)
    assert lab._header._status.property("role") == "statusInfo"
    assert lab._table.rowCount() == len(lab._fit.slices)


# ----------------------------------------------------------------- Hedge Lab

def _seed_hedge_series(core, vix=True):
    """Made-up French market and bills for 1990–1996, and VIX if asked."""
    from quant_hub.data.series import FetchedSeries, SeriesMeta
    dates = pd.bdate_range("1990-01-02", "1996-12-31")
    rng = np.random.default_rng(9)
    excess = rng.normal(0.0003, 0.01, len(dates))
    excess[600:660] -= 0.006                               # a slide

    def series(source, name, values, unit="fraction"):
        meta = SeriesMeta(source, name, name, unit, "daily", "made up")
        return FetchedSeries(meta, tuple(d.strftime("%Y-%m-%d") for d in dates),
                             tuple(float(v) for v in values))
    fetched = [series("french", "ff3.mkt_rf", excess),
               series("french", "ff3.rf", np.full(len(dates), 0.0002))]
    if vix:
        fetched.append(series("fred", "vixcls", np.full(len(dates), 18.0), unit="percent"))
    core.series_store.save(fetched, pd.Timestamp("2026-11-04").to_pydatetime(), "h")


def _run_hedges(app, page, beta="0.90"):
    page._beta.set_text(beta)
    page._run()
    wait_for(app, lambda: page._outcome is not None, timeout_s=120)


def test_the_hedge_lab_runs_every_hedge_and_shows_the_selected_one(qt_app):
    app, window = qt_app
    _seed_hedge_series(window._core)
    page = window.show_page("Hedge Lab")
    assert page._beta.text() == "1.00"                      # Quant Hub's book suggests no β
    _run_hedges(app, page)
    assert page._table.rowCount() == 16 * 3                  # decision 2's list at three sizes
    assert not page._missing.isVisibleTo(page)
    assert "flat smile, ρ = 1" in page._shape_note._text.text()   # no stored chain
    put = next(i for i, r in enumerate(page._rows)
               if r.candidate.name == "Put 10% OTM, 3 mo" and r.size == 1.0)
    page._table.selectRow(put)
    app.processEvents()
    assert page._stats.value_text("rolls") != "—" and page._stats.value_text("today") != "—"
    assert page._crashes.rowCount() >= 1 and page._crashes.item(0, 0).text().startswith("199")
    assert "Put 10% OTM, 3 mo at 100%" in page._growth_card.subtitle.full_text()
    cash = next(i for i, r in enumerate(page._rows) if r.candidate.name == "Cash")
    page._table.selectRow(cash)
    app.processEvents()
    assert page._stats.value_text("rolls") == "—"           # not an option program


def test_the_hedge_lab_names_what_its_option_hedges_are_missing(qt_app):
    app, window = qt_app
    _seed_hedge_series(window._core, vix=False)
    page = window.show_page("Hedge Lab")
    _run_hedges(app, page, beta="1.00")
    assert page._table.rowCount() == 4 * 3                   # trend ×2, vol targeting, cash
    assert page._missing.isVisibleTo(page)
    assert "Fetch FRED series" in page._missing._text.text()
    assert "Put 5% OTM, 1 mo" in page._missing._text.text()
    page._beta.set_text("lots")
    page._run()
    assert page._header._status.full_text().startswith("β")  # the field names itself


def test_the_hedge_lab_runs_todays_mix_from_the_book(qt_app, tmp_path):
    # D89: today's mix is core.book's: the newest Portfolio snapshot with
    # Portfolio's settings.
    from book_fixtures import bars, export
    app, window = qt_app
    core = window._core
    _seed_hedge_series(core)
    bars(core.store, end=pd.Timestamp.today().normalize())
    core.state_store.save("portfolio", {"source": "file", "benchmark": "SPY",
                                        "lookback": "730", "rate": "4.0"})
    path = tmp_path / "positions.csv"
    path.write_text(export("10/22/2026", {"AAA": 40, "BBB": 20, "CCC": 10}, 3000),
                    encoding="utf-8")
    core.portfolio.import_positions(path)
    page = window.show_page("Hedge Lab")
    page._book.select.set_current("Today's mix")
    _run_hedges(app, page, beta="1.00")
    assert page._table.rowCount() > 0
    assert not page._header._status.property("role") == "statusError"


# -------------------------------------------------------------------- What-if

def _whatif_book(core, tmp_path, **settings):
    """Made-up bars under "file" ending today, one imported export, and the
    Portfolio settings record pointing at them."""
    from book_fixtures import bars, export
    bars(core.store, end=pd.Timestamp.today().normalize())
    core.state_store.save("portfolio", {"source": "file", "benchmark": "SPY",
                                        "lookback": "730", "rate": "4.0", **settings})
    path = tmp_path / "positions.csv"
    path.write_text(export("10/22/2026", {"AAA": 40, "BBB": 20, "CCC": 10}, 3000),
                    encoding="utf-8")
    core.portfolio.import_positions(path)


def test_the_whatif_page_builds_compares_and_saves_vectors(qt_app, tmp_path):
    app, window = qt_app
    _whatif_book(window._core, tmp_path)
    page = window.show_page("What-if")
    wait_for(app, lambda: page._ctx is not None, timeout_s=60)
    assert list(page._vectors) == ["Today"] and page._context_note.isVisibleTo(page)
    assert "newest snapshot on Portfolio" in page._context_note._text.text()

    for builder, value in (("Index and cash", "70"), ("Picks netted into the core", "0.90"),
                           ("Today, picks to a total", "15")):
        page._builder.select.set_current(builder)
        page._on_builder(builder)
        assert page._params[builder].isVisibleTo(page)
        page._params[builder].set_text(value)
        page._build()
    page._name.set_text("Barbell")
    page._editor.setPlainText("SPY 50\nBBB 10")
    page._add_typed()
    assert list(page._vectors) == ["Today", "SPY 70%", "Netted at β 0.90", "Picks at 15%",
                                   "Barbell"]
    page._list.selectRow(3)
    page._remove()
    assert "Picks at 15%" not in page._vectors

    page._editor.setPlainText("SPY sixty")
    page._add_typed()
    assert page._header._status.full_text().startswith("line 1")      # refused, by line

    page._builder.select.set_current("The four references")
    page._build()
    wait_for(app, lambda: len(page._vectors) == 8, timeout_s=60)
    page._compare()
    wait_for(app, lambda: page._last is not None, timeout_s=120)
    # No grader in Quant Hub alone: the Fails and Warns rows aren't shown.
    assert page._table.columnCount() == 1 + 8 and page._table.rowCount() == 9
    labels = [page._table.item(r, 0).text() for r in range(page._table.rowCount())]
    assert labels[0] == "β ± SE" and "Fails" not in labels
    assert page._sharpe_note.isVisibleTo(page) and page._notes.isVisibleTo(page)
    assert "Fetch Ken French factors" in page._notes._text.text()     # why crash stress is blank
    assert page._risk.columnCount() == 1 + 8

    page._name.set_text("Barbell")
    page._editor.setPlainText("SPY 50\nBBB 10")
    page._save_set()
    wait_for(app, lambda: page._sets.current() == "Barbell", timeout_s=30)
    del page._vectors["Barbell"]
    page._load_set()
    assert page._vectors["Barbell"] == {"SPY": 0.5, "BBB": 0.1}
    page._delete_set()
    wait_for(app, lambda: page._sets.current() == "(no saved sets)", timeout_s=30)


def test_the_whatif_page_says_what_todays_book_needs(qt_app, tmp_path):
    app, window = qt_app
    _whatif_book(window._core, tmp_path, lookback="two years")
    page = window.show_page("What-if")
    wait_for(app, lambda: not page._loading, timeout_s=30)
    assert page._ctx is None
    status = page._header._status.full_text()
    assert "can't be read" in status and "Lookback" in status
    page._compare()
    assert page._header._status.full_text().startswith("Load today's book")


def test_whatif_reads_the_book_again_when_it_changes(qt_app, tmp_path):
    # B4 (D162): an import or a Portfolio setting changed while What-if was
    # hidden is seen on its next show; a comparison made before says it's
    # out of date, and nothing is recomputed unasked.
    from book_fixtures import export
    app, window = qt_app
    core = window._core
    _whatif_book(core, tmp_path)
    page = window.show_page("What-if")
    wait_for(app, lambda: page._ctx is not None, timeout_s=60)
    first = page._ctx
    page._compare()
    wait_for(app, lambda: page._last is not None, timeout_s=120)
    assert not page._stale.isVisibleTo(page)
    window.show_page("Markets")                                    # What-if hidden
    path = tmp_path / "later.csv"
    path.write_text(export("10/23/2026", {"AAA": 40, "BBB": 30}, 2000), encoding="utf-8")
    core.portfolio.import_positions(path)
    saved = core.state_store.load("portfolio")
    core.state_store.save("portfolio", {**saved, "lookback": "365"})
    window.show_page("What-if")
    wait_for(app, lambda: page._ctx is not first and not page._loading, timeout_s=60)
    assert page._ctx.book.snapshot.name == "later.csv"
    assert "a 365-day lookback" in page._context_note._text.text()
    assert page._vectors["Today"] == page._ctx.today                 # Today is the new book
    assert page._stale.isVisibleTo(page)
    assert page._stale._text.text() == "Today's book has changed since: press Compare again."
    assert page._header._status.full_text().startswith("Today's book changed, so it was read")
    unchanged, checked = page._ctx, []
    on_version = page._on_version
    page._on_version = lambda token, version: (checked.append(version),
                                               on_version(token, version))
    window.show_page("Markets")
    window.show_page("What-if")                                    # nothing changed: kept
    wait_for(app, lambda: checked == [unchanged.version], timeout_s=30)
    assert page._ctx is unchanged and not page._loading
    page._compare()
    wait_for(app, lambda: not page._stale.isVisibleTo(page), timeout_s=120)


def test_portfolio_and_the_book_read_one_settings_record(qt_app):
    # D89: What-if and the Hedge Lab analyse the book as Portfolio does, so
    # the page's fields, once saved, are the book's settings.
    from quant_hub.services.book import portfolio_settings
    app, window = qt_app
    page = window.show_page("Portfolio")
    page._benchmark.set_text("BBB")
    page._lookback.set_text("365")
    page._rate.set_text("5.5")
    window.show_page("Markets")                             # a tab switch saves the page
    core = window._core
    settings = portfolio_settings(core.state_store, core.market_service.source_names)
    assert (settings.benchmark, settings.lookback) == ("BBB", 365)
    assert settings.rate == pytest.approx(0.055)


# -------------------------------------------------------- snapshot hygiene (A4)

def test_portfolio_asks_before_a_reimport_and_deletes_after_a_backup(qt_app, tmp_path):
    from book_fixtures import export
    app, window = qt_app
    page = window.show_page("Portfolio")
    answers = []
    page._confirm = lambda title, text: answers.append(text) or answers_yes.pop(0)
    path = tmp_path / "positions.csv"
    path.write_text(export("10/22/2026", {"AAA": 40, "BBB": 20}, 3000), encoding="utf-8")
    page.import_files([path])
    wait_for(app, lambda: len(page._snapshot_rows) == 1, timeout_s=60)

    answers_yes = [False]                                     # no, at first
    page.import_files([path])
    wait_for(app, lambda: page._header._status.full_text().startswith("Not imported"),
             timeout_s=60)
    assert "was imported before as #" in answers[-1] and len(page._snapshot_rows) == 1

    answers_yes = [True]                                      # then yes
    page.import_files([path])
    wait_for(app, lambda: len(page._snapshot_rows) == 2, timeout_s=60)

    newest = page._snapshot_rows[0].id
    page._snapshots.selectRow(0)
    answers_yes = [True]
    page._delete_snapshot()
    wait_for(app, lambda: len(page._snapshot_rows) == 1, timeout_s=60)
    kept = page._snapshots_card.subtitle.full_text()
    assert f"Deleted snapshot #{newest}" in kept and "backed up to" in kept
    assert "Delete snapshot #" in answers[-1]
    backups = list((window._core.config.db_path.parent / "backups").glob("*before-deleting*"))
    assert len(backups) == 1


_HISTORY = ("date,account,kind,symbol,quantity,price,commission,fees,amount\n"
            "2026-03-02,Brokerage,buy,AAA,10,10.00,0,0,-100.00\n"
            "2026-03-05,Brokerage,sell,AAA,-6,12.00,0,0,72.00\n"
            "2026-03-20,Brokerage,sell,AAA,-4,9.00,0,0,36.00\n"
            "2026-03-25,Brokerage,buy,BBB,5,20.00,0,0,-100.00\n")


def test_the_trades_page_imports_a_history_and_checks_it(qt_app, tmp_path):
    from datetime import datetime

    from quant_hub.data.positions import Holding, Position, PositionSnapshot
    app, window = qt_app
    page = window.show_page("Trades")
    wait_for(app, lambda: page._header._status.full_text().startswith("No history"))
    assert "Import your broker's activity" in page._import_note._text.text()
    export = PositionSnapshot((Position("AAA", Holding.EQUITY, 4.0, "Brokerage", cost_basis=40.0),),
                              datetime(2026, 3, 10), "Generic", "mid.csv")
    window._core.position_store.save(export, datetime(2026, 3, 10, 9), "aa")
    history = tmp_path / "history.csv"
    history.write_text(_HISTORY, encoding="utf-8")
    page.import_files([history])
    wait_for(app, lambda: page._trips_table.rowCount() == 2)
    assert page._trips_table.item(0, 0).text() == "BBB"                  # newest first, open
    assert page._trips_table.item(0, 4).text() == "open"
    assert page._trips_table.item(1, 7).text() == "+$8.00"               # 6×2 − 4×1
    assert page._trips_table.selected_row() == 1          # the newest with closed pieces
    assert page._pieces.rowCount() == 2
    page._trips_table.selectRow(0)
    app.processEvents()
    assert "nothing closed yet; 5 still held" in page._pieces_card.subtitle.full_text()
    page._trips_table.selectRow(1)
    app.processEvents()
    assert page._pieces.rowCount() == 2 and page._pieces.item(1, 6).text() == "−$4.00"
    assert page._history.rowCount() == 4 and page._history.item(0, 3).text() == "BBB"
    assert page._imports.rowCount() == 1 and page._imports.item(0, 4).text() == "4"
    assert "history.csv: 4 new of 4" in page._import_note._text.text()
    assert page._checked.value_text("exports") == "1"
    assert page._checked.value_text("opening") == "0"
    assert page._checked.value_text("cash") == "1 of 1 exports"   # no cash: none implied
    assert page._checked.value_text("fifo") == "1 of 1"
    assert page._summary.value_text("realized") == "+$8.00"
    assert "Every export is explained" in page._header._status.full_text()


def test_the_trades_page_imports_nothing_from_a_bad_file(qt_app, tmp_path):
    app, window = qt_app
    page = window.show_page("Trades")
    wait_for(app, lambda: page._header._status.full_text().startswith("No history"))
    bad = tmp_path / "bad.csv"
    bad.write_text(_HISTORY.replace("-100.00\n2026-03-05", "-5.00\n2026-03-05"), encoding="utf-8")
    page.import_files([bad])
    wait_for(app, lambda: "Nothing was imported" in page._import_note._text.text())
    assert "bad.csv line 2" in page._import_note._text.text()
    assert page._trips_table.rowCount() == 0 and page._import_button.isEnabled()


def test_the_trades_page_measures_timing_from_stored_bars(qt_app, tmp_path):
    app, window = qt_app
    page = window.show_page("Trades")
    wait_for(app, lambda: page._header._status.full_text().startswith("No history"))
    history = tmp_path / "history.csv"
    history.write_text("date,account,kind,symbol,quantity,price,commission,fees,amount\n"
                       "2025-03-03,Brokerage,buy,AAA,10,50.00,0,0,-500.00\n"
                       "2025-04-01,Brokerage,sell,AAA,-10,50.00,0,0,500.00\n"
                       "2025-05-01,Brokerage,buy,BBB,4,50.00,0,0,-200.00\n", encoding="utf-8")
    page.import_files([history])
    wait_for(app, lambda: page._trips_table.rowCount() == 2)
    assert page._timing_source.current() == "ibkr"          # no Massive key in the test
    assert page._trip_timing.value_text("t_in") == "—"      # nothing measured yet
    dates = pd.bdate_range("2025-01-02", periods=300)       # served as imported files
    closes = 50 * np.exp(np.cumsum(np.random.default_rng(2).normal(0, 0.012, len(dates))))
    frame = pd.DataFrame({"open": closes, "high": closes * 1.01, "low": closes * 0.99,
                          "close": closes, "volume": np.full(len(dates), 2e6)}, index=dates)
    for symbol in ("AAA", "BBB"):
        window._core.store.insert_bars(InstrumentKey(symbol), "file", "1 day", frame)
    page._timing_source.select.set_current("file")
    page.measure()
    wait_for(app, lambda: page._header._status.full_text() == "Timing measured.", 30)
    assert "/20 · p " in page._timing_stats.value_text("e10")
    assert "/20 · p " in page._timing_stats.value_text("x10")
    assert "/" in page._timing_stats.value_text("em1")
    assert "SPY" in page._timing_note._text.text()          # no benchmark bars: named
    page._trips_table.selectRow(1)                          # AAA, closed
    app.processEvents()
    assert page._trip_timing.value_text("t_in") != "—"


def _desk_snapshot():
    from datetime import date, datetime

    from quant_hub.data.desk import Book, Holding, Snapshot
    from quant_hub.models.baseline import baseline
    from quant_hub.models.voices import bootstrap, garch, gjr, regimes
    index = pd.bdate_range(end="2026-11-20", periods=300)
    rng = np.random.default_rng(5)
    log_returns = pd.DataFrame({"AAA": rng.normal(0, 0.012, 300),
                                "BBB": rng.normal(0, 0.02, 300),
                                "SPY": rng.normal(0, 0.01, 300)}, index=index)
    book = Book(date(2026, 11, 20), (Holding("AAA", 10.0, 100.0), Holding("BBB", 5.0, 200.0)),
                500.0, market="SPY", market_price=600.0)
    voices = tuple(v(book, log_returns) for v in (baseline, garch, gjr, regimes,
                                                bootstrap))
    return Snapshot(datetime(2026, 11, 20, 17, 30), book.as_of, "test", "0", book, voices)


def test_the_desk_page_shows_the_voices_side_by_side(qt_app):
    app, window = qt_app
    page = window.show_page("Desk")
    wait_for(app, lambda: page._header._status.full_text().startswith("No snapshot"))
    window._core.desk_store.save_snapshot(_desk_snapshot())
    page.reload()
    wait_for(app, lambda: page._header._status.full_text().startswith("Snapshot #1"))
    assert [page._band_table.item(r, 0).text() for r in range(5)] == [
        "baseline", "garch", "gjr", "regimes", "bootstrap"]
    assert page._band_table.item(0, 6).text() == ""             # the baseline against itself
    assert page._band_table.verticalScrollBar().maximum() == 0  # every voice in view (D189)
    # The book's worst, median, best, two chances, the fall, volatility; the market's the same.
    assert page._agree.rowCount() == 14
    assert page._agree.item(3, 0).text() == "Falls 10% at some point in 21 (~−$250)"
    assert page._agree.item(4, 0).text() == "Ends 10% or more down after 21 (~−$250)"
    assert page._agree.item(5, 0).text() == "Deepest fall within 21 sessions (median)"
    assert page._agree.item(7, 0).text() == "SPY · Worst 1 in 20, 21 sessions"
    assert page._facts.value_text("market") == "SPY at $600.00"
    assert page._proposals.rowCount() == 5
    assert page._facts.value_text("value") == "$2,500"
    assert page._book.rowCount() == 3 and page._book.item(2, 0).text() == "Cash"
    page._horizon_control.changed.emit("5 sessions")
    app.processEvents()
    assert page._agree.rowCount() == 6            # 5 sessions: returns only, book and market
    assert "over 5 sessions" in page._voices_card.subtitle.full_text()
    page._why_select.select.set_current("garch")
    app.processEvents()
    assert "Volatility clusters" in page._why._text.text()
    assert [page._paper_table.item(r, 0).text() for r in range(2)] == [
        "Bollerslev 1986", "Moreira–Muir 2017"]
    assert "Changed:" in page._paper._text.text() and page._open_paper.isEnabled()


def test_the_desk_page_shows_each_voices_record(qt_app):
    from datetime import datetime

    from quant_hub.data.desk import Outcome
    app, window = qt_app
    page = window.show_page("Desk")
    store = window._core.desk_store
    snapshot_id = store.save_snapshot(_desk_snapshot())
    page.reload()
    wait_for(app, lambda: page._header._status.full_text().startswith("Snapshot #1"))
    assert page._record_table.rowCount() == 0
    assert page._record_card.subtitle.full_text().startswith(
        "No claim has reached its day yet. The first resolves on")
    for subject, ret, fall in (("book", -0.04, 0.06), ("SPY", 0.01, 0.02)):
        store.save_outcome(Outcome(snapshot_id, subject, 21, "resolved", ret, 0.18, fall, "",
                                   "test", datetime(2026, 12, 21, 18)))
    page.reload()
    wait_for(app, lambda: page._record_table.rowCount() == 10)  # 5 voices × bands, ends down
    rows = [[page._record_table.item(r, c).text() for c in range(7)] for r in range(10)]
    assert {r[0] for r in rows} == {"baseline", "garch", "gjr", "regimes", "bootstrap"}
    assert {r[1] for r in rows} == {"bands", "ends 10%+ down"}
    baseline = next(r for r in rows if r[0] == "baseline" and r[1] == "bands")
    assert baseline[5] == "the yardstick"
    garch = next(r for r in rows if r[0] == "garch" and r[1] == "bands")
    assert garch[5].endswith("%") and garch[6] == "too few: 1 of 5 independent windows"
    assert page._calibration.rowCount() == 10
    assert page._record_note._text.text().endswith(          # G5b (e): names its fix
        " Regimes need French's factors: Fetch Ken French on the Data page.")
    page._record_target.set_current("book.fall")
    app.processEvents()
    assert {page._record_table.item(r, 1).text() for r in range(page._record_table.rowCount())} \
        == {"bands", "falls 10%+"}
    page._regime_control.changed.emit("Stormy")
    app.processEvents()
    assert page._record_table.rowCount() == 0       # unlabeled without the century


def test_returns_as_held_on_the_trades_and_portfolio_pages(qt_app, tmp_path):
    app, window = qt_app
    page = window.show_page("Trades")
    wait_for(app, lambda: page._header._status.full_text().startswith("No history"))
    # Dates relative to today: the page measures through yesterday, over the
    # source's last two years, so fixed dates would expire.
    today = pd.Timestamp.today().normalize()
    dates = pd.bdate_range(end=today - pd.Timedelta(days=1), periods=420)
    first, second = dates[60].date(), dates[180].date()
    history = tmp_path / "history.csv"
    history.write_text("date,account,kind,symbol,quantity,price,commission,fees,amount\n"
                       f"{first},Brokerage,deposit,,,,,,1000.00\n"
                       f"{first},Brokerage,buy,AAA,10,50.00,0,0,-500.00\n"
                       f"{second},Brokerage,deposit,,,,,,500.00\n"
                       f"{second},Brokerage,buy,BBB,4,50.00,0,0,-200.00\n", encoding="utf-8")
    page.import_files([history])
    wait_for(app, lambda: page._trips_table.rowCount() == 2)
    closes = 50 * np.exp(np.cumsum(np.random.default_rng(3).normal(0, 0.01, len(dates))))
    frame = pd.DataFrame({"open": closes, "high": closes, "low": closes, "close": closes,
                          "volume": np.full(len(dates), 2e6)}, index=dates)
    for symbol in ("AAA", "BBB"):
        window._core.store.insert_bars(InstrumentKey(symbol), "file", "1 day", frame)
    page._held_source.select.set_current("file")
    page.measure_held()
    wait_for(app, lambda: page._header._status.full_text() == "Returns as held measured.", 30)
    s = page._held_stats
    assert s.value_text("twr").endswith("a year") and "a year" in s.value_text("mwr")
    assert s.value_text("in") == "$500.00"                     # the later deposit; the first is V0
    assert s.value_text("spy_v1") == "—"                        # no SPY closes yet
    assert page._held_note._text.text().endswith(              # (f): names the source and fix
        " No closes from file for: SPY. Sync them on the Regression page.")
    # B2 (D162): SPY imported with traded closes only gets its line, through
    # D38's fallback, and the note says so.
    window._core.store.insert_bars(InstrumentKey("SPY"), "file", "1 day", frame * 8)
    page.measure_held()
    wait_for(app, lambda: page._header._status.full_text() == "Returns as held measured.", 30)
    assert s.value_text("spy_v1") != "—"
    assert page._held_note._text.text().endswith(
        " SPY on traded closes, so its dividends show as drops.")
    portfolio = window.show_page("Portfolio")
    assert portfolio._replay_mode_control.isVisibleTo(portfolio)
    report, _ = window._core.activity.held(window._core.market_service, "file")
    portfolio._replay_mode = "As held"
    portfolio._held_done(report)
    subtitle = portfolio._replay_card.subtitle.full_text()
    assert subtitle.startswith("The account's own holdings")
    assert " · SPY on traded closes, so its dividends show as drops · " in subtitle


def test_the_desk_page_records_a_decision(qt_app):
    app, window = qt_app
    page = window.show_page("Desk")
    window._core.desk_store.save_snapshot(_desk_snapshot())
    page.reload()
    wait_for(app, lambda: page._header._status.full_text().startswith("Snapshot #1"))
    page._claims_text.setPlainText("book.return@21 q 1,2")               # four short
    page.record_decision()
    assert "Not recorded" in page._decide_note._text.text()
    page._claims_text.setPlainText("book.fall@21 >= 10% p 20%\nAAA.return@5 q -3%,-1%,0,1%,3%")
    page._trades_field.set_text("AAA -2")
    page._why_text.setPlainText("trimming before earnings")
    page.record_decision()
    wait_for(app, lambda: page._decisions_table.rowCount() == 1)
    assert page._decide_note._text.text().startswith("Decision #1 recorded on snapshot #1")
    assert page._decisions_table.item(0, 1).text() == "me"
    assert page._decisions_table.item(0, 3).text() == "2"
    assert page._decisions_table.item(0, 4).text() == "AAA -2"
    assert page._claims_text.toPlainText() == ""
    assert ": 2 claims; the first resolves" in page._decide_note._text.text()
    page._claims_text.setPlainText("book.fall@21 >= 10% p 20%")         # G5b item 18
    page._why_text.setPlainText("one claim")
    page.record_decision()
    wait_for(app, lambda: page._decisions_table.rowCount() == 2)
    assert ": 1 claim; the first resolves" in page._decide_note._text.text()


# ------------------------------------------------------------------ Prices

@pytest.fixture
def prices_app(tmp_path):
    """MSFT on NYSE trading days from June 2025 to January 2026, with one
    trading day not stored (Dec 17, 2025)."""
    from datetime import date

    from quant_hub.data.trading_calendar import trading_days
    db = tmp_path / "market_data.db"
    store = BarStore(db)
    days = [d for d in trading_days(date(2025, 6, 2), date(2026, 1, 30)) if d != date(2025, 12, 17)]
    closes = 100 * np.exp(np.cumsum(np.random.default_rng(2).normal(0, 0.01, len(days))))
    frame = pd.DataFrame({"open": closes, "high": closes * 1.01, "low": closes * 0.99,
                          "close": closes, "volume": np.full(len(days), 2.5e7)},
                         index=pd.DatetimeIndex(pd.to_datetime(days)))
    store.insert_bars(InstrumentKey("MSFT"), "ibkr", "1 day", frame)
    store.close()
    app, window = create_app(AppConfig(db_path=db, default_symbol="MSFT"), argv=["test"])
    window.show()
    yield app, window
    _close(app, window)


def _prices(app, window):
    page = window.show_page("Prices")
    wait_for(app, lambda: page.table is not None)
    return page


def test_prices_shows_the_stored_bars_newest_first_on_the_calendar(prices_app):
    app, window = prices_app
    page = _prices(app, window)
    table = page.table
    assert page._basis.current() == "Traded" and page._window.current() == "3M"
    grid = page._grid_table
    assert grid.rowCount() == len(table.rows)
    assert grid.item(0, 0).text() == "Fri Jan 30, 2026"
    notes = {grid.item(r, 0).text(): grid.item(r, 8).text() for r in range(grid.rowCount())}
    assert notes["Thu Dec 25, 2025"] == "NYSE closed: Christmas Day"
    assert notes["Mon Jan 19, 2026"] == "NYSE closed: Martin Luther King Jr. Day"
    assert notes["Wed Dec 17, 2025"] == "missing: no stored bar"
    assert "change spans 1 missing day" in notes["Thu Dec 18, 2025"]
    assert grid.item(0, 5).text() == "25.00M"
    s = table.summary
    assert page._change.value_text() == f"{s.change_pct:+.2%}"
    assert page._change._hint.full_text() == f"{s.change:+,.2f} from {s.base_day:%b %d, %Y}"
    assert page._bars.value_text() == f"{s.bars:,}"
    assert page._bars._hint.full_text() == "1 missing · 4 holidays"   # Dec 17; Nov 27 to Jan 19
    assert page._high.value_text() == f"{s.high:,.2f}"
    assert "MSFT · IBKR · traded · newest first" in page._table_card.subtitle.full_text()
    assert not page._from.isEnabled()
    assert page._from.text() == f"{table.rows[0].day:%Y-%m-%d}"     # Dates starts from here


def test_prices_takes_two_dates_and_falls_back_to_the_stored_basis(prices_app):
    app, window = prices_app
    page = _prices(app, window)
    page._window.select.set_current("Dates")
    assert page._from.isEnabled() and page._to.isEnabled()
    page._from.set_text("2025-12-01")
    page._to.set_text("2025-12-05")
    page._build()
    wait_for(app, lambda: page.table.window == "2025-12-01 to 2025-12-05")
    assert page._grid_table.rowCount() == 5
    page._to.set_text("Dec 5")
    page._build()
    assert page._header._status.full_text() == "To must be a date, YYYY-MM-DD"
    page._window.select.set_current("1M")
    page._basis.select.set_current("Adjusted")
    wait_for(app, lambda: "adjusted prices not stored, so traded"
             in page._table_card.subtitle.full_text())


def test_prices_exports_the_table_shown(prices_app, tmp_path):
    import json

    from quant_hub.data.price_table import EXPORT_COLUMNS
    app, window = prices_app
    page = _prices(app, window)
    page.export(tmp_path / "msft.csv")
    wait_for(app, lambda: page._header._status.full_text() == "Exported msft.csv.")
    page.export(tmp_path / "msft.json")
    wait_for(app, lambda: page._header._status.full_text() == "Exported msft.json.")
    lines = (tmp_path / "msft.csv").read_text(encoding="utf-8").splitlines()
    assert lines[0] == ",".join(EXPORT_COLUMNS) and lines[1].startswith("2026-01-30,")
    payload = json.loads((tmp_path / "msft.json").read_text(encoding="utf-8"))
    assert len(payload["rows"]) == len(page.table.rows) and payload["window"] == "3M"


def test_hp_and_hcp_open_the_prices_page(prices_app):
    app, window = prices_app
    for alias in ("HP", "HCP"):
        window.show_page("Dashboard")
        window._top.search._commands[f"{alias}: go to Prices"]()
        assert window._active == "Prices"


def test_prices_formats_volume_and_prices():
    import math

    from quant_hub.gui.pages.prices import change_text, price_text, volume_text
    assert volume_text(2.5e7) == "25.00M" and volume_text(1.2e9) == "1.20B"
    assert volume_text(48_200) == "48.20K" and volume_text(950) == "950"
    assert volume_text(math.nan) == "" and price_text(math.nan) == ""
    assert price_text(412.3456) == "412.35" and price_text(0.12345) == "0.1235"
    assert change_text(-1.5, 100.0) == "-1.50" and change_text(0.0012, 0.5) == "+0.0012"


def test_a_shown_table_refills_quickly_and_keeps_its_scroll(qt_app):
    from quant_hub.gui.components import DataTable
    app, _window = qt_app
    table = DataTable([("A", "left"), ("B", "right"), ("C", "left")], stretch=2)
    table.resize(500, 300)
    table.show()
    rows = [[str(i), f"{i * 2:,}", "a note"] for i in range(400)]
    table.set_rows(rows)
    app.processEvents()
    table.verticalScrollBar().setValue(1500)
    app.processEvents()
    start = time.perf_counter()
    table.set_rows(rows)
    assert time.perf_counter() - start < 1.0     # refilling laid-out rows was quadratic
    app.processEvents()
    assert table.rowCount() == 400 and table.verticalScrollBar().value() == 1500
    table.close()


# ----------------------------------------------------------------- Overlay

@pytest.fixture
def overlay_app(tmp_path):
    """SPY, QQQ and MSFT on NYSE trading days, adjusted and traded."""
    from datetime import date

    from quant_hub.data.trading_calendar import trading_days
    from quant_hub.data.types import PriceBasis
    from quant_hub.storage.schema import prepare_store
    db = tmp_path / "market_data.db"
    prepare_store(db)       # migrated first, as the app does, so both bases fit
    store = BarStore(db)
    days = pd.DatetimeIndex(trading_days(date(2024, 6, 3), date(2026, 1, 30)))
    for seed, symbol in enumerate(("SPY", "QQQ", "MSFT")):
        closes = 100 * np.exp(np.cumsum(np.random.default_rng(seed).normal(0, 0.01, len(days))))
        frame = pd.DataFrame({"open": closes, "high": closes, "low": closes, "close": closes,
                              "volume": np.full(len(days), 1e6)}, index=days)
        for basis in (PriceBasis.ADJUSTED, PriceBasis.TRADED):
            store.insert_bars(InstrumentKey(symbol), "ibkr", "1 day", frame, basis)
    store.close()
    app, window = create_app(AppConfig(db_path=db, default_symbol="SPY"), argv=["test"])
    window.show()
    yield app, window
    _close(app, window)


def _overlay(app, window):
    page = window.show_page("Overlay")
    wait_for(app, lambda: page.result is not None)
    return page


def test_overlay_opens_on_spy_and_another_series_from_one_base_date(overlay_app):
    from quant_hub.gui.theme import PALETTE
    app, window = overlay_app
    page = _overlay(app, window)
    ov = page.result.overlay
    assert [line.key for line in ov.lines] == ["SPY", "MSFT"]
    assert page._window.current() == "1Y" and page._metric == "Change %"
    assert page._table.rowCount() == 2
    assert page._table.item(0, 1).text() == "SPY"
    assert page._table.item(0, 2).text() == f"{ov.lines[0].total_change:+.2%}"
    assert page._table.item(1, 0).foreground().color().name() == PALETTE.categorical[1]
    assert page._header._status.full_text().startswith(f"2 series · {ov.base:%b %d, %Y}")
    assert not page._log_button.isVisibleTo(page)
    readout = page._chart._readout.text()
    assert "SPY" in readout and "MSFT" in readout and "%" in readout


def test_overlay_colors_follow_the_slot_and_value_draws_traded_prices(overlay_app):
    from quant_hub.gui.theme import PALETTE
    app, window = overlay_app
    page = _overlay(app, window)
    page._pickers[2].select.set_current("QQQ")
    wait_for(app, lambda: len(page.result.overlay.lines) == 3)
    page._pickers[0].select.set_current("—")
    wait_for(app, lambda: [ln.key for ln in page.result.overlay.lines] == ["MSFT", "QQQ"])
    assert page._table.item(0, 0).foreground().color().name() == PALETTE.categorical[1]
    assert page._table.item(1, 0).foreground().color().name() == PALETTE.categorical[2]
    page._metrics.changed.emit("Value")
    assert page._log_button.isVisibleTo(page)
    assert page._chart._panels[0].log_scale and page._chart._panels[0].axis == "price"
    page._pickers[1].select.set_current("QQQ")                        # QQQ twice
    assert page._header._status.full_text() == "Each series can be chosen once."


def test_hms_opens_the_overlay_page(overlay_app):
    app, window = overlay_app
    window.show_page("Dashboard")
    window._top.search._commands["HMS: go to Overlay"]()
    assert window._active == "Overlay"


def test_a_bridged_series_draws_through_its_gaps_and_the_readout_breaks_rows(qt_app):
    from quant_hub.gui.charts import Panel, Series, StackedTimeSeries
    app, _window = qt_app
    dates = pd.bdate_range("2026-01-05", periods=6)
    gappy = np.array([1.0, np.nan, 3.0, np.nan, 5.0, 6.0])
    chart = StackedTimeSeries(readout_columns=2)
    chart.set_panels(dates, [Panel("p", [
        Series("a", gappy, bridge=True, detail=np.arange(6.0), detail_fmt="{:.0f}"),
        Series("b", gappy), Series("c", np.ones(6))])])
    bridged, plain = chart._plots[0].listDataItems()[:2]
    assert len(bridged.getData()[0]) == 4 and len(plain.getData()[0]) == 6
    text = chart._readout.text()
    assert text.count("<br>") == 1 and "6.00 · 5" in text
    chart._show_readout(1)
    assert "a <b" in chart._readout.text() and "—" in chart._readout.text()


# --------------------------------------------------------------- Financials

@pytest.fixture
def financials_app(tmp_path):
    """MSFT's recorded SEC facts (net income and revenue, fiscal 2016-2017)
    in the store, and the ticker map; no SEC identity set."""
    import json
    from datetime import datetime
    from pathlib import Path

    from quant_hub.data.fundamentals import Fact
    from quant_hub.storage.fundamentals_store import FundamentalsStore
    from quant_hub.storage.schema import prepare_store
    db = tmp_path / "market_data.db"
    prepare_store(db)
    doc = json.loads((Path(__file__).parent / "data" / "sec_facts_excerpt.json")
                     .read_text(encoding="utf-8"))
    facts = [Fact(f["taxonomy"], f["concept"], f["unit"], f["start"], f["end"], f["value"],
                  f["fiscal_year"], f["fiscal_period"], f["form"], f["filed"], f["accession"])
             for f in doc["facts"] if f["cik"] == 789019]
    store = FundamentalsStore(db)
    store.save_facts(789019, "MICROSOFT CORP", facts, datetime(2026, 12, 1, 9, 0))
    store.save_tickers({"MSFT": (789019, "MICROSOFT CORP")}, datetime(2026, 12, 1, 9, 0))
    store.close()
    app, window = create_app(AppConfig(db_path=db), argv=["test"])
    window.show()
    yield app, window
    _close(app, window)


def _financials(app, window, identifier="MSFT"):
    page = window.show_page("Financials")
    page._identifier.set_text(identifier)
    page.show(False)
    wait_for(app, lambda: page.result is not None or "isn't" in page._header._status.full_text())
    return page


def test_financials_shows_msft_from_the_store_with_provenance(financials_app):
    app, window = financials_app
    page = _financials(app, window)
    table = page._table
    headers = [table.horizontalHeaderItem(c).text() for c in range(table.columnCount())]
    assert headers[:3] == ["USD millions", "TTM", "Q4 FY2017"] and headers[-1] == "Q1 FY2016"
    assert table.rowCount() == 14
    labels = [table.item(r, 0).text() for r in range(table.rowCount())]
    net = labels.index("Net income")
    q4_2016 = headers.index("Q4 FY2016")
    assert table.item(net, q4_2016).text() == "3,122"
    tip = table.item(net, q4_2016).toolTip()
    assert tip.startswith("Reported") and "NetIncomeLoss · 2016-04-01 to 2016-06-30" in tip
    assert "10-K filed 2017-08-02" in tip                         # the latest filing of it
    revenue = labels.index("Revenue")
    assert table.item(revenue, headers.index("TTM")).text() == "96,571"
    assert table.item(labels.index("Gross profit"), 2).text() == "—"
    assert page._identity_note.isVisibleTo(page)               # no identity: fetching needs one
    assert page._header._status.full_text().startswith("MICROSOFT CORP (MSFT) · CIK 789019")
    ratio_labels = [page._ratios.item(r, 0).text() for r in range(page._ratios.rowCount())]
    net_margin = page._ratios.item(ratio_labels.index("Net margin"), 1)
    assert net_margin.text() == f"{8069 / 25605:.1%}"
    assert net_margin.toolTip().startswith("Computed: net income ÷ revenue")


def test_financials_switches_statements_and_views(financials_app):
    app, window = financials_app
    page = _financials(app, window)
    page._views.changed.emit("Yearly")
    headers = [page._table.horizontalHeaderItem(c).text()
               for c in range(page._table.columnCount())]
    assert headers == ["USD millions", "FY2017", "FY2016"]       # no TTM on a yearly view
    page._statements.changed.emit("Cash flow")
    assert page._table.rowCount() == 12
    assert page._table.item(0, 1).text() == "—"
    assert page._table.item(0, 1).toolTip().startswith(
        "Missing. No NetCashProvidedByUsedInOperatingActivities")
    page._statements.changed.emit("Balance sheet")
    assert page._table.rowCount() == 16


def test_financials_exports_the_statement_shown(financials_app, tmp_path):
    import json
    app, window = financials_app
    page = _financials(app, window)
    page.export(tmp_path / "msft.csv")
    wait_for(app, lambda: page._header._status.full_text() == "Exported msft.csv.")
    page.export(tmp_path / "msft.json")
    wait_for(app, lambda: page._header._status.full_text() == "Exported msft.json.")
    rows = (tmp_path / "msft.csv").read_text(encoding="utf-8").splitlines()
    assert rows[0].startswith("line,label,Q4 FY2017,")
    doc = json.loads((tmp_path / "msft.json").read_text(encoding="utf-8"))
    assert doc["ticker"] == "MSFT" and doc["cik"] == 789019
    net = next(line for line in doc["lines"] if line["key"] == "net_income")
    assert net["cells"][0]["facts"][0]["form"] == "10-K"


def test_financials_names_an_unknown_ticker_and_fa_opens_it(financials_app):
    app, window = financials_app
    page = _financials(app, window)
    assert page._statement_card.subtitle.full_text().startswith("MICROSOFT")
    page._identifier.set_text("NOPE")
    page.show(False)
    wait_for(app, lambda: "isn't" in page._header._status.full_text())
    assert "isn't in the stored SEC ticker map" in page._header._status.full_text()
    assert page._stack.currentWidget() is page._empty
    # G5b item 10: the card no longer names the company shown before.
    assert page._statement_card.subtitle.full_text() == ""
    window.show_page("Dashboard")
    window._top.search._commands["FA: go to Financials"]()
    assert window._active == "Financials"


def test_financials_formats_values_and_provenance():
    from quant_hub.data.fundamentals import Fact
    from quant_hub.data.statements import LINES, Cell, Status
    from quant_hub.gui.pages.financials import provenance, value_text
    assert value_text(LINES["revenue"], 96_571e6) == "96,571"
    assert value_text(LINES["revenue"], 12.34e6) == "12.3"
    assert value_text(LINES["capex"], 45e6) == "-45.0"
    assert value_text(LINES["eps_diluted"], 2.689) == "2.69"
    assert value_text(LINES["shares_diluted"], 7_465.4e6) == "7,465.4"
    assert value_text(LINES["revenue"], None) == "—"
    fact = Fact("us-gaap", "Revenues", "USD", "2024-01-01", "2024-12-31", 460.0, 2024, "FY",
                "10-K", "2025-02-15", "acc")
    text = provenance(Cell(Status.DERIVED, 156.0, (fact,), "derived: year − nine months"))
    assert text.splitlines() == ["Derived: year − nine months",
                                 "Revenues · 2024-01-01 to 2024-12-31 · 460 USD · 10-K filed "
                                 "2025-02-15 · acc"]
    assert provenance(Cell(Status.MISSING, None, (), "no X fact")) == "Missing. No X fact"


# ----------------------------------------------------------- Earnings matrix

@pytest.fixture
def em_app(tmp_path):
    """MSFT's recorded SEC facts, a cover-page share count, and stored MSFT
    closes at each fiscal year's end and lately; no SEC identity."""
    import json
    from datetime import datetime
    from pathlib import Path

    from quant_hub.data.fundamentals import Fact
    from quant_hub.data.types import PriceBasis
    from quant_hub.storage.fundamentals_store import FundamentalsStore
    from quant_hub.storage.schema import prepare_store
    db = tmp_path / "market_data.db"
    prepare_store(db)
    doc = json.loads((Path(__file__).parent / "data" / "sec_facts_excerpt.json")
                     .read_text(encoding="utf-8"))
    facts = [Fact(f["taxonomy"], f["concept"], f["unit"], f["start"], f["end"], f["value"],
                  f["fiscal_year"], f["fiscal_period"], f["form"], f["filed"], f["accession"])
             for f in doc["facts"] if f["cik"] == 789019]
    facts.append(Fact("dei", "EntityCommonStockSharesOutstanding", "shares", None,
                      "2017-07-24", 7.7e9, 2017, "FY", "10-K", "2017-08-02", "cover"))
    store = FundamentalsStore(db)
    store.save_facts(789019, "MICROSOFT CORP", facts, datetime(2026, 12, 1, 9, 0))
    store.save_tickers({"MSFT": (789019, "MICROSOFT CORP")}, datetime(2026, 12, 1, 9, 0))
    store.close()
    bars = BarStore(db)
    closes = pd.Series([51.17, 68.93, 70.0],
                       index=pd.to_datetime(["2016-06-30", "2017-06-30", "2017-09-29"]))
    frame = pd.DataFrame({"open": closes, "high": closes, "low": closes, "close": closes,
                          "volume": 1e6}, index=closes.index)
    bars.insert_bars(InstrumentKey("MSFT"), "ibkr", "1 day", frame, PriceBasis.TRADED)
    bars.close()
    app, window = create_app(AppConfig(db_path=db), argv=["test"])
    window.show()
    yield app, window
    _close(app, window)


def _earnings(app, window, identifier="MSFT"):
    page = window.show_page("Earnings matrix")
    page._identifier.set_text(identifier)
    page.show(False)
    wait_for(app, lambda: page.data is not None or "isn't" in page._header._status.full_text())
    return page


def test_em_shows_a_metric_by_quarter_and_year_with_its_source(em_app):
    app, window = em_app
    page = _earnings(app, window)
    page._metric_select.set_current("Net income")
    table = page._table
    headers = [table.horizontalHeaderItem(c).text() for c in range(table.columnCount())]
    assert headers == ["USD millions", "FY2017", "FY2016"]
    rows = {table.item(r, 0).text(): r for r in range(table.rowCount())}
    assert list(rows) == ["Q1", "Q2", "Q3", "Q4", "Year"]
    assert table.item(rows["Q4"], 2).text() == "3,122"
    assert table.item(rows["Year"], 2).text() == "20,539"
    assert table.item(rows["Q4"], 2).toolTip().startswith("Reported")
    assert "closes from IBKR, traded, through 2017-09-29" in page._note._text.text()
    page._views.changed.emit("Growth")
    assert page._rates.isVisibleTo(page)
    assert table.item(rows["Year"], 1).text() == f"{25489 / 20539 - 1:+.1%}"
    page._rates.changed.emit("PoP")
    assert table.horizontalHeaderItem(0).text() == "Period over period"
    assert table.item(rows["Q1"], 1).text() == f"{5667 / 3122 - 1:+.1%}"   # over Q4 FY2016


def test_em_multiples_use_market_cap_at_each_close(em_app):
    app, window = em_app
    page = _earnings(app, window)
    page._metric_select.set_current("Net income")
    table = page._multiples
    headers = [table.horizontalHeaderItem(c).text() for c in range(table.columnCount())]
    assert headers[:3] == ["USD millions; multiples", "Last 4Q", "FY2017"]
    rows = {table.item(r, 0).text(): r for r in range(table.rowCount())}
    assert table.item(rows["Market cap"], 1).text() == f"{70.0 * 7.7e9 / 1e6:,.0f}"
    assert table.item(rows["P/E"], 2).text() == f"{68.93 * 7.7e9 / 25489e6:,.1f}x"
    tip = table.item(rows["P/E"], 1).toolTip()
    assert tip.startswith("Computed: market cap ÷ net income (last 4Q, Q1 FY2017 to Q4 FY2017)")
    assert table.item(rows["EV/EBITDA"], 1).text() == "—"         # no D&A in the excerpt


def test_em_exports_and_opens_from_ctrl_k(em_app, tmp_path):
    import json
    app, window = em_app
    page = _earnings(app, window)
    page.export(tmp_path / "em.csv")
    wait_for(app, lambda: page._header._status.full_text() == "Exported em.csv.")
    page.export(tmp_path / "em.json")
    wait_for(app, lambda: page._header._status.full_text() == "Exported em.json.")
    assert (tmp_path / "em.csv").read_text(encoding="utf-8").splitlines()[0] == \
        "row,FY2017,FY2016"
    doc = json.loads((tmp_path / "em.json").read_text(encoding="utf-8"))
    assert doc["metric"] == "Revenue" and "Last 4Q" in doc["multiples"]
    window.show_page("Dashboard")
    window._top.search._commands["EM: go to Earnings matrix"]()
    assert window._active == "Earnings matrix"


def test_em_names_an_unknown_ticker(em_app):
    app, window = em_app
    page = _earnings(app, window, "NOPE")
    assert "isn't in the stored SEC ticker map" in page._header._status.full_text()
    assert page._stack.currentWidget() is page._empty


def test_em_formats_values_and_ratios():
    from quant_hub.data.earnings_matrix import METRICS
    from quant_hub.data.statements import Cell, Status
    from quant_hub.gui.pages.earnings_matrix import metric_text, ratio_text
    assert metric_text(METRICS["revenue"], 96_571e6) == "96,571"
    assert metric_text(METRICS["capex"], 45e6) == "-45.0"
    assert metric_text(METRICS["eps_diluted"], 2.689) == "2.69"
    assert metric_text(METRICS["ebitda"], None) == "—"
    assert ratio_text("pe", Cell(Status.COMPUTED, 21.88)) == "21.9x"
    assert ratio_text("dividend_yield", Cell(Status.COMPUTED, 0.0122)) == "1.22%"
    assert ratio_text("market_cap", Cell(Status.COMPUTED, 530_761e6)) == "530,761"
    assert ratio_text("pe", Cell(Status.MISSING, None, (), "n/m: a loss")) == "n/m"


# ------------------------------------------------------------------ Filings

@pytest.fixture
def filings_app(tmp_path):
    """MSFT's profile and a few real filings in the store, and the ticker
    map; no SEC identity set."""
    from datetime import datetime

    from quant_hub.data.filings import (
        filings_from_submissions,
        profile_from_submissions,
    )
    from quant_hub.storage.fundamentals_store import FundamentalsStore
    from quant_hub.storage.schema import prepare_store
    from test_filings import OLDER, arrays, submissions
    db = tmp_path / "market_data.db"
    prepare_store(db)
    store = FundamentalsStore(db)
    doc = submissions([{"name": "MICROSOFT CORP OLD", "from": "1994-01-01T00:00:00.000Z",
                        "to": "2001-05-01T00:00:00.000Z"}])
    store.save_submissions(profile_from_submissions(doc),
                           filings_from_submissions(doc, [arrays(OLDER)]),
                           datetime(2026, 12, 2, 9, 0))
    store.save_tickers({"MSFT": (789019, "MICROSOFT CORP")}, datetime(2026, 12, 2, 9, 0))
    store.close()
    app, window = create_app(AppConfig(db_path=db), argv=["test"])
    window.show()
    yield app, window
    _close(app, window)


def _filings(app, window, identifier="MSFT"):
    page = window.show_page("Filings")
    page._identifier.set_text(identifier)
    page.show(False)
    wait_for(app, lambda: page.result is not None or "isn't" in page._header._status.full_text())
    return page


def test_cf_shows_the_profile_and_every_filing(filings_app):
    app, window = filings_app
    page = _filings(app, window)
    left, right = page._profile_left, page._profile_right
    assert left.value_text("name") == "MICROSOFT CORP" and left.value_text("cik") == "789019"
    assert left.value_text("sic") == "7372 · Services-Prepackaged Software"
    assert right.value_text("fye") == "June 30"
    assert right.value_text("address") == "ONE MICROSOFT WAY, REDMOND, WA 98052-6399"
    assert page._former.isVisibleTo(page) and "MICROSOFT CORP OLD" in page._former._text.text()
    table = page._table
    assert table.rowCount() == 8 and table.item(0, 0).text() == "2026-12-01"
    titles = [table.item(r, 2).text() for r in range(table.rowCount())]
    assert "Other events; Financial statements and exhibits" in titles
    assert table.item(0, 1).toolTip().startswith("4 · accession 0000789019-26-000240")
    assert page._header._status.full_text().startswith("MICROSOFT CORP · CIK 789019 · 8 filings")


def test_cf_filters_and_opens_filings_on_edgar(filings_app):
    app, window = filings_app
    page = _filings(app, window)
    opened = []
    page._open_url = opened.append
    page._group.select.set_current("Current reports")
    assert [f.form for f in page.shown] == ["8-K", "8-K"]
    assert page._filings_card.subtitle.full_text().startswith("2 of 8 filings")
    page._group.select.set_current("All")
    page._form.set_text("10-q")
    page._form.edit.textChanged.emit("10-q")
    assert [f.form for f in page.shown] == ["10-Q"]
    page.open_selected()
    assert page._header._status.full_text() == "Select a filing first."
    page._table.selectRow(0)
    page.open_selected()
    page.open_selected(index=True)
    page._table.cellDoubleClicked.emit(0, 2)
    assert opened == [
        "https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm",
        "https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/"
        "0001193125-26-436133-index.htm",
        "https://www.sec.gov/Archives/edgar/data/789019/000119312526436133/msft-20260930.htm"]


def test_cf_exports_and_opens_from_ctrl_k(filings_app, tmp_path):
    app, window = filings_app
    page = _filings(app, window)
    page.export(tmp_path / "f.csv")
    wait_for(app, lambda: page._header._status.full_text() == "Exported f.csv.")
    lines = (tmp_path / "f.csv").read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("accession,filed,form,title") and len(lines) == 9
    window.show_page("Dashboard")
    window._top.search._commands["CF: go to Filings"]()
    assert window._active == "Filings"


def test_cf_names_what_isnt_stored(filings_app):
    app, window = filings_app
    page = _filings(app, window, "NOPE")
    assert "isn't in the stored SEC ticker map" in page._header._status.full_text()
    assert page._stack.currentWidget() is page._empty
    page._identifier.set_text("1234")
    page.show(False)
    wait_for(app, lambda: "no SEC filing index stored" in page._header._status.full_text())


def test_cf_formats_sizes():
    from quant_hub.gui.pages.filings import size_text
    assert size_text(24_310_972) == "24.3 MB" and size_text(9_990) == "10 KB"
    assert size_text(512) == "512 B" and size_text(0) == ""


# ------------------------------------------------- Dividends, Short interest

@pytest.fixture
def corporate_app(tmp_path):
    """MSFT's dividends and short interest in the store, with closes; no
    Massive key."""
    from datetime import date, datetime

    from quant_hub.data.short_interest import ShortInterest
    from quant_hub.storage.corporate_store import CorporateStore
    from quant_hub.storage.schema import prepare_store
    from test_corporate_actions import CLOSES, COVERS, history
    db = tmp_path / "market_data.db"
    prepare_store(db)
    store = CorporateStore(db)
    store.save_dividends("massive", "MSFT", history(), datetime(2026, 11, 28, 9, 0), COVERS)
    store.save_short_interest("massive", "MSFT", [
        ShortInterest(date(2026, 10, 15), 50e6, 20e6, 2.5),
        ShortInterest(date(2026, 10, 31), 55e6, 22e6, 2.5),
        ShortInterest(date(2026, 11, 14), 60e6, 20e6, 3.0)], datetime(2026, 11, 28, 9, 0), COVERS)
    store.close()
    bars = BarStore(db)
    frame = pd.DataFrame({"open": CLOSES, "high": CLOSES, "low": CLOSES, "close": CLOSES,
                          "volume": 1e6}, index=CLOSES.index)
    bars.insert_bars(InstrumentKey("MSFT"), "massive", "1 day", frame)
    bars.close()
    app, window = create_app(AppConfig(db_path=db), argv=["test"])
    window.show()
    yield app, window
    _close(app, window)


def _corporate(app, window, page_name, ticker="MSFT"):
    page = window.show_page(page_name)
    page._ticker.set_text(ticker)
    page.show(False)
    wait_for(app, lambda: page.data is not None or "stored" in page._header._status.full_text())
    return page


def test_dvd_shows_the_yields_growth_and_history(corporate_app):
    app, window = corporate_app
    page = _corporate(app, window, "Dividends")
    assert page._yield.value_text() == f"{4.64 / 400:.2%}"
    assert page._indicated.value_text() == f"{3.64 / 400:.2%}"
    assert page._growth_1y.value_text() == f"{3.64 / 3.32 - 1:+.1%}"
    assert page._growth_3y.value_text() == "—"
    assert page._frequency.value_text() == "Quarterly"
    assert page._close.value_text() == "400.00"
    table = page._table
    assert table.rowCount() == 9 and table.item(0, 0).text() == "2026-11-19"
    kinds = [table.item(r, 7).text() for r in range(table.rowCount())]
    assert kinds.count("Special") == 1
    assert page._stack.currentWidget() is page._chart
    assert page._key_note.isVisibleTo(page)                          # no Massive key here
    assert page._header._status.full_text().startswith("MSFT · 9 dividends stored, covering "
                                                       "from 2024-11-28")


def test_si_shows_the_latest_report_and_the_history(corporate_app):
    app, window = corporate_app
    page = _corporate(app, window, "Short interest")
    assert page._shares.value_text() == "60.00M"
    assert page._change.value_text() == f"{60 / 55 - 1:+.1%}"
    assert page._days.value_text() == "3.00"
    assert page._latest_card.subtitle.full_text() == "Settled 2026-11-14"
    table = page._table
    assert table.rowCount() == 3 and table.item(0, 0).text() == "2026-11-14"
    assert table.item(0, 2).text() == "+5.00M" and table.item(2, 2).text() == "—"
    assert table.item(0, 6).text() == "390.00"                       # the last stored close then
    assert len(page._chart._plots) == 3


def test_dvd_and_si_name_what_isnt_stored_and_open_from_ctrl_k(corporate_app):
    app, window = corporate_app
    page = _corporate(app, window, "Dividends", "AAPL")
    assert page._header._status.full_text() == ("no dividends stored for AAPL: press Fetch "
                                                "from Massive")
    page.show(True)
    wait_for(app, lambda: "massive] key" in page._header._status.full_text())
    for alias, name in (("DVD", "Dividends"), ("SI", "Short interest")):
        window.show_page("Dashboard")
        window._top.search._commands[f"{alias}: go to {name}"]()
        assert window._active == name


def test_si_formats_shares():
    from quant_hub.gui.pages.short_interest import shares_text
    assert shares_text(60e6) == "60.00M" and shares_text(512_300) == "512.3K"
    assert shares_text(None) == "—"



@pytest.fixture
def des_app(tmp_path):
    """A company stored whole (test_description's MSFT-shaped filer): facts
    with a cover page and the public float, the profile and filings with a
    10-K, dividends, short interest, and closes beside SPY's; no SEC
    identity and no Massive key."""
    from quant_hub.storage.schema import prepare_store
    from test_description import store_company
    db = tmp_path / "market_data.db"
    prepare_store(db)
    store_company(db, "MSFT", 789019)
    app, window = create_app(AppConfig(db_path=db), argv=["test"])
    window.show()
    yield app, window
    _close(app, window)


def _description(app, window, identifier="MSFT", refresh=False):
    page = window.show_page("Description")
    page._identifier.set_text(identifier)
    before = page.data
    page.show(refresh)
    wait_for(app, lambda: page.data is not None and page.data is not before
             and page.data.identifier == identifier, timeout_s=20)
    return page


def _figures(table):
    return {table.item(r, 0).text(): table.item(r, 1) for r in range(table.rowCount())}


def test_des_shows_every_section_from_the_store(des_app):
    app, window = des_app
    page = _description(app, window)
    assert page._header._status.full_text() == ("MSFT Corp (MSFT) · Nasdaq · "
                                                "Services-Prepackaged Software")
    assert page._last.value_text() == "400.00"
    assert page._stack.currentWidget() is page._chart
    valuation = _figures(page._valuation)
    assert valuation["Market cap"].text() == "$480.00B"              # 400 × 1.2B shares
    assert valuation["P/E, trailing"].text() == f"{400 * 1.2e9 / 60:,.1f}x"
    assert valuation["P/E, trailing"].toolTip().startswith("Computed: market cap ÷ net income")
    dividends = _figures(page._dividends)
    assert dividends["12-month yield"].text() == f"{4.64 / 400:.2%}"
    assert dividends["Indicated yield"].text() == f"{3.64 / 400:.2%}"
    assert dividends["Payout ratio"].text() == f"{16 / 60:.1%}"
    assert dividends["Last ex-date"].text() == "2026-11-19"
    risk = _figures(page._risk)
    assert re.fullmatch(r"1\.\d\d ± 0\.\d\d", risk["β on SPY"].text())
    assert risk["β on SPY"].toolTip().startswith("Raw β with its Newey–West error")
    assert risk["Short interest"].text() == "60.00M"
    assert risk["Short % of shares out"].text() == "5.00%"
    assert risk["Days to cover"].text() == "3.00" and risk["Settled"].text() == "2026-11-14"
    size = _figures(page._size)
    assert size["Shares outstanding"].text() == "1.20B"
    assert size["Shares as of"].text() == "2026-10-20"
    assert size["Public float"].text() == "$3.60T"
    assert size["Float as of"].text() == "2025-12-31"
    assert size["Float shares"].text().startswith("≈ ")
    profile = _figures(page._profile)
    assert profile["CIK"].text() == "789019" and profile["Fiscal year end"].text() == "June 30"
    assert page._setup_note.isVisibleTo(page)                        # no identity, no key
    opened = []
    page._open_url = opened.append
    page.open_ten_k()
    assert opened == ["https://www.sec.gov/Archives/edgar/data/789019/000119312526323660/"
                      "msft-20260630.htm"]


def test_an_old_share_count_leaves_the_market_cap_out(des_app, tmp_path):
    """BRK.B's shape: one count, from 2011, and no diluted shares (D208)."""
    from datetime import datetime

    from quant_hub.storage.fundamentals_store import FundamentalsStore
    from test_earnings_matrix import book, cover
    store = FundamentalsStore(tmp_path / "market_data.db")
    store.save_facts(789019, "MSFT Corp", [*book(), *cover(("2011-04-29", 941_481))],
                     datetime(2026, 11, 28, 9, 0))
    store.close()
    app, window = des_app
    page = _description(app, window)
    valuation = _figures(page._valuation)
    assert {cell.text() for cell in valuation.values()} == {"—"}
    for cell in valuation.values():
        assert "from 2011-04-29, too old" in cell.toolTip().replace("\n", " ")
    size = _figures(page._size)
    assert size["Shares as of"].text() == "2011-04-29"       # as filed, with its date
    em = _earnings(app, window)
    rows = {em._multiples.item(r, 0).text(): r for r in range(em._multiples.rowCount())}
    cap = em._multiples.item(rows["Market cap"], 1)
    assert cap.text() == "—" and "from 2011-04-29, too old" in cap.toolTip().replace("\n", " ")


def test_des_valuation_is_ems_last_4q(des_app):
    app, window = des_app
    des = _figures(_description(app, window)._valuation)
    em = _earnings(app, window)
    table = em._multiples
    rows = {table.item(r, 0).text(): r for r in range(table.rowCount())}
    for label, em_label in (("P/E, trailing", "P/E"), ("P/S", "P/S"), ("P/B", "P/B"),
                            ("EV/Sales", "EV/Sales")):
        assert des[label].text() == table.item(rows[em_label], 1).text()


def test_des_names_what_isnt_stored_and_what_a_fetch_skipped(des_app):
    app, window = des_app
    page = _description(app, window, "AAPL")
    assert page._valuation_card.subtitle.full_text() == (
        "AAPL isn't in the stored SEC ticker map: press Fetch all, or use the CIK")
    assert page._dividends_card.subtitle.full_text() == ("no dividends stored for AAPL: press "
                                                         "Fetch all")
    assert _figures(page._risk)["β on SPY"].toolTip() == ("No stored daily bars for AAPL: sync "
                                                          "them on the Regression page")
    assert page._stack.currentWidget() is page._empty
    assert not page._ten_k_button.isEnabled() and page._shortcuts["Dividends"].isEnabled()
    page = _description(app, window, "MSFT", refresh=True)
    note = page._note._text.text()
    assert note.startswith("SEC facts: refresh failed (set [sec] identity")
    assert "Dividends: not fetched: set [massive] key" in note


def test_des_shortcuts_open_each_page_on_the_company(des_app):
    app, window = des_app
    page = _description(app, window)
    loaded = {"Financials": "result", "Earnings matrix": "data", "Filings": "result",
              "Dividends": "data", "Short interest": "data"}
    for name, attribute in loaded.items():
        window.show_page("Description")
        page.open_page(name)
        assert window._active == name
        target = window.show_page(name)
        field = getattr(target, "_identifier", None) or target._ticker
        assert field.text() == "MSFT"
        wait_for(app, lambda t=target, a=attribute: getattr(t, a) is not None)
    window.show_page("Description")
    assert page._shortcuts["Chart"].isEnabled()                 # its bars are stored
    page.open_page("Chart")
    chart = window.show_page("Chart")
    wait_for(app, lambda: chart.bars is not None)
    assert chart.bars.symbol == "MSFT"
    window.show_page("Description")
    page.open_page("Prices")
    prices = window.show_page("Prices")
    wait_for(app, lambda: prices._listed)
    assert prices._series_field.current() == "MSFT"
    window.show_page("Description")
    page.open_page("Regression")
    regression = window.show_page("Regression")
    wait_for(app, lambda: regression._target.current() == "MSFT")
    assert regression._regressors[0].current() == "SPY"
    window.show_page("Dashboard")
    window._top.search._commands["DES: go to Description"]()
    assert window._active == "Description"


def test_des_formats_money_and_counts():
    from quant_hub.gui.pages.description import count_text, money_text
    assert money_text(3.6e12) == "$3.60T" and money_text(-4.5e8) == "−$450.00M"
    assert money_text(2.5e9, "EUR") == "2.50B EUR" and money_text(None) == "—"
    assert count_text(7.43e9) == "7.43B" and count_text(512_300) == "512.30K"
    assert count_text(None) == "—"


@pytest.fixture
def movers_app(tmp_path):
    """Two sessions (Nov 25 and 27, 2026) with a 4-for-1 split between, the
    ticker list and the SEC's share counts, stored through the service on
    test_market_summary's fakes; no Massive key in the app."""
    from quant_hub.storage.market_store import MarketStore
    from quant_hub.storage.schema import prepare_store
    from test_market_summary import FakeMassive, run_all, service
    db = tmp_path / "market_data.db"
    prepare_store(db)
    store = MarketStore(db)
    run_all(service(store, FakeMassive()).latest_steps())
    store.close()
    app, window = create_app(AppConfig(db_path=db), argv=["test"])
    window.show()
    yield app, window, db
    _close(app, window)


def _movers(app, window):
    page = window.show_page("Movers")
    wait_for(app, lambda: page.view is not None or page._header._status.full_text().startswith("no "))
    return page


def test_most_shows_the_lists_and_filters(movers_app):
    app, window, _db = movers_app
    page = _movers(app, window)
    assert page._header._status.full_text() == ("The session of 2026-11-27 · 2 stocks · changes "
                                                "from 2026-11-25")
    table = page._table
    assert [table.item(r, 1).text() for r in range(table.rowCount())] == ["AAA", "BBB"]
    assert table.item(0, 5).text() == "+10.00%" and table.item(0, 8).text() == "$440.00B"
    assert "4-for-1 split on 2026-11-27" in table.item(0, 5).toolTip()
    page._lists.changed.emit("Losers")
    assert table.item(0, 1).text() == "BBB" and table.item(0, 5).text() == "-10.00%"
    page._min_cap.select.set_current("$200B")
    assert table.rowCount() == 1 and table.item(0, 1).text() == "AAA"
    assert page._table_card.subtitle.full_text().startswith("Losers · 2026-11-27 · 1 rows")
    assert page._coverage._text.text().startswith("2 sessions stored, 2026-11-25 to 2026-11-27")
    page._session.select.set_current("2026-11-25")
    wait_for(app, lambda: page.view.day.isoformat() == "2026-11-25")
    assert page._stack.currentWidget() is page._empty              # no session before it


def test_movers_shows_a_session_another_page_stored(movers_app):
    from datetime import date, datetime

    from quant_hub.data.market_summary import DayRow
    app, window, _db = movers_app
    page = _movers(app, window)
    window.show_page("Dashboard")
    window._core.market_store.save_session(
        "massive", date(2026, 11, 30), [DayRow("AAA", 1, 1, 1, 1, 1e6)], datetime(2026, 12, 1))
    window.show_page("Movers")
    wait_for(app, lambda: page.view.day == date(2026, 11, 30))
    assert page._header._status.full_text().startswith("The session of 2026-11-30")


def test_most_says_when_no_row_has_a_cap(movers_app):
    # G5b item 4: without [sec] identity no row has a cap, and a minimum
    # drops every row; the table says so, not only "no rows pass".
    from dataclasses import replace
    app, window, _db = movers_app
    page = _movers(app, window)
    capless = tuple(replace(m, cap=replace(m.cap, value=None)) for m in page.view.movers)
    page._view = replace(page.view, movers=capless)
    page._min_cap.select.set_current("$2B")
    page._render()
    assert page._stack.currentWidget() is page._empty
    assert page._empty._body.text().startswith("No row has a market cap: caps need [sec] "
                                               "identity.")
    # with no ticker list the identity isn't what's missing
    page._view = replace(page.view, tickers_fetched=None, note="no ticker list stored")
    page._render()
    assert page._empty._body.text() == "No ticker list stored"
    page._view = replace(page.view, tickers_fetched=page.view.frames_fetched)
    page._min_cap.select.set_current("Any")
    page._render()
    assert page._stack.currentWidget() is page._table


def test_most_keeps_the_names_readable_beside_a_filled_sector(movers_app):
    from dataclasses import replace

    from quant_hub.gui.pages.movers import NAME_MIN
    app, window, _db = movers_app
    window.resize(1280, 800)
    page = _movers(app, window)
    page._view = replace(page.view, sectors={
        m.cik: ("Transportation and utilities", "") for m in page.view.movers})
    page._render()
    _settle(app)
    assert page._table.item(0, 9).text() == "Transportation and utilities"
    assert page._table.columnWidth(2) >= NAME_MIN


def test_most_opens_des_on_a_row(movers_app):
    app, window, _db = movers_app
    page = _movers(app, window)
    page.open_description(0)
    assert window._active == "Description"
    assert window.show_page("Description")._identifier.text() == "AAA"
    window.show_page("Dashboard")
    window._top.search._commands["MOST: go to Movers"]()
    assert window._active == "Movers"
    assert "Fetch the market summary" in window._top.search._commands


class EveryDay:
    """A Massive fake with a session every day it's asked for."""

    def __init__(self):
        self.calls = []

    def market_summary(self, day):
        self.calls.append(day)
        from test_market_summary import row
        return [row("AAA", 100.0), row("BBB", 50.0)]

    def splits(self, since):
        return []


def test_most_backfill_runs_stops_and_resumes(movers_app):
    from quant_hub.storage.market_store import MarketStore
    from test_market_summary import service
    app, window, db = movers_app
    page = _movers(app, window)
    store, massive = MarketStore(db), EveryDay()
    page._service = service(store, massive)
    page._chain._scale = 0.03 / 12.5                             # 30 ms, not 12.5 s
    page.backfill()
    wait_for(app, lambda: len(massive.calls) >= 2)
    page.stop()
    wait_for(app, lambda: not page.running)
    stored = len(store.sessions("massive"))
    assert 2 < stored < 8
    assert "Backfilling: Stopped." in page._progress._text.text()
    page.backfill()
    wait_for(app, lambda: not page.running and "Done" in page._progress._text.text(),
             timeout_s=20)
    assert len(store.sessions("massive")) == 8                      # the ten days' sessions
    assert len(massive.calls) == len(set(massive.calls)) == 6       # each missing day once
    store.close()


def test_most_without_a_key_says_how_to_fetch(movers_app):
    app, window, _db = movers_app
    page = _movers(app, window)
    assert page._key_note.isVisibleTo(page)
    page.fetch_latest()
    wait_for(app, lambda: not page.running)
    assert "Couldn't start: fetching needs [massive] key" in page._progress._text.text()


@pytest.fixture
def heatmap_app(tmp_path):
    """SPY's and two sector funds' reports, three sessions, the ticker list,
    share counts and two of three CUSIPs mapped (test_heatmap's store); no
    SEC identity."""
    from quant_hub.storage.schema import prepare_store
    from test_heatmap import store_heatmap
    db = tmp_path / "market_data.db"
    prepare_store(db)
    store_heatmap(db)
    app, window = create_app(AppConfig(db_path=db), argv=["test"])
    window.show()
    yield app, window
    _close(app, window)


def _heatmap(app, window):
    page = window.show_page("Heatmap")
    wait_for(app, lambda: page.view is not None)
    return page


def test_hmap_draws_the_index_by_sector_and_zooms(heatmap_app):
    from quant_hub.gui.theme import PALETTE
    app, window = heatmap_app
    page = _heatmap(app, window)
    assert page._header._status.full_text() == ("S&P 500 · the session of 2026-11-27 · 3 stocks "
                                                "· N-PORT as of 2026-09-30")
    tiles = {t.key: t for t in page._treemap.tiles}
    assert set(tiles) == {"AAA", "BBB", "CUSIP 000000CC3"}
    assert (tiles["AAA"].fill, tiles["AAA"].ink) == (PALETTE.diverging[8],
                                                     PALETTE.diverging_ink[8])
    assert tiles["BBB"].detail == "-4.08%" and tiles["CUSIP 000000CC3"].fill == ""
    assert "1 without a ticker" in page._sources._text.text()
    assert page._movers.item(0, 0).text() == "AAA"
    page.zoom("Technology")
    assert {t.key for t in page._treemap.tiles} == {"AAA", "BBB"} and page._back.isVisibleTo(page)
    page.zoom("Technology")
    assert len(page._treemap.tiles) == 3 and not page._back.isVisibleTo(page)


def test_hmap_says_when_no_stock_has_a_cap(heatmap_app):
    # G5b item 5: sized by market cap with no caps, the map was blank; it
    # says why, and the table still shows the stocks.
    from dataclasses import replace
    app, window = heatmap_app
    page = _heatmap(app, window)
    page._view = replace(page.view, tiles=tuple(replace(t, cap=None) for t in page.view.tiles))
    page._size.select.set_current("Market cap")
    page._render()
    assert page._stack.currentWidget() is page._empty
    assert page._empty._title.text() == "No stock has a market cap"
    assert page._empty._body.text().endswith("Or size by Weight or Equal.")
    page._size.select.set_current("Equal")
    page._render()
    assert page._stack.currentWidget() is page._map_holder


def test_a_cap_on_diluted_shares_reads_as_approximate_on_both_pages(tmp_path):
    """D180: Beta has no cover-page count, so its cap stands on the diluted
    shares and says so. Movers and the Heatmap show the same one."""
    from quant_hub.storage.schema import prepare_store
    from test_heatmap import store_heatmap
    db = tmp_path / "market_data.db"
    prepare_store(db)
    store_heatmap(db, covers=(1,))
    app, window = create_app(AppConfig(db_path=db), argv=["test"])
    window.show()
    try:
        page = _heatmap(app, window)
        page._modes.changed.emit("Table")
        table = page._table
        heat = {table.item(r, 0).text(): table.item(r, table.columnCount() - 1)
                for r in range(table.rowCount())}
        tip = next(t for t in page._treemap.tiles if t.key == "BBB").tip
        movers = _movers(app, window)._table
        most = {movers.item(r, 1).text(): movers.item(r, 8) for r in range(movers.rowCount())}
        for cells in (heat, most):
            assert cells["AAA"].text() == "$110.00B" and "diluted" not in cells["AAA"].toolTip()
            assert cells["BBB"].text() == "≈ $23.50B"
            assert "weighted-average diluted" in cells["BBB"].toolTip()
        assert "Market cap ≈ $23.50B" in tip
    finally:
        _close(app, window)


def test_hmap_table_clicks_and_ctrl_k(heatmap_app):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    app, window = heatmap_app
    page = _heatmap(app, window)
    page._modes.changed.emit("Table")
    assert page._stack.currentWidget() is page._table
    assert [page._table.item(r, 0).text() for r in range(3)] == ["AAA", "BBB", "CUSIP 000000CC3"]
    page._modes.changed.emit("Map")
    _settle(app)
    header = page._treemap.header_rect("Technology")
    QTest.mouseClick(page._treemap, Qt.LeftButton, pos=header.center().toPoint())
    assert {t.key for t in page._treemap.tiles} == {"AAA", "BBB"}
    rect = page._treemap.tile_rect("AAA")
    QTest.mouseClick(page._treemap, Qt.LeftButton, pos=rect.center().toPoint())
    assert window._active == "Description"
    assert window.show_page("Description")._identifier.text() == "AAA"
    for alias in ("HMAP", "IMAP"):
        window.show_page("Dashboard")
        window._top.search._commands[f"{alias}: go to Heatmap"]()
        assert window._active == "Heatmap"


def test_hmap_watchlist_and_no_identity(heatmap_app):
    app, window = heatmap_app
    window._core.state_store.save("markets", {"symbols": ["AAA", "ZZZ"]})
    page = _heatmap(app, window)
    assert page._identity_note.isVisibleTo(page)
    page._universe.select.set_current("Markets watchlist")
    wait_for(app, lambda: page.view.universe == "Markets watchlist")
    assert page._size.current() == "Market cap"
    assert [t.key for t in page._treemap.tiles] == ["AAA"]          # ZZZ has no cap
    assert page._map_card.subtitle.full_text().endswith("1 without a market cap not drawn")
    page.fetch()
    wait_for(app, lambda: not page.running)
    assert "Couldn't start: set [sec] identity" in page._progress._text.text()


def test_hmap_with_no_session_draws_the_holdings_and_reads_again_on_return(tmp_path):
    """D151: before any session, the holdings in gray with Open Movers. A
    session stored while the page is away shows on coming back: the page
    reads on every show, not only its first."""
    from quant_hub.storage.schema import prepare_store
    from test_heatmap import store_heatmap, store_sessions
    db = tmp_path / "market_data.db"
    prepare_store(db)
    store_heatmap(db, sessions=False)
    app, window = create_app(AppConfig(db_path=db), argv=["test"])
    window.show()
    try:
        page = _heatmap(app, window)
        assert page._header._status.full_text() == ("S&P 500 · no session stored · 3 stocks · "
                                                    "N-PORT as of 2026-09-30")
        assert page._stack.currentWidget() is page._map_holder
        assert {t.key: t.fill for t in page._treemap.tiles} == {
            "AAA": "", "BBB": "", "CUSIP 000000CC3": ""}               # the "no value" fill
        assert page._map_card.subtitle.full_text() == "S&P 500 · no session · sized by weight"
        assert "press Fetch latest on the Movers page" in page._sources._text.text()
        assert page._movers_link.isVisibleTo(page) and page._movers.rowCount() == 0
        page._movers_link.click()
        wait_for(app, lambda: window._active == "Movers")
        store_sessions(db)                                  # Fetch latest, as it were
        window.show_page("Heatmap")
        wait_for(app, lambda: page.view.day is not None)
        assert page._header._status.full_text().startswith("S&P 500 · the session of 2026-11-27")
        assert not page._movers_link.isVisibleTo(page)
        assert {t.key: t.fill != "" for t in page._treemap.tiles}["AAA"]
    finally:
        _close(app, window)


# ------------------------------------------------------------ World (D179)
@pytest.fixture
def world_app(tmp_path):
    """Builds the app on a store holding ``stored`` sessions of every fund
    on World's list; ``trades`` thins them."""
    from datetime import datetime, time

    from quant_hub.data.world import TICKERS
    from quant_hub.storage.market_store import MarketStore
    from quant_hub.storage.schema import prepare_store
    from test_world import READ_AT, fund_rows
    made = []

    def make(stored=(), trades=5000, tickers=TICKERS):
        db = tmp_path / "market_data.db"
        prepare_store(db)
        store = MarketStore(db)
        for day in stored:
            store.save_session("massive", day, fund_rows(day, tickers, trades), READ_AT)
        if stored:                                       # as a fetch leaves them
            store.save_splits("massive", [], datetime.combine(max(stored), time(20, 20)))
        store.close()
        made.append(create_app(AppConfig(db_path=db), argv=["test"]))
        made[-1][1].show()
        return made[-1]
    yield make
    for app, window in made:
        _close(app, window)


def _world(app, window):
    page = window.show_page("World")
    wait_for(app, lambda: page.view is not None
             or page._header._status.full_text().startswith("no "))
    return page


def _world_row(page, ticker):
    table = page._table
    return next(r for r in range(table.rowCount()) if table.item(r, 1).text() == ticker)


def test_world_shows_the_board_by_group_with_its_colors(world_app):
    from datetime import date

    from quant_hub.data.trading_calendar import trading_days
    from quant_hub.data.world import tint
    from quant_hub.gui.theme import PALETTE
    from test_world import T
    app, window = world_app(trading_days(date(2026, 12, 14), T))
    page = _world(app, window)
    table = page._table
    assert page._header._status.full_text() == "Close of Tue 2026-12-22 · dollars"
    assert len(page.shown) == 37 and table.rowCount() == 42               # and five groups
    assert table.item(0, 0).text() == "Regions" and table.item(1, 1).text() == "ACWI"
    row = _world_row(page, "EWJ")
    assert [table.item(row, c).text() for c in range(9)] == [
        "    Japan", "EWJ", "122.00", "+0.83%", "+6.09%", "—", "—", "—", ""]
    day, week = tint(122 / 121 - 1, 1), tint(122 / 115 - 1, 5)
    assert table.item(row, 3).background().color().name() == PALETTE.diverging[day].lower()
    assert table.item(row, 4).background().color().name() == PALETTE.diverging[week].lower()
    assert table.item(row, 4).foreground().color().name() == PALETTE.diverging_ink[week].lower()
    # each empty cell says why, and each filled one where it came from
    assert table.item(row, 3).toolTip() == ("+1.00 from 121.00 on 2026-12-21\n"
                                            "Price only: its distributions aren't stored")
    assert table.item(row, 6).toolTip() == "Needs the session of 2025-12-31: press Fetch."
    assert table.item(row, 7).toolTip() == ("7 of the year's 251 sessions are stored: Backfill "
                                            "two years.")
    assert "5 sessions" in table.horizontalHeaderItem(4).toolTip()
    assert page._paid_note._text.text() == ("Changes are price only: press Fetch for the funds' "
                                            "distributions.")
    assert page._history_card.isVisibleTo(page) and page._backfill_button.isVisibleTo(page)
    assert page._history._text.text().startswith("7 of the year's 251 sessions are stored. The ")
    page._views.changed.emit("Commodities")
    assert len(page.shown) == 14 and table.item(0, 0).text() == "Broad"


def test_world_paints_the_colors_it_sets(world_app):
    """The theme styles every table cell, and a styled cell ignores its own
    background: the pixels are read, not the item's color. A selected row
    keeps them."""
    from quant_hub.gui.theme import PALETTE
    from test_world import D2, D3
    app, window = world_app((D2, D3))
    page = _world(app, window)
    table = page._table
    row = _world_row(page, "SPY")
    want = table.item(row, 3).background().color().name()
    assert want in [c.lower() for c in PALETTE.diverging] and table.item(row, 3).text() == "+0.98%"

    def painted(column):
        _settle(app)
        rect = table.visualItemRect(table.item(row, column))
        return table.viewport().grab(rect).toImage().pixelColor(3, rect.height() // 2).name()
    assert painted(3) == want and painted(2) != want
    page.pick(row)
    table.selectRow(row)
    assert painted(3) == want


def test_world_marks_a_thin_close_and_a_fund_that_stopped(world_app):
    from quant_hub.data.world import TICKERS
    from test_world import D3, T
    app, window = world_app((D3, T), trades=999, tickers=[t for t in TICKERS if t != "EWK"])
    page = _world(app, window)
    table = page._table
    row, gone = _world_row(page, "ENZL"), _world_row(page, "EWK")
    assert table.item(row, 8).text() == "thin"
    assert table.item(row, 8).toolTip() == ("999 trades this session, so the close can be hours "
                                            "old")
    assert [table.item(gone, c).text() for c in range(2, 9)] == ["—"] * 6 + [""]
    for column in range(2, 8):
        assert table.item(gone, column).toolTip().startswith("No trade in this session. The fund ")


def test_world_sorts_within_the_groups(world_app):
    from quant_hub.data.world import EUROPE, FUNDS
    from test_world import D2, D3
    app, window = world_app((D2, D3))
    page = _world(app, window)
    listed = [f.ticker for f in FUNDS if f.group == EUROPE]
    europe = lambda: [r.ticker for r in page.shown if r.fund.group == EUROPE]     # noqa: E731
    head = page._table.horizontalHeader()
    assert europe() == listed
    head.sectionClicked.emit(1)
    assert europe() == sorted(listed) and page.shown[0].ticker == "ACWI"
    assert page._table.horizontalHeaderItem(1).text() == "Fund ↑"
    head.sectionClicked.emit(1)
    assert europe() == sorted(listed, reverse=True)
    head.sectionClicked.emit(1)
    assert europe() == listed and page._table.horizontalHeaderItem(1).text() == "Fund"
    head.sectionClicked.emit(6)                        # every YTD is missing: the list's order
    assert europe() == listed and page._table.horizontalHeaderItem(6).text() == "YTD ↓"


def test_world_a_click_shows_the_fund_and_a_double_click_opens_chart(world_app):
    from test_world import D2, D3
    app, window = world_app((D2, D3))
    page = _world(app, window)
    assert page._fund_card.subtitle.full_text() == "Click a row"
    page._table.cellClicked.emit(0, 0)                                       # a group's heading
    assert not page._fund_text.isVisibleTo(page)
    page._table.cellClicked.emit(_world_row(page, "EWT"), 0)
    assert page._fund_card.subtitle.full_text() == "EWT · Taiwan"
    text = page._fund_text._text.text()
    assert text.startswith("iShares MSCI Taiwan ETF: MSCI Taiwan 25/50. It stands in for the "
                           "TAIEX, a different index. In dollars, so it holds TWD's move too.")
    assert "Its fee was 0.59% a year on 2026-12-23." in text
    assert "No daily bars stored, so Chart can't show it" in text
    assert [page._anchors.item(r, 1).text() for r in range(4)] == [
        "2026-12-02", "2026-11-25", "2026-11-03", "2025-12-31"]
    assert page._anchors.item(0, 2).text() == "102.00"
    page._table.cellClicked.emit(_world_row(page, "SPY"), 0)
    assert "It follows the index itself." in page._fund_text._text.text()
    page._table.cellDoubleClicked.emit(_world_row(page, "SPY"), 0)
    assert window._active == "Chart"


def test_world_codes_open_their_view_and_the_backfill_runs_on_movers(world_app, monkeypatch):
    from test_world import D2, D3
    app, window = world_app((D2, D3))
    commands = window._top.search._commands
    commands["GLCO: go to World"]()
    page = window.show_page("World")
    wait_for(app, lambda: page.view is not None)
    assert window._active == "World" and page.shown[0].ticker == "DBC"
    window.show_page("Dashboard")
    commands["WEI: go to World"]()
    assert page.shown[0].ticker == "ACWI" and page._which == "Indices"
    started = []
    movers = window.show_page("Movers")
    monkeypatch.setattr(movers, "backfill", lambda: started.append(True))
    window.show_page("World")
    page._backfill_button.click()
    assert started == [True] and window._active == "Movers"


def test_world_on_an_empty_store_and_a_fetch_from_there(world_app):
    app, window = world_app()
    page = _world(app, window)
    assert page._stack.currentWidget() is page._empty
    assert page._empty._title.text() == "No sessions stored"
    assert page._empty._body.text().startswith("Press Fetch: the latest sessions")
    assert page._key_note.isVisibleTo(page) and not page._history_card.isVisibleTo(page)
    page.fetch()
    wait_for(app, lambda: not page.running)
    assert "[massive] key" in page._progress._text.text()


def test_world_fetches_what_is_missing_and_shows_it(world_app, tmp_path):
    from test_world import FakeMassive, Rig, T
    app, window = world_app()
    page = _world(app, window)
    massive = FakeMassive()
    rig = Rig(tmp_path / "fetched.db", massive)
    try:
        page._service, page._chain._scale = rig.service, 0.0
        page.fetch()
        assert page._stop_button.isEnabled() and not page._fetch_button.isEnabled()
        wait_for(app, lambda: not page.running and page.view is not None
                 and page.view.note == "", timeout_s=30)
        assert len(massive.calls) == 7 and page.view.day == T
        assert page._fetch_button.isEnabled() and not page._paid_note.isVisibleTo(page)
        row = _world_row(page, "EWT")
        assert page._table.item(row, 5).text() == "+8.33%"
        assert "+1.67% in price, and 6.67% paid out (8.00 a share)" in page._table.item(
            row, 5).toolTip()
    finally:
        rig.close()


_WORLD_WIDTH = r"""
import json, sys, time
from datetime import date, datetime
from pathlib import Path
from quant_hub.app import create_app
from quant_hub.config import AppConfig
from quant_hub.data.market_summary import DayRow
from quant_hub.data.world import TICKERS
from quant_hub.storage.market_store import MarketStore
from quant_hub.storage.schema import prepare_store
db = Path(sys.argv[1]) / "market_data.db"
prepare_store(db)
store = MarketStore(db)
for day, close in ((date(2025, 12, 31), 250.0), (date(2026, 11, 20), 500.0),
                   (date(2026, 12, 15), 520.0), (date(2026, 12, 21), 560.0),
                   (date(2026, 12, 22), 640.0)):
    store.save_session("massive", day, [DayRow(t, close, close, close, close, 1e6, close, 12)
                                        for t in TICKERS], datetime(2026, 12, 23, 9, 0))
store.close()
app, window = create_app(AppConfig(db_path=db, ibkr_enabled=False), argv=["test"])
window.show()
window.resize(1280, 800)
page = window.show_page("World")
deadline = time.perf_counter() + 30
while page.view is None:
    if time.perf_counter() > deadline:
        print("timed out"); sys.exit(1)
    app.processEvents(); time.sleep(0.005)
table = page._table
row = next(r for r in range(table.rowCount()) if table.item(r, 1).text() == "MCHI")
page.pick(row)                                   # its card has the longest text
until = time.perf_counter() + 0.5                # the grid lays out on a timer
while time.perf_counter() < until:
    app.processEvents(); time.sleep(0.005)
print("RESULT: " + json.dumps({"cells": [table.item(row, c).text() for c in (2, 3, 6, 8)],
                               "window": window.width(),
                               "past the edge": table.horizontalScrollBar().maximum()}))
app.aboutToQuit.emit()
"""


def test_world_fits_1280_with_its_widest_numbers_and_windows_fonts(tmp_path):
    import json
    assert json.loads(_with_windows_fonts(_WORLD_WIDTH, tmp_path)) == {
        "cells": ["640.00", "+14.29%", "+156.00%", "thin"], "window": 1280, "past the edge": 0}
