"""Application configuration: code defaults, overridden by a user settings
file (D34, F1).

``AppConfig`` holds every setting with a safe default. ``load_config``
reads ``~/.quant_hub/settings.toml`` (or the file named by the
``QUANT_HUB_SETTINGS`` environment variable) over those defaults, with
stdlib ``tomllib``. The first run writes a commented template there, so the
file is easy to find and edit. What a user can set (D34):

* ``[store] path``: the SQLite database for acquired data (D17). ``~`` is
  expanded, and a relative path is relative to the settings file.
* ``[ibkr] enabled, host, port, client_id``: Interactive Brokers is one
  optional provider. Turned off, the app registers no IBKR sources and
  hides the connection controls, so it's complete on synthetic data and
  imports.
* ``[sec] identity``: the SEC asks every program that downloads its filings
  to say who is asking, a name and an email (its fair-access policy, W5,
  D47). Every fetch from the SEC needs it: companies' filings and facts,
  insiders, funds' holdings, and the share counts behind market caps.
  Without it, what's stored still shows, and each page that fetches says
  how to set it.
* ``[extensions] enabled``: installed packages that add pages are found at
  startup (``extensions.py``, D86). Turned off, the app runs without them.
* ``[collect] chains``: symbols whose option chain is snapshotted at midday
  and near the close of each trading day, when TWS connects or by the
  scheduled ``python -m quant_hub.chains`` (D63, D195). Empty, nothing is
  collected.
* ``[export] include``: folders an export takes along with the store and
  this file's folder (D121), such as your broker downloads or an agent's
  memory. Each must be under your home folder, so a restore on another
  machine can put it back.
* ``[backup] offsite, recipient, offsite_keep, offsite_months, gpg``: the
  daily run's encrypted copy off the machine (D123). ``offsite`` is a folder
  a cloud drive syncs; ``recipient`` the 40-character fingerprint of the
  OpenPGP key it's encrypted to; ``gpg`` the program, found on the path or
  in Git for Windows when unset.

A bad file never stops the app. Each problem (a syntax error, an unknown
section or key, a wrong type) is reported, and that setting keeps its
default. Scripts and tests pass an ``AppConfig`` directly and never read the
file.
"""

from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

SETTINGS_ENV = "QUANT_HUB_SETTINGS"


def _default_db_path() -> Path:
    """Per-user application data, outside the repository: acquired market
    data is a local asset, not source code."""
    return Path.home() / ".quant_hub" / "market_data.db"


def default_settings_path() -> Path:
    override = os.environ.get(SETTINGS_ENV)
    return Path(override).expanduser() if override else Path.home() / ".quant_hub" / "settings.toml"


@dataclass(frozen=True)
class AppConfig:
    """All tunable application settings, with safe defaults.

    IBKR ports: 7496 is live TWS, 7497 is TWS paper trading, 4001/4002 are
    IB Gateway live/paper. The default is TWS's own live default, **with
    Read-Only API enabled in TWS itself**: safe because this application
    contains no order code (D12) and the account cannot be modified through
    a read-only socket. Paper and Gateway users change it in settings.toml.
    """

    ibkr_enabled: bool = True
    ibkr_host: str = "127.0.0.1"
    ibkr_port: int = 7496
    ibkr_client_id: int = 17

    connect_timeout_s: float = 10.0
    request_timeout_s: float = 30.0
    # Quotes complete on the first usable tick (typically <1s live-verified);
    # this bounds how long an unavailable instrument holds up a refresh.
    quote_timeout_s: float = 5.0

    # SQLite store for acquired historical bars (created on first use).
    db_path: Path = field(default_factory=_default_db_path)

    # The SEC's required User-Agent, "Name email@example.com" (D47).
    sec_identity: str = ""
    fred_key: str = ""                 # [fred] key: FRED's API (HEDGE U2, D69); never logged
    massive_key: str = ""              # [massive] key: daily bars without TWS (D97); never logged

    # Daily copies of the store, taken by the snapshot run (D108); None:
    # backups/daily beside the store.
    backup_folder: Path | None = None
    backup_keep: int = 14
    # The encrypted copy off the machine (D123): None means none is made.
    backup_offsite: Path | None = None
    backup_recipient: str = ""         # the key's fingerprint, 40 hex digits
    backup_offsite_keep: int = 14      # the newest kept,
    backup_offsite_months: int = 24    # and the newest of each of these months
    backup_gpg: Path | None = None     # None: on the path, else Git for Windows'

    # Installed packages that add pages, found at startup (D86).
    extensions_enabled: bool = True

    # Symbols whose chain is snapshotted each trading day (D63, D195).
    collect_chains: tuple[str, ...] = ()

    # Folders an export takes too (D121).
    export_include: tuple[Path, ...] = ()

    default_symbol: str = "SPY"

    # Simulator defaults (annualized decimals; 252 steps = 1 year).
    default_initial_price: float = 100.0
    default_mu: float = 0.08
    default_sigma: float = 0.20
    default_sim_days: int = 252
    default_seed: int = 42
    default_n_paths: int = 500
    default_vol_window: int = 21


