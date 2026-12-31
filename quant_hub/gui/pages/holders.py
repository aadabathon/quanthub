"""Holders (HDS): who owns a company, from the SEC's 13F filings (HDSb,
D174; the design is ``docs/godel-holders-design.md``, section 8).

Godel's HDS, on ``services/holders.py`` (HDSa, D172).

- **The quarter's figures** (tiles): holders, the institutional share with
  the sole-discretion share beside it, the quarter's price, and how many
  of last quarter's holders have filed.
- **The holders:** a table, or a treemap of the 100 largest and one
  "Others" tile (D170, answer 10).
  - **The table:** each manager's shares, value, share of shares
    outstanding, change in shares and in percent, and kind (new, added,
    trimmed, unchanged, sold out, not yet filed, reported by another),
    sorted by value. Puts and calls are in columns of their own, shown
    when asked for. A row opens its 13F on EDGAR.
  - **The treemap:** each tile sized by its shares and colored by its
    change (``data/holders.py``, rule 8). A tile opens its 13F.
  - **Kind** filters both.
- **Over the quarters:** holders and the institutional share, a chart and
  a table. A quarter whose own filing window isn't read holds only late
  filings: it's in the table, marked, and not on the chart.
- **The side panel:** the ticker, the quarter, "Fetch holders", "Fetch 8
  quarters" and "Stop", and the caveats as a reading note.

Threading: each read is one TaskRunner job with a token; the fetch is the
chain's (``StepChain``), one window a task. Filtering and drawing are in
memory, on the GUI thread.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from datetime import date

import numpy as np
import pandas as pd
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget

from quant_hub.data.holders import (
    ADDED,
    CHANGE_BIN_LABELS,
    NEW,
    NOT_COMPARED,
    NOT_YET_FILED,
    OTHERS,
    REPORTED_BY_ANOTHER,
    SOLD_OUT,
    TREEMAP_TILES,
    TRIMMED,
    UNCHANGED,
    change_bin,
    map_slice,
)
from quant_hub.gui.charts import (
    Bars,
    DivergingLegend,
    Panel,
    Series,
    StackedTimeSeries,
    Treemap,
    TreemapTile,
)
from quant_hub.gui.components import (
    Card,
    CardGrid,
    DataTable,
    EmptyState,
    Field,
    MetricTile,
    Note,
    PageHeader,
    SegmentedControl,
    SelectField,
    button,
    metric_row,
)
from quant_hub.gui.pages.base import ScrollPage, saved_grid
from quant_hub.gui.pages.description import money_text
from quant_hub.gui.pages.insiders import filing_url
from quant_hub.gui.step_chain import StepChain
from quant_hub.gui.theme import PALETTE, SIDE_PANEL_WIDTH, SPACE_L, SPACE_M, SPACE_S
from quant_hub.services.holders import (
    ROWS,
    CompanyHolders,
    Holder,
    HoldersService,
    QuarterFigures,
    fatal,
)
from quant_hub.storage.state_store import ViewStateStore
from quant_hub.tasks import TaskRunner

_logger = logging.getLogger(__name__)

_STATE_KEY = "holders"
_INNER = SIDE_PANEL_WIDTH - 2 * SPACE_L - 6
_NOTE_WIDTH = SIDE_PANEL_WIDTH - 2 * SPACE_L
_ROW = 28
MANAGER_MIN = 160         # px: the narrowest the manager's name gets, about 22 letters
LATEST = "Latest"
TABLE, MAP = "Table", "Treemap"
ALL, NOW = "All", "Holding now"
KINDS = (ALL, NOW, NEW, ADDED, TRIMMED, UNCHANGED, SOLD_OUT, NOT_YET_FILED, REPORTED_BY_ANOTHER)
SHARES_ONLY, WITH_OPTIONS = "Shares", "With puts and calls"
COLUMNS = [("Manager", "left"), ("Shares", "right"), ("Value", "right"), ("% out", "right"),
           ("Change", "right"), ("Change %", "right"), ("Kind", "left")]
OPTION_COLUMNS = [("Puts", "right"), ("Calls", "right")]
QUARTER_COLUMNS = [("Quarter", "left"), ("Holders", "right"), ("Shares", "right"),
                   ("Institutional", "right"), ("Sole", "right"), ("From", "left")]
UP, DOWN = PALETTE.diverging[7], PALETTE.diverging[1]
_INK = {NEW: UP, ADDED: UP, TRIMMED: DOWN, SOLD_OUT: DOWN}
CAVEATS = (
    "Managers with $100 million or more in 13(f) securities file a 13F within 45 days of each "
    "quarter's end, so a quarter fills in over the next one: \"Filed\" counts last quarter's "
    "holders who have. A holding under shared discretion can be reported by two managers, so "
    "the institutional share can pass 100%; the sole-discretion share beside it undercounts "
    "instead. Puts and calls are kept apart from shares. Value is shares at the quarter's last "
    "close, or at the median filer's price, marked filled in, where no close is stored. Last "
    "quarter's shares are split-adjusted, and a manager that hasn't filed yet isn't counted as "
    "selling.")
_MISSING = "—"


def quarter_label(period: date) -> str:
    """"Q3 2026" for 2026-09-30."""
    return f"Q{(period.month - 1) // 3 + 1} {period.year}"


def pct_text(value: float | None, digits: int = 1) -> str:
    return _MISSING if value is None else f"{value:.{digits}%}"


def change_pct_text(pct: float) -> str:
    """A change in percent: one decimal, two under 1% (an index fund's
    flows), and "<0.01%" below that."""
    if pct == 0:
        return "0.0%"
    if abs(pct) < 0.0001:
        return "+<0.01%" if pct > 0 else "-<0.01%"
    return f"{pct:+.2%}" if abs(pct) < 0.01 else f"{pct:+.1%}"


def change_text(h: Holder) -> tuple[str, str]:
    """The change in shares and in percent, as the table shows them."""
    c = h.change
    if c.kind == NEW:
        return f"+{h.shares:,.0f}", "new"
    if c.delta is None:
        return _MISSING, _MISSING
    if c.kind == UNCHANGED:
        return "0", "0.0%"
    return f"{c.delta:+,.0f}", change_pct_text(c.pct) if c.pct is not None else _MISSING


def short_name(manager: str, limit: int = 20) -> str:
    """A manager's name cut to its first words, at most ``limit`` letters,
    for a treemap tile, which shows a label only when it fits:
    "VANGUARD CAPITAL MANAGEMENT LLC" is "VANGUARD CAPITAL". A trailing
    word of punctuation alone ("&") goes too; the tile's tip has the name."""
    words = [w for w in re.split(r"[\s,]+", manager) if w]
    kept: list[str] = []
    for word in words:
        if kept and len(" ".join([*kept, word])) > limit:
            break
        kept.append(word)
    while len(kept) > 1 and not any(ch.isalnum() for ch in kept[-1]):
        kept.pop()
    return " ".join(kept) or manager


