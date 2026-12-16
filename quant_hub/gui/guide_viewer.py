"""The user guide, in a dock beside the page (H1, H2; D163, D166, D168).

The window owns the dock, titled "Guide" (``guide.TITLE``). It isn't one
of the app's pages: the workspace opens it as a panel, beside the active
page rather than tabbed with it, and saves it with the layout
(``workspace.py``). F1 and the "?" beside the search open the active
page's entry; Ctrl+K's "Guide" opens the start page, and "Guide: <page>"
each entry (``main_window.py``).

**What it shows.** One file of the clone's ``docs/guide/``, rendered by
Qt's own Markdown (``QTextBrowser.setMarkdown``, GitHub's dialect). Then:
- each heading gets the anchor GitHub gives it (``guide.anchors``), so a
  link written for GitHub lands on its heading here too;
- each entry's "Shows nothing?" line, the first paragraph after its
  heading that starts so, gets ``guide.shows_nothing(anchor)``, where F1
  opens on an empty page. GitHub has no such anchor; ``On GitHub`` and the
  saved state only ever name headings;
- ``theme.style_document`` styles the document from the palette and the
  spacing scale. The viewer has no colors or sizes of its own.

**Links.** Qt opens none (``setOpenLinks(False)``): left to Qt, a link to
a ``.py`` file would load the source into the viewer as text. Each click
comes here as the link the file wrote, and ``guide.route`` says where it
goes: a guide file opens here, at its heading; any other file in the
repository opens on GitHub, as a web address does, in the browser; and
anything else is logged and left.

**Back, Start and On GitHub.** Back, also Alt+Left, returns to the file
and the place in it before the last link or open. Start opens the start
page. On GitHub opens the same file in the browser, at the heading nearest
the top of the view.

**Threading.** The file is read and parsed on the GUI thread (D163): one
local file of at most 38 KB, parsed in a few milliseconds, with no service
and no network, so it's within hard rule 3. The TaskRunner's one worker
would make help wait behind a running fetch. The file is read again on
every open, so an edit to the guide shows at once.

**Scrolling to a heading.** Qt lays a long document out lazily, a part at
a time, so just after a load a heading far down has no place yet, and
``QTextBrowser.scrollToAnchor`` stops short of it. The viewer asks where
the last block is, which lays the whole file out, then scrolls to the
heading's block. It does that one event-loop turn after the open, once the
dock has its width: a dock that joins a tab group at the fit check is
resized after it's shown, and text laid out at the old width would put the
heading elsewhere. While the dock is hidden, the scroll waits for its show.

**A note.** An open may carry a note, shown above the file until the next
open: F1 on a page with no entry, an extension's, opens the start page
with one saying so.

**Its state.** On hide, the file and the heading in view are saved under
the view-state key ``guide``. A dock restored with the layout opens there.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterator
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import (
    QDesktopServices,
    QKeySequence,
    QShortcut,
    QTextBlock,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
)
from PySide6.QtWidgets import QHBoxLayout, QTextBrowser, QVBoxLayout, QWidget

from quant_hub import guide
from quant_hub.gui.components import ElidedLabel, Note, button, set_role
from quant_hub.gui.pages.base import Page
from quant_hub.gui.theme import GUIDE_WIDTH, SPACE_M, SPACE_S, SPACE_XS, style_document

_logger = logging.getLogger(__name__)

STATE_KEY = "guide"


class GuideViewer(Page):
    """One file of the guide at a time, with Back, Start and On GitHub.

    ``folder`` is the guide's folder (``guide.folder()``), or ``None`` when
    it isn't beside the install. ``store`` is the view-state store."""

    def __init__(self, folder: Path | None, store) -> None:
        super().__init__()
        self._folder = folder
        self._store = store
        self._file = ""                                  # shown now; "" before the first open
        self._headings: dict[str, int] = {}              # anchor -> its block's position
        self._parts: dict[str, int] = {}                 # each "Shows nothing?" likewise
        self._history: list[tuple[str, int]] = []        # (file, scroll) for Back
        self._pending: str | int | None = None           # a heading's anchor, or a scroll
        # The browser opens GitHub and the web, as News and Filings do; a
        # test replaces it.
        self._open_url: Callable[[str], object] = lambda url: QDesktopServices.openUrl(QUrl(url))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        bar = QHBoxLayout()
        bar.setContentsMargins(SPACE_M, SPACE_XS, SPACE_M, SPACE_XS)
        bar.setSpacing(SPACE_S)
        self.back_button = button("Back", "ghost", "ph.arrow-left", self.back)
        self.back_button.setToolTip("Back (Alt+Left)")
        self.start_button = button("Start", "ghost", "ph.house", self.start)
        self.start_button.setToolTip("The guide's start page")
        self.github_button = button("On GitHub", "ghost", "ph.github-logo", self.open_on_github)
        self.github_button.setToolTip("This file on GitHub, in the browser")
        self._where = ElidedLabel("", "muted")
        for widget in (self.back_button, self.start_button, self.github_button):
            bar.addWidget(widget)
        bar.addWidget(self._where, 1)
        layout.addLayout(bar)
        self._note_box = QWidget()
        notes = QVBoxLayout(self._note_box)
        notes.setContentsMargins(SPACE_M, 0, SPACE_M, SPACE_S)
        self.note = Note("ph.info", "info")
        notes.addWidget(self.note)
        self._note_box.hide()
        layout.addWidget(self._note_box)

        self.browser = QTextBrowser()
        set_role(self.browser, "guide")
        self.browser.setOpenLinks(False)                 # every link comes to follow()
        self.browser.setMinimumWidth(GUIDE_WIDTH)
        self.browser.anchorClicked.connect(lambda url: self.follow(url.toString()))
        layout.addWidget(self.browser, 1)
        QShortcut(QKeySequence("Alt+Left"), self, self.back,
                  context=Qt.WidgetWithChildrenShortcut)
        self._show_history()

    # -- what it shows --------------------------------------------------------
    @property
    def file(self) -> str:
        """The file shown, from the guide's folder; "" before the first open."""
        return self._file

    def open(self, file: str = guide.START, anchor: str = "", note: str = "") -> None:
        """Show the guide's ``file`` (from its folder) at ``anchor`` (a
        heading's, or an entry's "Shows nothing?"), or at its top, with
        ``note`` above it until the next open. What was shown goes on Back's
        list."""
        self._remember()
        self._load(file, note)
        self._scroll_later(anchor)

    def start(self) -> None:
        self.open(guide.START)

    def back(self) -> None:
        """Back to the file and the place before the last link or open."""
        if not self._history:
            return
        file, scroll = self._history.pop()
        self._show_history()
        self._load(file)
        self._scroll_later(scroll)

    def follow(self, link: str) -> None:
        """A click on ``link``, as the shown file wrote it (``guide.route``)."""
        target = guide.route(link, self._file or guide.START)
        if target.kind == "browser":
            self._open_url(target.url)
        elif target.kind == "guide" and target.file == self._file:
            self._remember()                             # a heading in this file: no reload
            self._scroll_later(target.anchor)
        elif target.kind == "guide":
            self.open(target.file, target.anchor)
        else:
            _logger.warning("the guide: %s links to %r, which goes nowhere", self._file, link)

    def open_on_github(self) -> None:
        """This file on GitHub, at the heading nearest the top of the view."""
        self._open_url(guide.guide_url(self._file or guide.START, self.heading_in_view()))

    def heading_in_view(self) -> str:
        """The anchor of the last heading at or above the top of the view,
        or "" at the file's top."""
        value = self.browser.verticalScrollBar().value()
        if value == 0:
            return ""
        document = self.browser.document()
        layout = document.documentLayout()
        above = ""
        for anchor, position in self._headings.items():  # in the file's order
            if layout.blockBoundingRect(document.findBlock(position)).top() > value + 1:
                break
            above = anchor
        return above

    # -- the page's life ------------------------------------------------------
    def on_show(self) -> None:
        """A dock restored with the layout opens where it was left. A
        waiting scroll runs now that the dock can be seen."""
        if not self._file:
            saved = self._store.load(STATE_KEY)
            file = saved.get("file")
            known = isinstance(file, str) and self._folder is not None and (
                self._folder / file).is_file()
            self._load(file if known else guide.START)
            anchor = saved.get("anchor")
            self._pending = anchor if known and isinstance(anchor, str) else ""
        if self._pending is not None:
            QTimer.singleShot(0, self, self._scroll_now)

    def on_hide(self) -> None:
        if self._file:
            self._store.save(STATE_KEY, {"file": self._file, "anchor": self.heading_in_view()})

    # -- inside ---------------------------------------------------------------
    def _remember(self) -> None:
        if self._file:
            self._history.append((self._file, self.browser.verticalScrollBar().value()))
            self._show_history()

    def _show_history(self) -> None:
        self.back_button.setEnabled(bool(self._history))

    def _load(self, file: str, note: str = "") -> None:
        """Read ``file`` from the guide's folder (again, every time), render
        it, name its headings and "Shows nothing?" lines and style it."""
        self._file = file
        self._where.set_full_text(file)
        self.note.set_text(note)
        self._note_box.setVisible(bool(note))
        if self._folder is None:
            text = ("The guide's files aren't beside this install: Quant Hub finds them in "
                    f"its clone's `{guide.FOLDER}/`. **On GitHub** opens them in the browser.")
        else:
            try:
                text = (self._folder / file).read_text(encoding="utf-8")
            except OSError as exc:
                _logger.warning("the guide: can't read %s: %s", file, exc)
                text = (f"`{guide.FOLDER}/{file}` can't be read here ({exc}). "
                        "**On GitHub** opens it in the browser.")
        self.browser.setMarkdown(text)
        document = self.browser.document()
        self._headings, self._parts = _name_places(document)
        style_document(document)

    def _scroll_later(self, where: str | int) -> None:
        """Scroll to a heading (an anchor, "" for the top) or a scroll
        value, one event-loop turn from now (module docstring)."""
        self._pending = where
        QTimer.singleShot(0, self, self._scroll_now)

    def _scroll_now(self) -> None:
        where, bar = self._pending, self.browser.verticalScrollBar()
        if where is None or not self.browser.isVisible():
            return                                       # hidden: on_show runs it
        self._pending = None
        document = self.browser.document()
        layout = document.documentLayout()
        layout.blockBoundingRect(document.lastBlock())   # lays the whole file out
        position = self._headings.get(where, self._parts.get(where))
        if isinstance(where, int):
            bar.setValue(where)
        elif position is not None:
            bar.setValue(int(layout.blockBoundingRect(document.findBlock(position)).top()))
        else:
            if where:
                _logger.warning("the guide: %s has no heading #%s", self._file, where)
            bar.setValue(0)


