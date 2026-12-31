"""One short page of facts on a stock, before anyone forecasts it (D207).

    python -m quant_hub.look AAPL [--fetch] [--own-share 0.4] [--json]

Five blocks, always in this order, each fact with its date and source:

* **On file:** what the last 12 months' SEC filings hold that should be read
  first ("stop and read"), what else is worth knowing, how the share count
  changed, and how long the cash lasts.
* **No edge:** the idea record's own no-edge range for the stock's return
  over the market's in 63 sessions.
* **Its own moves:** how big they are, and what part of all its movement they
  make up, with a 95% range (``models/quick_look.py``).
* **Dated:** the next results, the move the options price for them, and the
  annual meeting.
* **Short interest.**

``--own-share`` sets a limit, and the page says whether the stock's own share
is above it, below it, or too close to say. Nothing keeps it.

It reads the store. ``--fetch`` first gets the closes, the filing index and
statements, and the short interest: about a minute and a half on Massive's
free plan. If part of that fails, the page still shows what's stored, stderr
says what failed, and it exits with 1.

It never says whether the idea is good. It names what it holds back, for after
you forecast. Nothing here trades.
"""

from __future__ import annotations

import argparse
import json
import sys
import textwrap
from datetime import date

from quant_hub.console import safe_console
from quant_hub.core import Core, build_core
from quant_hub.data.company_events import money
from quant_hub.data.desk import LEVELS
from quant_hub.data.ideas import HORIZON
from quant_hub.data.quick_look import (
    AHEAD,
    ALSO,
    STOP,
    Dilution,
    Hit,
    Kind,
    Missing,
    OnFile,
    Runway,
)
from quant_hub.data.types import PriceBasis
from quant_hub.models.ideas import BETA_SESSIONS
from quant_hub.models.quick_look import RECENT, against
from quant_hub.services.quick_look import QuickLook, QuickLookService, Results, Short
from quant_hub.storage.bar_store import StorageError

WIDTH = 80
LABEL = 18                              # where a labelled line's words start
GLUE = "\u00a0"                         # keeps a date on one line; a plain space when printed
AFTER = ("py -3.12 -m quant_hub.filing_compare {}", "py -3.12 -m quant_hub.news {}")
NOT_COVERED = "Not covered: court, regulatory, drug and contract dates"
SOURCES = {"massive": "Massive", "ibkr": "IBKR", "file": "imported files"}


# -------------------------------------------------------------------- words
def _day(d: date, today: date) -> str:
    """ "Jan 28", with the year unless it's in the last 12 months or the next six."""
    near = -366 <= (d - today).days < 180
    return f"{d:%b}{GLUE}{d.day}" + ("" if near else f",{GLUE}{d.year}")


def _signed(x: float) -> str:
    return f"{100 * x:+.1f}%"


def _amount(value: float, currency: str) -> str:
    return money(value) if currency == "USD" else f"{value:,.0f} {currency}"


def _line(text: str, label: str = "", indent: int = 2) -> str:
    """One line, wrapped under itself."""
    first = " " * indent + (f"{label:<{LABEL - indent}}" if label else "")
    return textwrap.fill(text, WIDTH, initial_indent=first, break_long_words=False,
                         break_on_hyphens=False,
                         subsequent_indent=" " * (LABEL if label else indent + 2))


def _kinds(kinds: tuple[Kind, ...], hits: tuple[Hit, ...]) -> str:
    seen = {h.kind.key for h in hits}
    return ", ".join(k.words for k in kinds if k.key not in seen)


# --------------------------------------------------------------------- text
def _hits(label: str, kinds: tuple[Kind, ...], hits: tuple[Hit, ...], view: QuickLook,
          unread: str) -> list[str]:
    out = []
    for hit in hits:
        newest = hit.filings[0]
        more = len(hit.filings) - 1
        out.append(_line(f"{hit.kind.words}: {newest.form}, "
                         f"{_day(date.fromisoformat(newest.filed), view.today)}"
                         + (f", and {more} more" if more else ""), label))
        out.append(" " * LABEL + newest.index_url(view.cik))
        label = " "
    rest = _kinds(kinds, hits)
    if unread:
        out.append(_line(f"can't say for the rest: {unread}" if hits else
                         f"can't say: {unread}", label))
    elif rest:
        out.append(_line(f"none: {rest}", label))
    return out


