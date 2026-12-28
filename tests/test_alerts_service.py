"""Alerts kept, checked and answered: the store, the service, the command,
the daily run's step and ``desk status`` (AL, D184, D187). The checks'
own math is in ``test_alerts.py``.

Massive is a stand-in with a clock and a price per session, so a test says
which day it is and what can be fetched."""

import json
import sqlite3
from datetime import date, datetime, time, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from desk_fixtures import NoIdeas, NoPositioning
from quant_hub import alerts as cli
from quant_hub.alerts import run_lines, text_alert
from quant_hub.data.alerts import ENDED, MET, WATCHING, Alert, Event, Progress, parse
from quant_hub.data.dividends import DividendRecord
from quant_hub.data.market_summary import DayRow, Split, TickerInfo
from quant_hub.data.trading_calendar import trading_days
from quant_hub.providers.massive import MassiveError, MassiveUnreachable
from quant_hub.services import desk_report
from quant_hub.services.alerts import CATCH_UP, AlertService, AlreadyMet
from quant_hub.services.market_summary import NEW_YORK, MarketSummaryService
from quant_hub.services.notify import Notifier
from quant_hub.storage.alerts_store import AlertStore
from quant_hub.storage.bar_store import StorageError
from quant_hub.storage.corporate_store import CorporateStore
from quant_hub.storage.market_store import MarketStore
from quant_hub.storage.schema import SCHEMA_VERSION, prepare_store
from quant_hub.storage.state_store import ViewStateStore
from test_notify import Windows

# Two ordinary weeks: Monday 2 November 2026 to Friday the 13th.
D = trading_days(date(2026, 11, 2), date(2026, 11, 13))
FRIDAY = date(2026, 10, 30)


class Massive:
    """Closes per ticker and day; ``fails`` maps a day, or "splits", to an
    error; a day in ``empty`` has no rows."""

    def __init__(self):
        self.closes: dict[str, dict[date, float]] = {}
        self.fails: dict = {}
        self.empty: set[date] = set()
        self.listed_splits: list[Split] = []
        self.calls: list = []

    def set(self, ticker, start, *closes):
        for day, close in zip(trading_days(start, start + timedelta(days=99)), closes):
            self.closes.setdefault(ticker, {})[day] = close

    def market_summary(self, day):
        self.calls.append(day)
        if day in self.fails:
            raise self.fails[day]
        if day in self.empty:
            return []
        rows = [DayRow(t, c[day], c[day] * 1.01, c[day] * 0.99, c[day], 1e6)
                for t, c in self.closes.items() if c.get(day)]
        return [*rows, DayRow("SPY", 600.0, 606.0, 594.0, 600.0, 1e6)]

    def splits(self, since):
        self.calls.append("splits")
        if "splits" in self.fails:
            raise self.fails["splits"]
        return [s for s in self.listed_splits if s.executed >= since]


class Desk:
    """The service over in-memory stores, with a clock to move."""

    def __init__(self, db=":memory:", key=True):
        self.massive = Massive()
        self.massive.set("MSFT", FRIDAY, 410, 408, 405, 402, 398, 395, 396, 399, 404, 401, 397)
        self.time = datetime.combine(FRIDAY, time(21, 0), NEW_YORK)
        self.store, self.market_store = AlertStore(db), MarketStore(db)
        self.corporate = CorporateStore(db)
        self.market = MarketSummaryService(self.market_store, self.massive if key else None,
                                           now=lambda: self.time)
        self.alerts = AlertService(self.store, self.market, self.market_store, self.corporate,
                                   now=lambda: self.time)

    def at(self, day, hour=7, minute=0):
        self.time = datetime.combine(day, time(hour, minute), NEW_YORK)
        return self

    def morning_after(self, session):
        """7 AM on the day after ``session``."""
        return self.at(session + timedelta(days=1))

    def check(self):
        self.massive.calls.clear()
        return self.alerts.check()

    def view(self, number=1, ended=True):
        (view,) = [v for v in self.alerts.board(ended) if v.alert.id == number]
        return view

    def list_tickers(self, *infos):
        at = self.time.replace(tzinfo=None, microsecond=0)
        self.market_store.save_tickers("massive", infos, at)
        self.market_store.finish_tickers("massive", at, at)


@pytest.fixture
def desk():
    return Desk()


# --------------------------------------------------------------- the check
def test_an_alert_is_met_once_dated_by_its_session_and_ends_with_your_answer(desk):
    alert = desk.alerts.add("MSFT close <= 400", "below here I was wrong", "sell half")
    assert alert.id == 1 and desk.view().status == WATCHING
    for session in D[:3]:
        assert desk.morning_after(session).check().met == ()
    ((found, event),) = desk.morning_after(D[3]).check().met
    assert found.id == 1 and (event.day, event.close) == (D[3], 398.0)
    assert event.found_at == desk.time.replace(tzinfo=None)
    assert desk.view().status == MET and desk.view().alert.why == "below here I was wrong"
    # Still below, and checked again: one event, and it waits for you.
    assert desk.morning_after(D[4]).check().met == ()
    assert len(desk.view().events) == 1 and desk.view().status == MET
    with pytest.raises(ValueError, match="say why in a line"):
        desk.alerts.answer(1, "kept")
    assert desk.alerts.answer(1, "kept", "the results are Tuesday") == 1
    assert desk.view().status == ENDED and desk.alerts.board() == []
    (kept,) = desk.view().events
    assert (kept.answer, kept.answer_why) == ("kept", "the results are Tuesday")
    with pytest.raises(ValueError, match="nothing to answer"):
        desk.alerts.answer(1, "acted")


