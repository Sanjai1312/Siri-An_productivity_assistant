"""Read and filter the primary Google Calendar using laptop-local dates."""

import os
import re
from datetime import date, datetime, time, timedelta
from time import sleep

import httpx
from google.auth.exceptions import RefreshError, TransportError

import google_link
from integrations import APIError, get

ENDPOINT = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
PERIOD = (
    r"(?:today|yesterday|tomorrow|day after tomorrow|(?:last|this|next) (?:week|month))"
)
EXAM = r"\b(?:exams?|examinations?|mid[ -]?terms?|finals|semester tests?)\b"
RELATED = r"\b(?:practicals?|viva(?: voce)?|assessments?|quizzes|quiz)\b"


def period_request(text):
    periods = re.findall(rf"\b{PERIOD}\b", text)
    if len(periods) != 1:
        return None
    period = periods[0]
    question = re.sub(rf"\b{period}(?:'s)?\b", " ", text)
    question = " ".join(question.replace(",", " ").split())
    question = re.sub(
        r"^(?:check|search|look (?:at|in)) (?:my |the )?(?:google )?calendar(?: for)?(?: and)?\b",
        "",
        question,
    ).strip()
    question = re.sub(
        r" (?:in|on|from) (?:my |the )?(?:google )?calendar$", "", question
    )
    question = re.sub(r" (?:on|for|in|during)$", "", question)
    if not question and "calendar" in text:
        return ["google_schedule", period]
    if re.fullmatch(
        r"(?:(?:what(?:'s| is) on|show(?: me)?|list|check|read|tell me|what are|what) )?"
        r"(?:my |the )?(?:(?:google )?calendar(?: events)?|schedule|agenda|events)"
        r"|what (?:do|did|will) i have(?: scheduled)?",
        question,
    ):
        return ["google_schedule", period]
    match = re.fullmatch(
        r"(?:(?:do|did|will|would) i have |(?:have|had) i got |(?:is|are|was|were) there |"
        r"when (?:is|are|was|were)|what(?: are| were| is)?|which|show(?: me)?|check|list|find|any)?"
        r"\s*(?:(?:an?|any|my|the|upcoming|all|scheduled) )*"
        r"(exams?|examinations?|practicals?|classes|lectures?|meetings?|appointments?|interviews?|deadlines?|quizzes|tests?)"
        r"(?: (?:scheduled|planned|do i have|did i have|will i have))?",
        question,
    )
    if match:
        term = match[1]
        if term.startswith("exam"):
            term = "exam"
        return ["google_schedule", period, term]
    if "calendar" in text:
        search = re.fullmatch(
            r"(?:find |show |search for |do i have |did i have )?([\w -]{2,60})",
            question,
        )
        if search and re.match(
            r"^(?:check|find|show|search|do i have|did i have)\b", text
        ):
            return ["google_schedule", period, search[1].strip()]


def request(text):
    text = re.sub(r"\s+", " ", text.lower().replace("’", "'").strip(" .,!?"))
    text = re.sub(r"^(?:hey )?(?:siri|nova)[, ]+", "", text)
    text = re.sub(r"\bcalend[ae]r\b", "calendar", text)
    text = re.sub(r"^(?:(?:can|could|would) you |please )+", "", text)
    text = re.sub(r" please$", "", text)
    if step := period_request(text):
        return step
    if re.fullmatch(
        r"(?:open|launch|start|show)(?: me)? (?:my |the )?google calendar(?: in opera(?: gx)?)?",
        text,
    ):
        return ["open_site", "https://calendar.google.com"]
    day = r"(?:today|tomorrow)(?:'s|s)?"
    noun = r"(?:(?:google )?calendar(?: (?:schedule|events|meetings))?|schedule|events|meetings|appointments|agenda)"
    action = r"(?:check|show(?: me)?|read(?: me)?|list|open|tell me|what(?:'s| is| are)(?: on)?|what do i have(?: on)?)"
    query = re.sub(r" (?:in|on|from) (?:my |the )?google calendar$", "", text)
    if not re.fullmatch(
        rf"(?:{action} )?(?:my |the )?(?:{day} )?{noun}(?: (?:for |on )?{day})?"
        rf"|what do i have (?:scheduled )?(?:for )?{day}",
        query,
    ):
        return None
    if not ("google calendar" in text or re.search(day, text) or "calendar" in query):
        return None
    if "tomorrow" in text and "today" in text:
        return None
    return ["google_schedule", "tomorrow" if "tomorrow" in text else "today"]


