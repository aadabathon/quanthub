"""The SEC's quarterly insider files (S4b, D147), following
``providers/sec_insider_datasets.py``'s validation plan. Every file here is
synthetic, in the SEC's layout: tab-separated, DD-MON-YYYY dates, "F2, F1"
footnote ids, and the box spelled every way the SEC's own file spells it.
"""

import io
import sqlite3
import zipfile
from datetime import date, datetime

import pytest

from quant_hub.data.insiders import across, effective
from quant_hub.providers.sec_insider_datasets import (
    LISTING_URL,
    SOURCE,
    DataSetError,
    Quarter,
    listing,
    parse_quarter,
)
from quant_hub.services.fundamentals import FundamentalsService
from quant_hub.services.insiders import HISTORY_YEARS, InsiderService, fatal
from quant_hub.storage.fundamentals_store import FundamentalsStore
from quant_hub.storage.insider_store import InsiderStore
from quant_hub.storage.schema import SCHEMA_VERSION, prepare_store
from test_insiders import recorded

NOW = datetime(2026, 12, 3, 12, 0)
TODAY = date(2026, 12, 3)
SUBMISSION = ("ACCESSION_NUMBER", "FILING_DATE", "PERIOD_OF_REPORT", "DATE_OF_ORIG_SUB",
              "NO_SECURITIES_OWNED", "NOT_SUBJECT_SEC16", "FORM3_HOLDINGS_REPORTED",
              "FORM4_TRANS_REPORTED", "DOCUMENT_TYPE", "ISSUERCIK", "ISSUERNAME",
              "ISSUERTRADINGSYMBOL", "REMARKS", "AFF10B5ONE")
OWNER = ("ACCESSION_NUMBER", "RPTOWNERCIK", "RPTOWNERNAME", "RPTOWNER_RELATIONSHIP",
         "RPTOWNER_TITLE", "RPTOWNER_TXT", "RPTOWNER_STREET1", "RPTOWNER_STREET2",
         "RPTOWNER_CITY", "RPTOWNER_STATE", "RPTOWNER_ZIPCODE", "RPTOWNER_STATE_DESC",
         "FILE_NUMBER")
TRANS = ("ACCESSION_NUMBER", "NONDERIV_TRANS_SK", "SECURITY_TITLE", "SECURITY_TITLE_FN",
         "TRANS_DATE", "TRANS_DATE_FN", "DEEMED_EXECUTION_DATE", "DEEMED_EXECUTION_DATE_FN",
         "TRANS_FORM_TYPE", "TRANS_CODE", "EQUITY_SWAP_INVOLVED", "EQUITY_SWAP_TRANS_CD_FN",
         "TRANS_TIMELINESS", "TRANS_TIMELINESS_FN", "TRANS_SHARES", "TRANS_SHARES_FN",
         "TRANS_PRICEPERSHARE", "TRANS_PRICEPERSHARE_FN", "TRANS_ACQUIRED_DISP_CD",
         "TRANS_ACQUIRED_DISP_CD_FN", "SHRS_OWND_FOLWNG_TRANS", "SHRS_OWND_FOLWNG_TRANS_FN",
         "VALU_OWND_FOLWNG_TRANS", "VALU_OWND_FOLWNG_TRANS_FN", "DIRECT_INDIRECT_OWNERSHIP",
         "DIRECT_INDIRECT_OWNERSHIP_FN", "NATURE_OF_OWNERSHIP", "NATURE_OF_OWNERSHIP_FN")
NOTES = ("ACCESSION_NUMBER", "FOOTNOTE_ID", "FOOTNOTE_TXT")


def table(columns, rows) -> bytes:
    lines = ["\t".join(columns)] + ["\t".join(str(row.get(c, "")) for c in columns)
                                    for row in rows]
    return ("\n".join(lines) + "\n").encode("utf-8")


def sub(accession, filed, period, form="4", issuer=100, name="ACME CORP", symbol="ACME",
        box="", original="", remarks=""):
    return {"ACCESSION_NUMBER": accession, "FILING_DATE": filed, "PERIOD_OF_REPORT": period,
            "DATE_OF_ORIG_SUB": original, "DOCUMENT_TYPE": form, "ISSUERCIK": issuer,
            "ISSUERNAME": name, "ISSUERTRADINGSYMBOL": symbol, "REMARKS": remarks,
            "AFF10B5ONE": box}


