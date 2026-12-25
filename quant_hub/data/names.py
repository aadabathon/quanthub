r"""Every name the store knows, in one searchable list (Godel's SECF, D176).

**Status: approved 2026-12-23 (D176) and built (D178).** The design, with
what was measured, is ``docs/godel-secf-design.md``. Ctrl+K searches this
list as you type. This module is pure: it joins the stored lists, sorts
each ticker into a kind, and ranks what matches. ``services/names.py``
reads the store, and only the GUI knows which pages a kind gets
(``gui/name_pages.py``).

1. One list from five sources
-----------------------------
A row is one ticker. Where two sources have it, the first below names it:

1. **Massive's list** (S3): the better-written name, and the type.
2. **The SEC's company map:** ticker, CIK and name.
3. **The SEC's fund map:** ticker and CIK, no name.
4. **The stored daily bars,** for symbols in none of those.
5. **Stored SEC filings or facts,** for companies in none of them, by CIK.

The outside series (French, FRED, Shiller, …) are a list of their own.

2. Two spellings, one row (``sec_spelling``)
--------------------------------------------
Massive writes a share class, preferred, warrant, unit or right its own
way. Five rules turn its ticker into the SEC's, the first that applies:

==========  ============  ==============================
Massive     The SEC       What it is
==========  ============  ==============================
``X.WS``    ``X-WT``      a warrant
``X.WS.A``  ``X-WTA``     a warrant series
``X.U``     ``X-UN``      a unit
``Xr``      ``X-RI``      a right
``XpD``     ``X-PD``      a preferred, and ``Xp`` ``X-P``
==========  ============  ==============================

Any other dot is a share class: ``BRK.B`` is ``BRK-B``. On 2026-12-23
every one of the 530 tickers these change was in the SEC's map. The two
spellings join on the SEC's.

A search ignores punctuation (``squash``), so "BRK.B", "BRK-B", "BRK/B"
and "brkb" find the same row. A few pairs become the same text that way
(BC-PC and BCPC): both show, the one spelled as typed first.

3. The kinds
------------
- ``COMPANY``: Massive's common stock or ADR. Without a Massive list, any
  other ticker in the SEC's company map.
- ``FILER``: in the SEC's map and not in Massive's list (mostly over the
  counter), or known only by its stored filings.
- ``SENIOR``: a preferred, warrant, unit, right or structured product, by
  Massive's type (any type not named here counts as one), or by the SEC's
  suffix (-P, -PA, -WT, -UN, -RI).
- ``FUND``: Massive's ETF, ETN, ETV, ETS or FUND (closed-end).
- ``FUND_CLASS``: in the SEC's fund map only: a mutual fund's share class.
  Four tickers are in both of the SEC's maps. Massive's type decides, and
  without one the ticker is the company's.
- ``BARS``: only daily bars are stored for it.

4. Names the lists dropped
--------------------------
The lists hold what's listed today, so a delisted name drops out of them.
It stays findable while something is stored for it (``listed`` is False):
by symbol with daily bars, by name with SEC filings or facts. With no
list stored at all there's nothing to be missing from, so ``listed`` stays
True. Bars ending more than ``OLD_BARS`` (ten days) before the newest
stored series carry their end date: the ticker may be another company's
by now.

5. The order (``NameIndex.search``)
-----------------------------------
``exact``: the ticker typed, in either spelling. ``starting``: tickers
starting with the text, six at most when names match too. ``named``:
names where every typed word starts a word. ``series``: outside series,
the same way, by id or title. Within a group:

1. common shares, ADRs, funds and companies; then ``SENIOR``; then
   ``FUND_CLASS``;
2. in ``named``, a name that starts with the text first;
3. dollars traded in the newest stored session, most first;
4. the shorter ticker, then the alphabet.

**The text:**

- Case, accents and the marks & ' . don't count: "s&p 500" is "sp 500".
- The words also match run together: "jp morgan" finds JPMorgan.
- Text with a space, an "&" or an apostrophe isn't tried as a ticker.
- One letter or digit searches tickers only: as a word's beginning, "s"
  matches 6,800 names.

6. Speed
--------
Tickers are sorted, so a beginning is found by bisection. Each name is
prepared once as " word word", so "starts a word" is a plain search for
" " + the typed word. Only the rows asked for are sorted. Over 40,026
names that's 2.2 ms a keystroke (the median), which is why the search
runs on the GUI thread. Building takes some 50 ms, on the worker.
"""

