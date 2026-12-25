"""Screener (EQS): every listed company, filtered on size, valuation and growth
(EQSb, D181).

Godel's EQS, on the SEC's filings and the stored session's closes. The math,
the filters and each missing value's reason are ``data/screen.py``'s, and the
data and its two fetches ``services/screener.py``'s.

- **The table:** the first 500 matches in the order chosen by clicking a
  column's header. Hover a cell for the figures behind it; double-click a
  row for its Description.
- **The line above it** says how many match, and how many were left out
  because a value filtered on is missing, by reason.
- **The filters** apply as they're typed. The last ones are remembered, and
  "Save screen…" keeps a named set.
- **The export** has every match, not only the rows shown.
- **Fetching** runs one request a task (``gui/step_chain.py``), so it can be
  stopped and other pages keep working. The screen is read again when a
  fetch ends, not after each step: building it takes seconds.

Threading: reading the screen and exporting are TaskRunner jobs, the read
with a token. Filtering and sorting run on the GUI thread, since they take
about a millisecond.
"""

from __future__ import annotations

import logging
import math
import re
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QMenu,
    QStackedWidget,
)

from quant_hub.data.screen import (
    DEFAULT_FILTERS,
    MEASURES,
    NEEDS_FETCH,
    Filters,
    ScreenRow,
    Selection,
)
from quant_hub.data.screen_export import explain, write_csv, write_json
from quant_hub.gui.components import (
    Card,
    CardGrid,
    DataTable,
    EmptyState,
    Field,
    Note,
    PageHeader,
    SelectField,
    button,
    form_grid,
    label,
)
from quant_hub.gui.pages.base import ScrollPage, Shell, saved_grid
from quant_hub.gui.pages.movers import cap_text
from quant_hub.gui.step_chain import StepChain
from quant_hub.gui.theme import PALETTE, SIDE_PANEL_WIDTH, SPACE_L, SPACE_M, SPACE_S
from quant_hub.services.not_stored import NotStoredError
from quant_hub.services.screener import (
    NO_IDENTITY,
    ScreenerService,
    ScreenerView,
    fatal,
)
from quant_hub.storage.state_store import ViewStateStore
from quant_hub.tasks import TaskRunner

_logger = logging.getLogger(__name__)

_STATE_KEY, _SCREENS_KEY = "screener", "screener.screens"
_INNER = SIDE_PANEL_WIDTH - 2 * SPACE_L - 6
_HALF = (_INNER - SPACE_S) // 2
_NOTE_WIDTH = _INNER
_ROW = 28
_NO_SCREEN = "—"
#: The rows the table holds; filling thousands would be felt on every key.
SHOWN = 500
NAME_MIN = 110
#: Seconds a request of "Fetch cash flows" takes: measured, 3,442 in 650 s.
REQUEST_S = 0.19
#: Each column: its heading, its side, and what ``Screen.order`` sorts it by.
COLUMNS = (("Ticker", "left", "ticker"), ("Name", "left", "name"), ("Sector", "left", "sector"),
           ("Last", "right", "close"), ("Market cap", "right", "cap"), ("P/E", "right", "pe"),
           ("P/S", "right", "ps"), ("P/B", "right", "pb"), ("P/CF", "right", "pcf"),
           ("Growth", "right", "growth"), ("Figures to", "left", "through"), ("Notes", "left", ""))
_TEXT_KEYS = ("ticker", "name", "sector")
#: Hidden while the table is narrower than ``_WIDE`` px, as in half of a
#: 2560 px monitor; the name's hover text has them.
_WIDE_ONLY = ("Sector", "Last", "Figures to")
_WIDE = 1000
_SECTOR_WIDTH, _NOTES_WIDTH = 176, 104
_FORMATS = {"pe": "{:,.1f}", "ps": "{:,.2f}", "pb": "{:,.2f}", "pcf": "{:,.1f}",
            "growth": "{:+,.1%}"}
