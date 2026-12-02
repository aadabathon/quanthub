"""The overlay (M1): the base date, the per-series figures and the union of
dates (data/overlay.py), and the Overlay page's service (services/overlay.py)."""
import math
from datetime import date, datetime

import numpy as np
import pandas as pd
import pytest

from quant_hub.data.overlay import MAX_SERIES, OverlayInput, overlay, window_start
from quant_hub.data.series import FetchedSeries, SeriesMeta
from quant_hub.data.stats import max_drawdown
from quant_hub.data.trading_calendar import trading_days
from quant_hub.data.types import PriceBasis
from quant_hub.services.external_data import ExternalDataService
from quant_hub.services.overlay import OverlayRequest, OverlayService
from quant_hub.services.regression import RegressionService
from quant_hub.services.workstation import WorkstationService
from quant_hub.storage.bar_store import BarStore, InstrumentKey
from quant_hub.storage.series_store import SeriesStore

DAYS = pd.DatetimeIndex(trading_days(date(2024, 1, 2), date(2026, 1, 30)))


def walk(seed, days=DAYS, start=100.0, sd=0.01):
    r = np.random.default_rng(seed).normal(0.0003, sd, len(days))
    return pd.Series(start * np.exp(np.cumsum(r)), index=days)


def item(key, adjusted, traded=None, periods=252):
    return OverlayInput(key, adjusted, adjusted if traded is None else traded, periods)


# ----------------------------------------------------------------- base date
def test_every_line_starts_at_zero_on_the_last_common_date_before_the_start():
    a, b = walk(1), walk(2)
    result = overlay([item("A", a), item("B", b)], "1M")
    s = DAYS[-1] - pd.DateOffset(months=1)
    assert result.start == s and result.end == DAYS[-1]
    assert result.base == DAYS[DAYS <= s][-1]
    for line, levels in zip(result.lines, (a, b), strict=True):
        assert line.change.iloc[0] == 0.0 and line.change.index[0] == result.base
        assert line.total_change == pytest.approx(levels.iloc[-1] / levels[result.base] - 1)
        assert not line.starts_late


def test_a_date_one_series_lacks_moves_the_base_to_the_one_before():
    a, b = walk(1), walk(2)
    s = DAYS[-1] - pd.DateOffset(months=1)
    last_common = DAYS[DAYS <= s][-1]
    result = overlay([item("A", a), item("B", b.drop(last_common))], "1M")
    assert result.base == DAYS[DAYS <= s][-2]


def test_a_series_stored_from_later_moves_the_base_to_its_start_and_is_named():
    a, b = walk(1), walk(2)
    late = b[b.index >= DAYS[-10]]
    result = overlay([item("A", a), item("B", late)], "1M")
    assert result.base == DAYS[-10]
    assert [ln.starts_late for ln in result.lines] == [False, True]
    assert result.lines[0].change.index[0] == DAYS[-10]


def test_all_starts_at_the_first_common_date_and_ytd_at_the_last_close_of_last_year():
    a, b = walk(1), walk(2)
    result = overlay([item("A", a), item("B", b[b.index >= DAYS[30]])], "All")
    assert result.start is None and result.base == DAYS[30]
    ytd = overlay([item("A", a), item("B", b)], "YTD")
    assert ytd.start == pd.Timestamp(2026, 1, 1)
    assert ytd.base == pd.Timestamp(2025, 12, 31)


def test_the_windows_count_calendar_time_back_from_the_latest_date():
    end = pd.Timestamp(2026, 1, 30)
    assert window_start("3M", end) == pd.Timestamp(2025, 10, 30)
    assert window_start("5Y", end) == pd.Timestamp(2021, 1, 30)
    assert window_start("All", end) is None
    with pytest.raises(ValueError, match="unknown window"):
        window_start("2W", end)


# --------------------------------------------------------------- refusals
def test_refusals_name_what_to_do():
    a = walk(1)
    with pytest.raises(ValueError, match=r"B ends Jun 28, 2024, before the 1Y window"):
        overlay([item("A", a), item("B", a[a.index <= "2024-06-30"])], "1Y")
    with pytest.raises(ValueError, match="share no date"):
        overlay([item("A", a[::2]), item("B", a[1::2])], "All")
    with pytest.raises(ValueError, match="chosen once"):
        overlay([item("A", a), item("A", a)], "1Y")
    with pytest.raises(ValueError, match=f"1 to {MAX_SERIES}"):
        overlay([item(f"S{i}", a) for i in range(MAX_SERIES + 1)], "1Y")
    with pytest.raises(ValueError, match="positive"):
        overlay([item("A", a - 200)], "1Y")


# ------------------------------------------------------------- per series
def test_volatility_drawdown_and_last_price_per_series():
    a = walk(3, sd=0.02)
    traded = a * 2                                      # quoted at twice the adjusted level
    result = overlay([item("A", a, traded)], "1Y")
    line = result.lines[0]
    own = a[a.index >= result.base]
    expected_vol = np.log(own / own.shift(1)).dropna().std(ddof=1) * math.sqrt(252)
    assert line.volatility == pytest.approx(expected_vol)
    assert line.max_drawdown == pytest.approx(max_drawdown(own))
    assert line.last_value == pytest.approx(traded.iloc[-1])
    assert line.value.iloc[0] == pytest.approx(traded[result.base])


