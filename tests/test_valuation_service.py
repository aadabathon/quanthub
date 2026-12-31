"""The Valuation page's service (W6): prices with provenance, the screen,
CSV, saved records against a restatement, the valuation date, and the
v4 -> v5 migration. The original's ``rank_screen`` test is ported here."""

import csv
import math
import sqlite3
from dataclasses import replace
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from quant_hub.data.sources import SyntheticSource
from quant_hub.models.dcf import (
    Assumptions,
    BatchConfig,
    ValuationError,
    assumptions_from_history,
    implied_growth,
    implied_wacc,
    value,
)
from quant_hub.providers.sec_edgar import facts_from_companyfacts
from quant_hub.services.file_import import FileSource
from quant_hub.services.fundamentals import FundamentalsService
from quant_hub.services.market_service import MarketService
from quant_hub.services.valuation import (
    Price,
    ScreenRow,
    ValuationService,
    price_gap,
    rank,
    refusal,
    valuation_years,
)
from quant_hub.storage.bar_store import BarStore, InstrumentKey
from quant_hub.storage.fundamentals_store import FundamentalsStore
from quant_hub.storage.schema import SCHEMA_VERSION, prepare_store
from quant_hub.storage.valuation_store import ValuationStore
from test_sec_edgar import companyfacts, flow

NOW = datetime(2026, 3, 27, 10, 0, 0)


class FakeSec:
    """Two filers: DEMO, and NODEBT (the same filings without debt tags), with
    ten shares so a share is worth hundreds of dollars ($423.74 seeded)."""

    shares = {"WeightedAverageNumberOfDilutedSharesOutstanding": {"shares": [flow(2025, 10.0, "A25")]}}
    docs = {1234: companyfacts(**shares), 5678: companyfacts(
        CommercialPaper=None, LongTermDebtCurrent=None, LongTermDebtNoncurrent=None,
        LongTermDebt=None, **shares)}

    def tickers(self):
        return {"DEMO": (1234, "DEMO Corp"), "NODEBT": (5678, "No Debt Inc")}

    def companyfacts(self, cik):
        return self.docs[cik]


@pytest.fixture
def parts():
    facts = FundamentalsStore(":memory:")
    bars = BarStore(":memory:")
    dates = pd.bdate_range("2026-02-02", "2026-03-26")
    bars.insert_bars(InstrumentKey("DEMO"), "file", "1 day",
                     pd.DataFrame({"close": np.linspace(280.0, 300.0, len(dates))}, index=dates))
    market = MarketService(sources=[SyntheticSource(), FileSource(bars)])
    fundamentals = FundamentalsService(facts, "Test Person test@example.com",
                                       client_factory=lambda _i: FakeSec(), now=lambda: NOW)
    store = ValuationStore(":memory:")
    yield ValuationService(fundamentals, market, store, now=lambda: NOW), facts
    facts.close()
    bars.close()
    store.close()


@pytest.fixture
def euro_filer(parts):
    service, facts = parts
    doc = companyfacts(**FakeSec.shares)
    for concept in doc["facts"]["us-gaap"].values():
        units = concept["units"]
        if "USD" in units:
            units["EUR"] = units.pop("USD")
    facts.save_tickers({**FakeSec().tickers(), "AAPL": (4321, "AAPL Demo")}, NOW)
    facts.save_facts(4321, "AAPL Demo", facts_from_companyfacts(doc), NOW)
    return service


class TestPrices:
    def test_a_quote_when_the_source_has_one(self, parts):
        service, _ = parts
        p = service.price("demo", "synthetic")
        assert p.value > 0 and p.basis.startswith("quote") and p.source == "synthetic"
        assert p.currency == "USD"

    def test_else_the_last_close_said_so(self, parts):
        service, _ = parts
        p = service.price("DEMO", "file")                  # files have no quotes
        assert (p.value, p.basis) == (pytest.approx(300.0), "last close")
        assert p.currency == "USD"

    def test_no_ticker_is_explained(self, parts):
        with pytest.raises(ValueError, match="type a price"):
            parts[0].price("  ", "synthetic")


