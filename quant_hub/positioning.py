"""Who is crowded in 50 futures markets, and who holds the other side (D198).

    python -m quant_hub.positioning                    # the board
    python -m quant_hub.positioning --market gold      # one market in full
    python -m quant_hub.positioning --fetch            # ask the CFTC first
    python -m quant_hub.positioning --json             # for an agent

The figures are the CFTC's Commitments of Traders, options counted.
"Speculators" are leveraged funds in the financial markets and managed money
in the commodities (``data/positioning.py`` has the math).

* **Speculators, net:** their longs less their shorts, over the open interest.
* **Three years:** where that share stands among the last report of each of the
  past 156 weeks: the 1st is their most short (or least long), the 100th their
  most long. An asterisk marks an extreme, the bottom or top 5%. The line above
  the board says how many a usual week has.
* **A week:** what they bought (+) or sold (−), over the open interest a week
  before. A share also moves when contracts expire, and that part is left out.
* **The other side:** the group that holds the most against them.
* **Top four:** what the four largest traders hold on each side.

``--fetch`` asks for every report since June 2006 the first time (two requests,
no key), then only for what changed; after that the daily run does it too. It
exits 1 when a fetch fails, and still prints what's stored. Everything else
only reads. It describes and doesn't predict, and nothing here trades.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Sequence
from datetime import date

from quant_hub.console import safe_console
from quant_hub.core import build_core
from quant_hub.data.positioning import (
    COMMODITY,
    FEWEST,
    FINANCIAL,
    GROUPS,
    MARKETS,
    SPECULATORS,
    WINDOW,
    Market,
    Move,
    PositioningError,
)
from quant_hub.providers.cftc import CREDIT
from quant_hub.services.positioning import Board, Fetched, Row
from quant_hub.storage.bar_store import StorageError

COMMAND = "py -3.12 -m quant_hub.positioning"
EMPTY = ("No positioning reports stored. Fetch every report since June 2006, two requests, no "
         f"key: {COMMAND} --fetch")
REPORTS = {FINANCIAL: "financial markets", COMMODITY: "commodities"}
SHOWN = 5                    # refused rows named, at most


# ---------------------------------------------------------------- printing
def _day(d: date, year: bool = False) -> str:
    return f"{d:%a %b} {d.day}" + (f" {d.year}" if year else "")


def _points(x: float) -> str:
    """A share of open interest, in points of a percent. The minus is a plain
    hyphen: a console that can't show "−" prints "?", and the sign is the figure."""
    shown = round(100 * x, 1)
    return f"{shown:+.1f}" if shown else "0.0"


def _share(x: float) -> str:
    return f"{_points(x)}%"


def _signed(n: int) -> str:
    return f"{n:+,}"


def _top(x: float | None) -> str:
    return "—" if x is None else f"{x:.0%}"


def place(rank: float) -> int:
    """A percentile as a whole number from 1 to 100, rounded up: then the
    extremes are exactly the 1st to 5th and the 96th to 100th, but for a share
    that lands on 95% itself."""
    return max(1, math.ceil(round(100 * rank, 6)))


def _ordinal(n: int) -> str:
    ending = "th" if n % 100 in (11, 12, 13) else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{ending}"


def _rank(row: Row) -> str:
    if row.rank is None:
        return "—"
    return _ordinal(place(row.rank)) + ("*" if row.extreme else "")


def text_dates(board: Board) -> list[str]:
    """What days the positions are of, in one line unless the CFTC's two
    reports differ; then, when they're old, how to get newer ones."""
    said = {name: f"Positions of {_day(day, True)}, published {_day(published)}"
            for name, (day, published) in board.newest.items()}
    if len(said) == 2 and len(set(said.values())) == 1:
        lines = [next(iter(said.values())) + "."]
    else:
        lines = [f"{line} ({REPORTS[name]})." for name, line in said.items()]
        lines += [f"No {REPORTS[name]} stored: {COMMAND} --fetch"
                  for name in REPORTS if name not in said]
    if board.old:
        oldest = min(day for day, _published in board.newest.values())
        lines.append(f"The newest positions are from {_day(oldest, True)}: {COMMAND} --fetch")
    return lines


