"""Ordered cloud slots with per-user Windows credential storage."""

import json
import os

import httpx
import pywintypes
import win32crypt

from store import HOME
from waiting import wait

VAULT = HOME / "llm-keys.dpapi"
SLOTS = tuple(f"{name}_{n}" for name in ("GEMINI", "GROQ") for n in range(1, 4))
ENDPOINTS = {
    "GEMINI": (
        "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "gemini-helium",
    ),
    "GROQ": ("https://api.groq.com/openai/v1/chat/completions", "openai/gpt-oss-20b"),
}


def load():
    if not VAULT.exists():
        return {}
    return json.loads(
        win32crypt.CryptUnprotectData(VAULT.read_bytes(), None, None, None, 1)[1]
    )


def save(keys):
    payload = json.dumps(
        {slot: keys[slot] for slot in SLOTS if keys.get(slot)}
    ).encode()
    blob = win32crypt.CryptProtectData(payload, "Siri model keys", None, None, None, 1)
    tmp = VAULT.with_suffix(".tmp")
    tmp.write_bytes(blob)
    tmp.replace(VAULT)


def configured():
    try:
        keys = load()
    except (OSError, pywintypes.error, ValueError):
        keys = {}
    for slot in SLOTS:
        provider, n = slot.split("_")
        key = (
            keys.get(slot)
            or os.getenv(f"{provider}_API_KEY_{n}")
            or (os.getenv(f"{provider}_API_KEY") if n == "1" else None)
        )
        if key and key.strip():
            yield slot, key.strip()


CUT_OFF = "\n\n(This reply reached the length limit. Ask me to continue for the rest.)"


def cut_off(text):
    """Label a truncated reply, closing any code block so it still displays."""
    text = text.rstrip()
    return text + ("\n```" if text.count("```") % 2 else "") + CUT_OFF


def try_cloud(agent, system, prompt, structured, limit=1200):
    slots = list(configured())
    if not slots:
        return None
    providers = list(dict.fromkeys(s.split("_")[0].title() for s, _ in slots))
    agent.approve(
        "Share this request and its context with "
        + ", then ".join(providers)
        + " for automatic fallback? Up to three attempts per provider.\n"
        + prompt
    )
    for slot, key in slots:
        agent.check()
        name = slot.split("_")[0]
        url, default = ENDPOINTS[name]
        model = agent.c.get(name.lower() + "_model") or default
        body = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0,
            "max_tokens": limit,
        }
        if name == "GROQ" and model.startswith("openai/gpt-oss"):
            body["reasoning_effort"] = "low"
        if structured:
            body["response_format"] = {"type": "json_object"}
        agent.state("RUNNING", "Trying " + slot.replace("_", " "))
        try:
            # Longer replies need longer to arrive. Bind values for the helper thread.
            response = wait(
                agent,
                lambda url=url, key=key, body=body: httpx.post(
                    url,
                    headers={"Authorization": "Bearer " + key},
                    json=body,
                    timeout=httpx.Timeout(10 if limit <= 1200 else 60, connect=4),
                    trust_env=False,
                ),
            )
            response.raise_for_status()
            choice = response.json()["choices"][0]
            message = choice["message"]
            if message.get("refusal") or choice.get("finish_reason") in (
                "content_filter",
                "safety",
            ):
                raise PermissionError("The provider declined this request.")
            text = message["content"]
            if not isinstance(text, str) or not text.strip():
                continue
            if choice.get("finish_reason") == "length":
                if structured:
                    continue
                # Another key has the same limit. Keep what arrived.
                return cut_off(text)
            if structured and not isinstance(json.loads(text), dict):
                continue
            return text.strip()
        except (
            httpx.HTTPError,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
            IndexError,
        ):
            continue
    return None
