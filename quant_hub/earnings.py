"""Read companies' results releases from the command line: for you, or for
an agent (ER, D167).

    python -m quant_hub.earnings MSFT AAPL [--releases 8] [--json]
    python -m quant_hub.earnings --watchlist [...]

The same figures as the Earnings page (Ctrl+K ER), from the store only:
each company's next release (estimated, or as typed on the page) and the
move the newest stored chain prices for it; the history of reactions
(the mean absolute move, the root mean square, the largest, the share up)
and priced against moved; and the last releases with their quarter, move,
move against SPY and priced move. ``--watchlist`` reads the Markets page's
symbols. What a company lacks is listed last, with the fetch that fills
it (the page's Fetch).

The priced move is what the options price for the reaction day, one
standard deviation of its log move; it isn't a forecast. Text is for
reading; ``--json`` is for an agent. Nothing is fetched or stored, and
nothing trades.
"""

from __future__ import annotations

import argparse
import json
import math
import sys

from quant_hub.console import safe_console
from quant_hub.core import build_core
from quant_hub.data.earnings import MIN_INTERVAL
from quant_hub.models.earnings_move import PricedMove
from quant_hub.services.company_events import identifiers
from quant_hub.services.earnings import EarningsView, ReleaseRow

DEFAULT_RELEASES = 8


def _pct(value: float | None, signed: bool = True) -> str:
    if value is None or not math.isfinite(value):
        return "—"
    return f"{value * 100:+.1f}%" if signed else f"{value * 100:.1f}%"


def _pm(value: float | None) -> str:
    return "—" if value is None else f"±{value * 100:.1f}%"


def priced_dict(priced: PricedMove | None) -> dict | None:
    if priced is None:
        return None
    first, second = priced.first, priced.second
    return {"status": priced.status, "note": priced.note, "reading": priced.method,
            "move": priced.move, "band": list(priced.band) if priced.band else None,
            "fill_shares": list(priced.fill_shares) if priced.fill_shares else None,
            "other_reading_move": priced.other_move, "shape": priced.shape,
            "ordinary_vol": priced.ordinary_vol,
            "release_variance": priced.estimate.release if priced.estimate else None,
            "straddle_move": first.straddle if first else None,
            "expiries": [e.expiry.isoformat() for e in (first, second) if e is not None],
            "sessions": [e.sessions for e in (first, second) if e is not None]}


def _row_dict(row: ReleaseRow) -> dict:
    q = row.quarter
    session = row.release.session
    return {"day": row.release.seen.isoformat(),
            "session": session.label if session else None,
            "reacting": row.release.reacting.isoformat() if row.release.reacting else None,
            "quarter": q.period.label if q and q.period else None,
            "revenue": q.revenue.value if q and q.revenue else None,
            "revenue_change": q.revenue_change if q else None,
            "eps_diluted": q.eps.value if q and q.eps else None,
            "eps_change": q.eps_change if q else None,
            "quarter_note": q.note if q else "",
            "move": row.reaction.move, "log_move": row.reaction.stock,
            "against_spy": row.reaction.against, "reaction_note": row.reaction.note,
            "priced": priced_dict(row.priced), "priced_note": row.note}


def to_dict(view: EarningsView, count: int = DEFAULT_RELEASES) -> dict:
    """One company's view for ``--json``."""
    h, pm, nxt = view.history, view.priced_against_moved, view.next
    return {
        "company": view.company, "name": view.name, "cik": view.cik,
        "today": view.today.isoformat(),
        "next": None if nxt is None else {
            "day": nxt.release.day.isoformat(), "estimated": nxt.release.estimated,
            "session": nxt.release.label, "reacting": nxt.release.reacting.isoformat(),
            "first_expiry_from": nxt.release.earliest.isoformat(),
            "priced": priced_dict(nxt.priced), "note": nxt.note,
            "chain": nxt.snapshot.at.isoformat() if nxt.snapshot else None,
            "ex_dividend": nxt.ex_dividend.isoformat() if nxt.ex_dividend else None},
        "history": None if h is None else {
            "releases": h.count, "mean_absolute_log_move": h.mean_absolute, "rms": h.rms,
            "largest": h.largest.move, "largest_day": h.largest.release.seen.isoformat(),
            "up_share": h.up_share, "left_out": h.left_out,
            "rms_interval": list(h.interval)},
        "priced_against_moved": None if pm is None else {
            "releases": pm.count, "priced": pm.priced, "moved": pm.moved,
            "interval": list(pm.interval)},
        "releases": [_row_dict(r) for r in view.rows[:count]],
        "closes": view.closes_note, "gaps": list(view.gaps)}


