"""The SEC's Insider Transactions Data Sets: every issuer's Forms 3, 4 and
5, a quarter a file (S4b, D144; S4a is ``data/insiders.py``).

**Approved 2026-12-03 (D147), every review point as proposed;** what
building changed is under "As built", at the end.

Why
---
S4a fetches one company's filings at a time, two years back. S4b loads the
SEC's quarterly files, every issuer back to 2006. That gives two things:
- **Each company's history** on INS, before S4a's window.
- **A view across companies:** who's buying, by how many insiders. Godel
  has nothing like it. A later desk voice can test insider buying on it.

What the SEC gives (checked 2026-12-03)
---------------------------------------
**The listing page** (``sec.gov/data-research/sec-markets-data/
insider-transactions-data-sets``):
- 83 zips, 2006 Q1 to 2026 Q3, 7.6 to 16.5 MB each, 887 MB in all.
- **The links aren't one pattern:** the two newest are under
  ``files/datastandardsinnovation/data/…``, the other 81 under
  ``files/structureddata/data/…``.

**One quarter, read whole** (2026q3_form345.zip, 8.26 MB, downloaded with
the maintainer's leave; none of it is in the repository):
- **The members:** eight tab-separated tables, a JSON metadata file and a
  readme.
- **The counts:** 38,152 filings, filed from 2026-07-01 to 2026-09-30
  (12,736 in July, 13,791 in August, 11,625 in September):
  - 33,521 Form 4s, 3,869 Form 3s, 627 4/As, 100 3/As, 35 Form 5s;
  - 41,346 reporting owners;
  - 59,885 Table I lines and 19,205 Table II lines;
  - 93,807 footnotes, 265 characters on average (27 MB of text).
- **Table I's codes:** S 25,441, A 9,817, M 7,433, F 6,802, P 5,184,
  J 1,679, D 1,382, G 1,035, C 903, L 65. So 30,625 lines are open-market
  purchases or sales.
- **The 10b5-1 box is there.** ``SUBMISSION`` has ``AFF10B5ONE``. The PDF
  readme on the SEC's site omits it, but the readme inside the zip
  documents it.
  - **Its values, as filed:** "0" (22,834), "false" (6,314), blank
    (3,969), "1" (3,798), "true" (1,237).
- **The formats:**
  - **Dates** are ``DD-MON-YYYY``.
  - **Prices** are to the cent (``NUMBER(16,2)``). The XML gives four
    decimals.
  - **A field's footnote ids** can be several: ``"F2, F1"``.
  - **Relationships** read like ``"Director,Officer,TenPercentOwner"``.
- **Symbols are as filed, and unreliable.** 78 issuers' were blank or
  "NONE": non-traded funds (Fundrise's interval funds) and employee-owned
  companies (Davey Tree). They file Form 4s too.

**Imported into S4a's tables** (open-market filings only, Review A):
- **What's kept:** 12,961 filings, 30,625 lines, 14,922 owners, and the
  4,422 footnotes those lines cite that mention 10b5-1.
- **The cost:** parsed in 0.8 s, stored in 0.3 s, **8.8 MB**.
- **What it shows:**
  - 2,847 issuers with open-market trades;
  - $56.1B sold, 46% planned, none unknown;
  - 84 amendments matched within the quarter, 128 whose originals are in
    earlier quarters.
- **The most buyers in the quarter:** TSMC (31 distinct owner sets),
  Bradesco (22, $30.0M), then a long tail. So the view should rank by
  buyers and dollars together, and name each company.

The design
----------
**Review A, what to keep.**
- **Proposed:** for every issuer, the filings with an open-market purchase
  or sale (P or S in Table I), with:
  - their owners;
  - those lines;
  - the remarks;
  - only the footnotes those lines cite that mention Rule 10b5-1. The
    planned rule needs no more.

  That's 8.8 MB a quarter (Q3 2026).
- **Not kept:** other codes, Table II, holdings, signatures, and the other
  footnotes (93,807 a quarter). They're all on EDGAR; INS opens the
  filing.
- **The alternative:** everything. The footnotes alone are about 25 MB of
  text a quarter, gigabytes over 20 years.

**Review B, how far back.**
- **Proposed:** on request, newest first.
  - **"Fetch history":** the last three years, 12 quarters: about 110 MB
    downloaded and about 105 MB stored.
  - **"Back to 2006":** the rest, 83 quarters in all: 887 MB downloaded,
    about 0.75–1 GB stored (the 2006–2008 files were larger).
  - **For scale:** today's store is about 16 MB.
- **The alternative:** all 83 quarters at once.

**Review C, the XML and the data sets together.**
- **Keyed by accession, and the XML wins:**
  - the import skips accessions S4a has stored from XML;
  - a later XML fetch replaces a data-set copy whole (S4a's ``save``).
- **INS marks data-set rows:** "from the SEC's data sets: prices to the
  cent; footnotes on EDGAR".

**Review D, planned or not.**
- **The rule is S4a's,** with the data sets' box read like the XML's:
  "1"/"true" ticked, "0"/"false" unticked, blank absent.
- **Older quarters,** from before the box (2023), may lack the column or
  leave it blank. There the words decide, else "unknown". The build
  checks one older quarter.

**Review E, the links.**
- **Proposed:** read from the listing page each time, never built from a
  pattern: the two folders show a pattern would break.
- **The alternative:** build the URL and try both folders.

**Review F, how fresh.**
- **The lag:** the data sets are quarterly. The newest, read 2026-12-03,
  holds filings through 2026-09-30.
- **So the view across companies** says "through <the latest filing date
  stored>".
- **A company's recent months** come from S4a's fetch, as now.

**Review G, the view across companies** (on INS):
- **Proposed:** an "Across companies" card on INS, beside the company
  cards.
  - **The window:** 30, 90 or 180 days back from the latest stored filing.
  - **The ranking:** companies by distinct buyers, then dollars bought.
  - **The columns:**
    - the company (name, and ticker);
    - buyers, bought, sellers, sold, net;
    - the planned share of sales.
  - **The filters:** listed companies only (a ticker in the SEC's map) by
    default; a minimum number of buyers.
  - **A double-click** shows that company on INS.
- **The alternative:** a page of its own.

**Review H, tickers.**
- **Proposed:** a company's ticker comes from the SEC's ticker map S1
  stores (``sec_tickers``), by CIK.
- **The filed symbol** is the fallback, marked "as filed".
- **No ticker at all:** "not listed".

**Review I, fetching.**
- **"Fetch history" on INS** is a ``StepChain``:
  - **First,** the listing page.
  - **Then one step per missing quarter, newest first:**
    - download the zip through ``SecClient.get`` (the identity and
      throttle), held in memory (at most 17 MB);
    - parse it as a stream;
    - store it;
    - record the quarter as loaded.
- **"Stop"** ends after the quarter under way; running it again resumes.
- **It needs ``[sec] identity``.** Never at launch.

**Review J, the store** (schema v20, after a backup, D36):
- **``insider_datasets``:** a row per quarter loaded: the quarter, URL,
  fetched at, SHA-256, filings and lines kept.
- **An index on ``insider_transactions (date)``,** for the view's window
  across issuers.
- **Amendments count once across quarters:** ``effective`` runs per
  issuer over all its stored filings, not just the window's.

Fit with the hard rules
-----------------------
- **Layering:**
  - **providers** (this module): a zip's bytes as ``OwnershipFiling``\\ s,
    with ``zipfile`` and ``csv`` from the standard library;
  - **``data/insiders.py``:** the view across companies, pure;
  - **``storage/insider_store.py``:** keeps;
  - **``services/insiders.py``:** the steps;
  - **INS:** shows.
- **No new dependency.**
- **Data:** the SEC's public data. The tests use a small synthetic zip in
  the SEC's layout, not the downloaded file.

API sketch
----------
- **``listing(html) -> list[Quarter]``:** ``Quarter(year, quarter, url,
  size_mb)``, from the page's links.
- **``parse_quarter(payload, keep=open_market) -> Imported``:** the
  filings kept, with counts (filings, lines, issuers) and anything
  skipped.
- **``data.insiders.across(filings, start, end) -> list[CompanyActivity]``**
  and ``CompanyActivity(cik, name, ticker, buyers, bought, sellers, sold,
  planned_share)``.

Validation plan (tests)
-----------------------
1. **A synthetic zip in the SEC's layout** (tab-separated, ``DD-MON-YYYY``,
   ``"F2, F1"`` footnote ids, every box spelling):
   - P and S kept, others dropped;
   - only the 10b5-1 footnotes kept;
   - owners' relationships read;
   - the box's five spellings.
2. **The listing:** links from both folders, sizes, a malformed row
   skipped.
3. **XML wins:** an accession stored from XML is skipped by the import,
   and a data-set copy is replaced by a later XML fetch.
4. **Across companies:**
   - buyers counted by owner set;
   - amendments matched to an original in an earlier quarter;
   - the window's edges;
   - the listed-only filter;
   - tickers by CIK, with the "as filed" fallback.
5. **The store:** the v19 → v20 step; a quarter recorded once; a resume
   fetching only missing quarters.
6. **The real-data check:** the downloaded 2026 Q3 file through the app's
   own parser on a scratch store. The counts above must reproduce, along
   with the view's top companies. One older quarter, about 2015,
   downloaded with leave, checks the box column before 2023.
7. **Rendering:** INS with the "Across companies" card at 1920 and 1280 px.

As built (2026-12-03)
---------------------
- **The 2026 Q3 file through the app's own code** reproduced the counts
  above, on a scratch store:
  - 12,961 filings, 30,625 lines, 2,847 companies, 0 skipped;
  - parsed and stored in 1.3 s, 10.2 MB;
  - the 90-day view read in 0.4 s;
  - top by buyers: TSMC (31), Bradesco (22), Columbia Financial (16).
- **2015 Q3** (8.5 MB, downloaded with leave) has **no ``AFF10B5ONE``
  column**: 13 columns against 2026's 14.
  - It imports cleanly: 14,703 filings, 30,203 open-market lines, 3,122
    companies, 0 skipped, 0.8 s.
  - Its sales are 1% planned by the words and 99% unknown, as Review D
    expects.
- **Prices as filed have gross typos, so the dollars needed a guard**
  (``data/insiders.implausible_prices``). Filers type a total, or a
  thousand times the price, into the price box:
  - 2026 Q3: 40,000,000 shares "bought" at $40,000,000 a share (Angel
    Oak), $1.6 quadrillion in one line;
  - 2015 Q3: 5,000,000 shares at $500,000 (Workhorse, every line of one
    filer), and $9.6 trillion across the 80 lines of over $1B.

  **The rule:**
  - **With neighbours:** a line is set aside when its price is more than
    20 times off the median of other insiders' prices for the same company
    within 90 days (two lines or more, from two insiders or more).
  - **Without:** a price of $10,000 or more is set aside. Only BRK.A
    trades higher, and its insiders vouch for each other.

  A set-aside line still counts as a trade; its dollars don't, and pages
  say how many.
  - **After it:** 2026 Q3 has $7.8B bought and $44.3B sold. Real high
    prices are kept: NVR at $6,432, AutoZone at $3,100, Aetos fund units at
    $7,333, Diamondback's $1.86B sale at $205.
  - **Its limit:** a shell company's single filer typing about $990 a
    share passes. 2015 Q3's sales still hold hundreds of billions of such
    shells: UPOD, Corvus, Pixtel, Moxian at around 10,000,000 shares each.
    They only inflate those companies' own rows. Those rank last (no
    buyers), and the listed-only filter drops them once a ticker map is
    stored.
- **A company known only from the quarterly files opens on INS,** by CIK
  or by its symbol as filed. Without its filing index (S1) the view says
  so, and "Fetch insiders" adds the index and the latest months.
- **With no SEC ticker map stored,** "listed" can't be told: the view
  shows every company and says why, rather than none.
- **Two names changed:**
  - **The 10b5-1 test** is ``cites_rule_10b5_1``. Its first name, ending
    in an underscore and "plan", matched the public tree's check for the
    names of private plan documents.
  - **The page reads the data-set source name through the service:**
    pages don't import providers (the layering test).
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from quant_hub.data.insiders import (
    OPEN_MARKET,
    Line,
    Owner,
    OwnershipFiling,
    cites_rule_10b5_1,
)

SOURCE = "data set"
LISTING_URL = ("https://www.sec.gov/data-research/sec-markets-data/"
               "insider-transactions-data-sets")
SEC = "https://www.sec.gov"
_LINK = re.compile(r'href="([^"]*insider-transactions-data-sets/(\d{4})q([1-4])_form345\.zip)"',
                   re.IGNORECASE)
_SIZE = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*MB", re.IGNORECASE)
_MONTHS = {m: i for i, m in enumerate(("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG",
                                       "SEP", "OCT", "NOV", "DEC"), 1)}
_BOX = {"1": True, "true": True, "0": False, "false": False}
_FIELD_LIMIT = 10_000_000          # a footnote or remark can be long


class DataSetError(ValueError):
    """A listing or a quarter's file can't be read; the message says what."""


@dataclass(frozen=True, order=True)
class Quarter:
    """One quarterly file on the SEC's listing page (Review E)."""

    year: int
    quarter: int
    url: str = ""
    size_mb: float | None = None

    @property
    def key(self) -> str:
        return f"{self.year}q{self.quarter}"

    @property
    def label(self) -> str:
        return f"{self.year} Q{self.quarter}"

    @property
    def last_day(self) -> str:
        """The quarter's last day, ISO: the newest file's "through" date."""
        return f"{self.year}-{3 * self.quarter:02d}-{(31, 30, 30, 31)[self.quarter - 1]}"


