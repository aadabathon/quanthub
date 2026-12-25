"""The Alerts page (ALb, D190), offscreen: the met ones and their answers,
the table, the form, the history, "Check now" in steps, the Windows
notification, the count in the sidebar and the status bar, ``AL`` and Find.

The page runs on test_alerts_service's stand-ins for Massive and the clock,
and on test_notify's for Windows, so no test reaches either."""

import json
import os
import time
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")
pytest.importorskip("qtawesome")

from PySide6.QtCore import QCoreApplication, QEvent, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from quant_hub.app import PAGE_ALIASES, create_app  # noqa: E402
from quant_hub.config import AppConfig  # noqa: E402
from quant_hub.data.alerts import parse  # noqa: E402
from quant_hub.data.market_summary import Split, TickerInfo  # noqa: E402
from quant_hub.data.names import COMPANY, FUND, Name  # noqa: E402
from quant_hub.events import AlertCount  # noqa: E402
from quant_hub.gui.components import is_empty  # noqa: E402
from quant_hub.gui.name_pages import pages_for  # noqa: E402
from quant_hub.gui.pages.alerts import COLUMNS, KINDS, NOTHING_CHECKS, AlertsPage  # noqa: E402
from quant_hub.gui.theme import apply_theme  # noqa: E402
from quant_hub.providers.massive import MassiveError, MassiveUnreachable  # noqa: E402
from quant_hub.services.notify import Notifier  # noqa: E402
from quant_hub.storage.alerts_store import AlertStore  # noqa: E402
from quant_hub.storage.state_store import ViewStateStore  # noqa: E402
from quant_hub.tasks import TaskRunner  # noqa: E402
from test_alerts_service import FRIDAY, D, Desk  # noqa: E402
from test_gui_smoke import _close, _with_windows_fonts, wait_for  # noqa: E402
from test_notify import Windows  # noqa: E402

COL = {name: i for i, (name, _side) in enumerate(COLUMNS)}


class Shown:
    """A page on a ``Desk``, with its own task runner to pump."""

    def __init__(self, desk, windows=None, ran=None, key=True):
        self.app = QApplication.instance() or QApplication(["test"])
        apply_theme(self.app)
        self.desk, self.windows = desk, windows or Windows()
        self.tasks, self.state = TaskRunner(), ViewStateStore(":memory:")
        self.counts, self.ran = [], ran
        self.notifier = Notifier(self.windows, windows=True, state=self.state)
        self.page = AlertsPage(desk.alerts, self.notifier, lambda: self.ran, self.tasks,
                               self.state, self.counts.append, spacing_scale=0,
                               now=lambda: desk.time.replace(tzinfo=None))
        self.page.show_page = self.page.show
        self.page.resize(1400, 1200)
        self.page.setVisible(True)
        self.open()

    def open(self):
        self.page.on_show()
        return self.settle()

    def settle(self):
        """Until no job is queued, running or waiting on another."""
        idle = 0
        deadline = time.perf_counter() + 10
        while idle < 4:
            assert time.perf_counter() < deadline, "the page never settled"
            done = []
            self.tasks.submit(lambda: None, on_done=lambda _r, d=done: d.append(1))
            while not done:
                self.tasks.process_results()
                self.app.processEvents()
                time.sleep(0.001)
            idle = 0 if self.page.running or self.page._busy else idle + 1
        return self.page

    def close(self):
        self.tasks.shutdown()
        self.page.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)

    @property
    def status(self):
        return self.page._header._status.full_text()

    def rows(self):
        table = self.page._table
        return [[table.item(r, c).text() for c in range(table.columnCount())]
                for r in range(table.rowCount())]

    def past(self):
        table = self.page._past_table
        return [[table.item(r, c).text() for c in range(table.columnCount())]
                for r in range(table.rowCount())]

    def fill(self, ticker, kind, level, why="why", plan="", until=""):
        page = self.page
        page._ticker.set_text(ticker)
        page._kind.select.set_current(kind)
        for field, text in ((page._level, level), (page._why, why), (page._plan, plan),
                            (page._until, until)):
            field.set_text(text)

    def set(self, *args, **kwargs):
        self.fill(*args, **kwargs)
        self.page.set_alert()
        return self.settle()