def test_one_alert_or_fifty_cost_the_same_two_requests(desk):
    desk.alerts.add("MSFT close <= 300", "why")
    desk.morning_after(D[0]).check()
    assert desk.massive.calls == ["splits", D[0]]
    for level in range(301, 350):
        desk.alerts.add(f"MSFT close <= {level}", "why")
    desk.morning_after(D[1]).check()
    assert desk.massive.calls == ["splits", D[1]]
    desk.check()
    assert desk.massive.calls == []                        # everything's stored
    assert {v.status for v in desk.alerts.board()} == {WATCHING}


def test_with_only_dates_set_or_nothing_nothing_is_fetched(desk):
    assert desk.check().views == () and desk.massive.calls == []
    desk.alerts.add("MSFT date 2026-11-04", "review it")
    assert desk.at(date(2026, 11, 3)).check().met == ()
    assert desk.at(date(2026, 11, 4), 6).view().status == "not checked"     # until the run
    ((_, event),) = desk.check().met
    assert event.day == date(2026, 11, 4) and event.close is None
    assert desk.massive.calls == [] and desk.view().status == MET
    desk.alerts.answer(1, "acted")
    assert desk.view().status == ENDED


def test_a_days_move_is_met_each_day_that_makes_it_until_you_end_it(desk):
    desk.massive.set("AAPL", FRIDAY, 200, 190, 191, 180, 181)
    desk.alerts.add("AAPL day <= -4%", "a fall this size is news")
    days = [e.day for s in D[:4] for _, e in desk.morning_after(s).check().met]
    assert days == [D[0], D[2]] and desk.view().status == MET
    assert desk.view().alert.state == WATCHING
    with pytest.raises(ValueError, match="answer it first"):
        desk.alerts.end(1)
    assert desk.alerts.answer(1, "dropped") == 2            # both days at once
    assert desk.view().status == WATCHING
    assert desk.alerts.end(1).ended == "by you"


def test_an_end_date_is_said_once_and_a_days_move_waits_for_its_answer(desk):
    desk.massive.set("AAPL", FRIDAY, 200, 190, 191)
    desk.alerts.add("MSFT close <= 300", "why", until=D[1])
    desk.alerts.add("AAPL day <= -4%", "why", until=D[1])
    assert desk.morning_after(D[0]).check().ended == ()
    checked = desk.morning_after(D[1]).check()
    assert [a.id for a in checked.ended] == [1] and desk.view(1).alert.ended == "end date"
    assert desk.view(2).alert.state == MET and desk.view(2).status == MET
    assert desk.morning_after(D[2]).check().ended == ()
    desk.alerts.answer(2, "acted")
    assert desk.view(2).status == ENDED


def test_a_split_moves_the_level_and_its_never_checked_on_an_old_split_list(desk):
    desk.massive.set("MSFT", FRIDAY, 410, 408, 101.5, 101, 99)
    desk.alerts.add("MSFT close <= 400", "why")
    desk.massive.listed_splits = [Split("MSFT", D[1], 1, 4)]
    desk.massive.fails["splits"] = MassiveError("HTTP 500", 500)
    checked = desk.morning_after(D[1]).check()
    assert checked.met == () and "the splits: HTTP 500" in checked.problems[0]
    view = desk.view()
    assert view.status == "not checked" and view.missed == (D[0], D[1])
    assert "HTTP 500" in view.why_missed
    desk.massive.fails.clear()
    assert desk.check().met == () and desk.view().status == WATCHING
    assert desk.view().level == pytest.approx(100.0)
    assert desk.view().distance == pytest.approx(100 / 101.5 - 1)
    ((_, event),) = desk.morning_after(D[3]).check().met
    assert event.day == D[3] and event.note.startswith("400 is 100.00 since the split")


def test_an_ex_date_is_said_when_the_dividend_is_stored(desk):
    desk.corporate.save_dividends("massive", "MSFT", [DividendRecord("x", D[3], 9.5, 9.5)],
                                  datetime(2026, 10, 1), date(2025, 1, 1))
    desk.alerts.add("MSFT close <= 400", "why")
    ((_, event),) = desk.morning_after(D[3]).check().met
    assert "the ex-date of a 9.50 USD dividend" in event.note
    assert event.level == 400.0                            # a dividend never moves the level


# -------------------------------------------------------------- never silent
def test_a_missed_run_shows_and_the_next_finds_what_daily_runs_would(desk):
    desk.alerts.add("MSFT close <= 400", "why")
    desk.morning_after(D[0]).check()
    desk.morning_after(D[4])                               # nothing ran for four sessions
    view = desk.view()
    assert view.status == "not checked" and view.missed == tuple(D[1:5])
    assert view.why_missed == "nothing has checked it since"
    ((_, event),) = desk.check().met
    assert event.day == D[3] and desk.massive.calls == ["splits", *D[1:5]]


def test_todays_session_isnt_missed_until_tomorrow(desk):
    desk.alerts.add("MSFT close <= 300", "why")
    desk.morning_after(D[0]).check()
    assert desk.at(D[1], 22).view().status == WATCHING      # closed, and not run yet
    assert desk.at(D[2], 6).view().status == "not checked"
    desk.at(D[1], 22).check()                               # by hand, the same evening
    assert desk.view().alert.progress.checked == D[1]


