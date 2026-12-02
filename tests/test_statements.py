"""The financial statements (FA1, data/statements.py): the catalog, the
periods, reported and derived quarters, the restatement check, the years,
and the same rules on a recorded excerpt of real SEC facts."""
import csv
import json
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from quant_hub.data.fundamentals import Fact
from quant_hub.data.statements import (
    CATALOG,
    CONCEPTS,
    LINES,
    REVENUE,
    LineKind,
    Statement,
    Status,
    quarterly,
    ratios,
    trailing_twelve_months,
    write_csv,
    write_json,
    yearly,
)
from quant_hub.providers.sec_edgar import WANTED

EXCERPT = Path(__file__).parent / "data" / "sec_facts_excerpt.json"

# A calendar-year filer: its 10-Qs and 10-K, and when each was filed.
Q1, H1, N9, FY = "2024-03-31", "2024-06-30", "2024-09-30", "2024-12-31"
FILED = {"q1": ("10-Q", "2024-05-01"), "q2": ("10-Q", "2024-08-01"),
         "q3": ("10-Q", "2024-11-01"), "k": ("10-K", "2025-02-15"),
         "q1n": ("10-Q", "2025-05-01"), "k2": ("10-K", "2026-02-15"),
         "k3": ("10-K", "2027-02-15")}


def fact(concept, start, end, value, filing="q1", unit="USD"):
    form, filed = FILED[filing]
    return Fact("us-gaap", concept, unit, start, end, float(value), None, None, form, filed,
                f"{filing}-{filed}")


def ytd(concept, values, start="2024-01-01"):
    """Year-to-date facts as each filing reports them: Q1, the half, the
    nine months and the year."""
    q1, h1, n9, fy = values
    return [fact(concept, start, Q1, q1, "q1"), fact(concept, start, H1, h1, "q2"),
            fact(concept, start, N9, n9, "q3"), fact(concept, start, FY, fy, "k")]


def quarters(concept, values, filings=("q1", "q2", "q3")):
    """Quarter-length facts for Q1 to Q3, as each 10-Q reports its quarter."""
    spans = (("2024-01-01", Q1), ("2024-04-01", H1), ("2024-07-01", N9))
    return [fact(concept, s, e, v, f) for (s, e), v, f in zip(spans, values, filings,
                                                              strict=False)]


def labels(statements):
    return [p.label for p in statements.periods]


# ------------------------------------------------------------------ catalog
def test_the_catalog_has_three_statements_and_the_provider_keeps_its_concepts():
    counts = {s: sum(line.statement is s for line in CATALOG) for s in Statement}
    assert counts == {Statement.INCOME: 14, Statement.BALANCE: 16, Statement.CASH_FLOW: 12}
    assert len(LINES) == len(CATALOG)
    assert all(line.concepts or line.rule for line in CATALOG)
    assert {line.key for line in CATALOG if line.outflow} == {
        "capex", "acquisitions", "dividends_paid", "buybacks", "debt_repaid"}
    assert LINES["capex"].shown(45.0) == -45.0 and LINES["revenue"].shown(10.0) == 10.0
    assert set(REVENUE) <= CONCEPTS
    assert {("us-gaap", c) for c in CONCEPTS} <= WANTED


def test_the_first_concept_with_a_fact_wins_so_a_tag_change_is_followed():
    facts = (ytd("Revenues", (100, 210, 330, 460))
             + [fact("SalesRevenueNet", "2024-01-01", FY, 999, "k"),
                fact("SalesRevenueNet", "2023-01-01", "2023-12-31", 400, "k")])
    years = yearly(facts)
    assert labels(years) == ["FY2023", "FY2024"]
    assert [c.value for c in years.row("revenue")] == [400, 460]
    assert [c.facts[0].concept for c in years.row("revenue")] == ["SalesRevenueNet", "Revenues"]


# ----------------------------------------------------------------- quarters
def test_year_to_date_cash_flows_give_each_quarter_by_difference():
    st = quarterly(ytd("NetCashProvidedByUsedInOperatingActivities", (30, 70, 100, 150)))
    assert labels(st) == ["Q1 FY2024", "Q2 FY2024", "Q3 FY2024", "Q4 FY2024"]
    cells = st.row("operating_cash_flow")
    assert [c.value for c in cells] == [30, 40, 30, 50]
    assert [c.status for c in cells] == [Status.REPORTED] + [Status.DERIVED] * 3
    assert cells[1].note == "derived: half − first quarter"
    assert cells[3].note == "derived: year − nine months"
    assert [f.end for f in cells[3].facts] == [FY, N9]           # the longer, then the shorter
    assert [p.start for p in st.periods] == [date(2024, 1, 1), date(2024, 4, 1),
                                             date(2024, 7, 1), date(2024, 10, 1)]


