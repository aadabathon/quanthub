"""The user guide in its dock, offscreen (H1, D166).

Two halves:
- **the viewer** (``gui/guide_viewer.py``) on its own, over the clone's
  eight guide files: every heading gets GitHub's anchor, every link opens
  a guide file or a GitHub address, clicks go where they should, Back
  returns, a heading far down is scrolled to, and the styling and the link
  ink come from the theme;
- **the window**: Ctrl+K's "Guide" and the "?" open it beside the active
  page, or as a tab in front when the screen has no room; it's never the
  active page, can always be closed, and is saved with the layout; and
  without the clone it opens on GitHub.

Links to GitHub and the web go through the viewer's and the window's
``_open_url``, which each test replaces, so nothing opens a browser.
"""

import os
import re
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")
pytest.importorskip("qtawesome")

from PySide6.QtCore import QCoreApplication, QEvent, Qt  # noqa: E402
from PySide6.QtGui import QTextCursor, QTextFormat, QTextFrameFormat  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QTextBrowser  # noqa: E402

from quant_hub import guide  # noqa: E402
from quant_hub.app import create_app  # noqa: E402
from quant_hub.config import AppConfig  # noqa: E402
from quant_hub.gui.guide_viewer import GuideViewer  # noqa: E402
from quant_hub.gui.theme import (  # noqa: E402
    FONT_DISPLAY,
    FONT_MONO,
    GUIDE_HEADINGS,
    GUIDE_WIDTH,
    PALETTE,
    SPACE_S,
    apply_theme,
    font_family,
    style_document,
)
from quant_hub.gui.workspace import Workspace  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
GUIDE = REPO / "docs" / "guide"
FILES = sorted(path.relative_to(GUIDE).as_posix() for path in GUIDE.rglob("*.md"))
GITHUB = f"{guide.REPOSITORY}/blob/{guide.BRANCH}"
# A Markdown link's target, as written: what Qt should keep as the href.
LINK = re.compile(r"\]\(([^)\s]+)\)")


def wait_for(app, condition, timeout_s: float = 10.0) -> None:
    deadline = time.perf_counter() + timeout_s
    while not condition():
        assert time.perf_counter() < deadline, "timed out waiting for the GUI"
        app.processEvents()
        time.sleep(0.005)


