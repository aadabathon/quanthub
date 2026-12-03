"""Insiders' trades from their SEC filings: Forms 3, 4 and 5 (S4 + INS, D144).

**Approved 2026-12-02 (D146), every review point as proposed;** what
building changed is under "As built", at the end. This is S4a (Review A).

Why
---
Directors, officers and 10% owners report each trade in their company's
stock within two business days, on Form 4. Godel shows only an ownership
percentage on DES. This milestone keeps each filing's transactions, so:
- a page shows a company's insiders buying and selling;
- DES gets a card;
- EVT (next) gets the rows;
- a later desk voice can test insider buying.

D144 made the SEC the source of record. Massive's insider endpoints are
free only during their beta.

What the SEC gives (checked 2026-12-02)
---------------------------------------
**The filing index S1 already stores** (``sec_filings``) lists each
company's insider filings.
- **MSFT's three submissions files:**
  - 3,344 Forms 3, 4 and 5 and their amendments, from 1999. 3,244 are
    XML (mid-2003 on).
  - 115 to 140 a year since 2010.
  - 46 Form 144s, the notices of a proposed sale, filed by brokers'
    agents, XML since 2023.
- **Each XML sits beside its styled copy.** The index names
  ``xslF345X06/form4.xml``; the raw file is the same name without the
  ``xslF345X0n/`` folder (``form4.xml``, ``form4a.xml``; other filers use
  other names).
- **The schemas seen:** X0306 (2022), X0508 (2024), X0609 (2026).

**What one Form 4 holds:**
- **The issuer;** the period of report; ``dateOfOriginalSubmission`` on
  an amendment.
- **One or more reporting owners:** each with a CIK, a name, the
  relationship (director, officer with a title, 10% owner, other).
- **Table I (non-derivative):** each transaction's:
  - date and code (P open-market or private purchase, S sale, A grant, M
    exercise, F tax withholding, G gift, and 16 more);
  - shares, price, acquired or disposed;
  - shares owned after, direct or indirect;
  - footnote ids.
- **Table II (derivative):** options and other derivatives, the same way.
- **Footnotes and remarks:** free text.
- **The 10b5-1 box** (``aff10b5One``): whether the trade was under a
  Rule 10b5-1 plan. It's on the form since 2023.

**Three filings, read in a browser:**
- **A 2026 sale by MSFT's CFO** (0000789019-26-000232):
  - **The box:** ticked, with the remark "made pursuant to a Rule 10b5-1
    trading plan adopted on June 10, 2026".
  - **The lines:** two S lines at weighted-average prices with four
    decimals. Each line's footnote gives the range ("executed in multiple
    trades at prices ranging from $543.78 to $544.77").
- **A 2022 sale by an MSFT officer** (0001062993-22-019522, X0306): no
  box, no footnote, no remark. Whether it was planned can't be told.
- **A 4/A** (0001062993-24-019893, filed 2024-12-02 at 23:25):
  - **What it repeats:** its original, 0001062993-24-019890 (filed 23:02,
    the same owner and period): one F line, 430.839 shares at $423.46.
  - **Why it was filed:** "to include updated Power of Attorney".
  - **So** adding both would count the line twice.

**EDGAR's own list of MSFT's insider transactions** (its latest page):
40 A, 22 S, 16 F, 2 G, and no P. Large companies' insiders mostly
receive and sell.

**The Insider Transactions Data Sets** (for S4b; the readme was read):
- **The files:** eight tab-delimited UTF-8 tables a quarter, January 2006
  on: SUBMISSION, REPORTINGOWNER, NONDERIV_TRANS, NONDERIV_HOLDING,
  DERIV_TRANS, DERIV_HOLDING, FOOTNOTES, OWNER_SIGNATURE.
- **The format:** keyed by accession, dates as DD-MON-YYYY, prices to two
  decimals.
- **Amendments** are included as filed, with DATE_OF_ORIG_SUB.
- **SUBMISSION** carries the issuer's CIK and trading symbol.
- **There's no 10b5-1 column:** the readme never mentions it. In the data
  sets, a planned trade shows only in remarks and footnotes.

The design
----------
**Review A, two parts.**
- **Proposed:** split the milestone.
  - **S4a, now:** each company's filings from their XML, the Insiders
    page and the DES card.
  - **S4b, next:** the SEC's quarterly data sets for every issuer from
    2006, with a market-wide view.
- **Why:** the two share the tables below, but S4b is bulk data (an 8–13
  MB zip a quarter, 83 quarters) with its own questions: what to keep,
  and how to reconcile with the XML.
- **The alternative:** both in one PR.

**Review B, how far back.**
- **Proposed:** a company's first fetch takes its Forms 3, 4 and 5 of
  the last two years. That's about 240 filings for MSFT, about 25 seconds
  at the SEC's ten a second. Later fetches take only new filings.
- **Why two years:** it's the price history Massive's free plan keeps.
  S4b brings the history from 2006.
- **The alternative:** every XML filing back to 2003. That's 3,244 for
  MSFT, about six minutes.

**Review C, what counts.**
- **The totals and the chart** count only codes P and S (open-market
  purchases and sales).
  - **Why:** grants, exercises, tax withholding and gifts aren't
    decisions to trade.
- **The table** lists every transaction, with a filter.
- **A line's value** is shares × price. Shown on hover:
  - the price's range from its footnote;
  - "no price" where the form gives none (gifts, grants).
- **Derivative lines** are kept and shown, never totalled.

**Review D, planned or not.**
- **Each sale gets one of three states:**
  - **planned:** the box is ticked, or, before the box, the remarks or
    the line's footnote mention Rule 10b5-1;
  - **not planned:** the box is there, unticked, and no text says
    otherwise;
  - **unknown:** no box and no mention.
- **The totals** give the planned share of sale dollars beside the
  unknown share, so a 2022 "0% planned" can't be misread.
- **Why read the text:** it's the only way the data sets (S4b) can tell.
- **The alternative:** the box only, with everything before 2023
  unknown.

**Review E, amendments.**
- **Proposed:** an amendment (3/A, 4/A, 5/A) replaces its original. The
  original is the latest filing before it with:
  - the same issuer;
  - the same reporting owners;
  - the same period of report;
  - a filing date equal to the amendment's original date.
- **If no original is stored,** the amendment counts as filed. The table
  marks amended filings and links both.
- **The alternative:** leave amendments out of the totals.

**Review F, joint filings.**
- **A filing's transactions count once,** however many owners sign it (a
  fund and its general partner, say).
- **The table names the first owner,** "with" the others.
- **Buyers and sellers are counted by distinct owner sets,** not by
  people.

**Review G, the store** (schema v19, after a backup, D36):
- **The tables:**
  - ``insider_filings``: accession, issuer CIK, form, filed, period,
    original date, the box (null, 0 or 1), remarks, source ("xml"; "data
    set" in S4b), fetched at;
  - ``insider_owners``: accession, owner CIK, name, roles, title;
  - ``insider_transactions``: accession, line, derivative or not,
    security, date, code, shares, price, acquired or disposed, shares
    after, direct or indirect, nature, footnote ids;
  - ``insider_footnotes``: accession, id, text.
- **Each filing is written whole,** keyed by accession, so a refetch
  replaces it.
- **Not stored:** holdings lines. A Form 3 is kept as a filing, the day
  someone became an insider.
- **Form 144s stay index rows** from S1, unparsed (EVT shows them).

**Review H, fetching.**
- **"Fetch insiders" on the page** does two things:
  - refreshes S1's index for the company (one to three requests);
  - fetches the missing XMLs within the window, through ``StepChain`` in
    steps of 25 filings. So the one worker (D9) is free between steps,
    the page shows progress, and "Stop" works.
- **It needs ``[sec] identity``,** as S1 does.
- **Never at launch.**

**Review I, the page and the card.**
- **INS, "Insiders"** (Ctrl+K INS; Godel has no such command):
  - **The totals:** over 3, 6 and 12 months: buyers, sellers, bought,
    sold and net dollars, and the planned share of sales (Review D).
  - **The chart:** the stored close above. Below it, monthly open-market
    dollars as bars: purchases up in blue, sales down in red (the theme's
    diverging pair).
    - **This needs a ``bars`` option** on ``charts.Series``: a filled
      line would draw slopes between months that aren't there.
  - **The table:** date, insider, role, what (the code in words), shares,
    price, value, shares after, planned, the form (amendments marked).
    - **A row** opens the filing on EDGAR.
    - **Form 144 notices** are listed as their own rows.
- **DES gets an "Insiders" card:** six months of open-market buyers,
  sellers and net dollars, opening INS.

Fit with the hard rules
-----------------------
- **Layering:**
  - ``providers/sec_insiders.py`` parses an ownership XML into plain
    records with ``xml.etree``, as N-PORT's provider does;
  - this module holds the pure parts: the codes, the planned rule, the
    amendment rule, the totals;
  - ``storage/insider_store.py`` keeps;
  - ``services/insiders.py`` gathers;
  - ``gui/pages/insiders.py`` shows.
- **Data and privacy:**
  - The filings are public SEC data. Tests use recorded filings, as
    FA1's facts were.
  - Nothing reads anyone's holdings.
  - Examples use MSFT, and officers by role.

API sketch
----------
- **``Owner(cik, name, roles, title)``.**
- **``Line(seq, derivative, security, date, code, shares, price, acquired,
  after, direct, nature, footnotes)``:** ``value`` and ``open_market``
  are properties.
- **``OwnershipFiling(accession, issuer_cik, form, filed, period,
  original, box, remarks, owners, lines, footnotes)``**.
- **``CODES``:** each code in words.
- **``planned(filing, line) -> "planned" | "not planned" | "unknown"``.**
- **``effective(filings) -> list[OwnershipFiling]``:** amendments in
  place of their originals (Review E).
- **``totals(filings, as_of, months) -> Totals``:** buyers, sellers,
  bought, sold, net, planned and unknown shares of sales.
- **``monthly(filings) -> list[(month, bought, sold)]``.**

Validation plan (tests)
-----------------------
1. **Parsing,** on the three recorded filings above plus a synthetic
   joint P filing:
   - the box's three states (ticked, absent, unticked);
   - the weighted-average prices to four decimals;
   - the footnotes tied to their lines;
   - the remarks;
   - the raw document's name from the styled one.
2. **The planned rule:** each state, with the 10b5-1 mention in the
   remarks, or in a line's footnote, or nowhere.
3. **The amendment rule:**
   - the recorded 4/A replaces its original, and its F line counts once;
   - an unmatched amendment counts;
   - two candidates pick the latest before it.
4. **Totals:**
   - open-market only;
   - joint filings counted once;
   - buyers by owner set;
   - the windows' edges;
   - values missing where a price is.
5. **The store:** the v18 to v19 step after a backup; a filing written
   whole and replaced on refetch.
6. **The service:** with a fake SEC client:
   - only missing filings fetched, within the window;
   - steps of 25;
   - a failed filing noted, the rest going on;
   - no identity, no fetch.
7. **The real-data check,** on a scratch store, reported in the PR:
   - MSFT's last two years: the counts by code, the planned share, the
     amendments matched;
   - a company with open-market purchases, chosen at the build.
8. **Rendering:** INS and DES at 1920 and 1280 px.

As built (2026-12-03)
---------------------
- **The real-data check ran in a browser, not through the app.** No SEC
  identity is set, and the maintainer chose not to send one, so MSFT's
  filings of 2024-12-02 to 2026-12-02 were fetched in Chrome and counted
  by the same rules, written again in JavaScript:
  - **The filings:** 262 XML filings (257 Form 4s, 3 Form 3s, a 3/A and a
    4/A) and 21 Form 144 notices.
  - **Amendments:** both matched their originals, none unmatched: the 4/A
    above, and a 3/A (0000789019-26-000077) in place of its Form 3
    (0000789019-26-000074).
  - **The lines:** 312, 128 of them derivative. By code: A 186, F 62, S 54,
    G 7, P 2, J 1.
  - **The box:** ticked on 5 filings, unticked on 252, absent on 3. There
    were no joint filings.
  - **6 months:** 24 sales by 4 sellers, $84.9M sold, 85% planned, none
    unknown, no purchases.
  - **12 months:** one purchase ($1.99M), and 28 sales, $99.0M, 73%
    planned.
  - **The app's own fetch end to end** waits for an identity. The four
    recorded filings are parsed by the app's code in the tests.
- **The chart's bars** are ``charts.Bars`` on ``Panel.bars``, each on its
  own dates, not an option on ``Series`` as Review I said: the bars are
  monthly and the closes daily. ``readout_magnitude`` reads a sale drawn
  below zero as the dollars sold.
- **The table, fitted at 1920 px:**
  - P and S read "Purchase (open market)" and "Sale (open market)".
  - The Role column shows the roles without titles; the row's tooltip
    names the insider with the full title, then the line's footnotes and
    the remarks.
  - The columns are balanced, as is the Activity table.
  - At 1280 px the side cards drop between the main ones (the grid's rule,
    D56), so the table scrolls sideways from Price on.
- **Parsing:** an empty XML element is falsy, so the parser reads a
  table's or the footnotes' children through ``_children``, never
  ``element or ()``.
- **The chain's stop rule** (``services/insiders.fatal``) excludes
  ``OwnershipError``, a ``ValueError``. An unreadable filing is noted in
  its step and never stops the chain.
"""