def day_items(day, token, check, *, editing=False, until=None, descriptions=False):
    params = {
        "timeMin": datetime.combine(day, time.min).astimezone().isoformat(),
        "timeMax": datetime.combine(until or day + timedelta(days=1), time.min)
        .astimezone()
        .isoformat(),
        "singleEvents": "true",
        "orderBy": "startTime",
        "fields": "nextPageToken,items(status,summary,start,end)",
    }
    if descriptions:
        params["fields"] = "nextPageToken,items(status,summary,description,start,end)"
    if editing:
        params["fields"] = (
            "nextPageToken,items(id,etag,status,summary,start,end,organizer(self),attendees(email),attendeesOmitted,recurringEventId,eventType,locked)"
        )
    while True:
        check()
        data = get(ENDPOINT, params.copy(), {"Authorization": "Bearer " + token})
        if not isinstance(data, dict) or not isinstance(data.get("items"), list):
            raise TypeError("Incomplete calendar response")
        for item in data["items"]:
            if item.get("status") == "cancelled":
                continue
            yield item
        if not data.get("nextPageToken"):
            return
        params["pageToken"] = data["nextPageToken"]


def bounds(when, today):
    if not re.fullmatch(PERIOD, when):
        raise ValueError(
            "Use today, tomorrow, yesterday, or this, last or next week or month."
        )
    if when.endswith("month"):
        offset = {"last": -1, "this": 0, "next": 1}[when.split()[0]]
        index = today.year * 12 + today.month - 1 + offset
        day = date(index // 12, index % 12 + 1, 1)
        return day, date((index + 1) // 12, (index + 1) % 12 + 1, 1)
    if when.endswith("week"):
        offset = {"last": -7, "this": 0, "next": 7}[when.split()[0]]
        day = today + timedelta(days=offset - today.weekday())
        return day, day + timedelta(days=7)
    day = today + timedelta(
        days={"yesterday": -1, "today": 0, "tomorrow": 1, "day after tomorrow": 2}[when]
    )
    return day, day + timedelta(days=1)


def matches(item, term):
    if not term:
        return "event"
    title = item.get("summary") or ""
    if term == "exam":
        if re.match(r"^reminder\s*[:\-]", title, re.IGNORECASE):
            return None
        content = title + " " + (item.get("description") or "")
        if re.search(EXAM, content, re.IGNORECASE):
            return "event"
        if re.search(RELATED, title, re.IGNORECASE):
            return "possible"
        return None
    word = {"classes": "class", "quizzes": "quiz"}.get(term, term.removesuffix("s"))
    pattern = r"\b" + re.escape(word) + r"(?:s|es|zes)?\b"
    return "event" if re.search(pattern, title, re.IGNORECASE) else None


def format_row(item, day, multiple):
    start = item["start"]
    if start.get("date"):
        start_day = date.fromisoformat(start["date"])
        when = "All day"
    else:
        begins = datetime.fromisoformat(start["dateTime"]).astimezone()
        ends = datetime.fromisoformat(item["end"]["dateTime"]).astimezone()
        start_day = begins.date()
        when = (
            "Midnight" if not multiple and start_day < day else begins.strftime("%H:%M")
        )
        when += " to " + (
            ends.strftime("%b %d %H:%M")
            if multiple and ends.date() != start_day
            else "midnight"
            if not multiple and ends.date() > day
            else ends.strftime("%H:%M")
        )
    title = " ".join((item.get("summary") or "Untitled event").split())
    prefix = start_day.strftime("%a, %b %d · ") if multiple else ""
    return f"{prefix}{when} · {title}"


def events(day, token, check, until=None, term=""):
    rows, possible = [], []
    for item in day_items(day, token, check, until=until, descriptions=term == "exam"):
        kind = matches(item, term)
        if kind:
            target = possible if kind == "possible" else rows
            target.append(
                format_row(item, day, bool(until and until - day > timedelta(days=1)))
            )
    if term == "exam" and not rows:
        rows.append(
            "No events explicitly marked as exams on your primary Google Calendar."
        )
    elif term and not rows:
        rows.append(f"No matching events for “{term}” on your primary Google Calendar.")
    if possible:
        rows.extend(["Possible matches (not confirmed as exams)", *possible])
    return rows


def read_schedule(agent, day, until, term, linked, token):
    # Retry only reads. Discard partial pages and start over to avoid duplicate rows.
    refresh = False
    refreshed = False
    for attempt in range(3):
        agent.check()
        try:
            if linked:
                token = (
                    google_link.token(force_refresh=True)
                    if refresh
                    else google_link.token()
                )
                refresh = False
            if not token:
                return (
                    None,
                    "Google Calendar is disconnected. Connect Google in Plugins.",
                )
            return events(day, token, agent.check, until, term), None
        except APIError as exc:
            if exc.status == 401:
                if linked and not refreshed and attempt < 2:
                    refresh = refreshed = True
                    continue
                return (
                    None,
                    "Google rejected Calendar access. Reconnect Google in Plugins.",
                )
            if exc.status == 403:
                return (
                    None,
                    "Google denied the calendar request (403). Check Calendar permissions and API access.",
                )
            if exc.status == 429:
                return (
                    None,
                    "Google Calendar is rate-limiting requests. Try again shortly.",
                )
            if exc.status not in (408, 500, 502, 503, 504):
                return None, f"Google Calendar returned HTTP {exc.status}."
            reason = f"Google Calendar is temporarily unavailable (HTTP {exc.status})."
        except RefreshError as exc:
            if not exc.retryable:
                return (
                    None,
                    "Google could not renew Calendar access. Reconnect Google in Plugins.",
                )
            reason = "Google’s sign-in service is temporarily unavailable."
        except (httpx.TransportError, TransportError):
            reason = "I couldn't reach Google Calendar. Check the internet connection and try again."
        except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
            reason = "I couldn't read the calendar data returned for this date range."
        if attempt < 2:
            sleep(0.5 * (attempt + 1))
    return None, reason


def schedule(agent, when, term=""):
    day, until = bounds(when, date.today())
    label = day.strftime("%A, %B %d")
    if when.endswith("month"):
        label = day.strftime("%B %Y")
    elif when.endswith("week"):
        label = (
            day.strftime("%b %d")
            + " – "
            + (until - timedelta(days=1)).strftime("%b %d, %Y")
        )
    token = os.getenv("GOOGLE_CALENDAR_TOKEN")
    linked = google_link.FILE.exists()
    if (token or linked) and "api" not in agent.c["disabled"]:
        if "api" in agent.c["confirm"]:
            agent.approve("Read your primary Google Calendar for " + label + "?")
        rows, reason = read_schedule(agent, day, until, term, linked, token)
        if reason:
            return f"{reason} Schedule unverified for {label}."
        if rows is not None:
            return (
                label
                + "\n"
                + (
                    "\n".join(rows)
                    if rows
                    else "No events on your primary Google Calendar."
                )
            )
    else:
        reason = "I don't have read access to Google Calendar."
    agent.check()
    if {"visit", "open_site"}.intersection(agent.c["disabled"]):
        return f"{reason} Browser access is disabled. Schedule unverified."
    if {"visit", "open_site"}.intersection(agent.c["confirm"]):
        agent.approve("Open Google Calendar for " + label + "?")
    view = when.split()[-1] if when.endswith(("week", "month")) else "day"
    url = f"https://calendar.google.com/calendar/u/0/r/{view}/{day.year}/{day.month}/{day.day}"
    agent.browser.personal(url)
    return f"{reason} Please check {label} in the browser. Schedule unverified."
