"""What the quick look reads from a company's filings and statements (D207;
``docs/quick-look-design.md``, section 3).

Pure: stored filings and statements in, facts out. A fact that can't be told
is a ``Missing`` with its reason, never a zero or a blank.

- **``on_file``** sorts the last 12 months' filings into ``STOP`` (read these
  before anything else) and ``ALSO``. The SEC's index gives an 8-K's item
  numbers, so nothing is opened. "Stop and read" is not a verdict: a delisting
  notice can be a company moving exchanges by choice, and merger papers can be
  the buyer's.
- **A foreign company** files 6-Ks, which carry no item numbers. So a clean
  list would mean nothing, and ``OnFile.unread`` says so. A fund's filings
  don't cover this either.
- **``dilution``** compares two columns of one report, so a split since the
  year before is already in both. It's a weighted average over the period, so
  shares sold last month barely show yet.
- **``runway``** is cash and short-term investments over the operating cash
  used in 12 months. For banks, brokers and insurers (SIC ``MONEY_FIRMS``)
  operating cash flow is customers' money moving, so there's none.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from quant_hub.data.company_events import meeting
from quant_hub.data.filings import Filing
from quant_hub.data.statements import Cell, Period, Statements, trailing_twelve_months

YEAR = timedelta(days=365)
AHEAD = timedelta(days=120)              # how far the dated events look
MONEY_FIRMS = range(6000, 6412)          # SIC: banks, lenders, brokers, insurers and agents


@dataclass(frozen=True)
class Missing:
    """A fact that can't be given, and why."""

    reason: str


# ----------------------------------------------------------------- on file
@dataclass(frozen=True)
class Kind:
    """One sort of filing: by an 8-K's item numbers, or by its form."""

    key: str
    words: str
    items: frozenset[str] = frozenset()
    forms: frozenset[str] = frozenset()

    def matches(self, filing: Filing) -> bool:
        form = filing.form.upper().removesuffix("/A")
        return form in self.forms or (form == "8-K" and not self.items.isdisjoint(
            item.strip() for item in filing.items.split(",")))


STOP = (
    Kind("bankruptcy", "bankruptcy", items=frozenset({"1.03"})),
    Kind("withdrawn_statements", "withdrawn statements", items=frozenset({"4.02"})),
    Kind("delisting_notice", "delisting notice", items=frozenset({"3.01"})),
    Kind("merger_papers", "merger papers", forms=frozenset(
        {"DEFM14A", "PREM14A", "DEFM14C", "PREM14C", "SC TO-T", "SC 14D9"})),
)
ALSO = (
    Kind("late_report", "late report", forms=frozenset({"NT 10-K", "NT 10-Q"})),
    Kind("new_auditor", "new auditor", items=frozenset({"4.01"})),
    Kind("debt_called_early", "debt called early", items=frozenset({"2.04"})),
)
FOREIGN_FORMS = frozenset({"6-K", "20-F", "40-F"})
NO_REPORTS = "no figures from a 10-K or 10-Q to read"
OWN_REPORTS = frozenset({"8-K", "10-K", "10-Q", "10-KT", "NT 10-K", "NT 10-Q"})


@dataclass(frozen=True)
class Hit:
    kind: Kind
    filings: tuple[Filing, ...]          # newest first, at least one


@dataclass(frozen=True)
class OnFile:
    stop: tuple[Hit, ...]
    also: tuple[Hit, ...]
    since: date
    unread: str = ""                     # why "none" can't be said


def on_file(filings: Iterable[Filing], today: date) -> OnFile | Missing:
    """The last 12 months' filings, sorted (module docstring)."""
    since = today - YEAR
    recent = sorted((f for f in filings if since.isoformat() <= f.filed <= today.isoformat()),
                    key=lambda f: (f.filed, f.accession), reverse=True)
    if not recent:
        return Missing("nothing filed with the SEC in 12 months")

    def hits(kinds: Sequence[Kind]) -> tuple[Hit, ...]:
        found = ((k, tuple(f for f in recent if k.matches(f))) for k in kinds)
        return tuple(Hit(k, fs) for k, fs in found if fs)

    forms = {f.form.upper().removesuffix("/A") for f in recent}
    unread = ""
    if not forms & OWN_REPORTS:
        unread = ("it files as a foreign company, and its 6-Ks don't say what they're about"
                  if forms & FOREIGN_FORMS else
                  "it filed no 8-K, 10-K or 10-Q in 12 months (a fund, perhaps)")
    return OnFile(hits(STOP), hits(ALSO), since, unread)


