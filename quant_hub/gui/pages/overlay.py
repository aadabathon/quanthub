"""Overlay (HMS): up to eight stored prices on one chart (M1).

Godel Terminal's HMS. The math is ``data/overlay.py`` and the reading
``services/overlay.py``. This page chooses the inputs and draws the result,
so the chart, its readout and the table describe one overlay.

- **Change %** draws each series' total return from the base date, on
  adjusted closes (decision 3 of ``docs/godel-priority-2-plan.md``, D38).
- **Value** draws the prices as quoted, on a log scale by default, since
  prices differ by orders of magnitude.
- **The readout** shows each series' change and its price at the hovered
  date, in both views.
- **Colors follow the picker's slot,** not the order of the series chosen,
  so clearing one never repaints the others (``theme.PALETTE.categorical``,
  checked for eight lines).

Data: stored series only, so the page renders the same with IBKR
connected or not, and it says "stored · not live". Threading: the series
list and each overlay are TaskRunner jobs. Each overlay carries a token,
and a result whose token was superseded is dropped.
"""

from __future__ import annotations

import logging
import math

from PySide6.QtWidgets import QStackedWidget

from quant_hub.data.overlay import MAX_SERIES, WINDOWS, Overlay
from quant_hub.gui.charts import Panel, Series, StackedTimeSeries
from quant_hub.gui.components import (
    Card,
    CardGrid,
    DataTable,
    EmptyState,
    MenuButton,
    Note,
    PageHeader,
    SegmentedControl,
    SelectField,
    button,
    form_grid,
)
from quant_hub.gui.pages.base import ScrollPage, saved_grid
from quant_hub.gui.pages.ratio import stored_key
from quant_hub.gui.theme import PALETTE, SIDE_PANEL_WIDTH, SPACE_L, SPACE_M
from quant_hub.services.overlay import OverlayRequest, OverlayResult, OverlayService
from quant_hub.services.regression import SeriesChoice
from quant_hub.storage.state_store import ViewStateStore
from quant_hub.tasks import TaskRunner

_logger = logging.getLogger(__name__)

_STATE_KEY = "overlay"
_NONE = "—"
CHANGE, VALUE = "Change %", "Value"
METRICS = (CHANGE, VALUE)
# The side panel's inner width (as on the Return histogram), so its cards
# stay within SIDE_PANEL_WIDTH and the grid keeps them beside the chart.
_INNER = SIDE_PANEL_WIDTH - 2 * SPACE_L - 6
_FULL = _INNER
_HALF = (_INNER - SPACE_M) // 2
_ROW = 30
# A base date this close to the window's start needs no explanation (a
# weekend or a holiday between them).
_NEAR_DAYS = 7
COLUMNS = [("", "left"), ("Series", "left"), ("Change", "right"), ("Ann. vol", "right"),
           ("Max drawdown", "right"), ("Last price", "right"), ("Stored from", "left"),
           ("Through", "left"), ("Note", "left")]
_READING = (
    "Every line starts at zero on the base date: the last date all the series have on "
    "or before the window's start, so “1M” is the month's move. A series stored from "
    "later moves the base to its start. Changes, volatility and drawdown use adjusted "
    "closes, so they're total returns; Value shows the prices as quoted. Each line is "
    "drawn through its own dates, and nothing is filled: where a series has no value, "
    "the readout shows —.")


def _pct(value: float, signed: bool = True) -> str:
    if not math.isfinite(value):
        return "—"
    return f"{value:+.2%}" if signed else f"{value:.2%}"


def _why(ov: Overlay) -> str:
    """Why the base date isn't at the window's start, or "": a series
    stored from later, or a date every series has only well before it (a
    monthly series has one a month)."""
    late = [line.key for line in ov.lines if line.starts_late]
    if late:
        return f" ({', '.join(late)} stored from then)"
    if ov.start is not None and (ov.start - ov.base).days > _NEAR_DAYS:
        return (f" ({(ov.start - ov.base).days} days before the window's start: the last "
                f"date all the series have)")
    return ""


