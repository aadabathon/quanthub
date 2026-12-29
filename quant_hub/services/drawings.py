"""Your lines on the Chart page, kept by ticker (D205).

``DrawingService`` reads and writes ``storage/drawing_store.py``. A line
belongs to the ticker, whichever source's bars or basis it was drawn on, so
every spelling of a ticker finds the same ones.

Runs on the task-worker thread (the database).
"""

from __future__ import annotations

from quant_hub.data.chart_marks import same_ticker
from quant_hub.data.drawings import Drawing
from quant_hub.storage.drawing_store import DrawingStore


class DrawingService:
    def __init__(self, store: DrawingStore) -> None:
        self._store = store

    def of(self, symbol: str) -> tuple[Drawing, ...]:
        """``symbol``'s lines that aren't deleted, oldest first."""
        return self._store.of(same_ticker(symbol))

    def save(self, drawing: Drawing) -> None:
        """Keep the line as it is now: new, moved, deleted or put back."""
        self._store.save(drawing)
