"""The store file's schema version, and a backup before any change to it
(F1, D36).

Every store (bars, view state, option chains) lives in one SQLite file
(D17), and each creates its own tables with ``CREATE TABLE IF NOT EXISTS``.
That defines the *current* schema for a new file, but it can't change an
existing one. So the file carries one version for all of them, in a
``schema_migrations`` table (a row per step applied: the version reached,
when, and the backup taken first). ``prepare_store`` runs before any store
opens the file:

* **New file:** nothing to migrate. It records ``SCHEMA_VERSION``, and the
  stores then create their tables.
* **Older file:** it first copies the whole database into ``backups/``
  beside it, with SQLite's online backup API (a consistent snapshot, even
  of a file another connection has open). Then it applies each step in
  order and records it, all in one transaction. If any step fails, all of
  them roll back and it raises: the file is as it was, so the Quant Hub
  that wrote it can still open it, and the backup stays too.
* **Newer file** (written by a later Quant Hub): it refuses, rather than
  let this version's stores write into a schema they don't understand.

**Two programs at once** (D199). The app and the scheduled commands each
call this when they start, so two can find the same old file together. The
version read first only says whether there's anything to do. To do it, a
program takes SQLite's write lock (``BEGIN IMMEDIATE``), which one
connection at a time can hold, and **reads the version again**. It holds
the lock from there through the backup and the last step. So the second
program waits, then finds the file up to date and goes on, with no backup
of its own. It waits up to ``LOCK_WAIT_S``, then raises, having changed
nothing. While one upgrades, others can still read the file, except for the
moment of the commit. An up-to-date file, the usual start, is never locked.

Versions:

* **0:** every file from before versioning (tables, no ``schema_migrations``).
* **1** (F1): the 0 → 1 step changes no table. It only adopts the file, so
  the first run after F1 leaves a backup of every existing store.
* **2** (F3, D38): bars gain a price ``basis`` in their key, and the
  ``refreshes`` table appears. SQLite can't change a primary key in place,
  so the step rebuilds ``bars``: every existing bar is ``traded``, which is
  what IBKR's TRADES and every earlier import are.
* **3** (R3, D42): the research tables (``research_runs``,
  ``research_papers``).
* **4** (W5, D47): SEC facts as filed, their filers, and the ticker map
  (``sec_facts``, ``sec_filers``, ``sec_tickers``).
* **5** (W6, D48): saved valuations (``valuations``).
* **6:** reserved. The step creates no table; a file reaching 6 is
  otherwise the same as at 5.
* **7** (D60): external series as fetched, and their values (``ext_series``,
  ``ext_values``).
* **8** (D62): funds' holdings as filed on N-PORT, and the fund ticker map
  (``fund_tickers``, ``fund_filings``, ``fund_holdings``).
* **9** (D66): held symbols' ISINs (``security_ids``), for the
  look-through count.
* **10** (D74): each positions snapshot's file hash
  (``position_snapshots.sha256``), so a second import of the same file is
  flagged before it's stored. Older snapshots get an empty hash.
* **11** (TR1, D90): imported activity, a broker's transaction history
  (``activity_imports``, ``activity``).
* **12** (D1, D96): the desk's snapshots, their claims, and decisions
  (``desk_snapshots``, ``desk_claims``, ``desk_decisions``), append only.
* **13** (D4, D104): what happened to each claim's target
  (``desk_outcomes``), stored once, append only.
* **14** (A1): the desk's daily runs (``desk_runs``), append only.
* **15** (S1, D139): each SEC filer's profile and filing index, from the
  submissions API (``sec_profiles``, ``sec_filings``).
* **16** (S2, D140): Massive's dividends and short interest, and when each
  was fetched (``dividends``, ``short_interest``, ``corporate_fetches``).
* **17** (S3, D142): every US stock's day from Massive's market summary,
  the splits, the ticker list, SEC frames, and what was fetched when
  (``market_days``, ``stock_splits``, ``market_tickers``, ``sec_frames``,
  ``market_fetches``).
* **18** (HMAP, D143): each CUSIP's ticker from OpenFIGI
  (``cusip_tickers``).
* **19** (S4a, D146): insiders' ownership filings as filed
  (``insider_filings``, ``insider_owners``, ``insider_transactions``,
  ``insider_footnotes``).
* **20** (S4b, D147): the quarterly insider files loaded
  (``insider_datasets``), and ``insider_transactions`` indexed by date.
* **21** (S5, D149): Massive's news (``news_articles``, ``news_tickers``,
  ``news_fetches``).
* **22** (HDSa, D172): the SEC's 13F filings, the mapped names' holdings and
  every CUSIP's totals (``thirteenf_windows``, ``thirteenf_filings``,
  ``thirteenf_holdings``, ``thirteenf_totals``).
* **23** (X, D173): Massive's extras, short volume, free floats, related
  tickers and IPOs (``short_volume``, ``free_floats``, ``related_tickers``,
  ``ipos``).
* **24** (EQSa, D180): ``sec_frames`` gains ``start``, a flow's first day,
  and the Screener's two tables appear: filers' own figures and their
  industry codes (``sec_company_facts``, ``filer_industries``).
* **25** (ALa, D187): your alerts, and each time one was met with your
  answer (``alerts``, ``alert_events``).
* **26** (D191): your debts, a row for each dated record (``liabilities``).
* **27** (D195): the scheduled option-chain runs (``chain_runs``), append only.
* **28** (FC, D196): the text of the 10-Ks and 10-Qs you compared
  (``filing_texts``).
* **29** (D197): ideas about a stock against the market, the forecasts of
  each and what happened (``ideas``, ``idea_forecasts``, ``idea_outcomes``),
  append only.
* **30** (D198): the CFTC's futures positioning, a row a market and report day
  (``positioning_reports``).
* **31** (D205): your lines on the Chart page (``drawings``).

Steps are frozen: each one spells out its own SQL, never the stores'
current schema, which keeps moving. A test holds a migrated file and a new
one to the same tables.

Backups are never deleted automatically: they're the only copy of history
IBKR won't serve again.
"""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from quant_hub.storage.bar_store import StorageError

