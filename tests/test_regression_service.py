"""The Regression page's service (R2): stored series in, R1's fits out,
following ``services/regression.py``'s test plan."""

from datetime import datetime

import numpy as np
import pandas as pd
import pytest

from quant_hub.data.aligned import Input, Kind, align, close_for
from quant_hub.data.series import FetchedSeries, SeriesMeta
from quant_hub.data.types import PriceBasis, PriceHistory
from quant_hub.models.regression import ols, regress_aligned
from quant_hub.services.external_data import ExternalDataService
from quant_hub.services.regression import (
    AUTOMATIC,
    BY_HAND,
    RegressionRequest,
    RegressionService,
    RegressorSpec,
)
from quant_hub.services.workstation import WorkstationService
from quant_hub.storage.bar_store import BarStore, InstrumentKey
from quant_hub.storage.series_store import SeriesStore

DAYS = pd.bdate_range("2024-01-01", periods=420)


def frame(closes):
    return pd.DataFrame({"open": closes, "high": closes * 1.01, "low": closes * 0.99,
                         "close": closes, "volume": np.full(len(closes), 1e6)}, index=DAYS)


class FakeMarket:
    """Records sync calls; ``refuse`` names symbols that fail."""

    def __init__(self, refuse=()):
        self.calls, self.refuse = [], set(refuse)

    def get_return_history(self, symbol, start, end, source):
        self.calls.append((symbol, start, end, source))
        if symbol in self.refuse:
            raise LookupError(f"{source} doesn't know {symbol}")
        closes = np.linspace(10, 11, 5)
        bars = pd.DataFrame({"open": closes, "high": closes, "low": closes, "close": closes,
                             "volume": np.full(5, 1e6)}, index=DAYS[:5])
        return PriceHistory(symbol, source, bars, PriceBasis.ADJUSTED)


@pytest.fixture
def service(tmp_path):
    db = tmp_path / "store.db"
    rng = np.random.default_rng(0)
    market = rng.normal(0.0003, 0.01, len(DAYS))
    growth = 0.4 * market + rng.normal(0, 0.006, len(DAYS))
    target = 1.2 * market + 0.5 * growth + rng.normal(0, 0.01, len(DAYS))
    bars = BarStore(db)
    for symbol, r, basis in (("SPY", market, PriceBasis.ADJUSTED),
                             ("QQQ", market + growth, PriceBasis.ADJUSTED),
                             ("MSFT", target, PriceBasis.TRADED)):
        bars.insert_bars(InstrumentKey(symbol), "massive", "1 day",
                         frame(100 * np.exp(np.cumsum(r))), basis)
    bars.insert_bars(InstrumentKey("SPY"), "file", "1 day",
                     frame(100 * np.exp(np.cumsum(market))), PriceBasis.TRADED)
    series = SeriesStore(db)
    iso = tuple(d.strftime("%Y-%m-%d") for d in DAYS)
    series.save([
        FetchedSeries(SeriesMeta("french", "ff3.mkt_rf", "Mkt-RF", "fraction", "daily", "cite"),
                      iso, tuple(float(v) for v in market)),
        FetchedSeries(SeriesMeta("fred", "dgs2", "2-year", "percent", "daily", "cite"),
                      iso, tuple(4 + np.cumsum(rng.normal(0, 0.03, len(DAYS))))),
        FetchedSeries(SeriesMeta("shiller", "sp.price", "S&P", "index", "monthly", "cite"),
                      tuple(m.strftime("%Y-%m-01") for m in pd.date_range("2010-01-01",
                                                                          periods=180, freq="MS")),
                      tuple(100 * np.exp(np.cumsum(rng.normal(0, 0.03, 180))))),
        FetchedSeries(SeriesMeta("shiller", "cpi", "CPI", "index", "monthly", "cite"),
                      tuple(m.strftime("%Y-%m-01") for m in pd.date_range("2010-01-01",
                                                                          periods=180, freq="MS")),
                      tuple(200 * np.exp(np.cumsum(rng.normal(0.002, 0.003, 180))))),
    ], datetime(2026, 1, 1), "sha")
    market_service = FakeMarket(refuse={"NOPE"})
    svc = RegressionService(WorkstationService(bars), ExternalDataService(series),
                            market_service)
    svc.fake_market = market_service
    return svc


def spy(svc):
    return "SPY · massive"


# ---------------------------------------------------------------- choices
def test_a_symbols_newest_source_is_the_one_a_plain_ticker_means(service):
    """stored_key takes the first listed: Regression's pairs, Ratio, Overlay."""
    from quant_hub.gui.pages.ratio import stored_key
    bars = service._workstation._store
    closes = np.linspace(100, 110, len(DAYS) - 5)
    old = pd.DataFrame({"open": closes, "high": closes, "low": closes, "close": closes,
                        "volume": np.full(len(closes), 1e6)}, index=DAYS[:-5])
    bars.insert_bars(InstrumentKey("QQQ"), "ibkr", "1 day", old, PriceBasis.ADJUSTED)
    keys = {c.key: c for c in service.choices()}
    assert list(keys)[:3] == ["MSFT", "QQQ · massive", "QQQ · ibkr"]
    assert stored_key(keys, "QQQ") == "QQQ · massive"
    assert stored_key(keys, "QQQ · ibkr") == "QQQ · ibkr"             # picked, it stays


