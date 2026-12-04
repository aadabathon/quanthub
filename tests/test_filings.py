"""SEC profiles and filing indexes (S1, CF, D139): the submissions API's
shape parsed, the store, the provider's fetch of older files, the service,
and the export. The rows are real ones from MSFT's index (2026-12-02),
trimmed to a few."""
import csv
import gzip
import io
import json
import sqlite3
from datetime import date, datetime

import pytest

from quant_hub.data.filings import (
    ALL,
    OTHER,
    CompanyProfile,
    Filing,
    filings_from_submissions,
    group_of,
    older_files,
    profile_from_submissions,
    select,
    write_csv,
)
from quant_hub.providers.sec_edgar import SecClient, SecError
from quant_hub.services.fundamentals import FundamentalsService
from quant_hub.storage.fundamentals_store import FundamentalsStore
from quant_hub.storage.schema import SCHEMA_VERSION, prepare_store

KEYS = ("accessionNumber", "form", "filingDate", "reportDate", "acceptanceDateTime", "items",
        "primaryDocument", "primaryDocDescription", "size", "isXBRL", "isXBRLNumeric")
RECENT = [
    ("0000789019-26-000240", "4", "2026-12-01", "2026-11-30", "2026-12-01T22:58:46.000Z", "",
     "xslF345X06/form4.xml", "STATEMENT OF CHANGES IN BENEFICIAL OWNERSHIP OF SECURITIES",
     9990, 0, 0),
    ("0001959173-26-007778", "144", "2026-11-05", "", "2026-11-05T16:34:35.000Z", "",
     "xsl144X01/primary_doc.xml", "", 5321, 0, 0),
    ("0001193125-26-448357", "8-K", "2026-11-05", "2026-11-04", "2026-11-05T11:01:52.000Z",
     "5.02", "d177209d8k.htm", "8-K", 179307, 1, 0),
    ("0001193125-26-436149", "8-K", "2026-10-28", "2026-10-28", "2026-10-28T20:11:03.000Z",
     "8.01,9.01", "msft-20261028.htm", "8-K", 32501116, 1, 1),
    ("0001193125-26-436133", "10-Q", "2026-10-28", "2026-09-30", "2026-10-28T20:07:39.000Z", "",
     "msft-20260930.htm", "10-Q", 24310972, 1, 1),
    ("0001193125-26-427876", "ARS", "2026-10-21", "2026-06-30", "2026-10-21T20:25:21.000Z", "",
     "d62902dars.pdf", "ARS", 603679, 0, 0),
    ("0001193125-26-427849", "DEF 14A", "2026-10-21", "2026-12-08", "2026-10-21T20:15:40.000Z",
     "", "d61756ddef14a.htm", "DEF 14A", 18229537, 1, 0),
]
OLDER = [
    ("0001819285-20-000031", "4", "2020-09-09", "2020-09-04", "2020-09-09T22:24:16.000Z", "",
     "xslF345X03/edgar.xml", "PRIMARY DOCUMENT", 7040, 0, None),
    ("0001193125-26-436133", "10-Q", "2026-10-28", "2026-09-30", "2026-10-28T20:07:39.000Z", "",
     "msft-20260930.htm", "10-Q", 24310972, 1, 1),                 # repeated: kept once
    ("", "4", "2020-09-08", "", "", "", "", "", 0, 0, None),          # no accession: skipped
]


def arrays(rows):
    return {key: [row[i] for row in rows] for i, key in enumerate(KEYS)}


def submissions(former=()):
    return {"cik": "0000789019", "entityType": "operating", "sic": "7372",
            "sicDescription": "Services-Prepackaged Software", "name": "MICROSOFT CORP",
            "tickers": ["MSFT"], "exchanges": ["Nasdaq"], "ein": "911144442",
            "category": "Large accelerated filer", "fiscalYearEnd": "0630",
            "stateOfIncorporation": "WA", "phone": "425-882-8080", "website": "",
            "addresses": {"business": {"street1": "ONE MICROSOFT WAY", "street2": None,
                                       "city": "REDMOND", "stateOrCountry": "WA",
                                       "zipCode": "98052-6399"}},
            "formerNames": list(former),
            "filings": {"recent": arrays(RECENT),
                        "files": [{"name": "CIK0000789019-submissions-001.json",
                                   "filingCount": 3, "filingFrom": "2008-09-03",
                                   "filingTo": "2020-09-09"}]}}