class TestScreen:
    def test_ranked_cheapest_first_with_failures_as_rows(self, parts):
        service, _ = parts
        rows = service.screen(["DEMO", "NODEBT", "NOPE"], "file", BatchConfig())
        assert [r.ticker for r in rows][-2:] in (["NODEBT", "NOPE"], ["NOPE", "NODEBT"])
        demo = rows[0]
        assert demo.ticker == "DEMO" and demo.company == "DEMO Corp"
        assert demo.price == pytest.approx(300.0) and demo.price_basis == "last close"
        assert math.isfinite(demo.margin_of_safety) and len(demo.implied_growth) >= 1
        nodebt = next(r for r in rows if r.ticker == "NODEBT")
        assert "net debt by hand" in nodebt.error and math.isnan(nodebt.value_per_share)
        nope = next(r for r in rows if r.ticker == "NOPE")
        assert "try its CIK" in nope.error

    def test_without_a_source_rows_are_valued_but_unpriced(self, parts):
        rows = parts[0].screen(["DEMO"], None)
        assert math.isfinite(rows[0].value_per_share) and math.isnan(rows[0].price)

    def test_rank_cheapest_first_unknown_last(self):
        # The original's test_rank_cheapest_first_nan_last, ported.
        ranked = rank([ScreenRow("A", margin_of_safety=-0.5), ScreenRow("B", margin_of_safety=0.3),
                       ScreenRow("C")])
        assert [r.identifier for r in ranked] == ["B", "A", "C"]

    def test_csv_export(self, parts, tmp_path):
        service, _ = parts
        rows = service.screen(["DEMO", "NOPE"], "file")
        path = service.write_csv(rows, tmp_path / "screen.csv")
        with path.open(encoding="utf-8") as f:
            table = list(csv.DictReader(f))
        assert [r["ticker"] for r in table] == ["DEMO", "NOPE"]
        assert float(table[0]["price"]) == pytest.approx(300.0) and table[1]["price"] == ""
        assert table[0]["implied_growth"] and "try its CIK" in table[1]["error"]

    def test_foreign_filer_keeps_value_and_price_but_ranks_last(self, euro_filer, monkeypatch,
                                                              tmp_path):
        dollars = euro_filer.price("DEMO", "file")
        monkeypatch.setattr(euro_filer, "price", lambda ticker, source: dollars)
        rows = euro_filer.screen(["AAPL", "DEMO"], "file")
        usd, eur = rows
        assert [row.ticker for row in rows] == ["DEMO", "AAPL"]
        assert usd.currency == "USD" and usd.error == ""
        assert usd.margin_of_safety == pytest.approx(1 - usd.price / usd.value_per_share)
        assert usd.upside == pytest.approx(usd.value_per_share / usd.price - 1)
        hist = euro_filer.company("DEMO")
        assert usd.implied_growth
        assert usd.implied_growth == pytest.approx(
            implied_growth(hist, assumptions_from_history(hist), usd.price))

        assert eur.currency == "EUR" and eur.price_basis == "last close"
        assert math.isfinite(eur.value_per_share) and math.isfinite(eur.price)
        assert math.isnan(eur.margin_of_safety) and math.isnan(eur.upside)
        assert eur.implied_growth == ()
        assert "EUR" in eur.error and "USD" in eur.error and "no FX rate" in eur.error

        path = euro_filer.write_csv(rows, tmp_path / "screen.csv")
        with path.open(encoding="utf-8") as f:
            _, eur_csv = csv.DictReader(f)
        assert eur_csv["currency"] == "EUR" and eur_csv["error"] == eur.error
        assert float(eur_csv["value_per_share"]) == pytest.approx(eur.value_per_share)
        assert float(eur_csv["price"]) == pytest.approx(eur.price)
        assert eur_csv["margin_of_safety"] == eur_csv["upside"] == eur_csv["implied_growth"] == ""

    @pytest.mark.parametrize("age_days", [180, 390])
    def test_today_screen_exports_valuation_date_note(self, parts, monkeypatch, tmp_path, age_days):
        service, _ = parts
        hist = service.company("DEMO")
        today = date.today()
        hist.latest().period_end = (today - timedelta(days=age_days)).isoformat()
        monkeypatch.setattr(service, "company", lambda _: hist)
        monkeypatch.setattr(service, "_now", lambda: datetime.combine(today, datetime.min.time()))

        (row,) = service.screen(["DEMO"], None, as_of_today=True)
        years, expected_note = valuation_years(hist, today)
        assumptions = replace(assumptions_from_history(hist), valuation_years=years)
        assert row.value_per_share == pytest.approx(value(hist, assumptions).value_per_share)
        assert row.note == expected_note
        if age_days == 390:
            assert "over a year" in row.note
        else:
            assert row.note == ""
        path = service.write_csv([row], tmp_path / "screen.csv")
        with path.open(encoding="utf-8") as f:
            assert next(csv.DictReader(f))["note"] == expected_note