_UNITS = {"": 1.0, "K": 1e3, "M": 1e6, "B": 1e9, "T": 1e12}
_AMOUNT = re.compile(r"\$?\s*([\d,]*\.?\d+)\s*([KMBT]?)", re.IGNORECASE)
_READING = (
    "The ratios divide the market cap by the last twelve months' figures, or by the latest "
    "equity. Growth is the last twelve months' revenue over the twelve before. The figures are "
    "from the SEC's filings, the close from the newest stored session. \"n/m\" is a loss or a "
    "negative figure, and it fails any filter on it. So does a missing value, \"—\". Notes says "
    "what to check: \"check P/E\" is a ratio so low that it's often a filing error. It shows what's "
    "known today, so a screen's past returns aren't a test of it.")


def amount(text: str) -> float:
    """Dollars from "300M", "2.5B" or "750000". Raises ``ValueError``."""
    match = _AMOUNT.fullmatch(text.strip())
    if match is None:
        raise ValueError(f"write an amount like 300M or 2B (got {text!r})")
    return float(match.group(1).replace(",", "")) * _UNITS[match.group(2).upper()]


def amount_text(value: float) -> str:
    """The shortest text ``amount`` reads as ``value``: "300M"."""
    unit = next((u for u in "TBMK" if abs(value) >= _UNITS[u]), "")
    return f"{value / _UNITS[unit]:.12g}{unit}"


