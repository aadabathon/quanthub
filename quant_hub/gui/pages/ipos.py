"""IPO: the offers, upcoming and two years back, and how each traded (X,
D171).

Godel's IPO, on Massive's offers (``data/ipos.py``) through
``ExtrasService``.

- **The table:** each offer's ticker (its exchange in the tooltip), issuer,
  status and kind;
  its listing date, final price (the range in its tooltip) and offer size
  (the shares in its tooltip); and how it traded, from S3's stored
  sessions: the first day's close (its open and volume in the tooltip),
  and the change from the final price after a day, a week and a month (1,
  5 and 21 sessions). A listing whose sessions S3 hasn't stored
  reads "not stored". Upcoming offers (rumored, pending) are inked in the
  accent; postponed and withdrawn ones show only when the status filter
  asks for them.
- **A row:** double-click opens the Description page on its ticker;
  "Prospectus on EDGAR" opens the selected row's filer on EDGAR, its
  424B4 first (``data/ipos.edgar_url``).
- **The side panel:** the filters (status, window, exchange, offer size,
  kind, SPACs shown), "Fetch IPOs", and what's stored.

Threading: reading and fetching are TaskRunner jobs with a token.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QStackedWidget

from quant_hub.data.ipos import HORIZONS, KINDS, OTHER, SET_ASIDE, UPCOMING, in_window
from quant_hub.gui.components import (
    Card,
    CardGrid,
    DataTable,
    EmptyState,
    Note,
    PageHeader,
    SelectField,
    button,
)
from quant_hub.gui.pages.base import ScrollPage, Shell, saved_grid
from quant_hub.gui.pages.description import count_text, money_text
from quant_hub.gui.theme import PALETTE, SIDE_PANEL_WIDTH, SPACE_L
from quant_hub.services.massive_extras import ExtrasService, IpoRow, IpoView
from quant_hub.storage.state_store import ViewStateStore
from quant_hub.tasks import TaskRunner

_logger = logging.getLogger(__name__)

_STATE_KEY = "ipos"
_INNER = SIDE_PANEL_WIDTH - 2 * SPACE_L - 6
_NOTE_WIDTH = SIDE_PANEL_WIDTH - 2 * SPACE_L
_ROW = 28
COLUMNS = [("Ticker", "left"), ("Issuer", "left"), ("Status", "left"), ("Kind", "left"),
           ("Listed", "left"), ("Final", "right"), ("Offer size", "right"),
           ("First close", "right"), ("1 day", "right"), ("1 week", "right"),
           ("1 month", "right")]
STATUS_FILTERS = {
    "Upcoming and listed": lambda s: s not in SET_ASIDE,
    "Upcoming": lambda s: s in UPCOMING,
    "Listed": lambda s: s in ("new", "history"),
    "Direct listings": lambda s: s == "direct_listing_process",
    "Postponed or withdrawn": lambda s: s in SET_ASIDE,
    "Everything": lambda s: True,
}
WINDOW_NAMES = {"The last month": "1M", "The last quarter": "3M", "The last year": "1Y",
                "Two years": "2Y"}
SIZES = {"Any": None, "$50M or more": 5e7, "$100M or more": 1e8, "$500M or more": 5e8,
         "$1B or more": 1e9}
ANY = "Any"
KIND_FILTERS = [ANY, *KINDS.values(), OTHER]
#: Exchanges by MIC; any other shows as its MIC.
EXCHANGES = {"XNAS": "Nasdaq", "XNYS": "NYSE", "XASE": "NYSE American", "ARCX": "NYSE Arca",
             "BATS": "Cboe BZX", "OTCM": "OTC", "TXSE": "Texas"}
NO_SESSIONS = "not stored"
ISSUER_WIDTH = 170      # px; the full name is in the tooltip
_READING = (
    "Each row is one offer as Massive gives it. The change after a day, a week and a month is "
    "the close 1, 5 and 21 sessions from the listing day (counted as the first) over the final "
    "offer price, from the sessions S3 stored on Movers; a listing whose sessions aren't stored "
    "reads “not stored”, and Backfill two years on Movers fills them. Closes are as traded, so "
    "a split in the first month would show as a move. A SPAC lists at $10 by custom and holds "
    "its cash in trust until it buys a company, so it reads differently from an operating "
    "company: the Kind filter sets SPACs apart.")


def exchange_name(mic: str) -> str:
    return EXCHANGES.get(mic, mic or "—")


def _price(value: float | None) -> str:
    return "—" if value is None else f"${value:,.2f}"


def _range(row: IpoRow) -> str:
    low, high = row.ipo.low, row.ipo.high
    if low is None and high is None:
        return "—"
    if low is None or high is None or low == high:
        return _price(low if high is None else high)
    return f"${low:,.2f}–{high:,.2f}"


def _change(value: float | None, note: str) -> object:
    if value is None:
        return (NO_SESSIONS if note.startswith("not stored") else "—", PALETTE.muted)
    tone = PALETTE.good if value > 0 else PALETTE.critical if value < 0 else None
    text = f"{value:+.1%}"
    return (text, tone) if tone else text


class IposPage(ScrollPage):
    def __init__(self, shell: Shell, service: ExtrasService, tasks: TaskRunner,
                 state_store: ViewStateStore) -> None:
        super().__init__()
        self._shell = shell
        self._service = service
        self._tasks = tasks
        self._state_store = state_store
        saved = state_store.load(_STATE_KEY)
        self._view: IpoView | None = None
        self._shown: list[IpoRow] = []
        self._token = 0
        self._shown_once = False
        self._open_url: Callable[[str], object] = lambda url: QDesktopServices.openUrl(QUrl(url))

        self._header = PageHeader(
            "IPO", "IPO: the offers, upcoming and two years back, and how each traded after "
                   "listing")
        self.body.addWidget(self._header)
        grid = CardGrid()
        grid.add_column([("table", self._build_table(), None)], x=0, w=9)
        grid.add_column([("filters", self._build_filters(saved), None),
                         ("fetch", self._build_fetch(), None),
                         ("reading", self._build_reading(), None)],
                        x=9, w=3, min_width=SIDE_PANEL_WIDTH)
        self._grid = saved_grid(grid, state_store, f"{_STATE_KEY}.cards")
        self.body.addWidget(grid, 1)

    # ------------------------------------------------------------- building
    def _build_table(self) -> Card:
        self._table_card = Card("Offers", "")
        self._edgar_button = button("Prospectus on EDGAR", "ghost", "ph.arrow-square-out",
                                    on_click=self.open_selected)
        self._edgar_button.setEnabled(False)
        self._table_card.add_action(self._edgar_button)
        self._stack = QStackedWidget()
        self._table = DataTable(COLUMNS, row_height=_ROW)
        self._table.setMinimumHeight(25 * _ROW + 40)
        # Eleven columns by their content, the issuer's elided at a fixed width;
        # a window too narrow for them scrolls them rather than clip the changes.
        self._table.balance_columns()
        self._table.fix_column(1, ISSUER_WIDTH)
        self._table.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self._table.cellDoubleClicked.connect(lambda row, _col: self.open_description(row))
        self._table.selection_changed.connect(
            lambda row: self._edgar_button.setEnabled(0 <= row < len(self._shown)))
        self._empty = EmptyState("ph.rocket-launch", "No IPOs stored",
                                 "Press Fetch IPOs on the right (it needs a Massive key).")
        self._stack.addWidget(self._table)
        self._stack.addWidget(self._empty)
        self._stack.setCurrentWidget(self._empty)
        self._table_card.body.addWidget(self._stack, 1)
        return self._table_card

    def _build_filters(self, saved: dict) -> Card:
        card = Card("Filters", "")

        def field(caption: str, options: list[str], key: str, default: str) -> SelectField:
            value = saved.get(key, default)
            made = SelectField(caption, options, value if value in options else default, _INNER)
            made.select.current_changed.connect(lambda _v: self._render())
            card.body.addWidget(made)
            return made

        self._status = field("Status", list(STATUS_FILTERS), "status", "Upcoming and listed")
        self._window = field("Window", list(WINDOW_NAMES), "window", "The last year")
        self._exchange = field("Exchange", [ANY], "exchange", ANY)
        self._size = field("Offer size", list(SIZES), "size", ANY)
        self._kind = field("Kind", KIND_FILTERS, "kind", ANY)
        self._saved_exchange = saved.get("exchange", ANY)
        return card

    def _build_fetch(self) -> Card:
        card = Card("Fetching", "Massive's IPOs: two years of listings, then the upcoming")
        self._fetch_button = button("Fetch IPOs", "primary", "ph.cloud-arrow-down",
                                    on_click=lambda: self.show(True))
        card.body.addWidget(self._fetch_button)
        self._key_note = Note("ph.info", "info", width=_NOTE_WIDTH)
        self._key_note.set_text('Fetching needs a Massive key: add [massive] key = "…" to '
                                "settings.toml (free at massive.com) and restart. Stored "
                                "offers show without it.")
        card.body.addWidget(self._key_note)                   # attach before showing
        self._key_note.setVisible(not self._service.has_key)
        self._coverage = Note("ph.database", "info", width=_NOTE_WIDTH)
        card.body.addWidget(self._coverage)
        self._coverage.setVisible(False)
        return card

    def _build_reading(self) -> Card:
        card = Card("Reading the offers")
        note = Note("ph.info", "info", width=_NOTE_WIDTH, reading=True)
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
            "status": self._status.current(), "window": self._window.current(),
            "exchange": self._exchange.current(), "size": self._size.current(),
            "kind": self._kind.current()})

    @property
    def view(self) -> IpoView | None:
        return self._view

    @property
    def shown(self) -> list[IpoRow]:
        """The rows the table shows, in order."""
        return list(self._shown)

    # --------------------------------------------------------------- show
    def show(self, refresh: bool = False) -> None:
        """Public: the stored offers, fetched from Massive first when
        ``refresh`` (four requests, spaced by the shared client)."""
        self._token += 1
        token = self._token
        self._header.set_status(
            "Fetching the IPOs (four requests, spaced 12.5 s apart, so about 40 s)…" if refresh
            else "Reading the stored IPOs…")
        self._fetch_button.setEnabled(False)
        self._tasks.submit(lambda: self._service.ipos(refresh),
                           on_done=lambda view: self._on_view(token, view),
                           on_error=lambda exc: self._on_failed(token, exc))

    def _on_view(self, token: int, view: IpoView) -> None:
        if token != self._token:
            return
        self._fetch_button.setEnabled(True)
        self._view = view
        exchanges = sorted({exchange_name(r.ipo.exchange) for r in view.rows})
        current = self._exchange.current() if self._exchange.current() != ANY \
            else self._saved_exchange
        self._exchange.select.blockSignals(True)
        self._exchange.select.set_items([ANY, *exchanges],
                                        current if current in exchanges else ANY)
        self._exchange.select.blockSignals(False)
        self._header.set_status(f"{len(view.rows):,} offers stored · fetched "
                                f"{view.fetched_at:%Y-%m-%d %H:%M}"
                                + (f" · {view.note[:1].upper()}{view.note[1:]}"
                                   if view.note else ""))
        self._render()

    def _on_failed(self, token: int, exc: Exception) -> None:
        if token != self._token:
            return
        self._fetch_button.setEnabled(True)
        self._view = None
        self._shown = []
        self._empty.set_text("No IPOs to show", str(exc))
        self._stack.setCurrentWidget(self._empty)
        self._coverage.setVisible(False)
        self._header.set_status(str(exc), error=not str(exc).startswith("no IPOs stored"))

    # ------------------------------------------------------------- render
    def _render(self) -> None:
        view = self._view
        if view is None:
            return
        status = STATUS_FILTERS[self._status.current()]
        window = WINDOW_NAMES[self._window.current()]
        exchange, kind = self._exchange.current(), self._kind.current()
        floor = SIZES[self._size.current()]
        self._shown = [
            r for r in view.rows
            if status(r.ipo.status) and in_window(r.ipo, window, view.today)
            and (exchange == ANY or exchange_name(r.ipo.exchange) == exchange)
            and (kind == ANY or r.ipo.kind_name == kind)
            and (floor is None or (r.ipo.offer_size or 0) >= floor)]
        rows, tips = [], []
        for r in self._shown:
            cells, hover = self._cells(r)
            rows.append(cells)
            tips.append(hover)
        self._table.set_rows(rows, tips)
        listed = [r for r in self._shown if r.traded.sessions]
        unstored = sum(1 for r in listed if not r.traded.stored)
        self._table_card.set_subtitle(
            f"{len(self._shown):,} of {len(view.rows):,} offers · {self._window.current().lower()}"
            + (f" · {unstored:,} of {len(listed):,} listings have no stored first session"
               if unstored else ""))
        self._coverage.set_text(
            f"S3 holds {view.sessions:,} sessions. How a listing traded needs its first day and "
            "the 21 sessions after: Backfill two years on Movers fills them.")
        self._coverage.setVisible(True)
        self._edgar_button.setEnabled(False)
        if self._shown:
            self._stack.setCurrentWidget(self._table)
            return
        self._empty.set_text("No offers pass the filters",
                             "Widen the window, or set the other filters to Any.")
        self._stack.setCurrentWidget(self._empty)

    def _cells(self, r: IpoRow) -> tuple[list, list[str]]:
        o, t = r.ipo, r.traded
        ink = PALETTE.accent if o.upcoming else None
        first = t.first

        def inked(text: str) -> object:
            return (text, ink) if ink else text

        listed = o.listing_date.isoformat() if o.listing_date else "—"
        offer = money_text(o.offer_size) if o.offer_size is not None else "—"
        shares = (f"{count_text(o.max_shares)} shares offered" if o.max_shares is not None
                  else "Shares offered not given")
        first_close = (_price(first.close) if first else
                       (NO_SESSIONS, PALETTE.muted) if t.sessions else "—")
        cells = [inked(o.ticker), inked(o.issuer or "—"), inked(o.status_name), o.kind_name,
                 listed, _price(o.final), offer, first_close,
                 *(_change(t.changes.get(k), t.why(k)) if t.sessions else "—" for k in HORIZONS)]
        def traded_tip(why: str) -> str:
            return why[:1].upper() + why[1:] or (
                f"From S3's stored sessions, {t.sessions[0]} on" if t.sessions else "")

        first_tip = (f"{t.sessions[0]}: open {_price(first.open)}, close {_price(first.close)}, "
                     f"{count_text(first.volume)} shares" if first else traded_tip(t.note))
        tips = [f"{o.ticker} on {exchange_name(o.exchange)} · double-click for its description",
                o.description or o.issuer, f"Massive's status: {o.status}",
                f"Massive's security type: {o.kind or 'none given'}",
                f"Announced {o.announced}" if o.announced else "",
                f"Range {_range(r)} · final {_price(o.final)}", shares, first_tip,
                *(traded_tip(t.why(k)) for k in HORIZONS)]
        return cells, tips

    # ------------------------------------------------------------ shortcuts
    def open_description(self, row: int) -> None:
        """Public: the Description page on the row's ticker."""
        if 0 <= row < len(self._shown):
            self._shell.navigate("Description").show_ticker(self._shown[row].ipo.ticker)

    def open_selected(self) -> None:
        """Public: the selected row's filer on EDGAR, its 424B4 first."""
        row = self._table.selected_row()
        if 0 <= row < len(self._shown):
            self._open_url(self._shown[row].url)
