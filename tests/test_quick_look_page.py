"""The quick look end to end (D207): what's on file, the closes it reads, each
missing fact's reason, the fetch, and the page an agent and a reader get. Real
stores and services; the SEC, Massive and the closes are made up."""

import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from earnings_fixtures import world_chain
from quant_hub import look as cli
from quant_hub.config import AppConfig
from quant_hub.core import build_core
from quant_hub.data import quick_look as facts
from quant_hub.data.desk import resolves_on
from quant_hub.data.filings import CompanyProfile, Filing
from quant_hub.data.fundamentals import Fact
from quant_hub.data.ideas import HORIZON, NEW_YORK, Idea, Yardstick
from quant_hub.data.quick_look import Missing, dilution, next_meeting, on_file, runway
from quant_hub.data.short_interest import ShortInterest
from quant_hub.data.sources import SourceOfflineError
from quant_hub.data.statements import quarterly, yearly
from quant_hub.data.trading_calendar import trading_days
from quant_hub.data.types import PriceBasis
from quant_hub.models.ideas import yardstick
from quant_hub.providers.sec_edgar import SecError
from quant_hub.services.cached_source import CachedSource
from quant_hub.services.corporate_actions import SOURCE, CorporateActionsService
from quant_hub.services.earnings import EarningsService
from quant_hub.services.fundamentals import FundamentalsService
from quant_hub.services.ideas import IdeaService
from quant_hub.services.market_service import MarketService
from quant_hub.services.option_chains import ChainService
from quant_hub.services.quick_look import QuickLookService
from quant_hub.services.workstation import WorkstationService
from quant_hub.storage.bar_store import BarStore
from quant_hub.storage.chain_store import ChainStore
from quant_hub.storage.corporate_store import CorporateStore
from quant_hub.storage.fundamentals_store import FundamentalsStore
from quant_hub.storage.idea_store import IdeaStore

NOW = datetime(2026, 12, 30, 10, 0, tzinfo=NEW_YORK)        # a Wednesday, the session on
TODAY, LAST = date(2026, 12, 30), date(2026, 12, 29)
CIK = 320193
SESSIONS = trading_days(date(2025, 1, 2), date(2027, 12, 31))


# ------------------------------------------------------------- made-up data
def filing(form, filed, items="", report_date="", n=0) -> Filing:
    return Filing(f"0000320193-{filed[2:4]}-{filed[5:7]}{filed[8:]}{n:02d}", form, filed,
                  report_date, f"{filed}T21:30:00.000Z", items)


FILINGS = [filing("8-K", "2026-10-29", "2.02,9.01"), filing("8-K", "2026-07-30", "2.02,9.01"),
           filing("8-K", "2026-04-30", "2.02,9.01"), filing("8-K", "2026-01-29", "2.02,9.01"),
           filing("8-K", "2026-05-04", "1.01"), filing("10-Q", "2026-10-30"),
           filing("DEF 14A", "2026-12-28", report_date="2027-02-23")]


def _fact(concept, start, end, value, form, filed, unit="USD") -> Fact:
    return Fact("us-gaap", concept, unit, start, end, float(value), None, None, form, filed,
                f"{form}-{filed}")


def statement_facts(flow=100.0, cash=500.0, securities=None, shares=98.0, before=100.0,
                    split_since=True) -> list[Fact]:
    """2025's three 10-Qs and 10-K, 2026's three 10-Qs, year to date. Each
    report carries its own year-before share column. With ``split_since``,
    the 2025 report counted half as many shares, as if a 2-for-1 split came
    after it."""
    out = []
    for year in (2025, 2026):
        ends = [f"{year}-03-31", f"{year}-06-30", f"{year}-09-30", f"{year}-12-31"]
        starts = [f"{year}-01-01", f"{year}-04-01", f"{year}-07-01"]
        filed = [f"{year}-04-30", f"{year}-07-31", f"{year}-10-30", f"{year + 1}-02-10"]
        for n in range(4 if year == 2025 else 3):
            form = "10-K" if n == 3 else "10-Q"
            out.append(_fact("NetCashProvidedByUsedInOperatingActivities", starts[0], ends[n],
                             flow / 4 * (n + 1), form, filed[n]))
            out.append(_fact("CashAndCashEquivalentsAtCarryingValue", None, ends[n], cash, form,
                             filed[n]))
            if securities is not None:
                out.append(_fact("MarketableSecuritiesCurrent", None, ends[n], securities, form,
                                 filed[n]))
            if n < 3:
                count = shares if year == 2026 else before / (2 if split_since else 1)
                out.append(_fact("WeightedAverageNumberOfDilutedSharesOutstanding", starts[n],
                                 ends[n], count, form, filed[n], "shares"))
                if year == 2026:
                    out.append(_fact("WeightedAverageNumberOfDilutedSharesOutstanding",
                                     f"2025{starts[n][4:]}", f"2025{ends[n][4:]}", before, form,
                                     filed[n], "shares"))
    return out


