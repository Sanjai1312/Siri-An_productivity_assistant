"""Explicit, scoped account links. No assistant-generated HTTP requests."""

import base64
import json
import re
import uuid
from contextlib import closing
from datetime import datetime
from email.message import EmailMessage
from urllib.parse import quote

import httpx

from chats import seal, unseal
from productivity import add, connect, pending, rows, save
from store import HOME

SCOPES = {
    "Mail": "gmail.modify",
    "Drive": "drive.metadata.readonly",
    "Docs": "documents",
    "Sheets": "spreadsheets",
    "Tasks": "tasks",
}


def path(name):
    if name not in [*SCOPES, "GitHub", "Notion"]:
        raise ValueError("Unknown account")
    return HOME / ("work-" + name + ".dpapi")


def store_key(name, data):
    p = path(name)
    temp = p.with_suffix(".tmp")
    temp.write_bytes(seal(data))
    temp.replace(p)


def authorize(name):
    from google_auth_oauthlib.flow import InstalledAppFlow

    import google_link

    cfg = google_link._stored()
    scope = "https://www.googleapis.com/auth/" + SCOPES[name]
    flow = InstalledAppFlow.from_client_config(
        {
            "installed": {
                "client_id": cfg["client_id"],
                "client_secret": cfg["client_secret"],
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": ["http://localhost"],
            }
        },
        [scope],
        autogenerate_code_verifier=True,
    )
    cred = flow.run_local_server(
        host="127.0.0.1",
        port=0,
        timeout_seconds=180,
        prompt="consent",
        authorization_prompt_message=None,
        success_message="Return to Siri to check the connection.",
    )
    if not cred.refresh_token or scope not in (cred.granted_scopes or cred.scopes):
        raise ValueError("Missing permission")
    store_key(name, json.loads(cred.to_json()))


def request_for(name):
    p = path(name)
    if not p.exists():
        raise ValueError("Connect " + name + " under Studio first.")
    data = unseal(p.read_bytes())
    if name in SCOPES:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials

        creds = Credentials.from_authorized_user_info(data)
        if not creds.valid:
            creds.refresh(Request())
            store_key(name, json.loads(creds.to_json()))
        data = creds.token
    headers = {"Authorization": "Bearer " + data}
    if name == "Notion":
        headers["Notion-Version"] = "2022-06-28"

    def call(url, body=None, *, method=None, params=None, etag=None):
        h = dict(headers)
        if etag:
            h["If-Match"] = etag
        for attempt in range(2):
            r = httpx.request(
                method or ("GET" if body is None else "POST"),
                url,
                headers=h,
                params=params,
                json=body,
                timeout=12,
            )
            if r.status_code in (502, 503, 504) and body is None and not attempt:
                continue
            if not r.is_success:
                raise ValueError(
                    f"{name} returned {r.status_code}. Check API access and authorization. Changes unverified."
                )
            return r.json() if r.content else {}

    return call


def invoke(host, command):
    try:
        return perform(host, command)
    except (httpx.HTTPError, KeyError, IndexError, TypeError) as e:
        raise ValueError(
            "Service unavailable or unexpected reply. Verify remote changes before retrying."
        ) from e


def perform(host, command):
    k = command.lower()

    def confirm(message):
        host.approve(message, always=True)
        host.check()

    if k == "sync google tasks":
        confirm(
            "Sync task titles, deadline dates and completion with a dedicated Siri list in Google Tasks? Includes existing open tasks."
        )
        return sync(request_for("Tasks"), host.check)
    if k == "github notifications":
        items = request_for("GitHub")("https://api.github.com/notifications")
        return (
            "\n".join(
                r["repository"]["full_name"] + " · " + r["subject"]["title"]
                for r in items[:20]
            )
            or "No unread notifications."
        )
    if k.startswith("notion search "):
        results = request_for("Notion")(
            "https://api.notion.com/v1/search", {"query": command[14:], "page_size": 15}
        )
        return (
            "\n".join(r["url"] for r in results["results"]) or "No shared pages found."
        )
    if k.startswith("drive search "):
        q = command[13:].replace("\\", "\\\\").replace("'", "\\'")
        results = request_for("Drive")(
            "https://www.googleapis.com/drive/v3/files",
            params={
                "q": f"trashed=false and name contains '{q}'",
                "fields": "files(name,webViewLink)",
                "pageSize": 15,
            },
        )
        return (
            "\n".join(
                f"{r['name']} · {r.get('webViewLink', '')}" for r in results["files"]
            )
            or "No matching files."
        )
    if k.startswith(("google doc ", "append doc ", "append sheet ")):
        new = k.startswith("google doc ")
        sheet = k.startswith("append sheet ")
        identifier, sep, text = command.split(" ", 2)[2].partition("|")
        identifier = identifier.strip()
        if (
            not sep
            or not text.strip()
            or not identifier
            or (not new and not re.fullmatch(r"[\w-]+", identifier))
        ):
            raise ValueError("Use a title or file ID followed by | and content.")
        confirm("Write to Google Workspace?\n" + command)
        if sheet:
            result = request_for("Sheets")(
                "https://sheets.googleapis.com/v4/spreadsheets/"
                + identifier
                + "/values/A1:append",
                {"values": [[s.strip() for s in text.split("|")]]},
                params={"valueInputOption": "RAW"},
            )
            return "Updated " + result["updates"]["updatedRange"]
        url = "https://docs.googleapis.com/v1/documents"
        call = request_for("Docs")
        if new:
            identifier = call(url, {"title": identifier})["documentId"]
        call(
            url + "/" + identifier + ":batchUpdate",
            {
                "requests": [
                    {
                        "insertText": {
                            "endOfSegmentLocation": {},
                            "text": text.strip() + "\n",
                        }
                    }
                ]
            },
        )
        return "Updated https://docs.google.com/document/d/" + identifier
    mail = request_for("Mail")
    url = "https://gmail.googleapis.com/gmail/v1/users/me/"
    if k == "inbox digest":
        out = []
        for item in mail(
            url + "messages", params={"q": "in:inbox is:unread", "maxResults": 6}
        ).get("messages", []):
            host.check()
            msg = mail(
                url + "messages/" + quote(item["id"], safe=""),
                params={"format": "metadata", "metadataHeaders": "Subject"},
            )
            subject = next(
                (
                    h["value"]
                    for h in msg["payload"]["headers"]
                    if h["name"].lower() == "subject"
                ),
                "(no subject)",
            )
            out.append(item["id"] + " · " + subject + "\n" + msg.get("snippet", ""))
        return "\n\n".join(out) or "No unread inbox messages."
    if k.startswith("archive mail "):
        confirm("Archive this Gmail message?\n" + command)
        result = mail(
            url + "messages/" + command.split()[-1] + "/modify",
            {"removeLabelIds": ["INBOX"]},
        )
        return (
            "Archived " + result["id"]
            if "INBOX" not in result.get("labelIds", [])
            else "Archive unverified."
        )
    if k.startswith("draft email "):
        parts = command[12:].split("|", 2)
        if len(parts) != 3:
            raise ValueError("Use draft email recipient | subject | message")
        msg = EmailMessage()
        msg["To"], msg["Subject"] = [v.strip() for v in parts[:2]]
        msg.set_content(parts[2].strip())
        confirm("Save an unsent Gmail draft?\n" + command)
        result = mail(
            url + "drafts",
            {"message": {"raw": base64.urlsafe_b64encode(msg.as_bytes()).decode()}},
        )
        return "Saved unsent draft " + result["id"]
    raise ValueError("Unsupported request")


