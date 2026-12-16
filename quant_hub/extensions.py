"""Extensions: pages, commands, today's book and the desk's voices from
other installed packages, found at startup (D86, D87, D89, D2e).

Quant Hub can be extended without editing it. A package declares an entry
point in the ``quant_hub.extensions`` group of its ``pyproject.toml``::

    [project.entry-points."quant_hub.extensions"]
    mine = "my_package.app:contribute"

``contribute(core)`` receives the wired ``Core`` and returns an
``Extension``: the pages to add to the sidebar, the Ctrl+K commands to add,
and a ``shutdown`` that closes whatever the extension opened. ``app.py``
calls ``extend_desk`` after ``build_core`` (it loads them with
``load_extensions`` and adds their voices to the desk), then
``merge_pages`` and ``merge_commands`` before it builds the window.

A command is a ``Callable[[], None]`` that Ctrl+K runs on the GUI thread,
so anything slow submits itself to ``core.tasks``. A name the window
already uses, or one an earlier extension took, is refused and reported.

**Today's book** (D89, ``services/book.py``). An extension may also supply:
- a ``book``, a ``BookSource``: What-if and the Hedge Lab then read today's
  book from it, with its own settings, sleeves and core, instead of
  ``core.book`` (the newest Portfolio snapshot with Portfolio's settings)
- a ``grader``, a ``Grader``: What-if then grades every vector by it and
  shows the fails and warns

``merge_book`` picks them: the first extension to supply each keeps it, and
any later one is refused and reported, as titles and commands are.

**Voices on the desk** (``services/desk.py``). An extension may also add
voices, each a ``VoiceSpec``:
- ``name``: what it speaks under, its ``VoiceOutput.voice``, unique on the
  desk;
- ``speak(book, log_returns) -> VoiceOutput``: the same call as the desk's
  own voices, run where theirs are (the task worker in the app, the
  command line's own thread);
- ``papers``: its canon ids, which the Desk page and ``desk view`` list.

``merge_voices`` collects them in order, and ``DeskService.extend`` adds
them after the desk's own:
- **A name already on the desk** (its own, or an earlier extension's) is
  refused and reported (``extend`` returns the names it refused).
- **An extension's voice never stops a take.** Anything it raises leaves
  it silent for that snapshot, with the reason, as a ``ValueError`` does
  for the desk's own voices. So does an output under another name.

**Where they speak:** wherever the desk's own do. ``app.py``,
``python -m quant_hub.snapshot`` (the daily run) and ``python -m
quant_hub.desk`` (``whatif`` re-runs them; ``view`` lists their papers)
each load the extensions, under the same off switch, and add their voices
before the first take (``extend_desk``).
- **The command lines use only the voices.** They build no pages, and
  shut the extensions down after the core.
- **The daily run counts a problem loading them as a problem:** a voice
  missing from the record is something broken (A1's rule), so the run
  exits 1 and ``desk status`` names it.

The rules:

* **Discovery is the standard library's** (``importlib.metadata``). An
  editable install carries its entry points, so ``pip install -e`` is all
  an extension needs. There's no new dependency.
* **An extension never stops the app.** A problem is logged and reported,
  and only the extension, page or voice at fault is skipped. Problems are
  an entry point that won't load, a ``contribute`` that raises or returns
  something else, and a page title or voice name that's already taken.
* **Quant Hub never names an extension.** Its modules import only the
  standard library, ``quant_hub`` and its declared dependencies, which
  ``tests/test_layering.py`` checks. The dependency points one way: an
  extension uses Quant Hub, never the reverse.
* **The off switch:** ``[extensions] enabled = false`` in settings, or
  ``QUANT_HUB_NO_EXTENSIONS=1`` for one run. The test suite sets the
  variable (``tests/conftest.py``), so it tests the app a fresh clone gets.

Where a page goes:

* **Its section:** ``None`` is the top group. A name such as
  ``"Research"`` is that section, and a new name adds a section after the
  others.
* **Its place in the section:** after the page named in ``after``, or at
  the section's end. An ``after`` that names no page there also puts it at
  the end, and is reported.
* **Titles are unique.** A title keys the sidebar, the workspace's docks
  and the saved layout, so one that's already taken is refused. The
  window takes "Guide" for its own dock, the user guide (D166), so no
  page may use it.

Its entry in the guide (H3, D169):

* **An extension documents its own pages** (D150). A page may name its
  entry, ``guide``: the absolute path of a Markdown file the extension
  ships, such as ``Path(__file__).with_name("guide.md")``. It's optional,
  ``None`` by default, and a page without one works as before.
* **F1 on the page opens that file** in the guide's dock, at the heading
  whose slug is the page's title (``## My page`` for "My page"), at its
  "Shows nothing?" when the page is empty and the file has one there, else
  at its top. Ctrl+K lists it as "Guide: <title>". A link in it to a
  Markdown file beside it opens in the dock, and a web address in the
  browser; anything else is logged and left, since Quant Hub doesn't know
  the extension's repository.
* **A file that's missing** gives the note F1 gives a page with no entry,
  and a warning in the log. ``PageSpec`` refuses a ``guide`` that isn't a
  Markdown file's absolute path: a relative one would depend on the folder
  the app starts in.
* **A refused page keeps no guide:** ``page_guides`` returns only the
  placed pages', by the rule ``merge_pages`` places them by, so a refused
  page's file never stands for the page that kept the title.

What an extension gets is the whole ``Core``: every service, store and the
``TaskRunner``. Its pages follow the GUI rules (AGENTS.md hard rule 3):
blocking work goes through ``core.tasks``. There's no frozen interface in
between, so an extension built against one version of Quant Hub may need
changes for the next.

This module is toolkit-free. A page factory is opaque here, a
``Callable[[Shell], Page]`` as in ``gui/main_window.py``, so it imports no
Qt and is tested without a display.

Lifecycle: ``contribute`` runs once, after the core is built and before any
window exists (or, in a command line, before its first take). ``shutdown``
runs once at quit, after the pages have saved their state and after
``Core.shutdown``, so the task worker has stopped before an extension
closes what its jobs might use. A ``contribute`` that only builds its
pages' factories costs a command line nothing: the factories are never
called there.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from importlib import metadata
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

from quant_hub.guide import TITLE as GUIDE_TITLE

if TYPE_CHECKING:
    import pandas as pd

    from quant_hub.config import AppConfig
    from quant_hub.core import Core
    from quant_hub.data.desk import Book, VoiceOutput
    from quant_hub.services.book import BookSource, Grader

ENTRY_POINT_GROUP = "quant_hub.extensions"
DISABLE_ENV = "QUANT_HUB_NO_EXTENSIONS"

_logger = logging.getLogger(__name__)

# A page factory is gui.main_window.PageFactory, Callable[[Shell], Page]:
# opaque here so this module stays free of Qt.
PageFactory = Callable[[Any], Any]
# gui.main_window.PageSections, with the same opaque factory.
Sections = list[tuple[str | None, list[tuple[str, str, PageFactory]]]]


def _nothing() -> None:
    """The default shutdown: an extension that opens nothing closes nothing."""


@dataclass(frozen=True)
class PageSpec:
    """One page an extension adds."""

    title: str                    # the sidebar label; unique across all pages
    icon: str                     # a qtawesome icon name, e.g. "ph.notebook"
    factory: PageFactory          # builds the page, given the shell
    section: str | None = None    # None: the top group
    after: str | None = None      # the page to follow; None: the section's end
    # Its entry in the guide: a Markdown file's absolute path (module docstring).
    guide: str | os.PathLike | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.title, str) or not self.title.strip():
            raise ValueError("a page needs a title")
        if not isinstance(self.icon, str) or not self.icon.strip():
            raise ValueError(f"page {self.title!r} needs an icon name")
        if not callable(self.factory):
            raise ValueError(f"page {self.title!r} needs a factory")
        if self.guide is not None and not (
                isinstance(self.guide, (str, os.PathLike))
                and Path(self.guide).suffix.lower() == ".md" and Path(self.guide).is_absolute()):
            raise ValueError(f"page {self.title!r}: guide is a Markdown file's absolute path, "
                             f"such as Path(__file__).with_name('guide.md'), not {self.guide!r}")


@dataclass(frozen=True)
class VoiceSpec:
    """One voice an extension adds to the desk (module docstring)."""

    name: str                     # what it speaks under, its VoiceOutput.voice
    # (the book, its holdings' daily log returns) -> its VoiceOutput, as the
    # desk's own voices (services/desk.Voice)
    speak: Callable[[Book, pd.DataFrame], VoiceOutput]
    papers: tuple[str, ...] = ()  # its canon ids, for the Desk page and desk view

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("a voice needs a name")
        if not callable(self.speak):
            raise ValueError(f"voice {self.name!r} needs something to speak with")
        if isinstance(self.papers, str) or not all(
                isinstance(paper, str) and paper.strip() for paper in self.papers):
            raise ValueError(f"voice {self.name!r}: papers are canon ids, one per paper")


@dataclass(frozen=True)
class Extension:
    """What ``contribute(core)`` returns."""

    name: str
    pages: Sequence[PageSpec] = ()
    shutdown: Callable[[], None] = _nothing
    # Ctrl+K commands, name -> what to run (on the GUI thread; slow work
    # goes through core.tasks).
    commands: Mapping[str, Callable[[], None]] = field(default_factory=dict)
    # Today's book for What-if and the Hedge Lab, and a grader for What-if's
    # vectors (services/book.py's BookSource and Grader); None: Quant Hub's.
    book: BookSource | None = None
    grader: Grader | None = None
    # Voices the desk runs beside its own (services/desk.py).
    voices: Sequence[VoiceSpec] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("an extension needs a name")
        if not all(isinstance(page, PageSpec) for page in self.pages):
            raise ValueError(f"extension {self.name!r}: pages must be PageSpecs")
        if not all(isinstance(voice, VoiceSpec) for voice in self.voices):
            raise ValueError(f"extension {self.name!r}: voices must be VoiceSpecs")
        if not callable(self.shutdown):
            raise ValueError(f"extension {self.name!r}: shutdown must be callable")
        for command, run in self.commands.items():
            if not isinstance(command, str) or not command.strip():
                raise ValueError(f"extension {self.name!r}: a command needs a name")
            if not callable(run):
                raise ValueError(f"extension {self.name!r}: command {command!r} isn't callable")
        # Checked by shape, so this module needn't import the services.
        if self.book is not None and not all(
                callable(getattr(self.book, name, None)) for name in ("book", "latest_beta")):
            raise ValueError(f"extension {self.name!r}: book needs book() and latest_beta()")
        if self.grader is not None and not callable(getattr(self.grader, "grade", None)):
            raise ValueError(f"extension {self.name!r}: grader needs grade()")


class EntryPointLike(Protocol):
    """What ``load_extensions`` uses from ``importlib.metadata.EntryPoint``."""

    name: str

    def load(self) -> Any: ...


def extensions_wanted(config: AppConfig) -> bool:
    """Whether to look for extensions at all: on in settings, and not turned
    off for this run by ``QUANT_HUB_NO_EXTENSIONS`` (any value but ``0``)."""
    switch = os.environ.get(DISABLE_ENV, "").strip()
    return switch in ("", "0") and config.extensions_enabled


def _discover() -> Iterable[EntryPointLike]:
    return metadata.entry_points(group=ENTRY_POINT_GROUP)


def load_extensions(core: Core,
                    entry_points: Iterable[EntryPointLike] | None = None,
                    ) -> tuple[list[Extension], list[str]]:
    """Each installed extension's contribution, and every problem found.

    ``entry_points`` defaults to those installed in the group; tests pass
    their own. Nothing raised by an extension escapes.
    """
    found = list(_discover() if entry_points is None else entry_points)
    extensions: list[Extension] = []
    problems: list[str] = []
    for entry in found:
        label = getattr(entry, "name", repr(entry))
        try:
            contribute = entry.load()
        except Exception as exc:
            problems.append(f"{label}: could not load ({type(exc).__name__}: {exc})")
            continue
        if not callable(contribute):
            problems.append(f"{label}: its entry point isn't callable")
            continue
        try:
            extension = contribute(core)
        except Exception as exc:
            problems.append(f"{label}: contribute failed ({type(exc).__name__}: {exc})")
            continue
        if not isinstance(extension, Extension):
            problems.append(f"{label}: contribute returned {type(extension).__name__},"
                            " not an Extension")
            continue
        extensions.append(extension)
    return extensions, problems


def page_guides(sections: Sections, extensions: Iterable[Extension]) -> dict[str, Path]:
    """Each placed extension page's guide file, by title (H3, D169).

    ``sections`` are Quant Hub's own, before ``merge_pages``. A page is
    placed by ``merge_pages``' rule: not titled "Guide", and the first with
    its title, after Quant Hub's pages and earlier extensions'. A refused
    page's file never stands for the page that kept the title."""
    taken = {name for _, items in sections for name, _, _ in items} | {GUIDE_TITLE}
    guides = {}
    for extension in extensions:
        for page in extension.pages:
            if page.title in taken:
                continue                         # refused by merge_pages
            taken.add(page.title)
            if page.guide is not None:
                guides[page.title] = Path(page.guide)
    return guides


