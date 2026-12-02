"""How you want the agent to work for you: your profile (D129).

    python -m quant_hub.profile [--json] [--template]

``profile.toml`` sits beside ``settings.toml`` in the state folder
(``~/.quant_hub``, or the folder of the file ``QUANT_HUB_SETTINGS`` names),
outside git. The agent's routines read it through this command, so one set
of routines serves anyone: what to call you, how much to explain, your
goals in your words, your schedule, how blunt to be. ``/setup`` writes it
by interviewing you; you can edit it by hand.

**What it never holds:** holdings, balances, loan amounts or account
numbers. The desk reads what you hold from your broker's files, and this
file is only how you want to work. ``[risk]`` is what you've said you'd
accept: context the agent argues with, never a rule it enforces (no rule
sets, and no orders, ever).

**Read as settings are read** (D34). Every field is optional. An unknown
section or key, a wrong type, or a value out of range is a problem: it's
reported, and that field keeps its default. A missing file reads as
``exists: false`` with every default, and the routines then offer
``/setup``. A bad file never stops anything. Reading it changes nothing.

**Schema 1:**

| field | type, and default | what reads it |
|---|---|---|
| ``schema`` | 1 | this check |
| ``[you] call_me`` | text, ``""`` (then "you") | every brief |
| ``[you] experience`` | ``new``, ``some`` or ``experienced``; ``some`` | how much a brief explains |
| ``[you] math`` | ``school``, ``calculus`` or ``graduate``; ``calculus`` | how far a derivation goes |
| ``[goals] in_your_words`` | text, ``""`` | the weekly judgment; the case against a trade |
| ``[goals] horizon_years`` | 1 to 60; 10 | the same |
| ``[goals] needs`` | a list of ``{ by = <date>, what = "..." }``: dated needs for cash, no amounts | the same |
| ``[goals] benchmark`` | a symbol; ``SPY`` | every comparison |
| ``[accounts] broker`` | ``fidelity``, ``ibkr`` or ``other``; ``other`` | the download steps a routine gives |
| ``[accounts] kinds`` | a list of ``taxable``, ``traditional``, ``roth``, ``hsa``, ``other``; never names or numbers | tax notes |
| ``[accounts] positions_folder``, ``activity_folder`` | folders, unset | where a routine looks for your downloads |
| ``[risk] worst_fall`` | a fraction (0, 1], unset | a fall you'd sit through |
| ``[risk] bad_month_usd`` | whole dollars, unset | a bad month you'd accept |
| ``[risk] max_name`` | a fraction (0, 1], unset | the largest single name |
| ``[risk] margin``, ``shorting`` | true or false; false | |
| ``[risk] options`` | ``none``, ``defined`` or ``any``; ``defined`` | |
| ``[schedule] timezone`` | an IANA time-zone name; ``America/New_York`` | the morning routine |
| ``[schedule] open_local`` | ``HH:MM`` in that zone; ``09:30`` | the same |
| ``[schedule] week_day`` | a weekday; ``Saturday`` | the weekly routine |
| ``[agent] tone`` | ``blunt`` or ``measured``; ``measured`` | every brief |
| ``[agent] disclaimers`` | true or false; true (one line: the numbers are models, the call is yours) | every brief |
| ``[agent] units`` | ``dollars`` or ``percent``; ``dollars`` | every brief |
| ``[agent] teach`` | true or false; true (each voice's one assumption, and its paper) | every brief |
| ``[agent] claims`` | true or false; true (the agent's own scored claims) | the morning and weekly routines |
| ``[agent] standard_claims`` | claim forms; ``book.return@21`` and ``book.fall@63>=10%`` | the same |
| ``[files] thesis`` | a file beside the profile; ``thesis.md`` | every routine, when it bears on a call |

A claim form is a target and a horizon in sessions, ``book.return@21``,
and for an event a threshold, ``book.fall@63>=10%``: the forms the desk
scores (D96, D104).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from quant_hub.config import default_settings_path
from quant_hub.console import safe_console

SCHEMA = 1
FILE = "profile.toml"
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_CLAIM = re.compile(r"[A-Za-z0-9^_]+\.(return|vol|fall)@[1-9]\d{0,3}(>=\d{1,2}(\.\d+)?%)?")
_SYMBOL = re.compile(r"[A-Z0-9.^-]{1,12}")


# ------------------------------------------------------------ the checks
def _text(value: Any, _: Path) -> str:
    if not isinstance(value, str):
        raise ValueError("must be text in quotes")
    return value.strip()


def _choice(*options: str):
    def check(value: Any, _: Path) -> str:
        if value not in options:
            raise ValueError("must be one of " + ", ".join(f'"{o}"' for o in options))
        return value
    return check


def _boolean(value: Any, _: Path) -> bool:
    if not isinstance(value, bool):
        raise ValueError("must be true or false")
    return value


def _years(value: Any, _: Path) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 60:
        raise ValueError("must be a whole number of years, 1 to 60")
    return value


def _fraction(value: Any, _: Path) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float) or not 0 < value <= 1:
        raise ValueError("must be a fraction above 0 and at most 1, e.g. 0.25 for 25%")
    return float(value)


def _dollars(value: Any, _: Path) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError("must be a whole number of dollars, above 0")
    return value


def _symbol(value: Any, _: Path) -> str:
    text = value.strip().upper() if isinstance(value, str) else ""
    if not _SYMBOL.fullmatch(text):
        raise ValueError('must be a ticker in quotes, e.g. "SPY"')
    return text


def _path(value: Any, base: Path) -> Path:
    """A folder or file: ``~`` expanded, a relative one relative to the profile."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("must be a path in quotes")
    path = Path(value.strip()).expanduser()
    return path if path.is_absolute() else (base / path).resolve()


