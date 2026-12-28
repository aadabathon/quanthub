"""The CFTC's Commitments of Traders, through its public data API (D198).

Terms (checked 2026-12-24, ``docs/positioning-design.md``): public domain,
with credit asked (``CREDIT``). No key, no account. Requests carry the codes
of the markets, a date and a plain User-Agent, nothing about you.

**Two data sets,** each with options counted at their futures equivalent:
Traders in Financial Futures (``yw9f-hn96``) and the Disaggregated report
(``kh3c-gbw2``). Both name their columns their own way, and unevenly
(``swap__positions_short_all``), so ``_FIELDS`` spells out each one.

**The API** is Socrata's: a query in the address, JSON back.

* A row is a market and a report day, matched by the CFTC's code. Its name
  isn't used: one market has had five.
* Every value is text, and a blank one is left out of the row.
* ``:created_at`` and ``:updated_at`` are when the CFTC posted the row and last
  changed it, in UTC. Asking for rows changed since the newest one held gives
  the new report and any revision, and nothing else.
* A reply stops at ``PAGE`` rows, so a full page asks for the next. All of
  history is about 24,000 a data set: one request each.

``CFTCClient`` fetches and does nothing else. ``parse_rows`` is pure. A row
that can't be read, or doesn't balance (``data/positioning.py``, section 1), is
refused by name and the rest are kept. When every row is refused the columns
have probably changed, and that's an error.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable
from datetime import date
from http.client import HTTPException

from quant_hub.data.positioning import (
    BY_CODE,
    COMMODITY,
    FINANCIAL,
    PositioningError,
    Report,
    codes,
)

BASE_URL = "https://publicreporting.cftc.gov/resource/"
DATASETS = {FINANCIAL: "yw9f-hn96", COMMODITY: "kh3c-gbw2"}
CREDIT = "Source: U.S. Commodity Futures Trading Commission, Commitments of Traders."
USER_AGENT = "QuantHub/1.0 (personal research)"
TIMEOUT_S = 60.0
PAGE = 50_000

_CODE, _DAY, _INTEREST = ("cftc_contract_market_code", "report_date_as_yyyy_mm_dd",
                          "open_interest_all")
_TOP = ("conc_net_le_4_tdr_long_all", "conc_net_le_4_tdr_short_all")     # percent
_POSTED, _CHANGED = ":created_at", ":updated_at"
# Each report's columns by side, in the order of ``data.positioning.GROUPS``.
# None: the group has no spreads.
_FIELDS: dict[str, tuple[tuple[str | None, ...], ...]] = {
    FINANCIAL: (
        ("dealer_positions_long_all", "asset_mgr_positions_long", "lev_money_positions_long",
         "other_rept_positions_long", "nonrept_positions_long_all"),
        ("dealer_positions_short_all", "asset_mgr_positions_short", "lev_money_positions_short",
         "other_rept_positions_short", "nonrept_positions_short_all"),
        ("dealer_positions_spread_all", "asset_mgr_positions_spread",
         "lev_money_positions_spread", "other_rept_positions_spread", None)),
    COMMODITY: (
        ("prod_merc_positions_long", "swap_positions_long_all", "m_money_positions_long_all",
         "other_rept_positions_long", "nonrept_positions_long_all"),
        ("prod_merc_positions_short", "swap__positions_short_all", "m_money_positions_short_all",
         "other_rept_positions_short", "nonrept_positions_short_all"),
        (None, "swap__positions_spread_all", "m_money_positions_spread",
         "other_rept_positions_spread", None)),
}
_MOMENT = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z")


class CFTCError(Exception):
    """The CFTC couldn't be read; the message says why."""


def reports_url(report: str, since: str | None = None, offset: int = 0) -> str:
    """The address of one page of ``report``'s rows for its markets: all of
    them, or those changed at or after ``since`` (a stored ``changed``)."""
    listed = ",".join(f"'{code}'" for code in codes(report))
    where = f"{_CODE} in ({listed})"
    if since is not None:
        if not _MOMENT.fullmatch(since):
            raise CFTCError(f"{since!r} isn't a time the CFTC wrote")
        where += f" and {_CHANGED} >= '{since}'"
    fields = [name for side in _FIELDS[report] for name in side if name is not None]
    query = {"$select": ",".join((_CODE, _DAY, _INTEREST, *fields, *_TOP, _POSTED, _CHANGED)),
             "$where": where, "$order": f"{_DAY},{_CODE}", "$limit": PAGE, "$offset": offset}
    return f"{BASE_URL}{DATASETS[report]}.json?{urllib.parse.urlencode(query)}"