def next_meeting(filings: Iterable[Filing], today: date) -> tuple[date, Filing] | None:
    """The next annual meeting a proxy names, within ``AHEAD``."""
    ahead = [(day, f) for f in filings if (day := meeting(f)) and today <= day <= today + AHEAD]
    return min(ahead, key=lambda pair: (pair[0], pair[1].filed), default=None)


# -------------------------------------------------------------- statements
@dataclass(frozen=True)
class Dilution:
    """Weighted shares in the newest report against its own year-before
    column. ``diluted`` is False when only basic shares are reported."""

    change: float
    now: float
    before: float
    period: Period
    form: str
    filed: date
    diluted: bool = True


@dataclass(frozen=True)
class Runway:
    """Operating cash flow over a year, and how long the cash lasts at that
    rate: ``months`` is None when operations bring cash in."""

    flow: float
    span: str                            # "Q4 FY2025 to Q3 FY2026", or "FY2025"
    through: date
    currency: str
    cash: float | None = None
    investments: bool = False            # whether short-term investments are in it
    months: float | None = None


def _year_before(statements: Statements, key: str) -> tuple[Period, Cell, Cell] | None:
    """The newest period, its cell for ``key``, and the same period's a year
    before. None unless the newest period has one."""
    if not statements.periods:
        return None
    period, cell = statements.periods[-1], statements.row(key)[-1]
    if cell.value is None or not cell.facts:
        return None
    for p, c in zip(statements.periods, statements.row(key), strict=True):
        if (p.fiscal_year, p.quarter) == (period.fiscal_year - 1, period.quarter):
            return period, cell, c
    return period, cell, Cell(cell.status)


def dilution(quarterly: Statements, yearly: Statements) -> Dilution | Missing:
    """How much the share count grew in a year (module docstring)."""
    if not (quarterly.periods or yearly.periods):
        return Missing(NO_REPORTS)
    found = []
    for diluted, key in ((True, "shares_diluted"), (False, "shares_basic")):
        for statements in (yearly, quarterly):
            read = _year_before(statements, key)
            if read is not None:
                found.append((read[0].end, diluted, read))
    if not found:
        return Missing("its newest report gives no share count")
    _end, diluted, (period, now, before) = max(found, key=lambda f: f[:2])
    report = now.facts[0]
    if (before.value is None or not before.facts
            or before.facts[0].accession != report.accession or not before.value > 0):
        return Missing(f"its newest report ({report.form}, filed {report.filed}) has no "
                       "year-before share count to compare")
    return Dilution(now.value / before.value - 1.0, now.value, before.value, period,
                    report.form, date.fromisoformat(report.filed), diluted)


def runway(quarterly: Statements, yearly: Statements, sic: str) -> Runway | Missing:
    """Whether operations use cash, and how long it lasts (module docstring)."""
    if sic.isdigit() and int(sic) in MONEY_FIRMS:
        return Missing("a bank, broker or insurer: its operating cash flow is mostly "
                       "customers' money")
    if not (quarterly.periods or yearly.periods):
        return Missing(NO_REPORTS)
    key = "operating_cash_flow"
    flow, span, through = None, "", None
    if quarterly.periods:
        flow = trailing_twelve_months(quarterly, key).value
        four = quarterly.periods[-4:]
        span, through = f"{four[0].label} to {four[-1].label}", four[-1].end
    if flow is None and yearly.periods:
        flow = yearly.row(key)[-1].value
        span, through = yearly.periods[-1].label, yearly.periods[-1].end
    if flow is None:
        return Missing("no year of operating cash flow in its reports")
    if flow >= 0:
        return Runway(flow, span, through, quarterly.currency)
    held = _cash(quarterly) or _cash(yearly)
    if held is None:
        return Missing(f"operations used cash in {span}, and its newest report has no cash "
                       "figure")
    cash, investments = held
    return Runway(flow, span, through, quarterly.currency, cash, investments,
                  12.0 * cash / -flow)


def _cash(statements: Statements) -> tuple[float, bool] | None:
    """The newest period's cash, with short-term investments where filed."""
    if not statements.periods or statements.row("cash")[-1].value is None:
        return None
    extra = statements.row("short_term_investments")[-1].value
    return statements.row("cash")[-1].value + (extra or 0.0), extra is not None
