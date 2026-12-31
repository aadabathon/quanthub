"""The idea record end to end (D197): recorded, forecast blind, resolved,
counted, imported, kept, and read from the command line."""

import json
import shutil
from datetime import date, datetime, time, timedelta

import numpy as np
import pandas as pd
import pytest

from desk_fixtures import NoPositioning
from export_fixtures import dump
from quant_hub import ideas as cli
from quant_hub.data.desk import resolves_on
from quant_hub.data.ideas import (
    ENDED_EARLY,
    HORIZON,
    NEW_YORK,
    RESOLVED,
    UNRESOLVABLE,
    Forecast,
    IdeaError,
    closing,
    window,
)
from quant_hub.data.trading_calendar import trading_days
from quant_hub.data.types import PriceBasis, PriceHistory
from quant_hub.models import ideas as model
from quant_hub.services.ideas import IdeaService
from quant_hub.services.market_service import MarketService
from quant_hub.storage import schema
from quant_hub.storage.bar_store import StorageError
from quant_hub.storage.idea_store import V29_TABLES, IdeaStore
from quant_hub.storage.schema import SCHEMA_VERSION, prepare_store
from test_schema import clock, rows, seeded_store

SATURDAY = datetime(2026, 12, 26, 12, tzinfo=NEW_YORK)
MONDAY = date(2026, 12, 28)
END = date(2027, 3, 31)
MINE = (-.15, -.05, .03, .11, .25)
SESSIONS = trading_days(date(2025, 6, 2), date(2028, 6, 30))


class Closes:
    """Closes by symbol, made up; what each test needs to go wrong, set."""

    name = "file"

    def __init__(self) -> None:
        self.asked: list[str] = []
        self.frames: dict[str, pd.Series] = {}
        self.fails: dict[str, Exception] = {}
        self.offline = ""
        self.upto = SESSIONS[-1]
        m = np.random.default_rng(0).normal(0.0004, 0.01, len(SESSIONS))
        self.set("SPY", m)
        for k, symbol in enumerate(("AAPL", "MSFT"), start=1):
            own = np.random.default_rng(k).normal(0, 0.015, len(SESSIONS))
            self.set(symbol, 1.2 * m + own)

    def set(self, symbol: str, returns) -> None:
        self.frames[symbol] = pd.Series(100 * np.cumprod(1 + np.asarray(returns)),
                                        index=pd.DatetimeIndex(SESSIONS))

    def get_history(self, symbol, start, end, basis=PriceBasis.TRADED):
        self.asked.append(symbol)
        if symbol in self.fails:
            raise self.fails[symbol]
        s = self.frames[symbol]
        s = s[(s.index >= start) & (s.index <= min(pd.Timestamp(end), pd.Timestamp(self.upto)))]
        return PriceHistory(symbol, self.name, pd.DataFrame(
            {c: s for c in ("open", "high", "low", "close")} | {"volume": 1e6}), basis,
            offline_reason=self.offline or None)

    def get_quote(self, symbol):
        raise NotImplementedError


class Desk:
    """The service on made-up closes, at a time you set."""

    def __init__(self, path=":memory:") -> None:
        self.closes, self.store, self.at = Closes(), IdeaStore(path), SATURDAY
        self.ideas = IdeaService(self.store, MarketService([self.closes]), lambda: self.at)

    def after(self, day: date, sessions: int = 0) -> None:
        """The morning after ``day``, or that many sessions later."""
        while sessions:
            day += timedelta(days=1)
            sessions -= day in set(SESSIONS)
        self.at = datetime.combine(day + timedelta(days=1), datetime.min.time(),
                                   NEW_YORK) + timedelta(hours=7)


@pytest.fixture
def desk():
    made = Desk()
    yield made
    made.store.close()


# ------------------------------------------------------------------ record
def test_an_idea_fixes_its_window_and_yardstick(desk):
    b = desk.ideas.add(" aapl ", "beat", "screen", " cheap ")
    i = b.idea
    assert (i.id, i.symbol, i.direction, i.source, i.why) == (1, "AAPL", "beat", "screen", "cheap")
    assert (i.start, i.end, i.prices) == (MONDAY, END, "file")
    days = pd.DatetimeIndex(trading_days(date(2025, 6, 2), date(2026, 12, 24))[-253:])
    want = model.yardstick(desk.closes.frames["AAPL"][days], desk.closes.frames["SPY"][days],
                           date(2026, 12, 24))
    assert i.yardstick == want
    assert desk.store.ideas()[0].yardstick == want                  # kept to the last digit
    assert not b.started and b.open and b.authors == ()


