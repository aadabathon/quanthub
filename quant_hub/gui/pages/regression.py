r"""Regression (HRA): any stored series on up to four others (R2).

**Status: approved 2026-11-30 and built (milestone R2, D124).** The
choice made in review is marked **Review:**, kept as proposed; the
service's are in ``services/regression.py``. What building added is in
"As built", at the end.

Bloomberg's HRA and Godel's GR regression panel, grown to several
regressors, honest errors and diagnostics. The math is R1's (D120). The
page only chooses inputs and draws ``services/regression``'s one result,
so every card describes the same sample. Ctrl+K finds it as
"Regression", and as HRA or BETA (``app.PAGE_ALIASES``). In the sidebar
it sits after "Return histogram".

The cards
---------
They sit on the D56 grid. Each has a stable name and a default place.

**The main column:**
- **Fit:** a table, one row per regressor.
  - **Each row shows:**
    - the regressor's sum over its shifts, with its Newey–West error, the
      classical error beside it, and t;
    - its shifts and why ("+1, a lead: closes 4.0 h before the target");
    - its VIF.
  - **Below the rows:**
    - α per period and a year, raw, and in excess of cash when a rate is
      set;
    - R², adjusted R², T, Newey–West's L, and the residual sd;
    - the Blume line, labelled a convention, for one price regressor.
- **β by sampling:** daily plain, daily with the shifts, and weekly. Each
  row is β ± its error, with T. The gap between the rows is the
  asynchrony, measured. When the closes match, as for two US ETFs, the
  middle row says "no shift needed".
- **Scatter** (Review C, below).
- **Rolling:** two panels.
  - Each regressor's sum, with its pointwise ±1.96 SE band.
  - R², with a dashed line at the noise level, (p − 1)/(W − 1).
  - The window is 63, 126 or 252 observations.
- **Diagnostics:** a table of verdicts, each with a line on what it means
  and what to do:
  - autocorrelation: the robust Q̃ with Ljung–Box beside it;
  - ARCH-LM;
  - the tails: A-D, JB, and the count beyond 3σ;
  - the halves' z for each regressor;
  - the scaled condition number.

  Beside it, a small chart of each regressor's residual cross-correlations
  at k = −2…+2, with their robust bands. A point outside its band at +1
  means a lead is missing.
- **Influence:** for each regressor, the five days that move its sum most,
  with the sum without each.

**The side panel:**
- **Inputs:**
  - **The target,** then four regressor rows, each a picker with an
    optional "minus" picker for a spread.
  - **Settings:** the window (6M, 1Y, 2Y, 5Y, All), the frequency (Daily,
    Weekly, Monthly), simple or log, and the Prices basis (Adjusted).
  - **Shifts:** Automatic, None, or By hand, with a field of offsets per
    regressor ("+1", "-1, +1").
  - **The rolling window, and the cash rate %.**
  - **The fit reruns on every change,** as HRH does. A token drops any
    result a newer choice has superseded.
- **Sync history** (the service's Review B): the symbols, prefilled from
  the chosen bars and editable to add new ones, the source (IBKR,
  Massive, …), the span (1Y, 2Y, 5Y, 10Y), and a "Sync" button. When it
  finishes, the pickers refresh.
- **Data:** the facts behind the numbers.
  - Each input's source and basis, with any fallback, and its first and
    last date.
  - The calendar: T, its first and last date, the frequency, and whether
    the last period is partial.
  - The closes, and the reason for each shift.
  - Working's caveat, when an input is an average (Shiller's).

The scatter
-----------
With one regressor, it's the target's change against the regressor's,
with the fitted line.

With several, a raw scatter would show the wrong slope: the other
regressors' effects would be mixed in. The added-variable plot shows the
right one.
- **Two residuals:** regress the target on every column but
  :math:`x_j`, giving :math:`\tilde y`; regress :math:`x_j` on the same
  columns, giving :math:`\tilde x_j`.
- **By Frisch–Waugh–Lovell,** :math:`\tilde y` on :math:`\tilde x_j` has
  slope exactly :math:`\hat\beta_j`, and its residuals are the full fit's.
- **So the points show what the coefficient is fitted on,** the other
  regressors taken out, and the line through them is the fit itself.
- **A picker chooses j.** With shifts, the plot is for the regressor's
  own column, offset 0, and the label says its sum adds the shifts.

**Review (C), approved:** the added-variable plot for several regressors, as
written. The plan's scatter (D118) was for one regressor only.

The tests
---------
They run on a temporary store, offscreen:
- the page lists stored bars and outside series;
- it fits two synthetic series, and every card shows the service's
  numbers;
- a spread row and a hand override reach the service;
- a superseded result is dropped;
- Ctrl+K finds the page as Regression, HRA and BETA;
- it fits within 1,280 px, each card within its minimum height;
- the added-variable slope equals the coefficient (1e-12);
- "Sync" calls the service only on its click.

**Done when** the suite passes, and a headless render looks right on a
scratch copy of the store: MSFT, synced from Massive into the copy, on SPY
and QQQ − SPY. MSFT isn't stored today.

As built (2026-11-30)
---------------------
- **The cross-correlations are a table,** not a chart. There's one row per
  regressor, a value outside its band shows in red, and a shift already in
  the fit reads "in the fit". Several regressors' bands overlapped badly in
  one chart.
- **Each regressor's halves z** is one row of the diagnostics table.
- **The scatter's axes follow the units:** a % change, or a yield's
  points. ``CurveChart.set_axes`` was added for that.
- **The defaults:**
  - the target is the first stored series;
  - the first regressor is SPY when it's stored, from any source.
- **The sync card's symbols** are filled from the chosen bars until you
  edit them.
- **Found: at a 1,280 px window the side panel falls between the main
  cards.** Its 340 px take 5 of the grid's 12 columns there, so it overlaps
  the 9-column main cards and drops below the one it meets. The Return
  histogram page does the same; it's the grid's rule (D56), not this page.
  At 1,920 px both lay out side by side.
- **Checked on a scratch copy of the store.** MSFT was synced from Massive
  into the copy, then fitted on SPY and QQQ − SPY. Every card rendered, and
  the window's minimum width was 1,166 px. The numbers stay out of this
  repository: they're derived from Massive's data.
- **Tests:** seven in ``tests/test_gui_smoke.py``. They cover the fit and
  every card, a spread with offsets by hand, a dropped stale result, a
  refusal, Ctrl+K as HRA and BETA, sync only on its click, and the offsets
  parser. The page-wide tests (every page builds, sits on its grid, fits
  1,280 px) include it.
"""

