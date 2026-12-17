"""Massive's free float, beside the filed public float (X, DES, D171).

Two measures of a float, answering different questions; neither is
derived from the other.

- **The free float** (Massive, ``/stocks/vX/float``): the shares available
  for public trading, after removing strategic and long-term holders:
  founders, officers, directors and employees, controlling and affiliated
  holders, private equity and venture capital, sovereign funds and
  governments (pensions aside), employee plans and trusts, restricted and
  locked-up shares, cross holdings, and any holder of 5% or more. Pension
  funds, mutual funds, ETFs and other diversified holders count as float.
  A share count, a percent of shares outstanding, and an effective date.
  Massive serves only the latest; the store keeps each one fetched.
- **The public float** (the 10-K's cover page, ``dei:EntityPublicFloat``,
  ``data/description.py``): the dollar value of the shares held by
  non-affiliates, on the last business day of the second fiscal quarter.
  A 5% holder that isn't an affiliate is float here, and not in
  Massive's.

So a gap between them is information, not an error. MSFT's free float on
2026-11-04 was 7,423,966,695 shares, 99.97% of the 7,426,194,552 on its
cover page of 2026-10-22, which Massive served as 100.0%: its largest
holders are diversified funds (``docs/godel-x-design.md``, section 3).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class FreeFloat:
    """One free float as Massive gave it."""

    effective: date
    shares: float
    percent: float | None             # of shares outstanding, as served


#: The definitions, for the Description page's tooltips.
FREE_FLOAT_MEANS = (
    "Massive's free float: the shares that trade freely, leaving out insiders, strategic and "
    "long-term holders, and anyone holding 5% or more; diversified funds count as float")
PUBLIC_FLOAT_MEANS = (
    "The filed public float: the dollar value of shares held by non-affiliates, on the last "
    "business day of the second fiscal quarter")
