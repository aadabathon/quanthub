r"""The earnings matrix: one metric by quarter and fiscal year, its growth,
and trailing multiples (EM).

**Status: approved 2026-12-02, every review point as proposed, and built
(EM, D138).** What building added is in "As built", at the end.
EM is the first milestone of ``docs/godel-priority-3-plan.md`` (D137).
Godel's EM lays one metric out as a matrix, with a growth table, a chart,
and multiples with forward estimates. This is that, on FA1's statements
(``data/statements.py``, D135). There are no estimates, since no free
source has them (D137). Past fiscal years' multiples take the forward
columns' place.

Everything here is pure: statements, closes and share counts in, the
matrix out. Each cell is a ``data.statements.Cell`` (reported, derived,
computed or missing), so provenance and reasons carry through as on the
Financials page.

1. The metrics
--------------
Godel's eleven come first in the dropdown: sales, EBITDA, net income, EPS,
total assets, current assets, current liabilities, equity, and the three
cash flows. Then every other line of the catalog follows, in its order.

**EBITDA (Review E)** is computed, and labelled so:

.. math:: \text{EBITDA}_t = \text{operating income}_t + \text{D\&A}_t,

with D&A from the cash-flow statement. A period's EBITDA needs both
cells. A derived operating income or D&A carries its status into the
note, and nothing else is derived.

2. The values matrix
--------------------
Rows are Q1, Q2, Q3, Q4 and the year; columns are fiscal years, latest
first (six by default).

- **A quarter's cell** is FA1's quarterly cell for that quarter.
- **The year's cell** is FA1's yearly cell. For a flow it's the year's own
  fact, not the sum of the quarters, which can differ when a year is
  restated. A quarter column shows FA1's cells as they are, with their
  notes.
- **For a balance-sheet line (Review F),** the year's cell is the
  year-end balance, the same instant as Q4's. Quarters are each quarter's
  end.
- **For EPS,** a quarter is reported or missing (FA1 never derives
  per-share figures), and the year is the year's EPS.

The values are in millions of the filing's currency, EPS in the currency,
share counts in millions, as on the Financials page.

3. The growth table (Review C)
------------------------------
The same grid as rates. With :math:`x` the cell and :math:`b` its base:

.. math:: g = \frac{x}{b} - 1, \qquad \text{for } b > 0.

- **Year over year:** :math:`b` is the same quarter of the fiscal year
  before. For the year row, it's the year before.
- **Period over period:** :math:`b` is the quarter before (Q1's is the
  previous year's Q4). The year row is the same as year over year.
- **When the base is zero or negative,** the growth is "n/m" (not
  meaningful), with the reason. A rate from a loss has no sign that
  means anything: a move from −10 to +5 would read as −150%.

4. The chart
------------
The metric's quarterly values over time, with the growth view as a
toggle. Each quarter is drawn at its end date. A missing quarter draws a
gap, and nothing is filled.

5. The multiples
----------------
Godel's columns are the last four quarters, the next four and the coming
fiscal years. The forward ones need estimates. So here (Review D):

- **"Last 4Q"** is at the latest stored close.
- **One column per past fiscal year** is at the close on or before that
  year's end. Each shows what the stock was priced at against that
  year's figures.

**The inputs for a column:**

- :math:`P`, the close as quoted (the traded basis, D38): the latest
  stored one, or the last on or before the fiscal year's end.
- :math:`N`, the shares outstanding from the filing's cover page
  (``dei:EntityCommonStockSharesOutstanding``).
  - For "Last 4Q," the latest one. For a past year, the first cover date
    after that year's end, which is its 10-K's.
  - **Without one (Review A),** the period's weighted-average diluted
    shares, labelled as a stand-in.
- **The flows**, for "Last 4Q," are the trailing twelve months. For a
  past year, they're that year's figures.
- **The balances** are at the latest quarter end, or at the fiscal year's
  end.

The stored traded closes are split-adjusted (D38), while cover counts are
as filed. Keep the last filed count for each cover date and compare
consecutive positive counts. If the larger is at least 1.2 times the
smaller, with the later date after the column's count and the earlier date
on or before the last stored close, leave market cap missing. A jump can
also be a large issue, so it cannot supply a split factor. A weighted-average
stand-in is dated at its period end for this check. This misses stock
dividends under 20% and a split in "Last 4Q" before the next cover page
supplies a count.

**Market cap and enterprise value (Review B):**

.. math::

   M = P N, \qquad
   EV = M + D_c + D_\ell - C - S,

with :math:`D_c, D_\ell` the current and long-term debt lines (FA1's
non-overlapping debt rule), :math:`C` cash and equivalents and :math:`S`
short-term investments. Preferred stock and noncontrolling interests
aren't in the catalog, so they aren't added. The page says so.

**The multiples (Review A),** each over market cap or EV, never price over
a summed EPS:

======================  ==================================================
P/E                     :math:`M /` net income
P/S                     :math:`M /` revenue
P/B                     :math:`M /` equity
P/CF                    :math:`M /` operating cash flow
EV/EBITDA               :math:`EV /` EBITDA
EV/Sales                :math:`EV /` revenue
EV/CF                   :math:`EV /` operating cash flow
EV/FCF                  :math:`EV /` free cash flow (OCF − capex)
Dividend yield          dividends paid :math:`/ M`
======================  ==================================================

**Why market cap, not price over EPS:** a trailing EPS would be the sum
of four quarterly EPS. FA1 never derives a per-share quarter, so that sum
is often missing. It's also not exact, since each quarter has its own
share count. Market cap over net income is the same ratio up to the share
count. Its note says which shares were used.

**A multiple is "n/m" (Review C)** when its denominator is zero or
negative: a P/E on a loss, or EV/EBITDA on a negative EBITDA. Its note
says why.

**Currencies:** the multiples need the statements and the closes in one
currency. A filer reporting in another currency than its quote's has no
multiples, and the page says why (there's no FX rate in the store yet).

6. Where the inputs come from
-----------------------------
- **The statements:** ``FundamentalsService.statements``, with enough
  quarters for the matrix (six years is 28 quarters, with one more year
  for the first growth column). "Show" reads the store, and "Fetch from
  SEC" fetches first, as on the Financials page.
- **The cover-page share counts** are already among the stored facts
  (the DCF reads them).
- **The closes** are the stored daily bars for the ticker, as quoted,
  from any source; the one reaching latest wins. Without stored bars, the
  multiples are missing, and the reason says to sync them on the
  Regression page.

7. Where the code goes
----------------------
- **``data/earnings_matrix.py``** (this module, pure): the metrics, the
  matrix, the growth tables and the multiples.
- **``services/earnings_matrix.py``:** gathers the statements, the cover
  shares and the closes for a company.
- **``gui/pages/earnings_matrix.py``:** the page (Ctrl+K: EM):
  - the metric dropdown;
  - values and growth tables, with YoY and PoP;
  - the chart;
  - the multiples table;
  - provenance on hover;
  - CSV and JSON exports, as on the Financials page.

8. Tests
--------
On synthetic statements:
- the matrix's rows and columns, including a balance-sheet line's year;
- EBITDA computed, and missing without D&A;
- YoY and PoP, with n/m from a negative base;
- the multiples against hand-computed values;
- EV with and without each part;
- n/m on a loss;
- the past-year columns at the year-end close;
- the cover-share fallback;
- a currency mismatch.

On the recorded excerpt (MSFT's net income and revenue, fiscal 2016 and
2017), the matrix's cells match FA1's.

Review points
-------------
- **A. Equity multiples over market cap,** with the cover page's shares
  outstanding as N (falling back to weighted diluted shares, labelled),
  not price over a summed EPS.
- **B. Enterprise value** = market cap + current and long-term debt −
  cash − short-term investments. No preferred or noncontrolling
  interests: the catalog doesn't carry them.
- **C. "n/m"** for a growth rate from a zero or negative base, and for a
  multiple over a zero or negative denominator.
- **D. Past fiscal years' multiples,** each at its year-end close, in
  place of Godel's forward columns.
- **E. EBITDA** = operating income + D&A, computed and labelled.
- **F. A balance-sheet line's year** is its year-end balance, the same as
  Q4's.

As built (2026-12-02, D138)
---------------------------
- **Enterprise value is missing when none of its four balance-sheet parts
  is tagged.** Found on the recorded excerpt, which holds no balance
  sheet: EV would otherwise just be the market cap. When some parts are
  tagged, the ones missing count as zero, and the note names them.
- **"Last 4Q" names its quarters** in every ratio's note (Q1 FY2017 to Q4
  FY2017, say), since the latest close can be newer than the latest
  filing.
- **The exports:** the CSV is the table shown, values or a growth table.
  The JSON is the whole matrix, including the extra year that gives the
  oldest growth column its base, plus both growth tables and the
  multiples, every cell with its provenance.
- **``CompanyStatements.cover_shares``** carries the cover page's share
  counts from the stored facts, so the service needs no second read.
- **Tests:** 14 in ``tests/test_earnings_matrix.py`` (the data, the service)
  and 5 in ``tests/test_gui_smoke.py`` (the page, on MSFT's recorded
  facts).
"""