COVER = Fact("dei", "EntityCommonStockSharesOutstanding", "shares", None, "2026-10-16",
             1000.0, 2026, "Q3", "10-Q", "2026-10-30", "10-Q-2026-10-30")


def path(returns, last=None, first=None) -> pd.DataFrame:
    s = pd.Series(100 * np.cumprod(1 + returns), index=pd.DatetimeIndex(SESSIONS))
    s = s[(s.index >= pd.Timestamp(first or SESSIONS[0]))
          & (s.index <= pd.Timestamp(last or SESSIONS[-1]))]
    return pd.DataFrame({c: s for c in ("open", "high", "low", "close")} | {"volume": 1e6})


class Bars:
    """A price source over the network, and what it was asked for."""

    name = "massive"

    def __init__(self) -> None:
        m = np.random.default_rng(0).normal(.0004, .01, len(SESSIONS))
        self.market = m
        own = np.random.default_rng(1).normal(0, .015, len(SESSIONS))
        self.frames = {"SPY": path(m), "AAPL": path(1.2 * m + own)}
        self.asked: list[str] = []
        self.error: Exception | None = None

    def serves_from(self):
        return None

    def fetch_bars(self, symbol, start, end, bar_size, basis=PriceBasis.TRADED):
        self.asked.append(symbol)
        if self.error:
            raise self.error
        if symbol not in self.frames:
            raise ValueError(f"no such ticker as {symbol}")
        return self.frames[symbol].loc[start:min(end, datetime(2026, 12, 30))]


class Sec:
    def __init__(self) -> None:
        self.asked, self.error = [], None

    def _got(self, what):
        self.asked.append(what)
        if self.error:
            raise self.error

    def tickers(self):
        self._got("tickers")
        return {"AAPL": (CIK, "Apple Inc.")}

    def submissions(self, cik):
        self._got("index")
        keys = ("accessionNumber", "form", "filingDate", "reportDate", "acceptanceDateTime",
                "items", "primaryDocument", "primaryDocDescription", "size", "isXBRL",
                "isXBRLNumeric")
        rows = [(f.accession, f.form, f.filed, f.report_date, f.accepted, f.items, "a.htm", "",
                 1, 0, 0) for f in FILINGS]
        return {"cik": str(cik), "name": "Apple Inc.", "tickers": ["AAPL"], "sic": "3571",
                "filings": {"recent": dict(zip(keys, map(list, zip(*rows, strict=True)),
                                               strict=True)), "files": []}}, []

    def companyfacts(self, cik):
        self._got("facts")
        body: dict = {}
        for f in [*statement_facts(), COVER]:
            body.setdefault(f.taxonomy, {}).setdefault(f.concept, {"units": {}})["units"] \
                .setdefault(f.unit, []).append(
                    {"end": f.end, "val": f.value, "fy": 2026, "fp": "Q3", "form": f.form,
                     "filed": f.filed, "accn": f.accession}
                    | ({"start": f.start} if f.start else {}))
        return {"entityName": "Apple Inc.", "facts": body}


class Massive:
    def __init__(self) -> None:
        self.asked, self.error = [], None

    def short_interest(self, ticker):
        self.asked.append(ticker)
        if self.error:
            raise self.error
        return [ShortInterest(date(2026, 11, 30), 9.0, 4.0, 2.3),
                ShortInterest(date(2026, 12, 15), 8.0, 4.0, 2.1)]


