"""Company events (EVT, D144): one dated timeline of what a company filed,
what its insiders did, its dividends, splits and short interest, and
what's ahead.

**Approved 2026-12-03 (D148),** every Review point as proposed. "As
built" at the end says what the building added.

Why
---
Godel lists EVT as "a consolidated real-time feed of company events:
filings, trades, and news in one timeline", and marks it "coming soon".
Quant Hub already stores the parts:
- **S1:** each filer's index, with 8-K items and acceptance times;
- **S2:** dividends and FINRA short interest;
- **S3:** splits;
- **S4:** insiders' trades (D146, D147).

EVT puts them on one list, for one company or a watchlist, with what's
ahead. A read command gives scripts and agents the same rows, so a
morning check reads dated facts rather than a web search.

What the sources say (checked 2026-12-03, in a browser)
-------------------------------------------------------
- **Acceptance times are UTC,** as their "Z" says, daylight saving
  included. Checked against the market sessions:
  - **JPMorgan's results 8-Ks** were accepted at 10:30Z in July and
    October (06:30 New York, summer time) and 11:41Z in January (06:41,
    winter): before the open.
  - **Microsoft's** at 20:03–20:04Z in summer and 21:04Z in January: 16:04
    New York, after the close.
  - **Apple's** at 20:30Z, and 21:30Z after the clocks changed on
    2026-11-02: 16:30.
- **The next results date** can be estimated as last year's results 8-K
  (item 2.02) nearest a year back, plus 52 weeks (the same weekday).
  - **Measured:** 768 results 8-Ks from 12 large companies, 2012–2026
    (MSFT, AAPL and JPM among them).
  - **The estimate was:** exact in 55%, within 3 days in 75%, within 7 in
    96%, within 14 in 99%. The median error is 0 days, the 90th percentile
    7.
  - **The worst:** JNJ 43 days once, AAPL 29.
  - **Extra 2.02s:** a few companies file more than four a year (NKE 5.8,
    XOM 5), for interim updates.
- **A proxy's report date is the annual meeting** when it's after the
  filing date:
  - **AAPL:** filed 2026-01-08, meeting 2026-02-24.
  - **MSFT:** filed 2026-10-21, meeting 2026-12-08.
  - **KO:** filed 2026-03-16, meeting 2026-04-29.

  Each matches its vote-results 8-K (item 5.07). JPM's equals the filing
  date (2026-04-06), so there the meeting date is unknown.
- **Schedules 13D and 13G** became "SCHEDULE 13D"/"SCHEDULE 13G" in late
  2024. Before that they were "SC 13D"/"SC 13G". ``data/filings`` knows
  both.

The design
----------
**Review A, sources.**
- **Proposed:** EVT reads the store only, so it works offline. It
  fetches nothing new itself (Review G runs the existing fetches).
- **What a company lacks is named on the page,** with the fetch that fills
  it: "no filing index: Fetch", "no dividends: needs [massive] key"…

**Review B, categories.**
- **One row per filing,** filed under its weightiest item:
  - **Warnings:** 1.03 bankruptcy, 1.05 cybersecurity incident, 2.04
    obligation accelerated, 2.06 impairment, 3.01 delisting notice, 4.01
    auditor changed, 4.02 past statements unreliable; and NT 10-K / NT
    10-Q (filing late).
  - **Results:** 2.02.
  - **Deals:** 1.01 agreement, 1.02 agreement ended, 2.01 completed, 5.01
    change in control.
  - **People:** 5.02 directors or officers.
  - **Governance:** 5.03, 5.05, 5.07 vote, 5.08; proxies.
  - **Capital:** 2.03 new obligation, 3.02 unregistered sale, 3.03 holders'
    rights; shelf and S-8 registrations.
  - **Holders:** Schedules 13D and 13G.
  - **Insiders:** open-market trades (S4), Form 144 notices, Form 3s (a
    new insider).
  - **Reports:** 10-K, 10-Q, 20-F, 6-K.
  - **Dividends:** declared, ex, record and pay dates (S2).
  - **Splits** (S3).
  - **Short interest:** each FINRA report, with its change (S2).
  - **Other:** 7.01, 8.01 and everything else.
- **"Warnings" rows are marked.** A filter shows any set of categories.
- **The alternative:** one row per 8-K item, so a 2.02 + 7.01 + 9.01
  filing would be three rows.

**Review C, results timing.**
- **A results row says when the market saw it:** the acceptance time in
  New York, then:
  - before 09:30, "before the open" (that session reacts);
  - 09:30–16:00, "during the session";
  - after 16:00, "after the close" (the next session reacts).
- **The reacting session** is named from ``trading_calendar``: a Friday
  evening release reacts on Monday, a holiday-eve one after the holiday.

**Review D, what's ahead.**
- **The next results:** "about <date>, ±7 days in 96% of past releases".
  - It's last year's nearest 2.02 plus 52 weeks, labelled an estimate.
  - Estimates within 30 days of each other are one (extra 2.02s).
  - It's dropped once a 2.02 lands within 30 days of it.
- **Declared dividends:** future ex, record and pay dates (S2).
- **The annual meeting:** a proxy's report date after its filing date; none
  otherwise.

**Review E, insiders on the timeline.**
- **One row per filing:** the insider and role, bought or sold, shares
  and dollars, planned or not (S4's rules, the price guard included).
- **Form 144 notices and Form 3s** are rows of their own.
- **Open-market trades only by default,** as on INS. Grants and the rest
  come with "All".

**Review F, scope.**
- **One company,** or **the Markets watchlist** (``state_store``
  "markets"), merged by date with a company column.
- **Window:** 90 days back and 30 ahead by default. Choices: 7, 30, 90 or
  365 back; 30 or 90 ahead.

**Review G, fetching.**
- **Proposed:** EVT reads. Its "Fetch" runs the existing fetches as one
  ``StepChain``, per company:
  - the SEC index (S1);
  - dividends and short interest (S2, Massive, spaced at five a minute);
  - insiders (S4).

  For the watchlist, each company in turn.
- **It needs ``[sec] identity``** for the SEC parts and ``[massive] key``
  for Massive's. Each is skipped, with a note, when not set.
- **The alternative:** no fetch on EVT; DES's "Fetch all" and INS's
  "Fetch insiders" stay the way.

**Review H, the read command.**
- **Proposed:** ``python -m quant_hub.timeline MSFT AAPL [--watchlist]
  [--back 90] [--ahead 30] [--json]``. Store only, the same rows as the
  page, for scripts and agents.
- **The module is ``timeline``:** ``events.py`` is the GUI's event bus.
- **The alternative:** a ``desk`` subcommand.

**Review I, the page** (Ctrl+K EVT):
- **"Next up":** the next results (estimated), the next ex-dividend and
  pay dates, the next meeting.
- **The timeline,** newest first:
  - **Columns:** date, time and session, company, category, what (in
    words), detail;
  - **Ahead and estimated rows** are marked;
  - **Warnings** are tinted;
  - **A double-click** opens the filing on EDGAR, or an insider row on
    INS.
- **Filters:** categories, window, open market or all.

Fit with the hard rules
-----------------------
- **Layering:**
  - **this module** is pure: events from records, the categories, the
    session, the estimate;
  - **``services/company_events.py``** gathers from the stores;
  - **``gui/pages/company_events.py``** shows;
  - **``timeline.py``** prints.
- **No new data, no new dependency, no schema step.**
- **For anyone:** the watchlist is whatever the Markets page holds;
  nothing here reads holdings.

API sketch
----------
- **``Event(day, time, company, category, what, detail, source,
  ahead=False, estimated=False, warning=False, link="")``**.
- **``CATEGORIES``,** and ``category_of(filing) -> str``.
- **``session(accepted_utc) -> (time_ny, "before the open" | …,
  reacting_day)``.**
- **``next_results(results_days, today, ahead_days) -> list[date]``,** with
  ``ESTIMATE_NOTE``.
- **``meeting(proxy) -> date | None``.**
- **``timeline(filings, insiders, dividends, splits, short_interest,
  today, back, ahead) -> list[Event]``.**

Validation plan (tests)
-----------------------
1. **Categories:**
   - every item maps;
   - a 2.02 + 7.01 + 9.01 filing is one Results row;
   - 4.02 is a warning;
   - both spellings of 13D/13G are Holders.
2. **Sessions:**
   - JPM's, MSFT's and AAPL's recorded acceptance times, summer and
     winter;
   - a Friday after-close release reacting Monday;
   - a holiday eve.
3. **The estimate:**
   - last year's date + 364;
   - two 2.02s within 30 days give one estimate;
   - an estimate dropped once its 8-K lands;
   - none without a year's history.
4. **Meetings:** AAPL's and JPM's recorded proxies.
5. **The timeline:**
   - merging sources;
   - the window's edges;
   - ahead rows (declared dividends, the estimate, the meeting);
   - insiders one row per filing;
   - the price guard.
6. **The service and the command:** a seeded store; the watchlist's
   companies merged; "not stored" notes; ``--json`` round-trips.
7. **Rendering:** EVT for one company and for a watchlist, at 1920 and
   1280 px.

As built (2026-12-03)
---------------------
- **Prospectuses are one row a company a day,** under Capital (Review B
  had them in Other, a row each). In the 90 days to 2026-12-03, JPMorgan
  filed 6,354 (424B2, 424B3, FWP) on 61 days, for its structured notes.
  MSFT and AAPL filed two or three.
- **A filing's day is when the market saw it:** its acceptance day in New
  York. EDGAR dates a filing accepted after 17:30 on the next business day.
- **Forms 4 and 5 in the index aren't rows;** the stored filings are
  (Review E). Those not stored are counted under "Not stored", with Fetch.
- **A Form 3 that S4 stored names its insider** ("… became an insider").
  From the index alone it's "Insider's initial holdings".
- **An estimate not yet filed** stays up to ``GRACE_DAYS`` (7) past its
  date, the 96% band, before it's dropped.
- **Each meeting is one row,** dated the meeting day, from its latest
  proxy statement.
- **Two small reads were added:** ``InsiderService.stored(cik)`` and
  ``CorporateActionsService.stored(ticker)``, the store without the index
  or the closes.
- **Limits:**
  - **Early closes** (13:00 around holidays) aren't modeled: a filing at
    14:00 the day after Thanksgiving reads "during the session".
  - **A company's own Forms 4 as a reporting owner** (a 10% holder of
    another company) are stored under that company, so they count as "not
    stored" here, as on INS.
  - **At 1280 px** the timeline card is narrow (D56's grid rule): What and
    Detail are cut short, with the whole text on hover.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from quant_hub.data import trading_calendar
from quant_hub.data.dividends import DividendRecord
from quant_hub.data.filings import ARCHIVES, FORM_GROUPS, FORM_NAMES, ITEMS_8K, Filing
from quant_hub.data.insiders import (
    CODES,
    NOT_PLANNED,
    PLANNED,
    PURCHASE,
    UNKNOWN,
    OwnershipFiling,
    effective,
    implausible_prices,
    planned,
)
from quant_hub.data.market_summary import Split
from quant_hub.data.news import Article
from quant_hub.data.short_interest import ShortInterest
from quant_hub.data.short_interest import rows as short_interest_rows

# ------------------------------------------------------------- categories
WARNINGS, RESULTS, DEALS, PEOPLE = "Warnings", "Results", "Deals", "People"
GOVERNANCE, CAPITAL, HOLDERS, INSIDERS = "Governance", "Capital", "Holders", "Insiders"
REPORTS, DIVIDENDS, SPLITS, SHORT_INTEREST = "Reports", "Dividends", "Splits", "Short interest"
OTHER, NEWS = "Other", "News"
#: Review B's categories, weightiest first: a filing goes under its
#: weightiest item.
CATEGORIES = (WARNINGS, RESULTS, DEALS, PEOPLE, GOVERNANCE, CAPITAL, HOLDERS, INSIDERS,
              REPORTS, DIVIDENDS, SPLITS, SHORT_INTEREST, OTHER, NEWS)
#: The page's categories until you choose: News is a toggle (S5, D149).
DEFAULT_CATEGORIES = tuple(c for c in CATEGORIES if c != NEWS)
_WEIGHT = {category: i for i, category in enumerate(CATEGORIES)}

#: 8-K items by category (Review B); every other item is "Other".
ITEM_CATEGORIES = {
    WARNINGS: ("1.03", "1.05", "2.04", "2.06", "3.01", "4.01", "4.02"),
    RESULTS: ("2.02",),
    DEALS: ("1.01", "1.02", "2.01", "5.01"),
    PEOPLE: ("5.02",),
    GOVERNANCE: ("5.03", "5.05", "5.07", "5.08"),
    CAPITAL: ("2.03", "3.02", "3.03"),
}
_ITEM_CATEGORY = {item: category for category, items in ITEM_CATEGORIES.items()
                  for item in items}

REPORT_FORMS = frozenset({"10-K", "10-K/A", "10-Q", "10-Q/A", "10-KT", "10-KT/A", "20-F",
                          "20-F/A", "40-F", "40-F/A", "6-K", "6-K/A"})
PROXY_FORMS = FORM_GROUPS["Proxies"]
#: Shelf, employee-plan and offering registrations (Review B's Capital).
REGISTRATION_FORMS = frozenset({"S-1", "S-1/A", "F-1", "F-1/A", "S-3", "S-3/A", "S-3ASR",
                                "F-3", "F-3/A", "F-3ASR", "S-8", "S-8 POS", "POSASR"})
#: Prospectuses: one row a company a day, since a bank files dozens a day
#: for its structured notes (as built).
PROSPECTUS_PREFIXES = ("424B", "FWP")
HOLDER_PREFIXES = ("SC 13D", "SC 13G", "SCHEDULE 13D", "SCHEDULE 13G")
#: From the index: a new insider (Form 3) and a proposed sale (Form 144).
#: Forms 4 and 5 come from the stored filings (S4), one row each.
INDEX_INSIDER_FORMS = frozenset({"3", "3/A", "144", "144/A"})
TRADE_FORMS = frozenset({"4", "4/A", "5", "5/A"})
_HOLDER_NAMES = {"13D": "Over 5% holder, active", "13G": "Over 5% holder, passive"}


def category_of(filing: Filing) -> str | None:
    """Review B: a filing's category, or None for a Form 4 or 5 (its trades
    come from the stored filings, S4)."""
    form = filing.form.upper()
    if form.startswith("NT "):
        return WARNINGS
    if form.startswith(("8-K", "6-K")) and filing.items:
        found = [_ITEM_CATEGORY.get(i.strip(), OTHER) for i in filing.items.split(",")
                 if i.strip()]
        if found:
            return min(found, key=_WEIGHT.__getitem__)
    if form in REPORT_FORMS:
        return REPORTS
    if form in PROXY_FORMS:
        return GOVERNANCE
    if form in REGISTRATION_FORMS or form.startswith(PROSPECTUS_PREFIXES):
        return CAPITAL
    if form.startswith(HOLDER_PREFIXES):
        return HOLDERS
    if form in INDEX_INSIDER_FORMS:
        return INSIDERS
    if form in TRADE_FORMS:
        return None
    return OTHER


def _top_item(items: str) -> str:
    """The weightiest item of an 8-K's list ("2.02,7.01,9.01" -> "2.02")."""
    listed = [i.strip() for i in items.split(",") if i.strip()]
    return min(listed, key=lambda i: (_WEIGHT[_ITEM_CATEGORY.get(i, OTHER)], listed.index(i)))


