"""Read who owns a company from the command line: for you, or for an agent
(HDS, D174).

    python -m quant_hub.holders MSFT [--quarter 2026-06-30] [--top 25] [--json]

The Holders page's figures (Ctrl+K HDS), from the store only: the
quarter's holders, institutional share, sole-discretion share, price and
how complete the quarter is; the largest holders with their change from
the quarter before; how many of each kind; and the quarters' holders and
institutional share. What's missing is said last, with the fetch that
fills it (the page's Fetch holders).

Text is for reading; ``--json`` is for an agent. ``--top`` limits the
holders listed in both (0 lists them all). Nothing is fetched or stored,
and nothing trades.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date

from quant_hub.console import safe_console
from quant_hub.core import build_core
from quant_hub.data.holders import (
    ADDED,
    NEW,
    NOT_YET_FILED,
    REPORTED_BY_ANOTHER,
    SOLD_OUT,
    TRIMMED,
    UNCHANGED,
    Figures,
)
from quant_hub.services.holders import CompanyHolders, Holder

KINDS = (NEW, ADDED, TRIMMED, UNCHANGED, SOLD_OUT, NOT_YET_FILED, REPORTED_BY_ANOTHER)
DEFAULT_TOP = 25


def _figures(f: Figures) -> dict:
    return {"period": f.period.isoformat(), "holders": f.holders, "shares": f.shares,
            "shares_sole": f.shares_sole, "puts": f.puts, "calls": f.calls,
            "outstanding": None if f.outstanding is None else f.outstanding.shares,
            "outstanding_as_of": None if f.outstanding is None
            else f.outstanding.as_of.isoformat(),
            "institutional": f.institutional, "sole": f.sole,
            "no_outstanding": f.no_count or None}


def _holder(h: Holder) -> dict:
    return {"cik": h.cik, "manager": h.manager, "accession": h.accession, "shares": h.shares,
            "shares_sole": h.shares_sole, "puts": h.puts, "calls": h.calls,
            "filed_value": h.filed_value, "value": h.value,
            "share_outstanding": h.share_outstanding, "kind": h.change.kind,
            "before": h.change.before, "change": h.change.delta, "change_pct": h.change.pct}


def to_dict(view: CompanyHolders, top: int = DEFAULT_TOP) -> dict:
    """The holders for ``--json``: the ``top`` largest (all when 0)."""
    listed = view.holders if top == 0 else view.holders[:top]
    return {"ticker": view.ticker, "cusips": list(view.cusips),
            "period": view.period.isoformat(), "previous": view.previous.isoformat(),
            "periods": [p.isoformat() for p in view.periods],
            "price": None if view.price is None else {
                "value": view.price.value, "source": view.price.source,
                "filled_in": view.price.filled_in, "note": view.price.note},
            "split_factor": view.split_factor,
            "figures": _figures(view.figures),
            "compared": view.compared,
            "filed": {"filed": view.completeness.filed, "of": view.completeness.of},
            "kinds": {k: view.count(k) for k in KINDS},
            "holders_listed": len(listed), "holders_total": len(view.holders),
            "holders": [_holder(h) for h in listed],
            "quarters": [{**_figures(q.figures), "source": q.source, "own_window": q.own_window}
                         for q in view.quarters],
            "notes": [n for n in view.note.split("; ") if n]}


def _pct(value: float | None, digits: int = 1) -> str:
    return "—" if value is None else f"{value:.{digits}%}"


def _money(value: float | None) -> str:
    if value is None:
        return "—"
    for unit, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M")):
        if abs(value) >= unit:
            return f"${value / unit:,.2f}{suffix}"
    return f"${value:,.0f}"


def _quarter(period: date) -> str:
    return f"Q{(period.month - 1) // 3 + 1} {period.year}"


def text(view: CompanyHolders, top: int = DEFAULT_TOP) -> str:
    """The holders for reading."""
    f = view.figures
    price = ("no price: no close stored and too few filers" if view.price is None
             else f"${view.price.value:,.2f}, "
             + ("the median filer's, filled in" if view.price.filled_in else view.price.note))
    out = [f"Holders of {view.ticker}, {_quarter(view.period)} (13F filings; CUSIP "
           f"{', '.join(view.cusips)})", "",
           f"  holders {f.holders:,} · shares {f.shares:,.0f} · institutional "
           f"{_pct(f.institutional)} · sole discretion {_pct(f.sole)}",
           f"  price {price}"]
    if view.compared:
        out += [f"  filed: {view.completeness.filed:,} of last quarter's "
                f"{view.completeness.of:,} holders",
                "  " + " · ".join(f"{view.count(k):,} {k}" for k in KINDS)]
    if view.split_factor != 1:
        out.append(f"  last quarter's shares times {view.split_factor:g} for the splits between")
    listed = view.holders if top == 0 else view.holders[:top]
    out += ["", f"The largest holders ({len(listed):,} of {len(view.holders):,}, by value)"]
    width = max([len(h.manager) for h in listed] + [7])
    width = min(width, 40)
    for h in listed:
        change = ("new" if h.change.kind == NEW else
                  "—" if h.change.pct is None else f"{h.change.pct:+.1%}")
        out.append(f"  {h.manager[:width]:<{width}}  {h.shares:>15,.0f}  {_money(h.value):>9}  "
                   f"{_pct(h.share_outstanding, 2):>6}  {change:>8}  {h.change.kind}")
    out += ["", "Over the quarters (holders, institutional share, from)"]
    for q in view.quarters:
        source = "late filings only" if not q.own_window else (
            "each holder" if q.source == "holders" else "the totals")
        out.append(f"  {_quarter(q.figures.period)}  {q.figures.holders:>7,}  "
                   f"{_pct(q.figures.institutional):>7}  {source}")
    notes = [n for n in view.note.split("; ") if n]
    if notes:
        out += ["", "Not stored"] + [f"  {n}" for n in notes]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m quant_hub.holders",
                                     description="A company's 13F holders from the store.")
    parser.add_argument("ticker", help="a ticker, e.g. MSFT")
    parser.add_argument("--quarter", type=date.fromisoformat, default=None,
                        help="a quarter's last day, e.g. 2026-06-30 (default: the newest)")
    parser.add_argument("--top", type=int, default=DEFAULT_TOP,
                        help=f"holders listed, largest first (default {DEFAULT_TOP}; 0: all)")
    parser.add_argument("--json", action="store_true", help="JSON for an agent")
    args = parser.parse_args(argv)
    if args.top < 0:
        parser.error("--top is 0 or more")
    safe_console()
    core = build_core()
    try:
        view = core.holders.view(args.ticker, args.quarter)
        print(json.dumps(to_dict(view, args.top), indent=1) if args.json
              else text(view, args.top))
        return 0
    except ValueError as exc:
        print(f"nothing to show: {exc}", file=sys.stderr)
        return 1
    finally:
        core.shutdown()


if __name__ == "__main__":
    sys.exit(main())
