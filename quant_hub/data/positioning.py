r"""Futures positioning: who holds each side, and how unusual that is (D198).

The CFTC reports, for each futures market, how many contracts each kind of
trader is long and short, options counted at their futures equivalent.
``docs/positioning-design.md`` has the design; this module has the 50 markets
and the math, pure, on numbers already fetched.

**1. The nets sum to zero.** Group :math:`g` is long :math:`L_g`, short
:math:`S_g`, and holds :math:`P_g` of both sides at once (spreads). Every
contract has one buyer and one seller, so each side adds up to the open
interest :math:`O`:

    sum_g (L_g + P_g) = O = sum_g (S_g + P_g),  so  sum_g N_g = 0,  N_g = L_g - S_g.

So whoever is on a crowd's other side is in the same row, and a row that
doesn't add up is wrong. The CFTC rounds each figure to a whole contract (an
option counts as a fraction of a future). A side is at most nine figures (five
groups' positions, four groups' spreads) set against one more, each off by at
most a half, so an honest row is out by at most 10 x 1/2 = 5: ``ROUNDING``.

**2. The share.** ``n = N / O``, a fraction of the open interest, puts corn and
the S&P 500 on one scale. One group, small traders, holds what no large trader
reports, and has no spreads. Nor do producers and merchants.

**3. What a group bought.** From a report ``s`` to a later one ``t``, writing
``N_t = n_t O_t`` and adding and subtracting ``n_t O_s``:

    n_t - n_s = (N_t - N_s) / O_s  -  n_t (O_t - O_s) / O_s.

The first part is contracts the group bought, over the open interest it
started from (``Move.bought``). The second is open interest moving under a
position that didn't (``Move.drift``). It matters when contracts expire: the
stock indices' open interest falls by about a fifth in a quarterly expiry week,
so a share can jump with no trade made. The identity is exact.

A week runs from the last report at least ``WEEK_DAYS`` before (reports came on
Tuesdays, and since December 2026 on Mondays and Wednesdays, a holiday moving
one by a day). One more than ``OLDEST_BASE`` days back isn't a week, and there's no
move.

**4. How unusual: the percentile.** The reports now come twice a week, so a
window counts weeks, not reports: the last report of each of the ``WINDOW`` =
156 calendar weeks (Monday to Sunday) ending with today's, today included. With
``b`` of its ``m`` weeks below today's share and ``e`` equal to it,

    p = (b + e / 2) / m,

the mid-rank: a tie counts as half below. It needs ``m >= FEWEST`` = 150, a
three-year window with at most six weeks missing. Else there's no percentile.

**5. How often "extreme" happens anyway.** Extreme is ``p <= 0.05`` or
``p >= 0.95``. If the weeks were independent draws, today's rank would be
uniform over the window's ``m`` places. Eight ranks at each end pass when
``m`` = 156 (``(k + 1/2) / 156 <= 0.05`` for ``k`` = 0 to 7), so 16 / 156 =
10.3% of readings would be extreme.

They aren't independent. One week's share correlates 0.96 to 0.97 with the
next's, and such a series drifts to the edge of its own window and stays: it's
extreme 16 to 18% of the time (the tests simulate both). So a count of extreme
markets means little alone. ``usual_extremes`` counts them in each of the
``USUAL_WEEKS`` = 522 weeks (ten years) before this one, each against its own
window, and gives the median and the counts that hold nine weeks in ten.

**What it assumes**

* **A group is who the CFTC says it is.** It sorts traders by what they told
  it, and moving one to another group shifts both with no trade made.
* **Older history is softer.** 2006's traders were sorted years later.
* **Speculators are leveraged funds** in the financial report and **managed
  money** in the commodity one. A short isn't always a bet: many leveraged
  funds own Treasuries and sell futures against them.
* **It describes, and doesn't predict** (the design, section 3).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np

FINANCIAL, COMMODITY = "financial", "commodity"      # the CFTC's two reports
# Each report's five groups, in the order every tuple here keeps.
GROUPS = {
    FINANCIAL: ("Dealers", "Asset managers", "Leveraged funds", "Other large traders",
                "Small traders"),
    COMMODITY: ("Producers and merchants", "Swap dealers", "Managed money",
                "Other large traders", "Small traders"),
}
SPECULATORS = 2              # their place in both reports' groups
ROUNDING = 5                 # contracts a side may be out by (section 1)
WEEK_DAYS = 7
OLDEST_BASE = 14             # days: an older report isn't a week ago (section 3)
WINDOW = 156                 # weeks: three years (section 4)
FEWEST = 150
LOW, HIGH = 0.05, 0.95       # extreme at or past these (section 5)
USUAL_WEEKS = 522            # ten years
_NEW_YORK = ZoneInfo("America/New_York")


class PositioningError(ValueError):
    """A report that can't be right, or a market that isn't one of the 50."""


@dataclass(frozen=True)
class Market:
    code: str                # the CFTC's contract market code, which outlives its names
    name: str
    group: str               # one of the nine, "Stock indices" to "Livestock"
    report: str              # FINANCIAL or COMMODITY

    @property
    def speculators(self) -> str:
        return GROUPS[self.report][SPECULATORS]


def _markets(report: str, group: str, *markets: tuple[str, str]) -> tuple[Market, ...]:
    return tuple(Market(code, name, group, report) for code, name in markets)


# In the board's order. "Consolidated" codes (ending in +) count the CFTC's
# big and small contracts on one index together.
MARKETS = (
    *_markets(FINANCIAL, "Stock indices",
              ("13874+", "S&P 500"), ("20974+", "Nasdaq-100"), ("239742", "Russell 2000"),
              ("12460+", "Dow Jones"), ("244041", "MSCI EAFE"),
              ("244042", "MSCI emerging markets"), ("1170E1", "VIX")),
    *_markets(FINANCIAL, "Rates",
              ("045601", "Fed funds"), ("134741", "3-month SOFR"), ("042601", "2-year note"),
              ("044601", "5-year note"), ("043602", "10-year note"),
              ("043607", "Ultra 10-year note"), ("020601", "Treasury bond"),
              ("020604", "Ultra Treasury bond")),
    *_markets(FINANCIAL, "Currencies",
              ("098662", "US dollar index"), ("099741", "Euro"), ("097741", "Japanese yen"),
              ("096742", "British pound"), ("092741", "Swiss franc"),
              ("090741", "Canadian dollar"), ("232741", "Australian dollar"),
              ("112741", "New Zealand dollar"), ("095741", "Mexican peso"),
              ("102741", "Brazilian real")),
    *_markets(FINANCIAL, "Crypto", ("133741", "Bitcoin"), ("146021", "Ether")),
    *_markets(COMMODITY, "Energy",
              ("067651", "WTI crude oil"), ("06765T", "Brent crude oil (New York)"),
              ("023651", "Natural gas"), ("111659", "Gasoline"), ("022651", "Heating oil")),
    *_markets(COMMODITY, "Metals",
              ("088691", "Gold"), ("084691", "Silver"), ("076651", "Platinum"),
              ("075651", "Palladium"), ("085692", "Copper")),
    *_markets(COMMODITY, "Grains",
              ("002602", "Corn"), ("001602", "Wheat, soft red (Chicago)"),
              ("001612", "Wheat, hard red (Kansas City)"), ("005602", "Soybeans"),
              ("026603", "Soybean meal"), ("007601", "Soybean oil")),
    *_markets(COMMODITY, "Softs",
              ("083731", "Coffee"), ("080732", "Sugar"), ("073732", "Cocoa"),
              ("033661", "Cotton")),
    *_markets(COMMODITY, "Livestock",
              ("057642", "Live cattle"), ("061641", "Feeder cattle"), ("054642", "Lean hogs")),
)
BY_CODE: Mapping[str, Market] = {m.code: m for m in MARKETS}


def codes(report: str) -> tuple[str, ...]:
    """The markets one of the CFTC's two reports covers."""
    return tuple(m.code for m in MARKETS if m.report == report)


