"""The GUI-independent half of the composition root.

``build_core`` constructs and wires everything below the GUI — event bus,
logging, broker, stores, market service, task runner. ``app.py`` calls it
and builds the window on top; a script or notebook can call it alone to get
the same fully wired services without any widgets.
"""

from __future__ import annotations

import logging
import sys
from dataclasses import dataclass
from pathlib import Path

from quant_hub.broker.ibkr import IBKRBroker
from quant_hub.broker.market_source import IBKRSource
from quant_hub.broker.option_chain import IBKROptionChainSource
from quant_hub.config import AppConfig, load_config
from quant_hub.data.sources import SyntheticSource
from quant_hub.events import EventBus, EventBusLogHandler
from quant_hub.providers.massive import MassiveClient
from quant_hub.services.accounts import AccountService
from quant_hub.services.activity import ActivityService
from quant_hub.services.alerts import AlertService
from quant_hub.services.book import PortfolioBook
from quant_hub.services.cached_source import CachedSource
from quant_hub.services.chain_collector import ChainCollector
from quant_hub.services.corporate_actions import CorporateActionsService
from quant_hub.services.cusip_map import CusipMapService
from quant_hub.services.desk import VOICES, DeskService, tail_voice
from quant_hub.services.drawings import DrawingService
from quant_hub.services.earnings import STATE_KEY as EARNINGS_STATE
from quant_hub.services.earnings import EarningsService
from quant_hub.services.external_data import ExternalDataService
from quant_hub.services.file_import import FileImportService, FileSource
from quant_hub.services.filing_compare import FilingCompareService
from quant_hub.services.fund_holdings import FundHoldingsService
from quant_hub.services.fundamentals import FundamentalsService
from quant_hub.services.hedge import HedgeService
from quant_hub.services.holders import HoldersService
from quant_hub.services.ideas import IdeaService
from quant_hub.services.insiders import InsiderService
from quant_hub.services.liabilities import LiabilityService
from quant_hub.services.market_service import MarketService
from quant_hub.services.market_summary import MarketSummaryService
from quant_hub.services.massive_extras import ExtrasService
from quant_hub.services.massive_source import MassiveSource
from quant_hub.services.names import NameService
from quant_hub.services.news import NewsService, held_symbols
from quant_hub.services.notify import Notifier
from quant_hub.services.option_chains import ChainService
from quant_hub.services.portfolio import PortfolioService
from quant_hub.services.positioning import PositioningService
from quant_hub.services.research import ResearchService
from quant_hub.services.screener import ScreenerService
from quant_hub.services.security_ids import SecurityIdService
from quant_hub.services.valuation import ValuationService
from quant_hub.services.workstation import WorkstationService
from quant_hub.services.world import WorldService
from quant_hub.storage.activity_store import ActivityStore
from quant_hub.storage.alerts_store import AlertStore
from quant_hub.storage.bar_store import BarStore
from quant_hub.storage.chain_store import ChainStore
from quant_hub.storage.corporate_store import CorporateStore
from quant_hub.storage.desk_store import DeskStore
from quant_hub.storage.drawing_store import DrawingStore
from quant_hub.storage.extras_store import ExtrasStore
from quant_hub.storage.filing_texts_store import FilingTextStore
from quant_hub.storage.fundamentals_store import FundamentalsStore
from quant_hub.storage.holders_store import HoldersStore
from quant_hub.storage.holdings_store import HoldingsStore
from quant_hub.storage.idea_store import IdeaStore
from quant_hub.storage.insider_store import InsiderStore
from quant_hub.storage.liabilities_store import LiabilityStore
from quant_hub.storage.market_store import MarketStore
from quant_hub.storage.news_store import NewsStore
from quant_hub.storage.position_store import PositionStore
from quant_hub.storage.positioning_store import PositioningStore
from quant_hub.storage.research_store import ResearchStore
from quant_hub.storage.schema import prepare_store
from quant_hub.storage.series_store import SeriesStore
from quant_hub.storage.state_store import ViewStateStore
from quant_hub.storage.valuation_store import ValuationStore
from quant_hub.tasks import TaskRunner

_logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Core:
    config: AppConfig
    bus: EventBus
    broker: IBKRBroker
    store: BarStore
    state_store: ViewStateStore
    market_service: MarketService
    chain_store: ChainStore
    chains: ChainService
    chain_collector: ChainCollector
    workstation: WorkstationService
    file_import: FileImportService
    position_store: PositionStore
    portfolio: PortfolioService
    research_store: ResearchStore
    research: ResearchService
    fundamentals_store: FundamentalsStore
    fundamentals: FundamentalsService
    valuation_store: ValuationStore
    valuation: ValuationService
    series_store: SeriesStore
    external_data: ExternalDataService
    holdings_store: HoldingsStore
    fund_holdings: FundHoldingsService
    security_ids: SecurityIdService
    hedge: HedgeService
    # Today's book as Portfolio analyses it: What-if's and the Hedge Lab's,
    # unless an extension supplies its own (D89).
    book: PortfolioBook
    # A broker's transaction history, imported (TR1, D90).
    activity_store: ActivityStore
    activity: ActivityService
    # The desk: snapshots of every voice's claims, and decisions (D1, D96).
    desk_store: DeskStore
    desk: DeskService
    tasks: TaskRunner
    # Massive's dividends and short interest (S2, D140).
    corporate_store: CorporateStore
    corporate: CorporateActionsService
    # Every US stock's day, the splits, tickers and SEC frames (S3, D142).
    market_store: MarketStore
    market_summary: MarketSummaryService
    # Insiders' Forms 3, 4 and 5 from the SEC (S4a, D146).
    insider_store: InsiderStore
    insiders: InsiderService
    # Massive's news per ticker (S5, D149).
    news_store: NewsStore
    news: NewsService
    # Results releases, their reactions and the priced moves (ER, D167).
    earnings: EarningsService
    # The CUSIP map's OpenFIGI steps, shared by the Heatmap and "Fetch fund
    # holdings…" (D143, D170).
    cusip_map: CusipMapService
    # Managers' 13F holdings from the SEC's data sets (HDSa, D172).
    holders_store: HoldersStore
    holders: HoldersService
    # Massive's extras: short volume, free floats, peers and IPOs (X, D171).
    extras_store: ExtrasStore
    extras: ExtrasService
    # The names Ctrl+K searches: tickers, funds, outside series (SECF, D178).
    names: NameService
    # Countries and commodities through US-listed funds (World, D179).
    world: WorldService
    # Every listed company's size, valuation and growth (EQSa, D180).
    screener: ScreenerService
    # Your own levels, day's moves and dates, checked daily (AL, D187).
    alerts_store: AlertStore
    alerts: AlertService
    # The Windows notification of a met one, and your switch for it (ALb, D190).
    notifier: Notifier
    # What you owe, beside your book (D191).
    liability_store: LiabilityStore
    liabilities: LiabilityService
    # The 10-Ks and 10-Qs you compared, as text (FC, D196).
    filing_text_store: FilingTextStore
    filing_compare: FilingCompareService
    # Ideas about a stock against the market, and their record (D197).
    idea_store: IdeaStore
    ideas: IdeaService
    # Who holds each side of 50 futures markets, from the CFTC (D198).
    positioning_store: PositioningStore
    positioning: PositioningService
    drawing_store: DrawingStore
    drawings: DrawingService
    # Read-only IBKR accounts (E1); None when IBKR is off in settings.
    accounts: AccountService | None = None

    def shutdown(self) -> None:
        """Stop the worker, drop the broker connection, close the stores.
        Each step is guarded so one failure cannot skip the rest."""
        self.tasks.shutdown()
        for name, step in (
            ("disconnecting broker", self.broker.disconnect),
            ("closing bar store", self.store.close),
            ("closing view-state store", self.state_store.close),
            ("closing chain store", self.chain_store.close),
            ("closing position store", self.position_store.close),
            ("closing research store", self.research_store.close),
            ("closing fundamentals store", self.fundamentals_store.close),
            ("closing valuation store", self.valuation_store.close),
            ("closing series store", self.series_store.close),
            ("closing holdings store", self.holdings_store.close),
            ("closing activity store", self.activity_store.close),
            ("closing desk store", self.desk_store.close),
            ("closing corporate-actions store", self.corporate_store.close),
            ("closing market store", self.market_store.close),
            ("closing insider store", self.insider_store.close),
            ("closing news store", self.news_store.close),
            ("closing 13F store", self.holders_store.close),
            ("closing extras store", self.extras_store.close),
            ("closing alerts store", self.alerts_store.close),
            ("closing debts store", self.liability_store.close),
            ("closing filing texts", self.filing_text_store.close),
            ("closing ideas", self.idea_store.close),
            ("closing positioning store", self.positioning_store.close),
            ("closing drawings store", self.drawing_store.close),
        ):
            try:
                step()
            except Exception:
                _logger.exception("error %s at shutdown", name)


