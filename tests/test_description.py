"""The description (DES, data/description.py and services/description.py):
the price summary, the public float, the payout ratio, short interest as a
share, the dividend dates, and the service's parts, each on its own."""
from dataclasses import replace
from datetime import date, datetime

import numpy as np
import pandas as pd
import pytest

from quant_hub.data.description import (
    dividend_dates,
    payout_ratio,
    price_summary,
    public_float,
    short_share,
)
from quant_hub.data.earnings_matrix import is_nm
from quant_hub.data.filings import filings_from_submissions, profile_from_submissions
from quant_hub.data.fundamentals import Fact
from quant_hub.data.return_distribution import Frequency
from quant_hub.data.short_interest import ShortInterest
from quant_hub.data.statements import Status, quarterly
from quant_hub.data.types import PriceBasis
from quant_hub.models.regression import blume
from quant_hub.providers.massive import MassiveError
from quant_hub.providers.sec_edgar import COVER_FLOAT, WANTED, facts_from_companyfacts
from quant_hub.services.corporate_actions import CorporateActionsService
from quant_hub.services.description import DescriptionService
from quant_hub.services.external_data import ExternalDataService
from quant_hub.services.fundamentals import FundamentalsService
from quant_hub.services.regression import (
    NO_SHIFTS,
    RegressionRequest,
    RegressionService,
    RegressorSpec,
)
from quant_hub.services.workstation import WorkstationService
from quant_hub.storage.bar_store import BarStore, InstrumentKey
from quant_hub.storage.corporate_store import CorporateStore
from quant_hub.storage.fundamentals_store import FundamentalsStore
from quant_hub.storage.series_store import SeriesStore
from test_corporate_actions import COVERS, dividend, history
from test_earnings_matrix import book, cover
from test_filings import RECENT, arrays, submissions

# The 10-K MSFT filed on 2026-07-29 (its accession and date as the SEC's
# EntityPublicFloat concept lists them); the document name follows MSFT's
# pattern, constructed for the test.
TEN_K = ("0001193125-26-323660", "10-K", "2026-07-29", "2026-06-30",
         "2026-07-29T20:30:00.000Z", "", "msft-20260630.htm", "10-K", 20000000, 1, 1)
# MSFT's public float on its FY2026 10-K, as the SEC lists it.
FLOAT = Fact("dei", "EntityPublicFloat", "USD", None, "2025-12-31", 3.6e12, 2026, "FY",
             "10-K", "2026-07-29", "0001193125-26-323660")
REPORT = ShortInterest(date(2026, 11, 14), 6e7, 2e7, 3.0)


def closes(start="2024-01-02", end="2026-11-27", last=400.0, seed=0, beta=1.2):
    """A stock's closes and SPY's, business days, the stock's ending at
    ``last``: its daily return is ``beta`` × SPY's plus noise."""
    days = pd.bdate_range(start, end)
    rng = np.random.default_rng(seed)
    market = rng.normal(0.0004, 0.01, len(days))
    stock = beta * market + rng.normal(0.0, 0.012, len(days))
    level = np.cumsum(stock)
    return (pd.Series(last * np.exp(level - level[-1]), index=days),
            pd.Series(500 * np.exp(np.cumsum(market)), index=days))


# ------------------------------------------------------------------- price
def test_the_price_summary_reads_the_last_year():
    stock, _spy = closes()
    s = price_summary(stock)
    year = stock[stock.index > pd.Timestamp("2025-11-27")]
    assert s.last == date(2026, 11, 27) and s.close == pytest.approx(400.0)
    assert (s.high, s.low) == (year.max(), year.min())
    base = stock[stock.index <= pd.Timestamp("2025-11-27")].iloc[-1]
    assert s.change.value == pytest.approx(400.0 / base - 1)
    assert s.change.note.endswith("on 2025-11-27")
    assert len(s.year) == len(year)


def test_a_short_history_has_no_one_year_change():
    stock, _spy = closes(start="2026-06-01")
    s = price_summary(stock)
    assert s.change.value is None
    assert s.change.note == "the stored closes start 2026-06-01, less than a year back"
    assert price_summary(None) is None and price_summary(pd.Series(dtype=float)) is None


