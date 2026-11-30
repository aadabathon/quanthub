"""Aligned changes of mixed series (R1), following ``data/aligned.py``'s
validation plan: seven days against five, nothing filled, compounding,
rates, weeks and months, monthly inputs, rejections; and the close-time
table. Test 7 (simple and log) runs through the regression, in
``test_regression.py``."""

from datetime import time

import numpy as np
import pandas as pd
import pytest

from quant_hub.data.aligned import (
    AVERAGED,
    MONTHLY,
    NEW_YORK,
    US_CLOSE,
    Close,
    Input,
    Kind,
    align,
    close_for,
    gap_hours,
    kind_for_unit,
)
from quant_hub.data.return_distribution import Frequency, ReturnKind


def walk(index, seed=0, vol=0.01, start=100.0):
    rng = np.random.default_rng(seed)
    index = pd.DatetimeIndex(index)
    return pd.Series(start * np.exp(np.cumsum(rng.normal(0, vol, len(index)))), index=index)


def price(name, values, **kwargs):
    return Input(name, values, Kind.LEVEL, **kwargs)


# ----------------------------------------------------------- 1. 7 days vs 5
def test_a_seven_day_series_against_a_weekday_one_changes_friday_to_monday():
    every_day = pd.date_range("2025-03-01", "2025-03-31", freq="D")
    weekdays = pd.bdate_range("2025-03-01", "2025-03-31")
    coin, stock = walk(every_day, seed=1), walk(weekdays, seed=2)
    out = align(price("COIN", coin), [price("STOCK", stock)])
    assert list(out.changes.index) == list(weekdays[1:])
    monday, friday = pd.Timestamp("2025-03-10"), pd.Timestamp("2025-03-07")
    assert out.changes.at[monday, "COIN"] == pytest.approx(coin[monday] / coin[friday] - 1, abs=1e-15)
    assert out.changes.at[monday, "STOCK"] == pytest.approx(stock[monday] / stock[friday] - 1,
                                                            abs=1e-15)
    assert out.spans[monday] == 3 and out.spans[pd.Timestamp("2025-03-11")] == 1
    assert out.target == "COIN" and out.regressors == ("STOCK",)
    assert out.frequency is Frequency.DAY and out.returns is ReturnKind.SIMPLE
    assert not out.partial


# ---------------------------------------------------------- 2. nothing filled
def test_a_missing_date_leaves_the_calendar_and_the_change_spans_the_gap():
    days = pd.bdate_range("2025-06-02", periods=10)
    full, gappy = walk(days, seed=3), walk(days, seed=4).drop(days[2])     # no Wednesday
    out = align(price("A", full), [price("B", gappy)])
    assert days[2] not in out.calendar
    thursday, tuesday = days[3], days[1]
    for name, series in (("A", full), ("B", gappy)):
        assert out.changes.at[thursday, name] == pytest.approx(series[thursday] / series[tuesday] - 1,
                                                               abs=1e-15)
    assert out.spans[thursday] == 2
    assert not out.changes.isna().any().any()


# ------------------------------------------------------------- 3. compounding
def test_a_return_input_compounds_every_return_between_calendar_dates():
    days = pd.bdate_range("2025-01-06", periods=40)
    rng = np.random.default_rng(5)
    factor = pd.Series(rng.normal(0.0003, 0.01, len(days)), index=days)
    stock = walk(days, seed=6).drop([days[10], days[11], days[25]])        # holidays the factor has
    out = align(price("STOCK", stock), [Input("MKT", factor, Kind.RETURN)])
    calendar = out.calendar
    for t_minus, t in zip(calendar[:-1], calendar[1:]):
        inside = factor[(factor.index > t_minus) & (factor.index <= t)]
        assert out.changes.at[t, "MKT"] == pytest.approx(np.prod(1 + inside) - 1, abs=1e-14)
    log = align(price("STOCK", stock), [Input("MKT", factor, Kind.RETURN)], returns="log")
    t = calendar[10]                                                         # spans the two gaps
    inside = factor[(factor.index > calendar[9]) & (factor.index <= t)]
    assert len(inside) == 3
    assert log.changes.at[t, "MKT"] == pytest.approx(np.sum(np.log1p(inside)), abs=1e-14)


# ------------------------------------------------------------------- 4. rates
def test_a_rate_changes_by_its_difference_in_points_on_either_kind_of_return():
    days = pd.bdate_range("2025-02-03", periods=30)
    yields = pd.Series(4.0 + np.cumsum(np.random.default_rng(7).normal(0, 0.05, len(days))), days)
    stock = walk(days, seed=8)
    for kind in ("simple", "log"):
        out = align(price("STOCK", stock), [Input("DGS2", yields, Kind.RATE)], returns=kind)
        assert np.allclose(out.changes["DGS2"].to_numpy(), np.diff(yields.to_numpy()), atol=1e-15)
    negative = pd.Series(np.linspace(-0.5, 0.5, len(days)), days)           # rates may be negative
    align(price("STOCK", stock), [Input("BUND", negative, Kind.RATE)])