def test_a_session_still_open_isnt_read(desk):
    """IBKR serves today's bar while the day is on: it isn't a close yet."""
    before = desk.ideas.add("AAPL", "beat", "me").idea.yardstick
    desk.closes.frames["MSFT"] = desk.closes.frames["AAPL"].copy()
    desk.closes.frames["MSFT"][pd.Timestamp(MONDAY)] *= 3
    desk.at = datetime(2026, 12, 28, 11, tzinfo=NEW_YORK)
    msft = desk.ideas.add("MSFT", "beat", "me").idea
    assert msft.yardstick == before and msft.start == date(2026, 12, 29)


@pytest.mark.parametrize("symbol, direction, source, prices, says", [
    ("", "beat", "me", None, "needs a stock's ticker"),
    ("SPY", "beat", "me", None, "SPY is the market"),
    ("AAPL", "up", "me", None, "a direction is"),
    ("AAPL", "beat", "a friend", None, "source is"),
    ("AAPL", "beat", "me", "synthetic", "made up"),
    ("AAPL", "beat", "me", "massive", "couldn't be read from massive"),
])
def test_an_idea_that_cant_be_recorded_says_why(desk, symbol, direction, source, prices, says):
    with pytest.raises(IdeaError, match=says):
        desk.ideas.add(symbol, direction, source, prices=prices)
    assert desk.store.ideas() == []


def test_a_stock_without_a_years_closes_says_how_many_it_has(desk):
    desk.closes.frames["AAPL"] = desk.closes.frames["AAPL"]["2026-07-06":]
    with pytest.raises(IdeaError, match=r"AAPL has 1\d\d of the 252 sessions a beta needs in "
                                        "file; the newest missing close is 2026-07-02"):
        desk.ideas.add("AAPL", "beat", "me")


def test_closes_that_stopped_are_too_old_to_start_from(desk):
    desk.closes.frames["AAPL"] = desk.closes.frames["AAPL"][:"2026-12-17"]
    with pytest.raises(IdeaError, match="AAPL's newest close in file is 2026-12-17, 5 sessions "
                                        "behind"):
        desk.ideas.add("AAPL", "beat", "me")


def test_a_stock_has_one_open_idea_at_a_time(desk):
    desk.ideas.add("AAPL", "beat", "me")
    with pytest.raises(IdeaError, match="already has an open idea, #1, until March 31"):
        desk.ideas.add("aapl", "lag", "llm")
    desk.after(END)                                      # its window ended: another may start
    assert desk.ideas.add("AAPL", "lag", "llm").idea.id == 2


# ------------------------------------------------------------------- blind
def test_the_first_forecast_is_hidden_until_the_second(desk):
    desk.ideas.add("AAPL", "beat", "me")
    first = desk.ideas.forecast(1, "LLM", MINE)
    assert first.hidden and first.authors == ("llm",) and first.forecasts == ()
    text, body = cli.text_board(first), json.dumps(cli.json_board(first))
    assert "llm: in, hidden until another forecast is in or Mon Dec 28's close" in text
    assert "25.0%" not in text and "0.25," not in body.split('"forecasts"')[1]
    both = desk.ideas.forecast(1, "me", MINE)
    assert not both.hidden and [f.author for f in both.forecasts] == ["llm", "me"]
    assert "+25.0%" in cli.text_board(both)


def test_a_lone_forecast_shows_once_the_window_starts(desk):
    desk.ideas.add("AAPL", "beat", "me")
    desk.ideas.forecast(1, "me", MINE)
    desk.at = closing(MONDAY) - timedelta(seconds=1)
    assert desk.ideas.show(1).hidden
    desk.at = closing(MONDAY)
    assert desk.ideas.show(1).forecasts[0].quantiles == MINE


