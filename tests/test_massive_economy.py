"""Massive's economy data (F1, D145), following ``providers/massive_economy.py``'s
validation plan: parsing, the catalog, the real yields, the timing, the
client's call, the service, and the Regression page's reading of them.

Every number here is synthetic: Massive's data stays out of the repository
(its terms bar redistribution).
"""

import hashlib
import json
import logging
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from quant_hub.data.aligned import TREASURY_CLOSE, UNKNOWN, US_CLOSE, Timing, gap_hours
from quant_hub.data.return_distribution import Frequency
from quant_hub.data.series import FetchedSeries
from quant_hub.data.types import PriceBasis
from quant_hub.providers import massive_economy as economy
from quant_hub.providers.massive import MassiveError
from quant_hub.services.external_data import (
    ECONOMY_STALE_AFTER,
    NO_MASSIVE_KEY,
    ExternalDataService,
)
from quant_hub.services.regression import (
    RegressionRequest,
    RegressionService,
    RegressorSpec,
)
from quant_hub.services.workstation import WorkstationService
from quant_hub.storage.bar_store import BarStore, InstrumentKey
from quant_hub.storage.series_store import SeriesStore
from tests.test_massive import KEY, Server, client
from tests.test_regression_service import DAYS, FakeMarket, frame

T0 = datetime(2026, 12, 2, 18, 0)
CATALOG = economy.CATALOG


def fields(endpoint):
    return [e.field for e in CATALOG.values() if e.endpoint == endpoint]


# ---------------------------------------------------------------- parsing
def test_parsing_keeps_each_catalog_field_drops_nulls_and_sorts():
    rows = [{"date": "2026-11-03", "yield_10_year": 4.2, "yield_2_year": None},
            {"date": "2026-11-02", "yield_10_year": 4.1, "yield_2_year": 3.9,
             "yield_1_month": None, "yield_6_month": 4.0}]
    parsed = {s.meta.series: s for s in economy.parse_endpoint("treasury-yields", rows)}
    # The 1-month is null throughout; the 6-month isn't in the catalog
    # (Massive's docs list it, its reply doesn't carry it); the rest are absent.
    assert set(parsed) == {"yield_10_year", "yield_2_year"}
    ten = parsed["yield_10_year"]
    assert ten.dates == ("2026-11-02", "2026-11-03") and ten.values == (4.1, 4.2)
    assert parsed["yield_2_year"].dates == ("2026-11-02",)
    assert (ten.meta.source, ten.meta.unit, ten.meta.frequency) == (economy.SOURCE, "percent",
                                                                     "daily")
    assert ten.meta.note == "FRED DGS10; taken 15:30 New York"
    assert "Treasury" in ten.meta.citation and ten.meta.citation.endswith(
        "via Massive's economy data")


@pytest.mark.parametrize("endpoint, rows, match", [
    ("inflation", [{"date": "2026-10", "cpi": 1.0}], "ISO date"),
    ("inflation", [{"cpi": 1.0}], "ISO date"),
    ("inflation", ["2026-10-01"], "ISO date"),
    ("inflation", [{"date": "2026-10-01", "cpi": "1.0"}], "isn't a number"),
    ("inflation", [{"date": "2026-10-01", "cpi": True}], "isn't a number"),
    ("inflation", [{"date": "2026-10-01", "cpi": float("nan")}], "isn't a number"),
    ("inflation", [{"date": "2026-10-01", "cpi": 1.0}, {"date": "2026-10-01", "cpi": 2.0}],
     "twice"),
    ("gdp", [], "isn't an economy endpoint"),
    ("derived", [], "isn't an economy endpoint"),
])
def test_a_reply_that_cant_be_read_says_what_is_wrong(endpoint, rows, match):
    with pytest.raises(MassiveError, match=match):
        economy.parse_endpoint(endpoint, rows)


# ---------------------------------------------------------------- catalog
def test_the_catalog_names_every_series_in_full():
    assert len(CATALOG) == 32
    counts = {endpoint: len(fields(endpoint)) for endpoint in (*economy.ENDPOINTS, economy.DERIVED)}
    assert counts == {"treasury-yields": 7, "inflation-expectations": 7, "inflation": 5,
                      "labor-market": 4, "funding-conditions": 7, "derived": 2}
    for entry in CATALOG.values():
        meta = entry.meta()                 # validates the id, unit and frequency
        assert meta.note.startswith(f"FRED {entry.fred_id}") and entry.publisher
        assert isinstance(entry.timing, Timing)
        daily = entry.endpoint in ("treasury-yields", "funding-conditions")
        assert meta.frequency == ("daily" if daily else "monthly")
    assert {e.fred_id for e in CATALOG.values() if e.endpoint == "treasury-yields"} == {
        "DGS1MO", "DGS3MO", "DGS1", "DGS2", "DGS5", "DGS10", "DGS30"}
    assert CATALOG["cpi"].fred_id == "CPIAUCSL"        # adjusted, whatever Massive's docs say
    assert CATALOG["market_10_year"].fred_id == "T10YIEM"   # a monthly average
    assert {e.unit for e in CATALOG.values()} == {"percent", "index"}
    assert CATALOG["job_openings"].unit == "index" and CATALOG["unemployment_rate"].unit == "percent"
    assert "New York Fed" in CATALOG["secured_overnight_financing_rate"].citation


