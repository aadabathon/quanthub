"""Dividends and short interest for a ticker (S2, DVD, SI, D140).

``CorporateActionsService`` serves the Dividends and Short interest pages:
the records from the store, fetched from Massive first only on request
(``refresh``, "Fetch from Massive"), with the ticker's stored closes as
quoted (``WorkstationService.quoted_closes``) for the yields and the chart.

- **Massive's free plan** serves more than the two years D140 assumed:
  on 2026-12-04, MSFT's dividends from 2004 and its short interest from
  2017. The one ``MassiveClient`` Quant Hub shares spaces every request
  under its five a minute, so a fetch here waits its turn behind bar
  syncs.
- **Covered from** (D162): the earliest day the stored history is
  complete from. The dividend growth rates, the yield chart and the
  description's yields need their base year inside it.
  - **A fetch covers from its earliest record, or two years back,
    whichever is earlier.** A fetch asks for every record the plan
    serves (``dividend_records`` and ``short_interest`` have no date
    filter), so from the earliest record served to the fetch, none the
    plan holds is missing. A fetch that served less than two years still
    covers two years back, as D140 said: a company that paid nothing
    then had nothing to serve. So it never claims less than D140 did.
  - **A store fetched before D162** is read the same way: the earliest
    stored record, or the stored ``covers_from``, whichever is earlier.
    Every stored record came from a fetch that asked for all of them, so
    nothing is fetched again and the store's shape doesn't change.
  - The store keeps the earliest across fetches.
- **Without a key,** stored records still show; fetching says how to add
  one. Without stored records, "Show" says to fetch.

Runs on the task-worker thread (database, and the network on a fetch).
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

import pandas as pd

from quant_hub.data.dividends import DividendRecord
from quant_hub.data.short_interest import ShortInterest
from quant_hub.providers.massive import SOURCE, MassiveClient, MassiveError
from quant_hub.services.not_stored import NotStoredError
from quant_hub.services.workstation import WorkstationService
from quant_hub.storage.corporate_store import DIVIDENDS, SHORT_INTEREST, CorporateStore

_logger = logging.getLogger(__name__)

#: How far back a fetch covers at least (D140): it never claims less (D162).
PLAN_HISTORY = timedelta(days=730)
NO_KEY = ('set [massive] key = "…" in settings.toml (a free key from massive.com) and '
          "restart to fetch")


@dataclass(frozen=True)
class CorporateData:
    """One ticker's records of one kind, with its closes and provenance."""

    ticker: str
    dividends: tuple[DividendRecord, ...] = field(default=(), repr=False)
    short_interest: tuple[ShortInterest, ...] = field(default=(), repr=False)
    fetched_at: datetime | None = None
    covers_from: date | None = None
    closes: pd.Series | None = field(default=None, repr=False)
    closes_note: str = ""
    note: str = ""                   # a failed fetch served from the store, or ""


def covered_from(days: Iterable[date], floor: date | None) -> date | None:
    """The earliest day a history is complete from: its earliest record's
    day, or ``floor``, whichever is earlier (module docstring, D162). None
    with neither."""
    return min((d for d in (*days, floor) if d is not None), default=None)


def _days(records, kind: str) -> list[date]:
    return [r.ex_date for r in records] if kind == DIVIDENDS else [r.settled for r in records]


class CorporateActionsService:
    def __init__(self, store: CorporateStore, client: MassiveClient | None,
                 workstation: WorkstationService,
                 now: Callable[[], datetime] = datetime.now) -> None:
        self._store = store
        self._client = client
        self._workstation = workstation
        self._now = now

    @property
    def has_key(self) -> bool:
        return self._client is not None

    def dividends(self, ticker: str, refresh: bool = False) -> CorporateData:
        """The ticker's dividends (module docstring)."""
        return self._load(ticker.strip().upper(), DIVIDENDS, refresh)

    def fetch_dividends(self, tickers: Sequence[str], since: date, through: date) -> int:
        """Many tickers' dividends gone ex from ``since``, in one request,
        saved ticker by ticker (World, D179); how many came. ``through`` is
        the latest session: a dividend ex after it is only declared. A
        ticker that paid none is recorded as fetched, from ``since``."""
        if self._client is None:
            raise MassiveError(NO_KEY)
        fetched_at = self._now()
        served = self._client.dividends_of(tickers, since, through)
        for ticker, records in served.items():
            self._store.save_dividends(SOURCE, ticker, records, fetched_at, since)
        return sum(len(records) for records in served.values())

    def dividends_held(self, ticker: str) -> tuple[tuple[DividendRecord, ...], datetime | None]:
        """The ticker's stored dividends, oldest first, and when they were
        last fetched (None if never): the store only."""
        held = self._store.fetched(SOURCE, ticker, DIVIDENDS)
        if held is None:
            return (), None
        return tuple(self._store.dividends(SOURCE, ticker)), held[0]

    def short_interest(self, ticker: str, refresh: bool = False) -> CorporateData:
        """The ticker's short-interest reports (module docstring)."""
        return self._load(ticker.strip().upper(), SHORT_INTEREST, refresh)

    def stored(self, ticker: str) -> tuple[tuple[DividendRecord, ...] | None,
                                           tuple[ShortInterest, ...] | None]:
        """The ticker's stored dividends and short interest, each None when
        never fetched (EVT, D148): the store only, without the closes."""
        ticker = ticker.strip().upper()
        dividends = (None if self._store.fetched(SOURCE, ticker, DIVIDENDS) is None
                     else tuple(self._store.dividends(SOURCE, ticker)))
        short = (None if self._store.fetched(SOURCE, ticker, SHORT_INTEREST) is None
                 else tuple(self._store.short_interest(SOURCE, ticker)))
        return dividends, short

    def _load(self, ticker: str, kind: str, refresh: bool) -> CorporateData:
        if not ticker:
            raise ValueError("enter a ticker")
        word = "dividends" if kind == DIVIDENDS else "short interest"
        note = ""
        if refresh:
            if self._client is None:
                raise MassiveError(NO_KEY)
            try:
                fetched_at = self._now()
                served = (self._client.dividend_records(ticker) if kind == DIVIDENDS
                          else self._client.short_interest(ticker))
                covers_from = covered_from(_days(served, kind),
                                           fetched_at.date() - PLAN_HISTORY)
                save = (self._store.save_dividends if kind == DIVIDENDS
                        else self._store.save_short_interest)
                save(SOURCE, ticker, served, fetched_at, covers_from)
            except MassiveError as exc:
                held = self._store.fetched(SOURCE, ticker, kind)
                if held is None:
                    raise
                note = f"the fetch failed ({exc}); serving the {word} fetched {held[0]:%Y-%m-%d}"
                _logger.warning("corporate actions: %s", note)
        held = self._store.fetched(SOURCE, ticker, kind)
        if held is None:
            raise NotStoredError(f"no {word} stored for {ticker}", "press Fetch from Massive")
        closes, closes_note = self._workstation.quoted_closes(ticker)
        stored = tuple(self._store.dividends(SOURCE, ticker) if kind == DIVIDENDS
                       else self._store.short_interest(SOURCE, ticker))
        records = {"dividends" if kind == DIVIDENDS else "short_interest": stored}
        # A store fetched before D162 holds two years' coverage beside older
        # records: read from the earliest (module docstring).
        return CorporateData(ticker, fetched_at=held[0],
                             covers_from=covered_from(_days(stored, kind), held[1]),
                             closes=closes, closes_note=closes_note, note=note, **records)
