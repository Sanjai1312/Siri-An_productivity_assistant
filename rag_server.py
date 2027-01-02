"""Siri's on-demand retrieval service. MCP over stdio, no inbound network listener."""

import hashlib
import json
import logging
import re
import sqlite3
import time
from contextlib import closing
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.parse import quote, urlsplit
from xml.etree import ElementTree

import httpx
from mcp.server.fastmcp import FastMCP

import free_search
from store import HOME, safe, settings

server = FastMCP("Siri Research", log_level="WARNING")
logging.getLogger("httpx").setLevel(logging.WARNING)
DB = HOME / "research.sqlite3"
HEADERS = {
    "User-Agent": "SiriResearch/1.0 (https://github.com/Sanjai1312/Siri-An_productivity_assistant)"
}


def get(url, params=None, headers=None):
    with httpx.stream(
        "GET",
        url,
        params=params,
        headers={**HEADERS, **(headers or {})},
        timeout=8,
        follow_redirects=False,
    ) as response:
        response.raise_for_status()
        body = bytearray()
        for chunk in response.iter_bytes(65536):
            body.extend(chunk)
            if len(body) > 1500000:
                raise ValueError("Response too large")
        return bytes(body)


def clean(value):
    return " ".join(unescape(re.sub("<[^>]*>", " ", value or "")).split())


def fetch(kind, query):
    if kind == "news":
        root = ElementTree.fromstring(
            get(
                "https://news.google.com/rss/search",
                {"q": query + " when:7d", "hl": "en-IN", "gl": "IN", "ceid": "IN:en"},
            )
        )
        for item in root.findall("./channel/item")[:35]:
            date = parsedate_to_datetime(item.findtext("pubDate")).date().isoformat()
            yield (
                item.findtext("source") or "Google News",
                item.findtext("link"),
                date + " · " + clean(item.findtext("title")),
            )
    elif kind == "release":
        if not re.fullmatch(r"[\w-]+/[\w.-]+", query) or query.endswith(("/.", "/..")):
            raise ValueError("Use owner/repository")
        data = json.loads(get(f"https://api.github.com/repos/{query}/releases/latest"))
        yield (
            query,
            data["html_url"],
            f"Latest published release of {query} is {data['tag_name']} ({data['published_at']}). "
            + clean(data.get("body"))[:480],
        )
    else:
        data = json.loads(
            get(
                "https://en.wikipedia.org/w/api.php",
                {
                    "action": "query",
                    "generator": "search",
                    "gsrsearch": query,
                    "gsrlimit": 6,
                    "prop": "extracts",
                    "exintro": 1,
                    "explaintext": 1,
                    "exlimit": 6,
                    "format": "json",
                    "formatversion": 2,
                },
            )
        )
        if "error" in data:
            raise ValueError("Lookup failed")
        for page in sorted(
            data.get("query", {}).get("pages", []), key=lambda x: x["index"]
        ):
            yield (
                page["title"],
                "https://en.wikipedia.org/wiki/"
                + quote(page["title"].replace(" ", "_")),
                clean(page.get("extract")),
            )


def office_passages(rows):
    for title, url, body in rows:
        relevant = [
            s
            for s in re.split(r"(?<=[.!?])\s+", body)
            if re.search(
                r"\b(?:currently|current|incumbent|since|serves as|serving as)\b",
                s,
                re.IGNORECASE,
            )
        ]
        yield title, url, " ".join(relevant) or body


def rank(rows, query):
    """Score sentence groups with SQLite FTS5 BM25, keeping distinct source URLs."""
    terms = list(dict.fromkeys(re.findall(r"\w+", query.lower())))[:20]
    if not terms:
        return []
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute(
            "CREATE VIRTUAL TABLE passages USING fts5(title, url UNINDEXED, excerpt)"
        )
        for title, url, body in rows:
            if not url or urlsplit(url).scheme != "https" or len(url) > 850 or not body:
                continue
            part = ""
            for line in re.split(r"(?<=[.!?])\s+", body[:3500]):
                if part and len(part) + len(line) > 540:
                    db.execute(
                        "INSERT INTO passages VALUES (?,?,?)", (title[:120], url, part)
                    )
                    part = ""
                part = (part + " " + line[:560]).strip()
            if part:
                db.execute(
                    "INSERT INTO passages VALUES (?,?,?)", (title[:120], url, part)
                )
        sources = {}
        # Keep the lead paragraph of an exact encyclopedia match.
        for title, url, excerpt in db.execute("SELECT * FROM passages ORDER BY rowid"):
            if title.casefold() == query.casefold() and url.startswith(
                "https://en.wikipedia.org/wiki/"
            ):
                sources[url] = {"title": title, "url": url, "excerpt": excerpt}
                break
        for title, url, excerpt in db.execute(
            "SELECT * FROM passages WHERE passages MATCH ? ORDER BY bm25(passages,3,0,1),rowid",
            (" OR ".join('"' + w + '"' for w in terms),),
        ):
            sources.setdefault(url, {"title": title, "url": url, "excerpt": excerpt})
            if len(sources) == 4:
                break
        return list(sources.values())


