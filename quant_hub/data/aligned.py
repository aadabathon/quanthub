r"""Aligned changes of mixed series: what the regression regresses (R1).

**Status: approved 2026-11-30 and built (milestone R1, D120).** The
choice made in review is marked **Review:**, and was kept as proposed.
Those settled when the plan was approved (D118) cite its decision. What
building added is in "As built", at the end.

What it answers: take a target and up to four regressors. Each is a stored
series of its own kind (a price, a compounded return, a yield, a ratio) on
its own dates. Over which intervals can they be compared, and how much did
each one move over each interval?

Inputs
------
An input is a dated series with three properties.

**Its kind.** The kind says how the input becomes a level :math:`L_t`, and
how a level changes. Bars are prices. A stored series takes its kind from
its unit (``data/series.py``):

==========  ============================================  ===================================  =============
kind        stored as                                     its level :math:`L_t`                its change
==========  ============================================  ===================================  =============
``level``   a price (bars), an ``index``, a ``ratio``     the value                            simple or log
``return``  a ``fraction``: a return per period (French)  :math:`\prod_{s \le t} (1 + r_s)`    simple or log
``rate``    a ``percent``: a yield; FRED's VIX            the value                            a difference
==========  ============================================  ===================================  =============

**Its native frequency:**
- daily: bars, French's daily files, FRED's daily series;
- monthly: Shiller's series.

**Its close:** when in the day its value is taken (the close-time table
below), or unknown.

1. Levels
---------
A ``return`` input is compounded over every date it has, before any date
is dropped: :math:`L_t = \prod_{s \le t}(1 + r_s)`. So its change between
two dates of the calendar is

.. math::  L_t / L_{t^-} - 1 = \prod_{t^- < s \le t} (1 + r_s) - 1.

That product takes in every return between the two dates, including any on
a date the calendar lacks. It's exact, so a factor aligns as a price does.

2. The common calendar
----------------------
**Daily inputs.** :math:`\mathcal T` is the set of dates that every daily
input has within the window.

**The frequency** *f* is a day, a week (ending Friday) or a month.
- **Day:** the periods are the dates of :math:`\mathcal T`.
- **Week and month:** each period is the last date of :math:`\mathcal T`
  in it, and is dated that day. HRH's period closes use the same rule
  (D84). On a holiday Friday every input's week ends on Thursday, because
  the date is common.

**Monthly inputs** are dated the 1st (FRED's convention, which Shiller's
import follows). That date names a month. It isn't the day the value was
taken. So a monthly input joins only at monthly frequency, where its value
for a month belongs to that month's period. At daily or weekly frequency
it's refused.

:math:`\mathcal T_f` is the set of periods that every input has.

**Found while deriving.** The plan's rule (D118) takes the dates every
input has, and it breaks for a monthly input. Shiller's October is dated 1
October, so the intersection would pair it with a stock's close on 1
October instead of its October.
**Review (A), approved as written:** match monthly inputs by month, rather
than refusing them until something needs them. A monthly regression needs 60 observations,
which is five years. French's and Shiller's series are long enough for
that. A stock needs IBKR's longer history, since Massive's free plan
serves two years.

3. Changes
----------
Changes are taken between consecutive periods :math:`t^- < t` of
:math:`\mathcal T_f`:
- ``level`` and ``return``: simple, :math:`L_t / L_{t^-} - 1`, or log,
  :math:`\ln(L_t / L_{t^-})`;
- ``rate``: :math:`L_t - L_{t^-}`, in the stored unit's points. That's
  percentage points for a yield (one point is 100 bp) and vol points for
  the VIX.

**Dates and gaps:**
- Each change is dated :math:`t`, the end of its interval
  :math:`(t^-, t]`.
- **Nothing is filled.** A date missing from any input leaves
  :math:`\mathcal T`, and the change across it spans the gap.
- Each change keeps its span in calendar days for the data line. A
  Monday's spans three.

**The last period may be partial:** a week or month still in progress
ends at the last stored date. It's kept, because every input's change
covers that same shorter interval, and the result flags it. Its variance
is smaller, which Newey–West errors allow for (``models/regression.py``).

Why levels, never returns
-------------------------
Take a series that trades seven days a week (crypto) against one that
trades five (a stock). Each shortcut breaks the alignment:
- **Joining returns** on the common dates pairs the stock's
  Friday-to-Monday with crypto's Sunday-to-Monday. Crypto's Friday-evening
  and Saturday moves are dropped. Meanwhile the stock's Monday carries news
  that crypto absorbed over the weekend.
- **Forward-filling** the stock over the weekend, as Godel's "filled
  forward where sensible" does, adds two zero stock returns a week opposite
  crypto's weekend moves. The zeros add nothing to :math:`\sum xy` or
  :math:`\sum x^2`. So the slope is the joined one, and :math:`R^2` falls
  further.

Aligning levels makes both Mondays span Friday to Monday.

**How large the bias is:** suppose the common factor's variance is spread
evenly over the week's 168 hours. The stock closes at 16:00 on weekdays,
and crypto is sampled at 20:00 daily.
- A stock's week of changes covers all 168 hours.
- Each joined crypto day covers 20 of its paired stock day's hours, so 100
  hours a week.
- So the joined slope tends to :math:`\beta \cdot 100/168`: 0.71 for a
  true 1.2.
- The plan's simulation (D118) gives 0.72. Aligned, the daily fit gives
  1.06, and 1.20 with a lead (``models/regression.py``, "Closes at
  different times").

Simple or log
-------------
**This was settled at approval (D118, decision 5):** simple by
default, log offered.
- **Simple changes** are linear in dollar P&L, so β is the dollar hedge
  ratio for one period. That's W2's and HRH's convention.
- **Log changes** are time-additive (a week is the sum of its days), and
  they make the asynchrony identities exact.

**How far apart they are.** Suppose log returns are jointly normal, with
means :math:`\mu`, variances :math:`\sigma^2` and covariance
:math:`\sigma_{CS}`. Two lognormal moments give

.. math::  \mathrm{Cov}(e^{x_C}, e^{x_S}) = e^{\mu_C + \mu_S + (\sigma_C^2 + \sigma_S^2)/2}
           \bigl(e^{\sigma_{CS}} - 1\bigr), \qquad
           \mathrm{Var}(e^{x_S}) = e^{2\mu_S + \sigma_S^2}\bigl(e^{\sigma_S^2} - 1\bigr),

so, with :math:`\beta_\text{log} = \sigma_{CS}/\sigma_S^2`,

.. math::  \beta_\text{simple} = e^{\mu_C - \mu_S + (\sigma_C^2 - \sigma_S^2)/2}\;
           \frac{e^{\sigma_{CS}} - 1}{e^{\sigma_S^2} - 1}.

Take crypto at 3.5%, 8% and 17% a day, week and month, and SPY at 1%, 2.2%
and 4.5%, with :math:`\rho = 0.35` and the means set aside. Then
:math:`\beta_\text{simple}` is above :math:`\beta_\text{log}` by 0.06%
daily, 0.3% weekly and 1.4% monthly. So the choice is about what β means,
not its size.

Close times
-----------
The table is keyed by source:

=====================  ==================================  ==============================================
source                 its daily close                     why
=====================  ==================================  ==============================================
``massive``            16:00 New York                      US stocks and ETFs, end of day
``ibkr``               16:00 New York                      daily bars requested with ``useRTH=1``
``french``             16:00 New York                      CRSP's close
``fred``               per series (F1, D145)               DGS3MO 15:30 New York; the rest unchecked
``massive-economy``    per series (F1, D145)               the curve 15:30 New York (Treasury)
``shiller``            none: monthly averages              see Working, below
``file``               unknown                             an imported CSV could be anything
=====================  ==================================  ==============================================

**Per series (F1, D145).** Where one source's series differ, each carries
its own ``Timing``: a close or none, whether it's an average, and how long
after its month a monthly value is released. ``ExternalDataService.timing``
serves it, falling back to the table (``source_timing``).

- **An unknown close gets no automatic lead or lag,** and the result says
  so. A hand override still works (``models/regression.py``).
- **Crypto's rows come with its source** (C1), not before. A UTC-midnight
  close is 19:00 or 20:00 New York.
- **For each regressor j,** :math:`\delta_j` = the target's close minus
  j's close on the same date, in hours. The regression's rule reads its
  sign and whether it's at least an hour.
  - Within one time zone, :math:`\delta_j` is constant.
  - Across zones, daylight saving moves it by an hour. That never changes
    the rule's answer for the sources here, but the rule is checked on
    every date of the window. If the answer differs between dates, there's
    no automatic shift, and the result says why.

**Working (1960): changes of averages.** Shiller's price is a month's
average of daily closes, not a close. Let :math:`\bar P_m` be the average
of a random walk at :math:`n` evenly spaced points in month :math:`m`.
Its changes have:
- first-order autocorrelation :math:`(n^2 - 1)/\bigl(2(2n^2 + 1)\bigr)`,
  which tends to 1/4;
- variance :math:`(2n^2 + 1)/(3n^2)` times a point-to-point month's,
  which tends to 2/3.

A regression on Shiller's changes inherits both, and the result says so.

API sketch
----------
- **``Kind``** (``LEVEL``, ``RETURN``, ``RATE``), and
  ``kind_for_unit(unit)``.
- **``Close(time, zone)``** and ``close_for(source) -> Close | None``.
- **``Input(name, values, kind, native="daily", close=None)``:** values on
  a strictly increasing ``DatetimeIndex``, all finite. It's validated.
- **``align(target, regressors, *, start=None, end=None, frequency="day",
  returns="simple") -> Aligned``.** The result holds:
  - the changes: a DataFrame, target first, indexed by period;
  - each change's span in days;
  - the calendar :math:`\mathcal T_f`;
  - whether the last period is partial;
  - each input's kind and close.

Validation plan (tests)
-----------------------
1. **Seven days against five:** a seven-day series against a weekday one
   gives Friday-to-Monday changes for both.
2. **Nothing is filled:** a date missing from one input leaves the
   calendar, and the change across it spans the gap.
3. **Compounding:** a ``return`` input's change between calendar dates
   equals the product over its own dates, including dates the calendar
   lacks.
4. **Rates:** a rate's change is a difference in points.
5. **Weeks and months:** they take the last common date. On a holiday
   Friday, every input's week is dated Thursday.
6. **Monthly inputs** align by month at monthly frequency, and are refused
   at daily or weekly.
7. **Simple and log:** on simulated lognormal returns, the ratio of the
   two betas matches the formula above. The regression tests run this
   through ``align``.
8. **Rejections:**
   - an input with no dates in the window;
   - a series that's not increasing or not finite;
   - a regressor that is the target;
   - an unknown unit, frequency or kind of return.

As built (2026-11-30)
---------------------
- **The API grew a little:**
  - ``Input`` has ``averaged``, which marks a series of period averages
    (Shiller's, from ``AVERAGED``). ``Aligned.averaged`` names them for
    Working's caveat.
  - :math:`\delta` is ``gap_hours(target, regressor, dates)``.
  - ``Close`` refuses an unknown time zone.
  - Frequencies and kinds of return reuse HRH's ``Frequency`` and
    ``ReturnKind``, so a page passes the same values to both.
- **Inputs are validated further:**
  - prices and indices must be positive;
  - returns must be above −100%;
  - dates must be plain dates, without a time zone;
  - a monthly series must be dated the 1st.
- **The partial flag compares with "before",** not "not equal". HRH flags
  a period whose last bar isn't its last weekday. Here, a seven-day series
  whose month ends on a Sunday is past its last weekday, so its month is
  complete.
- **HRH's ``_last_weekday`` is now public,** ``last_weekday``, so both
  modules use one rule. HRH's behaviour is unchanged.
- **Tests:** ``tests/test_aligned.py`` follows the plan above (16 tests).
  Test 7 runs through the regression, in
  ``tests/test_regression_aligned.py``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import time
from enum import Enum

import numpy as np
import pandas as pd

from quant_hub.data.return_distribution import Frequency, ReturnKind, last_weekday

DAILY, MONTHLY = "daily", "monthly"
NATIVE_FREQUENCIES = (DAILY, MONTHLY)
"""An input's own frequency, in ``data/series.py``'s words."""

NEW_YORK = "America/New_York"


class Kind(Enum):
    """How an input becomes a level, and how a level changes (the table above)."""

    LEVEL = "level"      # a price, an index, a ratio: simple or log changes
    RETURN = "return"    # a return per period: compounded, then simple or log
    RATE = "rate"        # a yield, in percent: differences in points


_UNIT_KIND = {"index": Kind.LEVEL, "ratio": Kind.LEVEL, "fraction": Kind.RETURN,
              "percent": Kind.RATE}


def kind_for_unit(unit: str) -> Kind:
    """A stored series' kind, from its unit (``data/series.py``)."""
    try:
        return _UNIT_KIND[unit]
    except KeyError:
        raise ValueError(f"unknown unit {unit!r}; one of {tuple(_UNIT_KIND)}") from None


