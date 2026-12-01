"""Put an export back, with Quant Hub closed (D122).

    python -m quant_hub.restore ARCHIVE [--home DIR] [--include-to DIR] [--dry-run] [--json]

It verifies the archive first and refuses one with any problem. Then it
renames whatever is in the way to ``<name>.before-restore-<time>`` (nothing
is ever deleted) and unpacks the state folder, the store, and the include
folders (``services/restore.py``). If Quant Hub or the daily run holds the
store open, a rename fails, every rename is undone, and it stops with
nothing changed.

* ``--dry-run`` checks the archive and says what it would do, changing
  nothing.
* ``--home DIR`` restores into another folder, for a drill or a look. The
  store goes inside it, whatever the restored settings said, and include
  folders go back only with ``--include-to DIR``. So nothing outside those
  folders is touched. Point ``QUANT_HUB_SETTINGS`` at the restored settings
  to use it.

Keys the export left out come back commented out; it lists each one to
put back.

An encrypted archive (``.zip.gpg``, the copy off the machine, D123) is
decrypted first, into a temporary folder removed afterwards; gpg asks for
the key's passphrase.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from quant_hub.config import AppConfig, default_settings_path, load_config
from quant_hub.console import safe_console
from quant_hub.services.offsite import OffsiteError, decrypt, find_gpg
from quant_hub.services.restore import Plan, RestoreError, plan_restore, restore


def _decrypt(archive: Path, scratch: Path) -> Path:
    """An encrypted archive (the copy off the machine, D123) decrypted into
    ``scratch``, which is removed after the restore. gpg asks for the key's
    passphrase itself. On a new machine, import the key first:
    ``gpg --import <the key's stored copy>``."""
    settings = default_settings_path()
    config = load_config(settings)[0] if settings.exists() else AppConfig()
    gpg = find_gpg(config.backup_gpg)
    if gpg is None:
        raise RestoreError("decrypting needs gpg: install Git for Windows, or set [backup] gpg")
    try:
        return decrypt(archive, scratch / archive.name[:-4], gpg)
    except OffsiteError as exc:
        raise RestoreError(f"{archive.name} couldn't be decrypted: {exc}. On a new machine, "
                           "import the key first: gpg --import <its stored copy>") from exc


def text_restore(plan: Plan) -> str:
    m = plan.manifest
    verb = "restored" if plan.done else "would restore"
    lines = [f"{plan.archive.name}: sound, written {m.created:%Y-%m-%d %H:%M} by Quant Hub "
             f"{m.quant_hub}; {len(plan.files)} files {verb}"]
    for part in plan.parts:
        count = sum(1 for _, where in plan.files if where == part.target or part.target in
                    where.parents)
        lines.append(f"  {part.name:<10} -> {part.target} ({count} files)")
        if part.aside is not None:
            lines.append(f"  {'':<10}    what was there {'went' if plan.done else 'goes'} to "
                         f"{part.aside}")
    shown = {part.target for part in plan.parts}
    lines += [f"  {'':<10}    {source} {'went' if plan.done else 'goes'} to {aside}"
              for source, aside in plan.moves if source not in shown]
    if plan.store_path_set:
        lines.append(f"  the restored settings' [store] path {'is' if plan.done else 'will be'} "
                     f"{plan.store}, so nothing reaches the store in use")
    lines += [f"  not restored: {line}" for line in plan.not_restored]
    lines += [f"  put back: {key}" for key in plan.keys]
    if plan.done:
        if plan.settings is not None and plan.home != Path.home() / ".quant_hub":
            lines.append(f"  to use it: QUANT_HUB_SETTINGS={plan.settings}")
        lines.append("  the next start brings an older store up to date, after a backup")
    else:
        lines.append("  nothing changed (dry run)")
    return "\n".join(lines)


def json_restore(plan: Plan) -> dict:
    return {"archive": str(plan.archive), "done": plan.done, "home": str(plan.home),
            "settings": str(plan.settings) if plan.settings else None,
            "store": str(plan.store) if plan.store else None,
            "store_path_set": plan.store_path_set,
            "parts": [{"name": p.name, "target": str(p.target),
                       "aside": str(p.aside) if p.aside else None} for p in plan.parts],
            "moves": [{"from": str(s), "to": str(a)} for s, a in plan.moves],
            "files": len(plan.files), "not_restored": list(plan.not_restored),
            "keys_to_put_back": list(plan.keys)}


def main(argv: list[str] | None = None) -> int:
    safe_console()
    parser = argparse.ArgumentParser(prog="python -m quant_hub.restore",
                                     description="Put an export back, with Quant Hub closed.")
    parser.add_argument("archive", type=Path, help="the export's .zip, or .zip.gpg")
    parser.add_argument("--home", type=Path,
                        help="restore into this folder instead of the state folder")
    parser.add_argument("--include-to", type=Path,
                        help="put include folders under this folder instead of your home folder")
    parser.add_argument("--dry-run", action="store_true", help="say what it would do; change "
                                                               "nothing")
    parser.add_argument("--json", action="store_true", help="JSON for an agent")
    args = parser.parse_args(argv)
    try:
        with tempfile.TemporaryDirectory(prefix="quanthub-decrypting-") as scratch:
            archive = args.archive
            if archive.name.lower().endswith(".gpg"):
                archive = _decrypt(archive, Path(scratch))
            plan = plan_restore(archive, args.home, include_to=args.include_to)
            if not args.dry_run:
                plan = restore(plan)
    except RestoreError as exc:
        if args.json:
            print(json.dumps({"archive": str(args.archive), "done": False, "error": str(exc),
                              "problems": list(exc.problems)}, indent=1))
        else:
            print(f"{exc}", file=sys.stderr)
            for line in exc.problems:
                print(f"  ! {line}", file=sys.stderr)
        return 1
    print(json.dumps(json_restore(plan), indent=1) if args.json else text_restore(plan))
    return 0


if __name__ == "__main__":
    sys.exit(main())
