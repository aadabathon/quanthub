r"""IPOs: the offers, and how each traded after listing (X, IPO, D171).

Massive serves the offers (``/vX/reference/ipos``): each with its status,
its terms and its identifiers, from 2008, two years on the free plan.
Two years of listings were 681 offers on 2026-12-16, in one page: 367
common stocks, 290 blank-check companies (SPACs), 20 ADRs and 4 units
(``docs/godel-x-design.md``, section 3).

**The status,** as Massive gives it: ``rumor`` and ``pending`` before the
offer prices, ``new`` on the listing day, ``history`` after it,
``postponed``, ``withdrawn``, and ``direct_listing_process``. Upcoming
offers (rumored and pending) carry no listing date yet, or one ahead, so a
query by listing date misses them: the fetch asks for them by status. On
2026-12-17 that was 688 pending and 97 rumored, many of them stale: 314 of
the pending were last updated in 2024. So the window applies to them too,
by their newest date (``in_window``).

**An offer's key** in the store is its ISIN, else its CUSIP
(``us_code``), else its ticker and issuer: 2 of the 681 had neither
identifier. A fetch replaces the offer's row, so a pending offer fetched
again as listed is one row that changed. A stored upcoming offer that a
whole fetch no longer lists is dropped: it was withdrawn (a status the
fetch doesn't ask for), or it's now under another key, an ISIN it lacked.

**How it traded,** from S3's stored sessions (every US stock's day, as
traded, ``data/market_summary.py``), never fetched per row. With
:math:`d_1` the listing day and :math:`d_k` the :math:`k`-th NYSE session
from it (:math:`d_1` counted as the first), :math:`P` the final offer
price and :math:`C_k` the close on :math:`d_k`:

- **the first day:** the open, close and volume on :math:`d_1`;
- **the change after** :math:`k` **sessions,** for :math:`k \in \{1, 5,
  21\}` (a day, a week, a month): :math:`C_k / P - 1`. After one session
  it's the first day's pop.

A session is "not stored" when S3 hasn't stored it, and "not yet" when it
hasn't happened. Without a final price there's no change, only the first
day. The closes are as traded, so a split within the 21 sessions would
show as a move.
"""

from __future__ import annotations

import urllib.parse
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta

from quant_hub.data.filings import Filing
from quant_hub.data.trading_calendar import trading_days

STATUSES = ("rumor", "pending", "new", "history", "postponed", "withdrawn",
            "direct_listing_process")
STATUS_NAMES = {"rumor": "Rumored", "pending": "Pending", "new": "Listing today",
                "history": "Listed", "postponed": "Postponed", "withdrawn": "Withdrawn",
                "direct_listing_process": "Direct listing"}
UPCOMING = frozenset({"rumor", "pending"})
#: Shown only when the status filter asks for them.
SET_ASIDE = frozenset({"postponed", "withdrawn"})
#: Massive's ``security_type`` codes, by name; any other is "Other".
KINDS = {"CS": "Common stock", "SP": "SPAC", "ADRC": "ADR", "UNIT": "Unit"}
OTHER = "Other"
#: Sessions from the listing day: a day, a week, a month.
HORIZONS = (1, 5, 21)
#: How far back the window reaches, in days.
WINDOWS = {"1M": 31, "3M": 92, "1Y": 366, "2Y": 731}
EDGAR = "https://www.sec.gov/cgi-bin/browse-edgar"
FINAL_PROSPECTUS = "424B4"
REGISTRATIONS = ("S-1", "S-1/A", "F-1", "F-1/A")


@dataclass(frozen=True)
class Ipo:
    """One offer as Massive gives it. A field it omits is None or ""."""

    ticker: str
    issuer: str
    status: str
    listing_date: date | None = None
    announced: date | None = None
    last_updated: date | None = None
    isin: str = ""
    cusip: str = ""
    low: float | None = None              # the price range
    high: float | None = None
    final: float | None = None            # the final issue price
    min_shares: float | None = None
    max_shares: float | None = None
    offer_size: float | None = None       # dollars
    shares_outstanding: float | None = None
    lot_size: float | None = None
    currency: str = ""
    exchange: str = ""                    # a MIC, such as XNAS
    kind: str = ""                        # Massive's security_type
    description: str = ""

    @property
    def key(self) -> str:
        """The store's key (module docstring)."""
        return self.isin or self.cusip or f"{self.ticker}|{self.issuer}"

    @property
    def kind_name(self) -> str:
        return KINDS.get(self.kind, OTHER)

    @property
    def status_name(self) -> str:
        return STATUS_NAMES.get(self.status, self.status or "Unknown")

    @property
    def upcoming(self) -> bool:
        return self.status in UPCOMING

    @property
    def day(self) -> date | None:
        """The date the offer is filed under: listing, else announced,
        else last updated."""
        return self.listing_date or self.announced or self.last_updated


