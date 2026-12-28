r"""The desk as data, for a reader other than the Desk page (A1).

``python -m quant_hub.desk`` prints these as text for you, or as JSON with
``--json`` for an agent. Each function returns plain JSON-ready values
(dicts, lists, strings, finite numbers, None), so an agent reads the
numbers Quant Hub computed and tested instead of computing its own.

Units
-----
Every document carries ``schema`` and ``units``. A field's name says its
unit:

======================  =====================================================
field                   unit
======================  =====================================================
``*_usd``               dollars
``weight``              a fraction of the book's value V (holdings and cash)
``horizon``             trading sessions after the snapshot's ``as_of``
``*.return`` claims     a fraction: the value h sessions on over the value at
                        ``as_of``, minus 1
``*.vol`` claims        realized volatility over the h sessions, annualized,
                        a fraction (0.2 is 20% a year)
``*.fall`` claims       the deepest fall within the h sessions, a positive
                        fraction (0.1 is a 10% fall)
``probability``         0 to 1, of the claim's ``event``
dates                   ISO 8601; sessions are New York's
======================  =====================================================

**What every dollar figure assumes** (``models/comparison.py``): the book
is held unchanged over the horizon and its cash earns nothing, so a
``book.return`` quantile in dollars is V times the return's quantile.

**Scores** (``models/scoring.py``): lower is better (the quantile score,
the Brier score). ``skill`` is :math:`1 - \sum v / \sum b` against the
baseline on the same snapshots, so above 0 beats the no-edge model. ``p``
is two-sided, from non-overlapping claims only, and absent until there are
``MIN_WINDOWS`` of them.

Numbers are rounded to ``DIGITS`` significant figures: cents on a
five-figure book, and far finer than any claim's own error.

``SCHEMA`` goes up when a field changes meaning or goes away; a new field
doesn't change it.

Status
------
``status`` says whether the desk is current, and if not, why:

* **The last daily run** (``data/desk.Run``): when it ran, whether it
  worked. It's a problem when it failed, when none is recorded, or when it
  started before the last session (``last_session``): no run since that
  session closed.
* **The newest snapshot:** how many sessions it is behind the last session
  (a problem when any), and any holding it couldn't price (a problem; an
  option, which the desk doesn't price yet, is a note).
* **Voices that couldn't speak** in the last run: each is a gap in that
  voice's record.
* **The book:** the export it starts from, the history it's rolled forward
  through, and when the newest of them was imported. A history download
  covers every trade up to the day it was made, so the book is current to
  the later of the export's day and the newest activity import, not to its
  last trade. Only a file's first import counts: importing an old download
  again doesn't make the book any newer. How many sessions ago that was is
  a note when any: trades
  since aren't in the book until their exports are imported. A holding
  whose units changed since the snapshot is a note too: the next run
  prices it.
* **The history** against the exports: a note when it doesn't reconcile.
  The book's units come from the newest export and the trades after it
  either way; its cash comes from the history only when the cash
  reconciles (``ActivityService.current_holdings``).
* **The backup:** the newest copy and its age. A problem when there's none.
* **The copy off the machine** (D123): the newest encrypted archive in
  ``[backup] offsite`` and how many sessions old it is. A problem when that
  folder is set and holds none, or the newest is more than
  ``OFFSITE_SESSIONS`` sessions old; a note when no folder is set (a
  machine without one isn't broken, but every copy is on its disk). It's
  the folder that's read, not the cloud drive's upload, which can't be seen
  from here.
* **The record:** what's resolved, what can't be, when the next claim is
  due.
* **Your alerts** (D187): each that's met and not answered is a note, with
  your reason in the data. One that couldn't be checked is a problem, since
  its silence would read as "not met" (``services/alerts.py``).

* **Option chains** (D195), when ``[collect] chains`` names any: how many
  of the last few finished sessions have every chain, and which don't. A
  gap is a note, not a problem: nothing can fill it, and the desk doesn't
  read chains. So is a last scheduled run that failed, with why
  (``services/chain_collector.py``).
* **Scheduled runs that died** (D201): a daily run or an option-chain run
  that an exception ended, with the exception, or that never wrote its end
  (``storage/job_log.py``). The store can't tell: a run records itself there
  last, so one that dies leaves nothing. Over the last ``JOB_SESSIONS``
  finished sessions and today, one line a job: the newest that died, and how
  many more did. A daily run that died is a problem until a later one reaches
  its end, then a note. An option-chain run that died is a note, as
  missing chains are.

  A start with no end yet may still be running. It's a note until it's
  ``JOB_LIMIT`` old, and counts as dead after that. The age decides, not
  whether the process is there: a process id is used again, and a run that's
  stuck still has its process.

**The last session** is the newest trading day before today: the newest
close a morning run can price. A snapshot as of today (IBKR after the
close) is current.

**A snapshot is cited by its stored hash** (``SnapshotSummary.sha256``),
the one decisions cite. A snapshot stored before a field was added (the
market, D2b) re-serializes with that field's default, so hashing the
loaded snapshot again would give another number.

What-if
-------
``whatif`` sets the book as held beside the book after trades you're
weighing (``models/weighing.py``, ``DeskService.whatif``): the trades at the
snapshot's closes, both books, and every voice's claims on the book with
the change. The two books share one fetch, so the change is the trade's
alone.

Changes
-------
``changes`` sets two snapshots side by side: the book's value, cash, each
holding's units and price, the market, the regime, and every claim both
snapshots' voices made, with its change in its own unit (and in dollars
for ``book.return`` quantiles, at each snapshot's own V).
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from datetime import date, datetime, timedelta
from pathlib import Path

from quant_hub.data.alerts import DATE, DAY, first_session
from quant_hub.data.archive import archive_time
from quant_hub.data.desk import LEVELS, MARKET, Claim, Decision, Run, Snapshot
from quant_hub.data.literature import CanonPaper
from quant_hub.data.trading_calendar import is_trading_day, trading_days
from quant_hub.models import scoring
from quant_hub.models import tail as tail_model
from quant_hub.services.alerts import AlertView, met_line, missed_lines
from quant_hub.services.chain_collector import COVERAGE_SESSIONS, Coverage
from quant_hub.storage.desk_store import SnapshotSummary
from quant_hub.storage.job_log import CHAINS, JOBS, SNAPSHOT, JobRun

SCHEMA = 1
OFFSITE_SESSIONS = 5           # the newest off-machine copy may be this old (D123)
JOB_SESSIONS = COVERAGE_SESSIONS          # a run that died is named as long as its missing chains
JOB_LIMIT = timedelta(hours=1)            # a daily run takes about 10 minutes, a chain about one
JOB_NAMES = {SNAPSHOT: "the daily run", CHAINS: "the option-chain run"}
UNITS = {
    "_usd": "dollars",
    "weight": "a fraction of the book's value V, holdings and cash",
    "horizon": "trading sessions after the snapshot's as_of",
    "return": "a fraction: the value h sessions on over the value at as_of, minus 1",
    "vol": "realized volatility over the h sessions, annualized, a fraction",
    "fall": "the deepest fall within the h sessions, a positive fraction",
    "probability": "0 to 1, of the claim's event",
    "assumes": "the book held unchanged over the horizon, its cash earning nothing",
    "score": "lower is better; skill = 1 - sum(score)/sum(baseline's), above 0 beats "
             "the baseline; p two-sided, non-overlapping claims only",
    "numbers": "rounded to 7 significant figures",
}
ALERT_UNITS = {
    "_usd": "dollars, as traded",
    "level_usd": "on the scale of the day it was set; level_now_usd on close_day's, after splits",
    "move": "a day's move from the close before, a fraction: -0.03 is a 3% fall",
    "distance": "from the newest stored close to the level, a fraction of the close",
    "status": "met: waiting for an answer; not checked: missed_sessions should have been judged "
              "and weren't; watching; ended",
    "times": "New York's",
}
DIGITS = 7
# The claims on the book the text tables show, in this order: (target,
# horizon, level or event). The JSON carries every claim.
HEADLINE = (("book.return", 21, 0.05), ("book.return", 21, 0.5), ("book.return", 21, 0.95),
            ("book.return", 63, 0.05), ("book.return", 21, "<= -0.1"),
            ("book.fall", 63, ">= 0.1"), ("book.fall", 63, ">= 0.2"),
            ("book.fall", 252, ">= 0.2"), ("book.vol", 21, 0.5))


def _num(x: float | None) -> float | None:
    return float(x) if x is not None and math.isfinite(x) else None


def _day(d: date | None) -> str | None:
    return d.isoformat() if d is not None else None


def _rounded(obj):
    """Every float to ``DIGITS`` significant figures, inside dicts and lists."""
    if isinstance(obj, float):
        return float(f"{obj:.{DIGITS}g}") if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {k: _rounded(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_rounded(v) for v in obj]
    return obj


def document(kind: str, now: datetime, glossary: Mapping[str, str] = UNITS,
             **fields) -> dict:
    """The envelope every report shares (the trades' too, with their own
    ``glossary``), its numbers rounded."""
    return {"schema": SCHEMA, "kind": kind, "now": now.replace(microsecond=0).isoformat(),
            "units": dict(glossary), **_rounded(fields)}


# ------------------------------------------------------------------ pieces
def last_session(today: date) -> date:
    """The newest trading day before ``today`` (module docstring)."""
    day = today - timedelta(days=1)
    while not is_trading_day(day):
        day -= timedelta(days=1)
    return day


def sessions_behind(as_of: date, today: date) -> int:
    """How many sessions after ``as_of`` have closed, up to the last session."""
    last = last_session(today)
    return len(trading_days(as_of + timedelta(days=1), last)) if as_of < last else 0


def ref(summary: SnapshotSummary, snapshot: Snapshot) -> dict:
    """Which snapshot: enough to cite it and check it later, by its stored
    hash (module docstring)."""
    return {"id": summary.id, "as_of": summary.as_of.isoformat(),
            "taken_at": summary.taken_at.isoformat(), "sha256": summary.sha256,
            "source": snapshot.source, "code_version": snapshot.code_version}


def claim(c: Claim, value: float | None = None) -> dict:
    """One claim, its unit named; a ``book.return`` quantile also in dollars
    at the book's value ``value``."""
    subject, _, what = c.target.rpartition(".")
    out = {"key": c.key, "target": c.target, "subject": subject, "what": what,
           "horizon": c.horizon, "unit": UNITS[what]}
    if c.quantiles:
        out["levels"] = list(LEVELS)
        out["quantiles"] = list(c.quantiles)
        if c.target == "book.return" and value:
            out["quantiles_usd"] = [value * q for q in c.quantiles]
    else:
        out["event"] = c.event
        out["probability"] = c.probability
    return out


