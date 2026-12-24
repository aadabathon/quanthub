"""World (WEI, GLCO): countries, regions and commodities on one board (D177, D179).

Godel's WEI and GLCO, on US-listed funds that stand in for the indices and
the futures (``data/world.py``), through ``WorldService``.

- **The table:** one view at a time, Indices or Commodities, by group:
  each fund's last close, its change over a day, a week, a month and the
  year to date, and where it sits in its 52-week range.
  - **Color:** a change's cell is tinted in the Heatmap's nine bins, whose
    edges widen by the square root of the column's sessions.
  - **Hover** a cell for where it came from, or why it's empty.
  - **Click** a heading to sort within the groups: once, reversed, then
    the list's own order.
  - **Click** a row for This fund; **double-click** it for Prices.
- **The side panel:** the session, "Fetch" and "Stop"; the year's history
  while the 52-week column waits for it; This fund; how to read the board.
- **Fetching** runs ``WorldService.steps`` on a ``StepChain``. The
  two-year backfill is Movers' own chain: the button opens Movers and
  starts it there, so one place shows its progress and stops it.

Threading: reading is a TaskRunner job with a token; each fetch step is
one job. The page reads every time it's shown, so sessions fetched on
Movers show on coming back.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date

import numpy as np
import pandas as pd
from PySide6.QtWidgets import QHBoxLayout, QStackedWidget

from quant_hub.data.heatmap import BIN_LABELS
from quant_hub.data.world import (
    CHECKED,
    COMMODITIES,
    EQUITY,
    HORIZONS,
    INDICES,
    THIN_TRADES,
    VIEWS,
    Move,
    caveats,
    edges,
    tint,
)
from quant_hub.gui.charts import DivergingLegend, Panel, Series, StackedTimeSeries
from quant_hub.gui.components import (
    Card,
    CardGrid,
    DataTable,
    EmptyState,
    Note,
    PageHeader,
    SegmentedControl,
    SelectField,
    button,
    label,
)
from quant_hub.gui.pages.base import ScrollPage, Shell, saved_grid
from quant_hub.gui.step_chain import StepChain
from quant_hub.gui.theme import PALETTE, SIDE_PANEL_WIDTH, SPACE_L, SPACE_M
from quant_hub.services.market_summary import SPACING_S, fatal
from quant_hub.services.not_stored import NotStoredError
from quant_hub.services.world import WorldRow, WorldService, WorldView
from quant_hub.storage.state_store import ViewStateStore
from quant_hub.tasks import TaskRunner

_logger = logging.getLogger(__name__)

_STATE_KEY = "world"
_INNER = SIDE_PANEL_WIDTH - 2 * SPACE_L - 6
_NOTE_WIDTH = SIDE_PANEL_WIDTH - 2 * SPACE_L
_ROW = 28
LATEST = "Latest"
#: Ctrl+K's codes, and the view each opens.
CODES = {"WEI": INDICES, "GLCO": COMMODITIES}
YEAR = "52-week"
COLUMNS = [("Name", "left"), ("Fund", "left"), ("Last", "right"),
           *((h, "right") for h in HORIZONS), (YEAR, "right"), ("", "left")]
_FIRST_CHANGE = 3
_YEAR_COLUMN = _FIRST_CHANGE + len(HORIZONS)
_EMPTY_TITLE = "No sessions stored"
_EMPTY_TEXT = ("Press Fetch: the latest sessions and the ones the changes need, one request each. "
               "It needs a Massive key.")
_READING = (
    "Each row is a US-listed fund that stands in for an index or a commodity: its price is a "
    "share's, not an index level. Changes count distributions as cash. They're in dollars, so "
    "a foreign fund's holds its currency's move too. Tokyo closes 14½ hours before New York, "
    "so a day here shares about 40% of the Nikkei's hours; a month or a year compares well. A "
    "futures fund loses what its curve charges: about 21% in a year at 2% a month, with the "
    "spot price flat. 52-week is where the close sits between the year's low close (0%) and "
    "high (100%). Thin marks under 1,000 trades in the session: the close can be hours old.")


def pct_text(value: float | None) -> str:
    return "—" if value is None else f"{value:+.2%}"


def move_tip(m: Move, last: float, price_only: str) -> str:
    """Where a change came from, or why there's none."""
    if m.pct is None:
        return f"{m.why}."
    base = m.close * m.split
    lines = [f"{last - base:+,.2f} from {base:,.2f} on {m.anchor}"]
    if m.split != 1.0:
        lines[0] += f" ({m.close:,.2f} before a split)"
    if m.cash:
        lines.append(f"{m.price:+.2%} in price, and {m.paid:.2%} paid out "
                     f"({m.cash:,.2f} a share)")
    if price_only:
        lines.append(price_only)
    return "\n".join(lines)