@pytest.mark.parametrize("error, requests", [
    (MassiveUnreachable("couldn't reach Massive: offline"), 2),
    (MassiveError("Massive returned HTTP 403", 403), 2),
])
def test_a_failed_fetch_is_a_problem_and_never_reads_as_watching(desk, error, requests):
    desk.alerts.add("MSFT close <= 400", "why")
    desk.massive.fails[D[0]] = error
    checked = desk.morning_after(D[1]).check()
    assert len(desk.massive.calls) == requests              # it stops there
    assert checked.met == () and str(error) in checked.problems[0]
    (view,) = checked.missed
    assert view.status == "not checked" and str(error) in view.why_missed


def test_an_unpublished_day_waits_and_an_unscheduled_closure_is_skipped(desk):
    desk.alerts.add("MSFT close <= 400", "why")
    desk.massive.empty = {D[0]}
    checked = desk.morning_after(D[0]).check()
    assert desk.view().why_missed == f"Massive has no rows for {D[0]} yet" and not checked.notes
    checked = desk.morning_after(D[1]).check()              # a later session has rows
    assert desk.view().status == WATCHING and desk.view().alert.progress.checked == D[1]
    assert "taken as no session, and skipped" in checked.notes[0]
    assert [e.day for _, e in desk.morning_after(D[3]).check().met] == [D[3]]


def test_a_ticker_that_stops_trading_is_not_checked_and_then_looks_gone(desk):
    desk.list_tickers(TickerInfo("MSFT", "Microsoft", "CS", "XNAS", 789))
    desk.alerts.add("MSFT close <= 400", "why")
    for day in D[1:]:
        desk.massive.closes["MSFT"].pop(day, None)
    desk.morning_after(D[1]).check()
    assert desk.view().status == "not checked"
    assert desk.view().why_missed == f"MSFT has no trades on {D[1]}"
    desk.morning_after(D[4]).check()
    assert D[4] in desk.view().missed and str(D[4]) in desk.view().why_missed
    desk.list_tickers(TickerInfo("MSFX", "Microsoft", "CS", "XNAS", 789))      # renamed
    desk.at(D[5], 21).check()
    assert "no trades in the 5 sessions to 2026-11-09: it may be delisted or renamed; its " \
           "company now lists MSFX" in desk.view().why_missed


def test_a_halt_ends_and_the_day_it_trades_again_is_checked(desk):
    desk.massive.closes["MSFT"].update({D[1]: None, D[2]: None})
    desk.alerts.add("MSFT close <= 400", "why")
    desk.morning_after(D[2]).check()
    assert desk.view().status == "not checked"
    assert [e.day for _, e in desk.morning_after(D[3]).check().met] == [D[3]]


def test_a_ticker_that_changes_hands_stops_its_alert(desk):
    desk.list_tickers(TickerInfo("MSFT", "Microsoft", "CS", "XNAS", 789))
    desk.alerts.add("MSFT close <= 400", "why")
    desk.list_tickers(TickerInfo("MSFT", "Some Other Company", "CS", "XNAS", 111))
    assert desk.morning_after(D[3]).check().met == ()
    view = desk.view()
    assert view.status == "not checked" and "Some Other Company, CIK 111" in view.why_missed


def test_without_a_key_prices_say_so_and_dates_work(desk):
    desk.alerts.add("MSFT close <= 400", "why")
    keyless = Desk(key=False)
    with pytest.raises(ValueError, match="Dates work without it"):
        keyless.alerts.add("MSFT close <= 400", "why")
    assert keyless.alerts.add("MSFT date 2026-11-04", "why").id == 1
    keyless.store.add(desk.store.alert(1))                  # set while there was a key
    checked = keyless.morning_after(D[0]).check()
    assert "[massive] key" in checked.problems[0]
    assert "[massive] key" in keyless.view(2).why_missed


def test_a_long_absence_catches_up_forty_sessions_a_run():
    desk = Desk()
    days = trading_days(FRIDAY, date(2027, 1, 29))          # 63 sessions
    desk.massive.set("MSFT", FRIDAY, *(400 + i % 7 for i in range(len(days))))
    desk.massive.closes["MSFT"][days[50]] = 390
    desk.alerts.add("MSFT close <= 395", "why")
    assert desk.morning_after(days[-1]).check().met == ()
    assert len(desk.massive.calls) == 1 + CATCH_UP
    assert desk.view().missed[0] == days[CATCH_UP + 1]
    assert [e.day for _, e in desk.check().met] == [days[50]]


def test_the_gaps_an_alert_doesnt_need_are_filled_so_movers_never_steps_over_one(desk):
    desk.alerts.add("MSFT date 2026-12-01", "why")
    desk.market.fetch_session(FRIDAY)
    desk.at(D[4], 21).alerts.add("MSFT close <= 300", "why")      # fetches only the newest
    assert desk.market_store.sessions("massive") == [FRIDAY, D[4]]
    desk.morning_after(D[4]).check()
    assert desk.market_store.sessions("massive") == [FRIDAY, *D[:5]]


