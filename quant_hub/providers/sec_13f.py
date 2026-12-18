"""The SEC's Form 13F data sets: the listing page and one window's zip,
read as streams (HDSa, D170; the design is ``docs/godel-holders-design.md``).

The rules that turn these filings into holders are ``data/holders.py``;
this module only reads.

What the SEC gives (checked 2026-12-16, the design's sections 2 and 3)
---------------------------------------------------------------------
- **The listing page** links one zip per filing window: three months of
  filings since March 2024 (``01sep2026-30nov2026_form13f.zip``), one
  calendar quarter before that (``2023q4_form13f.zip``), back to 2013.
  55 links on 2026-12-16.
- **The links sit in two folders:** the two newest under
  ``files/datastandardsinnovation/data/…``, the rest under
  ``files/structureddata/data/…``. So they're read from the page each
  time, never built (as D147 found for the insider data sets).
- **The sizes say "MB" but are binary megabytes:** "104.09 MB" is
  109,149,889 bytes. ``Window.size_mib`` keeps the page's number.
- **A window's zip** holds seven tab-separated UTF-8 tables keyed by
  ``ACCESSION_NUMBER``, with dates as ``DD-MON-YYYY``, plus a JSON
  metadata file and the readme. Four are read:
  - ``SUBMISSION``: the filing date, ``SUBMISSIONTYPE``, the filer's CIK
    and the report period;
  - ``COVERPAGE``: ``REPORTTYPE``, ``AMENDMENTTYPE`` and ``AMENDMENTNO``,
    and the manager's name;
  - ``SUMMARYPAGE``: the table's line count, and whether confidential
    lines were left out;
  - ``INFOTABLE``: one line a holding (4,234,472 in the window measured).
  ``OTHERMANAGER``, ``OTHERMANAGER2`` and ``SIGNATURE`` aren't: no rule
  reads them.
- **The holdings lines come grouped by filing,** each filing's together,
  so ``holdings`` sums them one filing at a time, at a peak of tens of
  megabytes, never the whole table. A filing whose lines came in two runs
  would come back twice, and the caller adds the two.

The checks
----------
- **A table's header** must name the columns this module reads; a column
  it doesn't know is accepted (the SEC adds some, as in March 2024).
- **A row with an unreadable date** is skipped and counted, as is a
  holdings line with an unreadable number; neither stops the window.
- **A zip without a table** this module reads is refused.

The download
------------
A window is about 105 MiB, too large to hold in memory as S4b holds its
quarters (17 MB). ``SecClient.download`` writes it to a temporary file as
it arrives, under the identity and throttle, and the service deletes the
file once the window is stored: the zip is never kept (the design's
section 7).
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from quant_hub.data.holders import (
    Filing,
    Holding,
    HoldingSum,
    value_multiplier,
    window_period,
)

LISTING_URL = "https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets"
SEC = "https://www.sec.gov"
_LINK = re.compile(
    r'href="([^"]*/((?:\d{2}[a-z]{3}\d{4})-(?:\d{2}[a-z]{3}\d{4})|\d{4}q[1-4])_form13f\.zip)"',
    re.IGNORECASE)
_RANGE = re.compile(r"(\d{2})([a-z]{3})(\d{4})-(\d{2})([a-z]{3})(\d{4})", re.IGNORECASE)
_QUARTER = re.compile(r"(\d{4})q([1-4])", re.IGNORECASE)
_SIZE = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*MB", re.IGNORECASE)
_MONTHS = {m: i for i, m in enumerate(("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG",
                                       "SEP", "OCT", "NOV", "DEC"), 1)}

# The columns each table must have; any others are accepted.
COLUMNS = {
    "SUBMISSION": ("ACCESSION_NUMBER", "FILING_DATE", "SUBMISSIONTYPE", "CIK", "PERIODOFREPORT"),
    "COVERPAGE": ("ACCESSION_NUMBER", "AMENDMENTNO", "AMENDMENTTYPE", "FILINGMANAGER_NAME",
                  "REPORTTYPE"),
    "SUMMARYPAGE": ("ACCESSION_NUMBER", "TABLEENTRYTOTAL", "ISCONFIDENTIALOMITTED"),
    "INFOTABLE": ("ACCESSION_NUMBER", "NAMEOFISSUER", "TITLEOFCLASS", "CUSIP", "VALUE",
                  "SSHPRNAMT", "SSHPRNAMTTYPE", "PUTCALL", "INVESTMENTDISCRETION"),
}


class ThirteenFError(ValueError):
    """A listing or a window's zip can't be read; the message says what."""


@dataclass(frozen=True, order=True)
class Window:
    """One filing window on the listing page, ordered by its last day."""

    last_day: date
    first_day: date
    name: str                       # "01sep2026-30nov2026", or "2023q4" before 2024
    url: str = field(default="", compare=False)
    size_mib: float | None = field(default=None, compare=False)

    @property
    def period(self) -> date:
        """The window's main report period (``data/holders.py``, rule 7)."""
        return window_period(self.last_day)

    @property
    def label(self) -> str:
        return f"{self.first_day:%d %b %Y} to {self.last_day:%d %b %Y}"


