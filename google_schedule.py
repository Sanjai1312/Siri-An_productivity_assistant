"""Read the primary Google calendar for one laptop-local day."""

import os
import re
from datetime import date, datetime, time, timedelta

import httpx

import google_link
from integrations import get

ENDPOINT = "https://www.googleapis.com/calendar/v3/calendars/primary/events"


def request(text):
    text = re.sub(r"\s+", " ", text.replace("’", "'").strip(" .,!?"))
    text = re.sub(r"\bcalend[ae]r\b", "calendar", text)
    text = re.sub(r"^(?:(?:can|could|would) you |please )+", "", text)
    text = re.sub(r" please$", "", text)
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


def events(day, token, check):
    params = {
        "timeMin": datetime.combine(day, time.min).astimezone().isoformat(),
        "timeMax": datetime.combine(day + timedelta(days=1), time.min)
        .astimezone()
        .isoformat(),
        "singleEvents": "true",
        "orderBy": "startTime",
        "fields": "nextPageToken,items(status,summary,start,end)",
    }
    rows = []
    while True:
        check()
        data = get(ENDPOINT, params.copy(), {"Authorization": "Bearer " + token})
        if not isinstance(data, dict) or not isinstance(data.get("items"), list):
            raise TypeError("Incomplete calendar response")
        for item in data["items"]:
            if item.get("status") == "cancelled":
                continue
            start = item["start"]
            if start.get("date"):
                when = "All day"
            else:
                begins = datetime.fromisoformat(start["dateTime"]).astimezone()
                ends = datetime.fromisoformat(item["end"]["dateTime"]).astimezone()
                when = "Midnight" if begins.date() < day else begins.strftime("%H:%M")
                when += " to " + (
                    "midnight" if ends.date() > day else ends.strftime("%H:%M")
                )
            title = " ".join((item.get("summary") or "Untitled event").split())
            rows.append(f"{when} · {title}")
        if not data.get("nextPageToken"):
            return rows
        params["pageToken"] = data["nextPageToken"]


def schedule(agent, when):
    if when not in ("today", "tomorrow"):
        raise ValueError("Choose today or tomorrow.")
    day = date.today() + timedelta(days=int(when == "tomorrow"))
    label = day.strftime("%A, %B %d")
    token = os.getenv("GOOGLE_CALENDAR_TOKEN")
    linked = google_link.FILE.exists()
    if (token or linked) and "api" not in agent.c["disabled"]:
        if "api" in agent.c["confirm"]:
            agent.approve("Read your primary Google Calendar for " + label + "?")
        try:
            if linked:
                try:
                    token = google_link.token()
                except Exception as exc:
                    raise ValueError("Reconnect Calendar in Plugins") from exc
            if not token:
                raise ValueError("Disconnected")
            rows = events(day, token, agent.check)
        except (httpx.HTTPError, KeyError, ValueError, TypeError):
            reason = "I couldn't read Google Calendar. Reconnect in Plugins."
        else:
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
    url = f"https://calendar.google.com/calendar/u/0/r/day/{day.year}/{day.month}/{day.day}"
    agent.browser.personal(url)
    return f"{reason} Please check {label} in the browser. Schedule unverified."
