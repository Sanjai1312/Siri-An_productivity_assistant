"""Siri's Android specialist. Local TwinDesk AI agents MCP only."""

import hmac
import json
import os
import re
import secrets
from pathlib import Path

import httpx

from chats import seal, unseal
from store import HOME

KEY = HOME / "twindesk-agent.dpapi"
VERSION = "2026-07-28"
PATTERNS = {
    "connect": r"(?:connect|pair) twindesk",
    "devices": r"(?:list|show) (?:my )?(?:twindesk devices|connected phones)",
    "status": r"(?:(?:check|show|what is|what's) )?(?:my )?(?:android|phone)(?:'s)? (?:battery(?: level)?|status)",
    "notifications": r"(?:show|read|check) (?:my )?(?:android|phone) notifications",
    "calls": r"(?:show|read|check) (?:my )?(?:phone )?missed calls",
    "media": r"(play|pause|next|previous)(?: music| media| track)? on (?:my )?(?:phone|android)",
    "apps": r"open (.{1,60}?) on (?:my )?(?:android|phone)",
    "ring": r"(ring|find|stop ringing) my (?:phone|android)",
    "torch": r"turn (on|off) (?:my )?(?:phone|android) (?:torch|flashlight)",
    "copy": r"copy to (?:my )?(?:phone|android)[ :]+(.{1,2000})",
    "file": r"send file (.{1,500}) to (?:my )?(?:phone|android)",
}


def request(text):
    t = re.sub(r"^(?:hey siri[, ]+|please )+", "", text.strip(), flags=re.IGNORECASE)
    for key, pattern in PATTERNS.items():
        m = re.fullmatch(
            pattern, t if key == "copy" else t.rstrip("?.!"), re.IGNORECASE
        )
        if m:
            return ["mobile", key, m[1] if m.groups() else ""]
    return None


def discovery():
    root = Path(os.environ["APPDATA"])
    files = [
        x
        for x in [
            root / folder / "plugin-data/ai-agents/server.json"
            for folder in ("TwinDesk", "MacShare")
        ]
        if x.is_file()
    ]
    if len(files) != 1:
        raise ValueError(
            "Open TwinDesk, install and enable AI agents, then select Let an agent ask to be added."
        )
    return files[0]


class Link:
    def __init__(self, server, keyfile):
        data = json.loads(server.read_text("utf8"))
        port = data["port"]
        if type(port) != int or not 1 <= port <= 65535:
            raise ValueError("Invalid TwinDesk port")
        self.url = f"http://127.0.0.1:{port}"
        nonce = secrets.token_hex(16)
        response = httpx.get(
            self.url + "/hello", params={"n": nonce}, trust_env=False, timeout=3
        )
        proof = hmac.digest(
            data["key"].encode(), f"twindesk-agents {nonce}".encode(), "sha256"
        ).hex()
        if not hmac.compare_digest(
            proof, response.raise_for_status().json().get("proof", "")
        ):
            raise ValueError("TwinDesk identity check failed.")
        if not keyfile.exists():
            with keyfile.open("xb") as f:
                f.write(seal(secrets.token_hex(32)))
        self.token = unseal(keyfile.read_bytes())

    def call(self, tool, **args):
        headers = {
            "Authorization": "Bearer " + self.token,
            "X-TwinDesk-Agent": "Siri",
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": VERSION,
            "Mcp-Method": "tools/call",
            "Mcp-Name": tool,
        }
        msg = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": tool,
                "arguments": args,
                "_meta": {
                    "io.modelcontextprotocol/protocolVersion": VERSION,
                    "io.modelcontextprotocol/clientCapabilities": {},
                    "io.modelcontextprotocol/clientInfo": {
                        "name": "Siri",
                        "version": "1.0",
                    },
                },
            },
        }
        r = httpx.post(
            self.url + "/mcp", headers=headers, json=msg, timeout=65, trust_env=False
        )
        if r.status_code == 401:
            raise ValueError(
                "In TwinDesk AI agents, select Let an agent ask to be added, then say connect TwinDesk."
            )
        r.raise_for_status()
        if "text/event-stream" in r.headers.get("content-type", ""):
            reply = next(
                (
                    v
                    for line in r.text.splitlines()
                    if line.startswith("data:")
                    and (v := json.loads(line[5:])).get("id") == 1
                ),
                {},
            )
        else:
            reply = r.json()
        result = reply.get("result", {})
        if result.get("isError") or "structuredContent" not in result:
            raise ValueError(
                "TwinDesk did not complete this request. Check pairing, permissions and Activity. No retry."
            )
        return result["structuredContent"]


