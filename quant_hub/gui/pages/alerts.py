"""Alerts (AL): your own levels, day's moves and dates, checked every day
(ALb, D190; ``docs/godel-alerts-design.md``).

Godel's AL, on ``services/alerts.py``. An alert says what happened. It never
says buy or sell, and nothing here trades.

- **Met** comes first: each alert that's met, with your reason and plan as
  you wrote them, and three answers. "Kept it" needs a line saying why.
- **The table:** what isn't checked, then what's watched, with how far the
  price is from each level. "Change" ends the selected alert and sets one in
  its place; "Stop watching" ends it.
- **History:** what you answered and what ended. "Set again" fills the form
  from it, and waits for the price to come back across the level first.
- **The form** sets one. When the price is beyond the level already, it asks
  whether to record that as met or to wait for the price to come back.
- **Check now** does what the daily run does.
- **Look for a halt** shows when an alert's stock had no trades: it opens
  Nasdaq's halt search in your browser (D192). Nothing here reads that page.
- **The Windows notification:** your switch for it, and a test. The page
  says when Windows can't show one.

**Opening the page fetches nothing** (D142): it reads the store. "Check now"
runs a request a task (``gui/step_chain.py``), so every other page's work
goes ahead between two of them. Each session is stored as it comes, so
stopping, or closing the app, loses nothing: the next check carries on.
Setting one asks Massive for the newest session if it isn't stored, up to
two requests.

Threading: each read, write and request is a TaskRunner job. Each time the
page reads the alerts it announces how many wait for you
(``events.AlertCount``), which the sidebar and the status bar show.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget

from quant_hub.data.alerts import (
    ABOVE,
    ACTED,
    BELOW,
    CLOSE,
    DATE,
    DAY,
    DROPPED,
    ENDED,
    KEPT,
    MET,
    TOUCH,
    Condition,
    first_session,
    is_preferred,
    parse,
    plain,
    price,
)
from quant_hub.data.desk import Run
from quant_hub.events import AlertCount
from quant_hub.gui.components import (
    Card,
    CardGrid,
    DataTable,
    ElidedLabel,
    EmptyState,
    Field,
    Note,
    PageHeader,
    SegmentedControl,
    SelectField,
    button,
    divider,
)
from quant_hub.gui.pages.base import ScrollPage, saved_grid
from quant_hub.gui.step_chain import StepChain
from quant_hub.gui.theme import FIELD_L, PALETTE, SPACE_M, SPACE_S
from quant_hub.services.alerts import (
    WAIT,
    AlertService,
    AlertView,
    AlreadyMet,
    Checked,
    Fetch,
    counts,
    how_it_ended,
    missed_lines,
    what_happened,
)
from quant_hub.services.desk_report import last_session
from quant_hub.services.market_summary import fatal
from quant_hub.services.notify import Answer, Notifier
from quant_hub.storage.state_store import ViewStateStore
from quant_hub.tasks import TaskRunner

_logger = logging.getLogger(__name__)

_STATE_KEY = "alerts"
#: The side cards' least width: four of the grid's columns in a 1280 px
#: window, so the form stays beside the table there.
SIDE_WIDTH = 316
_ROW = 28
#: The form's conditions, and what each one's level is typed as.
KINDS: dict[str, tuple[str, str, str]] = {
    "Closes at or below": (CLOSE, BELOW, "A price, e.g. 400"),
    "Closes at or above": (CLOSE, ABOVE, "A price, e.g. 400"),
    "Trades at or below": (TOUCH, BELOW, "A price, e.g. 400"),
    "Trades at or above": (TOUCH, ABOVE, "A price, e.g. 400"),
    "Falls in a day by": (DAY, BELOW, "Percent, e.g. 3"),
    "Rises in a day by": (DAY, ABOVE, "Percent, e.g. 3"),
    "On a date": (DATE, "", "YYYY-MM-DD"),
}
COLUMNS = [("#", "right"), ("Alert", "left"), ("Status", "left"), ("Last close", "right"),
           ("To the level", "right"), ("Your reason", "left")]
PAST = [("Day", "left"), ("#", "right"), ("Alert", "left"), ("What happened", "left"),
        ("You", "left"), ("Your line", "left")]
ANSWER_NAMES = {ACTED: "Acted", KEPT: "Kept it", DROPPED: "Dropped"}
_ANSWER_TIPS = {ACTED: "You did what you planned", KEPT: "You didn't: say why in a line",
                DROPPED: "It no longer mattered"}
#: Lines of what isn't checked the side panel shows; past them, how many more.
MISSED_SHOWN = 4
#: Nasdaq's search of the last year's trading halts, by symbol.
HALT_SEARCH = "https://www.nasdaqtrader.com/Trader.aspx?id=TradingHaltSearch"
NOTHING_CHECKS = ("Nothing is checking these: schedule the daily run (py -3.12 -m "
                  "quant_hub.snapshot), or press Check now.")
_READING = (
    "Closes counts the day's close. Trades counts its high or low, so it's met sooner and more "
    "often, and many such days don't close there. A day's move is from the close before. Levels "
    "are in the dollars of the day you set them: a split moves them, a dividend doesn't. An "
    "alert is checked against each finished session, which Massive has from about 20:15 New York "
    "that evening, so it isn't a live warning: use your broker's for that. Each says what "
    "happened, never what to do, and nothing here trades.")


@dataclass(frozen=True)
class _Read:
    """The alerts as read on the worker, and the last daily run's day."""

    views: tuple[AlertView, ...]
    last_run: date | None


