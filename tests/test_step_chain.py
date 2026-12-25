"""The fetch chain's last word: done, done with something missing, or failed."""
import time

import pytest
from PySide6.QtWidgets import QApplication

from quant_hub.gui.step_chain import StepChain
from quant_hub.services.market_summary import Step, StepResult
from quant_hub.tasks import TaskRunner


@pytest.fixture
def run():
    app = QApplication.instance() or QApplication([])
    tasks = TaskRunner()

    def go(*results):
        chain, said = StepChain(tasks, lambda _exc: False), []
        chain.finished.connect(lambda message, _error: said.append(message))
        steps = [Step(f"step {i}", 0.0, lambda r=r: r) for i, r in enumerate(results)]
        assert chain.start(lambda: steps, "Fetching")
        deadline = time.perf_counter() + 10
        while not said:
            assert time.perf_counter() < deadline
            tasks.process_results()
            app.processEvents()
        return said[0]
    yield go
    tasks.shutdown()


def test_a_fetch_that_brings_no_session_doesnt_end_as_done(run):
    empty = StepResult("2026-12-23: no rows yet", empty=True)
    assert run(StepResult("the splits")) == "Fetching: Done."
    assert run(StepResult("the splits"), empty, StepResult("the distributions")) == (
        "Fetching: Done, but 2026-12-23: no rows yet.")
    assert run(StepResult("the splits")) == "Fetching: Done."
