"""Ctrl+K on the assembled window: the order of the rows, the keys, and
every page opening on a name (Godel's SECF, D176, D178).

A made-up store, headless, and no network: any request fails the test.
"""

import os
import time
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")
pytest.importorskip("qtawesome")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QFont, QFontDatabase, QFontMetrics, QGuiApplication  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from quant_hub.app import PAGE_ALIASES, create_app  # noqa: E402
from quant_hub.config import AppConfig  # noqa: E402
from quant_hub.data.calc import Close, Closes  # noqa: E402
from quant_hub.data.market_summary import DayRow, TickerInfo  # noqa: E402
from quant_hub.data.names import (  # noqa: E402
    BARS,
    COMPANY,
    FILER,
    FUND,
    FUND_CLASS,
    SENIOR,
    Name,
    Series,
)
from quant_hub.data.series import FetchedSeries, SeriesMeta  # noqa: E402
from quant_hub.gui.name_pages import (  # noqa: E402
    BAR_PAGES,
    COMPANY_PAGES,
    FUND_PAGES,
    SEC_PAGES,
    pages_for,
)
from quant_hub.storage.bar_store import BarStore, InstrumentKey  # noqa: E402
from quant_hub.storage.fundamentals_store import FundamentalsStore  # noqa: E402
from quant_hub.storage.holdings_store import HoldingsStore  # noqa: E402
from quant_hub.storage.market_store import CusipTicker, MarketStore  # noqa: E402
from quant_hub.storage.schema import prepare_store  # noqa: E402
from quant_hub.storage.series_store import SeriesStore  # noqa: E402

NOON = datetime.combine(date.today(), datetime.min.time()) + timedelta(hours=12)
DAY = date.today() - timedelta(days=1)
MASSIVE = [
    TickerInfo("MSFT", "Microsoft Corp", "CS", "XNAS", 1),
    TickerInfo("AAPL", "Apple Inc.", "CS", "XNAS", 2),
    TickerInfo("SPY", "Example 500 ETF Trust", "ETF", "ARCX", 6),
    TickerInfo("HOLD", "Example Active ETF", "ETF", "ARCX"),
    TickerInfo("SI", "Shoulder Example Inc.", "CS", "XNYS", 11),
    TickerInfo("BAC", "Bank of America Corporation", "CS", "XNYS", 4),
    TickerInfo("BACpK", "Bank of America Corporation Preferred", "PFD", "XNYS", 4),
]
COMPANIES = {"MSFT": (1, "MICROSOFT CORP"), "AAPL": (2, "Apple Inc."), "SPY": (6, "EXAMPLE 500"),
             "SI": (11, "Shoulder Example Inc."), "BAC": (4, "BANK OF AMERICA CORP"),
             "BAC-PK": (4, "BANK OF AMERICA CORP"), "OTCX": (9, "Over The Counter Corp")}


def wait_for(app, condition, timeout_s: float = 10.0) -> None:
    deadline = time.perf_counter() + timeout_s
    while not condition():
        assert time.perf_counter() < deadline, "timed out waiting for the GUI"
        app.processEvents()
        time.sleep(0.005)


def frame(end=DAY, days=300, seed=2):
    dates = pd.bdate_range(end=end, periods=days)
    closes = 50 * np.exp(np.cumsum(np.random.default_rng(seed).normal(0, 0.012, len(dates))))
    return pd.DataFrame({"open": closes, "high": closes * 1.01, "low": closes * 0.99,
                         "close": closes, "volume": np.full(len(dates), 2e6)}, index=dates)


def seed(path, lists=True):
    prepare_store(path)
    bars = BarStore(path)
    for n, symbol in enumerate(("MSFT", "SPY")):
        bars.insert_bars(InstrumentKey(symbol), "ibkr", "1 day", frame(seed=n))
    bars.close()
    if not lists:
        return
    companies, funds = FundamentalsStore(path), HoldingsStore(path)
    market, series = MarketStore(path), SeriesStore(path)
    companies.save_tickers(COMPANIES, NOON)
    companies.save_facts(99, "Departed Holdings Inc", [], NOON)
    funds.save_fund_tickers({"VFXXX": (21, "S1", "C1")}, NOON)
    market.save_tickers("massive", MASSIVE, NOON)
    market.finish_tickers("massive", NOON, NOON)
    market.save_session("massive", DAY, [DayRow("MSFT", 5, 5, 5, 5, 1e6)], NOON)
    market.save_cusips([CusipTicker("000000001", "SPY", "Example", "", NOON)])
    months = [f"{d:%Y-%m-%d}" for d in pd.date_range(end=DAY, periods=36, freq="ME")]
    days = [f"{d:%Y-%m-%d}" for d in pd.bdate_range(end=DAY, periods=300)]
    series.save([
        FetchedSeries(SeriesMeta("shiller", "cape", "Example price ratio", "ratio", "monthly",
                                 "Shiller"), tuple(months), tuple(20.0 + i for i in range(36))),
        FetchedSeries(SeriesMeta("fred", "level", "Example level", "index", "daily", "FRED"),
                      tuple(days), tuple(100.0 + i for i in range(300))),
        FetchedSeries(SeriesMeta("fred", "output", "Example output", "index", "quarterly",
                                 "FRED"), ("2026-01-31",), (1.0,))], NOON, "hash")
    for store in (companies, funds, market, series):
        store.close()