def test_forecasts_stop_at_the_start_and_are_made_once(desk):
    desk.ideas.add("AAPL", "beat", "me")
    desk.at = closing(MONDAY) - timedelta(minutes=1)
    desk.ideas.forecast(1, "me", MINE)
    with pytest.raises(IdeaError, match="me already forecast #1"):
        desk.ideas.forecast(1, "Me", MINE)
    desk.at = closing(MONDAY)
    with pytest.raises(IdeaError, match="#1 started at Monday December 28's close"):
        desk.ideas.forecast(1, "llm", MINE)
    with pytest.raises(IdeaError, match="no idea #9"):
        desk.ideas.forecast(9, "llm", MINE)


# ----------------------------------------------------------- what happened
def test_nothing_due_asks_for_nothing(desk):
    desk.ideas.add("AAPL", "beat", "me")
    asked = len(desk.closes.asked)
    desk.at = closing(END) - timedelta(seconds=1)
    found = desk.ideas.resolve()
    assert found.resolved == found.waiting == () and len(desk.closes.asked) == asked


def test_an_idea_resolves_once_from_the_closes_of_its_window(desk):
    idea = desk.ideas.add("AAPL", "beat", "me").idea
    desk.after(END)
    ((_, o),) = desk.ideas.resolve().resolved
    days = pd.DatetimeIndex(window(MONDAY, END))
    p, q = desk.closes.frames["AAPL"][days], desk.closes.frames["SPY"][days]
    want = p.iloc[-1] / p.iloc[0] - 1 - idea.yardstick.beta * (q.iloc[-1] / q.iloc[0] - 1)
    assert o.status == RESOLVED and o.result == pytest.approx(want) and o.note == ""
    assert o.closes == tuple(p) and len(o.market) == HORIZON + 1
    desk.closes.frames["AAPL"] = desk.closes.frames["AAPL"] * 2             # revised since
    assert desk.ideas.resolve().resolved == ()
    assert desk.ideas.show(1).outcome.closes == o.closes


def test_a_late_close_waits_for_the_next_run(desk):
    desk.ideas.add("AAPL", "beat", "me")
    desk.after(END)
    desk.closes.upto = END - timedelta(days=1)
    (line,) = desk.ideas.resolve().waiting
    assert line == "#1 AAPL, due 2027-03-31: SPY has no close on 2027-03-31"
    desk.closes.upto = SESSIONS[-1]
    desk.closes.frames["AAPL"] = desk.closes.frames["AAPL"].drop(pd.Timestamp(END))
    assert "no close on 2027-03-31" in desk.ideas.resolve().waiting[0]


def test_a_stock_that_stopped_trading_ends_at_its_last_close(desk):
    idea = desk.ideas.add("AAPL", "beat", "me").idea
    last = date(2027, 2, 12)
    full = desk.closes.frames["AAPL"]
    desk.closes.frames["AAPL"] = full[:pd.Timestamp(last)]
    desk.after(END, sessions=9)
    assert len(desk.ideas.resolve().waiting) == 1                  # a source may yet serve it
    desk.after(END, sessions=10)
    ((_, o),) = desk.ideas.resolve().resolved
    days = pd.DatetimeIndex(window(MONDAY, last))
    p, q = full[days], desk.closes.frames["SPY"][days]
    assert (o.status, o.note) == (ENDED_EARLY, "its closes stop on 2027-02-12")
    assert o.result == pytest.approx(
        p.iloc[-1] / p.iloc[0] - 1 - idea.yardstick.beta * (q.iloc[-1] / q.iloc[0] - 1))
    assert len(o.closes) == len(o.market) == len(days)


def test_a_halt_carries_the_close_before_it(desk):
    desk.ideas.add("AAPL", "beat", "me")
    halted = pd.Timestamp("2027-02-16")
    desk.closes.frames["AAPL"] = desk.closes.frames["AAPL"].drop(halted)
    desk.after(END, sessions=10)
    ((_, o),) = desk.ideas.resolve().resolved
    at = window(MONDAY, END).index(halted.date())
    assert o.status == RESOLVED and o.closes[at] == o.closes[at - 1]
    assert o.note == "no close on 2027-02-16: the one before was carried"


def test_a_stock_with_no_first_close_cant_be_resolved(desk):
    desk.ideas.add("AAPL", "beat", "me")
    desk.closes.frames["AAPL"] = desk.closes.frames["AAPL"].drop(pd.Timestamp(MONDAY))
    desk.after(END, sessions=10)
    ((_, o),) = desk.ideas.resolve().resolved
    assert (o.status, o.result, o.note) == (UNRESOLVABLE, None, "no close on 2026-12-28")


