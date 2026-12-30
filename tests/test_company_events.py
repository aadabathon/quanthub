"""Company events (EVT, D148), following ``data/company_events.py``'s
validation plan.

Real SEC values (checked 2026-12-03 in a browser): the acceptance times of
JPMorgan's, Microsoft's and Apple's results 8-Ks, and the proxy statements'
filing and report dates. The MSFT index rows are ``test_filings.RECENT``,
the CFO's Form 4 is ``test_insiders``' recording. Dividends, splits and
short interest are synthetic (Massive's data stays out of the repository).
"""

import json
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pytest

from quant_hub.data.company_events import (
    AFTER_CLOSE,
    BEFORE_OPEN,
    CAPITAL,
    CATEGORIES,
    CLOSED,
    DEFAULT_CATEGORIES,
    DURING,
    GOVERNANCE,
    HOLDERS,
    INSIDERS,
    ITEM_CATEGORIES,
    OTHER,
    PEOPLE,
    REPORTS,
    RESULTS,
    WARNINGS,
    CompanyRecords,
    category_of,
    meeting,
    next_results,
    next_up,
    results_days,
    session,
    timeline,
    unstored_insider_filings,
    window,
)
from quant_hub.data.dividends import DividendRecord
from quant_hub.data.filings import (
    ITEMS_8K,
    Filing,
    filings_from_submissions,
    profile_from_submissions,
)
from quant_hub.data.market_summary import Split
from quant_hub.data.short_interest import ShortInterest
from quant_hub.providers.massive import MassiveError
from quant_hub.providers.sec_edgar import SecError
from quant_hub.services.company_events import (
    NO_SETTINGS,
    CompanyEventsService,
    fatal,
    identifiers,
)
from quant_hub.services.corporate_actions import CorporateActionsService
from quant_hub.services.fundamentals import FundamentalsService
from quant_hub.services.insiders import InsiderService
from quant_hub.storage.corporate_store import CorporateStore
from quant_hub.storage.fundamentals_store import FundamentalsStore
from quant_hub.storage.insider_store import InsiderStore
from quant_hub.storage.market_store import MarketStore
from quant_hub.storage.schema import prepare_store
from test_filings import submissions
from test_insiders import CFO, FakeSec, recorded, synthetic

TODAY = date(2026, 12, 3)
NOW = datetime(2026, 12, 3, 9, 0)
SEC = "https://www.sec.gov/Archives/edgar/data/789019"


def filing(form="8-K", items="", accepted="", filed="2026-11-02", report="",
           accession="0000000009-26-000001", document="doc.htm") -> Filing:
    return Filing(accession, form, filed, report, accepted, items, document)


# -------------------------------------------------------------- categories
def test_every_8k_item_has_a_category_and_the_weightiest_wins():
    assert set(CATEGORIES) >= set(ITEM_CATEGORIES)
    for item in ITEMS_8K:
        assert category_of(filing(items=item)) in CATEGORIES
    assert category_of(filing(items="2.02,7.01,9.01")) == RESULTS      # one row, not three
    assert category_of(filing(items="5.02,2.02")) == RESULTS
    assert category_of(filing(items="2.02,4.02")) == WARNINGS
    assert category_of(filing(items="7.01,9.01")) == OTHER
    assert category_of(filing(items="5.02")) == PEOPLE
    assert category_of(filing(form="8-K")) == OTHER                    # no items listed


@pytest.mark.parametrize("form, category", [
    ("NT 10-K", WARNINGS), ("NT 10-Q", WARNINGS), ("10-Q", REPORTS), ("20-F", REPORTS),
    ("6-K", REPORTS), ("DEF 14A", GOVERNANCE), ("DEFA14A", GOVERNANCE), ("S-8", CAPITAL),
    ("S-3ASR", CAPITAL), ("424B2", CAPITAL), ("FWP", CAPITAL), ("SC 13G", HOLDERS),
    ("SC 13D/A", HOLDERS), ("SCHEDULE 13G", HOLDERS), ("SCHEDULE 13D/A", HOLDERS),
    ("144", INSIDERS), ("3", INSIDERS), ("4", None), ("5/A", None), ("ARS", OTHER),
    ("SD", OTHER)])
