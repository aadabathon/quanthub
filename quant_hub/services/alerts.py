"""Alerts: fetch the sessions they need, check them, keep your answers
(AL, D184, D187; ``docs/godel-alerts-design.md``).

``data/alerts.py`` decides when an alert is met; this service finds it the
sessions. ``AlertService`` serves the daily run, ``python -m
quant_hub.alerts`` and ``desk status``:

- **``board``** reads: every alert with how far it's checked, its events
  and its distance to the level. It needs no network.
- **``check``** fetches what's missing, then replays every alert. It's
  ``plan``, the requests to make, then each of them, then ``judge``, the
  replay. The page runs the three apart, a request a task
  (``gui/step_chain.py``), so a long catch-up never holds up another page.
- **``notify``** has the daily run show what it found met (D190).
- **``add``, ``answer`` and ``end``** are yours, from the page or the
  command.

What a check fetches
--------------------
The market summary's own steps (``services/market_summary.py``), so Movers
and World read the same sessions, and one alert costs the same requests as
fifty:

- **The splits,** when a session to check closed after they were last
  fetched. A session is never checked against an older split list, or a
  split would look like a crash.
- **The sessions the alerts need,** oldest first, with the one before for
  a day's move.
- **The rest of the last ``CATCH_UP`` sessions** back to the first stored,
  so Movers' "Fetch latest", which starts at the newest stored, never steps
  over a gap this left.
- **At most ``CATCH_UP`` sessions a run,** 12.5 s apart on the free plan.
  With only dates set, or everything stored, nothing is fetched.

Never silent
------------
An alert is **not checked** while any session before today should have been
judged and wasn't, whatever the reason: no run, no key, a failed fetch, no
trades, a ticker that now belongs to another company. The reason is kept
with the alert. Today's session doesn't count until tomorrow, as in ``desk
status``: the morning run is the one that checks it.

**A day Massive has no rows for** is either not published yet or not a
session (an unscheduled closure the calendar doesn't know). It's skipped
only once a later session has rows, and the check says so.

**Stopping part way is safe:** each session is stored as it comes, and an
alert not yet replayed stays not checked. The next check carries on.

The notification
----------------
What a daily run finds met is one Windows notification
(``services/notify.py``), with each condition and nothing else: it can show
on a locked screen, so your reason stays out. One that couldn't be shown is
tried again by each run until you answer it, and the run says why. What you
found yourself, by "Check now" or the command, needs none.

Checks run on the caller's thread: the task worker's in the app, or a
command line's. Nothing here trades, or says what to do.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from datetime import date, datetime

from quant_hub.data.alerts import (
    ANSWERS,
    BELOW,
    BY_YOU,
    CLOSES,
    DATE,
    DAY,
    ENDED,
    EXPIRED,
    KEPT,
    LEVEL_KINDS,
    MET,
    REPLACED,
    TOUCH,
    WATCHING,
    Alert,
    Condition,
    Event,
    Progress,
    already_met,
    behind,
    expired,
    first_session,
    level_on,
    parse,
    price,
    replay,
    sessions_due,
)
from quant_hub.data.market_summary import Split, TickerInfo
from quant_hub.data.trading_calendar import trading_days
from quant_hub.providers.massive import SOURCE
from quant_hub.services.market_summary import (
    NEW_YORK,
    MarketSummaryService,
    Step,
    StepResult,
    fatal,
    previous_session,
)
from quant_hub.services.notify import Notifier
from quant_hub.storage.alerts_store import AlertStore
from quant_hub.storage.corporate_store import CorporateStore
from quant_hub.storage.market_store import SPLITS, MarketStore

_logger = logging.getLogger(__name__)

#: The most sessions one run fetches, and how far back it fills gaps.
CATCH_UP = 40
#: Sessions in a row without a trade before a ticker looks gone.
GONE = 5
#: How a reason says a stock didn't trade (``AlertView.not_traded``).
NO_TRADES = "has no trades"
#: Its company's other tickers are named when they're this few: one may be the new one.
NAMED = 3
#: Failures in a row that stop the fetch, as in Movers' (D142).
GIVE_UP = 3
#: The conditions a notification names; past them it says how many more.
NAMED = 3
RECORD, WAIT = "record", "wait"
NO_KEY = ("price alerts need Massive's free key: [massive] key in settings.toml, then a restart. "
          "Dates work without it.")


class AlreadyMet(ValueError):
    """The price is beyond the level already, and you haven't said whether
    to record that or to wait for it to come back."""


@dataclass(frozen=True)
class AlertView:
    """An alert as shown. ``missed`` is the sessions it should have been
    judged in and wasn't, ``why_missed`` the reason. ``close`` is the
    ticker's newest stored close, and ``distance`` how far the price has to
    move from it to reach the level, a fraction of the close."""

    alert: Alert
    events: tuple[Event, ...] = ()
    missed: tuple[date, ...] = ()
    why_missed: str = ""
    close: float | None = None
    close_day: date | None = None
    level: float | None = None               # on the scale of ``close_day``
    distance: float | None = None
    level_today: float | None = None         # on today's scale, to set it again from

    @property
    def unanswered(self) -> tuple[Event, ...]:
        return tuple(e for e in self.events if not e.answer)

    @property
    def not_traded(self) -> bool:
        """Not checked because its stock had no trades, which a halt can do
        (D192): what the last check kept as the reason."""
        return bool(self.missed) and NO_TRADES in self.alert.problem

    @property
    def status(self) -> str:
        """What to show first: met, not checked, watching or ended."""
        if self.alert.state == ENDED:
            return ENDED
        if self.unanswered:
            return MET
        return "not checked" if self.missed else WATCHING


@dataclass(frozen=True)
class Checked:
    """What a check did: what it found met, what reached its end date, the
    views after it, what it noted, and what failed."""

    met: tuple[tuple[Alert, Event], ...] = ()
    ended: tuple[Alert, ...] = ()
    views: tuple[AlertView, ...] = ()
    notes: tuple[str, ...] = ()
    problems: tuple[str, ...] = ()

    @property
    def missed(self) -> tuple[AlertView, ...]:
        return tuple(v for v in self.views if v.missed)


@dataclass
class Fetch:
    """What a check has to fetch, and how it went. Each step notes its own
    outcome here, so ``judge`` knows which days came and why one didn't,
    whoever ran them."""

    steps: tuple[Step, ...] = ()
    answered: set[date] = field(default_factory=set)
    problems: list[str] = field(default_factory=list)

    @property
    def failure(self) -> str:
        """Why it stopped short: the first thing that failed."""
        return self.problems[0] if self.problems else ""


@dataclass(frozen=True)
class _Market:
    """What a replay reads: the stored sessions, when the splits were
    fetched, each split and ticker, and what a fetch just learned."""

    latest: date
    stored: frozenset[date] = frozenset()
    splits_at: datetime | None = None
    splits: dict[str, tuple[Split, ...]] | None = None
    tickers: dict[str, TickerInfo] | None = None
    empty: frozenset[date] = frozenset()     # asked for, and no rows came
    failure: str = ""                        # why the fetch stopped short


class AlertService:
    """See module docstring. ``now`` is the clock, with its zone: dates
    come due on its day, and sessions are New York's."""

    def __init__(self, store: AlertStore, market: MarketSummaryService, market_store: MarketStore,
                 corporate_store: CorporateStore | None = None,
                 now: Callable[[], datetime] = lambda: datetime.now().astimezone()) -> None:
        self._store = store
        self._market = market
        self._sessions = market_store
        self._corporate = corporate_store
        self._now = now

    @property
    def has_key(self) -> bool:
        """Whether Massive can be asked: price alerts need it."""
        return self._market.has_key

    # ------------------------------------------------------------- reading
    def board(self, ended: bool = False) -> list[AlertView]:
        """The alerts: met first, then not checked, then watching, each in
        the order they were set; with ``ended``, those too, last."""
        alerts, events = self._store.alerts(ended), self._store.events()
        if not alerts:
            return []
        market = self._stored()
        views = [self._view(a, events.get(a.id, ()), market) for a in alerts]
        order = (MET, "not checked", WATCHING, ENDED)
        return sorted(views, key=lambda v: (order.index(v.status), v.alert.id))

    def levels(self, ticker: str) -> tuple[Alert, ...]:
        """The alerts being watched on ``ticker`` with a price level, in the
        order they were set (the Chart page's lines, D202)."""
        return tuple(a for a in self._store.alerts() if a.state == WATCHING
                     and a.condition.kind in LEVEL_KINDS and a.condition.ticker == ticker)

    def _view(self, alert: Alert, events: tuple[Event, ...], market: _Market) -> AlertView:
        view = AlertView(alert, events)
        condition = alert.condition
        if condition.kind == DATE:
            if alert.state == WATCHING and condition.day <= self._today():
                view = replace(view, missed=(condition.day,),
                               why_missed="its day has come, and nothing has checked it since")
            return view
        splits = market.splits.get(condition.ticker, ())
        if condition.kind in LEVEL_KINDS:
            view = replace(view, level_today=level_on(condition, alert.set_day,
                                                      self._new_york().date(), splits))
        if alert.state == WATCHING:
            missed = tuple(behind(alert, previous_session(
                min(self._today(), self._new_york().date()))))
            view = replace(view, missed=missed, why_missed="" if not missed else (
                alert.problem or "nothing has checked it since"))
        if alert.state != ENDED and (last := self._last_close(condition.ticker, market)):
            day, close = last
            view = replace(view, close=close, close_day=day)
            if condition.kind in LEVEL_KINDS:
                level = level_on(condition, alert.set_day, day, splits)
                view = replace(view, level=level, distance=level / close - 1.0)
        return view

    def _last_close(self, ticker: str, market: _Market) -> tuple[date, float] | None:
        """The ticker's newest close among the last ``GONE`` stored sessions."""
        rows = self._sessions.ticker_rows(SOURCE, ticker, sorted(market.stored)[-GONE:])
        return (max(rows), rows[max(rows)].close) if rows else None

    # ------------------------------------------------------------ checking
    def check(self, say: Callable[[str], None] = lambda line: None) -> Checked:
        """Fetch what the alerts need, replay them, and keep what's found
        (module docstring). ``say`` gets a line a request, as it goes."""
        fetch = self.plan()
        self._run(fetch, say)
        return self.judge(fetch)

    def judge(self, fetch: Fetch | None = None) -> Checked:
        """Replay every alert on what's stored after ``fetch``, and keep
        what's found. It needs no network."""
        fetch = fetch if fetch is not None else Fetch()
        watching = [a for a in self._store.alerts() if a.state == WATCHING]
        if not watching:
            return Checked(views=tuple(self.board()), problems=tuple(fetch.problems))
        met, ended, notes = [], [], []
        for alert in watching:
            if alert.condition.kind == DATE and alert.condition.day <= self._today():
                event = Event(alert.condition.day, found_at=self._stamp())
                if self._store.save_check(alert, alert.progress, [event]):
                    met.append((alert, event))
        prices = [a for a in watching if a.condition.kind != DATE]
        problems = list(fetch.problems)
        if prices:
            market = self._after(fetch)
            for alert in prices:
                try:
                    found, over = self._check(alert, market, notes)
                except Exception as exc:         # one can't lose what the others found
                    _logger.exception("alert #%s: not checked", alert.id)
                    problems.append(f"alert #{alert.id} ({alert.condition.text}) wasn't checked: "
                                    f"{exc}")
                    continue
                met += [(alert, e) for e in found]
                ended += [self._store.alert(alert.id)] if over else []    # with its problem
        return Checked(tuple(met), tuple(ended), tuple(self.board()),
                       tuple(dict.fromkeys(notes)), tuple(problems))

    def _check(self, alert: Alert, market: _Market,
               notes: list[str]) -> tuple[tuple[Event, ...], bool]:
        """Replay one alert and keep what's found: its events, and whether it
        reached its end date."""
        condition, ticker = alert.condition, alert.condition.ticker
        info = market.tickers.get(ticker)
        listed = info.cik if info is not None else None
        if alert.cik is not None and listed is not None and listed != alert.cik:
            self._store.save_check(alert, alert.progress, problem=(
                f"{ticker} now belongs to another company in Massive's list ({info.name}, CIK "
                f"{listed}; it was CIK {alert.cik}): end this one, and set it again if it's the "
                "one you mean"))
            return (), False
        due = sessions_due(alert, market.latest)
        days, problem = self._ready(alert, due, market, notes)
        rows = self._sessions.ticker_rows(SOURCE, ticker, days)
        splits = market.splits.get(ticker, ())
        found = replay(condition, alert.set_day, alert.progress, [(d, rows.get(d)) for d in days],
                       splits, self._close_before(alert, days, market))
        notes += found.warnings
        after = replace(alert, progress=found.progress)
        events = tuple(replace(e, found_at=self._stamp(), note="; ".join(
            n for n in (e.note, self._ex_dividend(ticker, e.day)) if n)) for e in found.events)
        if not problem:
            problem = self._not_traded(after, market)
        state = self._store.save_check(
            alert, found.progress, events, problem, cik=alert.cik or listed,
            expired_at=self._stamp() if expired(after) else None)
        return events if state else (), state == ENDED

    def _ready(self, alert: Alert, due: list[date], market: _Market,
               notes: list[str]) -> tuple[list[date], str]:
        """The sessions of ``due`` that can be replayed now, up to the first
        that can't, and why that one can't."""
        days = []
        newest = max(market.stored, default=None)
        first = [previous_session(due[0])] if due and _needs_before(alert) else []
        for day in (*first, *due):
            if day in due and (market.splits_at is None
                               or market.splits_at < datetime.combine(day, CLOSES)):
                return days, market.failure or (f"the splits haven't been fetched since the "
                                                f"session of {day} closed")
            if day in market.stored:
                days += [day] if day in due else []
            elif day in market.empty and newest is not None and day < newest:
                notes.append(f"Massive has no rows for {day} and has later sessions: taken as no "
                             "session, and skipped")
            elif day in market.empty:
                return days, f"Massive has no rows for {day} yet"
            else:
                return days, market.failure or f"the session of {day} isn't stored"
        return days, ""

    def _close_before(self, alert: Alert, days: list[date],
                      market: _Market) -> tuple[date, float] | None:
        """The ticker's last close before ``days``, as traded then, from the
        ``CATCH_UP`` stored sessions before them. None when the session
        before isn't stored: an older close would pass weeks of drift for
        one night's gap."""
        if not days or (previous_session(days[0]) not in market.stored | market.empty):
            return None
        before = [d for d in sorted(market.stored) if d < days[0]][-CATCH_UP:]
        rows = self._sessions.ticker_rows(SOURCE, alert.condition.ticker, before)
        return (max(rows), rows[max(rows)].close) if rows else None

    def _not_traded(self, alert: Alert, market: _Market) -> str:
        """What to say of a ticker with no rows in the last sessions
        replayed, else ""."""
        looked, checked = alert.progress.looked, alert.progress.checked
        ticker = alert.condition.ticker
        if looked is None or looked == checked:
            return ""
        start = checked or previous_session(first_session(alert.condition.kind, alert.set_at))
        without = [d for d in trading_days(start, looked) if d > start and d in market.stored]
        traded = self._sessions.ticker_rows(SOURCE, ticker, without)
        without = [d for d in without if d not in traded]
        if not without:                          # a day's move, on its first day of trading
            return f"{ticker} has no close before {min(traded)} to move from" if traded else ""
        if len(without) < GONE:
            return f"{ticker} {NO_TRADES} on {', '.join(map(str, without))}"
        now = [t for t, i in sorted(market.tickers.items())
               if alert.cik is not None and i.cik == alert.cik and t != ticker]
        renamed = 0 < len(now) <= NAMED and ticker not in market.tickers   # a trust lists hundreds
        return (f"{ticker} {NO_TRADES} in the {len(without)} sessions to {looked}: it may be "
                "delisted or renamed" + (f"; its company now lists {', '.join(now)}" if renamed
                                         else ""))

    def _ex_dividend(self, ticker: str, day: date) -> str:
        """That a dividend went ex on ``day``, when it's stored: a large one
        can take a price through a level with nothing lost."""
        if self._corporate is None:
            return ""
        paid = [d for d in self._corporate.dividends(SOURCE, ticker) if d.ex_date == day]
        return "" if not paid else ("the ex-date of a " + " and a ".join(
            f"{price(d.cash)} {d.currency}" for d in paid) + " dividend")

    # ------------------------------------------------------------ fetching
    def _stored(self) -> _Market:
        store = self._sessions
        return _Market(self._market.latest_session(), frozenset(store.sessions(SOURCE)),
                       store.fetched(SOURCE, SPLITS), store.splits(SOURCE), store.tickers(SOURCE))

    def _after(self, fetch: Fetch) -> _Market:
        """The store as ``fetch`` left it."""
        found = self._stored()
        return replace(found, failure=fetch.failure,
                       empty=frozenset(fetch.answered - found.stored))

    def plan(self) -> Fetch:
        """What a check has to fetch now (module docstring), one request a
        step; nothing when only dates are on."""
        alerts = [a for a in self._store.alerts()
                  if a.state == WATCHING and a.condition.kind != DATE]
        if not alerts:
            return Fetch()
        market = self._stored()
        every: set[date] = set()
        before: set[date] = set()            # the session before the first due
        for alert in alerts:
            due = sessions_due(alert, market.latest)
            every.update(due)
            if due and _needs_before(alert):
                before.add(previous_session(due[0]))
        needed = sorted((every | before) - market.stored)
        first = min(market.stored, default=market.latest)
        gaps = [d for d in reversed(trading_days(first, market.latest)[-CATCH_UP:])
                if d not in market.stored and d not in needed]
        days = [d for d in needed + gaps if d >= self._market.plan_start()][:CATCH_UP]
        # A session stored for a gap needs its splits too: Movers and World read it.
        last = max(every | set(days), default=None)
        stale = last is not None and (market.splits_at is None or
                                      market.splits_at < datetime.combine(last, CLOSES))
        return self._asked(days, stale)

    def _asked(self, days: Iterable[date], splits: bool) -> Fetch:
        """The splits if asked, and each session, as steps."""
        asked: list[tuple[Step, date | None]] = [(self._market.session_step(d), d) for d in days]
        if splits:
            asked.insert(0, (self._market.splits_step(), None))
        if asked and not self._market.has_key:
            return Fetch(problems=[NO_KEY])
        fetch = Fetch()
        fetch.steps = tuple(_noted(step, day, fetch) for step, day in asked)
        return fetch

    def _run(self, fetch: Fetch, say: Callable[[str], None]) -> None:
        """Every step here and now, a request each. A failure is one of
        ``fetch.problems``, and the rest still run unless it's fatal."""
        in_a_row = 0
        for step in fetch.steps:
            try:
                say(step.run().note)
                in_a_row = 0
            except Exception as exc:
                _logger.warning("alerts: %s: %s", step.label, exc)
                in_a_row += 1
                if fatal(exc) or in_a_row >= GIVE_UP:
                    return

    # --------------------------------------------------------------- yours
    def add(self, condition: Condition | str, why: str, plan: str = "", until: date | None = None,
            if_met: str = "", replaces: int | None = None,
            say: Callable[[str], None] = lambda line: None,
            warn: Callable[[str], None] | None = None) -> Alert:
        """Set an alert, with your reason. A price needs the newest session,
        so it's fetched if it isn't stored: to know the ticker, and whether
        the level is met already. Then ``AlreadyMet`` asks for ``if_met``:
        ``"record"`` keeps it as met now, and ``"wait"`` waits for the price
        to come back first. ``replaces`` is the alert whose level this
        changes: it ends, and both stay. ``say`` gets a line a request, and
        ``warn`` (``say`` without one) what to know of the close it was
        compared with: not the newest, or not out yet."""
        if isinstance(condition, str):
            condition = parse(condition)
        why, plan = why.strip(), plan.strip()
        if not why:
            raise ValueError("an alert needs your reason, in your words: it's shown when it's met")
        if if_met not in ("", RECORD, WAIT):
            raise ValueError(f'"if met" is {RECORD} or {WAIT}')
        same = [a for a in self._store.alerts() if a.condition == condition and a.id != replaces]
        if same:
            raise ValueError(f"alert #{same[0].id} is the same: {condition.text}")
        old = self._replaced(replaces, condition)
        alert = Alert(condition, self._stamp(), why, plan, until,
                      replaces=old.id if old is not None else None)
        events: tuple[Event, ...] = ()
        if condition.kind == DATE:
            if until is not None:
                raise ValueError("a date has no end date")
            if condition.day <= self._today():
                raise ValueError(f"{condition.day} has come already: a date is after today")
        else:
            first = first_session(condition.kind, alert.set_at)
            if until is not None and until < first:
                raise ValueError(f"the first session it can be met in is {first}, after {until}")
            alert, events = self._start(alert, if_met, say, warn or say)
        return self._store.alert(self._store.add(alert, events))

    def _start(self, alert: Alert, if_met: str, say: Callable[[str], None],
               warn: Callable[[str], None]) -> tuple[Alert, tuple[Event, ...]]:
        """A price alert against the newest session: its ticker known, its
        company noted, and what to do when it's met already."""
        condition, ticker = alert.condition, alert.condition.ticker
        if not self._market.has_key:
            raise ValueError(NO_KEY)
        market = self._stored()
        stale = market.splits_at is None or market.splits_at < datetime.combine(
            market.latest, CLOSES)
        fetch = self._asked([] if market.latest in market.stored else [market.latest], stale)
        self._run(fetch, say)
        market, problems = self._after(fetch), fetch.problems
        if not market.stored:
            raise ValueError("no session is stored to check the ticker against: "
                             + ("; ".join(problems) or "Massive has none yet"))
        newest = max(market.stored)
        for line in problems:
            warn(f"couldn't fetch {line}. Set against the session of {newest}.")
        # Between the close and the evening update, the day before's is the newest there is.
        first = first_session(condition.kind, alert.set_at)
        last = previous_session(first)
        due = "" if last <= market.latest else (
            f"the close of {last} isn't out until 8:15 PM New York")
        row = self._sessions.ticker_rows(SOURCE, ticker, [newest]).get(newest)
        info = market.tickers.get(ticker)
        if row is None and info is None:
            raise ValueError(
                f"{ticker} isn't in Massive's session of {newest}. Alerts cover US-listed stocks "
                "and funds: not mutual funds, options, crypto, indices or foreign listings")
        alert = replace(alert, cik=info.cik if info is not None else None)
        splits = market.splits.get(ticker, ())
        met = row is not None and already_met(condition, alert.set_day, newest, row.close, splits)
        if met and not if_met:
            raise AlreadyMet(f"{ticker} closed at {price(row.close)} on {newest}, so "
                             f"\"{condition.words}\" is met already" + (f" ({due})" if due else ""))
        if due and condition.kind in LEVEL_KINDS:
            warn(f"{due}, so it was compared with the close of {newest}. The first session that "
                 f"counts is {first}.")
        if not met:
            return alert, ()
        if if_met == WAIT:
            return replace(alert, progress=Progress(waiting=True)), ()
        event = Event(newest, level_on(condition, alert.set_day, newest, splits), row.open,
                      row.high, row.low, row.close, "met already when it was set", self._stamp())
        return replace(alert, state=MET, progress=Progress(newest, newest)), (event,)

    def _replaced(self, number: int | None, condition: Condition) -> Alert | None:
        if number is None:
            return None
        old = self._watched(number)
        if old.condition.ticker != condition.ticker:
            raise ValueError(f"alert #{number} is on {old.condition.ticker}, not "
                             f"{condition.ticker}: end it, and set this one apart")
        return old

    def answer(self, number: int, answer: str, why: str = "",
               days: Iterable[date] | None = None) -> int:
        """What you did about a met alert: ``acted``, ``kept`` (with a line
        saying why) or ``dropped``. It answers every time not yet answered,
        or only those of ``days``, the ones you were shown, and returns how
        many. A price or a date ends with it; a day's move
        goes on until you end it."""
        alert, why = self._found(number), why.strip()
        if answer not in ANSWERS:
            raise ValueError(f"an answer is {', '.join(ANSWERS)}, not {answer!r}")
        if answer == KEPT and not why:
            raise ValueError("you kept it: say why in a line, for when you look back")
        answered = self._store.answer(number, answer, why, self._stamp(), days)
        if not answered:
            raise ValueError(f"alert #{number} ({alert.condition.text}) has nothing to answer")
        return answered

    def end(self, number: int) -> Alert:
        """Stop watching an alert. A met one is answered instead."""
        self._watched(number)
        self._store.end(number, BY_YOU, self._stamp())
        return self._store.alert(number)

    # ---------------------------------------------------- the notification
    def notify(self, checked: Checked, notifier: Notifier) -> list[str]:
        """Show what the daily run found met, and what an earlier one
        couldn't show (module docstring); returns what to say of it. With
        nothing to show, it says so when one couldn't be shown today."""
        if not checked.views or not notifier.wanted:
            return []
        found = {(alert.id, event.day) for alert, event in checked.met}
        owed = [(v.alert, e) for v in checked.views for e in v.unanswered
                if (v.alert.id, e.day) in found or e.notified is False]
        if not owed:
            answer = notifier.ask()
            return [] if answer.on else [f"alerts: no notification can be shown when one is "
                                         f"met: {answer.why}"]
        answer = notifier.show(*notice(list(dict.fromkeys(a.condition for a, _ in owed))))
        self._store.notified([(a.id, e.day) for a, e in owed], answer.taken)
        which = ", ".join(dict.fromkeys(f"#{a.id}" for a, _ in owed))
        return [f"alerts: Windows took a notification of {which}" if answer.taken else
                f"alerts: no notification could be shown of {which}: {answer.why}"]

    # ----------------------------------------------------------- internals
    def _found(self, number: int) -> Alert:
        alert = self._store.alert(number)
        if alert is None:
            raise ValueError(f"no alert #{number}")
        return alert

    def _watched(self, number: int) -> Alert:
        """The alert, if it's on and every time it was met is answered."""
        alert = self._found(number)
        if alert.state == ENDED:
            raise ValueError(f"alert #{number} has ended already")
        if any(not e.answer for e in self._store.events().get(number, ())):
            raise ValueError(f"alert #{number} is met: answer it first")
        return alert

    def _new_york(self) -> datetime:
        return self._now().astimezone(NEW_YORK)

    def _stamp(self) -> datetime:
        """New York's time without its zone, as the store keeps it."""
        return self._new_york().replace(tzinfo=None, microsecond=0)

    def _today(self) -> date:
        """The day where you are: dates come due on it."""
        return self._now().date()


