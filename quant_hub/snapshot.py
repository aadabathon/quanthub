"""Take today's desk snapshot from the command line (D1, D96).

    python -m quant_hub.snapshot [--source ibkr|file]

Builds the core from your settings (no window) and adds installed
extensions' voices to the desk (``extensions.extend_desk``, D2e; a problem
loading them is one of the run's).

First it checks your alerts (ALa, D187; ``services/alerts.py``): it fetches
the sessions they need from Massive, says which are met, and keeps that in
the run's notes. They go first so you know before the open, whatever the
rest takes. With no alerts it does nothing, and ``--no-alerts`` skips it. A
failed fetch is one of the run's problems, and stops nothing else. What it
finds met is a Windows notification too (D190), unless you turned that off
on the Alerts page; when one can't be shown, a note says why.

Then it resolves every claim whose day has passed (D4,
``DeskService.resolve``), and takes one snapshot of the book with every
voice's claims (``services/desk.py``), stores it, writes its JSON beside
the store (``<store folder>/desk/``), and prints where. A failure to
resolve doesn't stop the snapshot, and neither stops the backup.
It also finds out what happened to every idea whose window has ended (D197,
``services/ideas.py``). With none due it does nothing. One still waiting is a
note, and a failure is one of the run's problems.

The source defaults to Massive when ``[massive] key`` is set (daily bars
without TWS, D97), else IBKR when it's on in settings (stored bars serve
when TWS isn't running), else imported files.

After that it copies the whole store to ``[backup] folder`` (default:
``backups/daily`` beside the store), keeping the newest ``[backup] keep``
copies (``storage/backup.py``, D108), unless ``--no-backup``. The record
can't be rebuilt, so the copy runs even when the snapshot fails.

Between the snapshot and the backup, it fetches each held name's news from
Massive since the newest stored (S5, D149; ``services/news.py``), one
request a name, unless ``--no-news``. What it found is one of the run's
notes; a failure is a note too, since the record doesn't depend on it.
Then it fetches the CFTC's futures positioning that changed (D198,
``services/positioning.py``), once you've fetched it a first time: two requests,
whatever happened to the snapshot, noted as the news is.

With ``[backup] offsite`` set, it then makes the encrypted copy off the
machine (``services/offsite.py``, D123): everything exported, encrypted to
``[backup] recipient``, put in that folder, the folder pruned. It runs even
when the local copy fails; ``--no-backup`` skips it too. Its archive is one
of the run's notes, and a failure one of its problems.

Last, it stores what it did (``data/desk.Run``, A1): when, the snapshot,
what it resolved, the backup, what failed and what was left out. That's
how ``python -m quant_hub.desk status`` knows whether last night's run
worked. It exits 1 when anything failed, so the scheduler shows it too.

A run can die before that, even before the store opens. So its start and its
end also go in a file of their own (``storage/job_log.py``, D201), and
``desk status`` names a run that died, with the reason.

Meant for a daily scheduled run (before the open: Massive's free plan
serves a day's bar from 20:15 New York that evening), so every voice's record
starts accruing whether or not the app is open. Nothing here trades.
"""

from __future__ import annotations

import argparse
import logging
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

from quant_hub.alerts import daily
from quant_hub.config import default_settings_path, load_config
from quant_hub.console import safe_console
from quant_hub.core import build_core
from quant_hub.data.desk import Run
from quant_hub.extensions import Extension, extend_desk, shut_down
from quant_hub.ideas import text_found
from quant_hub.positioning import text_fetched
from quant_hub.services.offsite import OffsiteError, copy_offsite
from quant_hub.storage.backup import backup_store
from quant_hub.storage.job_log import SNAPSHOT, logged

_logger = logging.getLogger(__name__)


def main(argv: list[str] | None = None) -> int:
    safe_console()
    parser = argparse.ArgumentParser(prog="python -m quant_hub.snapshot",
                                     description="Take today's desk snapshot.")
    parser.add_argument("--source", help="price source: massive, ibkr or file (default: "
                                         "massive if keyed, else ibkr if on)")
    parser.add_argument("--no-backup", action="store_true",
                        help="skip the store's copies, on this disk and off it")
    parser.add_argument("--no-news", action="store_true",
                        help="skip fetching the held names' news")
    parser.add_argument("--no-alerts", action="store_true", help="skip checking your alerts")
    args = parser.parse_args(argv)
    # Read here only for where the store is. build_core reads the settings
    # again, and says what's wrong in them.
    config, _ = load_config()
    return logged(SNAPSHOT, config.db_path, lambda: _run(args))