def setup_logging(bus: EventBus) -> None:
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    # Idempotent: building the app again in one process (smoke tests,
    # scripts) replaces our handlers instead of stacking duplicates, which
    # would print every record N times and keep dead buses alive.
    for handler in [h for h in root_logger.handlers if getattr(h, "quant_hub", False)]:
        root_logger.removeHandler(handler)

    # Windowed launches (the gui-scripts entry point, i.e. double-clicking
    # the app) have no console: sys.stderr is None, so a StreamHandler here
    # would target nothing. The event-bus handler below (-> Log panel) is
    # the real log surface for that case; console output is a `python -m
    # quant_hub` debugging convenience only.
    if sys.stderr is not None:
        console = logging.StreamHandler()
        console.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)-8s %(name)s: %(message)s")
        )
        console.quant_hub = True
        root_logger.addHandler(console)

    bus_handler = EventBusLogHandler(bus)
    bus_handler.setFormatter(logging.Formatter("%(message)s"))
    bus_handler.quant_hub = True
    root_logger.addHandler(bus_handler)

    # ibapi's own loggers narrate every request/response at INFO; that
    # belongs in a wire trace, not the GUI log panel (observed against live
    # TWS, 2026-08-14). Our broker module logs the meaningful events itself.
    logging.getLogger("ibapi").setLevel(logging.WARNING)


