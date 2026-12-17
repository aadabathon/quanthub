"""Holders' data (HDSa, D170, D172), following the design's section 9,
tests 1-10 (``docs/godel-holders-design.md``).

Every window here is synthetic, in the SEC's layout: tab-separated UTF-8,
``DD-MON-YYYY`` dates, the strings as the design measured them. Two
windows, Q2 and Q3 2026, and eight managers chosen so each rule has a
case:

======  =============  ============================  ==============================
CIK     manager        30 June 2026                  30 September 2026
======  =============  ============================  ==============================
1001    ALPHA          1,000 MSFT                    1,500 MSFT, puts and calls, a bond
1002    BETA           2,000 MSFT                    AAPL only: sold out
1003    GAMMA          500 MSFT                      nothing filed: not yet filed
1004    DELTA          800 MSFT                      a notice: reported by another
1005    EPSILON        none                          100, restated to 300, an addition
1006    ZETA           none                          a combination report, two CUSIPs
1007    ETA            700, restated in Q3 to 750    750: unchanged
1008    THETA          100 MSFT, writes thousands    100 MSFT, writes thousands
======  =============  ============================  ==============================

MSFT trades at 500 in both quarters; values are in dollars except THETA's.
"""

import io
import os
import random
import sqlite3
import zipfile
from collections import Counter
from datetime import date, datetime, timedelta

import pandas as pd
import pytest

from quant_hub.data import holders as rules
from quant_hub.data.fundamentals import Fact
from quant_hub.data.holders import (
    ADDED,
    CLOSE,
    MEDIAN,
    NEW,
    NOT_YET_FILED,
    REPORTED_BY_ANOTHER,
    SOLD_OUT,
    TRIMMED,
    UNCHANGED,
    Filing,
    HoldingSum,
    change,
    median_price,
    outstanding_for,
    resolve,
    share_factor,
)
from quant_hub.data.holdings import FundHoldings
from quant_hub.data.holdings import Holding as FundLine
from quant_hub.data.market_summary import DayRow, Split
from quant_hub.providers.openfigi import FigiMatch
from quant_hub.providers.sec_13f import (
    LISTING_URL,
    ThirteenFError,
    holdings,
    listing,
    open_window,
    read_filings,
    window_from_name,
)
from quant_hub.providers.sec_edgar import SecError
from quant_hub.services.cusip_map import CusipMapService
from quant_hub.services.cusip_map import fatal as map_fatal
from quant_hub.services.fundamentals import FundamentalsService
from quant_hub.services.holders import (
    ROWS,
    TOTALS,
    HoldersService,
    fatal,
)
from quant_hub.services.not_stored import NotStoredError
from quant_hub.services.workstation import WorkstationService
from quant_hub.storage.bar_store import BarStore, InstrumentKey
from quant_hub.storage.fundamentals_store import FundamentalsStore
from quant_hub.storage.holders_store import HoldersStore
from quant_hub.storage.market_store import CusipTicker, MarketStore
from quant_hub.storage.schema import SCHEMA_VERSION, prepare_store

MSFT_C, MSFT_OLD, AAPL_C, OTHER = "594918104", "594918999", "037833100", "999999999"
P, Q = date(2026, 9, 30), date(2026, 6, 30)
W1, W2 = "01jun2026-31aug2026", "01sep2026-30nov2026"
READ_AT = datetime(2026, 12, 16, 9, 0)
MAPPED_AT = datetime(2026, 12, 1, 9, 0)

SUBMISSION = ("ACCESSION_NUMBER", "FILING_DATE", "SUBMISSIONTYPE", "CIK", "PERIODOFREPORT")
COVERPAGE = ("ACCESSION_NUMBER", "REPORTCALENDARORQUARTER", "ISAMENDMENT", "AMENDMENTNO",
             "AMENDMENTTYPE", "CONFDENIEDEXPIRED", "FILINGMANAGER_NAME", "REPORTTYPE")
SUMMARYPAGE = ("ACCESSION_NUMBER", "OTHERINCLUDEDMANAGERSCOUNT", "TABLEENTRYTOTAL",
               "TABLEVALUETOTAL", "ISCONFIDENTIALOMITTED")
INFOTABLE = ("ACCESSION_NUMBER", "INFOTABLE_SK", "NAMEOFISSUER", "TITLEOFCLASS", "CUSIP", "FIGI",
             "VALUE", "SSHPRNAMT", "SSHPRNAMTTYPE", "PUTCALL", "INVESTMENTDISCRETION",
             "OTHERMANAGER", "VOTING_AUTH_SOLE", "VOTING_AUTH_SHARED", "VOTING_AUTH_NONE")
NAMES = {MSFT_C: ("MICROSOFT CORP", "COM"), MSFT_OLD: ("MICROSOFT CORP", "COM OLD"),
         AAPL_C: ("APPLE INC", "COM"), OTHER: ("OTHER CO", "COM")}
MANAGERS = {1001: "ALPHA CAPITAL", 1002: "BETA ADVISORS", 1003: "GAMMA FUNDS",
            1004: "DELTA MANAGEMENT", 1005: "EPSILON PARTNERS", 1006: "ZETA TRUST",
            1007: "ETA HOLDINGS", 1008: "THETA LLC"}


# ------------------------------------------------------------- the world
def table(columns, rows) -> str:
    lines = ["\t".join(columns)] + ["\t".join(str(row.get(c, "")) for c in columns)
                                    for row in rows]
    return "\n".join(lines) + "\n"


