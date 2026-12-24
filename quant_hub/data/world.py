r"""Countries, regions and commodities through US-listed funds (World, D177).

Godel's WEI and GLCO on Massive's stored sessions (S3, D142). The design,
with every choice and its reason, is ``docs/godel-world-design.md``. This
module holds the list and the math: no network, no store.

1. The list
-----------
``FUNDS``: one fund per country or commodity, 51 of them. A country or a
commodity is in when Godel has it, or when its fund averaged at least
1,000 trades a session over the stored sessions of 2026-12-02 and 03. Each
fund's index and fee were read at its issuer on ``CHECKED``, except:

- **EWY's index** is from BlackRock's prospectus supplement of 2026-10-23
  (in effect about 2026-11-09). Its own page didn't name the index.
- **PPLT's and PALL's fees** are from their September 2026 10-Qs.
- **Teucrium's four** quote no single fee: theirs is the annualized
  expense ratio for the first nine months of 2026, from their 10-Q.

2. What a stand-in gets wrong
-----------------------------
**It's a dollar return.** A foreign share worth :math:`P` in its own
currency, itself worth :math:`e` dollars, is worth :math:`V = Pe` here, so
over any interval

.. math:: 1 + r_{usd} = (1 + r_{local})(1 + r_{fx}).

A market up 30% whose currency fell 10% is up 17%, not 20%.

**Its day isn't its market's day.** New York closes :math:`g` hours after
the fund's market: 14.5 for Tokyo in winter, 4.5 for London. Suppose news
arrives evenly, so the log price is a random walk with daily standard
deviation :math:`\sigma`. The fund's day and the market's share
:math:`24 - g` hours. So their correlation is :math:`(24 - g)/24` (40% for
Tokyo, 81% for London), and their difference is one :math:`g`-hour stretch
less another, with standard deviation :math:`\sigma\sqrt{2g/24}`
(1.10σ, 0.61σ). Over :math:`k` sessions the move grows as
:math:`\sqrt{k}` and that difference doesn't, so a month or a year
compares well and a day doesn't. News comes unevenly, so these are sizes,
not estimates (``overlap_correlation``, ``gap_spread``).

**Futures funds roll.** With the spot price :math:`S`, a contract maturing
in :math:`\tau` years costs :math:`F = S e^{c\tau}`: :math:`c` is what the
curve charges a year, positive in contango. As time passes with :math:`c`
steady, and the fund earning interest :math:`i` less its fee :math:`f`,

.. math:: \Delta\ln V = \Delta\ln S - c\,\Delta t + (i - f)\,\Delta t.

At 2% a month with spot flat, a year loses :math:`1.02^{-12} - 1`, 21%.

**Fees** leave :math:`e^{-fT}` of the value after :math:`T` years.

3. A change counts distributions
--------------------------------
Let :math:`t` be the session shown, :math:`c_t` its close as traded, and
:math:`p` the session a column compares with, its *anchor*
(``anchor``). A fund's price drops by its distribution on the ex-date,
though its holder lost nothing. With :math:`D_e` the cash that went ex on
day :math:`e`, and :math:`s(a, b)` the split factor that puts a price of
day :math:`a` on day :math:`b`'s scale (``market_summary.split_factor``),

.. math:: r = \frac{c_t + \sum_{p < e \le t} D_e\, s(e, t)}{c_p\, s(p, t)} - 1.

- **The cash counts once and isn't reinvested,** so it needs no price but
  the anchor's. Reinvesting would add about the yield times the growth
  since the ex-date: 0.8% for an 8% payment then a 10% rise.
- **The cash is as declared,** scaled here. Massive's split-adjusted
  amount is on today's scale, and an older session needs its own.

The anchors, as the Prices page's windows (D133): the session before
:math:`t`; the last one on or before :math:`t` less 7 days, and less a
month; and the last of the year before. **An anchor that isn't stored
gives no change,** never a nearer session's under the wrong name.

4. The 52-week position
-----------------------
On the same footing, each of the year's closes less the cash paid since:

.. math:: x_s = c_s\, s(s, t) - \sum_{s < e \le t} D_e\, s(e, t),
   \qquad \text{position} = \frac{x_t - \min x}{\max x - \min x}.

If :math:`m` of the year's :math:`N` sessions are missing, and any is as
likely as another to hold the high or the low, the chance of having missed
one of the two is about :math:`2m/N`. So there's no position when more than
``MAX_MISSING`` are missing: 5 of 251 is 4%.

5. The colors
-------------
The Heatmap's nine bins (D143), whose edges are for one day. A random
walk's spread grows as :math:`\sqrt{k}`, so a column over :math:`k`
sessions uses them times :math:`\sqrt{k}` (``tint``, ``edges``). A deep
blue is then an equally unusual move in every column.

**Not computed:** any average of the funds. Massive's terms bar using its
data to calculate an index.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from quant_hub.data.dividends import DividendRecord
from quant_hub.data.heatmap import BIN_EDGES, change_bin
from quant_hub.data.insiders import months_before
from quant_hub.data.market_summary import Split, split_factor
from quant_hub.data.trading_calendar import last_session, trading_days

#: When the indexes and fees below were read.
CHECKED = date(2026, 12, 23)
#: A row with fewer trades than this in the session is marked thin: its
#: close, the last trade, can be hours old.
THIN_TRADES = 1000
#: The most of the year's sessions missing for a 52-week position (section 4).
MAX_MISSING = 5

EQUITY, HELD, FUTURES = "equity", "metal held", "futures"

REGIONS, AMERICAS, EUROPE = "Regions", "Americas", "Europe"
ASIA_PACIFIC, AFRICA_MIDDLE_EAST = "Asia-Pacific", "Africa and Middle East"
BROAD, ENERGY, METALS, AGRICULTURE = "Broad", "Energy", "Metals", "Agriculture"
INDICES, COMMODITIES = "Indices", "Commodities"
#: Each view's groups, in the board's order.
VIEWS: Mapping[str, tuple[str, ...]] = {
    INDICES: (REGIONS, AMERICAS, EUROPE, ASIA_PACIFIC, AFRICA_MIDDLE_EAST),
    COMMODITIES: (BROAD, ENERGY, METALS, AGRICULTURE)}


@dataclass(frozen=True)
class Fund:
    """One row of the list (section 1)."""

    ticker: str
    group: str
    name: str              # the row's name: "Japan", "Natural gas"
    title: str             # the fund's
    holds: str             # its index, or what it holds
    kind: str              # EQUITY, HELD or FUTURES
    fee: float             # a year, as a fraction
    currency: str = ""     # what its holdings mostly trade in; "" for no single one
    stands_for: str = ""   # Godel's row; "" when Godel has none
    note: str = ""


def _ishares(ticker: str, group: str, name: str, index: str, fee: float, currency: str,
             stands_for: str = "", market: str = "", note: str = "") -> Fund:
    """An iShares MSCI country fund: "iShares MSCI <market> ETF"."""
    return Fund(ticker, group, name, f"iShares MSCI {market or name} ETF", index, EQUITY, fee,
                currency, stands_for, note)


_SEVERAL_MONTHS = ("It holds several delivery months, so it moves less than the front month. Its "
                   "fee is the expense ratio for the first nine months of 2026, annualized.")

FUNDS: tuple[Fund, ...] = (
    Fund("ACWI", REGIONS, "World", "iShares MSCI ACWI ETF", "MSCI ACWI", EQUITY, 0.0030,
         note="Developed and emerging markets, the US included."),
    Fund("EFA", REGIONS, "Developed, ex US", "iShares MSCI EAFE ETF", "MSCI EAFE", EQUITY, 0.0031,
         note="MSCI EAFE leaves out Canada too."),
    Fund("EEM", REGIONS, "Emerging", "iShares MSCI Emerging Markets ETF",
         "MSCI Emerging Markets", EQUITY, 0.0072, note="MSCI counts South Korea as emerging."),
    Fund("EZU", REGIONS, "Euro area", "iShares MSCI Eurozone ETF", "MSCI EMU", EQUITY, 0.0050,
         "EUR", "the Euro STOXX 50"),

    Fund("SPY", AMERICAS, "United States", "State Street SPDR S&P 500 ETF Trust", "S&P 500",
         EQUITY, 0.000945, "USD", "the S&P 500"),
    _ishares("EWC", AMERICAS, "Canada", "MSCI Canada Custom Capped", 0.0050, "CAD",
             "the S&P/TSX Composite"),
    _ishares("EWW", AMERICAS, "Mexico", "MSCI Mexico IMI 25/50", 0.0050, "MXN", "the S&P/BMV IPC"),
    _ishares("EWZ", AMERICAS, "Brazil", "MSCI Brazil 25/50", 0.0059, "BRL", "the Ibovespa"),
    _ishares("ECH", AMERICAS, "Chile", "MSCI Chile IMI 25/50", 0.0059, "CLP"),
    Fund("ARGT", AMERICAS, "Argentina", "Global X MSCI Argentina ETF",
         "MSCI All Argentina 25/50", EQUITY, 0.0059, "", "the S&P Merval",
         "It holds companies with economic exposure to Argentina, most of them listed in the US."),

    _ishares("EWU", EUROPE, "United Kingdom", "MSCI United Kingdom", 0.0050, "GBP",
             "the FTSE 100"),
    _ishares("EWG", EUROPE, "Germany", "MSCI Germany", 0.0049, "EUR", "the DAX"),
    _ishares("EWQ", EUROPE, "France", "MSCI France", 0.0050, "EUR", "the CAC 40"),
    _ishares("EWI", EUROPE, "Italy", "MSCI Italy 25/50", 0.0050, "EUR", "the FTSE MIB"),
    _ishares("EWP", EUROPE, "Spain", "MSCI Spain 25/50", 0.0050, "EUR", "the IBEX 35"),
    _ishares("EWL", EUROPE, "Switzerland", "MSCI Switzerland 25/50", 0.0050, "CHF"),
    _ishares("EWN", EUROPE, "Netherlands", "MSCI Netherlands IMI 25/50", 0.0050, "EUR"),
    _ishares("EWD", EUROPE, "Sweden", "MSCI Sweden 25/50", 0.0051, "SEK"),
    _ishares("EWK", EUROPE, "Belgium", "MSCI Belgium IMI 25/50", 0.0049, "EUR", "the BEL 20"),
    _ishares("EPOL", EUROPE, "Poland", "MSCI Poland IMI 25/50", 0.0059, "PLN"),
    _ishares("TUR", EUROPE, "Turkey", "MSCI Turkey IMI 25/50", 0.0059, "TRY"),

    _ishares("EWJ", ASIA_PACIFIC, "Japan", "MSCI Japan", 0.0049, "JPY", "the Nikkei 225"),
    _ishares("MCHI", ASIA_PACIFIC, "China", "MSCI China", 0.0059, "HKD",
             "the Shanghai Composite",
             note="Its largest holdings trade in Hong Kong, not Shanghai."),
    _ishares("EWH", ASIA_PACIFIC, "Hong Kong", "MSCI Hong Kong 25/50", 0.0050, "HKD",
             "the Hang Seng"),
    _ishares("EWT", ASIA_PACIFIC, "Taiwan", "MSCI Taiwan 25/50", 0.0059, "TWD", "the TAIEX",
             note="It pays out once a year, in December."),
    _ishares("EWY", ASIA_PACIFIC, "South Korea", "MSCI Korea 25/50 Daily 25 Capped", 0.0059,
             "KRW", "the KOSPI", note="It pays out once a year, in December. It followed the "
             "MSCI Korea 25/50 until about 2026-11-09."),
    _ishares("INDA", ASIA_PACIFIC, "India", "MSCI India", 0.0061, "INR"),
    _ishares("EWA", ASIA_PACIFIC, "Australia", "MSCI Australia", 0.0050, "AUD",
             "the S&P/ASX 200"),
    _ishares("ENZL", ASIA_PACIFIC, "New Zealand", "MSCI New Zealand All Cap Top 25 Capped",
             0.0050, "NZD", "the S&P/NZX 50"),
    _ishares("EWS", ASIA_PACIFIC, "Singapore", "MSCI Singapore 25/50", 0.0050, "SGD",
             "the Straits Times Index"),
    _ishares("EWM", ASIA_PACIFIC, "Malaysia", "MSCI Malaysia", 0.0050, "MYR",
             "the FTSE Bursa Malaysia KLCI"),
    _ishares("EIDO", ASIA_PACIFIC, "Indonesia", "MSCI Indonesia IMI 25/50", 0.0059, "IDR"),
    _ishares("THD", ASIA_PACIFIC, "Thailand", "MSCI Thailand IMI 25/50", 0.0059, "THB"),
    Fund("VNM", ASIA_PACIFIC, "Vietnam", "VanEck Vietnam ETF", "MarketVector Vietnam Local",
         EQUITY, 0.0066, "VND"),

    _ishares("EZA", AFRICA_MIDDLE_EAST, "South Africa", "MSCI South Africa 25/50", 0.0059,
             "ZAR"),
    _ishares("KSA", AFRICA_MIDDLE_EAST, "Saudi Arabia", "MSCI Saudi Arabia IMI 25/50", 0.0075,
             "SAR"),
    _ishares("UAE", AFRICA_MIDDLE_EAST, "UAE", "MSCI All UAE Capped", 0.0059, "AED"),

    Fund("DBC", BROAD, "14 commodities", "Invesco DB Commodity Index Tracking Fund",
         "futures on 14 commodities, DBIQ Optimum Yield Diversified", FUTURES, 0.0082,
         note="Its fee is after a waiver: 0.89% without it."),
    Fund("USO", ENERGY, "WTI crude", "United States Oil Fund", "near-month WTI crude futures",
         FUTURES, 0.0086, stands_for="crude oil futures"),
    Fund("BNO", ENERGY, "Brent crude", "United States Brent Oil Fund",
         "near-month Brent crude futures", FUTURES, 0.0115),
    Fund("UNG", ENERGY, "Natural gas", "United States Natural Gas Fund",
         "near-month Henry Hub natural gas futures", FUTURES, 0.0117,
         stands_for="natural gas futures"),
    Fund("GLD", METALS, "Gold", "SPDR Gold Shares", "gold bullion", HELD, 0.0040,
         stands_for="gold futures"),
    Fund("SLV", METALS, "Silver", "iShares Silver Trust", "silver bullion", HELD, 0.0050,
         stands_for="silver futures"),
    Fund("PPLT", METALS, "Platinum", "abrdn Physical Platinum Shares ETF", "platinum bullion",
         HELD, 0.0060, stands_for="platinum futures"),
    Fund("PALL", METALS, "Palladium", "abrdn Physical Palladium Shares ETF",
         "palladium bullion", HELD, 0.0060, stands_for="palladium futures"),
    Fund("CPER", METALS, "Copper", "United States Copper Index Fund",
         "copper futures, SummerHaven Copper Index", FUTURES, 0.0088,
         stands_for="copper futures"),
    Fund("DBA", AGRICULTURE, "Farm basket", "Invesco DB Agriculture Fund",
         "futures on a basket of farm commodities", FUTURES, 0.0083,
         note="It's the board's only row for livestock, coffee, cotton and cocoa. Its fee is "
              "after a waiver: 0.90% without it."),
    Fund("CORN", AGRICULTURE, "Corn", "Teucrium Corn Fund", "corn futures", FUTURES, 0.0207,
         stands_for="corn futures", note=_SEVERAL_MONTHS),
    Fund("WEAT", AGRICULTURE, "Wheat", "Teucrium Wheat Fund", "wheat futures", FUTURES, 0.0232,
         note=_SEVERAL_MONTHS),
    Fund("SOYB", AGRICULTURE, "Soybeans", "Teucrium Soybean Fund", "soybean futures", FUTURES,
         0.0260, stands_for="soybean futures", note=_SEVERAL_MONTHS),
    Fund("CANE", AGRICULTURE, "Sugar", "Teucrium Sugar Fund", "sugar futures", FUTURES, 0.0203,
         stands_for="sugar futures", note=_SEVERAL_MONTHS),
)
TICKERS: tuple[str, ...] = tuple(f.ticker for f in FUNDS)


def funds_in(view: str) -> list[Fund]:
    """The view's funds, by group in the board's order."""
    return [f for group in VIEWS[view] for f in FUNDS if f.group == group]


def caveats(fund: Fund) -> tuple[str, ...]:
    """What the fund gets wrong as a stand-in, a sentence each (section 2)."""
    out = []
    if fund.kind == EQUITY:
        if fund.group == REGIONS and not fund.currency:
            out.append("In dollars, so it holds its currencies' moves too.")
        elif fund.currency not in ("", "USD"):
            out.append(f"In dollars, so it holds {fund.currency}'s move too.")
        if fund.group == REGIONS and not fund.currency:
            out.append("Its markets outside the Americas close hours before New York.")
        elif fund.group != AMERICAS:
            out.append("Its market closes hours before New York, so a day here isn't its day.")
    elif fund.kind == FUTURES:
        out.append("It rolls futures, so it loses when later months cost more, and gains when "
                   "they cost less.")
    else:
        out.append("A share stands for a little less metal each year, by the fee.")
    return tuple(out)


# ------------------------------------------------------------- section 2
def overlap_correlation(gap_hours: float) -> float:
    """The correlation of a fund's day with its market's, for a market that
    closes ``gap_hours`` before New York, with news arriving evenly."""
    if not 0 <= gap_hours <= 24:
        raise ValueError("the gap is 0 to 24 hours")
    return (24.0 - gap_hours) / 24.0


def gap_spread(gap_hours: float, sessions: int = 1) -> float:
    """The standard deviation of the fund's move less its market's, over
    ``sessions``, as a multiple of the move's own."""
    if not 0 <= gap_hours <= 24:
        raise ValueError("the gap is 0 to 24 hours")
    if sessions < 1:
        raise ValueError("at least one session")
    return math.sqrt(2.0 * gap_hours / 24.0) / math.sqrt(sessions)


