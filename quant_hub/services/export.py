"""Export everything git doesn't hold into one portable archive (D121).

    export_everything(settings_path, config, out)   -> Exported
    verify(archive)                                  -> (manifest, problems)

The desk's record can't be rebuilt: a claim made before its outcome can't
honestly be made again after it. Nor can your decisions, or the history
behind your imports. So an export writes all of it into one zip you can
read without Quant Hub, keep anywhere, and restore from:

* ``store/<name>``: the store, copied with SQLite's online backup, so it's
  consistent even while the app or the daily run has it open. If the store
  lives outside the state folder (``[store] path``), the folders Quant Hub
  writes beside it (``desk/``, ``<name>.papers/``) go under ``store/`` too.
* ``tables/``: every table of that same copy as CSV, and ``schema.sql``
  (``storage/export.py`` derives why each value reads back exactly).
* ``home/``: the state folder, the settings file's folder (``~/.quant_hub``
  unless ``QUANT_HUB_SETTINGS`` points elsewhere), as it is on disk.
* ``include/``: each ``[export] include`` folder, at its path under your
  home folder, so it lands under the new machine's home on a restore.
* ``README.md``, written for the archive, and ``MANIFEST.json``
  (``data/archive.py``): each file's size and SHA-256, each table's rows.

**Left out by default, each with its reason in the manifest:**

* *Secrets in TOML files:* a ``key``, ``token``, ``secret``, ``password``
  or ``passphrase`` (or a name ending in one, ``api_key``) gets
  ``"<left out>"``. Fetch it again from its provider; a leaked archive then
  leaks no key. ``with_keys`` takes them. The standard library reads TOML
  but can't write it, so this goes line by line, and it fails closed: the
  result is parsed again, and if any secret-named value anywhere (an
  inline table, a quoted key, a multi-line string) wasn't blanked, the
  whole file is left out instead.
* *The store's backups:* ``backups/`` beside the store (D36's copies, and
  the daily ones unless ``[backup] folder`` is elsewhere), and any other
  SQLite file in the state folder, found by its header. They're older
  copies of the same store. ``with_backups`` takes them, which matters once:
  copies taken before a migration or a deletion hold what was deleted.
* The store's ``-wal``, ``-shm`` and ``-journal`` files: the copy already
  holds what they do. Earlier exports: an archive inside an archive only
  grows. Links: not followed. An include folder outside your home folder: a
  restore on another machine couldn't put it back.

**Writing.** The zip is written to ``<name>.zip.partial`` and renamed once
complete, so nothing ever reads half an archive. Each file is read once,
its bytes hashed as they go into the zip, so the manifest holds the hash of
exactly what was taken, even if the file changes meanwhile.

**Verifying.** Every name in the zip must be in the manifest and every file
in the manifest in the zip; each file's size and hash must match; each CSV
must have its header and its rows; and the store's copy must pass SQLite's
``integrity_check``, at the recorded schema version, with each table's rows
as recorded. ``verify`` lists every problem; none means the archive is
sound.

Nothing here writes outside ``out`` and a temporary folder, and nothing
reads the live store except through the online backup.
"""

from __future__ import annotations

import csv
import hashlib
import io
import os
import re
import tempfile
import tomllib
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from typing import Any

from quant_hub import __version__
from quant_hub.config import AppConfig
from quant_hub.data.archive import (
    ARCHIVE_NAME,
    LEFT_OUT,
    MANIFEST,
    README,
    ArchiveError,
    FileEntry,
    LeftOut,
    Manifest,
    archive_name,
    from_json,
    to_json,
)
from quant_hub.storage.backup import copy_database
from quant_hub.storage.export import (
    SCHEMA_FILE,
    integrity,
    is_sqlite,
    row_counts,
    write_tables,
)
from quant_hub.storage.schema import BACKUP_DIR, file_version

WITH_KEYS = "--with-keys"
WITH_BACKUPS = "--with-backups"
_BIG = 1 << 30                       # files past this get ZIP64 headers
_CHUNK = 1 << 20
FIELD_LIMIT = 2**31 - 1              # the largest the csv module takes on every platform

