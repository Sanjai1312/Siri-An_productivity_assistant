"""Direct, single-event commands for the user's primary Google Calendar."""

import calendar
import re
from datetime import date, datetime, time, timedelta
from urllib.parse import quote

import httpx

import google_link
from google_schedule import ENDPOINT, day_items

MONTH = "|".join(calendar.month_name[1:])
WEEK = "|".join(calendar.day_name)
DAY = rf"\b(?:today|day after tomorrow|tomorrow|(?:next )?(?:{WEEK})|\d{{4}}-\d{{2}}-\d{{2}}|(?:{MONTH}) \d{{1,2}}(?:st|nd|rd|th)?(?:,? \d{{4}})?|\d{{1,2}}(?:st|nd|rd|th)? (?:{MONTH})(?: \d{{4}})?)\b"
CLOCK = (
    r"(?<![\w-])(?:noon|midnight|\d{1,2}(?::\d{2})? ?[ap]\.?m\.?|\d{1,2}:\d{2})(?!\w)"
)
CAL = r"\b(?:(?:to|from|in|on) (?:(?:my|the) )?(?:google )?calend[ae]r|google calend[ae]r|calend[ae]r(?= (?:event|appointment|meeting)))\b"
HELP = "Include a title and date. For example, “Add study time tomorrow at 5 PM to my calendar”, “Move study time tomorrow to 6 PM” or “Delete study time tomorrow from my calendar”."


def request(text):
    text = " ".join(text.strip(" ?.!,").replace("’", "'").split())
    match = re.fullmatch(
        r"(?:(?:hey (?:siri|nova),?|please|(?:can|could|would) you) )*"
        r"(add|create|schedule|book|set up|edit|update|rename|move|reschedule|change|cancel|delete|remove) (.+)",
        text,
        re.IGNORECASE,
    )
    if not match:
        return None
    verb, body = match[1].lower(), match[2]
    if verb == "schedule" and re.fullmatch(
        r"(?:for )?(?:today|tomorrow)", body, re.IGNORECASE
    ):
        return None
    if not (
        re.search(CAL, body, re.IGNORECASE)
        or re.search(r"\b(?:event|meeting|appointment)\b", body, re.IGNORECASE)
        and (
            re.search(DAY, body, re.IGNORECASE)
            or not re.search(
                r"\b(?:code|program|script|class|listener|handler|file|folder|app|website|system|function)\b",
                body,
                re.IGNORECASE,
            )
        )
        or verb in {"schedule", "reschedule"}
        or (
            re.search(DAY, body, re.IGNORECASE)
            and (
                re.search(CLOCK, body, re.IGNORECASE)
                or verb
                in {
                    "rename",
                    "move",
                    "change",
                    "cancel",
                    "delete",
                    "remove",
                    "edit",
                    "update",
                }
                or re.search(r"\ball[ -]day\b", body, re.IGNORECASE)
            )
            and not re.search(
                r"\b(?:file|folder|alarm|reminder|timer|task|message|email|flight|ticket|table)\b",
                body,
                re.IGNORECASE,
            )
        )
    ):
        return None
    return [
        "calendar_change",
        verb,
        " ".join(re.sub(CAL, " ", body, flags=re.IGNORECASE).split()),
    ]


def day_value(value):
    today = date.today()
    value = value.lower()
    for i, word in enumerate(("today", "tomorrow", "day after tomorrow")):
        if value == word:
            return today + timedelta(days=i)
    for i, name in enumerate(calendar.day_name):
        if value.removeprefix("next ") == name.lower():
            delta = (i - today.weekday()) % 7
            return today + timedelta(
                days=delta or (7 if value.startswith("next ") else 0)
            )
    if "-" in value:
        return date.fromisoformat(value)
    parts = re.sub(r"(?<=\d)(st|nd|rd|th)\b|,", "", value).split()
    if parts[0].isdigit():
        parts[0], parts[1] = parts[1], parts[0]
    result = date(
        int(parts[2]) if len(parts) > 2 else today.year,
        list(calendar.month_name).index(parts[0].title()),
        int(parts[1]),
    )
    if len(parts) == 2 and result < today:
        result = result.replace(year=today.year + 1)
    return result


