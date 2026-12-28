"""Futures positioning: fetched from the CFTC, stored, and read as a board
(D198).

``data/positioning.py`` has the math and ``docs/positioning-design.md`` the
design.

* ``fetch`` asks for each of the CFTC's two reports in one request: all of
  history the first time, then only the rows changed since the newest one
  held. That row's own moment is asked for again (about 50 rows), so a batch
  that was half posted when it was read is completed. Each report is kept or
  fails alone, and a failure leaves what's stored as it was. Nothing is
  retried.
* ``daily`` is the daily run's fetch, and does nothing until a first ``fetch``
  has stored something.
* ``board`` and ``detail`` read the store only.

A market's **newest report** is judged against its own CFTC report's newest day,
since one of the two can be fetched without the other. A market left out of it
(the CFTC publishes a market only with 20 large traders in it) keeps its last
row, dated, and isn't counted among the extremes.

Runs on the task-worker thread or in a command (network and database).
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, datetime

from quant_hub.data.positioning import (
    COMMODITY,
    FINANCIAL,
    MARKETS,
    SPECULATORS,
    Market,
    Move,
    Panel,
    Report,
    Usual,
    codes,
    find_market,
    is_extreme,
    largest_moves,
    move,
    panel,
    usual_extremes,
    week_before,
    week_of,
)
from quant_hub.providers.cftc import CFTCClient, CFTCError, parse_rows
from quant_hub.storage.bar_store import StorageError
from quant_hub.storage.positioning_store import PositioningStore

_logger = logging.getLogger(__name__)

OLD_AFTER_DAYS = 10          # a report is two to five days old when it's published
MOVES = 5                    # how many of the biggest moves a board names


@dataclass(frozen=True)
class Fetched:
    """What one of the CFTC's two reports' fetch did."""

    report: str                        # FINANCIAL or COMMODITY
    new: int = 0
    revised: int = 0
    refused: tuple[str, ...] = ()      # rows that can't be right, each with why
    failed: str = ""                   # why nothing was fetched, else empty


@dataclass(frozen=True)
class Row:
    """One market on the board."""

    report: Report
    current: bool                      # in its CFTC report's newest day
    rank: float | None                 # the speculators' percentile, None: too few weeks
    weeks: int                         # of the last 156 with a report
    moves: tuple[Move, ...] | None     # each group's week; None with no report a week ago

    @property
    def market(self) -> Market:
        return self.report.market

    @property
    def move(self) -> Move | None:
        """The speculators' week."""
        return self.moves[SPECULATORS] if self.moves else None

    @property
    def extreme(self) -> bool:
        """At a three-year extreme, in the newest report."""
        return self.current and is_extreme(self.rank)


@dataclass(frozen=True)
class Board:
    rows: tuple[Row, ...]              # in ``MARKETS``'s order
    newest: Mapping[str, tuple[date, date]]      # each report's newest day, and when published
    usual: Usual | None                # extremes in a usual week
    old: bool                          # the newest is over ten days old

    @property
    def extremes(self) -> tuple[Row, ...]:
        return tuple(r for r in self.rows if r.extreme)

    @property
    def ranked(self) -> int:
        """The markets that could be extreme: a percentile, in the newest report."""
        return sum(r.current and r.rank is not None for r in self.rows)

    @property
    def biggest_moves(self) -> tuple[Row, ...]:
        """The most bought or sold in a week, over each market's open interest."""
        by_code = {r.market.code: r for r in self.rows if r.current}
        return tuple(by_code[code] for code in largest_moves(
            {code: r.move for code, r in by_code.items()}, MOVES))


class PositioningService:
    def __init__(self, store: PositioningStore, client: CFTCClient | None = None,
                 now: Callable[[], datetime] = datetime.now) -> None:
        self._store = store
        self._client = client or CFTCClient()
        self._now = now

    # --------------------------------------------------------------- fetch
    def fetch(self) -> list[Fetched]:
        """Each report's changed rows (module docstring); one result each."""
        return [self._fetch(report) for report in (FINANCIAL, COMMODITY)]

    def _fetch(self, report: str) -> Fetched:
        try:
            rows = self._client.rows(report, self._store.changed_through(codes(report)))
            reports, refused = parse_rows(report, rows)
            saved = self._store.save(reports)
        except (CFTCError, StorageError) as exc:
            _logger.warning("positioning, %s: %s", report, exc)
            return Fetched(report, failed=str(exc))
        for line in refused:
            _logger.warning("positioning, refused: %s", line)
        return Fetched(report, saved.new, saved.revised, tuple(refused))

    def daily(self) -> list[Fetched]:
        """The daily run's fetch: nothing before the first one of yours."""
        return [] if self._store.is_empty() else self.fetch()

    # ---------------------------------------------------------------- read
    def board(self) -> Board | None:
        """Every market with a report stored; None when there are none."""
        recent = self._store.recent()
        table = panel(self._store.speculator_shares())
        if not recent or table is None:
            return None
        newest = {}
        for name in (FINANCIAL, COMMODITY):
            last = [recent[code][-1] for code in codes(name) if code in recent]
            if last:
                day = max(r.day for r in last)
                newest[name] = (day, max(r.published for r in last if r.day == day))
        rows = tuple(_row(recent[m.code], newest[m.report][0], table)
                     for m in MARKETS if m.code in recent)
        latest = max(day for day, _published in newest.values())
        oldest = min(day for day, _published in newest.values())
        return Board(rows, newest, usual_extremes(table, week_of(latest)),
                     (self._now().date() - oldest).days > OLD_AFTER_DAYS)

    def detail(self, name: str) -> tuple[Market, Row | None]:
        """The market ``name`` names (``data.positioning.find_market``), and its
        row, or None when no report of it is stored."""
        market = find_market(name)
        board = self.board()
        rows = board.rows if board is not None else ()
        return market, next((r for r in rows if r.market == market), None)


def _row(reports: list[Report], newest: date, table: Panel) -> Row:
    now = reports[-1]
    then = week_before(reports, now)
    rank, weeks = table.at(now.code, now.day)
    return Row(now, now.day == newest, rank, weeks,
               None if then is None else tuple(move(then, now, g) for g in range(5)))