# What each table holds, for the README. A test fails if a table a new store
# creates has no sentence here, so a new table can't ship undescribed.
TABLE_NOTES = {
    "activity": "a broker's transaction history, one row per transaction as imported (D90)",
    "activity_imports": "each activity file imported: its name, hash and dates (D90)",
    "bars": "price bars per instrument, source and price basis (D17, D38)",
    "coverage": "the date ranges of bars fetched, per instrument and source (D17)",
    "desk_claims": "every claim each voice made in a snapshot, before its outcome (D96)",
    "desk_decisions": "your recorded decisions and their claims (D108)",
    "desk_outcomes": "what happened to each claim's target once its day passed (D104)",
    "desk_runs": "each daily run: when, what it stored, its backup, what failed (A1)",
    "desk_snapshots": "the desk's snapshots: the book and every voice's claims, as "
                      "canonical JSON with its SHA-256 (D96)",
    "ext_series": "outside series as fetched (Ken French, Shiller, FRED): title, unit, "
                  "citation (D60)",
    "ext_values": "those series' values, one row per series and date (D60)",
    "fund_filings": "funds' N-PORT reports, one per fund and date (D62)",
    "fund_holdings": "each N-PORT report's lines (D62)",
    "fund_tickers": "fund tickers and the SEC's ids for them (D62)",
    "instruments": "the instruments bars belong to: symbol, type, exchange, currency (D17)",
    "option_chains": "option chain snapshots: symbol, time, spot, rate (D33, D63)",
    "option_quotes": "each chain snapshot's quotes (D33)",
    "chain_runs": "each scheduled option-chain run: when, what was due, collected and failed "
                  "(D195)",
    "position_snapshots": "each positions export imported, with its file's hash (D74)",
    "positions": "each positions export's lines: what was held, its price and basis",
    "refreshes": "when each series of bars was last refreshed (D38)",
    "research_papers": "papers in the Research library, and your notes on them (D42)",
    "research_runs": "saved research experiments, each an exact snapshot (D42)",
    "schema_migrations": "the store's schema version, a row per step applied (D36)",
    "sec_facts": "SEC company facts as filed (D47)",
    "sec_filers": "the SEC filers fetched, by CIK (D47)",
    "sec_filings": "each SEC filer's filing index, a row per accession (D139)",
    "sec_profiles": "each SEC filer's profile: name, sector, exchanges, fiscal year end (D139)",
    "dividends": "each ticker's dividends from Massive, every field, kept as fetched (D140)",
    "short_interest": "each ticker's FINRA short-interest reports from Massive (D140)",
    "corporate_fetches": "when each ticker's dividends and short interest were fetched (D140)",
    "market_days": "every US stock's session from Massive's market summary, as traded (D142)",
    "market_fetches": "when each market session and list was fetched, and how many rows (D142)",
    "stock_splits": "each stock's splits from Massive, by execution date (D142)",
    "market_tickers": "Massive's list of stock tickers: name, type, exchange, CIK (D142)",
    "sec_company_facts": "one filer's own figures for a concept, where frames fall short (D180)",
    "filer_industries": "each SEC filer's industry code and forms, by quarterly data set (D180)",
    "sec_frames": "one SEC concept for every filer in a period; the share counts first (D142)",
    "cusip_tickers": "each fund holding's CUSIP mapped to its ticker by OpenFIGI (D143)",
    "insider_filings": "insiders' Forms 3, 4 and 5 as filed: issuer, form, dates, the 10b5-1 "
                       "box, remarks (D146)",
    "insider_owners": "each insider filing's reporting owners and their roles (D146)",
    "insider_transactions": "each insider filing's transactions: date, code, shares, "
                            "price (D146)",
    "insider_footnotes": "each insider filing's footnotes, as filed (D146)",
    "insider_datasets": "each quarterly insider file loaded from the SEC: address, hash, counts (D147)",
    "news_articles": "Massive's news articles: time, publisher, title, description, address, "
                     "keywords, tickers (D149)",
    "news_tickers": "each news article's tickers, with Massive's label and reasoning (D149)",
    "news_fetches": "what each ticker's news fetches covered, and when (D149)",
    "thirteenf_windows": "each SEC 13F filing window read: address, period, size, hash, "
                         "counts (D172)",
    "thirteenf_filings": "every 13F filing in the windows read: filer, manager, period, kind, "
                         "and whether it stands and is in the totals (D172)",
    "thirteenf_holdings": "each standing 13F filing's holding of a mapped CUSIP: shares, puts, "
                          "calls, their sole parts, the filed value (D172)",
    "thirteenf_totals": "each CUSIP's 13F totals for a quarter: holders, shares, sole shares, "
                        "puts, calls (D172)",
    "short_volume": "FINRA's daily short volume off exchange, per ticker, from Massive (D173)",
    "free_floats": "Massive's free float per ticker, a row per effective date (D173)",
    "related_tickers": "Massive's related tickers per ticker, in its order (D173)",
    "ipos": "Massive's IPOs: status, terms and identifiers (D173)",
    "alerts": "your alerts: the level, move or date, your reason, how far each is checked (D187)",
    "alert_events": "each time an alert was met: the session, its prices, and your answer (D187)",
    "drawings": "your lines on the Chart page: each end's day, price and close, and when each was "
                "made and deleted (D205)",
    "liabilities": "your debts: a row for each balance or change you typed, with its rate (D191)",
    "ideas": "your ideas about a stock against the market: direction, source, window, and its "
             "no-edge forecast (D197)",
    "idea_forecasts": "each author's five quantiles for an idea (D197)",
    "idea_outcomes": "what each idea's stock did over the market, and the closes it was read "
                     "from (D197)",
    "positioning_reports": "the CFTC's futures positioning: each market's longs, shorts and "
                           "spreads by five groups of trader, by report day (D198)",
    "filing_texts": "the text of each 10-K and 10-Q compared, by section: JSON, compressed with "
                    "zlib, in base64 (D196)",
    "sec_tickers": "the SEC's ticker map (D47)",
    "security_ids": "held symbols' ISINs (D66)",
    "valuations": "saved valuations (D48)",
    "view_state": "each page's saved view: its controls and card layout",
}
# What Quant Hub writes in the state folder, or beside the store.
FOLDER_NOTES = {
    "desk": "the desk's snapshots as JSON, each named for its day, and when each scheduled "
            "run started and ended",
    "papers": "the Research library's PDFs",
    "backups": "copies of the store: before each schema change, before a deletion, "
               "and each day's run",
    "settings": "Quant Hub's settings, with any secrets left out",
}

