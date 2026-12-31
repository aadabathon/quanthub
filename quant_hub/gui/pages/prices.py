"""Prices (HP, HCP): one stored security's daily bars as a table (P1).

Godel Terminal's HP and HCP, as one page (decision 11 of
``docs/godel-priority-2-plan.md``): HCP's columns hold HP's. The table and
its summary are ``data/price_table.py``. This page chooses the inputs and
formats the result, so the table, the summary and the exports always
describe the same rows.

Data: stored daily bars only, read through ``services.workstation`` as the
Return histogram reads them. So the page renders the same with IBKR
connected or not, and it says "stored daily bars · not live". It opens on
traded prices, since a table of levels wants the prices as quoted (D38),
with adjusted one click away. A series stored only on the other basis
falls back to it, and the table's subtitle says so.

Threading: the series list, each table and each export are TaskRunner
jobs. Settings can change faster than a table builds, so each build
carries a token, and a result whose token was superseded is dropped.

Each visit reads the bars again: one stored again with a corrected close
changes neither the series' dates nor its number of bars, so its summary
can't say that nothing changed. A table equal to the one shown is left alone.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QStackedWidget

from quant_hub.data.price_table import (
    PERIOD_HIGH,
    PERIOD_LOW,
    WINDOWS,
    PriceRow,
    PriceTable,
    RowKind,
    price_table,
    write_csv,
    write_json,
)
from quant_hub.gui.components import (
    Card,
    CardGrid,
    Cell,
    DataTable,
    EmptyState,
    Field,
    MenuButton,
    MetricTile,
    Note,
    PageHeader,
    SelectField,
    button,
    form_grid,
    metric_row,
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
from quant_hub.gui.theme import PALETTE, SIDE_PANEL_WIDTH, SPACE_L, SPACE_M

# The series summary is the shape WorkstationService takes and returns; the
# GUI may not import the bar store itself (tests/test_layering.py).
from quant_hub.services.workstation import StoredSeriesSummary, WorkstationService
from quant_hub.storage.state_store import ViewStateStore
from quant_hub.tasks import TaskRunner

_logger = logging.getLogger(__name__)

_STATE_KEY = "prices"
_DAILY = "1 day"
_DATES = "Dates"
WINDOW_CHOICES = [*WINDOWS, _DATES]
COLUMNS = [("Date", "left"), ("Open", "right"), ("High", "right"), ("Low", "right"),
           ("Close", "right"), ("Volume", "right"), ("Change", "right"),
           ("Change %", "right"), ("Note", "left")]
# The side panel's inner width (as on the Return histogram), so its cards
# stay within SIDE_PANEL_WIDTH and the grid keeps them beside the table.
_INNER = SIDE_PANEL_WIDTH - 2 * SPACE_L - 6
_FULL = _INNER
_HALF = (_INNER - SPACE_M) // 2
_READING = (
    "Gray rows are NYSE holidays. A “missing” row is a trading day with no stored "
    "bar: a gap in the store, shown and not filled. After one, the change runs from "
    "the last stored close, and the note says how many days it spans. On traded "
    "prices a split day's change is the split, and the note names the gap. The "
    "summary's change runs from the close before the window, so the rows' changes "
    "add up to it.")


def price_text(value: float) -> str:
    """A price: two decimals, or four under $1; "" for none."""
    if not math.isfinite(value):
        return ""
    return f"{value:,.2f}" if abs(value) >= 1 else f"{value:.4f}"


def change_text(value: float, close: float) -> str:
    """A signed change, with as many decimals as its close."""
    if not math.isfinite(value):
        return ""
    return f"{value:+,.2f}" if abs(close) >= 1 else f"{value:+.4f}"


def volume_text(value: float) -> str:
    """Volume in K, M or B, as Godel shows it; "" for none."""
    if not math.isfinite(value):
        return ""
    for size, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(value) >= size:
            return f"{value / size:,.2f}{suffix}"
    return f"{value:,.0f}"


def _tone(value: float) -> str | None:
    if not math.isfinite(value) or value == 0:
        return None
    return PALETTE.good if value > 0 else PALETTE.critical


def row_cells(row: PriceRow) -> list[Cell]:
    """One table row: every cell, with its ink where it has one."""
    day = f"{row.day:%a %b %d, %Y}"
    blanks: list[Cell] = [""] * (len(COLUMNS) - 2)
    if row.kind is RowKind.HOLIDAY:
        return [(day, PALETTE.muted), *blanks, (f"NYSE closed: {row.note}", PALETTE.muted)]
    if row.kind is RowKind.MISSING:
        return [(day, PALETTE.warning), *blanks, ("missing: no stored bar", PALETTE.warning)]
    tone = _tone(row.change)
    marks = row.note.split("; ") if row.note else []
    high, low = price_text(row.high), price_text(row.low)
    change = change_text(row.change, row.close)
    pct = f"{row.change_pct:+.2%}" if math.isfinite(row.change_pct) else ""
    flagged = any(m.startswith(("change spans", "stored on a closed day", "split-sized"))
                  for m in marks)
    return [
        day,
        price_text(row.open),
        (high, PALETTE.good) if PERIOD_HIGH in marks else high,
        (low, PALETTE.critical) if PERIOD_LOW in marks else low,
        price_text(row.close),
        volume_text(row.volume),
        (change, tone) if tone else change,
        (pct, tone) if tone else pct,
        (row.note, PALETTE.warning if flagged else PALETTE.text_secondary),
    ]


@dataclass(frozen=True)
class _Run:
    """One table and what it was built from."""

    table: PriceTable
    summary: StoredSeriesSummary
    basis_note: str        # "" or why the basis differs from the one chosen


def _same_rows(a: PriceTable, b: PriceTable) -> bool:
    """Whether two tables hold the same rows. A NaN (a holiday's prices, a
    source without volume) never equals itself, so two of them count as equal."""
    return len(a.rows) == len(b.rows) and all(
        x == y or (x != x and y != y)
        for p, q in zip(a.rows, b.rows, strict=True)
        for x, y in zip(vars(p).values(), vars(q).values(), strict=True))


def _same_run(a: _Run, b: _Run) -> bool:
    """Whether ``b`` would draw what ``a`` drew."""
    return (a.summary == b.summary and a.basis_note == b.basis_note
            and a.table.window == b.table.window and a.table.summary == b.table.summary
            and _same_rows(a.table, b.table))


class PricesPage(ScrollPage):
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
        self._pending: str | None = None     # select_series before the list (DES)
        self._run: _Run | None = None
        self._read: StoredSeriesSummary | None = None    # the series last asked for
        self._reading = False                # the header says "Reading…"
        self._token = 0

        self._header = PageHeader(
            "Prices", "HP · HCP: a stored security's daily bars and each day's change, "
                      "on the NYSE calendar")
        self.body.addWidget(self._header)

        grid = CardGrid()
        grid.add_column([("summary", self._build_summary(), None),
                         ("table", self._build_table(), 20)], x=0, w=9)
        grid.add_column([("inputs", self._build_inputs(saved), None),
                         ("reading", self._build_reading(), None)],
                        x=9, w=3, min_width=SIDE_PANEL_WIDTH)
        self._grid = saved_grid(grid, state_store, f"{_STATE_KEY}.cards")
        self.body.addWidget(grid, 1)

    # ------------------------------------------------------------- building
    def _build_summary(self) -> Card:
        card = Card("Summary", "Over the window's bars")
        self._change = MetricTile("Change")
        self._high = MetricTile("High")
        self._low = MetricTile("Low")
        self._mean = MetricTile("Mean close")
        self._bars = MetricTile("Bars")
        card.body.addLayout(metric_row([self._change, self._high, self._low, self._mean,
                                        self._bars]))
        return card

    def _build_table(self) -> Card:
        self._table_card = Card("Daily bars", "")
        self._table_card.add_action(button("Open in Chart", icon_name="mdi6.chart-waterfall",
                                           on_click=self.open_chart))
        self._stack = QStackedWidget()
        self._grid_table = DataTable(COLUMNS, row_height=30)
        self._grid_table.balance_columns()
        self._empty = EmptyState("ph.table", "No table yet", "Pick a stored series on the right.")
        self._stack.addWidget(self._grid_table)
        self._stack.addWidget(self._empty)
        self._stack.setCurrentWidget(self._empty)
        self._stack.setMinimumHeight(320)
        self._table_card.body.addWidget(self._stack, 1)
        return self._table_card

    def _build_inputs(self, saved: dict) -> Card:
        card = Card("Inputs", "Stored daily bars · not live")
        card.add_action(MenuButton([("Refresh series", self.refresh)]))
        self._series_field = SelectField("Series", [], None, _FULL)
        basis = saved.get("basis")
        self._basis = SelectField("Prices", list(LEVEL_BASES),
                                  basis if basis in LEVEL_BASES else "Traded", _HALF)
        self._basis.setToolTip("Traded: the prices as quoted. Adjusted: for splits and "
                               "dividends, so the changes are total returns.")
        window = saved.get("window")
        self._window = SelectField("Window", WINDOW_CHOICES,
                                   window if window in WINDOW_CHOICES else "3M", _HALF)
        self._from = Field("From", saved.get("from", ""), _HALF, placeholder="YYYY-MM-DD")
        self._to = Field("To", saved.get("to", ""), _HALF, placeholder="YYYY-MM-DD")
        card.body.addWidget(self._series_field)
        card.body.addLayout(form_grid([self._basis, self._window, self._from, self._to], 2))
        row = QHBoxLayout()
        row.setSpacing(SPACE_M)
        row.addWidget(button("Export CSV…", icon_name="ph.download-simple",
                             on_click=lambda: self._export_dialog("csv")))
        row.addWidget(button("Export JSON…", icon_name="ph.download-simple",
                             on_click=lambda: self._export_dialog("json")))
        row.addStretch(1)
        card.body.addLayout(row)
        for field in (self._series_field, self._basis):
            field.select.current_changed.connect(lambda _v: self._build())
        self._window.select.current_changed.connect(lambda _v: self._on_window())
        self._from.committed.connect(self._build)
        self._to.committed.connect(self._build)
        self._sync_dates()
        return card

    def _build_reading(self) -> Card:
        card = Card("Reading the table")
        note = Note("ph.info", "info", width=SIDE_PANEL_WIDTH - 2 * SPACE_L, reading=True)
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
            "window": self._window.current(), "from": self._from.text(), "to": self._to.text(),
        })

    def refresh(self) -> None:
        """Re-read the store's list of daily series, then build the table."""
        self._read = None
        self._relist()

    def _relist(self) -> None:
        """List the stored series again, and read the chosen one again: another
        page or the daily run may have synced bars since. Its summary's dates
        bound the read, so an old one hides new days."""
        self._listing += 1
        asked = self._listing

        def done(summaries: list[StoredSeriesSummary]) -> None:
            if asked == self._listing:       # else a newer one answers, a pending series too
                self._on_series(summaries)

        self._tasks.submit(lambda: self._workstation.stored_series(_DAILY),
                           on_done=done, on_error=self._on_error)

    def select_series(self, key: str, basis: str | None = None) -> None:
        """Public: show ``key``, a picker key or a plain symbol, on ``basis``
        ("Traded" or "Adjusted") when given. Before the stored series are
        listed, it waits for them (the Description page's shortcut, DES).
        Either way they're listed again: its bars may have been synced since
        (D176)."""
        moved = basis in LEVEL_BASES and basis != self._basis.current()
        if moved:                            # without a build of its own
            self._basis.select.set_items(list(LEVEL_BASES), basis)
        wanted = match_series(self._series, key)
        self._pending = key if wanted is None else None
        if wanted is not None and (moved or wanted != self._series_field.current()):
            self._series_field.select.set_items(list(self._series), wanted)
            self._build()
        if self._listed:                     # else the first listing is under way
            self._relist()

    def open_chart(self) -> None:
        """Public: the Chart page on this series and basis."""
        if self._series_field.current() in self._series:
            self._shell.navigate("Chart").select_series(self._series_field.current(),
                                                        self._basis.current())

    @property
    def table(self) -> PriceTable | None:
        """The table shown, or None."""
        return None if self._run is None else self._run.table

    # -------------------------------------------------------------- series
    def _on_series(self, summaries: list[StoredSeriesSummary]) -> None:
        self._listed = True
        self._series = series = keyed_series(summaries)
        keys = list(series)
        pending, self._pending = self._pending, None
        wanted = match_series(self._series, pending) if pending else None
        current = wanted or self._series_field.current() or self._saved.get("series")
        self._series_field.select.set_items(keys, current if current in series else None)
        if not keys:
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
        summary, _note = self._summary()
        # The same summary doesn't mean the same bars, so they're read either
        # way; the header says so only when there's another series to show.
        self._build(quiet=summary == self._read)

    def _summary(self) -> tuple[StoredSeriesSummary, str]:
        """The chosen series on the chosen basis, or on the one stored."""
        return on_basis(self._series[self._series_field.current()],
                        LEVEL_BASES[self._basis.current()])

    # --------------------------------------------------------------- build
    def _on_window(self) -> None:
        self._sync_dates()
        self._build()

    def _sync_dates(self) -> None:
        dates = self._window.current() == _DATES
        self._from.setEnabled(dates)
        self._to.setEnabled(dates)

    def _window_choice(self) -> str | tuple[date, date]:
        if self._window.current() != _DATES:
            return self._window.current()
        bounds = []
        for field, name in ((self._from, "From"), (self._to, "To")):
            try:
                bounds.append(date.fromisoformat(field.text()))
            except ValueError:
                raise field.fail(f"{name} must be a date, YYYY-MM-DD") from None
        if bounds[0] > bounds[1]:
            raise self._to.fail("To must be on or after From")
        return bounds[0], bounds[1]

    def _build(self, quiet: bool = False) -> None:
        """Read the chosen series and show its table. ``quiet`` leaves the
        header as it is, for a check that what's shown still holds."""
        if not self._series or self._series_field.current() not in self._series:
            return
        try:
            window = self._window_choice()
        except ValueError as exc:
            self._header.set_status(str(exc), error=True)
            self._read = None
            return
        summary, basis_note = self._summary()
        self._read = summary
        self._token += 1
        token = self._token
        if not quiet:
            self._reading = True
            self._header.set_status(f"Reading {summary.symbol}…")

        def work() -> _Run:
            history = self._workstation.history(summary, "ALL")
            return _Run(price_table(history, window), summary, basis_note)

        self._tasks.submit(work, on_done=lambda run: self._on_done(token, run),
                           on_error=lambda exc: self._on_failed(token, exc))

    def _on_done(self, token: int, run: _Run) -> None:
        if token != self._token:
            return   # superseded by a newer choice
        table, s = run.table, run.table.summary
        same = self._run is not None and _same_run(self._run, run)
        if self._reading or not same:
            self._reading = False
            self._header.set_status(
                f"{s.bars:,} bars · {s.first:%b %d, %Y} – {s.last:%b %d, %Y}")
        if self._window.current() != _DATES:
            # Switching to Dates then starts from the range shown.
            self._from.set_text(f"{table.rows[0].day:%Y-%m-%d}")
            self._to.set_text(f"{table.rows[-1].day:%Y-%m-%d}")
        if same:
            return   # what's shown stays, where it was scrolled to
        self._run = run
        gaps = sum("split-sized" in r.note for r in table.rows)
        gap_note = ("" if not gaps else
                    " · a split-sized gap in the window: check it" if gaps == 1 else
                    f" · {gaps} split-sized gaps in the window: check them")
        self._table_card.set_subtitle(
            f"{table.symbol} · {table.source.upper()} · {table.basis} · newest first · "
            f"stored daily bars, not live{run.basis_note}{gap_note}")
        self._render_summary(table)
        self._grid_table.set_rows([row_cells(r) for r in table.newest_first()])
        self._grid_table.scrollToTop()
        self._stack.setCurrentWidget(self._grid_table)

    def _render_summary(self, table: PriceTable) -> None:
        s = table.summary
        tone = "good" if s.change > 0 else "critical" if s.change < 0 else ""
        start = "the first close" if s.from_first else f"{s.base_day:%b %d, %Y}"
        self._change.set_value(f"{s.change_pct:+.2%}", tone,
                               hint=f"{change_text(s.change, s.base)} from {start}")
        self._high.set_value(price_text(s.high), hint=f"{s.high_day:%a %b %d, %Y}")
        self._low.set_value(price_text(s.low), hint=f"{s.low_day:%a %b %d, %Y}")
        self._mean.set_value(price_text(s.mean_close), hint=f"over {s.bars:,} bars")
        holidays = f"{s.holidays:,} holiday{'s' if s.holidays != 1 else ''}"
        self._bars.set_value(f"{s.bars:,}", hint=(f"{s.missing:,} missing · {holidays}"
                                                  if s.missing else holidays))

    def _on_failed(self, token: int, exc: Exception) -> None:
        if token != self._token:
            return
        self._reading = False
        self._show_empty("Couldn't build the table", str(exc))
        self._header.set_status(str(exc), error=True)
        _logger.error("price table failed: %s", exc)

    def _on_error(self, exc: Exception) -> None:
        self._show_empty("Couldn't read the local store", str(exc))
        self._header.set_status(str(exc), error=True)

    def _show_empty(self, title: str, body: str) -> None:
        self._run = None
        self._empty.set_text(title, body)
        self._stack.setCurrentWidget(self._empty)
        self._grid_table.set_rows([])
        for tile in (self._change, self._high, self._low, self._mean, self._bars):
            tile.set_value("—", hint="")

    # -------------------------------------------------------------- export
    def _export_dialog(self, kind: str) -> None:
        if self._run is None:
            self._header.set_status("Pick a series first.", error=True)
            return
        table = self._run.table
        name = f"{table.symbol}_{table.window.replace(' ', '_')}_prices.{kind}"
        filters = "JSON files (*.json)" if kind == "json" else "CSV files (*.csv)"
        path, _filter = QFileDialog.getSaveFileName(
            self, f"Export the prices as {kind.upper()}", str(Path.home() / name), filters)
        if path:
            self.export(Path(path))

    def export(self, path: Path) -> None:
        """Public: write the table shown to ``path``: JSON for a .json path,
        CSV otherwise."""
        if self._run is None:
            self._header.set_status("Pick a series first.", error=True)
            return
        table = self._run.table
        writer = write_json if path.suffix.lower() == ".json" else write_csv
        self._tasks.submit(lambda: writer(table, path),
                           on_done=lambda p: self._header.set_status(f"Exported {p.name}."),
                           on_error=lambda exc: self._header.set_status(
                               f"Couldn't export: {exc}", error=True))
