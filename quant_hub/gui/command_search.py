"""Ctrl+K: find a page, a command, or every page for a name (SECF, D176).

**Status: approved 2026-12-23 (D176) and built (D178).** The design is
``docs/godel-secf-design.md``. ``data/names.py`` finds the names, and
``gui/name_pages.py`` says which pages each one gets. This module puts
them in one list with the pages and commands, and handles the keys.

1. The order of the rows
------------------------
Each group follows the one above, and a row appears once:

1. an exact code, page name or command;
2. an exact ticker, either spelling;
3. pages and commands with a word starting with the text, those whose
   first word does first, then codes starting with it;
4. the exact ticker's other pages;
5. tickers starting with the text;
6. names where every typed word starts a word;
7. outside series, by id or title;
8. any other command containing the text, then the "Guide: …" entries.

- **A page is matched by its own name,** not the words "Go to", unless
  they're typed. It shows once, as its code's row when a code found it.
- **The "Chart …" commands,** one a stored symbol, wait for group 8, unless the text
  starts with "chart": the names above already offer them.
- **A ticker, a space, then a code or part of a page's name** lists that
  name's pages, filtered, before the rest: "msft fa", "msft hold". With
  nothing after the space, all of them. An exact page name or command
  still comes first ("short interest").
- **Thirty rows at most.** The names give way so that group 8 still shows.
- **When nothing matches,** one row says so, with the SEC lists' date,
  and runs "Fetch the ticker lists".

2. The keys
-----------
The list is Qt's own completer popup, over a model filled here
(``UnfilteredPopupCompletion``), so Down, Up, Esc and the mouse are Qt's.
The box drives it (``QCompleter.setWidget``) rather than handing it over
(``setCompleter``). Handed over, Qt marks the first row starting with the
text as current at every letter, so Enter and Down would begin there, not
at the first row. Three keys are ours:

- **Enter** runs the highlighted row, or the first when none is. For a
  highlighted row Qt sends both ``returnPressed`` and ``activated``, so
  ``event`` leaves that key to the completer: one press, one run.
- **Tab** lists the pages of the highlighted name, or of the first one.
- **The box shows the highlighted row's ticker** and a space ("MSFT "), so
  typing on asks for its pages.

3. A sum (CALC, D193)
---------------------
Text that starts with ``=`` is a sum for ``data/calc.py``, and nothing else
is searched: no name, page or command starts with ``=``. The first row is
the answer and how the sum was read, and Enter copies the number. The rows
under it say which close was used and what to know; they run nothing.
``CALC`` and Enter types the ``=``, and lists the functions. It's a row
only for that whole word, so no other search changes. The closes come with
the names, read on the worker, so nothing here waits for the store.

Everything here runs on the GUI thread. A keystroke searches some 40,000
names in 2 to 3 ms, less than handing it to the worker would cost.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass
from datetime import date

from PySide6.QtCore import (
    QAbstractListModel,
    QEvent,
    QModelIndex,
    QRect,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QFontMetrics, QGuiApplication
from PySide6.QtWidgets import QAbstractItemView, QCompleter, QHBoxLayout, QLineEdit

from quant_hub.data.calc import Answer, CalcError, Close, calculate, help_lines
from quant_hub.data.names import FUND_CLASS, ROWS, Name, Series, starts_a_word, words
from quant_hub.gui.components import label
from quant_hub.gui.name_pages import NamePages, Offer
from quant_hub.gui.theme import PALETTE, SPACE_S, icon
from quant_hub.services.names import StoredNames

_logger = logging.getLogger(__name__)

BOX_WIDTH, LIST_WIDTH = 360, 560
ROWS_IN_VIEW = 14
FETCH_LISTS = "Fetch the ticker lists"
_ROOM = 44                   # the list's borders, padding and scroll bar
_GO, _GUIDE = "Go to ", "Guide: "
SUM, CALC = "=", "CALC"      # what a sum starts with, and the code that types it
_LAST = 6                    # rows kept for group 8 when names would fill the list


@dataclass(frozen=True)
class Row:
    """One row: what it says, what it runs (None: only says it), and what
    the box shows while it's highlighted. ``name`` is the part of ``text``
    to shorten when the row is too long, so the page at its end stays."""

    text: str
    run: Callable[[], None] | None
    fill: str
    name: str = ""
    item: Name | Series | None = None

    def fitted(self, metrics: QFontMetrics, width: int) -> str:
        over = metrics.horizontalAdvance(self.text) - width
        if over <= 0 or not self.name:
            return self.text
        room = metrics.horizontalAdvance(self.name) - over
        short = metrics.elidedText(self.name, Qt.ElideRight, room)
        before = " · " if f" · {self.name}" in self.text else " = "          # a name, or a sum
        return self.text.replace(before + self.name, before + short, 1)


class _Rows(QAbstractListModel):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[Row] = []
        self.shown: list[str] = []

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole):
        if not index.isValid():
            return None
        if role == Qt.DisplayRole:
            return self.shown[index.row()]
        if role == Qt.EditRole:
            return self.rows[index.row()].fill
        whole = self.rows[index.row()].text
        cut = role == Qt.ToolTipRole and self.shown[index.row()] != whole
        return whole if cut else None

    def fill(self, rows: list[Row], metrics: QFontMetrics) -> None:
        self.beginResetModel()
        self.rows = rows
        self.shown = [r.fitted(metrics, LIST_WIDTH - _ROOM) for r in rows]
        self.endResetModel()


class CommandSearch(QLineEdit):
    """The box and its list (module docstring). ``focused`` fires when the
    box gets the focus: the window then checks the names are fresh."""

    focused = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("search")
        self.setPlaceholderText("Search a ticker, a name or a page…")
        self.addAction(icon("ph.magnifying-glass", PALETTE.muted), QLineEdit.LeadingPosition)
        self.setFixedWidth(BOX_WIDTH)
        self._commands: dict[str, Callable[[], None]] = {}
        self._pages: list[tuple[str, str]] = []            # (page, " its words")
        self._codes: dict[str, str] = {}
        self._others: list[tuple[str, str]] = []           # (command, " its words")
        self._charts: list[tuple[str, str]] = []
        self._guides: list[tuple[str, str]] = []
        self._name_pages: NamePages | None = None
        self._names: StoredNames | None = None             # None until first read
        self._open = False                                 # the list is wanted
        self._model = _Rows()
        self._completer = QCompleter(self._model, self)
        self._completer.setWidget(self)
        self._completer.setCompletionMode(QCompleter.UnfilteredPopupCompletion)
        self._completer.setCompletionRole(Qt.EditRole)
        self._completer.setMaxVisibleItems(ROWS_IN_VIEW)
        self.popup.setObjectName("completerPopup")
        self._completer.activated[QModelIndex].connect(
            lambda i: self._run(self._model.rows[i.row()]))
        # The highlighted row's ticker, or on none (Up from the first) the prefix.
        self._completer.highlighted[str].connect(self.setText)
        self.returnPressed.connect(self._on_return)
        self.textEdited.connect(self._on_edited)

        # Keyboard hint inside the field's right edge.
        hint_row = QHBoxLayout(self)
        hint_row.setContentsMargins(0, 0, SPACE_S, 0)
        hint_row.addStretch(1)
        hint_row.addWidget(label("Ctrl K", "kbd"))
        self.setTextMargins(0, 0, 52, 0)

    @property
    def popup(self) -> QAbstractItemView:
        """The list."""
        return self._completer.popup()

    # ------------------------------------------------------------- contents
    def set_pages(self, pages: Iterable[str], codes: Mapping[str, str],
                  name_pages: NamePages) -> None:
        """The window's pages, their codes (code -> page), and the offers
        for a name. Each has its command: "Go to <page>", "<CODE>: go to
        <page>"."""
        self._pages = [(page, _hay(page)) for page in pages]
        self._codes = dict(codes)
        self._name_pages = name_pages

    def set_commands(self, commands: dict[str, Callable[[], None]],
                     charts: Collection[str] = ()) -> None:
        """Every command, name -> what it runs. ``charts``: the names of the
        "Chart …" ones, one a stored symbol."""
        self._commands = commands
        of_pages = {_go(page) for page, _ in self._pages}
        of_pages |= {_go(page, code) for code, page in self._codes.items()}
        self._charts, self._guides, self._others = [], [], []
        for name in commands:
            if name not in of_pages:
                group = (self._charts if name in charts else
                         self._guides if name.startswith(_GUIDE) else self._others)
                group.append((name, _hay(name)))

    def set_names(self, names: StoredNames) -> None:
        """The names to search from now on. A list that's open without a
        highlight is filled again."""
        self._names = names
        if self._name_pages is not None:
            self._name_pages.set_index(names.index)
        if self._open and not self.popup.currentIndex().isValid():
            self._show(self.rows_for(self.text()))

    # ----------------------------------------------------------------- rows
    def rows_for(self, text: str) -> list[Row]:
        """The rows for ``text``, in the order of the module docstring."""
        if text.lstrip().startswith(SUM):
            return self._sum_rows(text)
        typed, said = words(text), " ".join(text.lower().split())
        if not said:
            return []
        rows: list[Row] = []
        seen: set[str] = set()

        def add(*more: Row | None) -> None:
            for row in more:
                if row is not None and row.text not in seen and len(rows) < ROWS:
                    seen.add(row.text)
                    rows.append(row)

        paged: set[str] = set()

        def add_pages(pages: Iterable[str], code: str = "") -> None:
            for page in pages:
                if page not in paged:
                    paged.add(page)
                    add(self._command(_go(page, code)))

        head, space, rest = text.lstrip().partition(" ")
        spaced = self._exact(head) if space else []
        if spaced and not rest.strip():                    # "msft ": its pages first
            for item in spaced:
                add(self._name_row(item), *self._page_rows(item))
        # 1. an exact code, page name or command
        if said.upper() in self._codes:
            add_pages([self._codes[said.upper()]], said.upper())
        add_pages(page for page, _ in self._pages if page.lower() == said)
        exact_command = next((n for n in self._commands if " ".join(n.lower().split()) == said),
                             None)
        if exact_command is not None:
            add(self._command(exact_command))
        if said == CALC.lower():
            add(Row(f"{CALC}: a sum, such as =MSFT-10%", self._start_sum, text))
        if spaced and rest.strip():                        # "msft fa"
            for item in spaced:
                add(*self._page_rows(item, rest))
        # 2. an exact ticker
        found = self._names.index.search(text) if self._names is not None else None
        if found is not None:
            add(*map(self._name_row, found.exact))
        # 3. pages, commands and codes starting with the text
        go = f"{said} ".startswith(_GO.lower())
        wanted = words(said[len(_GO):]) if go else typed
        add_pages(page for page, _ in _starting(self._pages, wanted, all_of=go))
        add(*(self._command(name) for name, _ in _starting(self._others, typed)))
        chart = " " + " ".join(typed)
        add(*(self._command(name) for name, hay in self._charts if typed and hay.startswith(chart)))
        for code, page in self._codes.items():
            if code.lower().startswith(said):
                add_pages([page], code)
        # 8. what's left, kept to one side so names can't push it out
        last = [self._command(_go(page)) for page, _ in self._pages
                if said in page.lower() and page not in paged]
        last += [self._command(name) for name, hay in
                 (*self._others, *self._charts, *self._guides)
                 if said in " ".join(name.lower().split()) or starts_a_word(typed, hay)]
        last = [row for row in last if row is not None and row.text not in seen]
        if found is not None:
            # 4. to 7.
            for item in found.exact:
                add(*self._page_rows(item))
            named = [self._name_row(item)
                     for item in (*found.starting, *found.named, *found.series)]
            named = [row for row in named if row is not None and row.text not in seen]
            add(*named[:max(0, ROWS - len(rows) - min(len(last), _LAST))])
        add(*last)
        if self._names is not None and (not rows or not self._names.index.any_list):
            missing = spaced and rest.strip() and not rows
            row = (Row(f"{_label(spaced[0])} has no page for “{rest.strip()}”", None, text)
                   if missing else self._none_row(text))
            rows = [*rows[:ROWS - 1], row]
        return rows

    def _exact(self, text: str) -> list[Name | Series]:
        if self._names is None:
            return []
        index = self._names.index
        return [*index.exact(text), *index.exact_series(text)]

    def _command(self, name: str) -> Row | None:
        run = self._commands.get(name)
        return None if run is None else Row(name, run, name)

    def _name_row(self, item: Name | Series) -> Row | None:
        """The name's own row: "MSFT · Microsoft Corp → Financials". None
        when no page takes it."""
        first = self._name_pages.first(item) if self._name_pages is not None else None
        if first is None:
            return None
        name = item.title if isinstance(item, Series) else item.name
        parts = [item.key if isinstance(item, Series) else item.label, name, *_notes(item)]
        text = " · ".join(p for p in parts if p) + f" → {first.title}"
        return Row(text, first.run, f"{_label(item)} ", name, item)

    def _page_rows(self, item: Name | Series, text: str = "") -> list[Row]:
        if self._name_pages is None:
            return []

        def row(offer: Offer) -> Row:
            return Row(offer.text, offer.run, offer.fill, item=item)
        return [row(offer) for offer in self._name_pages.offers(item, text)]

    def _none_row(self, text: str) -> Row:
        """Nothing matched, or no list is stored: says which, and fetches."""
        names = self._names
        said = (f"“{text.strip()}” isn't in the stored lists ({names.lists})"
                if names.index.any_list else "No ticker list is stored yet")
        what = FETCH_LISTS if names.can_fetch else (
            "set [sec] identity in settings.toml")
        return Row(f"{said}: {what}", self._commands.get(FETCH_LISTS), text)

    # ---------------------------------------------------------------- a sum
    def _sum_rows(self, text: str) -> list[Row]:
        """A sum's answer, or both of ``rate``'s, then what to know of it
        (module docstring, 3). Text with no answer says why."""
        typed = text.lstrip()[len(SUM):]
        if not typed.strip():
            return [Row(line, None, text) for line in help_lines()]
        try:
            result = calculate(typed, self._close_of, date.today())
        except CalcError as exc:
            return [Row(line, None, text) for line in self._lines(str(exc))]
        rows = [Row(a.shown if a.shown == a.reading else f"{a.shown} = {a.reading}",
                    lambda a=a: _copy(a), text, a.reading) for a in result.answers]
        first = result.answers[0].copied
        copies = f"Enter copies {first}" + (", or the row you highlight" if len(rows) > 1 else "")
        return rows + [Row(line, None, text) for note in (*result.notes, copies)
                       for line in self._lines(note)]

    def _close_of(self, name: str) -> Close | None:
        if self._names is None:
            raise CalcError("The stored closes are still being read")
        return self._names.closes(name)

    def _lines(self, text: str) -> list[str]:
        """``text`` in lines the list has room for."""
        metrics, lines = self.popup.fontMetrics(), [""]
        for word in text.split():
            longer = f"{lines[-1]} {word}".strip()
            if lines[-1] and metrics.horizontalAdvance(longer) > LIST_WIDTH - _ROOM:
                lines.append(word)
            else:
                lines[-1] = longer
        return lines

    def _start_sum(self) -> None:
        """CALC: the box with a ``=`` typed. After Qt has finished closing
        the list, which would close this one too."""
        def start() -> None:
            self.setFocus()
            self.setText(SUM)
            self._on_edited(SUM)
        QTimer.singleShot(0, self, start)

    # ----------------------------------------------------------------- keys
    def event(self, ev: QEvent) -> bool:
        if ev.type() == QEvent.KeyPress:
            on = self.popup.isVisible() and self.popup.currentIndex().isValid()
            if ev.key() == Qt.Key_Escape:
                self._open = False
            elif ev.key() == Qt.Key_Tab and self.popup.isVisible():
                self._list_pages(self.popup.currentIndex().row() if on else None)
                return True
            elif ev.key() in (Qt.Key_Return, Qt.Key_Enter) and on:
                ev.ignore()                # the completer runs it, once
                return False
        return super().event(ev)

    def focusInEvent(self, ev) -> None:
        super().focusInEvent(ev)
        if ev.reason() != Qt.PopupFocusReason:
            self.focused.emit()

    def _on_edited(self, text: str) -> None:
        self._open = True
        self._show(self.rows_for(text))

    def _show(self, rows: list[Row]) -> None:
        """Open the list on ``rows`` (none closes it), nothing highlighted.
        It's wider than the box and ends where the box does, so it stays
        inside the window."""
        self._model.fill(rows, self.popup.fontMetrics())
        self._completer.setCompletionPrefix(self.text())
        self._completer.complete(QRect(self.width() - LIST_WIDTH, 0, LIST_WIDTH, self.height()))
        popup = self.popup
        popup.selectionModel().clearCurrentIndex()
        if popup.isVisible():               # Qt's height leaves out the theme's padding
            frame = popup.height() - popup.viewport().height()
            popup.resize(LIST_WIDTH, frame + popup.sizeHintForRow(0) * min(len(rows), ROWS_IN_VIEW))

    def _list_pages(self, row: int | None) -> None:
        """Tab: the pages of the highlighted name, or of the first one."""
        rows = self._model.rows if row is None else self._model.rows[row:row + 1]
        item = next((r.item for r in rows if r.item is not None), None)
        if item is None:
            return
        self.setText(f"{_label(item)} ")
        own = self._name_row(item)
        self._show([*([own] if own is not None else []), *self._page_rows(item)][:ROWS])

    def _on_return(self) -> None:
        """Enter with nothing highlighted: the first row for the text as it
        is now."""
        rows = self.rows_for(self.text())
        if rows:
            self._run(rows[0])

    def _run(self, row: Row) -> None:
        if row.run is None:
            return
        self._open = False
        self.clear()
        self.popup.hide()
        self.clearFocus()
        row.run()


