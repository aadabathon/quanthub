"""The Screener page (EQSb, D181), offscreen, on test_screen's made-up store:
the filters and the count line, sorting, saved screens, the export, each empty
message, the width, and a filter's speed."""
import csv
import dataclasses
import json
import os
import time
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")
pytest.importorskip("qtawesome")

from PySide6.QtCore import QEvent  # noqa: E402

from quant_hub.app import create_app  # noqa: E402
from quant_hub.config import AppConfig  # noqa: E402
from quant_hub.data import screen as S  # noqa: E402
from quant_hub.data.market_summary import DayRow, FrameFact, MarketCap, TickerInfo  # noqa: E402
from quant_hub.gui.pages.screener import (  # noqa: E402
    COLUMNS,
    NAME_MIN,
    SHOWN,
    amount,
    amount_text,
)
from quant_hub.services.not_stored import NotStoredError  # noqa: E402
from quant_hub.services.screener import ScreenerView  # noqa: E402
from quant_hub.storage.market_store import MarketStore  # noqa: E402
from quant_hub.storage.schema import prepare_store  # noqa: E402
from test_gui_smoke import _close, _settle, _with_windows_fonts, wait_for  # noqa: E402
from test_screen import FakeSec, run_all, service  # noqa: E402

COL = {name: i for i, (name, _side, _key) in enumerate(COLUMNS)}


@pytest.fixture
def app_with(tmp_path):
    """The app on a store: empty, or with ``fill(store)`` run on it first."""
    opened = []

    def build(fill=None):
        db = tmp_path / "market_data.db"
        prepare_store(db)
        if fill is not None:
            store = MarketStore(db)
            fill(store)
            store.close()
        app, window = create_app(AppConfig(db_path=db), argv=["test"])
        window.show()
        opened.append((app, window))
        page = window.show_page("Screener")
        wait_for(app, lambda: page.view is not None or "press" in page._header._status.full_text())
        return app, window, page
    yield build
    for app, window in opened:
        _close(app, window)


def stocks(store, fundamentals=True):
    """MSFT at $1B and AAPL at $2B (test_screen's), a session, and the frames."""
    at = datetime(2026, 11, 27, 21, 0)
    store.save_session("massive", date(2026, 11, 27), [DayRow(t, c, c, c, c, 1e6) for t, c in
                                                       (("MSFT", 100.0), ("AAPL", 200.0))], at)
    store.save_tickers("massive", [TickerInfo("MSFT", "Microsoft", "CS", "XNAS", 1),
                                   TickerInfo("AAPL", "Apple", "CS", "XNAS", 2)], at)
    if not fundamentals:
        return
    fake = FakeSec()
    run_all(service(store, fake).fundamentals_steps())
    store.save_frame("dei", "EntityCommonStockSharesOutstanding", "shares", "CY2026Q4I", [
        FrameFact(c, date(2026, 10, 20), 1e7) for c in (1, 2)], at)
    # each figure in the billions, so the ratios are ordinary ones
    store.save_industries("2026q3", [S.FilerIndustry(1, "7372", "MICROSOFT CORP"),
                                     S.FilerIndustry(2, "3571", "APPLE INC")], at)


def tickers(page):
    return [page._table.item(r, 0).text() for r in range(page._table.rowCount())]


def type_in(page, key, low="", high=""):
    for field, text in zip(page._fields[key], (low, high), strict=True):
        field.edit.setText(text)
        field.edit.textEdited.emit(text)


