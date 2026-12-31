"""Headless Valuation regressions with local filings and deterministic quotes."""

import os
import time
from dataclasses import asdict, replace
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")
pytest.importorskip("qtawesome")

from PySide6.QtCore import QCoreApplication, QEvent  # noqa: E402

from quant_hub.app import create_app  # noqa: E402
from quant_hub.config import AppConfig  # noqa: E402
from quant_hub.data.fundamentals import FinancialHistory, YearData  # noqa: E402
from quant_hub.gui.pages import valuation  # noqa: E402
from quant_hub.services.valuation import Price, price_gap  # noqa: E402

OVERRIDES = {"net_debt": "100", "shares": "200", "base_revenue": "300"}


def wait_for(app, condition, timeout_s=10):
    deadline = time.monotonic() + timeout_s
    while not condition():
        assert time.monotonic() < deadline, "timed out waiting for the GUI"
        app.processEvents()
        time.sleep(0.005)


@pytest.fixture
def qt_app(tmp_path, monkeypatch):
    app, window = create_app(AppConfig(db_path=tmp_path / "market_data.db"), argv=["test"])
    window.show()
    service = window._core.valuation
    end = date.today() - timedelta(days=400)
    year = YearData(end.year, end.isoformat(), revenue=10000, operating_income=2000,
                    total_debt=100, cash_and_equivalents=100, marketable_securities=100)
    aapl = FinancialHistory(cik="320193", ticker="AAPL", company="AAPL", shares_diluted=100,
                            years=[year], sources={"revenue": "stored"})
    histories = {"AAPL": aapl, "MSFT": replace(aapl, cik="789019", ticker="MSFT", company="MSFT"),
                 "DEMO": replace(aapl, cik="1234", ticker="DEMO", company="DEMO",
                                 shares_diluted=None)}
    refreshes = []

    def company(identifier, refresh=False):
        if refresh:
            refreshes.append(identifier)
        return replace(histories[identifier])

    def price(symbol, source):
        return Price(200, "quote · delayed", source, datetime.now())

    monkeypatch.setattr(service, "company", company)
    monkeypatch.setattr(service, "price", price)
    yield app, window, histories, refreshes
    app.aboutToQuit.emit()
    window.close()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


def _valuation(qt_app, **state):
    app, window, _, _ = qt_app
    window._core.state_store.save("valuation", {"price_source": "synthetic", **state})
    page = window.show_page("Valuation")
    if "identifier" not in state:
        _load(app, page, "AAPL")
    else:
        wait_for(app, lambda: page._result is not None)
    return page


def _load(app, page, ticker, refresh=False):
    previous = page._history
    page._identifier.set_text(ticker)
    page._load(refresh)
    wait_for(app, lambda: page._history is not previous and page._history.ticker == ticker)


def _override(page):
    for key, amount in OVERRIDES.items():
        page._fields[key].set_text(amount)
    page._recompute()


def _type_price(app, page, amount, expected):
    page._price.edit.selectAll()
    page._price.edit.insert(amount)
    wait_for(app, lambda: page._tiles["price"].value_text() == expected)


def _fetch_price(app, page):
    page._get_price()
    wait_for(app, lambda: "quote · delayed" in page._price_caption.text())


def _save(app, page):
    previous = set(page._saved_ids)
    page._save()
    wait_for(app, lambda: bool(set(page._saved_ids) - previous))
    return (set(page._saved_ids) - previous).pop()


def _defer_result(app, page, monkeypatch, request):
    """Capture one completed worker result so the GUI can deliver it later."""
    completed = []
    submit = page._tasks.submit

    def defer(fn, on_done, on_error):
        submit(fn, on_done=lambda result: completed.append((on_done, result)), on_error=on_error)

    with monkeypatch.context() as patch:
        patch.setattr(page._tasks, "submit", defer)
        request()
    wait_for(app, lambda: bool(completed))
    callback, result = completed[0]
    return lambda: callback(result)


