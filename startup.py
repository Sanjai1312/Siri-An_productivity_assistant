"""Per-user sign-in shortcut and single-instance signalling for Siri."""

import sys
from pathlib import Path

import win32api
import win32event
import winerror
from win32com.shell import shell, shellcon

BASE = Path(__file__).resolve().parent
DESCRIPTION = "Start Siri in the notification area at sign-in"
INSTANCE = r"Local\NOVA.Desktop.Assistant.v1"


def shortcut_path():
    return Path(shell.SHGetFolderPath(0, shellcon.CSIDL_STARTUP, 0, 0)) / "Siri.lnk"


def configure(enabled):
    from win32com.client import Dispatch

    path = shortcut_path()
    if not enabled and not path.exists():
        return
    ws = Dispatch("WScript.Shell")
    link = ws.CreateShortcut(str(path))
    if path.exists() and link.Description != DESCRIPTION:
        raise RuntimeError("Another Siri shortcut exists. It has been left intact.")
    if not enabled:
        path.unlink()
        return
    exe = Path(sys.executable).with_name("pythonw.exe")
    if not exe.exists():
        raise FileNotFoundError(str(exe))
    link.TargetPath = str(exe)
    link.Arguments = f'"{BASE / "main.py"}" --background'
    link.WorkingDirectory = str(BASE)
    link.Description = DESCRIPTION
    link.Save()
    check = ws.CreateShortcut(str(path))
    if Path(check.TargetPath) != exe or check.Arguments != link.Arguments:
        raise RuntimeError("Startup shortcut verification failed")


def sources():
    """Track loaded app sources and default settings, ignoring test scripts."""
    try:
        paths = [
            p for p in BASE.glob("*.py") if not p.name.startswith(("test_", "check_"))
        ]
        return {p.name: p.stat().st_mtime_ns for p in [*paths, BASE / "settings.json"]}
    except OSError:
        return None


class Session:
    def __init__(self):
        self.show = win32event.CreateEvent(None, False, False, INSTANCE + ".Show")
        self.lock = win32event.CreateMutex(None, False, INSTANCE)
        self.duplicate = win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS

    def request_show(self):
        win32event.SetEvent(self.show)

    def requested(self):
        return win32event.WaitForSingleObject(self.show, 0) == win32event.WAIT_OBJECT_0


if __name__ == "__main__":
    if sys.argv[1:] not in (["enable"], ["disable"], ["status"]):
        raise SystemExit("Use startup.py enable, disable or status")
    if sys.argv[1] != "status":
        configure(sys.argv[1] == "enable")
    print(shortcut_path(), "enabled" if shortcut_path().exists() else "disabled")