def test_the_filters_apply_as_typed_and_the_line_counts_whats_missing(app_with):
    app, window, page = app_with(stocks)
    assert page._header._status.full_text().startswith("The session of 2026-11-27 · figures "
                                                       "fetched 2026-11-27")
    assert tickers(page) == ["AAPL", "MSFT"]                  # by market cap, over $300M
    assert page._fields["cap"][0].text() == "300M"
    assert page._count.text() == "2 of 2 stocks match."
    assert page._table.item(0, COL["Market cap"]).text() == "$2.00B"
    assert page._table.item(0, COL["Sector"]).text() == "Industrial machinery and computers"
    assert page._table.item(0, COL["P/CF"]).text() == "—"
    tip = page._table.item(0, COL["P/S"]).toolTip()
    assert "+ 100, 2025-01-01 to 2025-12-31" in tip and "− 10, 2025-01-01 to 2025-03-31" in tip
    assert tip.endswith("Tag: Revenues")
    type_in(page, "cap", "1.5B")
    assert tickers(page) == ["AAPL"] and page._count.text() == "1 of 2 stocks match."
    type_in(page, "cap", "1.5x")                              # invalid: marked, and the last stays
    assert page._fields["cap"][0].edit.property("invalid") and tickers(page) == ["AAPL"]
    assert page._count.text().startswith("Market cap: write an amount like 300M or 2B")
    type_in(page, "cap", "3B", "2B")
    assert "Market cap's min is above its max" in page._count.text()
    type_in(page, "cap", "1B")
    assert not page._fields["cap"][0].edit.property("invalid") and len(tickers(page)) == 2
    for text in ("nan", "inf", "x"):
        type_in(page, "pe", text)
        assert "P/E " in page._count.text() and page._fields["pe"][0].edit.property("invalid")
    type_in(page, "pe")
    # a value that isn't there fails the filter, and is counted with its fix
    type_in(page, "pcf", high="15")
    assert page._stack.currentWidget() is page._empty
    assert page._empty._title.text() == "No company passes the filters"
    assert page._empty._body.text() == (
        "P/CF needs each company's cash flows: press Fetch cash flows (2 requests, about 1 "
        "minute). 2 were left out because a value you filter on is missing: 2 need Fetch cash "
        "flows (P/CF).")
    page.clear()
    assert page.filters == S.Filters() and len(tickers(page)) == 2


def test_a_box_that_cant_be_read_says_so_until_its_put_right(app_with):
    """Choosing a sector replaced "the table still shows the last filters" with
    a count, while the box read 5o and 10 was applied."""
    app, window, page = app_with(stocks)
    type_in(page, "pe", high="5o")
    said = page._count.text()
    assert said.endswith("The table still shows the last filters.")
    page.set_sectors((), (page.view.screen.rows[0].group,))
    assert page._count.text() == said
    page._on_view(page._token, page.view)
    assert page._count.text() == said
    type_in(page, "pe", high="50")
    assert "The table still shows" not in page._count.text()


def test_growth_is_typed_in_percent_and_sectors_are_any_of_those_chosen(app_with):
    app, window, page = app_with(stocks)
    type_in(page, "growth", "-5", "12.5")
    assert page.filters.ranges["growth"] == pytest.approx((-0.05, 0.125))
    page.clear()
    page.set_sectors({"Services"}, ())
    assert tickers(page) == ["MSFT"] and page._sector_button.text() == "Services"
    menus = [a.menu() for a in page._sector_menu.actions() if a.menu()]
    assert [m.title() for m in menus] == ["Manufacturing", "Services"]
    next(a for a in menus[0].actions() if a.text().startswith("Industrial")).setChecked(True)
    assert tickers(page) == ["AAPL", "MSFT"] and page._sector_button.text() == "2 sectors"
    page.set_sectors((), ())
    assert page._sector_button.text() == "Every sector"
    app.sendPostedEvents(None, QEvent.DeferredDelete)  # the menus replaced are gone, not kept
    assert len(page._sector_menu.findChildren(type(page._sector_menu))) == 2


def test_a_heading_sorts_and_a_double_click_opens_description(app_with):
    app, window, page = app_with(stocks)
    header = page._table.horizontalHeaderItem
    assert header(COL["Market cap"]).text() == "Market cap ↓"
    page.sort_by(COL["Market cap"])
    assert tickers(page) == ["MSFT", "AAPL"] and header(COL["Market cap"]).text() == "Market cap ↑"
    page.sort_by(COL["Name"])
    assert tickers(page) == ["AAPL", "MSFT"] and header(COL["Name"]).text() == "Name ↑"
    page.sort_by(COL["Notes"])                                # not a sort: nothing changes
    assert header(COL["Name"]).text() == "Name ↑"
    page.open_description(1)
    assert window._active == "Description"
    assert window.show_page("Description")._identifier.text() == "MSFT"