@pytest.fixture
def no_network(monkeypatch):
    def refuse(*_a, **_k):
        raise AssertionError("a test asked the network")
    monkeypatch.setattr("urllib.request.urlopen", refuse)
    monkeypatch.setattr("urllib.request.OpenerDirector.open", refuse)


def opened(path, **config):
    app, window = create_app(AppConfig(db_path=path, ibkr_enabled=False, default_symbol="MSFT",
                                       **config), argv=["test"])
    window.show()
    window.activateWindow()
    wait_for(app, lambda: window._top.search._names is not None)
    return app, window


def closed(app, window):
    from PySide6.QtCore import QCoreApplication, QEvent
    app.aboutToQuit.emit()
    window.close()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


@pytest.fixture
def named(tmp_path, no_network):
    """The window over a store with all five sources."""
    seed(tmp_path / "market_data.db")
    app, window = opened(tmp_path / "market_data.db")
    yield app, window
    closed(app, window)


def texts(window, text):
    return [row.text for row in window._top.search.rows_for(text)]


def type_in(app, window, text):
    """Type as a person does: into the list once it's open."""
    search, popup = window._top.search, window._top.search.popup
    popup.hide()
    search.clear()
    search.setFocus()
    app.processEvents()
    for letter in text:
        QTest.keyClicks(popup if popup.isVisible() else search, letter)
    app.processEvents()
    return search, popup


def press(app, window, *keys):
    search, popup = window._top.search, window._top.search.popup
    for key in keys:
        target = popup if popup.isVisible() else search
        (QTest.keyClicks if isinstance(key, str) else QTest.keyClick)(target, key)
        app.processEvents()


# -- the order of the rows -------------------------------------------------
def test_a_ticker_its_pages_and_the_page_in_front(named):
    app, window = named
    window.show_page("Financials")
    rows = texts(window, "msft")
    assert rows[0] == "MSFT · Microsoft Corp → Financials"
    assert "MSFT: Description (DES)" in rows and "MSFT: Regression on SPY (HRA)" in rows
    assert "Chart MSFT  ·  stored 1 day" in rows or "Chart MSFT" in rows
    assert "MSFT: Chart (G)" not in rows                 # one row for the one page
    window.show_page("Simulator")                       # takes no name: Description
    assert texts(window, "msft")[0] == "MSFT · Microsoft Corp → Description"
    window.show_page("Dashboard")                       # charts one with bars, and only one
    assert texts(window, "msft")[0].endswith("→ Dashboard")
    assert texts(window, "aapl")[0] == "AAPL · Apple Inc. → Description"


def test_a_page_and_a_ticker_with_the_same_letters(named):
    _app, window = named
    window.show_page("Simulator")
    assert texts(window, "si")[:2] == ["SI: go to Short interest",
                                       "SI · Shoulder Example Inc. → Description"]
    hold = texts(window, "hold")
    assert hold[0] == "HOLD · Example Active ETF → Description"
    # A page by its first word, then a command by a later one ("holdings").
    assert hold[1:4] == ["Go to Holders", "Fetch fund holdings…", "HOLD: Description (DES)"]
    assert texts(window, "holders")[0] == "Go to Holders"
    assert texts(window, "holders")[-1] == "Guide: Holders"


def test_a_page_shows_once_by_its_own_name(named):
    _app, window = named
    rows = texts(window, "fin")
    assert rows[0] == "Go to Financials" and "FA: go to Financials" not in rows
    assert "FA: go to Financials" == texts(window, "fa")[0]
    assert "Go to Financials" not in texts(window, "fa")
    assert not [r for r in texts(window, "go") if r.startswith("Go to")]
    assert texts(window, "go to fin")[0] == "Go to Financials"
    assert len([r for r in texts(window, "go to") if r.startswith("Go to")]) == 30
    for text in ("e", "s", "fetch", "msft", "chart", "guide", "example"):
        rows = texts(window, text)
        assert len(rows) == len(set(rows)) <= 30, text


