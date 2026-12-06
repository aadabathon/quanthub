"""The user guide covers every page, every Ctrl+K code and every command,
its links resolve, and the README links every page's entry (D150, D154,
D155, D157, D158, D160).

The guide under ``docs/guide/`` says what each page needs and where to
fetch it. A page it doesn't name is one a user can't find the fix for, a
code it doesn't list can't be looked up, and a link that doesn't resolve
sends a reader nowhere. The suite runs with extensions off
(``conftest.py``), so the pages are Quant Hub's own.

Each area's entries under ``pages/`` are checked (``AREAS``): G2 wrote the
markets, G3 the companies, G4a the book and G4b the labs. With the labs,
every page has an entry: the Data page's is in ``data.md``, beside the
data it shows.

The test can tell that a page is named, not that what's said is still
true: AGENTS.md's rule and review cover that. What each page says on an
empty store is checked apart, in ``test_guide_empty_states.py``.
"""

import importlib
import io
import re
from contextlib import redirect_stdout
from pathlib import Path

import pytest

from quant_hub.app import PAGE_ALIASES, _sections
from quant_hub.config import AppConfig
from quant_hub.core import build_core

REPO = Path(__file__).resolve().parent.parent
GUIDE = REPO / "docs" / "guide"
START = GUIDE / "README.md"
DATA = GUIDE / "data.md"
COMMANDS = GUIDE / "commands.md"

# The areas: each file under pages/, the start page's heading for its
# area, and its pages in the start page's order. The one page in none of
# them is Data, whose entry is data.md's (DATA_PAGE).
AREAS = {
    "markets.md": ("Markets and prices",
                   ("Markets", "Movers", "Heatmap", "Prices", "Return histogram", "Overlay",
                    "Regression", "Ratio")),
    "companies.md": ("Companies",
                     ("Description", "Financials", "Earnings matrix", "Filings", "Dividends",
                      "Short interest", "Insiders", "Events", "News", "Valuation")),
    "book.md": ("The book",
                ("Dashboard", "Desk", "Portfolio", "Trades", "What-if", "Hedge Lab")),
    "labs.md": ("The labs",
                ("Simulator", "Options Lab", "GARCH Lab", "Volatility Lab", "Kalman Lab",
                 "Markov Lab", "Research")),
}
DATA_PAGE = ("Data", "The Data page")
PARTS = ("**For:**", "**Needs:**", "**Using it:**", "**Reading it:**", "**Shows nothing?**")
# The command lines a user runs: each top-level module with a main and a
# __main__ guard, but not the app itself.
COMMAND_LINES = sorted(
    path.stem for path in (REPO / "quant_hub").glob("*.py")
    if path.stem not in ("__main__", "app") and 'if __name__ == "__main__"' in path.read_text(
        encoding="utf-8"))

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


def sections(text: str, level: int = 2) -> dict[str, str]:
    """Each heading of ``level`` (``## Name``) and the text under it, up to
    the next heading of that level or higher."""
    found, name, lines = {}, None, []
    for line in text.splitlines():
        match = re.match(r"^(#{1,6})\s+(.+?)\s*$", line)
        if match and len(match.group(1)) <= level:
            if name is not None:
                found[name] = "\n".join(lines)
            name, lines = (match.group(2), []) if len(match.group(1)) == level else (None, [])
            continue
        if name is not None:
            lines.append(line)
    if name is not None:
        found[name] = "\n".join(lines)
    return found


def area_pages(text: str, heading: str) -> list[str]:
    """The pages the start page lists under its bold ``heading``."""
    block = text.split(f"**{heading}**", 1)[1].split("\n\n", 1)[0]
    return re.findall(r"^- \*\*(.+?):\*\*", block, re.MULTILINE)


def help_flags(module, args: list[str]) -> tuple[str, set[str]]:
    """What ``python -m quant_hub.<module> <args> --help`` prints, and the
    flags it lists."""
    with redirect_stdout(io.StringIO()) as out, pytest.raises(SystemExit):
        module.main([*args, "--help"])
    text = out.getvalue()
    return text, set(re.findall(r"(?<![\w-])--[a-z][a-z-]*", text)) - {"--help"}


def command_words(name: str) -> dict[str, set[str]]:
    """Each subcommand of ``quant_hub.<name>`` ("" for the command itself)
    and the flags its --help lists."""
    module = importlib.import_module(f"quant_hub.{name}")
    top, flags = help_flags(module, [])
    words = {"": flags}
    subs = re.search(r"\{([a-z,-]+)\}", top)
    for sub in subs.group(1).split(",") if subs else ():
        words[sub] = help_flags(module, [sub])[1]
    return words


def code_words(text: str) -> set[str]:
    """The words and flags inside ``text``'s inline code, where the guide
    writes a command's parts; an example block alone doesn't count."""
    spans = re.findall(r"`([^`\n]+)`", text)
    return {word for span in spans for word in re.findall(r"--[a-z][a-z-]*|[a-z][a-z-]*", span)}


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