# ------------------------------------------------------------ the session
NEW_YORK = ZoneInfo("America/New_York")
MARKET_OPEN, MARKET_CLOSE = time(9, 30), time(16, 0)
BEFORE_OPEN, DURING, AFTER_CLOSE, CLOSED = ("before the open", "during the session",
                                            "after the close", "market closed")


@dataclass(frozen=True)
class Session:
    """When the market saw a filing (Review C)."""

    at: datetime                # the acceptance time, New York
    label: str                  # BEFORE_OPEN, DURING, AFTER_CLOSE or CLOSED
    reacting: date | None       # the session that reacts; None before 1998


def next_trading_day(day: date) -> date:
    """The first trading day after ``day``."""
    day += timedelta(days=1)
    while not trading_calendar.is_trading_day(day):
        day += timedelta(days=1)
    return day


def session(accepted: str | datetime) -> Session | None:
    """Review C: EDGAR's acceptance time (UTC, as its "Z" says) in New York,
    and the session that reacts: the same day before the open or during
    it; the next trading day after the close, or when the market is
    closed. None without a time. Early closes (13:00) aren't modeled."""
    if not accepted:
        return None
    stamp = accepted
    if isinstance(stamp, str):
        try:
            stamp = datetime.fromisoformat(stamp.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=UTC)
    at = stamp.astimezone(NEW_YORK)
    day, clock = at.date(), at.time()
    label = (BEFORE_OPEN if clock < MARKET_OPEN else DURING if clock < MARKET_CLOSE
             else AFTER_CLOSE)
    try:
        if not trading_calendar.is_trading_day(day):
            return Session(at, CLOSED, next_trading_day(day))
        return Session(at, label, next_trading_day(day) if label == AFTER_CLOSE else day)
    except ValueError:                      # the calendar starts in 1998
        return Session(at, label, None)


