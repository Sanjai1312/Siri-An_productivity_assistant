"""Visual fallback for the regular Opera GX ChatGPT tab."""

import re
import time

import win32gui as gui

import gx
import perception


def observe(h):
    if not gx.matches(h) or "chatgpt" not in gui.GetWindowText(h).casefold():
        raise ValueError("Bring the ChatGPT tab to the front in Opera GX.")
    image, rect = perception.frame(h)
    lines = perception.words(image)
    width, height = image.size
    rows = [
        (" ".join(w for w, _ in line).strip(), line[0][1]) for line in lines if line
    ]
    if not any(
        y < min(145, height * 0.15)
        and 0.02 * width < x < 0.58 * width
        and re.fullmatch(r"(?:https://)?chatgpt\.com(?:/.*)?", text, re.I)
        for text, (x, y, _, _) in rows
    ):
        raise ValueError("Can't verify the ChatGPT address. Nothing typed.")
    return (
        image,
        rect,
        [
            (t, b)
            for t, b in rows
            if 0.14 * width < b[0] < 0.71 * width
            and (
                0.39 * height < b[1] < 0.72 * height
                or 0.78 * height < b[1] < 0.97 * height
            )
        ],
    )


def find(rows, pattern):
    hits = [b for text, b in rows if re.fullmatch(pattern, text, re.I)]
    if len(hits) == 1:
        x, y, r, b = hits[0]
        return ((x + r) // 2, (y + b) // 2)


def type_empty(a, h, value, authorize):
    from inputs import check, key_text

    placeholder = r"(?:ask (?:anything|chatgpt)|message chatgpt)[.…)]*"
    authorize(label="ChatGPT message box", editable=True)
    for _ in range(6):
        image, rect, rows = observe(h)
        pos = find(rows, placeholder)
        if pos:
            break
        time.sleep(.085)
    if not pos:
        raise ValueError(
            "No empty ChatGPT message box visible. Existing drafts are left alone."
        )
    perception.guarded_click(a, h, (pos[0] + 24, pos[1]), image, rect)
    time.sleep(0.15)
    for _ in range(6):
        _, after, fields = observe(h)
        now = find(fields, placeholder)
        if now:
            break
        time.sleep(.085)
    if after != rect or not now or max(abs(x - y) for x, y in zip(now, pos)) > 6:
        raise ValueError("The ChatGPT box changed. Nothing typed.")
    check(a, h)
    key_text(a, h, value)
    time.sleep(0.35)
    for _ in range(3):
        if verified(observe(h)[2], value):
            return "Draft verified in ChatGPT. Nothing sent."
    return "Text entered in ChatGPT, contents unverified. Nothing sent."


def verified(rows, value):
    return find(rows, re.escape(value) + r"[|!]?") is not None
