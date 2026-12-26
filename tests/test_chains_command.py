"""The scheduled option-chain run (D195): one connection, never a second; every
due symbol tried; nothing started after the close; and what it did, stored
and read by ``desk status``. A stand-in broker; nothing here needs TWS."""
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from quant_hub import chains as cli
from quant_hub.broker.base import ConnectionState
from quant_hub.config import AppConfig
from quant_hub.data.options import OptionChain, OptionQuote
from quant_hub.services.chain_collector import (
    MIDDAY,
    NEAR_CLOSE,
    ChainCollector,
    Coverage,
)
from quant_hub.services.desk_report import chain_lines
from quant_hub.services.option_chains import ChainService
from quant_hub.storage.chain_store import V27_TABLES, ChainRun, ChainStore
from quant_hub.storage.schema import SCHEMA_VERSION, prepare_store
from test_schema import seeded_store

NY = ZoneInfo("America/New_York")
MIDDAY_RUN = datetime(2026, 11, 9, 11, 30, tzinfo=NY)
SYMBOLS = ("SPY", "MSFT", "AAPL")


class Broker:
    """Counts its connections."""

    def __init__(self, refuses=False):
        self.refuses, self.connections = refuses, 0
        self.state = ConnectionState.DISCONNECTED

    def connect(self):
        self.connections += 1
        if self.refuses:
            self.state = ConnectionState.ERROR
            raise ConnectionError("is TWS running?")
        self.state = ConnectionState.CONNECTED


class World:
    def __init__(self, start=MIDDAY_RUN, refuses=False, failing=(), drops_on=None,
                 minutes_each=1):
        self.time, self.failing, self.drops_on = start, set(failing), drops_on
        self.minutes_each, self.asked = minutes_each, []
        self.broker, self.store = Broker(refuses), ChainStore(":memory:")
        self.collector = ChainCollector(ChainService([self], self.store), self.store, SYMBOLS,
                                        now=self.now)

    name = "ibkr"

    def now(self):
        return self.time

    def get_chain(self, symbol, _request):
        self.asked.append(symbol)
        at, self.time = self.time, self.time + timedelta(minutes=self.minutes_each)
        if symbol == self.drops_on:
            self.broker.state = ConnectionState.ERROR
            raise ConnectionError("connection lost")
        if symbol in self.failing:
            raise TimeoutError("no quotes")
        return OptionChain(symbol, "ibkr", at.astimezone().replace(tzinfo=None), 100.0, 0.04, 0.0,
                           (OptionQuote("call", 100.0, 30.0, 2.0, 2.1),))

    def run(self):
        return cli.collect_once(self.collector, self.broker, self.now)


def test_it_connects_once_and_stores_every_due_symbol(capsys):
    world = World()
    run = world.run()
    assert run.ok and run.window == MIDDAY and run.due == run.collected == SYMBOLS
    assert world.broker.connections == 1 and len(world.store.snapshots()) == 3
    assert run.finished_at - run.started_at == timedelta(minutes=3)
    # Again in the same window: nothing is due, so it doesn't even connect.
    assert "already stored" in world.run() and world.broker.connections == 1
    world.time = datetime(2026, 11, 9, 15, 45, tzinfo=NY)
    assert world.run().window == NEAR_CLOSE and len(world.store.snapshots("SPY")) == 2


def test_without_tws_it_tries_once_and_says_so():
    world = World(refuses=True)
    run = world.run()
    assert not run.ok and run.collected == () and world.asked == []
    assert run.problems == ("no connection to TWS: is TWS running?",)
    assert world.broker.connections == 1


def test_one_symbols_failure_doesnt_stop_the_rest(capsys):
    run = World(failing={"SPY"}).run()
    assert run.collected == ("MSFT", "AAPL") and run.problems == ("SPY: failed, no quotes",)


def test_a_dropped_connection_ends_the_run_and_is_never_reopened(capsys):
    world = World(drops_on="SPY")
    run = world.run()
    assert world.asked == ["SPY"] and world.broker.connections == 1 and run.collected == ()
    assert run.problems == ("SPY: failed, connection lost",
                            "the connection to TWS dropped; not collected: MSFT, AAPL")


def test_no_symbol_is_started_after_the_close(capsys):
    world = World(start=datetime(2026, 11, 9, 15, 58, tzinfo=NY), minutes_each=2)
    run = world.run()
    assert run.collected == ("SPY",)
    assert run.problems == ("the market closed first; not collected: MSFT, AAPL",)


