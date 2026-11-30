"""Export everything git doesn't hold into one archive, or check one (D118).

    python -m quant_hub.export [--out PATH] [--with-keys] [--with-backups] [--json]
    python -m quant_hub.export --verify ARCHIVE [--json]

The archive holds the store and every table as CSV, the state folder (the
settings file's folder), the folders in ``[export] include``, a README and
a manifest of every file's SHA-256 (``services/export.py``). ``--out`` is a
``.zip`` path or a folder to name it in; the default is your home folder,
outside any repository, since the archive holds your data.

An export only reads: the store through SQLite's online backup, everything
else as it is on disk. Keys in TOML files are left out unless
``--with-keys``; older copies of the store unless ``--with-backups``.

``--verify`` checks an archive: every file's hash, every table's rows, and
the store's integrity. It exits 1 on any problem, and says what.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from quant_hub.config import AppConfig, default_settings_path, load_config
from quant_hub.console import safe_console
from quant_hub.services.export import Exported, export_everything, verify


def _settings() -> tuple[Path, AppConfig]:
    """The settings file and what it says. A missing one means the defaults,
    and it isn't written here: an export changes nothing."""
    path = default_settings_path()
    if not path.exists():
        return path, AppConfig()
    config, problems = load_config(path)
    for problem in problems:
        print(f"settings: {problem}", file=sys.stderr)
    return path, config


def _size(n: int) -> str:
    return f"{n / 1024 / 1024:,.1f} MB" if n >= 1024 * 1024 else f"{n / 1024:,.0f} KB"


def text_exported(done: Exported) -> str:
    m = done.manifest
    lines = [f"exported to {done.path} ({_size(done.size)}): {len(m.files)} files, "
             f"{len(m.tables)} tables" + (f", the store at schema {m.schema}"
                                          if m.store_file else ", no store")]
    for x in m.left_out:
        lines.append(f"  left out: {x.what}: {x.why}" + (f" ({x.flag} takes it)" if x.flag else ""))
    lines += [f"  key left out: {name}" for name in m.blanked]
    lines.append("  it holds your data: keep it private")
    return "\n".join(lines)


def json_exported(done: Exported) -> dict:
    m = done.manifest
    return {"archive": str(done.path), "bytes": done.size, "files": len(m.files),
            "tables": len(m.tables), "schema": m.schema, "store": m.store_file is not None,
            "left_out": [{"what": x.what, "why": x.why, "flag": x.flag} for x in m.left_out],
            "keys_left_out": list(m.blanked)}


def main(argv: list[str] | None = None) -> int:
    safe_console()
    parser = argparse.ArgumentParser(prog="python -m quant_hub.export",
                                     description="Export everything git doesn't hold, or "
                                                 "check an export.")
    parser.add_argument("--out", type=Path, default=None,
                        help="a .zip path, or a folder to name it in (default: your home folder)")
    parser.add_argument("--with-keys", action="store_true",
                        help="keep the keys in TOML files (left out by default)")
    parser.add_argument("--with-backups", action="store_true",
                        help="take the store's older copies too (left out by default)")
    parser.add_argument("--verify", type=Path, metavar="ARCHIVE",
                        help="check an archive instead of writing one")
    parser.add_argument("--json", action="store_true", help="JSON for an agent")
    args = parser.parse_args(argv)
    if args.verify is not None:
        manifest, problems = verify(args.verify)
        if args.json:
            print(json.dumps({"archive": str(args.verify), "ok": not problems,
                              "problems": problems,
                              "created": manifest.created.isoformat() if manifest else None,
                              "files": len(manifest.files) if manifest else 0,
                              "tables": len(manifest.tables) if manifest else 0}, indent=1))
        elif problems:
            print(f"{args.verify}: {len(problems)} problem{'s' if len(problems) != 1 else ''}")
            print("\n".join(f"  ! {p}" for p in problems))
        else:
            assert manifest is not None
            print(f"{args.verify}: sound. {len(manifest.files)} files and "
                  f"{len(manifest.tables)} tables, written {manifest.created:%Y-%m-%d %H:%M} "
                  f"by Quant Hub {manifest.quant_hub}")
        return 1 if problems else 0
    settings_path, config = _settings()
    try:
        done = export_everything(settings_path, config, args.out or Path.home(),
                                 with_keys=args.with_keys, with_backups=args.with_backups)
    except (OSError, sqlite3.Error) as exc:
        print(f"nothing exported: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(json_exported(done), indent=1) if args.json else text_exported(done))
    return 0


if __name__ == "__main__":
    sys.exit(main())
