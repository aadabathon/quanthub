"""A fetch run as a chain of steps, one request per task (S3, D142; HMAP, D143).

A ``Step`` (``services/market_summary.py``) is one request. ``StepChain``
runs a plan's steps one after another on the TaskRunner. Between two steps
that share a nonzero ``spacing_s`` (Massive's 12.5 s, OpenFIGI's 2.4 s), a
GUI timer waits it out, so the single worker (D9) is free in between, and
every other page's work goes ahead.

- **A step can find more** (``StepResult.more``: a list's next page); they
  run next.
- **A failed step** stops the chain when ``fatal`` says so (a source
  unreachable, a key refused), or after ``max_failures`` in a row.
  Otherwise it's noted and the chain goes on, and the closing message
  says how many failed and why the last one did, as an error.
- **"Stop"** ends the chain after the request under way. A plan only asks
  for what's missing, so running it again resumes.

The chain is the page's: it reports through Qt signals on the GUI thread
(``progress``, ``landed`` after each step, ``finished``).
"""

from __future__ import annotations

import logging
from collections import deque
from collections.abc import Callable

from PySide6.QtCore import QObject, QTimer, Signal

from quant_hub.services.market_summary import Step, StepResult
from quant_hub.tasks import TaskRunner

_logger = logging.getLogger(__name__)

MAX_FAILURES = 3


class StepChain(QObject):
    progress = Signal(str)          # what's under way, or what just happened
    landed = Signal(object, object)  # the step and its StepResult
    finished = Signal(str, bool)    # the closing message, and whether it's an error

    def __init__(self, tasks: TaskRunner, fatal: Callable[[Exception], bool],
                 parent: QObject | None = None, spacing_scale: float = 1.0,
                 max_failures: int = MAX_FAILURES) -> None:
        super().__init__(parent)
        self._tasks = tasks
        self._fatal = fatal
        self._scale = spacing_scale            # 0 in tests: no real waits
        self._max_failures = max_failures
        self._queue: deque[Step] = deque()
        self._running = self._stopping = self._pending = False
        self._empty = ""                 # what a step asked for and didn't find
        self._done = self._total = self._failures = self._failed = 0
        self._last_failure = ""
        self._verb = ""
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._next)

    @property
    def running(self) -> bool:
        return self._running

    @property
    def verb(self) -> str:
        return self._verb

    def start(self, plan: Callable[[], list[Step]], verb: str) -> bool:
        """Plan on the worker, then run the steps; False if a chain is
        already running."""
        if self._running:
            self.progress.emit(f"{self._verb} is already running.")
            return False
        self._running, self._stopping, self._pending = True, False, True
        self._done = self._total = self._failures = self._failed = 0
        self._last_failure = self._empty = ""
        self._verb = verb
        self.progress.emit(f"{verb}: planning…")
        self._tasks.submit(plan, on_done=self._begin, on_error=self._plan_failed)
        return True

    def stop(self) -> None:
        """Stop after the request under way."""
        if not self._running:
            return
        self._stopping = True
        self._timer.stop()
        self.progress.emit("Stopping after the request under way…")
        if not self._pending:
            self._finish("Stopped")

    # ------------------------------------------------------------ internals
    def _begin(self, steps: list[Step]) -> None:
        self._pending = False
        self._queue = deque(steps)
        self._total = len(steps)
        if not steps:
            self._finish("Nothing to fetch")
            return
        self._next()

    def _plan_failed(self, exc: Exception) -> None:
        self._pending = False
        self._finish(f"Couldn't start: {exc}", error=True)

    def _next(self) -> None:
        if self._stopping:
            self._finish("Stopped")
            return
        if not self._queue:
            if self._failed:
                self._finish(f"Finished, but {self._failed} of {self._total} steps failed: "
                             f"{self._last_failure}", error=True)
            else:
                self._finish(f"Done, but {self._empty}" if self._empty else "Done")
            return
        step = self._queue.popleft()
        self._pending = True
        self.progress.emit(f"{self._verb}: {self._done + 1} of {self._total}, {step.label}…")
        self._tasks.submit(step.run, on_done=lambda result, s=step: self._step_done(s, result),
                           on_error=lambda exc, s=step: self._step_failed(s, exc))

    def _step_done(self, step: Step, result: StepResult) -> None:
        self._pending = False
        self._done += 1
        self._failures = 0
        self._empty = result.note if result.empty else self._empty
        self._queue.extendleft(reversed(result.more))
        self._total += len(result.more)
        _logger.info("%s: %s", self._verb, result.note)
        self.progress.emit(f"{self._verb}: {self._done} of {self._total} · {result.note}")
        self.landed.emit(step, result)
        self._schedule(step)

    def _step_failed(self, step: Step, exc: Exception) -> None:
        self._pending = False
        self._done += 1
        self._failures += 1
        self._failed += 1
        self._last_failure = f"{step.label}: {exc}"
        _logger.warning("%s: %s failed: %s", self._verb, step.label, exc)
        if self._fatal(exc) or self._failures >= self._max_failures:
            self._finish(f"Stopped at {step.label}: {exc}", error=True)
            return
        self.progress.emit(f"{self._verb}: {step.label} failed ({exc}); going on")
        self._schedule(step)

    def _schedule(self, step: Step) -> None:
        following = self._queue[0] if self._queue else None
        wait = step.spacing_s * self._scale
        if (not self._stopping and following is not None and wait > 0
                and following.spacing_s == step.spacing_s):
            self._timer.start(int(wait * 1000))
        else:
            self._next()

    def _finish(self, message: str, error: bool = False) -> None:
        self._running = self._stopping = False
        self._queue.clear()
        self._timer.stop()
        self.finished.emit(f"{self._verb}: {message}." if self._verb else f"{message}.", error)