class CFTCClient:
    """Fetches rows (module docstring). ``opener`` is injectable for tests."""

    def __init__(self, timeout_s: float = TIMEOUT_S,
                 opener: Callable = urllib.request.urlopen) -> None:
        self._timeout = timeout_s
        self._opener = opener

    def rows(self, report: str, since: str | None = None) -> list[dict]:
        """``report``'s rows, page after page until one comes back short."""
        rows: list[dict] = []
        while True:
            page = self._page(reports_url(report, since, len(rows)))
            rows += page
            if len(page) < PAGE:
                return rows

    def _page(self, url: str) -> list[dict]:
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with self._opener(request, timeout=self._timeout) as response:
                payload = response.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                raise CFTCError("the CFTC says too many requests (HTTP 429): wait a while, then "
                                "fetch again") from None
            raise CFTCError(f"the CFTC returned HTTP {exc.code}{_reason(exc)}") from None
        except (urllib.error.URLError, HTTPException, OSError) as exc:
            reason = getattr(exc, "reason", None) or str(exc) or type(exc).__name__
            raise CFTCError(f"couldn't reach the CFTC: {reason}") from None
        try:
            page = json.loads(payload.decode("utf-8"))
        except ValueError:
            page = None
        if not isinstance(page, list) or not all(isinstance(row, dict) for row in page):
            raise CFTCError("the CFTC's reply isn't its report data")
        return page


def _reason(exc: urllib.error.HTTPError) -> str:
    """The API's own words for a refusal, cut short."""
    try:
        said = str(json.loads(exc.read().decode("utf-8"))["message"]).strip()
    except (ValueError, KeyError, TypeError, OSError, HTTPException):
        return ""
    return f": {said[:160]}" if said else ""


def parse_rows(report: str, rows: Iterable[dict]) -> tuple[list[Report], list[str]]:
    """The rows as ``Report``s, and why each refused one was refused. Raises
    ``CFTCError`` when there were rows and none could be read."""
    reports: list[Report] = []
    refused: list[str] = []
    for row in rows:
        try:
            reports.append(_report(report, row))
        except PositioningError as exc:
            refused.append(str(exc))
    if refused and not reports:
        raise CFTCError(f"none of the {report} report's {len(refused):,} rows can be read; the "
                        f"CFTC may have changed its columns ({refused[0]})")
    return reports, refused


def _report(report: str, row: dict) -> Report:
    code, day = str(row.get(_CODE, "")).strip(), str(row.get(_DAY, ""))[:10]
    if code not in BY_CODE or BY_CODE[code].report != report:
        raise PositioningError(f"{code!r} isn't a market of the {report} report")
    what = f"{BY_CODE[code].name}, {day or 'no date'}"

    def whole(name: str | None) -> int:
        if name is None:
            return 0
        text = str(row.get(name, "")).strip()
        try:
            return int(text)
        except ValueError:
            raise PositioningError(f"{what}: {name} is {text!r}, not a whole number") from None

    def share(name: str) -> float | None:
        text = str(row.get(name, "")).strip()
        try:
            return float(text) / 100 if text else None
        except ValueError:
            raise PositioningError(f"{what}: {name} is {text!r}, not a number") from None

    for name in (_POSTED, _CHANGED):
        if not _MOMENT.fullmatch(str(row.get(name, ""))):
            raise PositioningError(f"{what}: {name} is {row.get(name)!r}, not a time")
    try:
        on = date.fromisoformat(day)
    except ValueError:
        raise PositioningError(f"{what}: that isn't a date") from None
    longs, shorts, spreads = (tuple(whole(name) for name in side) for side in _FIELDS[report])
    return Report(code, on, whole(_INTEREST), longs, shorts, spreads, share(_TOP[0]),
                  share(_TOP[1]), row[_POSTED], row[_CHANGED])