def _run(args: argparse.Namespace) -> int:
    """The whole run (module docstring); the exit code."""
    started = datetime.now().replace(microsecond=0)
    core = build_core()
    problems: list[str] = []
    notes: list[str] = []
    stored = pending = 0
    snapshot_id = None
    source = args.source or core.market_service.default_source()
    extensions: list[Extension] = []
    try:
        # Installed extensions' voices speak here too (D2e). A problem loading
        # them leaves a voice out of the record, so it's one of the run's.
        extensions, loading = extend_desk(core)
        for line in loading:
            print(f"extension {line}", file=sys.stderr)
        problems += [f"extension {line}" for line in loading]
        if not args.no_alerts:
            said, failed = daily(core)
            notes += said
            problems += failed
        try:
            resolved = core.desk.resolve()
            stored, pending = resolved.stored, len(resolved.pending)
            if resolved.stored or resolved.pending:
                print(f"resolved {resolved.stored} outcomes ({resolved.unresolvable} "
                      f"unresolvable); {len(resolved.pending)} pending")
                for line in resolved.pending[:10]:
                    print(f"  pending: {line}")
            notes += [f"pending: {line}" for line in resolved.pending]
        except Exception as exc:     # the snapshot is still taken; the run says why
            _logger.exception("desk: nothing resolved")
            problems.append(f"nothing resolved: {exc}")
            print(f"nothing resolved: {exc}", file=sys.stderr)
        try:
            for line in text_found(core.ideas.resolve()):
                print(line)
                notes.append(line)
        except Exception as exc:     # the snapshot is still taken; the run says why
            _logger.exception("ideas: nothing resolved")
            problems.append(f"no idea resolved: {exc}")
            print(f"no idea resolved: {exc}", file=sys.stderr)
        try:
            taken = core.desk.take(source)
            snapshot = taken.snapshot
            snapshot_id = taken.id
            claims = sum(len(v.claims) for v in snapshot.voices)
            print(f"snapshot #{taken.id} as of {snapshot.as_of} from {source}: "
                  f"{len(snapshot.book.holdings)} holdings, {len(snapshot.voices)} voices, "
                  f"{claims} claims, sha256 {snapshot.sha256[:12]}")
            for line in snapshot.book.unpriced:
                print(f"  not priced: {line}")
            for line in taken.silent:
                print(f"  silent: {line}")
            if taken.path is not None:
                print(f"  written to {taken.path}")
            notes += [f"not priced: {line}" for line in snapshot.book.unpriced]
            notes += [f"silent: {line}" for line in taken.silent]
        except Exception as exc:     # the backup still runs; the run says why
            if not isinstance(exc, ValueError):
                _logger.exception("desk: no snapshot")
            problems.append(f"no snapshot: {exc}")
            print(f"no snapshot: {exc}", file=sys.stderr)
        if not args.no_news and snapshot_id is not None:
            # The held names' news, before the backup copies it (S5, D149).
            try:
                held = [h.symbol for h in core.desk.snapshot(snapshot_id).book.holdings]
                for line in core.news.refresh(held):
                    print(line)
                    notes.append(line)
            except Exception as exc:     # the news is context; the record doesn't need it
                _logger.exception("news: not fetched")
                notes.append(f"news: not fetched: {exc}")
        try:
            for line in text_fetched(core.positioning.daily()):
                print(line)
                notes.append(line)
        except Exception as exc:     # context, as the news is
            _logger.exception("positioning: not fetched")
            notes.append(f"positioning: not fetched: {exc}")
        backup = ""
        if not args.no_backup:
            config = core.config
            folder = config.backup_folder or Path(config.db_path).parent / "backups" / "daily"
            try:
                backup = str(backup_store(Path(config.db_path), Path(folder), datetime.now(),
                                          config.backup_keep))
                print(f"backed up to {backup}")
            except (OSError, sqlite3.Error, ValueError) as exc:
                problems.append(f"no backup: {exc}")
                print(f"no backup: {exc}", file=sys.stderr)
            if getattr(config, "backup_offsite", None) is not None:
                try:
                    copied = copy_offsite(default_settings_path(), config, datetime.now())
                    notes.append(f"offsite: {copied.path.name}, {copied.size / 1e6:.1f} MB"
                                 + (f", {len(copied.pruned)} older pruned" if copied.pruned
                                    else ""))
                    print(f"copied off the machine to {copied.path}")
                except (OffsiteError, OSError, sqlite3.Error, ValueError) as exc:
                    problems.append(f"no off-machine copy: {exc}")
                    print(f"no off-machine copy: {exc}", file=sys.stderr)
        run = Run(started, datetime.now().replace(microsecond=0), source, snapshot_id, stored,
                  pending, backup, tuple(problems), tuple(notes))
        core.desk.record_run(run)    # if this fails the run dies, and the job log has why
    finally:
        core.shutdown()
        shut_down(extensions)        # after the core, as the app does
    return 0 if run.ok else 1


if __name__ == "__main__":
    sys.exit(main())
