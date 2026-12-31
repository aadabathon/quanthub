"""Earnings matrix (EM): one metric by quarter and fiscal year, its growth,
and trailing multiples (EM, D138).

Godel's EM, on FA1's statements. The math is ``data/earnings_matrix.py``
and the gathering ``services/earnings_matrix.py``. This page chooses and
formats; every number is one cell from there, so the table, the chart,
the hover and the exports agree.

- **The company:** a ticker or CIK. "Show" reads the stored filings with
  no network, and "Fetch from SEC" fetches them first, as on the
  Financials page.
- **The matrix:** Q1–Q4 and the year as rows, fiscal years as columns,
  latest first. It shows values, or growth year over year or period over
  period, where "n/m" is a rate from a zero or negative base.
- **The chart:** the metric's quarters over time, as values or year-over-
  year growth. A missing quarter is a gap.
- **The multiples:** at the latest stored close over the last four
  quarters, and at each past fiscal year's closing price. Market cap and
  enterprise value are shown, since every multiple is built on them.
- **Hover any cell** for its provenance, as on the Financials page.
  Export the table shown as CSV, or everything as JSON with provenance.

Threading: each lookup and export is a TaskRunner job. Each lookup carries
a token, and a result whose token was superseded is dropped.
"""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QStackedWidget

from quant_hub.data.earnings_matrix import (
    METRICS,
    MULTIPLES,
    ROWS,
    YEARS,
    Matrix,
    Metric,
    MultipleColumn,
    growth,
    is_nm,
    matrix,
    metric_row,
    metrics,
    multiples,
    write_csv,
    write_json,
)
from quant_hub.data.statements import LINES, Cell, LineKind, Status
from quant_hub.gui.charts import Panel, Series, StackedTimeSeries
from quant_hub.gui.components import (
    Card,
    CardGrid,
    DataTable,
    EmptyState,
    Field,
    Note,
    PageHeader,
    SegmentedControl,
    Select,
    button,
)
from quant_hub.gui.pages.base import ScrollPage, saved_grid
from quant_hub.gui.pages.financials import provenance
from quant_hub.gui.theme import PALETTE, SIDE_PANEL_WIDTH, SPACE_L, SPACE_M
from quant_hub.services.earnings_matrix import EarningsMatrixData, EarningsMatrixService
from quant_hub.storage.state_store import ViewStateStore
from quant_hub.tasks import TaskRunner

_logger = logging.getLogger(__name__)

_STATE_KEY = "earnings_matrix"
VALUES, GROWTH = "Values", "Growth"
YOY, POP = "YoY", "PoP"
_INNER = SIDE_PANEL_WIDTH - 2 * SPACE_L - 6
_ROW = 28
_LABELS = {m.label: m.key for m in metrics()}
_READING = (
    "The matrix reads the stored SEC filings: quarters are as the Financials page shows "
    "them, the year is the year's own figure, and a balance-sheet line's year is its "
    "year-end balance. Growth is x ÷ base − 1; from a zero or negative base it's “n/m”. "
    "Multiples are built on market cap (the close × the cover page's shares outstanding) "
    "and enterprise value (market cap + debt − cash − short-term investments; preferred "
    "stock and minority interests aren't in the statements). Without a recent count, the "
    "diluted shares stand in, or there's no market cap. There are no forward "
    "estimates: past fiscal years' multiples stand in for them. Hover any cell for its "
    "source.")


def metric_text(metric: Metric, value: float | None) -> str:
    """A matrix value as the table prints it: millions, EPS in the
    currency, share counts in millions; an outflow negated."""
    if value is None:
        return "—"
    line = LINES.get(metric.key)
    shown = line.shown(value) if line is not None else value
    if metric.kind is LineKind.PER_SHARE:
        return f"{shown:,.2f}"
    millions = shown / 1e6
    if metric.kind is LineKind.SHARES:
        return f"{millions:,.1f}"
    return f"{millions:,.0f}" if abs(millions) >= 100 else f"{millions:,.1f}"


def ratio_text(key: str, cell: Cell) -> str:
    if is_nm(cell):
        return "n/m"
    if cell.value is None:
        return "—"
    if key == "dividend_yield":
        return f"{cell.value:.2%}"
    if key in ("market_cap", "enterprise_value"):
        return f"{cell.value / 1e6:,.0f}"
    return f"{cell.value:,.1f}x"


