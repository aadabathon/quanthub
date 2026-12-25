r"""The market heatmap (HMAP, with IMAP folded in): an index as a treemap.

**Status: approved 2026-12-02, every review point as proposed, and built
(D143).** What building added is in "As built", at the end. HMAP is
tranche B's second
milestone in ``docs/godel-priority-3-plan.md`` (D137). Decision 2 folded
IMAP into it.
- **Godel's HMAP** draws an index or a watchlist as a treemap: tiles sized
  by weight or market cap, grouped by sector, colored by the day's change,
  with a movers panel and a table.
- **Godel's IMAP** is the S&P 500 or the Dow as a sector wheel that
  drills into sub-industries.

The plan read the constituents and weights from the index fund's N-PORT
(SPY, DIA; stored since D62), and sectors from S1. Designing it turned
up two gaps (Reviews B and C):
- N-PORT holdings carry a CUSIP and an ISIN, but no ticker;
- S1 holds a profile only for a company someone looked up.

This module holds the pure parts: the tiles' rows, the drifted weights
and the color bins. The layout's math is in ``data/treemap.py``.

1. The data, checked 2026-12-02
-------------------------------
- **SPY's latest NPORT-P:** filed 2026-11-25, as of 2026-09-30, 504
  holdings.
  - **Each holding** has a name, CUSIP, ISIN, ``pctVal`` (percent of net
    assets) and ``assetCat`` ("EC" for common equity).
  - **None has a ticker.**
- **The 11 Select Sector SPDR funds** (XLB, XLC, XLE, XLF, XLI, XLK, XLP,
  XLRE, XLU, XLV, XLY) are series of one trust (CIK 1064641) in the
  SEC's fund ticker map. Each holds one sector of the S&P 500, so
  together they put every constituent in exactly one sector. SPY and DIA
  are unit trusts, found through the company map (D62).
- **OpenFIGI's mapping API** (``POST /v3/mapping``,
  ``{"idType": "ID_CUSIP", "idValue": …}``) returns each CUSIP's FIGI,
  ticker, name and exchange code.
  - **Its terms** (updated 2018-11-27) dedicate FIGIs to the public domain.
    The related descriptions, the ticker among them, are given "as is".
  - **Without a key,** it allows 25 requests a minute of 10 jobs each:
    250 CUSIPs a minute, so SPY's 504 take about two minutes.
- **Massive's ticker list** can be queried by CUSIP (S3's
  ``/v3/reference/tickers?cusip=``), but one per request at five a
  minute: about 100 minutes for SPY.

2. The constituents and their weights (Review A)
------------------------------------------------
The index is its fund's latest N-PORT: the common-equity lines
(``assetCat`` "EC", in shares), each with its weight :math:`w_i(r)` as a
fraction of net assets on the report date :math:`r`. Cash, futures and
the fund's other lines are left out, and the weights are renormalized
to sum to 1.

**Drifted to the session.** A cap-weighted index holds fixed share counts
between rebalances, so its weights move with prices:

.. math::

   w_i(t) = \frac{w_i(r)\, g_i}{\sum_j w_j(r)\, g_j}, \qquad
   g_i = \frac{c_i(t)}{\tilde c_i(r)},

where :math:`c_i(t)` is the session's close, and :math:`\tilde c_i(r)` is
the close on the report date, on :math:`t`'s scale across splits
(S3's ``split_factor``).
- **It's exact** for fixed shares. It misses index events (adds, drops,
  share-count updates) since :math:`r`, which the next N-PORT brings in.
- **Without a close stored on the report date, or in the week before it,** a
  stock keeps its filed weight, and the page says how many did.

**The alternative:** size by S3's market cap. But there's none for share
classes (GOOGL, GOOG) or for Berkshire, which are among the largest
tiles. Market cap remains a "Size by" choice, and a tile without one
isn't drawn there; the page says which.

3. Tickers from CUSIPs (Review B)
---------------------------------
- **OpenFIGI's mapping,** asked for ``exchCode`` "US", gives each CUSIP's
  composite ticker.
  - **Bloomberg's class separator** is a slash ("BRK/B"). Massive and the
    store use a dot ("BRK.B"), so a slash becomes a dot.
  - **A CUSIP with no US listing,** or several, stays unmapped, and the
    page lists it.
- **Kept** in a new table, ``cusip_tickers`` (schema v18): CUSIP, ticker,
  name, FIGI, when it was fetched.
  - **Refetched after 90 days,** or when its ticker has no row in the
    latest stored session (the company changed its ticker).
- **Ten CUSIPs a request,** spaced 2.4 s by the page's timer (S3's chain),
  with no key setting.
- **The same map serves HDS** (13F holders by CUSIP) when it's planned.
- **A line filed without a CUSIP goes by its ISIN** (D153). N-PORT gives
  a security with no CUSIP the placeholder ``000000000``. In SPY's report
  of 2026-09-30, that was 29 companies domiciled outside the US (Accenture,
  Linde, Medtronic, Chubb and others), each with a valid ISIN.
  - **The identifier** (``line_id``) is the CUSIP when it's nine letters
    and digits, not all zeros. Otherwise it's the ISIN, when that's valid
    (``valid_isin``).
  - **A line with neither** can't be told apart from another, so it's
    left out.
  - **OpenFIGI maps an ISIN** with ``"idType": "ID_ISIN"``. Asked for
    ``exchCode`` "US", it gave each one tried its US ticker (ACN, LIN, CB,
    NXPI, RCL, AMCR, ACGL, FLEX; 2026-12-03).
  - **The map keeps it** in ``cusip_tickers`` under the ISIN. Twelve
    characters never meet a nine-character CUSIP, so no schema step.
  - **Before D153,** every such line shared the placeholder: they were
    summed into one tile ("CUSIP 000000000", 2.7% of SPY), and the 29
    companies were missing from the map.

**The alternatives:**
- Massive by CUSIP: one a request, about 100 minutes for SPY.
- Matching N-PORT's names to the ticker list's names: two share classes
  share a name, and names differ in punctuation (D137 decision 7).

4. Sectors (Review C)
---------------------
A constituent's sector is the Select Sector SPDR fund whose latest N-PORT
holds its CUSIP (or its ISIN: a fund's line is recorded under both, so
two filings that name one stock differently still meet, D153): Technology (XLK), Financials (XLF), Health Care (XLV),
Consumer Discretionary (XLY), Communication Services (XLC), Industrials
(XLI), Consumer Staples (XLP), Energy (XLE), Utilities (XLU), Real Estate
(XLRE), Materials (XLB).
- **They're the funds' groupings, from public filings,** and the page
  names the source. Quant Hub doesn't license or copy GICS's sub-industry
  tree.
- **A constituent in none** (an index change between the funds' report
  dates) goes under "Unclassified". The page counts how many.
- **A watchlist name outside the S&P 500** goes under "Other".

**The alternative:** SIC divisions from S1. Over half the index would be
"Manufacturing", and a profile is one SEC request each.

5. The layout (Review D)
------------------------
A squarified treemap (Bruls, Huizing and van Wijk, 2000), in two levels:
the sectors fill the area, sized by their summed weights; then each
sector's stocks fill its rectangle, below a strip for the sector's name.
Squarifying keeps tiles near square, so small ones stay readable and
comparable. ``data/treemap.py`` derives it, and its tests check:
- every area against its value;
- the tiling: no gaps, no overlaps;
- the paper's worked example.

6. Color (Review E)
-------------------
The day's change :math:`\Delta\%` (S3's, across splits) in nine bins:

.. math::

   \le -3\%,\ (-3, -2],\ (-2, -1],\ (-1, -0.5],\ (-0.5, 0.5),\
   [0.5, 1),\ [1, 2),\ [2, 3),\ \ge 3\%.

- **Diverging:** blue for up, red for down, gray for the middle bin. These
  are four steps per arm from the validated ramps (the dataviz method),
  checked for monotone lightness on the dark surface.
- **Not color alone:** a tile big enough for text shows its ticker and
  signed change, in a text ink chosen for contrast with its fill. Every
  tile's hover gives the numbers.
- **A tile with no change** (no previous close) is drawn in the surface's
  muted ink and says why.
- **A legend** of the nine bins sits under the map.

**The alternative:** green for up, as most terminals do. Red against
green is the pair a red-green colorblind reader can't separate.

7. The page (Reviews F, G)
--------------------------
``gui/pages/heatmap.py``, "Heatmap" (Ctrl+K: HMAP, IMAP):
- **The universe (F):**
  - **the S&P 500** (SPY) or **the Dow** (DIA), sized by drifted weight or
    by market cap;
  - **the Markets watchlist,** sized by market cap, or equally when a
    name has none.
- **The session:** the latest stored (S3), or any stored one.
- **The map:**
  - hover a tile for its name, sector, weight, close, change and market
    cap;
  - click it to open the Description page;
  - click a sector's name to zoom into that sector, and "All sectors" to
    come back. That zoom is IMAP's drill-down; there are no free
    sub-industries.
- **A Treemap | Table switch (G):** the table lists every tile, with its
  sector, weight, close, change and market cap, sortable.
- **The movers panel (G):** the universe's five best and five worst
  changes.
- **"Fetch holdings"** (Review H) and a note on what's stored: the
  N-PORT dates, the CUSIPs mapped, the unclassified count, and the
  weights drifted.

8. Fetching (Review H)
----------------------
"Fetch holdings" runs, one request per task, as S3's chain does:
1. **The N-PORT reports** through ``FundHoldingsService``: the index
   fund's, then the 11 sector funds'. That's about 24 SEC requests (a
   feed and a document each), refreshed when a month old, as D62 does.
2. **OpenFIGI,** ten unmapped CUSIPs a request, 2.4 s apart.

Prices come from S3's store ("Fetch latest" on the Movers page). Without
an SEC identity, the stored reports show and fetching says how to add
one. Nothing is fetched at launch.

9. Where the code goes
----------------------
- **``data/treemap.py``** (pure): ``squarify`` and the two-level layout.
- **``data/heatmap.py``** (this module, pure):
  - ``constituents(report)``: the equity lines;
  - ``drifted_weights``;
  - ``sector_map(reports)``;
  - ``change_bin``;
  - ``Tile`` rows.
- **``providers/openfigi.py``:** the mapping client, stdlib only. It
  posts JSON with no key and backs off on HTTP 429, as its ``retry-after``
  says.
- **``storage/market_store.py``:** ``cusip_tickers`` (schema v18).
- **``services/heatmap.py``:** gathers the reports, the map, the session
  and the sectors, and plans the fetch steps.
- **``gui/charts.py``:** ``Treemap``, a pyqtgraph item: rectangles, labels
  and hover.
- **``gui/theme.py``:** the nine-bin diverging scale.
- **``gui/pages/heatmap.py``:** the page.

10. Tests
---------
- **The treemap:**
  - areas;
  - tiling;
  - the paper's example;
  - one item;
  - zero values left out.
- **The weights:** drifted against hand-computed values, across a split,
  and kept as filed without a close.
- **The sectors:** the partition, "Unclassified", "Other".
- **The bins:** each edge.
- **OpenFIGI's parsing:**
  - a ticker;
  - "BRK/B" to "BRK.B";
  - no match;
  - a 429 waited out.
- **The store:** the 17 → 18 migration, and the map refreshed after 90
  days.
- **The service:**
  - an index from stored reports and a session;
  - the steps for unmapped CUSIPs;
  - a watchlist.
- **The page:**
  - the map and the table;
  - zoom;
  - a tile opening DES;
  - the legend;
  - no identity.

Review points
-------------
- **A. Constituents and weights from the fund's N-PORT,** drifted by price
  since its report date. Market cap is the other "Size by".
- **B. Tickers from OpenFIGI** (public-domain FIGIs, 250 CUSIPs a
  minute without a key), kept in ``cusip_tickers`` for 90 days.
- **C. Sectors from the 11 Select Sector SPDR funds' holdings,** by CUSIP;
  "Unclassified" and "Other" otherwise.
- **D. A squarified treemap in two levels,** sectors then stocks, as a new
  pyqtgraph chart.
- **E. Blue up, red down, gray between,** in nine bins at ±0.5, 1, 2 and
  3%, with the signed change on every tile big enough.
- **F. The universes:** the S&P 500, the Dow, and the Markets watchlist.
  A sector zoom stands in for IMAP's sub-industries.
- **G. A table view and a movers panel** beside the map; a click opens
  DES.
- **H. "Fetch holdings":** N-PORT for the index and the sector funds,
  then OpenFIGI. Prices come from S3. Nothing is fetched at launch.

As built (2026-12-02, D143)
---------------------------
- **The fetch chain is shared.** ``gui/step_chain.py`` runs a plan's
  steps for this page and Movers (D142). A ``Step`` carries its own
  ``spacing_s``: 12.5 s for Massive, 2.4 s for OpenFIGI, 0 for the SEC,
  whose client keeps its own pace.
- **The treemap is painted** with ``QPainter`` (``gui/charts.py``'s
  ``Treemap``), not a pyqtgraph item. A treemap has no axes, ticks or
  zoom for pyqtgraph to give. ``DivergingLegend`` draws the nine bins and
  "No change" under it.
- **``FundHoldingsService.stored``** reads a fund's newest report with no
  network, so viewing never checks the SEC.
- **The scale** (``PALETTE.diverging``): each red step matches its blue
  step's OKLab lightness, 0.43, 0.53, 0.62, 0.72 from the gray's 0.34.
  - **Matched pairs** are CVD ΔE ≥ 15.5 and normal-vision ΔE ≥ 21.4 on
    ``#0f1522`` (the data-viz validator).
  - **Each step's text ink** clears 4.5:1.
  - **The movers panel and the table** color a change's text with the
    scale's strongest steps, so the page keeps one color language.
- **The table** lists the tiles heaviest first; it isn't sortable by
  column.
- **The watchlist** switches "Size by" from weight to market cap.
- **A tile with no size** (no market cap, say) isn't drawn, and the map's
  subtitle counts them.
- **Tests:** 13 in ``tests/test_heatmap.py`` and 3 in
  ``tests/test_gui_smoke.py``.

Revised (2026-12-03)
--------------------
- **D151:** with no session stored, the map is the holdings alone
  (``services/heatmap.py``).
- **D153:** a line filed without a CUSIP goes by its ISIN (section 3).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date

from quant_hub.data.holdings import FundHoldings, valid_isin
from quant_hub.data.market_summary import Change, MarketCap, Split, split_factor

#: The Select Sector SPDR funds and the sector each holds (section 4).
SECTOR_FUNDS = {"XLK": "Technology", "XLF": "Financials", "XLV": "Health Care",
                "XLY": "Consumer Discretionary", "XLC": "Communication Services",
                "XLI": "Industrials", "XLP": "Consumer Staples", "XLE": "Energy",
                "XLU": "Utilities", "XLRE": "Real Estate", "XLB": "Materials"}
UNCLASSIFIED, OTHER = "Unclassified", "Other"
#: The indexes the page offers, by the fund whose N-PORT gives them (section 7).
INDEXES = {"S&P 500": "SPY", "Dow": "DIA"}
WATCHLIST = "Markets watchlist"
#: The nine bins' inner edges (section 6).
BIN_EDGES = (-0.03, -0.02, -0.01, -0.005, 0.005, 0.01, 0.02, 0.03)
BIN_LABELS = ("≤ −3%", "−3 to −2%", "−2 to −1%", "−1 to −0.5%", "±0.5%", "0.5 to 1%",
              "1 to 2%", "2 to 3%", "≥ 3%")


def change_bin(pct: float | None) -> int | None:
    """The bin, 0 (≤ −3%) to 8 (≥ 3%), of a change; None without one.
    The lower arm's bins include their upper edge, the upper arm's their
    lower edge, so ±0.5% exactly leaves the middle (section 6)."""
    if pct is None:
        return None
    if pct <= -0.03:
        return 0
    if pct <= -0.02:
        return 1
    if pct <= -0.01:
        return 2
    if pct <= -0.005:
        return 3
    if pct < 0.005:
        return 4
    if pct < 0.01:
        return 5
    if pct < 0.02:
        return 6
    if pct < 0.03:
        return 7
    return 8


def line_id(cusip: str, isin: str) -> str:
    """A holding's identifier (section 3): its CUSIP; for a line filed
    without one (blank, all zeros, or not nine letters and digits), its ISIN
    when that's valid; otherwise "", a line that can't be told apart."""
    cusip = cusip.strip().upper()
    if len(cusip) == 9 and cusip.isalnum() and cusip.strip("0"):
        return cusip
    isin = isin.strip().upper()
    return isin if valid_isin(isin) else ""


def id_label(ident: str) -> str:
    """An identifier as the page shows it: "CUSIP 594918104" or "ISIN
    IE00B4BNMY34" (an ISIN is twelve characters, a CUSIP nine)."""
    return f"ISIN {ident}" if len(ident) == 12 else f"CUSIP {ident}"


