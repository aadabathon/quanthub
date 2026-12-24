r"""Financial statements from XBRL facts: the catalog and the quarters (FA1).

**Status: approved 2026-12-01, every review point as proposed, and built
(FA1, D135).** What building added is in "As built", at the end.
FA1 of ``docs/godel-priority-2-plan.md`` (D132): the data behind Godel's
FA, the income statement, balance sheet and cash flow, quarterly or
yearly. FA2 is the page. The DCF's mapping (``providers/sec_edgar.py``,
``history_from_facts``) doesn't change.

Everything here is pure: SEC facts in (``data.fundamentals.Fact``, as
filed and stored), statements out. Each cell is one of:

- **reported:** a fact for exactly that period;
- **derived:** a difference of two reported facts (section 4);
- **computed:** a stated formula of other cells (free cash flow);
- **missing:** with the reason (the loud-failure contract,
  ``data/fundamentals.py``).

1. The catalog
--------------
Each line has a statement, a label, a kind and a priority list of
us-gaap concepts. As in the DCF, the first concept with a fact for the
period wins, so a filer's tag change between years is followed.

*Kinds:* a **flow** spans a period (income, cash flow); an **instant**
is a balance at a date; a **per-share** figure is USD/shares; a **share
count** is a weighted average over the period.

**Income statement** (14 lines):

======================  ==========  ==================================================
revenue                 flow        Revenues; RevenueFromContractWithCustomer
                                    ExcludingAssessedTax; SalesRevenueNet;
                                    RevenueFromContractWithCustomerIncludingAssessedTax;
                                    SalesRevenueGoodsNet (the DCF's list)
cost of revenue         flow        CostOfRevenue; CostOfGoodsAndServicesSold;
                                    CostOfGoodsSold
gross profit            flow        GrossProfit (Review D)
R&D                     flow        ResearchAndDevelopmentExpense;
                                    ResearchAndDevelopmentExpenseExcludingAcquired
                                    InProcessCost
SG&A                    flow        SellingGeneralAndAdministrativeExpense
operating income        flow        OperatingIncomeLoss
interest expense        flow        InterestExpense; InterestExpenseNonoperating
pretax income           flow        the DCF's list
income tax              flow        IncomeTaxExpenseBenefit
net income              flow        NetIncomeLoss; ProfitLoss (which includes
                                    noncontrolling interests, so its cell says so)
EPS, basic              per-share   EarningsPerShareBasic
EPS, diluted            per-share   EarningsPerShareDiluted;
                                    EarningsPerShareBasicAndDiluted
shares, basic           share count WeightedAverageNumberOfSharesOutstandingBasic
shares, diluted         share count WeightedAverageNumberOfDilutedSharesOutstanding
======================  ==========  ==================================================

**Balance sheet** (16 lines, all instants): cash
(CashAndCashEquivalentsAtCarryingValue; Cash); short-term investments
(ShortTermInvestments; MarketableSecuritiesCurrent;
AvailableForSaleSecuritiesDebtSecuritiesCurrent); receivables
(AccountsReceivableNetCurrent; ReceivablesNetCurrent); inventory
(InventoryNet); current assets (AssetsCurrent); net PP&E
(PropertyPlantAndEquipmentNet); goodwill (Goodwill); intangibles
(IntangibleAssetsNetExcludingGoodwill; FiniteLivedIntangibleAssetsNet);
total assets (Assets); payables (AccountsPayableCurrent); current debt
and long-term debt (the DCF's non-overlapping rule, its parts named);
current liabilities (LiabilitiesCurrent); total liabilities
(Liabilities, Review D); equity (StockholdersEquity;
StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest);
liabilities and equity (LiabilitiesAndStockholdersEquity).

**Cash flow** (12 lines, all flows): operating cash flow
(NetCashProvidedByUsedInOperatingActivities; …ContinuingOperations);
D&A (the DCF's list); stock compensation (ShareBasedCompensation;
AllocatedShareBasedCompensationExpense); capex (the DCF's list);
acquisitions (PaymentsToAcquireBusinessesNetOfCashAcquired); investing
cash flow (NetCashProvidedByUsedInInvestingActivities; …Continuing
Operations); dividends paid (PaymentsOfDividends;
PaymentsOfDividendsCommonStock); buybacks
(PaymentsForRepurchaseOfCommonStock); debt issued
(ProceedsFromIssuanceOfLongTermDebt; ProceedsFromIssuanceOfDebt); debt
repaid (RepaymentsOfLongTermDebt; RepaymentsOfDebt); financing cash flow
(NetCashProvidedByUsedInFinancingActivities; …ContinuingOperations); and
**free cash flow, computed:** operating cash flow − capex, labelled as
computed.

*Signs (Review C):* values are kept as filed. A "payments" concept is
filed positive, so the statements show capex, acquisitions, dividends,
buybacks and debt repaid as outflows, negated, as a cash-flow statement
prints them. Free cash flow uses capex as filed: OCF − capex.

2. Periods
----------
A flow fact is classed by its length in days, with bounds read off real
filings (52- and 53-week years and 13- and 14-week quarters included):

=========  ==========  ======================================
quarter    80–100      a three-month period
half       170–195     six months to date
nine       260–285     nine months to date
year       350–380     the fiscal year (the DCF's bounds)
=========  ==========  ======================================

**A fiscal year** is identified by its start date :math:`S`: the start of
a year-length fact, or the day after the latest year's end, for the year
in progress. Its year-to-date facts start at :math:`S`. Its quarters
follow from them: Q1 ends where the first three months end, Q2 where the
half ends, Q3 where the nine months end, and Q4 where the year ends.
Labels follow the DCF's rule ("FY2026" is the year ending in 2026; an end
in January's first week counts as the year before).

3. What the filings report (checked on MSFT and AAPL, 2026-12-01)
---------------------------------------------------------------
The plan's open question was whether 10-Q cash flows are year-to-date
only. Read from the SEC's companyconcept API, facts filed since 2019:

- **AAPL's 10-Q cash flows are year-to-date only.** Its only quarter-length
  cash-flow facts are first quarters, where a quarter and the year to
  date coincide. Its income statements report every quarter.
- **MSFT's 10-Qs report both:** three-month and year-to-date cash flows.
- **Neither reports a fourth quarter's cash flow.** Both 10-Ks carry some
  three-month income-statement facts (fourth quarters).

So filers differ, and the derivation can't assume either layout: a
reported quarter is used where it exists, and derived only where it
doesn't.

4. The quarters
---------------
For a quarter of the year starting at :math:`S`, a flow line's cell is:

1. **Reported,** if a quarter-length fact covers exactly that quarter.
2. **Otherwise derived** from the year-to-date facts starting at
   :math:`S`, with :math:`Q_1` the first three months, :math:`H` the
   half, :math:`N` the nine months and :math:`Y` the year:

   .. math:: Q_2 = H - Q_1, \qquad Q_3 = N - H, \qquad Q_4 = Y - N.

   The pieces share :math:`S` by construction. A cell whose pieces don't
   exist is missing, and its reason names the piece.
3. **Per-share figures and share counts are never derived.** Q4 EPS
   isn't the year's EPS less the nine months', since the share count
   changes. A weighted average doesn't subtract either. Without a
   reported quarter the cell is missing, with that reason.

**Which version of each piece.** Facts are restated, and the same period
appears in several filings. The yearly view uses the latest-filed
version, as the DCF does. A derived quarter must not subtract a restated
figure from an unrestated one, and that happens:

- **MSFT, fiscal 2016:** the 2018 10-K restated the year's net income
  (16,798M became 20,539M, the new revenue standard applied
  retrospectively). No later filing restated that year's nine months
  (13,676M). The latest versions give :math:`Q_4 = 20{,}539 - 13{,}676 =
  6{,}863`M. The quarter actually reported was 3,122M.
- **Taking the first-filed version instead** fails the other way. Apple
  began XBRL mid-2009, so its fiscal 2009 half year was first tagged
  restated, in a 2010 filing, beside a nine months first tagged
  unrestated. Its Q3 came out 164M against 1,229M reported.

*The rule (Review A).* Each piece uses its latest-filed version, and its
**current-since date** is the first filing that carried that value. For
:math:`X = B - A`, with :math:`A` the shorter period, the derivation is
accepted only when

.. math:: 0 \le \text{since}(B) - \text{since}(A) \le 365 \text{ days}.

A consistent pair always comes in that order. The shorter period is
filed first, both when first reported and again when restated, because
the restating comparatives roll through the next year's filings in the
same order. A pair out of order, or more than a year apart, means one
piece was restated where the other couldn't be. That cell is missing:
"its pieces come from different restatements".

*Tested before proposing it,* on both filers' 10-Qs and 10-Ks across 17
lines (revenue under three tags, costs, R&D, operating and net income,
tax, all three cash-flow totals, capex, buybacks, dividends, stock
compensation and D&A), wherever a reported quarter can check the
derived one:

- **612 derivations accepted:** 610 exact, and 2 off by 0.5–0.7% (AAPL's
  dividends paid, fiscal 2016 Q4 and fiscal 2017 Q2). In both, the
  reported quarter comes from a filing never restated, while the
  year-to-date pieces were restated later. So the derived value is on
  the newer basis, not wrong.
- **16 refused:** 11 of them would have been exact. That's the price of
  the check.
- **542 derivations had nothing to check against** (most of AAPL's cash
  flows): 11 refused.
- **Both halves of the rule are needed.** Without the check, MSFT's
  restated fiscal 2016 Q4 net income is off by 120%.
  - **The year bound catches it:** the restated year came 27 months after
    the nine months, in order but too late.
  - **The order catches a tag change:** MSFT's fiscal 2017 nine-month
    revenue was restated under the old tag in April 2018, but the
    restated year went under the new tag. Under the old tag, the nine
    months' current value is newer than the year's.

**A cross-check (Review B).** Where a quarter is both reported and
derivable, the cell shows the reported value. If the derived one differs
by more than rounding, :math:`\max(1, 10^{-6}|x|)`, the cell's
provenance says "the year-to-date figures imply …", as for AAPL's two
dividend quarters.

**Balance-sheet lines** are instants at each quarter's end: the
latest-filed fact at that date. Nothing is derived.

**Trailing twelve months,** for flows only: the sum of the last four
quarters, when all four are present (reported or derived) and
contiguous. Otherwise it's missing, naming the quarter that isn't there.

5. The years
------------
A year's flows are its year-length facts, and its balance sheet is the
instants at its end, latest-filed, as the DCF reads them. A cell whose
value changed between filings says so in its provenance: "restated:
first filed as … in …". 20-F and 40-F filers have years only. Their
quarterly view says why.

6. Provenance
-------------
Every cell carries its kind and its source facts' concept, form, filing
date and accession. A derived cell names both pieces. A computed cell
names its formula, and a missing cell gives its reason. FA2 shows this
on hover, and its JSON export includes it.

7. What the provider changes
----------------------------
``providers/sec_edgar.WANTED`` grows to every concept the catalog names,
about 60 more. The stored table is unchanged (schema v4): a refetch of a
filer fills it, and the DCF's mapping reads the same facts as before.

**Not in FA1:**
- IFRS filers (``ifrs-full``), named as such, as today;
- banks' and insurers' statements, whose lines here are mostly missing,
  each with its reason;
- segments.

8. Tests (Review E)
-------------------
On synthetic facts:
- the catalog's priority;
- a reported quarter winning;
- Q2 and Q3 derived from year-to-date cash flows (the AAPL layout);
- Q4 = year − nine months;
- per-share and share counts missing;
- the cross-check note;
- trailing twelve months;
- the balance sheet at quarter ends;
- a restatement in the yearly view;
- a 20-F filer;
- a filer with none of a line.

**And on a recorded excerpt of real facts:** MSFT's and AAPL's facts for
the cases above, a few hundred facts copied from the SEC's public API
into ``tests/data/``. The suite then checks the rule where it was found
to matter:
- MSFT's fiscal 2016 Q4 refused;
- AAPL's fiscal 2009 quarters on one basis;
- the 2 dividend quarters noted;
- every other checkable quarter exact.

Review points
-------------
- **A. Restatements:** use the latest-filed versions, and refuse a
  derivation whose pieces' current-since dates are out of order or more
  than a year apart (section 4).
  - *The alternatives:* latest-filed without a check (wrong by 120% on
    MSFT fiscal 2016), or first-filed (wrong at AAPL's XBRL start).
- **B. A reported quarter wins** over a derived one. A difference
  between them is noted in the cell, not hidden.
- **C. Signs:** facts as filed. The cash-flow statement shows payments as
  outflows (negative), and free cash flow is OCF − capex.
- **D. Computed lines beyond free cash flow.** Recommended: none.
  - Gross profit and total liabilities are shown only where the filer
    tags them; otherwise the cell is missing, with the reason.
  - *The alternative:* compute them (revenue − cost of revenue;
    liabilities and equity − equity), labelled. The second is wrong for
    a filer with noncontrolling interests, which is why it isn't
    recommended.
- **E. A recorded excerpt of real SEC facts in the tests.** The data is
  public, from the US government. It keeps the two restatements above
  under test.

As built (2026-12-01, D135)
---------------------------
- **The DCF's lists live here now:** revenue, pretax income, D&A, capex
  and the debt parts. ``providers/sec_edgar.py`` imports them, so each is
  kept once.
- **A quarter is matched by its exact dates.** Filers sometimes shift one:
  Microsoft's 2018 10-K dates fiscal 2017's first quarter from July 2, not
  July 1. Such a fact doesn't fill the quarter; the next concept or the
  derivation does.
- **Overlapping year spans** (a mistagged date) keep the one most facts
  agree on.
- **Signs:** cells keep values as filed. ``Line.outflow`` marks the five
  payment lines, and ``Line.shown`` negates them for display (FA2).
- **10-KT,** a transition period's report, counts as an annual form.
- **On the recorded excerpt** (``tests/data/sec_facts_excerpt.json``, 126
  real facts; ``tests/test_statements.py``):
  - MSFT's fiscal 2016 Q4 net income is the reported 3,122M. With the
    reported quarters taken out, it's refused, while fiscal 2017's Q4
    derives to the reported 8,069M (restated in step).
  - AAPL's fiscal 2009 Q2 and Q3 derive on one basis (1,620M and 1,828M).
    Its Q4 is refused, conservatively: a 10-K/A restated the year before
    the comparatives restated the nine months. The reported Q4 (2,532M)
    fills the cell anyway.
  - AAPL's two dividend quarters carry the note, and its fiscal 2017 Q3
    dividends are missing (the half restated, the nine months not).
  - MSFT's fiscal 2017 revenue reads two tags and its quarters sum to the
    restated year (96,571M). AAPL's fiscal 2023 cash flows derive every
    quarter and sum to the year.

FA2: ratios and exports (D136)
------------------------------
For the Financials page, labelled as computed (decided in the plan):

- **Margins:** gross profit, operating income and net income, each over
  revenue, for a period whose revenue is positive. Gross margin needs a
  tagged gross profit (Review D): it's never revenue less cost of revenue.
- **Revenue growth:** :math:`R_t / R_{t'} - 1`, where :math:`t'` is the
  same quarter of the year before (quarterly) or the year before
  (yearly). It must be in the statements, so the service builds four more
  quarters and one more year than the page shows.
- **Exports** write a statement as shown: latest first, with outflows
  negated (``Line.shown``), in the filing's currency, unscaled. The CSV
  holds the values. The JSON holds every cell's status, note and source
  facts, so each number can be traced to its filing.
"""

