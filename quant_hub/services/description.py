"""The Description page's work (DES, D141): every part a company's
description gathers, each read on its own (``data/description.py``).

- **The SEC's parts** come through ``FundamentalsService``: the statements
  and cover page (``statements``), then the profile and filing index
  (``filings``).
- **Massive's parts** come through ``CorporateActionsService``: the
  dividends, then the short interest; and through ``ExtrasService`` (X,
  D171): the free float (refetched when a week old) and the peers
  (refetched when 30 days old).
- **What you've said** is your alerts on the ticker and the decisions about
  it (``services/said.py``, D192), from the store on either button.
- **The closes** are the ticker's stored closes as quoted
  (``WorkstationService.quoted_closes``).
- **β** is the Regression service's fit of the ticker on SPY: two years
  of weekly simple returns on adjusted closes, with no leads or lags
  (section 2).

"Show" (``refresh=False``) reads the store with no network. "Fetch all"
(``refresh=True``) fetches each source first: the SEC with its identity,
Massive with its key. A part that can't be had says why in its ``Part``,
and the others still load (section 6). Without a Massive key, the stored
dividends and short interest show, and the note says the fetch was
skipped.

Runs on the task-worker thread (database, and the network on a fetch).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Generic, TypeVar

import pandas as pd

from quant_hub.data.return_distribution import Frequency
from quant_hub.providers.massive import MassiveError
from quant_hub.providers.sec_edgar import SecError, parse_identifier
from quant_hub.services.corporate_actions import (
    NO_KEY,
    CorporateActionsService,
    CorporateData,
)
from quant_hub.services.fundamentals import (
    CompanyFilings,
    CompanyStatements,
    FundamentalsService,
)
from quant_hub.services.insiders import CompanyInsiders, InsiderService
from quant_hub.services.massive_extras import ExtrasService, FloatData, PeersData
from quant_hub.services.not_stored import NotStoredError
from quant_hub.services.regression import (
    BARS,
    DAILY_BARS,
    NO_SHIFTS,
    RegressionRequest,
    RegressionService,
    RegressorSpec,
    SeriesChoice,
)
from quant_hub.services.said import Said
from quant_hub.services.workstation import WorkstationService
from quant_hub.storage.bar_store import StorageError
from quant_hub.storage.desk_store import DeskStoreError

_logger = logging.getLogger(__name__)

T = TypeVar("T")

BENCHMARK = "SPY"
#: β's setting (section 2): two years of weekly returns, no leads or lags.
BETA_WINDOW, BETA_FREQUENCY = "2Y", Frequency.WEEK
STATEMENT_QUARTERS = 4          # the trailing twelve months (the service keeps 4 more)
_FAILURES = (ValueError, SecError, MassiveError)
_UNREADABLE = (ValueError, StorageError, DeskStoreError)      # what you've said


@dataclass(frozen=True)
class Part(Generic[T]):
    """One part of the description: its value, or None and why. With a
    value, ``note`` is a caveat (a failed refresh served from the store,
    a skipped fetch), or ""."""

    value: T | None
    note: str = ""


@dataclass(frozen=True)
class Beta:
    """β against the benchmark (section 2): raw with its Newey–West error,
    Blume-adjusted, R², the weeks and their dates."""

    target: str
    benchmark: str
    beta: float
    error: float
    adjusted: float
    adjusted_error: float
    r2: float
    weeks: int
    first: date
    last: date


@dataclass(frozen=True)
class Description:
    """Everything the Description page lays out."""

    identifier: str
    ticker: str | None
    statements: Part[CompanyStatements]
    filings: Part[CompanyFilings]
    dividends: Part[CorporateData]
    short_interest: Part[CorporateData]
    beta: Part[Beta]
    closes: pd.Series | None = field(repr=False)
    closes_note: str
    insiders: Part[CompanyInsiders] = Part(None, "")      # S4a, D146: the store only
    free_float: Part[FloatData] = Part(None, "")          # X, D171
    peers: Part[PeersData] = Part(None, "")               # X, D171
    said: Part[tuple[Said, ...]] = Part(None, "")         # D192: the store only

    @property
    def company(self) -> str:
        """The company's name from the SEC, else the identifier."""
        if self.filings.value is not None:
            return self.filings.value.profile.name
        if self.statements.value is not None:
            return self.statements.value.company
        return self.identifier