def _blocks(document: QTextDocument) -> Iterator[QTextBlock]:
    block = document.begin()
    while block.isValid():
        yield block
        block = block.next()


def _name_places(document: QTextDocument) -> tuple[dict[str, int], dict[str, int]]:
    """Name each heading with the anchor GitHub gives it, and each entry's
    "Shows nothing?" line with ``guide.shows_nothing`` of its heading's.
    Returns each name's block position, headings and lines apart, in the
    file's order. Qt names no heading itself.

    A "Shows nothing?" line is the first paragraph after a heading, and
    before the next, whose text starts with it: the Data page's entry has
    subheadings after its line, and the files' introductions mention the
    part without starting a paragraph with it."""
    blocks = list(_blocks(document))
    headings = [block for block in blocks if block.blockFormat().headingLevel()]
    names = iter(guide.anchors(block.text() for block in headings))
    named, parts = {}, {}
    under = None                                     # the heading whose line is still due
    for block in blocks:
        if block.blockFormat().headingLevel():
            under = next(names)
            named[under] = block.position()
            _name(block, block.length() - 1, under)
        elif under is not None and block.text().startswith(guide.SHOWS_NOTHING):
            line = guide.shows_nothing(under)
            parts[line] = block.position()
            _name(block, len(guide.SHOWS_NOTHING), line)
            under = None
    return named, parts


def _name(block: QTextBlock, length: int, name: str) -> None:
    """Give the first ``length`` characters of ``block`` the anchor
    ``name``."""
    cursor = QTextCursor(block)
    cursor.setPosition(block.position() + length, QTextCursor.KeepAnchor)
    anchor = QTextCharFormat()
    anchor.setAnchor(True)
    anchor.setAnchorNames([name])
    cursor.mergeCharFormat(anchor)