_logger = logging.getLogger(__name__)

SCHEMA_VERSION = 31
BACKUP_DIR = "backups"
LOCK_WAIT_S = 60.0
"""How long to wait for another program's upgrade (module docstring), its
backup and its steps: half a second for a 39 MB store, measured 2026-12-28,
and 4 s that day on a computer still starting up."""

_TABLE = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version    INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL,
    backup     TEXT
);
"""


def _adopt(conn: sqlite3.Connection) -> None:
    """0 -> 1: the pre-versioning tables already are version 1."""


_BARS_V2 = """
CREATE TABLE bars_v2 (
    instrument_id INTEGER NOT NULL REFERENCES instruments(id),
    source        TEXT NOT NULL,
    bar_size      TEXT NOT NULL,
    basis         TEXT NOT NULL CHECK (basis IN ('traded', 'adjusted')),
    ts            TEXT NOT NULL,
    open   REAL CHECK (open   IS NULL OR open  > 0),
    high   REAL CHECK (high   IS NULL OR high  > 0),
    low    REAL CHECK (low    IS NULL OR low   > 0),
    close  REAL NOT NULL CHECK (close > 0),
    volume REAL CHECK (volume IS NULL OR volume >= 0),
    CHECK (high IS NULL OR low IS NULL OR high >= low),
    PRIMARY KEY (instrument_id, source, bar_size, basis, ts)
) WITHOUT ROWID
"""

_REFRESHES_V2 = """
CREATE TABLE IF NOT EXISTS refreshes (
    instrument_id INTEGER NOT NULL REFERENCES instruments(id),
    source        TEXT NOT NULL,
    bar_size      TEXT NOT NULL,
    basis         TEXT NOT NULL,
    refreshed_on  TEXT NOT NULL,
    PRIMARY KEY (instrument_id, source, bar_size, basis)
) WITHOUT ROWID
"""


def _price_basis(conn: sqlite3.Connection) -> None:
    """1 -> 2: bars gain a basis in their key; every stored bar is traded."""
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "bars" in tables:
        conn.execute(_BARS_V2)
        conn.execute(
            "INSERT INTO bars_v2 (instrument_id, source, bar_size, basis, ts, open, high,"
            " low, close, volume) SELECT instrument_id, source, bar_size, 'traded', ts,"
            " open, high, low, close, volume FROM bars")
        conn.execute("DROP TABLE bars")
        conn.execute("ALTER TABLE bars_v2 RENAME TO bars")
    if "instruments" in tables:
        conn.execute(_REFRESHES_V2)


# Step from version v to v + 1, keyed by v.
def _research(conn: sqlite3.Connection) -> None:
    """2 -> 3: append-only experiments and a local paper catalog."""
    from quant_hub.storage.research_store import V3_TABLES
    for statement in V3_TABLES:
        conn.execute(statement)


def _fundamentals(conn: sqlite3.Connection) -> None:
    """3 -> 4: SEC facts as filed, their filers, and the ticker map (W5)."""
    from quant_hub.storage.fundamentals_store import V4_TABLES
    for statement in V4_TABLES:
        conn.execute(statement)


def _valuations(conn: sqlite3.Connection) -> None:
    """4 -> 5: saved valuations, immutable records (W6)."""
    from quant_hub.storage.valuation_store import V5_TABLES
    for statement in V5_TABLES:
        conn.execute(statement)


def _reserved(conn: sqlite3.Connection) -> None:
    """5 -> 6: reserved; no table changes."""


def _series(conn: sqlite3.Connection) -> None:
    """6 -> 7: external series and their values (D60)."""
    from quant_hub.storage.series_store import V7_TABLES
    for statement in V7_TABLES:
        conn.execute(statement)


def _holdings(conn: sqlite3.Connection) -> None:
    """7 -> 8: funds' N-PORT holdings and the fund ticker map (D62)."""
    from quant_hub.storage.holdings_store import V8_TABLES
    for statement in V8_TABLES:
        conn.execute(statement)