class Desk:
    """The page on made-up stores, on a Wednesday morning."""

    def __init__(self, identity="Test test@example.com", key=True, typed=None) -> None:
        self.bars, self.sec, self.massive = Bars(), Sec(), Massive()
        self.bar_store = BarStore(":memory:")
        self.cached = CachedSource(self.bars, self.bar_store, now=lambda: self.at.replace(
            tzinfo=None))
        self.market = MarketService([self.cached])
        self.sec_store = FundamentalsStore(":memory:")
        self.fundamentals = FundamentalsService(self.sec_store, identity,
                                                client_factory=lambda _i: self.sec,
                                                now=lambda: datetime(2026, 12, 29, 9))
        self.corporate_store = CorporateStore(":memory:")
        workstation = WorkstationService(self.bar_store)
        self.corporate = CorporateActionsService(self.corporate_store,
                                                 self.massive if key else None, workstation)
        self.chain_store = ChainStore(":memory:")
        self.earnings = EarningsService(
            self.fundamentals, workstation, ChainService([], self.chain_store), self.corporate,
            announced=lambda: {"AAPL": typed} if typed else {}, today=lambda: TODAY,
            now=lambda: NOW)
        self.at = NOW
        self.look = QuickLookService(self.market, self.fundamentals, self.corporate,
                                     self.earnings, now=lambda: self.at)

    def store(self, closes=("AAPL", "SPY"), filings=FILINGS, statements=None, short=True,
              sic="3571") -> "Desk":
        """Everything stored, as earlier fetches would have left it."""
        self.at = NOW - timedelta(hours=1)
        for name in closes:
            self.cached.get_history(name, datetime(2025, 9, 1), datetime(2026, 12, 30),
                                    PriceBasis.ADJUSTED)
        self.at = NOW
        self.bars.asked.clear()
        self.sec_store.save_tickers({"AAPL": (CIK, "Apple Inc.")}, datetime(2026, 12, 29))
        if filings is not None:
            self.sec_store.save_submissions(
                CompanyProfile(CIK, "Apple Inc.", sic=sic, tickers=("AAPL",)), list(filings),
                datetime(2026, 12, 29))
        self.sec_store.save_facts(CIK, "Apple Inc.", [*(statements or statement_facts()), COVER],
                                  datetime(2026, 12, 29))
        if short:
            self.corporate_store.save_short_interest(
                SOURCE, "AAPL", Massive().short_interest("AAPL"), datetime(2026, 12, 28),
                date(2024, 1, 1))
        return self


@pytest.fixture
def desk():
    return Desk().store()


# ------------------------------------------------------------- what's on file
def words(hits):
    return [(h.kind.key, len(h.filings)) for h in hits]


def test_filings_are_sorted_by_item_and_form():
    got = on_file([
        filing("8-K", "2026-11-03", "3.01, 9.01"), filing("8-K/A", "2026-11-20", "3.01"),
        filing("8-K", "2026-03-01", "1.03,2.04"), filing("NT 10-Q", "2026-05-11"),
        filing("SC 14D9/A", "2026-06-01"), filing("8-K", "2026-06-02", "4.01,4.02"),
        filing("8-K", "2026-06-03", "5.02,1.01"), filing("DEFA14A", "2026-06-04"),
        filing("8-K", "2025-12-29", "1.03")], TODAY)            # a day over a year old
    assert words(got.stop) == [("bankruptcy", 1), ("withdrawn_statements", 1),
                               ("delisting_notice", 2), ("merger_papers", 1)]
    assert words(got.also) == [("late_report", 1), ("new_auditor", 1), ("debt_called_early", 1)]
    assert got.stop[2].filings[0].filed == "2026-11-20" and not got.unread     # newest first


def test_an_item_number_only_counts_on_an_8k():
    """An item inside another number, or on another form, isn't one."""
    got = on_file([filing("8-K", "2026-11-03", "13.01"), filing("6-K", "2026-11-03", "3.01")],
                  TODAY)
    assert got.stop == got.also == ()


def test_none_isnt_said_of_a_company_whose_filings_cant_tell():
    foreign = on_file([filing("6-K", "2026-11-03"), filing("20-F", "2026-04-01"),
                       filing("SC TO-T", "2026-09-09")], TODAY)
    assert "foreign company" in foreign.unread and words(foreign.stop) == [("merger_papers", 1)]
    assert "a fund, perhaps" in on_file([filing("N-CSR", "2026-08-01")], TODAY).unread
    assert on_file([filing("8-K", "2024-08-01", "3.01")], TODAY) == Missing(
        "nothing filed with the SEC in 12 months")


def test_every_kind_is_a_real_form_or_item():
    from quant_hub.data.filings import ITEMS_8K
    kinds = (*facts.STOP, *facts.ALSO)
    assert all(bool(k.items) != bool(k.forms) for k in kinds)
    assert {i for k in kinds for i in k.items} <= set(ITEMS_8K)
    assert len({k.key for k in kinds}) == len(kinds)