@dataclass(frozen=True)
class Close:
    """When a source's daily value is taken: a local time in an IANA zone."""

    at: time
    zone: str

    def __post_init__(self) -> None:
        if not isinstance(self.at, time):
            raise ValueError(f"a close's time must be a datetime.time, not {self.at!r}")
        try:
            pd.Timestamp("2000-01-03").tz_localize(self.zone)
        except Exception:
            raise ValueError(f"unknown time zone {self.zone!r}") from None

    def instants(self, dates) -> pd.DatetimeIndex:
        """Each date's close as a UTC instant, daylight saving included."""
        days = pd.DatetimeIndex(dates).normalize()
        local = days + pd.Timedelta(hours=self.at.hour, minutes=self.at.minute)
        return local.tz_localize(self.zone).tz_convert("UTC")


US_CLOSE = Close(time(16, 0), NEW_YORK)
TREASURY_CLOSE = Close(time(15, 30), NEW_YORK)
"""Treasury's curve: quotes "at or near 3:30 PM each trading day" (F1, D145)."""

CLOSES: dict[str, Close] = {"massive": US_CLOSE, "ibkr": US_CLOSE, "french": US_CLOSE}
"""The close-time table (module docstring). A source not in it has no known close."""

AVERAGED = frozenset({"shiller"})
"""Sources whose values are averages over their period, not closes (Working)."""


