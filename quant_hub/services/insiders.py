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

- **``plan_history(back_to_2006)``** (S4b, D147) loads the SEC's quarterly
  insider files: the listing page, then each missing quarter newest first,
  the last ``HISTORY_YEARS`` years unless asked for all; each stored
  through ``providers/sec_insider_datasets.parse_quarter`` and recorded.
- **``across(days)``** is the view across companies from the store.

Every call runs on the TaskRunner. Nothing fetches at launch.
"""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta

from quant_hub.data.filings import Filing
from quant_hub.data.insiders import (
    INSIDER_FORMS,
    CompanyActivity,
    Effective,
    OwnershipFiling,
    Totals,
    effective,
    monthly,
    months_before,
    totals,
)
from quant_hub.data.insiders import across as rank_across
from quant_hub.providers.sec_edgar import SecClient, SecError
from quant_hub.providers.sec_insider_datasets import (
    LISTING_URL,
    DataSetError,
    Quarter,
    listing,
    parse_quarter,
)
from quant_hub.providers.sec_insider_datasets import SOURCE as _DATA_SET_SOURCE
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
HISTORY_YEARS = 3         # S4b, Review B: "Fetch history" without "Back to 2006"
DATA_SET = _DATA_SET_SOURCE   # a filing's source from the quarterly files; pages read it here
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
    index_fetched_at: datetime | None           # None: known only from the quarterly files
    note: str = ""

    @property
    def window_start(self) -> date:
        return months_before(self.as_of, 12 * WINDOW_YEARS)

    def totals(self, months: int) -> Totals:
        return totals(self.counted.filings, self.as_of, months)

    def monthly(self) -> list[tuple[str, float, float]]:
        return monthly(self.counted.filings)


@dataclass(frozen=True)
class Across:
    """The view across companies (S4b, Review G)."""

    start: date                                   # exclusive
    end: date                                     # inclusive: the data's last day
    rows: tuple[CompanyActivity, ...] = field(repr=False)
    companies: int                                # before the filters
    quarters: tuple[str, ...]                     # the quarterly files loaded
    has_ticker_map: bool                          # whether "listed" can be told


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
        """From the store only. Without the company's filing index (S1), its
        filings from the quarterly files still show (S4b, D147 as built): a
        CIK, or a symbol as filed. Raises ``ValueError`` when neither the
        index nor any filing is stored (press Fetch insiders)."""
        try:
            return self._view(self._fundamentals.filings(identifier, refresh=False))
        except ValueError as exc:
            ident = identifier.strip().upper()
            cik = int(ident) if ident.isdigit() else self._store.issuer_for_symbol(ident)
            stored = tuple(self._store.filings(cik)) if cik is not None else ()
            if not stored:
                raise exc from None
            return self._stored_view(cik, stored)

    def stored(self, cik: int) -> tuple[OwnershipFiling, ...]:
        """The company's stored insider filings, as filed (EVT, D148): the
        store only, without the index ``load`` reads."""
        return tuple(self._store.filings(cik))

    def _stored_view(self, cik: int, stored: tuple[OwnershipFiling, ...]) -> CompanyInsiders:
        """A company known only by its stored filings (the quarterly files)."""
        latest = max(stored, key=lambda f: f.order)
        ticker = self._fundamentals.tickers_by_cik().get(cik) or (
            latest.symbol if latest.symbol not in ("", "NONE") else None)
        return CompanyInsiders(
            cik, latest.issuer_name, ticker, self._today(), stored, effective(stored), (), 0,
            self._store.fetched(cik), None,
            "from the SEC's quarterly files only: Fetch insiders adds the filing index and "
            "the latest months")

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
        return StepResult(f"{index.profile.name}: {len(missing):,} insider filing"
                          f"{'' if len(missing) == 1 else 's'} to fetch since {start}", more)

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

    # ------------------------------------------------- history (S4b, D147)
    def plan_history(self, back_to_2006: bool = False) -> list[Step]:
        """The quarterly files as steps (S4b, Review I): the listing page,
        then each missing quarter, newest first; the last
        ``HISTORY_YEARS`` years unless ``back_to_2006``. Raises
        ``ValueError`` without an identity."""
        if not self.has_identity:
            raise ValueError(NO_IDENTITY)
        return [Step("the SEC's list of quarterly insider files", 0.0,
                     lambda: self._listing_step(back_to_2006))]

    def _listing_step(self, back_to_2006: bool) -> StepResult:
        quarters = listing(self._sec().get(LISTING_URL).decode("utf-8", "replace"))
        if not quarters:
            raise DataSetError("the SEC's listing page links to no quarterly insider files")
        loaded = self._store.quarters()
        since = months_before(self._today(), 12 * HISTORY_YEARS)
        first = Quarter(since.year, (since.month - 1) // 3 + 1)
        wanted = [q for q in quarters if q.key not in loaded
                  and (back_to_2006 or (q.year, q.quarter) >= (first.year, first.quarter))]
        more = tuple(Step(f"{q.label}" + (f" ({q.size_mb:.1f} MB)" if q.size_mb else ""), 0.0,
                          lambda q=q: self._quarter_step(q)) for q in wanted)
        return StepResult(f"{len(wanted)} quarterly files to load ({len(quarters)} listed, "
                          f"{len(loaded)} loaded)", more)

    def _quarter_step(self, quarter: Quarter) -> StepResult:
        payload = self._sec().get(quarter.url)
        imported = parse_quarter(payload, self._store.xml_accessions())
        self._store.save(imported.filings, self._now())
        self._store.record_quarter(quarter.key, quarter.url, self._now(),
                                   hashlib.sha256(payload).hexdigest(), len(imported.filings),
                                   imported.kept_lines)
        return StepResult(f"{quarter.label}: {len(imported.filings):,} filings with "
                          f"{imported.kept_lines:,} open-market lines from "
                          f"{imported.issuers:,} companies")

    def across(self, days: int, listed_only: bool = True, min_buyers: int = 0) -> Across:
        """The view across companies (S4b, Review G), from the store only:
        open-market trades in the ``days`` before the newest quarterly
        file's last day (or the latest filing stored, before any file is
        loaded), ranked by buyers, then dollars bought. Without a stored SEC
        ticker map, "listed" can't be told, so ``listed_only`` is set aside
        and ``Across.has_ticker_map`` says so."""
        loaded = self._store.quarters()
        if loaded:
            newest = max(loaded)
            through = Quarter(int(newest[:4]), int(newest[-1])).last_day
        else:
            through = self._store.latest_filed() or self._today().isoformat()
        end = date.fromisoformat(through)
        start = end - timedelta(days=days)
        tickers = self._fundamentals.tickers_by_cik()
        rows = [replace(r, ticker=tickers.get(r.cik, ""), listed=r.cik in tickers)
                for r in rank_across(self._store.activity_between(start.isoformat(),
                                                          end.isoformat()), start, end)]
        listed_only = listed_only and bool(tickers)
        shown = [r for r in rows if (r.listed or not listed_only) and r.buyers >= min_buyers]
        return Across(start, end, tuple(shown), len(rows), tuple(sorted(loaded)),
                      bool(tickers))

    def _sec(self) -> SecClient:
        if self._client is None:
            self._client = self._client_factory(self._identity)
        return self._client


def fatal(exc: Exception) -> bool:
    """A chain stops on an SEC error (the network, the identity) or a bad
    plan; an unreadable filing never reaches here (it's noted)."""
    return (isinstance(exc, (SecError, ValueError))
            and not isinstance(exc, (OwnershipError, DataSetError)))
