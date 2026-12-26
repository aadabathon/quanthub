"""The names Ctrl+K searches (Godel's SECF, D176): the joining, the kinds,
the order, and the service that reads them from the store.

Every list here is made up, and nothing touches the network.
"""

import json
import random
import time
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from quant_hub.data.filings import CompanyProfile
from quant_hub.data.market_summary import DayRow, TickerInfo, dollar_volume
from quant_hub.data.names import (
    BARS,
    COMPANY,
    FILER,
    FUND,
    FUND_CLASS,
    SENIOR,
    NameIndex,
    Series,
    build,
    sec_spelling,
    words,
)
from quant_hub.data.ranges import DateRange
from quant_hub.data.series import FetchedSeries, SeriesMeta
from quant_hub.data.types import PriceBasis
from quant_hub.providers.sec_edgar import SecError
from quant_hub.services.external_data import ExternalDataService
from quant_hub.services.fund_holdings import FundHoldingsService
from quant_hub.services.fundamentals import FundamentalsService
from quant_hub.services.names import NameService
from quant_hub.services.workstation import WorkstationService
from quant_hub.storage.bar_store import BarStore, InstrumentKey
from quant_hub.storage.fundamentals_store import FundamentalsStore
from quant_hub.storage.holdings_store import HoldingsStore
from quant_hub.storage.market_store import CusipTicker, MarketStore
from quant_hub.storage.schema import prepare_store
from quant_hub.storage.series_store import SeriesStore

TODAY = date.today()


def info(ticker, name, kind="CS", cik=None):
    return TickerInfo(ticker, name, kind, "XNYS", cik)


MASSIVE = [
    info("MSFT", "Microsoft Corp", cik=1),
    info("AAPL", "Apple Inc.", cik=2),
    info("BRK.B", "Berkshire Hathaway Inc. Class B", cik=3),
    info("BAC", "Bank of America Corporation", cik=4),
    info("BACpK", "Bank of America Corporation Depositary Shares", "PFD", 4),
    info("BACX", "Bank of America Corp Certificates", "SP", 4),
    info("BKX", "Community Bank of America Ltd", cik=5),
    info("SPY", "State Street SPDR S&P 500 ETF Trust", "ETF", 6),
    info("SPYM", "State Street SPDR Portfolio S&P 500 ETF", "ETF"),
    info("JPM", "JPMorgan Chase & Co.", cik=7),
    info("HOLD", "Holding Pattern Active ETF", "ETF"),
    info("NVO", "Novo-Nordisk A/S", "ADRC", 8),
]
COMPANIES = {
    "MSFT": (1, "MICROSOFT CORP"), "AAPL": (2, "Apple Inc."),
    "BRK-B": (3, "BERKSHIRE HATHAWAY INC"), "BRK-A": (3, "BERKSHIRE HATHAWAY INC"),
    "BAC": (4, "BANK OF AMERICA CORP /DE/"), "BAC-PK": (4, "BANK OF AMERICA CORP /DE/"),
    "BAC-PL": (4, "BANK OF AMERICA CORP /DE/"), "SPY": (6, "SPDR S&P 500 ETF TRUST"),
    "OTCX": (9, "Over The Counter Example Corp"), "TWO": (10, "Two Maps Corp"),
}
FUNDS = {"SPYM": 20, "VFXXX": 21, "TWO": 22, "N/A": 23, "(NWAGX)": 24, "VFXXY": 21}
DOLLARS = {"MSFT": 9e9, "AAPL": 8e9, "SPY": 3e10, "SPYM": 1e8, "BAC": 2e9, "BKX": 5e6,
           "BACpK": 4e9, "JPM": 3e9, "HOLD": 1e5, "BRK.B": 2e9}


def index(**changes) -> NameIndex:
    parts = dict(massive=MASSIVE, companies=COMPANIES, funds=FUNDS, dollars=DOLLARS)
    return build(**{**parts, **changes})


def tickers(names):
    return [n.ticker for n in names]


def only(idx, text):
    (found,) = idx.exact(text)
    return found


# -- 1. spelling -----------------------------------------------------------
@pytest.mark.parametrize("massive, sec", [
    ("ACHR.WS", "ACHR-WT"), ("ABC.WS.A", "ABC-WTA"), ("ABC.U", "ABC-UN"), ("ABCr", "ABC-RI"),
    ("ABRpD", "ABR-PD"), ("ABRp", "ABR-P"), ("BRK.B", "BRK-B")])
