"""Dividends and short interest for a ticker (S2, DVD, SI, D140).

``CorporateActionsService`` serves the Dividends and Short interest pages:
the records from the store, fetched from Massive first only on request
(``refresh``, "Fetch from Massive"), with the ticker's stored closes as
quoted (``WorkstationService.quoted_closes``) for the yields and the chart.

- **Massive's free plan** serves two years of each. The one ``MassiveClient``
  Quant Hub shares spaces every request under its five a minute, so a
  fetch here waits its turn behind bar syncs.
- **Covered from:** each fetch records the earliest day it covered (two
  years back from the fetch), and the store keeps the earliest across
  fetches. The dividend growth rates need their base year inside it.
- **Without a key,** stored records still show; fetching says how to add
  one. Without stored records, "Show" says to fetch.

Runs on the task-worker thread (database, and the network on a fetch).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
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

#: How far back one fetch reaches on Massive's free plan.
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
                covers_from = fetched_at.date() - PLAN_HISTORY
                if kind == DIVIDENDS:
                    self._store.save_dividends(SOURCE, ticker, self._client.dividend_records(
                        ticker), fetched_at, covers_from)
                else:
                    self._store.save_short_interest(SOURCE, ticker, self._client.short_interest(
                        ticker), fetched_at, covers_from)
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
        records = {"dividends": tuple(self._store.dividends(SOURCE, ticker))} \
            if kind == DIVIDENDS else \
            {"short_interest": tuple(self._store.short_interest(SOURCE, ticker))}
        return CorporateData(ticker, fetched_at=held[0], covers_from=held[1], closes=closes,
                             closes_note=closes_note, note=note, **records)
