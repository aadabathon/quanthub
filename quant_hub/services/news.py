"""News (S5 + N, D149): Massive's news from the store, and its fetch.

``data/news.py`` has the design (Reviews A–G). This service:

- **``load(names)``** reads the store only: the articles about (or
  mentioning) the companies in a window, through the page's filters, with
  every publisher in the window for the publisher list, and what each
  ticker's fetches cover ("no news stored: Fetch").
- **``plan(names)``** is "Fetch" (Review C), as steps for the page's
  ``StepChain``: per ticker, each page of 1,000 a step, spaced as Massive's
  free plan asks. A first fetch reaches 90 days back, "Fetch 2 years" the
  plan's two; a later one asks from the newest stored less a day (articles
  are indexed late), and every article is kept by id. A ticker's coverage
  is recorded when its last page lands, so a stopped fetch asks again.
- **``refresh(tickers)``** is the daily run's (Review D): the same newest
  part, page after page without steps, returning the run's notes.
- **``stored(ticker)``** gives EVT the articles about a company (Review F).

Names are tickers: a CIK or an option can't be one, and is skipped with a
note. Every call runs on the TaskRunner, or in the daily run.
"""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from quant_hub.data.news import (
    Article,
    day_start,
    select,
    symbols,
    words_of,
)
from quant_hub.providers.massive import MassiveClient, MassiveError, MassiveUnreachable
from quant_hub.services.market_summary import SPACING_S, Step, StepResult
from quant_hub.storage.bar_store import StorageError
from quant_hub.storage.news_store import Coverage, NewsStore

_logger = logging.getLogger(__name__)

FIRST_DAYS = 90              # Review C: a first fetch's reach
REACH_DAYS = 730             # the free plan's two years
OVERLAP = timedelta(days=1)  # articles indexed after later ones
MAX_PAGES = 50               # a fetch's pages for one ticker, at most
RUN_PAGES = 5                # the daily run's, per ticker
WINDOW_DAYS = (7, 30, 90, REACH_DAYS)
DEFAULT_DAYS = 7
ENTERED, WATCHLIST, HELD = "entered", "watchlist", "held"
NO_KEY = ('fetching news needs [massive] key = "…" in settings.toml (a free key from '
          "massive.com); restart after adding it")


@dataclass(frozen=True)
class NewsView:
    """What the page and ``python -m quant_hub.news`` show."""

    tickers: tuple[str, ...]
    scope: str
    since: datetime                       # UTC, included
    until: datetime                       # UTC, excluded
    about_only: bool
    articles: tuple[Article, ...]         # after every filter, newest first
    publishers: tuple[str, ...]           # in the window before the publisher filter, most first
    coverage: tuple[tuple[str, Coverage | None], ...]
    gaps: tuple[str, ...] = ()            # what isn't stored, and the fetch that fills it
    skipped: tuple[str, ...] = ()         # names that can't be tickers


def held_symbols(snapshot: Callable[[], object]) -> list[str]:
    """The newest desk snapshot's holdings, or none when there's no
    snapshot (``--held``, the daily run)."""
    try:
        book = snapshot().book
    except Exception:                     # no snapshot yet: nothing held to ask about
        return []
    return [h.symbol for h in book.holdings]