class HoldersPage(ScrollPage):
    def __init__(self, service: HoldersService, tasks: TaskRunner, state_store: ViewStateStore,
                 spacing_scale: float = 1.0) -> None:
        super().__init__()
        self._service = service
        self._tasks = tasks
        self._state_store = state_store
        self._open_url: Callable[[str], object] = lambda url: QDesktopServices.openUrl(QUrl(url))
        saved = state_store.load(_STATE_KEY)
        self._data: CompanyHolders | None = None
        self._shown: list[Holder] = []          # the table's rows, in its order
        self._mode = saved.get("mode") if saved.get("mode") in (TABLE, MAP) else TABLE
        self._token = 0
        self._shown_once = False
        self._chain = StepChain(tasks, fatal, self, spacing_scale)
        self._chain.progress.connect(self._progress_text)
        self._chain.finished.connect(self._on_finished)

        self._header = PageHeader(
            "Holders", "HDS: who owns a company, from managers' 13F filings with the SEC")
        self.body.addWidget(self._header)
        grid = CardGrid()
        grid.add_column([("quarter", self._build_quarter(), None),
                         ("holders", self._build_holders(saved), 24),
                         ("quarters", self._build_quarters(), 16)], x=0, w=9)
        grid.add_column([("company", self._build_company(saved), None),
                         ("caveats", self._build_caveats(), None)],
                        x=9, w=3, min_width=SIDE_PANEL_WIDTH)
        self._grid = saved_grid(grid, state_store, f"{_STATE_KEY}.cards")
        self.body.addWidget(grid, 1)

    # ------------------------------------------------------------- building
    def _build_quarter(self) -> Card:
        self._quarter_card = Card("The quarter", "")
        self._tile_holders = MetricTile("Holders")
        self._tile_share = MetricTile("Institutional share")
        self._tile_price = MetricTile("Price")
        self._tile_filed = MetricTile("Filed")
        self._quarter_card.body.addLayout(metric_row(
            [self._tile_holders, self._tile_share, self._tile_price, self._tile_filed]))
        return self._quarter_card

    def _build_holders(self, saved: dict) -> Card:
        self._holders_card = Card("Holders", "")
        self._modes = SegmentedControl([TABLE, MAP], self._mode)
        self._modes.changed.connect(self._on_mode)
        self._holders_card.add_action(self._modes)
        self._holders_card.add_action(button("Open on EDGAR", icon_name="ph.arrow-square-out",
                                             on_click=self.open_selected))
        controls = QHBoxLayout()
        controls.setSpacing(SPACE_M)
        kind, columns = saved.get("kind"), saved.get("columns")
        self._kind = SelectField("Kind", list(KINDS), kind if kind in KINDS else ALL, 190)
        self._kind.select.current_changed.connect(lambda _k: self._render_holders())
        self._columns = SelectField("Columns", [SHARES_ONLY, WITH_OPTIONS],
                                    columns if columns in (SHARES_ONLY, WITH_OPTIONS)
                                    else SHARES_ONLY, 190)
        self._columns.select.current_changed.connect(lambda _c: self._on_columns())
        controls.addWidget(self._kind)
        controls.addWidget(self._columns)
        controls.addStretch(1)
        self._holders_card.body.addLayout(controls)
        self._holders_stack = QStackedWidget()
        self._table = DataTable(self._table_columns(), row_height=_ROW)
        self._table.balance_columns()
        self._table.fill_column(0, MANAGER_MIN)   # the manager's name elides to fit
        self._table.cellDoubleClicked.connect(lambda row, _col: self._open_row(row))
        holder = QWidget()
        column = QVBoxLayout(holder)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(SPACE_S)
        self._treemap = Treemap()
        self._treemap.setMinimumHeight(480)
        self._treemap.tile_clicked.connect(self._open_tile)
        column.addWidget(self._treemap, 1)
        column.addWidget(DivergingLegend(CHANGE_BIN_LABELS, OTHERS))
        self._map_holder = holder
        self._holders_empty = EmptyState("ph.buildings", "No company yet",
                                         "Enter a ticker on the right.")
        for widget in (self._table, holder, self._holders_empty):
            self._holders_stack.addWidget(widget)
        self._holders_stack.setCurrentWidget(self._holders_empty)
        self._holders_stack.setMinimumHeight(16 * _ROW + 40)
        self._holders_card.body.addWidget(self._holders_stack, 1)
        return self._holders_card

    def _build_quarters(self) -> Card:
        self._quarters_card = Card("Over the quarters", "")
        self._quarters_stack = QStackedWidget()
        holder = QWidget()
        column = QVBoxLayout(holder)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(SPACE_M)
        self._chart = StackedTimeSeries(readout_per_panel=True)
        self._chart.setMinimumHeight(260)
        column.addWidget(self._chart, 1)
        self._quarters_table = DataTable(QUARTER_COLUMNS, row_height=_ROW)
        self._quarters_table.balance_columns()
        self._quarters_table.setMinimumHeight(8 * _ROW + 40)
        column.addWidget(self._quarters_table)
        self._quarters_holder = holder
        self._quarters_empty = EmptyState("ph.chart-bar", "No company yet",
                                          "Enter a ticker on the right.")
        self._quarters_stack.addWidget(holder)
        self._quarters_stack.addWidget(self._quarters_empty)
        self._quarters_stack.setCurrentWidget(self._quarters_empty)
        self._quarters_stack.setMinimumHeight(300)
        self._quarters_card.body.addWidget(self._quarters_stack, 1)
        return self._quarters_card

    def _build_company(self, saved: dict) -> Card:
        card = Card("Company", "Its holders, as stored")
        self._identifier = Field("Ticker", saved.get("identifier", ""), _INNER,
                                 placeholder="e.g. MSFT", uppercase=True)
        self._identifier.committed.connect(self.show)
        card.body.addWidget(self._identifier)
        self._quarter = SelectField("Quarter", [LATEST], LATEST, _INNER)
        self._quarter.select.current_changed.connect(lambda _q: self.show())
        card.body.addWidget(self._quarter)
        row = QHBoxLayout()
        row.setSpacing(SPACE_M)
        row.addWidget(button("Show", "primary", "ph.magnifying-glass", on_click=self.show), 1)
        self._fetch_button = button("Fetch holders", icon_name="ph.cloud-arrow-down",
                                    on_click=lambda: self.fetch(False))
        self._fetch_button.setToolTip("The SEC's two newest 13F windows: about 200 MiB to "
                                      "download once, about 120 MiB stored")
        row.addWidget(self._fetch_button, 1)
        card.body.addLayout(row)
        more = QHBoxLayout()
        more.setSpacing(SPACE_M)
        self._eight_button = button("Fetch 8 quarters", icon_name="ph.clock-counter-clockwise",
                                    on_click=lambda: self.fetch(True))
        self._eight_button.setToolTip("The windows of the six quarters before, for the totals: "
                                      "about 510 MiB to download, 12 MiB stored")
        self._stop_button = button("Stop", icon_name="ph.stop", on_click=self._chain.stop)
        self._stop_button.setEnabled(False)
        more.addWidget(self._eight_button, 1)
        more.addWidget(self._stop_button, 1)
        card.body.addLayout(more)
        self._identity_note = Note("ph.info", "info", width=_NOTE_WIDTH)
        self._identity_note.set_text(
            'Fetching needs your SEC identity: add [sec] identity = "Your Name '
            'you@example.com" to settings.toml and restart. What\'s stored shows without it.')
        card.body.addWidget(self._identity_note)              # attach before showing
        self._identity_note.setVisible(not self._service.has_identity)
        self._progress = Note("ph.info", "info", width=_NOTE_WIDTH)
        card.body.addWidget(self._progress)
        self._progress.setVisible(False)
        self._status = Note("ph.info", "info", width=_NOTE_WIDTH)
        card.body.addWidget(self._status)
        self._status.setVisible(False)
        return card

    def _build_caveats(self) -> Card:
        card = Card("Reading 13F holders", "")
        note = Note("ph.info", "info", width=_NOTE_WIDTH, reading=True)
        note.set_text(CAVEATS)
        card.body.addWidget(note)
        return card

    def _table_columns(self) -> list[tuple[str, str]]:
        return COLUMNS + (OPTION_COLUMNS if self._columns.current() == WITH_OPTIONS else [])

    # ---------------------------------------------------------- lifecycle
    def on_show(self) -> None:
        if not self._shown_once:
            self._shown_once = True
            if self._identifier.text():
                self.show()

    def on_hide(self) -> None:
        self._state_store.save(_STATE_KEY, {
            "identifier": self._identifier.text(), "kind": self._kind.current(),
            "columns": self._columns.current(), "mode": self._mode})

    @property
    def data(self) -> CompanyHolders | None:
        return self._data

    @property
    def fetching(self) -> bool:
        return self._chain.running

    def table_rows(self) -> list[list[str]]:
        """Public for tests: the holders table's text."""
        return [[self._table.item(r, c).text() for c in range(self._table.columnCount())]
                for r in range(self._table.rowCount())]

    def quarter_rows(self) -> list[list[str]]:
        return [[self._quarters_table.item(r, c).text() for c in range(len(QUARTER_COLUMNS))]
                for r in range(self._quarters_table.rowCount())]

    def tiles(self) -> list[str]:
        """Public for tests: the quarter's tiles' values."""
        return [t.value_text() for t in (self._tile_holders, self._tile_share,
                                         self._tile_price, self._tile_filed)]

    @property
    def treemap(self) -> Treemap:
        return self._treemap

    # --------------------------------------------------------------- show
    def show_ticker(self, ticker: str) -> None:
        """Public: show ``ticker`` from the store (DES's Open card)."""
        self._identifier.set_text(ticker)
        self.show()

    def show(self) -> None:
        """Public: the ticker's holders for the chosen quarter, from the store."""
        try:
            ticker = self._identifier.required_text()
        except ValueError as exc:
            self._header.set_status(str(exc), error=True)
            return
        choice = self._quarter.current()
        period = None if choice in ("", LATEST) else date.fromisoformat(choice)
        self._token += 1
        token = self._token
        self._header.set_status(f"Reading {ticker}…")
        self._tasks.submit(lambda: self._service.view(ticker, period),
                           on_done=lambda data: self._on_done(token, data),
                           on_error=lambda exc: self._on_failed(token, exc))

    def fetch(self, eight: bool = False) -> None:
        """Public: "Fetch holders", or "Fetch 8 quarters" with ``eight``."""
        verb = "Fetching 8 quarters" if eight else "Fetching holders"
        if self._chain.start(lambda: self._service.plan(eight), verb):
            self._set_buttons()

    def _on_finished(self, message: str, error: bool) -> None:
        self._set_buttons()
        self._progress_text(message)
        if error:
            self._header.set_status(message, error=True)
        if self._identifier.text():
            self.show()

    def _set_buttons(self) -> None:
        for b in (self._fetch_button, self._eight_button):
            b.setEnabled(not self._chain.running)
        self._stop_button.setEnabled(self._chain.running)

    def _progress_text(self, text: str) -> None:
        self._progress.set_text(text)
        self._progress.setVisible(True)

    def _on_done(self, token: int, data: CompanyHolders) -> None:
        if token != self._token:
            return
        self._data = data
        periods = [p.isoformat() for p in data.periods]
        current = self._quarter.current()
        self._quarter.select.set_items([LATEST, *periods],
                                       current if current in periods else LATEST)
        f = data.figures
        self._header.set_status(
            f"{data.ticker} · {quarter_label(data.period)} · {f.holders:,} holders"
            + (f" · {data.completeness.filed:,} of {data.completeness.of:,} of last quarter's "
               "holders have filed" if data.compared else ""))
        note = data.note
        self._status.set_text(note[:1].upper() + note[1:])
        self._status.setVisible(bool(note))
        self._render_quarter()
        self._render_holders()
        self._render_quarters()

    def _on_failed(self, token: int, exc: Exception) -> None:
        if token != self._token:
            return
        self._data = None
        self._shown = []
        why = str(exc)
        for tile in (self._tile_holders, self._tile_share, self._tile_price, self._tile_filed):
            tile.set_value(_MISSING, hint="")
        for stack, empty in ((self._holders_stack, self._holders_empty),
                             (self._quarters_stack, self._quarters_empty)):
            empty.set_text("Couldn't show the holders", why)
            stack.setCurrentWidget(empty)
        self._status.setVisible(False)
        self._header.set_status(why, error=True)
        _logger.info("holders: %s", exc)

    # ------------------------------------------------------------- render
    def _render_quarter(self) -> None:
        data = self._data
        f = data.figures
        self._quarter_card.set_subtitle(
            f"{data.ticker} · {quarter_label(data.period)}"
            + (f" against {quarter_label(data.previous)}" if data.compared else "")
            + f" · CUSIP {', '.join(data.cusips)}")
        self._tile_holders.set_value(
            f"{f.holders:,}", hint=(f"{data.count(NEW):,} new · {data.count(SOLD_OUT):,} sold out"
                                    if data.compared else "not compared with the quarter before"))
        self._tile_share.set_value(
            pct_text(f.institutional),
            hint=(f"{pct_text(f.sole)} sole discretion" if f.outstanding is not None
                  else "no usable share count"))
        price = data.price
        self._tile_price.set_value(
            _MISSING if price is None else f"${price.value:,.2f}",
            hint=_MISSING if price is None else
            ("the median filer's, filled in" if price.filled_in else price.note))
        done = data.completeness
        self._tile_filed.set_value(
            pct_text(done.share, 0),
            hint=(f"{done.filed:,} of last quarter's {done.of:,}" if done.of else
                  "no holders last quarter" if data.compared else
                  "last quarter's holders aren't stored"))

    def _visible(self) -> list[Holder]:
        kind = self._kind.current()
        holders = list(self._data.holders) if self._data is not None else []
        if kind == ALL:
            return holders
        if kind == NOW:
            return [h for h in holders if h.shares > 0]
        return [h for h in holders if h.change.kind == kind]

    def _render_holders(self) -> None:
        data = self._data
        if data is None:
            return
        self._shown = self._visible()
        options = self._columns.current() == WITH_OPTIONS
        rows, tips = [], []
        for h in self._shown:
            delta, pct = change_text(h)
            ink = _INK.get(h.change.kind)
            held = h.shares > 0
            cells = [h.manager or f"CIK {h.cik}",
                     f"{h.shares:,.0f}" if held else _MISSING,
                     money_text(h.value) if h.value is not None else _MISSING,
                     pct_text(h.share_outstanding, 2) if held else _MISSING,
                     (delta, ink) if ink else delta, (pct, ink) if ink else pct,
                     h.change.kind]
            if options:
                cells += [f"{h.puts:,.0f}" if h.puts else _MISSING,
                          f"{h.calls:,.0f}" if h.calls else _MISSING]
            rows.append(cells)
            tips.append([self._tip(h)] * len(cells))
        self._table.set_rows(rows, tips)
        self._table.scrollToTop()
        shown = len(self._shown)
        self._holders_card.set_subtitle(
            f"{shown:,} of {len(data.holders):,} managers, by value · double-click one to open "
            "its 13F on EDGAR" if self._mode == TABLE else
            f"The {min(TREEMAP_TILES, sum(1 for h in self._shown if h.shares > 0)):,} largest "
            "of the managers shown, by shares, colored by their change · click one to open its "
            "13F")
        self._render_map()
        self._holders_stack.setCurrentWidget(self._table if self._mode == TABLE
                                             else self._map_holder)

    def _tip(self, h: Holder) -> str:
        data = self._data
        lines = [f"{h.manager} · CIK {h.cik}"]
        if h.change.kind == NOT_YET_FILED:
            lines.append(f"Hasn't filed for {quarter_label(data.period)} yet: "
                         f"{h.change.before:,.0f} shares last quarter")
        elif h.change.kind == REPORTED_BY_ANOTHER:
            lines.append(f"Filed a notice for {quarter_label(data.period)}: another manager "
                         f"reports its holdings ({h.change.before:,.0f} shares last quarter)")
        elif h.change.kind != NOT_COMPARED:
            lines.append(f"Last quarter {h.change.before:,.0f} shares"
                         + (" (split-adjusted)" if data.split_factor != 1 else ""))
        if h.filed_value:
            lines.append(f"Filed value {money_text(h.filed_value)}")
        if h.value is not None and data.price is not None and data.price.filled_in:
            lines.append("Value at the median filer's price, filled in")
        lines.append(f"Opens {h.accession}")
        return "\n".join(lines)

    def _render_map(self) -> None:
        data = self._data
        shown = self._shown
        cut = map_slice([h.shares for h in shown])
        group = f"{data.ticker} · {quarter_label(data.period)}"
        tiles = []
        for i in cut.largest:
            h = shown[i]
            step = change_bin(h.change)
            _delta, pct = change_text(h)
            tiles.append(TreemapTile(
                str(i), group, h.shares, short_name(h.manager) or f"CIK {h.cik}", pct,
                "" if step is None else PALETTE.diverging[step],
                "" if step is None else PALETTE.diverging_ink[step],
                f"{h.manager}\n{h.shares:,.0f} shares"
                + (f" · {money_text(h.value)}" if h.value is not None else "")
                + (f" · {pct_text(h.share_outstanding, 2)} of shares outstanding"
                   if h.share_outstanding is not None else "")
                + f"\nChange {pct} ({h.change.kind})"))
        if cut.others_count:
            tiles.append(TreemapTile(OTHERS, group, cut.others_shares, OTHERS,
                                     f"{cut.others_count:,} holders", "", "",
                                     f"{cut.others_count:,} more holders: "
                                     f"{cut.others_shares:,.0f} shares"))
        self._treemap.set_tiles(tiles, empty="No manager shown holds shares this quarter.")

    def _render_quarters(self) -> None:
        data = self._data
        quarters = sorted(data.quarters, key=lambda q: q.figures.period)
        if not quarters:
            self._quarters_empty.set_text("No quarters stored",
                                          "Fetch holders, then Fetch 8 quarters for the totals.")
            self._quarters_stack.setCurrentWidget(self._quarters_empty)
            return
        rows = [[quarter_label(q.figures.period), f"{q.figures.holders:,}",
                 f"{q.figures.shares:,.0f}", pct_text(q.figures.institutional),
                 pct_text(q.figures.sole), self._source(q)] for q in reversed(quarters)]
        self._quarters_table.set_rows(rows, [
            [q.figures.no_count[:1].upper() + q.figures.no_count[1:]] * len(QUARTER_COLUMNS)
            for q in reversed(quarters)])
        drawn = [q for q in quarters if q.own_window]
        dates = pd.DatetimeIndex([pd.Timestamp(q.figures.period) for q in drawn])
        panels = [Panel("Holders", (), axis="compact", stretch=1, bars=(
            Bars("Holders", dates, np.array([q.figures.holders for q in drawn], dtype=float),
                 PALETTE.series, width_days=45, fmt="{:,.0f}"),))]   # half a quarter
        if any(q.figures.institutional is not None for q in drawn):
            share = np.array([np.nan if q.figures.institutional is None
                              else q.figures.institutional for q in drawn])
            sole = np.array([np.nan if q.figures.sole is None else q.figures.sole for q in drawn])
            panels.append(Panel("Institutional share", (
                Series("Institutional", share, fmt="{:.1%}"),
                Series("Sole discretion", sole, PALETTE.muted, dashed=True, fmt="{:.1%}")),
                axis="percent", stretch=1))
        self._chart.set_panels(dates, panels)
        partial = len(quarters) - len(drawn)
        self._quarters_card.set_subtitle(
            f"{len(drawn)} quarter{'' if len(drawn) == 1 else 's'} drawn"
            + (f" · {partial} with late filings only, not drawn: Fetch 8 quarters reads them"
               if partial else ""))
        self._quarters_stack.setCurrentWidget(self._quarters_holder)

    @staticmethod
    def _source(q: QuarterFigures) -> str:
        if not q.own_window:
            return "late filings only"
        return "each holder" if q.source == ROWS else "the totals"

    # --------------------------------------------------------------- modes
    def _on_mode(self, mode: str) -> None:
        self._mode = mode
        if self._data is not None:
            self._render_holders()

    def _on_columns(self) -> None:
        self._table.set_columns(self._table_columns())
        if self._data is not None:
            self._render_holders()

    # --------------------------------------------------------------- open
    def _open(self, h: Holder) -> None:
        self._open_url(filing_url(h.cik, h.accession))

    def _open_row(self, row: int) -> None:
        if 0 <= row < len(self._shown):
            self._open(self._shown[row])

    def _open_tile(self, key: str) -> None:
        if key.isdigit() and int(key) < len(self._shown):
            self._open(self._shown[int(key)])

    def open_selected(self) -> None:
        """Public: open the selected row's 13F on EDGAR."""
        row = self._table.selected_row()
        if self._mode != TABLE or row < 0:
            self._header.set_status("Select a holder in the table first.", error=True)
            return
        self._open_row(row)
