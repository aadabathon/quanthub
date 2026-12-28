"""Page base classes and the narrow interface pages get to the shell.

Pages are normally created on first navigation and stay alive, so their
state survives switching (as in the Tk ``View``). The Volatility Lab is
prepared before the main window is shown for WebEngine's graphics setup
(D40). ``on_show``/``on_hide`` bracket the time a page can be seen: refresh
on show, persist on hide. Pages live in docks (D55), so several can be shown
at once.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QObject, QSize, Qt, QTimer
from PySide6.QtWidgets import QFrame, QScrollArea, QVBoxLayout, QWidget

from quant_hub.data.splits import SplitGap
from quant_hub.data.types import PriceBasis, PriceHistory
from quant_hub.gui.components import CardGrid, SelectField
from quant_hub.gui.theme import SPACE_L, SPACE_M, SPACE_S, SPACE_XL, SPACE_XS

# The series summary is the shape WorkstationService returns; the GUI may not
# import the bar store itself (tests/test_layering.py).
from quant_hub.services.workstation import StoredSeriesSummary, newest_first

Commands = dict[str, Callable[[], None]]

# Live recalculation waits this long after the last keystroke: long enough
# that typing "105" doesn't recompute at "1" and "10", short enough to feel
# immediate. Closed-form work itself is sub-millisecond.
LIVE_DELAY_MS = 150


PRICE_BASES = {"Adjusted": PriceBasis.ADJUSTED, "Traded": PriceBasis.TRADED}
#: Traded first: a page of price levels (Prices, Chart) opens on them as quoted (D38).
LEVEL_BASES = {"Traded": PriceBasis.TRADED, "Adjusted": PriceBasis.ADJUSTED}


def history_note(history: PriceHistory) -> str:
    """What a page appends wherever it names its data, else "":
    " · offline, stored bars through <day>" for a history the source served
    from its store (V0), and " · split-sized gap <day>" for each overnight
    gap the size of a stock split (D57)."""
    note = ""
    if history.offline_reason is not None:
        note += f" · offline, stored bars through {history.end:%b %d, %Y}"
    gaps = history.split_gaps
    if len(gaps) == 1:
        note += f" · split-sized gap {gaps[0].day:%b %d, %Y}: check it"
    elif gaps:
        note += (f" · {len(gaps)} split-sized gaps, {gaps[0].day:%b %d, %Y} to "
                 f"{gaps[-1].day:%b %d, %Y}: check them")
    return note


def lab_history(market, symbol: str, start, end, source: str,
                basis: PriceBasis) -> PriceHistory:
    """A lab's Market history on its Prices choice (D162's B3). Adjusted
    falls back to traded where the source holds only traded closes (a CSV
    with only ``close``), through ``MarketService.get_return_history``
    (D38); the history's ``basis`` says which, and ``basis_note`` says it on
    the page. Traded is read as traded. Call it on the worker thread.

    **Why falling back is right here, and not for Research.** On traded
    closes, each dividend D on a price P is a drop on its ex-date: one log
    return lower by about D/P, and nothing else changes. For SPY that's
    some 0.3% once a quarter (a yield near 1.3%).
    - **The GARCH Lab's σ:** one return in about 63 moves by 0.3%. Its
      square, 9e-6, is a tenth of one day's variance (1e-4 at 1% a day),
      so the average variance moves by about 9e-6 / 63, near 0.1%, and σ
      by half that. The fitted mean drops by the yield, 1.3% a year.
    - **The Kalman Lab's level** reads log closes: the traded level steps
      down by D/P at each ex-date, which the filter reads as a small move
      of the level. Traded is what the stock was quoted at.
    - **The Markov Lab's regimes** differ in mean by percents a year and
      in vol by points; half a basis point a day moves neither.

    Each says so in its subtitle. Research's P&L is a sum of returns, and
    on traded prices a held leg misses every dividend: for SPY about 1.3% a
    year, some 14% over ten years compounded. That's a number you'd act
    on, so Research keeps refusing, and its message says what to do (D159's
    question 3)."""
    if basis is PriceBasis.ADJUSTED:
        return market.get_return_history(symbol, start, end, source)
    return market.get_history(symbol, start, end, source=source, basis=basis)


def basis_note(wanted: PriceBasis, history: PriceHistory) -> str:
    """" · adjusted prices not stored, so traded" where ``history`` fell
    back from ``wanted`` (``lab_history``), else "": the words Prices, the
    Return histogram and Regression use."""
    if history.basis is wanted:
        return ""
    return f" · {wanted.value} prices not stored, so {history.basis.value}"


def split_warning(symbol: str, gaps: Sequence[SplitGap]) -> str:
    """One sentence naming ``symbol``'s split-sized gaps (D57), for a page's
    warnings."""
    days = "; ".join(f"×{g.gap:.2f} on {g.day:%b %d, %Y} ({g.ratio})" for g in gaps[:3])
    more = f"; and {len(gaps) - 3} more" if len(gaps) > 3 else ""
    what = ("an overnight gap the size of a stock split" if len(gaps) == 1 else
            f"{len(gaps)} overnight gaps the size of a stock split")
    return (f"{symbol} has {what}: {days}{more}. Some older IBKR history isn't "
            "split-adjusted, so check before trusting numbers that include it.")


def connect_hint(error: BaseException | str, other: str = "pick another source") -> str:
    """The error's text and, when IBKR isn't connected, what to press (G5b,
    D161): "not connected to IBKR: press Connect IBKR (top right), or pick
    another source". Any other error reads as it is. The broker's message
    itself stays as it is: the snapshot and trades commands show it too,
    and have no button."""
    text = str(error)
    if "not connected to IBKR" not in text:
        return text
    return f"{text}: press Connect IBKR (top right)" + (f", or {other}" if other else "")


def basis_field(saved: dict, width: int) -> SelectField:
    """The Prices choice on pages that do return math (D38): adjusted unless
    the saved state says otherwise."""
    current = saved.get("basis")
    field = SelectField("Prices", list(PRICE_BASES),
                        current if current in PRICE_BASES else "Adjusted", width)
    field.setToolTip("Adjusted: for splits and dividends, so returns are total returns, "
                     "right for return math. Traded: the prices as they traded.")
    return field


#: One stored series on each basis the store has it.
StoredByBasis = dict[PriceBasis, StoredSeriesSummary]


def keyed_series(summaries: Iterable[StoredSeriesSummary]) -> dict[str, StoredByBasis]:
    """The stored series by picker key: the symbol, or "SPY · file" when the
    store holds it from more than one source, the newest first
    (``newest_first``)."""
    summaries = list(summaries)
    counts = Counter(symbol for symbol, _ in {(s.symbol, s.source) for s in summaries})
    series: dict[str, StoredByBasis] = {}
    for s in newest_first(summaries):
        key = s.symbol if counts[s.symbol] == 1 else f"{s.symbol} · {s.source}"
        series.setdefault(key, {})[s.basis] = s
    return series


def match_series(series: dict[str, StoredByBasis], key: str) -> str | None:
    """The picker key for ``key``, a picker key or a plain symbol, which
    is its newest source's."""
    return key if key in series else next(
        (k for k, by_basis in series.items()
         if next(iter(by_basis.values())).symbol == key), None)