def window_from_name(name: str, url: str = "", size_mib: float | None = None) -> Window:
    """A window from its file's stem: "01sep2026-30nov2026" or "2023q4"."""
    ranged = _RANGE.fullmatch(name)
    if ranged:
        d1, m1, y1, d2, m2, y2 = ranged.groups()
        try:
            first = date(int(y1), _MONTHS[m1.upper()], int(d1))
            last = date(int(y2), _MONTHS[m2.upper()], int(d2))
        except (KeyError, ValueError):
            raise ThirteenFError(f"{name!r} isn't a window's name") from None
        return Window(last, first, name.lower(), url, size_mib)
    quarter = _QUARTER.fullmatch(name)
    if quarter:
        year, q = int(quarter.group(1)), int(quarter.group(2))
        last = date(year, 3 * q, (31, 30, 30, 31)[q - 1])
        return Window(last, date(year, 3 * q - 2, 1), name.lower(), url, size_mib)
    raise ThirteenFError(f"{name!r} isn't a window's name")


def listing(html: str) -> list[Window]:
    """The windows a listing page links to, newest first. Each row of the
    page's table names one zip and its size; the links are read as given
    (two folders), made absolute. A link that appears twice is read once."""
    found: dict[str, Window] = {}
    for chunk in re.split(r"<tr[\s>]", html, flags=re.IGNORECASE)[1:]:
        link = _LINK.search(chunk)
        if link is None:
            continue
        size = _SIZE.search(re.sub(r"<[^>]+>", " ", chunk))
        url = link.group(1)
        url = SEC + url if url.startswith("/") else url
        try:
            window = window_from_name(link.group(2), url, float(size.group(1)) if size else None)
        except ThirteenFError:
            continue
        found.setdefault(window.name, window)
    return sorted(found.values(), reverse=True)


# ------------------------------------------------------------- the zip
def open_window(path: str | Path) -> zipfile.ZipFile:
    """A downloaded window's zip; raises ``ThirteenFError`` if it isn't one."""
    try:
        return zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise ThirteenFError(f"the window's file isn't a readable zip ({exc})") from None


def _iso(text: str) -> str:
    """"30-SEP-2026" as "2026-09-30". Raises ThirteenFError."""
    try:
        day, month, year = text.strip().split("-")
        return date(int(year), _MONTHS[month.upper()], int(day)).isoformat()
    except (ValueError, KeyError):
        raise ThirteenFError(f"{text!r} isn't a DD-MON-YYYY date") from None


def _rows(archive: zipfile.ZipFile, table: str) -> Iterator[dict[str, str]]:
    """A table's rows as dicts, streamed. Raises ``ThirteenFError`` for a
    missing table or a header without a column this module reads."""
    member = next((i.filename for i in archive.infolist()
                   if i.filename.upper().rsplit("/", 1)[-1] == f"{table}.TSV"), None)
    if member is None:
        raise ThirteenFError(f"the window has no {table} table")
    with archive.open(member) as raw:
        reader = csv.reader(io.TextIOWrapper(raw, encoding="utf-8", newline=""),
                            delimiter="\t", quoting=csv.QUOTE_NONE)
        header = [h.strip().upper() for h in next(reader, [])]
        missing = [c for c in COLUMNS[table] if c not in header]
        if missing:
            raise ThirteenFError(f"{table} has no {', '.join(missing)} column"
                                 f"{'s' if len(missing) > 1 else ''}")
        for row in reader:
            yield dict(zip(header, row, strict=False))


def _int(text: str) -> int:
    try:
        return int(float(text)) if text.strip() else 0
    except ValueError:
        return 0


@dataclass(frozen=True)
class Filings:
    """A window's filings, and the rows that couldn't be read."""

    filings: tuple[Filing, ...]
    unreadable: int