def test_the_next_meeting_is_a_proxys_within_four_months():
    assert next_meeting(FILINGS, TODAY)[0] == date(2027, 2, 23)
    assert next_meeting([filing("DEF 14A", "2026-12-28", report_date="2027-05-04")], TODAY) is None
    assert next_meeting([filing("DEF 14A", "2026-01-08", report_date="2026-02-24")], TODAY) is None


# ---------------------------------------------------- the statements' two facts
def both(**kw):
    found = statement_facts(**kw)
    return quarterly(found, 16), yearly(found, 11)


def test_the_share_change_is_within_one_report_so_a_split_cant_fake_it():
    got = dilution(*both())
    assert got.change == pytest.approx(-.02) and (got.now, got.before) == (98, 100)
    assert (got.form, got.filed, got.period.label) == ("10-Q", date(2026, 10, 30), "Q3 FY2026")
    assert dilution(*both(shares=150)).change == pytest.approx(.5)


def test_without_a_year_before_column_it_doesnt_reach_into_an_older_report():
    lone = [f for f in statement_facts() if not (f.unit == "shares" and f.start.startswith("2025")
                                                 and f.filed.startswith("2026"))]
    got = dilution(quarterly(lone, 16), yearly(lone, 11))
    assert "no year-before share count" in got.reason and "2026-10-30" in got.reason


def test_a_loss_maker_that_reports_only_basic_shares():
    basic = [Fact(**{**f.__dict__, "concept": "WeightedAverageNumberOfSharesOutstandingBasic"})
             if f.unit == "shares" else f for f in statement_facts(shares=130)]
    got = dilution(quarterly(basic, 16), yearly(basic, 11))
    assert got.change == pytest.approx(.3) and not got.diluted
    none = [f for f in statement_facts() if f.unit != "shares"]
    assert dilution(quarterly(none, 16), yearly(none, 11)) == Missing(
        "its newest report gives no share count")


def test_months_of_cash_by_hand():
    """120 a year out, 60 of cash and 30 of securities: nine months."""
    got = runway(*both(flow=-120, cash=60, securities=30), "2836")
    assert got.months == pytest.approx(9) and got.cash == 90 and got.investments
    assert (got.flow, got.span, got.through) == (pytest.approx(-120), "Q4 FY2025 to Q3 FY2026",
                                                 date(2026, 9, 30))
    alone = runway(*both(flow=-120, cash=60), "2836")
    assert alone.months == pytest.approx(6) and not alone.investments
    assert runway(*both(flow=120), "3571").months is None


def test_no_months_of_cash_for_a_bank_or_without_the_figures():
    for sic in ("6021", "6211", "6311"):
        assert "customers' money" in runway(*both(flow=-120), sic).reason
    assert runway(*both(flow=-120), "6798").months                  # a REIT isn't one
    no_cash = [f for f in statement_facts(flow=-120) if "CashAnd" not in f.concept]
    assert "no cash figure" in runway(quarterly(no_cash, 16), yearly(no_cash, 11), "").reason
    no_flow = [Fact(**{**f.__dict__, "concept": "Revenues"}) if "Operating" in f.concept else f
               for f in statement_facts()]
    assert "no year of operating cash flow" in runway(quarterly(no_flow, 16), yearly(no_flow, 11),
                                                      "").reason
    empty = quarterly([], 16), yearly([], 11)                       # TSM, whose figures are IFRS
    assert dilution(*empty) == runway(*empty, "") == Missing(facts.NO_REPORTS)


# --------------------------------------------------------------- the closes
def test_it_reads_the_store_and_asks_nobody(desk):
    view = desk.look.load(" aapl ")
    assert desk.bars.asked == desk.sec.asked == desk.massive.asked == []
    assert not [v for v in vars(view).values() if isinstance(v, Missing)] and not view.problems
    days = pd.DatetimeIndex(trading_days(date(2025, 1, 2), LAST)[-253:])
    want = yardstick(desk.bars.frames["AAPL"]["close"][days],
                     desk.bars.frames["SPY"]["close"][days], LAST)
    assert view.no_edge == want and view.own.through == view.close.day == LAST
    assert view.close.price == pytest.approx(desk.bars.frames["AAPL"]["close"][str(LAST)])