def test_forms_by_category(form, category):
    assert category_of(filing(form=form)) == category


# ---------------------------------------------------------------- sessions
@pytest.mark.parametrize("accepted, clock, label, reacting", [
    ("2026-10-13T10:30:38.000Z", "06:30", BEFORE_OPEN, date(2026, 10, 13)),    # JPM, summer
    ("2026-07-14T10:30:38.000Z", "06:30", BEFORE_OPEN, date(2026, 7, 14)),
    ("2026-01-13T11:41:09.000Z", "06:41", BEFORE_OPEN, date(2026, 1, 13)),     # JPM, winter
    ("2026-10-28T20:04:44.000Z", "16:04", AFTER_CLOSE, date(2026, 10, 29)),    # MSFT
    ("2026-01-28T21:04:38.000Z", "16:04", AFTER_CLOSE, date(2026, 1, 29)),
    ("2026-07-30T20:30:28.000Z", "16:30", AFTER_CLOSE, date(2026, 7, 31)),     # AAPL
    ("2026-11-02T21:30:23.000Z", "16:30", AFTER_CLOSE, date(2026, 11, 3)),     # clocks changed
    ("2026-11-05T16:34:35.000Z", "11:34", DURING, date(2026, 11, 5)),
])
def test_the_recorded_releases_in_new_york(accepted, clock, label, reacting):
    found = session(accepted)
    assert (f"{found.at:%H:%M}", found.label, found.reacting) == (clock, label, reacting)


def test_weekends_and_holidays_react_on_the_next_session():
    friday = session("2026-11-27T21:05:00Z")             # after the Black Friday close
    assert (friday.label, friday.reacting) == (AFTER_CLOSE, date(2026, 11, 30))
    eve = session("2026-11-25T21:05:00Z")                 # Thanksgiving's eve
    assert eve.reacting == date(2026, 11, 27)
    good_friday = session("2026-04-03T12:00:00Z")
    assert (good_friday.label, good_friday.reacting) == (CLOSED, date(2026, 4, 6))
    assert session(datetime(2026, 10, 28, 20, 4)).label == AFTER_CLOSE    # naive: UTC
    assert session("1995-03-01T21:00:00Z").reacting is None             # before the calendar
    assert session("") is None and session("not a time") is None


# ---------------------------------------------------------------- estimate
def test_the_next_results_is_last_years_plus_52_weeks():
    msft = [date(2025, 10, 29), date(2026, 1, 28), date(2026, 4, 29), date(2026, 7, 29),
            date(2026, 10, 28)]
    assert next_results(msft, TODAY, 30) == []
    assert next_results(msft, TODAY, 90) == [date(2027, 1, 27)]          # a Wednesday again
    # An interim 2.02 within 30 days of a release adds no second estimate.
    assert next_results([*msft, date(2026, 2, 10)], TODAY, 90) == [date(2027, 1, 27)]
    # Once it lands, the estimate goes; until then it stays a week past.
    assert next_results([*msft, date(2027, 1, 28)], date(2027, 1, 30), 30) == []
    assert next_results(msft, date(2027, 1, 30), 30) == [date(2027, 1, 27)]
    assert next_results(msft, date(2027, 2, 5), 30) == []
    assert next_results([date(2026, 10, 28)], TODAY, 90) == []           # no year's history
    with pytest.raises(ValueError, match="0 or more"):
        next_results(msft, TODAY, -1)


def test_results_days_are_releases_not_amendments():
    days = results_days([filing(items="2.02,9.01", accepted="2026-10-28T20:04:44.000Z",
                                filed="2026-10-28"),
                         filing(form="8-K/A", items="2.02", filed="2026-11-02"),
                         filing(items="2.020", filed="2026-11-03"),
                         filing(items="7.01", filed="2026-11-04")])
    assert days == [date(2026, 10, 28)]


@pytest.mark.parametrize("filed, report, expected", [
    ("2026-01-08", "2026-02-24", date(2026, 2, 24)),        # AAPL
    ("2026-10-21", "2026-12-08", date(2026, 12, 8)),        # MSFT
    ("2026-03-16", "2026-04-29", date(2026, 4, 29)),        # KO
    ("2026-04-06", "2026-04-06", None),                     # JPM: the filing date
    ("2026-04-06", "", None)])
