"""Filing compare's store, service and command (FC, D196), on a made-up filer:
schema v28 on older files, which reports are compared, what a fetch asks
for, and what a script gets."""

import csv
import io
import json
import shutil
import sqlite3
from datetime import datetime

import pytest

from export_fixtures import NOW as EXPORTED
from export_fixtures import contents, dump, make_home
from filing_fixtures import (
    CIK,
    INDEX,
    SEASON,
    TICKER,
    FakeSec,
    annual,
    documents,
    fetch,
    filed,
)
from quant_hub import filing_compare as command
from quant_hub.config import AppConfig
from quant_hub.core import build_core
from quant_hub.data.filing_compare import ADDED, FIGURES, SEEN
from quant_hub.data.filing_sections import ANNUAL, FilingText, Part, read_filing
from quant_hub.data.filing_text import READER_VERSION
from quant_hub.data.filings import Filing
from quant_hub.providers.sec_edgar import SecError
from quant_hub.services.export import export_everything
from quant_hub.services.filing_compare import (
    FilingCompareService,
    UnreadableReport,
    against,
    fatal,
    name_of,
)
from quant_hub.services.fundamentals import FundamentalsService
from quant_hub.services.not_stored import NotStoredError
from quant_hub.services.restore import plan_restore, restore
from quant_hub.storage import schema
from quant_hub.storage.bar_store import StorageError
from quant_hub.storage.filing_texts_store import V28_TABLES, FilingTextStore
from quant_hub.storage.fundamentals_store import FundamentalsStore
from quant_hub.storage.schema import SCHEMA_VERSION, prepare_store
from test_schema import clock, rows, seeded_store

AT = datetime(2026, 11, 2, 9, 30)
REPORT = "0001-26-000004"


@pytest.fixture
def store(tmp_path):
    store = FilingTextStore(tmp_path / "market_data.db")
    yield store
    store.close()


# ------------------------------------------------------------------- the store
def test_a_reports_text_comes_back_whole(store):
    text = read_filing(annual(), ANNUAL)
    assert store.load(REPORT) is None and store.stored([REPORT]) == {}
    store.save(REPORT, text, AT)
    assert store.load(REPORT) == text
    assert store.stored([REPORT, "another"]) == {REPORT: AT}
    store.save(REPORT, FilingText(ANNUAL, (Part("Read again.", "risk"),), ()), AT)
    assert [p.text for p in store.load(REPORT).parts] == ["Read again."]
    with pytest.raises(ValueError, match="accession number"):
        store.save("", text, AT)


def test_another_readers_text_counts_as_not_stored(store):
    old = FilingText(ANNUAL, (Part("Read long ago.", "risk"),), (), version=READER_VERSION - 1)
    store.save(REPORT, old, AT)
    assert store.load(REPORT) is None and store.stored([REPORT]) == {}


def test_a_damaged_row_or_file_says_so(store, tmp_path):
    store.save(REPORT, read_filing(annual(), ANNUAL), AT)
    with sqlite3.connect(tmp_path / "market_data.db") as conn:
        conn.execute("UPDATE filing_texts SET text='bm90IHppcHBlZA=='")
    conn.close()
    with pytest.raises(StorageError, match=f"text of {REPORT} is damaged"):
        store.load(REPORT)
    with sqlite3.connect(tmp_path / "market_data.db") as conn:
        conn.execute("DROP TABLE filing_texts")
    conn.close()
    for broken in (lambda: store.load(REPORT), lambda: store.stored([REPORT]),
                   lambda: store.save(REPORT, read_filing(annual(), ANNUAL), AT)):
        with pytest.raises(StorageError):
            broken()


