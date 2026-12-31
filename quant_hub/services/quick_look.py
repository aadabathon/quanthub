"""The quick look: five blocks of facts on a stock before anyone forecasts it
(D207; ``docs/quick-look-design.md``).

``QuickLookService.load(symbol)`` asks each service in turn, and one that has
nothing costs only its own lines: every fact is a value or a ``Missing`` with
its reason. ``fetch(symbol, say)`` gets the SEC's parts and the short interest
first; ``load(symbol, ask=True)`` then asks the price source too. Without
them, only the store is read.

**Blind.** It takes a ticker and nothing about the idea. It's never given the
idea record, so it can't show a direction, a reason or a hidden forecast. The
closes come from ``services/paired_closes.py``, the record's own reader, so
the no-edge range is the one an idea recorded on the same closes would get.

**What it holds back** (news, valuation, what changed in the filings,
insiders) isn't here to be shown by mistake: nothing in ``QuickLook`` has a
field for it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from quant_hub.data.description import short_share
from quant_hub.data.desk import MARKET
from quant_hub.data.earnings import next_release
from quant_hub.data.filings import Filing
from quant_hub.data.ideas import NEW_YORK, IdeaError, Yardstick
from quant_hub.data.quick_look import (
    Dilution,
    Missing,
    OnFile,
    Runway,
    dilution,
    next_meeting,
    on_file,
    runway,
)
from quant_hub.data.short_interest import ShortInterest
from quant_hub.data.trading_calendar import trading_days
from quant_hub.data.types import PriceBasis
from quant_hub.models.ideas import BETA_SESSIONS, yardstick
from quant_hub.models.quick_look import OwnShare, own_share
from quant_hub.services.corporate_actions import CorporateActionsService
from quant_hub.services.earnings import NO_CHAIN, EarningsService
from quant_hub.services.fundamentals import CompanyFilings, FundamentalsService
from quant_hub.services.market_service import SYNTHETIC, MarketService
from quant_hub.services.not_stored import NotStoredError
from quant_hub.services.paired_closes import (
    Closes,
    NoCloses,
    Paired,
    PairedCloses,
    StaleCloses,
    TooFew,
    line_up,
)

FETCH = "add --fetch"
NEEDS_IDENTITY = "--fetch needs [sec] identity in settings.toml"
NEEDS_KEY = "--fetch needs [massive] key in settings.toml"


@dataclass(frozen=True)
class Close:
    """The newest close read."""

    price: float
    day: date
    prices: str                         # the source
    basis: PriceBasis


@dataclass(frozen=True)
class Own:
    """The own share, and the days its numbers point at."""

    share: OwnShare
    days: tuple[date, ...]              # the biggest own days, largest first
    through: date


@dataclass(frozen=True)
class Results:
    """The next results release. ``priced`` is one standard deviation of the
    reacting session's log move, from the chain of ``chain``."""

    day: date
    estimated: bool
    session: str
    priced: float | None = None
    chain: date | None = None
    note: str = ""                      # why nothing is priced


@dataclass(frozen=True)
class Short:
    report: ShortInterest
    share: float | None                 # of the shares outstanding
    note: str                           # what the share divides, or why it's missing


@dataclass(frozen=True)
class QuickLook:
    symbol: str
    name: str                           # "" when the SEC's index isn't stored
    cik: int | None
    asked_at: datetime
    today: date                         # in New York
    close: Close | Missing
    on_file: OnFile | Missing
    index_day: date | None              # when the filing index was fetched
    shares: Dilution | Missing
    cash: Runway | Missing
    no_edge: Yardstick | Missing
    own: Own | Missing
    results: Results | Missing
    meeting: tuple[date, Filing] | None
    short: Short | Missing
    problems: tuple[str, ...] = ()      # what a fetch couldn't get


