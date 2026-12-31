"""Portfolio: what today's holdings could lose, and where the risk sits (P3).

Risk first, for a stock and ETF portfolio that uses options sparingly:

* six headline numbers: equity, volatility, one-day VaR (95%) and expected
  shortfall (99%), beta, and the worst drawdown today's mix would have had;
* the holdings, each with its share of the *value* and of the *risk*
  (``models/portfolio.py``, risk contributions), sorted by risk: the
  holdings whose risk share outruns their weight are where the risk is;
* today's mix replayed over the lookback against the benchmark, or (TR6,
  **As held**, when the activity history is imported) the account's own
  holdings and cash day by day, chained time-weighted (``models/held.py``);
  the rest of the page stays on today's mix. The replay, with its
  drawdown;
* the distribution of one-day P&L from that replay, with the VaR marks
  and the Gaussian curve of the same vol, so fat tails show;
* sizing: the mix's mean return and vol drag, and the Kelly leverage with
  its standard error, which is the point;
* growth (W3, ``models/growth.py``): growth, realized log growth, CAGR and
  drag from the replay with options repriced in full; each sleeve's
  contribution, verdict (adds / oversized / undersized / costs), its
  minimum-variance size and its far noisier growth-optimal size; a
  read-only what-if; and the options book's greeks and carry;
* regressions (W2, ``models/regression.py``): each holding's and the
  portfolio's α and β on the benchmark, and up to three extra factor ETFs,
  with Newey–West errors (optionally the Dimson sum beta with one lag), a
  rolling β with its band for the
  selected row, and the residual links between holdings, strongest first:
  are the streams orthogonal?
* the days that decide the numbers (V0, D53): any day that outweighs the
  rest of the mix's series or of a holding's own, with its driver, and the
  headline numbers beside the same numbers without it. The histogram
  draws the other days,
  and counts the flagged ones at its edge.

When the price source is offline, the stored bars are used and a note says
through which day, and how many weekday sessions are missing since.

Holdings come from the latest imported positions file (a broker's CSV:
Fidelity, or the generic layout; ``services/portfolio.py``), or a built-in
example portfolio before anything is imported. Prices come from a named
source; returns are adjusted (D38). One TaskRunner job computes everything,
so every number describes the same picture.

**Prices from** opens on a saved choice, else the one default (D162,
``services/book.portfolio_source``, which What-if and the Hedge Lab read
too). Your own holdings priced from ``synthetic`` are warned; the example
isn't. When the example can't be priced, the empty state says what would
price it, instead of offering it.
"""

from __future__ import annotations

import logging
import math
from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QMessageBox,
    QStackedWidget,
)

from quant_hub.data.types import PriceBasis
from quant_hub.gui.charts import (
    Band,
    Histogram,
    Panel,
    Series,
    StackedTimeSeries,
    link_time,
)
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
    SelectField,
    StatTable,
    button,
    form_grid,
    label,
    metric_row,
)
from quant_hub.gui.pages.base import ScrollPage, connect_hint, saved_grid, split_warning
from quant_hub.gui.theme import PALETTE, SIDE_PANEL_WIDTH, SPACE_L, SPACE_M
from quant_hub.models.growth import ADDS, COSTS, GrowthReport, what_if
from quant_hub.models.held import HeldReport, drawdown, growth
from quant_hub.models.portfolio import InfluentialDay
from quant_hub.models.regression import Z95
from quant_hub.services.accounts import AccountService
from quant_hub.services.activity import ActivityService
from quant_hub.services.book import (
    DEFAULT_BENCHMARK,
    DEFAULT_LOOKBACK,
    DEFAULT_RATE,
    MIN_LOOKBACK,
    PORTFOLIO_STATE_KEY,
    SOURCE_MARK,
    portfolio_source,
)
from quant_hub.services.market_service import SYNTHETIC, MarketService, made_up_warning
from quant_hub.services.portfolio import (
    PORTFOLIO_ROW,
    DuplicateImportError,
    PortfolioService,
    PortfolioView,
    Regressions,
    example_snapshot,
)
from quant_hub.storage.state_store import ViewStateStore
from quant_hub.tasks import TaskRunner

_logger = logging.getLogger(__name__)

# One record for the page and PortfolioBook, which What-if and the Hedge
# Lab read today's book through (D89).
_STATE_KEY = PORTFOLIO_STATE_KEY
_IMPORTED, _EXAMPLE = "Imported", "Example"
_ALL_ACCOUNTS = "All accounts"
_LAGS = {"Off": 0, "1 day": 1}          # the Dimson lag of the benchmark
_LINK_ROWS = 8                          # residual links shown before the table scrolls
_MAX_FACTORS = 3                        # extra factor columns the table fits at 1280 px
_HALF = (SIDE_PANEL_WIDTH - 2 * SPACE_L - SPACE_M) // 2
_FULL = 2 * _HALF + SPACE_M
_ROW = 32
_NO_PORTFOLIO = "No portfolio yet"


class _ExampleUnpriced(LookupError):
    """The example portfolio couldn't be priced from ``source``: the
    source's own message, so the header reads as it did."""

    def __init__(self, message: str, source: str) -> None:
        super().__init__(message)
        self.source = source


def _money(value: float) -> str:
    return f"−${-value:,.0f}" if value < 0 else f"${value:,.0f}"


def _estimate(value: float, error: float, fmt: str = "{:+.2f}") -> str:
    """``value ± error``, with values that round to zero shown unsigned
    rather than as −0.00."""
    shown = fmt.format(value)
    if float(fmt.format(abs(value)).strip("+%")) == 0:
        shown = fmt.replace("+", "").format(0.0)
    return f"{shown} ± {fmt.replace('+', '').format(error)}"


def _influence_line(day: InfluentialDay) -> str:
    """A flagged day: what it does to the mix, or, when it decides only a
    holding's own series, to that holding (D53)."""
    when = f"{day.date:%b %d, %Y}"
    if day.decides_mix or not day.holdings:
        return (f"{when}: the mix {day.mix_return:+.1%}, {day.driver} "
                f"{day.driver_return:+,.0%}. {day.variance_share:.0%} of the variance.")
    holding = day.holdings[0]
    return (f"{when}: {holding.symbol} {holding.holding_return:+,.0%}, "
            f"{holding.variance_share:.0%} of its own variance; the mix {day.mix_return:+.1%}.")

_TODAY, _AS_HELD = "Today's mix", "As held"