def close_for(source: str) -> Close | None:
    """A source's daily close, or None when it isn't known."""
    return CLOSES.get(source)


@dataclass(frozen=True)
class Timing:
    """When one series' value is taken, and when it's known (F1, D145).

    - ``close``: the daily close, or None when there isn't one (a rate set
      by the Fed, an average of the day's trades) or it isn't checked.
    - ``averaged``: the values are averages over their period, not closes,
      so Working's caveat applies (module docstring).
    - ``released``: for a monthly series, how long after its month it's
      published ("about two weeks after its month"), or "".

    A source's ``CLOSES`` and ``AVERAGED`` rows still serve the sources
    whose series all share one timing (``source_timing``).
    """

    close: Close | None = None
    averaged: bool = False
    released: str = ""


UNKNOWN = Timing()
"""No close, not averaged, no release lag: what an unchecked series gets."""


def source_timing(source: str) -> Timing:
    """The timing a source's table rows give every one of its series."""
    return Timing(close_for(source), source in AVERAGED)


def gap_hours(target: Close, regressor: Close, dates) -> np.ndarray:
    """:math:`\\delta`: the target's close minus the regressor's, in hours,
    on each date."""
    delta = target.instants(dates) - regressor.instants(dates)
    return np.asarray(delta.total_seconds(), dtype=float) / 3600.0


