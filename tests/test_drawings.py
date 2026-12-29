"""Your lines on the candles (D205): where a kept line goes after a dividend
or a split, on either basis and either axis, moving one, the ruler's words,
and the store with its migration."""

from __future__ import annotations

import math
from dataclasses import replace
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from quant_hub.data.chart_bars import chart_bars
from quant_hub.data.drawings import LEVEL, TREND, Drawing, End, Surface, measured
from quant_hub.data.market_summary import Split
from quant_hub.data.trading_calendar import trading_days
from quant_hub.data.types import PriceBasis, PriceHistory
from quant_hub.services.drawings import DrawingService
from quant_hub.storage.bar_store import StorageError
from quant_hub.storage.drawing_store import V31_TABLES, DrawingStore
from quant_hub.storage.schema import SCHEMA_VERSION, prepare_store

DAYS = trading_days(date(2024, 1, 2), date(2025, 12, 31))
MADE = datetime(2026, 1, 5, 10, 30)


def table(days=DAYS, seed: int = 3) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    close = 400 * np.exp(np.cumsum(rng.normal(0.0002, 0.012, len(days))))
    open_ = close * np.exp(rng.normal(0, 0.004, len(days)))
    return pd.DataFrame({"open": open_, "high": np.maximum(open_, close) * 1.006,
                         "low": np.minimum(open_, close) * 0.994, "close": close},
                        index=pd.DatetimeIndex(days))


def bars(frame: pd.DataFrame, basis: PriceBasis = PriceBasis.TRADED):
    return chart_bars(PriceHistory("MSFT", "file", frame, basis=basis))


def with_dividends(frame: pd.DataFrame, every: int = 63, paid: float = 2.0) -> pd.DataFrame:
    """The adjusted prices: each dividend takes D/P off everything before it."""
    f = np.ones(len(frame))
    for ex in range(every, len(frame), every):
        f[:ex] *= 1 - paid / frame["close"].iloc[ex - 1]
    return frame.mul(f, axis=0)


def level(k: int, price: float, close: float, days=DAYS) -> Drawing:
    return Drawing("k", "MSFT", LEVEL, (End(days[k], price, close),), False, MADE)


def trend(a: tuple, b: tuple, log: bool = False) -> Drawing:
    """From (day's index, price, close) to another."""
    return Drawing("t", "MSFT", TREND, tuple(End(DAYS[k], p, c) for k, p, c in (a, b)), log, MADE)


def kept(frame: pd.DataFrame, a: int, b: int, log: bool = False) -> Drawing:
    """A trend line a hair above two days' lows, so no touch is a tie."""
    return trend(*((k, 1.0001 * frame["low"].iloc[k], frame["close"].iloc[k]) for k in (a, b)), log=log)


def touched(line, frame: pd.DataFrame) -> list[int]:
    return [i for i in range(len(frame))
            if frame["low"].iloc[i] <= line.at(i) <= frame["high"].iloc[i]]


# --------------------------------------------------------- on both scales

@pytest.mark.parametrize("seed", range(6))
def test_a_line_touches_the_same_candles_on_traded_and_adjusted_prices(seed):
    traded = table(seed=seed)
    adjusted = with_dividends(traded)
    here, there = Surface(bars(traded)), Surface(bars(adjusted, PriceBasis.ADJUSTED), (),
                                                 bars(traded), adjusted=True)
    lines = [level(200, float(traded["close"].median()), traded["close"].iloc[200]),
             kept(traded, 60, 300), kept(traded, 60, 300, log=True)]
    for drawing in lines:
        a, b = here.place(drawing), there.place(drawing)
        assert touched(a, traded) == touched(b, adjusted) != []


def test_on_adjusted_candles_a_level_steps_at_each_dividend_and_ends_flat():
    traded = table()
    there = Surface(bars(with_dividends(traded), PriceBasis.ADJUSTED), (), bars(traded), True)
    line = there.place(level(200, 400.0, traded["close"].iloc[200]))
    x, price = line.path(-0.5, len(DAYS) - 0.5, log=False)
    steps = np.unique(x[1:-1])
    assert steps.tolist() == [k - 0.5 for k in range(63, len(DAYS), 63)]      # between candles
    assert (np.diff(np.unique(price.round(9))) > 0).all() and price[-1] == pytest.approx(400.0)
    assert line.at(0) < line.at(200) < 400.0
    assert line.at(62.6) == line.at(63) > line.at(62.4) == line.at(62)


