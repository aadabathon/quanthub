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
from collections import Counter
from dataclasses import replace
from datetime import date, timedelta

import pandas as pd
import pytest

from holders_fixtures import (
    AAPL_C,
    INFOTABLE,
    MSFT_C,
    MSFT_OLD,
    OTHER,
    READ_AT,
    W1,
    W2,
    FakeSec,
    P,
    Q,
    cover_fact,
    filing,
    imported,
    line,
    mapped,
    q2,
    q3,
    service,
    window_zip,
    write,
)
from quant_hub.data import holders as rules
from quant_hub.data.holders import (
    ADDED,
    CLOSE,
    MEDIAN,
    NEW,
    NOT_COMPARED,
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
from quant_hub.data.share_count import NOT_STORED
from quant_hub.holders import text as command_text
from quant_hub.providers.openfigi import FigiMatch
from quant_hub.providers.sec_13f import (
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
from quant_hub.services.holders import (
    ROWS,
    TOTALS,
    fatal,
)
from quant_hub.services.not_stored import NotStoredError
from quant_hub.storage.bar_store import BarStore, InstrumentKey
from quant_hub.storage.holders_store import HoldersStore
from quant_hub.storage.market_store import CusipTicker, MarketStore
from quant_hub.storage.schema import SCHEMA_VERSION, prepare_store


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
    counts = [cover_fact(date(2026, 4, 20), 3100), cover_fact(date(2026, 7, 20), 3000),
              cover_fact(date(2026, 10, 20), 2900)]
    assert outstanding_for(counts, P) == (rules.Outstanding(3000, date(2026, 7, 20)), "")
    assert outstanding_for(counts, date(2026, 3, 31)) == (None, NOT_STORED)


def test_a_count_from_years_before_the_quarter_isnt_its_shares_outstanding():
    """BRK.B: the newest count in the SEC's facts is class A's from 2011 (D208)."""
    old = cover_fact(date(2011, 4, 29), 941_481)
    outstanding, why = outstanding_for([old], P)
    assert outstanding is None and "from 2011-04-29, too old to use on 2026-09-30" in why
    # A count from after the quarter doesn't rescue it, and a quarter near the count keeps it.
    assert outstanding_for([old, cover_fact(date(2026, 10, 20), 2900)], P)[0] is None
    assert outstanding_for([old], date(2011, 6, 30))[0] == rules.Outstanding(
        941_481, date(2011, 4, 29))
    edge = cover_fact(P - timedelta(days=200), 3000)
    assert outstanding_for([edge], P)[0].shares == 3000
    assert outstanding_for([cover_fact(P - timedelta(days=201), 3000)], P)[0] is None
    assert "ordinary shares" in outstanding_for([replace(edge, form="20-F")], P)[1]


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
    assert (result.migrated_from, result.version) == (21, SCHEMA_VERSION)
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
    assert view.note == "" and view.compared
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


def test_bars_rescaled_by_a_later_split_dont_price_the_quarter(tmp_path):
    svc, db, _ = imported(tmp_path)
    bars = BarStore(db)                            # fetched after a 10-for-1 on 2 November
    days = pd.date_range("2026-09-24", "2026-12-11", freq="B")
    bars.insert_bars(InstrumentKey("MSFT"), "massive", "1 day",
                     pd.DataFrame({"close": [50.0] * len(days)}, index=days))
    bars.close()
    market = MarketStore(db)
    market.save_splits("massive", [Split("MSFT", date(2026, 11, 2), 1, 10)], READ_AT)
    view = svc.view("MSFT")
    assert (view.price.value, view.price.source) == (500.0, MEDIAN)     # not $50 a share
    alpha = next(h for h in view.holders if h.manager == "ALPHA CAPITAL")
    assert alpha.value == 750_000
    # S3's session is as traded, so it still comes first.
    market.save_session("massive", date(2026, 9, 30), [DayRow("MSFT", 1, 1, 1, 505.0, 1e6)],
                        READ_AT)
    market.close()
    assert (svc.view("MSFT").price.value, svc.view("MSFT").price.source) == (505.0, CLOSE)


def test_the_shares_outstanding_are_on_the_quarters_scale(tmp_path):
    svc, db, _ = imported(tmp_path)
    before = svc.view("MSFT")
    market = MarketStore(db)
    # After the cover count of 20 July, before the quarter's end: 3,000 is 6,000.
    market.save_splits("massive", [Split("MSFT", date(2026, 8, 14), 1, 2)], READ_AT)
    market.close()
    view = svc.view("MSFT")
    assert view.figures.outstanding == rules.Outstanding(6000, date(2026, 7, 20))
    assert view.figures.institutional == pytest.approx(3650 / 6000)
    alpha = next(h for h in view.holders if h.manager == "ALPHA CAPITAL")
    assert alpha.share_outstanding == pytest.approx(1500 / 6000)
    # The quarter that ended before the split keeps its own scale.
    assert view.quarters[0].figures.outstanding.shares == 6000
    assert view.quarters[1] == before.quarters[1]


def test_without_the_quarter_before_nobody_is_new(tmp_path):
    svc, _db, _ = imported(tmp_path)
    older = svc.view("MSFT", Q)                      # Q1's holders are never kept
    assert {h.change.kind for h in older.holders} == {NOT_COMPARED} and len(older.holders) == 6
    assert not older.compared and older.completeness.share is None
    assert older.note == ("changes aren't shown: holders are kept for two quarters, and "
                          "2026-03-31's aren't among them")
    assert "0 new" not in command_text(older) and "not compared" in command_text(older)
    # The newest window alone: the late Q2 filing in it isn't Q2.
    alone, _db, _ = imported(tmp_path / "alone", order=(W2,))
    newest = alone.view("MSFT")
    assert {h.change.kind for h in newest.holders} == {NOT_COMPARED} and len(newest.holders) == 5
    assert newest.note == ("changes aren't shown: 2026-06-30's holders haven't been read: press "
                           "Fetch holders")


def test_a_few_late_filings_arent_the_quarter_before(tmp_path):
    # MSFT is mapped after both windows were read, and the fetch that reads them
    # again is stopped after the newest: Q2 has ETA's late restatement alone.
    db = tmp_path / "store.db"
    svc = service(db, sec=FakeSec({W2: q3(), W1: q2()}))
    store = MarketStore(db)
    store.save_cusips([CusipTicker(AAPL_C, "AAPL", "", "", READ_AT - timedelta(days=9))])
    for step in svc.plan()[0].run().more:
        step.run()
    store.save_cusips([CusipTicker(MSFT_C, "MSFT", "", "", READ_AT + timedelta(days=1))])
    store.close()
    again = svc.plan()[0].run().more
    assert len(again) == 2
    again[0].run()
    view = svc.view("MSFT")
    assert {h.change.kind for h in view.holders} == {NOT_COMPARED}
    assert "2026-06-30's holders haven't been read" in view.note
    rest = svc.plan()[0].run().more                    # and the fetch still offers it
    assert [s.label.split(" (")[0] for s in rest] == ["01 Jun 2026 to 31 Aug 2026"]
    rest[0].run()
    assert svc.view("MSFT").compared and svc.plan()[0].run().more == ()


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
    assert [q.figures.no_count for q in later.quarters] == [NOT_STORED] * 2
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


def test_a_window_cut_off_while_read_again_is_offered_again(tmp_path, monkeypatch):
    from quant_hub.services import holders as holders_service
    svc, db, _ = imported(tmp_path)
    whole = svc.view("MSFT")
    store = HoldersStore(db)
    totals = store.totals([MSFT_C])
    monkeypatch.setattr(holders_service, "ROW_BATCH", 1)
    saved = []

    def save_rows(rows, save=svc._store.save_rows):
        saved.append(len(rows))
        if len(saved) > 3:
            raise KeyboardInterrupt                 # the app is closed midway
        return save(rows)

    monkeypatch.setattr(svc._store, "save_rows", save_rows)
    with pytest.raises(KeyboardInterrupt):
        svc.import_window(write(tmp_path, W2, q3()), window_from_name(W2))
    monkeypatch.undo()
    # Most of the quarter's rows are gone, so the window is unread again.
    assert set(store.windows()) == {W1}
    fresh = service(db, sec=FakeSec({W2: q3(), W1: q2()}))
    steps = fresh.plan()[0].run().more
    assert [s.label.split(" (")[0] for s in steps] == ["01 Sep 2026 to 30 Nov 2026"]
    steps[0].run()
    assert fresh.view("MSFT").holders == whole.holders
    assert store.totals([MSFT_C]) == totals         # read three times, counted once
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
