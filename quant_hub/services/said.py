"""What you've said about a stock (NOTE, D192;
``docs/godel-last-design.md``, section 2): your alerts on it and the
decisions about it, newest first, for Description's card.

It reads what's kept and changes nothing. Each entry has its day, where it
came from, your words, and how it stands now.

- **An alert** on the ticker, ended ones too, with your answer.
- **A decision** that trades the ticker (or an option on it), or makes a
  claim on it, with its author. One about the whole book isn't here.

**The same stock** is the one Ctrl+K would find (``data/names.as_ticker``),
so a share class is one stock whether it's written with a dot, a dash or
neither, and a warrant is in either spelling. A company that changed its ticker is two: what you said under the
old one shows under the old one.

**The times** are as each was kept: New York's for an alert, this
computer's for a decision. So two made within the same hour can be out of
order.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime

from quant_hub.data.alerts import ACTED, DROPPED, ENDED, KEPT, WATCHING, Event
from quant_hub.data.desk import Claim, Decision, resolves_on
from quant_hub.data.names import as_ticker
from quant_hub.importers.positions_csv import parse_option_symbol
from quant_hub.services.alerts import AlertView, how_it_ended, what_happened
from quant_hub.storage.desk_store import SnapshotSummary

ALERTS, DESK = "Alerts", "Desk"           # where an entry is kept: its page


@dataclass(frozen=True)
class Said:
    """One thing you said, or an agent did."""

    at: datetime
    source: str                    # the page that keeps it: ALERTS or DESK
    what: str
    words: str                     # as written
    now: str                       # how it stands
    more: str = ""                 # what the card has no room for


def about(ticker: str, alerts: Iterable[AlertView],
          decisions: Iterable[tuple[Decision, SnapshotSummary | None]],
          today: date) -> tuple[Said, ...]:
    """Everything said about ``ticker``, newest first (module docstring)."""
    wanted = as_ticker(ticker)
    if not wanted:
        return ()
    alerts = list(alerts)
    found = [_alert(v, alerts) for v in alerts
             if as_ticker(v.alert.condition.ticker) == wanted]
    for decision, snapshot in decisions:
        trades = [(s, units) for s, units in decision.trades if as_ticker(_stock(s)) == wanted]
        claims = [c for c in decision.expects
                  if as_ticker(c.target.rpartition(".")[0]) == wanted]
        if trades or claims:
            found.append(_decision(decision, snapshot, trades, claims, today))
    return tuple(sorted(found, key=lambda said: said.at, reverse=True))


def _stock(symbol: str) -> str:
    """The stock a trade's symbol is about: an option's underlying."""
    option = parse_option_symbol(symbol)
    return symbol if option is None else option.underlying


# ------------------------------------------------------------------ alerts
def _alert(view: AlertView, alerts: Sequence[AlertView]) -> Said:
    alert = view.alert
    more = [f"Set {alert.set_at:%Y-%m-%d %H:%M} New York"]
    if alert.plan:
        more.append(f"Your plan: {alert.plan}")
    more += [f"{e.day}: {what_happened(alert, e, dated=False)}"
             + (f". You: {_answer(e)}" if e.answer else "") for e in view.events]
    now = _stands(view, alerts)
    if view.status == ENDED and not view.events:     # as in Alerts' table: the rest on hover
        now, _, rest = now.partition("; ")
        more += [rest[0].upper() + rest[1:]] if rest else []
    return Said(alert.set_at, ALERTS, f"Alert #{alert.id}: {alert.condition.words}", alert.why,
                now, "\n".join(more))


def _stands(view: AlertView, alerts: Sequence[AlertView]) -> str:
    """How an alert stands: its status while it's on, and your last answer."""
    answered = [e for e in view.events if e.answer]
    last = max(answered, key=lambda e: e.day) if answered else None
    if view.status != ENDED:
        status = "met, waits for your answer" if view.unanswered else view.status
        return status + (f"; {last.day}, you {_answer(last)}" if last and view.status == WATCHING
                         else "")
    if last is not None:
        return f"met {last.day}; you {_answer(last)}"
    return how_it_ended(view, alerts)


def _answer(event: Event) -> str:
    """Your answer, with your line."""
    did = {ACTED: "acted", KEPT: "kept it", DROPPED: "dropped it"}[event.answer]
    return did + (f": {event.answer_why}" if event.answer_why else "")


# --------------------------------------------------------------- decisions
def _decision(decision: Decision, snapshot: SnapshotSummary | None,
              trades: Sequence[tuple[str, float]], claims: Sequence[Claim],
              today: date) -> Said:
    did = ", ".join(f"{symbol} {units:+g}" for symbol, units in trades) or "no trade in it"
    more = [f"Recorded {decision.made_at:%Y-%m-%d %H:%M}"
            + (f" on snapshot #{snapshot.id}, as of {snapshot.as_of}" if snapshot else "")]
    more += [_claim(c, snapshot) for c in claims]
    return Said(decision.made_at, DESK, f"Decision by {decision.author}: {did}",
                decision.rationale, _resolves(claims, snapshot, today), "\n".join(more))


def _claim(claim: Claim, snapshot: SnapshotSummary | None) -> str:
    said = (", ".join(f"{q:+.1%}" for q in claim.quantiles) if claim.quantiles
            else f"a {claim.probability:.0%} chance")
    return f"{claim.key}: {said}" + (
        f", resolves {resolves_on(snapshot.as_of, claim.horizon)}" if snapshot else "")


def _resolves(claims: Sequence[Claim], snapshot: SnapshotSummary | None, today: date) -> str:
    """The claims on this stock and their day. It says the day, not that a
    claim was scored: the Desk's record says that."""
    if not claims:
        return "no claim on it"
    count = f"{len(claims)} claim{'' if len(claims) == 1 else 's'}"
    if snapshot is None:
        return count
    days = sorted(resolves_on(snapshot.as_of, c.horizon) for c in claims)
    ahead = [day for day in days if day >= today]
    if len(claims) == 1:
        return f"{count}, resolves {days[0]}" if ahead else f"{count}, was due {days[0]}"
    return f"{count}, next on {ahead[0]}" if ahead else f"{count}, all due by {days[-1]}"
