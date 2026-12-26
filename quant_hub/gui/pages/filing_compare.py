"""Filing compare (FC): what a company's 10-K or 10-Q changed against the one
before it (D196).

``data/filing_compare.py`` has the comparison and what it can't see, and
``services/filing_compare.py`` which reports are compared, through
``FilingCompareService``.

- **The company:** a ticker or CIK, and one of its reports, the newest
  first. "Show" reads the store with no network. "Fetch from SEC" gets the
  filing index and the reports still missing, up to five documents, with
  progress and "Stop" (``StepChain``).
- **The changes:** a row for each paragraph added, dropped or reworded, with
  the words that changed and how it starts. By the most words changed, or as
  filed.
- **The change itself,** below the list: the newer paragraph with its new words underlined,
  beside the older one with its dropped words struck through. The two stand
  side by side where there's room (``SIDE_BY_SIDE``), one above the other
  where there isn't. "In context" adds the paragraphs around it. "Open on
  SEC.gov" opens the report, at the section when its contents table links to
  it.
- **The sections:** each with how many paragraphs changed, or what became of
  it. One that wasn't found comes first, in the warning color, so a gap can't
  pass for "no change". Picking one narrows the list, and says what the
  counts don't.
- **Counted, not listed:** the figures that moved outside the accounts, by
  how far, and every sentence left out of the list, by why. Picking a row
  shows its sentences.

Threading: reading and comparing is one TaskRunner job (a second or two for a
long 10-K), with a token, and each step of a fetch is another. The rest is
in memory, on the GUI thread.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
from html import escape

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QBoxLayout,
    QHBoxLayout,
    QStackedWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from quant_hub.data.filing_compare import (
    ADDED,
    DROPPED,
    FIGURES,
    MINOR,
    MOVED,
    RECUT,
    REPEATED,
    REWORDED,
    SEEN,
    Change,
    Passage,
    Run,
    SectionRow,
)
from quant_hub.data.filing_sections import (
    ABSENT,
    CONTENTS,
    IN_NOTES,
    NOT_FOUND,
    POINTS,
    ROW,
    RUNNING,
    group_of,
)
from quant_hub.data.filings import Filing
from quant_hub.gui.components import (
    Card,
    CardGrid,
    DataTable,
    ElidedLabel,
    EmptyState,
    Field,
    Note,
    PageHeader,
    SegmentedControl,
    SelectField,
    button,
    label,
    set_role,
)
from quant_hub.gui.pages.base import ScrollPage, saved_grid
from quant_hub.gui.step_chain import StepChain
from quant_hub.gui.theme import (
    PALETTE,
    SIDE_PANEL_WIDTH,
    SPACE_L,
    SPACE_M,
    SPACE_S,
    SPACE_XS,
    reading_style,
)
from quant_hub.services.filing_compare import (
    Compared,
    FilingCompareService,
    Reports,
    fatal,
    name_of,
)
from quant_hub.storage.state_store import ViewStateStore
from quant_hub.tasks import TaskRunner

_logger = logging.getLogger(__name__)

_STATE_KEY = "filing_compare"
_INNER = SIDE_PANEL_WIDTH - 2 * SPACE_L - 6
_NOTE_WIDTH = SIDE_PANEL_WIDTH - 2 * SPACE_L
_ROW = 28
_SECTION_WIDTH = 190             # a note's name can be a sentence: it elides
SIDE_BY_SIDE = 760               # the reading pane's width from which the two texts sit so
AROUND = 3                       # paragraphs shown on each side "In context"
RECENT = 24                      # reports offered: six years of them
MOST, AS_FILED = "Most changed", "As filed"
COLUMNS = [("Change", "left"), ("Section", "left"), ("Words", "left"), ("Starts", "left")]
SECTION_COLUMNS = [("Section", "left"), ("Changed", "right")]
COUNT_COLUMNS = [("Sentences", "left"), ("", "right")]
ALL_SECTIONS = "All sections"
INKS = {ADDED: PALETTE.good, DROPPED: PALETTE.critical, REWORDED: PALETTE.series_light}
#: A section with no changed paragraph: its state in a word or two.
STATES = {NOT_FOUND: "not found", ABSENT: "not in it", IN_NOTES: "in the notes",
          POINTS: "a pointer"}
FIGURES_MOVED = "Figures that moved, outside the accounts"
#: What's counted, in the order shown.
COUNTS = ((FIGURES, "Only figures or dates changed"), (SEEN, "In another earlier report"),
          (MOVED, "Moved to another section"), (RECUT, "Cut or joined differently"),
          (MINOR, "Only small words changed"), (REPEATED, "Said more or less often"))
NO_COMPANY = ("No company yet", "Enter a ticker or CIK on the right.")
READING = "Pick a change above to read it beside the text it replaced."


def words_text(p: Passage) -> str:
    """"+35 −12": the words a paragraph added and dropped."""
    return " ".join(t for t in (f"+{p.added:,}" if p.added else "",
                                f"−{p.dropped:,}" if p.dropped else "") if t) or "small words"


def runs_html(runs: Iterable[Run], mark: str) -> str:
    """A paragraph as HTML, its marked runs in the style ``mark``."""
    return " ".join(f'<span class="{mark}">{escape(r.text)}</span>' if r.marked
                    else escape(r.text) for r in runs)


class _Reading(QWidget):
    """Two texts with a caption each: side by side where there's room, else
    one above the other. The second hides when there's nothing in it."""

    def __init__(self) -> None:
        super().__init__()
        self._layout = QBoxLayout(QBoxLayout.TopToBottom, self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(SPACE_L)
        self._panes: list[tuple[QWidget, QWidget, QTextBrowser]] = []
        for _ in range(2):
            pane = QWidget()
            column = QVBoxLayout(pane)
            column.setContentsMargins(0, 0, 0, 0)
            column.setSpacing(SPACE_XS)
            caption = label("", "fieldCaption")
            view = QTextBrowser()
            set_role(view, "reading")
            view.setOpenLinks(False)
            view.document().setDefaultStyleSheet(reading_style())
            view.document().setDocumentMargin(0)
            view.setMinimumHeight(4 * _ROW)
            column.addWidget(caption)
            column.addWidget(view, 1)
            self._layout.addWidget(pane, 1)
            self._panes.append((pane, caption, view))

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt override)
        super().resizeEvent(event)
        self._layout.setDirection(QBoxLayout.LeftToRight if self.width() >= SIDE_BY_SIDE
                                  else QBoxLayout.TopToBottom)

    @property
    def side_by_side(self) -> bool:
        return self._layout.direction() == QBoxLayout.LeftToRight

    def show_texts(self, *texts: tuple[str, str]) -> None:
        """One or two (caption, HTML)."""
        for i, (pane, caption, view) in enumerate(self._panes):
            title, html = texts[i] if i < len(texts) else ("", "")
            caption.setText(title)
            view.setHtml(html)
            pane.setVisible(bool(html))

    def text(self, pane: int) -> str:
        """Public for tests: what a pane shows, or "" when it's hidden."""
        return self._panes[pane][2].toPlainText()

    def html(self, pane: int) -> str:
        return self._panes[pane][2].toHtml()


