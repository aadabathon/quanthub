"""The daily price table (P1, data/price_table.py): rows on the NYSE calendar,
each day's change, the summary, the windows and the exports."""
import csv
import json
import math
from datetime import date

import numpy as np
import pandas as pd
import pytest

from quant_hub.data.price_table import (
    EXPORT_COLUMNS,
    PERIOD_HIGH,
    PERIOD_LOW,
    RowKind,
    export_rows,
    missing_between,
    price_table,
    window_bounds,
    write_csv,
    write_json,
)
from quant_hub.data.trading_calendar import holiday_names, holidays, trading_days
from quant_hub.data.types import PriceHistory


def history(days, closes=None, columns=("open", "high", "low", "volume"), symbol="MSFT"):
    """Bars on ``days``: close 100, 101, … unless given; open half a dollar
    below, high and low a dollar either side, a million shares."""
    closes = np.asarray(closes if closes is not None else 100.0 + np.arange(len(days)), float)
    frame = pd.DataFrame({"close": closes}, index=pd.DatetimeIndex(pd.to_datetime(days)))
    extra = {"open": closes - 0.5, "high": closes + 1, "low": closes - 1,
             "volume": np.full(len(days), 1e6)}
    for name in columns:
        frame[name] = extra[name]
    return PriceHistory(symbol, "ibkr", frame)


def december(missing=()):
    """Trading days Nov 3, 2025 to Jan 9, 2026, less ``missing``."""
    return [d for d in trading_days(date(2025, 11, 3), date(2026, 1, 9)) if d not in missing]


def by_day(table):
    return {r.day: r for r in table.rows}


# -------------------------------------------------------------------- rows
def test_holidays_are_named_rows_and_a_missing_day_is_shown_not_filled():
    table = price_table(history(december(missing={date(2025, 12, 17)})), "1M")
    rows = by_day(table)
    assert rows[date(2025, 12, 25)].kind is RowKind.HOLIDAY
    assert rows[date(2025, 12, 25)].note == "Christmas Day"
    assert rows[date(2026, 1, 1)].note == "New Year's Day"
    assert math.isnan(rows[date(2025, 12, 25)].close)
    gap = rows[date(2025, 12, 17)]
    assert gap.kind is RowKind.MISSING and gap.note == "no stored bar"
    after = rows[date(2025, 12, 18)]
    assert after.spans == 1 and "change spans 1 missing day" in after.note
    assert after.change == pytest.approx(after.close - rows[date(2025, 12, 16)].close)
    assert not any(d.weekday() >= 5 for d in rows)                # weekends get no row
    assert [r.day for r in table.rows] == sorted(rows)            # oldest first


def test_each_change_is_against_the_previous_stored_close_including_before_the_window():
    closes = 100 * np.exp(np.cumsum(np.random.default_rng(3).normal(0, 0.02, len(december()))))
    h = history(december(), closes)
    table = price_table(h, "1M")
    first = table.rows[0]
    i = december().index(first.day)
    assert first.change == pytest.approx(closes[i] - closes[i - 1])
    assert first.change_pct == pytest.approx(closes[i] / closes[i - 1] - 1)
    assert "first stored bar" not in first.note


def test_the_series_first_bar_has_no_change_and_the_summary_runs_from_it():
    table = price_table(history(december()), "All")
    first = table.rows[0]
    assert math.isnan(first.change) and "first stored bar" in first.note
    s = table.summary
    assert s.from_first and s.base == first.close and s.base_day == first.day


def test_a_missing_day_at_the_window_start_is_a_row_when_earlier_bars_exist():
    days = december(missing={date(2025, 12, 10)})
    table = price_table(history(days), "1M")                       # Jan 9 less 1M: from Dec 10
    assert table.rows[0].day == date(2025, 12, 10)
    assert table.rows[0].kind is RowKind.MISSING
    assert table.summary.first == date(2025, 12, 11) and table.summary.missing == 1