def on_basis(by_basis: StoredByBasis, wanted: PriceBasis) -> tuple[StoredSeriesSummary, str]:
    """A series on ``wanted``, or on the one basis stored (D38), with what
    the page then says about it: "" when it's the one wanted."""
    if wanted in by_basis:
        return by_basis[wanted], ""
    other = next(iter(by_basis.values()))
    return other, f" · {wanted.value} prices not stored, so {other.basis.value}"


def saved_grid(grid: CardGrid, store, key: str) -> CardGrid:
    """A page's card layout (D56), restored from the view-state store under
    ``key`` and saved there after every drop and resize. Call it once every
    card is added."""
    grid.restore(store.load(key))
    grid.changed.connect(lambda: store.save(key, grid.state()))
    return grid


def debounce(owner: QObject, fn: Callable[[], None], ms: int = LIVE_DELAY_MS) -> Callable[[], None]:
    """A trigger that runs ``fn`` once, ``ms`` after its last call."""
    timer = QTimer(owner)
    timer.setSingleShot(True)
    timer.setInterval(ms)
    timer.timeout.connect(fn)
    return timer.start


@dataclass(frozen=True)
class Shell:
    """What a page may ask of the main window — nothing more.

    ``navigate(name)`` raises a page and returns it (so a caller can act on
    it, e.g. select a symbol). ``publish_commands(owner, commands)`` replaces
    ``owner``'s entries in the Ctrl+K search. ``run(name)`` runs a Ctrl+K
    command by name, so a page's button and the search do the same thing.
    """

    navigate: Callable[[str], Page]
    publish_commands: Callable[[str, Commands], None]
    run: Callable[[str], None] = lambda _name: None


