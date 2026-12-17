r"""Daily short volume, off exchange (X, SI, D171).

FINRA publishes, each trading day, the short sales its members report to
its trade reporting facilities: the ADF, and the NYSE's and Nasdaq's
(Carteret, Chicago) facilities. Those take the trades made away from the
exchanges, in alternative trading systems and by wholesalers. Massive
serves the file per ticker (``/stocks/v1/short-volume``), from 2024-02-06,
two years on the free plan.

For a ticker on day :math:`t`, with :math:`S_t` the short volume,
:math:`T_t` FINRA's total volume (every trade reported to those
facilities, short or not), and :math:`V_t` the day's consolidated volume
(every venue, from S3's stored session, else the ticker's stored daily
bars):

- **The ratio,** as served: :math:`r_t = 100\, S_t / T_t`. Its
  denominator is the off-exchange volume, not the day's.
- **The off-exchange share:** :math:`\phi_t = T_t / V_t`, how much of the
  day's volume FINRA's file covers. MSFT's was 35% and 40% on two days of
  December 2026 (``docs/godel-x-design.md``, section 3).
- **Short sales as a share of the whole day** follow:
  :math:`S_t / V_t = \phi_t\, r_t / 100`. A 40% ratio on 45% of the day
  is 18% of the day's volume.

:math:`\phi_t` isn't capped at one: the two volumes come from different
feeds, so a day can read a little over. With no consolidated volume
stored for the day, :math:`\phi_t` is None.

**What it isn't:** short interest (``data/short_interest.py``). A short
sale can be covered the same day, and a market maker's often is, so short
volume counts trades, not positions. Nothing here feeds the desk.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class ShortVolume:
    """One day of FINRA's file for a ticker, as Massive gives it. The
    volumes can be fractional (FINRA's own file has them so)."""

    day: date
    short: float
    exempt: float | None
    total: float
    ratio: float | None               # 100 × short ÷ total, as served


@dataclass(frozen=True)
class ShortVolumeRow:
    """One day with the day's consolidated volume and the shares it gives
    (module docstring)."""

    volume: ShortVolume
    consolidated: float | None
    off_exchange: float | None        # φ: FINRA's total ÷ the day's volume
    of_day: float | None              # short volume ÷ the day's volume


def off_exchange_share(total: float, consolidated: float | None) -> float | None:
    """:math:`\\phi = T / V`, or None without a positive ``consolidated``."""
    if consolidated is None or consolidated <= 0:
        return None
    return total / consolidated


def rows(volumes: Sequence[ShortVolume],
         consolidated: Mapping[date, float]) -> list[ShortVolumeRow]:
    """Each day, oldest first, with its consolidated volume (when stored)
    and the two shares."""
    out = []
    for v in sorted(volumes, key=lambda v: v.day):
        day_volume = consolidated.get(v.day)
        share = off_exchange_share(v.total, day_volume)
        of_day = None if share is None else v.short / day_volume
        out.append(ShortVolumeRow(v, day_volume, share, of_day))
    return out