def listing(html: str) -> list[Quarter]:
    """The quarterly files a listing page links to, newest first. Each row
    of the page's table names one file and its size; the links are read as
    given (two folders, Review E), made absolute."""
    found: dict[str, Quarter] = {}
    for chunk in re.split(r"<tr[\s>]", html, flags=re.IGNORECASE)[1:]:
        link = _LINK.search(chunk)
        if link is None:
            continue
        size = _SIZE.search(re.sub(r"<[^>]+>", " ", chunk))
        url = link.group(1)
        url = SEC + url if url.startswith("/") else url
        quarter = Quarter(int(link.group(2)), int(link.group(3)), url,
                          float(size.group(1)) if size else None)
        found.setdefault(quarter.key, quarter)
    return sorted(found.values(), reverse=True)


@dataclass(frozen=True)
class Imported:
    """What one quarter's file gave (Review A)."""

    filings: tuple[OwnershipFiling, ...]
    submissions: int            # filings in the file
    lines: int                  # Table I lines in the file
    kept_lines: int             # open-market lines kept
    skipped: int                # open-market lines that couldn't be read, or already stored

    @property
    def issuers(self) -> int:
        return len({f.issuer_cik for f in self.filings})


def _iso(text: str) -> str:
    """"29-JUL-2026" as "2026-07-29"; "" for none. Raises DataSetError."""
    text = text.strip()
    if not text:
        return ""
    try:
        day, month, year = text.split("-")
        return f"{int(year):04d}-{_MONTHS[month.upper()]:02d}-{int(day):02d}"
    except (ValueError, KeyError):
        raise DataSetError(f"{text!r} isn't a DD-MON-YYYY date") from None