def merge_pages(sections: Sections,
                extensions: Iterable[Extension]) -> tuple[Sections, list[str]]:
    """The app's sections with every extension's pages placed in them.

    The input is left as it is. A page whose title is taken is skipped and
    reported, and so is one titled "Guide", the window's own dock (D166).
    One whose ``after`` isn't in its section goes at the end, and that's
    reported too.
    """
    merged: Sections = [(title, list(items)) for title, items in sections]
    taken = {name for _, items in merged for name, _, _ in items}
    problems: list[str] = []
    for extension in extensions:
        for page in extension.pages:
            if page.title == GUIDE_TITLE:
                problems.append(f"{extension.name}: the title {page.title!r} is the window's"
                                " own, the user guide's, so this page is skipped")
                continue
            if page.title in taken:
                problems.append(f"{extension.name}: a page named {page.title!r} already"
                                " exists, so this one is skipped")
                continue
            items = next((items for title, items in merged if title == page.section), None)
            if items is None:
                items = []
                merged.append((page.section, items))
            names = [name for name, _, _ in items]
            if page.after is not None and page.after not in names:
                problems.append(f"{extension.name}: {page.title!r} follows {page.after!r},"
                                " which isn't in its section, so it goes at the end")
            at = names.index(page.after) + 1 if page.after in names else len(items)
            items.insert(at, (page.title, page.icon, page.factory))
            taken.add(page.title)
    return merged, problems


