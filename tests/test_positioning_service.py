"""Futures positioning kept, fetched and shown (D198): the store and its
schema step, a fetch that asks only for changes and changes nothing when it
fails, the board, the command, and the daily run's step."""

import json
import logging
import sqlite3
from dataclasses import replace
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pytest

from desk_fixtures import NoIdeas, sources_for
from export_fixtures import dump
from positioning_fixtures import GOLD, SP500, FakeCFTC, every_market, made, weekly
from quant_hub import positioning as cli
from quant_hub.data.positioning import COMMODITY, FINANCIAL, MARKETS, SPECULATORS, codes
from quant_hub.services.positioning import Fetched, PositioningService
from quant_hub.storage.positioning_store import V30_TABLES, PositioningStore, Saved
from quant_hub.storage.schema import SCHEMA_VERSION, prepare_store

MONDAY, WEDNESDAY = date(2026, 12, 21), date(2026, 12, 23)
WEEK = timedelta(days=7)
NOW = datetime(2026, 12, 28, 7, 0)


@pytest.fixture
def store():
    s = PositioningStore(":memory:")
    yield s
    s.close()


def service(store, server, now=NOW) -> PositioningService:
    return PositioningService(store, server, now=lambda: now)


def held(store) -> list[tuple]:
    return store._read("SELECT * FROM positioning_reports ORDER BY code, day")


# -------------------------------------------------------------- the store
def test_a_report_comes_back_as_it_went_in(store):
    r = replace(made(net=-0.13), top_long=None)
    assert store.is_empty() and store.save([r]) == Saved(1, 0)
    assert store.recent() == {SP500: [r]} and not store.is_empty()
    assert store.speculator_shares() == [(SP500, MONDAY, pytest.approx(-0.13))]


def test_a_revised_row_replaces_the_old_one(store):
    first = made(net=0.10)
    store.save([first, made(GOLD)])
    assert store.save([first]) == Saved(0, 0)                     # the same row again
    revised = made(net=0.12, posted=first.posted, changed="2026-12-28T20:30:00.000Z")
    assert store.save([revised]) == Saved(0, 1)
    assert store.recent()[SP500] == [revised]
    # Touched by the CFTC with the same figures: its time moves, and it isn't a revision.
    touched = replace(revised, changed="2026-12-29T20:30:00.000Z")
    assert store.save([touched]) == Saved(0, 0) and store.recent()[SP500] == [touched]


def test_a_save_that_breaks_keeps_nothing(store):
    store.save([made(net=0.10)])
    before = held(store)

    def broken():
        yield made(net=0.2)
        yield made(GOLD)
        raise RuntimeError("the disk went")
    with pytest.raises(RuntimeError):
        store.save(broken())
    assert held(store) == before


def test_the_next_fetch_starts_at_the_newest_change_once_every_market_is_held(store):
    assert store.changed_through(codes(FINANCIAL)) is None
    later = "2026-12-28T20:30:00.000Z"
    store.save([*every_market(MONDAY, only=FINANCIAL, leave_out=(SP500,)),
                made(GOLD, changed="2026-12-30T20:30:00.000Z")])
    assert store.changed_through(codes(FINANCIAL)) is None        # its past isn't held yet
    store.save([made(SP500, changed=later)])
    assert store.changed_through(codes(FINANCIAL)) == later       # gold's is the other report's


def test_recent_is_each_markets_own_last_two_weeks(store):
    store.save([made(day=MONDAY - timedelta(days=n)) for n in (0, 5, 14, 15)]
               + [made(GOLD, MONDAY - timedelta(days=60))])
    got = store.recent()
    assert [r.day for r in got[SP500]] == [MONDAY - timedelta(days=n) for n in (14, 5, 0)]
    assert [r.day for r in got[GOLD]] == [MONDAY - timedelta(days=60)]


def test_version_29_gains_the_table_and_keeps_every_row(tmp_path):
    from test_schema import clock, rows, seeded_store
    old, new = tmp_path / "old" / "market_data.db", tmp_path / "new.db"
    old.parent.mkdir()
    seeded_store(old, version=29)
    before = dump(old)
    result = prepare_store(old, clock)
    assert (result.migrated_from, result.version) == (29, SCHEMA_VERSION)
    assert dump(result.backup) == before and set(before) <= set(dump(old))
    prepare_store(new, clock)
    PositioningStore(new).close()
    sql = "SELECT type, name, sql FROM sqlite_master WHERE name='positioning_reports'"
    assert rows(old, sql) == rows(new, sql) and len(rows(old, sql)) == len(V30_TABLES) == 1


