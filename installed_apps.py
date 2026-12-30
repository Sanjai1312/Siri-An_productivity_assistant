"""Resolve speech to Windows AppsFolder entries. Never run a spoken command line."""

import ctypes
import os
import re
import subprocess
import time
import unicodedata
import winreg
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

import psutil
import win32api
import win32gui
import win32process

import desktop
import websites
from browser_windows import ALIASES as WINDOW_NAMES
from browser_windows import NUMBERS, ORDINAL, normalize, scan


def key(text):
    text = (
        unicodedata.normalize("NFKC", text)
        .casefold()
        .replace("+", " plus ")
        .replace("&", " and ")
    )
    return re.sub(r"[\W_]+", "", text)


ALIASES = {
    "vscode": "Visual Studio Code",
    "visualstudiocode": "Visual Studio Code",
    "chrome": "Google Chrome",
    "edge": "Microsoft Edge",
    "explorer": "File Explorer",
    "windowsexplorer": "File Explorer",
    "calc": "Calculator",
    "mspaint": "Paint",
    "vlc": "VLC media player",
    "zoom": "Zoom Workplace",
    "cmd": "Command Prompt",
    "powershell": "Windows PowerShell",
    "windowsclock": "Clock",
    "alarmsandclock": "Clock",
    "teams": "Microsoft Teams",
    "operagx": "Opera GX Browser",
    "windowsterminal": "Terminal",
    "chatgptdesktop": "ChatGPT",
    "msword": "Word",
    "msexcel": "Excel",
    "mspowerpoint": "PowerPoint",
    "snippingtool": "Snipping Tool",
    "windowssettings": "Settings",
    "whatsappdesktop": "WhatsApp",
}
RISK = re.compile(
    r"\b(?:uninstall\w*|install\w*|remove|delete|shutdown|restart|disable|enable|reset|cleanup|erase|wipe|repair|format|restore|update|stop|regedit|registry editor|administrator|recovery)\b",
    re.I,
)
FALLBACK = {
    "downloads",
    "settings",
    "paint",
    "notepad",
    "calculator",
    "explorer",
    "vs code",
    "spotify",
    "chrome",
    "edge",
    "whatsapp",
}


@dataclass(frozen=True)
class App:
    name: str
    ident: str


def registered_programs():
    # App Paths includes some programs without Start menu shortcuts. Only
    # accept an existing local executable with the exact registered basename.
    subkey = r"Software\Microsoft\Windows\CurrentVersion\App Paths"
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, subkey) as root:
                for i in range(winreg.QueryInfoKey(root)[0]):
                    try:
                        filename = winreg.EnumKey(root, i)
                        if not filename.lower().endswith(".exe"):
                            continue
                        raw = winreg.QueryValue(root, filename)
                        path = Path(os.path.expandvars(raw.strip('"')))
                        if (
                            not path.is_absolute()
                            or path.drive.startswith("\\")
                            or path.name.casefold() != filename.casefold()
                            or not path.is_file()
                        ):
                            continue
                        if re.search(
                            "helper|server|proxy|setup|update|install|askpass|launcher|handler",
                            filename,
                            re.I,
                        ):
                            continue
                        yield App(path.stem, "path:" + str(path))
                    except (OSError, ValueError):
                        continue
        except OSError:
            continue


def enumerate_apps():
    import win32com.client

    folder = win32com.client.Dispatch("Shell.Application").NameSpace("shell:AppsFolder")
    if folder is None:
        raise RuntimeError("Windows couldn't load the installed app list.")
    result = {}
    for item in folder.Items():
        name, ident = item.Name, item.Path
        if name and ident:
            result.setdefault(ident, (App(name, ident), item))
    known = {key(app.name) for app, _ in result.values()}
    for app in registered_programs():
        k = key(app.name)
        if k not in known and k not in ALIASES:
            result[app.ident] = (app, None)
            known.add(k)
    return result