def _inputs(page):
    return (page._identifier.text(), tuple(f.text() for f in page._fields.values()),
            page._price.text(), page._price_caption.text(),
            page._terminal_method.current(), page._as_of.current(), page._securities.current())


def _assert_no_price(page):
    assert page._price.text() == page._price_caption.text() == ""
    assert page._tiles["price"].value_text() == page._tiles["margin"].value_text() == "—"
    assert page._tiles["price"]._hint.full_text() == "fetch or type a price"
    assert page._implied.rowCount() == 0


def test_load_clears_price_and_overrides_only_for_a_different_cik(qt_app):
    app, _, histories, refreshes = qt_app
    histories["320193"] = histories["AAPL"]
    page = _valuation(qt_app, identifier="AAPL", assumptions=OVERRIDES)
    assert page._result.shares == 200
    assert page._result.net_debt == 100
    assert page._result.base_revenue == 300
    _fetch_price(app, page)
    assert page._tiles["price"].value_text() == "$200.00"
    assert page._implied.rowCount() == 2
    caption = page._price_caption.text()
    for identifier, refresh in (("AAPL", True), ("320193", False)):
        page._identifier.set_text(identifier)
        previous = page._history
        page._load(refresh)
        wait_for(app, lambda previous=previous: page._history is not previous)
        assert page._price.text() == "200.00"
        assert page._price_caption.text() == caption
        assert {key: page._fields[key].text() for key in OVERRIDES} == OVERRIDES
    assert refreshes == ["AAPL"]

    _load(app, page, "MSFT")
    _assert_no_price(page)
    assert all(page._fields[key].text() == "" for key in OVERRIDES)
    assert page._result.shares == 100


@pytest.mark.parametrize("superseded_by", ["company", "typed", "newer quote", "reopen"])
def test_superseded_price_changes_nothing(qt_app, monkeypatch, superseded_by):
    app, window, _, _ = qt_app
    page = _valuation(qt_app)
    saved_id = _save(app, page)
    deliver = _defer_result(app, page, monkeypatch, page._get_price)
    if superseded_by == "company":
        _load(app, page, "MSFT")
    elif superseded_by == "typed":
        _type_price(app, page, "300", "$300.00")
    elif superseded_by == "newer quote":
        monkeypatch.setattr(window._core.valuation, "price",
                            lambda symbol, source: Price(300, "last close", source, datetime.now()))
        page._get_price()
        wait_for(app, lambda: page._tiles["price"].value_text() == "$300.00")
    else:
        page._reopen(page._saved_ids.index(saved_id))
        wait_for(app, lambda: page._saved_note.isVisibleTo(page))
    before = (_inputs(page), page._header._status.full_text(), page._result,
              page._tiles["price"].value_text(), page._tiles["margin"].value_text(),
              page._implied.rowCount())
    deliver()
    assert before == (_inputs(page), page._header._status.full_text(), page._result,
                      page._tiles["price"].value_text(), page._tiles["margin"].value_text(),
                      page._implied.rowCount())


def test_reopen_restores_its_own_price_and_overrides(qt_app):
    app, window, _, _ = qt_app
    page = _valuation(qt_app)
    without_price = _save(app, page)
    overrides = {"net_debt": "123456700", "shares": "1234567890", "base_revenue": "234567800"}
    for key, amount in overrides.items():
        page._fields[key].set_text(amount)
    page._recompute()
    _type_price(app, page, "300", "$300.00")
    with_price = _save(app, page)
    store = window._core.valuation_store
    original = store.load(with_price).payload
    _load(app, page, "MSFT")
    _fetch_price(app, page)

    page._reopen(page._saved_ids.index(without_price))
    wait_for(app, lambda: page._identifier.text() == "AAPL")
    _assert_no_price(page)
    assert all(page._fields[key].text() == "" for key in OVERRIDES)

    _load(app, page, "MSFT")
    page._reopen(page._saved_ids.index(with_price))
    wait_for(app, lambda: page._tiles["price"].value_text() == "$300.00")
    assert page._identifier.text() == "AAPL"
    assert page._price.text() == "300.00"
    assert "The saved price" in page._price_caption.text()
    assert {key: page._fields[key].text() for key in overrides} == overrides
    assert page._result.shares == 1_234_567_890
    assert page._implied.rowCount() == 2
    resaved = store.load(_save(app, page)).payload
    assert resaved["assumptions"] == original["assumptions"]
    assert resaved["result"] == original["result"]


