"""Massive's extras for the Short interest, Description and IPO pages (X,
D171).

``ExtrasService`` reads each from the store, fetched from Massive first
only on request, through the one ``MassiveClient`` Quant Hub shares (its
spacing keeps every page under the plan's five requests a minute).

- **Short volume** (SI): fetched with SI's "Fetch from Massive", one
  request for the ticker's two years. Each day is set beside the day's
  consolidated volume: S3's stored session (every US stock's day), else
  the ticker's stored daily bars (``WorkstationService.quoted_volumes``),
  else none, and the off-exchange share is then blank
  (``data/short_volume.py``). FINRA's volume and S3's are as traded; bars
  are rescaled at a split (D38), so they aren't used for the days before a
  stored one.
- **The free float and peers** (DES): fetched with DES's "Fetch all",
  each skipped while the stored one is fresh: a free float less than a
  week old, peers less than 30 days old.
- **IPOs** (IPO): "Fetch IPOs" asks for two years of listings, then the
  upcoming offers by status (rumored, pending, postponed): one request
  each, as Massive documents ``ipo_status``. Each offer then gets how it
  traded, from S3's stored sessions (``data/ipos.py``), its filer's CIK
  from the SEC's ticker map, and its EDGAR link, from the filer's stored
  filing index when there is one.

A failed fetch serves what's stored, with a note; with nothing stored it
raises. Without a key, stored records still show; fetching says how to
add one.

Runs on the task-worker thread (database, and the network on a fetch).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from quant_hub.data.free_float import FreeFloat
from quant_hub.data.ipos import Ipo, Session, Traded, due_sessions, edgar_url, traded
from quant_hub.data.short_volume import ShortVolumeRow, rows
from quant_hub.providers.massive import SOURCE, MassiveClient, MassiveError
from quant_hub.services.corporate_actions import NO_KEY
from quant_hub.services.not_stored import NotStoredError
from quant_hub.services.workstation import WorkstationService
from quant_hub.storage.extras_store import ExtrasStore
from quant_hub.storage.fundamentals_store import FundamentalsStore
from quant_hub.storage.market_store import MarketStore

_logger = logging.getLogger(__name__)

FLOAT_FRESH = timedelta(days=7)
PEERS_FRESH = timedelta(days=30)
LISTED_BACK = timedelta(days=730)            # the free plan's two years
UPCOMING_STATUSES = ("rumor", "pending", "postponed")


@dataclass(frozen=True)
class ShortVolumeData:
    """A ticker's stored short volume, each day with its consolidated
    volume, and where those came from."""

    ticker: str
    rows: tuple[ShortVolumeRow, ...] = field(repr=False)
    fetched_at: datetime
    volume_note: str                          # where the day's volumes came from
    note: str = ""                            # a failed fetch served from the store


@dataclass(frozen=True)
class FloatData:
    """A ticker's latest stored free float, and every one stored."""

    ticker: str
    latest: FreeFloat
    fetched_at: datetime
    history: tuple[FreeFloat, ...]
    note: str = ""


@dataclass(frozen=True)
class PeersData:
    """A ticker's stored related tickers, in Massive's order."""

    ticker: str
    tickers: tuple[str, ...]
    fetched_at: datetime
    note: str = ""


@dataclass(frozen=True)
class IpoRow:
    """One offer, how it traded, its filer's CIK and its EDGAR link."""

    ipo: Ipo
    traded: Traded
    cik: int | None
    url: str


@dataclass(frozen=True)
class IpoView:
    """Every stored offer, newest first, and what the store held."""

    rows: tuple[IpoRow, ...] = field(repr=False)
    fetched_at: datetime
    today: date
    sessions: int                             # S3's stored sessions
    note: str = ""