# -------------------------------------------------------------- schema v28
@pytest.mark.parametrize("version", [0, 1, 9, 19, 23, 26, 27])
def test_an_older_file_gains_the_table_and_keeps_every_row(tmp_path, monkeypatch, version):
    old, new = tmp_path / "old" / "market_data.db", tmp_path / "new.db"
    old.parent.mkdir()
    count = seeded_store(old)
    if version:                                    # brought to that version by its own steps
        monkeypatch.setattr(schema, "SCHEMA_VERSION", version)
        assert prepare_store(old, clock).version == version
        monkeypatch.undo()
        shutil.rmtree(old.parent / "backups")
    before = dump(old)
    result = prepare_store(old, clock)
    assert (result.migrated_from, result.version) == (version, SCHEMA_VERSION)
    assert result.backup.is_file() and dump(result.backup) == before
    assert rows(old, "SELECT COUNT(*) FROM bars") == [(count,)]
    prepare_store(new, clock)
    FilingTextStore(new).close()
    sql = "SELECT type, name, sql FROM sqlite_master WHERE name='filing_texts'"
    assert rows(old, sql) == rows(new, sql) and len(V28_TABLES) == len(rows(old, sql)) == 1
    after = dump(old)
    if version == SCHEMA_VERSION - 1:                             # this step alone
        assert set(before) <= set(after)
        added = [line for line in after if line not in before]
        assert len(added) == 2 and all(any(name in line for line in added)
                                       for name in ("filing_texts", "schema_migrations"))
    again = prepare_store(old, clock)
    assert (again.migrated_from, again.backup) == (None, None) and dump(old) == after


def test_the_export_and_a_restore_carry_the_text(tmp_path):
    settings, config, user = make_home(tmp_path)
    text = read_filing(annual(), ANNUAL)
    kept = FilingTextStore(config.db_path)
    kept.save(REPORT, text, AT)
    kept.close()
    done = export_everything(settings, config, tmp_path / "out", now=EXPORTED, home_dir=user)
    (row,) = csv.DictReader(io.StringIO(
        contents(done.path)["tables/filing_texts.csv"].decode("utf-8")))
    assert (row["accession"], row["reader"]) == (REPORT, str(READER_VERSION))
    target = tmp_path / "drill" / ".quant_hub"
    plan = restore(plan_restore(done.path, target, home_dir=user, now=EXPORTED))
    back = FilingTextStore(plan.store)
    try:
        assert back.load(REPORT) == text
    finally:
        back.close()


# ---------------------------------------------------------- which are compared
FILINGS = [Filing(a, form, day, period, primary_document=doc)
           for a, form, day, period, _at, _items, doc, *_rest in INDEX]


def by(accession):
    return next(f for f in FILINGS if f.accession.endswith(accession))


def test_a_10k_is_compared_with_the_one_before():
    assert against(by("04"), FILINGS) == (by("02"), ())
    assert against(by("02"), FILINGS) == (by("-000001"), ())
    assert against(by("-000001"), FILINGS) == (None, ())


def test_a_10q_is_also_checked_against_last_year_and_the_10k():
    # Quarters of weeks: the year-ago one ends a day later in its year.
    assert against(by("09"), FILINGS) == (by("07"), (by("03"), by("04")))
    # No year-ago 10-Q in the index: only the 10-K.
    assert against(by("07"), FILINGS) == (by("05"), (by("04"),))


def test_a_report_filed_after_this_one_isnt_before_it():
    late = Filing("0001-27-1", "10-K", "2026-03-01", "2025-06-30", primary_document="a.htm")
    assert against(by("04"), [*FILINGS, late])[0] == by("02")


# ------------------------------------------------------------------ the service
def service(tmp_path, sec, identity="Test Person test@example.com"):
    db = tmp_path / "market_data.db"
    fundamentals = FundamentalsService(FundamentalsStore(db), identity,
                                       client_factory=lambda _i: sec, now=lambda: AT)
    return FilingCompareService(FilingTextStore(db), fundamentals, identity,
                                client_factory=lambda _i: sec, now=lambda: AT)