from __future__ import annotations

import logging
import re

import numpy as np
from PySide6.QtWidgets import QStackedWidget, QWidget

from quant_hub.data.aligned import Kind
from quant_hub.data.return_distribution import Frequency, ReturnKind
from quant_hub.gui.charts import (
    Band,
    Curve,
    CurveChart,
    Panel,
    Series,
    StackedTimeSeries,
)
from quant_hub.gui.components import (
    Card,
    CardGrid,
    DataTable,
    EmptyState,
    Field,
    MenuButton,
    Note,
    PageHeader,
    Select,
    SelectField,
    StatTable,
    button,
    form_grid,
)
from quant_hub.gui.pages.base import PRICE_BASES, ScrollPage, basis_field, saved_grid
from quant_hub.gui.pages.ratio import stored_key
from quant_hub.gui.theme import PALETTE, SIDE_PANEL_WIDTH, SPACE_L, SPACE_M
from quant_hub.models.regression import CLASSICAL, ROLLING_WINDOWS, Z95
from quant_hub.services.regression import (
    AUTOMATIC,
    BARS,
    BY_HAND,
    MAX_REGRESSORS,
    NO_SHIFTS,
    SYNC_YEARS,
    WINDOWS,
    RegressionRequest,
    RegressionResult,
    RegressionService,
    RegressorSpec,
    SeriesChoice,
)
from quant_hub.storage.state_store import ViewStateStore
from quant_hub.tasks import TaskRunner

_logger = logging.getLogger(__name__)

_STATE_KEY = "regression"
_NONE = "—"
# The panel's inner width, as on the Return histogram page.
_INNER = SIDE_PANEL_WIDTH - 2 * SPACE_L - 6
_FULL = _INNER
_HALF = (_INNER - SPACE_M) // 2

FREQUENCIES = {"Daily": Frequency.DAY, "Weekly": Frequency.WEEK, "Monthly": Frequency.MONTH}
KINDS = {"Simple": ReturnKind.SIMPLE, "Log": ReturnKind.LOG}
SHIFT_MODES = {"Automatic": AUTOMATIC, "None": NO_SHIFTS, "By hand": BY_HAND}
ROLLING = [str(w) for w in ROLLING_WINDOWS]
_ADJECTIVE = {Frequency.DAY: "daily", Frequency.WEEK: "weekly", Frequency.MONTH: "monthly"}
_COLORS = (PALETTE.series, PALETTE.series_2, PALETTE.series_3, PALETTE.series_light)

_FIT_STATS = (("Fit", (("alpha", "α a period"), ("alpha_year", "α a year"),
                       ("alpha_cash", "α over cash, a year"), ("r2", "R²"),
                       ("r2_adj", "Adjusted R²"), ("obs", "Observations T"),
                       ("lags", "Newey–West lags L"), ("sd", "Residual sd"),
                       ("blume", "Blume β (a convention)"))),)
_DIAGNOSTICS = (
    ("Residuals", (("q", "Autocorrelation, robust Q̃"), ("lb", "Ljung–Box (plain)"),
                   ("arch", "Volatility clustering, ARCH-LM"), ("ad", "Normality, A-D"),
                   ("jb", "Normality, JB"), ("tails", "Beyond ±3σ"))),
    ("Coefficients", (("halves", "Halves, z"), ("kappa", "Condition number, scaled"))),
)
_OFFSETS = re.compile(r"[+-]?\d+")