from __future__ import annotations

import csv
import json
import math
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import Enum
from pathlib import Path
from types import MappingProxyType

from quant_hub.data.fundamentals import Fact

#: The forms whose facts the statements read: quarterly and annual reports
#: and their amendments (an 8-K's or a proxy's figures repeat them).
FORMS = frozenset({"10-Q", "10-Q/A", "10-K", "10-K/A", "10-KT", "10-KT/A",
                   "20-F", "20-F/A", "40-F", "40-F/A"})
ANNUAL_ONLY_FORMS = frozenset({"20-F", "20-F/A", "40-F", "40-F/A"})

#: Period lengths in days (section 2).
QUARTER_DAYS = (80, 100)
HALF_DAYS = (170, 195)
NINE_DAYS = (260, 285)
YEAR_DAYS = (350, 380)
#: The longest a derivation's longer piece may postdate its shorter one (section 4).
VINTAGE_DAYS = 365

# The DCF's lists (providers/sec_edgar.py imports these, so each is kept once).
REVENUE = ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
           "SalesRevenueNet", "RevenueFromContractWithCustomerIncludingAssessedTax",
           "SalesRevenueGoodsNet")
PRETAX = (
    "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
    "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
    "IncomeLossFromContinuingOperationsBeforeIncomeTaxesDomestic")