@pytest.fixture
def shown():
    opened = []

    def build(desk=None, **kwargs):
        opened.append(Shown(desk or Desk(), **kwargs))
        return opened[-1]
    yield build
    for one in opened:
        one.close()


def on(widget, page):
    return widget.isVisibleTo(page)


# -------------------------------------------------------------- empty states
def test_with_none_it_says_what_to_type_and_asks_windows_nothing(shown):
    s = shown()
    page = s.page
    assert page._empty._title.text() == "No alerts yet"
    assert page._empty._body.text() == "Type a ticker and a level."
    assert is_empty(page) and s.windows.asked == 0 and s.desk.massive.calls == []
    for hidden in (page._met_card, page._past_card, page._key_note, page._nothing_note,
                   page._missed_note, page._windows_note, page._progress, page._ask):
        assert not on(hidden, page)
    assert s.counts == [AlertCount()] and s.status == ""


def test_without_a_key_prices_say_so_and_a_date_works(shown):
    s = shown(Desk(key=False))
    assert on(s.page._key_note, s.page)
    assert "Price alerts need Massive's free key" in s.page._key_note._text.text()
    s.set("MSFT", "Closes at or below", "400")
    assert "Dates work without it" in s.status and s.desk.alerts.board() == []
    s.set("MSFT", "On a date", "2026-11-20", "decide after the results")
    assert s.rows()[0][COL["Alert"]] == "MSFT on 2026-11-20"


def is_empty_table(page):
    return page._stack.currentWidget() is page._empty


def test_nothing_is_checking_these_shows_until_a_daily_run_is_recorded(shown):
    s = shown()
    s.set("MSFT", "Closes at or below", "400")
    assert on(s.page._nothing_note, s.page)
    assert s.page._nothing_note._text.text() == NOTHING_CHECKS
    s.ran = SimpleNamespace(started_at=datetime(2026, 10, 29, 7, 0))     # Thursday's session
    s.open()
    assert not on(s.page._nothing_note, s.page)
    s.desk.at(date(2026, 11, 4))                            # and none since
    s.open()
    assert on(s.page._nothing_note, s.page)


# ------------------------------------------------------------------ the form
def test_the_form_sets_each_condition(shown):
    s = shown()
    s.desk.massive.set("AAPL", FRIDAY, 200)
    for kind, level in (("Closes at or below", "$400"), ("Closes at or above", "1,000"),
                        ("Trades at or below", "350.5"), ("Trades at or above", "500"),
                        ("Falls in a day by", "3"), ("Rises in a day by", "4.5%"),
                        ("On a date", "2026-11-20")):
        s.set("msft", kind, level, "below here I was wrong", "halve it")
        assert s.page._level.text() == "", s.status          # set, and the form cleared
    assert [v.alert.condition.text for v in s.desk.alerts.board()] == [
        "MSFT close <= 400", "MSFT close >= 1000", "MSFT touch <= 350.5", "MSFT touch >= 500",
        "MSFT day <= -3%", "MSFT day >= 4.5%", "MSFT date 2026-11-20"]
    assert s.status == "7 watching" and len(s.rows()) == 7
    first = s.rows()[0]
    assert first[COL["Last close"]] == "410.00" and first[COL["To the level"]] == "-2.4%"
    assert s.page._table.item(0, COL["Status"]).toolTip() == "First checked on 2026-11-02"
    assert {name for name in KINDS} == set(s.page._kind.select._menu.actions()[i].text()
                                           for i in range(len(KINDS)))


