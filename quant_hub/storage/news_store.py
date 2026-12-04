"""Massive's news, as fetched (S5, D149; the design is ``data/news.py``).

* ``news_articles``: each article once, by Massive's id, with a small
  integer key: its UTC time, publisher, author, title, description,
  address, keywords and tickers (JSON, in Massive's order), and when it
  was fetched.
* ``news_tickers``: a row per article (its integer key) and ticker it's
  tagged with (or labelled for): the ticker's place in Massive's list (0
  is "about it", -1 a label for an untagged ticker), Massive's label and
  reasoning, and the article's time again, so a ticker's articles read by
  time from the key.

**Ordinary rowid tables, and the integer key** (as built): Massive's ids
are 64 characters, repeated in every ticker row and both indexes, and an
article's row (about 1 KB) overflows a ``WITHOUT ROWID`` page. MSFT's and
KO's 90 days (1,479 articles) took 10.2 MB that way, 4.7 MB this way:
3.2 KB an article.
* ``news_fetches``: per ticker, the earliest day its fetches covered, the
  newest article they found, and when.

An article fetched again **replaces** its row and its tickers' rows, so a
label Massive revises is kept as revised. Articles are never deleted:
the history grows past the plan's two years. Schema v21
(``storage/schema.py``) adds the tables to older files, after the backup.
Every public method holds the connection lock, as the other stores do.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from quant_hub.data.news import Article, Insight, parse_time, stamp
from quant_hub.storage.bar_store import StorageError

_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
_CHUNK = 500                      # ids an IN (…) list carries

# Frozen v21 definitions, also used by the 20 -> 21 migration.
V21_TABLES = (
    "CREATE TABLE IF NOT EXISTS news_articles (key INTEGER PRIMARY KEY, id TEXT NOT NULL "
    "UNIQUE, published TEXT NOT NULL, publisher TEXT NOT NULL, author TEXT NOT NULL, "
    "title TEXT NOT NULL, description TEXT NOT NULL, url TEXT NOT NULL, "
    "keywords TEXT NOT NULL, tickers TEXT NOT NULL, fetched_at TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS news_tickers (ticker TEXT NOT NULL, published TEXT NOT NULL, "
    "article INTEGER NOT NULL, position INTEGER NOT NULL, sentiment TEXT NOT NULL, "
    "reasoning TEXT NOT NULL, PRIMARY KEY (ticker, published, article))",
    "CREATE INDEX IF NOT EXISTS news_tickers_by_article ON news_tickers (article)",
    "CREATE TABLE IF NOT EXISTS news_fetches (ticker TEXT PRIMARY KEY, "
    "covers_from TEXT NOT NULL, newest TEXT NOT NULL, fetched_at TEXT NOT NULL) WITHOUT ROWID",
)


@dataclass(frozen=True)
class Coverage:
    """What a ticker's fetches covered."""

    covers_from: date              # the earliest day asked for
    newest: datetime | None        # the newest article found, UTC; None if none
    fetched_at: datetime           # the last fetch, local time


