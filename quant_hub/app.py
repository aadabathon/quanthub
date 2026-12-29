"""Composition root: the GUI on top of the shared core.

``core.build_core`` wires everything below the GUI; this module builds the
window and its pages on it. Together they are the only code that knows
about all layers at once — every other class receives its dependencies
through its constructor, which is the entire dependency-injection story.
``quant-hub`` (the desktop shortcut) and ``python -m quant_hub`` run
``main``.
"""

from __future__ import annotations

import logging
import sys
from datetime import date

from PySide6.QtWidgets import QApplication

import quant_hub.gui  # noqa: F401  (pins qtpy to PySide6 before qtawesome loads)
from quant_hub import __version__
from quant_hub.config import AppConfig
from quant_hub.core import Core, build_core
from quant_hub.extensions import (
    extend_desk,
    merge_book,
    merge_commands,
    merge_pages,
    page_guides,
    shut_down,
)
from quant_hub.gui.app_icon import APP_USER_MODEL_ID, app_icon
from quant_hub.gui.main_window import MainWindow, PageSections
from quant_hub.gui.pages.alerts import AlertsPage
from quant_hub.gui.pages.chart import ChartPage
from quant_hub.gui.pages.company_events import EventsPage
from quant_hub.gui.pages.dashboard import DashboardPage
from quant_hub.gui.pages.data import DataPage
from quant_hub.gui.pages.description import DescriptionPage
from quant_hub.gui.pages.desk import DeskPage
from quant_hub.gui.pages.dividends import DividendsPage
from quant_hub.gui.pages.earnings import EarningsPage
from quant_hub.gui.pages.earnings_matrix import EarningsMatrixPage
from quant_hub.gui.pages.filing_compare import FilingComparePage
from quant_hub.gui.pages.filings import FilingsPage
from quant_hub.gui.pages.financials import FinancialsPage
from quant_hub.gui.pages.garch_lab import GARCHLabPage
from quant_hub.gui.pages.heatmap import HeatmapPage
from quant_hub.gui.pages.hedge_lab import HedgeLabPage
from quant_hub.gui.pages.holders import HoldersPage
from quant_hub.gui.pages.insiders import InsidersPage
from quant_hub.gui.pages.ipos import IposPage
from quant_hub.gui.pages.kalman_lab import KalmanLabPage
from quant_hub.gui.pages.markets import MarketsPage
from quant_hub.gui.pages.markov_lab import MarkovLabPage
from quant_hub.gui.pages.movers import MoversPage
from quant_hub.gui.pages.news import NewsPage
from quant_hub.gui.pages.options_lab import OptionsLabPage
from quant_hub.gui.pages.overlay import OverlayPage
from quant_hub.gui.pages.portfolio import PortfolioPage
from quant_hub.gui.pages.prices import PricesPage
from quant_hub.gui.pages.ratio import RatioPage
from quant_hub.gui.pages.regression import RegressionPage
from quant_hub.gui.pages.research import ResearchPage
from quant_hub.gui.pages.returns import ReturnHistogramPage
from quant_hub.gui.pages.screener import ScreenerPage
from quant_hub.gui.pages.short_interest import ShortInterestPage
from quant_hub.gui.pages.simulator import SimulatorPage
from quant_hub.gui.pages.trades import TradesPage
from quant_hub.gui.pages.valuation import ValuationPage
from quant_hub.gui.pages.volatility_lab import VolatilityLabPage
from quant_hub.gui.pages.whatif import WhatIfPage
from quant_hub.gui.pages.world import WorldPage
from quant_hub.gui.theme import apply_theme
from quant_hub.services.book import BookSource, Grader
from quant_hub.services.chart_marks import ChartMarksService
from quant_hub.services.company_events import CompanyEventsService
from quant_hub.services.description import DescriptionService
from quant_hub.services.earnings_matrix import EarningsMatrixService
from quant_hub.services.heatmap import HeatmapService
from quant_hub.services.overlay import OverlayService
from quant_hub.services.ratio import RatioService
from quant_hub.services.regression import RegressionService
from quant_hub.services.said import about
from quant_hub.services.whatif import WhatIfService

