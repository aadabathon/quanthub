"""The encrypted copy off the machine (D123): what's kept, gpg both ways
with a throwaway key, the daily step end to end, and a restore from it.

The gpg tests make their own keyring in ``tmp_path`` (``GNUPGHOME``), with
a key that has no passphrase, and stop its agent after. They skip where
there's no gpg. No test touches a real keyring, the live store or the real
home folder.
"""

import random
import shutil
import subprocess
import tempfile
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from export_fixtures import NOW, dump, make_home
from quant_hub import restore as restore_cli
from quant_hub.config import SETTINGS_ENV
from quant_hub.data.archive import archive_name, archive_time, retained
from quant_hub.services import offsite
from quant_hub.services.export import verify
from quant_hub.services.offsite import (
    OffsiteError,
    copy_offsite,
    decrypt,
    encrypt,
    find_gpg,
    prune,
)

GPG = find_gpg()
needs_gpg = pytest.mark.skipif(GPG is None, reason="needs gpg (Git for Windows has one)")


# ------------------------------------------------------------ what's kept
def kept_by_definition(times, now, keep, months):
    """The rule as the plan states it, written the slow way."""
    newest = set(sorted(times, reverse=True)[:keep])
    current = now.year * 12 + now.month - 1
    monthly = set()
    for back in range(months):
        index = current - back
        year, month = divmod(index, 12)
        in_month = [t for t in times if (t.year, t.month) == (year, month + 1)]
        if in_month:
            monthly.add(max(in_month))
    return newest | monthly


def test_what_is_kept_is_the_newest_and_one_a_month_never_more_than_their_sum():
    rng = random.Random(121)
    now = datetime(2026, 11, 30, 7, 0)
    for _ in range(300):
        keep, months = rng.randint(1, 20), rng.randint(0, 30)
        times = list({now - timedelta(minutes=rng.randint(0, 3 * 365 * 24 * 60))
                      for _ in range(rng.randint(0, 120))})
        kept = retained(times, now, keep, months)
        assert kept == kept_by_definition(times, now, keep, months)
        assert kept <= set(times) and len(kept) <= keep + months


def test_a_daily_history_keeps_two_weeks_and_two_years_of_months():
    now = datetime(2026, 11, 30, 7, 0)
    daily = [now - timedelta(days=d) for d in range(3 * 365)]
    kept = retained(daily, now, 14, 24)
    assert len(kept) == 14 + 24 - 1               # this month's newest is among the 14
    assert min(kept) == datetime(2024, 12, 31, 7, 0)
    with pytest.raises(ValueError):
        retained(daily, now, 0, 24)


def test_an_archives_time_is_read_from_its_name():
    assert archive_time(archive_name(NOW) + ".zip.gpg") == NOW
    assert archive_time("quanthub-export-20261399-070000.zip.gpg") is None   # no 13th month
    assert archive_time("notes.txt") is None


def test_pruning_deletes_only_archives_out_of_the_kept_set_and_stale_partials(tmp_path):
    now = datetime(2026, 11, 30, 7, 0)
    times = [now - timedelta(days=d) for d in range(0, 400, 3)]
    for t in times:
        (tmp_path / f"{archive_name(t)}.zip.gpg").write_bytes(b"x")
    (tmp_path / f"{archive_name(times[0])}.zip.gpg.partial").write_bytes(b"half")
    (tmp_path / "notes.txt").write_text("mine", encoding="utf-8")
    (tmp_path / f"{archive_name(times[-1])}.zip").write_bytes(b"not encrypted")
    gone = prune(tmp_path, now, 14, 24)
    left = {p.name for p in tmp_path.iterdir()}
    assert {f"{archive_name(t)}.zip.gpg" for t in retained(times, now, 14, 24)} | {
        "notes.txt", f"{archive_name(times[-1])}.zip"} == left
    assert len(gone) == len(times) - len(retained(times, now, 14, 24)) + 1


# ------------------------------------------------------------ gpg
@pytest.fixture
def keyring(monkeypatch):
    """A throwaway keyring with one key and no passphrase; its fingerprint.
    It's in a short temporary folder, not ``tmp_path``: gpg-agent's socket
    path has a length limit (about 100 characters), which pytest's long
    folder names pass."""
    home = Path(tempfile.mkdtemp(prefix="qhg-"))
    monkeypatch.setenv("GNUPGHOME", str(home))
    env = offsite._env(GPG)
    try:
        subprocess.run([str(GPG), "--batch", "--passphrase", "", "--quick-generate-key",
                        "Quant Hub test", "default", "default", "never"], env=env, check=True,
                       capture_output=True)
        listed = subprocess.run([str(GPG), "--list-keys", "--with-colons"], env=env, check=True,
                                capture_output=True, text=True).stdout
        yield next(line.split(":")[9] for line in listed.splitlines() if line.startswith("fpr:"))
    finally:
        gpgconf = shutil.which("gpgconf") or GPG.with_name("gpgconf.exe")
        subprocess.run([str(gpgconf), "--kill", "all"], env=env, capture_output=True)
        shutil.rmtree(home, ignore_errors=True)


