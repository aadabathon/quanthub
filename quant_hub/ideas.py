"""Your stock ideas against the market, and whether they beat it (D197).

    python -m quant_hub.ideas add AAPL --beat|--lag --source me|llm|person|screen
                              [--why "..."] [--prices massive|ibkr|file]
    python -m quant_hub.ideas forecast NUMBER --author me --q "-15%,-5%,3%,11%,25%"
    python -m quant_hub.ideas import FILE [--prices massive|ibkr|file]
    python -m quant_hub.ideas list     [--all] [--json]
    python -m quant_hub.ideas show NUMBER  [--json]
    python -m quant_hub.ideas record   [--no-imports] [--json]
    python -m quant_hub.ideas resolve

* ``add``: an idea that a stock will beat or lag SPY over the next 63
  sessions, held or not. It fetches a year of closes, fixes the stock's beta
  and its no-edge forecast, and prints them with the day it starts.
* ``forecast``: an author's five quantiles (5, 25, 50, 75 and 95%) of the
  stock's return less beta times SPY's. Once an author, until the window
  starts. The first is hidden until another is in or the window starts.
* ``import``: a forecast written as JSON before it could be recorded, marked
  as imported (``data/ideas.read_written`` has the fields).
* ``list`` and ``show``: the open ideas (``--all`` for every one), or one.
* ``record``: how well the forecasts lined up with what happened, by author
  and by where the ideas came from (``models/ideas.py``). ``--no-imports``
  leaves out what was imported, and then gives no verdict.
* ``resolve``: what the daily run does: finds out what happened to every idea
  whose window has ended.

Numbers are fractions of the price, or percents with ``%``. Nothing here
trades, and nothing says buy or sell.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from quant_hub.console import safe_console
from quant_hub.core import build_core
from quant_hub.data.desk import LEVELS
from quant_hub.data.ideas import (
    BEAT,
    HORIZON,
    LAG,
    SOURCES,
    Forecast,
    IdeaError,
    closing,
    parse_quantiles,
    read_written,
)
from quant_hub.models.ideas import FEWEST, READS, Lean, Whole
from quant_hub.services.ideas import (
    AuthorRecord,
    Board,
    Found,
    IdeaService,
    Record,
    Shared,
)
from quant_hub.storage.bar_store import StorageError

COMMAND = "py -3.12 -m quant_hub.ideas"
PRICES = ("massive", "ibkr", "file")
READING = "Reading a year of closes: up to a minute on Massive's free plan…"
FROM = {"me": "you", "llm": "an agent", "person": "someone else", "screen": "a screen"}
EMPTY = f'No ideas recorded. Add one: {COMMAND} add AAPL --beat --source me --why "..."'


# ---------------------------------------------------------------- printing
def _day(d: date, year: bool = False) -> str:
    return f"{d:%a %b} {d.day}" + (f" {d.year}" if year else "")


def _pct(x: float) -> str:
    return f"{x:+.1%}".replace("-", "−")


def _signed(x: float) -> str:
    return f"{x:+.2f}".replace("-", "−")


def _row(label: str, cells: Sequence[str]) -> str:
    return f"  {label:<10}" + "".join(f"{c:>9}" for c in cells)


def _s(n: int, what: str) -> str:
    return f"{n} {what}" + ("" if n == 1 else "s")


def text_board(board: Board) -> str:
    """One idea in full."""
    idea, yard = board.idea, board.idea.yardstick
    lines = [f"#{idea.id} {idea.symbol} to {idea.direction} the market, from {FROM[idea.source]}"
             + (", imported" if idea.imported else "")]
    if idea.why:
        lines.append(f"  {idea.why}")
    lines += [f"  {'Started' if board.started else 'Starts'} at {_day(idea.start)}'s close, "
              f"{'ended' if board.ended else 'ends'} {_day(idea.end, True)} "
              f"({HORIZON} sessions)",
              f"  Beta {yard.beta:.2f} (standard error {yard.beta_error:.2f}); its usual move "
              f"over the window is {yard.usual:.0%}, from the year to {_day(yard.through)} "
              f"({idea.prices})",
              "  Its return over the market:",
              _row("", [f"{level:.0%}" for level in LEVELS]),
              _row("no edge", [_pct(q) for q in yard.quantiles])]
    lines += [_row(f.author, [_pct(q) for q in f.quantiles]) + ("  imported" if f.imported else "")
              for f in board.forecasts]
    if board.hidden:
        lines.append(f"  {' and '.join(board.authors)}: in, hidden until another forecast is in "
                     f"or {_day(idea.start)}'s close")
    if board.outcome is not None:
        o = board.outcome
        lines.append(f"  What happened: {_pct(o.result)} against the market" if o.known else
                     "  What happened can't be known")
        if o.note:
            lines.append(f"  {o.status}: {o.note}")
    elif board.ended:
        lines.append(f"  Due since {_day(idea.end)}: the daily run finds out what happened")
    elif not board.started:
        lines.append(f"  Forecasts are taken until {_day(idea.start)}, "
                     f"{closing(idea.start):%H:%M} New York:")
        # Not a command that runs: a pasted forecast could never be changed.
        lines.append(f'    {COMMAND} forecast {idea.id} --author WHO --q "FIVE,NUMBERS"')
    return "\n".join(lines)


def text_list(boards: Sequence[Board], everything: bool) -> str:
    if not boards:
        return EMPTY
    shown = [b for b in boards if everything or b.outcome is None]
    lines = []
    for b in shown:
        i = b.idea
        when = (f"{_pct(b.outcome.result)}, {b.outcome.status}" if b.outcome and b.outcome.known
                else b.outcome.status if b.outcome
                else f"due since {_day(i.end)}, not resolved yet" if b.ended
                else f"until {_day(i.end, True)}" if b.started
                else f"starts at {_day(i.start)}'s close")
        lines.append(f"#{i.id:<4} {i.symbol:<6} {i.direction:<5} from {i.source:<7} {when:<34} "
                     + (f"forecast by {', '.join(b.authors)}" if b.authors else "no forecast"))
    done = sum(b.outcome is not None for b in boards)
    if not everything and done:
        lines.append(f"{done} resolved: list --all shows them, and record counts them")
    return "\n".join(lines)


def _lean(lean: Lean) -> str:
    if lean.n < FEWEST:
        return f"too few: {lean.n} of {FEWEST} resolved"
    if lean.c is None:
        return f"{lean.n} resolved, no lean either way"
    return f"lean {_signed(lean.c)}, give or take {lean.give:.2f}, over {lean.n}"


def _whole(whole: Whole) -> str:
    skill = "" if whole.skill is None else f"skill {_pct(whole.skill)}; "
    return (f"{skill}{whole.middle:.0%} of results in the middle half (50% if honest), "
            f"{whole.wide:.0%} in 5–95% (90%)")


def _author(a: AuthorRecord, verdict: bool) -> list[str]:
    lines = [f"{a.author}: {_lean(a.lean)}; {a.open} open"
             + (f"; {a.unresolvable} can't be resolved" if a.unresolvable else "")]
    if a.lean.n >= FEWEST:
        lines.append(f"  {_whole(a.whole)}")
        lines += [f"  on ideas from {FROM[s]}: {_lean(lean)}" for s, lean in a.by_source]
    lines += [f"  At {v.at} resolved: {v.says}" + (
        "" if v.t is None else f" (T {_signed(v.t)}, needs ±{v.bound:.2f})")
        for v in a.verdicts]
    ahead = [at for at, _bound in READS[len(a.verdicts):]]
    if verdict and ahead and not any(v.found for v in a.verdicts):
        lines.append(f"  Next verdict at {ahead[0]} resolved")
    return lines


def _shared(s: Shared) -> list[str]:
    if s.leans[0].n < FEWEST:
        return []
    each = "; ".join(f"{a} {_signed(lean.c) if lean.c is not None else 'no lean'}, skill "
                     f"{_pct(whole.skill) if whole.skill is not None else '-'}"
                     for a, lean, whole in zip(s.authors, s.leans, s.wholes))
    return [f"On the {s.leans[0].n} ideas both forecast: {each}"]


def text_record(record: Record) -> str:
    if not record.authors and not record.sources:
        return "No forecasts recorded yet." if record.imports else "Nothing but imports so far."
    lines = [line for a in record.authors for line in _author(a, record.imports)]
    lines += [line for s in record.shared for line in _shared(s)]
    if record.sources:
        lines.append("Following each idea's direction, by where it came from (no verdicts):")
        lines += [f"  {s}: {_lean(lean)}" for s, lean in record.sources]
    if not record.imports:
        lines.append("Without what was imported. The verdicts are in the whole record only.")
    return "\n".join(lines)


def text_found(found: Found) -> list[str]:
    """What the daily run says: nothing when nothing was due."""
    lines = [f"idea #{i.id} {i.symbol}: " + (
        f"{_pct(o.result)} against the market" if o.known else "can't be resolved")
        + (f" ({o.note})" if o.note else "") for i, o in found.resolved]
    return lines + [f"idea {line}" for line in found.waiting]


# -------------------------------------------------------------------- JSON
def json_board(board: Board) -> dict:
    """Every number a fraction, every time this machine's."""
    i, y, o = board.idea, board.idea.yardstick, board.outcome
    return {
        "id": i.id, "symbol": i.symbol, "direction": i.direction, "source": i.source,
        "why": i.why, "recorded_at": i.recorded_at.isoformat(timespec="seconds"),
        "starts_at_close_of": str(i.start), "ends_at_close_of": str(i.end),
        "sessions": HORIZON, "imported": i.imported, "prices_from": i.prices,
        "started": board.started, "ended": board.ended,
        "no_edge": {"beta": y.beta, "beta_standard_error": y.beta_error, "usual_move": y.usual,
                    "levels": list(LEVELS), "quantiles": list(y.quantiles),
                    "closes_through": str(y.through)},
        "authors": list(board.authors), "hidden": board.hidden,
        "forecasts": [_json_forecast(f) for f in board.forecasts],
        "outcome": None if o is None else {
            "status": o.status, "return_over_market": o.result, "note": o.note,
            "resolved_at": o.resolved_at.isoformat(timespec="seconds")}}


