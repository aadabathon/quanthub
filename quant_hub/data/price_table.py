r"""A daily price table: one stored series' bars over a window, laid on the
NYSE calendar (Godel's HP and HCP; P1 of ``docs/godel-priority-2-plan.md``).

The rows
--------
One row per weekday from the window's start to its last stored bar (from
the series' first bar, when that's inside the window):

- **a bar:** a stored daily bar (open, high, low, close, volume);
- **a holiday:** a weekday the NYSE was closed (``data/trading_calendar.py``),
  with its name, so the calendar reads continuously;
- **missing:** a trading day with no stored bar. A gap in the store is
  shown, never filled.

Weekends get no row. A stored bar on a day the calendar marks closed is
still a bar, and its note says so (a series that trades every day, or a
closure the calendar doesn't know). The calendar is modeled from 1998
(``FIRST_YEAR``), so before then only the stored bars appear.

The change
----------
For a bar on day :math:`t` with close :math:`C_t`, let :math:`p` be the
previous *stored* bar, which may be from before the window, so the first
row has a change too:

.. math::  \Delta_t = C_t - C_p, \qquad \Delta\%_t = \frac{C_t}{C_p} - 1.

After missing days, :math:`p` is before them, so the change spans the gap,
and the row says how many trading days it spans. The series' first stored
bar has no change.

The summary
-----------
Over the window's bars :math:`t = 1, \dots, n`:

- **High and low:** the largest high and the smallest low, each with its
  day (the close stands in where a bar has no high or low). A tie goes to
  the earliest day.
- **Change:** from the close before the window, :math:`C_0`, to the last,
  :math:`C_n - C_0` and :math:`C_n / C_0 - 1`. It is the move over the
  window ("1M" is the month's move), and the rows' changes sum to it.
  Where no earlier close is stored, :math:`C_0` is the first row's close,
  and ``PriceSummary.from_first`` says so.
- **Mean close:** :math:`\bar C = \frac1n \sum_{t=1}^{n} C_t`.

Splits (D57)
------------
On traded prices a split day's change is the split, not a move.
``data/splits.py`` finds each split-sized overnight gap, and that row's note
names it. Nothing is rescaled.

The window
----------
Windows are anchored at the last stored bar, as everywhere in Quant Hub,
with calendar offsets. A day is in "1M" when it's *after* the last bar's
day less one month. So "1W" ending on a Friday is that Monday to Friday,
and the Friday before is the change's base. "YTD" starts on January 1 of
the last bar's year, and "All" holds every stored bar. Two dates give a
range, both ends included.

Exports
-------
The rows as the page shows them, newest first: CSV (Excel opens it) and
JSON with the summary, both through the standard library. Missing numbers
are blank in the CSV and ``null`` in the JSON.
"""

from __future__ import annotations

import csv
import json
import math
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from enum import Enum
from pathlib import Path

import numpy as np
import pandas as pd

from quant_hub.data.trading_calendar import FIRST_YEAR, holiday_names, trading_days
from quant_hub.data.types import PriceHistory

NAN = math.nan

#: The page's windows, shortest first; a ``(start, end)`` pair is the other kind.
WINDOWS = ("1W", "1M", "3M", "6M", "YTD", "1Y", "5Y", "All")
_OFFSETS: dict[str, pd.DateOffset] = {
    "1W": pd.DateOffset(weeks=1),
    "1M": pd.DateOffset(months=1),
    "3M": pd.DateOffset(months=3),
    "6M": pd.DateOffset(months=6),
    "1Y": pd.DateOffset(years=1),
    "2Y": pd.DateOffset(years=2),        # the Chart page's (G), not one of WINDOWS
    "5Y": pd.DateOffset(years=5),
}

EXPORT_COLUMNS = ("date", "open", "high", "low", "close", "volume", "change", "change_pct",
                  "row", "note")
PERIOD_HIGH = "period high"
PERIOD_LOW = "period low"


class RowKind(Enum):
    BAR = "bar"
    HOLIDAY = "holiday"
    MISSING = "missing"


@dataclass(frozen=True)
class PriceRow:
    """One day of the table. Numbers are NaN where the row has none (a
    holiday, a missing day, a source without volume, the first stored
    bar's change). ``spans`` counts the missing trading days the change
    spans; ``note`` says what's unusual about the row, or is ""."""

    day: date
    kind: RowKind
    open: float = NAN
    high: float = NAN
    low: float = NAN
    close: float = NAN
    volume: float = NAN
    change: float = NAN
    change_pct: float = NAN
    spans: int = 0
    note: str = ""


@dataclass(frozen=True)
class PriceSummary:
    """The window in one line (module docstring, "The summary")."""

    bars: int
    holidays: int
    missing: int
    first: date
    last: date
    high: float
    high_day: date
    low: float
    low_day: date
    base: float            # C_0, the close the change is measured from
    base_day: date
    from_first: bool       # no earlier close stored: C_0 is the first row's close
    change: float
    change_pct: float
    mean_close: float