def owner(accession, cik, name, relationship, title=""):
    return {"ACCESSION_NUMBER": accession, "RPTOWNERCIK": cik, "RPTOWNERNAME": name,
            "RPTOWNER_RELATIONSHIP": relationship, "RPTOWNER_TITLE": title}


def trans(accession, sk, code, day, shares, price, ad="A", fn=""):
    return {"ACCESSION_NUMBER": accession, "NONDERIV_TRANS_SK": sk,
            "SECURITY_TITLE": "Common Stock", "TRANS_DATE": day, "TRANS_CODE": code,
            "TRANS_SHARES": shares, "TRANS_PRICEPERSHARE": price, "TRANS_PRICEPERSHARE_FN": fn,
            "TRANS_ACQUIRED_DISP_CD": ad, "SHRS_OWND_FOLWNG_TRANS": 100,
            "DIRECT_INDIRECT_OWNERSHIP": "D"}


def quarter_zip(subs, owners, lines, notes, drop=()) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for name, columns, rows in (("SUBMISSION", SUBMISSION, subs),
                                    ("REPORTINGOWNER", OWNER, owners),
                                    ("NONDERIV_TRANS", TRANS, lines),
                                    ("FOOTNOTES", NOTES, notes)):
            if name not in drop:
                z.writestr(f"{name}.tsv", table(columns, rows))
        z.writestr("FORM_345_metadata.json", "{}")
    return buffer.getvalue()


def q3() -> bytes:
    """Four companies' filings, July to September 2026."""
    return quarter_zip(
        [sub("A1", "05-AUG-2026", "03-AUG-2026", box="true"),
         sub("A2", "11-SEP-2026", "10-SEP-2026", box="0"),
         sub("A3", "16-JUL-2026", "15-JUL-2026", issuer=200, name="A NONTRADED FUND",
             symbol="NONE"),
         sub("A4", "20-SEP-2026", "03-AUG-2026", form="4/A", box="1", original="05-AUG-2026"),
         sub("A5", "02-JUL-2026", "01-JUL-2026", issuer=300, name="GRANTS ONLY", symbol="GO"),
         sub("A6", "04-SEP-2026", "02-SEP-2026", box="false"),
         sub("A7", "08-SEP-2026", "05-SEP-2026", issuer=400, name="TWO SELLERS", symbol="TS",
             remarks="Sales under a Rule 10b5-1 plan adopted in May.")],
        [owner("A1", 2001, "Doe Jane", "Director,Officer", "CEO"),
         owner("A2", 2002, "Roe Rick", "Officer", "CFO"),
         owner("A3", 3001, "Fund Director", "Director"),
         owner("A4", 2001, "Doe Jane", "Director,Officer", "CEO"),
         owner("A5", 5001, "Grantee", "Officer", "VP"),
         owner("A6", 2003, "Big Holder LP", "TenPercentOwner"),
         owner("A6", 2004, "Big Holder GP", "TenPercentOwner"),
         owner("A7", 4001, "Seller One", "Director")],
        [trans("A1", 1, "P", "03-AUG-2026", 1000, 10.5, fn="F2, F1"),
         trans("A1", 2, "A", "03-AUG-2026", 500, 0),
         trans("A2", 1, "S", "10-SEP-2026", 500, 12, ad="D"),
         trans("A3", 1, "P", "15-JUL-2026", 100, 10),
         trans("A4", 1, "P", "03-AUG-2026", 1000, 10.5, fn="F1"),
         trans("A5", 1, "M", "01-JUL-2026", 50, 5),
         trans("A6", 1, "P", "02-SEP-2026", 2000, 11),
         trans("A6", 2, "P", "2026-09-02", 1, 11),                 # not the SEC's date format
         trans("A7", 1, "S", "05-SEP-2026", 300, 20, ad="D")],
        [{"ACCESSION_NUMBER": "A1", "FOOTNOTE_ID": "F1",
          "FOOTNOTE_TXT": "A weighted average of prices from $10.40 to $10.60."},
         {"ACCESSION_NUMBER": "A1", "FOOTNOTE_ID": "F2",
          "FOOTNOTE_TXT": "Bought under a Rule 10b5-1 trading plan."},
         {"ACCESSION_NUMBER": "A4", "FOOTNOTE_ID": "F1",
          "FOOTNOTE_TXT": "Amended to correct the price; under a 10b5-1 plan."},
         {"ACCESSION_NUMBER": "A5", "FOOTNOTE_ID": "F1",
          "FOOTNOTE_TXT": "Under a 10b5-1 plan, but an exercise."}])