def _json_forecast(f: Forecast) -> dict:
    return {"author": f.author, "quantiles": list(f.quantiles), "imported": f.imported,
            "written_at": f.written_at.isoformat(timespec="seconds")}


def _json_lean(lean: Lean) -> dict:
    enough = lean.n >= FEWEST
    return {"resolved": lean.n, "enough": enough,
            "correlation": lean.c if enough else None,
            "give_or_take_95": lean.give if enough else None}


def _json_whole(whole: Whole) -> dict:
    enough = whole.n >= FEWEST
    return {"skill": whole.skill if enough else None,
            "share_in_middle_half": whole.middle if enough else None,
            "share_in_5_to_95": whole.wide if enough else None}


def json_record(record: Record) -> dict:
    return {
        "imports_counted": record.imports, "fewest_resolved_to_show": FEWEST,
        "verdicts_at": [at for at, _bound in READS],
        "authors": [{
            "author": a.author, "open": a.open, "unresolvable": a.unresolvable,
            "lean": _json_lean(a.lean), "whole_forecast": _json_whole(a.whole),
            "by_source": {s: _json_lean(lean) for s, lean in a.by_source},
            "verdicts": [{"at": v.at, "t": v.t, "bound": v.bound, "says": v.says}
                         for v in a.verdicts]} for a in record.authors],
        "sources": {s: _json_lean(lean) for s, lean in record.sources},
        "both_forecast": [{
            "resolved": s.leans[0].n,
            **{a: {"lean": _json_lean(lean), "whole_forecast": _json_whole(whole)}
               for a, lean, whole in zip(s.authors, s.leans, s.wholes)}}
            for s in record.shared]}