def filing(accession, cik, period, filed, kind="13F-HR", report="13F HOLDINGS REPORT",
           amendment="", number=""):
    return {"accession": accession, "cik": cik, "period": period, "filed": filed, "kind": kind,
            "report": report, "amendment": amendment, "number": number}


def line(accession, cusip, shares, value, discretion="SOLE", unit="SH", put_call=""):
    return {"ACCESSION_NUMBER": accession, "NAMEOFISSUER": NAMES[cusip][0],
            "TITLEOFCLASS": NAMES[cusip][1], "CUSIP": cusip, "VALUE": value,
            "SSHPRNAMT": shares, "SSHPRNAMTTYPE": unit, "PUTCALL": put_call,
            "INVESTMENTDISCRETION": discretion}


def window_zip(filings, lines, columns=None, extra=()) -> bytes:
    """A window's zip; ``columns`` replaces a table's header, ``extra``
    adds a column to SUBMISSION's (the SEC adds some)."""
    columns = columns or {}
    subs = [{"ACCESSION_NUMBER": f["accession"], "FILING_DATE": f["filed"],
             "SUBMISSIONTYPE": f["kind"], "CIK": f["cik"], "PERIODOFREPORT": f["period"],
             **{c: "x" for c in extra}} for f in filings]
    covers = [{"ACCESSION_NUMBER": f["accession"], "REPORTCALENDARORQUARTER": f["period"],
               "ISAMENDMENT": "Y" if f["kind"].endswith("/A") else "",
               "AMENDMENTNO": f["number"], "AMENDMENTTYPE": f["amendment"],
               "FILINGMANAGER_NAME": MANAGERS.get(f["cik"], "A MANAGER"),
               "REPORTTYPE": f["report"]} for f in filings]
    summaries = [{"ACCESSION_NUMBER": f["accession"], "TABLEENTRYTOTAL":
                  sum(1 for ln in lines if ln["ACCESSION_NUMBER"] == f["accession"]),
                  "ISCONFIDENTIALOMITTED": "N"} for f in filings]
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for name, cols, rows in (("SUBMISSION", (*SUBMISSION, *extra), subs),
                                 ("COVERPAGE", COVERPAGE, covers),
                                 ("SUMMARYPAGE", SUMMARYPAGE, summaries),
                                 ("INFOTABLE", INFOTABLE, lines)):
            z.writestr(f"{name}.tsv", table(columns.get(name, cols), rows))
        for name in ("OTHERMANAGER", "OTHERMANAGER2", "SIGNATURE"):
            z.writestr(f"{name}.tsv", "ACCESSION_NUMBER\n")
        z.writestr("FORM13F_metadata.json", "{}")
    return buffer.getvalue()


def q2() -> bytes:
    """The June-August 2026 window: Q2's reports."""
    return window_zip(
        [filing("Q2-1001", 1001, "30-JUN-2026", "10-AUG-2026"),
         filing("Q2-1002", 1002, "30-JUN-2026", "11-AUG-2026"),
         filing("Q2-1003", 1003, "30-JUN-2026", "11-AUG-2026"),
         filing("Q2-1004", 1004, "30-JUN-2026", "12-AUG-2026"),
         filing("Q2-1007", 1007, "30-JUN-2026", "12-AUG-2026"),
         filing("Q2-1008", 1008, "30-JUN-2026", "13-AUG-2026")],
        [line("Q2-1001", MSFT_C, 1000, 500_000),
         line("Q2-1002", MSFT_C, 2000, 1_000_000, "DFND"),
         line("Q2-1003", MSFT_C, 500, 250_000),
         line("Q2-1004", MSFT_C, 800, 400_000, "OTR"),
         line("Q2-1007", MSFT_C, 700, 350_000),
         line("Q2-1007", OTHER, 100, 1_000),
         line("Q2-1008", MSFT_C, 100, 50)])


def q3() -> bytes:
    """The September-November 2026 window: Q3's reports, and a late
    restatement of ETA's Q2."""
    return window_zip(
        [filing("Q3-1001", 1001, "30-SEP-2026", "10-NOV-2026"),
         filing("Q3-1002", 1002, "30-SEP-2026", "12-NOV-2026"),
         filing("Q3-1004", 1004, "30-SEP-2026", "13-NOV-2026", "13F-NT", "13F NOTICE"),
         filing("Q3-1005a", 1005, "30-SEP-2026", "14-NOV-2026"),
         filing("Q3-1005b", 1005, "30-SEP-2026", "15-NOV-2026", "13F-HR/A",
                amendment="NEW HOLDINGS", number=1),
         filing("Q3-1005c", 1005, "30-SEP-2026", "20-NOV-2026", "13F-HR/A",
                amendment="RESTATEMENT", number=2),
         filing("Q3-1005d", 1005, "30-SEP-2026", "25-NOV-2026", "13F-HR/A",
                amendment="NEW HOLDINGS", number=3),
         filing("Q3-1005e", 1005, "30-SEP-2026", "26-NOV-2026", "13F-HR/A", number=4),
         filing("Q3-1006", 1006, "30-SEP-2026", "13-NOV-2026", report="13F COMBINATION REPORT"),
         filing("Q3-1007", 1007, "30-SEP-2026", "14-NOV-2026"),
         filing("Q3-1007r", 1007, "30-JUN-2026", "05-SEP-2026", "13F-HR/A",
                amendment="RESTATEMENT", number=1),
         filing("Q3-1008", 1008, "30-SEP-2026", "13-NOV-2026")],
        [line("Q3-1001", MSFT_C, 1000, 500_000),
         line("Q3-1001", MSFT_C, 500, 250_000, "DFND"),
         line("Q3-1001", MSFT_C, 200, 100_000, put_call="Put"),
         line("Q3-1001", MSFT_C, 300, 150_000, "DFND", put_call="Call"),
         line("Q3-1001", AAPL_C, 10_000, 9_900, unit="PRN"),
         line("Q3-1002", AAPL_C, 400, 100_000),
         line("Q3-1005a", MSFT_C, 100, 50_000),
         line("Q3-1005b", MSFT_C, 999, 499_500),
         line("Q3-1005c", MSFT_C, 300, 150_000),
         line("Q3-1005d", AAPL_C, 50, 12_500, "DFND"),
         line("Q3-1005e", MSFT_C, 5000, 2_500_000),
         line("Q3-1006", MSFT_OLD, 400, 200_000, "DFND"),
         line("Q3-1006", MSFT_C, 600, 300_000, "DFND"),
         line("Q3-1007", MSFT_C, 750, 375_000),
         line("Q3-1007", OTHER, 120, 1_200),
         line("Q3-1007r", MSFT_C, 750, 375_000),
         line("Q3-1007r", OTHER, 100, 1_000),
         line("Q3-1008", MSFT_C, 100, 50)])