DEPRECIATION = ("DepreciationDepletionAndAmortization", "DepreciationAmortizationAndAccretionNet",
                "DepreciationAndAmortization", "Depreciation")
CAPEX = ("PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets")
DEBT_CURRENT_TOTAL = "DebtCurrent"
DEBT_CURRENT_PARTS = ("CommercialPaper", "ShortTermBorrowings", "LongTermDebtCurrent")
DEBT_NONCURRENT = "LongTermDebtNoncurrent"
DEBT_TOTAL_LONG = "LongTermDebt"

#: What a concept's cell says about itself, wherever it's used.
CONCEPT_NOTES = {"ProfitLoss": "includes noncontrolling interests"}


class Statement(Enum):
    INCOME = "Income statement"
    BALANCE = "Balance sheet"
    CASH_FLOW = "Cash flow"


class LineKind(Enum):
    FLOW = "flow"
    INSTANT = "instant"
    PER_SHARE = "per share"
    SHARES = "shares"


class Status(Enum):
    REPORTED = "reported"
    DERIVED = "derived"
    COMPUTED = "computed"
    MISSING = "missing"


@dataclass(frozen=True)
class Line:
    """One line of a statement (section 1). ``rule`` names a line built by
    a rule instead of a concept list: the debt parts, free cash flow."""

    key: str
    label: str
    statement: Statement
    kind: LineKind
    concepts: tuple[str, ...] = ()
    outflow: bool = False
    rule: str = ""

    def shown(self, value: float | None) -> float | None:
        """The value as the statement prints it: an outflow negated
        (section 1, signs)."""
        return -value if self.outflow and value is not None else value