def lookup(query, entries):
    raw = query.strip().casefold()
    q = key(raw)
    if not q:
        return [], False

    def exact(k):
        return [a for a in entries if key(a.name) == k]

    for candidate in dict.fromkeys(
        [q, key(re.sub(r" (?:desktop )?(?:app|application)$", "", raw))]
    ):
        matches = exact(candidate)
        if matches:
            return matches, True
        if candidate in ALIASES:
            matches = exact(key(ALIASES[candidate]))
            if matches:
                return matches, True
        for prefix in ("microsoft", "windows", "ms"):
            if candidate.startswith(prefix) and len(candidate) > len(prefix):
                matches = exact(candidate[len(prefix) :])
                if matches:
                    return matches, True
    # Inexact speech is only ever a suggestion, even with a single candidate.
    if len(q) < 3:
        return [], False
    suggestions = []
    for a in entries:
        if RISK.search(a.name) or a.ident.startswith("path:"):
            continue
        k = key(a.name)
        score = SequenceMatcher(None, q, k).ratio()
        if q in k:
            score = max(score, 0.85 + 0.14 * len(q) / len(k))
        if score >= 0.78:
            suggestions.append((score, a))
    suggestions.sort(key=lambda x: (-x[0], x[1].name))
    return [a for _, a in suggestions[:6]], False


def package_id(pid):
    """Read the Windows app ID when display names and process names differ."""
    try:
        handle = win32api.OpenProcess(0x1000, False, pid)
        size = ctypes.c_uint(512)
        buf = ctypes.create_unicode_buffer(size.value)
        if (
            ctypes.windll.kernel32.GetApplicationUserModelId(
                ctypes.c_void_p(int(handle)), ctypes.byref(size), buf
            )
            == 0
        ):
            return buf.value.casefold()
    except win32api.error:
        pass
    return ""


def existing_window(app, entry=None):
    names = {key(app.name)}
    for aliases in (ALIASES, WINDOW_NAMES):
        names.update(key(aliases[n]) for n in list(names) if n in aliases)
    names.add(
        {
            "microsoftedge": "edge",
            "googlechrome": "chrome",
            "operagxbrowser": "operagx",
            "mozillafirefox": "firefox",
        }.get(key(app.name), key(app.name))
    )
    target = app.ident.removeprefix("path:")
    if entry is not None:
        try:
            path = entry.ExtendedProperty("System.Link.TargetParsingPath")
            if isinstance(path, str) and path:
                target = path
        except Exception:
            pass
    target = Path(target)
    # Shared launchers host unrelated apps. Their executable alone is ambiguous.
    by_path = (
        target.is_absolute()
        and target.suffix.lower() == ".exe"
        and target.stem.lower()
        not in {
            "explorer",
            "rundll32",
            "cmd",
            "powershell",
            "python",
            "pythonw",
            "javaw",
            "update",
            "launcher",
            "applicationframehost",
        }
    )
    candidates = []
    for window in scan():
        if "!" in app.ident:
            actual = package_id(window.pid)
            if actual and actual == app.ident.casefold():
                return window
            if actual and window.executable != "applicationframehost":
                continue
        if by_path:
            try:
                if Path(psutil.Process(window.pid).exe()) == target:
                    return window
            except (psutil.Error, OSError):
                pass
        if key(window.name) in names or key(window.executable) in names:
            candidates.append(window)
    # EnumWindows gives front-to-back order. Preserve that order for documents.
    return candidates[0] if candidates else None


def reuse(app, entry=None):
    window = existing_window(app, entry)
    if not window:
        return None
    try:
        h = window.hwnd
        if win32process.GetWindowThreadProcessId(h)[
            1
        ] != window.pid or not win32gui.IsWindowVisible(h):
            return "Window changed. Focus unverified. No new window opened."
        if win32gui.IsIconic(h) or win32gui.GetForegroundWindow() != h:
            desktop.focus(h)
        if win32gui.GetForegroundWindow() == h and not win32gui.IsIconic(h):
            return f"{window.name} is in front."
    except Exception:
        pass
    return f"{window.name} is open but focus is unverified. No new window opened."