def text_extremes(board: Board) -> str:
    """How many are extreme, beside how many usually are."""
    count = len(board.extremes)
    line = (f"{count} of {board.ranked} markets {'is' if count == 1 else 'are'} at a three-year "
            "extreme (*).")
    if board.usual is not None:
        u = board.usual
        line += (f" A usual week has {u.middle}, and nine weeks in ten have {u.low} to "
                 f"{u.high}.")
    return line


def text_moves(board: Board) -> str:
    moved = [f"{r.market.name} {_points(r.move.bought)}" for r in board.biggest_moves]
    return f"Biggest moves in a week: {', '.join(moved)}." if moved else ""


def _line(cells: Sequence[str]) -> str:
    name, net, rank, week, other, top = cells
    return f"  {name:<30}{net:>9}{rank:>8}{week:>11}  {other:<32}{top:>10}".rstrip()


def text_board(board: Board | None) -> str:
    if board is None:
        return EMPTY
    lines = [*text_dates(board), text_extremes(board), text_moves(board), "",
             _line(("", "Spec-", "Three", "Bought", "", "Top four")),
             _line(("", "ulators", "years", "in a week", "The other side", "long/short"))]
    group = ""
    for row in board.rows:
        if row.market.group != group:
            group = row.market.group
            lines += ["", group]
        lines.append(_line((
            row.market.name, _share(row.report.shares[SPECULATORS]), _rank(row),
            "—" if row.move is None else _points(row.move.bought), _other(row),
            f"{_top(row.report.top_long)}/{_top(row.report.top_short)}")))
        if not row.current:
            lines.append(f"    not in the newest report; this is {_day(row.report.day, True)}")
        elif row.rank is None:
            lines.append(f"    {_few(row)}")
    return "\n".join([*lines, "", CREDIT])


def _other(row: Row) -> str:
    group = row.report.other_side()
    if group is None:
        return "—"
    return f"{GROUPS[row.market.report][group]} {_share(row.report.shares[group])}"


def _few(row: Row) -> str:
    return f"Needs {FEWEST} of the last {WINDOW} weeks; this market has {row.weeks}."


def text_market(market: Market, row: Row | None) -> str:
    """One market in full."""
    if row is None:
        return f"No report of {market.name} is stored. Fetch: {COMMAND} --fetch"
    r = row.report
    lines = [f"{market.name} ({market.code}), positions of {_day(r.day, True)}, published "
             f"{_day(r.published)}" + ("" if row.current else ", not in the newest report"),
             f"  {r.open_interest:,} contracts open, options counted",
             "",
             f"  {'':<24}{'Long':>12}{'Short':>12}{'Net':>12}{'Share':>9}"
             + (f"{'Longs, week':>14}{'Shorts, week':>14}" if row.moves else "")]
    for i, name in enumerate(GROUPS[market.report]):
        lines.append(
            f"  {name + (' (spec.)' if i == SPECULATORS else ''):<24}{r.longs[i]:>12,}"
            f"{r.shorts[i]:>12,}{_signed(r.nets[i]):>12}{_share(r.shares[i]):>9}"
            + (f"{_signed(row.moves[i].longs):>14}{_signed(row.moves[i].shorts):>14}"
               if row.moves else ""))
    name = market.speculators
    lines += ["", f"  Three years: {_place(name, row)}", f"  A week: {_week(name, row.move)}",
              f"  The other side: {_other(row)}",
              f"  The four largest net positions: {_top(r.top_long)} of open interest long, "
              f"{_top(r.top_short)} short",
              "", CREDIT]
    return "\n".join(lines)


def _place(name: str, row: Row) -> str:
    if row.rank is None:
        return f"— ({_few(row)})"
    return (f"the net share of {name.lower()} is at the {_ordinal(place(row.rank))} percentile of "
            f"{row.weeks} weeks" + (", an extreme" if row.extreme else ""))


def _week(name: str, m: Move | None) -> str:
    if m is None:
        return "— (no report from a week before)"
    return (f"since {_day(m.since)}, {name.lower()} went from {_share(m.share_then)} to "
            f"{_share(m.share_then + m.change)} of open interest: {_points(m.bought)} from "
            f"{'buying' if m.bought >= 0 else 'selling'}, {_points(m.drift)} from open interest "
            "changing")


