"""Resolve explicit close requests against open application windows."""

import ctypes
import re
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import psutil
import win32api
import win32con
import win32gui as gui
import win32process

import desktop
import gx

APPS = {
    "opera.exe": "Opera",
    "chrome.exe": "Chrome",
    "msedge.exe": "Edge",
    "firefox.exe": "Firefox",
    "brave.exe": "Brave",
    "vivaldi.exe": "Vivaldi",
    "waterfox.exe": "Waterfox",
    "librewolf.exe": "LibreWolf",
    "zen.exe": "Zen",
    "browser.exe": "Yandex",
    "chromium.exe": "Chromium",
    "arc.exe": "Arc",
    "iexplore.exe": "Internet Explorer",
    "duckduckgo.exe": "DuckDuckGo",
}
NAMES = {name.lower(): name for name in APPS.values()}
NAMES.update(
    {
        "opera gx": "Opera GX",
        "google chrome": "Chrome",
        "microsoft edge": "Edge",
        "mozilla firefox": "Firefox",
    }
)
BROWSERS = set(NAMES.values())
APPLICATIONS = {
    "whatsapp.root.exe": "WhatsApp",
    "whatsapp.exe": "WhatsApp",
    "whatsapp.desktop.exe": "WhatsApp",
    "notepad.exe": "Notepad",
    "charmap.exe": "Character Map",
    "explorer.exe": "File Explorer",
    "code.exe": "Visual Studio Code",
    "winword.exe": "Word",
    "excel.exe": "Excel",
    "powerpnt.exe": "PowerPoint",
    "onenote.exe": "OneNote",
    "olk.exe": "Outlook",
    "outlook.exe": "Outlook",
    "mspaint.exe": "Paint",
    "calc.exe": "Calculator",
    "calculatorapp.exe": "Calculator",
    "systemsettings.exe": "Settings",
    "ms-teams.exe": "Teams",
    "windowsterminal.exe": "Windows Terminal",
    "chatgpt.exe": "ChatGPT",
    "claude.exe": "Claude",
    "spotify.exe": "Spotify",
    "telegram.exe": "Telegram",
    "discord.exe": "Discord",
    "vlc.exe": "VLC",
    "devenv.exe": "Visual Studio",
    "acrord32.exe": "Adobe Acrobat Reader",
    "snippingtool.exe": "Snipping Tool",
}


def key(text):
    return re.sub(r"[\W_]+", "", text.casefold())


ALIASES = {key(n): n for n in APPLICATIONS.values()}
ALIASES.update(
    {
        "whatsappdesktop": "WhatsApp",
        "whatsup": "WhatsApp",
        "wattsapp": "WhatsApp",
        "explorer": "File Explorer",
        "windowsexplorer": "File Explorer",
        "vscode": "Visual Studio Code",
        "terminal": "Windows Terminal",
        "vlcmediaplayer": "VLC",
        "mspaint": "Paint",
        "calc": "Calculator",
        "windowssettings": "Settings",
    }
)
for n in (
    "Teams",
    "Word",
    "Excel",
    "PowerPoint",
    "OneNote",
    "Outlook",
    "Edge",
    "Visual Studio Code",
):
    ALIASES[key("Microsoft " + n)] = n


@lru_cache(maxsize=256)
def product(path):
    try:
        translations = win32api.GetFileVersionInfo(path, r"\VarFileInfo\Translation")
        for lang, cp in translations:
            name = win32api.GetFileVersionInfo(
                path, rf"\StringFileInfo\{lang:04x}{cp:04x}\ProductName"
            )
            if name and name.strip().casefold() not in (
                "electron",
                "microsoft® windows® operating system",
                "microsoft windows",
                "microsoft office",
            ):
                return name.strip()
    except (OSError, win32api.error, TypeError):
        pass
    return Path(path).stem


def cloaked(hwnd):
    state = ctypes.c_uint()
    return ctypes.windll.dwmapi.DwmGetWindowAttribute(
        ctypes.c_void_p(hwnd), 14, ctypes.byref(state), 4
    ) == 0 and bool(state.value)


NUMBERS = "one two three four five six seven eight nine ten".split()
ORDINAL = "first second third fourth fifth sixth seventh eighth ninth tenth".split()


@dataclass(frozen=True)
class Window:
    hwnd: int
    pid: int
    started: float
    name: str
    title: str
    executable: str = ""


def scan():
    found = []
    for h, title in desktop.windows().items():
        try:
            if (
                gui.GetWindow(h, win32con.GW_OWNER)
                or gui.GetWindowLong(h, win32con.GWL_EXSTYLE)
                & win32con.WS_EX_TOOLWINDOW
            ):
                continue
            pid = win32process.GetWindowThreadProcessId(h)[1]
            proc = psutil.Process(pid)
            exe = proc.name().lower()
            cls = gui.GetClassName(h)
            if cls in (
                "Progman",
                "WorkerW",
                "Shell_TrayWnd",
                "Shell_SecondaryTrayWnd",
                "Windows.UI.Core.CoreWindow",
            ) or cloaked(h):
                continue
            if exe == "explorer.exe" and cls not in ("CabinetWClass", "ExploreWClass"):
                continue
            if exe in (
                "textinputhost.exe",
                "shellexperiencehost.exe",
                "startmenuexperiencehost.exe",
                "searchhost.exe",
                "consent.exe",
            ):
                continue
            name = APPS.get(exe)
            if name:
                if exe == "browser.exe" and "yandex" not in proc.exe().lower():
                    continue
                if cls not in (
                    "Chrome_WidgetWin_1",
                    "MozillaWindowClass",
                    "IEFrame",
                    "WinUIDesktopWin32WindowClass",
                ) and exe not in ("arc.exe", "duckduckgo.exe"):
                    continue
                if name == "Opera" and gx.matches(h):
                    name = "Opera GX"
            elif exe == "applicationframehost.exe":
                name = title.rsplit(" - ", 1)[-1].strip()
            else:
                name = APPLICATIONS.get(exe) or product(proc.exe())
            found.append(
                Window(h, pid, proc.create_time(), name, title, Path(exe).stem)
            )
        except (OSError, psutil.Error, gui.error):
            continue
    return found