# ---------------------------------------------------------------- listing
LISTING_HTML = """<table><tr><th>File</th><th>Format</th><th>Size</th></tr>
<tr><td><a href="/files/datastandardsinnovation/data/insider-transactions-data-sets/2026q3_form345.zip">2026 Q3 345</a></td><td>ZIP</td><td>8.26 MB</td></tr>
<tr><td><a href="/files/structureddata/data/insider-transactions-data-sets/2023q4_form345.zip">2023 Q4 345</a></td><td>ZIP</td><td>9.1 MB</td></tr>
<tr><td><a href="https://www.sec.gov/files/structureddata/data/insider-transactions-data-sets/2006q1_form345.zip">2006 Q1 345</a></td><td>16.51 MB</td></tr>
<tr><td><a href="/files/other.pdf">the readme</a></td><td>PDF</td></tr>
<tr><td><a href="/files/structureddata/data/insider-transactions-data-sets/2023q4_form345.zip">again</a></td></tr>
</table>"""   # noqa: E501 (a page's rows as the SEC writes them)


def test_the_listing_reads_both_folders_newest_first():
    quarters = listing(LISTING_HTML)
    assert [q.key for q in quarters] == ["2026q3", "2023q4", "2006q1"]
    assert quarters[0].url == ("https://www.sec.gov/files/datastandardsinnovation/data/"
                               "insider-transactions-data-sets/2026q3_form345.zip")
    assert "/files/structureddata/" in quarters[1].url
    assert [q.size_mb for q in quarters] == [8.26, 9.1, 16.51]
    assert quarters[0].label == "2026 Q3" and quarters[0].last_day == "2026-09-30"
    assert Quarter(2026, 1).last_day == "2026-03-31" and Quarter(2026, 2).last_day == "2026-06-30"
    assert listing("<p>nothing here</p>") == []


# ---------------------------------------------------------------- parsing
def test_a_quarter_keeps_open_market_filings_and_their_plan_footnotes():
    imported = parse_quarter(q3())
    kept = {f.accession: f for f in imported.filings}
    assert set(kept) == {"A1", "A2", "A3", "A4", "A6", "A7"}           # A5: a grant only
    assert (imported.submissions, imported.lines, imported.kept_lines) == (7, 9, 6)
    assert imported.skipped == 1 and imported.issuers == 3             # A6's bad date
    a1 = kept["A1"]
    assert (a1.filed, a1.period, a1.box, a1.source) == ("2026-08-05", "2026-08-03", True, SOURCE)
    assert [(ln.code, ln.shares, ln.price, ln.footnotes) for ln in a1.lines] == [
        ("P", 1000, 10.5, ("F2", "F1"))]
    assert a1.footnotes == (("F2", "Bought under a Rule 10b5-1 trading plan."),)   # F1 dropped
    assert a1.owners[0].roles == "Director, Officer: CEO"
    assert [kept[a].box for a in ("A2", "A3", "A4", "A6")] == [False, None, True, False]
    assert kept["A4"].original == "2026-08-05" and kept["A4"].amendment
    assert kept["A6"].owner_key == (2003, 2004) and kept["A6"].owners[0].roles == "10% owner"
    assert kept["A3"].symbol == "NONE"


def test_skipped_accessions_and_files_that_arent_the_secs():
    assert {f.accession for f in parse_quarter(q3(), skip={"A2", "A7"}).filings} == {
        "A1", "A3", "A4", "A6"}
    with pytest.raises(DataSetError, match="not a zip"):
        parse_quarter(b"<html>")
    with pytest.raises(DataSetError, match="no FOOTNOTES table"):
        parse_quarter(quarter_zip([], [], [], [], drop=("FOOTNOTES",)))