# ----------------------------------------------------------------- timing
def test_the_curve_closes_half_an_hour_before_stocks_all_year():
    assert economy.timing("yield_10_year") == Timing(TREASURY_CLOSE)
    dates = pd.to_datetime(["2026-01-15", "2026-07-15"])      # standard and daylight time
    assert list(gap_hours(US_CLOSE, TREASURY_CLOSE, dates)) == [0.5, 0.5]


@pytest.mark.parametrize("series, close, averaged, released", [
    ("effective_fed_funds_rate", None, True, ""),     # a median of the day's trades
    ("secured_overnight_financing_rate", None, True, ""),
    ("fed_funds_target_lower", None, False, ""),      # set by the Fed
    ("interest_on_reserve_balances", None, False, ""),
    ("market_10_year", None, True, ""),               # a month's average of daily values
    ("model_10_year", None, False, ""),               # one model reading a month
    ("cpi", None, True, economy.CPI_LAG),
    ("pce_core", None, True, economy.PCE_LAG),
    ("unemployment_rate", None, False, economy.JOBS_LAG),
    ("job_openings", None, False, economy.JOLTS_LAG),
    ("real_10_year", None, True, ""),
])
def test_each_series_says_when_its_value_is_taken_and_known(series, close, averaged, released):
    assert economy.timing(series) == Timing(close, averaged, released)


def test_an_unknown_series_has_unknown_timing():
    assert economy.timing("yield_7_year") == UNKNOWN


# ------------------------------------------------------------ real yields
def test_a_real_yield_is_the_months_average_yield_less_its_breakeven():
    nominal = [("2026-09-01", 4.0), ("2026-09-02", 4.2), ("2026-10-01", 4.5), ("2026-12-01", 5.0)]
    breakeven = [("2026-10-01", 2.4), ("2026-09-01", 2.3), ("2026-11-01", 2.2)]
    real = economy.real_yield("real_10_year", nominal, breakeven)
    # November has no nominal day and December no breakeven: both left out.
    assert real.dates == ("2026-09-01", "2026-10-01")
    assert real.values == pytest.approx((1.8, 2.1))
    assert real.meta.frequency == "monthly" and "derived" in real.meta.note
    assert economy.real_yield("real_5_year", nominal, []) is None
    with pytest.raises(ValueError, match="derived"):
        economy.real_yield("yield_10_year", nominal, breakeven)


def test_the_derivation_recovers_the_average_real_yield_within_the_rounding():
    """Averaging is linear: when the breakeven averages y - r over the same
    days, the month's mean y less it is the mean r exactly, and rounding the
    breakeven to two decimals moves it by at most 0.005."""
    rng = np.random.default_rng(7)
    days = pd.bdate_range("2026-01-01", "2026-12-31")
    real = 2.0 + np.cumsum(rng.normal(0, 0.04, len(days)))
    nominal = real + 2.3 + np.cumsum(rng.normal(0, 0.02, len(days)))
    iso = [f"{d:%Y-%m-%d}" for d in days]
    months = sorted({d[:7] for d in iso})
    exact, rounded, truth = [], [], {}
    for month in months:
        index = [i for i, d in enumerate(iso) if d.startswith(month)]
        breakeven = float(np.mean(nominal[index] - real[index]))
        exact.append((f"{month}-01", breakeven))
        rounded.append((f"{month}-01", round(breakeven, 2)))
        truth[f"{month}-01"] = float(np.mean(real[index]))
    pairs = list(zip(iso, nominal.tolist(), strict=True))
    got = economy.real_yield("real_10_year", pairs, exact)
    assert got.values == pytest.approx([truth[d] for d in got.dates], abs=1e-6)
    got = economy.real_yield("real_10_year", pairs, rounded)
    assert max(abs(v - truth[d]) for d, v in zip(got.dates, got.values, strict=True)) <= 0.005 + 1e-6


