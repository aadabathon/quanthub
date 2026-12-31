"""ERb (D167): the next release, the collector's expiries, the service, the
command and the Earnings page (Ctrl+K ER).

The data are staged: synthetic chains from ``earnings_fixtures`` (a known
5% release over 25% ordinary vol), synthetic closes, FA1's quarterly
statements from synthetic facts, and filings shaped like MSFT's recorded
results 8-Ks (after the close).
"""

import json
import math
from datetime import date, datetime, time, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from earnings_fixtures import MONDAY_CLOSE, NY, S, V, calendar_filer, world_chain
from quant_hub.data.company_events import AFTER_CLOSE, BEFORE_OPEN, CLOSED, DURING
from quant_hub.data.dividends import DividendRecord
from quant_hub.data.earnings import (
    collection_days,
    filing_link,
    next_release,
    reacting_session,
    releases,
    sessions,
)
from quant_hub.data.filings import Filing
from quant_hub.data.options import ChainRequest, select_expiries
from quant_hub.data.types import PriceBasis
from quant_hub.services.chain_collector import VARIANCE_REQUEST, ChainCollector
from quant_hub.services.earnings import (
    NO_CHAIN,
    NO_INDEX,
    NO_STATEMENTS,
    PAST_CHAIN,
    EarningsService,
    parse_announced,
)
from quant_hub.services.option_chains import ChainService
from quant_hub.storage.bar_store import StorageError, StoredSeriesSummary
from quant_hub.storage.chain_store import ChainStore

TODAY = date(2027, 1, 14)
NOW = datetime(2027, 1, 14, 16, 0, tzinfo=NY)
UTC = ZoneInfo("UTC")


def results(day: date, accession: str, clock: time = time(16, 5)) -> Filing:
    accepted = datetime.combine(day, clock, NY).astimezone(UTC)
    return Filing(accession=accession, form="8-K", filed=day.isoformat(),
                  accepted=accepted.isoformat().replace("+00:00", "Z"), items="2.02,9.01")


# Wednesday releases after the close, as MSFT's are: the year-ago one sets
# the estimate (2027-01-27), and November's is priced from Monday's chain.
FILINGS = (results(date(2026, 1, 28), "0000789019-26-000001"),
           results(date(2026, 4, 29), "0000789019-26-000002"),
           results(date(2026, 7, 29), "0000789019-26-000003"),
           results(date(2026, 11, 18), "0000789019-26-000004"))
NEXT = (date(2027, 2, 5), date(2027, 2, 12))        # today's chain's expiries


# ------------------------------------------------------- the next release

def test_the_reacting_session_by_label():
    wednesday, saturday = date(2026, 12, 16), date(2026, 12, 19)
    assert reacting_session(wednesday, AFTER_CLOSE) == date(2026, 12, 17)
    assert reacting_session(wednesday, BEFORE_OPEN) == wednesday
    assert reacting_session(wednesday, DURING) == wednesday
    assert reacting_session(saturday, BEFORE_OPEN) == date(2026, 12, 21)
    assert reacting_session(saturday, CLOSED) == date(2026, 12, 21)
    with pytest.raises(ValueError):
        reacting_session(wednesday, "at lunch")


def test_the_next_release_is_estimated_with_its_session_and_margin():
    upcoming = next_release(releases(FILINGS), TODAY)
    assert upcoming.estimated and upcoming.day == date(2027, 1, 27)
    assert upcoming.label == AFTER_CLOSE and upcoming.reacting == date(2027, 1, 28)
    assert upcoming.margin and upcoming.earliest == date(2027, 2, 4)
    # Collected: the first expiry on or after the reaction, a week on, the
    # margin's session (the same day) and a week past it.
    assert collection_days(upcoming) == (date(2027, 1, 28), date(2027, 2, 4),
                                         date(2027, 2, 11))
    assert next_release(releases(FILINGS[3:]), TODAY) is None     # no release a year back