def _needs(value: Any, _: Path) -> tuple[dict, ...]:
    if not isinstance(value, list):
        raise ValueError('must be a list like [{ by = 2027-01-15, what = "tuition" }]')
    out = []
    for item in value:
        if (not isinstance(item, dict) or set(item) != {"by", "what"}
                or not isinstance(item["by"], date) or not isinstance(item["what"], str)
                or not item["what"].strip()):
            raise ValueError('each need is { by = <a date>, what = "..." }, and nothing else')
        out.append({"by": item["by"], "what": item["what"].strip()})
    return tuple(sorted(out, key=lambda n: n["by"]))


def _kinds(value: Any, _: Path) -> tuple[str, ...]:
    allowed = ("taxable", "traditional", "roth", "hsa", "other")
    if not isinstance(value, list) or not all(v in allowed for v in value):
        raise ValueError("must be a list of " + ", ".join(f'"{a}"' for a in allowed))
    return tuple(dict.fromkeys(value))


def _timezone(value: Any, _: Path) -> str:
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError, TypeError) as exc:
        raise ValueError('must be a time-zone name in quotes, e.g. "America/Chicago"') from exc
    return value


def _clock(value: Any, _: Path) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value):
        raise ValueError('must be a time in quotes, "HH:MM" on a 24-hour clock')
    return value


def _weekday(value: Any, _: Path) -> str:
    text = value.strip().capitalize() if isinstance(value, str) else ""
    if text not in WEEKDAYS:
        raise ValueError("must be a weekday's name in quotes")
    return text


def _claims(value: Any, _: Path) -> tuple[str, ...]:
    if (not isinstance(value, list)
            or not all(isinstance(v, str) and _CLAIM.fullmatch(v.replace(" ", "")) for v in value)):
        raise ValueError('must be a list of claim forms, e.g. ["book.return@21", '
                         '"book.fall@63>=10%"]')
    return tuple(dict.fromkeys(v.replace(" ", "") for v in value))


# [section] key -> (default, check). None: unset until you set it.
FIELDS: dict[str, dict[str, tuple[Any, Any]]] = {
    "you": {"call_me": ("", _text),
            "experience": ("some", _choice("new", "some", "experienced")),
            "math": ("calculus", _choice("school", "calculus", "graduate"))},
    "goals": {"in_your_words": ("", _text), "horizon_years": (10, _years),
              "needs": ((), _needs), "benchmark": ("SPY", _symbol)},
    "accounts": {"broker": ("other", _choice("fidelity", "ibkr", "other")),
                 "kinds": ((), _kinds), "positions_folder": (None, _path),
                 "activity_folder": (None, _path)},
    "risk": {"worst_fall": (None, _fraction), "bad_month_usd": (None, _dollars),
             "max_name": (None, _fraction), "margin": (False, _boolean),
             "shorting": (False, _boolean),
             "options": ("defined", _choice("none", "defined", "any"))},
    "schedule": {"timezone": ("America/New_York", _timezone), "open_local": ("09:30", _clock),
                 "week_day": ("Saturday", _weekday)},
    "agent": {"tone": ("measured", _choice("blunt", "measured")),
              "disclaimers": (True, _boolean),
              "units": ("dollars", _choice("dollars", "percent")),
              "teach": (True, _boolean), "claims": (True, _boolean),
              "standard_claims": (("book.return@21", "book.fall@63>=10%"), _claims)},
    "files": {"thesis": (Path("thesis.md"), _path)},
}


@dataclass(frozen=True)
class Profile:
    """The profile as read: every field's value, which are defaults, and
    every problem found."""

    path: Path
    exists: bool
    values: dict[str, dict[str, Any]]
    defaults: frozenset[str] = frozenset()        # "section.key"
    problems: tuple[str, ...] = ()
    schema: int = SCHEMA

    def __getitem__(self, dotted: str) -> Any:
        section, key = dotted.split(".", 1)
        return self.values[section][key]

    @property
    def thesis(self) -> Path:
        return self["files.thesis"]


def default_profile_path() -> Path:
    """``profile.toml`` beside the settings file."""
    return default_settings_path().parent / FILE