_logger = logging.getLogger(__name__)

def _sections(core: Core, book: BookSource | None = None,
              grader: Grader | None = None) -> PageSections:
    """Quant Hub's pages. ``book`` and ``grader`` are an extension's, when
    one supplies them (D89); What-if and the Hedge Lab read ``core.book``
    otherwise, and What-if grades nothing."""
    book = book if book is not None else core.book
    dashboard = ("Dashboard", "ph.house", lambda shell: DashboardPage(
        shell, core.workstation, core.file_import, core.tasks, core.state_store, core.config))
    desk = ("Desk", "ph.users-three", lambda _shell: DeskPage(
        core.desk, [s for s in core.market_service.source_names if s != "synthetic"],
        core.market_service.default_source(), core.tasks, core.state_store))
    alerts = ("Alerts", "ph.bell", lambda _shell: AlertsPage(
        core.alerts, core.notifier, lambda: next(iter(core.desk.runs(1)), None), core.tasks,
        core.state_store, core.bus.publish))
    markets = ("Markets", "ph.chart-bar", lambda shell: MarketsPage(
        shell, core.market_service, core.workstation, core.tasks, core.state_store))
    movers = ("Movers", "ph.chart-line-up", lambda shell: MoversPage(
        shell, core.market_summary, core.tasks, core.state_store))
    ipo = ("IPO", "ph.rocket-launch", lambda shell: IposPage(
        shell, core.extras, core.tasks, core.state_store))
    heatmap = ("Heatmap", "ph.squares-four", lambda shell: HeatmapPage(
        shell, HeatmapService(core.fund_holdings, core.market_summary, core.market_store,
                              watchlist=lambda: core.state_store.load("markets").get("symbols")
                              or [], mapper=core.cusip_map),
        core.tasks, core.state_store))
    screener = ("Screener", "ph.funnel", lambda shell: ScreenerPage(
        shell, core.screener, core.tasks, core.state_store))
    world = ("World", "ph.globe-hemisphere-west", lambda shell: WorldPage(
        shell, core.world, core.tasks, core.state_store))
    chart = ("Chart", "mdi6.chart-waterfall", lambda shell: ChartPage(
        shell, core.workstation, core.tasks, core.state_store,
        watchlist=lambda: core.state_store.load("markets").get("symbols") or [],
        marks=ChartMarksService(core.activity, core.alerts, core.fundamentals, core.corporate,
                                core.market_store, core.earnings),
        drawings=core.drawings))
    prices = ("Prices", "ph.table", lambda shell: PricesPage(
        shell, core.workstation, core.tasks, core.state_store))
    returns = ("Return histogram", "mdi6.chart-histogram", lambda _shell: ReturnHistogramPage(
        core.workstation, core.tasks, core.state_store))
    regression = ("Regression", "mdi6.chart-scatter-plot", lambda _shell: RegressionPage(
        RegressionService(core.workstation, core.external_data, core.market_service),
        [s for s in core.market_service.source_names if s not in ("synthetic", "file")],
        core.market_service.default_source(), core.tasks, core.state_store))
    ratio = ("Ratio", "mdi6.scale-balance", lambda shell: RatioPage(
        shell, RatioService(RegressionService(core.workstation, core.external_data,
                                              core.market_service)),
        core.tasks, core.state_store))
    overlay = ("Overlay", "mdi6.chart-multiline", lambda _shell: OverlayPage(
        OverlayService(RegressionService(core.workstation, core.external_data,
                                         core.market_service)),
        core.tasks, core.state_store))
    garch = ("GARCH Lab", "ph.activity", lambda _shell: GARCHLabPage(
        core.market_service, core.tasks, core.state_store))
    simulator = ("Simulator", "ph.trend-up", lambda _shell: SimulatorPage(
        core.tasks, core.config, core.state_store))
    options = ("Options Lab", "ph.calculator", lambda _shell: OptionsLabPage(
        core.market_service, core.chains, core.tasks, core.state_store))
    vol_lab = ("Volatility Lab", "mdi6.sigma", lambda _shell: VolatilityLabPage(
        core.market_service, core.chains, core.tasks, core.state_store))
    kalman = ("Kalman Lab", "ph.sliders-horizontal", lambda _shell: KalmanLabPage(
        core.market_service, core.tasks, core.state_store))
    markov = ("Markov Lab", "ph.share-network", lambda _shell: MarkovLabPage(
        core.market_service, core.tasks, core.state_store))
    portfolio = ("Portfolio", "ph.chart-pie-slice", lambda _shell: PortfolioPage(
        core.portfolio, core.market_service, core.tasks, core.state_store, core.accounts,
        core.activity))
    trades = ("Trades", "ph.receipt", lambda _shell: TradesPage(
        core.activity, core.market_service, core.tasks, core.state_store))
    valuation = ("Valuation", "ph.scales", lambda _shell: ValuationPage(
        core.valuation, core.portfolio, core.tasks, core.state_store))
    description = ("Description", "ph.identification-card", lambda shell: DescriptionPage(
        shell, DescriptionService(core.fundamentals, core.corporate, core.workstation,
                                  RegressionService(core.workstation, core.external_data,
                                                    core.market_service), core.insiders,
                                  core.extras, lambda ticker: about(
                                      ticker, core.alerts.board(ended=True),
                                      core.desk.decisions(), date.today())),
        core.tasks, core.state_store))
    financials = ("Financials", "ph.files", lambda _shell: FinancialsPage(
        core.fundamentals, core.tasks, core.state_store))
    filings = ("Filings", "ph.folder-open", lambda shell: FilingsPage(
        core.fundamentals, core.tasks, core.state_store,
        compare=lambda company, accession: shell.navigate(
            "Filing compare").compare_report(company, accession)))
    filing_compare = ("Filing compare", "mdi6.file-compare", lambda _shell: FilingComparePage(
        core.filing_compare, core.tasks, core.state_store))
    dividends = ("Dividends", "ph.money", lambda _shell: DividendsPage(
        core.corporate, core.tasks, core.state_store))
    short_interest = ("Short interest", "ph.trend-down", lambda _shell: ShortInterestPage(
        core.corporate, core.tasks, core.state_store, core.extras))
    insiders = ("Insiders", "ph.users-three", lambda _shell: InsidersPage(
        core.insiders, core.workstation, core.tasks, core.state_store))
    holders = ("Holders", "ph.bank", lambda _shell: HoldersPage(
        core.holders, core.tasks, core.state_store))
    events = ("Events", "ph.calendar", lambda shell: EventsPage(
        shell, CompanyEventsService(core.fundamentals, core.corporate, core.insiders,
                                    core.market_store, watchlist=lambda: core.state_store.load(
                                        "markets").get("symbols") or [], news=core.news),
        core.tasks, core.state_store))
    news = ("News", "ph.newspaper", lambda _shell: NewsPage(core.news, core.tasks,
                                                           core.state_store))
    earnings = ("Earnings matrix", "ph.grid-four", lambda _shell: EarningsMatrixPage(
        EarningsMatrixService(core.fundamentals, core.workstation), core.tasks,
        core.state_store))
    releases = ("Earnings", "ph.chart-bar", lambda _shell: EarningsPage(
        core.earnings, core.tasks, core.state_store))
    data = ("Data", "ph.database", lambda shell: DataPage(
        shell, core.external_data, core.fund_holdings, core.chains, core.chain_collector,
        core.workstation, core.tasks, core.state_store))
    whatif = ("What-if", "ph.git-diff", lambda _shell: WhatIfPage(
        WhatIfService(core.portfolio, book, core.state_store, core.external_data, grader),
        core.tasks, core.state_store))
    hedge_lab = ("Hedge Lab", "ph.umbrella", lambda _shell: HedgeLabPage(
        core.hedge, book, core.tasks, core.state_store))
    research = ("Research", "ph.file-text", lambda _shell: ResearchPage(
        core.research, core.market_service, core.tasks, core.state_store))
    return [
        (None, [dashboard, desk, alerts, markets, movers, ipo, heatmap, screener, world, chart, prices, returns, regression, ratio, overlay, data, portfolio, trades, whatif, hedge_lab,
                valuation, description, financials, earnings, releases, filings, filing_compare, dividends,
                short_interest, insiders, holders, events, news,
                simulator, options]),
        ("Research", [garch, vol_lab, kalman, markov, research]),
    ]


