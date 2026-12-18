"""The guide's place, anchors and links, without a display (H1, D166).

``quant_hub/guide.py`` is what the in-app guide knows without Qt: where
the guide is, and GitHub's address when it isn't there; the anchor GitHub
gives each heading; and where each kind of link goes (the plan's section
3). The viewer's own tests, offscreen, are in ``test_guide_viewer.py``.
"""

from pathlib import Path

from quant_hub import guide
from quant_hub.guide import (
    NOWHERE,
    Entry,
    Target,
    anchors,
    entry,
    heading,
    route,
    route_beside,
    shows_nothing,
    slug,
)

REPO = Path(__file__).resolve().parent.parent
GITHUB = "https://github.com/aadabathon/quanthub/blob/main"


# -- anchors ------------------------------------------------------------------
def test_slug_matches_githubs_anchors():
    assert slug("French's factors") == "frenchs-factors"
    assert slug("Every US stock's day") == "every-us-stocks-day"
    assert slug("Companies' profiles and filings") == "companies-profiles-and-filings"
    # A decision's heading, as the guide links it: the dash and the colon
    # go, and the spaces around the dash stay as two hyphens.
    assert (slug("D141 — The Description page (DES): a company at a glance (2026-12-02)")
            == "d141--the-description-page-des-a-company-at-a-glance-2026-12-02")
    assert slug("What-if") == "what-if" and slug("β on SPY") == "β-on-spy"


def test_a_taken_anchor_gets_the_next_free_number_as_on_github():
    assert anchors(["Notes", "Data", "Notes", "Notes"]) == ["notes", "data", "notes-1", "notes-2"]
    # "Notes-1" takes notes-1 first, so the second "Notes" can't have it.
    assert anchors(["Notes", "Notes-1", "Notes"]) == ["notes", "notes-1", "notes-2"]


# -- where it is ----------------------------------------------------------------
def test_the_guide_is_the_clones_docs_guide():
    assert guide.folder() == REPO / "docs" / "guide"
    assert (guide.folder() / guide.START).is_file()


def test_without_the_folder_the_guide_is_on_github(tmp_path):
    assert guide.folder(tmp_path) is None                 # an install without the clone
    (tmp_path / "docs" / "guide").mkdir(parents=True)
    assert guide.folder(tmp_path) is None                 # a folder with no start page
    (tmp_path / "docs" / "guide" / "README.md").write_text("# The user guide\n",
                                                           encoding="utf-8")
    assert guide.folder(tmp_path) == tmp_path / "docs" / "guide"
    assert guide.guide_url(guide.START) == f"{GITHUB}/docs/guide/README.md"
    assert (guide.guide_url("pages/markets.md", "heatmap")
            == f"{GITHUB}/docs/guide/pages/markets.md#heatmap")


# -- where each link goes (the plan's section 3) -----------------------------------
def test_an_anchor_stays_in_the_file():
    assert route("#daily-bars", "data.md") == Target("guide", "data.md", "daily-bars")


def test_another_guide_file_opens_in_the_viewer():
    assert route("../data.md#daily-bars", "pages/markets.md") == Target("guide", "data.md",
                                                                        "daily-bars")
    assert route("pages/book.md#what-if", "README.md") == Target("guide", "pages/book.md",
                                                                 "what-if")
    assert route("first-run.md", "README.md") == Target("guide", "first-run.md")
    assert route("labs.md", "pages/book.md") == Target("guide", "pages/labs.md")


def test_any_other_file_in_the_repository_opens_on_github_at_main():
    assert route("../../../quant_hub/models/garch.py", "pages/labs.md") == Target(
        "browser", url=f"{GITHUB}/quant_hub/models/garch.py")
    assert route("../../../DECISIONS.md#d143--x", "pages/markets.md") == Target(
        "browser", url=f"{GITHUB}/DECISIONS.md#d143--x")
    assert route("../../guide-plan.md", "pages/book.md") == Target(
        "browser", url=f"{GITHUB}/docs/guide-plan.md")
    assert route("../guide-plan.md", "README.md") == Target(
        "browser", url=f"{GITHUB}/docs/guide-plan.md")
    assert route("../../README.md", "README.md") == Target("browser", url=f"{GITHUB}/README.md")
    # Only Markdown renders in the viewer: anything else under the guide's
    # folder is GitHub's to show.
    assert route("notes.txt", "README.md") == Target("browser",
                                                     url=f"{GITHUB}/docs/guide/notes.txt")


def test_a_web_address_opens_in_the_browser():
    assert route("https://example.com/a#b", "README.md") == Target(
        "browser", url="https://example.com/a#b")
    assert route("http://example.com", "data.md").kind == "browser"


def test_anything_else_goes_nowhere():
    for link in ("mailto:you@example.com", "file:///C:/x.md", "C:/x.md", "", "#",
                 "../../../../outside.md", "/etc/passwd"):
        assert route(link, "pages/markets.md") == NOWHERE, link


# -- each page's entry (H2, D168) ------------------------------------------------
def test_a_pages_entry_is_its_heading_in_its_areas_file():
    assert entry("Heatmap") == Entry("pages/markets.md", "heatmap")
    assert entry("What-if") == Entry("pages/book.md", "what-if")
    assert entry("Earnings") == Entry("pages/companies.md", "earnings")
    assert entry("Data") == Entry("data.md", "the-data-page")
    assert entry("A page from an extension") is None
    pages = [page for _heading, area in guide.AREAS.values() for page in area]
    assert len(pages) == len(set(pages)) == 34            # and Data: 35


def test_shows_nothing_names_no_heading_and_github_gets_the_entrys():
    assert shows_nothing("heatmap") == "heatmap:shows-nothing"
    assert slug("Heatmap: shows nothing") != shows_nothing("heatmap")   # a slug has no colon
    assert heading(shows_nothing("the-data-page")) == "the-data-page"
    assert heading("heatmap") == "heatmap" and heading("") == ""


# -- links in an extension's own file (H3, D169) -----------------------------------
def test_an_extensions_file_links_only_beside_it_and_to_the_web(tmp_path):
    (tmp_path / "sub").mkdir()
    for name in ("guide.md", "more.md", "sub/deeper.md", "tool.py"):
        (tmp_path / name).write_text("# x\n", encoding="utf-8")
    current = tmp_path / "guide.md"
    beside = (tmp_path / "more.md").resolve().as_posix()
    assert route_beside("more.md#top", current) == Target("guide", beside, "top")
    assert route_beside("sub/deeper.md", current) == Target(
        "guide", (tmp_path / "sub" / "deeper.md").resolve().as_posix())
    assert route_beside("#here", current) == Target("guide", current.as_posix(), "here")
    assert route_beside("https://example.com/a", current) == Target(
        "browser", url="https://example.com/a")
    # Quant Hub doesn't know the extension's repository: the rest goes nowhere.
    for link in ("tool.py", "missing.md", "mailto:you@example.com", "/etc/x.md", "C:/x.md",
                 "", "#"):
        assert route_beside(link, current) == NOWHERE, link
