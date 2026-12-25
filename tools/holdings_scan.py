"""The holdings scan: what you hold never goes into a commit (D131).

    py -3.12 -I tools/holdings_scan.py --staged [--public]   the commit being made
    py -3.12 -I tools/holdings_scan.py FILE [FILE...]        files

The pre-commit hook (``.githooks/pre-commit``) runs it on every commit, once
it's turned on (``git config core.hooksPath .githooks``; ``/setup`` offers
to). It reads your own broker downloads, the CSVs under your profile's
``[accounts] positions_folder`` and ``activity_folder``, each time it runs,
and collects:
- the symbols held or traded there: 2 to 6 capitals, less a few generic ones;
- account-like ids: 6 to 12 digits, or masked like ``X1234``;
- money amounts of $100 or more.

It also reads the debts you typed (D191), from Quant Hub's store, opened
for reading only: each balance, payment and worth of $100 or more, to the
cent. One of $1,000 or more counts in whole dollars too, unless it's a
round hundred, which any example might use.

A commit that adds any of them is refused. So the list is never written
down anywhere: it's read from your files and forgotten. Only the matching
tokens are printed, never a row of your downloads or a debt's name.

``--public`` also refuses what Quant Hub's hygiene test refuses in this
public tree: a private package's name, its plan files and rule file, and
talk of "the" + "owner" (``tests/test_public_hygiene.py``, D113). The
patterns are built from pieces, so this file doesn't match itself.

**With no profile, or no folders in it,** there are no downloads to check
against: it says so in one line and lets the commit through. Run
``/setup``, or set the two folders in ``~/.quant_hub/profile.toml``.

**The standard library only,** and run with ``-I``, so the hook works in a
fresh clone before anything is installed. The profile is found as Quant
Hub finds it (``quant_hub/profile.py``): beside the file
``QUANT_HUB_SETTINGS`` names, else in ``~/.quant_hub``.

If it flags an example ticker in your change, use another (MSFT, AAPL).
Never bypass it.
"""

from __future__ import annotations

import csv
import os
import re
import sqlite3
import subprocess
import sys
import tomllib
from contextlib import closing
from pathlib import Path

GENERIC = frozenset("SPY QQQ SPX VIX TLT BIL SHV AGG IEF GLD USD CSV ETF CASH".split())
PRIVATE = re.compile("|".join([r"qh_" + "personal", r"REGIME\.md", r"\b[A-Z]{2,}_" + "PLAN\\b",
                               r"\bthe " + "owner\\b"]), re.IGNORECASE)
_THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")


def settings_path() -> Path:
    """The settings file, as Quant Hub finds it (``quant_hub/config.py``)."""
    settings = os.environ.get("QUANT_HUB_SETTINGS")
    return Path(settings).expanduser() if settings else Path.home() / ".quant_hub" / "settings.toml"


def profile_path() -> Path:
    """Where Quant Hub keeps the profile: beside the settings file."""
    return settings_path().parent / "profile.toml"


def store_path() -> Path:
    """The store: the settings' ``[store] path``, else the default."""
    settings = settings_path()
    try:
        path = tomllib.loads(settings.read_text(encoding="utf-8")).get("store", {}).get("path")
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError, AttributeError):
        path = None
    if not isinstance(path, str) or not path.strip():
        return Path.home() / ".quant_hub" / "market_data.db"
    store = Path(path).expanduser()
    return store if store.is_absolute() else (settings.parent / store).resolve()


def download_folders(path: Path | None = None) -> list[Path]:
    """The profile's two download folders that are set; [] when none are, or
    the profile is missing or unreadable."""
    path = path or profile_path()
    try:
        accounts = tomllib.loads(path.read_text(encoding="utf-8")).get("accounts", {})
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        return []
    folders = []
    for key in ("positions_folder", "activity_folder"):
        value = accounts.get(key) if isinstance(accounts, dict) else None
        if isinstance(value, str) and value.strip():
            folder = Path(value.strip()).expanduser()
            folders.append(folder if folder.is_absolute() else (path.parent / folder).resolve())
    return folders


