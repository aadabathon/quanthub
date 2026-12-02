"""A company's SEC profile and filing index, as the SEC publishes them (S1,
CF, D139).

The SEC's submissions API (``data.sec.gov/submissions/CIK##########.json``)
gives two things this module turns into plain records:

- **the profile:** name, entity type, SIC code and its description,
  tickers and exchanges, fiscal-year end, state of incorporation, EIN,
  filer category, business address, phone, website, former names;
- **the filing index:** every filing's accession number, form, filing and
  report dates, acceptance time, 8-K items, primary document and its
  description, size, and whether it carries XBRL.

The newest filings (up to 1,000 or so) come in the main document's
``filings.recent``. Older ones come in further files it names
(``filings.files``), each holding the same arrays. MSFT's three hold
1,002, 2,009 and 1,539 filings, back to 1994. ``filings_from_submissions``
reads the main document and any older ones, keeping each accession once.

Nothing is interpreted beyond naming: a form's plain-English name and an
8-K's item titles (from Form 8-K's own item list). The page opens a
filing on EDGAR itself, where it reads as filed.
"""

from __future__ import annotations

import csv
import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

ARCHIVES = "https://www.sec.gov/Archives/edgar/data"

#: The filter's groups, in the page's order; "Other" is every form not
#: named here, and "All" is every form.
FORM_GROUPS: dict[str, frozenset[str]] = {
    "Annual and quarterly": frozenset({
        "10-K", "10-K/A", "10-Q", "10-Q/A", "10-KT", "10-KT/A", "20-F", "20-F/A", "40-F",
        "40-F/A", "ARS", "11-K", "11-K/A", "NT 10-K", "NT 10-Q"}),
    "Current reports": frozenset({"8-K", "8-K/A", "6-K", "6-K/A"}),
    "Proxies": frozenset({"DEF 14A", "DEFA14A", "DEFM14A", "DEFR14A", "PRE 14A", "PRER14A",
                          "DEF 14C", "PRE 14C", "PX14A6G", "PX14A6N", "DFAN14A"}),
    "Insiders and holders": frozenset({
        "3", "3/A", "4", "4/A", "5", "5/A", "144", "144/A", "SC 13D", "SC 13D/A", "SC 13G",
        "SC 13G/A", "SCHEDULE 13D", "SCHEDULE 13D/A", "SCHEDULE 13G", "SCHEDULE 13G/A",
        "13F-HR", "13F-HR/A"}),
    "Registrations and offerings": frozenset({
        "S-1", "S-1/A", "S-3", "S-3/A", "S-3ASR", "S-4", "S-4/A", "S-8", "S-8 POS", "F-1",
        "F-3", "F-4", "424B1", "424B2", "424B3", "424B4", "424B5", "424B7", "424B8", "FWP",
        "8-A12B", "8-A12G", "POSASR"}),
}
ALL, OTHER = "All", "Other"
GROUPS = (ALL, *FORM_GROUPS, OTHER)

#: Plain names for common forms; others show their primary document's
#: description, or the form itself.
FORM_NAMES = {
    "10-K": "Annual report", "10-K/A": "Annual report, amended", "10-Q": "Quarterly report",
    "10-Q/A": "Quarterly report, amended", "20-F": "Annual report (foreign issuer)",
    "40-F": "Annual report (Canadian issuer)", "6-K": "Current report (foreign issuer)",
    "8-K": "Current report", "8-K/A": "Current report, amended",
    "ARS": "Annual report to shareholders", "11-K": "Employee plan's annual report",
    "NT 10-K": "Notice of a late annual report", "NT 10-Q": "Notice of a late quarterly report",
    "DEF 14A": "Proxy statement", "DEFA14A": "Additional proxy materials",
    "PRE 14A": "Preliminary proxy statement",
    "PX14A6G": "Shareholder's exempt proxy solicitation",
    "3": "Insider's initial holdings", "4": "Insider transaction", "5": "Insider's annual "
    "holdings", "144": "Notice of a proposed sale of restricted stock",
    "SC 13D": "Over 5% holder, active", "SC 13G": "Over 5% holder, passive",
    "13F-HR": "Institutional manager's holdings", "S-1": "Registration statement",
    "S-3": "Shelf registration", "S-3ASR": "Automatic shelf registration",
    "S-8": "Employee plan registration", "424B2": "Prospectus", "424B5": "Prospectus",
    "FWP": "Free writing prospectus", "SD": "Specialized disclosure (conflict minerals)",
    "8-A12B": "Registration of a listed class",
}

