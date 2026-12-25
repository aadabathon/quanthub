"""The heatmap (HMAP, D143): the squarified treemap, the constituents, the
sectors, the drifted weights, the bins, OpenFIGI's mapping, the CUSIP
store, and the service, on a temporary store with no network."""
import io
import json
import sqlite3
import urllib.error
from datetime import date, datetime

import numpy as np
import pytest

from quant_hub.data.heatmap import (
    OTHER,
    UNCLASSIFIED,
    WATCHLIST,
    change_bin,
    constituents,
    drifted_weights,
    id_label,
    line_id,
    sector_map,
)
from quant_hub.data.holdings import FundHoldings, Holding, isin_check_digit
from quant_hub.data.market_summary import (
    DILUTED_FRAME,
    EPS_FRAME,
    INCOME_FRAME,
    DayRow,
    FrameFact,
    Split,
    TickerInfo,
)
from quant_hub.data.treemap import Rect, squarify, two_level
from quant_hub.providers.openfigi import FigiMatch, OpenFigiClient
from quant_hub.providers.sec_edgar import SecError
from quant_hub.services.fund_holdings import FundHoldingsService
from quant_hub.services.heatmap import NO_SESSION, HeatmapService
from quant_hub.services.market_summary import NEW_YORK, MarketSummaryService
from quant_hub.storage.holdings_store import HoldingsStore
from quant_hub.storage.market_store import CusipTicker, MarketStore
from quant_hub.storage.schema import SCHEMA_VERSION, prepare_store

REPORT, BEFORE, DAY = date(2026, 9, 30), date(2026, 11, 25), date(2026, 11, 27)
A, B, C = "000000AA1", "000000BB2", "000000CC3"


def isin(body):
    """A valid ISIN (a made-up one) from its first eleven characters."""
    return body + str(isin_check_digit(body))


IE1, IE2 = isin("IE000000001"), isin("IE000000002")      # companies filed without a CUSIP
US_A = isin("US" + A)                                      # A's own ISIN


# ----------------------------------------------------------------- treemap
def test_the_papers_example():
    rects = squarify([6, 6, 4, 3, 2, 2, 1], Rect(0, 0, 6, 4))
    expected = [(0, 0, 3, 2), (0, 2, 3, 2), (3, 0, 12 / 7, 7 / 3), (3 + 12 / 7, 0, 9 / 7, 7 / 3),
                (3, 7 / 3, 1.2, 5 / 3), (4.2, 7 / 3, 1.2, 5 / 3), (5.4, 7 / 3, 0.6, 5 / 3)]
    for r, e in zip(rects, expected, strict=True):
        assert (r.x, r.y, r.w, r.h) == pytest.approx(e)


def test_areas_follow_the_values_and_the_tiles_cover_the_rectangle():
    values = list(np.random.default_rng(3).lognormal(0, 1.5, 60))
    rect = Rect(10, 20, 800, 500)
    rects = squarify(values, rect)
    total = sum(values)
    for v, r in zip(values, rects, strict=True):
        assert r.area == pytest.approx(rect.area * v / total, rel=1e-9)
        assert rect.x - 1e-9 <= r.x and r.x + r.w <= rect.x + rect.w + 1e-6
        assert rect.y - 1e-9 <= r.y and r.y + r.h <= rect.y + rect.h + 1e-6
    assert sum(r.area for r in rects) == pytest.approx(rect.area)
    for i, p in enumerate(rects):                     # no overlaps
        for q in rects[i + 1:]:
            dx = min(p.x + p.w, q.x + q.w) - max(p.x, q.x)
            dy = min(p.y + p.h, q.y + q.h) - max(p.y, q.y)
            assert dx <= 1e-6 or dy <= 1e-6


def test_one_value_zeros_and_two_levels():
    (whole,) = squarify([5], Rect(0, 0, 4, 3))
    assert (whole.w, whole.h) == (4, 3)
    rects = squarify([3, 0, -1, 1], Rect(0, 0, 4, 1))
    assert rects[1].area == rects[2].area == 0 and rects[0].area == pytest.approx(3)
    layout = two_level({"Tech": {"AAA": 3, "BBB": 1}, "Fin": {"CCC": 4}, "None": {"X": 0}},
                       Rect(0, 0, 400, 200), header=18)
    assert set(layout) == {"Tech", "Fin"}
    tech = layout["Tech"]
    assert tech.header is not None and tech.header.h == 18
    assert all(r.y >= tech.rect.y + 18 - 1e-9 for r in tech.items.values())
    assert sum(r.area for r in tech.items.values()) == pytest.approx(tech.rect.area - 18 * tech.rect.w)
    assert Rect(0, 0, 10, 4).inset(1) == Rect(1, 1, 8, 2)