# ----------------------------------------------------------------- client
def test_the_client_reads_every_page_and_hashes_the_bytes():
    first = {"status": "OK", "results": [{"date": "2026-09-01", "cpi": 1.0}],
             "next_url": "https://api.massive.com/fed/v1/inflation?cursor=abc"}
    second = {"status": "OK", "results": [{"date": "2026-10-01", "cpi": 2.0}]}
    server = Server((200, first), (200, second))
    rows, sha = client(server).economy("inflation")
    assert [r["date"] for r in rows] == ["2026-09-01", "2026-10-01"]
    assert sha == hashlib.sha256(json.dumps(first).encode() + json.dumps(second).encode()).hexdigest()
    url = server.requests[0].full_url
    assert "/fed/v1/inflation?" in url and "limit=50000" in url and "sort=date.asc" in url
    assert KEY not in url and server.requests[0].get_header("Authorization") == f"Bearer {KEY}"


def test_the_client_refuses_an_odd_endpoint_and_a_foreign_page():
    with pytest.raises(MassiveError, match="isn't an economy endpoint"):
        client(Server()).economy("../v2/aggs")
    server = Server((200, {"status": "OK", "results": [], "next_url": "https://elsewhere.test/x"}))
    with pytest.raises(MassiveError, match="outside"):
        client(server).economy("inflation")


def test_economy_calls_are_spaced_like_every_other_massive_call():
    sleeps = []
    reply = (200, {"status": "OK", "results": []})
    shared = client(Server(reply, reply), sleeps)
    shared.economy("inflation")
    shared.economy("labor-market")
    assert len(sleeps) == 1 and sleeps[0] > 10


# ---------------------------------------------------------------- service
def reply(endpoint):
    """A synthetic reply carrying every catalog field of ``endpoint``."""
    daily = endpoint in ("treasury-yields", "funding-conditions")
    days = (["2026-10-01", "2026-10-02", "2026-11-02"] if daily
            else ["2026-10-01", "2026-11-01"])
    return [{"date": d, **{f: 1.0 + i + 0.1 * j for j, f in enumerate(fields(endpoint))}}
            for i, d in enumerate(days)]


class FakeEconomy:
    def __init__(self, failing=(), drop=()):
        self.asked, self.failing, self.drop = [], set(failing), set(drop)

    def economy(self, endpoint):
        self.asked.append(endpoint)
        if endpoint in self.failing:
            raise MassiveError("couldn't reach Massive: offline")
        rows = [{k: v for k, v in r.items() if k not in self.drop} for r in reply(endpoint)]
        return rows, hashlib.sha256(endpoint.encode()).hexdigest()


@pytest.fixture
def setup():
    store = SeriesStore(":memory:")
    clock, fake = {"now": T0}, FakeEconomy()
    service = ExternalDataService(store, now=lambda: clock["now"], massive=fake)
    yield service, fake, clock
    store.close()


def test_a_refresh_fetches_each_endpoint_then_derives_the_real_yields(setup):
    service, fake, _ = setup
    outcomes = service.refresh_economy()
    assert [(o.dataset, o.status) for o in outcomes] == [
        *((e, "fetched") for e in economy.ENDPOINTS), ("derived", "fetched")]
    assert fake.asked == list(economy.ENDPOINTS)
    assert {r.meta.series for r in service.catalog(economy.SOURCE)} == set(CATALOG)
    ten = service.series(economy.SOURCE, "yield_10_year").values
    breakeven = service.series(economy.SOURCE, "market_10_year").values
    real = service.series(economy.SOURCE, "real_10_year").values
    october = ten[ten.index.month == 10].mean()
    assert real.iloc[0] == pytest.approx(october - breakeven.iloc[0])
    assert service.series(economy.SOURCE, "cpi").meta.note.endswith(economy.CPI_LAG)


def test_a_fresh_copy_isnt_fetched_again_until_stale_or_forced(setup):
    service, fake, clock = setup
    service.refresh_economy()
    fake.asked.clear()
    clock["now"] = T0 + ECONOMY_STALE_AFTER
    outcomes = service.refresh_economy()
    assert {o.status for o in outcomes} == {"fresh"} and fake.asked == []
    assert "derived" not in {o.dataset for o in outcomes}
    clock["now"] = T0 + ECONOMY_STALE_AFTER + timedelta(minutes=1)
    assert {o.status for o in service.refresh_economy()} == {"fetched"}
    assert {o.status for o in service.refresh_economy(force=True)} == {"fetched"}


def test_a_failed_endpoint_keeps_its_stored_copy_and_the_rest_still_fetch(setup):
    service, fake, clock = setup
    service.refresh_economy()
    fake.failing = {"inflation"}
    clock["now"] = T0 + timedelta(days=2)
    outcomes = {o.dataset: o for o in service.refresh_economy()}
    assert outcomes["inflation"].status == "failed"
    assert "stored copy stays" in outcomes["inflation"].message
    assert outcomes["labor-market"].status == "fetched" and outcomes["derived"].status == "fetched"
    assert len(service.series(economy.SOURCE, "cpi").values) == 2


