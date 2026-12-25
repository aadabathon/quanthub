"""The guide quotes what each page says on an empty store (D159, D160).

Every page's guide entry has a "Shows nothing?" part: each message the page
can show while it has nothing to show, quoted as the page shows it, with
what to do. This test keeps those quotes true. It builds the app on an
empty scratch store, opens each of the pages the app registers, waits until
every job a page submitted has called back, then reads what's visible:
- every ``EmptyState``'s title and body;
- the page header's status line;
- every ``Note``, except those marked ``Note(reading=True)``.

A note marked ``reading`` explains how to read the page, such as what a list
ranks. It belongs in the entry's "Reading it", in the guide's own words, so
it isn't quoted. Card subtitles and tooltips aren't read: on an empty store
they describe the card, and once there's data they're data.

**How a message matches.** The page's "Shows nothing?" part is read with
backticks and *(from the code)* taken out and white space made single (the
Data page's is in data.md, under "The Data page"). A message is split at
" · ", which the pages put between independent notes, and each piece must be
found in the part. In the message, a date, a time, a number, a capitalised
word of up to five letters (a ticker) or a source's name may be in the guide
as itself, or as any placeholder in angle brackets (``<date>``, ``<n>``,
``<SYM>``, ``<source>``). Nothing else is loose: a quote is the whole
message, never shortened with "…". The guide is searched for the message,
rather than cut into quotes, so a message with quotes inside it, such as
``[massive] key = "…"``, matches as it is.

**The settings.** Two builds, each once per module: IBKR off with no keys,
and IBKR on but never connected with no keys, a fresh clone's default. A
build with keys only hides the setup notes, so it adds nothing to check.
Sockets are blocked throughout, so a page that fetches as it opens reaches
neither the network nor a broker, and the settings file is a scratch one,
never ``~/.quant_hub``.

**What it can't see:** messages that need data or a button press. Those
were found with staged stores (D155 to D158) and are kept by review and
AGENTS.md's rule.

It takes about 30 s: some 3 s to build the app and 10 to 15 s to open the
pages, for each setting.
"""

import os
import re
import socket
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")
pytest.importorskip("qtawesome")

from PySide6.QtWidgets import QWidget  # noqa: E402

from quant_hub.app import _sections, create_app  # noqa: E402
from quant_hub.config import SETTINGS_ENV, AppConfig  # noqa: E402
from quant_hub.gui.components import EmptyState, Note, PageHeader  # noqa: E402
from quant_hub.guide import DATA_PAGE as DATA_ENTRY  # noqa: E402
from quant_hub.tasks import TaskRunner  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
GUIDE = REPO / "docs" / "guide"
# The Data page's entry is data.md's, beside the data it shows (D158).
DATA_PAGE = (DATA_ENTRY[0], GUIDE / "data.md", DATA_ENTRY[1])
PART = "**Shows nothing?**"

SETTINGS = {"IBKR off": False, "IBKR on, not connected": True}
QUIET_S = 0.2       # longer than a page's debounce (base.LIVE_DELAY_MS, 150 ms)
PAGE_TIMEOUT_S = 60.0

# The parts of a message the guide may write as a placeholder: a date (with
# its time), a date as the pages write it, a time, a number, a capitalised
# word of up to five letters (a ticker) and a source's name. The order
# matters: the first that matches at a place wins.
VARIABLE = re.compile(r"\d{4}-\d{2}-\d{2}(?: \d{2}:\d{2})?"
                      r"|[A-Z][a-z]{2} \d{2}, \d{4}"
                      r"|\d{2}:\d{2}(?::\d{2})?"
                      r"|\d[\d,]*(?:\.\d+)?%?"
                      r"|\b[A-Z]{1,5}\b"
                      r"|\b(?:synthetic|file|ibkr|massive|stored)\b")
PLACEHOLDER = r"<[^<>]+>"


# -- matching ------------------------------------------------------------
def guide_text(text: str) -> str:
    """The guide's text as it's searched: backticks and *(from the code)*
    taken out, white space made single."""
    return " ".join(text.replace("*(from the code)*", "").replace("`", "").split())


