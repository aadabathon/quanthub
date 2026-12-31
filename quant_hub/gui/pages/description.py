"""Description (DES): a company at a glance (D141).

Godel's DES, on what tranche A stored (``data/description.py``), gathered
by ``DescriptionService``.

- **The ticker:** "Show" reads the store with no network; "Fetch all"
  fetches from the SEC (the ``[sec] identity`` setting) and Massive (the
  ``[massive] key``) first.
- **The main column:**
  - **Price:** the last close, the 52-week range, the 1-year change, and
    a year's chart;
  - **What you've said:** your alerts on it and the decisions about it
    (D192). A row opens the page that keeps it; nothing is changed here;
  - **Valuation:** EM's "Last 4Q" column;
  - **Dividends:** DVD's yields, the payout ratio, the dates;
  - **Risk:** β on SPY (two years, weekly) and the latest short interest.
- **The side column:** the ticker, the SEC's profile, the cover page's
  size beside Massive's free float, shortcuts to the pages beside this one,
  the peers, and what no free source gives.
- **The free float and peers** (X, D171): Massive's free float sits in the
  size card beside the filed public float, each with its definition in
  its tooltip, neither derived from the other (``data/free_float.py``).
  The peers are Massive's related tickers: each opens Ratio with this
  company over it, and "Overlay all" opens Overlay with the company and
  its peers, up to eight.

Every section shows what's stored. A part that's missing says why in its
card's subtitle and its cells' tooltips, and the rest still shows.
Hover a figure for its source.

Threading: each lookup is a TaskRunner job with a token.
"""

from __future__ import annotations

import logging
import textwrap
from collections.abc import Callable

import pandas as pd
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QPushButton, QStackedWidget

from quant_hub.data.description import (
    dividend_dates,
    payout_ratio,
    price_summary,
    public_float,
    short_share,
)
from quant_hub.data.dividends import Figure, summarize
from quant_hub.data.earnings_matrix import MultipleColumn, is_nm, multiples
from quant_hub.data.free_float import FREE_FLOAT_MEANS, PUBLIC_FLOAT_MEANS
from quant_hub.data.overlay import MAX_SERIES
from quant_hub.data.statements import Cell, Status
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
from quant_hub.gui.pages.base import ScrollPage, Shell, saved_grid
from quant_hub.gui.pages.earnings_matrix import ratio_text
from quant_hub.gui.pages.financials import provenance
from quant_hub.gui.theme import PALETTE, SIDE_PANEL_WIDTH, SPACE_L, SPACE_M, SPACE_S
from quant_hub.services.description import Description, DescriptionService
from quant_hub.services.said import Said
from quant_hub.storage.state_store import ViewStateStore
from quant_hub.tasks import TaskRunner

_logger = logging.getLogger(__name__)

_STATE_KEY = "description"
_INNER = SIDE_PANEL_WIDTH - 2 * SPACE_L - 6
_ROW = 28
_NOTE_WIDTH = SIDE_PANEL_WIDTH - 2 * SPACE_L
_FIGURES_WIDTH = 300     # px: a figures card's label and value, unclipped
COLUMNS = [("Figure", "left"), ("Value", "right")]
PROFILE_COLUMNS = [("Field", "left"), ("Value", "left")]
VALUATION = (("market_cap", "Market cap"), ("enterprise_value", "Enterprise value"),
             ("pe", "P/E, trailing"), ("ps", "P/S"), ("pb", "P/B"),
             ("ev_ebitda", "EV/EBITDA"), ("ev_sales", "EV/Sales"))
#: The pages the Open card raises, with their Ctrl+K names.
SHORTCUTS = (("Financials", "FA", "ph.files"), ("Earnings matrix", "EM", "ph.grid-four"),
             ("Dividends", "DVD", "ph.money"), ("Short interest", "SI", "ph.trend-down"),
             ("Filings", "CF", "ph.folder-open"), ("Insiders", "INS", "ph.users-three"),
             ("Holders", "HDS", "ph.bank"), ("Chart", "G", "mdi6.chart-waterfall"),
             ("Prices", "HP", "ph.table"), ("Regression", "HRA", "mdi6.chart-scatter-plot"))
NOT_SHOWN = (
    "Not shown, for want of a free source: the employee count (filers rarely tag it), "
    "insider and institutional ownership as shares of the company (the Insiders card shows "
    "their trades), and forward P/E (no estimates). The business "
    "overview is the 10-K's Item 1: “Latest 10-K” opens it. The 5-year average yield isn't "
    "computed yet, though Massive serves the dividends it needs.")