def test_reopened_quote_keeps_its_saved_basis_and_timestamp(qt_app, monkeypatch):
    app, window, _, _ = qt_app
    page = _valuation(qt_app)
    quoted_at = datetime.now() - timedelta(days=21)
    monkeypatch.setattr(window._core.valuation, "price",
                        lambda symbol, source: Price(200, "quote · delayed", source, quoted_at))
    _fetch_price(app, page)
    record_id = _save(app, page)
    store = window._core.valuation_store
    assert store.load(record_id).payload["price"]["as_of"] == quoted_at.isoformat()

    for _ in range(2):
        _type_price(app, page, "300", "$300.00")
        page._reopen(page._saved_ids.index(record_id))
        wait_for(app, lambda: page._tiles["price"].value_text() == "$200.00")
        assert page._tiles["price"]._hint.full_text() == "saved · quote · delayed"
        assert quoted_at.isoformat(timespec="minutes") in page._price_caption.text()
        record_id = _save(app, page)
        saved_price = store.load(record_id).payload["price"]
        assert saved_price["basis"] == "saved · quote · delayed"
        assert saved_price["as_of"] == quoted_at.isoformat()

    _type_price(app, page, "300", "$300.00")
    typed_price = store.load(_save(app, page)).payload["price"]
    assert typed_price["basis"] == "typed"
    assert datetime.fromisoformat(typed_price["as_of"]) > quoted_at


@pytest.mark.parametrize(("basis", "saved_currency", "display"), [
    ("typed", None, "EUR 200.00"),
    ("quote · delayed", None, "$200.00"),
    ("typed", "USD", "$200.00"),
])
def test_reopen_uses_saved_currency_or_legacy_fallback(qt_app, basis, saved_currency, display):
    app, window, histories, _ = qt_app
    histories["AAPL"] = replace(histories["AAPL"], currency="EUR")
    page = _valuation(qt_app)
    now = datetime.now()
    price = dict(value=200, basis=basis, source="synthetic", as_of=now.isoformat())
    if saved_currency is not None:
        price["currency"] = saved_currency
    payload = dict(cik=page._history.cik, currency="EUR", price=price,
                   assumptions=asdict(page._assumed),
                   result={"value_per_share": page._result.value_per_share})
    record_id = window._core.valuation_store.save("AAPL", "AAPL", payload, now)
    page._refresh_saved()
    wait_for(app, lambda: record_id in page._saved_ids)
    row = page._saved_ids.index(record_id)
    assert page._saved.item(row, 3).text() == display
    page._reopen(row)
    wait_for(app, lambda: page._tiles["price"].value_text() == display)
    assert page._implied.rowCount() == (2 if display.startswith("EUR") else 0)


def test_later_load_supersedes_reopen(qt_app, monkeypatch):
    app, _, _, _ = qt_app
    page = _valuation(qt_app)
    _override(page)
    _type_price(app, page, "300", "$300.00")
    saved_id = _save(app, page)
    deliver = _defer_result(app, page, monkeypatch,
                            lambda: page._reopen(page._saved_ids.index(saved_id)))
    _load(app, page, "MSFT")
    before = _inputs(page)
    result = page._result
    deliver()
    assert _inputs(page) == before
    assert page._result is result
    assert page._history.ticker == "MSFT"
    assert not page._saved_note.isVisibleTo(page)