@needs_gpg
def test_an_archive_encrypts_and_decrypts_to_the_same_bytes(tmp_path, keyring):
    plain = tmp_path / "a folder" / "x.zip"
    plain.parent.mkdir()
    plain.write_bytes(bytes(range(256)) * 400)
    target = encrypt(plain, tmp_path / "x.zip.gpg", keyring, GPG)
    assert target.is_file() and not (tmp_path / "x.zip.gpg.partial").exists()
    assert plain.read_bytes()[:256] not in target.read_bytes()
    assert decrypt(target, tmp_path / "back.zip", GPG).read_bytes() == plain.read_bytes()


@needs_gpg
def test_a_failed_encryption_leaves_no_file_behind(tmp_path, keyring):
    (tmp_path / "x.zip").write_bytes(b"data")
    with pytest.raises(OffsiteError, match="gpg failed"):
        encrypt(tmp_path / "x.zip", tmp_path / "x.zip.gpg", "0" * 40, GPG)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["x.zip"]


@needs_gpg
def test_two_daily_runs_leave_two_archives_and_no_plaintext(tmp_path, keyring):
    settings, config, user = make_home(tmp_path)
    cloud = tmp_path / "cloud"
    config = replace(config, backup_offsite=cloud, backup_recipient=keyring.upper())
    first = copy_offsite(settings, config, NOW)
    second = copy_offsite(settings, config, NOW + timedelta(days=1))
    assert sorted(p.name for p in cloud.iterdir()) == [first.path.name, second.path.name]
    assert first.path.name == "quanthub-export-20261130-070512.zip.gpg"
    # The plaintext export was made in the state folder and is gone.
    assert not list(settings.parent.glob("quanthub-export-2026113*"))
    back = decrypt(second.path, tmp_path / "back.zip", GPG)
    manifest, problems = verify(back)
    assert problems == [] and manifest.store_file == "store/market_data.db"


def test_a_copy_set_up_wrong_says_what_to_fix(tmp_path):
    settings, config, _ = make_home(tmp_path)
    with pytest.raises(OffsiteError, match="no \\[backup\\] offsite"):
        copy_offsite(settings, config, NOW)
    config = replace(config, backup_offsite=tmp_path / "cloud")
    with pytest.raises(OffsiteError, match="recipient isn't set"):
        copy_offsite(settings, config, NOW)
    config = replace(config, backup_recipient="A" * 40, backup_gpg=tmp_path / "no-gpg.exe")
    with pytest.raises(OffsiteError, match="no gpg found"):
        copy_offsite(settings, config, NOW)
    assert not list(settings.parent.glob("quanthub-export-2026113*"))


def test_git_for_windows_gpg_gets_its_keyring_in_its_own_form(tmp_path, monkeypatch):
    msys = tmp_path / "usr" / "bin"
    msys.mkdir(parents=True)
    (msys / "msys-2.0.dll").write_bytes(b"")
    monkeypatch.setenv("GNUPGHOME", "C:\\Users\\someone\\keys")
    assert offsite._env(msys / "gpg.exe")["GNUPGHOME"] == "/c/Users/someone/keys"
    assert offsite._env(tmp_path / "gpg.exe")["GNUPGHOME"] == "C:\\Users\\someone\\keys"


@needs_gpg
def test_restore_decrypts_an_off_machine_copy_first(tmp_path, keyring, monkeypatch, capsys):
    settings, config, user = make_home(tmp_path)
    copied = copy_offsite(settings, replace(config, backup_offsite=tmp_path / "cloud",
                                            backup_recipient=keyring), NOW)
    monkeypatch.setenv(SETTINGS_ENV, str(settings))
    drill = tmp_path / "drill"
    assert restore_cli.main([str(copied.path), "--home", str(drill)]) == 0
    assert "restored" in capsys.readouterr().out
    assert dump(drill / "market_data.db") == dump(config.db_path)
    # The made-up debt went with it (D191), and only encrypted.
    assert any("liabilities" in line and "Loan A" in line for line in dump(drill / "market_data.db"))
    assert b"Loan A" not in copied.path.read_bytes()
    assert sorted(p.name for p in copied.path.parent.iterdir()) == [copied.path.name]
