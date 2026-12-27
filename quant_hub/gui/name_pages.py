"""Which pages Ctrl+K offers for a name, and how each opens on it (D176).

A page is offered only when it can show that kind of name:

- **A listed company:** Description, Financials, Earnings matrix,
  Earnings, Filings, Filing compare, Insiders, Holders, Events, News,
  Dividends, Short interest and Alerts.
- **A company the SEC has and Massive's list doesn't,** and a preferred,
  warrant, unit or right: the eight that read the SEC's data, for the
  company behind it.
- **An ETF or closed-end fund:** Description, Events, News, Dividends,
  Short interest and Alerts; Filings when the SEC's company map has it, and Holders
  when the CUSIP map does.
- **A mutual fund's share class:** no page shows one, so its row runs
  "Fetch fund holdings…" for it.
- **Any name with daily bars stored:** also Chart, Prices, Return
  histogram, Regression on SPY, Ratio over SPY, Overlay and the Dashboard.
  Without its bars, or SPY's, one last row says where to sync them, and
  opens that page.
- **An outside series:** Regression on SPY; Ratio over SPY and Overlay when
  it's a price or a level. One that's neither daily nor monthly opens the
  Data page, since the pickers don't list it.

Regression and Ratio need SPY's bars too, and SPY isn't set against itself.

**The page a name's own row opens** is the one in front when it's offered
for that name, else the first above (Description; Chart for a symbol with
only bars; Regression for a series).

Opening is the page's own opener, which reads the store and never fetches.
Alerts opens its form on the ticker (ALb, D190).
A company the lists dropped is opened by its CIK, since its ticker is no
longer in the SEC's map.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass

from quant_hub.data.names import (
    COMPANY,
    FILER,
    FUND,
    FUND_CLASS,
    SENIOR,
    Name,
    NameIndex,
    Series,
    words,
)
from quant_hub.gui.pages.base import Page

SPY = "SPY"
SEC_PAGES = ("Description", "Financials", "Earnings matrix", "Earnings", "Filings",
             "Filing compare", "Insiders", "Events")
COMPANY_PAGES = ("Description", "Financials", "Earnings matrix", "Earnings", "Filings",
                 "Filing compare", "Insiders", "Holders", "Events", "News", "Dividends", "Short interest",
                 "Alerts")
FUND_PAGES = ("Description", "Events", "News", "Dividends", "Short interest", "Alerts")
BAR_PAGES = ("Chart", "Prices", "Return histogram", "Regression", "Ratio", "Overlay",
             "Dashboard")
FETCH_HOLDINGS = "Fetch fund holdings…"
_AGAINST = {"Regression": f"Regression on {SPY}", "Ratio": f"Ratio over {SPY}"}


def pages_for(item: Name | Series, spy: bool) -> tuple[str, ...]:
    """The pages that can show ``item``, in the order they're listed
    (module docstring). ``spy``: whether SPY's daily bars are stored."""
    if isinstance(item, Series):
        if not item.regular:
            return ("Data",)
        return ((("Regression",) if spy else ())
                + ((("Ratio",) if spy else ()) + ("Overlay",) if item.price else ()))
    pages: tuple[str, ...] = ()
    if item.kind == COMPANY:
        pages = COMPANY_PAGES
    elif item.kind in (FILER, SENIOR):
        pages = SEC_PAGES
    elif item.kind == FUND:
        pages = (FUND_PAGES + (("Filings",) if item.filer else ())
                 + (("Holders",) if item.mapped else ()))
    if item.bars:
        against = spy and item.bars != SPY
        pages += tuple(p for p in BAR_PAGES if against or p not in _AGAINST)
    return pages


def _label(item: Name | Series) -> str:
    """What the box shows for ``item``, and finds it by."""
    return item.label if isinstance(item, Name) else item.id


@dataclass(frozen=True)
class Offer:
    """One page for one name: ``text`` is its row, ``title`` what the name's
    own row says it opens, ``fill`` what the box shows on its row."""

    page: str
    title: str
    text: str
    fill: str
    run: Callable[[], None]


