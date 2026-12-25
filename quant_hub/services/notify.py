"""A Windows notification, and whether it's on (AL, D184;
``docs/godel-alerts-design.md``, section 6).

The daily run uses it to say an alert is met while the app is closed.

**How.** Windows' own notification, through the PowerShell that ships with
Windows. No dependency, and nothing leaves the machine. Windows shows it as
from "Windows PowerShell": showing "Quant Hub" needs a registry entry,
which nothing here writes.

**It asks first.** Windows accepts a notification with no error even when
notifications are off, so ``show`` reads the setting and sends only when
it's on. ``Answer.on`` is what Windows said, and ``Answer.why`` says in
words what's in the way.

**"Taken" isn't "seen".** ``Answer.taken`` means Windows accepted it. Do
not disturb can still keep it out of sight, and nothing says whether you
read it.

**The text never enters the script.** ``SCRIPT`` is fixed, and the text
goes in through the environment, as escaped XML, so nothing in it can run.

**Your switch** (``wanted``, on the Alerts page) is kept with the app's view
state, where the daily run reads it. It starts on. Windows' own setting is
yours to change: nothing here does.

A call takes about a third of a second and blocks, so in the app it runs on
the task worker. It never raises: a failure is an ``Answer`` too.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape

from quant_hub.storage.state_store import ViewStateStore

#: The name Windows knows its PowerShell by, so it needs no registering.
APP_ID = r"{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe"
TIMEOUT_S = 20.0
STATE_KEY = "notifications"
_APP, _XML = "QUANT_HUB_NOTIFY_APP", "QUANT_HUB_NOTIFY_XML"

#: Prints the setting's name, then "shown" if there was something to show
#: and it was on. Single quotes only, so it passes as one argument.
SCRIPT = f"""
$ErrorActionPreference = 'Stop'
if (-not [Environment]::UserInteractive) {{ 'SignedOut'; exit 0 }}
$null = [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
$null = [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime]
$notifier = [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($env:{_APP})
$setting = $notifier.Setting.ToString()
$setting
if ($env:{_XML} -and $setting -eq 'Enabled') {{
  $xml = New-Object Windows.Data.Xml.Dom.XmlDocument
  $xml.LoadXml($env:{_XML})
  $notifier.Show([Windows.UI.Notifications.ToastNotification]::new($xml))
  'shown'
}}
"""

#: Windows' ``NotificationSetting``, in words; ``SignedOut`` is ours.
OFF = {
    "DisabledForUser": "notifications are off in Windows (Settings, System, Notifications)",
    "DisabledForApplication": "notifications are off in Windows for Windows PowerShell, which "
                              "shows Quant Hub's (Settings, System, Notifications)",
    "DisabledByGroupPolicy": "a policy on this computer turns notifications off",
    "DisabledByManifest": "Windows won't take notifications from Windows PowerShell",
    "SignedOut": "this ran while signed out, where Windows can't show anything",
}


@dataclass(frozen=True)
class Answer:
    """What Windows said. ``on``: whether notifications are on, None when it
    couldn't be asked. ``taken``: whether it accepted one. ``why``: what's
    in the way, "" when nothing is."""

    on: bool | None
    taken: bool = False
    why: str = ""


def toast(title: str, body: str) -> str:
    """The notification as Windows' XML."""
    return ('<toast><visual><binding template="ToastGeneric">'
            f"<text>{escape(title)}</text><text>{escape(body)}</text>"
            "</binding></visual></toast>")


def powershell(values: dict[str, str]) -> str:
    """Run ``SCRIPT`` with ``values`` in its environment; its output."""
    exe = (Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
           / "WindowsPowerShell" / "v1.0" / "powershell.exe")
    done = subprocess.run(
        [str(exe), "-NoProfile", "-NonInteractive", "-Command", SCRIPT],
        env={**os.environ, **values}, capture_output=True, text=True, errors="replace",
        timeout=TIMEOUT_S, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if done.returncode:
        raise OSError(" ".join(done.stderr.split())[:200] or f"exit code {done.returncode}")
    return done.stdout


class Notifier:
    """See module docstring. ``state`` keeps the switch; ``run`` stands in
    for Windows in the tests."""

    def __init__(self, run: Callable[[dict[str, str]], str] = powershell,
                 windows: bool = sys.platform == "win32",
                 state: ViewStateStore | None = None) -> None:
        self._run = run
        self._windows = windows
        self._state = state

    @property
    def wanted(self) -> bool:
        """Your switch: whether the daily run should show one."""
        return self._state is None or bool(self._state.load(STATE_KEY).get("on", True))

    def want(self, on: bool) -> None:
        if self._state is not None:
            self._state.save(STATE_KEY, {"on": on})

    def ask(self) -> Answer:
        """Whether Windows would show one now. It shows nothing."""
        return self._call("")

    def show(self, title: str, body: str) -> Answer:
        """Show one, if notifications are on."""
        return self._call(toast(title, body))

    def _call(self, xml: str) -> Answer:
        if not self._windows:
            return Answer(None, why="this computer doesn't run Windows")
        try:
            said = self._run({_APP: APP_ID, _XML: xml}).split()
        except (OSError, subprocess.SubprocessError) as exc:
            reason = ("it took too long" if isinstance(exc, subprocess.TimeoutExpired)
                      else str(exc))
            return Answer(None, why=f"Windows couldn't be asked: {reason}")
        setting = said[0] if said else ""
        if setting == "Enabled":
            taken = "shown" in said[1:]
            return Answer(True, taken, "" if taken or not xml else "Windows didn't take it")
        if setting in OFF:
            return Answer(False, why=OFF[setting])
        return Answer(None, why=f"Windows gave an answer this doesn't know: {setting or 'none'}")