from __future__ import annotations

import csv
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from types import MappingProxyType

import pandas as pd

from quant_hub.data.fundamentals import Fact
from quant_hub.data.statements import (
    CATALOG,
    LINES,
    Cell,
    LineKind,
    Statements,
    Status,
    trailing_twelve_months,
)

#: Godel's metrics, first in the dropdown (section 1).
GODEL_METRICS = ("revenue", "ebitda", "net_income", "eps_diluted", "total_assets",
                 "current_assets", "current_liabilities", "equity", "operating_cash_flow",
                 "investing_cash_flow", "financing_cash_flow")
ROWS = ("Q1", "Q2", "Q3", "Q4", "Year")
YEARS = 6
LATEST = "Last 4Q"
#: A past year's close may be this many days before its end (a weekend, a holiday).
CLOSE_SLACK_DAYS = 7
#: A cover page dated this long after a year's end is that year's 10-K's.
COVER_WINDOW_DAYS = 150
#: A 5-for-4 split qualifies, well above an ordinary quarter's buyback or issue.
SHARE_JUMP_FACTOR = 1.2
NM = "n/m"


@dataclass(frozen=True)
class Metric:
    key: str          # a catalog line's key, or "ebitda"
    label: str
    kind: LineKind


EBITDA = Metric("ebitda", "EBITDA", LineKind.FLOW)


