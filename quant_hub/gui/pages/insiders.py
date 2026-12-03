"""Insiders (INS): a company's insiders buying and selling, from their SEC
Forms 3, 4 and 5 (S4a, D146; the design is ``data/insiders.py``).

Godel has no insider command: INS is Quant Hub's own name for it.

- **The company:** a ticker or CIK. "Show" reads the store with no
  network. "Fetch insiders" refreshes the company's filing index and
  fetches the insider filings of the last two years it doesn't have, in
  steps (``StepChain``), with progress and "Stop". It needs the SEC
  identity setting, as the Filings page does.
- **Activity:** open-market purchases and sales over 3, 6 and 12 months:
  lines, buyers, sellers, dollars, the net, and the planned and unknown
  shares of sales (Reviews C, D, F). Amendments count once (Review E).
- **The chart:** the stored closes, and below them each month's
  open-market dollars as bars: purchases up in blue, sales down in red.
- **Transactions:** every line of the counted filings, newest first, open
  market only or all, with Form 3s and the Form 144 notices among "All".
  A double-click opens the filing on EDGAR; hovering shows its footnotes.

Threading: each read is one TaskRunner job with a token; the fetch is the
chain's. Filtering is in memory, on the GUI thread.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

import numpy as np
import pandas as pd
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QStackedWidget

from quant_hub.data.filings import ARCHIVES
from quant_hub.data.insiders import PURCHASE, SALE, planned
from quant_hub.gui.charts import Bars, Panel, Series, StackedTimeSeries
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
from quant_hub.gui.pages.description import count_text, money_text
from quant_hub.gui.step_chain import StepChain
from quant_hub.gui.theme import PALETTE, SIDE_PANEL_WIDTH, SPACE_L, SPACE_M
from quant_hub.services.insiders import CompanyInsiders, InsiderService, fatal
from quant_hub.services.workstation import WorkstationService
from quant_hub.storage.state_store import ViewStateStore
from quant_hub.tasks import TaskRunner

_logger = logging.getLogger(__name__)

_STATE_KEY = "insiders"
_INNER = SIDE_PANEL_WIDTH - 2 * SPACE_L - 6
_NOTE_WIDTH = SIDE_PANEL_WIDTH - 2 * SPACE_L
_ROW = 28
WINDOWS = (3, 6, 12)
OPEN_MARKET, ALL = "Open market", "All"
VIEWS = (OPEN_MARKET, ALL)
BOUGHT_COLOR, SOLD_COLOR = PALETTE.diverging[7], PALETTE.diverging[1]
ACTIVITY_COLUMNS = [("Open market", "left"), *((f"{m} months", "right") for m in WINDOWS)]
COLUMNS = [("Date", "left"), ("Insider", "left"), ("Role", "left"), ("What", "left"),
           ("Shares", "right"), ("Price", "right"), ("Value", "right"),
           ("Shares after", "right"), ("Planned", "left"), ("Form", "left")]
ABOUT = (
    "Counted: open-market purchases (P) and sales (S) of shares; grants, exercises, tax "
    "withholding and gifts aren't decisions to trade. A sale is planned when the 10b5-1 box "
    "is ticked or the filing says so; before the box (2023) it's often unknown. An amendment "
    "replaces its original. A joint filing (a fund and its partner) counts once.")
_MISSING = "—"


def share_text(value: float | None) -> str:
    return _MISSING if value is None else f"{value:.0%}"


def filing_url(cik: int, accession: str) -> str:
    """A filing's index page on EDGAR."""
    return f"{ARCHIVES}/{int(cik)}/{accession.replace('-', '')}/{accession}-index.htm"