def _on_file(view: QuickLook) -> list[str]:
    found = view.on_file
    when = f", index of {_day(view.index_day, view.today)}" if view.index_day else ""
    out = [f"On file, last 12 months (SEC{when})"]
    if isinstance(found, OnFile):
        out += _hits("Stop and read", STOP, found.stop, view, found.unread)
        out += _hits("Also filed", ALSO, found.also, view, found.unread and "the same reason")
    else:
        out.append(_line(found.reason, "Filings"))
    s = view.shares
    if isinstance(s, Dilution):
        out.append(_line(f"{_signed(s.change)} in a year ({s.form}, "
                         f"{_day(s.filed, view.today)})",
                         "Diluted shares" if s.diluted else "Basic shares"))
    else:
        out.append(_line(s.reason, "Diluted shares"))
    out.append(_line(_cash(view.cash), "Cash"))
    return out


def _cash(cash: Runway | Missing) -> str:
    if isinstance(cash, Missing):
        return cash.reason
    if cash.months is None:
        return f"operations bring cash in ({cash.span})"
    held = "cash and short-term investments" if cash.investments else "cash alone"
    return (f"about {cash.months:.0f} months at the last year's pace: operations used "
            f"{_amount(-cash.flow, cash.currency)} ({cash.span}), and it has "
            f"{_amount(cash.cash, cash.currency)} in {held}")


def _no_edge(view: QuickLook) -> list[str]:
    out = [f"No edge, {HORIZON} sessions, over the market"]
    yard = view.no_edge
    if isinstance(yard, Missing):
        return [*out, _line(yard.reason)]
    out.append("  " + "".join(f"{f'{level:.0%}':>8}" for level in LEVELS))
    out.append("  " + "".join(f"{_signed(q):>8}" for q in yard.quantiles)
               + f"      beta {yard.beta:.2f}, give or take {1.96 * yard.beta_error:.2f}")
    return out


def _own(view: QuickLook, limit: float | None) -> list[str]:
    own, yard = view.own, view.no_edge
    if isinstance(own, Missing) or isinstance(yard, Missing):
        return ["Its own moves", _line(own.reason if isinstance(own, Missing) else yard.reason)]
    s = own.share
    out = [f"Its own moves: about {yard.usual:.0%} in {HORIZON} sessions",
           _line(f"{s.share:.0%} of all its movement, likely {100 * s.low:.0f} to {s.high:.0%}")]
    if limit is not None:
        out.append(_line(f"Your limit of {limit:.0%}: {against(s, limit)}"))
    if s.jumped:
        out.append(_line(f"One day made {s.jump:.0%} of its own movement: "
                         f"{_day(own.days[0], view.today)}. Find out what happened. After a "
                         "takeover bid, the no-edge range is far too wide."))
    else:
        out.append(_line(f"Its five biggest days made {s.biggest_share:.0%} of its own "
                         f"movement: {', '.join(_day(d, view.today) for d in own.days)}"))
    if s.quiet:
        out.append(_line(f"It has gone quiet: the last {RECENT} days' own moves were "
                         f"{s.recent:.0%} of the year's size. A takeover bid does that, and the "
                         "no-edge range is then far too wide."))
    if s.stale:
        out.append(_line(f"{s.unchanged} of {BETA_SESSIONS} days had no change in price: the own "
                         "share may read too high."))
    return out


def _dated(view: QuickLook) -> list[str]:
    out, r = [f"Dated, next {AHEAD.days} days"], view.results
    if isinstance(r, Missing):
        out.append(_line(r.reason, "Results"))
    else:
        label = ("about " if r.estimated else "") + _day(r.day, view.today)
        how = ("an estimate from last year's date" if r.estimated
               else "the date you typed on Earnings")
        late = ", which has passed" if r.day < view.today else ""
        out.append(_line(f"results, {r.session}: {how}{late}", label))
        out.append(_line(
            r.note if r.priced is None else
            f"options price ±{100 * r.priced:.1f}% for the reaction, one standard deviation, "
            f"from the chain of {_day(r.chain, view.today)}", " "))
    if view.meeting is not None:
        out.append(_line("annual meeting (proxy)", _day(view.meeting[0], view.today)))
    return [*out, f"  {NOT_COVERED}"]