class DescriptionService:
    def __init__(self, fundamentals: FundamentalsService, corporate: CorporateActionsService,
                 workstation: WorkstationService, regression: RegressionService,
                 insiders: InsiderService | None = None,
                 extras: ExtrasService | None = None,
                 said: Callable[[str], tuple[Said, ...]] | None = None) -> None:
        self._fundamentals = fundamentals
        self._said = said
        self._extras = extras
        self._insiders = insiders
        self._corporate = corporate
        self._workstation = workstation
        self._regression = regression

    @property
    def has_identity(self) -> bool:
        return self._fundamentals.has_identity

    @property
    def has_key(self) -> bool:
        return self._corporate.has_key

    def load(self, identifier: str, refresh: bool = False) -> Description:
        """Each part from the store, or fetched first on ``refresh``
        (module docstring). Raises ``ValueError`` only for an empty
        identifier."""
        ident = identifier.strip().upper()
        if not ident:
            raise ValueError("enter a ticker or CIK")
        statements = _part(lambda: self._fundamentals.statements(
            ident, refresh, quarters=STATEMENT_QUARTERS, years=1))
        filings = _part(lambda: self._fundamentals.filings(ident, refresh))
        if statements.value is not None and statements.value.note:
            statements = Part(statements.value, statements.value.note)
        if filings.value is not None and filings.value.note:
            filings = Part(filings.value, filings.value.note)
        ticker = _ticker(ident, statements.value, filings.value)
        if ticker is None:
            why = "no ticker for this company: look it up by ticker"
            dividends = short_interest = beta = free_float = peers = said = Part(None, why)
            closes, closes_note = None, why
        else:
            fetch = refresh and self._corporate.has_key
            skipped = f"not fetched: {NO_KEY}" if refresh and not fetch else ""
            dividends = _corporate(lambda: self._corporate.dividends(ticker, fetch), skipped)
            short_interest = _corporate(lambda: self._corporate.short_interest(ticker, fetch),
                                        skipped)
            closes, closes_note = self._workstation.quoted_closes(ticker)
            beta = _part(lambda: self.beta(ticker))
            free_float, peers = self._extras_parts(ticker, fetch, skipped)
            said = (Part((), "") if self._said is None else
                    _part(lambda: self._said(ticker), _UNREADABLE))
        # Insiders come from the store only: fetching them is INS's chain (D146).
        insiders = (_part(lambda: self._insiders.load(ident)) if self._insiders is not None
                    else Part(None, "insiders aren't available here"))
        return Description(ident, ticker, statements, filings, dividends, short_interest, beta,
                           closes, closes_note, insiders, free_float, peers, said)

    def _extras_parts(self, ticker: str, fetch: bool,
                      skipped: str) -> tuple[Part[FloatData], Part[PeersData]]:
        """The free float and the peers (X), each fetched first when
        ``fetch`` and stale (``ExtrasService``)."""
        extras = self._extras
        if extras is None:
            why = "Massive's extras aren't available here"
            return Part(None, why), Part(None, why)
        found = (_part(lambda: extras.free_float(ticker, fetch)),
                 _part(lambda: extras.peers(ticker, fetch)))
        return tuple(Part(p.value, "; ".join(n for n in (p.value.note, skipped) if n))
                     if p.value is not None else p for p in found)

    def beta(self, ticker: str) -> Beta:
        """The ticker's β on SPY at section 2's setting. Raises
        ``ValueError`` with what to do when it can't be fitted."""
        choices = self._regression.choices()
        target = self._key(choices, ticker)
        benchmark = self._key(choices, BENCHMARK)
        if target is None:
            raise ValueError(f"no stored daily bars for {ticker}: sync them on the Regression "
                             "page")
        if benchmark is None:
            raise ValueError(f"{BENCHMARK} isn't stored: sync it on the Regression page")
        if ticker.upper() == BENCHMARK:
            raise ValueError(f"{BENCHMARK} is the benchmark, so its β is 1 by definition")
        request = RegressionRequest(target, (RegressorSpec(benchmark),), window=BETA_WINDOW,
                                    frequency=BETA_FREQUENCY, shift_mode=NO_SHIFTS)
        try:
            result = self._regression.run(request)
        except ValueError as exc:
            raise ValueError(f"{exc}: β needs two years of weekly returns (sync more history "
                             "on the Regression page)") from None
        beta, error = result.fit.sum(benchmark)
        adjusted, adjusted_error = result.blume
        changes = result.aligned.changes.index
        return Beta(target, benchmark, beta, error, adjusted, adjusted_error, result.fit.fit.r2,
                    result.fit.fit.observations, result.aligned.calendar[0].date(),
                    changes[-1].date())

    def _key(self, choices: list[SeriesChoice], symbol: str) -> str | None:
        """The picker key of ``symbol``'s daily bars, from the source
        reaching latest; None when none are stored."""
        found = [c for c in choices if c.kind == BARS and c.name.upper() == symbol.upper()]
        if len(found) <= 1:
            return found[0].key if found else None
        last = {}
        for s in self._workstation.stored_series(DAILY_BARS):
            if s.symbol.upper() == symbol.upper():
                last[s.source] = max(last.get(s.source, s.last), s.last)
        return max(found, key=lambda c: last.get(c.source, datetime.min)).key


#: The fix a missing part names: this page's own button, which fetches every
#: part, not the service's ("press Fetch from SEC" is on Financials, G5b).
FETCH_ALL = "press Fetch all"


def _part(load: Callable[[], T], failures: tuple[type[Exception], ...] = _FAILURES) -> Part[T]:
    try:
        return Part(load())
    except failures as exc:
        _logger.info("description: %s", exc)
        return Part(None, exc.fixed_by(FETCH_ALL) if isinstance(exc, NotStoredError)
                    else str(exc))


def _corporate(load: Callable[[], CorporateData], skipped: str) -> Part[CorporateData]:
    part = _part(load)
    if part.value is None:
        return part
    return Part(part.value, "; ".join(n for n in (part.value.note, skipped) if n))


def _ticker(ident: str, statements: CompanyStatements | None,
            filings: CompanyFilings | None) -> str | None:
    """The ticker as typed, else the one the SEC's data gives a CIK."""
    try:
        parsed = parse_identifier(ident)
    except ValueError:
        parsed = None
    if isinstance(parsed, str):
        return parsed
    for found in (statements, filings):
        if found is not None and found.ticker:
            return found.ticker.upper()
    return None