def test_choices_list_bars_then_outside_series(service):
    keys = [c.key for c in service.choices()]
    assert keys[:4] == ["MSFT", "QQQ", "SPY · file", "SPY · massive"]
    assert keys[4:] == ["FRED · dgs2", "French · ff3.mkt_rf", "Shiller · cpi",
                        "Shiller · sp.price"]
    by_key = {c.key: c for c in service.choices()}
    assert by_key["MSFT"].is_price and by_key["Shiller · sp.price"].is_price
    assert not by_key["French · ff3.mkt_rf"].is_price and not by_key["FRED · dgs2"].is_price


# ------------------------------------------------------------------- run
def test_a_fit_matches_r1_on_the_same_changes(service):
    result = service.run(RegressionRequest("MSFT", (RegressorSpec(spy(service)),), window="All"))
    ws = service._workstation
    by = {(s.symbol, s.source): s for s in ws.stored_series("1 day")}
    msft = ws.history(by[("MSFT", "massive")], "ALL").closes
    spx = ws.history(by[("SPY", "massive")], "ALL").closes
    aligned = align(Input("MSFT", msft, Kind.LEVEL, close=close_for("massive")),
                    [Input("SPY · massive", spx, Kind.LEVEL, close=close_for("massive"))])
    reference = regress_aligned(aligned)
    assert result.fit.sum("SPY · massive") == pytest.approx(reference.sum("SPY · massive"),
                                                            abs=1e-12)
    assert result.fit.fit.observations == len(DAYS) - 1
    assert result.rolling is not None and "r2" in result.rolling.columns
    assert result.diagnostics is not None
    assert result.blume == pytest.approx((0.67 * reference.sum("SPY · massive")[0] + 0.33,
                                          0.67 * reference.sum("SPY · massive")[1]))


def test_the_basis_falls_back_and_says_so(service):
    result = service.run(RegressionRequest("MSFT", (RegressorSpec(spy(service)),)))
    facts = {f.key: f for f in result.inputs}
    assert facts["MSFT"].what == "traded"
    assert facts["MSFT"].note == "adjusted prices not stored, so traded"
    assert facts["SPY · massive"].what == "adjusted" and facts["SPY · massive"].note == ""


def test_a_spread_is_the_difference_of_its_legs(service):
    result = service.run(RegressionRequest(
        "MSFT", (RegressorSpec(spy(service)), RegressorSpec("QQQ", spy(service)))))
    changes = result.aligned.changes
    spread = result.fit.factors["QQQ − SPY · massive"]
    assert np.allclose(spread, changes["QQQ"] - changes["SPY · massive"], atol=1e-15)
    assert result.blume is None                                   # two regressors
    assert result.prices == frozenset({"SPY · massive"})          # a spread isn't a price


def test_shifts_follow_the_closes_or_the_hand(service):
    auto = service.run(RegressionRequest("MSFT", (RegressorSpec(spy(service)),
                                                  RegressorSpec("FRED · dgs2"))))
    assert auto.fit.shifts == {"SPY · massive": (), "FRED · dgs2": ()}
    assert "within an hour" in auto.shift_reasons["SPY · massive"]
    assert "isn't known" in auto.shift_reasons["FRED · dgs2"]
    rows = {row.label: row for row in auto.sampling}
    assert rows["Daily, with leads and lags"].note.startswith("no shift needed")
    assert rows["Daily, plain"].betas["SPY · massive"] == pytest.approx(
        auto.fit.sum("SPY · massive"))
    assert 70 < rows["Weekly, plain"].observations < 90
    hand = service.run(RegressionRequest("MSFT", (RegressorSpec(spy(service), shifts=(1, -1)),),
                                         shift_mode=BY_HAND))
    assert hand.fit.shifts["SPY · massive"] == (-1, 1)
    assert hand.shift_reasons["SPY · massive"] == "set by hand: +1, -1"
    assert len(hand.fit.blocks["SPY · massive"]) == 3


def test_alpha_over_cash_matches_a_refit_on_excess_changes(service):
    rate = 0.05
    result = service.run(RegressionRequest(
        "MSFT", (RegressorSpec(spy(service)), RegressorSpec("QQQ", spy(service))),
        cash_rate=rate))
    c = rate / 252
    factors = result.fit.factors
    y = result.fit.y.to_numpy() - c
    X = np.column_stack([np.ones(len(y)), factors["SPY · massive"].to_numpy() - c,
                         factors["QQQ − SPY · massive"].to_numpy()])
    assert result.alpha_excess == pytest.approx(ols(y, X).coef[0], abs=1e-12)
    raw = service.run(RegressionRequest("MSFT", (RegressorSpec(spy(service)),)))
    assert raw.alpha_excess is None                               # no rate set
    rated = service.run(RegressionRequest("French · ff3.mkt_rf", (RegressorSpec(spy(service)),),
                                          cash_rate=rate))
    assert rated.alpha_excess is None                             # the target isn't a price