@dataclass(frozen=True)
class Input:
    """One series to align: its values on their own dates, and what they are.

    ``values`` is validated and stored as floats on dates (midnight). A
    monthly input is dated the 1st of each month. ``averaged`` marks
    values that are averages over their period (Shiller's).
    """

    name: str
    values: pd.Series
    kind: Kind
    native: str = DAILY
    close: Close | None = None
    averaged: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("an input needs a name")
        if not isinstance(self.kind, Kind):
            raise ValueError(f"{self.name}: kind must be a Kind, not {self.kind!r}")
        if self.native not in NATIVE_FREQUENCIES:
            raise ValueError(f"{self.name}: unknown frequency {self.native!r}; "
                             f"one of {NATIVE_FREQUENCIES}")
        if self.close is not None and not isinstance(self.close, Close):
            raise ValueError(f"{self.name}: close must be a Close or None")
        values = self.values
        if not isinstance(values, pd.Series) or not isinstance(values.index, pd.DatetimeIndex):
            raise ValueError(f"{self.name}: values must be a pandas Series on a DatetimeIndex")
        if values.index.tz is not None:
            raise ValueError(f"{self.name}: dates must be plain dates, without a time zone")
        if values.empty:
            raise ValueError(f"{self.name}: no values")
        index = values.index.normalize()
        if index.has_duplicates or not index.is_monotonic_increasing:
            raise ValueError(f"{self.name}: dates must be strictly increasing, one value a date")
        try:
            data = values.to_numpy(dtype=float)
        except (TypeError, ValueError):
            raise ValueError(f"{self.name}: values must be numbers") from None
        if not np.isfinite(data).all():
            raise ValueError(f"{self.name}: values must be finite (leave missing ones out)")
        if self.kind is Kind.LEVEL and (data <= 0).any():
            raise ValueError(f"{self.name}: a price or index must be positive")
        if self.kind is Kind.RETURN and (data <= -1).any():
            raise ValueError(f"{self.name}: a return must be above -100%")
        if self.native == MONTHLY and (index.day != 1).any():
            raise ValueError(f"{self.name}: a monthly series is dated the 1st of each month")
        object.__setattr__(self, "values", pd.Series(data, index=index, name=self.name))

    def level(self) -> pd.Series:
        """:math:`L_t` on the input's own dates (section 1): a return input
        compounded over every date it has."""
        if self.kind is Kind.RETURN:
            return (1.0 + self.values).cumprod()
        return self.values