def metrics() -> tuple[Metric, ...]:
    """Godel's eleven, then every other catalog line (section 1)."""
    first = [EBITDA if k == "ebitda" else _line_metric(k) for k in GODEL_METRICS]
    rest = [_line_metric(line.key) for line in CATALOG if line.key not in GODEL_METRICS]
    return tuple(first + rest)


def _line_metric(key: str) -> Metric:
    line = LINES[key]
    return Metric(key, line.label, line.kind)


METRICS: Mapping[str, Metric] = MappingProxyType({m.key: m for m in metrics()})


def _missing(reason: str) -> Cell:
    return Cell(Status.MISSING, None, (), reason)


def _nm(reason: str) -> Cell:
    """A ratio that isn't meaningful (section 3): missing, its note says why."""
    return Cell(Status.MISSING, None, (), f"{NM}: {reason}")


def is_nm(cell: Cell) -> bool:
    return cell.status is Status.MISSING and cell.note.startswith(f"{NM}:")


def _ebitda(oi: Cell, da: Cell) -> Cell:
    """Operating income + D&A, computed (section 1, Review E)."""
    if oi.value is None or da.value is None:
        absent = [name for name, c in (("operating income", oi), ("D&A", da)) if c.value is None]
        return _missing(f"EBITDA needs operating income and D&A: no {' or '.join(absent)}")
    derived = [name for name, c in (("operating income", oi), ("D&A", da))
               if c.status is Status.DERIVED]
    note = "computed: operating income + D&A"
    if derived:
        note += f" ({' and '.join(derived)} derived)"
    return Cell(Status.COMPUTED, oi.value + da.value, oi.facts + da.facts, note)