def test_the_form_names_what_it_cant_read_and_keeps_what_you_typed(shown):
    s = shown()
    for args, said in ((("", "Closes at or below", "400"), "Ticker is required"),
                       (("MSFT", "Closes at or below", ""), "Level is required"),
                       (("MSFT", "Closes at or below", "cheap"), "Level: a price, e.g. 400"),
                       (("MSFT", "Falls in a day by", "300"), "above -100%"),
                       (("MSFT", "On a date", "soon"), "Level: a day, YYYY-MM-DD"),
                       (("MSFT", "On a date", "2026-10-01"), "has come already"),
                       (("MSFT", "Closes at or below", "400", ""), "Your reason is required"),
                       (("MSFT", "Closes at or below", "400", "why", "", "Friday"),
                        "The last day is a day"),
                       (("MSTF", "Closes at or below", "400"), "MSTF isn't in Massive's")):
        s.set(*args)
        assert said in s.status, (args, s.status)
        assert s.page._ticker.text() == args[0]
    assert s.desk.alerts.board() == []


def test_met_already_asks_and_each_answer_does_what_it_says(shown):
    s = shown()
    s.set("MSFT", "Closes at or below", "420", "too dear above")
    assert on(s.page._ask, s.page) and "closed at 410.00 on 2026-10-30" in \
        s.page._ask_note._text.text()
    s.page._wait_button.click()
    s.settle()
    assert not on(s.page._ask, s.page) and s.rows()[0][COL["Status"]] == "waits to come back"
    s.set("MSFT", "Closes at or below", "421")
    s.page._record_button.click()
    s.settle()
    assert [r.number for r in s.page._met] == [2] and on(s.page._met_card, s.page)
    s.set("MSFT", "Closes at or below", "422")
    s.page.clear_form()                                     # never mind
    assert not on(s.page._ask, s.page) and len(s.desk.alerts.board()) == 2


def test_changing_a_level_replaces_the_alert_and_set_again_waits(shown):
    s = shown()
    s.set("MSFT", "Closes at or below", "400", "why", "halve it", "2026-12-31")
    s.page._table.selectRow(0)
    assert s.page._change_button.isEnabled()
    s.page.change_selected()
    assert "This changes #1" in s.page._mode_note._text.text()
    assert (s.page._level.text(), s.page._plan.text(), s.page._until.text()) == (
        "400", "halve it", "2026-12-31")
    s.page._level.set_text("380")
    s.page.set_alert()
    s.settle()
    assert [v.alert.replaces for v in s.desk.alerts.board()] == [1]
    assert s.past()[0][3] == "changed to #2" and not on(s.page._mode_note, s.page)
    s.page._table.selectRow(0)
    s.page.end_selected()
    s.settle()
    assert s.past()[0][3] == "you stopped it" and is_empty_table(s.page)
    assert s.page._empty._title.text() == "No alerts on"
    s.desk.massive.closes["MSFT"][FRIDAY] = 375
    s.desk.market.fetch_session(FRIDAY)
    s.page._past_table.selectRow(0)
    s.page.set_selected_again()
    assert "This sets #2 again" in s.page._mode_note._text.text()
    s.page.set_alert()
    s.settle()
    assert s.desk.view(3).alert.progress.waiting            # it's below already


def test_a_change_after_a_split_starts_from_the_level_on_todays_scale(shown):
    desk = Desk()
    desk.massive.set("MSFT", FRIDAY, 410, 408, 101.5)
    desk.alerts.add("MSFT close <= 400", "why")
    desk.massive.listed_splits = [Split("MSFT", D[1], 1, 4)]
    desk.morning_after(D[1]).check()
    s = shown(desk)
    s.page._table.selectRow(0)
    s.page.change_selected()
    assert s.page._level.text() == "100"
    assert "since the split" in s.page._table.item(0, COL["To the level"]).toolTip()


# --------------------------------------------------------------- the met ones
def met_desk():
    desk = Desk()
    desk.alerts.add("MSFT close <= 400", "below here I was wrong", "sell half")
    desk.alerts.add("MSFT close <= 300", "far")
    desk.morning_after(D[3]).check()
    return desk