_I, _B, _C = Statement.INCOME, Statement.BALANCE, Statement.CASH_FLOW
_F, _N, _P, _S = LineKind.FLOW, LineKind.INSTANT, LineKind.PER_SHARE, LineKind.SHARES

CATALOG: tuple[Line, ...] = (
    Line("revenue", "Revenue", _I, _F, REVENUE),
    Line("cost_of_revenue", "Cost of revenue", _I, _F,
         ("CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold")),
    Line("gross_profit", "Gross profit", _I, _F, ("GrossProfit",)),
    Line("research_development", "Research and development", _I, _F,
         ("ResearchAndDevelopmentExpense",
          "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost")),
    Line("sga", "Selling, general and administrative", _I, _F,
         ("SellingGeneralAndAdministrativeExpense",)),
    Line("operating_income", "Operating income", _I, _F, ("OperatingIncomeLoss",)),
    Line("interest_expense", "Interest expense", _I, _F,
         ("InterestExpense", "InterestExpenseNonoperating")),
    Line("pretax_income", "Pretax income", _I, _F, PRETAX),
    Line("income_tax", "Income tax", _I, _F, ("IncomeTaxExpenseBenefit",)),
    Line("net_income", "Net income", _I, _F, ("NetIncomeLoss", "ProfitLoss")),
    Line("eps_basic", "EPS, basic", _I, _P, ("EarningsPerShareBasic",)),
    Line("eps_diluted", "EPS, diluted", _I, _P,
         ("EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted")),
    Line("shares_basic", "Weighted shares, basic", _I, _S,
         ("WeightedAverageNumberOfSharesOutstandingBasic",)),
    Line("shares_diluted", "Weighted shares, diluted", _I, _S,
         ("WeightedAverageNumberOfDilutedSharesOutstanding",)),

    Line("cash", "Cash and equivalents", _B, _N, ("CashAndCashEquivalentsAtCarryingValue", "Cash")),
    Line("short_term_investments", "Short-term investments", _B, _N,
         ("ShortTermInvestments", "MarketableSecuritiesCurrent",
          "AvailableForSaleSecuritiesDebtSecuritiesCurrent")),
    Line("receivables", "Receivables", _B, _N,
         ("AccountsReceivableNetCurrent", "ReceivablesNetCurrent")),
    Line("inventory", "Inventory", _B, _N, ("InventoryNet",)),
    Line("current_assets", "Current assets", _B, _N, ("AssetsCurrent",)),
    Line("ppe_net", "Property, plant and equipment, net", _B, _N,
         ("PropertyPlantAndEquipmentNet",)),
    Line("goodwill", "Goodwill", _B, _N, ("Goodwill",)),
    Line("intangibles", "Intangible assets", _B, _N,
         ("IntangibleAssetsNetExcludingGoodwill", "FiniteLivedIntangibleAssetsNet")),
    Line("total_assets", "Total assets", _B, _N, ("Assets",)),
    Line("payables", "Accounts payable", _B, _N, ("AccountsPayableCurrent",)),
    Line("current_debt", "Current debt", _B, _N,
         (DEBT_CURRENT_TOTAL, *DEBT_CURRENT_PARTS), rule="debt_current"),
    Line("current_liabilities", "Current liabilities", _B, _N, ("LiabilitiesCurrent",)),
    Line("long_term_debt", "Long-term debt", _B, _N,
         (DEBT_NONCURRENT, DEBT_TOTAL_LONG, "LongTermDebtCurrent"), rule="debt_long"),
    Line("total_liabilities", "Total liabilities", _B, _N, ("Liabilities",)),
    Line("equity", "Shareholders' equity", _B, _N,
         ("StockholdersEquity",
          "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest")),
    Line("liabilities_and_equity", "Liabilities and equity", _B, _N,
         ("LiabilitiesAndStockholdersEquity",)),

    Line("operating_cash_flow", "Operating cash flow", _C, _F,
         ("NetCashProvidedByUsedInOperatingActivities",
          "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations")),
    Line("depreciation_amortization", "Depreciation and amortization", _C, _F, DEPRECIATION),
    Line("stock_compensation", "Stock-based compensation", _C, _F,
         ("ShareBasedCompensation", "AllocatedShareBasedCompensationExpense")),
    Line("capex", "Capital expenditure", _C, _F, CAPEX, outflow=True),
    Line("acquisitions", "Acquisitions", _C, _F,
         ("PaymentsToAcquireBusinessesNetOfCashAcquired",), outflow=True),
    Line("investing_cash_flow", "Investing cash flow", _C, _F,
         ("NetCashProvidedByUsedInInvestingActivities",
          "NetCashProvidedByUsedInInvestingActivitiesContinuingOperations")),
    Line("dividends_paid", "Dividends paid", _C, _F,
         ("PaymentsOfDividends", "PaymentsOfDividendsCommonStock"), outflow=True),
    Line("buybacks", "Share repurchases", _C, _F, ("PaymentsForRepurchaseOfCommonStock",),
         outflow=True),
    Line("debt_issued", "Debt issued", _C, _F,
         ("ProceedsFromIssuanceOfLongTermDebt", "ProceedsFromIssuanceOfDebt")),
    Line("debt_repaid", "Debt repaid", _C, _F, ("RepaymentsOfLongTermDebt", "RepaymentsOfDebt"),
         outflow=True),
    Line("financing_cash_flow", "Financing cash flow", _C, _F,
         ("NetCashProvidedByUsedInFinancingActivities",
          "NetCashProvidedByUsedInFinancingActivitiesContinuingOperations")),
    Line("free_cash_flow", "Free cash flow", _C, _F, rule="free_cash_flow"),
)
LINES: Mapping[str, Line] = MappingProxyType({line.key: line for line in CATALOG})
#: Every us-gaap concept the catalog reads; the SEC provider keeps these.
CONCEPTS: frozenset[str] = frozenset(c for line in CATALOG for c in line.concepts)
_DURATION_CONCEPTS = frozenset(c for line in CATALOG if line.kind is not LineKind.INSTANT
                               for c in line.concepts)

