"""Movers (MOST): a session's most active, gainers, losers and dollar volume
(S3, D142).

Godel's MOST, on every US stock's day kept in the store
(``data/market_summary.py``) through ``MarketSummaryService``.

- **The table:** the chosen list, with each row's last close, change,
  volume, dollar volume, market cap and sector. Hover a cell for where it
  came from; double-click a row to open the Description page on it.
- **The side panel:** the session, the universe, the market-cap range
  and the count; "Fetch latest", "Backfill two years" and "Stop"; what's
  stored.
- **Fetching** runs one request per task. Between two Massive requests a
  GUI timer waits out the client's spacing, so the worker is free for
  every other page meanwhile (section 6).

Threading: reading a session is a TaskRunner job with a token; each fetch
step is one job.
"""

from __future__ import annotations

import logging
from collections import deque
from datetime import date

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QHBoxLayout, QStackedWidget

from quant_hub.data.market_summary import (
    COUNTS,
    LISTS,
    MOST_ACTIVE,
    STOCKS,
    UNIVERSES,
    Mover,
    rank,
)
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
from quant_hub.gui.pages.description import count_text, money_text
from quant_hub.gui.theme import PALETTE, SIDE_PANEL_WIDTH, SPACE_L, SPACE_M
from quant_hub.services.market_summary import (
    SPACING_S,
    MarketSummaryService,
    MarketView,
    Step,
    StepResult,
    fatal,
)
from quant_hub.storage.state_store import ViewStateStore
from quant_hub.tasks import TaskRunner

_logger = logging.getLogger(__name__)

_STATE_KEY = "movers"
_INNER = SIDE_PANEL_WIDTH - 2 * SPACE_L - 6
_ROW = 28
_NOTE_WIDTH = SIDE_PANEL_WIDTH - 2 * SPACE_L
LATEST = "Latest"
COLUMNS = [("#", "right"), ("Ticker", "left"), ("Name", "left"), ("Last", "right"),
           ("Change", "right"), ("Change %", "right"), ("Volume", "right"),
           ("Dollar volume", "right"), ("Market cap", "right"), ("Sector", "left")]
MIN_CAPS = {"Any": None, "$300M": 3e8, "$2B": 2e9, "$10B": 1e10, "$200B": 2e11}
MAX_CAPS = {"Any": None, "$2B": 2e9, "$10B": 1e10, "$200B": 2e11}
DEFAULT_MIN_CAP = "$2B"
_READING = (
    "Each list ranks one stored session: most active by shares traded, gainers and losers by "
    "the change from the session before (a split between them scales the earlier close), "
    "dollar volume by VWAP × volume. Market cap is the close times the company's latest "
    "SEC cover-page share count; ADRs, companies with several share classes, and counts over "
    "400 days old have none, and a row with none fails any cap filter. Stocks are common "
    "stocks and ADRs; funds add ETFs and ETNs. The sector is the SIC division, where the "
    "SEC profile is stored (Description or Filings).")
_MAX_FAILURES = 3


