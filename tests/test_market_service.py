"""Tests for the market service facade (source registry and routing).

Since M6 (D23) there is NO active/global source: every call names its
source explicitly, so one caller can never change what another caller's
requests mean.
"""

from datetime import datetime

import pytest

from quant_hub.data.sources import BasisUnavailableError, SyntheticSource
from quant_hub.data.types import PriceBasis
from quant_hub.services.market_service import (
    MarketService,
    UnknownSourceError,
    made_up_warning,
    pick_default,
)


class RecordingSource:
    """Minimal DataSource double that records calls."""

    def __init__(self, name):
        self.name = name
        self.calls = []

    def get_history(self, symbol, start, end, basis=PriceBasis.TRADED):
        self.calls.append(("history", symbol, basis))
        return SyntheticSource().get_history(symbol, start, end, basis)

    def get_quote(self, symbol):
        self.calls.append(("quote", symbol))
        return SyntheticSource().get_quote(symbol)


def make_service():
    a, b = RecordingSource("alpha"), RecordingSource("beta")
    return MarketService(sources=[a, b]), a, b


class TestConstruction:
    def test_requires_at_least_one_source(self):
        with pytest.raises(ValueError):
            MarketService(sources=[])

    def test_rejects_duplicate_names(self):
        with pytest.raises(ValueError, match="duplicate"):
            MarketService(sources=[RecordingSource("a"), RecordingSource("a")])

    def test_has_no_global_source_state(self):
        service, _, _ = make_service()
        assert not hasattr(service, "active_source")


class TestRouting:
    def test_history_routes_to_named_source(self):
        service, a, b = make_service()
        history = service.get_history(
            "SPY", datetime(2022, 1, 1), datetime(2023, 1, 1), source="alpha",
            basis=PriceBasis.ADJUSTED,
        )
        assert a.calls == [("history", "SPY", PriceBasis.ADJUSTED)]   # the basis is passed on
        assert history.basis is PriceBasis.ADJUSTED
        assert b.calls == []

    def test_quote_routes_to_named_source(self):
        service, a, b = make_service()
        service.get_quote("SPY", source="beta")
        assert b.calls == [("quote", "SPY")]
        assert a.calls == []

    def test_callers_are_independent(self):
        # Two callers using different sources never affect each other.
        service, a, b = make_service()
        service.get_quote("SPY", source="alpha")
        service.get_quote("SPY", source="beta")
        service.get_quote("QQQ", source="alpha")
        assert a.calls == [("quote", "SPY"), ("quote", "QQQ")]
        assert b.calls == [("quote", "SPY")]

    def test_source_is_required(self):
        service, _, _ = make_service()
        with pytest.raises(TypeError):
            service.get_quote("SPY")  # no implicit default source

    def test_unknown_source_raises(self):
        service, _, _ = make_service()
        with pytest.raises(UnknownSourceError):
            service.get_quote("SPY", source="gamma")

    def test_source_names_listed(self):
        service, _, _ = make_service()
        assert service.source_names == ["alpha", "beta"]


class TestTheDefault:
    """D162: "Prices from" opens on Massive when keyed, else IBKR when on,
    else file, read from the sources the service holds (core registers
    massive only with a key, ibkr only when on). Never synthetic while
    another is held."""

    @pytest.mark.parametrize("names, default", [
        (["synthetic", "file", "ibkr", "massive"], "massive"),   # keyed and on
        (["synthetic", "file", "massive"], "massive"),           # keyed, IBKR off
        (["synthetic", "file", "ibkr"], "ibkr"),                 # on, no key
        (["synthetic", "file"], "file"),                         # neither
    ])
    def test_massive_else_ibkr_else_file(self, names, default):
        service = MarketService(sources=[RecordingSource(n) for n in names])
        assert service.default_source() == default
        assert pick_default(names) == default

    def test_it_can_only_name_a_source_it_holds(self):
        # Built without file, as some tests build it: its first source.
        assert MarketService(sources=[SyntheticSource()]).default_source() == "synthetic"
        service, _, _ = make_service()
        assert service.default_source() == "alpha"
        with pytest.raises(ValueError, match="no price source"):
            pick_default([])


class TestMadeUpWarning:
    def test_it_names_the_real_sources_held_in_the_defaults_order(self):
        names = ["synthetic", "file", "ibkr", "massive"]
        assert made_up_warning(names, "your holdings'", "Prices from") == (
            "Priced from synthetic: made-up prices, not your holdings'. Pick massive, ibkr or "
            "file in Prices from.")
        assert made_up_warning(["synthetic", "file"], "MSFT's", "Price from") == (
            "Priced from synthetic: made-up prices, not MSFT's. Pick file in Price from.")
        assert made_up_warning(["synthetic"], "MSFT's", "Price from") == (
            "Priced from synthetic: made-up prices, not MSFT's.")


class TestStoredReturns:
    """``get_stored_returns`` (D207): the store alone, adjusted if it can be."""

    def test_a_cached_source_is_read_from_its_store(self):
        class Cached(RecordingSource):
            def get_stored(self, symbol, start, end, basis=PriceBasis.TRADED):
                self.calls.append(("stored", symbol, basis))
                if basis is PriceBasis.ADJUSTED:
                    raise BasisUnavailableError("no adjusted bars stored")
                return SyntheticSource().get_history(symbol, start, end, basis)

        source = Cached("cached")
        got = MarketService([source]).get_stored_returns("SPY", *WINDOW, "cached")
        assert source.calls == [("stored", "SPY", PriceBasis.ADJUSTED),
                                ("stored", "SPY", PriceBasis.TRADED)]
        assert got.basis is PriceBasis.TRADED

    def test_a_source_with_no_store_answers_as_usual(self):
        service, a, _ = make_service()
        service.get_stored_returns("SPY", *WINDOW, "alpha")
        assert a.calls == [("history", "SPY", PriceBasis.ADJUSTED)]


WINDOW = (datetime(2024, 1, 1), datetime(2024, 1, 31))