# ------------------------------------------------------------ constituents
def report(fund, lines, day=REPORT, cik=1):
    """A fund's report from (name, CUSIP, weight, units, category[, ISIN]) lines."""
    holdings = [Holding(name, cusip=cusip, pct=pct, units=units, asset_cat=cat,
                        isin=rest[0] if rest else "")
                for name, cusip, pct, units, cat, *rest in lines]
    return FundHoldings(fund, cik, "", f"{fund} Fund", day.isoformat(), f"acc-{fund}",
                        "2026-11-25", 1e9, tuple(holdings))


SPY = report("SPY", [("Alpha Inc", A, 0.50, "NS", "EC"), ("Beta Corp", B, 0.30, "NS", "EC"),
                     ("Gamma Co", C, 0.18, "NS", "EC"), ("Cash", "", 0.02, "OU", "STIV")])
XLK = report("XLK", [("Alpha Inc", A, 0.6, "NS", "EC"), ("Beta Corp", B, 0.4, "NS", "EC")])
XLF = report("XLF", [("Gamma Co", C, 0.97, "NS", "EC"), ("Alpha Inc", A, 0.03, "NS", "EC")])


def test_constituents_are_the_equity_lines_renormalized():
    lines = constituents(report("X", [("Alpha", A, 0.30, "NS", "EC"), ("Alpha 2", A, 0.10, "NS", "EC"),
                                      ("Beta", B, 0.40, "NS", "EC"), ("Future", "F1", 0.1, "NC", "DE"),
                                      ("Cash", "", 0.1, "OU", "STIV")]))
    assert [(c.ident, c.weight) for c in lines] == [(A, 0.5), (B, 0.5)]


def test_sectors_come_from_the_select_sector_funds():
    sectors = sector_map({"XLK": XLK, "XLF": XLF, "SPY": SPY})
    assert sectors == {A: "Technology", B: "Technology", C: "Financials"}   # A weighs more in XLK


def test_weights_drift_with_prices_across_a_split_and_keep_a_filed_share():
    drifted, kept = drifted_weights({"A": 0.5, "B": 0.5}, {"A": 110, "B": 90},
                                    {"A": 100, "B": 100}, {}, REPORT, DAY)
    assert drifted == pytest.approx({"A": 0.55, "B": 0.45}) and kept == 0
    split = {"A": (Split("A", date(2026, 10, 15), 1, 2),)}
    drifted, _ = drifted_weights({"A": 0.5, "B": 0.5}, {"A": 110, "B": 90},
                                 {"A": 200, "B": 100}, split, REPORT, DAY)
    assert drifted == pytest.approx({"A": 0.55, "B": 0.45})        # 200 is 100 after 2-for-1
    # a session before the report date: its closes are on the scale before the split
    drifted, _ = drifted_weights({"A": 0.5, "B": 0.5}, {"A": 220, "B": 90},
                                 {"A": 100, "B": 100}, split, DAY, REPORT)
    assert drifted == pytest.approx({"A": 0.55, "B": 0.45})
    drifted, kept = drifted_weights({"A": 0.4, "B": 0.4, "C": 0.2}, {"A": 120, "B": 100},
                                    {"A": 100, "B": 100}, {}, REPORT, DAY)
    assert kept == 1 and drifted["C"] == pytest.approx(0.2)        # its filed share, exactly
    assert drifted["A"] == pytest.approx(0.48 / 1.1)


def test_the_change_bins_at_each_edge():
    edges = [(-0.031, 0), (-0.03, 0), (-0.025, 1), (-0.02, 1), (-0.015, 2), (-0.01, 2),
             (-0.007, 3), (-0.005, 3), (0.0, 4), (0.0049, 4), (0.005, 5), (0.01, 6),
             (0.02, 7), (0.03, 8), (0.2, 8)]
    assert [change_bin(p) for p, _ in edges] == [b for _, b in edges]
    assert change_bin(None) is None


