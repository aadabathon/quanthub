"""Insiders (S4a, D146): a company's Forms 3, 4 and 5, stored and summed.

``data/insiders.py`` has the design (Reviews A–I). This service:

- **``load(identifier)``** reads the store only: the company's index (S1,
  through ``FundamentalsService.filings``), its stored insider filings,
  the amendments matched (Review E), the Form 144 notices in the window,
  and how many insider filings in the window aren't stored yet.
- **``plan(identifier)``** is the fetch (Review H), as steps for the
  page's ``StepChain``. The first step refreshes the company's index from
  the SEC; it then returns the missing XML filings of the last
  ``WINDOW_YEARS`` years, newest first, as steps of ``STEP_SIZE``. Each
  step fetches its filings through ``SecClient.get`` (the identity and
  ten-a-second throttle) and stores them whole. A filing that can't be
  read is noted and skipped; an SEC error stops the chain, after saving
  what the step had already read.

Every call runs on the TaskRunner. Nothing fetches at launch.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime

from quant_hub.data.filings import Filing
from quant_hub.data.insiders import (
    INSIDER_FORMS,
    Effective,
    OwnershipFiling,
    Totals,
    effective,
    monthly,
    months_before,
    totals,
)
from quant_hub.providers.sec_edgar import SecClient, SecError
from quant_hub.providers.sec_insiders import (
    OwnershipError,
    document_url,
    parse_ownership,
)
from quant_hub.services.fundamentals import CompanyFilings, FundamentalsService
from quant_hub.services.market_summary import Step, StepResult
from quant_hub.storage.insider_store import InsiderStore

_logger = logging.getLogger(__name__)

WINDOW_YEARS = 2          # Review B: the first fetch's reach
STEP_SIZE = 25            # Review H: filings a step
NOTICE_FORMS = frozenset({"144", "144/A"})
NO_IDENTITY = ('fetching insiders needs your SEC identity: add [sec] identity = "Your Name '
               'you@example.com" to settings.toml and restart')


@dataclass(frozen=True)
class CompanyInsiders:
    """What the Insiders page and DES's card show for one company."""

    cik: int
    name: str
    ticker: str | None
    as_of: date
    stored: tuple[OwnershipFiling, ...] = field(repr=False)   # every stored filing
    counted: Effective = field(repr=False)                     # amendments in place
    notices: tuple[Filing, ...] = field(repr=False)            # Form 144s in the window
    missing: int                                               # in the window, not stored
    fetched_at: datetime | None
    index_fetched_at: datetime
    note: str = ""

    @property
    def window_start(self) -> date:
        return months_before(self.as_of, 12 * WINDOW_YEARS)

    def totals(self, months: int) -> Totals:
        return totals(self.counted.filings, self.as_of, months)

    def monthly(self) -> list[tuple[str, float, float]]:
        return monthly(self.counted.filings)


class InsiderService:
    def __init__(self, store: InsiderStore, fundamentals: FundamentalsService, identity: str,
                 client_factory: Callable[[str], SecClient] = SecClient,
                 now: Callable[[], datetime] = datetime.now,
                 today: Callable[[], date] = date.today) -> None:
        self._store = store
        self._fundamentals = fundamentals
        self._identity = identity.strip()
        self._client_factory = client_factory
        self._client: SecClient | None = None
        self._now = now
        self._today = today

    @property
    def has_identity(self) -> bool:
        return bool(self._identity)

    # ---------------------------------------------------------------- read
    def load(self, identifier: str) -> CompanyInsiders:
        """From the store only. Raises ``ValueError`` when the company's
        index isn't stored (press Fetch insiders)."""
        return self._view(self._fundamentals.filings(identifier, refresh=False))

    def _view(self, index: CompanyFilings) -> CompanyInsiders:
        as_of = self._today()
        start = months_before(as_of, 12 * WINDOW_YEARS).isoformat()
        stored = tuple(self._store.filings(index.cik))
        have = {f.accession for f in stored}
        missing = sum(1 for f in self._wanted(index, start) if f.accession not in have)
        notices = tuple(sorted((f for f in index.filings
                                if f.form in NOTICE_FORMS and f.filed >= start),
                               key=lambda f: (f.filed, f.accession), reverse=True))
        return CompanyInsiders(index.cik, index.profile.name, index.ticker, as_of, stored,
                               effective(stored), notices, missing,
                               self._store.fetched(index.cik), index.fetched_at, index.note)

    @staticmethod
    def _wanted(index: CompanyFilings, start: str) -> list[Filing]:
        """The index's XML insider filings in the window, newest first."""
        return sorted((f for f in index.filings
                       if f.form in INSIDER_FORMS and f.filed >= start
                       and f.primary_document.lower().endswith(".xml")),
                      key=lambda f: (f.filed, f.accepted, f.accession), reverse=True)

    # --------------------------------------------------------------- fetch
    def plan(self, identifier: str) -> list[Step]:
        """The fetch as steps (module docstring). Raises ``ValueError``
        without an identity or an identifier."""
        ident = identifier.strip().upper()
        if not ident:
            raise ValueError("enter a ticker or CIK")
        if not self.has_identity:
            raise ValueError(NO_IDENTITY)
        return [Step(f"{ident}'s filing index", 0.0, lambda: self._index_step(ident))]

    def _index_step(self, identifier: str) -> StepResult:
        index = self._fundamentals.filings(identifier, refresh=True)
        start = months_before(self._today(), 12 * WINDOW_YEARS).isoformat()
        have = self._store.accessions(index.cik)
        missing = [f for f in self._wanted(index, start) if f.accession not in have]
        more = tuple(
            Step(f"insider filings {i + 1}–{i + len(batch)} of {len(missing)}", 0.0,
                 lambda batch=batch: self._fetch(index.cik, batch))
            for i, batch in ((i, missing[i:i + STEP_SIZE])
                             for i in range(0, len(missing), STEP_SIZE)))
        return StepResult(f"{index.profile.name}: {len(missing):,} insider filings to fetch "
                          f"since {start}", more)

    def _fetch(self, cik: int, filings: list[Filing]) -> StepResult:
        parsed: list[OwnershipFiling] = []
        unreadable: list[str] = []
        try:
            for f in filings:
                payload = self._sec().get(document_url(cik, f.accession, f.primary_document))
                try:
                    parsed.append(parse_ownership(payload, f.accession, f.filed, f.accepted))
                except OwnershipError as exc:
                    unreadable.append(f.accession)
                    _logger.warning("insiders: %s", exc)
        finally:
            if parsed:
                self._store.save(parsed, self._now())
        note = f"{len(parsed)} stored"
        if unreadable:
            note += f", {len(unreadable)} unreadable ({', '.join(unreadable[:3])})"
        return StepResult(note)

    def _sec(self) -> SecClient:
        if self._client is None:
            self._client = self._client_factory(self._identity)
        return self._client


def fatal(exc: Exception) -> bool:
    """A chain stops on an SEC error (the network, the identity) or a bad
    plan; an unreadable filing never reaches here (it's noted)."""
    return isinstance(exc, (SecError, ValueError)) and not isinstance(exc, OwnershipError)