from __future__ import annotations

import re
from bisect import bisect_left, bisect_right
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from statistics import median

#: Form 4's transaction codes, in words (the SEC's list, as the data sets'
#: readme gives it).
CODES = {
    "A": "Grant or award", "C": "Conversion of a derivative", "D": "Disposed to the issuer",
    "E": "Expiration of a short derivative", "F": "Shares withheld for tax or exercise price",
    "G": "Gift", "H": "Expiration of a long derivative, with value received",
    "I": "Discretionary transaction (Rule 16b-3(f))", "J": "Other (described in the filing)",
    "K": "Equity swap", "L": "Small acquisition", "M": "Exercise or conversion of a derivative",
    "O": "Exercise of an out-of-the-money derivative", "P": "Purchase (open market)",
    "S": "Sale (open market)", "U": "Tendered in a change of control",
    "V": "Voluntarily reported early", "W": "By will or inheritance",
    "X": "Exercise of an in-the-money derivative", "Z": "Into or out of a voting trust",
}
PURCHASE, SALE = "P", "S"
OPEN_MARKET = frozenset({PURCHASE, SALE})
INSIDER_FORMS = frozenset({"3", "3/A", "4", "4/A", "5", "5/A"})
PLANNED, NOT_PLANNED, UNKNOWN = "planned", "not planned", "unknown"

