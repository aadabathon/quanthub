r"""The Ratio page's work: two stored prices in, one ratio analysis out (GR1).

**Status: approved 2026-11-30 and built (milestone GR1, D125).** What
building added is in "As built", at the end.

The math is ``models/ratio.py`` (GR1) and R1's alignment and regression.
This service reads the two legs, runs everything the page draws, and hands
back one ``RatioResult``, so every card describes the same sample.

One request
-----------
A numerator A, a denominator B, the window (6M, 1Y, 2Y, 5Y, All), the
frequency, the band window :math:`W` and the Prices basis. Each request
goes through five steps.

1. **Read both legs through ``RegressionService``,** so the two pages
   share one list of stored series and one way of reading them.
   - Only prices are offered: stored bars, and outside series whose unit
     is a level, such as Shiller's price.
   - The private ``_input`` becomes a public ``read(choice, basis)``.
2. **Align them** (``data/aligned.align``), in logs.
   - ``Aligned`` gains ``levels``: each input's level on the calendar, the
     prices the ratio is made of.
   - Today it keeps only the changes.
3. **Analyze the pair** (``models.ratio.analyze_pair``) at the frequency,
   with :math:`W`.
4. **Compute the weekly figure.** For a daily request, the pair is aligned
   weekly too, and the full window's weekly ratio volatility goes beside
   the daily (``models/ratio.py``, section 3).
5. **Run the regression card** through ``RegressionService.run``: A on B,
   in logs, with leads or lags from the closes, over the same window and
   frequency. It carries the fit, β by sampling and the scatter, as the
   Regression page computes them.

Errors
------
Each refusal says what to do:
- **A leg that isn't a price:** a ratio needs two prices.
- **The same series twice.**
- **Fewer than W + 1 periods:** choose a smaller W, a longer window or a
  higher frequency, or sync more history on the Regression page.

API sketch
----------
- **``RatioRequest(numerator, denominator, window, frequency, band_window,
  basis)``.**
- **``RatioService(regression)``:**
  - ``.choices()``: the price series;
  - ``.run(request) -> RatioResult``.
- **``RatioResult``** holds:
  - the ``RatioAnalysis``;
  - the weekly volatility, or None;
  - the regression card's ``RegressionResult``;
  - the data line's facts: each leg's source, basis and dates, the
    calendar, the closes.

Tests
-----
On a temporary store, with synthetic legs:
- ``run`` matches ``analyze_pair`` on the same levels;
- the weekly figure matches a weekly alignment's;
- the regression card is the Regression service's fit of A on B, in logs;
- a non-price leg, the same leg twice, and a short window are refused.

As built (2026-11-30)
---------------------
- **The weekly figure needs only three weeks.** It's one number over the
  window, so W doesn't gate it. A weekly or monthly request has no extra
  figure.
- **``RegressionService.read``** is public now, and the Regression service
  uses it too. ``Aligned`` gained ``levels``.
- **Tests:** ``tests/test_ratio_service.py`` (10). They include
  ``Aligned.levels`` against the inputs on the calendar.

GR2: what the service adds
--------------------------
**Approved 2026-12-01 and built (milestone GR2, D126).**
- **``RatioResult`` gains ``cointegration``.** It's
  ``models.ratio.cointegration`` on the same levels and W: both
  Engle–Granger directions, each leg's ADF, the in-hindsight spread, and
  the causal z now.
- **When the window is too short for a test** (fewer than 60 periods),
  the field is None and carries the reason. The rest of the page still
  draws.

- **As built:** ``RatioResult`` gained ``cointegration`` and
  ``cointegration_note``, with defaults. A test in
  ``tests/test_ratio_service.py`` checks both, the too-short case
  included.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import pandas as pd

from quant_hub.data.aligned import MONTHLY, Aligned, Input, align
from quant_hub.data.return_distribution import PERIODS_PER_YEAR, Frequency, ReturnKind
from quant_hub.data.types import PriceBasis
from quant_hub.models.ratio import (
    BAND_WINDOW,
    BAND_WINDOWS,
    Cointegration,
    RatioAnalysis,
    analyze_pair,
    cointegration,
)
from quant_hub.services.regression import (
    AUTOMATIC,
    WINDOWS,
    InputFact,
    RegressionRequest,
    RegressionResult,
    RegressionService,
    RegressorSpec,
    SeriesChoice,
)

_SHORT = ("choose a smaller W, a longer window or a higher frequency, or sync more "
          "history on the Regression page")


@dataclass(frozen=True)
class RatioRequest:
    numerator: str                       # A, Godel's "Buy"
    denominator: str                     # B, "Sell"
    window: str = "2Y"
    frequency: Frequency = Frequency.DAY
    band_window: int = BAND_WINDOW
    basis: PriceBasis = PriceBasis.ADJUSTED


@dataclass(frozen=True)
class RatioResult:
    """Everything the Ratio page draws, from one alignment of the pair."""

    request: RatioRequest
    aligned: Aligned
    analysis: RatioAnalysis
    weekly_volatility: float | None      # the whole window, weekly, beside a daily request
    regression: RegressionResult | None  # A on B in logs, or None with the reason
    regression_note: str
    inputs: tuple[InputFact, ...]
    cointegration: Cointegration | None = None   # GR2, or None with the reason
    cointegration_note: str = ""


class RatioService:
    """Reads two stored prices, aligns them and analyzes the pair (module
    docstring), through the Regression service's reading and fitting."""

    def __init__(self, regression: RegressionService) -> None:
        self._regression = regression

    def choices(self) -> list[SeriesChoice]:
        """The stored series a ratio can be made of: prices only."""
        return [c for c in self._regression.choices() if c.is_price]

    def run(self, request: RatioRequest) -> RatioResult:
        choices = {c.key: c for c in self.choices()}
        for key in (request.numerator, request.denominator):
            if key not in choices:
                raise ValueError(f"{key!r} isn't a stored price; a ratio needs two prices")
        if request.numerator == request.denominator:
            raise ValueError("a ratio needs two different series")
        if request.window not in WINDOWS:
            raise ValueError(f"unknown window {request.window!r}; one of {list(WINDOWS)}")
        if request.band_window not in BAND_WINDOWS:
            raise ValueError(f"W is one of {BAND_WINDOWS}")
        legs, facts = [], []
        for key in (request.numerator, request.denominator):
            item, fact = self._regression.read(choices[key], request.basis)
            legs.append(item)
            facts.append(fact)
        aligned = self._align(legs, request.window, request.frequency, request.band_window + 1)
        analysis = analyze_pair(aligned.levels, request.band_window,
                                PERIODS_PER_YEAR[request.frequency])
        weekly = None
        if request.frequency is Frequency.DAY:
            try:
                weeks = self._align(legs, request.window, Frequency.WEEK, 3)
                changes = weeks.changes.iloc[:, 0] - weeks.changes.iloc[:, 1]
                weekly = float(changes.std(ddof=1)) * math.sqrt(PERIODS_PER_YEAR[Frequency.WEEK])
            except ValueError:
                weekly = None
        regression, note = None, ""
        try:
            regression = self._regression.run(RegressionRequest(
                request.numerator, (RegressorSpec(request.denominator),), request.window,
                request.frequency, ReturnKind.LOG, AUTOMATIC, basis=request.basis))
        except ValueError as exc:
            note = str(exc)
        test, test_note = None, ""
        try:
            test = cointegration(aligned.levels, request.band_window)
        except ValueError as exc:
            test_note = str(exc)
        return RatioResult(request, aligned, analysis, weekly, regression, note, tuple(facts),
                           test, test_note)

    def _align(self, legs: list[Input], window: str, frequency: Frequency,
               need: int) -> Aligned:
        """The pair's levels and log changes on their common calendar, with
        at least ``need`` periods (W + 1 for the bands)."""
        length = WINDOWS[window]
        end = min(leg.values.index[-1] + pd.offsets.MonthEnd(0) if leg.native == MONTHLY
                  else leg.values.index[-1] for leg in legs)
        start = None if length is None else end - length
        try:
            aligned = align(legs[0], legs[1:], start=start, end=end, frequency=frequency,
                            returns=ReturnKind.LOG)
        except ValueError as exc:
            spans = "; ".join(f"{leg.name} {leg.values.index[0]:%Y-%m-%d} → "
                              f"{leg.values.index[-1]:%Y-%m-%d}" for leg in legs)
            raise ValueError(f"{exc}. Stored: {spans}") from None
        if len(aligned.calendar) < need:
            raise ValueError(f"{len(aligned.calendar)} {frequency.value}s in the window are too "
                             f"few: W needs {need}; {_SHORT}")
        return aligned