def collected(folders: list[Path]) -> tuple[set[str], set[str], set[str]]:
    """The symbols, account ids and amounts in every CSV under ``folders``."""
    symbols, accounts, numbers = set(), set(), set()
    for folder in folders:
        for path in sorted(folder.rglob("*.csv")) if folder.is_dir() else []:
            text = path.read_text(encoding="utf-8-sig", errors="replace")
            for row in csv.reader(text.splitlines()):
                for cell in row:
                    cell = cell.strip()
                    if re.fullmatch(r"[A-Z]{2,6}", cell) and cell not in GENERIC:
                        symbols.add(cell)
                    accounts.update(re.findall(r"\b[A-Z]?\d{6,12}\b|X+\d{3,4}", cell))
                    for m in re.findall(r"\d[\d,]*\.\d{2,}", cell):
                        value = _THOUSANDS.sub("", m)
                        if "," not in value and float(value) >= 100:
                            numbers.add(value)
    return symbols, accounts, numbers


def debt_amounts(store: Path) -> set[str]:
    """The balances, payments and worths in the store's debts (module
    docstring); none from a store without the table, as before schema v26."""
    if not store.is_file():
        return set()
    try:
        with closing(sqlite3.connect(f"{store.resolve().as_uri()}?mode=ro", uri=True)) as conn:
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='liabilities'").fetchone():
                return set()
            rows = conn.execute("SELECT balance, payment, worth FROM liabilities").fetchall()
    except sqlite3.Error as exc:
        print(f"holdings scan: your debts couldn't be read, so they aren't checked: {exc}",
              file=sys.stderr)
        return set()
    amounts = [x for row in rows for x in row if x is not None and x >= 100]
    whole = {round(x) for x in amounts} | {int(x) for x in amounts}
    return ({f"{x:.2f}" for x in amounts}
            | {str(w) for w in whole if w >= 1000 and w % 100})


def hits(text: str, symbols, accounts, numbers, public: bool) -> list[str]:
    """Every collected token in ``text``, and the private marks when
    ``public``."""
    plain = _THOUSANDS.sub("", text)            # 1,234.00 -> 1234.00, but 2,40.00 stays
    found = {s for s in symbols if re.search(rf"\b{s}\b", text)}
    found |= {a for a in accounts if re.search(rf"(?<![\w]){re.escape(a)}(?![\w])", text)}
    found |= {n for n in numbers if re.search(rf"(?<![\d.]){re.escape(n)}(?!\d)", plain)}
    if public:
        found |= {f"private marker: {m.group(0)}" for m in PRIVATE.finditer(text)}
    return sorted(found)


def staged_added() -> str:
    """The lines the commit being made adds."""
    diff = subprocess.run(["git", "diff", "--cached", "-U0", "--no-color"], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", check=True).stdout
    return "\n".join(line[1:] for line in diff.splitlines()
                     if line.startswith("+") and not line.startswith("+++"))


def main(argv: list[str]) -> int:
    # A hook checked out with CRLF hands its last word over as "--public\r";
    # .gitattributes keeps hooks LF, and this keeps a stray one harmless.
    argv = [a.strip() for a in argv]
    public = "--public" in argv
    folders = download_folders()
    if not folders:
        print(f"holdings scan: no download folders in {profile_path()}, so no downloads to check "
              "against; run /setup, or set [accounts] positions_folder and activity_folder",
              file=sys.stderr)
    symbols, accounts, numbers = collected(folders)
    numbers |= debt_amounts(store_path())
    if "--staged" in argv:
        found = hits(staged_added(), symbols, accounts, numbers, public)
        if found:
            print("holdings scan: this commit carries what's in your downloads or your debts, or "
                  "a private mark:", ", ".join(found), file=sys.stderr)
            print("Change the example or the wording, then commit again.", file=sys.stderr)
            return 1
        return 0
    total = 0
    for name in (a for a in argv if not a.startswith("--")):
        text = Path(name).read_text(encoding="utf-8", errors="replace")
        found = hits(text, symbols, accounts, numbers, public)
        total += len(found)
        print(f"{name}: {len(found)} hit(s) {found if found else ''}")
    print(f"{len(symbols)} symbols, {len(accounts)} account ids, {len(numbers)} amounts checked")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