def find_market(text: str) -> Market:
    """The market ``text`` names: its code, its whole name, or a part of just
    one name. A ``PositioningError`` says which it could be."""
    wanted = " ".join(text.split()).casefold()
    if not wanted:
        raise PositioningError("name a market, e.g. gold")
    for m in MARKETS:
        if wanted in (m.code.casefold(), m.name.casefold()):
            return m
    found = [m for m in MARKETS if wanted in m.name.casefold()]
    if len(found) == 1:
        return found[0]
    if found:
        raise PositioningError(f"{text!r} could be {', '.join(m.name for m in found)}")
    raise PositioningError(f"no market here is called {text!r}: the board lists all "
                           f"{len(MARKETS)}")


# --------------------------------------------------------------- one report
@dataclass(frozen=True)
class Report:
    """One market's positions on one day, in contracts. The tuples follow
    ``GROUPS``; a group with no spreads has 0. A report that doesn't balance
    (section 1) can't be made."""

    code: str
    day: date                         # the day the positions are of
    open_interest: int
    longs: tuple[int, ...]
    shorts: tuple[int, ...]
    spreads: tuple[int, ...]
    top_long: float | None            # the four largest net positions, over open interest
    top_short: float | None
    posted: str                       # when the CFTC first posted the row, and last changed
    changed: str                      # it: UTC, as it writes them (they sort as text)

    def __post_init__(self) -> None:
        if self.code not in BY_CODE:
            raise PositioningError(f"{self.code!r} isn't one of the {len(MARKETS)} markets")
        what = f"{BY_CODE[self.code].name}, {self.day}"
        if any(len(side) != 5 for side in (self.longs, self.shorts, self.spreads)):
            raise PositioningError(f"{what}: five groups are needed")
        if self.open_interest <= 0:
            raise PositioningError(f"{what}: open interest is {self.open_interest:,}")
        if min(*self.longs, *self.shorts, *self.spreads) < 0:
            raise PositioningError(f"{what}: a position is below zero")
        for name, side in (("longs", self.longs), ("shorts", self.shorts)):
            total = sum(side) + sum(self.spreads)
            if abs(total - self.open_interest) > ROUNDING:
                raise PositioningError(f"{what}: {name} and spreads add up to {total:,}, and "
                                       f"open interest is {self.open_interest:,}")
        for share in (self.top_long, self.top_short):
            if share is not None and not 0 <= share <= 1:
                raise PositioningError(f"{what}: the four largest hold {share:.0%}")

    @property
    def market(self) -> Market:
        return BY_CODE[self.code]

    @property
    def nets(self) -> tuple[int, ...]:
        return tuple(long - short for long, short in zip(self.longs, self.shorts))

    @property
    def shares(self) -> tuple[float, ...]:
        """Each group's net over the open interest (section 2)."""
        return tuple(net / self.open_interest for net in self.nets)

    @property
    def published(self) -> date:
        """The New York day the CFTC posted it."""
        return datetime.fromisoformat(self.posted).astimezone(_NEW_YORK).date()

    def other_side(self) -> int | None:
        """The group that holds the most against the speculators; None when
        they're flat."""
        nets = self.nets
        crowd = nets[SPECULATORS]
        if crowd == 0:
            return None
        against = [-net if crowd > 0 else net for net in nets]
        largest = max(range(5), key=against.__getitem__)
        return largest if against[largest] > 0 else None