def test_a_point_on_either_basis_is_kept_as_a_traded_price():
    traded = table()
    adjusted = with_dividends(traded)
    there = Surface(bars(adjusted, PriceBasis.ADJUSTED), (), bars(traded), True)
    end = there.end(100.3, 350.0)
    f = adjusted["close"].iloc[100] / traded["close"].iloc[100]
    assert (end.day, end.close) == (DAYS[100], traded["close"].iloc[100])
    assert end.price == pytest.approx(350.0 / f, rel=1e-4)       # f is held to the cent
    line = there.place(Drawing("t", "MSFT", TREND, (end, there.end(300, 360.0)), False, MADE))
    assert [line.at(100), line.at(300)] == pytest.approx([350.0, 360.0])


# ----------------------------------------------------------------- splits

def test_a_level_moves_with_a_split_when_its_candle_does():
    # The design's example: 400 with that day's close at 410; 4 for 1 makes it 102.50.
    frame = table()
    frame.loc[frame.index[100], ["open", "high", "low", "close"]] = [408, 412, 399, 410]
    drawing = level(100, 400.0, 410.0)
    assert Surface(bars(frame)).place(drawing).at(100) == 400.0       # not fetched again yet
    after = Surface(bars(frame / 4)).place(drawing)
    assert after.at(100) == pytest.approx(100.0) and after.at(400) == pytest.approx(100.0)


@pytest.mark.parametrize("moved", [1.004, 0.996])
def test_a_corrected_close_does_not_move_a_line(moved):
    frame = table()
    drawing = level(100, 400.0, float(frame["close"].iloc[100]) * moved)
    assert Surface(bars(frame)).place(drawing).at(100) == 400.0


def test_a_small_stock_dividend_does():
    frame = table()
    drawing = level(100, 400.0, float(frame["close"].iloc[100]))
    assert Surface(bars(frame / 1.05)).place(drawing).at(100) == pytest.approx(400 / 1.05)


def test_each_end_of_a_trend_line_moves_with_its_own_day():
    frame = table()
    drawing = kept(frame, 60, 300)
    split = Surface(bars(frame / 4)).place(drawing)
    assert touched(split, frame / 4) == touched(Surface(bars(frame)).place(drawing), frame)
    # One end drawn before the split and one after, on prices since divided.
    old, new = drawing.ends
    mixed = replace(drawing, ends=(old, End(new.day, new.price / 4, new.close / 4)))
    assert Surface(bars(frame / 4)).place(mixed).values == pytest.approx(split.values)


def test_a_split_the_bars_are_not_divided_by_steps_the_line_there():
    frame = table()
    raw = frame.copy()
    raw.iloc[250:] /= 4                                  # as traded, across a 4 for 1
    split = Split("MSFT", DAYS[250], 1.0, 4.0)
    line = Surface(bars(raw), (split,)).place(kept(raw, 300, 400))
    whole = Surface(bars(frame / 4)).place(kept(frame / 4, 300, 400))
    assert line.at(350) == pytest.approx(whole.at(350))
    # An end from before it is on the old scale, and the line runs on across.
    across = Surface(bars(raw), (split,)).place(kept(raw, 200, 300))
    divided = Surface(bars(frame / 4)).place(kept(frame / 4, 200, 300))
    assert [across.at(k) for k in (220, 249, 250, 400)] == pytest.approx(
        [f * divided.at(k) for k, f in ((220, 4), (249, 4), (250, 1), (400, 1))])
    low = Surface(bars(raw), (split,)).place(level(300, 100.0, raw["close"].iloc[300]))
    assert low.at(249) == pytest.approx(400.0) and low.at(250) == pytest.approx(100.0)


# ------------------------------------------------------------------- axes

