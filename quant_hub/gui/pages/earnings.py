"""Earnings (ER, D164, D167): a company's results releases, the stock's
reaction to each, the quarter it reports, and the move the options price
for the next one (``services/earnings.py``; the math is
``models/earnings_move.py``).

Godel's ERN shows estimates and beats; no free source has estimates, so
this is ERN without them (D137, D144).

- **The company:** a ticker or CIK. "Show" reads the store, with no
  network. "Fetch" refreshes its SEC filing index and facts, as steps
  (``StepChain``), with progress and "Stop". "Fetch the release's chain"
  asks IBKR for the expiries after the next release (decision 4), with
  TWS connected.
- **The next release's date** is EVT's estimate, or a date typed with its
  session (decision 5). Typed dates are kept with the page's state (never
  in the store), and the daily collector reads them too.
- **Next release:** the date, the priced move (one standard deviation of
  the reaction day, decision 3) with its band from the quotes, the
  at-the-money reading and the shape sentence, the straddle, the
  ordinary days' vol, and the chain used.
- **Reactions:** a bar per release, its move, with its priced ±move
  behind it where a chain was stored before it.
- **Releases,** newest first: the date and session, the quarter's revenue
  and diluted EPS with their change from a year before, the move, the
  move against SPY, and the priced move. A double-click opens the 8-K on
  EDGAR.
- **History:** the count, the mean absolute move, the root mean square,
  the largest, the share up, and priced against moved, with how wide two
  years' sample leaves it.
- **Not stored:** what the company lacks, with the fetch that fills it.

Threading: each read is one TaskRunner job with a token; the fetch is the
chain's; the chain fetch is one job.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Callable
from datetime import date

import numpy as np
import pandas as pd
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QHeaderView, QStackedWidget

from quant_hub.data.company_events import ESTIMATE_NOTE
from quant_hub.data.earnings import AFTER_CLOSE, MIN_INTERVAL, SESSIONS, filing_link
from quant_hub.data.statements import Cell, Status
from quant_hub.gui.charts import Bars, Panel, StackedTimeSeries, compact_number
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
from quant_hub.models.earnings_move import AT_THE_MONEY, PricedMove
from quant_hub.services.company_events import fatal
from quant_hub.services.earnings import STATE_KEY as EARNINGS_STATE
from quant_hub.services.earnings import (
    EarningsService,
    EarningsView,
    NextView,
    ReleaseRow,
)
from quant_hub.storage.state_store import ViewStateStore
from quant_hub.tasks import TaskRunner

_logger = logging.getLogger(__name__)

_INNER = SIDE_PANEL_WIDTH - 2 * SPACE_L - 6
_HALF = (_INNER - SPACE_M) // 2
_NOTE_WIDTH = SIDE_PANEL_WIDTH - 2 * SPACE_L
_ROW = 28
COLUMNS = [("Date", "left"), ("Session", "left"), ("Quarter", "left"), ("Revenue", "right"),
           ("EPS", "right"), ("Move", "right"), ("vs SPY", "right"), ("Priced", "right")]
# The table's session words, short; the tooltip has EVT's own.
SHORT_SESSION = {"before the open": "before open", "after the close": "after close",
                 "during the session": "in session", "market closed": "closed"}
PAIRS = [("", "left"), ("", "left")]
# Up and down as Insiders' bought and sold; the priced band a quiet gray behind.
UP_INK, DOWN_INK, PRICED_INK = PALETTE.diverging[7], PALETTE.diverging[1], PALETTE.diverging[4]
NO_REACTIONS = ("No reactions yet", "They need the releases and the stored closes.")
NOT_STORED = "Show reads the store; what's missing is named here."
NO_COMPANY = ("No company yet", "Enter a ticker or CIK on the right.")
NO_IDENTITY = ('Fetching needs [sec] identity = "Your Name you@example.com" in settings.toml '
               "(then restart). What's stored shows either way.")
NO_IBKR = ("Fetch the release's chain needs IBKR on in settings.toml and TWS connected; "
           "stored chains show either way.")
ABOUT = (
    "A release is a results 8-K (item 2.02); its acceptance time in New York says which "
    "session reacts. The move is that session's close against the one before, adjusted "
    "closes where stored; against SPY subtracts SPY's move. The priced move is one standard "
    "deviation of the reaction day, read from two expiries after the release: their "
    "variance in excess of the ordinary days' is the release's (Dubinsky, Johannes, Kaeck "
    "and Seeger 2019), with the ordinary day added back. Each expiry's variance is the "
    "model-free sum of its quotes, with the strikes past the last quote filled at its "
    "implied vol (Jiang and Tian 2005); Fill says how much that adds. It's what the options "
    "price, not a forecast. The straddle is the move to the first expiry, ordinary days "
    "included. "
    "Next release dates are estimated as last year's plus 52 weeks: " + ESTIMATE_NOTE + ".")


def percent(value: float | None, signed: bool = True, places: int = 1) -> str:
    if value is None or not math.isfinite(value):
        return "—"
    return f"{value * 100:+.{places}f}%" if signed else f"{value * 100:.{places}f}%"


def plus_minus(value: float | None) -> str:
    return "—" if value is None else f"±{value * 100:.1f}%"


def figure(cell: Cell | None, change: float | None, eps: bool = False) -> str:
    """A quarter's figure with its change: "65.6B (+16%)", "$3.72 (+12%)"."""
    if cell is None or cell.value is None or cell.status is Status.MISSING:
        return "—"
    text = f"${cell.value:,.2f}" if eps else compact_number(cell.value)
    if cell.status is Status.DERIVED:
        text += "*"
    return text + (f" ({change * 100:+.0f}%)" if change is not None else "")


