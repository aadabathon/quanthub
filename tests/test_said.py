"""What you've said about a stock (NOTE, D192): which alerts and decisions are
about it, how each stands, and Description's card."""

import os
from dataclasses import replace
from datetime import date, datetime, timedelta

import pytest

from quant_hub.data.desk import Decision, parse_claim
from quant_hub.services.said import ALERTS, DESK, about
from quant_hub.storage.bar_store import StorageError
from quant_hub.storage.desk_store import DeskStoreError, SnapshotSummary
from test_alerts_service import FRIDAY, D, Desk
from test_description import service, store_company

SNAPSHOT = SnapshotSummary(7, datetime(2026, 12, 2, 18), date(2026, 12, 2), "a" * 64, 5)
TODAY = date(2026, 12, 24)
RANGE = "q -9%,-3%,1%,5%,12%"


def decision(day, trades=(), *claims, author="me", why="cloud growth is underpriced"):
    return (Decision(datetime(2026, 12, day, 10), "a" * 64, author, tuple(trades), why,
                     tuple(parse_claim(c) for c in claims)), SNAPSHOT)


# ------------------------------------------------------------ what's about it
def test_its_alerts_and_decisions_newest_first_and_no_other_stocks():
    desk = Desk()
    desk.alerts.add("MSFT close <= 400", "below here I was wrong", "sell half")
    desk.alerts.add("AAPL date 2027-01-28", "the results")
    desk.alerts.add("date 2027-01-05", "about no stock")
    said = about("msft", desk.alerts.board(ended=True), [
        decision(9, (), f"MSFT.return@21 {RANGE}", author="llm", why="nothing changed"),
        decision(2, [("MSFT", 5.0), ("AAPL", -2.0)], f"AAPL.return@21 {RANGE}"),
        decision(1, [("AAPL", 1.0)], f"AAPL.return@21 {RANGE}")], TODAY)
    assert [(s.at.date(), s.source, s.what, s.words) for s in said] == [
        (date(2026, 12, 9), DESK, "Decision by llm: no trade in it", "nothing changed"),
        (date(2026, 12, 2), DESK, "Decision by me: MSFT +5", "cloud growth is underpriced"),
        (FRIDAY, ALERTS, "Alert #1: MSFT closes at or below 400", "below here I was wrong")]
    assert "Your plan: sell half" in said[-1].more
    assert said[1].now == "no claim on it"


def test_a_decision_on_the_whole_book_isnt_about_one_stock():
    rows = [decision(2, (), f"book.return@21 {RANGE}", "SPY.return@21 " + RANGE)]
    assert about("MSFT", [], rows, TODAY) == ()
    assert about("book", [], [decision(2, [("MSFT", 5.0)])], TODAY) == ()


def test_an_options_trade_is_about_its_stock():
    (said,) = about("MSFT", [], [decision(2, [("MSFT270115P400", 1.0)])], TODAY)
    assert said.what == "Decision by me: MSFT270115P400 +1"


@pytest.mark.parametrize("asked", ["BF.B", "BF-B", "BF/B", "bfb"])
def test_a_share_class_is_one_stock_however_its_spelled(asked):
    desk = Desk()
    desk.alerts.add("BF-B date 2027-01-28", "why")
    said = about(asked, desk.alerts.board(), [decision(2, [("BFB", 3.0)])], TODAY)
    assert [s.source for s in said] == [DESK, ALERTS]
    assert about("BF.A", desk.alerts.board(), [decision(2, [("BFB", 3.0)])], TODAY) == ()


@pytest.mark.parametrize("asked", ["ABC.WS", "ABC-WT", "abcwt"])
def test_a_warrant_is_one_stock_in_either_spelling(asked):
    """As Ctrl+K finds it: Massive writes .WS and the SEC -WT."""
    rows = [decision(3, [("ABC.WS", 1.0)]), decision(2, [("ABC-WT", 2.0)])]
    assert len(about(asked, [], rows, TODAY)) == 2
    assert about("ABC", [], rows, TODAY) == ()


def test_nothing_said_and_no_ticker_are_nothing():
    assert about("MSFT", [], [], TODAY) == about(" ", [], [decision(2, [("MSFT", 1.0)])],
                                                 TODAY) == ()


