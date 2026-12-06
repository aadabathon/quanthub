"""The Heatmap page's work (HMAP, D143): an index or the watchlist as tiles.

``HeatmapService`` gathers, for ``data/heatmap.py``:

- **The constituents and weights** from the index fund's newest stored
  N-PORT (``FundHoldingsService.stored``, no network);
- **each line's ticker** from ``cusip_tickers`` (OpenFIGI's mapping, kept),
  by its CUSIP, or by its ISIN for a line filed without one (D153);
- **the sectors** from the 11 Select Sector funds' stored reports;
- **the session** from S3's store (``MarketSummaryService.view``): each
  ticker's close, change and market cap. The closes of the session on or
  before the report date drift the weights.

**With no session stored** (D151), the map is the holdings alone: the
weights as filed, the sectors, and no closes, changes or market caps, so
no colors. The note says where sessions come from: Fetch latest on the
Movers page. Before D151 the view refused, and the page stayed empty
after "Fetch holdings" had stored everything it fetches.

**Fetching** ("Fetch holdings") is a list of ``Step`` objects the page
runs one per task (``gui/step_chain.py``):
1. each fund's N-PORT check (the index fund, then the sector funds), at
   the SEC's own pace;
2. a planning step that finds the identifiers (CUSIPs and ISINs) to map,
   then OpenFIGI batches of ten, 2.4 s apart.

An identifier is mapped again when its mapping is 90 days old, or when its
ticker has no row in the latest stored session (a ticker change). Without
an SEC identity, the stored reports show, and fetching says how to add
one. Runs on the task-worker thread.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from quant_hub.data.heatmap import (
    INDEXES,
    OTHER,
    SECTOR_FUNDS,
    UNCLASSIFIED,
    WATCHLIST,
    Tile,
    constituents,
    drifted_weights,
    id_label,
    sector_map,
)
from quant_hub.data.holdings import FundHoldings
from quant_hub.providers.massive import SOURCE
from quant_hub.providers.openfigi import (
    JOBS_PER_REQUEST,
    MIN_INTERVAL_S,
    OpenFigiClient,
)
from quant_hub.providers.sec_edgar import SecError
from quant_hub.services.fund_holdings import FundHoldingsService
from quant_hub.services.fundamentals import NO_IDENTITY
from quant_hub.services.market_summary import MarketSummaryService, Step, StepResult
from quant_hub.storage.market_store import CusipTicker, MarketStore

_logger = logging.getLogger(__name__)

UNIVERSES = (*INDEXES, WATCHLIST)
MAP_STALE = timedelta(days=90)
FIGI_SPACING_S = MIN_INTERVAL_S
NO_SESSION = ("no market session stored, so there are no prices or colors: press Fetch latest "
              "on the Movers page")


@dataclass(frozen=True)
class HeatmapView:
    """A universe's tiles for one stored session (or none stored), and what
    the page says about where they came from."""

    universe: str
    day: date | None                # None: no session stored, the holdings alone
    previous_day: date | None
    tiles: tuple[Tile, ...] = field(repr=False)
    report: FundHoldings | None = field(repr=False)        # the index's N-PORT
    sector_dates: dict[str, str] = field(default_factory=dict)   # fund: report date
    unmapped: int = 0
    unclassified: int = 0
    filed_weights: int = 0          # kept their filed share (no close on the report date)
    sessions: tuple[date, ...] = ()
    note: str = ""


class HeatmapService:
    def __init__(self, holdings: FundHoldingsService, market: MarketSummaryService,
                 store: MarketStore, figi: OpenFigiClient | None = None,
                 watchlist: Callable[[], list[str]] = list,
                 now: Callable[[], datetime] = datetime.now) -> None:
        self._holdings = holdings
        self._market = market
        self._store = store
        self._figi = figi if figi is not None else OpenFigiClient()
        self._watchlist = watchlist
        self._now = now

    @property
    def has_identity(self) -> bool:
        return self._holdings.has_identity

    # ---------------------------------------------------------------- view
    def view(self, universe: str, day: date | None = None) -> HeatmapView:
        """The universe's tiles on the stored session ``day`` (the latest
        when None; with none stored, the holdings alone). Raises
        ``ValueError`` when the session asked for, or the index's report,
        isn't stored."""
        if universe not in UNIVERSES:
            raise ValueError(f"the universe is one of {UNIVERSES}, not {universe!r}")
        market = (self._market.view(day) if day is not None or self._market.coverage().sessions
                  else None)
        movers = {m.ticker: m for m in market.movers} if market is not None else {}
        cusips = self._store.cusips()
        sector_reports = {f: r for f in SECTOR_FUNDS if (r := self._holdings.stored(f))}
        sectors = sector_map(sector_reports)
        sector_dates = {f: r.report_date for f, r in sector_reports.items()}
        if market is None:
            notes = [NO_SESSION]
        else:
            notes = [market.note] if market.note else []
        if not sector_reports:
            notes.append("no sector funds' holdings stored, so every stock is Unclassified: "
                         "press Fetch holdings")
        if universe == WATCHLIST:
            return self._watchlist_view(market, movers, cusips, sectors, sector_dates, notes)
        fund = INDEXES[universe]
        report = self._holdings.stored(fund)
        if report is None:
            raise ValueError(f"no {fund} holdings stored for the {universe}: press Fetch "
                             "holdings")
        weights: dict[str, float] = {}
        meta: dict[str, tuple[str | None, str, str, str]] = {}  # key: (ticker, name, id, ISIN)
        unmapped = 0
        for c in constituents(report):
            mapped = cusips.get(c.ident)
            ticker = mapped.ticker if mapped is not None and mapped.ticker else None
            key = ticker or id_label(c.ident)
            unmapped += ticker is None
            weights[key] = weights.get(key, 0.0) + c.weight
            meta.setdefault(key, (ticker, c.name, c.ident, c.isin.strip().upper()))
        filed = date.fromisoformat(report.report_date)
        sessions = market.sessions if market is not None else ()
        session_day = market.day if market is not None else filed
        then_day = _on_or_before(sessions, filed)
        then = self._store.closes(SOURCE, then_day) if then_day is not None else {}
        now = {t: m.row.close for t, m in movers.items()}
        # With no session, ``now`` is empty: every weight keeps its filed share.
        drifted, kept = drifted_weights(weights, now, then, self._store.splits(SOURCE),
                                        then_day or session_day, session_day)
        if then_day is None and market is not None:
            notes.append(f"weights as filed on {report.report_date}: no stored session reaches "
                         "back that far (backfill on the Movers page)")
        tiles = []
        unclassified = 0
        for key, weight in sorted(drifted.items(), key=lambda kv: -kv[1]):
            ticker, name, ident, isin = meta[key]
            # by its identifier, or its ISIN when a sector fund filed only that
            sector = sectors.get(ident) or sectors.get(isin, UNCLASSIFIED)
            unclassified += sector == UNCLASSIFIED
            mover = movers.get(ticker) if ticker else None
            tiles.append(Tile(key, ticker, mover.name if mover and mover.name else name, sector,
                              weight, mover.row.close if mover else None,
                              mover.change if mover else None, mover.cap if mover else None,
                              ident))
        if unmapped:
            have = "stock has" if unmapped == 1 else "stocks have"
            notes.append(f"{unmapped} {have} no ticker yet: press Fetch holdings")
        return HeatmapView(universe, market.day if market is not None else None,
                           market.previous_day if market is not None else None, tuple(tiles),
                           report, sector_dates, unmapped, unclassified, kept, sessions,
                           "; ".join(notes))

    def _watchlist_view(self, market, movers, cusips, sectors, sector_dates, notes
                        ) -> HeatmapView:
        """The Markets watchlist's symbols as tiles; ``market`` is None when
        no session is stored."""
        by_ticker = {m.ticker: sectors[c] for c, m in cusips.items()
                     if m.ticker and c in sectors}
        symbols = list(dict.fromkeys(s.strip().upper() for s in self._watchlist() if s.strip()))
        if not symbols:
            notes.append("the Markets watchlist is empty: add symbols on Markets")
        tiles = []
        for symbol in symbols:
            mover = movers.get(symbol)
            tiles.append(Tile(symbol, symbol, mover.name if mover else "",
                              by_ticker.get(symbol, OTHER), None,
                              mover.row.close if mover else None,
                              mover.change if mover else None, mover.cap if mover else None))
        if market is None:
            return HeatmapView(WATCHLIST, None, None, tuple(tiles), None, sector_dates, 0, 0, 0,
                               (), "; ".join(notes))
        missing = [s for s in symbols if s not in movers]
        if missing:
            notes.append(f"not in the session: {', '.join(missing[:5])}"
                         + ("…" if len(missing) > 5 else ""))
        return HeatmapView(WATCHLIST, market.day, market.previous_day, tuple(tiles), None,
                           sector_dates, 0, 0, 0, market.sessions, "; ".join(notes))

    # --------------------------------------------------------------- steps
    def steps(self, universe: str) -> list[Step]:
        """"Fetch holdings": each fund's N-PORT check, then the mapping
        (module docstring)."""
        if not self.has_identity:
            raise SecError(NO_IDENTITY)
        funds = ([INDEXES[universe]] if universe in INDEXES else []) + list(SECTOR_FUNDS)
        steps = [Step(f"{fund}'s N-PORT", 0.0, lambda f=fund: self._fetch_fund(f))
                 for fund in funds]
        steps.append(Step("the identifiers to map", 0.0, self.plan_mapping))
        return steps

    def _fetch_fund(self, fund: str) -> StepResult:
        report = self._holdings.holdings(fund, refresh=True)
        return StepResult(f"{fund}: {len(report.holdings)} holdings as of {report.report_date}")

    def plan_mapping(self) -> StepResult:
        """The stored reports' identifiers (CUSIPs, or ISINs for lines filed
        without one) with no mapping, one 90 days old, or a ticker missing
        from the latest stored session, as OpenFIGI steps."""
        wanted = []
        for fund in (*INDEXES.values(), *SECTOR_FUNDS):
            report = self._holdings.stored(fund)
            if report is not None:
                wanted += [c.ident for c in constituents(report)]
        wanted = list(dict.fromkeys(wanted))
        held = self._store.cusips()
        sessions = self._market.coverage()
        listed = set(self._store.closes(SOURCE, sessions.last)) if sessions.last else None
        stamp = self._now()
        due = [c for c in wanted if c not in held
               or stamp - held[c].fetched_at > MAP_STALE
               or (listed is not None and held[c].ticker and held[c].ticker not in listed)]
        batches = [due[i:i + JOBS_PER_REQUEST] for i in range(0, len(due), JOBS_PER_REQUEST)]
        more = tuple(Step(f"OpenFIGI, identifiers {i * JOBS_PER_REQUEST + 1}–"
                          f"{i * JOBS_PER_REQUEST + len(b)} of {len(due)}", FIGI_SPACING_S,
                          lambda b=b: self._map(b)) for i, b in enumerate(batches))
        return StepResult(f"{len(due)} of {len(wanted)} identifiers to map", more)

    def _map(self, batch: list[str]) -> StepResult:
        matches = self._figi.map_ids(batch)
        stamp = self._now()
        rows = [CusipTicker(c, m.ticker if m else "", m.name if m else "", m.figi if m else "",
                            stamp) for c, m in matches.items()]
        self._store.save_cusips(rows)
        found = sum(1 for m in matches.values() if m is not None)
        return StepResult(f"OpenFIGI: {found} of {len(batch)} mapped")


def _on_or_before(sessions, day: date) -> date | None:
    earlier = [d for d in sessions if d <= day]
    return earlier[-1] if earlier else None
