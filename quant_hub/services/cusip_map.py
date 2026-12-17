"""The CUSIP map, kept: OpenFIGI steps for the identifiers that need a
ticker (HMAP, D143; widened by HDSa, D170).

A fund's N-PORT and a manager's 13F name a security by CUSIP, never by
ticker. ``cusip_tickers`` (schema v18) keeps OpenFIGI's mapping. The
Heatmap fills it from the index and sector funds it draws (D143), and
since HDSa, Ctrl+K's "Fetch fund holdings…" fills it from any fund it
stores, so a broad fund widens the names Holders covers (D170, answer 5).
Both plan the same way, here:

- **Which identifiers:** a report's common-equity lines in shares, by
  CUSIP, or by ISIN for a line filed without one (``data/heatmap.py``'s
  ``constituents``, D153), as the Heatmap maps them.
- **Which are due** (D143): those with no mapping, a mapping 90 days old,
  or a ticker missing from the latest stored session (a ticker change).
- **The steps:** OpenFIGI batches of ten, 2.4 s apart, each a task of its
  own, so the page's or the window's ``StepChain`` frees the single
  worker between them. A broad fund maps in minutes: 3,500 names are 350
  batches, about 14 minutes the first time.
- **One client:** the app builds one ``CusipMapService`` (``Core.cusip_map``)
  and the Heatmap uses it too, so both chains share one OpenFIGI client,
  which spaces every request, theirs together, 2.4 s apart.

Runs on the task-worker thread.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import datetime, timedelta

from quant_hub.data.heatmap import constituents
from quant_hub.providers.massive import SOURCE
from quant_hub.providers.openfigi import (
    JOBS_PER_REQUEST,
    MIN_INTERVAL_S,
    OpenFigiClient,
)
from quant_hub.providers.sec_edgar import SecError
from quant_hub.services.fund_holdings import FundHoldingsService
from quant_hub.services.market_summary import Step, StepResult
from quant_hub.storage.market_store import CusipTicker, MarketStore

MAP_STALE = timedelta(days=90)
FIGI_SPACING_S = MIN_INTERVAL_S


class CusipMapService:
    def __init__(self, store: MarketStore, holdings: FundHoldingsService,
                 figi: OpenFigiClient | None = None,
                 now: Callable[[], datetime] = datetime.now) -> None:
        self._store = store
        self._holdings = holdings
        self._figi = figi if figi is not None else OpenFigiClient()
        self._now = now

    def identifiers(self, fund: str) -> list[str]:
        """The fund's newest stored report's identifiers to map, heaviest
        first; none without a stored report."""
        report = self._holdings.stored(fund)
        return [c.ident for c in constituents(report)] if report is not None else []

    def plan(self, idents: Iterable[str]) -> StepResult:
        """The due ones among ``idents`` (module docstring), as OpenFIGI
        steps."""
        wanted = list(dict.fromkeys(idents))
        held = self._store.cusips()
        last = self._store.coverage(SOURCE).last
        listed = set(self._store.closes(SOURCE, last)) if last else None
        stamp = self._now()
        due = [c for c in wanted if c not in held
               or stamp - held[c].fetched_at > MAP_STALE
               or (listed is not None and held[c].ticker and held[c].ticker not in listed)]
        batches = [due[i:i + JOBS_PER_REQUEST] for i in range(0, len(due), JOBS_PER_REQUEST)]
        more = tuple(Step(f"OpenFIGI, identifiers {i * JOBS_PER_REQUEST + 1}–"
                          f"{i * JOBS_PER_REQUEST + len(b)} of {len(due)}", FIGI_SPACING_S,
                          lambda b=b: self._map(b)) for i, b in enumerate(batches))
        return StepResult(f"{len(due)} of {len(wanted)} identifiers to map", more)

    def fund_steps(self, fund: str) -> list[Step]:
        """"Fetch fund holdings…" (D62, widened by D170): the fund's
        latest N-PORT, then its identifiers mapped. Raises ``LookupError``
        for an empty ticker."""
        fund = fund.strip().upper()
        if not fund:
            raise LookupError("enter a fund's ticker")
        return [Step(f"{fund}'s N-PORT", 0.0, lambda: self._fetch_fund(fund)),
                Step(f"{fund}'s identifiers to map", 0.0,
                     lambda: self.plan(self.identifiers(fund)))]

    def _fetch_fund(self, fund: str) -> StepResult:
        report = self._holdings.holdings(fund, refresh=True)
        return StepResult(f"{fund}: {len(report.holdings)} holdings as of {report.report_date}")

    def _map(self, batch: list[str]) -> StepResult:
        matches = self._figi.map_ids(batch)
        stamp = self._now()
        self._store.save_cusips([CusipTicker(c, m.ticker if m else "", m.name if m else "",
                                             m.figi if m else "", stamp)
                                 for c, m in matches.items()])
        found = sum(1 for m in matches.values() if m is not None)
        return StepResult(f"OpenFIGI: {found} of {len(batch)} mapped")


def fatal(exc: Exception) -> bool:
    """A fund's chain stops when the SEC can't be reached or refuses (the
    identity), or the ticker names nothing; a failed OpenFIGI batch is
    noted and the chain goes on."""
    return isinstance(exc, (SecError, LookupError))
