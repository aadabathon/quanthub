"""Massive (formerly Polygon.io): daily bars, and the rest Quant Hub reads from it (D97).

Terms (checked 2026-11-24, D97): the Individuals and Market Data Terms of
Service, both updated 2026-11-03.
- **Personal, non-commercial use**, with a license to "access, download,
  store and use" the data on the plan.
- **No redistribution,** and no use of the data to "train, fine-tune or
  distill" an AI or machine-learning model.
- **Stored copies are deleted within 30 days** if the license ends. Bars
  are kept by source, so this source's can be removed on their own.
- **A free API key** from massive.com, kept in ``settings.toml`` as
  ``[massive] key``. It's sent in the ``Authorization`` header, so it's
  never in a URL, a log line or an error message.
- **The free plan** gives end-of-day bars, two years of history, and about
  five requests a minute. The client waits ``MIN_INTERVAL_S`` between
  requests and never retries, so it can't run over the limit. A request
  wholly older than two years is refused (HTTP 403); one that straddles
  that day comes back cut to it. One with no published session in it, such
  as a weekend and a Monday before its close is out, is refused too (D199).
  ``services/massive_source.py`` asks for none of these.

Two endpoints, as documented:
- **Daily bars:** ``/v2/aggs/ticker/{T}/range/1/day/{from}/{to}``, with
  ``adjusted=true``: adjusted for splits only, not dividends, which is what
  Quant Hub's traded basis is (IBKR's TRADES are split-adjusted too, D38). Each result has ``o h l c v``
  and ``t``, the Unix millisecond start of the session's window in New York.
  Midnight there is 04:00 or 05:00 UTC on the same date, so ``t``'s UTC
  date is the session's date, with no time-zone database needed. Pages
  continue through ``next_url``.
- **Dividends:** ``/stocks/v1/dividends?ticker=T``. Each has an
  ``ex_dividend_date`` and a ``split_adjusted_cash_amount``: the cash per
  share on today's split scale, the same scale as the bars.
  ``dividend_records`` keeps every field for the Dividends page (S2, D140):
  its id, cash as declared, currency, declaration, record and pay dates,
  frequency and type. ``ticker.any_of=A,B`` asks for many tickers at once
  (``dividends_of``, World, D179; checked with one call on 2026-12-23).
- **Short interest:** ``/stocks/v1/short-interest?ticker=T``: FINRA's
  twice-monthly reports, each with ``settlement_date``,
  ``short_interest``, ``avg_daily_volume`` and ``days_to_cover`` (S2,
  D140).
- **The daily market summary** (S3, D142):
  ``/v2/aggs/grouped/locale/us/market/stocks/{date}`` with
  ``adjusted=false``: every exchange-listed stock's session as traded, in
  one call (``T o h l c v vw n``; ``vw`` and ``n`` may be absent).
- **Splits** (S3): ``/stocks/v1/splits``, by execution date.
- **The ticker list** (S3): ``/v3/reference/tickers?market=stocks``, a page
  of 1,000 per request, each with its name, type, primary exchange and
  CIK. ``tickers_page`` fetches one page, so a caller can space them.
- **The economy data** (F1, D145): ``/fed/v1/{endpoint}``, every row of
  one endpoint, oldest first (``limit=50000``: each came back whole in one
  reply on 2026-12-02). ``economy`` returns the rows as sent, and the
  SHA-256 of the replies' bytes. ``providers/massive_economy.py`` reads
  them.

- **News** (S5, D149): ``/v2/reference/news?ticker=T``, newest first, a
  page of up to 1,000 articles. ``news`` fetches one page, so a caller can
  space them; each article keeps its tickers in Massive's order and each
  ticker's label and reasoning, not its images (``data/news.py``).

- **Massive's extras** (X, D171), each checked against MSFT's replies on
  2026-12-16 (``docs/godel-x-design.md``, section 3):
  - **short volume,** ``/stocks/v1/short-volume?ticker=T``: FINRA's daily
    off-exchange file, a ticker's two years in one reply
    (``data/short_volume.py``). The volumes can be fractional;
  - **the free float,** ``/stocks/vX/float?ticker=T``: the latest only, a
    share count, a percent and an effective date (``data/free_float.py``).
    ``vX`` is Massive's prefix for endpoints not yet versioned;
  - **related tickers,** ``/v1/related-companies/T``: an unranked list,
    kept in Massive's order;
  - **IPOs,** ``/vX/reference/ipos``: up to 1,000 a page. The docs give
    ``ipo_status`` one status per request, so the upcoming offers take a
    request per status (``data/ipos.py``).

This module only fetches and parses, into plain rows. Turning them into
bars on Quant Hub's two price bases is ``services/massive_source.py``.
"""

