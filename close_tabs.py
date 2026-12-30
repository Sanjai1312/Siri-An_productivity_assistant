"""Explicit website tab closure in Opera GX. No window close or Ctrl+W fallback."""

import re
import time
from dataclasses import dataclass

import win32api
import win32gui

import browser_windows
import gx_tabs
import perception
from browser_windows import NUMBERS, ORDINAL, normalize
from websites import HOST, SITES, SUFFIXES, TAB_ONLY, belongs


def request(text, *, fallback=False):
    original = normalize(text)
    query = re.sub(r" (?:in|on) (?:the )?opera(?: gx)?(?: browser)?$", "", original)
    m = re.fullmatch(
        r"close (?:the |my )?(?:(website|site) )?(.+?)(?: ((?:browser )?tab|website|site))?",
        query,
    )
    if not m:
        return None
    name = re.sub(r" dot ", ".", m[2])
    explicit = m[1] or m[3] or original != query
    if name in SITES:
        return SITES[name]
    if explicit and name in TAB_ONLY:
        return TAB_ONLY[name]
    address = re.sub(r"^https?://", "", name).split("/", 1)[0]
    if HOST.fullmatch(address) and not address.endswith(".exe"):
        host = gx_tabs.domain(address)
        return host if SUFFIXES.privatesuffix(host) else None
    if not explicit:
        app = browser_windows.request(text)
        if (
            not fallback
            or not app
            or app == "browser"
            or app in browser_windows.BROWSERS
            or app in browser_windows.APPLICATIONS.values()
            or name in TAB_ONLY
        ):
            return None
    if re.search(
        r"\b(?:this|current|all|any|every|other|then|and|window|windows|app|application|browser|tab|tabs|website|site)\b",
        name,
    ):
        return None
    if re.fullmatch(r"[a-z0-9][a-z0-9 -]{0,79}", name):
        return name.replace(" ", "")
    return None


@dataclass(frozen=True)
class Tab:
    hwnd: int
    name: str
    title: str
    index: int
    query: str = ""


def snapshot(panel, h, host):
    image, rect = perception.frame(panel)
    lines = gx_tabs.rows(image)
    entries = gx_tabs.entries(lines, image.width)
    found = [row for row in entries if belongs(row[0], host)]
    tabs = [
        Tab(h, address, title, i, host) for i, (address, title, _) in enumerate(found)
    ]
    return tabs, found, lines, image, rect, entries


def read(panel, h, host):
    last = None
    for _ in range(4):
        snap = snapshot(panel, h, host)
        tabs, _, lines, image, _, entries = snap
        # Require two consistent reads, including the split timestamp
        # beside a highlighted tab. Never close on a partial singleton.
        closed = False
        count = 0
        empty = False
        for text, (x, y, _, _) in lines:
            if y < image.width * 0.15:
                continue
            if x < image.width * 0.135:
                if "closed" in text:
                    closed = True
                elif "open tabs" in text:
                    closed = False
            elif not closed and gx_tabs.timestamp(text):
                count += 1
            if "no search result" in text or "no results" in text:
                empty = True
        verified = count == len(entries) and all(
            HOST.fullmatch(row[0]) for row in entries
        )
        if verified and (entries or closed or empty) and last == tabs:
            return snap
        last = tabs if verified else None
        time.sleep(0.15)
    raise ValueError("I couldn't verify the open tabs in Opera GX. Nothing closed.")


def collect(a, host):
    tabs = []
    for h in gx_tabs.windows():
        with gx_tabs.search_panel(a, h, host) as panel:
            tabs.extend(read(panel, h, host)[0])
    return tabs


def close(a, tab, options):
    expected = [x for x in options if x.hwnd == tab.hwnd]
    if tab.hwnd not in gx_tabs.windows():
        return "Opera GX changed. Nothing closed."
    query = tab.query or tab.name
    with gx_tabs.search_panel(a, tab.hwnd, query) as panel:
        current, found, _, image, rect, _ = read(panel, tab.hwnd, query)
        if current != expected:
            return "The tab list changed. Please ask again. Nothing closed."
        x, y = found[tab.index][2]
        previous = win32api.GetCursorPos()
        point = (rect[0] + x, rect[1] + y)
        try:
            a.check()
            win32api.SetCursorPos(point)
            time.sleep(0.23)
            current, found, lines, image, after, _ = snapshot(panel, tab.hwnd, query)
            if after != rect or current != expected or win32api.GetCursorPos() != point:
                return "The tab list or pointer moved. Nothing closed."
            y = found[tab.index][2][1]
            buttons = [
                ((l + r) // 2, (t + b) // 2)
                for text, (l, t, r, b) in lines
                if text in ("x", "×")
                and l > image.width * 0.80
                and abs((t + b) // 2 - y) < image.width * 0.045
            ]
            if len(buttons) != 1:
                return "I couldn't verify the tab close button. Nothing closed."
            x, y = buttons[0]
            point = (rect[0] + x, rect[1] + y)
            perception.guarded_click(a, panel, buttons[0], image, rect)
        finally:
            if win32api.GetCursorPos() == point:
                win32api.SetCursorPos(previous)
        time.sleep(0.45)
        if win32gui.GetForegroundWindow() == panel:
            remaining = snapshot(panel, tab.hwnd, query)
            if len(remaining[0]) == len(expected) - 1 and (
                remaining[5]
                or any(
                    "recently closed" in s or "no search result" in s
                    for s, _ in remaining[2]
                )
            ):
                return f"Closed one {tab.name} tab."
        return "Tab close unverified. Check Opera GX for a prompt."


class TabCloser:
    def __init__(self):
        self.clear()

    def clear(self):
        self.pending = []
        self.expires = 0

    def resolve(self, text):
        options = self.pending
        fresh = self.expires > time.monotonic()
        self.clear()
        if options and fresh:
            answer = re.sub(
                r"^(?:close )?(?:the )?(?:(?:number|option|tab) )?", "", normalize(text)
            )
            answer = re.sub(r" (?:tab|one)$", "", answer)
            if answer in NUMBERS or answer in ORDINAL:
                answer = str(
                    (NUMBERS if answer in NUMBERS else ORDINAL).index(answer) + 1
                )
            if re.fullmatch(r"\d{1,3}", answer):
                n = int(answer)
                return options[0].query or options[0].name, options, n
            by_title = [t for t in options if t.title == answer]
            if len(by_title) == 1:
                return (
                    options[0].query or options[0].name,
                    options,
                    options.index(by_title[0]) + 1,
                )
        host = request(text)
        if host:
            return host, None, 0

    def run(self, a, host, options, n):
        tools = {"tabs", "close_tab", "input_control", "desktop"}
        if tools.intersection(a.c["disabled"]):
            raise PermissionError("Tab control is disabled.")
        if options is None:
            options = collect(a, host)
            if len(options) == 1:
                n = 1
        if not options:
            return f"No open {host} tab found in Opera GX."
        if not 1 <= n <= len(options):
            self.pending = options
            self.expires = time.monotonic() + 60
            return f"Which {host} tab should I close? Say a number from 1 to {len(options)}, or select a tab."
        selected = options[n - 1]
        if tools.intersection(a.c["confirm"]):
            a.approve("Close this " + selected.name + " tab?\n" + selected.title)
        a.check()
        return close(a, selected, options)