# ----------------------------------------------------------------- the CLI
def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m quant_hub.ideas",
                                     description="Your stock ideas against the market.")
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add", help="record an idea about a stock")
    add.add_argument("symbol", help="its ticker, e.g. AAPL")
    way = add.add_mutually_exclusive_group(required=True)
    way.add_argument("--beat", dest="direction", action="store_const", const=BEAT,
                     help="it should beat the market")
    way.add_argument("--lag", dest="direction", action="store_const", const=LAG,
                     help="it should lag the market")
    add.add_argument("--source", required=True, choices=SOURCES, help="where it came from")
    add.add_argument("--why", default="", help="why it might be mispriced, in a sentence")
    forecast = commands.add_parser("forecast", help="record a forecast of an idea")
    forecast.add_argument("id", type=int, help="the idea's number")
    forecast.add_argument("--author", required=True, help="who forecasts: me, llm or a name")
    forecast.add_argument("--q", required=True, metavar="FIVE",
                          help='the 5, 25, 50, 75 and 95%% points, e.g. "-15%%,-5%%,3%%,11%%,25%%"')
    file = commands.add_parser("import", help="record a forecast written as JSON earlier")
    file.add_argument("file", help="the JSON file")
    for sub in (add, file):
        sub.add_argument("--prices", choices=PRICES,
                         help="price source (default: massive if keyed, else ibkr if on, else file)")
    listing = commands.add_parser("list", help="the open ideas")
    listing.add_argument("--all", action="store_true", help="the resolved ones too")
    show = commands.add_parser("show", help="one idea in full")
    show.add_argument("id", type=int, help="the idea's number")
    record = commands.add_parser("record", help="whether the forecasts beat luck")
    record.add_argument("--no-imports", action="store_true",
                        help="leave out what was imported (and the verdicts)")
    for sub in (listing, show, record):
        sub.add_argument("--json", action="store_true", help="JSON for an agent")
    commands.add_parser("resolve", help="find out what happened to ideas that ended")
    return parser