def test_an_idea_recorded_on_the_same_closes_gets_the_same_no_edge_range(desk):
    """The page's whole point: the range you see is the one you're scored from."""
    ideas = IdeaService(IdeaStore(":memory:"), desk.market, lambda: NOW)
    recorded = ideas.add("AAPL", "beat", "me").idea.yardstick
    assert desk.look.load("AAPL").no_edge == desk.look.load("AAPL", ask=True).no_edge == recorded


def test_the_biggest_days_are_the_days_they_happened(desk):
    frame = desk.bars.frames["AAPL"]
    day = date(2026, 6, 10)
    after = frame.index >= pd.Timestamp(day)
    frame.loc[after, ["open", "high", "low", "close"]] *= 1.4
    look = Desk()
    look.bars.frames["AAPL"] = frame
    own = look.store().look.load("AAPL").own
    assert own.days[0] == day and own.share.jumped


def test_a_session_still_open_isnt_a_close(desk):
    """Asked during Wednesday's session, the source sends Wednesday's bar."""
    assert desk.look.load("AAPL", ask=True).close.day == LAST
    assert "AAPL" in desk.bars.asked and "SPY" in desk.bars.asked


@pytest.mark.parametrize("closes, says, close_shown", [
    ((), "no AAPL closes stored from massive: add --fetch", False),
    (("SPY",), "no AAPL closes stored from massive: add --fetch", False),
    (("AAPL",), "no SPY closes stored from massive: add --fetch", True)])
def test_missing_closes_cost_only_their_own_lines(closes, says, close_shown):
    view = Desk().store(closes=closes).look.load("AAPL")
    assert view.no_edge == view.own == Missing(says)
    assert isinstance(view.close, Missing) != close_shown
    assert not [v for v in (view.on_file, view.shares, view.cash, view.results, view.short)
                if isinstance(v, Missing)]


def test_a_new_listing_says_when_it_can_be_an_idea():
    desk = Desk()
    first = trading_days(date(2026, 1, 2), LAST)[-121]               # 121 closes, 120 returns
    desk.bars.frames["AAPL"] = path(desk.bars.market, first=first)
    desk.store()
    view = desk.look.load("AAPL", ask=True)
    assert view.own.reason == (f"AAPL has 120 of the 252 sessions this needs (its closes start "
                               f"{first:%b} {first.day}, 2026), so not until about July 12, 2027")
    assert view.close.day == LAST
    assert desk.look.load("AAPL").own.reason.endswith("unless it's older than that: add --fetch")


def test_a_hole_in_the_closes_isnt_called_a_new_listing():
    desk = Desk()
    desk.bars.frames["AAPL"] = desk.bars.frames["AAPL"].drop(pd.Timestamp(2026, 6, 10))
    got = desk.store().look.load("AAPL").own.reason
    assert "newest missing close is 2026-06-10" in got and "until about" not in got


def test_closes_too_old_to_start_from_say_so(desk):
    desk.at = datetime(2027, 1, 12, 10, tzinfo=NEW_YORK)
    got = desk.look.load("AAPL")
    assert got.own.reason == ("AAPL's newest close in massive is 2026-12-29, 8 sessions behind: "
                              "add --fetch")
    assert got.close.day == LAST


def test_a_stock_that_never_moved():
    desk = Desk()
    desk.bars.frames["AAPL"] = path(np.zeros(len(SESSIONS)))
    view = desk.store().look.load("AAPL")
    assert view.own == view.no_edge == Missing("the closes don't move")


# ---------------------------------------------------------------- the dates
def test_the_next_results_are_an_estimate_or_the_date_you_typed():
    r = Desk().store().look.load("AAPL").results
    assert (r.day, r.estimated, r.session) == (date(2027, 1, 28), True, "after the close")
    assert r.priced is None and r.note == "no option chain stored"
    typed = {"date": "2027-01-27", "session": "before the open"}
    r = Desk(typed=typed).store().look.load("AAPL").results
    assert (r.day, r.estimated, r.session) == (date(2027, 1, 27), False, "before the open")


def test_a_typed_date_isnt_lost_without_a_filing_index():
    typed = {"date": "2027-01-27", "session": "before the open"}
    r = Desk(typed=typed).store(filings=None).look.load("AAPL").results
    assert (r.day, r.estimated) == (date(2027, 1, 27), False) and "options" in r.note
    r = Desk().store(filings=None).look.load("AAPL").results
    assert r.reason == "no filing index to estimate them from: add --fetch"
    r = Desk().store(filings=[filing("10-K", "2026-11-01")]).look.load("AAPL").results
    assert r.reason == "no results 8-K a year back to estimate the next from"