def clock(value):
    value = value.lower().replace(".", "").replace(" ", "")
    if value in ("midnight", "noon"):
        return time(0 if value == "midnight" else 12)
    fmt = "%H:%M"
    if value.endswith("m"):
        fmt = "%I:%M%p" if ":" in value else "%I%p"
    return datetime.strptime(value, fmt).time()


def details(text):
    """Extract a single date, time or range, leaving an exact title."""
    days = re.findall(DAY, text, re.IGNORECASE)
    times = re.findall(CLOCK, text, re.IGNORECASE)
    duration = re.findall(
        r"\bfor (\d+) (hours?|hrs?|minutes?|mins?)\b", text, re.IGNORECASE
    )
    all_day = bool(re.search(r"\ball[ -]day\b", text, re.IGNORECASE))
    if (
        len(days) > 1
        or len(times) > 2
        or len(duration) > 1
        or (all_day and (times or duration))
    ):
        raise ValueError
    minutes = None
    if duration:
        minutes = int(duration[0][0]) * (
            60 if duration[0][1].lower().startswith("h") else 1
        )
        if not 1 <= minutes <= 1440 or len(times) > 1:
            raise ValueError
    if len(times) == 2:
        if not re.search(
            rf"{CLOCK}\s*(?:to|until|till|-)\s*{CLOCK}", text, re.IGNORECASE
        ):
            raise ValueError
        minutes = int(
            (
                datetime.combine(date.today(), clock(times[1]))
                - datetime.combine(date.today(), clock(times[0]))
            ).total_seconds()
            / 60
        )
        if minutes <= 0:
            raise ValueError
    text = re.sub(
        rf"\b(?:(?:on|for|from) )?{DAY}(?:'s)?", " ", text, flags=re.IGNORECASE
    )
    text = re.sub(
        rf"(?:(?:at|from|to|until|till|by) )?{CLOCK}", " ", text, flags=re.IGNORECASE
    )
    text = re.sub(
        r"\b(?:for \d+ (?:hours?|hrs?|minutes?|mins?)|all[ -]day)\b",
        " ",
        text,
        flags=re.IGNORECASE,
    )
    text = " ".join(text.strip(" ,-").split())
    if re.search(r"\b(?:at|from|to|until) \d+\b", text, re.IGNORECASE):
        raise ValueError
    text = re.sub(
        r"^(?:(?:a|an|the|my) )?(?:(?:event|meeting|appointment) (?:called |named |titled |for )?|(?:called|named|titled) )",
        "",
        text,
        flags=re.IGNORECASE,
    )
    return (
        text.strip(' "“”'),
        day_value(days[0]) if days else None,
        clock(times[0]) if times else None,
        minutes,
        all_day,
    )


def span(day, at, minutes):
    if at is None:
        return {
            "start": {"date": str(day)},
            "end": {"date": str(day + timedelta(days=1))},
        }
    start = datetime.combine(day, at).astimezone()
    if start.replace(tzinfo=None) != datetime.combine(day, at):
        raise ValueError
    return {
        "start": {"dateTime": start.isoformat()},
        "end": {
            "dateTime": (start + timedelta(minutes=minutes)).astimezone().isoformat()
        },
    }


def local(point):
    return datetime.fromisoformat(point["dateTime"]).astimezone()


def label(item):
    start = item["start"]
    when = (
        start["date"] + " all day"
        if "date" in start
        else local(start).strftime("%Y-%m-%d %I:%M %p")
        + " to "
        + local(item["end"]).strftime("%I:%M %p")
    )
    return f"{item['summary']} · {when}"


