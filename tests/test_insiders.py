"""Insiders (S4a, D146), following ``data/insiders.py``'s validation plan.

Four real MSFT filings are recorded in ``tests/data/insiders`` (fetched in a
browser, whitespace between tags removed; each matched EDGAR's length):
- ``0000789019-26-000232``: the CFO's 2026 sales, the 10b5-1 box ticked;
- ``0001062993-22-019522``: an officer's 2022 sale, before the box;
- ``0001062993-24-019890`` and its 4/A ``0001062993-24-019893``, which
  repeats it (re-filed for a power of attorney).
The rest are synthetic.
"""

import sqlite3
from datetime import date, datetime
from pathlib import Path

import pytest

from quant_hub.data.filings import profile_from_submissions
from quant_hub.data.insiders import (
    NOT_PLANNED,
    PLANNED,
    UNKNOWN,
    Owner,
    OwnershipFiling,
    effective,
    monthly,
    months_before,
    planned,
    totals,
)
from quant_hub.providers.sec_edgar import SecError
from quant_hub.providers.sec_insiders import (
    OwnershipError,
    document_url,
    parse_ownership,
    raw_document,
)
from quant_hub.services.fundamentals import FundamentalsService
from quant_hub.services.insiders import NO_IDENTITY, STEP_SIZE, InsiderService, fatal
from quant_hub.storage.fundamentals_store import FundamentalsStore
from quant_hub.storage.insider_store import InsiderStore
from quant_hub.storage.schema import SCHEMA_VERSION, prepare_store
from test_filings import submissions

DATA = Path(__file__).parent / "data" / "insiders"
CFO, OFFICER_2022 = "0000789019-26-000232", "0001062993-22-019522"
ORIGINAL, AMENDMENT = "0001062993-24-019890", "0001062993-24-019893"
FILED = {CFO: ("2026-11-10", "2026-11-10T22:31:05.000Z"),
         OFFICER_2022: ("2022-09-13", "2022-09-13T20:05:11.000Z"),
         ORIGINAL: ("2024-12-02", "2024-12-02T23:02:19.000Z"),
         AMENDMENT: ("2024-12-02", "2024-12-02T23:25:15.000Z")}
NOW = datetime(2026, 12, 2, 18, 0)
TODAY = date(2026, 12, 2)


def recorded(accession: str) -> OwnershipFiling:
    filed, accepted = FILED[accession]
    return parse_ownership((DATA / f"{accession}.xml").read_bytes(), accession, filed, accepted)