@dataclass(frozen=True)
class PriceTable:
    """One series over one window: its rows, oldest first, and summary."""

    symbol: str
    source: str
    basis: str
    window: str
    rows: tuple[PriceRow, ...] = field(repr=False)
    summary: PriceSummary

    def newest_first(self) -> tuple[PriceRow, ...]:
        return self.rows[::-1]


def window_label(window: str | tuple[date, date]) -> str:
    if isinstance(window, tuple):
        return f"{window[0]:%Y-%m-%d} to {window[1]:%Y-%m-%d}"
    return window


def window_bounds(window: str | tuple[date, date], first: date, last: date) -> tuple[date, date]:
    """The first and last day a row may have, for stored bars from
    ``first`` to ``last`` (module docstring, "The window")."""
    if isinstance(window, tuple):
        start, end = window
        if start > end:
            raise ValueError(f"the window starts ({start:%Y-%m-%d}) after it ends "
                             f"({end:%Y-%m-%d})")
        return start, end
    if window not in (*_OFFSETS, "YTD", "All"):
        raise ValueError(f"unknown window {window!r}; expected one of {WINDOWS} or two dates")
    if window == "All":
        return first, last
    if window == "YTD":
        return date(last.year, 1, 1), last
    return (pd.Timestamp(last) - _OFFSETS[window]).date() + timedelta(days=1), last


def price_table(history: PriceHistory, window: str | tuple[date, date] = "1Y") -> PriceTable:
    """The table of ``history`` over ``window`` (module docstring).

    ``history`` should be every stored bar, not just the window's: the
    close before the window is the first row's base and the summary's.
    Raises ``ValueError`` for an unknown window, one with no stored bars,
    or two bars on one day."""
    frame = history.frame
    days = _days(frame.index)
    start, end = window_bounds(window, days[0], days[-1])
    inside = [i for i, d in enumerate(days) if start <= d <= end]
    if not inside:
        raise ValueError(
            f"{history.symbol}: no stored bars from {start:%b %d, %Y} to {end:%b %d, %Y} "
            f"(stored: {days[0]:%b %d, %Y} to {days[-1]:%b %d, %Y})")
    lo, hi = inside[0], inside[-1]

    closes = frame["close"].to_numpy(dtype=float)
    columns = {name: (frame[name].to_numpy(dtype=float) if name in frame.columns
                      else np.full(len(frame), NAN))
               for name in ("open", "high", "low", "volume")}
    gaps = {pd.Timestamp(g.day).date(): g for g in history.split_gaps}
    stored = {days[i]: i for i in range(lo, hi + 1)}

    rows: list[PriceRow] = []
    # From the window's start when the series has bars before it, so a
    # missing day at the start shows; else from the series' first bar.
    day = days[lo] if lo == 0 else max(start, days[lo - 1] + timedelta(days=1))
    while day <= days[hi]:
        i = stored.get(day)
        if i is not None:
            rows.append(_bar(i, days, closes, columns, gaps))
        elif day.year >= FIRST_YEAR and day.weekday() < 5:
            names = holiday_names(day.year)
            rows.append(PriceRow(day, RowKind.HOLIDAY, note=names[day]) if day in names
                        else PriceRow(day, RowKind.MISSING, note="no stored bar"))
        day += timedelta(days=1)

    rows, summary = _summarize(rows, days, closes, lo, hi)
    return PriceTable(symbol=history.symbol, source=history.source, basis=history.basis.value,
                      window=window_label(window), rows=tuple(rows), summary=summary)


def _days(index: pd.DatetimeIndex) -> list[date]:
    if index.tz is not None:
        index = index.tz_convert("America/New_York").tz_localize(None)
    days = [ts.date() for ts in index]
    if len(set(days)) != len(days):
        raise ValueError("two bars on one day; a daily table needs one bar a day")
    return days


def _bar(i: int, days: list[date], closes: np.ndarray, columns: dict[str, np.ndarray],
         gaps: dict) -> PriceRow:
    day = days[i]
    notes = []
    change = change_pct = NAN
    spans = 0
    if i == 0:
        notes.append("first stored bar")
    else:
        change = float(closes[i] - closes[i - 1])
        change_pct = float(closes[i] / closes[i - 1] - 1.0)
        spans = missing_between(days[i - 1], day)
        if spans:
            notes.append(f"change spans {spans} missing day{'s' if spans > 1 else ''}")
    closed = _closed(day)
    if closed:
        notes.append(f"stored on a closed day: {closed}")
    gap = gaps.get(day)
    if gap is not None:
        notes.append(f"split-sized gap ×{gap.gap:.2f} ({gap.ratio}): check it")
    return PriceRow(day, RowKind.BAR, open=float(columns["open"][i]),
                    high=float(columns["high"][i]), low=float(columns["low"][i]),
                    close=float(closes[i]), volume=float(columns["volume"][i]),
                    change=change, change_pct=change_pct, spans=spans, note="; ".join(notes))