def run(r: Run) -> dict:
    return {"started_at": r.started_at.isoformat(), "finished_at": r.finished_at.isoformat(),
            "ok": r.ok, "source": r.source, "snapshot_id": r.snapshot_id,
            "resolved": r.resolved, "pending": r.pending, "backup": r.backup or None,
            "problems": list(r.problems), "notes": list(r.notes)}


def book(snapshot: Snapshot, bands: Mapping[str, Sequence[float]] | None = None) -> dict:
    """The snapshot's book: what's held, at what price, as what share of V;
    β from the tail voice when it spoke; ``bands`` the baseline's 21-session
    dollar quantiles per holding."""
    b = snapshot.book
    value = b.value
    weights = b.weights()
    tail = next((v for v in snapshot.voices if v.voice == tail_model.NAME), None)
    beta = tail.parameters.get("beta") if tail is not None else None
    holdings = []
    for h in b.holdings:
        row = {"symbol": h.symbol, "units": h.units, "price_usd": h.price,
               "value_usd": h.value, "weight": _num(weights.get(h.symbol))}
        if bands and h.symbol in bands:
            row["band_21_usd"] = list(bands[h.symbol])
        holdings.append(row)
    return {"as_of": b.as_of.isoformat(), "units_as_of": _day(b.units_as_of),
            "value_usd": value, "cash_usd": b.cash,
            "cash_weight": _num(b.cash / value) if value else None,
            "holdings": holdings, "unpriced": list(b.unpriced),
            "market": {"symbol": b.market or MARKET, "price_usd": b.market_price},
            "beta": beta, "beta_se": tail.parameters.get("beta_se") if tail else None,
            "beta_from": tail_model.NAME if beta is not None else None}