_SECRET = re.compile(r"(?:^|[_-])(?:key|token|secret|password|passphrase)$", re.IGNORECASE)
_SECTION = re.compile(r"^\s*\[\[?\s*([^\]]+?)\s*\]\]?\s*(?:#.*)?$")
_ASSIGNMENT = re.compile(
    r"^(\s*)((?:[A-Za-z0-9_-]+\s*\.\s*)*)([A-Za-z0-9_-]+)(\s*=\s*)"
    r"(\"(?:[^\"\\]|\\.)*\"|'[^']*')(\s*(?:#.*)?)$")
_SIDECARS = ("-wal", "-shm", "-journal")


@dataclass(frozen=True)
class Exported:
    path: Path
    manifest: Manifest
    size: int                       # the archive's bytes


@dataclass(frozen=True)
class _Entry:
    path: str                       # where it goes in the archive
    source: Path | None = None      # a file to read
    data: bytes | None = None       # or these bytes (a TOML file, its secrets blanked)
    shown: str = ""                 # what it was on disk


# ------------------------------------------------------------ secrets
def _secret_values(doc: Any) -> Iterator[Any]:
    """Every value under a secret-like name, anywhere in parsed TOML."""
    if isinstance(doc, dict):
        for name, value in doc.items():
            if _SECRET.search(name):
                yield value
            yield from _secret_values(value)
    elif isinstance(doc, list):
        for item in doc:
            yield from _secret_values(item)