class NewsStore:
    """See module docstring. ``db_path`` may be ``":memory:"`` (tests)."""

    def __init__(self, db_path: str | Path) -> None:
        self._lock = threading.Lock()
        if str(db_path) != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        try:
            self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
            with self._conn:
                for statement in V21_TABLES:
                    self._conn.execute(statement)
        except sqlite3.Error as exc:
            raise StorageError(f"could not open the news store: {exc}") from exc

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # --------------------------------------------------------------- write
    def save(self, articles: Iterable[Article], fetched_at: datetime) -> int:
        """Store each article whole, replacing it if held; returns how many
        weren't held before."""
        articles = list({a.id: a for a in articles}.values())
        when = fetched_at.strftime(_TIME_FORMAT)
        with self._lock:
            try:
                with self._conn:
                    held = self._held([a.id for a in articles])
                    for a in articles:
                        published = stamp(a.published)
                        self._conn.execute(
                            "INSERT INTO news_articles (id, published, publisher, author, title, "
                            "description, url, keywords, tickers, fetched_at) VALUES "
                            "(?,?,?,?,?,?,?,?,?,?) ON CONFLICT (id) DO UPDATE SET "
                            "published=excluded.published, publisher=excluded.publisher, "
                            "author=excluded.author, title=excluded.title, "
                            "description=excluded.description, url=excluded.url, "
                            "keywords=excluded.keywords, tickers=excluded.tickers, "
                            "fetched_at=excluded.fetched_at",
                            (a.id, published, a.publisher, a.author, a.title, a.description,
                             a.url, json.dumps(list(a.keywords)), json.dumps(list(a.tickers)),
                             when))
                        key = self._conn.execute("SELECT key FROM news_articles WHERE id=?",
                                                 (a.id,)).fetchone()[0]
                        self._conn.execute("DELETE FROM news_tickers WHERE article=?", (key,))
                        self._conn.executemany(
                            "INSERT OR REPLACE INTO news_tickers VALUES (?,?,?,?,?,?)",
                            _ticker_rows(a, published, key))
            except sqlite3.Error as exc:
                raise StorageError(f"could not save news: {exc}") from exc
        return sum(1 for a in articles if a.id not in held)

    def record_fetch(self, ticker: str, covers_from: date, newest: datetime | None,
                     fetched_at: datetime) -> None:
        """A fetch of ``ticker`` from ``covers_from`` finished: the earliest
        day and the newest article across fetches are kept."""
        ticker = ticker.upper()
        with self._lock:
            try:
                with self._conn:
                    held = self._conn.execute(
                        "SELECT covers_from, newest FROM news_fetches WHERE ticker=?",
                        (ticker,)).fetchone()
                    earliest = covers_from.isoformat()
                    latest = stamp(newest) if newest is not None else ""
                    if held:
                        earliest = min(earliest, held[0])
                        latest = max(latest, held[1])
                    self._conn.execute(
                        "INSERT OR REPLACE INTO news_fetches VALUES (?,?,?,?)",
                        (ticker, earliest, latest, fetched_at.strftime(_TIME_FORMAT)))
            except sqlite3.Error as exc:
                raise StorageError(f"could not record {ticker}'s news fetch: {exc}") from exc

    # ---------------------------------------------------------------- read
    def coverage(self, ticker: str) -> Coverage | None:
        """What ``ticker``'s fetches covered; None if it was never fetched."""
        rows = self._read("SELECT covers_from, newest, fetched_at FROM news_fetches WHERE "
                          "ticker=?", (ticker.upper(),))
        if not rows:
            return None
        covers_from, newest, fetched_at = rows[0]
        return Coverage(date.fromisoformat(covers_from), parse_time(newest) if newest else None,
                        datetime.strptime(fetched_at, _TIME_FORMAT))

    def articles(self, tickers: Sequence[str], since: datetime | None = None,
                 until: datetime | None = None, about_only: bool = False) -> list[Article]:
        """The stored articles tagged with any of ``tickers`` (listed first
        when ``about_only``), published from ``since`` to ``until``
        (excluded), newest first, each once."""
        tickers = [t.upper() for t in tickers]
        if not tickers:
            return []
        sql = (f"SELECT DISTINCT article FROM news_tickers WHERE ticker IN "
               f"({','.join('?' * len(tickers))})")
        arguments: list = list(tickers)
        if about_only:
            sql += " AND position=0"
        if since is not None:
            sql += " AND published>=?"
            arguments.append(stamp(since))
        if until is not None:
            sql += " AND published<?"
            arguments.append(stamp(until))
        keys = [row[0] for row in self._read(sql, tuple(arguments))]
        return sorted(self._load(keys), key=lambda a: (a.published, a.id), reverse=True)

    def count(self) -> int:
        return self._read("SELECT COUNT(*) FROM news_articles")[0][0]

    # ----------------------------------------------------------- internals
    def _held(self, ids: list[str]) -> set[str]:
        held: set[str] = set()
        for i in range(0, len(ids), _CHUNK):
            chunk = ids[i:i + _CHUNK]
            held |= {row[0] for row in self._conn.execute(
                f"SELECT id FROM news_articles WHERE id IN ({','.join('?' * len(chunk))})",
                chunk)}
        return held

    def _load(self, keys: list[int]) -> list[Article]:
        out: list[Article] = []
        for i in range(0, len(keys), _CHUNK):
            chunk = keys[i:i + _CHUNK]
            marks = ",".join("?" * len(chunk))
            insights: dict[int, list[tuple[int, Insight]]] = {}
            for article, ticker, position, sentiment, reasoning in self._read(
                    f"SELECT article, ticker, position, sentiment, reasoning FROM news_tickers "
                    f"WHERE article IN ({marks})", tuple(chunk)):
                if sentiment or reasoning:
                    insights.setdefault(article, []).append(
                        (position if position >= 0 else 1 << 30,
                         Insight(ticker, sentiment, reasoning)))
            for (key, ident, published, publisher, author, title, description, url, keywords,
                 tickers, _fetched) in self._read(
                    f"SELECT * FROM news_articles WHERE key IN ({marks})", tuple(chunk)):
                out.append(Article(ident, parse_time(published), publisher, title, url, author,
                                   description, tuple(json.loads(keywords)),
                                   tuple(json.loads(tickers)),
                                   tuple(i for _p, i in sorted(insights.get(key, []),
                                                               key=lambda pair: pair[0]))))
        return out

    def _read(self, sql: str, arguments: tuple = ()) -> list[tuple]:
        with self._lock:
            try:
                return self._conn.execute(sql, arguments).fetchall()
            except sqlite3.Error as exc:
                raise StorageError(f"news read failed: {exc}") from exc


def _ticker_rows(article: Article, published: str, key: int) -> list[tuple]:
    """A row per tagged ticker, and per labelled ticker not tagged (-1)."""
    rows = {}
    for position, ticker in enumerate(article.tickers):
        found = article.insight(ticker)
        rows[ticker] = (ticker, published, key, position,
                        found.sentiment if found else "", found.reasoning if found else "")
    for insight in article.insights:
        if insight.ticker not in rows:
            rows[insight.ticker] = (insight.ticker, published, key, -1,
                                    insight.sentiment, insight.reasoning)
    return list(rows.values())