def test_a_proxys_report_date_is_the_meeting(filed, report, expected):
    assert meeting(filing(form="DEF 14A", filed=filed, report=report)) == expected
    assert meeting(filing(form="DEFA14A", filed=filed, report=report)) is None


# ---------------------------------------------------------------- timeline
def msft_records(**more) -> CompanyRecords:
    """MSFT's recorded index, its CFO's Form 4, and synthetic records."""
    index = list(filings_from_submissions(submissions()))
    index += [filing(items="2.02,9.01", accepted="2026-01-28T21:04:38.000Z", filed="2026-01-28",
                     accession="0000000009-26-000002"),
              filing(items="2.02,7.01,9.01", accepted="2026-10-28T20:04:44.000Z",
                     filed="2026-10-28", accession="0000000009-26-000003"),
              filing(items="4.02,9.01", accepted="2026-09-04T12:00:00.000Z", filed="2026-09-04",
                     accession="0000000009-26-000004"),
              filing(items="1.01", accepted="2026-09-03T12:00:00.000Z", filed="2026-09-03",
                     accession="0000000009-26-000005")]       # a day before the window
    index += [filing(form=form, accepted=f"2026-11-20T2{i}:00:00.000Z", filed="2026-11-20",
                     accession=f"0000000009-26-00001{i}")
              for i, form in enumerate(("424B2", "424B2", "FWP", "424B2"))]
    dividends = (DividendRecord("d1", date(2026, 11, 20), 0.91, 0.91, declared=date(2026, 9, 16),
                                record=date(2026, 11, 20), paid=date(2026, 12, 11),
                                frequency=4, kind="recurring"),
                 DividendRecord("d2", date(2027, 2, 18), 0.91, 0.91, declared=date(2026, 12, 2),
                                record=date(2027, 2, 19), paid=date(2027, 3, 12)))
    short = (ShortInterest(date(2026, 10, 31), 60e6, 20e6, 3.0),
             ShortInterest(date(2026, 11, 14), 66e6, 22e6, 3.0))
    splits = (Split("MSFT", date(2026, 12, 20), 1, 2),)
    base = dict(filings=tuple(index), insiders=(recorded(CFO),), dividends=dividends,
                splits=splits, short_interest=short)
    return CompanyRecords("MSFT", 789019, **{**base, **more})


def test_the_timeline_merges_every_source_newest_first():
    events = timeline([msft_records()], TODAY, 90, 30)
    assert [e.day for e in events] == sorted((e.day for e in events), reverse=True)
    by_what = {e.what: e for e in events}
    results = by_what["Results of operations"]
    assert (results.day, results.time, results.session, results.reacting) == (
        date(2026, 10, 28), "16:04", AFTER_CLOSE, date(2026, 10, 29))
    assert results.detail == "8-K · items 2.02, 7.01, 9.01" and results.kind == "results"
    assert results.link == f"{SEC}/000000000926000003/doc.htm"
    warning = by_what["Past financial statements not to be relied on"]
    assert warning.warning and warning.category == WARNINGS and warning.day == date(2026, 9, 4)
    assert "Material agreement" not in by_what                           # 09-03: outside
    people = by_what["Directors or officers changed"]
    assert (people.category, people.session) == (PEOPLE, BEFORE_OPEN)
    assert by_what["Quarterly report"].detail == "10-Q · period 2026-09-30"
    assert by_what["Proxy statement"].detail == "DEF 14A · meeting Dec 8, 2026"
    meeting_row = by_what["Annual meeting"]
    assert meeting_row.ahead and meeting_row.day == date(2026, 12, 8)
    prospectuses = by_what["4 prospectuses"]                             # one row for the day
    assert (prospectuses.category, prospectuses.detail) == (CAPITAL, "424B2 ×3, FWP")
    # The Form 4 in the index isn't a row: the stored filing is.
    assert not any(e.what.startswith("Insider transaction") for e in events)
    cfo = by_what["Hood Amy (EVP, Chief Financial Officer) sold 7,305 shares"]
    assert cfo.detail == "4 · traded Nov 9 · $3.98M sold · planned (10b5-1)"
    assert (cfo.session, cfo.kind, cfo.accession) == (AFTER_CLOSE, "insider", CFO)
    notice = by_what["Notice of a proposed sale of restricted stock"]
    assert (notice.category, notice.session) == (INSIDERS, DURING)
    dividends = [(e.day, e.kind, e.what, e.ahead) for e in events if e.category == "Dividends"]
    assert dividends == [
        (date(2026, 12, 11), "paid", "Dividend paid: $0.91 a share", True),
        (date(2026, 12, 2), "declared", "Dividend declared: $0.91 a share", False),
        (date(2026, 11, 20), "ex", "Ex-dividend: $0.91 a share", False),
        (date(2026, 9, 16), "declared", "Dividend declared: $0.91 a share", False)]
    assert by_what["Ex-dividend: $0.91 a share"].detail == (
        "record the same day · pay Dec 11, 2026")
    assert by_what["Split 2-for-1"].ahead
    short = [e for e in events if e.kind == "short"]
    assert short[0].what == "Short interest: 66.0M shares"
    assert short[0].detail.startswith("+10.0% since the last report · 3.0 days to cover")
    assert "Results, estimated" not in by_what                           # 2027-01-27: past 30
    assert [(e.day, e.kind) for e in next_up(events)] == [
        (date(2026, 12, 8), "meeting"), (date(2026, 12, 11), "paid"),
        (date(2026, 12, 20), "split")]