#: Terminal mnemonics Ctrl+K also finds a page by (Godel's command names).
PAGE_ALIASES = {"G": "Chart", "GP": "Chart", "HP": "Prices", "HCP": "Prices",
                "HRH": "Return histogram", "HRA": "Regression", "BETA": "Regression", "GR": "Ratio", "HMS": "Overlay",
                "FA": "Financials", "EM": "Earnings matrix",
                "CF": "Filings", "FC": "Filing compare", "DVD": "Dividends", "SI": "Short interest",
                "DES": "Description", "MOST": "Movers", "HMAP": "Heatmap",
                "IMAP": "Heatmap", "EQS": "Screener", "WEI": "World", "GLCO": "World",
                "INS": "Insiders", "HDS": "Holders", "EVT": "Events",
                "N": "News", "CN": "News", "NH": "News", "ER": "Earnings",
                "ERN": "Earnings", "AL": "Alerts"}


def create_app(config: AppConfig | None = None,
               argv: list[str] | None = None) -> tuple[QApplication, MainWindow]:
    """Build and wire the application without entering the event loop
    (smoke tests and screenshot scripts drive it from here)."""
    app = QApplication.instance() or QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName("Quant Hub")
    app.setWindowIcon(app_icon())
    apply_theme(app)
    core = build_core(config)
    # Installed extensions add their pages, commands and desk voices, and may
    # supply today's book and a grader (D86, D87, D89, D2e). One that fails
    # is logged and skipped: an extension never stops the app. Their voices
    # join the desk here, before any take can run on the worker.
    extensions, problems = extend_desk(core)
    book, grader, refused = merge_book(extensions)
    own = _sections(core, book, grader)
    sections, placement = merge_pages(own, extensions)
    commands, taken = merge_commands(extensions)
    for problem in [*problems, *refused, *placement, *taken]:
        _logger.warning("extension %s", problem)
    for extension in extensions:
        _logger.info("extension %s: %d page(s), %d command(s), %d voice(s)", extension.name,
                     len(extension.pages), len(extension.commands), len(extension.voices))

    # Extensions' pages' own entries in the guide (H3, D169).
    window = MainWindow(core, sections, PAGE_ALIASES, commands, page_guides(own, extensions))
    # Qt recreates an already-visible native window when its first
    # WebEngine widget is attached. Prepare that page while still hidden
    # so the window uses the right graphics surface from its first frame.
    # This does not call on_show: no chain fetch or fit starts at launch.
    window.prepare_page("Volatility Lab")
    window.status.set_store_state("Local store ready", ok=True)
    # Only the height is fixed. The minimum width comes from the pages: each
    # asks for its content's width (base.ScrollPage), so none clips.
    window.setMinimumHeight(700)
    # Where the window was last time, or the default size on the main screen.
    if not window.restore_geometry():
        window.apply_default_size(app.primaryScreen())

    def on_quit() -> None:
        # One-shot: QApplication is a process singleton, so a later
        # create_app (smoke tests) must not re-run this core's shutdown.
        app.aboutToQuit.disconnect(on_quit)
        _logger.info("shutting down")
        try:
            window.shutdown()
        except Exception:
            _logger.exception("error saving page state at shutdown")
        core.shutdown()
        # After the worker has stopped, so no job is using what they close.
        shut_down(extensions)

    app.aboutToQuit.connect(on_quit)
    _logger.info("Quant Hub v%s ready — %s", __version__,
                 "IBKR disconnected" if core.config.ibkr_enabled else "IBKR off in settings")
    return app, window


def main() -> None:
    if sys.platform == "win32":
        # Before any window exists: see APP_USER_MODEL_ID.
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
    app, window = create_app()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
