r"""Ratio (GR): one stored price against another (GR1).

**Status: approved 2026-11-30 and built (milestone GR1, D125).** The
choice made in review is marked **Review:**, kept as proposed. What
building added is in "As built", at the end.

Godel's GR, rebuilt on the local store and on R1. The math is
``models/ratio.py``. The page only chooses inputs and draws
``services/ratio``'s one result. Ctrl+K finds it as "Ratio", and as GR
(``app.PAGE_ALIASES``). In the sidebar it sits after "Regression".

The cards
---------
They sit on the D56 grid, each with a stable name and a default place.

**The main column:**
- **Prices:** both legs rebased to 100, on one axis.
- **The ratio:** A per B, on a log scale, with its causal mean and its ±1σ
  and ±2σ bands.
- **Where it is now:** z, its rank in the window, and the random-walk
  line ("a random walk crosses ±2σ on about 16% of days at W = 120").
  - Also a line: far from its recent average isn't a forecast that it
    comes back.
- **The ratio's volatility:** rolling, annualized, with the full window's
  daily and weekly figures beside it. The decomposition line reads "ratio
  vol X%; β-hedged residual vol Y%; forcing β = 1 costs Z".
- **Rolling correlation,** with its Fisher band.
- **Regression:**
  - A on B in logs: β with its Newey–West and classical errors, R² and T;
    its shifts, if the closes differ; and the scatter;
  - **"Open in Regression"**, which carries the pair over: the Regression
    page gets A as its target and B as its regressor.

**The side panel:**
- **Inputs:**
  - Buy (A, the numerator) and Sell (B, the denominator), from the stored
    prices;
  - the window (6M, 1Y, 2Y, 5Y, All), and the frequency (Daily, Weekly,
    Monthly);
  - W (20, 60, 120, 250);
  - the Prices basis (Adjusted).
  - The fit reruns on every change, and a token drops superseded
    results.
- **Data:** each leg's source, basis and dates; the calendar, with
  nothing filled; the closes.

The chart addition
------------------
``StackedTimeSeries`` panels have no log scale. A ``Panel`` gains
``log_scale``:
- the panel plots the logs of its series and bands;
- its axis ticks and the hover readout show the values themselves (1.25,
  not 0.223).

Plotting the transformed values directly also avoids pyqtgraph's
log-mode traps (``.claude/rules/gui.md``: ``PlotCurveItem`` ignores it).

**Review (A), approved:** no Sync history card on this page. The Regression page has
one, and the data line here points to it when a leg is short. The
alternative is the same card here too. I'd keep one place to fetch from
until a third page wants it.

The tests
---------
On a temporary store, offscreen:
- the page fits two synthetic legs, and every card shows the service's
  numbers;
- swapping Buy and Sell inverts the ratio;
- W and the frequency rerun the fit, and a superseded result is dropped;
- "Open in Regression" shows that page with the pair selected;
- Ctrl+K finds the page as Ratio and GR;
- it fits within 1,280 px, with each card at least its minimum height;
- the log panel's axis labels show ratio values.

**Done when** the suite passes, and a headless render of QQQ against SPY
looks right on a scratch copy of the store.

As built (2026-11-30)
---------------------
- **Review (A), approved:** no Sync history card here. The data line
  points to the Regression page's.
- **The chart addition** is ``Panel(log_scale=True)``. Its axis kind,
  ``"ln"``, labels ticks with :math:`e^v`. The readout shows the raw
  values, because only the drawing takes logs.
- **"Open in Regression"** calls the shell's ``navigate`` and the
  Regression page's new ``select_pair``. That fits A on B alone, with
  automatic shifts.
- **W's caption is "Band window W".** The longer one was clipped in the
  side panel.
- **Checked on a scratch copy of the store:** QQQ against SPY.
  - Every card rendered, with the ratio on its log axis inside its bands.
  - The window's minimum width was 1,166 px.
  - The volatility card's β* equalled the regression card's log β to three
    places, as section 3's identity says it should.
  - The numbers stay out of this repository: they're derived from
    Massive's data.
- **At a 1,280 px window,** the side panel falls between the main cards,
  as on every side-panel page (the grid's rule, D56).
- **Tests:** five in ``tests/test_gui_smoke.py``:
  - every card;
  - swapping the legs inverts the ratio, and W and the frequency rerun
    it;
  - a superseded result is dropped;
  - "Open in Regression";
  - Ctrl+K as GR, and the log axis's labels.

GR2: the new card
-----------------
**Approved 2026-12-01 and built (milestone GR2, D126).** One card,
"Spread and cointegration", in the main column after Rolling correlation:
- **The chart:** the spread in hindsight, :math:`\ln A - \beta\ln B -
  \mu`, with its ±1σ and ±2σ, titled "in hindsight: β and μ from the
  whole window".
- **A table:**
  - **β:** the cointegrating β beside the regression card's return β;
  - **the tests:** Engle–Granger's t for A on B and for B on A, each with
    the lag AIC chose and the 1%, 5% and 10% critical values, and a
    verdict ("cointegrated at 5%" or "no evidence of cointegration");
  - **each leg's own ADF;**
  - **the half-life** with its error, "short in small samples";
  - **today's causal z.**
- **Two lines under it:**
  - two years is a short span, so a "no" is weak evidence;
  - context, not a rule: the page proposes no trade.

- **As built:** the card is the design's.
  - **One addition:** when Engle–Granger finds no cointegration at 5%, the
    half-life's reading says it isn't a reversion speed. The first render,
    QQQ against SPY on a scratch store, showed a 24-day half-life beside
    "no evidence of cointegration".
  - **A test** in ``tests/test_gui_smoke.py`` checks the card's values
    and that reading.
"""