# --------------------------------------------------------------- setting one
def test_setting_one_checks_the_ticker_the_reason_and_the_days(desk):
    with pytest.raises(ValueError, match="MSTF isn't in Massive's session of 2026-10-30"):
        desk.alerts.add("MSTF close <= 400", "a typo")
    with pytest.raises(ValueError, match="needs your reason"):
        desk.alerts.add("MSFT close <= 400", "  ")
    with pytest.raises(ValueError, match="after today"):
        desk.alerts.add("MSFT date 2026-10-30", "why")
    with pytest.raises(ValueError, match="the first session it can be met in is 2026-11-02"):
        desk.alerts.add("MSFT close <= 400", "why", until=date(2026, 11, 1))
    desk.alerts.add("MSFT close <= 400", "why")
    with pytest.raises(ValueError, match="alert #1 is the same"):
        desk.alerts.add("MSFT <= 400", "again")


def test_with_massive_down_it_uses_the_newest_stored_session_and_says_so(desk):
    desk.market.fetch_session(FRIDAY)
    desk.at(D[1], 21).massive.fails = {D[1]: MassiveUnreachable("offline"),
                                       "splits": MassiveUnreachable("offline")}
    said = []
    desk.alerts.add("MSFT close <= 400", "why", say=said.append)
    assert "Set against the session of 2026-10-30" in said[0]
    empty = Desk()
    empty.massive.fails = {FRIDAY: MassiveUnreachable("offline")}
    with pytest.raises(ValueError, match="no session is stored to check the ticker against"):
        empty.alerts.add("MSFT close <= 400", "why")


def test_met_already_asks_then_records_it_or_waits(desk):
    with pytest.raises(AlreadyMet, match="closed at 410.00 on 2026-10-30"):
        desk.alerts.add("MSFT close <= 420", "why")
    assert desk.alerts.board() == []
    desk.alerts.add("MSFT close <= 420", "why", if_met="record")
    (event,) = desk.view(1).unanswered
    assert (event.day, event.level, event.note) == (FRIDAY, 420.0, "met already when it was set")
    desk.alerts.add("MSFT close <= 409", "why")
    desk.alerts.add("MSFT touch >= 400", "why", if_met="wait")      # it's above already
    for session in D[:5]:
        desk.morning_after(session).check()
    # 398 closes on the other side on the 5th; the 9th's high is 399.96, the 10th's 402.99.
    assert not desk.view(3).alert.progress.waiting and desk.view(3).status == WATCHING
    desk.morning_after(D[5]).check()
    assert [e.day for _, e in desk.morning_after(D[6]).check().met] == [D[6]]


def test_a_changed_level_ends_the_old_alert_and_both_stay(desk):
    desk.alerts.add("MSFT close <= 400", "why")
    with pytest.raises(ValueError, match="is on MSFT, not SPY"):
        desk.alerts.add("SPY close <= 500", "why", replaces=1)
    moved = desk.alerts.add("MSFT close <= 380", "gave it room", replaces=1)
    assert moved.replaces == 1 and desk.view(1).alert.ended == "replaced"
    assert [v.alert.id for v in desk.alerts.board()] == [2]
    with pytest.raises(ValueError, match="has ended already"):
        desk.alerts.add("MSFT close <= 370", "why", replaces=1)
    with pytest.raises(ValueError, match="no alert #9"):
        desk.alerts.end(9)


# ----------------------------------------------------------------- the store
def test_a_check_that_lost_the_race_writes_nothing(tmp_path):
    store = AlertStore(tmp_path / "s.db")
    alert = Alert(parse("MSFT close <= 400"), datetime(2026, 10, 30, 21, 0), "why")
    number = store.add(alert)
    was = store.alert(number)
    event = Event(D[0], 400.0, 1, 1, 1, 1, found_at=datetime(2026, 11, 3, 7, 0))
    assert store.save_check(was, Progress(D[0], D[0]), [event]) == MET
    assert store.save_check(was, Progress(D[1], D[1]), [Event(D[1])]) == ""    # read before
    assert store.alert(number).progress.looked == D[0]
    assert [e.day for e in store.events()[number]] == [D[0]]
    with pytest.raises(StorageError, match="isn't being watched"):
        store.end(number, "by you", datetime(2026, 11, 3, 8, 0))
    store.close()


def test_version_24_gains_the_alert_tables_shaped_like_a_new_files(tmp_path):
    from test_schema import clock, seeded_store
    from test_schema import rows as sql_rows
    old, new = tmp_path / "old.db", tmp_path / "new.db"
    seeded_store(old, version=24)
    result = prepare_store(old, clock)
    assert (result.migrated_from, result.version) == (24, SCHEMA_VERSION)
    assert result.backup.is_file()
    prepare_store(new, clock)
    AlertStore(new).close()
    sql = ("SELECT type, name, sql FROM sqlite_master WHERE name IN ('alerts', 'alert_events') "
           "ORDER BY name")
    shapes = [sql_rows(p, sql) for p in (old, new)]
    assert shapes[0] == shapes[1] and len(shapes[0]) == 2
    with sqlite3.connect(old) as conn:
        assert conn.execute("SELECT COUNT(*) FROM alerts").fetchone() == (0,)


# --------------------------------------------------------------- the command
@pytest.fixture
def command(desk, monkeypatch, capsys):
    monkeypatch.setattr(cli, "build_core",
                        lambda: SimpleNamespace(alerts=desk.alerts, shutdown=lambda: None))

    def run(*args):
        code = cli.main(list(args))
        printed = capsys.readouterr()
        return code, printed.out, printed.err
    return run


