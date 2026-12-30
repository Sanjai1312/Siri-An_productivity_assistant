"""Physical Windows input with explicit target binding and interruptible gestures."""

import ctypes
import os
import re
import time
from ctypes import wintypes as wt

import psutil
import win32api
import win32gui as gui
import win32process

import desktop
import gx
import input_policy

SHORTCUTS = {
    "switch windows": "alt+tab",
    "switch apps": "alt+tab",
    "show desktop": "win+d",
    "new window": "ctrl+n",
    "new document": "ctrl+n",
    "save as": "ctrl+shift+s",
    "print": "ctrl+p",
    "new tab": "ctrl+t",
    "open new tab": "ctrl+t",
    "open a new tab": "ctrl+t",
    "close tab": "ctrl+w",
    "close this tab": "ctrl+w",
    "close the current tab": "ctrl+w",
    "next tab": "ctrl+tab",
    "previous tab": "ctrl+shift+tab",
    "reopen closed tab": "ctrl+shift+t",
    "address bar": "ctrl+l",
    "focus address bar": "ctrl+l",
    "go back": "alt+left",
    "go forward": "alt+right",
    "refresh": "ctrl+r",
    "reload": "ctrl+r",
    "select all": "ctrl+a",
    "copy": "ctrl+c",
    "paste": "ctrl+v",
    "cut": "ctrl+x",
    "undo": "ctrl+z",
    "redo": "ctrl+y",
    "save": "ctrl+s",
    "find on page": "ctrl+f",
    "zoom in": "ctrl+=",
    "zoom out": "ctrl+-",
    "reset zoom": "ctrl+0",
    "full screen": "f11",
    "play or pause": "space",
    "page down": "pagedown",
    "page up": "pageup",
}
KEYS = (
    set(SHORTCUTS.values())
    | {
        "enter",
        "esc",
        "tab",
        "shift+tab",
        "space",
        "backspace",
        "delete",
        "left",
        "right",
        "up",
        "down",
        "home",
        "end",
        "ctrl+home",
        "ctrl+end",
        "ctrl+shift+s",
        "f5",
        "ctrl+p",
        "ctrl+n",
        "ctrl+backspace",
        "ctrl+left",
        "ctrl+right",
        "shift+enter",
    }
    | {f"ctrl+{n}" for n in range(1, 10)}
    | set("abcdefghijklmnopqrstuvwxyz0123456789")
    | {f"f{n}" for n in range(1, 13)}
    | {
        "ctrl+o",
        "ctrl+b",
        "ctrl+i",
        "ctrl+u",
        "ctrl+h",
        "ctrl+g",
        "ctrl+shift+n",
        "ctrl+shift+z",
        "shift+left",
        "shift+right",
        "shift+up",
        "shift+down",
        "shift+home",
        "shift+end",
        "alt+f4",
        "win+left",
        "win+right",
        "win+up",
        "win+down",
        "win+i",
        "win+e",
        "win+d",
        "ctrl+shift+left",
        "ctrl+shift+right",
    }
)