def test_ninety_days_ahead_has_the_estimate_and_the_next_ex_date():
    events = timeline([msft_records()], TODAY, 7, 90)
    estimate = next(e for e in events if e.estimated)
    assert (estimate.day, estimate.category, estimate.ahead) == (date(2027, 1, 27), RESULTS, True)
    assert estimate.detail == "about Jan 27, 2027, ±7 days in 96% of past releases"
    kinds = [(e.day, e.kind) for e in next_up(events)]
    assert (date(2027, 1, 27), "results") in kinds and (date(2027, 2, 18), "ex") in kinds
    assert (date(2027, 3, 12), "paid") not in kinds            # the first pay date only
    record = next(e for e in events if e.kind == "record")
    assert record.day == date(2027, 2, 19)                     # differs from its ex date
    assert min(e.day for e in events) >= TODAY - timedelta(days=7)


def test_the_windows_edges_are_inclusive():
    start, end = window(TODAY, 90, 30)
    assert (start, end) == (date(2026, 9, 4), date(2027, 1, 2))
    days = {e.day for e in timeline([msft_records()], TODAY, 90, 30)}
    assert start in days and date(2026, 9, 3) not in days
    with pytest.raises(ValueError, match="0 or more"):
        window(TODAY, -1, 30)


def test_insiders_one_row_a_filing_grants_with_all_and_the_price_guard():
    director = ((3001, "New Director", True, False, ""),)
    grant = synthetic("0000000002-26-000010", "2026-11-12", owners=director, ten_percent=False,
                      lines=(("A", "2026-11-11", 500, 0, "A", False, ()),))
    typo = synthetic("0000000002-26-000011", "2026-11-13", owners=director, ten_percent=False,
                     lines=(("P", "2026-11-12", 100, 500_000.0, "A", False, ()),
                            ("P", "2026-11-12", 50, 50.0, "A", False, ())))
    form3 = synthetic("0000000002-26-000012", "2026-11-14", form="3", owners=director,
                      ten_percent=False)
    index = (filing(form="3", filed="2026-11-14", accession="0000000002-26-000012",
                    document="xslF345X02/form3.xml"),)
    records = CompanyRecords("MSFT", 789019, index, (grant, typo, form3))
    rows = timeline([records], TODAY, 90, 30)
    assert [e.what for e in rows] == ["New Director (Director) became an insider",
                                      "New Director (Director) bought 150 shares"]
    assert rows[1].detail == "4 · traded Nov 12 · $2,500 bought · 1 price set aside as typos"
    every = timeline([records], TODAY, 90, 30, every_insider=True)
    assert "New Director (Director): Grant or award" in [e.what for e in every]
    assert unstored_insider_filings(index, set(), date(2026, 11, 1), TODAY) == 1
    assert unstored_insider_filings(index, {"0000000002-26-000012"}, date(2026, 11, 1),
                                    TODAY) == 0


