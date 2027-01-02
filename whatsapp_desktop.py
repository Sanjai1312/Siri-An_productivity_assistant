"""WhatsApp Desktop for Windows. Only explicit, private requests reach this plugin."""

import re
import time
import unicodedata


import desktop
import inputs
from chats import unseal
from store import HOME

ALIASES = HOME / "whatsapp-names.dpapi"
APP = r"whats\s*app(?:\s+(?:web|desktop))?"


def request(text):
    s = re.sub(
        r"^(?:(?:hey[ ,]+)?siri[ ,]+|please |(?:can|could) you )+",
        "",
        text.strip(),
        flags=re.IGNORECASE,
    )
    if re.fullmatch(
        r"(?:check|test) whatsapp desktop(?: connection)?[.?!]?", s, re.IGNORECASE
    ):
        return ["whatsapp", "status", "", ""]
    if m := re.fullmatch(r"verify whatsapp chat (.+)", s, re.IGNORECASE):
        return ["whatsapp", "verify", m[1], ""]
    if not re.search(APP, s, re.IGNORECASE):
        return
    for pattern in [
        rf"(?P<verb>send|draft) (?:a )?{APP} (?:message )?to (?P<who>.+?)(?: saying |: )(?P<body>.+)",
        rf"(?P<verb>send|draft) (?:a )?{APP} (?:message )?(?P<body>.+) to (?P<who>.+)",
        rf"(?P<verb>send|draft) (?:a )?(?:message )?to (?P<who>.+?)(?: saying |: )(?P<body>.+) (?:on|in|via) {APP}[.?!]?",
        rf"(?P<verb>send|draft) (?P<body>.+?) to (?P<who>.+?) (?:on|using|via|in|through) {APP}[.?!]?",
        rf"(?:on |in |using ){APP}[ ,]+(?P<verb>send|draft) (?P<body>.+?) to (?P<who>.+)",
        rf"(?P<verb>send|draft) (?:a )?(?:message )?to (?P<who>.+?) (?:on|using|via|in) {APP}[,: ]+(?:saying )?(?P<body>.+)",
        rf"(?P<verb>whatsapp|message) (?P<who>.+?)(?: saying |: )(?P<body>.+?)(?: (?:on|in) {APP})?",
    ]:
        if m := re.fullmatch(pattern, s, re.IGNORECASE):
            body = m["body"].strip()
            if len(body) > 1 and body[0] == body[-1] and body[0] in ("'", '"'):
                body = body[1:-1]
            return [
                "whatsapp",
                "draft" if m["verb"].lower() == "draft" else "send",
                m["who"].strip(),
                body,
            ]
    if re.match(
        r"(send|draft|message|whatsapp )\b", s, re.IGNORECASE
    ) and not re.fullmatch(APP + r"[.?!]?", s, re.IGNORECASE):
        return ["whatsapp", "help", "", ""]


def norm(s):
    return " ".join(unicodedata.normalize("NFC", s).casefold().split())


def contact(name):
    if ALIASES.exists():
        return unseal(ALIASES.read_bytes()).get(norm(name), name)
    return name


def elements(root, condition, scope=4):
    items = root.FindAll(scope, condition)
    return [items.GetElement(i) for i in range(items.Length)]


def chat_title(label):
    return re.sub(
        r" (?:\d{1,2}:\d\d(?:\s?[AP]M)?|Yesterday|Today|(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day|\d{1,4}[/.-]\d{1,2}[/.-]\d{1,4})$",
        "",
        label,
        flags=re.IGNORECASE,
    )


