"""The Short interest page (SI, S2), offscreen: a ticker with no reports, or
none stored, leaves nothing of the last ticker's on the page.

The page reads a scratch store through the real service, with no Massive key
and no stored closes. test_gui_smoke covers the page inside the app."""

import os
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")
pytest.importorskip("qtawesome")

from PySide6.QtCore import QCoreApplication, QEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from quant_hub.data.short_interest import ShortInterest  # noqa: E402
from quant_hub.gui.pages.short_interest import ShortInterestPage  # noqa: E402
from quant_hub.gui.theme import apply_theme  # noqa: E402
from quant_hub.services.corporate_actions import CorporateActionsService  # noqa: E402
from quant_hub.storage.corporate_store import CorporateStore  # noqa: E402
from quant_hub.storage.schema import prepare_store  # noqa: E402
from quant_hub.storage.state_store import ViewStateStore  # noqa: E402
from quant_hub.tasks import TaskRunner  # noqa: E402
from test_gui_smoke import wait_for  # noqa: E402

LATEST = date.today() - timedelta(days=15)
BEFORE = LATEST - timedelta(days=15)
FETCHED = datetime.now() - timedelta(days=1)
COVERS = LATEST - timedelta(days=730)
MSFT = [ShortInterest(BEFORE, 100_000, 50_000, 2.0), ShortInterest(LATEST, 200_000, 50_000, 4.0)]


class Shown:
    """The page over a store holding MSFT's two reports."""

    def __init__(self, folder):
        self.app = QApplication.instance() or QApplication(["test"])
        apply_theme(self.app)
        db = folder / "market_data.db"
        prepare_store(db)
        self.store = CorporateStore(db)
        self.store.save_short_interest("massive", "MSFT", MSFT, FETCHED, COVERS)
        self.tasks, self.state = TaskRunner(), ViewStateStore(":memory:")
        workstation = SimpleNamespace(quoted_closes=lambda ticker: (None, ""))
        self.page = ShortInterestPage(CorporateActionsService(self.store, None, workstation),
                                      self.tasks, self.state)

    def show(self, ticker):
        self.page.show_ticker(ticker)

        def answered():
            self.tasks.process_results()
            return not self.status.startswith("Reading")

        wait_for(self.app, answered)

    @property
    def status(self):
        return self.page._header._status.full_text()

    @property
    def tiles(self):
        return [tile.value_text() for tile in self._tiles()]

    @property
    def hints(self):
        return [tile._hint.full_text() for tile in self._tiles()]

    @property
    def subtitles(self):
        return [card.subtitle.full_text()
                for card in (self.page._latest_card, self.page._reports_card)]

    def _tiles(self):
        page = self.page
        return page._shares, page._change, page._days, page._volume

    def close(self):
        self.tasks.shutdown()
        self.page.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        self.store.close()
        self.state.close()


@pytest.fixture
def shown(tmp_path):
    shown = Shown(tmp_path)
    yield shown
    shown.close()


def check_msft(shown):
    assert shown.tiles == ["200.0K", "+100.0%", "4.00", "50.0K"]
    assert all(shown.hints)
    assert shown.subtitles == [f"Settled {LATEST}", "2 reports, latest first"]
    assert shown.page._table.rowCount() == 2
    assert shown.page._stack.currentWidget() is shown.page._chart


def check_cleared(shown, title, body):
    assert shown.tiles == ["—"] * 4
    assert shown.hints == [""] * 4
    assert shown.subtitles == ["", "Latest first"]
    assert shown.page._table.rowCount() == 0
    empty = shown.page._empty
    assert shown.page._stack.currentWidget() is empty
    assert (empty._title.text(), empty._body.text()) == (title, body)   # the guide quotes them


def test_a_ticker_with_no_reports_clears_the_last_tickers_figures(shown):
    shown.store.save_short_interest("massive", "AAPL", [], FETCHED, COVERS)
    shown.show("MSFT")
    check_msft(shown)
    shown.show("AAPL")
    assert shown.status.startswith("AAPL · 0 reports stored")
    check_cleared(shown, "No short interest for AAPL", "None in the stored reports.")
    shown.show("MSFT")
    check_msft(shown)


def test_a_ticker_that_fails_clears_the_last_tickers_figures(shown):
    shown.show("MSFT")
    check_msft(shown)
    shown.show("AAPL")                                               # never fetched
    why = "no short interest stored for AAPL: press Fetch from Massive"
    assert shown.status == why
    check_cleared(shown, "Couldn't show the short interest", why)
    shown.show("MSFT")
    check_msft(shown)
