"""Snapshot the watchlist's option chains from the command line (D195).

    python -m quant_hub.chains

For a scheduler, so the day's chains are kept whether or not the app is
open. Option quotes can't be fetched again once the day is over, so a day
nothing ran is a day missing.

What it does, in order:

1. Asks ``ChainCollector`` which of ``[collect] chains`` are due in the
   window that's open (``services/chain_collector.py``): midday or near the
   close. With none due, or the market closed, it says so and stops.
2. Connects to TWS or IB Gateway **once**. You start and log in to that
   yourself. If it isn't there, the run fails and says so; nothing tries
   again until the scheduler's next run.
3. Takes each symbol's snapshot in turn, stored as it arrives. One symbol's
   failure doesn't stop the rest. It starts none after the close, and when
   the connection drops it stops: it **never reconnects**.
4. Disconnects, and stores what it did (``chain_runs``), which ``python -m
   quant_hub.desk status`` reads.

It connects under its own client id, ``[ibkr] client_id`` plus
``CLIENT_ID_OFFSET``, because TWS refuses a second connection under one
already in use, and the app may be connected.

It exits 1 when anything due wasn't collected, so the scheduler shows it
too. It reads quotes only: Quant Hub has no order code.

A run can die before step 4, even before the store opens. So its start and
its end also go in a file of their own (``storage/job_log.py``, D201), and
``desk status`` names a run that died, with the reason.

Two runs a day fit the windows: 11:30 and 15:45 New York. On a day that
closes at 13:00 the second finds the market closed, and the first has the
day's chains.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime

from quant_hub.broker.base import ConnectionState
from quant_hub.config import AppConfig, load_config
from quant_hub.console import safe_console
from quant_hub.core import build_core
from quant_hub.services.chain_collector import (
    NEW_YORK,
    ChainCollector,
    close_of,
    window,
)
from quant_hub.storage.chain_store import ChainRun
from quant_hub.storage.job_log import CHAINS, logged

_logger = logging.getLogger(__name__)

CLIENT_ID_OFFSET = 100


def new_york_now() -> datetime:
    return datetime.now(NEW_YORK)


def _local(moment: datetime) -> datetime:
    """Local time without a zone, as snapshots are stamped."""
    return moment.astimezone().replace(tzinfo=None, microsecond=0)


def collect_once(collector: ChainCollector, broker,
                 now: Callable[[], datetime]) -> ChainRun | str:
    """One scheduled run (module docstring), or why there's nothing to do.
    ``broker`` needs ``connect()`` and ``state``. Blocking."""
    started = now()
    opened = window(started)
    if opened is None:
        return "the market is closed, or its quotes haven't settled yet (from 09:45 New York)"
    close = close_of(started.date())
    if started >= close:
        return f"the market closed at {close:%H:%M} New York"
    due = tuple(collector.due())
    if not due:
        return f"every chain is already stored for this window ({opened})"
    collected: list[str] = []
    problems: list[str] = []
    try:
        broker.connect()
    except Exception as exc:               # recorded, so a missed day says why
        problems.append(f"no connection to TWS: {exc}")
    else:
        for i, symbol in enumerate(due):
            left = ", ".join(due[i:])
            if broker.state is not ConnectionState.CONNECTED:
                problems.append(f"the connection to TWS dropped; not collected: {left}")
                break
            if now() >= close:
                problems.append(f"the market closed first; not collected: {left}")
                break
            outcome = collector.collect(symbol)
            print(outcome)
            if outcome.ok:
                collected.append(symbol)
            else:
                problems.append(str(outcome))
    return ChainRun(_local(started), _local(now()), opened, due, tuple(collected),
                    tuple(problems))


def main(argv: list[str] | None = None) -> int:
    safe_console()
    argparse.ArgumentParser(
        prog="python -m quant_hub.chains",
        description="Snapshot the option chains in [collect] chains that are due now, "
                    "through TWS or IB Gateway.").parse_args(argv)
    config, settings_problems = load_config()
    for line in settings_problems:
        print(f"settings: {line}", file=sys.stderr)
    if not config.ibkr_enabled or not config.collect_chains:
        missing = ("[ibkr] enabled = true" if not config.ibkr_enabled
                   else '[collect] chains = ["SPY"]')
        print(f"nothing to collect: set {missing} in settings.toml", file=sys.stderr)
        return 1
    return logged(CHAINS, config.db_path, lambda: _run(config))


def _run(config: AppConfig) -> int:
    """Collect what's due (module docstring); the exit code."""
    core = build_core(replace(config, ibkr_client_id=config.ibkr_client_id + CLIENT_ID_OFFSET))
    try:
        run = collect_once(core.chain_collector, core.broker, new_york_now)
        if isinstance(run, str):
            print(f"nothing collected: {run}")
            return 0
        core.chain_store.save_run(run)
        for line in run.problems:
            print(line, file=sys.stderr)
        print(f"{run.window}: {len(run.collected)} of {len(run.due)} chains stored")
        return 0 if run.ok else 1
    finally:
        core.shutdown()                    # disconnects


if __name__ == "__main__":
    sys.exit(main())