def metric_row(statements: Statements, key: str) -> tuple[Cell, ...]:
    """The metric's cell for each period of ``statements``."""
    if key != "ebitda":
        return statements.row(key)
    return tuple(_ebitda(oi, da) for oi, da in zip(
        statements.row("operating_income"), statements.row("depreciation_amortization"),
        strict=True))


# ------------------------------------------------------------- the matrix
@dataclass(frozen=True)
class Matrix:
    """Rows Q1-Q4 and the year, a column per fiscal year, latest first
    (section 2). ``cells[row][j]`` is fiscal year ``years[j]``'s."""

    metric: Metric
    currency: str
    years: tuple[int, ...]
    cells: Mapping[str, tuple[Cell, ...]] = field(repr=False)

    def first(self, count: int) -> Matrix:
        """The latest ``count`` fiscal years."""
        return Matrix(self.metric, self.currency, self.years[:count],
                      MappingProxyType({r: c[:count] for r, c in self.cells.items()}))

    def cell(self, row: str, fiscal_year: int) -> Cell:
        return self.cells[row][self.years.index(fiscal_year)]


def matrix(quarterly: Statements, yearly: Statements, key: str,
           years: int = YEARS + 1) -> Matrix:
    """The metric ``key`` as the values matrix (section 2), for the latest
    ``years`` fiscal years; one more than shown gives the first growth
    column its base."""
    metric = METRICS[key]
    q_cells, y_cells = metric_row(quarterly, key), metric_row(yearly, key)
    by_quarter = {(p.fiscal_year, p.quarter): c for p, c in zip(quarterly.periods, q_cells,
                                                                strict=True)}
    by_year = {p.fiscal_year: c for p, c in zip(yearly.periods, y_cells, strict=True)}
    fiscal = sorted({p.fiscal_year for p in quarterly.periods} | set(by_year),
                    reverse=True)[:years]
    cells: dict[str, list[Cell]] = {r: [] for r in ROWS}
    for fy in fiscal:
        for n, row in enumerate(ROWS[:4], start=1):
            cells[row].append(by_quarter.get(
                (fy, n), _missing(f"no Q{n} FY{fy} in the stored filings")))
        cells["Year"].append(by_year.get(fy, _missing(
            f"FY{fy} isn't over" if fy > max(by_year, default=fy - 1)
            else f"no FY{fy} in the stored filings")))
    return Matrix(metric, quarterly.currency, tuple(fiscal),
                  MappingProxyType({r: tuple(c) for r, c in cells.items()}))


# ------------------------------------------------------------- the growth
def _rate(x: Cell, base: Cell, label: str, base_label: str) -> Cell:
    if x.value is None:
        return _missing(f"no {label}")
    if base.value is None:
        return _missing(f"no {base_label} to compare with")
    if not base.value > 0:
        return _nm(f"the base, {base_label}, is zero or negative")
    return Cell(Status.COMPUTED, x.value / base.value - 1.0, x.facts + base.facts,
                f"computed: {label} over {base_label}")


def growth(m: Matrix, period_over_period: bool = False) -> Mapping[str, tuple[Cell, ...]]:
    """The matrix as rates (section 3): year over year, or period over
    period (each quarter over the one before; the year row stays year
    over year)."""
    index = {fy: j for j, fy in enumerate(m.years)}

    def at(row: str, fy: int) -> Cell | None:
        j = index.get(fy)
        return None if j is None else m.cells[row][j]

    out: dict[str, list[Cell]] = {r: [] for r in ROWS}
    for fy in m.years:
        for n, row in enumerate(ROWS, start=1):
            label = f"FY{fy}" if row == "Year" else f"Q{n} FY{fy}"
            if period_over_period and row != "Year":
                base_row = ROWS[n - 2] if n > 1 else "Q4"
                base_fy = fy if n > 1 else fy - 1
                base_label = f"{base_row} FY{base_fy}"
            else:
                base_row, base_fy = row, fy - 1
                base_label = f"FY{base_fy}" if row == "Year" else f"{row} FY{base_fy}"
            base = at(base_row, base_fy)
            out[row].append(_missing(f"no {base_label} in the matrix") if base is None
                            else _rate(at(row, fy), base, label, base_label))
    return MappingProxyType({r: tuple(c) for r, c in out.items()})


