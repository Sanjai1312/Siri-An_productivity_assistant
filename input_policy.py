"""Classify physical input locally. Empty reason means no dialog is needed."""

import re

NAVIGATION = set(
    """
ctrl+a ctrl+c ctrl+f ctrl+l ctrl+t ctrl+tab ctrl+shift+tab ctrl+n ctrl+o
ctrl+= ctrl+- ctrl+0 ctrl+home ctrl+end ctrl+left ctrl+right ctrl+shift+left ctrl+shift+right
esc tab shift+tab left right up down home end pageup pagedown shift+left shift+right
shift+up shift+down shift+home shift+end alt+tab win+d win+e win+left win+right win+up win+down
f11
""".split()
) | {f"ctrl+{i}" for i in range(1, 10)}

RISK_LABEL = re.compile(
    r"\b(send|submit|reply|post|publish|share|invite|join|call|upload|forward|transfer|"
    r"buy|pay|purchase|checkout|order|subscribe|donate|book|bid|sell|purchase|"
    r"delete|remove|trash|erase|clear|empty|discard|destroy|reset|format|uninstall|"
    r"overwrite|replace|save|apply|install|run|execute|download|permissions?|allow|"
    r"grant|authorize|confirm|approve|enable|disable|accept|agree|continue|"
    r"yes|ok|close|exit|quit|sign in|sign out|log in|log out|connect|disconnect|"
    r"sync|block|report|like|follow|subscribe|password|security|billing|payment)\b",
    re.I,
)
SENSITIVE = re.compile(
    r"\b(password|passcode|otp|one.time (?:code|password)|api[ _-]?key|secret|token|verification code|security code|card number|credit card|cvv|pin|private key)\b|(?:\d[ -]?){13,19}|(?:sk-|ghp_)[\w-]{12,}",
    re.I,
)
SAFE_CONTROL = re.compile(
    r"(?:search(?: .*)?|find|start typing|edit text|new tab|new window|"
    r"play|pause|mute|unmute|volume|full screen|fullscreen|settings|menu|help|"
    r"zoom in|zoom out|minimize|maximize|restore|back|forward|home|previous|next|"
    r"copy|select all|expand|collapse|address bar|show more|show less|open navigation|"
    r"bold|italic|underline|view|file|edit|tools|history)",
    re.I,
)
CALC = re.compile(
    r"(?:zero|one|two|three|four|five|six|seven|eight|nine|plus|minus|"
    r"divide by|multiply by|equals|decimal separator|percent|backspace|[0-9])",
    re.I,
)


def calculator(exe, title):
    return exe in ("calculatorapp.exe", "calculator.exe", "calc.exe") or (
        exe == "applicationframehost.exe" and title.casefold() == "calculator"
    )


def reason(action, value, *, exe="", title="", role="", label="", editable=False):
    if action in ("move", "relative", "scroll", "right"):
        return ""
    if action == "drag":
        return "Dragging can move files or change content."
    if action == "key":
        if value in NAVIGATION:
            return ""
        if value in ("enter", "backspace", "space") and calculator(exe, title):
            return ""
        if (
            value
            in (
                "space",
                "enter",
                "shift+enter",
                "backspace",
                "ctrl+v",
                "ctrl+z",
                "ctrl+y",
                "ctrl+b",
                "ctrl+i",
                "ctrl+u",
            )
            and exe == "notepad.exe"
            and editable
        ):
            return ""
        if len(value) == 1 and value.isalnum() and (editable or calculator(exe, title)):
            return ""
        if value in ("enter", "shift+enter", "space"):
            return "This key can submit a form, send a message or activate a button."
        if value in ("ctrl+v", "ctrl+x"):
            return "This can expose clipboard data or remove selected content."
        if value in (
            "ctrl+s",
            "ctrl+shift+s",
            "ctrl+w",
            "alt+f4",
            "delete",
            "ctrl+backspace",
        ):
            return "This may overwrite, close or delete work."
        return "The effect of this shortcut depends on the active app."
    if action == "type":
        if not editable:
            return "The target is not a recognized editor."
        if SENSITIVE.search(label) or SENSITIVE.search(value):
            return "The text or field may contain sensitive information."
        if re.search(
            r"\b(terminal|console|powershell|command prompt|run command|command line)\b",
            title + " " + label,
            re.I,
        ):
            return "This field may accept executable commands."
        if len(value) > 500:
            return "This inserts a large block of text."
        return ""
    if action in ("left", "double"):
        label = label.strip()
        if RISK_LABEL.search(label) or SENSITIVE.search(label):
            return "This control may commit a change or expose information."
        if action == "double" and role not in ("Edit", "Document"):
            return "Double-clicking may open a file or launch an app."
        if role in ("Edit", "Document", "TabItem", "ScrollBar", "TreeItem", "ListItem"):
            return ""
        if role == "Button" and calculator(exe, title) and CALC.fullmatch(label):
            return ""
        if role in (
            "Button",
            "MenuItem",
            "Hyperlink",
            "SplitButton",
            "Text",
        ) and SAFE_CONTROL.fullmatch(label):
            return ""
        return "The effect of this control could not be verified."
    return "Unknown input action."


def hit_test(point):
    """Use the actual target, including a parent button when hit-testing its text."""
    from pywinauto import Desktop

    try:
        el = Desktop(backend="uia").from_point(*point)
        first = None
        for _ in range(5):
            role = el.element_info.control_type
            label = el.window_text().strip()[:200]
            if first is None:
                first = (role, label)
            if role in (
                "Button",
                "Edit",
                "CheckBox",
                "ComboBox",
                "MenuItem",
                "ListItem",
                "TreeItem",
                "Hyperlink",
                "TabItem",
                "SplitButton",
                "ScrollBar",
            ):
                return role, label
            if role in ("Window", "Document", "Pane"):
                break
            el = el.parent()
        return first or ("", "")
    except Exception:
        return "", ""