# ------------------------------------------------------------ public float
def test_the_public_float_as_filed_and_the_shares_it_implies():
    stock, _spy = closes()
    older = Fact("dei", "EntityPublicFloat", "USD", None, "2024-12-31", 3.1e12, 2025, "FY",
                 "10-K", "2025-07-30", "x")
    found = public_float([older, FLOAT], stock)
    assert (found.value, found.as_of, found.filed) == (3.6e12, date(2025, 12, 31), "2026-07-29")
    close = stock[stock.index <= pd.Timestamp("2025-12-31")].iloc[-1]
    assert found.shares.value == pytest.approx(3.6e12 / close)
    assert found.shares.note.startswith("≈ the float over the close")


def test_a_float_without_a_close_or_without_the_fact():
    stock, _spy = closes(start="2026-06-01")
    assert public_float([FLOAT], stock).shares.value is None
    assert public_float([FLOAT], stock).shares.note == ("no stored close on or just before "
                                                        "2025-12-31")
    assert public_float([], stock) is None


def test_the_sec_facts_kept_include_the_public_float():
    assert COVER_FLOAT in WANTED
    doc = {"facts": {"dei": {"EntityPublicFloat": {"units": {"USD": [
        {"end": "2025-12-31", "val": 3.6e12, "accn": "a", "fy": 2026, "fp": "FY",
         "form": "10-K", "filed": "2026-07-29"}]}}}}}
    assert facts_from_companyfacts(doc)[0].value == 3.6e12


# ------------------------------------------------------------ payout ratio
def test_the_payout_ratio_over_the_trailing_twelve_months():
    ratio = payout_ratio(quarterly(book(), 8))
    assert ratio.status is Status.COMPUTED
    assert ratio.value == pytest.approx(16 / 60)                   # dividends 4, net 15 a quarter
    assert ratio.note == "computed: dividends paid ÷ net income, Q1 FY2024 to Q4 FY2024"


def test_the_payout_ratio_on_a_loss_with_none_paid_and_missing():
    assert is_nm(payout_ratio(quarterly(book(net_2024=-5), 8)))
    unpaid = [f if f.concept != "PaymentsOfDividends" else
              Fact(f.taxonomy, f.concept, f.unit, f.start, f.end, 0.0, None, None, f.form,
                   f.filed, f.accession) for f in book()]
    assert payout_ratio(quarterly(unpaid, 8)).value == 0.0
    assert payout_ratio(quarterly(unpaid, 8)).note.startswith("computed: no dividends paid")
    untagged = payout_ratio(quarterly([f for f in book()
                                       if f.concept != "PaymentsOfDividends"], 8))
    assert untagged.value is None and untagged.note.startswith("no dividends paid: ")


# --------------------------------------------------------- short interest
def test_short_interest_as_a_share_of_shares_outstanding():
    counts = cover(("2026-07-24", 1e9), ("2026-10-20", 1.2e9))
    share = short_share(REPORT, counts)
    assert share.value == pytest.approx(6e7 / 1.2e9)
    assert share.note == ("60,000,000 shares short (settled 2026-11-14) over 1,200,000,000 "
                          "outstanding (cover page, 2026-10-20)")
    assert short_share(None, counts).note == "no short-interest report stored"
    assert short_share(REPORT, ()).note == "no cover-page share count stored"
    assert short_share(ShortInterest(date(2026, 11, 14), None, None, None), counts).value is None


def test_short_interest_isnt_set_against_a_years_old_share_count():
    """BRK.B: its newest count in the SEC's facts is from 2011, one class only."""
    old = short_share(REPORT, cover(("2011-04-29", 941_481)))
    assert old.value is None and "from 2011-04-29, too old" in old.note
    assert short_share(REPORT, cover(("2026-04-28", 1e9))).value == pytest.approx(.06)   # 200 days
    assert short_share(REPORT, cover(("2026-04-27", 1e9))).value is None


def test_adrs_short_arent_set_against_ordinary_shares():
    """TSM: one ADR is five shares, so the share would read a fifth of itself."""
    count = replace(cover(("2026-10-20", 1e9))[0], form="20-F")
    share = short_share(REPORT, (count,))
    assert share.value is None and "ordinary shares" in share.note


