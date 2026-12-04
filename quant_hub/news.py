"""Read stored news from the command line: for you, or for an agent (S5 + N,
D149).

    python -m quant_hub.news MSFT AAPL [--days 7] [--mentions]
                             [--search WORDS] [--until YYYY-MM-DD] [--json]
    python -m quant_hub.news --watchlist [...]
    python -m quant_hub.news --held [...]

The News page's rows (Ctrl+K N), from the store only: Massive's articles
about each company (Massive lists it first), or every article tagged with
it with ``--mentions``, newest first. ``--watchlist`` reads the Markets
page's symbols; ``--held`` the desk's newest snapshot's holdings, which the
daily run fetches news for. Each article has Massive's label for the
company, which is Massive's, not a voice.

Text is for reading; ``--json`` is for an agent, reading on the user's
behalf (Massive's terms 5(c) and 5(g), ``data/news.py``). Nothing is
fetched or stored here: the page's Fetch and the daily run do that.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date

from quant_hub.console import safe_console
from quant_hub.core import build_core
from quant_hub.data.company_events import session
from quant_hub.data.news import (
    SENTIMENT_NOTE,
    SOURCE_NOTE,
    Article,
    new_york_day,
    tagged,
)
from quant_hub.services.news import DEFAULT_DAYS, ENTERED, HELD, WATCHLIST, NewsView


def article_dict(article: Article, tickers: tuple[str, ...]) -> dict:
    """One article for ``--json``: its tickers among those asked, each with
    Massive's label and reasoning."""
    found = session(article.published)
    return {"id": article.id, "published_utc": article.published.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "new_york": found.at.strftime("%Y-%m-%d %H:%M") if found else None,
            "session": found.label if found else None,
            "publisher": article.publisher, "author": article.byline, "title": article.title,
            "description": article.description, "url": article.url,
            "keywords": list(article.keywords), "tickers": list(article.tickers),
            "about": list(tickers),
            "massive_labels": [{"ticker": t, "sentiment": article.label(t),
                                "reasoning": (article.insight(t).reasoning
                                              if article.insight(t) else "")} for t in tickers]}


def to_dict(view: NewsView) -> dict:
    """The view for ``--json``."""
    return {"tickers": list(view.tickers), "scope": view.scope,
            "since_utc": view.since.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "until_utc": view.until.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "about_only": view.about_only, "source": SOURCE_NOTE, "labels": SENTIMENT_NOTE,
            "articles": [article_dict(a, tagged(a, view.tickers, view.about_only))
                         for a in view.articles],
            "gaps": list(view.gaps), "skipped": list(view.skipped)}


def text(view: NewsView) -> str:
    """The view for reading."""
    first, last = new_york_day(view.since), new_york_day(view.until)
    out = [f"News {'about' if view.about_only else 'mentioning'} "
           f"{', '.join(view.tickers)}, {first:%b} {first.day} to "
           f"{last:%b} {last.day} ({len(view.articles):,} article"
           f"{'s' if len(view.articles) != 1 else ''})",
           f"{SOURCE_NOTE} Labels are {SENTIMENT_NOTE}.", ""]
    for a in view.articles:
        found = session(a.published)
        when = f"{found.at:%Y-%m-%d %a %H:%M} {found.label}" if found else ""
        tickers = tagged(a, view.tickers, view.about_only)
        labels = ", ".join(f"{t} {a.label(t)}" for t in tickers if a.label(t))
        out.append(f"{when}  {'/'.join(tickers)}  {a.publisher}: {a.title}"
                   + (f"  [Massive: {labels}]" if labels else ""))
        out.append(f"    {a.url}")
    if not view.articles:
        out.append("nothing stored in the window")
    if view.gaps or view.skipped:
        out += ["", "Not stored"]
        out += [f"  {gap}" for gap in view.gaps]
        out += [f"  {name}: not a ticker, skipped" for name in view.skipped]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m quant_hub.news",
                                     description="Stored news about companies.")
    parser.add_argument("tickers", nargs="*", help="tickers, e.g. MSFT AAPL")
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--watchlist", action="store_true", help="the Markets page's symbols")
    scope.add_argument("--held", action="store_true",
                       help="the desk's newest snapshot's holdings")
    parser.add_argument("--days", type=int, default=DEFAULT_DAYS,
                        help=f"days back (default {DEFAULT_DAYS})")
    parser.add_argument("--mentions", action="store_true",
                        help="every article tagged with them, not only those about them")
    parser.add_argument("--search", default="", help="words that must all appear")
    parser.add_argument("--until", type=date.fromisoformat, default=None,
                        help="the last day shown, YYYY-MM-DD (default: today)")
    parser.add_argument("--json", action="store_true", help="JSON for an agent")
    args = parser.parse_args(argv)
    safe_console()
    core = build_core()
    try:
        chosen = WATCHLIST if args.watchlist else HELD if args.held else ENTERED
        view = core.news.load(args.tickers, args.days, not args.mentions, None, args.search,
                              args.until, chosen)
        print(json.dumps(to_dict(view), indent=1) if args.json else text(view))
        return 0
    except ValueError as exc:
        print(f"nothing to show: {exc}", file=sys.stderr)
        return 1
    finally:
        core.shutdown()


if __name__ == "__main__":
    sys.exit(main())
