"""The Chart page's slots, its week and month candles, its windows and the
% axis's base (G, D183). The dates are fixed history, on the NYSE calendar's
own rules, so nothing here expires."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest

from quant_hub.data.chart_bars import DAY, MONTH, WEEK, WINDOWS, chart_bars, unit_for
from quant_hub.data.price_table import price_table
from quant_hub.data.trading_calendar import trading_days
from quant_hub.data.types import PriceBasis, PriceHistory

NAN = np.nan


def history(days, close, **columns) -> PriceHistory:
    frame = pd.DataFrame({"close": np.asarray(close, dtype=float), **columns},
                         index=pd.DatetimeIndex(days))
    return PriceHistory("MSFT", "file", frame, basis=PriceBasis.TRADED)


def ohlcv(start: date, end: date, seed: int = 5) -> PriceHistory:
    days = trading_days(start, end)
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.012, len(days))))
    open_ = close * np.exp(rng.normal(0, 0.004, len(days)))
    return history(days, close, open=open_, high=np.maximum(open_, close) * 1.004,
                   low=np.minimum(open_, close) * 0.996,
                   volume=rng.integers(1e6, 9e6, len(days)).astype(float))


# --------------------------------------------------------------------- slots

def test_weekends_and_holidays_take_no_slot():
    # Thanksgiving week of 2024: Thursday Nov 28 was closed.
    bars = chart_bars(ohlcv(date(2024, 11, 22), date(2024, 12, 2)))
    assert [f"{d:%a %d}" for d in bars.days] == [
        "Fri 22", "Mon 25", "Tue 26", "Wed 27", "Fri 29", "Mon 02"]
    assert bars.missing == 0 and list(bars.slot) == [0, 1, 2, 3, 4, 5]


def test_a_missing_day_keeps_an_empty_slot():
    full = ohlcv(date(2024, 11, 4), date(2024, 11, 15))
    frame = full.frame.drop(pd.Timestamp("2024-11-07"))
    bars = chart_bars(PriceHistory("MSFT", "file", frame))
    gap = bars.days.get_loc(pd.Timestamp("2024-11-07"))
    assert bars.missing == 1 and gap == 3
    assert bars.stored(gap) is None and bars.stored(gap + 1) == gap
    assert bars.candles[DAY].at(gap) is None              # nothing is drawn there
    assert len(bars.candles[DAY]) == 9
    week = bars.candles[WEEK]
    assert (week.first[0], week.last[0]) == (0, 4)        # the week still spans it
    assert week.at(gap) == 0


def test_a_stored_bar_on_a_closed_day_has_a_slot():
    bars = chart_bars(history(["2024-11-27", "2024-11-28", "2024-11-29"], [1, 2, 3]))
    assert len(bars.days) == 3 and bars.missing == 0


def test_before_the_calendar_only_stored_bars_have_slots():
    bars = chart_bars(history(["1996-03-01", "1996-03-08", "1998-01-02", "1998-01-06"],
                              [1, 2, 3, 4]))
    # 1996 to 1997 isn't modeled; Jan 5, 1998 was a trading day, so it's missing.
    assert [f"{d:%Y-%m-%d}" for d in bars.days] == [
        "1996-03-01", "1996-03-08", "1998-01-02", "1998-01-05", "1998-01-06"]
    assert bars.missing == 1


# -------------------------------------------------------------------- candles

def test_a_week_by_hand():
    days = ["2024-11-18", "2024-11-19", "2024-11-20", "2024-11-21", "2024-11-22", "2024-11-25"]
    h = history(days, [11, 12, 9, 10, 13, 20], open=np.array([10., 11, 12, 9, 10, 19]),
                high=np.array([12., 15, 12, 11, 14, 21]), low=np.array([9., 11, 8, 9, 10, 18]),
                volume=np.array([1., 2, 3, 4, 5, 6]))
    week = chart_bars(h).candles[WEEK]
    assert len(week) == 2
    assert (week.open[0], week.high[0], week.low[0], week.close[0], week.volume[0]) == (
        10, 15, 8, 13, 15)
    assert (week.first[0], week.last[0], week.center[0], week.end[0]) == (0, 4, 2.0, 4)
    assert (week.open[1], week.close[1], week.end[1]) == (19, 20, 5)


@pytest.mark.parametrize(("unit", "rule"), [(WEEK, "W-SUN"), (MONTH, "ME")])
def test_weeks_and_months_agree_with_pandas(unit, rule):
    h = ohlcv(date(2021, 12, 20), date(2024, 2, 14))
    want = h.frame.resample(rule).agg({"open": "first", "high": "max", "low": "min",
                                       "close": "last", "volume": "sum"}).dropna()
    got = chart_bars(h).candles[unit]
    assert len(got) == len(want)
    for name in ("open", "high", "low", "close", "volume"):
        np.testing.assert_allclose(getattr(got, name), want[name].to_numpy())
    # They tile the slots: no overlap, no hole.
    assert got.first[0] == 0 and (got.first[1:] == got.last[:-1] + 1).all()


def test_volume_is_blank_only_where_no_day_has_any():
    h = history(["2024-11-18", "2024-11-19", "2024-11-25"], [1, 2, 3],
                volume=np.array([NAN, 5.0, NAN]))
    np.testing.assert_allclose(chart_bars(h).candles[WEEK].volume, [5.0, NAN])


def test_the_candles_in_view_and_under_a_slot():
    week = chart_bars(ohlcv(date(2024, 1, 2), date(2024, 3, 28))).candles[WEEK]
    shown = week.between(5, 12)                           # weeks end on slots 3, 8, 12
    assert (week.first[shown][0], week.last[shown][-1]) == (4, 12)
    assert week.at(0) == 0 and week.at(int(week.last[-1])) == len(week) - 1
    assert week.at(int(week.last[-1]) + 1) is None and week.at(-1) is None


def test_the_unit_a_width_allows():
    assert [unit_for(px) for px in (900 / 252, 900 / 504, 900 / 1260, 900 / 5040, 0.01)] == [
        DAY, WEEK, WEEK, MONTH, MONTH]                    # the design's table, at 900 px
    assert unit_for(1550 / 504) == DAY                    # and two years at 1920


# --------------------------------------------------------------- closes alone

def test_bars_with_only_a_close_become_flat():
    bars = chart_bars(history(["2024-11-18", "2024-11-19"], [10, 12]))
    day = bars.candles[DAY]
    assert bars.closes_only
    for name in ("open", "high", "low"):
        np.testing.assert_allclose(getattr(day, name), [10, 12])


def test_a_partly_filled_bar_keeps_what_it_has():
    h = history(["2024-11-18", "2024-11-19", "2024-11-20"], [10, 12, 11],
                open=np.array([11.0, NAN, 10]), high=np.array([NAN, NAN, 13]),
                low=np.array([9.0, NAN, 10]))
    bars = chart_bars(h)
    assert list(bars.only_close) == [False, True, False] and not bars.closes_only
    np.testing.assert_allclose(bars.candles[DAY].high, [11, 12, 13])
    np.testing.assert_allclose(bars.candles[DAY].low, [9, 12, 10])


def test_one_bar():
    bars = chart_bars(history(["2024-11-18"], [10]))
    assert len(bars.days) == 1 and all(len(c) == 1 for c in bars.candles.values())
    assert all(bars.window(w) == (0, 0) for w in WINDOWS)
    assert bars.base(0).in_view and bars.base(0).close == 10


# ----------------------------------------------------- windows, base and splits

@pytest.mark.parametrize("window", ["1M", "3M", "6M", "YTD", "1Y", "All"])
def test_a_windows_change_is_the_one_prices_shows(window):
    h = ohlcv(date(2022, 3, 1), date(2024, 8, 16))
    bars, table = chart_bars(h), price_table(h, window).summary
    first, last = bars.window(window)
    base = bars.base(first)
    assert last == len(bars.days) - 1
    assert (base.close, base.day, base.in_view) == (table.base, table.base_day, table.from_first)
    assert bars.close[-1] / base.close - 1 == pytest.approx(table.change_pct)


def test_two_years_and_a_window_longer_than_the_store():
    bars = chart_bars(ohlcv(date(2021, 3, 1), date(2024, 8, 16)))
    first, _last = bars.window("2Y")
    assert bars.days[first].date() == date(2022, 8, 17)   # the day after Aug 16, 2022
    assert bars.window("5Y") == bars.window("All")


def test_the_base_before_a_missing_day_is_the_last_stored_close():
    full = ohlcv(date(2024, 11, 4), date(2024, 11, 15))
    bars = chart_bars(PriceHistory("MSFT", "file", full.frame.drop(pd.Timestamp("2024-11-07"))))
    base = bars.base(4)                                   # the view starts Friday the 8th
    assert base.day == date(2024, 11, 6)
    assert base.close == full.frame.loc["2024-11-06", "close"]


def test_an_unadjusted_split_is_marked_on_its_slot():
    days = trading_days(date(2024, 11, 4), date(2024, 11, 15))
    close = np.where(np.arange(len(days)) < 5, 80.0, 40.0)
    bars = chart_bars(history(days, close, open=close, high=close, low=close))
    assert bars.splits == ((5, "×0.50 on Nov 11, 2024 (2:1)"),)
    np.testing.assert_allclose(bars.close, close)         # named, never rescaled