from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime

from quant_hub.data.dividends import DividendRecord
from quant_hub.data.free_float import FreeFloat
from quant_hub.data.ipos import Ipo
from quant_hub.data.market_summary import DayRow, Split, TickerInfo
from quant_hub.data.news import Article, Insight, parse_time, stamp
from quant_hub.data.short_interest import ShortInterest
from quant_hub.data.short_volume import ShortVolume

HOST = "https://api.massive.com"
SOURCE = "massive"
USER_AGENT = "QuantHub/1.1 (personal research)"
TIMEOUT_S = 60.0
MIN_INTERVAL_S = 12.5            # five requests a minute, with room
MAX_PAGES = 20
NEWS_PAGE = 1000                 # the most a news page holds
IPO_PAGE = 1000                  # the most an IPO page holds


class MassiveError(Exception):
    """A request was refused or its reply wasn't what the docs describe;
    the message says what to do and never carries the key. ``status`` is
    the HTTP status of a refusal, else None."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class MassiveUnreachable(MassiveError):
    """No answer at all (no network, a timeout). Says nothing about the
    data, so the adapter treats it as offline."""


@dataclass(frozen=True)
class Bar:
    day: date
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass(frozen=True)
class Dividend:
    ex_date: date
    cash: float                  # per share, split-adjusted like the bars


def valid_key(key: str) -> bool:
    return bool(key) and key.strip() == key and " " not in key and len(key) >= 16


class MassiveClient:
    """Fetches bars and dividends (module docstring). ``opener``, ``sleep``
    and ``clock`` are injectable for tests."""

    def __init__(self, key: str, opener: Callable = urllib.request.urlopen,
                 sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic,
                 min_interval_s: float = MIN_INTERVAL_S) -> None:
        if not valid_key(key):
            raise MassiveError('set [massive] key = "…" in settings.toml (a free key from '
                               "massive.com), then restart")
        self._key, self._opener, self._sleep, self._clock = key, opener, sleep, clock
        self._interval = min_interval_s
        self._last: float | None = None

    def bars(self, ticker: str, start: date, end: date) -> list[Bar]:
        """Split-adjusted daily bars from ``start`` to ``end``, inclusive."""
        path = (f"/v2/aggs/ticker/{urllib.parse.quote(ticker)}/range/1/day/"
                f"{start.isoformat()}/{end.isoformat()}")
        query = {"adjusted": "true", "sort": "asc", "limit": "50000"}
        return [_bar(r, ticker) for r in self._pages(path, query, ticker)]

    def dividends(self, ticker: str, since: date, until: date) -> list[Dividend]:
        """Dividends gone ex from ``since`` to ``until``, inclusive. A declared
        dividend not yet ex has no split-adjusted amount, and adjusts nothing."""
        query = {"ticker": ticker, "ex_dividend_date.gte": since.isoformat(),
                 "ex_dividend_date.lte": until.isoformat(),
                 "sort": "ex_dividend_date.asc", "limit": "5000"}
        return [_dividend(r, ticker) for r in self._pages("/stocks/v1/dividends", query, ticker)]

    def dividend_records(self, ticker: str) -> list[DividendRecord]:
        """Every dividend the plan serves for ``ticker``, every field kept
        (module docstring), oldest ex-date first. A row without an ex-date
        or a split-adjusted amount (declared, not yet ex) is left out."""
        query = {"ticker": ticker, "sort": "ex_dividend_date.asc", "limit": "5000"}
        rows = self._pages("/stocks/v1/dividends", query, ticker)
        return [r for r in (_dividend_record(row) for row in rows) if r is not None]

    def dividends_of(self, tickers: Sequence[str], since: date,
                     through: date) -> dict[str, list[DividendRecord]]:
        """Every dividend of ``tickers`` gone ex from ``since``, by ticker,
        oldest first: one request for all of them (World, D179). A ticker
        that paid none has an empty list.

        A row without a split-adjusted amount is left out when it's ex
        after ``through`` (declared, not yet ex), as ``dividend_records``
        does. One already ex counts as declared: no split has followed it
        that Massive could have adjusted for."""
        wanted = [t.upper() for t in tickers]
        if not wanted:
            raise ValueError("at least one ticker")
        query = {"ticker.any_of": ",".join(wanted), "ex_dividend_date.gte": since.isoformat(),
                 "sort": "ex_dividend_date.asc", "limit": "5000"}
        found: dict[str, list[DividendRecord]] = {t: [] for t in wanted}
        for row in self._pages("/stocks/v1/dividends", query, f"{len(wanted)} tickers' dividends"):
            ticker, ex = str(row.get("ticker") or "").upper(), _day(row.get("ex_dividend_date"))
            if row.get("split_adjusted_cash_amount") is None and ex is not None and ex <= through:
                row = {**row, "split_adjusted_cash_amount": row.get("cash_amount")}
            record = _dividend_record(row)
            if record is not None and ticker in found:
                found[ticker].append(record)
        return found

    def short_interest(self, ticker: str) -> list[ShortInterest]:
        """Every short-interest report the plan serves for ``ticker``,
        oldest first (module docstring)."""
        query = {"ticker": ticker, "limit": "5000"}
        rows = self._pages("/stocks/v1/short-interest", query, ticker)
        reports = [r for r in (_short_interest(row) for row in rows) if r is not None]
        return sorted(reports, key=lambda r: r.settled)

    def market_summary(self, day: date) -> list[DayRow]:
        """Every exchange-listed stock's session on ``day``, as traded (S3).
        An empty list is a session not published yet, or no session."""
        what = f"the market summary for {day.isoformat()}"
        body = self._get(f"{HOST}/v2/aggs/grouped/locale/us/market/stocks/{day.isoformat()}?"
                         + urllib.parse.urlencode({"adjusted": "false"}), what)
        return [r for r in (_day_row(row) for row in body.get("results") or []) if r is not None]

    def splits(self, since: date) -> list[Split]:
        """Every split executed on or after ``since``, oldest first (S3)."""
        query = {"execution_date.gte": since.isoformat(), "sort": "execution_date.asc",
                 "limit": "5000"}
        rows = self._pages("/stocks/v1/splits", query, "splits")
        return [s for s in (_split(row) for row in rows) if s is not None]

    def tickers_page(self, url: str | None = None) -> tuple[list[TickerInfo], str | None]:
        """One page of the active stock tickers (S3), and the next page's
        address, or None after the last."""
        if url is None:
            url = f"{HOST}/v3/reference/tickers?" + urllib.parse.urlencode(
                {"market": "stocks", "active": "true", "limit": "1000", "sort": "ticker"})
        elif not url.startswith(HOST):
            raise MassiveError(f"the ticker list: a next page outside {HOST}")
        body = self._get(url, "the ticker list")
        rows = [t for t in (_ticker_info(row) for row in body.get("results") or [])
                if t is not None]
        return rows, (body.get("next_url") or None)

    def economy(self, endpoint: str) -> tuple[list[dict], str]:
        """Every row of one economy endpoint (module docstring), and the
        SHA-256 of the replies' bytes."""
        if not endpoint.replace("-", "").isalpha():
            raise MassiveError(f"{endpoint!r} isn't an economy endpoint")
        query = urllib.parse.urlencode({"limit": "50000", "sort": "date.asc"})
        url = f"{HOST}/fed/v1/{endpoint}?{query}"
        rows: list[dict] = []
        digest = hashlib.sha256()
        for _ in range(MAX_PAGES):
            body, payload = self._read(url, endpoint)
            digest.update(payload)
            rows.extend(body.get("results") or [])
            url = body.get("next_url") or ""
            if not url:
                return rows, digest.hexdigest()
            if not url.startswith(HOST):
                raise MassiveError(f"{endpoint}: a next page outside {HOST}")
        raise MassiveError(f"{endpoint}: more than {MAX_PAGES} pages")

    def news(self, ticker: str, since: datetime | None = None, until: datetime | None = None,
             url: str | None = None) -> tuple[list[Article], str | None]:
        """One page of ``ticker``'s articles (S5), newest first, published
        from ``since`` (included) to ``until`` (excluded); or the page at
        ``url``, a reply's ``next_url``. Returns the articles and the next
        page's address, or None after the last. A row without an id, a
        time, a title or an address is left out."""
        if url is None:
            query = {"ticker": ticker, "order": "desc", "sort": "published_utc",
                     "limit": str(NEWS_PAGE)}
            if since is not None:
                query["published_utc.gte"] = stamp(since)
            if until is not None:
                query["published_utc.lt"] = stamp(until)
            url = f"{HOST}/v2/reference/news?{urllib.parse.urlencode(query)}"
        elif not url.startswith(HOST):
            raise MassiveError(f"{ticker}'s news: a next page outside {HOST}")
        body = self._get(url, f"{ticker}'s news")
        articles = [a for a in (_article(row) for row in body.get("results") or [])
                    if a is not None]
        return articles, (body.get("next_url") or None)

    def short_volume(self, ticker: str) -> list[ShortVolume]:
        """Every day of FINRA's short-volume file the plan serves for
        ``ticker``, oldest first (X). A row without a date, short volume
        and total volume is left out."""
        query = {"ticker": ticker, "limit": "50000", "sort": "date.asc"}
        rows = self._pages("/stocks/v1/short-volume", query, ticker)
        days = [v for v in (_short_volume(row) for row in rows) if v is not None]
        return sorted({v.day: v for v in days}.values(), key=lambda v: v.day)

    def free_float(self, ticker: str) -> FreeFloat | None:
        """``ticker``'s latest free float, or None when Massive has none (X)."""
        url = f"{HOST}/stocks/vX/float?" + urllib.parse.urlencode({"ticker": ticker})
        body = self._get(url, f"{ticker}'s free float")
        for row in body.get("results") or []:
            if isinstance(row, dict) and str(row.get("ticker") or ticker).upper() == ticker.upper():
                found = _free_float(row)
                if found is not None:
                    return found
        return None

    def related(self, ticker: str) -> list[str]:
        """Massive's related tickers for ``ticker``, in its order, the ticker
        itself and repeats left out (X)."""
        body = self._get(f"{HOST}/v1/related-companies/{urllib.parse.quote(ticker)}",
                         f"{ticker}'s related tickers")
        found = (str(r.get("ticker")).strip().upper() for r in body.get("results") or ()
                 if isinstance(r, dict) and r.get("ticker"))
        return [t for t in dict.fromkeys(found) if t and t != ticker.upper()]

    def ipos(self, listed_since: date | None = None, status: str | None = None) -> list[Ipo]:
        """The offers listed on or after ``listed_since``, or those with
        ``status`` (one per request, as documented), newest listing first (X).
        A row without a ticker or a status is left out."""
        query = {"limit": str(IPO_PAGE), "sort": "listing_date", "order": "desc"}
        if listed_since is not None:
            query["listing_date.gte"] = listed_since.isoformat()
        if status is not None:
            query["ipo_status"] = status
        rows = self._pages("/vX/reference/ipos", query, "IPOs")
        return [i for i in (_ipo(row) for row in rows) if i is not None]

    def _pages(self, path: str, query: dict[str, str], ticker: str) -> list[dict]:
        url = f"{HOST}{path}?{urllib.parse.urlencode(query)}"
        rows: list[dict] = []
        for _ in range(MAX_PAGES):
            body = self._get(url, ticker)
            rows.extend(body.get("results") or [])
            url = body.get("next_url") or ""
            if not url:
                return rows
            if not url.startswith(HOST):
                raise MassiveError(f"{ticker}: a next page outside {HOST}")
        raise MassiveError(f"{ticker}: more than {MAX_PAGES} pages")

    def _get(self, url: str, ticker: str) -> dict:
        return self._read(url, ticker)[0]

    def _read(self, url: str, ticker: str) -> tuple[dict, bytes]:
        """One request, spaced from the last: the reply as JSON, and its bytes."""
        if self._last is not None:
            wait = self._interval - (self._clock() - self._last)
            if wait > 0:
                self._sleep(wait)
        self._last = self._clock()
        request = urllib.request.Request(url, headers={
            "Authorization": f"Bearer {self._key}", "User-Agent": USER_AGENT})
        try:
            with self._opener(request, timeout=TIMEOUT_S) as response:
                payload = response.read()
        except urllib.error.HTTPError as exc:
            hint = {401: "check [massive] key", 403: "not on your plan",
                    429: "over the rate limit; try again in a minute"}.get(exc.code, "")
            raise MassiveError(f"Massive returned HTTP {exc.code} for {ticker}"
                               + (f": {hint}" if hint else ""), exc.code) from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise MassiveUnreachable(f"couldn't reach Massive: "
                                     f"{getattr(exc, 'reason', exc)}") from None
        try:
            body = json.loads(payload.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise MassiveError(f"{ticker}: Massive's reply isn't JSON") from None
        if not isinstance(body, dict) or body.get("status") not in ("OK", "DELAYED"):
            status = body.get("status") if isinstance(body, dict) else None
            raise MassiveError(f"{ticker}: Massive's reply has status {status!r}")
        return body, payload


def _bar(row: dict, ticker: str) -> Bar:
    try:
        day = datetime.fromtimestamp(int(row["t"]) / 1000, tz=UTC).date()
        return Bar(day, float(row["o"]), float(row["h"]), float(row["l"]), float(row["c"]),
                   float(row.get("v", 0.0)))
    except (KeyError, TypeError, ValueError):
        raise MassiveError(f"{ticker}: a bar without t, o, h, l and c") from None


def _day(value) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


def _number(value) -> float | None:
    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None


def _dividend_record(row: dict) -> DividendRecord | None:
    ex, adjusted = _day(row.get("ex_dividend_date")), _number(row.get("split_adjusted_cash_amount"))
    if ex is None or adjusted is None:
        return None
    cash = _number(row.get("cash_amount"))
    frequency = row.get("frequency")
    return DividendRecord(
        id=str(row.get("id") or f"{ex}:{adjusted}"), ex_date=ex,
        cash=adjusted if cash is None else cash, split_adjusted=adjusted,
        currency=str(row.get("currency") or "USD"), declared=_day(row.get("declaration_date")),
        record=_day(row.get("record_date")), paid=_day(row.get("pay_date")),
        frequency=int(frequency) if isinstance(frequency, int | float) else None,
        kind=str(row.get("distribution_type") or "unknown"))


def _short_interest(row: dict) -> ShortInterest | None:
    settled = _day(row.get("settlement_date"))
    if settled is None:
        return None
    return ShortInterest(settled, _number(row.get("short_interest")),
                         _number(row.get("avg_daily_volume")), _number(row.get("days_to_cover")))


def _short_volume(row: dict) -> ShortVolume | None:
    if not isinstance(row, dict):
        return None
    day = _day(row.get("date"))
    short, total = _number(row.get("short_volume")), _number(row.get("total_volume"))
    if day is None or short is None or total is None:
        return None
    return ShortVolume(day, short, _number(row.get("exempt_volume")), total,
                       _number(row.get("short_volume_ratio")))


def _free_float(row: dict) -> FreeFloat | None:
    effective, shares = _day(row.get("effective_date")), _number(row.get("free_float"))
    if effective is None or shares is None:
        return None
    return FreeFloat(effective, shares, _number(row.get("free_float_percent")))


def _ipo(row: dict) -> Ipo | None:
    if not isinstance(row, dict) or not row.get("ticker") or not row.get("ipo_status"):
        return None

    def text(name: str) -> str:
        return str(row.get(name) or "").strip()

    return Ipo(
        ticker=text("ticker").upper(), issuer=text("issuer_name"), status=text("ipo_status"),
        listing_date=_day(row.get("listing_date")), announced=_day(row.get("announced_date")),
        last_updated=_day(row.get("last_updated")), isin=text("isin"), cusip=text("us_code"),
        low=_number(row.get("lowest_offer_price")), high=_number(row.get("highest_offer_price")),
        final=_number(row.get("final_issue_price")),
        min_shares=_number(row.get("min_shares_offered")),
        max_shares=_number(row.get("max_shares_offered")),
        offer_size=_number(row.get("total_offer_size")),
        shares_outstanding=_number(row.get("shares_outstanding")),
        lot_size=_number(row.get("lot_size")), currency=text("currency_code"),
        exchange=text("primary_exchange"), kind=text("security_type"),
        description=text("security_description"))


def _day_row(row: dict) -> DayRow | None:
    try:
        trades = row.get("n")
        return DayRow(str(row["T"]), float(row["o"]), float(row["h"]), float(row["l"]),
                      float(row["c"]), float(row.get("v") or 0.0), _number(row.get("vw")),
                      int(trades) if isinstance(trades, int | float) else None)
    except (KeyError, TypeError, ValueError):
        return None


def _split(row: dict) -> Split | None:
    executed = _day(row.get("execution_date"))
    split_from, split_to = _number(row.get("split_from")), _number(row.get("split_to"))
    if not row.get("ticker") or executed is None or not split_from or not split_to:
        return None
    return Split(str(row["ticker"]), executed, split_from, split_to,
                 str(row.get("adjustment_type") or "forward_split"))


def _ticker_info(row: dict) -> TickerInfo | None:
    if not row.get("ticker"):
        return None
    cik = row.get("cik")
    try:
        number = int(cik) if cik else None
    except (TypeError, ValueError):
        number = None
    return TickerInfo(str(row["ticker"]), str(row.get("name") or ""), str(row.get("type") or ""),
                      str(row.get("primary_exchange") or ""), number)


def _dividend(row: dict, ticker: str) -> Dividend:
    try:
        return Dividend(date.fromisoformat(str(row["ex_dividend_date"])),
                        float(row["split_adjusted_cash_amount"]))
    except (KeyError, TypeError, ValueError):
        raise MassiveError(f"{ticker}: a dividend without ex_dividend_date and "
                           "split_adjusted_cash_amount") from None


def _article(row: dict) -> Article | None:
    """An article as Massive sends it, less its images (S5); None without an
    id, a time, a title or an address."""
    if not isinstance(row, dict):
        return None
    ident, title, url = row.get("id"), row.get("title"), row.get("article_url")
    try:
        published = parse_time(str(row.get("published_utc") or ""))
    except ValueError:
        return None
    if not ident or not title or not url:
        return None
    publisher = row.get("publisher") if isinstance(row.get("publisher"), dict) else {}
    insights = tuple(
        Insight(str(i.get("ticker")).upper(), str(i.get("sentiment") or ""),
                str(i.get("sentiment_reasoning") or ""))
        for i in row.get("insights") or () if isinstance(i, dict) and i.get("ticker"))
    return Article(str(ident), published, str(publisher.get("name") or ""), str(title),
                   str(url), str(row.get("author") or ""), str(row.get("description") or ""),
                   tuple(str(k) for k in row.get("keywords") or () if k),
                   tuple(dict.fromkeys(str(t).upper() for t in row.get("tickers") or () if t)),
                   insights)
