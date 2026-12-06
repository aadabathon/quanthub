r"""Short interest: shares sold short and not yet covered (S2, SI, D140).

FINRA collects short positions from broker-dealers twice a month, as of a
settlement date. Massive serves them (``/stocks/v1/short-interest``) with
the average daily volume over the period and the days to cover, which is
short interest over that volume, as Godel shows them. The store keeps
each report as given, upserted by settlement date. The plan serves more
than two years: MSFT's reports from 2017, on 2026-12-04 (D162).

For each report :math:`k`, with :math:`S_k` the shares short:

- **The change** is :math:`S_k - S_{k-1}` and :math:`S_k / S_{k-1} - 1`,
  against the report before.
- **The close** is the last stored close on or before the settlement
  date, for the chart.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

import pandas as pd


@dataclass(frozen=True)
class ShortInterest:
    """One report, as Massive gives it. A field it omits is None."""

    settled: date
    shares: float | None
    avg_daily_volume: float | None
    days_to_cover: float | None


@dataclass(frozen=True)
class ShortInterestRow:
    """One report, with its change and the close (module docstring)."""

    report: ShortInterest
    change: float | None
    change_pct: float | None
    close: float | None


def rows(reports: Sequence[ShortInterest], closes: pd.Series | None) -> list[ShortInterestRow]:
    """Each report, oldest first, with its change and close."""
    ordered = sorted(reports, key=lambda r: r.settled)
    out, before = [], None
    for report in ordered:
        change = change_pct = None
        if before is not None and before.shares is not None and report.shares is not None:
            change = report.shares - before.shares
            change_pct = report.shares / before.shares - 1.0 if before.shares > 0 else None
        close = None
        if closes is not None and not closes.empty:
            usable = closes[closes.index <= pd.Timestamp(report.settled)]
            close = None if usable.empty else float(usable.iloc[-1])
        out.append(ShortInterestRow(report, change, change_pct, close))
        before = report
    return out