def merge_commands(extensions: Iterable[Extension]
                   ) -> tuple[dict[str, Callable[[], None]], list[str]]:
    """Every extension's commands in one map, and every name refused. The
    first extension to use a name keeps it; the window refuses names it
    already uses itself (``MainWindow``)."""
    merged: dict[str, Callable[[], None]] = {}
    owner: dict[str, str] = {}
    problems: list[str] = []
    for extension in extensions:
        for name, run in extension.commands.items():
            if name in merged:
                problems.append(f"{extension.name}: the command {name!r} is already"
                                f" {owner[name]}'s, so this one is skipped")
                continue
            merged[name], owner[name] = run, extension.name
    return merged, problems


def merge_book(extensions: Iterable[Extension]
               ) -> tuple[BookSource | None, Grader | None, list[str]]:
    """The first extension's book and the first extension's grader (either
    may be None: Quant Hub's book, no grader), and every one refused."""
    book = grader = None
    book_owner = grader_owner = ""
    problems: list[str] = []
    for extension in extensions:
        if extension.book is not None:
            if book is None:
                book, book_owner = extension.book, extension.name
            else:
                problems.append(f"{extension.name}: today's book is already {book_owner}'s,"
                                " so this one is skipped")
        if extension.grader is not None:
            if grader is None:
                grader, grader_owner = extension.grader, extension.name
            else:
                problems.append(f"{extension.name}: the grader is already {grader_owner}'s,"
                                " so this one is skipped")
    return book, grader, problems