def write(tmp_path, name, payload) -> str:
    path = tmp_path / f"{name}.zip"
    path.write_bytes(payload)
    return str(path)


def mapped(db, extra=(), at=MAPPED_AT):
    store = MarketStore(db)
    store.save_cusips([CusipTicker(c, t, "", "", at) for c, t in
                       ((MSFT_C, "MSFT"), (MSFT_OLD, "MSFT"), (AAPL_C, "AAPL"), *extra)])
    store.close()


def cover(db, counts=((date(2026, 4, 20), 3100), (date(2026, 7, 20), 3000),
                      (date(2026, 10, 20), 2900))):
    store = FundamentalsStore(db)
    store.save_tickers({"MSFT": (789019, "MICROSOFT CORP")}, READ_AT)
    store.save_facts(789019, "MICROSOFT CORP",
                     [Fact("dei", "EntityCommonStockSharesOutstanding", "shares", None,
                           d.isoformat(), n, 2026, "Q", "10-Q", d.isoformat(), f"A-{i}")
                      for i, (d, n) in enumerate(counts)], READ_AT)
    store.close()


class FakeSec:
    """The SEC's listing and windows, from memory."""

    def __init__(self, windows, html=None):
        self.windows = windows                          # name -> zip bytes
        self.html = html
        self.asked: list[str] = []
        self.paths: list[str] = []

    def get(self, url):
        self.asked.append(url)
        assert url == LISTING_URL
        return (self.html or listing_html(self.windows)).encode("utf-8")

    def download(self, url, target):
        self.asked.append(url)
        self.paths.append(target.name)
        payload = self.windows[url.rsplit("/", 1)[1].removesuffix("_form13f.zip")]
        target.write(payload)
        return len(payload), "sha-" + url[-25:]


def listing_html(names) -> str:
    rows = "".join(
        f'<tr><td><a href="/files/structureddata/data/form-13f-data-sets/{n}_form13f.zip" '
        f'download>{n}</a></td><td>ZIP</td><td>{90 + i}.2 MB</td></tr>'
        for i, n in enumerate(names))
    return f"<table><tbody>{rows}</tbody></table>"


def service(db, identity="Test Person test@example.com", sec=None, now=READ_AT):
    prepare_store(db)
    fundamentals = FundamentalsService(FundamentalsStore(db), "")
    return HoldersService(HoldersStore(db), MarketStore(db), fundamentals,
                          WorkstationService(BarStore(db)), identity,
                          client_factory=lambda _i: sec, now=lambda: now)


def imported(tmp_path, order=(W2, W1), extra_map=()):
    """A store with both windows read in ``order``, MSFT, AAPL (and
    ``extra_map``) mapped and MSFT's cover-page counts."""
    db = tmp_path / "store.db"
    prepare_store(db)
    mapped(db, extra_map)
    cover(db)
    svc = service(db)
    payloads = {W1: q2(), W2: q3()}
    results = {name: svc.import_window(write(tmp_path, name, payloads[name]),
                                       window_from_name(name)) for name in order}
    return svc, db, results


# ------------------------------------------------------- 1. the parse
def test_the_parse_reads_every_table_it_needs_and_names_whats_missing(tmp_path):
    payload = window_zip([filing("A1", 1001, "30-SEP-2026", "10-NOV-2026"),
                          filing("A2", 1002, "31-SEP-2026", "10-NOV-2026")],   # no such day
                         [line("A1", MSFT_C, 10, 5_000)], extra=("A_NEW_COLUMN",))
    with open_window(write(tmp_path, "extra", payload)) as archive:
        read = read_filings(archive, W2)
        assert read.unreadable == 1 and len(read.filings) == 1
        f = read.filings[0]
        assert (f.accession, f.cik, f.manager, f.period, f.filed, f.entries, f.window) == (
            "A1", 1001, "ALPHA CAPITAL", "2026-09-30", "2026-11-10", 1, W2)
        assert f.has_lines and not f.is_notice and f.is_base
    no_cusip = tuple(c for c in INFOTABLE if c != "CUSIP")
    broken = window_zip([filing("A1", 1001, "30-SEP-2026", "10-NOV-2026")],
                        [line("A1", MSFT_C, 10, 5_000)], columns={"INFOTABLE": no_cusip})
    with open_window(write(tmp_path, "broken", broken)) as archive:
        with pytest.raises(ThirteenFError, match="INFOTABLE has no CUSIP column"):
            list(holdings(archive, {"A1": "2026-11-10"}))
    (tmp_path / "junk.zip").write_bytes(b"not a zip")
    with pytest.raises(ThirteenFError, match="isn't a readable zip"):
        open_window(tmp_path / "junk.zip")