def _number(text: str) -> float | None:
    try:
        return float(text) if text.strip() else None
    except ValueError:
        return None


def _rows(archive: zipfile.ZipFile, table: str) -> Iterator[dict[str, str]]:
    member = next((i.filename for i in archive.infolist()
                   if i.filename.upper().rsplit("/", 1)[-1] == f"{table}.TSV"), None)
    if member is None:
        raise DataSetError(f"the file has no {table} table")
    with archive.open(member) as raw:
        reader = csv.reader(io.TextIOWrapper(raw, encoding="utf-8", newline=""),
                            delimiter="\t", quoting=csv.QUOTE_NONE)
        header = next(reader, None)
        if header is None:
            raise DataSetError(f"{table} is empty")
        for row in reader:
            yield dict(zip(header, row, strict=False))


def _footnote_ids(row: dict[str, str]) -> tuple[str, ...]:
    """Every footnote id on a line's fields: "F2, F1" is two."""
    return tuple(dict.fromkeys(i.strip() for key, value in row.items()
                               if key.endswith("_FN") and value
                               for i in value.split(",") if i.strip()))


def parse_quarter(payload: bytes, skip: Iterable[str] = ()) -> Imported:
    """One quarter's zip as the filings Review A keeps: every filing with an
    open-market purchase or sale in Table I, with its owners, those lines,
    its remarks and only the footnotes they cite that mention Rule 10b5-1.
    Accessions in ``skip`` (stored from XML, Review C) are left out. Raises
    ``DataSetError`` for a file that isn't the SEC's layout."""
    csv.field_size_limit(_FIELD_LIMIT)
    try:
        archive = zipfile.ZipFile(io.BytesIO(payload))
    except zipfile.BadZipFile:
        raise DataSetError("not a zip file") from None
    skip = set(skip)
    lines: dict[str, list[Line]] = {}
    total = skipped = 0
    for row in _rows(archive, "NONDERIV_TRANS"):
        total += 1
        if row.get("TRANS_CODE", "").strip().upper() not in OPEN_MARKET:
            continue
        accession = row.get("ACCESSION_NUMBER", "")
        if accession in skip:
            skipped += 1
            continue
        try:
            day = _iso(row.get("TRANS_DATE", ""))
        except DataSetError:
            skipped += 1
            continue
        kept = lines.setdefault(accession, [])
        kept.append(Line(
            seq=len(kept) + 1, derivative=False, security=row.get("SECURITY_TITLE", ""),
            date=day, code=row["TRANS_CODE"].strip().upper(),
            shares=_number(row.get("TRANS_SHARES", "")),
            price=_number(row.get("TRANS_PRICEPERSHARE", "")),
            acquired={"A": True, "D": False}.get(row.get("TRANS_ACQUIRED_DISP_CD", "").strip()),
            after=_number(row.get("SHRS_OWND_FOLWNG_TRANS", "")),
            direct=row.get("DIRECT_INDIRECT_OWNERSHIP", "").strip().upper() != "I",
            nature=row.get("NATURE_OF_OWNERSHIP", ""), footnotes=_footnote_ids(row)))
    cited = {(a, i) for a, kept in lines.items() for line in kept for i in line.footnotes}
    notes: dict[str, list[tuple[str, str]]] = {}
    for row in _rows(archive, "FOOTNOTES"):
        key = (row.get("ACCESSION_NUMBER", ""), row.get("FOOTNOTE_ID", ""))
        if key in cited and cites_rule_10b5_1(row.get("FOOTNOTE_TXT", "")):
            notes.setdefault(key[0], []).append((key[1], " ".join(row["FOOTNOTE_TXT"].split())))
    owners: dict[str, list[Owner]] = {}
    for row in _rows(archive, "REPORTINGOWNER"):
        accession = row.get("ACCESSION_NUMBER", "")
        if accession not in lines:
            continue
        try:
            cik = int(row.get("RPTOWNERCIK", ""))
        except ValueError:
            continue
        roles = {p.strip().upper() for p in row.get("RPTOWNER_RELATIONSHIP", "").split(",")}
        owners.setdefault(accession, []).append(Owner(
            cik, row.get("RPTOWNERNAME", ""), "DIRECTOR" in roles, "OFFICER" in roles,
            "TENPERCENTOWNER" in roles, "OTHER" in roles,
            row.get("RPTOWNER_TITLE", "") or row.get("RPTOWNER_TXT", "")))
    filings: list[OwnershipFiling] = []
    submissions = 0
    for row in _rows(archive, "SUBMISSION"):
        submissions += 1
        accession = row.get("ACCESSION_NUMBER", "")
        if accession not in lines:
            continue
        try:
            filings.append(OwnershipFiling(
                accession=accession, issuer_cik=int(row.get("ISSUERCIK", "")),
                issuer_name=row.get("ISSUERNAME", ""),
                symbol=row.get("ISSUERTRADINGSYMBOL", "").strip().upper(),
                form=row.get("DOCUMENT_TYPE", "").strip().upper(),
                filed=_iso(row.get("FILING_DATE", "")),
                period=_iso(row.get("PERIOD_OF_REPORT", "")),
                original=_iso(row.get("DATE_OF_ORIG_SUB", "")),
                box=_BOX.get(row.get("AFF10B5ONE", "").strip().lower()),
                remarks=" ".join(row.get("REMARKS", "").split()),
                owners=tuple(owners.get(accession, ())), lines=tuple(lines[accession]),
                footnotes=tuple(notes.get(accession, ())), source=SOURCE))
        except (ValueError, DataSetError):
            continue                 # an unreadable filing: its lines count as skipped below
    placed = {f.accession for f in filings}
    skipped += sum(len(kept) for a, kept in lines.items() if a not in placed)
    return Imported(tuple(filings), submissions, total, sum(len(f.lines) for f in filings),
                    skipped)