def test_screens_are_saved_loaded_and_remembered(app_with):
    app, window, page = app_with(stocks)
    type_in(page, "cap", "1.5B")
    type_in(page, "pe", high="40")
    page.save_screen(" Large ")
    assert page._screens.current() == "Large"
    page.clear()
    assert page._screens.current() == "—"                     # no longer that screen's filters
    page._screens.select.set_current("Large")
    page.load_screen("Large")
    assert page.filters == S.Filters({"cap": (1.5e9, None), "pe": (None, 40.0)})
    assert [f.text() for f in page._fields["cap"]] == ["1.5B", ""]
    page.save_screen("")
    assert "A saved screen needs a name" in page._header._status.full_text()
    window.show_page("Dashboard")                             # leaving keeps the last filters
    state = window._core.state_store
    assert S.Filters.from_saved(state.load("screener")["filters"]) == page.filters
    page.delete_screen()
    assert state.load("screener.screens") == {}
    state.save("screener.screens", {"Bad": {"ranges": {"ev": [1, 2]}}})
    page.load_screen("Bad")
    assert "Couldn't load Bad: not a saved screen" in page._header._status.full_text()


def test_the_export_has_every_match_and_the_json_its_provenance(app_with, tmp_path):
    app, window, page = app_with(stocks)
    page.export(tmp_path / "s.csv")
    wait_for(app, lambda: "Exported 2 companies to s.csv" in page._header._status.full_text())
    with (tmp_path / "s.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert [r["ticker"] for r in rows] == ["AAPL", "MSFT"]
    assert float(rows[0]["market_cap"]) == 2e9 and rows[0]["pcf"] == ""      # not a zero
    page.export(tmp_path / "s.json")
    wait_for(app, lambda: "s.json" in page._header._status.full_text())
    doc = json.loads((tmp_path / "s.json").read_text(encoding="utf-8"))
    assert doc["session"] == "2026-11-27" and doc["filters"]["ranges"] == {"cap": [3e8, None]}
    values = doc["companies"][0]["values"]
    assert values["pcf"]["value"] is None and values["pcf"]["reason"] == S.NEEDS_FETCH
    (revenue,) = values["ps"]["figures"]
    assert revenue["value"] == 106.0 and revenue["tag"] == "Revenues"
    assert [p["sign"] for p in revenue["pieces"]].count(-1) == 3


@pytest.mark.parametrize("fill, title, body", [
    (None, "No session stored", "Press Fetch latest on Movers."),
    (lambda s: stocks(s, fundamentals=False), "No fundamentals stored",
     "Press Fetch fundamentals.")])
def test_an_empty_page_names_its_fix(app_with, fill, title, body):
    app, window, page = app_with(fill)
    assert (page._empty._title.text(), page._empty._body.text()) == (title, body)
    assert page._identity_note.isVisibleTo(page)
    assert "[sec] identity" in page._identity_note._text.text()
    page.fetch_fundamentals()
    wait_for(app, lambda: not page.running)
    assert "Couldn't start: The SEC's data needs [sec] identity" in page._progress._text.text()


def made_up(n):
    """A screen of ``n`` companies, every value given."""
    rng = np.random.default_rng(3)
    draws = {k: np.exp(rng.normal(2, 1, n)) * (1e9 if k == "cap" else 1) for k in S.MEASURES}
    return S.Screen(S.ScreenRow(
        f"T{i:05}", f"Company {i}", i, 10.0, {k: S.Value(float(v[i])) for k, v in draws.items()},
        None, MarketCap(float(draws["cap"][i])), "7372", "Transportation and utilities",
        "Electric, gas and sanitary services", False, ("check P/E, P/B",)) for i in range(n))


def test_a_filter_over_ten_thousand_rows_is_fast_and_500_are_listed(app_with):
    app, window, page = app_with()
    screen = made_up(10_000)
    filters = S.Filters({k: (0.0, 1e13) for k in ("cap", "pe", "ps", "pb", "growth")})
    took = []
    for _ in range(5):
        start = time.perf_counter()
        screen.select(filters)
        took.append(time.perf_counter() - start)
    assert min(took) < 0.05                                   # 0.7 ms here: a generous bound
    page._on_view(page._token, ScreenerView(date(2026, 11, 27), screen, None, None, 0))
    assert page._table.rowCount() == SHOWN and len(page.matches) > SHOWN
    assert "The first 500 are listed; the export has them all." in page._count.text()
    window.resize(1280, 800)
    _settle(app)
    assert page._table.columnWidth(1) >= NAME_MIN     # and test_gui_smoke measures the page


_WIDTHS = """
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, TESTS)
from quant_hub.app import create_app
from quant_hub.config import AppConfig
from quant_hub.services.screener import ScreenerView
from quant_hub.storage.schema import prepare_store
from test_gui_smoke import _settle, wait_for
from test_screener_page import made_up

db = Path(sys.argv[1]) / "market_data.db"
prepare_store(db)
app, window = create_app(AppConfig(db_path=db), argv=["test"])
window.show()
page = window.show_page("Screener")
wait_for(app, lambda: "press" in page._header._status.full_text())
view = ScreenerView(date(2026, 11, 27), made_up(600), None, None, 0)
found = []
for width in (1280, 1920):
    window.resize(width, 900)
    _settle(app)
    page._on_view(page._token, view)
    _settle(app)
    table = page._table
    shown = [c for c in range(table.columnCount()) if not table.isColumnHidden(c)]
    found.append([window.width(), len(shown), table.horizontalScrollBar().maximum(),
                  sum(table.columnWidth(c) for c in shown) <= table.viewport().width()])
print("RESULT: " + json.dumps(found))
"""


def test_the_table_fits_1280_and_1920_px_with_windows_fonts(tmp_path):
    # Sector, Last and Figures to are hidden in the narrow one.
    script = _WIDTHS.replace("TESTS", repr(str(Path(__file__).parent)))
    assert json.loads(_with_windows_fonts(script, tmp_path)) == [
        [1280, 9, 0, True], [1920, 12, 0, True]]


def test_a_missing_sector_says_what_would_fill_it(app_with):
    app, window, page = app_with()
    row = dataclasses.replace(made_up(1).rows[0], sic="", division="", group="")
    for fetched, words in ((None, "press Fetch fundamentals"),
                           (datetime(2026, 11, 27), "no industry code for this company yet")):
        page._on_view(page._token, ScreenerView(date(2026, 11, 27), S.Screen([row]), None,
                                                fetched, 0))
        assert page._table.item(0, COL["Sector"]).text() == "—"
        assert page._table.item(0, COL["Sector"]).toolTip().endswith(words)


def test_a_read_that_lands_late_or_after_a_newer_one_is_dropped(app_with):
    app, window, page = app_with(stocks)
    kept = page.view
    page._on_view(page._token - 1, ScreenerView(date(2020, 1, 2), made_up(3), None, None, 0))
    page._on_failed(page._token - 1, NotStoredError("x", "y"))
    assert page.view is kept and tickers(page) == ["AAPL", "MSFT"]


def test_the_line_names_the_commonest_reasons_and_counts_the_rest():
    missing = {("cap", S.NO_CAP): 9, ("pcf", S.NEEDS_FETCH): 5, ("pe", S.NOT_TAGGED): 1,
               ("pe", S.NEW_FILER): 1, ("pcf", S.BANK): 1}
    chosen = S.Selection(np.array([], dtype=int), missing)
    head = "17 were left out because a value you filter on is missing: 9 have no market cap, "
    assert chosen.left_out(2) == head + "5 need Fetch cash flows (P/CF), 3 for other reasons."
    assert "1 isn't tagged (P/E)" in chosen.left_out() and "other" not in chosen.left_out(4)
    assert S.Selection(np.array([], dtype=int), {}).left_out(3) == ""


def test_amounts_read_back_as_written():
    for text, value in (("300M", 3e8), ("$2.5b", 2.5e9), ("1,500", 1500.0), (".5T", 5e11)):
        assert amount(text) == value and amount(amount_text(value)) == value
    for bad in ("", "x", "3MM", "-5M", "nan"):
        with pytest.raises(ValueError, match="write an amount"):
            amount(bad)


def test_eqs_opens_it_and_ctrl_k_has_both_fetches(app_with):
    app, window, page = app_with()
    window.show_page("Dashboard")
    commands = window._top.search._commands
    commands["EQS: go to Screener"]()
    assert window._active == "Screener"
    assert {"Fetch fundamentals", "Fetch cash flows"} <= set(commands)
