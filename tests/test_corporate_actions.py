"""Dividends and short interest (S2, DVD, SI, D140): the figures, the
provider's parsing, the store's upserts, the service, and the migration."""
import sqlite3
from datetime import date, datetime

import pandas as pd
import pytest

from quant_hub.data.dividends import DividendRecord, summarize, yield_series
from quant_hub.data.short_interest import ShortInterest, rows
from quant_hub.providers.massive import MassiveError
from quant_hub.services.corporate_actions import CorporateActionsService
from quant_hub.services.workstation import WorkstationService
from quant_hub.storage.bar_store import BarStore, InstrumentKey
from quant_hub.storage.corporate_store import DIVIDENDS, SHORT_INTEREST, CorporateStore
from quant_hub.storage.schema import SCHEMA_VERSION, prepare_store
from test_massive import Server, client

AS_OF = date(2026, 11, 27)
COVERS = date(2024, 11, 28)         # two years before a fetch on Nov 28, 2026


def dividend(ex, amount, kind="recurring", frequency=4, cash=None):
    return DividendRecord(f"id-{ex}", date.fromisoformat(ex), amount if cash is None else cash,
                          amount, "USD", None, None, None, frequency, kind)


def history():
    """Quarterly 0.83 in 2025, 0.91 in 2026, and a special 1.00."""
    q2025 = [dividend(d, 0.83) for d in ("2025-02-19", "2025-05-21", "2025-08-21", "2025-11-20")]
    q2026 = [dividend(d, 0.91) for d in ("2026-02-18", "2026-05-20", "2026-08-20", "2026-11-19")]
    return [*q2025, dividend("2025-12-01", 1.00, "special", 0), *q2026]


CLOSES = pd.Series([380.0, 390.0, 400.0],
                   index=pd.to_datetime(["2025-11-28", "2026-05-29", "2026-11-27"]))


# ----------------------------------------------------------------- figures
def test_the_yields_and_the_frequency():
    s = summarize(history(), CLOSES, AS_OF, COVERS)
    assert s.close == 400.0 and s.trailing.value == pytest.approx(4 * 0.91 + 1.00)
    assert s.yield_12m.value == pytest.approx(4.64 / 400)
    assert s.indicated.value == pytest.approx(3.64)
    assert s.indicated.note == "0.9100 (2026-11-19) × 4 a year"
    assert s.indicated_yield.value == pytest.approx(3.64 / 400)
    assert s.frequency == "Quarterly"


def test_growth_needs_its_base_year_in_the_history():
    s = summarize(history(), CLOSES, AS_OF, COVERS)
    assert s.growth_1y.value == pytest.approx(3.64 / 3.32 - 1)     # the special isn't a rate
    assert s.growth_3y.value is None
    assert s.growth_3y.note == ("needs dividends back to 2022-11-29; the stored history "
                                "covers from 2024-11-28")
    late = summarize(history(), CLOSES, AS_OF, date(2025, 1, 1)).growth_1y
    assert late.value is None and "needs dividends back to 2024-11-28" in late.note


def test_a_company_that_began_paying_has_no_meaningful_growth():
    new = [d for d in history() if d.ex_date.year == 2026]
    g = summarize(new, CLOSES, AS_OF, COVERS).growth_1y
    assert g.value is None and g.note == "n/m: no recurring dividends in the year to 2025-11-27"


def test_figures_without_a_close_or_a_recurring_dividend():
    s = summarize(history(), None, AS_OF, COVERS)
    assert s.close is None and s.yield_12m.note == "no stored close"
    only_special = summarize([dividend("2026-06-01", 2.0, "special", 0)], CLOSES, AS_OF, COVERS)
    assert only_special.indicated.note == "no recurring dividend" and only_special.frequency == "—"


def test_the_yield_chart_starts_where_the_trailing_year_is_whole():
    series = yield_series(history(), CLOSES, COVERS)
    assert list(series.index) == list(pd.to_datetime(["2025-11-28", "2026-05-29",
                                                      "2026-11-27"]))
    assert series.iloc[-1] == pytest.approx(4.64 / 400)
    assert series.iloc[0] == pytest.approx(3.32 / 380)
    assert yield_series(history(), None, COVERS).empty


def test_short_interest_changes_and_closes():
    reports = [ShortInterest(date(2026, 10, 31), 55e6, 22e6, 2.5),
               ShortInterest(date(2026, 10, 15), 50e6, 20e6, 2.5),
               ShortInterest(date(2026, 11, 14), 60e6, 20e6, 3.0)]
    out = rows(reports, CLOSES)
    assert [r.report.settled.day for r in out] == [15, 31, 14]
    assert out[0].change is None and out[1].change == pytest.approx(5e6)
    assert out[2].change_pct == pytest.approx(60 / 55 - 1)
    assert out[2].close == 390.0                                     # the May close, the last stored
    assert rows([ShortInterest(date(2026, 11, 14), None, None, None)], None)[0].close is None


