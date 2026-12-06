"""Financials (FA): a company's three statements from its SEC filings (FA2).

Godel Terminal's FA. The statements are ``data/statements.py`` (FA1, D135)
and the company's facts come through ``FundamentalsService.statements``.
This page chooses and formats; every number on it is one cell of those
statements, so the table, the hover, the ratios and the exports agree.

- **The company:** a ticker or CIK. "Show" reads the stored filings, with
  no network. "Fetch from SEC" fetches them first, with the SEC identity
  setting, as the Valuation page's Refresh does.
- **Three statements, quarterly or yearly:** lines are rows and periods
  are columns, latest first. The quarterly view of a flow statement opens
  with the trailing twelve months.
- **Values** are in millions of the filing's currency (EPS in the
  currency, share counts in millions). Payments show as outflows,
  negative. Derived and computed cells are in lighter ink, and a missing
  cell is "—".
- **Hover any cell** for its provenance: the concept, period, value, form,
  filing date and accession of each fact behind it, or why it's missing.
- **Ratios** under the statement: the margins and revenue growth, each
  labelled as computed.
- **Export** writes the statement shown: CSV of the values, or JSON with
  every cell's provenance.

Threading: each lookup and export is a TaskRunner job. Each lookup carries
a token, and a result whose token was superseded is dropped.
"""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QStackedWidget

from quant_hub.data.statements import (
    RATIOS,
    Cell,
    Line,
    LineKind,
    Statement,
    Statements,
    Status,
    ratios,
    statement_lines,
    trailing_twelve_months,
    write_csv,
    write_json,
)
from quant_hub.gui.components import (
    Card,
    CardGrid,
    DataTable,
    EmptyState,
    Field,
    Note,
    PageHeader,
    SegmentedControl,
    button,
)
from quant_hub.gui.pages.base import ScrollPage, saved_grid
from quant_hub.gui.theme import PALETTE, SIDE_PANEL_WIDTH, SPACE_L, SPACE_M
from quant_hub.services.fundamentals import (
    STATEMENT_QUARTERS,
    STATEMENT_YEARS,
    CompanyStatements,
    FundamentalsService,
)
from quant_hub.storage.state_store import ViewStateStore
from quant_hub.tasks import TaskRunner

_logger = logging.getLogger(__name__)

_STATE_KEY = "financials"
STATEMENTS = {s.value: s for s in Statement}
QUARTERLY, YEARLY = "Quarterly", "Yearly"
VIEWS = (QUARTERLY, YEARLY)
SHOWN = {QUARTERLY: STATEMENT_QUARTERS, YEARLY: STATEMENT_YEARS}
_INNER = SIDE_PANEL_WIDTH - 2 * SPACE_L - 6
_ROW = 28
_STATUS_WORD = {Status.REPORTED: "Reported", Status.DERIVED: "Derived",
                Status.COMPUTED: "Computed", Status.MISSING: "Missing"}
_READING = (
    "Values are as filed, in millions of the filing's currency; EPS in the currency, share "
    "counts in millions. Payments (capex, acquisitions, dividends, buybacks, debt repaid) "
    "show as outflows, negative. Lighter cells are derived from year-to-date figures (Q2 = "
    "half − Q1, Q4 = year − nine months) or computed, and “—” is missing. A quarter is "
    "derived only from figures restated together. Hover any cell for the filings behind "
    "it, or the reason it's missing.")


def value_text(line: Line, value: float | None) -> str:
    """A cell's value as the table prints it (module docstring)."""
    if value is None:
        return "—"
    shown = line.shown(value)
    if line.kind is LineKind.PER_SHARE:
        return f"{shown:,.2f}"
    millions = shown / 1e6
    if line.kind is LineKind.SHARES:
        return f"{millions:,.1f}"
    return f"{millions:,.0f}" if abs(millions) >= 100 else f"{millions:,.1f}"


def _fact_text(fact) -> str:
    period = f"{fact.start} to {fact.end}" if fact.start else f"at {fact.end}"
    value = f"{fact.value:,.2f}" if "/" in fact.unit else f"{fact.value:,.0f}"
    return (f"{fact.concept} · {period} · {value} {fact.unit} · {fact.form} filed "
            f"{fact.filed} · {fact.accession}")


def provenance(cell: Cell) -> str:
    """A cell's hover text: its status and note, then each fact behind it."""
    word = _STATUS_WORD[cell.status]
    note = cell.note
    if note.lower().startswith(word.lower() + ":"):
        head = word + note[len(word):]
    else:
        head = word + (f". {note[0].upper()}{note[1:]}" if note else "")
    return "\n".join([head, *(_fact_text(f) for f in cell.facts)])


def _ink(cell: Cell) -> str | None:
    if cell.status is Status.MISSING:
        return PALETTE.muted
    if cell.status in (Status.DERIVED, Status.COMPUTED):
        return PALETTE.text_secondary
    return None


def _cell(text: str, cell: Cell):
    ink = _ink(cell)
    return (text, ink) if ink else text