@pytest.mark.parametrize("drawn_on_log", [False, True])
def test_a_line_passes_the_same_prices_on_both_axes(drawn_on_log):
    frame = table()
    line = Surface(bars(frame)).place(trend((50, 200.0, frame["close"].iloc[50]),
                                            (350, 420.0, frame["close"].iloc[350]), drawn_on_log))
    for shown_on_log in (False, True):
        x, price = line.path(-0.5, 500.0, shown_on_log)
        assert x[0] == 50 and x[-1] == 500.0             # from its first end, on to the right
        assert price == pytest.approx([line.at(v) for v in x])
        assert (len(x) == 2) == (shown_on_log == drawn_on_log)      # straight on its own
    middle = math.sqrt(200 * 420) if drawn_on_log else 310.0
    assert line.at(200) == pytest.approx(middle)


def test_a_falling_line_stops_at_zero_on_a_log_axis():
    frame = table()
    line = Surface(bars(frame)).place(trend((50, 400.0, frame["close"].iloc[50]),
                                            (150, 200.0, frame["close"].iloc[150])))
    x, price = line.path(0.0, 500.0, True)
    assert (price > 0).all() and 245 < x[-1] <= 250
    assert len(line.path(400.0, 500.0, True)[0]) == 0


# ------------------------------------------------- days that aren't stored

def test_an_end_with_no_stored_close_takes_the_other_ones():
    frame = table()
    drawing = kept(frame, 60, 300)
    for gone in (60, 300):
        there = Surface(bars((frame / 4).drop(frame.index[gone])))
        assert there.place(drawing).values == pytest.approx(
            Surface(bars(frame / 4)).place(drawing).values)
    assert Surface(bars(frame.drop(frame.index[[60, 300]]))).place(drawing) is None
    assert Surface(bars(frame.iloc[:200])).place(level(300, 400.0, 400.0)) is None


@pytest.mark.parametrize("cut", [slice(100, None), slice(None, 200)])
def test_a_line_from_before_or_after_the_stored_days_keeps_its_slope(cut):
    frame = table()
    drawing = kept(frame, 60, 300)
    whole, part = Surface(bars(frame)).place(drawing), Surface(bars(frame.iloc[cut])).place(drawing)
    offset = cut.start or 0
    assert part.slots == (60 - offset, 300 - offset)
    assert part.at(150 - offset) == pytest.approx(whole.at(150))


def test_with_adjusted_prices_alone_a_line_sits_on_them_until_traded_ones_come():
    traded = table()
    adjusted = with_dividends(traded, paid=8.0)
    alone = Surface(bars(adjusted, PriceBasis.ADJUSTED), adjusted=True)
    assert alone.unscaled
    end = alone.level(100, float(adjusted["low"].iloc[100]))
    drawing = Drawing("k", "MSFT", LEVEL, (end,), False, MADE)
    assert alone.place(drawing).at(100) == pytest.approx(adjusted["low"].iloc[100], abs=0.01)
    assert Surface(bars(traded)).place(drawing).at(100) == pytest.approx(
        traded["low"].iloc[100], abs=0.01)


# ------------------------------------------------------------- moving one

@pytest.mark.parametrize("log", [False, True])
@pytest.mark.parametrize("basis", list(PriceBasis))
def test_a_line_dragged_by_its_middle_stays_parallel_and_under_the_pointer(log, basis):
    traded = table()
    shown = traded if basis is PriceBasis.TRADED else with_dividends(traded)
    quoted = None if basis is PriceBasis.TRADED else bars(traded)
    there = Surface(bars(shown, basis), (), quoted, basis is not PriceBasis.TRADED)
    line = there.place(kept(traded, 60, 300, log))
    moved = there.place(there.shifted(line, 150.0, 170.0, 1.1 * line.at(170)))
    assert moved.slots == (80, 320) and moved.at(170) == pytest.approx(1.1 * line.at(170))
    gaps = moved.value([80, 200, 320]) - line.value([60, 180, 300])
    ratios = moved.value([80, 200, 320]) / line.value([60, 180, 300])
    assert np.ptp(ratios if log else gaps) == pytest.approx(0.0, abs=1e-9)


def test_a_dragged_line_stops_at_the_stored_days_and_a_missing_one_does_not_bend_it():
    frame = table().drop(pd.Timestamp(DAYS[320]))
    there = Surface(bars(frame))
    line = there.place(kept(frame, 60, 300))
    moved = there.place(there.shifted(line, 150.0, 170.0, line.at(150)))
    assert moved.slots[0] == 80 and moved.slots[1] in (319, 321)
    assert moved.at(200) == pytest.approx(line.at(180))
    far = there.place(there.shifted(line, 150.0, 900.0, 400.0))
    assert far.slots[1] == len(DAYS) - 1 and far.slots[0] == len(DAYS) - 1 - 240
    assert there.shifted(line, 150.0, 170.0, -5.0) is None