def test_names_leave_room_for_the_last_group(named):
    # "corporation" matches names; a crowd of them can't push out the guide.
    _app, window = named
    from quant_hub.data.names import build
    from quant_hub.services.names import StoredNames
    crowd = build([TickerInfo(f"T{i:03}", f"News Example {i}", "CS") for i in range(90)])
    window._top.search.set_names(StoredNames(crowd, "Massive 2026-12-20"))
    rows = texts(window, "news")
    assert rows[0] == "Go to News" and rows[-1] == "Guide: News" and len(rows) == 30


def test_a_ticker_then_a_code_or_part_of_a_page(named):
    _app, window = named
    window.show_page("Simulator")
    assert texts(window, "msft fa")[0] == "MSFT: Financials (FA)"
    assert texts(window, "msft beta") == ["MSFT: Regression on SPY (HRA)"]
    assert texts(window, "msft hold")[0] == "MSFT: Holders (HDS)"
    assert texts(window, "msft e")[:3] == ["MSFT: Earnings matrix (EM)", "MSFT: Earnings (ER)",
                                           "MSFT: Events (EVT)"]
    spaced = texts(window, "msft ")
    assert spaced[:2] == ["MSFT · Microsoft Corp → Description", "MSFT: Description (DES)"]
    assert texts(window, "si ")[0].startswith("SI · Shoulder")      # the space: its pages first
    assert texts(window, "short interest")[0] == "Go to Short interest"
    assert texts(window, "msft zz") == ["MSFT has no page for “zz”"]
    assert "BAC · Bank of America Corporation → Description" in texts(window, "bank of am")


def test_a_name_without_bars_says_where_to_sync_them(named):
    _app, window = named
    rows = texts(window, "aapl")
    assert "No daily bars for AAPL: sync them on Regression" in rows
    assert not any(r.startswith("AAPL: Prices") for r in rows)
    assert texts(window, "aapl hp") == ["No daily bars for AAPL: sync them on Regression"]
    assert not any("No daily bars" in r for r in texts(window, "msft"))
    window._top.search.rows_for("aapl hp")[0].run()
    assert window._active == "Regression"


def test_a_long_name_is_shortened_and_the_page_stays(named):
    _app, window = named
    from quant_hub.gui.command_search import Row
    metrics = window._top.search.popup.fontMetrics()
    name = "Example Very Long Fund Name " * 8
    row = Row(f"SPY · {name} → Description", None, "SPY ", name)
    short = row.fitted(metrics, 400)
    assert short.startswith("SPY · Example") and short.endswith("… → Description")
    assert metrics.horizontalAdvance(short) <= 400
    assert Row("SPY · Fund → News", None, "", "Fund").fitted(metrics, 400) == "SPY · Fund → News"


# -- which pages each kind gets --------------------------------------------
def test_the_pages_of_each_kind():
    def pages(kind, spy=True, **more):
        return pages_for(Name("X", "Example", kind, **more), spy)
    alone = tuple(p for p in BAR_PAGES if p not in ("Regression", "Ratio"))
    assert pages(COMPANY) == COMPANY_PAGES and len(COMPANY_PAGES) == 13
    assert pages(COMPANY, bars="X") == COMPANY_PAGES + BAR_PAGES
    assert pages(COMPANY, spy=False, bars="X") == COMPANY_PAGES + alone
    assert pages(FILER) == pages(SENIOR) == SEC_PAGES and len(SEC_PAGES) == 8
    assert pages(FUND) == FUND_PAGES
    assert pages(FUND, filer=True) == FUND_PAGES + ("Filings",)
    assert pages(FUND, mapped=True) == FUND_PAGES + ("Holders",)
    assert pages(FUND_CLASS) == () and pages(BARS, bars="X") == BAR_PAGES
    assert pages_for(Name("SPY", "Example", BARS, bars="SPY"), True) == alone
    assert pages_for(Series("a", "A", "S · a"), True) == ("Regression",)
    assert pages_for(Series("a", "A", "S · a", price=True), True) == ("Regression", "Ratio",
                                                                      "Overlay")
    assert pages_for(Series("a", "A", "S · a", price=True), False) == ("Overlay",)
    assert pages_for(Series("a", "A", "S · a", regular=False), True) == ("Data",)