class MetRow(QWidget):
    """One met alert: what happened, your own words, and the answers."""

    answered = Signal(int, str, str)            # its number, the answer, your line

    def __init__(self, view: AlertView, typed: str = "") -> None:
        super().__init__()
        alert = view.alert
        self.number = alert.id
        self.days = tuple(event.day for event in view.unanswered)    # what an answer covers
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(2)
        words = alert.condition.words
        column.addWidget(ElidedLabel(f"#{alert.id}  {words[0].upper()}{words[1:]}", "rowTitle"))
        for event in view.unanswered:
            happened = what_happened(alert, event)
            found = f"found {event.found_at:%Y-%m-%d %H:%M} New York" if event.found_at else ""
            missed = "no notification could be shown" if event.notified is False else ""
            column.addWidget(ElidedLabel(" · ".join(
                t for t in (happened[:1].upper() + happened[1:], found, missed) if t),
                "secondary"))
        column.addWidget(ElidedLabel(f"Your reason: {alert.why}", "secondary"))
        if alert.plan:
            column.addWidget(ElidedLabel(f"Your plan: {alert.plan}", "secondary"))
        row = QHBoxLayout()
        row.setContentsMargins(0, SPACE_S, 0, 0)
        row.setSpacing(SPACE_S)
        self.line = Field("In a line", typed, FIELD_L + 60, placeholder="Needed if you kept it",
                          inline=True)
        row.addWidget(self.line)
        self.buttons = {}
        for answer, name in ANSWER_NAMES.items():
            made = button(name, on_click=lambda a=answer: self.answered.emit(
                self.number, a, self.line.text()))
            made.setToolTip(_ANSWER_TIPS[answer])
            self.buttons[answer] = made
            row.addWidget(made)
        row.addStretch(1)
        column.addLayout(row)


