r"""The Regression page's work: stored series in, R1's fits out (R2).

**Status: approved 2026-11-30 and built (milestone R2, D124).** The
choices made in review are marked **Review:**, each kept as proposed.
What building added is in "As built", at the end.

The math is R1's (``data/aligned.py`` and ``models/regression.py``, D120).
This service reads the inputs, runs every fit the page shows, and hands
back one result, so every card describes the same sample.

One request
-----------
A target, up to four regressors, and the settings. Each request goes
through six steps.

1. **Read each input from the local store.**
   - **Daily bars** come through ``WorkstationService``, on the Adjusted
     basis by default. A series stored only as Traded falls back to it,
     as HRH does (D85), and the data line says so. The input's close is
     its source's (``close_for``): 16:00 New York for Massive and IBKR.
   - **Outside series** come through ``ExternalDataService.series``: French's
     factors, FRED's series, Shiller's, Massive's economy data (F1, D145).
     The unit gives the kind (``kind_for_unit``), the frequency gives the
     native frequency, and ``ExternalDataService.timing`` gives the close
     and whether the values are averages. The data line gives a close
     other than 16:00 ("taken 15:30 New York") and a monthly series'
     release lag.
2. **Align them** with ``align``, over the window, at the frequency,
   simple or log.
3. **Build the spreads.** A regressor may be "A − B", two stored prices.
   Its change is A's less B's on the aligned calendar, so QQQ − SPY reads
   as the growth tilt beyond the market (W2's invariance). Both legs must
   be prices. Its close is the legs' common close, or unknown when they
   differ.
4. **Choose the shifts:** automatic from the closes
   (``automatic_shifts``), none, or by hand per regressor (−2…+2).
5. **Run the fits, all from the same changes:**
   - the main fit (``regress_aligned``), its rolling fit at the chosen
     window, and its diagnostics;
   - **β by sampling:** daily plain, daily with the shifts, and weekly
     plain. A row that can't be fitted (fewer than 60 observations) says
     why instead;
   - the Blume line, for a single price regressor;
   - the added-variable points for the scatter (the page's Review C).
6. **Return one ``RegressionResult``.**

Cash
----
The plan had "in excess of cash" taken from French's daily RF. Found while
designing: the stored French files are CRSP's 202609 vintage. They end in
September, two months behind the bars. Requiring RF on every date would
cut the window's last two months.

Excess returns change only α, and only through W2's identity when the
rate is constant: :math:`\alpha_\text{excess} = \alpha - (1 - \sum_j
\beta_j)\,c`, where :math:`c` is the cash rate per period.
- **The target must be a price.** A yield's change isn't a return.
- **The sum runs over the price regressors only,** each over its shifts.
  A spread's legs cancel the rate, and a yield or a factor isn't a price.

**Review (A), approved:** take the cash rate as a constant (the Portfolio page's
"Rate %"), applied to α by that identity with no refit. Rate 0, the
default, gives raw α. The alternative is French's RF, which cuts the
window to its last date.

Fetching history
----------------
The fits read only the store, so the page computes with TWS off.
"Stored daily closes · not live" stays true.

**Review (B), approved:** an explicit "Sync history" action, which the plan didn't
have. It fetches daily bars for the chosen symbols through
``MarketService.get_history``, the caching path the Markets page's "Sync
1Y history" uses: read-only, nothing but historical bars.
- **The sources:**
  - **IBKR, through TWS:** years of history. That's what lifts Massive's
    two-year line, so monthly regressions (60 months) and 252-day windows
    become possible for stocks.
  - **Massive:** up to two years (D116).
- **It runs only on the click,** never on a refit or at launch, and never
  reconnects.
- **A symbol not stored yet** (MSFT, say) is typed in the sync card. Once
  it's synced, it joins the pickers.

The alternative is to keep the page store-only, and sync on the Markets
and Data pages as today. I recommend the action: it's how "the regression
tool using the IBKR API" gets its data without leaving the page.

Errors
------
Each refusal says what to do:
- **Fewer than 60 observations:** choose a longer window or a higher
  frequency, or sync more history. IBKR serves years; Massive two.
- **A monthly series** (Shiller's) at daily or weekly frequency: choose
  monthly.
- **No common dates:** the data line names the input whose dates miss the
  others'.
- **An exact fit** (a regressor that is the target, under another name):
  no diagnostics.

Threading
---------
Every call runs on the TaskRunner. The service holds no Qt objects, and
each call reads the store afresh.

API sketch
----------
- **``choices() -> list[SeriesChoice]``:** every stored daily bar series
  and outside series, each with a key, a label ("SPY", "SPY · ibkr",
  "French · Mkt-RF"), its source and what it is.
- **``RegressorSpec(key, minus=None, shifts=None)``:** a regressor, an
  optional second leg, and a hand override.
- **``RegressionRequest``:** the target key, the regressors, the window
  (6M, 1Y, 2Y, 5Y, All), the frequency, simple or log, the shift mode
  (automatic, none or by hand), the rolling window (63, 126 or 252), the
  basis and the cash rate.
- **``RegressionService(workstation, external_data, market_service)``:**
  - ``.run(request) -> RegressionResult``;
  - ``.sync(symbols, source, start) -> list[str]``, one line per symbol on
    what was stored.
- **``RegressionResult``** holds:
  - the aligned changes, the ``AlignedFit``, the rolling frame and the
    diagnostics;
  - the β-by-sampling rows, and the Blume line;
  - the added-variable points;
  - α in excess of cash;
  - the data line's facts: each input's source, basis and fallback,
    first and last date; the calendar; the shift reasons; the partial
    period; Working's caveat.

Tests
-----
On a temporary store, with synthetic bars and a synthetic French-style
series:
- ``run`` matches ``regress_aligned`` on the same changes;
- the basis fallback is named;
- a spread equals the difference of its legs' changes;
- the automatic shifts follow the closes, and an unknown close gets none,
  with its reason;
- α in excess of cash matches a refit on excess changes, for a constant
  rate (1e-12);
- each refusal above;
- ``sync`` calls ``get_history`` with the source and the Adjusted basis,
  and nothing else touches ``market_service``.

As built (2026-11-30)
---------------------
- **Spreads went into R1's fit,** not around it. ``regress_aligned`` takes
  ``factors``: columns built on the aligned calendar, such as a spread.
  ``AlignedFit`` keeps them (``factors``, ``regressors``), and the
  diagnostics read them. Two helpers joined ``models/regression.py``:
  - ``added_variable``, the scatter's points;
  - ``excess_alpha``, the cash identity.
- **The window ends at the last date every input reaches.** A monthly
  input's month runs to its end.
- **Sync goes through ``get_return_history``:** Adjusted prices, or Traded
  where the source has none.
  - Symbols are upper-cased and de-duplicated.
  - A symbol the source refuses gets its own line; the others still run.
  - The page offers every source except the synthetic one and file
    imports.
- **Tests:** ``tests/test_regression_service.py`` (24), on a temporary
  store with three synthetic stocks, a French-style factor, a FRED-style
  yield and two Shiller-style monthly series.
"""