def ownership_xml(form="4", period="2026-11-02", owners=((1001, "Fund LP", False, False, ""),),
                  lines=(), box=None, original="", remarks="", footnotes=(), ten_percent=True):
    """A synthetic ownership document. ``lines``: (code, date, shares,
    price, "A"/"D", derivative, footnote ids)."""
    def owner(cik, name, director, officer, title):
        return (f"<reportingOwner><reportingOwnerId><rptOwnerCik>{cik:010d}</rptOwnerCik>"
                f"<rptOwnerName>{name}</rptOwnerName></reportingOwnerId>"
                f"<reportingOwnerRelationship><isDirector>{int(director)}</isDirector>"
                f"<isOfficer>{int(officer)}</isOfficer>"
                f"<isTenPercentOwner>{int(ten_percent)}</isTenPercentOwner>"
                f"<officerTitle>{title}</officerTitle></reportingOwnerRelationship>"
                "</reportingOwner>")

    def line(code, day, shares, price, ad, derivative, notes):
        tag = "derivativeTransaction" if derivative else "nonDerivativeTransaction"
        refs = "".join(f'<footnoteId id="{n}"/>' for n in notes)
        return (f"<{tag}><securityTitle><value>Common Stock</value></securityTitle>"
                f"<transactionDate><value>{day}</value></transactionDate>"
                f"<transactionCoding><transactionCode>{code}</transactionCode></transactionCoding>"
                f"<transactionAmounts><transactionShares><value>{shares}</value>"
                f"</transactionShares><transactionPricePerShare><value>{price}</value>{refs}"
                f"</transactionPricePerShare><transactionAcquiredDisposedCode><value>{ad}"
                "</value></transactionAcquiredDisposedCode></transactionAmounts>"
                "<postTransactionAmounts><sharesOwnedFollowingTransaction><value>100</value>"
                "</sharesOwnedFollowingTransaction></postTransactionAmounts>"
                "<ownershipNature><directOrIndirectOwnership><value>I</value>"
                "</directOrIndirectOwnership><natureOfOwnership><value>By fund</value>"
                f"</natureOfOwnership></ownershipNature></{tag}>")
    rows = [line(*ln) for ln in lines]
    plain = "".join(r for r, ln in zip(rows, lines, strict=True) if not ln[5])
    deriv = "".join(r for r, ln in zip(rows, lines, strict=True) if ln[5])
    return ('<?xml version="1.0"?><ownershipDocument><schemaVersion>X0609</schemaVersion>'
            f"<documentType>{form}</documentType><periodOfReport>{period}</periodOfReport>"
            + (f"<dateOfOriginalSubmission>{original}</dateOfOriginalSubmission>"
               if original else "")
            + "<issuer><issuerCik>0000789019</issuerCik><issuerName>MICROSOFT CORP</issuerName>"
            "<issuerTradingSymbol>MSFT</issuerTradingSymbol></issuer>"
            + "".join(owner(*o) for o in owners)
            + (f"<aff10b5One>{int(box)}</aff10b5One>" if box is not None else "")
            + f"<nonDerivativeTable>{plain}</nonDerivativeTable>"
            + f"<derivativeTable>{deriv}</derivativeTable>"
            + "<footnotes>" + "".join(f'<footnote id="{i}">{t}</footnote>' for i, t in footnotes)
            + "</footnotes>" + (f"<remarks>{remarks}</remarks>" if remarks else "")
            + "</ownershipDocument>").encode()


def synthetic(accession, filed, **kw) -> OwnershipFiling:
    return parse_ownership(ownership_xml(**kw), accession, filed)


# ---------------------------------------------------------------- parsing
def test_the_cfos_planned_sales_as_filed():
    f = recorded(CFO)
    assert (f.form, f.issuer_cik, f.symbol, f.period, f.box) == ("4", 789019, "MSFT",
                                                                 "2026-11-09", True)
    assert (f.filed, f.accepted) == FILED[CFO]
    assert f.owners == (Owner(1576843, "Hood Amy", officer=True,
                              title="EVP, Chief Financial Officer"),)
    assert f.owners[0].roles == "Officer: EVP, Chief Financial Officer"
    assert [(ln.code, ln.shares, ln.price, ln.acquired, ln.after, ln.footnotes)
            for ln in f.lines] == [("S", 5912, 544.2359, False, 549484.427, ("F1",)),
                                   ("S", 1393, 544.9467, False, 548091.427, ("F2",))]
    assert f.lines[0].value == pytest.approx(5912 * 544.2359)
    assert "ranging from $543.78 to $544.77" in f.footnote("F1")
    assert f.remarks.startswith("The sales reported on this Form 4 were made pursuant to a Rule "
                                "10b5-1 trading plan")
    assert all(planned(f, ln) == PLANNED for ln in f.lines)


def test_a_2022_sale_has_no_box_and_its_holdings_are_skipped():
    f = recorded(OFFICER_2022)
    assert f.box is None and not f.remarks and not f.footnotes
    assert len(f.lines) == 1 and f.lines[0].open_market       # the two GRAT holdings skipped
    assert planned(f, f.lines[0]) == UNKNOWN


def test_the_amendment_carries_its_original_date_and_repeats_the_line():
    original, amendment = recorded(ORIGINAL), recorded(AMENDMENT)
    assert (amendment.form, amendment.original, amendment.box) == ("4/A", "2024-12-02", False)
    assert amendment.lines == original.lines and amendment.owner_key == original.owner_key
    assert planned(original, original.lines[0]) == NOT_PLANNED
    assert not original.lines[0].open_market                   # F: tax withholding


