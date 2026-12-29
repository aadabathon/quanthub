"""The marks on the Chart page (D202): where a price from one day belongs on
the candles drawn, across splits and dividends, what each mark says, and
what the service finds in the store and says when it finds nothing."""

from __future__ import annotations

import math
from datetime import UTC, date, datetime, time, timedelta

import numpy as np
import pandas as pd
import pytest

from quant_hub.data.activity import ActivityFile, Kind, Transaction
from quant_hub.data.alerts import Alert, level_on, parse
from quant_hub.data.chart_bars import DAY, MONTH, WEEK, ChartBars, chart_bars
from quant_hub.data.chart_marks import (
    ALERTS,
    BUY,
    DIVIDEND,
    DIVIDENDS,
    KINDS,
    RESULT,
    RESULTS,
    SELL,
    SPLIT,
    TRADES,
    MarkRecords,
    by_candle,
    chart_marks,
    said,
    same_ticker,
)
from quant_hub.data.dividends import DividendRecord
from quant_hub.data.earnings import releases
from quant_hub.data.filings import Filing
from quant_hub.data.market_summary import Split
from quant_hub.data.positions import OptionContract
from quant_hub.data.trading_calendar import trading_days
from quant_hub.data.types import PriceBasis, PriceHistory

DAYS = trading_days(date(2024, 1, 2), date(2025, 12, 31))


