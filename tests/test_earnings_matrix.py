"""The earnings matrix (EM, data/earnings_matrix.py): the metrics, the
matrix, growth, the multiples and the exports; and its service."""
import csv
import json
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest

from quant_hub.data.earnings_matrix import (
    GODEL_METRICS,
    LATEST,
    ROWS,
    growth,
    is_nm,
    matrix,
    metric_row,
    metrics,
    multiples,
    write_csv,
    write_json,
)
from quant_hub.data.fundamentals import Fact
from quant_hub.data.statements import Status, quarterly, yearly
from quant_hub.data.types import PriceBasis
from quant_hub.services.earnings_matrix import EarningsMatrixService
from quant_hub.services.fundamentals import FundamentalsService
from quant_hub.services.workstation import WorkstationService
from quant_hub.storage.bar_store import BarStore, InstrumentKey
from quant_hub.storage.fundamentals_store import FundamentalsStore

EXCERPT = Path(__file__).parent / "data" / "sec_facts_excerpt.json"
FILED = {2023: ("2023-05-01", "2023-08-01", "2023-11-01", "2024-02-15"),
         2024: ("2024-05-01", "2024-08-01", "2024-11-01", "2025-02-15")}


def fact(concept, start, end, value, filed, form="10-Q", unit="USD", taxonomy="us-gaap"):
    return Fact(taxonomy, concept, unit, start, end, float(value), None, None, form, filed,
                f"{form}-{filed}")


def year(concept, fy, per_quarter):
    """Year-to-date facts for a calendar year, each in its own filing."""
    ends = (f"{fy}-03-31", f"{fy}-06-30", f"{fy}-09-30", f"{fy}-12-31")
    forms = ("10-Q", "10-Q", "10-Q", "10-K")
    return [fact(concept, f"{fy}-01-01", end, per_quarter * (n + 1), filed, form)
            for n, (end, filed, form) in enumerate(zip(ends, FILED[fy], forms, strict=True))]


def balance(concept, fy, value):
    ends = (f"{fy}-03-31", f"{fy}-06-30", f"{fy}-09-30", f"{fy}-12-31")
    forms = ("10-Q", "10-Q", "10-Q", "10-K")
    return [fact(concept, None, end, value, filed, form)
            for end, filed, form in zip(ends, FILED[fy], forms, strict=True)]


def book(net_2023=10, net_2024=15):
    """Two calendar years of a small filer (per quarter): revenue 100 then
    120, operating income 20 then 25, D&A 5, net income as given, OCF 30,
    capex 10, dividends 4; equity 200 then 250, cash 50, short-term
    investments 20, current debt 30, long-term debt 100."""
    facts = []
    for fy, revenue, oi, net, equity in ((2023, 100, 20, net_2023, 200),
                                         (2024, 120, 25, net_2024, 250)):
        facts += year("Revenues", fy, revenue)
        facts += year("OperatingIncomeLoss", fy, oi)
        facts += year("DepreciationDepletionAndAmortization", fy, 5)
        facts += year("NetIncomeLoss", fy, net)
        facts += year("NetCashProvidedByUsedInOperatingActivities", fy, 30)
        facts += year("PaymentsToAcquirePropertyPlantAndEquipment", fy, 10)
        facts += year("PaymentsOfDividends", fy, 4)
        facts += balance("StockholdersEquity", fy, equity)
        facts += balance("CashAndCashEquivalentsAtCarryingValue", fy, 50)
        facts += balance("ShortTermInvestments", fy, 20)
        facts += balance("DebtCurrent", fy, 30)
        facts += balance("LongTermDebtNoncurrent", fy, 100)
    return facts


def cover(*dated):
    return [fact("EntityCommonStockSharesOutstanding", None, d, n, d, "10-K", "shares", "dei")
            for d, n in dated]


CLOSES = pd.Series([10.0, 12.0, 13.0],
                   index=pd.to_datetime(["2023-12-29", "2024-12-31", "2025-03-14"]))
COVER = cover(("2024-01-25", 100), ("2025-01-27", 100), ("2025-04-20", 101))


def statements(facts=None):
    facts = book() if facts is None else facts
    return quarterly(facts, 40), yearly(facts, 10)


# ----------------------------------------------------------------- metrics
def test_godels_metrics_come_first_then_the_catalog():
    keys = [m.key for m in metrics()]
    assert keys[:11] == list(GODEL_METRICS) and len(keys) == 43
    assert len(set(keys)) == 43