def test_the_command_sets_lists_checks_and_answers(desk, command):
    assert "no alerts: set one with" in command("list")[1]
    code, out, _ = command("add", "MSFT close <= 400", "--why", "I was wrong", "--plan", "halve it")
    assert code == 0 and "alert #1 set: MSFT closes at or below 400" in out
    assert "first checked on 2026-11-02" in out and "the level is 2.4% below it" in out
    code, _, err = command("add", "MSFT close <= 420", "--why", "x")
    assert code == 1 and "--if-met wait" in err
    desk.morning_after(D[3])
    code, out, _ = command("list")
    assert "alert #1 MSFT not checked since it was set: 4 sessions; nothing has checked it since" in out
    code, out, _ = command("check")
    assert code == 0
    assert "alert #1 met: MSFT close <= 400: closed at 398.00 on 2026-11-05" in out
    code, out, _ = command("list", "--json")
    doc = json.loads(out)
    (alert,) = doc["alerts"]
    assert alert["status"] == "met" and alert["level_usd"] == 400 and alert["why"] == "I was wrong"
    assert alert["events"][0]["close_usd"] == 398 and "units" in doc
    assert command("answer", "1", "kept")[0] == 1
    assert command("answer", "1", "acted")[0] == 0
    assert "met 2026-11-05, acted" in command("list", "--all")[1]
    assert command("end", "1")[0] == 1


def test_a_check_that_couldnt_finish_exits_1(desk, command):
    command("add", "MSFT close <= 400", "--why", "x")
    desk.morning_after(D[0]).massive.fails[D[0]] = MassiveUnreachable("offline")
    code, out, err = command("check")
    assert code == 1 and "not checked since it was set: 1 session" in out and "offline" in err


def test_nothing_an_alert_prints_says_what_to_do(desk, command):
    command("add", "MSFT close <= 400", "--why", "x")
    desk.morning_after(D[3])
    text = " ".join(command(*args)[1] for args in (("check",), ("list",), ("list", "--json")))
    assert not {"buy", "sell", "order", "should sell"} & set(text.lower().split())


# ------------------------------------------------ the daily run, and status
def daily_run(desk, monkeypatch, *args, broken=False, notifier=None):
    """The daily run around ``desk``'s alerts, its other steps stand-ins:
    the exit code, the run recorded, and the steps in order. ``broken``:
    every other step fails. ``notifier`` stands in for Windows."""
    from quant_hub import snapshot
    steps, runs = [], []
    check = desk.alerts.check

    def checked(say):
        steps.append("alerts")
        return check(say)

    def resolve():
        steps.append("claims")
        if broken:
            raise RuntimeError("no claims")
        return SimpleNamespace(stored=0, pending=(), unresolvable=0)

    def take(source):
        steps.append("snapshot")
        if broken:
            raise RuntimeError("no prices")
        book = SimpleNamespace(holdings=(), unpriced=())
        snap = SimpleNamespace(book=book, voices=(), as_of=D[0], sha256="0" * 64)
        return SimpleNamespace(snapshot=snap, id=7, silent=(), path=None)
    core = SimpleNamespace(
        alerts=desk.alerts, notifier=notifier, shutdown=lambda: None, ideas=NoIdeas(),
        positioning=NoPositioning(),
        config=SimpleNamespace(ibkr_enabled=False),
        market_service=SimpleNamespace(default_source=lambda: "file"),
        desk=SimpleNamespace(take=take, record_run=runs.append, resolve=resolve))
    monkeypatch.setattr(snapshot, "build_core", lambda: core)
    monkeypatch.setattr(snapshot, "extend_desk", lambda core: ([], []))
    with monkeypatch.context() as patched:
        patched.setattr(desk.alerts, "check", checked)
        code = snapshot.main(["--no-backup", "--no-news", *args])
    return code, runs[0], steps


def test_the_daily_run_checks_alerts_first_and_keeps_what_it_found(desk, monkeypatch):
    desk.alerts.add("MSFT close <= 400", "why")
    desk.morning_after(D[3])
    code, run, steps = daily_run(desk, monkeypatch)
    assert code == 0 and run.ok and steps == ["alerts", "claims", "snapshot"]
    assert "alert #1 met: MSFT close <= 400: closed at 398.00 on 2026-11-05" in run.notes[0]


def test_an_alert_that_fails_doesnt_stop_the_snapshot(desk, monkeypatch):
    desk.alerts.add("MSFT close <= 400", "why")
    desk.morning_after(D[0]).massive.fails["splits"] = MassiveUnreachable("offline")
    code, run, steps = daily_run(desk, monkeypatch)
    assert code == 1 and steps == ["alerts", "claims", "snapshot"] and run.snapshot_id == 7
    assert run.problems == ("alerts: the splits: offline",)

    def broken(say):
        raise StorageError("the file is locked")
    monkeypatch.setattr(desk.alerts, "check", broken)
    code, run, steps = daily_run(desk, monkeypatch)
    assert run.problems == ("alerts not checked: the file is locked",) and "snapshot" in steps


def test_the_daily_run_twice_meets_an_alert_once_and_asks_for_nothing_new(desk, monkeypatch):
    desk.alerts.add("MSFT close <= 400", "why")
    desk.morning_after(D[3])
    _, first, _ = daily_run(desk, monkeypatch)
    desk.massive.calls.clear()
    code, again, _ = daily_run(desk, monkeypatch)
    assert code == 0 and desk.massive.calls == []
    assert any("alert #1 met" in n for n in first.notes)
    assert not any("met" in n for n in again.notes)
    assert len(desk.view().events) == 1 and desk.view().status == MET       # still waits for you


