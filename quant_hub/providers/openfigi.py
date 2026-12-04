"""OpenFIGI's mapping API: CUSIPs and ISINs to tickers, stdlib only (HMAP,
D143, D153).

An N-PORT report names each holding by CUSIP and ISIN, never by ticker
(``data/heatmap.py``, section 3). OpenFIGI maps one to the other.

- **The request:** ``POST https://api.openfigi.com/v3/mapping`` with a JSON
  array of jobs, ``{"idType": "ID_CUSIP", "idValue": "594918104",
  "exchCode": "US"}``. Each job's answer comes back in the same place, as
  ``{"data": [...]}`` or ``{"warning": "No identifier found."}``.
- **An ISIN is asked as one** (``"idType": "ID_ISIN"``): N-PORT names a
  security with no CUSIP by its ISIN alone (``data/heatmap.py``'s
  ``line_id``, D153). A valid ISIN (``valid_isin``) goes as an ISIN, and
  anything else as a CUSIP.
- **Each match** has ``figi``, ``ticker``, ``name``, ``exchCode``,
  ``marketSector`` and ``securityType``.
- **Bloomberg separates a share class with a slash** ("BRK/B"). The store
  and Massive use a dot ("BRK.B"), so a slash becomes a dot.
- **An identifier with no US listing,** or with matches giving more than
  one ticker, maps to None rather than a guess.
- **The terms** (updated 2018-11-27) dedicate FIGIs to the public domain;
  the descriptions, the ticker among them, come "as is".
- **Without a key:** 25 requests a minute, ten jobs each. The client
  spaces requests ``MIN_INTERVAL_S`` apart. On HTTP 429 it waits the
  ``retry-after`` seconds and tries once more.
- **No identity is sent:** the User-Agent is the app's name.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from quant_hub.data.holdings import valid_isin

URL = "https://api.openfigi.com/v3/mapping"
JOBS_PER_REQUEST = 10
MIN_INTERVAL_S = 2.4             # 25 requests a minute without a key
TIMEOUT_S = 30.0
USER_AGENT = "QuantHub"
MAX_RETRY_WAIT_S = 70.0


class OpenFigiError(Exception):
    """OpenFIGI couldn't be reached or answered unreadably; says what."""


@dataclass(frozen=True)
class FigiMatch:
    ident: str                  # the CUSIP or ISIN asked
    ticker: str
    name: str = ""
    figi: str = ""


def store_ticker(ticker: str) -> str:
    """Bloomberg's "BRK/B" as the store's "BRK.B"."""
    return ticker.strip().upper().replace("/", ".")


def parse_answer(ident: str, answer: dict) -> FigiMatch | None:
    """One job's answer: its single US ticker, or None (module docstring)."""
    rows = [r for r in (answer.get("data") or [])
            if r.get("ticker") and r.get("exchCode", "US") == "US"]
    tickers = {store_ticker(r["ticker"]) for r in rows}
    if len(tickers) != 1:
        return None
    first = rows[0]
    return FigiMatch(ident, tickers.pop(), str(first.get("name") or ""),
                     str(first.get("figi") or ""))


class OpenFigiClient:
    """Maps CUSIPs and ISINs (module docstring). ``opener``, ``sleep`` and ``clock``
    are injectable for tests."""

    def __init__(self, opener: Callable = urllib.request.urlopen,
                 sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic,
                 min_interval_s: float = MIN_INTERVAL_S) -> None:
        self._opener, self._sleep, self._clock = opener, sleep, clock
        self._interval = min_interval_s
        self._last: float | None = None

    def map_ids(self, idents: Sequence[str]) -> dict[str, FigiMatch | None]:
        """Up to ``JOBS_PER_REQUEST`` CUSIPs or ISINs in one request: each
        one's match, or None."""
        idents = list(dict.fromkeys(i.strip().upper() for i in idents if i.strip()))
        if not idents:
            return {}
        if len(idents) > JOBS_PER_REQUEST:
            raise ValueError(f"at most {JOBS_PER_REQUEST} identifiers a request")
        jobs = [{"idType": "ID_ISIN" if valid_isin(i) else "ID_CUSIP", "idValue": i,
                 "exchCode": "US"} for i in idents]
        answers = self._post(jobs)
        if not isinstance(answers, list) or len(answers) != len(idents):
            raise OpenFigiError("OpenFIGI's reply doesn't match the request")
        return {i: parse_answer(i, a if isinstance(a, dict) else {})
                for i, a in zip(idents, answers, strict=True)}

    def _post(self, jobs: list[dict], retried: bool = False):
        if self._last is not None:
            wait = self._interval - (self._clock() - self._last)
            if wait > 0:
                self._sleep(wait)
        self._last = self._clock()
        request = urllib.request.Request(
            URL, data=json.dumps(jobs).encode(), method="POST",
            headers={"Content-Type": "application/json", "User-Agent": USER_AGENT})
        try:
            with self._opener(request, timeout=TIMEOUT_S) as response:
                payload = response.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 429 and not retried:
                try:
                    wait = float(exc.headers.get("retry-after", MIN_INTERVAL_S * 25))
                except (TypeError, ValueError, AttributeError):
                    wait = MIN_INTERVAL_S * 25
                self._sleep(min(max(wait, 0.0), MAX_RETRY_WAIT_S))
                return self._post(jobs, retried=True)
            raise OpenFigiError(f"OpenFIGI returned HTTP {exc.code}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise OpenFigiError(f"couldn't reach OpenFIGI: {getattr(exc, 'reason', exc)}"
                                ) from None
        try:
            return json.loads(payload.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise OpenFigiError("OpenFIGI's reply isn't JSON") from None
