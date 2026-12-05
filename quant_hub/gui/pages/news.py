"""News (N, also CN and NH; S5 + N, D149): Massive's news about a company or
the Markets watchlist, from the store (the design is ``data/news.py``).

- **The companies:** tickers entered, or the Markets watchlist. "Show"
  reads the store with no network. "Fetch" asks Massive for what's new
  (90 days on a first fetch), "Fetch 2 years" for the plan's whole reach,
  as steps (``StepChain``) with progress and "Stop".
- **Filters:** the window (7, 30 or 90 days, or two years); articles about
  the company (Massive lists it first) or every one mentioning it;
  publishers; words, each at the start of a word in the title, description
  or keywords; the last day shown.
- **The table,** newest first: the date and time in New York with the
  session, the ticker, the publisher, the headline, and Massive's label
  for the ticker, tinted. A double-click opens the article in the browser.
- **The reader:** the selected article's description, keywords, and each
  ticker's label with Massive's reasoning: Massive's sentiment, not a
  voice.
- **Not stored:** what each ticker's fetches haven't covered.

Threading: each read is one TaskRunner job with a token; the fetch is the
chain's. Nothing fetches at launch.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date

from PySide6.QtCore import QUrl
from PySide6.QtGui import QAction, QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QHeaderView, QMenu, QStackedWidget

from quant_hub.data.company_events import session
from quant_hub.data.news import (
    NEGATIVE,
    POSITIVE,
    SENTIMENT_NOTE,
    SOURCE_NOTE,
    Article,
    new_york_day,
    tagged,
)
from quant_hub.gui.components import (
    Card,
    CardGrid,
    DataTable,
    EmptyState,
    Field,
    Note,
    PageHeader,
    SelectField,
    button,
    label,
)
from quant_hub.gui.pages.base import ScrollPage, saved_grid
from quant_hub.gui.step_chain import StepChain
from quant_hub.gui.theme import PALETTE, SIDE_PANEL_WIDTH, SPACE_L, SPACE_M
from quant_hub.services.news import (
    ENTERED,
    REACH_DAYS,
    WATCHLIST,
    WINDOW_DAYS,
    NewsService,
    NewsView,
    fatal,
)
from quant_hub.storage.state_store import ViewStateStore
from quant_hub.tasks import TaskRunner

_logger = logging.getLogger(__name__)

_STATE_KEY = "news"
_INNER = SIDE_PANEL_WIDTH - 2 * SPACE_L - 6
_HALF = (_INNER - SPACE_M) // 2
_NOTE_WIDTH = SIDE_PANEL_WIDTH - 2 * SPACE_L
_ROW = 28
ENTERED_TEXT, WATCHLIST_TEXT = "Tickers entered", "Markets watchlist"
SCOPES = {ENTERED_TEXT: ENTERED, WATCHLIST_TEXT: WATCHLIST}
WINDOWS = {("2 years" if d == REACH_DAYS else f"{d} days"): d for d in WINDOW_DAYS}
ABOUT_TEXT, MENTIONS_TEXT = "About it", "Mentions it"
COLUMNS = [("Date", "left"), ("Time", "left"), ("Ticker", "left"), ("Publisher", "left"),
           ("Headline", "left"), ("Massive", "left")]
LABEL_INK = {POSITIVE: PALETTE.good, NEGATIVE: PALETTE.critical}
#: The session, short, for the table (the reader and the hover say it whole).
SHORT_SESSION = {"before the open": "pre-open", "during the session": "in session",
                 "after the close": "after close", "market closed": "closed"}
_PUBLISHER_WIDTH = 150
ABOUT = (f"{SOURCE_NOTE} \"About it\": Massive lists the ticker first; titles name the "
         "company in about 60% of those against 6% of the rest. Times are the publishers', "
         "in New York, with the session that saw them. Labels are " + SENTIMENT_NOTE + ".")


def label_cell(text: str):
    """Massive's label, tinted when it leans."""
    ink = LABEL_INK.get(text)
    return (text, ink) if ink else (text or "—", PALETTE.muted)