class PortfolioPage(ScrollPage):
    def __init__(self, portfolio: PortfolioService, market_service: MarketService,
                 tasks: TaskRunner, state_store: ViewStateStore,
                 broker_accounts: AccountService | None = None,
                 activity: ActivityService | None = None) -> None:
        super().__init__()
        self._portfolio = portfolio
        self._activity = activity                   # None: no "As held" replay (TR6)
        self._replay_mode = _TODAY
        self._held: HeldReport | None = None
        self._market = market_service
        self._broker_accounts = broker_accounts     # None when IBKR is off (E1)
        self._broker_left_out: tuple[str, ...] = ()
        self._tasks = tasks
        self._state_store = state_store
        self._view: PortfolioView | None = None
        saved = state_store.load(_STATE_KEY)
        self._mode = _EXAMPLE if saved.get("mode") == _EXAMPLE else _IMPORTED
        self._account = saved.get("account") or _ALL_ACCOUNTS
        self._import_dir = saved.get("import_dir") or str(Path.home())
        self._keep_status = False       # an import's message outlives its analysis
        self._growth: GrowthReport | None = None
        self._sleeve_names: list[str] = []
        self._regressions: Regressions | None = None
        self._regression_keys: list[str] = []
        self._regression_columns: list[tuple[str, str]] = []
        self._exposure_columns: list[tuple[str, str]] = []
        self._rolling_key = PORTFOLIO_ROW

        self._header = PageHeader(
            "Portfolio", "What today's holdings could lose, and where the risk sits")
        self.body.addWidget(self._header)

        grid = CardGrid()
        for i, (name, tile) in enumerate(self._build_tiles().items()):
            grid.add(f"{name} tile", tile, 3 * (i % 3), 3 * (i // 3), 3)
        grid.add_column([("holdings", self._build_holdings(), None),
                         ("replay", self._build_replay(), 12),
                         ("losses", self._build_losses(), None),
                         ("growth", self._build_growth(), None),
                         ("book", self._build_book(), None),
                         ("regressions", self._build_regressions(), None),
                         ("rolling", self._build_rolling(), None),
                         ("links", self._build_links(), None)], x=0, w=9, y=6)
        inputs = self._build_inputs(saved)
        self._warning = Note("ph.warning", tone="critical")
        self._finding = Note("ph.info", tone="info")
        for note in (self._warning, self._finding):
            note.setVisible(False)
        grid.add_column([("inputs", inputs, None), ("warning", self._warning, None),
                         ("finding", self._finding, None), ("sizing", self._build_sizing(), None),
                         ("influence", self._build_influence(), None),
                         ("snapshots", self._build_snapshots(), None)],
                        x=9, w=3, min_width=SIDE_PANEL_WIDTH)
        link_time(self._replay, self._rolling)      # both over the lookback
        self._grid = saved_grid(grid, state_store, f"{_STATE_KEY}.cards")
        self.body.addWidget(grid, 1)

    # ------------------------------------------------------------- layout
    def _build_tiles(self) -> dict[str, MetricTile]:
        """Two rows of three by default: six in a row would force the page
        wider than 1280 and squeeze every number."""
        self._tiles = {
            "equity": MetricTile("Equity"), "vol": MetricTile("Volatility · annual"),
            "var": MetricTile("1-day VaR · 95%"), "es": MetricTile("Expected shortfall · 99%"),
            "beta": MetricTile("Beta"), "drawdown": MetricTile("Worst drawdown"),
        }
        return self._tiles

    def _build_holdings(self) -> Card:
        self._holdings_card = Card("Holdings by risk", "")
        self._table = DataTable([("Holding", "left"), ("Value", "right"), ("Options Δ", "right"),
                                 ("Weight", "right"), ("Risk share", "right"),
                                 ("Vol", "right"), ("Beta", "right")], row_height=_ROW)
        self._table.balance_columns()
        self._holdings_card.body.addWidget(self._table)
        return self._holdings_card

    def _build_replay(self) -> Card:
        self._replay_card = Card("The book, replayed", "")
        self._replay_stack = QStackedWidget()
        self._replay = StackedTimeSeries(readout_per_panel=True)
        # The example is offered by showing it; when it can't be priced, the
        # body says what would (_on_error).
        self._replay_empty = EmptyState("ph.chart-pie-slice", _NO_PORTFOLIO,
                                        "Import a positions CSV.")
        self._replay_stack.addWidget(self._replay)
        self._replay_stack.addWidget(self._replay_empty)
        self._replay_stack.setCurrentWidget(self._replay_empty)
        self._replay_stack.setMinimumHeight(340)
        self._replay_card.body.addWidget(self._replay_stack, 1)
        self._replay_mode_control = SegmentedControl([_TODAY, _AS_HELD], _TODAY)
        self._replay_mode_control.changed.connect(self._set_replay_mode)
        # Attached before any visibility change: a parentless widget shown
        # is a temporary desktop window.
        self._replay_card.add_action(self._replay_mode_control)
        if self._activity is None:
            self._replay_mode_control.hide()
        return self._replay_card

    def _set_replay_mode(self, mode: str) -> None:
        self._replay_mode = mode
        if mode == _TODAY:
            if self._view is not None:
                self._render_replay(self._view)
            return
        if self._held is not None:
            self._render_held(self._held)
            return
        source = (self._view.source if self._view is not None
                  else self._market.default_source())
        self._replay_card.set_subtitle(f"Rebuilding the account day by day from {source}…")
        self._tasks.submit(lambda: self._activity.held(self._market, source)[0],
                           on_done=self._held_done, on_error=self._held_error)

    def _held_done(self, report: HeldReport) -> None:
        self._held = report
        if self._replay_mode == _AS_HELD:
            self._render_held(report)

    def _held_error(self, exc: Exception) -> None:
        self._replay_card.set_subtitle(f"As held: {exc}")

    def _render_held(self, report: HeldReport) -> None:
        if report.returns is None:
            names = ", ".join(report.unpriced_names[:8])
            self._replay_card.set_subtitle(f"As held: {report.reason}"
                                           + (f"; held with no price: {names}" if names else ""))
            return
        dates = report.value.index
        mine = growth(report.returns.daily, dates[0]).reindex(dates)
        series = [Series("As held", mine.to_numpy(), PALETTE.series, 1.8, fmt="{:.3f}")]
        market = report.market
        if market is not None and market.growth is not None:
            series.insert(0, Series(market.symbol, market.growth.to_numpy(),
                                    PALETTE.text_secondary, 1.2, fmt="{:.3f}"))
        self._replay.set_panels(dates, [
            Panel("Value of $1, as the account held it", series, axis="price", stretch=3,
                  references=[("start", 1.0)]),
            Panel("Drawdown", [Series("Drawdown", drawdown(mine).to_numpy(), PALETTE.critical,
                                      1.2, fmt="{:.1%}", fill=True)], axis="percent",
                  stretch=1)])
        self._replay_stack.setCurrentWidget(self._replay)
        traded = market is not None and report.market_basis is PriceBasis.TRADED
        self._replay_card.set_subtitle(
            f"The account's own holdings and cash, {report.start} to {report.end}, chained "
            "time-weighted (deposits left out)"
            + (f" · {market.symbol} on traded closes, so its dividends show as drops"
               if traded else "") + " · the rest of the page is today's mix")

    def _build_losses(self) -> Card:
        self._losses_card = Card("One-day P&L", "")
        self._losses = Histogram(axis="money", bin_fmt="{:+,.0f}")
        self._losses.setMinimumHeight(200)
        self._losses_card.body.addWidget(self._losses)
        return self._losses_card

    def _build_growth(self) -> Card:
        self._growth_card = Card("Growth: who adds, who costs", "")
        self._growth_tiles = {
            "growth": MetricTile("Growth · annual"), "realized": MetricTile("Realized log growth"),
            "cagr": MetricTile("CAGR"), "drag": MetricTile("Vol drag"),
        }
        self._growth_card.body.addLayout(metric_row(list(self._growth_tiles.values())))
        self._sleeves = DataTable([
            ("Sleeve", "left"), ("Weight", "right"), ("Contribution", "right"),
            ("Verdict", "right"), ("Min-variance size", "right"), ("Growth-optimal", "right")],
            row_height=_ROW)
        self._sleeves.balance_columns()
        self._sleeves.row_activated.connect(self._on_sleeve_row)
        self._growth_card.body.addWidget(self._sleeves)
        self._what_sleeve = SelectField("What if", ["—"], "—", _HALF)
        self._what_scale = Field("Scale ×", "1.10", _HALF)
        self._what_result = label("", "muted", wrap=True)
        row = QHBoxLayout()
        row.setSpacing(SPACE_M)
        row.addWidget(self._what_sleeve)
        row.addWidget(self._what_scale)
        row.addWidget(self._what_result, 1, Qt.AlignBottom)
        self._growth_card.body.addLayout(row)
        self._what_sleeve.select.current_changed.connect(lambda _s: self._render_what_if())
        self._what_scale.committed.connect(self._render_what_if)
        return self._growth_card

    def _build_book(self) -> Card:
        self._book_card = Card("Options book", "")
        self._book_tiles = {
            "delta": MetricTile("Dollar delta"), "gamma": MetricTile("Gamma · 1% move"),
            "vega": MetricTile("Vega · per vol point"), "theta": MetricTile("Theta · a day"),
            "carry": MetricTile("Carry · a year"),
        }
        # Two rows, as the top tiles: five in one row truncate at 1280 px.
        grid = QGridLayout()
        grid.setHorizontalSpacing(SPACE_M)
        grid.setVerticalSpacing(SPACE_M)
        for i, tile in enumerate(self._book_tiles.values()):
            grid.addWidget(tile, i // 3, i % 3)
        for col in range(3):
            grid.setColumnStretch(col, 1)
        self._book_card.body.addLayout(grid)
        self._book_card.setVisible(False)
        return self._book_card

    def _build_regressions(self) -> Card:
        self._regress_card = Card("Regressions on the benchmark", "")
        self._regress_table = DataTable([
            ("Holding", "left"), ("α a year", "right"), ("β", "right"), ("R²", "right"),
            ("Residual vol", "right")], row_height=_ROW)
        self._regress_table.balance_columns()
        self._regress_table.row_activated.connect(self._on_regression_row)
        self._regress_card.body.addWidget(self._regress_table)
        # Extra factors' betas and the lag's: a second table, so neither one
        # outgrows the 1280 px window.
        self._exposure_caption = label("Other exposures, ± Newey–West errors", "fieldCaption")
        self._exposure_table = DataTable([("Holding", "left")], row_height=_ROW)
        self._exposure_table.balance_columns()
        self._exposure_table.row_activated.connect(self._on_regression_row)
        self._regress_card.body.addWidget(self._exposure_caption)
        self._regress_card.body.addWidget(self._exposure_table)
        self._exposure_caption.setVisible(False)
        self._exposure_table.setVisible(False)
        return self._regress_card

    def _build_rolling(self) -> Card:
        self._rolling_card = Card("Rolling β", "")
        self._rolling_stack = QStackedWidget()
        self._rolling = StackedTimeSeries()
        self._rolling_empty = EmptyState("ph.chart-line", "No rolling β yet")
        self._rolling_stack.addWidget(self._rolling)
        self._rolling_stack.addWidget(self._rolling_empty)
        self._rolling_stack.setCurrentWidget(self._rolling_empty)
        self._rolling_stack.setMinimumHeight(240)
        self._rolling_card.body.addWidget(self._rolling_stack, 1)
        return self._rolling_card

    def _build_links(self) -> Card:
        self._links_card = Card("Residual links, strongest first", "")
        self._links = DataTable([("Pair", "left"), ("Residual ρ", "right"),
                                 ("95% range", "right"), ("Raw ρ", "right")], row_height=_ROW)
        self._links.balance_columns()
        self._links_card.body.addWidget(self._links)
        return self._links_card

    def _build_inputs(self, saved: dict) -> Card:
        card = Card("Holdings")
        self._modes = SegmentedControl([_IMPORTED, _EXAMPLE], self._mode, fill=True)
        self._modes.changed.connect(self._on_mode)
        card.body.addWidget(self._modes)
        self._accounts = SelectField("Account", [_ALL_ACCOUNTS], _ALL_ACCOUNTS, _FULL)
        self._accounts.select.current_changed.connect(lambda _a: self._analyse())
        card.body.addWidget(self._accounts)
        names = self._market.source_names
        self._source = SelectField("Prices from", names, portfolio_source(saved, names), _HALF)
        self._benchmark = Field("Benchmark", saved.get("benchmark", DEFAULT_BENCHMARK), _HALF,
                                uppercase=True)
        self._lookback = Field("Lookback (calendar days)",
                               saved.get("lookback", DEFAULT_LOOKBACK), _HALF)
        self._rate = Field("Rate %", saved.get("rate", DEFAULT_RATE), _HALF)
        lags = saved.get("lags", "Off")
        self._lags = SelectField("Lagged β", list(_LAGS), lags if lags in _LAGS else "Off", _HALF)
        self._lags.select.current_changed.connect(lambda _l: self._analyse())
        self._factors = Field("Extra factors", saved.get("factors", ""), _HALF,
                              placeholder="e.g. QQQ TLT", uppercase=True)
        card.body.addLayout(form_grid([self._source, self._benchmark, self._lookback,
                                       self._rate, self._lags, self._factors], 2))
        for field in (self._benchmark, self._lookback, self._rate, self._factors):
            field.committed.connect(self._analyse)
        buttons = QHBoxLayout()
        buttons.setSpacing(SPACE_M)
        self._import_button = button("Import…", icon_name="ph.upload-simple",
                                     on_click=self._choose_file)
        self._import_button.setToolTip("Import positions: one export, or one per account "
                                       "from the same day")
        self._analyse_button = button("Analyse", "primary", "ph.lightning",
                                      on_click=self._analyse)
        buttons.addWidget(self._import_button, 1)
        if self._broker_accounts is None:
            buttons.addWidget(self._analyse_button, 1)
            card.body.addLayout(buttons)
            return card
        # Three don't fit the inspector's width: the two sources of holdings
        # share a row, and Analyse takes the next one.
        self._broker_button = button("From IBKR", icon_name="ph.bank",
                                     on_click=self.load_from_broker)
        self._broker_button.setToolTip("Read this login's accounts and positions from "
                                       "IBKR (read-only) and keep them as a snapshot")
        buttons.addWidget(self._broker_button, 1)
        card.body.addLayout(buttons)
        card.body.addWidget(self._analyse_button)
        return card

    def _build_sizing(self) -> Card:
        card = Card("Sizing", "Kelly from the replayed mean: read the error first")
        self._sizing = StatTable([
            ("The mix", (("mean", "Mean return  annual"), ("mix_vol", "Volatility  annual"),
                         ("drag", "Volatility drag  σ²/2"),
                         ("growth_now", "Growth at today's size"))),
            ("Kelly", (("exposure", "Today's net exposure"), ("kelly", "Kelly leverage f*"),
                       ("kelly_error", "± its standard error"), ("half", "Half Kelly"))),
            ("Spread", (("n_eff", "Effective holdings"), ("top", "Largest holding"))),
        ], value_header="")
        card.body.addWidget(self._sizing)
        return card

    def _build_influence(self) -> Card:
        card = Card("Days that decide the numbers", "")
        self._influence_text = label("", "secondary", wrap=True)
        card.body.addWidget(self._influence_text)
        self._without = StatTable([
            (None, (("vol", "Volatility  annual"), ("mean", "Mean return  annual"),
                    ("kelly", "Kelly leverage f*"), ("var", "1-day VaR 95%"),
                    ("es", "Expected shortfall 99%"), ("top", "Largest risk share"))),
        ], value_header="WITHOUT", truth_header="ALL DAYS")
        self._without.show_truth(True)
        card.body.addWidget(self._without)
        self._influence_card = card
        return card

    # ----------------------------------------------------------- lifecycle
    def _build_snapshots(self) -> Card:
        """A4: every stored import, and deleting one (after a backup)."""
        card = Card("Imported snapshots", "Newest first; the page analyses the newest")
        self._snapshots_card = card
        self._snapshots = DataTable([("#", "right"), ("Layout", "left"), ("As of", "left"),
                                     ("Imported", "left")], row_height=30)
        self._snapshots.balance_columns()
        self._snapshots.setMinimumHeight(150)
        card.body.addWidget(self._snapshots, 1)
        self._snapshot_rows: list = []
        card.add_action(button("Delete…", icon_name="ph.trash", on_click=self._delete_snapshot))
        return card

    def _refresh_snapshots(self) -> None:
        self._tasks.submit(self._portfolio.snapshots, on_done=self._on_snapshots,
                           on_error=self._on_error)

    def _on_snapshots(self, summaries) -> None:
        self._snapshot_rows = list(summaries)
        self._snapshots.set_rows([[str(s.id), s.source, f"{s.as_of:%Y-%m-%d}",
                                   f"{s.imported_at:%Y-%m-%d %H:%M}"] for s in summaries]
                                 or [[("No imports yet", PALETTE.muted), "", "", ""]])

    def _confirm(self, title: str, text: str) -> bool:
        """Your yes or no (tests replace it)."""
        return QMessageBox.question(self, title, text) == QMessageBox.StandardButton.Yes

    def _delete_snapshot(self) -> None:
        row = self._snapshots.selected_row()
        if not 0 <= row < len(self._snapshot_rows):
            self._header.set_status("Select an imported snapshot to delete.", error=True)
            return
        s = self._snapshot_rows[row]
        if not self._confirm("Delete a snapshot",
                             f"Delete snapshot #{s.id} ({s.name}, {s.source} layout, positions "
                             f"as of {s.as_of:%b %d, %Y})? The store is backed up first."):
            return
        self._tasks.submit(lambda: self._portfolio.delete_snapshot(s.id),
                           on_done=lambda backup: self._on_deleted(s.id, backup),
                           on_error=self._on_error)

    def _on_deleted(self, snapshot_id: int, backup) -> None:
        done = (f"Deleted snapshot #{snapshot_id}. The store was backed up to {backup}."
                if backup else f"Deleted snapshot #{snapshot_id}.")
        self._header.set_status(done)
        self._snapshots_card.set_subtitle(done)            # kept if the re-analysis fails
        self._keep_status = True
        self._refresh_snapshots()
        self._analyse()

    def on_show(self) -> None:
        self._refresh_snapshots()
        if self._view is None:
            self._analyse()

    def on_hide(self) -> None:
        self._state_store.save(_STATE_KEY, {
            "mode": self._mode, "account": self._account, "source": self._source.current(),
            SOURCE_MARK: True,          # a synthetic saved from now on is a choice (D162)
            "benchmark": self._benchmark.text(), "lookback": self._lookback.text(),
            "rate": self._rate.text(), "import_dir": self._import_dir,
            "lags": self._lags.current(), "factors": self._factors.text(),
        })

    def _on_mode(self, mode: str) -> None:
        self._mode = mode
        self._analyse()

    # -------------------------------------------------------------- import
    def _choose_file(self) -> None:
        paths, _filter = QFileDialog.getOpenFileNames(
            self, "Import positions: one export, or one per account from the same day",
            self._import_dir, "CSV files (*.csv);;All files (*)")
        if paths:
            self._import_dir = str(Path(paths[0]).parent)
            self.import_files([Path(p) for p in paths])

    def import_file(self, path: Path) -> None:
        """Import a positions CSV, then analyse it."""
        self.import_files([path])

    def import_files(self, paths: list[Path], allow_duplicate: bool = False) -> None:
        """Import positions CSVs as one snapshot (one account each, same day),
        then analyse it. A file imported before asks first (A4)."""
        self._header.set_status(f"Importing {' + '.join(p.name for p in paths)}…")
        self._tasks.submit(lambda: self._portfolio.import_positions(paths, allow_duplicate),
                           on_done=self._on_imported,
                           on_error=lambda exc: self._on_import_error(exc, paths))

    def _on_import_error(self, exc: Exception, paths: list[Path]) -> None:
        if isinstance(exc, DuplicateImportError):
            if self._confirm("Imported before", f"{exc}\n\nImport it again anyway?"):
                self.import_files(paths, allow_duplicate=True)
            else:
                self._header.set_status(f"Not imported: {exc}", error=True)
            return
        self._on_error(exc)

    def _on_imported(self, result) -> None:
        snapshot_id, snapshot = result
        accounts = len(snapshot.accounts)
        self._header.set_status(
            f"Imported {snapshot.name}: {len(snapshot.positions)} positions"
            + (f" in {accounts} accounts" if accounts > 1 else "")
            + f", as of {snapshot.as_of:%b %d, %Y} ({snapshot.source} layout, #{snapshot_id})")
        self._mode = _IMPORTED
        self._modes.set_current(_IMPORTED)
        self._account = _ALL_ACCOUNTS
        self._keep_status = True
        self._refresh_snapshots()
        self._analyse()

    def load_from_broker(self) -> None:
        """Read the IBKR login's positions and balances (read-only, E1), keep
        them as a snapshot, then analyse it."""
        if self._broker_accounts is None:
            return
        self._header.set_status("Reading accounts and positions from IBKR…")
        self._broker_button.setEnabled(False)
        accounts, portfolio = self._broker_accounts, self._portfolio

        def work():
            read = accounts.snapshot()
            return portfolio.keep(read.snapshot), read

        self._tasks.submit(work, on_done=self._on_broker_loaded, on_error=self._on_broker_error)

    def _on_broker_loaded(self, result) -> None:
        snapshot_id, read = result
        self._broker_button.setEnabled(True)
        snapshot, count = read.snapshot, len(read.snapshot.accounts)
        nlv = read.net_liquidation
        self._header.set_status(
            f"Read from IBKR: {len(snapshot.positions)} positions"
            + (f" in {count} accounts" if count > 1 else "")
            + (f", net liquidation {_money(nlv)}" if nlv is not None else "")
            + f" (#{snapshot_id})")
        self._broker_left_out = read.left_out
        self._mode = _IMPORTED
        self._modes.set_current(_IMPORTED)
        self._account = _ALL_ACCOUNTS
        self._keep_status = True
        self._refresh_snapshots()
        self._analyse()

    def _on_broker_error(self, exc: Exception) -> None:
        self._broker_button.setEnabled(True)
        # From IBKR's other way round is a positions CSV, not another source.
        self._header.set_status(f"IBKR: {connect_hint(exc, 'import a positions CSV')}.",
                                error=True)
        _logger.error("portfolio: IBKR accounts: %s", exc)

    # ------------------------------------------------------------- analyse
    def _analyse(self) -> None:
        try:
            lookback = self._lookback.number(integer=True, minimum=MIN_LOOKBACK)
            rate = self._rate.number(scale=0.01)
            benchmark = self._benchmark.required_text()
            factors = tuple(dict.fromkeys(                   # pasted text isn't uppercased
                f for f in self._factors.text().upper().replace(",", " ").split()
                if f != benchmark))
            if len(factors) > _MAX_FACTORS:
                raise self._factors.fail(f"Extra factors: at most {_MAX_FACTORS}")
        except ValueError as exc:
            self._header.set_status(str(exc), error=True)
            return
        source = self._source.current()
        mode = self._mode
        account = None if self._accounts.current() == _ALL_ACCOUNTS else self._accounts.current()
        lags = _LAGS[self._lags.current()]
        portfolio, market = self._portfolio, self._market

        def work() -> tuple[PortfolioView, bool]:
            fallback = False
            summaries = portfolio.snapshots() if mode == _IMPORTED else []
            if summaries:
                snapshot = portfolio.load(summaries[0].id)
            else:
                try:
                    snapshot, fallback = example_snapshot(market, source), mode == _IMPORTED
                except Exception as exc:     # any source failure: said, and what would price it
                    raise _ExampleUnpriced(str(exc), source) from exc
            chosen = account if account in snapshot.accounts else None
            return portfolio.analyse(snapshot, chosen, source, benchmark, lookback, rate,
                                     dimson_lags=lags, factors=factors), fallback

        self._analyse_button.setEnabled(False)
        if not self._keep_status:
            self._header.set_status("Analysing…")
        self._tasks.submit(work, on_done=self._on_done, on_error=self._on_error)

    def _on_done(self, result: tuple[PortfolioView, bool]) -> None:
        view, fallback = result
        self._view = view
        self._analyse_button.setEnabled(True)
        snapshot = view.snapshot
        accounts = [_ALL_ACCOUNTS, *snapshot.accounts]
        self._accounts.select.blockSignals(True)
        self._accounts.select.set_items(accounts, view.account or _ALL_ACCOUNTS)
        self._accounts.select.blockSignals(False)
        self._account = view.account or _ALL_ACCOUNTS
        if self._keep_status:
            self._keep_status = False
        else:
            self._header.set_status(
                f"{snapshot.name} · as of {snapshot.as_of:%b %d, %Y} · "
                f"{len(view.rows)} holdings in the model")
        self._render_tiles(view)
        self._render_table(view)
        if self._replay_mode == _AS_HELD and self._held is not None:
            self._render_held(self._held)
        else:
            self._render_replay(view)
        self._render_losses(view)
        self._render_sizing(view)
        self._render_influence(view)
        self._render_notes(view, fallback)
        self._render_growth(view)
        self._render_book(view)
        self._render_regressions(view)

    def _on_error(self, exc: Exception) -> None:
        self._analyse_button.setEnabled(True)
        self._header.set_status(str(exc), error=True)
        if isinstance(exc, _ExampleUnpriced):          # item 14: what would price it
            self._replay_empty.set_text(_NO_PORTFOLIO, (
                f"Import a positions CSV. The example can't be priced from {exc.source}: "
                f"pick {SYNTHETIC} in Prices from to see it on made-up prices."))
        _logger.error("portfolio: %s", exc)

    # -------------------------------------------------------------- render
    def _render_tiles(self, view: PortfolioView) -> None:
        r = view.report
        e = view.equity
        self._tiles["equity"].set_value(
            _money(e), hint=f"{len(view.rows)} holdings · cash {view.cash / e:.0%}")
        self._tiles["vol"].set_value(f"{r.vol_annual:.1%}",
                                     hint=f"{_money(r.vol * e)} on a 1σ day")
        self._tiles["var"].set_value(
            _money(r.var_historical[0.95]), "critical",
            hint=f"historical · Gaussian {_money(r.var_gaussian[0.95])}")
        self._tiles["es"].set_value(
            _money(r.es_historical[0.99]), "critical",
            hint=f"historical · Gaussian {_money(r.es_gaussian[0.99])}")
        if r.beta is None:
            self._tiles["beta"].set_value("—", hint=f"no {view.benchmark} history")
        else:
            self._tiles["beta"].set_value(
                f"{r.beta:.2f}", hint=f"{view.benchmark} −1% ≈ {_money(-0.01 * r.beta * e)}")
        self._tiles["drawdown"].set_value(f"{r.drawdown.min():.1%}", "critical",
                                          hint=f"today's mix over {r.years:.1f} years")

    def _render_table(self, view: PortfolioView) -> None:
        rows = []
        for row in sorted(view.rows, key=lambda h: -h.risk_share):
            heavy = row.risk_share > 1.5 * abs(row.weight) and row.risk_share > 0.05
            rows.append([
                row.symbol, _money(row.value),
                _money(row.option_delta) if row.option_delta else ("—", PALETTE.muted),
                f"{row.weight:.1%}",
                (f"{row.risk_share:.1%}", PALETTE.warning if heavy else PALETTE.text),
                f"{row.vol:.1%}",
                "—" if row.beta is None else f"{row.beta:.2f}",
            ])
        if view.cash:
            rows.append([("Cash", PALETTE.text_secondary), _money(view.cash),
                         ("—", PALETTE.muted),
                         f"{view.cash / view.equity:.1%}", ("0.0%", PALETTE.muted),
                         ("—", PALETTE.muted), ("—", PALETTE.muted)])
        self._table.set_rows(rows)
        self._table.setFixedHeight(36 + len(rows) * _ROW)
        self._holdings_card.set_subtitle(
            "Each holding's share of the value and of the risk (risk contributions). "
            "Amber: risk well above weight. Options count by their delta.")

    def _render_replay(self, view: PortfolioView) -> None:
        r = view.report
        series = [Series("Today's mix", r.path.to_numpy(), PALETTE.series, 1.8, fmt="{:.3f}")]
        if r.benchmark_path is not None:
            series.insert(0, Series(view.benchmark, r.benchmark_path.to_numpy(),
                                    PALETTE.text_secondary, 1.2, fmt="{:.3f}"))
        panels = [
            Panel("Value of $1 held in today's mix", series, axis="price", stretch=3,
                  references=[("start", 1.0)]),
            Panel("Drawdown", [Series("Drawdown", r.drawdown.to_numpy(), PALETTE.critical, 1.2,
                                      fmt="{:.1%}", fill=True)], axis="percent", stretch=1),
        ]
        self._replay.set_panels(r.path.index, panels)
        self._replay_stack.setCurrentWidget(self._replay)
        basis = "adjusted (total return)" if view.basis is PriceBasis.ADJUSTED else "traded"
        self._replay_card.set_subtitle(
            f"Today's weights held over {r.years:.1f} years of {view.source} {basis} prices, "
            "not the account's own history · hover for values")

    def _render_losses(self, view: PortfolioView) -> None:
        r = view.report
        sd = r.vol * view.equity
        markers = [(Series("VaR 95%", np.array([]), PALETTE.warning, fmt="{:+,.0f}"),
                    -r.var_historical[0.95]),
                   (Series("VaR 99%", np.array([]), PALETTE.critical, fmt="{:+,.0f}"),
                    -r.var_historical[0.99])]
        # Flagged days are counted at the edge, not drawn, so they can't
        # squeeze every other day into a few bars (V0).
        flagged = [d.date for d in r.influence.flagged] if r.influence else []
        body = r.pnl.drop(flagged)
        clip = (float(body.min()), float(body.max())) if flagged else None
        self._losses.set_data(r.pnl.to_numpy(), normal=(0.0, sd),
                              normal_name="Gaussian, same vol", markers=markers, clip=clip)
        self._losses_card.set_subtitle(
            f"{len(r.pnl):,} days replayed on today's holdings (options repriced in full) · "
            + (f"{len(flagged)} flagged day{'s' if len(flagged) != 1 else ''} beyond the chart"
               if flagged else "tails beyond the curve are fat tails"))

    def _render_sizing(self, view: PortfolioView) -> None:
        r = view.report
        s = self._sizing
        if not math.isfinite(r.kelly):
            for key in ("mean", "mix_vol", "drag", "growth_now", "exposure", "kelly",
                        "kelly_error", "half"):
                s.set_value(key, "—")
        else:
            sigma = r.mix_vol
            s.set_value("mean", f"{r.mean:+.1%}")
            s.set_value("mix_vol", f"{sigma:.1%}")
            s.set_value("drag", f"{0.5 * sigma**2:.1%}")
            # W3's growth when there is one: the replay with options repriced
            # in full, equal to this delta-based formula for stocks alone.
            growth = view.growth.growth if view.growth is not None else r.growth(r.net_exposure)
            s.set_value("growth_now", f"{growth:+.1%}")
            s.set_value("exposure", f"{r.net_exposure:.2f}×")
            s.set_value("kelly", f"{r.kelly:+.1f}×")
            s.set_value("kelly_error", f"±{r.kelly_error:.1f}×")
            s.set_value("half", f"{r.kelly / 2:+.1f}×")
        s.set_value("n_eff", f"{r.n_effective:.1f}")
        top = max(view.rows, key=lambda h: abs(h.weight)) if view.rows else None
        s.set_value("top", f"{top.symbol} {top.weight:.0%}" if top else "—")

    def _render_influence(self, view: PortfolioView) -> None:
        influence = view.report.influence
        without = influence.without if influence else None
        if influence is None:
            self._influence_text.setText("")
        elif not influence.flagged:
            day = influence.largest
            self._influence_text.setText(
                f"No day outweighs the rest. The largest, {day.date:%b %d, %Y}, carries "
                f"{day.variance_share:.1%} of the variance; an ordinary day carries "
                f"{1 / len(view.report.pnl):.1%}.")
        else:
            lines = [_influence_line(d) for d in influence.flagged[:3]]
            if len(influence.flagged) > 3:
                lines.append(f"…and {len(influence.flagged) - 3} more.")
            count = len(influence.flagged)
            lines.append(
                "Flagged, not removed. WITHOUT is a sensitivity, not a better estimate: a "
                "real move can happen again, and a bad bar should be fixed at its source."
                if without else f"Too few days would remain without "
                f"{'it' if count == 1 else 'them'} to recompute the numbers.")
            self._influence_text.setText("<br>".join(lines))
        self._without.setVisible(without is not None)
        if without is None:
            return
        r = view.report
        self._without.set_value("vol", f"{without.vol_annual:.1%}", f"{r.vol_annual:.1%}")
        self._without.set_value("mean", f"{without.mean:+.1%}", f"{r.mean:+.1%}")
        self._without.set_value("kelly", f"{without.kelly:+.1f}×", f"{r.kelly:+.1f}×")
        self._without.set_value("var", _money(without.var_historical[0.95]),
                                _money(r.var_historical[0.95]))
        self._without.set_value("es", _money(without.es_historical[0.99]),
                                _money(r.es_historical[0.99]))

        def top(report) -> str:
            i = int(np.argmax(report.risk_shares))
            return f"{report.symbols[i]} {report.risk_shares[i]:.0%}"
        self._without.set_value("top", top(without), top(r))

    def _render_notes(self, view: PortfolioView, fallback: bool) -> None:
        warnings = list(view.left_out)
        if view.source == SYNTHETIC and view.snapshot.source != "Example":
            warnings.insert(0, made_up_warning(self._market.source_names, "your holdings'",
                                               "Prices from"))
        warnings.extend(split_warning(symbol, gaps) for symbol, gaps in view.split_gaps.items())
        if view.snapshot.source == "IBKR":
            warnings.extend(f"Left out by IBKR's read: {note}." for note in self._broker_left_out)
        if view.unmodelled > 0:
            warnings.append(f"{view.unmodelled:.1%} of equity is outside the risk model.")
        offline = None
        if view.offline_reason:
            missed = view.sessions_missed
            offline = (f"{view.source} is offline ({view.offline_reason}), so prices are the "
                       f"stored bars, through {view.report.pnl.index[-1]:%b %d, %Y}"
                       + (", the last completed weekday session." if missed == 0 else
                          f": {missed} weekday session{'s' if missed != 1 else ''} since "
                          "are missing."))
            if missed:
                warnings.append(offline)
        self._warning.set_text(" ".join(warnings))
        self._warning.setVisible(bool(warnings))
        findings = [offline] if offline and not view.sessions_missed else []
        if fallback:
            findings.append("No positions imported yet: this is the example portfolio. Import "
                            "a broker's positions CSV (Fidelity, or symbol,quantity,price).")
        elif view.snapshot.source == "Example":
            findings.append("The example portfolio: $100,000 in a plain stock and ETF mix.")
        if view.basis is PriceBasis.TRADED:
            findings.append("Some prices are traded, not adjusted, so dividends show as drops.")
        if view.options:
            findings.append(f"{view.options} option position{'s' if view.options != 1 else ''}: "
                            "counted by delta in the vol, beta and drawdown, repriced in full "
                            "in the one-day P&L.")
        self._finding.set_text(" ".join(findings))
        self._finding.setVisible(bool(findings))

    # --------------------------------------------------------------- growth
    def _render_growth(self, view: PortfolioView) -> None:
        g = self._growth = view.growth
        if g is None:
            for tile in self._growth_tiles.values():
                tile.set_value("—", hint="")
            self._sleeves.set_rows([])
            self._sleeves.setFixedHeight(36)
            self._what_sleeve.select.set_items(["—"], "—")
            self._what_result.setText("")
            self._growth_card.set_subtitle(view.growth_note)
            return
        tone = "good" if g.growth > g.rate else "critical"
        self._growth_tiles["growth"].set_value(f"{g.growth:+.2%}", tone,
                                               hint="r + mean − ½ var")
        self._growth_tiles["realized"].set_value(
            f"{g.realized:+.2%}", hint=f"{g.realized - g.growth:+.3%} vs growth")
        self._growth_tiles["cagr"].set_value(f"{g.cagr:+.2%}", hint="e^growth − 1")
        self._growth_tiles["drag"].set_value(f"{g.drag:.2%}", hint=f"vol {g.vol:.1%}")
        colors = {ADDS: PALETTE.good, COSTS: PALETTE.critical}
        rows = []
        for s in sorted(g.sleeves, key=lambda s: -s.contribution):
            sized = math.isfinite(s.c_mv)
            rows.append([
                s.name,
                f"{s.value_share:.1%}",
                f"{s.contribution * 1e4:+,.0f} bp",
                (s.verdict, colors.get(s.verdict, PALETTE.warning) if s.significant
                 else PALETTE.muted),
                _estimate(s.c_mv, s.c_mv_error).lstrip("+") + "×" if sized
                else ("—", PALETTE.muted),
                (_estimate(s.c_star, s.c_star_error, "{:+.1f}") + "×", PALETTE.muted) if sized
                else ("—", PALETTE.muted),
            ])
        self._sleeve_names = [s.name for s in sorted(g.sleeves, key=lambda s: -s.contribution)]
        self._sleeves.set_rows(rows)
        self._sleeves.setFixedHeight(36 + len(rows) * _ROW)
        chosen = self._what_sleeve.current()
        self._what_sleeve.select.set_items(
            self._sleeve_names, chosen if chosen in self._sleeve_names else self._sleeve_names[0])
        self._growth_card.set_subtitle(
            f"Today's holdings replayed over {g.observations:,} days, options repriced in full · "
            "contribution: each sleeve's share of growth above the rate, in basis points a "
            "year · verdict grey when within 1.96 errors · min-variance size: the scale of the "
            "sleeve that makes the portfolio's risk smallest · growth-optimal: noisy, read the "
            "error first · sizes are multiples of today's")
        self._render_what_if()

    def _on_sleeve_row(self, row: int) -> None:
        if self._growth is not None and 0 <= row < len(self._sleeve_names):
            self._what_sleeve.select.set_current(self._sleeve_names[row])

    def _render_what_if(self) -> None:
        g = self._growth
        name = self._what_sleeve.current()
        if g is None or name not in g.excess.columns:
            self._what_result.setText("")
            return
        try:
            scale = self._what_scale.number(minimum=0.0)
        except ValueError as exc:
            self._what_result.setText(str(exc))
            return
        growth, vol = what_if(g, name, scale)
        self._what_result.setText(
            f"{name} at {scale:g}× today's size: growth {growth * 100:+.2f} points a year, "
            f"vol {vol * 100:+.2f} points (within the replay; nothing is traded)")

    def _render_book(self, view: PortfolioView) -> None:
        book = view.book
        self._book_card.setVisible(book is not None)
        if book is None:
            return
        e = view.equity
        t = self._book_tiles
        t["delta"].set_value(_money(book.delta), hint=f"{book.delta / e:+.1%} of equity")
        t["gamma"].set_value(_money(book.gamma_move), hint="from gamma alone")
        t["vega"].set_value(_money(book.vega), hint="per vol point")
        t["theta"].set_value(_money(book.theta), "critical" if book.theta < 0 else "good",
                             hint="per calendar day")
        t["carry"].set_value(f"{book.carry / e:+.2%}", "critical" if book.carry < 0 else "good",
                             hint=f"{_money(book.carry)} a year, of equity")
        self._book_card.set_subtitle(
            f"{book.contracts} option position{'s' if book.contracts != 1 else ''} · greeks at "
            "each underlying's realized vol (no smile), the page's rate, today's spot")

    # ---------------------------------------------------------- regressions
    def _render_regressions(self, view: PortfolioView) -> None:
        reg = self._regressions = view.regressions
        if reg is None:
            self._regression_keys = []
            self._regress_table.set_rows([])
            self._regress_table.setFixedHeight(36)
            self._exposure_caption.setVisible(False)
            self._exposure_table.setVisible(False)
            self._links.set_rows([])
            self._links.setFixedHeight(36)
            for card in (self._regress_card, self._rolling_card, self._links_card):
                card.set_subtitle(view.regression_note)
            self._rolling_empty.set_text("No rolling β", view.regression_note)
            self._rolling_stack.setCurrentWidget(self._rolling_empty)
            return
        self._regression_keys = list(reg.fits)
        columns = [("Holding", "left"), ("α a year", "right"), (f"β {reg.benchmark}", "right"),
                   ("R²", "right"), ("Residual vol", "right")]
        if columns != self._regression_columns:
            self._regress_table.set_columns(columns)
            self._regression_columns = columns
        exposures = [("Holding", "left"), *((f"β {f}", "right") for f in reg.factors),
                     *((("Lag β", "right"),) if reg.dimson_lags else ())]
        if exposures != self._exposure_columns:
            self._exposure_table.set_columns(exposures)
            self._exposure_columns = exposures
        rows, others = [], []
        for key in self._regression_keys:
            fit = reg.fits[key]
            alpha, alpha_se = fit.alpha_annual, fit.alpha_error_annual()
            beta, beta_se = reg.beta(key)
            lag = reg.lag_beta(key)
            noise = abs(alpha) <= Z95 * alpha_se
            name = (key, PALETTE.text if key == PORTFOLIO_ROW else PALETTE.text_secondary)
            rows.append([
                name,
                (_estimate(alpha, alpha_se, "{:+.1%}"), PALETTE.muted if noise else PALETTE.text),
                _estimate(beta, beta_se),
                ("—", PALETTE.muted) if not math.isfinite(fit.r2) else f"{fit.r2:.0%}",
                f"{fit.residual_vol_annual:.1%}",
            ])
            others.append([
                name,
                *(_estimate(*reg.factor_beta(key, f)) for f in reg.factors),
                *(() if lag is None else ((
                    _estimate(*lag),
                    PALETTE.warning if abs(lag[0]) > Z95 * lag[1] else PALETTE.muted),)),
            ])
        self._regress_table.set_rows(rows)
        self._regress_table.setFixedHeight(36 + len(rows) * _ROW)
        has_others = len(exposures) > 1
        self._exposure_caption.setVisible(has_others)
        self._exposure_table.setVisible(has_others)
        if has_others:
            self._exposure_table.set_rows(others)
            self._exposure_table.setFixedHeight(36 + len(others) * _ROW)
        any_fit = reg.fits[PORTFOLIO_ROW]
        on = " + ".join((reg.benchmark, *reg.factors))
        self._regress_card.set_subtitle(
            f"Daily excess returns on {on} · {any_fit.observations:,} days · "
            f"Newey–West errors ({any_fit.lags} lags) · grey α: within 1.96 errors of zero"
            + (" · each β holds the other factors fixed" if reg.factors else "")
            + (" · β is the Dimson sum, today's and yesterday's; amber lag β below: the "
               "price trails the market" if reg.dimson_lags else "")
            + " · click a row to chart its rolling β"
            + (f" · {view.regression_note}" if view.regression_note else ""))
        if self._rolling_key not in reg.fits:
            self._rolling_key = PORTFOLIO_ROW
        self._render_rolling()
        self._render_links(view)

    def _on_regression_row(self, row: int) -> None:
        if self._regressions is not None and 0 <= row < len(self._regression_keys):
            self._rolling_key = self._regression_keys[row]
            self._render_rolling()

    def _render_rolling(self) -> None:
        reg = self._regressions
        frame = reg.rolling.get(self._rolling_key) if reg is not None else None
        if frame is None or frame.empty:
            self._rolling_empty.set_text(
                "No rolling β", f"A rolling β needs {reg.window} days of returns; this "
                "lookback has fewer." if reg is not None else "")
            self._rolling_stack.setCurrentWidget(self._rolling_empty)
            return
        beta, se = frame["beta"].to_numpy(), frame["se"].to_numpy()
        panel = Panel(f"β to {reg.benchmark}",
                      [Series("β", beta, PALETTE.series, 1.8, fmt="{:.2f}")], axis="price",
                      zero_line=True,
                      bands=[Band("95%", beta - Z95 * se, beta + Z95 * se, PALETTE.series,
                                  fmt="{:.2f}")])
        self._rolling.set_panels(frame.index, [panel])
        self._rolling_stack.setCurrentWidget(self._rolling)
        self._rolling_card.set_subtitle(
            f"{self._rolling_key} · each point uses the {reg.window} days ending that day, "
            "so only what was known then · band ±1.96 Newey–West errors · hover for values")

    def _render_links(self, view: PortfolioView) -> None:
        reg, report = view.regressions, view.report
        symbols = list(reg.correlation.columns)
        sd = np.sqrt(np.diag(report.covariance))
        raw = report.covariance / np.outer(sd, sd)
        pairs = []
        for i in range(len(symbols)):
            for j in range(i + 1, len(symbols)):
                rho = float(reg.correlation.iat[i, j])
                pairs.append((symbols[i], symbols[j], rho, float(reg.lower.iat[i, j]),
                              float(reg.upper.iat[i, j]), float(raw[i, j])))
        pairs.sort(key=lambda p: -abs(p[2]) if math.isfinite(p[2]) else 0.0)
        rows = []
        for a, b, rho, low, high, plain in pairs:
            if not math.isfinite(rho):
                rows.append([f"{a} · {b}", ("—", PALETTE.muted), ("—", PALETTE.muted),
                             f"{plain:+.2f}"])
                continue
            linked = low > 0 or high < 0
            rows.append([f"{a} · {b}", (f"{rho:+.2f}", PALETTE.warning if linked else PALETTE.text),
                         f"{low:+.2f} to {high:+.2f}", f"{plain:+.2f}"])
        self._links.set_rows(rows)
        self._links.setFixedHeight(36 + max(min(len(rows), _LINK_ROWS), 1) * _ROW)
        self._links_card.set_subtitle(
            "Correlation of what's left after the factors: amber where its 95% range excludes "
            "zero, so the two aren't orthogonal (Fisher z, approximate when volatility "
            "clusters) · raw ρ before the benchmark is taken out"
            if rows else "One holding in the model: no pairs to compare.")