# ---------------------------------------------------------------- OpenFIGI
class Figi:
    """Answers each POST from a list, recording the jobs."""

    def __init__(self, *replies):
        self.replies, self.bodies = list(replies), []

    def __call__(self, request, timeout):
        self.bodies.append(json.loads(request.data))
        self.request = request
        reply = self.replies.pop(0)
        if isinstance(reply, int):
            raise urllib.error.HTTPError(request.full_url, reply, "err", {"retry-after": "7"},
                                         io.BytesIO(b""))
        return io.BytesIO(json.dumps(reply).encode())


def test_openfigi_maps_cusips_to_store_tickers():
    opener = Figi([
        {"data": [{"figi": "BBG000BPH459", "ticker": "MSFT", "name": "MICROSOFT CORP",
                   "exchCode": "US"}]},
        {"data": [{"figi": "BBG000DWG505", "ticker": "BRK/B", "exchCode": "US",
                   "name": "BERKSHIRE HATHAWAY INC-CL B"}]},
        {"warning": "No identifier found."},
        {"data": [{"ticker": "AAA", "exchCode": "US"}, {"ticker": "BBB", "exchCode": "US"}]}])
    figi = OpenFigiClient(opener=opener, sleep=lambda s: None)
    out = figi.map_ids(["594918104", "084670702", "000000000", "999999999"])
    assert out["594918104"] == FigiMatch("594918104", "MSFT", "MICROSOFT CORP", "BBG000BPH459")
    assert out["084670702"].ticker == "BRK.B"
    assert out["000000000"] is None and out["999999999"] is None          # none, two
    assert opener.bodies[0][0] == {"idType": "ID_CUSIP", "idValue": "594918104",
                                   "exchCode": "US"}
    assert opener.request.get_method() == "POST"
    assert opener.request.get_header("User-agent") == "QuantHub"
    with pytest.raises(ValueError, match="at most 10"):
        figi.map_ids([f"{i:09d}" for i in range(11)])


def test_openfigi_waits_out_a_429_once():
    sleeps = []
    opener = Figi(429, [{"data": [{"ticker": "MSFT", "exchCode": "US"}]}])
    figi = OpenFigiClient(opener=opener, sleep=sleeps.append)
    assert figi.map_ids(["594918104"])["594918104"].ticker == "MSFT"
    assert 7.0 in sleeps


# ------------------------------------------------------------------- store
def test_version_17_gains_cusip_tickers_shaped_like_a_new_files(tmp_path):
    from test_schema import clock, seeded_store
    from test_schema import rows as sql_rows
    old, new = tmp_path / "old.db", tmp_path / "new.db"
    seeded_store(old, version=17)
    result = prepare_store(old, clock)
    assert (result.migrated_from, result.version) == (17, SCHEMA_VERSION) and result.backup.is_file()
    prepare_store(new, clock)
    MarketStore(new).close()
    sql = "SELECT type, name, sql FROM sqlite_master WHERE name = 'cusip_tickers'"
    shapes = [sql_rows(p, sql) for p in (old, new)]
    assert shapes[0] == shapes[1] and len(shapes[0]) == 1
    with sqlite3.connect(old) as conn:
        assert conn.execute("SELECT COUNT(*) FROM cusip_tickers").fetchone() == (0,)


# ----------------------------------------------------------------- service
def day_rows(closes):
    return [DayRow(t, c, c, c, c, 1e6, c, 10) for t, c in closes.items()]


def store_sessions(db):
    """The sessions of 2026-09-30 (the report date), Nov 25 and Nov 27."""
    market = MarketStore(db)
    for day, closes in ((REPORT, {"AAA": 100.0, "BBB": 50.0, "CCC": 20.0}),
                        (BEFORE, {"AAA": 105.0, "BBB": 49.0, "CCC": 21.0}),
                        (DAY, {"AAA": 110.0, "BBB": 47.0, "CCC": 21.3})):
        market.save_session("massive", day, day_rows(closes), datetime(2026, 11, 28, 9, 0))
    market.close()