def rolled_return(spot: float, curve: float, years: float, interest: float = 0.0,
                  fee: float = 0.0) -> float:
    """A futures fund's return when spot returns ``spot`` over ``years``
    and the curve charges ``curve`` a year, all but ``spot`` in logs."""
    if not spot > -1.0:
        raise ValueError("a spot return is above -100%")
    return (1.0 + spot) * math.exp((interest - fee - curve) * years) - 1.0


# ------------------------------------------------------------- section 3
DAY, WEEK, MONTH, YTD = "Day", "Week", "Month", "YTD"
HORIZONS = (DAY, WEEK, MONTH, YTD)


def anchor(day: date, horizon: str) -> date:
    """The session ``horizon``'s change runs from, for the session ``day``."""
    if horizon == DAY:
        return last_session(day - timedelta(days=1))
    if horizon == WEEK:
        return last_session(day - timedelta(days=7))
    if horizon == MONTH:
        return last_session(months_before(day, 1))
    if horizon == YTD:
        return last_session(date(day.year - 1, 12, 31))
    raise ValueError(f"a horizon is one of {HORIZONS}, not {horizon!r}")


def sessions_after(start: date, end: date) -> int:
    """How many sessions a change from ``start`` to ``end`` covers."""
    return len(trading_days(start + timedelta(days=1), end))