from __future__ import annotations

import logging
import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime

import numpy as np
import pandas as pd

from quant_hub.data.aligned import (
    DAILY,
    MONTHLY,
    US_CLOSE,
    Aligned,
    Close,
    Input,
    Kind,
    Timing,
    align,
    close_for,
    kind_for_unit,
)
from quant_hub.data.return_distribution import PERIODS_PER_YEAR, Frequency, ReturnKind
from quant_hub.data.types import PriceBasis
from quant_hub.models.regression import (
    MAX_SHIFT,
    ROLLING_WINDOW,
    ROLLING_WINDOWS,
    AlignedFit,
    Diagnostics,
    added_variable,
    automatic_shifts,
    blume,
    diagnostics,
    excess_alpha,
    noise_r2,
    regress_aligned,
)
from quant_hub.providers.massive_economy import LABEL as ECONOMY_LABEL
from quant_hub.providers.massive_economy import SOURCE as ECONOMY
from quant_hub.services.external_data import ExternalDataService
from quant_hub.services.market_service import MarketService
from quant_hub.services.workstation import (
    StoredSeriesSummary,
    WorkstationService,
    newest_first,
)

_logger = logging.getLogger(__name__)

BARS, SERIES = "bars", "series"
DAILY_BARS = "1 day"
MAX_REGRESSORS = 4
"""The page's limit; the math has none."""

