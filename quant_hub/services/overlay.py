"""The Overlay page's work: up to eight stored prices in, one overlay out (M1).

The math is ``data/overlay.py``. This service reads each chosen series
through ``RegressionService.read``, as the Ratio page does, so the three
pages share one list of stored series and one way of reading them.

- **Only prices are offered:** stored daily bars, and outside series whose
  unit is a level (an index, Shiller's price). A yield's change isn't a
  percentage, and a return series isn't a level.
- **Each bar series is read twice:** on adjusted prices for the changes,
  volatility and drawdown (total return, D38), and on traded prices for
  the Value view and the last price. Where only one basis is stored, both
  read it, and the series' note says so.
- **An outside series** is the same series twice. A monthly one counts 12
  periods a year, and Shiller's are monthly averages of daily closes, not
  closes: the page says so.
"""

from __future__ import annotations

from dataclasses import dataclass

from quant_hub.data.aligned import MONTHLY
from quant_hub.data.overlay import (
    MAX_SERIES,
    MONTHS_PER_YEAR,
    WINDOWS,
    Overlay,
    OverlayInput,
    overlay,
)
from quant_hub.data.stats import TRADING_DAYS_PER_YEAR
from quant_hub.data.types import PriceBasis
from quant_hub.services.regression import (
    BARS,
    InputFact,
    RegressionService,
    SeriesChoice,
)


@dataclass(frozen=True)
class OverlayRequest:
    keys: tuple[str, ...]
    window: str = "1Y"


@dataclass(frozen=True)
class SeriesFacts:
    """What one chosen series is, for the table's notes."""

    key: str
    source: str
    adjusted: InputFact
    traded: InputFact
    monthly: bool
    averaged: bool          # a series of period averages (Shiller's), not closes

    @property
    def note(self) -> str:
        """Why it isn't what was asked for, or ""."""
        notes = [f.note for f in (self.adjusted, self.traded) if f.note]
        if self.averaged:
            notes.append("monthly averages of daily closes, not closes")
        elif self.monthly:
            notes.append("monthly")
        return "; ".join(dict.fromkeys(notes))


@dataclass(frozen=True)
class OverlayResult:
    request: OverlayRequest
    overlay: Overlay
    facts: tuple[SeriesFacts, ...]


class OverlayService:
    """Reads the chosen series and overlays them (module docstring)."""

    def __init__(self, regression: RegressionService) -> None:
        self._regression = regression

    def choices(self) -> list[SeriesChoice]:
        """The stored series an overlay can show: prices only."""
        return [c for c in self._regression.choices() if c.is_price]

    def run(self, request: OverlayRequest) -> OverlayResult:
        if not 1 <= len(request.keys) <= MAX_SERIES:
            raise ValueError(f"choose 1 to {MAX_SERIES} series")
        if len(set(request.keys)) != len(request.keys):
            raise ValueError("each series can be chosen once")
        if request.window not in WINDOWS:
            raise ValueError(f"unknown window {request.window!r}; one of {WINDOWS}")
        choices = {c.key: c for c in self.choices()}
        inputs, facts = [], []
        for key in request.keys:
            if key not in choices:
                raise ValueError(f"{key!r} isn't a stored price; an overlay shows prices")
            choice = choices[key]
            adjusted, adjusted_fact = self._regression.read(choice, PriceBasis.ADJUSTED)
            if choice.kind == BARS:
                traded, traded_fact = self._regression.read(choice, PriceBasis.TRADED)
            else:
                traded, traded_fact = adjusted, adjusted_fact
            monthly = adjusted.native == MONTHLY
            inputs.append(OverlayInput(
                key, adjusted.values, traded.values,
                MONTHS_PER_YEAR if monthly else TRADING_DAYS_PER_YEAR))
            facts.append(SeriesFacts(key, choice.source, adjusted_fact, traded_fact, monthly,
                                     adjusted.averaged))
        return OverlayResult(request, overlay(inputs, request.window), tuple(facts))