def _security_ids(conn: sqlite3.Connection) -> None:
    """8 -> 9: held symbols' ISINs (D66)."""
    from quant_hub.storage.holdings_store import V9_TABLES
    for statement in V9_TABLES:
        conn.execute(statement)


def _snapshot_hashes(conn: sqlite3.Connection) -> None:
    """9 -> 10: a file hash per positions snapshot (D74). Frozen SQL; a file
    that never opened the position store gains the column with the table."""
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "position_snapshots" not in tables:
        return
    columns = {r[1] for r in conn.execute("PRAGMA table_info(position_snapshots)")}
    if "sha256" not in columns:
        conn.execute("ALTER TABLE position_snapshots ADD COLUMN sha256 TEXT NOT NULL DEFAULT ''")


def _activity(conn: sqlite3.Connection) -> None:
    """10 -> 11: imported activity (D90)."""
    from quant_hub.storage.activity_store import V11_TABLES
    for statement in V11_TABLES:
        conn.execute(statement)


def _desk(conn: sqlite3.Connection) -> None:
    """11 -> 12: the desk's snapshots, claims and decisions (D96)."""
    from quant_hub.storage.desk_store import V12_TABLES
    for statement in V12_TABLES:
        conn.execute(statement)


def _outcomes(conn: sqlite3.Connection) -> None:
    """12 -> 13: the desk's outcomes (D104)."""
    from quant_hub.storage.desk_store import V13_TABLES
    for statement in V13_TABLES:
        conn.execute(statement)


def _runs(conn: sqlite3.Connection) -> None:
    """13 -> 14: the desk's daily runs (A1)."""
    from quant_hub.storage.desk_store import V14_TABLES
    for statement in V14_TABLES:
        conn.execute(statement)


def _submissions(conn: sqlite3.Connection) -> None:
    """14 -> 15: SEC profiles and filing indexes (S1, D139)."""
    from quant_hub.storage.fundamentals_store import V15_TABLES
    for statement in V15_TABLES:
        conn.execute(statement)


def _corporate(conn: sqlite3.Connection) -> None:
    """15 -> 16: dividends and short interest (S2, D140)."""
    from quant_hub.storage.corporate_store import V16_TABLES
    for statement in V16_TABLES:
        conn.execute(statement)


def _market(conn: sqlite3.Connection) -> None:
    """16 -> 17: the market summary, splits, tickers and SEC frames (S3, D142)."""
    from quant_hub.storage.market_store import V17_TABLES
    for statement in V17_TABLES:
        conn.execute(statement)


def _cusips(conn: sqlite3.Connection) -> None:
    """17 -> 18: CUSIPs' tickers (HMAP, D143)."""
    from quant_hub.storage.market_store import V18_TABLES
    for statement in V18_TABLES:
        conn.execute(statement)


def _insiders(conn: sqlite3.Connection) -> None:
    """18 -> 19: insiders' ownership filings (S4a, D146)."""
    from quant_hub.storage.insider_store import V19_TABLES
    for statement in V19_TABLES:
        conn.execute(statement)


def _insider_datasets(conn: sqlite3.Connection) -> None:
    """19 -> 20: the quarterly insider files, and lines by date (S4b, D147)."""
    from quant_hub.storage.insider_store import V20_TABLES
    for statement in V20_TABLES:
        conn.execute(statement)


def _news(conn: sqlite3.Connection) -> None:
    """20 -> 21: Massive's news (S5, D149)."""
    from quant_hub.storage.news_store import V21_TABLES
    for statement in V21_TABLES:
        conn.execute(statement)