# ---------------------------------------------------------- what's ahead
ESTIMATE_DAYS = 364         # 52 weeks: the same weekday a year on
MERGE_DAYS = 30             # estimates this close are one; a 2.02 this close lands it
GRACE_DAYS = 7              # an estimate this far past, not yet filed, still shows
ESTIMATE_NOTE = "±7 days in 96% of past releases"
ESTIMATE_ABOUT = ("Estimated: last year's results 8-K plus 52 weeks. Against 768 results "
                  "8-Ks from 12 companies (2012–2026) it was exact in 55%, within 3 days in "
                  "75%, within 7 in 96% and within 14 in 99%.")


def _seen(filing: Filing) -> date:
    """The day the market saw a filing: its acceptance day in New York (a
    filing accepted after 17:30 is dated the next business day), else its
    filing date."""
    found = session(filing.accepted)
    return found.at.date() if found else date.fromisoformat(filing.filed)


def results_days(filings: Iterable[Filing]) -> list[date]:
    """The days of a company's results 8-Ks (item 2.02; amendments aren't
    releases), oldest first."""
    return sorted({_seen(f) for f in filings
                   if f.form.upper() == "8-K" and "2.02" in
                   {i.strip() for i in f.items.split(",")}})


def next_results(results: Iterable[date], today: date, ahead: int) -> list[date]:
    """Review D: each past results day plus ``ESTIMATE_DAYS``, falling from
    ``GRACE_DAYS`` before ``today`` to ``ahead`` days after it.

    - **Merged:** estimates within ``MERGE_DAYS`` of an earlier one are
      that one (a company's extra 2.02s: interim updates). The earliest is
      kept: the day to watch from.
    - **Landed:** an estimate with a results day within ``MERGE_DAYS`` of
      it is dropped; its release came.
    - **None** without a results day a year back."""
    if ahead < 0:
        raise ValueError("ahead must be 0 or more days")
    days = sorted(set(results))
    merged: list[date] = []
    for estimate in (d + timedelta(days=ESTIMATE_DAYS) for d in days):
        if merged and (estimate - merged[-1]).days <= MERGE_DAYS:
            continue
        merged.append(estimate)
    low, high = today - timedelta(days=GRACE_DAYS), today + timedelta(days=ahead)
    return [e for e in merged if low <= e <= high
            and not any(abs((d - e).days) <= MERGE_DAYS for d in days)]


