"""Currency checks for dividend figures and the stored Dividends page."""

import time
from dataclasses import replace
from datetime import date, datetime, timedelta

import pandas as pd
import pytest

from quant_hub.data.dividends import DividendRecord, summarize, yield_series

FX_REASON = "the dividends are in CAD and the closes in USD: no FX rate is stored"
MIXED_FX_REASON = "the dividends are in CAD and USD and the closes in USD: no FX rate is stored"
MIXED_TRAILING = "trailing dividends are in mixed currencies: CAD and USD"


def dividend(ex, currency="CAD", amount=1.0, kind="recurring"):
    return DividendRecord(f"id-{ex}", ex, amount, amount, currency, frequency=4, kind=kind)


def quarterly(as_of):
    return [dividend(as_of - timedelta(days=age)) for age in (280, 190, 100, 10)]


def test_cad_cash_figures_stand_without_a_usd_yield():
    as_of = date.today()
    records = quarterly(as_of)
    closes = pd.Series(100.0, index=[pd.Timestamp(as_of)])
    covers = as_of - timedelta(days=365)

    summary = summarize(records, closes, as_of, covers)
    assert summary.trailing.value == 4.0
    assert summary.trailing.currency == "CAD"
    assert summary.indicated.value == 4.0
    assert summary.indicated.currency == "CAD"
    assert summary.indicated.note == f"CAD 1.0000 ({records[-1].ex_date}) × 4 a year"
    for figure in (summary.yield_12m, summary.indicated_yield):
        assert figure.value is None
        assert figure.note == FX_REASON

    in_cad = summarize(records, closes, as_of, covers, "CAD")
    assert in_cad.yield_12m.value == in_cad.indicated_yield.value == 0.04
    assert in_cad.yield_12m.note == "CAD 4.0000 a share over the close CAD 100.00"
    assert in_cad.indicated_yield.note == "CAD 4.0000 a share a year over the close CAD 100.00"
    assert yield_series(records, closes, covers, "CAD").iloc[0] == 0.04

    usd_records = [replace(record, currency="USD") for record in records]
    in_usd = summarize(usd_records, closes, as_of, covers)
    assert in_usd.yield_12m.note == "4.0000 a share over the close 100.00"
    assert in_usd.indicated_yield.note == "4.0000 a share a year over the close 100.00"


def test_a_mixed_year_has_no_sum_or_trailing_yield():
    as_of = date.today()
    records = [dividend(as_of - timedelta(days=1)),
               dividend(as_of, "USD", kind="special")]
    closes = pd.Series(100.0, index=[pd.Timestamp(as_of)])

    summary = summarize(records, closes, as_of, as_of - timedelta(days=365))
    assert summary.trailing.value is None
    assert summary.trailing.currency is None
    assert summary.trailing.note == MIXED_TRAILING
    assert summary.yield_12m.value is None
    assert summary.yield_12m.note == MIXED_FX_REASON
    assert summary.indicated.value == 4.0
    assert summary.indicated_yield.note == FX_REASON


@pytest.mark.parametrize("years, expected", [(1, 1.0), (3, 2 ** (1 / 3) - 1)])
def test_growth_requires_one_recurring_currency_across_both_years(years, expected):
    as_of = date.today()
    base_end = as_of - timedelta(days=365 * years)
    covers = base_end - timedelta(days=365)
    records = [dividend(as_of, amount=2.0), dividend(base_end),
               dividend(as_of - timedelta(days=1), "USD", kind="special")]

    def growth():
        summary = summarize(records, None, as_of, covers)
        return summary.growth_1y if years == 1 else summary.growth_3y

    assert growth().value == pytest.approx(expected)
    records[1] = replace(records[1], currency="USD")
    mixed = growth()
    assert mixed.value is None
    assert mixed.note == "growth needs one currency: the recurring dividends are in CAD and USD"


