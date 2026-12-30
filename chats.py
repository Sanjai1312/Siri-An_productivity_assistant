"""Encrypted per-user conversations, independent of activity and learning logs."""

import json
import re
import sqlite3
import time
from contextlib import contextmanager

import pywintypes
import win32crypt

CHAT_ERRORS = (sqlite3.Error, pywintypes.error, ValueError, TypeError)


def seal(data):
    raw = json.dumps(data, ensure_ascii=False).encode()
    return win32crypt.CryptProtectData(raw, "Siri conversation", None, None, None, 1)


def unseal(blob):
    return json.loads(win32crypt.CryptUnprotectData(blob, None, None, None, 1)[1])


def topic_title(turns):
    """Name a thread locally, using its first substantive request and early refinements."""
    subjects = []
    for question, *_ in turns:
        text = " ".join(question.split()).strip(" .?!")
        text = re.sub(
            r"^(?:(?:hey siri|please|can you|could you|would you|help me|tell me about|"
            r"show me|give me|i want to|i need|what is|what are|what's|how do i|"
            r"how to|explain|create|generate|write|build|make|develop|a|an|the)[, ]+)+",
            "",
            text,
            flags=re.IGNORECASE,
        )
        if text and not re.fullmatch(
            r"hi|hello|hey|thanks?|okay|ok|how are you|help", text, re.IGNORECASE
        ):
            subjects.append(text)
    if not subjects:
        return "Quick chat"
    topic = subjects[0]
    language = re.fullmatch(
        r"(.+?) (?:using|in|with) ([\w.+#-]+)", topic, re.IGNORECASE
    )
    if language and any(t[3] for t in turns):
        topic = language[2] + " " + language[1]
    names = {
        word.lower(): word
        for word in [
            "AI",
            "API",
            "GUI",
            "HTML",
            "CSS",
            "SQL",
            "JavaScript",
            "TypeScript",
            "C++",
            "C#",
            "Python",
            "ChatGPT",
            "YouTube",
            "WhatsApp",
            "iOS",
            "JSON",
            "PHP",
        ]
    }
    words = topic.split()
    title = " ".join(
        names.get(
            w.lower(),
            w
            if any(c.isupper() for c in w)
            or (i and w in {"to", "of", "in", "with", "for", "and", "on"})
            else w.capitalize(),
        )
        for i, w in enumerate(words[:7])
    )
    if len(words) > 7 or len(title) > 52:
        title = title[:52].rstrip() + "\u2026"
    for followup in subjects[1:]:
        refinement = re.fullmatch(
            r"(?:now |also |then )?(?:add|include|focus on|convert it to|port it to|use)\s+(?:a |the )?(.+)",
            followup,
            re.IGNORECASE,
        )
        if refinement and len(refinement[1].split()) <= 3:
            detail = " ".join(
                names.get(w.lower(), w.capitalize()) for w in refinement[1].split()
            )
            if (
                detail.casefold() not in title.casefold()
                and len(title) + len(detail) < 50
            ):
                title += " \u00b7 " + detail
                break
    return title


class Chats:
    def __init__(self, db):
        self.db = db
        db.executescript("""
            CREATE TABLE IF NOT EXISTS conversations(
                id INTEGER PRIMARY KEY AUTOINCREMENT, title BLOB NOT NULL,
                updated REAL NOT NULL, cleared_through INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS exchanges(
                id INTEGER PRIMARY KEY, conversation INTEGER NOT NULL, content BLOB NOT NULL);
            CREATE INDEX IF NOT EXISTS conversation_order ON exchanges(conversation,id);
            CREATE TABLE IF NOT EXISTS current_chat(
                singleton INTEGER PRIMARY KEY CHECK(singleton=1), selected INTEGER);
            INSERT OR IGNORE INTO current_chat VALUES(1,NULL);
        """)

        if "manual_title" not in {
            row[1] for row in db.execute("PRAGMA table_info(conversations)")
        }:
            with self.transaction():
                db.execute(
                    "ALTER TABLE conversations ADD COLUMN manual_title INTEGER NOT NULL DEFAULT 0"
                )
                for (key,) in db.execute("SELECT id FROM conversations").fetchall():
                    try:
                        self.auto_title(key)
                    except (pywintypes.error, ValueError, TypeError):
                        continue

    def auto_title(self, key):
        turns = [
            unseal(row[0])
            for row in self.db.execute(
                "SELECT content FROM exchanges WHERE conversation=? ORDER BY id LIMIT 6",
                (key,),
            )
        ]
        if turns:
            self.db.execute(
                "UPDATE conversations SET title=? WHERE id=? AND manual_title=0",
                (seal(topic_title(turns)), key),
            )

    def rename(self, key, name):
        name = " ".join(name.split())
        if not name or len(name) > 100:
            raise ValueError("Use 1 to 100 characters.")
        if not self.db.execute(
            "UPDATE conversations SET title=?,manual_title=1 WHERE id=?",
            (seal(name), key),
        ).rowcount:
            raise ValueError("Missing conversation")

    @contextmanager
    def transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

    def current(self):
        return self.db.execute("SELECT selected FROM current_chat").fetchone()[0]

    def select(self, key):
        self.db.execute("UPDATE current_chat SET selected=?", (key,))

    def titles(self):
        for key, title, stamp in self.db.execute(
            "SELECT id,title,updated FROM conversations ORDER BY updated DESC,id DESC"
        ):
            try:
                name = unseal(title)
            except CHAT_ERRORS:
                name = "Unavailable conversation"
            yield key, name, time.strftime("%d %b %Y %H:%M", time.localtime(stamp))

    def append(self, key, turn):
        content = seal(turn)
        now = time.time()
        with self.transaction():
            if key is None:
                title = topic_title([turn])
                key = self.db.execute(
                    "INSERT INTO conversations(title,updated) VALUES(?,?)",
                    (seal(title), now),
                ).lastrowid
            else:
                if not self.db.execute(
                    "UPDATE conversations SET updated=? WHERE id=?", (now, key)
                ).rowcount:
                    raise ValueError("Missing conversation")
            self.db.execute(
                "INSERT INTO exchanges(conversation,content) VALUES(?,?)",
                (key, content),
            )
            if (
                self.db.execute(
                    "SELECT manual_title FROM conversations WHERE id=?", (key,)
                ).fetchone()[0]
                == 0
            ):
                self.auto_title(key)
            self.select(key)
        return key

    def load(self, key):
        if key is None:
            return [], [], False
        transcript, context, code = [], [], False
        for blob, active in self.db.execute(
            """SELECT e.content,e.id>c.cleared_through FROM exchanges e
               JOIN conversations c ON e.conversation=c.id WHERE c.id=? ORDER BY e.id""",
            (key,),
        ):
            question, reply, answer, coding = unseal(blob)
            transcript.append((question, reply))
            if active:
                context.append((question, reply if answer else reply[:800]))
                code = coding
        if not transcript:
            raise ValueError("Missing conversation")
        return transcript, context, code

    def clear_context(self, key):
        self.db.execute(
            """UPDATE conversations SET cleared_through=(
            SELECT coalesce(max(id),0) FROM exchanges WHERE conversation=?) WHERE id=?""",
            (key, key),
        )

    def delete(self, key):
        with self.transaction():
            self.db.execute("DELETE FROM exchanges WHERE conversation=?", (key,))
            self.db.execute("DELETE FROM conversations WHERE id=?", (key,))
            if self.current() == key:
                self.select(None)