def test_the_scatter_slope_is_the_coefficient(service):
    result = service.run(RegressionRequest(
        "MSFT", (RegressorSpec(spy(service)), RegressorSpec("QQQ", spy(service)))))
    for name in result.fit.regressors:
        x, y = result.scatter[name]
        assert float(x @ y / (x @ x)) == pytest.approx(result.fit.fit.value(name), abs=1e-12)
        assert np.allclose(y - result.fit.fit.value(name) * x,
                           result.fit.fit.residuals.to_numpy(), atol=1e-12)


def test_a_monthly_series_joins_at_monthly_frequency(service):
    from quant_hub.data.return_distribution import Frequency
    with pytest.raises(ValueError, match="monthly"):
        service.run(RegressionRequest("Shiller · sp.price", (RegressorSpec("French · ff3.mkt_rf"),)))
    result = service.run(RegressionRequest("Shiller · sp.price", (RegressorSpec("Shiller · cpi"),),
                                           window="All", frequency=Frequency.MONTH))
    assert result.fit.fit.observations == 179
    assert any("Working 1960" in note for note in result.notes)


# -------------------------------------------------------------- refusals
@pytest.mark.parametrize("request_, match", [
    (RegressionRequest("AAPL", (RegressorSpec("QQQ"),)), "isn't stored"),
    (RegressionRequest("MSFT", ()), "at least one regressor"),
    (RegressionRequest("MSFT", (RegressorSpec("MSFT"),)), "target"),
    (RegressionRequest("MSFT", (RegressorSpec("QQQ", "MSFT"),)), "target"),
    (RegressionRequest("MSFT", (RegressorSpec("QQQ"), RegressorSpec("QQQ"))), "twice"),
    (RegressionRequest("MSFT", tuple(RegressorSpec(k) for k in
                                     ("QQQ", "SPY · file", "SPY · massive", "FRED · dgs2",
                                      "French · ff3.mkt_rf"))), "at most 4"),
    (RegressionRequest("MSFT", (RegressorSpec("QQQ", "French · ff3.mkt_rf"),)), "both be prices"),
    (RegressionRequest("MSFT", (RegressorSpec("QQQ", "QQQ"),)), "two different legs"),
    (RegressionRequest("MSFT", (RegressorSpec("QQQ", shifts=(3,)),), shift_mode=BY_HAND),
     "-2 to \\+2"),
    (RegressionRequest("MSFT", (RegressorSpec("QQQ"),), window="3Y"), "unknown window"),
    (RegressionRequest("MSFT", (RegressorSpec("QQQ"),), shift_mode="sometimes"), "shift mode"),
    (RegressionRequest("MSFT", (RegressorSpec("QQQ"),), rolling_window=100), "rolling window"),
    (RegressionRequest("MSFT", (RegressorSpec("QQQ"),), cash_rate=float("nan")), "cash rate"),
])
def test_refusals_say_what_to_do(service, request_, match):
    with pytest.raises(ValueError, match=match):
        service.run(request_)


def test_too_few_observations_suggest_more_history(service):
    from quant_hub.data.return_distribution import Frequency
    with pytest.raises(ValueError, match="sync more history"):
        service.run(RegressionRequest("MSFT", (RegressorSpec("QQQ"),), window="6M",
                                      frequency=Frequency.WEEK))


def test_a_short_sample_skips_the_rolling_fit_and_says_why(service):
    result = service.run(RegressionRequest("MSFT", (RegressorSpec("QQQ"),), window="6M",
                                           rolling_window=252, shift_mode=AUTOMATIC))
    assert result.rolling is None and "fewer than the 252" in result.rolling_note


# ------------------------------------------------------------------- sync
def test_sync_asks_the_market_service_and_only_when_called(service):
    fake = service.fake_market
    service.run(RegressionRequest("MSFT", (RegressorSpec("QQQ"),)))
    assert fake.calls == []                                       # a fit never fetches
    now = datetime(2026, 11, 30, 12)
    lines = service.sync(["msft", " NOPE", "msft", ""], "ibkr", 5, now=now)
    assert [c[0] for c in fake.calls] == ["MSFT", "NOPE"]
    assert all(c[3] == "ibkr" and c[2] == now for c in fake.calls)
    assert fake.calls[0][1] == pd.Timestamp("2021-11-30 12:00")
    assert lines[0].startswith("MSFT: 5 adjusted bars") and lines[0].endswith("(ibkr)")
    assert lines[1] == "NOPE: ibkr doesn't know NOPE"
    with pytest.raises(ValueError, match="at least one symbol"):
        service.sync([" "], "ibkr", 1)