#: Derivation pieces' names, by quarter: (the longer, the shorter).
_PIECES = {2: ("half", "first quarter"), 3: ("nine months", "half"), 4: ("year", "nine months")}


@dataclass(frozen=True)
class Period:
    """A fiscal quarter (``quarter`` 1-4) or a fiscal year (``quarter`` None)."""

    fiscal_year: int
    quarter: int | None
    start: date
    end: date

    @property
    def label(self) -> str:
        return (f"Q{self.quarter} FY{self.fiscal_year}" if self.quarter
                else f"FY{self.fiscal_year}")


@dataclass(frozen=True)
class Cell:
    """One line's value for one period, with where it came from (section 6).
    A derived cell's ``facts`` are the longer piece, then the shorter."""

    status: Status
    value: float | None = None
    facts: tuple[Fact, ...] = ()
    note: str = ""


@dataclass(frozen=True)
class Statements:
    """Every catalog line for each period, oldest first. ``note`` says why
    there are no periods, or is ""."""

    view: str                                  # "quarterly" or "yearly"
    currency: str
    periods: tuple[Period, ...]
    rows: Mapping[str, tuple[Cell, ...]] = field(repr=False)
    note: str = ""

    def row(self, key: str) -> tuple[Cell, ...]:
        return self.rows[key]

    def last(self, count: int) -> Statements:
        """The same statements, keeping only the last ``count`` periods."""
        cut = max(len(self.periods) - count, 0)
        return Statements(self.view, self.currency, self.periods[cut:],
                          MappingProxyType({k: cells[cut:] for k, cells in self.rows.items()}),
                          self.note)

    def cell(self, key: str, period: Period | str) -> Cell:
        labels = [p.label for p in self.periods]
        label = period if isinstance(period, str) else period.label
        return self.rows[key][labels.index(label)]


# ------------------------------------------------------------------ the facts
@dataclass(frozen=True)
class _Version:
    """A period's current fact: the latest filed, when its value was first
    filed (``since``), and the first-filed fact (for a restatement note)."""

    fact: Fact
    since: date
    first: Fact


class _Index:
    """Every version of each (concept, unit, start, end), reduced to the
    current one (section 4, "Which version of each piece")."""

    def __init__(self, facts: Iterable[Fact]) -> None:
        versions: dict[tuple, list[Fact]] = defaultdict(list)
        self.forms: set[str] = set()
        for f in facts:
            if f.taxonomy != "us-gaap" or f.form not in FORMS:
                continue
            self.forms.add(f.form)
            versions[(f.concept, f.unit, f.start, f.end)].append(f)
        self.current: dict[tuple, _Version] = {}
        for key, found in versions.items():
            found.sort(key=lambda f: (f.filed, f.accession))
            latest = found[-1]
            since = next(f for f in found if _same(f.value, latest.value))
            self.current[key] = _Version(latest, date.fromisoformat(since.filed), found[0])

    def get(self, concept: str, unit: str, start: date | None, end: date) -> _Version | None:
        return self.current.get((concept, unit, None if start is None else start.isoformat(),
                                 end.isoformat()))


def _same(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-9)


def _days(start: str, end: str) -> int:
    return (date.fromisoformat(end) - date.fromisoformat(start)).days


def _within(days: int, bounds: tuple[int, int]) -> bool:
    return bounds[0] <= days <= bounds[1]


def currency(facts: Iterable[Fact]) -> str:
    """The revenue facts' unit, USD preferred (the DCF's rule)."""
    units = {f.unit for f in facts if f.concept in REVENUE}
    if "USD" in units or not units:
        return "USD"
    return sorted(units)[0]


def _unit(line: Line, money: str) -> str:
    return {LineKind.PER_SHARE: f"{money}/shares", LineKind.SHARES: "shares"}.get(line.kind, money)


def _number(value: float, line: Line) -> str:
    return f"{value:,.2f}" if line.kind is LineKind.PER_SHARE else f"{value:,.0f}"


def _source(f: Fact) -> str:
    return f"{f.concept} ({f.form} filed {f.filed})"


# ---------------------------------------------------------------- the periods
@dataclass(frozen=True)
class _Year:
    start: date
    end: date | None                 # None: the year in progress
    label: int
    ends: dict[int, date]            # quarter -> its end, where known


