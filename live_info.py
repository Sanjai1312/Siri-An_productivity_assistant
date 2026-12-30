"""Direct local calendar and live weather queries."""

import re
from datetime import datetime, timedelta, timezone

import httpx


def request(text, city):
    text = " ".join(text.replace("’", "'").lower().split()).strip(",.?! ")
    text = re.sub(
        r"^(?:(?:can|could|would) you |please |(?:tell|show|give) me |check )+",
        "",
        text,
    )
    text = re.sub(r",? please$", "", text)
    text = re.sub(r"^(?:what(?:'s|s| is| will be)?|which|how(?:'s|s| is)) ", "", text)
    text = re.sub(r"\b(tomorrow|today|yesterday)(?:'s|s)\b", r"\1", text)
    text = re.sub(r"\b(?:the|current|local|right now|now)\b", "", text)
    text = " ".join(text.split())
    text = re.sub(
        r"^(?:it like outside|how hot is it|how cold is it)\b", "weather", text
    )
    text = re.sub(r"^will (?:the )?weather be(?: like)?\b", "forecast", text)
    period = re.search(r"\b(today|yesterday|tomorrow|day after tomorrow)\b", text)
    day = period[1] if period else "today"
    if period:
        text = " ".join((text[: period.start()] + " " + text[period.end() :]).split())
    text = re.sub(r"^(?:is |for )?(day|date) (?:is it|is|of|for|on)$", r"\1", text)
    if re.fullmatch(
        r"(?:day(?: of (?:week|month))?|date|(?:day|date|time)(?:,? (?:and )?(?:day|date|time)){1,2})(?: is it| it is| will it be| was it| is| will be| was| of| for| on)?",
        text,
    ) or (not text and period):
        return ["local_date", day, "time" in text]
    text = re.sub(r"^is it raining\b", "raining", text)
    text = re.sub(
        r"^(?:(?:does |is |will )?rain (?:be )?(?:possible|likely|expected|coming)"
        r"|(?:can|could|might|will|does) it rain|is it (?:going|likely|possible) to rain"
        r"|(?:is there |are there |are |will there be )?(?:a |any )?(?:chance|chances|possibility|probability) (?:of |for )?rain(?:ing)?"
        r"|is there (?:any )?rain|will there be rain|how likely is (?:it to )?rain)\b",
        "rain",
        text,
    )
    text = re.sub(r"^weather (?:is|will be|be like) ", "weather ", text)
    match = re.fullmatch(
        r"(?:my )?(weather(?: forecast| report| conditions)?|forecast|temperature|wind speed|wind|humidity|raining|rain)(?: like| outside)?(?: (?:in |at |for |of )?([^0-9?!:;/]{1,75}))?",
        text,
    )
    if not match:
        return None
    location = (match[2] or "").strip(" ,")
    if location in (
        "here",
        "near me",
        "my location",
        "my area",
        "my city",
        "outside",
        "for",
        "in",
        "like",
        "at my location",
        "around me",
    ):
        location = ""
    if re.search(
        r"\b(?:and|then|this|next|last|tonight|week|morning|evening|afternoon|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b",
        location,
    ):
        return ["weather", city, "unsupported"]
    if match[1] in ("rain", "raining"):
        when = "now" if match[1] == "raining" and day == "today" else day
        return ["weather", location or city, "rain " + when]
    forecast = "forecast" in match[1] or day != "today"
    return ["weather", location or city, day if forecast else "current"]


def local_date(day="today", include_time=False):
    now = datetime.now()
    target = now + timedelta(
        days={"today": 0, "tomorrow": 1, "yesterday": -1, "day after tomorrow": 2}[day]
    )
    result = f"{day.capitalize()} is {target:%A, %B} {target.day}, {target.year}."
    if day == "yesterday":
        result = result.replace(" is ", " was ")
    if include_time:
        result += " It's " + now.strftime("%I:%M %p").lstrip("0") + "."
    return result


def conditions(code):
    if code in (0, 1, 2, 3):
        return ("clear", "mostly clear", "partly cloudy", "overcast")[code]
    for group, name in [
        ((45, 48), "fog"),
        ((51, 53, 55), "drizzle"),
        ((56, 57), "freezing drizzle"),
        ((61, 63, 65), "rain"),
        ((66, 67), "freezing rain"),
        ((71, 73, 75, 77), "snow"),
        ((80, 81, 82), "rain showers"),
        ((85, 86), "snow showers"),
        ((95, 96, 99), "thunderstorms"),
    ]:
        if code in group:
            return name
    raise ValueError("Missing weather conditions")


