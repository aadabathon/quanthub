"""News (S5 + N, D144): Massive's news per ticker, stored, read on a page
and from the command line, and on EVT's timeline.

**Approved 2026-12-03 (D149),** every Review point as proposed. "As
built" at the end says what the building added.

Why
---
Godel's N is "real-time and historical news": filters by ticker or
watchlist, a search, "before a date"; columns for the headline, date,
time, ticker and source; a reader pane. The plan (D144, decision 5) stores
Massive's news for the names asked and the daily run's names, so the
page, EVT and the read command work from the store.

What the source says (checked 2026-12-03)
-----------------------------------------
- **The endpoint:** ``/v2/reference/news``, on the free plan ("Stocks
  Basic"): updated hourly, two years back, up to 1,000 articles a page,
  newest first by ``published_utc``, filtered by ``ticker`` and
  ``published_utc`` (``.gte``, ``.lt``…). Pages continue through
  ``next_url``.
- **An article:** an id, the UTC time, the publisher (name, homepage,
  logo), author, title, description, URL, image and AMP URLs, keywords,
  the tickers it's tagged with, and ``insights``: per tagged ticker, a
  sentiment label and Massive's reasoning.
- **Measured** on the newest 1,000 articles for MSFT, AAPL and KO (one
  call each, counts only; nothing stored):

  ======  ==============  =========  ======================  ===========
  Ticker  1,000 articles  A day      Publishers              Bytes each
  ======  ==============  =========  ======================  ===========
  MSFT    65 days         15.4       3                       3,138
  AAPL    136 days        7.4        3                       3,124
  KO      654 days        1.5        5                       2,655
  ======  ==============  =========  ======================  ===========

- **It's commentary and press releases, not a wire.** The Motley Fool
  wrote 63% of MSFT's 1,000 and 82% of KO's; Zacks 30% and 8%;
  GlobeNewswire's press releases 6% and 4%; then Investing.com and
  Benzinga. No Reuters, AP or Bloomberg.
- **A tag is broad.** An article carries a median of 4 to 6 tickers
  (up to 42). MSFT is listed first on 12.5% of its articles.
- **"Listed first" is the signal for "about it".** Titles naming the
  company (its name or ticker):

  ======  ==============  ==============  ============  ==================
  Ticker  Listed first    Not first       ≤ 3 tickers   Non-neutral label
  ======  ==============  ==============  ============  ==================
  MSFT    65% of 125      5% of 875       37% of 170    19% of 380
  AAPL    59% of 239      5% of 761       48% of 208    29% of 392
  KO      50% of 449      7% of 551       45% of 488    27% of 725
  ======  ==============  ==============  ============  ==================

  Listed first keeps 67% (MSFT), 77% (AAPL) and 85% (KO) of the articles
  whose titles name the company.
- **Labels:** every article had insights. MSFT's own: 32% positive, 62%
  neutral, 6% negative; KO's 70% positive. One label read
  "neutral/positive": they're as Massive writes them.
- **Freshness:** the newest article was 4 to 7 hours old. Articles can be
  indexed after later ones, so a refresh overlaps the last day.
- **Times:** 48% (MSFT) to 82% (KO) fall on a whole minute: publishers'
  times, as given.
- **Terms** (``providers/massive.py``, D97; the plan, section 3):
  personal use, stored. No redistribution, no training. An agent reads it
  on the user's behalf (5(c), 5(g)). No supplement is presented for
  news on the free plan.

The design
----------
**Review A, what's stored.**
- **Each article once,** by Massive's id: its UTC time, publisher name,
  author, title, description, URL, keywords, and its tickers in Massive's
  order. Per ticker: Massive's label and reasoning, as sent.
- **Left out:** the image, AMP, logo and favicon addresses.
- **About 2.5 KB an article:** MSFT's two years would be about 11,000
  articles, 28 MB. (As built: 3.2 KB stored, so about 35 MB.)
- **Schema v21** (after a backup, D36):
  - ``news_articles``;
  - ``news_tickers``: article, ticker, its place in the list, label,
    reasoning, and the time copied for an index by ticker and time;
  - ``news_fetches``: per ticker, the earliest day covered, the newest
    article, and when it was fetched.
- **Articles never go into commits, docs or test fixtures.** Synthetic
  ones stand in.

**Review B, "about it".**
- **Proposed:** by default an article is about a company when Massive
  lists its ticker first (the table above). "Mentions it" shows every
  tagged article.
- **The alternative:** every tagged article. MSFT's list would be eight
  times as long, mostly articles about other companies.

**Review C, fetching.**
- **Per ticker,** newest first, each page of 1,000 a ``StepChain`` step,
  spaced as Massive's free plan asks (12.5 s):
  - **the first fetch:** 90 days (MSFT two pages, KO one);
  - **"Fetch 2 years":** the plan's reach (MSFT about 12 pages, 2.5
    minutes);
  - **later:** since the newest stored, less a day, kept by id.
- **Without ``[massive] key``,** stored news still shows; Fetch says how to
  add one.

**Review D, the daily run.**
- **Proposed:** ``python -m quant_hub.snapshot`` fetches each held name's
  news after the snapshot, before the backup: since the newest stored, one
  call a name, 12.5 s apart (ten names: about two minutes). A failure is
  one of the run's notes, not its problems: the record doesn't depend on
  it. ``--no-news`` skips it.
- **The alternative:** on request only, as F1's economy data ended up.

**Review E, the page** (Ctrl+K **N**, with Godel's **CN** and **NH**):
- **Companies:** tickers or CIKs entered, or the Markets watchlist (as
  EVT).
- **Filters:**
  - the window: 7, 30 or 90 days, or two years;
  - about it or mentions it;
  - publishers (a checked list);
  - words, each in the title, description or keywords;
  - before a date.
- **The table,** newest first:
  - the time in New York, with the session (before the open, during the
    session, after the close; EVT's rule);
  - the ticker or tickers;
  - the publisher;
  - the headline;
  - Massive's label for that ticker, tinted.

  A double-click opens the article in the browser.
- **The reader card,** for the selected row: the headline, publisher,
  author and time, the description, keywords, and each ticker's label
  with Massive's reasoning. It's headed "Massive's sentiment, not a
  voice".
- **A note on the source:** "Massive's free news: commentary and press
  releases, not a wire".
- **Not built:** a live feed, banners, text-to-speech, curated source
  lists (the plan), and a chart of labels.
- **The alternative:** a weekly chart of articles by label under the
  closes. It makes coverage spikes visible, but invites reading
  Massive's label as a signal.

**Review F, EVT.**
- **Proposed:** EVT gains a **News** category: articles about the
  company only, unticked by default. A row has the headline, the
  publisher and Massive's label, and opens the article.
  ``python -m quant_hub.timeline --news`` includes them. EVT's Fetch also
  refreshes each company's news (one call each).
- **The alternative:** news only on N.

**Review G, the read command.**
- **Proposed:** ``python -m quant_hub.news MSFT AAPL [--watchlist |
  --held] [--days 7] [--mentions] [--search WORDS] [--json]``.
  - **Store only:** the page's rows.
  - **``--held``:** the newest desk snapshot's holdings, for the morning
    check.
- **The alternative:** ``timeline --news`` only.

Fit with the hard rules
-----------------------
- **Layering:**
  - **this module** is pure: the article, "about it", the filters;
  - **``providers/massive.py``** fetches a page and reads it into
    articles;
  - **``storage/news_store.py``** stores them;
  - **``services/news.py``** reads and plans the fetch;
  - **``gui/pages/news.py``** shows;
  - **``news.py``** prints.
- **No new dependency.** One schema step, after a backup (D36).
- **For anyone:** names come from what's entered, the watchlist or the
  desk's book. Nothing about holdings is written anywhere but the store.

API sketch
----------
- **``Insight(ticker, sentiment, reasoning)``;** ``Article(id, published,
  publisher, author, title, description, url, keywords, tickers,
  insights)``.
- **``about(article, ticker) -> bool``,** ``label(article, ticker) -> str``.
- **``select(articles, tickers, about_only, publishers, words, since,
  before) -> list[Article]``.**
- **``MassiveClient.news(ticker, since, until, url=None) -> (articles,
  next_url)``.**

Validation plan (tests)
-----------------------
1. **Reading:** a synthetic reply in Massive's documented shape: every
   field; an optional field missing; a row without an id, time or URL
   skipped.
2. **About it:** listed first; listed later; not tagged.
3. **Filters:** words all matching, any case, in the title, description or
   keywords; publishers; the window and "before".
4. **The store:** an article fetched for two tickers is stored once; a
   refetch replaces it; coverage is recorded; v20 → v21.
5. **The fetch:**
   - 90 days first;
   - pages as more steps;
   - since the newest less a day after;
   - two years on request;
   - no key.
6. **The daily run:** held names after the snapshot; a failure is a note;
   ``--no-news``.
7. **EVT:** the News category, off by default, about it only.
8. **The command:** text and ``--json``; ``--held``.
9. **Rendering:** N for one company and for the watchlist, at 1920 and
   1280 px.

As built (2026-12-03)
---------------------
- **Real fetches** through this code (a scratch store, counts only):
  - **MSFT's first 90 days:** two pages, 1,202 articles, 167 about MSFT.
  - **KO's:** one page, 277 articles; then "Fetch 2 years" asked for the
    older part in one page (793 more), back to 2024-12-04, the plan's
    reach.
  - **The time:** 25 s for the three pages. A second fetch asked only
    from the newest article less a day.
- **Storage:** 3.2 KB an article, not 2.5. ``news_articles`` has an
  integer key that ``news_tickers`` uses, and both are ordinary tables:
  Massive's ids are 64 characters, and an article's row overflows a
  ``WITHOUT ROWID`` page. The first build took 10.2 MB for the 1,479
  articles; this one 4.7 MB.
- **"Not Specified"** is Massive's author when there's none; it's shown as
  none (``Article.byline``).
- **Words** match at the start of a word: "chip" finds "chips", "AI"
  doesn't find "said".
- **A window's ends read as New York days;** the store keeps UTC.
- **On the page:** the table's session is short ("pre-open", "in
  session", "after close", "closed"), whole on hover and in the reader.
  The publisher column is capped and cut, whole on hover.
- **Names are tickers:** a CIK or an option is skipped, with a note.
- **At 1280 px** the articles card is narrow (D56's grid rule), so
  headlines are cut, whole on hover and in the reader.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

#: Review B: "about it" (Massive lists the ticker first) or every tagged article.
ABOUT, MENTIONS = "about", "mentions"
POSITIVE, NEUTRAL, NEGATIVE = "positive", "neutral", "negative"
SOURCE_NOTE = ("Massive's free news: commentary (The Motley Fool, Zacks) and press releases "
               "(GlobeNewswire), not a wire.")
SENTIMENT_NOTE = "Massive's sentiment, not a voice"
_SYMBOL = re.compile(r"^[A-Z][A-Z0-9.\-]{0,9}$")
_NEW_YORK = ZoneInfo("America/New_York")
#: Massive's word for no author (as built): shown as none.
NO_AUTHOR = "not specified"


@dataclass(frozen=True)
class Insight:
    """Massive's label for one tagged ticker, and its reasoning, as sent."""

    ticker: str
    sentiment: str
    reasoning: str = ""