def test_a_reported_quarter_wins_and_a_disagreeing_derivation_is_noted():
    facts = (ytd("NetIncomeLoss", (10, 25, 45, 70))
             + quarters("NetIncomeLoss", (10, 15, 26)))           # Q3 disagrees: 45 - 25 = 20
    cells = quarterly(facts).row("net_income")
    assert [c.status for c in cells] == [Status.REPORTED] * 3 + [Status.DERIVED]
    assert [c.value for c in cells] == [10, 15, 26, 25]
    assert cells[1].note == ""
    assert cells[2].note == "the year-to-date figures imply 20"


def test_per_share_figures_and_share_counts_are_never_derived():
    facts = (ytd("EarningsPerShareDiluted", (1.0, 2.1, 3.0, 4.2))
             + quarters("EarningsPerShareDiluted", (1.0, 1.1, 0.9)))
    facts = [replace(f, unit="USD/shares") for f in facts]
    facts += [replace(f, unit="shares") for f in
              ytd("WeightedAverageNumberOfDilutedSharesOutstanding", (10, 10, 11, 11))]
    st = quarterly(facts)
    eps, shares = st.row("eps_diluted"), st.row("shares_diluted")
    assert [c.value for c in eps] == [1.0, 1.1, 0.9, None]
    assert "can't be derived by subtraction" in eps[3].note
    assert shares[0].value == 10 and shares[1].value is None
    assert "weighted-average count" in shares[1].note


def test_pieces_from_different_restatements_are_refused():
    # The year restated two years after the nine months (MSFT's fiscal 2016 shape).
    late = [f for f in ytd("NetIncomeLoss", (10, 25, 45, 70)) if f.end != FY]
    late += [fact("NetIncomeLoss", "2024-01-01", FY, 70, "k"),
             fact("NetIncomeLoss", "2024-01-01", FY, 90, "k3")]
    q4 = quarterly(late).row("net_income")[3]
    assert q4.status is Status.MISSING
    assert "different restatements: the year as filed 2027-02-15, the nine months as " \
           "filed 2024-11-01" in q4.note
    # The nine months restated after the year (MSFT's fiscal 2017 revenue under its old tag).
    early = ytd("NetIncomeLoss", (10, 25, 45, 70)) + [
        fact("NetIncomeLoss", "2024-01-01", N9, 47, "q1n")]
    assert quarterly(early).row("net_income")[3].status is Status.MISSING
    # Both restated a quarter apart, in order: accepted.
    both = ytd("NetIncomeLoss", (10, 25, 45, 70)) + [
        fact("NetIncomeLoss", "2024-01-01", N9, 47, "q1n"),
        fact("NetIncomeLoss", "2024-01-01", FY, 75, "k2")]
    assert quarterly(both).row("net_income")[3].value == 28


def test_a_missing_piece_names_what_it_needed():
    facts = [f for f in ytd("NetCashProvidedByUsedInOperatingActivities", (30, 70, 100, 150))
             if f.end != H1]
    cells = quarterly(facts).row("operating_cash_flow")
    assert [c.status for c in cells] == [Status.REPORTED, Status.DERIVED]   # Q2, Q3 unplaced
    assert labels(quarterly(facts)) == ["Q1 FY2024", "Q4 FY2024"]
    cells = quarterly(ytd("Revenues", (1, 2, 3, 4))).row("operating_cash_flow")
    assert cells[2].note.startswith("no NetCashProvidedByUsedInOperatingActivities / ")
    assert cells[2].note.endswith("nor a nine months and half to derive it from")


def test_the_balance_sheet_is_read_at_each_quarter_end_with_the_debt_rules():
    facts = ytd("Revenues", (1, 2, 3, 4)) + [
        fact("Assets", None, Q1, 500, "q1"), fact("Assets", None, FY, 560, "k"),
        fact("DebtCurrent", None, Q1, 40, "q1"),
        fact("CommercialPaper", None, FY, 20, "k"), fact("LongTermDebtCurrent", None, FY, 30, "k"),
        fact("LongTermDebtNoncurrent", None, Q1, 200, "q1"),
        fact("LongTermDebt", None, FY, 248, "k")]
    st = quarterly(facts)
    assert [c.value for c in st.row("total_assets")] == [500, None, None, 560]
    assert st.row("total_assets")[1].note == "no Assets fact at 2024-06-30"
    current, long_term = st.row("current_debt"), st.row("long_term_debt")
    assert current[0].status is Status.REPORTED and current[0].value == 40
    assert current[3].status is Status.COMPUTED and current[3].value == 50
    assert current[3].note == "computed: CommercialPaper + LongTermDebtCurrent"
    assert long_term[0].value == 200
    assert long_term[3].value == 218 and long_term[3].note.endswith("− LongTermDebtCurrent")


