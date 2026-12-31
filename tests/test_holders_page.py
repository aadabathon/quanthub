"""Holders' page, command and guide (HDSb, D174), on the synthetic 13F world
of ``holders_fixtures.py``: the design's section 9, tests 11 and 12, with
the treemap's rule, the split warning and the read command.
"""

import json
import os
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pytest

from holders_fixtures import MSFT_C, READ_AT, P, Q, cover, imported, mapped
from quant_hub.data import holders as rules
from quant_hub.data.holders import (
    ADDED,
    NEW,
    NOT_YET_FILED,
    REPORTED_BY_ANOTHER,
    SOLD_OUT,
    TRIMMED,
    UNCHANGED,
    Change,
    change_bin,
    map_slice,
)
from quant_hub.data.market_summary import DayRow, Split
from quant_hub.services.holders import CompanyHolders, Holder
from quant_hub.storage.market_store import MarketStore

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


# --------------------------------------------------------------- rule 8
def test_the_treemaps_nine_steps_and_their_edges():
    def step(kind, pct):
        return change_bin(Change(kind, 100.0, None, pct))
    assert step(NEW, None) == 8
    assert [step(ADDED, p) for p in (0.6, 0.5, 0.49, 0.2, 0.05, 0.005)] == [8, 8, 7, 7, 6, 5]
    assert [step(UNCHANGED, 0.0), step(ADDED, 0.0049), step(TRIMMED, -0.0049)] == [4, 4, 4]
    assert [step(TRIMMED, p) for p in (-0.005, -0.05, -0.2, -0.5, -0.9)] == [3, 2, 1, 0, 0]
    for kind in (SOLD_OUT, NOT_YET_FILED, REPORTED_BY_ANOTHER):
        assert step(kind, -1.0) is None                    # no shares now: not on the map
    assert len(rules.CHANGE_BIN_LABELS) == 9


def test_the_map_takes_the_100_largest_and_sums_the_rest():
    shares = [float(i) for i in range(150)]               # 0 holds nothing
    cut = map_slice(shares)
    assert len(cut.largest) == 100 and cut.largest[:3] == (149, 148, 147)
    assert cut.others_count == 49 and cut.others_shares == sum(range(1, 50))
    assert map_slice([5.0, 5.0, 1.0], tiles=1) == rules.MapSlice((0,), 6.0, 2)
    with pytest.raises(ValueError):
        map_slice([1.0], tiles=0)


# ------------------------------------------------------------ section 4.6
def sessions(db, closes: dict[date, tuple[float, float]]):
    """S3 sessions with MSFT's (open, close) on each day."""
    store = MarketStore(db)
    for day, (open_, close) in closes.items():
        store.save_session("massive", day, [DayRow("MSFT", open_, open_, close, close, 1e6)],
                           READ_AT)
    store.close()


def business_days(start: date, end: date):
    day = start
    while day <= end:
        if day.weekday() < 5:
            yield day
        day += timedelta(days=1)


def test_a_split_the_closes_show_but_the_store_lacks_is_named(tmp_path):
    svc, db, _ = imported(tmp_path)
    split_day = date(2026, 8, 14)
    sessions(db, {d: ((500.0, 501.0) if d < split_day else (251.0, 250.0))
                  for d in business_days(date(2026, 7, 1), P)})
    store = MarketStore(db)
    days = store.ticker_days("massive", "MSFT", date(2026, 8, 12), date(2026, 8, 18))
    assert [d for d, _o, _c in days] == [date(2026, 8, d) for d in (12, 13, 14, 17, 18)]
    assert days[2] == (split_day, 251.0, 250.0)
    store.close()
    view = svc.view("MSFT")
    assert [(g.ratio, g.day.date()) for g in view.unstored_splits] == [("2:1", split_day)]
    assert ("the closes show a 2:1 split on 2026-08-14 that isn't stored, so last quarter's "
            "shares aren't adjusted for it: press Fetch latest on the Movers page, which "
            "stores the splits") in view.note
    assert view.price.source == rules.CLOSE and view.price.value == 250.0   # S3's close
    store = MarketStore(db)
    store.save_splits("massive", [Split("MSFT", split_day, 1, 2)], READ_AT)
    store.close()
    stored = svc.view("MSFT")
    assert stored.unstored_splits == () and stored.split_factor == 2.0
    assert "split" not in stored.note


def test_a_hole_of_weeks_between_lone_sessions_isnt_a_split(tmp_path):
    """World's Fetch stores lone sessions (D179). A price that halved over
    the weeks between two of them isn't a split; one overnight still is."""
    svc, db, _ = imported(tmp_path)
    sessions(db, {date(2026, 7, 1): (500.0, 501.0), date(2026, 8, 21): (250.0, 250.0)})
    assert svc.view("MSFT").unstored_splits == ()
    sessions(db, {date(2026, 9, 14): (250.0, 250.0), date(2026, 9, 15): (125.0, 125.0)})
    assert [g.day.date() for g in svc.view("MSFT").unstored_splits] == [date(2026, 9, 15)]


