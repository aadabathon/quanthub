"""Your alerts, each time one was met, and what you did (AL, D184).

* ``alerts``: a row per alert (``data/alerts.py``): its condition, the day
  it was set, your reason and plan, how far it has been checked, and how it
  ended. An alert is never deleted, and its condition never changes:
  changing a level ends the alert and adds one that names it
  (``replaces``), so an exit that was moved can be seen to have moved.
* ``alert_events``: a row per alert and session that met it, with that
  day's prices, the level on its scale, when the check found it, and your
  answer. The key is the alert and the day, so a rerun can't add a second.
  ``notified`` is whether Windows took its notification: 1 or 0 once the
  daily run has tried, and empty when it hasn't (one you found yourself, by
  "Check now" or the command, needs none).

**Two processes may check at once:** the app and the scheduled run.
``save_check`` writes only if the alert is still as the caller read it, in
one transaction with the events, so a crossing is recorded once and an
answer given meanwhile is kept.

Times are New York's, without the zone, as the market summary's are. An
empty text is "none". Schema v25 (``storage/schema.py``) adds the tables to
older files, after the backup. Every public method holds the connection
lock, as the other stores do.
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterable
from datetime import date, datetime
from pathlib import Path

from quant_hub.data.alerts import (
    ANSWERED,
    DAY,
    ENDED,
    EXPIRED,
    MET,
    REPLACED,
    WATCHING,
    Alert,
    Condition,
    Event,
    Progress,
)
from quant_hub.storage.bar_store import StorageError

_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"

# Frozen v25 definitions, also used by the 24 -> 25 migration.
V25_TABLES = (
    "CREATE TABLE IF NOT EXISTS alerts (id INTEGER PRIMARY KEY, ticker TEXT NOT NULL, "
    "cik INTEGER, kind TEXT NOT NULL, op TEXT NOT NULL, level REAL, day TEXT NOT NULL, "
    "set_at TEXT NOT NULL, until TEXT NOT NULL, why TEXT NOT NULL, plan TEXT NOT NULL, "
    "state TEXT NOT NULL, looked TEXT NOT NULL, checked TEXT NOT NULL, waiting INTEGER NOT NULL, "
    "problem TEXT NOT NULL, replaces INTEGER REFERENCES alerts(id), ended_at TEXT NOT NULL, "
    "ended TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS alert_events (alert_id INTEGER NOT NULL REFERENCES alerts(id), "
    "day TEXT NOT NULL, level REAL, open REAL, high REAL, low REAL, close REAL, "
    "note TEXT NOT NULL, found_at TEXT NOT NULL, notified INTEGER, answer TEXT NOT NULL, "
    "answer_why TEXT NOT NULL, answered_at TEXT NOT NULL, "
    "PRIMARY KEY (alert_id, day)) WITHOUT ROWID",
)

_ALERT = ("id, ticker, cik, kind, op, level, day, set_at, until, why, plan, state, looked, "
          "checked, waiting, problem, replaces, ended_at, ended")
_EVENT = ("alert_id, day, level, open, high, low, close, note, found_at, notified, answer, "
          "answer_why, answered_at")


def _text(value: date | datetime | None) -> str:
    if value is None:
        return ""
    return value.strftime(_TIME_FORMAT) if isinstance(value, datetime) else value.isoformat()


def _day(text: str) -> date | None:
    return date.fromisoformat(text) if text else None


def _time(text: str) -> datetime | None:
    return datetime.strptime(text, _TIME_FORMAT) if text else None


def _alert(row: tuple) -> Alert:
    (number, ticker, cik, kind, op, level, day, set_at, until, why, plan, state, looked, checked,
     waiting, problem, replaces, ended_at, ended) = row
    return Alert(Condition(kind, ticker, op, level, _day(day)), _time(set_at), why, plan,
                 _day(until), state, Progress(_day(looked), _day(checked), bool(waiting)),
                 problem, cik, replaces, _time(ended_at), ended, number)


def _event(row: tuple) -> Event:
    (day, level, opened, high, low, close, note, found_at, notified, answer, why,
     answered_at) = row
    return Event(_day(day), level, opened, high, low, close, note, _time(found_at),
                 None if notified is None else bool(notified), answer, why, _time(answered_at))


class AlertStore:
    """See module docstring. ``db_path`` may be ``":memory:"`` (tests)."""

    def __init__(self, db_path: str | Path) -> None:
        self._lock = threading.Lock()
        if str(db_path) != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        try:
            self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
            with self._conn:
                for statement in V25_TABLES:
                    self._conn.execute(statement)
        except sqlite3.Error as exc:
            raise StorageError(f"could not open the alerts store: {exc}") from exc

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # ------------------------------------------------------------- reading
    def alerts(self, ended: bool = False) -> list[Alert]:
        """The alerts not ended, oldest first; every one with ``ended``."""
        where = "" if ended else f" WHERE state<>'{ENDED}'"
        return [_alert(r) for r in self._read(f"SELECT {_ALERT} FROM alerts{where} ORDER BY id")]

    def alert(self, number: int) -> Alert | None:
        rows = self._read(f"SELECT {_ALERT} FROM alerts WHERE id=?", (number,))
        return _alert(rows[0]) if rows else None

    def events(self) -> dict[int, tuple[Event, ...]]:
        """Each alert's events, oldest first."""
        found: dict[int, list[Event]] = {}
        for number, *row in self._read(f"SELECT {_EVENT} FROM alert_events ORDER BY alert_id, "
                                       "day"):
            found.setdefault(number, []).append(_event(tuple(row)))
        return {number: tuple(events) for number, events in found.items()}

    # ------------------------------------------------------------- writing
    def add(self, alert: Alert, events: Iterable[Event] = ()) -> int:
        """Keep a new alert (its ``id`` is ignored) with any event it starts
        with, and end the one it ``replaces``; returns its number."""
        c, p = alert.condition, alert.progress
        with self._lock:
            try:
                with self._conn:
                    if alert.replaces is not None:
                        self._end(alert.replaces, REPLACED, alert.set_at)
                    number = self._conn.execute(
                        "INSERT INTO alerts (ticker, cik, kind, op, level, day, set_at, until, "
                        "why, plan, state, looked, checked, waiting, problem, replaces, ended_at, "
                        "ended) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'','')",
                        (c.ticker, alert.cik, c.kind, c.op, c.level, _text(c.day),
                         _text(alert.set_at), _text(alert.until), alert.why, alert.plan,
                         alert.state, _text(p.looked), _text(p.checked), int(p.waiting),
                         alert.problem, alert.replaces)).lastrowid
                    self._add_events(number, events)
            except sqlite3.Error as exc:
                raise StorageError(f"could not save the alert: {exc}") from exc
        return number

    def save_check(self, was: Alert, progress: Progress, events: Iterable[Event] = (),
                   problem: str = "", cik: int | None = None,
                   expired_at: datetime | None = None) -> str:
        """Record how far a check got and what it found, if the alert is
        still as ``was`` (module docstring); returns its new state, or "" if
        it wasn't. A price or a date that's met stops there; a day's move
        goes on. An alert that reached its end date ends at ``expired_at``,
        except a day's move with a day you haven't answered: it stops being
        watched, and ends with your answer."""
        events = tuple(events)
        with self._lock:
            try:
                with self._conn:
                    met = bool(events) or bool(self._conn.execute(
                        "SELECT 1 FROM alert_events WHERE alert_id=? AND answer='' LIMIT 1",
                        (was.id,)).fetchone())
                    over = expired_at is not None
                    state = (MET if met and (over or was.condition.kind != DAY) else
                             ENDED if over else WATCHING)
                    ended_at, ended = ((_text(expired_at), EXPIRED) if state == ENDED
                                       else ("", ""))
                    changed = self._conn.execute(
                        "UPDATE alerts SET state=?, looked=?, checked=?, waiting=?, problem=?, "
                        "cik=?, ended_at=?, ended=? WHERE id=? AND state=? AND looked=?",
                        (state, _text(progress.looked), _text(progress.checked),
                         int(progress.waiting), problem, cik if cik is not None else was.cik,
                         ended_at, ended, was.id, WATCHING, _text(was.progress.looked))).rowcount
                    if changed:
                        self._add_events(was.id, events)
            except sqlite3.Error as exc:
                raise StorageError(f"could not save the check of alert #{was.id}: {exc}") from exc
        return state if changed else ""

    def answer(self, number: int, answer: str, why: str, at: datetime,
               days: Iterable[date] | None = None) -> int:
        """Answer every event of the alert still without one, or only those
        on ``days``; returns how many. An alert that isn't watched any more
        ends once nothing is left to answer."""
        on = None if days is None else [_text(d) for d in days]
        only = "" if on is None else f" AND day IN ({','.join('?' * len(on))})"
        with self._lock:
            try:
                with self._conn:
                    answered = self._conn.execute(
                        "UPDATE alert_events SET answer=?, answer_why=?, answered_at=? "
                        f"WHERE alert_id=? AND answer=''{only}",
                        (answer, why, _text(at), number, *(on or ()))).rowcount
                    if answered:
                        self._conn.execute(
                            "UPDATE alerts SET state=?, ended_at=?, ended=? WHERE id=? AND "
                            "state=? AND NOT EXISTS (SELECT 1 FROM alert_events WHERE "
                            "alert_id=alerts.id AND answer='')",
                            (ENDED, _text(at), ANSWERED, number, MET))
            except sqlite3.Error as exc:
                raise StorageError(f"could not save the answer to #{number}: {exc}") from exc
        return answered

    def notified(self, events: Iterable[tuple[int, date]], taken: bool) -> None:
        """Record whether Windows took the notification of each (alert, day)."""
        with self._lock:
            try:
                with self._conn:
                    self._conn.executemany(
                        "UPDATE alert_events SET notified=? WHERE alert_id=? AND day=?",
                        [(int(taken), number, _text(day)) for number, day in events])
            except sqlite3.Error as exc:
                raise StorageError(f"could not save the notification: {exc}") from exc

    def end(self, number: int, how: str, at: datetime) -> None:
        """End an alert that's being watched."""
        with self._lock:
            try:
                with self._conn:
                    self._end(number, how, at)
            except sqlite3.Error as exc:
                raise StorageError(f"could not end alert #{number}: {exc}") from exc

    # ----------------------------------------------------------- internals
    def _end(self, number: int, how: str, at: datetime) -> None:
        if not self._conn.execute(
                "UPDATE alerts SET state=?, ended_at=?, ended=? WHERE id=? AND state=? AND NOT "
                "EXISTS (SELECT 1 FROM alert_events WHERE alert_id=alerts.id AND answer='')",
                (ENDED, _text(at), how, number, WATCHING)).rowcount:
            raise StorageError(f"alert #{number} isn't being watched, or was just met: answer it "
                               "first")

    def _add_events(self, number: int, events: Iterable[Event]) -> None:
        self._conn.executemany(
            f"INSERT OR IGNORE INTO alert_events ({_EVENT}) VALUES "
            "(?,?,?,?,?,?,?,?,?,NULL,'','','')",
            [(number, _text(e.day), e.level, e.open, e.high, e.low, e.close, e.note,
              _text(e.found_at)) for e in events])

    def _read(self, sql: str, arguments: tuple = ()) -> list[tuple]:
        with self._lock:
            try:
                return self._conn.execute(sql, arguments).fetchall()
            except sqlite3.Error as exc:
                raise StorageError(f"alerts store read failed: {exc}") from exc