def test_an_end_can_pass_the_other_one_but_not_share_its_day():
    frame = table()
    there = Surface(bars(frame))
    line = there.place(kept(frame, 60, 300))
    turned = there.with_end(line, 0, 350.2, 410.0)
    assert [e.day for e in turned.ends] == [DAYS[300], DAYS[350]]
    assert turned.ends[1].price == pytest.approx(410.0)
    assert there.with_end(line, 0, 300.4, 410.0) is None


def test_a_level_is_kept_in_whole_cents():
    there = Surface(bars(table()))
    assert there.level(100, 400.12345).price == 400.12
    assert there.level(100, 0.123456).price == 0.1235
    assert there.level(100, -1.0) is None and there.end(100, math.nan) is None


@pytest.mark.parametrize("ends", [
    (), (End(DAYS[0], -1.0, 5.0),), (End(DAYS[0], math.nan, 5.0),), (End(DAYS[0], 5.0, 0.0),),
    (End(DAYS[0], 5.0, 5.0), End(DAYS[1], 5.0, 5.0))])
def test_a_level_that_is_not_one_is_refused(ends):
    with pytest.raises(ValueError, match="line"):
        Drawing("k", "MSFT", LEVEL, ends, False, MADE)


# -------------------------------------------------------------- the ruler

@pytest.mark.parametrize(("a", "b", "says"), [
    ((10, 400.0), (33, 412.4), "+$12.40  +3.10%  23 sessions"),
    ((33, 412.4), (10, 400.0), "+$12.40  +3.10%  23 sessions"),      # dragged to the left
    ((10, 412.3), (11, 400.0), "−$12.30  −2.98%  1 session"),
    ((10, 400.0), (10, 398.0), "−$2.00  −0.50%  0 sessions"),
    ((10, 400.0), (12, 400.001), "$0.00  0.00%  2 sessions"),
    ((10, 0.5), (12, 0.5125), "+$0.0125  +2.50%  2 sessions")])
def test_the_ruler_reads_from_the_earlier_candle(a, b, says):
    assert measured(a, b) == says


# -------------------------------------------------------------- the store

def test_lines_are_kept_by_ticker_under_any_spelling_and_a_deleted_one_can_return():
    store = DrawingStore(":memory:")
    service = DrawingService(store)
    flat = replace(level(3, 400.0, 401.5), ticker="ABC.B")
    slope = replace(trend((1, 390.0, 391.0), (9, 410.0, 409.0), log=True), ticker="ABC.B",
                    made_at=MADE + timedelta(minutes=1))
    for one in (slope, flat, flat, level(3, 1.0, 1.0)):
        service.save(replace(one, key=one.key + one.ticker))
    names = [replace(d, key=d.key[0]) for d in service.of("abc-b")]
    assert names == [flat, slope] == [replace(d, key=d.key[0]) for d in service.of("ABC/B")]
    first = service.of("ABC.B")[0]
    service.save(replace(first, deleted_at=MADE))
    assert [d.kind for d in service.of("ABC.B")] == [TREND]
    assert store._conn.execute("SELECT COUNT(*) FROM drawings").fetchone() == (3,)
    service.save(first)
    assert first in service.of("ABC.B")
    store.close()
    with pytest.raises(StorageError):
        store.save(first)


def test_an_older_store_gains_the_table_and_a_new_one_has_the_same(tmp_path):
    from export_fixtures import dump
    from test_schema import clock, rows, seeded_store
    old, new = tmp_path / "old" / "market_data.db", tmp_path / "new.db"
    old.parent.mkdir()
    seeded_store(old, version=30)
    before = dump(old)
    result = prepare_store(old, clock)
    assert (result.migrated_from, result.version) == (30, SCHEMA_VERSION)
    assert dump(result.backup) == before and set(before) <= set(dump(old))
    prepare_store(new, clock)
    DrawingStore(new).close()
    sql = "SELECT type, name, sql FROM sqlite_master WHERE name='drawings'"
    assert rows(old, sql) == rows(new, sql) and len(rows(old, sql)) == len(V31_TABLES) == 1
