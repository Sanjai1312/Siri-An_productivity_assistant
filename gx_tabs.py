"""Reuse sites through Opera GX's own Search tabs pop-up, without profile access."""

import re
import time
from contextlib import contextmanager
from urllib.parse import urlparse

import win32api
import win32gui as gui
import win32process

import desktop
import gx
import perception
from websites import HOST, belongs

ALIASES = {
    "gmail.com": "mail.google.com",
    "twitter.com": "x.com",
    "chat.openai.com": "chatgpt.com",
}


def domain(host):
    host = (host or "").lower().removeprefix("www.")
    return ALIASES.get(host, host)


def site(url):
    parsed = urlparse(url)
    if (
        parsed.scheme not in ("http", "https")
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
        or parsed.port
        or parsed.username
    ):
        return None
    host = domain(parsed.hostname)
    return (
        host
        if re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", host) and len(host) <= 100
        else None
    )


def windows():
    return [
        h
        for h in desktop.windows()
        if gx.matches(h)
        and gui.GetClassName(h) == "Chrome_WidgetWin_1"
        and not gui.GetWindow(h, 4)
    ]


def rows(image):
    return sorted(
        [
            (" ".join(w for w, _ in line).lower(), line[0][1])
            for line in perception.words(image)
            if line
        ],
        key=lambda row: row[1][1],
    )


def timestamp(text):
    return "•" in text or bool(
        re.search(
            r"\b\d+\s+(?:secs?|mins?|seconds?|minutes?|hours?|days?|weeks?) ago\b", text
        )
    )


def entries(lines, width):
    found = []
    # Section headings are left of tab titles. Some versions omit "Open tabs"
    # entirely when there are no recently closed entries.
    closed = False
    for text, (x, y, r, b) in lines:
        if y < width * 0.15:
            continue
        if x < width * 0.135:
            if "closed" in text:
                closed = True
            elif "open tabs" in text:
                closed = False
            continue
        if closed or x > width * 0.28:
            continue
        address = text.split("•")[0].strip().split(" ")[0]
        # A tab title can itself be a URL. Only use the domain line with
        # GX's timestamp, which OCR sometimes splits into a separate group.
        metadata = timestamp(text) or any(
            right > r and abs(top - y) < width * 0.025 and timestamp(extra)
            for extra, (right, top, _, _) in lines
        )
        if metadata:
            host = domain(address)
            titles = [
                s
                for s, (left, top, _, _) in lines
                if abs(left - x) < 0.05 * width
                and 0.018 * width < y - top < 0.076 * width
            ]
            found.append(
                (host, titles[-1] if titles else host, ((x + r) // 2, (y + b) // 2))
            )
    return found


def matches(lines, host, width):
    return [
        (title, point)
        for address, title, point in entries(lines, width)
        if address == host or belongs(address, host)
    ]


def result(lines, host, width):
    found = matches(lines, host, width)
    return found[0][1] if found else None


def popup(h):
    current = gui.GetForegroundWindow()
    if not current or h == current or not gx.matches(current):
        return None
    if (
        win32process.GetWindowThreadProcessId(h)[1]
        != win32process.GetWindowThreadProcessId(current)[1]
    ):
        return None
    x, y, r, b = gui.GetWindowRect(current)
    if r - x < 250 or r - x > 1100 or b - y < 85:
        return None
    return current


@contextmanager
def search_panel(a, h, host):
    import pyautogui

    import inputs

    a.check()
    if gui.IsIconic(h) or gui.GetForegroundWindow() != h:
        desktop.focus(h)
    inputs.check(a, h)
    pyautogui.hotkey("ctrl", "space")
    end = time.monotonic() + 2
    while not (panel := popup(h)) and time.monotonic() < end:
        time.sleep(0.045)
    if not panel:
        raise ValueError(
            "Opera GX did not show Search tabs. Check the Ctrl+Space shortcut."
        )
    try:
        for _ in range(4):
            time.sleep(0.2)
            image, _ = perception.frame(panel)
            labels = rows(image)
            if any(
                ("search tabs" in s or "ctrl+space" in s)
                and box[1] < image.width * 0.17
                for s, box in labels
            ):
                break
        else:
            raise ValueError("Could not verify the Opera GX tab search box.")
        inputs.key_text(a, panel, host)
        time.sleep(0.28)
        yield panel
    finally:
        if gui.GetForegroundWindow() == panel:
            pyautogui.press("esc")
            time.sleep(0.12)


def search(a, h, host):
    import inputs

    with search_panel(a, h, host) as panel:
        for _ in range(3):
            inputs.check(a, panel)
            image, rect = perception.frame(panel)
            lines = rows(image)
            pos = result(lines, host, image.width)
            if pos:
                previous = win32api.GetCursorPos()
                try:
                    perception.guarded_click(a, panel, pos, image, rect)
                finally:
                    if win32api.GetCursorPos() == (rect[0] + pos[0], rect[1] + pos[1]):
                        win32api.SetCursorPos(previous)
                time.sleep(0.3)
                active = gui.GetForegroundWindow()
                if active != panel and gx.matches(active):
                    return True
                raise ValueError("Tab switch unverified. No extra tab opened.")
            if any(
                "no search result" in text or "no results" in text for text, _ in lines
            ):
                return False
            time.sleep(0.12)
        # Search can return unrelated pages whose titles contain the query.
        candidates = entries(lines, image.width)
        if candidates and all(HOST.fullmatch(addr) for addr, _, _ in candidates):
            return False
        if any("closed" in text for text, _ in lines) and not any(
            "open tabs" in text for text, _ in lines
        ):
            return False
        raise ValueError(
            "Could not verify a matching tab in Opera GX. No extra tab opened."
        )


def reuse(a, url):
    host = site(url)
    if not host:
        return None
    return switch(a, host)


def switch(a, host):
    for h in windows():
        if search(a, h, host):
            return f"Switched to the existing {host} tab."
    return None