_PLAN = re.compile(r"10b5\s*-?\s*1", re.IGNORECASE)
_NOT_PLAN = re.compile(r"\bnot\b[^.]{0,60}?10b5\s*-?\s*1", re.IGNORECASE)


@dataclass(frozen=True)
class Owner:
    """A reporting owner: an insider, a fund, or a 10% holder."""

    cik: int
    name: str
    director: bool = False
    officer: bool = False
    ten_percent: bool = False
    other: bool = False
    title: str = ""          # the officer's title, or what "other" is

    @property
    def kind(self) -> str:
        """The roles without titles, for a narrow column: "Officer", "Director, 10% owner"."""
        parts = [name for name, on in (("Director", self.director), ("Officer", self.officer),
                                       ("10% owner", self.ten_percent), ("Other", self.other))
                 if on]
        return ", ".join(parts) or "—"

    @property
    def roles(self) -> str:
        """"Director", "Officer: EVP, Chief Financial Officer", "10% owner"…"""
        parts = []
        if self.director:
            parts.append("Director")
        if self.officer:
            parts.append(f"Officer: {self.title}" if self.title else "Officer")
        if self.ten_percent:
            parts.append("10% owner")
        if self.other:
            parts.append(f"Other: {self.title}" if self.title and not self.officer else "Other")
        return ", ".join(parts) or "—"


