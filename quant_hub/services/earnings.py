"""Earnings (ER, D164, D167): one company's releases, their reactions, the
quarters they report, and the moves the options priced, from the store.

``data/earnings.py`` holds the rules and ``models/earnings_move.py`` the
priced move (ERa, D165). This service gathers what they read:

- **``load(identifier)``** reads the store only:
  - the SEC filing index (S1, through ``FundamentalsService.filings``),
    whose results 8-Ks are the releases;
  - the stock's and SPY's daily closes, adjusted (D38) where stored;
  - FA1's quarterly statements (D135);
  - the option-chain snapshots (D33, D63). A past release is priced from
    the newest snapshot before it, within ``SNAPSHOT_SESSIONS``. The next
    release is priced from the newest snapshot, the first expiry on or
    after its ``earliest`` session (``data.earnings.next_release``), unless
    that snapshot is from before the last release: its expiries then hold
    both releases' variance, and two can't be told apart.

  What's missing is named in ``EarningsView.gaps``, with the fetch that
  fills it. The next release's date is the typed one when the page has
  one (decision 5), else EVT's estimate.
- **``plan(identifier)``** is "Fetch": the SEC index and the facts, as
  steps for the page's ``StepChain`` (with ``[sec] identity``).
- **``fetch_chain(identifier)``** is "Fetch the release's chain": one IBKR
  chain, the collector's wide request plus the next release's expiries,
  saved as every live chain is (D33). It needs TWS connected.
- **``collection_dtes(symbol)``** is the daily collector's hook (decision
  4): the next release's expiries when it's within ``COLLECT_DAYS``.

Every call runs on the TaskRunner (the database; the network on a fetch).
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta

import pandas as pd

from quant_hub.data import trading_calendar
from quant_hub.data.earnings import (
    COLLECT_DAYS,
    NEW_YORK,
    SESSIONS,
    History,
    NextRelease,
    PricedAgainstMoved,
    QuarterFigures,
    Reaction,
    Release,
    collection_days,
    history,
    next_release,
    priced_against_moved,
    quarter_for,
    reactions,
    releases,
)
from quant_hub.data.statements import Statements
from quant_hub.data.types import PriceBasis
from quant_hub.models.carry import implied_carry
from quant_hub.models.earnings_move import PricedMove, priced_move, snapshot_time
from quant_hub.services.chain_collector import VARIANCE_REQUEST
from quant_hub.services.corporate_actions import CorporateActionsService
from quant_hub.services.fundamentals import FundamentalsService
from quant_hub.services.market_summary import Step, StepResult
from quant_hub.services.option_chains import ChainService
from quant_hub.services.workstation import WorkstationService

_logger = logging.getLogger(__name__)

MARKET = "SPY"
STATE_KEY = "earnings"
"""The Earnings page's saved state, where its typed dates live (decision 5)."""
SNAPSHOT_SESSIONS = 5
"""Most sessions from a past release's snapshot to its reacting session:
further back, a slope in ordinary vol costs more (design 3.7)."""

STATEMENT_QUARTERS = 40
"""Quarters of statements read: ten years of releases' figures."""

CHAIN_SOURCE = "ibkr"
NEEDS_IDENTITY = " (needs [sec] identity)"
NO_INDEX = "no SEC filing index stored: Fetch"
NO_STATEMENTS = "no statements stored: Fetch (or Fetch from SEC on Financials)"
NO_CHAIN = ("no option chain stored: Fetch & fit on the Volatility Lab with TWS connected, "
            "or add it to [collect] chains")
PAST_CHAIN = "no chain in the week before"
CHAIN_TOO_OLD = ("the newest chain is from before the last release ({day}), so it prices that one "
                 "too: fetch a newer chain")


def closes_text(symbol: str) -> str:
    return f"no stored daily closes for {symbol}: sync them on the Regression page"


@dataclass(frozen=True)
class SnapshotUsed:
    """The stored chain a priced move came from."""

    id: int
    at: datetime            # New York
    source: str