# ----------------------------------------- 2-4. filings, amendments, holdings
def test_which_filings_count_and_how_amendments_stand():
    def f(accession, kind="13F-HR", report="13F HOLDINGS REPORT", amendment="", number=0,
          filed="2026-11-14", cik=1005, period="2026-09-30"):
        return Filing(accession, cik, "M", period, filed, kind, report, amendment, number)
    original = f("O")
    early = f("N1", "13F-HR/A", amendment="NEW HOLDINGS", number=1, filed="2026-11-15")
    restated = f("R1", "13F-HR/A", amendment="RESTATEMENT", number=2, filed="2026-11-20")
    added = f("N2", "13F-HR/A", amendment="NEW HOLDINGS", number=3, filed="2026-11-25")
    untyped = f("U", "13F-HR/A", number=4, filed="2026-11-26")
    notice = f("NT", "13F-NT", "13F NOTICE", cik=1004)
    combination = f("C", report="13F COMBINATION REPORT", cik=1006)
    out = resolve([original, early, restated, added, untyped, notice, combination])
    assert out.standing == {"R1", "N2", "C"}
    assert out.bases == {(1005, "2026-09-30"): "R1", (1006, "2026-09-30"): "C"}
    assert out.untyped == ("U",) and out.notices == {(1004, "2026-09-30")}
    later = f("R2", "13F-HR/A", amendment="RESTATEMENT", number=5, filed="2026-12-01")
    assert resolve([original, restated, added, later]).standing == {"R2"}   # a later one wins
    refiled = f("O2", filed="2026-11-16")
    assert resolve([original, refiled]).standing == {"O2"}                 # two originals
    assert resolve([added]).standing == {"N2"}            # its report is in an earlier window
    # Any order of the same filings gives the same answer.
    filings = [original, early, restated, added, untyped, refiled]
    shuffled = filings[:]
    random.Random(7).shuffle(shuffled)
    assert resolve(shuffled) == resolve(filings)


def test_a_holding_sums_lines_keeps_options_apart_and_leaves_bonds_out():
    held = HoldingSum(MSFT_C)
    assert held.add("SH", "", "SOLE", 1000, 500_000)
    assert held.add("SH", "", "DFND", 500, 250_000)
    assert held.add("SH", "Put", "SOLE", 200, 100_000)
    assert held.add("SH", "Call", "DFND", 300, 150_000)
    assert not held.add("PRN", "", "SOLE", 10_000, 9_900)
    h = held.holding()
    assert (h.shares, h.shares_sole, h.puts, h.puts_sole, h.calls, h.calls_sole, h.value) == (
        1500, 1000, 200, 200, 300, 0, 750_000)


def test_the_stream_sums_each_filing_and_a_value_before_2023_is_in_thousands(tmp_path):
    payload = window_zip(
        [filing("OLD", 1001, "30-SEP-2022", "14-NOV-2022"),
         filing("NEW", 1002, "30-SEP-2026", "10-NOV-2026")],
        [line("OLD", MSFT_C, 1000, 285), line("OLD", AAPL_C, 50, 7, unit="PRN"),
         line("NEW", MSFT_C, 1000, 500_000), line("NEW", MSFT_C, 10, "not a number")])
    counts = Counter()
    with open_window(write(tmp_path, "w", payload)) as archive:
        parts = {p.accession: p for p in holdings(
            archive, {"OLD": "2022-11-14", "NEW": "2026-11-10"}, counts)}
    assert parts["OLD"].holdings[MSFT_C].value == 285_000           # thousands, times 1000
    assert AAPL_C not in parts["OLD"].holdings                      # only a bond: left out
    assert parts["NEW"].holdings[MSFT_C].value == 500_000
    assert parts["NEW"].names[MSFT_C] == ("MICROSOFT CORP", "COM")
    assert dict(counts) == {"lines": 4, "read": 2, "principal": 1, "unreadable": 1}


# ------------------------------------------------------------- 5. value
def test_the_median_filers_price_is_robust_to_filers_writing_thousands():
    """Statistical: with fewer than half of the filers writing thousands,
    the median filer's price is the true price to within the filers'
    rounding; with more than half, it isn't (the breakdown point)."""
    rng = random.Random(20261216)
    true = 412.37
    for share in (0.0, 0.1, 0.3, 0.45):
        pairs = []
        for _ in range(401):
            shares = rng.randint(100, 1_000_000)
            price = true * (1 + rng.uniform(-0.001, 0.001))     # rounding of each filer
            pairs.append((shares, shares * price / (1000 if rng.random() < share else 1)))
        assert median_price(pairs) == pytest.approx(true, rel=0.002), share
    most = [(100, 100 * true / 1000)] * 6 + [(100, 100 * true)] * 5
    assert median_price(most) == pytest.approx(true / 1000)
    assert median_price([(100, 41_237)] * 4) is None                   # fewer than five
    assert median_price([(0, 10), (100, 0)] * 5) is None                # nothing usable