def test_a_typed_date_is_used_as_given():
    typed = next_release(releases(FILINGS), TODAY, (date(2027, 1, 26), BEFORE_OPEN))
    assert not typed.estimated and not typed.margin
    assert typed.reacting == typed.earliest == date(2027, 1, 26)
    assert parse_announced({"date": "2026-12-15", "session": BEFORE_OPEN}) == (
        date(2026, 12, 15), BEFORE_OPEN)
    for bad in ({"date": "15/12/2026", "session": BEFORE_OPEN},
                {"date": "2026-12-15", "session": "noon"}, "2026-12-15", None):
        assert parse_announced(bad) is None


def test_a_typed_date_gives_way_once_its_release_is_out():
    typed = (date(2027, 1, 27), AFTER_CLOSE)
    # The day after, with the filing index not fetched since: still the date typed.
    assert next_release(releases(FILINGS), date(2027, 1, 28), typed).day == date(2027, 1, 27)
    # Its 8-K is stored: the next release is April's, estimated.
    out = releases((*FILINGS, results(date(2027, 1, 27), "0000789019-27-000001")))
    after = next_release(out, date(2027, 4, 20), typed)
    assert after.estimated and after.day == date(2027, 4, 28)
    # No 8-K seen, and more than a week past: the date was wrong, or the index is old.
    stale = next_release(releases(FILINGS), date(2027, 4, 20), typed)
    assert stale.estimated and stale.day == date(2027, 4, 28)


def test_the_collector_goes_on_while_a_late_release_may_still_come(chains):
    # Two days past the estimate (Jan 27) with no 8-K seen: the page still shows it.
    def dtes(announced):
        return EarningsService(
            fundamentals(), Workstation({}), chains, today=lambda: date(2027, 1, 29),
            announced=lambda: announced,
            now=lambda: datetime(2027, 1, 29, 10, 15, tzinfo=NY)).collection_dtes("MSFT")
    assert dtes({}) == (5.7396, 12.7396)                # Feb 4's and Feb 11's closes
    # A typed date that has passed isn't late: its release is out.
    assert dtes({"MSFT": {"date": "2027-01-27", "session": AFTER_CLOSE}}) == ()


def test_the_collector_goes_on_after_a_typed_release(chains):
    out = (*FILINGS, results(date(2027, 1, 27), "0000789019-27-000001"))
    made = {typed: EarningsService(
        fundamentals(filings=out), Workstation({}), chains, today=lambda: date(2027, 4, 20),
        announced=lambda typed=typed: {"MSFT": {"date": "2027-01-27", "session": AFTER_CLOSE}}
        if typed else {}, now=lambda: datetime(2027, 4, 20, 10, 15, tzinfo=NY))
        for typed in (True, False)}
    assert len(made[False].collection_dtes("MSFT")) == 3
    assert made[True].collection_dtes("MSFT") == made[False].collection_dtes("MSFT")


def test_a_releases_edgar_link():
    assert filing_link(789019, "0000789019-26-000004") == (
        "https://www.sec.gov/Archives/edgar/data/789019/000078901926000004/"
        "0000789019-26-000004-index.htm")
    assert filing_link(None, "x") == "" and filing_link(1, "") == ""


def test_after_dtes_add_the_first_listed_expiry_that_far_out():
    listed = [3.0, 6.0, 9.0, 14.0, 21.0, 30.0, 63.0]
    plain = ChainRequest(target_dtes=(30,))
    assert select_expiries(listed, plain) == [30.0]
    after = ChainRequest(target_dtes=(30,), after_dtes=(6.5, 13.5, 70.0))
    assert select_expiries(listed, after) == [9.0, 14.0, 30.0]   # nothing past 63
    with pytest.raises(ValueError):
        ChainRequest(after_dtes=(0.0,))


# ------------------------------------------------------------- the service

def closes(seed: int, base: float, jump_day: date | None = None) -> pd.Series:
    days = pd.bdate_range("2025-11-01", "2027-01-14")
    rng = np.random.default_rng(seed)
    moves = rng.normal(0, 0.01, len(days))
    if jump_day is not None:
        moves[days.get_loc(pd.Timestamp(jump_day))] = 0.06
    return pd.Series(base * np.exp(np.cumsum(moves)), index=days)