def test_ebitda_is_operating_income_plus_d_and_a():
    q, _y = statements()
    cells = metric_row(q, "ebitda")
    assert [c.value for c in cells] == [25.0] * 4 + [30.0] * 4
    assert cells[1].note == ("computed: operating income + D&A "
                             "(operating income and D&A derived)")
    lone = [f for f in book() if f.concept != "DepreciationDepletionAndAmortization"]
    missing = metric_row(quarterly(lone, 40), "ebitda")[0]
    assert missing.status is Status.MISSING
    assert missing.note == "EBITDA needs operating income and D&A: no D&A"


# ------------------------------------------------------------------ matrix
def test_the_matrix_lays_quarters_and_years_out_latest_first():
    q, y = statements()
    m = matrix(q, y, "revenue")
    assert m.years == (2024, 2023)
    assert [c.value for c in m.cells["Q2"]] == [120.0, 100.0]
    assert [c.value for c in m.cells["Year"]] == [480.0, 400.0]
    assert m.cells["Q2"][0].status is Status.DERIVED
    equity = matrix(q, y, "equity")
    assert equity.cell("Year", 2024).value == equity.cell("Q4", 2024).value == 250.0
    assert m.first(1).years == (2024,) and len(m.first(1).cells["Q1"]) == 1


def test_a_year_in_progress_has_quarters_and_no_year_yet():
    facts = book() + [fact("Revenues", "2025-01-01", "2025-03-31", 130, "2025-05-01")]
    q, y = statements(facts)
    m = matrix(q, y, "revenue")
    assert m.years == (2025, 2024, 2023)
    assert m.cell("Q1", 2025).value == 130.0
    assert m.cell("Year", 2025).note == "FY2025 isn't over"
    assert m.cell("Q2", 2025).note == "no Q2 FY2025 in the stored filings"


# ------------------------------------------------------------------ growth
def test_growth_year_over_year_and_period_over_period():
    q, y = statements()
    m = matrix(q, y, "revenue")
    yoy = growth(m)
    assert yoy["Q3"][0].value == pytest.approx(0.2)
    assert yoy["Q3"][0].note == "computed: Q3 FY2024 over Q3 FY2023"
    assert yoy["Year"][0].value == pytest.approx(0.2)
    assert yoy["Q1"][1].note == "no Q1 FY2022 in the matrix"
    pop = growth(m, period_over_period=True)
    assert pop["Q1"][0].value == pytest.approx(0.2)                 # Q1 2024 over Q4 2023
    assert pop["Q1"][0].note == "computed: Q1 FY2024 over Q4 FY2023"
    assert pop["Q3"][0].value == pytest.approx(0.0)
    assert pop["Year"][0].value == pytest.approx(0.2)              # the year stays YoY


def test_growth_from_a_loss_is_not_meaningful():
    q, y = statements(book(net_2023=-10, net_2024=15))
    cell = growth(matrix(q, y, "net_income"))["Q1"][0]
    assert is_nm(cell) and cell.note == "n/m: the base, Q1 FY2023, is zero or negative"


# --------------------------------------------------------------- multiples
def test_the_multiples_at_the_latest_close_and_each_year_end():
    q, y = statements()
    latest, fy2024, fy2023 = multiples(q, y, CLOSES, COVER)
    assert [c.label for c in (latest, fy2024, fy2023)] == [LATEST, "FY2024", "FY2023"]
    assert latest.market_cap.value == pytest.approx(13.0 * 101)
    assert "the close 13.00 on 2025-03-14 × 101 shares outstanding (cover page, " \
           "2025-04-20)" in latest.market_cap.note
    assert latest.enterprise_value.value == pytest.approx(1313 + 30 + 100 - 50 - 20)
    assert latest.ratios["pe"].value == pytest.approx(1313 / 60)
    assert latest.ratios["pe"].note == ("computed: market cap ÷ net income (last 4Q, "
                                        "Q1 FY2024 to Q4 FY2024)")
    assert latest.ratios["ev_ebitda"].value == pytest.approx(1373 / 120)
    assert latest.ratios["ev_fcf"].value == pytest.approx(1373 / 80)
    assert latest.ratios["pb"].value == pytest.approx(1313 / 250)
    assert latest.ratios["dividend_yield"].value == pytest.approx(16 / 1313)
    assert fy2024.market_cap.value == pytest.approx(12.0 * 100)
    assert fy2024.ratios["pe"].value == pytest.approx(20.0)
    assert fy2023.market_cap.value == pytest.approx(10.0 * 100)   # Dec 29: within a week
    assert fy2023.ratios["ps"].value == pytest.approx(2.5)