def test_the_quarters_price_is_the_close_within_a_week_else_the_median():
    closes = {date(2026, 9, 25): 498.0, date(2026, 9, 30): 510.0}
    assert rules.close_on(closes, P) == (date(2026, 9, 30), 510.0)
    assert rules.close_on({date(2026, 9, 22): 498.0}, P) is None        # eight days back
    price = rules.quarter_price(rules.close_on(closes, P), 500.0)
    assert (price.value, price.source, price.filled_in) == (510.0, CLOSE, False)
    filled = rules.quarter_price(None, 500.0)
    assert (filled.value, filled.source, filled.filled_in) == (500.0, MEDIAN, True)
    assert filled.note == "filled in: the median filer's value over shares"
    assert rules.quarter_price(None, None) is None


# ----------------------------------------------------------- 6. changes
def test_each_kind_of_change_and_a_split_reads_as_unchanged():
    assert change(300, 0, "filed") == rules.Change(NEW, 0.0, 300, None)
    assert change(1500, 1000, "filed") == rules.Change(ADDED, 1000, 500, 0.5)
    assert change(750, 1000, "filed").kind == TRIMMED
    assert change(0, 2000, "filed") == rules.Change(SOLD_OUT, 2000, -2000, -1.0)
    assert change(0, 800, "notice") == rules.Change(REPORTED_BY_ANOTHER, 800, None, None)
    assert change(0, 500, "not filed") == rules.Change(NOT_YET_FILED, 500, None, None)
    two_for_one = [Split("MSFT", date(2026, 8, 14), 1, 2)]
    factor = share_factor(two_for_one, Q, P)
    assert factor == 2.0 and change(1400, 700 * factor, "filed").kind == UNCHANGED
    assert share_factor(two_for_one, P, date(2026, 12, 31)) == 1.0       # outside the quarter
    one_for_ten = [Split("MSFT", date(2026, 8, 14), 10, 1)]
    assert change(100, 1000 * share_factor(one_for_ten, Q, P), "filed").kind == UNCHANGED
    with pytest.raises(ValueError, match="status"):
        change(1, 1, "maybe")


# ----------------------------------------------------- 7. figures, quarters
def test_the_figures_count_holders_with_shares_and_the_share_can_pass_100_percent():
    held = [rules.Holding("", 1500, 1000, 200), rules.Holding("", 0, 0, 100),
            rules.Holding("", 2000, 0)]
    out = rules.figures(P, held, rules.Outstanding(3000, date(2026, 7, 20)))
    assert (out.holders, out.shares, out.shares_sole, out.puts) == (2, 3500, 1000, 300)
    assert out.institutional == pytest.approx(3500 / 3000) and out.sole == pytest.approx(1 / 3)
    assert rules.figures(P, held).institutional is None
    counts = [(date(2026, 4, 20), "2026-04-25", 3100.0), (date(2026, 7, 20), "2026-07-25", 3000.0),
              (date(2026, 10, 20), "2026-10-25", 2900.0)]
    assert outstanding_for(counts, P) == rules.Outstanding(3000, date(2026, 7, 20))
    assert outstanding_for(counts, date(2026, 3, 31)) is None


def test_quarters_and_windows():
    assert rules.quarter_end(date(2026, 9, 29)) == Q and rules.quarter_end(P) == P
    assert rules.previous_quarter(date(2026, 3, 31)) == date(2025, 12, 31)
    assert rules.quarters_back(P, 3) == [P, Q, date(2026, 3, 31)]
    with pytest.raises(ValueError, match="isn't a quarter end"):
        rules.previous_quarter(date(2026, 9, 29))
    assert window_from_name(W2).period == P and window_from_name(W1).period == Q
    assert window_from_name("01dec2025-28feb2026").period == date(2025, 12, 31)
    assert window_from_name("01jan2024-29feb2024").period == date(2023, 12, 31)
    assert window_from_name("2023q4").period == date(2023, 9, 30)
    assert window_from_name("2023q4").first_day == date(2023, 10, 1)


# ------------------------------------------------------------ 9. the links
LISTING_HTML = """<table><thead><tr><th>File</th><th>Format</th><th>Size</th></tr></thead><tbody>
<tr><td headers="t"><a href="/files/datastandardsinnovation/data/form-13f-data-sets/01sep2026-30nov2026_form13f.zip" download>2026 September October November 13F</a></td><td>ZIP</td><td>104.09 MB</td></tr>
<tr><td><a href="/files/datastandardsinnovation/data/form-13f-data-sets/01jun2026-31aug2026_form13f.zip" download>2026 June July August 13F</a></td><td>ZIP</td><td>96.05 MB</td></tr>
<tr><td><a href="/files/structureddata/data/form-13f-data-sets/01jan2024-29feb2024_form13f.zip" download>2024 January February 13F</a></td><td>ZIP</td><td>70.1 MB</td></tr>
<tr><td><a href="https://www.sec.gov/files/structureddata/data/form-13f-data-sets/2023q4_form13f.zip" download>2023 Q4 13F</a></td><td>ZIP</td><td>88 MB</td></tr>
<tr><td><a href="/files/form_13f_readme.pdf">the readme</a></td><td>PDF</td></tr>
<tr><td><a href="/files/structureddata/data/form-13f-data-sets/2023q4_form13f.zip">again</a></td></tr>
</tbody></table>"""   # noqa: E501 (a page's rows as the SEC writes them)


def test_the_listing_reads_both_folders_and_both_names_newest_first():
    windows = listing(LISTING_HTML)
    assert [w.name for w in windows] == [W2, W1, "01jan2024-29feb2024", "2023q4"]
    assert windows[0].url == ("https://www.sec.gov/files/datastandardsinnovation/data/"
                              "form-13f-data-sets/01sep2026-30nov2026_form13f.zip")
    assert windows[3].url.startswith("https://www.sec.gov/files/structureddata/")
    assert [w.size_mib for w in windows] == [104.09, 96.05, 70.1, 88.0]
    assert [w.period for w in windows] == [P, Q, date(2023, 12, 31), date(2023, 9, 30)]
    assert listing("<p>nothing</p>") == []