def _label(end: date) -> int:
    """The DCF's rule: the year a fiscal year ends in, or the year before
    for an end in January's first week."""
    return end.year - 1 if end.month == 1 and end.day <= 7 else end.year


def _years(index: _Index) -> list[_Year]:
    """The fiscal years, oldest first (section 2), and the year in progress."""
    spans: Counter = Counter()
    by_start: dict[str, Counter] = defaultdict(Counter)
    for concept, _, start, end in index.current:
        if start is None or concept not in _DURATION_CONCEPTS:
            continue
        length = _days(start, end)
        if _within(length, YEAR_DAYS):
            spans[(start, end)] += 1
        for bounds, n in ((QUARTER_DAYS, 1), (HALF_DAYS, 2), (NINE_DAYS, 3)):
            if _within(length, bounds):
                by_start[start][(n, end)] += 1
    # Overlapping year spans (a mistagged date): the one most facts agree on.
    kept: list[tuple[str, str]] = []
    for (start, end), _count in spans.most_common():
        if all(end < s or start > e for s, e in kept):
            kept.append((start, end))
    kept.sort()
    years = []
    for start, end in kept:
        years.append(_Year(date.fromisoformat(start), date.fromisoformat(end),
                           _label(date.fromisoformat(end)), {}))
    labels = [y.label for y in years]
    if len(set(labels)) < len(labels):           # the DCF's fallback: consecutive labels
        years = [_Year(y.start, y.end, labels[-1] - (len(years) - 1 - i), y.ends)
                 for i, y in enumerate(years)]
    if years:
        last = years[-1]
        nxt = last.end + timedelta(days=1)
        if by_start.get(nxt.isoformat()):
            years.append(_Year(nxt, None, last.label + 1, {}))
    return [_Year(y.start, y.end, y.label, _quarter_ends(index, y, by_start)) for y in years]


def _quarter_ends(index: _Index, year: _Year, by_start: dict[str, Counter]) -> dict[int, date]:
    """Each quarter's end: from the year-to-date facts starting at the
    year's start, else by chaining quarter-length facts (section 2)."""
    counts = by_start.get(year.start.isoformat(), Counter())
    ends: dict[int, date] = {}
    for n in (1, 2, 3):
        found = Counter({end: c for (k, end), c in counts.items() if k == n})
        if found:
            ends[n] = date.fromisoformat(found.most_common(1)[0][0])
    if year.end is not None:
        ends[4] = year.end
    for n in (2, 3, 4):                          # chain from a reported quarter
        if n not in ends and n - 1 in ends:
            start = (ends[n - 1] + timedelta(days=1)).isoformat()
            found = Counter({e: c for (_n, e), c in by_start.get(start, Counter()).items()
                             if _n == 1})
            if found:
                ends[n] = date.fromisoformat(found.most_common(1)[0][0])
    return ends


def _quarters(year: _Year) -> list[Period]:
    out = []
    for n in (1, 2, 3, 4):
        if n not in year.ends or (n > 1 and n - 1 not in year.ends):
            continue
        start = year.start if n == 1 else year.ends[n - 1] + timedelta(days=1)
        out.append(Period(year.label, n, start, year.ends[n]))
    return out


# ------------------------------------------------------------------- the cells
def _reported(version: _Version, line: Line, note: str = "") -> Cell:
    notes = [CONCEPT_NOTES.get(version.fact.concept, ""), note]
    if not _same(version.first.value, version.fact.value):
        notes.append(f"restated: first filed as {_number(version.first.value, line)} in the "
                     f"{version.first.form} filed {version.first.filed}")
    return Cell(Status.REPORTED, version.fact.value, (version.fact,),
                "; ".join(n for n in notes if n))


def _missing(reason: str) -> Cell:
    return Cell(Status.MISSING, None, (), reason)


def _derive(index: _Index, concept: str, unit: str, year: _Year, quarter: int
            ) -> tuple[Cell | None, str]:
    """The quarter as the longer year-to-date piece less the shorter (section
    4), or (None, why not) when a piece is absent or the pieces don't line up."""
    longer_end = year.ends[quarter]
    longer = index.get(concept, unit, year.start, longer_end)
    shorter = index.get(concept, unit, year.start, year.ends[quarter - 1])
    if longer is None or shorter is None:
        return None, ""
    long_name, short_name = _PIECES[quarter]
    gap = (longer.since - shorter.since).days
    if not 0 <= gap <= VINTAGE_DAYS:
        return None, (f"its pieces come from different restatements: the {long_name} as filed "
                      f"{longer.since}, the {short_name} as filed {shorter.since}")
    notes = [f"derived: {long_name} − {short_name}", CONCEPT_NOTES.get(concept, "")]
    return Cell(Status.DERIVED, longer.fact.value - shorter.fact.value,
                (longer.fact, shorter.fact), "; ".join(n for n in notes if n)), ""


def _flow_quarter(index: _Index, line: Line, unit: str, year: _Year, period: Period) -> Cell:
    q = period.quarter
    for concept in line.concepts:                  # 1. reported
        version = index.get(concept, unit, period.start, period.end)
        if version is None:
            continue
        note = ""
        if q > 1 and line.kind is LineKind.FLOW:   # the cross-check (Review B)
            derived, _why = _derive(index, concept, unit, year, q)
            if derived is not None and not math.isclose(
                    derived.value, version.fact.value, rel_tol=1e-6, abs_tol=1.0):
                note = f"the year-to-date figures imply {_number(derived.value, line)}"
        return _reported(version, line, note)
    concepts = " / ".join(line.concepts)
    if q == 1:
        return _missing(f"no {concepts} fact for {period.label}")
    if line.kind is LineKind.PER_SHARE:
        return _missing(f"no {concepts} fact for {period.label}; a per-share figure can't be "
                        "derived by subtraction (share counts change)")
    if line.kind is LineKind.SHARES:
        return _missing(f"no {concepts} fact for {period.label}; a weighted-average count "
                        "can't be derived by subtraction")
    refused = ""
    for concept in line.concepts:                  # 2. derived
        derived, why = _derive(index, concept, unit, year, q)
        if derived is not None:
            return derived
        refused = refused or why
    if refused:
        return _missing(f"{period.label} isn't reported, and {refused}")
    long_name, short_name = _PIECES[q]
    return _missing(f"no {concepts} fact for {period.label}, nor a {long_name} and "
                    f"{short_name} to derive it from")


