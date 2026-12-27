"""The user guide's place, its anchors, each page's entry and where each
of its links goes (D163, D166, D168, D169).

The window shows the guide in a dock (``gui/guide_viewer.py``). This
module is what that dock needs to know without Qt, so the app and the
tests share it and it's tested without a display, as ``extensions.py`` is.

**Where it is.** The guide is the Markdown under ``docs/guide/`` in the
repository. ``pip install -e`` (the README's only install) leaves the
package in the clone, so the folder sits beside the installed
``quant_hub``, and ``folder()`` finds it there. It's read again each time
a file is opened, so an edit to the guide shows at once.

A copy installed without the clone has no ``docs/``: ``folder()`` is then
``None``, and the window opens the same file and heading on GitHub
instead (``guide_url``). GitHub gives its headings the same anchors, so
the heading is still found. If Quant Hub is ever installed without a
clone, moving the guide into the package is the step to take then (the
plan's section 4).

**Anchors.** Qt names no heading, so the viewer gives each one the anchor
GitHub gives it (``anchors``), and the guide's links, written for GitHub,
land where they do there. ``slug`` is GitHub's rule: lower case, then
everything but letters, digits, underscores, hyphens and spaces dropped,
then each space a hyphen. "French's factors" is ``frenchs-factors``. A
slug already used higher in the same file gets ``-1``, then ``-2``.

**Links** (``route``). A link is read as the guide's file wrote it,
relative to that file. Where it goes:
- ``#daily-bars``: the same file, at that heading;
- ``../data.md#daily-bars``, a Markdown file under ``docs/guide/``: that
  file in the viewer, at that heading;
- any other path in the repository, such as
  ``../../../quant_hub/models/garch.py``, ``../../../DECISIONS.md#d143--…``
  or ``../../guide-plan.md``: that file on GitHub, at ``main``, in the
  browser;
- an ``https://`` or ``http://`` address: the browser;
- anything else, such as ``mailto:``, another scheme, or a path that
  climbs out of the repository: nowhere. The viewer logs it.

Why GitHub for the repository's other files, not the file on disk: a
copy installed without the clone has no files, and on Windows opening a
``.py`` through the system runs it, since the Python launcher is its
default program. GitHub renders ``DECISIONS.md`` and the plans with the
anchors the guide's links use. The cost: it needs the network, and
``main`` can be ahead of the installed code. Quant Hub has no release
tags, so there's no version to link to instead.

**Each page's entry** (``entry``, D168). A page's entry is the heading
``## <page>`` in its area's file under ``pages/`` (``AREAS``), so its
anchor is the slug of its name: the Heatmap's is
``pages/markets.md#heatmap``. The Data page's is in ``data.md``, beside
the data it shows: ``data.md#the-data-page`` (``DATA_PAGE``). A page in
neither, an extension's, has no entry. A new page needs its place in
``AREAS``, in the same pull request as its entry: ``tests/test_guide.py``
fails without either.

**"Shows nothing?"** Each entry's last part opens with that bold line,
which F1 opens at on an empty page. It isn't a heading, so it has no
anchor on GitHub: the viewer names it itself, ``shows_nothing(anchor)``,
the entry's anchor with ``:shows-nothing`` after it. A slug never has a
colon, so no heading can take that name. On GitHub there's no such
anchor, so the fallback opens the entry's heading instead.

**An extension's entry** (H3, D169). An extension's page may name a
Markdown file it ships (``PageSpec.guide``). The viewer names that file
by its absolute path, where Quant Hub's own are named from the guide's
folder, so the two never mix. Its links go by ``route_beside``: a
Markdown file beside it that's there opens in the viewer, a web address
in the browser, and anything else nowhere, since Quant Hub doesn't know
the extension's repository.
"""

from __future__ import annotations

import posixpath
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

#: The public repository, the one the README's "Getting started" clones.
REPOSITORY = "https://github.com/aadabathon/quanthub"
#: The branch links open at: Quant Hub has no release tags to pin to.
BRANCH = "main"
#: The guide's folder, from the repository's root.
FOLDER = "docs/guide"
#: Its start page, from the guide's folder.
START = "README.md"
#: The window's dock. No page may take this title (``extensions.merge_pages``).
TITLE = "Guide"
#: The areas: each file under ``pages/``, the start page's heading for its
#: area, and its pages in the start page's order. The one page in none of
#: them is Data, whose entry is data.md's (``DATA_PAGE``).
AREAS = {
    "markets.md": ("Markets and prices",
                   ("Markets", "Movers", "IPO", "Heatmap", "Screener", "World", "Chart",
                    "Prices", "Return histogram", "Overlay", "Regression", "Ratio")),
    "companies.md": ("Companies",
                     ("Description", "Financials", "Earnings matrix", "Earnings", "Filings",
                      "Filing compare", "Dividends", "Short interest", "Insiders", "Holders",
                      "Events", "News", "Valuation")),
    "book.md": ("The book",
                ("Dashboard", "Desk", "Alerts", "Portfolio", "Trades", "What-if",
                 "Hedge Lab")),
    "labs.md": ("The labs",
                ("Simulator", "Options Lab", "GARCH Lab", "Volatility Lab", "Kalman Lab",
                 "Markov Lab", "Research")),
}
#: The Data page, and the heading of its entry in data.md.
DATA_PAGE = ("Data", "The Data page")
#: The guide's other files Ctrl+K opens, each under its name there
#: ("Guide: the first run"); "Guide" alone opens the start page.
FILES = {"the first run": "first-run.md", "what feeds what": "data.md",
         "the commands": "commands.md"}
