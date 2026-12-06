"""Short interest (SI): a stock's short interest over time (S2, D140).

Godel's SI, on FINRA's twice-monthly reports from Massive
(``data/short_interest.py``) through ``CorporateActionsService``.

- **The ticker:** "Show" reads the stored reports with no network; "Fetch
  from Massive" fetches them first, with the ``[massive] key`` setting.
- **The latest report:** shares short, the change since the report
  before, days to cover, average daily volume, and the settlement date.
- **The chart,** by settlement date: shares short, days to cover, and the
  stored close on or before each date.
- **The reports,** latest first, with each one's change.

Threading: each lookup is a TaskRunner job with a token.
"""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd
from PySide6.QtWidgets import QHBoxLayout, QStackedWidget

from quant_hub.data.short_interest import rows as report_rows
from quant_hub.gui.charts import Panel, Series, StackedTimeSeries
from quant_hub.gui.components import (
    Card,
    CardGrid,
    DataTable,
    EmptyState,
    Field,
    MetricTile,
    Note,
    PageHeader,
    button,
    metric_row,
)
from quant_hub.gui.pages.base import ScrollPage, saved_grid
from quant_hub.gui.theme import PALETTE, SIDE_PANEL_WIDTH, SPACE_L, SPACE_M
from quant_hub.services.corporate_actions import CorporateActionsService, CorporateData
from quant_hub.storage.state_store import ViewStateStore
from quant_hub.tasks import TaskRunner

_logger = logging.getLogger(__name__)

_STATE_KEY = "short_interest"
_INNER = SIDE_PANEL_WIDTH - 2 * SPACE_L - 6
_ROW = 28
COLUMNS = [("Settled", "left"), ("Short interest", "right"), ("Change", "right"),
           ("Change %", "right"), ("Avg daily volume", "right"), ("Days to cover", "right"),
           ("Close", "right")]
_READING = (
    "FINRA collects short positions from broker-dealers twice a month, as of a settlement "
    "date. Short interest is the shares sold short and not yet covered. Days to cover is "
    "short interest over the period's average daily volume: how many days of ordinary "
    "trading buying them back would take. The history starts at the earliest report Massive "
    "served, and the store keeps every report it was given.")


def shares_text(value: float | None) -> str:
    """Shares in millions, or thousands below a million; "—" for none."""
    if value is None:
        return "—"
    if abs(value) >= 1e6:
        return f"{value / 1e6:,.2f}M"
    return f"{value / 1e3:,.1f}K"


def _signed(value: float | None) -> str:
    if value is None:
        return "—"
    sign = "+" if value > 0 else "−" if value < 0 else ""
    return sign + shares_text(abs(value))


