"""Every US stock's day in the store, and a session's movers (S3, MOST, D142).

``MarketSummaryService`` serves the Movers page (``data/market_summary.py``
holds the definitions):

- **Reading** (``view``) needs no network: a stored session's rows, the
  previous session's closes, the ticker list, the splits, the SEC's share
  counts and any stored SEC profiles, annotated with each row's change,
  dollar volume and market cap.
- **Fetching** is a list of ``Step`` objects. Each step is one request, run
  as its own task, and the page runs them one after another (section 6).
  A Massive step is spaced by the shared client's interval; the page
  waits out that interval on a GUI timer, so the single worker (D9) is
  free between steps.
  - ``latest_steps``: the lists when stale, then the sessions after the
    last one stored, up to the latest completed one.
  - ``backfill_steps``: the lists when stale, then every missing session
    in the plan's two years, newest first.
- **A session that comes back empty** (not published yet) isn't recorded,
  so it's fetched next time.
- **Without a Massive key,** reading works and fetching says how to add
  one. **Without an SEC identity,** the frames are skipped, and the market
  caps are missing until they're fetched.

Steps run on the task-worker thread (database and network).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from quant_hub.data.market_summary import (
    FRAME_QUARTERS,
    SHARES_FRAME,
    Mover,
    Session,
    annotate,
    latest_counts,
    recent_periods,
    share_counts,
    sic_division,
)
from quant_hub.data.trading_calendar import is_trading_day, last_session, trading_days
from quant_hub.providers.massive import (
    MIN_INTERVAL_S,
    SOURCE,
    MassiveClient,
    MassiveError,
    MassiveUnreachable,
)
from quant_hub.providers.sec_edgar import SecClient, SecError
from quant_hub.storage.fundamentals_store import FundamentalsStore
from quant_hub.storage.market_store import (
    SEC,
    SPLITS,
    TICKERS,
    Coverage,
    MarketStore,
)

_logger = logging.getLogger(__name__)

NEW_YORK = ZoneInfo("America/New_York")
#: A session counts as completed from this time, New York: when Massive's
#: free plan serves the day. Asked for sooner, the plan refuses it (HTTP
#: 403), which stops the chain (data/market_summary.py, "As built").
SETTLED = time(20, 15)
#: The plan's history, with two days' margin from its edge (section 6).
PLAN_DAYS = 728
LIST_STALE = timedelta(days=7)
#: The wait between two Massive requests: the shared client's spacing.
SPACING_S = MIN_INTERVAL_S
SPLITS_BACK = timedelta(days=30)
NO_KEY = ('fetching needs [massive] key = "…" in settings.toml (a free key from massive.com), '
          "then a restart")
NO_IDENTITY = ('the SEC\'s share counts need [sec] identity = "Your Name you@example.com" in '
               "settings.toml, then a restart; market caps are missing without them")


@dataclass(frozen=True)
class StepResult:
    """What a step did, and any steps it found next (the ticker list's
    next page)."""

    note: str
    more: tuple[Step, ...] = ()


@dataclass(frozen=True)
class Step:
    """One request (section 6). ``spacing_s`` is the wait between it and the
    next step with the same spacing: the Massive client's interval for a
    Massive request, 0 for one whose client keeps its own pace (the SEC's)."""

    label: str
    spacing_s: float
    run: Callable[[], StepResult] = field(repr=False)


@dataclass(frozen=True)
class MarketView:
    """A stored session, annotated, with what the page says about it."""

    day: date
    previous_day: date | None
    movers: tuple[Mover, ...] = field(repr=False)
    sectors: dict[int, tuple[str, str]] = field(repr=False)   # cik: (division, SIC title)
    coverage: Coverage
    sessions: tuple[date, ...]                     # stored, oldest first
    missing: int                                   # in the plan's two years
    tickers_fetched: datetime | None
    frames_fetched: datetime | None
    note: str = ""


class MarketSummaryService:
    def __init__(self, store: MarketStore, client: MassiveClient | None, sec_identity: str = "",
                 fundamentals_store: FundamentalsStore | None = None,
                 sec_factory: Callable[[str], SecClient] = SecClient,
                 now: Callable[[], datetime] = lambda: datetime.now(NEW_YORK),
                 plan_days: int = PLAN_DAYS) -> None:
        self._store = store
        self._client = client
        self._identity = sec_identity.strip()
        self._fundamentals = fundamentals_store
        self._sec_factory = sec_factory
        self._sec: SecClient | None = None
        self._now = now
        self._plan_days = plan_days

    @property
    def has_key(self) -> bool:
        return self._client is not None

    @property
    def has_identity(self) -> bool:
        return bool(self._identity)

    # ------------------------------------------------------------ sessions
    def latest_session(self) -> date:
        """The latest completed NYSE session (section 6)."""
        now = self._now()
        if now.tzinfo is not None:
            now = now.astimezone(NEW_YORK)
        day = now.date()
        if is_trading_day(day) and now.time() >= SETTLED:
            return day
        return previous_session(day)

    def plan_start(self) -> date:
        """The first day the backfill asks for: the plan's history back from
        today in New York, as the plan counts it, with a margin."""
        return self._stamp().date() - timedelta(days=self._plan_days)

    def missing_sessions(self) -> list[date]:
        """Every session in the plan's two years not stored, newest first."""
        stored = set(self._store.sessions(SOURCE))
        days = trading_days(self.plan_start(), self.latest_session())
        return [d for d in reversed(days) if d not in stored]

    def coverage(self) -> Coverage:
        return self._store.coverage(SOURCE)

    # --------------------------------------------------------------- steps
    def latest_steps(self) -> list[Step]:
        """The stale lists, then the sessions after the last stored up to
        the latest completed one; with none stored, the latest two."""
        self._require_key()
        last = self.coverage().last
        latest = self.latest_session()
        if last is None:
            days = [previous_session(latest), latest]
        else:
            days = trading_days(last + timedelta(days=1), latest)
        return [*self.list_steps(), *(self.session_step(d) for d in days)]

    def backfill_steps(self) -> list[Step]:
        """The stale lists, then every missing session, newest first."""
        self._require_key()
        return [*self.list_steps(), *(self.session_step(d) for d in self.missing_sessions())]

    def list_steps(self) -> list[Step]:
        """The ticker list after a week, the splits each time, the SEC's
        share-count frames after a week (section 6)."""
        steps = []
        stamp = self._stamp()
        fetched = self._store.fetched(SOURCE, TICKERS)
        if fetched is None or stamp - fetched > LIST_STALE:
            steps.append(self._tickers_step(None, stamp, 1))
        steps.append(self.splits_step())
        if self.has_identity:
            taxonomy, concept, unit = SHARES_FRAME
            for period in recent_periods(self.latest_session(), FRAME_QUARTERS):
                held = self._store.fetched(SEC, "frame", f"{taxonomy}/{concept}/{unit}/{period}")
                if held is None or stamp - held > LIST_STALE:
                    steps.append(Step(f"the SEC's share counts, {period}", 0.0,
                                      lambda p=period: self._fetch_frame(p)))
        return steps

    def splits_step(self) -> Step:
        return Step("the splits", SPACING_S, self._fetch_splits)

    def session_step(self, day: date) -> Step:
        return Step(f"the session of {day}", SPACING_S, lambda: self.fetch_session(day))

    def fetch_session(self, day: date) -> StepResult:
        """One session from Massive, stored whole; an empty one isn't
        recorded."""
        rows = self._require_key().market_summary(day)
        if not rows:
            return StepResult(f"{day}: no rows yet (not published, or no session)")
        kept = self._store.save_session(SOURCE, day, rows, self._stamp())
        return StepResult(f"{day}: {kept:,} stocks")

    def _tickers_step(self, url: str | None, started: datetime, page: int) -> Step:
        def run() -> StepResult:
            rows, following = self._require_key().tickers_page(url)
            self._store.save_tickers(SOURCE, rows, started)
            if following:
                return StepResult(f"the ticker list, page {page}: {len(rows):,}",
                                  (self._tickers_step(following, started, page + 1),))
            kept = self._store.finish_tickers(SOURCE, started, self._stamp())
            return StepResult(f"the ticker list: {kept:,} tickers")
        return Step(f"the ticker list, page {page}", SPACING_S, run)

    def _fetch_splits(self) -> StepResult:
        last = self.coverage().last
        since = (last - SPLITS_BACK) if last is not None and self._store.fetched(
            SOURCE, SPLITS) is not None else self.plan_start()
        kept = self._store.save_splits(SOURCE, self._require_key().splits(since), self._stamp())
        return StepResult(f"the splits since {since}: {kept:,}")

    def _fetch_frame(self, period: str) -> StepResult:
        taxonomy, concept, unit = SHARES_FRAME
        doc = self._sec_client().frame(taxonomy, concept, unit, period)
        kept = self._store.save_frame(taxonomy, concept, unit, period,
                                      share_counts(doc, period), self._stamp())
        return StepResult(f"the SEC's share counts, {period}: {kept:,} filers")

    # ---------------------------------------------------------------- view
    def view(self, day: date | None = None) -> MarketView:
        """A stored session annotated (module docstring); the latest when
        ``day`` is None. Raises ``ValueError`` when it isn't stored."""
        stored = self._store.sessions(SOURCE)
        if not stored:
            raise ValueError("no sessions stored: press Fetch latest")
        day = stored[-1] if day is None else day
        if day not in stored:
            raise ValueError(f"the session of {day} isn't stored: Fetch latest, or backfill")
        before = previous_session(day)
        notes = []
        if before in stored:
            previous_day, closes = before, self._store.closes(SOURCE, before)
        else:
            previous_day, closes = None, {}
            notes.append(f"the session before, {before}, isn't stored, so there are no "
                         "changes")
        tickers = self._store.tickers(SOURCE)
        if not tickers:
            notes.append("no ticker list stored: names, types and market caps need Fetch "
                         "latest")
        rows = self._store.session_rows(SOURCE, day)
        session = Session(day, previous_day, tuple(rows), closes, tickers,
                          latest_counts(self._store.frame_rows(*SHARES_FRAME)),
                          self._store.splits(SOURCE))
        movers = tuple(annotate(session))
        sectors = {}
        if self._fundamentals is not None:
            sectors = {cik: (sic_division(sic), title)
                       for cik, (sic, title) in self._fundamentals.industries().items()}
        frames = [self._store.fetched(SEC, "frame", "/".join((*SHARES_FRAME, p)))
                  for p in recent_periods(day, FRAME_QUARTERS)]
        frames_fetched = max((f for f in frames if f is not None), default=None)
        if frames_fetched is None:
            notes.append(NO_IDENTITY if not self.has_identity else
                         "no SEC share counts stored, so no market caps: press Fetch latest")
        return MarketView(day, previous_day, movers, sectors, self.coverage(), tuple(stored),
                          len(self.missing_sessions()), self._store.fetched(SOURCE, TICKERS),
                          frames_fetched, "; ".join(notes))

    # ------------------------------------------------------------ internals
    def _require_key(self) -> MassiveClient:
        if self._client is None:
            raise MassiveError(NO_KEY)
        return self._client

    def _sec_client(self) -> SecClient:
        if not self._identity:
            raise SecError(NO_IDENTITY)
        if self._sec is None:
            self._sec = self._sec_factory(self._identity)
        return self._sec

    def _stamp(self) -> datetime:
        now = self._now()
        return now.astimezone(NEW_YORK).replace(tzinfo=None) if now.tzinfo is not None else now


def fatal(exc: Exception) -> bool:
    """Whether a failed step should stop the chain: Massive unreachable, or
    refused for the key or the plan (HTTP 401, 403)."""
    if isinstance(exc, MassiveUnreachable):
        return True
    return isinstance(exc, MassiveError) and getattr(exc, "status", None) in (401, 403)


def previous_session(day: date) -> date:
    """The NYSE session before ``day``."""
    return last_session(day - timedelta(days=1))