_MISSING = "—"
SAID_COLUMNS = [("Day", "left"), ("What", "left"), ("Your words", "left"), ("Now", "left")]
SAID_ROWS = 6                 # shown at once; more scroll
SAID = "Your alerts and the decisions about it, newest first: a row opens its page"
NOTHING_SAID = "Nothing yet. Set an alert, or record a decision."
PEERS_PER_ROW = 3
PEERS_SOURCE = "From Massive: related through news coverage and returns"


def money_text(value: float | None, currency: str = "USD") -> str:
    """A dollar amount in T, B or M: "$3.42T"; another currency by code."""
    if value is None:
        return _MISSING
    sign = "−" if value < 0 else ""
    size = abs(value)
    for unit, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M")):
        if size >= unit:
            text = f"{size / unit:,.2f}{suffix}"
            break
    else:
        text = f"{size:,.0f}"
    return f"{sign}${text}" if currency == "USD" else f"{sign}{text} {currency}"


def count_text(value: float | None) -> str:
    """A share count in B, M or K: "7.43B"."""
    if value is None:
        return _MISSING
    for unit, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(value) >= unit:
            return f"{value / unit:,.2f}{suffix}"
    return f"{value:,.0f}"


def _pct(figure: Figure, signed: bool = False) -> str:
    if figure.value is None:
        return "n/m" if figure.note.startswith("n/m") else _MISSING
    return f"{figure.value:+.1%}" if signed else f"{figure.value:.2%}"


def _tip(text: str) -> str:
    """Sentence case for a note; "β" stays as it is (its capital reads as B)."""
    return text[:1].upper() + text[1:] if text[:1].isascii() else text


def _cell_value(cell: Cell, text: str):
    """A Cell's text, muted when missing (EM's and FA's rule)."""
    if cell.value is None:
        return ("n/m" if is_nm(cell) else _MISSING, PALETTE.muted)
    return text


def _hover(said: Said) -> str:
    """All of what was said, wrapped: the card cuts long words short."""
    return "\n".join(line for text in (said.what, said.words, said.now, *said.more.split("\n"))
                     for line in textwrap.wrap(text, 100))