def build_core(config: AppConfig | None = None) -> Core:
    """Wire the core. With no ``config``, the user's settings file is read
    over the defaults (``config.load_config``); scripts and tests pass one."""
    problems: list[str] = []
    if config is None:
        config, problems = load_config()
    bus = EventBus()
    setup_logging(bus)
    for problem in problems:
        _logger.warning("settings: %s", problem)

    # Before any store opens the file: bring its schema up to date, backing
    # it up first if anything changes (storage/schema.py, D36).
    schema = prepare_store(config.db_path)
    if schema.migrated_from is not None:
        _logger.info("store schema v%d -> v%d; backup at %s", schema.migrated_from,
                     schema.version, schema.backup)

    broker = IBKRBroker(config, bus)
    store = BarStore(config.db_path)
    # Same db file as the bar store — just a second, unrelated table. Each
    # view owns its own state shape as an opaque JSON blob.
    state_store = ViewStateStore(config.db_path)
    # IBKR is wrapped in the cache; synthetic stays direct (generated
    # experiments are reproducible from their parameters — persistence is
    # for acquired observations only). No active source: every caller names
    # its source explicitly (D23).
    # Imported files are always a source (D34): "file" serves what was
    # imported. IBKR is optional: turned off in settings, it registers no
    # sources, and pages offer only the rest.
    ibkr = config.ibkr_enabled
    # Massive's daily bars, cached the same way, when [massive] key is set (D97).
    # One client for every Massive call, so its spacing keeps them all under
    # the free plan's five a minute (dividends and short interest too, D140).
    massive_client = MassiveClient(config.massive_key) if config.massive_key else None
    massive = ([CachedSource(MassiveSource(massive_client), store)]
               if massive_client is not None else [])
    market_service = MarketService(
        sources=[SyntheticSource(), FileSource(store),
                 *([CachedSource(IBKRSource(broker), store)] if ibkr else []), *massive],
    )
    # Option chains: live providers by name (D34), every fetch saved as a
    # snapshot in the same database (D33), plus "stored" for saved ones.
    chain_store = ChainStore(config.db_path)
    chains = ChainService([IBKROptionChainSource(broker)] if ibkr else [], chain_store)
    # Imported positions, kept as dated snapshots in the same database (P2).
    position_store = PositionStore(config.db_path)
    research_store = ResearchStore(config.db_path)
    # SEC facts as filed, same database (W5); fetching needs [sec] identity.
    fundamentals_store = FundamentalsStore(config.db_path)
    fundamentals = FundamentalsService(fundamentals_store, config.sec_identity)
    # Saved valuations, immutable records in the same database (W6).
    valuation_store = ValuationStore(config.db_path)
    valuation = ValuationService(fundamentals, market_service, valuation_store)
    portfolio = PortfolioService(market_service, position_store)
    # External series as fetched (Ken French first), same database (D60).
    series_store = SeriesStore(config.db_path)
    # Funds' N-PORT holdings, same database (D62); fetching needs [sec] identity.
    holdings_store = HoldingsStore(config.db_path)
    fund_holdings = FundHoldingsService(holdings_store, config.sec_identity)
    # Held symbols' ISINs from IBKR, kept in the same database (A1, D66).
    security_ids = SecurityIdService(holdings_store, broker if ibkr else None)
    # Outside series; Massive's economy data through the one Massive client (F1, D145).
    external_data = ExternalDataService(series_store, fred_key=config.fred_key,
                                        massive=massive_client)
    research = ResearchService(market_service, research_store)
    # A broker's transaction history, same database (TR1, D90).
    activity_store = ActivityStore(config.db_path)
    activity = ActivityService(activity_store, position_store)
    # The desk's snapshots and decisions, same database; JSON beside it (D96).
    desk_store = DeskStore(config.db_path)
    # Massive's dividends and short interest, same database (S2, D140).
    corporate_store = CorporateStore(config.db_path)
    # Every US stock's day from Massive, and the SEC's share counts (S3, D142).
    market_store = MarketStore(config.db_path)
    # Insiders' ownership filings from the SEC, same database (S4a, D146).
    insider_store = InsiderStore(config.db_path)
    # Massive's news, same database (S5, D149).
    news_store = NewsStore(config.db_path)
    # Managers' 13F filings, holdings and totals, same database (HDSa, D172).
    holders_store = HoldersStore(config.db_path)
    # Massive's extras, same database (X, D171).
    extras_store = ExtrasStore(config.db_path)
    # Your alerts and what you did about each, same database (AL, D187).
    alerts_store = AlertStore(config.db_path)
    # Your debts, same database (D191).
    liability_store = LiabilityStore(config.db_path)
    # The text of the 10-Ks and 10-Qs you compared, same database (FC, D196).
    filing_text_store = FilingTextStore(config.db_path)
    # Ideas, their forecasts and what happened, same database (D197).
    idea_store = IdeaStore(config.db_path)
    # The CFTC's futures positioning reports, same database (D198).
    positioning_store = PositioningStore(config.db_path)
    # Your lines on the Chart page, same database (D205).
    drawing_store = DrawingStore(config.db_path)
    # Results releases from the store; the page keeps typed dates (ER, D167).
    workstation = WorkstationService(store)
    corporate = CorporateActionsService(corporate_store, massive_client,
                                        WorkstationService(store))
    market_summary = MarketSummaryService(market_store, massive_client, config.sec_identity,
                                          fundamentals_store)
    earnings = EarningsService(
        fundamentals, workstation, chains, corporate,
        announced=lambda: state_store.load(EARNINGS_STATE).get("announced") or {})
    desk = DeskService(desk_store, market_service, activity,
                       Path(config.db_path).parent / "desk",
                       voices=(*VOICES, tail_voice(external_data)), external=external_data)
    return Core(
        config=config, bus=bus, broker=broker, store=store, state_store=state_store,
        market_service=market_service, chain_store=chain_store, chains=chains,
        # The watchlist's chains, once a trading day after the open (D63),
        # with the expiries after a release ahead (ER, D167).
        chain_collector=ChainCollector(chains, chain_store, config.collect_chains,
                                       targets=earnings.collection_dtes),
        workstation=workstation, file_import=FileImportService(store),
        position_store=position_store, portfolio=portfolio, tasks=TaskRunner(),
        research_store=research_store, research=research,
        fundamentals_store=fundamentals_store, fundamentals=fundamentals,
        valuation_store=valuation_store, valuation=valuation,
        series_store=series_store, external_data=external_data,
        holdings_store=holdings_store, fund_holdings=fund_holdings, security_ids=security_ids,
        # The hedge lab's job, on stored data only (HEDGE U3, D70).
        hedge=HedgeService(external_data, chains, store),
        book=PortfolioBook(portfolio, market_service, state_store),
        activity_store=activity_store, activity=activity, desk_store=desk_store, desk=desk,
        corporate_store=corporate_store,
        market_store=market_store,
        market_summary=market_summary,
        corporate=corporate,
        insider_store=insider_store,
        insiders=InsiderService(insider_store, fundamentals, config.sec_identity),
        news_store=news_store,
        news=NewsService(news_store, massive_client,
                         watchlist=lambda: state_store.load("markets").get("symbols") or [],
                         held=lambda: held_symbols(desk.snapshot)),
        earnings=earnings,
        cusip_map=CusipMapService(market_store, fund_holdings),
        holders_store=holders_store,
        holders=HoldersService(holders_store, market_store, fundamentals, workstation,
                               config.sec_identity),
        extras_store=extras_store,
        extras=ExtrasService(extras_store, massive_client, market_store, fundamentals_store,
                             WorkstationService(store)),
        names=NameService(fundamentals, fund_holdings, fundamentals_store, holdings_store,
                          market_store, workstation, external_data),
        world=WorldService(market_summary, market_store, corporate, workstation),
        screener=ScreenerService(market_summary, market_store),
        alerts_store=alerts_store,
        alerts=AlertService(alerts_store, market_summary, market_store, corporate_store),
        notifier=Notifier(state=state_store),
        liability_store=liability_store,
        liabilities=LiabilityService(liability_store, portfolio, market_service, state_store,
                                     activity, desk_store),
        filing_text_store=filing_text_store,
        filing_compare=FilingCompareService(filing_text_store, fundamentals, config.sec_identity),
        idea_store=idea_store,
        ideas=IdeaService(idea_store, market_service),
        positioning_store=positioning_store,
        positioning=PositioningService(positioning_store),
        drawing_store=drawing_store,
        drawings=DrawingService(drawing_store),
        accounts=AccountService(broker) if ibkr else None,
    )
