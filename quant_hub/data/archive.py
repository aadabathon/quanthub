"""The export archive's manifest: what an archive holds, checked (D121).

An export (``services/export.py``) writes everything git doesn't hold into
one zip: the store, every table as CSV, the state folder and any folders
you list. This module is its pure part: the manifest's types, its JSON, and
the checks a manifest read back from an archive must pass before anything
trusts it.

``MANIFEST.json`` sits in the archive's top folder, beside ``README.md``:

* ``format``: this layout's version, ``FORMAT``. A reader refuses a newer
  one rather than guess at it.
* ``created``: when, local time to the second, as the daily copies are named.
* ``quant_hub``: the version that wrote it; ``schema``: the store's schema
  version (``storage/schema.py``), or null when there was no store.
* ``home``, ``store``: where the state folder and the store were, as text.
  They're a record; Restore decides where things go.
* ``store_file``: the store's copy inside the archive, or null.
* ``settings``: the settings file inside the archive (``home/…``), or null;
  Restore reads where the store goes from it (D122).
* ``includes``: each ``[export] include`` folder taken, as its place in the
  archive (``include/…``), so Restore knows what to move aside.
* ``files``: every file in the archive except the manifest: its path, its
  size in bytes and its SHA-256. ``verify`` recomputes both.
* ``tables``: each table's CSV: its name, its columns and its rows.
* ``left_out``: what wasn't taken, why, and the option that takes it.
* ``blanked``: each secret replaced by ``"<left out>"``, as
  ``"home/settings.toml: [massive] key"``.

**Paths** are relative to the archive's top folder, with forward slashes.
One that's absolute, has a drive, a backslash, a ``.`` or ``..`` part, or a
control character is refused, and so is a duplicate. So a manifest can
never point a restore outside its target ("zip slip"), and every name in
the zip must be one of these.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

FORMAT = 1
MANIFEST = "MANIFEST.json"
README = "README.md"
PREFIX = "quanthub-export-"
# An archive's name, and its top folder's: the time it was made.
ARCHIVE_NAME = re.compile(re.escape(PREFIX) + r"\d{8}-\d{6}")
LEFT_OUT = "<left out>"

_SHA256 = re.compile(r"[0-9a-f]{64}")
_UNSAFE = re.compile(r"[\x00-\x1f\x7f\\:]")


class ArchiveError(ValueError):
    """A manifest, or an archive, that can't be trusted as it is."""


def archive_name(now: datetime) -> str:
    """``quanthub-export-YYYYMMDD-HHMMSS``: the zip's name, less ``.zip``,
    and its top folder's."""
    return f"{PREFIX}{now:%Y%m%d-%H%M%S}"


def archive_time(name: str) -> datetime | None:
    """When an archive was made, read from its name (``.zip``, ``.zip.gpg``
    or any other ending); None for a name that isn't an archive's."""
    found = ARCHIVE_NAME.match(name)
    if found is None:
        return None
    try:
        return datetime.strptime(found.group(0).removeprefix(PREFIX), "%Y%m%d-%H%M%S")
    except ValueError:                 # digits that aren't a date
        return None


def retained(times: list[datetime], now: datetime, keep: int, months: int) -> set[datetime]:
    """The archives an off-machine folder keeps (D123): the newest ``keep``,
    and the newest of each of the last ``months`` calendar months, this one
    included. Every other archive is pruned.

    **The bound.** The first set has at most ``keep`` members, and the second
    at most one per month, so at most ``keep + months`` are kept, whatever
    the history. With 14 and 24 that's 38 archives, about 650 MB at 17 MB
    each. Inside that bound:

    * the newest ``keep`` cover the last few weeks day by day, so a mistake
      noticed late still has a copy from before it;
    * the monthly ones reach back two years, one a month, so a slow loss
      (a table emptied a little at a time) can be traced to its month.
    """
    if keep < 1 or months < 0:
        raise ValueError("keep at least one archive, and zero or more months")
    newest_first = sorted(set(times), reverse=True)
    kept = set(newest_first[:keep])
    current = now.year * 12 + now.month - 1
    window = range(current - months + 1, current + 1)
    seen: set[int] = set()
    for moment in newest_first:
        month = moment.year * 12 + moment.month - 1
        if month in window and month not in seen:
            seen.add(month)
            kept.add(moment)
    return kept


