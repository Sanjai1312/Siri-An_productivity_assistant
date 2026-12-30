"""Small, escaped rich-text vocabulary for Siri's QTextBrowser."""

import re
from html import escape

INLINE = re.compile(r"`([^`]+)`|\*\*([^*]+)\*\*|__([^_]+)__|(?<!\w)\*([^*]+)\*(?!\w)")
ITEM = re.compile(r"^(\d+[.)]|[-*+•])\s+(.+)")
TITLE = re.compile(r"^(?:\*\*([^*]+)\*\*|__([^_]+)__)(.*)$")
SEPARATOR = re.compile(r"^\s*(?:[:：–—]|-\s)\s*")
HEADING = re.compile(r"^(#{1,6})\s+(.+)")
FENCE = re.compile(r"^\s*```([\w.+#-]*)\s*$")


def inline(text):
    def replace(m):
        if m[1]:
            return (
                '<span style="font-family:Consolas;background-color:#1c2c43;color:#95eada">'
                + m[1]
                + "</span>"
            )
        if m[4]:
            return "<i>" + m[4] + "</i>"
        return '<b style="color:#f6f9ff">' + (m[2] or m[3]) + "</b>"

    return INLINE.sub(replace, escape(text))


def paragraph(body, size=11, color="#cdd9ec", top=4, indent=0):
    return (
        f'<p style="margin:{top}px 0 0 {indent}px;font-size:{size}pt;'
        f'color:{color};line-height:130%">{body}</p>'
    )


def reply_html(text):
    blocks = []
    code = None
    gap = 4
    indent = 0
    for raw in text.split("\n") + [None]:
        if code is not None:
            if raw is None or raw.strip() == "```":
                literal = escape("\n".join(code))
                blocks.append(
                    f'<pre style="font-family:Consolas;font-size:10.5pt;color:#d4e9ff;background-color:#121f33;margin:8px 0">{literal}</pre>'
                )
                code = None
            else:
                code.append(raw)
            continue
        if raw is None:
            break
        line = raw.strip()
        if not line:
            gap = 10
            continue
        if FENCE.fullmatch(line):
            code = []
            continue
        if heading := HEADING.match(line):
            level = len(heading[1])
            blocks.append(
                paragraph(
                    "<b>" + inline(heading[2]) + "</b>",
                    {1: 17, 2: 15}.get(level, 13),
                    "#f5f8ff",
                    15,
                )
            )
            indent = 0
        else:
            item = ITEM.match(line)
            marker = ""
            if item:
                symbol = item[1] if item[1][0].isdigit() else "•"
                marker = f'<b style="color:#70dfcc">{symbol}</b>&nbsp; '
                line = item[2]
            title = TITLE.match(line)
            name = (title[1] or title[2]) if title else ""
            if (
                name
                and (not item or item[1][0].isdigit() or not title[3])
                and (
                    not title[3]
                    or name.endswith((":", "："))
                    or SEPARATOR.match(title[3])
                )
            ):
                description = SEPARATOR.sub("", title[3]).strip()
                name = name.rstrip(":：")
                blocks.append(
                    paragraph(marker + "<b>" + inline(name) + "</b>", 13, "#f5f8ff", 14)
                )
                indent = (24 + 9 * (len(item[1]) - 2)) if item else 0
                if description:
                    blocks.append(paragraph(inline(description), top=1, indent=indent))
            else:
                if item or gap > 4:
                    indent = 0
                blocks.append(paragraph(marker + inline(line), top=gap, indent=indent))
        gap = 3
    return "".join(blocks)


def message_html(name, text):
    role = paragraph("<b>" + escape(name.upper()) + "</b>", 9, "#70dfcc", 18)
    if name != "Siri":
        return role + paragraph(escape(text).replace("\n", "<br>"), color="#e8edf9")
    return role + reply_html(text.removeprefix("Model response · "))