def _ink(cell: Cell) -> str | None:
    if cell.status is Status.MISSING:
        return PALETTE.muted
    if cell.status in (Status.DERIVED, Status.COMPUTED):
        return PALETTE.text_secondary
    return None


def _cell(text: str, cell: Cell):
    ink = _ink(cell)
    return (text, ink) if ink else text


class EarningsMatrixPage(ScrollPage):
    def __init__(self, service: EarningsMatrixService, tasks: TaskRunner,
                 state_store: ViewStateStore) -> None:
        super().__init__()
        self._service = service
        self._tasks = tasks
        self._state_store = state_store
        saved = state_store.load(_STATE_KEY)
        self._metric = saved.get("metric") if saved.get("metric") in METRICS else "revenue"
        self._view = saved.get("view") if saved.get("view") in (VALUES, GROWTH) else VALUES
        self._rate = saved.get("rate") if saved.get("rate") in (YOY, POP) else YOY
        self._data: EarningsMatrixData | None = None
        self._matrix: Matrix | None = None
        self._columns: tuple[MultipleColumn, ...] = ()
        self._token = 0
        self._shown_once = False

        self._header = PageHeader(
            "Earnings matrix", "EM: one metric by quarter and fiscal year, its growth, and "
                               "trailing multiples, from SEC filings")
        self.body.addWidget(self._header)
        grid = CardGrid()
        grid.add_column([("matrix", self._build_matrix(), 11),
                         ("chart", self._build_chart(), 11),
                         ("multiples", self._build_multiples(), None)], x=0, w=9)
        grid.add_column([("company", self._build_company(saved), None),
                         ("reading", self._build_reading(), None)],
                        x=9, w=3, min_width=SIDE_PANEL_WIDTH)
        self._grid = saved_grid(grid, state_store, f"{_STATE_KEY}.cards")
        self.body.addWidget(grid, 1)

    # ------------------------------------------------------------- building
    def _build_matrix(self) -> Card:
        self._matrix_card = Card("Matrix", "")
        self._metric_select = Select(min_width=220)
        self._metric_select.set_items(list(_LABELS), METRICS[self._metric].label)
        self._metric_select.current_changed.connect(self._on_metric)
        self._matrix_card.add_action(self._metric_select)
        self._views = SegmentedControl([VALUES, GROWTH], self._view)
        self._views.changed.connect(self._on_view)
        self._matrix_card.add_action(self._views)
        self._rates = SegmentedControl([YOY, POP], self._rate)
        self._rates.changed.connect(self._on_rate)
        self._matrix_card.add_action(self._rates)
        self._stack = QStackedWidget()
        self._table = DataTable([("", "left")], row_height=_ROW)
        self._table.balance_columns()
        self._empty = EmptyState("ph.grid-four", "No company yet",
                                 "Enter a ticker or CIK on the right.")
        self._stack.addWidget(self._table)
        self._stack.addWidget(self._empty)
        self._stack.setCurrentWidget(self._empty)
        self._stack.setMinimumHeight(len(ROWS) * _ROW + 40)
        self._matrix_card.body.addWidget(self._stack, 1)
        return self._matrix_card

    def _build_chart(self) -> Card:
        self._chart_card = Card("By quarter", "")
        self._chart = StackedTimeSeries()
        self._chart.setMinimumHeight(200)
        self._chart_card.body.addWidget(self._chart, 1)
        return self._chart_card

    def _build_multiples(self) -> Card:
        card = Card("Multiples", "Trailing, at the stored closes; past years at their "
                                 "year-end close; hover for the inputs")
        self._multiples = DataTable([("", "left")], row_height=_ROW)
        self._multiples.balance_columns()
        self._multiples.setMinimumHeight((len(MULTIPLES) + 2) * _ROW + 40)
        card.body.addWidget(self._multiples)
        return card

    def _build_company(self, saved: dict) -> Card:
        card = Card("Company", "Its SEC filings and stored closes")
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
        card.body.addWidget(self._identity_note)          # attach before showing
        self._identity_note.setVisible(not self._service.has_identity)
        self._note = Note("ph.info", "info", width=SIDE_PANEL_WIDTH - 2 * SPACE_L)
        card.body.addWidget(self._note)
        self._note.setVisible(False)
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
        card = Card("Reading the matrix")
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
            "identifier": self._identifier.text(), "metric": self._metric,
            "view": self._view, "rate": self._rate})

    @property
    def data(self) -> EarningsMatrixData | None:
        return self._data

    @property
    def shown_matrix(self) -> Matrix | None:
        """The matrix as the table shows it: the latest fiscal years."""
        return None if self._matrix is None else self._matrix.first(YEARS)

    # --------------------------------------------------------------- show
    def show_ticker(self, ticker: str) -> None:
        """Public: show ``ticker`` from the store (the Description page's
        shortcuts, DES)."""
        self._identifier.set_text(ticker)
        self.show(False)

    def show(self, refresh: bool = False) -> None:
        """Public: the company's matrix from the store, or fetched from the
        SEC first when ``refresh``."""
        try:
            identifier = self._identifier.required_text()
        except ValueError as exc:
            self._header.set_status(str(exc), error=True)
            return
        self._token += 1
        token = self._token
        self._header.set_status(f"{'Fetching' if refresh else 'Reading'} {identifier}…")
        self._tasks.submit(lambda: self._service.load(identifier, refresh),
                           on_done=lambda data: self._on_done(token, data),
                           on_error=lambda exc: self._on_failed(token, exc))

    def _on_done(self, token: int, data: EarningsMatrixData) -> None:
        if token != self._token:
            return   # superseded by a later lookup
        self._data = data
        st = data.statements
        name = f"{st.company} ({st.ticker})" if st.ticker else st.company
        self._header.set_status(f"{name} · CIK {st.cik} · SEC filings fetched "
                                f"{st.fetched_at:%Y-%m-%d %H:%M}")
        notes = [n for n in (st.note, data.closes_note) if n]
        self._note.set_text(". ".join(n[0].upper() + n[1:] for n in notes) + ".")
        self._note.setVisible(bool(notes))
        self._columns = multiples(st.quarterly, st.yearly, data.closes, st.cover_shares)
        self._compute()

    def _on_failed(self, token: int, exc: Exception) -> None:
        if token != self._token:
            return
        self._data, self._matrix, self._columns = None, None, ()
        self._empty.set_text("Couldn't build the matrix", str(exc))
        self._stack.setCurrentWidget(self._empty)
        self._chart.clear()
        self._multiples.set_rows([])
        self._header.set_status(str(exc), error=True)
        _logger.warning("earnings matrix: %s", exc)

    # ------------------------------------------------------------- render
    def _on_metric(self, label: str) -> None:
        self._metric = _LABELS[label]
        self._compute()

    def _on_view(self, view: str) -> None:
        self._view = view
        self._render()

    def _on_rate(self, rate: str) -> None:
        self._rate = rate
        self._render()

    def _compute(self) -> None:
        if self._data is None:
            return
        st = self._data.statements
        self._matrix = matrix(st.quarterly, st.yearly, self._metric, YEARS + 1)
        self._render()
        self._render_multiples()

    def _rates_table(self) -> dict:
        return growth(self._matrix, period_over_period=self._rate == POP)

    def _render(self) -> None:
        self._rates.setVisible(self._view == GROWTH)
        if self._matrix is None:
            return
        shown = self.shown_matrix
        if not shown.years:
            self._empty.set_text("No fiscal years", self._data.statements.quarterly.note
                                 or "No statements in the stored filings.")
            self._stack.setCurrentWidget(self._empty)
            return
        values = self._view == VALUES
        cells = shown.cells if values else self._rates_table()
        columns = [(f"{shown.currency} millions" if values else
                    ("Year over year" if self._rate == YOY else "Period over period"),
                    "left")] + [(f"FY{fy}", "right") for fy in shown.years]
        rows, tips = [], []
        for row in ROWS:
            line = cells[row][:len(shown.years)]
            texts = [metric_text(shown.metric, c.value) if values else
                     ("n/m" if is_nm(c) else "—" if c.value is None else f"{c.value:+.1%}")
                     for c in line]
            rows.append([row, *(_cell(t, c) for t, c in zip(texts, line, strict=True))])
            tips.append([row, *(provenance(c) for c in line)])
        self._table.set_columns(columns)
        self._table.set_rows(rows, tips)
        self._stack.setCurrentWidget(self._table)
        st = self._data.statements
        name = f"{st.company} ({st.ticker})" if st.ticker else st.company
        what = "values" if values else f"growth, {self._rate}"
        self._matrix_card.set_subtitle(
            f"{name} · {shown.metric.label}, {what} · fiscal years latest first · lighter: "
            "derived or computed · hover for the source")
        self._render_chart()

    def _render_chart(self) -> None:
        st = self._data.statements
        q = st.quarterly
        values = self._view == VALUES
        cells = metric_row(q, self._metric)
        if values:
            points = [(p.end, c.value) for p, c in zip(q.periods, cells, strict=True)]
            scale = 1.0 if self._matrix.metric.kind is LineKind.PER_SHARE else 1e6
            line = LINES.get(self._metric)
            ys = [np.nan if v is None else (line.shown(v) if line else v) / scale
                  for _d, v in points]
            title = f"{self._matrix.metric.label}, by quarter"
            fmt, axis = ("{:,.2f}" if scale == 1.0 else "{:,.0f}"), "price"
        else:
            by = {(p.fiscal_year, p.quarter): p.end for p in q.periods}
            rates = growth(self._matrix)
            points = sorted((by[(fy, n)], rates[row][j].value)
                            for j, fy in enumerate(self._matrix.years)
                            for n, row in enumerate(ROWS[:4], start=1) if (fy, n) in by)
            ys = [np.nan if v is None else v for _d, v in points]
            title = f"{self._matrix.metric.label}, growth year over year, by quarter"
            fmt, axis = "{:+.1%}", "percent"
        if not points:
            self._chart.clear()
            return
        dates = pd.DatetimeIndex([pd.Timestamp(d) for d, _v in points])
        self._chart_card.set_subtitle("Each quarter at its end date; a missing quarter is a gap")
        self._chart.set_panels(dates, [Panel(title, [Series(
            self._matrix.metric.label, np.asarray(ys, dtype=float), PALETTE.series, 1.6,
            fmt=fmt)], axis=axis, zero_line=not values)])

    def _render_multiples(self) -> None:
        if not self._columns:
            self._multiples.set_rows([])
            return
        columns = self._columns
        self._multiples.set_columns([("USD millions; multiples", "left")]
                                    + [(c.label, "right") for c in columns])
        names = [("market_cap", "Market cap"), ("enterprise_value", "Enterprise value")] + [
            (key, label) for key, label, _n, _d in MULTIPLES]
        rows, tips = [], []
        for key, label in names:
            cells = [c.market_cap if key == "market_cap" else
                     c.enterprise_value if key == "enterprise_value" else c.ratios[key]
                     for c in columns]
            rows.append([label, *(_cell(ratio_text(key, c), c) for c in cells)])
            tips.append([label, *(provenance(c) for c in cells)])
        self._multiples.set_rows(rows, tips)

    # -------------------------------------------------------------- export
    def _export_dialog(self, kind: str) -> None:
        if self._matrix is None:
            self._header.set_status("Show a company first.", error=True)
            return
        st = self._data.statements
        name = f"{st.ticker or st.cik}_em_{self._metric}.{kind}"
        filters = "JSON files (*.json)" if kind == "json" else "CSV files (*.csv)"
        path, _filter = QFileDialog.getSaveFileName(
            self, f"Export the matrix as {kind.upper()}", str(Path.home() / name), filters)
        if path:
            self.export(Path(path))

    def export(self, path: Path) -> None:
        """Public: JSON (the matrix, both growth tables and the multiples,
        with provenance) for a .json path; else CSV of the table shown."""
        shown = self.shown_matrix
        if shown is None:
            self._header.set_status("Show a company first.", error=True)
            return
        st, columns, full = self._data.statements, self._columns, self._matrix
        if path.suffix.lower() == ".json":
            def work():          # the full matrix: its oldest year is the growth's base
                return write_json(full, columns, path, company=st.company, cik=st.cik,
                                  ticker=st.ticker)
        else:
            rates = None if self._view == VALUES else growth(
                self._matrix, period_over_period=self._rate == POP)
            if rates is not None:
                rates = {r: c[:len(shown.years)] for r, c in rates.items()}

            def work():
                return write_csv(shown, path, rates)
        self._tasks.submit(work, on_done=lambda p: self._header.set_status(f"Exported {p.name}."),
                           on_error=lambda exc: self._header.set_status(
                               f"Couldn't export: {exc}", error=True))