def _instant(index: _Index, line: Line, unit: str, period: Period) -> Cell:
    at = period.end
    if line.rule == "debt_current":
        total = index.get(DEBT_CURRENT_TOTAL, unit, None, at)
        if total is not None:
            return _reported(total, line)
        parts = [v for v in (index.get(c, unit, None, at) for c in DEBT_CURRENT_PARTS) if v]
        if parts:
            return Cell(Status.COMPUTED, sum(v.fact.value for v in parts),
                        tuple(v.fact for v in parts),
                        "computed: " + " + ".join(v.fact.concept for v in parts))
        return _missing(f"no {DEBT_CURRENT_TOTAL} or its parts at {at} (a debt-free filer "
                        "tags none)")
    if line.rule == "debt_long":
        noncurrent = index.get(DEBT_NONCURRENT, unit, None, at)
        if noncurrent is not None:
            return _reported(noncurrent, line)
        total = index.get(DEBT_TOTAL_LONG, unit, None, at)
        if total is None:
            return _missing(f"no {DEBT_NONCURRENT} or {DEBT_TOTAL_LONG} at {at}")
        current = index.get("LongTermDebtCurrent", unit, None, at)
        if current is None:
            return Cell(Status.COMPUTED, total.fact.value, (total.fact,),
                        f"computed: {DEBT_TOTAL_LONG}, no current portion tagged")
        return Cell(Status.COMPUTED, total.fact.value - current.fact.value,
                    (total.fact, current.fact),
                    f"computed: {DEBT_TOTAL_LONG} − LongTermDebtCurrent")
    for concept in line.concepts:
        version = index.get(concept, unit, None, at)
        if version is not None:
            return _reported(version, line)
    return _missing(f"no {' / '.join(line.concepts)} fact at {at}")


def _free_cash_flow(cells: dict[str, Cell]) -> Cell:
    ocf, capex = cells["operating_cash_flow"], cells["capex"]
    if ocf.value is None or capex.value is None:
        absent = [name for name, c in (("operating cash flow", ocf), ("capex", capex))
                  if c.value is None]
        return _missing(f"needs operating cash flow and capex: no {' or '.join(absent)}")
    return Cell(Status.COMPUTED, ocf.value - capex.value, ocf.facts + capex.facts,
                "computed: operating cash flow − capex")


def _column(index: _Index, money: str, year: _Year, period: Period, lines: Sequence[Line]
            ) -> dict[str, Cell]:
    cells: dict[str, Cell] = {}
    for line in lines:
        if line.rule == "free_cash_flow":
            continue
        unit = _unit(line, money)
        if line.kind is LineKind.INSTANT:
            cells[line.key] = _instant(index, line, unit, period)
        elif period.quarter is not None:
            cells[line.key] = _flow_quarter(index, line, unit, year, period)
        else:
            version = next((v for v in (index.get(c, unit, period.start, period.end)
                                        for c in line.concepts) if v), None)
            cells[line.key] = (_reported(version, line) if version else
                               _missing(f"no {' / '.join(line.concepts)} fact for "
                                        f"{period.label}"))
    if lines is CATALOG:
        cells["free_cash_flow"] = _free_cash_flow(cells)
    return cells


def _statements(view: str, money: str, columns: list[tuple[Period, dict[str, Cell]]],
                note: str = "", lines: Sequence[Line] = CATALOG) -> Statements:
    rows = {line.key: tuple(cells[line.key] for _p, cells in columns) for line in lines}
    return Statements(view, money, tuple(p for p, _c in columns), MappingProxyType(rows), note)


# ------------------------------------------------------------------ the views
def quarterly(facts: Iterable[Fact], count: int = 12, lines: Sequence[Line] = CATALOG
              ) -> Statements:
    """The last ``count`` fiscal quarters (sections 2 and 4), oldest first.
    ``lines`` keeps only some of the catalog, without free cash flow: the
    Screener wants one line of thousands of companies."""
    if count < 1:
        raise ValueError("count must be at least 1")
    facts = list(facts)
    money = currency(facts)
    index = _Index(facts)
    placed = [(year, period) for year in _years(index) for period in _quarters(year)]
    placed = sorted(placed, key=lambda yp: yp[1].end)[-count:]
    if not placed:
        why = ("the filer files annually (20-F or 40-F), so there are no quarters"
               if index.forms and index.forms <= ANNUAL_ONLY_FORMS else
               "no quarter could be placed: no year-to-date or quarter-length facts")
        return _statements("quarterly", money, [], why, lines)
    return _statements("quarterly", money,
                       [(p, _column(index, money, y, p, lines)) for y, p in placed], "", lines)


def yearly(facts: Iterable[Fact], count: int = 10, lines: Sequence[Line] = CATALOG
           ) -> Statements:
    """The last ``count`` fiscal years (section 5), oldest first; ``lines`` as
    in ``quarterly``."""
    if count < 1:
        raise ValueError("count must be at least 1")
    facts = list(facts)
    money = currency(facts)
    index = _Index(facts)
    years = [y for y in _years(index) if y.end is not None][-count:]
    if not years:
        return _statements("yearly", money, [], "no year-length facts", lines)
    return _statements("yearly", money,
                       [(Period(y.label, None, y.start, y.end),
                         _column(index, money, y, Period(y.label, None, y.start, y.end), lines))
                        for y in years], "", lines)