@dataclass(frozen=True)
class Line:
    """One transaction in Table I (shares) or Table II (derivatives)."""

    seq: int
    derivative: bool
    security: str
    date: str                   # ISO, "" if none was given
    code: str
    shares: float | None
    price: float | None
    acquired: bool | None       # A: acquired; D: disposed; None if not given
    after: float | None         # shares owned after
    direct: bool = True
    nature: str = ""            # the nature of indirect ownership
    footnotes: tuple[str, ...] = ()   # the ids of the footnotes on any of its fields

    @property
    def open_market(self) -> bool:
        """An open-market or private purchase or sale of shares (Review C)."""
        return not self.derivative and self.code in OPEN_MARKET

    @property
    def value(self) -> float | None:
        """Shares × price, or None without both (a grant, a gift)."""
        if self.shares is None or self.price is None or self.price <= 0:
            return None
        return self.shares * self.price

    @property
    def what(self) -> str:
        return CODES.get(self.code, self.code or "—")


@dataclass(frozen=True)
class OwnershipFiling:
    """One Form 3, 4 or 5, or an amendment, as filed."""

    accession: str
    issuer_cik: int
    issuer_name: str
    symbol: str
    form: str                   # "4", "4/A", "3", "5"…
    filed: str                  # ISO, from the filing index
    period: str                 # the period of report, ISO
    original: str = ""          # an amendment's original filing date, ISO
    box: bool | None = None     # the 10b5-1 box: None where the form has none
    remarks: str = ""
    owners: tuple[Owner, ...] = ()
    lines: tuple[Line, ...] = ()
    footnotes: tuple[tuple[str, str], ...] = ()     # (id, text), as filed
    accepted: str = ""          # EDGAR's acceptance time, from the index
    source: str = "xml"

    @property
    def amendment(self) -> bool:
        return self.form.endswith("/A")

    @property
    def owner_key(self) -> tuple[int, ...]:
        """The reporting owners as a set: a joint filing's buyer is its set."""
        return tuple(sorted(o.cik for o in self.owners))

    @property
    def order(self) -> tuple[str, str, str]:
        return (self.filed, self.accepted, self.accession)

    @property
    def who(self) -> str:
        """The first owner, "with" the others (Review F)."""
        if not self.owners:
            return "—"
        first = self.owners[0].name
        rest = len(self.owners) - 1
        return first if not rest else f"{first}, with {rest} other{'s' if rest > 1 else ''}"

    def footnote(self, footnote_id: str) -> str:
        return next((text for i, text in self.footnotes if i == footnote_id), "")