# -------------------------------------------------------------- the fetch
def test_the_first_fetch_takes_everything_and_the_next_only_what_changed(store):
    server = FakeCFTC(*every_market(MONDAY - WEEK), *every_market(MONDAY))
    desk = service(store, server)
    assert desk.fetch() == [Fetched(FINANCIAL, 54), Fetched(COMMODITY, 46)]
    assert server.asked == [(FINANCIAL, None), (COMMODITY, None)]
    assert desk.fetch() == [Fetched(FINANCIAL), Fetched(COMMODITY)]
    newest = made(day=MONDAY).changed
    assert server.asked[2:] == [(FINANCIAL, newest), (COMMODITY, newest)]
    # A new report, and an old one revised with it.
    server.publish(*every_market(WEDNESDAY))
    server.publish(made(SP500, MONDAY - WEEK, 0.2, changed=made(day=WEDNESDAY).changed))
    assert desk.fetch() == [Fetched(FINANCIAL, 27, 1), Fetched(COMMODITY, 23)]
    assert store._read("SELECT long3 - short3 FROM positioning_reports WHERE code=? AND day=?",
                       (SP500, str(MONDAY - WEEK))) == [(20_000,)]


def test_a_failed_fetch_changes_nothing_and_isnt_retried(store):
    server = FakeCFTC(*every_market(MONDAY))
    desk = service(store, server)
    desk.fetch()
    before = held(store)
    server.publish(*every_market(WEDNESDAY))
    server.down = {FINANCIAL: "couldn't reach the CFTC: offline", COMMODITY: "HTTP 503"}
    server.asked.clear()
    assert [f.failed for f in desk.fetch()] == ["couldn't reach the CFTC: offline", "HTTP 503"]
    assert held(store) == before and len(server.asked) == 2
    # One report down: the other is kept, and the next fetch asks for what's missing.
    server.down = {FINANCIAL: "HTTP 503"}
    assert [(f.new, f.failed) for f in desk.fetch()] == [(0, "HTTP 503"), (23, "")]
    server.down = {}
    assert [f.new for f in desk.fetch()] == [27, 0]


def test_a_row_that_doesnt_balance_is_refused_by_name_and_the_rest_are_kept(store):
    server = FakeCFTC(*every_market(MONDAY))
    rows = server.rows

    def wrong(report, since=None):
        out = rows(report, since)
        return [row | {"open_interest_all": "99990"} if row["cftc_contract_market_code"] == SP500
                else row for row in out]
    server.rows = wrong
    financial, commodity = service(store, server).fetch()
    assert (financial.new, commodity.new) == (26, 23) and commodity.refused == ()
    [why] = financial.refused
    assert why.startswith("S&P 500, 2026-12-21: longs and spreads add up to 100,000")
    assert SP500 not in store.recent()


def test_the_daily_fetch_waits_for_your_first_one(store):
    server = FakeCFTC(*every_market(MONDAY))
    desk = service(store, server)
    assert desk.daily() == [] and server.asked == []
    # A first fetch that got one report only: the daily run brings the other's past.
    server.down = {COMMODITY: "HTTP 503"}
    desk.fetch()
    server.down = {}
    assert [f.new for f in desk.daily()] == [0, 23]


# -------------------------------------------------------------- the board
def climbing(store, last=MONDAY, weeks=160, step=0.001):
    """Two markets: the S&P 500's speculators buy ``step`` of open interest
    each week, and gold's sell it."""
    store.save([*weekly(SP500, [i * step for i in range(weeks)], last),
                *weekly(GOLD, [-i * step for i in range(weeks)], last)])


def test_the_board_ranks_the_speculators_and_their_week(store):
    climbing(store)
    board = service(store, FakeCFTC()).board()
    sp, gold = board.rows
    assert [r.market.code for r in board.rows] == [SP500, GOLD]            # the list's order
    assert (sp.rank, sp.weeks) == (pytest.approx(155.5 / 156), 156)
    assert sp.move.bought == pytest.approx(0.001) and sp.move.since == MONDAY - WEEK
    assert sp.moves[SPECULATORS] == sp.move and sp.moves[1].bought == pytest.approx(-0.001)
    assert board.extremes == (sp, gold) and board.ranked == 2
    assert [r.market.code for r in board.biggest_moves] == [GOLD, SP500]
    assert board.newest == {FINANCIAL: (MONDAY, WEDNESDAY), COMMODITY: (MONDAY, WEDNESDAY)}
    assert board.usual is None and not board.old                 # ten weeks aren't enough


