"""Heatmap (HMAP, with IMAP folded in): an index or the watchlist as a
treemap (D143).

Godel's HMAP and IMAP, on ``data/heatmap.py`` through ``HeatmapService``.

- **The map:** a two-level squarified treemap (``gui/charts.py``'s
  ``Treemap``), sectors then stocks, each tile colored by the session's
  change in nine bins (``PALETTE.diverging``), with its ticker and signed
  change when it's big enough.
  - **Hover** a tile for its numbers.
  - **Click** it to open the Description page.
  - **Click** a sector's name to zoom into it, and again (or "All
    sectors") to come back.
- **The table:** every tile, heaviest first.
- **The side panel:**
  - the universe (the S&P 500, the Dow, the Markets watchlist), what sizes
    the tiles, and the session;
  - "Fetch holdings" and "Stop";
  - where it all came from;
  - the movers.
- **With no session stored** (D151): the holdings alone, in gray, and
  "Open Movers", whose Fetch latest stores the sessions the colors need.

Threading: reading is a TaskRunner job with a token; fetching runs a
``StepChain``. The page reads every time it's shown (``base.py``'s
"refresh on show"; about 0.2 s for the S&P 500), so a session fetched on
the Movers page shows on coming back. The map on screen stays until the
new read lands.
"""

from __future__ import annotations

import logging
from datetime import date

from PySide6.QtWidgets import QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget

from quant_hub.data.heatmap import (
    BIN_LABELS,
    INDEXES,
    WATCHLIST,
    Tile,
    id_label,
    size_of,
)
from quant_hub.gui.charts import DivergingLegend, Treemap, TreemapTile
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
)
from quant_hub.gui.pages.base import ScrollPage, Shell, saved_grid
from quant_hub.gui.pages.description import money_text
from quant_hub.gui.step_chain import StepChain
from quant_hub.gui.theme import PALETTE, SIDE_PANEL_WIDTH, SPACE_L, SPACE_M, SPACE_S
from quant_hub.services.heatmap import UNIVERSES, HeatmapService, HeatmapView
from quant_hub.services.market_summary import fatal
from quant_hub.storage.state_store import ViewStateStore
from quant_hub.tasks import TaskRunner

_logger = logging.getLogger(__name__)

_STATE_KEY = "heatmap"
_INNER = SIDE_PANEL_WIDTH - 2 * SPACE_L - 6
_ROW = 28
_NOTE_WIDTH = SIDE_PANEL_WIDTH - 2 * SPACE_L
LATEST = "Latest"
MAP, TABLE = "Map", "Table"
SIZES = ("Weight", "Market cap", "Equal")
COLUMNS = [("Ticker", "left"), ("Name", "left"), ("Sector", "left"), ("Weight", "right"),
           ("Close", "right"), ("Change %", "right"), ("Market cap", "right")]
MOVER_COLUMNS = [("Ticker", "left"), ("Change %", "right"), ("Sector", "left")]
_READING = (
    "Each tile is a stock, its area its weight in the index (the fund's latest N-PORT, moved "
    "by each price since the report date) or its market cap. Sectors are the Select Sector "
    "SPDR funds' holdings. Color is the session's change from the one before: blue up, red "
    "down, gray within ±0.5%; the darker the step, the nearer zero. Tickers come from "
    "OpenFIGI's map of the filings' CUSIPs (ISINs for the companies filed without one); "
    "prices from the stored market summary (fetch them on the Movers page).")


def _pct(value: float | None) -> str:
    return "—" if value is None else f"{value:+.2f}%" if abs(value) < 10 else f"{value:+.1f}%"


