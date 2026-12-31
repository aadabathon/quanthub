"""The synthetic 13F world Holders' tests share (HDSa, D172; HDSb, D174).

Two windows in the SEC's layout, Q2 and Q3 2026, and eight managers chosen
so each rule has a case (``test_holders.py``'s table). Shared by
``test_holders.py`` and ``test_holders_page.py``.
"""

import io
import zipfile
from datetime import date, datetime

from quant_hub.data.fundamentals import Fact
from quant_hub.providers.sec_13f import LISTING_URL, window_from_name
from quant_hub.services.fundamentals import FundamentalsService
from quant_hub.services.holders import HoldersService
from quant_hub.services.workstation import WorkstationService
from quant_hub.storage.bar_store import BarStore
from quant_hub.storage.fundamentals_store import FundamentalsStore
from quant_hub.storage.holders_store import HoldersStore
from quant_hub.storage.market_store import CusipTicker, MarketStore
from quant_hub.storage.schema import prepare_store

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


def cover_fact(day, shares):
    """A cover page's count, from a 10-Q filed the day it's dated."""
    return Fact("dei", "EntityCommonStockSharesOutstanding", "shares", None, day.isoformat(),
                shares, 2026, "Q", "10-Q", day.isoformat(), f"A-{day}")


def cover(db, counts=((date(2026, 4, 20), 3100), (date(2026, 7, 20), 3000),
                      (date(2026, 10, 20), 2900))):
    store = FundamentalsStore(db)
    store.save_tickers({"MSFT": (789019, "MICROSOFT CORP")}, READ_AT)
    store.save_facts(789019, "MICROSOFT CORP",
                     [cover_fact(d, n) for d, n in counts], READ_AT)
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