@dataclass(frozen=True)
class Move:
    """One group's week (section 3): ``then``'s report to ``now``'s."""

    since: date
    share_then: float
    bought: float                     # over the open interest it started from
    drift: float                      # open interest moving under the position
    longs: int                        # added, or cut when below zero
    shorts: int                       # added, or covered when below zero

    @property
    def change(self) -> float:
        """The share's change: ``bought + drift``, exactly."""
        return self.bought + self.drift


def move(then: Report, now: Report, group: int = SPECULATORS) -> Move:
    """What ``group`` did between two reports of one market (section 3)."""
    if then.code != now.code or then.day >= now.day:
        raise PositioningError("a move needs two reports of one market, the older first")
    base = then.open_interest
    return Move(then.day, then.shares[group],
                (now.nets[group] - then.nets[group]) / base,
                -now.shares[group] * (now.open_interest - base) / base,
                now.longs[group] - then.longs[group], now.shorts[group] - then.shorts[group])


def week_before(reports: Iterable[Report], now: Report) -> Report | None:
    """The last report at least a week before ``now``, or None when that's
    more than ``OLDEST_BASE`` days (section 3)."""
    earlier = [r for r in reports if r.day <= now.day - timedelta(days=WEEK_DAYS)]
    base = max(earlier, key=lambda r: r.day, default=None)
    return base if base is not None and (now.day - base.day).days <= OLDEST_BASE else None