WINDOWS: dict[str, pd.DateOffset | None] = {
    "6M": pd.DateOffset(months=6),
    "1Y": pd.DateOffset(years=1),
    "2Y": pd.DateOffset(years=2),
    "5Y": pd.DateOffset(years=5),
    "All": None,
}
AUTOMATIC, NO_SHIFTS, BY_HAND = "automatic", "none", "by hand"
SHIFT_MODES = (AUTOMATIC, NO_SHIFTS, BY_HAND)
SYNC_YEARS = {"1Y": 1, "2Y": 2, "5Y": 5, "10Y": 10}
"""How far back "Sync history" asks, by its span choice."""

_SOURCE_LABEL = {"french": "French", "fred": "FRED", "shiller": "Shiller",
                 ECONOMY: ECONOMY_LABEL}
OUTSIDE_FREQUENCIES = (DAILY, MONTHLY)      # the outside series the pickers list
_NO_SHIFT = "no shift needed: each close is within an hour of the target's, or isn't known"
_MORE_DATA = ("choose a longer window or a higher frequency, or sync more history "
              "(IBKR serves years of daily bars; Massive's plan two)")


def outside_key(source: str, series: str) -> str:
    """An outside series' picker key: "French · ff3.mkt_rf"."""
    return f"{_SOURCE_LABEL.get(source, source)} · {series}"


@dataclass(frozen=True)
class SeriesChoice:
    """One stored series a picker offers. ``key`` is unique and is what
    the picker shows: "SPY", "SPY · ibkr" when two sources hold it, or
    "French · ff3.mkt_rf"."""

    key: str
    kind: str              # BARS or SERIES
    name: str              # the symbol, or the series id
    source: str
    unit: str = "price"    # a bar series is a price; a stored series has its unit
    frequency: str = DAILY
    title: str = ""

    @property
    def is_price(self) -> bool:
        return self.kind == BARS or kind_for_unit(self.unit) is Kind.LEVEL


@dataclass(frozen=True)
class RegressorSpec:
    """A regressor: a series, or a spread ``key`` − ``minus`` of two
    prices, with offsets set by hand (used when the mode is "by hand")."""

    key: str
    minus: str | None = None
    shifts: tuple[int, ...] = ()

    @property
    def name(self) -> str:
        return self.key if self.minus is None else f"{self.key} − {self.minus}"


@dataclass(frozen=True)
class RegressionRequest:
    target: str
    regressors: tuple[RegressorSpec, ...]
    window: str = "2Y"
    frequency: Frequency = Frequency.DAY
    returns: ReturnKind = ReturnKind.SIMPLE
    shift_mode: str = AUTOMATIC
    rolling_window: int = ROLLING_WINDOW
    basis: PriceBasis = PriceBasis.ADJUSTED
    cash_rate: float = 0.0          # a year, as a fraction: 0.04 is 4%


@dataclass(frozen=True)
class InputFact:
    """What one input is, for the data line."""

    key: str
    source: str
    what: str              # "adjusted", "traded", or a series' unit
    note: str              # why the basis differs, a series' timing, or ""
    first: date
    last: date


@dataclass(frozen=True)
class SamplingRow:
    """One row of "β by sampling": each regressor's sum and error, or why
    the row couldn't be fitted."""

    label: str
    observations: int
    betas: dict[str, tuple[float, float]]
    note: str = ""


@dataclass(frozen=True)
class RegressionResult:
    """Everything the page draws, from one set of aligned changes."""

    request: RegressionRequest
    aligned: Aligned
    fit: AlignedFit
    rolling: pd.DataFrame | None
    rolling_note: str
    diagnostics: Diagnostics | None
    diagnostics_note: str
    sampling: tuple[SamplingRow, ...]
    blume: tuple[float, float] | None
    scatter: dict[str, tuple[np.ndarray, np.ndarray]]
    periods_per_year: int
    alpha_excess: float | None       # per period, when a cash rate applies
    shift_reasons: dict[str, str]
    inputs: tuple[InputFact, ...]
    notes: tuple[str, ...]
    noise_r2: float
    prices: frozenset[str] = field(default_factory=frozenset)   # price regressors (no spreads)