#: Form 8-K's items, by number (the form's own list, shortened).
ITEMS_8K = {
    "1.01": "Material agreement", "1.02": "Material agreement ended",
    "1.03": "Bankruptcy or receivership", "1.04": "Mine safety",
    "1.05": "Cybersecurity incident", "2.01": "Acquisition or disposition completed",
    "2.02": "Results of operations", "2.03": "New financial obligation",
    "2.04": "Obligation accelerated", "2.05": "Exit or disposal costs",
    "2.06": "Material impairment", "3.01": "Delisting or listing-rule notice",
    "3.02": "Unregistered equity sale", "3.03": "Holders' rights modified",
    "4.01": "Auditor changed", "4.02": "Past financial statements not to be relied on",
    "5.01": "Change in control", "5.02": "Directors or officers changed",
    "5.03": "Articles, bylaws or fiscal year changed",
    "5.04": "Benefit-plan trading suspended", "5.05": "Code of ethics changed or waived",
    "5.06": "Shell company status changed", "5.07": "Shareholder vote",
    "5.08": "Shareholder director nominations", "7.01": "Regulation FD disclosure",
    "8.01": "Other events", "9.01": "Financial statements and exhibits",
}


@dataclass(frozen=True)
class Filing:
    """One filing in a company's index, as the SEC lists it."""

    accession: str
    form: str
    filed: str                  # YYYY-MM-DD
    report_date: str = ""       # the period or event date, "" if none
    accepted: str = ""          # EDGAR's acceptance time, ISO
    items: str = ""             # an 8-K's item numbers, "2.02,9.01"
    primary_document: str = ""
    description: str = ""       # the primary document's, as listed
    size: int = 0               # bytes
    xbrl: bool = False

    @property
    def folder(self) -> str:
        return self.accession.replace("-", "")

    def index_url(self, cik: int) -> str:
        """The filing's index page on EDGAR: every document in it."""
        return f"{ARCHIVES}/{int(cik)}/{self.folder}/{self.accession}-index.htm"

    def document_url(self, cik: int) -> str:
        """The primary document on EDGAR, or the index when none is named."""
        if not self.primary_document:
            return self.index_url(cik)
        return f"{ARCHIVES}/{int(cik)}/{self.folder}/{self.primary_document}"

    @property
    def title(self) -> str:
        """What the filing is, in words: an 8-K's items, a form's name, or
        its document's description."""
        if self.items and self.form.startswith(("8-K", "6-K")):
            named = [ITEMS_8K.get(i.strip(), f"Item {i.strip()}")
                     for i in self.items.split(",") if i.strip()]
            return "; ".join(named)
        if self.form in FORM_NAMES:
            return FORM_NAMES[self.form]
        description = self.description.strip()
        if description and description.upper() != self.form.upper():
            return description[:1].upper() + description[1:].lower()
        return self.form


@dataclass(frozen=True)
class CompanyProfile:
    """A company's profile from the SEC (module docstring)."""

    cik: int
    name: str
    entity_type: str = ""
    sic: str = ""
    sic_description: str = ""
    tickers: tuple[str, ...] = ()
    exchanges: tuple[str, ...] = ()
    fiscal_year_end: str = ""          # MMDD, "0630"
    state_of_incorporation: str = ""
    ein: str = ""
    category: str = ""
    business_address: str = ""
    phone: str = ""
    website: str = ""
    former_names: tuple[tuple[str, str, str], ...] = field(default=())  # (name, from, to)

    @property
    def fiscal_year_end_text(self) -> str:
        """ "0630" as "June 30", or "" if the SEC gives none."""
        if len(self.fiscal_year_end) != 4 or not self.fiscal_year_end.isdigit():
            return ""
        month, day = int(self.fiscal_year_end[:2]), int(self.fiscal_year_end[2:])
        if not 1 <= month <= 12:
            return ""
        return f"{date(2000, month, 1):%B} {day}"

    def to_json(self) -> str:
        return json.dumps(asdict(self), sort_keys=True)

    @classmethod
    def from_json(cls, text: str) -> CompanyProfile:
        raw = json.loads(text)
        raw["tickers"] = tuple(raw.get("tickers") or ())
        raw["exchanges"] = tuple(raw.get("exchanges") or ())
        raw["former_names"] = tuple(tuple(n) for n in raw.get("former_names") or ())
        return cls(**raw)


def _text(value) -> str:
    return "" if value is None else str(value)


def _address(raw: Mapping | None) -> str:
    if not raw:
        return ""
    parts = [raw.get("street1"), raw.get("street2"), raw.get("city"),
             " ".join(p for p in (_text(raw.get("stateOrCountry")),
                                  _text(raw.get("zipCode"))) if p)]
    return ", ".join(_text(p) for p in parts if p)