from __future__ import annotations

import logging
import math

import numpy as np
from PySide6.QtWidgets import QStackedWidget

from quant_hub.data.return_distribution import Frequency
from quant_hub.gui.charts import (
    Band,
    Curve,
    CurveChart,
    Panel,
    Series,
    StackedTimeSeries,
    link_time,
)
from quant_hub.gui.components import (
    Card,
    CardGrid,
    EmptyState,
    MenuButton,
    MetricTile,
    Note,
    PageHeader,
    SelectField,
    StatTable,
    button,
    form_grid,
    metric_row,
)
from quant_hub.gui.pages.base import (
    PRICE_BASES,
    ScrollPage,
    Shell,
    basis_field,
    saved_grid,
)
from quant_hub.gui.theme import PALETTE, SIDE_PANEL_WIDTH, SPACE_L, SPACE_M
from quant_hub.models.ratio import BAND_WINDOW, BAND_WINDOWS
from quant_hub.models.regression import CLASSICAL
from quant_hub.services.ratio import RatioRequest, RatioResult, RatioService
from quant_hub.services.regression import WINDOWS, SeriesChoice
from quant_hub.storage.state_store import ViewStateStore
from quant_hub.tasks import TaskRunner

_logger = logging.getLogger(__name__)

_STATE_KEY = "ratio"
_INNER = SIDE_PANEL_WIDTH - 2 * SPACE_L - 6
_FULL = _INNER
_HALF = (_INNER - SPACE_M) // 2
FREQUENCIES = {"Daily": Frequency.DAY, "Weekly": Frequency.WEEK, "Monthly": Frequency.MONTH}
_ADJECTIVE = {Frequency.DAY: "daily", Frequency.WEEK: "weekly", Frequency.MONTH: "monthly"}
_PERIOD = {Frequency.DAY: "day", Frequency.WEEK: "week", Frequency.MONTH: "month"}

_VOLATILITY = (("Over the window", (("vol", "The ratio, annualized"), ("weekly", "The ratio, weekly"),
                                    ("residual", "β-hedged residual"),
                                    ("cost", "Forcing β = 1 adds"), ("beta", "β* (log returns)"))),)