def meeting(proxy: Filing) -> date | None:
    """Review D: a proxy statement's report date, when it's after its
    filing date, is the annual meeting; otherwise there's none to tell."""
    if proxy.form.upper() != "DEF 14A" or not proxy.report_date:
        return None
    try:
        day = date.fromisoformat(proxy.report_date)
    except ValueError:
        return None
    return day if day > date.fromisoformat(proxy.filed) else None


# ---------------------------------------------------------------- events
@dataclass(frozen=True)
class Event:
    """One row of the timeline."""

    day: date
    company: str
    category: str
    what: str
    detail: str = ""
    time: str = ""              # HH:MM New York, from EDGAR's acceptance time
    session: str = ""           # BEFORE_OPEN, DURING, AFTER_CLOSE, CLOSED
    reacting: date | None = None
    source: str = ""
    kind: str = ""              # "filing", "results", "meeting", "insider", "ex", "paid"…
    ahead: bool = False         # after today, or an estimate still to come
    estimated: bool = False
    warning: bool = False
    link: str = ""              # EDGAR's address
    accession: str = ""

    def to_dict(self) -> dict:
        """For ``--json``: dates as ISO text."""
        return {"day": self.day.isoformat(), "time": self.time, "session": self.session,
                "reacting": self.reacting.isoformat() if self.reacting else None,
                "company": self.company, "category": self.category, "what": self.what,
                "detail": self.detail, "source": self.source, "kind": self.kind,
                "ahead": self.ahead, "estimated": self.estimated, "warning": self.warning,
                "link": self.link, "accession": self.accession}


