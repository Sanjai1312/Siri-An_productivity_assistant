import os
import subprocess
import time
import uuid
from pathlib import Path

import win32api
import win32con as wc
import win32gui as gui
from PIL import ImageChops, ImageGrab

from store import HOME


def windows():
    found = {}

    def add(h, _):
        t = gui.GetWindowText(h)
        if (
            t
            and gui.IsWindowVisible(h)
            and t not in ("Program Manager", "Siri", "Siri Voice")
        ):
            found[h] = t

    gui.EnumWindows(add, None)
    return found


def target(title):
    if title in ("current", ""):
        h = gui.GetForegroundWindow()
        if h in windows():
            return h
    exact = [h for h, t in windows().items() if t.casefold() == title.casefold()]
    if len(exact) == 1:
        return exact[0]
    matches = [h for h, t in windows().items() if title and title.lower() in t.lower()]
    if len(matches) != 1:
        raise ValueError("Specify one unique title from /windows")
    return matches[0]


def listing():
    return "\n".join(windows().values()) or "No visible windows"


WHATSAPP_ID = "5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App"


def whatsapp_window():
    import psutil
    import win32process

    for hwnd, title in windows().items():
        if "whatsapp" not in title.casefold():
            continue
        try:
            pid = win32process.GetWindowThreadProcessId(hwnd)[1]
            if psutil.Process(pid).name().casefold() in (
                "whatsapp.exe",
                "whatsapp.root.exe",
                "whatsapp.desktop.exe",
            ):
                return hwnd
        except (psutil.Error, OSError):
            continue
    return None


def open_whatsapp():
    h = whatsapp_window()
    if not h:
        try:
            os.startfile("shell:AppsFolder\\" + WHATSAPP_ID)
        except OSError:
            raise RuntimeError(
                "WhatsApp Desktop is unavailable. Install it from Microsoft Store or say Open WhatsApp Web."
            ) from None
        for _ in range(60):
            time.sleep(0.2)
            h = whatsapp_window()
            if h:
                break
    if not h:
        return "WhatsApp launch requested, but its window is unverified. Check WhatsApp Desktop."
    if gui.IsIconic(h) or gui.GetForegroundWindow() != h:
        try:
            focus(h)
        except Exception:
            return "WhatsApp window found, focus unverified. Select it on the taskbar."
    return "WhatsApp is open."


def open_app(name):
    n = name.lower().strip()
    if n.replace(" ", "") in ("whatsapp", "whatsappdesktop"):
        return open_whatsapp()
    paths = {
        "calculator": ("calc.exe", "calculator"),
        "notepad": ("notepad.exe", "notepad"),
        "vs code": (
            str(
                Path(os.environ["LOCALAPPDATA"]) / "Programs/Microsoft VS Code/Code.exe"
            ),
            "visual studio code",
        ),
        "paint": ("mspaint.exe", "paint"),
        "explorer": ("explorer.exe", "explorer"),
        "downloads": ("explorer.exe", "downloads"),
        "settings": ("ms-settings:", "settings"),
        "spotify": ("spotify:", "spotify"),
        "edge": ("msedge.exe", "edge"),
        "chrome": ("chrome.exe", "chrome"),
    }
    if n not in paths:
        raise ValueError("Supported apps: " + ", ".join([*paths, "whatsapp"]))
    exe, match = paths[n]
    if n == "downloads":
        os.startfile(str(Path.home() / "Downloads"))
    elif exe.endswith(":") or n in ("edge", "chrome"):
        os.startfile(exe)
    else:
        subprocess.Popen([exe], cwd=os.environ["SystemRoot"])
    for _ in range(35):
        for h, t in windows().items():
            if match in t.lower():
                return "Window present · " + t
        time.sleep(0.2)
    return "Launch requested, window unverified"


def window(action, title):
    if title.casefold() == "opera gx":
        import gx

        choices = [h for h in windows() if gx.matches(h)]
        if not choices:
            return "Opera GX has no open window."
        if len(choices) != 1:
            return (
                "Multiple Opera GX windows are open. Specify the window by its title."
            )
        h = choices[0]
    else:
        h = target(title)
    if action == "close":
        gui.PostMessage(h, wc.WM_CLOSE, 0, 0)
    elif action == "switch":
        gui.ShowWindow(h, wc.SW_RESTORE)
        gui.SetForegroundWindow(h)
    elif action in ("maximize", "minimize"):
        gui.ShowWindow(h, wc.SW_MAXIMIZE if action == "maximize" else wc.SW_MINIMIZE)
    else:
        raise ValueError("Use switch, maximize, minimize or close")
    time.sleep(0.45)
    ok = (
        not gui.IsWindow(h)
        if action == "close"
        else gui.GetForegroundWindow() == h
        if action == "switch"
        else gui.GetWindowPlacement(h)[1] == (3 if action == "maximize" else 2)
    )
    if not ok:
        return "Window state unverified. Check for a prompt."
    return action + " verified"


def shutdown_pc():
    # Never force applications closed. Windows can still ask to save documents.
    exe = Path(win32api.GetSystemDirectory()) / "shutdown.exe"
    result = subprocess.run([str(exe), "/s", "/t", "0"], capture_output=True, timeout=8)
    if result.returncode:
        raise RuntimeError(f"Windows rejected shutdown (code {result.returncode}).")
    return "Shutdown requested. Windows may ask you to save open documents."