def frame(days, seed: int = 3, start: float = 100.0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    close = start * np.exp(np.cumsum(rng.normal(0.0003, 0.012, len(days))))
    open_ = close * np.exp(rng.normal(0, 0.003, len(days)))
    return pd.DataFrame({"open": open_, "high": np.maximum(open_, close) * 1.005,
                         "low": np.minimum(open_, close) * 0.995, "close": close},
                        index=pd.DatetimeIndex(days))


def bars_of(table: pd.DataFrame, basis: PriceBasis = PriceBasis.TRADED) -> ChartBars:
    return chart_bars(PriceHistory("MSFT", "massive", table, basis=basis))


def alert(text: str, day: date) -> Alert:
    return Alert(parse(text), datetime.combine(day, time(12)), "a reason")


def trade(day: date, kind: Kind, shares: float, paid: float, **more) -> Transaction:
    q = shares if kind in (Kind.BUY, Kind.COVER, Kind.REINVEST) else -shares
    m = 100.0 if more.get("option") else 1.0
    return Transaction(day, kind, -q * paid * m, symbol="MSFT", quantity=q, price=paid, **more)


def on_every_slot(line, bars: ChartBars) -> np.ndarray:
    return np.array([line.at(s) for s in range(len(bars.days))])


def with_dividends(traded: pd.DataFrame, exs, cash: float) -> tuple[pd.DataFrame, np.ndarray]:
    """The adjusted frame by the design's formula, and its factor."""
    f = np.ones(len(traded))
    for ex in exs:
        f[:ex] *= 1 - cash / traded["close"].iloc[ex - 1]
    return traded.mul(f, axis=0), f


# --------------------------------------------------------- an alert's level

def test_a_level_touches_the_same_days_on_both_scales():
    for seed in range(12):
        traded = frame(DAYS, seed)
        adjusted, f = with_dividends(traded, range(40, len(DAYS), 63), 1.1)
        level = float(np.median(traded["close"]))
        records = MarkRecords(alerts=(alert(f"MSFT touch <= {level:.2f}", DAYS[10]),))
        quoted, drawn = bars_of(traded), bars_of(adjusted, PriceBasis.ADJUSTED)
        a = on_every_slot(chart_marks(quoted, records).alerts[0], quoted)
        b = on_every_slot(chart_marks(drawn, records, quoted, True).alerts[0], drawn)
        assert np.isnan(a[:10]).all() and np.isnan(b[:10]).all()
        np.testing.assert_allclose(b[10:], a[10:] * f[10:], rtol=1e-12)
        touched = [(bars.candles[DAY].low[10:] <= x[10:]).tolist()
                   for bars, x in ((quoted, a), (drawn, b))]
        assert touched[0] == touched[1] and 0 < sum(touched[0]) < len(DAYS) - 10


def test_closes_rounded_to_the_cent_still_step_only_at_the_dividends():
    traded = frame(DAYS, 4, 40.0).round(2)
    exs = list(range(40, len(DAYS), 63))
    adjusted, f = with_dividends(traded, exs, 0.4)
    records = MarkRecords(alerts=(alert("MSFT close <= 40", DAYS[0]),))
    quoted, drawn = bars_of(traded), bars_of(adjusted.round(2), PriceBasis.ADJUSTED)
    line = chart_marks(drawn, records, quoted, True).alerts[0]
    assert line.starts.tolist() == [0, *exs]
    assert np.abs(on_every_slot(line, drawn) - 40 * f).max() < 0.011


@pytest.mark.parametrize("divided", [True, False])
def test_a_level_moves_with_a_split_when_the_candles_do(divided):
    table, at = frame(DAYS, 5, 400.0), 300
    split = Split("MSFT", DAYS[at], 1, 4)
    if divided:
        table = table / 4                                    # the source rewrote its history
    else:
        table.iloc[at:] /= 4                                 # it left the split in
    bars, watched = bars_of(table), alert("MSFT close <= 380", DAYS[200])
    line = chart_marks(bars, MarkRecords(alerts=(watched,), splits=(split,))).alerts[0]
    levels = on_every_slot(line, bars)[200:]
    if divided:
        assert levels == pytest.approx(95.0)
    else:                                                    # as the alert's own check has it
        assert levels.tolist() == [level_on(watched.condition, DAYS[200], d, [split])
                                   for d in DAYS[200:]]
        assert set(levels) == {380.0, 95.0}
    assert "(95.00 after splits)" in line.text


def test_a_store_behind_a_split_keeps_the_old_level_until_it_catches_up():
    table = frame(DAYS[:300], 5, 400.0)                      # nothing since the split
    split = Split("MSFT", DAYS[300], 1, 4)
    before, after = alert("MSFT close <= 380", DAYS[200]), alert("MSFT close <= 95", DAYS[305])
    bars = bars_of(table)
    lines = chart_marks(bars, MarkRecords(alerts=(before, after), splits=(split,))).alerts
    assert [line.levels.tolist() for line in lines] == [[380.0], [380.0]]
    assert [line.starts.tolist() for line in lines] == [[200], [299]]     # set after: at the end


def level_across(split_to: float, divided: bool, overnight: float) -> list[float]:
    """A level of 105 set before a 1-for-``split_to`` split, over a night that
    truly moved by ``overnight``."""
    table, at = frame(DAYS, 6), 250
    table.iloc[at:] *= table["close"].iloc[at - 1] / table["open"].iloc[at] * (1 + overnight)
    if not divided:
        table.iloc[at:] /= split_to
    return chart_marks(bars_of(table), MarkRecords(
        alerts=(alert("MSFT close <= 105", DAYS[0]),),
        splits=(Split("MSFT", DAYS[at], 1, split_to),))).alerts[0].levels.tolist()


@pytest.mark.parametrize("overnight", [-0.04, 0.0, 0.04])
def test_a_five_for_four_is_read_off_the_bars_though_no_guard_names_it(overnight):
    assert level_across(1.25, True, overnight) == pytest.approx([84.0])
    assert level_across(1.25, False, overnight) == pytest.approx([105.0, 84.0])


@pytest.mark.parametrize("overnight", [-0.03, 0.0, 0.03])
def test_a_small_stock_dividend_is_never_decided_by_an_ordinary_night(overnight):
    assert level_across(1.03, True, overnight) == pytest.approx([105 / 1.03])


def test_adjusted_candles_with_no_traded_ones_say_the_level_is_not_scaled():
    bars = bars_of(frame(DAYS), PriceBasis.ADJUSTED)
    records = MarkRecords(alerts=(alert("MSFT close <= 90", DAYS[5]),))
    found = chart_marks(bars, records, None, adjusted=True)
    assert found.unscaled and found.alerts[0].levels.tolist() == [90.0]
    assert not chart_marks(bars, records).unscaled


def test_a_level_waits_for_the_first_day_both_series_have():
    traded = frame(DAYS)
    adjusted, _f = with_dividends(traded, [400], 2.0)
    quoted, drawn = bars_of(traded.iloc[100:]), bars_of(adjusted, PriceBasis.ADJUSTED)
    line = chart_marks(drawn, MarkRecords(alerts=(alert("MSFT close <= 90", DAYS[5]),)), quoted,
                       True).alerts[0]
    assert line.starts.tolist() == [100, 400] and math.isnan(line.at(99))


def test_an_alert_set_before_the_first_bar_starts_with_it():
    bars = bars_of(frame(DAYS))
    line = chart_marks(bars, MarkRecords(alerts=(alert("MSFT touch >= 90", date(2023, 6, 1)),)))
    assert line.alerts[0].starts.tolist() == [0]
    assert line.alerts[0].text == "your alert: trades at or above 90, set Jun 01, 2023"


# ------------------------------------------------------------------ trades

def test_a_trade_says_what_you_did_and_keeps_its_own_price():
    table = frame(DAYS)
    paid = [round(float(table["close"].iloc[k]), 2) for k in (50, 60, 70, 80)]
    kinds = (Kind.BUY, Kind.SELL, Kind.SHORT, Kind.COVER)
    found = chart_marks(bars_of(table), MarkRecords(trades=tuple(
        trade(DAYS[k], kind, 10.5, p) for k, kind, p in zip((50, 60, 70, 80), kinds, paid,
                                                            strict=True))))
    assert [m.shape for m in found.marks] == [BUY, SELL, SELL, BUY]
    assert [m.text for m in found.marks] == [
        f"{verb} 10.5 at {p:,.2f}" for verb, p in
        zip(("bought", "sold", "sold short", "covered"), paid, strict=True)]
    assert [m.level for m in found.marks] == pytest.approx(paid)
    assert [m.slot for m in found.marks] == [50, 60, 70, 80]


def test_a_trade_before_a_split_sits_inside_its_day_on_both_scales():
    traded, at = frame(DAYS, 5, 400.0), 300
    split = Split("MSFT", DAYS[at], 1, 4)
    paid = round(float(traded["close"].iloc[100]), 2)
    then = traded / 4                                        # as stored after the split
    adjusted, f = with_dividends(then, [150], 1.0)
    records = MarkRecords(trades=(trade(DAYS[100], Kind.BUY, 10, paid),), splits=(split,))
    for bars, quoted, level in ((bars_of(then), None, paid / 4),
                                (bars_of(adjusted, PriceBasis.ADJUSTED), bars_of(then),
                                 paid / 4 * f[100])):
        mark = chart_marks(bars, records, quoted, quoted is not None).marks[0]
        assert mark.level == pytest.approx(level) and "outside" not in mark.text
        assert mark.text == f"bought 10 at {paid:,.2f} (40 at {paid / 4:,.2f} after splits)"


def test_a_trade_outside_its_day_has_no_dash_and_says_why():
    table = frame(DAYS)
    high = float(table["high"].iloc[50])
    found = chart_marks(bars_of(table), MarkRecords(trades=(
        trade(DAYS[50], Kind.BUY, 1, round(high * 1.02, 2)),
        trade(DAYS[50], Kind.BUY, 1, round(high * 1.005, 2)))))      # within 1%: an odd print
    assert found.marks[0].level is None
    assert found.marks[0].text.endswith(", outside the day's range: a split may be missing")
    assert found.marks[1].level is not None and "outside" not in found.marks[1].text


def test_a_close_alone_has_no_range_to_be_outside_of():
    table = frame(DAYS)[["close"]]
    paid = round(float(table["close"].iloc[50]) * 1.03, 2)
    mark = chart_marks(bars_of(table), MarkRecords(
        trades=(trade(DAYS[50], Kind.BUY, 1, paid),))).marks[0]
    assert mark.level == pytest.approx(paid) and "outside" not in mark.text


def test_what_is_not_drawn_is_counted():
    table = frame(DAYS).drop(pd.Timestamp(DAYS[60]))
    call = OptionContract("MSFT", "call", 100.0, DAYS[-1])
    found = chart_marks(bars_of(table), MarkRecords(trades=(
        trade(DAYS[60], Kind.BUY, 1, 100.0),                  # no stored bar
        trade(date(2023, 5, 1), Kind.BUY, 1, 100.0),          # before the first one
        trade(DAYS[70], Kind.BUY, 1, 2.0, option=call),
        trade(DAYS[80], Kind.REINVEST, 0.1, 100.0),
        Transaction(DAYS[90], Kind.DIVIDEND, 5.0, symbol="MSFT"))))
    assert found.marks == () and found.unplaced == 2 and found.options == (DAYS[70],)


# ------------------------------------------------- results, dividends, splits

def filing(accepted: str, items: str = "2.02,9.01", form: str = "8-K") -> Filing:
    return Filing(accepted, form, accepted[:10], "", accepted, items, "", "", 0, False)


def test_results_sit_on_the_session_that_reacted():
    found = releases([filing("2025-01-29T21:05:00.000Z"),       # 16:05 in New York
                      filing("2025-04-30T11:30:00.000Z"),       # 07:30
                      filing("2025-03-03T21:05:00.000Z", "5.02")])
    marks = chart_marks(bars_of(frame(DAYS)), MarkRecords(releases=tuple(found))).marks
    assert [(m.shape, m.day, m.text) for m in marks] == [
        (RESULT, date(2025, 1, 30), "results Jan 29, after the close"),
        (RESULT, date(2025, 4, 30), "results Apr 30, before the open")]


def test_dividends_and_splits_say_theirs():
    def paid(day: date, cash: float, currency: str = "USD", kind: str = "recurring"):
        return DividendRecord(str(day), day, cash, cash, currency, kind=kind)
    marks = chart_marks(bars_of(frame(DAYS)), MarkRecords(
        dividends=(paid(DAYS[20], 0.83), paid(DAYS[40], 0.205), paid(DAYS[60], 3, kind="special"),
                   paid(DAYS[80], 0.5, "CAD"), paid(date(2026, 3, 2), 0.83)),
        splits=(Split("MSFT", DAYS[90], 1, 4), Split("MSFT", DAYS[95], 10, 1)))).marks
    assert [m.text for m in marks] == ["dividend $0.83", "dividend $0.205",
                                       "special dividend $3.00", "dividend 0.50 CAD",
                                       "split 4-for-1", "reverse split 1-for-10"]
    assert [m.shape for m in marks] == [DIVIDEND] * 4 + [SPLIT] * 2


def test_the_kinds_turn_off_on_their_own():
    found = chart_marks(bars_of(frame(DAYS)), MarkRecords(
        trades=(trade(DAYS[50], Kind.BUY, 1, 100.0),),
        alerts=(alert("MSFT close <= 90", DAYS[5]),),
        releases=tuple(releases([filing("2025-01-29T21:05:00.000Z")])),
        splits=(Split("MSFT", DAYS[90], 1, 4),)))
    shapes = {k: ({m.shape for m in found.only([k]).marks}, len(found.only([k]).alerts))
              for k in KINDS}
    assert shapes == {TRADES: ({BUY}, 0), ALERTS: (set(), 1), RESULTS: ({RESULT}, 0),
                      DIVIDENDS: ({SPLIT}, 0)}
    assert found.only(KINDS) == found


# -------------------------------------------------------------- one candle

def test_marks_on_one_candle_are_one_with_a_count():
    table = frame(DAYS)
    bars = bars_of(table)
    monday = next(k for k, d in enumerate(DAYS) if d == date(2025, 6, 2))
    low = [round(float(table["low"].iloc[k]), 2) for k in range(len(DAYS))]
    marks = chart_marks(bars, MarkRecords(trades=(
        trade(DAYS[monday], Kind.BUY, 10, low[monday]),
        trade(DAYS[monday], Kind.BUY, 30, low[monday]),
        trade(DAYS[monday + 2], Kind.BUY, 20, low[monday + 2]),
        trade(DAYS[monday + 3], Kind.SELL, 5, low[monday + 3])))).marks
    days = by_candle(marks, bars.candles[DAY])
    assert [(g.shape, g.x, len(g.marks)) for g in days] == [
        (BUY, monday, 2), (BUY, monday + 2, 1), (SELL, monday + 3, 1)]
    assert days[0].beside == bars.candles[DAY].low[monday]
    assert days[2].beside == bars.candles[DAY].high[monday + 3]
    weeks = by_candle(marks, bars.candles[WEEK])
    buys = next(g for g in weeks if g.shape == BUY)
    assert len(weeks) == 2 and buys.x == monday + 2 and len(buys.marks) == 3
    assert buys.beside == pytest.approx(table["low"].iloc[monday:monday + 5].min())
    average = (40 * low[monday] + 20 * low[monday + 2]) / 60
    assert said(buys.marks, days=True) == f"bought 60 in 3 trades, averaging {average:,.2f}"
    assert said(days[1].marks, days=True).endswith(", Jun 04")
    assert not said(days[1].marks, days=False).endswith(", Jun 04")


def test_buys_either_side_of_a_split_average_on_the_new_scale():
    table = frame(DAYS, 5, 400.0) / 4
    split = Split("MSFT", date(2025, 6, 10), 1, 4)
    bars = bars_of(table)
    before, after = DAYS.index(date(2025, 6, 5)), DAYS.index(date(2025, 6, 12))
    p, q = (round(float(table["close"].iloc[k]), 2) for k in (before, after))
    marks = chart_marks(bars, MarkRecords(trades=(
        trade(DAYS[before], Kind.BUY, 10, round(p * 4, 2)),
        trade(DAYS[after], Kind.BUY, 40, q)), splits=(split,))).marks
    month = next(g for g in by_candle(marks, bars.candles[MONTH]) if g.shape == BUY)
    assert said(month.marks, days=True) == (
        f"bought 80 in 2 trades, averaging {(p + q) / 2:,.2f} after splits")


def test_several_kinds_and_dividends_on_one_candle():
    bars = bars_of(frame(DAYS))
    records = MarkRecords(dividends=tuple(
        DividendRecord(str(k), DAYS[k], 0.25, 0.25) for k in (230, 240)), trades=(
        trade(DAYS[230], Kind.SELL, 1, float(bars.close[230])),
        trade(DAYS[230], Kind.SHORT, 2, float(bars.close[230]))))
    marks = chart_marks(bars, records).marks
    sold = [m for m in marks if m.shape == SELL]
    assert said(sold, days=False) == "; ".join(m.text for m in sold)
    assert [m.text.split()[:2] for m in sold] == [["sold", "1"], ["sold", "short"]]
    assert said([m for m in marks if m.shape == DIVIDEND], True) == "2 dividends, $0.50 in all"


def test_a_dividend_on_a_day_with_no_bar_keeps_its_slot():
    bars = bars_of(frame(DAYS).drop(pd.Timestamp(DAYS[60])))
    marks = chart_marks(bars, MarkRecords(
        dividends=(DividendRecord("a", DAYS[60], 0.5, 0.5),))).marks
    group, = by_candle(marks, bars.candles[DAY])
    assert group.x == 60.0 and math.isnan(group.beside)


@pytest.mark.parametrize("typed", ["ABC-B", "abc/b", "ABC B", " ABC.B "])
def test_one_spelling_of_a_ticker(typed):
    assert same_ticker(typed) == "ABC.B"


# ------------------------------------------------------------- the service

@pytest.fixture
def core(tmp_path):
    from quant_hub.config import AppConfig
    from quant_hub.core import build_core
    core = build_core(AppConfig(db_path=tmp_path / "market_data.db"))
    yield core
    core.shutdown()


@pytest.fixture
def service(core):
    from quant_hub.services.chart_marks import ChartMarksService
    return ChartMarksService(core.activity, core.alerts, core.fundamentals, core.corporate,
                             core.market_store, core.earnings, today=lambda: DAYS[-1])


def test_an_empty_store_says_where_each_kind_comes_from(service):
    found = service.read("MSFT")
    assert found == MarkRecords(missing={
        TRADES: "none imported: import them on Trades",
        ALERTS: "none watched on MSFT: set one on Alerts",
        RESULTS: "no filings stored: fetch them on Filings",
        DIVIDENDS: "no dividends stored: fetch them on Dividends; no splits stored: Fetch "
                   "latest on Movers"})


def test_the_service_reads_this_ticker_and_no_other(core, service):
    call = OptionContract("ABC.B", "call", 100.0, DAYS[-1])
    other = Transaction(DAYS[5], Kind.BUY, -10.0, "acct", "AAPL", 1, 10.0)
    mine = Transaction(DAYS[5], Kind.BUY, -10.0, "acct", "ABC-B", 1, 10.0)
    option = Transaction(DAYS[6], Kind.BUY, -200.0, "acct", "ABCB CALL", 1, 2.0, option=call)
    core.activity._store.save(ActivityFile((other, mine, option), "Generic", "made-up.csv"))
    for text in ("ABC.B close <= 90", "ABC.B day <= -3%", "ABC.B date 2027-03-15",
                 "AAPL close <= 90"):
        core.alerts._store.add(alert(text, DAYS[5]))
    ended = core.alerts._store.add(alert("ABC.B touch >= 200", DAYS[5]))
    core.alerts._store.end(ended, "ended", datetime(2025, 1, 2, tzinfo=UTC))
    core.corporate._store.save_dividends("massive", "ABC.B", [], datetime(2025, 1, 2), DAYS[0])
    core.market_store.save_splits("massive", [Split("ABC.B", DAYS[9], 1, 50),
                                              Split("AAPL", DAYS[9], 1, 4)], datetime(2025, 1, 2))
    found = service.read("ABC B")
    assert found.trades == (mine, option)
    assert [a.condition.text for a in found.alerts] == ["ABC.B close <= 90"]
    assert found.splits == (Split("ABC.B", DAYS[9], 1, 50),)
    assert found.missing == {RESULTS: "no filings stored: fetch them on Filings",
                             DIVIDENDS: "no dividends paid"}
    assert service.read("MSFT").missing[TRADES] == "none in MSFT"


def test_one_kind_that_cannot_be_read_leaves_the_others(core, service, monkeypatch, caplog):
    core.alerts._store.add(alert("MSFT close <= 90", DAYS[5]))

    def broken() -> list:
        raise RuntimeError("the disk is gone")
    monkeypatch.setattr(core.activity, "transactions", broken)
    found = service.read("MSFT")
    assert found.trades == () and len(found.alerts) == 1
    assert found.missing[TRADES] == "couldn't be read: the disk is gone"


def test_results_come_from_the_stored_filings_with_the_next_one(core, service, monkeypatch):
    from types import SimpleNamespace
    asked = []

    def filings(ticker: str, refresh: bool) -> SimpleNamespace:
        asked.append((ticker, refresh))
        return SimpleNamespace(filings=(filing("2025-01-29T21:05:00.000Z"),))
    monkeypatch.setattr(core.fundamentals, "filings", filings)
    found = service.read("MSFT")
    assert asked == [("MSFT", False)]                         # the store only
    assert [r.reacting for r in found.releases] == [date(2025, 1, 30)]
    assert found.next_release.estimated
    assert found.next_release.day == date(2025, 1, 29) + timedelta(days=364)
    core.state_store.save("earnings", {"announced": {
        "MSFT": {"date": "2026-02-03", "session": "before the open"}}})
    typed = service.read("MSFT").next_release
    assert (typed.day, typed.estimated, typed.label) == (date(2026, 2, 3), False,
                                                         "before the open")
    service.read("7203")                                      # a listing, not a company's CIK
    assert asked[-1][0] == "MSFT"