def check_path(path: str) -> str:
    """``path`` if it's a safe archive path (module docstring); else raise."""
    if not isinstance(path, str) or not path or path.startswith("/") or _UNSAFE.search(path):
        raise ArchiveError(f"unsafe path in the archive: {path!r}")
    if any(part in ("", ".", "..") for part in path.split("/")):
        raise ArchiveError(f"unsafe path in the archive: {path!r}")
    return path


@dataclass(frozen=True)
class FileEntry:
    path: str
    size: int
    sha256: str

    def __post_init__(self) -> None:
        check_path(self.path)
        if isinstance(self.size, bool) or not isinstance(self.size, int) or self.size < 0:
            raise ArchiveError(f"{self.path}: size must be a whole number of bytes")
        if not isinstance(self.sha256, str) or not _SHA256.fullmatch(self.sha256):
            raise ArchiveError(f"{self.path}: sha256 must be 64 lower-case hex digits")


@dataclass(frozen=True)
class TableEntry:
    name: str
    columns: tuple[str, ...]
    rows: int

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name or "/" in self.name:
            raise ArchiveError(f"bad table name {self.name!r}")
        check_path(self.path)
        if not self.columns or not all(isinstance(c, str) and c for c in self.columns):
            raise ArchiveError(f"table {self.name}: columns must be names")
        if isinstance(self.rows, bool) or not isinstance(self.rows, int) or self.rows < 0:
            raise ArchiveError(f"table {self.name}: rows must be a whole number")

    @property
    def path(self) -> str:
        return f"tables/{self.name}.csv"


@dataclass(frozen=True)
class LeftOut:
    what: str           # the file or folder, as it was on disk
    why: str
    flag: str = ""      # the option that takes it; "" when none does


@dataclass(frozen=True)
class Manifest:
    created: datetime
    quant_hub: str
    schema: int | None
    home: str
    store: str
    store_file: str | None
    files: tuple[FileEntry, ...]
    tables: tuple[TableEntry, ...] = ()
    left_out: tuple[LeftOut, ...] = ()
    blanked: tuple[str, ...] = ()
    settings: str | None = None
    includes: tuple[str, ...] = ()
    format: int = FORMAT

    def __post_init__(self) -> None:
        # One order, whatever order they were built in: files by path, tables
        # by name. So a manifest read back equals the one written.
        object.__setattr__(self, "files", tuple(sorted(self.files, key=lambda f: f.path)))
        object.__setattr__(self, "tables", tuple(sorted(self.tables, key=lambda t: t.name)))
        object.__setattr__(self, "includes", tuple(sorted(self.includes)))
        if self.settings is not None and not check_path(self.settings).startswith("home/"):
            raise ArchiveError(f"the settings file {self.settings} isn't in home/")
        for place in self.includes:
            if not (check_path(place) == "include" or place.startswith("include/")):
                raise ArchiveError(f"an include folder {place} isn't in include/")
        paths = [f.path for f in self.files]
        if len(set(paths)) != len(paths):
            raise ArchiveError("a path appears twice in the manifest")
        if MANIFEST in paths:
            raise ArchiveError("the manifest can't list itself")
        listed = set(paths)
        if self.store_file is not None and check_path(self.store_file) not in listed:
            raise ArchiveError(f"the store's copy {self.store_file} isn't among the files")
        for table in self.tables:
            if table.path not in listed:
                raise ArchiveError(f"table {table.name}'s CSV isn't among the files")
        if len({t.name for t in self.tables}) != len(self.tables):
            raise ArchiveError("a table appears twice in the manifest")

    def file(self, path: str) -> FileEntry | None:
        return next((f for f in self.files if f.path == path), None)