class Window:
    def __init__(self, host):
        from pywinauto.uia_defines import IUIA

        self.host = host
        desktop.open_whatsapp()
        self.h = desktop.whatsapp_window()
        if not self.h:
            raise ValueError("Open WhatsApp Desktop and link your phone first.")
        self.settle()
        self.api = IUIA().iuia
        self.types = IUIA().ui_automation_client
        self.doc = self.api.ElementFromHandle(self.h).FindFirst(4, self.kind(50030))
        if not self.doc:
            raise ValueError("Wait for WhatsApp Desktop to finish loading.")

    def settle(self):
        # Only reacquire from Siri before input, never during typing or after a send.
        import os
        import win32process

        stable = 0
        for attempt in range(12):
            self.host.check()
            foreground = desktop.gui.GetForegroundWindow()
            if foreground == self.h:
                stable += 1
                if stable >= 3:
                    return
            else:
                stable = 0
                if (
                    foreground
                    and win32process.GetWindowThreadProcessId(foreground)[1]
                    != os.getpid()
                ):
                    if attempt >= 4:
                        break
                elif attempt in (1, 5, 9):
                    desktop.focus(self.h)
            time.sleep(0.1)
        raise ValueError(
            "WhatsApp Desktop needs focus. Bring it to the front and try again."
        )

    def kind(self, t):
        return self.api.CreatePropertyCondition(30003, t)

    def check(self):
        self.host.check()
        if desktop.gui.GetForegroundWindow() != self.h:
            raise ValueError(
                "WhatsApp lost focus. Check the chat before retrying. Siri stopped input."
            )

    def search(self):
        for x in elements(self.doc, self.kind(50004)):
            if x.CurrentName.casefold() in (
                "search or start a new chat",
                "search chats",
                "search",
            ):
                return self.value(x)
        raise ValueError("Link WhatsApp Desktop and open Chats. Search box not found.")

    def value(self, e):
        return e.GetCurrentPattern(10002).QueryInterface(
            self.types.IUIAutomationValuePattern
        )

    def matches(self, name):
        grid = self.doc.FindFirst(4, self.kind(50028))
        if not grid or not grid.CurrentName.startswith("Search results"):
            return []
        hits = []
        chats = False
        for row in elements(grid, self.api.CreateTrueCondition(), 2):
            if row.CurrentName in ("Chats", "Contacts"):
                chats = True
                continue
            if not chats:
                continue
            cells = elements(row, self.kind(50029))
            if len(cells) < 2:
                break
            label = chat_title(cells[1].CurrentName)
            if norm(label) == norm(name):
                hits.append((label, cells[0]))
        return hits

    def click(self, e):
        import pyautogui

        for _ in range(8):
            self.check()
            r = e.CurrentBoundingRectangle
            pt = ((r.left + r.right) // 2, (r.top + r.bottom) // 2)
            if not e.CurrentIsOffscreen and inputs.over(self.h, pt):
                pyautogui.click(*pt)
                return
            time.sleep(0.12)
        raise ValueError("WhatsApp control is covered or offscreen.")

    def select(self, name):
        from comtypes import COMError

        query = re.sub(r"^[^\w]+", "", name).strip() or name
        box = self.search()
        if box.CurrentValue:
            raise ValueError("Clear the existing WhatsApp search first.")
        self.check()
        box.SetValue(query)
        try:
            for _ in range(14):
                time.sleep(0.25)
                self.check()
                if box.CurrentValue != query:
                    raise ValueError("WhatsApp search changed.")
                hits = self.matches(name)
                if len(hits) > 1:
                    break
                if hits:
                    time.sleep(0.5)
                    hits = self.matches(name)
                    if len(hits) == 1 and box.CurrentValue == query:
                        self.click(hits[0][1])
                        return hits[0][0]
                    break
            raise ValueError(
                "No unique WhatsApp chat matched. Use the exact saved name."
            )
        finally:
            try:
                if box.CurrentValue == query:
                    box.SetValue("")
            except (OSError, COMError):
                pass

    def composer(self, label):
        # WhatsApp may collapse the space following a leading emoji in the editor's accessible name.
        header = norm("Contact info " + label)
        if not any(
            norm(b.CurrentName) == header and not b.CurrentIsOffscreen
            for b in elements(self.doc, self.kind(50000))
        ):
            return None
        expected = re.sub(r"\s+", "", norm("Type a message to " + label))
        found = [
            x
            for x in elements(self.doc, self.kind(50004))
            if not x.CurrentIsOffscreen
            and re.sub(r"\s+", "", norm(x.CurrentName)) == expected
        ]
        return found[0] if len(found) == 1 else None

    def verify(self, label, expected):
        self.check()
        field = self.composer(label)
        if not field:
            raise ValueError(
                "WhatsApp chat changed or recipient could not be verified."
            )
        value = self.value(field)
        if (
            value.CurrentIsReadOnly
            or value.CurrentValue.rstrip("\r\n\u200b\ufeff") != expected
        ):
            raise ValueError(
                "WhatsApp draft differs. Check the text box. Nothing was sent by Siri."
            )
        return field

    def prepare(self, label, body):
        field = self.verify(label, "")
        field.SetFocus()
        for _ in range(8):
            self.check()
            if field.CurrentHasKeyboardFocus:
                break
            time.sleep(0.08)
        if not field.CurrentHasKeyboardFocus:
            raise ValueError("WhatsApp message box lost focus.")
        for part in re.findall(r".{1,16}", body):
            if not field.CurrentHasKeyboardFocus:
                raise ValueError("Typing stopped because the message box lost focus.")
            inputs.key_text(self.host, self.h, part)
        time.sleep(0.25)
        self.verify(label, body)

    def send(self, label, body):
        self.verify(label, body)
        buttons = [
            x
            for x in elements(self.doc, self.kind(50000))
            if x.CurrentName in ("Send", "Send message")
            and not x.CurrentIsOffscreen
            and x.CurrentIsEnabled
        ]
        if len(buttons) != 1:
            raise ValueError(
                "Draft ready. Could not identify a unique WhatsApp Send button."
            )
        self.verify(label, body)
        self.click(buttons[0])
        for _ in range(10):
            time.sleep(0.2)
            self.check()
            field = self.composer(label)
            if not field:
                break
            if not self.value(field).CurrentValue.rstrip("\r\n\u200b\ufeff"):
                return f"Submitted to WhatsApp Desktop for {label}. Delivery is not confirmed."
        return "Send result unverified. Check WhatsApp before trying again."


def run(host, mode, name, body):
    host.check_enabled("chat")
    host.check_enabled("desktop")
    host.check_enabled("open_app")
    if mode == "help":
        return "Use “Send hi to Alex on WhatsApp” or “Draft hi to Alex on WhatsApp”."
    if mode != "status" and (
        not name
        or (not body and mode != "verify")
        or len(name) > 90
        or len(body) > 500
        or any(ord(c) < 32 for c in name + body)
    ):
        raise ValueError("Use one contact and a single line of up to 500 characters.")
    from comtypes import COMError
    import pywintypes

    for attempt in range(3):
        try:
            window = Window(host)
            window.search()
            break
        except (COMError, pywintypes.com_error):
            if attempt == 2:
                raise ValueError(
                    "WhatsApp Desktop is still loading. Wait for Chats to appear and try again."
                ) from None
            host.check()
            time.sleep(0.35)
    try:
        return transact(host, window, mode, name, body)
    except (COMError, pywintypes.com_error):
        raise ValueError(
            "WhatsApp stopped responding. Check the conversation before retrying. No automatic resend."
        ) from None


def transact(host, window, mode, name, body):
    if mode == "status":
        window.search()
        return "WhatsApp Desktop is linked and chat search is available."
    label = window.select(contact(name))
    for _ in range(15):
        host.check()
        time.sleep(0.2)
        if window.composer(label):
            break
    window.verify(label, "")
    if mode == "verify":
        return f"Verified the WhatsApp Desktop chat and message box for {label}. No message entered."
    if mode not in ("draft", "send"):
        raise ValueError("Unsupported WhatsApp request.")
    host.approve(
        f"WhatsApp Desktop · {'Send' if mode == 'send' else 'Draft'} to {label}?\n\n{body}",
        always=True,
    )
    host.check()
    desktop.focus(window.h)
    window.settle()
    window.prepare(label, body)
    if mode == "draft":
        return f"Draft ready in WhatsApp Desktop for {label}. Not sent."
    return window.send(label, body)