def test_yield_series_omits_only_months_with_foreign_dividends():
    months = pd.date_range(end=date.today(), periods=15, freq="ME")
    closes = pd.Series(100.0, index=months[[0, 1, 12, 14]])
    records = [dividend(months[0].date(), "USD"),
               dividend(months[1].date(), kind="special"),
               dividend(months[14].date(), "USD")]
    covers = months[0].date() - timedelta(days=365)
    series = yield_series(records, closes, covers)
    pd.testing.assert_series_equal(series, pd.Series(0.01, index=closes.index[[0, 3]]))


def test_no_dividends_in_the_trailing_year_gives_zero_yield():
    as_of = date.today()
    covers = as_of - timedelta(days=365)
    closes = pd.Series(100.0, index=[pd.Timestamp(as_of)])
    records = [dividend(covers)]
    summary = summarize(records, closes, as_of, covers)
    assert summary.trailing.value == summary.yield_12m.value == 0.0
    assert summary.yield_12m.note == "0.0000 a share over the close 100.00"
    assert yield_series(records, closes, covers).iloc[0] == 0.0


@pytest.mark.parametrize("case", ["cad", "mixed", "earlier_usd_month"])
def test_dividends_page_explains_currency_mismatch(tmp_path, monkeypatch, case):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    pytest.importorskip("pyqtgraph")
    pytest.importorskip("qtawesome")
    from PySide6.QtCore import QCoreApplication, QEvent

    from quant_hub.app import create_app
    from quant_hub.config import AppConfig
    from quant_hub.storage.bar_store import BarStore, InstrumentKey
    from quant_hub.storage.corporate_store import CorporateStore
    from quant_hub.storage.schema import prepare_store

    db = tmp_path / "market_data.db"
    prepare_store(db)
    dates = pd.bdate_range(end=date.today(), periods=5)
    as_of = dates[-1].date()
    records = quarterly(as_of)
    if case == "mixed":
        records[0] = replace(records[0], currency="USD")
    if case == "earlier_usd_month":
        earlier_close = dates[-1] - pd.offsets.BDay(265)
        dates = dates.insert(0, earlier_close)
        records.insert(0, dividend(earlier_close.date() - timedelta(days=1), "USD"))
    store = CorporateStore(db)
    store.save_dividends("massive", "MSFT", records, datetime.now(),
                         dates[0].date() - timedelta(days=365 + 7))
    store.close()
    bars = BarStore(db)
    frame = pd.DataFrame({"open": 100.0, "high": 100.0, "low": 100.0, "close": 100.0,
                          "volume": 1e6}, index=dates)
    bars.insert_bars(InstrumentKey("MSFT"), "massive", "1 day", frame)
    bars.close()

    app, window = create_app(AppConfig(db_path=db, ibkr_enabled=False), argv=["test"])
    try:
        window.show()
        page = window.show_page("Dividends")
        page.show_ticker("MSFT")
        deadline = time.perf_counter() + 10
        while (page._empty._title.text() != "No yield to chart"
               and page._stack.currentWidget() is not page._chart):
            assert time.perf_counter() < deadline, page._header._status.full_text()
            app.processEvents()
            time.sleep(0.005)

        yield_reason = MIXED_FX_REASON if case == "mixed" else FX_REASON
        assert page._yield.value_text() == page._indicated.value_text() == "—"
        assert page._yield._hint.full_text() == yield_reason
        assert page._indicated._hint.full_text() == FX_REASON
        assert page._frequency._hint.full_text() == (
            MIXED_TRAILING if case == "mixed" else "CAD 4.0000 a share, the last 365 days")
        if case == "earlier_usd_month":
            assert page._stack.currentWidget() is page._chart
            yields, amounts = page._chart._panels
            assert list(yields.series[0].values) == [0.01]
            assert list(amounts.series[0].values) == [1.0]
        else:
            assert page._stack.currentWidget() is page._empty
            assert page._empty._body.text() == yield_reason
    finally:
        app.aboutToQuit.emit()
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        app.processEvents()