def test_each_spelling_rule_and_the_secs_own_left_alone(massive, sec):
    assert sec_spelling(massive) == sec
    assert sec_spelling(sec) == sec
    # Listed by either source, either spelling finds the one row.
    for lists in ({"massive": [info(massive, "Example", "PFD")], "companies": {}, "funds": {}},
                  {"massive": [], "companies": {sec: (1, "Example")}, "funds": {}}):
        idx = index(**lists)
        assert len(idx) == 1
        assert only(idx, sec).name == "Example" and only(idx, sec.lower()).name == "Example"


def test_ordinary_tickers_keep_their_spelling():
    for ticker in ("MSFT", "SPY", "PR", "R", "UP", "WS", "U"):
        assert sec_spelling(ticker) == ticker


def test_a_share_class_is_one_row_however_its_typed():
    idx = index()
    for typed in ("BRK.B", "BRK-B", "BRK/B", "brkb", " brk.b "):
        assert only(idx, typed).ticker == "BRK.B", typed
    # The SEC's own row for the other class stays: Massive's list lacks it here.
    assert only(idx, "BRK.A").ticker == "BRK-A"


def test_two_tickers_squashed_to_one_text_both_show_the_one_typed_first():
    idx = build(companies={"BC-PC": (1, "Brunswick Notes"), "BCPC": (2, "Balchem Corp")})
    assert tickers(idx.exact("bcpc")) == ["BCPC", "BC-PC"]
    assert tickers(idx.exact("bc-pc")) == ["BC-PC", "BCPC"]


# -- 2. the order ----------------------------------------------------------
def test_names_go_by_kind_then_beginning_then_dollars_traded():
    found = index().search("bank of america")
    assert not found.exact and not found.starting       # a space: not a ticker
    # The preferred trades more than the common here, and still comes after
    # it; so does the name that has the words later.
    assert tickers(found.named) == ["BAC", "BKX", "BAC-PK", "BACX", "BAC-PL"]
    assert tickers(index().search("s&p 500").named) == ["SPY", "SPYM"]


def test_without_a_session_the_shorter_ticker_then_the_alphabet():
    names = [info("ZZB", "Quartz Two"), info("AAAA", "Quartz One"), info("ZZA", "Quartz Three")]
    assert tickers(build(names).search("quartz").named) == ["ZZA", "ZZB", "AAAA"]


def test_tickers_starting_with_the_text_are_six_at_most_when_names_match_too():
    many = [info(f"QUA{c}", f"Company {c}") for c in "ABCDEFGHI"]
    assert len(build(many).search("qua").starting) == 9
    found = build([*many, info("ZZZ", "Quartz Corp")]).search("qua")
    assert tickers(found.starting) == [f"QUA{c}" for c in "ABCDEF"]
    assert tickers(found.named) == ["ZZZ"]


def test_a_row_appears_in_one_group():
    found = index().search("hold")
    assert tickers(found.exact) == ["HOLD"] and not found.named and not found.starting
    found = index().search("spy")
    assert tickers(found.exact) == ["SPY"] and tickers(found.starting) == ["SPYM"]


def test_no_group_is_longer_than_asked():
    many = [info(f"T{i:03}", f"Example Trust {i}") for i in range(200)]
    found = build(many).search("trust", rows=14)
    assert len(found.named) == 14
    assert len(build(many).search("t", rows=14).starting) == 14


# -- 3. the text -----------------------------------------------------------
@pytest.mark.parametrize("text, first", [
    ("s&p 500", "SPY"), ("sp 500", "SPY"), ("jp morgan", "JPM"), ("j.p. morgan", "JPM"),
    ("JPMORGAN", "JPM"), ("bank of am", "BAC"), ("of america bank", "BAC"),
    ("novo nordisk", "NVO"), ("  microsoft  ", "MSFT")])
def test_the_ways_a_name_is_typed(text, first):
    assert index().search(text).named[0].ticker == first


def test_text_that_finds_nothing_finds_nothing():
    for text in ("", " ", "&", "'.", "...", "microsft", "icrosoft"):
        found = index().search(text)
        assert not (found.exact or found.starting or found.named or found.series), repr(text)