@pytest.mark.parametrize("broken", ["AAPL", "SPY"])
def test_a_source_that_fails_says_nothing_about_the_stock(desk, broken):
    desk.ideas.add("AAPL", "beat", "me")
    desk.after(END, sessions=200)
    desk.closes.fails[broken] = ConnectionError("no network")
    (line,) = desk.ideas.resolve().waiting
    assert f"{broken}'s closes couldn't be read from file: no network" in line
    del desk.closes.fails[broken]
    assert len(desk.ideas.resolve().resolved) == 1


def test_an_offline_sources_short_series_isnt_a_stock_that_stopped(desk):
    """Offline, the cache serves what it has: SPY may be whole and the stock
    not, months after the window."""
    desk.ideas.add("AAPL", "beat", "me")
    full = desk.closes.frames["AAPL"]
    desk.closes.frames["AAPL"] = full[:"2027-02-12"]
    desk.closes.offline = "TWS is closed"
    desk.after(END, sessions=50)
    (line,) = desk.ideas.resolve().waiting
    assert "file was offline: TWS is closed" in line
    desk.closes.offline, desk.closes.frames["AAPL"] = "", full
    assert desk.ideas.resolve().resolved[0][1].status == RESOLVED


# ------------------------------------------------------------------- files
def written(**change) -> str:
    return json.dumps({"name": "AAPL", "direction": "long", "source": "me", "author": "llm",
                       "written_at": "2026-12-26T11:00:00-06:00", "horizon_sessions": 63,
                       "quantiles": list(MINE)} | change)


def test_two_files_join_one_idea_with_the_window_they_were_written_for(desk):
    now = desk.ideas.add("MSFT", "beat", "me").idea               # what Saturday would have fixed
    desk.closes.frames["AAPL"] = desk.closes.frames["MSFT"]
    desk.at = datetime(2027, 1, 20, 12, tzinfo=NEW_YORK)
    first = desk.ideas.take_file(written())
    i = first.idea
    assert (i.start, i.end, i.yardstick) == (MONDAY, END, now.yardstick) and i.imported
    assert i.recorded_at.astimezone() == SATURDAY and i.entered_at.astimezone() == desk.at
    second = desk.ideas.take_file(written(author="me", written_at="2026-12-27T20:00:00-06:00"))
    assert second.idea.id == i.id and second.authors == ("llm", "me")
    assert all(f.imported for f in second.forecasts)
    assert "imported" in cli.text_board(second)


@pytest.mark.parametrize("change, says", [
    ({"quantiles": [-.1, None, None, None, None]}, "isn't filled in"),
    ({"written_at": "2027-02-01T10:00:00-06:00"}, "hasn't come yet"),
    ({"written_at": "2026-09-01T10:00:00-05:00"}, "window ended on 2026-12-02"),
])
def test_a_file_that_cant_count_is_refused(desk, change, says):
    with pytest.raises(IdeaError, match=says):
        desk.ideas.take_file(written(**change))
    assert desk.store.ideas() == []


def test_a_file_that_doesnt_fit_the_open_idea_is_refused(desk):
    desk.ideas.take_file(written())
    with pytest.raises(IdeaError, match="already in the record"):
        desk.ideas.take_file(written())
    with pytest.raises(IdeaError, match="#1, to beat, from me: the file says lag, from me"):
        desk.ideas.take_file(written(author="me", direction="short"))
    with pytest.raises(IdeaError, match="llm already forecast #1"):
        desk.ideas.take_file(written(why="again"))
    desk.at = datetime(2026, 12, 30, 12, tzinfo=NEW_YORK)
    with pytest.raises(IdeaError, match="written after #1 started, on 2026-12-28"):
        desk.ideas.take_file(written(author="me", written_at="2026-12-29T12:00:00-06:00"))


