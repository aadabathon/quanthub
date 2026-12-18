"""F1 and each page's entry, offscreen (H2, D168).

F1 opens the active page's entry: at its "Shows nothing?" when the page
says it has nothing to show (an empty state, or a note not marked
``reading``, what the quote test reads), else at its heading. These build
the app on an empty scratch store, with sockets blocked and a scratch
settings file, as ``test_guide_empty_states.py`` does, and press the key:
- on every page the app registers, all 35, with the landing worked out
  here from the page's own widgets;
- from a floating page;
- on a stand-in extension's page, which has no entry: the start page, with
  a note;
- without the clone's guide: GitHub, at the entry's heading.

Ctrl+K's "Guide: <page>" for every page, and the three files, are here
too. The map itself, and every entry's file, heading and "Shows nothing?",
are checked without a display in ``test_guide.py``.
"""

import os
import socket
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")
pytest.importorskip("qtawesome")

from PySide6.QtCore import QCoreApplication, QEvent, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QWidget  # noqa: E402

import quant_hub.extensions as ext  # noqa: E402
from quant_hub import guide  # noqa: E402
from quant_hub.app import _sections, create_app  # noqa: E402
from quant_hub.config import SETTINGS_ENV, AppConfig  # noqa: E402
from quant_hub.extensions import DISABLE_ENV, Extension, PageSpec  # noqa: E402
from quant_hub.gui.components import EmptyState, Note  # noqa: E402

GITHUB = f"{guide.REPOSITORY}/blob/{guide.BRANCH}"
SETTLE_S = 0.25          # long enough for a page's first job on an empty store


def wait_for(app, condition, timeout_s: float = 10.0) -> None:
    deadline = time.perf_counter() + timeout_s
    while not condition():
        assert time.perf_counter() < deadline, "timed out waiting for the GUI"
        app.processEvents()
        time.sleep(0.005)


def pump(app, seconds: float) -> None:
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        app.processEvents()
        time.sleep(0.005)


def says_nothing(page: QWidget) -> bool:
    """What the quote test reads as a message, less the header's status
    line: a visible empty state, or a visible note not marked reading."""
    for widget in page.findChildren(QWidget):
        if widget.isVisibleTo(page) and (
                isinstance(widget, EmptyState)
                or (isinstance(widget, Note) and not widget.reading)):
            return True
    return False


def _no_network(*_args, **_kwargs):
    raise OSError("the F1 tests reach no network")


@pytest.fixture
def shell(tmp_path, monkeypatch):
    """The app on an empty scratch store: no network, no keys, IBKR off."""
    for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"),
                        (socket, "create_connection"), (socket, "getaddrinfo")):
        monkeypatch.setattr(owner, name, _no_network)
    monkeypatch.setenv(SETTINGS_ENV, str(tmp_path / "settings.toml"))
    app, window = create_app(AppConfig(db_path=tmp_path / "market_data.db",
                                       ibkr_enabled=False), argv=["test"])
    window.opened = []
    window._open_url = window.opened.append
    window.show()
    app.processEvents()
    yield app, window
    app.aboutToQuit.emit()
    window.close()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


class _EntryPoint:
    """A stand-in for ``importlib.metadata.EntryPoint``: its name, and a
    ``load`` that returns the extension's ``contribute``."""

    def __init__(self, name, contribute):
        self.name = name
        self._contribute = contribute

    def load(self):
        return self._contribute


def press_f1(widget: QWidget) -> None:
    QTest.keyClick(widget, Qt.Key_F1)


def test_f1_opens_every_pages_entry_at_shows_nothing_when_its_empty(shell):
    app, window = shell
    names = [name for _section, items in _sections(window._core) for name, _icon, _f in items]
    assert len(names) == 35 and "Earnings" in names and "IPO" in names and "Holders" in names
    landed, kinds = {}, {"empty": [], "showing": []}
    for name in names:
        page = window.show_page(name)
        pump(app, SETTLE_S)
        empty = says_nothing(page)
        found = guide.entry(name)
        want = guide.shows_nothing(found.anchor) if empty else found.anchor
        press_f1(page)                    # the key, sent to the page as a user would
        viewer = window._guide
        landed[name] = (viewer.file, viewer._pending)
        assert landed[name] == (found.file, want), name
        assert want in viewer._headings or want in viewer._parts, name
        kinds["empty" if empty else "showing"].append(name)
    assert landed["Data"][0] == "data.md"
    assert landed["Earnings"][0] == "pages/companies.md"
    # An empty store has both: pages that say they have nothing, and the
    # labs, which show a synthetic world straight away.
    assert kinds["empty"] and kinds["showing"], kinds


