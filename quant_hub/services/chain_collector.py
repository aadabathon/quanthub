"""Daily option-chain snapshots for a watchlist (D63, D59, D195).

D59 chose to accumulate chains automatically: each trading day it
snapshots a watchlist you set (``[collect] chains`` in settings).
``ChainService`` saves every live fetch already (D33), so a run is that
fetch with a wider request. Two things run it: the app when TWS connects,
and ``python -m quant_hub.chains``, for a scheduler (``chains.py``).

**Two windows a day** (D195), New York time, so one missed chance doesn't
lose the day:

* ``MIDDAY``: from ``SETTLED`` (09:45) until ``CLOSE_LEAD`` (45 minutes)
  before the close. Before the open, option quotes are the previous
  session's, and the first quarter hour is noisy.
* ``NEAR_CLOSE``: from then on, 15:15 on a full day and 12:15 on a day that
  closes early (``trading_calendar.closes_at``). Connecting the app in the
  evening still counts here, as it did before; the scheduled command stops
  at the close.

**When a symbol is due:** today is an NYSE trading day, a window is open,
and no snapshot of that symbol from that source was taken in it. So a
second connection in the same window collects nothing, and a day with
neither window collected is missing. Nothing is backfilled.

**Coverage** (``coverage``): for each of the last ``COVERAGE_SESSIONS``
finished sessions, which watched symbols have no snapshot at all. A symbol
counts from its first snapshot on, so adding one doesn't make the days
before it missing; one that never had a snapshot is named apart. Sessions
before every symbol's first are left out.

**The request** is VARIANCE I3's wide band (decision 2):
``VARIANCE_REQUEST``, −6 to +3 ATM standard deviations with up to 41
strikes per expiry, so most of the variance is measured rather than
extrapolated. The fetch time is logged, so the first real runs measure
it.

**A results release ahead** (ER, D167, decision 4): ``targets(symbol)``
gives the expiries right after the symbol's next release, as days out,
when it's within three weeks (``EarningsService.collection_dtes``). They
join the request as ``after_dtes``, so the snapshot holds the expiries
the priced move needs (``models/earnings_move.py``). A failure there is
logged and the plain request runs.

A failed symbol is logged and the rest still run. Runs on the task-worker
thread; ``run`` blocks for each fetch.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from datetime import time as clock_time
from zoneinfo import ZoneInfo

from quant_hub.data.options import ChainRequest
from quant_hub.data.trading_calendar import closes_at, is_trading_day, last_session
from quant_hub.services.option_chains import ChainService
from quant_hub.storage.chain_store import ChainRun, ChainStore

_logger = logging.getLogger(__name__)

NEW_YORK = ZoneInfo("America/New_York")
SETTLED = clock_time(9, 45)
CLOSE_LEAD = timedelta(minutes=45)
MIDDAY, NEAR_CLOSE = "midday", "near the close"
COVERAGE_SESSIONS = 5
VARIANCE_REQUEST = ChainRequest(k_range_sd=(-6.0, 3.0), strikes_per_expiry=41)


@dataclass(frozen=True)
class CollectOutcome:
    symbol: str
    ok: bool
    snapshot: int | None = None
    quotes: int = 0
    seconds: float = 0.0
    message: str = ""

    def __str__(self) -> str:
        if self.ok:
            return (f"{self.symbol}: snapshot #{self.snapshot}, {self.quotes} quotes "
                    f"in {self.seconds:.0f} s")
        return f"{self.symbol}: failed, {self.message}"


@dataclass(frozen=True)
class Coverage:
    """What the last few finished sessions hold (module docstring)."""

    watchlist: tuple[str, ...]
    missing: tuple[tuple[date, tuple[str, ...]], ...]    # each session, oldest first
    never: tuple[str, ...]                               # no snapshot, ever
    last_run: ChainRun | None                            # the newest scheduled run

    @property
    def complete(self) -> int:
        """Sessions with every symbol that counted."""
        return sum(not symbols for _, symbols in self.missing)


def close_of(day: date) -> datetime:
    """The close of the trading day ``day``."""
    return datetime.combine(day, closes_at(day), tzinfo=NEW_YORK)


def window(now: datetime) -> str | None:
    """The window ``now`` (timezone-aware) falls in; None when none is open."""
    now = now.astimezone(NEW_YORK)
    if not is_trading_day(now.date()) or now.time() < SETTLED:
        return None
    return MIDDAY if now < close_of(now.date()) - CLOSE_LEAD else NEAR_CLOSE


class ChainCollector:
    def __init__(self, chains: ChainService, store: ChainStore, watchlist: Sequence[str],
                 source: str = "ibkr",
                 now: Callable[[], datetime] = lambda: datetime.now(NEW_YORK),
                 timer: Callable[[], float] = time.monotonic,
                 targets: Callable[[str], Sequence[float]] = lambda _symbol: ()) -> None:
        self._chains, self._store = chains, store
        self._watchlist = tuple(dict.fromkeys(s.strip().upper() for s in watchlist if s.strip()))
        self._source = source
        self._now, self._timer = now, timer
        self._targets = targets

    @property
    def watchlist(self) -> tuple[str, ...]:
        return self._watchlist

    def due(self) -> list[str]:
        """The watchlist symbols to collect now (module docstring)."""
        if not self._watchlist or self._source not in self._chains.source_names:
            return []
        now = self._now().astimezone(NEW_YORK)
        opened = window(now)
        if opened is None:
            return []
        return [s for s in self._watchlist if (now.date(), opened) not in self._taken(s)]

    def collect(self, symbol: str) -> CollectOutcome:
        """Snapshot one symbol with the wide request, and log the outcome. The
        GUI queues one symbol per worker task, so other work runs in between."""
        start = self._timer()
        try:
            chain, snapshot = self._chains.get_chain(symbol, self._source, self.request(symbol))
            outcome = CollectOutcome(symbol, True, snapshot, len(chain.quotes),
                                     self._timer() - start)
        except Exception as exc:                  # one symbol's failure never stops the rest
            outcome = CollectOutcome(symbol, False, seconds=self._timer() - start,
                                     message=str(exc))
        (_logger.info if outcome.ok else _logger.warning)("daily chains: %s", outcome)
        return outcome

    def request(self, symbol: str) -> ChainRequest:
        """The wide request, plus the expiries after a release ahead (module
        docstring)."""
        try:
            after = tuple(float(d) for d in self._targets(symbol))
        except Exception as exc:                  # a lookup's failure never stops a fetch
            _logger.warning("daily chains: %s: no release expiries: %s", symbol, exc)
            after = ()
        return replace(VARIANCE_REQUEST, after_dtes=after) if after else VARIANCE_REQUEST

    def run(self) -> list[CollectOutcome]:
        """Every due symbol in turn (scripts and tests; the GUI queues them)."""
        return [self.collect(symbol) for symbol in self.due()]

    def coverage(self) -> Coverage:
        """The last ``COVERAGE_SESSIONS`` finished sessions (module docstring)."""
        days: list[date] = []
        day = self._now().astimezone(NEW_YORK).date()
        while len(days) < COVERAGE_SESSIONS:
            day = last_session(day - timedelta(days=1))
            days.insert(0, day)
        taken = {s: {day for day, opened in self._taken(s) if opened} for s in self._watchlist}
        runs = self._store.runs(1)
        return Coverage(
            self._watchlist,
            tuple((d, tuple(s for s in self._watchlist
                            if taken[s] and min(taken[s]) < d and d not in taken[s]))
                  for d in days if any(t and min(t) <= d for t in taken.values())),
            tuple(s for s in self._watchlist if not taken[s]),
            runs[0] if runs else None)

    def _taken(self, symbol: str) -> set[tuple[date, str | None]]:
        """The New York day and window of each snapshot from the source.
        Snapshots are stamped in local time without a zone (the chain store's
        convention), so each is read as local first."""
        times = [s.as_of.astimezone(NEW_YORK) for s in self._store.snapshots(symbol)
                 if s.source == self._source]
        return {(t.date(), window(t)) for t in times}