# ----------------------------------------------------------------- parsing
def test_the_profile_as_the_sec_gives_it():
    p = profile_from_submissions(submissions(
        [{"name": "MICROSOFT CORP OLD", "from": "1994-01-01T00:00:00.000Z",
          "to": "2001-05-01T00:00:00.000Z"}]))
    assert (p.cik, p.name, p.sic, p.sic_description) == (
        789019, "MICROSOFT CORP", "7372", "Services-Prepackaged Software")
    assert p.tickers == ("MSFT",) and p.exchanges == ("Nasdaq",)
    assert p.fiscal_year_end_text == "June 30"
    assert p.business_address == "ONE MICROSOFT WAY, REDMOND, WA 98052-6399"
    assert p.former_names == (("MICROSOFT CORP OLD", "1994-01-01", "2001-05-01"),)
    assert CompanyProfile.from_json(p.to_json()) == p
    assert CompanyProfile(1, "X", fiscal_year_end="1399").fiscal_year_end_text == ""
    with pytest.raises(ValueError, match="not an SEC submissions document"):
        profile_from_submissions({"filings": {}})


def test_recent_and_older_filings_once_each_latest_first():
    doc = submissions()
    assert older_files(doc) == ["CIK0000789019-submissions-001.json"]
    filings = filings_from_submissions(doc, [arrays(OLDER)])
    assert len(filings) == 8
    assert [f.filed for f in filings] == sorted((f.filed for f in filings), reverse=True)
    assert filings[0].accession == "0000789019-26-000240" and filings[-1].form == "4"
    assert sum(f.accession == "0001193125-26-436133" for f in filings) == 1
    q = next(f for f in filings if f.form == "10-Q")
    assert (q.report_date, q.size, q.xbrl) == ("2026-09-30", 24310972, True)


def test_what_each_filing_is_and_where_it_lives():
    filings = {f.accession: f for f in filings_from_submissions(submissions())}
    assert filings["0001193125-26-436149"].title == "Other events; Financial statements and " \
                                                    "exhibits"
    assert filings["0001193125-26-448357"].title == "Directors or officers changed"
    assert filings["0001193125-26-436133"].title == "Quarterly report"
    assert filings["0000789019-26-000240"].title == "Insider transaction"
    assert Filing("a", "SD", "2026-01-01", description="SPECIALIZED DISCLOSURE").title == \
        "Specialized disclosure (conflict minerals)"
    assert Filing("a", "N-PX", "2026-01-01", description="ANNUAL VOTING RECORD").title == \
        "Annual voting record"
    q = filings["0001193125-26-436133"]
    assert q.document_url(789019) == ("https://www.sec.gov/Archives/edgar/data/789019/"
                                      "000119312526436133/msft-20260930.htm")
    assert q.index_url(789019).endswith("/000119312526436133/0001193125-26-436133-index.htm")
    assert Filing("0000000000-26-000001", "4", "2026-01-01").document_url(1).endswith("-index.htm")


def test_filters_by_group_form_and_date():
    filings = filings_from_submissions(submissions(), [arrays(OLDER)])
    assert group_of("10-Q") == "Annual and quarterly" and group_of("N-PX") == OTHER
    assert [f.form for f in select(filings, "Current reports")] == ["8-K", "8-K"]
    assert {f.form for f in select(filings, "Insiders and holders")} == {"4", "144"}
    assert [f.form for f in select(filings, ALL, "def")] == ["DEF 14A"]
    recent = select(filings, ALL, since=date(2026, 11, 1))
    assert [f.filed for f in recent] == ["2026-12-01", "2026-11-05", "2026-11-05"]
    with pytest.raises(ValueError, match="unknown group"):
        select(filings, "Fund reports")


def test_the_export_lists_the_filings_with_their_addresses(tmp_path):
    filings = filings_from_submissions(submissions())[:2]
    rows = list(csv.reader(write_csv(filings, 789019, tmp_path / "f.csv")
                           .open(encoding="utf-8", newline="")))
    assert rows[0][:4] == ["accession", "filed", "form", "title"]
    assert rows[1][2] == "4" and rows[1][-1].endswith("-index.htm")
    assert len(rows) == 3


# ------------------------------------------------------------------- store
def test_the_store_keeps_a_profile_and_index_and_a_refetch_replaces_them():
    store = FundamentalsStore(":memory:")
    profile = profile_from_submissions(submissions())
    filings = filings_from_submissions(submissions(), [arrays(OLDER)])
    assert store.save_submissions(profile, filings, datetime(2026, 12, 2, 9, 0)) == 8
    stored, fetched = store.profile(789019)
    assert stored == profile and fetched == datetime(2026, 12, 2, 9, 0)
    assert store.filings(789019) == filings
    store.save_submissions(profile, filings[:2], datetime(2026, 12, 3, 9, 0))
    assert len(store.filings(789019)) == 2 and store.profile(789019)[1].day == 3
    assert store.profile(1) is None and store.filings(1) == []
    store.close()