# ------------------------------------------------------------ three years
def week_of(day: date) -> int:
    """The number of ``day``'s calendar week, Monday to Sunday. Day 1 of
    ``date.toordinal`` is a Monday."""
    return (day.toordinal() - 1) // 7


@dataclass(frozen=True)
class Panel:
    """Each market's last share of each week: a row a week, a column a market,
    NaN where it has no report. ``ranks`` is section 4's percentile of each
    cell in its own window, NaN with too few weeks, and ``weeks`` how many
    the window holds."""

    first: int                        # week_of the first row
    codes: tuple[str, ...]
    shares: np.ndarray
    ranks: np.ndarray
    weeks: np.ndarray

    def at(self, code: str, day: date) -> tuple[float | None, int]:
        """``code``'s percentile in ``day``'s week, or None, and the weeks
        it rests on."""
        row, column = week_of(day) - self.first, self.codes.index(code)
        rank = float(self.ranks[row, column])
        return (None if np.isnan(rank) else rank), int(self.weeks[row, column])


def panel(rows: Iterable[tuple[str, date, float]]) -> Panel | None:
    """The panel of ``(code, day, share)`` rows, in any order; None of none."""
    last: dict[tuple[str, int], tuple[date, float]] = {}
    for code, day, share in rows:
        key = (code, week_of(day))
        if key not in last or day > last[key][0]:
            last[key] = (day, share)
    if not last:
        return None
    names = tuple(sorted({code for code, _week in last}))
    column = {code: i for i, code in enumerate(names)}
    first = min(week for _code, week in last)
    shares = np.full((max(week for _code, week in last) - first + 1, len(names)), np.nan)
    for (code, week), (_day, share) in last.items():
        shares[week - first, column[code]] = share
    ranks, weeks = percentiles(shares)
    return Panel(first, names, shares, ranks, weeks)


def percentiles(shares: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Section 4's mid-rank of every cell among the ``WINDOW`` rows ending
    with its own, and how many of those have a value. A NaN compares false,
    so a missing week counts for nothing."""
    ranks = np.full(shares.shape, np.nan)
    weeks = np.zeros(shares.shape, dtype=int)
    for t, today in enumerate(shares):
        window = shares[max(0, t - WINDOW + 1):t + 1]
        weeks[t] = np.isfinite(window).sum(axis=0)
        enough = np.isfinite(today) & (weeks[t] >= FEWEST)
        rank = (window < today).sum(axis=0) + (window == today).sum(axis=0) / 2
        ranks[t, enough] = rank[enough] / weeks[t, enough]
    return ranks, weeks


def is_extreme(rank: float | None) -> bool:
    return rank is not None and (rank <= LOW or rank >= HIGH)


@dataclass(frozen=True)
class Usual:
    """How many markets are extreme in a usual week (section 5)."""

    middle: int                       # the median
    low: int                          # nine weeks in ten have this many
    high: int                         # to this many
    weeks: int                        # counted


def usual_extremes(table: Panel, week: int) -> Usual | None:
    """The counts over the ``USUAL_WEEKS`` before ``week`` that have a
    percentile; None with fewer than ``FEWEST`` of them."""
    ranks = table.ranks[max(0, week - table.first - USUAL_WEEKS):max(0, week - table.first)]
    ranks = ranks[np.isfinite(ranks).any(axis=1)]
    if len(ranks) < FEWEST:
        return None
    counts = ((ranks <= LOW) | (ranks >= HIGH)).sum(axis=1)
    # Counts that happened, not an average of two.
    low, middle, high = np.quantile(counts, [0.05, 0.5, 0.95], method="inverted_cdf")
    return Usual(int(middle), int(low), int(high), len(ranks))


def largest_moves(moves: Mapping[str, Move | None], count: int) -> Sequence[str]:
    """The codes whose speculators bought or sold the most, over each market's
    open interest, largest first."""
    moved = [(abs(m.bought), code) for code, m in moves.items() if m is not None and m.bought]
    return [code for _size, code in sorted(moved, key=lambda pair: (-pair[0], pair[1]))[:count]]
