"""The user guide covers every page, every Ctrl+K code, and its links
resolve (D150, D154).

The guide under ``docs/guide/`` says what each page needs and where to
fetch it. A page it doesn't name is one a user can't find the fix for, a
code it doesn't list can't be looked up, and a link that doesn't resolve
sends a reader nowhere. The suite runs with extensions off
(``conftest.py``), so the pages are Quant Hub's own.

The test can tell that a page is named, not that what's said is still
true: AGENTS.md's rule and review cover that.
"""

import re
from pathlib import Path

import pytest

from quant_hub.app import PAGE_ALIASES, _sections
from quant_hub.config import AppConfig
from quant_hub.core import build_core

REPO = Path(__file__).resolve().parent.parent
GUIDE = REPO / "docs" / "guide"
START = GUIDE / "README.md"
DATA = GUIDE / "data.md"

# A Markdown link's target and its optional #anchor. Web addresses and
# mail are left out: only the repository's own files are checked.
LINK = re.compile(r"\]\(([^)#\s]*)(?:#([^)\s]*))?\)")
HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*$", re.MULTILINE)
BRACKETED = re.compile(r"\s*\([^)]*\)")
NAMED_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")


@pytest.fixture(scope="module")
def pages(tmp_path_factory):
    """The pages the app registers, by name, on an empty store."""
    db = tmp_path_factory.mktemp("guide") / "store.db"
    core = build_core(AppConfig(db_path=db, ibkr_enabled=False))
    try:
        return [name for _section, entries in _sections(core) for name, _icon, _factory in entries]
    finally:
        core.shutdown()


def read_by(text: str) -> list[str]:
    """The page names in the "Read by" column of ``text``'s first table that
    has one. A note in brackets after a name is dropped, as is a link around
    it."""
    names, column = [], None
    for line in text.splitlines():
        if not line.startswith("|"):
            if names:
                break                           # the table has ended
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if column is None:
            if "Read by" in cells:
                column = cells.index("Read by")
            continue
        if set(cells[column]) <= set("-: "):
            continue                            # the row under the header
        cell = BRACKETED.sub("", NAMED_LINK.sub(r"\1", cells[column])).replace("**", "")
        names += [name.strip() for name in cell.split(",") if name.strip()]
    return names


def slug(heading: str) -> str:
    """A heading's anchor, as GitHub makes it: lower case, punctuation
    dropped, spaces to hyphens."""
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def anchors(path: Path) -> set[str]:
    return {slug(NAMED_LINK.sub(r"\1", h).replace("`", ""))
            for h in HEADING.findall(path.read_text(encoding="utf-8"))}


def broken_links(path: Path) -> list[str]:
    """Each relative link in ``path`` whose file, or heading, isn't there."""
    broken = []
    for target, anchor in LINK.findall(path.read_text(encoding="utf-8")):
        if "://" in target or target.startswith("mailto:"):
            continue
        linked = (path.parent / target).resolve() if target else path
        if not linked.exists():
            broken.append(f"{target}#{anchor}" if anchor else target)
        elif anchor and linked.suffix == ".md" and anchor not in anchors(linked):
            broken.append(f"{target}#{anchor}")
    return broken


# -- the parsers catch what they're for ---------------------------------
def test_read_by_takes_the_column_and_drops_notes_and_links():
    text = ("| Data | Needs | Read by |\n|---|---|---|\n"
            "| Bars | a key | Prices, Description (β on SPY), [Ratio](pages/markets.md#ratio) |\n"
            "| News | a key | **News**, Events |\n\n| Other | Read by |\n|---|---|\n| x | Desk |\n")
    assert read_by(text) == ["Prices", "Description", "Ratio", "News", "Events"]


def test_slug_matches_githubs_anchors():
    assert slug("French's factors") == "frenchs-factors"
    assert slug("Every US stock's day") == "every-us-stocks-day"
    assert slug("Companies' profiles and filings") == "companies-profiles-and-filings"


def test_broken_links_finds_a_missing_file_and_a_missing_heading(tmp_path):
    (tmp_path / "there.md").write_text("# Here it is\n", encoding="utf-8")
    page = tmp_path / "page.md"
    page.write_text("# Top\n[a](there.md) [b](there.md#here-it-is) [c](there.md#gone) "
                    "[d](missing.md) [e](#top) [f](#nowhere) [g](https://example.com/x.md)\n",
                    encoding="utf-8")
    assert broken_links(page) == ["there.md#gone", "missing.md", "#nowhere"]


# -- the guide -----------------------------------------------------------
def test_the_app_registers_quant_hubs_own_pages(pages):
    assert len(pages) == len(set(pages)) == 32


def test_every_page_is_read_by_a_row_of_data_md(pages):
    named = set(read_by(DATA.read_text(encoding="utf-8")))
    missing = [page for page in pages if page not in named]
    assert not missing, f"pages no row of docs/guide/data.md reads: {missing}"


def test_every_name_in_data_mds_read_by_is_a_page(pages):
    unknown = sorted(set(read_by(DATA.read_text(encoding="utf-8"))) - set(pages))
    assert not unknown, f"names in data.md's Read by that aren't pages: {unknown}"


def test_the_start_page_lists_every_page(pages):
    text = START.read_text(encoding="utf-8")
    missing = [page for page in pages if f"- **{page}:**" not in text]
    assert not missing, f"pages not listed on docs/guide/README.md: {missing}"


def test_every_ctrl_k_code_is_on_the_start_page():
    text = START.read_text(encoding="utf-8")
    missing = [code for code, page in PAGE_ALIASES.items()
               if not re.search(rf"^\| `{re.escape(code)}` \| {re.escape(page)} \|$", text,
                                re.MULTILINE)]
    assert not missing, f"Ctrl+K codes not listed with their page: {missing}"


def test_the_guides_links_resolve():
    files = sorted(GUIDE.rglob("*.md"))
    assert {START, DATA, GUIDE / "first-run.md"} <= set(files)
    broken = {str(f.relative_to(REPO)): b for f in files if (b := broken_links(f))}
    assert not broken, f"links in the guide that don't resolve: {broken}"


def test_the_readme_points_to_the_guide():
    text = (REPO / "README.md").read_text(encoding="utf-8")
    assert "docs/guide/README.md" in {target for target, _ in LINK.findall(text)}