class InsidersPage(ScrollPage):
    def __init__(self, service: InsiderService, workstation: WorkstationService,
                 tasks: TaskRunner, state_store: ViewStateStore,
                 spacing_scale: float = 1.0) -> None:
        super().__init__()
        self._service = service
        self._workstation = workstation
        self._tasks = tasks
        self._state_store = state_store
        self._open_url: Callable[[str], object] = lambda url: QDesktopServices.openUrl(QUrl(url))
        saved = state_store.load(_STATE_KEY)
        self._data: CompanyInsiders | None = None
        self._closes: pd.Series | None = None
        self._rows: list[str] = []          # each table row's accession
        self._token = 0
        self._shown_once = False
        self._chain = StepChain(tasks, fatal, self, spacing_scale)
        self._chain.progress.connect(self._progress_text)
        self._chain.finished.connect(self._on_finished)

        self._header = PageHeader(
            "Insiders", "INS: a company's insiders buying and selling, from their SEC Forms "
                        "3, 4 and 5")
        self.body.addWidget(self._header)
        grid = CardGrid()
        grid.add_column([("activity", self._build_activity(), None),
                         ("chart", self._build_chart(), 14),
                         ("transactions", self._build_transactions(saved), 20)], x=0, w=9)
        grid.add_column([("company", self._build_company(saved), None),
                         ("about", self._build_about(), None)],
                        x=9, w=3, min_width=SIDE_PANEL_WIDTH)
        self._grid = saved_grid(grid, state_store, f"{_STATE_KEY}.cards")
        self.body.addWidget(grid, 1)

    # ------------------------------------------------------------- building
    def _build_activity(self) -> Card:
        self._activity_card = Card("Activity", "Open-market purchases and sales, counted once")
        self._activity = DataTable(ACTIVITY_COLUMNS, row_height=_ROW)
        self._activity.balance_columns()            # spread across the card, not stranded left
        self._activity.setMinimumHeight(9 * _ROW + 40)
        self._activity_card.body.addWidget(self._activity)
        return self._activity_card

    def _build_chart(self) -> Card:
        self._chart_card = Card("Purchases and sales by month", "")
        self._chart_stack = QStackedWidget()
        self._chart = StackedTimeSeries(readout_per_panel=True)
        self._chart_empty = EmptyState("ph.chart-bar", "No company yet",
                                       "Enter a ticker or CIK on the right.")
        self._chart_stack.addWidget(self._chart)
        self._chart_stack.addWidget(self._chart_empty)
        self._chart_stack.setCurrentWidget(self._chart_empty)
        self._chart_stack.setMinimumHeight(300)
        self._chart_card.body.addWidget(self._chart_stack, 1)
        return self._chart_card

    def _build_transactions(self, saved: dict) -> Card:
        self._table_card = Card("Transactions", "")
        self._table_card.add_action(button("Open on EDGAR", icon_name="ph.arrow-square-out",
                                           on_click=self.open_selected))
        self._table_stack = QStackedWidget()
        self._table = DataTable(COLUMNS, row_height=_ROW)
        self._table.balance_columns()     # natural widths, spare shared: nothing cut at 1920
        self._table.cellDoubleClicked.connect(lambda row, _col: self._open_row(row))
        self._table_empty = EmptyState("ph.users-three", "No company yet",
                                       "Enter a ticker or CIK on the right.")
        self._table_stack.addWidget(self._table)
        self._table_stack.addWidget(self._table_empty)
        self._table_stack.setCurrentWidget(self._table_empty)
        self._table_stack.setMinimumHeight(12 * _ROW + 40)
        self._table_card.body.addWidget(self._table_stack, 1)
        return self._table_card

    def _build_company(self, saved: dict) -> Card:
        card = Card("Company", "Its insider filings, as stored")
        view = saved.get("view")
        self._view = SelectField("Transactions shown", list(VIEWS),
                                 view if view in VIEWS else OPEN_MARKET, _INNER)
        self._view.select.current_changed.connect(lambda _v: self._render_table())
        self._identifier = Field("Ticker or CIK", saved.get("identifier", ""), _INNER,
                                 placeholder="e.g. MSFT", uppercase=True)
        self._identifier.committed.connect(self.show)
        card.body.addWidget(self._identifier)
        row = QHBoxLayout()
        row.setSpacing(SPACE_M)
        row.addWidget(button("Show", "primary", "ph.magnifying-glass", on_click=self.show), 1)
        self._fetch_button = button("Fetch insiders", icon_name="ph.cloud-arrow-down",
                                    on_click=self.fetch)
        row.addWidget(self._fetch_button, 1)
        card.body.addLayout(row)
        self._stop_button = button("Stop", icon_name="ph.stop", on_click=self._chain.stop)
        self._stop_button.setEnabled(False)
        card.body.addWidget(self._stop_button)
        card.body.addWidget(self._view)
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

    def _build_about(self) -> Card:
        card = Card("How it counts", "")
        note = Note("ph.info", "info", width=_NOTE_WIDTH)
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
        self._state_store.save(_STATE_KEY, {"identifier": self._identifier.text(),
                                            "view": self._view.current()})

    @property
    def data(self) -> CompanyInsiders | None:
        return self._data

    @property
    def fetching(self) -> bool:
        return self._chain.running

    def table_rows(self) -> list[list[str]]:
        """Public for tests: the transactions table's text."""
        return [[self._table.item(r, c).text() for c in range(len(COLUMNS))]
                for r in range(self._table.rowCount())]

    def activity_rows(self) -> list[list[str]]:
        return [[self._activity.item(r, c).text() for c in range(len(ACTIVITY_COLUMNS))]
                for r in range(self._activity.rowCount())]

    # --------------------------------------------------------------- show
    def show_ticker(self, ticker: str) -> None:
        """Public: show ``ticker`` from the store (DES's shortcuts)."""
        self._identifier.set_text(ticker)
        self.show()

    def show(self) -> None:
        """Public: the company's insiders from the store."""
        try:
            identifier = self._identifier.required_text()
        except ValueError as exc:
            self._header.set_status(str(exc), error=True)
            return
        self._token += 1
        token = self._token
        self._header.set_status(f"Reading {identifier}…")

        def read():
            data = self._service.load(identifier)
            closes, note = self._workstation.quoted_closes(data.ticker)
            return data, closes, note
        self._tasks.submit(read, on_done=lambda result: self._on_done(token, *result),
                           on_error=lambda exc: self._on_failed(token, exc))

    def fetch(self) -> None:
        """Public: refresh the index and fetch the missing filings."""
        try:
            identifier = self._identifier.required_text()
        except ValueError as exc:
            self._header.set_status(str(exc), error=True)
            return
        if self._chain.start(lambda: self._service.plan(identifier), "Fetching insiders"):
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

    def _on_done(self, token: int, data: CompanyInsiders, closes, closes_note: str) -> None:
        if token != self._token:
            return
        self._data, self._closes = data, closes
        fetched = (f"fetched {data.fetched_at:%Y-%m-%d %H:%M}" if data.fetched_at
                   else "none fetched yet")
        self._header.set_status(
            f"{data.name} · CIK {data.cik} · {len(data.stored):,} insider filings stored, "
            f"{fetched}")
        notes = []
        if data.missing:
            notes.append(f"{data.missing:,} insider filings since {data.window_start} aren't "
                         "stored: press Fetch insiders")
        if data.note:
            notes.append(data.note)
        if closes is None:
            notes.append(closes_note)
        text = "; ".join(notes)
        self._status.set_text(text[:1].upper() + text[1:])
        self._status.setVisible(bool(notes))
        self._render_activity()
        self._render_chart()
        self._render_table()

    def _on_failed(self, token: int, exc: Exception) -> None:
        if token != self._token:
            return
        self._data = None
        self._activity.set_rows([])
        for stack, empty in ((self._chart_stack, self._chart_empty),
                             (self._table_stack, self._table_empty)):
            empty.set_text("Couldn't show the insiders", str(exc))
            stack.setCurrentWidget(empty)
        self._header.set_status(str(exc), error=True)
        _logger.warning("insiders: %s", exc)

    # ------------------------------------------------------------- render
    def _render_activity(self) -> None:
        data = self._data
        windows = [data.totals(m) for m in WINDOWS]
        rows = [
            ["Purchases", *(f"{t.purchases:,}" for t in windows)],
            ["Buyers", *(f"{t.buyers:,}" for t in windows)],
            ["Bought", *(money_text(t.bought) for t in windows)],
            ["Sales", *(f"{t.sales:,}" for t in windows)],
            ["Sellers", *(f"{t.sellers:,}" for t in windows)],
            ["Sold", *(money_text(t.sold) for t in windows)],
            ["Net", *(money_text(t.net) for t in windows)],
            ["Planned share of sales", *(share_text(t.planned_share) for t in windows)],
            ["Unknown share of sales", *(share_text(t.unknown_share) for t in windows)],
        ]
        unpriced = windows[-1].unpriced
        self._activity_card.set_subtitle(
            f"Open-market purchases and sales to {data.as_of:%b %d, %Y}, counted once"
            + (f" · {unpriced} without a price in 12 months" if unpriced else ""))
        self._activity.set_rows(rows)

    def _render_chart(self) -> None:
        data = self._data
        months = [(m, b, s) for m, b, s in data.monthly() if m >= f"{data.window_start:%Y-%m}"]
        start = pd.Timestamp(data.window_start)
        closes = self._closes
        if closes is not None:
            closes = closes[closes.index >= start]
        if closes is not None and len(closes) > 1:
            dates = pd.DatetimeIndex(closes.index)
        else:
            dates = pd.date_range(start, pd.Timestamp(data.as_of), freq="B")
        centers = pd.DatetimeIndex([pd.Timestamp(f"{m}-15") for m, _b, _s in months])
        bars = Panel("Open-market dollars by month", (), axis="compact", stretch=2,
                     zero_line=True,
                     bars=(Bars("Bought", centers, np.array([b for _m, b, _s in months]),
                                BOUGHT_COLOR, fmt="${:,.0f}"),
                           Bars("Sold", centers, np.array([-s for _m, _b, s in months]),
                                SOLD_COLOR, fmt="${:,.0f}", readout_magnitude=True)))
        panels = [bars]
        if closes is not None and len(closes) > 1:
            panels.insert(0, Panel("Close", (Series("Close", closes.to_numpy(dtype=float)),),
                                   stretch=3))
        self._chart.set_panels(dates, panels)
        self._chart_stack.setCurrentWidget(self._chart)
        self._chart_card.set_subtitle(
            f"Since {data.window_start:%b %Y} · {len(months)} months with trades"
            if months else f"No open-market trades stored since {data.window_start:%b %Y}")

    def _render_table(self) -> None:
        data = self._data
        if data is None:
            return
        everything = self._view.current() == ALL
        replaced = data.counted.replaced
        entries: list[tuple[str, list, list, str]] = []    # date, cells, tips, accession
        for filing in data.counted.filings:
            owner = filing.owners[0] if filing.owners else None
            role = owner.kind if owner else _MISSING
            who = f"{filing.who} · {owner.roles}" if owner else filing.who   # titles in the tip
            form = filing.form + (f", replaces {replaced[filing.accession]}"
                                  if filing.accession in replaced else "")
            if not filing.lines and everything and filing.form.startswith("3"):
                entries.append((filing.period, [
                    filing.period, filing.who, role, "Became an insider (Form 3)",
                    "", "", "", "", "", form],
                    ["\n\n".join(n for n in (who, filing.remarks) if n)] * len(COLUMNS),
                    filing.accession))
            for line in filing.lines:
                if not (everything or line.open_market):
                    continue
                state = planned(filing, line) if line.code == SALE else ""
                what = line.what + (" (derivative)" if line.derivative else "")
                value = line.value
                signed = (value if line.code == PURCHASE else -value) \
                    if value is not None and line.open_market else value
                color = (BOUGHT_COLOR if line.code == PURCHASE else SOLD_COLOR) \
                    if line.open_market else PALETTE.text
                notes = [filing.footnote(i) for i in line.footnotes]
                tip = "\n\n".join(n for n in (who, *notes, filing.remarks) if n)
                entries.append((line.date or filing.period, [
                    line.date or _MISSING, filing.who, role, what,
                    count_text(line.shares) if line.shares is not None else _MISSING,
                    f"${line.price:,.2f}" if line.price else _MISSING,
                    (money_text(signed), color) if signed is not None else _MISSING,
                    count_text(line.after) if line.after is not None else _MISSING,
                    state, form], [tip] * len(COLUMNS), filing.accession))
        if everything:
            for notice in data.notices:
                entries.append((notice.filed, [
                    notice.filed, _MISSING, _MISSING, "Notice of a proposed sale (Form 144)",
                    "", "", "", "", "", notice.form],
                    [notice.description or notice.accession] * len(COLUMNS), notice.accession))
        entries.sort(key=lambda e: e[0], reverse=True)
        self._rows = [accession for _d, _c, _t, accession in entries]
        self._table.set_rows([cells for _d, cells, _t, _a in entries],
                             [tips for _d, _c, tips, _a in entries])
        self._table.scrollToTop()
        self._table_stack.setCurrentWidget(self._table)
        self._table_card.set_subtitle(
            f"{len(entries):,} {'lines' if not everything else 'entries'}, newest first · "
            "double-click one to open it on EDGAR")

    # --------------------------------------------------------------- open
    def _open_row(self, row: int) -> None:
        if self._data is None or not 0 <= row < len(self._rows):
            return
        self._open_url(filing_url(self._data.cik, self._rows[row]))

    def open_selected(self) -> None:
        """Public: open the selected row's filing on EDGAR."""
        row = self._table.selected_row()
        if row < 0:
            self._header.set_status("Select a transaction first.", error=True)
            return
        self._open_row(row)