def parse(text):
    t = re.sub(
        r"^(?:(?:hey[ ,]+)?(?:siri|nova)[ ,]+|please )+", "", text.strip(), flags=re.I
    )
    dest = "current"
    prefix = re.match(r"^(?:in|on) (?:my )?opera(?:[ -]?g[ .-]*x)?[,: ]+\s*", t, re.I)
    if prefix:
        dest = "gx"
        t = t[prefix.end() :]
    else:
        # Resolve an explicit application or window name before parsing dictation.
        named = re.match(
            r"^(?:in|on|using) (?:the )?(.{1,100}?)(?:[,:]\s*|\s+)(?=(?:type|write|dictate|click|right[ -]click|double[ -]click|left[ -]click|press|hit|scroll|drag|move|select all|copy|paste|cut|undo|redo|save|new tab|next tab|previous tab|close tab|refresh|page up|page down)\b)",
            t,
            re.I,
        )
        if named:
            dest = named[1].strip().casefold()
            if dest in ("this app", "current window", "active window", "current app"):
                dest = "current"
            t = t[named.end() :]
    m = re.fullmatch(r"(?:type|write|dictate)(?: the text)?\s+(.+)", t, re.I | re.S)
    if m:
        payload = m[1]
        if dest in ("current", "gx"):
            targeted = re.fullmatch(
                r"(.+?)\s+(?:in|into|inside)\s+(?:the |my )?(chat[ -]?g[ .-]*p[ .-]*t|chatability|chat[ -]?g[ .-]*b[ .-]*t)(?:'s)?\s+(?:text[ -]?box|message box|prompt(?: box)?|input field)[.!? ]*",
                payload,
                re.I,
            )
            if targeted:
                return [
                    "input_control",
                    "type",
                    targeted[1],
                    "chatgpt_prompt"
                    if targeted[2].lower() != "chatability"
                    else "confirm_chatgpt_prompt",
                ]
        return ["input_control", "type", payload, dest]
    k = t.casefold().strip(".!? ")
    if re.fullmatch(
        r"(?:(?:can|could|would) you )?(?:please )?(?:open|launch|start|switch to)(?: up)?"
        r" (?:the |my )?(?:opera|oprah|opra)(?:[ -]?g[ .-]*x)?(?: browser)?(?: please)?",
        k,
    ):
        return ["opera"]
    if k in (
        "click skip ad",
        "click the skip ad button",
        "skip ad",
        "skip ads",
        "skip add",
        "click skip add",
    ):
        return ["skip_ad"]
    if k in SHORTCUTS:
        return ["input_control", "key", SHORTCUTS[k], dest]
    m = re.fullmatch(r"(?:hit|press the|press)\s+(.+?)(?: key)?", k)
    if m:
        key = (
            m[1]
            .replace("control", "ctrl")
            .replace("windows", "win")
            .replace("spacebar", "space")
            .replace("escape", "esc")
            .replace("space bar", "space")
            .replace("arrow ", "")
            .replace(" arrow", "")
            .replace("page down", "pagedown")
            .replace("page up", "pageup")
            .replace("return", "enter")
        )
        key = re.sub(r"\bf (\d{1,2})\b", r"f\1", key)
        key = re.sub(r"\s*(?:\+|\bplus\b)\s*|\s+", "+", key)
        return ["input_control", "key", key, dest]
    m = re.fullmatch(r"scroll (up|down)(?: (\d+)(?: (?:steps|lines|times))?)?", k)
    if m:
        return [
            "input_control",
            "scroll",
            str(int(m[2] or "4") * (1 if m[1] == "up" else -1)),
            dest,
        ]
    m = re.fullmatch(
        r"(?:move|drag)(?: the| my)?(?: mouse| cursor| pointer)?(?: to)?\s+(-?\d+)[ ,]+(-?\d+)",
        k,
    )
    if m:
        return [
            "input_control",
            "drag" if k.startswith("drag") else "move",
            m[1] + "," + m[2],
            dest,
        ]
    m = re.fullmatch(
        r"move(?: the| my)?(?: mouse| cursor| pointer)? (left|right|up|down)(?: (?:by )?(\d+)(?: pixels?)?)?",
        k,
    )
    if not m:
        n = re.fullmatch(
            r"move(?: the| my)?(?: mouse| cursor| pointer)? (\d+)(?: pixels?)? (left|right|up|down)",
            k,
        )
        if n:
            return ["input_control", "relative", n[2] + "," + n[1], dest]
    else:
        return ["input_control", "relative", m[1] + "," + (m[2] or "100"), dest]
    m = re.fullmatch(r"(?:(left|right|double)[ -])?click(?: (?:on )?(?:the )?(.+))?", k)
    if m:
        label = m[2] or ""
        if label in (
            "here",
            "there",
            "at cursor",
            "at the cursor",
            "mouse",
            "where the cursor is",
        ):
            label = ""
        return ["input_control", m[1] or "left", label, dest]


def external(h):
    if not h or not gui.IsWindow(h) or not gui.IsWindowVisible(h):
        return None
    try:
        pid = win32process.GetWindowThreadProcessId(h)[1]
        if pid != os.getpid():
            return h, pid
    except Exception:
        return None


def remember_foreground(previous=None):
    h = gui.GetForegroundWindow()
    if not h:
        return previous
    return external(h) or previous


def target(dest, key="", previous=None):
    if dest in ("gx", "chatgpt_prompt", "confirm_chatgpt_prompt"):
        return gx.handle()
    if dest != "current":
        aliases = {
            "vs code": "visual studio code",
            "vscode": "visual studio code",
            "note pad": "notepad",
            "windows calculator": "calculator",
            "google chrome": "chrome",
            "microsoft edge": "edge",
        }
        title = aliases.get(dest.casefold(), dest)
        if title.casefold() in ("file explorer", "explorer"):
            found = [
                h for h in desktop.windows() if gui.GetClassName(h) == "CabinetWClass"
            ]
            if len(found) != 1:
                raise ValueError(
                    "Specify one open Explorer window by its folder title."
                )
            return found[0]
        return desktop.target(title)
    active = external(gui.GetForegroundWindow())
    if active:
        return active[0]
    if previous and external(previous[0]) == previous and not gui.IsIconic(previous[0]):
        return previous[0]
    raise ValueError(
        "No active target. Focus an app or name it, for example 'In Notepad, type hello'."
    )