TEMPLATE = """\
# Quant Hub settings. Delete a line, or the whole file, to use the default.
# Read at startup; restart the app after editing.

[store]
# The SQLite database for acquired market data. ~ is your home folder; a
# relative path is relative to this file.
path = "~/.quant_hub/market_data.db"

[ibkr]
# Interactive Brokers is optional: set enabled = false if you don't use it,
# and its connection controls and data sources disappear.
enabled = true
host = "127.0.0.1"
# TWS: 7496 live, 7497 paper. IB Gateway: 4001 live, 4002 paper.
# Enable the read-only API in TWS; Quant Hub never places orders.
port = 7496
client_id = 17

[sec]
# The SEC asks programs that download its filings to say who is asking:
# your name and email. Every fetch from the SEC needs it: companies' filings
# and facts, insiders, funds' holdings, and the share counts behind market
# caps. Without it, what's stored still shows.
# identity = "Your Name you@example.com"

[fred]
# FRED's API needs a free key (fredaccount.stlouisfed.org): 32 letters and
# digits. It brings the VIX, the 3-month bill rates, the breakevens, the
# inflation-indexed yields and the dollar index. Keep it out of any repository.
# key = "…"

[massive]
# Massive (formerly Polygon) serves daily bars without TWS, two years back
# on its free plan (massive.com). Keep the key out of any repository.
# key = "…"

[backup]
# The daily snapshot run copies the store here and keeps the newest copies.
# The default, beside the store, survives a bad write but not a dead disk:
# a folder on another disk, or one a cloud drive syncs, survives both.
# folder = "~/.quant_hub/backups/daily"
# keep = 14
# Off the machine, encrypted: each daily run also exports everything, encrypts
# it to an OpenPGP key with gpg, and puts it in a folder a cloud drive syncs.
# The key's secret half stays off this machine; without it no copy opens.
# offsite = "~/OneDrive/QuantHub"
# recipient = "0123456789ABCDEF0123456789ABCDEF01234567"
# offsite_keep = 14      # the newest kept,
# offsite_months = 24    # and the newest of each of the last 24 months
# gpg = "C:/Program Files/Git/usr/bin/gpg.exe"

[extensions]
# Installed packages can add pages to Quant Hub. Set enabled = false to run
# without them.
enabled = true

[collect]
# Option chains snapshotted each trading day, at midday and again near the
# close: when TWS connects, or by python -m quant_hub.chains on a schedule.
# Each has a wide strike band and takes about a minute.
# chains = ["SPX", "SPY"]

[export]
# "Export everything" (the Data page, or python -m quant_hub.export) writes
# one archive of the store and this folder. Folders listed here go in too,
# such as your broker downloads. Each must be under your home folder.
# include = ["~/Documents/broker-downloads"]
"""


def _path(value: Any, base: Path) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("must be a path in quotes")
    path = Path(value).expanduser()
    return path if path.is_absolute() else (base / path).resolve()


def _boolean(value: Any, _base: Path) -> bool:
    if not isinstance(value, bool):
        raise ValueError("must be true or false")
    return value


def _host(value: Any, _base: Path) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("must be a host name in quotes")
    return value.strip()


def _port(value: Any, _base: Path) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 65535:
        raise ValueError("must be a whole number from 1 to 65535")
    return value


def _client_id(value: Any, _base: Path) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError("must be a whole number, 0 or more")
    return value


def _symbols(value: Any, _base: Path) -> tuple[str, ...]:
    if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
        raise ValueError('must be a list of symbols in quotes, e.g. ["SPX", "SPY"]')
    return tuple(dict.fromkeys(v.strip().upper() for v in value))