def parse_offsets(text: str) -> tuple[int, ...]:
    """Offsets typed by hand: "+1", "-1, +1", or blank for none."""
    text = text.strip()
    if not text:
        return ()
    parts = [p for p in re.split(r"[,\s]+", text) if p]
    if not all(_OFFSETS.fullmatch(p) for p in parts):
        raise ValueError(f"offsets are whole numbers such as “+1” or “-1, +1”, not {text!r}")
    return tuple(int(p) for p in parts)


def _p(p: float) -> str:
    return f"{p:.3f}" if p >= 0.001 else f"{p:.1e}"


def _fit_rows(table: DataTable, rows: int) -> None:
    """Size a table to its rows, so its card's height follows the data."""
    header = table.horizontalHeader().sizeHint().height()
    table.setFixedHeight(header + max(rows, 1) * table.verticalHeader().defaultSectionSize() + 4)


class RegressionPage(ScrollPage):
    def __init__(self, service: RegressionService, sources: list[str], default_source: str,
                 tasks: TaskRunner, state_store: ViewStateStore) -> None:
        super().__init__()
        self._service = service
        self._tasks = tasks
        self._state_store = state_store
        saved = state_store.load(_STATE_KEY)
        self._saved = saved
        self._choices: dict[str, SeriesChoice] = {}
        self._listed = False
        self._result: RegressionResult | None = None
        self._token = 0
        self._scatter_name: str | None = saved.get("scatter")
        self._sync_edited = bool(saved.get("sync_symbols"))
        self._pending_pair: tuple[str, str] | None = None

        self._header = PageHeader(
            "Regression",
            "HRA: any stored series on up to four others, with honest errors and diagnostics")
        self.body.addWidget(self._header)
        grid = CardGrid()
        grid.add_column([("fit", self._build_fit(), None),
                         ("sampling", self._build_sampling(), None),
                         ("scatter", self._build_scatter(), 10),
                         ("rolling", self._build_rolling(), 10),
                         ("diagnostics", self._build_diagnostics(), None),
                         ("influence", self._build_influence(), None)], x=0, w=9)
        grid.add_column([("inputs", self._build_inputs(saved), None),
                         ("sync", self._build_sync(saved, sources, default_source), None),
                         ("data", self._build_data(), None)],
                        x=9, w=3, min_width=SIDE_PANEL_WIDTH)
        self._grid = saved_grid(grid, state_store, f"{_STATE_KEY}.cards")
        self.body.addWidget(grid, 1)

    # ------------------------------------------------------------- building
    def _build_fit(self) -> Card:
        self._fit_card = Card("Fit", "Each regressor's sum over its shifts · Newey–West errors, "
                                     "the classical beside them")
        self._fit_table = DataTable([("Regressor", "left"), ("β", "right"),
                                     ("Newey–West SE", "right"), ("Classical SE", "right"),
                                     ("t", "right"), ("Shifts", "left"), ("VIF", "right")])
        self._fit_table.balance_columns()
        _fit_rows(self._fit_table, 1)
        self._fit_stats = StatTable(_FIT_STATS, value_header="")
        self._fit_card.body.addWidget(self._fit_table)
        self._fit_card.body.addWidget(self._fit_stats)
        return self._fit_card

    def _build_sampling(self) -> Card:
        card = Card("β by sampling", "The same regressors fitted three ways: the gap between "
                                     "the rows is the asynchrony between closes, measured")
        self._sampling = DataTable([("Sampling", "left"), ("T", "right")])
        self._sampling.balance_columns()
        _fit_rows(self._sampling, 3)
        card.body.addWidget(self._sampling)
        return card

    def _build_scatter(self) -> Card:
        self._scatter_card = Card("Scatter", "")
        self._scatter_pick = Select(min_width=160)
        self._scatter_pick.current_changed.connect(self._on_scatter_pick)
        self._scatter_card.add_action(self._scatter_pick)
        self._scatter_stack = QStackedWidget()
        self._scatter = CurveChart(x_axis="percent", y_axis="percent", x_name="x",
                                   x_fmt="{:+.2%}")
        self._scatter_empty = EmptyState("mdi6.chart-scatter-plot", "No fit yet",
                                         "Pick a target and a regressor on the right.")
        for widget in (self._scatter, self._scatter_empty):
            self._scatter_stack.addWidget(widget)
        self._scatter_stack.setCurrentWidget(self._scatter_empty)
        self._scatter_stack.setMinimumHeight(260)
        self._scatter_card.body.addWidget(self._scatter_stack, 1)
        return self._scatter_card

    def _build_rolling(self) -> Card:
        self._rolling_card = Card("Rolling β and R²", "")
        self._rolling = StackedTimeSeries()
        self._rolling.setMinimumHeight(260)
        self._rolling_card.body.addWidget(self._rolling, 1)
        return self._rolling_card

    def _build_diagnostics(self) -> Card:
        self._diagnostics_card = Card("Diagnostics", "Checks of the residuals, each with what "
                                                     "it means")
        self._diagnostics = StatTable(_DIAGNOSTICS, value_header="RESULT",
                                      truth_header="READING")
        self._diagnostics.show_truth(True)
        self._cross = DataTable([("Missing lead or lag? corr(ê, x at t+k)", "left"),
                                 *((f"k = {k:+d}", "right") for k in (-2, -1, 0, 1, 2))])
        self._cross.balance_columns()
        _fit_rows(self._cross, 1)
        self._diagnostics_card.body.addWidget(self._diagnostics)
        self._diagnostics_card.body.addWidget(self._cross)
        return self._diagnostics_card

    def _build_influence(self) -> Card:
        card = Card("Influence", "The days that move each regressor's β most when dropped")
        self._influence = DataTable([("Regressor", "left"), ("Day", "left"),
                                     ("Moves β by", "right"), ("β without it", "right")])
        self._influence.balance_columns()
        _fit_rows(self._influence, 5)
        card.body.addWidget(self._influence)
        return card

    def _build_inputs(self, saved: dict) -> Card:
        card = Card("Inputs", "Stored daily closes and series · not live")
        card.add_action(MenuButton([("Refresh series", self.refresh)]))
        self._target = SelectField("Target", [], None, _FULL)
        saved_rows = list(saved.get("regressors") or [])
        self._regressors, self._minus, self._offsets = [], [], []
        rows = []
        for i in range(MAX_REGRESSORS):
            row = saved_rows[i] if i < len(saved_rows) else {}
            self._regressors.append(SelectField(f"Regressor {i + 1}", [_NONE], None, _HALF))
            self._minus.append(SelectField("minus (a spread)", [_NONE], None, _HALF))
            self._offsets.append(Field(f"Offsets, regressor {i + 1}", row.get("offsets", ""),
                                       _HALF, placeholder="+1 or -1, +1"))
            rows += [self._regressors[i], self._minus[i]]
        self._window = SelectField("Window", list(WINDOWS), saved.get("window", "2Y"), _HALF)
        self._frequency = SelectField("Changes of", list(FREQUENCIES),
                                      saved.get("frequency", "Daily"), _HALF)
        self._kind = SelectField("Kind", list(KINDS), saved.get("kind", "Simple"), _HALF)
        self._basis = basis_field(saved, _HALF)
        self._shift_mode = SelectField("Leads and lags", list(SHIFT_MODES),
                                       saved.get("shifts", "Automatic"), _HALF)
        self._rolling_window = SelectField("Rolling window", ROLLING,
                                           saved.get("rolling", "126"), _HALF)
        self._cash = Field("Cash rate %", saved.get("cash", "0"), _HALF)
        card.body.addWidget(self._target)
        card.body.addLayout(form_grid(rows, 2))
        self._offsets_box = QWidget()
        self._offsets_box.setLayout(form_grid(self._offsets, 2))
        card.body.addWidget(self._offsets_box)
        card.body.addLayout(form_grid([self._window, self._frequency, self._kind, self._basis,
                                       self._shift_mode, self._rolling_window, self._cash], 2))
        for field in (self._target, *self._regressors, *self._minus, self._window,
                      self._frequency, self._kind, self._basis, self._rolling_window):
            field.select.current_changed.connect(lambda _v: self._run())
        self._shift_mode.select.current_changed.connect(self._on_shift_mode)
        for field in (*self._offsets, self._cash):
            field.committed.connect(self._run)
        self._offsets_box.setVisible(self._shift_mode.current() == "By hand")
        return card

    def _build_sync(self, saved: dict, sources: list[str], default_source: str) -> Card:
        card = Card("Sync history", "Fetch daily bars into the store: read-only, only when "
                                    "you press Sync")
        self._sync_symbols = Field("Symbols", saved.get("sync_symbols", ""), _FULL,
                                   placeholder="MSFT, SPY", uppercase=True)
        self._sync_symbols.edit.textEdited.connect(lambda _t: setattr(self, "_sync_edited", True))
        source = saved.get("sync_source", default_source)
        self._sync_source = SelectField("Source", sources, source if source in sources else
                                        default_source, _HALF)
        self._sync_span = SelectField("Back", list(SYNC_YEARS), saved.get("sync_span", "2Y"),
                                      _HALF)
        self._sync_button = button("Sync", "primary", "ph.download-simple", on_click=self._sync)
        # Neither IBKR nor a Massive key: nothing to sync from (G5b item 2).
        self._can_sync = bool(sources)
        self._sync_button.setEnabled(self._can_sync)
        card.body.addWidget(self._sync_symbols)
        card.body.addLayout(form_grid([self._sync_source, self._sync_span], 2))
        card.body.addWidget(self._sync_button)
        self._no_source = Note("ph.info", "info", width=SIDE_PANEL_WIDTH - 2 * SPACE_L)
        self._no_source.set_text('Sync needs [massive] key = "…" in settings.toml, or IBKR '
                                 "turned on, then a restart. A CSV goes in from the Dashboard.")
        card.body.addWidget(self._no_source)       # parented first, or it shows as a window
        self._no_source.setVisible(not self._can_sync)
        self._sync_note = Note("ph.info", "info", width=SIDE_PANEL_WIDTH - 2 * SPACE_L,
                               reading=True)
        self._sync_note.set_text("IBKR (through TWS) serves years of daily bars; Massive's "
                                 "plan serves two.")
        card.body.addWidget(self._sync_note)
        return card

    def _build_data(self) -> Card:
        card = Card("Data", "What the numbers are computed from")
        self._data_note = Note("ph.info", "info", width=SIDE_PANEL_WIDTH - 2 * SPACE_L)
        self._data_note.set_text("No fit yet.")
        card.body.addWidget(self._data_note)
        return card

    # ------------------------------------------------------------ lifecycle
    def on_show(self) -> None:
        if not self._listed:
            self.refresh()

    def on_hide(self) -> None:
        self._state_store.save(_STATE_KEY, {
            "target": self._target.current(),
            "regressors": [{"key": r.current(), "minus": m.current(), "offsets": o.text()}
                           for r, m, o in zip(self._regressors, self._minus, self._offsets)],
            "window": self._window.current(), "frequency": self._frequency.current(),
            "kind": self._kind.current(), "basis": self._basis.current(),
            "shifts": self._shift_mode.current(), "rolling": self._rolling_window.current(),
            "cash": self._cash.text(), "scatter": self._scatter_name,
            "sync_symbols": self._sync_symbols.text() if self._sync_edited else "",
            "sync_source": self._sync_source.current(), "sync_span": self._sync_span.current(),
        })

    def refresh(self) -> None:
        """Re-read what's stored, then fit."""
        self._tasks.submit(self._service.choices, on_done=self._on_choices,
                           on_error=self._on_error)

    # --------------------------------------------------------------- series
    def _on_choices(self, choices: list[SeriesChoice]) -> None:
        first = not self._listed
        self._listed = True
        self._choices = {c.key: c for c in choices}
        keys = list(self._choices)
        if not keys:
            self._show_empty("Nothing stored yet",
                             "Sync daily bars on the right (Massive or IBKR), or fetch French's "
                             "factors on the Data page.")
            return
        saved_rows = list(self._saved.get("regressors") or []) if first else []
        target = (self._saved.get("target") if first else None) or self._target.current()
        self._target.select.set_items(keys, target if target in keys else keys[0])
        for i, (pick, minus) in enumerate(zip(self._regressors, self._minus)):
            row = saved_rows[i] if i < len(saved_rows) else {}
            current = row.get("key") if first else pick.current()
            if first and i == 0 and current not in keys:
                current = self._default_regressor(keys)
            pick.select.set_items([_NONE, *keys], current if current in keys else _NONE)
            current_minus = row.get("minus") if first else minus.current()
            minus.select.set_items([_NONE, *keys],
                                   current_minus if current_minus in keys else _NONE)
        if self._pending_pair is not None:
            self._apply_pair()
        else:
            self._run()

    def select_pair(self, target: str, regressor: str) -> None:
        """Public: fit ``target`` on ``regressor`` alone, with automatic
        shifts (the Ratio page's "Open in Regression"). Each is a picker key
        or a symbol, its newest source (Ctrl+K, D194). Applied as soon as the
        stored series are listed, and listed again when one is missing: its
        bars may have been synced since."""
        self._pending_pair = (target, regressor)
        if not self._listed:                 # the first listing is under way
            return
        if all(stored_key(self._choices, s) for s in self._pending_pair):
            self._apply_pair()
        else:
            self.refresh()

    def _apply_pair(self) -> None:
        asked, self._pending_pair = self._pending_pair, None
        keys = list(self._choices)
        target, regressor = (stored_key(self._choices, s) for s in asked)
        if target is None or regressor is None:
            missing = asked[0] if target is None else asked[1]
            self._header.set_status(f"{missing} isn't stored", error=True)
            return
        self._target.select.set_items(keys, target)
        for i, (pick, minus) in enumerate(zip(self._regressors, self._minus)):
            pick.select.set_items([_NONE, *keys], regressor if i == 0 else _NONE)
            minus.select.set_items([_NONE, *keys], _NONE)
        self._shift_mode.select.set_items(list(SHIFT_MODES), "Automatic")
        self._offsets_box.setVisible(False)
        self._run()

    def _default_regressor(self, keys: list[str]) -> str:
        """SPY when it's stored (from any source), else the first other series."""
        target = self._target.current()
        spy = [k for k in keys if k.split(" · ")[0] == "SPY" and k != target]
        others = [k for k in keys if k != target]
        return spy[0] if spy else (others[0] if others else _NONE)

    # ------------------------------------------------------------------ run
    def request(self) -> RegressionRequest:
        """The request the inputs describe; raises ``ValueError`` naming the
        field that's wrong."""
        mode = SHIFT_MODES[self._shift_mode.current()]
        specs = []
        for pick, minus, offsets in zip(self._regressors, self._minus, self._offsets):
            if pick.current() == _NONE:
                continue
            try:
                shifts = parse_offsets(offsets.text()) if mode == BY_HAND else ()
            except ValueError as exc:
                raise offsets.fail(str(exc)) from None
            specs.append(RegressorSpec(pick.current(),
                                       None if minus.current() == _NONE else minus.current(),
                                       shifts))
        cash = self._cash.number(scale=0.01)
        return RegressionRequest(
            self._target.current(), tuple(specs), self._window.current(),
            FREQUENCIES[self._frequency.current()], KINDS[self._kind.current()], mode,
            int(self._rolling_window.current()), PRICE_BASES[self._basis.current()], cash)

    def _run(self) -> None:
        if not self._choices or self._target.current() not in self._choices:
            return
        try:
            request = self.request()
        except ValueError as exc:
            self._header.set_status(str(exc), error=True)
            return
        if not request.regressors:
            self._show_empty("No regressor", "Pick at least one regressor on the right.")
            return
        self._token += 1
        token = self._token
        self._header.set_status(f"Fitting {request.target}…")
        self._tasks.submit(lambda: self._service.run(request),
                           on_done=lambda result: self._on_done(token, result),
                           on_error=lambda exc: self._on_failed(token, exc))

    def _on_done(self, token: int, result: RegressionResult) -> None:
        if token != self._token:
            return   # superseded by a newer choice
        self._result = result
        a = result.aligned
        self._header.set_status(
            f"{result.fit.fit.observations:,} {_ADJECTIVE[a.frequency]} {a.returns.value} "
            f"changes · {result.fit.X.index[0]:%b %d, %Y} – {result.fit.X.index[-1]:%b %d, %Y}")
        self._render_fit(result)
        self._render_sampling(result)
        self._render_scatter()
        self._render_rolling(result)
        self._render_diagnostics(result)
        self._render_influence(result)
        self._render_data(result)
        self._prefill_sync()

    def _on_failed(self, token: int, exc: Exception) -> None:
        if token != self._token:
            return
        self._show_empty("Couldn't fit", str(exc))
        self._header.set_status(str(exc), error=True)
        _logger.info("regression refused: %s", exc)

    def _on_error(self, exc: Exception) -> None:
        self._show_empty("Couldn't read the local store", str(exc))
        self._header.set_status(str(exc), error=True)

    def _show_empty(self, title: str, body: str) -> None:
        self._result = None
        self._scatter_empty.set_text(title, body)
        self._scatter_stack.setCurrentWidget(self._scatter_empty)
        for table in (self._fit_table, self._sampling, self._cross, self._influence):
            table.set_rows([])
        self._fit_stats.clear()
        self._diagnostics.clear()
        self._rolling.clear()
        self._data_note.set_text(body)

    # --------------------------------------------------------------- render
    def _is_rate(self, key: str) -> bool:
        return self._result is not None and self._result.aligned.input(key).kind is Kind.RATE

    def _unit(self, key: str, value: float, signed: bool = True) -> str:
        """A change in the target's (or a regressor's) own unit."""
        if self._is_rate(key):
            return f"{value:+.4f} pt" if signed else f"{value:.4f} pt"
        return f"{value:+.3%}" if signed else f"{value:.3%}"

    def _render_fit(self, r: RegressionResult) -> None:
        fit = r.fit
        vif = r.diagnostics.vif if r.diagnostics else {}
        rows = []
        for name in fit.regressors:
            b, se = fit.sum(name)
            classical = fit.fit.total(fit.blocks[name], CLASSICAL)[1]
            shifts = ", ".join(f"{k:+d}" for k in fit.shifts[name]) or _NONE
            rows.append([name, f"{b:.3f}", f"{se:.3f}", f"{classical:.3f}",
                         f"{b / se:.1f}" if se > 0 else _NONE, shifts,
                         f"{vif[name]:.2f}" if name in vif else _NONE])
        self._fit_table.set_rows(rows)
        _fit_rows(self._fit_table, len(rows))
        target = r.request.target
        alpha, alpha_se = fit.fit.value("alpha"), fit.fit.error("alpha")
        s = self._fit_stats
        s.set_value("alpha", f"{self._unit(target, alpha)} ± {self._unit(target, alpha_se, False)}")
        s.set_value("alpha_year", f"{self._unit(target, alpha * r.periods_per_year)} ± "
                                  f"{self._unit(target, alpha_se * r.periods_per_year, False)}")
        s.set_value("alpha_cash", _NONE if r.alpha_excess is None else
                    self._unit(target, r.alpha_excess * r.periods_per_year))
        s.set_value("r2", f"{fit.fit.r2:.3f}")
        s.set_value("r2_adj", f"{fit.fit.r2_adjusted:.3f}")
        s.set_value("obs", f"{fit.fit.observations:,}")
        s.set_value("lags", f"{fit.fit.lags}")
        s.set_value("sd", self._unit(target, fit.fit.residual_sd, False))
        s.set_value("blume", _NONE if r.blume is None else f"{r.blume[0]:.3f} ± {r.blume[1]:.3f}")

    def _render_sampling(self, r: RegressionResult) -> None:
        names = list(r.fit.regressors)
        self._sampling.set_columns([("Sampling", "left"), ("T", "right"),
                                    *((name, "right") for name in names)])
        rows = []
        for row in r.sampling:
            if row.note:
                rows.append([row.label, _NONE, row.note, *([""] * (len(names) - 1))])
                continue
            rows.append([row.label, f"{row.observations:,}",
                         *(f"{row.betas[n][0]:.3f} ± {row.betas[n][1]:.3f}" for n in names)])
        self._sampling.set_rows(rows)
        _fit_rows(self._sampling, len(rows))

    def _on_scatter_pick(self, name: str) -> None:
        self._scatter_name = name
        self._render_scatter()

    def _render_scatter(self) -> None:
        r = self._result
        if r is None:
            return
        names = list(r.fit.regressors)
        name = self._scatter_name if self._scatter_name in names else names[0]
        self._scatter_pick.set_items(names, name)
        x, y = r.scatter[name]
        slope = r.fit.fit.value(name)
        target = r.request.target
        leg = next(s for s in r.request.regressors if s.name == name).key
        x_axis = "price" if self._is_rate(leg) else "percent"
        y_axis = "price" if self._is_rate(target) else "percent"
        x_fmt = "{:+.4f}" if x_axis == "price" else "{:+.2%}"
        y_fmt = "{:+.4f}" if y_axis == "price" else "{:+.2%}"
        self._scatter.set_axes(x_axis, y_axis, name, x_fmt)
        ends = np.array([float(x.min()), float(x.max())])
        self._scatter.set_curves([
            Curve(f"Fit, slope {slope:.3f}", ends, slope * ends, PALETTE.text_secondary, 1.4,
                  dashed=True, fmt=y_fmt),
            Curve(f"{len(x):,} {_ADJECTIVE[r.aligned.frequency]} changes", x, y,
                  PALETTE.series, fmt=y_fmt, marker="o", line=False, readout=False),
        ], zero_line=True)
        self._scatter_stack.setCurrentWidget(self._scatter)
        alone = len(names) == 1 and not r.fit.shifts[name]
        self._scatter_card.set_subtitle(
            f"{target} against {name}" if alone else
            f"{target} against {name}, the other regressors taken out (Frisch–Waugh–Lovell): "
            f"the slope is its coefficient" + (" at offset 0; its β adds the shifts"
                                               if r.fit.shifts[name] else ""))

    def _render_rolling(self, r: RegressionResult) -> None:
        if r.rolling is None:
            self._rolling.clear()
            self._rolling_card.set_subtitle(r.rolling_note)
            return
        frame = r.rolling
        series, bands = [], []
        for i, name in enumerate(r.fit.regressors):
            b, se = frame[f"{name} sum"].to_numpy(), frame[f"{name} sum se"].to_numpy()
            color = _COLORS[i % len(_COLORS)]
            series.append(Series(name, b, color, 1.6, fmt="{:.3f}"))
            bands.append(Band(f"{name} 95%", b - Z95 * se, b + Z95 * se, color, fmt="{:.3f}"))
        self._rolling.set_panels(frame.index, [
            Panel("β, each window's sum over its shifts, with its pointwise 95% band", series,
                  axis="price", stretch=2, bands=bands),
            Panel("R²", [Series("R²", frame["r2"].to_numpy(), PALETTE.series_light, 1.4,
                                fmt="{:.3f}")],
                  axis="price", references=[("no relation", r.noise_r2)]),
        ])
        self._rolling_card.set_subtitle(
            f"{r.request.rolling_window}-observation windows, each dated by the last day it "
            f"reads · the dotted line is the R² noise alone gives, {r.noise_r2:.3f}")

    def _render_diagnostics(self, r: RegressionResult) -> None:
        d, s = r.diagnostics, self._diagnostics
        if d is None:
            s.clear()
            self._cross.set_rows([])
            self._diagnostics_card.set_subtitle(r.diagnostics_note)
            return
        self._diagnostics_card.set_subtitle("Checks of the residuals, each with what it means")
        q = d.autocorrelation
        s.set_value("q", f"{q.statistic:.1f} · p {_p(q.p)}",
                    "no autocorrelation found" if q.p >= 0.05 else
                    "autocorrelated: rely on Newey–West, not classical")
        s.set_value("lb", f"{q.ljung_box:.1f} · p {_p(q.ljung_box_p)}",
                    "overstates under clustering; Q̃ is the verdict")
        s.set_value("arch", f"{d.arch.statistic:.1f} · p {_p(d.arch.p)}",
                    "no clustering found" if d.arch.p >= 0.05 else
                    "volatility clusters: classical errors are too small")
        t = d.tails
        s.set_value("ad", f"{t.anderson_darling:.2f} · p {'< ' if t.p_is_bound else ''}"
                          f"{_p(t.anderson_darling_p)}",
                    "consistent with a normal" if t.anderson_darling_p >= 0.05 else
                    "fat tails: β unbiased, predictions wider")
        s.set_value("jb", f"{t.jarque_bera:,.1f} · p {_p(t.jarque_bera_p)}")
        s.set_value("tails", f"{t.beyond_3:,}", f"a normal expects {t.expected_beyond_3:.1f}")
        moved = [h for h in d.stability if abs(h.z) > Z95]
        s.set_value("halves", " · ".join(f"{h.regressor} {h.z:+.1f}" for h in d.stability),
                    "β moved between halves: see Rolling" if moved else "no change found")
        s.set_value("kappa", f"{d.condition_scaled:.1f}",
                    "near-collinear: try a spread" if d.condition_scaled > 30 else "fine")
        rows = []
        for c in d.cross:
            outside = set(c.outside())
            cells = []
            for k, rk, used in zip(c.offsets, c.r, c.in_design):
                if used:
                    cells.append(("in the fit", PALETTE.muted))
                else:
                    cells.append((f"{rk:+.3f}", PALETTE.critical if k in outside else None))
            rows.append([c.regressor, *cells])
        self._cross.set_rows(rows)
        _fit_rows(self._cross, len(rows))

    def _render_influence(self, r: RegressionResult) -> None:
        rows = []
        if r.diagnostics is not None:
            for name, days in r.diagnostics.influence.items():
                rows += [[name, f"{i.date:%b %d, %Y}", f"{i.dfbeta:+.3f}", f"{i.without:.3f}"]
                         for i in days]
        self._influence.set_rows(rows)
        _fit_rows(self._influence, len(rows))

    def _render_data(self, r: RegressionResult) -> None:
        a = r.aligned
        lines = [f"{a.observations:,} {_ADJECTIVE[a.frequency]} periods aligned, "
                 f"{a.calendar[0]:%b %d, %Y} – {a.calendar[-1]:%b %d, %Y}; nothing filled."]
        for fact in r.inputs:
            lines.append(f"{fact.key}: {fact.source}, {fact.what}"
                         f"{' (' + fact.note + ')' if fact.note else ''}, stored "
                         f"{fact.first:%b %d, %Y} – {fact.last:%b %d, %Y}.")
        lines += [f"{name}: {reason}." for name, reason in r.shift_reasons.items()]
        lines += [note[0].upper() + note[1:] + "." for note in r.notes]
        self._data_note.set_text("\n".join(lines))

    # ----------------------------------------------------------------- sync
    def _on_shift_mode(self, mode: str) -> None:
        self._offsets_box.setVisible(mode == "By hand")
        self._run()

    def _prefill_sync(self) -> None:
        """Offer the chosen bars' symbols to sync, unless they've been edited."""
        if self._sync_edited or self._result is None:
            return
        keys = [self._result.request.target,
                *(k for s in self._result.request.regressors for k in (s.key, s.minus) if k)]
        symbols = dict.fromkeys(self._choices[k].name for k in keys
                                if k in self._choices and self._choices[k].kind == BARS)
        self._sync_symbols.set_text(", ".join(symbols))

    def _sync(self) -> None:
        if not self._can_sync:
            return
        symbols = [s for s in re.split(r"[,\s]+", self._sync_symbols.text()) if s]
        if not symbols:
            self._header.set_status("Name a symbol to sync", error=True)
            return
        source, years = self._sync_source.current(), SYNC_YEARS[self._sync_span.current()]
        self._sync_button.setEnabled(False)
        self._header.set_status(f"Syncing {', '.join(symbols)} from {source}…")

        def done(lines: list[str]) -> None:
            self._sync_button.setEnabled(True)
            self._sync_note.set_text("\n".join(lines))
            self._header.set_status(f"Synced from {source}")
            self.refresh()

        def failed(exc: Exception) -> None:
            self._sync_button.setEnabled(True)
            self._header.set_status(f"Sync failed: {exc}", error=True)

        self._tasks.submit(lambda: self._service.sync(symbols, source, years),
                           on_done=done, on_error=failed)