def test_every_page_offered_opens_on_its_name_without_the_network(named):
    # None of these pages has been opened before: each must wait for its list.
    app, window = named
    shown = {
        **{page: lambda p, t: p._identifier.text() == t for page in
           ("Description", "Financials", "Earnings matrix", "Earnings", "Filings",
            "Filing compare", "Insiders", "Holders")},
        "Events": lambda p, t: p._identifiers.text() == t,
        "News": lambda p, t: p._tickers.text() == t,
        "Dividends": lambda p, t: p._ticker.text() == t,
        "Short interest": lambda p, t: p._ticker.text() == t,
        "Alerts": lambda p, t: p._ticker.text() == t,
        "Chart": lambda p, t: p.bars is not None and p.bars.symbol == t,
        "Prices": lambda p, t: p.table is not None and p.table.symbol == t,
        "Return histogram": lambda p, t: p._run is not None and p._run.summary.symbol == t,
        "Regression": lambda p, t: (p._target.current(), p._regressors[0].current()) == (t, "SPY"),
        "Ratio": lambda p, t: (p._buy.current(), p._sell.current()) == (t, "SPY"),
        "Overlay": lambda p, t: [q.current() for q in p._pickers][:2] == [t, "—"],
        "Dashboard": lambda p, t: p._symbol_box.current() == t,
    }
    search = window._top.search
    (msft,) = search._names.index.exact("MSFT")
    offers = window._name_pages.offers(msft)
    assert [o.page for o in offers] == [*COMPANY_PAGES, *BAR_PAGES] and set(shown) == {
        o.page for o in offers}
    for offer in offers:
        offer.run()
        assert window._active == offer.page
        page, now = window._pages[offer.page], shown[offer.page]
        wait_for(app, lambda page=page, now=now: now(page, "MSFT"))


def test_the_other_kinds_open_as_their_pages_take_them(named, monkeypatch):
    app, window = named
    window.show_page("Simulator")
    rows = window._top.search.rows_for
    assert texts(window, "bacpk")[0] == ("BAC-PK · Bank of America Corporation Preferred → "
                                         "Description")
    rows("bac-pk ins")[0].run()                       # the SEC's spelling: its map has it
    assert window._pages["Insiders"]._identifier.text() == "BAC-PK"
    # A company the lists dropped opens by its CIK.
    window.show_page("Simulator")
    assert texts(window, "departed") == [
        "CIK99 · Departed Holdings Inc · not in today's lists → Description"]
    rows("cik99 filings")[0].run()
    assert window._pages["Filings"]._identifier.text() == "99"
    # A mutual fund's class runs the holdings fetch for it.
    asked = []
    monkeypatch.setattr(window._name_pages, "_fetch_holdings", asked.append)
    assert texts(window, "vfxxx")[0] == "VFXXX · mutual fund → Fetch fund holdings…"
    rows("vfxxx")[0].run()
    assert asked == ["VFXXX"]
    # Outside series: a level on each page, by its picker key; an irregular one on Data.
    window.show_page("Simulator")
    assert texts(window, "example lev")[0] == "FRED · level · Example level → Regression on SPY"
    for page, key in (("regression", lambda p: p._target.current()),
                      ("ratio", lambda p: p._buy.current()),
                      ("overlay", lambda p: p._pickers[0].current())):
        rows(f"level {page}")[0].run()
        wait_for(app, lambda page=page, key=key: key(window._pages[page.capitalize()])
                 == "FRED · level")
    rows("output")[0].run()
    assert window._active == "Data"


def test_bars_synced_after_a_page_listed_its_series_open_too(named):
    app, window = named
    for page in BAR_PAGES:
        window.show_page(page)
    wait_for(app, lambda: all(window._pages[p]._listed for p in
                              ("Chart", "Prices", "Return histogram", "Regression", "Ratio",
                               "Overlay")))
    window._core.store.insert_bars(InstrumentKey("AAPL"), "ibkr", "1 day", frame(seed=9))
    window._top.search.focused.emit()                  # as Ctrl+K does
    wait_for(app, lambda: window._top.search._names.index.has_bars("AAPL"))
    for text, now in (("aapl hp", lambda: window._pages["Prices"].table.symbol),
                      ("aapl hrh", lambda: window._pages["Return histogram"]._run.summary.symbol),
                      ("aapl hra", lambda: window._pages["Regression"]._target.current()),
                      ("aapl gr", lambda: window._pages["Ratio"]._buy.current()),
                      ("aapl hms", lambda: window._pages["Overlay"]._pickers[0].current()),
                      ("aapl g", lambda: window._pages["Chart"].bars.symbol),
                      ("aapl dash", lambda: window._pages["Dashboard"]._symbol_box.current())):
        window._top.search.rows_for(text)[0].run()
        wait_for(app, lambda now=now: now() == "AAPL")