def test_a_failure_elsewhere_in_the_run_doesnt_hide_an_alert(desk, monkeypatch):
    desk.alerts.add("MSFT close <= 400", "why")
    desk.morning_after(D[3])
    code, run, _ = daily_run(desk, monkeypatch, broken=True)
    assert code == 1 and run.problems == ("nothing resolved: no claims", "no snapshot: no prices")
    assert "alert #1 met: MSFT close <= 400" in run.notes[0] and desk.view().status == MET


def test_the_run_can_skip_them_and_says_nothing_when_there_are_none(desk, monkeypatch):
    code, run, steps = daily_run(desk, monkeypatch)
    assert run.notes == () and desk.massive.calls == []
    desk.alerts.add("MSFT close <= 400", "why")
    desk.massive.calls.clear()
    code, run, steps = daily_run(desk.morning_after(D[3]), monkeypatch, "--no-alerts")
    assert steps == ["claims", "snapshot"] and desk.massive.calls == []


def test_a_check_in_steps_finds_what_one_call_does_and_can_stop_part_way(desk):
    desk.alerts.add("MSFT close <= 400", "why")
    desk.morning_after(D[4])
    fetch = desk.alerts.plan()
    assert len(fetch.steps) == 1 + 5                        # the splits, then the sessions
    for step in fetch.steps[:3]:
        step.run()
    checked = desk.alerts.judge(fetch)                      # stopped, or the app closed
    assert checked.met == () and desk.view().alert.progress.checked == D[1]
    assert desk.view().status == "not checked" and desk.view().missed == (D[2], D[3], D[4])
    assert desk.view().why_missed == f"the session of {D[2]} isn't stored"
    fetch = desk.alerts.plan()
    assert len(fetch.steps) == 3                            # it carries on
    for step in fetch.steps:
        step.run()
    ((_, event),) = desk.alerts.judge(fetch).met
    assert event.day == D[3] and desk.alerts.plan().steps == ()


def test_a_step_that_fails_is_the_reason_the_alert_isnt_checked(desk):
    desk.alerts.add("MSFT close <= 400", "why")
    desk.morning_after(D[0]).massive.fails[D[0]] = MassiveError("HTTP 500", 500)
    fetch = desk.alerts.plan()
    fetch.steps[0].run()
    with pytest.raises(MassiveError):
        fetch.steps[1].run()
    checked = desk.alerts.judge(fetch)
    assert checked.problems == (f"the session of {D[0]}: HTTP 500",)
    assert "HTTP 500" in desk.view().why_missed


# ---------------------------------------------------------- the notification
def test_what_a_run_finds_met_is_one_notification_without_your_reason(desk, monkeypatch):
    windows = Windows()
    notifier = Notifier(windows, windows=True)
    desk.massive.set("AAPL", FRIDAY, 200, 190, 191, 192, 180)
    for level in (400, 401, 402):
        desk.alerts.add(f"MSFT close <= {level}", "a private reason", "a private plan")
    desk.alerts.add("AAPL day <= -4%", "another reason")
    desk.morning_after(D[3])
    _, run, _ = daily_run(desk, monkeypatch, notifier=notifier)
    ((title, body),) = windows.shown
    assert title == "4 alerts met"
    assert body.splitlines() == ["MSFT closes at or below 400", "MSFT closes at or below 401",
                                 "MSFT closes at or below 402", "and 1 more"]
    assert "alerts: Windows took a notification of #1, #2, #3, #4" in run.notes
    assert all(e.notified for v in desk.alerts.board() for e in v.unanswered)
    daily_run(desk, monkeypatch, notifier=notifier)
    assert len(windows.shown) == 1                          # once, though unanswered


def test_one_that_couldnt_be_shown_is_said_and_tried_again_until_answered(desk, monkeypatch):
    windows = Windows("DisabledForUser")
    notifier = Notifier(windows, windows=True)
    desk.alerts.add("MSFT close <= 400", "why")
    _, run, _ = daily_run(desk.morning_after(D[0]), monkeypatch, notifier=notifier)
    assert "alerts: no notification can be shown when one is met: notifications are off in Windows " \
           "(Settings, System, Notifications)" in run.notes and run.ok      # said beforehand
    _, run, _ = daily_run(desk.morning_after(D[3]), monkeypatch, notifier=notifier)
    assert any("no notification could be shown of #1: notifications are off" in n
               for n in run.notes)
    assert desk.view().events[0].notified is False and windows.shown == []
    windows.setting = "Enabled"
    daily_run(desk.morning_after(D[4]), monkeypatch, notifier=notifier)
    assert windows.shown == [["Alert met", "MSFT closes at or below 400"]]


def test_one_answered_before_it_could_be_shown_isnt_shown_later(desk, monkeypatch):
    windows = Windows("DisabledForUser")
    notifier = Notifier(windows, windows=True)
    desk.alerts.add("MSFT close <= 400", "why")
    daily_run(desk.morning_after(D[3]), monkeypatch, notifier=notifier)
    desk.alerts.answer(1, "acted")
    windows.setting = "Enabled"
    daily_run(desk.morning_after(D[4]), monkeypatch, notifier=notifier)
    assert windows.shown == []