def store_heatmap(db, mapped=(A, B), sessions=True, covers=(1, 2)):
    """SPY and two sector funds' reports as of 2026-09-30; sessions on that
    day, Nov 25 and Nov 27 (none when ``sessions`` is False); the ticker
    list and share counts; A and B mapped to AAA and BBB, C not. A filer not
    in ``covers`` has diluted shares that agree with its EPS instead."""
    at = datetime(2026, 11, 28, 9, 0)
    holdings = HoldingsStore(db)
    for r in (SPY, XLK, XLF):
        holdings.save(r, at, "sha")
    holdings.close()
    if sessions:
        store_sessions(db)
    market = MarketStore(db)
    market.save_tickers("massive", [TickerInfo("AAA", "Alpha Inc", "CS", "XNAS", 1),
                                    TickerInfo("BBB", "Beta Corp", "CS", "XNYS", 2),
                                    TickerInfo("CCC", "Gamma Co", "CS", "XNYS", 3)], at)
    market.finish_tickers("massive", at, at)
    counts = {1: 1e9, 2: 5e8}
    market.save_frame("dei", "EntityCommonStockSharesOutstanding", "shares", "CY2026Q4I",
                      [FrameFact(c, date(2026, 10, 20), counts[c]) for c in covers], at)
    for frame, each in ((DILUTED_FRAME, 1.0), (EPS_FRAME, 0.0), (INCOME_FRAME, 2.0)):
        market.save_frame(*frame, "CY2026Q3", [
            FrameFact(c, date(2026, 9, 30), n * each or 2.0, start=date(2026, 7, 1))
            for c, n in counts.items() if c not in covers], at)
    names = {A: "AAA", B: "BBB"}
    market.save_cusips([CusipTicker(c, names[c], "", "", at) for c in mapped])
    market.close()


class FakeFigi:
    def __init__(self):
        self.asked = []

    def map_ids(self, idents):
        self.asked.append(list(idents))
        tickers = {A: "AAA", B: "BBB", C: "CCC", IE1: "DDD", IE2: "EEE"}
        return {i: (FigiMatch(i, tickers[i]) if i in tickers else None) for i in idents}


def heatmap_service(db, identity="", figi=None, watchlist=("AAA", "ZZZ"), now=DAY):
    store = MarketStore(db)
    holdings = FundHoldingsService(HoldingsStore(db), identity)
    market = MarketSummaryService(store, None, now=lambda: datetime(2026, 11, 27, 18, 0,
                                                                    tzinfo=NEW_YORK))
    return HeatmapService(holdings, market, store, figi or FakeFigi(), lambda: list(watchlist),
                          now=lambda: datetime.combine(now, datetime.min.time()))


def test_the_index_from_stored_reports_and_a_session(tmp_path):
    db = tmp_path / "store.db"
    store_heatmap(db)
    view = heatmap_service(db).view("S&P 500")
    assert (view.day, view.previous_day, view.unmapped, view.filed_weights) == (DAY, BEFORE, 1, 1)
    by = {t.key: t for t in view.tiles}
    assert list(by) == ["AAA", "BBB", f"CUSIP {C}"]                  # heaviest first
    # g = 1.1 and 0.94; the unmapped C keeps its filed 0.18 / 0.98
    assert by["AAA"].weight == pytest.approx(0.55 / 1.0192)
    assert by[f"CUSIP {C}"].weight == pytest.approx(0.18 / 0.98)
    assert by["AAA"].sector == "Technology" and by[f"CUSIP {C}"].sector == "Financials"
    assert by["AAA"].pct == pytest.approx(110 / 105 - 1) and by["AAA"].bin == 8
    assert by["BBB"].bin == 0 and by[f"CUSIP {C}"].change is None
    assert by["AAA"].cap.value == pytest.approx(110 * 1e9)
    assert view.sector_dates == {"XLK": "2026-09-30", "XLF": "2026-09-30"}
    assert "1 stock has no ticker yet" in view.note
    with pytest.raises(ValueError, match="no DIA holdings stored for the Dow"):
        heatmap_service(db).view("Dow")


def test_a_lone_old_session_doesnt_move_the_weights(tmp_path):
    """World's Fetch stores lone sessions, such as last December 31 (D179).
    The weights filed on 2026-09-30 aren't moved by the prices since then."""
    db = tmp_path / "store.db"
    store_heatmap(db, sessions=False)
    market = MarketStore(db)
    at = datetime(2026, 11, 28, 9, 0)
    for day, a in ((date(2025, 12, 31), 50.0), (BEFORE, 105.0), (DAY, 110.0)):
        market.save_session("massive", day, day_rows({"AAA": a, "BBB": 50.0}), at)
    view = heatmap_service(db).view("S&P 500")
    # AAA more than doubled since December; it keeps its filed share.
    assert next(t for t in view.tiles if t.key == "AAA").weight == pytest.approx(0.5 / 0.98)
    assert ("weights as filed on 2026-09-30: no session stored from the week before it "
            "(backfill on the Movers page)") in view.note
    # A session a few days before the report date is near enough.
    market.save_session("massive", date(2026, 9, 25), day_rows({"AAA": 100.0, "BBB": 50.0}), at)
    market.close()
    near = heatmap_service(db).view("S&P 500")
    assert next(t for t in near.tiles if t.key == "AAA").weight > 0.52
    assert "weights as filed on" not in near.note


