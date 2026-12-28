"""Chart (G, GP): one stored security's daily candles, with volume, moving
averages, Bollinger bands, RSI and MACD (D183, ``docs/godel-chart-design.md``).

Three modules do the work. ``data/indicators.py`` derives the indicators,
``data/chart_bars.py`` lays the bars on slots and builds the week and month
candles, and ``gui/charts.py``'s ``CandleChart`` draws and moves them. This
page chooses the inputs and says in words what's drawn.

**What a change costs.** Three kinds:
- **A series, a basis or an average** reads the store and computes again, as
  one TaskRunner job. It carries a token, and a result a newer choice has
  replaced is dropped.
- **Bollinger, RSI or MACD on or off** only redraws: all three are always
  computed (4 ms at 5,040 bars), so nothing waits.
- **The window, a zoom, Log or %** moves or relabels what's drawn.

**The view.** Indicators run on the whole stored history, so a short window
has its full 200-day average. A new series, basis or window goes to the
chosen window; turning an indicator on or off keeps the zoom.

Data: stored daily bars only, so the page is the same with IBKR connected
or not. It opens on traded prices (D38): a candle's high and low are levels.
The indicators are descriptions. Nothing is marked as a buy or a sell.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import numpy as np
from PySide6.QtWidgets import (
    QHBoxLayout,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from quant_hub.data.chart_bars import DAY, WINDOWS, ChartBars, chart_bars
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
from quant_hub.gui.candles import CandleChart, CandleLine, CandlePane
from quant_hub.gui.components import (
    Card,
    CardGrid,
    ElidedLabel,
    EmptyState,
    Field,
    MenuButton,
    Note,
    PageHeader,
    SegmentedControl,
    SelectField,
    button,
    label,
)
from quant_hub.gui.pages.base import (
    LEVEL_BASES,
    ScrollPage,
    Shell,
    StoredByBasis,
    keyed_series,
    match_series,
    on_basis,
    saved_grid,
)
from quant_hub.gui.theme import PALETTE, SPACE_M, SPACE_S, SPACE_XS

# The series summary is the shape WorkstationService takes and returns; the
# GUI may not import the bar store itself (tests/test_layering.py).
from quant_hub.services.workstation import StoredSeriesSummary, WorkstationService
from quant_hub.storage.state_store import ViewStateStore
from quant_hub.tasks import TaskRunner

_logger = logging.getLogger(__name__)

_STATE_KEY = "chart"
_DAILY = "1 day"
_OFF = "Off"
#: The three averages the page opens with (decision 1): kind and length.
DEFAULT_AVERAGES = (("SMA", 50), ("SMA", 200), (_OFF, 20))
_AVERAGE_COLORS = tuple(PALETTE.categorical[i] for i in (0, 1, 4))
_RSI_COLOR = PALETTE.categorical[6]
_CHART_ROWS = 19          # the card: its dates show on a 1080 px screen without scrolling
_PRICE_PX, _VOLUME_PX, _PANE_PX = 300, 60, 96     # the least each part needs
_READING_PX = 900         # the reading note's width at 1280 (see _build_reading)
_READING = (
    "The wheel zooms about the pointer, a drag pans, and a double click goes back to the "
    "window. When days are too narrow to draw, each candle is a week, then a month; the "
    "lines stay daily. An empty slot is a trading day with no stored bar. On traded prices "
    "a dividend is a drop on its ex-date, and the indicators count it: choose Adjusted to "
    "leave dividends out of them. The indicators describe the closes. They aren't signals.")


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


def _toggle(text: str, on: bool, tip: str = "") -> QPushButton:
    control = button(text, "segment")
    control.setCheckable(True)
    control.setChecked(on)
    control.setToolTip(tip)
    return control


def _captioned(caption: str, *widgets: QWidget) -> QVBoxLayout:
    """A caption above a row of controls, as ``SelectField`` has its own."""
    column, row = QVBoxLayout(), QHBoxLayout()
    column.setSpacing(SPACE_XS)
    row.setSpacing(SPACE_S)
    column.addWidget(label(caption, "fieldCaption"))
    for widget in widgets:
        row.addWidget(widget)
    column.addLayout(row)
    return column


class ChartPage(ScrollPage):
    def __init__(self, shell: Shell, workstation: WorkstationService, tasks: TaskRunner,
                 state_store: ViewStateStore) -> None:
        super().__init__()
        self._shell = shell
        self._workstation = workstation
        self._tasks = tasks
        self._state_store = state_store
        saved = state_store.load(_STATE_KEY)
        self._saved = saved
        self._series: dict[str, StoredByBasis] = {}     # by picker key
        self._listed, self._listing = False, 0      # the newest listing asked for
        self._pending: str | None = None     # select_series before the list arrives
        self._run: _Run | None = None
        self._read: StoredSeriesSummary | None = None    # the series last asked for
        self._token = 0
        window = saved.get("window")
        self._window = window if window in WINDOWS else "1Y"

        self._header = PageHeader(
            "Chart", "G · GP: a stored security's daily candles, with volume and indicators")
        self.body.addWidget(self._header)
        grid = CardGrid()
        grid.add_column([("chart", self._build_chart(saved), _CHART_ROWS),
                         ("reading", self._build_reading(), None)], x=0, w=12)
        self._grid = saved_grid(grid, state_store, f"{_STATE_KEY}.cards")
        self.body.addWidget(grid, 1)

    # ------------------------------------------------------------- building
    def _build_chart(self, saved: dict) -> Card:
        self._card = Card("Candles", "Stored daily bars · not live")
        self._card.add_action(button("Open in Prices", icon_name="ph.table",
                                     on_click=self.open_prices))
        self._card.add_action(MenuButton([("Refresh series", self.refresh)]))
        self._card.body.addLayout(self._build_inputs(saved))
        self._card.body.addLayout(self._build_indicators(saved))
        # What to know about the bars in view: gaps, splits, late starts. It
        # keeps its line when empty, or a zoom would move the chart under the
        # pointer.
        self._notes = ElidedLabel(" ", "muted")
        self._card.body.addWidget(self._notes)
        self._stack = QStackedWidget()
        self._chart = CandleChart()
        self._chart.view_changed.connect(self._describe)
        self._empty = EmptyState("mdi6.chart-waterfall", "No chart yet",
                                 "Pick a stored series above.")
        self._stack.addWidget(self._chart)
        self._stack.addWidget(self._empty)
        self._stack.setCurrentWidget(self._empty)
        self._card.body.addWidget(self._stack, 1)
        self._size_chart()
        return self._card

    def _build_inputs(self, saved: dict) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(SPACE_M)
        self._series_field = SelectField("Series", [], None, 170)
        basis = saved.get("basis")
        self._basis = SelectField("Prices", list(LEVEL_BASES),
                                  basis if basis in LEVEL_BASES else "Traded", 104)
        self._basis.setToolTip("Traded: the prices as quoted. Adjusted: for splits and "
                               "dividends, so the changes are total returns.")
        self._windows = SegmentedControl(list(WINDOWS), self._window)
        self._windows.changed.connect(self._on_window)
        self._log = _toggle("Log", bool(saved.get("log")),
                            "Equal percentage moves get equal heights")
        self._percent = _toggle("%", bool(saved.get("percent")),
                                "Label the axis with the change since the close before the view")
        for control in (self._log, self._percent):
            control.toggled.connect(lambda _on: self._on_scale())
        for part in (self._series_field, self._basis):
            part.select.current_changed.connect(lambda _v: self._build())
            row.addWidget(part)
        row.addLayout(_captioned("Window", self._windows))
        row.addLayout(_captioned("Price axis", self._log, self._percent))
        row.addStretch(1)
        return row

    def _build_indicators(self, saved: dict) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(SPACE_M)
        self._averages: list[tuple[SelectField, Field]] = []
        for i, (kind, n) in enumerate(_saved_averages(saved)):
            pick = SelectField(f"Average {i + 1}", [_OFF, *AVERAGES], kind, 76)
            bars = Field("Bars", str(n), 52)
            pick.select.current_changed.connect(lambda _v: self._on_averages())
            bars.edit.editingFinished.connect(self._on_averages)
            pair = QHBoxLayout()
            pair.setSpacing(SPACE_XS)
            pair.addWidget(pick)
            pair.addWidget(bars)
            row.addLayout(pair)
            self._averages.append((pick, bars))
        self._applied = self._average_texts()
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
        row.addLayout(_captioned("Indicators", self._bands, self._rsi, self._macd))
        row.addStretch(1)
        return row

    def _build_reading(self) -> Card:
        card = Card("Reading the chart")
        # The page is full width, so the note is sized for its narrowest
        # (AGENTS.md: a wrapped label here would lose its last line).
        note = Note("ph.info", "info", width=_READING_PX, reading=True)
        note.set_text(_READING)
        card.body.addWidget(note)
        return card

    # ---------------------------------------------------------- lifecycle
    def on_show(self) -> None:
        if self._run is None:                # a read that failed is tried again
            self._read = None
        self._relist()

    def on_hide(self) -> None:
        self._state_store.save(_STATE_KEY, {
            "series": self._series_field.current() or self._saved.get("series"),
            "basis": self._basis.current(),
            "window": self._window, "log": self._log.isChecked(),
            "percent": self._percent.isChecked(),
            "averages": [[pick.current(), bars.text()] for pick, bars in self._averages],
            "bollinger": self._bands.isChecked(), "rsi": self._rsi.isChecked(),
            "macd": self._macd.isChecked(),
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
            self._basis.select.set_items(list(LEVEL_BASES), basis)   # no build of its own
        wanted = match_series(self._series, key)
        self._pending = key if wanted is None else None
        if wanted is not None:
            self._series_field.select.set_items(list(self._series), wanted)
            self._build()
        if self._listed:                     # else the first listing is under way
            self._relist()

    def open_prices(self) -> None:
        """Public: the Prices page on this series and basis."""
        if self._series_field.current() in self._series:
            self._shell.navigate("Prices").select_series(self._series_field.current(),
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
        current = wanted or self._series_field.current() or self._saved.get("series")
        self._series_field.select.set_items(list(self._series),
                                            current if current in self._series else None)
        if not self._series:
            self._show_empty("No stored history yet",
                             "Sync daily bars on the Regression page (Massive or IBKR), or "
                             "import a CSV on the Dashboard.")
            return
        if pending and wanted is None:
            self._header.set_status(f"{pending} isn't stored: sync it on the Regression page",
                                    error=True)
            self._read = None                # the next visit draws what the picker says
            if self._run is None:            # never another security in its place
                self._show_empty(f"{pending} isn't stored",
                                 "Sync its daily bars on the Regression page (Massive or IBKR).")
            return                           # what's shown stays
        summary, _note = on_basis(self._series[self._series_field.current()],
                                  LEVEL_BASES[self._basis.current()])
        if summary != self._read:            # else it's what's shown, or being read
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
            self._build(keep_view=True)

    def _on_window(self, window: str) -> None:
        self._window = window
        self._go_to_window()

    def _on_scale(self) -> None:
        if self._run is not None:
            self._chart.set_scale(self._log.isChecked(), self._percent.isChecked())

    def _on_toggle(self) -> None:
        self._size_chart()
        if self._run is not None:
            self._draw()
            self._chart.set_scale(self._log.isChecked(), self._percent.isChecked())

    def _size_chart(self) -> None:
        """The chart's least height: its prices and volume, and each pane on."""
        panes = self._rsi.isChecked() + self._macd.isChecked()
        self._stack.setMinimumHeight(_PRICE_PX + _VOLUME_PX + panes * _PANE_PX)

    # --------------------------------------------------------------- build
    def _build(self, keep_view: bool = False) -> None:
        """Read the chosen series and compute its indicators, off the GUI
        thread; then draw. ``keep_view`` leaves the zoom where it is."""
        if self._series_field.current() not in self._series:
            return
        try:
            averages = self._chosen_averages()
        except ValueError as exc:
            self._header.set_status(str(exc), error=True)
            self._applied = self._read = None    # so a length put right builds
            return
        self._applied = self._average_texts()
        summary, basis_note = on_basis(self._series[self._series_field.current()],
                                       LEVEL_BASES[self._basis.current()])
        self._read = summary
        self._token += 1
        token = self._token
        self._header.set_status(f"Reading {summary.symbol}…")

        def work() -> _Run:
            bars = chart_bars(self._workstation.history(summary, "ALL"))
            closes = bars.close
            return _Run(summary, basis_note, bars,
                        tuple((i, a, AVERAGES[a.kind](closes, a.n)) for i, a in averages),
                        bollinger(closes), rsi(closes), macd(closes))

        self._tasks.submit(work, on_done=lambda run: self._on_done(token, run, keep_view),
                           on_error=lambda exc: self._on_failed(token, exc))

    def _on_done(self, token: int, run: _Run, keep_view: bool) -> None:
        if token != self._token:
            return   # superseded by a newer choice
        # The view is in slots, so it only fits the same series from the same day.
        kept = keep_view and self._run is not None and _slots_of(self._run) == _slots_of(run)
        self._run = run
        self._draw()
        self._stack.setCurrentWidget(self._chart)
        if kept:
            self._on_scale()
        else:
            self._chart.set_scale(self._log.isChecked(), self._percent.isChecked())
            self._go_to_window()
        closes, days = run.bars.close, run.bars.days[run.bars.slot]
        change = f" · {closes[-1] / closes[-2] - 1:+.2%}" if len(closes) > 1 else ""
        self._header.set_status(f"{run.bars.symbol} {closes[-1]:,.2f}{change} · "
                                f"{days[-1]:%b %d, %Y}")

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
        self._chart.set_data(run.bars, lines, band, panes)

    # ---------------------------------------------------------- in words
    def _describe(self) -> None:
        """The subtitle and the notes for the view shown: after every zoom."""
        run = self._run
        if run is None:
            return
        bars, (first, last) = run.bars, self._chart.view
        unit = "" if bars.closes_only or self._chart.unit == DAY else (
            f" · {self._chart.unit}ly candles")
        base = self._chart.base
        percent = ""
        if self._percent.isChecked() and base is not None:
            dividends = "left out" if run.summary.basis is PriceBasis.TRADED else "counted"
            percent = (f" · % from {'the first close, ' if base.in_view else ''}{base.close:,.2f} "
                       f"on {base.day:%b %d, %Y}, dividends {dividends}")
        self._card.set_subtitle(
            f"{bars.symbol} · {bars.source.upper()} · {bars.basis}{run.basis_note} · "
            f"{bars.days[first]:%b %d, %Y} – {bars.days[last]:%b %d, %Y}{unit}{percent} · "
            "stored daily bars, not live")
        self._notes.set_full_text(" · ".join(self._facts(first, last)) or " ")

    def _facts(self, first: int, last: int) -> list[str]:
        """What to know about slots ``first`` to ``last``, worst first."""
        run, bars = self._run, self._run.bars
        facts = [f"split-sized gap {text}: averages across it mislead"
                 for slot, text in bars.splits if first <= slot <= last]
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
        return facts

    # -------------------------------------------------------------- errors
    def _on_failed(self, token: int, exc: Exception) -> None:
        if token != self._token:
            return
        self._show_empty("Couldn't draw the chart", str(exc))
        self._header.set_status(str(exc), error=True)
        _logger.error("chart failed: %s", exc)

    def _on_error(self, exc: Exception) -> None:
        self._show_empty("Couldn't read the local store", str(exc))
        self._header.set_status(str(exc), error=True)

    def _show_empty(self, title: str, body: str) -> None:
        self._run = None
        self._empty.set_text(title, body)
        self._stack.setCurrentWidget(self._empty)
        self._chart.clear()
        self._card.set_subtitle("Stored daily bars · not live")
        self._notes.set_full_text(" ")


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