def pattern(message: str) -> re.Pattern:
    """``message`` as a search: each variable part is itself or a
    placeholder; the rest is literal."""
    parts, last = [], 0
    for found in VARIABLE.finditer(message):
        parts += [re.escape(message[last:found.start()]),
                  f"(?:{re.escape(found.group())}|{PLACEHOLDER})"]
        last = found.end()
    parts.append(re.escape(message[last:]))
    return re.compile("".join(parts))


def quoted(message: str, part: str) -> bool:
    """Whether each of ``message``'s pieces, split at " · ", is in ``part``
    (already through ``guide_text``)."""
    pieces = [piece for piece in message.split(" · ") if piece.strip()]
    return all(pattern(piece).search(part) for piece in pieces)


def shows_nothing(text: str, heading: str) -> str | None:
    """The "Shows nothing?" part of the section under ``## heading`` in
    ``text``, up to the next heading of any level (the Data page's section
    has subsections after it); None without one."""
    section = re.search(rf"^## {re.escape(heading)}[ \t]*$(.*?)(?=^#{{1,6}} |\Z)", text,
                        re.MULTILINE | re.DOTALL)
    if section is None or PART not in section.group(1):
        return None
    return guide_text(section.group(1).split(PART, 1)[1])


def guide_parts(pages: list[str]) -> dict[str, str | None]:
    """Each page's "Shows nothing?" part: its entry under ``pages/``, or the
    Data page's in data.md."""
    files = [p.read_text(encoding="utf-8") for p in sorted((GUIDE / "pages").glob("*.md"))]
    found = {}
    for page in pages:
        if page == DATA_PAGE[0]:
            found[page] = shows_nothing(DATA_PAGE[1].read_text(encoding="utf-8"), DATA_PAGE[2])
        else:
            found[page] = next((part for text in files
                                if (part := shows_nothing(text, page)) is not None), None)
    return found


# -- reading the pages ---------------------------------------------------
class InFlight:
    """Counts the jobs submitted to a ``TaskRunner`` that haven't called
    back yet. An empty queue isn't enough: a job may be running."""

    def __init__(self) -> None:
        self.count = 0
        self._submit = TaskRunner.submit

    def submit(self, runner, fn, on_done=None, on_error=None) -> None:
        self.count += 1

        def done(result) -> None:
            self.count -= 1
            if on_done is not None:
                on_done(result)

        def failed(exc) -> None:
            self.count -= 1
            if on_error is not None:
                on_error(exc)

        self._submit(runner, fn, on_done=done, on_error=failed)


def settle(app, flight: InFlight, page: str) -> None:
    """Pump events until no job is in flight and nothing has happened for
    ``QUIET_S``: a callback may submit the next job."""
    start = last_busy = time.perf_counter()
    while time.perf_counter() - last_busy < QUIET_S:
        assert time.perf_counter() - start < PAGE_TIMEOUT_S, f"{page}: jobs never finished"
        app.processEvents()
        if flight.count:
            last_busy = time.perf_counter()
        time.sleep(0.005)


def messages(page: QWidget) -> list[str]:
    """What ``page`` shows that the guide must quote: its visible empty
    states, header status and notes, except notes marked ``reading``."""
    texts = []
    for widget in page.findChildren(QWidget):
        if not widget.isVisibleTo(page):
            continue
        if isinstance(widget, EmptyState):
            texts += [widget._title.text(), widget._body.text()]
        elif isinstance(widget, PageHeader):
            texts.append(widget._status.full_text())
        elif isinstance(widget, Note) and not widget.reading:
            texts.append(widget._text.text())
    return [" ".join(text.split()) for text in texts if text.strip()]


def _no_network(*_args, **_kwargs):
    raise OSError("the quote test reaches no network")