def _short(view: QuickLook) -> str:
    short = view.short
    if isinstance(short, Missing):
        return _line(f"Short interest: {short.reason}", indent=0)
    r = short.report
    size = (f"{100 * short.share:.1f}% of shares" if short.share is not None else
            f"{r.shares:,.0f} shares (no current share count to set it against)"
            if r.shares is not None else "no count given")
    days = (f"{r.days_to_cover:.1f} days of trading to buy back" if r.days_to_cover is not None
            else "no days to cover given")
    return _line(f"Short: {size}, {days}, as of {_day(r.settled, view.today)} (FINRA)", indent=0)


def text(view: QuickLook, limit: float | None = None) -> str:
    """The page for reading."""
    c = view.close
    head = [f"{view.symbol} · {view.name}" if view.name else view.symbol]
    if isinstance(c, Missing):
        head.append(_line(c.reason, indent=0))
    else:
        basis = "" if c.basis is PriceBasis.ADJUSTED else ", dividends left out"
        head.append(f"{_price(c.price)} at the close of {c.day:%a %b} {c.day.day}, {c.day.year}   "
                    f"({SOURCES.get(c.prices, c.prices)}{basis})")
    after = [command.format(view.symbol) for command in AFTER]
    blocks = [head, _on_file(view), _no_edge(view), _own(view, limit), _dated(view),
              [_short(view)],
              [f"After you forecast: {after[0]}", *(" " * 20 + a for a in after[1:])]]
    return "\n\n".join("\n".join(b) for b in blocks).replace(GLUE, " ")


def _price(price: float) -> str:
    return f"${price:,.2f}" if price >= 1 else f"${price:.4f}"


# --------------------------------------------------------------------- JSON
def _fact(value: object, day: date | None, source: str, **more: object) -> dict:
    return {"status": "found", "value": value, "date": day.isoformat() if day else None,
            "source": source, **more}


def _missing(found: Missing) -> dict:
    return {"status": "missing", "value": None, "reason": found.reason}


def _json_kinds(kinds: tuple[Kind, ...], hits: tuple[Hit, ...], view: QuickLook,
                unread: str) -> dict:
    by_kind = {h.kind.key: h.filings for h in hits}
    out = {}
    for kind in kinds:
        filings = by_kind.get(kind.key, ())
        if filings:
            out[kind.key] = _fact([{"form": f.form, "items": f.items, "filed": f.filed,
                                    "url": f.index_url(view.cik)} for f in filings],
                                  view.index_day, "SEC filing index")
        elif unread:
            out[kind.key] = _missing(Missing(unread))
        else:
            out[kind.key] = {"status": "none", "value": [], "date": view.index_day.isoformat(),
                             "source": "SEC filing index"}
    return out


def _json_on_file(view: QuickLook) -> dict:
    found, s, c = view.on_file, view.shares, view.cash
    if isinstance(found, Missing):
        filed = {"stop_and_read": _missing(found), "also_filed": _missing(found)}
    else:
        filed = {"stop_and_read": _json_kinds(STOP, found.stop, view, found.unread),
                 "also_filed": _json_kinds(ALSO, found.also, view, found.unread)}
    filed["shares_change"] = _missing(s) if isinstance(s, Missing) else _fact(
        s.change, s.filed, f"{s.form}, {s.period.label}", shares=s.now, year_before=s.before,
        diluted=s.diluted)
    filed["months_of_cash"] = _missing(c) if isinstance(c, Missing) else _fact(
        c.months, c.through, "SEC statements", operating_cash_flow=c.flow, span=c.span,
        cash=c.cash, short_term_investments_counted=c.investments, currency=c.currency)
    return filed


def _json_own(view: QuickLook, limit: float | None) -> dict:
    own = view.own
    if isinstance(own, Missing):
        return _missing(own)
    s = own.share
    return _fact(s.share, own.through, _source(view), low=s.low, high=s.high,
                 limit=limit, against_limit=None if limit is None else against(s, limit),
                 biggest_days=[d.isoformat() for d in own.days],
                 biggest_days_share=s.biggest_share, biggest_day_share=s.jump,
                 one_day_made_most_of_it=s.jumped, recent_over_year=s.recent,
                 gone_quiet=s.quiet, unchanged_days=s.unchanged, rarely_trades=s.stale)