class Workstation:
    """Stored daily closes: the stock adjusted and traded, SPY traded."""

    def __init__(self, series: dict):
        self._series = series

    def stored_series(self, _bar_size):
        return [StoredSeriesSummary(symbol, "massive", "1 day", len(s), s.index[0], s.index[-1],
                                    basis) for (symbol, basis), s in self._series.items()]

    def history(self, summary, _window):
        return SimpleNamespace(closes=self._series[(summary.symbol, summary.basis)])


def fundamentals(identity: str = "me@example.com", filings=FILINGS, statements=True):
    def index(identifier, refresh=False):
        if not filings or identifier not in ("MSFT", "789019"):
            raise ValueError(f"{identifier} isn't in the stored SEC ticker map")
        return SimpleNamespace(cik=789019, ticker="MSFT", filings=tuple(filings),
                               profile=SimpleNamespace(name="MICROSOFT CORP"))

    def facts(identifier, refresh=False, quarters=40):
        if not statements:
            raise ValueError("no facts stored")
        return SimpleNamespace(quarterly=calendar_filer())
    return SimpleNamespace(has_identity=bool(identity), filings=index, statements=facts)


@pytest.fixture
def chains():
    store = ChainStore(":memory:")
    # Before the November release: Monday's close, its world reacting Thursday.
    store.save(world_chain(MONDAY_CLOSE, (date(2026, 11, 20), date(2026, 11, 27)),
                           date(2026, 11, 19), symbol="MSFT"))
    # Today: the next release (Jan 27, after the close) reacts Jan 28.
    store.save(world_chain(NOW, NEXT, date(2027, 1, 28), symbol="MSFT"))
    yield ChainService([], store)
    store.close()


def service(chains, announced=None, corporate=None, **kw):
    stock = closes(1, 400.0, jump_day=date(2026, 11, 19))
    series = {("MSFT", PriceBasis.ADJUSTED): stock, ("MSFT", PriceBasis.TRADED): stock * 1.01,
              ("SPY", PriceBasis.TRADED): closes(2, 600.0)}
    return EarningsService(fundamentals(**kw), Workstation(series), chains, corporate,
                           announced=(announced if callable(announced)
                                      else lambda: announced or {}), today=lambda: TODAY,
                           now=lambda: NOW)


def test_the_service_reads_releases_reactions_quarters_and_priced_moves(chains):
    dividends = (DividendRecord("d", date(2027, 2, 11), 0.91, 0.91),)
    view = service(chains, corporate=SimpleNamespace(stored=lambda _t: (dividends, None))).load(
        "msft")
    assert view.company == "MSFT" and view.name == "MICROSOFT CORP" and view.cik == 789019
    assert [r.release.seen for r in view.rows] == [date(2026, 11, 18), date(2026, 7, 29),
                                                   date(2026, 4, 29), date(2026, 1, 28)]
    november = view.rows[0]
    assert november.reaction.stock == pytest.approx(0.06)                 # adjusted closes
    assert november.quarter.period.label == "Q3 FY2026"
    assert november.quarter.revenue_change == pytest.approx(0.2)
    assert november.priced.move == pytest.approx(np.sqrt(S**2 + V), rel=3e-3)
    assert november.snapshot.at == MONDAY_CLOSE
    assert view.rows[1].priced is None and view.rows[1].note == PAST_CHAIN
    assert view.history.count == 4
    assert view.priced_against_moved.count == 1
    assert "closes from MASSIVE, adjusted" in view.closes_note
    nxt = view.next
    assert nxt.release.estimated and nxt.release.earliest == date(2027, 2, 4)
    assert nxt.priced.move == pytest.approx(np.sqrt(S**2 + V), rel=3e-3)
    assert (nxt.priced.first.expiry, nxt.priced.second.expiry) == NEXT
    assert nxt.snapshot.at == NOW and nxt.ex_dividend == date(2027, 2, 11)
    assert view.gaps == ()


def test_a_typed_date_moves_the_first_expiry_up(chains):
    typed = {"MSFT": {"date": "2027-01-27", "session": AFTER_CLOSE}}
    nxt = service(chains, announced=typed).load("MSFT").next
    assert not nxt.release.estimated and nxt.release.earliest == date(2027, 1, 28)
    assert nxt.priced.first.expiry == NEXT[0]