def paper(p: CanonPaper) -> dict:
    return {"id": p.id, "title": p.title, "authors": list(p.authors), "year": p.year,
            "venue": p.venue, "doi": p.doi or None, "url": p.url or None}


def regime(label: str | None, snapshot: Snapshot,
           cutoffs: tuple[float, float] | None) -> dict:
    """The market's regime at the snapshot: its 63-session volatility
    (annualized) against the century's terciles."""
    base = next((v for v in snapshot.voices if v.voice == scoring.BASELINE), None)
    sigma = base.parameters.get("market_sigma_daily") if base is not None else None
    return {"label": label,
            "market_vol": _num(float(sigma) * math.sqrt(252)) if sigma is not None else None,
            "calm_below": cutoffs[0] if cutoffs else None,
            "stormy_from": cutoffs[1] if cutoffs else None}


def _headline_value(claims: Iterable[Claim], target: str, horizon: int, which,
                    value: float) -> float | None:
    """One headline cell: a quantile (dollars for ``book.return``) or a
    probability; None when the voice made no such claim."""
    for c in claims:
        if c.target != target or c.horizon != horizon:
            continue
        if isinstance(which, str):
            if c.event == which:
                return c.probability
        elif c.quantiles:
            q = c.quantiles[LEVELS.index(which)]
            return value * q if target == "book.return" else q
    return None


def headline(snapshot: Snapshot) -> list[dict]:
    """The text tables' rows: each ``HEADLINE`` claim, every voice's value."""
    value = snapshot.book.value
    rows = []
    for target, horizon, which in HEADLINE:
        values = {v.voice: _headline_value(v.claims, target, horizon, which, value)
                  for v in snapshot.voices}
        if any(x is not None for x in values.values()):
            rows.append({"target": target, "horizon": horizon,
                         "level": which if not isinstance(which, str) else None,
                         "event": which if isinstance(which, str) else None,
                         "usd": target == "book.return" and not isinstance(which, str),
                         "values": values})
    return rows