class NewsService:
    def __init__(self, store: NewsStore, client: MassiveClient | None,
                 watchlist: Callable[[], Sequence[str] | None] = lambda: (),
                 held: Callable[[], Sequence[str]] = lambda: (),
                 now: Callable[[], datetime] = datetime.now) -> None:
        self._store = store
        self._client = client
        self._watchlist = watchlist
        self._held = held
        self._now = now

    @property
    def has_key(self) -> bool:
        return self._client is not None

    def _utc_now(self) -> datetime:
        now = self._now()
        return now.astimezone(UTC) if now.tzinfo else now.astimezone().astimezone(UTC)

    def names(self, entered: Sequence[str], scope: str = ENTERED) -> tuple[list[str], list[str]]:
        """The tickers to read or fetch, and the names skipped (not tickers)."""
        source = {WATCHLIST: lambda: self._watchlist() or (), HELD: self._held}.get(
            scope, lambda: entered)
        raw = [n.strip().upper() for text in source() for n in str(text).replace(",", " ").split()]
        tickers = symbols(raw)
        skipped = [n for n in dict.fromkeys(raw) if n and n not in tickers]
        if not tickers:
            raise ValueError({WATCHLIST: "the Markets watchlist has no tickers: add symbols on "
                                         "Markets",
                              HELD: "the desk's newest snapshot holds no tickers"}.get(
                scope, "enter a ticker"))
        return tickers, skipped

    # ---------------------------------------------------------------- read
    def load(self, names: Sequence[str] = (), days: int = DEFAULT_DAYS, about_only: bool = True,
             publishers: Sequence[str] | None = None, words: str = "",
             until: date | None = None, scope: str = ENTERED,
             excluded: Sequence[str] = ()) -> NewsView:
        """The articles from the store (module docstring). ``until`` is the
        last day shown (New York's days are near enough: a UTC day), today
        when None. ``publishers`` keeps only those; ``excluded`` leaves
        those out (the page's checked list). Raises ``ValueError`` with no
        ticker or a window below one day."""
        if days < 1:
            raise ValueError("the window must be a day or more")
        tickers, skipped = self.names(names, scope)
        end = day_start(until) + timedelta(days=1) if until else \
            self._utc_now() + timedelta(minutes=1)
        since = end - timedelta(days=days)
        stored = self._store.articles(tickers, since, end, about_only)
        counts = Counter(a.publisher for a in stored)
        if excluded:
            publishers = [p for p in (publishers if publishers is not None else counts)
                          if p not in set(excluded)]
        shown = select(stored, tickers, about_only, publishers, words_of(words), since, end)
        coverage = tuple((t, self._store.coverage(t)) for t in tickers)
        gaps = []
        for ticker, held in coverage:
            if held is None:
                gaps.append(f"{ticker}: no news stored: Fetch"
                            + ("" if self.has_key else " (needs [massive] key)"))
            elif held.covers_from > since.date():
                gaps.append(f"{ticker}: stored from {held.covers_from}: Fetch 2 years reaches "
                            "further")
        return NewsView(tuple(tickers), scope, since, end, about_only, tuple(shown),
                        tuple(p for p, _n in counts.most_common()), coverage, tuple(gaps),
                        tuple(skipped))

    def stored(self, ticker: str, since: datetime, until: datetime) -> list[Article]:
        """The stored articles about ``ticker`` from ``since`` to ``until``
        (EVT, Review F)."""
        return self._store.articles([ticker], since, until, about_only=True)

    def coverage(self, ticker: str) -> Coverage | None:
        return self._store.coverage(ticker)

    # --------------------------------------------------------------- fetch
    def _parts(self, ticker: str, two_years: bool) -> list[tuple[datetime, datetime | None]]:
        """What to ask for (Review C): (from, to) pairs, newest part first."""
        now = self._utc_now()
        reach = day_start((now - timedelta(days=REACH_DAYS)).date())
        held = self._store.coverage(ticker)
        if held is None:
            return [(reach if two_years else
                     day_start((now - timedelta(days=FIRST_DAYS)).date()), None)]
        recent = held.newest - OVERLAP if held.newest else day_start(held.covers_from)
        parts: list[tuple[datetime, datetime | None]] = [(recent, None)]
        if two_years and held.covers_from > reach.date():
            parts.append((reach, day_start(held.covers_from)))
        return parts

    def plan(self, names: Sequence[str] = (), two_years: bool = False,
             scope: str = ENTERED) -> list[Step]:
        """"Fetch" as steps (module docstring). Raises ``ValueError``
        without a key or a ticker."""
        if self._client is None:
            raise ValueError(NO_KEY)
        tickers, _skipped = self.names(names, scope)
        return [Step(f"{t}'s news" + (", two years" if two_years else ""), SPACING_S,
                     lambda t=t: self._first(t, two_years)) for t in tickers]

    def _first(self, ticker: str, two_years: bool) -> StepResult:
        """The ticker's parts: the first page of the first part now, the
        rest as more steps."""
        parts = self._parts(ticker, two_years)
        (since, until), rest = parts[0], parts[1:]
        result = self._page(ticker, since, until, None, None, 0, 1)
        later = tuple(Step(f"{ticker}'s older news", SPACING_S,
                           lambda s=s, u=u: self._page(ticker, s, u, None, None, 0, 1))
                      for s, u in rest)
        return StepResult(result.note, (*result.more, *later))

    def _page(self, ticker: str, since: datetime, until: datetime | None, url: str | None,
              newest: datetime | None, new: int, page: int) -> StepResult:
        articles, next_url = self._client.news(ticker, since, until, url)
        new += self._store.save(articles, self._now())
        newest = max([d for d in (newest, *(a.published for a in articles)) if d is not None],
                     default=None)
        if next_url and page < MAX_PAGES:
            return StepResult(
                f"{ticker}: page {page}, {len(articles):,} articles",
                (Step(f"{ticker}'s news, page {page + 1}", SPACING_S,
                      lambda: self._page(ticker, since, until, next_url, newest, new,
                                         page + 1)),))
        self._store.record_fetch(ticker, since.date(), newest, self._now())
        cut = f" (stopped at {MAX_PAGES} pages)" if next_url else ""
        span = f"from {since:%Y-%m-%d} to {until:%Y-%m-%d}" if until else             f"since {since:%Y-%m-%d}"
        return StepResult(f"{ticker}: {new:,} new article{'s' if new != 1 else ''} {span}{cut}")

    def refresh(self, tickers: Sequence[str]) -> list[str]:
        """The daily run's fetch (Review D): each ticker's newest part,
        page after page (at most ``RUN_PAGES``). Returns the run's notes;
        raises nothing, since the record doesn't depend on the news."""
        tickers = symbols(tickers)
        if not tickers:
            return []
        if self._client is None:
            return ["news: skipped, no [massive] key"]
        new, failed = 0, []
        for ticker in tickers:
            try:
                since, until = self._parts(ticker, False)[0]
                url, newest = None, None
                for _ in range(RUN_PAGES):
                    articles, url = self._client.news(ticker, since, until, url)
                    new += self._store.save(articles, self._now())
                    newest = max([d for d in (newest, *(a.published for a in articles))
                                  if d is not None], default=None)
                    if not url:
                        self._store.record_fetch(ticker, since.date(), newest, self._now())
                        break
            except MassiveUnreachable as exc:
                return [f"news: {new:,} new articles, then {exc}"]
            except (MassiveError, StorageError) as exc:
                _logger.warning("news for %s: %s", ticker, exc)
                failed.append(f"{ticker} ({exc})")
        notes = [f"news: {new:,} new articles for {len(tickers) - len(failed)} of "
                 f"{len(tickers)} names"]
        if failed:
            notes.append("news failed for " + "; ".join(failed[:5])
                         + (f" and {len(failed) - 5} more" if len(failed) > 5 else ""))
        return notes


def fatal(exc: Exception) -> bool:
    """A chain stops when Massive can't be reached or refuses the key;
    anything else is noted and the chain goes on (three in a row stop it)."""
    return isinstance(exc, MassiveUnreachable) or (
        isinstance(exc, MassiveError) and exc.status in (401, 403))