def test_a_market_left_out_of_the_newest_report_keeps_its_row_and_isnt_counted(store):
    climbing(store, last=MONDAY - WEEK)
    store.save([made("20974+", MONDAY), made("084691", MONDAY - WEEK)])
    board = service(store, FakeCFTC()).board()
    rows = {r.market.code: r for r in board.rows}
    assert rows[SP500].rank == pytest.approx(155.5 / 156)
    assert not rows[SP500].current and not rows[SP500].extreme
    # Gold is in the commodity report's newest day, though the financial one is newer.
    assert rows[GOLD].current and board.extremes == (rows[GOLD],) and board.ranked == 1
    assert SP500 not in [r.market.code for r in board.biggest_moves]
    text = cli.text_board(board)
    assert "S&P 500" in text and "not in the newest report; this is Mon Dec 14 2026" in text
    assert "published Wed Dec 23 (financial markets)." in text
    assert "published Wed Dec 16 (commodities)." in text


def test_a_market_with_a_hole_before_it_has_no_week(store):
    store.save([made(day=MONDAY, net=0.1), made(day=MONDAY - timedelta(days=30))])
    [row] = service(store, FakeCFTC()).board().rows
    assert row.moves is None and row.move is None and row.rank is None and row.weeks == 2


@pytest.mark.parametrize("today, old", [(MONDAY + timedelta(days=10), False),
                                        (MONDAY + timedelta(days=11), True)])
def test_the_newest_report_is_old_after_ten_days(store, today, old):
    store.save(every_market(MONDAY))
    board = service(store, FakeCFTC(), datetime(today.year, today.month, today.day, 9)).board()
    assert board.old is old
    said = "The newest positions are from Mon Dec 21 2026: py -3.12 -m quant_hub.positioning --fetch"
    assert (said in cli.text_board(board)) is old


# ------------------------------------------------------------ the command
@pytest.fixture
def run(store, monkeypatch, capsys):
    """The command over ``store`` and a stand-in CFTC: ``run(*args)`` gives
    the exit code, what it printed, and what it said on the side.

    An earlier test that built the core leaves its log handlers on the root
    logger, printing to a stream that has since closed. They're set aside, so
    what the command says is all there is."""
    root = logging.getLogger()
    left = [h for h in root.handlers if getattr(h, "quant_hub", False)]
    for handler in left:
        root.removeHandler(handler)
    server = FakeCFTC()

    def go(*args):
        core = SimpleNamespace(positioning=service(store, server), shutdown=lambda: None)
        monkeypatch.setattr(cli, "build_core", lambda: core)
        code = cli.main(list(args))
        out, err = capsys.readouterr()
        return code, out, err
    go.server = server
    yield go
    for handler in left:
        root.addHandler(handler)


def test_nothing_stored_says_how_to_fetch(run):
    code, out, _err = run()
    assert code == 0 and out.strip() == (
        "No positioning reports stored. Fetch every report since June 2006, two requests, no key: "
        "py -3.12 -m quant_hub.positioning --fetch")
    assert json.loads(run("--json")[1])["stored"] is False
    code, out, _err = run("--market", "gold")
    assert code == 0 and out.startswith("No report of Gold is stored. Fetch: ")
    assert json.loads(run("--market", "gold", "--json")[1]) == {"market": "Gold", "stored": False}
    assert run.server.asked == []                                 # nothing fetched unasked


def test_the_board_as_text(run, store):
    climbing(store)
    code, out, err = run()
    lines = out.splitlines()
    assert code == 0 and err == ""
    assert lines[0] == "Positions of Mon Dec 21 2026, published Wed Dec 23."
    assert lines[1] == "2 of 2 markets are at a three-year extreme (*)."
    assert lines[2] == "Biggest moves in a week: Gold -0.1, S&P 500 +0.1."
    [sp] = [line.split() for line in lines if line.startswith("  S&P 500")]
    assert sp == ["S&P", "500", "+15.9%", "100th*", "+0.1", "Asset", "managers", "-15.9%",
                  "6%/18%"]
    [gold] = [line.split() for line in lines if line.startswith("  Gold")]
    assert gold == ["Gold", "-15.9%", "1st*", "-0.1", "Swap", "dealers", "+15.9%", "6%/18%"]
    assert "Commodity Futures Trading Commission" in lines[-1]    # the credit it asks for