# --------------------------------------------------------- dividend dates
def test_the_next_declared_dividend_else_the_latest():
    records = history()
    latest = dividend_dates(records, date(2026, 11, 27))
    assert not latest.upcoming and latest.record.ex_date == date(2026, 11, 19)
    declared = [*records, dividend("2027-02-17", 0.91)]
    upcoming = dividend_dates(declared, date(2026, 11, 27))
    assert upcoming.upcoming and upcoming.record.ex_date == date(2027, 2, 17)
    assert dividend_dates([], date(2026, 11, 27)) is None


# ----------------------------------------------------------------- service
class FakeMassive:
    def __init__(self, fail=False):
        self.fail, self.calls = fail, []

    def dividend_records(self, ticker):
        self.calls.append(f"dividends {ticker}")
        if self.fail:
            raise MassiveError("Massive returned HTTP 429: over the rate limit")
        return history()

    def short_interest(self, ticker):
        self.calls.append(f"short interest {ticker}")
        return [REPORT]


def store_company(db, ticker="DEMO", cik=1234, spy=True, start="2024-01-02"):
    """A company's facts (EM's small filer, a cover page and the float),
    its profile and filings with a 10-K, its dividends and short interest,
    and its closes beside SPY's."""
    facts = FundamentalsStore(db)
    facts.save_facts(cik, f"{ticker} Corp", [*book(), *cover(("2026-10-20", 1.2e9)), FLOAT],
                     datetime(2026, 11, 28, 9, 0))
    facts.save_tickers({ticker: (cik, f"{ticker} Corp")}, datetime(2026, 11, 28, 9, 0))
    doc = submissions()
    doc.update(cik=f"{cik:010d}", name=f"{ticker} Corp", tickers=[ticker])
    doc["filings"]["recent"] = arrays([*RECENT, TEN_K])
    facts.save_submissions(profile_from_submissions(doc), filings_from_submissions(doc),
                           datetime(2026, 11, 28, 9, 0))
    facts.close()
    corporate = CorporateStore(db)
    corporate.save_dividends("massive", ticker, history(), datetime(2026, 11, 28, 9, 0), COVERS)
    corporate.save_short_interest("massive", ticker, [REPORT], datetime(2026, 11, 28, 9, 0),
                                  COVERS)
    corporate.close()
    stock, market = closes(start=start)
    bars = BarStore(db)
    for symbol, series, basis in ((ticker, stock, PriceBasis.TRADED),
                                  ("SPY", market, PriceBasis.ADJUSTED)):
        if symbol == "SPY" and not spy:
            continue
        frame = pd.DataFrame({"open": series, "high": series, "low": series, "close": series,
                              "volume": 1e6}, index=series.index)
        bars.insert_bars(InstrumentKey(symbol), "massive", "1 day", frame, basis)
    bars.close()


def test_a_ticker_that_now_belongs_to_another_company_isnt_the_old_ones(tmp_path):
    """A delisted company opened by its CIK took its old ticker's new owner's
    closes, two companies in one ratio."""
    db = tmp_path / "market_data.db"
    store_company(db)
    facts = FundamentalsStore(db)
    svc = FundamentalsService(facts, "")
    assert svc.filings("CIK1234").ticker == "DEMO"
    facts.save_tickers({"DEMO": (99, "Another Corp")}, datetime(2026, 11, 28, 9, 0))
    assert svc.filings("CIK1234").ticker is None
    facts.close()


def service(db, massive=None, identity=""):
    workstation = WorkstationService(BarStore(db))
    regression = RegressionService(workstation, ExternalDataService(SeriesStore(db)), None)
    return DescriptionService(
        FundamentalsService(FundamentalsStore(db), identity),
        CorporateActionsService(CorporateStore(db), massive, workstation,
                                now=lambda: datetime(2026, 11, 28, 10, 0)),
        workstation, regression), regression