def test_units_map_to_kinds():
    assert kind_for_unit("index") is Kind.LEVEL
    assert kind_for_unit("ratio") is Kind.LEVEL
    assert kind_for_unit("fraction") is Kind.RETURN
    assert kind_for_unit("percent") is Kind.RATE
    with pytest.raises(ValueError, match="unknown unit"):
        kind_for_unit("dollars")


# ------------------------------------------------------- 5. weeks and months
def test_weeks_take_the_last_common_date_and_a_holiday_friday_is_thursday():
    good_friday = pd.Timestamp("2025-04-18")
    weekdays = pd.bdate_range("2025-03-03", "2025-05-02").drop(good_friday)
    every_day = pd.date_range("2025-03-01", "2025-05-04", freq="D")
    stock, coin = walk(weekdays, seed=9), walk(every_day, seed=10)
    out = align(price("STOCK", stock), [price("COIN", coin)], frequency="week")
    thursday, previous_friday = pd.Timestamp("2025-04-17"), pd.Timestamp("2025-04-11")
    assert thursday in out.calendar and good_friday not in out.calendar
    assert out.changes.at[thursday, "COIN"] == pytest.approx(coin[thursday] / coin[previous_friday] - 1,
                                                             abs=1e-15)
    assert all(day.weekday() == 4 for day in out.calendar if day != thursday)
    assert out.spans[thursday] == 6 and out.spans[pd.Timestamp("2025-04-25")] == 8
    assert not out.partial                                                   # ends on a Friday


def test_months_take_each_months_last_common_date():
    weekdays = pd.bdate_range("2024-01-01", "2025-06-30")
    out = align(price("A", walk(weekdays, seed=11)), [price("B", walk(weekdays, seed=12))],
                frequency="month")
    assert list(out.calendar) == list(pd.Series(weekdays, index=weekdays)
                                      .groupby(weekdays.to_period("M")).max())
    assert not out.partial


def test_a_period_still_in_progress_is_kept_and_flagged():
    weekdays = pd.bdate_range("2025-09-01", "2025-11-26")                    # ends on a Wednesday
    a, b = walk(weekdays, seed=13), walk(weekdays, seed=14)
    week = align(price("A", a), [price("B", b)], frequency="week")
    assert week.partial and week.calendar[-1] == pd.Timestamp("2025-11-26")
    assert week.spans.iloc[-1] == 5                                          # Friday to Wednesday
    month = align(price("A", a), [price("B", b)], frequency="month")
    assert month.partial
    assert not align(price("A", a), [price("B", b)]).partial                 # a day is never partial
    every_day = pd.date_range("2025-09-01", "2025-11-30", freq="D")          # ends on a Sunday
    coins = align(price("A", walk(every_day, seed=15)), [price("B", walk(every_day, seed=16))],
                  frequency="month")
    assert not coins.partial


def test_the_window_is_inclusive_and_trims_every_input():
    days = pd.bdate_range("2025-01-01", periods=60)
    out = align(price("A", walk(days, seed=17)), [price("B", walk(days, seed=18))],
                start=days[10], end=days[49])
    assert out.calendar[0] == days[10] and out.calendar[-1] == days[49]
    assert out.observations == 39


# --------------------------------------------------------- 6. monthly inputs
def monthly(start, months, seed):
    index = pd.date_range(start, periods=months, freq="MS")
    return walk(index, seed=seed, vol=0.03)


def test_a_monthly_input_joins_by_month_and_takes_the_daily_inputs_dates():
    weekdays = pd.bdate_range("2021-01-01", "2025-12-31")
    stock = walk(weekdays, seed=19)
    shiller = monthly("2020-06-01", 60, seed=20)                             # 2020-06 to 2025-05
    out = align(price("STOCK", stock),
                [Input("SP", shiller, Kind.LEVEL, native=MONTHLY, averaged=True)],
                frequency="month")
    october = pd.Timestamp("2024-10-31")
    assert october in out.calendar
    assert out.changes.at[october, "SP"] == pytest.approx(
        shiller[pd.Timestamp("2024-10-01")] / shiller[pd.Timestamp("2024-09-01")] - 1, abs=1e-15)
    assert out.calendar[0] == pd.Timestamp("2021-01-29")
    assert out.calendar[-1] == pd.Timestamp("2025-05-30")
    assert not out.partial                                                   # the monthly ends first
    assert out.averaged == ("SP",)