def test_a_met_one_shows_your_words_and_takes_an_answer(shown):
    s = shown(met_desk())
    (row,) = s.page._met
    text = " | ".join(w.full_text() for w in row.findChildren(type(s.page._header._status)))
    assert "#1  MSFT closes at or below 400" in text
    assert "Closed at 398.00 on 2026-11-05; opened at 398.00, already below 400 · found " \
           "2026-11-06 07:00 New York" in text
    assert "Your reason: below here I was wrong" in text and "Your plan: sell half" in text
    assert s.counts[-1] == AlertCount(1, 0) and s.status == "1 met · 1 watching"
    row.buttons["kept"].click()                             # without a line
    s.settle()
    assert "say why in a line" in s.status and row.line.edit.property("invalid")
    assert s.desk.view().status == "met"
    row.line.edit.setText("the results are Tuesday")
    s.open()                                                # a re-read keeps what's typed
    (row,) = s.page._met
    assert row.line.text() == "the results are Tuesday"
    row.buttons["kept"].click()
    s.settle()
    assert s.page._met == [] and not on(s.page._met_card, s.page)
    assert s.past() == [["2026-11-05", "1", "MSFT closes at or below 400", "closed at 398.00",
                         "Kept it", "the results are Tuesday"]]
    assert s.page._past_table.item(0, 3).toolTip().endswith("already below 400")
    assert s.counts[-1] == AlertCount(0, 0)


def test_a_notification_that_couldnt_be_shown_is_said_beside_the_alert(shown):
    desk = Desk()
    desk.alerts.add("MSFT close <= 400", "why")
    checked = desk.morning_after(D[3]).check()
    off = Windows("DisabledForUser")
    desk.alerts.notify(checked, Notifier(off, windows=True))
    s = shown(desk, windows=off)
    (row,) = s.page._met
    assert any("no notification could be shown" in w.full_text()
               for w in row.findChildren(type(s.page._header._status)))
    assert on(s.page._windows_note, s.page)
    assert "notifications are off in Windows" in s.page._windows_note._text.text()


# ------------------------------------------------------------------ checking
def test_whats_not_checked_comes_first_with_its_reason(shown):
    desk = Desk()
    desk.alerts.add("MSFT close <= 300", "why")
    desk.alerts.add("MSFT date 2026-12-01", "why")
    desk.morning_after(D[1])
    s = shown(desk)
    assert [r[COL["Status"]] for r in s.rows()] == ["not checked", "watching"]
    assert on(s.page._missed_note, s.page) and "Alert #1 MSFT not checked since it was set: 2 " \
        "sessions; nothing has checked it since." == s.page._missed_note._text.text()
    assert s.counts[-1] == AlertCount(0, 1) and s.desk.massive.calls.count(D[0]) == 0


def test_a_halt_is_offered_only_for_a_stock_that_didnt_trade_and_opens_your_browser(shown):
    """D192: the button opens Nasdaq's search; nothing here asks that site."""
    desk = Desk()
    desk.alerts.add("MSFT close <= 300", "why")
    desk.morning_after(D[1])                                  # not checked, for want of a run
    s = shown(desk)
    assert s.rows()[0][COL["Status"]] == "not checked" and not on(s.page._halt_button, s.page)
    del desk.massive.closes["MSFT"][D[1]]
    desk.check()
    s.open()
    assert f"MSFT has no trades on {D[1]}" in s.page._missed_note._text.text()
    button = s.page._halt_button
    assert on(button, s.page) and button.toolTip().endswith("type MSFT there")
    opened = []
    s.page._open_url = opened.append
    asked = list(desk.massive.calls)
    button.click()
    assert opened == ["https://www.nasdaqtrader.com/Trader.aspx?id=TradingHaltSearch"]
    assert desk.massive.calls == asked
    desk.morning_after(D[2]).check()                          # it trades again
    s.open()
    assert not on(button, s.page)