def test_free_cash_flow_is_computed_and_says_what_it_lacks():
    facts = (ytd("NetCashProvidedByUsedInOperatingActivities", (30, 70, 100, 150))
             + ytd("PaymentsToAcquirePropertyPlantAndEquipment", (5, 12, 20, 30)))
    st = quarterly(facts)
    fcf = st.row("free_cash_flow")
    assert [c.value for c in fcf] == [25, 33, 22, 40]
    assert fcf[0].status is Status.COMPUTED and fcf[0].note == "computed: operating cash flow − capex"
    only = quarterly(ytd("NetCashProvidedByUsedInOperatingActivities", (30, 70, 100, 150)))
    assert only.row("free_cash_flow")[0].note == "needs operating cash flow and capex: no capex"


def test_trailing_twelve_months_sum_four_consecutive_quarters_of_a_flow():
    facts = (ytd("NetCashProvidedByUsedInOperatingActivities", (30, 70, 100, 150))
             + ytd("EarningsPerShareBasic", (1, 2, 3, 4)))
    st = quarterly(facts)
    ttm = trailing_twelve_months(st, "operating_cash_flow")
    assert ttm.value == 150 and ttm.note == "computed: Q1 FY2024 to Q4 FY2024"
    assert trailing_twelve_months(st, "eps_basic").note == "only flows are summed over four quarters"
    assert trailing_twelve_months(st, "capex").note == "Q1 FY2024, Q2 FY2024, Q3 FY2024, " \
                                                       "Q4 FY2024 are missing"
    short = quarterly(facts, count=3)
    assert trailing_twelve_months(short, "operating_cash_flow").note == "3 quarters, not four"
    with pytest.raises(ValueError, match="quarterly view"):
        trailing_twelve_months(yearly(facts), "operating_cash_flow")


def test_the_year_in_progress_and_the_count():
    facts = ytd("Revenues", (100, 210, 330, 460)) + [
        fact("Revenues", "2025-01-01", "2025-03-31", 120, "q1n")]
    st = quarterly(facts)
    assert labels(st)[-1] == "Q1 FY2025" and st.cell("revenue", "Q1 FY2025").value == 120
    assert labels(quarterly(facts, count=2)) == ["Q4 FY2024", "Q1 FY2025"]
    assert labels(yearly(facts)) == ["FY2024"]                    # the year isn't over
    with pytest.raises(ValueError, match="at least 1"):
        quarterly(facts, count=0)


def test_the_years_use_the_latest_filing_and_name_a_restatement():
    facts = [fact("NetIncomeLoss", "2024-01-01", FY, 70, "k"),
             fact("NetIncomeLoss", "2024-01-01", FY, 75, "k2"),
             fact("ProfitLoss", "2023-01-01", "2023-12-31", 60, "k")]
    cells = yearly(facts).row("net_income")
    assert [c.value for c in cells] == [60, 75]
    assert cells[0].note == "includes noncontrolling interests"
    assert cells[1].note == "restated: first filed as 70 in the 10-K filed 2025-02-15"


def test_an_annual_filer_has_years_and_no_quarters():
    facts = [Fact("us-gaap", "Revenues", "EUR", "2024-01-01", FY, 400.0, 2024, "FY", "20-F",
                  "2025-04-01", "a")]
    st = quarterly(facts)
    assert st.periods == () and st.currency == "EUR"
    assert st.note == "the filer files annually (20-F or 40-F), so there are no quarters"
    assert yearly(facts).row("revenue")[0].value == 400
    assert yearly([]).note == "no year-length facts"


def test_a_line_the_filer_never_tags_is_missing_with_its_concepts():
    st = yearly(ytd("Revenues", (1, 2, 3, 4)))
    gross = st.row("gross_profit")[0]
    assert gross.status is Status.MISSING and gross.note == "no GrossProfit fact for FY2024"
    assert all(LINES[k].kind is LineKind.INSTANT for k in ("cash", "equity"))