@dataclass(frozen=True)
class ReleaseRow:
    """One release on the page: its reaction, its quarter, and its priced move."""

    release: Release
    reaction: Reaction
    quarter: QuarterFigures | None
    priced: PricedMove | None = None
    snapshot: SnapshotUsed | None = None
    note: str = ""          # why there's no priced move


@dataclass(frozen=True)
class NextView:
    """The next release and what the newest chain prices for it."""

    release: NextRelease
    priced: PricedMove | None
    snapshot: SnapshotUsed | None
    note: str = ""
    ex_dividend: date | None = None     # an ex-date before the second expiry


@dataclass(frozen=True)
class EarningsView:
    """What the page and ``python -m quant_hub.earnings`` show."""

    identifier: str
    company: str            # its ticker, or its name
    name: str
    cik: int | None
    today: date
    rows: tuple[ReleaseRow, ...] = ()           # newest first
    history: History | None = None
    priced_against_moved: PricedAgainstMoved | None = None
    next: NextView | None = None
    closes_note: str = ""
    gaps: tuple[str, ...] = ()


def parse_announced(value: object) -> tuple[date, str] | None:
    """A typed date as the page keeps it, ``{"date": "2027-01-27",
    "session": "after the close"}``, or None if it isn't one."""
    if not isinstance(value, Mapping):
        return None
    try:
        day = date.fromisoformat(str(value.get("date", "")))
    except ValueError:
        return None
    label = value.get("session")
    return (day, label) if label in SESSIONS else None


