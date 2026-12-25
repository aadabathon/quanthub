"""The World board: a stored session's countries and commodities (WEI, GLCO, D177, D179).

``WorldService`` serves the World page and ``python -m quant_hub.world``
(``data/world.py`` holds the list and the math):

- **Reading** (``view``) needs no network: the funds' rows in the stored
  sessions (S3), the splits, and their distributions from the dividends
  table (S2). A change whose anchor session isn't stored has none, and says
  which session it needs.
- **Fetching** (``steps``) is a plan for ``StepChain``, one request a
  step, asking only for what's missing:
  1. the splits;
  2. every session after the last stored, oldest first, as Movers' "Fetch
     latest" does. Only the newest would leave a hole "Fetch latest" never
     fills, since it starts after the last stored. On an empty store it's
     the newest alone, first, so a chain stopped early leaves no old
     session as the last;
  3. the anchors still missing, of the latest session and of the one
     shown;
  4. every fund's distributions, in one request, from the first day any
     stored session can need.
- **How far the distributions reach.** A fetch knows every ex-date up to
  the latest session complete when it ran (``known_through``): a
  dividend's row may not be final before its ex-date's session is served.
  A fund whose last fetch doesn't reach the session shown has a price-only
  change since, and the view's note says so.

Steps and views run on the task-worker thread (database and network).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from quant_hub.data.dividends import DividendRecord
from quant_hub.data.market_summary import DayRow, Split
from quant_hub.data.trading_calendar import is_trading_day, trading_days
from quant_hub.data.world import (
    FUNDS,
    HORIZONS,
    MAX_MISSING,
    TICKERS,
    Fund,
    Move,
    Position,
    anchor,
    footing,
    move,
    position,
    sessions_after,
    year_sessions,
)
from quant_hub.providers.massive import SOURCE, MassiveError
from quant_hub.services.corporate_actions import CorporateActionsService
from quant_hub.services.market_summary import (
    NEW_YORK,
    NO_KEY,
    SETTLED,
    SPACING_S,
    MarketSummaryService,
    Step,
    StepResult,
)
from quant_hub.services.not_stored import NotStoredError
from quant_hub.services.workstation import WorkstationService
from quant_hub.storage.market_store import MarketStore

GONE = "No trade in this session. The fund may have closed or changed its ticker."


@dataclass(frozen=True)
class Anchor:
    """The session a column compares with, and how many the change covers."""

    day: date
    sessions: int
    stored: bool


@dataclass(frozen=True)
class WorldRow:
    """One fund on the board."""

    fund: Fund
    row: DayRow | None                       # None: no trade in the session
    moves: Mapping[str, Move] = field(repr=False)          # by horizon
    position: Position = field(repr=False)
    why: str                                 # why there's no 52-week position, or ""
    levels: Mapping[date, float] = field(repr=False)       # the year's, on footing's scale
    paid_through: date | None                # distributions known up to here; None: never fetched
    has_bars: bool                           # daily bars stored, so Prices can show it

    @property
    def ticker(self) -> str:
        return self.fund.ticker


@dataclass(frozen=True)
class WorldView:
    """A stored session's board, with what the page says about it."""

    day: date
    rows: tuple[WorldRow, ...] = field(repr=False)
    anchors: Mapping[str, Anchor]
    sessions: tuple[date, ...] = field(repr=False)     # stored, oldest first
    year: tuple[date, ...] = field(repr=False)         # the 52-week window's sessions
    year_stored: int
    year_why: str                                      # why no fund has a 52-week position, or ""
    year_reachable: bool                               # a backfill would give it one
    missing: int                                       # in the plan's two years
    note: str = ""                                     # what the changes leave out, or ""


def known_through(fetched_at: datetime) -> date:
    """The last ex-date a fetch at ``fetched_at`` (local time, as
    ``CorporateActionsService`` stamps it) is sure of: the latest session
    complete then (module docstring)."""
    now = fetched_at.astimezone(NEW_YORK)
    day = now.date()
    if is_trading_day(day) and now.time() < SETTLED:
        day -= timedelta(days=1)
    return day