@dataclass(frozen=True)
class Constituent:
    """An index fund's common-equity line: its identifier (``line_id``),
    name and weight, renormalized over the equity lines (section 2), and its
    ISIN as filed."""

    ident: str
    name: str
    weight: float
    isin: str = ""


def constituents(report: FundHoldings) -> list[Constituent]:
    """The report's common-equity lines in shares, weights summing to 1,
    heaviest first. Lines sharing an identifier (one stock filed twice) are
    summed; a line with none is left out (section 3)."""
    held: dict[str, list] = {}
    for h in report.holdings:
        if h.asset_cat != "EC" or h.units != "NS" or h.pct is None or not h.pct > 0:
            continue
        ident = line_id(h.cusip, h.isin)
        if not ident:
            continue
        entry = held.setdefault(ident, [h.name, 0.0, h.isin])
        entry[1] += h.pct
    total = sum(e[1] for e in held.values())
    if total <= 0:
        return []
    out = [Constituent(ident, name, pct / total, isin) for ident, (name, pct, isin) in held.items()]
    return sorted(out, key=lambda c: (-c.weight, c.ident))


def sector_map(reports: Mapping[str, FundHoldings]) -> dict[str, str]:
    """Each identifier's sector: the Select Sector fund holding it (section
    4). A line is recorded under its identifier and under its valid ISIN, so
    a stock one filing names by CUSIP and another by ISIN alone still meets
    its sector. One in two funds goes to the fund where it weighs more."""
    best: dict[str, tuple[float, str]] = {}
    for fund, report in reports.items():
        sector = SECTOR_FUNDS.get(fund.upper())
        if sector is None:
            continue
        for c in constituents(report):
            keys = {c.ident}
            isin = c.isin.strip().upper()
            if valid_isin(isin):
                keys.add(isin)
            for key in keys:
                if key not in best or c.weight > best[key][0]:
                    best[key] = (c.weight, sector)
    return {key: sector for key, (_w, sector) in best.items()}