# ---------------------------------------------------------- across companies
def test_across_ranks_by_buyers_and_counts_an_amendment_once():
    filings = parse_quarter(q3()).filings
    rows = across(filings, date(2026, 6, 30), date(2026, 9, 30))
    assert [(r.cik, r.buyers, r.sellers) for r in rows] == [
        (100, 2, 1), (200, 1, 0), (400, 0, 1)]
    acme = rows[0]
    # A4 replaces A1: one $10,500 purchase, not two; the joint A6 holders count once.
    assert acme.bought == pytest.approx(10_500 + 22_000) and acme.sold == 6_000
    assert acme.planned_share == 0.0 and acme.unknown_share == 0.0      # A2's box is "0"
    assert rows[2].planned_share == 1.0                                 # A7's remarks say so
    assert across(filings, date(2026, 9, 5), date(2026, 9, 30))[0].cik == 100
    assert [r.cik for r in across(filings, date(2026, 9, 10), date(2026, 9, 30))] == []


# ------------------------------------------------------------------ store
def test_xml_wins_and_amendments_find_originals_in_earlier_quarters(tmp_path):
    store = InsiderStore(tmp_path / "s.db")
    original = parse_quarter(q3(), skip={"A4"}).filings                 # "an earlier quarter"
    store.save([f for f in original if f.accession == "A1"], NOW)
    store.save([f for f in parse_quarter(q3()).filings if f.accession == "A4"], NOW)
    found = store.activity_between("2026-07-31", "2026-08-31")
    assert sorted(f.accession for f in found) == ["A1", "A4"]
    assert effective(found).replaced == {"A4": "A1"}
    xml = recorded("0000789019-26-000232")
    store.save([xml], NOW)
    assert store.xml_accessions() == {"0000789019-26-000232"}
    store.record_quarter("2026q3", "https://x", NOW, "sha", 6, 7)
    assert store.quarters() == {"2026q3": (NOW, 6, 7)}
    store.close()


def test_version_19_gains_the_quarters_table_and_the_date_index(tmp_path):
    from test_schema import clock, seeded_store
    from test_schema import rows as sql_rows
    old, new = tmp_path / "old.db", tmp_path / "new.db"
    seeded_store(old, version=19)
    with sqlite3.connect(old) as conn:                 # a v19 file has S4a's tables
        from quant_hub.storage.insider_store import V19_TABLES
        for statement in V19_TABLES:
            conn.execute(statement)
    result = prepare_store(old, clock)
    assert (result.migrated_from, result.version) == (19, SCHEMA_VERSION)
    assert result.backup.is_file()
    prepare_store(new, clock)
    InsiderStore(new).close()
    sql = ("SELECT type, name, sql FROM sqlite_master WHERE name IN ('insider_datasets', "
           "'insider_transactions_by_date') ORDER BY name")
    shapes = [sql_rows(p, sql) for p in (old, new)]
    assert shapes[0] == shapes[1] and len(shapes[0]) == 2


# ---------------------------------------------------------------- service
class FakeSec:
    def __init__(self):
        self.asked = []

    def tickers(self):
        return {"ACME": (100, "ACME CORP")}

    def get(self, url):
        self.asked.append(url)
        if url == LISTING_URL:
            return LISTING_HTML.encode()
        if "2026q3" in url:
            return q3()
        if "2023q4" in url:
            return quarter_zip([sub("B1", "10-NOV-2023", "08-NOV-2023", box="")],
                               [owner("B1", 2001, "Doe Jane", "Director")],
                               [trans("B1", 1, "P", "08-NOV-2023", 10, 9)], [])
        return b"not a zip"


@pytest.fixture
def service(tmp_path):
    db = tmp_path / "s.db"
    prepare_store(db)
    fstore, istore = FundamentalsStore(db), InsiderStore(db)
    fstore.save_tickers({"ACME": (100, "ACME CORP"), "ACMW": (100, "ACME CORP"),
                         "TS": (400, "TWO SELLERS")}, NOW)
    fake = FakeSec()
    fundamentals = FundamentalsService(fstore, "Test test@example.com",
                                       client_factory=lambda _i: fake, now=lambda: NOW)
    svc = InsiderService(istore, fundamentals, "Test test@example.com",
                         client_factory=lambda _i: fake, now=lambda: NOW, today=lambda: TODAY)
    yield svc, fake, istore
    fstore.close()
    istore.close()