def merge_voices(extensions: Iterable[Extension]) -> tuple[list[VoiceSpec], list[str]]:
    """Every extension's voices, in order, and every name refused. The first
    extension to use a name keeps it; the desk refuses names it already
    speaks under itself (``DeskService.extend``)."""
    voices: list[VoiceSpec] = []
    owner: dict[str, str] = {}
    problems: list[str] = []
    for extension in extensions:
        for voice in extension.voices:
            if voice.name in owner:
                problems.append(f"{extension.name}: the voice {voice.name!r} is already"
                                f" {owner[voice.name]}'s, so this one is skipped")
                continue
            voices.append(voice)
            owner[voice.name] = extension.name
    return voices, problems


def extend_desk(core: Core, entry_points: Iterable[EntryPointLike] | None = None,
                ) -> tuple[list[Extension], list[str]]:
    """The extensions, loaded (none when they're switched off), with their
    voices added to ``core.desk``, and every problem found. ``app.py`` and
    the command lines call it once, before the first take; the caller shuts
    the extensions down after the core (``shut_down``)."""
    if not extensions_wanted(core.config):
        return [], []
    extensions, problems = load_extensions(core, entry_points)
    voices, refused = merge_voices(extensions)
    owner: dict[str, str] = {}
    for extension in extensions:
        for voice in extension.voices:
            owner.setdefault(voice.name, extension.name)
    taken = [f"{owner[name]}: a voice named {name!r} is already on the desk, so this one"
             " is skipped" for name in core.desk.extend(voices)]
    return extensions, [*problems, *refused, *taken]


def shut_down(extensions: Iterable[Extension]) -> None:
    """Each extension's ``shutdown``, guarded so one failure can't skip the
    rest."""
    for extension in extensions:
        try:
            extension.shutdown()
        except Exception:
            _logger.exception("error shutting down extension %s", extension.name)