def test_sections_split_on_the_level_and_stop_at_a_higher_heading():
    text = "# Top\n## A\na1\n### A.x\nax\n## B\nb1\n# Next\nn\n"
    assert sections(text) == {"A": "a1\n### A.x\nax", "B": "b1"}


def test_area_pages_reads_one_bold_block():
    text = "**One**\n- **A:** a\n- **B b:** b\n\n**Two**\n- **C:** c\n"
    assert area_pages(text, "One") == ["A", "B b"]


def test_command_words_reads_subcommands_and_flags(capsys):
    words = command_words("desk")
    assert {"status", "whatif", "changes"} <= set(words)
    assert {"--trade", "--snapshot", "--json"} <= words["whatif"] and "--since" in words["changes"]
    assert command_words("news")[""] >= {"--days", "--watchlist", "--json"}
    capsys.readouterr()
    example = "- `view [--snapshot N]`: a snapshot\n```\ndesk record --scored\n```\n"
    assert code_words(example) == {"view", "--snapshot"}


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


def test_each_written_areas_pages_are_the_start_pages(pages):
    text = START.read_text(encoding="utf-8")
    for file, (heading, area) in AREAS.items():
        assert area_pages(text, heading) == list(area), f"{file}: the start page's {heading}"
        assert set(area) <= set(pages), f"{file}: not pages: {sorted(set(area) - set(pages))}"


def test_every_page_has_an_entry(pages):
    in_areas = [page for _heading, area in AREAS.values() for page in area]
    assert len(in_areas) == len(set(in_areas)), "a page is in two areas"
    assert sorted(set(pages) - set(in_areas)) == [DATA_PAGE[0]], "pages with no area"
    assert DATA_PAGE[1] in sections(DATA.read_text(encoding="utf-8")), "data.md: no Data page"


def test_every_page_in_a_written_area_has_an_entry_in_five_parts():
    for file, (_heading, area) in AREAS.items():
        entries = sections((GUIDE / "pages" / file).read_text(encoding="utf-8"))
        missing = [page for page in area if page not in entries]
        assert not missing, f"pages with no entry in docs/guide/pages/{file}: {missing}"
        for page in area:
            entry = entries[page]
            at = [entry.find(part) for part in PARTS]
            assert -1 not in at and at == sorted(at), f"{file}, {page}: the five parts, in order"
            needs = entry[at[1]:at[2]]
            assert "../data.md#" in needs, f"{file}, {page}: Needs links no row of data.md"
            codes = [code for code, name in PAGE_ALIASES.items() if name == page]
            absent = [code for code in codes if f"`{code}`" not in entry.split("**For:**")[0]]
            assert not absent, f"{file}, {page}: Ctrl+K codes not under its name: {absent}"


def test_the_commands_page_has_every_command_subcommand_and_flag(capsys):
    assert len(COMMAND_LINES) == 9 and "desk" in COMMAND_LINES
    entries = sections(COMMANDS.read_text(encoding="utf-8"))
    for name in COMMAND_LINES:
        assert name in entries, f"docs/guide/commands.md has no section for quant_hub.{name}"
        written = code_words(entries[name])
        for sub, flags in command_words(name).items():
            assert not sub or sub in written, f"commands.md, {name}: no {sub}"
            absent = sorted(flags - written)
            assert not absent, f"commands.md, {name} {sub}: flags not listed: {absent}"
    capsys.readouterr()


def test_the_guides_links_resolve():
    files = sorted(GUIDE.rglob("*.md"))
    assert {START, DATA, GUIDE / "first-run.md", COMMANDS,
            *(GUIDE / "pages" / f for f in AREAS)} <= set(files)
    broken = {str(f.relative_to(REPO)): b for f in files if (b := broken_links(f))}
    assert not broken, f"links in the guide that don't resolve: {broken}"


def test_the_readme_points_to_the_guide():
    text = (REPO / "README.md").read_text(encoding="utf-8")
    assert "docs/guide/README.md" in {target for target, _ in LINK.findall(text)}


def test_the_readme_links_every_pages_entry(pages):
    readme = REPO / "README.md"
    linked = set(LINK.findall(readme.read_text(encoding="utf-8")))
    entries = {page: (f"docs/guide/pages/{file}", slug(page))
               for file, (_heading, area) in AREAS.items() for page in area}
    entries[DATA_PAGE[0]] = ("docs/guide/data.md", slug(DATA_PAGE[1]))
    missing = [page for page in pages if entries.get(page) not in linked]
    assert not missing, f"pages whose guide entry README.md doesn't link: {missing}"
    broken = broken_links(readme)
    assert not broken, f"links in README.md that don't resolve: {broken}"