class ShortInterestPage(ScrollPage):
    def __init__(self, service: CorporateActionsService, tasks: TaskRunner,
                 state_store: ViewStateStore) -> None:
        super().__init__()
        self._service = service
        self._tasks = tasks
        self._state_store = state_store
        saved = state_store.load(_STATE_KEY)
        self._data: CorporateData | None = None
        self._token = 0
        self._shown_once = False

        self._header = PageHeader(
            "Short interest", "SI: shares sold short, twice a month from FINRA, with days to "
                              "cover")
        self.body.addWidget(self._header)
        grid = CardGrid()
        grid.add_column([("summary", self._build_summary(), None),
                         ("chart", self._build_chart(), 14),
                         ("reports", self._build_reports(), 12)], x=0, w=9)
        grid.add_column([("ticker", self._build_ticker(saved), None),
                         ("reading", self._build_reading(), None)],
                        x=9, w=3, min_width=SIDE_PANEL_WIDTH)
        self._grid = saved_grid(grid, state_store, f"{_STATE_KEY}.cards")
        self.body.addWidget(grid, 1)

    # ------------------------------------------------------------- building
    def _build_summary(self) -> Card:
        card = Card("The latest report", "")
        self._latest_card = card
        self._shares = MetricTile("Short interest")
        self._change = MetricTile("Change")
        self._days = MetricTile("Days to cover")
        self._volume = MetricTile("Average daily volume")
        card.body.addLayout(metric_row([self._shares, self._change, self._days, self._volume]))
        return card

    def _build_chart(self) -> Card:
        self._chart_card = Card("Over time", "By settlement date")
        self._stack = QStackedWidget()
        self._chart = StackedTimeSeries()
        self._empty = EmptyState("ph.trend-down", "No ticker yet", "Enter a ticker on the right.")
        self._stack.addWidget(self._chart)
        self._stack.addWidget(self._empty)
        self._stack.setCurrentWidget(self._empty)
        self._stack.setMinimumHeight(260)
        self._chart_card.body.addWidget(self._stack, 1)
        return self._chart_card

    def _build_reports(self) -> Card:
        self._reports_card = Card("Reports", "Latest first")
        self._table = DataTable(COLUMNS, row_height=_ROW)
        self._table.balance_columns()
        self._table.setMinimumHeight(8 * _ROW + 40)
        self._reports_card.body.addWidget(self._table, 1)
        return self._reports_card

    def _build_ticker(self, saved: dict) -> Card:
        card = Card("Ticker", "Its short interest, as stored")
        self._ticker = Field("Ticker", saved.get("ticker", ""), _INNER, placeholder="e.g. MSFT",
                             uppercase=True)
        self._ticker.committed.connect(lambda: self.show(False))
        card.body.addWidget(self._ticker)
        row = QHBoxLayout()
        row.setSpacing(SPACE_M)
        row.addWidget(button("Show", "primary", "ph.magnifying-glass",
                             on_click=lambda: self.show(False)), 1)
        row.addWidget(button("Fetch from Massive", icon_name="ph.cloud-arrow-down",
                             on_click=lambda: self.show(True)), 1)
        card.body.addLayout(row)
        self._key_note = Note("ph.info", "info", width=SIDE_PANEL_WIDTH - 2 * SPACE_L)
        self._key_note.set_text('Fetching needs a Massive key: add [massive] key = "…" to '
                                "settings.toml (free at massive.com) and restart. Stored "
                                "reports show without it.")
        card.body.addWidget(self._key_note)                  # attach before showing
        self._key_note.setVisible(not self._service.has_key)
        self._note = Note("ph.info", "info", width=SIDE_PANEL_WIDTH - 2 * SPACE_L)
        card.body.addWidget(self._note)
        self._note.setVisible(False)
        return card

    def _build_reading(self) -> Card:
        card = Card("Reading the reports")
        note = Note("ph.info", "info", width=SIDE_PANEL_WIDTH - 2 * SPACE_L, reading=True)
        note.set_text(_READING)
        card.body.addWidget(note)
        return card

    # ---------------------------------------------------------- lifecycle
    def on_show(self) -> None:
        if not self._shown_once:
            self._shown_once = True
            if self._ticker.text():
                self.show(False)

    def on_hide(self) -> None:
        self._state_store.save(_STATE_KEY, {"ticker": self._ticker.text()})

    @property
    def data(self) -> CorporateData | None:
        return self._data

    # --------------------------------------------------------------- show
    def show_ticker(self, ticker: str) -> None:
        """Public: show ``ticker`` from the store (the Description page's
        shortcuts, DES)."""
        self._ticker.set_text(ticker)
        self.show(False)

    def show(self, refresh: bool = False) -> None:
        """Public: the ticker's reports from the store, or fetched from
        Massive first when ``refresh``."""
        try:
            ticker = self._ticker.required_text()
        except ValueError as exc:
            self._header.set_status(str(exc), error=True)
            return
        self._token += 1
        token = self._token
        self._header.set_status(f"{'Fetching' if refresh else 'Reading'} {ticker}…")
        self._tasks.submit(lambda: self._service.short_interest(ticker, refresh),
                           on_done=lambda data: self._on_done(token, data),
                           on_error=lambda exc: self._on_failed(token, exc))

    def _on_done(self, token: int, data: CorporateData) -> None:
        if token != self._token:
            return
        self._data = data
        self._header.set_status(
            f"{data.ticker} · {len(data.short_interest)} reports stored · fetched "
            f"{data.fetched_at:%Y-%m-%d %H:%M}")
        notes = [n for n in (data.note, data.closes_note) if n]
        self._note.set_text(". ".join(n[0].upper() + n[1:] for n in notes) + ".")
        self._note.setVisible(bool(notes))
        self._render()

    def _on_failed(self, token: int, exc: Exception) -> None:
        if token != self._token:
            return
        self._data = None
        self._empty.set_text("Couldn't show the short interest", str(exc))
        self._stack.setCurrentWidget(self._empty)
        self._table.set_rows([])
        for tile in (self._shares, self._change, self._days, self._volume):
            tile.set_value("—", hint="")
        self._header.set_status(str(exc), error=True)
        _logger.warning("short interest: %s", exc)

    # ------------------------------------------------------------- render
    def _render(self) -> None:
        data = self._data
        ordered = report_rows(data.short_interest, data.closes)
        if not ordered:
            self._empty.set_text(f"No short interest for {data.ticker}",
                                 "None in the stored reports.")
            self._stack.setCurrentWidget(self._empty)
            self._table.set_rows([])
            return
        last = ordered[-1]
        report = last.report
        self._latest_card.set_subtitle(f"Settled {report.settled}")
        self._shares.set_value(shares_text(report.shares), hint="shares sold short")
        # No color: whether more short interest is good or bad news is a
        # judgment, and status colors mean state (theme.py).
        self._change.set_value(
            "—" if last.change_pct is None else f"{last.change_pct:+.1%}",
            hint=("since the report before" if last.change is None else
                  f"{_signed(last.change)} shares since the report before"))
        self._days.set_value("—" if report.days_to_cover is None else
                             f"{report.days_to_cover:,.2f}", hint="short interest ÷ volume")
        self._volume.set_value(shares_text(report.avg_daily_volume), hint="shares a day")
        rows = []
        for row in reversed(ordered):
            r = row.report
            change = _signed(row.change)
            pct = "—" if row.change_pct is None else f"{row.change_pct:+.1%}"
            rows.append([r.settled.isoformat(), shares_text(r.shares), change, pct,
                         shares_text(r.avg_daily_volume),
                         "—" if r.days_to_cover is None else f"{r.days_to_cover:,.2f}",
                         "—" if row.close is None else f"{row.close:,.2f}"])
        self._table.set_rows(rows)
        self._reports_card.set_subtitle(f"{len(rows)} reports, latest first")
        dates = pd.DatetimeIndex([pd.Timestamp(r.report.settled) for r in ordered])

        def column(values):
            return np.array([np.nan if v is None else v for v in values], dtype=float)

        panels = [
            Panel("Short interest, millions of shares", [Series(
                "Short interest", column([None if r.report.shares is None else
                                          r.report.shares / 1e6 for r in ordered]),
                PALETTE.series, 1.6, fmt="{:,.2f}M")], stretch=2),
            Panel("Days to cover", [Series("Days to cover", column(
                [r.report.days_to_cover for r in ordered]), PALETTE.series_2, 1.4,
                fmt="{:,.2f}")])]
        if any(r.close is not None for r in ordered):
            panels.append(Panel("Close, on or before each settlement date", [Series(
                "Close", column([r.close for r in ordered]), PALETTE.series_3, 1.4)]))
        self._chart.set_panels(dates, panels)
        self._stack.setCurrentWidget(self._chart)