def test_one_letter_searches_tickers_only():
    found = index().search("s")
    assert tickers(found.starting) == ["SPY", "SPYM"] and not found.named


def test_an_ampersand_or_a_space_isnt_tried_as_a_ticker():
    idx = build([info("SP", "Example Corp"), info("SPX", "Other Corp")])
    assert not idx.search("s&p").exact and not idx.search("s p").exact
    assert tickers(idx.search("sp ").exact) == ["SP"]         # a trailing space is no word


def test_accents_dont_count():
    assert words("Nestl\u00e9 S.A.") == ["nestle", "sa"]
    assert words("Macy\u2019s") == words("Macy's") == ["macys"]


# -- 4. joining ------------------------------------------------------------
def test_one_row_a_ticker_and_massives_name_wins():
    idx = index()
    assert only(idx, "MSFT").name == "Microsoft Corp"
    assert len({n.ticker for n in idx.names}) == len(idx.names)
    assert only(idx, "BAC-PK").ticker == "BAC-PK"             # sent to pages as the SEC spells it
    assert only(idx, "BACpK").dollars == DOLLARS["BACpK"]


def test_rubbish_rows_are_skipped():
    names = tickers(index().names)
    assert "N/A" not in names and "(NWAGX)" not in names and "VFXXX" in names


def test_a_ticker_in_both_sec_maps_is_the_company_unless_massive_says_a_fund():
    assert only(index(), "TWO").kind == FILER
    assert only(index(massive=[]), "TWO").kind == COMPANY
    assert only(index(massive=[*MASSIVE, info("TWO", "Two Fund", "ETF")]), "TWO").kind == FUND


# -- 5. the kinds ----------------------------------------------------------
def test_the_kinds_with_massives_list():
    idx = index(bars={"MSFT": TODAY, "ZZTOP": TODAY}, mapped=["SPY"])
    kinds = {t: only(idx, t).kind for t in
             ("MSFT", "NVO", "OTCX", "BAC-PK", "BAC-PL", "BACX", "SPY", "SPYM", "VFXXX",
              "ZZTOP")}
    assert kinds == {"MSFT": COMPANY, "NVO": COMPANY, "OTCX": FILER, "BAC-PK": SENIOR,
                     "BAC-PL": SENIOR, "BACX": SENIOR, "SPY": FUND, "SPYM": FUND,
                     "VFXXX": FUND_CLASS, "ZZTOP": BARS}
    assert only(idx, "MSFT").bars == "MSFT" and not only(idx, "AAPL").bars
    assert only(idx, "SPY").filer and not only(idx, "SPYM").filer      # Filings, or not
    assert only(idx, "SPY").mapped and not only(idx, "SPYM").mapped    # Holders, or not


def test_the_kinds_without_massives_list():
    idx = index(massive=[])
    assert {t: only(idx, t).kind for t in ("MSFT", "SPY", "OTCX", "BAC-PK", "VFXXX")} == {
        "MSFT": COMPANY, "SPY": COMPANY, "OTCX": COMPANY, "BAC-PK": SENIOR, "VFXXX": FUND_CLASS}


def test_ibkrs_spelling_of_a_class_joins_its_row():
    idx = index(bars={"BRK B": TODAY})
    assert only(idx, "BRK.B").bars == "BRK B" and only(idx, "BRK.B").kind == COMPANY
    assert idx.has_bars("brk-b") and not idx.has_bars("MSFT")


def test_outside_series_are_found_by_id_or_title():
    cape = Series("cape", "Cyclically adjusted price-earnings ratio", "Shiller \u00b7 cape")
    hml = Series("ff3.hml", "High minus low, value", "French \u00b7 ff3.hml")
    idx = build(series=[cape, hml])
    assert idx.search("cape").series == (cape,)
    assert idx.search("price earn").series == (cape,)
    assert idx.search("hml").series == (hml,) and idx.search("french").series == (hml,)
    assert idx.search("c").series == () and idx.exact_series("FF3.HML") == (hml,)


# -- 6. dead tickers -------------------------------------------------------
def test_a_symbol_with_only_bars_stays_findable_and_says_so():
    idx = index(bars={"GONE": TODAY, "MSFT": TODAY})
    gone = only(idx, "gone")
    assert (gone.kind, gone.listed, gone.bars, gone.bars_end) == (BARS, False, "GONE", None)
    assert only(idx, "MSFT").listed