def test_the_board_says_what_a_usual_week_has(run, store):
    climbing(store, weeks=310, step=0.0005)
    assert run()[1].splitlines()[1] == (
        "2 of 2 markets are at a three-year extreme (*). A usual week has 2, and nine weeks in "
        "ten have 2 to 2.")


def test_too_few_weeks_says_how_many(run, store):
    climbing(store, weeks=149)
    _code, out, _err = run()
    assert "Needs 150 of the last 156 weeks; this market has 149." in out
    assert "0 of 0 markets are at a three-year extreme" in out
    assert "Three years: — (Needs 150 of the last 156 weeks" in run("--market", "gold")[1]


def test_one_market_in_full(run, store):
    then = made(day=MONDAY - WEEK, net=-0.04)
    now = made(day=MONDAY, net=-0.13, interest=80_000)
    store.save([then, now])
    _code, out, _err = run("--market", "S&P", "500")
    assert out.startswith("S&P 500 (13874+), positions of Mon Dec 21 2026, published Wed Dec 23\n")
    [spec] = [line.split() for line in out.splitlines() if "(spec.)" in line]
    assert spec == ["Leveraged", "funds", "(spec.)", "13,600", "24,000", "-10,400", "-13.0%",
                    "-12,400", "-6,000"]
    # -4.0% to -13.0%: 6.4 points sold, 2.6 from open interest falling a fifth.
    assert ("since Mon Dec 14, leveraged funds went from -4.0% to -13.0% of open interest: "
            "-6.4 from selling, -2.6 from open interest changing") in out
    assert "The other side: Asset managers +13.0%" in out
    assert "largest net positions: 6% of open interest long, 18% short" in out


def test_the_json_names_every_unit(run, store):
    climbing(store, weeks=310, step=0.0005)
    body = json.loads(run("--json")[1])
    assert body["newest"]["financial"] == {"positions_of": "2026-12-21", "published": "2026-12-23"}
    assert body["extremes"] == {
        "count": 2, "of_markets": 2, "markets": ["S&P 500", "Gold"],
        "usual_week": {"median": 2, "nine_in_ten_from": 2, "nine_in_ten_to": 2,
                       "weeks_counted": 160}}
    assert [m["market"] for m in body["biggest_moves"]] == ["Gold", "S&P 500"]
    row = body["markets"][0]
    assert row["speculators"] == "Leveraged funds" and row["at_extreme"] is True
    assert row["net_share"] == pytest.approx(0.1545)
    assert row["week"]["bought_share"] == pytest.approx(0.0005)
    assert row["other_side"]["group"] == "Asset managers" and len(row["groups"]) == 5
    assert json.loads(run("--market", "s&p", "--json")[1]) == row


def test_fetch_says_what_it_did_and_a_failure_still_shows_whats_stored(run, store):
    run.server.publish(*every_market(MONDAY))
    code, out, err = run("--fetch")
    assert code == 0 and out.startswith("Positions of Mon Dec 21 2026")
    assert err.splitlines() == ["positioning, financial markets: 27 new, 0 revised",
                                "positioning, commodities: 23 new, 0 revised"]
    run.server.down = {FINANCIAL: "the CFTC says too many requests (HTTP 429): wait a while"}
    code, out, err = run("--fetch", "--json")
    assert code == 1 and json.loads(out)["stored"] is True        # still JSON alone on stdout
    assert err.splitlines() == [
        "positioning, financial markets: the CFTC says too many requests (HTTP 429): wait a "
        "while. The stored reports stay.", "positioning, commodities: nothing new"]


def test_a_market_that_isnt_there_is_an_error(run):
    code, out, err = run("--market", "tulips")
    assert (code, out) == (1, "") and err.startswith("not done: no market here is called 'tulips'")


def test_refused_rows_are_named_five_at_most():
    lines = cli.text_fetched([Fetched(FINANCIAL, 3, 0, tuple(f"row {i}" for i in range(7)))])
    assert lines[0].endswith("3 new, 0 revised") and lines[1].endswith("refused, row 0")
    assert len(lines) == 7 and lines[-1].endswith("refused 2 more")


@pytest.mark.parametrize("rank, shown", [
    (0.5 / 156, 1), (7.5 / 156, 5), (8.5 / 156, 6), (0.05, 5), (0.5, 50), (147.5 / 156, 95),
    (148.5 / 156, 96), (155.5 / 156, 100)])