class HeatmapPage(ScrollPage):
    def __init__(self, shell: Shell, service: HeatmapService, tasks: TaskRunner,
                 state_store: ViewStateStore, spacing_scale: float = 1.0) -> None:
        super().__init__()
        self._shell = shell
        self._service = service
        self._tasks = tasks
        self._state_store = state_store
        saved = state_store.load(_STATE_KEY)
        self._view: HeatmapView | None = None
        self._zoom: str | None = None
        self._mode = MAP
        self._table_rows: list[Tile] = []      # the table's tiles, in its order
        self._mover_rows: list[Tile] = []
        self._token = 0
        self._chain = StepChain(tasks, fatal, self, spacing_scale)
        self._chain.progress.connect(self._progress_text)
        self._chain.finished.connect(self._on_finished)

        self._header = PageHeader(
            "Heatmap", "HMAP · IMAP: an index or the watchlist by sector, colored by the "
                       "session's change")
        self.body.addWidget(self._header)
        grid = CardGrid()
        grid.add_column([("map", self._build_map(), None)], x=0, w=9)
        grid.add_column([("universe", self._build_universe(saved), None),
                         ("movers", self._build_movers(), None),
                         ("fetch", self._build_fetch(), None),
                         ("reading", self._build_reading(), None)],
                        x=9, w=3, min_width=SIDE_PANEL_WIDTH)
        self._grid = saved_grid(grid, state_store, f"{_STATE_KEY}.cards")
        self.body.addWidget(grid, 1)

    # ------------------------------------------------------------- building
    def _build_map(self) -> Card:
        self._map_card = Card("S&P 500", "")
        self._back = button("All sectors", "ghost", "ph.arrow-left", on_click=self.zoom_out)
        self._map_card.add_action(self._back)
        self._back.setVisible(False)
        self._modes = SegmentedControl([MAP, TABLE], MAP)
        self._modes.changed.connect(self._on_mode)
        self._map_card.add_action(self._modes)
        self._stack = QStackedWidget()
        holder = QWidget()
        column = QVBoxLayout(holder)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(SPACE_S)
        self._treemap = Treemap()
        self._treemap.setMinimumHeight(720)
        self._treemap.tile_clicked.connect(self.open_description)
        self._treemap.group_clicked.connect(self.zoom)
        column.addWidget(self._treemap, 1)
        self._legend = DivergingLegend(BIN_LABELS, "No change")
        column.addWidget(self._legend)
        self._map_holder = holder
        self._table = DataTable(COLUMNS, stretch=1, row_height=_ROW)
        self._table.cellDoubleClicked.connect(lambda row, _c: self._open_row(row))
        self._empty = EmptyState("ph.squares-four", "Nothing to show yet",
                                 "Fetch holdings on the right, and the latest sessions on the "
                                 "Movers page.")
        for widget in (holder, self._table, self._empty):
            self._stack.addWidget(widget)
        self._stack.setCurrentWidget(self._empty)
        self._map_card.body.addWidget(self._stack, 1)
        return self._map_card

    def _build_universe(self, saved: dict) -> Card:
        card = Card("Universe", "")
        universe = saved.get("universe", next(iter(INDEXES)))
        self._universe = SelectField("Universe", list(UNIVERSES),
                                     universe if universe in UNIVERSES else next(iter(INDEXES)),
                                     _INNER)
        self._universe.select.current_changed.connect(lambda _u: self._on_universe())
        size = saved.get("size", SIZES[0])
        self._size = SelectField("Size by", list(SIZES), size if size in SIZES else SIZES[0],
                                 _INNER)
        self._size.select.current_changed.connect(lambda _s: self._render())
        self._session = SelectField("Session", [LATEST], LATEST, _INNER)
        self._session.select.current_changed.connect(lambda _s: self.show())
        for field in (self._universe, self._size, self._session):
            card.body.addWidget(field)
        return card

    def _build_movers(self) -> Card:
        self._movers_card = Card("Movers", "The five best and worst")
        self._movers = DataTable(MOVER_COLUMNS, stretch=2, row_height=_ROW)
        self._movers.setMinimumHeight(10 * _ROW + 40)
        self._movers.cellDoubleClicked.connect(lambda row, _c: self._open_mover(row))
        self._movers_card.body.addWidget(self._movers, 1)
        return self._movers_card

    def _build_fetch(self) -> Card:
        card = Card("Holdings", "N-PORT filings and OpenFIGI's tickers")
        row = QHBoxLayout()
        row.setSpacing(SPACE_M)
        self._fetch_button = button("Fetch holdings", "primary", "ph.cloud-arrow-down",
                                    on_click=self.fetch)
        self._stop_button = button("Stop", icon_name="ph.stop", on_click=self._chain.stop)
        self._stop_button.setEnabled(False)
        row.addWidget(self._fetch_button, 1)
        row.addWidget(self._stop_button, 1)
        card.body.addLayout(row)
        self._identity_note = Note("ph.info", "info", width=_NOTE_WIDTH)
        self._identity_note.set_text('Fetching needs [sec] identity = "Your Name '
                                     'you@example.com" in settings.toml, then a restart. Stored '
                                     "holdings show without it.")
        card.body.addWidget(self._identity_note)              # attach before showing
        self._identity_note.setVisible(not self._service.has_identity)
        self._progress = Note("ph.info", "info", width=_NOTE_WIDTH)
        card.body.addWidget(self._progress)
        self._progress.setVisible(False)
        self._sources = Note("ph.database", "info", width=_NOTE_WIDTH)
        card.body.addWidget(self._sources)
        self._sources.setVisible(False)
        self._movers_link = button("Open Movers", icon_name="ph.chart-line-up",
                                   on_click=self.open_movers)
        card.body.addWidget(self._movers_link)
        self._movers_link.setVisible(False)                    # only with no session
        return card

    def _build_reading(self) -> Card:
        card = Card("Reading the map")
        note = Note("ph.info", "info", width=_NOTE_WIDTH, reading=True)
        note.set_text(_READING)
        card.body.addWidget(note)
        return card

    # ---------------------------------------------------------- lifecycle
    def on_show(self) -> None:
        self.show()                     # every time: a fetch elsewhere may have landed

    def on_hide(self) -> None:
        self._state_store.save(_STATE_KEY, {"universe": self._universe.current(),
                                            "size": self._size.current()})

    @property
    def view(self) -> HeatmapView | None:
        return self._view

    @property
    def running(self) -> bool:
        return self._chain.running

    # --------------------------------------------------------------- show
    def show(self) -> None:
        """Public: read the universe on the chosen stored session."""
        choice = self._session.current()
        day = None if choice in ("", LATEST) else date.fromisoformat(choice)
        universe = self._universe.current()
        self._token += 1
        token = self._token
        self._header.set_status(f"Reading the {universe}…")
        self._tasks.submit(lambda: self._service.view(universe, day),
                           on_done=lambda view: self._on_view(token, view),
                           on_error=lambda exc: self._on_failed(token, exc))

    def _on_universe(self) -> None:
        self._zoom = None
        if self._universe.current() == WATCHLIST and self._size.current() == "Weight":
            self._size.select.set_items(list(SIZES), "Market cap")
        self.show()

    def _on_view(self, token: int, view: HeatmapView) -> None:
        if token != self._token:
            return
        self._view = view
        sessions = [d.isoformat() for d in reversed(view.sessions)]
        current = self._session.current()
        self._session.select.blockSignals(True)
        self._session.select.set_items([LATEST, *sessions],
                                       current if current in sessions else LATEST)
        self._session.select.blockSignals(False)
        report = (f" · N-PORT as of {view.report.report_date}" if view.report is not None
                  else "")
        session = "no session stored" if view.day is None else f"the session of {view.day}"
        self._header.set_status(f"{view.universe} · {session} · {len(view.tiles)} stocks{report}")
        self._movers_link.setVisible(view.day is None)
        self._show_sources()
        self._render()

    def _on_failed(self, token: int, exc: Exception) -> None:
        if token != self._token:
            return
        self._view = None
        self._empty.set_text("Nothing to show", str(exc))
        self._stack.setCurrentWidget(self._empty)
        self._movers.set_rows([])
        self._header.set_status(str(exc), error=False)
        self._sources.setVisible(False)
        self._movers_link.setVisible(False)

    def _show_sources(self) -> None:
        view = self._view
        parts = []
        if view.report is not None:
            parts.append(f"{view.report.fund}'s N-PORT as of {view.report.report_date}, filed "
                         f"{view.report.filed}: {len(view.tiles)} stocks, {view.unmapped} "
                         f"without a ticker, {view.unclassified} unclassified, "
                         f"{view.filed_weights} weights as filed.")
        if view.sector_dates:
            dates = sorted(set(view.sector_dates.values()))
            parts.append(f"Sectors from {len(view.sector_dates)} Select Sector funds' N-PORT, as "
                         f"of {dates[0]}" + (f" to {dates[-1]}." if len(dates) > 1 else "."))
        if view.note:
            parts.append(view.note[:1].upper() + view.note[1:] + ".")
        self._sources.set_text(" ".join(parts))
        self._sources.setVisible(bool(parts))

    # ------------------------------------------------------------- render
    def _visible(self) -> list[Tile]:
        tiles = list(self._view.tiles) if self._view is not None else []
        return [t for t in tiles if self._zoom is None or t.sector == self._zoom]

    def _render(self) -> None:
        view = self._view
        if view is None:
            return
        by = self._size.current()
        tiles = self._visible()
        title = view.universe if self._zoom is None else f"{view.universe} · {self._zoom}"
        day = "no session" if view.day is None else view.day
        self._map_card.set_subtitle(f"{title} · {day} · sized by {by.lower()}")
        self._back.setVisible(self._zoom is not None)
        sized = [t for t in tiles if size_of(t, by) > 0]
        empty = ("Market caps need a stored session: press Fetch latest on the Movers page, or "
                 "size by another." if view.day is None and by == "Market cap"
                 else "No tile has a size: try another “Size by”.")
        self._treemap.set_tiles([self._tile(t, size_of(t, by)) for t in sized], empty=empty)
        rows, tips = [], []
        for t in sorted(tiles, key=lambda t: -(t.weight or size_of(t, by))):
            pct = None if t.pct is None else 100 * t.pct
            ink = None if t.bin is None or t.bin == 4 else (
                PALETTE.diverging[7] if t.bin > 4 else PALETTE.diverging[1])
            rows.append([t.ticker or t.key, t.name, t.sector,
                         "—" if t.weight is None else f"{t.weight:.2%}",
                         "—" if t.close is None else f"{t.close:,.2f}",
                         (_pct(pct), ink) if ink else _pct(pct),
                         "—" if t.cap is None or t.cap.value is None else money_text(t.cap.value)])
            tips.append([t.ident and id_label(t.ident), t.name, t.sector, "", "",
                         t.change.note if t.change is not None else "no session row",
                         t.cap.note if t.cap is not None else ""])
        self._table.set_rows(rows, tips)
        self._table_rows = sorted(tiles, key=lambda t: -(t.weight or size_of(t, by)))
        self._render_movers(tiles)
        missing = len(tiles) - len(sized)
        if missing and by != "Equal":
            self._map_card.set_subtitle(self._map_card.subtitle.full_text()
                                        + f" · {missing} without a {by.lower()} not drawn")
        if self._mode == MAP and tiles and not sized and by == "Market cap" and view.day:
            # A session, but no caps: without [sec] identity the map would be blank.
            other = "Equal" if self._universe.current() == WATCHLIST else "Weight or Equal"
            self._empty.set_text("No stock has a market cap",
                                 "Caps need [sec] identity, then Fetch latest on the Movers "
                                 f"page. Or size by {other}.")
            self._stack.setCurrentWidget(self._empty)
            return
        self._stack.setCurrentWidget(self._map_holder if self._mode == MAP else self._table)

    def _tile(self, t: Tile, value: float) -> TreemapTile:
        b = t.bin
        pct = None if t.pct is None else 100 * t.pct
        lines = [f"{t.ticker or t.key} · {t.name}", t.sector]
        if t.weight is not None:
            lines.append(f"Weight {t.weight:.2%}")
        if t.close is not None:
            lines.append(f"Close {t.close:,.2f}")
        lines.append(f"Change {_pct(pct)}" + (f" ({t.change.note})" if t.change else
                                               " (no row in the session)"))
        if t.cap is not None:
            lines.append("Market cap " + (money_text(t.cap.value) if t.cap.value is not None
                                          else f"— ({t.cap.note})"))
        return TreemapTile(t.key, t.sector, value, t.ticker or t.key, _pct(pct),
                           "" if b is None else PALETTE.diverging[b],
                           "" if b is None else PALETTE.diverging_ink[b], "\n".join(lines))

    def _render_movers(self, tiles: list[Tile]) -> None:
        changed = [t for t in tiles if t.pct is not None]
        best = sorted(changed, key=lambda t: -t.pct)[:5]
        worst = sorted(changed, key=lambda t: t.pct)[:5]
        self._mover_rows = best + [t for t in worst if t not in best]
        rows = []
        for t in self._mover_rows:
            ink = PALETTE.diverging[7] if t.pct > 0 else PALETTE.diverging[1]
            rows.append([t.ticker or t.key, (_pct(100 * t.pct), ink), t.sector])
        self._movers.set_rows(rows)

    # --------------------------------------------------------------- zoom
    def zoom(self, sector: str) -> None:
        """Public: show only ``sector``; the same sector again zooms out."""
        self._zoom = None if self._zoom == sector else sector
        self._render()

    def zoom_out(self) -> None:
        self._zoom = None
        self._render()

    def _on_mode(self, mode: str) -> None:
        self._mode = mode
        self._render()

    # ------------------------------------------------------------ shortcuts
    def open_description(self, key: str) -> None:
        """Public: the Description page on a tile's ticker."""
        tile = next((t for t in self._visible() if t.key == key), None)
        if tile is not None and tile.ticker:
            self._shell.navigate("Description").show_ticker(tile.ticker)

    def open_movers(self) -> None:
        """Public: the Movers page, whose Fetch latest stores the sessions."""
        self._shell.navigate("Movers")

    def _open_row(self, row: int) -> None:
        if 0 <= row < len(self._table_rows):
            self.open_description(self._table_rows[row].key)

    def _open_mover(self, row: int) -> None:
        if 0 <= row < len(self._mover_rows):
            self.open_description(self._mover_rows[row].key)

    # ------------------------------------------------------------- fetching
    def fetch(self) -> None:
        """Public: the funds' N-PORT reports, then OpenFIGI's tickers."""
        universe = self._universe.current()
        if self._chain.start(lambda: self._service.steps(universe), "Fetching holdings"):
            self._set_buttons()

    def _on_finished(self, message: str, error: bool) -> None:
        self._set_buttons()
        self._progress_text(message)
        if error:
            self._header.set_status(message, error=True)
        self.show()

    def _set_buttons(self) -> None:
        self._fetch_button.setEnabled(not self._chain.running)
        self._stop_button.setEnabled(self._chain.running)

    def _progress_text(self, text: str) -> None:
        self._progress.set_text(text)
        self._progress.setVisible(True)