_REGRESSION = (("A on B, log returns", (("beta", "β, Newey–West"), ("classical", "Classical SE"),
                                         ("r2", "R²"), ("obs", "Observations T"),
                                         ("shifts", "Leads and lags"))),)
_COINTEGRATION = (
    ("Two betas", (("beta", "Cointegrating β, levels"),
                   ("return_beta", "Return β, the regression card's"))),
    ("Engle–Granger", (("ab", "A on B"), ("ba", "B on A"),
                       ("crit", "Critical values, 1% · 5% · 10%"))),
    ("Each leg alone", (("leg_a", "ADF, A"), ("leg_b", "ADF, B"))),
    ("The spread", (("half", "Half-life"), ("z", "Causal z now"))),
)


def stored_key(choices: dict[str, SeriesChoice], symbol: str) -> str | None:
    """The picker key of ``symbol``'s stored daily bars (its newest
    source's, D194), or None when none are stored (Description's peers, X). A
    picker key comes back as it is (Ctrl+K's outside series, D176)."""
    if symbol in choices:
        return symbol
    return next((key for key, c in choices.items()
                 if c.kind == "bars" and c.name.upper() == symbol.upper()), None)


class RatioPage(ScrollPage):
    def __init__(self, shell: Shell, service: RatioService, tasks: TaskRunner,
                 state_store: ViewStateStore) -> None:
        super().__init__()
        self._shell = shell
        self._service = service
        self._tasks = tasks
        self._state_store = state_store
        saved = state_store.load(_STATE_KEY)
        self._saved = saved
        self._choices: dict[str, SeriesChoice] = {}
        self._listed = False
        self._result: RatioResult | None = None
        self._token = 0
        self._pending_pair: tuple[str, str] | None = None

        self._header = PageHeader("Ratio", "GR: one stored price against another: the ratio, "
                                           "its bands, its volatility and their correlation")
        self.body.addWidget(self._header)
        grid = CardGrid()
        grid.add_column([("prices", self._build_prices(), 8),
                         ("ratio", self._build_ratio(), 10),
                         ("now", self._build_now(), None),
                         ("volatility", self._build_volatility(), 9),
                         ("correlation", self._build_correlation(), 8),
                         ("spread", self._build_spread(), 9),
                         ("regression", self._build_regression(), None)], x=0, w=9)
        grid.add_column([("inputs", self._build_inputs(saved), None),
                         ("data", self._build_data(), None)],
                        x=9, w=3, min_width=SIDE_PANEL_WIDTH)
        link_time(self._prices, self._ratio, self._vol, self._corr, self._spread)
        self._grid = saved_grid(grid, state_store, f"{_STATE_KEY}.cards")
        self.body.addWidget(grid, 1)

    # ------------------------------------------------------------- building
    def _build_prices(self) -> Card:
        self._prices_card = Card("Prices", "Both legs rebased to 100 at the window's first "
                                           "common date, on one axis")
        self._prices = StackedTimeSeries()
        self._prices.setMinimumHeight(200)
        self._prices_card.body.addWidget(self._prices, 1)
        return self._prices_card

    def _build_ratio(self) -> Card:
        self._ratio_card = Card("The ratio", "")
        self._ratio_stack = QStackedWidget()
        self._ratio = StackedTimeSeries()
        self._ratio_empty = EmptyState("mdi6.scale-balance", "No ratio yet",
                                       "Pick two stored prices on the right.")
        for widget in (self._ratio, self._ratio_empty):
            self._ratio_stack.addWidget(widget)
        self._ratio_stack.setCurrentWidget(self._ratio_empty)
        self._ratio_stack.setMinimumHeight(260)
        self._ratio_card.body.addWidget(self._ratio_stack, 1)
        return self._ratio_card

    def _build_now(self) -> Card:
        card = Card("Where it is now", "Against the W periods before today, which it isn't "
                                       "part of")
        self._now_ratio = MetricTile("Ratio")
        self._now_z = MetricTile("z")
        self._now_rank = MetricTile("Rank in the window")
        self._now_walk = MetricTile("A random walk")
        card.body.addLayout(metric_row([self._now_ratio, self._now_z, self._now_rank,
                                        self._now_walk]))
        self._now_note = Note("ph.info", "info", reading=True)
        self._now_note.set_text("Far from its recent average isn't a forecast that it comes "
                                "back: the bands describe, they don't test.")
        card.body.addWidget(self._now_note)
        return card

    def _build_volatility(self) -> Card:
        self._vol_card = Card("The ratio's volatility", "")
        self._vol = StackedTimeSeries()
        self._vol.setMinimumHeight(160)
        self._vol_stats = StatTable(_VOLATILITY, value_header="")
        self._vol_card.body.addWidget(self._vol, 1)
        self._vol_card.body.addWidget(self._vol_stats)
        return self._vol_card

    def _build_correlation(self) -> Card:
        self._corr_card = Card("Rolling correlation", "")
        self._corr = StackedTimeSeries()
        self._corr.setMinimumHeight(180)
        self._corr_card.body.addWidget(self._corr, 1)
        return self._corr_card

    def _build_spread(self) -> Card:
        self._spread_card = Card("Spread and cointegration", "")
        self._spread = StackedTimeSeries()
        self._spread.setMinimumHeight(180)
        self._coint_stats = StatTable(_COINTEGRATION, value_header="RESULT",
                                      truth_header="READING")
        self._coint_stats.show_truth(True)
        self._spread_reason = Note("ph.info", "info")
        self._spread_reason.setVisible(False)
        caveat = Note("ph.info", "info", reading=True)
        caveat.set_text("Two years is a short span, so a “no” is weak evidence. Context, not "
                        "a rule: the page proposes no trade.")
        self._spread_card.body.addWidget(self._spread, 1)
        self._spread_card.body.addWidget(self._spread_reason)
        self._spread_card.body.addWidget(self._coint_stats)
        self._spread_card.body.addWidget(caveat)
        return self._spread_card

    def _build_regression(self) -> Card:
        self._reg_card = Card("Regression", "A on B in log returns: R1's fit, as the Regression "
                                            "page computes it")
        self._reg_card.add_action(button("Open in Regression", "ghost", "ph.arrow-square-out",
                                         on_click=self.open_in_regression))
        self._reg_stats = StatTable(_REGRESSION, value_header="")
        self._reg_note = Note("ph.info", "info")
        self._reg_note.setVisible(False)
        self._scatter = CurveChart(x_axis="percent", y_axis="percent", x_name="B",
                                   x_fmt="{:+.2%}")
        self._scatter.setMinimumHeight(220)
        self._reg_card.body.addWidget(self._reg_stats)
        self._reg_card.body.addWidget(self._reg_note)
        self._reg_card.body.addWidget(self._scatter, 1)
        return self._reg_card

    def _build_inputs(self, saved: dict) -> Card:
        card = Card("Inputs", "Stored prices · not live")
        card.add_action(MenuButton([("Swap Buy and Sell", self.swap),
                                    ("Refresh series", self.refresh)]))
        self._buy = SelectField("Buy (A, the numerator)", [], None, _FULL)
        self._sell = SelectField("Sell (B, the denominator)", [], None, _FULL)
        self._window = SelectField("Window", list(WINDOWS), saved.get("window", "2Y"), _HALF)
        self._frequency = SelectField("Changes of", list(FREQUENCIES),
                                      saved.get("frequency", "Daily"), _HALF)
        self._band_window = SelectField("Band window W",
                                        [str(w) for w in BAND_WINDOWS],
                                        saved.get("band_window", str(BAND_WINDOW)), _HALF)
        self._basis = basis_field(saved, _HALF)
        card.body.addWidget(self._buy)
        card.body.addWidget(self._sell)
        card.body.addLayout(form_grid([self._window, self._frequency, self._band_window,
                                       self._basis], 2))
        for field in (self._buy, self._sell, self._window, self._frequency, self._band_window,
                      self._basis):
            field.select.current_changed.connect(lambda _v: self._run())
        return card

    def _build_data(self) -> Card:
        card = Card("Data", "What the numbers are computed from")
        self._data_note = Note("ph.info", "info", width=SIDE_PANEL_WIDTH - 2 * SPACE_L)
        self._data_note.set_text("No ratio yet.")
        card.body.addWidget(self._data_note)
        return card

    # ------------------------------------------------------------ lifecycle
    def on_show(self) -> None:
        if not self._listed:
            self.refresh()

    def on_hide(self) -> None:
        self._state_store.save(_STATE_KEY, {
            "buy": self._buy.current(), "sell": self._sell.current(),
            "window": self._window.current(), "frequency": self._frequency.current(),
            "band_window": self._band_window.current(), "basis": self._basis.current(),
        })

    def refresh(self) -> None:
        """Re-read the stored prices, then analyze."""
        self._tasks.submit(self._service.choices, on_done=self._on_choices,
                           on_error=self._on_error)

    def swap(self) -> None:
        """Public: exchange Buy and Sell, which inverts the ratio."""
        buy, sell = self._buy.current(), self._sell.current()
        keys = list(self._choices)
        self._buy.select.set_items(keys, sell)
        self._sell.select.set_items(keys, buy)
        self._run()

    def select_pair(self, numerator: str, denominator: str) -> None:
        """Public: ``numerator`` over ``denominator``, by ticker, each its
        stored daily bars (Description's peers, X, D171). Applied as soon as
        the stored series are listed, and listed again each time: bars may
        have been synced since."""
        self._pending_pair = (numerator, denominator)
        if self._listed:                     # else the first listing is under way
            self.refresh()

    def _apply_pair(self) -> None:
        numerator, denominator = self._pending_pair
        self._pending_pair = None
        found = [stored_key(self._choices, s) for s in (numerator, denominator)]
        missing = [s for s, key in zip((numerator, denominator), found) if key is None]
        if missing:
            self._header.set_status(f"{missing[0]} isn't stored: sync its daily bars on the "
                                    "Regression page", error=True)
            return
        keys = list(self._choices)
        self._buy.select.set_items(keys, found[0])
        self._sell.select.set_items(keys, found[1])
        self._run()

    def open_in_regression(self) -> None:
        """Show the Regression page with A as its target and B as its regressor."""
        if self._result is None:
            return
        page = self._shell.navigate("Regression")
        page.select_pair(self._result.request.numerator, self._result.request.denominator)

    # ---------------------------------------------------------------- series
    def _on_choices(self, choices: list[SeriesChoice]) -> None:
        first = not self._listed
        self._listed = True
        self._choices = {c.key: c for c in choices}
        keys = list(self._choices)
        if len(keys) < 2:
            self._show_empty("Two stored prices needed",
                             "Sync daily bars on the Regression page (Massive or IBKR).")
            return
        sell = (self._saved.get("sell") if first else None) or self._sell.current()
        if sell not in keys:
            spy = [k for k in keys if k.split(" · ")[0] == "SPY"]
            sell = spy[0] if spy else keys[1]
        buy = (self._saved.get("buy") if first else None) or self._buy.current()
        if buy not in keys or buy == sell:
            buy = next(k for k in keys if k != sell)
        self._buy.select.set_items(keys, buy)
        self._sell.select.set_items(keys, sell)
        if self._pending_pair is not None:
            self._apply_pair()
            return
        self._run()

    # ------------------------------------------------------------------- run
    def request(self) -> RatioRequest:
        return RatioRequest(self._buy.current(), self._sell.current(), self._window.current(),
                            FREQUENCIES[self._frequency.current()],
                            int(self._band_window.current()), PRICE_BASES[self._basis.current()])

    def _run(self) -> None:
        if not self._choices or self._buy.current() not in self._choices:
            return
        request = self.request()
        self._token += 1
        token = self._token
        self._header.set_status(f"Comparing {request.numerator} with {request.denominator}…")
        self._tasks.submit(lambda: self._service.run(request),
                           on_done=lambda result: self._on_done(token, result),
                           on_error=lambda exc: self._on_failed(token, exc))

    def _on_done(self, token: int, result: RatioResult) -> None:
        if token != self._token:
            return   # superseded by a newer choice
        self._result = result
        a = result.analysis
        self._header.set_status(
            f"{len(a.ratio):,} {_ADJECTIVE[result.request.frequency]} closes · "
            f"{a.ratio.index[0]:%b %d, %Y} – {a.ratio.index[-1]:%b %d, %Y} · W = {a.window}")
        self._render_prices(result)
        self._render_ratio(result)
        self._render_now(result)
        self._render_volatility(result)
        self._render_correlation(result)
        self._render_spread(result)
        self._render_regression(result)
        self._render_data(result)

    def _on_failed(self, token: int, exc: Exception) -> None:
        if token != self._token:
            return
        self._show_empty("Couldn't compare them", str(exc))
        self._header.set_status(str(exc), error=True)
        _logger.info("ratio refused: %s", exc)

    def _on_error(self, exc: Exception) -> None:
        self._show_empty("Couldn't read the local store", str(exc))
        self._header.set_status(str(exc), error=True)

    def _show_empty(self, title: str, body: str) -> None:
        self._result = None
        self._ratio_empty.set_text(title, body)
        self._ratio_stack.setCurrentWidget(self._ratio_empty)
        for chart in (self._prices, self._vol, self._corr, self._spread):
            chart.clear()
        self._coint_stats.clear()
        self._scatter.clear()
        self._vol_stats.clear()
        self._reg_stats.clear()
        for tile in (self._now_ratio, self._now_z, self._now_rank, self._now_walk):
            tile.set_value("—", hint="")
        self._data_note.set_text(body)

    # ---------------------------------------------------------------- render
    def _render_prices(self, r: RatioResult) -> None:
        a = r.analysis
        legs = a.rebased
        self._prices.set_panels(legs.index, [Panel("Rebased to 100", [
            Series(a.names[0], legs.iloc[:, 0].to_numpy(), PALETTE.series, 1.6),
            Series(a.names[1], legs.iloc[:, 1].to_numpy(), PALETTE.series_2, 1.6),
        ], references=[("100", 100.0)])])

    def _render_ratio(self, r: RatioResult) -> None:
        a = r.analysis
        b = a.bands
        ratio = a.ratio.loc[b.index].to_numpy()
        fmt = "{:,.4g}"
        self._ratio.set_panels(b.index, [Panel(
            f"{a.names[0]} / {a.names[1]}: units of {a.names[1]} one {a.names[0]} buys, "
            "log scale", [
                Series("Ratio", ratio, PALETTE.series, 1.6, fmt=fmt),
                Series(f"Mean of the last {a.window}", b["center"].to_numpy(),
                       PALETTE.text_secondary, 1.2, dashed=True, fmt=fmt)],
            bands=[Band("±2σ", b["lower2"].to_numpy(), b["upper2"].to_numpy(),
                        PALETTE.series_light, fmt=fmt),
                   Band("±1σ", b["lower1"].to_numpy(), b["upper1"].to_numpy(),
                        PALETTE.series_light, fmt=fmt)],
            log_scale=True)])
        self._ratio_stack.setCurrentWidget(self._ratio)
        self._ratio_card.set_subtitle(
            f"From {b.index[0]:%b %d, %Y}: each date's bands come from the {a.window} "
            f"{_PERIOD[r.request.frequency]}s before it, never itself")

    def _render_now(self, r: RatioResult) -> None:
        a = r.analysis
        self._now_ratio.set_value(f"{a.ratio.iloc[-1]:,.4g}",
                                  hint=f"{a.names[1]} per {a.names[0]} · "
                                       f"{a.ratio.index[-1]:%b %d, %Y}")
        tone = "critical" if abs(a.z_now) > 2 else ""
        self._now_z.set_value(f"{a.z_now:+.2f}σ", tone, hint=f"against the last {a.window}")
        self._now_rank.set_value(f"{a.rank_now:.0%}", hint="of the window's levels below today's")
        self._now_walk.set_value(f"{a.random_walk_rate:.0%}",
                                 hint="of days beyond ±2σ, with no mean reversion at all")

    def _render_volatility(self, r: RatioResult) -> None:
        a, d = r.analysis, r.analysis.decomposition
        p = a.periods_per_year
        self._vol.set_panels(a.volatility.index, [Panel(
            f"The ratio's volatility, the last {a.window} changes, annualized",
            [Series("Volatility", a.volatility.to_numpy(), PALETTE.series, 1.6, fmt="{:.1%}")],
            axis="percent")])
        s = self._vol_stats
        s.set_value("vol", f"{a.volatility_window:.1%}", truth="")
        s.set_value("weekly", "—" if r.weekly_volatility is None else f"{r.weekly_volatility:.1%}")
        s.set_value("residual", f"{d.annual_vol(d.residual_var, p):.1%}")
        share = d.cost / d.ratio_var if d.ratio_var > 0 else math.nan
        s.set_value("cost", f"{share:.1%} of its variance")
        s.set_value("beta", f"{d.beta:.3f}")
        shifted = bool(r.regression and r.regression.fit.shifts.get(r.request.denominator))
        closes = (" · their closes differ, which inflates the daily figure: the weekly one "
                  "is the honest one") if shifted else ""
        self._vol_card.set_subtitle(
            f"Tracking error of {a.names[0]} against {a.names[1]}, one dollar of each. "
            f"Ratio variance = residual + (1 − β*)²σ²_B, exactly{closes}")

    def _render_correlation(self, r: RatioResult) -> None:
        a = r.analysis
        c = a.correlation
        self._corr.set_panels(c.index, [Panel(
            f"Pearson's r, the last {a.window} changes",
            [Series("r", c["r"].to_numpy(), PALETTE.series, 1.6, fmt="{:+.2f}")],
            bands=[Band("95%", c["lower"].to_numpy(), c["upper"].to_numpy(), PALETTE.series,
                        fmt="{:+.2f}")],
            zero_line=True)])
        self._corr_card.set_subtitle("With Fisher's 95% band, approximate when volatility "
                                     "clusters · asynchronous closes pull r toward zero (Epps)")

    def _render_spread(self, r: RatioResult) -> None:
        c = r.cointegration
        a, b = r.analysis.names
        self._spread_card.set_subtitle(f"{a} against {b}: is there a long-run relation "
                                       "the pair returns to?")
        if c is None:
            self._spread.clear()
            self._coint_stats.clear()
            self._spread_reason.set_text(r.cointegration_note)
            self._spread_reason.setVisible(True)
            return
        self._spread_reason.setVisible(False)
        e, sd, eg = c.a_on_b.residuals, c.spread_sd, c.a_on_b
        flat = np.ones(len(e))
        self._spread.set_panels(e.index, [Panel(
            f"ln {a} − {eg.beta:.3f}·ln {b} − {eg.mu:.3f}, in hindsight: β and μ from the "
            "whole window",
            [Series("Spread", e.to_numpy(), PALETTE.series, 1.4, fmt="{:+.3f}")],
            bands=[Band("±2σ", -2 * sd * flat, 2 * sd * flat, PALETTE.series_light,
                        fmt="{:+.3f}"),
                   Band("±1σ", -sd * flat, sd * flat, PALETTE.series_light, fmt="{:+.3f}")],
            zero_line=True)])
        s = self._coint_stats
        s.set_value("beta", f"{eg.beta:.3f}", "the long-run relation, if there is one")
        if r.regression is not None:
            s.set_value("return_beta", f"{r.regression.fit.sum(r.request.denominator)[0]:.3f}",
                        "the one-period hedge ratio, log returns")
        else:
            s.set_value("return_beta", "—", r.regression_note)
        for key, test in (("ab", c.a_on_b.test), ("ba", c.b_on_a.test)):
            level = test.strongest
            s.set_value(key, f"{test.statistic:+.2f} · {test.lags} lags",
                        f"cointegrated at {level:.0%}" if level is not None else
                        "no evidence of cointegration")
        crit = eg.test.critical
        s.set_value("crit", f"{crit[0.01]:.2f} · {crit[0.05]:.2f} · {crit[0.10]:.2f}",
                    f"MacKinnon (2010), T = {eg.test.observations:,}")
        for key, test in (("leg_a", c.leg_a), ("leg_b", c.leg_b)):
            s.set_value(key, f"{test.statistic:+.2f}",
                        "unit root not rejected, as cointegration presumes"
                        if not test.rejects() else
                        "no unit root at 5%: cointegration presumes one")
        period = _PERIOD[r.request.frequency]
        if eg.half_life is None:
            s.set_value("half", "—", "no reversion in the sample")
        else:
            s.set_value("half", f"{eg.half_life:.1f} ± {eg.half_life_se:.1f} {period}s",
                        "short in small samples, so optimistic" if eg.test.rejects() else
                        "no cointegration found, so not a reversion speed")
        s.set_value("z", f"{c.causal_z_now:+.2f}σ",
                    f"β and μ from the {c.window} {period}s before today")

    def _render_regression(self, r: RatioResult) -> None:
        s = self._reg_stats
        if r.regression is None:
            s.clear()
            self._scatter.clear()
            self._reg_note.set_text(r.regression_note)
            self._reg_note.setVisible(True)
            return
        self._reg_note.setVisible(False)
        fit, name = r.regression.fit, r.request.denominator
        b, se = fit.sum(name)
        s.set_value("beta", f"{b:.3f} ± {se:.3f}")
        s.set_value("classical", f"{fit.fit.total(fit.blocks[name], CLASSICAL)[1]:.3f}")
        s.set_value("r2", f"{fit.fit.r2:.3f}")
        s.set_value("obs", f"{fit.fit.observations:,}")
        s.set_value("shifts", r.regression.shift_reasons.get(name, "—"))
        x, y = r.regression.scatter[name]
        slope = fit.fit.value(name)
        ends = np.array([float(x.min()), float(x.max())])
        self._scatter.set_axes("percent", "percent", name, "{:+.2%}")
        self._scatter.set_curves([
            Curve(f"Fit, slope {slope:.3f}", ends, slope * ends, PALETTE.text_secondary, 1.4,
                  dashed=True, fmt="{:+.2%}"),
            Curve(f"{len(x):,} changes", x, y, PALETTE.series, fmt="{:+.2%}", marker="o",
                  line=False, readout=False),
        ], zero_line=True)

    def _render_data(self, r: RatioResult) -> None:
        a = r.aligned
        lines = [f"{len(a.calendar):,} {_ADJECTIVE[a.frequency]} closes aligned, "
                 f"{a.calendar[0]:%b %d, %Y} – {a.calendar[-1]:%b %d, %Y}; nothing filled."]
        for fact in r.inputs:
            lines.append(f"{fact.key}: {fact.source}, {fact.what}"
                         f"{' (' + fact.note + ')' if fact.note else ''}, stored "
                         f"{fact.first:%b %d, %Y} – {fact.last:%b %d, %Y}.")
        if r.regression is not None:
            lines += [f"{name}: {reason}." for name, reason in r.regression.shift_reasons.items()]
        lines.append("Short history? Sync more on the Regression page.")
        self._data_note.set_text("\n".join(lines))