def test_a_loss_and_missing_parts_are_named():
    q, y = statements(book(net_2024=-5))
    latest = multiples(q, y, CLOSES, COVER)[0]
    assert is_nm(latest.ratios["pe"])
    assert latest.ratios["pe"].note == "n/m: net income (last 4Q, Q1 FY2024 to Q4 FY2024) " \
                                       "is zero or negative"
    no_debt = [f for f in book() if f.concept not in ("DebtCurrent", "ShortTermInvestments")]
    ev = multiples(*statements(no_debt), CLOSES, COVER)[0].enterprise_value
    assert ev.value == pytest.approx(1313 + 100 - 50)
    assert ev.note.endswith("no current debt, short-term investments tagged, counted as zero")
    parts = ("DebtCurrent", "LongTermDebtNoncurrent", "CashAndCashEquivalentsAtCarryingValue",
             "ShortTermInvestments")
    bare = multiples(*statements([f for f in book() if f.concept not in parts]), CLOSES, COVER)
    assert bare[0].enterprise_value.note == ("no debt, cash or short-term investments at the "
                                             "period's end")
    assert bare[0].ratios["ev_sales"].note.startswith("no EV")


def test_closes_and_shares_that_arent_there():
    q, y = statements()
    early = pd.Series([12.0], index=pd.to_datetime(["2024-12-10"]))    # 3 weeks before
    fy2024 = multiples(q, y, early, COVER)[1]
    assert fy2024.market_cap.note == "no stored close for the date"
    none = multiples(q, y, None, COVER)[0]
    assert none.ratios["pe"].note.startswith("no market cap")
    weighted = [fact("WeightedAverageNumberOfDilutedSharesOutstanding", "2024-01-01",
                     "2024-12-31", 98, "2025-02-15", "10-K", "shares")]
    stand_in = multiples(*statements(book() + weighted), CLOSES, [])[1]
    assert stand_in.market_cap.value == pytest.approx(12.0 * 98)
    assert "weighted-average diluted shares (no cover-page count, so a stand-in)" \
        in stand_in.market_cap.note


@pytest.fixture
def split_history():
    """Two calendar years of filings with room for later closes and cover dates."""
    today = date.today()
    last_end = today.replace(year=today.year - 2, month=12, day=31)
    shift = last_end.year - 2024

    def shifted(iso):
        day = date.fromisoformat(iso)
        return day.replace(year=day.year + shift).isoformat()

    facts = [replace(f, start=shifted(f.start) if f.start else None, end=shifted(f.end),
                     filed=shifted(f.filed)) for f in book(net_2023=5_000_000_000)]
    first_end = last_end.replace(year=last_end.year - 1)
    closes = pd.Series([100.0, 120.0, 130.0],
                       index=pd.to_datetime([first_end, last_end, last_end + timedelta(days=90)]))
    return facts, closes, first_end, last_end


@pytest.mark.parametrize("new_count", [4_000_000_000, 100_000_000, 1_200_000_000],
                         ids=["forward", "reverse", "20-percent-boundary"])
def test_multiples_are_missing_for_counts_before_a_share_jump(split_history, new_count):
    facts, closes, first_end, last_end = split_history
    before = first_end + timedelta(days=30)
    after = before + timedelta(days=90)
    counts = cover((before.isoformat(), 1_000_000_000), (after.isoformat(), new_count),
                   ((last_end + timedelta(days=30)).isoformat(), new_count))
    latest, after_jump, before_jump = multiples(*statements(facts), closes, counts)

    reason = (f"the share count went from 1,000,000,000 ({before}) to {new_count:,} ({after}), "
              "a split or a large issue: stored closes are adjusted for later splits "
              "and this count isn't")
    assert before_jump.market_cap.note == reason
    for cell in (before_jump.market_cap, before_jump.enterprise_value, *before_jump.ratios.values()):
        assert cell.status == Status.MISSING
        assert cell.value is None
        assert reason in cell.note

    assert latest.label == LATEST
    for column, price in ((after_jump, 120.0), (latest, 130.0)):
        cap = price * new_count
        assert column.market_cap.value == cap
        assert column.enterprise_value.value == cap + 60
        assert column.ratios["pe"].value == pytest.approx(cap / 60)
        assert all(cell.value is not None for cell in column.ratios.values())


