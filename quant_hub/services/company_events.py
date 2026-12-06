"""Company events (EVT, D148): the timeline from the store, and its fetch.

``data/company_events.py`` has the design (Reviews A–I) and the rules.
This service gathers each company's records and runs those rules:

- **``load(identifiers)``** reads the store only (Review A): the filing
  index (S1, through ``FundamentalsService.filings``), the stored insider
  filings (S4), the dividends and short interest (S2), the splits (S3).
  What a company lacks is named in its ``CompanyStatus.gaps``, with the
  fetch that fills it. With ``watchlist``, the companies are the Markets
  page's symbols (Review F).
- **``plan(identifiers)``** is "Fetch" (Review G), as steps for the page's
  ``StepChain``. Per company:
  - **the SEC** (with ``[sec] identity``): the index and the missing
    insider filings, through ``InsiderService.plan``, whose first step
    refreshes the index and returns the filings as more steps;
  - **Massive** (with ``[massive] key``): dividends, then short interest,
    spaced as Massive's free plan asks.

  A part without its setting is skipped with a note; a company the SEC
  doesn't know is noted and the chain goes on. With the news service
  (S5, D149), each company's news follows, newest since the last fetch.
- **News** (S5, D149): ``load`` adds each company's stored articles about
  it; the page's News category shows them, unticked until chosen.

Every call runs on the TaskRunner (the database; the network on a fetch).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from quant_hub.data.company_events import (
    CompanyRecords,
    Event,
    next_up,
    timeline,
    unstored_insider_filings,
    window,
)
from quant_hub.data.filings import Filing
from quant_hub.data.insiders import OwnershipFiling
from quant_hub.data.news import Article, day_start
from quant_hub.providers.massive import SOURCE as MASSIVE
from quant_hub.providers.massive import MassiveError
from quant_hub.providers.sec_edgar import SecError
from quant_hub.services.corporate_actions import CorporateActionsService
from quant_hub.services.fundamentals import FundamentalsService
from quant_hub.services.insiders import InsiderService
from quant_hub.services.market_summary import SPACING_S, Step, StepResult
from quant_hub.services.news import NewsService
from quant_hub.storage.market_store import MarketStore

BACK_DAYS = (7, 30, 90, 365)        # Review F's choices
AHEAD_DAYS = (30, 90)
DEFAULT_BACK, DEFAULT_AHEAD = 90, 30
NEEDS_IDENTITY = " (needs [sec] identity)"     # the page's note says how to add it
NEEDS_KEY = " (needs [massive] key)"
NO_SETTINGS = ('fetching needs [sec] identity for the SEC\'s parts and [massive] key for '
               "Massive's: add either to settings.toml and restart")
_SEPARATORS = re.compile(r"[\s,;]+")


@dataclass(frozen=True)
class CompanyStatus:
    """One company on the timeline, and what the store lacks for it."""

    identifier: str             # as entered
    company: str                # the label on its rows: its ticker, or its name
    name: str
    cik: int | None
    gaps: tuple[str, ...] = ()  # what isn't stored, and the fetch that fills it


@dataclass(frozen=True)
class Timeline:
    """What the page and ``python -m quant_hub.timeline`` show."""

    today: date
    start: date
    end: date
    events: tuple[Event, ...]
    next_up: tuple[Event, ...]
    companies: tuple[CompanyStatus, ...]
    watchlist: bool = False
    notes: tuple[str, ...] = ()     # about every company: the splits not fetched


def identifiers(text: str) -> list[str]:
    """"MSFT, aapl  JPM" as ["MSFT", "AAPL", "JPM"], each once."""
    return list(dict.fromkeys(t.upper() for t in _SEPARATORS.split(text.strip()) if t))


class CompanyEventsService:
    def __init__(self, fundamentals: FundamentalsService, corporate: CorporateActionsService,
                 insiders: InsiderService, market_store: MarketStore,
                 watchlist: Callable[[], Sequence[str] | None] = lambda: (),
                 today: Callable[[], date] = date.today,
                 news: NewsService | None = None) -> None:
        self._news = news
        self._fundamentals = fundamentals
        self._corporate = corporate
        self._insiders = insiders
        self._market_store = market_store
        self._watchlist = watchlist
        self._today = today

    @property
    def has_identity(self) -> bool:
        return self._fundamentals.has_identity

    @property
    def has_key(self) -> bool:
        return self._corporate.has_key

    def watchlist(self) -> list[str]:
        """The Markets page's symbols, each once."""
        return identifiers(" ".join(self._watchlist() or ()))

    def _companies(self, names: Sequence[str], use_watchlist: bool) -> list[str]:
        found = self.watchlist() if use_watchlist else identifiers(" ".join(names))
        if not found:
            raise ValueError("the Markets watchlist is empty: add symbols on Markets"
                             if use_watchlist else "enter a ticker or CIK")
        return found

    # ---------------------------------------------------------------- read
    def load(self, names: Sequence[str], back: int = DEFAULT_BACK,
             ahead: int = DEFAULT_AHEAD, every_insider: bool = False,
             use_watchlist: bool = False, news: bool = True) -> Timeline:
        """The timeline from the store (module docstring). Raises
        ``ValueError`` with no company, or a window below zero."""
        companies = self._companies(names, use_watchlist)
        today = self._today()
        start, end = window(today, back, ahead)
        splits = self._market_store.splits(MASSIVE)
        records, statuses = [], []
        for identifier in companies:
            record, status = self._records(identifier, splits, start, end)
            records.append(record)
            statuses.append(status)
        events = timeline(records, today, back, ahead, every_insider, news)
        notes = () if splits else (
            "no splits stored: Fetch latest on the Movers page stores every US stock's "
            "splits (Massive)",)
        return Timeline(today, start, end, tuple(events), tuple(next_up(events)),
                        tuple(statuses), use_watchlist, notes)

    def _records(self, identifier: str, splits: dict, start: date, end: date
                 ) -> tuple[CompanyRecords, CompanyStatus]:
        gaps: list[str] = []
        cik: int | None = None
        name = label = identifier
        ticker: str | None = None if identifier.isdigit() else identifier
        filings: tuple[Filing, ...] = ()
        insiders: tuple[OwnershipFiling, ...] = ()
        try:
            index = self._fundamentals.filings(identifier, refresh=False)
            cik, filings, name = index.cik, index.filings, index.profile.name
            ticker = (index.ticker or ticker or "").upper() or None
            insiders = self._insiders.stored(cik)
            missing = unstored_insider_filings(filings, {f.accession for f in insiders},
                                               start, end)
            if missing:
                gaps.append(f"{missing:,} insider filing{'s' if missing > 1 else ''} in the "
                            "window not stored: Fetch")
        except ValueError:
            gaps.append("no SEC filing index stored: Fetch"
                        + ("" if self.has_identity else NEEDS_IDENTITY))
            try:                        # known from the SEC's quarterly files (S4b)?
                known = self._insiders.load(identifier)
                cik, name, insiders = known.cik, known.name, known.stored
                ticker = ticker or known.ticker
            except ValueError:
                pass
        label = ticker or name
        dividends = short = None
        if ticker:
            dividends, short = self._corporate.stored(ticker)
            for kind, held in (("dividends", dividends), ("short interest", short)):
                if held is None:
                    gaps.append(f"no {kind} stored: Fetch" + ("" if self.has_key else NEEDS_KEY))
        else:
            gaps.append("no ticker: dividends and short interest are kept by ticker")
        articles: tuple[Article, ...] = ()
        if self._news is not None and ticker:
            articles = tuple(self._news.stored(ticker, day_start(start),
                                               day_start(end + timedelta(days=1))))
            if self._news.coverage(ticker) is None:
                gaps.append("no news stored: Fetch" + ("" if self.has_key else NEEDS_KEY))
        return (CompanyRecords(label, cik, filings, insiders, dividends or (),
                               splits.get(ticker, ()) if ticker else (), short or (), articles),
                CompanyStatus(identifier, label, name, cik, tuple(gaps)))

    # --------------------------------------------------------------- fetch
    def plan(self, names: Sequence[str], use_watchlist: bool = False) -> list[Step]:
        """"Fetch" as steps (module docstring). Raises ``ValueError`` with no
        company, or with neither setting."""
        companies = self._companies(names, use_watchlist)
        sec, massive = self.has_identity, self.has_key
        if not sec and not massive:
            raise ValueError(NO_SETTINGS)
        steps: list[Step] = []
        if not sec:
            steps.append(Step("the SEC's parts", 0.0, lambda: StepResult(
                "skipped the filing index and insiders: no [sec] identity in settings.toml")))
        if not massive:
            steps.append(Step("Massive's parts", 0.0, lambda: StepResult(
                "skipped dividends and short interest: no [massive] key in settings.toml")))
        for identifier in companies:
            if sec:
                steps.append(Step(f"{identifier}: filing index and insiders", 0.0,
                                  lambda i=identifier: self._sec_step(i)))
            if massive:
                for kind in ("dividends", "short interest"):
                    steps.append(Step(f"{identifier}: {kind}", SPACING_S,
                                      lambda i=identifier, k=kind: self._massive_step(i, k)))
                if self._news is not None and not identifier.isdigit():
                    try:
                        steps += self._news.plan([identifier])
                    except ValueError:          # not a ticker Massive could know
                        pass
        return steps

    def _sec_step(self, identifier: str) -> StepResult:
        """The index, then the missing insider filings as more steps (S4's
        plan). A company the SEC doesn't know is noted, not fatal."""
        try:
            return self._insiders.plan(identifier)[0].run()
        except ValueError as exc:
            return StepResult(f"{identifier}: {exc}")

    def _massive_step(self, identifier: str, kind: str) -> StepResult:
        ticker = identifier
        if identifier.isdigit():
            try:
                ticker = self._fundamentals.filings(identifier, refresh=False).ticker or ""
            except ValueError:
                ticker = ""
            if not ticker:
                return StepResult(f"CIK {identifier}: no ticker stored for its {kind}")
        read = self._corporate.dividends if kind == "dividends" else \
            self._corporate.short_interest
        try:
            data = read(ticker, refresh=True)
        except ValueError as exc:
            return StepResult(f"{ticker}: {exc}")
        count = len(data.dividends) if kind == "dividends" else len(data.short_interest)
        note = f" ({data.note})" if data.note else ""
        return StepResult(f"{ticker}: {count:,} {kind} record{'s' if count != 1 else ''} "
                          f"stored{note}")


def fatal(exc: Exception) -> bool:
    """A chain stops on an SEC error (the network, the identity) or a
    Massive key refused; anything else is noted and the chain goes on
    (``StepChain`` stops after three failures in a row)."""
    if isinstance(exc, SecError):
        return True
    return isinstance(exc, MassiveError) and exc.status in (401, 403)