# ---------------------------------------------------- 10. the store, and 8
def test_version_21_gains_the_13f_tables_shaped_like_a_new_files(tmp_path):
    old, new = tmp_path / "old.db", tmp_path / "new.db"
    with sqlite3.connect(old) as conn:                 # a v21 file, as the schema left it
        conn.execute("CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, "
                     "applied_at TEXT NOT NULL, backup TEXT)")
        conn.execute("INSERT INTO schema_migrations VALUES (21, 'earlier', NULL)")
    conn.close()
    result = prepare_store(old, lambda: READ_AT)
    assert (result.migrated_from, result.version) == (21, SCHEMA_VERSION) == (21, 22)
    assert result.backup.is_file()
    prepare_store(new, lambda: READ_AT)
    HoldersStore(new).close()

    def shapes(path):
        with sqlite3.connect(path) as conn:
            out = conn.execute("SELECT type, name, sql FROM sqlite_master WHERE name LIKE "
                               "'thirteenf%' ORDER BY name").fetchall()
        conn.close()
        return out
    assert shapes(old) == shapes(new) and len(shapes(old)) == 5


def test_the_windows_rows_and_totals_and_a_window_read_twice_stores_once(tmp_path):
    svc, db, results = imported(tmp_path)
    q3_read = results[W2]
    assert (q3_read.filings, q3_read.standing, q3_read.untyped) == (12, 8, 1)
    assert q3_read.principal == 1 and q3_read.kept_as_counted == 0
    store = HoldersStore(db)
    before = store.counts()
    totals = {(t.cusip, t.period): t for t in store.totals([MSFT_C, MSFT_OLD, AAPL_C, OTHER])}
    msft = totals[(MSFT_C, "2026-09-30")]
    assert (msft.issuer, msft.title, msft.holders, msft.shares, msft.shares_sole) == (
        "MICROSOFT CORP", "COM", 5, 1500 + 300 + 600 + 750 + 100, 1000 + 300 + 750 + 100)
    assert (msft.puts, msft.calls) == (200, 300)
    assert totals[(MSFT_OLD, "2026-09-30")].shares == 400
    assert (totals[(AAPL_C, "2026-09-30")].holders, totals[(AAPL_C, "2026-09-30")].shares) == (
        2, 450)                         # BETA's 400 and EPSILON's addition; ALPHA's bond left out
    assert totals[(MSFT_C, "2026-06-30")].shares == 1000 + 2000 + 500 + 800 + 750 + 100
    # 8. The unmapped CUSIP has totals and no rows.
    assert totals[(OTHER, "2026-09-30")].shares == 120
    assert store.rows([OTHER], ["2026-09-30", "2026-06-30"]) == []
    assert store.unread([OTHER, MSFT_C], "2026-09-30") == [OTHER]
    # 10. Read again, the same window stores once.
    again = svc.import_window(write(tmp_path, W2, q3()), window_from_name(W2))
    assert again.rows == q3_read.rows and store.counts() == before
    assert {(t.cusip, t.period): t for t in store.totals([MSFT_C, MSFT_OLD, AAPL_C, OTHER])} == \
        totals
    store.close()


def test_windows_read_out_of_order_give_the_same_holders(tmp_path):
    newest_first, _db, _ = imported(tmp_path / "a")
    oldest_first, db, results = imported(tmp_path / "b", order=(W1, W2))
    a, b = newest_first.view("MSFT"), oldest_first.view("MSFT")
    assert a.holders == b.holders and a.figures == b.figures and a.completeness == b.completeness
    assert a.quarters[:2] == b.quarters[:2]
    # The documented exception: ETA's Q2 restatement came in a later window than
    # its report, so the totals keep the report's 700 (the rows have 750).
    assert results[W2].kept_as_counted == 1 and results[W2].dropped == 1
    store = HoldersStore(db)
    q2_total = {t.period: t for t in store.totals([MSFT_C])}["2026-06-30"]
    assert q2_total.shares == 1000 + 2000 + 500 + 800 + 700 + 100
    store.close()


