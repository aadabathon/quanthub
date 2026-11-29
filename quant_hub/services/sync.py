"""Synchronization planning: what part of a request must actually be fetched.

Pure decision logic over ``data/ranges.py`` interval arithmetic — no I/O, no
broker, no database — so every cache decision the application makes is a
deterministic, unit-testable function of (requested range, covered ranges,
the first day the source serves).

The three outcomes, which the ingestion log always names explicitly:

* ``FULL_HIT``    — the store covers all of the request the source serves;
  zero network.
* ``PARTIAL_HIT`` — the store covers part; fetch only the missing ranges.
* ``MISS``        — nothing relevant is covered; fetch all the source serves.

**What the source doesn't serve.** A provider's plan can stop at a day
that moves forward daily: Massive's free plan serves two years back from
today (D97). Asked for a window entirely before that day, it refuses the
whole request (HTTP 403, checked live 2026-11-28). Asked for one that
straddles it, it quietly returns only what it serves. So a missing range
before ``served_from`` is never fetched: it's listed as ``unserved``, and a
range that straddles the day is fetched from it. Fetching it would fail
the request, or be recorded as covered when nothing came back.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from quant_hub.data.ranges import ONE_DAY, DateRange, floor_day, subtract_ranges


class SyncStatus(Enum):
    FULL_HIT = "full-hit"
    PARTIAL_HIT = "partial-hit"
    MISS = "miss"


@dataclass(frozen=True)
class SyncPlan:
    """The decision for one history request."""

    status: SyncStatus
    requested: DateRange
    missing: tuple[DateRange, ...]  # ranges to fetch, chronological; () on FULL_HIT
    unserved: tuple[DateRange, ...] = ()   # missing, but before what the source serves

    def describe(self) -> str:
        """Log-friendly one-liner, e.g. ``partial-hit (missing 2025-07-01..2026-01-01)``."""
        parts = []
        if self.missing:
            parts.append("missing " + ", ".join(str(r) for r in self.missing))
        if self.unserved:
            parts.append("not served " + ", ".join(str(r) for r in self.unserved))
        return self.status.value + (f" ({'; '.join(parts)})" if parts else "")


def plan_sync(requested: DateRange, covered: list[DateRange],
              served_from: datetime | None = None) -> SyncPlan:
    """Classify a request against existing coverage and list what to fetch:
    nothing before ``served_from``, the first day the source serves, when
    it has one (module docstring)."""
    missing = subtract_ranges(requested, covered)
    unserved: list[DateRange] = []
    servable: DateRange | None = requested
    if served_from is not None:
        first = floor_day(served_from)
        unserved = [DateRange(r.start, min(r.end, first - ONE_DAY))
                    for r in missing if r.start < first]
        missing = [DateRange(max(r.start, first), r.end) for r in missing if r.end >= first]
        servable = (DateRange(max(requested.start, first), requested.end)
                    if requested.end >= first else None)
    if not missing:
        status = SyncStatus.FULL_HIT
    elif missing == [servable]:
        status = SyncStatus.MISS
    else:
        status = SyncStatus.PARTIAL_HIT
    return SyncPlan(status=status, requested=requested, missing=tuple(missing),
                    unserved=tuple(unserved))
