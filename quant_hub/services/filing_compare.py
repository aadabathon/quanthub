"""Filing compare's reports: which to compare, their text, the result (FC,
D196).

``data/filing_compare.py`` has the comparison. This service picks the
reports, reads and stores their text, and hands them over:

- **``reports(identifier)``** lists a company's 10-Ks and 10-Qs from its
  stored filing index (``FundamentalsService.filings``), and which have their
  text stored.
- **``compare(identifier, …)``** compares one of them. It reads the store
  only.
- **``plan(identifier, …)``** is the fetch, as steps for the page's
  ``StepChain``: the filing index first, then each document that's needed and
  not stored. Every request goes through ``SecClient``, with your identity
  and at its pace.

**What a report is compared with** (``against``):

- a 10-K, with the 10-K before it;
- a 10-Q, with the 10-Q before it. What that adds is then looked for in the
  10-Q of the same quarter a year ago and in the last 10-K, since a 10-Q
  repeats last year's text for the season. A year ago means a period that
  ends within ``YEAR_SLACK`` days of it: a year of weeks doesn't end on the
  same date.

"Before" goes by the period's end, not by the day it was filed. An amendment
(10-K/A, 10-Q/A) is often a few pages, so it's never picked. It's listed
beside the report it amends (``Compared.amendments``).

**A fetch gets up to five documents:** the newest 10-K and 10-Q, and what
each is compared with. For a report you picked yourself, it's that one and
what it's compared with.

**What can be missing.** A 10-Q still compares when its year-ago 10-Q or
10-K isn't stored, or can't be read, and ``Compared.missing`` says so: more
of it then shows as new. A report filed as plain text, as most were before
2001, can't be read: only HTML is.

Every call runs on the TaskRunner, or in the command. Nothing fetches at
launch.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from quant_hub.data.filing_compare import Comparison
from quant_hub.data.filing_compare import compare as compare_texts
from quant_hub.data.filing_sections import (
    ANNUAL,
    FORMS,
    QUARTERLY,
    read_filing,
)
from quant_hub.data.filings import Filing
from quant_hub.providers.sec_edgar import SecClient, SecError
from quant_hub.services.fundamentals import CompanyFilings, FundamentalsService
from quant_hub.services.market_summary import Step, StepResult
from quant_hub.services.not_stored import NotStoredError
from quant_hub.storage.filing_texts_store import FilingTextStore

_logger = logging.getLogger(__name__)

YEAR_SLACK = 20                  # days: a 52-week year ends a day or more earlier each time
FIX = "press Fetch from SEC"
NO_IDENTITY = ('fetching reports needs your SEC identity: add [sec] identity = "Your Name '
               'you@example.com" to settings.toml and restart')


class UnreadableReport(ValueError):
    """A report whose document isn't one this can read."""


@dataclass(frozen=True)
class Reports:
    """A company's 10-Ks and 10-Qs, the latest period first, and which have
    their text stored. ``note`` is a failed refresh of the index, or ""."""

    cik: int
    company: str
    ticker: str | None
    filings: tuple[Filing, ...] = field(repr=False)
    stored: frozenset[str] = field(repr=False)
    index_fetched_at: datetime
    note: str = ""

    def pick(self, form: str = "", accession: str = "") -> Filing:
        """The report asked for: by accession number, else the newest of
        ``form``, else the newest."""
        for f in self.filings:
            if accession and f.accession == accession or not accession and form in ("", f.form):
                return f
        what = f"report {accession}" if accession else f"{form or '10-K or 10-Q'}"
        raise ValueError(f"no {what} in {self.company}'s filing index")


@dataclass(frozen=True)
class Compared:
    """A report compared, and with what. ``also`` are the other earlier
    reports a 10-Q's new text was looked for in, and ``missing`` those that
    couldn't be, by name."""

    reports: Reports = field(repr=False)
    new: Filing
    old: Filing
    also: tuple[Filing, ...]
    missing: tuple[str, ...]
    amendments: tuple[Filing, ...]
    fetched_at: datetime                      # when the newer report's text was
    result: Comparison = field(repr=False)

    def url(self, filing: Filing, section: str = "") -> str:
        """The report on SEC.gov, at ``section`` when its contents table
        links to it."""
        address = filing.document_url(self.reports.cik)
        text = {self.new.accession: self.result.new,
                self.old.accession: self.result.old}.get(filing.accession)
        found = text.section(section) if text and section else None
        return f"{address}#{found.anchor}" if found and found.anchor else address


def name_of(filing: Filing) -> str:
    """A report in words: "10-Q to 2026-09-30"."""
    return f"{filing.form} to {_period(filing)}"


def _period(filing: Filing) -> str:
    return filing.report_date or filing.filed


def is_html(filing: Filing) -> bool:
    return filing.primary_document.lower().endswith((".htm", ".html"))


def against(report: Filing, filings: Sequence[Filing]) -> tuple[Filing | None, tuple[Filing, ...]]:
    """What ``report`` is compared with, and the other reports its new text
    is looked for in (module docstring)."""
    def before(form: str) -> list[Filing]:
        return sorted((f for f in filings if f.form == form and _period(f) < _period(report)
                       and f.filed <= report.filed), key=lambda f: (_period(f), f.filed),
                      reverse=True)

    same = before(report.form)
    old = same[0] if same else None
    if report.form != QUARTERLY:
        return old, ()
    ago = date.fromisoformat(_period(report)) - timedelta(days=365)
    apart = {f.accession: abs((date.fromisoformat(_period(f)) - ago).days) for f in same[1:]}
    year_ago = min((f for f in same[1:] if apart[f.accession] <= YEAR_SLACK),
                   key=lambda f: apart[f.accession], default=None)
    annual = before(ANNUAL)
    return old, tuple(f for f in (year_ago, annual[0] if annual else None) if f is not None)


