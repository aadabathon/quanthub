"""Trades: your broker's history, every round trip, checked against your exports (TR5a, D95).

The page on ``services/activity.py``: the transaction history (TR1, TR1b),
its replay against the positions exports (TR2, ``models/ledger.py``), its
FIFO lots and round trips (TR3, ``models/lots.py``), how well each trade
was timed (TR4, ``models/timing.py``), and the account's returns as it
actually held (TR6, ``models/held.py``).

**The side panel:**
- **History:** import a broker's history (Fidelity's Activity & Orders
  download, or the generic layout), one file or several that overlap. What
  each file added is shown, and wording read as ``other`` is named. Every
  import so far is listed.
- **Checked against your exports:** whether the history explains every
  positions export imported on the Portfolio page, the newest import of
  each day. Holdings it doesn't explain and opening gaps are listed;
  each export's cash lines are checked to the cent against what the
  history implies (TR6: the core fund only, settled cash and margin,
  short-type cash aside); and how often FIFO and average cost match the
  exports' cost basis.
- **Summary:** round trips closed and open, realized P&L on the closed
  ones, winners, longs against shorts, and income kept beside the P&L.
- **How well you got in and out** (TR4, ``models/timing.py``): on
  **Measure timing**, from the chosen price source: how many days in the
  window around each entry and exit would have been better (against the
  exact law of luck), what the stock did 1, 5 and 20 sessions after
  (beyond the market), and where the P&L came from: the market, the stock,
  the entry and exit fills, costs. The first run fetches every symbol's
  bars, slowly on a free plan; later runs read them from the store.

- **As you held it** (TR6, ``models/held.py``, in the main column): on
  **Measure returns**, the account's value day by day beside the same
  dollars put into SPY on the same days, the value of $1 time-weighted,
  its drawdown, and the numbers: the window, deposits and withdrawals, the
  time-weighted return (your choices) and the money-weighted one (your
  dollars, timing included), the gap between them, SPY's, and how much of
  the value had to be carried at a last trade price.

**The main column:**
- **Round trips:** flat to flat for each account and symbol, newest first.
  Selecting one shows its pieces.
- **The selected trip:** each FIFO piece: what opened it and what closed
  it, at what quoted price, the P&L from the cash; once timing is measured,
  the trip's own split and what it offered (MFE, MAE, capture).
- **Transactions:** the whole history, newest first.

An import that adds transactions clears both measurements, which were of the
history before it. They aren't run again by themselves: a run can fetch for
minutes.

One TaskRunner job loads everything; a few thousand rows take well under a
second.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from PySide6.QtWidgets import QFileDialog

from quant_hub.data.activity import Transaction
from quant_hub.data.types import PriceBasis
from quant_hub.gui.charts import Panel, Series, StackedTimeSeries
from quant_hub.gui.components import (
    Card,
    CardGrid,
    DataTable,
    Note,
    PageHeader,
    SelectField,
    StatTable,
    button,
    form_grid,
)
from quant_hub.gui.pages.base import ScrollPage, saved_grid
from quant_hub.gui.theme import PALETTE, SIDE_PANEL_WIDTH, SPACE_L
from quant_hub.models.held import HeldReport, drawdown, growth, unpriced
from quant_hub.models.ledger import Reconciliation
from quant_hub.models.lots import BasisCheck, Piece, RoundTrip
from quant_hub.models.timing import PieceTiming, TimingReport
from quant_hub.services.activity import (
    ActivityImportError,
    ActivityImportSummary,
    ActivityService,
    FileImported,
)

_NOTE = SIDE_PANEL_WIDTH - 2 * SPACE_L
_ROW = 30
_EMPTY = ("No history yet. Import your broker's activity: Fidelity's Activity & Orders "
          "download, or a CSV in the generic layout (date, account, kind, symbol, quantity, "
          "price, commission, fees, amount).")
_TIMING_NOTE = ("Better days: the closes around each decision that were a better price, out of "
                "the window; luck averages half (10/20, 5/10). After: what the stock did next, "
                "beyond the market, and how many went your way.")
_HELD_NOTE = ("Time-weighted: what the holdings did, deposits and withdrawals left out. "
              "Money-weighted: the rate your actual dollars earned, timing in. Measured over the "
              "price source's history; the first run fetches every symbol's closes.")


@dataclass(frozen=True)
class _Loaded:
    transactions: list[Transaction]
    imports: list[ActivityImportSummary]
    replay: Reconciliation
    trips: tuple[RoundTrip, ...]
    basis: tuple[BasisCheck, ...]


def _money(x: float | None, signed: bool = True) -> str:
    if x is None:
        return "—"
    if not signed:
        return f"${x:,.2f}"
    return f"{'+' if x >= 0 else '−'}${abs(x):,.2f}"


def _ink(x: float | None) -> str:
    if x is None or x == 0:
        return PALETTE.text_secondary
    return PALETTE.good if x > 0 else PALETTE.critical


def _units(x: float) -> str:
    return f"{x:,.0f}" if abs(x - round(x)) < 1e-9 else f"{x:,.4f}".rstrip("0")


class TradesPage(ScrollPage):
    def __init__(self, activity: ActivityService, market, tasks, state_store) -> None:
        super().__init__()
        self._activity, self._market, self._tasks = activity, market, tasks
        self._timing: dict[Piece, PieceTiming] = {}
        self._trips: list[RoundTrip] = []
        self._history_version = 0         # up one with each import that adds (worker thread)
        self._import_dir = str(Path.home())
        self._loaded_once = False
        self._import_reported = False     # the note shows an import's result, not a summary
        self._header = PageHeader("Trades", "Your broker's history: every trade and round trip, "
                                            "checked against your exports")
        self.body.addWidget(self._header)
        grid = CardGrid()
        grid.add_column([("trips", self._build_trips(), None),
                         ("pieces", self._build_pieces(), None),
                         ("held", self._build_held(), None),
                         ("history", self._build_transactions(), None)], x=0, w=8)
        grid.add_column([("import", self._build_import(), None),
                         ("checked", self._build_checked(), None),
                         ("summary", self._build_summary(), None),
                         ("timing", self._build_timing(), None)], x=8, w=4,
                        min_width=SIDE_PANEL_WIDTH)
        self._grid = saved_grid(grid, state_store, "trades.cards")
        self.body.addWidget(grid, 1)

    # ------------------------------------------------------------ building
    def _build_import(self) -> Card:
        card = Card("History", "Your broker's activity, imported; overlapping files are fine")
        self._import_button = button("Import history…", "primary", "ph.upload-simple",
                                     on_click=self._choose_files)
        self._import_button.setToolTip("Fidelity's Activity & Orders download, or the generic "
                                       "layout. Several files at once; overlaps count once.")
        card.body.addWidget(self._import_button)
        self._import_note = Note("ph.info", "info", width=_NOTE)
        self._import_note.set_text(_EMPTY)
        card.body.addWidget(self._import_note)
        self._imports = DataTable([("File", "left"), ("From", "left"), ("To", "left"),
                                   ("Rows", "right"), ("New", "right")], row_height=_ROW)
        self._imports.balance_columns()
        self._imports.setMinimumHeight(120)
        card.body.addWidget(self._imports)
        return card

    def _build_checked(self) -> Card:
        card = Card("Checked against your exports", "The history replayed to every positions "
                                                     "export, the newest import of each day")
        self._checked = StatTable([
            ("The replay", [("span", "History"), ("exports", "Exports replayed"),
                            ("holdings", "Holdings explained"), ("opening", "Opening gaps"),
                            ("cash", "Cash to the cent")]),
            ("Cost basis", [("fifo", "FIFO matches"), ("average", "Average cost matches")]),
        ])
        card.body.addWidget(self._checked)
        self._gaps = Note("ph.warning", "warning", width=_NOTE)
        self._gaps.hide()
        card.body.addWidget(self._gaps)
        self._intervals = DataTable([("From", "left"), ("To", "left"), ("Holdings", "right"),
                                     ("Cash", "right")], row_height=_ROW)
        self._intervals.balance_columns()
        self._intervals.setMinimumHeight(120)
        card.body.addWidget(self._intervals)
        cash = Note("ph.info", "info", width=_NOTE, reading=True)
        cash.set_text("An export's cash is its core money-market fund only: each account's "
                      "settled cash and margin, with short sales' cash aside and no line for a "
                      "margin loan. That's what each export is checked against.")
        card.body.addWidget(cash)
        return card

    def _build_summary(self) -> Card:
        card = Card("Summary", "Realized P&L is from the closed round trips' cash")
        self._summary = StatTable([
            ("Round trips", [("trips", "Closed · open"), ("realized", "Realized"),
                             ("winners", "Winners"), ("long", "Longs"), ("short", "Shorts"),
                             ("income", "Income beside the P&L")]),
        ])
        card.body.addWidget(self._summary)
        return card

    def _build_timing(self) -> Card:
        card = Card("How well you got in and out", "Your days, fills and what came after, "
                                                   "against luck")
        sources = [s for s in self._market.source_names if s != "synthetic"] or ["synthetic"]
        self._timing_source = SelectField("Prices from", sources,
                                          self._market.default_source(), _NOTE // 2)
        card.body.addLayout(form_grid([self._timing_source], 1))
        self._timing_button = button("Measure timing", "primary", "ph.timer",
                                     on_click=self.measure)
        card.body.addWidget(self._timing_button)
        self._timing_note = Note("ph.info", "info", width=_NOTE, reading=True)
        self._timing_note.set_text(_TIMING_NOTE)
        card.body.addWidget(self._timing_note)
        rows = []
        for side, prefix in (("Entries", "e"), ("Exits", "x")):
            rows.append((side, [(f"{prefix}10", "Better days, ±10"),
                                (f"{prefix}5", "Better days, ±5"),
                                (f"{prefix}d", "Against a random day"),
                                (f"{prefix}m1", "1 session after"), (f"{prefix}m5", "5 after"),
                                (f"{prefix}m20", "20 after")]))
        rows.append(("Where the P&L came from", [("fills_in", "Entry fills"),
                                                 ("fills_out", "Exit fills"),
                                                 ("market", "The market"),
                                                 ("stock", "The stock"), ("costs", "Costs")]))
        self._timing_stats = StatTable(rows)
        card.body.addWidget(self._timing_stats)
        return card

    def _build_trips(self) -> Card:
        self._trips_card = Card("Round trips", "Flat to flat, each account and symbol, newest "
                                               "first; select one for its pieces")
        self._trips_table = DataTable([("Symbol", "left"), ("Account", "left"), ("Side", "left"),
                                       ("Opened", "left"), ("Closed", "left"), ("Days", "right"),
                                       ("Invested", "right"), ("Realized", "right"),
                                       ("Return", "right"), ("Income", "right")], row_height=_ROW)
        self._trips_table.balance_columns()
        self._trips_table.setMinimumHeight(360)
        self._trips_table.selection_changed.connect(self._select)
        self._trips_card.body.addWidget(self._trips_table, 1)
        return self._trips_card

    def _build_pieces(self) -> Card:
        self._pieces_card = Card("The selected trip", "Each FIFO piece: what opened it and "
                                                      "what closed it")
        self._pieces = DataTable([("Opened", "left"), ("Closed", "left"), ("Units", "right"),
                                  ("Open fill", "right"), ("Close fill", "right"),
                                  ("Days", "right"), ("P&L", "right")], row_height=_ROW)
        self._pieces.balance_columns()
        self._pieces.setMinimumHeight(160)
        self._pieces_card.body.addWidget(self._pieces, 1)
        self._trip_timing = StatTable([("This trip's timing", [
            ("t_in", "Entry fills"), ("t_out", "Exit fills"), ("t_market", "The market"),
            ("t_stock", "The stock"), ("t_mfe", "Best it offered (MFE)"),
            ("t_mae", "Worst it went (MAE)"), ("t_capture", "Kept of the best")])])
        self._pieces_card.body.addWidget(self._trip_timing)
        return self._pieces_card

    def _build_held(self) -> Card:
        self._held_card = Card("As you held it", "The account's own value day by day, its "
                                                 "returns, and the same dollars in SPY")
        sources = [s for s in self._market.source_names if s != "synthetic"] or ["synthetic"]
        self._held_source = SelectField("Prices from", sources,
                                        self._market.default_source(), _NOTE // 2)
        self._held_button = button("Measure returns", "primary", "ph.chart-line-up",
                                   on_click=self.measure_held)
        self._held_card.body.addLayout(form_grid([self._held_source, self._held_button], 2))
        self._held_chart = StackedTimeSeries(readout_per_panel=True)
        self._held_chart.setMinimumHeight(420)
        self._held_card.body.addWidget(self._held_chart, 1)
        self._held_stats = StatTable([
            ("Your account", [("window", "Window"), ("v0", "Value at the start"),
                              ("v1", "Value at the end"), ("in", "Deposits"),
                              ("out", "Withdrawals")]),
            ("Returns", [("twr", "Time-weighted: your choices"),
                         ("mwr", "Money-weighted: your dollars"),
                         ("gap", "What the timing of the money did")]),
            ("The same dollars in SPY", [("spy_v1", "Value at the end"),
                                         ("spy_twr", "Time-weighted"),
                                         ("spy_mwr", "Money-weighted"),
                                         ("diff", "Yours minus SPY's")]),
            ("Prices", [("carried", "Carried at a last trade price")]),
        ])
        self._held_card.body.addWidget(self._held_stats)
        self._held_note = Note("ph.info", "info", reading=True)
        self._held_note.set_text(_HELD_NOTE)
        self._held_card.body.addWidget(self._held_note)
        return self._held_card

    def _build_transactions(self) -> Card:
        self._history_card = Card("Transactions", "The whole history, newest first")
        self._history = DataTable([("Date", "left"), ("Account", "left"), ("Kind", "left"),
                                   ("Symbol", "left"), ("Quantity", "right"), ("Price", "right"),
                                   ("Amount", "right")], row_height=_ROW)
        self._history.balance_columns()
        self._history.setMinimumHeight(320)
        self._history_card.body.addWidget(self._history, 1)
        return self._history_card

    # ------------------------------------------------------------ loading
    def on_show(self) -> None:
        if not self._loaded_once:
            self._loaded_once = True
            self.reload()

    def reload(self) -> None:
        self._header.set_status("Reading the history…")
        self._tasks.submit(self._job, on_done=self._render, on_error=self._error)

    def _job(self) -> _Loaded:
        """Worker thread: the history, its replay, its round trips, the basis."""
        a = self._activity
        return _Loaded(a.transactions(), a.imports(), a.reconcile(), a.round_trips(),
                       a.basis_checks())

    def _error(self, exc: Exception) -> None:
        self._import_button.setEnabled(True)
        self._header.set_status(str(exc), error=True)

    # ----------------------------------------------------------- measuring
    def _submit_measurement(self, measure, render, on_error, run_button) -> None:
        """Run ``measure`` on the worker and ``render`` its result, unless an
        import has changed the history since the run began. The version is
        read when the run starts, not when it's asked for: a run queued
        behind an import reads the new history, so it counts."""
        def job():
            return self._history_version, measure()

        def done(measured) -> None:
            version, result = measured
            if version == self._history_version:
                render(result)
            else:
                run_button.setEnabled(True)

        self._tasks.submit(job, on_done=done, on_error=on_error)

    def _clear_measured(self) -> None:
        """Both measurements' cards as they were before any was run."""
        self._timing = {}
        for stats in (self._timing_stats, self._trip_timing, self._held_stats):
            stats.clear()
        self._held_chart.clear()
        self._timing_note.set_text(_TIMING_NOTE)
        self._held_note.set_text(_HELD_NOTE)

    # -------------------------------------------------------------- timing
    def measure(self) -> None:
        """Measure every trade's timing on the worker thread (module docstring)."""
        source = self._timing_source.current()
        self._timing_button.setEnabled(False)
        self._header.set_status(f"Measuring timing from {source}: the first run fetches every "
                                "symbol's bars, seconds each on a free plan…")
        self._submit_measurement(lambda: self._activity.timing(self._market, source),
                                 self._render_timing, self._timing_error, self._timing_button)

    def _timing_error(self, exc: Exception) -> None:
        self._timing_button.setEnabled(True)
        self._header.set_status(str(exc), error=True)

    def _render_timing(self, result: tuple[TimingReport, dict[str, str]]) -> None:
        self._timing_button.setEnabled(True)
        report, missing = result
        self._timing = {row.piece: row for row in report.pieces}
        s = self._timing_stats
        for entry, prefix in ((True, "e"), (False, "x")):
            for h in (10, 5):
                w = report.windows[(entry, h)]
                s.set_value(f"{prefix}{h}", f"{w.total / w.n:.1f}/{2 * h} · p {w.p:.2f} · "
                            f"n {w.n}" if w.n else "—")
            ten = report.windows[(entry, 10)]
            s.set_value(f"{prefix}d", _money(ten.dollars) if ten.n else "—")
            for k in (1, 5, 20):
                m = report.markouts[(entry, k)]
                s.set_value(f"{prefix}m{k}", f"{m.mean:+.1%} · {m.positive}/{m.n} · "
                            f"p {m.p:.2f}" if m.n else "—")
        totals = report.totals()
        for key, name in (("fills_in", "entry_fill"), ("fills_out", "exit_fill"),
                          ("market", "market"), ("stock", "stock"), ("costs", "costs")):
            s.set_value(key, _money(totals[name]) if name in totals else "—")
        measured = sum(1 for row in report.pieces if not row.reason)
        decided = sum(1 for d in report.decisions if d.better)
        text = (f"{measured} of {len(report.pieces)} pieces and {decided} of "
                f"{len(report.decisions)} decisions measured. Luck averages half the window "
                "(10/20, 5/10); p is the chance of days this good by luck.")
        if measured < len(report.pieces):
            text += " The rest have no bars for their days (often before the source's history)."
        if missing:
            shown = ", ".join(sorted(missing)[:12])
            text += f" No bars for: {shown}{'…' if len(missing) > 12 else ''}."
        self._timing_note.set_text(text)
        self._header.set_status("Timing measured.")
        self._select(self._trips_table.selected_row())

    # -------------------------------------------------------------- held
    def measure_held(self) -> None:
        """Returns as held on the worker thread (module docstring)."""
        source = self._held_source.current()
        self._held_button.setEnabled(False)
        self._header.set_status(f"Measuring returns as held from {source}: every symbol's "
                                "closes, then the account day by day…")
        self._submit_measurement(lambda: self._activity.held(self._market, source),
                                 lambda result: self._render_held(result, source),
                                 self._held_error, self._held_button)

    def _held_error(self, exc: Exception) -> None:
        self._held_button.setEnabled(True)
        self._header.set_status(str(exc), error=True)

    def _render_held(self, result: tuple[HeldReport, dict[str, str]], source: str) -> None:
        self._held_button.setEnabled(True)
        report, missing = result
        s = self._held_stats
        if report.returns is None:
            for key in ("window", "v0", "v1", "in", "out", "twr", "mwr", "gap", "spy_v1",
                        "spy_twr", "spy_mwr", "diff", "carried"):
                s.set_value(key, "—")
            self._held_chart.clear()
            self._held_note.set_text(f"No returns: {report.reason}.")
            self._header.set_status("No stretch of history could be priced.")
            return
        r, v = report.returns, report.value
        dates = v.index
        mine = growth(r.daily, dates[0]).reindex(dates)
        panels = [Panel("Value: yours, and the same dollars in SPY",
                        [*( [Series("SPY, same dollars", report.market.path.to_numpy(),
                                    PALETTE.text_secondary, 1.2, fmt="${:,.0f}")]
                            if report.market is not None and report.market.path is not None
                            else []),
                         Series("Your account", v.to_numpy(), PALETTE.series, 1.8,
                                fmt="${:,.0f}")], axis="money", stretch=3),
                  Panel("Value of $1, time-weighted",
                        [*([Series("SPY", report.market.growth.to_numpy(),
                                   PALETTE.text_secondary, 1.2, fmt="{:.3f}")]
                           if report.market is not None and report.market.growth is not None
                           else []),
                         Series("Yours", mine.to_numpy(), PALETTE.series, 1.8, fmt="{:.3f}")],
                        axis="price", stretch=2, references=[("start", 1.0)]),
                  Panel("Drawdown, time-weighted",
                        [Series("Drawdown", drawdown(mine).to_numpy(), PALETTE.critical, 1.2,
                                fmt="{:.1%}", fill=True)], axis="percent", stretch=1)]
        self._held_chart.set_panels(dates, panels)
        sessions = len(r.daily)
        s.set_value("window", f"{report.start} to {report.end} · {sessions + 1:,} sessions")
        s.set_value("v0", _money(float(v.iloc[0]), signed=False))
        s.set_value("v1", _money(float(v.iloc[-1]), signed=False))
        s.set_value("in", _money(report.deposits, signed=False))
        s.set_value("out", _money(abs(report.withdrawals), signed=False))
        s.set_value("twr", f"{r.twr:+.1%} · {r.twr_annual:+.1%} a year"
                    if r.twr is not None and r.twr_annual is not None else "—")
        s.set_value("mwr", f"{r.mwr:+.1%} a year" if r.mwr is not None else r.mwr_note)
        gap = (r.mwr - r.twr_annual) if r.mwr is not None and r.twr_annual is not None else None
        s.set_value("gap", f"{gap:+.1%} a year ({'helped' if gap > 0 else 'cost'})"
                    if gap is not None else "—")
        m = report.market
        if m is not None:
            s.set_value("spy_v1", _money(m.value_end, signed=False))
            s.set_value("spy_twr", f"{m.twr:+.1%}")
            s.set_value("spy_mwr", f"{m.mwr:+.1%} a year" if m.mwr is not None else m.mwr_note)
            s.set_value("diff", _money(float(v.iloc[-1]) - m.value_end))
        else:
            for key in ("spy_v1", "spy_twr", "spy_mwr", "diff"):
                s.set_value(key, "—")
        s.set_value("carried", f"{report.carried.mean():.1%} on average, at most "
                    f"{report.carried.max():.1%}")
        text = (f"Over {report.start} to {report.end}. Time-weighted: what the holdings did, "
                "deposits and withdrawals left out. Money-weighted: the rate your actual "
                "dollars earned, timing in.")
        gap = unpriced(report)
        if gap is not None:
            text += f" Not priced from {gap.first} until {gap.before}: {gap.why}."
        if report.carried_names:
            text += (" Carried at a last trade price on some days: "
                     + ", ".join(report.carried_names[:8]) + ".")
        if r.stopped:
            text += f" The time-weighted chain stopped: {r.stopped}."
        if m is not None and report.market_basis is PriceBasis.TRADED:     # D38's fallback
            text += f" {m.symbol} on traded closes, so its dividends show as drops."
        if missing:
            text += (f" No closes from {source} for: " + ", ".join(sorted(missing)[:8])
                     + ". Sync them on the Regression page.")
        self._held_note.set_text(text)
        self._header.set_status("Returns as held measured.")

    # -------------------------------------------------------------- import
    def _choose_files(self) -> None:
        paths, _filter = QFileDialog.getOpenFileNames(
            self, "Import your broker's activity history: one file or several",
            self._import_dir, "CSV files (*.csv);;All files (*)")
        if paths:
            self._import_dir = str(Path(paths[0]).parent)
            self.import_files([Path(p) for p in paths])

    def import_files(self, paths: list[Path]) -> None:
        """Import history files (all or none), then reload the page."""
        self._import_button.setEnabled(False)
        self._header.set_status(f"Importing {', '.join(p.name for p in paths)}…")
        self._tasks.submit(lambda: self._import_job(paths),
                           on_done=self._on_imported, on_error=self._on_import_error)

    def _import_job(self, paths: list[Path]) -> list[FileImported]:
        """Worker thread: the import, and whether it changed the history."""
        results = self._activity.import_activity(paths)
        if any(r.summary.added for r in results):
            self._history_version += 1
        return results

    def _on_imported(self, results: list[FileImported]) -> None:
        self._import_button.setEnabled(True)
        added = sum(r.summary.added for r in results)
        parts = [f"{r.summary.name}: {r.summary.added:,} new of {r.summary.rows:,}"
                 + (" (imported before)" if r.seen_before else "") for r in results]
        unrecognized = [w for r in results for w in r.unrecognized]
        text = "Imported. " + "; ".join(parts) + "."
        if unrecognized:
            text += (f" Kept as other, with no effect on P&L ({len(unrecognized)} wordings): "
                     + "; ".join(unrecognized[:5]) + ("…" if len(unrecognized) > 5 else ""))
        self._import_note.set_text(text)
        self._import_reported = True
        if added:
            self._clear_measured()
        self._header.set_status(f"Imported {added:,} new transactions.")
        self.reload()

    def _on_import_error(self, exc: Exception) -> None:
        self._import_button.setEnabled(True)
        if isinstance(exc, ActivityImportError):
            shown = exc.problems[:8]
            more = len(exc.problems) - len(shown)
            self._import_note.set_text("Nothing was imported. " + " ".join(shown)
                                       + (f" … and {more} more." if more else ""))
            self._import_reported = True
            self._header.set_status(f"Nothing was imported: {len(exc.problems)} problems.",
                                    error=True)
            return
        self._error(exc)

    # ---------------------------------------------------------- rendering
    def _render(self, loaded: _Loaded) -> None:
        self._import_button.setEnabled(True)
        history = loaded.transactions
        if not history:
            self._import_note.set_text(_EMPTY)
        elif not self._import_reported:
            self._import_note.set_text(f"{len(history):,} transactions from "
                                       f"{len(loaded.imports)} import"
                                       f"{'s' * (len(loaded.imports) != 1)}. Import more at any "
                                       "time: what's already stored is counted once.")
        self._imports.set_rows([[i.name, i.first_date.isoformat(), i.last_date.isoformat(),
                                 f"{i.rows:,}", f"{i.added:,}"] for i in loaded.imports])
        self._render_checked(loaded)
        self._render_summary(loaded.trips)
        self._trips = sorted(loaded.trips, key=lambda t: (t.opened, t.symbol), reverse=True)
        self._trips_table.set_rows([self._trip_row(t) for t in self._trips])
        self._history.set_rows([[t.trade_date.isoformat(), t.account, t.kind.value, t.symbol,
                                 _units(t.quantity) if t.quantity else "",
                                 f"{t.price:,.2f}" if t.price is not None else "",
                                 (_money(t.amount), _ink(t.amount))]
                                for t in reversed(history)])
        self._history_card.set_subtitle(f"{len(history):,} transactions, newest first")
        self._pieces.set_rows([])
        if history:
            self._header.set_status(
                f"{len(history):,} transactions, {len(loaded.trips)} round trips. "
                + ("Every export is explained." if loaded.replay.reconciled
                   else "Some holdings aren't explained: see Checked against your exports."))
        else:
            self._header.set_status("No history yet: import your broker's activity.")
        if self._trips:      # the newest trip with something closed, else the newest
            first = next((i for i, trip in enumerate(self._trips) if trip.pieces), 0)
            self._trips_table.selectRow(first)

    def _render_checked(self, loaded: _Loaded) -> None:
        replay, checked = loaded.replay, self._checked
        holdings = [h for i in replay.intervals for h in i.holdings]
        explained = sum(h.reconciled for h in holdings)
        checked.set_value("span", f"{replay.first_day} to {replay.last_day}"
                          if replay.first_day else "—")
        checked.set_value("exports", f"{replay.snapshots}" if replay.snapshots
                          else "none imported on Portfolio")
        checked.set_value("holdings", f"{explained} of {len(holdings)}" if holdings else "—")
        checked.set_value("opening", f"{len(replay.opening)}")
        exports = ([replay.opening_cash] if replay.opening_cash else []) + [
            (i.cash_after, i.cash_expected) for i in replay.intervals]
        matched = sum(1 for held, implied in exports
                      if implied is not None and abs(held - implied) <= 0.01 + 1e-9)
        checked.set_value("cash", f"{matched} of {len(exports)} exports" if exports else "—",
                          tone="good" if exports and matched == len(exports) else
                          ("critical" if exports else ""))
        basis = loaded.basis
        checked.set_value("fifo", f"{sum(b.fifo_matches for b in basis)} of {len(basis)}"
                          if basis else "—")
        checked.set_value("average", f"{sum(b.average_matches for b in basis)} of {len(basis)}"
                          if basis else "—")
        lines = [f"At the first export ({replay.first_snapshot}): {g.symbol} held "
                 f"{_units(g.after)}, the history reaches {_units(g.traded)}"
                 for g in replay.opening]
        for interval in replay.intervals:
            for g in interval.gaps:
                lines.append(f"{interval.start.date()} → {interval.end.date()}: {g.symbol} "
                             f"{_units(g.before)} → {_units(g.after)}, traded "
                             f"{_units(g.traded)}, unexplained {g.residual:+,.4g}")
        self._gaps.set_text(" · ".join(lines[:12]) + (" …" if len(lines) > 12 else ""))
        self._gaps.setVisible(bool(lines))
        self._intervals.set_rows([[i.start.date().isoformat(), i.end.date().isoformat(),
                                   (f"{len(i.holdings) - len(i.gaps)}/{len(i.holdings)}",
                                    PALETTE.good if i.reconciled else PALETTE.critical),
                                   self._cash_cell(i)] for i in replay.intervals])

    @staticmethod
    def _cash_cell(interval) -> tuple[str, str] | str:
        if interval.cash_expected is None:
            return "—"
        if interval.cash_reconciled:
            return ("✓ to the cent", PALETTE.good)
        return (f"off {_money(interval.cash_after - interval.cash_expected)}", PALETTE.critical)

    def _render_summary(self, trips: tuple[RoundTrip, ...]) -> None:
        closed = [t for t in trips if t.closed is not None]
        known = [t for t in closed if t.realized is not None]
        s = self._summary
        s.set_value("trips", f"{len(closed)} · {len(trips) - len(closed)}")
        total = sum(t.realized for t in known) if known else None
        s.set_value("realized", _money(total))
        wins = sum(t.realized > 0 for t in known)
        s.set_value("winners", f"{wins} of {len(known)}" if known else "—")
        for side in ("long", "short"):
            group = [t for t in known if t.side == side]
            s.set_value(side, f"{len(group)}, {_money(sum(t.realized for t in group))}"
                        if group else "—")
        s.set_value("income", _money(sum(t.income for t in trips)) if trips else "—")

    def _trip_row(self, t: RoundTrip) -> list:
        end = t.closed or date.today()
        realized = t.realized if t.pieces else None
        ret = t.return_on_invested
        return [t.symbol, t.account.split(" - ")[0], t.side, t.opened.isoformat(),
                t.closed.isoformat() if t.closed else ("open", PALETTE.series),
                f"{(end - t.opened).days:,}",
                _money(t.invested, signed=False), (_money(realized), _ink(realized)),
                (f"{ret:+.1%}" if ret is not None else "—", _ink(ret)),
                _money(t.income) if t.income else ""]

    def _select(self, row: int) -> None:
        if not 0 <= row < len(self._trips):
            self._pieces.set_rows([])
            return
        trip = self._trips[row]
        pieces = (f"{len(trip.pieces)} piece{'s' * (len(trip.pieces) != 1)} closed"
                  if trip.pieces else "nothing closed yet")
        held = f"; {_units(trip.open_units)} still held" if trip.closed is None else ""
        self._pieces_card.set_subtitle(f"{trip.symbol}, {trip.side}, {trip.opened} to "
                                       f"{trip.closed or 'open'}: {pieces}{held}")
        self._pieces.set_rows([[p.opened.isoformat(), p.closed.isoformat(), _units(p.units),
                                f"{p.open_fill:,.2f}" if p.open_fill is not None else "—",
                                f"{p.close_fill:,.2f}" if p.close_fill is not None else "—",
                                f"{p.days_held:,}", (_money(p.pnl), _ink(p.pnl))]
                               for p in trip.pieces])
        self._fill_trip_timing(trip)

    def _fill_trip_timing(self, trip: RoundTrip) -> None:
        rows = [self._timing[p] for p in trip.pieces
                if p in self._timing and not self._timing[p].reason]
        s = self._trip_timing
        for key, name in (("t_in", "entry_fill"), ("t_out", "exit_fill"),
                          ("t_market", "market"), ("t_stock", "stock")):
            values = [getattr(r, name) for r in rows if getattr(r, name) is not None]
            s.set_value(key, _money(sum(values)) if values else "—")
        for key, name, fmt in (("t_mfe", "mfe", "{:+.1%}"), ("t_mae", "mae", "{:+.1%}"),
                               ("t_capture", "capture", "{:.0%}")):
            pairs = [(getattr(r, name), r.piece.units) for r in rows
                     if getattr(r, name) is not None]
            if pairs:
                weight = sum(u for _, u in pairs)
                s.set_value(key, fmt.format(sum(v * u for v, u in pairs) / weight))
            else:
                s.set_value(key, "—")
