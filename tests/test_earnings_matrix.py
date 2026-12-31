"""The earnings matrix (EM, data/earnings_matrix.py): the metrics, the
matrix, growth, the multiples and the exports; and its service."""
import csv
import json
from dataclasses import replace
from datetime import date, datetime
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
    assert stand_in.market_cap.note.endswith(
        "98 weighted-average diluted shares for FY2024, a stand-in: no cover-page share count "
        "stored for FY2024")
    assert stand_in.market_cap.facts == tuple(weighted)


# ------------------------------------------------- share counts too old (D208)
def diluted(end="2024-12-31", shares=98, start="2024-10-01", form="10-K"):
    return fact("WeightedAverageNumberOfDilutedSharesOutstanding", start, end, shares,
                "2025-02-15", form, "shares")


OLD = cover(("2011-04-29", 941_481))


def test_a_company_with_two_classes_has_no_cap_from_an_old_count():
    """BRK.B: the newest count in the SEC's facts is class A's from 2011, and its
    diluted shares are filed by class too, so nothing stands in."""
    latest, fy2024, _fy2023 = multiples(*statements(), CLOSES, OLD)
    assert latest.market_cap.value is None and latest.market_cap.facts == ()
    assert latest.market_cap.note.startswith(
        "no share count: the newest cover-page share count stored is from 2011-04-29, too old to "
        "use on 2025-03-14 (")
    assert latest.market_cap.note.endswith(
        ", and no weighted-average diluted shares for Q4 FY2024 to stand in")
    for cell in (latest.enterprise_value, *latest.ratios.values()):
        assert cell.value is None and "from 2011-04-29, too old" in cell.note
    assert fy2024.market_cap.note == (
        "no share count: no cover-page share count stored for FY2024, and no weighted-average "
        "diluted shares for FY2024 to stand in")


def test_the_diluted_shares_stand_in_for_an_old_count():
    latest = multiples(*statements([*book(), diluted()]), CLOSES, OLD)[0]
    assert latest.market_cap.value == pytest.approx(13.0 * 98)
    assert "98 weighted-average diluted shares for Q4 FY2024, a stand-in: the newest cover-page " \
           "share count stored is from 2011-04-29, too old" in latest.market_cap.note


def test_a_recent_count_comes_before_the_diluted_shares():
    """200 days before the close still counts; 201 doesn't, and the stand-in takes over."""
    q, y = statements([*book(), diluted()])                 # the close is of 2025-03-14
    assert multiples(q, y, CLOSES, cover(("2024-08-26", 101)))[0].market_cap.value == 13.0 * 101
    assert multiples(q, y, CLOSES, cover(("2024-08-25", 101)))[0].market_cap.value == 13.0 * 98


def test_a_stand_in_from_old_filings_isnt_used_either():
    """Stored filings nobody has refreshed: the count and the quarter are both old."""
    late = pd.Series([14.0], index=pd.to_datetime(["2025-07-21"]))    # 202 days after Q4
    note = multiples(*statements([*book(), diluted()]), late, OLD)[0].market_cap.note
    assert note.endswith("and the weighted-average diluted shares that could stand in are for "
                         "Q4 FY2024, which ended 2024-12-31")
    on_time = pd.Series([14.0], index=pd.to_datetime(["2025-07-18"]))             # 199 days
    assert multiples(*statements([*book(), diluted()]), on_time, OLD)[0].market_cap.value == \
        pytest.approx(14.0 * 98)


def test_a_20_fs_shares_arent_priced():
    """An ADR can hold several ordinary shares, which a 20-F counts on its cover and
    in its diluted shares alike."""
    foreign = [replace(f, form="20-F") for f in cover(("2024-12-31", 400), ("2025-01-27", 400))]
    columns = multiples(*statements([*book(), diluted()]), CLOSES, foreign)
    assert [c.market_cap.value for c in columns] == [None] * 3
    assert "20-F counts ordinary shares" in columns[0].market_cap.note
    assert "20-F counts ordinary shares" in columns[1].market_cap.note
    yearly_only = [*book(), diluted(start="2024-01-01", form="20-F")]
    assert "20-F counts ordinary shares" in \
        multiples(*statements(yearly_only), CLOSES, [])[1].market_cap.note


def test_two_filings_with_a_count_for_one_date_take_the_later_filed():
    """AAPL's facts have such pairs, and sorting them stopped the page (D208)."""
    first, *rest = cover(("2025-01-27", 100), ("2025-04-20", 101))
    amended = replace(first, value=102.0, form="10-K/A", filed="2025-03-30")
    twice = replace(rest[0], value=103.0, filed="2025-05-30", accession="later")
    latest, fy2024, _ = multiples(*statements(), CLOSES, [amended, first, twice, *rest])
    assert latest.market_cap.value == 13.0 * 103 and fy2024.market_cap.value == 12.0 * 102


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