def test_a_field_the_reply_lacks_is_named(setup, caplog):
    service, fake, _ = setup
    fake.drop = {"pce_spending"}
    with caplog.at_level(logging.WARNING):
        service.refresh_economy()
    assert any("no values for pce_spending" in r.getMessage() for r in caplog.records)
    assert service.timing(economy.SOURCE, "pce_spending") == CATALOG["pce_spending"].timing


def test_without_a_key_it_says_how_to_set_one():
    store = SeriesStore(":memory:")
    blind = ExternalDataService(store)
    assert not blind.has_massive_key
    with pytest.raises(MassiveError) as error:
        blind.refresh_economy()
    assert str(error.value) == NO_MASSIVE_KEY
    with pytest.raises(LookupError, match="Fetch economy data"):
        blind.series(economy.SOURCE, "yield_10_year")
    store.close()


def test_the_service_serves_each_sources_timing(setup):
    service, *_ = setup
    assert service.timing(economy.SOURCE, "yield_2_year").close == TREASURY_CLOSE
    assert service.timing("french", "ff3.mkt_rf") == Timing(US_CLOSE)
    assert service.timing("shiller", "sp.price") == Timing(None, averaged=True)
    assert service.timing("file", "anything") == UNKNOWN


# ------------------------------------------------------------- regression
@pytest.fixture
def regression(tmp_path):
    db = tmp_path / "store.db"
    rng = np.random.default_rng(1)
    bars = BarStore(db)
    bars.insert_bars(InstrumentKey("IEF"), "massive", "1 day",
                     frame(100 * np.exp(np.cumsum(rng.normal(0, 0.004, len(DAYS))))),
                     PriceBasis.ADJUSTED)
    iso = tuple(d.strftime("%Y-%m-%d") for d in DAYS)
    months = tuple(m.strftime("%Y-%m-01") for m in pd.date_range("2010-01-01", periods=180,
                                                                   freq="MS"))

    def stored(series, dates, values):
        return FetchedSeries(CATALOG[series].meta(), dates, tuple(float(v) for v in values))
    series = SeriesStore(db)
    series.save([
        stored("yield_10_year", iso, 4 + np.cumsum(rng.normal(0, 0.05, len(DAYS)))),
        stored("effective_fed_funds_rate", iso, 4 + np.cumsum(rng.normal(0, 0.01, len(DAYS)))),
        stored("cpi", months, 250 * np.exp(np.cumsum(rng.normal(0.002, 0.002, 180)))),
        stored("pce", months, 110 * np.exp(np.cumsum(rng.normal(0.002, 0.002, 180)))),
    ], T0, "sha")
    return RegressionService(WorkstationService(bars), ExternalDataService(series), FakeMarket())


def test_the_regression_lists_them_as_economy_series(regression):
    choices = {c.key: c for c in regression.choices()}
    assert {"Economy · yield_10_year", "Economy · cpi"} <= set(choices)
    assert choices["Economy · yield_10_year"].unit == "percent"
    assert not choices["Economy · yield_10_year"].is_price and choices["Economy · cpi"].is_price


def test_a_yield_is_a_rate_taken_at_1530_and_needs_no_shift(regression):
    result = regression.run(RegressionRequest("IEF", (RegressorSpec("Economy · yield_10_year"),)))
    assert result.fit.shifts == {"Economy · yield_10_year": ()}
    assert "within an hour" in result.shift_reasons["Economy · yield_10_year"]
    fact = {f.key: f for f in result.inputs}["Economy · yield_10_year"]
    assert (fact.source, fact.what, fact.note) == (economy.SOURCE, "percent",
                                                  "taken 15:30 New York")
    assert not any("averages" in note for note in result.notes)


def test_a_funding_rate_has_no_close_and_is_an_average(regression):
    result = regression.run(RegressionRequest(
        "IEF", (RegressorSpec("Economy · effective_fed_funds_rate"),)))
    assert "isn't known" in result.shift_reasons["Economy · effective_fed_funds_rate"]
    assert any("made of averages" in note for note in result.notes)


def test_a_monthly_series_gives_its_release_lag(regression):
    with pytest.raises(ValueError, match="monthly"):
        regression.run(RegressionRequest("IEF", (RegressorSpec("Economy · cpi"),)))
    result = regression.run(RegressionRequest("Economy · pce", (RegressorSpec("Economy · cpi"),),
                                              window="All", frequency=Frequency.MONTH))
    facts = {f.key: f for f in result.inputs}
    assert facts["Economy · cpi"].note == f"released {economy.CPI_LAG}"
    assert facts["Economy · pce"].note == f"released {economy.PCE_LAG}"
    assert result.fit.fit.observations == 179