class ScreenerPage(ScrollPage):
    def __init__(self, shell: Shell, service: ScreenerService, tasks: TaskRunner,
                 state_store: ViewStateStore) -> None:
        super().__init__()
        self._shell = shell
        self._service = service
        self._tasks = tasks
        self._state_store = state_store
        saved = state_store.load(_STATE_KEY)
        self._view: ScreenerView | None = None
        self._wrong = ""                 # what a box that can't be read says
        self._filters = _saved_filters(saved.get("filters"))
        key = saved.get("sort")
        self._sort = key if key in {c[2] for c in COLUMNS if c[2]} else "cap"
        self._descending = bool(saved.get("descending", True))
        self._selection: Selection | None = None
        self._rows: list[ScreenRow] = []                # every match, in order
        self._tips: dict[int, list[str]] = {}           # a row's hover texts, once shown
        self._token = 0
        self._chain = StepChain(tasks, fatal, self)
        self._chain.progress.connect(self._progress_text)
        self._chain.finished.connect(self._on_finished)

        self._header = PageHeader("Screener", "EQS: every listed company, filtered on size, "
                                              "valuation and growth")
        self.body.addWidget(self._header)
        grid = CardGrid()
        grid.add_column([("table", self._build_table(), None)], x=0, w=9)
        grid.add_column([("filters", self._build_filters(), None),
                         ("screens", self._build_screens(), None),
                         ("fetch", self._build_fetch(), None),
                         ("reading", self._build_reading(), None)],
                        x=9, w=3, min_width=SIDE_PANEL_WIDTH)
        self._grid = saved_grid(grid, state_store, f"{_STATE_KEY}.cards")
        self.body.addWidget(grid, 1)
        self._show_filters(self._filters)

    # ------------------------------------------------------------- building
    def _build_table(self) -> Card:
        self._table_card = Card("Companies", "")
        for kind in ("CSV", "JSON"):
            self._table_card.add_action(button(
                kind, icon_name="ph.export", on_click=lambda k=kind: self._export_dialog(k)))
        self._count = label("", "muted", wrap=True)
        self._table_card.body.addWidget(self._count)
        self._stack = QStackedWidget()
        self._table = DataTable([c[:2] for c in COLUMNS], row_height=_ROW)
        self._table.balance_columns()
        self._table.fill_column(1, NAME_MIN)
        self._table.setMinimumHeight(25 * _ROW + 40)
        self._table.fix_column(2, _SECTOR_WIDTH)         # elided, and whole on hover
        self._table.fix_column(len(COLUMNS) - 1, _NOTES_WIDTH)
        header = self._table.horizontalHeader()
        header.setSectionsClickable(True)
        header.setCursor(Qt.PointingHandCursor)
        header.sectionClicked.connect(self.sort_by)
        self._table.cellDoubleClicked.connect(lambda row, _col: self.open_description(row))
        self._empty = EmptyState("ph.funnel", "Reading the store…")
        self._stack.addWidget(self._table)
        self._stack.addWidget(self._empty)
        self._stack.setCurrentWidget(self._empty)
        self._table_card.body.addWidget(self._stack, 1)
        self._mark_sorted()
        return self._table_card

    def _build_filters(self) -> Card:
        card = Card("Filters", "")
        self._fields: dict[str, tuple[Field, Field]] = {}
        for key, name in MEASURES.items():
            hint = {"cap": "300M", "growth": "%"}.get(key, "")
            pair = tuple(Field(f"{name} {end}", width=_HALF, placeholder=hint)
                         for end in ("min", "max"))
            for field in pair:
                field.edit.textEdited.connect(lambda _t: self._on_edited())
            card.body.addLayout(form_grid(pair, 2))
            self._fields[key] = pair
        self._sector_button = button("Every sector", icon_name="ph.funnel")
        self._sector_menu = QMenu(self._sector_button)
        self._sector_button.setMenu(self._sector_menu)
        card.body.addWidget(self._sector_button)
        self._blank = QCheckBox("Show blank-check companies")
        self._blank.toggled.connect(lambda _on: self._on_edited())
        card.body.addWidget(self._blank)
        card.body.addWidget(button("Clear", icon_name="ph.x", on_click=self.clear))
        return card

    def _build_screens(self) -> Card:
        card = Card("Saved screens", "Named filters, kept in your local store")
        self._screens = SelectField("Screen", [_NO_SCREEN], _NO_SCREEN, _INNER)
        self._screens.select.current_changed.connect(self.load_screen)
        card.body.addWidget(self._screens)
        card.body.addLayout(form_grid([
            button("Save screen…", icon_name="ph.floppy-disk", on_click=self._save_dialog),
            button("Delete", icon_name="ph.trash", on_click=self.delete_screen)], 2))
        self._list_screens()
        return card

    def _build_fetch(self) -> Card:
        card = Card("Fetching", "The SEC's figures for every company")
        row = QHBoxLayout()
        row.setSpacing(SPACE_M)
        self._fetch_button = button("Fetch fundamentals", "primary", "ph.cloud-arrow-down",
                                    on_click=self.fetch_fundamentals)
        self._stop_button = button("Stop", icon_name="ph.stop", on_click=self.stop)
        self._stop_button.setEnabled(False)
        row.addWidget(self._fetch_button, 1)
        row.addWidget(self._stop_button)
        card.body.addLayout(row)
        self._cash_button = button("Fetch cash flows", icon_name="ph.cloud-arrow-down",
                                   on_click=self.fetch_cash_flows)
        card.body.addWidget(self._cash_button)
        self._identity_note = Note("ph.info", "info", width=_NOTE_WIDTH)
        self._identity_note.set_text(NO_IDENTITY + ".")
        card.body.addWidget(self._identity_note)              # attach before showing
        self._identity_note.setVisible(not self._service.has_identity)
        self._progress = Note("ph.info", "info", width=_NOTE_WIDTH)
        card.body.addWidget(self._progress)
        self._progress.setVisible(False)
        self._stored = Note("ph.database", "info", width=_NOTE_WIDTH)
        card.body.addWidget(self._stored)
        self._stored.setVisible(False)
        return card

    def _build_reading(self) -> Card:
        card = Card("Reading the screen")
        note = Note("ph.info", "info", width=_NOTE_WIDTH, reading=True)
        note.set_text(_READING)
        card.body.addWidget(note)
        return card

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt override)
        super().resizeEvent(event)
        self._fit_columns()

    def _fit_columns(self) -> None:
        narrow = self._table_card.width() < _WIDE
        for i, (text, _side, _key) in enumerate(COLUMNS):
            if text in _WIDE_ONLY:
                self._table.setColumnHidden(i, narrow)
        self._table.fix_column(len(COLUMNS) - 1, _NOTES_WIDTH if narrow else 170)

    # ---------------------------------------------------------- lifecycle
    def on_show(self) -> None:
        """Read every time: Movers may have stored a session since."""
        self.read()

    def on_hide(self) -> None:
        self._state_store.save(_STATE_KEY, {
            "filters": self._filters.saved(), "sort": self._sort,
            "descending": self._descending})

    @property
    def view(self) -> ScreenerView | None:
        return self._view

    @property
    def matches(self) -> list[ScreenRow]:
        """Every company that passes, in the table's order."""
        return list(self._rows)

    @property
    def filters(self) -> Filters:
        """The filters last applied."""
        return self._filters

    @property
    def running(self) -> bool:
        return self._chain.running

    # ---------------------------------------------------------------- read
    def read(self) -> None:
        """Public: read the screen from the store (no network)."""
        self._token += 1
        token = self._token
        self._header.set_status("Reading the store…")
        self._tasks.submit(self._service.view, on_done=lambda view: self._on_view(token, view),
                           on_error=lambda exc: self._on_failed(token, exc))

    def _on_view(self, token: int, view: ScreenerView) -> None:
        if token != self._token:
            return
        if view is not self._view:
            self._view = view
            self._tips.clear()
            self._fill_sectors()
        fetched = f" · figures fetched {view.frames_fetched:%Y-%m-%d}" if view.frames_fetched else ""
        self._header.set_status(f"The session of {view.day}{fetched}")
        stored = [] if not view.note else [view.note[:1].upper() + view.note[1:] + "."]
        if view.to_fetch:
            stored.append(f"{view.to_fetch:,} cash flows and net incomes need the companies' own "
                          f"filings: press Fetch cash flows ({_minutes(view.to_fetch)}).")
        self._stored.set_text(" ".join(stored))
        self._stored.setVisible(bool(stored))
        self._render()

    def _on_failed(self, token: int, exc: Exception) -> None:
        if token != self._token:
            return
        self._view = self._selection = None
        self._rows = []
        empty = isinstance(exc, NotStoredError)
        self._empty.set_text(*((exc.missing, exc.fix[:1].upper() + exc.fix[1:] + ".") if empty
                               else ("Couldn't read the screen", str(exc))))
        self._stack.setCurrentWidget(self._empty)
        self._count.setText("")
        self._stored.setVisible(False)
        self._header.set_status(str(exc), error=not empty)

    # ------------------------------------------------------------- filters
    def _read_filters(self) -> Filters:
        """The filters as typed. Raises ``ValueError`` naming the field."""
        ranges = {}
        for key, pair in self._fields.items():
            ends = [self._end(key, field) for field in pair]
            if None not in ends and ends[0] > ends[1]:
                raise pair[0].fail(f"{MEASURES[key]}'s min is above its max")
            if ends != [None, None]:
                ranges[key] = tuple(ends)
        return Filters(ranges, self._filters.divisions, self._filters.groups,
                       self._blank.isChecked())

    @staticmethod
    def _end(key: str, field: Field) -> float | None:
        if key != "cap":
            value = field.number(0.01 if key == "growth" else 1.0, allow_blank=True)
            if value is not None and not math.isfinite(value):      # "nan" and "inf" parse
                raise field.fail(f"{MEASURES[key]} needs a number")
            return value
        if not field.text():
            field.set_text("")
            return None
        try:
            return amount(field.text())
        except ValueError as exc:
            raise field.fail(f"Market cap: {exc}") from None

    def _on_edited(self) -> None:
        """A field changed: apply it, or say what's wrong and keep the last."""
        for pair in self._fields.values():
            for field in pair:
                if field.edit.property("invalid"):
                    field.set_text(field.edit.text())
        try:
            self._filters = self._read_filters()
        except ValueError as exc:
            self._wrong = f"{exc}. The table still shows the last filters."
            self._count.setToolTip("")
            self._count.setText(self._wrong)
            return
        self._wrong = ""
        self._pick_none()
        self._render()

    def set_filters(self, filters: Filters) -> None:
        """Public: show and apply ``filters``."""
        self._filters = filters
        self._show_filters(filters)
        self._fill_sectors()
        self._render()

    def clear(self) -> None:
        """Public: no filters at all, the $300M minimum included."""
        self._pick_none()
        self.set_filters(Filters())

    def _show_filters(self, filters: Filters) -> None:
        self._wrong = ""
        for key, pair in self._fields.items():
            for field, end in zip(pair, filters.ranges.get(key, (None, None)), strict=True):
                field.set_text("" if end is None else amount_text(end) if key == "cap" else
                               f"{100 * end if key == 'growth' else end:.12g}")
        self._blank.blockSignals(True)
        self._blank.setChecked(filters.blank_checks)
        self._blank.blockSignals(False)

    def _fill_sectors(self) -> None:
        """The menu of divisions, each with its major groups, and the button's text."""
        menu, f = self._sector_menu, self._filters
        for old in menu.findChildren(QMenu):       # clear() leaves the submenus
            old.deleteLater()
        menu.clear()
        menu.addAction("Every sector", lambda: self.set_sectors((), ()))
        menu.addSeparator()
        for division, groups in (self._view.screen.sectors() if self._view else {}).items():
            sub = menu.addMenu(division)
            self._add_choice(sub, f"All of {division}", division in f.divisions,
                             lambda on, d=division: self._toggle_sector(d, "", on))
            sub.addSeparator()
            for group in groups:
                self._add_choice(sub, group, group in f.groups,
                                 lambda on, g=group: self._toggle_sector("", g, on))
        chosen = sorted(f.divisions | f.groups)
        self._sector_button.setText("Every sector" if not chosen else chosen[0]
                                    if len(chosen) == 1 and len(chosen[0]) <= 24
                                    else f"{len(chosen)} sector" + "s" * (len(chosen) > 1))
        self._sector_button.setToolTip("\n".join(chosen))

    @staticmethod
    def _add_choice(menu: QMenu, text: str, on: bool, toggled) -> None:
        action = QAction(text, menu)
        action.setCheckable(True)
        action.setChecked(on)
        action.toggled.connect(toggled)
        menu.addAction(action)

    def _toggle_sector(self, division: str, group: str, on: bool) -> None:
        divisions, groups = set(self._filters.divisions), set(self._filters.groups)
        for names, name in ((divisions, division), (groups, group)):
            if name:
                (names.add if on else names.discard)(name)
        self.set_sectors(divisions, groups)

    def set_sectors(self, divisions, groups) -> None:
        """Public: keep companies in any of these; none chosen is every one."""
        self._pick_none()
        self._filters = Filters(self._filters.ranges, frozenset(divisions), frozenset(groups),
                                self._filters.blank_checks)
        self._fill_sectors()
        self._render()

    # ------------------------------------------------------- saved screens
    def _screens_stored(self) -> dict:
        return self._state_store.load(_SCREENS_KEY)

    def _list_screens(self, current: str = _NO_SCREEN) -> None:
        self._screens.select.blockSignals(True)
        self._screens.select.set_items([_NO_SCREEN, *sorted(self._screens_stored())], current)
        self._screens.select.blockSignals(False)

    def _pick_none(self) -> None:
        """The filters are no longer the saved screen's: don't name it."""
        if self._screens.current() != _NO_SCREEN:
            self._list_screens()

    def _save_dialog(self) -> None:
        current = self._screens.current()
        name, ok = QInputDialog.getText(self, "Save screen", "Name",
                                        text="" if current == _NO_SCREEN else current)
        if ok:
            self.save_screen(name)

    def save_screen(self, name: str) -> None:
        """Public: keep the filters under ``name``, replacing one of that name."""
        name = name.strip()
        try:
            if name in ("", _NO_SCREEN):
                raise ValueError("A saved screen needs a name")
            self._filters = self._read_filters()
        except ValueError as exc:
            self._header.set_status(f"{exc}.", error=True)
            return
        screens = self._screens_stored()
        verb = "Replaced" if name in screens else "Saved"
        self._state_store.save(_SCREENS_KEY, {**screens, name: self._filters.saved()})
        self._list_screens(name)
        self._header.set_status(f"{verb} the screen {name}.")

    def load_screen(self, name: str) -> None:
        """Public: apply the saved screen ``name``."""
        if name == _NO_SCREEN:
            return
        try:
            filters = Filters.from_saved(self._screens_stored().get(name))
        except ValueError as exc:
            self._header.set_status(f"Couldn't load {name}: {exc}.", error=True)
            return
        self.set_filters(filters)

    def delete_screen(self) -> None:
        """Public: delete the saved screen picked; the filters stay."""
        name, screens = self._screens.current(), self._screens_stored()
        if name in screens:
            del screens[name]
            self._state_store.save(_SCREENS_KEY, screens)
            self._list_screens()
            self._header.set_status(f"Deleted the screen {name}.")

    # -------------------------------------------------------------- render
    def sort_by(self, column: int) -> None:
        """Public: sort by a column, or turn it round if it's the one."""
        key = COLUMNS[column][2]
        if not key:
            return
        self._descending = (not self._descending if key == self._sort
                            else key not in _TEXT_KEYS)
        self._sort = key
        self._mark_sorted()
        self._render()

    def _mark_sorted(self) -> None:
        for i, (text, _side, key) in enumerate(COLUMNS):
            arrow = (" ↓" if self._descending else " ↑") if key == self._sort else ""
            self._table.horizontalHeaderItem(i).setText(text + arrow)

    def _render(self) -> None:
        view = self._view
        if view is None:
            return
        screen = view.screen
        self._selection = screen.select(self._filters)
        order = screen.order(self._selection.rows, self._sort, self._descending)
        self._rows = [screen.rows[i] for i in order]
        left_out = self._selection.left_out()
        if not self._rows:
            why = left_out or "Widen a range, or choose more sectors."
            if ("pcf", NEEDS_FETCH) in self._selection.missing and view.to_fetch:
                why = ("P/CF needs each company's cash flows: press Fetch cash flows "
                       f"({_minutes(view.to_fetch)}). " + why)
            self._empty.set_text("No company passes the filters", why)
            self._stack.setCurrentWidget(self._empty)
            self._count.setText(self._wrong)
            return
        text = f"{len(self._rows):,} of {len(screen.rows):,} stocks match."
        if len(self._rows) > SHOWN:
            text += f" The first {SHOWN} are listed; the export has them all."
        self._count.setText(self._wrong or f"{text} {self._selection.left_out(3)}".strip())
        self._count.setToolTip(left_out)                 # every reason
        self._fit_columns()
        self._table.set_rows([_cells(r) for r in self._rows[:SHOWN]],
                             [self._tips_of(i) for i in order[:SHOWN]])
        self._stack.setCurrentWidget(self._table)

    def _tips_of(self, index: int) -> list[str]:
        index = int(index)
        if index not in self._tips:
            self._tips[index] = _tooltips(self._view.screen.rows[index], self._view)
        return self._tips[index]

    def open_description(self, row: int) -> None:
        """Public: the Description page on the row's ticker."""
        if 0 <= row < min(len(self._rows), SHOWN):
            self._shell.navigate("Description").show_ticker(self._rows[row].ticker)

    # -------------------------------------------------------------- export
    def _export_dialog(self, kind: str) -> None:
        if not self._rows:
            self._header.set_status("No companies to export.", error=True)
            return
        name = f"screen_{self._view.day}.{kind.lower()}"
        path, _filter = QFileDialog.getSaveFileName(
            self, f"Export the screen as {kind}", str(Path.home() / name),
            f"{kind} files (*.{kind.lower()})")
        if path:
            self.export(Path(path))

    def export(self, path: Path) -> None:
        """Public: every match, as JSON for a .json path, else CSV."""
        view, rows = self._view, list(self._rows)
        if view is None or not rows:
            self._header.set_status("No companies to export.", error=True)
            return
        about = {"session": view.day.isoformat(), "filters": self._filters.saved(),
                 "sorted_by": self._sort, "descending": self._descending, **{
                     name: at.isoformat(sep=" ", timespec="seconds") if at else None
                     for name, at in (("figures_fetched", view.frames_fetched),
                                      ("industries_fetched", view.industries_fetched))}}
        json_wanted = path.suffix.lower() == ".json"
        self._tasks.submit(lambda: write_json(rows, path, about) if json_wanted
                           else write_csv(rows, path),
                           on_done=lambda p: self._header.set_status(
                               f"Exported {len(rows):,} companies to {p.name}."),
                           on_error=lambda exc: self._header.set_status(
                               f"Couldn't export: {exc}", error=True))

    # ------------------------------------------------------------- fetching
    def fetch_fundamentals(self) -> None:
        """Public: the SEC frames a week old, and new industry codes."""
        self._start(self._service.fundamentals_steps, "Fetching fundamentals")

    def fetch_cash_flows(self) -> None:
        """Public: one request for each figure the frames can't settle."""
        self._start(self._service.cash_flow_steps, "Fetching cash flows")

    def stop(self) -> None:
        """Public: stop after the request under way; the rest resumes."""
        self._chain.stop()

    def _start(self, plan, verb: str) -> None:
        if self._chain.start(plan, verb):
            self._set_buttons()

    def _on_finished(self, message: str, error: bool) -> None:
        self._set_buttons()
        self._progress_text(message)
        if error:
            _logger.warning("%s", message)
        self.read()

    def _set_buttons(self) -> None:
        running = self._chain.running
        self._fetch_button.setEnabled(not running)
        self._cash_button.setEnabled(not running)
        self._stop_button.setEnabled(running)

    def _progress_text(self, text: str) -> None:
        self._progress.set_text(text)
        self._progress.setVisible(True)