# -- the keys --------------------------------------------------------------
@pytest.fixture
def ran(named, monkeypatch):
    """The window with every command counted instead of run."""
    app, window = named
    runs = []
    window.show_page("Simulator")
    search = window._top.search
    wait_for(app, lambda: any(c.startswith("Chart MSFT") for c in search._commands))
    search.set_commands({name: (lambda n=name: runs.append(n)) for name in search._commands})
    monkeypatch.setattr(window._name_pages, "_open",
                        lambda item, page: runs.append((item.label, page)))
    return app, window, runs


def test_every_code_with_enter_opens_its_own_page(ran):
    # Today's faults: SI opened Regression, DES Desk, N Return histogram, …
    app, window, runs = ran
    assert len(PAGE_ALIASES) == 31
    for code, page in PAGE_ALIASES.items():
        runs.clear()
        type_in(app, window, code.lower())
        press(app, window, Qt.Key_Return)
        assert runs == [f"{code}: go to {page}"]


def test_one_press_is_one_run_highlighted_or_not(ran):
    app, window, runs = ran
    type_in(app, window, "export")
    press(app, window, Qt.Key_Down, Qt.Key_Return)      # a highlighted row ran twice
    assert runs == ["Export everything…"]
    type_in(app, window, "export")
    press(app, window, Qt.Key_Enter)
    assert runs == ["Export everything…"] * 2
    search, popup = type_in(app, window, "export")
    QTest.mouseClick(popup.viewport(), Qt.LeftButton,
                     pos=popup.visualRect(popup.model().index(0, 0)).center())
    app.processEvents()
    assert runs == ["Export everything…"] * 3
    app.processEvents()
    assert search.text() == "" and not popup.isVisible()


def test_the_case_typed_changes_nothing(ran):
    # Handed over to QLineEdit, Qt made the first row starting with "S" current.
    app, window, runs = ran
    for text in ("s", "S", "Example", "MSFT", "Guide", "zzzz", "ZZZZ"):
        _search, popup = type_in(app, window, text)
        assert not popup.currentIndex().isValid(), text
        if window._top.search._model.rows[0].run is None or text.lower() == "zzzz":
            continue
        press(app, window, Qt.Key_Down)
        assert popup.currentIndex().row() == 0, text
    runs.clear()
    type_in(app, window, "S")
    press(app, window, Qt.Key_Return)
    assert runs == ["Go to Screener"]


def test_down_shows_the_ticker_and_up_brings_back_the_text(ran):
    app, window, runs = ran
    search, popup = type_in(app, window, "micro")
    assert popup.isVisible() and popup.width() == 560 and search.width() == 360
    # Every row in view, whole: none is cut off, so nothing scrolls.
    assert 0 < popup.model().rowCount() < 14 and popup.verticalScrollBar().maximum() == 0
    press(app, window, Qt.Key_Down)
    assert search.text() == "MSFT "
    press(app, window, Qt.Key_Up)
    assert search.text() == "micro"
    press(app, window, Qt.Key_Down, Qt.Key_Return)
    assert runs == [("MSFT", "Description")]


def test_typing_on_from_a_highlight_asks_for_its_pages(ran):
    app, window, runs = ran
    type_in(app, window, "micro")
    press(app, window, Qt.Key_Down, "fin", Qt.Key_Return)
    assert runs == [("MSFT", "Financials")]


def test_tab_lists_the_pages_of_the_highlighted_or_first_name(ran):
    app, window, runs = ran
    search, popup = type_in(app, window, "micro")
    press(app, window, Qt.Key_Tab)
    assert search.text() == "MSFT " and popup.isVisible() and search.hasFocus()
    assert popup.model().index(1, 0).data() == "MSFT: Description (DES)"
    press(app, window, "hds", Qt.Key_Return)
    assert runs == [("MSFT", "Holders")]
    type_in(app, window, "si")                          # the first row is a page, the next SI
    press(app, window, Qt.Key_Tab)
    assert search.text() == "SI "
    type_in(app, window, "bank")
    press(app, window, Qt.Key_Down, Qt.Key_Down, Qt.Key_Tab)
    assert search.text() == "BAC-PK "


def test_ticker_and_code_then_enter(ran):
    app, window, runs = ran
    type_in(app, window, "msft fa")
    press(app, window, Qt.Key_Return)
    assert runs == [("MSFT", "Financials")]