def test_a_fetch_gets_five_documents_once(tmp_path):
    sec = FakeSec()
    compares = service(tmp_path, sec)
    notes = fetch(compares)
    assert notes[0] == "MADE UP TOOLS INC: 5 reports to fetch"
    assert notes[1] == "10-K to 2025-12-31 stored"
    assert sec.asked == ["index", REPORT, "0001-25-000002", "0001-26-000009", "0001-26-000007",
                         "0001-25-000003"]
    assert len(compares.reports(TICKER).stored) == 5
    sec.asked.clear()
    assert fetch(compares) == ["MADE UP TOOLS INC: 0 reports to fetch"]
    assert sec.asked == ["index"]


def test_a_report_you_pick_gets_only_what_it_needs(tmp_path):
    sec = FakeSec()
    fetch(service(tmp_path, sec), accession="0001-26-000007")
    assert sec.asked == ["index", "0001-26-000007", "0001-26-000005", REPORT]


def test_comparing_reads_the_store_only(tmp_path):
    sec = FakeSec()
    fetch(service(tmp_path, sec))
    sec.asked.clear()
    compares = service(tmp_path, None, identity="")       # no client to ask, and no identity
    found = compares.compare(TICKER)                      # the newest report: a 10-Q
    assert name_of(found.new) == "10-Q to 2026-09-26" and name_of(found.old) == "10-Q to 2026-06-27"
    assert [name_of(f) for f in found.also] == ["10-Q to 2025-09-27", "10-K to 2025-12-31"]
    assert found.missing == () and found.amendments == () and found.fetched_at == AT
    assert [c.text for p in found.result.passages for c in p.changes] == [
        "We closed the old forge in August."]
    (seen,) = found.result.quiet[SEEN]
    assert (seen.text, seen.seen_in) == (SEASON, "10-Q to 2025-09-27")
    annual_report = compares.compare(str(CIK), form=ANNUAL)
    assert [f.accession for f in annual_report.amendments] == ["0001-26-000006"]
    assert annual_report.url(annual_report.new, "risk").endswith("10-k-2025-12-31.htm#risk")
    assert annual_report.url(annual_report.amendments[0], "risk").endswith("10-ka-2025-12-31.htm")
    assert sec.asked == []


def test_what_isnt_stored_is_named(tmp_path):
    sec = FakeSec()
    compares = service(tmp_path, sec)
    with pytest.raises(ValueError, match="stored"):
        compares.compare(TICKER)
    compares._fundamentals.filings(TICKER, refresh=True)
    with pytest.raises(NotStoredError) as missing:
        compares.compare(TICKER, form=ANNUAL)
    assert str(missing.value) == ("the text of MUT's 10-K to 2025-12-31 and 10-K to 2024-12-31 "
                                  "isn't stored: press Fetch from SEC")
    with pytest.raises(ValueError, match="no report nope in MADE UP TOOLS INC's filing index"):
        compares.compare(TICKER, accession="nope")
    with pytest.raises(ValueError, match="no earlier report under this filer: MUT's 10-K to 1999"):
        compares.compare(TICKER, accession="0001-00-000001")


def test_a_10q_compares_without_its_other_reports_and_says_so(tmp_path):
    texts = {k: v for k, v in documents().items() if k != "0001-25-000003"}
    texts["0001-25-000003"] = "<html></html>"                     # nothing to read in it
    compares = service(tmp_path, FakeSec(texts=texts))
    steps = compares.plan(TICKER)[0].run().more
    for step in steps[:-1]:
        step.run()
    with pytest.raises(UnreadableReport, match="10-Q to 2025-09-27 couldn't be read"):
        steps[-1].run()
    found = compares.compare(TICKER)
    assert found.missing == ("10-Q to 2025-09-27",)
    assert SEASON in [c.text for p in found.result.passages for c in p.changes]