# ------------------------------------------------------------------ view
def view(v, now: datetime) -> dict:
    """``DeskService.view``'s ``DeskView`` as data: the Desk page."""
    snap = v.snapshot
    comparison = v.comparison
    value = snap.book.value
    proposed = {p.voice: p for p in comparison.proposals} if comparison else {}
    voices = []
    for out in snap.voices:
        p = proposed.get(out.voice)
        proposal = None
        if out.proposal is not None:
            proposal = {"hold": out.proposal.hold, "note": out.proposal.note,
                        "weights": dict(out.proposal.weights)}
            if p is not None:
                proposal.update({
                    "trades": [{"symbol": t.symbol, "usd": t.dollars, "units": t.units}
                               for t in p.trades],
                    "to_cash_usd": p.to_cash, "scale": p.scale})
        voices.append({"voice": out.voice, "version": out.version, "why": out.why,
                       "parameters": dict(out.parameters),
                       "claims": [claim(c, value) for c in out.claims],
                       "proposal": proposal,
                       "papers": [paper(x) for x in v.papers.get(out.voice, ())]})
    agreement, effects = [], []
    if comparison is not None:
        for a in comparison.across:
            low, high = a.low, a.high
            agreement.append({"target": a.target, "horizon": a.horizon, "kind": a.kind,
                              "unit": "dollars" if a.kind == "dollars" else
                              UNITS["probability"] if a.kind == "probability" else
                              UNITS[a.kind],
                              "level": a.level, "event": a.event or None,
                              "values": dict(a.values),
                              "low": {"voice": low[0], "value": low[1]},
                              "high": {"voice": high[0], "value": high[1]},
                              "apart": a.apart, "against_baseline": a.against()})
        effects = [{"proposal": e.proposal, "law": e.law, "horizon": e.horizon,
                    "levels": list(LEVELS), "held_usd": list(e.held),
                    "proposed_usd": list(e.proposed), "change_usd": list(e.change)}
                   for e in comparison.effects]
    cutoffs = v.record.cutoffs if v.record is not None else None
    summary = next(s for s in v.snapshots if s.id == v.id)
    return document("view", now, snapshot=ref(summary, snap),
                    regime=regime(v.regime, snap, cutoffs),
                    book=book(snap, v.holdings), voices=voices, agreement=agreement,
                    effects=effects, headline=headline(snap), problem=v.problem or None,
                    stored=[{"id": s.id, "as_of": s.as_of.isoformat()}
                            for s in v.snapshots[:10]])


# ------------------------------------------------------------------ changes
def claim_changes(old: Snapshot, new: Snapshot, book_only: bool = False) -> list[dict]:
    """Every claim both snapshots' voices made (on the book only, with
    ``book_only``), its old and new value and the change, in its unit; a
    ``book.return`` quantile in dollars too, at each book's own value."""
    ov_, nv_ = old.book.value, new.book.value
    o_voices = {v.voice: v for v in old.voices}
    rows = []
    for nv in new.voices:
        ov = o_voices.get(nv.voice)
        if ov is None:
            continue
        o_claims = {c.key: c for c in ov.claims}
        for c in nv.claims:
            before = o_claims.get(c.key)
            if before is None or before.kind != c.kind:
                continue
            if book_only and not c.target.startswith("book."):
                continue
            base = {"voice": nv.voice, "key": c.key, "target": c.target, "horizon": c.horizon,
                    "unit": UNITS[c.target.rpartition(".")[2]]}
            if c.quantiles:
                for level, q0, q1 in zip(LEVELS, before.quantiles, c.quantiles):
                    row = {**base, "level": level, "old": q0, "new": q1, "change": q1 - q0}
                    if c.target == "book.return":
                        row.update({"old_usd": ov_ * q0, "new_usd": nv_ * q1,
                                    "change_usd": nv_ * q1 - ov_ * q0})
                    rows.append(row)
            else:
                rows.append({**base, "event": c.event, "unit": UNITS["probability"],
                             "old": before.probability, "new": c.probability,
                             "change": c.probability - before.probability})
    rows.sort(key=lambda r: (not r["target"].startswith("book."), r["target"], r["horizon"],
                             r.get("level") or 0.0, r.get("event") or "", r["voice"]))
    return rows


def whatif(w, now: datetime) -> dict:
    """``DeskService.whatif``'s ``WhatIf`` as data (``models/weighing.py``):
    the trades at the snapshot's closes, both books, and every voice's
    claims on the book, as held and after, with the change."""
    trades = [{"symbol": s, "units": u, "price_usd": p, "usd": u * p}
              for s, u, p in w.traded.trades]
    return document(
        "whatif", now, snapshot=ref(w.summary, w.stored), trades=trades,
        to_cash_usd=w.traded.to_cash, before=book(w.held), after=book(w.after),
        shorts=list(w.traded.shorts), margin=w.traded.margin,
        reproduces=not w.differs, differs=list(w.differs), silent=list(w.silent),
        claims=claim_changes(w.held, w.after, book_only=True),
        headline=[headline(w.held), headline(w.after)],
        assumes="each trade at the snapshot's close, no commission; no taxes; cash and "
                "loans earn and cost nothing")


