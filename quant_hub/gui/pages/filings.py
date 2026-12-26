"""Filings (CF): a company's SEC profile and filing index (S1, CF, D139).

Godel's CF, on the SEC's submissions API (``data/filings.py``), through
``FundamentalsService.filings``.

- **The company:** a ticker or CIK. "Show" reads the stored index with no
  network; "Fetch from SEC" fetches the profile and every filing first,
  with the SEC identity setting, as the Financials page does.
- **The profile:** name, CIK, entity type and filer category; tickers,
  exchanges and the SIC sector; fiscal-year end, state of incorporation
  and EIN; business address, phone and website; former names.
- **The filings,** latest first:
  - **Columns:** filing date, form, what it is (an 8-K's items by name),
    the period or event date, size and XBRL.
  - **Filters:** by group (annual and quarterly, current reports, proxies,
    insiders and holders, registrations and offerings, other), by form,
    and by date.
  - **Opening:** a double-click, or "Open on EDGAR", opens the primary
    document in the browser; "Open the index" lists every document in
    the filing.
  - **Comparing:** "Compare" opens Filing compare (FC, D196) on the 10-K or
    10-Q selected.
- **Export** writes the filings shown as CSV, with their EDGAR addresses.

Threading: each lookup and export is a TaskRunner job, with a token for
lookups. Filtering is in memory, on the GUI thread: a few thousand rows.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QStackedWidget

from quant_hub.data.filing_sections import FORMS
from quant_hub.data.filings import ALL, GROUPS, Filing, select, write_csv
from quant_hub.gui.components import (
    Card,
    CardGrid,
    DataTable,
    EmptyState,
    Field,
    Note,
    PageHeader,
    SelectField,
    StatTable,
    button,
    form_grid,
)
from quant_hub.gui.pages.base import ScrollPage, saved_grid
from quant_hub.gui.theme import PALETTE, SIDE_PANEL_WIDTH, SPACE_L, SPACE_M
from quant_hub.services.fundamentals import CompanyFilings, FundamentalsService
from quant_hub.storage.state_store import ViewStateStore
from quant_hub.tasks import TaskRunner

_logger = logging.getLogger(__name__)

_STATE_KEY = "filings"
_INNER = SIDE_PANEL_WIDTH - 2 * SPACE_L - 6
_HALF = (_INNER - SPACE_M) // 2
_ROW = 28
SINCE = {"All": None, "10 years": 10, "5 years": 5, "1 year": 1}
COLUMNS = [("Filed", "left"), ("Form", "left"), ("What it is", "left"), ("Period", "left"),
           ("Size", "right"), ("XBRL", "left")]
_PROFILE_LEFT = (
    ("Company", (("name", "Name"), ("cik", "CIK"), ("entity", "Entity type"),
                 ("category", "Filer category"))),
    ("Listing", (("tickers", "Tickers"), ("exchanges", "Exchanges"), ("sic", "Sector (SIC)"))),
)
_PROFILE_RIGHT = (
    ("Filing", (("fye", "Fiscal year ends"), ("state", "Incorporated in"), ("ein", "EIN"))),
    ("Contact", (("address", "Business address"), ("phone", "Phone"), ("website", "Website"))),
)


def size_text(size: int) -> str:
    """A filing's size: bytes as KB or MB."""
    if size >= 1_000_000:
        return f"{size / 1e6:,.1f} MB"
    if size >= 1_000:
        return f"{size / 1e3:,.0f} KB"
    return f"{size:,} B" if size else ""


def _years_ago(years: int, today: date) -> date:
    try:
        return today.replace(year=today.year - years)
    except ValueError:                     # Feb 29
        return today.replace(year=today.year - years, day=28)