class DescriptionPage(ScrollPage):
    def __init__(self, shell: Shell, service: DescriptionService, tasks: TaskRunner,
                 state_store: ViewStateStore) -> None:
        super().__init__()
        self._shell = shell
        self._service = service
        self._tasks = tasks
        self._state_store = state_store
        saved = state_store.load(_STATE_KEY)
        self._data: Description | None = None
        self._token = 0
        self._shown_once = False
        self._open_url: Callable[[str], object] = lambda url: QDesktopServices.openUrl(QUrl(url))
        self._ten_k: str | None = None

        self._header = PageHeader(
            "Description", "DES: a company at a glance, from the SEC, Massive and the stored "
                           "closes")
        self.body.addWidget(self._header)
        grid = CardGrid()
        grid.add("price", self._build_price(), x=0, y=0, w=9, h=13)
        # The same row as the three below it, and added first, so it's above them.
        grid.add("said", self._build_said(), x=0, y=13, w=9)
        grid.add("valuation", self._build_valuation(), x=0, y=13, w=3)
        grid.add("dividends", self._build_dividends(), x=3, y=13, w=3)
        grid.add("risk", self._build_risk(), x=6, y=13, w=3)
        grid.add("insiders", self._build_insiders(), x=6, y=30, w=3)
        # Below the three (a card falls as far up as it can, so a deep row
        # puts these under the tallest).
        grid.add("company", self._build_company(), x=0, y=40, w=6)
        grid.add("size", self._build_size(), x=6, y=40, w=3)
        grid.add_column([("ticker", self._build_ticker(saved), None),
                         ("open", self._build_open(), None),
                         ("peers", self._build_peers(), None),
                         ("not_shown", self._build_not_shown(), None)],
                        x=9, w=3, min_width=SIDE_PANEL_WIDTH)
        self._grid = saved_grid(grid, state_store, f"{_STATE_KEY}.cards")
        self.body.addWidget(grid, 1)

    # ------------------------------------------------------------- building
    def _figures(self, title: str, rows: int) -> tuple[Card, DataTable]:
        card = Card(title, "")
        card.setMinimumWidth(_FIGURES_WIDTH)
        table = DataTable(COLUMNS, row_height=_ROW)
        table.balance_columns()
        table.setMinimumHeight(rows * _ROW + 40)
        card.body.addWidget(table, 1)
        return card, table

    def _build_price(self) -> Card:
        self._price_card = Card("Price", "The stored closes as quoted")
        self._last = MetricTile("Last close")
        self._high = MetricTile("52-week high")
        self._low = MetricTile("52-week low")
        self._change = MetricTile("1-year change")
        self._price_card.body.addLayout(metric_row([self._last, self._high, self._low,
                                                    self._change]))
        self._stack = QStackedWidget()
        self._chart = StackedTimeSeries()
        self._empty = EmptyState("ph.identification-card", "No company yet",
                                 "Enter a ticker or CIK on the right.")
        self._stack.addWidget(self._chart)
        self._stack.addWidget(self._empty)
        self._stack.setCurrentWidget(self._empty)
        self._stack.setMinimumHeight(200)
        self._price_card.body.addWidget(self._stack, 1)
        return self._price_card

    def _build_valuation(self) -> Card:
        self._valuation_card, self._valuation = self._figures("Valuation", len(VALUATION))
        return self._valuation_card

    def _build_dividends(self) -> Card:
        self._dividends_card, self._dividends = self._figures("Dividends", 6)
        return self._dividends_card

    def _build_risk(self) -> Card:
        self._risk_card, self._risk = self._figures("Risk", 7)
        return self._risk_card

    def _build_insiders(self) -> Card:
        self._insiders_card, self._insiders = self._figures("Insiders", 7)
        return self._insiders_card

    def _build_said(self) -> Card:
        self._said_card = Card("What you've said", SAID)
        self._said = DataTable(SAID_COLUMNS, row_height=_ROW)
        self._said.balance_columns()
        self._said.fix_column(3, 200)
        self._said.fill_column(2, 120)
        self._said.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self._said.row_activated.connect(self.open_said)
        self._said_card.body.addWidget(self._said)
        self._said.setVisible(False)
        return self._said_card

    def _build_ticker(self, saved: dict) -> Card:
        card = Card("Company", "A ticker or CIK, as stored")
        self._identifier = Field("Ticker or CIK", saved.get("identifier", ""), _INNER,
                                 placeholder="e.g. MSFT", uppercase=True)
        self._identifier.committed.connect(lambda: self.show(False))
        card.body.addWidget(self._identifier)
        row = QHBoxLayout()
        row.setSpacing(SPACE_M)
        row.addWidget(button("Show", "primary", "ph.magnifying-glass",
                             on_click=lambda: self.show(False)), 1)
        row.addWidget(button("Fetch all", icon_name="ph.cloud-arrow-down",
                             on_click=lambda: self.show(True)), 1)
        card.body.addLayout(row)
        missing = []
        if not self._service.has_identity:
            missing.append('the SEC part needs [sec] identity = "Your Name you@example.com"')
        if not self._service.has_key:
            missing.append('the Massive part needs [massive] key = "…" (free at massive.com)')
        self._setup_note = Note("ph.info", "info", width=_NOTE_WIDTH)
        self._setup_note.set_text("Fetching: " + "; ".join(missing) + ", in settings.toml, "
                                  "then a restart. What's stored shows without them."
                                  if missing else "")
        card.body.addWidget(self._setup_note)                 # attach before showing
        self._setup_note.setVisible(bool(missing))
        self._note = Note("ph.info", "info", width=_NOTE_WIDTH)
        card.body.addWidget(self._note)
        self._note.setVisible(False)
        return card

    def _build_company(self) -> Card:
        self._company_card = Card("Profile", "The SEC's, as stored")
        self._profile = DataTable(PROFILE_COLUMNS, stretch=1, row_height=_ROW)
        self._profile.setMinimumHeight(10 * _ROW + 40)
        self._company_card.body.addWidget(self._profile, 1)
        return self._company_card

    def _build_size(self) -> Card:
        self._size_card, self._size = self._figures("Size", 7)
        self._size_card.set_subtitle("The cover page, as filed, and Massive's free float")
        return self._size_card

    def _build_open(self) -> Card:
        card = Card("Open", "This company on another page")
        layout = QGridLayout()
        layout.setHorizontalSpacing(SPACE_M)
        layout.setVerticalSpacing(SPACE_S)
        self._shortcuts: dict[str, QPushButton] = {}
        for i, (page, alias, glyph) in enumerate(SHORTCUTS):
            shortcut = button(f"{page} ({alias})", icon_name=glyph,
                              on_click=lambda p=page: self.open_page(p))
            shortcut.setEnabled(False)
            self._shortcuts[page] = shortcut
            layout.addWidget(shortcut, i // 2, i % 2)
        self._ten_k_button = button("Latest 10-K", icon_name="ph.arrow-square-out",
                                    on_click=self.open_ten_k)
        self._ten_k_button.setEnabled(False)
        layout.addWidget(self._ten_k_button, len(SHORTCUTS) // 2, len(SHORTCUTS) % 2)
        card.body.addLayout(layout)
        return card

    def _build_peers(self) -> Card:
        self._peers_card = Card("Peers", PEERS_SOURCE)
        self._overlay_all = button("Overlay all", "ghost", "mdi6.chart-multiline",
                                   on_click=self.overlay_all)
        self._overlay_all.setEnabled(False)
        self._overlay_all.setToolTip(f"Overlay this company and its peers, up to {MAX_SERIES}")
        self._peers_card.add_action(self._overlay_all)
        self._peers_grid = QGridLayout()
        self._peers_grid.setHorizontalSpacing(SPACE_M)
        self._peers_grid.setVerticalSpacing(SPACE_S)
        self._peers_card.body.addLayout(self._peers_grid)
        self._peer_buttons: list[QPushButton] = []
        self._peers_note = Note("ph.info", "info", width=_NOTE_WIDTH)
        self._peers_card.body.addWidget(self._peers_note)
        self._peers_note.setVisible(False)
        return self._peers_card

    def _build_not_shown(self) -> Card:
        card = Card("Not shown")
        note = Note("ph.info", "info", width=_NOTE_WIDTH, reading=True)
        note.set_text(NOT_SHOWN)
        card.body.addWidget(note)
        return card

    # ---------------------------------------------------------- lifecycle
    def on_show(self) -> None:
        if not self._shown_once:
            self._shown_once = True
            if self._identifier.text():
                self.show(False)

    def on_hide(self) -> None:
        self._state_store.save(_STATE_KEY, {"identifier": self._identifier.text()})

    @property
    def data(self) -> Description | None:
        return self._data

    # --------------------------------------------------------------- show
    def show(self, refresh: bool = False) -> None:
        """Public: the company from the store, or fetched from the SEC and
        Massive first when ``refresh``."""
        try:
            identifier = self._identifier.required_text()
        except ValueError as exc:
            self._header.set_status(str(exc), error=True)
            return
        self._token += 1
        token = self._token
        self._header.set_status(
            f"Fetching {identifier} from the SEC and Massive (Massive's free plan spaces its "
            "calls 12.5 s apart, so about half a minute)…" if refresh else
            f"Reading {identifier}…")
        self._tasks.submit(lambda: self._service.load(identifier, refresh),
                           on_done=lambda data: self._on_done(token, data),
                           on_error=lambda exc: self._on_failed(token, exc))

    def show_ticker(self, ticker: str) -> None:
        """Public: show ``ticker`` from the store."""
        self._identifier.set_text(ticker)
        self.show(False)

    def _on_done(self, token: int, data: Description) -> None:
        if token != self._token:
            return
        self._data = data
        profile = data.filings.value.profile if data.filings.value is not None else None
        parts = [f"{data.company} ({data.ticker})" if data.ticker else data.company]
        if profile is not None:
            parts += [p for p in (", ".join(profile.exchanges), profile.sic_description) if p]
        self._header.set_status(" · ".join(parts))
        notes = [f"{name}: {part.note}" for name, part in (
            ("SEC facts", data.statements), ("SEC filings", data.filings),
            ("Dividends", data.dividends), ("Short interest", data.short_interest))
            if part.value is not None and part.note]
        self._note.set_text(". ".join(_tip(n) for n in notes) + ("." if notes else ""))
        self._note.setVisible(bool(notes))
        self._render()

    def _on_failed(self, token: int, exc: Exception) -> None:
        if token != self._token:
            return
        self._data = None
        self._header.set_status(str(exc), error=True)
        _logger.warning("description: %s", exc)

    # ------------------------------------------------------------- render
    def _render(self) -> None:
        data = self._data
        self._render_price(data)
        self._render_valuation(data)
        self._render_dividends(data)
        self._render_risk(data)
        self._render_insiders(data)
        self._render_said(data)
        self._render_profile(data)
        self._render_size(data)
        self._render_peers(data)
        for page, shortcut in self._shortcuts.items():
            shortcut.setEnabled(data.ticker is not None or page in ("Financials",
                                                                    "Earnings matrix",
                                                                    "Filings", "Insiders"))
        self._shortcuts["Chart"].setEnabled(data.closes is not None)     # its bars are stored
        filings = data.filings.value
        ten_k = next((f for f in filings.filings if f.form == "10-K"), None) \
            if filings is not None else None
        self._ten_k = None if ten_k is None else ten_k.document_url(filings.cik)
        self._ten_k_button.setEnabled(self._ten_k is not None)
        self._ten_k_button.setToolTip("" if ten_k is None else
                                      f"{ten_k.title} · filed {ten_k.filed}, on EDGAR")

    def _render_price(self, data: Description) -> None:
        summary = price_summary(data.closes)
        if summary is None:
            for tile in (self._last, self._high, self._low, self._change):
                tile.set_value(_MISSING, hint="")
            self._price_card.set_subtitle(data.closes_note)
            self._empty.set_text("No stored closes", _tip(data.closes_note) + ".")
            self._stack.setCurrentWidget(self._empty)
            return
        self._price_card.set_subtitle(data.closes_note)
        self._last.set_value(f"{summary.close:,.2f}", hint=f"on {summary.last}")
        self._high.set_value(f"{summary.high:,.2f}", hint="of the closes")
        self._low.set_value(f"{summary.low:,.2f}", hint="of the closes")
        self._change.set_value(_pct(summary.change, True), hint=summary.change.note)
        year = summary.year
        self._chart.set_panels(pd.DatetimeIndex(year.index), [Panel(
            "Close, as quoted", [Series("Close", year.to_numpy(float), PALETTE.series, 1.6,
                                        fmt="{:,.2f}")])])
        self._stack.setCurrentWidget(self._chart)

    def _valuation_column(self, data: Description) -> MultipleColumn | None:
        statements = data.statements.value
        if statements is None:
            return None
        columns = multiples(statements.quarterly, statements.yearly, data.closes,
                            statements.cover_shares, years=0)
        return columns[0] if columns else None

    def _render_valuation(self, data: Description) -> None:
        column = self._valuation_column(data)
        statements = data.statements.value
        if column is None:
            why = data.statements.note if statements is None else (
                statements.quarterly.note or "no quarters in the stored statements")
            self._valuation_card.set_subtitle(why)
            self._valuation.set_rows([[label, (_MISSING, PALETTE.muted)]
                                      for _key, label in VALUATION],
                                     [[_tip(why)] * 2 for _ in VALUATION])
            return
        quarters = statements.quarterly.periods
        span = (f"{quarters[-4].label} to {quarters[-1].label}" if len(quarters) >= 4
                else "the stored quarters")
        self._valuation_card.set_subtitle(f"Trailing twelve months, {span}, at the last close")
        currency = statements.quarterly.currency
        cells = {"market_cap": column.market_cap, "enterprise_value": column.enterprise_value,
                 **column.ratios}
        rows, tips = [], []
        for key, label in VALUATION:
            cell = cells[key]
            text = (money_text(cell.value, currency) if key in ("market_cap",
                                                                 "enterprise_value")
                    else ratio_text(key, cell))
            rows.append([label, _cell_value(cell, text)])
            tips.append([provenance(cell)] * 2)
        self._valuation.set_rows(rows, tips)

    def _render_dividends(self, data: Description) -> None:
        statements = data.statements.value
        payout = (payout_ratio(statements.quarterly) if statements is not None else
                  Cell(Status.MISSING, None, (), f"no statements: {data.statements.note}"))
        payout_row = ["Payout ratio", _cell_value(payout, "" if payout.value is None
                                                  else f"{payout.value:.1%}")]
        corporate = data.dividends.value
        if corporate is None:
            why = data.dividends.note
            self._dividends_card.set_subtitle(why)
            rows = [[label, (_MISSING, PALETTE.muted)] for label in (
                "12-month yield", "Indicated yield")] + [payout_row] + [
                [label, (_MISSING, PALETTE.muted)] for label in (
                    "Frequency", "Last ex-date", "Pay date")]
            tips = [[_tip(why)] * 2, [_tip(why)] * 2, [provenance(payout)] * 2,
                    [_tip(why)] * 2, [_tip(why)] * 2, [_tip(why)] * 2]
            self._dividends.set_rows(rows, tips)
            return
        closes = data.closes
        as_of = (closes.index[-1].date() if closes is not None and not closes.empty
                 else corporate.fetched_at.date())
        s = summarize(corporate.dividends, closes, as_of, corporate.covers_from)
        self._dividends_card.set_subtitle(
            f"Massive, fetched {corporate.fetched_at:%Y-%m-%d} · as of {as_of}")
        dates = dividend_dates(corporate.dividends, as_of)
        if dates is None:
            ex_row = ["Last ex-date", (_MISSING, PALETTE.muted)]
            pay_row = ["Pay date", (_MISSING, PALETTE.muted)]
            date_tip = f"No dividends stored since {corporate.covers_from}"
        else:
            r = dates.record
            ex_row = ["Next ex-date" if dates.upcoming else "Last ex-date", r.ex_date.isoformat()]
            pay_row = ["Pay date", r.paid.isoformat() if r.paid else _MISSING]
            date_tip = (f"{r.cash:,.4f} {r.currency} a share, {r.kind}"
                        + (f", declared {r.declared}" if r.declared else ""))
        rows = [["12-month yield", _pct(s.yield_12m)], ["Indicated yield", _pct(s.indicated_yield)],
                payout_row, ["Frequency", s.frequency], ex_row, pay_row]
        tips = [[_tip(s.yield_12m.note)] * 2, [_tip(s.indicated_yield.note)] * 2,
                [provenance(payout)] * 2, [_tip(s.indicated.note)] * 2, [date_tip] * 2,
                [date_tip] * 2]
        self._dividends.set_rows(rows, tips)

    def _render_risk(self, data: Description) -> None:
        rows, tips, subtitle = [], [], []
        beta = data.beta.value
        if beta is None:
            why = _tip(data.beta.note)
            for label in ("β on SPY", "Adjusted β", "R²"):
                rows.append([label, (_MISSING, PALETTE.muted)])
                tips.append([why] * 2)
            subtitle.append("no β")
        else:
            sample = (f"{beta.weeks} weeks, {beta.first} to {beta.last}: {beta.target} on "
                      f"{beta.benchmark}, adjusted closes, weekly simple returns")
            rows += [["β on SPY", f"{beta.beta:.2f} ± {beta.error:.2f}"],
                     ["Adjusted β", f"{beta.adjusted:.2f}"], ["R²", f"{beta.r2:.2f}"]]
            tips += [[f"Raw β with its Newey–West error · {sample}"] * 2,
                     [f"Blume: 0.67β + 0.33, ± {beta.adjusted_error:.2f}"] * 2,
                     [f"The share of weekly variance SPY explains · {sample}"] * 2]
            subtitle.append(f"β: 2 years weekly to {beta.last}")
        corporate = data.short_interest.value
        latest = (max(corporate.short_interest, key=lambda r: r.settled)
                  if corporate is not None and corporate.short_interest else None)
        if latest is None:
            why = _tip(data.short_interest.note if corporate is None else
                       "no short-interest reports stored")
            for label in ("Short interest", "Short % of shares out", "Days to cover",
                          "Settled"):
                rows.append([label, (_MISSING, PALETTE.muted)])
                tips.append([why] * 2)
        else:
            cover = (data.statements.value.cover_shares if data.statements.value is not None
                     else ())
            share = short_share(latest, cover)
            source = f"FINRA's report, from Massive, fetched {corporate.fetched_at:%Y-%m-%d}"
            rows += [["Short interest", count_text(latest.shares)],
                     ["Short % of shares out", _pct(share)],
                     ["Days to cover", _MISSING if latest.days_to_cover is None
                      else f"{latest.days_to_cover:,.2f}"],
                     ["Settled", latest.settled.isoformat()]]
            tips += [[f"Shares sold short, settled {latest.settled} · {source}"] * 2,
                     [_tip(share.note)] * 2,
                     ["Short interest over the period's average daily volume (Godel's short "
                      "ratio)"] * 2, [source] * 2]
            subtitle.append(f"short interest settled {latest.settled}")
        self._risk_card.set_subtitle(_tip(" · ".join(subtitle)))
        self._risk.set_rows(rows, tips)

    def _render_insiders(self, data: Description) -> None:
        """Six months of open-market trades, from the store (S4a, D146)."""
        labels = ("Buyers", "Bought", "Sellers", "Sold", "Net", "Planned share of sales",
                  "Latest insider filing")
        insiders = data.insiders.value
        if insiders is None or not insiders.stored:
            why = _tip(data.insiders.note if insiders is None else
                       "no insider filings stored: press Fetch insiders on INS")
            self._insiders.set_rows([[label, (_MISSING, PALETTE.muted)] for label in labels],
                                    [[why] * 2 for _ in labels])
            self._insiders_card.set_subtitle("Open market, 6 months · none stored")
            return
        t = insiders.totals(6)
        latest = max(f.filed for f in insiders.stored)
        window = f"{t.start:%b %d, %Y} to {t.end:%b %d, %Y}, open-market purchases and sales"
        planned = "—" if t.planned_share is None else f"{t.planned_share:.0%}"
        if t.unknown_share:
            planned += f" ({t.unknown_share:.0%} unknown)"
        rows = [["Buyers", f"{t.buyers:,}"], ["Bought", money_text(t.bought)],
                ["Sellers", f"{t.sellers:,}"], ["Sold", money_text(t.sold)],
                ["Net", money_text(t.net)], ["Planned share of sales", planned],
                ["Latest insider filing", latest]]
        tips = [[f"Distinct insiders (or joint filers) who bought · {window}"] * 2,
                [f"Shares × price · {window}"] * 2,
                [f"Distinct insiders (or joint filers) who sold · {window}"] * 2,
                [f"Shares × price · {window}"] * 2, ["Bought less sold"] * 2,
                ["Sales under a Rule 10b5-1 plan, by the box or the filing's words"] * 2,
                [f"{len(insiders.stored):,} insider filing{'' if len(insiders.stored) == 1 else 's'}"
                 " stored · INS has them all"] * 2]
        self._insiders_card.set_subtitle(f"Open market, 6 months to {t.end:%b %d, %Y}")
        self._insiders.set_rows(rows, tips)

    def _render_said(self, data: Description) -> None:
        """Your alerts and the decisions about it, newest first (D192)."""
        said = data.said.value or ()
        self._said.set_rows(
            [[s.at.date().isoformat(), s.what, s.words or "—", s.now] for s in said],
            [[_hover(s)] * 4 for s in said])
        self._said.setMinimumHeight(min(len(said), SAID_ROWS) * _ROW + 40)
        self._said.setVisible(bool(said))
        self._said_card.set_subtitle(SAID if said else NOTHING_SAID if data.said.value is not None
                                     else _tip(data.said.note))

    def _render_profile(self, data: Description) -> None:
        filings = data.filings.value
        if filings is None:
            self._company_card.set_subtitle(_tip(data.filings.note))
            self._profile.set_rows([])
            return
        p = filings.profile
        self._company_card.set_subtitle(
            f"{p.name} · the SEC's, fetched {filings.fetched_at:%Y-%m-%d}")
        former = "; ".join(f"{name} (to {to[:10]})" for name, _start, to in p.former_names)
        fields = [("CIK", str(filings.cik)),
                  ("Industry", f"{p.sic} {p.sic_description}".strip()),
                  ("Tickers", ", ".join(p.tickers)), ("Exchanges", ", ".join(p.exchanges)),
                  ("Fiscal year end", p.fiscal_year_end_text),
                  ("Incorporated", p.state_of_incorporation), ("Address", p.business_address),
                  ("Phone", p.phone), ("Website", p.website), ("Former names", former)]
        shown = [(name, value) for name, value in fields if value]
        self._profile.set_rows([[name, value] for name, value in shown],
                               [[value] * 2 for _name, value in shown])

    def _render_size(self, data: Description) -> None:
        free_rows, free_tips = self._free_float_rows(data)
        statements = data.statements.value
        if statements is None:
            why = _tip(data.statements.note)
            self._size.set_rows([[label, (_MISSING, PALETTE.muted)] for label in (
                "Shares outstanding", "Shares as of", "Public float", "Float as of",
                "Float shares")] + free_rows, [[why] * 2] * 5 + free_tips)
            return
        counts = sorted((f for f in statements.cover_shares if f.unit == "shares"),
                        key=lambda f: (f.end, f.filed))
        rows, tips = [], []
        if counts:
            latest = counts[-1]
            rows.append(["Shares outstanding", count_text(latest.value)])
            tips.append([f"{latest.value:,.0f} on {latest.end}, the cover page of the "
                         f"{latest.form} filed {latest.filed}"] * 2)
            rows.append(["Shares as of", latest.end])
            tips.append(["A company that counts each class of its shares has no newer count in "
                         "the SEC's data, so this one can be years old"] * 2)
        else:
            rows += [[label, (_MISSING, PALETTE.muted)] for label in (
                "Shares outstanding", "Shares as of")]
            tips += [["No cover-page share count in the stored facts"] * 2] * 2
        found = public_float(statements.cover_float, data.closes)
        if found is None:
            why = ("No public float in the stored facts: Fetch all adds it, if the filer "
                   "tags it")
            rows += [[label, (_MISSING, PALETTE.muted)] for label in (
                "Public float", "Float as of", "Float shares")]
            tips += [[why] * 2] * 3
        else:
            source = f"the cover page of the {found.form} filed {found.filed}"
            rows += [["Public float", money_text(found.value)],
                     ["Float as of", found.as_of.isoformat()],
                     ["Float shares", _MISSING if found.shares.value is None
                      else f"≈ {count_text(found.shares.value)}"]]
            tips += [[f"${found.value:,.0f}, held by non-affiliates, as filed · {source}. "
                      f"{PUBLIC_FLOAT_MEANS}"] * 2,
                     ["The last business day of the second fiscal quarter · " + source] * 2,
                     [_tip(found.shares.note)] * 2]
        self._size.set_rows(rows + free_rows, tips + free_tips)

    def _free_float_rows(self, data: Description) -> tuple[list, list]:
        """Massive's free float and its date (X), with its definition in the
        tooltip; the filed float's rows are separate, and neither is derived
        from the other."""
        part = data.free_float
        if part.value is None:
            why = _tip(part.note) if part.note else "No free float stored"
            return ([[label, (_MISSING, PALETTE.muted)]
                     for label in ("Free float (Massive)", "Free float as of")], [[why] * 2] * 2)
        found = part.value.latest
        value = count_text(found.shares) + ("" if found.percent is None
                                            else f" · {found.percent:.2f}%")
        tip = (f"{found.shares:,.0f} shares" + ("" if found.percent is None else
                                                f", {found.percent:.2f}% of shares outstanding")
               + f", effective {found.effective}, fetched {part.value.fetched_at:%Y-%m-%d}. "
               + FREE_FLOAT_MEANS + (f". {_tip(part.note)}" if part.note else ""))
        return ([["Free float (Massive)", value], ["Free float as of", found.effective.isoformat()]],
                [[tip] * 2, [f"Massive's effective date · {len(part.value.history)} stored"] * 2])

    def _render_peers(self, data: Description) -> None:
        for old in self._peer_buttons:
            self._peers_grid.removeWidget(old)
            old.deleteLater()
        self._peer_buttons = []
        part = data.peers
        peers = part.value.tickers if part.value is not None else ()
        company = data.ticker or data.identifier
        for i, peer in enumerate(peers):
            peer_button = button(peer, "ghost", "mdi6.scale-balance",
                                 on_click=lambda p=peer: self.open_peer(p))
            peer_button.setToolTip(f"Ratio: {company} over {peer}")
            self._peer_buttons.append(peer_button)
            self._peers_grid.addWidget(peer_button, i // PEERS_PER_ROW, i % PEERS_PER_ROW)
        self._overlay_all.setEnabled(bool(peers))
        if part.value is not None:
            self._peers_card.set_subtitle(
                f"{PEERS_SOURCE} · fetched {part.value.fetched_at:%Y-%m-%d}")
        else:
            self._peers_card.set_subtitle(PEERS_SOURCE)
        note = part.note if part.value is None else part.value.note
        self._peers_note.set_text(_tip(note) if note else "")
        self._peers_note.setVisible(bool(note))

    @property
    def peers(self) -> list[str]:
        """The peers shown, in order."""
        return [b.text() for b in self._peer_buttons]

    def open_peer(self, peer: str) -> None:
        """Public: Ratio with this company over ``peer`` (X)."""
        data = self._data
        if data is None:
            return
        self._shell.navigate("Ratio").select_pair(data.ticker or data.identifier, peer)

    def overlay_all(self) -> None:
        """Public: Overlay with this company and its peers, up to eight (X)."""
        data = self._data
        if data is None or data.peers.value is None:
            return
        company = data.ticker or data.identifier
        self._shell.navigate("Overlay").select_tickers(
            [company, *data.peers.value.tickers][:MAX_SERIES])

    def open_said(self, row: int) -> None:
        """Public: the page that keeps what row ``row`` says."""
        said = self._data.said.value if self._data is not None else None
        if said and 0 <= row < len(said):
            self._shell.navigate(said[row].source)

    # ------------------------------------------------------------ shortcuts
    def open_page(self, name: str) -> None:
        """Public: raise ``name`` on this company (the Open card)."""
        data = self._data
        if data is None:
            return
        ticker = data.ticker or data.identifier
        page = self._shell.navigate(name)
        if name in ("Chart", "Prices"):
            page.select_series(ticker)
        elif name == "Regression":
            beta = data.beta.value
            page.select_pair(beta.target if beta else ticker,
                             beta.benchmark if beta else "SPY")
        else:
            page.show_ticker(ticker)

    def open_ten_k(self) -> None:
        """Public: the latest 10-K's primary document on EDGAR."""
        if self._ten_k is not None:
            self._open_url(self._ten_k)