class QuickLookService:
    def __init__(self, market: MarketService, fundamentals: FundamentalsService,
                 corporate: CorporateActionsService, earnings: EarningsService,
                 now: Callable[[], datetime] = lambda: datetime.now().astimezone()) -> None:
        self._market = market
        self._pairs = PairedCloses(market)
        self._fundamentals = fundamentals
        self._corporate = corporate
        self._earnings = earnings
        self._now = now

    # ---------------------------------------------------------------- fetch
    def fetch(self, symbol: str, say: Callable[[str], None] = lambda _text: None
              ) -> tuple[str, ...]:
        """The filing index, the statements and the short interest, each on
        its own: what failed. A part not set up is skipped, and its line on
        the page says what it needs."""
        symbol = check(symbol)
        steps = []
        if self._fundamentals.has_identity:
            steps += [("filing index", lambda: self._fundamentals.filings(symbol, refresh=True)),
                      ("statements", lambda: self._fundamentals.statements(symbol, refresh=True))]
        if self._corporate.has_key:
            steps.append(("short interest",
                          lambda: self._corporate.short_interest(symbol, refresh=True)))
        problems = []
        for what, run in steps:
            say(f"{symbol}: {what}")
            try:
                note = run().note               # an old copy served in its place says so here
            except Exception as exc:            # any source failure, named
                note = str(exc) or type(exc).__name__
            if note:
                problems.append(f"{what}: {note}")
        return tuple(problems)

    # ----------------------------------------------------------------- load
    def load(self, symbol: str, ask: bool = False, problems: tuple[str, ...] = ()) -> QuickLook:
        """The page. ``ask`` lets the price source be asked for closes;
        ``problems`` are ``fetch``'s, kept with the closes' own."""
        symbol = check(symbol)
        now = self._now()
        today = now.astimezone(NEW_YORK).date()
        found = list(problems)
        close, no_edge, own = self._prices(symbol, now, ask, found)
        index = self._index(symbol, ask)
        stored = isinstance(index, CompanyFilings)
        shares, cash = self._statements(symbol, index.profile.sic if stored else "", ask)
        return QuickLook(
            symbol, index.profile.name if stored else "", index.cik if stored else None,
            now, today, close,
            on_file(index.filings, today) if stored else index,
            index.fetched_at.date() if stored else None,
            shares, cash, no_edge, own, self._results(symbol, today, stored, ask),
            next_meeting(index.filings, today) if stored else None,
            self._short(symbol, ask), tuple(found))

    def _index(self, symbol: str, ask: bool) -> CompanyFilings | Missing:
        try:
            return self._fundamentals.filings(symbol)
        except ValueError as exc:
            return self._sec_missing(exc, ask)

    def _statements(self, symbol: str, sic: str, ask: bool
                    ) -> tuple[Dilution | Missing, Runway | Missing]:
        try:
            read = self._fundamentals.statements(symbol)
        except ValueError as exc:
            missing = self._sec_missing(exc, ask)
            return missing, missing
        if read.note:                           # stored before the statements were kept (D135)
            missing = Missing(f"the stored figures are too old to read: {self._sec_fix(ask)}")
            return missing, missing
        return (dilution(read.quarterly, read.yearly),
                runway(read.quarterly, read.yearly, sic))

    def _sec_fix(self, ask: bool) -> str:
        return ("the fetch didn't bring it" if ask and self._fundamentals.has_identity
                else FETCH if self._fundamentals.has_identity else NEEDS_IDENTITY)

    def _sec_missing(self, exc: ValueError, ask: bool) -> Missing:
        return Missing(f"{exc.missing}: {self._sec_fix(ask)}" if isinstance(exc, NotStoredError)
                       else str(exc))

    # --------------------------------------------------------------- prices
    def _prices(self, symbol: str, now: datetime, ask: bool, problems: list[str]
                ) -> tuple[Close | Missing, Yardstick | Missing, Own | Missing]:
        prices = self._market.default_source()
        if prices == SYNTHETIC:
            missing = Missing("no price source is set up, only made-up prices")
            return missing, missing, missing
        both: dict[str, Closes | Missing] = {
            name: self._closes(name, prices, now, ask, problems) for name in (symbol, MARKET)}
        stock, market = both[symbol], both[MARKET]
        if isinstance(stock, Missing):
            return stock, stock, stock
        close = Close(float(stock.closes.iloc[-1]), stock.closes.index[-1].date(), prices,
                      stock.basis)
        if isinstance(market, Missing):
            return close, market, market
        try:
            pair = line_up(symbol, prices, now, both)
            own = _own(pair)
            return close, yardstick(pair.stock, pair.market, pair.through), own
        except StaleCloses as exc:
            missing = Missing(f"{exc}" if ask else f"{exc}: {FETCH}")
        except TooFew as exc:
            missing = Missing(_too_few(exc, symbol, pair_end(both), ask))
        except (IdeaError, ValueError) as exc:
            missing = Missing(str(exc))
        return close, missing, missing

    def _closes(self, name: str, prices: str, now: datetime, ask: bool,
                problems: list[str]) -> Closes | Missing:
        """``name``'s closes, asked for when ``ask``, else (or if that fails)
        from the store."""
        if ask:
            try:
                found = self._pairs.recent(name, prices, now)
                if found.offline:
                    problems.append(f"{name}'s closes: {found.offline}; the stored ones are shown")
                return found
            except NoCloses as exc:
                problems.append(str(exc))
        try:
            return self._pairs.recent(name, prices, now, stored=True)
        except NoCloses as exc:
            return Missing(str(exc) if ask else f"{exc}: {FETCH}")

    # --------------------------------------------------------- dates, short
    def _results(self, symbol: str, today: date, indexed: bool, ask: bool) -> Results | Missing:
        """The date typed on the Earnings page, else the estimate."""
        coming = self._earnings.load(symbol).next
        if coming is None:
            typed = next_release((), today, self._earnings.announced(symbol))
            if typed is not None:
                return Results(typed.day, False, typed.label, note="no filing index, so the "
                               "options aren't read")
            return Missing("no results 8-K a year back to estimate the next from" if indexed
                           else f"no filing index to estimate them from: {self._sec_fix(ask)}")
        release, move = coming.release, coming.priced.move if coming.priced else None
        note = ("no option chain stored" if coming.note == NO_CHAIN else coming.note
                or (coming.priced.note if move is None and coming.priced else ""))
        return Results(release.day, release.estimated, release.label, move,
                       coming.snapshot.at.date() if move is not None and coming.snapshot else None,
                       "" if move is not None else note)

    def _short(self, symbol: str, ask: bool) -> Short | Missing:
        _dividends, reports = self._corporate.stored(symbol)
        if reports is None:
            fix = NEEDS_KEY if not self._corporate.has_key else (
                "the fetch didn't bring it" if ask else FETCH)
            return Missing(f"no short interest stored: {fix}")
        if not reports:
            return Missing("fetched, and there is none")
        newest = max(reports, key=lambda r: r.settled)
        part = short_share(newest, self._fundamentals.cover_shares(symbol))
        return Short(newest, part.value, part.note)