# ---------------------------------------------------------------- provider
def test_the_provider_keeps_every_dividend_field():
    body = {"status": "OK", "results": [
        {"id": "E1", "ticker": "MSFT", "cash_amount": 1.82, "split_adjusted_cash_amount": 0.91,
         "currency": "USD", "declaration_date": "2026-09-15", "ex_dividend_date": "2026-11-19",
         "record_date": "2026-11-19", "pay_date": "2026-12-11", "frequency": 4,
         "distribution_type": "recurring"},
        {"id": "E2", "ex_dividend_date": "2026-12-31", "cash_amount": 0.91},   # not yet ex
        {"ex_dividend_date": "2025-06-01", "split_adjusted_cash_amount": 2.0,
         "distribution_type": "special", "frequency": 0}]}
    server = Server((200, body))
    records = client(server).dividend_records("MSFT")
    assert [r.id for r in records] == ["E1", "2025-06-01:2.0"]
    first = records[0]
    assert (first.cash, first.split_adjusted, first.paid, first.frequency, first.kind) == (
        1.82, 0.91, date(2026, 12, 11), 4, "recurring")
    assert "ticker=MSFT" in server.requests[0].full_url
    assert "/stocks/v1/dividends" in server.requests[0].full_url


def test_the_provider_reads_short_interest_oldest_first():
    body = {"status": "OK", "results": [
        {"settlement_date": "2026-11-14", "short_interest": 60000000,
         "avg_daily_volume": 20000000, "days_to_cover": 3.0, "ticker": "MSFT"},
        {"settlement_date": "2026-10-31", "avg_daily_volume": 22000000, "days_to_cover": 2.5},
        {"short_interest": 1}]}
    reports = client(Server((200, body))).short_interest("MSFT")
    assert [r.settled for r in reports] == [date(2026, 10, 31), date(2026, 11, 14)]
    assert reports[0].shares is None and reports[1].days_to_cover == 3.0


# ------------------------------------------------------------------- store
def test_a_refetch_upserts_and_the_history_accumulates():
    store = CorporateStore(":memory:")
    store.save_dividends("massive", "msft", history(), datetime(2026, 11, 28), COVERS)
    newer = [dividend("2026-11-19", 0.92)]                       # a correction, and only that
    store.save_dividends("massive", "MSFT", newer, datetime(2027, 3, 1), date(2025, 3, 1))
    stored = store.dividends("massive", "MSFT")
    assert len(stored) == 9                                     # the older ones are kept
    assert next(d for d in stored if d.ex_date == date(2026, 11, 19)).split_adjusted == 0.92
    assert store.fetched("massive", "MSFT", DIVIDENDS) == (datetime(2027, 3, 1), COVERS)
    assert store.fetched("massive", "MSFT", SHORT_INTEREST) is None
    store.save_short_interest("massive", "MSFT", [ShortInterest(date(2026, 11, 14), 6e7, None,
                                                                3.0)],
                              datetime(2026, 11, 28), COVERS)
    assert store.short_interest("massive", "MSFT")[0].avg_daily_volume is None
    store.close()


def test_version_15_gains_the_corporate_tables_shaped_like_a_new_files(tmp_path):
    from test_schema import clock, seeded_store
    from test_schema import rows as sql_rows
    old, new = tmp_path / "old.db", tmp_path / "new.db"
    seeded_store(old, version=15)
    result = prepare_store(old, clock)
    assert (result.migrated_from, result.version) == (15, SCHEMA_VERSION) and result.backup.is_file()
    prepare_store(new, clock)
    CorporateStore(new).close()
    sql = ("SELECT type, name, sql FROM sqlite_master WHERE name IN ('dividends', "
           "'short_interest', 'corporate_fetches') ORDER BY name")
    shapes = [sql_rows(p, sql) for p in (old, new)]
    assert shapes[0] == shapes[1] and len(shapes[0]) == 3
    with sqlite3.connect(old) as conn:
        assert conn.execute("SELECT COUNT(*) FROM dividends").fetchone() == (0,)


# ----------------------------------------------------------------- service
class FakeMassive:
    def __init__(self, fail=False):
        self.fail, self.calls = fail, []

    def dividend_records(self, ticker):
        self.calls.append(f"dividends {ticker}")
        if self.fail:
            raise MassiveError("Massive returned HTTP 429 for MSFT: over the rate limit")
        return history()

    def short_interest(self, ticker):
        self.calls.append(f"short interest {ticker}")
        return [ShortInterest(date(2026, 11, 14), 6e7, 2e7, 3.0)]


@pytest.fixture
def workstation(tmp_path):
    bars = BarStore(tmp_path / "store.db")
    frame = pd.DataFrame({"open": CLOSES, "high": CLOSES, "low": CLOSES, "close": CLOSES,
                          "volume": 1e6}, index=CLOSES.index)
    bars.insert_bars(InstrumentKey("MSFT"), "massive", "1 day", frame)
    return WorkstationService(bars)