def sync(call, check):
    """Separate list per profile. Never infer deletions or overwrite concurrent edits."""
    base = "https://tasks.googleapis.com/tasks/v1/"

    def fetch(url, **params):
        while True:
            check()
            page = call(url, params=params.copy())
            yield from page.get("items", [])
            if not page.get("nextPageToken"):
                break
            params["pageToken"] = page["nextPageToken"]

    with closing(connect()) as db:
        with db:
            if not rows(db, "link"):
                add(db, "link", name="Siri " + uuid.uuid4().hex[:12])
        lid, link = rows(db, "link")[0]
        if not link.get("id"):
            lists = next(
                (
                    r
                    for r in fetch(base + "users/@me/lists")
                    if r["title"] == link["name"]
                ),
                None,
            )
            link["id"] = (
                lists or call(base + "users/@me/lists", {"title": link["name"]})
            )["id"]
            with db:
                save(db, lid, link)
        url = base + "lists/" + quote(link["id"], safe="") + "/tasks"
        remote = {
            x["id"]: x for x in fetch(url, showCompleted="true", showHidden="true")
        }
        count = conflicts = 0
        for i, r in rows(db, "task"):
            check()
            rid = r.get("remote")
            if not rid and r.get("done"):
                continue
            marker = link["name"] + " #" + str(i)
            if not rid:
                rid = next(
                    (j for j, x in remote.items() if x.get("notes") == marker), None
                )
            item = remote.pop(rid, None)
            local = [r["name"], r["due"][:10], bool(r.get("done"))]
            payload = {
                "title": local[0],
                "due": local[1] + "T00:00:00Z" if local[1] else None,
                "status": "completed" if local[2] else "needsAction",
            }
            if not item:
                if rid:
                    conflicts += 1
                    continue
                item = call(url, dict(payload, notes=marker))
            else:
                current = [
                    item.get("title", ""),
                    (item.get("due") or "")[:10],
                    item["status"] == "completed",
                ]
                if current != local:
                    if current == r.get("baseline"):
                        item = call(
                            url + "/" + quote(rid, safe=""),
                            payload,
                            method="PATCH",
                            etag=item["etag"],
                        )
                    elif local == r.get("baseline"):
                        if current[2] and any(
                            s.get("parent") == i for _, s in pending(db)
                        ):
                            conflicts += 1
                            continue
                        r.update(
                            name=current[0],
                            due=current[1] + (r["due"][10:] or " 18:00")
                            if current[1]
                            else "",
                            done=datetime.now().isoformat() if current[2] else "",
                        )
                        local = current
                    else:
                        conflicts += 1
                        continue
            with db:
                db.execute("begin immediate")
                original = dict(rows(db, "task"))[i]
                if original.get("baseline") != r.get("baseline") or [
                    original["name"],
                    original["due"][:10],
                    bool(original.get("done")),
                ] not in (local, r.get("baseline")):
                    conflicts += 1
                    continue
                save(db, i, dict(r, remote=item["id"], baseline=local))
            count += 1
        with db:
            for rid, item in remote.items():
                if item["status"] == "completed":
                    continue
                due = (item.get("due") or "")[:10]
                name = item.get("title") or "Untitled"
                add(
                    db,
                    "task",
                    name=name,
                    due=due + " 18:00" if due else "",
                    priority=1,
                    minutes=30,
                    remote=rid,
                    baseline=[name, due, False],
                )
                count += 1
        return f"{link['name']} · {count} synchronized. " + (
            f"{conflicts} conflicts unverified. No forced changes."
            if conflicts
            else "No conflicts."
        )
