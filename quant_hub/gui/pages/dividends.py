"""Dividends (DVD): a stock's dividend history, yields and growth (S2, D140).

Godel's DVD, on Massive's dividends (``data/dividends.py``) through
``CorporateActionsService``.

- **The ticker:** "Show" reads the stored dividends with no network; "Fetch
  from Massive" fetches them first, with the ``[massive] key`` setting.
- **The figures:** the 12-month and indicated yields, 1- and 3-year growth
  of the recurring dividend, the payment frequency and the last close.
  Each figure's hint says what it's made of, or why it's missing.
- **The chart:** the 12-month yield and the trailing dividends per share,
  at each month's last close.
- **The history,** latest first: ex, declaration, record and pay dates,
  amount as declared and on today's split scale, currency, type,
  frequency.

Threading: each lookup is a TaskRunner job with a token.
"""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd
from PySide6.QtWidgets import QHBoxLayout, QStackedWidget

from quant_hub.data.dividends import FREQUENCIES, YEAR, Figure, summarize, yield_series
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

_STATE_KEY = "dividends"
_INNER = SIDE_PANEL_WIDTH - 2 * SPACE_L - 6
_ROW = 28
COLUMNS = [("Ex-date", "left"), ("Declared", "left"), ("Record", "left"), ("Paid", "left"),
           ("Amount", "right"), ("Split-adjusted", "right"), ("Currency", "left"),
           ("Type", "left"), ("Frequency", "left")]
_READING = (
    "Amounts are cash per share. Yields and growth use each dividend on today's split "
    "scale, the scale of the closes as quoted. The 12-month yield is every dividend gone "
    "ex in the last 365 days over the last close; the indicated yield is the latest regular "
    "dividend times its payments a year. Growth compares regular dividends only, year "
    "against year. The history starts at the earliest dividend Massive served, or two years "
    "back if that's later, and the store keeps every fetch.")


def _pct(figure: Figure, signed: bool = False) -> str:
    if figure.value is None:
        return "n/m" if figure.note.startswith("n/m") else "—"
    return f"{figure.value:+.1%}" if signed else f"{figure.value:.2%}"


def _day(value) -> str:
    return value.isoformat() if value else "—"


