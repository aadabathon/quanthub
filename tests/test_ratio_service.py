"""The Ratio page's service (GR1): two stored prices in, one analysis out,
following ``services/ratio.py``'s test plan."""

import math
from datetime import datetime

import numpy as np
import pandas as pd
import pytest

from quant_hub.data.aligned import Input, Kind, align, close_for
from quant_hub.data.return_distribution import Frequency, ReturnKind
from quant_hub.data.series import FetchedSeries, SeriesMeta
from quant_hub.data.types import PriceBasis
from quant_hub.models.ratio import analyze_pair, cointegration
from quant_hub.services.external_data import ExternalDataService
from quant_hub.services.ratio import RatioRequest, RatioService
from quant_hub.services.regression import RegressionService
from quant_hub.services.workstation import WorkstationService
from quant_hub.storage.bar_store import BarStore, InstrumentKey
from quant_hub.storage.series_store import SeriesStore

DAYS = pd.bdate_range("2024-01-01", periods=420)


@pytest.fixture
def stores(tmp_path):
    db = tmp_path / "store.db"
    rng = np.random.default_rng(7)
    market = rng.normal(0.0003, 0.01, len(DAYS))
    growth = 1.1 * market + rng.normal(0, 0.006, len(DAYS))
    bars = BarStore(db)
    for symbol, r in (("SPY", market), ("QQQ", growth)):
        closes = 100 * np.exp(np.cumsum(r))
        frame = pd.DataFrame({"open": closes, "high": closes, "low": closes, "close": closes,
                              "volume": np.full(len(DAYS), 1e6)}, index=DAYS)
        bars.insert_bars(InstrumentKey(symbol), "massive", "1 day", frame, PriceBasis.ADJUSTED)
    series = SeriesStore(db)
    series.save([FetchedSeries(SeriesMeta("french", "ff3.mkt_rf", "Mkt-RF", "fraction", "daily",
                                          "cite"),
                               tuple(d.strftime("%Y-%m-%d") for d in DAYS),
                               tuple(float(v) for v in market))],
                datetime(2026, 1, 1), "sha")
    workstation = WorkstationService(bars)
    regression = RegressionService(workstation, ExternalDataService(series), market_service=None)
    return workstation, regression, RatioService(regression)


def levels(workstation, symbol):
    summary = next(s for s in workstation.stored_series("1 day") if s.symbol == symbol)
    return workstation.history(summary, "ALL").closes


def test_only_prices_are_offered(stores):
    _, _, service = stores
    assert [c.key for c in service.choices()] == ["QQQ", "SPY"]


def test_a_run_matches_the_analysis_of_the_same_levels(stores):
    workstation, _, service = stores
    result = service.run(RatioRequest("QQQ", "SPY", window="All", band_window=120))
    massive = close_for("massive")
    aligned = align(Input("QQQ", levels(workstation, "QQQ"), Kind.LEVEL, close=massive),
                    [Input("SPY", levels(workstation, "SPY"), Kind.LEVEL, close=massive)],
                    returns="log")
    reference = analyze_pair(aligned.levels, 120, 252)
    assert result.analysis.z_now == pytest.approx(reference.z_now, abs=1e-12)
    assert result.analysis.volatility_window == pytest.approx(reference.volatility_window)
    assert result.analysis.names == ("QQQ", "SPY")
    assert [f.key for f in result.inputs] == ["QQQ", "SPY"]


def test_the_weekly_figure_matches_a_weekly_alignment(stores):
    workstation, _, service = stores
    result = service.run(RatioRequest("QQQ", "SPY", window="All"))
    massive = close_for("massive")
    weeks = align(Input("QQQ", levels(workstation, "QQQ"), Kind.LEVEL, close=massive),
                  [Input("SPY", levels(workstation, "SPY"), Kind.LEVEL, close=massive)],
                  returns="log", frequency="week")
    changes = weeks.changes["QQQ"] - weeks.changes["SPY"]
    assert result.weekly_volatility == pytest.approx(changes.std() * math.sqrt(52))
    assert service.run(RatioRequest("QQQ", "SPY", window="All", frequency=Frequency.WEEK,
                                    band_window=20)).weekly_volatility is None


def test_the_regression_card_is_a_on_b_in_logs(stores):
    _, regression, service = stores
    result = service.run(RatioRequest("QQQ", "SPY"))
    card = result.regression
    assert card is not None and card.request.returns is ReturnKind.LOG
    assert card.request.target == "QQQ" and card.fit.regressors == ("SPY",)
    b = card.fit.sum("SPY")[0]
    assert b == pytest.approx(result.analysis.decomposition.beta, abs=0.05)   # one window's β*


@pytest.mark.parametrize("request_, match", [
    (RatioRequest("QQQ", "French · ff3.mkt_rf"), "needs two prices"),
    (RatioRequest("QQQ", "QQQ"), "two different"),
    (RatioRequest("QQQ", "SPY", window="6M", band_window=250), "too few"),
    (RatioRequest("QQQ", "SPY", band_window=30), "W is one of"),
    (RatioRequest("QQQ", "SPY", window="3Y"), "unknown window"),
])
def test_refusals(stores, request_, match):
    _, _, service = stores
    with pytest.raises(ValueError, match=match):
        service.run(request_)


def test_aligned_levels_are_the_inputs_on_the_calendar(stores):
    workstation, _, _ = stores
    qqq, spy = levels(workstation, "QQQ"), levels(workstation, "SPY")
    aligned = align(Input("QQQ", qqq, Kind.LEVEL), [Input("SPY", spy, Kind.LEVEL)],
                    frequency="week")
    assert list(aligned.levels.index) == list(aligned.calendar)
    friday = aligned.calendar[5]
    assert aligned.levels.at[friday, "QQQ"] == pytest.approx(qqq[friday])
    assert np.allclose(aligned.levels["SPY"].pct_change().iloc[1:], aligned.changes["SPY"])


def test_the_result_carries_the_cointegration_tests(stores):
    _, _, service = stores
    result = service.run(RatioRequest("QQQ", "SPY", window="All"))
    reference = cointegration(result.aligned.levels, 120)
    assert result.cointegration.a_on_b.test.statistic == pytest.approx(
        reference.a_on_b.test.statistic)
    assert result.cointegration.causal_z_now == pytest.approx(reference.causal_z_now)
    short = service.run(RatioRequest("QQQ", "SPY", window="6M", frequency=Frequency.WEEK,
                                     band_window=20))
    assert short.cointegration is None and "needs 60" in short.cointegration_note
    assert short.analysis.window == 20                         # the rest still draws