def test_the_raw_document_and_its_address():
    assert raw_document("xslF345X06/form4.xml") == "form4.xml"
    assert raw_document("xslF345X05/form4a.xml") == "form4a.xml"
    assert raw_document("wf-form4_1.xml") == "wf-form4_1.xml"
    assert document_url(789019, CFO, "xslF345X06/form4.xml") == (
        "https://www.sec.gov/Archives/edgar/data/789019/000078901926000232/form4.xml")


def test_a_joint_filing_with_a_derivative_line():
    f = synthetic("j-1", "2026-11-04", owners=((1001, "Fund LP", False, False, ""),
                                               (1002, "Fund GP LLC", False, False, "")),
                  lines=(("P", "2026-11-02", 1000, 50.0, "A", False, ()),
                         ("M", "2026-11-02", 10, 0, "A", True, ())))
    assert f.who == "Fund LP, with 1 other" and f.owner_key == (1001, 1002)
    assert [ln.derivative for ln in f.lines] == [False, True]
    assert f.lines[0].open_market and not f.lines[1].open_market
    assert f.lines[0].direct is False and f.lines[0].nature == "By fund"
    assert f.lines[1].value is None                            # no price
    assert f.owners[0].roles == "10% owner"


@pytest.mark.parametrize("payload, match", [
    (b"not xml", "not XML"),
    (b"<edgarSubmission/>", "not an ownership document"),
    (b"<ownershipDocument><issuer/></ownershipDocument>", "no issuer CIK"),
])
def test_a_document_that_cant_be_read_says_why(payload, match):
    with pytest.raises(OwnershipError, match=match):
        parse_ownership(payload, "x-1", "2026-11-04")


# ---------------------------------------------------------- planned rule
@pytest.mark.parametrize("box, remarks, footnote, state", [
    (True, "", "", PLANNED),
    (None, "Sales made pursuant to a Rule 10b5-1 trading plan.", "", PLANNED),
    (None, "", "Sold under a 10b5 - 1 plan adopted in May.", PLANNED),
    (False, "", "Pursuant to Rule 10b5-1.", PLANNED),
    (None, "These sales were not made pursuant to a Rule 10b5-1 plan.", "", UNKNOWN),
    (False, "", "", NOT_PLANNED),
    (None, "", "", UNKNOWN),
])
def test_planned_or_not(box, remarks, footnote, state):
    f = synthetic("p-1", "2026-11-04", lines=(("S", "2026-11-02", 10, 5.0, "D", False, ("F1",)),),
                  box=box, remarks=remarks, footnotes=(("F1", footnote),) if footnote else ())
    assert planned(f, f.lines[0]) == state


# --------------------------------------------------------- amendment rule
def test_the_recorded_amendment_replaces_its_original():
    counted = effective([recorded(AMENDMENT), recorded(ORIGINAL), recorded(CFO)])
    assert counted.replaced == {AMENDMENT: ORIGINAL} and counted.unmatched == ()
    assert [f.accession for f in counted.filings] == [AMENDMENT, CFO]


def test_an_unmatched_amendment_counts_and_the_latest_candidate_is_replaced():
    first = synthetic("a-1", "2026-11-03", period="2026-11-02",
                      lines=(("P", "2026-11-02", 100, 10.0, "A", False, ()),))
    second = synthetic("a-2", "2026-11-03", period="2026-11-02",
                       lines=(("P", "2026-11-02", 50, 10.0, "A", False, ()),))
    fix = synthetic("a-3", "2026-11-05", form="4/A", period="2026-11-02", original="2026-11-03",
                    lines=(("P", "2026-11-02", 60, 10.0, "A", False, ()),))
    stray = synthetic("a-4", "2026-11-06", form="4/A", period="2026-10-01", original="2026-10-02")
    again = synthetic("a-5", "2026-11-07", form="4/A", period="2026-11-02", original="2026-11-03",
                      lines=(("P", "2026-11-02", 70, 10.0, "A", False, ()),))
    counted = effective([fix, stray, first, second, again])
    assert counted.replaced == {"a-3": "a-2", "a-5": "a-3"} and counted.unmatched == ("a-4",)
    assert [f.accession for f in counted.filings] == ["a-1", "a-4", "a-5"]