@pytest.fixture
def started(desk):
    """An MSFT idea recorded before the opening bell of a session about two
    weeks ago, with one forecast; it's now noon the day after that session.
    Returns the sessions before it, its own, and the next."""
    today = date.today()
    sessions = trading_days(today - timedelta(days=460), today)
    for k, symbol in enumerate(("SPY", "MSFT")):
        moves = np.random.default_rng(k).normal(0, 0.01, len(sessions))
        desk.closes.frames[symbol] = pd.Series(100 * np.cumprod(1 + moves),
                                               index=pd.DatetimeIndex(sessions))
    desk.closes.upto = today
    k = len(trading_days(sessions[0], today - timedelta(days=14)))
    before, day, after = sessions[k - 1:k + 2]
    desk.at = datetime.combine(day, time(8), NEW_YORK)
    assert desk.ideas.add("MSFT", "beat", "me").idea.start == day
    desk.ideas.forecast(1, "me", MINE)
    desk.at = datetime.combine(day + timedelta(days=1), time(12), NEW_YORK)
    return before, day, after


@pytest.mark.parametrize("wrote, at, starts", [
    (1, time(12), 2),                        # during its first session: the next one's close
    (1, time(9, 30), 2),                     # at the opening bell, the same
    (0, time(9), 0),                         # a session early
])
def test_a_file_written_for_another_window_doesnt_join(desk, started, wrote, at, starts):
    kept = desk.store.forecasts()
    text = written(name="MSFT",
                   written_at=datetime.combine(started[wrote], at, NEW_YORK).isoformat())
    with pytest.raises(IdeaError, match=f"window starts on {started[starts]}, and #1's "
                                        f"on {started[1]}"):
        desk.ideas.take_file(text)
    assert desk.store.forecasts() == kept and len(desk.store.ideas()) == 1


def test_a_file_written_before_the_opening_bell_joins(desk, started):
    at = datetime.combine(started[1], time(9, 29), NEW_YORK)
    board = desk.ideas.take_file(written(name="MSFT", written_at=at.isoformat()))
    assert board.idea.id == 1 and len(desk.store.ideas()) == 1
    assert {f.author: f.imported for f in board.forecasts} == {"me": False, "llm": True}


# -------------------------------------------------------------- the record
def fill(desk, n: int, imported: int = 0) -> None:
    """``n`` resolved ideas, one a week, the last ``imported`` from files:
    ``me`` leans the right way every time, ``llm`` never leans."""
    sources = ("me", "screen")
    for k in range(n):
        start = SESSIONS[300 + 5 * k]
        desk.at = datetime.combine(start, datetime.min.time(), NEW_YORK) + timedelta(hours=8)
        end = resolves_on(start, HORIZON)
        days = pd.DatetimeIndex([start, end])
        # A stock of its own for each, so that windows may overlap.
        name = f"T{k}"
        desk.closes.frames[name] = desk.closes.frames["AAPL" if k % 2 else "MSFT"]
        p, q = desk.closes.frames[name][days], desk.closes.frames["SPY"][days]
        idea = desk.ideas.add(name, "beat", sources[k % 2]).idea
        y = p.iloc[1] / p.iloc[0] - 1 - idea.yardstick.beta * (q.iloc[1] / q.iloc[0] - 1)
        no_edge = idea.yardstick.quantiles
        for author, shift in (("me", 0.05 if y > 0 else -0.05), ("llm", 0.0)):
            sha = f"{k}{author}" if k >= n - imported else ""
            desk.store.forecast(Forecast(idea.id, author, tuple(x + shift for x in no_edge),
                                         desk.at, desk.at, sha))
    desk.at = datetime(2028, 6, 1, 12, tzinfo=NEW_YORK)
    assert len(desk.ideas.resolve().resolved) == n


def test_the_record_splits_by_author_and_by_source(desk):
    fill(desk, 60)
    r = desk.ideas.record()
    me, llm = {a.author: a for a in r.authors}["me"], {a.author: a for a in r.authors}["llm"]
    assert me.lean.n == llm.lean.n == 60 and me.lean.c > 0.6 and llm.lean.c is None
    assert me.whole.skill > 0 and llm.whole.skill == pytest.approx(0.0)
    assert [(s, lean.n) for s, lean in me.by_source] == [("me", 30), ("screen", 30)]
    assert [(s, lean.n) for s, lean in r.sources] == [("me", 30), ("screen", 30)]
    (shared,) = r.shared
    assert set(shared.authors) == {"me", "llm"} and shared.leans[0].n == 60
    text = cli.text_record(r)
    assert "me: lean +" in text and "llm: 60 resolved, no lean either way" in text
    assert "Next verdict at 125 resolved" in text and "On the 60 ideas both forecast" in text
    assert "on ideas from a screen: lean +" in text
    body = cli.json_record(r)
    json.dumps(body, allow_nan=False)
    assert body["verdicts_at"] == [125, 250] and body["authors"][0]["lean"]["enough"]