class AlertsPage(ScrollPage):
    def __init__(self, service: AlertService, notifier: Notifier,
                 last_run: Callable[[], Run | None], tasks: TaskRunner,
                 state_store: ViewStateStore, announce: Callable[[AlertCount], None],
                 spacing_scale: float = 1.0,
                 now: Callable[[], datetime] = datetime.now) -> None:
        super().__init__()
        self._service = service
        self._notifier = notifier
        self._last_run = last_run
        self._tasks = tasks
        self._announce = announce
        self._now = now
        self._open_url: Callable[[str], object] = lambda url: QDesktopServices.openUrl(QUrl(url))
        self._views: tuple[AlertView, ...] = ()
        self._table_views: list[AlertView] = []
        self._past: list[AlertView] = []
        self._met: list[MetRow] = []
        self._token = 0
        self._read_once = self._drawn = False
        self._draft: tuple[Condition, str, str, date | None] | None = None
        self._replaces: int | None = None
        self._again = False
        self._busy = False
        self._fetch: Fetch | None = None
        self._chain = StepChain(tasks, fatal, self, spacing_scale)
        self._chain.progress.connect(self._show_progress)
        self._chain.finished.connect(self._fetched)

        self._header = PageHeader(
            "Alerts", "AL: your own prices, day's moves and dates, checked against each "
                      "session's close")
        self.body.addWidget(self._header)
        grid = CardGrid()
        grid.add_column([("met", self._build_met(), None),
                         ("table", self._build_table(), None),
                         ("history", self._build_history(), None)], x=0, w=8)
        grid.add_column([("form", self._build_form(), None),
                         ("checking", self._build_checking(), None),
                         ("windows", self._build_windows(), None),
                         ("reading", self._build_reading(), None)],
                        x=8, w=4, min_width=SIDE_WIDTH)
        self._grid = saved_grid(grid, state_store, f"{_STATE_KEY}.cards")
        self.body.addWidget(grid, 1)

    # ------------------------------------------------------------- building
    def _build_met(self) -> Card:
        self._met_card = Card("Met", "What did you do about it?")
        self._met_card.setVisible(False)
        return self._met_card

    def _build_table(self) -> Card:
        self._table_card = Card("Watching", "")
        self._change_button = button("Change", "ghost", "ph.pencil-simple",
                                     on_click=self.change_selected)
        self._end_button = button("Stop watching", "ghost", "ph.x", on_click=self.end_selected)
        for made in (self._change_button, self._end_button):
            made.setEnabled(False)
            self._table_card.add_action(made)
        self._stack = QStackedWidget()
        self._table = DataTable(COLUMNS, row_height=_ROW)
        self._table.balance_columns()
        self._table.fill_column(len(COLUMNS) - 1, 120)
        self._table.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self._table.setMinimumHeight(8 * _ROW + 40)
        self._table.selection_changed.connect(lambda _row: self._set_buttons())
        self._empty = EmptyState("ph.bell", "No alerts yet", "Type a ticker and a level.")
        self._stack.addWidget(self._table)
        self._stack.addWidget(self._empty)
        self._stack.setCurrentWidget(self._empty)
        self._table_card.body.addWidget(self._stack, 1)
        return self._table_card

    def _build_history(self) -> Card:
        self._past_card = Card("History", "What you answered and what ended, latest first")
        self._again_button = button("Set again", "ghost", "ph.arrow-counter-clockwise",
                                    on_click=self.set_selected_again)
        self._again_button.setEnabled(False)
        self._past_card.add_action(self._again_button)
        self._past_table = DataTable(PAST, row_height=_ROW)
        self._past_table.balance_columns()
        self._past_table.fill_column(len(PAST) - 1, 120)
        self._past_table.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self._past_table.setMinimumHeight(6 * _ROW + 40)
        self._past_table.selection_changed.connect(lambda _row: self._set_buttons())
        self._past_card.body.addWidget(self._past_table, 1)
        self._past_card.setVisible(False)
        return self._past_card

    def _build_form(self) -> Card:
        card = Card("Set an alert", "")
        self._form_card = card
        self._mode_note = Note("ph.info", "info", reading=True)
        card.body.addWidget(self._mode_note)
        self._mode_note.setVisible(False)
        self._ticker = Field("Ticker", "", None, placeholder="e.g. MSFT", uppercase=True)
        self._kind = SelectField("When it", list(KINDS), width=None)
        self._kind.select.current_changed.connect(lambda _k: self._show_kind())
        self._level = Field("Level", "", None)
        self._why = Field("Your reason", "", None, placeholder="Shown when it's met")
        self._plan = Field("Your plan, if you have one", "", None)
        self._until = Field("The last day it counts, if any", "", None,
                            placeholder="YYYY-MM-DD")
        for field in (self._ticker, self._kind, self._level, self._why, self._plan, self._until):
            card.body.addWidget(field)
            if isinstance(field, Field):
                field.committed.connect(self.set_alert)
                field.edit.textEdited.connect(lambda _t: self._drop_question())
        self._show_kind()
        row = QHBoxLayout()
        row.setSpacing(SPACE_M)
        self._set_button = button("Set the alert", "primary", "ph.bell",
                                  on_click=self.set_alert)
        self._clear_button = button("Clear", on_click=self.clear_form)
        row.addWidget(self._set_button, 1)
        row.addWidget(self._clear_button)
        card.body.addLayout(row)
        self._ask = QWidget()
        ask = QVBoxLayout(self._ask)
        ask.setContentsMargins(0, 0, 0, 0)
        ask.setSpacing(SPACE_S)
        self._ask_note = Note("ph.question", "info")
        ask.addWidget(self._ask_note)
        self._record_button = button("Record it as met now",
                                     on_click=lambda: self._submit("record"))
        self._wait_button = button("Wait for the price to come back",
                                   on_click=lambda: self._submit(WAIT))
        ask.addWidget(self._record_button)
        ask.addWidget(self._wait_button)
        card.body.addWidget(self._ask)
        self._ask.setVisible(False)
        self._key_note = Note("ph.info", "info")
        self._key_note.set_text("Price alerts need Massive's free key: [massive] key in "
                                "settings.toml. Dates work without it.")
        card.body.addWidget(self._key_note)
        self._key_note.setVisible(not self._service.has_key)
        return card

    def _build_checking(self) -> Card:
        card = Card("Checking", "What the daily run does first")
        row = QHBoxLayout()
        row.setSpacing(SPACE_M)
        self._check_button = button("Check now", icon_name="ph.arrows-clockwise",
                                    on_click=self.check)
        self._stop_button = button("Stop", on_click=self._chain.stop)
        row.addWidget(self._check_button, 1)
        row.addWidget(self._stop_button)
        card.body.addLayout(row)
        self._progress = Note("ph.info", "info", reading=True)
        self._nothing_note = Note("ph.warning", "critical")
        self._nothing_note.set_text(NOTHING_CHECKS)
        self._missed_note = Note("ph.warning", "critical")
        for note in (self._progress, self._nothing_note, self._missed_note):
            card.body.addWidget(note)
            note.setVisible(False)
        self._halt_button = button("Look for a halt", icon_name="ph.arrow-square-out",
                                   on_click=self.look_for_a_halt)
        card.body.addWidget(self._halt_button)
        self._halt_button.setVisible(False)
        return card

    def _build_windows(self) -> Card:
        card = Card("Windows notification", "From the daily run, with the app closed")
        self._switch = SegmentedControl(["On", "Off"], "On" if self._notifier.wanted else "Off",
                                        fill=True)
        self._switch.changed.connect(self.switch)
        card.body.addWidget(self._switch)
        self._test_button = button("Send a test", icon_name="ph.bell-ringing",
                                   on_click=self.send_test)
        card.body.addWidget(self._test_button)
        self._windows_note = Note("ph.info", "info")
        card.body.addWidget(self._windows_note)
        self._windows_note.setVisible(False)
        return card

    def _build_reading(self) -> Card:
        card = Card("Reading them")
        note = Note("ph.info", "info", reading=True)
        note.set_text(_READING)
        card.body.addWidget(note)
        return card

    # ---------------------------------------------------------- lifecycle
    def on_show(self) -> None:
        self._set_buttons()
        self.show()

    @property
    def views(self) -> tuple[AlertView, ...]:
        """The alerts as last read, the ended ones too."""
        return self._views

    @property
    def running(self) -> bool:
        return self._chain.running

    # --------------------------------------------------------------- show
    def show_again(self) -> None:
        """Public: ``show`` from the window's timer, except while a job of
        yours is out: it reads them again itself when it ends."""
        if not self._busy:
            self.show()

    def show(self, keep_status: bool = False) -> None:
        """Public: the alerts from the store (no network). ``keep_status``
        leaves the header's line, for an error still to be read."""
        self._token += 1
        token = self._token

        def read() -> _Read:
            run = self._last_run()
            return _Read(tuple(self._service.board(ended=True)),
                         run.started_at.date() if run is not None else None)
        self._tasks.submit(read, on_done=lambda found: self._on_read(token, found, keep_status),
                           on_error=self._failed)

    def _on_read(self, token: int, found: _Read, keep_status: bool = False) -> None:
        if token != self._token:
            return
        same = self._drawn and found.views == self._views
        self._views, self._drawn = found.views, True
        on = [v for v in found.views if v.status != ENDED]
        self._announce(AlertCount(*counts(found.views)))
        if not same:                             # else the row you picked and your line stay
            self._show_met([v for v in on if v.status == MET])
            self._show_table([v for v in on if v.status != MET])
            self._show_past()
        stale = found.last_run is None or found.last_run < last_session(self._now().date())
        self._nothing_note.setVisible(bool(on) and stale)
        lines = missed_lines(on)
        more = len(lines) - MISSED_SHOWN
        self._missed_note.set_text("\n".join(
            [line[0].upper() + line[1:] + "." for line in lines[:MISSED_SHOWN]]
            + ([f"And {more} more."] if more > 0 else [])))
        self._missed_note.setVisible(bool(lines))
        quiet = dict.fromkeys(v.alert.condition.ticker for v in on if v.not_traded)
        self._halt_button.setToolTip(f"Opens Nasdaq's halt search in your browser: type "
                                     f"{' or '.join(quiet)} there")
        self._halt_button.setVisible(bool(quiet))
        if not self._busy and not keep_status:
            self._say_counts()
        self._set_buttons()
        if on and not self._read_once and self._notifier.wanted:
            self._read_once = True
            self._tasks.submit(self._notifier.ask, on_done=self._on_windows)

    def _say_counts(self) -> None:
        met, missed = counts(self._views)
        watching = sum(v.status == "watching" for v in self._views)
        self._header.set_status(" · ".join(
            f"{n} {name}" for n, name in ((met, "met"), (missed, "not checked"),
                                          (watching, "watching")) if n))

    def _failed(self, exc: Exception) -> None:
        self._set_buttons()
        self._header.set_status(str(exc), error=True)
        _logger.warning("alerts: %s", exc)

    # ------------------------------------------------------------- render
    def _show_met(self, views: list[AlertView]) -> None:
        typed = {row.number: row.line.text() for row in self._met}
        while self._met_card.body.count():
            old = self._met_card.body.takeAt(0).widget()
            if old is not None:
                old.hide()
                old.deleteLater()
        self._met = []
        for i, view in enumerate(views):
            if i:
                self._met_card.body.addWidget(divider())
            row = MetRow(view, typed.get(view.alert.id, ""))
            row.answered.connect(self.answer)
            self._met.append(row)
            self._met_card.body.addWidget(row)
        self._met_card.setVisible(bool(views))

    def _show_table(self, views: list[AlertView]) -> None:
        self._table_views = views
        rows, tips = [], []
        for view in views:
            cells, hover = _row(view)
            rows.append(cells)
            tips.append(hover)
        self._table.set_rows(rows, tips)
        self._table_card.set_subtitle(
            "" if not views else "What isn't checked first · a price's distance is from its "
                                 "newest stored close")
        if not views and self._met:
            self._empty.set_text("Nothing else is on", "The met ones wait for your answer above.")
        else:
            self._empty.set_text("No alerts yet" if not self._views else "No alerts on",
                                 "Type a ticker and a level.")
        self._stack.setCurrentWidget(self._table if views else self._empty)

    def _show_past(self) -> None:
        rows = []
        for view in self._views:
            alert = view.alert
            for event in view.events:
                if event.answer:
                    rows.append((event.day, view, what_happened(alert, event, dated=False),
                                 ANSWER_NAMES[event.answer], event.answer_why))
            if alert.state == ENDED and not view.events:
                rows.append((alert.ended_at.date(), view, how_it_ended(view, self._views),
                             "", ""))
        rows.sort(key=lambda r: (r[0], r[1].alert.id), reverse=True)
        self._past = [view for _day, view, *_rest in rows]
        self._past_table.set_rows(
            [[day.isoformat(), str(view.alert.id), view.alert.condition.words,
              what.split("; ")[0], you, line]
             for day, view, what, you, line in rows],
            [["", f"Set {view.alert.set_at:%Y-%m-%d}", f"Your reason: {view.alert.why}", what, "",
              line] for _day, view, what, _you, line in rows])
        self._past_card.setVisible(bool(rows))

    def _set_buttons(self) -> None:
        running, free = self._chain.running, not self._busy
        self._check_button.setEnabled(free and not running)
        self._stop_button.setEnabled(running)
        self._set_button.setEnabled(free)
        for made in (self._change_button, self._end_button):
            made.setEnabled(free and self._selected() is not None)
        self._again_button.setEnabled(0 <= self._past_table.selected_row() < len(self._past))
        for made in (self._record_button, self._wait_button, self._test_button):
            made.setEnabled(free)

    def _selected(self) -> AlertView | None:
        row = self._table.selected_row()
        return self._table_views[row] if 0 <= row < len(self._table_views) else None

    # ------------------------------------------------------------ your part
    def _work(self, job: Callable[[], object], done: Callable[[object], None], said: str,
              failed: Callable[[Exception], None] | None = None) -> None:
        """One job of yours on the worker, its buttons off meanwhile; then
        the alerts are read again."""
        self._busy = True
        self._set_buttons()
        self._header.set_status(said)

        def over(result: object) -> None:
            self._busy = False
            done(result)
            self.show()

        def wrong(exc: Exception) -> None:
            self._busy = False
            self._set_buttons()
            (failed or self._failed)(exc)
            self.show(keep_status=True)          # refused: what's shown may be old
        self._tasks.submit(job, on_done=over, on_error=wrong)

    def answer(self, number: int, answer: str, why: str = "") -> None:
        """Public: what you did about a met alert."""
        row = next((r for r in self._met if r.number == number), None)
        if answer == KEPT and not why.strip():
            if row is not None:
                self._header.set_status(str(row.line.fail("You kept it: say why in a line, for "
                                                          "when you look back")), error=True)
                row.line.edit.setFocus()
            return
        days = row.days if row is not None else None
        self._work(lambda: self._service.answer(number, answer, why, days), lambda _n: None,
                   f"Keeping your answer to #{number}…")

    def end_selected(self) -> None:
        """Public: stop watching the selected alert."""
        view = self._selected()
        if view is not None:
            self._work(lambda: self._service.end(view.alert.id), lambda _a: None,
                       f"Ending #{view.alert.id}…")

    # ------------------------------------------------------------- the form
    def show_ticker(self, ticker: str) -> None:
        """Public: the form on ``ticker`` (Find's "msft al", D176)."""
        self.clear_form()
        # A preferred keeps its spelling, and Set refuses it: TPC isn't TpC.
        self._ticker.set_text(ticker if is_preferred(ticker) else ticker.upper())
        self._level.edit.setFocus()

    def propose(self, ticker: str, level: float, above: bool) -> None:
        """Public: the form on a close at or beyond ``level``, a line you
        drew on the Chart page (D205). Nothing is set: you add the reason."""
        self.clear_form()
        self._ticker.set_text(ticker)
        self._kind.select.set_current(next(
            name for name, (kind, op, _hint) in KINDS.items()
            if (kind, op) == (CLOSE, ABOVE if above else BELOW)))
        self._level.set_text(plain(level))
        self._why.edit.setFocus()

    def clear_form(self) -> None:
        """Public: an empty form, for a new alert."""
        self._replaces, self._again = None, False
        for field in (self._ticker, self._level, self._why, self._plan, self._until):
            field.set_text("")
        self._mode_note.setVisible(False)
        self._drop_question()

    def _drop_question(self) -> None:
        """Forget "met already": the form no longer says what was asked about,
        and an answer would set the old level."""
        self._draft = None
        self._ask.setVisible(False)

    def change_selected(self) -> None:
        """Public: the form on the selected alert, to set one in its place."""
        view = self._selected()
        if view is not None:
            self._fill(view)
            self._replaces = view.alert.id
            self._mode_note.set_text(f"This changes #{view.alert.id}: it ends when you set this "
                                     "one, and both stay in the history. Clear to leave it as "
                                     "it is.")
            self._mode_note.setVisible(True)

    def set_selected_again(self) -> None:
        """Public: the form on the history's selected alert, to set again."""
        row = self._past_table.selected_row()
        if 0 <= row < len(self._past):
            view = self._past[row]
            self._fill(view)
            self._until.set_text("")
            self._again = True
            self._mode_note.set_text(f"This sets #{view.alert.id} again. If the price is beyond "
                                     "the level now, it waits for it to come back first.")
            self._mode_note.setVisible(True)

    def _fill(self, view: AlertView) -> None:
        self.clear_form()
        alert, c = view.alert, view.alert.condition
        self._ticker.set_text(c.ticker)
        self._kind.select.set_current(next(name for name, (kind, op, _hint) in KINDS.items()
                                           if (kind, op) == (c.kind, c.op)))
        level = view.level_today if view.level_today is not None else c.level    # as split since
        self._level.set_text(c.day.isoformat() if c.kind == DATE else
                             plain(abs(c.level) * 100) if c.kind == DAY else plain(level))
        self._why.set_text(alert.why)
        self._plan.set_text(alert.plan)
        self._until.set_text(alert.until.isoformat() if alert.until else "")
        self._level.edit.setFocus()

    def _show_kind(self) -> None:
        kind, _op, hint = KINDS[self._kind.current()]
        self._level.edit.setPlaceholderText(hint)
        self._until.setVisible(kind != DATE)
        if self._draft is not None:
            self._drop_question()

    def _read_form(self) -> tuple[Condition, str, str, date | None]:
        """The form's condition and your words; ``ValueError`` names what's
        wrong and marks its field."""
        kind, op, hint = KINDS[self._kind.current()]
        ticker = self._ticker.text() if kind == DATE else self._ticker.required_text()
        level = self._level.required_text()
        typed = (f"{ticker} date {level}" if kind == DATE else
                 f"{ticker} day {op} {'-' if op == BELOW else ''}{level.strip(' +-%')}%"
                 if kind == DAY else f"{ticker} {kind} {op} {level}")
        try:
            condition = parse(typed)
        except ValueError as exc:
            what = f"{hint[0].lower()}{hint[1:]}" if kind != DATE else "a day, YYYY-MM-DD"
            raise self._level.fail(f"Level: {what}"
                                   if str(exc).startswith("can't read") else str(exc)) from None
        why = self._why.required_text()
        until = None
        if kind != DATE and self._until.text():
            try:
                until = date.fromisoformat(self._until.text())
            except ValueError:
                raise self._until.fail("The last day is a day, YYYY-MM-DD") from None
        return condition, why, self._plan.text(), until

    def set_alert(self) -> None:
        """Public: set what the form says."""
        if self._busy:
            return
        self._ask.setVisible(False)
        try:
            self._draft = self._read_form()
        except ValueError as exc:
            self._header.set_status(str(exc), error=True)
            return
        self._submit(WAIT if self._again else "")

    def _submit(self, if_met: str) -> None:
        if self._draft is None:
            return
        (condition, why, plan, until), replaces = self._draft, self._replaces
        warned: list[str] = []
        self._lock_form(True)                    # setting it can take half a minute

        def failed(exc: Exception) -> None:
            self._lock_form(False)
            if isinstance(exc, AlreadyMet):
                self._ask_note.set_text(f"{exc}.")
                self._ask.setVisible(True)
                self._header.set_status("Met already: record it, or wait?")
            else:
                self._failed(exc)

        def done(alert) -> None:
            self._lock_form(False)
            self.clear_form()
            _logger.info("alert #%d set: %s", alert.id, alert.condition.words)
            if warned:
                self._show_progress(f"#{alert.id} is set. " + " ".join(
                    line[0].upper() + line[1:] for line in warned))
        self._work(lambda: self._service.add(condition, why, plan, until, if_met, replaces,
                                             warn=warned.append),
                   done, "Checking it against the newest session (up to half a minute if it "
                         "isn't stored)…" if condition.kind != DATE else "Setting it…", failed)

    def _lock_form(self, locked: bool) -> None:
        for field in (self._ticker, self._kind, self._level, self._why, self._plan, self._until,
                      self._clear_button):
            field.setEnabled(not locked)

    # ------------------------------------------------------------- checking
    def check(self) -> None:
        """Public: fetch what's missing, a request a task, then check."""
        self._fetch = None

        def plan() -> list:
            self._fetch = self._service.plan()
            return list(self._fetch.steps)
        if self._chain.start(plan, "Checking"):
            self._set_buttons()

    def look_for_a_halt(self) -> None:
        """Public: Nasdaq's halt search, in your own browser."""
        self._open_url(HALT_SEARCH)

    def _show_progress(self, text: str) -> None:
        self._progress.set_text(text)
        self._progress.setVisible(True)

    def _fetched(self, message: str, error: bool) -> None:
        """The requests are done, or stopped: check on what's stored."""
        self._set_buttons()
        self._progress.setVisible(False)
        fetch = self._fetch
        planned = not error or fetch is not None

        def done(checked: Checked) -> None:
            if checked.problems or not planned:
                self._show_progress(f"Checked what's stored. {checked.problems[0]}."
                                    if checked.problems else message)
            elif message.endswith("Stopped."):
                self._show_progress("Stopped. What came is stored, and the next check carries on.")
            else:
                left = len(checked.missed)
                self._show_progress(" ".join([
                    f"Checked at {self._now():%H:%M}: "
                    + (f"{len(checked.met)} newly met" if checked.met else "nothing newly met")
                    + (f", {left} still not checked." if left else "."),
                    *(f"{note}." for note in checked.notes)]))
        self._work(lambda: self._service.judge(fetch), done, "Checking…")

    # ------------------------------------------------------ the notification
    def switch(self, choice: str) -> None:
        """Public: whether the daily run shows a notification ("On", "Off")."""
        on = choice == "On"
        self._notifier.want(on)
        self._windows_note.setVisible(False)
        if on:
            self._tasks.submit(self._notifier.ask, on_done=self._on_windows)

    def _on_windows(self, answer: Answer) -> None:
        self._windows_note.set_text("" if answer.on else (
            f"The daily run can't show one: {answer.why}. A met alert still shows here, and in "
            "py -3.12 -m quant_hub.desk status."))
        self._windows_note.setVisible(not answer.on and self._notifier.wanted)

    def send_test(self) -> None:
        """Public: a harmless one, to see what it looks like."""
        def done(answer: Answer) -> None:
            self._windows_note.set_text(
                "Windows took the test. If you didn't see it, look in the notification center: "
                "do not disturb keeps them there." if answer.taken
                else f"The test couldn't be shown: {answer.why}.")
            self._windows_note.setVisible(True)
        self._work(lambda: self._notifier.show("A test from Quant Hub",
                                               "A met alert will look like this."),
                   done, "Asking Windows…")


