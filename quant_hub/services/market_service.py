"""Market data facade: one call site, pluggable sources behind it.

Callers name their source **explicitly on every call** — there is no
"active source" (removed in M6, D23): a process-global mutable source meant
one page's combobox silently changed another page's data, which is exactly
the coupling class this application must not have. Pages own their source
choice; this service just routes and centralizes where caching/fallback
logic lands later.

**Where "Prices from" opens (D162).** A page with no saved choice opens on
``default_source()``: Massive when it's keyed, else IBKR when it's on, else
``file``. Why that order:
- **Massive** serves daily bars without TWS running, and stores them.
- **IBKR** serves the same, but only once connected; until then it serves
  what it stored before.
- **``file``** serves what you imported, and nothing made up.
- **``synthetic``** is never the default. Its prices are made up (GBM,
  ``data/synthetic.py``): right for a lab's known world, wrong for your
  own holdings, where nothing would say the numbers aren't real.

The rule reads the names this service holds. Core registers ``massive``
only with a key and ``ibkr`` only when it's on (``core.py``), so "keyed"
and "on" are "held", and the default can't name a source that isn't
there.

**A page that prices your own data from ``synthetic``** says so, in
``made_up_warning``'s words. The source stays in every list: the labs and
the example portfolio need it.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import datetime

from quant_hub.data.sources import BasisUnavailableError, DataSource, SyntheticSource
from quant_hub.data.types import PriceBasis, PriceHistory, Quote

_logger = logging.getLogger(__name__)

#: The made-up source's name.
SYNTHETIC = SyntheticSource.name
#: "Prices from"'s default: the first of these held wins (module docstring).
DEFAULT_ORDER = ("massive", "ibkr", "file")


def pick_default(names: Sequence[str]) -> str:
    """The first of ``DEFAULT_ORDER`` among ``names``, else the first name
    (a service built without ``file``, as some tests build one)."""
    if not names:
        raise ValueError("no price source is registered")
    return next((s for s in DEFAULT_ORDER if s in names), names[0])


def made_up_warning(names: Sequence[str], whose: str, where: str) -> str:
    """What a page says while it prices your own data from ``synthetic``.
    ``whose`` is what the prices aren't ("your holdings'"), and ``where``
    the field that changes it ("Prices from"). The choices offered are the
    real sources among ``names``, in the default's order."""
    real = [s for s in DEFAULT_ORDER if s in names]
    pick = ("" if not real else
            f" Pick {real[0]} in {where}." if len(real) == 1 else
            f" Pick {', '.join(real[:-1])} or {real[-1]} in {where}.")
    return f"Priced from {SYNTHETIC}: made-up prices, not {whose}.{pick}"


class UnknownSourceError(KeyError):
    """Raised when a source name is not registered."""


class MarketService:
    """Routes market-data requests to an explicitly named ``DataSource``."""

    def __init__(self, sources: list[DataSource]) -> None:
        if not sources:
            raise ValueError("MarketService requires at least one source")
        self._sources: dict[str, DataSource] = {s.name: s for s in sources}
        if len(self._sources) != len(sources):
            raise ValueError("duplicate source names")

    @property
    def source_names(self) -> list[str]:
        return list(self._sources)

    def default_source(self) -> str:
        """Where "Prices from" opens without a saved choice: Massive when
        keyed, else IBKR when on, else ``file`` (module docstring, D162)."""
        return pick_default(self.source_names)

    def get_history(
        self, symbol: str, start: datetime, end: datetime, source: str, *, basis: PriceBasis
    ) -> PriceHistory:
        """Daily history for ``symbol`` from the named source, on the named
        price basis: every caller says which, as it says the source (D23,
        D38). Return math wants ``ADJUSTED``; levels want ``TRADED``."""
        return self._resolve(source).get_history(symbol, start, end, basis)

    def get_return_history(self, symbol: str, start: datetime, end: datetime,
                           source: str) -> PriceHistory:
        """History for return math on pages with no Prices choice (D38):
        adjusted, or traded where the source holds no adjusted prices for
        the symbol (an import without ``adj_close``). The history's
        ``basis`` says which it is."""
        try:
            return self.get_history(symbol, start, end, source, basis=PriceBasis.ADJUSTED)
        except BasisUnavailableError as exc:
            _logger.info("%s: %s; using traded prices for returns", symbol, exc)
            return self.get_history(symbol, start, end, source, basis=PriceBasis.TRADED)

    def get_stored_returns(self, symbol: str, start: datetime, end: datetime,
                           source: str) -> PriceHistory:
        """``get_return_history`` from the store alone (D207): a cached source
        isn't asked for anything. The others have no network to ask, so they
        answer as usual. Raises ``SourceOfflineError`` when nothing's stored."""
        found = self._resolve(source)
        read = getattr(found, "get_stored", found.get_history)
        try:
            return read(symbol, start, end, PriceBasis.ADJUSTED)
        except BasisUnavailableError as exc:
            _logger.info("%s: %s; using traded prices for returns", symbol, exc)
            return read(symbol, start, end, PriceBasis.TRADED)

    def get_quote(self, symbol: str, source: str) -> Quote:
        """Latest available price for ``symbol`` from the named source."""
        return self._resolve(source).get_quote(symbol)

    def _resolve(self, source: str) -> DataSource:
        if source not in self._sources:
            raise UnknownSourceError(
                f"unknown data source {source!r}; available: {list(self._sources)}"
            )
        return self._sources[source]