@dataclass(frozen=True)
class CompanyRecords:
    """What the store holds for one company (Review A)."""

    company: str                        # the label: its ticker, or its name
    cik: int | None = None
    filings: tuple[Filing, ...] = ()    # its index (S1)
    insiders: tuple[OwnershipFiling, ...] = ()   # its stored Forms 3, 4, 5 (S4)
    dividends: tuple[DividendRecord, ...] = ()   # S2
    splits: tuple[Split, ...] = ()               # S3
    short_interest: tuple[ShortInterest, ...] = ()   # S2
    news: tuple[Article, ...] = ()                   # S5: articles about it


def window(today: date, back: int, ahead: int) -> tuple[date, date]:
    """Review F: from ``back`` days before ``today`` to ``ahead`` after, both
    included."""
    if back < 0 or ahead < 0:
        raise ValueError("the window's days must be 0 or more")
    return today - timedelta(days=back), today + timedelta(days=ahead)


def money(value: float) -> str:
    """$1.24B, $75.1M, $12.3K, $2,500."""
    for unit, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(value) >= max(unit, 1e4):
            return f"${value / unit:,.{1 if abs(value) >= 10 * unit else 2}f}{suffix}"
    return f"${value:,.0f}"


def shares_text(value: float) -> str:
    """12.3M, 149,000."""
    for unit, suffix in ((1e9, "B"), (1e6, "M")):
        if abs(value) >= unit:
            return f"{value / unit:,.1f}{suffix}"
    return f"{value:,.0f}"


def _per_share(cash: float, currency: str) -> str:
    text = f"{cash:,.4f}".rstrip("0")
    text = text + "0" * max(0, 2 - len(text.split(".")[1])) if "." in text else f"{text}.00"
    return f"${text}" if currency == "USD" else f"{text} {currency}"


def _day_text(day: date) -> str:
    return f"{day:%b} {day.day}, {day.year}"


