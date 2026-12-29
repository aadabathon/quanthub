"""What the store holds for the Chart page's marks (D202): one ticker's
trades, watched alerts, results releases, dividends and splits.

``ChartMarksService.read`` reads and fetches nothing. Each kind is read on
its own: one that fails, or that has nothing stored, is named in
``MarkRecords.missing`` with the page that has it, and the others still
show. ``data/chart_marks.py`` puts them on the candles.

- **Trades** are the imported activity's, every account together, matched
  by ticker. No account is passed on, so none can reach the chart.
- **Alerts** are those being watched with a price level (D184).
- **Results** are the stored 8-Ks with item 2.02, each on the session that
  reacted to it, and the next one: the date typed on Earnings, or its
  estimate (``data/earnings.py``).
- **Dividends and splits** are Massive's, as stored by the Dividends page
  and Movers.

Runs on the task-worker thread (the database).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date

from quant_hub.data.chart_marks import (
    ALERTS,
    DIVIDENDS,
    RESULTS,
    TRADES,
    MarkRecords,
    same_ticker,
)
from quant_hub.data.earnings import next_release, releases
from quant_hub.data.market_summary import Split
from quant_hub.providers.massive import SOURCE as MASSIVE
from quant_hub.services.activity import ActivityService
from quant_hub.services.alerts import AlertService
from quant_hub.services.corporate_actions import CorporateActionsService
from quant_hub.services.earnings import EarningsService
from quant_hub.services.fundamentals import FundamentalsService
from quant_hub.storage.market_store import SPLITS, MarketStore

_logger = logging.getLogger(__name__)


class ChartMarksService:
    def __init__(self, activity: ActivityService, alerts: AlertService,
                 fundamentals: FundamentalsService, corporate: CorporateActionsService,
                 market_store: MarketStore, earnings: EarningsService,
                 today: Callable[[], date] = date.today) -> None:
        self._activity = activity
        self._alerts = alerts
        self._fundamentals = fundamentals
        self._corporate = corporate
        self._market_store = market_store
        self._earnings = earnings
        self._today = today

    def read(self, symbol: str) -> MarkRecords:
        """``symbol``'s records (module docstring)."""
        ticker = same_ticker(symbol)
        found: dict[str, object] = {}
        missing: dict[str, str] = {}
        for kind, read in ((TRADES, self._trades), (ALERTS, self._watched),
                           (RESULTS, self._results), (DIVIDENDS, self._paid)):
            try:
                records, why = read(ticker)
            except Exception as exc:         # one kind can't lose the others, or the chart
                _logger.exception("chart marks: %s not read", kind)
                records, why = {}, f"couldn't be read: {exc}"
            found |= records
            if why:
                missing[kind] = why
        return MarkRecords(**found, missing=missing)

    # Each reads one kind: its records by field, and why there are none, or "".
    def _trades(self, ticker: str) -> tuple[dict, str]:
        every = self._activity.transactions()
        mine = tuple(t for t in every if ticker == same_ticker(
            t.option.underlying if t.option is not None else t.symbol))
        why = ("" if mine else f"none in {ticker}" if every
               else "none imported: import them on Trades")
        return {"trades": mine}, why

    def _watched(self, ticker: str) -> tuple[dict, str]:
        found = self._alerts.levels(ticker)
        return {"alerts": found}, "" if found else f"none watched on {ticker}: set one on Alerts"

    def _results(self, ticker: str) -> tuple[dict, str]:
        try:
            if ticker.isdigit():             # a foreign listing's, not a company's CIK
                raise ValueError(ticker)
            filings = self._fundamentals.filings(ticker, refresh=False).filings
        except ValueError:
            return {}, "no filings stored: fetch them on Filings"
        found = releases(filings)
        upcoming = next_release(found, self._today(), self._earnings.announced(ticker))
        return ({"releases": tuple(found), "next_release": upcoming},
                "" if found else "none among its stored filings")

    def _paid(self, ticker: str) -> tuple[dict, str]:
        dividends, fetched_at = self._corporate.dividends_held(ticker)
        splits: tuple[Split, ...] = self._market_store.splits_of(MASSIVE, ticker)
        why = []
        if fetched_at is None:
            why.append("no dividends stored: fetch them on Dividends")
        elif not dividends:
            why.append("no dividends paid")
        if self._market_store.fetched(MASSIVE, SPLITS) is None:
            why.append("no splits stored: Fetch latest on Movers")
        return {"dividends": dividends, "splits": splits}, "; ".join(why)