def changes(old_summary: SnapshotSummary, old: Snapshot, new_summary: SnapshotSummary,
            new: Snapshot, regimes: tuple[str | None, str | None], now: datetime) -> dict:
    """Two snapshots side by side (module docstring)."""
    ob, nb = old.book, new.book
    o_hold = {h.symbol: h for h in ob.holdings}
    n_hold = {h.symbol: h for h in nb.holdings}
    holdings = []
    for symbol in sorted(set(o_hold) | set(n_hold)):
        a, b = o_hold.get(symbol), n_hold.get(symbol)
        price = [a.price if a else None, b.price if b else None]
        holdings.append({
            "symbol": symbol, "units": [a.units if a else None, b.units if b else None],
            "traded": abs((a.units if a else 0.0) - (b.units if b else 0.0)) > 1e-9,
            "price_usd": price, "value_usd": [a.value if a else None, b.value if b else None],
            "price_change": _num(price[1] / price[0] - 1) if a and b and price[0] else None})
    market = None
    if ob.market_price and nb.market_price:
        market = {"symbol": nb.market or MARKET, "price_usd": [ob.market_price, nb.market_price],
                  "change": nb.market_price / ob.market_price - 1}
    o_voices = {v.voice: v for v in old.voices}
    n_voices = {v.voice: v for v in new.voices}
    rows = claim_changes(old, new)
    sessions = (len(trading_days(ob.as_of + timedelta(days=1), nb.as_of))
                if nb.as_of > ob.as_of else 0)
    return document(
        "changes", now, old=ref(old_summary, old), new=ref(new_summary, new),
        sessions=sessions,
        book={"value_usd": [ob.value, nb.value], "change_usd": nb.value - ob.value,
              "cash_usd": [ob.cash, nb.cash]},
        holdings=holdings, market=market, regime=list(regimes),
        voices={"gone": sorted(set(o_voices) - set(n_voices)),
                "new": sorted(set(n_voices) - set(o_voices)),
                "versions": {n: [o_voices[n].version, v.version] for n, v in n_voices.items()
                             if n in o_voices and o_voices[n].version != v.version}},
        claims=rows, headline=[headline(old), headline(new)])


# ------------------------------------------------------------------ record
def _test(t) -> dict | None:
    if t is None:
        return None
    return {"windows": t.n, "mean_difference": t.mean_difference, "t": t.t, "p": t.p,
            "reason": t.reason or None}


def _series(s) -> dict:
    return {"author": s.voice, "target": s.target, "horizon": s.horizon, "form": s.form,
            "regime": s.regime, "n": s.n, "score": s.score, "paired": s.paired,
            "baseline_score": s.baseline, "skill": s.skill, "test": _test(s.test),
            "versions": list(s.versions)}


def record(r, now: datetime, scored: bool = False) -> dict:
    """``DeskService.record``'s ``DeskRecord`` as data: every author's
    record (voices, you, an agent), overall and by regime, and calibration;
    with ``scored``, every scored claim too."""
    out = document(
        "record", now, resolved=r.resolved, unresolvable=r.unresolvable,
        next_due=_day(r.next_due),
        regimes={"calm_below": r.cutoffs[0], "stormy_from": r.cutoffs[1]} if r.cutoffs else None,
        series=[_series(s) for s in r.series],
        by_regime={k: [_series(s) for s in v] for k, v in r.by_regime.items()},
        calibration=[{"author": c.voice, "target": c.target, "horizon": c.horizon,
                      "form": c.form, "n": c.n, "windows": c.windows,
                      "coverage": (dict(zip((str(x) for x in LEVELS), c.coverage))
                                   if c.coverage is not None else None),
                      "claimed": c.claimed, "happened": c.happened} for c in r.calibration])
    if scored:
        out["scored"] = [{"snapshot_id": s.snapshot_id, "as_of": s.as_of.isoformat(),
                          "author": s.voice, "version": s.version, "claim": claim(s.claim),
                          "outcome": s.y, "score": s.score, "log_score": s.log_score,
                          "regime": s.regime} for s in r.scored]
    return out


def _duel(d) -> dict:
    return {"author": d.author, "against": d.against, "target": d.target,
            "horizon": d.horizon, "form": d.form, "regime": d.regime, "paired": d.paired,
            "score": d.score, "against_score": d.against_score, "skill": d.skill,
            "wins": d.wins, "test": _test(d.test)}