#: The bold lead of each entry's last part.
SHOWS_NOTHING = "Shows nothing?"

# The clone's root, when the package is installed from it with pip -e:
# quant_hub/guide.py -> quant_hub/ -> the root.
_ROOT = Path(__file__).resolve().parent.parent
# A heading's anchor drops everything but these (GitHub's rule).
_NOT_IN_SLUG = re.compile(r"[^\w\- ]")
# After an entry's anchor, the name of its "Shows nothing?" line: a colon is
# never in a slug, so no heading has it.
_LINE = ":shows-nothing"


def folder(root: Path = _ROOT) -> Path | None:
    """The guide's folder in the clone at ``root``, or ``None`` when it
    isn't there: Quant Hub installed without its clone."""
    path = root / FOLDER
    return path if (path / START).is_file() else None


def github_url(path: str, anchor: str = "") -> str:
    """``path``, from the repository's root, on GitHub at ``main``, and at
    the heading ``anchor`` when there is one."""
    return f"{REPOSITORY}/blob/{BRANCH}/{path}" + (f"#{anchor}" if anchor else "")


def guide_url(file: str, anchor: str = "") -> str:
    """The guide's ``file`` (from the guide's folder, such as
    ``pages/markets.md``) on GitHub, at ``anchor``."""
    return github_url(f"{FOLDER}/{file}", anchor)


def slug(heading: str) -> str:
    """A heading's anchor, as GitHub makes it: lower case, punctuation
    dropped, spaces to hyphens. ``"What-if"`` is ``what-if``, and
    ``"Every US stock's day"`` is ``every-us-stocks-day``. ``\\w`` keeps
    letters and digits of every script, as GitHub does: ``β`` stays."""
    return _NOT_IN_SLUG.sub("", heading.strip().lower()).replace(" ", "-")


def anchors(headings: Iterable[str]) -> list[str]:
    """Each of a file's headings' anchors, in order. A slug that's taken
    gets ``-1``, ``-2`` and so on, the first number whose anchor is free,
    as GitHub does: two "Notes" are ``notes`` and ``notes-1``."""
    count: dict[str, int] = {}
    found = []
    for heading in headings:
        base = anchor = slug(heading)
        while anchor in count:
            count[base] += 1
            anchor = f"{base}-{count[base]}"
        count[anchor] = 0
        found.append(anchor)
    return found


@dataclass(frozen=True)
class Entry:
    """A page's entry: the guide's ``file`` (from its folder, or for an
    extension's page its own file's absolute path) and the ``anchor`` of
    the entry's heading."""

    file: str
    anchor: str


def entry(page: str) -> Entry | None:
    """The page's entry, or ``None`` for a page the guide has none for (an
    extension's)."""
    if page == DATA_PAGE[0]:
        return Entry("data.md", slug(DATA_PAGE[1]))
    for file, (_heading, pages) in AREAS.items():
        if page in pages:
            return Entry(f"pages/{file}", slug(page))
    return None


def shows_nothing(anchor: str) -> str:
    """The name the viewer gives the "Shows nothing?" line of the entry
    whose heading is ``anchor`` (the module docstring)."""
    return f"{anchor}{_LINE}"


def heading(anchor: str) -> str:
    """The heading ``anchor`` belongs to: itself, or for a "Shows nothing?"
    line its entry's heading, which GitHub can open."""
    return anchor.removesuffix(_LINE)


@dataclass(frozen=True)
class Target:
    """Where a link goes (``route``).

    - ``kind="guide"``: the guide's ``file`` (from the guide's folder), in
      the viewer, at the heading ``anchor`` ("" for its top);
    - ``kind="browser"``: ``url``, a GitHub address or a web address;
    - ``kind="none"``: nowhere.
    """

    kind: str
    file: str = ""
    anchor: str = ""
    url: str = ""


NOWHERE = Target("none")


def route(link: str, current: str) -> Target:
    """Where ``link``, as written in the guide's file ``current`` (from the
    guide's folder, such as ``pages/markets.md``), goes. The module
    docstring lists the cases."""
    if link.startswith(("https://", "http://")):
        return Target("browser", url=link)
    target, _, anchor = link.partition("#")
    if ":" in target:                       # mailto:, file:, C:/..., any scheme
        return NOWHERE
    if not target:
        return Target("guide", current, anchor) if anchor else NOWHERE
    path = posixpath.normpath(posixpath.join(FOLDER, posixpath.dirname(current), target))
    if path == ".." or path.startswith(("../", "/")):
        return NOWHERE                      # out of the repository
    if path.startswith(f"{FOLDER}/") and path.endswith(".md"):
        return Target("guide", path[len(FOLDER) + 1:], anchor)
    return Target("browser", url=github_url(path, anchor))


def route_beside(link: str, current: Path) -> Target:
    """Where ``link``, written in an extension's guide file ``current`` (an
    absolute path), goes: a web address to the browser; a relative link to
    a Markdown file that's there, from ``current``'s folder, to the viewer,
    named by its absolute path; anything else nowhere."""
    if link.startswith(("https://", "http://")):
        return Target("browser", url=link)
    target, _, anchor = link.partition("#")
    if ":" in target or target.startswith("/"):
        return NOWHERE                      # a scheme, or a path not beside the file
    if not target:
        return Target("guide", current.as_posix(), anchor) if anchor else NOWHERE
    path = (current.parent / target).resolve()
    if path.suffix.lower() == ".md" and path.is_file():
        return Target("guide", path.as_posix(), anchor)
    return NOWHERE