def blank_secrets(text: str) -> tuple[str, list[str]] | None:
    """``text`` with each secret's value replaced by ``"<left out>"``, and
    what was blanked (``"[section] key"``). ``None`` when the result can't
    be shown to hold no secret: then the whole file is left out."""
    try:
        tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return None
    out: list[str] = []
    blanked: list[str] = []
    section = ""
    for line in text.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        ending = line[len(body):]
        heading = _SECTION.match(body)
        if heading:
            section = heading.group(1)
        found = _ASSIGNMENT.match(body)
        if found and _SECRET.search(found.group(3)) and found.group(5) not in ('""', "''"):
            indent, dotted, name, equals, _, comment = found.groups()
            out.append(f'{indent}{dotted}{name}{equals}"{LEFT_OUT}"{comment}{ending}')
            key = dotted.replace(" ", "") + name
            blanked.append(f"[{section}] {key}" if section else key)
        else:
            out.append(line)
    result = "".join(out)
    try:
        after = tomllib.loads(result)
    except tomllib.TOMLDecodeError:
        return None
    if any(value not in (LEFT_OUT, "") for value in _secret_values(after)):
        return None
    return result, blanked


# ------------------------------------------------------------ collecting
def _under(path: Path, folder: Path) -> bool:
    return path == folder or folder in path.parents


def _is_link(path: Path) -> bool:
    """A symbolic link, or on Windows a junction (``os.path.isjunction``
    arrived in Python 3.12)."""
    junction = getattr(os.path, "isjunction", None)
    return path.is_symlink() or bool(junction and junction(path))


def _is_toml(path: Path) -> bool:
    """A TOML file, or a copy of one (``settings.toml.bak-…`` holds the same
    keys)."""
    name = path.name.lower()
    return name.endswith(".toml") or ".toml." in name


def _walk(folder: Path, prune: set[Path]) -> tuple[list[Path], list[Path]]:
    """Every file under ``folder``, and every link (never followed); a
    folder in ``prune`` isn't entered."""
    files: list[Path] = []
    links: list[Path] = []
    for root, dirs, names in os.walk(folder, followlinks=False):
        base = Path(root)
        for name in list(dirs):
            path = base / name
            if _is_link(path):
                links.append(path)
                dirs.remove(name)
            elif path.resolve() in prune:
                dirs.remove(name)
        for name in names:
            path = base / name
            (links if _is_link(path) else files).append(path)
    return sorted(files), sorted(links)


@dataclass
class _Collector:
    store: Path
    with_keys: bool
    with_backups: bool
    entries: list[_Entry]
    left_out: list[LeftOut]
    blanked: list[str]
    includes: list[str] = field(default_factory=list)    # where each include went

    def skip(self, what: Path | str, why: str, flag: str = "") -> None:
        self.left_out.append(LeftOut(str(what), why, flag))

    def take_folder(self, folder: Path, prefix: str, prune: set[Path],
                    stray_sqlite: bool) -> None:
        files, links = _walk(folder, prune)
        for link in links:
            self.skip(link, "a link, not followed")
        for path in files:
            self.take(path, f"{prefix}/{path.relative_to(folder).as_posix()}", stray_sqlite)

    def take(self, path: Path, where: str, stray_sqlite: bool) -> None:
        resolved = path.resolve()
        if resolved == self.store:
            return                                   # it's under store/ already
        if (resolved.parent == self.store.parent and resolved.name.startswith(self.store.name)
                and resolved.name[len(self.store.name):] in _SIDECARS):
            return                                   # the copy holds what these do
        if ARCHIVE_NAME.match(path.name):
            self.skip(path, "an earlier export: an archive inside an archive only grows")
            return
        if stray_sqlite and not self.with_backups and is_sqlite(path):
            self.skip(path, "a SQLite file other than the store: an older copy", WITH_BACKUPS)
            return
        if _is_toml(path) and not self.with_keys:
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                self.skip(path, f"couldn't be read: {exc}")
                return
            result = blank_secrets(text)
            if result is None:
                self.skip(path, "secrets in it couldn't all be blanked, so it's left out "
                                "whole", WITH_KEYS)
                return
            blanked, names = result
            self.blanked += [f"{where}: {name}" for name in names]
            self.entries.append(_Entry(where, data=blanked.encode("utf-8"), shown=str(path)))
            return
        self.entries.append(_Entry(where, source=path, shown=str(path)))