def _holders(conn: sqlite3.Connection) -> None:
    """21 -> 22: 13F filings, holdings and totals (HDSa, D172)."""
    from quant_hub.storage.holders_store import V22_TABLES
    for statement in V22_TABLES:
        conn.execute(statement)


def _extras(conn: sqlite3.Connection) -> None:
    """22 -> 23: Massive's extras (X, D173)."""
    from quant_hub.storage.extras_store import V23_TABLES
    for statement in V23_TABLES:
        conn.execute(statement)


def _screener(conn: sqlite3.Connection) -> None:
    """23 -> 24: frames' start dates, and the Screener's tables (EQSa, D180)."""
    from quant_hub.storage.market_store import add_v24
    add_v24(conn)


def _alerts(conn: sqlite3.Connection) -> None:
    """24 -> 25: alerts, their events and your answers (ALa, D187)."""
    from quant_hub.storage.alerts_store import V25_TABLES
    for statement in V25_TABLES:
        conn.execute(statement)


def _liabilities(conn: sqlite3.Connection) -> None:
    """25 -> 26: your debts (D191)."""
    from quant_hub.storage.liabilities_store import V26_TABLES
    for statement in V26_TABLES:
        conn.execute(statement)


def _chain_runs(conn: sqlite3.Connection) -> None:
    """26 -> 27: the scheduled option-chain runs (D195)."""
    from quant_hub.storage.chain_store import V27_TABLES
    for statement in V27_TABLES:
        conn.execute(statement)


def _filing_texts(conn: sqlite3.Connection) -> None:
    """27 -> 28: the text of 10-Ks and 10-Qs (FC, D196)."""
    from quant_hub.storage.filing_texts_store import V28_TABLES
    for statement in V28_TABLES:
        conn.execute(statement)


def _ideas(conn: sqlite3.Connection) -> None:
    """28 -> 29: the idea record's three tables (D197)."""
    from quant_hub.storage.idea_store import V29_TABLES
    for statement in V29_TABLES:
        conn.execute(statement)


def _positioning(conn: sqlite3.Connection) -> None:
    """29 -> 30: the CFTC's futures positioning (D198)."""
    from quant_hub.storage.positioning_store import V30_TABLES
    for statement in V30_TABLES:
        conn.execute(statement)


def _drawings(conn: sqlite3.Connection) -> None:
    """30 -> 31: your lines on the Chart page (D205)."""
    from quant_hub.storage.drawing_store import V31_TABLES
    for statement in V31_TABLES:
        conn.execute(statement)


_STEPS: dict[int, Callable[[sqlite3.Connection], None]] = {
    0: _adopt, 1: _price_basis, 2: _research, 3: _fundamentals, 4: _valuations, 5: _reserved,
    6: _series, 7: _holdings, 8: _security_ids, 9: _snapshot_hashes, 10: _activity,
    11: _desk, 12: _outcomes, 13: _runs, 14: _submissions, 15: _corporate, 16: _market,
    17: _cusips, 18: _insiders, 19: _insider_datasets, 20: _news, 21: _holders, 22: _extras,
    23: _screener, 24: _alerts, 25: _liabilities, 26: _chain_runs, 27: _filing_texts,
    28: _ideas, 29: _positioning, 30: _drawings,
}


@dataclass(frozen=True)
class StoreSchema:
    """What ``prepare_store`` found and did."""

    version: int                   # the file's version now
    migrated_from: int | None      # None: nothing needed doing
    backup: Path | None            # the copy taken before migrating


def prepare_store(db_path: str | Path,
                  now: Callable[[], datetime] = datetime.now) -> StoreSchema:
    """Bring the file at ``db_path`` to ``SCHEMA_VERSION`` (module docstring)."""
    if str(db_path) == ":memory:":
        return StoreSchema(SCHEMA_VERSION, None, None)
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        # Autocommit mode: the one transaction is opened and closed explicitly
        # below, so table changes are transactional too.
        conn = sqlite3.connect(str(path), isolation_level=None, timeout=LOCK_WAIT_S)
    except sqlite3.Error as exc:
        raise StorageError(f"could not open {path}: {exc}") from exc
    try:
        found = _version(conn)
        _refuse_newer(path, found)
        if found == SCHEMA_VERSION:                      # the usual start: no lock
            return StoreSchema(found, None, None)
        return _transaction(conn, lambda: _upgrade(conn, path, now))
    except sqlite3.Error as exc:
        # The low byte is the error; the rest says which kind of it.
        if getattr(exc, "sqlite_errorcode", 0) & 0xFF == sqlite3.SQLITE_BUSY:
            raise StorageError(
                f"{path} was still in use by another program after {LOCK_WAIT_S:.0f} s; "
                "nothing was changed. Try again once it's done") from exc
        raise StorageError(f"could not prepare {path}: {exc}") from exc
    finally:
        conn.close()


