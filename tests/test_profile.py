"""Your profile (D129): read over its defaults, every problem reported and
its default kept, a missing file read as every default, and the template a
valid profile of the defaults."""

import json
import tomllib
from datetime import date
from pathlib import Path

import pytest

from quant_hub import profile as cli
from quant_hub.config import SETTINGS_ENV
from quant_hub.profile import FIELDS, TEMPLATE, as_json, as_text, load_profile


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "profile.toml"
    path.write_text(text, encoding="utf-8")
    return path


FULL = """\
schema = 1
[you]
call_me = "Sam"
experience = "experienced"
math = "graduate"
[goals]
in_your_words = "  Retire early, without a bad decade.  "
horizon_years = 25
needs = [{ by = 2028-06-01, what = "a house" }, { by = 2027-01-15, what = "tuition" }]
benchmark = "vt"
[accounts]
broker = "fidelity"
kinds = ["taxable", "roth", "taxable"]
positions_folder = "downloads/positions"
activity_folder = "~/activity"
[risk]
worst_fall = 0.3
bad_month_usd = 1500
max_name = 0.2
margin = true
shorting = false
options = "none"
[schedule]
timezone = "America/Chicago"
open_local = "08:30"
week_day = "sunday"
[agent]
tone = "blunt"
disclaimers = false
units = "percent"
teach = false
claims = true
standard_claims = ["book.return@21", "book.fall@63 >= 10%", "SPY.vol@5"]
[files]
thesis = "notes/thesis.md"
"""


def test_a_missing_profile_is_every_default_and_isnt_written(tmp_path):
    p = load_profile(tmp_path / "profile.toml")
    assert not p.exists and p.problems == ()
    assert p.defaults == {f"{s}.{k}" for s, keys in FIELDS.items() for k in keys}
    assert p["agent.tone"] == "measured" and p["risk.worst_fall"] is None
    assert p.thesis == (tmp_path / "thesis.md").resolve()
    assert not (tmp_path / "profile.toml").exists()


def test_every_field_reads_back_checked(tmp_path):
    p = load_profile(write(tmp_path, FULL))
    assert p.exists and p.problems == () and p.defaults == frozenset()
    assert p["you.call_me"] == "Sam" and p["you.math"] == "graduate"
    assert p["goals.in_your_words"] == "Retire early, without a bad decade."
    assert p["goals.needs"] == ({"by": date(2027, 1, 15), "what": "tuition"},
                                {"by": date(2028, 6, 1), "what": "a house"})  # by date
    assert p["goals.benchmark"] == "VT"
    assert p["accounts.kinds"] == ("taxable", "roth")
    assert p["accounts.positions_folder"] == (tmp_path / "downloads" / "positions").resolve()
    assert p["accounts.activity_folder"] == Path.home() / "activity"
    assert (p["risk.worst_fall"], p["risk.bad_month_usd"], p["risk.margin"]) == (0.3, 1500, True)
    assert p["schedule.week_day"] == "Sunday" and p["schedule.open_local"] == "08:30"
    assert p["agent.standard_claims"] == ("book.return@21", "book.fall@63>=10%", "SPY.vol@5")
    assert p.thesis == (tmp_path / "notes" / "thesis.md").resolve()


@pytest.mark.parametrize("text, fragment", [
    ('[you]\nexperience = "expert"\n', 'one of "new", "some", "experienced"'),
    ("[goals]\nhorizon_years = 0\n", "1 to 60"),
    ("[goals]\nhorizon_years = true\n", "1 to 60"),
    ('[goals]\nneeds = [{ by = 2027-01-15, what = "tuition", amount = 9000 }]\n',
     "and nothing else"),
    ('[goals]\nneeds = [{ by = "soon", what = "tuition" }]\n', "and nothing else"),
    ('[goals]\nbenchmark = "not a ticker"\n', "a ticker"),
    ('[accounts]\nkinds = ["brokerage"]\n', '"taxable"'),
    ("[risk]\nworst_fall = 30\n", "a fraction"),
    ("[risk]\nbad_month_usd = 99.5\n", "whole number of dollars"),
    ('[schedule]\ntimezone = "Mars/Olympus"\n', "time-zone name"),
    ('[schedule]\nopen_local = "9:30"\n', '"HH:MM"'),
    ('[schedule]\nweek_day = "Caturday"\n', "weekday"),
    ('[agent]\nstandard_claims = ["book.return"]\n', "claim forms"),
    ('[agent]\nstandard_claims = ["book.price@21"]\n', "claim forms"),
    ("[agent]\nteach = 1\n", "true or false"),
    ("[robots]\nok = true\n", "unknown section [robots]"),
    ('[you]\nnickname = "x"\n', "unknown setting 'nickname'"),
])
def test_each_problem_is_reported_and_keeps_the_default(tmp_path, text, fragment):
    p = load_profile(write(tmp_path, text))
    assert len(p.problems) == 1 and fragment in p.problems[0], p.problems
    assert p.values == load_profile(tmp_path / "none.toml").values