def _backup_folders(config: AppConfig, store: Path) -> list[Path]:
    """``backups/`` beside the store, and ``[backup] folder`` unless it's
    inside that one."""
    folders = sorted({f.resolve() for f in (
        store.parent / BACKUP_DIR,
        *([Path(config.backup_folder).expanduser()] if config.backup_folder else []))})
    return [f for f in folders if not any(f != g and _under(f, g) for g in folders)]


def _collect(state: Path, config: AppConfig, store: Path, home_dir: Path,
             collector: _Collector) -> None:
    backups = _backup_folders(config, store)
    beside = [store.parent / "desk", store.parent / f"{store.stem}.papers"]
    if not collector.with_backups:
        for folder in backups:
            if folder.exists():
                collector.skip(folder, "older copies of the same store", WITH_BACKUPS)
    pruned = set() if collector.with_backups else set(backups)
    # The state folder, as it is on disk.
    if state.is_dir():
        collector.take_folder(state, "home", pruned, stray_sqlite=True)
    else:
        collector.skip(state, "the state folder doesn't exist")
    # What Quant Hub writes beside a store kept elsewhere, with it.
    if not _under(store.parent, state):
        for folder in beside:
            if folder.is_dir():
                collector.take_folder(folder, f"store/{folder.name}", pruned, stray_sqlite=False)
    # Folders you listed, and backups kept elsewhere if they're wanted.
    extra = list(config.export_include)
    if collector.with_backups:
        extra += [f for f in backups if not _under(f, state)]
    taken: list[Path] = []
    for folder in sorted({Path(f).expanduser().resolve() for f in extra}):
        if not folder.is_dir():
            collector.skip(folder, "not found, or not a folder")
        elif _under(folder, state) or any(_under(folder, t) for t in taken):
            continue                                 # already taken
        elif not _under(folder, home_dir):
            collector.skip(folder, "outside your home folder, so a restore elsewhere couldn't "
                                   "put it back")
        else:
            taken.append(folder)
            relative = folder.relative_to(home_dir).as_posix()
            place = "include" if relative == "." else f"include/{relative}"
            collector.includes.append(place)
            collector.take_folder(folder, place, pruned | {state}, stray_sqlite=False)


# ------------------------------------------------------------ writing
def _write(archive: zipfile.ZipFile, top: str, entry: _Entry) -> FileEntry:
    digest, size = hashlib.sha256(), 0
    name = f"{top}/{entry.path}"
    if entry.data is not None:
        digest.update(entry.data)
        archive.writestr(name, entry.data)
        return FileEntry(entry.path, len(entry.data), digest.hexdigest())
    assert entry.source is not None
    with entry.source.open("rb") as source:
        big = os.fstat(source.fileno()).st_size > _BIG
        with archive.open(name, "w", force_zip64=big) as target:
            while chunk := source.read(_CHUNK):
                digest.update(chunk)
                target.write(chunk)
                size += len(chunk)
    return FileEntry(entry.path, size, digest.hexdigest())


def _size(n: float) -> str:
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:,.0f} {unit}" if unit == "bytes" else f"{n:,.1f} {unit}"
        n /= 1024
    return f"{n:,.1f} GB"