def scorecard(sc, now: datetime) -> dict:
    """``DeskService.scorecard``'s ``DeskScorecard`` as data (A5): every
    author against the baseline (the record), and each decision author
    head to head with every other on the claims they share
    (``models/scoring.py`` section 8)."""
    r = sc.record
    return document(
        "scorecard", now, resolved=r.resolved, unresolvable=r.unresolvable,
        next_due=_day(r.next_due),
        regimes={"calm_below": r.cutoffs[0], "stormy_from": r.cutoffs[1]} if r.cutoffs else None,
        judges=list(sc.judges), against_baseline=[_series(s) for s in r.series],
        head_to_head=[_duel(d) for d in sc.duels],
        by_regime={k: {"against_baseline": [_series(s) for s in r.by_regime.get(k, ())],
                       "head_to_head": [_duel(d) for d in v]}
                   for k, v in sc.by_regime.items()},
        calibration=[{"author": c.voice, "target": c.target, "horizon": c.horizon,
                      "form": c.form, "n": c.n, "windows": c.windows,
                      "coverage": (dict(zip((str(x) for x in LEVELS), c.coverage))
                                   if c.coverage is not None else None),
                      "claimed": c.claimed, "happened": c.happened}
                     for c in r.calibration if c.voice in sc.judges])


def decisions(rows: Sequence[tuple[Decision, SnapshotSummary | None]], now: datetime) -> dict:
    """Recorded decisions, newest first, each with the snapshot it cites."""
    from quant_hub.data.desk import resolves_on
    out = []
    for d, s in rows:
        claims = []
        for c in d.expects:
            row = claim(c)
            row["resolves_on"] = resolves_on(s.as_of, c.horizon).isoformat() if s else None
            claims.append(row)
        out.append({"made_at": d.made_at.isoformat(), "author": d.author,
                    "snapshot": ({"id": s.id, "as_of": s.as_of.isoformat(), "sha256": s.sha256}
                                 if s else None),
                    "trades": [{"symbol": sym, "units": u} for sym, u in d.trades],
                    "why": d.rationale, "claims": claims})
    return document("decisions", now, decisions=out)


# ------------------------------------------------------------------ alerts
def alert(v: AlertView) -> dict:
    """One alert as data (``services/alerts.py``), with every time it was
    met, newest first, and your answers. ``why`` and ``plan`` are your own
    words."""
    a, c = v.alert, v.alert.condition
    price_kind = c.kind != DATE
    return {
        "id": a.id, "status": v.status, "condition": c.text, "words": c.words,
        "ticker": c.ticker or None, "kind": c.kind,
        "level_usd": c.level if price_kind and c.kind != DAY else None,
        "move": c.level if c.kind == DAY else None, "date": _day(c.day),
        "why": a.why, "plan": a.plan or None, "set_at": a.set_at.isoformat(),
        "until": _day(a.until),
        "first_session": _day(first_session(c.kind, a.set_at)) if price_kind else None,
        "checked_through": _day(a.progress.checked), "waiting": a.progress.waiting,
        "missed_sessions": [_day(d) for d in v.missed], "why_missed": v.why_missed or None,
        "close_usd": v.close, "close_day": _day(v.close_day), "level_now_usd": v.level,
        "distance": v.distance, "replaces": a.replaces,
        "ended_at": a.ended_at.isoformat() if a.ended_at else None, "ended": a.ended or None,
        "events": [{"day": _day(e.day), "level_usd": e.level, "open_usd": e.open,
                    "high_usd": e.high, "low_usd": e.low, "close_usd": e.close,
                    "note": e.note or None,
                    "found_at": e.found_at.isoformat() if e.found_at else None,
                    "notified": e.notified,
                    "answer": e.answer or None, "answer_why": e.answer_why or None,
                    "answered_at": e.answered_at.isoformat() if e.answered_at else None}
                   for e in reversed(v.events)]}


def alerts(views: Sequence[AlertView], now: datetime) -> dict:
    """``AlertService.board``'s alerts as data: met first, then not checked,
    then watching."""
    return document("alerts", now, ALERT_UNITS, alerts=[alert(v) for v in views])


# ------------------------------------------------------------------ status
def chain_lines(chains: Coverage) -> list[str]:
    """What's missing from the watched option chains, a line each."""
    lines = []
    total = len(chains.missing)
    gaps = [f"{day} ({'all' if symbols == chains.watchlist else ', '.join(symbols)})"
            for day, symbols in chains.missing if symbols]
    if gaps:
        lines.append(f"option chains: {chains.complete} of the last {total} sessions complete; "
                     f"missing {', '.join(gaps)}. Nothing fills these in later")
    if chains.never:
        lines.append(f"option chains: none stored yet for {', '.join(chains.never)}")
    last = chains.last_run
    if last is not None and not last.ok:
        lines.append(f"option chains: the last scheduled run ({last.started_at:%Y-%m-%d %H:%M}) "
                     f"stored {len(last.collected)} of {len(last.due)}: "
                     + "; ".join(last.problems))
    return lines