def profile_from_submissions(doc: Mapping) -> CompanyProfile:
    """The profile in a submissions document (module docstring)."""
    if "cik" not in doc or "name" not in doc:
        raise ValueError("not an SEC submissions document: no cik or name")
    business = (doc.get("addresses") or {}).get("business")
    former = tuple((_text(n.get("name")), _text(n.get("from"))[:10], _text(n.get("to"))[:10])
                   for n in doc.get("formerNames") or () if n.get("name"))
    return CompanyProfile(
        cik=int(doc["cik"]), name=_text(doc["name"]), entity_type=_text(doc.get("entityType")),
        sic=_text(doc.get("sic")), sic_description=_text(doc.get("sicDescription")),
        tickers=tuple(_text(t) for t in doc.get("tickers") or ()),
        exchanges=tuple(_text(e) for e in doc.get("exchanges") or () if e),
        fiscal_year_end=_text(doc.get("fiscalYearEnd")),
        state_of_incorporation=_text(doc.get("stateOfIncorporation")),
        ein=_text(doc.get("ein")), category=_text(doc.get("category")),
        business_address=_address(business), phone=_text(doc.get("phone")),
        website=_text(doc.get("website")), former_names=former)


def _rows(arrays: Mapping) -> list[Filing]:
    """Filings from the SEC's parallel arrays (``filings.recent``, or an
    older file's top level). A row without an accession, a form or a
    filing date is skipped."""
    accessions = arrays.get("accessionNumber") or []

    def column(key, default):
        values = arrays.get(key) or []
        return [values[i] if i < len(values) and values[i] is not None else default
                for i in range(len(accessions))]

    forms, filed = column("form", ""), column("filingDate", "")
    reported, accepted = column("reportDate", ""), column("acceptanceDateTime", "")
    items, documents = column("items", ""), column("primaryDocument", "")
    descriptions, sizes = column("primaryDocDescription", ""), column("size", 0)
    xbrl = column("isXBRL", 0)
    out = []
    for i, accession in enumerate(accessions):
        if not accession or not forms[i] or not filed[i]:
            continue
        out.append(Filing(_text(accession), _text(forms[i]), _text(filed[i])[:10],
                          _text(reported[i])[:10], _text(accepted[i]), _text(items[i]),
                          _text(documents[i]), _text(descriptions[i]), int(sizes[i] or 0),
                          bool(xbrl[i])))
    return out


def filings_from_submissions(doc: Mapping, older: Iterable[Mapping] = ()) -> list[Filing]:
    """Every filing in the main document's ``filings.recent`` and in the
    older files' arrays, each accession once, latest filed first."""
    seen: dict[str, Filing] = {}
    for filing in _rows((doc.get("filings") or {}).get("recent") or {}):
        seen.setdefault(filing.accession, filing)
    for arrays in older:
        for filing in _rows(arrays):
            seen.setdefault(filing.accession, filing)
    return sorted(seen.values(), key=lambda f: (f.filed, f.accepted, f.accession),
                  reverse=True)


def older_files(doc: Mapping) -> list[str]:
    """The names of the older files the main document points to."""
    return [_text(f.get("name")) for f in (doc.get("filings") or {}).get("files") or ()
            if f.get("name")]


def group_of(form: str) -> str:
    for name, forms in FORM_GROUPS.items():
        if form in forms:
            return name
    return OTHER


def select(filings: Sequence[Filing], group: str = ALL, form: str = "",
           since: date | None = None) -> list[Filing]:
    """The filings in ``group``, whose form contains ``form`` (any case),
    filed on or after ``since``; the order is kept."""
    if group not in GROUPS:
        raise ValueError(f"unknown group {group!r}; one of {GROUPS}")
    wanted = form.strip().upper()
    out = []
    for f in filings:
        if group != ALL and group_of(f.form) != group:
            continue
        if wanted and wanted not in f.form.upper():
            continue
        if since is not None and f.filed < since.isoformat():
            continue
        out.append(f)
    return out


EXPORT_COLUMNS = ("accession", "filed", "form", "title", "report_date", "items", "size",
                  "xbrl", "document_url", "index_url")


def write_csv(filings: Sequence[Filing], cik: int, path) -> Path:
    """The filings as listed, with their EDGAR addresses."""
    path = Path(path)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(EXPORT_COLUMNS)
        for f in filings:
            writer.writerow([f.accession, f.filed, f.form, f.title, f.report_date, f.items,
                             f.size, int(f.xbrl), f.document_url(cik), f.index_url(cik)])
    return path