class Launcher:
    def __init__(self, agent):
        self.agent = agent
        self.cache = {}
        self.updated = 0
        self.clear()

    def clear(self):
        self.pending = []
        self.expires = 0
        self.selected = None

    def reply(self, text):
        choices = self.pending
        active = time.monotonic() < self.expires
        self.clear()
        if not choices or not active:
            return None
        answer = re.sub(
            r"^(?:open )?(?:the )?(?:(?:number|option|app) )?", "", normalize(text)
        )
        answer = re.sub(r" (?:one|app)$", "", answer)
        if answer in NUMBERS or answer in ORDINAL:
            n = (NUMBERS if answer in NUMBERS else ORDINAL).index(answer) + 1
        elif re.fullmatch(r"\d{1,2}", answer):
            n = int(answer)
        else:
            matches = [
                i + 1 for i, a in enumerate(choices) if key(a.name) == key(answer)
            ]
            if len(matches) != 1:
                return None
            n = matches[0]
        if 1 <= n <= len(choices):
            self.selected = choices[n - 1]
            return self.selected.name
        return None

    def refresh(self):
        self.cache = enumerate_apps()
        self.updated = time.monotonic()

    def open(self, name):
        name = name.strip()
        if name.lower() == "downloads" and not self.selected:
            return desktop.open_app(name)
        if name.lower() == "whatsapp" and not self.selected:
            return reuse(App("WhatsApp", desktop.WHATSAPP_ID)) or desktop.open_app(name)
        selected = self.selected
        self.selected = None
        if selected or not self.cache or time.monotonic() - self.updated > 45:
            self.refresh()
        if selected:
            if (
                selected.ident not in self.cache
                or self.cache[selected.ident][0] != selected
            ):
                return "The app list changed. Please ask again."
            app = selected
        else:
            matches, exact = lookup(name, [a for a, _ in self.cache.values()])
            if not exact:
                focused = reuse(App(name, ""))
                if focused:
                    return focused
                if not matches and name.lower() in FALLBACK:
                    return desktop.open_app(name)
                if (
                    self.agent.direct_safe == "open_app"
                    and not {
                        "open_site",
                        "visit",
                        "tabs",
                        "input_control",
                        "desktop",
                    }.intersection(self.agent.c["disabled"] + self.agent.c["confirm"])
                    and (target := websites.label(name.lower()))
                ):
                    switched = self.agent.browser.switch_named(target)
                    if switched:
                        return switched
                    if not matches:
                        return "I couldn't find that app or tab. For a website, say open followed by the full domain."
            if not matches:
                return "I couldn't find that app in Windows. Try its Start menu name."
            if not exact or len(matches) > 1:
                self.pending = matches
                self.expires = time.monotonic() + 60
                return (
                    "Which app should I open? "
                    + ", ".join(f"{i} for {a.name}" for i, a in enumerate(matches, 1))
                    + "."
                )
            app = matches[0]
        if (
            RISK.search(app.name)
            and self.agent.direct_safe == "open_app"
            and "open_app" not in self.agent.c["confirm"]
        ):
            self.agent.approve(
                "This Windows shortcut may change your system. Launch " + app.name + "?"
            )
        self.agent.check()
        focused = reuse(app, self.cache[app.ident][1])
        if focused:
            return focused
        self.agent.check()
        if app.ident.startswith("path:"):
            path = Path(app.ident[5:])
            subprocess.Popen([str(path)], cwd=str(path.parent))
        else:
            self.cache[app.ident][1].InvokeVerb("open")
        for _ in range(35):
            time.sleep(0.12)
            self.agent.check()
            window = existing_window(app, self.cache[app.ident][1])
            if window:
                if window.hwnd != win32gui.GetForegroundWindow() or win32gui.IsIconic(
                    window.hwnd
                ):
                    try:
                        desktop.focus(window.hwnd)
                    except Exception:
                        continue
                return f"Opened {app.name}."
        return f"Windows received the launch request for {app.name}. Window unverified."