def _needs_before(alert: Alert) -> bool:
    """Whether the session before the first due is read too: a day's move is
    from its close, and a new alert that waits may have been set before that
    close came in (``data/alerts.py``, "Waiting")."""
    return alert.condition.kind == DAY or (alert.progress.waiting
                                           and alert.progress.looked is None)


def _noted(step: Step, day: date | None, fetch: Fetch) -> Step:
    """``step``, noting its outcome in ``fetch``; ``day`` is its session."""
    def run() -> StepResult:
        try:
            result = step.run()
        except Exception as exc:
            fetch.problems.append(f"{step.label}: {exc}")
            raise
        if day is not None:
            fetch.answered.add(day)
        return result
    return replace(step, run=run)


# -------------------------------------------------------------- as a line
def notice(conditions: list[Condition]) -> tuple[str, str]:
    """A notification's title and text: the tickers and conditions met, and
    nothing of yours."""
    lines = [c.words[0].upper() + c.words[1:] for c in conditions[:NAMED]]
    more = len(conditions) - NAMED
    lines += [f"and {more} more"] if more > 0 else []
    return ("Alert met" if len(conditions) == 1 else f"{len(conditions)} alerts met",
            "\n".join(lines))


def counts(views: Iterable[AlertView]) -> tuple[int, int]:
    """How many are met and wait for your answer, and how many others aren't
    checked: what the sidebar counts."""
    statuses = [v.status for v in views]
    return statuses.count(MET), statuses.count("not checked")


