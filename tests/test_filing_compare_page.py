"""The Filing compare page (FC, D196) on the made-up filer: the list and the
two texts, the sections and the counts, a fetch, what's missing, and the
ways in from Filings and Ctrl+K."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from filing_fixtures import RISK, SEASON, TICKER, FakeSec, annual, documents, fetch
from quant_hub.app import create_app
from quant_hub.config import AppConfig
from quant_hub.data.filing_compare import ADDED, REWORDED
from quant_hub.gui.pages.filing_compare import (
    ALL_SECTIONS,
    AS_FILED,
    READING,
    SIDE_BY_SIDE,
    FilingComparePage,
)
from quant_hub.storage.schema import prepare_store
from quant_hub.storage.state_store import ViewStateStore
from quant_hub.tasks import TaskRunner
from test_filing_compare_service import REPORT, service
from test_gui_smoke import _close, wait_for

NEWEST = "0001-26-000009"


@pytest.fixture
def page_on(tmp_path):
    """A page on a store of its own. ``page_on(sec, stored)`` fetches first
    when ``stored``; ``page.asked`` is what the SEC was asked since."""
    app = QApplication.instance() or QApplication(["test"])
    tasks, made = TaskRunner(), []
    pump = QTimer()                          # what the window does for its pages
    pump.timeout.connect(tasks.process_results)
    pump.start(2)

    def build(sec=None, stored=True, identity="Test Person test@example.com"):
        db = tmp_path / "market_data.db"
        prepare_store(db)
        sec = sec or FakeSec()
        if stored:
            fetch(service(tmp_path, sec))
            sec.asked.clear()
        page = FilingComparePage(service(tmp_path, sec, identity), tasks, ViewStateStore(db))
        page.resize(1500, 1000)
        made.append(page)
        page.asked = sec.asked
        return app, page
    yield build
    pump.stop()
    for page in made:
        page.deleteLater()
    tasks.shutdown()


def look_up(app, page, accession=""):
    before = page.found
    page.compare_report(TICKER, accession)
    wait_for(app, lambda: page.found is not None and page.found is not before)


def status(page) -> str:
    return page._header._status.full_text()


def table(widget) -> list[list[str]]:
    return [[widget.item(r, c).text() for c in range(widget.columnCount())]
            for r in range(widget.rowCount())]


def test_the_list_and_the_change_itself(page_on):
    app, page = page_on()
    look_up(app, page, REPORT)
    assert status(page).startswith("MADE UP TOOLS INC: 10-K to 2025-12-31 against 10-K to "
                                   "2024-12-31 · ")
    (row,) = table(page._table)
    assert row[:3] == ["Added", "Risk factors", "+17"]
    assert row[3].startswith("A new law would tax imported steel")
    # The first change opens by itself: one text, since nothing was there before.
    assert page.reading.text(0).startswith("A new law would tax imported steel")
    assert page.reading.text(1) == "" and "underline" in page.reading.html(0)
    assert page._amended._text.text() == ("Amended by a 10-K/A filed 2026-04-20. Amendments "
                                          "aren't compared.")
    assert page.asked == []                                    # showing asks the SEC nothing


def test_a_reworded_paragraph_shows_both_texts(page_on):
    before, old, after = RISK[1], RISK[3], RISK[4]
    texts = documents()
    texts[REPORT] = annual(risk=[*RISK[:3], old.replace("Steel is", "Foreign steel is"), *RISK[4:]])
    app, page = page_on(FakeSec(texts=texts))
    look_up(app, page, REPORT)
    (passage,) = page.rows
    assert passage.kind == REWORDED
    assert page.reading.text(0).startswith("Foreign steel is")
    assert page.reading.text(1).split() == old.split()
    # Around it, in its own report: the paragraphs before and after.
    assert before not in page.reading.text(0)
    page._context.click()
    around = page.reading.text(0)
    assert around.index(before) < around.index("Foreign steel") < around.index(after)
    assert before not in page.reading.text(1)
    page._context.click()
    assert before not in page.reading.text(0)


def test_the_two_texts_sit_side_by_side_where_theres_room(page_on):
    app, page = page_on()
    pane = page.reading
    pane.setParent(None)
    pane.show()
    for width, beside in ((SIDE_BY_SIDE, True), (SIDE_BY_SIDE - 1, False)):
        pane.resize(width, 400)
        app.processEvents()
        assert pane.side_by_side is beside
    pane.close()


def test_a_section_narrows_the_list(page_on):
    app, page = page_on()
    look_up(app, page, NEWEST)
    total = len(page.rows)
    rows = table(page._sections)
    assert rows[0] == [ALL_SECTIONS, str(total)]
    names = [row[0] for row in rows]
    page._sections.selectRow(names.index("Risk factors"))
    assert page.rows == [] and page._stack.currentWidget() is page._empty
    assert page._empty._title.text() == "No paragraph changed in Risk factors"
    assert page.reading.text(0) == "" and page._reading_title.full_text() == READING
    page._sections.selectRow(names.index("Management's discussion"))
    assert len(page.rows) == total and page._stack.currentWidget() is page._table
    assert " in Management's discussion" in page._changes_card.subtitle.full_text()
    page._sections.selectRow(0)
    assert len(page.rows) == total
    page.set_order(AS_FILED)
    assert [p.at for p in page.rows] == sorted(p.at for p in page.rows)
    assert page._changes_card.subtitle.full_text().endswith("in the report's order")


def test_a_section_not_found_comes_first_and_says_so(page_on):
    texts = documents()
    texts[REPORT] = texts[REPORT].replace("<b>Item 3. Legal Proceedings</b>", "<b>Lawsuits</b>"
                                          ).replace('<a href="#legal">Item 3.</a>', "Item 3.")
    app, page = page_on(FakeSec(texts=texts))
    look_up(app, page, REPORT)
    first = table(page._sections)[1]
    assert first[0] == "Legal proceedings" and first[1].startswith("not found")
    assert not page._says.isVisibleTo(page)
    page._sections.selectRow(1)
    assert page._says.isVisibleTo(page) and page._says._text.text()


def test_the_counts_open_their_sentences(page_on):
    app, page = page_on()
    look_up(app, page, REPORT)
    counts = dict(table(page._counts))
    assert counts["Figures that moved, outside the accounts"] == "1"
    assert counts["Only figures or dates changed"] == "1"
    page._counts.selectRow(0)
    text = page.reading.text(0)
    assert "18%" in text and "Was: " in text and "12%" in text
    assert page._table.selected_row() == -1
    page._table.selectRow(0)                          # back to the list
    assert page._counts.selected_row() == -1 and "imported steel" in page.reading.text(0)
    look_up(app, page, NEWEST)
    page._counts.selectRow(1 + [r[0] for r in table(page._counts)][1:].index(
        "In another earlier report"))
    assert SEASON in page.reading.text(0) and "in the 10-Q to 2025-09-27" in page.reading.text(0)


def test_open_goes_to_the_report_at_the_section(page_on):
    app, page = page_on()
    opened = []
    page._open_url = opened.append
    page.open_report()
    assert opened == [] and status(page) == "Show a company first."
    look_up(app, page, REPORT)
    page.open_report()
    assert opened[0].startswith("https://www.sec.gov/Archives/edgar/data/1234567/000126000004/")
    assert opened[0].endswith("#risk")
    page._counts.selectRow(0)                         # no paragraph picked: the report's top
    page.open_report()
    assert "#" not in opened[1]


def test_a_dropped_paragraph_opens_the_older_report(page_on):
    texts = documents()
    texts[REPORT] = annual(risk=[*RISK[:1], *RISK[2:]])
    app, page = page_on(FakeSec(texts=texts))
    opened = []
    page._open_url = opened.append
    look_up(app, page, REPORT)
    (passage,) = page.rows
    assert passage.in_old and page._table.item(0, 0).text() == "Dropped"
    assert "line-through" in page.reading.html(0) and page.reading.text(1) == ""
    page.open_report()
    assert "/000125000002/" in opened[0] and opened[0].endswith("#risk")


def test_a_fetch_gets_whats_missing_and_shows_it(page_on):
    app, page = page_on(stored=False)
    page._identifier.set_text(TICKER)
    page.show()
    wait_for(app, lambda: page._empty._title.text() == "Nothing to compare yet")
    assert page.asked == [] and "Fetch from SEC" in status(page)
    page.fetch()
    assert page.fetching and not page._fetch_button.isEnabled()
    assert page._stop_button.isVisibleTo(page)
    wait_for(app, lambda: page.found is not None)
    assert page.asked[0] == "index" and len(page.asked) == 6
    assert page.found.new.accession == NEWEST and not page._stop_button.isVisibleTo(page)
    page.asked.clear()
    page.fetch()
    wait_for(app, lambda: not page.fetching)
    assert page.asked == ["index"]                             # what's stored isn't asked again


def test_a_report_isnt_fetched_without_an_identity(page_on):
    app, page = page_on(stored=False, identity="")
    assert page._identity_note.isVisibleTo(page)
    page._identifier.set_text(TICKER)
    page.fetch()
    wait_for(app, lambda: not page.fetching and "SEC identity" in status(page))
    assert page.asked == []


def test_a_10q_says_which_reports_it_did_without(page_on):
    texts = documents()
    texts["0001-25-000003"] = "<html></html>"                  # nothing to read in it
    app, page = page_on(FakeSec(texts=texts), stored=False)
    page._identifier.set_text(TICKER)
    page.fetch()
    # The one that couldn't be read is named, and the others are compared.
    wait_for(app, lambda: page.found is not None)
    said = page._note._text.text()
    assert page._note.isVisibleTo(page) and "10-Q to 2025-09-27 couldn't be read" in said
    assert "The 10-Q to 2025-09-27 isn't stored, so more may show as new than is." in said
    page.show()                                                # a plain Show forgets the fetch
    wait_for(app, lambda: "couldn't be read" not in page._note._text.text())


def test_the_list_of_reports_and_a_later_lookup(page_on):
    app, page = page_on()
    look_up(app, page)
    assert page._report.current() == "10-Q to 2026-09-26, filed 2026-10-30"
    page._report.select.set_current("10-K to 2025-12-31, filed 2026-02-20")
    wait_for(app, lambda: page.found.new.accession == REPORT)
    assert page.rows[0].kind == ADDED
    # Another company forgets the report picked, and its failure clears the page.
    page._identifier.set_text("NOPE")
    page.show()
    wait_for(app, lambda: page.found is None)
    assert "isn't in the stored SEC ticker map" in status(page)
    assert page._table.rowCount() == 0 and page._sections.rowCount() == 0
    assert page._report.current() == "The newest"
    page._identifier.set_text("")
    page.show()
    assert "Ticker or CIK" in status(page)


def test_the_page_keeps_its_company_order_and_context(page_on):
    app, page = page_on()
    look_up(app, page, REPORT)
    page.set_order(AS_FILED)
    page._context.setChecked(True)
    page.on_hide()
    _app, again = page_on(stored=False)
    assert again._identifier.text() == TICKER and again._context.isChecked()
    assert again._order == AS_FILED
    again.on_show()
    wait_for(app, lambda: again.found is not None)


@pytest.fixture
def filer_app(tmp_path):
    """The app on a store holding the made-up filer's reports."""
    db = tmp_path / "market_data.db"
    prepare_store(db)
    fetch(service(tmp_path, FakeSec()))
    app, window = create_app(AppConfig(db_path=db, ibkr_enabled=False,
                                       extensions_enabled=False), argv=["test"])
    window.show()
    yield app, window
    _close(app, window)


def test_filings_compares_the_report_selected(filer_app):
    app, window = filer_app
    filings = window.show_page("Filings")
    filings.show_ticker(TICKER)
    wait_for(app, lambda: filings.result is not None)
    filings.compare_selected()
    assert status(filings) == "Select a 10-K or a 10-Q first."
    forms = [f.form for f in filings.shown]
    filings._table.selectRow(forms.index("4"))
    filings.compare_selected()
    assert "not a 4" in status(filings) and window._active == "Filings"
    filings._table.selectRow([f.accession for f in filings.shown].index(REPORT))
    filings._compare_button.click()
    assert window._active == "Filing compare"
    page = window._pages["Filing compare"]
    wait_for(app, lambda: page.found is not None)
    assert page.found.new.accession == REPORT


def test_ctrl_k_opens_it(filer_app):
    app, window = filer_app
    window._top.search._commands["FC: go to Filing compare"]()
    assert window._active == "Filing compare"
    page = window._pages["Filing compare"]
    assert page._empty._title.text() == "No company yet"
    page.show_ticker(TICKER)
    wait_for(app, lambda: page.found is not None)
    assert page.found.new.accession == NEWEST
