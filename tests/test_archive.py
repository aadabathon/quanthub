"""The export archive's manifest (D121): its JSON, and the checks that keep
a restore inside its target."""

from datetime import datetime

import pytest

from quant_hub.data.archive import (
    ARCHIVE_NAME,
    FORMAT,
    ArchiveError,
    FileEntry,
    LeftOut,
    Manifest,
    TableEntry,
    archive_name,
    check_path,
    from_json,
    to_json,
)

SHA = "ab" * 32
NOW = datetime(2026, 11, 30, 7, 5, 12)


def manifest(**changes) -> Manifest:
    fields = dict(created=NOW, quant_hub="1.1.0", schema=14, home="C:/Users/x/.quant_hub",
                  store="C:/Users/x/.quant_hub/market_data.db",
                  store_file="store/market_data.db",
                  files=(FileEntry("store/market_data.db", 10, SHA),
                         FileEntry("tables/bars.csv", 5, SHA),
                         FileEntry("home/desk/2026-11-27.json", 3, SHA)),
                  tables=(TableEntry("bars", ("instrument_id", "ts", "close"), 2),),
                  left_out=(LeftOut("C:/Users/x/.quant_hub/backups", "older copies",
                                    "--with-backups"),),
                  blanked=("home/settings.toml: [massive] key",))
    fields.update(changes)
    return Manifest(**fields)


def test_a_manifest_reads_back_as_it_was_written():
    m = manifest()
    assert from_json(to_json(m)) == m
    # Sorted, so the same state writes the same text.
    assert to_json(manifest(files=tuple(reversed(m.files)))) == to_json(m)


def test_where_the_settings_and_the_include_folders_went_reads_back_too():
    # D120: Restore reads the store's place from the settings, and moves
    # each include folder aside as a whole.
    files = (*manifest().files, FileEntry("home/settings.toml", 9, SHA))
    m = manifest(files=files, settings="home/settings.toml",
                 includes=("include/Documents/downloads", "include/.claude/memory"))
    back = from_json(to_json(m))
    assert back == m and back.includes == ("include/.claude/memory", "include/Documents/downloads")
    with pytest.raises(ArchiveError, match="isn't in home/"):
        manifest(settings="store/settings.toml")
    with pytest.raises(ArchiveError, match="isn't in include/"):
        manifest(includes=("home/x",))


def test_a_manifest_from_before_restore_reads_with_neither():
    text = to_json(manifest()).replace(' "settings": null,\n', "").replace(
        ' "includes": [],\n', "")
    assert '"settings"' not in text and '"includes"' not in text
    m = from_json(text)
    assert m.settings is None and m.includes == ()


def test_the_name_is_the_time_it_was_made():
    assert archive_name(NOW) == "quanthub-export-20261130-070512"
    assert ARCHIVE_NAME.match("quanthub-export-20261130-070512.zip.partial")
    assert not ARCHIVE_NAME.match("quanthub-exporting-abc")


@pytest.mark.parametrize("path", ["home/desk/x.json", "include/Documents/β notes.md",
                                  "tables/bars.csv"])
def test_a_safe_path_passes(path):
    assert check_path(path) == path


@pytest.mark.parametrize("path", ["", "/etc/passwd", "C:/Windows/x", "home\\x", "home/../x",
                                  "./home/x", "home//x", "home/x/", "home/\x00x", ".."])
def test_a_path_that_could_leave_the_target_is_refused(path):
    with pytest.raises(ArchiveError):
        check_path(path)


def test_an_unsafe_path_in_a_manifest_refuses_the_whole_manifest():
    text = to_json(manifest()).replace("home/desk/2026-11-27.json", "../../evil.txt")
    with pytest.raises(ArchiveError, match="unsafe path"):
        from_json(text)


def test_a_newer_format_is_refused_before_anything_else_is_read():
    text = to_json(manifest()).replace(f'"format": {FORMAT}', f'"format": {FORMAT + 1}')
    with pytest.raises(ArchiveError, match="newer Quant Hub"):
        from_json(text)


@pytest.mark.parametrize("changes, fragment", [
    ({"files": (FileEntry("a", 1, SHA), FileEntry("a", 2, SHA))}, "twice"),
    ({"store_file": "store/other.db"}, "isn't among the files"),
    ({"tables": (TableEntry("quotes", ("x",), 1),)}, "isn't among the files"),
    ({"files": (FileEntry("store/market_data.db", 1, SHA), FileEntry("tables/bars.csv", 1, SHA),
                FileEntry("MANIFEST.json", 1, SHA))}, "can't list itself"),
])
def test_an_inconsistent_manifest_is_refused(changes, fragment):
    with pytest.raises(ArchiveError, match=fragment):
        manifest(**changes)


@pytest.mark.parametrize("entry", [lambda: FileEntry("a", -1, SHA),
                                   lambda: FileEntry("a", 1, "AB" * 32),
                                   lambda: FileEntry("a", True, SHA),
                                   lambda: TableEntry("bars", (), 1),
                                   lambda: TableEntry("a/b", ("x",), 1)])
def test_a_bad_entry_is_refused(entry):
    with pytest.raises(ArchiveError):
        entry()


@pytest.mark.parametrize("text", ["not json", "[]", '{"format": "1"}', '{"format": 1}'])
def test_a_manifest_that_isnt_one_is_refused(text):
    with pytest.raises(ArchiveError):
        from_json(text)