def _folders(value: Any, base: Path) -> tuple[Path, ...]:
    if not isinstance(value, list):
        raise ValueError('must be a list of folders in quotes, e.g. ["~/Documents/downloads"]')
    return tuple(dict.fromkeys(_path(v, base) for v in value))


def _identity(value: Any, _base: Path) -> str:
    if not isinstance(value, str) or "@" not in value or not value.strip():
        raise ValueError('must be your name and email in quotes, e.g. "Jane Doe jane@example.com"')
    return value.strip()


def _fred_key(value: Any, _base: Path) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9]{32}", value.strip()):
        raise ValueError("must be your FRED API key in quotes: 32 lower-case letters and digits")
    return value.strip()


def _massive_key(value: Any, _base: Path) -> str:
    key = value.strip() if isinstance(value, str) else ""
    if not key or " " in key or len(key) < 16:
        raise ValueError("must be your Massive API key in quotes (from massive.com)")
    return key


def _keep(value: Any, _base: Path) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError("must be a whole number, 1 or more")
    return value


def _months(value: Any, _base: Path) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 1200:
        raise ValueError("must be a whole number of months, 0 to 1200")
    return value


def _fingerprint(value: Any, _base: Path) -> str:
    """gpg prints a fingerprint in groups of four: the spaces are dropped."""
    text = value.replace(" ", "").upper() if isinstance(value, str) else ""
    if not re.fullmatch(r"[0-9A-F]{40}", text):
        raise ValueError("must be the key's fingerprint in quotes: 40 hex digits, from "
                         "gpg --list-keys")
    return text


# [section] key -> (AppConfig field, parser)
_SETTINGS = {
    "store": {"path": ("db_path", _path)},
    "ibkr": {"enabled": ("ibkr_enabled", _boolean), "host": ("ibkr_host", _host),
             "port": ("ibkr_port", _port), "client_id": ("ibkr_client_id", _client_id)},
    "sec": {"identity": ("sec_identity", _identity)},
    "fred": {"key": ("fred_key", _fred_key)},
    "massive": {"key": ("massive_key", _massive_key)},
    "backup": {"folder": ("backup_folder", _path), "keep": ("backup_keep", _keep),
               "offsite": ("backup_offsite", _path),
               "recipient": ("backup_recipient", _fingerprint),
               "offsite_keep": ("backup_offsite_keep", _keep),
               "offsite_months": ("backup_offsite_months", _months),
               "gpg": ("backup_gpg", _path)},
    "extensions": {"enabled": ("extensions_enabled", _boolean)},
    "collect": {"chains": ("collect_chains", _symbols)},
    "export": {"include": ("export_include", _folders)},
}


def load_config(path: Path | None = None) -> tuple[AppConfig, list[str]]:
    """The settings file over the defaults, and every problem found in it.

    A missing file is written from ``TEMPLATE`` (the defaults, commented).
    """
    path = path if path is not None else default_settings_path()
    if not path.exists():
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(TEMPLATE, encoding="utf-8")
        except OSError as exc:
            return AppConfig(), [f"could not write a settings template to {path}: {exc}"]
        return AppConfig(), []
    try:
        with path.open("rb") as file:
            data = tomllib.load(file)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        return AppConfig(), [f"{path}: {exc}; using every default"]

    values: dict[str, Any] = {}
    problems: list[str] = []
    for section, body in data.items():
        keys = _SETTINGS.get(section)
        if keys is None or not isinstance(body, dict):
            problems.append(f"{path.name}: unknown section [{section}], ignored")
            continue
        for key, value in body.items():
            if key not in keys:
                problems.append(f"{path.name}: unknown setting {key!r} in [{section}], ignored")
                continue
            name, parse = keys[key]
            try:
                values[name] = parse(value, path.parent)
            except ValueError as exc:
                problems.append(f"{path.name}: [{section}] {key} {exc}; using the default")
    return replace(AppConfig(), **values), problems


def store_path(text: str, settings_path: Path) -> Path:
    """Where the settings ``text``, read from ``settings_path``, put the
    store: its ``[store] path`` as ``load_config`` reads it, else the
    default. Restore uses it before the file exists (D122)."""
    try:
        store = tomllib.loads(text).get("store")
    except tomllib.TOMLDecodeError:
        return _default_db_path()
    if not isinstance(store, dict) or "path" not in store:
        return _default_db_path()
    try:
        return _path(store["path"], settings_path.parent)
    except ValueError:
        return _default_db_path()