class NamePages:
    """The offers for a name (module docstring). ``navigate`` opens a page
    and returns it; ``front`` is the page in front; ``fetch_holdings`` runs
    "Fetch fund holdings…" for a ticker. ``pages`` are the window's own, so
    one it doesn't have is never offered; ``codes`` are Ctrl+K's."""

    def __init__(self, navigate: Callable[[str], Page], front: Callable[[], str | None],
                 fetch_holdings: Callable[[str], None], pages: Iterable[str],
                 codes: Mapping[str, str]) -> None:
        self._navigate = navigate
        self._front = front
        self._fetch_holdings = fetch_holdings
        self._pages = frozenset(pages)
        self._codes: dict[str, list[str]] = {}
        for code, page in codes.items():
            self._codes.setdefault(page, []).append(code)
        self._spy = False
        self.charts: Iterable[str] = ()      # the "Chart …" commands, by name

    def set_index(self, index: NameIndex) -> None:
        self._spy = index.has_bars(SPY)

    def first(self, item: Name | Series) -> Offer | None:
        """What the name's own row opens; None when no page takes it."""
        pages = self._offered(item)
        if not pages:
            return None
        front = self._front()
        return self._offer(item, front if front in pages else pages[0])

    def offers(self, item: Name | Series, text: str = "") -> list[Offer]:
        """Every page for ``item``; only those ``text`` names when given, by
        code or by the start of a word of the page's name."""
        matched = [(self._match(page, text), i, page)
                   for i, page in enumerate(self._offered(item))]
        rows = [self._offer(item, page)
                for _rank, _i, page in sorted(m for m in matched if m[0] is not None)]
        left_out, symbol = self._left_out(item)
        if symbol and any(self._match(page, text) is not None for page in left_out):
            rows.append(Offer("Regression", "Regression",
                              f"No daily bars for {symbol}: sync them on Regression",
                              f"{_label(item)} {left_out[0]}",
                              lambda: self._navigate("Regression")))
        return rows

    # ------------------------------------------------------------ internals
    def _offered(self, item: Name | Series) -> tuple[str, ...]:
        fetch = ((FETCH_HOLDINGS,) if isinstance(item, Name) and item.kind == FUND_CLASS else ())
        return (*(p for p in pages_for(item, self._spy) if p in self._pages), *fetch)

    def _left_out(self, item: Name | Series) -> tuple[tuple[str, ...], str]:
        """The pages missing for want of daily bars, and whose they are:
        the name's own, or SPY's. ("", when none is, or none could be
        synced: a mutual fund, or a name no longer listed.)"""
        if "Regression" not in self._pages:
            return (), ""
        if isinstance(item, Name) and not item.bars:
            wanted = item.listed and item.kind != FUND_CLASS
            return (BAR_PAGES, item.ticker) if wanted else ((), "")
        if self._spy or (isinstance(item, Series) and not item.regular):
            return (), ""
        return tuple(_AGAINST), SPY

    def _match(self, page: str, text: str) -> int | None:
        """How well ``text`` names ``page``: 0 its code or name, 1 its start,
        2 the start of a later word, 3 of its code; None when it doesn't."""
        typed = words(text)
        if not typed:
            return 0
        said, name = " ".join(typed), " ".join(words(_AGAINST.get(page, page)))
        codes = [c.lower() for c in self._codes.get(page, ())]
        if said in codes or said == page.lower():
            return 0
        if name.startswith(said):
            return 1
        if f" {said}" in name:
            return 2
        return 3 if any(c.startswith(said) for c in codes) else None

    def _offer(self, item: Name | Series, page: str) -> Offer:
        label = _label(item)
        if page == FETCH_HOLDINGS:
            return Offer(page, page, f"{label}: {page}", f"{label} fetch",
                         lambda: self._fetch_holdings(label))
        title = _AGAINST.get(page, page)
        code = next(iter(self._codes.get(page, ())), "")
        text = f"{label}: {title}" + (f" ({code})" if code else "")
        if page == "Chart":              # one row with its own command
            text = next((c for c in self.charts
                         if c.startswith((f"Chart {item.bars}  ·", f"Chart {item.bars} · "))),
                        f"Chart {item.bars}")
        return Offer(page, title, text, f"{label} {code or page}",
                     lambda: self._open(item, page))

    def _open(self, item: Name | Series, page: str) -> None:
        shown = self._navigate(page)
        if page == "Data":
            return
        if page not in BAR_PAGES:
            by_cik = not item.listed and item.cik is not None
            shown.show_ticker(str(item.cik) if by_cik else item.ticker)
            return
        key = item.key if isinstance(item, Series) else item.bars
        if page in _AGAINST:
            shown.select_pair(key, SPY)
        elif page == "Overlay":
            shown.select_tickers([key])
        elif page == "Dashboard":
            shown.select_symbol(key)
        else:
            shown.select_series(key)