# ----------------------------------------------------------------- totals
def test_totals_count_open_market_once_by_owner_set():
    joint = ((1001, "Fund LP", False, False, ""), (1002, "Fund GP LLC", False, False, ""))
    filings = [
        synthetic("t-1", "2026-11-04", owners=joint,
                  lines=(("P", "2026-11-02", 1000, 50.0, "A", False, ()),
                         ("P", "2026-11-03", 1000, 51.0, "A", False, ()))),
        synthetic("t-2", "2026-10-02", owners=((2001, "A Director", True, False, ""),),
                  lines=(("S", "2026-10-01", 200, 100.0, "D", False, ()),
                         ("A", "2026-10-01", 500, 0, "A", False, ()))),
        synthetic("t-3", "2026-06-02", owners=((2001, "A Director", True, False, ""),),
                  lines=(("S", "2026-06-02", 100, 0, "D", False, ()),), box=True),
        synthetic("t-4", "2026-06-01", owners=((2002, "An Officer", False, True, "CFO"),),
                  lines=(("S", "2026-06-01", 100, 90.0, "D", False, ()),), box=True),
    ]
    three = totals(filings, TODAY, 3)
    assert (three.purchases, three.buyers, three.bought) == (2, 1, 50_000 + 51_000)
    assert (three.sales, three.sellers, three.sold, three.net) == (1, 1, 20_000, 81_000)
    assert three.unknown_share == 1.0 and three.planned_share == 0.0
    year = totals(filings, TODAY, 12)
    assert (year.sales, year.sellers, year.sold, year.unpriced) == (3, 2, 29_000, 1)
    assert year.planned_share == pytest.approx(9_000 / 29_000)
    assert totals(filings, date(2026, 6, 1), 1).sales == 1           # (May 1, Jun 1]
    assert totals([], TODAY, 6).planned_share is None
    assert monthly(filings) == [("2026-06", 0.0, 9_000.0), ("2026-10", 0.0, 20_000.0),
                                ("2026-11", 101_000.0, 0.0)]


def test_months_before_keeps_to_the_shorter_month():
    assert months_before(date(2026, 3, 31), 1) == date(2026, 2, 28)
    assert months_before(date(2024, 3, 31), 1) == date(2024, 2, 29)
    assert months_before(date(2026, 12, 2), 24) == date(2024, 12, 2)


# ------------------------------------------------------------------ store
def test_a_filing_is_stored_whole_and_a_refetch_replaces_it(tmp_path):
    store = InsiderStore(tmp_path / "s.db")
    cfo = recorded(CFO)
    assert store.save([cfo, recorded(OFFICER_2022)], NOW) == 2
    back = {f.accession: f for f in store.filings(789019)}
    assert back[CFO] == cfo and back[OFFICER_2022].box is None
    assert store.accessions(789019) == {CFO, OFFICER_2022}
    assert store.fetched(789019) == NOW and store.fetched(1) is None
    one_line = OwnershipFiling(**{**cfo.__dict__, "lines": cfo.lines[:1], "footnotes": ()})
    store.save([one_line], NOW)
    again = {f.accession: f for f in store.filings(789019)}[CFO]
    assert len(again.lines) == 1 and again.footnotes == ()
    store.close()


def test_version_18_gains_the_insider_tables_shaped_like_a_new_files(tmp_path):
    from test_schema import clock, seeded_store
    from test_schema import rows as sql_rows
    old, new = tmp_path / "old.db", tmp_path / "new.db"
    seeded_store(old, version=18)
    result = prepare_store(old, clock)
    assert (result.migrated_from, result.version) == (18, SCHEMA_VERSION) and result.backup.is_file()
    prepare_store(new, clock)
    InsiderStore(new).close()
    sql = "SELECT type, name, sql FROM sqlite_master WHERE name LIKE 'insider%' ORDER BY name"
    shapes = [sql_rows(p, sql) for p in (old, new)]
    assert shapes[0] == shapes[1]
    assert [name for _, name, _ in shapes[0]] == [
        "insider_datasets", "insider_filings", "insider_filings_by_issuer", "insider_footnotes",
        "insider_owners", "insider_transactions", "insider_transactions_by_date"]
    with sqlite3.connect(old) as conn:
        assert conn.execute("SELECT COUNT(*) FROM insider_filings").fetchone() == (0,)