def planned(filing: OwnershipFiling, line: Line) -> str:
    """Review D: "planned", "not planned" or "unknown".

    Planned: the box is ticked, or the remarks or one of the line's
    footnotes mention Rule 10b5-1 (not "not … 10b5-1"). Not planned: the
    box is there and unticked, and no text says it was. Unknown: neither.
    """
    if filing.box:
        return PLANNED
    texts = [filing.remarks, *(filing.footnote(i) for i in line.footnotes)]
    if any(_PLAN.search(t) and not _NOT_PLAN.search(t) for t in texts):
        return PLANNED
    return NOT_PLANNED if filing.box is False else UNKNOWN


@dataclass(frozen=True)
class Effective:
    """The filings that count: amendments in place of their originals."""

    filings: tuple[OwnershipFiling, ...]
    replaced: dict[str, str] = field(default_factory=dict)  # amendment -> what it replaced
    unmatched: tuple[str, ...] = ()                         # amendments counted as filed


def effective(filings: Iterable[OwnershipFiling]) -> Effective:
    """Review E: each amendment replaces its original.

    The original is the latest filing before the amendment (an earlier
    amendment included) with the same issuer, the same reporting owners,
    the same period of report, and a filing date equal to the amendment's
    original date. An amendment with no such filing stored counts as filed.
    """
    kept: list[OwnershipFiling] = []
    replaced: dict[str, str] = {}
    unmatched: list[str] = []
    for filing in sorted(filings, key=lambda f: f.order):
        if not filing.amendment:
            kept.append(filing)
            continue
        candidates = [f for f in kept
                      if f.issuer_cik == filing.issuer_cik and f.owner_key == filing.owner_key
                      and f.period == filing.period and filing.original
                      and (f.original if f.amendment else f.filed) == filing.original
                      and f.order < filing.order]
        if candidates:
            original = max(candidates, key=lambda f: f.order)
            kept.remove(original)
            replaced[filing.accession] = original.accession
        else:
            unmatched.append(filing.accession)
        kept.append(filing)
    return Effective(tuple(sorted(kept, key=lambda f: f.order)), replaced, tuple(unmatched))


@dataclass(frozen=True)
class Totals:
    """Open-market activity over a window (Review C, D, F)."""

    start: date                 # exclusive
    end: date                   # inclusive
    purchases: int              # lines
    sales: int
    buyers: int                 # distinct owner sets
    sellers: int
    bought: float               # dollars
    sold: float
    unpriced: int               # open-market lines without a price
    planned_sold: float         # dollars of sales planned
    unknown_sold: float         # dollars of sales whose plan is unknown
    set_aside: int = 0          # lines whose price can't be a share price (not in the dollars)

    @property
    def net(self) -> float:
        return self.bought - self.sold

    @property
    def planned_share(self) -> float | None:
        return self.planned_sold / self.sold if self.sold > 0 else None

    @property
    def unknown_share(self) -> float | None:
        return self.unknown_sold / self.sold if self.sold > 0 else None