@pytest.mark.parametrize("direction, sign", [("beat", 1), ("lag", -1)])
def test_a_source_is_right_when_its_direction_was(desk, direction, sign):
    """Whoever forecast it, or nobody: a stock picked to lag that lagged is a
    source's hit."""
    desk.ideas.add("AAPL", direction, "screen")
    desk.after(END)
    ((_, o),) = desk.ideas.resolve().resolved
    ((source, lean),) = desk.ideas.record().sources
    assert source == "screen" and lean.c == pytest.approx(sign * np.sign(o.result))


def test_a_record_too_short_says_so_and_shows_no_number(desk):
    fill(desk, 29)
    r = desk.ideas.record()
    text, body = cli.text_record(r), cli.json_record(r)
    assert "me: too few: 29 of 30 resolved; 0 open" in text and "+0." not in text
    assert "skill" not in text and "On the" not in text
    me = next(a for a in body["authors"] if a["author"] == "me")
    assert me["lean"] == {"resolved": 29, "enough": False, "correlation": None,
                          "give_or_take_95": None}
    assert me["whole_forecast"]["skill"] is None
    assert me["by_source"]["me"]["correlation"] is None


def test_imports_can_be_left_out_and_then_theres_no_verdict(desk, monkeypatch):
    fill(desk, 40, imported=8)
    monkeypatch.setattr(model, "READS", ((30, 0.5), (60, 0.4)))
    whole, without = desk.ideas.record(), desk.ideas.record(imports=False)
    assert whole.authors[0].lean.n == 40 and without.authors[0].lean.n == 32
    assert any(a.verdicts for a in whole.authors) and not any(a.verdicts for a in without.authors)
    assert "Without what was imported" in cli.text_record(without)


def test_an_empty_record_says_so(desk):
    assert cli.text_record(desk.ideas.record()) == "No forecasts recorded yet."
    assert cli.text_list([], False).startswith("No ideas recorded. Add one:")


# ------------------------------------------------------------ the command
@pytest.fixture
def run(desk, monkeypatch, capsys):
    core = type("Core", (), {"ideas": desk.ideas, "shutdown": lambda self: None})()
    monkeypatch.setattr(cli, "build_core", lambda: core)

    def go(*argv) -> tuple[int, str, str]:
        code = cli.main(list(argv))
        out = capsys.readouterr()
        return code, out.out, out.err
    return go


def test_the_command_from_an_idea_to_what_happened(desk, run):
    code, out, _ = run("add", "AAPL", "--beat", "--source", "screen", "--why", "cheap")
    assert code == 0 and "#1 AAPL to beat the market, from a screen" in out
    assert "Starts at Mon Dec 28's close, ends Wed Mar 31 2027 (63 sessions)" in out
    assert "Forecasts are taken until Mon Dec 28, 16:00 New York" in out
    hint = out.split('--q "')[1].split('"')[0]                # pasted as it is, it records nothing
    assert "isn't a number" in run("forecast", "1", "--author", "me", "--q", hint)[2]
    # A value that starts with a minus sign, as you'd type it.
    code, out, _ = run("forecast", "1", "--author", "me", "--q", "-15%,-5%,3%,11%,25%")
    assert code == 0 and "me: in, hidden" in out and "25.0%" not in out
    code, out, _ = run("list")
    assert out.startswith("#1    AAPL   beat  from screen") and "forecast by me" in out
    desk.after(END)
    assert "due since Wed Mar 31, not resolved yet" in run("list")[1]
    assert "against the market" in run("resolve")[1] and run("resolve")[1] == "no idea is due\n"
    assert "1 resolved: list --all shows them" in run("list")[1]
    code, out, _ = run("show", "1", "--json")
    body = json.loads(out)
    assert body["outcome"]["status"] == "resolved" and body["forecasts"][0]["author"] == "me"
    assert [b["id"] for b in json.loads(run("list", "--all", "--json")[1])] == [1]
    assert json.loads(run("record", "--json")[1])["authors"][0]["lean"]["resolved"] == 1


