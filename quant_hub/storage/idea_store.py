"""SQLite store for the idea record: ideas, their forecasts, what happened
(D197).

**Append only,** as the desk's record is: there is no update and no delete,
so nothing can be revised once the outcome is known. An author forecasts an
idea once, and an outcome is stored once.

``ideas``
    A stock, its direction, source and reason; when it was had and entered;
    its window; the price source; and the yardstick fixed that day (beta and
    its error, the usual move, the no-edge quantiles, the last close used).
    ``sha256`` is the file it was imported from, else empty.
``idea_forecasts``
    One row an author and idea: five quantiles, as JSON.
``idea_outcomes``
    One row an idea: its status, the return over the market, and the closes
    of the stock and of SPY it was read from, as JSON. The test needs every
    day (``models/ideas.py``, section 4), and a record mustn't move when a
    provider revises a price.

Schema v29 (``storage/schema.py``) adds the tables to older files, after the
backup. Times are this machine's, as the desk's are. Every public method
holds the connection lock, as the other stores do.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Iterable
from datetime import date, datetime
from pathlib import Path

from quant_hub.data.ideas import Forecast, Idea, IdeaError, Outcome, Yardstick
from quant_hub.storage.bar_store import StorageError

_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"

# Frozen v29 definition, also used by the 28 -> 29 migration.
V29_TABLES = (
    "CREATE TABLE IF NOT EXISTS ideas (id INTEGER PRIMARY KEY, symbol TEXT NOT NULL, "
    "direction TEXT NOT NULL, source TEXT NOT NULL, why TEXT NOT NULL, "
    "recorded_at TEXT NOT NULL, entered_at TEXT NOT NULL, start_on TEXT NOT NULL, "
    "end_on TEXT NOT NULL, prices TEXT NOT NULL, beta REAL NOT NULL, beta_error REAL NOT NULL, "
    "usual REAL NOT NULL, quantiles TEXT NOT NULL, closes_through TEXT NOT NULL, "
    "sha256 TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS idea_forecasts (idea INTEGER NOT NULL REFERENCES ideas(id), "
    "author TEXT NOT NULL, quantiles TEXT NOT NULL, written_at TEXT NOT NULL, "
    "entered_at TEXT NOT NULL, sha256 TEXT NOT NULL, PRIMARY KEY (idea, author)) WITHOUT ROWID",
    "CREATE TABLE IF NOT EXISTS idea_outcomes (idea INTEGER PRIMARY KEY REFERENCES ideas(id), "
    "status TEXT NOT NULL, result REAL, closes TEXT NOT NULL, market TEXT NOT NULL, "
    "note TEXT NOT NULL, resolved_at TEXT NOT NULL)",
)


def _time(at: datetime) -> str:
    """This machine's local time, whatever zone ``at`` came in."""
    return (at.astimezone().replace(tzinfo=None) if at.tzinfo else at).strftime(_TIME_FORMAT)


def _at(text: str) -> datetime:
    return datetime.strptime(text, _TIME_FORMAT)


def _list(numbers: Iterable[float]) -> str:
    return json.dumps([float(x) for x in numbers], allow_nan=False)


def _idea(row: tuple) -> Idea:
    (number, symbol, direction, source, why, recorded, entered, start, end, prices, beta, error,
     usual, quantiles, through, sha256) = row
    return Idea(symbol, direction, source, why, _at(recorded), _at(entered),
                date.fromisoformat(start), date.fromisoformat(end), prices,
                Yardstick(beta, error, usual, tuple(json.loads(quantiles)),
                          date.fromisoformat(through)), sha256, number)