def readme(manifest: Manifest, settings_name: str, store_stem: str) -> str:
    """The archive's README: what each part is, what was left out, and how
    to read it without Quant Hub."""
    when = manifest.created.strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        f"# Quant Hub export, {when}",
        "",
        "**This archive holds your data: what you hold, what you've traded, your decisions "
        "and the desk's record. Keep it as private as a bank statement.**",
        "",
        f"Written by Quant Hub {manifest.quant_hub} from `{manifest.home}`. `MANIFEST.json` "
        "holds every file's size and SHA-256 and every table's rows; "
        "`python -m quant_hub.export --verify <this zip>` checks them all.",
        "",
        "## What's here",
        "",
        "| folder | what |",
        "|---|---|",
    ]
    if manifest.store_file:
        lines.append(f"| `store/` | the store, `{manifest.store}`, as one SQLite file "
                     f"(schema {manifest.schema}), copied consistently while in use. "
                     "It's what a restore puts back |")
    if manifest.tables:
        lines.append("| `tables/` | every table of that same copy as CSV, and `schema.sql` "
                     "to recreate them in any SQLite |")
    lines.append(f"| `home/` | the state folder, `{manifest.home}`, as it was on disk |")
    if any(f.path.startswith("include/") for f in manifest.files):
        lines.append("| `include/` | the folders listed in `[export] include`, at their paths "
                     "under your home folder |")
    if manifest.tables:
        lines += ["", "## The tables", "", "| table | rows | what |", "|---|---:|---|"]
        for table in sorted(manifest.tables, key=lambda t: t.name):
            note = TABLE_NOTES.get(table.name, "written by a package that adds to Quant Hub")
            lines.append(f"| `{table.name}` | {table.rows:,} | {note} |")
    known = {
        f"{settings_name}": FOLDER_NOTES["settings"],
        "desk/": FOLDER_NOTES["desk"],
        f"{store_stem}.papers/": FOLDER_NOTES["papers"],
        f"{BACKUP_DIR}/": FOLDER_NOTES["backups"],
    }
    inside = [f.path.split("/", 1)[1] for f in manifest.files
              if f.path.startswith(("home/", "store/"))]
    present = {name: note for name, note in known.items()
               if any(_is_known(path, {name: note}) for path in inside)}
    if present:
        lines += ["", "## Quant Hub's files", ""]
        lines += [f"- `{name}`: {note}" for name, note in present.items()]
    others = sorted(f.path for f in manifest.files
                    if f.path.startswith("home/") and not _is_known(f.path[5:], known))
    if others:
        lines += ["", "## Files Quant Hub didn't write", "",
                  "In the state folder, written by you or by a tool you use:", ""]
        lines += [f"- `{path}` ({_size(manifest.file(path).size)})" for path in others]
    included: dict[str, list[FileEntry]] = {}
    for f in manifest.files:
        if f.path.startswith("include/"):
            included.setdefault(f.path.split("/", 2)[1], []).append(f)
    if included:
        lines += ["", "## Included folders", ""]
        lines += [f"- `include/{top}/`: {len(files)} files, {_size(sum(f.size for f in files))}"
                  for top, files in sorted(included.items())]
    if manifest.left_out or manifest.blanked:
        lines += ["", "## Left out", "", "| what | why | to include it |", "|---|---|---|"]
        lines += [f"| `{x.what}` | {x.why} | {f'`{x.flag}`' if x.flag else '-'} |"
                  for x in manifest.left_out]
        if manifest.blanked:
            lines += ["", f"Each of these secrets reads `\"{LEFT_OUT}\"` here: fetch it again "
                          f"from its provider, or export with `{WITH_KEYS}`.", ""]
            lines += [f"- {name}" for name in manifest.blanked]
    lines += [
        "",
        "## Reading it without Quant Hub",
        "",
        "- **The CSVs** are UTF-8, one header row, quoted where a value holds a comma, a "
        "quote or a line break. In Excel, open them with Data → From Text/CSV and choose "
        "UTF-8, or accents and symbols come out garbled.",
        "- **Empty fields:** a CSV can't tell an empty value from a missing one (NULL). The "
        "store's copy can.",
        "- **The store:** `sqlite3 store/<name>.db` opens it in SQLite's own shell; so does any "
        "SQLite browser.",
        f"- **Into an empty SQLite file:** run `tables/{SCHEMA_FILE}`, then import each CSV "
        "into its table.",
        "- **The JSON** (the desk's snapshots, in `desk/` and in `desk_snapshots`) opens in any "
        "editor. In a CSV, one snapshot is one field and can pass 128 KB: Python's `csv` reads "
        "it once `csv.field_size_limit` is raised.",
        "",
        "## Putting it back",
        "",
        "With Quant Hub closed, `python -m quant_hub.restore <this zip>` checks every file, "
        "moves what's there aside (renamed, never deleted), and puts everything back; "
        "`--dry-run` first shows what it would do, and `--home <folder>` restores into "
        "another folder, touching nothing else. Keys left out come back commented out, for you "
        "to put back.",
        "",
        "By hand: unzip, rename the state folder aside, copy `home/` back as the state folder "
        "and `store/` back as the store's folder, copy each `include/` folder back under your "
        "home folder, then put back any key listed above. Quant Hub's next start brings an "
        "older store up to date, backing it up first.",
        "",
    ]
    return "\n".join(lines)