# ----------------------------------------------------------- the multiples
MULTIPLES = (("pe", "P/E", "market_cap", "net_income"),
             ("ps", "P/S", "market_cap", "revenue"),
             ("pb", "P/B", "market_cap", "equity"),
             ("pcf", "P/CF", "market_cap", "operating_cash_flow"),
             ("ev_ebitda", "EV/EBITDA", "enterprise_value", "ebitda"),
             ("ev_sales", "EV/Sales", "enterprise_value", "revenue"),
             ("ev_cf", "EV/CF", "enterprise_value", "operating_cash_flow"),
             ("ev_fcf", "EV/FCF", "enterprise_value", "free_cash_flow"),
             ("dividend_yield", "Dividend yield", "dividends_paid", "market_cap"))
_NAMES = {"market_cap": "market cap", "enterprise_value": "EV", "net_income": "net income",
          "revenue": "revenue", "equity": "equity", "operating_cash_flow": "operating cash flow",
          "ebitda": "EBITDA", "free_cash_flow": "free cash flow",
          "dividends_paid": "dividends paid"}


@dataclass(frozen=True)
class MultipleColumn:
    """One column of the multiples table (section 5): "Last 4Q" or a past
    fiscal year, with its inputs and its ratios."""

    label: str
    market_cap: Cell
    enterprise_value: Cell
    ratios: Mapping[str, Cell] = field(repr=False)


def _close(closes: pd.Series | None, on_or_before: date | None) -> tuple[date, float] | None:
    if closes is None or closes.empty:
        return None
    usable = closes if on_or_before is None else closes[closes.index <= pd.Timestamp(on_or_before)]
    if usable.empty:
        return None
    day = usable.index[-1].date()
    if on_or_before is not None and (on_or_before - day).days > CLOSE_SLACK_DAYS:
        return None
    return day, float(usable.iloc[-1])


def _cover_counts(cover: Sequence[Fact]) -> list[tuple[date, Fact]]:
    by_date = {date.fromisoformat(f.end): f
               for f in sorted(cover, key=lambda f: (f.filed, f.accession))
               if f.unit == "shares"}
    return sorted((day, f) for day, f in by_date.items() if f.value > 0)


def _share_jumps(cover: Sequence[tuple[date, Fact]], last_close: date) -> list[tuple[date, str]]:
    jumps = []
    for (before, old), (after, new) in zip(cover, cover[1:]):
        if before > last_close:
            break
        if max(old.value, new.value) / min(old.value, new.value) >= SHARE_JUMP_FACTOR:
            jumps.append((after, f"the share count went from {old.value:,.0f} ({before}) to "
                                 f"{new.value:,.0f} ({after}), a split or a large issue: "
                                 "stored closes are adjusted for later splits and this count isn't"))
    return jumps


@dataclass(frozen=True)
class _ShareCount:
    day: date
    value: float
    note: str
    facts: tuple[Fact, ...]


def _shares(cover: Sequence[tuple[date, Fact]], period_end: date, weighted: Cell,
            *, latest: bool = False) -> _ShareCount | None:
    """N (section 5): the cover page's shares outstanding (the latest, or
    the first dated after a year's end), else the weighted-average diluted
    shares, labelled."""
    if latest:
        chosen = cover[-1] if cover else None
    else:
        cutoff = period_end + timedelta(days=COVER_WINDOW_DAYS)
        chosen = next(((d, f) for d, f in cover if period_end < d <= cutoff), None)
    if chosen is not None:
        d, f = chosen
        return _ShareCount(d, f.value, f"{f.value:,.0f} shares outstanding (cover page, {d})", (f,))
    if weighted.value is not None and weighted.value > 0:
        return _ShareCount(period_end, weighted.value,
                           f"{weighted.value:,.0f} weighted-average diluted shares (no "
                           "cover-page count, so a stand-in)", weighted.facts)
    return None