def change(host, verb, body):
    host.check_enabled("api")
    host.check_enabled("google_schedule")
    create = verb in {"add", "create", "schedule", "book", "set up"}
    delete = verb in {"remove", "cancel", "delete"}
    if re.search(
        r"\b(?:every|recurring|daily|weekly|monthly|yearly|invite|attendees?|and then|all events|all meetings)\b|@",
        body,
        re.IGNORECASE,
    ):
        return "Please request one event without guests or repetition."
    try:
        target = body
        if not create and not delete:
            target, dest = re.split(r"\s+to\s+", body, maxsplit=1, flags=re.IGNORECASE)
            if verb != "rename" and re.fullmatch(
                r"(?:at )?\d{1,2}", dest, re.IGNORECASE
            ):
                return "Please specify AM or PM."
            new_name, new_day, new_at, new_length, new_all = details(dest)
            if not (new_name or new_day or new_at or new_length or new_all):
                return HELP
            if new_name and (
                new_day
                or new_at
                or new_length
                or new_all
                or verb in {"move", "reschedule"}
            ):
                return "Please change the title and time separately. Specify AM or PM."
            if verb == "rename" and not new_name:
                return HELP
        title, day, at, length, all_day = details(target)
        if create and title.lower() in (
            "a meeting",
            "an appointment",
            "meeting",
            "appointment",
        ):
            title = title.split()[-1].title()
        if (
            not day
            or not title
            or (not create and title.lower() in {"meeting", "appointment"})
            or title.lower()
            in {
                "event",
                "an event",
                "my",
                "the",
                "it",
                "all",
                "everything",
            }
        ):
            return HELP
        if create and not (at or all_day):
            return "Please include a start time with AM or PM, or say all day."
        if not create and length:
            return HELP
    except ValueError:
        return HELP
    try:
        token = google_link.token(write=True)
    except Exception:  # noqa: BLE001 - OAuth failures may include private details
        token = None
    if not token:
        return "Enable event editing in Plugins and approve Google Calendar access."
    headers = {"Authorization": "Bearer " + token}
    host.check()
    try:
        matches = []
        for item in day_items(day, token, host.check, editing=True):
            if item.get("summary", "").casefold() != title.casefold():
                continue
            start = item["start"]
            if at and ("dateTime" not in start or local(start).time() != at):
                continue
            if all_day and "date" not in start:
                continue
            matches.append(item)
        url = ENDPOINT
        if create:
            if matches:
                return "Already on your calendar: " + label(matches[0])
            data = {"summary": title, **span(day, at, length or 60)}
            method = "POST"
            prompt = "Add " + label(data)
        else:
            if not matches:
                return f"No exact match for “{title}” on {day}. Include the calendar title and date."
            if len(matches) > 1:
                return (
                    "Which event? Repeat the request with its start time.\n"
                    + "\n".join(map(label, matches[:8]))
                )
            item = matches[0]
            if (
                not item.get("organizer", {}).get("self")
                or item.get("attendees")
                or item.get("attendeesOmitted")
                or item.get("locked")
                or item.get("eventType", "default") != "default"
            ):
                return "Please manage shared, invited or special events in Google Calendar."
            url += "/" + quote(item["id"], safe="")
            headers["If-Match"] = item["etag"]
            data = None
            if delete:
                method = "DELETE"
                prompt = "Delete " + label(item)
            else:
                method = "PATCH"
                if new_name:
                    data = {"summary": new_name}
                else:
                    timed = "dateTime" in item["start"]
                    if timed:
                        begins = local(item["start"])
                        ends = local(item["end"])
                        old_length = (ends.timestamp() - begins.timestamp()) / 60
                        if old_length > 1440 or new_all:
                            return "Please change multi-day events or convert event types in Google Calendar."
                        data = span(
                            new_day or begins.date(),
                            new_at or begins.time(),
                            new_length or old_length,
                        )
                    else:
                        if new_at or new_length or not new_day:
                            return "Please give a new date for this all-day event."
                        days = date.fromisoformat(
                            item["end"]["date"]
                        ) - date.fromisoformat(item["start"]["date"])
                        data = {
                            "start": {"date": str(new_day)},
                            "end": {"date": str(new_day + days)},
                        }
                prompt = "Change " + label(item) + " → " + label({**item, **data})
            if item.get("recurringEventId"):
                prompt += " (this occurrence only)"
        host.approve(
            prompt + " on your primary Google Calendar?",
            always=delete
            or "calendar_change" in host.c["confirm"]
            or "api" in host.c["confirm"],
        )
        host.check()
        response = httpx.request(method, url, headers=headers, json=data, timeout=15)
        if response.status_code in (404, 410, 412):
            return "The event changed or disappeared. Please check your calendar and try again."
        if response.status_code == 403:
            return "Google denied the change. Check event ownership and reconnect Calendar in Plugins."
        response.raise_for_status()
        if delete:
            return "Deleted " + label(item)
        saved = response.json()
        if not saved.get("id") or (not create and saved["id"] != item["id"]):
            raise ValueError
        return ("Added " if create else "Updated ") + label(saved)
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return "Calendar change unverified. Check Google Calendar before retrying."