def test_the_command_takes_a_file_and_says_what_it_cant(run, tmp_path):
    path = tmp_path / "forecast.json"
    path.write_text("\ufeff" + written(), encoding="utf-8")               # Notepad's mark
    assert run("import", str(path))[0] == 0
    path.write_text(written(author="me", quantiles=[None] * 5), encoding="utf-8")
    code, out, err = run("import", str(path))
    assert (code, out) == (1, "") and err.startswith("not done: it isn't filled in")
    assert run("import", str(tmp_path / "none.json"))[0] == 1
    assert "not done: no idea #7" in run("show", "7")[2]


def test_the_daily_run_resolves_ideas_and_a_failure_doesnt_stop_it(desk, monkeypatch, capsys):
    from types import SimpleNamespace

    from quant_hub import snapshot
    desk.ideas.add("AAPL", "beat", "me")
    desk.after(END)
    runs = []

    def take(source):
        book = SimpleNamespace(holdings=(), unpriced=())
        return SimpleNamespace(snapshot=SimpleNamespace(
            book=book, voices=(), as_of=END, sha256="0" * 64), id=7, silent=(), path=None)
    core = SimpleNamespace(
        ideas=desk.ideas, positioning=NoPositioning(), shutdown=lambda: None,
        config=SimpleNamespace(ibkr_enabled=False),
        market_service=SimpleNamespace(default_source=lambda: "file"),
        desk=SimpleNamespace(take=take, record_run=runs.append, resolve=lambda: SimpleNamespace(
            stored=0, pending=(), unresolvable=0)))
    monkeypatch.setattr(snapshot, "build_core", lambda: core)
    monkeypatch.setattr(snapshot, "extend_desk", lambda core: ([], []))
    args = ["--no-backup", "--no-news", "--no-alerts"]
    assert snapshot.main(args) == 0
    assert any(n.startswith("idea #1 AAPL: ") and "against the market" in n for n in runs[0].notes)
    assert snapshot.main(args) == 0 and not runs[1].notes                    # nothing due

    def broken():
        raise StorageError("the file is locked")
    monkeypatch.setattr(desk.ideas, "resolve", broken)
    assert snapshot.main(args) == 1
    assert runs[2].problems == ("no idea resolved: the file is locked",)
    assert runs[2].snapshot_id == 7


# ------------------------------------------------------------------- kept
def test_an_idea_and_its_first_forecast_are_kept_together_or_not_at_all(desk, monkeypatch):
    def broken(forecast, number):
        import sqlite3
        raise sqlite3.OperationalError("disk full")
    monkeypatch.setattr(desk.store, "_insert", broken)
    with pytest.raises(StorageError, match="disk full"):
        desk.ideas.take_file(written())
    assert desk.store.ideas() == []


def test_the_store_only_appends():
    public = {n for n in dir(IdeaStore) if not n.startswith("_")}
    assert public == {"add", "close", "forecast", "forecasts", "ideas", "outcomes", "resolve"}


@pytest.mark.parametrize("version", [0, 1, 14, 27, 28])
def test_an_older_file_gains_the_tables_and_keeps_every_row(tmp_path, monkeypatch, version):
    old, new = tmp_path / "old" / "market_data.db", tmp_path / "new.db"
    old.parent.mkdir()
    count = seeded_store(old)
    if version:
        monkeypatch.setattr(schema, "SCHEMA_VERSION", version)
        assert prepare_store(old, clock).version == version
        monkeypatch.undo()
        shutil.rmtree(old.parent / "backups")
    before = dump(old)
    result = prepare_store(old, clock)
    assert (result.migrated_from, result.version) == (version, SCHEMA_VERSION)
    assert result.backup.is_file() and dump(result.backup) == before
    assert rows(old, "SELECT COUNT(*) FROM bars") == [(count,)]
    prepare_store(new, clock)
    IdeaStore(new).close()
    sql = ("SELECT type, name, sql FROM sqlite_master WHERE name IN "
           "('ideas', 'idea_forecasts', 'idea_outcomes') ORDER BY name")
    assert rows(old, sql) == rows(new, sql) and len(V29_TABLES) == len(rows(old, sql)) == 3