def _market_cap(close: tuple[date, float] | None, shares: _ShareCount | None,
                jumps: Sequence[tuple[date, str]]) -> Cell:
    if close is None:
        return _missing("no stored close for the date")
    if shares is None:
        return _missing("no share count: neither the cover page nor the income statement has one")
    reason = next((note for day, note in jumps if day > shares.day), None)
    if reason is not None:
        return _missing(reason)
    day, price = close
    return Cell(Status.COMPUTED, price * shares.value, shares.facts,
                f"computed: the close {price:,.2f} on {day} × {shares.note}")


def _enterprise_value(cap: Cell, balances: Mapping[str, Cell]) -> Cell:
    """M + current and long-term debt − cash − short-term investments
    (section 5, Review B); a part not tagged counts as zero, and says so."""
    if cap.value is None:
        return _missing(f"needs market cap: {cap.note}")
    value, used, absent, facts = cap.value, [], [], list(cap.facts)
    for key, sign, name in (("current_debt", 1, "current debt"),
                            ("long_term_debt", 1, "long-term debt"),
                            ("cash", -1, "cash"),
                            ("short_term_investments", -1, "short-term investments")):
        cell = balances.get(key)
        if cell is None or cell.value is None:
            absent.append(name)
            continue
        value += sign * cell.value
        used.append(("+ " if sign > 0 else "− ") + name)
        facts.extend(cell.facts)
    if not used:              # nothing on the balance sheet: EV would just be market cap
        return _missing("no debt, cash or short-term investments at the period's end")
    note = "computed: market cap " + " ".join(used)
    if absent:
        note += f"; no {', '.join(absent)} tagged, counted as zero"
    return Cell(Status.COMPUTED, value, tuple(facts), note)


def _ratio(key: str, numerator: Cell, denominator: Cell, num: str, den: str, column: str
           ) -> Cell:
    if den == "market_cap" and denominator.value is None:
        return _missing(f"no market cap: {denominator.note}")
    if numerator.value is None:
        return _missing(f"no {_NAMES[num]}: {numerator.note}")
    if denominator.value is None:
        return _missing(f"no {_NAMES[den]}: {denominator.note}")
    if not denominator.value > 0:
        return _nm(f"{_NAMES[den]} ({column}) is zero or negative")
    return Cell(Status.COMPUTED, numerator.value / denominator.value,
                numerator.facts + denominator.facts,
                f"computed: {_NAMES[num]} ÷ {_NAMES[den]} ({column})")


def _column(label: str, flows: Mapping[str, Cell], balances: Mapping[str, Cell],
            cap: Cell, context: str) -> MultipleColumn:
    ev = _enterprise_value(cap, balances)
    inputs = {"market_cap": cap, "enterprise_value": ev, **flows, "equity": balances["equity"]}
    ratios = {key: _ratio(key, inputs[num], inputs[den], num, den, context)
              for key, _label, num, den in MULTIPLES}
    return MultipleColumn(label, cap, ev, MappingProxyType(ratios))


_FLOWS = ("net_income", "revenue", "operating_cash_flow", "free_cash_flow", "dividends_paid")
_BALANCES = ("equity", "current_debt", "long_term_debt", "cash", "short_term_investments")