# ------------------------------------------------------------- the page
@pytest.fixture
def holders_app(tmp_path):
    pytest.importorskip("PySide6")
    from quant_hub.app import create_app
    from quant_hub.config import AppConfig
    _svc, db, _ = imported(tmp_path)
    app, window = create_app(AppConfig(db_path=db), argv=["test"])
    window.show()
    yield app, window, db
    from test_gui_smoke import _close
    _close(app, window)


def test_hds_shows_the_quarter_the_holders_the_map_and_the_quarters(holders_app):
    from quant_hub.gui.pages.insiders import filing_url
    from test_gui_smoke import wait_for
    app, window, _db = holders_app
    window._top.search._commands["HDS: go to Holders"]()
    page = window.show_page("Holders")
    assert window._active == "Holders"
    page._identifier.set_text("MSFT")
    page.show()
    wait_for(app, lambda: page.data is not None)
    assert page.tiles() == ["5", "121.7%", "$500.00", "83%"]
    assert page._tile_share._hint.full_text() == "71.7% sole discretion"
    assert page._tile_price._hint.full_text() == "the median filer's, filled in"
    rows = page.table_rows()
    assert [r[0] for r in rows] == ["ALPHA CAPITAL", "ZETA TRUST", "ETA HOLDINGS",
                                    "EPSILON PARTNERS", "THETA LLC", "BETA ADVISORS",
                                    "DELTA MANAGEMENT", "GAMMA FUNDS"]
    assert rows[0] == ["ALPHA CAPITAL", "1,500", "$750,000", "50.00%", "+500", "+50.0%",
                       "added"]
    assert rows[1][4:] == ["+1,000", "new", "new"]
    assert rows[5] == ["BETA ADVISORS", "—", "—", "—", "-2,000", "-100.0%", "sold out"]
    assert rows[7][1:] == ["—", "—", "—", "—", "—", "not yet filed"]
    assert "Hasn't filed for Q3 2026 yet: 500 shares last quarter" in page._table.item(7, 0) \
        .toolTip()
    # Kind filters; Columns adds the puts and calls.
    page._kind.select.set_current(NEW)
    assert [r[0] for r in page.table_rows()] == ["ZETA TRUST", "EPSILON PARTNERS"]
    page._kind.select.set_current("All")
    page._columns.select.set_current("With puts and calls")
    assert page.table_rows()[0][-2:] == ["200", "300"]
    # A row opens its 13F.
    opened = []
    page._open_url = opened.append
    page._open_row(0)
    assert opened == [filing_url(1001, "Q3-1001")]
    # The treemap: the five holders with shares, each colored by its change.
    page._modes._buttons["Treemap"].click()
    assert page._holders_stack.currentWidget() is page._map_holder
    tiles = page.treemap.tiles
    assert [t.label for t in tiles] == ["ALPHA CAPITAL", "ZETA TRUST", "ETA HOLDINGS",
                                        "EPSILON PARTNERS", "THETA LLC"]
    assert tiles[0].tip.startswith("ALPHA CAPITAL\n1,500 shares · $750,000")
    assert tiles[0].fill == rules_color(change_bin(page.data.holders[0].change))
    page._open_tile(tiles[1].key)
    assert opened[-1] == filing_url(1006, "Q3-1006")
    # Over the quarters, and the quarter before.
    assert page.quarter_rows() == [
        ["Q3 2026", "5", "3,650", "121.7%", "71.7%", "each holder"],
        ["Q2 2026", "6", "5,150", "166.1%", "75.8%", "each holder"]]
    page._quarter.select.set_current(Q.isoformat())
    wait_for(app, lambda: page.data is not None and page.data.period == Q)
    assert page.tiles()[0] == "6"
    # Description's Open card raises Holders on its company.
    description = window.show_page("Description")
    assert "Holders (HDS)" in description._shortcuts["Holders"].text()
    description._data = SimpleNamespace(ticker="AAPL", identifier="AAPL")
    description.open_page("Holders")
    wait_for(app, lambda: page.data is not None and page.data.ticker == "AAPL")
    assert window._active == "Holders"