from __future__ import annotations

import heapq
import re
import unicodedata
from bisect import bisect_left
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from typing import NamedTuple

from quant_hub.data.market_summary import FUND_TYPES, STOCK_TYPES, TickerInfo

COMPANY, FILER, SENIOR = "company", "SEC filer", "senior"
FUND, FUND_CLASS, BARS = "fund", "fund class", "bars"
OLD_BARS = timedelta(days=10)
ROWS = 30                    # as many as the list shows
STARTING = 6                 # tickers starting with the text, when names match too

_RANK = {SENIOR: 1, FUND_CLASS: 2}          # every other kind first
_SPELLINGS = tuple((re.compile(a), b) for a, b in (
    (r"\.WS$", "-WT"), (r"\.WS\.([A-Z])$", r"-WT\1"), (r"\.U$", "-UN"),
    (r"r$", "-RI"), (r"p([A-Z]?)$", r"-P\1")))
_SENIOR = re.compile(r"-(P[A-Z]?|WT[A-Z]?|UN|RI)$")
_TICKER = re.compile(r"[A-Za-z0-9.\-]+")            # "N/A" and "(NWAGX)" aren't
_TYPED_TICKER = re.compile(r"[A-Za-z0-9.\-/]+")
_WORD = re.compile(r"[a-z0-9]+")
_IGNORED = re.compile("[&'.\u2019]")
_PUNCTUATION = re.compile(r"[^a-z0-9]")


class Name(NamedTuple):
    """One ticker's row (sections 1 to 4)."""

    ticker: str                    # as shown, and as pages get it; "" when only a CIK is known
    name: str
    kind: str
    cik: int | None = None
    dollars: float = 0.0           # traded in the newest stored session
    bars: str = ""                 # the symbol its daily bars are stored under
    bars_end: date | None = None   # their last day, when that's old (section 4)
    listed: bool = True            # in today's lists
    filer: bool = False            # in the SEC's company map
    mapped: bool = False           # in the CUSIP map, so Holders can look it up

    @property
    def label(self) -> str:
        """The ticker, or "CIK1234", which finds the row too."""
        return self.ticker or f"CIK{self.cik}"


class Series(NamedTuple):
    """An outside series: its id, title, and the key the pickers show."""

    id: str
    title: str
    key: str
    price: bool = False            # a price or a level, so Ratio and Overlay take it
    regular: bool = True           # daily or monthly, so the pickers list it


@dataclass(frozen=True)
class Found:
    """What a text matches, each group in its order (section 5)."""

    exact: tuple[Name, ...] = ()
    starting: tuple[Name, ...] = ()
    named: tuple[Name, ...] = ()
    series: tuple[Series, ...] = ()


def sec_spelling(ticker: str) -> str:
    """The SEC's spelling of Massive's ``ticker`` (section 2). One that's
    already the SEC's comes back as it is."""
    for pattern, to in _SPELLINGS:
        spelled = pattern.sub(to, ticker)
        if spelled != ticker:
            return spelled
    return ticker.replace(".", "-")


def squash(text: str) -> str:
    """``text`` as tickers are compared: lower case, letters and digits."""
    return _PUNCTUATION.sub("", text.lower())


def words(text: str) -> list[str]:
    """``text`` as names are compared: its words, lower case, without
    accents or the marks & ' . (section 5)."""
    if not text.isascii():
        text = unicodedata.normalize("NFKD", text.replace("\u2019", "'"))
        text = text.encode("ascii", "ignore").decode()
    return _WORD.findall(_IGNORED.sub("", text.lower()))