def _session_fields(found: Session | None) -> dict:
    if found is None:
        return {}
    return {"time": f"{found.at:%H:%M}", "session": found.label, "reacting": found.reacting}


def _filing_link(cik: int | None, accession: str) -> str:
    if cik is None:
        return ""
    return f"{ARCHIVES}/{int(cik)}/{accession.replace('-', '')}/{accession}-index.htm"


def filing_events(records: CompanyRecords, start: date, end: date, today: date
                  ) -> list[Event]:
    """One row per filing in the window (Review B), the annual meeting
    (Review D), and prospectuses as one row a day."""
    stored = {f.accession: f for f in records.insiders}
    out: list[Event] = []
    prospectuses: dict[date, list[Filing]] = {}
    meetings: dict[date, Filing] = {}           # each meeting once, by its latest proxy
    for filing in records.filings:
        category = category_of(filing)
        if category is None:
            continue
        day = _seen(filing)
        proxy_meeting = meeting(filing)
        if proxy_meeting is not None and start <= proxy_meeting <= end and (
                proxy_meeting not in meetings or meetings[proxy_meeting].filed < filing.filed):
            meetings[proxy_meeting] = filing
        if not start <= day <= end:
            continue
        form = filing.form.upper()
        if form.startswith(PROSPECTUS_PREFIXES):
            prospectuses.setdefault(day, []).append(filing)
            continue
        what, detail, kind = _filing_words(filing, stored, proxy_meeting)
        out.append(Event(day, records.company, category, what, detail, source="SEC",
                         kind=kind, warning=category == WARNINGS,
                         link=filing.document_url(records.cik) if records.cik else "",
                         accession=filing.accession, **_session_fields(session(filing.accepted))))
    for day, batch in prospectuses.items():
        out.append(_prospectus_event(records, day, batch))
    for day, proxy in meetings.items():
        out.append(Event(day, records.company, GOVERNANCE, "Annual meeting",
                         f"per the proxy statement filed {_day_text(_seen(proxy))}",
                         source="SEC", kind="meeting", ahead=day > today,
                         link=proxy.document_url(records.cik) if records.cik else "",
                         accession=proxy.accession))
    return out


def _filing_words(filing: Filing, stored: dict[str, OwnershipFiling],
                  proxy_meeting: date | None) -> tuple[str, str, str]:
    """A filing's what, detail and kind."""
    form = filing.form.upper()
    amended = form.endswith("/A")
    if form.startswith(("8-K", "6-K")) and filing.items:
        top = _top_item(filing.items)
        what = ITEMS_8K.get(top, f"Item {top}") + (", amended" if amended else "")
        items = ", ".join(i.strip() for i in filing.items.split(",") if i.strip())
        return what, f"{filing.form} · items {items}", "results" if top == "2.02" else "filing"
    if form.startswith(HOLDER_PREFIXES):
        kind = "13D" if "13D" in form else "13G"
        return (_HOLDER_NAMES[kind] + (", amended" if amended else ""), filing.form,
                "filing")
    if form in ("3", "3/A") and filing.accession in stored:
        insider = stored[filing.accession]
        owner = insider.owners[0] if insider.owners else None
        role = f" ({_role(owner)})" if owner else ""
        return f"{insider.who}{role} became an insider", filing.form, "insider"
    what = FORM_NAMES.get(filing.form) or filing.title
    parts = [filing.form]
    if proxy_meeting is not None:
        parts.append(f"meeting {_day_text(proxy_meeting)}")
    elif filing.report_date and form in REPORT_FORMS and not form.startswith("6-K"):
        parts.append(f"period {filing.report_date}")
    return what, " · ".join(parts), "insider" if form in INDEX_INSIDER_FORMS else "filing"


def _prospectus_event(records: CompanyRecords, day: date, batch: list[Filing]) -> Event:
    first = min(batch, key=lambda f: (f.accepted, f.accession))
    forms: dict[str, int] = {}
    for f in batch:
        forms[f.form] = forms.get(f.form, 0) + 1
    counted = ", ".join(f"{form} ×{n}" if n > 1 else form for form, n in sorted(forms.items()))
    what = "Prospectus" if len(batch) == 1 else f"{len(batch)} prospectuses"
    return Event(day, records.company, CAPITAL, what, counted, source="SEC", kind="filing",
                 link=first.document_url(records.cik) if records.cik else "",
                 accession=first.accession, **_session_fields(session(first.accepted)))


def _role(owner) -> str:
    return owner.title if owner.officer and owner.title else owner.kind


def _plan_text(states: set[str]) -> str:
    if states == {PLANNED}:
        return "planned (10b5-1)"
    if states == {NOT_PLANNED}:
        return "not planned"
    if states == {UNKNOWN}:
        return "plan unknown"
    return "partly planned" if PLANNED in states else "plan unknown in part"


