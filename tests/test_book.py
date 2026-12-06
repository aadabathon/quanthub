"""Today's book (services/book.py, D89): PortfolioBook is the newest snapshot
analysed with the Portfolio page's settings, the example portfolio before any
import, and a setting Portfolio would refuse is named. Made-up holdings."""

import pytest

from book_fixtures import NOW, bars, export
from quant_hub.data.sources import SyntheticSource
from quant_hub.services.book import (
    MIN_LOOKBACK,
    PORTFOLIO_STATE_KEY,
    SOURCE_MARK,
    BookError,
    BookSource,
    PortfolioBook,
    portfolio_settings,
)
from quant_hub.services.file_import import FileSource
from quant_hub.services.market_service import MarketService
from quant_hub.services.portfolio import PortfolioService
from quant_hub.storage.position_store import PositionStore
from quant_hub.storage.state_store import ViewStateStore

SETTINGS = {"source": "file", "benchmark": "spy", "lookback": "365", "rate": "5.0"}


@pytest.fixture
def world(tmp_path):
    store_of_bars, _ = bars()
    market = MarketService(sources=[SyntheticSource(), FileSource(store_of_bars)])
    portfolio = PortfolioService(market, PositionStore(":memory:"))
    state = ViewStateStore(":memory:")
    for name, day, holdings, cash in (
            ("older.csv", "10/15/2026", {"AAA": 40, "BBB": 10}, 4000),
            ("newer.csv", "10/22/2026", {"AAA": 40, "BBB": 20, "CCC": 10}, 3000)):
        path = tmp_path / name
        path.write_text(export(day, holdings, cash), encoding="utf-8")
        portfolio.import_positions(path)
    return market, portfolio, state


def test_the_book_is_the_newest_snapshot_as_portfolio_analyses_it(world):
    market, portfolio, state = world
    state.save(PORTFOLIO_STATE_KEY, {**SETTINGS, "mode": "Imported", "account": "x"})
    source = PortfolioBook(portfolio, market, state, now=lambda: NOW)
    assert isinstance(source, BookSource)
    book = source.book()
    assert {p.symbol for p in book.snapshot.positions} >= {"AAA", "BBB", "CCC"}
    assert (book.source, book.benchmark, book.lookback) == ("file", "SPY", 365)
    assert book.rate == pytest.approx(0.05)
    assert book.sleeves == {} and book.core == frozenset()
    assert "newest snapshot" in book.label
    same = portfolio.analyse(book.snapshot, None, "file", "SPY", 365, 0.05, now=NOW)
    assert book.view.report.vol == pytest.approx(same.report.vol, rel=1e-12)
    assert book.view.report.beta == pytest.approx(same.report.beta, rel=1e-12)
    assert source.latest_beta() is None                    # the Hedge Lab starts at 1.00


def test_without_a_saved_record_the_pages_defaults_apply(world):
    _, _, state = world
    settings = portfolio_settings(state, ["synthetic", "file"])
    # D162's default: neither massive nor ibkr is registered here, so file.
    assert (settings.source, settings.benchmark, settings.lookback) == ("file", "SPY", 730)
    assert settings.rate == pytest.approx(0.04)
    assert portfolio_settings(state, ["synthetic", "file", "ibkr"]).source == "ibkr"
    assert portfolio_settings(state, ["synthetic", "file", "ibkr", "massive"]).source == "massive"
    state.save(PORTFOLIO_STATE_KEY, {**SETTINGS, "source": "gone"})
    assert portfolio_settings(state, ["synthetic", "file"]).source == "file"


def test_a_synthetic_saved_before_d162_is_reset_once(world):
    # The page saved synthetic by itself whenever it opened with IBKR off, so
    # without D162's mark it reads as no choice: the default applies.
    _, _, state = world
    names = ["synthetic", "file", "massive"]
    state.save(PORTFOLIO_STATE_KEY, {**SETTINGS, "source": "synthetic"})
    assert portfolio_settings(state, names).source == "massive"
    # Saved with the mark, it was picked after the reset: kept.
    state.save(PORTFOLIO_STATE_KEY, {**SETTINGS, "source": "synthetic", SOURCE_MARK: True})
    assert portfolio_settings(state, names).source == "synthetic"
    # Any other saved choice is kept, mark or not.
    state.save(PORTFOLIO_STATE_KEY, {**SETTINGS, "source": "file"})
    assert portfolio_settings(state, names).source == "file"


def test_your_holdings_priced_from_synthetic_carry_the_warning(world):
    market, portfolio, state = world
    state.save(PORTFOLIO_STATE_KEY, {**SETTINGS, "source": "synthetic", SOURCE_MARK: True})
    book = PortfolioBook(portfolio, market, state, now=lambda: NOW).book()
    assert book.source == "synthetic"
    assert book.made_up == ("Priced from synthetic: made-up prices, not your holdings'. "
                            "Pick file in Portfolio's Prices from.")
    state.save(PORTFOLIO_STATE_KEY, SETTINGS)                              # file
    assert PortfolioBook(portfolio, market, state, now=lambda: NOW).book().made_up == ""


@pytest.mark.parametrize("field, value, named", [
    ("lookback", "two years", "Lookback"),
    ("lookback", str(MIN_LOOKBACK - 1), "Lookback"),
    ("rate", "four", "Rate %"),
    ("benchmark", "  ", "Benchmark"),
])
def test_a_setting_portfolio_would_refuse_is_named(world, field, value, named):
    market, portfolio, state = world
    state.save(PORTFOLIO_STATE_KEY, {**SETTINGS, field: value})
    with pytest.raises(BookError, match=named) as error:
        PortfolioBook(portfolio, market, state).book()
    assert "Portfolio page" in str(error.value)


def test_no_book_ends_its_sentence(world):
    # G5b item 18: "… Import positions on the Portfolio page." with its period.
    market, _portfolio, state = world
    state.save(PORTFOLIO_STATE_KEY, SETTINGS)
    nothing = PortfolioService(market, PositionStore(":memory:"))   # the example's names aren't stored
    with pytest.raises(BookError) as error:
        PortfolioBook(nothing, market, state).book()
    assert str(error.value).endswith(". Import positions on the Portfolio page.")


def test_before_any_import_the_book_is_the_example_portfolio(world):
    market, _, state = world
    empty = PortfolioService(market, PositionStore(":memory:"))
    state.save(PORTFOLIO_STATE_KEY, {**SETTINGS, "source": "synthetic", SOURCE_MARK: True})
    book = PortfolioBook(empty, market, state, now=lambda: NOW).book()
    assert book.snapshot.name == "example portfolio"
    assert book.label.startswith("the example portfolio")
    assert book.view.report.equity == pytest.approx(100_000, rel=1e-9)
    assert book.made_up == ""                    # an example on synthetic isn't warned