@dataclass(frozen=True)
class Aligned:
    """The inputs' changes over common intervals (sections 2 and 3).

    ``changes`` has the target first, then the regressors, indexed by each
    period's date. ``calendar`` is :math:`\\mathcal T_f`, one date longer
    than ``changes``: its first date is the first change's start.
    """

    changes: pd.DataFrame
    spans: pd.Series           # each change's interval, in calendar days
    calendar: pd.DatetimeIndex
    partial: bool              # the last period is still in progress
    inputs: tuple[Input, ...]  # the target first
    frequency: Frequency
    returns: ReturnKind
    levels: pd.DataFrame | None = None   # each input's level on the calendar (GR1)

    @property
    def target(self) -> str:
        return self.inputs[0].name

    @property
    def regressors(self) -> tuple[str, ...]:
        return tuple(item.name for item in self.inputs[1:])

    @property
    def observations(self) -> int:
        return len(self.changes)

    @property
    def averaged(self) -> tuple[str, ...]:
        """The inputs whose values are period averages (Working's caveat)."""
        return tuple(item.name for item in self.inputs if item.averaged)

    def input(self, name: str) -> Input:
        for item in self.inputs:
            if item.name == name:
                return item
        raise KeyError(f"no input {name!r}; have {tuple(i.name for i in self.inputs)}")


