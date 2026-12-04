"""The roadmap links every plan, and its links resolve (D152).

ROADMAP.md is the one page that says what comes next. A plan under
``docs/`` that it doesn't link is work nobody will find in the order, and a
link that doesn't resolve sends a reader nowhere.
"""

import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ROADMAP = REPO / "ROADMAP.md"

# A Markdown link's target, without its #anchor. Bare anchors (#section) and
# web addresses are left out: only files in the repository are checked.
LINK = re.compile(r"\]\(([^)#\s]+)(?:#[^)]*)?\)")


def links(text: str) -> set[str]:
    return {target for target in LINK.findall(text) if "://" not in target}


def test_links_finds_files_and_skips_anchors_and_web_addresses():
    text = "[a](docs/x-plan.md#why) [b](https://example.com/y.md) [c](#top) ![d](docs/i.png)"
    assert links(text) == {"docs/x-plan.md", "docs/i.png"}


def test_every_plan_is_on_the_roadmap():
    linked = {(REPO / target).resolve() for target in links(ROADMAP.read_text(encoding="utf-8"))}
    plans = sorted((REPO / "docs").glob("*-plan.md"))
    assert plans, "no plans found under docs/"
    missing = [plan.name for plan in plans if plan.resolve() not in linked]
    assert not missing, f"plans not linked from ROADMAP.md: {missing}"


def test_the_roadmaps_links_resolve():
    broken = sorted(target for target in links(ROADMAP.read_text(encoding="utf-8"))
                    if not (REPO / target).exists())
    assert not broken, f"links in ROADMAP.md that don't resolve: {broken}"


def test_the_readme_and_agents_point_to_the_roadmap():
    for name in ("README.md", "AGENTS.md", "CLAUDE.md"):
        assert "ROADMAP.md" in links((REPO / name).read_text(encoding="utf-8")), name