def run(host, key, value):
    host.check_enabled("mcp")
    try:
        return operate(host, Link(discovery(), KEY), key, value)
    except httpx.HTTPError as exc:
        raise ValueError(
            "TwinDesk connection interrupted. Check Activity before repeating an action."
        ) from exc


def operate(host, link, key, value):
    def call(name, **args):
        host.check()
        return link.call(name, **args)

    if key == "connect":
        reply = call("connect")
        if not reply.get("connected"):
            return f"Compare code {reply['code']} with the TwinDesk prompt. If it matches, choose Add, then ask for phone status."
    phones = [
        d
        for d in call("devices")["devices"]
        if d.get("os") == "android" and d.get("id")
    ]

    def status(d):
        name = d.get("name", "Android")
        if "battery" not in d:
            return f"{name} connected · battery unavailable"
        return f"{name} connected · {d['battery']}%" + (
            " · charging" if d.get("charging") else ""
        )

    if not phones:
        return "Android connection unverified. Pair your phone in TwinDesk and keep its app open."
    if key in ("status", "devices", "connect"):
        return "\n".join(map(status, phones))
    if len(phones) != 1:
        raise ValueError(
            "More than one Android phone. Select one device for Siri in TwinDesk AI agents."
        )
    d = phones[0]

    def act(tool, **args):
        return call(tool, device=d["id"], **args)

    if key in ("notifications", "calls"):
        payload = (
            act("notifications_read", limit=10)
            if key == "notifications"
            else act("calls_read", missed=True, limit=10)
        )
        if key == "notifications":
            return (
                "\n".join(
                    f"{x['app']} · {x['title']}  {x['text']}" for x in payload["items"]
                )
                or "No notifications shared."
            )
        return (
            "\n".join(
                f"{x['name'] or x['number']} · {x['at']}"
                for x in payload["items"]
                if str(x["type"]).lower() in ("missed", "3")
            )
            or "No missed calls shared."
        )
    action = value.lower()
    if key == "media":
        result = act("media", action={"previous": "prev"}.get(action, action))
    elif key == "apps":
        items = act("phone_apps", search=value)["items"]
        matches = [x for x in items if x["name"].casefold() == value.casefold()]
        if len(matches) != 1:
            raise ValueError("Use the exact name of one shared Android app.")
        package = matches[0]["id"]
        result = act("phone_apps", open=package)
        if result.get("opened") == package:
            return "TwinDesk accepted the request to open " + value
    elif key == "ring":
        result = act(
            "phone_control", what="stop_ringing" if action == "stop ringing" else "ring"
        )
    elif key == "torch":
        result = act("phone_control", what="torch", on=action == "on")
    elif key == "copy":
        host.approve(
            f"Replace the clipboard on {d['name']} with this text?\n{value}",
            always=True,
        )
        result = act("clipboard_write", text=value)
    elif key == "file":
        f = Path(value.strip('"'))
        if (
            not f.is_absolute()
            or f.drive.startswith("\\\\")
            or not f.is_file()
            or f.is_symlink()
        ):
            raise ValueError("Use the full path of a local file.")
        host.approve(f"Send {f} to {d['name']}?", always=True)
        result = act("send_files", paths=[str(f)])
        if result.get("sending") == 1:
            return "TwinDesk started the transfer. Delivery unverified."
    else:
        raise ValueError("Unsupported phone command")
    if result.get("done") is True or (
        key in ("ring", "torch") and result.get("told") == d.get("name")
    ):
        return "TwinDesk accepted the phone command."
    return "Phone action unverified. Check TwinDesk Activity."
