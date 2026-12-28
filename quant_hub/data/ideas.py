"""An idea about a stock against the market, and the forecasts of it (D197).

* An **idea** (``Idea``) is a stock, a direction (it should **beat** or
  **lag** the market) and its **source**: where it came from. You don't have
  to own the stock. Its window, beta and no-edge forecast (``Yardstick``) are
  fixed when it's recorded.
* A **forecast** (``Forecast``) is an **author's** five quantiles, at
  ``LEVELS``, of the stock's return over the market across the window.
* An **outcome** (``Outcome``) is what happened, with the closes it was read
  from.

``models/ideas.py`` has the math, and ``docs/idea-record-design.md`` why.

The window
----------
It starts at the close of the next session that hasn't opened yet
(``starts_on``): an idea recorded on a Saturday, or on Monday before the
open, starts at Monday's close; one recorded during Monday's session starts
at Tuesday's. Forecasts are taken until that close. So nobody forecasts a
move that has already happened, and the first price is one you could still
trade near. It ends ``HORIZON`` sessions later, always.

Times are read in New York. A time with no zone is this machine's own.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from quant_hub.data.desk import LEVELS, read_number
from quant_hub.data.trading_calendar import closes_at, is_trading_day, trading_days

NEW_YORK = ZoneInfo("America/New_York")
OPENS = time(9, 30)
HORIZON = 63                                   # sessions: one length for the whole record

BEAT, LAG = "beat", "lag"
#: What you may write for a direction, and what it's kept as.
DIRECTIONS: Mapping[str, str] = {BEAT: BEAT, "long": BEAT, LAG: LAG, "short": LAG}
SOURCES = ("me", "llm", "person", "screen")    # you, an agent, someone else, a filter

RESOLVED, ENDED_EARLY, UNRESOLVABLE = "resolved", "ended early", "unresolvable"
#: A quantile outside this is a percent typed without its sign: -15 is −1,500%.
LOWEST, HIGHEST = -1.5, 10.0


class IdeaError(ValueError):
    """An idea, forecast or file that can't be recorded; it says why."""


# ---------------------------------------------------------------- the window
def new_york(at: datetime) -> datetime:
    """``at`` in New York; one with no zone is this machine's local time."""
    return at.astimezone(NEW_YORK)


def starts_on(at: datetime) -> date:
    """The session whose close starts a window recorded at ``at``: the next
    one that hasn't opened (module docstring)."""
    local = new_york(at)
    day = local.date()
    if not (is_trading_day(day) and local.time() < OPENS):
        day += timedelta(days=1)
        while not is_trading_day(day):
            day += timedelta(days=1)
    return day


def closing(day: date) -> datetime:
    """The moment the session ``day`` closes, early closes included."""
    return datetime.combine(day, closes_at(day), NEW_YORK)


def last_finished(at: datetime) -> date:
    """The newest session that had closed by ``at``."""
    day = new_york(at).date()
    while not (is_trading_day(day) and closing(day) <= new_york(at)):
        day -= timedelta(days=1)
    return day


def window(start: date, end: date) -> list[date]:
    """The window's sessions, ``start``'s first: ``HORIZON`` + 1 of them."""
    return trading_days(start, end)


# ---------------------------------------------------------------- the record
def check_quantiles(quantiles: Sequence[float]) -> tuple[float, ...]:
    """Five finite numbers in order, in fractions, or an ``IdeaError``."""
    q = tuple(float(x) for x in quantiles)
    if len(q) != len(LEVELS):
        raise IdeaError(f"a forecast is {len(LEVELS)} numbers, at {_levels()}, not {len(q)}")
    if not all(map(math.isfinite, q)):
        raise IdeaError("a forecast's numbers must be finite")
    if any(b < a for a, b in zip(q, q[1:])):
        raise IdeaError(f"the numbers can't fall from one level to the next ({_levels()})")
    odd = next((x for x in q if not LOWEST <= x <= HIGHEST), None)
    if odd is not None:
        raise IdeaError(f"{odd:g} reads as {odd:,.0%}: write percents with %, or as fractions")
    return q


def _levels() -> str:
    return ", ".join(f"{level:.0%}" for level in LEVELS)


def parse_quantiles(text: str) -> tuple[float, ...]:
    """``"-15%,-5%,3%,11%,25%"``, or fractions."""
    parts = [p for p in text.split(",") if p.strip()]
    try:
        numbers = [read_number(p) for p in parts]
    except ValueError as exc:
        raise IdeaError(str(exc)) from None
    return check_quantiles(numbers)


def parse_direction(text: str) -> str:
    direction = DIRECTIONS.get(text.strip().lower())
    if direction is None:
        raise IdeaError(f"a direction is {', '.join(DIRECTIONS)}, not {text.strip()!r}")
    return direction


def parse_source(text: str) -> str:
    source = text.strip().lower()
    if source not in SOURCES:
        raise IdeaError(f"an idea's source is {', '.join(SOURCES)}, not {text.strip()!r}")
    return source


