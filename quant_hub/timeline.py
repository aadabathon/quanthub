"""Read companies' events from the command line: for you, or for an agent
(EVT, D148).

    python -m quant_hub.timeline MSFT AAPL [--back 90] [--ahead 30]
                                 [--all-insiders] [--news] [--json]
    python -m quant_hub.timeline --watchlist [...]

The same rows as the Events page (Ctrl+K EVT), from the store only: each
company's filings, insiders' trades, dividends, splits and short interest
in the window, and what's ahead (the next results, estimated; declared
dividends' dates; the annual meeting). ``--watchlist`` reads the Markets
page's symbols; ``--news`` adds the stored articles about each company
(S5, D149). What a company lacks is listed last, with the fetch that
fills it (the page's Fetch).

Text is for reading; ``--json`` is for an agent. Nothing is fetched or
stored, and nothing trades. The module is ``timeline`` because
``events.py`` is the GUI's event bus.
"""

from __future__ import annotations

import argparse
import json
import sys

from quant_hub.console import safe_console
from quant_hub.core import build_core
from quant_hub.data.company_events import Event
from quant_hub.services.company_events import (
    DEFAULT_AHEAD,
    DEFAULT_BACK,
    CompanyEventsService,
    Timeline,
)

MARKS = (("~", "estimated"), (">", "ahead"), ("!", "a warning"))


def to_dict(view: Timeline) -> dict:
    """The timeline for ``--json``."""
    return {"today": view.today.isoformat(), "start": view.start.isoformat(),
            "end": view.end.isoformat(), "watchlist": view.watchlist,
            "companies": [{"identifier": c.identifier, "company": c.company, "name": c.name,
                           "cik": c.cik, "gaps": list(c.gaps)} for c in view.companies],
            "next_up": [e.to_dict() for e in view.next_up],
            "events": [e.to_dict() for e in view.events], "notes": list(view.notes)}


def _mark(event: Event) -> str:
    return "~" if event.estimated else ">" if event.ahead else "!" if event.warning else " "


def _line(event: Event, company_width: int) -> str:
    when = f"{event.time} {event.session}" if event.time else ""
    reacts = (f" · reacts {event.reacting:%b} {event.reacting.day}"
              if event.reacting and event.kind == "results" else "")
    detail = f" · {event.detail}" if event.detail else ""
    return (f"{_mark(event)} {event.day:%Y-%m-%d %a}  {when:<24} "
            f"{event.company:<{company_width}}  {event.category:<14} "
            f"{event.what}{detail}{reacts}")


def text(view: Timeline) -> str:
    """The timeline for reading."""
    names = ", ".join(c.company for c in view.companies)
    scope = f"the Markets watchlist ({names})" if view.watchlist else names
    width = max([len(c.company) for c in view.companies] + [7])
    out = [f"Events for {scope}",
           f"{view.start:%b} {view.start.day}, {view.start.year} to {view.end:%b} "
           f"{view.end.day}, {view.end.year} (today {view.today:%b} {view.today.day})", ""]
    out.append("Next up")
    out += [f"  {_line(e, width)}" for e in view.next_up] or ["  nothing stored ahead"]
    out += ["", f"Timeline, newest first ({len(view.events):,} rows; "
            + ", ".join(f"{m} {word}" for m, word in MARKS) + ")"]
    out += [f"  {_line(e, width)}" for e in view.events] or ["  nothing stored in the window"]
    gaps = [(c.company, g) for c in view.companies for g in c.gaps]
    if gaps or view.notes:
        out += ["", "Not stored"]
        out += [f"  {company}: {gap}" for company, gap in gaps]
        out += [f"  {note}" for note in view.notes]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m quant_hub.timeline",
                                     description="Companies' events from the store.")
    parser.add_argument("companies", nargs="*", help="tickers or CIKs, e.g. MSFT AAPL")
    parser.add_argument("--watchlist", action="store_true",
                        help="the Markets page's symbols instead")
    parser.add_argument("--back", type=int, default=DEFAULT_BACK,
                        help=f"days back (default {DEFAULT_BACK})")
    parser.add_argument("--ahead", type=int, default=DEFAULT_AHEAD,
                        help=f"days ahead (default {DEFAULT_AHEAD})")
    parser.add_argument("--all-insiders", action="store_true",
                        help="every insider filing, not only open-market trades")
    parser.add_argument("--news", action="store_true",
                        help="the stored news about each company too")
    parser.add_argument("--json", action="store_true", help="JSON for an agent")
    args = parser.parse_args(argv)
    safe_console()
    core = build_core()
    try:
        service = CompanyEventsService(
            core.fundamentals, core.corporate, core.insiders, core.market_store,
            watchlist=lambda: core.state_store.load("markets").get("symbols") or [],
            news=core.news)
        view = service.load(args.companies, args.back, args.ahead, args.all_insiders,
                            args.watchlist, args.news)
        print(json.dumps(to_dict(view), indent=1) if args.json else text(view))
        return 0
    except ValueError as exc:
        print(f"nothing to show: {exc}", file=sys.stderr)
        return 1
    finally:
        core.shutdown()


if __name__ == "__main__":
    sys.exit(main())