def test_version_14_gains_the_submissions_tables_shaped_like_a_new_files(tmp_path):
    from test_schema import clock, rows, seeded_store
    old, new = tmp_path / "old.db", tmp_path / "new.db"
    seeded_store(old, version=14)
    result = prepare_store(old, clock)
    assert (result.migrated_from, result.version) == (14, SCHEMA_VERSION) and result.backup.is_file()
    prepare_store(new, clock)
    FundamentalsStore(new).close()
    sql = ("SELECT type, name, sql FROM sqlite_master WHERE name IN ('sec_profiles', "
           "'sec_filings', 'sec_filings_by_date') ORDER BY name")
    shapes = [rows(p, sql) for p in (old, new)]
    assert shapes[0] == shapes[1] and len(shapes[0]) == 3
    with sqlite3.connect(old) as conn:
        assert conn.execute("SELECT COUNT(*) FROM sec_filings").fetchone() == (0,)


# ---------------------------------------------------------------- provider
class Opener:
    """Answers each URL with its own payload, gzipped as the SEC sends."""

    def __init__(self, payloads):
        self.payloads, self.urls = payloads, []

    def __call__(self, request, timeout):
        self.urls.append(request.full_url)
        body = gzip.compress(json.dumps(self.payloads[request.full_url]).encode())
        response = io.BytesIO(body)
        response.headers = {"Content-Encoding": "gzip"}
        return response


def test_the_client_fetches_the_main_document_then_each_older_file():
    opener = Opener({
        "https://data.sec.gov/submissions/CIK0000789019.json": submissions(),
        "https://data.sec.gov/submissions/CIK0000789019-submissions-001.json": arrays(OLDER)})
    client = SecClient("Test Person test@example.com", opener=opener, sleep=lambda s: None)
    doc, older = client.submissions(789019)
    assert doc["name"] == "MICROSOFT CORP" and older == [arrays(OLDER)]
    assert opener.urls[1].endswith("CIK0000789019-submissions-001.json")


# ----------------------------------------------------------------- service
class FakeSec:
    def __init__(self, fail=False):
        self.fail, self.calls = fail, []

    def tickers(self):
        self.calls.append("tickers")
        return {"MSFT": (789019, "MICROSOFT CORP")}

    def submissions(self, cik):
        self.calls.append(f"submissions {cik}")
        if self.fail:
            raise SecError("couldn't reach the SEC: offline")
        return submissions(), [arrays(OLDER)]


def service(store, sec, identity="Test Person test@example.com"):
    return FundamentalsService(store, identity, client_factory=lambda _i: sec,
                               now=lambda: datetime(2026, 12, 2, 9, 0))


def test_show_reads_the_store_and_fetch_fills_it():
    store, sec = FundamentalsStore(":memory:"), FakeSec()
    store.save_tickers({"MSFT": (789019, "MICROSOFT CORP")}, datetime(2026, 12, 1))
    with pytest.raises(ValueError, match="no SEC filing index stored for MSFT: press Fetch"):
        service(store, sec).filings("msft")
    assert sec.calls == []
    result = service(store, sec).filings("MSFT", refresh=True)
    assert sec.calls == ["submissions 789019"]          # a day-old ticker map is fresh
    assert result.profile.name == "MICROSOFT CORP" and len(result.filings) == 8
    assert result.ticker == "MSFT" and result.note == ""
    offline = service(store, FakeSec(), identity="").filings("789019")
    assert offline.ticker == "MSFT" and offline.fetched_at == datetime(2026, 12, 2, 9, 0)
    store.close()


def test_a_failed_fetch_serves_the_stored_index():
    store = FundamentalsStore(":memory:")
    store.save_tickers({"MSFT": (789019, "MICROSOFT CORP")}, datetime(2026, 12, 1))
    with pytest.raises(SecError, match="offline"):
        service(store, FakeSec(fail=True)).filings("MSFT", refresh=True)
    service(store, FakeSec()).filings("MSFT", refresh=True)
    served = service(store, FakeSec(fail=True)).filings("MSFT", refresh=True)
    assert served.note.startswith("refresh failed (couldn't reach the SEC: offline)")
    assert len(served.filings) == 8
    store.close()
