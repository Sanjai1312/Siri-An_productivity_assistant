"""Free-only public research providers. No billing or account management operations."""

import json
import re
import sqlite3
from contextlib import closing
from datetime import UTC, datetime

import httpx

from store import HOME

KEYS = HOME / "research-keys.bin"
USAGE = HOME / "research-usage.sqlite3"
LIMITS = {"tavily": 1000, "exa": 1400}


def keys():
    import pywintypes
    import win32crypt

    if not KEYS.exists():
        return {}
    try:
        return json.loads(
            win32crypt.CryptUnprotectData(KEYS.read_bytes(), None, None, None, 1)[1]
        )
    except (pywintypes.error, OSError, ValueError):
        return {}


def save_keys(values):
    """Called only after confirmation of free-only accounts in Plugins."""
    import win32crypt

    for name, value in values.items():
        if name not in LIMITS or not re.fullmatch(r"[a-zA-Z0-9_.=-]{12,256}", value):
            raise ValueError("Check the key format.")
    tmp = KEYS.with_suffix(".tmp")
    tmp.write_bytes(
        win32crypt.CryptProtectData(
            json.dumps(values).encode(), "Siri research", None, None, None, 1
        )
    )
    tmp.replace(KEYS)


def month():
    return datetime.now(UTC).strftime("%Y-%m")


def ledger():
    db = sqlite3.connect(USAGE, timeout=2)
    db.execute(
        "CREATE TABLE IF NOT EXISTS budget(provider TEXT, month TEXT, used INTEGER DEFAULT 0, exhausted INTEGER DEFAULT 0, PRIMARY KEY(provider,month))"
    )
    return db


def status():
    configured = keys()
    current = month()
    with closing(ledger()) as db:
        counts = {
            name: (used, blocked)
            for name, used, blocked in db.execute(
                "SELECT provider,used,exhausted FROM budget WHERE month=?", (current,)
            )
        }
    result = {}
    for name, limit in LIMITS.items():
        used, blocked = counts.get(name, (0, 0))
        result[name] = {
            "configured": name in configured,
            "reserved": used,
            "limit": limit,
            "exhausted": bool(blocked or used >= limit),
        }
    return result


def reserve(name, period):
    # Commit before dispatch. A timeout may still consume a provider credit.
    with closing(ledger()) as db, db:
        db.execute(
            "INSERT OR IGNORE INTO budget(provider,month) VALUES(?,?)", (name, period)
        )
        return (
            db.execute(
                "UPDATE budget SET used=used+1 WHERE provider=? AND month=? AND used<? AND exhausted=0",
                (name, period, LIMITS[name]),
            ).rowcount
            == 1
        )


def exhaust(name, period):
    with closing(ledger()) as db, db:
        db.execute(
            "INSERT INTO budget(provider,month,exhausted) VALUES(?,?,1) ON CONFLICT(provider,month) DO UPDATE SET exhausted=1",
            (name, period),
        )


def request(url, headers, payload=None):
    with httpx.stream(
        "GET" if payload is None else "POST",
        url,
        headers=headers,
        json=payload,
        timeout=4,
        follow_redirects=False,
    ) as r:
        r.raise_for_status()
        buf = bytearray()
        for chunk in r.iter_bytes(65536):
            buf.extend(chunk)
            if len(buf) > 1500000:
                raise ValueError("Response too large")
        return json.loads(buf)


def search(name, key, query, fresh):
    period = month()
    if name == "tavily":
        headers = {"Authorization": "Bearer " + key}
        usage = request("https://api.tavily.com/usage", headers)["account"]
        if (
            usage["current_plan"].casefold() not in {"researcher", "free"}
            or usage.get("paygo_usage", 0)
            or usage.get("paygo_limit", 0)
            or not 0 < usage["plan_limit"] <= LIMITS[name]
        ):
            return []
        if usage["plan_usage"] >= usage["plan_limit"]:
            exhaust(name, period)
            return []
        url = "https://api.tavily.com/search"
        payload = {
            "query": query,
            "search_depth": "basic",
            "auto_parameters": False,
            "max_results": 6,
            "include_answer": False,
        }
        if fresh:
            payload["max_age_hours"] = 0
    else:
        # Auto costs $0.007 per request for <=10 hits. No paid extras or deep mode.
        url = "https://api.exa.ai/search"
        headers = {"x-api-key": key}
        payload = {
            "query": query,
            "type": "auto",
            "numResults": 6,
            "contents": {"highlights": True},
        }
        if fresh:
            payload["contents"]["maxAgeHours"] = 0
    if not reserve(name, period):
        return []
    try:
        hits = request(url, headers, payload)["results"]
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code in (402, 432, 433):
            exhaust(name, period)
        raise
    rows = []
    for hit in hits:
        body = hit.get("content") or " ".join(hit.get("highlights") or [])
        date = hit.get("publishedDate") or hit.get("published_date") or ""
        if body and hit.get("url") and hit.get("title"):
            rows.append((hit["title"], hit["url"], (date + " " + body).strip()))
    return rows


def candidates(query, fresh):
    configured = keys()
    if not configured or any(value in query for value in configured.values()):
        return
    try:
        budgets = status()
    except sqlite3.Error:
        return
    for name in LIMITS:
        if name not in configured or budgets[name]["exhausted"]:
            continue
        try:
            rows = search(name, configured[name], query, fresh)
        except (
            httpx.HTTPError,
            sqlite3.Error,
            KeyError,
            TypeError,
            ValueError,
            AttributeError,
        ):
            continue
        if rows:
            yield name, rows