class RegressionService:
    """Reads stored series, aligns them and runs R1's fits (module docstring)."""

    def __init__(self, workstation: WorkstationService, external_data: ExternalDataService,
                 market_service: MarketService) -> None:
        self._workstation = workstation
        self._external = external_data
        self._market = market_service

    # ------------------------------------------------------------- choices
    def choices(self) -> list[SeriesChoice]:
        """Every stored daily bar series, a symbol's newest source first
        (``newest_first``), then every daily or monthly outside series."""
        pairs = list(dict.fromkeys(
            (s.symbol, s.source)
            for s in newest_first(self._workstation.stored_series(DAILY_BARS))))
        counts = Counter(symbol for symbol, _ in pairs)
        bars = [SeriesChoice(symbol if counts[symbol] == 1 else f"{symbol} · {source}",
                             BARS, symbol, source)
                for symbol, source in pairs]
        outside = sorted(
            (SeriesChoice(outside_key(row.meta.source, row.meta.series), SERIES,
                          row.meta.series, row.meta.source, row.meta.unit, row.meta.frequency,
                          row.meta.title)
             for row in self._external.catalog()
             if row.meta.frequency in OUTSIDE_FREQUENCIES),
            key=lambda c: c.key)
        return bars + outside

    # ----------------------------------------------------------------- run
    def run(self, request: RegressionRequest) -> RegressionResult:
        """Read, align and fit, as the module docstring's six steps say."""
        choices = {c.key: c for c in self.choices()}
        specs = _validated(request, choices)
        keys = list(dict.fromkeys([request.target, *(k for s in specs for k in
                                                       (s.key, s.minus) if k is not None)]))
        inputs, facts = {}, []
        for key in keys:
            inputs[key], fact = self.read(choices[key], request.basis)
            facts.append(fact)
        start, end = _window(request.window, inputs.values())
        target, regressors = inputs[request.target], [inputs[k] for k in keys[1:]]
        try:
            aligned = align(target, regressors, start=start, end=end,
                            frequency=request.frequency, returns=request.returns)
        except ValueError as exc:
            spans = "; ".join(f"{f.key} {f.first} → {f.last}" for f in facts)
            raise ValueError(f"{exc}. Stored: {spans}") from None
        factors = _factors(aligned, specs)
        closes = {s.name: _spread_close(inputs, s) for s in specs}
        shifts, reasons = _shifts(request.shift_mode, specs, target.close, closes, aligned)
        fit = _fit(aligned, shifts, factors)

        rolling, rolling_note = None, ""
        if fit.fit.observations >= request.rolling_window:
            rolling = fit.rolling(request.rolling_window)
        else:
            rolling_note = (f"{fit.fit.observations} observations are fewer than the "
                            f"{request.rolling_window}-observation window")
        report, report_note = None, ""
        try:
            report = diagnostics(fit)
        except ValueError as exc:
            report_note = str(exc)

        prices = frozenset(s.name for s in specs if s.minus is None and choices[s.key].is_price)
        periods = PERIODS_PER_YEAR[request.frequency]
        alpha_excess = None
        if request.cash_rate and choices[request.target].is_price:
            price_beta = sum(fit.sum(name)[0] for name in prices)
            alpha_excess = excess_alpha(fit.fit.value("alpha"), price_beta,
                                        request.cash_rate / periods)
        only = specs[0].name if len(specs) == 1 else None
        blume_line = blume(*fit.sum(only)) if only in prices else None
        scatter = {s.name: added_variable(fit, s.name) for s in specs}
        notes = _notes(aligned)
        return RegressionResult(
            request, aligned, fit, rolling, rolling_note, report, report_note,
            self._sampling(request, target, regressors, specs, closes), blume_line, scatter,
            periods, alpha_excess, reasons, tuple(facts), notes,
            noise_r2(len(fit.X.columns), request.rolling_window), prices)

    def read(self, choice: SeriesChoice, basis: PriceBasis) -> tuple[Input, InputFact]:
        """One stored series as an aligner's ``Input``, and its facts for the
        data line: bars on ``basis`` (or the one stored), outside series as
        their unit says. The Ratio page reads its legs through this too."""
        if choice.kind == BARS:
            by_basis = {s.basis: s for s in self._workstation.stored_series(DAILY_BARS)
                        if s.symbol == choice.name and s.source == choice.source}
            summary: StoredSeriesSummary = by_basis.get(basis) or next(iter(by_basis.values()))
            note = "" if summary.basis is basis else (
                f"{basis.value} prices not stored, so {summary.basis.value}")
            closes = self._workstation.history(summary, "ALL").closes.astype(float)
            index = pd.DatetimeIndex(closes.index)
            if index.tz is not None:
                index = index.tz_localize(None)
            values = pd.Series(closes.to_numpy(), index=index.normalize())
            item = Input(choice.key, values, Kind.LEVEL, close=close_for(choice.source))
            what = summary.basis.value
        else:
            stored = self._external.series(choice.source, choice.name)
            timing = self._external.timing(choice.source, choice.name)
            item = Input(choice.key, stored.values, kind_for_unit(choice.unit),
                         native=MONTHLY if choice.frequency == MONTHLY else DAILY,
                         close=timing.close, averaged=timing.averaged)
            what, note = choice.unit, _timing_note(timing, choice.frequency)
        fact = InputFact(choice.key, choice.source, what, note,
                         item.values.index[0].date(), item.values.index[-1].date())
        return item, fact

    def _sampling(self, request: RegressionRequest, target: Input, regressors: list[Input],
                  specs: list[RegressorSpec], closes: dict[str, Close | None]
                  ) -> tuple[SamplingRow, ...]:
        """Daily plain, daily with the shifts, and weekly plain (β by
        sampling): the gap between them is the asynchrony, measured."""
        rows = []
        for label, frequency, mode in (("Daily, plain", Frequency.DAY, NO_SHIFTS),
                                       ("Daily, with leads and lags", Frequency.DAY, None),
                                       ("Weekly, plain", Frequency.WEEK, NO_SHIFTS)):
            mode = mode or (BY_HAND if request.shift_mode == BY_HAND else AUTOMATIC)
            try:
                start, end = _window(request.window, [target, *regressors])
                aligned = align(target, regressors, start=start, end=end, frequency=frequency,
                                returns=request.returns)
                factors = _factors(aligned, specs)
                shifts, _ = _shifts(mode, specs, target.close, closes, aligned)
                if mode != NO_SHIFTS and not any(shifts.values()):
                    rows.append(SamplingRow(label, 0, {}, _NO_SHIFT))
                    continue
                fit = _fit(aligned, shifts, factors)
            except ValueError as exc:
                rows.append(SamplingRow(label, 0, {}, str(exc)))
                continue
            rows.append(SamplingRow(label, fit.fit.observations,
                                    {s.name: fit.sum(s.name) for s in specs}))
        return tuple(rows)

    # ---------------------------------------------------------------- sync
    def sync(self, symbols: Sequence[str], source: str, years: int,
             now: datetime | None = None) -> list[str]:
        """Fetch daily bars for ``symbols`` from ``source`` into the store,
        through the caching path the Markets page uses: read-only, run only
        when asked. Adjusted prices, or traded where the source has no
        adjusted ones. One line per symbol on what's stored now."""
        cleaned = [s.strip().upper() for s in symbols if s.strip()]
        if not cleaned:
            raise ValueError("name at least one symbol to sync")
        if years < 1:
            raise ValueError("sync at least a year")
        end = now or datetime.now()
        start = end - pd.DateOffset(years=years)
        lines = []
        for symbol in dict.fromkeys(cleaned):
            try:
                history = self._market.get_return_history(symbol, start.to_pydatetime(), end,
                                                          source)
            except Exception as exc:  # a refused symbol mustn't stop the others
                _logger.warning("sync %s from %s failed: %s", symbol, source, exc)
                lines.append(f"{symbol}: {exc}")
                continue
            if history.offline_reason:
                lines.append(f"{symbol}: {source} is offline ({history.offline_reason}); "
                             "nothing new was stored")
            else:
                lines.append(f"{symbol}: {len(history):,} {history.basis.value} bars, "
                             f"{history.start:%Y-%m-%d} → {history.end:%Y-%m-%d} ({source})")
        return lines