def test_esc_closes_the_list_and_enter_goes_by_the_text(ran):
    app, window, runs = ran
    _search, popup = type_in(app, window, "micro")
    press(app, window, Qt.Key_Down, Qt.Key_Escape)
    assert not popup.isVisible() and runs == []
    press(app, window, Qt.Key_Return)                   # the box says "MSFT "
    assert runs == [("MSFT", "Description")]
    type_in(app, window, "msft zz")                     # a row that only says something
    press(app, window, Qt.Key_Return)
    assert len(runs) == 1


# -- a sum (CALC, D193) ----------------------------------------------------
def last_close(window, ticker):
    return window._top.search._names.closes(ticker)


def test_a_sum_is_the_only_thing_its_text_finds(named, monkeypatch):
    # The box's today is this file's, though a run can cross midnight: a day
    # later the close is "1 session ago".
    monkeypatch.setattr("quant_hub.gui.command_search.date",
                        SimpleNamespace(today=lambda: NOON.date()))
    _app, window = named
    close = last_close(window, "MSFT")
    assert (close.price, close.day) == (5.0, DAY)            # the session's, as traded
    first, *said = texts(window, "=msft-10%")
    assert first == "4.50 = 5.00 − 10% of 5.00"
    assert said == [f"MSFT closed at 5.00 on {DAY}", "Enter copies 4.5"]
    assert texts(window, " = 1.2%*sqrt(252)") == [
        "0.1905, or 19.05% = 1.2% × sqrt(252)", "Enter copies 0.190494094397"]
    assert " ".join(texts(window, "=zzzz*2")) == (          # over two rows when it's long
        "No recent close is stored for ZZZZ: fetch the latest on Movers, or type its price")
    assert texts(window, "=2+") == ["The sum isn't finished"]
    assert texts(window, "=7") == ["7", "Enter copies 7"]
    both = texts(window, "=rate(8, -300, 1000, 1200)")
    assert both[0].startswith("−0.1412, or −14.12% = ") and both[1].startswith("0.1232, or 12.32%")
    assert " ".join(both[2:]) == ("Two rates fit these payments, so there are two answers "
                                  "Enter copies -0.141241191929, or the row you highlight")
    assert [r.run is None for r in window._top.search.rows_for("=1+1")] == [False, True]


def test_a_close_stored_since_is_used_the_next_time_the_box_opens(named):
    """The daily run and other pages store closes while the window is open."""
    app, window = named
    assert texts(window, "=MSFT*2")[0] == "10.00 = 5.00 × 2"
    window._core.market_store.save_session(
        "massive", DAY, [DayRow("MSFT", 6, 6, 6, 6, 1e6)], NOON + timedelta(minutes=5))
    window._top.search.clearFocus()
    type_in(app, window, "=MSFT*2")
    wait_for(app, lambda: window._top.search._model.shown[0] == "12.00 = 6.00 × 2")


def test_before_the_names_arrive_a_ticker_in_a_sum_says_to_wait(named):
    _app, window = named
    window._top.search._names = None
    assert texts(window, "=MSFT*2") == ["The stored closes are still being read"]
    assert texts(window, "=2*2")[0] == "4 = 2 × 2"


def test_enter_copies_the_answer_and_a_message_copies_nothing(named, caplog):
    app, window = named
    clipboard = QGuiApplication.clipboard()
    clipboard.setText("before")
    search, popup = type_in(app, window, "=msft-10%")
    assert search.text() == "=msft-10%" and popup.model().index(0, 0).data().startswith("4.50 = ")
    with caplog.at_level("INFO"):
        press(app, window, Qt.Key_Return)
    assert clipboard.text() == "4.5" and "Copied 4.5" in caplog.text
    assert search.text() == "" and not popup.isVisible()
    type_in(app, window, "=msft-")
    press(app, window, Qt.Key_Return)
    assert clipboard.text() == "4.5" and search.text() == "=msft-"       # still there to finish
    # The second of two answers, highlighted: the box keeps the sum.
    type_in(app, window, "=rate(8,-300,1000,1200)")
    press(app, window, Qt.Key_Down, Qt.Key_Down)
    assert search.text() == "=rate(8,-300,1000,1200)"
    press(app, window, Qt.Key_Return)
    assert clipboard.text() == "0.123230618442"
    clipboard.clear()