def test_good_fields_survive_a_bad_neighbour(tmp_path):
    p = load_profile(write(tmp_path, '[agent]\ntone = "blunt"\nunits = "yen"\n'))
    assert p["agent.tone"] == "blunt" and p["agent.units"] == "dollars"
    assert "agent.tone" not in p.defaults and "agent.units" in p.defaults
    assert len(p.problems) == 1


def test_a_file_that_isnt_toml_or_another_schema_says_so(tmp_path):
    p = load_profile(write(tmp_path, "[you\ncall_me = \n"))
    assert p.exists and "using every default" in p.problems[0]
    p = load_profile(write(tmp_path, 'schema = 2\n[you]\ncall_me = "Sam"\n'))
    assert "schema 2 isn't 1" in p.problems[0] and p["you.call_me"] == "Sam"


def test_the_template_is_a_profile_of_the_defaults():
    # Every line commented out, so it reads as the defaults with no problem;
    # uncommented, every example in it is valid too.
    assert tomllib.loads(TEMPLATE) == {"schema": 1, "you": {}, "goals": {}, "accounts": {},
                                       "risk": {}, "schedule": {}, "agent": {}, "files": {}}
    examples = "\n".join(line.lstrip("# ") if line.startswith("# ") and " = " in line
                         else line for line in TEMPLATE.splitlines())
    parsed = tomllib.loads(examples)
    assert set(parsed) - {"schema"} == set(FIELDS)
    for section, keys in FIELDS.items():
        assert set(parsed[section]) == set(keys), section


def test_the_template_names_every_field_and_no_other(tmp_path):
    examples = "\n".join(line.lstrip("# ") if line.startswith("# ") and " = " in line
                         else line for line in TEMPLATE.splitlines())
    p = load_profile(write(tmp_path, examples))
    assert p.problems == ()


def test_the_json_names_the_defaults_and_the_thesis(tmp_path):
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes" / "thesis.md").write_text("# mine\n", encoding="utf-8")
    doc = as_json(load_profile(write(tmp_path, '[files]\nthesis = "notes/thesis.md"\n')))
    assert doc["exists"] and doc["thesis"]["exists"] and "agent.tone" in doc["defaults"]
    assert json.loads(json.dumps(doc))["profile"]["goals"]["needs"] == []
    doc = as_json(load_profile(write(tmp_path, FULL)))
    assert doc["profile"]["goals"]["needs"][0] == {"by": "2027-01-15", "what": "tuition"}
    assert "(default)" in as_text(load_profile(tmp_path / "none.toml"))


def test_the_command_line_reads_the_profile_beside_the_settings(tmp_path, monkeypatch,
                                                                 capsys):
    monkeypatch.setenv(SETTINGS_ENV, str(tmp_path / "settings.toml"))
    assert cli.main(["--json"]) == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc["exists"] is False and doc["path"] == str(tmp_path / "profile.toml")
    assert not (tmp_path / "profile.toml").exists()          # reading writes nothing
    write(tmp_path, '[agent]\ntone = "loud"\n')
    assert cli.main([]) == 1                                  # a problem fails the check
    assert "tone" in capsys.readouterr().out
    assert cli.main(["--template"]) == 0
    assert capsys.readouterr().out == TEMPLATE