def load_profile(path: Path | None = None) -> Profile:
    """The profile at ``path`` (default: beside the settings file) over the
    defaults, and every problem in it. It only reads."""
    path = Path(path) if path is not None else default_profile_path()
    base = path.parent
    values = {s: {k: (d if not isinstance(d, Path) else (base / d).resolve())
                  for k, (d, _) in keys.items()} for s, keys in FIELDS.items()}
    defaults = {f"{s}.{k}" for s, keys in FIELDS.items() for k in keys}
    if not path.exists():
        return Profile(path, False, values, frozenset(defaults))
    try:
        with path.open("rb") as file:
            data = tomllib.load(file)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        return Profile(path, True, values, frozenset(defaults),
                       (f"{path.name}: {exc}; using every default",))
    problems: list[str] = []
    schema = data.pop("schema", SCHEMA)
    if schema != SCHEMA:
        problems.append(f"{path.name}: schema {schema!r} isn't {SCHEMA}; read as {SCHEMA}")
    for section, body in data.items():
        keys = FIELDS.get(section)
        if keys is None or not isinstance(body, dict):
            problems.append(f"{path.name}: unknown section [{section}], ignored")
            continue
        for key, value in body.items():
            if key not in keys:
                problems.append(f"{path.name}: unknown setting {key!r} in [{section}], ignored")
                continue
            try:
                values[section][key] = keys[key][1](value, base)
                defaults.discard(f"{section}.{key}")
            except ValueError as exc:
                problems.append(f"{path.name}: [{section}] {key} {exc}; using the default")
    return Profile(path, True, values, frozenset(defaults), tuple(problems))


# ------------------------------------------------------------ out
def _plain(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, tuple | list):
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    return value


def as_json(profile: Profile) -> dict:
    """The profile for an agent: every value, the defaults named, the
    problems, and whether the thesis file exists."""
    return {"schema": profile.schema, "path": str(profile.path), "exists": profile.exists,
            "problems": list(profile.problems), "defaults": sorted(profile.defaults),
            "profile": _plain(profile.values),
            "thesis": {"path": str(profile.thesis), "exists": profile.thesis.is_file()}}


def as_text(profile: Profile) -> str:
    head = (f"{profile.path}" + ("" if profile.exists else " (not written yet: every value is "
                                 "its default; /setup writes one)"))
    lines = [head]
    for section, keys in profile.values.items():
        lines.append(f"[{section}]")
        for key, value in keys.items():
            shown = json.dumps(_plain(value), ensure_ascii=False)
            marked = "   (default)" if f"{section}.{key}" in profile.defaults else ""
            lines.append(f"  {key} = {shown}{marked}")
    lines += [f"  ! {p}" for p in profile.problems]
    return "\n".join(lines)


TEMPLATE = """\
# Your profile: how you want the agent to work for you. Every line is
# optional; delete one to use its default. It never holds holdings, balances
# or account numbers: the desk reads those from your broker's files.
# Check it with: python -m quant_hub.profile
schema = 1

[you]
# call_me = ""                  # what the agent calls you; empty: "you"
# experience = "some"           # new, some or experienced: how much it explains
# math = "calculus"             # school, calculus or graduate: how far it derives

[goals]
# in_your_words = ""            # what you're investing for, in a sentence or two
# horizon_years = 10
# needs = [{ by = 2027-08-15, what = "tuition" }]   # dated needs for cash, no amounts
# benchmark = "SPY"

[accounts]
# broker = "other"              # fidelity, ibkr or other: the download steps it gives
# kinds = ["taxable", "roth"]   # taxable, traditional, roth, hsa, other; never numbers
# positions_folder = "~/Downloads/positions"
# activity_folder = "~/Downloads/activity"

[risk]
# What you'd accept: the agent argues with these, never enforces them.
# worst_fall = 0.25             # a fall you'd sit through
# bad_month_usd = 1000          # a bad month you'd accept, in whole dollars
# max_name = 0.15               # the largest single name
# margin = false
# shorting = false
# options = "defined"           # none, defined or any

[schedule]
# timezone = "America/New_York"
# open_local = "09:30"          # the market's open on your clock
# week_day = "Saturday"         # the day for the weekly brief

[agent]
# tone = "measured"             # blunt or measured
# disclaimers = true            # one line: the numbers are models, the call is yours
# units = "dollars"             # dollars or percent
# teach = true                  # each voice's one assumption, and its paper
# claims = true                 # the agent's own scored claims
# standard_claims = ["book.return@21", "book.fall@63>=10%"]

[files]
# thesis = "thesis.md"          # your thesis in your words, beside this file
"""


def main(argv: list[str] | None = None) -> int:
    safe_console()
    parser = argparse.ArgumentParser(prog="python -m quant_hub.profile",
                                     description="Read and check your profile.")
    parser.add_argument("--json", action="store_true", help="JSON for an agent")
    parser.add_argument("--template", action="store_true",
                        help="print a commented profile of the defaults, to start from")
    args = parser.parse_args(argv)
    if args.template:
        print(TEMPLATE, end="")
        return 0
    profile = load_profile()
    print(json.dumps(as_json(profile), indent=1, ensure_ascii=False) if args.json
          else as_text(profile))
    return 1 if profile.problems else 0


if __name__ == "__main__":
    sys.exit(main())