# ----------------------------------------------------------------- service
class FakeMassive:
    def dividend_records(self, ticker):
        return list(msft_records().dividends)

    def short_interest(self, ticker):
        if ticker != "MSFT":
            raise MassiveError(f"no short interest for {ticker}", status=404)
        return list(msft_records().short_interest)


@pytest.fixture
def stores(tmp_path):
    db = tmp_path / "s.db"
    prepare_store(db)
    opened = SimpleNamespace(fundamentals=FundamentalsStore(db), insiders=InsiderStore(db),
                             corporate=CorporateStore(db), market=MarketStore(db))
    opened.fundamentals.save_tickers({"MSFT": (789019, "MICROSOFT CORP")}, NOW)
    yield opened
    for store in vars(opened).values():
        store.close()


def events_service(stores, identity="", client=None, watchlist=()):
    fundamentals = FundamentalsService(stores.fundamentals, identity,
                                       client_factory=lambda _i: FakeSec(), now=lambda: NOW)
    insiders = InsiderService(stores.insiders, fundamentals, identity,
                              client_factory=lambda _i: FakeSec(), now=lambda: NOW,
                              today=lambda: TODAY)
    workstation = SimpleNamespace(quoted_closes=lambda _t: (None, ""))
    corporate = CorporateActionsService(stores.corporate, client, workstation, now=lambda: NOW)
    return CompanyEventsService(fundamentals, corporate, insiders, stores.market,
                                watchlist=lambda: list(watchlist), today=lambda: TODAY)


def seed(stores):
    doc = submissions()
    stores.fundamentals.save_submissions(profile_from_submissions(doc),
                                         filings_from_submissions(doc, []), NOW)
    stores.insiders.save([recorded(CFO)], NOW)
    records = msft_records()
    stores.corporate.save_dividends("massive", "MSFT", list(records.dividends), NOW,
                                    date(2024, 12, 3))
    stores.corporate.save_short_interest("massive", "MSFT", list(records.short_interest), NOW,
                                         date(2024, 12, 3))
    stores.market.save_splits("massive", records.splits, NOW)


def test_the_service_reads_the_store_and_names_whats_missing(stores):
    seed(stores)
    service = events_service(stores, watchlist=["msft", "AAPL", "MSFT", " "])
    assert identifiers("msft, AAPL;jpm  MSFT") == ["MSFT", "AAPL", "JPM"]
    view = service.load([], 90, 30, use_watchlist=True)
    assert [c.company for c in view.companies] == ["MSFT", "AAPL"] and view.watchlist
    msft, aapl = view.companies
    assert (msft.name, msft.cik) == ("MICROSOFT CORP", 789019)
    assert msft.gaps == ("1 insider filing in the window not stored: Fetch",)
    assert aapl.gaps == ("no SEC filing index stored: Fetch (needs [sec] identity)",
                         "no dividends stored: Fetch (needs [massive] key)",
                         "no short interest stored: Fetch (needs [massive] key)")
    assert view.notes == ()                                   # splits are stored
    whats = {e.what for e in view.events}
    assert {"Hood Amy (EVP, Chief Financial Officer) sold 7,305 shares", "Split 2-for-1",
            "Annual meeting", "Ex-dividend: $0.91 a share"} <= whats
    assert {e.company for e in view.events} == {"MSFT"}
    assert [e.kind for e in view.next_up] == ["meeting", "paid", "split"]
    with pytest.raises(ValueError, match="enter a ticker or CIK"):
        service.load([" "])
    with pytest.raises(ValueError, match="watchlist is empty"):
        events_service(stores).load([], use_watchlist=True)


def test_a_cik_reads_by_cik_and_no_splits_is_a_note(stores):
    stores.fundamentals.save_submissions(profile_from_submissions(submissions()),
                                         filings_from_submissions(submissions(), []), NOW)
    view = events_service(stores).load(["789019"])
    assert view.companies[0].company == "MSFT"                # the index's ticker
    assert view.notes == ("no splits stored: Fetch latest on the Movers page stores every US "
                          "stock's splits (Massive)",)