def test_a_new_listings_first_day_isnt_offered_as_a_halt(shown):
    """Not checked for want of a close before, which no halt explains."""
    desk = Desk()
    desk.massive.closes["AAPL"] = {D[0]: 30.0, D[1]: 20.0}
    desk.list_tickers(TickerInfo("AAPL", "Apple", "CS", "XNAS", 320193))
    desk.alerts.add("AAPL day <= -10%", "why")
    desk.morning_after(D[0]).check()
    s = shown(desk)
    assert "AAPL has no close before" in s.page._missed_note._text.text()
    assert not on(s.page._halt_button, s.page)


def test_check_now_runs_a_request_a_task_so_other_work_goes_between(shown):
    desk = Desk()
    desk.alerts.add("MSFT close <= 400", "why")
    s = shown(desk.morning_after(D[4]))
    desk.massive.calls.clear()
    order, said, one = [], [], desk.massive.market_summary
    desk.massive.market_summary = lambda day: (order.append(day), one(day))[1]
    s.page._chain.progress.connect(said.append)
    s.page._chain.landed.connect(                           # another page's job meanwhile
        lambda *_a: s.tasks.submit(lambda: order.append("another page")))
    s.page.check()
    assert not s.page._check_button.isEnabled() and s.page._stop_button.isEnabled()
    s.settle()
    days = [i for i, x in enumerate(order) if x != "another page"]
    assert len(days) == 5 and all(b - a > 1 for a, b in zip(days, days[1:], strict=False))
    assert any("1 of 6" in t for t in said) and any("6 of 6" in t for t in said)
    assert [r.number for r in s.page._met] == [1]
    assert "1 newly met" in s.page._progress._text.text()
    assert s.page._check_button.isEnabled() and not s.page._stop_button.isEnabled()
    assert desk.view().events[0].notified is None and s.windows.shown == []


def test_stopping_keeps_what_came_and_the_next_check_carries_on(shown):
    desk = Desk()
    desk.alerts.add("MSFT close <= 400", "why")
    s = shown(desk.morning_after(D[4]))
    # "Stop" pressed once the first session is in: the next is under way, and lands.
    s.page._chain.landed.connect(lambda step, _r: str(D[0]) in step.label and QTimer.singleShot(
        0, s.page._stop_button.click))
    s.page.check()
    s.settle()
    assert "Stopped" in s.page._progress._text.text()
    assert desk.view().alert.progress.checked == D[1] and desk.view().status == "not checked"
    desk.massive.calls.clear()
    s.page.check()
    s.settle()
    assert desk.massive.calls == [D[2], D[3], D[4]] and desk.view().status == "met"


@pytest.mark.parametrize("error", [MassiveUnreachable("offline"), MassiveError("HTTP 500", 500)])
def test_a_failed_check_says_why_and_never_reads_as_watching(shown, error):
    desk = Desk()
    desk.alerts.add("MSFT close <= 300", "why")
    desk.morning_after(D[0]).massive.fails[D[0]] = error
    s = shown(desk)
    s.page.check()
    s.settle()
    assert str(error) in s.page._progress._text.text()
    assert str(error) in s.page._missed_note._text.text()
    assert s.rows()[0][COL["Status"]] == "not checked"


def test_with_only_dates_check_now_fetches_nothing(shown):
    desk = Desk()
    desk.alerts.add("MSFT date 2026-11-04", "why")
    s = shown(desk.at(date(2026, 11, 4)))
    s.page.check()
    s.settle()
    assert desk.massive.calls == [] and [r.number for r in s.page._met] == [1]