def rain_report(data, place, now, period):
    current = data["current"]
    if period == "now":
        amount = current["rain"] + current["showers"]
        description = "No rain reported" if amount == 0 else f"{amount:g} mm of rain"
        return (
            f"{place} at {current['time'][-5:]} local time. {description} according to Open-Meteo.",
            f"Open-Meteo reports {amount:g} mm of rain and showers for the latest interval at {place}. Conditions can vary across the area.",
        )
    date = now.date() + timedelta(
        days={"today": 0, "tomorrow": 1, "day after tomorrow": 2}[period]
    )
    hourly = data["hourly"]
    candidates = []
    for i, raw in enumerate(hourly["time"]):
        end = datetime.fromisoformat(raw)
        start = end - timedelta(hours=1)
        # Open-Meteo timestamps refer to the hour ending at that time.
        if start.date() != date or end <= now.replace(tzinfo=None):
            continue
        chance = hourly["precipitation_probability"][i]
        if chance is None or not 0 <= chance <= 100:
            continue
        candidates.append((chance, start, end, i))
    if not candidates:
        raise ValueError("No upcoming precipitation forecast")
    chance, start, end, _ = max(candidates, key=lambda row: row[0])
    window = f"{start:%H:%M} to {end:%H:%M}"
    amount = sum(hourly["rain"][i] + hourly["showers"][i] for _, _, _, i in candidates)
    if chance == 0:
        answer = f"Rain looks unlikely {period} at {place}. The highest hourly precipitation chance is 0%."
    else:
        outlook = "Rain is possible" if amount > 0 else "Precipitation is possible"
        answer = f"{outlook} {period} at {place}. The highest precipitation chance is {chance:g}% from {window} local time."
    reason = (
        f"Open-Meteo predicts {amount:g} mm of rain at {place} over the hours checked on {date:%b %d}. "
        f"The {chance:g}% is the chance of precipitation from {window} only."
    )
    return answer, reason


def weather(get, city, period="current", places=None, explain=None):
    rain = period.startswith("rain ")
    if rain:
        period = period[5:]
        if period == "now":
            period = "current"
    if period not in ("current", "today", "tomorrow", "day after tomorrow"):
        return "Weather unverified. Ask for current conditions or a forecast for today, tomorrow or the day after."
    if not city.strip():
        return (
            "Weather unverified. Please name a city, for example, weather in Chennai."
        )
    try:
        loc = (places or {}).get(city.casefold())
        if not loc:
            name, _, region = city.partition(",")
            hits = get(
                "https://geocoding-api.open-meteo.com/v1/search",
                {"name": name.strip(), "count": 10},
            ).get("results", [])
            region = region.strip().casefold()
            loc = next(
                (
                    h
                    for h in hits
                    if not region
                    or region
                    in [
                        str(h.get(k, "")).casefold()
                        for k in ("country", "admin1", "country_code")
                    ]
                ),
                None,
            )
            if not loc:
                return "Weather unverified. I couldn't find that place. Try the city and country."
        place = loc["name"]
        if loc.get("country"):
            place += ", " + loc["country"]
        data = get(
            "https://api.open-meteo.com/v1/forecast",
            {
                "latitude": loc["latitude"],
                "longitude": loc["longitude"],
                "timezone": "auto",
                "current": "temperature_2m,weather_code,wind_speed_10m,rain,showers,relative_humidity_2m",
                **(
                    {"hourly": "precipitation_probability,rain,showers"} if rain else {}
                ),
                "daily": "temperature_2m_max,temperature_2m_min,weather_code,precipitation_probability_max,wind_speed_10m_max,relative_humidity_2m_mean",
                "forecast_days": 4 if rain else 3,
            },
        )
        zone = timezone(timedelta(seconds=data["utc_offset_seconds"]))
        now = datetime.now(zone)
        current = data["current"]
        stamp = datetime.fromisoformat(current["time"]).replace(tzinfo=zone)
        if not -timedelta(minutes=5) <= now - stamp <= timedelta(minutes=60):
            return "Weather unverified. Open-Meteo didn't return a recent update."
        if rain:
            answer, reason = rain_report(
                data, place, now, "now" if period == "current" else period
            )
            if explain:
                explain(reason)
            return answer
        daily = data["daily"]
        offset = {"current": 0, "today": 0, "tomorrow": 1, "day after tomorrow": 2}[
            period
        ]
        date = now.date() + timedelta(days=offset)
        i = daily["time"].index(date.isoformat())
        if period == "current":
            info = f"{conditions(current['weather_code']).capitalize()}, {current['temperature_2m']:g}°C, wind {current['wind_speed_10m']:g} km/h"
            if current.get("relative_humidity_2m") is not None:
                info += f", humidity {current['relative_humidity_2m']:g}%"
            return f"{place} at {stamp:%H:%M} local time. {info}. Open-Meteo."
        info = f"{conditions(daily['weather_code'][i])}, {daily['temperature_2m_min'][i]:g} to {daily['temperature_2m_max'][i]:g}°C"
        chance = daily["precipitation_probability_max"][i]
        if chance is not None:
            info += f", {chance:g}% chance of precipitation"
        if (
            daily.get("wind_speed_10m_max")
            and daily["wind_speed_10m_max"][i] is not None
        ):
            info += f", peak wind {daily['wind_speed_10m_max'][i]:g} km/h"
        if (
            daily.get("relative_humidity_2m_mean")
            and daily["relative_humidity_2m_mean"][i] is not None
        ):
            info += f", average humidity {daily['relative_humidity_2m_mean'][i]:g}%"
        return f"{place}, {date:%A, %b %d}. Forecast is {info}. Open-Meteo."
    except (
        httpx.HTTPError,
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        AttributeError,
        OverflowError,
    ):
        return "Weather unverified. I couldn't get fresh data from Open-Meteo. Please try again."