class FilingsPage(ScrollPage):
    def __init__(self, fundamentals: FundamentalsService, tasks: TaskRunner,
                 state_store: ViewStateStore, today=date.today,
                 compare: Callable[[str, str], None] | None = None) -> None:
        """``compare(company, accession)`` opens Filing compare on a report."""
        super().__init__()
        self._fundamentals = fundamentals
        self._tasks = tasks
        self._state_store = state_store
        self._today = today
        self._compare = compare
        self._open_url = lambda url: QDesktopServices.openUrl(QUrl(url))
        saved = state_store.load(_STATE_KEY)
        self._result: CompanyFilings | None = None
        self._shown: list[Filing] = []
        self._token = 0
        self._shown_once = False

        self._header = PageHeader(
            "Filings", "CF: a company's SEC profile and every filing it has made, from EDGAR")
        self.body.addWidget(self._header)
        grid = CardGrid()
        grid.add_column([("profile", self._build_profile(), None),
                         ("filings", self._build_filings(), 22)], x=0, w=9)
        grid.add_column([("company", self._build_company(saved), None),
                         ("filters", self._build_filters(saved), None)],
                        x=9, w=3, min_width=SIDE_PANEL_WIDTH)
        self._grid = saved_grid(grid, state_store, f"{_STATE_KEY}.cards")
        self.body.addWidget(grid, 1)

    # ------------------------------------------------------------- building
    def _build_profile(self) -> Card:
        self._profile_card = Card("Profile", "From the SEC's submissions API")
        row = QHBoxLayout()
        row.setSpacing(SPACE_L * 2)
        self._profile_left = StatTable(_PROFILE_LEFT, value_header="")
        self._profile_right = StatTable(_PROFILE_RIGHT, value_header="")
        row.addWidget(self._profile_left, 1)
        row.addWidget(self._profile_right, 1)
        self._profile_card.body.addLayout(row)
        self._former = Note("ph.info", "info")
        self._profile_card.body.addWidget(self._former)      # attach before showing
        self._former.setVisible(False)
        return self._profile_card

    def _build_filings(self) -> Card:
        self._filings_card = Card("Filings", "")
        self._open_button = button("Open on EDGAR", icon_name="ph.arrow-square-out",
                                   on_click=self.open_selected)
        self._index_button = button("Open the index", icon_name="ph.folder-open",
                                    on_click=lambda: self.open_selected(index=True))
        self._compare_button = button("Compare", icon_name="mdi6.file-compare",
                                      on_click=self.compare_selected)
        self._compare_button.setToolTip("What this 10-K or 10-Q changed against the one before")
        self._filings_card.add_action(self._compare_button)     # attach before hiding
        self._compare_button.setVisible(self._compare is not None)
        self._filings_card.add_action(self._open_button)
        self._filings_card.add_action(self._index_button)
        self._stack = QStackedWidget()
        self._table = DataTable(COLUMNS, stretch=2, row_height=_ROW)
        self._table.cellDoubleClicked.connect(lambda row, _col: self._open_row(row))
        self._empty = EmptyState("ph.folder-open", "No company yet",
                                 "Enter a ticker or CIK on the right.")
        self._stack.addWidget(self._table)
        self._stack.addWidget(self._empty)
        self._stack.setCurrentWidget(self._empty)
        self._stack.setMinimumHeight(14 * _ROW + 40)
        self._filings_card.body.addWidget(self._stack, 1)
        return self._filings_card

    def _build_company(self, saved: dict) -> Card:
        card = Card("Company", "Its SEC profile and filings, as stored")
        self._identifier = Field("Ticker or CIK", saved.get("identifier", ""), _INNER,
                                 placeholder="e.g. MSFT", uppercase=True)
        self._identifier.committed.connect(lambda: self.show(False))
        card.body.addWidget(self._identifier)
        row = QHBoxLayout()
        row.setSpacing(SPACE_M)
        row.addWidget(button("Show", "primary", "ph.magnifying-glass",
                             on_click=lambda: self.show(False)), 1)
        row.addWidget(button("Fetch from SEC", icon_name="ph.cloud-arrow-down",
                             on_click=lambda: self.show(True)), 1)
        card.body.addLayout(row)
        self._identity_note = Note("ph.info", "info", width=SIDE_PANEL_WIDTH - 2 * SPACE_L)
        self._identity_note.set_text(
            'Fetching filings needs your SEC identity: add [sec] identity = "Your Name '
            'you@example.com" to settings.toml and restart. A stored index shows without it.')
        card.body.addWidget(self._identity_note)              # attach before showing
        self._identity_note.setVisible(not self._fundamentals.has_identity)
        self._note = Note("ph.warning", "info", width=SIDE_PANEL_WIDTH - 2 * SPACE_L)
        card.body.addWidget(self._note)
        self._note.setVisible(False)
        return card

    def _build_filters(self, saved: dict) -> Card:
        card = Card("Filter", "Applied as you choose")
        group, since = saved.get("group"), saved.get("since")
        self._group = SelectField("Forms", list(GROUPS), group if group in GROUPS else ALL,
                                  _INNER)
        self._form = Field("Form contains", saved.get("form", ""), _HALF, placeholder="10-K",
                           uppercase=True)
        self._since = SelectField("Filed in the last", list(SINCE),
                                  since if since in SINCE else "All", _HALF)
        card.body.addWidget(self._group)
        card.body.addLayout(form_grid([self._form, self._since], 2))
        self._group.select.current_changed.connect(lambda _v: self._render_filings())
        self._since.select.current_changed.connect(lambda _v: self._render_filings())
        self._form.edit.textChanged.connect(lambda _t: self._render_filings())
        exports = QHBoxLayout()
        exports.addWidget(button("Export CSV…", icon_name="ph.download-simple",
                                 on_click=self._export_dialog))
        exports.addStretch(1)
        card.body.addLayout(exports)
        return card

    # ---------------------------------------------------------- lifecycle
    def on_show(self) -> None:
        if not self._shown_once:
            self._shown_once = True
            if self._identifier.text():
                self.show(False)

    def on_hide(self) -> None:
        self._state_store.save(_STATE_KEY, {
            "identifier": self._identifier.text(), "group": self._group.current(),
            "form": self._form.text(), "since": self._since.current()})

    @property
    def result(self) -> CompanyFilings | None:
        return self._result

    @property
    def shown(self) -> list[Filing]:
        """The filings the table lists, after the filters."""
        return list(self._shown)

    # --------------------------------------------------------------- show
    def show_ticker(self, ticker: str) -> None:
        """Public: show ``ticker`` from the store (the Description page's
        shortcuts, DES)."""
        self._identifier.set_text(ticker)
        self.show(False)

    def show(self, refresh: bool = False) -> None:
        """Public: the company's profile and filings from the store, or
        fetched from the SEC first when ``refresh``."""
        try:
            identifier = self._identifier.required_text()
        except ValueError as exc:
            self._header.set_status(str(exc), error=True)
            return
        self._token += 1
        token = self._token
        self._header.set_status(f"{'Fetching' if refresh else 'Reading'} {identifier}…")
        self._tasks.submit(lambda: self._fundamentals.filings(identifier, refresh),
                           on_done=lambda result: self._on_done(token, result),
                           on_error=lambda exc: self._on_failed(token, exc))

    def _on_done(self, token: int, result: CompanyFilings) -> None:
        if token != self._token:
            return   # superseded by a later lookup
        self._result = result
        p = result.profile
        self._header.set_status(f"{p.name} · CIK {result.cik} · {len(result.filings):,} "
                                f"filings · fetched {result.fetched_at:%Y-%m-%d %H:%M}")
        self._note.set_text(result.note)
        self._note.setVisible(bool(result.note))
        self._render_profile(result)
        self._render_filings()

    def _on_failed(self, token: int, exc: Exception) -> None:
        if token != self._token:
            return
        self._result, self._shown = None, []
        self._empty.set_text("Couldn't show the filings", str(exc))
        self._stack.setCurrentWidget(self._empty)
        self._profile_left.clear()
        self._profile_right.clear()
        self._former.setVisible(False)
        self._header.set_status(str(exc), error=True)
        _logger.warning("filings: %s", exc)

    # ------------------------------------------------------------- render
    def _render_profile(self, result: CompanyFilings) -> None:
        p = result.profile
        left, right = self._profile_left, self._profile_right
        left.set_value("name", p.name)
        left.set_value("cik", str(result.cik))
        left.set_value("entity", p.entity_type or "—")
        left.set_value("category", p.category or "—")
        left.set_value("tickers", ", ".join(p.tickers) or "—")
        left.set_value("exchanges", ", ".join(p.exchanges) or "—")
        left.set_value("sic", f"{p.sic} · {p.sic_description}" if p.sic else "—")
        right.set_value("fye", p.fiscal_year_end_text or "—")
        right.set_value("state", p.state_of_incorporation or "—")
        right.set_value("ein", p.ein or "—")
        right.set_value("address", p.business_address or "—")
        right.set_value("phone", p.phone or "—")
        right.set_value("website", p.website or "—")
        if p.former_names:
            self._former.set_text("Formerly: " + "; ".join(
                f"{name} ({start or '?'} to {end or '?'})" for name, start, end in p.former_names))
        self._former.setVisible(bool(p.former_names))

    def _render_filings(self) -> None:
        if self._result is None:
            return
        years = SINCE[self._since.current()]
        since = None if years is None else _years_ago(years, self._today())
        self._shown = select(self._result.filings, self._group.current(), self._form.text(),
                             since)
        cik = self._result.cik
        rows, tips = [], []
        for f in self._shown:
            tip = (f"{f.form} · accession {f.accession}\n{f.document_url(cik)}\n"
                   "Double-click to open it on EDGAR")
            rows.append([f.filed, f.form, f.title, f.report_date or "—", size_text(f.size),
                         ("XBRL", PALETTE.text_secondary) if f.xbrl else ""])
            tips.append([tip] * len(COLUMNS))
        self._table.set_rows(rows, tips)
        self._table.scrollToTop()
        self._stack.setCurrentWidget(self._table)
        total = len(self._result.filings)
        self._filings_card.set_subtitle(
            f"{len(self._shown):,} of {total:,} filings, latest first · double-click one to "
            "open it on EDGAR")

    # --------------------------------------------------------------- open
    def _open_row(self, row: int, index: bool = False) -> None:
        if self._result is None or not 0 <= row < len(self._shown):
            return
        f = self._shown[row]
        self._open_url(f.index_url(self._result.cik) if index
                       else f.document_url(self._result.cik))

    def open_selected(self, index: bool = False) -> None:
        """Public: open the selected filing on EDGAR, or its index."""
        row = self._table.selected_row()
        if row < 0:
            self._header.set_status("Select a filing first.", error=True)
            return
        self._open_row(row, index)

    def compare_selected(self) -> None:
        """Public: open Filing compare on the selected 10-K or 10-Q."""
        row = self._table.selected_row()
        if self._result is None or not 0 <= row < len(self._shown):
            self._header.set_status("Select a 10-K or a 10-Q first.", error=True)
            return
        filing = self._shown[row]
        if filing.form not in FORMS:
            self._header.set_status(f"Filing compare reads 10-Ks and 10-Qs, not a {filing.form}: "
                                    "select one of those.", error=True)
            return
        self._compare(self._result.ticker or str(self._result.cik), filing.accession)

    # -------------------------------------------------------------- export
    def _export_dialog(self) -> None:
        if self._result is None:
            self._header.set_status("Show a company first.", error=True)
            return
        name = f"{self._result.ticker or self._result.cik}_filings.csv"
        path, _filter = QFileDialog.getSaveFileName(
            self, "Export the filings shown", str(Path.home() / name), "CSV files (*.csv)")
        if path:
            self.export(Path(path))

    def export(self, path: Path) -> None:
        """Public: write the filings shown to ``path`` as CSV."""
        if self._result is None:
            self._header.set_status("Show a company first.", error=True)
            return
        shown, cik = list(self._shown), self._result.cik
        self._tasks.submit(lambda: write_csv(shown, cik, path),
                           on_done=lambda p: self._header.set_status(f"Exported {p.name}."),
                           on_error=lambda exc: self._header.set_status(
                               f"Couldn't export: {exc}", error=True))