def test_the_options_move_comes_with_its_chains_day():
    desk = Desk(typed={"date": "2027-01-27", "session": "after the close"}).store()
    at = datetime(2026, 12, 28, 15, 45, tzinfo=NEW_YORK)
    reaction = date(2027, 1, 28)
    desk.chain_store.save(world_chain(at, (date(2027, 1, 29), date(2027, 2, 5), date(2027, 2, 12)),
                                      reaction, symbol="AAPL"))
    r = desk.look.load("AAPL").results
    assert r.priced == pytest.approx(.05, abs=.004) and r.chain == date(2026, 12, 28)
    assert re.search(r"options price ±[45]\.\d% for the reaction, one standard deviation, from "
                     r"the chain of Dec 28", " ".join(cli.text(desk.look.load("AAPL")).split()))


# ----------------------------------------------------------- short interest
def test_short_interest_is_the_newest_report_over_the_cover_count(desk):
    short = desk.look.load("AAPL").short
    assert short.report.settled == date(2026, 12, 15) and short.share == pytest.approx(.008)


def test_an_old_share_count_gives_no_share():
    """As for BRK.B, whose newest count in the SEC's facts is from 2011."""
    desk = Desk().store()
    old = Fact(**{**COVER.__dict__, "end": "2011-04-29", "filed": "2011-05-06"})
    desk.sec_store.save_facts(CIK, "Apple Inc.", [*statement_facts(), old], datetime(2026, 12, 29))
    view = desk.look.load("AAPL")
    assert view.short.share is None and "2011-04-29" in view.short.note
    assert "Short: 8 shares (no current share count to set it against), 2.1 days" in cli.text(view)


def test_never_fetched_and_fetched_with_none_are_told_apart():
    assert Desk().store(short=False).look.load("AAPL").short == Missing(
        "no short interest stored: add --fetch")
    assert Desk(key=False).store(short=False).look.load("AAPL").short == Missing(
        "no short interest stored: --fetch needs [massive] key in settings.toml")
    desk = Desk().store(short=False)
    desk.corporate_store.save_short_interest(SOURCE, "AAPL", [], datetime(2026, 12, 28),
                                             date(2024, 1, 1))
    assert desk.look.load("AAPL").short == Missing("fetched, and there is none")


# ---------------------------------------------------------------- the fetch
def test_a_fetch_fills_an_empty_store():
    desk, said = Desk(), []
    empty = desk.look.load("AAPL")
    assert all(isinstance(getattr(empty, name), Missing) for name in
               ("close", "on_file", "shares", "cash", "no_edge", "own", "results", "short"))
    assert desk.look.fetch("aapl", said.append) == ()
    view = desk.look.load("AAPL", ask=True)
    assert said == ["AAPL: filing index", "AAPL: statements", "AAPL: short interest"]
    assert not [v for v in vars(view).values() if isinstance(v, Missing)] and not view.problems
    assert view.name == "Apple Inc." and view.shares.change == pytest.approx(-.02)


@pytest.mark.parametrize("part, error, still", [
    ("sec", SecError("HTTP 503"), "on_file"),
    ("massive", RuntimeError("HTTP 429"), "short"),
    ("bars", RuntimeError("HTTP 429"), "own"),
    ("bars", SourceOfflineError("no network"), "own")])
def test_a_failed_fetch_shows_whats_stored_and_says_so(desk, part, error, still):
    getattr(desk, part).error = error
    view = desk.look.load("AAPL", ask=True, problems=desk.look.fetch("AAPL"))
    assert view.problems and all(str(error) in p for p in view.problems)
    assert not isinstance(getattr(view, still), Missing)


def test_a_part_thats_not_set_up_is_skipped_and_its_line_says_what_it_needs():
    desk = Desk(identity="", key=False)
    assert desk.look.fetch("AAPL") == ()
    view = desk.look.load("AAPL", ask=True)
    assert "[sec] identity" in view.on_file.reason and "[massive] key" in view.short.reason
    assert not isinstance(view.own, Missing) and not view.problems


@pytest.mark.parametrize("ticker, says", [("", "ticker"), ("320193", "ticker"),
                                          ("spy", "SPY is the market")])
def test_what_cant_have_a_page(desk, ticker, says):
    for ask in (desk.look.load, desk.look.fetch):
        with pytest.raises(ValueError, match=says):
            ask(ticker)


