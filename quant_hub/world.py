"""Read what moved around the world from the command line: for you, or for an
agent (WEI, GLCO, D179).

    python -m quant_hub.world [--view indices|commodities] [--session 2026-12-22] [--json]

The World page's board (Ctrl+K WEI, GLCO), from the store only: each
fund's close, its change over a day, a week, a month and the year to date
with distributions counted, and where it sits in its 52-week range. Each
row is a US-listed fund standing in for a country or a commodity, in
dollars. What's missing is said last, with what fills it.

Text is for reading; ``--json`` is for an agent, with changes, positions
and fees as fractions. Nothing is fetched or stored, and nothing trades.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date

from quant_hub.console import safe_console
from quant_hub.core import build_core
from quant_hub.data.world import HORIZONS, THIN_TRADES, VIEWS, Move, caveats, funds_in
from quant_hub.services.world import WorldRow, WorldView

CHOICES = {name.lower(): name for name in VIEWS}


def _thin(r: WorldRow) -> bool:
    return r.row is not None and r.row.trades is not None and r.row.trades < THIN_TRADES


def _move(m: Move) -> dict:
    return {"from": m.anchor.isoformat(), "from_close": m.close, "change": m.pct,
            "price_change": m.price, "paid_out": None if m.pct is None else m.paid,
            "cash_per_share": None if m.pct is None else m.cash,
            "split_factor": m.split, "why_none": m.why}


def _row(r: WorldRow) -> dict:
    p, f = r.position, r.fund
    return {"ticker": f.ticker, "name": f.name, "group": f.group, "fund": f.title,
            "holds": f.holds, "kind": f.kind, "stands_for": f.stands_for,
            "currency_of_holdings": f.currency, "fee_per_year": f.fee,
            "caveats": [*caveats(f), *([f.note] if f.note else [])],
            "close_usd": None if r.row is None else r.row.close,
            "trades": None if r.row is None else r.row.trades, "thin": _thin(r),
            "changes": {h: _move(m) for h, m in r.moves.items()},
            "position_52w": p.value, "position_why_none": r.why,
            "high_52w": p.high, "high_day": None if p.high_day is None else p.high_day.isoformat(),
            "low_52w": p.low, "low_day": None if p.low_day is None else p.low_day.isoformat(),
            "distributions_known_through": None if r.paid_through is None
            else r.paid_through.isoformat()}


def _views(view: WorldView, which: str | None) -> dict[str, list[WorldRow]]:
    by = {r.ticker: r for r in view.rows}
    return {name: [by[f.ticker] for f in funds_in(name)]
            for name in VIEWS if which in (None, name)}


def missing(view: WorldView) -> list[str]:
    """What the board can't show, with what fills it, for reading."""
    out = [view.note] if view.note else []
    out += sorted({m.why for r in view.rows for m in r.moves.values()
                   if m.why.startswith("Needs the session")})
    return out + ([f"52-week: {view.year_why}"] if view.year_why else [])


def to_dict(view: WorldView, which: str | None = None) -> dict:
    """The board for ``--json``."""
    return {"session": view.day.isoformat(), "currency": "USD",
            "anchors": {h: {"session": a.day.isoformat(), "sessions_covered": a.sessions,
                            "stored": a.stored} for h, a in view.anchors.items()},
            "views": {name.lower(): [_row(r) for r in rows]
                      for name, rows in _views(view, which).items()},
            "missing": missing(view)}


def _pct(value: float | None) -> str:
    return "—" if value is None else f"{value:+.2%}"


def text(view: WorldView, which: str | None = None) -> str:
    """The board for reading."""
    out = [f"World, close of {view.day:%a} {view.day} (US-listed funds, in dollars"
           + (")" if view.note else ", distributions counted)")]
    for name, rows in _views(view, which).items():
        out += ["", f"{name:<28}{'fund':<6}{'last':>10}"
                    + "".join(f"{h.lower():>10}" for h in HORIZONS) + f"{'52-week':>9}"]
        group = ""
        for r in rows:
            if r.fund.group != group:
                group = r.fund.group
                out.append(group)
            last = "—" if r.row is None else f"{r.row.close:,.2f}"
            place = "—" if r.position.value is None else f"{r.position.value:.0%}"
            out.append(f"  {r.fund.name:<26}{r.ticker:<6}{last:>10}"
                       + "".join(f"{_pct(r.moves[h].pct):>10}" for h in HORIZONS)
                       + f"{place:>9}" + ("  thin" if _thin(r) else ""))
    notes = missing(view)
    if notes:
        out += ["", "Not stored"] + [f"  {n}" for n in notes]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m quant_hub.world",
        description="Countries, regions and commodities through US-listed funds, from the store.")
    parser.add_argument("--view", choices=list(CHOICES), default=None,
                        help="one of the page's views (default: both)")
    parser.add_argument("--session", type=date.fromisoformat, default=None,
                        help="a stored session, e.g. 2026-12-22 (default: the latest)")
    parser.add_argument("--json", action="store_true", help="JSON for an agent")
    args = parser.parse_args(argv)
    which = None if args.view is None else CHOICES[args.view]
    safe_console()
    core = build_core()
    try:
        view = core.world.view(args.session)
        print(json.dumps(to_dict(view, which), indent=1) if args.json else text(view, which))
        return 0
    except ValueError as exc:
        print(f"nothing to show: {exc}", file=sys.stderr)
        return 1
    finally:
        core.shutdown()


if __name__ == "__main__":
    sys.exit(main())