class IdeaStore:
    """See module docstring. ``db_path`` may be ``":memory:"`` (tests)."""

    def __init__(self, db_path: str | Path) -> None:
        self._lock = threading.Lock()
        if str(db_path) != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        try:
            self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
            with self._conn:
                for statement in V29_TABLES:
                    self._conn.execute(statement)
        except sqlite3.Error as exc:
            raise StorageError(f"could not open the idea store: {exc}") from exc

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # ---------------------------------------------------------------- append
    def add(self, idea: Idea, forecast: Forecast | None = None) -> Idea:
        """Keep ``idea``, and its first forecast with it when it came from a
        file: both or neither. Returns the idea with its number."""
        y = idea.yardstick
        with self._lock:
            try:
                with self._conn:
                    number = self._conn.execute(
                        "INSERT INTO ideas (symbol, direction, source, why, recorded_at, "
                        "entered_at, start_on, end_on, prices, beta, beta_error, usual, "
                        "quantiles, closes_through, sha256) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (idea.symbol, idea.direction, idea.source, idea.why,
                         _time(idea.recorded_at), _time(idea.entered_at), idea.start.isoformat(),
                         idea.end.isoformat(), idea.prices, y.beta, y.beta_error, y.usual,
                         _list(y.quantiles), y.through.isoformat(), idea.sha256)).lastrowid
                    if forecast is not None:
                        self._insert(forecast, number)
            except sqlite3.Error as exc:
                raise StorageError(f"could not save the idea: {exc}") from exc
        return idea.numbered(number)

    def forecast(self, forecast: Forecast) -> None:
        """Keep an author's forecast; an ``IdeaError`` when they made one."""
        with self._lock:
            try:
                with self._conn:
                    self._insert(forecast, forecast.idea)
            except sqlite3.IntegrityError:
                raise IdeaError(f"{forecast.author} already forecast "
                                f"#{forecast.idea}") from None
            except sqlite3.Error as exc:
                raise StorageError(f"could not save the forecast: {exc}") from exc

    def _insert(self, f: Forecast, number: int) -> None:
        self._conn.execute(
            "INSERT INTO idea_forecasts VALUES (?,?,?,?,?,?)",
            (number, f.author, _list(f.quantiles), _time(f.written_at), _time(f.entered_at),
             f.sha256))

    def resolve(self, outcome: Outcome) -> bool:
        """Keep what happened, once: False when it's already known."""
        with self._lock:
            try:
                with self._conn:
                    return self._conn.execute(
                        "INSERT OR IGNORE INTO idea_outcomes VALUES (?,?,?,?,?,?,?)",
                        (outcome.idea, outcome.status, outcome.result, _list(outcome.closes),
                         _list(outcome.market), outcome.note,
                         _time(outcome.resolved_at))).rowcount > 0
            except sqlite3.Error as exc:
                raise StorageError(f"could not save the outcome: {exc}") from exc

    # ------------------------------------------------------------------ read
    def ideas(self) -> list[Idea]:
        """Every idea, in the order they were entered."""
        return [_idea(row) for row in self._read(
            "SELECT id, symbol, direction, source, why, recorded_at, entered_at, start_on, "
            "end_on, prices, beta, beta_error, usual, quantiles, closes_through, sha256 "
            "FROM ideas ORDER BY id")]

    def forecasts(self) -> list[Forecast]:
        """Every forecast, by idea and then as they were entered."""
        return [Forecast(idea, author, tuple(json.loads(q)), _at(written), _at(entered), sha256)
                for idea, author, q, written, entered, sha256 in self._read(
                    "SELECT idea, author, quantiles, written_at, entered_at, sha256 "
                    "FROM idea_forecasts ORDER BY idea, entered_at, author")]

    def outcomes(self) -> list[Outcome]:
        """Every outcome, in the order they were resolved."""
        return [Outcome(idea, status, result, tuple(json.loads(closes)),
                        tuple(json.loads(market)), note, _at(at))
                for idea, status, result, closes, market, note, at in self._read(
                    "SELECT idea, status, result, closes, market, note, resolved_at "
                    "FROM idea_outcomes ORDER BY resolved_at, idea")]

    def _read(self, sql: str) -> list[tuple]:
        with self._lock:
            try:
                return self._conn.execute(sql).fetchall()
            except sqlite3.Error as exc:
                raise StorageError(f"the idea store couldn't be read: {exc}") from exc
