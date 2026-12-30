"""The idea record: record an idea, forecast it blind, find out what
happened, and count it (D197; ``docs/idea-record-design.md``).

``IdeaService`` fetches closes through ``MarketService``, on the basis return
math uses (dividends in), and does the sums in ``models/ideas.py``. The
command reads it (``quant_hub/ideas.py``), and the daily run calls
``resolve``. Nothing here trades, and nothing says buy or sell.

**Fixed at the start.** ``add`` reads the last year's closes up to the last
finished session, works out the yardstick, and stores it with the window.
Nothing recomputes it later.

**Blind.** While one author's forecast is in and the window hasn't started,
the numbers are hidden: ``Board.forecasts`` is empty and only the author's
name is given. A reminder, not a lock: the store is a file you own.

**What happened** (``resolve``). Once the last session has closed, both
series are fetched as they are then, in one piece each.

- *Every session has a close:* resolved.
- *One is missing:* it waits, since a provider's bar can come a day late.
- *Still missing* ``GIVE_UP_SESSIONS`` = 10 sessions later: if the stock's
  closes stop partway, both legs end at its last one, "ended early". Leaving
  it out would hide a takeover's gain and a failure's loss. A hole with
  closes after it (a halt) carries the close before it. No close on the first
  session, or none after it, can't be resolved, and says why.
- *The price source failed, or was offline:* that says nothing about the
  stock, so it waits, however long. ``list`` and the daily run say so.

**Files** (``take_file``). A forecast written before it could be recorded
gets the window and yardstick it would have had when it was written. It
joins the stock's open idea if both windows start on the same session, and
is refused if they don't. With no open idea, it starts one. It's marked
imported, since nothing can prove when a file was written.
"""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta

import pandas as pd

from quant_hub.data.desk import MARKET, resolves_on
from quant_hub.data.ideas import (
    ENDED_EARLY,
    HORIZON,
    RESOLVED,
    SOURCES,
    UNRESOLVABLE,
    Forecast,
    Idea,
    IdeaError,
    Outcome,
    Yardstick,
    check_quantiles,
    closing,
    last_finished,
    parse_author,
    parse_direction,
    parse_source,
    read_written,
    starts_on,
    window,
)
from quant_hub.data.trading_calendar import trading_days
from quant_hub.models import ideas as model
from quant_hub.models.scoring import GIVE_UP_SESSIONS
from quant_hub.services.market_service import SYNTHETIC, MarketService
from quant_hub.storage.idea_store import IdeaStore

_logger = logging.getLogger(__name__)

YEAR = timedelta(days=400)             # calendar days that hold BETA_SESSIONS + 1 sessions
STALE_SESSIONS = 3                     # finished sessions the newest close may be behind


@dataclass(frozen=True)
class Board:
    """One idea as you may see it now."""

    idea: Idea
    authors: tuple[str, ...]           # who has forecast it
    forecasts: tuple[Forecast, ...]    # empty while they're hidden
    outcome: Outcome | None
    started: bool
    ended: bool

    @property
    def hidden(self) -> bool:
        return bool(self.authors) and not self.forecasts

    @property
    def open(self) -> bool:
        """Its window hasn't ended: the stock can't have another idea."""
        return self.outcome is None and not self.ended


@dataclass(frozen=True)
class Found:
    """What ``resolve`` did."""

    resolved: tuple[tuple[Idea, Outcome], ...]
    waiting: tuple[str, ...]           # each idea still due, and why


@dataclass(frozen=True)
class AuthorRecord:
    author: str
    open: int                          # their ideas with no outcome yet
    unresolvable: int
    lean: model.Lean
    whole: model.Whole
    by_source: tuple[tuple[str, model.Lean], ...]
    verdicts: tuple[model.Verdict, ...]


@dataclass(frozen=True)
class Shared:
    """Two authors on only the ideas both forecast."""

    authors: tuple[str, str]
    leans: tuple[model.Lean, model.Lean]
    wholes: tuple[model.Whole, model.Whole]


@dataclass(frozen=True)
class Record:
    authors: tuple[AuthorRecord, ...]
    sources: tuple[tuple[str, model.Lean], ...]
    shared: tuple[Shared, ...]
    imports: bool                      # whether imported ideas and forecasts count