class MoversPage(ScrollPage):
    def __init__(self, shell: Shell, service: MarketSummaryService, tasks: TaskRunner,
                 state_store: ViewStateStore, spacing_s: float = SPACING_S) -> None:
        super().__init__()
        self._shell = shell
        self._service = service
        self._tasks = tasks
        self._state_store = state_store
        self._spacing_ms = int(spacing_s * 1000)
        saved = state_store.load(_STATE_KEY)
        self._saved = saved
        self._view: MarketView | None = None
        self._shown: list[Mover] = []
        self._token = 0
        self._shown_once = False
        # The fetch chain (section 6).
        self._queue: deque[Step] = deque()
        self._running = False
        self._stopping = False
        self._done = self._total = self._failures = 0
        self._verb = ""
        self._landed = False
        self._tasks_pending = False
        self._which = MOST_ACTIVE
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._next)

        self._header = PageHeader(
            "Movers", "MOST: a session's most active, gainers, losers and dollar volume, from "
                      "every US stock's day")
        self.body.addWidget(self._header)
        grid = CardGrid()
        grid.add_column([("table", self._build_table(saved), None)], x=0, w=9)
        grid.add_column([("filters", self._build_filters(saved), None),
                         ("fetch", self._build_fetch(), None),
                         ("reading", self._build_reading(), None)],
                        x=9, w=3, min_width=SIDE_PANEL_WIDTH)
        self._grid = saved_grid(grid, state_store, f"{_STATE_KEY}.cards")
        self.body.addWidget(grid, 1)

    # ------------------------------------------------------------- building
    def _build_table(self, saved: dict) -> Card:
        self._table_card = Card("Movers", "")
        which = saved.get("list", MOST_ACTIVE)
        self._which = which if which in LISTS else MOST_ACTIVE
        self._lists = SegmentedControl(list(LISTS), self._which)
        self._lists.changed.connect(self._on_list)
        self._table_card.add_action(self._lists)
        self._stack = QStackedWidget()
        self._table = DataTable(COLUMNS, stretch=2, row_height=_ROW)
        self._table.setMinimumHeight(25 * _ROW + 40)
        self._table.cellDoubleClicked.connect(lambda row, _col: self.open_description(row))
        self._empty = EmptyState("ph.chart-line-up", "No sessions stored",
                                 "Press Fetch latest on the right (it needs a Massive key).")
        self._stack.addWidget(self._table)
        self._stack.addWidget(self._empty)
        self._stack.setCurrentWidget(self._empty)
        self._table_card.body.addWidget(self._stack, 1)
        return self._table_card

    def _build_filters(self, saved: dict) -> Card:
        card = Card("Session and filters", "")
        self._session = SelectField("Session", [LATEST], LATEST, _INNER)
        self._session.select.current_changed.connect(lambda _s: self.show())
        universe = saved.get("universe", STOCKS)
        self._universe = SelectField("Universe", list(UNIVERSES),
                                     universe if universe in UNIVERSES else STOCKS, _INNER)
        low, high = saved.get("min_cap", DEFAULT_MIN_CAP), saved.get("max_cap", "Any")
        self._min_cap = SelectField("Minimum market cap", list(MIN_CAPS),
                                    low if low in MIN_CAPS else DEFAULT_MIN_CAP, _INNER)
        self._max_cap = SelectField("Maximum market cap", list(MAX_CAPS),
                                    high if high in MAX_CAPS else "Any", _INNER)
        count = str(saved.get("count", 25))
        self._count = SelectField("Rows", [str(c) for c in COUNTS],
                                  count if count in {str(c) for c in COUNTS} else "25", _INNER)
        for field in (self._universe, self._min_cap, self._max_cap, self._count):
            field.select.current_changed.connect(lambda _v: self._render())
        for field in (self._session, self._universe, self._min_cap, self._max_cap, self._count):
            card.body.addWidget(field)
        return card

    def _build_fetch(self) -> Card:
        card = Card("Fetching", "Massive's market summary, one session per request")
        row = QHBoxLayout()
        row.setSpacing(SPACE_M)
        self._fetch_button = button("Fetch latest", "primary", "ph.cloud-arrow-down",
                                    on_click=self.fetch_latest)
        self._stop_button = button("Stop", icon_name="ph.stop", on_click=self.stop)
        self._stop_button.setEnabled(False)
        row.addWidget(self._fetch_button, 1)
        row.addWidget(self._stop_button, 1)
        card.body.addLayout(row)
        self._backfill_button = button("Backfill two years", icon_name="ph.clock-counter-clockwise",
                                       on_click=self.backfill)
        card.body.addWidget(self._backfill_button)
        self._key_note = Note("ph.info", "info", width=_NOTE_WIDTH)
        self._key_note.set_text('Fetching needs a Massive key: add [massive] key = "…" to '
                                "settings.toml (free at massive.com) and restart. Stored "
                                "sessions show without it.")
        card.body.addWidget(self._key_note)                   # attach before showing
        self._key_note.setVisible(not self._service.has_key)
        self._progress = Note("ph.info", "info", width=_NOTE_WIDTH)
        card.body.addWidget(self._progress)
        self._progress.setVisible(False)
        self._coverage = Note("ph.database", "info", width=_NOTE_WIDTH)
        card.body.addWidget(self._coverage)
        self._coverage.setVisible(False)
        return card

    def _build_reading(self) -> Card:
        card = Card("Reading the lists")
        note = Note("ph.info", "info", width=_NOTE_WIDTH)
        note.set_text(_READING)
        card.body.addWidget(note)
        return card

    # ---------------------------------------------------------- lifecycle
    def on_show(self) -> None:
        if not self._shown_once:
            self._shown_once = True
            self.show()

    def on_hide(self) -> None:
        self._state_store.save(_STATE_KEY, {
            "list": self._which, "universe": self._universe.current(),
            "min_cap": self._min_cap.current(), "max_cap": self._max_cap.current(),
            "count": int(self._count.current())})

    @property
    def view(self) -> MarketView | None:
        return self._view

    @property
    def shown(self) -> list[Mover]:
        """The rows the table shows, in order."""
        return list(self._shown)

    @property
    def running(self) -> bool:
        return self._running

    # --------------------------------------------------------------- show
    def show(self) -> None:
        """Public: read the chosen stored session (no network)."""
        choice = self._session.current()
        day = None if choice in ("", LATEST) else date.fromisoformat(choice)
        self._token += 1
        token = self._token
        self._header.set_status("Reading the stored session…")
        self._tasks.submit(lambda: self._service.view(day),
                           on_done=lambda view: self._on_view(token, view),
                           on_error=lambda exc: self._on_failed(token, exc))

    def _on_view(self, token: int, view: MarketView) -> None:
        if token != self._token:
            return
        self._view = view
        sessions = [d.isoformat() for d in reversed(view.sessions)]
        current = self._session.current()
        self._session.select.blockSignals(True)
        self._session.select.set_items([LATEST, *sessions],
                                       current if current in sessions else LATEST)
        self._session.select.blockSignals(False)
        status = (f"The session of {view.day} · {len(view.movers):,} stocks"
                  + (f" · changes from {view.previous_day}" if view.previous_day else ""))
        self._header.set_status(status)
        self._show_coverage()
        self._render()

    def _on_failed(self, token: int, exc: Exception) -> None:
        if token != self._token:
            return
        self._view = None
        self._shown = []
        self._empty.set_text("No session to show", str(exc))
        self._stack.setCurrentWidget(self._empty)
        self._header.set_status(str(exc), error=not str(exc).startswith("no sessions stored"))
        self._show_coverage()

    def _show_coverage(self) -> None:
        view = self._view
        if view is None:
            self._coverage.setVisible(False)
            return
        c = view.coverage
        parts = [f"{c.sessions:,} sessions stored, {c.first} to {c.last}; {view.missing:,} "
                 "missing in the plan's two years."]
        parts.append(f"Ticker list fetched {view.tickers_fetched:%Y-%m-%d}."
                     if view.tickers_fetched else "No ticker list fetched yet.")
        parts.append(f"SEC share counts fetched {view.frames_fetched:%Y-%m-%d}."
                     if view.frames_fetched else "No SEC share counts fetched yet.")
        if view.note:
            parts.append(view.note[0].upper() + view.note[1:] + ".")
        self._coverage.set_text(" ".join(parts))
        self._coverage.setVisible(True)

    # ------------------------------------------------------------- render
    def _on_list(self, which: str) -> None:
        self._which = which
        self._render()

    def _render(self) -> None:
        view = self._view
        which = self._which
        if view is None:
            return
        self._shown = rank(view.movers, which, int(self._count.current()),
                           self._universe.current(), MIN_CAPS[self._min_cap.current()],
                           MAX_CAPS[self._max_cap.current()])
        rows, tips = [], []
        for i, m in enumerate(self._shown, 1):
            r, c = m.row, m.change
            tone = (None if c.value is None or c.value == 0 else
                    PALETTE.good if c.value > 0 else PALETTE.critical)
            division, title = view.sectors.get(m.cik, ("", "")) if m.cik is not None else ("", "")
            change = "—" if c.value is None else f"{c.value:+,.2f}"
            pct = "—" if c.pct is None else f"{c.pct:+.2%}"
            rows.append([str(i), r.ticker, m.name or "—", f"{r.close:,.2f}",
                         (change, tone) if tone else change, (pct, tone) if tone else pct,
                         count_text(r.volume), money_text(m.dollar_volume),
                         money_text(m.cap.value) if m.cap.value is not None
                         else ("—", PALETTE.muted), division or "—"])
            change_tip = c.note[:1].upper() + c.note[1:]
            vwap = f"VWAP {r.vwap:,.4g} × " if r.vwap is not None else "the close × "
            tips.append([
                "", f"{r.ticker} · {m.kind or 'type unknown'}", m.name,
                f"Open {r.open:,.2f} · high {r.high:,.2f} · low {r.low:,.2f} · close "
                f"{r.close:,.2f}", change_tip, change_tip,
                f"{r.volume:,.0f} shares" + (f" in {r.trades:,} trades" if r.trades else ""),
                f"{vwap}{r.volume:,.0f} shares", m.cap.note[:1].upper() + m.cap.note[1:],
                title or "No SEC profile stored: open it on the Description page"])
        self._table.set_rows(rows, tips)
        filters = [self._universe.current().lower()]
        if self._min_cap.current() != "Any":
            filters.append(f"market cap ≥ {self._min_cap.current()}")
        if self._max_cap.current() != "Any":
            filters.append(f"market cap ≤ {self._max_cap.current()}")
        self._table_card.set_subtitle(f"{which} · {view.day} · {len(self._shown)} rows · "
                                      + ", ".join(filters))
        if self._shown:
            self._stack.setCurrentWidget(self._table)
        else:
            self._empty.set_text("No rows pass the filters",
                                 view.note[:1].upper() + view.note[1:] if view.note else
                                 "Widen the market-cap range or the universe.")
            self._stack.setCurrentWidget(self._empty)

    # ------------------------------------------------------------ shortcuts
    def open_description(self, row: int) -> None:
        """Public: the Description page on the row's ticker (Review G)."""
        if 0 <= row < len(self._shown):
            self._shell.navigate("Description").show_ticker(self._shown[row].ticker)

    # ------------------------------------------------------------- fetching
    def fetch_latest(self) -> None:
        """Public: the sessions after the last stored, and stale lists."""
        self._start(self._service.latest_steps, "Fetching the latest sessions")

    def backfill(self) -> None:
        """Public: every missing session in the plan's two years, newest
        first, and stale lists."""
        self._start(self._service.backfill_steps, "Backfilling")

    def stop(self) -> None:
        """Public: stop after the step running now."""
        if self._running:
            self._stopping = True
            self._timer.stop()
            self._progress_text("Stopping after the request under way…")
            if not self._tasks_pending:
                self._finish("Stopped")

    def _start(self, plan, verb: str) -> None:
        if self._running:
            self._progress_text(f"{self._verb} is already running.")
            return
        self._running, self._stopping, self._landed = True, False, False
        self._done = self._total = self._failures = 0
        self._verb = verb
        self._tasks_pending = True
        self._set_buttons()
        self._progress_text(f"{verb}: planning…")
        self._tasks.submit(plan, on_done=self._begin, on_error=self._plan_failed)

    def _begin(self, steps: list[Step]) -> None:
        self._tasks_pending = False
        self._queue = deque(steps)
        self._total = len(steps)
        if not steps:
            self._finish("Nothing to fetch: every session is stored")
            return
        self._next()

    def _plan_failed(self, exc: Exception) -> None:
        self._tasks_pending = False
        self._finish(f"Couldn't start: {exc}", error=True)

    def _next(self) -> None:
        if self._stopping:
            self._finish("Stopped")
            return
        if not self._queue:
            self._finish("Done")
            return
        step = self._queue.popleft()
        self._tasks_pending = True
        self._progress_text(f"{self._verb}: {self._done + 1} of {self._total}, {step.label}…")
        self._tasks.submit(step.run, on_done=lambda result, s=step: self._step_done(s, result),
                           on_error=lambda exc, s=step: self._step_failed(s, exc))

    def _step_done(self, step: Step, result: StepResult) -> None:
        self._tasks_pending = False
        self._done += 1
        self._failures = 0
        self._queue.extendleft(reversed(result.more))
        self._total += len(result.more)
        _logger.info("market summary: %s", result.note)
        self._progress_text(f"{self._verb}: {self._done} of {self._total} · {result.note}")
        if step.label.startswith("the session of") and not self._landed:
            self._landed = True
            self.show()                      # the first session in: show it at once
        self._schedule(step)

    def _step_failed(self, step: Step, exc: Exception) -> None:
        self._tasks_pending = False
        self._done += 1
        self._failures += 1
        _logger.warning("market summary: %s failed: %s", step.label, exc)
        if fatal(exc) or self._failures >= _MAX_FAILURES:
            self._finish(f"Stopped at {step.label}: {exc}", error=True)
            return
        self._progress_text(f"{self._verb}: {step.label} failed ({exc}); going on")
        self._schedule(step)

    def _schedule(self, step: Step) -> None:
        following = self._queue[0] if self._queue else None
        if self._stopping or following is None:
            self._next()
        elif step.massive and following.massive and self._spacing_ms > 0:
            self._timer.start(self._spacing_ms)
        else:
            self._next()

    def _finish(self, message: str, error: bool = False) -> None:
        self._running = self._stopping = False
        self._queue.clear()
        self._timer.stop()
        self._set_buttons()
        text = f"{self._verb}: {message}." if self._verb else f"{message}."
        self._progress_text(text)
        if error:
            self._header.set_status(text, error=True)
        self.show()

    def _set_buttons(self) -> None:
        self._fetch_button.setEnabled(not self._running)
        self._backfill_button.setEnabled(not self._running)
        self._stop_button.setEnabled(self._running)

    def _progress_text(self, text: str) -> None:
        self._progress.set_text(text)
        self._progress.setVisible(True)