def test_a_company_with_only_stored_filings_is_found_by_its_name():
    filers = {99: ("Departed Holdings Inc", ()), 1: ("MICROSOFT CORP", ("MSFT",)),
              98: ("Renamed Corp", ("GONE",)), 97: ("Reused Ticker Corp", ("AAPL",))}
    idx = index(filers=filers, bars={"GONE": TODAY})
    (departed,) = idx.search("departed").named
    assert (departed.ticker, departed.label, departed.cik) == ("", "CIK99", 99)
    assert departed.kind == FILER and not departed.listed and only(idx, "cik99") is departed
    # Its profile's ticker joins its bars; one another company has now doesn't.
    renamed = only(idx, "GONE")
    assert (renamed.name, renamed.cik, renamed.bars) == ("Renamed Corp", 98, "GONE")
    assert idx.search("reused").named[0].ticker == "" and only(idx, "AAPL").cik == 2
    assert len(idx.search("microsoft").named) == 1


def test_bars_ten_days_older_than_the_newest_carry_their_end():
    old = TODAY - timedelta(days=11)
    idx = index(bars={"MSFT": TODAY, "AAPL": old, "SPY": TODAY - timedelta(days=10)})
    assert only(idx, "AAPL").bars_end == old
    assert only(idx, "MSFT").bars_end is None and only(idx, "SPY").bars_end is None


def test_with_no_list_stored_nothing_is_missing_from_the_lists():
    idx = build(bars={"MSFT": TODAY}, filers={2: ("Apple Inc.", ())})
    assert not idx.any_list and all(n.listed for n in idx.names) and len(idx) == 2
    assert index().any_list and not build().any_list and len(build()) == 0


# -- 7. the speed ----------------------------------------------------------
def test_forty_thousand_names_answer_every_keystroke_at_once():
    # Measured at 2 to 3 ms on the real lists. 50 ms doesn't fail a busy
    # machine, and is still under what a person notices.
    rng = random.Random(4)
    parts = ["Global", "First", "Trust", "Capital", "Energy", "Bank", "of", "America", "Income",
             "Growth", "Microsoft", "Holdings", "Vanguard", "500", "Index", "Fund", "Corp", "Inc"]
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    names = {"".join(rng.choices(letters, k=rng.randint(3, 5))): " ".join(rng.choices(parts, k=5))
             for _ in range(60_000)}
    idx = build([info(t, n) for t, n in names.items()],
                dollars={t: rng.random() for t in names})
    assert len(idx) > 40_000
    slowest = {}
    for text in ("microsoft corp", "bank of america", "trust", "msft", "s&p 500 index"):
        for end in range(1, len(text) + 1):
            took = []
            for _ in range(3):
                start = time.perf_counter()
                idx.search(text[:end])
                took.append(time.perf_counter() - start)
            slowest[text[:end]] = min(took)
    worst = max(slowest, key=slowest.get)
    assert slowest[worst] < 0.050, f"{worst!r}: {slowest[worst] * 1000:.0f} ms"


# -- 8. the service --------------------------------------------------------
class FakeSec:
    """The SEC's two maps, and a count of what was asked."""

    def __init__(self):
        self.calls = []

    def tickers(self):
        self.calls.append("companies")
        return {"MSFT": (1, "MICROSOFT CORP"), "BRK-B": (3, "BERKSHIRE HATHAWAY INC")}

    def get(self, url):
        self.calls.append("funds")
        return json.dumps({"fields": ["cik", "seriesId", "classId", "symbol"],
                           "data": [[21, "S1", "C1", "VFXXX"]]}).encode()


@pytest.fixture
def stored(tmp_path):
    """The stores on one file, the service over them, and the fake SEC."""
    path = tmp_path / "market_data.db"
    prepare_store(path)
    stores = SimpleNamespace(
        bars=BarStore(path), companies=FundamentalsStore(path), funds=HoldingsStore(path),
        market=MarketStore(path), series=SeriesStore(path))
    sec = FakeSec()

    def service(identity="Test Person test@example.com"):
        make = {"client_factory": lambda _identity: sec}
        return NameService(FundamentalsService(stores.companies, identity, **make),
                           FundHoldingsService(stores.funds, identity, **make),
                           stores.companies, stores.funds, stores.market,
                           WorkstationService(stores.bars), ExternalDataService(stores.series))
    yield stores, service, sec
    for store in vars(stores).values():
        store.close()