class FinancialsPage(ScrollPage):
    def __init__(self, fundamentals: FundamentalsService, tasks: TaskRunner,
                 state_store: ViewStateStore) -> None:
        super().__init__()
        self._fundamentals = fundamentals
        self._tasks = tasks
        self._state_store = state_store
        saved = state_store.load(_STATE_KEY)
        self._saved = saved
        self._statement = STATEMENTS.get(saved.get("statement"), Statement.INCOME)
        self._view = saved.get("view") if saved.get("view") in VIEWS else QUARTERLY
        self._result: CompanyStatements | None = None
        self._token = 0
        self._shown_once = False

        self._header = PageHeader(
            "Financials", "FA: a company's income statement, balance sheet and cash flow, "
                          "from its SEC filings")
        self.body.addWidget(self._header)

        grid = CardGrid()
        grid.add_column([("statement", self._build_statement(), 22),
                         ("ratios", self._build_ratios(), None)], x=0, w=9)
        grid.add_column([("company", self._build_company(saved), None),
                         ("reading", self._build_reading(), None)],
                        x=9, w=3, min_width=SIDE_PANEL_WIDTH)
        self._grid = saved_grid(grid, state_store, f"{_STATE_KEY}.cards")
        self.body.addWidget(grid, 1)

    # ------------------------------------------------------------- building
    def _build_statement(self) -> Card:
        self._statement_card = Card("Statements", "")
        self._statements = SegmentedControl(list(STATEMENTS), self._statement.value)
        self._statements.changed.connect(self._on_statement)
        self._statement_card.add_action(self._statements)
        self._views = SegmentedControl(list(VIEWS), self._view)
        self._views.changed.connect(self._on_view)
        self._statement_card.add_action(self._views)
        self._stack = QStackedWidget()
        self._table = DataTable([("", "left")], row_height=_ROW)
        self._table.balance_columns()
        self._empty = EmptyState("ph.files", "No company yet",
                                 "Enter a ticker or CIK on the right.")
        self._stack.addWidget(self._table)
        self._stack.addWidget(self._empty)
        self._stack.setCurrentWidget(self._empty)
        self._stack.setMinimumHeight(16 * _ROW + 40)
        self._statement_card.body.addWidget(self._stack, 1)
        return self._statement_card

    def _build_ratios(self) -> Card:
        card = Card("Ratios", "Computed from the statements' lines; hover for the parts")
        self._ratios = DataTable([("", "left")], row_height=_ROW)
        self._ratios.balance_columns()
        self._ratios.setMinimumHeight(len(RATIOS) * _ROW + 40)
        card.body.addWidget(self._ratios)
        return card

    def _build_company(self, saved: dict) -> Card:
        card = Card("Company", "Its SEC filings, as stored")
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
            'you@example.com" to settings.toml and restart. Stored filings show without it.')
        # Attach before showing: a parentless widget shown is a stray window.
        card.body.addWidget(self._identity_note)
        self._identity_note.setVisible(not self._fundamentals.has_identity)
        self._note = Note("ph.warning", "info", width=SIDE_PANEL_WIDTH - 2 * SPACE_L)
        self._note.setVisible(False)
        card.body.addWidget(self._note)
        exports = QHBoxLayout()
        exports.setSpacing(SPACE_M)
        exports.addWidget(button("Export CSV…", icon_name="ph.download-simple",
                                 on_click=lambda: self._export_dialog("csv")))
        exports.addWidget(button("Export JSON…", icon_name="ph.download-simple",
                                 on_click=lambda: self._export_dialog("json")))
        exports.addStretch(1)
        card.body.addLayout(exports)
        return card

    def _build_reading(self) -> Card:
        card = Card("Reading the statements")
        note = Note("ph.info", "info", width=SIDE_PANEL_WIDTH - 2 * SPACE_L, reading=True)
        note.set_text(_READING)
        card.body.addWidget(note)
        return card

    # ---------------------------------------------------------- lifecycle
    def on_show(self) -> None:
        if not self._shown_once:
            self._shown_once = True
            if self._identifier.text():
                self.show(False)

    def on_hide(self) -> None:
        self._state_store.save(_STATE_KEY, {
            "identifier": self._identifier.text(), "statement": self._statement.value,
            "view": self._view})

    @property
    def result(self) -> CompanyStatements | None:
        return self._result

    # --------------------------------------------------------------- show
    def show_ticker(self, ticker: str) -> None:
        """Public: show ``ticker`` from the store (the Description page's
        shortcuts, DES)."""
        self._identifier.set_text(ticker)
        self.show(False)

    def show(self, refresh: bool = False) -> None:
        """Public: the company's statements from the store, or fetched from
        the SEC first when ``refresh``."""
        try:
            identifier = self._identifier.required_text()
        except ValueError as exc:
            self._header.set_status(str(exc), error=True)
            return
        self._token += 1
        token = self._token
        self._header.set_status(f"{'Fetching' if refresh else 'Reading'} {identifier}…")
        self._tasks.submit(lambda: self._fundamentals.statements(identifier, refresh),
                           on_done=lambda result: self._on_done(token, result),
                           on_error=lambda exc: self._on_failed(token, exc))

    def _on_done(self, token: int, result: CompanyStatements) -> None:
        if token != self._token:
            return   # superseded by a later lookup
        self._result = result
        name = f"{result.company} ({result.ticker})" if result.ticker else result.company
        self._header.set_status(f"{name} · CIK {result.cik} · SEC filings fetched "
                                f"{result.fetched_at:%Y-%m-%d %H:%M}")
        self._note.set_text(result.note)
        self._note.setVisible(bool(result.note))
        self._render()

    def _on_failed(self, token: int, exc: Exception) -> None:
        if token != self._token:
            return
        self._result = None
        self._empty.set_text("Couldn't show the statements", str(exc))
        self._stack.setCurrentWidget(self._empty)
        self._statement_card.set_subtitle("")       # it named the company shown before
        self._note.setVisible(False)
        self._ratios.set_rows([])
        self._header.set_status(str(exc), error=True)
        _logger.warning("financials: %s", exc)

    # ------------------------------------------------------------- render
    def _on_statement(self, name: str) -> None:
        self._statement = STATEMENTS[name]
        self._render()

    def _on_view(self, view: str) -> None:
        self._view = view
        self._render()

    def _full(self) -> Statements | None:
        if self._result is None:
            return None
        return self._result.quarterly if self._view == QUARTERLY else self._result.yearly

    def shown(self) -> Statements | None:
        """The statements as the table shows them: the view's last 12
        quarters or 10 years."""
        full = self._full()
        return None if full is None else full.last(SHOWN[self._view])

    def _render(self) -> None:
        full, shown = self._full(), self.shown()
        if full is None:
            return
        if not shown.periods:
            self._empty.set_text(f"No {self._view.lower()} statements", shown.note)
            self._stack.setCurrentWidget(self._empty)
            self._ratios.set_rows([])
            return
        order = list(range(len(shown.periods)))[::-1]
        ttm = self._view == QUARTERLY and self._statement is not Statement.BALANCE
        money = shown.currency
        columns = [(f"{money} millions", "left")] + ([("TTM", "right")] if ttm else []) + [
            (shown.periods[i].label, "right") for i in order]
        rows, tips = [], []
        for line in statement_lines(self._statement):
            cells = shown.row(line.key)
            row, tip = [line.label], [line.label]
            if ttm:
                total = trailing_twelve_months(full, line.key)
                row.append(_cell(value_text(line, total.value), total))
                tip.append(provenance(total))
            for i in order:
                row.append(_cell(value_text(line, cells[i].value), cells[i]))
                tip.append(provenance(cells[i]))
            rows.append(row)
            tips.append(tip)
        self._table.set_columns(columns)
        self._table.set_rows(rows, tips)
        self._stack.setCurrentWidget(self._table)
        result = self._result
        name = f"{result.company} ({result.ticker})" if result.ticker else result.company
        self._statement_card.set_subtitle(
            f"{name} · {self._view.lower()}, latest first · {money} millions, EPS in {money}, "
            f"shares in millions · lighter: derived or computed · hover for the source")
        self._render_ratios(full, shown, order)

    def _render_ratios(self, full: Statements, shown: Statements, order: list[int]) -> None:
        table = ratios(full)
        cut = len(full.periods) - len(shown.periods)
        self._ratios.set_columns([("", "left")] + [(shown.periods[i].label, "right")
                                                   for i in order])
        rows, tips = [], []
        for key, label, _line in RATIOS:
            cells = table[key][cut:]
            rows.append([label, *(_cell("—" if cells[i].value is None
                                        else f"{cells[i].value:.1%}", cells[i])
                                  for i in order)])
            tips.append([label, *(provenance(cells[i]) for i in order)])
        self._ratios.set_rows(rows, tips)

    # -------------------------------------------------------------- export
    def _export_dialog(self, kind: str) -> None:
        if self._result is None:
            self._header.set_status("Show a company first.", error=True)
            return
        name = (f"{self._result.ticker or self._result.cik}_"
                f"{self._statement.name.lower()}_{self._view.lower()}.{kind}")
        filters = "JSON files (*.json)" if kind == "json" else "CSV files (*.csv)"
        path, _filter = QFileDialog.getSaveFileName(
            self, f"Export the statement as {kind.upper()}", str(Path.home() / name), filters)
        if path:
            self.export(Path(path))

    def export(self, path: Path) -> None:
        """Public: write the statement shown to ``path``: JSON (with every
        cell's provenance) for a .json path, CSV otherwise."""
        shown = self.shown()
        if shown is None:
            self._header.set_status("Show a company first.", error=True)
            return
        result, statement = self._result, self._statement
        if path.suffix.lower() == ".json":
            def work():
                return write_json(shown, statement, path, company=result.company,
                                  cik=result.cik, ticker=result.ticker)
        else:
            def work():
                return write_csv(shown, statement, path)
        self._tasks.submit(work, on_done=lambda p: self._header.set_status(f"Exported {p.name}."),
                           on_error=lambda exc: self._header.set_status(
                               f"Couldn't export: {exc}", error=True))