def test_changes_use_adjusted_levels_and_values_the_traded_ones():
    adjusted = walk(4)
    traded = adjusted.copy()
    traded[traded.index < DAYS[-60]] *= 2               # an unadjusted 2:1 split
    line = overlay([item("A", adjusted, traded)], "1Y").lines[0]
    assert line.total_change == pytest.approx(adjusted.iloc[-1] / adjusted[line.change.index[0]] - 1)
    assert line.value[DAYS[-61]] == pytest.approx(2 * adjusted[DAYS[-61]])
    assert line.max_drawdown > -0.4                    # the split isn't a drawdown


def test_a_monthly_series_among_daily_ones_keeps_its_own_dates():
    daily = walk(5)
    firsts = pd.date_range("2024-01-01", "2026-01-01", freq="MS")
    monthly = pd.Series(np.linspace(100, 130, len(firsts)), index=firsts)
    result = overlay([item("D", daily), item("M", monthly, periods=12)], "1Y")
    assert result.base in monthly.index and result.base in daily.index
    changes = result.changes()
    assert list(changes.index) == sorted(set(changes.index))
    assert changes["M"].notna().sum() == len(monthly[monthly.index >= result.base])
    assert changes["D"].notna().sum() == len(daily[daily.index >= result.base])
    own = monthly[monthly.index >= result.base]
    expected = np.log(own / own.shift(1)).dropna().std(ddof=1) * math.sqrt(12)
    assert result.lines[1].volatility == pytest.approx(expected)


# ------------------------------------------------------------------ service
@pytest.fixture
def service(tmp_path):
    db = tmp_path / "store.db"
    bars = BarStore(db)
    for symbol, seed in (("SPY", 1), ("QQQ", 2)):
        adjusted = walk(seed)
        traded = adjusted.copy()
        if symbol == "QQQ":
            traded[traded.index < DAYS[-60]] *= 2
        for basis, closes in ((PriceBasis.ADJUSTED, adjusted), (PriceBasis.TRADED, traded)):
            frame = pd.DataFrame({"open": closes, "high": closes, "low": closes,
                                  "close": closes, "volume": 1e6}, index=DAYS)
            bars.insert_bars(InstrumentKey(symbol), "massive", "1 day", frame, basis)
    only = walk(3)
    frame = pd.DataFrame({"open": only, "high": only, "low": only, "close": only,
                          "volume": 1e6}, index=DAYS)
    bars.insert_bars(InstrumentKey("MSFT"), "ibkr", "1 day", frame, PriceBasis.ADJUSTED)
    firsts = pd.date_range("2024-01-01", "2026-01-01", freq="MS")
    series = SeriesStore(db)
    series.save([FetchedSeries(SeriesMeta("french", "ff3.mkt_rf", "Mkt-RF", "fraction", "daily",
                                          "cite"),
                               tuple(d.strftime("%Y-%m-%d") for d in DAYS),
                               tuple(0.0 for _ in DAYS)),
                 FetchedSeries(SeriesMeta("shiller", "price", "S&P composite", "index",
                                          "monthly", "cite"),
                               tuple(d.strftime("%Y-%m-%d") for d in firsts),
                               tuple(float(v) for v in np.linspace(100, 130, len(firsts))))],
                datetime(2026, 1, 1), "sha")
    regression = RegressionService(WorkstationService(bars), ExternalDataService(series),
                                   market_service=None)
    return OverlayService(regression)


def test_only_prices_are_offered(service):
    assert [c.key for c in service.choices()] == ["MSFT", "QQQ", "SPY", "Shiller · price"]


def test_a_run_reads_adjusted_for_changes_and_traded_for_values(service):
    result = service.run(OverlayRequest(("SPY", "QQQ"), "1Y"))
    qqq = result.overlay.lines[1]
    assert qqq.value[DAYS[-61]] == pytest.approx(2 * walk(2)[DAYS[-61]])
    assert qqq.total_change == pytest.approx(
        walk(2).iloc[-1] / walk(2)[result.overlay.base] - 1)
    assert [f.note for f in result.facts] == ["", ""]


def test_a_basis_not_stored_and_a_monthly_average_are_noted(service):
    result = service.run(OverlayRequest(("MSFT", "Shiller · price"), "1Y"))
    msft, shiller = result.facts
    assert msft.note == "traded prices not stored, so adjusted"
    assert shiller.monthly and shiller.averaged
    assert shiller.note == "monthly averages of daily closes, not closes"
    expected = result.overlay.lines[1].change
    own = np.linspace(100, 130, 25)
    assert len(expected) == len([d for d in pd.date_range("2024-01-01", "2026-01-01", freq="MS")
                                 if d >= result.overlay.base])
    assert expected.iloc[-1] == pytest.approx(own[-1] / own[-len(expected)] - 1)


def test_the_service_refuses_what_it_cant_overlay(service):
    with pytest.raises(ValueError, match="isn't a stored price"):
        service.run(OverlayRequest(("SPY", "French · ff3.mkt_rf")))
    with pytest.raises(ValueError, match="chosen once"):
        service.run(OverlayRequest(("SPY", "SPY")))
    with pytest.raises(ValueError, match=f"1 to {MAX_SERIES}"):
        service.run(OverlayRequest(()))
    with pytest.raises(ValueError, match="unknown window"):
        service.run(OverlayRequest(("SPY",), "2W"))
