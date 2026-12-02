"""The agent's routines and brief can't drift from the code (D130).

``TRADING_CHAT.md`` and every ``.claude/skills/*/SKILL.md`` tell an agent
which commands to run and which profile fields to follow. Each command
line they name must be a real module with a ``main``, its subcommand a
real one (asked of the command's own parser), and each flag one its source
declares. Each profile field they name must be in the schema
(``quant_hub/profile.py``). So the brief can't promise what the code
doesn't do.
"""

import importlib
import inspect
import re
from pathlib import Path

import pytest

import quant_hub
from quant_hub.profile import FIELDS

REPO = Path(quant_hub.__file__).resolve().parent.parent
SKILLS = sorted((REPO / ".claude" / "skills").glob("*/SKILL.md"))
DOCS = [REPO / "TRADING_CHAT.md", *SKILLS]
ROUTINES = {"setup", "morning", "week", "consider", "review", "scorecard"}
COMMAND = re.compile(r"py -3\.12 -m quant_hub\.(\w+)([^`|\n]*)")
FLAG = re.compile(r"(?<![\w-])--[a-z][a-z-]*")
FIELD = re.compile(r"\[(" + "|".join(FIELDS) + r")\]\s+`?(\w+)"
                   r"|`(" + "|".join(FIELDS) + r")\.(\w+)`")


def commands() -> list[tuple[str, str, str]]:
    """(document, module, the rest of the line) for each command named."""
    found = []
    for doc in DOCS:
        for match in COMMAND.finditer(doc.read_text(encoding="utf-8")):
            found.append((doc.relative_to(REPO).as_posix(), match.group(1), match.group(2)))
    return found


def test_the_routines_and_the_brief_are_there():
    assert (REPO / "TRADING_CHAT.md").is_file()
    assert {path.parent.name for path in SKILLS} == ROUTINES
    brief = (REPO / "TRADING_CHAT.md").read_text(encoding="utf-8")
    for name in ROUTINES:
        assert f"`/{name}`" in brief, name


@pytest.mark.parametrize("skill", SKILLS, ids=lambda p: p.parent.name)
def test_each_skill_names_itself_and_starts_from_the_brief(skill):
    text = skill.read_text(encoding="utf-8")
    head = text.split("---", 2)[1]
    assert f"name: {skill.parent.name}" in head and "description: " in head
    assert "TRADING_CHAT.md" in text
    if skill.parent.name != "setup":
        assert "quant_hub.profile --json" in text


def test_every_command_named_is_real():
    found = commands()
    assert len(found) > 30, "the pattern should find the brief's table and every skill's steps"
    for doc, module_name, rest in found:
        module = importlib.import_module(f"quant_hub.{module_name}")
        assert hasattr(module, "main"), f"{doc}: quant_hub.{module_name} has no command line"
        source = inspect.getsource(module)
        for flag in FLAG.findall(rest):
            assert f'"{flag}"' in source, f"{doc}: quant_hub.{module_name} has no {flag}"


def test_every_subcommand_named_is_one_its_parser_takes(capsys):
    for doc, module_name, rest in commands():
        module = importlib.import_module(f"quant_hub.{module_name}")
        if "add_subparsers" not in inspect.getsource(module):
            continue
        words = rest.strip().strip("[]").split()
        if not words or not re.fullmatch(r"[a-z][a-z-]*", words[0]):
            continue
        with pytest.raises(SystemExit) as exited:
            module.main([words[0], "--help"])
        assert exited.value.code == 0, f"{doc}: quant_hub.{module_name} {words[0]} isn't a command"
    capsys.readouterr()


def test_the_check_catches_a_command_that_isnt_real(capsys):
    from quant_hub import desk
    with pytest.raises(SystemExit) as exited:
        desk.main(["summary", "--help"])
    assert exited.value.code == 2
    capsys.readouterr()
    assert not FLAG.findall("e.g. -m and well-known")      # prose isn't a flag
    assert FLAG.findall('--trade "SYM ±units" --json') == ["--trade", "--json"]


def test_every_profile_field_named_is_in_the_schema():
    named = set()
    for doc in DOCS:
        for match in FIELD.finditer(doc.read_text(encoding="utf-8")):
            section, key = (match.group(1), match.group(2)) if match.group(1) else (
                match.group(3), match.group(4))
            assert key in FIELDS[section], f"{doc.name}: [{section}] {key} isn't in the profile"
            named.add(f"{section}.{key}")
    # The pattern finds them: the bracketed form and the dotted one.
    assert {"agent.claims", "schedule.week_day", "accounts.positions_folder",
            "files.thesis"} <= named and len(named) >= 8