def test_the_service_fetches_on_request_and_reads_the_store_otherwise(workstation):
    store, massive = CorporateStore(":memory:"), FakeMassive()
    svc = CorporateActionsService(store, massive, workstation, now=lambda: datetime(2026, 11, 28))
    with pytest.raises(ValueError, match="no dividends stored for MSFT: press Fetch from Massive"):
        svc.dividends("msft")
    data = svc.dividends("msft", refresh=True)
    assert massive.calls == ["dividends MSFT"] and len(data.dividends) == 9
    assert data.covers_from == COVERS and data.fetched_at == datetime(2026, 11, 28)
    assert data.closes.iloc[-1] == 400.0
    assert data.closes_note == "MSFT closes from MASSIVE, traded, through 2026-11-27"
    again = svc.dividends("MSFT")
    assert massive.calls == ["dividends MSFT"] and len(again.dividends) == 9
    reports = svc.short_interest("MSFT", refresh=True).short_interest
    assert reports[0].days_to_cover == 3.0
    store.close()


def test_without_a_key_or_with_a_failed_fetch(workstation):
    store = CorporateStore(":memory:")
    keyless = CorporateActionsService(store, None, workstation)
    assert not keyless.has_key
    with pytest.raises(MassiveError, match=r"\[massive\] key"):
        keyless.dividends("MSFT", refresh=True)
    CorporateActionsService(store, FakeMassive(), workstation,
                            now=lambda: datetime(2026, 11, 28)).dividends("MSFT", refresh=True)
    failed = CorporateActionsService(store, FakeMassive(fail=True), workstation
                                     ).dividends("MSFT", refresh=True)
    assert failed.note.startswith("the fetch failed (Massive returned HTTP 429")
    assert len(failed.dividends) == 9
    assert keyless.dividends("MSFT").dividends == failed.dividends     # stored: no key needed
    store.close()


# ---------------------------------------------- what Massive served (B5, D162)
def since_2004():
    """Quarterly dividends from 2004, a cent more each year: the shape of
    what Massive served for MSFT on 2026-12-04."""
    return [dividend(f"{y}-{m:02d}-15", round(0.10 + 0.01 * (y - 2004), 2))
            for y in range(2004, 2027) for m in (2, 5, 8, 11) if date(y, m, 15) <= AS_OF]


class Served(FakeMassive):
    """Massive serving the records it's given."""

    def __init__(self, dividends=(), reports=()):
        super().__init__()
        self._dividends, self._reports = list(dividends), list(reports)

    def dividend_records(self, ticker):
        return self._dividends

    def short_interest(self, ticker):
        return self._reports


def test_a_fetch_covers_from_the_earliest_record_it_served(workstation):
    # Records from 2004: the history covers from the first, not two years
    # back, so the 3-year growth has its base year.
    store = CorporateStore(":memory:")
    svc = CorporateActionsService(store, Served(since_2004()), workstation,
                                  now=lambda: datetime(2026, 11, 28))
    data = svc.dividends("MSFT", refresh=True)
    assert data.covers_from == date(2004, 2, 15)
    growth = summarize(data.dividends, CLOSES, AS_OF, data.covers_from).growth_3y
    assert growth.value == pytest.approx((0.32 / 0.29) ** (1 / 3) - 1)
    assert summarize(data.dividends, CLOSES, AS_OF, COVERS).growth_3y.value is None  # D140's
    reports = [ShortInterest(date(2017, 12, 29), 5e7, 2e7, 2.5),
               ShortInterest(date(2026, 11, 14), 6e7, 2e7, 3.0)]
    svc = CorporateActionsService(store, Served(reports=reports), workstation,
                                  now=lambda: datetime(2026, 11, 28))
    assert svc.short_interest("MSFT", refresh=True).covers_from == date(2017, 12, 29)
    store.close()


def test_a_fetch_of_less_than_two_years_still_covers_two_years_back(workstation):
    # A year of records (history() starts 2025-02-19): it never claims less
    # than D140 did.
    store = CorporateStore(":memory:")
    svc = CorporateActionsService(store, Served(history()), workstation,
                                  now=lambda: datetime(2026, 11, 28))
    assert svc.dividends("MSFT", refresh=True).covers_from == COVERS
    store.close()


def test_a_store_fetched_before_reads_from_its_earliest_record(workstation):
    # Before D162 a fetch recorded two years back, whatever it served. The
    # records are all there, so the store reads from the earliest: no refetch.
    store = CorporateStore(":memory:")
    store.save_dividends("massive", "MSFT", since_2004(), datetime(2026, 11, 28), COVERS)
    store.save_short_interest("massive", "MSFT", [ShortInterest(date(2017, 12, 29), 5e7, 2e7,
                                                                2.5)], datetime(2026, 11, 28),
                              COVERS)
    keyless = CorporateActionsService(store, None, workstation)
    assert keyless.dividends("MSFT").covers_from == date(2004, 2, 15)
    assert keyless.short_interest("MSFT").covers_from == date(2017, 12, 29)
    store.close()
