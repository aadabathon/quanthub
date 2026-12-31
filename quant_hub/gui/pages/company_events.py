"""Events (EVT, D148): companies' filings, insiders' trades, dividends,
splits and short interest on one timeline, with what's ahead (the design is
``data/company_events.py``).

Godel lists EVT as "coming soon"; this is Quant Hub's.

- **The companies:** tickers or CIKs, or the Markets watchlist. "Show"
  reads the store with no network. "Fetch" runs each company's SEC index
  and insiders, then Massive's dividends and short interest, as steps
  (``StepChain``), with progress and "Stop"; a part without its setting is
  skipped with a note.
- **Next up:** per company, the next results (estimated), ex-dividend and
  pay dates, the annual meeting and any split.
- **The timeline,** newest first: the date, the time in New York and the
  session that saw it, the company, the category, what, and the detail.
  Ahead rows say "ahead", estimates "estimated"; warnings are tinted. A
  double-click opens an insider row on INS and any other on EDGAR.
- **Filters:** the window (7 to 365 days back, 30 or 90 ahead), the
  categories, and insiders' open-market trades or every filing.
- **Not stored:** what each company lacks, with the fetch that fills it.

Threading: each read is one TaskRunner job with a token; the fetch is the
chain's. Filtering by category is in memory, on the GUI thread.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date

from PySide6.QtCore import QUrl
from PySide6.QtGui import QAction, QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QHeaderView, QMenu, QStackedWidget

from quant_hub.data.company_events import (
    CATEGORIES,
    DEFAULT_CATEGORIES,
    ESTIMATE_ABOUT,
    NEXT_KINDS,
    Event,
)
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
)
from quant_hub.gui.pages.base import ScrollPage, saved_grid
from quant_hub.gui.step_chain import StepChain
from quant_hub.gui.theme import PALETTE, SIDE_PANEL_WIDTH, SPACE_L, SPACE_M
from quant_hub.services.company_events import (
    AHEAD_DAYS,
    BACK_DAYS,
    DEFAULT_AHEAD,
    DEFAULT_BACK,
    CompanyEventsService,
    Timeline,
    fatal,
    identifiers,
)
from quant_hub.storage.state_store import ViewStateStore
from quant_hub.tasks import TaskRunner

_logger = logging.getLogger(__name__)

_STATE_KEY = "company_events"
_INNER = SIDE_PANEL_WIDTH - 2 * SPACE_L - 6
_HALF = (_INNER - SPACE_M) // 2
_NOTE_WIDTH = SIDE_PANEL_WIDTH - 2 * SPACE_L
_ROW = 28
ENTERED, WATCHLIST = "Companies entered", "Markets watchlist"
SCOPES = (ENTERED, WATCHLIST)
BACK = {f"{d} days": d for d in BACK_DAYS}
AHEAD = {f"{d} days": d for d in AHEAD_DAYS}
OPEN_MARKET, EVERY = "Open market", "All filings"
INSIDER_VIEWS = (OPEN_MARKET, EVERY)
COLUMNS = [("Date", "left"), ("Time", "left"), ("Company", "left"), ("Category", "left"),
           ("What", "left"), ("Detail", "left")]
NEXT_COLUMNS = [("When", "left"), ("Company", "left"), ("What", "left"), ("Detail", "left")]
AHEAD_INK, WARNING_INK = PALETTE.series_light, PALETTE.warning
NOTHING_AHEAD = ("Nothing ahead stored", "Enter companies on the right, or Fetch.")
NOT_STORED = "Show reads the store; what's missing is named here."
ABOUT = (
    "Times are EDGAR's acceptance times in New York: before 09:30 the open reacts, after "
    "16:00 the next session. One row per filing, under its weightiest 8-K item; "
    "prospectuses are one row a day. Insiders: one row per Form 4, amendments in place of "
    "their originals, open-market trades unless All filings. " + ESTIMATE_ABOUT)


def day_text(day: date) -> str:
    return f"{day:%Y-%m-%d} {day:%a}"


def when_text(day: date, today: date) -> str:
    """"Mon Dec 8 · in 5 days"."""
    days = (day - today).days
    away = ("today" if days == 0 else "tomorrow" if days == 1
            else f"in {days} days" if days > 1 else f"{-days} days ago, not filed yet")
    return f"{day:%a %b} {day.day} · {away}"


def time_text(event: Event) -> str:
    if event.estimated:
        return "estimated"
    if event.time:
        return f"{event.time} {event.session}"
    return "ahead" if event.ahead else ""


class EventsPage(ScrollPage):
    def __init__(self, shell, service: CompanyEventsService, tasks: TaskRunner,
                 state_store: ViewStateStore, spacing_scale: float = 1.0) -> None:
        super().__init__()
        self._shell = shell
        self._service = service
        self._tasks = tasks
        self._state_store = state_store
        self._open_url: Callable[[str], object] = lambda url: QDesktopServices.openUrl(QUrl(url))
        saved = state_store.load(_STATE_KEY)
        self._view: Timeline | None = None
        self._shown: list[Event] = []         # the timeline's rows, after the filter
        self._token = 0
        self._shown_once = False
        chosen = saved.get("categories")
        self._categories = ({c for c in chosen if c in CATEGORIES}
                            if isinstance(chosen, list) else set(DEFAULT_CATEGORIES))
        self._chain = StepChain(tasks, fatal, self, spacing_scale)
        self._chain.progress.connect(self._progress_text)
        self._chain.finished.connect(self._on_finished)

        self._header = PageHeader(
            "Events", "EVT: companies' filings, insiders' trades, dividends and what's "
                      "ahead, on one timeline")
        self.body.addWidget(self._header)
        grid = CardGrid()
        grid.add_column([("next", self._build_next(), None),
                         ("timeline", self._build_timeline(), 24)], x=0, w=9)
        grid.add_column([("companies", self._build_companies(saved), None),
                         ("stored", self._build_stored(), None),
                         ("about", self._build_about(), None)],
                        x=9, w=3, min_width=SIDE_PANEL_WIDTH)
        self._grid = saved_grid(grid, state_store, f"{_STATE_KEY}.cards")
        self.body.addWidget(grid, 1)

    # ------------------------------------------------------------- building
    def _build_next(self) -> Card:
        self._next_card = Card("Next up", "")
        self._next_stack = QStackedWidget()
        self._next = DataTable(NEXT_COLUMNS, stretch=3, row_height=_ROW)
        self._next.cellDoubleClicked.connect(lambda row, _col: self._open_next(row))
        self._next_empty = EmptyState("ph.calendar-blank", *NOTHING_AHEAD)
        self._next_stack.addWidget(self._next)
        self._next_stack.addWidget(self._next_empty)
        self._next_stack.setCurrentWidget(self._next_empty)
        self._next_stack.setMinimumHeight(4 * _ROW + 44)
        self._next_card.body.addWidget(self._next_stack)
        return self._next_card

    def _build_timeline(self) -> Card:
        self._table_card = Card("Timeline", "")
        self._category_button = button("", icon_name="ph.funnel")
        self._category_menu = QMenu(self._category_button)
        self._category_button.setMenu(self._category_menu)
        self._fill_category_menu()
        self._table_card.add_action(self._category_button)
        self._table_card.add_action(button("Open on EDGAR", icon_name="ph.arrow-square-out",
                                           on_click=self.open_selected))
        self._table_stack = QStackedWidget()
        self._table = DataTable(COLUMNS, stretch=5, row_height=_ROW)
        # What and Detail share the room the first four leave (1280 px too).
        self._table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        self._table.cellDoubleClicked.connect(lambda row, _col: self.open_row(row))
        self._table_empty = EmptyState("ph.calendar-check", "No companies yet",
                                       "Enter tickers or CIKs on the right, or pick the "
                                       "Markets watchlist.")
        self._table_stack.addWidget(self._table)
        self._table_stack.addWidget(self._table_empty)
        self._table_stack.setCurrentWidget(self._table_empty)
        self._table_stack.setMinimumHeight(14 * _ROW + 40)
        self._table_card.body.addWidget(self._table_stack, 1)
        return self._table_card

    def _build_companies(self, saved: dict) -> Card:
        card = Card("Companies", "From the store; Fetch adds what's missing")
        scope, back, ahead, insiders = (saved.get("scope"), saved.get("back"),
                                        saved.get("ahead"), saved.get("insiders"))
        self._scope = SelectField("Show", list(SCOPES), scope if scope in SCOPES else ENTERED,
                                  _INNER)
        self._scope.select.current_changed.connect(lambda _v: self._scope_changed())
        card.body.addWidget(self._scope)
        self._identifiers = Field("Tickers or CIKs", saved.get("identifiers", ""), _INNER,
                                  placeholder="e.g. MSFT AAPL", uppercase=True)
        self._identifiers.committed.connect(self.show)
        card.body.addWidget(self._identifiers)
        row = QHBoxLayout()
        row.setSpacing(SPACE_M)
        row.addWidget(button("Show", "primary", "ph.magnifying-glass", on_click=self.show), 1)
        self._fetch_button = button("Fetch", icon_name="ph.cloud-arrow-down",
                                    on_click=self.fetch)
        self._fetch_button.setToolTip("Each company's SEC filing index and insider filings, "
                                      "then its dividends and short interest from Massive")
        row.addWidget(self._fetch_button, 1)
        card.body.addLayout(row)
        self._stop_button = button("Stop", icon_name="ph.stop", on_click=self._chain.stop)
        self._stop_button.setEnabled(False)
        card.body.addWidget(self._stop_button)
        window = QHBoxLayout()
        window.setSpacing(SPACE_M)
        self._back = SelectField("Back", list(BACK), back if back in BACK
                                 else f"{DEFAULT_BACK} days", _HALF)
        self._ahead = SelectField("Ahead", list(AHEAD), ahead if ahead in AHEAD
                                  else f"{DEFAULT_AHEAD} days", _HALF)
        for select in (self._back, self._ahead):
            select.select.current_changed.connect(lambda _v: self._reload())
            window.addWidget(select)
        window.addStretch(1)
        card.body.addLayout(window)
        self._insiders = SelectField("Insiders", list(INSIDER_VIEWS),
                                     insiders if insiders in INSIDER_VIEWS else OPEN_MARKET,
                                     _INNER)
        self._insiders.select.current_changed.connect(lambda _v: self._reload())
        card.body.addWidget(self._insiders)
        missing = [text for text, have in (
            ('[sec] identity = "Your Name you@example.com"', self._service.has_identity),
            ('[massive] key = "…"', self._service.has_key)) if not have]
        self._settings_note = Note("ph.info", "info", width=_NOTE_WIDTH)
        self._settings_note.set_text(
            "Fetching needs " + " and ".join(missing) + " in settings.toml (then restart); "
            "Fetch skips the parts without theirs. What's stored shows either way."
            if missing else "")
        card.body.addWidget(self._settings_note)              # attach before showing
        self._settings_note.setVisible(bool(missing))
        self._progress = Note("ph.info", "info", width=_NOTE_WIDTH)
        card.body.addWidget(self._progress)
        self._progress.setVisible(False)
        self._scope_changed(reload=False)
        return card

    def _build_stored(self) -> Card:
        self._stored_card = Card("Not stored", "What each company lacks, and the fetch")
        self._stored_note = Note("ph.info", "info", width=_NOTE_WIDTH, reading=True)
        self._stored_text = NOT_STORED
        self._stored_note.set_text(self._stored_text)
        self._stored_card.body.addWidget(self._stored_note)
        return self._stored_card

    def _build_about(self) -> Card:
        card = Card("How it reads", "")
        note = Note("ph.info", "info", width=_NOTE_WIDTH, reading=True)
        note.set_text(ABOUT)
        card.body.addWidget(note)
        return card

    def _fill_category_menu(self) -> None:
        menu = self._category_menu
        menu.clear()
        menu.addAction("Every category but News",
                       lambda: self.set_categories(DEFAULT_CATEGORIES))
        menu.addAction("Every category", lambda: self.set_categories(CATEGORIES))
        menu.addAction("Warnings and results",
                       lambda: self.set_categories(("Warnings", "Results")))
        menu.addSeparator()
        for category in CATEGORIES:
            action = QAction(category, menu)
            action.setCheckable(True)
            action.setChecked(category in self._categories)
            action.toggled.connect(lambda on, c=category: self._toggle_category(c, on))
            menu.addAction(action)
        count = len(self._categories)
        self._category_button.setText(
            "Every category" if count == len(CATEGORIES) else
            "Every category but News" if self._categories == set(DEFAULT_CATEGORIES) else
            next(iter(self._categories)) if count == 1 else
            f"{count} of {len(CATEGORIES)} categories")

    # ---------------------------------------------------------- lifecycle
    def on_show(self) -> None:
        if not self._shown_once:
            self._shown_once = True
            if self._watchlist() or self._identifiers.text():
                self.show()

    def on_hide(self) -> None:
        self._state_store.save(_STATE_KEY, {
            "identifiers": self._identifiers.text(), "scope": self._scope.current(),
            "back": self._back.current(), "ahead": self._ahead.current(),
            "insiders": self._insiders.current(),
            "categories": [c for c in CATEGORIES if c in self._categories]})

    @property
    def timeline(self) -> Timeline | None:
        return self._view

    @property
    def fetching(self) -> bool:
        return self._chain.running

    @property
    def shown(self) -> list[Event]:
        """Public for tests: the timeline's rows after the filter."""
        return list(self._shown)

    def table_rows(self) -> list[list[str]]:
        """Public for tests: the timeline's text."""
        return [[self._table.item(r, c).text() for c in range(len(COLUMNS))]
                for r in range(self._table.rowCount())]

    def next_rows(self) -> list[list[str]]:
        return [[self._next.item(r, c).text() for c in range(len(NEXT_COLUMNS))]
                for r in range(self._next.rowCount())]

    def stored_text(self) -> str:
        """Public for tests: the Not stored card's text."""
        return self._stored_text

    # --------------------------------------------------------------- show
    def _watchlist(self) -> bool:
        return self._scope.current() == WATCHLIST

    def _scope_changed(self, reload: bool = True) -> None:
        self._identifiers.setEnabled(not self._watchlist())
        if reload:
            self._reload()

    def _reload(self) -> None:
        # Once something was asked for, even if it failed: a failed watchlist
        # mustn't stay on the page after a switch back to the companies entered.
        if self._token or self._watchlist():
            self.show()

    def show_ticker(self, ticker: str) -> None:
        """Public: show ``ticker`` from the store (other pages' shortcuts)."""
        self._scope.select.set_current(ENTERED)
        self._identifiers.set_text(ticker)
        self.show()

    def show(self) -> None:
        """Public: the timeline from the store."""
        names = identifiers(self._identifiers.text())
        use_watchlist = self._watchlist()
        if not names and not use_watchlist:
            self._header.set_status("Enter a ticker or CIK, or pick the Markets watchlist.",
                                    error=True)
            return
        back, ahead = BACK[self._back.current()], AHEAD[self._ahead.current()]
        every = self._insiders.current() == EVERY
        self._token += 1
        token = self._token
        self._header.set_status("Reading the store…")
        self._tasks.submit(lambda: self._service.load(names, back, ahead, every, use_watchlist),
                           on_done=lambda view: self._on_done(token, view),
                           on_error=lambda exc: self._on_failed(token, exc))

    def fetch(self) -> None:
        """Public: fetch what each company lacks (Review G)."""
        names = identifiers(self._identifiers.text())
        use_watchlist = self._watchlist()
        if self._chain.start(lambda: self._service.plan(names, use_watchlist),
                             "Fetching events"):
            self._set_buttons()

    def _on_finished(self, message: str, error: bool) -> None:
        self._set_buttons()
        self._progress_text(message)
        if error:
            self._header.set_status(message, error=True)
        if self._identifiers.text() or self._watchlist():
            self.show()

    def _set_buttons(self) -> None:
        self._fetch_button.setEnabled(not self._chain.running)
        self._stop_button.setEnabled(self._chain.running)

    def _progress_text(self, text: str) -> None:
        self._progress.set_text(text)
        self._progress.setVisible(True)

    def _on_failed(self, token: int, exc: Exception) -> None:
        if token != self._token:
            return
        self._view = None
        self._shown = []
        why = str(exc)
        for card, stack, empty in ((self._next_card, self._next_stack, self._next_empty),
                                   (self._table_card, self._table_stack, self._table_empty)):
            card.set_subtitle("")
            empty.set_text("Couldn't show the events", why)
            stack.setCurrentWidget(empty)
        self._set_stored_text(NOT_STORED)
        self._header.set_status(why, error=True)
        _logger.warning("events: %s", exc)

    def _on_done(self, token: int, view: Timeline) -> None:
        if token != self._token:
            return
        self._view = view
        names = ", ".join(c.company for c in view.companies[:6])
        more = len(view.companies) - 6
        scope = names + (f" and {more} more" if more > 0 else "")
        self._header.set_status(
            f"{'The Markets watchlist: ' if view.watchlist else ''}{scope} · "
            f"{len(view.events):,} rows from the store")
        self._render_next(view)
        self._render_table()
        self._render_stored(view)

    # ------------------------------------------------------------ render
    def _render_next(self, view: Timeline) -> None:
        if not view.next_up:
            self._next_card.set_subtitle("")
            self._next_empty.set_text(*NOTHING_AHEAD)
            self._next_stack.setCurrentWidget(self._next_empty)
            return
        rows, tips = [], []
        for e in view.next_up:
            what = NEXT_KINDS.get(e.kind, e.what)
            rows.append([(when_text(e.day, view.today), AHEAD_INK), e.company,
                         "Results (estimated)" if e.estimated else what, e.detail or e.what])
            tips.append([ESTIMATE_ABOUT if e.estimated else e.source] + [e.what] * 3)
        self._next.set_rows(rows, tips)
        self._next_stack.setMinimumHeight(max(4, min(len(rows), 10)) * _ROW + 44)
        self._next_stack.setCurrentWidget(self._next)
        self._next_card.set_subtitle(f"Within {(view.end - view.today).days} days: results, "
                                     "dividends, meetings and splits")

    def _render_table(self) -> None:
        view = self._view
        if view is None:
            return
        self._shown = [e for e in view.events if e.category in self._categories]
        if not view.events:
            self._table_card.set_subtitle("")
            self._table_empty_text("Nothing stored in the window",
                                   "Fetch adds what's missing (see Not stored).")
            return
        rows, tips = [], []
        for e in self._shown:
            date_cell = (day_text(e.day), AHEAD_INK) if e.ahead else day_text(e.day)
            ink = WARNING_INK if e.warning else None
            category = (e.category, ink) if ink else e.category
            what = (e.what, ink) if ink else e.what
            rows.append([date_cell, time_text(e), e.company, category, what, e.detail])
            reacts = (f" · the {e.reacting:%a %b} {e.reacting.day} session reacts"
                      if e.reacting else "")
            where = ("double-click for INS" if e.kind == "insider" else
                     "double-click to open the article" if e.kind == "news" else
                     "double-click to open on EDGAR" if e.link else e.source)
            tip = f"{e.what} · {e.detail}" if e.detail else e.what
            tips.append([f"{e.source}{reacts}", (ESTIMATE_ABOUT if e.estimated else
                                                 f"{time_text(e)}{reacts}"),
                         e.company, e.category, f"{tip} · {where}", f"{tip} · {where}"])
        self._table.set_rows(rows, tips)
        self._table.scrollToTop()
        if self._shown:
            self._table_stack.setCurrentWidget(self._table)
        else:
            self._table_empty_text("No rows in the chosen categories",
                                   f"{len(view.events):,} rows in others: the filter "
                                   "above picks.")
        ahead = sum(1 for e in self._shown if e.ahead)
        hidden = len(view.events) - len(self._shown)
        self._table_card.set_subtitle(
            f"{view.start:%b} {view.start.day}, {view.start.year} to {view.end:%b} "
            f"{view.end.day}, {view.end.year} · {len(self._shown):,} rows, {ahead:,} ahead"
            + (f" · {hidden:,} in categories not shown" if hidden else ""))

    def _table_empty_text(self, title: str, text: str) -> None:
        self._table_empty.set_text(title, text)
        self._table_stack.setCurrentWidget(self._table_empty)

    def _render_stored(self, view: Timeline) -> None:
        lines = [f"{c.company}: {gap}" for c in view.companies for gap in c.gaps]
        lines += list(view.notes)
        self._set_stored_text("\n".join(lines) if lines else
                              "Everything EVT reads is stored for these companies.")

    def _set_stored_text(self, text: str) -> None:
        self._stored_text = text
        self._stored_note.set_text(text)

    # ------------------------------------------------------------ filters
    def set_categories(self, categories) -> None:
        """Public: show only these categories."""
        self._categories = {c for c in categories if c in CATEGORIES}
        self._fill_category_menu()
        self._render_table()

    def _toggle_category(self, category: str, on: bool) -> None:
        if on:
            self._categories.add(category)
        else:
            self._categories.discard(category)
        self._fill_category_menu()
        self._render_table()

    # -------------------------------------------------------------- open
    def open_row(self, row: int) -> None:
        """Public: an insider row on INS; any other on EDGAR."""
        if not 0 <= row < len(self._shown):
            return
        event = self._shown[row]
        if event.kind == "insider":
            page = self._shell.navigate("Insiders")
            page.show_ticker(event.company)
        elif event.link:
            self._open_url(event.link)

    def open_selected(self) -> None:
        """Public: the selected row's filing on EDGAR."""
        row = self._table.selected_row()
        if 0 <= row < len(self._shown) and self._shown[row].link:
            self._open_url(self._shown[row].link)

    def _open_next(self, row: int) -> None:
        if self._view is not None and 0 <= row < len(self._view.next_up):
            link = self._view.next_up[row].link
            if link:
                self._open_url(link)