def job_report(runs: Sequence[JobRun], now: datetime) -> tuple[list[str], list[str], dict]:
    """The scheduled runs that died or haven't ended (module docstring):
    problems, notes, and the same as data."""
    problems: list[str] = []
    notes: list[str] = []
    data: dict[str, list[dict]] = {"died": [], "not_ended": []}
    since = now.date()
    for _ in range(JOB_SESSIONS):
        since = last_session(since)
    for job in JOBS:
        mine = [r for r in runs if r.job == job and r.started_at.date() >= since]
        going = [r for r in mine if r.ended_at is None and now - r.started_at < JOB_LIMIT]
        dead = [r for r in mine if r.error or (r.ended_at is None and r not in going)]
        data["died"] += [_job_run(r) for r in dead]
        data["not_ended"] += [_job_run(r) for r in going]
        if dead:
            newest = dead[-1]
            made_good = any(r.started_at > newest.started_at and r not in dead + going
                            for r in mine)
            line = (f"{JOB_NAMES[job]} that started {newest.started_at:%Y-%m-%d %H:%M} "
                    + (f"died: {newest.error}" if newest.error else
                       "never ended: it was stopped partway, or it's stuck"))
            if len(dead) > 1:
                line += f" ({len(dead) - 1} more died since {since})"
            if made_good:
                line += "; a later run reached its end"
            (problems if job == SNAPSHOT and not made_good else notes).append(line)
        notes += [f"{JOB_NAMES[job]} that started {r.started_at:%Y-%m-%d %H:%M} hasn't ended "
                  "yet: it's still running, or it was stopped" for r in going]
    return problems, notes, data


def _job_run(r: JobRun) -> dict:
    return {"job": r.job, "started_at": r.started_at.isoformat(timespec="seconds"),
            "ended_at": r.ended_at.isoformat(timespec="seconds") if r.ended_at else None,
            "error": r.error or None}


