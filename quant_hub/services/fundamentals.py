"""Company fundamentals for the DCF, from the SEC, kept in the store (W5).

``FundamentalsService.history`` turns a ticker or CIK into a
``FinancialHistory``:

1. **Resolve.** A CIK is used as given; a ticker goes through the SEC's
   ticker map, kept in the store and refreshed when a week old (new
   listings), or when a ticker isn't in it. Massive's spelling of a share
   class works too: BRK.B is the map's BRK-B (``data/names.py``, D176).
2. **Facts.** The filer's stored facts serve when they're under a day old;
   otherwise (or on ``refresh``) companyfacts is fetched, flattened to the
   concepts the mapping and the statements read (``data/statements.py``), and stored in place of the old ones. Filings
   arrive a few times a quarter, so a day-old copy can only have missed a
   filing made since; Refresh fetches at once. A failed fetch serves the
   stored copy when there is one, and says so in ``sources``.
3. **Map.** ``providers.sec_edgar.history_from_facts``: offline, so a
   mapping fix applies to stored facts without refetching.

The SEC identity (``[sec] identity`` in settings) is needed only to fetch:
with stored facts the page works offline without one. Runs on the
task-worker thread (network and database).

``FundamentalsService.statements`` serves the Financials page (FA2, D136):
the same facts as ``data.statements``' quarterly and yearly statements. It
fetches only when asked (``refresh``, "Fetch from SEC"). Otherwise it reads
the store, and resolves a ticker through the stored map without the
network. Facts stored before the statements' catalog existed hold only
the DCF's concepts, and the result says so: a refetch fills them.

``FundamentalsService.filings`` serves the Filings page (S1, CF, D139):
the filer's profile and filing index from the SEC's submissions API, read
from the store, or fetched first on ``refresh``, with the same identity,
offline lookup and fallback.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from quant_hub.data.filings import (
    CompanyProfile,
    Filing,
    filings_from_submissions,
    profile_from_submissions,
)
from quant_hub.data.fundamentals import Fact, FinancialHistory
from quant_hub.data.names import sec_spelling
from quant_hub.data.statements import CONCEPTS, Statements, quarterly, yearly
from quant_hub.providers.sec_edgar import (
    COVER_FLOAT,
    COVER_SHARES,
    DCF_WANTED,
    SecClient,
    SecError,
    facts_from_companyfacts,
    history_from_facts,
    parse_identifier,
)
from quant_hub.services.not_stored import NotStoredError
from quant_hub.storage.fundamentals_store import FundamentalsStore

_logger = logging.getLogger(__name__)

FACTS_STALE_AFTER = timedelta(days=1)       # module docstring: filings arrive quarterly
TICKERS_STALE_AFTER = timedelta(days=7)     # new listings
YEARS = 5                                   # fiscal years mapped, the original's default
STATEMENT_QUARTERS = 12                     # the Financials page's columns (plan, FA2)
STATEMENT_YEARS = 10
# Concepts only the statements read: stored facts with none of them predate FA1.
_STATEMENT_ONLY = CONCEPTS - {c for _taxonomy, c in DCF_WANTED}
NO_IDENTITY = ('set [sec] identity = "Your Name you@example.com" in settings.toml, then '
               "restart: the SEC asks programs that download its filings to say who is asking")


@dataclass(frozen=True)
class CompanyStatements:
    """A company's statements for the Financials page. ``quarterly`` and
    ``yearly`` hold four more quarters and one more year than the page
    shows, for year-over-year growth (``data.statements.ratios``). ``note``
    is a failed refresh, or stored facts that predate the statements."""

    cik: int
    company: str
    ticker: str | None
    fetched_at: datetime
    quarterly: Statements = field(repr=False)
    yearly: Statements = field(repr=False)
    note: str = ""
    # The cover page's shares outstanding, each as filed (the Earnings
    # matrix's market cap, EM, D138).
    cover_shares: tuple[Fact, ...] = field(default=(), repr=False)
    # The cover page's public float, each as filed (DES, D141).
    cover_float: tuple[Fact, ...] = field(default=(), repr=False)


@dataclass(frozen=True)
class CompanyFilings:
    """A filer's profile and filing index for the Filings page, latest
    filed first. ``note`` is a failed refresh, or ""."""

    cik: int
    profile: CompanyProfile
    filings: tuple[Filing, ...] = field(repr=False)
    fetched_at: datetime
    ticker: str | None = None
    note: str = ""


class FundamentalsService:
    def __init__(self, store: FundamentalsStore, identity: str,
                 client_factory: Callable[[str], SecClient] = SecClient,
                 now: Callable[[], datetime] = datetime.now) -> None:
        self._store = store
        self._identity = identity.strip()
        self._client_factory = client_factory
        self._client: SecClient | None = None
        self._now = now

    @property
    def has_identity(self) -> bool:
        return bool(self._identity)

    def fetch_tickers(self) -> int:
        """The SEC's company ticker map now (one request), in place of the
        stored one; how many tickers. Raises ``SecError``."""
        tickers = self._sec().tickers()
        self._store.save_tickers(tickers, self._now())
        return len(tickers)

    def tickers_by_cik(self) -> dict[int, str]:
        """The stored SEC ticker map by CIK (S4b, D147). No network."""
        return self._store.tickers_by_cik()

    def history(self, identifier: str, refresh: bool = False,
                years: int = YEARS) -> FinancialHistory:
        """The module docstring's three steps. Raises ``SecError`` (network,
        identity) or ``ValueError`` (an identifier that names nothing)."""
        cik, ticker = self._resolve(identifier)
        filer = self._store.filer(cik)
        stale = filer is None or self._now() - filer[1] > FACTS_STALE_AFTER
        note = ""
        if refresh or stale:
            filer, note = self._fetch(cik, filer)
        name, fetched_at = filer
        hist = history_from_facts(self._store.facts(cik), years, cik=cik, company=name,
                                  ticker=ticker or self._store.ticker_for(cik))
        hist.note_source("data", f"SEC companyfacts, fetched {fetched_at:%Y-%m-%d %H:%M}"
                         + (f"; {note}" if note else ""))
        return hist

    def statements(self, identifier: str, refresh: bool = False,
                   quarters: int = STATEMENT_QUARTERS,
                   years: int = STATEMENT_YEARS) -> CompanyStatements:
        """The company's statements from its stored facts (module
        docstring), fetched first only on ``refresh``. Raises ``SecError``
        (a fetch) or ``ValueError`` (nothing stored, or an unknown ticker)."""
        cik, ticker = self._resolve(identifier, fetch_tickers=refresh)
        filer = self._store.filer(cik)
        note = ""
        if refresh:
            filer, note = self._fetch(cik, filer)
        elif filer is None:
            raise NotStoredError(f"no SEC filings stored for {identifier.strip().upper()}",
                                 "press Fetch from SEC")
        name, fetched_at = filer
        facts = self._store.facts(cik)
        if (not refresh and any(f.taxonomy == "us-gaap" for f in facts)
                and not any(f.concept in _STATEMENT_ONLY for f in facts)):
            note = (f"the facts stored on {fetched_at:%Y-%m-%d} hold only what the DCF reads: "
                    "Fetch from SEC to fill the statements")
        cover = tuple(f for f in facts if (f.taxonomy, f.concept) == COVER_SHARES
                      and f.start is None)
        floats = tuple(f for f in facts if (f.taxonomy, f.concept) == COVER_FLOAT
                       and f.start is None)
        return CompanyStatements(cik, name, ticker or self._store.ticker_for(cik), fetched_at,
                                 quarterly(facts, quarters + 4), yearly(facts, years + 1), note,
                                 cover, floats)

    def cover_shares(self, ticker: str) -> tuple[Fact, ...]:
        """The cover page's shares outstanding as filed, from the store only
        (Holders, HDSa): none when the ticker isn't in the stored map or
        its facts aren't stored."""
        found = self._ticker(ticker.strip().upper())
        if found is None:
            return ()
        return tuple(f for f in self._store.facts(found[0])
                     if (f.taxonomy, f.concept) == COVER_SHARES and f.start is None)

    def filings(self, identifier: str, refresh: bool = False) -> CompanyFilings:
        """The filer's profile and filing index (module docstring), fetched
        first only on ``refresh``. Raises ``SecError`` (a fetch with nothing
        stored) or ``ValueError`` (nothing stored, or an unknown ticker)."""
        cik, ticker = self._resolve(identifier, fetch_tickers=refresh)
        stored = self._store.profile(cik)
        note = ""
        if refresh:
            try:
                doc, older = self._sec().submissions(cik)
                profile = profile_from_submissions(doc)
                filings = filings_from_submissions(doc, older)
                kept = self._store.save_submissions(profile, filings, self._now())
                _logger.info("SEC filings for %s (CIK %d): %d kept", profile.name, cik, kept)
                stored = self._store.profile(cik)
            except SecError as exc:
                if stored is None:
                    raise
                note = (f"refresh failed ({exc}); serving the copy fetched "
                        f"{stored[1]:%Y-%m-%d %H:%M}")
                _logger.warning("filings: %s", note)
        elif stored is None:
            raise NotStoredError(f"no SEC filing index stored for {identifier.strip().upper()}",
                                 "press Fetch from SEC")
        profile, fetched_at = stored
        # A ticker the map now gives another company isn't this one's any more.
        ticker = ticker or next((t for t in profile.tickers
                                 if (self._ticker(t) or (cik,))[0] == cik), None) \
            or self._store.ticker_for(cik)
        return CompanyFilings(cik, profile, tuple(self._store.filings(cik)), fetched_at,
                              ticker, note)

    def _fetch(self, cik: int, filer: tuple[str, datetime] | None
               ) -> tuple[tuple[str, datetime], str]:
        """Fetch and store the filer's facts: the filer's record and a note,
        "" or a failed refresh served from the stored copy."""
        try:
            doc = self._sec().companyfacts(cik)
            facts = facts_from_companyfacts(doc)
            name = str(doc.get("entityName") or (filer[0] if filer else f"CIK {cik}"))
            kept = self._store.save_facts(cik, name, facts, self._now())
            _logger.info("SEC facts for %s (CIK %d): %d kept", name, cik, kept)
            return self._store.filer(cik), ""
        except SecError as exc:
            if filer is None:
                raise
            note = f"refresh failed ({exc}); serving the copy fetched {filer[1]:%Y-%m-%d %H:%M}"
            _logger.warning("fundamentals: %s", note)
            return filer, note

    def _resolve(self, identifier: str, fetch_tickers: bool = True) -> tuple[int, str | None]:
        """A CIK as given, or a ticker through the stored map. The map is
        refreshed when a week old or missing the ticker, unless
        ``fetch_tickers`` is False (the Financials page's offline read)."""
        parsed = parse_identifier(identifier)
        if isinstance(parsed, int):
            return parsed, None
        fetched = self._store.tickers_fetched_at()
        found = self._ticker(parsed)
        if not fetch_tickers:
            if found is None:
                raise NotStoredError(f"{parsed} isn't in the stored SEC ticker map",
                                     "Fetch from SEC updates it", "use the CIK")
            return found[0], parsed
        if found is None or fetched is None or self._now() - fetched > TICKERS_STALE_AFTER:
            try:
                self.fetch_tickers()
                found = self._ticker(parsed)
            except SecError:
                if found is None:
                    raise
        if found is None:
            raise ValueError(f"no SEC filer has the ticker {parsed!r}: try its CIK")
        return found[0], parsed

    def _ticker(self, ticker: str) -> tuple[int, str] | None:
        """The stored map's CIK and name for ``ticker``, as typed or in the
        SEC's spelling (D176)."""
        return self._store.ticker(ticker) or self._store.ticker(sec_spelling(ticker))

    def _sec(self) -> SecClient:
        if not self._identity:
            raise SecError(NO_IDENTITY)
        if self._client is None:
            self._client = self._client_factory(self._identity)
        return self._client