class NewsPage(ScrollPage):
    def __init__(self, service: NewsService, tasks: TaskRunner, state_store: ViewStateStore,
                 spacing_scale: float = 1.0) -> None:
        super().__init__()
        self._service = service
        self._tasks = tasks
        self._state_store = state_store
        self._open_url: Callable[[str], object] = lambda url: QDesktopServices.openUrl(QUrl(url))
        saved = state_store.load(_STATE_KEY)
        self._view: NewsView | None = None
        self._token = 0
        self._shown_once = False
        chosen = saved.get("publishers")
        self._excluded: set[str] = set(chosen) if isinstance(chosen, list) else set()
        self._chain = StepChain(tasks, fatal, self, spacing_scale)
        self._chain.progress.connect(self._progress_text)
        self._chain.finished.connect(self._on_finished)

        self._header = PageHeader("News", "N: Massive's news about a company or the watchlist, "
                                          "stored")
        self.body.addWidget(self._header)
        grid = CardGrid()
        grid.add_column([("articles", self._build_articles(), 22),
                         ("reader", self._build_reader(), None)], x=0, w=9)
        grid.add_column([("companies", self._build_companies(saved), None),
                         ("stored", self._build_stored(), None),
                         ("about", self._build_about(), None)],
                        x=9, w=3, min_width=SIDE_PANEL_WIDTH)
        self._grid = saved_grid(grid, state_store, f"{_STATE_KEY}.cards")
        self.body.addWidget(grid, 1)

    # ------------------------------------------------------------- building
    def _build_articles(self) -> Card:
        self._table_card = Card("Articles", "")
        self._publisher_button = button("Every publisher", icon_name="ph.funnel")
        self._publisher_menu = QMenu(self._publisher_button)
        self._publisher_button.setMenu(self._publisher_menu)
        self._table_card.add_action(self._publisher_button)
        self._table_card.add_action(button("Open article", icon_name="ph.arrow-square-out",
                                           on_click=self.open_selected))
        self._stack = QStackedWidget()
        self._table = DataTable(COLUMNS, stretch=4, row_height=_ROW)
        self._table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        self._table.fix_column(3, _PUBLISHER_WIDTH)     # long names cut, whole on hover
        self._table.cellDoubleClicked.connect(lambda row, _col: self.open_row(row))
        self._table.selection_changed.connect(self._show_reader)
        self._empty = EmptyState("ph.newspaper", "No tickers yet",
                                 "Enter tickers on the right, or pick the Markets watchlist.")
        self._stack.addWidget(self._table)
        self._stack.addWidget(self._empty)
        self._stack.setCurrentWidget(self._empty)
        self._stack.setMinimumHeight(16 * _ROW + 40)
        self._table_card.body.addWidget(self._stack, 1)
        return self._table_card

    def _build_reader(self) -> Card:
        self._reader_card = Card("Reader", SENTIMENT_NOTE)
        self._reader_title = label("Select an article.", "rowTitle", wrap=True)
        self._reader_meta = label("", "muted", wrap=True)
        self._reader_text = label("", "secondary", wrap=True)
        self._reader_keywords = label("", "muted", wrap=True)
        self._reader_labels = label("", "secondary", wrap=True)
        for widget in (self._reader_title, self._reader_meta, self._reader_text,
                       self._reader_keywords, self._reader_labels):
            self._reader_card.body.addWidget(widget)
        return self._reader_card

    def _build_companies(self, saved: dict) -> Card:
        card = Card("Tickers", "From the store; Fetch adds what's new")
        scope, window, about = saved.get("scope"), saved.get("window"), saved.get("about")
        self._scope = SelectField("Show", list(SCOPES), scope if scope in SCOPES
                                  else ENTERED_TEXT, _INNER)
        self._scope.select.current_changed.connect(lambda _v: self._scope_changed())
        card.body.addWidget(self._scope)
        self._tickers = Field("Tickers", saved.get("tickers", ""), _INNER,
                              placeholder="e.g. MSFT AAPL", uppercase=True)
        self._tickers.committed.connect(self.show)
        card.body.addWidget(self._tickers)
        row = QHBoxLayout()
        row.setSpacing(SPACE_M)
        row.addWidget(button("Show", "primary", "ph.magnifying-glass", on_click=self.show), 1)
        self._fetch_button = button("Fetch", icon_name="ph.cloud-arrow-down",
                                    on_click=lambda: self.fetch(False))
        self._fetch_button.setToolTip("What's new since the last fetch; 90 days on a first")
        row.addWidget(self._fetch_button, 1)
        card.body.addLayout(row)
        more = QHBoxLayout()
        more.setSpacing(SPACE_M)
        self._reach_button = button("Fetch 2 years", icon_name="ph.clock-counter-clockwise",
                                    on_click=lambda: self.fetch(True))
        self._reach_button.setToolTip("Back to the free plan's two years: for MSFT about 12 "
                                      "pages, 2.5 minutes")
        self._stop_button = button("Stop", icon_name="ph.stop", on_click=self._chain.stop)
        self._stop_button.setEnabled(False)
        more.addWidget(self._reach_button, 1)
        more.addWidget(self._stop_button, 1)
        card.body.addLayout(more)
        filters = QHBoxLayout()
        filters.setSpacing(SPACE_M)
        self._window = SelectField("Window", list(WINDOWS), window if window in WINDOWS
                                   else "7 days", _HALF)
        self._about = SelectField("Articles", [ABOUT_TEXT, MENTIONS_TEXT],
                                  about if about in (ABOUT_TEXT, MENTIONS_TEXT) else ABOUT_TEXT,
                                  _HALF)
        for select in (self._window, self._about):
            select.select.current_changed.connect(lambda _v: self._reload())
            filters.addWidget(select)
        filters.addStretch(1)
        card.body.addLayout(filters)
        self._words = Field("Words", saved.get("words", ""), _INNER,
                            placeholder="each must appear, e.g. cloud AI")
        self._words.committed.connect(self._reload)
        card.body.addWidget(self._words)
        self._until = Field("Up to (YYYY-MM-DD)", "", _INNER, placeholder="today")
        self._until.committed.connect(self._reload)
        card.body.addWidget(self._until)
        self._key_note = Note("ph.info", "info", width=_NOTE_WIDTH)
        self._key_note.set_text('Fetching needs [massive] key = "…" in settings.toml (a free '
                                "key from massive.com), then a restart. What's stored shows "
                                "without it.")
        card.body.addWidget(self._key_note)                   # attach before showing
        self._key_note.setVisible(not self._service.has_key)
        self._progress = Note("ph.info", "info", width=_NOTE_WIDTH)
        card.body.addWidget(self._progress)
        self._progress.setVisible(False)
        self._scope_changed(reload=False)
        return card

    def _build_stored(self) -> Card:
        card = Card("Not stored", "What each ticker's fetches haven't covered")
        self._stored_note = Note("ph.info", "info", width=_NOTE_WIDTH, reading=True)
        self._stored_text = "Show reads the store; what's missing is named here."
        self._stored_note.set_text(self._stored_text)
        card.body.addWidget(self._stored_note)
        return card

    def _build_about(self) -> Card:
        card = Card("The source", "")
        note = Note("ph.info", "info", width=_NOTE_WIDTH, reading=True)
        note.set_text(ABOUT)
        card.body.addWidget(note)
        return card

    def _fill_publishers(self, publishers: tuple[str, ...]) -> None:
        menu = self._publisher_menu
        menu.clear()
        menu.addAction("Every publisher", lambda: self.set_excluded(()))
        menu.addSeparator()
        for name in publishers:
            action = QAction(name or "(unnamed)", menu)
            action.setCheckable(True)
            action.setChecked(name not in self._excluded)
            action.toggled.connect(lambda on, n=name: self._toggle_publisher(n, on))
            menu.addAction(action)
        hidden = sum(1 for p in publishers if p in self._excluded)
        self._publisher_button.setText("Every publisher" if not hidden else
                                       f"{len(publishers) - hidden} of {len(publishers)} "
                                       "publishers")

    # ---------------------------------------------------------- lifecycle
    def on_show(self) -> None:
        if not self._shown_once:
            self._shown_once = True
            if self._watchlist() or self._tickers.text():
                self.show()

    def on_hide(self) -> None:
        self._state_store.save(_STATE_KEY, {
            "tickers": self._tickers.text(), "scope": self._scope.current(),
            "window": self._window.current(), "about": self._about.current(),
            "words": self._words.text(), "publishers": sorted(self._excluded)})

    @property
    def view(self) -> NewsView | None:
        return self._view

    @property
    def fetching(self) -> bool:
        return self._chain.running

    def table_rows(self) -> list[list[str]]:
        """Public for tests: the table's text."""
        return [[self._table.item(r, c).text() for c in range(len(COLUMNS))]
                for r in range(self._table.rowCount())]

    def reader_text(self) -> str:
        """Public for tests: the reader's text."""
        return "\n".join(w.text() for w in (self._reader_title, self._reader_meta,
                                            self._reader_text, self._reader_keywords,
                                            self._reader_labels) if w.text())

    def stored_text(self) -> str:
        return self._stored_text

    # --------------------------------------------------------------- show
    def _watchlist(self) -> bool:
        return SCOPES[self._scope.current()] == WATCHLIST

    def _scope_changed(self, reload: bool = True) -> None:
        self._tickers.setEnabled(not self._watchlist())
        if reload:
            self._reload()

    def _reload(self) -> None:
        if self._view is not None or self._watchlist():
            self.show()

    def show_ticker(self, ticker: str) -> None:
        """Public: show ``ticker``'s news from the store (other pages' shortcuts)."""
        self._scope.select.set_current(ENTERED_TEXT)
        self._tickers.set_text(ticker)
        self.show()

    def show(self) -> None:
        """Public: the news from the store."""
        names = self._tickers.text().split()
        scope = SCOPES[self._scope.current()]
        if not names and scope == ENTERED:
            self._header.set_status("Enter a ticker, or pick the Markets watchlist.",
                                    error=True)
            return
        try:
            text = self._until.text().strip()
            until = date.fromisoformat(text) if text else None
        except ValueError:
            self._header.set_status("Up to: a date as YYYY-MM-DD, or blank for today.",
                                    error=True)
            return
        days = WINDOWS[self._window.current()]
        about = self._about.current() == ABOUT_TEXT
        words = self._words.text()
        excluded = set(self._excluded)
        self._token += 1
        token = self._token
        self._header.set_status("Reading the store…")

        def read() -> NewsView:
            return self._service.load(names, days, about, None, words, until, scope, excluded)
        self._tasks.submit(read, on_done=lambda view: self._on_done(token, view),
                           on_error=lambda exc: self._on_failed(token, exc))

    def fetch(self, two_years: bool = False) -> None:
        """Public: fetch what's new, or the plan's two years (Review C)."""
        names = self._tickers.text().split()
        scope = SCOPES[self._scope.current()]
        if self._chain.start(lambda: self._service.plan(names, two_years, scope),
                             "Fetching news"):
            self._set_buttons()

    def _on_finished(self, message: str, error: bool) -> None:
        self._set_buttons()
        self._progress_text(message)
        if error:
            self._header.set_status(message, error=True)
        if self._tickers.text() or self._watchlist():
            self.show()

    def _set_buttons(self) -> None:
        for b in (self._fetch_button, self._reach_button):
            b.setEnabled(not self._chain.running)
        self._stop_button.setEnabled(self._chain.running)

    def _progress_text(self, text: str) -> None:
        self._progress.set_text(text)
        self._progress.setVisible(True)

    def _on_failed(self, token: int, exc: Exception) -> None:
        if token != self._token:
            return
        _logger.warning("news: %s", exc)
        self._header.set_status(str(exc), error=True)

    def _on_done(self, token: int, view: NewsView) -> None:
        if token != self._token:
            return
        self._view = view
        scope = ("The Markets watchlist: " if view.scope == WATCHLIST else "") + \
            ", ".join(view.tickers[:6]) + (f" and {len(view.tickers) - 6} more"
                                           if len(view.tickers) > 6 else "")
        self._header.set_status(f"{scope} · {len(view.articles):,} articles from the store")
        self._fill_publishers(view.publishers)
        self._render_table()
        lines = list(view.gaps) + [f"{n}: not a ticker, skipped" for n in view.skipped]
        self._stored_text = ("\n".join(lines) if lines else
                             "Every ticker's fetches cover the window.")
        self._stored_note.set_text(self._stored_text)

    def _render_table(self) -> None:
        view = self._view
        if view is None:
            return
        if not view.articles:
            self._table.set_rows([])
            self._empty.set_text("No articles in the window",
                                 "Fetch adds what's new (see Not stored), or widen the window.")
            self._stack.setCurrentWidget(self._empty)
            self._table_card.set_subtitle("")
            self._show_reader(-1)
            return
        rows, tips = [], []
        for a in view.articles:
            found = session(a.published)
            tickers = tagged(a, view.tickers, view.about_only)
            first = tickers[0] if tickers else ""
            rows.append([f"{found.at:%Y-%m-%d %a}" if found else "",
                         f"{found.at:%H:%M} {SHORT_SESSION.get(found.label, found.label)}"
                         if found else "",
                         " ".join(tickers), a.publisher, a.title, label_cell(a.label(first))])
            reasoning = a.insight(first).reasoning if a.insight(first) else ""
            tips.append(["", f"{found.at:%H:%M} New York, {found.label}" if found else "",
                         " ".join(a.tickers),
                         a.publisher + (f" · {a.byline}" if a.byline else ""),
                         f"{a.title} · double-click to open the article",
                         f"Massive's reasoning: {reasoning}" if reasoning else ""])
        self._table.set_rows(rows, tips)
        self._table.scrollToTop()
        self._stack.setCurrentWidget(self._table)
        days = (view.until - view.since).days
        first, last = new_york_day(view.since), new_york_day(view.until)
        self._table_card.set_subtitle(
            f"{first:%b} {first.day}, {first.year} to {last:%b} {last.day}, {last.year} "
            f"({days} days) · {len(view.articles):,} "
            f"articles {'about' if view.about_only else 'mentioning'} "
            f"{'them' if len(view.tickers) > 1 else view.tickers[0]}")
        self._table.selectRow(0)
        self._show_reader(0)

    def _show_reader(self, row: int) -> None:
        article = self._article(row)
        if article is None:
            self._reader_title.setText("Select an article.")
            for widget in (self._reader_meta, self._reader_text, self._reader_keywords,
                           self._reader_labels):
                widget.setText("")
            return
        found = session(article.published)
        when = f"{found.at:%a %b} {found.at.day}, {found.at:%Y %H:%M} New York, {found.label}" \
            if found else ""
        by = f" · {article.byline}" if article.byline else ""
        self._reader_title.setText(article.title)
        self._reader_meta.setText(f"{article.publisher}{by} · {when}")
        self._reader_text.setText(article.description or "(no description)")
        self._reader_keywords.setText(("Keywords: " + ", ".join(article.keywords))
                                      if article.keywords else "")
        lines = [f"{i.ticker}: {i.sentiment or '—'}" + (f". {i.reasoning}" if i.reasoning else "")
                 for i in article.insights]
        self._reader_labels.setText("Massive's labels\n" + "\n".join(lines) if lines else "")

    def _article(self, row: int) -> Article | None:
        if self._view is None or not 0 <= row < len(self._view.articles):
            return None
        return self._view.articles[row]

    # ------------------------------------------------------------ filters
    def set_excluded(self, publishers) -> None:
        """Public: leave these publishers out."""
        self._excluded = set(publishers)
        self.show()

    def _toggle_publisher(self, name: str, on: bool) -> None:
        if on:
            self._excluded.discard(name)
        else:
            self._excluded.add(name)
        self.show()

    # -------------------------------------------------------------- open
    def open_row(self, row: int) -> None:
        """Public: the article in the browser."""
        article = self._article(row)
        if article is not None:
            self._open_url(article.url)

    def open_selected(self) -> None:
        self.open_row(self._table.selected_row())
