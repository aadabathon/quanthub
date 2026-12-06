"""External series for the models: fetched, stored, served offline (D60).

The data batch (D59) accumulates free series in the store. This service
fetches them, through the providers, and serves them back from the store.

* ``refresh_french`` brings Ken French's daily files. A dataset is fetched
  when its stored copy is more than ``FRENCH_STALE_AFTER`` old, or always
  with ``force``. The library rebuilds the files monthly, so a week-old
  copy has missed at most one rebuild. Each dataset succeeds or fails on its
  own, and a failure keeps the stored copy, saying so in the report.
* ``refresh_fred`` brings FRED's series (HEDGE U2, D69): the VIX and the
  3-month bill rates, and since D145 the breakevens, the inflation-indexed
  yields and the broad dollar index (``providers/fred.CATALOG``). A series
  is fetched when its stored copy is more than ``FRED_STALE_AFTER`` old,
  or always with ``force``. It needs ``[fred] key``; without one it says
  how to set it.
* ``refresh_economy`` brings Massive's economy data (F1, D145): the
  Treasury curve, inflation and its expectations, labor and the funding
  rates (``providers/massive_economy.CATALOG``), one call per endpoint
  through the shared Massive client. An endpoint is fetched when its
  stored copy is more than ``ECONOMY_STALE_AFTER`` old, or always with
  ``force``. Each fetch replaces its series whole (the Fed and the BLS
  revise). Then the monthly real yields are derived from what's stored.
  It needs ``[massive] key``; without one it says how to set it.
* ``timing`` says when a series' value is taken and known: per series
  for FRED's and Massive's economy data, else its source's row in
  ``data/aligned.py``.
* ``import_shiller`` reads the Shiller CSV you saved from ``ie_data.xls``
  (``importers/shiller_csv.py``). Each import is a whole snapshot: Shiller
  revises history (CPI, recent earnings), so it replaces the stored series,
  and the file's SHA-256 says which import a number came from.
* ``series`` and ``catalog`` read the store only, so the models work
  offline once a series has been fetched or imported.

Runs on the task-worker thread (network and database).
"""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from quant_hub.data.aligned import Timing, source_timing
from quant_hub.data.series import StoredSeries
from quant_hub.importers.shiller_csv import SOURCE as SHILLER
from quant_hub.importers.shiller_csv import ShillerImport, parse_shiller_csv
from quant_hub.providers import massive_economy as economy
from quant_hub.providers.fred import (
    CATALOG as FRED_CATALOG,
)
from quant_hub.providers.fred import (
    SOURCE as FRED,
)
from quant_hub.providers.fred import (
    FredClient,
    FredError,
    parse_observations,
    valid_key,
)
from quant_hub.providers.ken_french import (
    DATASETS,
    FrenchClient,
    FrenchError,
    parse_dataset,
)
from quant_hub.providers.ken_french import (
    SOURCE as FRENCH,
)
from quant_hub.providers.massive import MassiveClient, MassiveError
from quant_hub.storage.series_store import CatalogRow, SeriesStore

_logger = logging.getLogger(__name__)

FRENCH_STALE_AFTER = timedelta(days=7)      # the files are rebuilt monthly
FRED_STALE_AFTER = timedelta(hours=20)      # daily series, a new value each business day
NO_FRED_KEY = ('set [fred] key = "…" in settings.toml (a free key from '
               "fredaccount.stlouisfed.org), then restart")
ECONOMY_STALE_AFTER = timedelta(hours=20)   # daily series, as FRED's
NO_MASSIVE_KEY = ('set [massive] key = "…" in settings.toml (a free key from '
                  "massive.com), then restart")


@dataclass(frozen=True)
class FetchOutcome:
    dataset: str          # "ff3"
    status: str           # "fetched" | "fresh" | "failed"
    series: int = 0       # series stored by this fetch
    values: int = 0
    message: str = ""

    def __str__(self) -> str:
        if self.status == "fetched":
            return f"{self.dataset}: {self.series} series, {self.values:,} values"
        if self.status == "fresh":
            return f"{self.dataset}: stored copy is fresh ({self.message})"
        return f"{self.dataset}: failed, {self.message}"


