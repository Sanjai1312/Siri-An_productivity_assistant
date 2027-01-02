import json
import os
import sys
import time

import httpx

from store import BASE, HOME


class APIError(ValueError):
    def __init__(self, status):
        self.status = status
        super().__init__(f"API returned HTTP {status}")


def get(url, params=None, headers=None):
    for i in range(2):
        r = httpx.get(url, params=params, headers=headers, timeout=12)
        if r.status_code == 429 and i == 0:
            wait = r.headers.get("retry-after", "2")
            if wait.isdigit() and int(wait) <= 5:
                time.sleep(int(wait))
                continue
        if not r.is_success:
            raise APIError(r.status_code)
        d = r.json()
        if not isinstance(d, (dict, list)):
            raise ValueError("Expected JSON object or list")
        return d


def weather(city, period="current", places=None):
    from live_info import weather as lookup

    return lookup(get, city, period, places)


def api(c, name, query=""):
    if name in ("calendar", "mail"):
        route = (
            "me/events?$select=subject,start,end&$top=10"
            if name == "calendar"
            else "me/messages?$select=subject,receivedDateTime&$top=10"
        )
        d = get(
            "https://graph.microsoft.com/v1.0/" + route,
            headers={"Authorization": "Bearer " + os.environ["GRAPH_TOKEN"]},
        )["value"]
    elif name in ("news", "search"):
        from rag_server import retrieve

        if {"api", "research", "mcp"}.intersection(c["disabled"]):
            raise PermissionError("Research disabled")
        return retrieve(query, "news" if name == "news" else "web")
    elif name == "github":
        d = get(
            "https://api.github.com/search/repositories", {"q": query, "per_page": 5}
        )["items"]
    else:
        entry = c["apis"][name]
        if not entry["url"].startswith("https://"):
            raise ValueError("HTTPS required")
        d = get(
            entry["url"],
            {entry.get("param", "q"): query},
            {"Authorization": "Bearer " + os.environ[entry["env"]]}
            if entry.get("env")
            else {},
        )
    return json.dumps(d, ensure_ascii=False)[:6000]


async def invoke(config, tool="", arguments=None):
    from mcp import StdioServerParameters
    from mcp.client.stdio import stdio_client
    from mcp.client.streamable_http import streamable_http_client

    env = None
    research = config.get("builtin") == "research"
    if config.get("builtin"):
        env = {"NOVA_HOME": str(HOME)}
        config = dict(
            command=sys.executable.replace("pythonw.exe", "python.exe"),
            args=[str(BASE / ("rag_server.py" if research else "server.py"))],
        )
    if "url" in config:
        if not config["url"].startswith(("https://", "http://127.0.0.1:")):
            raise ValueError("Invalid server")
        headers = {}
        if config.get("env"):
            value = os.environ.get(config["env"])
            if not value:
                raise ValueError("Set the plugin token variable and restart Siri.")
            headers["Authorization"] = "Bearer " + value
        async with httpx.AsyncClient(
            headers=headers, timeout=20, follow_redirects=False
        ) as client:
            async with streamable_http_client(
                config["url"], http_client=client
            ) as streams:
                return await _call(streams, tool, arguments)
    else:
        transport = stdio_client(
            StdioServerParameters(
                command=config["command"], args=config.get("args", []), env=env
            )
        )
    async with transport as streams:
        return await _call(streams, tool, arguments, limit=32000 if research else 8000)


async def _call(streams, tool, arguments, limit=8000):
    from mcp import ClientSession

    async with ClientSession(*streams[:2]) as session:
        await session.initialize()
        tools = {t.name: t.inputSchema for t in (await session.list_tools()).tools}
        if not tool:
            return json.dumps(tools)
        if tool not in tools:
            raise ValueError("Unknown MCP tool")
        r = await session.call_tool(tool, arguments or {})
        if r.isError:
            raise ValueError("MCP server reported failure")
        return (
            "\n".join(getattr(b, "text", b.type) for b in r.content)[:limit]
            or "Empty MCP result"
        )


def status():
    import psutil

    return f"CPU {psutil.cpu_percent(0.15)}% · memory {psutil.virtual_memory().percent}% · free disk {psutil.disk_usage(BASE.anchor).free / 1e9:.1f} GB"