# ----------------------------------------------------------------- the page
def run(desk, monkeypatch, capsys, *argv) -> tuple[int, str, str]:
    core = SimpleNamespace(shutdown=lambda: None)
    monkeypatch.setattr(cli, "build_core", lambda: core)
    monkeypatch.setattr(cli, "service", lambda _core: desk.look)
    code = cli.main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def test_the_page_in_order_and_in_eighty_columns(desk, monkeypatch, capsys):
    code, out, err = run(desk, monkeypatch, capsys, "AAPL", "--own-share", "60%")
    assert code == 0 and err == ""
    at = [out.index(part) for part in (
        "AAPL · Apple Inc.", "On file, last 12 months (SEC, index of Dec 29)", "Stop and read",
        "none: bankruptcy, withdrawn statements", "Also filed", "none: late report, new auditor",
        "-2.0% in a year (10-Q, Oct 30)", "operations bring cash in (Q4 FY2025 to Q3 FY2026)",
        "No edge, 63 sessions, over the market", "give or take", "Its own moves: about",
        "Your limit of 60%: ", "Its five biggest days made", "Dated, next 120 days",
        "about Jan 28", "results, after the close: an estimate", "no option chain stored",
        "Feb 23", "annual meeting (proxy)", "Not covered: court",
        "Short: 0.8% of shares, 2.1 days of trading to buy back, as of Dec 15 (FINRA)",
        "After you forecast: py -3.12 -m quant_hub.filing_compare AAPL",
        "py -3.12 -m quant_hub.news AAPL")]
    assert at == sorted(at)
    assert max(map(len, out.splitlines())) <= cli.WIDTH and cli.GLUE not in out
    assert "Your limit" not in run(desk, monkeypatch, capsys, "AAPL")[1]


def test_a_filing_to_read_is_named_with_its_link(monkeypatch, capsys):
    notice = [filing("8-K", "2026-11-03", "3.01"), filing("8-K", "2026-08-03", "3.01", n=1)]
    desk = Desk().store(filings=[*FILINGS, *notice],
                        statements=statement_facts(flow=-120e6, cash=60e6))
    out = run(desk, monkeypatch, capsys, "AAPL")[1]
    assert "Stop and read   delisting notice: 8-K, Nov 3, and 1 more" in out
    assert notice[0].index_url(CIK) in out
    assert "none: bankruptcy, withdrawn statements, merger papers" in out
    flat = " ".join(out.split())
    assert "about 6 months at the last year's pace: operations used $120.0M" in flat
    assert "$60.0M in cash alone" in flat


def test_the_signs_of_a_bid_are_on_the_page(monkeypatch, capsys):
    desk = Desk()
    r = desk.bars.frames["AAPL"]["close"].pct_change().fillna(0).to_numpy(copy=True)
    k = SESSIONS.index(date(2026, 8, 3))
    r[k], r[k + 1:] = .35, np.random.default_rng(2).normal(0, .001, len(r) - k - 1)
    desk.bars.frames["AAPL"] = path(r)
    out = " ".join(run(desk.store(), monkeypatch, capsys, "AAPL")[1].split())
    assert "Aug 3. Find out what happened. After a takeover bid, the no-edge range" in out
    assert "It has gone quiet" in out


def test_a_foreign_company_never_reads_as_clean(monkeypatch, capsys):
    six = [filing("6-K", "2026-11-03"), filing("20-F", "2026-04-01")]
    out = run(Desk().store(filings=six), monkeypatch, capsys, "AAPL")[1]
    assert "can't say: it files as a foreign company" in out and "none:" not in out
    assert re.search(r"Also filed +can't say: the same reason", out)
    body = json.loads(run(Desk().store(filings=six), monkeypatch, capsys, "AAPL", "--json")[1])
    assert {f["status"] for f in body["on_file"]["stop_and_read"].values()} == {"missing"}
    bid = Desk().store(filings=[*six, filing("SC TO-T", "2026-09-09")])
    out = run(bid, monkeypatch, capsys, "AAPL")[1]
    assert "merger papers: SC TO-T, Sep 9" in out and "can't say for the rest: it files" in out


def test_the_pages_day_is_new_yorks(desk):
    """Ten in the morning in New York is already midnight in Tokyo."""
    desk.at = NOW.astimezone(ZoneInfo("Asia/Tokyo"))
    assert desk.at.date() == date(2026, 12, 31)
    view = desk.look.load("AAPL")
    assert view.today == TODAY and view.close.day == LAST