# ------------------------------------------------------------------ helpers
def _validated(request: RegressionRequest, choices: dict[str, SeriesChoice]) -> list[RegressorSpec]:
    if request.target not in choices:
        raise ValueError(f"{request.target!r} isn't stored; sync it or pick another")
    specs = list(request.regressors)
    if not specs:
        raise ValueError("choose at least one regressor")
    if len(specs) > MAX_REGRESSORS:
        raise ValueError(f"at most {MAX_REGRESSORS} regressors")
    if request.window not in WINDOWS:
        raise ValueError(f"unknown window {request.window!r}; one of {list(WINDOWS)}")
    if request.shift_mode not in SHIFT_MODES:
        raise ValueError(f"unknown shift mode {request.shift_mode!r}; one of {SHIFT_MODES}")
    if request.rolling_window not in ROLLING_WINDOWS:
        raise ValueError(f"the rolling window is one of {ROLLING_WINDOWS}")
    if not math.isfinite(request.cash_rate) or not -1 < request.cash_rate < 1:
        raise ValueError("the cash rate must be a yearly rate between -100% and 100%")
    names = [s.name for s in specs]
    if len(set(names)) != len(names):
        raise ValueError("a regressor is listed twice")
    for spec in specs:
        for key in (spec.key, spec.minus):
            if key is not None and key not in choices:
                raise ValueError(f"{key!r} isn't stored; sync it or pick another")
        if spec.key == request.target or spec.minus == request.target:
            raise ValueError(f"{request.target} is the target; it can't be a regressor too")
        if spec.minus is not None:
            if spec.minus == spec.key:
                raise ValueError(f"{spec.name} is zero: a spread needs two different legs")
            if not (choices[spec.key].is_price and choices[spec.minus].is_price):
                raise ValueError(f"{spec.name}: a spread's legs must both be prices")
        if any(not -MAX_SHIFT <= k <= MAX_SHIFT for k in spec.shifts):
            raise ValueError(f"{spec.name}: offsets run from -{MAX_SHIFT} to +{MAX_SHIFT}")
    return specs


