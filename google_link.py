"""Google Calendar desktop sign-in. Store credentials only under Windows DPAPI."""

import json
import threading
from pathlib import Path

import win32crypt

from store import HOME

FILE = HOME / "calendar-oauth.dpapi"
SCOPES = ["https://www.googleapis.com/auth/calendar.events.readonly"]
LOCK = threading.Lock()


def _save(credentials):
    blob = win32crypt.CryptProtectData(
        credentials.to_json().encode(), "Siri Google Calendar", None, None, None, 1
    )
    temp = FILE.with_suffix(".tmp")
    temp.write_bytes(blob)
    temp.replace(FILE)


def connect(path):
    from google_auth_oauthlib.flow import InstalledAppFlow

    config = json.loads(Path(path).read_text("utf-8-sig"))["installed"]
    if not config["client_id"].endswith(".apps.googleusercontent.com"):
        raise ValueError("Invalid Google desktop client")
    # Only Google endpoints are permitted, regardless of the selected file.
    flow = InstalledAppFlow.from_client_config(
        {
            "installed": {
                "client_id": config["client_id"],
                "client_secret": config["client_secret"],
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": ["http://localhost"],
            }
        },
        SCOPES,
        autogenerate_code_verifier=True,
    )
    creds = flow.run_local_server(
        host="127.0.0.1",
        port=0,
        timeout_seconds=180,
        prompt="consent",
        authorization_prompt_message=None,
        success_message="Return to Siri to check your connection. You can close this tab.",
    )
    if not creds.refresh_token or not creds.has_scopes(SCOPES):
        raise ValueError("Missing Calendar permission")
    from google_schedule import ENDPOINT
    from integrations import get

    get(
        ENDPOINT,
        {"maxResults": 1, "fields": "kind"},
        {"Authorization": "Bearer " + creds.token},
    )
    with LOCK:
        _save(creds)


def token():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    with LOCK:
        if not FILE.exists():
            return None
        data = win32crypt.CryptUnprotectData(FILE.read_bytes(), None, None, None, 1)[1]
        credentials = Credentials.from_authorized_user_info(json.loads(data), SCOPES)
        if not credentials.valid:
            credentials.refresh(Request())
            _save(credentials)
        return credentials.token


def disconnect():
    with LOCK:
        FILE.unlink(missing_ok=True)
