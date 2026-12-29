"""Chart (G, GP): one stored security's daily candles, with volume, moving
averages, Bollinger bands, RSI and MACD (D183, ``docs/godel-chart-design.md``),
filling the page under one toolbar (D200, ``docs/chart-page-design.md``),
with your trades, watched alerts, results days and dividends on it (D202),
and your own lines (D205).

Five modules do the work. ``data/indicators.py`` derives the indicators,
``data/chart_bars.py`` lays the bars on slots and builds the week and month
candles, ``data/chart_marks.py`` places the marks, ``data/drawings.py`` your
lines, and ``gui/candles.py``'s ``CandleChart`` draws and moves them all. This page chooses the inputs and
says in words what's drawn.

**What a change costs.** Three kinds:
- **A series, a basis or an average** reads the store and computes again, as
  one TaskRunner job. **One runs at a time.** A choice made meanwhile waits,
  a newer one takes its place, and the running job's result is dropped. So
  an arrow key held on the watchlist draws only the last name, and at most
  one read is wasted.
- **Bollinger, RSI or MACD on or off** only redraws: all three are always
  computed (4 ms at 5,040 bars), so nothing waits. So does a kind of mark.
- **The window, a zoom, Log or %** moves or relabels what's drawn.

**The view.** Indicators run on the whole stored history, so a short window
has its full 200-day average. A new series, basis or window goes to the
chosen window; turning an indicator on or off keeps the zoom.

**The marks** are read with the series, and again on every visit: an alert
set or a trade imported on another page shows on the way back.

**Your lines** are kept by ticker, whichever source or basis is drawn. One
drawn, moved or deleted shows at once, and is written after, on the task's
thread. If that fails the page says so, and shows what the store holds. Ctrl+Z
takes back the last change to this ticker's lines since it was picked.

**The watchlist** is Markets' own, or every stored symbol without one. It's
shown while the page is at least ``WATCH_FROM_PX`` wide, until its button is
pressed; from then on that choice is kept.

Data: stored daily bars only, so the page is the same with IBKR connected
or not. It opens on traded prices (D38): a candle's high and low are levels.
The indicators are descriptions. A trade's mark is one you made: nothing
says to buy or to sell.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field, replace

import numpy as np
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from quant_hub.data.alerts import price
from quant_hub.data.chart_bars import DAY, WINDOWS, ChartBars, chart_bars
from quant_hub.data.chart_marks import (
    ALERTS,
    DIVIDENDS,
    KINDS,
    RESULTS,
    TRADES,
    ChartMarks,
    MarkRecords,
    chart_marks,
    same_ticker,
)
from quant_hub.data.drawings import LEVEL, TREND, Drawing, DrawnLine, Surface
from quant_hub.data.indicators import (
    AVERAGES,
    BOLLINGER_K,
    BOLLINGER_N,
    MACD,
    MACD_FAST,
    MACD_SIGNAL,
    MACD_SLOW,
    MAX_LENGTH,
    MIN_LENGTH,
    RSI_N,
    Bollinger,
    bollinger,
    macd,
    rsi,
)
from quant_hub.data.types import PriceBasis
from quant_hub.gui.candle_drawings import RULER
from quant_hub.gui.candles import CandleChart, CandleLine, CandlePane
from quant_hub.gui.components import (
    ElidedLabel,
    EmptyState,
    Field,
    FoldingChoice,
    MenuButton,
    PanelButton,
    Select,
    SelectField,
    SymbolList,
    SymbolRow,
    Toolbar,
    button,
    label,
    set_role,
    set_state,
)
from quant_hub.gui.pages.base import (
    LEVEL_BASES,
    FillPage,
    Shell,
    StoredByBasis,
    keyed_series,
    match_series,
    on_basis,
)
from quant_hub.gui.theme import (
    CONTROL_HEIGHT,
    PALETTE,
    SPACE_M,
    SPACE_S,
    SPACE_XS,
    icon,
)
from quant_hub.services.chart_marks import ChartMarksService
from quant_hub.services.drawings import DrawingService

# The series summary is the shape WorkstationService takes and returns; the
# GUI may not import the bar store itself (tests/test_layering.py).
from quant_hub.services.workstation import (
    SeriesSnapshot,
    StoredSeriesSummary,
    WorkstationService,
)
from quant_hub.storage.state_store import ViewStateStore
from quant_hub.tasks import TaskRunner

_logger = logging.getLogger(__name__)

_STATE_KEY = "chart"
_DAILY = "1 day"
_MARKS = ((TRADES, "Your trades", "Buys and covers point up under the low, sells and shorts "
                                  "down over the high"),
          (ALERTS, "Your alerts", "The levels you're watching, from the day you set each"),
          (RESULTS, "Results", "E, on the session that reacted"),
          (DIVIDENDS, "Dividends and splits", "D on the ex-date, S on the day of a split"))
_TOOLS = ((LEVEL, "ph.minus", "Level: click where you want it"),
          (TREND, "ph.line-segment", "Trend line: click its two ends"),
          (RULER, "ph.ruler", "Ruler: drag from one candle to another"))
_OFF = "Off"
#: The three averages the page opens with (decision 1): kind and length.
DEFAULT_AVERAGES = (("SMA", 50), ("SMA", 200), (_OFF, 20))
_AVERAGE_COLORS = tuple(PALETTE.categorical[i] for i in (0, 1, 4))
_RSI_COLOR = PALETTE.categorical[6]
_PRICE_PX, _PANE_PX = 240, 56   # the least the prices and volume take, and each pane
WATCH_FROM_PX = 1368            # a page this wide opens with the watchlist: a 1600 px window's


@dataclass(frozen=True)
class Average:
    """One moving average line, as chosen."""

    kind: str              # a key of AVERAGES
    n: int

    @property
    def name(self) -> str:
        return f"{self.kind} {self.n}"


@dataclass(frozen=True)
class _Run:
    """One series with everything the chart can draw on it."""

    summary: StoredSeriesSummary
    basis_note: str        # "" or why the basis differs from the one chosen
    bars: ChartBars = field(repr=False)
    averages: tuple[tuple[int, Average, np.ndarray], ...] = field(repr=False)   # by its place
    bollinger: Bollinger = field(repr=False)
    rsi: np.ndarray = field(repr=False)
    macd: MACD = field(repr=False)
    quoted: ChartBars | None = field(repr=False)     # the traded series, under adjusted ones
    marks: ChartMarks = field(repr=False)            # as read with it
    lines: _Lines = field(repr=False)                # yours, the same


@dataclass(frozen=True)
class _Lines:
    """Your lines as read, and the candles as something to draw on. ``why``
    says what went wrong reading them, if anything did."""

    drawings: tuple[Drawing, ...]
    surface: Surface
    why: str = ""


def _toggle(text: str, on: bool, tip: str = "") -> QPushButton:
    control = button(text, "segment")
    control.setCheckable(True)
    control.setChecked(on)
    control.setToolTip(tip)
    return control


@dataclass(frozen=True)
class _Asked:
    """A read the page wants: the series, and the averages to draw on it."""

    summary: StoredSeriesSummary
    quoted: StoredSeriesSummary | None     # the traded series, when that one is adjusted
    basis_note: str
    averages: tuple[tuple[int, Average], ...]
    keep_view: bool        # leave the zoom where it is


class ChartPage(FillPage):
    def __init__(self, shell: Shell, workstation: WorkstationService, tasks: TaskRunner,
                 state_store: ViewStateStore, watchlist: Callable[[], list[str]],
                 marks: ChartMarksService, drawings: DrawingService) -> None:
        super().__init__()
        self._shell = shell
        self._workstation = workstation
        self._tasks = tasks
        self._state_store = state_store
        self._watchlist = watchlist          # Markets' names, or [] when none are saved
        self._marks_service = marks
        self._drawings_service = drawings
        saved = state_store.load(_STATE_KEY)
        self._saved = saved
        self._series: dict[str, StoredByBasis] = {}     # by picker key
        self._listed, self._listing = False, 0      # the newest listing asked for
        self._pending: str | None = None     # select_series before the list arrives
        self._run: _Run | None = None
        self._found = ChartMarks()           # its marks, of every kind
        self._drawings: dict[str, Drawing] = {}      # your lines on its ticker, by key
        self._surface: Surface | None = None
        self._undo: list[Drawing] = []       # each change's line as it was before it
        self._changes = 0                    # made here: a read begun before one is behind it
        self._read: StoredSeriesSummary | None = None    # the series last asked for
        self._asked: _Asked | None = None    # the read waiting for the one that's running
        self._reading = False
        self._error = ""                     # said first in the line under the chart
        self._named: dict[str, StoredSeriesSummary | None] = {}      # the watchlist's
        self._quotes: dict[StoredSeriesSummary, SeriesSnapshot | None] = {}
        window = saved.get("window")
        self._window = window if window in WINDOWS else "1Y"
        shown = saved.get("watchlist")
        self._watch_shown = shown if isinstance(shown, bool) else None    # None: by the width

        self.body.addWidget(self._build_toolbar(saved))
        row = QHBoxLayout()
        row.setSpacing(SPACE_S)
        row.addWidget(self._build_chart(), 1)
        self._watch = SymbolList("Watchlist")
        self._watch.chosen.connect(self._on_symbol)
        self._watch.setVisible(False)
        row.addWidget(self._watch)
        self.body.addLayout(row, 1)
        # What's drawn, and what to know about it. It keeps its line when
        # empty, or a message would move the chart.
        self._facts_line = ElidedLabel(" ", "muted")
        self.body.addWidget(self._facts_line)
        self._keys = [QShortcut(QKeySequence(keys), self, call,
                                context=Qt.WidgetWithChildrenShortcut)
                      for keys, call in ((Qt.Key_Escape, self._chart.tools.cancel),
                                         (Qt.Key_Delete, self._chart.tools.delete),
                                         (QKeySequence.Undo, self.undo))]
        self._set_keys()

    # ------------------------------------------------------------- building
    def _build_toolbar(self, saved: dict) -> Toolbar:
        bar = Toolbar()
        self._picker = Select(150)
        self._picker.setFixedWidth(150)
        self._picker.setToolTip("The stored series")
        basis = saved.get("basis")
        self._basis = Select(104)
        self._basis.setFixedWidth(104)
        self._basis.set_items(list(LEVEL_BASES), basis if basis in LEVEL_BASES else "Traded")
        self._basis.setToolTip("Traded: the prices as quoted. Adjusted: for splits and "
                               "dividends, so the changes are total returns.")
        for part in (self._picker, self._basis):
            part.current_changed.connect(lambda _v: self._build())
        self._windows = FoldingChoice(list(WINDOWS), self._window)
        self._windows.setToolTip("How far back, counted from the last stored bar")
        self._windows.changed.connect(self._on_window)
        self._log = _toggle("Log", bool(saved.get("log")),
                            "Equal percentage moves get equal heights")
        self._percent = _toggle("%", bool(saved.get("percent")),
                                "Label the axis with the change since the close before the view")
        for control in (self._log, self._percent):
            control.toggled.connect(lambda _on: self._on_scale())
        self._indicators = PanelButton("Indicators", self._build_indicators(saved), 128)
        self._indicators.closed.connect(self._on_averages)     # a length typed and left
        self._name_indicators()
        self._marks_button = PanelButton("Marks", self._build_marks(saved), 100)
        self._name_marks()
        self._watch_button = _toggle("", False, "Watchlist: the arrow keys step through it")
        self._watch_button.setIcon(icon("ph.list-bullets", on="#ffffff"))
        self._watch_button.setFixedWidth(CONTROL_HEIGHT + SPACE_S)
        self._watch_button.clicked.connect(self._on_watch_button)
        bar.add(self._picker, self._basis, self._windows, self._log, self._percent,
                self._indicators, self._marks_button)
        bar.add_stretch()
        self._tool_buttons = {}
        for tool, name, tip in _TOOLS:
            control = _toggle("", False, tip)
            control.setIcon(icon(name, on="#ffffff"))
            control.setFixedWidth(CONTROL_HEIGHT + SPACE_S)
            control.clicked.connect(lambda on, t=tool: self._on_tool_button(t, on))
            self._tool_buttons[tool] = control
        bar.add(*self._tool_buttons.values(), self._watch_button, MenuButton([("Open in Prices", self.open_prices),
                                                ("Refresh series", self.refresh)]))
        return bar

    def _build_indicators(self, saved: dict) -> QWidget:
        """The Indicators menu: three averages, then the ones on or off."""
        panel = QWidget()
        column = QVBoxLayout(panel)
        column.setContentsMargins(SPACE_M, SPACE_S, SPACE_M, SPACE_M)
        column.setSpacing(SPACE_S)
        self._averages: list[tuple[SelectField, Field]] = []
        for i, (kind, n) in enumerate(_saved_averages(saved)):
            pick = SelectField(f"Average {i + 1}", [_OFF, *AVERAGES], kind, 96)
            bars = Field("Bars", str(n), 64)
            pick.select.current_changed.connect(lambda _v: self._on_averages())
            bars.edit.editingFinished.connect(self._on_averages)
            pair = QHBoxLayout()
            pair.setSpacing(SPACE_S)
            pair.addWidget(pick)
            pair.addWidget(bars)
            column.addLayout(pair)
            self._averages.append((pick, bars))
        self._applied = self._average_texts()
        column.addSpacing(SPACE_XS)
        self._bands = _toggle(f"Bollinger {BOLLINGER_N}, {BOLLINGER_K:g}",
                              bool(saved.get("bollinger")),
                              f"The {BOLLINGER_N}-day average and {BOLLINGER_K:g} standard "
                              "deviations either side")
        self._rsi = _toggle(f"RSI {RSI_N}", bool(saved.get("rsi")),
                            f"Wilder's: the share of {RSI_N}-day average gains in all moves")
        self._macd = _toggle(f"MACD {MACD_FAST}, {MACD_SLOW}, {MACD_SIGNAL}",
                             bool(saved.get("macd")),
                             f"The {MACD_FAST}-day EMA less the {MACD_SLOW}-day one, and that "
                             f"line's own {MACD_SIGNAL}-day EMA, in dollars")
        for control in (self._bands, self._rsi, self._macd):
            control.toggled.connect(lambda _on: self._on_toggle())
            column.addWidget(control)
        return panel

    def _build_marks(self, saved: dict) -> QWidget:
        """The Marks menu: each kind on or off, and why it has none here."""
        panel = QWidget()
        panel.setFixedWidth(248)
        column = QVBoxLayout(panel)
        column.setContentsMargins(SPACE_M, SPACE_S, SPACE_M, SPACE_M)
        column.setSpacing(SPACE_XS)
        shown = saved.get("marks")
        shown = shown if isinstance(shown, dict) else {}
        self._marks: dict[str, tuple[QPushButton, QLabel]] = {}
        for kind, name, tip in _MARKS:
            control, note = _toggle(name, shown.get(kind) is not False, tip), label("", "muted", True)
            control.toggled.connect(lambda _on: self._on_marks())
            column.addWidget(control)
            column.addWidget(note)
            self._marks[kind] = control, note
        return panel

    def _name_marks(self) -> None:
        on = len(self._kinds())
        self._marks_button.set_text(f"Marks {on}" if on else "Marks")

    def _kinds(self) -> list[str]:
        """The kinds of mark that are on."""
        return [kind for kind in KINDS if self._marks[kind][0].isChecked()]

    def _name_indicators(self) -> None:
        """How many are on, on the menu's button."""
        on = (sum(pick.current() != _OFF for pick, _bars in self._averages)
              + sum(c.isChecked() for c in (self._bands, self._rsi, self._macd)))
        self._indicators.set_text(f"Indicators {on}" if on else "Indicators")

    def _build_chart(self) -> QFrame:
        frame = QFrame()
        set_role(frame, "card")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(SPACE_M, SPACE_XS, SPACE_XS, SPACE_XS)
        self._stack = QStackedWidget()
        self._chart = CandleChart()
        self._chart.view_changed.connect(self._describe)
        self._chart.tools.changed.connect(self._on_line)
        self._chart.tools.tool_changed.connect(self._show_tool)
        self._chart.tools.state_changed.connect(self._set_keys)
        self._chart.tools.menu_asked.connect(self._on_line_menu)
        self._empty = EmptyState("mdi6.chart-waterfall", "No chart yet",
                                 "Pick a stored series above.")
        self._stack.addWidget(self._chart)
        self._stack.addWidget(self._empty)
        self._stack.setCurrentWidget(self._empty)
        layout.addWidget(self._stack)
        self._size_chart()
        return frame

    # ---------------------------------------------------------- lifecycle
    def on_show(self) -> None:
        if self._run is None:                # a read that failed is tried again
            self._read = None
        self._place_watch()
        self._relist()

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt override)
        super().resizeEvent(event)
        self._place_watch()

    def on_hide(self) -> None:
        self._state_store.save(_STATE_KEY, {
            "series": self._picker.current() or self._saved.get("series"),
            "basis": self._basis.current(),
            "window": self._window, "log": self._log.isChecked(),
            "percent": self._percent.isChecked(),
            "averages": [[pick.current(), bars.text()] for pick, bars in self._averages],
            "bollinger": self._bands.isChecked(), "rsi": self._rsi.isChecked(),
            "macd": self._macd.isChecked(), "watchlist": self._watch_shown,
            "marks": {kind: control.isChecked() for kind, (control, _n) in self._marks.items()},
        })

    def refresh(self) -> None:
        """Re-read the store's list of daily series, then draw the chosen one."""
        self._read = None
        self._relist()

    def _relist(self) -> None:
        """List the stored series again, and read the chosen one again if its
        bars have changed: another page or the daily run may have synced some
        since. Its summary's dates bound the read, so an old one hides them."""
        self._listing += 1
        asked = self._listing

        def done(summaries: list[StoredSeriesSummary]) -> None:
            if asked == self._listing:       # else a newer one answers, a pending series too
                self._on_series(summaries)

        self._tasks.submit(lambda: self._workstation.stored_series(_DAILY),
                           on_done=done, on_error=self._on_error)

    def select_series(self, key: str, basis: str | None = None) -> None:
        """Public: chart ``key``, a picker key or a plain symbol, on ``basis``
        ("Traded" or "Adjusted") when given. Before the stored series are
        listed it waits for them. Either way they're listed again: its bars
        may have been synced since (D176)."""
        if basis in LEVEL_BASES:
            self._basis.set_items(list(LEVEL_BASES), basis)   # no build of its own
        wanted = match_series(self._series, key)
        self._pending = key if wanted is None else None
        if wanted is not None:
            self._picker.set_items(list(self._series), wanted)
            self._build()
        if self._listed:                     # else the first listing is under way
            self._relist()

    def open_prices(self) -> None:
        """Public: the Prices page on this series and basis."""
        if self._picker.current() in self._series:
            self._shell.navigate("Prices").select_series(self._picker.current(),
                                                         self._basis.current())

    @property
    def bars(self) -> ChartBars | None:
        """The series drawn, or None."""
        return None if self._run is None else self._run.bars

    @property
    def chart(self) -> CandleChart:
        return self._chart

    # -------------------------------------------------------------- series
    def _on_series(self, summaries: list[StoredSeriesSummary]) -> None:
        self._listed = True
        self._series = keyed_series(summaries)
        pending, self._pending = self._pending, None
        wanted = match_series(self._series, pending) if pending else None
        current = wanted or self._picker.current() or self._saved.get("series")
        self._picker.set_items(list(self._series), current if current in self._series else None)
        self._list_names()
        if not self._series:
            self._show_empty("No stored history yet",
                             "Sync daily bars on the Regression page (Massive or IBKR), or "
                             "import a CSV on the Dashboard.")
            return
        if pending and wanted is None:
            self._not_stored(pending)
            return
        summary, _note = on_basis(self._series[self._picker.current()],
                                  LEVEL_BASES[self._basis.current()])
        if summary != self._read:            # else it's what's shown, or being read
            self._build()
        elif not self._reading:
            self._reread_marks()

    def _not_stored(self, name: str) -> None:
        """Say so. What's shown stays, and with nothing shown, never another
        security in its place."""
        self._read = None                    # the next visit draws what the picker says
        if self._run is None:
            self._show_empty(f"{name} isn't stored",
                             "Sync its daily bars on the Regression page (Massive or IBKR).")
        self._say_error(f"{name} isn't stored: sync it on the Regression page")

    # ----------------------------------------------------------- watchlist
    def _place_watch(self) -> None:
        """Show the watchlist or not: the button's choice, or by the width."""
        shown = (self._watch_shown if self._watch_shown is not None
                 else self.width() >= WATCH_FROM_PX)
        self._watch_button.setChecked(shown)
        if shown != self._watch.isHidden():
            return                           # as it is
        self._watch.setVisible(shown)
        self._chart.setFocusProxy(self._watch if shown else None)
        self._list_names()

    def _on_watch_button(self, shown: bool) -> None:
        self._watch_shown = shown
        self._place_watch()

    def _list_names(self) -> None:
        """The watchlist's rows, then the closes not read yet, off the GUI
        thread. Folded, it reads nothing."""
        if self._watch.isHidden() or not self._listed:
            return
        names = self._watchlist()
        self._watch.set_title("Watchlist" if names else "Stored")
        names = names or list(dict.fromkeys(key.split(" · ")[0] for key in self._series))
        # As quoted, whatever basis the chart is on: a close is a price.
        self._named = {name: None if (key := match_series(self._series, name)) is None
                       else on_basis(self._series[key], PriceBasis.TRADED)[0] for name in names}
        wanted = {summary for summary in self._named.values() if summary is not None}
        self._quotes = {s: q for s, q in self._quotes.items() if s in wanted}
        self._show_names()
        self._mark_current()
        unread = [s for s in wanted if s not in self._quotes]
        if unread:
            self._tasks.submit(lambda: self._workstation.snapshots(unread, "1M"),
                               on_done=lambda found: self._on_quotes(unread, found),
                               on_error=lambda exc: self._say_error(
                                   f"Couldn't read the watchlist's closes: {exc}"))

    def _on_quotes(self, asked: list[StoredSeriesSummary], found: list[SeriesSnapshot]) -> None:
        self._quotes |= dict.fromkeys(asked) | {quote.summary: quote for quote in found}
        self._show_names()

    def _show_names(self) -> None:
        rows = []
        for name, summary in self._named.items():
            quote = self._quotes.get(summary)
            rows.append(SymbolRow(name, stored=summary is not None) if quote is None else
                        SymbolRow(name, quote.last_close, quote.change_1d))
        self._watch.set_rows(rows)

    def _mark_current(self) -> None:
        """Select the name the chart is on, if the list has it."""
        key = self._picker.current()
        self._watch.set_current(next((name for name in self._watch.names
                                      if match_series(self._series, name) == key), None))

    def _on_symbol(self, name: str) -> None:
        """A name clicked or stepped to. The list of series isn't read again,
        as ``select_series`` does: that would be once a step."""
        key = match_series(self._series, name)
        if key is None:
            self._not_stored(name)
            return
        self._picker.set_items(list(self._series), key)
        self._build()

    # ------------------------------------------------------------- choices
    def _average_texts(self) -> list[tuple[str, str]]:
        return [(pick.current(), bars.text()) for pick, bars in self._averages]

    def _chosen_averages(self) -> list[tuple[int, Average]]:
        """The averages that are on, each with its place; raises naming the
        field when a length isn't one."""
        chosen = []
        for i, (pick, bars) in enumerate(self._averages):
            if pick.current() == _OFF:
                continue
            n = bars.number(integer=True, minimum=MIN_LENGTH)
            if n > MAX_LENGTH:
                raise bars.fail(f"Bars must be at most {MAX_LENGTH}")
            chosen.append((i, Average(pick.current(), int(n))))
        return chosen

    def _on_averages(self) -> None:
        if self._average_texts() != self._applied:      # leaving a field changes nothing
            self._name_indicators()
            self._build(keep_view=True)

    def _on_window(self, window: str) -> None:
        self._window = window
        self._go_to_window()

    def _on_scale(self) -> None:
        if self._run is not None:
            self._chart.set_scale(self._log.isChecked(), self._percent.isChecked())

    def _on_toggle(self) -> None:
        self._name_indicators()
        self._size_chart()
        if self._run is not None:
            self._draw()
            self._chart.set_scale(self._log.isChecked(), self._percent.isChecked())

    def _on_marks(self) -> None:
        self._name_marks()
        if self._run is not None:
            self._chart.set_marks(self._found.only(self._kinds()))    # and the line under it

    def _size_chart(self) -> None:
        """The chart's least height: its prices and volume, and each pane on."""
        panes = self._rsi.isChecked() + self._macd.isChecked()
        self._stack.setMinimumHeight(_PRICE_PX + panes * _PANE_PX)

    # --------------------------------------------------------------- build
    def _build(self, keep_view: bool = False) -> None:
        """Ask for the chosen series, read and with its indicators computed
        off the GUI thread. ``keep_view`` leaves the zoom where it is."""
        if self._picker.current() not in self._series:
            return
        self._mark_current()
        try:
            averages = self._chosen_averages()
        except ValueError as exc:
            self._say_error(str(exc))
            self._applied = self._read = None    # so a length put right builds
            return
        self._applied = self._average_texts()
        by_basis = self._series[self._picker.current()]
        summary, basis_note = on_basis(by_basis, LEVEL_BASES[self._basis.current()])
        quoted = None if summary.basis is PriceBasis.TRADED else by_basis.get(PriceBasis.TRADED)
        self._read = summary
        self._error = ""                     # off the page once this is drawn, if none newer
        self._asked = _Asked(summary, quoted, basis_note, tuple(averages), keep_view)
        if not self._reading:
            self._start()

    def _start(self) -> None:
        """Run the read that's waiting (module docstring: one at a time)."""
        asked, self._asked = self._asked, None
        self._reading = True

        changes = self._changes

        def work() -> _Run:
            bars = chart_bars(self._workstation.history(asked.summary, "ALL"))
            closes = bars.close
            quoted = (None if asked.quoted is None
                      else chart_bars(self._workstation.history(asked.quoted, "ALL")))
            return _Run(asked.summary, asked.basis_note, bars,
                        tuple((i, a, AVERAGES[a.kind](closes, a.n)) for i, a in asked.averages),
                        bollinger(closes), rsi(closes), macd(closes), quoted,
                        *self._read_yours(asked.summary, bars, quoted))

        def ended(show: Callable[[], None]) -> None:
            self._reading = False
            if self._asked is not None:      # a newer choice came meanwhile: only it is drawn
                self._start()
            else:
                show()

        self._tasks.submit(work, on_done=lambda run: ended(lambda: self._on_done(run, asked, changes)),
                           on_error=lambda exc: ended(lambda: self._on_failed(exc)))

    def _read_yours(self, summary: StoredSeriesSummary, bars: ChartBars,
                    quoted: ChartBars | None) -> tuple[ChartMarks, _Lines]:
        """The marks on ``bars`` and your lines, on the task's thread. What
        can't be placed costs itself, never the chart."""
        adjusted = summary.basis is not PriceBasis.TRADED
        records, why = MarkRecords(), ""
        try:
            records = self._marks_service.read(summary.symbol)
            marks = chart_marks(bars, records, quoted, adjusted)
        except Exception as exc:
            _logger.exception("chart marks failed")
            marks = ChartMarks(missing=dict.fromkeys(KINDS, f"couldn't be placed: {exc}"))
        try:
            drawings = self._drawings_service.of(summary.symbol)
        except Exception as exc:
            _logger.exception("your lines not read")
            drawings, why = (), f"Couldn't read your lines: {exc}"
        return marks, _Lines(drawings, Surface(bars, records.splits, quoted, adjusted), why)

    def _reread_marks(self) -> None:
        """Read the shown series' marks and lines again (module docstring)."""
        run, changes = self._run, self._changes
        if run is None:
            return

        def done(found: tuple[ChartMarks, _Lines]) -> None:
            if self._run is run:             # else a newer series has its own
                self._found, lines = found
                self._say_missing()
                self._take_lines(lines, changes)
                self._chart.set_marks(self._found.only(self._kinds()))

        self._tasks.submit(lambda: self._read_yours(run.summary, run.bars, run.quoted),
                           on_done=done)

    def _say_missing(self) -> None:
        """Under each kind in the Marks menu, why this name has none."""
        for kind, (_control, note) in self._marks.items():
            why = self._found.missing.get(kind, "")
            note.setText(why[:1].upper() + why[1:])
            note.setVisible(bool(why))

    def _on_done(self, run: _Run, asked: _Asked, changes: int) -> None:
        # The view is in slots, so it only fits the same series from the same day.
        kept = (asked.keep_view and self._run is not None
                and _slots_of(self._run) == _slots_of(run))
        if self._run is None or self._ticker() != same_ticker(run.summary.symbol):
            self._drawings, self._undo, changes = {}, [], self._changes
        self._run, self._found = run, run.marks
        self._say_missing()
        self._draw()
        self._take_lines(run.lines, changes)
        self._stack.setCurrentWidget(self._chart)
        if kept:
            self._on_scale()
        else:
            self._chart.set_scale(self._log.isChecked(), self._percent.isChecked())
            self._go_to_window()

    def _go_to_window(self) -> None:
        if self._run is not None:
            self._chart.show_slots(*self._run.bars.window(self._window))

    def _draw(self) -> None:
        """Hand the chart what's turned on."""
        run, ink = self._run, PALETTE.text_secondary
        lines = [CandleLine(a.name, values, _AVERAGE_COLORS[i]) for i, a, values in run.averages]
        band = None
        if self._bands.isChecked():
            b = run.bollinger
            lines.append(CandleLine(f"Bollinger {BOLLINGER_N}", b.middle, ink, 1.0, dashed=True))
            band = CandleLine("lower", b.lower, ink), CandleLine("upper", b.upper, ink)
        panes = []
        if self._rsi.isChecked():
            panes.append(CandlePane([CandleLine(f"RSI {RSI_N}", run.rsi, _RSI_COLOR,
                                                fmt="{:.1f}")],
                                    y_range=(0, 100), references=(30, 70)))
        if self._macd.isChecked():
            m = run.macd
            panes.append(CandlePane([CandleLine("MACD", m.line, PALETTE.categorical[0]),
                                     CandleLine("Signal", m.signal, PALETTE.categorical[1])],
                                    CandleLine("Histogram", m.histogram, ink)))
        self._chart.set_data(run.bars, lines, band, panes, self._found.only(self._kinds()))

    # ---------------------------------------------------------- your lines
    def _ticker(self) -> str:
        """The ticker the lines shown are kept under."""
        return same_ticker(self._run.summary.symbol)

    def _take_lines(self, lines: _Lines, changes: int) -> None:
        """Show the lines read. One changed here since the read began is
        newer than what it found, so then yours stay as they are."""
        self._surface = lines.surface
        if changes == self._changes:
            self._drawings = {d.key: d for d in lines.drawings}
        self._show_lines()
        if lines.why:
            self._say_error(lines.why)

    def _show_lines(self) -> None:
        self._chart.tools.show(self._ticker(), self._surface, list(self._drawings.values()))
        self._set_keys()
        self._describe()

    def _on_tool_button(self, tool: str, on: bool) -> None:
        if on and self._run is None:         # nothing to draw on
            self._show_tool("")
            return
        self._chart.tools.set_tool(tool if on else "")

    def _show_tool(self, on: str) -> None:
        for tool, control in self._tool_buttons.items():
            control.setChecked(tool == on)

    def _set_keys(self) -> None:
        """Each key only while it has something to do."""
        if hasattr(self, "_keys"):           # the chart is built before they are
            tools = self._chart.tools
            for key, on in zip(self._keys, (tools.busy, bool(tools.selected), bool(self._undo)),
                               strict=True):
                key.setEnabled(on)

    def _on_line(self, line: Drawing) -> None:
        """A line drawn, moved or deleted on the chart."""
        before = self._drawings.get(line.key)
        self._undo.append(before or replace(line, deleted_at=line.made_at))
        self._keep(line)

    def undo(self) -> None:
        """Public: take back the last change to this ticker's lines."""
        if self._undo:
            self._chart.tools.cancel()
            self._keep(self._undo.pop())

    def _keep(self, line: Drawing) -> None:
        """Show ``line`` as it is now, and write it."""
        self._changes += 1
        run = self._run
        if line.deleted_at is None:
            self._drawings[line.key] = line
        else:
            self._drawings.pop(line.key, None)
        self._show_lines()

        def failed(exc: Exception) -> None:
            _logger.error("a line wasn't saved: %s", exc)
            self._say_error(f"Your last change to a line wasn't saved: {exc}")
            if self._run is run:
                self._undo.clear()           # it holds changes the store doesn't have
                self._reread_marks()         # what it does have

        self._tasks.submit(lambda: self._drawings_service.save(line), on_error=failed)

    def _on_line_menu(self, line: DrawnLine, where: QPoint) -> None:
        menu = QMenu(self)
        menu.setAttribute(Qt.WA_DeleteOnClose)
        if line.drawing.kind == LEVEL:
            level = round(line.values[0], 2 if line.values[0] >= 1 else 4)
            menu.addAction(f"New alert at {price(level)}…", lambda: self.propose_alert(level))
        menu.addAction("Delete", self._chart.tools.delete)
        menu.popup(where)

    def propose_alert(self, level: float) -> None:
        """Public: Alerts' form on a close beyond ``level``, on the far side
        of the last stored close. You add the reason and set it there."""
        if self._run is not None:
            last = (self._run.quoted or self._run.bars).close[-1]
            self._shell.navigate("Alerts").propose(self._ticker(), level, bool(level >= last))

    # ---------------------------------------------------------- in words
    def _say_error(self, text: str) -> None:
        self._error = text
        self._describe()

    def _describe(self) -> None:
        """The line under the chart for the view shown, after every zoom: an
        error, then a split, which makes the prices themselves mislead, then
        what's drawn, then the rest. A narrow window cuts its end, and
        pointing at it shows it whole."""
        parts = [self._error] if self._error else []
        if self._run is not None:
            first, last = self._chart.view
            parts += [*self._splits(first, last), *self._drawn(first, last),
                      *self._facts(first, last)]
        role = "statusError" if self._error else "muted"
        if role != self._facts_line.property("role"):       # styling again costs a zoom step
            set_state(self._facts_line, "role", role)
        self._facts_line.set_full_text(" · ".join(parts) or " ")

    def _drawn(self, first: int, last: int) -> list[str]:
        """What slots ``first`` to ``last`` are."""
        run, bars = self._run, self._run.bars
        parts = [f"{bars.symbol} · {bars.source.upper()} · {bars.basis}{run.basis_note}",
                 f"{bars.days[first]:%b %d, %Y} – {bars.days[last]:%b %d, %Y}"]
        if not bars.closes_only and self._chart.unit != DAY:
            parts.append(f"{self._chart.unit}ly candles")
        base = self._chart.base
        if self._percent.isChecked() and base is not None:
            dividends = "left out" if run.summary.basis is PriceBasis.TRADED else "counted"
            parts.append(f"% from {'the first close, ' if base.in_view else ''}{base.close:,.2f} "
                         f"on {base.day:%b %d, %Y}, dividends {dividends}")
        return [*parts, *self._next_results(), "stored daily bars, not live"]

    def _next_results(self) -> list[str]:
        """The next results day, typed on Earnings or estimated."""
        coming = self._found.next_release
        if coming is None or RESULTS not in self._kinds():
            return []
        day = f"{coming.day:%b %d}"
        return [f"next results about {day} (an estimate)" if coming.estimated
                else f"next results {day}, {coming.label}"]

    def _splits(self, first: int, last: int) -> list[str]:
        return [f"split-sized gap {text}: averages across it mislead"
                for slot, text in self._run.bars.splits if first <= slot <= last]

    def _facts(self, first: int, last: int) -> list[str]:
        """What else to know about slots ``first`` to ``last``, worst first."""
        run, bars = self._run, self._run.bars
        facts = []
        stored = int(np.count_nonzero((bars.slot >= first) & (bars.slot <= last)))
        missing = last - first + 1 - stored
        if missing:
            facts.append(f"{missing:,} trading day{'s' if missing > 1 else ''} with no stored bar")
        if bars.closes_only:
            facts.append("closes only, so a line")
        elif bars.only_close.any():
            facts.append(f"{int(bars.only_close.sum()):,} bars have only a close, drawn as dashes")
        needs = [(a.name, a.n) for _i, a, _values in run.averages]
        needs += [(name, n) for control, name, n in (
            (self._bands, f"Bollinger {BOLLINGER_N}", BOLLINGER_N),
            (self._rsi, f"RSI {RSI_N}", RSI_N + 1),
            (self._macd, "MACD", MACD_SLOW)) if control.isChecked()]
        for name, n in needs:
            if len(bars.slot) < n:
                facts.append(f"{name} needs {n} bars; {len(bars.slot):,} stored")
            elif bars.slot[n - 1] > first:
                facts.append(f"{name} from {bars.days[bars.slot[n - 1]]:%b %d, %Y}")
        return facts + self._not_marked(first, last)

    def _not_marked(self, first: int, last: int) -> list[str]:
        """Your trades that have no mark, and a level that may be off."""
        marks, days, kinds, facts = self._found, self._run.bars.days, self._kinds(), []
        if TRADES in kinds:
            options = sum(days[first].date() <= day <= days[last].date() for day in marks.options)
            if options:
                facts.append(f"{options:,} option trade{'s' if options > 1 else ''} not drawn")
            if marks.unplaced:
                n = marks.unplaced
                facts.append(f"{n:,} trade{'s' if n > 1 else ''} on a day with no stored bar, "
                             "not drawn")
        if marks.unscaled and (ALERTS in kinds and marks.alerts
                               or TRADES in kinds and any(m.verb for m in marks.marks)):
            facts.append("your levels are as traded, on adjusted candles: no traded prices "
                         "stored to scale them by")
        if self._drawings and self._surface is not None and self._surface.unscaled:
            facts.append("your lines sit on the adjusted prices: no traded ones stored")
        if n := self._chart.tools.unplaced:
            facts.append(f"{n:,} of your lines not drawn: {'their' if n > 1 else 'its'} days "
                         "aren't stored here")
        return facts

    # -------------------------------------------------------------- errors
    def _on_failed(self, exc: Exception) -> None:
        self._show_empty("Couldn't draw the chart", str(exc))
        _logger.error("chart failed: %s", exc)

    def _on_error(self, exc: Exception) -> None:
        self._show_empty("Couldn't read the local store", str(exc))

    def _show_empty(self, title: str, body: str) -> None:
        self._run, self._found, self._error = None, ChartMarks(), ""
        self._drawings, self._surface, self._undo = {}, None, []
        self._say_missing()
        self._empty.set_text(title, body)
        self._stack.setCurrentWidget(self._empty)
        self._chart.clear()
        self._describe()


def _slots_of(run: _Run) -> tuple:
    """What a slot number means in ``run``: the series, and its first day."""
    s = run.summary
    return s.symbol, s.source, s.basis, run.bars.days[0]


def _saved_averages(saved: dict) -> list[tuple[str, int]]:
    """The averages saved, or the defaults where a saved one isn't valid."""
    kept = saved.get("averages")
    kept = kept if isinstance(kept, list) else []
    out = []
    for i, default in enumerate(DEFAULT_AVERAGES):
        try:
            kind, n = kept[i][0], int(kept[i][1])
        except (IndexError, KeyError, TypeError, ValueError):
            out.append(default)
            continue
        out.append((kind, n) if kind in (_OFF, *AVERAGES) and MIN_LENGTH <= n <= MAX_LENGTH
                   else default)
    return out