def multiples(quarterly: Statements, yearly: Statements, closes: pd.Series | None,
              cover: Sequence[Fact], years: int = YEARS, closes_currency: str = "USD"
              ) -> tuple[MultipleColumn, ...]:
    """"Last 4Q", then one column per past fiscal year, latest first
    (section 5). ``closes`` are the stored split-adjusted traded closes, by date."""
    columns = []
    if quarterly.currency != closes_currency:
        why = (f"the statements are in {quarterly.currency} and the closes in "
               f"{closes_currency}: no FX rate is stored")
        empty = MappingProxyType({key: _missing(why) for key, *_ in MULTIPLES})
        return (MultipleColumn(LATEST, _missing(why), _missing(why), empty),)
    cover_counts = _cover_counts(cover)
    latest_close = _close(closes, None)
    jumps = _share_jumps(cover_counts, latest_close[0]) if latest_close is not None else []
    if quarterly.periods:
        flows = {k: trailing_twelve_months(quarterly, k) for k in _FLOWS}
        flows["ebitda"] = _ebitda(trailing_twelve_months(quarterly, "operating_income"),
                                  trailing_twelve_months(quarterly, "depreciation_amortization"))
        balances = {k: quarterly.row(k)[-1] for k in _BALANCES}
        shares = _shares(cover_counts, quarterly.periods[-1].end,
                         quarterly.row("shares_diluted")[-1], latest=True)
        span = (f"last 4Q, {quarterly.periods[-4].label} to {quarterly.periods[-1].label}"
                if len(quarterly.periods) >= 4 else "last 4Q")
        columns.append(_column(LATEST, flows, balances, _market_cap(latest_close, shares, jumps),
                               span))
    for i in range(len(yearly.periods) - 1, max(len(yearly.periods) - 1 - years, -1), -1):
        period = yearly.periods[i]
        flows = {k: yearly.row(k)[i] for k in _FLOWS}
        flows["ebitda"] = _ebitda(yearly.row("operating_income")[i],
                                  yearly.row("depreciation_amortization")[i])
        balances = {k: yearly.row(k)[i] for k in _BALANCES}
        shares = _shares(cover_counts, period.end, yearly.row("shares_diluted")[i])
        cap = _market_cap(_close(closes, period.end), shares, jumps)
        columns.append(_column(period.label, flows, balances, cap, period.label))
    return tuple(columns)


# ------------------------------------------------------------- the exports
def _cell_dict(cell: Cell) -> dict:
    return {"value": cell.value, "status": cell.status.value, "note": cell.note,
            "facts": [{"concept": f.concept, "unit": f.unit, "start": f.start, "end": f.end,
                       "value": f.value, "form": f.form, "filed": f.filed,
                       "accession": f.accession} for f in cell.facts]}


def export_dict(m: Matrix, columns: Sequence[MultipleColumn], *, company: str = "",
                cik: int | None = None, ticker: str | None = None) -> dict:
    """The matrix, both growth tables and the multiples, every cell with
    its provenance."""
    yoy, pop = growth(m), growth(m, period_over_period=True)
    years = [f"FY{fy}" for fy in m.years]

    def table(cells):
        return {row: dict(zip(years, (_cell_dict(c) for c in cells[row]), strict=True))
                for row in ROWS}

    return {"company": company, "cik": cik, "ticker": ticker, "metric": m.metric.label,
            "currency": m.currency, "values": "as filed, in the filing's currency; ratios "
            "as fractions", "source": "SEC EDGAR XBRL companyfacts; stored closes",
            "matrix": table(m.cells), "growth_yoy": table(yoy), "growth_pop": table(pop),
            "multiples": {c.label: {"market_cap": _cell_dict(c.market_cap),
                                    "enterprise_value": _cell_dict(c.enterprise_value),
                                    **{k: _cell_dict(v) for k, v in c.ratios.items()}}
                          for c in columns}}


def write_json(m: Matrix, columns: Sequence[MultipleColumn], path: str | Path,
               **company) -> Path:
    path = Path(path)
    doc = export_dict(m, columns, **company)
    path.write_text(json.dumps(doc, indent=1, allow_nan=False) + "\n", encoding="utf-8")
    return path


def write_csv(m: Matrix, path: str | Path, rates: Mapping[str, tuple[Cell, ...]] | None = None
              ) -> Path:
    """The values matrix, or ``rates`` (a growth table), as shown: a row
    per Q1-Q4 and the year, a column per fiscal year, latest first."""
    path = Path(path)
    cells = rates if rates is not None else m.cells
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["row", *(f"FY{fy}" for fy in m.years)])
        for row in ROWS:
            writer.writerow([row, *("" if c.value is None else c.value for c in cells[row])])
    return path
