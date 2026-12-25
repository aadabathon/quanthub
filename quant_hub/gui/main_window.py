"""The application shell: sidebar, top bar, the page workspace, log drawer,
status bar — and THE PUMP.

Threading (D1/D9): one task-worker thread, one event bus, and a single
GUI-thread ``QTimer`` that drains both every 16 ms (one 60 Hz frame), so
background results land within a frame. Draining empty queues costs
microseconds, so the short interval is free.

Pages live in docks (``workspace.py``, D55). The layout and the window's
size and place are saved in the view-state store at shutdown and restored
at launch; Ctrl+K's "Reset layout" goes back to the default, docks and
cards, and "Reset this page's cards" does the active page's cards only.

The user guide is the window's own dock, "Guide" (``guide_viewer.py``,
D166): a panel of the workspace, beside the active page. F1 and the top
bar's "?" open the active page's entry, at its "Shows nothing?" when the
page is empty (D168). Ctrl+K's "Guide" opens the start page, "Guide:
<page>" each page's entry, and "Guide: the first run", "Guide: what feeds
what" and "Guide: the commands" those files. Without the clone's
``docs/guide/`` they open the guide on GitHub instead. An extension's page
may name its own entry, a Markdown file it ships (``PageSpec.guide``, H3,
D169): F1 and its "Guide: <page>" open that file.

The sidebar's Alerts row counts the alerts that are met or not checked, and
the status bar says so (D190): read from the store at launch and every ten
minutes after, since the daily run is another process. Nothing is fetched.

F1 works across the app: in the main window and in a floating page (an
application shortcut), but not behind a modal dialog, which Qt keeps it
from.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QByteArray, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence, QScreen, QShortcut
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QMainWindow,
    QVBoxLayout,
    QWidget,
)

from quant_hub import guide
from quant_hub.broker.base import ConnectionEvent, ConnectionState
from quant_hub.config import default_settings_path
from quant_hub.core import Core
from quant_hub.data.archive import archive_name
from quant_hub.data.types import PriceBasis
from quant_hub.events import AlertCount
from quant_hub.gui.command_search import FETCH_LISTS
from quant_hub.gui.components import CardGrid, is_empty
from quant_hub.gui.guide_viewer import GuideViewer
from quant_hub.gui.name_pages import FETCH_HOLDINGS, NamePages
from quant_hub.gui.pages.base import Commands, Page, Shell
from quant_hub.gui.sidebar import Sidebar
from quant_hub.gui.status_bar import LogDrawer, StatusBar
from quant_hub.gui.step_chain import StepChain
from quant_hub.gui.top_bar import TopBar
from quant_hub.gui.workspace import Workspace
from quant_hub.services.alerts import counts
from quant_hub.services.cusip_map import fatal as cusip_map_fatal
from quant_hub.services.export import Exported
from quant_hub.services.export import export_everything as export_archive
from quant_hub.services.names import StoredNames

_logger = logging.getLogger(__name__)

INDEX_HISTORY = ("SPX", "VIX")                 # HEDGE U2's index and its vol
INDEX_HISTORY_FROM = datetime(1980, 1, 2)      # before both start: IBKR's depth decides

PUMP_INTERVAL_MS = 16
ALERTS_INTERVAL_MS = 10 * 60 * 1000
LAYOUT_KEY = "workspace"
# Pages that can't float (D55): none. Floating the Volatility Lab and docking
# it back keeps its 3D surface drawing and doesn't recreate the main window
# (tests/test_gui_smoke.py checks it in a fresh process).
FIXED_PAGES: frozenset[str] = frozenset()
GUIDE_ICON = "ph.book-open"                    # the guide dock's title bar

PageFactory = Callable[[Shell], Page]
PageSections = list[tuple[str | None, list[tuple[str, str, PageFactory]]]]
"""[(section title or None, [(page name, icon name, factory), ...]), ...]"""


class MainWindow(QMainWindow):
    def __init__(self, core: Core, sections: PageSections,
                 aliases: dict[str, str] | None = None,
                 commands: Commands | None = None,
                 guides: Mapping[str, Path] | None = None) -> None:
        """``aliases``: extra Ctrl+K names for pages, alias -> page name
        (a terminal mnemonic such as "HRH"). ``commands``: Ctrl+K
        commands from installed extensions (D86, D87); one whose name the
        window already uses is skipped and logged. ``guides``: extensions'
        pages' own entries, title -> a Markdown file (H3, D169)."""
        super().__init__()
        self._core = core
        self.setWindowTitle("Quant Hub")
        self._factories = {name: factory for _, items in sections for name, _, factory in items}
        self._guides = {name: Path(file) for name, file in (guides or {}).items()
                        if name in self._factories}
        self._first = next(iter(self._factories))
        self._pages: dict[str, Page] = {}
        self._guide: GuideViewer | None = None   # built when its dock is first shown
        self._commands: dict[str, Commands] = {}
        # The browser, for the guide on GitHub when the clone's isn't here;
        # a test replaces it.
        self._open_url: Callable[[str], object] = lambda url: QDesktopServices.openUrl(QUrl(url))
        self._shell = Shell(navigate=self.show_page, publish_commands=self._publish_commands,
                            run=self._run_command)

        root = QWidget()
        root.setObjectName("appRoot")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        main = QHBoxLayout()
        main.setSpacing(0)
        outer.addLayout(main, 1)

        self._sidebar = Sidebar([(title, [(n, i) for n, i, _ in items]) for title, items in sections])
        self._sidebar.navigate.connect(self.show_page)
        main.addWidget(self._sidebar)

        column = QVBoxLayout()
        column.setSpacing(0)
        main.addLayout(column, 1)
        self._top = TopBar(core.broker, core.tasks, core.bus, core.config.ibkr_enabled)
        self._top.guide_requested.connect(self.guide_to_page)
        # Ctrl+K also finds names, and offers the pages that take each (D176).
        codes = {alias: name for alias, name in (aliases or {}).items()
                 if name in self._factories}
        self._name_pages = NamePages(self.show_page, lambda: self._workspace.active,
                                     self.fetch_fund_holdings, self._factories, codes)
        self._top.search.set_pages(list(self._factories), codes, self._name_pages)
        self._top.search.focused.connect(self.refresh_names)
        self._naming = False
        column.addWidget(self._top)
        icons = {name: icon_name for _, items in sections for name, icon_name, _ in items}
        icons[guide.TITLE] = GUIDE_ICON
        self._workspace = Workspace(icons, self._build_page, FIXED_PAGES,
                                    panels=frozenset({guide.TITLE}))
        self._workspace.active_changed.connect(self._on_active)
        column.addWidget(self._workspace, 1)
        self._drawer = LogDrawer(core.bus)
        self._drawer.setVisible(False)
        column.addWidget(self._drawer)

        self.status = StatusBar(core.bus, core.broker.state, core.config.ibkr_enabled)
        self.status.toggle_logs.connect(self._toggle_logs)
        outer.addWidget(self.status)

        shortcut = QShortcut(QKeySequence("Ctrl+K"), self)
        shortcut.activated.connect(self._focus_search)
        QShortcut(QKeySequence("F1"), self, self.guide_to_page, context=Qt.ApplicationShortcut)
        self._publish_commands("pages", {
            **{f"Go to {name}": (lambda n=name: self.show_page(n)) for name in self._factories},
            **{f"{alias}: go to {name}": (lambda a=alias, n=name: self.open_code(a, n))
               for alias, name in codes.items()},
            "Guide": self.open_guide,
            **{f"Guide: {name}": (lambda n=name: self.open_entry(n))
               for name in self._factories
               if guide.entry(name) is not None or name in self._guides},
            **{f"Guide: {title}": (lambda f=file: self.open_guide(f))
               for title, file in guide.FILES.items()},
            "Reset layout": self.reset_layout,
            "Reset this page's cards": self.reset_cards,
            "Fetch Ken French factors": self.fetch_french,
            "Fetch FRED series": self.fetch_fred,
            "Fetch economy data": self.fetch_economy,
            "Import Shiller CSV…": self.import_shiller,
            FETCH_HOLDINGS: self.fetch_fund_holdings,
            FETCH_LISTS: self.fetch_ticker_lists,
            "Collect today's chains": self.collect_chains,
            # The market summary (S3, D142): the Movers page runs the chain.
            **({"Fetch the market summary": lambda: self.show_page("Movers").fetch_latest(),
                "Backfill the market summary": lambda: self.show_page("Movers").backfill()}
               if "Movers" in self._factories else {}),
            # The SEC's figures for every company (EQSb, D181): the Screener runs them.
            **({"Fetch fundamentals": lambda: self.show_page("Screener").fetch_fundamentals(),
                "Fetch cash flows": lambda: self.show_page("Screener").fetch_cash_flows()}
               if "Screener" in self._factories else {}),
            "Export everything…": self.export_everything,
            **({"Sync index history from IBKR": self.sync_indices}
               if core.config.ibkr_enabled else {}),
        })
        # The window's own names win: an extension can add commands, never
        # replace one.
        own = self._commands["pages"]
        for name in sorted(set(commands or {}) & own.keys()):
            _logger.warning("an extension's command %r is already taken, so it's skipped", name)
        self._publish_commands("extensions", {name: run for name, run in (commands or {}).items()
                                              if name not in own})

        # "Fetch fund holdings…": the N-PORT, then its CUSIPs mapped (D170).
        self._fund_chain = StepChain(core.tasks, cusip_map_fatal, self)
        self._fund_chain.finished.connect(
            lambda message, error: (_logger.warning if error else _logger.info)("%s", message))

        # The daily chain snapshots start when TWS connects (D63).
        core.bus.subscribe(ConnectionEvent, self._on_connection)
        self._collecting = False

        core.bus.subscribe(AlertCount, lambda count: self._sidebar.set_count(
            "Alerts", count.met + count.not_checked, count.text))
        self._alerts_timer = QTimer(self)
        self._alerts_timer.timeout.connect(self.count_alerts)
        self._alerts_timer.start(ALERTS_INTERVAL_MS)

        self._pump_timer = QTimer(self)
        self._pump_timer.timeout.connect(self._pump)
        self._pump_timer.start(PUMP_INTERVAL_MS)
        self._saved_layout = core.state_store.load(LAYOUT_KEY)
        if not self._workspace.restore_layout(self._saved_layout):
            self.show_page(self._first)
        self.refresh_names()
        self.count_alerts()

    # -- navigation -----------------------------------------------------
    @property
    def _active(self) -> str | None:
        """The page last brought forward, focused, or picked from a tab."""
        return self._workspace.active

    def prepare_page(self, name: str) -> Page:
        """Build and attach a page without showing it or running on_show.

        The composition root prepares the WebEngine page before the native
        window is first shown (D40).
        """
        self._workspace.prepare(name)
        return self._pages[name]

    def show_page(self, name: str) -> Page:
        """Bring the named page forward (building it on first use; a closed
        page opens as a tab of the active one); returns it."""
        self._workspace.open_page(name)
        return self._pages[name]

    def open_code(self, code: str, name: str) -> Page:
        """Ctrl+K's "WEI: go to World": the page, on the part ``code`` names
        when it has several (``Page.show_code``)."""
        page = self.show_page(name)
        page.show_code(code)
        return page

    def open_guide(self, file: str = guide.START, anchor: str = "", note: str = "") -> None:
        """The user guide's ``file`` (from its folder) at ``anchor``,
        docked beside the active page (D166), with ``note`` above it.
        Without the clone's ``docs/guide/``, the same file on GitHub, in the
        browser, at the heading (a "Shows nothing?" line has no anchor
        there), and no note.

        The viewer loads before its dock is shown, so the dock's first
        paint is the file, and its scroll to the heading waits for the
        dock's width."""
        if guide.folder() is None and not Path(file).is_absolute():  # an extension's is here
            self._open_url(guide.guide_url(file, guide.heading(anchor)))
            return
        self._workspace.prepare(guide.TITLE)            # builds the viewer, still closed
        self._guide.open(file, anchor, note)
        self._workspace.open_page(guide.TITLE)

    def open_entry(self, name: str) -> None:
        """Ctrl+K's "Guide: <page>": the page's entry, at its heading."""
        found = self._entry(name)
        if found is None:
            self._no_entry(name)
        else:
            self.open_guide(found.file, found.anchor)

    def guide_to_page(self) -> None:
        """F1 and the "?": the active page's entry (D168).

        At its "Shows nothing?" when the page is empty (``components.
        is_empty``: an empty state, or a note that isn't only about reading
        the page), where each such message is quoted with what to do. Else
        at its heading. A page with no entry opens the start page with a
        note saying so."""
        name = self._workspace.active or self._first
        found = self._entry(name)
        if found is None:
            self._no_entry(name)
            return
        page = self._pages.get(name)
        empty = page is not None and is_empty(page)
        self.open_guide(found.file, guide.shows_nothing(found.anchor) if empty else found.anchor)

    def _entry(self, name: str) -> guide.Entry | None:
        """The page's entry: Quant Hub's (``guide.entry``), or the file its
        extension named, at the heading of the page's title (H3, D169).
        ``None`` for a page with neither, or whose file is missing, which
        is logged."""
        found = guide.entry(name)
        if found is not None or name not in self._guides:
            return found
        file = self._guides[name]
        if not file.is_file():
            _logger.warning("the guide: %s's entry, %s, isn't there", name, file)
            return None
        return guide.Entry(file.as_posix(), guide.slug(name))

    def _no_entry(self, name: str) -> None:
        """The start page, with a note: ``name`` has no entry here."""
        self.open_guide(note=f"{name} has no entry in Quant Hub's guide: the extension that "
                             "added it documents it.")

    def reset_layout(self) -> None:
        """The first page alone, the cards of every page opened so far back
        to the page's own layout (D56), and the window at its default size.
        A page not opened yet keeps its saved cards until it's reset."""
        self._workspace.reset(self._first)
        for page in self._pages.values():
            for grid in page.findChildren(CardGrid):
                grid.reset()
        self.apply_default_size(self.screen())

    def fetch_french(self) -> None:
        """Fetch Ken French's daily factor files now (D60), on the worker. The
        service logs each dataset's outcome, which the status bar shows."""
        self._core.tasks.submit(
            lambda: self._core.external_data.refresh_french(force=True),
            on_error=lambda exc: _logger.warning("Ken French fetch failed: %s", exc))

    def fetch_fred(self) -> None:
        """Fetch FRED's series now (D69), on the worker. Without [fred] key
        the error says how to set it; the service logs each series."""
        self._core.tasks.submit(
            lambda: self._core.external_data.refresh_fred(force=True),
            on_error=lambda exc: _logger.warning("FRED fetch failed: %s", exc))

    def fetch_economy(self) -> None:
        """Fetch Massive's economy data now (F1, D145), on the worker: five
        calls, about a minute at the free plan's spacing. Without [massive]
        key the error says how to set it; the service logs each endpoint."""
        self._core.tasks.submit(
            lambda: self._core.external_data.refresh_economy(force=True),
            on_error=lambda exc: _logger.warning("Economy data fetch failed: %s", exc))

    def sync_indices(self) -> None:
        """SPX's and VIX's daily history from IBKR, as deep as it serves
        (HEDGE U2, D69), one task each. The cached source stores the bars;
        the log says the first day IBKR served, which is the depth check."""
        for symbol in INDEX_HISTORY:
            self._core.tasks.submit(
                lambda s=symbol: self._sync_index(s),
                on_error=lambda exc, s=symbol: _logger.warning("%s history from IBKR failed: %s",
                                                              s, exc))

    def _sync_index(self, symbol: str) -> None:
        """Worker thread: one index's history, from ``INDEX_HISTORY_FROM``."""
        history = self._core.market_service.get_history(
            symbol, INDEX_HISTORY_FROM, datetime.now(), "ibkr", basis=PriceBasis.TRADED)
        frame = history.frame
        _logger.info("IBKR serves %s daily from %s to %s: %d bars, stored", symbol,
                     f"{frame.index[0]:%Y-%m-%d}", f"{frame.index[-1]:%Y-%m-%d}", len(frame))

    def import_shiller(self, path: str | None = None) -> None:
        """Import the CSV saved from Shiller's ie_data.xls (D61), on the worker.
        Asks for the file unless ``path`` is given; the service logs the result."""
        if path is None:
            path, _ = QFileDialog.getOpenFileName(
                self, "Import Shiller's data (the Data sheet saved as CSV)", "",
                "CSV files (*.csv)")
        if path:
            self._core.tasks.submit(
                lambda: self._core.external_data.import_shiller(path),
                on_error=lambda exc: _logger.warning("Shiller import failed: %s", exc))

    def fetch_fund_holdings(self, fund: str | None = None) -> None:
        """A fund's latest N-PORT holdings from the SEC (D62), then its
        holdings' CUSIPs mapped to tickers, so Holders covers its names
        (D170). Asks for the ticker unless ``fund`` is given. A chain of
        steps on the worker (``services/cusip_map.py``): OpenFIGI's batches
        wait 2.4 s apart on a GUI timer, so other pages' work goes ahead in
        between. The log says how it went."""
        if fund is None:
            fund, ok = QInputDialog.getText(self, "Fund holdings (SEC N-PORT)", "Fund ticker:")
            fund = fund if ok else ""
        fund = fund.strip().upper()
        if not fund:
            return
        under_way = self._fund_chain.verb
        if not self._fund_chain.start(lambda: self._core.cusip_map.fund_steps(fund),
                                      f"{fund}'s holdings"):
            _logger.warning("%s's holdings weren't fetched: %s are still being fetched. Ask "
                            "again when they're done", fund, under_way)

    def refresh_names(self) -> None:
        """The names Ctrl+K searches, read again on the worker if a list
        changed (D176): at launch, and each time the box gets the focus.
        The box searches the old ones meanwhile, or pages and commands only
        before the first."""
        if self._naming:
            return
        self._naming = True

        def done(names: StoredNames | None) -> None:
            self._naming = False
            if names is not None:
                self._top.search.set_names(names)

        def failed(exc: Exception) -> None:
            self._naming = False
            _logger.warning("Ctrl+K's names couldn't be read: %s", exc)
        self._core.tasks.submit(self._core.names.refresh, on_done=done, on_error=failed)

    def count_alerts(self) -> None:
        """Count the alerts that wait for you, on the worker, from the store
        (D190). The Alerts page in view reads itself again and announces the
        count, or it would go on showing what the daily run has changed."""
        if "Alerts" in self._workspace.shown():
            self._pages["Alerts"].show_again()
            return
        self._core.tasks.submit(
            self._core.alerts.board,
            on_done=lambda views: self._core.bus.publish(AlertCount(*counts(views))),
            on_error=lambda exc: _logger.warning("the alerts couldn't be read: %s", exc))

    def fetch_ticker_lists(self) -> None:
        """The SEC's company and fund ticker lists now, on the worker: two
        requests (D176). Without [sec] identity the log says how to set it."""
        def done(what: str) -> None:
            _logger.info("fetched %s", what)
            self.refresh_names()

        def failed(exc: Exception) -> None:
            _logger.warning("the ticker lists weren't fetched: %s", exc)
            self.refresh_names()                         # the first may have come
        self._core.tasks.submit(self._core.names.fetch_lists, on_done=done, on_error=failed)

    def export_everything(self, path: str | None = None) -> None:
        """Everything git doesn't hold, in one archive (D121), on the worker:
        the store through SQLite's online backup, so the app keeps running.
        Asks where unless ``path`` is given; the log says what was written."""
        if path is None:
            suggested = Path.home() / f"{archive_name(datetime.now())}.zip"
            path, _ = QFileDialog.getSaveFileName(self, "Export everything", str(suggested),
                                                  "Zip archives (*.zip)")
        if path:
            config = self._core.config
            self._core.tasks.submit(lambda: export_archive(default_settings_path(), config,
                                                           Path(path)),
                                    on_done=self._exported,
                                    on_error=lambda exc: _logger.warning("export failed: %s", exc))

    def _exported(self, done: Exported) -> None:
        m = done.manifest
        _logger.info("exported everything to %s: %d files, %d tables, %.1f MB; %d left out, "
                     "%d keys left out. It holds your data: keep it private", done.path,
                     len(m.files), len(m.tables), done.size / 1024 / 1024, len(m.left_out),
                     len(m.blanked))

    def _on_connection(self, event: ConnectionEvent) -> None:
        if event.state is ConnectionState.CONNECTED and self._core.chain_collector.watchlist:
            self.collect_chains()

    def collect_chains(self) -> None:
        """Snapshot the watchlist's chains that are due today (D63). One symbol
        per worker task, so a page opened meanwhile waits for one fetch, not all."""
        if self._collecting:
            return
        collector = self._core.chain_collector
        self._collecting = True

        def next_symbol(remaining: list[str]) -> None:
            if not remaining:
                self._collecting = False
                return
            _logger.info("daily chains: collecting %s (%d left after it)",
                         remaining[0], len(remaining) - 1)
            self._core.tasks.submit(lambda: collector.collect(remaining[0]),
                                    on_done=lambda _o: next_symbol(remaining[1:]),
                                    on_error=lambda _e: next_symbol(remaining[1:]))

        def stopped(exc: Exception) -> None:
            self._collecting = False
            _logger.warning("daily chains: %s", exc)
        self._core.tasks.submit(collector.due, on_done=lambda due: next_symbol(list(due)),
                                on_error=stopped)

    def reset_cards(self) -> None:
        """The active page's cards back to the page's own layout."""
        page = self._pages.get(self._workspace.active or "")
        for grid in page.findChildren(CardGrid) if page is not None else ():
            grid.reset()

    def _build_page(self, name: str) -> Page:
        if name == guide.TITLE:
            self._guide = GuideViewer(guide.folder(), self._core.state_store)
            return self._guide
        page = self._factories[name](self._shell)
        self._pages[name] = page
        return page

    def _on_active(self, name: str) -> None:
        self._sidebar.set_active(name)
        self._top.set_page(name)

    # -- the window -----------------------------------------------------
    def restore_geometry(self) -> bool:
        """The saved size and place, if any. Qt moves a window saved on a
        screen that's gone back onto one that's there."""
        text = self._saved_layout.get("geometry")
        return isinstance(text, str) and self.restoreGeometry(
            QByteArray.fromBase64(text.encode("ascii")))

    def apply_default_size(self, screen: QScreen) -> None:
        """Most of the screen (a workstation), capped so very large monitors
        still get a window rather than a wall, and centered."""
        available = screen.availableGeometry()
        self.resize(min(1920, int(available.width() * 0.88)),
                    min(1240, int(available.height() * 0.88)))
        self.move(available.center() - self.rect().center())

    def shutdown(self) -> None:
        """Every visible page gets on_hide so it can persist state; then the
        layout and the window's geometry are saved."""
        self._pump_timer.stop()
        self._alerts_timer.stop()
        self._workspace.close_pages()
        layout = self._workspace.layout_state()
        layout["geometry"] = self.saveGeometry().toBase64().data().decode("ascii")
        self._core.state_store.save(LAYOUT_KEY, layout)

    # -- shell services -------------------------------------------------
    def _publish_commands(self, owner: str, commands: Commands) -> None:
        self._commands[owner] = commands
        merged: Commands = {}
        for group in self._commands.values():
            merged |= group
        # The "Chart …" commands, one a stored symbol, which a name's pages offer too.
        charts = self._commands.get("symbols", {})
        self._name_pages.charts = tuple(charts)
        self._top.search.set_commands(merged, charts)

    def _run_command(self, name: str) -> None:
        for group in self._commands.values():
            if name in group:
                group[name]()
                return
        raise KeyError(f"no command named {name!r}")

    def _focus_search(self) -> None:
        self._top.search.setFocus()
        self._top.search.selectAll()

    def _toggle_logs(self) -> None:
        is_open = not self._drawer.isVisible()
        self._drawer.setVisible(is_open)
        self.status.set_logs_open(is_open)

    def _pump(self) -> None:
        self._core.bus.dispatch_pending()
        self._core.tasks.process_results()