def test_what_you_found_yourself_or_switched_off_needs_no_notification(desk, monkeypatch):
    windows, state = Windows(), ViewStateStore(":memory:")
    notifier = Notifier(windows, windows=True, state=state)
    desk.alerts.add("MSFT close <= 400", "why")
    desk.morning_after(D[3]).check()                        # by hand
    daily_run(desk, monkeypatch, notifier=notifier)
    assert windows.shown == [] and desk.view().events[0].notified is None
    assert notifier.wanted
    notifier.want(False)
    assert not Notifier(windows, windows=True, state=state).wanted          # kept
    desk.alerts.add("MSFT close <= 396", "why", if_met="wait")
    asked = windows.asked
    _, run, _ = daily_run(desk.morning_after(D[5]), monkeypatch, notifier=notifier)
    assert windows.asked == asked and not any("notification" in n for n in run.notes)


def test_a_notification_that_breaks_doesnt_lose_the_check(desk, monkeypatch):
    def broken(checked, notifier):
        raise StorageError("the file is locked")
    desk.alerts.add("MSFT close <= 400", "why")
    monkeypatch.setattr(desk.alerts, "notify", broken)
    code, run, steps = daily_run(desk.morning_after(D[3]), monkeypatch, notifier=object())
    assert code == 1 and run.problems == ("alerts: no notification: the file is locked",)
    assert "alert #1 met" in run.notes[0] and "snapshot" in steps


def test_desk_status_carries_the_met_and_the_unchecked(desk, parts, tmp_path):
    from desk_fixtures import service
    from quant_hub.desk import text_status
    desk.alerts.add("MSFT close <= 400", "below here I was wrong")
    desk.alerts.add("SPY close <= 500", "why")
    desk.morning_after(D[3]).check()
    desk.morning_after(D[4])
    doc = desk_report.status(service(parts, {}), None, None, datetime(2026, 11, 7, 7, 0),
                             alerts=desk.alerts.board())
    json.dumps(doc, allow_nan=False)
    assert "alert #2 SPY not checked since 2026-11-05: 1 session; nothing has checked it since" \
        in doc["problems"] and not doc["ok"]
    assert any(n.startswith("alert #1 met: MSFT") for n in doc["notes"])
    (met,), (missed,) = doc["alerts"]["met"], doc["alerts"]["not_checked"]
    assert met["why"] == "below here I was wrong" and missed["missed_sessions"] == ["2026-11-06"]
    text = text_status(doc)
    assert "! alert #2 SPY not checked" in text and "alerts    1 met, 1 not checked" in text
    assert desk_report.status(service(parts, {}), None, None, datetime(2026, 11, 7, 7, 0)
                              )["alerts"] is None


# ------------------------------------------------- found by the December review
def test_a_split_moved_to_another_day_counts_once(desk):
    desk.massive.set("MSFT", FRIDAY, 6, 6, 6.1, 6, 6, 6)
    desk.massive.listed_splits = [Split("MSFT", D[1], 10, 1)]     # announced, 1 for 10
    desk.alerts.add("MSFT close <= 5", "why")
    assert [s.executed for s in desk.market_store.splits("massive")["MSFT"]] == [D[1]]
    desk.massive.listed_splits = [Split("MSFT", D[8], 10, 1)]     # put off a week
    assert desk.morning_after(D[1]).check().met == ()             # not "5 is 50.00"
    assert [s.executed for s in desk.market_store.splits("massive")["MSFT"]] == [D[8]]
    assert desk.view().level == pytest.approx(5.0)
    desk.massive.listed_splits = []                               # nothing at all: kept
    desk.morning_after(D[2]).check()
    assert [s.executed for s in desk.market_store.splits("massive")["MSFT"]] == [D[8]]


def test_a_failed_splits_request_doesnt_lose_the_splits_before_it(desk):
    days = trading_days(FRIDAY, FRIDAY + timedelta(days=80))
    desk.massive.closes["MSFT"] = {d: 410.0 if d < days[5] else 102.5 for d in days}
    desk.alerts.add("MSFT close <= 300", "why")
    desk.massive.listed_splits = [Split("MSFT", days[5], 1, 4)]
    desk.massive.fails["splits"] = MassiveError("HTTP 429", 429)
    desk.morning_after(days[36]).check()                          # the sessions come, not it
    assert desk.market_store.sessions("massive")[-1] == days[36]
    desk.massive.fails.clear()
    assert desk.morning_after(days[37]).check().met == ()
    assert desk.view().level == pytest.approx(75.0) and desk.view().status == WATCHING


def test_a_session_fetched_for_a_gap_brings_its_splits(desk):
    desk.market.fetch_session(FRIDAY)
    desk.at(D[0], 17).alerts.add("MSFT close <= 300", "why")      # the splits as of Monday
    desk.alerts.end(1)
    desk.at(D[1], 17).alerts.add("MSFT close <= 200", "why")      # its first session is D[2]
    desk.massive.calls.clear()
    desk.massive.listed_splits = [Split("MSFT", D[1], 1, 4)]
    desk.morning_after(D[1]).check()
    assert D[1] in desk.massive.calls and "splits" in desk.massive.calls
    assert desk.market_store.splits("massive")["MSFT"][0].executed == D[1]


def test_set_after_the_close_a_wait_sees_the_close_that_came_in_later(desk):
    desk.massive.set("MSFT", FRIDAY, 410, 395, 402, 405)
    desk.market.fetch_session(FRIDAY)
    said, warned = [], []
    evening = desk.at(D[0], 17, 30).alerts
    with pytest.raises(AlreadyMet, match="on 2026-10-30.*close of 2026-11-02 isn't out until"):
        evening.add("MSFT close >= 400", "why")
    evening.add("MSFT close >= 400", "why", if_met="wait", say=said.append, warn=warned.append)
    assert "compared with the close of 2026-10-30" in warned[0]
    assert "first session that counts is 2026-11-03" in warned[0]
    # Monday closed at 395, so the price had come back: Tuesday's 402 is a crossing.
    ((_, event),) = desk.morning_after(D[1]).check().met
    assert (event.day, event.close) == (D[1], 402.0)


