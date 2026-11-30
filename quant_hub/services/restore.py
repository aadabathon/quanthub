"""Put an export back: verify it, move what's there aside, unpack (D120).

    plan_restore(archive, home=None, ...)   -> Plan   (only reads)
    restore(plan)                           -> Plan   (does it)

With Quant Hub closed. In order:

1. **Verify.** ``services/export.verify`` checks every name, size and
   hash, every table's rows, and the store copy's integrity. Any problem
   refuses the whole archive before anything changes. So does a store whose
   schema is newer than this Quant Hub's (``prepare_store`` would refuse to
   open it), and an archive still encrypted (``.gpg``: decrypt it first).
2. **Where each part goes:**

   * ``home/`` → the target home: the settings file's folder
     (``~/.quant_hub``, or ``QUANT_HUB_SETTINGS``'s), or ``home``.
   * the store → where the restored settings put it: their
     ``[store] path``, read as ``load_config`` reads it, else the default.
     One exception, for safety. Restoring into another folder (``home``
     given), a store path outside it would land on the store in use, since
     ``~`` and absolute paths point back at the live one. So the store goes
     inside the new home instead, and the restored settings' ``[store] path``
     is set to it.
   * what Quant Hub wrote beside a store kept elsewhere (``store/desk/``…)
     → beside the store.
   * each ``include/`` folder → its path under your home folder. Restoring
     into another folder, only under ``include_to``; without it they aren't
     restored, so a drill can't touch your real folders. An include that
     would cover your home folder or the target home isn't restored either:
     unzip it by hand.
   * ``tables/``, ``README.md`` and ``MANIFEST.json`` are the archive's
     own, and stay in it.

3. **Make room, never delete.** Each destination that already has
   something in it is renamed to ``<name>.before-restore-YYYYMMDD-HHMMSS``,
   beside it. Windows refuses to rename a folder or file that another
   program holds open, so while Quant Hub or the daily run has the store
   open, a rename fails. Then every rename already made is undone, and the
   restore stops, having changed nothing.
4. **Unpack** each file to its place, checked to stay inside that place.
5. **Keys.** Each key the export left out is a line reading
   ``"<left out>"``. It's commented out with a note, so the settings read
   cleanly without it, and listed for you to put back.

Restore never changes the store's schema. ``prepare_store`` brings an
older store up to date at the next start, after its own backup.
"""

from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from quant_hub.config import default_settings_path, store_path
from quant_hub.data.archive import LEFT_OUT, Manifest
from quant_hub.services.export import verify
from quant_hub.storage.schema import SCHEMA_VERSION

ASIDE = ".before-restore-"
_SIDECARS = ("-wal", "-shm", "-journal")
_CHUNK = 1 << 20
_SECTION = re.compile(r"^\s*\[\[?\s*([^\]]+?)\s*\]\]?\s*(?:#.*)?$")
_BLANKED = re.compile(r'^(\s*)([^#\s][^=]*=\s*)"' + re.escape(LEFT_OUT) + r'"(.*)$')
_STORE_PATH = re.compile(r"^\s*path\s*=")


class RestoreError(RuntimeError):
    """Restore refused, or stopped; ``problems`` says why. Unless it says
    otherwise, nothing was changed."""

    def __init__(self, message: str, problems: tuple[str, ...] = ()) -> None:
        super().__init__(message)
        self.problems = problems


@dataclass(frozen=True)
class Part:
    name: str               # "home", "store", "store/desk", "include/Documents/x"
    target: Path            # where it goes
    aside: Path | None      # where what was there goes; None: nothing there, or moved with home


@dataclass(frozen=True)
class Plan:
    archive: Path
    manifest: Manifest
    home: Path                                  # the target home
    settings: Path | None                       # the settings file, as restored
    store: Path | None                          # the store, as restored
    parts: tuple[Part, ...]
    moves: tuple[tuple[Path, Path], ...]        # (what's there, where it goes)
    files: tuple[tuple[str, Path], ...]         # (in the archive, on disk), in order
    rewrites: tuple[tuple[str, bytes], ...]     # files written changed: keys, the store path
    not_restored: tuple[str, ...]
    keys: tuple[str, ...]                       # to put back
    store_path_set: bool                        # restore set the settings' [store] path
    done: bool = False


def _under(path: Path, folder: Path) -> bool:
    return path == folder or folder in path.parents


def _has_content(path: Path) -> bool:
    if path.is_dir():
        return any(path.iterdir())
    return path.exists() or path.is_symlink()


def comment_blanked(text: str) -> str:
    """Each ``= "<left out>"`` line commented out, with a note."""
    out = []
    for line in text.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        found = _BLANKED.match(body)
        if found:
            indent, assignment, rest = found.groups()
            body = (f'{indent}# {assignment}"{LEFT_OUT}"{rest}  '
                    "# left out of the export: put it back")
        out.append(body + line[len(line.rstrip("\r\n")):])
    return "".join(out)