def _run(args: argparse.Namespace, ideas: IdeaService) -> str:
    match args.command:
        case "add":
            print(READING, file=sys.stderr)
            return text_board(ideas.add(args.symbol, args.direction, args.source, args.why,
                                        args.prices))
        case "forecast":
            return text_board(ideas.forecast(args.id, args.author, parse_quantiles(args.q)))
        case "import":
            text = Path(args.file).read_text(encoding="utf-8-sig")
            read_written(text)                     # a file that can't be taken says so at once
            print(READING, file=sys.stderr)
            return text_board(ideas.take_file(text, args.prices))
        case "resolve":
            return "\n".join(text_found(ideas.resolve())) or "no idea is due"
        case "show":
            board = ideas.show(args.id)
            return _json(json_board(board)) if args.json else text_board(board)
        case "record":
            record = ideas.record(imports=not args.no_imports)
            return _json(json_record(record)) if args.json else text_record(record)
    boards = ideas.boards()
    if args.json:
        return _json([json_board(b) for b in boards if args.all or b.outcome is None])
    return text_list(boards, args.all)


def _json(body: object) -> str:
    return json.dumps(body, indent=1, allow_nan=False)


def _joined(argv: Sequence[str]) -> list[str]:
    """``--q "-15%,…"`` as ``--q=-15%,…``: argparse takes a value that starts
    with a minus sign for another flag."""
    out: list[str] = []
    for word in argv:
        if out and out[-1] == "--q":
            out[-1] = f"--q={word}"
        else:
            out.append(word)
    return out


def main(argv: list[str] | None = None) -> int:
    safe_console()
    args = _parser().parse_args(_joined(sys.argv[1:] if argv is None else argv))
    core = build_core()
    try:
        print(_run(args, core.ideas))
        return 0
    except (IdeaError, StorageError, OSError, UnicodeDecodeError) as exc:
        print(f"not done: {exc}", file=sys.stderr)
        return 1
    finally:
        core.shutdown()


if __name__ == "__main__":
    sys.exit(main())