def test_a_date_stays_on_one_line_and_says_its_year_when_far_off():
    assert cli._day(date(2026, 1, 28), TODAY) == f"Jan{cli.GLUE}28"
    assert cli._day(date(2025, 11, 4), TODAY) == f"Nov{cli.GLUE}4,{cli.GLUE}2025"
    line = cli._line("x" * 74 + f" {cli._day(date(2026, 11, 4), TODAY)}")
    assert line.splitlines()[1].strip() == f"Nov{cli.GLUE}4"


def test_json_has_every_fact_with_its_date_source_and_status(desk, monkeypatch, capsys):
    code, out, _err = run(desk, monkeypatch, capsys, "AAPL", "--json", "--own-share", "0.6")
    body = json.loads(out)
    assert code == 0 and list(body) == [
        "symbol", "name", "cik", "asked_at", "close", "on_file", "no_edge", "own_share", "dated",
        "short_interest", "after_you_forecast", "fetch_problems"]
    found = [body["close"], body["no_edge"], body["own_share"], body["short_interest"],
             body["dated"]["results"], body["dated"]["annual_meeting"],
             body["on_file"]["shares_change"], body["on_file"]["months_of_cash"]]
    assert all(f["status"] == "found" and f["date"] and f["source"] for f in found)
    assert {f["status"] for f in body["on_file"]["stop_and_read"].values()} == {"none"}
    assert body["own_share"]["against_limit"] in ("above", "below", "too close to say")
    assert body["no_edge"]["value"].keys() == {"5%", "25%", "50%", "75%", "95%"}
    empty = json.loads(run(Desk(), monkeypatch, capsys, "AAPL", "--json")[1])
    assert empty["own_share"] == {"status": "missing", "value": None,
                                  "reason": "no AAPL closes stored from massive: add --fetch"}


def test_a_failed_fetch_exits_with_1_after_the_page(desk, monkeypatch, capsys):
    assert run(desk, monkeypatch, capsys, "AAPL", "--fetch")[0] == 0
    desk.massive.error = RuntimeError("HTTP 429")
    code, out, err = run(desk, monkeypatch, capsys, "AAPL", "--fetch", "--json")
    assert code == 1 and "HTTP 429" in err and "HTTP 429" in json.loads(out)["fetch_problems"][0]
    code, out, err = run(desk, monkeypatch, capsys, "SPY")
    assert (code, out) == (1, "") and "SPY is the market" in err


@pytest.mark.parametrize("limit", ["0", "1", "40", "x", "-5%"])
def test_a_limit_that_isnt_a_share_is_refused(limit, capsys):
    with pytest.raises(SystemExit) as stop:
        cli.main(["AAPL", f"--own-share={limit}"])
    assert stop.value.code == 2 and "between 0 and 1" in capsys.readouterr().err


# -------------------------------------------------------------------- blind
@pytest.mark.parametrize("more", [(), ("--json",)])
def test_an_open_idea_is_never_read_or_shown(tmp_path, monkeypatch, capsys, more):
    """The real wiring, with an idea on AAPL and its reason in the same store."""
    core = build_core(AppConfig(db_path=tmp_path / "store.db", ibkr_enabled=False))
    yard = Yardstick(1.2, .08, .12, (-.18, -.08, -.01, .08, .21), LAST)
    core.idea_store.add(Idea("AAPL", "lag", "person", "SECRETREASON", NOW, NOW, TODAY,
                             resolves_on(TODAY, HORIZON), "massive", yard))
    assert len(core.idea_store.ideas()) == 1

    def opened(*_a, **_k):
        raise AssertionError("the page read the idea record")
    for name in ("ideas", "forecasts", "outcomes"):
        monkeypatch.setattr(core.idea_store, name, opened)
    monkeypatch.setattr(cli, "build_core", lambda: core)
    assert cli.main(["AAPL", *more]) == 0
    out = capsys.readouterr().out
    assert "AAPL" in out and "SECRETREASON" not in out
    assert "lag" not in re.findall(r"[a-z]+", out)


def test_nothing_it_imports_opens_the_idea_record():
    import quant_hub
    root = Path(quant_hub.__file__).parent
    for name in ("look.py", "services/quick_look.py", "services/paired_closes.py",
                 "models/quick_look.py", "data/quick_look.py"):
        source = (root / name).read_text(encoding="utf-8")
        assert not re.search(r"idea_store|services\.ideas|core\.ideas", source), name