def test_every_part_from_the_store_with_no_network(tmp_path):
    db = tmp_path / "store.db"
    store_company(db)
    svc, _regression = service(db)
    d = svc.load("demo")
    assert (d.identifier, d.ticker, d.company) == ("DEMO", "DEMO", "DEMO Corp")
    assert d.statements.value.cover_float == (FLOAT,) and d.statements.note == ""
    assert d.filings.value.profile.exchanges == ("Nasdaq",)
    assert [f.filed for f in d.filings.value.filings if f.form == "10-K"] == ["2026-07-29"]
    assert len(d.dividends.value.dividends) == 9 and d.dividends.note == ""
    assert d.short_interest.value.short_interest == (REPORT,)
    assert d.closes.iloc[-1] == pytest.approx(400.0)
    assert d.closes_note == "DEMO closes from MASSIVE, traded, through 2026-11-27"
    assert d.beta.value is not None


def test_beta_is_the_regression_services_fit_at_two_years_weekly(tmp_path):
    db = tmp_path / "store.db"
    store_company(db)
    svc, regression = service(db)
    beta = svc.load("DEMO").beta.value
    result = regression.run(RegressionRequest("DEMO", (RegressorSpec("SPY"),), window="2Y",
                                              frequency=Frequency.WEEK, shift_mode=NO_SHIFTS))
    assert (beta.beta, beta.error) == result.fit.sum("SPY")
    assert (beta.adjusted, beta.adjusted_error) == blume(beta.beta, beta.error)
    assert beta.r2 == result.fit.fit.r2
    assert 100 <= beta.weeks <= 106 and beta.last == date(2026, 11, 27)
    assert beta.beta == pytest.approx(1.2, abs=0.25)                 # planted 1.2, weekly
    assert (beta.target, beta.benchmark) == ("DEMO", "SPY")


def test_beta_says_what_to_sync(tmp_path):
    db = tmp_path / "store.db"
    store_company(db, spy=False)
    svc, _regression = service(db)
    assert svc.load("DEMO").beta.note == "SPY isn't stored: sync it on the Regression page"
    short = tmp_path / "short.db"
    store_company(short, start="2026-01-02")
    svc, _regression = service(short)
    note = svc.load("DEMO").beta.note
    assert "a regression needs 60" in note
    assert note.endswith("β needs two years of weekly returns (sync more history on the "
                         "Regression page)")


def test_each_part_fails_on_its_own(tmp_path):
    db = tmp_path / "store.db"
    store_company(db)
    svc, _regression = service(db)                       # no SEC identity, no Massive key
    d = svc.load("DEMO", refresh=True)
    assert d.statements.value is not None
    assert d.statements.note.startswith("refresh failed (set [sec] identity")
    assert d.filings.note.startswith("refresh failed (set [sec] identity")
    assert d.dividends.value is not None
    assert d.dividends.note.startswith("not fetched: set [massive] key")
    nothing = svc.load("AAPL")
    assert nothing.statements.value is None and nothing.filings.value is None
    # G5b: the service's fix gives way to this page's own button.
    assert nothing.statements.note == ("AAPL isn't in the stored SEC ticker map: press Fetch "
                                       "all, or use the CIK")
    assert nothing.dividends.note == "no dividends stored for AAPL: press Fetch all"
    assert nothing.beta.note == "no stored daily bars for AAPL: sync them on the Regression page"
    assert nothing.closes is None and nothing.company == "AAPL"


def test_a_failed_massive_fetch_serves_the_stored_copy(tmp_path):
    db = tmp_path / "store.db"
    store_company(db)
    massive = FakeMassive(fail=True)
    svc, _regression = service(db, massive)
    d = svc.load("DEMO", refresh=True)
    assert massive.calls == ["dividends DEMO", "short interest DEMO"]
    assert d.dividends.note.startswith("the fetch failed (Massive returned HTTP 429")
    assert len(d.dividends.value.dividends) == 9
    assert d.short_interest.note == ""


def test_a_cik_finds_the_ticker_the_sec_gives_it(tmp_path):
    db = tmp_path / "store.db"
    store_company(db)
    svc, _regression = service(db)
    d = svc.load("1234")
    assert d.ticker == "DEMO" and d.dividends.value is not None and d.beta.value is not None
    with pytest.raises(ValueError, match="enter a ticker or CIK"):
        svc.load("  ")