def test_a_chain_from_before_the_last_release_prices_two_so_none_is_shown():
    # Monday Nov 16's chain is the newest: its February expiries hold November's
    # 5% release and January's, so they'd read as one of 5% x sqrt(2) = 7.1%.
    store = ChainStore(":memory:")
    both = {day: V * sessions(MONDAY_CLOSE, day) + 2 * S**2 for day in NEXT}
    store.save(world_chain(MONDAY_CLOSE, NEXT, date(2027, 1, 28), totals=both, symbol="MSFT"))
    made = service(ChainService([], store))
    view = made.load("MSFT")
    assert view.next.priced is None
    assert view.next.note == ("the newest chain is from before the last release (2026-11-18), so "
                              "it prices that one too: fetch a newer chain")
    # One taken after it prices January's alone.
    later = datetime(2026, 11, 19, 16, 0, tzinfo=NY)
    store.save(world_chain(later, NEXT, date(2027, 1, 28), symbol="MSFT"))
    assert made.load("MSFT").next.priced.move == pytest.approx(math.hypot(S, V**0.5), abs=2e-3)
    store.close()


def test_which_chains_are_after_the_next_release():
    def view(at, today, expiries, reaction, announced=None):
        store = ChainStore(":memory:")
        store.save(world_chain(at, expiries, reaction, symbol="MSFT"))
        made = EarningsService(fundamentals(), Workstation({}), ChainService([], store),
                               announced=lambda: announced or {}, today=lambda: today)
        found = made.load("MSFT").next
        store.close()
        return found

    after = "the newest chain is after the release"
    # Two days past the estimate with no 8-K seen, the release may still come:
    # the chain prices it.
    late = view(datetime(2027, 1, 29, 16, 0, tzinfo=NY), date(2027, 1, 30), NEXT, date(2027, 2, 4))
    assert late.release.estimated and late.note == ""
    assert late.priced.move == pytest.approx(math.hypot(S, V**0.5), abs=2e-3)
    # A typed date, after the close: the next morning's 10:15 chain is after it,
    # and the close's before.
    typed = {"MSFT": {"date": "2027-01-27", "session": AFTER_CLOSE}}
    weeklies = (date(2027, 1, 29), date(2027, 2, 5))
    morning = view(datetime(2027, 1, 28, 10, 15, tzinfo=NY), date(2027, 1, 28), weeklies,
                   date(2028, 1, 3), typed)
    assert morning.priced is None and morning.note == after
    before = view(datetime(2027, 1, 27, 16, 0, tzinfo=NY), date(2027, 1, 28), weeklies,
                  date(2027, 1, 28), typed)
    assert before.note == "" and before.priced.move == pytest.approx(
        math.hypot(S, V**0.5), abs=2e-3)
    # During the session, at an hour not known: that morning's chain may be before it.
    typed["MSFT"]["session"] = DURING
    during = view(datetime(2027, 1, 27, 10, 15, tzinfo=NY), date(2027, 1, 27), weeklies,
                  date(2027, 1, 27), typed)
    assert during.note == "" and during.priced is not None


def test_whats_missing_is_named_with_its_fetch():
    empty = ChainService([], ChainStore(":memory:"))
    no_index = EarningsService(fundamentals(identity="", filings=()), Workstation({}), empty)
    view = no_index.load("MSFT")
    assert view.rows == () and view.gaps == (NO_INDEX + " (needs [sec] identity)",)
    bare = EarningsService(fundamentals(statements=False), Workstation({}), empty,
                           today=lambda: TODAY, now=lambda: NOW)
    view = bare.load("MSFT")
    assert "no stored daily closes for MSFT: sync them on the Regression page" in view.gaps
    assert NO_STATEMENTS in view.gaps and NO_CHAIN in view.gaps
    assert all(r.reaction.stock is None for r in view.rows)
    assert view.next.note == NO_CHAIN and view.next.priced is None
    with pytest.raises(ValueError, match="ticker or CIK"):
        bare.load("  ")