def point_target(point):
    hit = gui.WindowFromPoint(point)
    h = gui.GetAncestor(hit, 2) if hit else None
    if not external(h):
        raise ValueError("Point at another app or desktop item and use voice.")
    return h


def key_text(a, h, text):
    # Unicode packet events preserve case and punctuation, without using the clipboard.
    class Keyboard(ctypes.Structure):
        _fields_ = [
            ("vk", wt.WORD),
            ("scan", wt.WORD),
            ("flags", wt.DWORD),
            ("time", wt.DWORD),
            ("extra", ctypes.c_size_t),
        ]

    class Event(ctypes.Structure):
        _fields_ = [("kind", wt.DWORD), ("key", Keyboard), ("pad", ctypes.c_byte * 8)]

    for char in text:
        check(a, h)
        raw = char.encode("utf-16-le")
        events = []
        for i in range(0, len(raw), 2):
            code = int.from_bytes(raw[i : i + 2], "little")
            events.extend(Event(1, Keyboard(0, code, f, 0, 0)) for f in (4, 6))
        count = len(events)
        if (
            ctypes.windll.user32.SendInput(
                count, (Event * count)(*events), ctypes.sizeof(Event)
            )
            != count
        ):
            raise RuntimeError(
                "Windows declined input. Check the target before retrying."
            )
        time.sleep(0.009)


def check(a, h):
    a.check()
    if gui.GetForegroundWindow() != h:
        raise ValueError("Focus changed. Input stopped.")


def over(h, point):
    w = gui.WindowFromPoint(point)
    return bool(w and gui.GetAncestor(w, 2) == h)


def chatgpt_editor(h):
    from urllib.parse import urlparse

    from pywinauto import Desktop

    window = Desktop(backend="uia").window(handle=h)
    editors = []
    for doc in window.descendants(control_type="Document"):
        try:
            url = urlparse(doc.iface_value.CurrentValue)
        except Exception:
            continue
        if (
            url.scheme != "https"
            or url.hostname != "chatgpt.com"
            or not doc.is_visible()
        ):
            continue
        for editor in doc.descendants(control_type="Edit"):
            if (
                editor.element_info.automation_id == "prompt-textarea"
                and editor.is_visible()
                and editor.is_enabled()
            ):
                editors.append(editor)
    if len(editors) != 1:
        raise ValueError(
            "Open the ChatGPT tab in Opera GX and make its message box visible. Nothing typed."
        )
    return editors[0]