def test_reopen_without_filings_clears_the_previous_company(qt_app):
    app, _, histories, _ = qt_app
    page = _valuation(qt_app)
    saved_id = _save(app, page)
    _load(app, page, "MSFT")
    assert page._heatmap.isVisibleTo(page)
    del histories["AAPL"]
    page._reopen(page._saved_ids.index(saved_id))
    wait_for(app, lambda: "filing data is unavailable" in page._header._status.full_text())
    page._fields["shares"].set_text("200")
    page._fields["shares"].committed.emit()
    assert page._history is page._result is page._assumed is None
    assert page._tiles["value"].value_text() == "—"
    assert page._filings.rowCount() == page._projection.rowCount() == 0
    assert not page._heatmap.isVisibleTo(page)
    assert not page._sources.isVisibleTo(page)


def test_sensitivity_hides_a_stale_grid_and_returns(qt_app, monkeypatch):
    app, _, _, _ = qt_app
    page = _valuation(qt_app)
    assert page._heatmap.isVisibleTo(page)
    _load(app, page, "DEMO")
    assert page._result is None
    assert page._refused.isVisibleTo(page)
    assert not page._heatmap.isVisibleTo(page)
    _load(app, page, "MSFT")
    assert page._heatmap.isVisibleTo(page)
    with monkeypatch.context() as patch:
        patch.setattr(valuation, "sensitivity",
                      lambda *args: SimpleNamespace(grid=np.full((5, 5), np.nan)))
        page._recompute()
        assert not page._heatmap.isVisibleTo(page)
    _load(app, page, "AAPL")
    assert page._heatmap.isVisibleTo(page)


def test_fetched_dollars_and_typed_euros(qt_app, monkeypatch):
    app, window, histories, _ = qt_app
    histories["AAPL"] = replace(histories["AAPL"], currency="EUR")
    page = _valuation(qt_app)
    gap = price_gap("EUR", "USD")

    def unexpected_comparison(*args):
        pytest.fail("a dollar quote cannot be compared to a euro valuation")

    with monkeypatch.context() as patch:
        for name in ("market_comparison", "implied_growth", "implied_wacc"):
            patch.setattr(valuation, name, unexpected_comparison)
        _fetch_price(app, page)
        assert page._tiles["price"].value_text() == "$200.00"
        assert page._tiles["margin"].value_text() == "—"
        assert page._tiles["margin"]._hint.full_text() == gap
        assert page._implied_card.subtitle.full_text() == gap
        assert page._implied.rowCount() == 0
        assert "in EUR" in page._sensitivity_card.subtitle.full_text()
        assert page._heatmap._value_fmt.format(200) == "200.00"
        axis = page._heatmap._bar.getAxis("right")
        assert axis.tickStrings([200], 1, 1) == ["200"]
        saved_id = _save(app, page)
        record = window._core.valuation_store.load(saved_id)
        assert record.payload["price"]["currency"] == "USD"
        assert record.payload["price"]["margin_of_safety"] is None

    page._as_of.select.set_current("Today")
    page._screen_list.set_text("AAPL")
    page._run_screen()
    wait_for(app, lambda: page._screen.rowCount() == 1)
    row = page._screen_rows[0]
    assert page._screen.item(0, 1).text() == "$200.00"
    assert page._screen.item(0, 2).text() == f"EUR {row.value_per_share:,.2f}"
    assert row.note and row.note in page._screen.item(0, 6).text()
    assert gap in page._screen.item(0, 6).text()

    _type_price(app, page, "300", "EUR 300.00")
    assert page._price_caption.text() == "Typed by hand, in EUR."
    margin = valuation.market_comparison(page._result, 300).margin_of_safety
    assert page._tiles["margin"].value_text() == f"{margin:.1%}"
    assert page._implied.rowCount() == 2
    saved_id = _save(app, page)
    assert window._core.valuation_store.load(saved_id).payload["price"]["currency"] == "EUR"
