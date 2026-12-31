r"""Massive's daily bars as a ``BarSource``, on both price bases (D97).

``providers/massive.py`` fetches; this turns its rows into the bars
``CachedSource`` stores and serves under the source name ``massive``,
exactly as it does IBKR's.

**Traded** bars are Massive's split-adjusted ones, the same basis as
IBKR's TRADES (D38): prices as traded, rescaled at each split so a split
isn't a fake fall.

**Adjusted** bars (D38: adjusted for splits *and* dividends, the basis
return math uses) are built here, because Massive's ``adjusted=true`` covers
splits only. The usual construction, the one IBKR's and Yahoo's adjusted
closes use: each ex-dividend date e scales every earlier price by

.. math::  f_e = 1 - \frac{D_e}{P_{e^-}}

where :math:`D_e` is the cash per share and :math:`P_{e^-}` the traded
close on the last session before e, both split-adjusted, so on one scale
(the ratio is the same as with both as paid). Payouts that share an ex-date
(a regular and a special dividend, say) are one drop from one close, so
:math:`D_e` is their sum: a factor for each would multiply to more than
:math:`f_e`, and show a loss that didn't happen. The adjusted price is the
traded one times every factor still to come:

.. math::  A_t = P_t \prod_{e > t} f_e

That keeps prices on today's scale, as adjusted closes are. A return
across an ex-date then carries the dividend:
:math:`A_e / A_{e^-} = S_e / (S_{e^-} f_e)`. Open, high and low take the same
factor as the close (D38); volume stays as split-adjusted.

To have :math:`P_{e^-}` for every dividend that affects the window, the
adjusted fetch reads bars from a week before the window through today,
then trims to the window: two requests (the bars and the dividends), against
one for traded. ``CachedSource`` refetches the adjusted span whole once a
day anyway, since each new dividend rescales everything before it.

**How far back.** The free plan serves two years back from today, a
limit that moves forward each day. Checked live 2026-11-28: asked for
2024-11-20..2024-11-25, Massive refused the whole request (HTTP 403, "not
on your plan"); asked for 2024-11-20..2024-12-04, it returned bars from
2024-11-29 only, the first session on or after 2024-11-28, with no word
that it had cut the window. So ``serves_from`` says where the limit is:
the same day ``PLAN_YEARS`` (two) years ago, plus ``PLAN_MARGIN`` (two
days). The margin covers two things not known about Massive's count. Its
today may be a day ahead of this machine's (its clock in New York or
UTC). And "two years" may be 730 days or two calendar years, which differ
by a day across a 29 February. It costs the two oldest days the plan
would serve. A window wholly before the first day is refused here,
without asking; one that straddles it is asked for from that day.
``CachedSource`` asks for neither (``services/sync.py``).

**Days with nothing to serve** (D199). The free plan is end of day, and it
refuses (HTTP 403, the same "not on your plan") a window that holds no
published session. Asked for AAPL on Monday 2026-12-28 at 14:24 New York,
it refused Saturday to Monday, and Friday to Monday too, that Friday being
Christmas. Thursday to Monday came back with Thursday's bar. On a Monday
after a weekend run those are the days missing, so every price request
failed. So the source first finds the window's first trading day
(``data/trading_calendar.py``):

* **There is none:** there are no bars, and nothing is asked.
* **It's today, or later:** the window is asked for from that day. Today's
  session may not be published yet, and a refusal says only that. So the
  source returns no bars, and ``CachedSource`` serves what it has (its
  coverage only ever runs through yesterday).
* **It's before today:** that session is finished, and Massive has it. The
  window is asked for whole, and a refusal is a real one, so it's raised.
  So is any refusal of an adjusted request, which always reads the finished
  week before its window.

An unscheduled closure not yet in the calendar looks like a finished
session, so a window holding nothing else is asked for, and refused.

No time-of-day quote either: ``get_quote`` says so, and callers use the
last close (``services/underlying.py``).

Runs on the task-worker thread, or from the command line.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from fractions import Fraction

import pandas as pd

from quant_hub.broker.types import NoMarketDataError
from quant_hub.data.sources import SourceOfflineError
from quant_hub.data.trading_calendar import first_session
from quant_hub.data.types import PriceBasis, PriceHistory, Quote
from quant_hub.providers.massive import (
    SOURCE,
    Bar,
    Dividend,
    MassiveClient,
    MassiveError,
    MassiveUnreachable,
)

_LEAD = timedelta(days=7)
PLAN_YEARS = 2                       # the free plan: two years of daily bars (D97)
PLAN_MARGIN = timedelta(days=2)      # module docstring, How far back


def years_before(day: date, years: int) -> date:
    """The same calendar day ``years`` earlier; 28 February for a 29th."""
    try:
        return day.replace(year=day.year - years)
    except ValueError:
        return day.replace(year=day.year - years, day=28)


class MassiveOffline(SourceOfflineError):
    """Massive can't be reached: stored bars may still answer (V0)."""