def _is_known(path: str, known: dict[str, str]) -> bool:
    return any(path == name or (name.endswith("/") and path.startswith(name)) for name in known)


def export_everything(settings_path: Path, config: AppConfig, out: Path, *,
                      with_keys: bool = False, with_backups: bool = False,
                      now: datetime | None = None, home_dir: Path | None = None) -> Exported:
    """Write the archive (module docstring) to ``out``: a ``.zip`` path, or
    a folder to name it in. ``home_dir`` is your home folder, which
    ``include/`` paths are relative to."""
    now = (now or datetime.now()).replace(microsecond=0)
    home_dir = (home_dir or Path.home()).resolve()
    top = archive_name(now)
    out = Path(out).expanduser()
    target = out if out.suffix.lower() == ".zip" else out / f"{top}.zip"
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".partial")
    state = Path(settings_path).expanduser().resolve().parent
    store = Path(config.db_path).expanduser().resolve()
    collector = _Collector(store, with_keys, with_backups, [], [], [])
    with tempfile.TemporaryDirectory(prefix="quanthub-exporting-") as scratch:
        tables, schema, store_file = (), None, None
        if store.is_file():
            copy = copy_database(store, Path(scratch) / store.name)
            schema = file_version(copy)
            store_file = f"store/{store.name}"
            collector.entries.append(_Entry(store_file, source=copy, shown=str(store)))
            written = write_tables(copy, Path(scratch) / "tables")
            tables = written.tables
            for name, why in written.left_out:
                collector.skip(f"tables/{name}.csv", why)
            for path in sorted((Path(scratch) / "tables").iterdir()):
                collector.entries.append(_Entry(f"tables/{path.name}", source=path))
        else:
            collector.skip(store, "no store there yet")
        _collect(state, config, store, home_dir, collector)
        files: list[FileEntry] = []
        try:
            with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
                for entry in sorted(collector.entries, key=lambda e: e.path):
                    try:
                        files.append(_write(archive, top, entry))
                    except OSError as exc:            # gone, or locked, since it was listed
                        collector.skip(Path(entry.shown or entry.path), f"couldn't be read: {exc}")
                settings = f"home/{Path(settings_path).name}"
                manifest = Manifest(now, __version__, schema, str(state), str(store), store_file,
                                    tuple(files), tables, tuple(collector.left_out),
                                    tuple(collector.blanked),
                                    settings=settings if any(f.path == settings for f in files)
                                    else None,
                                    includes=tuple(collector.includes))
                text = readme(manifest, Path(settings_path).name, store.stem).encode("utf-8")
                files.append(_write(archive, top, _Entry(README, data=text)))
                manifest = replace(manifest, files=tuple(files))
                archive.writestr(f"{top}/{MANIFEST}", to_json(manifest).encode("utf-8"))
            os.replace(partial, target)
        except BaseException:
            partial.unlink(missing_ok=True)
            raise
    return Exported(target, manifest, target.stat().st_size)


