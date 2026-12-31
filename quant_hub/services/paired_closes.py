"""A stock's closes and SPY's on the same sessions (D197, D207).

The idea record fixes a stock's beta from the last year of closes, and the
quick look shows the same numbers before the idea exists. Both read them here,
so they can't line the two series up differently.

``year(symbol, prices, at)`` is the closes known at ``at``: through the last
finished session, on the basis return math uses (dividends in), every session
present for both. ``stored=True`` reads the store and never asks the source.
It then ends a day earlier on the day of a fetch, since a bar stored on its
own day may not be its last.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

from quant_hub.data.desk import MARKET
from quant_hub.data.ideas import IdeaError, last_finished
from quant_hub.data.sources import SourceOfflineError
from quant_hub.data.trading_calendar import trading_days
from quant_hub.data.types import PriceBasis, PriceHistory
from quant_hub.models.ideas import BETA_SESSIONS
from quant_hub.services.market_service import MarketService

YEAR = timedelta(days=400)             # calendar days that hold BETA_SESSIONS + 1 sessions
STALE_SESSIONS = 3                     # finished sessions the newest close may be behind


class NoCloses(IdeaError):
    """The source has none, or couldn't be asked."""


class StaleCloses(IdeaError):
    """The newest close is too old to start from."""


class TooFew(IdeaError):
    """Not a whole year of closes on every session. ``have`` of the
    ``BETA_SESSIONS`` returns can be made, ending at ``through``. ``hole`` is
    True when a session is missing after the name's first close, so it isn't
    simply a new listing."""

    def __init__(self, message: str, name: str, have: int, first: date, hole: bool) -> None:
        super().__init__(message)
        self.name, self.have, self.first, self.hole = name, have, first, hole


@dataclass(frozen=True)
class Closes:
    """One name's closes, as served."""

    closes: pd.Series
    basis: PriceBasis
    offline: str                       # why the source couldn't be reached, or ""


@dataclass(frozen=True)
class Paired:
    """``BETA_SESSIONS`` + 1 closes of each on the same sessions."""

    days: tuple[date, ...]
    stock: np.ndarray
    market: np.ndarray

    @property
    def through(self) -> date:
        return self.days[-1]


class PairedCloses:
    def __init__(self, market: MarketService) -> None:
        self._market = market

    def closes(self, name: str, start: date, end: date, prices: str,
               stored: bool = False) -> Closes:
        """``name``'s closes from ``start`` to ``end``. ``NoCloses`` when
        there are none."""
        read = self._market.get_stored_returns if stored else self._market.get_return_history
        try:
            history: PriceHistory = read(
                name, datetime.combine(start, datetime.min.time()),
                datetime.combine(end + timedelta(days=1), datetime.min.time()), prices)
        except Exception as exc:       # any source failure, named
            if stored and isinstance(exc, SourceOfflineError):
                raise NoCloses(str(exc)) from exc
            raise NoCloses(f"{name}'s closes couldn't be read from {prices}: {exc}") from exc
        closes = history.frame["close"].astype(float)
        closes = closes[(closes.index >= pd.Timestamp(start)) & (closes.index <= pd.Timestamp(end))]
        if not len(closes):
            raise NoCloses(f"{prices} has no closes for {name} from {start} to {end}")
        return Closes(closes, history.basis, history.offline_reason or "")

    def recent(self, name: str, prices: str, at: datetime, stored: bool = False) -> Closes:
        """``name``'s closes over the days a year of sessions needs, through
        the last session finished at ``at``."""
        finished = last_finished(at)
        return self.closes(name, finished - YEAR, finished, prices, stored)

    def year(self, symbol: str, prices: str, at: datetime, stored: bool = False) -> Paired:
        """The stock's and SPY's, lined up on the last ``BETA_SESSIONS`` + 1
        sessions."""
        return line_up(symbol, prices, at, {name: self.recent(name, prices, at, stored)
                                            for name in (symbol, MARKET)})


def line_up(symbol: str, prices: str, at: datetime, both: dict[str, Closes]) -> Paired:
    """The same sessions of each, or why not: ``StaleCloses`` or ``TooFew``."""
    finished = last_finished(at)
    series = {name: found.closes for name, found in both.items()}
    through = min(s.index.max().date() for s in series.values())
    behind = len(trading_days(through + timedelta(days=1), finished))
    if behind > STALE_SESSIONS:
        late = min(series, key=lambda name: series[name].index.max())
        raise StaleCloses(f"{late}'s newest close in {prices} is {through}, {behind} sessions "
                          "behind")
    sessions = trading_days(finished - YEAR, through)[-(BETA_SESSIONS + 1):]
    days = pd.DatetimeIndex([pd.Timestamp(d) for d in sessions])
    lined = {}
    for name, closes in series.items():
        on_days = closes.reindex(days)
        have = int(on_days.notna().sum())
        if have < len(days):
            missing = on_days.index[on_days.isna()]
            started = on_days.first_valid_index()
            raise TooFew(
                f"{name} has {max(have - 1, 0)} of the {BETA_SESSIONS} sessions a beta "
                f"needs in {prices}; the newest missing close is {missing[-1].date()}",
                name, max(have - 1, 0), closes.index.min().date(),
                started is not None and bool((missing > started).any()))
        lined[name] = on_days.to_numpy()
    return Paired(tuple(sessions), lined[symbol], lined[MARKET])