def test_tiles_take_a_short_name_and_changes_their_decimals():
    from quant_hub.gui.pages.holders import change_pct_text, short_name
    assert short_name("VANGUARD CAPITAL MANAGEMENT LLC") == "VANGUARD CAPITAL"
    assert short_name("JPMORGAN CHASE & COMPANY HOLDINGS") == "JPMORGAN CHASE"
    assert short_name("JPMORGAN CHASE & CO") == "JPMORGAN CHASE & CO"
    assert short_name("MANAGER 0") == "MANAGER 0"
    assert short_name("BlackRock, Inc.") == "BlackRock Inc."
    assert short_name("SUPERCALIFRAGILISTICEXPIALIDOCIOUS LP") == \
        "SUPERCALIFRAGILISTICEXPIALIDOCIOUS"
    assert [change_pct_text(p) for p in (0.0, 0.5, 0.012, -0.0004, 0.00001, -0.00001)] == [
        "0.0%", "+50.0%", "+1.2%", "-0.04%", "+<0.01%", "-<0.01%"]


def rules_color(step):
    from quant_hub.gui.theme import PALETTE
    return PALETTE.diverging[step]


def test_hds_says_what_it_cant_show(tmp_path):
    pytest.importorskip("PySide6")
    from quant_hub.app import create_app
    from quant_hub.config import AppConfig
    from test_gui_smoke import _close, wait_for
    app, window = create_app(AppConfig(db_path=tmp_path / "market_data.db"), argv=["test"])
    window.show()
    try:
        page = window.show_page("Holders")
        assert page._holders_empty._title.text() == "No company yet"
        assert page._identity_note.isVisible()
        page._identifier.set_text("MSFT")
        page.show()
        wait_for(app, lambda: "No 13F data" in page._header._status.full_text())
        assert page._holders_empty._title.text() == "Couldn't show the holders"
        assert page._holders_empty._body.text() == "No 13F data stored: press Fetch holders"
        page.fetch()
        wait_for(app, lambda: not page.fetching)
        assert page._progress._text.text().startswith(
            "Fetching holders: Couldn't start: fetching 13F holdings needs your SEC identity")
    finally:
        _close(app, window)


def test_a_fetch_that_reads_nothing_doesnt_end_as_done(holders_app):
    from holders_fixtures import W1, W2, FakeSec, q2, q3, service
    from test_gui_smoke import wait_for
    app, window, db = holders_app
    page = window.show_page("Holders")

    def fetch(sec) -> str:
        page._service = service(db, sec=sec)
        page.fetch()
        wait_for(app, lambda: not page._chain.running)
        return page._progress._text.text()

    # The SEC's page changed, so it links to no windows.
    assert fetch(FakeSec({}, html="<p>moved</p>")) == (
        "Fetching holders: Finished, but 1 of 1 steps failed: the SEC's list of 13F windows: the "
        "SEC's listing page links to no 13F windows.")
    # One window of two that isn't a zip: the other is read, and the failure is said.
    said = fetch(FakeSec({"01dec2026-28feb2027": b"not a zip", W2: q3(), W1: q2()}))
    assert said.startswith("Fetching holders: Finished, but 1 of 2 steps failed: 01 Dec 2026")
    assert page._header._status.full_text() != ""
    assert fetch(FakeSec({W2: q3(), W1: q2()})) == "Fetching holders: Done."


def test_the_older_quarter_isnt_compared(holders_app):
    from test_gui_smoke import wait_for
    app, window, _db = holders_app
    page = window.show_page("Holders")
    page._identifier.set_text("MSFT")
    page.show()
    wait_for(app, lambda: page.data is not None)
    page._quarter.select._choose(Q.isoformat())
    wait_for(app, lambda: page.data.period == Q)
    assert page._tile_holders._hint.full_text() == "not compared with the quarter before"
    assert page._tile_filed._hint.full_text() == "last quarter's holders aren't stored"
    assert {tuple(r[4:]) for r in page.table_rows()} == {("—", "—", "not compared")}
    assert "Last quarter" not in page._table.item(0, 0).toolTip()
    assert page._status._text.text().startswith("Changes aren't shown: holders are kept for two")
    assert page._header._status.full_text() == "MSFT · Q2 2026 · 6 holders"


def test_the_map_draws_the_100_largest_and_one_others_tile(holders_app):
    from test_gui_smoke import wait_for
    app, window, _db = holders_app
    page = window.show_page("Holders")
    holders = tuple(Holder(9000 + i, f"MANAGER {i}", f"A-{i}", float(10_000 - i), 0.0, 0.0, 0.0,
                           0.0, None, None, Change(NEW, 0.0, float(10_000 - i), None))
                    for i in range(6_000))
    data = CompanyHolders("MSFT", (MSFT_C,), P, Q, (P, Q), holders,
                          rules.figures(P, ()), None, rules.Completeness(0, 0), ())
    page._service = SimpleNamespace(view=lambda _t, _p: data, has_identity=False)
    page._identifier.set_text("MSFT")
    page.show()
    wait_for(app, lambda: page.data is data)
    assert len(page.table_rows()) == 6_000
    page._modes._buttons["Treemap"].click()
    assert page._holders_stack.currentWidget() is page._map_holder
    tiles = page.treemap.tiles
    assert len(tiles) == 101 and tiles[0].label == "MANAGER 0"
    others = tiles[-1]
    assert (others.label, others.detail, others.fill) == ("Others", "5,900 holders", "")
    assert others.value == sum(10_000 - i for i in range(100, 6_000))