def run(steps):
    notes, queue, errors = [], list(steps), []
    while queue:
        step = queue.pop(0)
        try:
            result = step.run()
        except Exception as exc:          # the chain notes a non-fatal failure and goes on
            assert not fatal(exc)
            errors.append(str(exc))
            continue
        notes.append(result.note)
        queue[:0] = list(result.more)
    return notes, errors


def test_history_loads_three_years_newest_first_and_resumes(service):
    svc, fake, store = service
    notes, errors = run(svc.plan_history())
    assert HISTORY_YEARS == 3 and errors == []
    assert notes[0] == "2 quarterly files to load (3 listed, 0 loaded)"     # 2006 is too old
    assert notes[1] == "2026 Q3: 6 filings with 6 open-market lines from 3 companies"
    assert notes[2] == "2023 Q4: 1 filings with 1 open-market lines from 1 companies"
    assert set(store.quarters()) == {"2026q3", "2023q4"}
    again, _ = run(svc.plan_history())
    assert again == ["0 quarterly files to load (3 listed, 2 loaded)"]
    everything, errors = run(svc.plan_history(back_to_2006=True))
    assert everything[0] == "1 quarterly files to load (3 listed, 2 loaded)"
    assert errors == ["not a zip file"]                     # noted, not fatal


def test_the_view_across_companies_maps_tickers_and_filters(service):
    svc, _, _ = service
    run(svc.plan_history())
    view = svc.across(90)
    assert (view.start, view.end) == (date(2026, 7, 2), date(2026, 9, 30))
    assert view.quarters == ("2023q4", "2026q3") and view.has_ticker_map
    assert [(r.cik, r.ticker, r.listed) for r in view.rows] == [(100, "ACME", True),
                                                                 (400, "TS", True)]
    assert view.companies == 3
    every = svc.across(90, listed_only=False)
    assert [(r.cik, r.ticker, r.listed, r.symbol) for r in every.rows][1] == (
        200, "", False, "NONE")
    assert [r.cik for r in svc.across(90, min_buyers=2).rows] == [100]


def test_without_an_identity_no_history(service):
    _, _, istore = service
    blind = InsiderService(istore, FundamentalsService(FundamentalsStore(":memory:"), ""), "")
    with pytest.raises(ValueError, match="SEC identity"):
        blind.plan_history()


# ------------------------------------------------------------------- page
@pytest.fixture
def history_app(tmp_path):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from quant_hub.app import create_app
    from quant_hub.config import AppConfig
    db = tmp_path / "market_data.db"
    prepare_store(db)
    fstore = FundamentalsStore(db)
    fstore.save_tickers({"ACME": (100, "ACME CORP"), "TS": (400, "TWO SELLERS")}, NOW)
    fstore.close()
    istore = InsiderStore(db)
    istore.save(parse_quarter(q3()).filings, NOW)
    istore.record_quarter("2026q3", "https://x", NOW, "sha", 6, 7)
    istore.close()
    app, window = create_app(AppConfig(db_path=db), argv=["test"])
    window.show()
    yield app, window
    from test_gui_smoke import _close
    _close(app, window)


def test_ins_shows_the_view_across_companies_and_opens_one(history_app):
    from test_gui_smoke import wait_for
    app, window = history_app
    page = window.show_page("Insiders")
    wait_for(app, lambda: page.across is not None)
    rows = page.across_rows()
    assert [r[:3] for r in rows] == [["ACME CORP", "ACME", "2"], ["TWO SELLERS", "TS", "0"]]
    assert rows[0][7] == "0%" and rows[1][7] == "100%"
    assert "2 of 3 companies · 1 quarterly file to 2026 Q3" in \
        page._across_card.subtitle.full_text()
    page._across_listed.select.set_current("All")
    wait_for(app, lambda: len(page.across_rows()) == 3)
    assert page.across_rows()[1][1] == "not listed"
    page._across_table.cellDoubleClicked.emit(0, 0)
    assert page._identifier.text() == "ACME"
    wait_for(app, lambda: page.data is not None)          # known only from the quarterly file
    assert page.data.name == "ACME CORP" and page.data.index_fetched_at is None
    assert "quarterly files only" in page._status._text.text()
    assert any(r[9].endswith("data set") for r in page.table_rows())
    page.fetch_history()
    wait_for(app, lambda: not page.fetching)
    assert "SEC identity" in page._progress._text.text()