def test_every_entrys_shows_nothing_line_is_named(shell):
    app, window = shell
    files = {"data.md": [guide.DATA_PAGE[0]],
             **{f"pages/{file}": list(pages) for file, (_h, pages) in guide.AREAS.items()}}
    named = 0
    for file, pages in files.items():
        window.open_guide(file)
        viewer = window._guide
        for page in pages:
            line = guide.shows_nothing(guide.entry(page).anchor)
            assert line in viewer._parts, f"{file}: {page}'s Shows nothing? isn't named"
            block = viewer.browser.document().findBlock(viewer._parts[line])
            assert block.text().startswith(guide.SHOWS_NOTHING)
            named += 1
        # Only entries' lines: the files' introductions mention the part too.
        assert len(viewer._parts) == len(pages), file
    assert named == 35


def test_f1_scrolls_to_the_shows_nothing_line(shell):
    app, window = shell
    page = window.show_page("Heatmap")    # no holdings stored: an empty state
    pump(app, SETTLE_S)
    assert says_nothing(page)
    press_f1(page)
    viewer = window._guide
    wait_for(app, lambda: viewer._pending is None)
    document = viewer.browser.document()
    line = document.findBlock(viewer._parts["heatmap:shows-nothing"])
    assert line.text().startswith(guide.SHOWS_NOTHING)
    top = int(document.documentLayout().blockBoundingRect(line).top())
    bar = viewer.browser.verticalScrollBar()
    assert bar.value() == min(top, bar.maximum())
    assert viewer.heading_in_view() == "heatmap"          # still within the entry


def test_f1_works_from_a_floating_page(shell):
    app, window = shell
    ws = window._workspace
    window.show_page("Markets")
    page = window.show_page("Simulator")
    dock = ws._docks["Simulator"]
    dock.setFloating(True)
    wait_for(app, lambda: dock.isWindow() and "Simulator" in ws.shown())
    dock.activateWindow()
    page.setFocus()
    app.processEvents()
    assert window._active == "Simulator"
    press_f1(page)                        # the key, in the floating page's own window
    assert window._guide.file == "pages/labs.md"
    assert guide.heading(window._guide._pending) == "simulator"
    assert guide.TITLE in ws.shown()


@pytest.fixture
def with_extension(tmp_path, monkeypatch):
    """Build the app with one stand-in extension page, "Stand-in", after
    the Dashboard: ``with_extension(guide=..., empty=...)``. An empty page
    is a placeholder, which shows an empty state; else a bare page."""
    from quant_hub.gui.pages.base import Page
    from quant_hub.gui.pages.placeholder import PlaceholderPage
    built = []

    def build(guide_file=None, empty=True):
        factory = ((lambda _shell: PlaceholderPage("Stand-in", "ph.clipboard-text", "From an "
                                                   "extension")) if empty
                   else (lambda _shell: Page()))
        stand_in = Extension("stand-in", (PageSpec("Stand-in", "ph.clipboard-text", factory,
                                                   after="Dashboard", guide=guide_file),))
        monkeypatch.delenv(DISABLE_ENV, raising=False)
        monkeypatch.setattr(ext, "_discover",
                            lambda: [_EntryPoint("stand-in", lambda _core: stand_in)])
        app, window = create_app(AppConfig(db_path=tmp_path / "s.db", ibkr_enabled=False),
                                 argv=["test"])
        window.opened = []
        window._open_url = window.opened.append
        window.show()
        page = window.show_page("Stand-in")
        pump(app, SETTLE_S)               # Qt matches a key only once a window is active
        built.append((app, window))
        return app, window, page

    yield build
    for app, window in built:
        app.aboutToQuit.emit()
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        app.processEvents()


ENTRY = """# A stand-in's guide

## Stand-in

**For:** testing. See [more](more.md#more-here), [a tool](tool.py) and
[the web](https://example.com/stand-in).

**Shows nothing?**
- "Planned module": it's a placeholder.

## Something else

Text.
"""


def _files(folder):
    (folder / "guide.md").write_text(ENTRY, encoding="utf-8")
    (folder / "more.md").write_text("# More here\n", encoding="utf-8")
    (folder / "tool.py").write_text("print('never run')\n", encoding="utf-8")
    return folder / "guide.md"


def test_f1_on_a_page_with_no_entry_opens_the_start_page_with_a_note(with_extension):
    app, window, page = with_extension()
    press_f1(page)
    viewer = window._guide
    assert viewer.file == guide.START and viewer.note.isVisibleTo(viewer)
    assert viewer.note._text.text() == ("Stand-in has no entry in Quant Hub's guide: the "
                                        "extension that added it documents it.")
    assert "Guide: Stand-in" not in window._top.search._commands
    viewer.follow("data.md")              # the note was about that open only
    assert not viewer.note.isVisibleTo(viewer)


