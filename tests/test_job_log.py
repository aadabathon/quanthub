"""A scheduled job that dies is named by ``desk status`` (D201), even when it
died before the store opened and nothing in the store knows it ran."""

import subprocess
import sys
from datetime import datetime, timedelta

import pytest

from quant_hub import chains, desk, snapshot
from quant_hub.config import SETTINGS_ENV
from quant_hub.services.desk_report import JOB_LIMIT, job_report
from quant_hub.storage import job_log
from quant_hub.storage.bar_store import StorageError
from quant_hub.storage.job_log import CHAINS, SNAPSHOT, JobRun, log_path, logged, read

NOW = datetime(2026, 11, 23, 8, 0)               # a Monday; five sessions back is 11-16


@pytest.fixture
def store(tmp_path):
    return tmp_path / "market_data.db"


# ------------------------------------------------------------- the whole way
def test_a_job_that_dies_before_the_store_opens_is_named_by_desk_status(
        store, monkeypatch, capsys):
    """The real commands and the real ``build_core``, on a store that won't
    open. Then it opens again, as it did on 2026-12-28, and knows nothing."""
    settings = store.with_name("settings.toml")
    settings.write_text('[store]\npath = "market_data.db"\n[collect]\nchains = ["SPY"]\n',
                        encoding="utf-8")
    monkeypatch.setenv(SETTINGS_ENV, str(settings))
    store.write_bytes(b"not a database, whatever its name says" * 100)
    for job in (snapshot, chains):
        with pytest.raises(StorageError):
            job.main([])
    store.unlink()
    capsys.readouterr()

    assert desk.main(["status"]) == 1
    out = capsys.readouterr().out
    assert "  - the option-chain run that started " in out        # a note, as missing chains are
    (line,) = [x for x in out.splitlines() if x.startswith("  ! the daily run that started ")]
    assert " died: StorageError: could not " in line and "not a database" in line


def test_a_killed_job_leaves_a_start_with_no_end(store):
    code = ("import os, sys; from quant_hub.storage.job_log import logged; "
            "logged('snapshot', sys.argv[1], lambda: os._exit(3))")
    assert subprocess.run([sys.executable, "-c", code, str(store)]).returncode == 3
    (run,) = read(store)
    assert run.job == SNAPSHOT and run.ended_at is None and run.code is None


# ------------------------------------------------------------------ the file
def test_the_start_is_written_before_the_work_and_the_end_after(store):
    during = []

    def work():
        during.extend(read(store))
        return 1

    assert logged(CHAINS, store, work) == 1
    (before,), (after,) = during, read(store)
    assert before.ended_at is None and before.started_at == after.started_at
    assert after.ended_at >= after.started_at and (after.code, after.error) == (1, "")
    assert not store.exists()                     # only where the store is: never opened


@pytest.mark.parametrize("exc, said", [
    (ValueError("the \u03b2 fit\nfailed"), "ValueError: the \u03b2 fit failed"),    # on one line
    (KeyboardInterrupt(), "KeyboardInterrupt:"),
    (OSError("x" * 5000), "OSError: " + "x" * (job_log.ERROR_LENGTH - 9)),
])
def test_an_exception_is_written_down_and_still_raised(store, exc, said):
    def work():
        raise exc
    with pytest.raises(type(exc)):
        logged(SNAPSHOT, store, work)
    (run,) = read(store)
    assert (run.code, run.error) == (1, said) and run.ended_at is not None


def test_each_job_has_its_own_file(store):
    logged(SNAPSHOT, store, lambda: 0)
    logged(CHAINS, store, lambda: 0)
    assert {r.job for r in read(store)} == {SNAPSHOT, CHAINS}
    assert log_path(store, SNAPSHOT) != log_path(store, CHAINS)


def test_a_line_cut_short_costs_only_itself(store):
    path = log_path(store, SNAPSHOT)
    logged(SNAPSHOT, store, lambda: 0)
    path.write_bytes(path.read_bytes()[:-20] + b"\x00\xff")     # the power went mid-write
    logged(SNAPSHOT, store, lambda: 0)
    torn, whole = read(store)
    assert torn.ended_at is None and whole.code == 0


