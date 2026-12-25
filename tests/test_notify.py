"""The Windows notification (AL, D184), with a stand-in for Windows: on,
off, signed out and failed. No test shows one or changes a setting."""

import subprocess
from xml.etree import ElementTree

import pytest

from quant_hub.services.notify import APP_ID, OFF, SCRIPT, Answer, Notifier


class Windows:
    """Says its setting, and "shown" when it's on and given something."""

    def __init__(self, setting="Enabled", error=None):
        self.setting, self.error, self.shown, self.asked = setting, error, [], 0

    def __call__(self, values):
        self.asked += 1
        if self.error is not None:
            raise self.error
        assert values["QUANT_HUB_NOTIFY_APP"] == APP_ID
        xml = values["QUANT_HUB_NOTIFY_XML"]
        if xml and self.setting == "Enabled":
            self.shown.append([t.text for t in ElementTree.fromstring(xml).iter("text")])
            return "Enabled\r\nshown\r\n"
        return f"{self.setting}\r\n"


def test_on_it_shows_the_text_as_given_and_asking_shows_nothing():
    windows = Windows()
    notifier = Notifier(windows, windows=True)
    assert notifier.ask() == Answer(True) and windows.shown == []
    text = "MSFT closes at or below 400 <b>&'\"$(exit)"
    assert notifier.show("Alert met", text) == Answer(True, taken=True)
    assert windows.shown == [["Alert met", text]]


@pytest.mark.parametrize("setting", list(OFF))
def test_off_it_says_why_and_shows_nothing(setting):
    windows = Windows(setting)
    answer = Notifier(windows, windows=True).show("Alert met", "MSFT")
    assert answer == Answer(False, why=OFF[setting]) and windows.shown == []


@pytest.mark.parametrize("error, why", [
    (FileNotFoundError("no PowerShell"), "Windows couldn't be asked: no PowerShell"),
    (subprocess.TimeoutExpired("powershell", 20), "Windows couldn't be asked: it took too long"),
])
def test_a_failure_is_an_answer_never_an_error(error, why):
    assert Notifier(Windows(error=error), windows=True).show("a", "b") == Answer(None, why=why)


def test_accepted_without_being_shown_or_an_unknown_answer_is_said():
    assert Notifier(lambda _v: "Enabled", True).show("a", "b") == Answer(
        True, why="Windows didn't take it")
    assert Notifier(lambda _v: "", True).ask().why.endswith("doesn't know: none")
    assert Notifier(lambda _v: "Paused", True).ask().on is None


def test_off_windows_nothing_is_run():
    windows = Windows()
    assert Notifier(windows, windows=False).show("a", "b").on is None and not windows.asked


def test_the_script_is_fixed_and_passes_as_one_argument():
    assert '"' not in SCRIPT and "Set-" not in SCRIPT and "New-Item" not in SCRIPT
