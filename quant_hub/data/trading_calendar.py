r"""NYSE trading days, by rule (VARIANCE decision 6, D63).

A trading day is a weekday that isn't an NYSE holiday. The holidays follow
fixed rules, applied from 1998, the first year Martin Luther King Jr. Day
closed the exchange. Earlier dates raise, since older rules (election
days, Lincoln's Birthday) aren't modeled.

**The rules:**

=======================  =============================================
New Year's Day           Jan 1; on a Sunday, Monday Jan 2. On a
                         Saturday it isn't observed: the Friday before
                         ends the year, and stays open.
Martin Luther King Day   third Monday of January
Washington's Birthday    third Monday of February
Good Friday              two days before Easter Sunday
Memorial Day             last Monday of May
Juneteenth               June 19, observed, from 2022
Independence Day         July 4, observed
Labor Day                first Monday of September
Thanksgiving             fourth Thursday of November
Christmas                December 25, observed
=======================  =============================================

*Observed:* a holiday on a Saturday closes the Friday before, and one on a
Sunday the Monday after, except New Year's Day on a Saturday (above).

*Easter* is the anonymous Gregorian computation. With :math:`Y` the year:

.. math::

   a = Y \bmod 19,\; b = \lfloor Y/100 \rfloor,\; c = Y \bmod 100,\;
   d = \lfloor b/4 \rfloor,\; e = b \bmod 4,\; f = \lfloor (b+8)/25 \rfloor,\;
   g = \lfloor (b-f+1)/3 \rfloor,\; h = (19a+b-d-g+15) \bmod 30,

   i = \lfloor c/4 \rfloor,\; k = c \bmod 4,\; l = (32+2e+2i-h-k) \bmod 7,\;
   m = \lfloor (a+11h+22l)/451 \rfloor,

and Easter is month :math:`\lfloor (h+l-7m+114)/31 \rfloor`, day
:math:`((h+l-7m+114) \bmod 31) + 1`.

**Unscheduled closures** (``SPECIAL_CLOSURES``): September 11–14, 2001; the
national days of mourning for Presidents Reagan (2004-06-11), Ford
(2007-01-02), G. H. W. Bush (2018-12-05) and Carter (2025-01-09); and
Hurricane Sandy (2012-10-29, 30). A future one must be added here when it
happens.

**Names** (``holiday_names``): each closure by its rule's name, with
"(observed)" when the rule moved it off its date, for tables that show the
calendar (the Prices page).

**Early closes** (``closes_at``, D195): the NYSE closes at 13:00 New York
instead of 16:00 on three days, when they're trading days: July 3, the
Friday after Thanksgiving, and December 24. Each is still a trading day.
When July 4 or Christmas falls on a Saturday, the day before is the
observed holiday, so it isn't one. Applied from 2013: before then the
exchange also closed early on other days (July 5, 2002; December 26, 2003).
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, time, timedelta
from functools import cache
from types import MappingProxyType

FIRST_YEAR = 1998
EARLY_CLOSE_FROM = 2013
CLOSE, EARLY_CLOSE = time(16, 0), time(13, 0)      # New York
SPECIAL_CLOSURE_NAMES: Mapping[date, str] = MappingProxyType({
    date(2001, 9, 11): "September 11 attacks",
    date(2001, 9, 12): "September 11 attacks",
    date(2001, 9, 13): "September 11 attacks",
    date(2001, 9, 14): "September 11 attacks",
    date(2004, 6, 11): "National Day of Mourning, President Reagan",
    date(2007, 1, 2): "National Day of Mourning, President Ford",
    date(2012, 10, 29): "Hurricane Sandy",
    date(2012, 10, 30): "Hurricane Sandy",
    date(2018, 12, 5): "National Day of Mourning, President George H. W. Bush",
    date(2025, 1, 9): "National Day of Mourning, President Carter",
})
SPECIAL_CLOSURES = frozenset(SPECIAL_CLOSURE_NAMES)


def easter(year: int) -> date:
    """Easter Sunday, Gregorian (module docstring)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7  # noqa: E741 (the algorithm's own letters)
    m = (a + 11 * h + 22 * l) // 451
    n = h + l - 7 * m + 114
    return date(year, n // 31, n % 31 + 1)


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    """The n-th (1-based) given weekday (Monday = 0) of a month."""
    first = date(year, month, 1)
    return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))


def _last_weekday(year: int, month: int, weekday: int) -> date:
    following = date(year + (month == 12), month % 12 + 1, 1)
    last = following - timedelta(days=1)
    return last - timedelta(days=(last.weekday() - weekday) % 7)


def _observed(day: date) -> date:
    if day.weekday() == 5:
        return day - timedelta(days=1)
    if day.weekday() == 6:
        return day + timedelta(days=1)
    return day


@cache
def holiday_names(year: int) -> Mapping[date, str]:
    """NYSE full-day closures in ``year``, oldest first, each with its name:
    the rules, plus special closures."""
    if year < FIRST_YEAR:
        raise ValueError(f"NYSE holidays are modeled from {FIRST_YEAR}; {year} uses older rules")
    names = {
        _nth_weekday(year, 1, 0, 3): "Martin Luther King Jr. Day",
        _nth_weekday(year, 2, 0, 3): "Washington's Birthday",
        easter(year) - timedelta(days=2): "Good Friday",
        _last_weekday(year, 5, 0): "Memorial Day",
        _nth_weekday(year, 9, 0, 1): "Labor Day",
        _nth_weekday(year, 11, 3, 4): "Thanksgiving Day",
    }
    fixed = [(date(year, 7, 4), "Independence Day"), (date(year, 12, 25), "Christmas Day")]
    new_year = date(year, 1, 1)
    if new_year.weekday() != 5:               # a Saturday New Year isn't observed
        fixed.append((new_year, "New Year's Day"))
    if year >= 2022:
        fixed.append((date(year, 6, 19), "Juneteenth"))
    for day, name in fixed:
        observed = _observed(day)
        names[observed] = name if observed == day else f"{name} (observed)"
    names.update({d: n for d, n in SPECIAL_CLOSURE_NAMES.items() if d.year == year})
    return MappingProxyType({d: names[d] for d in sorted(names) if d.year == year})


@cache
def holidays(year: int) -> frozenset[date]:
    """NYSE full-day closures in ``year``: the rules, plus special closures."""
    return frozenset(holiday_names(year))


def is_trading_day(day: date) -> bool:
    return day.weekday() < 5 and day not in holidays(day.year)


def closes_at(day: date) -> time:
    """When the NYSE closes on the trading day ``day``, New York time."""
    if not is_trading_day(day):
        raise ValueError(f"the NYSE is closed on {day}")
    if day.year < EARLY_CLOSE_FROM:
        raise ValueError(f"early closes are modeled from {EARLY_CLOSE_FROM}, not {day.year}")
    after_thanksgiving = _nth_weekday(day.year, 11, 3, 4) + timedelta(days=1)
    early = (day.month, day.day) in ((7, 3), (12, 24)) or day == after_thanksgiving
    return EARLY_CLOSE if early else CLOSE


def last_session(day: date) -> date:
    """``day``, or the last trading day before it."""
    while not is_trading_day(day):
        day -= timedelta(days=1)
    return day


def first_session(day: date) -> date:
    """``day``, or the first trading day after it."""
    while not is_trading_day(day):
        day += timedelta(days=1)
    return day


def trading_days(start: date, end: date) -> list[date]:
    """Every trading day from ``start`` to ``end``, both included."""
    out, day = [], start
    while day <= end:
        if is_trading_day(day):
            out.append(day)
        day += timedelta(days=1)
    return out