# ------------------------------------------------------------- the view
def test_a_tickers_holders_changes_value_and_figures(tmp_path):
    svc, _db, _ = imported(tmp_path)
    view = svc.view("msft")
    assert (view.ticker, view.cusips, view.period, view.previous) == (
        "MSFT", (MSFT_C, MSFT_OLD), P, Q)
    assert view.periods == (P, Q)
    by = {h.manager: h for h in view.holders}
    assert [h.manager for h in view.holders] == [
        "ALPHA CAPITAL", "ZETA TRUST", "ETA HOLDINGS", "EPSILON PARTNERS", "THETA LLC",
        "BETA ADVISORS", "DELTA MANAGEMENT", "GAMMA FUNDS"]           # by value, then before
    assert {m: h.change.kind for m, h in by.items()} == {
        "ALPHA CAPITAL": ADDED, "BETA ADVISORS": SOLD_OUT, "GAMMA FUNDS": NOT_YET_FILED,
        "DELTA MANAGEMENT": REPORTED_BY_ANOTHER, "EPSILON PARTNERS": NEW, "ZETA TRUST": NEW,
        "ETA HOLDINGS": UNCHANGED, "THETA LLC": UNCHANGED}
    alpha = by["ALPHA CAPITAL"]
    assert (alpha.shares, alpha.shares_sole, alpha.puts, alpha.calls) == (1500, 1000, 200, 300)
    assert (alpha.change.delta, alpha.change.pct, alpha.accession) == (500, 0.5, "Q3-1001")
    assert by["ZETA TRUST"].shares == 1000                       # two CUSIPs, summed
    assert by["EPSILON PARTNERS"].shares == 300                  # restated; MSFT 999 dropped
    assert by["EPSILON PARTNERS"].accession == "Q3-1005c"        # the base, not the addition
    assert by["BETA ADVISORS"].accession == "Q2-1002"            # last quarter's report
    # 5. No close stored: the median filer's price, filled in, despite THETA.
    assert (view.price.value, view.price.source) == (500.0, MEDIAN)
    assert alpha.value == 750_000 and by["THETA LLC"].filed_value == 50
    assert by["THETA LLC"].value == 50_000
    assert by["GAMMA FUNDS"].value is None and by["GAMMA FUNDS"].change.before == 500
    # 7. The quarter's figures: shares over the cover count of 20 July, past 100%.
    assert (view.figures.holders, view.figures.shares, view.figures.shares_sole) == (
        5, 3650, 2150)
    assert view.figures.outstanding == rules.Outstanding(3000, date(2026, 7, 20))
    assert view.figures.institutional == pytest.approx(3650 / 3000)
    assert view.figures.sole == pytest.approx(2150 / 3000)
    assert alpha.share_outstanding == pytest.approx(0.5)
    assert (view.count(NEW), view.count(SOLD_OUT)) == (2, 1)
    assert (view.completeness.filed, view.completeness.of) == (5, 6)
    assert [(q.figures.period, q.figures.holders, q.source, q.own_window)
            for q in view.quarters] == [(P, 5, ROWS, True), (Q, 6, ROWS, True)]
    assert view.quarters[1].figures.outstanding.shares == 3100       # 20 April's, for June
    assert view.note == ""
    assert svc.view("MSFT", Q).period == Q
    with pytest.raises(ValueError, match="holders are kept for 2026-09-30 and 2026-06-30"):
        svc.view("MSFT", date(2026, 3, 31))


def test_the_close_from_a_session_or_stored_bars_and_a_split(tmp_path):
    svc, db, _ = imported(tmp_path)
    bars = BarStore(db)
    days = pd.date_range("2026-09-24", "2026-09-30", freq="B")
    bars.insert_bars(InstrumentKey("MSFT"), "massive", "1 day",
                     pd.DataFrame({"close": [495.0, 496.0, 497.0, 498.0, 505.0]}, index=days))
    bars.close()
    view = svc.view("MSFT")
    assert (view.price.value, view.price.source) == (505.0, CLOSE)
    assert view.price.note == "the close of 2026-09-30"
    market = MarketStore(db)
    market.save_session("massive", date(2026, 9, 30), [DayRow("MSFT", 1, 1, 1, 510.0, 1e6)],
                        READ_AT)
    market.save_splits("massive", [Split("MSFT", date(2026, 8, 14), 1, 2)], READ_AT)
    market.close()
    view = svc.view("MSFT")
    assert view.price.value == 510.0                             # S3's session comes first
    assert view.split_factor == 2.0
    alpha = next(h for h in view.holders if h.manager == "ALPHA CAPITAL")
    assert (alpha.change.before, alpha.change.kind, alpha.value) == (2000, TRIMMED, 1500 * 510)


def test_what_the_view_says_when_it_cant_show_holders(tmp_path):
    db = tmp_path / "store.db"
    with pytest.raises(NotStoredError) as empty:
        service(db).view("MSFT")
    assert str(empty.value) == "No 13F data stored: press Fetch holders"
    svc, db, _ = imported(tmp_path / "w")
    aapl = svc.view("AAPL ")                         # BETA's new holding, and EPSILON's addition
    assert [(h.manager, h.shares, h.change.kind) for h in aapl.holders] == [
        ("BETA ADVISORS", 400, NEW), ("EPSILON PARTNERS", 50, NEW)]
    assert aapl.price is None and "values are left out" in aapl.note    # two filers: no median
    with pytest.raises(NotStoredError) as outside:
        svc.view("ZZZZ")
    assert str(outside.value) == (
        "ZZZZ isn't in the CUSIP map: fetch the S&P 500's holdings on the Heatmap, or a fund "
        "that holds it with Ctrl+K's Fetch fund holdings…")
    mapped(db, [(OTHER, "OTHCO")], at=READ_AT + timedelta(days=1))
    later = svc.view("OTHCO")
    assert later.holders == () and later.note.startswith(
        "OTHCO was mapped after this quarter was read: press Fetch holders to read it again")
    assert [(q.figures.period, q.figures.shares, q.source) for q in later.quarters] == [
        (P, 120, TOTALS), (Q, 100, TOTALS)]
    # Read alone, the newest window's late Q2 filings make a Q2 of one holder,
    # marked as without its own window.
    alone, _db, _ = imported(tmp_path / "alone", order=(W2,))
    q2_alone = alone.view("MSFT").quarters[1]
    assert (q2_alone.figures.holders, q2_alone.source, q2_alone.own_window) == (1, ROWS, False)