def test_one_alert_that_cant_be_saved_doesnt_lose_the_others(desk, monkeypatch):
    for text in ("MSFT close <= 409", "MSFT close <= 100"):
        desk.alerts.add(text, "why")
    save = desk.store.save_check

    def locked(alert, *args, **kwargs):
        if alert.id == 2:
            raise StorageError("could not save: database is locked")
        return save(alert, *args, **kwargs)
    monkeypatch.setattr(desk.store, "save_check", locked)
    checked = desk.morning_after(D[0]).check()
    assert [alert.id for alert, _ in checked.met] == [1]          # so it's notified
    assert "alert #2 (MSFT close <= 100) wasn't checked" in checked.problems[0]
    assert "database is locked" in checked.problems[0]


def test_an_answer_covers_the_days_you_were_shown(desk):
    desk.massive.set("MSFT", FRIDAY, 410, 390, 400, 370)
    desk.alerts.add("MSFT day <= -3%", "why")
    desk.morning_after(D[0]).check()
    seen = [e.day for e in desk.view().unanswered]
    desk.morning_after(D[2]).check()                              # met again since
    assert desk.alerts.answer(1, "acted", days=seen) == 1
    assert [e.day for e in desk.view().unanswered] == [D[2]] and desk.view().status == MET
    with pytest.raises(ValueError, match="answer it first"):
        desk.alerts.end(1)
    with pytest.raises(StorageError, match="just met"):           # met as you ended it
        desk.store.end(1, "by you", desk.time.replace(tzinfo=None))
    assert desk.alerts.answer(1, "dropped") == 1                  # the command: every one


def test_a_past_end_date_waits_for_every_answer(desk):
    desk.massive.set("MSFT", FRIDAY, 410, 390, 400, 370, 371)
    desk.alerts.add("MSFT day <= -3%", "why", until=D[3])
    desk.morning_after(D[3]).check()
    assert desk.alerts.answer(1, "acted", days=[D[0]]) == 1
    assert desk.view().status == MET                              # Wednesday's is still open
    assert desk.alerts.answer(1, "acted") == 1 and desk.view().status == ENDED


def test_an_end_date_that_passes_unjudged_says_so(desk, monkeypatch):
    """It stopped trading, then its last day passed: "ended", with no word that
    the last sessions were never checked."""
    desk.alerts.add("MSFT close <= 300", "why", until=D[2])
    desk.morning_after(D[0]).check()
    desk.massive.closes["MSFT"] = {d: c for d, c in desk.massive.closes["MSFT"].items()
                                   if d <= D[0]}
    desk.massive.set("AAPL", FRIDAY, 200, 200, 200, 200)
    checked = desk.morning_after(D[2]).check()
    (line,) = [x for x in run_lines(checked)[0] if "ended" in x]
    assert line == (f"alert #1 ended: MSFT close <= 300: its end date, {D[2]}, has passed, and "
                    f"not every session was checked: MSFT has no trades on {D[1]}, {D[2]}")
    assert "not every session was checked" in text_alert(desk.view())[0]


def test_a_new_listings_first_day_isnt_called_a_day_without_trades(desk):
    desk.massive.closes["AAPL"] = {D[0]: 30.0, D[1]: 20.0}
    desk.massive.closes["MSFT"][D[0]] = 408.0
    desk.list_tickers(TickerInfo("AAPL", "Apple", "CS", "XNAS", 320193))
    desk.alerts.add("AAPL day <= -10%", "why")
    desk.morning_after(D[0]).check()
    assert desk.view().why_missed == f"AAPL has no close before {D[0]} to move from"
    ((_, event),) = desk.morning_after(D[1]).check().met
    assert event.day == D[1]


@pytest.mark.parametrize("others, named", [(3, True), (4, False)])
def test_a_stopped_funds_line_doesnt_list_its_whole_trust(desk, others, named):
    trust = [TickerInfo(f"FUND{i}", "A Fund", "ETF", "ARCX", 7) for i in range(others)]
    desk.list_tickers(TickerInfo("GONE", "Gone Fund", "ETF", "ARCX", 7), *trust)
    desk.massive.set("GONE", FRIDAY, 50)
    desk.alerts.add("GONE close <= 40", "why")
    desk.at(D[0], 6).list_tickers(*trust)
    for session in D[:5]:
        desk.morning_after(session).check()
    why = desk.view().why_missed
    assert "it may be delisted or renamed" in why
    assert ("its company now lists FUND0, FUND1, FUND2" in why) is named


def test_the_last_hour_of_a_central_evening_isnt_tomorrow(desk):
    """23:30 in Chicago is past midnight in New York, and today's session was
    called "not checked" before its own morning run."""
    desk.alerts.add("MSFT close <= 300", "why")
    desk.morning_after(D[0]).check()
    desk.time = datetime.combine(D[1], time(23, 30), ZoneInfo("America/Chicago"))
    assert desk.view().status == WATCHING
    desk.time = datetime.combine(D[1] + timedelta(days=1), time(0, 30), ZoneInfo("America/Chicago"))
    assert desk.view().missed == (D[1],)                      # until the 7 AM run (D187)