def operate(a, action, value="", dest="current"):
    import pyautogui as keys

    if action not in (
        "move",
        "relative",
        "drag",
        "scroll",
        "key",
        "type",
        "left",
        "right",
        "double",
    ):
        raise ValueError("Unknown input action")
    if action == "key" and value not in KEYS:
        raise ValueError(
            "Unsupported shortcut. Try Ctrl L, Ctrl T, Tab, Enter or Escape."
        )
    if action == "type" and (not value or len(value) > 2500 or not value.isprintable()):
        raise ValueError("Type up to 2500 printable characters. Send Enter separately.")
    start = win32api.GetCursorPos()
    a.check()
    if action in ("move", "relative"):
        d, n = value.split(",")
        if action == "relative":
            dx, dy = {"left": (-1, 0), "right": (1, 0), "up": (0, -1), "down": (0, 1)}[
                d
            ]
            pos = start[0] + dx * int(n), start[1] + dy * int(n)
        else:
            pos = int(d), int(n)
        if not win32api.MonitorFromPoint(pos, 0):
            raise ValueError("Outside connected screens")
        if not a.explicit_input or {"input_control", "desktop"}.intersection(
            a.c["confirm"]
        ):
            a.approve("Move pointer to " + str(pos))
        a.check()
        win32api.SetCursorPos(pos)
        if win32api.GetCursorPos() != pos:
            raise ValueError("Pointer position mismatch")
        return f"Cursor at {pos}"
    coordinate = (
        re.fullmatch(r"(?:at )?(-?\d+)[ ,]+(-?\d+)", value)
        if action in ("left", "right", "double")
        else None
    )
    pointer_action = dest == "current" and (
        action == "drag"
        or (action in ("left", "right", "double") and (not value or coordinate))
    )
    if pointer_action:
        point = tuple(map(int, coordinate.groups())) if coordinate else start
        h = point_target(point)
    else:
        h = target(dest, previous=getattr(a, "previous_window", None))
    title = gui.GetWindowText(h)
    pid = win32process.GetWindowThreadProcessId(h)[1]
    exe = psutil.Process(pid).name().casefold()
    if exe in (
        "windowsterminal.exe",
        "cmd.exe",
        "powershell.exe",
        "pwsh.exe",
        "conhost.exe",
        "regedit.exe",
        "consent.exe",
    ) or gui.GetClassName(h) in ("ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS"):
        raise PermissionError("This target does not accept automated input.")
    if (
        not pointer_action
        and gui.GetClassName(h) in ("Progman", "WorkerW", "Shell_TrayWnd")
        and action == "type"
    ):
        raise ValueError("Select a text field or name the destination app.")

    def authorize(*, role="", label="", editable=False):
        why = input_policy.reason(
            action,
            value,
            exe=exe,
            title=title,
            role=role,
            label=label,
            editable=editable,
        )
        if action in ("left", "double") and input_policy.RISK_LABEL.search(value):
            why = "The requested control may commit a change."
        if {"input_control", "desktop"}.intersection(a.c["confirm"]):
            why = "Your settings require confirmation."
        elif not a.explicit_input:
            why = why or "This action was selected by a model or saved workflow."
        if why:
            detail = value or str(start)
            if action == "type" and input_policy.SENSITIVE.search(value):
                detail = "[sensitive text]"
            target_label = (
                f" · {label}" if action in ("left", "double", "right") and label else ""
            )
            a.approve(
                f"{why}\n{action} {detail} in {title or gui.GetClassName(h)} ({exe}){target_label}"
            )
        a.check()
        if (
            not gui.IsWindow(h)
            or gui.GetWindowText(h) != title
            or win32process.GetWindowThreadProcessId(h)[1] != pid
        ):
            raise ValueError("Target changed. No input sent.")
        if gui.GetForegroundWindow() != h and (not pointer_action or action == "drag"):
            if not why:
                raise ValueError("Focus changed. No input sent.")
            desktop.focus(h)
        return bool(why)

    if not pointer_action or action == "drag":
        if gui.GetForegroundWindow() != h:
            desktop.focus(h)
        check(a, h)
    if action in ("scroll", "drag"):
        authorize()
    if action == "key":
        from pywinauto.uia_defines import IUIA

        field = IUIA().iuia.GetFocusedElement()
        editable = bool(
            field
            and field.CurrentControlType in (50004, 50030)
            and not field.CurrentIsPassword
        )
        authorize(editable=editable)
        check(a, h)
        keys.hotkey(*value.split("+"), interval=0.03)
        return f"Pressed {value} · effect unverified"
    if action == "type":
        from pywinauto.uia_defines import IUIA

        # A newly opened app can expose its window before the editor has focus.
        ui = IUIA().iuia
        prompt = None
        if dest in ("chatgpt_prompt", "confirm_chatgpt_prompt"):
            if dest == "confirm_chatgpt_prompt":
                a.approve(
                    "I heard 'chatability'. Type the dictated text into ChatGPT in Opera GX without sending it?"
                )
                desktop.focus(h)
                check(a, h)
            try:
                prompt = chatgpt_editor(h)
            except ValueError:
                from composer import type_empty

                return type_empty(a, h, value, authorize)
            prompt.set_focus()
        end = time.monotonic() + 3
        while True:
            check(a, h)
            field = ui.GetFocusedElement()
            if field and field.CurrentIsPassword:
                raise PermissionError("Password field. Type manually.")
            if (
                field
                and field.CurrentHasKeyboardFocus
                and (
                    field.CurrentControlType in (50004, 50030, 50003)
                    or field.GetCurrentPropertyValue(30043)
                )
            ):
                break
            if time.monotonic() >= end:
                raise ValueError("Focus a text field, then ask me to type again.")
            time.sleep(0.1)
        if gui.GetWindowText(h) != title:
            raise ValueError("Active document changed before typing.")
        label = field.CurrentName or "" if field.CurrentControlType == 50004 else ""
        if authorize(label=label, editable=True):
            current = ui.GetFocusedElement()
            if (
                not current
                or current.CurrentIsPassword
                or not ui.CompareElements(field, current)
            ):
                raise ValueError("Focused field changed. Dictation cancelled.")
        if prompt is not None:
            confirmed = chatgpt_editor(h)
            if not ui.CompareElements(
                prompt.element_info.element, confirmed.element_info.element
            ) or not ui.CompareElements(
                confirmed.element_info.element, ui.GetFocusedElement()
            ):
                raise ValueError(
                    "ChatGPT message box could not be verified. Nothing typed."
                )
        key_text(a, h, value)
        time.sleep(0.18)
        try:
            from pywinauto.controls.uiawrapper import UIAWrapper
            from pywinauto.uia_element_info import UIAElementInfo

            if value in UIAWrapper(UIAElementInfo(field)).iface_value.CurrentValue:
                return "Text verified in focused field."
        except Exception:
            pass
        return "Text entered · effect unverified"
    if action == "scroll":
        amount = int(value)
        if not 1 <= abs(amount) <= 20:
            raise ValueError("Use 1 to 20 scroll steps.")
        if not over(h, start):
            l, t, r, b = gui.GetWindowRect(h)
            start = ((l + r) // 2, (t + b) // 2)
        if not over(h, start):
            raise ValueError("Window obstructed")
        win32api.SetCursorPos(start)
        check(a, h)
        win32api.mouse_event(0x800, 0, 0, amount * 120, 0)
        return "Wheel input sent · effect unverified"
    if action == "drag":
        end = tuple(map(int, value.split(",")))
        if not over(h, start) or not over(h, end):
            raise ValueError("Drag within a single visible window")
        win32api.SetCursorPos(start)
        check(a, h)
        keys.mouseDown()
        try:
            for i in range(1, 21):
                check(a, h)
                pt = tuple(round(x + (y - x) * i / 20) for x, y in zip(start, end))
                if not over(h, pt):
                    raise ValueError("Drag path obscured")
                win32api.SetCursorPos(pt)
                time.sleep(0.018)
        finally:
            win32api.mouse_event(4, 0, 0, 0, 0)
        return "Drag completed · effect unverified"
    point = start
    if value:
        m = re.fullmatch(r"(?:at )?(-?\d+)[ ,]+(-?\d+)", value)
        if m:
            point = int(m[1]), int(m[2])
        else:
            from pywinauto import Desktop

            matches = [
                e
                for e in Desktop(backend="uia").window(handle=h).descendants()[:800]
                if e.is_visible()
                and e.is_enabled()
                and e.element_info.control_type
                in (
                    "Button",
                    "MenuItem",
                    "Hyperlink",
                    "TabItem",
                    "CheckBox",
                    "Edit",
                    "ComboBox",
                    "ListItem",
                )
                and e.window_text().strip().casefold() == value.casefold()
            ]
            if len(matches) != 1:
                raise ValueError(
                    "No unique enabled control. Give its exact label or point and say click here."
                )
            p = matches[0].rectangle().mid_point()
            point = p.x, p.y
    if not pointer_action:
        check(a, h)
    else:
        a.check()
    if pointer_action and not over(h, point):
        obstruction = gui.WindowFromPoint(point)
        if (
            obstruction
            and win32process.GetWindowThreadProcessId(obstruction)[1] == os.getpid()
            and gui.GetClassName(h) not in ("Progman", "WorkerW", "Shell_TrayWnd")
        ):
            desktop.focus(h)
    if not over(h, point):
        raise ValueError("Cursor target is outside the approved window")
    role, label = input_policy.hit_test(point)
    if authorize(role=role, label=label):
        if not over(h, point) and gui.GetClassName(h) not in (
            "Progman",
            "WorkerW",
            "Shell_TrayWnd",
        ):
            desktop.focus(h)
        if not over(h, point) or input_policy.hit_test(point) != (role, label):
            raise ValueError("Control changed during approval. No click sent.")
    if not over(h, point):
        raise ValueError("Pointer target changed")
    win32api.SetCursorPos(point)
    a.check()
    if not over(h, point):
        raise ValueError("Pointer target changed")
    if not pointer_action:
        check(a, h)
    keys.click(
        button="right" if action == "right" else "left",
        clicks=2 if action == "double" else 1,
        interval=0.07,
    )
    return f"Clicked {point} · effect unverified"