def test_a_bar_on_a_closed_day_is_kept_and_named():
    days = december() + [date(2026, 1, 10)]                        # a Saturday
    days[days.index(date(2025, 12, 24))] = date(2025, 12, 25)      # Christmas, not Dec 24
    table = price_table(history(sorted(days)), "1M")
    rows = by_day(table)
    assert rows[date(2025, 12, 25)].kind is RowKind.BAR
    assert "stored on a closed day: Christmas Day" in rows[date(2025, 12, 25)].note
    assert rows[date(2025, 12, 24)].kind is RowKind.MISSING
    assert "stored on a closed day: a weekend" in rows[date(2026, 1, 10)].note


def test_before_1998_only_the_stored_bars_appear():
    days = pd.bdate_range("1997-12-01", "1998-01-09").date
    table = price_table(history(list(days)), "All")
    kinds = {r.day: r.kind for r in table.rows}
    assert kinds[date(1997, 12, 25)] is RowKind.BAR                # no calendar before 1998
    assert all(k is RowKind.BAR for d, k in kinds.items() if d.year == 1997)
    assert kinds[date(1998, 1, 1)] is RowKind.BAR                  # stored, so a bar
    assert "stored on a closed day: New Year's Day" in by_day(table)[date(1998, 1, 1)].note
    assert missing_between(date(1997, 12, 1), date(1998, 1, 6)) == 2   # Jan 2 and 5, 1998


def test_a_split_sized_gap_is_named_on_its_row_and_nothing_is_rescaled():
    days = december()
    closes = np.where(np.arange(len(days)) < 30, 200.0, 100.0) + 0.1 * np.arange(len(days))
    table = price_table(history(days, closes), "All")
    split = table.rows[[r.day for r in table.rows].index(days[30])]
    assert "split-sized gap ×0.51 (2:1): check it" in split.note     # 102.5 / 202.9
    assert split.change_pct == pytest.approx(closes[30] / closes[29] - 1)   # the split, as is


def test_a_close_only_series_uses_its_closes_for_the_high_and_low():
    table = price_table(history(december(), columns=()), "1M")
    s = table.summary
    bars = [r for r in table.rows if r.kind is RowKind.BAR]
    assert s.high == max(r.close for r in bars) and s.low == min(r.close for r in bars)
    assert all(math.isnan(r.volume) and math.isnan(r.open) for r in bars)


def test_a_time_zone_index_reads_as_new_york_days_and_two_bars_a_day_are_refused():
    days = december()
    frame = history(days).frame
    frame.index = (frame.index + pd.Timedelta(hours=21)).tz_localize("UTC")   # 16:00 New York
    zoned = PriceHistory("MSFT", "ibkr", frame)
    assert {r.day for r in price_table(zoned, "All").rows} >= set(days)
    twice = history(days).frame
    twice.index = pd.DatetimeIndex([*twice.index[:-1], twice.index[-2] + pd.Timedelta(hours=1)])
    with pytest.raises(ValueError, match="one bar a day"):
        price_table(PriceHistory("MSFT", "ibkr", twice), "All")


# ----------------------------------------------------------------- summary
def test_the_summary_high_low_change_and_mean():
    closes = [10.0, 12.0, 11.0, 15.0, 9.0, 15.0, 13.0]
    days = trading_days(date(2026, 1, 5), date(2026, 1, 13))
    table = price_table(history(days, closes), (date(2026, 1, 6), date(2026, 1, 13)))
    s = table.summary
    assert (s.high, s.high_day) == (16.0, date(2026, 1, 8))        # a tie goes to the earliest
    assert (s.low, s.low_day) == (8.0, date(2026, 1, 9))
    assert s.base == 10.0 and s.base_day == date(2026, 1, 5) and not s.from_first
    assert s.change == pytest.approx(3.0) and s.change_pct == pytest.approx(0.3)
    assert s.mean_close == pytest.approx(np.mean(closes[1:]))
    assert s.bars == 6 and s.holidays == 0 and s.missing == 0
    rows = by_day(table)
    assert rows[date(2026, 1, 8)].note == PERIOD_HIGH
    assert rows[date(2026, 1, 9)].note == PERIOD_LOW
    assert rows[date(2026, 1, 12)].note == ""                      # the later 15 isn't marked