# -------------------------------------------------------------- how it stands
def stands(desk, number=1):
    return next(s.now for s in about("MSFT", desk.alerts.board(ended=True), [], TODAY)
                if s.what.startswith(f"Alert #{number}:"))


def test_an_alert_says_how_it_stands_and_then_your_answer():
    desk = Desk()
    desk.alerts.add("MSFT close <= 400", "why")
    assert stands(desk) == "watching"
    desk.morning_after(D[1])
    assert stands(desk) == "not checked"
    desk.morning_after(D[3]).check()
    assert stands(desk) == "met, waits for your answer"
    desk.alerts.answer(1, "kept", "the results are Tuesday")
    assert stands(desk) == f"met {D[3]}; you kept it: the results are Tuesday"


def test_a_days_move_that_goes_on_keeps_your_last_answer():
    desk = Desk()
    desk.massive.set("MSFT", FRIDAY, 410, 390, 391)
    desk.alerts.add("MSFT day <= -3%", "why")
    desk.morning_after(D[0]).check()
    desk.alerts.answer(1, "acted")
    assert stands(desk) == f"watching; {D[0]}, you acted"


def test_one_never_met_says_how_it_ended():
    desk = Desk()
    old = desk.alerts.add("MSFT close <= 300", "why")
    desk.alerts.add("MSFT close <= 310", "why", replaces=old.id)
    desk.alerts.end(2)
    desk.alerts.add("MSFT close <= 320", "why", until=D[0])
    desk.morning_after(D[1]).check()
    assert [stands(desk, n) for n in (1, 2, 3)] == ["changed to #2", "you stopped it",
                                                    "its last day passed"]


def test_one_whose_last_day_passed_unchecked_says_so_on_hover():
    """In Alerts' words: short in the row, whole on hover."""
    desk = Desk()
    desk.alerts.add("MSFT close <= 300", "why", until=D[1])
    del desk.massive.closes["MSFT"][D[1]]
    desk.massive.set("AAPL", FRIDAY, 200, 200, 200)
    desk.morning_after(D[1]).check()
    (said,) = about("MSFT", desk.alerts.board(ended=True), [], TODAY)
    assert said.now == "its last day passed"
    assert f"Not every session was checked: MSFT has no trades on {D[1]}" in said.more


@pytest.mark.parametrize("claims, today, now", [
    # 21 NYSE sessions after 2 December 2026, Christmas and New Year's Day off.
    (["MSFT.return@21 " + RANGE], TODAY, "1 claim, resolves 2027-01-04"),
    (["MSFT.return@21 " + RANGE], date(2027, 1, 4), "1 claim, resolves 2027-01-04"),
    (["MSFT.return@21 " + RANGE], date(2027, 1, 5), "1 claim, was due 2027-01-04"),
    (["MSFT.return@21 " + RANGE, "MSFT.fall@5 >= 10% p 5%", "book.return@5 " + RANGE], TODAY,
     "2 claims, next on 2027-01-04"),
    (["MSFT.return@21 " + RANGE, "MSFT.fall@5 >= 10% p 5%"], date(2027, 2, 1),
     "2 claims, all due by 2027-01-04"),
])
def test_a_decision_says_when_its_claims_on_the_stock_resolve(claims, today, now):
    (said,) = about("MSFT", [], [decision(2, (), *claims)], today)
    assert said.now == now


def test_the_hover_has_each_claim_and_a_missing_snapshot_is_no_error():
    kept, _snapshot = decision(2, (), "MSFT.fall@63 >= 10% p 30%", "MSFT.return@21 " + RANGE)
    (said,) = about("MSFT", [], [(kept, SNAPSHOT)], TODAY)
    assert said.more.split("\n") == [
        "Recorded 2026-12-02 10:00 on snapshot #7, as of 2026-12-02",
        "MSFT.fall@63 >= 0.1: a 30% chance, resolves 2027-03-05",
        "MSFT.return@21: -9.0%, -3.0%, +1.0%, +5.0%, +12.0%, resolves 2027-01-04"]
    (said,) = about("MSFT", [], [(kept, None)], TODAY)
    assert said.now == "2 claims"


# ---------------------------------------------------------------- the service
def with_said(db, said):
    built, _regression = service(db)
    built._said = said
    return built