#: The price guard (S4b, D147 as built). Filers type a total into the price
#: box: as filed, 2026 Q3 holds 40,000,000 shares "bought" at $40,000,000,
#: and 2015 Q3 lines over $1B a line sum to $9.6 trillion. Real large trades
#: sit at market prices (a $1.86B sale at $205).
PRICE_RATIO = 20.0              # this many times off its neighbours' median: a typo
PRICE_DAYS = 90                 # the neighbours: the issuer's lines within this many days...
PRICE_NEIGHBOURS = 2            # ...at least this many, from at least two other insiders
PRICE_CEILING = 10_000.0        # with no neighbours: above this, only BRK.A trades


def implausible_prices(filings: Iterable[OwnershipFiling]) -> frozenset[tuple[str, int]]:
    """Open-market lines, as (accession, line), whose price can't be a share
    price.

    - **With neighbours:** the same issuer's open-market prices within
      ``PRICE_DAYS`` days reported by *other* insiders (other owner sets):
      ``PRICE_NEIGHBOURS`` lines or more, from two insiders or more. A line
      more than ``PRICE_RATIO`` times above or below their median is set
      aside. Other insiders, because one filer's mistake repeats across its
      own filings (2015's Workhorse lines were all at $300,000–$569,055).
    - **Without:** a price at or above ``PRICE_CEILING`` is set aside.
      Berkshire's class A trades above it, and its insiders vouch for each
      other.

    A set-aside line still counts as a trade; only its dollars are left out,
    and pages say how many. A reverse split inside the window can set aside
    a true price; the count shows it, and the filing is one click away."""
    by_issuer: dict[int, list[tuple[date, float, tuple[int, ...], str, int]]] = {}
    for filing in filings:
        for line in filing.lines:
            if line.open_market and line.date and line.price and line.price > 0:
                by_issuer.setdefault(filing.issuer_cik, []).append(
                    (date.fromisoformat(line.date), line.price, filing.owner_key,
                     filing.accession, line.seq))
    flagged: set[tuple[str, int]] = set()
    for lines in by_issuer.values():
        lines.sort()
        days = [d for d, *_ in lines]
        for day, price, owners, accession, seq in lines:
            lo = bisect_left(days, day - timedelta(days=PRICE_DAYS))
            hi = bisect_right(days, day + timedelta(days=PRICE_DAYS))
            others = [(p, o) for _d, p, o, _a, _s in lines[lo:hi] if o != owners]
            if len(others) >= PRICE_NEIGHBOURS and len({o for _p, o in others}) >= 2:
                reference = median(p for p, _o in others)
                if price > reference * PRICE_RATIO or price < reference / PRICE_RATIO:
                    flagged.add((accession, seq))
            elif price >= PRICE_CEILING:      # a round $10,000.00 is a typo too (2015)
                flagged.add((accession, seq))
    return frozenset(flagged)


def months_before(day: date, months: int) -> date:
    """The same day ``months`` earlier, the month's last day if it's shorter."""
    year, month = divmod(day.year * 12 + day.month - 1 - months, 12)
    month += 1
    for d in (day.day, 30, 29, 28):
        try:
            return date(year, month, d)
        except ValueError:
            continue
    raise ValueError(f"no date {months} months before {day}")   # unreachable


def open_market_lines(filings: Iterable[OwnershipFiling]
                      ) -> list[tuple[OwnershipFiling, Line]]:
    return [(f, line) for f in filings for line in f.lines if line.open_market and line.date]


def totals(filings: Sequence[OwnershipFiling], end: date, months: int) -> Totals:
    """Open-market activity with dates in (end − months, end]. Pass the
    ``effective`` filings, so an amended trade counts once."""
    start = months_before(end, months)
    lo, hi = start.isoformat(), end.isoformat()
    aside = implausible_prices(filings)
    purchases = sales = unpriced = set_aside = 0
    buyers: set[tuple[int, ...]] = set()
    sellers: set[tuple[int, ...]] = set()
    bought = sold = planned_sold = unknown_sold = 0.0
    for filing, line in open_market_lines(filings):
        if not lo < line.date <= hi:
            continue
        value = line.value
        if (filing.accession, line.seq) in aside:
            value = None
            set_aside += 1
        elif value is None:
            unpriced += 1
        if line.code == PURCHASE:
            purchases += 1
            buyers.add(filing.owner_key)
            bought += value or 0.0
        else:
            sales += 1
            sellers.add(filing.owner_key)
            sold += value or 0.0
            state = planned(filing, line)
            if state == PLANNED:
                planned_sold += value or 0.0
            elif state == UNKNOWN:
                unknown_sold += value or 0.0
    return Totals(start, end, purchases, sales, len(buyers), len(sellers), bought, sold,
                  unpriced, planned_sold, unknown_sold, set_aside)