def drifted_weights(weights: Mapping[str, float], now: Mapping[str, float],
                    then: Mapping[str, float], splits: Mapping[str, Sequence[Split]],
                    report_day: date, day: date) -> tuple[dict[str, float], int]:
    """The weights moved by each price since the report date, summing to 1,
    and how many kept their filed share for want of both closes (section 2).

    :math:`g_i = c_i(t) / \\tilde c_i(r)`. A name without both closes takes
    the drifting names' weighted mean growth, which keeps its filed share
    of the index exactly."""
    growth: dict[str, float] = {}
    for key in weights:
        close, old = now.get(key), then.get(key)
        if close is None or old is None or not old > 0 or not close > 0:
            continue
        own = splits.get(key, ())            # a session before the report date is on its old scale
        scaled = (old * split_factor(own, report_day, day) if day >= report_day
                  else old / split_factor(own, day, report_day))
        growth[key] = close / scaled
    drifting = sum(weights[k] for k in growth)
    mean = (sum(weights[k] * g for k, g in growth.items()) / drifting) if drifting > 0 else 1.0
    raw = {k: w * growth.get(k, mean) for k, w in weights.items()}
    total = sum(raw.values())
    if total <= 0:
        return dict(weights), len(weights)
    return {k: v / total for k, v in raw.items()}, len(weights) - len(growth)


@dataclass(frozen=True)
class Tile:
    """One stock on the map: what it's sized by, colored by and shows."""

    key: str                       # the ticker, or ``id_label`` when unmapped
    ticker: str | None
    name: str
    sector: str
    weight: float | None           # drifted index weight; None on a watchlist
    close: float | None
    change: Change | None
    cap: MarketCap | None
    ident: str = ""                # the line's CUSIP or ISIN (section 3)

    @property
    def pct(self) -> float | None:
        return None if self.change is None else self.change.pct

    @property
    def bin(self) -> int | None:
        return change_bin(self.pct)


def size_of(tile: Tile, by: str) -> float:
    """A tile's area value: its weight, its market cap, or 1 (equal)."""
    if by == "Weight":
        return tile.weight or 0.0
    if by == "Market cap":
        return tile.cap.value if tile.cap is not None and tile.cap.value else 0.0
    return 1.0