# ----------------------------------------------------------- the notification
def test_the_switch_and_the_test_say_what_windows_said(shown):
    s = shown(met_desk(), windows=Windows("DisabledForUser"))
    assert on(s.page._windows_note, s.page)
    s.page.send_test()
    s.settle()
    assert "The test couldn't be shown: notifications are off in Windows" in \
        s.page._windows_note._text.text()
    s.windows.setting = "Enabled"
    s.page.send_test()
    s.settle()
    assert "Windows took the test" in s.page._windows_note._text.text()
    assert s.windows.shown == [["A test from Quant Hub", "A met alert will look like this."]]
    s.page.switch("Off")
    s.settle()
    assert not s.notifier.wanted and not on(s.page._windows_note, s.page)
    s.windows.setting = "SignedOut"
    s.page.switch("On")
    s.settle()
    assert s.notifier.wanted and "signed out" in s.page._windows_note._text.text()


# ------------------------------------------------------------ in the whole app
def test_the_count_says_what_waits():
    assert [AlertCount(*c).text for c in ((0, 0), (1, 0), (2, 1), (0, 1), (1, 2))] == [
        "", "1 alert met", "2 alerts met, 1 not checked", "1 alert not checked",
        "1 alert met, 2 not checked"]


@pytest.fixture
def app_window(tmp_path):
    db = tmp_path / "market_data.db"
    store = AlertStore(db)
    long_ago = datetime(2026, 1, 5, 21, 0)
    store.add(alert_of("MSFT close <= 400", long_ago))
    store.add(alert_of("AAPL date 2026-01-06", long_ago))
    store.close()
    app, window = create_app(AppConfig(db_path=db, ibkr_enabled=False), argv=["test"])
    window.show()
    yield app, window
    _close(app, window)


def alert_of(text, set_at):
    from quant_hub.data.alerts import Alert
    return Alert(parse(text), set_at, "why")


def test_the_sidebar_and_the_status_bar_count_them_at_launch_and_fetch_nothing(app_window):
    app, window = app_window
    row = window._sidebar._buttons["Alerts"]
    wait_for(app, lambda: "(2)" in row.text())
    assert row.toolTip() == "2 alerts not checked"
    assert window.status._alerts.isVisible()
    assert window.status._alerts._text.text() == "2 alerts not checked"
    assert window._core.market_store.sessions("massive") == []
    page = window.open_code("AL", PAGE_ALIASES["AL"])
    wait_for(app, lambda: len(page.views) == 2)
    page._table.selectRow(1)
    page.end_selected()
    wait_for(app, lambda: "(1)" in row.text())
    page._table.selectRow(0)
    page.end_selected()
    wait_for(app, lambda: row.text() == "  Alerts")
    assert not window.status._alerts.isVisible()


def test_find_offers_it_for_listed_stocks_and_funds_and_opens_the_form(app_window):
    app, window = app_window
    stock = Name("MSFT", "Microsoft Corp", COMPANY, cik=789019, listed=True)
    fund = Name("SPY", "SPDR S&P 500", FUND, listed=True)
    assert pages_for(stock, False)[-1] == "Alerts" and "Alerts" in pages_for(fund, False)
    offers = window._name_pages.offers(stock, "al")
    assert offers[0].page == "Alerts" and offers[0].text == "MSFT: Alerts (AL)"
    offers[0].run()
    page = window._pages["Alerts"]
    assert page._ticker.text() == "MSFT" and page._level.text() == ""


_WIDTHS = """
import json, sys
sys.path.insert(0, TESTS)
from pathlib import Path
from datetime import datetime
from test_alerts_page import alert_of, fits
print("RESULT: " + json.dumps(fits(Path(sys.argv[1]))))
"""


