"""Top bar: breadcrumb, Ctrl+K search (``gui/command_search.py``), the
guide's "?", IBKR connection control.

Connection state arrives as ``ConnectionEvent``s, dispatched on the GUI
thread by the main window's pump; connect/disconnect are blocking broker
calls, so they go through the TaskRunner (never called from the click
handler directly). State is always dot + text, never color alone.
"""

from __future__ import annotations

import logging

from PySide6.QtCore import QSize, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel

from quant_hub.broker.base import Broker, ConnectionEvent, ConnectionState
from quant_hub.events import EventBus
from quant_hub.gui.command_search import CommandSearch
from quant_hub.gui.components import StatusDot, button, label
from quant_hub.gui.theme import (
    CONTROL_HEIGHT,
    PALETTE,
    SPACE_L,
    SPACE_M,
    SPACE_XL,
    icon,
)
from quant_hub.tasks import TaskRunner

_logger = logging.getLogger(__name__)

STATE_INK = {
    ConnectionState.DISCONNECTED: PALETTE.muted,
    ConnectionState.CONNECTING: PALETTE.warning,
    ConnectionState.CONNECTED: PALETTE.good,
    ConnectionState.ERROR: PALETTE.critical,
}

TOP_BAR_HEIGHT = 60


class TopBar(QFrame):
    """``guide_requested``: the "?" beside the search was pressed (D166). It
    does what F1 does: the active page's entry (D168)."""

    guide_requested = Signal()

    def __init__(self, broker: Broker, tasks: TaskRunner, bus: EventBus,
                 ibkr_enabled: bool = True) -> None:
        super().__init__()
        self.setObjectName("topBar")
        self.setFixedHeight(TOP_BAR_HEIGHT)
        self._broker = broker
        self._tasks = tasks

        layout = QHBoxLayout(self)
        layout.setContentsMargins(SPACE_XL, 0, SPACE_XL, 0)
        layout.setSpacing(SPACE_M)

        crumb_icon = QLabel()
        crumb_icon.setPixmap(icon("ph.squares-four", PALETTE.text_secondary).pixmap(QSize(18, 18)))
        layout.addWidget(crumb_icon)
        layout.addWidget(label("Workstation", "secondary"))
        layout.addWidget(label("/", "muted"))
        self._page = label("", "rowTitle")
        layout.addWidget(self._page)
        layout.addStretch(1)

        self.search = CommandSearch()
        layout.addWidget(self.search)
        # The guide, findable without knowing a key (D166).
        self.guide_button = button("", "ghost", "ph.question", on_click=self.guide_requested.emit)
        self.guide_button.setToolTip("Guide (F1)")
        self.guide_button.setAccessibleName("Guide")
        self.guide_button.setFixedWidth(CONTROL_HEIGHT)
        layout.addWidget(self.guide_button)
        layout.addSpacing(SPACE_L)

        self._status = StatusDot()
        layout.addWidget(self._status)
        self._button = button("Connect IBKR", "primary", on_click=self._on_button)
        layout.addWidget(self._button)
        # IBKR turned off in settings (D34): no connection controls at all.
        for widget in (self._status, self._button):
            widget.setVisible(ibkr_enabled)
        self._render(broker.state)
        bus.subscribe(ConnectionEvent, lambda event: self._render(event.state))

    def set_page(self, name: str) -> None:
        self._page.setText(name)

    def _render(self, state: ConnectionState) -> None:
        self._status.set_state(state.value.capitalize(), STATE_INK[state])
        connected = state is ConnectionState.CONNECTED
        self._button.setText("Disconnect" if connected else "Connect IBKR")
        self._button.setEnabled(state is not ConnectionState.CONNECTING)

    def _on_button(self) -> None:
        if self._broker.state is ConnectionState.CONNECTED:
            self._tasks.submit(self._broker.disconnect, on_error=self._log_error)
        else:
            self._button.setEnabled(False)
            self._tasks.submit(self._broker.connect, on_error=self._log_error)

    def _log_error(self, exc: Exception) -> None:
        _logger.error("IBKR: %s", exc)
        self._render(self._broker.state)