def check(symbol: str) -> str:
    """The ticker, or a ``ValueError`` saying why it can't have a page."""
    symbol = symbol.strip().upper()
    if not symbol or symbol.isdigit():
        raise ValueError("a stock's ticker is needed, like AAPL")
    if symbol == MARKET:
        raise ValueError(f"{MARKET} is the market: the page sets a stock against it")
    return symbol


def pair_end(both: dict[str, Closes]) -> date:
    """The last day both have."""
    return min(found.closes.index[-1].date() for found in both.values())


def _own(pair: Paired) -> Own:
    share = own_share(pair.stock, pair.market)
    return Own(share, tuple(pair.days[i + 1] for i in share.biggest), pair.through)


def _too_few(exc: TooFew, symbol: str, through: date, ask: bool) -> str:
    """How many sessions there are, and when there'll be enough."""
    if exc.hole:
        return f"{exc}" if ask else f"{exc}: {FETCH}"
    left = BETA_SESSIONS - exc.have
    enough = trading_days(through + timedelta(days=1), through + timedelta(days=2 * left + 30))
    text = (f"{exc.name} has {exc.have} of the {BETA_SESSIONS} sessions this needs (its closes "
            f"start {exc.first:%b} {exc.first.day}, {exc.first.year}), so not until about "
            f"{enough[left - 1]:%B} {enough[left - 1].day}, {enough[left - 1].year}")
    return text if ask else f"{text}, unless it's older than that: {FETCH}"