def test_fetch_runs_the_sec_then_massive_and_notes_what_it_cant(stores):
    from test_insiders import run
    service = events_service(stores, "Test test@example.com", FakeMassive())
    steps = service.plan(["MSFT", "ZZZZ"])
    assert [(s.label, s.spacing_s) for s in steps] == [
        ("MSFT: filing index and insiders", 0.0), ("MSFT: dividends", 12.5),
        ("MSFT: short interest", 12.5), ("ZZZZ: filing index and insiders", 0.0),
        ("ZZZZ: dividends", 12.5), ("ZZZZ: short interest", 12.5)]
    notes = run(steps[:3])
    # S4's window, two years back from Dec 3: the fake index's 4/A pair of
    # 2024-12-02 falls just outside it.
    assert notes[0] == "MICROSOFT CORP: 31 insider filings to fetch since 2024-12-03"
    assert notes[-2:] == ["MSFT: 2 dividends records stored",
                          "MSFT: 2 short interest records stored"]
    assert run(steps[3:4]) == ["ZZZZ: no SEC filer has the ticker 'ZZZZ': try its CIK"]
    with pytest.raises(MassiveError):
        steps[5].run()                                         # noted by the chain, not fatal
    view = service.load(["MSFT"])
    assert view.companies[0].gaps == ()
    assert any(e.kind == "short" for e in view.events)


def test_fetch_skips_a_part_without_its_setting(stores):
    keyless = events_service(stores, "Test test@example.com")
    first = keyless.plan(["MSFT"])[0]
    assert first.run().note == ("skipped dividends and short interest: no [massive] key in "
                                "settings.toml")
    blind = events_service(stores, "", FakeMassive())
    assert blind.plan(["MSFT"])[0].run().note.startswith("skipped the filing index")
    with pytest.raises(ValueError, match="needs \\[sec\\] identity"):
        events_service(stores).plan(["MSFT"])
    assert NO_SETTINGS.startswith("fetching needs")


def test_only_the_sec_or_a_refused_key_stops_the_chain():
    assert fatal(SecError("offline"))
    assert fatal(MassiveError("refused", status=401))
    assert not fatal(MassiveError("not found", status=404))
    assert not fatal(ValueError("no SEC filer"))