def align(target: Input, regressors: Sequence[Input], *, start=None, end=None,
          frequency: Frequency | str = Frequency.DAY,
          returns: ReturnKind | str = ReturnKind.SIMPLE) -> Aligned:
    """The target's and regressors' changes between consecutive common
    periods within ``[start, end]`` (module docstring, sections 1–3)."""
    frequency = _member(Frequency, frequency, "frequency")
    returns = _member(ReturnKind, returns, "returns")
    regressors = tuple(regressors)
    inputs = (target, *regressors)
    if not regressors:
        raise ValueError("at least one regressor is needed")
    if not all(isinstance(item, Input) for item in inputs):
        raise ValueError("every input must be an Input")
    names = [item.name for item in inputs]
    if target.name in names[1:]:
        raise ValueError(f"{target.name} is the target; it can't be a regressor too")
    if len(set(names)) != len(names):
        raise ValueError("each regressor needs a name of its own")
    start = None if start is None else pd.Timestamp(start).normalize()
    end = None if end is None else pd.Timestamp(end).normalize()
    if start is not None and end is not None and end < start:
        raise ValueError(f"the window ends ({end.date()}) before it starts ({start.date()})")
    monthly = [item for item in inputs if item.native == MONTHLY]
    if monthly and frequency is not Frequency.MONTH:
        raise ValueError(f"{monthly[0].name} is a monthly series: choose monthly frequency")

    levels = {item.name: _in_window(item, start, end) for item in inputs}
    keys, dates = _periods([item for item in inputs if item.native == DAILY], levels, frequency)
    for item in monthly:
        months = levels[item.name].index.to_period("M")
        keep = keys.isin(months) if keys is not None else None
        if keys is None:
            keys, dates = months, months.to_timestamp(how="start")
        else:
            keys, dates = keys[keep], dates[keep]
    if len(keys) < 2:
        raise ValueError(f"the inputs share {len(keys)} period(s) in the window; "
                         "a change needs two")

    columns, on_calendar = {}, {}
    for item in inputs:
        level = levels[item.name]
        if item.native == MONTHLY:
            values = pd.Series(level.to_numpy(), index=level.index.to_period("M")).loc[keys]
        else:
            values = level.loc[dates]
        values = values.to_numpy(dtype=float)
        on_calendar[item.name] = values
        if item.kind is Kind.RATE:
            columns[item.name] = values[1:] - values[:-1]
        elif returns is ReturnKind.SIMPLE:
            columns[item.name] = values[1:] / values[:-1] - 1.0
        else:
            columns[item.name] = np.log(values[1:] / values[:-1])
    calendar = pd.DatetimeIndex(dates)
    changes = pd.DataFrame(columns, index=calendar[1:])
    spans = pd.Series((calendar[1:] - calendar[:-1]).days, index=calendar[1:], name="days")
    last = calendar[-1]
    partial = (frequency is not Frequency.DAY and any(item.native == DAILY for item in inputs)
               and last < last_weekday(last, frequency))
    return Aligned(changes, spans, calendar, bool(partial), inputs, frequency, returns,
                   pd.DataFrame(on_calendar, index=calendar))


def _member(enum, value, what):
    try:
        return enum(value)
    except ValueError:
        raise ValueError(f"unknown {what} {value!r}; one of {[m.value for m in enum]}") from None


def _in_window(item: Input, start, end) -> pd.Series:
    """The input's levels inside the window: by date for a daily input, by
    month for a monthly one (any month the window touches)."""
    level = item.level()
    if item.native == MONTHLY:
        months = level.index.to_period("M")
        keep = np.ones(len(level), dtype=bool)
        if start is not None:
            keep &= months >= start.to_period("M")
        if end is not None:
            keep &= months <= end.to_period("M")
    else:
        keep = np.ones(len(level), dtype=bool)
        if start is not None:
            keep &= level.index >= start
        if end is not None:
            keep &= level.index <= end
    if not keep.any():
        raise ValueError(f"{item.name} has no values in the window")
    return level[keep]


def _periods(daily: list[Input], levels: dict[str, pd.Series], frequency: Frequency):
    """The daily inputs' periods: each one's key and its last common date
    (section 2). ``(None, None)`` when every input is monthly."""
    if not daily:
        return None, None
    common = levels[daily[0].name].index
    for item in daily[1:]:
        common = common.intersection(levels[item.name].index)
    if len(common) == 0:
        raise ValueError("the daily inputs share no dates in the window")
    if frequency is Frequency.DAY:
        return common, common
    periods = common.to_period("W-FRI" if frequency is Frequency.WEEK else "M")
    last_of_period = np.append(np.asarray(periods[1:] != periods[:-1]), True)
    return periods[last_of_period], common[last_of_period]