# ---------------------------------------------------------------- service
KEYS = ("accessionNumber", "form", "filingDate", "reportDate", "acceptanceDateTime", "items",
        "primaryDocument", "primaryDocDescription", "size", "isXBRL", "isXBRLNumeric")
FILLERS = [f"0000000001-26-{n:06d}" for n in range(1, 31)]


def index_rows():
    rows = [(CFO, "4", *FILED[CFO][:1], "2026-11-09", FILED[CFO][1], "",
             "xslF345X06/form4.xml", "", 4000, 0, 0),
            (AMENDMENT, "4/A", "2024-12-02", "2024-12-02", FILED[AMENDMENT][1], "",
             "xslF345X05/form4a.xml", "", 2000, 0, 0),
            (ORIGINAL, "4", "2024-12-02", "2024-12-02", FILED[ORIGINAL][1], "",
             "xslF345X05/form4.xml", "", 2000, 0, 0),
            (OFFICER_2022, "4", "2022-09-13", "2022-09-12", FILED[OFFICER_2022][1], "",
             "xslF345X03/form4.xml", "", 3000, 0, 0),
            ("0001959173-26-007778", "144", "2026-11-05", "", "2026-11-05T16:34:35.000Z", "",
             "xsl144X01/primary_doc.xml", "", 5321, 0, 0),
            ("0000000001-24-000001", "4", "2024-11-01", "", "", "", "doc.htm", "", 1, 0, 0),
            ("0001193125-26-436133", "10-Q", "2026-10-28", "2026-09-30", "", "",
             "msft-20260930.htm", "10-Q", 24310972, 1, 1)]
    rows += [(a, "4", f"2026-0{1 + i % 9}-1{i % 10}", "", "", "", "xslF345X06/form4.xml", "", 1,
              0, 0) for i, a in enumerate(FILLERS)]
    return rows


class FakeSec:
    def __init__(self, fail_at=None):
        self.asked, self.fail_at = [], fail_at

    def tickers(self):
        return {"MSFT": (789019, "MICROSOFT CORP")}

    def submissions(self, cik):
        doc = submissions()
        doc["filings"] = {"recent": {k: [r[i] for r in index_rows()] for i, k in enumerate(KEYS)},
                          "files": []}
        return doc, []

    def get(self, url):
        self.asked.append(url)
        if self.fail_at is not None and len(self.asked) == self.fail_at:
            raise SecError("couldn't reach the SEC: offline")
        accession = next(a for a in (*FILED, *FILLERS) if a.replace("-", "") in url)
        if accession in FILED:
            return (DATA / f"{accession}.xml").read_bytes()
        if accession == FILLERS[0]:
            return b"<html>not a filing</html>"
        return ownership_xml(lines=(("S", "2026-11-01", 10, 20.0, "D", False, ()),))


@pytest.fixture
def service(tmp_path):
    db = tmp_path / "s.db"
    prepare_store(db)
    fstore, istore = FundamentalsStore(db), InsiderStore(db)
    fstore.save_tickers({"MSFT": (789019, "MICROSOFT CORP")}, NOW)
    fake = FakeSec()
    fundamentals = FundamentalsService(fstore, "Test test@example.com",
                                       client_factory=lambda _i: fake, now=lambda: NOW)
    svc = InsiderService(istore, fundamentals, "Test test@example.com",
                         client_factory=lambda _i: fake, now=lambda: NOW, today=lambda: TODAY)
    yield svc, fake, istore, fstore
    fstore.close()
    istore.close()


def run(steps):
    """Run a plan as the page's chain would: each step, then what it found."""
    notes, queue = [], list(steps)
    while queue:
        result = queue.pop(0).run()
        notes.append(result.note)
        queue[:0] = list(result.more)
    return notes