def test_a_percentile_is_shown_so_the_extremes_are_the_first_and_last_five(rank, shown):
    assert cli.place(rank) == shown


def test_every_console_shows_the_signs(store):
    climbing(store)
    desk = service(store, FakeCFTC())
    text = cli.text_board(desk.board()) + "".join(cli.text_market(*desk.detail(m))
                                                 for m in ("gold", "S&P"))
    assert "-15.9%" in text and "?" not in text.encode("cp1252", errors="replace").decode("cp1252")


def test_a_share_that_rounds_to_zero_has_no_sign():
    assert [cli._share(x) for x in (0.0004, -0.0004, 0.0, -0.0006)] == ["0.0%"] * 3 + ["-0.1%"]


def test_every_market_fits_its_column(store):
    store.save(every_market(MONDAY, net=0.1))
    text = cli.text_board(service(store, FakeCFTC()).board())
    rows = [line for line in text.splitlines() if "+10.0%" in line]
    assert len(rows) == len(MARKETS) and {line.index("+10.0%") for line in rows} == {35}
    assert max(map(len, text.splitlines()[4:])) <= 104


# ----------------------------------------------------------- the daily run
class Desk:
    def __init__(self, broken=False):
        self.runs, self.broken = [], broken

    def resolve(self):
        return SimpleNamespace(stored=0, pending=(), unresolvable=0)

    def take(self, source):
        if self.broken:
            raise ValueError("no bars")
        book = SimpleNamespace(holdings=(), unpriced=())
        snap = SimpleNamespace(book=book, voices=(), as_of=MONDAY, sha256="0" * 64)
        return SimpleNamespace(snapshot=snap, id=7, silent=(), path=None)

    def record_run(self, run):
        self.runs.append(run)


def daily_run(tmp_path, monkeypatch, positioning, desk):
    from quant_hub import snapshot
    db = tmp_path / "market_data.db"
    config = SimpleNamespace(ibkr_enabled=False, massive_key="", db_path=db, backup_keep=3,
                             backup_folder=tmp_path / "copies")
    core = SimpleNamespace(config=config, market_service=sources_for(config), ideas=NoIdeas(),
                           desk=desk, positioning=positioning, shutdown=lambda: None)
    monkeypatch.setattr(snapshot, "build_core", lambda: core)
    code = snapshot.main(["--no-news", "--no-alerts"])
    return code, desk.runs[-1]


def test_the_daily_run_fetches_what_changed_before_the_copy(tmp_path, monkeypatch, capsys):
    store = PositioningStore(tmp_path / "market_data.db")
    server = FakeCFTC(*every_market(MONDAY))
    desk = service(store, server)
    code, run = daily_run(tmp_path, monkeypatch, desk, Desk())
    assert code == 0 and run.notes == () and server.asked == []    # never fetched: nothing to do
    desk.fetch()
    server.publish(*every_market(WEDNESDAY))
    # Even on a day with no snapshot.
    code, run = daily_run(tmp_path, monkeypatch, desk, Desk(broken=True))
    assert code == 1 and run.problems == ("no snapshot: no bars",)
    assert run.notes == ("positioning, financial markets: 27 new, 0 revised",
                         "positioning, commodities: 23 new, 0 revised")
    assert "commodities: 23 new" in capsys.readouterr().out
    with sqlite3.connect(run.backup) as copy:
        assert copy.execute("SELECT COUNT(*) FROM positioning_reports").fetchone() == (100,)
    copy.close()
    store.close()


def test_a_failed_fetch_is_noted_and_stops_nothing(tmp_path, monkeypatch):
    store = PositioningStore(tmp_path / "market_data.db")
    server = FakeCFTC(*every_market(MONDAY))
    desk = service(store, server)
    desk.fetch()
    server.down = {FINANCIAL: "couldn't reach the CFTC: offline", COMMODITY: "HTTP 503"}
    code, run = daily_run(tmp_path, monkeypatch, desk, Desk())
    assert code == 0 and run.problems == () and run.snapshot_id == 7 and run.backup
    assert run.notes == (
        "positioning, financial markets: couldn't reach the CFTC: offline. The stored reports "
        "stay.", "positioning, commodities: HTTP 503. The stored reports stay.")

    def broken():
        raise RuntimeError("a bug")
    code, run = daily_run(tmp_path, monkeypatch, SimpleNamespace(daily=broken), Desk())
    assert code == 0 and run.backup and run.notes == ("positioning: not fetched: a bug",)
    store.close()
