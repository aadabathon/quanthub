r"""Dividends: a company's history, its yields and its growth (S2, DVD, D140).

The records are Massive's (``/stocks/v1/dividends``), kept in the store as
fetched. Each one has its declaration, ex, record and pay dates, its cash
amount as declared and on today's split scale, its currency, its
frequency (payments a year; 0 is irregular) and its type: recurring,
special, supplemental, irregular or unknown.

Amounts
-------
Every figure here uses the **split-adjusted** amount :math:`a_i`: cash per
share on today's split scale. That's the scale of the closes as quoted
(Massive's and IBKR's traded bars are split-adjusted, not dividend-
adjusted, D38), so an amount and a close divide cleanly across a split.

The figures, at a date :math:`t` with close :math:`P(t)`
--------------------------------------------------------
- **Trailing dividends:** :math:`D(t) = \sum a_i` over the dividends of
  every type with ex-date in :math:`(t - 365\text{ days}, t]`.
- **12-month yield:** :math:`D(t) / P(t)`.
- **Indicated yield:** :math:`a_r f_r / P(t)`, where :math:`a_r` is the
  latest recurring dividend and :math:`f_r` its payments a year: the
  current rate, annualized. Without a recurring dividend, or with no
  frequency, it's missing.
- **Growth, on recurring dividends only** (a special dividend isn't a
  rate). With :math:`R(t)` the recurring part of :math:`D(t)`:

  .. math::

     g_1 = \frac{R(t)}{R(t - 1\text{y})} - 1, \qquad
     g_3 = \left(\frac{R(t)}{R(t - 3\text{y})}\right)^{1/3} - 1.

  A rate needs its base year inside the stored history (``covers_from``,
  the earliest day the fetches covered). Otherwise it's missing, and says
  so. It's "n/m" (not meaningful) when the base is zero: a company that
  began paying.
- **The yield chart:** :math:`D(m) / P(m)` at each month's last close.

**History, from the first record served** (D162). Massive's free plan
serves more than the two years D140 assumed: MSFT's dividends from 2004,
on 2026-12-04. A fetch covers from its earliest record, or two years back
if that's later (``services/corporate_actions.py``), so the 3-year rate
has its base year from the first fetch. The store keeps every record it
was given and upserts by Massive's id.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

import pandas as pd

YEAR = timedelta(days=365)
RECURRING = "recurring"
FREQUENCIES = {0: "Irregular", 1: "Annual", 2: "Semi-annual", 3: "Three a year",
               4: "Quarterly", 12: "Monthly", 24: "Twice a month", 52: "Weekly",
               104: "Every two weeks", 365: "Daily"}


@dataclass(frozen=True)
class DividendRecord:
    """One dividend, as Massive gives it (module docstring)."""

    id: str
    ex_date: date
    cash: float                       # per share, as declared, in ``currency``
    split_adjusted: float             # per share, on today's split scale
    currency: str = "USD"
    declared: date | None = None
    record: date | None = None
    paid: date | None = None
    frequency: int | None = None      # payments a year; 0 irregular
    kind: str = "unknown"             # recurring, special, supplemental, irregular, unknown


@dataclass(frozen=True)
class Figure:
    """A summary figure, or None with the reason."""

    value: float | None
    note: str = ""


@dataclass(frozen=True)
class DividendSummary:
    as_of: date
    close: float | None
    trailing: Figure                  # D(t), cash per share
    yield_12m: Figure
    indicated: Figure                 # a_r f_r, cash per share a year
    indicated_yield: Figure
    growth_1y: Figure
    growth_3y: Figure
    frequency: str


def _sum(records: Sequence[DividendRecord], end: date, recurring: bool = False) -> float:
    start = end - YEAR
    return sum(r.split_adjusted for r in records
               if start < r.ex_date <= end and (not recurring or r.kind == RECURRING))


def _close(closes: pd.Series | None, on: date) -> float | None:
    if closes is None or closes.empty:
        return None
    usable = closes[closes.index <= pd.Timestamp(on)]
    return None if usable.empty else float(usable.iloc[-1])


def _growth(records, as_of: date, years: int, covers_from: date | None) -> Figure:
    base_end = as_of - years * YEAR
    needed = base_end - YEAR + timedelta(days=1)       # the base year's first day
    if covers_from is None or covers_from > needed:
        start = "nothing" if covers_from is None else f"from {covers_from}"
        return Figure(None, f"needs dividends back to {needed}; the stored history covers "
                            f"{start}")
    now, base = _sum(records, as_of, True), _sum(records, base_end, True)
    if base <= 0:
        return Figure(None, f"n/m: no recurring dividends in the year to {base_end}")
    rate = now / base if years == 1 else (now / base) ** (1 / years)
    return Figure(rate - 1.0, f"recurring dividends, the year to {as_of} over the year to "
                              f"{base_end}" + ("" if years == 1 else ", a year"))


def summarize(records: Sequence[DividendRecord], closes: pd.Series | None, as_of: date,
              covers_from: date | None) -> DividendSummary:
    """The figures at ``as_of`` (module docstring). ``closes`` are the
    closes as quoted, by date; ``covers_from`` the earliest day the stored
    history covers."""
    close = _close(closes, as_of)
    trailing = _sum(records, as_of)
    recurring = sorted((r for r in records if r.kind == RECURRING and r.ex_date <= as_of),
                       key=lambda r: r.ex_date)
    no_close = "no stored close"
    yield_12m = (Figure(None, no_close) if close is None else
                 Figure(trailing / close, f"{trailing:,.4f} a share over the close {close:,.2f}"))
    latest = recurring[-1] if recurring else None
    if latest is None:
        indicated = Figure(None, "no recurring dividend")
    elif not latest.frequency:
        indicated = Figure(None, "the latest recurring dividend has no frequency")
    else:
        indicated = Figure(latest.split_adjusted * latest.frequency,
                           f"{latest.split_adjusted:,.4f} ({latest.ex_date}) × "
                           f"{latest.frequency} a year")
    indicated_yield = (Figure(None, indicated.note or no_close)
                       if indicated.value is None or close is None
                       else Figure(indicated.value / close,
                                   f"{indicated.value:,.4f} a share a year over the close "
                                   f"{close:,.2f}"))
    frequency = (FREQUENCIES.get(latest.frequency, f"{latest.frequency} a year")
                 if latest is not None and latest.frequency is not None else "—")
    return DividendSummary(as_of, close, Figure(trailing, "every type, the last 365 days"),
                           yield_12m, indicated, indicated_yield,
                           _growth(records, as_of, 1, covers_from),
                           _growth(records, as_of, 3, covers_from), frequency)


def yield_series(records: Sequence[DividendRecord], closes: pd.Series | None,
                 covers_from: date | None) -> pd.Series:
    """The 12-month yield at each month's last close (module docstring),
    from a year after ``covers_from``, where the trailing sum is whole."""
    if closes is None or closes.empty or covers_from is None:
        return pd.Series(dtype=float)
    month_ends = closes.groupby(closes.index.to_period("M")).tail(1)
    first = pd.Timestamp(covers_from + YEAR)
    out = {day: _sum(records, day.date()) / price
           for day, price in month_ends.items() if day >= first and price > 0}
    return pd.Series(out, dtype=float).sort_index()