def test_quarterly_share_drift_does_not_accumulate_into_a_jump(split_history):
    facts, closes, first_end, _ = split_history
    first_cover = first_end + timedelta(days=30)
    days = [first_cover + timedelta(days=90 * n) for n in range(9)]
    counts = cover(*[(day.isoformat(), 1_000_000_000 + 40_000_000 * n)
                     for n, day in enumerate(days)])
    closes.loc[pd.Timestamp(days[-1])] = 130.0
    before_drift = multiples(*statements(facts), closes.sort_index(), counts)[-1]
    assert before_drift.market_cap.value == 100_000_000_000


def test_a_jump_between_year_end_and_its_cover_date_is_already_in_the_count(split_history):
    facts, closes, first_end, _ = split_history
    counts = cover(((first_end - timedelta(days=60)).isoformat(), 1_000_000_000),
                   ((first_end + timedelta(days=30)).isoformat(), 4_000_000_000))
    after_jump = multiples(*statements(facts), closes, counts)[-1]
    assert after_jump.market_cap.value == 400_000_000_000
    assert after_jump.ratios["pe"].value == pytest.approx(20.0)


@pytest.mark.parametrize("days_after_year_end", [0, 30], ids=["before-pair", "on-first-count"])
def test_the_share_jump_cutoff_uses_the_earlier_count(split_history, days_after_year_end):
    facts, closes, first_end, _ = split_history
    trimmed = closes.iloc[:1].copy()
    if days_after_year_end:
        trimmed.loc[pd.Timestamp(first_end + timedelta(days=days_after_year_end))] = 110.0
    counts = cover(((first_end + timedelta(days=30)).isoformat(), 1_000_000_000),
                   ((first_end + timedelta(days=120)).isoformat(), 4_000_000_000))
    before_jump = multiples(*statements(facts), trimmed, counts)[-1]
    if days_after_year_end:
        assert before_jump.market_cap.value is None
        assert "a split or a large issue" in before_jump.market_cap.note
    else:
        assert before_jump.market_cap.value == 100_000_000_000


def test_dividend_yield_explains_the_share_jump_without_a_dividend_fact(split_history):
    facts, closes, first_end, _ = split_history
    facts = [f for f in facts if f.concept != "PaymentsOfDividends"]
    counts = cover(((first_end + timedelta(days=30)).isoformat(), 1_000_000_000),
                   ((first_end + timedelta(days=120)).isoformat(), 4_000_000_000))
    before_jump = multiples(*statements(facts), closes, counts)[-1]
    dividend_yield = before_jump.ratios["dividend_yield"]
    assert dividend_yield.value is None
    assert "a split or a large issue" in dividend_yield.note


def test_a_weighted_average_share_count_is_dated_at_its_period_end(split_history):
    facts, closes, first_end, _ = split_history
    before = first_end - timedelta(days=60)
    after = first_end + timedelta(days=180)  # outside the 10-K cover window
    filed = first_end + timedelta(days=45)
    weighted = fact("WeightedAverageNumberOfDilutedSharesOutstanding",
                    first_end.replace(month=1, day=1).isoformat(), first_end.isoformat(),
                    1_000_000_000, filed.isoformat(), "10-K", "shares")
    counts = cover((before.isoformat(), 1_000_000_000), (after.isoformat(), 4_000_000_000))
    q, y = statements(facts + [weighted])
    assert multiples(q, y, closes, counts[:1])[-1].market_cap.value == 100_000_000_000
    stand_in = multiples(q, y, closes, counts)[-1].market_cap
    assert stand_in.value is None
    assert f"1,000,000,000 ({before}) to 4,000,000,000 ({after})" in stand_in.note


def test_cover_counts_use_the_last_filed_on_each_date_and_skip_nonpositive_counts(split_history):
    facts, closes, first_end, _ = split_history
    first_cover = first_end + timedelta(days=30)
    counts = cover((first_cover.isoformat(), 4_000_000_000),
                   ((first_cover + timedelta(days=60)).isoformat(), 0),
                   ((first_cover + timedelta(days=90)).isoformat(), 1_000_000_000))
    amended = replace(counts[0], value=1_000_000_000, form="10-K/A",
                      filed=(first_cover + timedelta(days=5)).isoformat())
    column = multiples(*statements(facts), closes, [amended, *counts])[-1]
    assert column.market_cap.value == 100_000_000_000
    assert column.market_cap.facts == (amended,)


def test_a_filer_in_another_currency_has_no_multiples():
    facts = [Fact(f.taxonomy, f.concept, "EUR" if f.unit == "USD" else f.unit, *(
        getattr(f, k) for k in ("start", "end", "value", "fiscal_year", "fiscal_period",
                                "form", "filed", "accession"))) for f in book()]
    (only,) = multiples(*statements(facts), CLOSES, COVER)
    assert only.ratios["pe"].note == ("the statements are in EUR and the closes in USD: no "
                                      "FX rate is stored")