class ExtrasService:
    def __init__(self, store: ExtrasStore, client: MassiveClient | None,
                 market_store: MarketStore, fundamentals_store: FundamentalsStore,
                 workstation: WorkstationService,
                 now: Callable[[], datetime] = datetime.now) -> None:
        self._store = store
        self._client = client
        self._market = market_store
        self._fundamentals = fundamentals_store
        self._workstation = workstation
        self._now = now

    @property
    def has_key(self) -> bool:
        return self._client is not None

    # ------------------------------------------------------- short volume
    def short_volume(self, ticker: str, refresh: bool = False) -> ShortVolumeData:
        """The ticker's daily short volume (module docstring). No rows when
        Massive has just answered with none and none are stored."""
        ticker = _clean(ticker)
        note = ""
        if refresh:
            client = self._need_client()
            try:
                self._store.save_short_volume(SOURCE, ticker, client.short_volume(ticker),
                                              self._now())
            except MassiveError as exc:
                held = self._store.short_volume_fetched(SOURCE, ticker)
                if held is None:
                    raise
                note = (f"the short-volume fetch failed ({exc}); serving the days fetched "
                        f"{held:%Y-%m-%d}")
                _logger.warning("short volume: %s", note)
        fetched = self._store.short_volume_fetched(SOURCE, ticker)
        if fetched is None and refresh:       # Massive answered, with none for it
            return ShortVolumeData(ticker, (), self._now(), "")
        if fetched is None:
            raise NotStoredError(f"no short volume stored for {ticker}",
                                 "press Fetch from Massive")
        volumes = self._store.short_volume(SOURCE, ticker)
        days = [v.day for v in volumes]
        consolidated = {d: r.volume for d, r in
                        self._market.ticker_rows(SOURCE, ticker, days).items()}
        from_s3 = len(consolidated)
        from_bars = rescaled = 0
        bar_note = ""
        if len(consolidated) < len(days):
            series, bar_note = self._workstation.quoted_volumes(ticker)
            if series is not None:
                by_day = {ts.date(): float(v) for ts, v in series.items() if v > 0}
                split = max((s.executed for s in self._market.splits(SOURCE).get(ticker, ())),
                            default=date.min)
                for d in days:
                    if d not in consolidated and d in by_day:
                        if d < split:
                            rescaled += 1
                            continue
                        consolidated[d] = by_day[d]
                        from_bars += 1
        missing = len(days) - len(consolidated) - rescaled
        parts = [f"the day's volume from S3's stored sessions for {from_s3:,} days"]
        if from_bars:
            parts.append(f"{bar_note} for {from_bars:,}")
        if rescaled:
            parts.append(f"not from the daily bars for {rescaled:,} before the split of {split}, "
                         "which rescaled them, so their off-exchange share is blank")
        if missing:
            parts.append(f"none stored for {missing:,}, so their off-exchange share is blank")
        return ShortVolumeData(ticker, tuple(rows(volumes, consolidated)), fetched, "; ".join(parts),
                               note)

    # ------------------------------------------------- free float, peers
    def free_float(self, ticker: str, refresh: bool = False) -> FloatData:
        """The ticker's latest free float, fetched first on ``refresh`` when
        the stored one is over a week old (module docstring)."""
        ticker = _clean(ticker)
        stored = self._store.free_floats(SOURCE, ticker)
        note = ""
        if refresh and (not stored or self._now() - stored[0][1] >= FLOAT_FRESH):
            client = self._need_client()
            try:
                found = client.free_float(ticker)
                if found is None:
                    note = f"Massive has no free float for {ticker}"
                else:
                    self._store.save_free_float(SOURCE, ticker, found, self._now())
            except MassiveError as exc:
                if not stored:
                    raise
                note = f"the free-float fetch failed ({exc}); serving the stored one"
                _logger.warning("free float: %s", note)
            stored = self._store.free_floats(SOURCE, ticker)
        if not stored:
            if note:                          # Massive answered, with none for it
                raise ValueError(note)
            raise NotStoredError(f"no free float stored for {ticker}", "press Fetch all")
        latest, fetched = stored[0]
        return FloatData(ticker, latest, fetched, tuple(f for f, _ in stored), note)

    def peers(self, ticker: str, refresh: bool = False) -> PeersData:
        """The ticker's related tickers, fetched first on ``refresh`` when the
        stored list is 30 days old or more (module docstring)."""
        ticker = _clean(ticker)
        held = self._store.related(SOURCE, ticker)
        note = ""
        if refresh and (held is None or self._now() - held[1] >= PEERS_FRESH):
            client = self._need_client()
            try:
                found = client.related(ticker)
                if found:
                    self._store.save_related(SOURCE, ticker, found, self._now())
                else:
                    note = f"Massive lists no related tickers for {ticker}"
            except MassiveError as exc:
                if held is None:
                    raise
                note = f"the peers fetch failed ({exc}); serving the stored list"
                _logger.warning("peers: %s", note)
            held = self._store.related(SOURCE, ticker)
        if held is None:
            if note:                          # Massive answered, with none for it
                raise ValueError(note)
            raise NotStoredError(f"no peers stored for {ticker}", "press Fetch all")
        return PeersData(ticker, tuple(held[0]), held[1], note)

    # -------------------------------------------------------------- IPOs
    def ipos(self, refresh: bool = False) -> IpoView:
        """Every stored offer with how it traded (module docstring)."""
        note = ""
        if refresh:
            note = self._fetch_ipos()
        fetched = self._store.ipos_fetched(SOURCE)
        if fetched is None:
            raise NotStoredError("no IPOs stored", "press Fetch IPOs")
        today = self._now().date()
        out = []
        for offer in self._store.ipos(SOURCE):
            due = (due_sessions(offer.listing_date, today)
                   if offer.listing_date is not None and not offer.upcoming else ())
            found = self._market.ticker_rows(SOURCE, offer.ticker, due) if due else {}
            sessions = {d: Session(r.open, r.close, r.volume) for d, r in found.items()}
            cik = self._cik(offer.ticker)
            filings = self._fundamentals.filings(cik) if cik is not None else []
            out.append(IpoRow(offer, traded(offer, sessions, today), cik,
                              edgar_url(cik, filings, offer.issuer)))
        return IpoView(tuple(out), fetched, today, self._market.coverage(SOURCE).sessions, note)

    def _fetch_ipos(self) -> str:
        """Two years of listings, then each upcoming status; what was got is
        saved even when a later request fails. After all of them, the stored
        upcoming offers none returned are dropped (``data/ipos.py``).
        Returns a note, or ""."""
        client = self._need_client()
        now = self._now()
        asks: list[tuple[str, Callable[[], list[Ipo]]]] = [
            ("the listings", lambda: client.ipos(listed_since=now.date() - LISTED_BACK))]
        asks += [(f"the {s} offers", lambda s=s: client.ipos(status=s))
                 for s in UPCOMING_STATUSES]
        listed: set[str] = set()
        for what, ask in asks:
            try:
                offers = ask()
                self._store.save_ipos(SOURCE, offers, now)
                listed |= {o.key for o in offers}
            except MassiveError as exc:
                if self._store.ipos_fetched(SOURCE) is None:
                    raise
                note = f"fetching {what} failed ({exc}); serving what's stored"
                _logger.warning("IPOs: %s", note)
                return note
        dropped = self._store.drop_ipos(SOURCE, UPCOMING_STATUSES, listed)
        if dropped:
            _logger.info("IPOs: %d upcoming offers Massive no longer lists dropped", dropped)
        return ""

    def _cik(self, ticker: str) -> int | None:
        """The filer's CIK from the SEC's ticker map (stored by any SEC
        fetch), matched as the SEC writes a class too (BRK-B for BRK.B)."""
        for symbol in dict.fromkeys((ticker.upper(), ticker.upper().replace(".", "-"))):
            found = self._fundamentals.ticker(symbol)
            if found is not None:
                return found[0]
        return None

    def _need_client(self) -> MassiveClient:
        if self._client is None:
            raise MassiveError(NO_KEY)
        return self._client


def _clean(ticker: str) -> str:
    ticker = ticker.strip().upper()
    if not ticker:
        raise ValueError("enter a ticker")
    return ticker