def _saved_filters(saved) -> Filters:
    try:
        return DEFAULT_FILTERS if saved is None else Filters.from_saved(saved)
    except ValueError as exc:
        _logger.warning("the last filters can't be read, so the default is used: %s", exc)
        return DEFAULT_FILTERS


def _minutes(requests: int) -> str:
    minutes = max(1, round(requests * REQUEST_S / 60))
    return (f"{requests:,} request{'s' * (requests != 1)}, about {minutes} "
            f"minute{'s' * (minutes != 1)}")


def _cells(r: ScreenRow) -> list:
    def cell(key: str):
        value = r.values[key]
        if value.value is None:
            return (value.reason if value.reason == "n/m" else "—", PALETTE.muted)
        return cap_text(r.cap) if key == "cap" else _FORMATS[key].format(value.value)

    return [r.ticker, r.name or "—", r.group or r.division or "—", f"{r.close:,.2f}",
            *(cell(k) for k in MEASURES), str(r.through or "—"), "; ".join(r.notes)]


def _tooltips(r: ScreenRow, view: ScreenerView) -> list[str]:
    sector = (f"SIC {r.sic}: {r.group}, in {r.division}" if r.group else
              f"SIC {r.sic}: {r.division}" if r.division else
              "No industry code stored: press Fetch fundamentals" if view.industries_fetched is None
              else "The SEC's quarterly files have no industry code for this company yet")
    whole = "\n".join((r.name or "No name stored", sector, f"Close {r.close:,.2f}",
                       f"Figures to {r.through or '—'}"))
    return [f"{r.ticker} · CIK {r.cik}" if r.cik is not None else r.ticker, whole, sector,
            f"The close of {view.day}", *(explain(r, k) for k in MEASURES),
            "The newest period end in the SEC's frames", "; ".join(r.notes)]