@server.tool()
def retrieve(query: str, kind: str = "web") -> str:
    """Find public evidence for web, wiki, news, current events, office holders, or a GitHub release."""
    query = " ".join(query.split())
    if safe(query) != query or any(k in query for k in free_search.keys().values()):
        raise ValueError("Remove credentials from the query")
    if (
        kind not in ("web", "wiki", "news", "release", "current", "office")
        or not 1 <= len(query) <= 300
    ):
        raise ValueError("Invalid source or query length")
    if {"mcp", "research", "api"}.intersection(settings()["disabled"]):
        raise PermissionError("Research disabled")
    provider = kind
    if kind in ("web", "office", "current"):
        for name, rows in free_search.candidates(query, kind != "web"):
            try:
                sources = rank(((clean(t), u, clean(b)) for t, u, b in rows), query)
            except (ValueError, TypeError, AttributeError):
                continue
            if sources:
                return json.dumps(
                    {
                        "provider": name,
                        "sources": sources,
                        "cached": False,
                        "fetched": datetime.now(UTC).isoformat(),
                    },
                    ensure_ascii=False,
                )
        provider = "news" if kind == "current" else "wiki"
    key = hashlib.sha256(
        (provider + "\n" + kind + "\n" + query.casefold()).encode()
    ).hexdigest()
    now = int(time.time())
    with closing(sqlite3.connect(DB)) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS evidence(id TEXT PRIMARY KEY, fetched INTEGER, data TEXT)"
        )
        db.execute("DELETE FROM evidence WHERE fetched < ?", (now - 86400,))
        try:
            terms = query
            if kind in ("office", "current") and provider != "web":
                # Headline search works best with topic words, not spoken questions.
                terms = re.sub(
                    r"\b(?:what|who|how|where|when|why|which|is|are|has|have|did|does|"
                    r"tell me|show me|give me|name|the|a|an|latest|current|currently|"
                    r"today|yesterday|recently|right now|this week|happening|happened|"
                    r"updates?|announced|newest|recent|about|on|with|in|for)(?:['’]s)?\b",
                    " ",
                    query,
                    flags=re.IGNORECASE,
                )
                terms = " ".join(terms.strip(" ?!.,").split()) or query
            if provider == "wiki":
                terms = re.sub(
                    r"^(?:what (?:is|are|was)|who (?:is|was)|explain|tell me about) (?:the |an? )?",
                    "",
                    terms,
                    flags=re.IGNORECASE,
                ).strip(" ?.!")
            rows = fetch(provider, terms)
            if kind == "office" and provider == "wiki":
                rows = office_passages(rows)
            if kind == "current" and provider == "news":
                # Rank recent matching headlines ahead of older ones and unrelated hits.
                words = set(re.findall(r"\w+", terms.casefold())) - {
                    "of",
                    "and",
                    "to",
                    "at",
                    "is",
                }
                matches = []
                for title, url, body in rows:
                    overlap = words.intersection(re.findall(r"\w+", body.casefold()))
                    if (
                        overlap
                        and url
                        and url.startswith("https://")
                        and len(url) <= 850
                    ):
                        matches.append((len(overlap), body[:10], title, url, body))
                sources = [
                    {"title": title[:120], "url": url, "excerpt": body[:560]}
                    for _, _, title, url, body in sorted(matches, reverse=True)[:4]
                ]
            else:
                sources = rank(rows, terms)
        except (
            httpx.HTTPError,
            ValueError,
            KeyError,
            TypeError,
            ElementTree.ParseError,
        ):
            row = db.execute("SELECT data FROM evidence WHERE id=?", (key,)).fetchone()
            if row:
                return json.dumps(
                    dict(json.loads(row[0]), cached=True), ensure_ascii=False
                )
            return json.dumps(
                {"provider": provider, "unavailable": True, "sources": []}
            )
        data = json.dumps(
            {
                "provider": provider,
                "cached": False,
                "fetched": datetime.fromtimestamp(now, UTC).isoformat(),
                "sources": sources,
            },
            ensure_ascii=False,
        )
        if sources:
            db.execute(
                "INSERT OR REPLACE INTO evidence VALUES(?,?,?)", (key, now, data)
            )
            db.execute(
                "DELETE FROM evidence WHERE id NOT IN (SELECT id FROM evidence ORDER BY fetched DESC LIMIT 100)"
            )
        return data


@server.tool()
def research_status() -> str:
    """List public sources and cache policy without querying the network."""
    return json.dumps(
        {
            "web": "Tavily Basic → Exa Auto → Wikipedia or Google News",
            "month_utc": free_search.month(),
            "local_budgets": free_search.status(),
            "news": "Google News India headlines",
            "release": "GitHub",
            "offline_fallback_hours": 24,
        }
    )


if __name__ == "__main__":
    server.run()
