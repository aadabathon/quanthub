"""The Trades page's measured figures when an import changes the history.

The worker is a list of jobs the test runs, so a result can land at the
moment each test needs. Prices are flat stored ``file`` bars, so every
account value is known: $1,000 in, 10 MSFT from $50 to $60 (+$100), then
$1,000 more and 10 AAPL from $50 to $40 (−$100) end at $2,000.
"""

import os

import pandas as pd
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from quant_hub.gui.pages.trades import TradesPage  # noqa: E402
from quant_hub.services.activity import ActivityService  # noqa: E402
from quant_hub.services.file_import import FILE_SOURCE, FileSource  # noqa: E402
from quant_hub.services.market_service import MarketService  # noqa: E402
from quant_hub.storage.activity_store import ActivityStore  # noqa: E402
from quant_hub.storage.bar_store import BarStore, InstrumentKey  # noqa: E402
from quant_hub.storage.position_store import PositionStore  # noqa: E402
from quant_hub.storage.state_store import ViewStateStore  # noqa: E402

DAYS = pd.bdate_range(end=pd.Timestamp.today().normalize() - pd.Timedelta(days=1), periods=300)
HEADER = "date,account,kind,symbol,quantity,price,commission,fees,amount\n"


class Jobs:
    """A stand-in TaskRunner, first in, first out, run by the test."""

    def __init__(self) -> None:
        self._waiting = []

    def submit(self, fn, on_done=None, on_error=None) -> None:
        self._waiting.append((fn, on_done, on_error))

    def work(self):
        """Do the next job; what's returned delivers its result."""
        fn, on_done, on_error = self._waiting.pop(0)
        try:
            result = fn()
        except Exception as exc:
            return lambda exc=exc: on_error(exc)
        return lambda: on_done(result)

    def finish(self) -> None:
        while self._waiting:
            self.work()()


@pytest.fixture
def page():
    app = QApplication.instance() or QApplication(["test"])
    stores = bars, activity, positions, state = [
        store(":memory:") for store in (BarStore, ActivityStore, PositionStore, ViewStateStore)]
    for symbol, close in (("MSFT", 50.0), ("AAPL", 50.0), ("SPY", 500.0)):
        frame = pd.DataFrame({"open": close, "high": close, "low": close, "close": close,
                              "volume": 1e6}, index=DAYS)
        bars.insert_bars(InstrumentKey(symbol), FILE_SOURCE, "1 day", frame)
    page = TradesPage(ActivityService(activity, positions), MarketService([FileSource(bars)]),
                      Jobs(), state)
    page.on_show()
    page._tasks.finish()
    yield page
    page.deleteLater()
    app.processEvents()
    for store in stores:
        store.close()


def history(folder, name, symbol, bought, sold, price):
    """$1,000 in and 10 shares bought at $50 on one day, sold on another."""
    path = folder / name
    path.write_text(HEADER + f"{DAYS[bought].date()},Brokerage,deposit,,,,,,1000.00\n"
                    f"{DAYS[bought].date()},Brokerage,buy,{symbol},10,50.00,0,0,-500.00\n"
                    f"{DAYS[sold].date()},Brokerage,sell,{symbol},-10,{price:.2f},0,0,"
                    f"{10 * price:.2f}\n", encoding="utf-8")
    return path


@pytest.fixture
def first(tmp_path):
    return history(tmp_path, "first.csv", "MSFT", 100, 121, 60)


@pytest.fixture
def second(tmp_path):
    return history(tmp_path, "second.csv", "AAPL", 143, 165, 40)


def load(page, path):
    page.import_files([path])
    page._tasks.finish()


def measure(page):
    page.measure()
    page.measure_held()
    page._tasks.finish()


def figures(page):
    """Every measured figure and both notes, as shown."""
    tables = (page._timing_stats, page._trip_timing, page._held_stats)
    return ([table.value_text(key) for table in tables for key in table._values],
            page._timing_note._text.text(), page._held_note._text.text())


def assert_unmeasured(page, blank):
    assert figures(page) == blank and set(blank[0]) == {"—"}
    assert page._timing == {} and page._held_chart._plots == []
    assert page._timing_button.isEnabled() and page._held_button.isEnabled()


def test_an_import_that_adds_trades_clears_what_was_measured(page, first, second):
    blank = figures(page)
    load(page, first)
    measure(page)
    assert page._held_stats.value_text("in") == "$0.00"            # the first deposit is V0
    assert page._held_stats.value_text("v1") == "$1,100.00"
    assert page._timing_stats.value_text("e10") != "—"
    assert page._trip_timing.value_text("t_in") != "—" and page._held_chart._plots

    load(page, second)
    assert page._trips_table.rowCount() == 2
    assert_unmeasured(page, blank)
    page._trips_table.selectRow(1)                                 # MSFT, measured before
    assert page._trips_table.item(1, 0).text() == "MSFT" and page._pieces.rowCount() == 1
    assert_unmeasured(page, blank)

    measure(page)
    assert page._held_stats.value_text("in") == "$1,000.00"
    assert page._held_stats.value_text("v1") == "$2,000.00"
    assert page._timing_note._text.text().startswith("2 of 2 pieces")


def test_an_import_that_adds_nothing_keeps_what_was_measured(page, first, tmp_path):
    load(page, first)
    measure(page)
    measured = figures(page)
    bad = tmp_path / "bad.csv"
    bad.write_text(HEADER + "someday,Brokerage,deposit,,,,,,1000.00\n", encoding="utf-8")
    for path, said in ((first, "0 new of 3"), (bad, "Nothing was imported")):
        load(page, path)
        assert said in page._import_note._text.text()
        assert figures(page) == measured and page._timing and page._held_chart._plots


@pytest.mark.parametrize("before_the_import_lands", [True, False])
def test_a_measurement_of_the_old_history_is_never_drawn_after_an_import(
        page, first, second, before_the_import_lands):
    blank = figures(page)
    load(page, first)
    page.measure()
    page.measure_held()
    late = [page._tasks.work(), page._tasks.work()]                # measured on the first file
    page.import_files([second])
    imported = page._tasks.work()
    for deliver in ([*late, imported] if before_the_import_lands else [imported, *late]):
        deliver()
    page._tasks.finish()
    assert_unmeasured(page, blank)
    assert "2 round trips" in page._header._status.full_text()


def test_a_measurement_asked_for_during_an_import_is_drawn(page, first, second):
    load(page, first)
    page.import_files([second])
    page.measure()                          # waits its turn, so it reads the new history
    page.measure_held()
    page._tasks.finish()
    assert page._held_stats.value_text("v1") == "$2,000.00"
    assert page._timing_note._text.text().startswith("2 of 2 pieces")


def test_a_running_measurement_is_drawn_when_the_import_adds_nothing(page, first):
    load(page, first)
    page.measure_held()
    late = page._tasks.work()
    load(page, first)
    late()
    assert page._held_stats.value_text("v1") == "$1,100.00"
