"""Your alerts from the command line (AL, D184, D187).

    python -m quant_hub.alerts list   [--all] [--json]
    python -m quant_hub.alerts check
    python -m quant_hub.alerts add    "MSFT close <= 400" --why "..." [--plan "..."]
                                      [--until YYYY-MM-DD] [--if-met record|wait]
                                      [--replaces ID]
    python -m quant_hub.alerts answer ID acted|kept|dropped [--why "..."]
    python -m quant_hub.alerts end    ID

* ``list``: every alert that's on, met first, then not checked, then
  watching, with how far the price is from each level; ``--all`` adds the
  ended ones. It only reads, and needs no network.
* ``check``: fetches what's missing and checks (``services/alerts.py``), as
  the daily run does first. It exits 1 when something couldn't be checked.
* ``add``: sets one, with your reason. The conditions
  (``data/alerts.py``): ``"MSFT close <= 400"``, ``"AAPL touch >= 300"``,
  ``"SPY day <= -3%"``, ``"MSFT date 2027-03-15"``. When the price is beyond
  the level already, it asks for ``--if-met``: ``record`` keeps it as met
  now, ``wait`` waits for the price to come back first. ``--replaces`` ends
  the alert whose level this changes, and keeps both.
* ``answer``: what you did about a met one: you ``acted``, you ``kept`` the
  position (``--why`` is needed), or it no longer mattered (``dropped``).
* ``end``: stops watching one.

An alert tells you what happened. None says buy or sell, and nothing trades.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import date, datetime

from quant_hub.console import safe_console
from quant_hub.core import build_core
from quant_hub.data.alerts import ANSWERS, DATE, EXPIRED, Alert, first_session, price
from quant_hub.services import desk_report
from quant_hub.services.alerts import (
    RECORD,
    WAIT,
    AlertView,
    AlreadyMet,
    Checked,
    met_line,
    missed_lines,
)
from quant_hub.storage.bar_store import StorageError

_logger = logging.getLogger(__name__)


def unjudged(alert: Alert) -> str:
    """That an alert reached its end date with sessions it couldn't be judged
    in, and why, else ""."""
    return f", and not every session was checked: {alert.problem}" if (
        alert.ended == EXPIRED and alert.problem) else ""


def text_alert(view: AlertView) -> list[str]:
    """One alert as ``list`` shows it: what happened or how far it is, then
    your own words."""
    alert, condition = view.alert, view.alert.condition
    head = f"  #{alert.id:<3} {condition.text}"
    if alert.state == "ended":
        lines = [f"{head}: ended {alert.ended_at:%Y-%m-%d} ({alert.ended}){unjudged(alert)}"]
        lines += [f"       met {e.day}, {e.answer or 'not answered'}"
                  + (f": {e.answer_why}" if e.answer_why else "") for e in view.events]
    elif condition.kind == DATE:
        lines = [head]
    else:
        parts = []
        if view.close is not None:
            parts.append(f"last close {price(view.close)} on {view.close_day}")
        if view.distance is not None and not view.unanswered:
            moved = abs(view.level / condition.level - 1.0) > 1e-9        # a split since
            parts.append("the level" + (f", now {price(view.level)}," if moved else "")
                         + f" is {abs(view.distance):.1%} "
                         + ("below it" if view.distance < 0 else "above it"))
        if alert.progress.waiting:
            parts.append("waiting for the price to come back first")
        if alert.progress.checked is None and not view.missed:
            parts.append(f"first checked on {first_session(condition.kind, alert.set_at)}")
        lines = [head + (": " + "; ".join(parts) if parts else "")]
    if alert.state != "ended":
        lines += [f"       {met_line(alert, e).split(' ', 2)[2]}" for e in view.unanswered]
    lines.append(f"       why: {alert.why}")
    lines += [f"       plan: {alert.plan}"] if alert.plan else []
    lines += [f"       until {alert.until}"] if alert.until and alert.state != "ended" else []
    lines += [f"       replaces #{alert.replaces}"] if alert.replaces is not None else []
    return lines


def text_list(views: list[AlertView]) -> str:
    if not views:
        return ('no alerts: set one with py -3.12 -m quant_hub.alerts add "MSFT close <= 400" '
                '--why "your reason"')
    lines = []
    for status, title in (("met", "met, and waiting for your answer"),
                          ("not checked", "not checked"), ("watching", "watching"),
                          ("ended", "ended")):
        group = [v for v in views if v.status == status]
        if group:
            lines += [f"{title}:"] + [line for v in group for line in text_alert(v)]
    missed = missed_lines(views)
    if missed:
        lines += [f"  ! {line}" for line in missed]
        lines.append("  py -3.12 -m quant_hub.alerts check fetches what's missing and checks")
    if any(v.status == "met" for v in views):
        lines.append("  answer with py -3.12 -m quant_hub.alerts answer ID acted|kept|dropped")
    return "\n".join(lines)


def run_lines(checked: Checked) -> tuple[list[str], list[str]]:
    """What a check has to say, and what went wrong: the daily run keeps the
    first in its notes and the second in its problems. What isn't checked is
    said in the notes, since ``desk status`` works that out itself."""
    said = [met_line(alert, event) for alert, event in checked.met]
    said += [f"alert #{a.id} ended: {a.condition.text}: its end date, {a.until}, has passed"
             f"{unjudged(a)}"
             for a in checked.ended]
    said += missed_lines(checked.views)
    said += [f"alerts: {note}" for note in checked.notes]
    watching = sum(v.status == "watching" for v in checked.views)
    if watching:
        said.append(f"alerts: {watching} watching")
    return said, [f"alerts: {problem}" for problem in checked.problems]


def daily(core) -> tuple[list[str], list[str]]:
    """The daily run's first step (``snapshot.py``): check, print what's
    found, and show a notification of what's met. Returns the run's notes
    and problems, and never raises, so the rest of the run goes ahead."""
    alerts, notifier = getattr(core, "alerts", None), getattr(core, "notifier", None)
    if alerts is None:
        return [], []
    said: list[str] = []
    try:
        checked = alerts.check(say=print)
        said, problems = run_lines(checked)
    except Exception as exc:
        _logger.exception("alerts: not checked")
        problems = [f"alerts not checked: {exc}"]
    else:
        try:
            said += alerts.notify(checked, notifier) if notifier is not None else []
        except Exception as exc:
            _logger.exception("alerts: no notification")
            problems.append(f"alerts: no notification: {exc}")
    for line in said:
        print(line)
    for line in problems:
        print(line, file=sys.stderr)
    return said, problems


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m quant_hub.alerts",
                                     description="Your own levels, checked every day.")
    commands = parser.add_subparsers(dest="command", required=True)
    sub = commands.add_parser("list", help="every alert that's on, met first")
    sub.add_argument("--all", action="store_true", help="the ended ones too")
    sub.add_argument("--json", action="store_true", help="JSON for an agent")
    commands.add_parser("check", help="fetch what's missing, and check")
    sub = commands.add_parser("add", help="set one")
    sub.add_argument("condition", help='e.g. "MSFT close <= 400", "SPY day <= -3%%"')
    sub.add_argument("--why", required=True, help="your reason, shown when it's met")
    sub.add_argument("--plan", default="", help="what you plan to do then")
    sub.add_argument("--until", type=date.fromisoformat, metavar="YYYY-MM-DD",
                     help="the last day it can be met")
    sub.add_argument("--if-met", default="", choices=(RECORD, WAIT),
                     help="when the price is beyond the level already: record it as met now, or "
                          "wait for the price to come back first")
    sub.add_argument("--replaces", type=int, metavar="ID", help="the alert whose level this changes")
    sub = commands.add_parser("answer", help="say what you did about a met one")
    sub.add_argument("id", type=int)
    sub.add_argument("answer", choices=ANSWERS)
    sub.add_argument("--why", default="", help="why; needed for kept")
    sub = commands.add_parser("end", help="stop watching one")
    sub.add_argument("id", type=int)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    safe_console()
    core = build_core()
    try:
        alerts = core.alerts
        if args.command == "list":
            views = alerts.board(ended=args.all)
            print(json.dumps(desk_report.alerts(views, datetime.now()), indent=1, allow_nan=False)
                  if args.json else text_list(views))
        elif args.command == "check":
            checked = alerts.check(say=print)
            said, problems = run_lines(checked)
            print("\n".join(said) if said else "nothing to check")
            for line in problems:
                print(line, file=sys.stderr)
            return 1 if problems or checked.missed else 0
        elif args.command == "add":
            alert = alerts.add(args.condition, args.why, args.plan, args.until, args.if_met,
                               args.replaces, say=print)
            print(f"alert #{alert.id} set: {alert.condition.words}")
            (view,) = [v for v in alerts.board() if v.alert.id == alert.id]
            print("\n".join(text_alert(view)))
        elif args.command == "answer":
            count = alerts.answer(args.id, args.answer, args.why)
            print(f"alert #{args.id}: {args.answer}"
                  + (f", for {count} days" if count > 1 else ""))
            if any(v.alert.id == args.id for v in alerts.board()):
                print(f"  still watching: py -3.12 -m quant_hub.alerts end {args.id} stops it")
        else:
            print(f"alert #{alerts.end(args.id).id} ended")
        return 0
    except AlreadyMet as exc:
        print(f"not set: {exc}. Add --if-met record to keep it as met now, or --if-met wait to "
              "wait for the price to come back first", file=sys.stderr)
        return 1
    except (ValueError, StorageError) as exc:
        print(f"{'not set' if args.command == 'add' else 'nothing done'}: {exc}", file=sys.stderr)
        return 1
    finally:
        core.shutdown()


if __name__ == "__main__":
    sys.exit(main())
