"""When each scheduled job started and how it ended, kept outside the store (D201).

A job records what it did in the store (``desk_runs``, ``chain_runs``). One
that dies before the store opens can't, and the scheduler may not say so
either: ``conhost.exe --headless`` returns 0 whatever its command did. So
each job also writes here, in a plain file that needs no store: one line
before it opens the store, and one when it ends. A start with no end is a
run that died.

The files
---------
``desk/<job>-runs.jsonl`` beside the store, one for each of ``JOBS``, one
JSON object a line::

    {"started": "2026-12-28T11:30:02.123456", "pid": 9120}
    {"started": "2026-12-28T11:30:02.123456", "pid": 9120,
     "ended": "2026-12-28T11:30:04.654321", "code": 1, "error": "SchemaError: ..."}

(the second is one line in the file). ``started`` and ``pid``, the process
id, say which run a line belongs to. Only an end has ``ended`` and
``code``, the exit code. ``error`` is the exception that ended the run, its
type and message, and is there only when one did. Times are local, as the
stored runs' are.

**One file a job, because the jobs start together.** A computer that was
off at the scheduled time starts every missed job at once. On Windows an
append is a seek to the end and then a write, so two programs appending to
one file can write over each other: measured, about one line in 30 is lost
when both write without a pause.

**It stays short.** At a start, a file past ``TRIM_AT`` lines is cut to its
newest ``KEEP``.

**It never stops a job.** When a line can't be written, the job says so on
stderr and goes on. Two runs of one job at the same moment could lose a
line, or a line written while the other trims; the scheduler starts no
second one while the first runs.
"""

from __future__ import annotations

import json
import logging
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

_logger = logging.getLogger(__name__)

SNAPSHOT, CHAINS = "snapshot", "chains"
JOBS = (SNAPSHOT, CHAINS)
KEEP, TRIM_AT = 100, 200       # lines: two a run, so 100 is 25 days of two runs a day
ERROR_LENGTH = 500             # characters of an exception's message kept


@dataclass(frozen=True)
class JobRun:
    """One run, as its lines tell it. Times are local."""

    job: str
    started_at: datetime
    ended_at: datetime | None = None         # None: no end was written
    code: int | None = None
    error: str = ""                          # the exception that ended it


def log_path(store: Path, job: str) -> Path:
    return Path(store).parent / "desk" / f"{job}-runs.jsonl"


def logged(job: str, store: Path, work: Callable[[], int]) -> int:
    """Run ``work``, which returns the exit code, between its two lines.
    ``store`` is only where the store is: it isn't opened, and needn't
    exist. An exception is written down and goes on up."""
    path = log_path(store, job)
    run = {"started": datetime.now().isoformat(), "pid": os.getpid()}
    _append(path, run)
    _trim(path)
    try:
        code = work()
    except BaseException as exc:             # Ctrl+C too: it ended the run
        error = " ".join(f"{type(exc).__name__}: {exc}".split())
        _append(path, {**run, "ended": datetime.now().isoformat(), "code": 1,
                       "error": error[:ERROR_LENGTH]})
        raise
    _append(path, {**run, "ended": datetime.now().isoformat(), "code": code})
    return code


def read(store: Path) -> tuple[JobRun, ...]:
    """Every run in the files, oldest first. A line that can't be read, such
    as one cut short when the power went, is skipped."""
    runs: list[JobRun] = []
    for job in JOBS:
        found: dict[tuple[str, int], JobRun] = {}
        for line in _lines(log_path(store, job)):
            try:
                row = json.loads(line)
                ended = row.get("ended")
                # An end says all its start did, so it takes the start's place.
                found[row["started"], row["pid"]] = JobRun(
                    job, datetime.fromisoformat(row["started"]),
                    datetime.fromisoformat(ended) if ended else None,
                    row.get("code"), row.get("error", ""))
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
        runs += found.values()
    return tuple(sorted(runs, key=lambda r: r.started_at))


def _lines(path: Path) -> list[str]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:                # the job hasn't run since this was added
        return []
    except OSError as exc:
        _logger.warning("the job log %s can't be read: %s", path, exc)
        return []
    return [line for line in text.splitlines() if line.strip()]


def _append(path: Path, row: dict) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as file:
            # The newline goes first, so a line cut short can't swallow this one.
            file.write("\n" + json.dumps(row))
            file.flush()
            os.fsync(file.fileno())          # on the disk, even if the power goes next
    except OSError as exc:
        print(f"job log not written: {exc}", file=sys.stderr)


def _trim(path: Path) -> None:
    lines = _lines(path)
    if len(lines) <= TRIM_AT:
        return
    partial = path.with_name(path.name + ".partial")
    try:
        partial.write_text("\n".join(lines[-KEEP:]), encoding="utf-8")
        os.replace(partial, path)            # whole or not at all
    except OSError as exc:                   # open elsewhere: the next start tries again
        print(f"job log not shortened: {exc}", file=sys.stderr)