class OverlayPage(ScrollPage):
    def __init__(self, service: OverlayService, tasks: TaskRunner,
                 state_store: ViewStateStore) -> None:
        super().__init__()
        self._service = service
        self._tasks = tasks
        self._state_store = state_store
        saved = state_store.load(_STATE_KEY)
        self._saved = saved
        self._choices: dict[str, SeriesChoice] = {}
        self._listed = False
        self._result: OverlayResult | None = None
        self._slots: dict[str, int] = {}     # key -> its picker slot, for its color
        self._token = 0
        self._pending_tickers: list[str] | None = None
        self._metric = saved.get("metric") if saved.get("metric") in METRICS else CHANGE
        self._log = bool(saved.get("log", True))

        self._header = PageHeader(
            "Overlay", "HMS: up to eight stored prices on one chart, each from the same date")
        self.body.addWidget(self._header)

        grid = CardGrid()
        grid.add_column([("chart", self._build_chart(), 16),
                         ("table", self._build_table(), None)], x=0, w=9)
        grid.add_column([("inputs", self._build_inputs(saved), None),
                         ("reading", self._build_reading(), None)],
                        x=9, w=3, min_width=SIDE_PANEL_WIDTH)
        self._grid = saved_grid(grid, state_store, f"{_STATE_KEY}.cards")
        self.body.addWidget(grid, 1)

    # ------------------------------------------------------------- building
    def _build_chart(self) -> Card:
        self._chart_card = Card("Overlay", "")
        self._metrics = SegmentedControl(list(METRICS), self._metric)
        self._metrics.changed.connect(self._on_metric)
        self._chart_card.add_action(self._metrics)
        self._log_button = button("Log scale", "segment")
        self._log_button.setCheckable(True)
        self._log_button.setChecked(self._log)
        self._log_button.toggled.connect(self._on_log)
        self._chart_card.add_action(self._log_button)
        self._stack = QStackedWidget()
        self._chart = StackedTimeSeries(readout_columns=4)
        self._empty = EmptyState("mdi6.chart-multiline", "No overlay yet",
                                 "Pick stored series on the right.")
        self._stack.addWidget(self._chart)
        self._stack.addWidget(self._empty)
        self._stack.setCurrentWidget(self._empty)
        self._stack.setMinimumHeight(320)
        self._chart_card.body.addWidget(self._stack, 1)
        return self._chart_card

    def _build_table(self) -> Card:
        self._table_card = Card("Over the window", "On adjusted closes: total return, "
                                                   "volatility and drawdown")
        self._table = DataTable(COLUMNS, row_height=_ROW)
        self._table.balance_columns()
        self._table.setMinimumHeight(MAX_SERIES * _ROW + 40)
        self._table_card.body.addWidget(self._table)
        return self._table_card

    def _build_inputs(self, saved: dict) -> Card:
        card = Card("Inputs", "Stored daily closes and series · not live")
        card.add_action(MenuButton([("Refresh series", self.refresh)]))
        self._pickers = [SelectField(f"Series {i + 1}", [_NONE], None, _HALF)
                         for i in range(MAX_SERIES)]
        window = saved.get("window")
        self._window = SelectField("Window", list(WINDOWS),
                                   window if window in WINDOWS else "1Y", _HALF)
        card.body.addLayout(form_grid([*self._pickers, self._window], 2))
        for field in (*self._pickers, self._window):
            field.select.current_changed.connect(lambda _v: self._run())
        return card

    def _build_reading(self) -> Card:
        card = Card("How it's measured")
        note = Note("ph.info", "info", width=SIDE_PANEL_WIDTH - 2 * SPACE_L, reading=True)
        note.set_text(_READING)
        card.body.addWidget(note)
        return card

    # ---------------------------------------------------------- lifecycle
    def on_show(self) -> None:
        if not self._listed:
            self.refresh()

    def on_hide(self) -> None:
        self._state_store.save(_STATE_KEY, {
            "series": [p.current() for p in self._pickers], "window": self._window.current(),
            "metric": self._metric, "log": self._log,
        })

    def refresh(self) -> None:
        """Re-read the list of stored prices, then overlay the chosen ones."""
        self._tasks.submit(self._service.choices, on_done=self._on_choices,
                           on_error=self._on_error)

    def select_series(self, keys: list[str]) -> None:
        """Public: overlay ``keys`` (picker keys), in slots 1, 2, …"""
        self._pick(keys)
        self._run()

    def _pick(self, keys: list[str]) -> None:
        for i, picker in enumerate(self._pickers):
            key = keys[i] if i < len(keys) and keys[i] in self._choices else _NONE
            picker.select.blockSignals(True)
            picker.select.set_current(key)
            picker.select.blockSignals(False)

    def select_tickers(self, tickers: list[str]) -> None:
        """Public: overlay ``tickers``' stored daily bars, up to eight, in
        order (Description's "Overlay all", X, D171). A ticker with none
        stored is left out and named. Applied once the series are listed,
        and listed again each time: bars may have been synced since."""
        self._pending_tickers = list(tickers)
        if self._listed:                     # else the first listing is under way
            self.refresh()

    def _apply_tickers(self) -> None:
        tickers, self._pending_tickers = self._pending_tickers or [], None
        found = {t: stored_key(self._choices, t) for t in tickers}
        keys = [k for k in found.values() if k is not None][:MAX_SERIES]
        missing = [t for t, k in found.items() if k is None]
        self._pick(keys)
        self._run("not stored, so left out: " + ", ".join(missing)
                  + " (sync their daily bars on the Regression page)" if missing else "")

    @property
    def result(self) -> OverlayResult | None:
        return self._result

    # ------------------------------------------------------------- choices
    def _on_choices(self, choices: list[SeriesChoice]) -> None:
        first = not self._listed
        self._listed = True
        self._choices = {c.key: c for c in choices}
        keys = list(self._choices)
        if not keys:
            self._show_empty("Nothing stored yet",
                             "Sync daily bars on the Regression page (Massive or IBKR), or "
                             "import a CSV on the Dashboard.")
            return
        current = (list(self._saved.get("series") or []) if first
                   else [p.current() for p in self._pickers])
        if first and not any(k in self._choices for k in current):
            current = self._defaults(keys)
        for i, picker in enumerate(self._pickers):
            key = current[i] if i < len(current) else _NONE
            picker.select.set_items([_NONE, *keys], key if key in self._choices else _NONE)
        if self._pending_tickers is not None:
            self._apply_tickers()
            return
        self._run()

    def _defaults(self, keys: list[str]) -> list[str]:
        """SPY, then the first other stored bar series."""
        bars = [k for k in keys if self._choices[k].kind == "bars"]
        spy = [k for k in bars if k.split(" · ")[0] == "SPY"]
        first = spy[0] if spy else (bars or keys)[0]
        other = next((k for k in bars if k != first), None)
        return [first] if other is None else [first, other]

    # ----------------------------------------------------------------- run
    def _run(self, left_out: str = "") -> None:
        """Overlay the chosen series. ``left_out`` names the tickers "Overlay
        all" couldn't find stored, for this overlay's status only."""
        if not self._choices:
            return
        chosen = [(i, p.current()) for i, p in enumerate(self._pickers)
                  if p.current() in self._choices]
        keys = [k for _i, k in chosen]
        if not keys:
            self._show_empty("No series chosen", "Pick up to eight stored series on the right.")
            self._header.set_status(left_out[:1].upper() + left_out[1:], error=bool(left_out))
            return
        if len(set(keys)) != len(keys):
            self._header.set_status("Each series can be chosen once.", error=True)
            return
        slots = {k: i for i, k in chosen}
        request = OverlayRequest(tuple(keys), self._window.current())
        self._token += 1
        token = self._token
        self._header.set_status(f"Reading {len(keys)} series…")
        self._tasks.submit(lambda: self._service.run(request),
                           on_done=lambda r: self._on_done(token, r, slots, left_out),
                           on_error=lambda exc: self._on_failed(token, exc))

    def _on_done(self, token: int, result: OverlayResult, slots: dict[str, int],
                 left_out: str) -> None:
        if token != self._token:
            return   # superseded by a newer choice
        self._result, self._slots = result, slots
        ov = result.overlay
        self._header.set_status(
            f"{len(ov.lines)} series · {ov.base:%b %d, %Y} – {ov.end:%b %d, %Y}"
            + (f" · {left_out}" if left_out else ""))
        self._render_chart()
        self._render_table()
        self._stack.setCurrentWidget(self._chart)

    def _on_failed(self, token: int, exc: Exception) -> None:
        if token != self._token:
            return
        self._show_empty("Couldn't overlay these series", str(exc))
        self._header.set_status(str(exc), error=True)
        _logger.error("overlay failed: %s", exc)

    def _on_error(self, exc: Exception) -> None:
        self._show_empty("Couldn't read the local store", str(exc))
        self._header.set_status(str(exc), error=True)

    def _show_empty(self, title: str, body: str) -> None:
        self._result = None
        self._empty.set_text(title, body)
        self._stack.setCurrentWidget(self._empty)
        self._chart.clear()
        self._table.set_rows([])

    # -------------------------------------------------------------- render
    def _on_metric(self, metric: str) -> None:
        self._metric = metric
        self._render_chart()

    def _on_log(self, checked: bool) -> None:
        self._log = checked
        self._render_chart()

    def _color(self, key: str) -> str:
        return PALETTE.categorical[self._slots.get(key, 0)]

    def _render_chart(self) -> None:
        self._log_button.setVisible(self._metric == VALUE)   # Change % is linear
        if self._result is None:
            return
        ov = self._result.overlay
        changes, values = ov.changes(), ov.values()
        change = self._metric == CHANGE
        lines = []
        for line in ov.lines:
            c = changes[line.key].to_numpy(dtype=float)
            v = values[line.key].to_numpy(dtype=float)
            lines.append(Series(line.key, c if change else v, self._color(line.key), 1.6,
                                fmt="{:+.2%}" if change else "{:,.2f}", bridge=True,
                                detail=v if change else c,
                                detail_fmt="{:,.2f}" if change else "{:+.2%}"))
        base = f"{ov.base:%b %d, %Y}{_why(ov)}"
        if change:
            title = f"Change since {ov.base:%b %d, %Y}, adjusted closes (total return)"
            self._chart_card.set_subtitle(
                f"Every line from zero on {base} · the readout shows the change and the "
                f"price · stored, not live")
        else:
            title = "Traded prices" + (", log scale" if self._log else "")
            self._chart_card.set_subtitle(
                f"The prices as quoted, from {base} · the readout shows the price and the "
                f"change · stored, not live")
        self._chart.set_panels(ov.dates, [Panel(
            title, lines, axis="percent" if change else "price", zero_line=change,
            log_scale=not change and self._log)])

    def _render_table(self) -> None:
        result = self._result
        ov = result.overlay
        facts = {f.key: f for f in result.facts}
        rows = []
        for line in ov.lines:
            notes = [facts[line.key].note] if facts[line.key].note else []
            if line.starts_late:
                notes.append("stored from later: the base date is its start")
            if line.last < ov.end:
                notes.append("no later values stored")
            rows.append([
                ("━━", self._color(line.key)),
                line.key,
                _pct(line.total_change),
                _pct(line.volatility, signed=False),
                _pct(line.max_drawdown),
                f"{line.last_value:,.2f}" if math.isfinite(line.last_value) else "—",
                f"{line.first:%b %d, %Y}",
                f"{line.last:%b %d, %Y}",
                ("; ".join(notes), PALETTE.text_secondary),
            ])
        self._table.set_rows(rows)