def frame(end, days=5):
    dates = pd.bdate_range(end=end, periods=days)
    close = np.full(len(dates), 10.0)
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close,
                         "volume": close}, index=dates)


def test_an_empty_store_gives_an_empty_list_and_one_answer(stored):
    _stores, service, sec = stored
    names = service()
    first = names.refresh()
    assert len(first.index) == 0 and first.lists == "" and first.can_fetch
    assert names.refresh() is None and not sec.calls
    assert not service(identity="").refresh().can_fetch


def test_each_changed_stamp_builds_a_new_list_and_an_unchanged_one_doesnt(stored):
    stores, service, _sec = stored
    names = service()
    names.refresh()
    noon = datetime.combine(TODAY, datetime.min.time()) + timedelta(hours=12)
    day = TODAY - timedelta(days=1)

    def changed(change):
        assert names.refresh() is None
        change()
        found = names.refresh()
        assert found is not None and names.refresh() is None
        return found

    changed(lambda: stores.companies.save_tickers({"MSFT": (1, "MICROSOFT CORP")}, noon))
    changed(lambda: stores.funds.save_fund_tickers({"VFXXX": (21, "S1", "C1")}, noon))
    # Massive's list counts once its fetch has finished.
    stores.market.save_tickers("massive", [info("MSFT", "Microsoft Corp", cik=1),
                                           info("SPY", "Example 500 Trust", "ETF")], noon)
    assert names.refresh() is None
    found = changed(lambda: stores.market.finish_tickers("massive", noon, noon))
    assert found.lists == f"SEC {TODAY:%Y-%m-%d}"
    assert only(found.index, "MSFT").name == "Microsoft Corp"
    row = DayRow("MSFT", 10, 11, 9, 10, 100.0, 10.5, 7)
    found = changed(lambda: stores.market.save_session(
        "massive", day, [row, DayRow("SPY", 5, 5, 5, 5, 10.0)], noon))
    assert only(found.index, "MSFT").dollars == dollar_volume(row) == 1050.0
    assert only(found.index, "SPY").dollars == 50.0              # no VWAP: the close
    changed(lambda: stores.market.save_session("massive", day, [row],
                                               noon + timedelta(hours=1)))     # settled later
    found = changed(lambda: stores.bars.insert_bars(InstrumentKey("MSFT"), "ibkr", "1 day",
                                                    frame(day)))
    assert only(found.index, "MSFT").bars == "MSFT"
    changed(lambda: stores.bars.insert_bars(InstrumentKey("MSFT"), "ibkr", "1 day",
                                            frame(day + timedelta(days=7))))
    found = changed(lambda: stores.market.save_cusips(
        [CusipTicker("78462F103", "SPY", "Example 500 Trust", "", noon)]))
    assert only(found.index, "SPY").mapped
    found = changed(lambda: stores.companies.save_facts(99, "Departed Holdings Inc", [], noon))
    assert found.index.search("departed").named[0].cik == 99
    found = changed(lambda: stores.companies.save_submissions(
        CompanyProfile(98, "Renamed Corp", tickers=("GONE",)), [], noon))
    assert only(found.index, "GONE").name == "Renamed Corp"
    found = changed(lambda: stores.series.save([
        FetchedSeries(SeriesMeta("shiller", "cape", "Example ratio", "ratio", "monthly", "Shiller"),
                      ("2026-01-31",), (30.0,)),
        FetchedSeries(SeriesMeta("fred", "gdp", "Example output", "index", "quarterly", "FRED"),
                      ("2026-01-31",), (30.0,))], noon, "hash"))
    (cape,), (gdp,) = found.index.exact_series("cape"), found.index.exact_series("gdp")
    assert (cape.key, cape.regular) == ("Shiller \u00b7 cape", True)
    assert (gdp.key, gdp.regular, gdp.price) == ("FRED \u00b7 gdp", False, True)