def parse_author(text: str) -> str:
    author = text.strip().lower()
    if not author:
        raise IdeaError("a forecast needs its author: me, llm or a name")
    return author


@dataclass(frozen=True)
class Yardstick:
    """The no-edge forecast (``models/ideas.yardstick``)."""

    beta: float
    beta_error: float                  # its standard error
    usual: float                       # s: the stock's usual move over the window
    quantiles: tuple[float, ...]       # at LEVELS
    through: date                      # the last close it was read from


@dataclass(frozen=True)
class Idea:
    symbol: str
    direction: str                     # BEAT or LAG
    source: str                        # one of SOURCES
    why: str
    recorded_at: datetime              # when it was had: a file's own time when imported
    entered_at: datetime               # when it was typed or imported here
    start: date
    end: date
    prices: str                        # the price source, for the yardstick and the outcome
    yardstick: Yardstick
    sha256: str = ""                   # the file it was imported from
    id: int | None = None

    def __post_init__(self) -> None:
        if self.direction not in (BEAT, LAG) or self.source not in SOURCES:
            raise IdeaError(f"{self.symbol}: direction {self.direction!r}, source {self.source!r}")
        if len(window(self.start, self.end)) != HORIZON + 1:
            raise IdeaError(f"{self.symbol}: {self.start} to {self.end} isn't {HORIZON} sessions")

    @property
    def imported(self) -> bool:
        return bool(self.sha256)

    @property
    def sign(self) -> int:
        return 1 if self.direction == BEAT else -1

    def numbered(self, number: int) -> Idea:
        return replace(self, id=number)


@dataclass(frozen=True)
class Forecast:
    idea: int
    author: str
    quantiles: tuple[float, ...]
    written_at: datetime
    entered_at: datetime
    sha256: str = ""

    def __post_init__(self) -> None:
        check_quantiles(self.quantiles)

    @property
    def imported(self) -> bool:
        return bool(self.sha256)


@dataclass(frozen=True)
class Outcome:
    """What happened. ``closes`` and ``market`` run from the start's close to
    the end's, or to the last one when the stock stopped trading."""

    idea: int
    status: str                        # RESOLVED, ENDED_EARLY or UNRESOLVABLE
    result: float | None               # y, the return over the market
    closes: tuple[float, ...]
    market: tuple[float, ...]
    note: str
    resolved_at: datetime

    @property
    def known(self) -> bool:
        return self.result is not None


# ---------------------------------------------------------------- a file
@dataclass(frozen=True)
class Written:
    """A forecast read from a file (``read_written``)."""

    symbol: str
    direction: str
    source: str
    author: str
    written_at: datetime
    quantiles: tuple[float, ...]
    why: str


def read_written(text: str) -> Written:
    """A forecast written as JSON before it could be recorded: ``name``,
    ``direction``, ``source``, ``author``, ``written_at``,
    ``horizon_sessions`` and ``quantiles``, with ``why`` and ``levels`` if you
    like. Its other fields are ignored: the window and the yardstick are
    worked out here. An ``IdeaError`` names what's missing or wrong."""
    try:
        body = json.loads(text)
    except json.JSONDecodeError as exc:
        raise IdeaError(f"it isn't JSON: {exc}") from None
    if not isinstance(body, dict):
        raise IdeaError("it isn't one forecast: a JSON object with name, direction and the rest")
    needed = ("name", "direction", "source", "author", "written_at", "horizon_sessions",
              "quantiles")
    missing = [k for k in needed if body.get(k) in (None, "")]
    if missing:
        raise IdeaError(f"it has no {', '.join(missing)}")
    if body["horizon_sessions"] != HORIZON:
        raise IdeaError(f"its horizon is {body['horizon_sessions']} sessions: the record "
                        f"takes {HORIZON} only")
    if "levels" in body and body["levels"] != list(LEVELS):
        raise IdeaError(f"its levels aren't {_levels()}")
    quantiles = body["quantiles"]
    if not isinstance(quantiles, list):
        raise IdeaError("its quantiles aren't a list")
    blank = [f"{level:.0%}" for level, q in zip(LEVELS, quantiles) if q is None]
    if blank:
        raise IdeaError(f"it isn't filled in: no number at {', '.join(blank)}")
    if not all(isinstance(q, (int, float)) and not isinstance(q, bool) for q in quantiles):
        raise IdeaError("its quantiles must be numbers, as fractions: -0.15 for −15%")
    try:
        written = datetime.fromisoformat(str(body["written_at"]))
    except ValueError:
        raise IdeaError(f"written_at {body['written_at']!r} isn't a date and time") from None
    return Written(str(body["name"]).strip().upper(), parse_direction(str(body["direction"])),
                   parse_source(str(body["source"])), parse_author(str(body["author"])), written,
                   check_quantiles(quantiles), str(body.get("why", "")).strip())