def fits(folder):
    """At 1280 and 1920 px: whether the page fits, and whether the answers'
    buttons and the table's columns are inside it."""
    from dataclasses import replace

    from quant_hub.data.alerts import MET, Event, Progress
    db = folder / "market_data.db"
    store = AlertStore(db)
    set_at = datetime(2026, 1, 5, 21, 0)
    day = date(2026, 1, 6)
    store.add(replace(alert_of("MSFT close <= 400", set_at), state=MET,
                      progress=Progress(day, day), why="a long reason " * 20),
              [Event(day, 400.0, 401.0, 402.0, 396.0, 398.0, found_at=datetime(2026, 1, 7, 7, 0))])
    store.add(alert_of("AAPL touch >= 1234.5", set_at))
    store.close()
    app, window = create_app(AppConfig(db_path=db, ibkr_enabled=False), argv=["test"])
    window.show()
    page = window.show_page("Alerts")
    found = []
    for width in (1280, 1920):
        window.resize(width, 1000)
        wait_for(app, lambda: len(page._met) == 1)
        for _ in range(20):
            app.processEvents()
            time.sleep(0.01)
        (row,) = page._met
        right = max(b.mapTo(page._met_card, b.rect().topRight()).x()
                    for b in row.buttons.values())
        table = page._table
        natural = sum(table.columnWidth(c) for c in range(table.columnCount()))
        found.append([window.width(), page.minimumSizeHint().width() <= page.width(),
                      right <= page._met_card.width(), natural <= table.viewport().width() + 1])
    _close(app, window)
    return found


def test_the_page_fits_1280_and_1920_px_with_windows_fonts(tmp_path):
    script = _WIDTHS.replace("TESTS", repr(str(Path(__file__).parent)))
    assert json.loads(_with_windows_fonts(script, tmp_path)) == [
        [1280, True, True, True], [1920, True, True, True]]


def test_a_company_the_list_dropped_isnt_offered():
    assert "Alerts" not in pages_for(Name("MSFT", "Microsoft Corp", "filer", cik=789019), False)


# ------------------------------------------------- found by the December review
def test_set_again_and_change_start_from_the_level_on_the_day_you_press_them(shown):
    desk = Desk()
    desk.massive.set("MSFT", FRIDAY, 410, 398, 99, 98)
    desk.alerts.add("MSFT close <= 400", "why")
    desk.alerts.add("MSFT close >= 450", "why")
    desk.morning_after(D[0]).check()
    desk.alerts.answer(1, "acted")                                # ended before the split
    desk.massive.listed_splits = [Split("MSFT", D[1], 1, 4)]
    desk.market.splits_step().run()
    s = shown(desk)                                               # the split's own morning
    s.page._past_table.selectRow(0)
    s.page.set_selected_again()
    assert s.page._level.text() == "100"
    s.page._table.selectRow(0)
    s.page.change_selected()
    assert s.page._level.text() == "112.5"


def test_a_changed_form_drops_the_question_about_the_old_level(shown):
    s = shown()
    s.set("MSFT", "Closes at or below", "450")
    assert on(s.page._ask, s.page)
    s.page._level.edit.setFocus()
    s.page._level.edit.selectAll()
    s.page._level.edit.insert("380")
    s.page._level.edit.textEdited.emit("380")                     # as a key press does
    assert not on(s.page._ask, s.page)
    s.page._submit("wait")                                        # nothing left to answer
    s.settle()
    assert s.desk.alerts.board() == []
    s.page.set_alert()
    s.settle()
    assert [v.alert.condition.text for v in s.desk.alerts.board()] == ["MSFT close <= 380"]


def test_an_answer_leaves_a_day_the_page_never_showed(shown):
    desk = Desk()
    desk.massive.set("MSFT", FRIDAY, 410, 390, 400, 370)
    desk.alerts.add("MSFT day <= -3%", "why")
    desk.morning_after(D[0]).check()
    s = shown(desk)
    desk.morning_after(D[2]).check()                              # the daily run, meanwhile
    s.page._met[0].buttons["acted"].click()
    s.settle()
    assert [[e.day for e in v.unanswered] for v in desk.alerts.board()] == [[D[2]]]
    assert len(s.page._met) == 1


def test_a_refused_action_shows_what_changed_and_keeps_its_reason(shown):
    desk = Desk()
    desk.alerts.add("MSFT close <= 400", "why")
    s = shown(desk)
    desk.morning_after(D[3]).check()                              # met, unseen by the page
    s.page._table.selectRow(0)
    s.page.end_selected()
    s.settle()
    assert "answer it first" in s.status and len(s.page._met) == 1