def test_fetch_plans_the_index_then_the_facts(chains):
    steps = service(chains).plan("MSFT")
    assert [s.label for s in steps] == ["MSFT: filing index", "MSFT: statements"]
    assert steps[0].run().note == "MSFT: 4 filings stored, 4 results releases"
    assert steps[1].run().note == "MSFT: 8 quarters of statements"
    with pytest.raises(ValueError, match="identity"):
        service(chains, identity="").plan("MSFT")


def test_the_collectors_expiries_for_a_release_within_three_weeks(chains):
    earnings = service(chains)
    # Jan 28, Feb 4 and Feb 11 at 16:00, as days from now less half a day.
    assert earnings.collection_dtes("MSFT") == (13.5, 20.5, 27.5)
    assert earnings.collection_dtes("AAPL") == ()                # nothing stored for it
    far = EarningsService(fundamentals(), Workstation({}), chains,
                          today=lambda: date(2027, 1, 4), now=lambda: NOW)
    assert far.collection_dtes("MSFT") == ()                     # 23 days out


def test_the_collector_asks_for_them_and_never_fails_on_them():
    asked = []

    class Chains:
        source_names = ["ibkr"]

        def get_chain(self, symbol, source, request):
            asked.append(request)
            raise RuntimeError("not connected")

    collector = ChainCollector(Chains(), ChainStore(":memory:"), ["MSFT", "SPY"],
                               targets=lambda s: (6.5, 13.5) if s == "MSFT" else ())
    collector.collect("MSFT")
    collector.collect("SPY")
    assert asked[0].after_dtes == (6.5, 13.5) and asked[0].k_range_sd == (-6.0, 3.0)
    assert asked[1] == VARIANCE_REQUEST

    def broken(_symbol):
        raise ValueError("no index")
    assert ChainCollector(Chains(), ChainStore(":memory:"), ["MSFT"],
                          targets=broken).request("MSFT") == VARIANCE_REQUEST


def test_fetch_the_releases_chain_asks_ibkr_for_the_release_expiries(chains):
    earnings = service(chains)
    assert not earnings.can_fetch_chain
    with pytest.raises(ValueError, match="IBKR is off"):
        earnings.fetch_chain("MSFT")
    asked = []
    chains._sources["ibkr"] = SimpleNamespace(
        name="ibkr", get_chain=lambda symbol, request: asked.append(request) or world_chain(
            NOW + timedelta(minutes=5), NEXT, date(2027, 1, 28), symbol="MSFT"))
    assert earnings.can_fetch_chain
    message = earnings.fetch_chain("MSFT")
    assert message.startswith("MSFT: chain saved as snapshot #3") and "2 expiries" in message
    assert asked[0].after_dtes == (13.5, 20.5, 27.5)


# ------------------------------------------------------------- the command