# --------------------------------------------------- the recorded SEC excerpt
def excerpt(cik, *concepts, drop_quarters=False):
    """Real facts (tests/data/sec_facts_excerpt.json), optionally without
    the quarter-length ones, so every quarter after the first is derived."""
    doc = json.loads(EXCERPT.read_text(encoding="utf-8"))
    chosen = [f for f in doc["facts"] if f["cik"] == cik and f["concept"] in concepts]

    def days(f):
        return (date.fromisoformat(f["end"]) - date.fromisoformat(f["start"])).days

    year_starts = {f["start"] for f in chosen if days(f) > 350}
    out = []
    for f in chosen:
        if drop_quarters and days(f) < 100 and f["start"] not in year_starts:
            continue                       # a quarter after the first: derive it instead
        out.append(Fact(f["taxonomy"], f["concept"], f["unit"], f["start"], f["end"],
                        f["value"], f["fiscal_year"], f["fiscal_period"], f["form"], f["filed"],
                        f["accession"]))
    return out


MSFT, AAPL = 789019, 320193
M = 1e6


def test_the_excerpt_is_what_was_recorded():
    doc = json.loads(EXCERPT.read_text(encoding="utf-8"))
    assert doc["retrieved"] == "2026-12-01" and len(doc["facts"]) == 126


def test_msft_fiscal_2016_q4_is_the_reported_quarter_not_a_mixed_derivation():
    st = quarterly(excerpt(MSFT, "NetIncomeLoss"))
    assert st.cell("net_income", "Q4 FY2016").value == 3122 * M          # not 20,539 - 13,676
    derived = quarterly(excerpt(MSFT, "NetIncomeLoss", drop_quarters=True))
    q4 = derived.cell("net_income", "Q4 FY2016")
    assert q4.status is Status.MISSING and "different restatements" in q4.note
    q4_2017 = derived.cell("net_income", "Q4 FY2017")                   # restated in step
    assert q4_2017.status is Status.DERIVED and q4_2017.value == 8069 * M


def test_aapl_fiscal_2009_quarters_derive_on_one_basis():
    st = quarterly(excerpt(AAPL, "NetIncomeLoss", drop_quarters=True))
    assert st.cell("net_income", "Q2 FY2009").value == 1620 * M
    assert st.cell("net_income", "Q3 FY2009").value == 1828 * M          # not 1,229 - mixed
    # The 10-K/A restated the year before the nine months were: refused, conservatively.
    assert st.cell("net_income", "Q4 FY2009").status is Status.MISSING
    reported = quarterly(excerpt(AAPL, "NetIncomeLoss"))
    assert reported.cell("net_income", "Q4 FY2009").value == 2532 * M


def test_aapl_dividends_note_the_two_quarters_restated_apart():
    st = quarterly(excerpt(AAPL, "PaymentsOfDividends"))
    q4 = st.cell("dividends_paid", "Q4 FY2016")
    assert q4.value == 3071 * M and q4.note == "the year-to-date figures imply 3,092,000,000"
    assert st.cell("dividends_paid", "Q2 FY2017").note == \
        "the year-to-date figures imply 3,004,000,000"
    assert st.cell("dividends_paid", "Q3 FY2017").status is Status.MISSING
    assert st.cell("dividends_paid", "Q4 FY2017").value == 3270 * M


def test_msft_fiscal_2017_revenue_across_two_tags_sums_to_the_restated_year():
    facts = excerpt(MSFT, "SalesRevenueNet", "RevenueFromContractWithCustomerExcludingAssessedTax")
    st = quarterly(facts)
    first = st.cell("revenue", "Q1 FY2017")
    assert first.facts[0].concept == "SalesRevenueNet"                 # the new tag says Jul 2
    assert trailing_twelve_months(st, "revenue").value == 96571 * M
    assert yearly(facts).cell("revenue", "FY2017").value == 96571 * M


def test_aapl_year_to_date_cash_flows_derive_every_quarter():
    st = quarterly(excerpt(AAPL, "NetCashProvidedByUsedInOperatingActivities"))
    assert [c.value / M for c in st.row("operating_cash_flow")] == [34005, 28560, 26380, 21598]
    assert trailing_twelve_months(st, "operating_cash_flow").value == 110543 * M