def test_monthly_inputs_alone_are_dated_the_first():
    a, b = monthly("2015-01-01", 80, seed=21), monthly("2016-01-01", 80, seed=22)
    out = align(Input("A", a, Kind.LEVEL, native=MONTHLY), [Input("B", b, Kind.LEVEL, native=MONTHLY)],
                frequency="month")
    assert out.calendar[0] == pd.Timestamp("2016-01-01")
    assert all(day.day == 1 for day in out.calendar)
    assert out.observations == len(pd.date_range("2016-01-01", "2021-08-01", freq="MS")) - 1


def test_a_monthly_input_is_refused_at_daily_or_weekly_frequency():
    weekdays = pd.bdate_range("2021-01-01", "2022-12-30")
    shiller = Input("SP", monthly("2021-01-01", 24, seed=23), Kind.LEVEL, native=MONTHLY)
    for frequency in ("day", "week"):
        with pytest.raises(ValueError, match="monthly"):
            align(price("STOCK", walk(weekdays)), [shiller], frequency=frequency)
    with pytest.raises(ValueError, match="1st"):
        Input("SP", walk(pd.date_range("2021-01-31", periods=12, freq="ME")), Kind.LEVEL,
              native=MONTHLY)


# ------------------------------------------------------------- close times
def test_the_close_table():
    for source in ("massive", "ibkr", "french"):
        assert close_for(source) == US_CLOSE
    for source in ("fred", "file", "synthetic", "shiller"):
        assert close_for(source) is None
    assert "shiller" in AVERAGED


def test_close_instants_and_gaps_follow_daylight_saving():
    winter, summer = pd.Timestamp("2025-01-15"), pd.Timestamp("2025-07-15")
    instants = US_CLOSE.instants([winter, summer])
    assert [t.hour for t in instants] == [21, 20]                            # 16:00 EST, EDT in UTC
    london = Close(time(16, 30), "Europe/London")
    # New York moves its clocks on 9 March 2025, London on 30 March.
    gaps = gap_hours(US_CLOSE, london, pd.DatetimeIndex(["2025-03-03", "2025-03-17", "2025-04-07"]))
    assert np.allclose(gaps, [4.5, 3.5, 4.5])
    with pytest.raises(ValueError, match="time zone"):
        Close(time(16, 0), "Mars/Olympus")
    assert Close(time(16, 0), NEW_YORK) == US_CLOSE


# --------------------------------------------------------------- rejections
class TestRejections:
    days = pd.bdate_range("2025-01-06", periods=30)

    def test_inputs(self):
        good = walk(self.days)
        with pytest.raises(ValueError, match="name"):
            Input(" ", good, Kind.LEVEL)
        with pytest.raises(ValueError, match="DatetimeIndex"):
            Input("A", pd.Series([1.0, 2.0]), Kind.LEVEL)
        with pytest.raises(ValueError, match="increasing"):
            Input("A", good.iloc[::-1], Kind.LEVEL)
        with pytest.raises(ValueError, match="increasing"):
            Input("A", pd.concat([good, good.iloc[-1:]]), Kind.LEVEL)
        with pytest.raises(ValueError, match="finite"):
            Input("A", good.where(good.index != self.days[3]), Kind.LEVEL)
        with pytest.raises(ValueError, match="positive"):
            Input("A", -good, Kind.LEVEL)
        with pytest.raises(ValueError, match="-100%"):
            Input("A", pd.Series(-1.0, index=self.days), Kind.RETURN)
        with pytest.raises(ValueError, match="time zone"):
            Input("A", good.tz_localize("UTC"), Kind.LEVEL)
        with pytest.raises(ValueError, match="no values"):
            Input("A", good.iloc[:0], Kind.LEVEL)
        with pytest.raises(ValueError, match="frequency"):
            Input("A", good, Kind.LEVEL, native="weekly")
        with pytest.raises(ValueError, match="Kind"):
            Input("A", good, "level")

    def test_alignment(self):
        a, b = price("A", walk(self.days, seed=1)), price("B", walk(self.days, seed=2))
        with pytest.raises(ValueError, match="no values in the window"):
            align(a, [b], start="2026-01-01")
        with pytest.raises(ValueError, match="target"):
            align(a, [price("A", walk(self.days, seed=3))])
        with pytest.raises(ValueError, match="name of its own"):
            align(a, [b, price("B", walk(self.days, seed=4))])
        with pytest.raises(ValueError, match="at least one regressor"):
            align(a, [])
        with pytest.raises(ValueError, match="unknown frequency"):
            align(a, [b], frequency="hour")
        with pytest.raises(ValueError, match="unknown returns"):
            align(a, [b], returns="excess")
        with pytest.raises(ValueError, match="before it starts"):
            align(a, [b], start=self.days[5], end=self.days[2])
        later = price("C", walk(pd.bdate_range("2025-06-02", periods=10), seed=5))
        with pytest.raises(ValueError, match="share no dates"):
            align(a, [later])
        with pytest.raises(ValueError, match="a change needs two"):
            align(a, [b], start=self.days[4], end=self.days[4])