# ------------------------------------------------------------ fetching
def test_fetch_holders_reads_the_newest_two_windows_then_resumes(tmp_path):
    older = "01mar2026-31may2026"
    sec = FakeSec({W2: q3(), W1: q2(), older: window_zip([], [])})
    db = tmp_path / "store.db"
    prepare_store(db)
    mapped(db)
    svc = service(db, sec=sec)
    with pytest.raises(ValueError, match=r"\[sec\] identity"):
        service(db, identity="").plan()
    first = svc.plan()[0].run()
    assert first.note == "2 13F windows to read (3 listed, 0 read)"
    assert [s.label for s in first.more] == ["01 Sep 2026 to 30 Nov 2026 (90 MiB)",
                                             "01 Jun 2026 to 31 Aug 2026 (91 MiB)"]
    notes = [s.run().note for s in first.more]
    assert notes[0].startswith(f"{W2}: 12 filings (8 standing)")
    assert sec.paths and not any(os.path.exists(p) for p in sec.paths)   # the zips are gone
    assert svc.plan()[0].run().note == "0 13F windows to read (3 listed, 2 read)"
    eight = svc.plan(eight=True)[0].run()
    assert [s.label.split(" (")[0] for s in eight.more] == ["01 Mar 2026 to 31 May 2026"]
    # A CUSIP mapped since: held in both quarters, no rows, so both are read again.
    mapped(db, [(OTHER, "OTHCO")], at=READ_AT + timedelta(days=1))
    again = svc.plan()[0].run()
    assert len(again.more) == 2
    for step in again.more:
        step.run()
    assert svc.view("OTHCO").holders[0].shares == 120
    store = HoldersStore(db)
    msft = {t.period: t.shares for t in store.totals([MSFT_C])}
    assert msft["2026-09-30"] == 3250                            # read again, counted once
    store.close()


def test_a_window_that_cant_be_read_is_noted_and_an_sec_error_stops(tmp_path):
    sec = FakeSec({W2: b"not a zip", W1: q2()})
    db = tmp_path / "store.db"
    svc = service(db, sec=sec)
    steps = svc.plan()[0].run().more
    with pytest.raises(ThirteenFError) as bad:
        steps[0].run()
    assert not fatal(bad.value) and fatal(SecError("offline")) and fatal(ValueError("no plan"))
    assert sec.paths and not any(os.path.exists(p) for p in sec.paths)


def test_fetch_fund_holdings_maps_the_funds_cusips(tmp_path):
    class Funds:
        report = FundHoldings("SPY", 884394, "", "SPDR S&P 500 ETF TRUST", "2026-09-30", "A-1",
                              "2026-11-25", 1e9, (
                                  FundLine("MICROSOFT CORP", cusip=MSFT_C, balance=10, units="NS",
                                           pct=0.6, asset_cat="EC"),
                                  FundLine("APPLE INC", cusip=AAPL_C, balance=10, units="NS",
                                           pct=0.4, asset_cat="EC"),
                                  FundLine("A BOND", cusip=OTHER, balance=10, units="PA",
                                           pct=0.01, asset_cat="DBT")))
        asked: list = []

        def holdings(self, fund, refresh=False):
            self.asked.append((fund, refresh))
            return self.report

        def stored(self, fund):
            return self.report if fund == "SPY" else None

    class Figi:
        def map_ids(self, idents):
            names = {MSFT_C: "MSFT", AAPL_C: "AAPL"}
            return {i: FigiMatch(i, names[i]) for i in idents}

    db = tmp_path / "store.db"
    store = MarketStore(db)
    store.save_cusips([CusipTicker(MSFT_C, "MSFT", "", "", READ_AT)])     # fresh: not due
    funds = Funds()
    maps = CusipMapService(store, funds, Figi(), now=lambda: READ_AT)
    with pytest.raises(LookupError):
        maps.fund_steps(" ")
    first, second = maps.fund_steps("spy")
    assert (first.label, second.label) == ("SPY's N-PORT", "SPY's identifiers to map")
    assert first.run().note == "SPY: 3 holdings as of 2026-09-30" and funds.asked == [("SPY", True)]
    plan = second.run()
    assert plan.note == "1 of 2 identifiers to map"              # equity only; MSFT is fresh
    assert plan.more[0].run().note == "OpenFIGI: 1 of 1 mapped"
    assert store.cusips()[AAPL_C].ticker == "AAPL"
    assert map_fatal(SecError("offline")) and map_fatal(LookupError("no fund"))
    assert not map_fatal(RuntimeError("OpenFIGI hiccup"))
    store.close()


# ------------------------------------------------------------ the download
def test_the_download_streams_to_a_file_with_its_hash_and_says_whats_wrong():
    import hashlib
    import urllib.error

    from quant_hub.providers.sec_edgar import SecClient

    payload = bytes(range(256)) * 50

    class Response(io.BytesIO):
        headers: dict = {}

    asked = []

    def opener(request, timeout):
        asked.append((request.full_url, dict(request.header_items())))
        if request.full_url.endswith("missing.zip"):
            raise urllib.error.HTTPError(request.full_url, 404, "Not Found", {}, None)
        return Response(payload)

    client = SecClient("Test Person test@example.com", opener=opener, sleep=lambda s: None)
    target = io.BytesIO()
    size, sha = client.download("https://www.sec.gov/files/w.zip", target, chunk=1000)
    assert (size, sha, target.getvalue()) == (len(payload), hashlib.sha256(payload).hexdigest(),
                                              payload)
    assert asked[0][1] == {"User-agent": "Test Person test@example.com"}    # no gzip asked for
    with pytest.raises(SecError, match=r"no file at https://www.sec.gov/files/missing.zip"):
        client.download("https://www.sec.gov/files/missing.zip", io.BytesIO())

    class Full(io.BytesIO):
        def write(self, block):
            raise OSError("No space left on device")

    with pytest.raises(OSError, match="No space left") as full:
        client.download("https://www.sec.gov/files/w.zip", Full())
    assert not isinstance(full.value, SecError)