def test_fetching_plans_the_reports_then_maps_whats_missing(tmp_path):
    db = tmp_path / "store.db"
    store_heatmap(db)
    with pytest.raises(SecError, match=r"\[sec\] identity"):
        heatmap_service(db).steps("S&P 500")
    figi = FakeFigi()
    svc = heatmap_service(db, identity="Test Person test@example.com", figi=figi)
    labels = [s.label for s in svc.steps("S&P 500")]
    assert (labels[0], labels[-1], len(labels)) == ("SPY's N-PORT", "the identifiers to map", 13)
    plan = svc.plan_mapping()
    assert plan.note == "1 of 3 identifiers to map" and [s.spacing_s for s in plan.more] == [2.4]
    assert plan.more[0].run().note == "OpenFIGI: 1 of 1 mapped" and figi.asked == [[C]]
    view = svc.view("S&P 500")
    assert view.unmapped == 0 and view.filed_weights == 0
    later = heatmap_service(db, identity="x y@z.com", figi=figi, now=date(2027, 3, 1))
    assert later.plan_mapping().note == "3 of 3 identifiers to map"      # 90 days on


def test_the_watchlist_takes_sectors_through_the_cusip_map(tmp_path):
    db = tmp_path / "store.db"
    store_heatmap(db)
    view = heatmap_service(db).view(WATCHLIST)
    assert [(t.key, t.sector, t.weight) for t in view.tiles] == [("AAA", "Technology", None),
                                                                ("ZZZ", OTHER, None)]
    assert "not in the session: ZZZ" in view.note
    assert UNCLASSIFIED == "Unclassified"


def test_with_no_session_stored_the_map_is_the_holdings_alone(tmp_path):
    """D151: before any session is fetched (Movers' Fetch latest), the index
    still comes from the stored reports, at the weights as filed, in its
    sectors, with no closes, changes or caps; the note says where sessions
    come from."""
    db = tmp_path / "store.db"
    store_heatmap(db, sessions=False)
    svc = heatmap_service(db)
    view = svc.view("S&P 500")
    assert (view.day, view.previous_day, view.sessions) == (None, None, ())
    assert (view.unmapped, view.filed_weights) == (1, 3)
    by = {t.key: t for t in view.tiles}
    assert list(by) == ["AAA", "BBB", f"CUSIP {C}"]
    # the equity lines renormalized, cash left out: 0.50, 0.30 and 0.18 of 0.98
    assert [t.weight for t in by.values()] == pytest.approx([0.50 / 0.98, 0.30 / 0.98,
                                                             0.18 / 0.98])
    assert by["AAA"].sector == "Technology" and by[f"CUSIP {C}"].sector == "Financials"
    assert all(t.close is None and t.change is None and t.cap is None and t.bin is None
               for t in view.tiles)
    assert view.note.startswith(NO_SESSION) and "weights as filed on" not in view.note
    assert "press Fetch latest on the Movers page" in view.note
    watch = svc.view(WATCHLIST)
    assert (watch.day, [t.key for t in watch.tiles]) == (None, ["AAA", "ZZZ"])
    assert watch.note == NO_SESSION                       # no "not in the session" for each
    with pytest.raises(ValueError, match="no DIA holdings stored for the Dow"):
        svc.view("Dow")
    with pytest.raises(ValueError, match="no sessions stored"):
        svc.view("S&P 500", DAY)                          # a session asked for must be stored
    store_sessions(db)
    assert heatmap_service(db).view("S&P 500").day == DAY