def test_a_fetch_takes_the_windows_xml_filings_newest_first_in_steps(service):
    svc, fake, store, _ = service
    notes = run(svc.plan("msft"))
    # 33 XML insider filings since 2024-12-02: the CFO's, the 4/A and its
    # original, and 30 fillers; the 2022 sale and the .htm one are left out.
    assert notes[0] == "MICROSOFT CORP: 33 insider filings to fetch since 2024-12-02"
    assert len(notes) == 1 + 2 and STEP_SIZE == 25
    assert fake.asked[0].endswith("000078901926000232/form4.xml")        # newest first
    assert any(u.endswith("000106299324019893/form4a.xml") for u in fake.asked)
    assert notes[1] == "25 stored"
    assert notes[2] == "7 stored, 1 unreadable (0000000001-26-000001)"   # the oldest filler
    assert len(store.accessions(789019)) == 32
    assert run(svc.plan("MSFT"))[0].endswith("1 insider filings to fetch since 2024-12-02")


def test_the_view_counts_once_and_names_whats_missing(service):
    svc, _, _, fstore = service
    with pytest.raises(ValueError, match="press Fetch from SEC"):
        svc.load("MSFT")
    run(svc.plan("MSFT"))
    data = svc.load("MSFT")
    assert (data.cik, data.name, data.ticker, data.missing) == (789019, "MICROSOFT CORP",
                                                                "MSFT", 1)
    assert data.counted.replaced == {AMENDMENT: ORIGINAL}
    assert [n.form for n in data.notices] == ["144"]
    six = data.totals(6)
    assert (six.sales, six.sellers) == (2 + 29, 2)        # the CFO's two lines, 29 fillers
    assert six.planned_share == pytest.approx(
        (5912 * 544.2359 + 1393 * 544.9467) / six.sold)


def test_an_sec_error_keeps_what_the_step_read_and_stops(service):
    svc, fake, store, _ = service
    fake.fail_at = 4
    first = svc.plan("MSFT")[0].run().more[0]
    with pytest.raises(SecError):
        first.run()
    assert len(store.accessions(789019)) == 3
    assert fatal(SecError("x")) and fatal(ValueError("x")) and not fatal(OwnershipError("x"))


def test_without_an_identity_nothing_is_planned(service):
    _, _, istore, fstore = service
    blind = InsiderService(istore, FundamentalsService(fstore, ""), "")
    assert not blind.has_identity
    with pytest.raises(ValueError, match="SEC identity"):
        blind.plan("MSFT")
    assert NO_IDENTITY.startswith("fetching insiders needs your SEC identity")
    with pytest.raises(ValueError, match="ticker or CIK"):
        InsiderService(istore, FundamentalsService(fstore, ""), "x y@z.com").plan("  ")


# ------------------------------------------------------------------- page
@pytest.fixture
def insiders_app(tmp_path):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from quant_hub.app import create_app
    from quant_hub.config import AppConfig
    db = tmp_path / "market_data.db"
    prepare_store(db)
    fstore = FundamentalsStore(db)
    doc, _ = FakeSec().submissions(789019)
    from quant_hub.data.filings import filings_from_submissions
    fstore.save_submissions(profile_from_submissions(doc), filings_from_submissions(doc, []),
                            NOW)
    fstore.save_tickers({"MSFT": (789019, "MICROSOFT CORP")}, NOW)
    fstore.close()
    istore = InsiderStore(db)
    joint = ((1001, "Fund LP", False, False, ""), (1002, "Fund GP LLC", False, False, ""))
    istore.save([recorded(CFO), recorded(ORIGINAL), recorded(AMENDMENT),
                 synthetic("0000000002-26-000001", "2026-10-02", owners=joint,
                           lines=(("P", "2026-10-01", 1000, 50.0, "A", False, ()),)),
                 synthetic("0000000002-26-000002", "2025-03-03", form="3", period="2025-03-01",
                           owners=((3001, "New Director", True, False, ""),), ten_percent=False)],
                NOW)
    istore.close()
    app, window = create_app(AppConfig(db_path=db), argv=["test"])
    window.show()
    yield app, window
    from test_gui_smoke import _close
    _close(app, window)


