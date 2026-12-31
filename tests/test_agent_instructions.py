"""The agent's coding instructions load where they should (D206).

``CLAUDE.md`` imports ``AGENTS.md``, and each file in ``.claude/rules/``
loads only when the agent opens a file its ``paths`` match. A pattern that
matches nothing fails silently: the rule never loads, and nobody is told.
"""

import re
from pathlib import Path

import pytest

import quant_hub

REPO = Path(quant_hub.__file__).resolve().parent.parent
RULES = sorted((REPO / ".claude" / "rules").glob("*.md"))


def test_claude_md_imports_agents_md():
    assert (REPO / "CLAUDE.md").read_text(encoding="utf-8").splitlines()[0] == "@AGENTS.md"


def test_agents_md_points_to_every_rule_file():
    """For an agent that doesn't load rules by path."""
    text = (REPO / "AGENTS.md").read_text(encoding="utf-8")
    assert RULES
    for rule in RULES:
        assert f"`.claude/rules/{rule.name}`" in text, rule.name


@pytest.mark.parametrize("rule", RULES, ids=lambda p: p.stem)
def test_every_path_a_rule_names_matches_a_file(rule):
    front = rule.read_text(encoding="utf-8").split("---", 2)[1]
    patterns = re.findall(r'^  - "(.+)"$', front, re.MULTILINE)
    assert "paths:" in front and patterns
    for pattern in patterns:
        assert next(REPO.glob(pattern), None), f"{rule.name}: {pattern} matches nothing"