def missing_between(earlier: date, later: date) -> int:
    """Trading days strictly between two stored bars, so missing from the
    store; only days the calendar models (from 1998) count."""
    first = max(earlier + timedelta(days=1), date(FIRST_YEAR, 1, 1))
    last = later - timedelta(days=1)
    return len(trading_days(first, last)) if first <= last else 0


def _closed(day: date) -> str:
    """Why the NYSE was closed on ``day``, or "" if it traded (or the
    calendar doesn't reach back that far)."""
    if day.weekday() >= 5:
        return "a weekend"
    if day.year < FIRST_YEAR:
        return ""
    return holiday_names(day.year).get(day, "")


def _summarize(rows: list[PriceRow], days: list[date], closes: np.ndarray, lo: int,
               hi: int) -> tuple[list[PriceRow], PriceSummary]:
    bars = [k for k, r in enumerate(rows) if r.kind is RowKind.BAR]
    highs = np.array([rows[k].high if math.isfinite(rows[k].high) else rows[k].close
                      for k in bars])
    lows = np.array([rows[k].low if math.isfinite(rows[k].low) else rows[k].close
                     for k in bars])
    k_high, k_low = bars[int(np.argmax(highs))], bars[int(np.argmin(lows))]
    for k, mark in ((k_high, PERIOD_HIGH), (k_low, PERIOD_LOW)):
        note = rows[k].note
        rows[k] = replace(rows[k], note=f"{mark}; {note}" if note else mark)

    from_first = lo == 0
    base_i = lo if from_first else lo - 1
    base, last = float(closes[base_i]), float(closes[hi])
    summary = PriceSummary(
        bars=len(bars),
        holidays=sum(r.kind is RowKind.HOLIDAY for r in rows),
        missing=sum(r.kind is RowKind.MISSING for r in rows),
        first=days[lo], last=days[hi],
        high=float(highs.max()), high_day=rows[k_high].day,
        low=float(lows.min()), low_day=rows[k_low].day,
        base=base, base_day=days[base_i], from_first=from_first,
        change=last - base, change_pct=last / base - 1.0,
        mean_close=float(closes[lo:hi + 1].mean()),
    )
    return rows, summary


# ------------------------------------------------------------------ exports
def _number(value: float, places: int) -> float | int | None:
    if not math.isfinite(value):
        return None
    return round(value, places)


def export_rows(table: PriceTable) -> list[dict]:
    """The rows as exported: newest first, numbers rounded (prices and
    changes to 6 places, change % as a fraction to 8), NaN as None."""
    out = []
    for r in table.newest_first():
        volume = (int(r.volume) if math.isfinite(r.volume) and r.volume == int(r.volume)
                  else _number(r.volume, 6))
        out.append({
            "date": r.day.isoformat(), "open": _number(r.open, 6), "high": _number(r.high, 6),
            "low": _number(r.low, 6), "close": _number(r.close, 6), "volume": volume,
            "change": _number(r.change, 6), "change_pct": _number(r.change_pct, 8),
            "row": r.kind.value, "note": r.note,
        })
    return out


def write_csv(table: PriceTable, path: str | Path) -> Path:
    path = Path(path)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=EXPORT_COLUMNS)
        writer.writeheader()
        for row in export_rows(table):
            writer.writerow({k: "" if v is None else v for k, v in row.items()})
    return path


def summary_dict(table: PriceTable) -> dict:
    s = table.summary
    return {
        "bars": s.bars, "holidays": s.holidays, "missing": s.missing,
        "first": s.first.isoformat(), "last": s.last.isoformat(),
        "high": _number(s.high, 6), "high_date": s.high_day.isoformat(),
        "low": _number(s.low, 6), "low_date": s.low_day.isoformat(),
        "base_close": _number(s.base, 6), "base_date": s.base_day.isoformat(),
        "base_is_first_row": s.from_first,
        "change": _number(s.change, 6), "change_pct": _number(s.change_pct, 8),
        "mean_close": _number(s.mean_close, 6),
    }


def write_json(table: PriceTable, path: str | Path) -> Path:
    path = Path(path)
    payload = {
        "symbol": table.symbol, "source": table.source, "basis": table.basis,
        "window": table.window, "data": "stored daily bars, not live",
        "summary": summary_dict(table), "rows": export_rows(table),
    }
    path.write_text(json.dumps(payload, indent=1, allow_nan=False) + "\n", encoding="utf-8")
    return path