def as_ticker(text: str) -> str:
    """``text`` as tickers are looked up when it could be one, else ""."""
    text = text.strip()
    return _key(text) if _TYPED_TICKER.fullmatch(text) else ""


def _key(ticker: str) -> str:
    """One key for both spellings: AAC.WS and AAC-WT are "aacwt". In capitals
    first, since Massive's lower-case letters mean something."""
    return squash(sec_spelling(ticker.upper()))


def starts_a_word(typed: list[str], hay: str) -> bool:
    """Whether every typed word starts a word of ``hay`` (words, each after
    a space), or they do run together."""
    return bool(typed) and (" " + "".join(typed) in hay or all(" " + w in hay for w in typed))


class NameIndex:
    """The joined list, ready to search. ``any_list``: whether one of the
    three ticker lists is stored at all."""

    def __init__(self, names: Iterable[Name] = (), series: Iterable[Series] = (),
                 any_list: bool = False) -> None:
        rows = sorted((_key(n.label), n.label, i, n) for i, n in enumerate(names))
        self.names: list[Name] = [n for *_, n in rows]
        self.series: list[Series] = sorted(series, key=lambda s: s.key)
        self.any_list = any_list
        self._low = [low for low, *_ in rows]
        self._hay = [" " + " ".join(words(n.name)) for n in self.names]
        self._series_hay = [" " + " ".join(words(s.id.replace("_", " ").replace(".", " ")
                                                 + " " + s.key + " " + s.title))
                            for s in self.series]

    def __len__(self) -> int:
        return len(self.names)

    def exact(self, text: str) -> tuple[Name, ...]:
        """The names whose ticker is ``text`` in either spelling, the one
        spelled as typed first."""
        low = as_ticker(text)
        if not low:
            return ()
        typed = text.strip().upper()
        found = []
        for i in range(bisect_left(self._low, low), len(self._low)):
            if self._low[i] != low:
                break
            found.append(i)
        found.sort(key=lambda i: (typed not in (self.names[i].ticker.upper(),
                                                sec_spelling(self.names[i].ticker).upper()),
                                  *self._order(i)))
        return tuple(self.names[i] for i in found)

    def exact_series(self, text: str) -> tuple[Series, ...]:
        """The outside series whose id is ``text``."""
        return tuple(s for s in self.series if s.id == text.strip().lower())

    def has_bars(self, ticker: str) -> bool:
        return any(n.bars for n in self.exact(ticker))

    def search(self, text: str, rows: int = ROWS) -> Found:
        """What ``text`` matches, ``rows`` at most in a group (section 5)."""
        low, typed = as_ticker(text), words(text)
        exact = self.exact(text)
        starting: list[int] = []
        if low:
            for i in range(bisect_left(self._low, low) + len(exact), len(self._low)):
                if not self._low[i].startswith(low):
                    break
                starting.append(i)
        named: list[int] = []
        series: list[Series] = []
        if len("".join(typed)) >= 2:
            named = self._named(typed, rows + len(exact) + STARTING)
            series = [s for s, hay in zip(self.series, self._series_hay)
                      if starts_a_word(typed, hay)]
        shown = {id(n) for n in exact}
        named = [i for i in named if id(self.names[i]) not in shown]
        starting = heapq.nsmallest(STARTING if named else rows, starting, key=self._order)
        shown = set(starting)
        return Found(exact, tuple(self.names[i] for i in starting),
                     tuple(self.names[i] for i in named if i not in shown)[:rows],
                     tuple(series[:rows]))

    # ------------------------------------------------------------ internals
    def _order(self, i: int) -> tuple:
        n = self.names[i]
        return _RANK.get(n.kind, 0), -n.dollars, len(n.label), n.label

    def _named(self, typed: list[str], rows: int) -> list[int]:
        """The names every typed word starts a word of, in order. The
        longest word is looked for first: it rules out the most."""
        together = " " + "".join(typed)
        spaced = [" " + w for w in typed]
        longest = max(spaced, key=len)
        got = [i for i, hay in enumerate(self._hay) if longest in hay or together in hay]
        if len(spaced) > 1:
            got = [i for i in got if together in self._hay[i]
                   or all(w in self._hay[i] for w in spaced)]
        begins = ("".join(spaced), together)

        def order(i: int) -> tuple:
            kind, *rest = self._order(i)
            return kind, not self._hay[i].startswith(begins), *rest
        return heapq.nsmallest(rows, got, key=order)