# ---------------------------------------------------------------- exports
def test_exports_write_the_matrix_and_the_multiples(tmp_path):
    q, y = statements()
    m = matrix(q, y, "revenue")
    rows = list(csv.reader(write_csv(m, tmp_path / "m.csv").open(encoding="utf-8")))
    assert rows[0] == ["row", "FY2024", "FY2023"]
    assert rows[1] == ["Q1", "120.0", "100.0"] and rows[5][0] == "Year"
    rates = list(csv.reader(write_csv(m, tmp_path / "g.csv", growth(m)).open(encoding="utf-8")))
    assert float(rates[1][1]) == pytest.approx(0.2) and rates[1][2] == ""
    doc = json.loads(write_json(m, multiples(q, y, CLOSES, COVER), tmp_path / "m.json",
                                company="DEMO").read_text(encoding="utf-8"))
    assert doc["metric"] == "Revenue" and doc["company"] == "DEMO"
    assert doc["matrix"]["Q2"]["FY2024"]["status"] == "derived"
    assert len(doc["matrix"]["Q2"]["FY2024"]["facts"]) == 2
    assert doc["growth_pop"]["Q1"]["FY2024"]["value"] == pytest.approx(0.2)
    assert doc["multiples"][LATEST]["pe"]["value"] == pytest.approx(1313 / 60)


def test_on_msfts_recorded_facts_the_matrix_is_fa1s_cells():
    raw = json.loads(EXCERPT.read_text(encoding="utf-8"))["facts"]
    facts = [Fact(f["taxonomy"], f["concept"], f["unit"], f["start"], f["end"], f["value"],
                  f["fiscal_year"], f["fiscal_period"], f["form"], f["filed"], f["accession"])
             for f in raw if f["cik"] == 789019]
    q, y = quarterly(facts, 40), yearly(facts, 10)
    m = matrix(q, y, "net_income")
    assert m.years == (2017, 2016)
    assert m.cell("Q4", 2016) == q.cell("net_income", "Q4 FY2016")
    assert m.cell("Q4", 2016).value == 3122e6 and m.cell("Year", 2016).value == 20539e6
    assert growth(m)["Year"][0].value == pytest.approx(25489 / 20539 - 1)
    assert all(row in m.cells for row in ROWS)


# ----------------------------------------------------------------- service
@pytest.fixture
def service(tmp_path):
    db = tmp_path / "store.db"
    store = FundamentalsStore(db)
    store.save_facts(1234, "DEMO Corp", book() + COVER, datetime(2026, 1, 1))
    store.save_tickers({"DEMO": (1234, "DEMO Corp")}, datetime(2026, 1, 1))
    bars = BarStore(db)
    frame = pd.DataFrame({"open": CLOSES, "high": CLOSES, "low": CLOSES, "close": CLOSES,
                          "volume": 1e6}, index=CLOSES.index)
    bars.insert_bars(InstrumentKey("DEMO"), "massive", "1 day", frame, PriceBasis.TRADED)
    bars.insert_bars(InstrumentKey("DEMO"), "ibkr", "1 day", frame.iloc[:2],
                     PriceBasis.TRADED)
    bars.insert_bars(InstrumentKey("ADJ"), "massive", "1 day", frame, PriceBasis.ADJUSTED)
    return (EarningsMatrixService(FundamentalsService(store, ""), WorkstationService(bars)),
            store)


def test_the_service_gathers_statements_shares_and_the_latest_closes(service):
    svc, _store = service
    data = svc.load("DEMO")
    assert data.statements.cover_shares and len(data.statements.cover_shares) == 3
    assert data.closes.index[-1] == pd.Timestamp("2025-03-14")      # Massive reaches latest
    assert data.closes_note == "DEMO closes from MASSIVE, traded, through 2025-03-14"
    assert not svc.has_identity
    assert len(data.statements.yearly.periods) == 2


def test_the_service_says_why_there_are_no_closes(service):
    svc, store = service
    store.save_tickers({"DEMO": (1234, "DEMO Corp"), "NONE": (1234, "DEMO Corp"),
                        "ADJ": (1234, "DEMO Corp")}, datetime(2026, 1, 1))
    assert svc.load("NONE").closes_note == ("no stored daily closes for NONE: sync them on "
                                            "the Regression page for the multiples")
    assert svc.load("ADJ").closes_note.endswith("(no traded prices stored, so adjusted ones)")
    assert date(2025, 3, 14) == svc.load("DEMO").closes.index[-1].date()
