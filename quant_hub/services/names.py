"""The names Ctrl+K searches, read from the store and kept fresh (D176).

``data/names.py`` joins the lists and ranks what matches. This service
reads them: the SEC's company and fund maps, Massive's ticker list with
its newest session's dollars traded, the stored daily bars, the outside
series' catalog, the CUSIP map (whether Holders can look a fund up) and
the companies with SEC filings or facts stored.

- **``refresh``** compares stamps first: when each list was fetched, which
  bars are stored and to what day, which outside series, and the newest
  session. Only a change builds a new list. The main window asks at launch
  and each time the search box gets the focus.
- **The closes** a sum in Ctrl+K uses (CALC, D193) come with the names:
  each ticker's newest, as traded, from the market sessions or its daily
  bars, whichever is later. A bar synced during its own session isn't one.
- **``fetch_lists``** is Ctrl+K's "Fetch the ticker lists": the SEC's two
  maps, one request each, with the ``[sec] identity``. Nothing here
  fetches unless it's called. Massive's list comes with Movers' "Fetch
  latest".
- **A Massive list whose fetch never finished** isn't used: a company
  missing from half a list would look unlisted.

Runs on the task-worker thread. The list it returns never changes, so the
GUI thread searches it without a lock, and swaps in a new one whole.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from quant_hub.data.aligned import Kind, kind_for_unit
from quant_hub.data.calc import Close, Closes
from quant_hub.data.names import NameIndex, Series, build
from quant_hub.providers.massive import SOURCE
from quant_hub.services.external_data import ExternalDataService
from quant_hub.services.fund_holdings import FundHoldingsService
from quant_hub.services.fundamentals import FundamentalsService
from quant_hub.services.regression import DAILY_BARS, OUTSIDE_FREQUENCIES, outside_key
from quant_hub.services.workstation import WorkstationService
from quant_hub.storage.fundamentals_store import FundamentalsStore
from quant_hub.storage.holdings_store import HoldingsStore
from quant_hub.storage.market_store import SESSION, TICKERS, MarketStore

_logger = logging.getLogger(__name__)
CLOSE_DAYS = 10              # how far behind the newest session a ticker's last one is looked for


@dataclass(frozen=True)
class StoredNames:
    """The list, and what the box says when nothing matches: the SEC
    lists' date ("SEC 2026-12-21"), or Massive's without them, or "" with
    none stored; whether an SEC identity is set to fetch them; and each
    ticker's newest stored close."""

    index: NameIndex = field(default_factory=NameIndex, repr=False)
    lists: str = ""
    can_fetch: bool = False
    closes: Closes = field(default_factory=Closes, repr=False)


class NameService:
    def __init__(self, fundamentals: FundamentalsService, funds: FundHoldingsService,
                 fundamentals_store: FundamentalsStore, holdings_store: HoldingsStore,
                 market_store: MarketStore, workstation: WorkstationService,
                 external: ExternalDataService) -> None:
        self._fundamentals = fundamentals
        self._funds = funds
        self._companies = fundamentals_store
        self._holdings = holdings_store
        self._market = market_store
        self._workstation = workstation
        self._external = external
        self._stamps: tuple | None = None

    def refresh(self) -> StoredNames | None:
        """The names as stored now, or None when nothing changed since the
        last call."""
        bars = {}
        for s in self._workstation.stored_series(DAILY_BARS):
            bars[s.symbol] = max(bars.get(s.symbol, s.last.date()), s.last.date())
        series = tuple(
            Series(m.series, m.title, outside_key(m.source, m.series),
                   kind_for_unit(m.unit) is Kind.LEVEL, m.frequency in OUTSIDE_FREQUENCIES)
            for m in (row.meta for row in self._external.catalog()))
        sec, massive = self._companies.tickers_fetched_at(), self._market.fetched(SOURCE, TICKERS)
        last = self._market.coverage(SOURCE).last
        bar_closes = tuple(self._workstation.last_closes(date.today()))
        stamps = (sec, self._holdings.fund_tickers_fetched_at(), massive, last,
                  self._market.fetched(SOURCE, SESSION, last.isoformat()) if last else None,
                  self._market.cusips_stamp(), self._companies.companies_stamp(),
                  tuple(sorted(bars.items())), bar_closes, series)
        if stamps == self._stamps:
            return None
        index = build(
            massive=self._market.tickers(SOURCE).values() if massive else (),
            companies=self._companies.tickers(), funds=self._holdings.fund_tickers(),
            bars=bars, filers=self._companies.companies(),
            dollars=self._market.dollar_volumes(SOURCE, last) if last else {},
            mapped={c.ticker for c in self._market.cusips().values()}, series=series)
        sessions = self._market.last_closes(SOURCE, last - timedelta(CLOSE_DAYS)) if last else ()
        closes = Closes([*(Close(ticker, close, day) for ticker, day, close in sessions),
                         *(Close(symbol, close, day) for symbol, _, day, close in bar_closes)])
        self._stamps = stamps
        _logger.debug("Ctrl+K: %d names, %d outside series", len(index), len(series))
        return StoredNames(index, _date(("SEC", sec), ("Massive", massive)),
                           self._fundamentals.has_identity, closes)

    def fetch_lists(self) -> str:
        """The SEC's company and fund maps now, one request each; what came.
        Raises ``SecError`` (network, or no identity) or ``NportError`` (an
        unreadable fund map); a map fetched before that is kept."""
        companies = self._fundamentals.fetch_tickers()
        funds = self._funds.fetch_fund_tickers()
        return (f"the SEC's ticker lists: {companies:,} company tickers and {funds:,} fund "
                "tickers")


def _date(*lists: tuple[str, datetime | None]) -> str:
    return next((f"{name} {at:%Y-%m-%d}" for name, at in lists if at is not None), "")