def monthly(filings: Sequence[OwnershipFiling]) -> list[tuple[str, float, float]]:
    """Each month's open-market dollars: ("2026-11", bought, sold), oldest
    first, without set-aside prices. Months with none are left out."""
    aside = implausible_prices(filings)
    months: dict[str, list[float]] = {}
    for filing, line in open_market_lines(filings):
        value = line.value
        if value is None or (filing.accession, line.seq) in aside:
            continue
        row = months.setdefault(line.date[:7], [0.0, 0.0])
        row[0 if line.code == PURCHASE else 1] += value
    return [(m, b, s) for m, (b, s) in sorted(months.items())]


def cites_rule_10b5_1(text: str) -> bool:
    """Whether ``text`` mentions Rule 10b5-1 at all (the data sets keep only
    such footnotes; ``planned`` then reads them, negation included)."""
    return bool(_PLAN.search(text or ""))


@dataclass(frozen=True)
class CompanyActivity:
    """One issuer's open-market activity in a window (S4b, Review G)."""

    cik: int
    name: str
    symbol: str                 # as filed, on its latest filing in the window
    buyers: int                 # distinct owner sets
    bought: float
    sellers: int
    sold: float
    planned_sold: float
    unknown_sold: float
    last: str                   # its latest trade in the window, ISO
    set_aside: int = 0          # lines whose price can't be a share price
    ticker: str = ""            # from the SEC's map by CIK (the service fills it)
    listed: bool = False        # whether the SEC's map has it

    @property
    def net(self) -> float:
        return self.bought - self.sold

    @property
    def planned_share(self) -> float | None:
        return self.planned_sold / self.sold if self.sold > 0 else None

    @property
    def unknown_share(self) -> float | None:
        return self.unknown_sold / self.sold if self.sold > 0 else None


def across(filings: Iterable[OwnershipFiling], start: date, end: date) -> list[CompanyActivity]:
    """Each issuer's open-market trades dated in (start, end], ranked by
    distinct buyers, then dollars bought, then dollars sold.

    Pass every filing needed to place amendments (``InsiderStore.
    activity_between`` gives them): ``effective`` runs per issuer here, so
    an amended trade counts once even when its original is in an earlier
    quarter.
    """
    lo, hi = start.isoformat(), end.isoformat()
    by_issuer: dict[int, list[OwnershipFiling]] = {}
    for filing in filings:
        by_issuer.setdefault(filing.issuer_cik, []).append(filing)
    rows = []
    for cik, group in by_issuer.items():
        buyers: set[tuple[int, ...]] = set()
        sellers: set[tuple[int, ...]] = set()
        bought = sold = planned_sold = unknown_sold = 0.0
        last, latest, set_aside = "", None, 0
        counted = effective(group).filings
        aside = implausible_prices(counted)
        for filing, line in open_market_lines(counted):
            if not lo < line.date <= hi:
                continue
            value = line.value or 0.0
            if (filing.accession, line.seq) in aside:
                value = 0.0
                set_aside += 1
            last = max(last, line.date)
            if latest is None or filing.order > latest.order:
                latest = filing
            if line.code == PURCHASE:
                buyers.add(filing.owner_key)
                bought += value
            else:
                sellers.add(filing.owner_key)
                sold += value
                state = planned(filing, line)
                if state == PLANNED:
                    planned_sold += value
                elif state == UNKNOWN:
                    unknown_sold += value
        if latest is None:
            continue
        rows.append(CompanyActivity(cik, latest.issuer_name, latest.symbol, len(buyers), bought,
                                    len(sellers), sold, planned_sold, unknown_sold, last,
                                    set_aside))
    rows.sort(key=lambda r: (-r.buyers, -r.bought, -r.sold, r.name))
    return rows