def _dates_text(days: list[str]) -> str:
    first, last = date.fromisoformat(min(days)), date.fromisoformat(max(days))
    if first == last:
        return f"traded {first:%b} {first.day}"
    return f"traded {first:%b} {first.day} to {last:%b} {last.day}"


def _dollars(lines, kept: set[int]) -> float:
    """The lines' dollars, leaving out prices set aside (not in ``kept``)."""
    return sum(line.value or 0.0 for line in lines if line.seq in kept)


def insider_events(records: CompanyRecords, start: date, end: date,
                   every: bool = False) -> list[Event]:
    """Review E: one row per Form 4 or 5 filed in the window, amendments in
    place of their originals. Open-market purchases and sales only, unless
    ``every``; a price the guard sets aside (``implausible_prices``) adds no
    dollars, and the row says so."""
    counted = effective(records.insiders).filings
    aside = implausible_prices(counted)
    out: list[Event] = []
    for filing in counted:
        if filing.form.upper() not in TRADE_FORMS:
            continue
        found = session(filing.accepted)
        day = found.at.date() if found else date.fromisoformat(filing.filed)
        if not start <= day <= end:
            continue
        lines = [line for line in filing.lines if every or line.open_market]
        if not lines:
            continue
        owner = filing.owners[0] if filing.owners else None
        who = f"{filing.who} ({_role(owner)})" if owner else filing.who
        market = [line for line in lines if line.open_market]
        detail: list[str] = []
        if market:
            bought = [line for line in market if line.code == PURCHASE]
            sold = [line for line in market if line.code != PURCHASE]
            kept = {line.seq for line in market if (filing.accession, line.seq) not in aside}
            dropped = len(market) - len(kept)
            moves = []
            for verb, group in (("bought", bought), ("sold", sold)):
                if not group:
                    continue
                moves.append(f"{verb} {shares_text(sum(line.shares or 0 for line in group))}")
                if any(line.seq in kept and line.value for line in group):
                    detail.append(f"{money(_dollars(group, kept))} {verb}")
            if sold:
                detail.append(_plan_text({planned(filing, line) for line in sold}))
            what = f"{who} {' and '.join(moves)} shares"
            if dropped:
                detail.append(f"{dropped} price{'s' if dropped > 1 else ''} set aside as typos")
            others = [line for line in lines if not line.open_market]
            if others:
                detail.append(f"and {len(others)} other line{'s' if len(others) > 1 else ''}")
            detail.insert(0, _dates_text([line.date for line in market if line.date])
                          if any(line.date for line in market) else "")
        else:
            names = list(dict.fromkeys(CODES.get(line.code, line.code or "—")
                                       for line in lines))
            what = f"{who}: {'; '.join(names[:2])}" + ("; and more" if len(names) > 2 else "")
            detail.append(f"{len(lines)} line{'s' if len(lines) > 1 else ''}")
        if filing.amendment:
            detail.append("amended")
        if filing.source != "xml":
            detail.append(filing.source)
        out.append(Event(day, records.company, INSIDERS, what,
                         " · ".join(d for d in [filing.form, *detail] if d),
                         source="SEC", kind="insider",
                         link=_filing_link(filing.issuer_cik, filing.accession),
                         accession=filing.accession, **_session_fields(found)))
    return out


def dividend_events(records: CompanyRecords, start: date, end: date, today: date
                    ) -> list[Event]:
    """Review B and D: each dividend's declaration, ex, record (when it isn't
    the ex day) and pay dates in the window, from Massive (S2)."""
    out: list[Event] = []
    for r in records.dividends:
        amount = _per_share(r.cash, r.currency) + " a share"
        if r.kind in ("special", "supplemental"):
            amount += f" ({r.kind})"
        pay = f"pay {_day_text(r.paid)}" if r.paid else "pay date not given"
        record = ("record the same day" if r.record == r.ex_date
                  else f"record {_day_text(r.record)}" if r.record else "")
        rows = [(r.declared, "declared", f"Dividend declared: {amount}",
                 f"ex {_day_text(r.ex_date)} · {pay}"),
                (r.ex_date, "ex", f"Ex-dividend: {amount}", " · ".join(p for p in (record, pay)
                                                                     if p))]
        if r.record and r.record != r.ex_date:
            rows.append((r.record, "record", f"Dividend record date: {amount}",
                         f"ex {_day_text(r.ex_date)} · {pay}"))
        if r.paid:
            rows.append((r.paid, "paid", f"Dividend paid: {amount}",
                         f"ex {_day_text(r.ex_date)}"))
        for day, kind, what, detail in rows:
            if day is not None and start <= day <= end:
                out.append(Event(day, records.company, DIVIDENDS, what, detail,
                                 source="Massive", kind=kind, ahead=day > today))
    return out


