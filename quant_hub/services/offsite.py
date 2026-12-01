"""The encrypted copy off the machine (D123).

    copy_offsite(settings_path, config, now)   -> Copied   (the daily run's step)
    decrypt(archive, target, gpg)              -> target   (before a restore)

A copy on the same disk survives a bad write, not a dead disk. So the daily
run, after its local copy, also exports everything (``services/export.py``),
encrypts the archive, and puts it in ``[backup] offsite``: a folder a cloud
drive syncs. Each step goes ahead when an earlier one fails, as the run's
steps do (D109).

1. **Export** to the state folder: ``quanthub-export-<time>.zip``.
2. **Encrypt** it with ``gpg`` to the key ``[backup] recipient`` names:
   ``gpg --batch --yes --trust-model always --recipient <fingerprint>
   --output <name>.zip.gpg.partial --encrypt <name>.zip``. Then rename it
   ``<name>.zip.gpg``. The rename comes last, so a cloud drive never uploads
   half a file. The fingerprint is pinned in settings, so no question of
   which key, or of trusting it, comes up.
3. **Delete the plaintext,** whether or not step 2 worked.
4. **Prune** the folder to ``data/archive.retained``'s set: the newest
   ``offsite_keep``, and the newest of each of the last ``offsite_months``
   months. Only names an export writes are ever deleted, and a
   ``.partial`` left by a run that stopped partway.

**Why public-key encryption.** The archive is encrypted to the key's
public half. Its secret half (under its own passphrase) lives off the
machine: a password manager, and a USB stick or paper. So the unattended
run holds no secret at all, and the cloud folder only ever holds
ciphertext and dated names. Decrypting needs the secret half: on a new
machine it's imported first (``gpg --import``), and ``gpg`` asks for its
passphrase itself.

**Which gpg.** ``[backup] gpg`` when set, else ``gpg`` on the path, else
Git for Windows' copy (``Program Files\\Git\\usr\\bin\\gpg.exe``), so there's
no new dependency. That copy is an MSYS2 program, which takes a keyring
folder (``GNUPGHOME``) only in its own form (``/c/Users/...``); one given in
Windows' form is converted for it. File names in Windows' form are fine.
A keyring folder needs a short path: gpg-agent's socket inside it has a
limit of about 100 characters. The default, ``~/.gnupg``, is well inside it.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from quant_hub.config import AppConfig
from quant_hub.data.archive import archive_time, retained
from quant_hub.services.export import export_everything

ENCRYPTED = ".zip.gpg"
PARTIAL = ".partial"
_GIT_GPG = Path("Git") / "usr" / "bin" / "gpg.exe"


class OffsiteError(RuntimeError):
    """The off-machine copy couldn't be made, or an archive decrypted."""


@dataclass(frozen=True)
class Copied:
    path: Path              # the encrypted archive
    size: int
    pruned: tuple[Path, ...]


def find_gpg(configured: Path | None = None) -> Path | None:
    """``configured`` if it exists, else ``gpg`` on the path, else Git for
    Windows' copy; None when there's none."""
    if configured is not None:
        return Path(configured) if Path(configured).is_file() else None
    found = shutil.which("gpg")
    if found:
        return Path(found)
    for root in (os.environ.get("ProgramFiles"), os.environ.get("ProgramW6432")):
        if root and (Path(root) / _GIT_GPG).is_file():
            return Path(root) / _GIT_GPG
    return None


def _msys(gpg: Path) -> bool:
    """An MSYS2 build (Git for Windows' gpg) ships its runtime beside it."""
    return (gpg.parent / "msys-2.0.dll").is_file()


def _env(gpg: Path) -> dict[str, str]:
    env = dict(os.environ)
    home = env.get("GNUPGHOME", "")
    if home and _msys(gpg) and len(home) > 2 and home[1] == ":":
        env["GNUPGHOME"] = f"/{home[0].lower()}{Path(home).as_posix()[2:]}"
    return env


def _run(gpg: Path, *args: str) -> None:
    try:
        done = subprocess.run([str(gpg), *args], env=_env(gpg), capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=600)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise OffsiteError(f"gpg didn't run: {exc}") from exc
    if done.returncode != 0:
        said = [line for line in done.stderr.splitlines() if line.strip()]
        raise OffsiteError(f"gpg failed: {said[-1] if said else f'exit {done.returncode}'}")


def encrypt(plain: Path, target: Path, recipient: str, gpg: Path) -> Path:
    """``plain`` encrypted to ``recipient`` at ``target``: written as
    ``<target>.partial``, then renamed, so ``target`` is whole or absent."""
    partial = target.with_name(target.name + PARTIAL)
    try:
        _run(gpg, "--batch", "--yes", "--trust-model", "always", "--recipient", recipient,
             "--output", str(partial), "--encrypt", str(plain))
        os.replace(partial, target)
    finally:
        partial.unlink(missing_ok=True)
    return target


def decrypt(archive: Path, target: Path, gpg: Path) -> Path:
    """``archive`` decrypted to ``target``. Not in batch mode: gpg asks for
    the key's passphrase itself when it needs it."""
    _run(gpg, "--yes", "--output", str(target), "--decrypt", str(archive))
    return target


def archives(folder: Path) -> list[tuple[datetime, Path]]:
    """The encrypted archives in ``folder``, oldest first, by the time in
    their names."""
    if not folder.is_dir():
        return []
    found = [(archive_time(p.name), p) for p in folder.iterdir()
             if p.is_file() and p.name.endswith(ENCRYPTED)]
    return sorted((t, p) for t, p in found if t is not None)


def prune(folder: Path, now: datetime, keep: int, months: int) -> tuple[Path, ...]:
    """Delete what ``retained`` doesn't keep, and any ``.partial`` an earlier
    run left; nothing else in ``folder`` is touched. Returns what went."""
    found = archives(folder)
    kept = retained([t for t, _ in found], now, keep, months)
    gone = [p for t, p in found if t not in kept]
    gone += [p for p in folder.iterdir() if p.is_file() and p.name.endswith(ENCRYPTED + PARTIAL)
             and archive_time(p.name) is not None]
    for path in gone:
        path.unlink(missing_ok=True)
    return tuple(sorted(gone))


def copy_offsite(settings_path: Path, config: AppConfig, now: datetime) -> Copied:
    """The daily run's step (module docstring). ``OffsiteError`` when it's
    set up wrong or gpg fails; the plaintext never outlives the call."""
    if config.backup_offsite is None:
        raise OffsiteError("no [backup] offsite folder is set")
    if not config.backup_recipient:
        raise OffsiteError("[backup] recipient isn't set: the key's fingerprint, from "
                           "gpg --list-keys")
    gpg = find_gpg(config.backup_gpg)
    if gpg is None:
        raise OffsiteError("no gpg found: install Git for Windows, or set [backup] gpg")
    folder = Path(config.backup_offsite)
    folder.mkdir(parents=True, exist_ok=True)
    state = Path(settings_path).expanduser().resolve().parent
    exported = export_everything(settings_path, config, state, now=now)
    try:
        target = encrypt(exported.path, folder / (exported.path.stem + ENCRYPTED),
                         config.backup_recipient, gpg)
    finally:
        exported.path.unlink(missing_ok=True)
    pruned = prune(folder, now, config.backup_offsite_keep, config.backup_offsite_months)
    return Copied(target, target.stat().st_size, pruned)