@dataclass(frozen=True)
class Move:
    """A fund's change since an anchor, or why there's none (section 3)."""

    pct: float | None             # distributions counted
    anchor: date
    close: float | None = None    # the anchor's close, as traded
    price: float | None = None    # the price's own change, splits scaled
    paid: float = 0.0             # the distributions, over the anchor's close
    cash: float = 0.0             # the distributions a share, on the session's scale
    split: float = 1.0            # the factor applied to the anchor's close
    why: str = ""


def _cash_after(distributions: Iterable[DividendRecord], splits: Sequence[Split], after: date,
                through: date) -> float:
    """The cash gone ex after ``after``, up to ``through``, on
    ``through``'s split scale."""
    return sum(d.cash * split_factor(splits, d.ex_date, through) for d in distributions
               if after < d.ex_date <= through)


def move(close: float, day: date, anchor_close: float, anchor_day: date,
         distributions: Sequence[DividendRecord] = (), splits: Sequence[Split] = ()) -> Move:
    """The change from ``anchor_day``'s close to ``day``'s (section 3)."""
    if not (close > 0 and anchor_close > 0):
        raise ValueError("closes are positive")
    if not anchor_day < day:
        raise ValueError("the anchor is before the session")
    factor = split_factor(splits, anchor_day, day)
    base = anchor_close * factor
    cash = _cash_after(distributions, splits, anchor_day, day)
    return Move((close + cash) / base - 1.0, anchor_day, anchor_close, close / base - 1.0,
                cash / base, cash, factor)