class DividendsPage(ScrollPage):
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
            "Dividends", "DVD: a stock's dividend history, its yields and growth, from Massive")
        self.body.addWidget(self._header)
        grid = CardGrid()
        grid.add_column([("summary", self._build_summary(), None),
                         ("chart", self._build_chart(), 11),
                         ("history", self._build_history(), 12)], x=0, w=9)
        grid.add_column([("ticker", self._build_ticker(saved), None),
                         ("reading", self._build_reading(), None)],
                        x=9, w=3, min_width=SIDE_PANEL_WIDTH)
        self._grid = saved_grid(grid, state_store, f"{_STATE_KEY}.cards")
        self.body.addWidget(grid, 1)

    # ------------------------------------------------------------- building
    def _build_summary(self) -> Card:
        card = Card("Yield and growth", "At the last stored close")
        self._yield = MetricTile("12-month yield")
        self._indicated = MetricTile("Indicated yield")
        self._growth_1y = MetricTile("1-year growth")
        self._growth_3y = MetricTile("3-year growth")
        self._frequency = MetricTile("Frequency")
        self._close = MetricTile("Last close")
        card.body.addLayout(metric_row([self._yield, self._indicated, self._growth_1y,
                                        self._growth_3y, self._frequency, self._close]))
        return card

    def _build_chart(self) -> Card:
        self._chart_card = Card("Over time", "At each month's last close")
        self._stack = QStackedWidget()
        self._chart = StackedTimeSeries()
        self._empty = EmptyState("ph.money", "No ticker yet", "Enter a ticker on the right.")
        self._stack.addWidget(self._chart)
        self._stack.addWidget(self._empty)
        self._stack.setCurrentWidget(self._empty)
        self._stack.setMinimumHeight(220)
        self._chart_card.body.addWidget(self._stack, 1)
        return self._chart_card

    def _build_history(self) -> Card:
        self._history_card = Card("History", "Latest first")
        self._table = DataTable(COLUMNS, row_height=_ROW)
        self._table.balance_columns()
        self._table.setMinimumHeight(8 * _ROW + 40)
        self._history_card.body.addWidget(self._table, 1)
        return self._history_card

    def _build_ticker(self, saved: dict) -> Card:
        card = Card("Ticker", "Its dividends, as stored")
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
                                "dividends show without it.")
        card.body.addWidget(self._key_note)                  # attach before showing
        self._key_note.setVisible(not self._service.has_key)
        self._note = Note("ph.info", "info", width=SIDE_PANEL_WIDTH - 2 * SPACE_L)
        card.body.addWidget(self._note)
        self._note.setVisible(False)
        return card

    def _build_reading(self) -> Card:
        card = Card("Reading the figures")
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
        """Public: the ticker's dividends from the store, or fetched from
        Massive first when ``refresh``."""
        try:
            ticker = self._ticker.required_text()
        except ValueError as exc:
            self._header.set_status(str(exc), error=True)
            return
        self._token += 1
        token = self._token
        self._header.set_status(f"{'Fetching' if refresh else 'Reading'} {ticker}…")
        self._tasks.submit(lambda: self._service.dividends(ticker, refresh),
                           on_done=lambda data: self._on_done(token, data),
                           on_error=lambda exc: self._on_failed(token, exc))

    def _on_done(self, token: int, data: CorporateData) -> None:
        if token != self._token:
            return
        self._data = data
        records = data.dividends
        self._header.set_status(
            f"{data.ticker} · {len(records)} dividends stored, covering from "
            f"{data.covers_from} · fetched {data.fetched_at:%Y-%m-%d %H:%M}")
        notes = [n for n in (data.note, data.closes_note) if n]
        self._note.set_text(". ".join(n[0].upper() + n[1:] for n in notes) + ".")
        self._note.setVisible(bool(notes))
        self._render()

    def _on_failed(self, token: int, exc: Exception) -> None:
        if token != self._token:
            return
        self._data = None
        self._empty.set_text("Couldn't show the dividends", str(exc))
        self._stack.setCurrentWidget(self._empty)
        self._table.set_rows([])
        for tile in (self._yield, self._indicated, self._growth_1y, self._growth_3y,
                     self._frequency, self._close):
            tile.set_value("—", hint="")
        self._header.set_status(str(exc), error=True)
        _logger.warning("dividends: %s", exc)

    # ------------------------------------------------------------- render
    def _render(self) -> None:
        data = self._data
        closes = data.closes
        as_of = (closes.index[-1].date() if closes is not None and not closes.empty
                 else data.fetched_at.date())
        s = summarize(data.dividends, closes, as_of, data.covers_from)
        self._yield.set_value(_pct(s.yield_12m), hint=s.yield_12m.note)
        self._indicated.set_value(_pct(s.indicated_yield), hint=s.indicated_yield.note)
        self._growth_1y.set_value(_pct(s.growth_1y, True), hint=s.growth_1y.note)
        self._growth_3y.set_value(_pct(s.growth_3y, True), hint=s.growth_3y.note)
        trailing_hint = s.trailing.note
        if s.trailing.value is not None:
            currency = s.trailing.currency
            prefix = f"{currency} " if currency and currency != "USD" else ""
            trailing_hint = f"{prefix}{s.trailing.value:,.4f} a share, the last 365 days"
        self._frequency.set_value(s.frequency, hint=trailing_hint)
        self._close.set_value("—" if s.close is None else f"{s.close:,.2f}",
                              hint=f"as of {s.as_of}")
        rows, tips = [], []
        for r in sorted(data.dividends, key=lambda r: r.ex_date, reverse=True):
            adjusted = (f"{r.split_adjusted:,.4f}" if abs(r.split_adjusted - r.cash) > 1e-9
                        else "")
            frequency = "—" if r.frequency is None else FREQUENCIES.get(r.frequency,
                                                                       f"{r.frequency} a year")
            ink = None if r.kind == "recurring" else PALETTE.text_secondary
            kind = (r.kind.capitalize(), ink) if ink else r.kind.capitalize()
            rows.append([r.ex_date.isoformat(), _day(r.declared), _day(r.record), _day(r.paid),
                         f"{r.cash:,.4f}", adjusted, r.currency, kind, frequency])
            tips.append([f"Massive id {r.id}"] * len(COLUMNS))
        self._table.set_rows(rows, tips)
        self._history_card.set_subtitle(f"{len(rows)} dividends, latest first · a split-"
                                        "adjusted amount shows where a split changed it")
        if not data.dividends:
            self._empty.set_text(f"No dividends for {data.ticker}",
                                 f"None in the stored data, which covers from "
                                 f"{data.covers_from}.")
            self._stack.setCurrentWidget(self._empty)
            return
        series = yield_series(data.dividends, closes, data.covers_from)
        if series.empty:
            reason = data.closes_note or "The stored history doesn't cover a whole year yet."
            # With a full year at the latest stored close, currency can rule out that point.
            if (s.close is not None and data.covers_from is not None
                    and as_of - data.covers_from >= YEAR and s.yield_12m.value is None):
                reason = s.yield_12m.note
            self._empty.set_text("No yield to chart", reason)
            self._stack.setCurrentWidget(self._empty)
            return
        dates = pd.DatetimeIndex(series.index)
        trailing = np.array([series[d] * closes[closes.index <= d].iloc[-1] for d in dates])
        self._chart.set_panels(dates, [
            Panel("12-month yield", [Series("Yield", series.to_numpy(float), PALETTE.series,
                                            1.6, fmt="{:.2%}")], axis="percent", stretch=2),
            Panel("Dividends per share, the last 12 months",
                  [Series("Dividends", trailing, PALETTE.series_2, 1.6, fmt="{:,.4f}")])])
        self._stack.setCurrentWidget(self._chart)
