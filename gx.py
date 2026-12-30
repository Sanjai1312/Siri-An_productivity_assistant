"""Opera GX discovery and normal-profile launches. No profile reads or debugging ports."""

import os
import subprocess
import time
from pathlib import Path
from urllib.parse import urlparse

import psutil
import win32gui
import win32process

import desktop


def executable():
    for base, tail in [
        ("LOCALAPPDATA", "Programs/Opera GX"),
        ("ProgramFiles", "Opera GX"),
        ("ProgramFiles(x86)", "Opera GX"),
    ]:
        if base in os.environ:
            p = Path(os.environ[base]) / tail / "opera.exe"
            if p.is_file():
                return p
    raise FileNotFoundError("Install Opera GX or select msedge in Settings.")


def matches(h):
    try:
        pid = win32process.GetWindowThreadProcessId(h)[1]
        path = Path(psutil.Process(pid).exe())
        return path.name.lower() == "opera.exe" and any(
            x.lower() == "opera gx" for x in path.parts
        )
    except (psutil.Error, OSError):
        return False


def handle():
    for h in desktop.windows():
        if matches(h):
            return h
    raise ValueError("Open Opera GX first")


def open_gx(a, url=""):
    if url:
        u = urlparse(url)
        if (
            u.scheme not in ("https", "http")
            or not u.hostname
            or u.username
            or any(c.isspace() for c in url)
        ):
            raise ValueError("Use an HTTP(S) web address")
        from gx_tabs import reuse

        active = reuse(a, url)
        if active:
            return active
    else:
        try:
            h = handle()
        except ValueError:
            pass
        else:
            desktop.focus(h)
            return "Opera GX focused"
    a.check()
    subprocess.Popen([str(executable())] + ([url] if url else []))
    end = time.monotonic() + 7
    while time.monotonic() < end:
        time.sleep(0.2)
        a.check()
        h = win32gui.GetForegroundWindow()
        if not matches(h):
            continue
        if not url:
            return "Opera GX opened"
        title = win32gui.GetWindowText(h).casefold()
        host = u.hostname.removeprefix("www.").split(".")[0]
        if host in title and host not in ("www", "http", "https"):
            return f"Opera GX · {host} tab visible"
    return "Opera GX launch requested · page unverified"