def test_a_plain_text_report_is_refused_and_not_fetched(tmp_path):
    sec = FakeSec()
    compares = service(tmp_path, sec)
    (note, *rest) = fetch(compares, accession="0001-25-000002")
    assert note == ("MADE UP TOOLS INC: 1 report to fetch; 10-K to 1999-12-31 filed as plain "
                    "text, which can't be read")
    assert len(rest) == 1
    with pytest.raises(UnreadableReport, match="filed as plain text"):
        compares.compare(TICKER, accession="0001-25-000002")


def test_a_company_with_no_reports_and_no_identity(tmp_path):
    sec = FakeSec(index=[filed("0001-26-1", "4", "2026-08-01", "2026-08-03", "form4.xml")])
    with pytest.raises(ValueError, match="has filed no 10-K or 10-Q"):
        fetch(service(tmp_path, sec))
    with pytest.raises(ValueError, match="needs your SEC identity"):
        service(tmp_path / "b", sec, identity="").plan(TICKER)
    with pytest.raises(ValueError, match="enter a ticker"):
        service(tmp_path / "c", sec).plan("  ")


def test_what_stops_a_fetch():
    assert fatal(SecError("HTTP 403")) and fatal(ValueError("no identity"))
    assert not fatal(UnreadableReport("no text"))


# ------------------------------------------------------------------ the command
@pytest.fixture
def run(tmp_path, monkeypatch, capsys):
    """The command on a store holding the made-up filer's reports."""
    def run(*argv, stored=True):
        if stored:
            prepare_store(tmp_path / "market_data.db")
            fetch(service(tmp_path, FakeSec()))
        monkeypatch.setattr(command, "build_core", lambda: build_core(AppConfig(
            db_path=tmp_path / "market_data.db", ibkr_enabled=False, extensions_enabled=False)))
        code = command.main(list(argv))
        return code, *capsys.readouterr()
    return run


def test_the_command_prints_the_comparison(run):
    code, out, err = run("MUT")
    assert code == 0 and "stored" not in err
    assert "10-K to 2025-12-31, filed 2026-02-20, against 10-K to 2024-12-31" in out
    assert "Amended by 10-K/A to 2025-12-31, filed 2026-04-20: not compared" in out
    assert "1. Added, Risk factors: 17 words\n   added: A new law would tax imported steel" in out
    assert "Business: by 50%" in out and "18%" in out
    assert "Counted, not listed: 1 only a figure or a date changed" in out


def test_the_command_gives_json(run):
    code, out, _err = run("MUT", "--json")
    found = json.loads(out)
    assert code == 0
    assert found["new"]["accession"] == REPORT and found["old"]["accession"] == "0001-25-000002"
    assert found["new"]["url"].startswith("https://www.sec.gov/Archives/edgar/data/1234567/")
    risk = next(s for s in found["sections"] if s["section"] == "risk")
    assert risk["state"] == "found" and risk["url"].endswith("#risk")
    kinds = {(c["section"], s["kind"]) for c in found["changes"] for s in c["sentences"]}
    assert ("risk", ADDED) in kinds
    assert found["counted"][FIGURES] == 1 and found["figures"][0]["moved"] == 0.5
    assert all(s["new"] or s["old"] for c in found["changes"] for s in c["sentences"])


def test_the_command_keeps_one_form_and_one_section(run):
    code, out, _err = run("MUT", "--form", "10-Q", "--section", "mda", "--json")
    found = json.loads(out)
    assert code == 0 and found["new"]["form"] == "10-Q"
    assert [s["section"] for s in found["sections"]] == ["mda"]
    assert [c["section"] for c in found["changes"]] == ["mda"]
    assert found["also_checked"][0]["period"] == "2025-09-27"


def test_the_command_names_what_isnt_stored_and_exits_1(run):
    code, out, err = run("MUT", stored=False)
    assert (code, out) == (1, "")
    assert "stored" in err
    with pytest.raises(SystemExit) as usage:
        run("MUT", "--form", "20-F")
    assert usage.value.code == 2
