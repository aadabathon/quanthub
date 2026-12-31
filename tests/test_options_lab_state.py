"""Options Lab saved-state migration and headless underlying transitions."""

import time

import pytest
from PySide6.QtCore import QCoreApplication, QEvent

from quant_hub.app import create_app
from quant_hub.config import AppConfig
from quant_hub.gui.pages.options_lab.page import _migrate
from quant_hub.gui.pages.options_lab.underlying import FLAT, SURFACE
from quant_hub.models.black_scholes import price_array
from quant_hub.models.svi import SSVISurface
from quant_hub.models.vol_surface import SyntheticChainSpec, synthetic_chain


def wait_for(app, condition, timeout_s: float = 10.0) -> None:
    deadline = time.perf_counter() + timeout_s
    while not condition():
        assert time.perf_counter() < deadline, "timed out waiting for the GUI"
        app.processEvents()
        time.sleep(0.005)


@pytest.fixture
def qt_app(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app, window = create_app(AppConfig(db_path=tmp_path / "market_data.db"), argv=["test"])
    window.show()
    yield app, window
    app.aboutToQuit.emit()
    window.close()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


@pytest.fixture
def lab(qt_app):
    app, window = qt_app
    truth = SSVISurface(v0=0.25**2, v_inf=0.20**2, kappa=2.0, rho=-0.6, eta=1.2)
    window._core.chain_store.save(synthetic_chain(truth, SyntheticChainSpec(
        rate=0.045, dividend_yield=0.015, noise=0.0, parity_pairs=5)))
    page = window.show_page("Options Lab")
    card = page._underlying
    card._symbol.set_text("SYNTH")
    card._source.select.set_current("synthetic")
    wait_for(app, lambda: card._snapshot is not None and card._snapshot.symbol == "SYNTH")
    return page


def test_flat_calculator_state_maps_onto_sections():
    old = {"spot": "420", "strike": "400", "dte": "45", "rate": "6", "sigma": "22",
           "option_type": "put"}
    new = _migrate(old)
    assert new["market"] == {"spot": "420", "vol": "22", "rate": "6"}
    assert new["pricer"] == {"strike": "400", "dte": "45", "option_type": "put"}


def test_current_and_empty_state_pass_through():
    current = {"market": {"spot": "1"}, "pricer": {}}
    assert _migrate(current) is current
    assert _migrate({}) == {}


@pytest.mark.parametrize("symbol", ["MSFT", "SYNTH"])
def test_load_replaces_surface_with_flat_inputs(qt_app, lab, symbol):
    app, _ = qt_app
    card = lab._underlying
    status = lab._header._status.full_text
    card._rate.set_text("6")
    card._div.set_text("2")
    assert status() == "Loaded SYNTH from synthetic · strikes re-centred on spot"

    card._vol_modes._buttons[SURFACE].click()
    wait_for(app, lambda: card.surface() is not None)
    assert card.surface().symbol == "SYNTH"
    assert card._spot.text() == "100.00"
    assert not any(field.isEnabled() for field in (card._vol, card._rate, card._div))

    card._symbol.set_text(symbol)
    card._load_button.click()
    wait_for(app, card._load_button.isEnabled)
    snapshot = card._snapshot
    assert snapshot.symbol == symbol
    assert card.surface() is None
    assert card._surface_snapshot is None
    assert card._vol_modes.isEnabled()
    assert card._vol_modes._buttons[FLAT].isChecked()
    assert card._badge.text() == "LOADED"
    assert all(field.isEnabled() for field in (card._vol, card._rate, card._div))
    subtitle = card.subtitle.full_text()
    assert subtitle.startswith(f"{symbol} · synthetic · spot: quote")
    assert "the chain's" not in subtitle
    if symbol != "SYNTH":
        assert "SYNTH" not in subtitle
    assert status().startswith(
        f"Loaded {symbol} from synthetic · back to Flat σ: the surface was SYNTH's chain"
    )

    spot_text = f"{snapshot.spot:.2f}"
    vol_text = f"{snapshot.realized_vol * 100:.2f}"
    assert card._spot.text() == spot_text
    assert card._vol.text() == vol_text
    pricer = lab._pricer
    contract = pricer.contract()
    expected = float(price_array(float(spot_text), contract.strike, contract.dte,
                                 0.06, float(vol_text) / 100,
                                 contract.option_type, 0.02))
    assert float(pricer._hero.text().replace(",", "")) == pytest.approx(expected, abs=5e-5)


@pytest.mark.parametrize("fit_symbol", ["SYNTH", "AAPL"])
def test_surface_callback_after_load_keeps_loaded_inputs(qt_app, lab, monkeypatch, fit_symbol):
    app, _ = qt_app
    card = lab._underlying
    submit = card._tasks.submit
    pending = []

    # Delay only GUI delivery so the real Load can finish before the fit callback.
    def defer_fit(fn, on_done, on_error):
        submit(fn, lambda result: pending.append((on_done, result)),
               lambda exc: pending.append((on_error, exc)))

    card._symbol.set_text(fit_symbol)
    with monkeypatch.context() as patch:
        patch.setattr(card._tasks, "submit", defer_fit)
        card._vol_modes._buttons[SURFACE].click()
    wait_for(app, lambda: bool(pending))
    assert not card._vol_modes.isEnabled()

    card._symbol.set_text("MSFT")
    card._load_button.click()
    wait_for(app, lambda: card._snapshot is not None and card._snapshot.symbol == "MSFT")
    loaded = card.market()
    status = lab._header._status.full_text()
    callback, payload = pending.pop()
    assert isinstance(payload, Exception) == (fit_symbol == "AAPL")
    callback(payload)

    assert card.market() == loaded
    assert card.surface() is None
    assert card._vol_modes.isEnabled()
    assert card._vol_modes._buttons[FLAT].isChecked()
    assert lab._header._status.full_text() == status


def test_failed_load_preserves_surface_and_provenance(qt_app, lab):
    app, _ = qt_app
    card = lab._underlying
    card._vol_modes._buttons[SURFACE].click()
    wait_for(app, lambda: card.surface() is not None)
    surface = card.surface()
    spot = card._spot.text()
    subtitle = card.subtitle.full_text()

    card._symbol.set_text("MSFT")
    card._lookback.set_text("5")  # accepted by the field, too short for realized vol
    card._load_button.click()
    wait_for(app, card._load_button.isEnabled)
    assert lab._header._status.full_text().startswith("Load failed:")
    assert card.surface() is surface
    assert card._spot.text() == spot
    assert card.subtitle.full_text() == subtitle
    assert card._vol_modes._buttons[SURFACE].isChecked()

    card._spot.edit.setText("110")
    card._spot.edit.textEdited.emit("110")
    card._spot.committed.emit()
    assert card.surface() is surface
    assert card.subtitle.full_text().endswith("spot edited by hand")
