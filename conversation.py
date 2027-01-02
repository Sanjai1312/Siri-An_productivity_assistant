"""Short-lived references for read-only follow-ups. Never replay actions."""

import re
from dataclasses import dataclass

import google_schedule
import live_info

DAY = r"day after tomorrow|tomorrow|today|yesterday"
ABOUT = r"^(?:and |also )?(?:(?:how|what) about |(?:do )?(?:the )?same (?:for )?|and )"
WHY = {
    "why",
    "why not",
    "how come",
    "explain",
    "explain why",
    "why is that",
    "how do you know",
    "why do you say that",
    "explain that",
    "why is it so",
}


@dataclass
class Topic:
    step: tuple
    answer: str
    reason: str

    @classmethod
    def from_result(cls, steps, result, reason):
        if len(steps) != 1 or steps[0][0] not in (
            "weather",
            "local_date",
            "google_schedule",
            "local_time",
        ):
            return None
        step = tuple(steps[0])
        if step[0] == "google_schedule":
            # Carry only the requested range and filter, never event details.
            result = ""
        return cls(step, result, reason[1] if reason and step[0] == "weather" else "")

    def reply(self, text):
        if self.step[0] != "weather":
            return None
        if text in WHY:
            return self.reason or (
                self.answer
                if "unverified" in self.answer
                else "I used the Open-Meteo report for "
                + self.step[1]
                + ". "
                + self.answer
            )
        if self.reason:
            if text in {
                "how much",
                "how much rain",
                "how likely",
                "what percentage",
                "what are the odds",
                "what are the chances",
                "how much is expected",
            }:
                return self.reason
            if text in {
                "when",
                "when exactly",
                "at what time",
                "what time",
                "what time exactly",
                "when will it rain",
                "when is it most likely",
                "what time will it rain",
                "when will it start",
            }:
                if "highest precipitation chance" in self.answer:
                    return (
                        self.answer
                        + " That's the peak chance, not an exact start time."
                    )
                return self.answer

    def resolve(self, text, default_city):
        topic = self.step[0]
        query = re.sub(ABOUT, "", text, count=1).strip()
        query = re.sub(r"^(?:and|also|for) ", "", query)
        query = query.replace("the day after tomorrow", "day after tomorrow")
        if topic == "google_schedule" and re.fullmatch(google_schedule.PERIOD, query):
            return ["google_schedule", query, *self.step[2:]]
        if re.fullmatch(DAY, query):
            if topic == "local_date":
                return ["local_date", query, False]
        if query != text:
            calendar = google_schedule.request(query)
            if calendar and calendar[0] == "google_schedule":
                return calendar
            info = live_info.request(query, default_city)
            if info and (
                topic != "weather"
                or info[0] == "local_date"
                and re.search(r"\b(?:date|day|time)\b", query)
                and not re.fullmatch(DAY, query)
            ):
                return info
        if topic != "weather" or len(self.step) < 3:
            return None
        _, city, period = self.step
        if re.match(
            r"^(?:type|write|dictate|open|close|run|send|search|find|remember|delete|click|press)\b",
            text,
        ):
            return None
        if period == "unsupported":
            return None
        home = bool(
            re.search(r"\b(?:here|near me|my location|my area|my city|home)\b", query)
        )
        query = re.sub(
            r"(?<!is )(?<!are )(?<!be )\b(?:over )?there\b", "", query
        ).strip()
        query = re.sub(r"\b(?:back )?(?:at )?home\b", "here", query)
        query = " ".join(query.split())
        if query in (
            "the chances",
            "the odds",
            "chance of rain",
            "chances",
            "rain chances",
            "rainfall",
        ):
            query = "rain"
        explicit_day = re.search(r"\b(" + DAY + r")\b", query)
        now = bool(re.search(r"\b(?:now|currently|current)\b", query))
        previous_day = period.removeprefix("rain ")
        if previous_day in ("current", "now"):
            previous_day = "today"
        base = default_city if home else city
        # A new metric keeps the location. A short follow-up also keeps the date.
        parsed = live_info.request(query, base)
        if parsed and parsed[0] == "weather":
            if (
                not explicit_day
                and not now
                and previous_day != "today"
                and parsed[2] not in ("unsupported", "rain now")
            ):
                parsed[2] = (
                    "rain " if parsed[2].startswith("rain ") else ""
                ) + previous_day
            return parsed
        rest = re.sub(r"\b(" + DAY + r"|right now|now)\b", "", query).strip()
        if rest in (
            "tonight",
            "this evening",
            "this morning",
            "this afternoon",
            "next week",
        ):
            return ["weather", base, "unsupported"]
        rest = re.sub(r"^(?:in|at|for) ", "", rest).strip()
        if rest and rest not in (
            "here",
            "near me",
            "my location",
            "my area",
            "my city",
        ):
            if not (
                re.match(r"^(in|at|for) ", query)
                or (
                    " " not in rest and re.match(r"^(?:and )?(?:what|how) about ", text)
                )
                or "same in " in text
            ):
                return None
            if not re.fullmatch(
                r"[^\W\d_]+(?:[ ,'-]+[^\W\d_]+){0,3}", rest
            ) or re.search(
                r"\b(?:my|me|you|it|that|this|open|close|type|send|delete|run|press|click|write|scroll|select|paste|play|search|find|browser|opera|chatgpt|calendar|time|day|date|schedule|meeting|events|tomorrow|why|then|and|instead)\b",
                rest,
            ):
                return None
            base = rest
        elif not (explicit_day or home or now or "there" in text.split()):
            return None
        if now:
            period = "rain now" if period.startswith("rain ") else "current"
        elif explicit_day:
            period = ("rain " if period.startswith("rain ") else "") + explicit_day[1]
        return ["weather", base, period]
