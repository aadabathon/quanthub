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

Cash amounts can be added only within one currency. Growth also needs
one currency across the recurring dividends in both years. A yield needs
all its dividends in the currency of the close because no FX rate is
stored. The chart omits months that fail this check. An empty trailing
year has a zero yield when there is a close.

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
class CashFigure(Figure):
    """A dividend cash amount per share and its currency, when known."""

    currency: str | None = None


@dataclass(frozen=True)
class DividendSummary:
    as_of: date
    close: float | None
    trailing: CashFigure              # D(t), cash per share
    yield_12m: Figure
    indicated: CashFigure             # a_r f_r, cash per share a year
    indicated_yield: Figure
    growth_1y: Figure
    growth_3y: Figure
    frequency: str


def _year(records: Sequence[DividendRecord], end: date) -> list[DividendRecord]:
    start = end - YEAR
    return [r for r in records if start < r.ex_date <= end]


def _yield_currency_note(currencies: set[str], closes_currency: str) -> str:
    if currencies - {closes_currency}:
        return (f"the dividends are in {' and '.join(sorted(currencies))} and the closes in "
                f"{closes_currency}: no FX rate is stored")
    return ""


def _cash(value: float, currency: str, places: int = 4) -> str:
    prefix = "" if currency == "USD" else f"{currency} "
    return f"{prefix}{value:,.{places}f}"


def _close(closes: pd.Series | None, on: date) -> float | None:
    if closes is None or closes.empty:
        return None
    usable = closes[closes.index <= pd.Timestamp(on)]
    return None if usable.empty else float(usable.iloc[-1])


def _growth(recurring: Sequence[DividendRecord], as_of: date, years: int,
            covers_from: date | None) -> Figure:
    base_end = as_of - years * YEAR
    needed = base_end - YEAR + timedelta(days=1)       # the base year's first day
    if covers_from is None or covers_from > needed:
        start = "nothing" if covers_from is None else f"from {covers_from}"
        return Figure(None, f"needs dividends back to {needed}; the stored history covers "
                            f"{start}")
    current_year, base_year = _year(recurring, as_of), _year(recurring, base_end)
    currencies = {r.currency for r in current_year + base_year}
    if len(currencies) > 1:
        return Figure(None, "growth needs one currency: the recurring dividends are in "
                            + " and ".join(sorted(currencies)))
    now = sum(r.split_adjusted for r in current_year)
    base = sum(r.split_adjusted for r in base_year)
    if base <= 0:
        return Figure(None, f"n/m: no recurring dividends in the year to {base_end}")
    rate = now / base if years == 1 else (now / base) ** (1 / years)
    return Figure(rate - 1.0, f"recurring dividends, the year to {as_of} over the year to "
                              f"{base_end}" + ("" if years == 1 else ", a year"))


def summarize(records: Sequence[DividendRecord], closes: pd.Series | None, as_of: date,
              covers_from: date | None, closes_currency: str = "USD") -> DividendSummary:
    """The figures at ``as_of`` (module docstring). ``closes`` are the
    closes as quoted, by date and in ``closes_currency``. ``covers_from``
    is the earliest day the stored history covers."""
    close = _close(closes, as_of)
    year = _year(records, as_of)
    currencies = {r.currency for r in year}
    if len(currencies) > 1:
        trailing = CashFigure(None, "trailing dividends are in mixed currencies: "
                              + " and ".join(sorted(currencies)))
    else:
        currency = next(iter(currencies), None)
        note = "every type, the last 365 days"
        if currency and currency != "USD":
            note += f" ({currency})"
        trailing = CashFigure(sum(r.split_adjusted for r in year), note, currency)
    recurring = [r for r in records if r.kind == RECURRING and r.ex_date <= as_of]
    currency_note = _yield_currency_note(currencies, closes_currency)
    if currency_note or trailing.value is None:
        yield_12m = Figure(None, currency_note or trailing.note)
    elif close is None:
        yield_12m = Figure(None, "no stored close")
    else:
        amount = _cash(trailing.value, closes_currency)
        close_amount = _cash(close, closes_currency, 2)
        yield_12m = Figure(trailing.value / close, f"{amount} a share over the close {close_amount}")
    latest = max(reversed(recurring), key=lambda r: r.ex_date, default=None)
    if latest is None:
        indicated = CashFigure(None, "no recurring dividend")
    elif not latest.frequency:
        indicated = CashFigure(None, "the latest recurring dividend has no frequency")
    else:
        indicated = CashFigure(latest.split_adjusted * latest.frequency,
                               f"{_cash(latest.split_adjusted, latest.currency)} "
                               f"({latest.ex_date}) × {latest.frequency} a year", latest.currency)
    currency_note = (_yield_currency_note({indicated.currency}, closes_currency)
                     if indicated.currency is not None else "")
    if indicated.value is None or close is None or currency_note:
        indicated_yield = Figure(None, currency_note or indicated.note)
    else:
        amount = _cash(indicated.value, closes_currency)
        close_amount = _cash(close, closes_currency, 2)
        indicated_yield = Figure(indicated.value / close,
                                 f"{amount} a share a year over the close {close_amount}")
    frequency = (FREQUENCIES.get(latest.frequency, f"{latest.frequency} a year")
                 if latest is not None and latest.frequency is not None else "—")
    return DividendSummary(as_of, close, trailing,
                           yield_12m, indicated, indicated_yield,
                           _growth(recurring, as_of, 1, covers_from),
                           _growth(recurring, as_of, 3, covers_from), frequency)


def yield_series(records: Sequence[DividendRecord], closes: pd.Series | None,
                 covers_from: date | None, closes_currency: str = "USD") -> pd.Series:
    """The 12-month yield at each month's last close (module docstring),
    from a year after ``covers_from``, for months with matching currencies."""
    if closes is None or closes.empty or covers_from is None:
        return pd.Series(dtype=float)
    month_ends = closes.groupby(closes.index.to_period("M")).tail(1)
    first = pd.Timestamp(covers_from + YEAR)
    out = {}
    for day, price in month_ends.items():
        if day >= first and price > 0:
            year = _year(records, day.date())
            if all(r.currency == closes_currency for r in year):
                out[day] = sum(r.split_adjusted for r in year) / price
    return pd.Series(out, dtype=float).sort_index()