class WorldService:
    def __init__(self, market: MarketSummaryService, store: MarketStore,
                 corporate: CorporateActionsService, workstation: WorkstationService) -> None:
        self._market = market
        self._store = store
        self._corporate = corporate
        self._workstation = workstation

    @property
    def has_key(self) -> bool:
        return self._market.has_key

    # --------------------------------------------------------------- steps
    def steps(self, day: date | None = None) -> list[Step]:
        """World's Fetch (module docstring); ``day`` is the session shown,
        whose anchors are asked for too."""
        if not self.has_key:
            raise MassiveError(NO_KEY)
        latest, start = self._market.latest_session(), self._market.plan_start()
        stored = set(self._store.sessions(SOURCE))
        new = (trading_days(max(stored) + timedelta(days=1), latest) if stored else [latest])
        wanted = {anchor(d, h) for d in {latest, day or latest} for h in HORIZONS}
        back = sorted((a for a in wanted if a >= start and a not in stored and a not in new),
                      reverse=True)
        return [self._market.splits_step(),
                *(self._market.session_step(d) for d in (*new, *back)),
                Step("the funds' distributions", SPACING_S, self._fetch_distributions)]

    def _fetch_distributions(self) -> StepResult:
        first = self._market.coverage().first
        start = self._market.plan_start()
        since = start if first is None else min(first, start)
        count = self._corporate.fetch_dividends(TICKERS, since, self._market.latest_session())
        return StepResult(f"the funds' distributions since {since}: {count:,}")

    # ---------------------------------------------------------------- view
    def view(self, day: date | None = None) -> WorldView:
        """The board on a stored session, the latest when None. Raises
        ``NotStoredError`` with no session, ``ValueError`` when ``day``
        isn't stored."""
        sessions = self._store.sessions(SOURCE)
        if not sessions:
            raise NotStoredError("no sessions stored", "press Fetch")
        day = sessions[-1] if day is None else day
        stored = set(sessions)
        if day not in stored:
            raise ValueError(f"the session of {day} isn't stored: pick a stored one")
        anchors = {h: Anchor(a, sessions_after(a, day), a in stored)
                   for h in HORIZONS for a in (anchor(day, h),)}
        year = year_sessions(day)
        held = [d for d in year if d in stored]
        absent = [d for d in year if d not in stored]
        reachable = (sum(1 for d in absent if d < self._market.plan_start()) <= MAX_MISSING)
        year_why = ""
        if len(absent) > MAX_MISSING:
            year_why = (f"{len(held)} of the year's {len(year)} sessions are stored"
                        + (": Backfill two years" if reachable else
                           ", and the others are older than Massive's two years"))
        wanted = {*held, *(a.day for a in anchors.values() if a.stored)}
        splits = self._store.splits(SOURCE)
        charted = {s.symbol.upper() for s in self._workstation.stored_series("1 day")}
        rows = tuple(self._row(fund, day, anchors, wanted, year_why,
                               splits.get(fund.ticker, ()), fund.ticker in charted)
                     for fund in FUNDS)
        return WorldView(day, rows, anchors, tuple(sessions), tuple(year), len(held), year_why,
                         reachable, len(self._market.missing_sessions()),
                         " ".join(n for n in (self._splits_note(day), self._note(rows, day)) if n))

    def _row(self, fund: Fund, day: date, anchors: Mapping[str, Anchor], wanted: set[date],
             year_why: str, splits: Sequence[Split], has_bars: bool) -> WorldRow:
        found = self._store.ticker_rows(SOURCE, fund.ticker, wanted)
        records, fetched_at = self._corporate.dividends_held(fund.ticker)
        paid = [d for d in records if d.currency.upper() == "USD"]
        today = found.get(day)
        moves = {h: self._move(today, day, a, found.get(a.day), paid, splits)
                 for h, a in anchors.items()}
        levels = footing({d: r.close for d, r in found.items()}, day, paid, splits)
        place = position(levels, day)
        if place.value is not None:
            why = ""
        elif today is None:
            why = GONE
        elif year_why:
            why = year_why
        elif place.high is not None:
            why = "Every close of the year is the same"
        else:                                    # the fund's own gaps, not the store's
            why = f"It traded in {place.stored} of the year's {place.of} sessions"
        return WorldRow(fund, today, moves, place, why, levels,
                        None if fetched_at is None else known_through(fetched_at), has_bars)

    def _move(self, today: DayRow | None, day: date, a: Anchor, then: DayRow | None,
              paid: Sequence[DividendRecord], splits: Sequence[Split]) -> Move:
        if today is None:
            return Move(None, a.day, why=GONE)
        if not a.stored:
            why = (f"Needs the session of {a.day}, older than Massive's two years"
                   if a.day < self._market.plan_start() else
                   f"Needs the session of {a.day}: press Fetch")
            return Move(None, a.day, why=why)
        if then is None:
            return Move(None, a.day, why=f"No trade on {a.day}, so there's no change from it")
        return move(today.close, day, then.close, a.day, paid, splits)

    def _splits_note(self, day: date) -> str:
        late = self._market.splits_note(day)
        return f"{late[0].upper()}{late[1:]}: press Fetch." if late else ""

    @staticmethod
    def _note(rows: Sequence[WorldRow], day: date) -> str:
        """What the changes leave out: distributions never fetched, or
        fetched before this session."""
        fix = "press Fetch for the funds' distributions."
        never = sum(1 for r in rows if r.paid_through is None)
        if never == len(rows):
            return f"Changes are price only: {fix}"
        old = [r.paid_through for r in rows if r.paid_through is not None and r.paid_through < day]
        if never:
            since = f", and since {min(old)} for {len(old)} more" if old else ""
            return f"Changes are price only for {never} of the funds{since}: {fix}"
        return f"Changes are price only since {min(old)}: {fix}" if old else ""