@pytest.fixture(scope="module", params=list(SETTINGS))
def shown(request, tmp_path_factory):
    """The setting, and each page's messages on an empty store built with
    it."""
    setting = request.param
    folder = tmp_path_factory.mktemp("empty")
    flight = InFlight()

    def counted(runner, fn, on_done=None, on_error=None) -> None:
        flight.submit(runner, fn, on_done, on_error)

    with pytest.MonkeyPatch.context() as patch:
        for owner, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"),
                            (socket, "create_connection"), (socket, "getaddrinfo")):
            patch.setattr(owner, name, _no_network)
        patch.setenv(SETTINGS_ENV, str(folder / "settings.toml"))
        patch.setattr(TaskRunner, "submit", counted)
        app, window = create_app(AppConfig(db_path=folder / "market_data.db",
                                           ibkr_enabled=SETTINGS[setting]), argv=["test"])
        try:
            window.show()
            settle(app, flight, "the first page")
            names = [name for _section, entries in _sections(window._core)
                     for name, _icon, _factory in entries]
            found = {}
            for name in names:
                page = window.show_page(name)
                settle(app, flight, name)
                found[name] = messages(page)
        finally:
            _close(app, window)
    return setting, found


def _close(app, window) -> None:
    """The shutdown a real quit runs, then the window's deletion flushed:
    outside an event loop, deleteLater never fires."""
    from PySide6.QtCore import QCoreApplication, QEvent
    app.aboutToQuit.emit()
    window.close()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    app.processEvents()


# -- the matcher catches what it's for ------------------------------------
def test_a_variable_part_may_be_a_placeholder_and_nothing_else_is_loose():
    part = guide_text('- "Updated `<n>` quote(s) from `<source>` at `<time>`": press '
                      'Refresh. *(from the code)* "no `<SYM>` bars from <date>"')
    assert quoted("Updated 6 quote(s) from synthetic at 14:21:08", part)
    assert quoted("no MSFT bars from 2026-12-05", part)
    assert quoted("no AAPL bars from Dec 05, 2026", part)
    assert not quoted("Updated 6 quotes from synthetic at 14:21:08", part)
    assert not quoted("Refreshed 6 quote(s) from synthetic at 14:21:08", part)


def test_an_ellipsis_in_the_guide_stands_for_nothing():
    part = guide_text('"Fitted … returns in … iterations"')
    assert not quoted("Fitted 2,520 returns in 462 iterations", part)
    assert quoted("Fitted 2,520 returns in 462 iterations",
                  guide_text('"Fitted <n> returns in <n> iterations"'))


def test_a_message_is_matched_piece_by_piece_and_quotes_inside_stay():
    part = guide_text('"0 funds"; and "needs [massive] key = "…" in settings.toml".')
    assert quoted('0 funds · needs [massive] key = "…" in settings.toml', part)
    assert not quoted("0 funds · 0 chain snapshots", part)


def test_shows_nothing_reads_one_entry_to_the_next_heading():
    text = ("# Area\n## One\n**For:** x\n**Shows nothing?**\n- `a`\n  b\n### Sub\nc\n"
            "## Two\n**Shows nothing?** c\n# Next\nd\n## Three\n**For:** e\n")
    assert shows_nothing(text, "One") == "- a b"
    assert shows_nothing(text, "Two") == "c"
    assert shows_nothing(text, "Three") is None
    assert shows_nothing(text, "Four") is None


# -- the guide -----------------------------------------------------------
def test_every_page_was_opened_and_has_a_shows_nothing_part(shown):
    setting, found = shown
    assert len(found) == 38, f"{setting}: {len(found)} pages opened"
    missing = [page for page, part in guide_parts(list(found)).items() if part is None]
    assert not missing, f"pages with no \"Shows nothing?\" in the guide: {missing}"


def test_the_guide_quotes_what_each_page_says_on_an_empty_store(shown):
    setting, found = shown
    parts = guide_parts(list(found))
    unquoted = [f"  {page}: {message}" for page, texts in found.items()
                for message in texts if not quoted(message, parts[page] or "")]
    assert not unquoted, (
        f"{setting}, on an empty store, these messages aren't quoted in their page's "
        "\"Shows nothing?\" in docs/guide/:\n" + "\n".join(unquoted) + "\n"
        "Quote each there with its dates, times, numbers, tickers and source names as "
        "<date>, <time>, <n>, <SYM> or <source>, or mark the note Note(reading=True) if it "
        "explains how to read the page rather than reports what's missing.")