# ------------------------------------------------------------------- a row
def _row(view: AlertView) -> tuple[list, list[str]]:
    """An alert that's on, as the table shows it, and each cell's hover."""
    alert, c, progress = view.alert, view.alert.condition, view.alert.progress
    if view.missed:
        status = ("not checked", PALETTE.warning)
        status_tip = view.why_missed[:1].upper() + view.why_missed[1:]
    elif progress.waiting:
        status = "waits to come back"
        status_tip = "The price was beyond the level when it was set: it has to come back first"
    else:
        status = view.status
        status_tip = ("A date needs no prices" if c.kind == DATE else
                      f"Checked through {progress.checked}" if progress.checked is not None else
                      f"First checked on {first_session(c.kind, alert.set_at)}")
    away = "—" if view.distance is None else f"{view.distance:+.1%}"
    away_tip = "" if view.level is None else (
        f"The level is {price(view.level)}" + (" since the split" if abs(
            view.level / c.level - 1.0) > 1e-9 else ""))
    words = c.words[0].upper() + c.words[1:]
    cells = [str(alert.id), words, status, "—" if view.close is None else price(view.close),
             away, alert.why]
    tips = [f"Set {alert.set_at:%Y-%m-%d %H:%M} New York",
            words + (f", until {alert.until}" if alert.until else "")
            + (f"; it changed #{alert.replaces}" if alert.replaces is not None else ""),
            status_tip, f"The close of {view.close_day}" if view.close_day else "", away_tip,
            alert.why + (f" · Your plan: {alert.plan}" if alert.plan else "")]
    return cells, tips