class TestSaved:
    def test_save_then_reopen_and_see_a_restatement(self, parts):
        service, facts = parts
        hist = service.company("DEMO")
        a = Assumptions(revenue_growth=[0.08, 0.07, 0.06, 0.05, 0.04])
        result = value(hist, a)
        price = service.price("DEMO", "file")
        vid = service.save(hist, a, result, price)
        record, assumptions, today, note = service.reopen(vid)
        assert assumptions == a and "unchanged" in note
        assert record.payload["result"]["value_per_share"] == pytest.approx(result.value_per_share)
        assert record.payload["price"]["basis"] == "last close"
        assert record.payload["price"]["currency"] == "USD"
        assert record.payload["price"]["margin_of_safety"] == pytest.approx(
            1 - 300.0 / result.value_per_share)
        assert record.payload["price"]["upside"] == pytest.approx(result.value_per_share / 300 - 1)
        assert record.payload["price"]["implied_growth"] == pytest.approx(implied_growth(hist, a, 300))
        assert record.payload["price"]["implied_wacc"] == pytest.approx(implied_wacc(hist, a, 300))
        # A later 10-K restates FY2025 revenue: the record says the filings changed.
        doc = companyfacts()
        doc["facts"]["us-gaap"]["RevenueFromContractWithCustomerExcludingAssessedTax"]["units"][
            "USD"].append({**flow(2025, 1010.0, "A25"), "accn": "A26", "filed": "2026-03-01"})
        doc["facts"]["us-gaap"].update(
            {k: {"units": v} for k, v in FakeSec.shares.items()})
        facts.save_facts(1234, "DEMO Corp", facts_from_companyfacts(doc), NOW)
        _record, _a, today, note = service.reopen(vid)
        assert "changed" in note and today.latest().revenue == 1010.0

    def test_unpriced_valuations_save_too(self, parts):
        service, _ = parts
        hist = service.company("DEMO")
        vid = service.save(hist, Assumptions(), value(hist, Assumptions()), None)
        assert service.saved()[0].id == vid and service.saved()[0].payload["price"] is None

    def test_save_foreign_filer_with_dollar_and_euro_prices(self, euro_filer):
        hist = euro_filer.company("AAPL")
        a = assumptions_from_history(hist)
        result = value(hist, a)
        dollars = euro_filer.price("DEMO", "file")
        euros = Price(300.0, "typed", "manual", datetime.now(), currency="EUR")
        euro_filer.save(hist, a, result, dollars)
        euro_filer.save(hist, a, result, euros)
        in_euros, in_dollars = euro_filer.saved()
        price = in_dollars.payload["price"]
        assert in_dollars.payload["currency"] == "EUR"
        assert price["currency"] == "USD" and price["value"] == pytest.approx(300.0)
        assert price["margin_of_safety"] is None and price["upside"] is None
        assert price["implied_growth"] == price["implied_wacc"] == []

        price = in_euros.payload["price"]
        assert price["currency"] == "EUR"
        assert price["margin_of_safety"] == pytest.approx(1 - 300 / result.value_per_share)
        assert price["upside"] == pytest.approx(result.value_per_share / 300 - 1)
        assert price["implied_growth"] and price["implied_wacc"]
        assert price["implied_growth"] == pytest.approx(implied_growth(hist, a, 300))
        assert price["implied_wacc"] == pytest.approx(implied_wacc(hist, a, 300))

    def test_reopen_a_record_saved_before_prices_had_currency(self, parts):
        service, _ = parts
        hist = service.company("DEMO")
        a = Assumptions()
        service.save(hist, a, value(hist, a), service.price("DEMO", "file"))
        current = service.saved()[0]
        del current.payload["price"]["currency"]
        vid = service._store.save(current.ticker, current.company, current.payload, datetime.now())

        record, assumptions, reopened, note = service.reopen(vid)
        assert assumptions == a and reopened is not None and "unchanged" in note
        assert "currency" not in record.payload["price"]
        assert record.payload["price"]["value"] == pytest.approx(300.0)


class TestHelpers:
    def test_price_gap(self):
        assert price_gap("USD", "USD") == ""
        message = price_gap("EUR", "USD")
        assert "EUR" in message and "USD" in message and "no FX rate" in message

    def test_the_valuation_date(self, parts):
        hist = parts[0].company("DEMO")
        s, note = valuation_years(hist, date(2026, 3, 27))
        assert s == pytest.approx((date(2026, 3, 27) - date(2025, 9, 27)).days / 365.25)
        assert note == ""
        s, note = valuation_years(hist, date(2026, 10, 21))
        assert s == 0.0 and "over a year" in note

    def test_a_refusal_lists_every_reason(self):
        from quant_hub.data.fundamentals import FinancialHistory
        h = FinancialHistory()
        h.note_missing("revenue", "no revenue tag")
        h.note_missing("total_debt", "no debt tags")
        with pytest.raises(ValuationError) as info:
            value(h, Assumptions())
        text = refusal(info.value)
        assert "no revenue tag" in text and "no debt tags" in text and "shares" in text

    def test_the_fingerprint_follows_the_numbers(self, parts):
        hist = parts[0].company("DEMO")
        before = hist.fingerprint()
        assert parts[0].company("DEMO").fingerprint() == before
        hist.latest().revenue += 1.0
        assert hist.fingerprint() != before


def test_a_v4_store_migrates_to_v5_with_a_backup(tmp_path):
    path = tmp_path / "market_data.db"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, "
                     "applied_at TEXT NOT NULL, backup TEXT)")
        conn.execute("INSERT INTO schema_migrations VALUES (4, 'earlier', NULL)")
    result = prepare_store(path)
    assert (result.migrated_from, result.version) == (4, SCHEMA_VERSION) and result.backup
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT name FROM sqlite_master WHERE name='valuations'").fetchall()
    store = ValuationStore(path)
    vid = store.save("DEMO", "DEMO Corp", {"x": 1}, NOW, notes="first")
    store.save_notes(vid, "edited")
    assert store.load(vid).notes == "edited" and store.load(vid).payload == {"x": 1}
    store.close()