def build(massive: Iterable[TickerInfo] = (),
          companies: Mapping[str, tuple[int, str]] | None = None,
          funds: Mapping[str, int] | None = None,
          bars: Mapping[str, date] | None = None,
          filers: Mapping[int, tuple[str, tuple[str, ...]]] | None = None,
          dollars: Mapping[str, float] | None = None,
          mapped: Collection[str] = (),
          series: Iterable[Series] = ()) -> NameIndex:
    """The index over the stored lists (sections 1 to 4).

    ``companies``: ticker -> (CIK, name). ``funds``: ticker -> CIK.
    ``bars``: symbol -> its last stored day. ``filers``: CIK -> (name, the
    tickers its stored profile names), for companies with filings or facts
    stored. ``dollars``: Massive's ticker -> dollars traded in the newest
    session. ``mapped``: the CUSIP map's tickers."""
    massive = [t for t in massive if _TICKER.fullmatch(t.ticker)]
    companies, funds, bars = companies or {}, funds or {}, bars or {}
    filers, dollars, mapped = filers or {}, dollars or {}, frozenset(mapped)
    any_list = bool(massive or companies or funds)
    newest = max(bars.values(), default=None)
    stored = {sec_spelling(symbol.replace(" ", ".")): symbol for symbol in bars}   # "BRK B", IBKR's
    rows: dict[str, Name] = {}

    def add(key: str, ticker: str, name: str, kind: str, cik: int | None,
            traded: str = "", listed: bool = True) -> None:
        symbol = stored.get(key, "")
        end = bars.get(symbol)
        old = end is not None and newest - end > OLD_BARS
        rows[key] = Name(ticker, name, kind, cik, dollars.get(traded, 0.0), symbol,
                         end if old else None, listed or not any_list, key in companies,
                         ticker in mapped or key in mapped)

    for info in massive:
        key = sec_spelling(info.ticker)
        kind = (COMPANY if info.type in STOCK_TYPES else FUND if info.type in FUND_TYPES
                else SENIOR)
        cik = info.cik if info.cik is not None else companies.get(key, (None, ""))[0]
        # A senior's own spelling ("ABRpD") doesn't survive the pages' upper case.
        add(key, key if kind == SENIOR else info.ticker, info.name, kind, cik, info.ticker)
    for ticker, (cik, name) in companies.items():
        if ticker not in rows and _TICKER.fullmatch(ticker):
            kind = (SENIOR if _SENIOR.search(ticker) else FILER if massive else COMPANY)
            add(ticker, ticker, name, kind, cik)
    for ticker, cik in funds.items():
        if ticker not in rows and _TICKER.fullmatch(ticker):
            add(ticker, ticker, "", FUND_CLASS, cik)
    for key, symbol in stored.items():
        if key not in rows:
            add(key, symbol, "", BARS, None, listed=False)
    _add_filers(rows, filers, any_list)
    return NameIndex(rows.values(), series, any_list)


def _add_filers(rows: dict[str, Name], filers: Mapping[int, tuple[str, tuple[str, ...]]],
                any_list: bool) -> None:
    """The companies with stored filings that no list has (section 4). A
    ticker its profile names joins its bars, unless another company has the
    ticker now."""
    known = {n.cik for n in rows.values()}
    for cik, (name, tickers) in filers.items():
        if cik in known:
            continue
        ticker = next((t for t in tickers
                       if sec_spelling(t) not in rows or rows[sec_spelling(t)].kind == BARS), "")
        key = sec_spelling(ticker) if ticker else f"CIK{cik}"
        held = rows.get(key)
        rows[key] = (held._replace(name=name, kind=FILER, cik=cik) if held is not None else
                     Name(ticker, name, FILER, cik, listed=not any_list))