def test_on_the_excerpt_only_the_two_dividend_quarters_disagree():
    notes = []
    for cik, concepts in ((MSFT, ("NetIncomeLoss",)), (AAPL, ("NetIncomeLoss",)),
                          (AAPL, ("PaymentsOfDividends",)),
                          (MSFT, ("SalesRevenueNet",
                                  "RevenueFromContractWithCustomerExcludingAssessedTax")),
                          (AAPL, ("NetCashProvidedByUsedInOperatingActivities",))):
        st = quarterly(excerpt(cik, *concepts))
        for key in ("net_income", "dividends_paid", "revenue", "operating_cash_flow"):
            notes += [(cik, p.label) for p, c in zip(st.periods, st.row(key), strict=True)
                      if "imply" in c.note]
    assert notes == [(AAPL, "Q4 FY2016"), (AAPL, "Q2 FY2017")]

# ------------------------------------------------------ ratios and exports (FA2)
def two_years():
    """Revenue, gross profit and net income for 2023 and 2024, year to date,
    and capex: enough for every ratio, quarterly and yearly."""
    facts = []
    for year, scale in ((2023, 1.0), (2024, 1.2)):
        s = f"{year}-01-01"
        ends = (f"{year}-03-31", f"{year}-06-30", f"{year}-09-30", f"{year}-12-31")
        filings = ("q1", "q2", "q3", "k") if year == 2024 else ("q1", "q1", "q1", "q1")
        for concept, values in (("Revenues", (100, 210, 330, 460)),
                                ("GrossProfit", (40, 84, 132, 184)),
                                ("NetIncomeLoss", (10, 21, 33, 46)),
                                ("PaymentsToAcquirePropertyPlantAndEquipment", (5, 10, 15, 20))):
            for end, value, filing in zip(ends, values, filings, strict=True):
                facts.append(fact(concept, s, end, value * scale, filing))
    return facts


def test_last_keeps_the_latest_periods():
    st = quarterly(two_years())
    assert len(st.periods) == 8
    last = st.last(3)
    assert labels(last) == ["Q2 FY2024", "Q3 FY2024", "Q4 FY2024"]
    assert last.row("revenue") == st.row("revenue")[-3:]
    assert st.last(20).periods == st.periods


def test_margins_and_growth_are_computed_with_their_parts():
    st = quarterly(two_years())
    table = ratios(st)
    assert [round(c.value, 6) for c in table["gross_margin"]] == [0.4] * 8
    assert table["net_margin"][7].note == "computed: net income ÷ revenue"
    growth = table["revenue_growth"]
    assert growth[0].status is Status.MISSING and growth[0].note == "no Q1 FY2022 in the statements"
    assert growth[4].value == pytest.approx(0.2)
    assert growth[4].note == "computed: revenue, Q1 FY2024 over Q1 FY2023"
    assert len(growth[4].facts) == 2
    yearly_growth = ratios(yearly(two_years()))["revenue_growth"]
    assert yearly_growth[1].value == pytest.approx(0.2)
    untagged = ratios(quarterly(ytd("Revenues", (100, 210, 330, 460))))["gross_margin"][0]
    assert untagged.note == "no gross profit: no GrossProfit fact for Q1 FY2024"


def test_exports_write_the_statement_as_shown(tmp_path):
    st = quarterly(two_years()).last(4)
    path = write_csv(st, Statement.CASH_FLOW, tmp_path / "cf.csv")
    rows = list(csv.reader(path.open(encoding="utf-8", newline="")))
    assert rows[0] == ["line", "label", "Q4 FY2024", "Q3 FY2024", "Q2 FY2024", "Q1 FY2024"]
    capex = next(r for r in rows if r[0] == "capex")
    assert [float(v) for v in capex[2:]] == [-6.0, -6.0, -6.0, -6.0]       # outflows negative
    assert next(r for r in rows if r[0] == "acquisitions")[2:] == ["", "", "", ""]
    doc = json.loads(write_json(st, Statement.INCOME, tmp_path / "is.json", company="DEMO",
                                cik=1234, ticker="DEMO").read_text(encoding="utf-8"))
    assert doc["statement"] == "Income statement" and doc["view"] == "quarterly"
    assert [p["label"] for p in doc["periods"]][0] == "Q4 FY2024"
    revenue = next(line for line in doc["lines"] if line["key"] == "revenue")
    q4 = revenue["cells"][0]
    assert q4["status"] == "derived" and q4["value"] == pytest.approx(156.0)
    assert [f["end"] for f in q4["facts"]] == ["2024-12-31", "2024-09-30"]
    assert q4["facts"][0]["accession"] == "k-2025-02-15"