class FilingComparePage(ScrollPage):
    def __init__(self, service: FilingCompareService, tasks: TaskRunner,
                 state_store: ViewStateStore) -> None:
        super().__init__()
        self._service = service
        self._tasks = tasks
        self._state_store = state_store
        self._open_url: Callable[[str], object] = lambda url: QDesktopServices.openUrl(QUrl(url))
        saved = state_store.load(_STATE_KEY)
        self._reports: Reports | None = None
        self._found: Compared | None = None
        self._asked = ""                       # the ticker or CIK the reports are for
        self._picked = ""                      # the report picked; "": the newest
        self._choices: dict[str, str] = {}     # what the list of reports says -> its accession
        self._section = ""                     # the section the list is narrowed to
        self._rows: list[Passage] = []         # the list's, in its order
        self._section_rows: list[SectionRow] = []
        self._counted: list[tuple[str, list[Change]]] = []
        self._token = 0
        self._shown_once = False
        self._chain = StepChain(tasks, fatal, self)
        self._chain.progress.connect(self._header_text)
        self._chain.finished.connect(self._on_fetched)

        self._header = PageHeader(
            "Filing compare", "FC: what a 10-K or 10-Q added, dropped and reworded against "
                              "the one before it")
        self.body.addWidget(self._header)
        grid = CardGrid()
        grid.add_column([("changes", self._build_changes(saved), 22)], x=0, w=9)
        grid.add_column([("company", self._build_company(saved), None),
                         ("sections", self._build_sections(), None),
                         ("counted", self._build_counted(), None)],
                        x=9, w=3, min_width=SIDE_PANEL_WIDTH)
        self._grid = saved_grid(grid, state_store, f"{_STATE_KEY}.cards")
        self.body.addWidget(grid, 1)

    # ------------------------------------------------------------- building
    def _build_changes(self, saved: dict) -> Card:
        self._changes_card = Card("Changes", "")
        order = saved.get("order")
        self._order = order if order in (MOST, AS_FILED) else MOST
        control = SegmentedControl((MOST, AS_FILED), self._order)
        control.changed.connect(self.set_order)
        self._changes_card.add_action(control)
        self._stack = QStackedWidget()
        self._table = DataTable(COLUMNS, stretch=3, row_height=_ROW, focusable=True)
        self._table.fix_column(1, _SECTION_WIDTH)
        self._table.selection_changed.connect(self._read_row)
        self._empty = EmptyState("mdi6.file-compare", *NO_COMPANY)
        self._stack.addWidget(self._table)
        self._stack.addWidget(self._empty)
        self._stack.setCurrentWidget(self._empty)
        self._stack.setMinimumHeight(8 * _ROW + 40)
        self._changes_card.body.addWidget(self._stack, 1)
        # The change shares the list's card: in one of its own, a narrow
        # window's grid would put the side column between the two.
        row = QHBoxLayout()
        row.setSpacing(SPACE_S)
        self._reading_title = ElidedLabel(READING, "cardSubtitle")
        row.addWidget(self._reading_title, 1)
        self._context = button("In context", "segment", on_click=self._reread)
        self._context.setToolTip("The paragraphs around it, in its own report")
        self._context.setCheckable(True)
        self._context.setChecked(bool(saved.get("context")))
        row.addWidget(self._context)
        row.addWidget(button("Open on SEC.gov", icon_name="ph.arrow-square-out",
                             on_click=self.open_report))
        self._changes_card.body.addLayout(row)
        self._reading = _Reading()
        self._changes_card.body.addWidget(self._reading, 1)
        self._reading.show_texts()
        return self._changes_card

    def _build_company(self, saved: dict) -> Card:
        card = Card("Company", "Its reports, as stored")
        self._identifier = Field("Ticker or CIK", saved.get("identifier", ""), _INNER,
                                 placeholder="e.g. MSFT", uppercase=True)
        self._identifier.committed.connect(self.show)
        card.body.addWidget(self._identifier)
        self._report = SelectField("Report", ["The newest"], None, _INNER)
        self._report.select.current_changed.connect(self._pick_report)
        card.body.addWidget(self._report)
        row = QHBoxLayout()
        row.setSpacing(SPACE_M)
        row.addWidget(button("Show", "primary", "ph.magnifying-glass", on_click=self.show), 1)
        self._fetch_button = button("Fetch from SEC", icon_name="ph.cloud-arrow-down",
                                    on_click=self.fetch)
        self._fetch_button.setToolTip("The filing index, then up to five reports that aren't "
                                      "stored: about ten seconds")
        row.addWidget(self._fetch_button, 1)
        card.body.addLayout(row)
        self._stop_button = button("Stop", icon_name="ph.stop", on_click=self._chain.stop)
        card.body.addWidget(self._stop_button)                 # attach before hiding
        self._stop_button.setVisible(False)
        self._identity_note = Note("ph.info", "info", width=_NOTE_WIDTH)
        self._identity_note.set_text(
            'Fetching reports needs your SEC identity: add [sec] identity = "Your Name '
            'you@example.com" to settings.toml and restart. Stored reports show without it.')
        card.body.addWidget(self._identity_note)
        self._identity_note.setVisible(not self._service.has_identity)
        self._note = Note("ph.warning", "info", width=_NOTE_WIDTH)
        card.body.addWidget(self._note)
        self._note.setVisible(False)
        self._amended = Note("ph.info", "info", width=_NOTE_WIDTH, reading=True)
        card.body.addWidget(self._amended)
        self._amended.setVisible(False)
        return card

    def _build_sections(self) -> Card:
        self._sections_card = Card("Sections", "Paragraphs changed in each; click one to "
                                               "narrow the list")
        self._sections = DataTable(SECTION_COLUMNS, stretch=0, row_height=_ROW)
        self._sections.selection_changed.connect(self._section_clicked)
        self._sections.setMinimumHeight(13 * _ROW + 36)
        self._sections_card.body.addWidget(self._sections)
        self._says = Note("ph.info", "info", width=_NOTE_WIDTH, reading=True)
        self._sections_card.body.addWidget(self._says)
        self._says.setVisible(False)
        return self._sections_card

    def _build_counted(self) -> Card:
        card = Card("Counted, not listed", "Click one to read its sentences")
        self._counts = DataTable(COUNT_COLUMNS, stretch=0, row_height=_ROW)
        self._counts.selection_changed.connect(self._count_clicked)
        self._counts.setMinimumHeight((len(COUNTS) + 1) * _ROW + 36)
        card.body.addWidget(self._counts)
        return card

    # ---------------------------------------------------------- lifecycle
    def on_show(self) -> None:
        if not self._shown_once:
            self._shown_once = True
            if self._identifier.text() and self._reports is None:
                self.show()

    def on_hide(self) -> None:
        self._state_store.save(_STATE_KEY, {
            "identifier": self._identifier.text(), "order": self._order,
            "context": self._context.isChecked()})

    @property
    def found(self) -> Compared | None:
        return self._found

    @property
    def fetching(self) -> bool:
        return self._chain.running

    @property
    def rows(self) -> list[Passage]:
        """The changed paragraphs the list shows, in its order."""
        return list(self._rows)

    @property
    def reading(self) -> _Reading:
        """Public for tests."""
        return self._reading

    # --------------------------------------------------------------- show
    def show_ticker(self, ticker: str) -> None:
        """Public: ``ticker``'s newest report, from the store (Ctrl+K)."""
        self._identifier.set_text(ticker)
        self._picked = ""
        self.show()

    def compare_report(self, identifier: str, accession: str) -> None:
        """Public: one report of a company's, from the store (the Filings
        page's Compare button)."""
        self._identifier.set_text(identifier)
        self._asked, self._picked = identifier.strip().upper(), accession
        self.show()

    def show(self) -> None:
        """Public: compare the report picked, reading the store only."""
        self._show()

    def _show(self, problem: str = "") -> None:
        """``problem``: how the fetch before it failed, to say with the
        result."""
        try:
            identifier = self._identifier.required_text()
        except ValueError as exc:
            self._header.set_status(str(exc), error=True)
            return
        self._shown_once = True
        if identifier != self._asked:                # another company: its newest report
            self._asked, self._picked = identifier, ""
        self._token += 1
        token, picked = self._token, self._picked
        self._header.set_status(f"Reading {identifier}…")

        def read() -> tuple[Reports, Compared | None, Exception | None]:
            reports = self._service.reports(identifier)
            try:
                return reports, self._service.compare(identifier, accession=picked), None
            except ValueError as exc:                # the list of reports still shows
                return reports, None, exc
        self._tasks.submit(read, on_done=lambda result: self._on_done(token, problem, *result),
                           on_error=lambda exc: self._on_failed(token, problem or str(exc)))

    def _on_done(self, token: int, problem: str, reports: Reports, found: Compared | None,
                 missing: Exception | None) -> None:
        if token != self._token:
            return   # superseded by a later lookup
        self._reports, self._found = reports, found
        self._fill_reports(reports)
        if found is None:
            self._clear(problem or str(missing))
            return
        result = found.result
        self._header.set_status(
            f"{reports.company}: {name_of(found.new)} against {name_of(found.old)} · "
            f"{result.share:.0%} of its text is new or reworded · fetched "
            f"{found.fetched_at:%Y-%m-%d %H:%M}")
        notes = [note for note in (problem, reports.note) if note]
        if found.missing:
            notes.append(f"The {' and the '.join(found.missing)} "
                         f"{'is' if len(found.missing) == 1 else 'are'}n't stored, so more may "
                         "show as new than is. Fetch from SEC gets what can be read.")
        self._note.set_text(" ".join(notes))
        self._note.setVisible(bool(notes))
        self._amended.set_text("; ".join(f"Amended by a {f.form} filed {f.filed}"
                                         for f in found.amendments)
                               + ". Amendments aren't compared.")
        self._amended.setVisible(bool(found.amendments))
        self._section = ""
        self._render_sections(result.sections)
        self._render_counted()
        self._render_changes()

    def _on_failed(self, token: int, why: str) -> None:
        if token != self._token:
            return
        self._reports = self._found = None
        self._choices = {}
        self._report.select.set_items(["The newest"])
        self._clear(why)

    def _clear(self, why: str) -> None:
        """Nothing to compare: say why, and drop the last comparison."""
        self._rows, self._section_rows, self._counted, self._section = [], [], [], ""
        for table in (self._table, self._sections, self._counts):
            table.set_rows([])
        for note in (self._note, self._amended, self._says):
            note.setVisible(False)
        self._changes_card.set_subtitle("")
        self._read_nothing()
        self._empty.set_text("Nothing to compare yet", why)
        self._stack.setCurrentWidget(self._empty)
        self._header.set_status(why, error=True)
        _logger.warning("filing compare: %s", why)

    def _fill_reports(self, reports: Reports) -> None:
        offered = list(reports.filings[:RECENT])
        picked = next((f for f in reports.filings if f.accession == self._picked), None)
        if picked is not None and picked not in offered:
            offered.append(picked)
        self._choices = {f"{name_of(f)}, filed {f.filed}": f.accession for f in offered}
        chosen = picked or offered[0]
        self._report.select.set_items(list(self._choices),
                                      f"{name_of(chosen)}, filed {chosen.filed}")

    def _pick_report(self, choice: str) -> None:
        if choice in self._choices:
            self._picked = self._choices[choice]
            self.show()

    # -------------------------------------------------------------- fetch
    def fetch(self) -> None:
        """Public: fetch what the report picked needs, or the newest 10-K and
        10-Q when it's one of those, then show it."""
        try:
            identifier = self._identifier.required_text()
        except ValueError as exc:
            self._header.set_status(str(exc), error=True)
            return
        if identifier != self._asked:
            self._asked, self._picked, self._reports = identifier, "", None
        older = "" if self._is_newest(self._picked) else self._picked
        if self._chain.start(lambda: self._service.plan(identifier, older),
                             f"Fetching {identifier}"):
            self._fetch_button.setEnabled(False)
            self._stop_button.setVisible(True)

    def _is_newest(self, accession: str) -> bool:
        """Whether it's the newest of its form, which a plain fetch gets."""
        seen: set[str] = set()
        for f in self._reports.filings if self._reports else ():
            if f.accession == accession:
                return f.form not in seen
            seen.add(f.form)
        return not accession

    def _header_text(self, text: str) -> None:
        self._header.set_status(text)

    def _on_fetched(self, message: str, error: bool) -> None:
        self._fetch_button.setEnabled(True)
        self._stop_button.setVisible(False)
        self._header.set_status(message, error=error)
        # A report that couldn't be fetched or read leaves the others to compare.
        if self._identifier.text() == self._asked:
            self._show(message if error else "")

    # ------------------------------------------------------------- render
    def set_order(self, order: str) -> None:
        """Public: ``MOST`` changed first, or ``AS_FILED``."""
        self._order = order
        self._render_changes()

    def set_section(self, section: str) -> None:
        """Public: narrow the list to one section, or "" for all."""
        self._section = section
        self._render_changes()

    def _render_sections(self, sections: Iterable[SectionRow]) -> None:
        self._section_rows = list(sections)
        total = sum(r.changed for r in self._section_rows)
        rows, tips = [[ALL_SECTIONS, f"{total:,}"]], [["", ""]]
        for r in self._section_rows:
            ink = PALETTE.warning if r.state == NOT_FOUND else None
            count = f"{r.changed:,}" if r.changed else STATES.get(r.state, "none")
            if r.changed and r.state == NOT_FOUND:
                count = f"{STATES[NOT_FOUND]}, {count}"
            rows.append([(r.name, ink) if ink else r.name,
                         (count, ink or (None if r.changed else PALETTE.muted))])
            tip = f"{r.added:,} added, {r.dropped:,} dropped, {r.reworded:,} reworded. {r.says}"
            tips.append([tip.strip()] * 2)
        self._sections.set_rows(rows, tips)

    def _section_clicked(self, row: int) -> None:
        if row >= 0:
            self.set_section("" if row == 0 else self._section_rows[row - 1].key)

    def _render_counted(self) -> None:
        result = self._found.result
        self._counted = [(FIGURES_MOVED, [f.change for f in result.figures])]
        self._counted += [(name, list(result.quiet[kind])) for kind, name in COUNTS]
        self._counts.set_rows([[name, (f"{len(changes):,}", None if changes else PALETTE.muted)]
                               for name, changes in self._counted])

    def _render_changes(self) -> None:
        if self._found is None:
            return
        result = self._found.result
        listed = result.passages if self._order == MOST else result.as_filed()
        self._rows = [p for p in listed if self._section in ("", group_of(p.section))]
        row = next((r for r in self._section_rows if r.key == self._section), None)
        self._says.set_text(row.says if row else "")
        self._says.setVisible(bool(row and row.says))
        self._read_nothing()
        where = f" in {row.name}" if row else ""
        self._changes_card.set_subtitle(
            f"{len(self._rows):,} paragraph{'' if len(self._rows) == 1 else 's'}{where}, "
            + ("most words changed first" if self._order == MOST else "in the report's order"))
        if not self._rows:
            self._empty.set_text(f"No paragraph changed{where}",
                                 "Sentences where only a figure or a date changed are under "
                                 "Counted, not listed.")
            self._stack.setCurrentWidget(self._empty)
            return
        rows, tips = [], []
        for p in self._rows:
            also = f" · also in {', '.join(p.also)}" if p.also else ""
            rows.append([(p.kind.capitalize(), INKS[p.kind]), p.name,
                         (words_text(p), PALETTE.text_secondary), p.starts])
            tips.append(["", p.name + also, f"{p.added:,} words added, {p.dropped:,} dropped", ""])
        self._table.set_rows(rows, tips)
        self._table.scrollToTop()
        self._stack.setCurrentWidget(self._table)
        self._table.selectRow(0)

    # -------------------------------------------------------- the reading pane
    def _read_nothing(self) -> None:
        self._reading_title.set_full_text(READING)
        self._reading.show_texts()

    def _reread(self) -> None:
        self._read_row(self._table.selected_row())

    def _read_row(self, row: int) -> None:
        if self._found is None or not 0 <= row < len(self._rows):
            return
        if self._counts.selected_row() >= 0:
            self._counts.clearSelection()
        p, found = self._rows[row], self._found
        self._reading_title.set_full_text(
            f"{p.kind.capitalize()} in {', '.join((p.name, *p.also))} · {words_text(p)}")
        texts = []
        for filing, runs, mark, own in ((found.new, p.new, "new", not p.in_old),
                                        (found.old, p.old, "gone", p.in_old)):
            if runs:
                html = f"<p>{runs_html(runs, mark)}</p>"
                texts.append((name_of(filing), self._around(p, html) if own else html))
        self._reading.show_texts(*texts)

    def _around(self, p: Passage, html: str) -> str:
        """The paragraph, with those around it in its own report when "In
        context" is on."""
        if not self._context.isChecked():
            return html
        parts = (self._found.result.old if p.in_old else self._found.result.new).parts

        def near(indexes: Iterable[int]) -> list[str]:
            texts: list[str] = []
            for i in indexes:
                if parts[i].section not in (CONTENTS, RUNNING) and parts[i].kind != ROW:
                    texts.append(f'<p class="aside">{escape(parts[i].text)}</p>')
                if len(texts) == AROUND:
                    break
            return texts
        before = near(range(p.at - 1, -1, -1))
        return "".join([*reversed(before), html, *near(range(p.until + 1, len(parts)))])

    def _count_clicked(self, row: int) -> None:
        """The sentences behind a count, the newer beside the older."""
        if self._found is None or not 0 <= row < len(self._counted):
            return
        self._table.clearSelection()
        name, changes = self._counted[row]
        self._reading_title.set_full_text(
            f"{name}: {len(changes):,} sentence{'' if len(changes) == 1 else 's'}")
        self._reading.show_texts(("Counted, not listed", "".join(map(_sentence_html, changes))
                                  or '<p class="aside">None.</p>'))

    def open_report(self) -> None:
        """Public: the report on SEC.gov, at the selected change's section
        when its contents table links to it."""
        if self._found is None:
            self._header.set_status("Show a company first.", error=True)
            return
        row = self._table.selected_row()
        p = self._rows[row] if 0 <= row < len(self._rows) else None
        filing: Filing = self._found.old if p is not None and p.in_old else self._found.new
        section = group_of(p.section) if p is not None else self._section
        self._open_url(self._found.url(filing, section))


def _sentence_html(change: Change) -> str:
    where = f"{change.name}, in the {change.seen_in}" if change.seen_in else change.name
    was = (f'<br><span class="aside">Was: {escape(change.was)}</span>'
           if change.was and change.kind != SEEN else "")
    return f'<p><span class="caption">{escape(where)}</span><br>{escape(change.text)}{was}</p>'