class Page(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("page")
        self.setAttribute(Qt.WA_StyledBackground)

    def on_show(self) -> None:
        """Called each time the page becomes visible."""

    def on_hide(self) -> None:
        """Called when the page stops being visible (closed, or another tab
        in front of it), and at shutdown."""

    def show_code(self, code: str) -> None:
        """Called when one of Ctrl+K's codes opened the page, after
        ``on_show``: a page several codes share shows the part ``code``
        names (World's WEI and GLCO, D179). Most do nothing."""


class _BodyLayout(QVBoxLayout):
    """Layout of a ``ScrollPage``'s content. Word-wrapped labels give a
    layout height-for-width, and QScrollArea then sizes the content to its
    *preferred* height (scrolling a page that would fit). Opting out keeps
    the rule simple: fill the viewport, scroll only below the minimum."""

    def hasHeightForWidth(self) -> bool:  # noqa: N802 (Qt override)
        return False


class FillPage(Page):
    """A page that's mostly one chart (D200): its content fills the window
    and never scrolls, so the wheel is always the chart's. Nothing here is
    kept from clipping: what goes in ``self.body`` has to give way in a short
    window. The page has no title of its own, since the tab names it."""

    def __init__(self) -> None:
        super().__init__()
        self.body = _BodyLayout(self)
        self.body.setContentsMargins(SPACE_M, SPACE_XS, SPACE_M, SPACE_S)
        self.body.setSpacing(SPACE_S)


class _PageScroll(QScrollArea):
    """A ``ScrollPage``'s scroll area. It scrolls only vertically, so content
    wider than the page would lose its right edge. Instead it asks for the
    content's minimum width (plus the vertical scroll bar's), and the window
    can't shrink below it. A plain QScrollArea's minimum ignores its content.

    The content re-lays out on every label update. Its minimum is passed up
    to the window only when it changes."""

    def __init__(self) -> None:
        super().__init__()
        self._content_width = 0

    def minimumSizeHint(self) -> QSize:  # noqa: N802 (Qt override)
        hint = super().minimumSizeHint()
        return QSize(max(hint.width(), self._needed_width()), hint.height())

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 (Qt override)
        # setWidget installed this filter on the content. A LayoutRequest
        # there means its minimum may have changed.
        if watched is self.widget() and event.type() == QEvent.LayoutRequest:
            width = self._needed_width()
            if width != self._content_width:
                self._content_width = width
                self.updateGeometry()
        return super().eventFilter(watched, event)

    def _needed_width(self) -> int:
        content = self.widget()
        if content is None:
            return 0
        return (content.minimumSizeHint().width()
                + self.verticalScrollBar().sizeHint().width() + 2 * self.frameWidth())


class ScrollPage(Page):
    """A page whose content scrolls vertically instead of clipping when the
    window is short. The window can't be narrower than the content, so
    nothing clips sideways either. Build content into ``self.body``."""

    def __init__(self) -> None:
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = _PageScroll()
        scroll.setObjectName("pageScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("pageBody")
        self.body = _BodyLayout(content)
        self.body.setContentsMargins(SPACE_XL, SPACE_XL - 4, SPACE_XL, SPACE_XL)
        self.body.setSpacing(SPACE_L)
        scroll.setWidget(content)
        outer.addWidget(scroll)