def status(desk, activity, backup_folder: Path | None, now: datetime, *,
           offsite: Path | None = None, check_offsite: bool = False,
           alerts: Sequence[AlertView] | None = None,
           chains: Coverage | None = None, jobs: Sequence[JobRun] = ()) -> dict:
    """Whether the desk is current, and if not, why (module docstring).
    ``desk`` is the ``DeskService``, ``activity`` the ``ActivityService``
    (None without one). ``check_offsite``: report on ``offsite``, the
    ``[backup] offsite`` folder, or say none is set. ``alerts`` is
    ``AlertService.board``'s, ``chains`` ``ChainCollector.coverage``'s,
    ``jobs`` ``job_log.read``'s."""
    problems: list[str] = []
    notes: list[str] = []
    today = now.date()
    last = last_session(today)

    # First, since a run that died is why other things below are out of date.
    died, job_notes, jobs_out = job_report(jobs, now)
    problems += died
    notes += job_notes

    runs = desk.runs(1)
    last_run = runs[0] if runs else None
    if last_run is None:
        problems.append("no daily run recorded: schedule py -3.12 -m quant_hub.snapshot")
    else:
        if not last_run.ok:
            problems.append(f"the last daily run ({last_run.started_at:%Y-%m-%d %H:%M}) failed: "
                            + "; ".join(last_run.problems))
        if last_run.started_at.date() < last:
            problems.append(f"no daily run since {last_run.started_at:%Y-%m-%d %H:%M}, before "
                            f"the {last} session")
        silent = [n for n in last_run.notes if n.startswith("silent: ")
                  and not n.startswith("silent: nothing new")]
        problems += [f"a voice couldn't speak: {n.removeprefix('silent: ')}" for n in silent]
        if last_run.pending:
            notes.append(f"{last_run.pending} claims due but not yet resolvable")

    summaries = desk.summaries()
    snap_out, snapshot = None, None
    if not summaries:
        problems.append("no snapshot yet")
    else:
        newest = summaries[0]
        snapshot = desk.snapshot(newest.id)
        behind = sessions_behind(snapshot.as_of, today)
        if behind:
            problems.append(f"snapshot #{newest.id} is as of {snapshot.as_of}, {behind} "
                            f"session{'s' if behind > 1 else ''} behind the last ({last})")
        for u in snapshot.book.unpriced:      # options aren't priced yet, by design: a note
            (notes if u.endswith("(an option)") else problems).append(
                f"not priced in #{newest.id}: {u}")
        snap_out = {**ref(newest, snapshot), "sessions_behind": behind,
                    "holdings": len(snapshot.book.holdings), "claims": newest.claims,
                    "voices": [v.voice for v in snapshot.voices],
                    "unpriced": list(snapshot.book.unpriced)}

    book_out = history_out = None
    if activity is not None:
        try:
            held = activity.current_holdings()
        except ValueError as exc:
            problems.append(f"no book: {exc}")
        else:
            changed = []
            if snapshot is not None:
                priced = {h.symbol: h.units for h in snapshot.book.holdings}
                left_out = {u.split(" ")[0] for u in snapshot.book.unpriced}
                for symbol in sorted(set(priced) | set(held.units)):
                    if symbol in held.options or symbol in left_out:
                        continue
                    before, units = priced.get(symbol, 0.0), held.units.get(symbol, 0.0)
                    if abs(units - before) > 1e-9:
                        changed.append({"symbol": symbol, "snapshot_units": before,
                                        "units": units})
                if changed:
                    notes.append(f"the book has changed since snapshot #{summaries[0].id} "
                                 f"({', '.join(c['symbol'] for c in changed)}); the next run "
                                 "prices it")
            first_seen: dict[str, datetime] = {}      # each file's first import
            for s in sorted(activity.imports(), key=lambda s: s.imported_at):
                first_seen.setdefault(s.sha256, s.imported_at)
            imported = max(first_seen.values()).date() if first_seen else None
            current_to = max(d for d in (held.base_day, imported) if d is not None)
            age = sessions_behind(current_to, today)
            if age:
                notes.append(f"the book is current to {current_to} (the newest export or "
                             f"history import), {age} session{'s' if age > 1 else ''} ago: "
                             "trades since aren't in it until their exports are imported")
            book_out = {"export": held.base, "export_day": held.base_day.isoformat(),
                        "history_through": held.through.isoformat(),
                        "history_imported": _day(imported), "current_to": current_to.isoformat(),
                        "sessions_since": age, "cash_from": held.cash_from,
                        "changed_since_snapshot": changed}
        try:
            rec = activity.reconcile()
        except ValueError:
            rec = None
        if rec is not None and rec.last_day is not None:
            history_out = {"first_day": _day(rec.first_day), "last_day": _day(rec.last_day),
                           "reconciled": rec.reconciled, "cash_reconciled": rec.cash_reconciled}
            if not rec.reconciled:
                notes.append("the history doesn't reconcile with the exports (the Trades page "
                             "says where); the book's units are the newest export's, rolled "
                             "forward")

    backup_out = None
    if backup_folder is not None:
        copies = sorted(Path(backup_folder).glob("*.db")) if Path(backup_folder).is_dir() else []
        if not copies:
            problems.append(f"no backup in {backup_folder}")
        else:
            newest_copy = copies[-1]
            made = datetime.fromtimestamp(newest_copy.stat().st_mtime).replace(microsecond=0)
            backup_out = {"folder": str(backup_folder), "newest": str(newest_copy),
                          "made_at": made.isoformat(),
                          "age_hours": round((now - made).total_seconds() / 3600, 1),
                          "copies": len(copies)}

    offsite_out = None
    if check_offsite and offsite is None:
        notes.append("no copy off the machine is set up ([backup] offsite and recipient): "
                     "every copy of the store is on this disk")
    elif check_offsite:
        folder = Path(offsite)
        found = ([(archive_time(p.name), p) for p in folder.glob("*.zip.gpg")]
                 if folder.is_dir() else [])
        copies = sorted((t, p) for t, p in found if t is not None)
        if not copies:
            problems.append(f"no copy off the machine in {offsite}")
        else:
            made, newest = copies[-1]
            age = sessions_behind(made.date(), today)
            if age > OFFSITE_SESSIONS:
                problems.append(f"the newest copy off the machine, {newest.name}, is {age} "
                                "sessions old")
            offsite_out = {"folder": str(offsite), "newest": newest.name,
                           "made_at": made.isoformat(), "sessions_old": age,
                           "archives": len(copies)}

    alerts_out = None
    if alerts is not None:
        problems += missed_lines(alerts)
        notes += [met_line(v.alert, e) for v in alerts for e in v.unanswered]
        alerts_out = {"met": [alert(v) for v in alerts if v.unanswered],
                      "not_checked": [alert(v) for v in alerts if v.missed],
                      "watching": sum(v.status == "watching" for v in alerts),
                      "units": dict(ALERT_UNITS)}

    chains_out = None
    if chains is not None and chains.watchlist:
        notes += chain_lines(chains)
        last_chains = chains.last_run
        chains_out = {
            "watchlist": list(chains.watchlist), "sessions": len(chains.missing),
            "complete": chains.complete, "never_stored": list(chains.never),
            "missing": [{"day": day.isoformat(), "symbols": list(symbols)}
                        for day, symbols in chains.missing if symbols],
            "last_run": None if last_chains is None else {
                "started_at": last_chains.started_at.isoformat(), "ok": last_chains.ok,
                "window": last_chains.window, "due": list(last_chains.due),
                "collected": list(last_chains.collected),
                "problems": list(last_chains.problems)}}

    rec = desk.record()
    record_out = {"resolved": rec.resolved, "unresolvable": rec.unresolvable,
                  "scored": len(rec.scored), "next_due": _day(rec.next_due)}
    return document("status", now, ok=not problems, problems=problems, notes=notes,
                    last_session=last.isoformat(),
                    run=run(last_run) if last_run else None, snapshot=snap_out, book=book_out,
                    history=history_out, backup=backup_out, offsite=offsite_out,
                    record=record_out, alerts=alerts_out, chains=chains_out, jobs=jobs_out)