# ------------------------------------------ lines filed without a CUSIP (D153)
def test_a_line_filed_without_a_cusip_goes_by_its_isin():
    """N-PORT gives a security with no CUSIP the placeholder 000000000. Such
    a line goes by its ISIN, so two are never summed into one; a line with
    neither identifier is left out."""
    bad = IE1[:-1] + str((int(IE1[-1]) + 1) % 10)                  # a wrong check digit
    assert line_id(A, US_A) == A and line_id(" 594918104 ", "") == "594918104"
    assert [line_id(c, IE1) for c in ("000000000", "", "N/A", "12345")] == [IE1] * 4
    assert line_id("000000000", bad) == "" and line_id("", "") == ""
    assert (id_label(A), id_label(IE1)) == (f"CUSIP {A}", f"ISIN {IE1}")
    lines = constituents(report("SPY", [("Alpha Inc", A, 0.50, "NS", "EC", US_A),
                                        ("Delta plc", "000000000", 0.20, "NS", "EC", IE1),
                                        ("Epsilon Ltd", "000000000", 0.20, "NS", "EC", IE2),
                                        ("Unknown", "000000000", 0.10, "NS", "EC", bad)]))
    assert [c.ident for c in lines] == [A, IE1, IE2]
    assert [c.weight for c in lines] == pytest.approx([0.5 / 0.9, 0.2 / 0.9, 0.2 / 0.9])


def test_sectors_meet_a_stock_by_cusip_or_isin():
    """A sector fund's line is recorded under its identifier and its ISIN:
    the lines filed without a CUSIP keep their own sectors, and a stock one
    filing names by ISIN alone still meets its sector."""
    xlk = report("XLK", [("Alpha Inc", "000000000", 0.7, "NS", "EC", US_A),
                         ("Delta plc", "000000000", 0.3, "NS", "EC", IE1)])
    xlf = report("XLF", [("Epsilon Ltd", "000000000", 0.6, "NS", "EC", IE2),
                         ("Gamma Co", C, 0.4, "NS", "EC")])
    assert sector_map({"XLK": xlk, "XLF": xlf}) == {
        US_A: "Technology", IE1: "Technology", IE2: "Financials", C: "Financials"}


def test_openfigi_asks_an_isin_as_one():
    """A valid ISIN goes as ID_ISIN; anything else as a CUSIP."""
    opener = Figi([{"data": [{"ticker": "DDD", "exchCode": "US"}]},
                   {"warning": "No identifier found."}])
    out = OpenFigiClient(opener=opener, sleep=lambda s: None).map_ids([IE1.lower(), "000000000"])
    assert [(j["idType"], j["idValue"]) for j in opener.bodies[0]] == [
        ("ID_ISIN", IE1), ("ID_CUSIP", "000000000")]
    assert out[IE1] == FigiMatch(IE1, "DDD") and out["000000000"] is None


def test_lines_filed_without_a_cusip_are_mapped_by_isin_and_drawn_apart(tmp_path):
    """End to end: the index's lines filed without a CUSIP are planned for
    OpenFIGI by ISIN, then drawn as their own tiles in their own sectors.
    Before D153 they were summed into one tile, "CUSIP 000000000"."""
    db = tmp_path / "store.db"
    holdings = HoldingsStore(db)
    at = datetime(2026, 11, 28, 9, 0)
    for r in (report("SPY", [("Alpha Inc", A, 0.50, "NS", "EC", US_A),
                             ("Delta plc", "000000000", 0.30, "NS", "EC", IE1),
                             ("Epsilon Ltd", "000000000", 0.20, "NS", "EC", IE2)]),
              report("XLK", [("Alpha Inc", "000000000", 0.7, "NS", "EC", US_A),
                             ("Delta plc", "000000000", 0.3, "NS", "EC", IE1)]),
              report("XLF", [("Epsilon Ltd", "000000000", 1.0, "NS", "EC", IE2)])):
        holdings.save(r, at, "sha")
    holdings.close()
    figi = FakeFigi()
    svc = heatmap_service(db, identity="Test Person test@example.com", figi=figi)
    before = svc.view("S&P 500")
    assert [t.key for t in before.tiles] == [f"CUSIP {A}", f"ISIN {IE1}", f"ISIN {IE2}"]
    assert before.unmapped == 3 and "3 stocks have no ticker yet" in before.note
    plan = svc.plan_mapping()
    assert plan.note == "4 of 4 identifiers to map"           # XLK names Alpha by ISIN
    assert [s.run().note for s in plan.more] == ["OpenFIGI: 3 of 4 mapped"]
    assert figi.asked == [[A, IE1, IE2, US_A]]
    view = svc.view("S&P 500")
    assert [(t.key, t.sector, t.ident) for t in view.tiles] == [
        ("AAA", "Technology", A), ("DDD", "Technology", IE1), ("EEE", "Financials", IE2)]
    assert [t.weight for t in view.tiles] == pytest.approx([0.5, 0.3, 0.2])
    assert (view.unmapped, view.unclassified) == (0, 0)