def dividend_adjusted(traded: list[Bar], dividends: list[Dividend]) -> list[Bar]:
    """Traded bars carried to the adjusted basis (module docstring). A
    dividend with no close before it in ``traded`` is skipped: it affects no
    bar here. So is one not yet ex by the last bar: adjusted prices are on
    the latest bar's scale, and a dividend still to come doesn't change it.
    Payouts on one ex-date are summed into one factor."""
    closes = sorted((b.day, b.close) for b in traded)
    last = closes[-1][0] if closes else None
    # Compare the decimal prices exactly so binary rounding cannot move the
    # daily payout across the prior-close boundary.
    cash_on: dict[date, Fraction] = defaultdict(Fraction)
    for d in dividends:
        if d.cash > 0:
            cash_on[d.ex_date] += Fraction(str(d.cash))
    factors: list[tuple[date, float]] = []
    for ex_date, cash in sorted(cash_on.items()):
        if last is None or ex_date > last:
            continue
        before = [c for day, c in closes if day < ex_date]
        if not before:
            continue
        prior_close = Fraction(str(before[-1]))
        if cash >= prior_close:
            raise MassiveError(f"a dividend of {float(cash)} on {ex_date} is not below the "
                               f"close before it ({before[-1]})")
        factors.append((ex_date, float((prior_close - cash) / prior_close)))
    out = []
    for b in traded:
        f = 1.0
        for ex_date, factor in factors:
            if ex_date > b.day:
                f *= factor
        out.append(Bar(b.day, b.open * f, b.high * f, b.low * f, b.close * f, b.volume))
    return out


def bars_frame(bars: list[Bar]) -> pd.DataFrame:
    frame = pd.DataFrame(
        {"open": [b.open for b in bars], "high": [b.high for b in bars],
         "low": [b.low for b in bars], "close": [b.close for b in bars],
         "volume": [b.volume for b in bars]},
        index=pd.DatetimeIndex([pd.Timestamp(b.day) for b in bars]))
    return frame.sort_index()


class MassiveSource:
    """A ``BarSource`` (module docstring)."""

    name = SOURCE

    def __init__(self, client: MassiveClient, today=date.today,
                 plan_years: int = PLAN_YEARS) -> None:
        if plan_years < 1:
            raise ValueError(f"plan_years must be at least 1, not {plan_years}")
        self._client = client
        self._today = today
        self._years = plan_years

    def serves_from(self) -> date:
        """The first day the plan surely serves (module docstring)."""
        return years_before(self._today(), self._years) + PLAN_MARGIN

    def fetch_bars(self, symbol: str, start: datetime, end: datetime, bar_size: str = "1 day",
                   basis: PriceBasis = PriceBasis.TRADED) -> pd.DataFrame:
        if bar_size != "1 day":
            raise ValueError(f"Massive serves daily bars here, not {bar_size!r}")
        symbol = symbol.upper().strip()
        first = self.serves_from()
        if end.date() < first:
            raise MassiveError(f"Massive's plan serves daily bars from {first} only; "
                               f"{symbol} {start:%Y-%m-%d}..{end:%Y-%m-%d} is older")
        start = max(start, datetime.combine(first, datetime.min.time()))
        # Module docstring, Days with nothing to serve.
        session = first_session(start.date())
        if session > end.date():
            return bars_frame([])
        if session >= self._today():
            start = datetime.combine(session, datetime.min.time())
        try:
            if basis is PriceBasis.TRADED:
                bars = self._client.bars(symbol, start.date(), end.date())
            else:
                lead = max(start.date() - _LEAD, first)
                today = max(end.date(), self._today())
                traded = self._client.bars(symbol, lead, today)
                bars = dividend_adjusted(traded, self._client.dividends(symbol, lead, today))
        except MassiveUnreachable as exc:
            raise MassiveOffline(str(exc)) from None
        except MassiveError as exc:
            if (exc.status == 403 and start.date() >= self._today()
                    and basis is PriceBasis.TRADED):
                return bars_frame([])           # today's session isn't published yet
            raise
        if not bars:
            return bars_frame([])
        return bars_frame(bars).loc[pd.Timestamp(start.date()):pd.Timestamp(end.date())]

    def get_history(self, symbol: str, start: datetime, end: datetime,
                    basis: PriceBasis = PriceBasis.TRADED) -> PriceHistory:
        frame = self.fetch_bars(symbol, start, end, basis=basis)
        if len(frame) == 0:
            raise ValueError(f"Massive returned no daily bars for {symbol.upper()} in "
                             f"{start:%Y-%m-%d}..{end:%Y-%m-%d}")
        return PriceHistory(symbol=symbol.upper().strip(), source=self.name, frame=frame,
                            basis=basis)

    def get_quote(self, symbol: str) -> Quote:
        raise NoMarketDataError("Massive's free plan is end of day: no live quote")
