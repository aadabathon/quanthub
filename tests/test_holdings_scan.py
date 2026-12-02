"""The holdings scan (D131): read the profile's download folders, collect
what they hold, and refuse a commit that adds any of it.

Every download here is made up, in ``tmp_path``: symbols like ``FAKEA``,
masked ids, odd amounts. No test reads a real profile or real downloads.
"""

import ast
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

import quant_hub

REPO = Path(quant_hub.__file__).resolve().parent.parent
TOOL = REPO / "tools" / "holdings_scan.py"
_spec = importlib.util.spec_from_file_location("holdings_scan", TOOL)
scan = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(scan)

POSITIONS = ('Account Number,Symbol,Description,Quantity,Last Price,Current Value\n'
             'X9911,FAKEA,A MADE-UP FUND,12,48.31,"1,204.55"\n'
             'X9911,FAKEB,ANOTHER,3,87.20,261.60\n'
             'X9911,SPY,THE MARKET,1,99.10,99.10\n')
ACTIVITY = ("Run Date,Account,Action,Symbol,Amount\n"
            "11/03/2026,864201357,YOU BOUGHT,FAKEC,-4821.77\n")


def home(tmp_path: Path, monkeypatch, folders: bool = True) -> Path:
    """A profile beside a settings file, and its two download folders."""
    monkeypatch.setenv("QUANT_HUB_SETTINGS", str(tmp_path / "settings.toml"))
    (tmp_path / "downloads" / "port").mkdir(parents=True)
    (tmp_path / "downloads" / "activity").mkdir()
    (tmp_path / "downloads" / "port" / "positions.csv").write_text(POSITIONS, encoding="utf-8")
    (tmp_path / "downloads" / "activity" / "history.csv").write_text(ACTIVITY, encoding="utf-8")
    if folders:
        (tmp_path / "profile.toml").write_text(
            '[accounts]\npositions_folder = "downloads/port"\n'
            f'activity_folder = "{(tmp_path / "downloads" / "activity").as_posix()}"\n',
            encoding="utf-8")
    return tmp_path


def test_it_reads_the_folders_from_the_profile_beside_the_settings(tmp_path, monkeypatch):
    home(tmp_path, monkeypatch)
    assert scan.profile_path() == tmp_path / "profile.toml"
    assert scan.download_folders() == [(tmp_path / "downloads" / "port").resolve(),
                                       tmp_path / "downloads" / "activity"]


def test_it_collects_symbols_ids_and_amounts_and_skips_the_generic(tmp_path, monkeypatch):
    home(tmp_path, monkeypatch)
    symbols, accounts, numbers = scan.collected(scan.download_folders())
    assert symbols == {"FAKEA", "FAKEB", "FAKEC"}                 # SPY is generic
    assert {"X9911", "864201357"} <= accounts
    assert {"1204.55", "261.60", "4821.77"} <= numbers
    assert "99.10" not in numbers and "48.31" not in numbers        # under $100


def test_a_change_carrying_any_of_it_is_caught(tmp_path, monkeypatch):
    home(tmp_path, monkeypatch)
    found = scan.collected(scan.download_folders())
    for line, token in [("example: trim FAKEA by 5", "FAKEA"),
                        ("account X9911", "X9911"),
                        ("worth $1,204.55 today", "1204.55"),
                        ("a loss of 4821.77", "4821.77")]:
        assert token in scan.hits(line, *found, public=False), line
    assert scan.hits("example: trim MSFT by 5, FAKEAB, 11204.550", *found, public=False) == []


def test_public_adds_the_hygiene_marks_and_this_file_doesnt_match_itself():
    assert scan.hits("import qh_" + "personal", set(), set(), set(), public=True)
    assert scan.hits("as the " + "owner said", set(), set(), set(), public=False) == []
    source = TOOL.read_text(encoding="utf-8")
    assert scan.hits(source, set(), set(), set(), public=True) == []


def test_without_folders_it_says_so_and_lets_the_commit_through(tmp_path, monkeypatch,
                                                                 capsys):
    home(tmp_path, monkeypatch, folders=False)
    assert scan.download_folders() == []
    monkeypatch.setattr(scan, "staged_added", lambda: "trim FAKEA")
    assert scan.main(["--staged"]) == 0
    assert "no download folders" in capsys.readouterr().err


def test_the_staged_commit_is_refused_and_only_tokens_are_printed(tmp_path, monkeypatch,
                                                                   capsys):
    home(tmp_path, monkeypatch)
    repo = tmp_path / "repo"
    repo.mkdir()
    try:
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True, capture_output=True)
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("needs git")
    (repo / "notes.md").write_text("I hold FAKEB, about 261.60\n", encoding="utf-8")
    subprocess.run(["git", "add", "notes.md"], cwd=repo, check=True, capture_output=True)
    monkeypatch.chdir(repo)
    assert scan.main(["--staged"]) == 1
    err = capsys.readouterr().err
    assert "FAKEB" in err and "261.60" in err and "A MADE-UP FUND" not in err
    (repo / "notes.md").write_text("I hold MSFT\n", encoding="utf-8")
    subprocess.run(["git", "add", "notes.md"], cwd=repo, check=True, capture_output=True)
    assert scan.main(["--staged"]) == 0


def test_the_tool_needs_only_the_standard_library():
    # The hook runs it with -I, before anything is installed.
    tree = ast.parse(TOOL.read_text(encoding="utf-8"))
    roots = {alias.name.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.Import)
             for alias in node.names}
    roots |= {node.module.split(".")[0] for node in ast.walk(tree)
              if isinstance(node, ast.ImportFrom) and node.module and node.level == 0}
    assert roots <= set(sys.stdlib_module_names) | {"__future__"}, roots


def test_the_hook_runs_the_tool_on_the_staged_change():
    hook = (REPO / ".githooks" / "pre-commit").read_text(encoding="utf-8")
    assert hook.startswith("#!/bin/sh")
    assert "tools/holdings_scan.py --staged --public" in hook
    assert "git config core.hooksPath .githooks" in hook
    # Kept LF on every checkout: sh reads a carriage return as part of a word.
    assert ".githooks/* text eol=lf" in (REPO / ".gitattributes").read_text(encoding="utf-8")


def test_a_stray_carriage_return_doesnt_switch_a_check_off(monkeypatch, capsys):
    monkeypatch.setattr(scan, "download_folders", list)
    monkeypatch.setattr(scan, "staged_added", lambda: "import qh_" + "personal")
    assert scan.main(["--staged", "--public\r"]) == 1
    assert "private mark" in capsys.readouterr().err