@dataclass(frozen=True)
class Session:
    """A stored session's figures for the listed ticker."""

    open: float
    close: float
    volume: float


@dataclass(frozen=True)
class Traded:
    """How an offer traded (module docstring). ``note`` says why a figure
    is missing, or is ""."""

    first: Session | None = None
    changes: Mapping[int, float | None] = field(default_factory=dict)
    sessions: tuple[date, ...] = ()       # the sessions due so far, up to 21
    missing: tuple[date, ...] = ()        # due and not stored
    note: str = ""

    @property
    def stored(self) -> bool:
        return self.first is not None

    def why(self, horizon: int) -> str:
        """Why the change after ``horizon`` sessions is missing, or ""."""
        return NOT_YET if 0 < len(self.sessions) < horizon else self.note


NOT_LISTED = "not listed yet"
NOT_STORED = "not stored: Backfill two years on Movers"
NO_FINAL = "no final price, so no change"
NOT_YET = "that session hasn't happened yet"


def due_sessions(listing: date, today: date, count: int = max(HORIZONS)) -> tuple[date, ...]:
    """The first ``count`` NYSE sessions from ``listing`` (counted as the
    first) that are on or before ``today``."""
    if listing > today:
        return ()
    days = [d for d in trading_days(listing, listing + timedelta(days=2 * count + 14))
            if d >= listing]
    return tuple(d for d in days[:count] if d <= today)


def traded(ipo: Ipo, stored: Mapping[date, Session], today: date) -> Traded:
    """How ``ipo`` traded, from ``stored``: its ticker's stored sessions by
    day (module docstring)."""
    if ipo.listing_date is None or ipo.upcoming or ipo.listing_date > today:
        return Traded(note=NOT_LISTED)
    due = due_sessions(ipo.listing_date, today)
    if not due:                                  # listed on a closed day: none due
        return Traded(note=NOT_LISTED)
    missing = tuple(d for d in due if d not in stored)
    first = stored.get(due[0])
    changes: dict[int, float | None] = {}
    for k in HORIZONS:
        session = stored.get(due[k - 1]) if len(due) >= k else None
        changes[k] = (None if session is None or not ipo.final
                      else session.close / ipo.final - 1.0)
    note = (NOT_STORED if first is None else NO_FINAL if not ipo.final
            else NOT_STORED if missing else "")
    return Traded(first, changes, due, missing, note)


def in_window(ipo: Ipo, window: str, today: date) -> bool:
    """Whether the offer is in the window, ``WINDOWS[window]`` days back.

    A listed offer goes by its day (``Ipo.day``). An upcoming one goes by
    its newest date, listing, announced or last updated: Massive's pending
    list holds offers that never priced (688 pending on 2026-12-17, 314 of
    them last updated in 2024), so an upcoming offer isn't shown in every
    window. One with no date at all can't be placed, so it isn't hidden."""
    if ipo.upcoming:
        dates = [d for d in (ipo.listing_date, ipo.announced, ipo.last_updated) if d]
        day = max(dates) if dates else None
    else:
        day = ipo.day
    return day is None or day >= today - timedelta(days=WINDOWS[window])


def edgar_url(cik: int | None, filings: Sequence[Filing], issuer: str) -> str:
    """Where a row opens on EDGAR. With the filer's stored filing index
    (Filings, S1), its latest 424B4, the final prospectus, else its latest
    S-1 or F-1 (amendments included). With a CIK and no index, EDGAR's list
    of the filer's 424B4s. Without a CIK, EDGAR's company search on the
    issuer's name."""
    if cik is not None:
        def latest(forms: tuple[str, ...]) -> Filing | None:
            found = [f for f in filings if f.form in forms]
            return max(found, key=lambda f: (f.filed, f.accession)) if found else None
        chosen = latest((FINAL_PROSPECTUS,)) or latest(REGISTRATIONS)
        if chosen is not None:
            return chosen.document_url(cik)
        return f"{EDGAR}?" + urllib.parse.urlencode(
            {"action": "getcompany", "CIK": str(int(cik)), "type": FINAL_PROSPECTUS,
             "dateb": "", "owner": "include", "count": "40"})
    return f"{EDGAR}?" + urllib.parse.urlencode(
        {"action": "getcompany", "company": issuer, "owner": "exclude"})