def test_the_rows_changes_add_up_to_the_summary_change():
    closes = 50 * np.exp(np.cumsum(np.random.default_rng(8).normal(0, 0.03, len(december()))))
    for window in ("1W", "1M", "YTD", "All"):
        table = price_table(history(december(missing={date(2025, 12, 3)}), closes[:-1]), window)
        changes = [r.change for r in table.rows if r.kind is RowKind.BAR]
        total = sum(c for c in changes if math.isfinite(c))
        assert total == pytest.approx(table.summary.change)


# ----------------------------------------------------------------- windows
def test_the_windows_count_back_from_the_last_bar():
    last = date(2026, 1, 9)                                          # a Friday
    first = date(2020, 1, 2)
    assert window_bounds("1W", first, last) == (date(2026, 1, 3), last)
    assert window_bounds("1M", first, last) == (date(2025, 12, 10), last)
    assert window_bounds("YTD", first, last) == (date(2026, 1, 1), last)
    assert window_bounds("1Y", first, last) == (date(2025, 1, 10), last)
    assert window_bounds("All", first, last) == (first, last)
    table = price_table(history(december()), "1W")
    assert [r.day.weekday() for r in table.rows] == [0, 1, 2, 3, 4]   # Monday to Friday
    assert table.summary.base_day == date(2026, 1, 2)                 # the Friday before


def test_two_dates_include_both_ends_and_bad_windows_are_refused():
    table = price_table(history(december()), (date(2025, 12, 1), date(2025, 12, 5)))
    assert [r.day for r in table.rows] == trading_days(date(2025, 12, 1), date(2025, 12, 5))
    assert table.window == "2025-12-01 to 2025-12-05"
    with pytest.raises(ValueError, match="unknown window"):
        price_table(history(december()), "2W")
    with pytest.raises(ValueError, match="after it ends"):
        price_table(history(december()), (date(2025, 12, 5), date(2025, 12, 1)))
    with pytest.raises(ValueError, match="no stored bars.*stored: Nov 03, 2025"):
        price_table(history(december()), (date(2024, 1, 1), date(2024, 2, 1)))


# ----------------------------------------------------------------- exports
def test_csv_export_is_newest_first_with_blanks_for_missing_numbers(tmp_path):
    table = price_table(history(december()), "1M")
    path = write_csv(table, tmp_path / "prices.csv")
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert tuple(rows[0]) == EXPORT_COLUMNS
    assert rows[0]["date"] == "2026-01-09" and rows[-1]["date"] == table.rows[0].day.isoformat()
    christmas = next(r for r in rows if r["date"] == "2025-12-25")
    assert christmas["row"] == "holiday" and christmas["close"] == "" and christmas["note"] == "Christmas Day"
    assert rows[0]["volume"] == "1000000"
    assert float(rows[0]["change_pct"]) == pytest.approx(table.rows[-1].change_pct, abs=1e-8)


def test_json_export_holds_the_summary_and_nulls(tmp_path):
    table = price_table(history(december(), columns=("open", "high", "low")), "1M")
    payload = json.loads(write_json(table, tmp_path / "prices.json").read_text(encoding="utf-8"))
    assert payload["symbol"] == "MSFT" and payload["basis"] == "traded"
    assert payload["window"] == "1M" and payload["data"] == "stored daily bars, not live"
    assert payload["summary"]["last"] == "2026-01-09"
    assert payload["summary"]["change"] == pytest.approx(table.summary.change)
    assert payload["rows"] == export_rows(table)
    assert payload["rows"][0]["volume"] is None                   # no volume stored
    assert next(r for r in payload["rows"] if r["row"] == "holiday")["close"] is None


# ---------------------------------------------------------------- calendar
def test_holiday_names_mark_observed_days_and_name_special_closures():
    assert holiday_names(2021)[date(2021, 12, 24)] == "Christmas Day (observed)"
    assert holiday_names(2022)[date(2022, 6, 20)] == "Juneteenth (observed)"
    assert holiday_names(2026)[date(2026, 7, 3)] == "Independence Day (observed)"
    assert holiday_names(2012)[date(2012, 10, 29)] == "Hurricane Sandy"
    assert holiday_names(2025)[date(2025, 1, 9)].endswith("President Carter")
    for year in (1998, 2001, 2012, 2022, 2026):
        assert set(holiday_names(year)) == holidays(year)
        assert list(holiday_names(year)) == sorted(holiday_names(year))
