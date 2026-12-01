"""User settings (F1, D34): the file over the defaults, and a bad file never
stops the app."""

from pathlib import Path

import pytest

from quant_hub.config import (
    SETTINGS_ENV,
    TEMPLATE,
    AppConfig,
    default_settings_path,
    load_config,
    store_path,
)


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "settings.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_a_missing_file_is_written_from_the_template_and_means_the_defaults(tmp_path):
    path = tmp_path / "new" / "settings.toml"
    config, problems = load_config(path)
    assert config == AppConfig() and problems == []
    assert path.read_text(encoding="utf-8") == TEMPLATE
    # The template is itself a valid file of the defaults.
    assert load_config(path) == (AppConfig(), [])


def test_settings_override_the_defaults(tmp_path):
    path = write(tmp_path, """
[store]
path = "data/store.db"

[ibkr]
enabled = false
host = "10.0.0.5"
port = 7497
client_id = 3
""")
    config, problems = load_config(path)
    assert problems == []
    assert config.db_path == (tmp_path / "data" / "store.db").resolve()   # relative to the file
    assert (config.ibkr_enabled, config.ibkr_host, config.ibkr_port, config.ibkr_client_id) == (
        False, "10.0.0.5", 7497, 3)
    assert config.quote_timeout_s == AppConfig().quote_timeout_s           # untouched defaults


def test_the_fred_key(tmp_path):
    key = "0123456789abcdef0123456789abcdef"
    config, problems = load_config(write(tmp_path, f'[fred]\nkey = " {key} "\n'))
    assert problems == [] and config.fred_key == key
    config, problems = load_config(write(tmp_path, '[fred]\nkey = "ABC"\n'))
    assert config.fred_key == "" and "key must be your FRED API key" in problems[0]


def test_the_sec_identity(tmp_path):
    config, problems = load_config(write(tmp_path, '[sec]\nidentity = " Jane Doe jane@example.com "\n'))
    assert problems == [] and config.sec_identity == "Jane Doe jane@example.com"
    config, problems = load_config(write(tmp_path, '[sec]\nidentity = "Jane Doe"\n'))
    assert config.sec_identity == "" and "identity must be your name and email" in problems[0]


def test_extensions_are_on_unless_turned_off(tmp_path):
    config, problems = load_config(write(tmp_path, ""))
    assert problems == [] and config.extensions_enabled
    config, problems = load_config(write(tmp_path, "[extensions]\nenabled = false\n"))
    assert problems == [] and not config.extensions_enabled
    config, problems = load_config(write(tmp_path, '[extensions]\nenabled = "no"\n'))
    assert config.extensions_enabled and "must be true or false" in problems[0]


def test_home_is_expanded_in_the_store_path(tmp_path):
    config, _ = load_config(write(tmp_path, '[store]\npath = "~/qh/x.db"\n'))
    assert config.db_path == Path.home() / "qh" / "x.db"


@pytest.mark.parametrize("text, fragment", [
    ('[ibkr]\nport = "7496"\n', "port must be a whole number"),
    ("[ibkr]\nport = 70000\n", "port must be a whole number"),
    ("[ibkr]\nport = true\n", "port must be a whole number"),
    ('[ibkr]\nenabled = "yes"\n', "enabled must be true or false"),
    ("[ibkr]\nclient_id = -1\n", "client_id must be a whole number"),
    ('[ibkr]\nhost = ""\n', "host must be a host name"),
    ("[store]\npath = 5\n", "path must be a path"),
    ("[ibkr]\nprot = 7497\n", "unknown setting 'prot'"),
    ("[brokers]\nport = 7497\n", "unknown section [brokers]"),
])
def test_each_problem_is_reported_and_keeps_the_default(tmp_path, text, fragment):
    config, problems = load_config(write(tmp_path, text))
    assert config == AppConfig()
    assert len(problems) == 1 and fragment in problems[0]