def text_fetched(done: Sequence[Fetched]) -> list[str]:
    """What a fetch did: for the command, and the daily run's notes."""
    lines = []
    for f in done:
        what = f"positioning, {REPORTS[f.report]}"
        if f.failed:
            lines.append(f"{what}: {f.failed}. The stored reports stay.")
            continue
        lines.append(f"{what}: " + (f"{f.new:,} new, {f.revised:,} revised"
                                    if f.new or f.revised else "nothing new"))
        lines += [f"{what}: refused, {line}" for line in f.refused[:SHOWN]]
        if len(f.refused) > SHOWN:
            lines.append(f"{what}: refused {len(f.refused) - SHOWN:,} more")
    return lines


# -------------------------------------------------------------------- JSON
def json_row(row: Row) -> dict:
    """Shares are fractions of open interest; positions are contracts."""
    r, m, other = row.report, row.move, row.report.other_side()
    names = GROUPS[row.market.report]
    return {
        "market": row.market.name, "code": row.market.code, "group": row.market.group,
        "positions_of": str(r.day), "published": str(r.published),
        "in_newest_report": row.current, "open_interest_contracts": r.open_interest,
        "speculators": names[SPECULATORS], "net_share": r.shares[SPECULATORS],
        "three_year_percentile": row.rank, "weeks_in_window": row.weeks,
        "at_extreme": row.extreme,
        "week": None if m is None else {
            "since": str(m.since), "net_share_then": m.share_then,
            "bought_share": m.bought, "share_from_open_interest_changing": m.drift},
        "other_side": None if other is None else {"group": names[other],
                                                  "net_share": r.shares[other]},
        "top_four_long_share": r.top_long, "top_four_short_share": r.top_short,
        "groups": [{
            "group": name, "long_contracts": r.longs[i], "short_contracts": r.shorts[i],
            "spread_contracts": r.spreads[i], "net_contracts": r.nets[i],
            "net_share": r.shares[i],
            "week_longs_contracts": row.moves[i].longs if row.moves else None,
            "week_shorts_contracts": row.moves[i].shorts if row.moves else None}
            for i, name in enumerate(names)]}


def json_board(board: Board | None) -> dict:
    if board is None:
        return {"stored": False, "message": EMPTY, "markets": []}
    usual = board.usual
    return {
        "stored": True, "source": CREDIT,
        "newest": {name: {"positions_of": str(day), "published": str(published)}
                   for name, (day, published) in board.newest.items()},
        "over_ten_days_old": board.old,
        "extremes": {
            "count": len(board.extremes), "of_markets": board.ranked,
            "markets": [r.market.name for r in board.extremes],
            "usual_week": None if usual is None else {
                "median": usual.middle, "nine_in_ten_from": usual.low,
                "nine_in_ten_to": usual.high, "weeks_counted": usual.weeks}},
        "biggest_moves": [{"market": r.market.name, "bought_share": r.move.bought}
                          for r in board.biggest_moves],
        "markets": [json_row(r) for r in board.rows]}


# ----------------------------------------------------------------- the CLI
def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m quant_hub.positioning",
        description=f"Who is crowded in {len(MARKETS)} futures markets, from the CFTC.")
    parser.add_argument("--market", nargs="+", metavar="NAME",
                        help='one market in full, e.g. gold or "S&P 500"')
    parser.add_argument("--fetch", action="store_true",
                        help="ask the CFTC first: all of history once, then what changed")
    parser.add_argument("--json", action="store_true", help="JSON for an agent")
    return parser


def main(argv: list[str] | None = None) -> int:
    safe_console()
    args = _parser().parse_args(argv)
    core = build_core()
    failed = False
    try:
        if args.fetch:
            done = core.positioning.fetch()
            failed = any(f.failed for f in done)
            print("\n".join(text_fetched(done)), file=sys.stderr)
        if args.market:
            market, row = core.positioning.detail(" ".join(args.market))
            body = json_row(row) if row else {"market": market.name, "stored": False}
            text = text_market(market, row)
        else:
            board = core.positioning.board()
            body, text = json_board(board), text_board(board)
        print(json.dumps(body, indent=1, allow_nan=False) if args.json else text)
        return 1 if failed else 0
    except (PositioningError, StorageError) as exc:
        print(f"not done: {exc}", file=sys.stderr)
        return 1
    finally:
        core.shutdown()


if __name__ == "__main__":
    sys.exit(main())