def test_an_old_share_count_leaves_the_institutional_share_out(holders_app):
    """BRK.B's shape: the newest count is from years before the quarter (D208)."""
    from quant_hub import holders as cli
    from test_gui_smoke import wait_for
    app, window, db = holders_app
    cover(db, [(date(2011, 4, 29), 941)])
    page = window.show_page("Holders")
    page._identifier.set_text("MSFT")
    page.show()
    wait_for(app, lambda: page.data is not None)
    assert page.tiles()[:2] == ["5", "—"]
    assert page._tile_share._hint.full_text() == "no usable share count"
    why = "The newest cover-page share count stored is from 2011-04-29, too old to use on "
    status = page._status._text.text()
    assert status.startswith(why + "2026-09-30 (")
    assert status.endswith(", so the institutional share is left out")
    assert {r[3] for r in page.table_rows()} == {"—"}                # % out
    assert [r[3:5] for r in page.quarter_rows()] == [["—", "—"]] * 2
    assert page._quarters_table.item(1, 3).toolTip().startswith(why + "2026-06-30 (")
    view = page.data
    assert cli.to_dict(view)["figures"]["no_outstanding"].startswith("the newest cover-page")
    assert "institutional — · sole discretion —" in cli.text(view)
    assert "too old to use on 2026-09-30" in cli.text(view)


# ----------------------------------------------------------- the command
def test_the_command_prints_text_and_json(tmp_path, monkeypatch, capsys):
    from quant_hub import holders as cli
    from quant_hub.services.not_stored import NotStoredError
    svc, db, _ = imported(tmp_path)
    view = svc.view("MSFT")
    text = cli.text(view, top=3)
    assert text.startswith("Holders of MSFT, Q3 2026 (13F filings; CUSIP 594918104, 594918999)")
    assert "  holders 5 · shares 3,650 · institutional 121.7% · sole discretion 71.7%" in text
    assert "  price $500.00, the median filer's, filled in" in text
    assert "  filed: 5 of last quarter's 6 holders" in text
    assert "The largest holders (3 of 8, by value)" in text
    assert "  ALPHA CAPITAL            1,500   $750,000  50.00%    +50.0%  added" in text
    assert "  ETA HOLDINGS               750   $375,000  25.00%     +0.0%  unchanged" in text
    assert "  Q2 2026        6   166.1%  each holder" in text
    doc = json.loads(json.dumps(cli.to_dict(view, top=0)))
    assert doc["holders_listed"] == doc["holders_total"] == 8
    assert doc["kinds"] == {"new": 2, "added": 1, "trimmed": 0, "unchanged": 2, "sold out": 1,
                            "not yet filed": 1, "reported by another": 1}
    assert doc["price"] == {"value": 500.0, "source": "median filer", "filled_in": True,
                            "note": "filled in: the median filer's value over shares"}
    assert doc["holders"][0]["accession"] == "Q3-1001" and doc["notes"] == []
    assert doc["figures"]["outstanding"] == 3000 and doc["figures"]["no_outstanding"] is None
    core = SimpleNamespace(holders=svc, shutdown=lambda: None)
    monkeypatch.setattr(cli, "build_core", lambda: core)
    assert cli.main(["msft", "--json", "--top", "1", "--quarter", "2026-06-30"]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["period"] == "2026-06-30" and len(printed["holders"]) == 1
    empty = SimpleNamespace(holders=SimpleNamespace(
        view=lambda *_a: (_ for _ in ()).throw(NotStoredError("No 13F data stored",
                                                              "press Fetch holders"))),
        shutdown=lambda: None)
    monkeypatch.setattr(cli, "build_core", lambda: empty)
    assert cli.main(["MSFT"]) == 1
    assert "nothing to show: No 13F data stored: press Fetch holders" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        cli.main(["MSFT", "--top", "-1"])


def test_a_name_mapped_later_names_its_fix_in_the_command(tmp_path):
    from quant_hub import holders as cli
    svc, db, _ = imported(tmp_path)
    mapped(db, [("999999999", "OTHCO")], at=datetime(2026, 12, 17, 9, 0))
    text = cli.text(svc.view("OTHCO"))
    assert ("Not stored\n  OTHCO was mapped after this quarter was read: press Fetch "
            "holders to read it again") in text