def _copy(answer: Answer) -> None:
    QGuiApplication.clipboard().setText(answer.copied)
    _logger.info("Copied %s", answer.copied)                 # the status bar shows it


def _go(page: str, code: str = "") -> str:
    """The name of the command that opens ``page``."""
    return f"{code}: go to {page}" if code else f"{_GO}{page}"


def _hay(name: str) -> str:
    return " " + " ".join(words(name))


def _starting(entries: list[tuple[str, str]], typed: list[str],
              all_of: bool = False) -> list[tuple[str, str]]:
    """The entries with a word starting with the typed text, those that
    start with it first; every one for no text, when ``all_of``."""
    if not typed:
        return list(entries) if all_of else []
    text = " " + " ".join(typed)
    got = [e for e in entries if starts_a_word(typed, e[1])]
    return sorted(got, key=lambda e: not e[1].startswith(text))


def _label(item: Name | Series) -> str:
    return item.id if isinstance(item, Series) else item.label


def _notes(item: Name | Series) -> list[str]:
    """What a name's row says beside its name (``data/names.py``, 4)."""
    if isinstance(item, Series):
        return []
    return [note for note, wanted in (
        ("mutual fund", item.kind == FUND_CLASS),
        ("not in today's lists", not item.listed),
        (f"bars end {item.bars_end}", item.bars_end is not None)) if wanted]