def test_the_closes_come_with_the_names_the_newest_as_traded(stored, monkeypatch):
    """CALC's closes (D193): from the sessions or the daily bars, whichever
    is later, and never from a bar synced during its own session."""
    # The service's today is this file's, though a run can cross midnight.
    monkeypatch.setattr("quant_hub.services.names.date", SimpleNamespace(today=lambda: TODAY))
    stores, service, _sec = stored
    names = service()
    noon = datetime.combine(TODAY, datetime.min.time()) + timedelta(hours=12)
    first, before, last = (
        d.date() for d in pd.bdate_range(end=TODAY - timedelta(days=1), periods=3))

    def session(day, **closes):
        stores.market.save_session("massive", day, [
            DayRow(ticker, close, close, close, close, 100.0)
            for ticker, close in closes.items()], noon)

    def bars(symbol, close, source="ibkr", basis=PriceBasis.TRADED, end=last):
        data = frame(end)
        data[["open", "high", "low", "close"]] = close
        stores.bars.insert_bars(InstrumentKey(symbol), source, "1 day", data, basis)

    def covered(symbol, until):
        start, end = pd.Timestamp(first) - timedelta(days=9), pd.Timestamp(until)
        stores.bars.add_coverage(InstrumentKey(symbol), "ibkr", "1 day", DateRange(start, end))

    def newest(symbol):
        close = closes(symbol)
        return close.price, close.day

    session(first, MSFT=11.0, GONE=3.0)
    session(before, MSFT=12.0)
    bars("SPY", 700.0)
    covered("SPY", last)
    closes = names.refresh().closes
    assert newest("MSFT") == (12.0, before) and newest("SPY") == (700.0, last)
    assert newest("GONE") == (3.0, first)                  # it hasn't traded since
    assert names.refresh() is None

    bars("MSFT", 13.0)                                     # synced while the last day was open
    covered("MSFT", before)
    bars("MSFT", 99.0, basis=PriceBasis.ADJUSTED)
    closes = names.refresh().closes
    assert newest("MSFT") == (12.0, before)
    covered("MSFT", last)                                  # and again once it was over
    closes = names.refresh().closes
    assert newest("MSFT") == (13.0, last)

    # From two sources the one reaching latest, as Description reads them.
    bars("AAPL", 21.0, source="ibkr", end=before)
    bars("AAPL", 22.0, source="massive")
    closes = names.refresh().closes
    shown, _note = WorkstationService(stores.bars).quoted_closes("AAPL")
    assert newest("AAPL") == (22.0, last) == (shown.iloc[-1], shown.index[-1].date())

    bars("FILED", 8.0, source="file")                      # a file records no coverage
    bars("NOW", 9.0, source="file", end=TODAY)             # today's bar may be unfinished
    closes = names.refresh().closes
    assert newest("FILED") == (8.0, last) and closes("NOW").day < TODAY


def test_only_daily_bars_count(stored):
    stores, service, _sec = stored
    stores.bars.insert_bars(InstrumentKey("MSFT"), "ibkr", "5 mins", frame(TODAY))
    assert len(service().refresh().index) == 0


def test_fetching_the_lists_is_two_requests_and_needs_an_identity(stored):
    _stores, service, sec = stored
    names = service()
    names.refresh()
    assert names.fetch_lists() == ("the SEC's ticker lists: 2 company tickers and 1 fund "
                                   "tickers")
    assert sec.calls == ["companies", "funds"]
    found = names.refresh()
    assert only(found.index, "BRK.B").ticker == "BRK-B" and only(found.index, "vfxxx").cik == 21
    with pytest.raises(SecError, match=r"\[sec\] identity"):
        service(identity="").fetch_lists()
    assert sec.calls == ["companies", "funds"]


def test_a_warrant_is_found_as_movers_shows_it():
    """Both spellings find it: "AAC.WS" found nothing, "AAC-WT" did."""
    warrant = info("AAC.WS", "Example Warrants", "WARRANT")
    for lists in ({"massive": [warrant], "companies": {}}, {"massive": [],
                  "companies": {"AAC-WT": (1, "Example Warrants")}}):
        idx = build(**lists)
        for typed in ("AAC.WS", "aac.ws", "AAC-WT", "aacwt"):
            assert only(idx, typed).name == "Example Warrants", typed
    # a lower-case "r" at the end is a letter, not a right
    idx = build(massive=[info("CAR", "Avis"), info("CARI", "Cari")])
    assert tickers(idx.exact("car")) == ["CAR"]