@pytest.mark.parametrize("start, why", [
    (datetime(2026, 11, 8, 11, 30, tzinfo=NY), "the market is closed"),        # Sunday
    (datetime(2026, 11, 26, 11, 30, tzinfo=NY), "the market is closed"),       # Thanksgiving
    (datetime(2026, 11, 9, 9, 30, tzinfo=NY), "haven't settled"),
    (datetime(2026, 11, 9, 16, 0, tzinfo=NY), "closed at 16:00"),
    (datetime(2026, 12, 24, 15, 45, tzinfo=NY), "closed at 13:00"),            # an early close
])
def test_outside_the_session_it_doesnt_connect(start, why):
    world = World(start=start)
    assert why in world.run() and world.broker.connections == 0


# -------------------------------------------------------------- the command
@pytest.fixture
def command(monkeypatch):
    """``main`` over a World, and the config its core was built with."""
    built = {}

    def prepare(world, config):
        class Core:
            chain_collector, chain_store, broker = world.collector, world.store, world.broker
            closed = False

            def shutdown(self):
                built["closed"] = True

        def build(config):
            built["config"] = config
            return Core()
        monkeypatch.setattr(cli, "load_config", lambda: (config, []))
        monkeypatch.setattr(cli, "build_core", build)
        monkeypatch.setattr(cli, "new_york_now", world.now)
        return built
    return prepare


def test_the_command_records_its_run_under_its_own_client_id(command, capsys):
    world = World(failing={"AAPL"})
    built = command(world, AppConfig(db_path=Path("unused"), collect_chains=SYMBOLS))
    assert cli.main([]) == 1                                  # something due wasn't collected
    assert built["config"].ibkr_client_id == AppConfig().ibkr_client_id + 100
    assert built["closed"]
    (stored,) = world.store.runs()
    assert stored.collected == ("SPY", "MSFT") and stored.problems == ("AAPL: failed, no quotes",)
    assert "midday: 2 of 3 chains stored" in capsys.readouterr().out
    world.failing.clear()
    assert cli.main([]) == 0 and world.store.runs(1)[0].due == ("AAPL",)     # only what's left
    assert cli.main([]) == 0 and len(world.store.runs()) == 2                # nothing due, no row


@pytest.mark.parametrize("config, setting", [
    (AppConfig(collect_chains=()), "[collect] chains"),
    (AppConfig(collect_chains=("SPY",), ibkr_enabled=False), "[ibkr] enabled"),
])
def test_without_a_watchlist_or_ibkr_it_names_the_setting(command, capsys, config, setting):
    built = command(World(), config)
    assert cli.main([]) == 1 and "config" not in built
    assert setting in capsys.readouterr().err


# ------------------------------------------------------------- desk status
def test_status_says_which_sessions_are_missing_and_why_the_last_run_failed():
    failed = ChainRun(datetime(2026, 11, 12, 14, 45), datetime(2026, 11, 12, 14, 45), NEAR_CLOSE,
                      ("SPY", "MSFT"), (), ("no connection to TWS: is TWS running?",))
    found = Coverage(("SPY", "MSFT"), (
        (date(2026, 11, 9), ()), (date(2026, 11, 10), ("MSFT",)),
        (date(2026, 11, 12), ("SPY", "MSFT"))), (), failed)
    assert chain_lines(found) == [
        "option chains: 1 of the last 3 sessions complete; missing 2026-11-10 (MSFT), "
        "2026-11-12 (all). Nothing fills these in later",
        "option chains: the last scheduled run (2026-11-12 14:45) stored 0 of 2: "
        "no connection to TWS: is TWS running?"]
    assert chain_lines(Coverage(("SPY",), ((date(2026, 11, 9), ()),), (), None)) == []
    assert chain_lines(Coverage(("SPY",), (), ("SPY",), None)) == [
        "option chains: none stored yet for SPY"]


# -------------------------------------------------------------- schema v27
def test_version_26_gains_the_runs_table_and_keeps_every_row(tmp_path):
    old = tmp_path / "market_data.db"
    seeded_store(old, version=26)
    result = prepare_store(old)
    assert (result.migrated_from, result.version) == (26, SCHEMA_VERSION)
    assert result.backup.is_file() and len(V27_TABLES) == 1
    store = ChainStore(old)
    run = ChainRun(datetime(2026, 11, 9, 10, 30), datetime(2026, 11, 9, 10, 34), MIDDAY,
                   SYMBOLS, SYMBOLS[:2], ("AAPL: failed, no quotes",))
    assert store.save_run(run) == 1 and store.runs() == [run]
    store.close()