def _json_results(r: Results | Missing) -> dict:
    if isinstance(r, Missing):
        return _missing(r)
    return _fact(r.day.isoformat(), r.day, "estimated" if r.estimated else "typed on Earnings",
                 estimated=r.estimated, session=r.session, options_one_sd=r.priced,
                 options_chain=r.chain.isoformat() if r.chain else None, options_note=r.note)


def _json_short(short: Short | Missing) -> dict:
    if isinstance(short, Missing):
        return _missing(short)
    return _fact(short.report.days_to_cover, short.report.settled, "FINRA, from Massive",
                 shares=short.report.shares, share_of_outstanding=short.share, note=short.note)


def _source(view: QuickLook) -> str:
    return "" if isinstance(view.close, Missing) else view.close.prices


def to_dict(view: QuickLook, limit: float | None = None) -> dict:
    """The page for ``--json``. Shares and moves are fractions."""
    c, yard = view.close, view.no_edge
    return {
        "symbol": view.symbol, "name": view.name or None, "cik": view.cik,
        "asked_at": view.asked_at.isoformat(timespec="seconds"),
        "close": _missing(c) if isinstance(c, Missing) else _fact(
            c.price, c.day, c.prices, dividends_in=c.basis is PriceBasis.ADJUSTED),
        "on_file": _json_on_file(view),
        "no_edge": _missing(yard) if isinstance(yard, Missing) else _fact(
            dict(zip((f"{level:.0%}" for level in LEVELS), yard.quantiles, strict=True)),
            yard.through, _source(view), sessions=HORIZON, beta=yard.beta,
            beta_error=yard.beta_error, usual_move=yard.usual),
        "own_share": _json_own(view, limit),
        "dated": {"days_ahead": AHEAD.days, "results": _json_results(view.results),
                  "annual_meeting": None if view.meeting is None else _fact(
                      view.meeting[0].isoformat(), view.meeting[0], "proxy",
                      url=view.meeting[1].index_url(view.cik)),
                  "not_covered": ["court", "regulatory", "drug", "contract"]},
        "short_interest": _json_short(view.short),
        "after_you_forecast": [command.format(view.symbol) for command in AFTER],
        "fetch_problems": list(view.problems)}


# ------------------------------------------------------------------ the CLI
def _limit(written: str) -> float:
    """0.4, or 40%."""
    try:
        value = float(written[:-1]) / 100 if written.endswith("%") else float(written)
    except ValueError:
        value = -1.0
    if not 0 < value < 1:
        raise argparse.ArgumentTypeError("a share of its movement, between 0 and 1: 0.4, or 40%")
    return value


def service(core: Core) -> QuickLookService:
    """It isn't given the idea record (``services/quick_look.py``, Blind)."""
    return QuickLookService(core.market_service, core.fundamentals, core.corporate, core.earnings)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m quant_hub.look",
                                     description="One page of facts on a stock, before you "
                                                 "forecast it.")
    parser.add_argument("ticker", help="a stock, like AAPL")
    parser.add_argument("--fetch", action="store_true",
                        help="get the closes, filings, statements and short interest first")
    parser.add_argument("--own-share", type=_limit, metavar="SHARE",
                        help="your limit on the share of its movement that's its own, like 0.4")
    parser.add_argument("--json", action="store_true", help="JSON for an agent")
    args = parser.parse_args(argv)
    safe_console()
    core = build_core()
    try:
        look, problems = service(core), ()
        if args.fetch:
            print("Fetching: about a minute and a half on Massive's free plan", file=sys.stderr)
            problems = look.fetch(args.ticker, lambda step: print(f"  {step}", file=sys.stderr))
            print("  closes", file=sys.stderr)
        view = look.load(args.ticker, args.fetch, problems)
        print(json.dumps(to_dict(view, args.own_share), indent=1, allow_nan=False) if args.json
              else text(view, args.own_share))
        for problem in view.problems:
            print(f"not fetched: {problem}", file=sys.stderr)
        return 1 if view.problems else 0
    except (ValueError, StorageError) as exc:
        print(f"nothing to show: {exc}", file=sys.stderr)
        return 1
    finally:
        core.shutdown()


if __name__ == "__main__":
    sys.exit(main())