def test_good_settings_survive_a_bad_neighbour(tmp_path):
    config, problems = load_config(write(tmp_path, "[ibkr]\nport = 7497\nclient_id = -2\n"))
    assert config.ibkr_port == 7497 and config.ibkr_client_id == AppConfig().ibkr_client_id
    assert len(problems) == 1


def test_a_file_that_isnt_toml_means_every_default(tmp_path):
    config, problems = load_config(write(tmp_path, "[ibkr\nport = \n"))
    assert config == AppConfig()
    assert len(problems) == 1 and "using every default" in problems[0]


def test_the_environment_can_name_another_file(tmp_path, monkeypatch):
    monkeypatch.setenv(SETTINGS_ENV, str(tmp_path / "paper.toml"))
    assert default_settings_path() == tmp_path / "paper.toml"
    monkeypatch.delenv(SETTINGS_ENV)
    assert default_settings_path() == Path.home() / ".quant_hub" / "settings.toml"


def test_the_chain_watchlist_is_a_list_of_symbols(tmp_path):
    config, problems = load_config(write(tmp_path, '[collect]\nchains = ["spx", " SPY ", "spx"]\n'))
    assert config.collect_chains == ("SPX", "SPY") and problems == []
    config, problems = load_config(write(tmp_path, '[collect]\nchains = "SPX"\n'))
    assert config.collect_chains == () and "list of symbols" in problems[0]


def test_the_export_takes_a_list_of_folders(tmp_path):
    # D121: ~ is the home folder, a relative path is relative to the file.
    config, problems = load_config(write(tmp_path, '[export]\ninclude = ["~/downloads", '
                                                   '"notes", "notes"]\n'))
    assert config.export_include == (Path.home() / "downloads", (tmp_path / "notes").resolve())
    assert problems == []
    config, problems = load_config(write(tmp_path, '[export]\ninclude = "~/downloads"\n'))
    assert config.export_include == () and "list of folders" in problems[0]


def test_the_copy_off_the_machine_is_set_in_backup(tmp_path):
    # D123: the fingerprint as gpg prints it, in groups of four, is fine.
    fingerprint = "0123 4567 89ab CDEF 0123  4567 89AB CDEF 0123 4567"
    config, problems = load_config(write(tmp_path, (
        '[backup]\noffsite = "~/OneDrive/QuantHub"\n'
        f'recipient = "{fingerprint}"\noffsite_keep = 7\noffsite_months = 0\n'
        'gpg = "C:/Program Files/Git/usr/bin/gpg.exe"\n')))
    assert problems == []
    assert config.backup_offsite == Path.home() / "OneDrive" / "QuantHub"
    assert config.backup_recipient == "0123456789ABCDEF0123456789ABCDEF01234567"
    assert (config.backup_offsite_keep, config.backup_offsite_months) == (7, 0)
    assert config.backup_gpg == Path("C:/Program Files/Git/usr/bin/gpg.exe")
    config, problems = load_config(write(tmp_path, '[backup]\nrecipient = "Quant Hub backup"\n'))
    assert config.backup_recipient == "" and "40 hex digits" in problems[0]
    assert AppConfig().backup_offsite is None                  # off until it's set up


@pytest.mark.parametrize("text, expected", [
    ('[store]\npath = "data/m.db"\n', lambda t: (t / "data" / "m.db").resolve()),
    ('[store]\npath = "~/m.db"\n', lambda t: Path.home() / "m.db"),
    ("[ibkr]\nport = 7497\n", lambda t: AppConfig().db_path),
    ("[store]\npath = 3\n", lambda t: AppConfig().db_path),
    ("[store\n", lambda t: AppConfig().db_path),
])
def test_where_a_settings_text_puts_the_store_is_where_load_config_reads_it(tmp_path, text,
                                                                           expected):
    # D122: Restore asks before the file exists; the answer must be the app's.
    settings = tmp_path / "settings.toml"
    assert store_path(text, settings) == expected(tmp_path)
    settings.write_text(text, encoding="utf-8")
    assert load_config(settings)[0].db_path == expected(tmp_path)
