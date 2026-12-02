"""The Earnings matrix page's work (EM, D138): a company's statements, its
cover-page share counts and its stored closes, gathered for
``data/earnings_matrix.py``.

- **The statements** come through ``FundamentalsService.statements``. "Show"
  reads the store, and "Fetch from SEC" fetches first, as on the Financials
  page. Enough quarters are kept for the matrix's fiscal years, plus one
  more for the first growth column.
- **The share counts** are the cover page's shares outstanding, already
  among the stored facts.
- **The closes** are the ticker's stored daily bars as quoted (the traded
  basis, D38), from whichever source reaches latest. An adjusted-only
  series serves when it's all there is, and the note says so. Without
  stored bars, the multiples are missing, and the note says to sync them
  on the Regression page.

Runs on the task-worker thread (database, and the network on a fetch).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from quant_hub.data.earnings_matrix import YEARS
from quant_hub.data.types import PriceBasis
from quant_hub.services.fundamentals import CompanyStatements, FundamentalsService
from quant_hub.services.workstation import WorkstationService

DAILY_BARS = "1 day"


@dataclass(frozen=True)
class EarningsMatrixData:
    """What the page builds the matrix and the multiples from."""

    statements: CompanyStatements
    closes: pd.Series | None = field(repr=False)   # as quoted, by date; None without bars
    closes_note: str                               # which series, or why there's none


class EarningsMatrixService:
    def __init__(self, fundamentals: FundamentalsService,
                 workstation: WorkstationService) -> None:
        self._fundamentals = fundamentals
        self._workstation = workstation

    @property
    def has_identity(self) -> bool:
        return self._fundamentals.has_identity

    def load(self, identifier: str, refresh: bool = False,
             years: int = YEARS) -> EarningsMatrixData:
        """The company's statements for ``years`` fiscal years (and one
        more), its share counts and its closes (module docstring)."""
        statements = self._fundamentals.statements(identifier, refresh,
                                                   quarters=4 * (years + 1), years=years)
        closes, note = self._closes(statements.ticker)
        return EarningsMatrixData(statements, closes, note)

    def _closes(self, ticker: str | None) -> tuple[pd.Series | None, str]:
        if not ticker:
            return None, "no ticker to find stored closes by: look the company up by ticker"
        found = [s for s in self._workstation.stored_series(DAILY_BARS)
                 if s.symbol.upper() == ticker.upper()]
        if not found:
            return None, (f"no stored daily closes for {ticker}: sync them on the Regression "
                          "page for the multiples")
        traded = [s for s in found if s.basis is PriceBasis.TRADED]
        best = max(traded or found, key=lambda s: s.last)
        closes = self._workstation.history(best, "ALL").closes.astype(float)
        index = pd.DatetimeIndex(closes.index)
        if index.tz is not None:
            index = index.tz_localize(None)
        closes = pd.Series(closes.to_numpy(), index=index.normalize())
        note = (f"{ticker} closes from {best.source.upper()}, {best.basis.value}, through "
                f"{best.last:%Y-%m-%d}")
        if not traded:
            note += " (no traded prices stored, so adjusted ones)"
        return closes, note