def with_store_path(text: str, store: Path) -> str:
    """``text`` with its ``[store] path`` set to ``store``: the line
    replaced, or added under ``[store]``, or a ``[store]`` table put first."""
    quoted = store.as_posix().replace("\\", "\\\\").replace('"', '\\"')
    line = f'path = "{quoted}"  # set by restore\n'
    lines = text.splitlines(keepends=True)
    section, heading = None, None
    for i, raw in enumerate(lines):
        found = _SECTION.match(raw.rstrip("\r\n"))
        if found:
            section = found.group(1)
            if section == "store":
                heading = i
            continue
        if section == "store" and _STORE_PATH.match(raw):
            lines[i] = line
            return "".join(lines)
    if heading is not None:
        lines.insert(heading + 1, line)
        return "".join(lines)
    return f"[store]\n{line}\n" + text


def _top(archive: Path) -> str:
    with zipfile.ZipFile(archive) as z:
        return z.namelist()[0].split("/", 1)[0]


def _aside(path: Path, stamp: str) -> Path:
    candidate = path.with_name(f"{path.name}{ASIDE}{stamp}")
    n = 1
    while candidate.exists():
        candidate = path.with_name(f"{path.name}{ASIDE}{stamp}-{n}")
        n += 1
    return candidate


def plan_restore(archive: Path, home: Path | None = None, *, home_dir: Path | None = None,
                 include_to: Path | None = None, now: datetime | None = None) -> Plan:
    """What a restore of ``archive`` would do (module docstring); it only
    reads. ``home`` restores into another folder; ``home_dir`` is your home
    folder, which include folders go under; ``include_to`` puts them under
    another folder instead. ``RestoreError`` when it can't be restored."""
    archive = Path(archive)
    if archive.name.lower().endswith(".gpg"):
        raise RestoreError(f"{archive.name} is encrypted: decrypt it first, with "
                           f"gpg --output {archive.name[:-4]} --decrypt {archive.name}")
    manifest, problems = verify(archive)
    if manifest is None or problems:
        raise RestoreError(f"{archive.name} wasn't restored: it has "
                           f"{len(problems)} problem{'s' if len(problems) != 1 else ''}",
                           tuple(problems))
    if manifest.schema is not None and manifest.schema > SCHEMA_VERSION:
        raise RestoreError(f"its store has schema {manifest.schema}, written by a newer Quant "
                           f"Hub; this one understands up to {SCHEMA_VERSION}. Update first.")
    elsewhere = home is not None
    target = Path(home if home is not None else default_settings_path().parent)
    target = target.expanduser().resolve()
    home_dir = (home_dir or Path.home()).resolve()
    stamp = f"{(now or datetime.now()):%Y%m%d-%H%M%S}"
    top = _top(archive)
    with zipfile.ZipFile(archive) as z:
        def read(path: str) -> str:
            return z.read(f"{top}/{path}").decode("utf-8")

        # The settings, and where they put the store.
        settings_text = read(manifest.settings) if manifest.settings else None
        settings = (target / manifest.settings.removeprefix("home/") if manifest.settings
                    else target / "settings.toml")
        rewrites: dict[str, str] = {}
        blanked_files = {entry.split(": ", 1)[0] for entry in manifest.blanked}
        for path in sorted(blanked_files):
            if manifest.file(path) is not None:
                rewrites[path] = comment_blanked(read(path))
    store, store_path_set = None, False
    if manifest.store_file:
        text = rewrites.get(manifest.settings or "", settings_text or "")
        wanted = store_path(text, settings).resolve()
        if elsewhere and not _under(wanted, target):
            store = target / Path(manifest.store_file).name
            store_path_set = True
            changed = with_store_path(text, store)
            if store_path(changed, settings).resolve() != store.resolve():
                raise RestoreError("the restored settings couldn't be pointed at the restored "
                                   "store, so nothing was restored")
            rewrites[manifest.settings or "home/settings.toml"] = changed
        else:
            store = wanted

    parts: list[Part] = []
    files: list[tuple[str, Path]] = []
    not_restored: list[str] = []
    moves: list[tuple[Path, Path]] = []

    def place(name: str, where: Path, owned: bool) -> Part:
        """A part at ``where``; ``owned``: it needs moving aside on its own
        (it isn't inside the target home, which moves as a whole)."""
        aside = _aside(where, stamp) if owned and _has_content(where) else None
        if aside is not None:
            moves.append((where, aside))
        part = Part(name, where, aside)
        parts.append(part)
        return part

    place("home", target, owned=True)
    home_files = [f.path for f in manifest.files if f.path.startswith("home/")]
    files += [(p, target / p.removeprefix("home/")) for p in home_files]
    if manifest.settings is None and store_path_set:
        files.append(("home/settings.toml", settings))          # written from rewrites
    if store is not None and manifest.store_file:
        inside = _under(store, target)
        place("store", store, owned=not inside)
        if not inside:
            for suffix in _SIDECARS:
                sidecar = store.with_name(store.name + suffix)
                if sidecar.exists():
                    moves.append((sidecar, _aside(sidecar, stamp)))
        files.append((manifest.store_file, store))
        beside = sorted({f.path.split("/")[1] for f in manifest.files
                         if f.path.startswith("store/") and f.path != manifest.store_file})
        for folder in beside:
            where = store.parent / folder
            place(f"store/{folder}", where, owned=not _under(where, target))
            prefix = f"store/{folder}/"
            files += [(f.path, where / f.path.removeprefix(prefix))
                      for f in manifest.files if f.path.startswith(prefix)]
    root = include_to.expanduser().resolve() if include_to is not None else (
        None if elsewhere else home_dir)
    recorded = set(manifest.includes)
    for place_name in manifest.includes:
        relative = place_name.removeprefix("include").lstrip("/")
        if root is None:
            not_restored.append(f"{place_name}/: restoring into another folder, include "
                                "folders go back only with an include folder named")
            continue
        where = root / relative
        if not relative or _under(home_dir, where) or _under(target, where):
            not_restored.append(f"{place_name}/: too wide to put back automatically; unzip "
                                "it by hand")
            continue
        place(place_name, where, owned=True)
        prefix = f"{place_name}/"
        files += [(f.path, where / f.path.removeprefix(prefix))
                  for f in manifest.files if f.path.startswith(prefix)]
    orphans = sorted({f.path for f in manifest.files if f.path.startswith("include/")
                      and not any(f.path.startswith(f"{r}/") for r in recorded)})
    if orphans:
        not_restored.append(f"{len(orphans)} files under include/ that the archive doesn't "
                            "place: unzip them by hand")

    # Every file stays inside its place, no two land on one path, the parts
    # don't overlap, and the archive isn't inside anything that moves.
    for path, where in files:
        if not any(_under(where.resolve(), p.target.resolve()) for p in parts):
            raise RestoreError(f"{path} would land outside every place it may go")
    destinations = [where for _, where in files]
    if len(set(destinations)) != len(destinations):
        raise RestoreError("two files in the archive would land on one path")
    # A part inside the target home moves with it; every other part owns its
    # place, and no two owned places may nest.
    owned = [p for p in parts if p.name == "home" or not _under(p.target, target)]
    for i, a in enumerate(owned):
        for b in owned[i + 1:]:
            if _under(a.target, b.target) or _under(b.target, a.target):
                raise RestoreError(f"{a.name} and {b.name} would overlap, at {a.target} and "
                                   f"{b.target}; nothing was restored")
    for source, _ in moves:
        if _under(archive.resolve(), source.resolve()):
            raise RestoreError(f"the archive is inside {source}, which the restore moves "
                               "aside: move the archive out of it first")
    keys = tuple(f"{entry.split(': ', 1)[1]} in "
                 f"{dict(files).get(entry.split(': ', 1)[0], entry.split(': ', 1)[0])}"
                 for entry in manifest.blanked)
    return Plan(archive, manifest, target, settings if (manifest.settings or store_path_set)
                else None, store, tuple(parts), tuple(moves), tuple(files),
                tuple((p, t.encode("utf-8")) for p, t in sorted(rewrites.items())),
                tuple(not_restored), keys, store_path_set)