def _window(window: str, inputs) -> tuple[pd.Timestamp | None, pd.Timestamp]:
    """The window's start and end: it ends at the last date every input
    reaches (a monthly input's month runs to its end)."""
    ends = []
    for item in inputs:
        last = item.values.index[-1]
        ends.append(last + pd.offsets.MonthEnd(0) if item.native == MONTHLY else last)
    end = min(ends)
    length = WINDOWS[window]
    return (None if length is None else end - length), end


def _factors(aligned: Aligned, specs: list[RegressorSpec]) -> pd.DataFrame:
    changes = aligned.changes
    return pd.DataFrame({s.name: changes[s.key] if s.minus is None
                         else changes[s.key] - changes[s.minus] for s in specs},
                        index=changes.index)


def _spread_close(inputs: dict[str, Input], spec: RegressorSpec) -> Close | None:
    """A regressor's close; a spread's is its legs' common close, or unknown."""
    close = inputs[spec.key].close
    if spec.minus is None:
        return close
    return close if close == inputs[spec.minus].close else None


def _shifts(mode: str, specs: list[RegressorSpec], target_close: Close | None,
            closes: dict[str, Close | None], aligned: Aligned
            ) -> tuple[dict[str, tuple[int, ...]], dict[str, str]]:
    if mode == NO_SHIFTS:
        return {}, {s.name: "none: shifts are off" for s in specs}
    if mode == BY_HAND:
        return ({s.name: s.shifts for s in specs},
                {s.name: ("set by hand: " + ", ".join(f"{k:+d}" for k in s.shifts)
                          if s.shifts else "none, set by hand") for s in specs})
    rule = automatic_shifts(target_close, closes, aligned.calendar)
    return {name: a.offsets for name, a in rule.items()}, {name: a.reason for name, a in rule.items()}


def _fit(aligned: Aligned, shifts: dict[str, tuple[int, ...]], factors: pd.DataFrame) -> AlignedFit:
    try:
        return regress_aligned(aligned, shifts=shifts, factors=factors)
    except ValueError as exc:
        if "a regression needs" in str(exc):
            raise ValueError(f"{exc}: {_MORE_DATA}") from None
        raise


def _timing_note(timing: Timing, frequency: str) -> str:
    """A series' timing for the data line: a daily close other than a
    stock's, and a monthly release lag (F1, D145)."""
    parts = []
    if timing.close is not None and timing.close != US_CLOSE and frequency != MONTHLY:
        place = timing.close.zone.rsplit("/", 1)[-1].replace("_", " ")
        parts.append(f"taken {timing.close.at:%H:%M} {place}")
    if timing.released:
        parts.append(f"released {timing.released}")
    return "; ".join(parts)


def _notes(aligned: Aligned) -> tuple[str, ...]:
    notes = []
    if aligned.partial:
        notes.append(f"the last {aligned.frequency.value} is still in progress "
                     f"(to {aligned.calendar[-1]:%b %d, %Y})")
    for name in aligned.averaged:
        notes.append(f"{name} is made of averages, not closes: its changes are "
                     "smoothed (lag-one autocorrelation near 0.25, Working 1960)")
    return tuple(notes)