def met_line(alert: Alert, event: Event) -> str:
    """An alert that's met, as the run and the command say it. It's what
    happened, never what to do."""
    head = f"alert #{alert.id} met: {alert.condition.text}"
    return head if alert.condition.kind == DATE else f"{head}: {what_happened(alert, event)}"


def what_happened(alert: Alert, event: Event, dated: bool = True) -> str:
    """What the session did, or that the day came, with the day if ``dated``."""
    condition = alert.condition
    if condition.kind == DATE:
        return "the day came" + (f", {event.day}" if dated else "")
    what = f"closed at {price(event.close)}"
    if condition.kind == TOUCH:
        what = (f"low {price(event.low)}" if condition.op == BELOW
                else f"high {price(event.high)}") + f", {what}"
    return (what + (f" on {event.day}" if dated else "")
            + (f"; {event.note}" if event.note else ""))


def how_it_ended(view: AlertView, views: Iterable[AlertView]) -> str:
    """How an alert that was never met ended. ``views`` has the one that
    took its place, if one did."""
    if view.alert.ended == REPLACED:
        by = [v.alert.id for v in views if v.alert.replaces == view.alert.id]
        return f"changed to #{by[0]}" if by else "changed"
    if view.alert.ended == EXPIRED:
        return "its last day passed" + (f"; not every session was checked: {view.alert.problem}"
                                        if view.alert.problem else "")
    return "you stopped it"


def missed_lines(views: Iterable[AlertView]) -> list[str]:
    """What isn't checked, a line for each reason: fifty alerts one failed
    fetch left behind are one line, not fifty."""
    groups: dict[tuple, list[AlertView]] = {}
    for view in views:
        if view.missed:
            groups.setdefault((view.alert.progress.checked, view.missed, view.why_missed),
                              []).append(view)
    lines = []
    for (checked, missed, why), group in groups.items():
        which = ", ".join(f"#{v.alert.id} {v.alert.condition.ticker}".rstrip() for v in group)
        since = (f"since {checked}" if checked is not None else
                 "since they were set" if len(group) > 1 else "since it was set")
        count = f": {len(missed)} session{'s' if len(missed) > 1 else ''}"
        if group[0].alert.condition.kind == DATE:
            since, count = f"since {missed[0]}", ""
        lines.append(f"alert{'s' if len(group) > 1 else ''} {which} not checked {since}{count}"
                     f"; {why}")
    return lines