class IdeaService:
    def __init__(self, store: IdeaStore, market: MarketService,
                 now: Callable[[], datetime] = lambda: datetime.now().astimezone()) -> None:
        self._store = store
        self._market = market
        self._now = now                # aware, or this machine's local time

    # ---------------------------------------------------------------- record
    def add(self, symbol: str, direction: str, source: str, why: str = "",
            prices: str | None = None) -> Board:
        """Record an idea now (module docstring)."""
        now = self._now()
        idea = self._new(symbol, direction, source, why, now, now, prices)
        return self._board(self._store.add(idea), (), None)

    def forecast(self, number: int, author: str, quantiles: Sequence[float]) -> Board:
        """Record ``author``'s forecast, before the window starts."""
        now = self._now()
        idea = self._find(number)
        author, quantiles = parse_author(author), check_quantiles(quantiles)
        if closing(idea.start) <= now.astimezone():
            raise IdeaError(f"#{number} started at {idea.start:%A %B} {idea.start.day}'s close: "
                            "no more forecasts")
        self._store.forecast(Forecast(number, author, quantiles, now, now))
        return self.show(number)

    def take_file(self, text: str, prices: str | None = None) -> Board:
        """Import a forecast from a file's text (module docstring)."""
        now = self._now()
        written = read_written(text)
        sha256 = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if any(f.sha256 == sha256 for f in self._store.forecasts()):
            raise IdeaError("this file is already in the record")
        if written.written_at.astimezone() > now.astimezone():
            raise IdeaError(f"it says it was written on {written.written_at:%Y-%m-%d %H:%M}, "
                            "which hasn't come yet")
        start = starts_on(written.written_at)
        end = resolves_on(start, HORIZON)
        if closing(end) <= now.astimezone():
            raise IdeaError(f"its window ended on {end}: what happened is already known")
        match = self._open(written.symbol)
        if match is not None:
            if (match.direction, match.source) != (written.direction, written.source):
                raise IdeaError(f"{written.symbol} already has an open idea, #{match.id}, to "
                                f"{match.direction}, from {match.source}: the file says "
                                f"{written.direction}, from {written.source}")
            if closing(match.start) <= written.written_at.astimezone():
                raise IdeaError(f"it was written after #{match.id} started, on {match.start}")
            if start != match.start:
                raise IdeaError(f"its window starts on {start}, and #{match.id}'s on "
                                f"{match.start}: a forecast joins an idea only for the same window")
            self._store.forecast(Forecast(match.id, written.author, written.quantiles,
                                          written.written_at, now, sha256))
            return self.show(match.id)
        idea = self._new(written.symbol, written.direction, written.source, written.why,
                         written.written_at, now, prices, sha256)
        idea = self._store.add(idea, Forecast(0, written.author, written.quantiles,
                                              written.written_at, now, sha256))
        return self.show(idea.id)

    def _new(self, symbol: str, direction: str, source: str, why: str, at: datetime,
             entered: datetime, prices: str | None, sha256: str = "") -> Idea:
        symbol = symbol.strip().upper()
        direction, source = parse_direction(direction), parse_source(source)
        if not symbol:
            raise IdeaError("an idea needs a stock's ticker")
        if symbol == MARKET:
            raise IdeaError(f"{MARKET} is the market: an idea is about a stock against it")
        already = self._open(symbol)
        if already is not None:
            raise IdeaError(f"{symbol} already has an open idea, #{already.id}, until "
                            f"{already.end:%B} {already.end.day}")
        prices = prices or self._market.default_source()
        if prices == SYNTHETIC:
            raise IdeaError(f"{SYNTHETIC} prices are made up: name a real source")
        start = starts_on(at)
        return Idea(symbol, direction, source, why.strip(), at, entered, start,
                    resolves_on(start, HORIZON), prices, self._yardstick(symbol, prices, at),
                    sha256)

    def _yardstick(self, symbol: str, prices: str, at: datetime) -> Yardstick:
        """The no-edge forecast from the closes known at ``at``."""
        finished = last_finished(at)
        both = {}
        for name in (symbol, MARKET):
            both[name], _offline = self._closes(name, finished - YEAR, finished, prices)
        through = min(series.index.max().date() for series in both.values())
        behind = len(trading_days(through + timedelta(days=1), finished))
        if behind > STALE_SESSIONS:
            late = min(both, key=lambda name: both[name].index.max())
            raise IdeaError(f"{late}'s newest close in {prices} is {through}, {behind} sessions "
                            "behind")
        sessions = trading_days(finished - YEAR, through)[-(model.BETA_SESSIONS + 1):]
        days = pd.DatetimeIndex([pd.Timestamp(d) for d in sessions])
        for name, series in both.items():
            on_days = series.reindex(days)
            have = int(on_days.notna().sum())
            if have < len(days):
                first = on_days.index[on_days.isna()][-1].date()
                raise IdeaError(
                    f"{name} has {max(have - 1, 0)} of the {model.BETA_SESSIONS} sessions a beta "
                    f"needs in {prices}; the newest missing close is {first}")
            both[name] = on_days
        return model.yardstick(both[symbol].to_numpy(), both[MARKET].to_numpy(), through)

    def _closes(self, name: str, start: date, end: date, prices: str) -> tuple[pd.Series, str]:
        """``name``'s closes from ``start`` to ``end``, and why the source was
        offline ("" when it wasn't). An ``IdeaError`` when there are none."""
        try:
            history = self._market.get_return_history(
                name, datetime.combine(start, datetime.min.time()),
                datetime.combine(end + timedelta(days=1), datetime.min.time()), prices)
        except Exception as exc:       # any source failure, named
            raise IdeaError(f"{name}'s closes couldn't be read from {prices}: {exc}") from exc
        closes = history.frame["close"].astype(float)
        closes = closes[(closes.index >= pd.Timestamp(start)) & (closes.index <= pd.Timestamp(end))]
        if not len(closes):
            raise IdeaError(f"{prices} has no closes for {name} from {start} to {end}")
        return closes, history.offline_reason or ""

    # --------------------------------------------------------------- resolve
    def resolve(self) -> Found:
        """Find out what happened to every idea whose window has ended. It
        fetches nothing when none has."""
        now = self._now()
        known = {o.idea for o in self._store.outcomes()}
        due = [i for i in self._store.ideas()
               if i.id not in known and closing(i.end) <= now.astimezone()]
        markets: dict[str, tuple[pd.Series, str] | IdeaError] = {}
        for prices in {i.prices for i in due}:
            mine = [i for i in due if i.prices == prices]
            try:
                markets[prices] = self._closes(MARKET, min(i.start for i in mine),
                                               max(i.end for i in mine), prices)
            except IdeaError as exc:
                markets[prices] = exc
        resolved, waiting = [], []
        for idea in due:
            try:
                market = markets[idea.prices]
                if isinstance(market, IdeaError):
                    raise market
                outcome = self._outcome(idea, market[0], now)
            except IdeaError as exc:
                waiting.append(f"#{idea.id} {idea.symbol}, due {idea.end}: {exc}")
                continue
            if self._store.resolve(outcome):
                resolved.append((idea, outcome))
        if due:
            _logger.info("ideas: %d resolved, %d waiting", len(resolved), len(waiting))
        return Found(tuple(resolved), tuple(waiting))

    def _outcome(self, idea: Idea, market: pd.Series, now: datetime) -> Outcome:
        """What happened to ``idea``, or an ``IdeaError`` saying what it
        waits for (module docstring)."""
        days = pd.DatetimeIndex([pd.Timestamp(d) for d in window(idea.start, idea.end)])
        spy = market.reindex(days)
        if spy.isna().any():
            raise IdeaError(f"{MARKET} has no close on {spy.index[spy.isna()][0].date()}")
        series, offline = self._closes(idea.symbol, idea.start, idea.end, idea.prices)
        stock, note, status = series.reindex(days), "", RESOLVED
        holes = [d.date() for d in days[stock.isna()]]
        if holes:
            waited = len(trading_days(idea.end + timedelta(days=1), last_finished(now)))
            if offline or waited < GIVE_UP_SESSIONS:
                raise IdeaError(f"no close on {holes[0]}"
                                + (f"; {idea.prices} was offline: {offline}" if offline else ""))
            last = stock.last_valid_index()
            if holes[0] == idea.start or last == days[0]:
                why = f"no close on {holes[0]}"
                return Outcome(idea.id, UNRESOLVABLE, None, (), (), why, now)
            stock, spy = stock.loc[:last].ffill(), spy.loc[:last]
            carried = [str(d) for d in holes if d < last.date()]
            said = []
            if last < days[-1]:
                status = ENDED_EARLY
                said.append(f"its closes stop on {last.date()}")
            if carried:
                said.append(f"no close on {', '.join(carried)}: the one before was carried")
            note = "; ".join(said)
        closes, spys = tuple(stock.to_numpy()), tuple(spy.to_numpy())
        return Outcome(idea.id, status, model.result(closes, spys, idea.yardstick.beta), closes,
                       spys, note, now)

    # ------------------------------------------------------------------ read
    def boards(self) -> list[Board]:
        """Every idea as you may see it now, in the order they were entered."""
        forecasts = self._store.forecasts()
        outcomes = {o.idea: o for o in self._store.outcomes()}
        return [self._board(i, tuple(f for f in forecasts if f.idea == i.id), outcomes.get(i.id))
                for i in self._store.ideas()]

    def show(self, number: int) -> Board:
        self._find(number)
        return next(b for b in self.boards() if b.idea.id == number)

    def _board(self, idea: Idea, forecasts: tuple[Forecast, ...],
               outcome: Outcome | None) -> Board:
        now = self._now().astimezone()
        started = closing(idea.start) <= now
        shown = forecasts if started or len(forecasts) > 1 else ()
        return Board(idea, tuple(f.author for f in forecasts), shown, outcome, started,
                     closing(idea.end) <= now)

    def _find(self, number: int) -> Idea:
        idea = next((i for i in self._store.ideas() if i.id == number), None)
        if idea is None:
            raise IdeaError(f"no idea #{number}")
        return idea

    def _open(self, symbol: str) -> Idea | None:
        return next((b.idea for b in self.boards() if b.idea.symbol == symbol and b.open), None)

    def record(self, imports: bool = True) -> Record:
        """Every author's and source's record. Without ``imports`` it counts
        only what was recorded here at the time, and gives no verdict: that
        would be a second set of reads."""
        ideas = {i.id: i for i in self._store.ideas()}
        outcomes = self._store.outcomes()                       # as they resolved
        forecasts = [f for f in self._store.forecasts() if imports or not f.imported]
        by_author: dict[str, dict[int, Forecast]] = {}
        for f in forecasts:
            by_author.setdefault(f.author, {})[f.idea] = f
        known = [o for o in outcomes if o.known]
        given_up = {o.idea for o in outcomes if not o.known}

        def leans(mine: dict[int, Forecast], keep: Callable[[Idea], bool] = lambda _i: True):
            return [model.leaned(ideas[o.idea], o,
                                 model.lean(mine[o.idea].quantiles, ideas[o.idea].yardstick))
                    for o in known if o.idea in mine and keep(ideas[o.idea])]

        def whole(mine: dict[int, Forecast], only: set[int] | None = None) -> model.Whole:
            return model.whole_record([(ideas[o.idea], mine[o.idea], o) for o in known
                                       if o.idea in mine and (only is None or o.idea in only)])

        authors = []
        for author, mine in sorted(by_author.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            rows = leans(mine)
            done = {o.idea for o in outcomes}
            authors.append(AuthorRecord(
                author, sum(i not in done for i in mine), len(given_up & set(mine)),
                model.lean_record(rows), whole(mine),
                tuple((s, model.lean_record(part)) for s in SOURCES
                      if (part := leans(mine, lambda i, s=s: i.source == s))),
                model.verdicts(rows) if imports else ()))
        sources = []
        for s in SOURCES:
            rows = [model.leaned(ideas[o.idea], o, ideas[o.idea].sign) for o in known
                    if ideas[o.idea].source == s and (imports or not ideas[o.idea].imported)]
            if rows:
                sources.append((s, model.lean_record(rows)))
        shared = []
        names = [a.author for a in authors]
        for k, a in enumerate(names):
            for b in names[k + 1:]:
                both = set(by_author[a]) & set(by_author[b])
                pair = [model.lean_record(leans(by_author[x], lambda i, both=both: i.id in both))
                        for x in (a, b)]
                if pair[0].n:
                    shared.append(Shared((a, b), tuple(pair),
                                         tuple(whole(by_author[x], both) for x in (a, b))))
        return Record(tuple(authors), tuple(sources), tuple(shared), imports)