def price_only(row: WorldRow, day: date) -> str:
    """What the row's changes leave out, or ""."""
    if row.paid_through is None:
        return "Price only: its distributions aren't stored"
    return "" if row.paid_through >= day else f"Distributions counted to {row.paid_through}"


def year_tip(row: WorldRow) -> str:
    p = row.position
    if p.value is None:
        return f"{row.why}."
    lines = [f"High {p.high:,.2f} on {p.high_day}, low {p.low:,.2f} on {p.low_day}",
             "Closes, less the cash paid out since each"]
    if p.missing:
        lines.append(f"{p.missing} of the year's {p.of} sessions are missing")
    return "\n".join(lines)


def duration_text(seconds: float) -> str:
    minutes = max(1, round(seconds / 60))
    hours, rest = divmod(minutes, 60)
    return f"{minutes} min" if not hours else f"{hours} h {rest:02d} min"


class WorldPage(ScrollPage):
    def __init__(self, shell: Shell, service: WorldService, tasks: TaskRunner,
                 state_store: ViewStateStore, spacing_scale: float = 1.0) -> None:
        super().__init__()
        self._shell = shell
        self._service = service
        self._tasks = tasks
        self._state_store = state_store
        saved = state_store.load(_STATE_KEY)
        self._view: WorldView | None = None
        self._which = saved.get("view") if saved.get("view") in VIEWS else INDICES
        self._sort: tuple[int, bool] | None = None      # (column, reversed)
        self._shown: list[WorldRow | None] = []         # the table's rows; None: a heading
        self._picked = ""
        self._token = 0
        self._chain = StepChain(tasks, fatal, self, spacing_scale)
        self._chain.progress.connect(self._progress_text)
        self._chain.landed.connect(self._on_landed)
        self._chain.finished.connect(self._on_finished)

        self._header = PageHeader(
            "World", "WEI · GLCO: countries, regions and commodities, through US-listed funds "
                     "that stand in for them")
        self.body.addWidget(self._header)
        grid = CardGrid()
        grid.add_column([("table", self._build_table(), None)], x=0, w=9)
        grid.add_column([("session", self._build_session(), None),
                         ("history", self._build_history(), None),
                         ("fund", self._build_fund(), None),
                         ("reading", self._build_reading(), None)],
                        x=9, w=3, min_width=SIDE_PANEL_WIDTH)
        self._grid = saved_grid(grid, state_store, f"{_STATE_KEY}.cards")
        self.body.addWidget(grid, 1)

    # ------------------------------------------------------------- building
    def _build_table(self) -> Card:
        self._table_card = Card("The board", "")
        self._views = SegmentedControl(list(VIEWS), self._which)
        self._views.changed.connect(self.show_view)
        self._table_card.add_action(self._views)
        self._stack = QStackedWidget()
        self._table = DataTable(COLUMNS, row_height=_ROW)
        self._table.balance_columns()
        self._table.setMinimumHeight(22 * _ROW + 40)     # the legend shows at 1080
        self._table.horizontalHeader().sectionClicked.connect(self._on_heading)
        self._table.cellClicked.connect(lambda row, _c: self.pick(row))
        self._table.cellDoubleClicked.connect(lambda row, _c: self.open_prices(row))
        self._empty = EmptyState("ph.globe-hemisphere-west", _EMPTY_TITLE, _EMPTY_TEXT)
        self._stack.addWidget(self._table)
        self._stack.addWidget(self._empty)
        self._stack.setCurrentWidget(self._empty)
        self._table_card.body.addWidget(self._stack, 1)
        self._legend = DivergingLegend(BIN_LABELS)
        self._table_card.body.addWidget(self._legend)
        self._legend.setVisible(False)
        return self._table_card

    def _build_session(self) -> Card:
        card = Card("Session", "Massive's stored sessions, end of day")
        self._session = SelectField("Session", [LATEST], LATEST, _INNER)
        self._session.select.current_changed.connect(lambda _s: self.show())
        card.body.addWidget(self._session)
        row = QHBoxLayout()
        row.setSpacing(SPACE_M)
        self._fetch_button = button("Fetch", "primary", "ph.cloud-arrow-down",
                                    on_click=self.fetch)
        self._stop_button = button("Stop", icon_name="ph.stop", on_click=self.stop)
        self._stop_button.setEnabled(False)
        row.addWidget(self._fetch_button, 1)
        row.addWidget(self._stop_button, 1)
        card.body.addLayout(row)
        self._key_note = Note("ph.info", "info", width=_NOTE_WIDTH)
        self._key_note.set_text('Fetching needs a Massive key: add [massive] key = "…" to '
                                "settings.toml (free at massive.com) and restart. Stored "
                                "sessions show without it.")
        card.body.addWidget(self._key_note)                   # attach before showing
        self._key_note.setVisible(not self._service.has_key)
        self._progress = Note("ph.info", "info", width=_NOTE_WIDTH)
        card.body.addWidget(self._progress)
        self._progress.setVisible(False)
        self._paid_note = Note("ph.info", "info", width=_NOTE_WIDTH)
        card.body.addWidget(self._paid_note)
        self._paid_note.setVisible(False)
        return card

    def _build_history(self) -> Card:
        self._history_card = Card("History", "")
        self._history = Note("ph.database", "info", width=_NOTE_WIDTH)
        self._history_card.body.addWidget(self._history)
        self._backfill_button = button("Backfill two years",
                                       icon_name="ph.clock-counter-clockwise",
                                       on_click=self.backfill)
        self._history_card.body.addWidget(self._backfill_button)
        self._history_card.setVisible(False)
        return self._history_card

    def _build_fund(self) -> Card:
        self._fund_card = Card("This fund", "Click a row")
        self._fund_text = Note("ph.info", "info", width=_NOTE_WIDTH, reading=True)
        self._fund_card.body.addWidget(self._fund_text)
        self._fund_text.setVisible(False)
        self._anchors = DataTable([("", "left"), ("From", "left"), ("Close", "right"),
                                   ("Paid out", "right")], row_height=_ROW)
        self._anchors.balance_columns()
        self._anchors.setFixedHeight((len(HORIZONS) + 1) * _ROW + 10)
        self._fund_card.body.addWidget(self._anchors)
        self._anchors.setVisible(False)
        self._chart_title = label("", "muted")
        self._fund_card.body.addWidget(self._chart_title)
        self._chart_title.setVisible(False)
        self._chart = StackedTimeSeries()
        self._chart.setFixedHeight(190)
        self._fund_card.body.addWidget(self._chart)
        self._chart.setVisible(False)
        return self._fund_card

    def _build_reading(self) -> Card:
        card = Card("Reading the board")
        note = Note("ph.info", "info", width=_NOTE_WIDTH, reading=True)
        note.set_text(_READING)
        card.body.addWidget(note)
        return card

    # ---------------------------------------------------------- lifecycle
    def on_show(self) -> None:
        self.show()                     # every time: a fetch elsewhere may have landed

    def on_hide(self) -> None:
        self._state_store.save(_STATE_KEY, {"view": self._which})

    @property
    def view(self) -> WorldView | None:
        return self._view

    @property
    def shown(self) -> list[WorldRow]:
        """The funds the table shows, in order."""
        return [r for r in self._shown if r is not None]

    @property
    def running(self) -> bool:
        return self._chain.running

    # --------------------------------------------------------------- show
    def show_code(self, code: str) -> None:
        """Ctrl+K's WEI or GLCO: its view."""
        if code in CODES:
            self.show_view(CODES[code])

    def show_view(self, which: str) -> None:
        """Public: Indices or Commodities."""
        if which not in VIEWS:
            return
        self._which = which
        self._views.set_current(which)
        self._render()

    def show(self) -> None:
        """Public: read the chosen stored session (no network)."""
        day = self._chosen()
        self._token += 1
        token = self._token
        self._header.set_status("Reading the stored session…")
        self._tasks.submit(lambda: self._service.view(day),
                           on_done=lambda view: self._on_view(token, view),
                           on_error=lambda exc: self._on_failed(token, exc))

    def _chosen(self) -> date | None:
        choice = self._session.current()
        return None if choice in ("", LATEST) else date.fromisoformat(choice)

    def _on_view(self, token: int, view: WorldView) -> None:
        if token != self._token:
            return
        self._view = view
        sessions = [d.isoformat() for d in reversed(view.sessions)]
        current = self._session.current()
        self._session.select.blockSignals(True)
        self._session.select.set_items([LATEST, *sessions],
                                       current if current in sessions else LATEST)
        self._session.select.blockSignals(False)
        self._header.set_status(f"Close of {view.day:%a} {view.day} · dollars")
        self._paid_note.set_text(view.note)
        self._paid_note.setVisible(bool(view.note))
        self._show_history(view)
        self._render()
        self._show_fund()

    def _on_failed(self, token: int, exc: Exception) -> None:
        if token != self._token:
            return
        self._view = None
        self._shown = []
        empty = isinstance(exc, NotStoredError)
        self._empty.set_text(*((_EMPTY_TITLE, _EMPTY_TEXT) if empty
                               else ("No session to show", str(exc))))
        self._stack.setCurrentWidget(self._empty)
        self._legend.setVisible(False)
        self._table_card.set_subtitle("")
        self._history_card.setVisible(False)
        self._paid_note.setVisible(False)
        self._header.set_status(str(exc), error=not empty)
        self._show_fund()

    def _show_history(self, view: WorldView) -> None:
        self._history_card.setVisible(bool(view.year_why))
        if not view.year_why:
            return
        text = f"{view.year_stored} of the year's {len(view.year)} sessions are stored."
        if view.year_reachable:
            text += (f" The 52-week column needs the rest. The backfill runs on Movers, newest "
                     f"first: {view.missing:,} requests, about "
                     f"{duration_text(view.missing * SPACING_S)}. You can stop it and pick it up "
                     "later.")
        else:
            text += " The others are older than Massive's two years, so there's no 52-week column."
        self._history.set_text(text)
        self._backfill_button.setVisible(view.year_reachable)

    # ------------------------------------------------------------- render
    def _on_heading(self, column: int) -> None:
        """Sort within the groups: a name A to Z, a number largest first;
        again reverses it; a third click is the list's own order."""
        if column >= _YEAR_COLUMN + 1:
            return
        if self._sort is None or self._sort[0] != column:
            self._sort = (column, False)
        elif not self._sort[1]:
            self._sort = (column, True)
        else:
            self._sort = None
        self._render()

    def _ordered(self, rows: list[WorldRow]) -> list[WorldRow]:
        """The group's rows in the chosen order; ones without the number last."""
        if self._sort is None:
            return rows
        column, back = self._sort
        if column < 2:
            text: Callable[[WorldRow], str] = ((lambda r: r.fund.name) if column == 0 else
                                               (lambda r: r.ticker))
            return sorted(rows, key=text, reverse=back)

        def number(r: WorldRow) -> float | None:
            if column == 2:
                return None if r.row is None else r.row.close
            if column == _YEAR_COLUMN:
                return r.position.value
            return r.moves[HORIZONS[column - _FIRST_CHANGE]].pct
        have = [r for r in rows if number(r) is not None]
        return (sorted(have, key=number, reverse=not back)
                + [r for r in rows if number(r) is None])

    def _render(self) -> None:
        view = self._view
        if view is None:
            return
        self._head(view)
        self._shown = []
        rows, tips = [], []
        blank = [""] * (len(COLUMNS) - 1)
        for group in VIEWS[self._which]:
            members = self._ordered([r for r in view.rows if r.fund.group == group])
            self._shown.append(None)
            rows.append([(group, PALETTE.text_secondary), *blank])
            tips.append([""] * len(COLUMNS))
            for r in members:
                self._shown.append(r)
                cells, hover = self._cells(r, view)
                rows.append(cells)
                tips.append(hover)
        self._table.set_rows(rows, tips)
        self._mark_picked()
        self._table_card.set_subtitle(f"{len(self.shown)} funds · {view.day} · colors: the "
                                      "day's steps below, wider for longer columns")
        self._legend.setVisible(True)
        self._stack.setCurrentWidget(self._table)

    def _head(self, view: WorldView) -> None:
        """The headings, with the sort's arrow, and each column's hover."""
        tips = {2: "The fund's last trade of the session, in dollars",
                _YEAR_COLUMN: "0% at the year's low close, 100% at its high"}
        for i, h in enumerate(HORIZONS):
            a = view.anchors[h]
            steps = ", ".join(f"{e:.1%}" for e in edges(a.sessions))
            tips[_FIRST_CHANGE + i] = (f"From the close of {a.day}: {a.sessions} "
                                       f"session{'s' if a.sessions != 1 else ''}. "
                                       f"The colors step at ±{steps}")
        for column, (title, _align) in enumerate(COLUMNS):
            arrow = ""
            if self._sort is not None and self._sort[0] == column:
                down = self._sort[1] if column < 2 else not self._sort[1]
                arrow = " ↓" if down else " ↑"
            item = self._table.horizontalHeaderItem(column)
            item.setText(title + arrow)
            item.setToolTip(tips.get(column, ""))

    def _cells(self, r: WorldRow, view: WorldView) -> tuple[list, list[str]]:
        fund, trades = r.fund, r.row.trades if r.row is not None else None
        thin = trades is not None and trades < THIN_TRADES
        named = f"{fund.title}\n{fund.holds}\nDouble-click for its daily bars on Prices"
        cells: list = [f"    {fund.name}", fund.ticker,
                       "—" if r.row is None else f"{r.row.close:,.2f}"]
        tips = [named, named, f"{r.why}" if r.row is None else
                f"Open {r.row.open:,.2f} · high {r.row.high:,.2f} · low {r.row.low:,.2f} · "
                f"{r.row.volume:,.0f} shares"
                + (f" in {trades:,} trades" if trades is not None else "")]
        gap = price_only(r, view.day)
        for h in HORIZONS:
            m = r.moves[h]
            step = tint(m.pct, view.anchors[h].sessions)
            cells.append("—" if step is None else
                         (pct_text(m.pct), PALETTE.diverging_ink[step], PALETTE.diverging[step]))
            tips.append(move_tip(m, r.row.close if r.row is not None else 0.0, gap))
        value = r.position.value
        cells += ["—" if value is None else f"{value:.0%}", ("thin", PALETTE.muted) if thin else ""]
        tips += [year_tip(r), f"{trades:,} trades this session, so the close can be hours old"
                 if thin else ""]
        return cells, tips

    # ----------------------------------------------------------- this fund
    def pick(self, row: int) -> None:
        """Public: show the table row's fund in This fund; a heading has none."""
        if 0 <= row < len(self._shown) and self._shown[row] is not None:
            self._picked = self._shown[row].ticker
            self._show_fund()

    def _mark_picked(self) -> None:
        for i, r in enumerate(self._shown):
            if r is not None and r.ticker == self._picked:
                self._table.selectRow(i)
                return

    def _show_fund(self) -> None:
        view = self._view
        r = next((r for r in view.rows if r.ticker == self._picked), None) if view else None
        for widget in (self._fund_text, self._anchors, self._chart_title, self._chart):
            widget.setVisible(r is not None)
        if r is None:
            self._fund_card.set_subtitle("Click a row")
            return
        fund = r.fund
        self._fund_card.set_subtitle(f"{fund.ticker} · {fund.name}")
        parts = [f"{fund.title}: {fund.holds}."]
        if fund.stands_for.endswith(fund.holds):
            parts.append("It follows the index itself.")
        elif fund.stands_for:
            parts.append(f"It stands in for {fund.stands_for}"
                         + (", a different index." if fund.kind == EQUITY else "."))
        parts += [*caveats(fund), fund.note,
                  f"Its fee was {fund.fee:.2%} a year on {CHECKED}."]
        if not r.has_bars:
            parts.append("No daily bars stored, so Prices can't show it: Sync it on Regression, "
                         "or press Sync 1Y history on Markets.")
        self._fund_text.set_text(" ".join(p for p in parts if p))
        rows, tips = [], []
        for h in HORIZONS:
            m = r.moves[h]
            rows.append([h, m.anchor.isoformat(), "—" if m.close is None else f"{m.close:,.2f}",
                         "—" if m.pct is None else f"{m.cash:,.2f}"])
            tips.append([move_tip(m, r.row.close if r.row is not None else 0.0,
                                  price_only(r, view.day))] * 4)
        self._anchors.set_rows(rows, tips)
        days = pd.DatetimeIndex([pd.Timestamp(d) for d in view.year])
        levels = np.array([r.levels.get(d, np.nan) for d in view.year], dtype=float)
        held = int(np.isfinite(levels).sum())
        self._chart_title.setText(f"The year's closes, less cash paid since: {held} of "
                                  f"{len(view.year)}")
        self._chart.set_panels(days, [Panel("", [Series(fund.ticker, levels)])])

    # ------------------------------------------------------------ shortcuts
    def open_prices(self, row: int) -> None:
        """Public: the Prices page on the row's fund (the design's 6)."""
        if 0 <= row < len(self._shown) and self._shown[row] is not None:
            self._shell.navigate("Prices").select_series(self._shown[row].ticker)

    def backfill(self) -> None:
        """Public: Movers, with its two-year backfill started."""
        self._shell.navigate("Movers").backfill()

    # ------------------------------------------------------------- fetching
    def fetch(self) -> None:
        """Public: the sessions since the last stored, the anchors missing,
        the splits and the funds' distributions."""
        day = self._chosen()
        if self._chain.start(lambda: self._service.steps(day), "Fetching"):
            self._set_buttons()

    def stop(self) -> None:
        """Public: stop after the request under way."""
        self._chain.stop()

    def _on_landed(self, step, _result) -> None:
        if self._view is None and step.label.startswith("the session of"):
            self.show()                      # the first session in: show it at once

    def _on_finished(self, message: str, error: bool) -> None:
        self._set_buttons()
        self._progress_text(message)
        if error:
            _logger.warning("world: %s", message)
        self.show()

    def _set_buttons(self) -> None:
        self._fetch_button.setEnabled(not self._chain.running)
        self._stop_button.setEnabled(self._chain.running)

    def _progress_text(self, text: str) -> None:
        self._progress.set_text(text)
        self._progress.setVisible(True)