def _refuse_newer(path: Path, found: int | None) -> None:
    if found is not None and found > SCHEMA_VERSION:
        raise StorageError(
            f"{path} has schema version {found}, written by a newer Quant Hub; this "
            f"version understands up to {SCHEMA_VERSION}. Update the app, or point it "
            "at another store in settings.toml.")


def _upgrade(conn: sqlite3.Connection, path: Path, now: Callable[[], datetime]) -> StoreSchema:
    """Everything ``prepare_store`` does to a file, holding its write lock.
    Raising undoes all of it (``_transaction``)."""
    # Read again, now that no one else can change it: another program may
    # have upgraded the file while this one waited for the lock.
    found = _version(conn)
    if found is None:
        _record(conn, SCHEMA_VERSION, now(), None)
        return StoreSchema(SCHEMA_VERSION, None, None)
    _refuse_newer(path, found)
    if found == SCHEMA_VERSION:
        _logger.info("another program upgraded the store to schema v%d meanwhile", found)
        return StoreSchema(found, None, None)
    backup = _backup(path, found, now())
    _logger.info("store backed up to %s before migrating schema v%d -> v%d",
                 backup, found, SCHEMA_VERSION)
    for version in range(found, SCHEMA_VERSION):
        try:
            _STEPS[version](conn)
            _record(conn, version + 1, now(), backup)
        except Exception as exc:
            raise StorageError(
                f"migrating {path.name} from schema v{version} to v{version + 1} failed "
                f"({exc}); the file is unchanged at v{found}, and a backup is at "
                f"{backup}") from exc
    return StoreSchema(SCHEMA_VERSION, found, backup)


def file_version(db_path: Path) -> int | None:
    """The version of the file at ``db_path``, read without changing it
    (None for an empty file): what an export records (D121)."""
    conn = sqlite3.connect(f"{Path(db_path).resolve().as_uri()}?mode=ro", uri=True)
    try:
        return _version(conn)
    finally:
        conn.close()


def _version(conn: sqlite3.Connection) -> int | None:
    """The file's version; None for a new (empty) file."""
    tables = {row[0] for row in conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")}
    if not tables:
        return None
    if "schema_migrations" not in tables:
        return 0
    (version,) = conn.execute("SELECT MAX(version) FROM schema_migrations").fetchone()
    return 0 if version is None else int(version)


def _transaction(conn: sqlite3.Connection, work: Callable[[], StoreSchema]) -> StoreSchema:
    """``work`` under the file's write lock, waiting for it if another
    connection has it: all of it is kept, or none."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        result = work()
    except BaseException:
        if conn.in_transaction:        # SQLite ends it itself on some errors (a full disk)
            conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")
    return result


def _record(conn: sqlite3.Connection, version: int, at: datetime, backup: Path | None) -> None:
    conn.execute(_TABLE)
    conn.execute("INSERT INTO schema_migrations (version, applied_at, backup) VALUES (?, ?, ?)",
                 (version, at.isoformat(timespec="seconds"),
                  str(backup) if backup is not None else None))


def _backup(path: Path, version: int, at: datetime) -> Path:
    """A consistent copy of the whole file, named for its version and time.
    It reads through a connection of its own: SQLite won't copy through one
    that holds the write lock, and would wait on itself for good."""
    reader = sqlite3.connect(str(path))
    try:
        return backup_file(reader, path, f"v{version}", at)
    finally:
        reader.close()


def backup_file(conn: sqlite3.Connection, path: Path, label: str, at: datetime) -> Path:
    """A consistent copy of the whole file through ``conn`` (SQLite's backup
    API, safe while it's open), in ``backups/`` beside it, named for
    ``label`` and the time. D36's backups, used by migrations and by any
    destructive action you take (A4's snapshot delete)."""
    folder = path.parent / BACKUP_DIR
    folder.mkdir(exist_ok=True)
    stem = f"{path.stem}.{label}.{at:%Y%m%d-%H%M%S}"
    target = folder / f"{stem}{path.suffix}"
    counter = 1
    while target.exists():
        target = folder / f"{stem}-{counter}{path.suffix}"
        counter += 1
    copy = sqlite3.connect(str(target))
    try:
        conn.backup(copy)
    finally:
        copy.close()
    return target