def test_the_file_stays_short_and_keeps_the_newest(store):
    path = log_path(store, SNAPSHOT)
    for _ in range(job_log.TRIM_AT):              # twice the lines it may hold
        logged(SNAPSHOT, store, lambda: 0)
        assert len(path.read_text(encoding="utf-8").splitlines()) <= job_log.TRIM_AT + 2
    assert logged(SNAPSHOT, store, lambda: 7) == 7
    assert read(store)[-1].code == 7
    assert [p.name for p in path.parent.iterdir()] == [path.name]


def test_a_file_that_cant_be_written_never_stops_the_job(store, capsys):
    (store.parent / "desk").write_text("a file where the folder goes", encoding="utf-8")
    assert logged(SNAPSHOT, store, lambda: 0) == 0
    assert "job log not written" in capsys.readouterr().err
    assert read(store) == ()


# --------------------------------------------------------------- desk status
def ran(job, started, minutes=5, error="", code=0):
    ended = None if minutes is None else started + timedelta(minutes=minutes)
    return JobRun(job, started, ended, code if ended else None, error)


SEVEN = datetime(2026, 11, 23, 7, 0)
CRASH = "StorageError: could not prepare market_data.db"


def test_a_daily_run_that_died_is_a_problem_until_a_later_one_reaches_its_end():
    dead = ran(SNAPSHOT, SEVEN, error=CRASH, code=1)
    problems, notes, data = job_report([dead], NOW)
    assert problems == [f"the daily run that started 2026-11-23 07:00 died: {CRASH}"]
    assert notes == [] and data == {"not_ended": [], "died": [
        {"job": "snapshot", "started_at": "2026-11-23T07:00:00",
         "ended_at": "2026-11-23T07:05:00", "error": CRASH}]}
    going = ran(SNAPSHOT, SEVEN + timedelta(minutes=50), minutes=None)
    assert job_report([dead, going], NOW)[0] == problems         # not made good yet
    # A failed run (code 1) reached its end: the store has it, and status says why.
    later = ran(SNAPSHOT, SEVEN + timedelta(minutes=30), code=1)
    assert job_report([dead, later], NOW)[:2] == (
        [], [problems[0] + "; a later run reached its end"])
    assert job_report([ran(SNAPSHOT, SEVEN - timedelta(hours=1)), dead], NOW)[0] == problems


def test_an_option_chain_run_that_died_is_a_note():
    problems, notes, _ = job_report([ran(CHAINS, SEVEN, error=CRASH, code=1)], NOW)
    assert problems == []
    assert notes == [f"the option-chain run that started 2026-11-23 07:00 died: {CRASH}"]


def test_a_start_with_no_end_is_running_until_its_limit_and_dead_after():
    problems, notes, data = job_report(
        [ran(SNAPSHOT, NOW - JOB_LIMIT + timedelta(seconds=1), minutes=None)], NOW)
    assert problems == [] and data["died"] == [] and len(data["not_ended"]) == 1
    assert notes == ["the daily run that started 2026-11-23 07:00 hasn't ended yet: it's still "
                     "running, or it was stopped"]
    problems, notes, data = job_report([ran(SNAPSHOT, NOW - JOB_LIMIT, minutes=None)], NOW)
    assert problems == ["the daily run that started 2026-11-23 07:00 never ended: it was "
                        "stopped partway, or it's stuck"]
    assert notes == [] and data["died"][0]["ended_at"] is None and data["not_ended"] == []


def test_the_newest_death_speaks_for_five_sessions_of_them():
    days = [ran(CHAINS, datetime(2026, 11, day, 11, 30), error=f"StorageError: {day}", code=1)
            for day in (13, 16, 18, 20)]          # Friday the 13th is six sessions back
    _, notes, data = job_report(days, NOW)
    assert notes == ["the option-chain run that started 2026-11-20 11:30 died: StorageError: 20 "
                     "(2 more died since 2026-11-16)"]
    assert len(data["died"]) == 3


def test_runs_that_ended_are_not_mentioned():
    ended = [ran(SNAPSHOT, SEVEN), ran(CHAINS, SEVEN, code=1)]
    assert job_report(ended, NOW) == ([], [], {"died": [], "not_ended": []})