def test_the_form_is_locked_while_an_alert_is_being_set(shown):
    s = shown()
    s.fill("MSFT", "Closes at or below", "400")
    s.page.set_alert()
    assert not s.page._level.isEnabled() and not s.page._ticker.isEnabled()
    s.settle()
    assert s.page._level.isEnabled() and s.page._ticker.isEnabled()
    s.set("MSFT", "Closes at or below", "450")                    # it asks: editable again
    assert s.page._level.isEnabled()


def test_a_failed_read_leaves_the_buttons_on(shown, monkeypatch):
    s = shown()

    def locked(ended=False):
        raise ValueError("database is locked")
    monkeypatch.setattr(s.desk.alerts, "board", locked)
    s.page._work(lambda: None, lambda _r: None, "Working…")
    s.settle()
    assert "database is locked" in s.status and s.page._set_button.isEnabled()
    assert s.page._check_button.isEnabled()


def test_check_now_says_whats_left_and_what_it_noticed(shown):
    desk = Desk()
    desk.massive.set("MSFT", FRIDAY, 410, 102, 103)               # no split is listed
    desk.alerts.add("MSFT close >= 500", "why")
    desk.massive.empty = {D[1]}
    s = shown(desk.at(D[2]))
    s.page.check()
    s.settle()
    said = s.page._progress._text.text()
    assert "nothing newly met, 1 still not checked." in said
    assert "the size of a" in said and "none is listed" in said


def test_an_answer_during_a_check_leaves_the_counts_not_the_job(shown, monkeypatch):
    """Answered while Check now ran, "Keeping your answer" stayed in the
    header until the check ended: minutes, on a long one."""
    desk = Desk()
    desk.massive.set("MSFT", FRIDAY, 410, 390)
    desk.alerts.add("MSFT close <= 395", "why")
    desk.alerts.add("SPY date 2027-03-15", "why")
    desk.morning_after(D[0]).check()
    s = shown(desk)
    assert s.status == "1 met · 1 watching"
    monkeypatch.setattr(type(s.page._chain), "running", property(lambda _chain: True))
    s.page.answer(1, "acted")
    assert s.status != "1 met · 1 watching"                       # the job's own line
    wait_for(s.app, lambda: s.tasks.process_results() or len(s.page._met) == 0)
    assert s.status == "1 watching"


def test_an_old_close_it_was_set_against_is_said(shown):
    desk = Desk()
    desk.market.fetch_session(FRIDAY)
    s = shown(desk.at(D[0], 17))
    s.set("MSFT", "Closes at or below", "400")
    said = s.page._progress._text.text()
    assert "#1 is set. The close of 2026-11-02 isn't out until 8:15 PM New York" in said


def test_the_page_in_view_reads_itself_again_with_the_count(app_window):
    app, window = app_window
    page = window.open_code("AL", PAGE_ALIASES["AL"])
    wait_for(app, lambda: len(page.views) == 2)
    window._core.alerts_store.add(alert_of("SPY date 2027-03-15", datetime(2026, 11, 2, 9)))
    window.count_alerts()                                         # the ten-minute timer
    wait_for(app, lambda: len(page.views) == 3)


def test_a_preferred_from_find_is_refused_not_turned_into_a_stock(shown):
    s = shown()
    s.page.show_ticker("TpC")
    assert s.page._ticker.text() == "TpC"
    s.set("TpC", "Closes at or below", "20")
    assert "TpC is a preferred" in s.status and s.desk.alerts.board() == []


def test_a_reread_with_nothing_new_leaves_the_table_and_your_choice(shown):
    s = shown()
    s.set("MSFT", "Closes at or below", "300")
    s.page._table.selectRow(0)
    cell = s.page._table.item(0, 0)
    s.page.show_again()
    s.settle()
    assert s.page._table.item(0, 0) is cell and s.page._table.selected_row() == 0