@dataclass(frozen=True)
class Article:
    """One article as Massive gives it (Review A), less its images."""

    id: str
    published: datetime             # UTC
    publisher: str
    title: str
    url: str
    author: str = ""
    description: str = ""
    keywords: tuple[str, ...] = ()
    tickers: tuple[str, ...] = ()   # in Massive's order
    insights: tuple[Insight, ...] = ()

    def about(self, ticker: str) -> bool:
        """Review B: Massive lists ``ticker`` first."""
        return bool(self.tickers) and self.tickers[0] == ticker.upper()

    def insight(self, ticker: str) -> Insight | None:
        return next((i for i in self.insights if i.ticker == ticker.upper()), None)

    def label(self, ticker: str) -> str:
        """Massive's label for ``ticker``, as written, or ""."""
        found = self.insight(ticker)
        return found.sentiment if found else ""

    @property
    def byline(self) -> str:
        """The author, or "" for none (Massive writes "Not Specified")."""
        return "" if self.author.strip().casefold() == NO_AUTHOR else self.author.strip()


def utc(moment: datetime) -> datetime:
    """A time in UTC; a naive one is taken as UTC already."""
    return moment.replace(tzinfo=UTC) if moment.tzinfo is None else moment.astimezone(UTC)


def stamp(moment: datetime) -> str:
    """"2026-12-03T14:05:00Z": Massive's form, and the store's (it sorts)."""
    return utc(moment).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_time(text: str) -> datetime:
    """Massive's RFC 3339 time, as UTC. Raises ``ValueError``."""
    return utc(datetime.fromisoformat(text.strip().replace("Z", "+00:00")))