def trailing_twelve_months(statements: Statements, key: str) -> Cell:
    """A flow's last four quarters summed (section 4), or why not."""
    if statements.view != "quarterly":
        raise ValueError("trailing twelve months need the quarterly view")
    line = LINES[key]
    if line.kind is not LineKind.FLOW:
        return _missing("only flows are summed over four quarters")
    periods, cells = statements.periods[-4:], statements.rows[key][-4:]
    if len(periods) < 4:
        return _missing(f"{len(periods)} quarters, not four")
    for before, after in zip(periods, periods[1:], strict=False):
        if after.start != before.end + timedelta(days=1):
            return _missing(f"{before.label} and {after.label} aren't consecutive")
    absent = [p.label for p, c in zip(periods, cells, strict=True) if c.value is None]
    if absent:
        return _missing(f"{', '.join(absent)} {'is' if len(absent) == 1 else 'are'} missing")
    return Cell(Status.COMPUTED, sum(c.value for c in cells),
                tuple(f for c in cells for f in c.facts),
                f"computed: {periods[0].label} to {periods[-1].label}")

# -------------------------------------------------------- ratios (FA2, D136)
#: The ratios beside the statements: (key, label, the line it's made of).
RATIOS = (("gross_margin", "Gross margin", "gross_profit"),
          ("operating_margin", "Operating margin", "operating_income"),
          ("net_margin", "Net margin", "net_income"),
          ("revenue_growth", "Revenue growth, year over year", "revenue"))


def ratios(statements: Statements) -> Mapping[str, tuple[Cell, ...]]:
    """Each ratio for each period of ``statements`` (module docstring,
    "FA2"), computed or missing with the reason."""
    revenue = statements.row("revenue")
    out: dict[str, tuple[Cell, ...]] = {}
    for key, _label, line in RATIOS[:3]:
        name = LINES[line].label.lower()
        cells = []
        for r, x in zip(revenue, statements.row(line), strict=True):
            if r.value is None or not r.value > 0:
                cells.append(_missing("no positive revenue for the period"))
            elif x.value is None:
                cells.append(_missing(f"no {name}: {x.note}"))
            else:
                cells.append(Cell(Status.COMPUTED, x.value / r.value, x.facts + r.facts,
                                  f"computed: {name} ÷ revenue"))
        out[key] = tuple(cells)
    index = {p.label: i for i, p in enumerate(statements.periods)}
    growth = []
    for period, r in zip(statements.periods, revenue, strict=True):
        prior = Period(period.fiscal_year - 1, period.quarter, period.start, period.end).label
        before = revenue[index[prior]] if prior in index else None
        if before is None:
            growth.append(_missing(f"no {prior} in the statements"))
        elif r.value is None or before.value is None or not before.value > 0:
            growth.append(_missing(f"needs positive revenue for {period.label} and {prior}"))
        else:
            growth.append(Cell(Status.COMPUTED, r.value / before.value - 1.0,
                               r.facts + before.facts,
                               f"computed: revenue, {period.label} over {prior}"))
    out["revenue_growth"] = tuple(growth)
    return MappingProxyType(out)


# ------------------------------------------------------- exports (FA2, D136)
def statement_lines(statement: Statement) -> tuple[Line, ...]:
    return tuple(line for line in CATALOG if line.statement is statement)


def _fact_dict(f: Fact) -> dict:
    return {"concept": f.concept, "unit": f.unit, "start": f.start, "end": f.end,
            "value": f.value, "form": f.form, "filed": f.filed, "accession": f.accession}


def export_dict(statements: Statements, statement: Statement, *, company: str = "",
                cik: int | None = None, ticker: str | None = None) -> dict:
    """``statement`` as shown, latest first, every cell with its provenance
    (module docstring, "FA2")."""
    order = range(len(statements.periods) - 1, -1, -1)
    periods = [statements.periods[i] for i in order]
    lines = []
    for line in statement_lines(statement):
        row = statements.row(line.key)
        lines.append({"key": line.key, "label": line.label, "kind": line.kind.value,
                      "cells": [{"period": statements.periods[i].label,
                                 "value": line.shown(row[i].value),
                                 "status": row[i].status.value, "note": row[i].note,
                                 "facts": [_fact_dict(f) for f in row[i].facts]}
                                for i in order]})
    money = statements.currency
    return {"company": company, "cik": cik, "ticker": ticker, "statement": statement.value,
            "view": statements.view, "currency": money,
            "values": (f"as filed, in {money} (per-share figures in {money} a share, share "
                       "counts in shares); outflows negative, as the statement prints them"),
            "source": "SEC EDGAR XBRL companyfacts",
            "periods": [{"label": p.label, "start": p.start.isoformat(),
                         "end": p.end.isoformat()} for p in periods],
            "lines": lines}


def write_json(statements: Statements, statement: Statement, path: str | Path,
               **company) -> Path:
    path = Path(path)
    doc = export_dict(statements, statement, **company)
    path.write_text(json.dumps(doc, indent=1, allow_nan=False) + "\n", encoding="utf-8")
    return path


def write_csv(statements: Statements, statement: Statement, path: str | Path) -> Path:
    """``statement`` as shown: a row per line, a column per period, latest
    first. A missing cell is blank."""
    path = Path(path)
    order = range(len(statements.periods) - 1, -1, -1)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["line", "label", *(statements.periods[i].label for i in order)])
        for line in statement_lines(statement):
            row = statements.row(line.key)
            writer.writerow([line.key, line.label,
                             *("" if row[i].value is None else line.shown(row[i].value)
                               for i in order)])
    return path