def test_calc_types_the_equals_sign_and_lists_the_functions(named):
    app, window = named
    assert texts(window, "calc")[0] == texts(window, "CALC")[0] == "CALC: a sum, such as =MSFT-10%"
    assert not any("CALC" in row for text in ("c", "ca", "cal", "calcu", "sum")
                   for row in texts(window, text))
    search, popup = type_in(app, window, "calc")
    press(app, window, Qt.Key_Return)
    wait_for(app, lambda: search.text() == "=" and popup.isVisible())
    assert search.hasFocus()
    rows = [popup.model().index(i, 0).data() for i in range(popup.model().rowCount())]
    assert rows[0] == "Type a sum, such as MSFT-10% or 1.2%*sqrt(252)"
    assert rows[1] == "pmt(rate, periods, pv, [fv], [type]): the payment a period"
    press(app, window, "2*3", Qt.Key_Return)
    assert QGuiApplication.clipboard().text() == "6"
    # And by the mouse, which closes the list after it runs the row.
    search, popup = type_in(app, window, "calc")
    QTest.mouseClick(popup.viewport(), Qt.LeftButton,
                     pos=popup.visualRect(popup.model().index(0, 0)).center())
    wait_for(app, lambda: search.text() == "=" and popup.isVisible())
    QGuiApplication.clipboard().clear()


def test_a_company_with_the_ticker_calc_is_still_found(named):
    _app, window = named
    from quant_hub.data.names import build
    from quant_hub.services.names import StoredNames
    index = build([TickerInfo("CALC", "Example Medica Inc", "CS")])
    window._top.search.set_names(StoredNames(index, "Massive 2026-12-20"))
    rows = texts(window, "calc")
    assert rows[0].startswith("CALC: a sum") and rows[1].startswith("CALC · Example Medica Inc")
    assert texts(window, "calc ")[0].startswith("CALC · Example Medica Inc")


def test_no_search_without_an_equals_sign_reaches_the_calculator(named, monkeypatch):
    _app, window = named
    searches = [*PAGE_ALIASES, *window._factories, "e", "s", "msft", "msft ", "msft fa", "spy*2",
                "10%", "5+5", "brk.b", "bank of", "a=b", "chart", "fetch", "guide", "cape", "zzzz",
                "go to", "-", "(", "", " "]
    before = {text: texts(window, text) for text in searches}

    def fail(*_a):
        raise AssertionError("a search worked out a sum")
    monkeypatch.setattr("quant_hub.gui.command_search.calculate", fail)
    names = window._top.search._names
    window._top.search._names = replace(names, closes=None)
    assert {text: texts(window, text) for text in searches} == before
    window._top.search._names = names


def test_a_long_sum_keeps_its_answer_and_every_message_fits(named, request):
    """Measured in the app's own font, as below."""
    _app, window = named
    search = window._top.search
    font_file = Path(os.environ.get("WINDIR", "")) / "Fonts" / "segoeui.ttf"
    if not font_file.is_file():
        pytest.skip("needs Windows' Segoe UI")
    loaded = QFontDatabase.addApplicationFont(str(font_file))
    request.addfinalizer(lambda: QFontDatabase.removeApplicationFont(loaded))
    font = QFont(search.popup.font())
    font.setFamilies(QFontDatabase.applicationFontFamilies(loaded))
    search.popup.setFont(font)
    long = "=msft" + "+msft*2" * 20
    (answer, *_) = search.rows_for(long)
    search._show([answer])
    (shown,) = search._model.shown
    assert shown.startswith("205.00 = 5.00 + 5.00 × 2") and shown.endswith("…")
    assert search._model.index(0, 0).data(Qt.ToolTipRole) == answer.text
    room = search.popup.viewport().width()
    for text in ("=", "=foo(1)", "=pmt(1%,360,200,000)", "=rate(12,-1,-1)", "=1;2", "=zzzz",
                 "=5%*2-5%"):
        for row in search.rows_for(text):
            width = search.popup.fontMetrics().horizontalAdvance(row.text)
            assert 0 < width < room, row.text


def test_the_box_opens_and_searches_as_fast_with_every_tickers_close(named):
    """The closes come with the names from the worker. On the GUI thread,
    taking them and searching reads none of them, so 13,000 cost nothing."""
    _app, window = named
    search = window._top.search
    many = Closes(Close(f"T{i}", 1.0 + i, DAY) for i in range(13_000))
    names = search._names

    def best(closes):
        fresh, times = replace(names, closes=closes), []
        for _ in range(15):
            start = time.perf_counter()
            search.set_names(fresh)
            for text in ("m", "msft", "bank", "fin"):
                search.rows_for(text)
            times.append(time.perf_counter() - start)
        return min(times)
    few = best(Closes())
    assert best(many) < 1.5 * few + 0.002
    start = time.perf_counter()
    assert search.rows_for("=t12999*2")[0].text.startswith("26,000.00 = ")
    assert time.perf_counter() - start < 0.05