# ------------------------------------------------------------ verifying
def _digest(archive: zipfile.ZipFile, name: str) -> tuple[int, str]:
    digest, size = hashlib.sha256(), 0
    with archive.open(name) as source:
        while chunk := source.read(_CHUNK):
            digest.update(chunk)
            size += len(chunk)
    return size, digest.hexdigest()


def _csv_shape(archive: zipfile.ZipFile, name: str) -> tuple[list[str], int]:
    """A CSV's header and its number of rows. A desk snapshot's JSON is one
    field and can pass the csv module's 128 KB limit, so the limit is
    lifted while reading, then put back."""
    limit = csv.field_size_limit(FIELD_LIMIT)
    try:
        with archive.open(name) as raw:
            reader = csv.reader(io.TextIOWrapper(raw, encoding="utf-8", newline=""))
            header = next(reader, [])
            return header, sum(1 for _ in reader)
    finally:
        csv.field_size_limit(limit)


def verify(path: Path) -> tuple[Manifest | None, list[str]]:
    """The archive's manifest and every problem with it (module docstring);
    no problems means it's sound. The manifest is ``None`` when it can't be
    read at all."""
    try:
        archive = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as exc:
        return None, [f"not a zip archive: {exc}"]
    with archive:
        names = [info.filename for info in archive.infolist() if not info.is_dir()]
        tops = {name.split("/", 1)[0] for name in names}
        if len(tops) != 1:
            return None, ["an export has one top folder; this archive has "
                          f"{len(tops)}"]
        top = tops.pop()
        try:
            manifest = from_json(archive.read(f"{top}/{MANIFEST}").decode("utf-8"))
        except KeyError:
            return None, [f"no {MANIFEST} in the archive"]
        except (ArchiveError, UnicodeDecodeError) as exc:
            return None, [f"{MANIFEST}: {exc}"]
        problems: list[str] = []
        if len(set(names)) != len(names):
            problems.append("a name appears twice in the zip")
        present = set(names)
        listed = {f"{top}/{f.path}" for f in manifest.files} | {f"{top}/{MANIFEST}"}
        problems += [f"not in the manifest: {name}" for name in sorted(present - listed)]
        problems += [f"missing: {name}" for name in sorted(listed - present)]
        sound: set[str] = set()
        for entry in manifest.files:
            name = f"{top}/{entry.path}"
            if name not in present:
                continue
            size, sha = _digest(archive, name)
            if (size, sha) != (entry.size, entry.sha256):
                problems.append(f"{entry.path}: changed since it was written "
                                f"({size:,} bytes, sha256 {sha[:12]}…)")
            else:
                sound.add(entry.path)
        for table in manifest.tables:
            if table.path in sound:
                header, rows = _csv_shape(archive, f"{top}/{table.path}")
                if tuple(header) != table.columns:
                    problems.append(f"{table.path}: its header isn't the table's columns")
                if rows != table.rows:
                    problems.append(f"{table.path}: {rows:,} rows, not {table.rows:,}")
        if manifest.store_file is not None and manifest.store_file in sound:
            problems += _check_store(archive, f"{top}/{manifest.store_file}", manifest)
    return manifest, problems


def _check_store(archive: zipfile.ZipFile, name: str, manifest: Manifest) -> list[str]:
    with tempfile.TemporaryDirectory(prefix="quanthub-verifying-") as scratch:
        copy = Path(scratch) / "store.db"
        with archive.open(name) as source, copy.open("wb") as target:
            while chunk := source.read(_CHUNK):
                target.write(chunk)
        found = integrity(copy)
        if found:
            return [f"{manifest.store_file}: {line}" for line in found[:10]]
        problems = []
        if file_version(copy) != manifest.schema:
            problems.append(f"{manifest.store_file}: schema {file_version(copy)}, not "
                            f"{manifest.schema}")
        counts = row_counts(copy)
        for table in manifest.tables:
            if counts.get(table.name) != table.rows:
                problems.append(f"{manifest.store_file}: {table.name} has "
                                f"{counts.get(table.name)} rows, not {table.rows}")
        return problems