def test_the_command_prints_text_and_json(chains, monkeypatch, capsys):
    from quant_hub import earnings as cli
    view = service(chains).load("MSFT")
    text = cli.text(view)
    assert text.startswith("MSFT · MICROSOFT CORP\n  Next release: Wed 2027-01-27, after the "
                           "close (estimated); Thu Jan 28 reacts")
    assert "  Priced: ±5.2% for the reaction day (model-free reading" in text
    assert "    2026-11-18  after the close" in text and "priced  ±5.2%" in text
    doc = json.loads(json.dumps(cli.to_dict(view)))
    assert doc["next"]["priced"]["reading"] == "model-free"
    assert "    The fill: " in text and "of the two expiries' variance is past the last" in text
    assert all(0 <= s < 0.05 for s in doc["next"]["priced"]["fill_shares"])
    assert doc["releases"][0]["log_move"] == pytest.approx(0.06)
    assert doc["history"]["releases"] == 4
    core = SimpleNamespace(earnings=service(chains),
                           state_store=SimpleNamespace(load=lambda _k: {"symbols": ["MSFT"]}),
                           shutdown=lambda: None)
    monkeypatch.setattr(cli, "build_core", lambda: core)
    assert cli.main(["--watchlist", "--json", "--releases", "1"]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed[0]["company"] == "MSFT" and len(printed[0]["releases"]) == 1
    assert cli.main([]) == 1
    assert "nothing to show: enter a ticker or CIK" in capsys.readouterr().err


# ---------------------------------------------------------------- the page

@pytest.fixture
def earnings_app(tmp_path):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from quant_hub.app import create_app
    from quant_hub.config import AppConfig
    app, window = create_app(AppConfig(db_path=tmp_path / "market_data.db"), argv=["test"])
    window.show()
    yield app, window
    from test_gui_smoke import _close
    _close(app, window)


def test_er_shows_the_next_release_the_releases_and_the_history(earnings_app, chains):
    from test_gui_smoke import wait_for
    app, window = earnings_app
    page = window.show_page("Earnings")
    assert "Fetch the release's chain needs IBKR" in page._settings_note._text.text() or \
        window._core.config.ibkr_enabled
    # The page's typed dates reach the service through the state store, as core wires them.
    page._service = service(chains, announced=lambda: window._core.state_store.load(
        "earnings").get("announced") or {})
    page._identifier.set_text("MSFT")
    page.show()
    wait_for(app, lambda: page.view is not None)
    rows = page.table_rows()
    assert rows[0][:3] == ["2026-11-18 Wed", "after close", "Q3 FY2026"]
    assert rows[0][5] == "+6.2%" and rows[0][7] == "±5.2%"
    assert rows[1][7] == "—"
    nxt = dict(page.next_rows())
    assert nxt["Date"].startswith("Wed Jan 27, 2027, after the close; Thu Jan 28 reacts")
    assert nxt["Priced"].startswith("±5.2% (quotes' band") or nxt["Priced"].startswith("±5.2%")
    assert "Straddle" in nxt and "Ex-dividend" not in nxt
    assert nxt["Fill"].endswith("of the two expiries' variance is past the last quotes, "
                                "filled at their implied vol")
    history = dict(page.history_rows())
    assert history["Releases measured"] == "4"
    assert history["Priced against moved (1)"].startswith("±5.2% against")
    assert page.stored_text().startswith("MSFT closes from MASSIVE, adjusted")
    opened = []
    page._open_url = opened.append
    page.open_row(0)
    assert opened == [filing_link(789019, "0000789019-26-000004")]
    # A typed date is kept with the page, for the collector too.
    page._announced_day.set_text("2027-01-27")
    page.use_date()
    wait_for(app, lambda: page.view is not None and not page.view.next.release.estimated)
    saved = window._core.state_store.load("earnings")
    assert saved["announced"]["MSFT"] == {"date": "2027-01-27", "session": AFTER_CLOSE}
    window._top.search._commands["ER: go to Earnings"]()
    assert window._active == "Earnings"
    window._top.search._commands["ERN: go to Earnings"]()
    assert window._active == "Earnings"


def test_a_typed_date_stays_with_its_company(earnings_app, chains):
    from test_gui_smoke import wait_for
    app, window = earnings_app
    page = window.show_page("Earnings")
    page._service = service(chains, announced=lambda: page._announced)
    page._announced = {"MSFT": {"date": "2027-01-26", "session": BEFORE_OPEN}}

    def show(ticker):
        page._identifier.set_text(ticker)
        page.show()
        wait_for(app, lambda: page.view is not None and page.view.company == ticker)
        return page._announced_day.text(), page._announced_session.current()

    assert show("MSFT") == ("2027-01-26", BEFORE_OPEN)
    assert show("AAPL") == ("", AFTER_CLOSE)            # "Use the date" would save MSFT's
    assert show("MSFT") == ("2027-01-26", BEFORE_OPEN)
    # AAPL entered and not shown yet: the date typed is AAPL's.
    page._identifier.set_text("AAPL")
    page._announced_day.set_text("2027-01-28")
    page.use_date()
    assert page._announced == {"MSFT": {"date": "2027-01-26", "session": BEFORE_OPEN},
                               "AAPL": {"date": "2027-01-28", "session": BEFORE_OPEN}}


LOCKED = "fundamentals read failed: database is locked"


def failing_for(made, *tickers):
    """``made``, with its load failing for ``tickers`` until they're taken
    out of the set returned."""
    failing, load = set(tickers), made.load

    def maybe(identifier):
        if identifier in failing:
            raise StorageError(LOCKED)
        return load(identifier)
    made.load = maybe
    return failing


def test_a_failed_lookup_clears_the_company_shown_before(earnings_app, chains):
    from test_gui_smoke import wait_for
    app, window = earnings_app
    page = window.show_page("Earnings")
    page._service = service(chains)
    failing_for(page._service, "AAPL")
    stacks = ((page._next_stack, page._next, page._next_empty),
              (page._chart_stack, page._chart, page._chart_empty),
              (page._table_stack, page._table, page._table_empty))
    cards = (page._next_card, page._chart_card, page._table_card, page._history_card)
    page.show_ticker("MSFT")
    wait_for(app, lambda: page.view is not None)
    before = page.table_rows(), page.next_rows(), page.history_rows(), page.stored_text()
    assert all(stack.currentWidget() is full for stack, full, _empty in stacks)

    page.show_ticker("AAPL")
    wait_for(app, lambda: page._header._status.full_text() == LOCKED)
    assert page.view is None
    for stack, _full, empty in stacks:
        assert stack.currentWidget() is empty
        assert (empty._title.text(), empty._body.text()) == ("Couldn't show the earnings", LOCKED)
    assert page.history_rows() == [] and "MSFT" not in page.stored_text()
    assert [card.subtitle.full_text() for card in cards] == [""] * 4
    opened = []
    page._open_url = opened.append
    page.open_row(0)
    assert opened == []

    page.show_ticker("MSFT")
    wait_for(app, lambda: page.view is not None)
    assert (page.table_rows(), page.next_rows(), page.history_rows(),
            page.stored_text()) == before
    assert all(stack.currentWidget() is full for stack, full, _empty in stacks)
    # A superseded lookup's failure changes nothing.
    page._on_failed(page._token - 1, "AAPL", StorageError(LOCKED))
    assert page.view is not None and page._table_stack.currentWidget() is page._table


def test_a_failure_isnt_the_reason_a_later_company_has_no_reactions(earnings_app, chains):
    from test_gui_smoke import wait_for
    app, window = earnings_app
    page = window.show_page("Earnings")
    page._service = service(chains)
    failing_for(page._service, "MSFT")
    page.show_ticker("MSFT")
    wait_for(app, lambda: page._chart_empty._body.text() == LOCKED)
    page.show_ticker("AAPL")                                  # nothing stored for it
    wait_for(app, lambda: page.view is not None)
    assert page._chart_empty._title.text() == "No reactions yet"


def test_a_typed_date_doesnt_cross_a_failed_lookup(earnings_app, chains):
    from test_gui_smoke import wait_for
    app, window = earnings_app
    page = window.show_page("Earnings")
    page._service = service(chains, announced=lambda: page._announced)
    msft = {"date": "2027-01-26", "session": BEFORE_OPEN}
    page._announced = {"MSFT": msft}
    failing = failing_for(page._service, "AAPL")

    def box():
        return page._announced_day.text(), page._announced_session.current()

    def show(ticker):
        page.show_ticker(ticker)
        wait_for(app, lambda: (page._header._status.full_text() == LOCKED if ticker in failing
                               else page.view is not None and page.view.company == ticker))
        return box()

    assert show("MSFT") == ("2027-01-26", BEFORE_OPEN)
    assert show("AAPL") == ("", AFTER_CLOSE)            # failed: the box isn't MSFT's now
    page.use_date()
    assert page._announced == {"MSFT": msft}
    failing.clear()
    assert show("AAPL") == ("", AFTER_CLOSE)
    page.use_date()
    assert page._announced == {"MSFT": msft}
    assert show("MSFT") == ("2027-01-26", BEFORE_OPEN)
    # The same company failing keeps what's typed.
    page._announced_day.set_text("2027-01-28")
    failing.add("MSFT")
    assert show("MSFT") == ("2027-01-28", BEFORE_OPEN)
    failing.clear()
    assert show("MSFT") == ("2027-01-28", BEFORE_OPEN)


def test_a_typed_date_that_isnt_one_says_so(earnings_app):
    app, window = earnings_app
    page = window.show_page("Earnings")
    page._identifier.set_text("MSFT")
    page._announced_day.set_text("Jan 27")
    page.use_date()
    assert "Not a date: Jan 27 (YYYY-MM-DD)" in page._header._status.full_text()