def test_f1_opens_an_extensions_own_file_at_its_shows_nothing(with_extension, tmp_path):
    folder = tmp_path / "ext"
    folder.mkdir()
    file = _files(folder)
    app, window, page = with_extension(guide_file=file)        # a placeholder: empty
    press_f1(page)
    viewer = window._guide
    assert viewer.file == file.as_posix() and viewer._pending == "stand-in:shows-nothing"
    assert not viewer.note.isVisibleTo(viewer)
    wait_for(app, lambda: viewer._pending is None)
    document = viewer.browser.document()
    line = document.findBlock(viewer._parts["stand-in:shows-nothing"])
    bar = viewer.browser.verticalScrollBar()
    top = int(document.documentLayout().blockBoundingRect(line).top())
    assert bar.value() == min(top, bar.maximum())
    assert not viewer.github_button.isEnabled()                 # not Quant Hub's file
    viewer.github_button.click()
    assert window.opened == []


def test_an_extensions_file_opens_at_its_heading_and_links_beside_it(with_extension, tmp_path,
                                                                     caplog):
    file = _files(tmp_path)
    app, window, page = with_extension(guide_file=file, empty=False)   # a bare page
    window._top.search._commands["Guide: Stand-in"]()
    viewer = window._guide
    viewer._open_url = window.opened.append                     # the viewer's own opener too
    assert (viewer.file, viewer._pending) == (file.as_posix(), "stand-in")
    press_f1(page)
    assert viewer._pending == "stand-in"                        # not empty: the heading
    viewer.follow("https://example.com/stand-in")
    assert window.opened == ["https://example.com/stand-in"]
    viewer.follow("tool.py")                                    # never run, never opened
    assert viewer.file == file.as_posix() and "goes nowhere" in caplog.text
    viewer.follow("more.md#more-here")
    assert viewer.file == (tmp_path / "more.md").resolve().as_posix()
    viewer.back()
    assert viewer.file == file.as_posix()
    viewer.start()                                              # back to Quant Hub's
    assert viewer.file == guide.START and viewer.github_button.isEnabled()


def test_an_extensions_file_without_the_heading_opens_at_its_top(with_extension, tmp_path,
                                                                 caplog):
    file = tmp_path / "other.md"
    file.write_text("# Something\n\n## Not the page\n\nText.\n", encoding="utf-8")
    app, window, page = with_extension(guide_file=file)
    press_f1(page)
    viewer = window._guide
    wait_for(app, lambda: viewer._pending is None)
    assert viewer.file == file.as_posix() and viewer.browser.verticalScrollBar().value() == 0
    assert "has no heading" not in caplog.text                  # not a fault in its file


def test_a_missing_extension_file_gives_the_note_and_a_warning(with_extension, tmp_path,
                                                               caplog):
    file = tmp_path / "gone.md"
    app, window, page = with_extension(guide_file=file)
    press_f1(page)
    viewer = window._guide
    assert viewer.file == guide.START and viewer.note.isVisibleTo(viewer)
    assert f"Stand-in's entry, {file}, isn't there" in caplog.text


def test_an_extensions_file_opens_without_quant_hubs_clone(with_extension, tmp_path,
                                                           monkeypatch):
    file = _files(tmp_path)
    app, window, page = with_extension(guide_file=file)
    monkeypatch.setattr(guide, "folder", lambda *_args: None)
    press_f1(page)
    assert window.opened == [] and window._guide.file == file.as_posix()


def test_ctrl_k_has_a_guide_entry_for_every_page_and_the_three_files(shell):
    app, window = shell
    commands = window._top.search._commands
    names = [name for _section, items in _sections(window._core) for name, _icon, _f in items]
    missing = [name for name in names if f"Guide: {name}" not in commands]
    assert not missing, f"no Ctrl+K \"Guide: <page>\" for {missing}"
    commands["Guide: Heatmap"]()
    assert (window._guide.file, window._guide._pending) == ("pages/markets.md", "heatmap")
    for title, file in (("the first run", "first-run.md"), ("what feeds what", "data.md"),
                        ("the commands", "commands.md")):
        commands[f"Guide: {title}"]()
        assert window._guide.file == file and window._guide._pending == ""
    commands["Guide"]()
    assert window._guide.file == guide.START


def test_without_the_clone_f1_opens_the_entrys_heading_on_github(shell, monkeypatch):
    app, window = shell
    monkeypatch.setattr(guide, "folder", lambda *_args: None)
    page = window.show_page("Heatmap")
    pump(app, SETTLE_S)
    assert says_nothing(page)             # F1 would open at "Shows nothing?" here
    press_f1(page)
    # GitHub has no anchor for the line, so the entry's heading.
    assert window.opened == [f"{GITHUB}/docs/guide/pages/markets.md#heatmap"]