# -- the lists, and what's said without them -------------------------------
def test_nothing_matching_says_so_and_fetches_the_lists(tmp_path, no_network, monkeypatch):
    seed(tmp_path / "market_data.db")
    app, window = opened(tmp_path / "market_data.db", sec_identity="Test Person test@example.com")
    try:
        day = f"{NOON:%Y-%m-%d}"
        (row,) = window._top.search.rows_for("zzzz")
        assert row.text == (f"“zzzz” isn't in the stored lists (SEC {day}): "
                            "Fetch the ticker lists")
        store = window._core.fundamentals_store

        def fetch():
            store.save_tickers({**COMPANIES, "ZZZZ": (50, "Newly Listed Corp")},
                               NOON + timedelta(minutes=1))
            return "the SEC's ticker lists"
        monkeypatch.setattr(window._core.names, "fetch_lists", fetch)
        row.run()
        wait_for(app, lambda: texts(window, "zzzz")[0].startswith("ZZZZ · Newly Listed Corp"))
        assert "Fetch the ticker lists" in texts(window, "fetch")
    finally:
        closed(app, window)


def test_without_an_identity_the_row_says_to_set_it(named):
    _app, window = named
    (row,) = window._top.search.rows_for("zzzz")
    assert row.text.endswith(": set [sec] identity in settings.toml")


def test_the_row_for_no_match_fits_the_list(named):
    """Its end is what to do, so none of it may be cut. Measured in the
    app's own font: offscreen, Qt has none and draws wide boxes."""
    _app, window = named
    search = window._top.search
    (row,) = search.rows_for("a mistyped name")
    search._show([row])
    assert search._model.shown == [row.text]
    font_file = Path(os.environ.get("WINDIR", "")) / "Fonts" / "segoeui.ttf"
    if not font_file.is_file():
        pytest.skip("needs Windows' Segoe UI")
    loaded = QFontDatabase.addApplicationFont(str(font_file))
    try:
        font = QFont(search.popup.font())
        font.setFamilies(QFontDatabase.applicationFontFamilies(loaded))
        width = QFontMetrics(font).horizontalAdvance(row.text)
    finally:
        QFontDatabase.removeApplicationFont(loaded)
    assert 300 < width < search.popup.viewport().width()


def test_with_no_list_stored_the_pages_and_bars_are_still_found(tmp_path, no_network):
    seed(tmp_path / "market_data.db", lists=False)
    app, window = opened(tmp_path / "market_data.db")
    try:
        window.show_page("Simulator")
        rows = texts(window, "msft")
        assert rows[0] == "MSFT → Chart"                # and nothing about today's lists
        assert rows[-1].startswith("No ticker list is stored yet: ")
        assert texts(window, "fa")[0] == "FA: go to Financials"
    finally:
        closed(app, window)


def test_before_the_names_arrive_the_box_finds_pages_and_commands(named):
    _app, window = named
    search = window._top.search
    search._names = None
    assert texts(window, "fa")[0] == "FA: go to Financials"
    assert texts(window, "zzzz") == []
    wait_for(_app, lambda: any(c.startswith("Chart MSFT") for c in search._commands))
    assert texts(window, "msft") == ["Chart MSFT  ·  stored 1 day"]


def test_a_changed_list_fills_an_open_list_again(named):
    app, window = named
    from quant_hub.services.names import StoredNames
    search, popup = type_in(app, window, "zzzz")
    assert "isn't in the stored lists" in popup.model().index(0, 0).data()
    from quant_hub.data.names import build
    fresh = StoredNames(build([TickerInfo("ZZZZ", "Newly Listed Corp", "CS")]), "Massive")
    search.set_names(fresh)
    assert popup.model().index(0, 0).data().startswith("ZZZZ · Newly Listed Corp")
    press(app, window, Qt.Key_Down)
    before = popup.model().rowCount()
    search.set_names(StoredNames(build(), ""))           # a highlight isn't pulled away
    assert popup.model().rowCount() == before


def test_getting_the_focus_checks_the_lists_once(named, monkeypatch):
    app, window = named
    calls = []
    real = window._core.names.refresh
    monkeypatch.setattr(window._core.names, "refresh", lambda: calls.append(1) or real())
    window._top.search.focused.emit()
    window._top.search.focused.emit()                    # one is under way
    wait_for(app, lambda: not window._naming)
    assert calls == [1]