def to_json(manifest: Manifest) -> str:
    """The manifest as JSON: keys sorted, files and tables in path order, so
    two exports of the same state differ only where the state does."""
    doc = {
        "format": manifest.format,
        "created": manifest.created.isoformat(timespec="seconds"),
        "quant_hub": manifest.quant_hub,
        "schema": manifest.schema,
        "home": manifest.home,
        "store": manifest.store,
        "store_file": manifest.store_file,
        "files": [{"path": f.path, "size": f.size, "sha256": f.sha256} for f in manifest.files],
        "tables": [{"name": t.name, "columns": list(t.columns), "rows": t.rows}
                   for t in manifest.tables],
        "left_out": [{"what": x.what, "why": x.why, "flag": x.flag} for x in manifest.left_out],
        "blanked": list(manifest.blanked),
        "settings": manifest.settings,
        "includes": list(manifest.includes),
    }
    return json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def _get(doc: dict, key: str, kind: type | tuple[type, ...]) -> Any:
    if key not in doc:
        raise ArchiveError(f"the manifest has no {key!r}")
    value = doc[key]
    if not isinstance(value, kind) or (kind is int and isinstance(value, bool)):
        raise ArchiveError(f"the manifest's {key!r} has the wrong type")
    return value


def from_json(text: str) -> Manifest:
    """A manifest read back, every field checked; ``ArchiveError`` otherwise.
    A newer format is refused before anything else is read."""
    try:
        doc = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ArchiveError(f"the manifest isn't JSON: {exc}") from exc
    if not isinstance(doc, dict):
        raise ArchiveError("the manifest isn't a JSON object")
    version = _get(doc, "format", int)
    if version > FORMAT:
        raise ArchiveError(f"format {version} was written by a newer Quant Hub; this one reads "
                           f"up to {FORMAT}")
    if version < 1:
        raise ArchiveError(f"unknown format {version}")
    try:
        created = datetime.fromisoformat(_get(doc, "created", str))
        schema = doc.get("schema")
        if schema is not None and (isinstance(schema, bool) or not isinstance(schema, int)):
            raise ArchiveError("the manifest's 'schema' has the wrong type")
        store_file = doc.get("store_file")
        if store_file is not None and not isinstance(store_file, str):
            raise ArchiveError("the manifest's 'store_file' has the wrong type")
        files = tuple(FileEntry(_get(f, "path", str), _get(f, "size", int),
                                _get(f, "sha256", str))
                      for f in _items(doc, "files"))
        tables = tuple(TableEntry(_get(t, "name", str), tuple(_get(t, "columns", list)),
                                  _get(t, "rows", int))
                       for t in _items(doc, "tables"))
        left_out = tuple(LeftOut(_get(x, "what", str), _get(x, "why", str),
                                 _get(x, "flag", str))
                         for x in _items(doc, "left_out"))
        blanked = tuple(_get(doc, "blanked", list))
        if not all(isinstance(b, str) for b in blanked):
            raise ArchiveError("the manifest's 'blanked' must be text")
        # Optional: the first archives were written before Restore needed them.
        settings = doc.get("settings")
        if settings is not None and not isinstance(settings, str):
            raise ArchiveError("the manifest's 'settings' has the wrong type")
        includes = tuple(doc.get("includes", []))
        if not all(isinstance(i, str) for i in includes):
            raise ArchiveError("the manifest's 'includes' must be text")
        return Manifest(created, _get(doc, "quant_hub", str), schema, _get(doc, "home", str),
                        _get(doc, "store", str), store_file, files, tables, left_out, blanked,
                        settings=settings, includes=includes, format=version)
    except ValueError as exc:      # ArchiveError, or a bad date
        raise ArchiveError(str(exc)) from exc


def _items(doc: dict, key: str) -> list[dict]:
    items = _get(doc, key, list)
    if not all(isinstance(item, dict) for item in items):
        raise ArchiveError(f"the manifest's {key!r} must be a list of objects")
    return items