def contrast(ink: str, ground: str) -> float:
    """WCAG's contrast ratio of two ``#rrggbb`` colors."""
    def luminance(color: str) -> float:
        channels = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]
    light, dark = sorted((luminance(ink), luminance(ground)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def blocks(document):
    block = document.begin()
    while block.isValid():
        yield block
        block = block.next()


def fragments(document):
    for block in blocks(document):
        it = block.begin()
        while not it.atEnd():
            yield it.fragment()
            it += 1


def hrefs(document) -> set[str]:
    return {f.charFormat().anchorHref() for f in fragments(document) if f.charFormat().anchorHref()}


def heading_names(document) -> list[list[str]]:
    """Each heading's anchor names, read from the rendered document."""
    return [block.begin().fragment().charFormat().anchorNames()
            for block in blocks(document) if block.blockFormat().headingLevel()]


class _Store:
    """The view-state store's two calls, in memory."""

    def __init__(self) -> None:
        self.saved: dict[str, dict] = {}

    def load(self, key: str) -> dict:
        return dict(self.saved.get(key, {}))

    def save(self, key: str, value: dict) -> None:
        self.saved[key] = value


@pytest.fixture
def app():
    app = QApplication.instance() or QApplication(["test"])
    apply_theme(app)
    return app


@pytest.fixture
def viewer(app):
    viewer = GuideViewer(guide.folder(), _Store())
    viewer.opened = []
    viewer._open_url = viewer.opened.append
    viewer.resize(GUIDE_WIDTH + 40, 700)
    viewer.show()
    app.processEvents()
    yield viewer
    viewer.close()
    viewer.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def _settled(app, viewer) -> None:
    """The viewer's scroll, one event-loop turn after an open, has run."""
    wait_for(app, lambda: viewer._pending is None)


def _click(app, viewer, starts: str) -> None:
    """A real mouse click on the first link whose target starts so."""
    _settled(app, viewer)
    browser = viewer.browser
    document = browser.document()
    link = next(f for f in fragments(document) if f.charFormat().anchorHref().startswith(starts))
    cursor = QTextCursor(document)
    cursor.setPosition(link.position() + 1)
    browser.setTextCursor(cursor)
    browser.ensureCursorVisible()
    app.processEvents()
    QTest.mouseClick(browser.viewport(), Qt.LeftButton, Qt.NoModifier,
                     browser.cursorRect(cursor).center())
    app.processEvents()


# -- the viewer -----------------------------------------------------------------
def test_the_guide_has_its_eight_files():
    assert FILES == ["README.md", "commands.md", "data.md", "first-run.md", "pages/book.md",
                     "pages/companies.md", "pages/labs.md", "pages/markets.md"]


def test_every_heading_of_every_file_has_githubs_anchor(viewer):
    for file in FILES:
        viewer.open(file)
        document = viewer.browser.document()
        headings = [b.text() for b in blocks(document) if b.blockFormat().headingLevel()]
        assert headings, file
        assert heading_names(document) == [[a] for a in guide.anchors(headings)], file
        assert list(viewer._headings) == guide.anchors(headings), file
    viewer.open("pages/book.md")
    assert {"what-if", "hedge-lab", "desk"} <= set(viewer._headings)
    viewer.open("data.md")
    assert {"daily-bars", "frenchs-factors", "the-data-page"} <= set(viewer._headings)


def test_every_link_opens_a_guide_file_or_a_github_address(viewer):
    headings, links = {}, {}
    for file in FILES:
        viewer.open(file)
        headings[file] = set(viewer._headings)
        links[file] = hrefs(viewer.browser.document())
        # Every link in the file comes through, with its target as written.
        written = set(LINK.findall((GUIDE / file).read_text(encoding="utf-8")))
        assert links[file] == written, file
    nowhere, missing = [], []
    for file, found in links.items():
        for href in found:
            target = guide.route(href, file)
            if target.kind == "guide":
                if target.file not in headings or (target.anchor
                                                   and target.anchor not in headings[target.file]):
                    missing.append(f"{file}: {href}")
            elif target.kind == "browser" and target.url.startswith(f"{GITHUB}/"):
                path = target.url[len(GITHUB) + 1:].split("#")[0]
                if not (REPO / path).exists():
                    missing.append(f"{file}: {href}")
            else:
                nowhere.append(f"{file}: {href}")
    assert not nowhere, f"links that open nothing, or not on GitHub: {nowhere}"
    assert not missing, f"links whose file or heading isn't there: {missing}"


def test_a_click_on_a_guide_link_opens_it_and_back_returns(app, viewer):
    viewer.open("pages/labs.md")
    assert not viewer.back_button.isEnabled()                    # nothing to go back to yet
    _click(app, viewer, "../data.md")
    assert viewer.file == "data.md" and viewer.opened == []
    assert viewer.back_button.isEnabled()
    viewer.back_button.click()
    assert viewer.file == "pages/labs.md"
    _click(app, viewer, "../data.md")
    assert viewer.file == "data.md"
    viewer.browser.setFocus()
    QTest.keyClick(viewer.browser, Qt.Key_Left, Qt.AltModifier)  # Back's key
    assert viewer.file == "pages/labs.md"


def test_a_click_on_a_code_link_opens_github_and_leaves_the_file(app, viewer):
    viewer.open("pages/labs.md")
    _click(app, viewer, "../../../quant_hub/")
    assert viewer.file == "pages/labs.md"
    assert len(viewer.opened) == 1 and viewer.opened[0].startswith(f"{GITHUB}/quant_hub/")
    assert viewer.opened[0].endswith(".py")


def test_back_returns_to_the_place_in_the_file(app, viewer):
    viewer.open("pages/companies.md", "insiders")
    _settled(app, viewer)
    place = viewer.browser.verticalScrollBar().value()
    assert place > 0
    viewer.follow("../data.md#short-interest")
    _settled(app, viewer)
    viewer.back()
    _settled(app, viewer)
    assert viewer.file == "pages/companies.md"
    assert viewer.browser.verticalScrollBar().value() == place


def test_a_heading_far_down_is_scrolled_to_its_top(app, viewer):
    # Qt lays a long file out lazily, and its own scrollToAnchor stopped
    # short of a heading this far down (the module docstring).
    for file, anchor in (("pages/companies.md", "insiders"), ("pages/markets.md", "heatmap"),
                         ("data.md", "the-data-page")):
        viewer.open(file, anchor)
        _settled(app, viewer)
        document = viewer.browser.document()
        block = document.findBlock(viewer._headings[anchor])
        top = document.documentLayout().blockBoundingRect(block).top()
        assert viewer.browser.verticalScrollBar().value() == int(top), (file, anchor)
        assert viewer.heading_in_view() == anchor


def test_a_link_to_a_heading_in_the_same_file_scrolls_without_a_reload(app, viewer):
    viewer.open("data.md")
    _settled(app, viewer)
    document = viewer.browser.document()
    viewer.follow("#frenchs-factors")
    _settled(app, viewer)
    assert viewer.browser.document() is document and viewer.heading_in_view() == "frenchs-factors"
    viewer.back()
    _settled(app, viewer)
    assert viewer.browser.verticalScrollBar().value() == 0


def test_start_and_on_github(app, viewer):
    viewer.open("pages/markets.md", "heatmap")
    _settled(app, viewer)
    viewer.github_button.click()
    assert viewer.opened == [f"{GITHUB}/docs/guide/pages/markets.md#heatmap"]
    viewer.start_button.click()
    _settled(app, viewer)
    assert viewer.file == "README.md"
    viewer.github_button.click()
    assert viewer.opened[-1] == f"{GITHUB}/docs/guide/README.md"   # at the top: no heading


def test_a_link_to_nowhere_is_logged_and_left(viewer, caplog):
    viewer.open("data.md")
    viewer.follow("mailto:you@example.com")
    assert viewer.file == "data.md" and viewer.opened == []
    assert "goes nowhere" in caplog.text


def test_links_are_the_themes_ink_at_4_5_to_1_or_more(app, viewer):
    viewer.open("data.md")
    _settled(app, viewer)
    inks = {f.charFormat().foreground().color().name()
            for f in fragments(viewer.browser.document()) if f.charFormat().anchorHref()}
    assert inks == {PALETTE.accent_hover}
    assert contrast(PALETTE.accent_hover, PALETTE.surface) >= 4.5
    assert contrast(PALETTE.accent_hover, PALETTE.raised) >= 4.5   # a table's header row
    # And the guide is read on the surface: the margin's pixel.
    image = viewer.browser.viewport().grab().toImage()
    assert image.pixelColor(2, 2).name() == PALETTE.surface


def test_style_document_takes_the_themes_sizes_fonts_and_fills(app):
    browser = QTextBrowser()
    browser.setMarkdown("# Top\n\n## Next\n\nText with `code` and [a link](data.md).\n\n"
                        "| A | B |\n|---|---|\n| 1 | 2 |\n\n```text\nx = 1\n```\n")
    document = browser.document()
    style_document(document)
    found = {}
    for block in blocks(document):
        level = block.blockFormat().headingLevel()
        ink = block.begin().fragment().charFormat()
        if level:
            found[f"h{level}"] = (ink.property(QTextFormat.FontPixelSize), ink.fontFamilies(),
                                  ink.hasProperty(QTextFormat.FontSizeAdjustment))
        if block.blockFormat().hasProperty(QTextFormat.BlockCodeFence):
            found["fence"] = block.blockFormat().background().color().name()
        if block.text().startswith("Text with"):
            found["paragraph"] = block.blockFormat().topMargin()
    display, mono = font_family(FONT_DISPLAY), font_family(FONT_MONO)
    assert found["h1"] == (GUIDE_HEADINGS[0], [display], False)
    assert found["h2"] == (GUIDE_HEADINGS[1], [display], False)
    assert found["fence"] == PALETTE.raised
    assert found["paragraph"] == SPACE_S
    code = next(f.charFormat() for f in fragments(document) if f.text() == "code")
    assert code.fontFamilies() == [mono] and code.background().color().name() == PALETTE.raised
    table = QTextCursor(next(b for b in blocks(document) if b.text() == "A")).currentTable()
    frame = table.format()
    assert frame.borderBrush().color().name() == PALETTE.border
    assert frame.borderStyle() == QTextFrameFormat.BorderStyle_Solid
    assert frame.cellPadding() == SPACE_S and frame.headerRowCount() == 1
    header = table.cellAt(0, 0).format().toTableCellFormat().background().color().name()
    assert header == PALETTE.raised
    browser.deleteLater()


def test_a_restored_viewer_opens_where_it_was_left(app):
    store = _Store()
    first = GuideViewer(guide.folder(), store)
    first.open("pages/book.md", "what-if")
    first.resize(GUIDE_WIDTH + 40, 700)
    first.show()
    _settled(app, first)
    first.on_hide()
    assert store.saved["guide"] == {"file": "pages/book.md", "anchor": "what-if"}
    first.close()
    again = GuideViewer(guide.folder(), store)
    again.resize(GUIDE_WIDTH + 40, 700)
    again.show()
    again.on_show()                                   # the workspace calls it once shown
    _settled(app, again)
    assert again.file == "pages/book.md" and again.heading_in_view() == "what-if"
    store.saved["guide"] = {"file": "pages/gone.md", "anchor": "x"}     # renamed since
    third = GuideViewer(guide.folder(), store)
    third.on_show()
    assert third.file == guide.START
    for viewer in (first, again, third):
        viewer.deleteLater()


def test_without_the_guides_files_the_viewer_points_to_github(app):
    viewer = GuideViewer(None, _Store())
    viewer.open()
    assert "On GitHub" in viewer.browser.toPlainText()
    viewer.deleteLater()


# -- the window -----------------------------------------------------------------
def _wide_screen(monkeypatch) -> None:
    # The offscreen screen is 800 px wide, too narrow for a page and the
    # guide side by side, so the fit check would make every guide a tab.
    monkeypatch.setattr(Workspace, "_room", lambda self: 100_000)


def _open(db: Path):
    app, window = create_app(AppConfig(db_path=db, ibkr_enabled=False), argv=["test"])
    window.opened = []
    window._open_url = window.opened.append
    window.show()
    app.processEvents()
    return app, window


def _close(app, window) -> None:
    app.aboutToQuit.emit()
    window.close()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


@pytest.fixture
def shell(tmp_path):
    app, window = _open(tmp_path / "market_data.db")
    yield app, window
    _close(app, window)


def test_ctrl_k_guide_opens_it_beside_the_active_page(shell, monkeypatch):
    _wide_screen(monkeypatch)
    app, window = shell
    ws = window._workspace
    # Wide enough for both, so the window needn't grow: growing, Qt may
    # hand the guide the separator's few pixels too.
    window.resize(2400, window.height())
    window.show_page("Heatmap")                       # a tab in front of the Dashboard
    app.processEvents()
    window._top.search._commands["Guide"]()
    dock = ws._docks[guide.TITLE]
    assert ws.shown() == ["Heatmap", guide.TITLE]
    assert dock not in ws.tabifiedDockWidgets(ws._docks["Heatmap"])
    assert ws.dockWidgetArea(dock) == Qt.RightDockWidgetArea
    assert dock.width() == GUIDE_WIDTH                # its narrowest: the page keeps the rest
    assert window._guide.file == guide.START
    # It isn't a page: the page it's beside stays active, and named.
    assert window._active == "Heatmap" and window._top._page.text() == "Heatmap"
    assert window._sidebar._buttons["Heatmap"].isChecked()
    assert guide.TITLE not in window._pages and "Go to Guide" not in window._top.search._commands


def test_with_no_room_the_guide_is_a_tab_in_front_of_the_page(shell):
    app, window = shell                               # the offscreen screen: 800 px
    ws = window._workspace
    window.open_guide()
    assert ws._docks[guide.TITLE] in ws.tabifiedDockWidgets(ws._docks["Dashboard"])
    wait_for(app, lambda: ws.shown() == [guide.TITLE])     # shown again at the next settle
    assert window._active == "Dashboard"


def test_the_guide_is_never_the_active_page(shell, monkeypatch):
    _wide_screen(monkeypatch)
    app, window = shell
    ws = window._workspace
    window.open_guide("data.md")
    window._guide.browser.setFocus()
    app.processEvents()
    assert window._active == "Dashboard"
    window.show_page("Markets")                       # tabs with the page, not with the guide
    assert ws._docks["Markets"] in ws.tabifiedDockWidgets(ws._docks["Dashboard"])
    assert ws._docks[guide.TITLE] not in ws.tabifiedDockWidgets(ws._docks["Markets"])
    assert ws.shown() == ["Markets", guide.TITLE]


def test_the_guide_can_always_be_closed_and_the_last_page_cannot(shell, monkeypatch):
    _wide_screen(monkeypatch)
    app, window = shell
    ws = window._workspace
    window.open_guide()
    dock, page = ws._docks[guide.TITLE], ws._docks["Dashboard"]
    assert dock.titleBarWidget().close_button.isVisibleTo(dock)
    assert not page.titleBarWidget().close_button.isVisibleTo(page)
    dock.titleBarWidget().close_button.click()
    wait_for(app, lambda: ws.shown() == ["Dashboard"])
    window.open_guide()                               # opens beside again
    assert ws.shown() == ["Dashboard", guide.TITLE]


def test_the_question_mark_opens_the_guide(shell):
    # It does what F1 does (D168, tests/test_guide_f1.py): the active page's
    # entry, the Dashboard's here.
    app, window = shell
    button = window._top.guide_button
    assert button.toolTip() == "Guide (F1)"
    button.click()
    assert guide.TITLE in window._workspace.shown() and window._guide.file == "pages/book.md"
    assert guide.heading(window._guide._pending) == "dashboard"


def test_the_guide_is_saved_with_the_layout(tmp_path, monkeypatch):
    from quant_hub.storage.state_store import ViewStateStore
    _wide_screen(monkeypatch)
    db = tmp_path / "market_data.db"
    app, window = _open(db)
    try:
        window.open_guide("pages/book.md", "what-if")
        wait_for(app, lambda: window._guide._pending is None)
    finally:
        _close(app, window)
    app, window = _open(db)
    try:
        ws = window._workspace
        wait_for(app, lambda: window._guide is not None and window._guide._pending is None)
        assert ws.shown() == ["Dashboard", guide.TITLE] and window._active == "Dashboard"
        assert ws.dockWidgetArea(ws._docks[guide.TITLE]) == Qt.RightDockWidgetArea
        assert window._guide.file == "pages/book.md"
        assert window._guide.heading_in_view() == "what-if"
    finally:
        _close(app, window)
    # A layout whose only open dock is the guide has no page to make
    # active: it restores as the default.
    store = ViewStateStore(db)
    store.save("workspace", {**store.load("workspace"), "pages": [guide.TITLE]})
    store.close()
    app, window = _open(db)
    try:
        assert window._workspace.shown() == ["Dashboard"]
    finally:
        _close(app, window)


def test_without_the_clone_the_guide_opens_on_github(shell, monkeypatch):
    app, window = shell
    monkeypatch.setattr(guide, "folder", lambda *_args: None)
    window._top.search._commands["Guide"]()
    window.open_guide("pages/markets.md", "heatmap")
    assert window.opened == [f"{GITHUB}/docs/guide/README.md",
                             f"{GITHUB}/docs/guide/pages/markets.md#heatmap"]
    assert guide.TITLE not in window._workspace._docks              # no dock was made