def test_the_description_carries_it_and_a_failure_costs_only_the_card(tmp_path):
    db = tmp_path / "store.db"
    store_company(db)
    asked = []

    def said(ticker):
        asked.append(ticker)
        return about(ticker, [], [decision(2, [("DEMO", 5.0)])], TODAY)
    d = with_said(db, said).load("demo")
    assert asked == ["DEMO"] and [s.what for s in d.said.value] == ["Decision by me: DEMO +5"]
    # A CIK is asked for by the ticker the SEC gives it.
    assert with_said(db, said).load("1234").said.value and asked[-1] == "DEMO"
    for error in (StorageError("could not read the alerts"), DeskStoreError("could not read")):
        def broken(_ticker, error=error):
            raise error
        d = with_said(db, broken).load("DEMO")
        assert d.said.value is None and d.said.note == str(error)
        assert d.statements.value is not None and d.closes is not None


# ------------------------------------------------------------------- the card
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def shown(tmp_path):
    """The app on a scratch store with MSFT stored, an alert on it and one
    on AAPL, and a decision to buy it."""
    pytest.importorskip("PySide6")
    from quant_hub.app import create_app
    from quant_hub.config import AppConfig
    from quant_hub.storage.alerts_store import AlertStore
    from quant_hub.storage.desk_store import DeskStore
    from quant_hub.storage.schema import prepare_store
    from test_alerts_page import alert_of
    from test_decisions import snapshot
    from test_gui_smoke import _close, wait_for
    db = tmp_path / "market_data.db"
    prepare_store(db)
    store_company(db, "MSFT", 789019)
    alerts, desk = AlertStore(db), DeskStore(db)
    now = datetime.now().replace(microsecond=0)
    alerts.add(replace(alert_of("MSFT date 2099-01-05", now), why="a long reason " * 30))
    alerts.add(alert_of("AAPL date 2099-01-05", now))
    taken = snapshot()
    desk.save_snapshot(taken)
    desk.save_decision(Decision(now - timedelta(days=3), taken.sha256, "me", (("MSFT", 5.0),),
                                "underpriced", (parse_claim("MSFT.return@21 " + RANGE),)))
    alerts.close()
    desk.close()
    app, window = create_app(AppConfig(db_path=db, ibkr_enabled=False), argv=["test"])
    window.show()

    def show(ticker):
        page = window.show_page("Description")
        before = page.data
        page.show_ticker(ticker)
        wait_for(app, lambda: page.data is not before and page.data.identifier == ticker,
                 timeout_s=20)
        return page
    yield window, show, db
    _close(app, window)


def test_the_card_shows_them_and_a_row_opens_its_page(shown):
    window, show, _db = shown
    page = show("MSFT")
    table = page._said
    assert table.isVisibleTo(page) and table.rowCount() == 2
    first = [table.item(0, c).text() for c in range(4)]
    assert first[1] == "Alert #1: MSFT on 2099-01-05" and first[3] == "watching"
    assert table.item(1, 1).text() == "Decision by me: MSFT +5"
    # The hover has all of the words, wrapped.
    hover = table.item(0, 2).toolTip()
    assert " ".join(hover.split()).count("a long reason") == 30
    assert max(map(len, hover.split("\n"))) <= 100
    table.row_activated.emit(0)
    assert window._active == "Alerts"
    show("MSFT")
    page._said.row_activated.emit(1)
    assert window._active == "Desk"


def test_a_name_with_nothing_said_shows_one_line_and_the_card_changes_nothing(shown):
    from quant_hub.gui.pages.description import NOTHING_SAID
    from quant_hub.storage.alerts_store import AlertStore
    from quant_hub.storage.desk_store import DeskStore
    window, show, db = shown

    def kept():
        alerts, desk = AlertStore(db), DeskStore(db)
        try:
            return alerts.alerts(True), alerts.events(), desk.decisions()
        finally:
            alerts.close()
            desk.close()
    before = kept()
    show("MSFT")
    page = show("SPY")
    assert not page._said.isVisibleTo(page) and page._said.rowCount() == 0
    assert page._said_card.subtitle.full_text() == NOTHING_SAID
    page.open_said(0)                                         # no row, so nothing opens
    assert window._active == "Description"
    assert kept() == before