class EarningsService:
    def __init__(self, fundamentals: FundamentalsService, workstation: WorkstationService,
                 chains: ChainService, corporate: CorporateActionsService | None = None,
                 announced: Callable[[], Mapping[str, object]] = dict,
                 today: Callable[[], date] = date.today,
                 now: Callable[[], datetime] = lambda: datetime.now(NEW_YORK)) -> None:
        self._fundamentals = fundamentals
        self._workstation = workstation
        self._chains = chains
        self._corporate = corporate
        self._announced = announced
        self._today = today
        self._now = now

    @property
    def has_identity(self) -> bool:
        return self._fundamentals.has_identity

    @property
    def can_fetch_chain(self) -> bool:
        """IBKR is on in settings (the fetch also needs TWS connected)."""
        return CHAIN_SOURCE in self._chains.source_names

    def announced(self, ticker: str) -> tuple[date, str] | None:
        """The date typed on the page for ``ticker``, if any."""
        try:
            saved = self._announced() or {}
        except Exception:                       # the page's state, never fatal here
            return None
        return parse_announced(saved.get(ticker.upper()))

    # ---------------------------------------------------------------- read
    def load(self, identifier: str) -> EarningsView:
        """The company's view from the store (module docstring). Raises
        ``ValueError`` without an identifier."""
        identifier = identifier.strip().upper()
        if not identifier:
            raise ValueError("enter a ticker or CIK")
        today = self._today()
        try:
            index = self._fundamentals.filings(identifier, refresh=False)
        except ValueError:
            return EarningsView(identifier, identifier, identifier, None, today,
                                gaps=(NO_INDEX + ("" if self.has_identity else NEEDS_IDENTITY),))
        ticker = (index.ticker or ("" if identifier.isdigit() else identifier)).upper()
        label = ticker or index.profile.name
        found = releases(index.filings)
        gaps: list[str] = []
        closes, closes_note = self.closes(ticker) if ticker else (None, "no ticker")
        market, market_note = self.closes(MARKET)
        if closes is None:
            gaps.append(closes_text(ticker or label))
            measured = [Reaction(r, None, None, "no closes") for r in found]
        else:
            measured = reactions(found, closes, market, ticker, MARKET)
            if market is None:
                gaps.append(closes_text(MARKET) + " (for the move against it)")
        quarterly = self._quarterly(identifier, gaps)
        snapshots = self._snapshots(ticker)
        if not snapshots:
            gaps.append(NO_CHAIN)
        rows = []
        for reaction in measured:
            quarter = (quarter_for(reaction.release.seen, quarterly, today)
                       if quarterly is not None else None)
            priced, used, note = self._past_priced(reaction.release, snapshots)
            rows.append(ReleaseRow(reaction.release, reaction, quarter, priced, used, note))
        rows.reverse()
        pairs = [(r.priced.estimate.day, r.reaction.stock) for r in rows
                 if r.priced is not None and r.priced.move is not None and r.reaction.usable]
        upcoming = next_release(found, today, self.announced(ticker) if ticker else None)
        nxt = (self._next(ticker, upcoming, snapshots, found[-1] if found else None)
               if upcoming is not None else None)
        return EarningsView(identifier, label, index.profile.name, index.cik, today,
                            tuple(rows), history(measured), priced_against_moved(pairs), nxt,
                            closes_note if closes is not None else "", tuple(gaps))

    def closes(self, symbol: str) -> tuple[pd.Series | None, str]:
        """A symbol's stored daily closes, adjusted where stored (D38), else
        as traded, from the source reaching latest; and a note naming them."""
        found = [s for s in self._workstation.stored_series("1 day")
                 if s.symbol.upper() == symbol.upper()]
        if not found:
            return None, closes_text(symbol)
        adjusted = [s for s in found if s.basis is PriceBasis.ADJUSTED]
        best = max(adjusted or found, key=lambda s: s.last)
        series = self._workstation.history(best, "ALL").closes.astype(float)
        index = pd.DatetimeIndex(series.index)
        if index.tz is not None:
            index = index.tz_localize(None)
        series = pd.Series(series.to_numpy(), index=index.normalize())
        return series, (f"{symbol} closes from {best.source.upper()}, {best.basis.value}, "
                        f"through {best.last:%Y-%m-%d}")

    def _quarterly(self, identifier: str, gaps: list[str]) -> Statements | None:
        try:
            return self._fundamentals.statements(identifier, refresh=False,
                                                 quarters=STATEMENT_QUARTERS).quarterly
        except ValueError:
            gaps.append(NO_STATEMENTS)
            return None

    def _snapshots(self, ticker: str) -> list[tuple[SnapshotUsed, int]]:
        """Stored snapshots, newest first, with their times in New York."""
        if not ticker:
            return []
        return [(SnapshotUsed(s.id, snapshot_time(s.as_of), s.source), s.quotes)
                for s in self._chains.snapshots(ticker)]

    def _price(self, used: SnapshotUsed, reaction: date) -> PricedMove | None:
        try:
            chain = implied_carry(self._chains.load(used.id)).chain
            return priced_move(chain, used.at, reaction)
        except ValueError as exc:
            _logger.warning("earnings: snapshot #%d: %s", used.id, exc)
            return None

    def _past_priced(self, release: Release, snapshots
                     ) -> tuple[PricedMove | None, SnapshotUsed | None, str]:
        """The newest snapshot before the release, within SNAPSHOT_SESSIONS."""
        if release.session is None or release.reacting is None:
            return None, None, ""
        for used, _quotes in snapshots:
            if used.at >= release.session.at:
                continue
            between = trading_calendar.trading_days(used.at.date() + timedelta(days=1),
                                                    release.reacting)
            if len(between) > SNAPSHOT_SESSIONS:
                return None, None, PAST_CHAIN
            priced = self._price(used, release.reacting)
            return priced, used, "" if priced is not None else "the chain couldn't be read"
        return None, None, PAST_CHAIN if snapshots else ""

    def _next(self, ticker: str, upcoming: NextRelease, snapshots,
              last: Release | None) -> NextView:
        if not snapshots:
            return NextView(upcoming, None, None, NO_CHAIN)
        used = snapshots[0][0]
        # An estimate that has passed isn't a release: it may still come.
        if not upcoming.estimated and used.at >= upcoming.reacts_at:
            return NextView(upcoming, None, None, "the newest chain is after the release")
        if last is not None and (used.at < last.session.at if last.session is not None
                                 else used.at.date() < last.seen):
            return NextView(upcoming, None, None, CHAIN_TOO_OLD.format(day=last.seen))
        priced = self._price(used, upcoming.earliest)
        note = "" if priced is not None else "the chain couldn't be read"
        ex = None
        if self._corporate is not None and priced is not None and priced.second is not None:
            dividends, _short = self._corporate.stored(ticker)
            ex = next((d.ex_date for d in sorted(dividends or (), key=lambda d: d.ex_date)
                       if used.at.date() < d.ex_date <= priced.second.expiry), None)
        return NextView(upcoming, priced, used, note, ex)

    # --------------------------------------------------------------- fetch
    def plan(self, identifier: str) -> list[Step]:
        """"Fetch": the SEC filing index, then the facts. Raises
        ``ValueError`` without the identity or an identifier."""
        identifier = identifier.strip().upper()
        if not identifier:
            raise ValueError("enter a ticker or CIK")
        if not self.has_identity:
            raise ValueError("fetching needs [sec] identity in settings.toml (then restart)")
        return [Step(f"{identifier}: filing index", 0.0, lambda: self._index_step(identifier)),
                Step(f"{identifier}: statements", 0.0, lambda: self._facts_step(identifier))]

    def _index_step(self, identifier: str) -> StepResult:
        try:
            index = self._fundamentals.filings(identifier, refresh=True)
        except ValueError as exc:
            return StepResult(f"{identifier}: {exc}")
        count = len(releases(index.filings))
        return StepResult(f"{identifier}: {len(index.filings):,} filings stored, "
                          f"{count} results release{'s' if count != 1 else ''}")

    def _facts_step(self, identifier: str) -> StepResult:
        try:
            found = self._fundamentals.statements(identifier, refresh=True,
                                                  quarters=STATEMENT_QUARTERS)
        except ValueError as exc:
            return StepResult(f"{identifier}: {exc}")
        return StepResult(f"{identifier}: {len(found.quarterly.periods)} quarters of statements")

    def collection_dtes(self, symbol: str) -> tuple[float, ...]:
        """The collector's extra expiries for ``symbol`` (decision 4): the
        next release's, as days out, when it's within ``COLLECT_DAYS``. An
        estimate a few days past still counts: ``next_release`` keeps it
        while its release may yet come."""
        symbol = symbol.strip().upper()
        try:
            index = self._fundamentals.filings(symbol, refresh=False)
        except ValueError:
            return ()
        today = self._today()
        upcoming = next_release(releases(index.filings), today, self.announced(symbol))
        if upcoming is None or (upcoming.day - today).days > COLLECT_DAYS:
            return ()
        if upcoming.day < today and not upcoming.estimated:
            return ()                           # the date typed has passed: it's out
        return self._after_dtes(upcoming)

    def _after_dtes(self, upcoming: NextRelease) -> tuple[float, ...]:
        """Each collection day as "the first expiry at least this many days
        out": its 16:00 close less half a day, so that day's expiry counts."""
        now = self._now()
        out = []
        for day in collection_days(upcoming):
            close = datetime.combine(day, time(16, 0), NEW_YORK)
            days = (close - now).total_seconds() / 86400.0 - 0.5
            if days > 0:
                out.append(round(days, 4))
        return tuple(out)

    def fetch_chain(self, identifier: str) -> str:
        """"Fetch the release's chain" (module docstring). Raises
        ``ValueError`` when there's no next release or IBKR is off."""
        identifier = identifier.strip().upper()
        if not self.can_fetch_chain:
            raise ValueError("IBKR is off in settings: the chain comes from TWS")
        index = self._fundamentals.filings(identifier, refresh=False)
        ticker = (index.ticker or identifier).upper()
        upcoming = next_release(releases(index.filings), self._today(), self.announced(ticker))
        if upcoming is None:
            raise ValueError("no next release to fetch the chain for: type its date")
        request = replace(VARIANCE_REQUEST, after_dtes=self._after_dtes(upcoming))
        chain, snapshot = self._chains.get_chain(ticker, CHAIN_SOURCE, request)
        return (f"{ticker}: chain saved as snapshot #{snapshot}, {len(chain.quotes):,} quotes "
                f"on {len(chain.expiries)} expiries")