def split_events(records: CompanyRecords, start: date, end: date, today: date
                 ) -> list[Event]:
    """Each split in the window (S3): "4-for-1", or a reverse "1-for-10"."""
    out = []
    for s in records.splits:
        if not start <= s.executed <= end:
            continue
        ratio = f"{s.split_to:g}-for-{s.split_from:g}"
        what = f"Reverse split {ratio}" if s.split_to < s.split_from else f"Split {ratio}"
        out.append(Event(s.executed, records.company, SPLITS, what, "in effect from this day",
                         source="Massive", kind="split", ahead=s.executed > today))
    return out


def short_interest_events(records: CompanyRecords, start: date, end: date) -> list[Event]:
    """Each FINRA report settled in the window, with its change (S2)."""
    out = []
    for row in short_interest_rows(records.short_interest, None):
        report = row.report
        if not start <= report.settled <= end or report.shares is None:
            continue
        detail = []
        if row.change_pct is not None:
            detail.append(f"{row.change_pct:+.1%} since the last report")
        if report.days_to_cover is not None:
            detail.append(f"{report.days_to_cover:.1f} days to cover")
        detail.append("as of settlement")
        out.append(Event(report.settled, records.company, SHORT_INTEREST,
                         f"Short interest: {shares_text(report.shares)} shares",
                         " · ".join(detail), source="FINRA via Massive", kind="short"))
    return out


def estimate_events(records: CompanyRecords, today: date, ahead: int) -> list[Event]:
    """Review D: the next results, estimated."""
    return [Event(day, records.company, RESULTS, "Results, estimated",
                  f"about {_day_text(day)}, {ESTIMATE_NOTE}", source="estimate",
                  kind="results", ahead=True, estimated=True)
            for day in next_results(results_days(records.filings), today, ahead)]


def news_events(records: CompanyRecords, start: date, end: date) -> list[Event]:
    """S5's News rows (D149, Review F): each article Massive lists the
    company first in, by its day in New York, with the publisher and
    Massive's label."""
    out = []
    for article in records.news:
        if not article.about(records.company):
            continue
        found = session(article.published)
        day = found.at.date() if found else article.published.date()
        if not start <= day <= end:
            continue
        label = article.label(records.company)
        detail = article.publisher + (f" · Massive: {label}" if label else "")
        out.append(Event(day, records.company, NEWS, article.title, detail, source="Massive",
                         kind="news", link=article.url, accession=article.id,
                         **_session_fields(found)))
    return out


def timeline(records: Iterable[CompanyRecords], today: date, back: int = 90,
             ahead: int = 30, every_insider: bool = False, news: bool = False) -> list[Event]:
    """Every source's rows for each company in the window (Review F),
    newest first; the latest day's rows by time, then company, then
    category. News rows only with ``news`` (S5, D149)."""
    start, end = window(today, back, ahead)
    events: list[Event] = []
    for r in records:
        events += filing_events(r, start, end, today)
        events += insider_events(r, start, end, every_insider)
        events += dividend_events(r, start, end, today)
        events += split_events(r, start, end, today)
        events += short_interest_events(r, start, end)
        events += estimate_events(r, today, ahead)
        if news:
            events += news_events(r, start, end)
    events.sort(key=lambda e: (e.company, _WEIGHT[e.category]))
    events.sort(key=lambda e: (e.day, e.time), reverse=True)
    return events


#: "Next up" (Review I): per company, the first of each.
NEXT_KINDS = {"results": "Results", "ex": "Ex-dividend", "paid": "Dividend paid",
              "meeting": "Annual meeting", "split": "Split"}


def next_up(events: Sequence[Event]) -> list[Event]:
    """Per company, the first ahead row of each of ``NEXT_KINDS``, soonest
    first."""
    first: dict[tuple[str, str], Event] = {}
    for e in events:
        if e.ahead and e.kind in NEXT_KINDS:
            key = (e.company, e.kind)
            if key not in first or e.day < first[key].day:
                first[key] = e
    return sorted(first.values(), key=lambda e: (e.day, e.company, e.kind))


def unstored_insider_filings(filings: Iterable[Filing], stored: set[str], start: date,
                             end: date) -> int:
    """Review A: the index's Forms 3, 4 and 5 filed in the window, as XML,
    that the store doesn't hold: what "Fetch" would add."""
    return sum(1 for f in filings
               if f.form.upper() in TRADE_FORMS | {"3", "3/A"}
               and f.primary_document.lower().endswith(".xml")
               and start <= _seen(f) <= end and f.accession not in stored)