# ------------------------------------------------------------- section 4
def year_sessions(day: date) -> list[date]:
    """The sessions of the 52-week position: after ``day`` less a year, up
    to ``day``."""
    return trading_days(months_before(day, 12) + timedelta(days=1), day)


def footing(closes: Mapping[date, float], day: date,
            distributions: Sequence[DividendRecord] = (),
            splits: Sequence[Split] = ()) -> dict[date, float]:
    """Each close less the cash paid since, on ``day``'s split scale."""
    return {s: c * split_factor(splits, s, day) - _cash_after(distributions, splits, s, day)
            for s, c in sorted(closes.items()) if s <= day}


@dataclass(frozen=True)
class Position:
    """Where a close sits in its year, or why it can't be said (section 4).
    The high and the low are on ``footing``'s scale."""

    value: float | None           # 0 at the low, 1 at the high
    stored: int                   # of the year's sessions
    of: int
    high: float | None = None
    high_day: date | None = None
    low: float | None = None
    low_day: date | None = None

    @property
    def missing(self) -> int:
        return self.of - self.stored


def position(levels: Mapping[date, float], day: date) -> Position:
    """``day``'s place between the year's low and high ``levels``
    (``footing``'s). None when ``day`` has no level, when more than
    ``MAX_MISSING`` sessions are missing, or when the year was flat."""
    year = year_sessions(day)
    held = {s: levels[s] for s in year if s in levels}
    if day not in held or len(year) - len(held) > MAX_MISSING:
        return Position(None, len(held), len(year))
    high_day = max(held, key=lambda s: (held[s], s))
    low_day = min(held, key=lambda s: (held[s], -s.toordinal()))
    high, low = held[high_day], held[low_day]
    value = (held[day] - low) / (high - low) if high > low else None
    return Position(value, len(held), len(year), high, high_day, low, low_day)


# ------------------------------------------------------------- section 5
def tint(pct: float | None, sessions: int) -> int | None:
    """The Heatmap's bin, 0 to 8, of a change over ``sessions``."""
    if pct is None:
        return None
    if sessions < 1:
        raise ValueError("at least one session")
    return change_bin(pct / math.sqrt(sessions))


def edges(sessions: int) -> tuple[float, ...]:
    """The upper arm's bin edges for a change over ``sessions``."""
    if sessions < 1:
        raise ValueError("at least one session")
    return tuple(e * math.sqrt(sessions) for e in BIN_EDGES if e > 0)
