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
- **Daily short volume (off exchange)** (X, D171): FINRA's daily file
  (``data/short_volume.py``) through ``ExtrasService``, fetched by the same
  "Fetch from Massive". The ratio by day, with the reports' settlement
  dates marked; beside it the off-exchange share, FINRA's volume over the
  day's; and the days, latest first. Its label is a reading note: short
  volume counts trades, not positions.

Threading: each lookup is a TaskRunner job with a token; the short volume
is its own job, so one failing leaves the other shown.
"""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd
from PySide6.QtWidgets import QHBoxLayout, QStackedWidget

from quant_hub.data.short_interest import rows as report_rows
from quant_hub.data.short_volume import ShortVolumeRow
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
    SegmentedControl,
    button,
    metric_row,
)
from quant_hub.gui.pages.base import ScrollPage, saved_grid
from quant_hub.gui.theme import PALETTE, SIDE_PANEL_WIDTH, SPACE_L, SPACE_M
from quant_hub.services.corporate_actions import CorporateActionsService, CorporateData
from quant_hub.services.massive_extras import ExtrasService, ShortVolumeData
from quant_hub.storage.state_store import ViewStateStore
from quant_hub.tasks import TaskRunner

_logger = logging.getLogger(__name__)

_STATE_KEY = "short_interest"
_INNER = SIDE_PANEL_WIDTH - 2 * SPACE_L - 6
_ROW = 28
REPORTS_ORDER = "Latest first"
COLUMNS = [("Settled", "left"), ("Short interest", "right"), ("Change", "right"),
           ("Change %", "right"), ("Avg daily volume", "right"), ("Days to cover", "right"),
           ("Close", "right")]
#: "FINRA total" is the volume reported off exchange, the ratio's denominator.
VOLUME_COLUMNS = [("Date", "left"), ("Short", "right"), ("Exempt", "right"),
                  ("FINRA total", "right"), ("Ratio", "right"), ("Off-exchange share", "right")]
VOLUME_SOURCE = "FINRA's daily file, from Massive"
#: The short-volume chart's windows, in calendar days back from the last day.
VOLUME_WINDOWS = {"3M": 92, "6M": 183, "1Y": 366, "2Y": 731}
#: D144's label for short volume, word for word from the design (section 4).
VOLUME_LABEL = (
    "Short volume counts short-sale trades reported to FINRA off exchange, market makers' "
    "included. It isn't short interest: a short sale can be covered the same day, and a market "
    "maker's often is. The ratio is short volume over the volume reported off exchange, not "
    "over the day's; the off-exchange share says how much of the day that is, so their product "
    "is short sales as a share of the whole day.")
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
                 state_store: ViewStateStore, extras: ExtrasService | None = None) -> None:
        super().__init__()
        self._service = service
        self._extras = extras
        self._short_volume: ShortVolumeData | None = None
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
        main = [("summary", self._build_summary(), None),
                ("chart", self._build_chart(), 14),
                ("reports", self._build_reports(), 12)]
        if extras is not None:
            main.append(("short_volume", self._build_volume(saved), 22))
        grid.add_column(main, x=0, w=9)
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
        self._reports_card = Card("Reports", REPORTS_ORDER)
        self._table = DataTable(COLUMNS, row_height=_ROW)
        self._table.balance_columns()
        self._table.setMinimumHeight(8 * _ROW + 40)
        self._reports_card.body.addWidget(self._table, 1)
        return self._reports_card

    def _build_volume(self, saved: dict) -> Card:
        card = Card("Daily short volume (off exchange)", VOLUME_SOURCE)
        self._volume_card = card
        window = saved.get("volume_window", "1Y")
        self._window_choice = window if window in VOLUME_WINDOWS else "1Y"
        self._volume_window = SegmentedControl(list(VOLUME_WINDOWS), self._window_choice)
        self._volume_window.changed.connect(self._on_window)
        card.add_action(self._volume_window)
        self._ratio_tile = MetricTile("Ratio")
        self._share_tile = MetricTile("Off-exchange share")
        self._of_day_tile = MetricTile("Short, of the day")
        card.body.addLayout(metric_row([self._ratio_tile, self._share_tile, self._of_day_tile]))
        self._volume_stack = QStackedWidget()
        self._volume_chart = StackedTimeSeries()
        self._volume_empty = EmptyState("ph.trend-down", "No ticker yet",
                                        "Enter a ticker on the right.")
        self._volume_stack.addWidget(self._volume_chart)
        self._volume_stack.addWidget(self._volume_empty)
        self._volume_stack.setCurrentWidget(self._volume_empty)
        self._volume_stack.setMinimumHeight(240)
        card.body.addWidget(self._volume_stack, 1)
        self._volume_table = DataTable(VOLUME_COLUMNS, row_height=_ROW)
        self._volume_table.balance_columns()
        self._volume_table.setMinimumHeight(8 * _ROW + 40)
        card.body.addWidget(self._volume_table, 1)
        label = Note("ph.info", "info", reading=True)
        label.set_text(VOLUME_LABEL)
        card.body.addWidget(label)
        self._volume_note = Note("ph.info", "info")
        card.body.addWidget(self._volume_note)
        self._volume_note.setVisible(False)
        return card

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
        state = {"ticker": self._ticker.text()}
        if self._extras is not None:
            state["volume_window"] = self._window_choice
        self._state_store.save(_STATE_KEY, state)

    @property
    def data(self) -> CorporateData | None:
        return self._data

    @property
    def volume(self) -> ShortVolumeData | None:
        """The short volume shown, or None."""
        return self._short_volume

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
        if self._extras is not None:
            extras = self._extras
            self._tasks.submit(lambda: extras.short_volume(ticker, refresh),
                               on_done=lambda data: self._on_volume(token, data),
                               on_error=lambda exc: self._on_volume_failed(token, exc))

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
        if self._short_volume is not None:
            self._render_volume()             # the settlement dates mark its chart

    def _on_volume(self, token: int, data: ShortVolumeData) -> None:
        if token != self._token:
            return
        self._short_volume = data
        notes = [n for n in (data.note, data.volume_note) if n]
        self._volume_note.set_text(". ".join(n[0].upper() + n[1:] for n in notes) + ".")
        self._volume_note.setVisible(bool(notes))
        self._render_volume()

    def _on_volume_failed(self, token: int, exc: Exception) -> None:
        if token != self._token:
            return
        self._short_volume = None
        self._clear_volume("Couldn't show the short volume", str(exc))
        self._volume_note.setVisible(False)
        _logger.info("short volume: %s", exc)

    def _clear_volume(self, title: str, body: str) -> None:
        """The card with nothing of the last ticker's left on it."""
        self._volume_empty.set_text(title, body)
        self._volume_stack.setCurrentWidget(self._volume_empty)
        self._volume_table.set_rows([])
        self._volume_card.set_subtitle(VOLUME_SOURCE)
        for tile in (self._ratio_tile, self._share_tile, self._of_day_tile):
            tile.set_value("—", hint="")

    def _on_failed(self, token: int, exc: Exception) -> None:
        if token != self._token:
            return
        self._data = None
        self._clear_reports("Couldn't show the short interest", str(exc))
        self._header.set_status(str(exc), error=True)
        _logger.warning("short interest: %s", exc)

    def _clear_reports(self, title: str, body: str) -> None:
        """The reports' cards with nothing of the last ticker's left on them."""
        self._empty.set_text(title, body)
        self._stack.setCurrentWidget(self._empty)
        self._table.set_rows([])
        self._latest_card.set_subtitle("")
        self._reports_card.set_subtitle(REPORTS_ORDER)
        for tile in (self._shares, self._change, self._days, self._volume):
            tile.set_value("—", hint="")

    # ------------------------------------------------------------- render
    def _render(self) -> None:
        data = self._data
        ordered = report_rows(data.short_interest, data.closes)
        if not ordered:
            self._clear_reports(f"No short interest for {data.ticker}",
                                "None in the stored reports.")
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

    def _on_window(self, window: str) -> None:
        self._window_choice = window
        self._render_volume()

    def _render_volume(self) -> None:
        data = self._short_volume
        if data is None:
            return
        if not data.rows:
            self._clear_volume(f"No short volume for {data.ticker}",
                               "Massive served no days for it.")
            return
        last_day = data.rows[-1].volume.day
        since = pd.Timestamp(last_day) - pd.Timedelta(
            days=VOLUME_WINDOWS[self._window_choice])
        shown = [r for r in data.rows if pd.Timestamp(r.volume.day) >= since]
        last = data.rows[-1]
        self._volume_card.set_subtitle(
            f"{len(shown)} of {len(data.rows)} days stored · latest {last_day} · fetched "
            f"{data.fetched_at:%Y-%m-%d}")
        self._ratio_tile.set_value(_percent(last.volume.ratio, 1),
                                   hint=f"short ÷ off-exchange volume, {last_day}")
        # The day's volume is often stored for fewer days than the file has:
        # the shares show the latest day that has it, and say which.
        known = next((r for r in reversed(data.rows) if r.off_exchange is not None), None)
        when = "none stored" if known is None else (
            f"{known.volume.day}" if known is last else f"{known.volume.day}, the latest stored")
        self._share_tile.set_value(_share(known.off_exchange if known else None),
                                   hint=f"off-exchange ÷ the day's volume, {when}")
        self._of_day_tile.set_value(_share(known.of_day if known else None),
                                    hint=f"short ÷ the day's volume, {when}")
        self._volume_table.set_rows([_volume_cells(r) for r in reversed(shown)])
        dates = pd.DatetimeIndex([pd.Timestamp(r.volume.day) for r in shown])
        settled = ([pd.Timestamp(r.settled) for r in self._data.short_interest
                    if pd.Timestamp(r.settled) >= since]
                   if self._data is not None and self._data.ticker == data.ticker else [])
        ratio = np.array([np.nan if r.volume.ratio is None else r.volume.ratio for r in shown],
                         dtype=float)
        share = np.array([np.nan if r.off_exchange is None else 100 * r.off_exchange
                          for r in shown], dtype=float)
        panels = [Panel("Short volume ratio, % of off-exchange volume (dotted: short interest's "
                        "settlement dates)", [Series("Ratio", ratio, PALETTE.series, 1.4,
                                                     fmt="{:,.1f}%")],
                        stretch=2, marks=settled)]
        if np.isfinite(share).any():
            panels.append(Panel("Off-exchange share, % of the day's volume", [Series(
                "Off-exchange share", share, PALETTE.series_2, 1.4, fmt="{:,.1f}%",
                bridge=True)]))
        self._volume_chart.set_panels(dates, panels)
        self._volume_stack.setCurrentWidget(self._volume_chart)


def _percent(value: float | None, digits: int) -> str:
    """A value already in percent, such as the served ratio: "41.2%"."""
    return "—" if value is None else f"{value:,.{digits}f}%"


def _share(value: float | None) -> str:
    """A fraction as a percent: 0.412 → "41.2%"."""
    return "—" if value is None else f"{value:.1%}"


def _volume_cells(row: ShortVolumeRow) -> list[str]:
    v = row.volume
    return [v.day.isoformat(), shares_text(v.short), shares_text(v.exempt), shares_text(v.total),
            _percent(v.ratio, 2), _share(row.off_exchange)]