class ExternalDataService:
    def __init__(self, store: SeriesStore,
                 french_client_factory: Callable[[], FrenchClient] = FrenchClient,
                 now: Callable[[], datetime] = datetime.now, fred_key: str = "",
                 fred_client_factory: Callable[[str], FredClient] = FredClient,
                 massive: MassiveClient | None = None) -> None:
        self._store = store
        self._massive = massive     # the core's one client, so its spacing covers every call
        self._french_factory = french_client_factory
        self._french: FrenchClient | None = None
        self._now = now
        self._fred_key = fred_key.strip()
        self._fred_factory = fred_client_factory
        self._fred: FredClient | None = None

    @property
    def has_fred_key(self) -> bool:
        return valid_key(self._fred_key)

    def refresh_fred(self, force: bool = False) -> list[FetchOutcome]:
        """Fetch each stale FRED series (module docstring); one outcome each.
        Raises ``FredError`` without a valid key."""
        if not self.has_fred_key:
            raise FredError(NO_FRED_KEY)
        if self._fred is None:
            self._fred = self._fred_factory(self._fred_key)
        outcomes = []
        for entry in FRED_CATALOG.values():
            fetched = self._store.fetched_at(FRED, entry.series)
            if not force and fetched is not None and self._now() - fetched <= FRED_STALE_AFTER:
                outcomes.append(FetchOutcome(entry.series, "fresh",
                                             message=f"fetched {fetched:%Y-%m-%d %H:%M}"))
                continue
            try:
                payload = self._fred.observations(entry)
                parsed = parse_observations(entry, payload)
                kept = self._store.save([parsed], self._now(), hashlib.sha256(payload).hexdigest())
                outcomes.append(FetchOutcome(entry.series, "fetched", 1, kept))
            except FredError as exc:
                held = "; the stored copy stays" if fetched is not None else ""
                outcomes.append(FetchOutcome(entry.series, "failed", message=f"{exc}{held}"))
        for outcome in outcomes:
            log = _logger.warning if outcome.status == "failed" else _logger.info
            log("FRED %s", outcome)
        return outcomes

    @property
    def has_massive_key(self) -> bool:
        return self._massive is not None

    def refresh_economy(self, force: bool = False) -> list[FetchOutcome]:
        """Fetch each stale economy endpoint, then derive the real yields
        (module docstring); one outcome per endpoint. Raises
        ``MassiveError`` without a key."""
        if self._massive is None:
            raise MassiveError(NO_MASSIVE_KEY)
        outcomes, fetched_any = [], False
        for endpoint in economy.ENDPOINTS:
            first = next(e.series for e in economy.CATALOG.values() if e.endpoint == endpoint)
            fetched = self._store.fetched_at(economy.SOURCE, first)
            if not force and fetched is not None and self._now() - fetched <= ECONOMY_STALE_AFTER:
                outcomes.append(FetchOutcome(endpoint, "fresh",
                                             message=f"fetched {fetched:%Y-%m-%d %H:%M}"))
                continue
            try:
                rows, sha256 = self._massive.economy(endpoint)
                parsed = economy.parse_endpoint(endpoint, rows)
                if not parsed:
                    raise MassiveError(f"{endpoint}: Massive returned no values")
                kept = self._store.save(parsed, self._now(), sha256)
                outcomes.append(FetchOutcome(endpoint, "fetched", len(parsed), kept))
                fetched_any = True
                expected = {e.series for e in economy.CATALOG.values() if e.endpoint == endpoint}
                missing = sorted(expected - {s.meta.series for s in parsed})
                if missing:
                    _logger.warning("Massive economy %s: no values for %s", endpoint,
                                    ", ".join(missing))
            except MassiveError as exc:
                held = "; the stored copy stays" if fetched is not None else ""
                outcomes.append(FetchOutcome(endpoint, "failed", message=f"{exc}{held}"))
        if fetched_any:
            outcomes.append(self._derive_real_yields())
        for outcome in outcomes:
            log = _logger.warning if outcome.status == "failed" else _logger.info
            log("Massive economy %s", outcome)
        return outcomes

    def _derive_real_yields(self) -> FetchOutcome:
        """The monthly real yields from the stored curve and breakevens."""
        derived, shas = [], []
        for series, (nominal, breakeven) in economy.REAL.items():
            n = self._store.series(economy.SOURCE, nominal)
            b = self._store.series(economy.SOURCE, breakeven)
            if n is None or b is None:
                continue
            made = economy.real_yield(series, _pairs(n), _pairs(b))
            if made is not None:
                derived.append(made)
                shas.append(n.sha256 + b.sha256)
        if not derived:
            return FetchOutcome(economy.DERIVED, "failed",
                                message="the curve or the breakevens aren't stored")
        sha = hashlib.sha256("".join(shas).encode("ascii")).hexdigest()
        kept = self._store.save(derived, self._now(), sha)
        return FetchOutcome(economy.DERIVED, "fetched", len(derived), kept)

    def timing(self, source: str, series: str) -> Timing:
        """When one stored series' value is taken and known (module docstring)."""
        if source == economy.SOURCE:
            return economy.timing(series)
        if source == FRED:
            entry = next((e for e in FRED_CATALOG.values() if e.series == series), None)
            return entry.timing if entry is not None else source_timing(source)
        return source_timing(source)

    def refresh_french(self, force: bool = False) -> list[FetchOutcome]:
        """Fetch each stale French dataset (module docstring); one outcome each."""
        outcomes = []
        for key, dataset in DATASETS.items():
            fetched = self._store.fetched_at(FRENCH, f"{key}.")
            if not force and fetched is not None and self._now() - fetched <= FRENCH_STALE_AFTER:
                outcomes.append(FetchOutcome(key, "fresh", message=f"fetched {fetched:%Y-%m-%d}"))
                continue
            try:
                payload = self._client().fetch(dataset)
                parsed = parse_dataset(dataset, payload)
                kept = self._store.save(parsed, self._now(), hashlib.sha256(payload).hexdigest())
                outcomes.append(FetchOutcome(key, "fetched", len(parsed), kept))
            except FrenchError as exc:
                held = "; the stored copy stays" if fetched is not None else ""
                outcomes.append(FetchOutcome(key, "failed", message=f"{exc}{held}"))
        for outcome in outcomes:
            log = _logger.warning if outcome.status == "failed" else _logger.info
            log("Ken French %s", outcome)
        return outcomes

    def import_shiller(self, path: str | Path) -> ShillerImport:
        """Store the Shiller CSV at ``path`` (module docstring). Raises
        ``ShillerError`` naming what's wrong, or ``OSError``."""
        payload = Path(path).read_bytes()
        parsed = parse_shiller_csv(payload)
        self._store.save(parsed.series, self._now(), hashlib.sha256(payload).hexdigest())
        _logger.info("Shiller: %d series, %s to %s; %s left out as provisional; earnings through %s",
                     len(parsed.series), parsed.first[:7], parsed.last[:7], parsed.dropped[:7],
                     parsed.earnings_through[:7] or "none")
        return parsed

    def series(self, source: str, series: str) -> StoredSeries:
        """A stored series. Raises ``LookupError`` saying how to fetch it."""
        stored = self._store.series(source, series)
        if stored is None:
            hint = {FRENCH: " (Fetch Ken French on the Data page, or Ctrl+K: Fetch Ken French "
                            "factors)",
                    SHILLER: " (Ctrl+K: Import Shiller CSV…)",
                    FRED: " (Fetch FRED on the Data page, or Ctrl+K: Fetch FRED series)",
                    economy.SOURCE: " (Ctrl+K: Fetch economy data)"}.get(source, "")
            raise LookupError(f"{source}/{series} hasn't been fetched yet{hint}")
        return stored

    def catalog(self, source: str | None = None) -> list[CatalogRow]:
        return self._store.catalog(source)

    def _client(self) -> FrenchClient:
        if self._french is None:
            self._french = self._french_factory()
        return self._french


def _pairs(stored: StoredSeries) -> list[tuple[str, float]]:
    """A stored series as (ISO date, value) pairs."""
    return [(f"{day:%Y-%m-%d}", float(value)) for day, value in stored.values.items()]
