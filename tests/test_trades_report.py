"""Your trades from the command line, for you or an agent (A4)."""

import json
from datetime import date, datetime

import pytest

from book_fixtures import export
from desk_fixtures import Bars
from quant_hub.services.market_service import MarketService
from quant_hub.services.portfolio import PortfolioService

HEADER = "date,account,kind,symbol,quantity,price,commission,fees,amount\n"


@pytest.fixture
def cli(parts, monkeypatch):
    from quant_hub import trades as cli
    activity, _, folder = parts
    market = MarketService([Bars({"AAA": "2026-11-26", "BBB": "2026-11-26",
                                  "SPY": "2026-11-26"}, 400)])
    positions = activity._positions

    class Core:
        config = type("Config", (), {"ibkr_enabled": False, "massive_key": ""})()

        def __init__(self):
            self.activity, self.market_service = activity, market
            self.portfolio = PortfolioService(market, positions)

        def shutdown(self):
            pass
    monkeypatch.setattr(cli, "build_core", Core)
    return cli, folder


def out_json(capsys) -> dict:
    return json.loads(capsys.readouterr().out)


class TestImports:
    def test_activity_is_stored_once(self, cli, capsys):
        main, folder = cli
        path = folder / "later.csv"
        path.write_text(HEADER + "2026-11-20,Brokerage,buy,BBB,2,25.00,0,0,-50.00\n",
                        encoding="utf-8")
        assert main.main(["import-activity", str(path)]) == 0
        assert "1 transactions added" in capsys.readouterr().out
        assert main.main(["import-activity", str(path), "--json"]) == 0
        doc = out_json(capsys)
        (row,) = doc["files"]
        assert (doc["added"], row["seen_before"], row["last_date"]) == (0, True, "2026-11-20")

    def test_a_bad_file_stores_nothing(self, cli, capsys):
        main, folder = cli
        path = folder / "junk.csv"
        path.write_text("not,a,history\n1,2,3\n", encoding="utf-8")
        assert main.main(["import-activity", str(path)]) == 1
        assert "nothing done" in capsys.readouterr().err

    def test_a_positions_export_once(self, cli, capsys):
        main, folder = cli
        path = folder / "11-20-26_port.csv"
        path.write_text(export("11/20/2026", {"AAA": 8, "BBB": 6}, 430), encoding="utf-8")
        assert main.main(["import-positions", str(path), "--json"]) == 0
        doc = out_json(capsys)
        assert doc["stored"] and doc["as_of"].startswith("2026-11-20") and doc["positions"] == 3
        assert main.main(["import-positions", str(path)]) == 0      # refused, not an error
        assert "not stored: " in capsys.readouterr().out
        assert main.main(["import-positions", str(path), "--json"]) == 0
        doc = out_json(capsys)
        assert not doc["stored"] and "imported before" in doc["refused"]


class TestReading:
    def test_trips_and_the_trades_since(self, cli, capsys):
        main, _ = cli
        assert main.main(["trips", "--since", "2026-11-13", "--json"]) == 0
        doc = out_json(capsys)
        assert [(t["date"], t["kind"], t["symbol"]) for t in doc["trades"]] == [
            ("2026-11-13", "sell", "AAA")]
        assert {t["symbol"] for t in doc["trips"]} == {"AAA", "BBB"}
        assert main.main(["trips"]) == 0
        out = capsys.readouterr().out
        assert out.startswith("round trips:") and "BBB" in out

    def test_timing_and_held_as_data(self, cli, capsys):
        main, _ = cli
        assert main.main(["timing", "--source", "test", "--json"]) == 0
        doc = out_json(capsys)
        assert doc["kind"] == "timing" and "better_days" in doc["units"]
        assert {(w["of"], w["h"]) for w in doc["windows"]} <= {
            (side, h) for side in ("entries", "exits") for h in (5, 10)}
        assert main.main(["held", "--source", "test", "--json"]) == 0
        doc = out_json(capsys)
        assert doc["kind"] == "held" and "twr" in doc and "market" in doc
        assert main.main(["held", "--source", "test"]) == 0
        assert capsys.readouterr().out.startswith(("as held, ", "no returns as held: "))


def test_trips_since_keeps_whats_open_or_touched():
    from types import SimpleNamespace as NS

    from quant_hub.services import trades_report
    old = NS(account="A", symbol="OLD", side="long", opened=date(2025, 1, 2),
             closed=date(2025, 3, 3), pieces=(1,), invested=100.0, realized=10.0,
             return_on_invested=0.1, income=0.0, peak_units=1.0, open_units=0.0,
             option=False)
    live = NS(**{**old.__dict__, "symbol": "LIVE", "closed": None, "open_units": 1.0})
    doc = trades_report.trips((old, live), (), date(2026, 1, 1), datetime(2026, 11, 27))
    assert [t["symbol"] for t in doc["trips"]] == ["LIVE"]


def test_held_says_what_it_couldnt_price_and_why():
    from dataclasses import replace

    import numpy as np
    import pandas as pd

    from quant_hub import trades as cli
    from quant_hub.data.activity import Kind, Transaction
    from quant_hub.models.held import held
    from quant_hub.services import trades_report

    sessions = pd.bdate_range("2026-03-02", periods=30)
    history = [Transaction(sessions[0].date(), Kind.DEPOSIT, 1000.0, account="B"),
               Transaction(sessions[0].date(), Kind.BUY, -1000.0, account="B", symbol="MSFT",
                           quantity=10, price=100.0)]
    prices = pd.Series(np.linspace(100, 110, 25), index=sessions[5:])
    report = replace(held(history, set(), sessions, {"MSFT": prices}, ("SPY", prices)),
                     served_from=sessions[4].date())
    doc = trades_report.held(report, {}, datetime(2026, 4, 14))
    json.dumps(doc, allow_nan=False)
    assert (doc["history_start"], doc["start"], doc["served_from"]) == (
        "2026-03-02", "2026-03-09", "2026-03-06")
    assert doc["unpriced"]["from"] == "2026-03-02" and doc["unpriced"]["before"] == "2026-03-09"
    assert "serves closes from 2026-03-06 only" in doc["unpriced"]["why"]
    assert "  not priced from 2026-03-02 until 2026-03-09: " in cli.text_held(doc)
    none = trades_report.held(replace(report, start=None, reason="no stretch"), {},
                              datetime(2026, 4, 14))
    assert cli.text_held(none) == ("no returns as held: no stretch (the price source serves "
                                   "closes from 2026-03-06 only)")