def words_of(text: str) -> list[str]:
    """The search's words: each must appear, in any case."""
    return [w.casefold() for w in text.split() if w.strip()]


def matches(article: Article, words: Sequence[str]) -> bool:
    """Every word in the title, description or keywords (Review E), each
    at the start of a word: "chip" finds "chips", "AI" doesn't find
    "said"."""
    if not words:
        return True
    haystack = " ".join((article.title, article.description, *article.keywords)).casefold()
    return all(re.search(r"(?<!\w)" + re.escape(w), haystack) for w in words)


def tagged(article: Article, tickers: Iterable[str], about_only: bool) -> tuple[str, ...]:
    """Which of ``tickers`` the article is about (Massive lists one first),
    or tagged with when ``about_only`` is False; in Massive's order."""
    wanted = {t.upper() for t in tickers}
    if about_only:
        return article.tickers[:1] if article.tickers[:1] and article.tickers[0] in wanted \
            else ()
    return tuple(t for t in article.tickers if t in wanted)


def select(articles: Iterable[Article], tickers: Iterable[str], about_only: bool = True,
           publishers: Iterable[str] | None = None, words: Sequence[str] = (),
           since: datetime | None = None, until: datetime | None = None) -> list[Article]:
    """Review E's filters, newest first: about (or tagged with) one of
    ``tickers``; from ``publishers`` (None: any); every word; published
    from ``since`` (included) to ``until`` (excluded). Each article once."""
    chosen = list(tickers)
    allowed = None if publishers is None else set(publishers)
    seen: dict[str, Article] = {}
    for a in articles:
        if a.id in seen or not tagged(a, chosen, about_only):
            continue
        if allowed is not None and a.publisher not in allowed:
            continue
        if since is not None and a.published < utc(since):
            continue
        if until is not None and a.published >= utc(until):
            continue
        if matches(a, words):
            seen[a.id] = a
    return sorted(seen.values(), key=lambda a: (a.published, a.id), reverse=True)


def symbols(names: Iterable[str]) -> list[str]:
    """The names that can be Massive tickers ("MSFT", "BRK.B"), each once;
    an option or a CIK can't."""
    return list(dict.fromkeys(n.strip().upper() for n in names
                              if _SYMBOL.match(n.strip().upper())))


def new_york_day(moment: datetime) -> date:
    """The day in New York at ``moment``: what a window's ends read as."""
    return utc(moment).astimezone(_NEW_YORK).date()


def day_start(day: date) -> datetime:
    """Midnight UTC starting ``day``."""
    return datetime(day.year, day.month, day.day, tzinfo=UTC)