def restore(plan: Plan) -> Plan:
    """Do ``plan``: move aside, then unpack. If a move fails, every move
    already made is undone and ``RestoreError`` says so: nothing changed."""
    done: list[tuple[Path, Path]] = []
    for source, aside in plan.moves:
        try:
            source.rename(aside)
        except OSError as exc:
            undone = []
            for moved, where in reversed(done):
                try:
                    where.rename(moved)
                except OSError as back:            # say exactly what's where
                    undone.append(f"{moved} is still at {where}: {back}")
            if undone:
                raise RestoreError("stopped partway: some of what was there couldn't be moved "
                                   "back", tuple(undone)) from exc
            raise RestoreError(f"nothing was changed: {source} couldn't be moved aside "
                               f"({exc.strerror or exc}). Close Quant Hub, and anything else "
                               "using its files, then try again.") from exc
        done.append((source, aside))
    rewrites = dict(plan.rewrites)
    top = _top(plan.archive)
    try:
        with zipfile.ZipFile(plan.archive) as z:
            for path, where in plan.files:
                where.parent.mkdir(parents=True, exist_ok=True)
                if path in rewrites:
                    where.write_bytes(rewrites[path])
                    continue
                with z.open(f"{top}/{path}") as source, where.open("wb") as target:
                    while chunk := source.read(_CHUNK):
                        target.write(chunk)
    except OSError as exc:
        aside = "; ".join(f"{s} is at {a}" for s, a in done) or "nothing was moved aside"
        raise RestoreError(f"stopped partway while unpacking ({exc}). What was there is "
                           f"safe: {aside}") from exc
    return replace(plan, done=True)