def text(view: EarningsView, count: int = DEFAULT_RELEASES) -> str:
    """One company's view for reading."""
    out = [f"{view.company} · {view.name}"]
    nxt = view.next
    if nxt is None:
        out.append("  Next release: none estimated (no results release a year back)")
    else:
        r = nxt.release
        out.append(f"  Next release: {r.day:%a %Y-%m-%d}, {r.label}"
                   + (" (estimated)" if r.estimated else " (as typed)")
                   + f"; {r.reacting:%a %b} {r.reacting.day} reacts")
        p = nxt.priced
        if p is not None and p.move is not None:
            band = (f", quotes' band {p.band[0] * 100:.1f}–{p.band[1] * 100:.1f}%"
                    if p.band else "")
            out.append(f"  Priced: {_pm(p.move)} for the reaction day ({p.method} reading"
                       f"{band})")
            shares = p.fill_shares
            if shares is not None and None not in shares:
                out.append(f"    The fill: {shares[0] * 100:.0f}% and {shares[1] * 100:.0f}% of "
                           "the two expiries' variance is past the last quotes")
            if p.other_move is not None:
                out.append(f"    The other reading: {_pm(p.other_move)}"
                           + (f". {p.shape}" if p.shape else ""))
            if p.first is not None and p.first.straddle is not None:
                out.append(f"    The straddle: {_pm(p.first.straddle)} to "
                           f"{p.first.expiry:%b} {p.first.expiry.day}, ordinary days included")
        for note in (p.note if p is not None else "", nxt.note):
            if note:
                out.append(f"  {note}")
    h, pm = view.history, view.priced_against_moved
    if h is not None:
        out.append(f"  History: {h.count} releases · mean absolute "
                   f"{_pct(math.expm1(h.mean_absolute), signed=False)} · root mean square "
                   f"{_pm(h.rms)} · largest {_pct(h.largest.move)} "
                   f"({h.largest.release.seen:%Y-%m-%d}) · up {h.up_share * 100:.0f}%")
    if pm is not None:
        low, high = pm.interval
        sure = (f"the moved figure within ×{low:.2f}–{high:.2f} of the truth 90% of the time"
                if pm.count >= MIN_INTERVAL else "too few to say")
        out.append(f"  Priced against moved ({pm.count}): {_pm(pm.priced)} against "
                   f"{_pm(pm.moved)} ({sure})")
    if view.rows:
        out.append(f"  Last {min(count, len(view.rows))} releases:")
        for row in view.rows[:count]:
            q = row.quarter
            quarter = q.period.label if q and q.period else "—"
            session = row.release.session.label if row.release.session else "—"
            out.append(f"    {row.release.seen:%Y-%m-%d}  {session:<18} {quarter:<10} "
                       f"move {_pct(row.reaction.move):>7}  vs SPY "
                       f"{_pct(row.reaction.against):>7}  priced "
                       f"{_pm(row.priced.move) if row.priced is not None else '—':>6}")
    if view.gaps:
        out.append("  Not stored:")
        out += [f"    {gap}" for gap in view.gaps]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m quant_hub.earnings",
                                     description="Companies' results releases from the store.")
    parser.add_argument("companies", nargs="*", help="tickers or CIKs, e.g. MSFT AAPL")
    parser.add_argument("--watchlist", action="store_true",
                        help="the Markets page's symbols instead")
    parser.add_argument("--releases", type=int, default=DEFAULT_RELEASES,
                        help=f"how many past releases to list (default {DEFAULT_RELEASES})")
    parser.add_argument("--json", action="store_true", help="JSON for an agent")
    args = parser.parse_args(argv)
    safe_console()
    core = build_core()
    try:
        names = (identifiers(" ".join(core.state_store.load("markets").get("symbols") or []))
                 if args.watchlist else identifiers(" ".join(args.companies)))
        if not names:
            raise ValueError("the Markets watchlist is empty: add symbols on Markets"
                             if args.watchlist else "enter a ticker or CIK")
        views = [core.earnings.load(name) for name in names]
        if args.json:
            print(json.dumps([to_dict(v, args.releases) for v in views], indent=1))
        else:
            print("\n\n".join(text(v, args.releases) for v in views))
        return 0
    except ValueError as exc:
        print(f"nothing to show: {exc}", file=sys.stderr)
        return 1
    finally:
        core.shutdown()


if __name__ == "__main__":
    sys.exit(main())