# ----------------------------------------------------------------- command
def test_the_command_prints_text_and_json(stores, monkeypatch, capsys):
    from quant_hub import timeline as cli
    seed(stores)
    service = events_service(stores)
    view = service.load(["MSFT", "AAPL"], 90, 30)
    text = cli.text(view)
    assert text.startswith("Events for MSFT, AAPL\nSep 4, 2026 to Jan 2, 2027 (today Dec 3)")
    assert "> 2026-12-08 Tue" in text and "Annual meeting" in text
    assert "! 2026-09-04" not in text                          # no warning stored here
    assert "  AAPL: no SEC filing index stored" in text
    doc = json.loads(json.dumps(cli.to_dict(view)))
    assert doc["companies"][0]["company"] == "MSFT" and doc["end"] == "2027-01-02"
    assert doc["next_up"][0]["day"] == "2026-12-08" and doc["next_up"][0]["ahead"] is True
    # main() on a core over the scratch store: real today, so only the shape.
    core = SimpleNamespace(
        fundamentals=service._fundamentals, corporate=service._corporate,
        insiders=service._insiders, market_store=stores.market, news=None,
        state_store=SimpleNamespace(load=lambda _k: {"symbols": ["MSFT"]}),
        shutdown=lambda: None)
    monkeypatch.setattr(cli, "build_core", lambda: core)
    assert cli.main(["--watchlist", "--json"]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["watchlist"] is True and printed["companies"][0]["cik"] == 789019
    assert cli.main([]) == 1
    assert "nothing to show: enter a ticker or CIK" in capsys.readouterr().err


# -------------------------------------------------------------------- page
@pytest.fixture
def events_app(tmp_path):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from quant_hub.app import create_app
    from quant_hub.config import AppConfig
    db = tmp_path / "market_data.db"
    prepare_store(db)
    opened = SimpleNamespace(fundamentals=FundamentalsStore(db), insiders=InsiderStore(db),
                             corporate=CorporateStore(db), market=MarketStore(db))
    opened.fundamentals.save_tickers({"MSFT": (789019, "MICROSOFT CORP")}, NOW)
    seed(opened)
    for store in vars(opened).values():
        store.close()
    app, window = create_app(AppConfig(db_path=db), argv=["test"])
    window.show()
    yield app, window
    from test_gui_smoke import _close
    _close(app, window)


def test_evt_shows_next_up_the_timeline_and_whats_missing(events_app):
    from test_gui_smoke import wait_for
    app, window = events_app
    page = window.show_page("Events")
    page._service._today = lambda: TODAY
    page._identifiers.set_text("MSFT AAPL")
    page.show()
    wait_for(app, lambda: page.timeline is not None)
    assert [r[1:3] for r in page.next_rows()] == [["MSFT", "Annual meeting"],
                                                   ["MSFT", "Dividend paid"],
                                                   ["MSFT", "Split"]]
    assert page.next_rows()[0][0] == "Tue Dec 8 · in 5 days"
    rows = page.table_rows()
    assert rows[0][:4] == ["2026-12-20 Sun", "ahead", "MSFT", "Splits"]
    cfo = next(r for r in rows if r[4].startswith("Hood Amy"))
    assert cfo[1] == "17:31 after the close" and cfo[3] == "Insiders"
    assert "AAPL: no SEC filing index stored" in page.stored_text()
    page.set_categories(["Insiders"])
    assert {r[3] for r in page.table_rows()} == {"Insiders"}
    opened = []
    page._open_url = opened.append
    notice = next(i for i, e in enumerate(page.shown) if e.kind == "insider"
                  and e.what.startswith("Notice"))
    page._table.selectRow(notice)
    page.open_selected()
    assert opened == [f"{SEC}/000195917326007778/xsl144X01/primary_doc.xml"]
    cfo_row = next(i for i, e in enumerate(page.shown) if e.accession == CFO)
    page.open_row(cfo_row)                                    # an insider row: INS
    assert window._active == "Insiders"
    window._top.search._commands["EVT: go to Events"]()
    assert window._active == "Events"


def test_a_failed_lookup_clears_the_companies_shown_before(events_app):
    from test_gui_smoke import wait_for
    app, window = events_app
    page = window.show_page("Events")
    page._service._today = lambda: TODAY
    page._service._watchlist = list
    why = "the Markets watchlist is empty: add symbols on Markets"
    stacks = ((page._next_stack, page._next, page._next_empty),
              (page._table_stack, page._table, page._table_empty))
    page.show_ticker("MSFT")
    wait_for(app, lambda: page.timeline is not None)
    before = page.table_rows(), page.next_rows(), page.stored_text()
    assert before[0] and all(stack.currentWidget() is full for stack, full, _empty in stacks)

    page._scope.select.set_current("Markets watchlist")
    wait_for(app, lambda: page._header._status.full_text() == why)
    assert page.timeline is None and page.shown == []
    page.set_categories(["Insiders"])                         # nothing to filter
    page.set_categories(DEFAULT_CATEGORIES)
    for stack, _full, empty in stacks:
        assert stack.currentWidget() is empty
        assert (empty._title.text(), empty._body.text()) == ("Couldn't show the events", why)
    assert page.stored_text() == "Show reads the store; what's missing is named here."
    assert [card.subtitle.full_text() for card in (page._next_card, page._table_card)] == ["", ""]

    # Back to the companies entered: they show again without pressing Show.
    page._scope.select.set_current("Companies entered")
    wait_for(app, lambda: page.timeline is not None)
    assert (page.table_rows(), page.next_rows(), page.stored_text()) == before
    assert all(stack.currentWidget() is full for stack, full, _empty in stacks)
    # A superseded lookup's failure changes nothing.
    page._on_failed(page._token - 1, ValueError(why))
    assert page.timeline is not None and page._table_stack.currentWidget() is page._table

    # The reason doesn't stay when a later company has nothing ahead.
    page._scope.select.set_current("Markets watchlist")
    wait_for(app, lambda: page.timeline is None)
    page.show_ticker("AAPL")
    wait_for(app, lambda: page.timeline is not None)
    assert page._next_empty._title.text() == "Nothing ahead stored"