class FilingCompareService:
    def __init__(self, store: FilingTextStore, fundamentals: FundamentalsService, identity: str,
                 client_factory: Callable[[str], SecClient] = SecClient,
                 now: Callable[[], datetime] = datetime.now) -> None:
        self._store = store
        self._fundamentals = fundamentals
        self._identity = identity.strip()
        self._client_factory = client_factory
        self._client: SecClient | None = None
        self._now = now

    @property
    def has_identity(self) -> bool:
        return bool(self._identity)

    # ---------------------------------------------------------------- read
    def reports(self, identifier: str) -> Reports:
        """From the store only. Raises ``NotStoredError`` when the company's
        filing index isn't stored, and ``ValueError`` when it has no 10-K or
        10-Q in it."""
        return self._reports(self._fundamentals.filings(identifier, refresh=False))

    def _reports(self, index: CompanyFilings) -> Reports:
        filings = tuple(sorted((f for f in index.filings if f.form in FORMS),
                               key=lambda f: (_period(f), f.filed), reverse=True))
        if not filings:
            raise ValueError(f"{index.profile.name} has filed no 10-K or 10-Q")
        return Reports(index.cik, index.profile.name, index.ticker, filings,
                       frozenset(self._store.stored(f.accession for f in filings)),
                       index.fetched_at, index.note)

    def compare(self, identifier: str, form: str = "", accession: str = "") -> Compared:
        """The report asked for (``Reports.pick``) against the one before it.
        Raises ``NotStoredError`` naming each report whose text isn't stored,
        and ``ValueError`` when there's no report, or none before it."""
        index = self._fundamentals.filings(identifier, refresh=False)
        reports = self._reports(index)
        new = reports.pick(form, accession)
        old, more = against(new, reports.filings)
        who = reports.ticker or reports.company
        if old is None:
            raise ValueError(f"no earlier report under this filer: {who}'s {name_of(new)} is the "
                             f"first {new.form} in its filing index")
        texts = {f.accession: self._store.load(f.accession) for f in (new, old, *more)}
        gone = [name_of(f) for f in (new, old) if texts[f.accession] is None]
        if gone:
            for f in (new, old):
                _check_html(f)
            raise NotStoredError(f"the text of {who}'s {' and '.join(gone)} isn't stored", FIX)
        also = tuple(f for f in more if texts[f.accession] is not None)
        result = compare_texts(texts[new.accession], texts[old.accession],
                               [(name_of(f), texts[f.accession]) for f in also])
        amendments = tuple(f for f in index.filings if f.form == f"{new.form}/A"
                           and _period(f) == _period(new))
        return Compared(reports, new, old, also,
                        tuple(name_of(f) for f in more if texts[f.accession] is None),
                        amendments, self._store.stored([new.accession])[new.accession], result)

    # --------------------------------------------------------------- fetch
    def plan(self, identifier: str, accession: str = "") -> list[Step]:
        """The fetch as steps (module docstring). Raises ``ValueError``
        without an identity or an identifier."""
        ident = identifier.strip().upper()
        if not ident:
            raise ValueError("enter a ticker or CIK")
        if not self.has_identity:
            raise ValueError(NO_IDENTITY)
        return [Step(f"{ident}'s filing index", 0.0, lambda: self._index_step(ident, accession))]

    def _index_step(self, identifier: str, accession: str) -> StepResult:
        reports = self._reports(self._fundamentals.filings(identifier, refresh=True))
        if accession:
            chosen = [reports.pick(accession=accession)]
        else:
            chosen = [f for f in (next((f for f in reports.filings if f.form == form), None)
                                  for form in FORMS) if f is not None]
        wanted: dict[str, Filing] = {}
        for report in chosen:
            old, more = against(report, reports.filings)
            wanted.update((f.accession, f) for f in (report, old, *more) if f is not None)
        missing = [f for f in wanted.values() if f.accession not in reports.stored]
        fetched = [f for f in missing if is_html(f)]
        note = f"{reports.company}: {len(fetched)} report{'' if len(fetched) == 1 else 's'} to fetch"
        if len(fetched) < len(missing):
            note += (f"; {', '.join(name_of(f) for f in missing if not is_html(f))} "
                     "filed as plain text, which can't be read")
        return StepResult(note, tuple(
            Step(name_of(f), 0.0, lambda f=f: self._document_step(reports.cik, f))
            for f in fetched))

    def _document_step(self, cik: int, filing: Filing) -> StepResult:
        payload = self._sec().get(filing.document_url(cik))
        try:
            text = read_filing(payload.decode("utf-8", "replace"), filing.form)
        except ValueError as exc:
            raise UnreadableReport(f"the {name_of(filing)} couldn't be read: {exc}") from exc
        self._store.save(filing.accession, text, self._now())
        _logger.info("filing compare: %s stored, %d paragraphs", filing.accession,
                     len(text.parts))
        return StepResult(f"{name_of(filing)} stored")

    def _sec(self) -> SecClient:
        if self._client is None:
            self._client = self._client_factory(self._identity)
        return self._client


def _check_html(filing: Filing) -> None:
    if not is_html(filing):
        raise UnreadableReport(f"the {name_of(filing)} was filed as plain text, which can't be "
                               "read: only HTML reports are")


def fatal(exc: Exception) -> bool:
    """A chain stops on an SEC error or a bad plan. A report that can't be
    read is noted, and the next one fetched."""
    return isinstance(exc, (SecError, ValueError)) and not isinstance(exc, UnreadableReport)