def volume(percent):
    from pycaw.pycaw import AudioUtilities

    device = AudioUtilities.GetSpeakers().EndpointVolume
    if percent in ("mute", "unmute"):
        device.SetMute(int(percent == "mute"), None)
    else:
        level = int(percent)
        if not 0 <= level <= 100:
            raise ValueError("Use 0–100")
        device.SetMasterVolumeLevelScalar(level / 100, None)
    actual = round(device.GetMasterVolumeLevelScalar() * 100)
    if percent not in ("mute", "unmute") and abs(actual - level) > 1:
        raise ValueError("Volume mismatch")
    return f"Volume {actual}% · muted {bool(device.GetMute())}"


def system_media(action):
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as Manager,
    )

    s = Manager.request_async().get().get_current_session()
    if not s:
        raise ValueError("No current Windows media session")
    if action == "status":
        return s.get_playback_info().playback_status.name
    method = {
        "play": "play",
        "resume": "play",
        "pause": "pause",
        "stop": "stop",
        "next": "skip_next",
        "previous": "skip_previous",
    }[action]
    if not getattr(s, "try_" + method + "_async")().get():
        raise ValueError("Player rejected transport command")
    time.sleep(0.4)
    state = s.get_playback_info().playback_status.name
    if action in ("next", "previous"):
        return "Track change requested, title unverified"
    expected = {"play": "PLAYING", "pause": "PAUSED", "stop": "STOPPED"}[method]
    if expected != state:
        raise ValueError("Playback state: " + state)
    return "Windows playback " + state.lower()


def media_key(action):
    key = {"next": 176, "previous": 177, "stop": 178, "toggle": 179}[action]
    win32api.keybd_event(key, 0, 0, 0)
    win32api.keybd_event(key, 0, 2, 0)
    return "Media key issued · playback unverified"


def shot():
    p = HOME / (uuid.uuid4().hex + ".png")
    ImageGrab.grab(all_screens=True).save(p)
    return f"{p} · {p.stat().st_size} bytes"


def controls(title):
    from pywinauto import Desktop

    w = Desktop(backend="uia").window(handle=target(title))
    return [
        e
        for e in w.descendants()[:350]
        if e.is_visible()
        and e.element_info.control_type
        in (
            "Button",
            "MenuItem",
            "Edit",
            "Hyperlink",
            "TabItem",
            "ComboBox",
            "CheckBox",
        )
        and e.window_text()
    ]


def inspect_ui(title):
    return (
        "\n".join(
            e.element_info.control_type + " · " + e.window_text()
            for e in controls(title)
        )[:6000]
        or "No named controls"
    )


def focus(h):
    if gui.IsIconic(h):
        gui.ShowWindow(h, wc.SW_RESTORE)
    try:
        gui.SetForegroundWindow(h)
    except Exception:
        from pywinauto import Desktop

        Desktop(backend="uia").window(handle=h).set_focus()
    time.sleep(0.25)
    if gui.GetForegroundWindow() != h:
        raise ValueError("Could not focus target")


def interact(a, title, action, value):
    import pyautogui as keys

    h = target(title)
    focus(h)
    before = ImageGrab.grab(all_screens=True)
    if action == "click":
        items = [
            e for e in controls(title) if e.window_text().casefold() == value.casefold()
        ]
        if len(items) != 1:
            raise ValueError("No unique control. Inspect UI or use visual_click.")
        a.check()
        items[0].click_input()
    elif action == "type":
        if not value.isprintable() or not value.isascii():
            raise ValueError("Printable ASCII only")
        for ch in value:
            a.check()
            if gui.GetForegroundWindow() != h:
                raise ValueError("Focus changed")
            keys.write(ch, _pause=False)
    elif action == "shortcut":
        if value not in (
            "ctrl+s",
            "ctrl+f",
            "ctrl+a",
            "ctrl+c",
            "ctrl+z",
            "ctrl+t",
            "ctrl+w",
            "alt+left",
            "tab",
            "escape",
            "enter",
        ):
            raise ValueError("Shortcut outside allowlist")
        keys.hotkey(*value.split("+"))
    elif action == "scroll":
        x, y, r, b = gui.GetWindowRect(h)
        keys.scroll(max(-15, min(15, int(value))), x=(x + r) // 2, y=(y + b) // 2)
    else:
        raise ValueError("Unsupported action")
    return changed(before)


def changed(before):
    time.sleep(0.65)
    if not ImageChops.difference(before, ImageGrab.grab(all_screens=True)).getbbox():
        raise ValueError("No visible change. Inspect before another action.")
    return "Screen changed · intended effect unverified"


def vision(a, title, question, click=False, expected=""):
    h = target(title)
    focus(h)
    from perception import describe, frame, guarded_click, locate

    img, rect = frame(h)
    if not click:
        return describe(a, img, question)
    hits = locate(img, question)
    if len(hits) != 1:
        raise ValueError("No unique visible text match. Choose the exact label.")
    if expected and locate(img, expected):
        raise ValueError("Expected text already visible. No click made.")
    x, y = hits[0]
    a.approve(f'Click "{question}" in {title} at ({x + rect[0]}, {y + rect[1]})?')
    focus(h)
    guarded_click(a, h, (x, y), img, rect)
    time.sleep(0.65)
    after, _ = frame(h)
    if expected:
        for attempt in range(3):
            a.check()
            if locate(after, expected):
                return "Verified new visible text · " + expected
            if attempt < 2:
                time.sleep(0.45)
                after, _ = frame(h)
        return "Expected text unverified. No click retry."
    if after.size == img.size and not ImageChops.difference(img, after).getbbox():
        raise ValueError("Window unchanged. No retry.")
    return "Target window changed · intended effect unverified"