def test_without_a_ticker_map_every_company_shows_and_it_says_so(tmp_path):
    db = tmp_path / "s.db"
    prepare_store(db)
    fstore, istore = FundamentalsStore(db), InsiderStore(db)
    istore.save(parse_quarter(q3()).filings, NOW)
    istore.record_quarter("2026q3", "https://x", NOW, "sha", 6, 6)
    svc = InsiderService(istore, FundamentalsService(fstore, ""), "", today=lambda: TODAY)
    view = svc.across(90)                               # listed only, by default
    assert not view.has_ticker_map
    assert [r.cik for r in view.rows] == [100, 200, 400] and not any(r.listed for r in view.rows)
    fstore.close()
    istore.close()


# ------------------------------------------------------------- price guard
def guard_filings():
    """One company: three insiders trading near $20, one typing a total into
    the price box; a second whose only filer reports $500,000 a share; a
    third at Berkshire-like prices, vouched for by two other insiders."""
    lines = [trans("G1", 1, "S", "02-SEP-2026", 100, 20.1, ad="D"),
             trans("G2", 1, "S", "03-SEP-2026", 100, 19.9, ad="D"),
             trans("G3", 1, "S", "04-SEP-2026", 100, 20.4, ad="D"),
             trans("G4", 1, "P", "05-SEP-2026", 1000, 20_000.0),          # $20M, not $20K
             trans("H1", 1, "P", "05-SEP-2026", 5_000_000, 500_000.0),
             trans("H2", 1, "P", "06-SEP-2026", 1_000, 499_000.0),
             trans("K1", 1, "S", "07-SEP-2026", 10, 740_000.0, ad="D"),
             trans("K2", 1, "S", "08-SEP-2026", 10, 745_000.0, ad="D"),
             trans("K3", 1, "S", "09-SEP-2026", 10, 742_000.0, ad="D")]
    subs = ([sub(a, "10-SEP-2026", "05-SEP-2026") for a in ("G1", "G2", "G3", "G4")]
            + [sub(a, "10-SEP-2026", "05-SEP-2026", issuer=500, name="SHELL", symbol="SH")
               for a in ("H1", "H2")]
            + [sub(a, "10-SEP-2026", "07-SEP-2026", issuer=600, name="BIG A", symbol="BA")
               for a in ("K1", "K2", "K3")])
    owners = [owner(a, 7000 + i, f"Insider {i}", "Director") for i, a in
              enumerate(("G1", "G2", "G3", "G4", "K1", "K2", "K3"))]
    owners += [owner("H1", 8000, "Shell Holder", "TenPercentOwner"),
               owner("H2", 8000, "Shell Holder", "TenPercentOwner")]
    return parse_quarter(quarter_zip(subs, owners, lines, [])).filings


def test_the_guard_sets_aside_typed_totals_but_keeps_true_high_prices():
    from quant_hub.data.insiders import implausible_prices, totals
    filings = guard_filings()
    assert implausible_prices(filings) == {("G4", 1), ("H1", 1), ("H2", 1)}
    rows = {r.cik: r for r in across(filings, date(2026, 8, 31), date(2026, 9, 30))}
    assert rows[100].set_aside == 1 and rows[100].bought == 0.0
    assert rows[100].sold == pytest.approx(100 * (20.1 + 19.9 + 20.4))
    assert rows[500].set_aside == 2 and rows[500].bought == 0.0 and rows[500].buyers == 1
    assert rows[600].set_aside == 0 and rows[600].sold == pytest.approx(10 * 2_227_000)
    t = totals([f for f in filings if f.issuer_cik == 100], date(2026, 9, 30), 3)
    assert (t.purchases, t.set_aside, t.bought, t.unpriced) == (1, 1, 0.0, 0)


def test_a_company_known_only_from_the_quarterly_files_opens_by_cik_or_symbol(service):
    svc, _, _ = service
    run(svc.plan_history())
    by_cik, by_symbol = svc.load("100"), svc.load("acme")
    assert by_cik.cik == by_symbol.cik == 100 and by_cik.name == "ACME CORP"
    assert by_cik.ticker == "ACME" and by_cik.index_fetched_at is None and by_cik.missing == 0
    assert by_cik.counted.replaced == {"A4": "A1"}
    assert svc.load("200").ticker is None                 # "NONE" as filed: no ticker
    with pytest.raises(ValueError):
        svc.load("999")