def read_filings(archive: zipfile.ZipFile, window: str = "") -> Filings:
    """Every filing in the window, its cover and summary joined by
    accession (``data.holders.Filing``). A filing without a cover page has
    an empty report type, so no rule counts it."""
    covers = {r.get("ACCESSION_NUMBER", ""): r for r in _rows(archive, "COVERPAGE")}
    summaries = {r.get("ACCESSION_NUMBER", ""): r for r in _rows(archive, "SUMMARYPAGE")}
    filings: list[Filing] = []
    unreadable = 0
    for row in _rows(archive, "SUBMISSION"):
        accession = row.get("ACCESSION_NUMBER", "").strip()
        cover = covers.get(accession, {})
        summary = summaries.get(accession, {})
        try:
            filings.append(Filing(
                accession=accession, cik=int(row.get("CIK", "")),
                manager=" ".join(cover.get("FILINGMANAGER_NAME", "").split()),
                period=_iso(row.get("PERIODOFREPORT", "")), filed=_iso(row.get("FILING_DATE", "")),
                submission_type=row.get("SUBMISSIONTYPE", "").strip().upper(),
                report_type=cover.get("REPORTTYPE", "").strip().upper(),
                amendment_type=cover.get("AMENDMENTTYPE", "").strip().upper(),
                amendment_no=_int(cover.get("AMENDMENTNO", "")),
                entries=_int(summary.get("TABLEENTRYTOTAL", "")),
                confidential_omitted=summary.get("ISCONFIDENTIALOMITTED", "").strip().upper()
                == "Y",
                window=window))
        except (ValueError, ThirteenFError):
            unreadable += 1
    return Filings(tuple(filings), unreadable)


@dataclass(frozen=True)
class FilingHoldings:
    """One filing's holdings lines, summed by CUSIP (``data/holders.py``,
    rule 3), and each CUSIP's issuer and class as filed."""

    accession: str
    holdings: Mapping[str, Holding]
    names: Mapping[str, tuple[str, str]]


def holdings(archive: zipfile.ZipFile, wanted: Mapping[str, str],
             counts: Counter | None = None) -> Iterator[FilingHoldings]:
    """Stream ``INFOTABLE``, one filing at a time: for each accession in
    ``wanted`` (accession -> its filing date, for the value's unit), its
    lines summed by CUSIP. Lines of other filings are passed over.
    ``counts`` gathers ``lines`` (every line), ``read`` (the wanted ones),
    ``principal`` (``PRN`` lines left out) and ``unreadable``."""
    counts = counts if counts is not None else Counter()
    current: str | None = None
    sums: dict[str, HoldingSum] = {}
    names: dict[str, tuple[str, str]] = {}
    multiplier = 1.0
    for row in _rows(archive, "INFOTABLE"):
        counts["lines"] += 1
        accession = row.get("ACCESSION_NUMBER", "").strip()
        if accession != current:
            if current is not None and sums:
                yield _filing(current, sums, names)
            current, sums, names = accession, {}, {}
            filed = wanted.get(accession)
            multiplier = value_multiplier(filed) if filed else 1.0
        if accession not in wanted:
            continue
        try:
            amount = float(row.get("SSHPRNAMT", "") or 0)
            value = float(row.get("VALUE", "") or 0)
        except ValueError:
            counts["unreadable"] += 1
            continue
        cusip = row.get("CUSIP", "").strip().upper()
        held = sums.get(cusip)
        if held is None:
            held = sums[cusip] = HoldingSum(cusip)
            names[cusip] = (" ".join(row.get("NAMEOFISSUER", "").split()),
                            " ".join(row.get("TITLEOFCLASS", "").split()))
        if held.add(row.get("SSHPRNAMTTYPE", ""), row.get("PUTCALL", ""),
                    row.get("INVESTMENTDISCRETION", ""), amount, value, multiplier):
            counts["read"] += 1
        else:
            counts["principal"] += 1
    if current is not None and sums:
        yield _filing(current, sums, names)


def _filing(accession: str, sums: Mapping[str, HoldingSum],
            names: Mapping[str, tuple[str, str]]) -> FilingHoldings:
    """A filing's sums, without CUSIPs whose lines were all left out."""
    kept = {c: h for c, s in sums.items() if not (h := s.holding()).is_empty}
    return FilingHoldings(accession, kept, {c: names[c] for c in kept})