def day_text(day: date) -> str:
    return f"{day:%Y-%m-%d} {day:%a}"


def short_day(day: date) -> str:
    return f"{day:%a %b} {day.day}"


class EarningsPage(ScrollPage):
    def __init__(self, service: EarningsService, tasks: TaskRunner,
                 state_store: ViewStateStore, spacing_scale: float = 1.0) -> None:
        super().__init__()
        self._service = service
        self._tasks = tasks
        self._state_store = state_store
        self._open_url: Callable[[str], object] = lambda url: QDesktopServices.openUrl(QUrl(url))
        saved = state_store.load(EARNINGS_STATE)
        announced = saved.get("announced")
        self._announced: dict = dict(announced) if isinstance(announced, dict) else {}
        self._view: EarningsView | None = None
        # The names (as entered, and the ticker) of the company whose date the
        # box holds. Kept when a lookup fails and there's no view.
        self._dated: tuple[str, ...] = ()
        self._token = 0
        self._shown_once = False
        self._chain = StepChain(tasks, fatal, self, spacing_scale)
        self._chain.progress.connect(self._progress_text)
        self._chain.finished.connect(self._on_finished)
        self._fetching_chain = False

        self._header = PageHeader(
            "Earnings", "ER: each results release, the stock's reaction, and the move the "
                        "options price for the next one (no estimates)")
        self.body.addWidget(self._header)
        grid = CardGrid()
        grid.add_column([("next", self._build_next(), None),
                         ("reactions", self._build_chart(), 10),
                         ("releases", self._build_releases(), 14)], x=0, w=9)
        grid.add_column([("company", self._build_company(saved), None),
                         ("history", self._build_history(), None),
                         ("stored", self._build_stored(), None),
                         ("about", self._build_about(), None)],
                        x=9, w=3, min_width=SIDE_PANEL_WIDTH)
        self._grid = saved_grid(grid, state_store, f"{EARNINGS_STATE}.cards")
        self.body.addWidget(grid, 1)

    # ------------------------------------------------------------- building
    def _build_next(self) -> Card:
        self._next_card = Card("Next release", "")
        self._next_stack = QStackedWidget()
        self._next = DataTable(PAIRS, stretch=1, row_height=_ROW)
        self._next.horizontalHeader().setVisible(False)
        self._next_empty = EmptyState("ph.calendar-blank", *NO_COMPANY)
        self._next_stack.addWidget(self._next)
        self._next_stack.addWidget(self._next_empty)
        self._next_stack.setCurrentWidget(self._next_empty)
        self._next_stack.setMinimumHeight(7 * _ROW + 12)
        self._next_card.body.addWidget(self._next_stack)
        return self._next_card

    def _build_chart(self) -> Card:
        self._chart_card = Card("Reactions", "")
        self._chart_stack = QStackedWidget()
        self._chart = StackedTimeSeries()
        self._chart_empty = EmptyState("ph.chart-bar", *NO_REACTIONS)
        self._chart_stack.addWidget(self._chart)
        self._chart_stack.addWidget(self._chart_empty)
        self._chart_stack.setCurrentWidget(self._chart_empty)
        self._chart_stack.setMinimumHeight(220)
        self._chart_card.body.addWidget(self._chart_stack, 1)
        return self._chart_card

    def _build_releases(self) -> Card:
        self._table_card = Card("Releases", "")
        self._table_card.add_action(button("Open on EDGAR", icon_name="ph.arrow-square-out",
                                           on_click=self.open_selected))
        self._table_stack = QStackedWidget()
        self._table = DataTable(COLUMNS, stretch=2, row_height=_ROW)
        self._table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self._table.cellDoubleClicked.connect(lambda row, _col: self.open_row(row))
        self._table_empty = EmptyState("ph.receipt", *NO_COMPANY)
        self._table_stack.addWidget(self._table)
        self._table_stack.addWidget(self._table_empty)
        self._table_stack.setCurrentWidget(self._table_empty)
        self._table_stack.setMinimumHeight(10 * _ROW + 40)
        self._table_card.body.addWidget(self._table_stack, 1)
        return self._table_card

    def _build_company(self, saved: dict) -> Card:
        card = Card("Company", "From the store; Fetch adds what's missing")
        self._identifier = Field("Ticker or CIK", saved.get("identifier", ""), _INNER,
                                 placeholder="e.g. MSFT", uppercase=True)
        self._identifier.committed.connect(self.show)
        card.body.addWidget(self._identifier)
        row = QHBoxLayout()
        row.setSpacing(SPACE_M)
        row.addWidget(button("Show", "primary", "ph.magnifying-glass", on_click=self.show), 1)
        self._fetch_button = button("Fetch", icon_name="ph.cloud-arrow-down",
                                    on_click=self.fetch)
        self._fetch_button.setToolTip("The company's SEC filing index and facts")
        row.addWidget(self._fetch_button, 1)
        card.body.addLayout(row)
        self._stop_button = button("Stop", icon_name="ph.stop", on_click=self._chain.stop)
        self._stop_button.setEnabled(False)
        card.body.addWidget(self._stop_button)
        self._chain_button = button("Fetch the release's chain", icon_name="ph.link",
                                    on_click=self.fetch_chain)
        self._chain_button.setToolTip("An IBKR chain with the expiries right after the next "
                                      "release, saved like every chain (TWS connected)")
        self._chain_button.setEnabled(self._service.can_fetch_chain)
        card.body.addWidget(self._chain_button)
        dates = QHBoxLayout()
        dates.setSpacing(SPACE_M)
        self._announced_day = Field("Announced date", "", _HALF, placeholder="YYYY-MM-DD")
        self._announced_day.committed.connect(self.use_date)
        self._announced_session = SelectField("Session", list(SESSIONS), AFTER_CLOSE, _HALF)
        dates.addWidget(self._announced_day)
        dates.addWidget(self._announced_session)
        dates.addStretch(1)
        card.body.addLayout(dates)
        card.body.addWidget(button("Use the date (empty: the estimate)", icon_name="ph.calendar",
                                   on_click=self.use_date))
        notes = [text for text, missing in ((NO_IDENTITY, not self._service.has_identity),
                                           (NO_IBKR, not self._service.can_fetch_chain))
                 if missing]
        self._settings_note = Note("ph.info", "info", width=_NOTE_WIDTH)
        self._settings_note.set_text(" · ".join(notes))
        card.body.addWidget(self._settings_note)              # attach before showing
        self._settings_note.setVisible(bool(notes))
        self._progress = Note("ph.info", "info", width=_NOTE_WIDTH)
        card.body.addWidget(self._progress)
        self._progress.setVisible(False)
        return card

    def _build_history(self) -> Card:
        self._history_card = Card("History", "")
        self._history = DataTable(PAIRS, stretch=1, row_height=_ROW)
        self._history.horizontalHeader().setVisible(False)
        self._history.setMinimumHeight(7 * _ROW + 4)
        self._history_card.body.addWidget(self._history)
        return self._history_card

    def _build_stored(self) -> Card:
        card = Card("Not stored", "What the company lacks, and the fetch")
        self._stored_note = Note("ph.info", "info", width=_NOTE_WIDTH, reading=True)
        self._stored_text = NOT_STORED
        self._stored_note.set_text(self._stored_text)
        card.body.addWidget(self._stored_note)
        return card

    def _build_about(self) -> Card:
        card = Card("How it reads", "")
        note = Note("ph.info", "info", width=_NOTE_WIDTH, reading=True)
        note.set_text(ABOUT)
        card.body.addWidget(note)
        return card

    # ---------------------------------------------------------- lifecycle
    def on_show(self) -> None:
        if not self._shown_once:
            self._shown_once = True
            if self._identifier.text():
                self.show()

    def on_hide(self) -> None:
        self._save_state()

    def _save_state(self) -> None:
        saved = self._state_store.load(EARNINGS_STATE)
        saved.update({"identifier": self._identifier.text(), "announced": self._announced})
        self._state_store.save(EARNINGS_STATE, saved)

    @property
    def view(self) -> EarningsView | None:
        return self._view

    @property
    def fetching(self) -> bool:
        return self._chain.running or self._fetching_chain

    def table_rows(self) -> list[list[str]]:
        """Public for tests: the releases' text."""
        return [[self._table.item(r, c).text() for c in range(len(COLUMNS))]
                for r in range(self._table.rowCount())]

    def next_rows(self) -> list[list[str]]:
        return [[self._next.item(r, c).text() for c in range(2)]
                for r in range(self._next.rowCount())]

    def history_rows(self) -> list[list[str]]:
        return [[self._history.item(r, c).text() for c in range(2)]
                for r in range(self._history.rowCount())]

    def stored_text(self) -> str:
        return self._stored_text

    # --------------------------------------------------------------- show
    def show_ticker(self, ticker: str) -> None:
        """Public: show ``ticker`` from the store (other pages' shortcuts)."""
        self._identifier.set_text(ticker)
        self.show()

    def show(self) -> None:
        """Public: the company from the store."""
        identifier = self._identifier.text().strip().upper()
        if not identifier:
            self._header.set_status("Enter a ticker or CIK.", error=True)
            return
        self._token += 1
        token = self._token
        self._header.set_status("Reading the store…")
        self._tasks.submit(lambda: self._service.load(identifier),
                           on_done=lambda view: self._on_done(token, view),
                           on_error=lambda exc: self._on_failed(token, identifier, exc))

    def fetch(self) -> None:
        """Public: the SEC filing index and facts, then show."""
        identifier = self._identifier.text().strip().upper()
        if self._chain.start(lambda: self._service.plan(identifier), "Fetching from the SEC"):
            self._set_buttons()

    def fetch_chain(self) -> None:
        """Public: an IBKR chain with the next release's expiries."""
        identifier = self._identifier.text().strip().upper()
        if not identifier or self._fetching_chain:
            return
        self._fetching_chain = True
        self._set_buttons()
        self._progress_text("Fetching the release's chain from IBKR…")

        def done(message: str) -> None:
            self._fetching_chain = False
            self._set_buttons()
            self._progress_text(message)
            self.show()

        def failed(exc: Exception) -> None:
            self._fetching_chain = False
            self._set_buttons()
            self._progress_text(f"The chain wasn't fetched: {exc}")
        self._tasks.submit(lambda: self._service.fetch_chain(identifier), on_done=done,
                           on_error=failed)

    def use_date(self) -> None:
        """Public: the typed date and session for this company, or, empty,
        back to the estimate (decision 5)."""
        entered, shown = self._identifier.text().strip().upper(), self._view
        ticker = (shown.company if shown is not None
                  and entered in ("", shown.identifier, shown.company) else entered)
        if not ticker:
            self._header.set_status("Enter a ticker or CIK.", error=True)
            return
        text = self._announced_day.text().strip()
        if not text:
            self._announced.pop(ticker, None)
        else:
            try:
                date.fromisoformat(text)
            except ValueError:
                self._header.set_status(f"Not a date: {text} (YYYY-MM-DD)", error=True)
                return
            self._announced[ticker] = {"date": text,
                                       "session": self._announced_session.current()}
        self._save_state()                      # the collector reads it too
        self.show()

    def _on_finished(self, message: str, error: bool) -> None:
        self._set_buttons()
        self._progress_text(message)
        if error:
            self._header.set_status(message, error=True)
        if self._identifier.text():
            self.show()

    def _set_buttons(self) -> None:
        self._fetch_button.setEnabled(not self._chain.running)
        self._stop_button.setEnabled(self._chain.running)
        self._chain_button.setEnabled(self._service.can_fetch_chain and not self._fetching_chain)

    def _progress_text(self, text: str) -> None:
        self._progress.set_text(text)
        self._progress.setVisible(True)

    def _on_failed(self, token: int, identifier: str, exc: Exception) -> None:
        if token != self._token:
            return
        self._view = None
        if identifier not in self._dated:
            # The box may hold the last company's date, which "Use the date"
            # would now store for this one.
            if self._dated:
                self._fill_date(self._announced.get(identifier) or {})
            self._dated = (identifier,)
        why = str(exc)
        for card, stack, empty in (
                (self._next_card, self._next_stack, self._next_empty),
                (self._chart_card, self._chart_stack, self._chart_empty),
                (self._table_card, self._table_stack, self._table_empty)):
            card.set_subtitle("")
            empty.set_text("Couldn't show the earnings", why)
            stack.setCurrentWidget(empty)
        self._history_card.set_subtitle("")
        self._history.set_rows([])
        self._set_stored_text(NOT_STORED)
        self._header.set_status(why, error=True)
        _logger.warning("earnings: %s", exc)

    def _fill_date(self, typed: dict) -> None:
        """The date box and its session from a stored entry; {} empties it."""
        self._announced_day.set_text(typed.get("date", ""))
        label = typed.get("session")
        self._announced_session.select.set_current(label if label in SESSIONS else AFTER_CLOSE)

    def _on_done(self, token: int, view: EarningsView) -> None:
        if token != self._token:
            return
        names = (view.identifier, view.company)
        switched = bool(self._dated) and not set(names) & set(self._dated)
        self._view, self._dated = view, names
        # The box holds this company's date, while the page uses it.
        used = view.next is not None and not view.next.release.estimated
        typed = (self._announced.get(view.company) if used else None) or {}
        if switched or (typed and not self._announced_day.text()):
            self._fill_date(typed)
        measured = sum(1 for r in view.rows if r.reaction.stock is not None)
        self._header.set_status(
            f"{view.company} · {view.name} · {len(view.rows)} releases, {measured} with "
            "reactions, from the store" if view.rows else
            f"{view.company}: no results releases stored")
        self._render_next(view.next)
        self._render_chart(view)
        self._render_table(view)
        self._render_history(view)
        self._render_stored(view)

    # ------------------------------------------------------------ render
    def _render_next(self, nxt: NextView | None) -> None:
        if nxt is None:
            self._next_card.set_subtitle("")
            self._next_empty.set_text("No next release",
                                      "It's estimated from a results release a year back: "
                                      "Fetch, or type the announced date.")
            self._next_stack.setCurrentWidget(self._next_empty)
            return
        release, priced = nxt.release, nxt.priced
        when = (f"{short_day(release.day)}, {release.day.year}, {release.label}; "
                f"{short_day(release.reacting)} reacts")
        rows = [["Date", when + (f" · estimated ({ESTIMATE_NOTE})" if release.estimated
                                 else " · as typed")]]
        rows += self._priced_rows(priced, nxt)
        if nxt.ex_dividend is not None:
            rows.append(["Ex-dividend", f"{short_day(nxt.ex_dividend)}, before the second "
                                        "expiry: American calls may carry early exercise"])
        if nxt.note:
            rows.append(["Note", nxt.note])
        self._next.set_rows(rows, [[r[1]] * 2 for r in rows])
        self._next_stack.setMinimumHeight(max(len(rows), 4) * _ROW + 12)
        self._next_stack.setCurrentWidget(self._next)
        self._next_card.set_subtitle("What the options price for the reaction day: one "
                                     "standard deviation of its move")

    def _priced_rows(self, priced: PricedMove | None, nxt: NextView) -> list[list[str]]:
        if priced is None:
            return []
        rows = []
        if priced.move is not None:
            band = priced.band
            rows.append(["Priced", f"{plus_minus(priced.move)}"
                         + (f" (quotes' band {band[0] * 100:.1f}–{band[1] * 100:.1f}%)"
                            if band else "")
                         + f" · {priced.method} reading"])
            shares = priced.fill_shares
            if shares is not None and None not in shares:
                rows.append(["Fill", f"{shares[0] * 100:.0f}% and {shares[1] * 100:.0f}% of "
                                     "the two expiries' variance is past the last quotes, "
                                     "filled at their implied vol"])
            if priced.other_move is not None:
                other = "model-free" if priced.method == AT_THE_MONEY else "at the money"
                rows.append([other.capitalize(),
                             f"{plus_minus(priced.other_move)}"
                             + (f" · {priced.shape}" if priced.shape else "")])
        if priced.note:
            rows.append(["Reading", priced.note])
        first, second = priced.first, priced.second
        if first is not None and first.straddle is not None:
            rows.append(["Straddle", f"{plus_minus(first.straddle)} to {short_day(first.expiry)} "
                                     f"({first.sessions:.1f} sessions, ordinary ones included)"])
        if priced.ordinary_vol is not None:
            rows.append(["Ordinary days", f"{priced.ordinary_vol * 100:.0f}% a year"])
        if nxt.snapshot is not None and first is not None and second is not None:
            rows.append(["Chain", f"{nxt.snapshot.at:%b %d %H:%M} New York · expiries "
                                  f"{short_day(first.expiry)} and {short_day(second.expiry)}"])
        return rows

    def _render_chart(self, view: EarningsView) -> None:
        measured = [r for r in view.rows if r.reaction.stock is not None
                    and r.release.reacting is not None]
        if not measured:
            self._chart_card.set_subtitle("")
            self._chart_empty.set_text(*NO_REACTIONS)
            self._chart_stack.setCurrentWidget(self._chart_empty)
            return
        days = pd.DatetimeIndex([pd.Timestamp(r.release.reacting) for r in measured])
        moves = np.array([r.reaction.move for r in measured])
        priced = [(pd.Timestamp(r.release.reacting), r.priced.move) for r in measured
                  if r.priced is not None and r.priced.move is not None]
        bars = [Bars("Up", days[moves >= 0], moves[moves >= 0], UP_INK, width_days=12,
                     fmt="{:+.1%}"),
                Bars("Down", days[moves < 0], moves[moves < 0], DOWN_INK, width_days=12,
                     fmt="{:+.1%}")]
        if priced:
            when = pd.DatetimeIndex([d for d, _ in priced])
            size = np.array([p for _, p in priced])
            bars = [Bars("Priced", when, size, PRICED_INK, width_days=24, fmt="±{:.1%}"),
                    Bars("Priced, down", when, -size, PRICED_INK, width_days=24,
                         fmt="±{:.1%}", readout_magnitude=True),
                    *bars]
        dates = pd.date_range(days.min() - pd.Timedelta(days=30),
                              days.max() + pd.Timedelta(days=30), freq="B")
        self._chart.set_panels(dates, [Panel("Reaction", (), axis="percent", zero_line=True,
                                             bars=tuple(bars))])
        self._chart_stack.setCurrentWidget(self._chart)
        self._chart_card.set_subtitle(f"{len(measured)} releases' moves"
                                      + (f"; {len(priced)} with the priced ±move behind"
                                         if priced else ""))

    def _render_table(self, view: EarningsView) -> None:
        if not view.rows:
            self._table_card.set_subtitle("")
            self._table_empty.set_text("No results releases stored",
                                       "Fetch reads the company's SEC filing index.")
            self._table_stack.setCurrentWidget(self._table_empty)
            return
        rows, tips = [], []
        for r in view.rows:
            rows.append(self._row(r))
            tips.append(self._tips(r))
        self._table.set_rows(rows, tips)
        self._table.scrollToTop()
        self._table_stack.setCurrentWidget(self._table)
        priced = sum(1 for r in view.rows if r.priced is not None and r.priced.move is not None)
        self._table_card.set_subtitle(f"{len(view.rows)} results 8-Ks, newest first · "
                                      f"{priced} priced from a stored chain · double-click "
                                      "for EDGAR")

    def _row(self, r: ReleaseRow) -> list:
        session = r.release.session
        quarter = r.quarter
        move = r.reaction.move
        ink = UP_INK if move is not None and move >= 0 else DOWN_INK
        return [day_text(r.release.seen),
                SHORT_SESSION.get(session.label, session.label) if session else "—",
                quarter.period.label if quarter and quarter.period else "—",
                figure(quarter.revenue, quarter.revenue_change) if quarter else "—",
                figure(quarter.eps, quarter.eps_change, eps=True) if quarter else "—",
                (percent(move), ink) if move is not None else "—",
                percent(r.reaction.against),
                plus_minus(r.priced.move) if r.priced is not None else "—"]

    def _tips(self, r: ReleaseRow) -> list[str]:
        session = r.release.session
        reacts = (f"{session.at:%H:%M} New York, {session.label} · the "
                  f"{short_day(r.release.reacting)} session reacts"
                  if session and r.release.reacting else "no acceptance time")
        quarter = r.quarter.note if r.quarter and r.quarter.note else ""
        priced = (r.priced.note or r.priced.status) if r.priced is not None else r.note
        if r.snapshot is not None:
            priced = f"from the chain of {r.snapshot.at:%Y-%m-%d %H:%M}" + (
                f" · {priced}" if priced and r.priced and r.priced.note else "")
        return ["double-click to open the 8-K on EDGAR", reacts, quarter,
                "* derived: the year less three quarters" if r.quarter and r.quarter.revenue
                and r.quarter.revenue.status is Status.DERIVED else quarter,
                quarter, r.reaction.note, r.reaction.note, priced]

    def _render_history(self, view: EarningsView) -> None:
        h, pm = view.history, view.priced_against_moved
        if h is None:
            self._history_card.set_subtitle("")
            self._history.set_rows([["Releases measured", "none yet"]])
            return
        low, high = h.interval
        rows = [["Releases measured", f"{h.count}" + (f" ({h.left_out} split-sized left out)"
                                                      if h.left_out else "")],
                ["Mean absolute move", percent(math.expm1(h.mean_absolute), signed=False)],
                ["Root mean square", plus_minus(h.rms)],
                ["Largest", f"{percent(h.largest.move)} on "
                            f"{short_day(h.largest.release.reacting)}, "
                            f"{h.largest.release.reacting.year}"],
                ["Moved up", f"{h.up_share * 100:.0f}% of releases"]]
        if pm is not None:
            pm_low, pm_high = pm.interval
            rows.append([f"Priced against moved ({pm.count})",
                         f"{plus_minus(pm.priced)} against {plus_minus(pm.moved)}"])
            rows.append(["How sure", f"{pm.count} releases: the moved figure is within "
                                     f"×{pm_low:.2f}–{pm_high:.2f} of the truth 90% of the time"
                         if pm.count >= MIN_INTERVAL else
                         f"{pm.count} release{'s' if pm.count > 1 else ''} with both: too few "
                         "to say"])
        elif h.count >= MIN_INTERVAL:
            rows.append(["How sure", f"{h.count} releases: their root mean square is within "
                                     f"×{low:.2f}–{high:.2f} of the truth 90% of the time"])
        self._history.set_rows(rows, [[r[1]] * 2 for r in rows])
        self._history_card.set_subtitle("Log moves, close to close")

    def _render_stored(self, view: EarningsView) -> None:
        lines = list(view.gaps)
        if view.closes_note:
            lines.append(view.closes_note)
        self._set_stored_text("\n".join(lines) if lines else
                              "Everything ER reads is stored for this company.")

    def _set_stored_text(self, text: str) -> None:
        self._stored_text = text
        self._stored_note.set_text(text)

    # -------------------------------------------------------------- open
    def _link(self, row: int) -> str:
        if self._view is None or not 0 <= row < len(self._view.rows):
            return ""
        accession = self._view.rows[row].release.accession
        return filing_link(self._view.cik, accession)

    def open_row(self, row: int) -> None:
        """Public: the release's 8-K on EDGAR."""
        link = self._link(row)
        if link:
            self._open_url(link)

    def open_selected(self) -> None:
        self.open_row(self._table.selected_row())