def normalize(text, *, keep_now=False):
    text = re.sub(r"\s+", " ", text.lower().strip(" .!?,"))
    text = re.sub(
        r"^(?:(?:hey )?(?:siri|nova)[ ,]+|please |(?:can|could|would) you )+", "", text
    )
    text = re.sub(r" please$" if keep_now else r" (?:please|now)$", "", text)
    return re.sub(r"opera[ -]?g[ .-]*x\b", "opera gx", text)


def request(text):
    match = re.fullmatch(
        r"(?:close|quit|exit|shut down) (?:to )?(?:(?:the|my|this) )?(.+)",
        normalize(text),
    )
    if not match:
        return None
    target = match[1].removesuffix(" window")
    if target in ("browser", "web browser", "internet browser"):
        return "browser"
    browser = NAMES.get(target.removesuffix(" browser"))
    if browser:
        return browser
    if (
        normalize(text).startswith("shut down ")
        or target
        in (
            "tab",
            "current tab",
            "this tab",
            "window",
            "current",
            "current app",
            "app",
            "application",
            "all",
            "all windows",
            "everything",
        )
        or re.search(r"\b(?:then|and)\b", target)
    ):
        return None
    if key(target) in ALIASES:
        return ALIASES[key(target)]
    target = re.sub(r" (?:app|application)$", "", target)
    return ALIASES.get(key(target), target) if key(target) else None


def select(text, choices):
    # Handle a direct reply without letting a new request inherit this choice.
    answer = re.sub(
        r"^(?:close )?(?:the )?(?:(?:number|option|window|browser) )?",
        "",
        normalize(text),
    )
    answer = re.sub(r" (?:one|browser|window)$", "", answer)
    if answer.isdecimal() or answer in NUMBERS or answer in ORDINAL:
        n = (
            int(answer)
            if answer.isdecimal()
            else (NUMBERS if answer in NUMBERS else ORDINAL).index(answer) + 1
        )
        return choices[n - 1 : n] if 1 <= n <= len(choices) else []
    if answer in NAMES:
        return [c for c in choices if matches(c, NAMES[answer])]
    return [c for c in choices if normalize(c.title) == answer] or None


def matches(c, name):
    return (
        (name == "browser" and c.name in BROWSERS)
        or key(c.name) == key(name)
        or (bool(c.executable) and key(c.executable) == key(name))
        or (name == "Opera" and c.name == "Opera GX")
    )


class Closer:
    def __init__(self):
        self.clear()

    def clear(self):
        self.pending = []
        self.expires = 0

    def resolve(self, text):
        previous = self.pending
        fresh = time.monotonic() < self.expires
        self.clear()
        if previous and fresh:
            selected = select(text, previous)
            if selected is not None:
                if not selected:
                    return self.question(previous)
                return selected
        name = request(text)
        if name is None:
            return None
        available = scan()
        choices = [w for w in available if matches(w, name)]
        if (
            not choices
            and name not in BROWSERS
            and name != "browser"
            and name not in APPLICATIONS.values()
        ):
            choices = [
                w
                for w in available
                if w.name not in BROWSERS and w.title.casefold() == name.casefold()
            ]
        return choices or "I couldn't find an open " + name + " window."

    def question(self, choices):
        self.pending = choices
        self.expires = time.monotonic() + 60
        if len({w.name for w in choices}) == 1:
            return f"Which {choices[0].name} window should I close? Say a number from 1 to {len(choices)}, or select a window."
        options = ", ".join(f"{i} for {w.name}" for i, w in enumerate(choices, 1))
        kind = "browser " if all(w.name in BROWSERS for w in choices) else ""
        return f"Which {kind}window should I close? Say " + options + "."

    def run(self, agent, selection):
        if isinstance(selection, str):
            return selection
        if len(selection) > 1:
            return self.question(selection)
        chosen = selection[0]
        if "window" in agent.c["confirm"]:
            agent.approve("Close " + chosen.name + " window?\n" + chosen.title)
        agent.check()
        if chosen not in scan():
            return "That window changed. I left all windows open."
        gui.PostMessage(chosen.hwnd, win32con.WM_CLOSE, 0, 0)
        for _ in range(30):
            time.sleep(0.1)
            if not gui.IsWindow(chosen.hwnd) or not gui.IsWindowVisible(chosen.hwnd):
                return f"Closed the {chosen.name} window."
            agent.check()
        return f"Close unverified. Check {chosen.name} for a prompt."