def test_ins_shows_activity_the_chart_and_the_counted_lines(insiders_app):
    from test_gui_smoke import wait_for
    app, window = insiders_app
    page = window.show_page("Insiders")
    page._identifier.set_text("MSFT")
    page.show()
    wait_for(app, lambda: page.data is not None)
    activity = {row[0]: row[1:] for row in page.activity_rows()}
    assert activity["Purchases"][1:] == ["1", "1"] and activity["Buyers"][2] == "1"
    assert activity["Sold"][0] == "$3.98M" and activity["Planned share of sales"][0] == "100%"
    rows = page.table_rows()
    assert [r[0] for r in rows] == ["2026-11-09", "2026-11-09", "2026-10-01"]
    assert rows[2][1] == "Fund LP, with 1 other" and rows[2][6] == "$50,000"
    assert rows[0][8] == "planned"
    page._view.select.set_current("All")
    everything = page.table_rows()
    notice = next(r for r in everything if r[9] == "144")
    assert notice[:4] == ["2026-11-05", "—", "—", "Notice of a proposed sale (Form 144)"]
    assert any(r[3] == "Became an insider (Form 3)" for r in everything)
    amended = next(r for r in everything if r[9].startswith("4/A"))
    assert amended[9] == f"4/A, replaces {ORIGINAL}"
    assert sum(1 for r in everything if r[3].startswith("Shares withheld")) == 1   # counted once
    opened = []
    page._open_url = opened.append
    page._table.cellDoubleClicked.emit(0, 0)
    assert opened == [f"https://www.sec.gov/Archives/edgar/data/789019/"
                      f"{CFO.replace('-', '')}/{CFO}-index.htm"]
    window._top.search._commands["INS: go to Insiders"]()
    assert window._active == "Insiders"


def test_ins_names_its_own_button_for_what_isnt_stored(insiders_app):
    # G5b item 7: the service's "Fetch from SEC" is on Filings; this page's
    # Fetch insiders stores the ticker map and the filing index too.
    from test_gui_smoke import wait_for
    app, window = insiders_app
    page = window.show_page("Insiders")
    page._identifier.set_text("AAPL")
    page.show()
    wait_for(app, lambda: page._header._status.full_text().startswith("AAPL isn't"))
    assert page._header._status.full_text() == ("AAPL isn't in the stored SEC ticker map: "
                                                "press Fetch insiders, or use the CIK")
    assert page._table_empty._body.text() == page._header._status.full_text()


def test_ins_without_an_identity_says_so_and_des_has_the_card(insiders_app):
    from test_gui_smoke import wait_for
    app, window = insiders_app
    page = window.show_page("Insiders")
    assert page._identity_note.isVisibleTo(page)
    page._identifier.set_text("MSFT")
    page.fetch()
    wait_for(app, lambda: not page.fetching)
    assert "SEC identity" in page._progress._text.text()
    des = window.show_page("Description")
    des._identifier.set_text("MSFT")
    des.show(False)
    wait_for(app, lambda: des._data is not None and des._insiders.rowCount() == 7)
    card = {des._insiders.item(r, 0).text(): des._insiders.item(r, 1).text()
            for r in range(des._insiders.rowCount())}
    assert card["Buyers"] == "1" and card["Bought"] == "$50,000"
    assert card["Latest insider filing"] == "2026-11-10"


def test_bars_read_out_the_bar_under_the_crosshair():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    import numpy as np
    import pandas as pd
    from PySide6.QtWidgets import QApplication

    from quant_hub.gui.charts import Bars, Panel, StackedTimeSeries
    QApplication.instance() or QApplication([])
    chart = StackedTimeSeries()
    dates = pd.bdate_range("2026-01-01", "2026-03-31")
    bars = Bars("Bought", pd.DatetimeIndex(["2026-01-15", "2026-02-15"]), np.array([5.0, 7.0]),
                fmt="{:.0f}")
    chart.set_panels(dates, [Panel("Bars", (), bars=(bars,))])
    i = {d: k for k, d in enumerate(dates)}
    assert chart._bar_text(bars, i[pd.Timestamp("2026-01-20")]) == "5"
    assert chart._bar_text(bars, i[pd.Timestamp("2026-02-13")]) == "7"
    assert chart._bar_text(bars, i[pd.Timestamp("2026-03-31")]) == "—"
    assert "Bought" in chart._readout.text()
