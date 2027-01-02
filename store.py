import json
import os
import re
import sqlite3
import time
from pathlib import Path

from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent
HOME = Path(os.getenv("NOVA_HOME", Path(os.environ["LOCALAPPDATA"]) / "NOVA"))
HOME.mkdir(exist_ok=True, parents=True)
load_dotenv(HOME / ".env")
load_dotenv(BASE / ".env")


def settings():
    c = json.loads((BASE / "settings.json").read_text("utf8"))
    if (HOME / "settings.json").exists():
        c.update(json.loads((HOME / "settings.json").read_text("utf8")))
    c["servers"].setdefault("research", {"builtin": "research"})
    return c


def save(c):
    p = HOME / "settings.tmp"
    p.write_text(json.dumps(c, indent=2), "utf8")
    p.replace(HOME / "settings.json")


# Recognizable credentials, wherever they appear.
KEY_FORMAT = re.compile(
    r"\b(?:sk-[\w-]{16,}|gsk_\w{16,}|AIza[\w-]{30,}|gh[pousr]_\w{16,}|"
    r"github_pat_\w{16,}|xox[abprs]-[\w-]{10,}|ya29\.[\w.-]{16,}|GOCSPX-[\w-]{16,}|"
    r"AKIA[0-9A-Z]{16}|eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]*)"
)
# Values that follow a credential word. The word itself and later text stay readable.
VALUES = [
    re.compile(pattern, re.I)
    for pattern in (
        r"(\b(?:password|passcode|passwd|pwd|otp|(?:verification|security) code)\b"
        r"(?:\s+is\b)?\s*[:=]?\s*[\"']?)"
        r"(?!\d+-\d+\b)(?=[^\s\"']*\d)[^\s\"'()\[\]{}<>,;]{4,}(?=[\"'\s,;]|$)",
        r"(\b(?:api[_ -]?key|secret(?:[_ -]key)?|token|bearer)\b"
        r"(?:\s+is\b)?\s*[:=]?\s*[\"']?)"
        r"(?=[^\s\"']*\d)(?=[^\s\"']*[a-z])[^\s\"'()\[\]{}<>,;]{8,}(?=[\"'\s,;]|$)",
        r"(\bmy (?:[\w-]+ ){0,3}(?:password|passcode|pin|otp)\s+is\s+)"
        r"(?!(?:not|wrong|incorrect|expired|weak|strong|too|very|a|an|the|in|on|being|"
        r"also|no|never|always|\w+ed)\b)\S+",
    )
]


def mask_keys(s):
    """Hide only configured key values. Use where the reader must see everything else."""
    for k, v in os.environ.items():
        if k.endswith(("_KEY", "_TOKEN", "_SECRET")) and len(v) > 6:
            s = s.replace(v, "[secret]")
    return s


def safe(s):
    """Hide credential values in chat text without damaging prose or fenced code."""
    parts = KEY_FORMAT.sub("[private]", mask_keys(s)).split("```")
    for i in range(0, len(parts), 2):
        for pattern in VALUES:
            parts[i] = pattern.sub(r"\1[private]", parts[i])
    return "```".join(parts)


def redact(s):
    """Stricter rule for logs and memory: drop the rest of any credential line."""
    return re.sub(
        r"(?i)(?:password|passcode|api[_ ]?key|bearer|secret|token|otp)\b.*",
        "[private]",
        safe(s),
    )


class Store:
    def __init__(self, c):
        self.c = c
        self.db = sqlite3.connect(HOME / "nova.db", timeout=10, isolation_level=None)
        self.db.executescript("""
  pragma journal_mode=WAL;
  pragma secure_delete=ON;
  create table if not exists memory(name text primary key,value text,confidence real,expires real);
  create table if not exists agent_checks(role text,tool text,issue text,t real,primary key(role,tool));
  create table if not exists trace(t real,state text,detail text);
  create table if not exists trials(t real,context text,options text,action text,result text,retries int,seconds real,reward real,feedback text);
  create table if not exists files(path text primary key,stamp real,size int);
  create virtual table if not exists docs using fts5(name,body,tokenize='porter unicode61');
  """)
        self.db.execute(
            "delete from memory where expires>0 and expires<?", (time.time(),)
        )
        for table in ("trace", "trials", "agent_checks"):
            self.db.execute(
                f"delete from {table} where t<?",
                (time.time() - 86400 * c["retention_days"],),
            )

    def agent_outcome(self, role, tool, issue):
        # Fixed internal labels only. No prompts, arguments, drafts or document text.
        self.db.execute(
            "insert or replace into agent_checks values(?,?,?,?)",
            (role, tool, issue, time.time()),
        )

    def recent_issue(self, role, tool):
        row = self.db.execute(
            "select issue from agent_checks where role=? and tool=? and t>?",
            (role, tool, time.time() - self.c["retention_days"] * 86400),
        ).fetchone()
        return row[0] if row else ""

    def audit(self, state, text=""):
        self.db.execute(
            "insert into trace values(?,?,?)", (time.time(), state, redact(text)[:3000])
        )

    def remember(self, name, value, days=0):
        if (
            not name.strip()
            or not value.strip()
            or redact(name + " " + value) != name + " " + value
        ):
            raise ValueError("Keep credentials out of memory")
        self.db.execute(
            "insert or replace into memory values(?,?,1,?)",
            (name.lower(), value, time.time() + 86400 * float(days) if days else 0),
        )
        return "Saved " + name

    def recall(self, query=""):
        return (
            "\n".join(
                n + " = " + v
                for n, v in self.db.execute(
                    "select name,value from memory where (expires=0 or expires>?) and (name like ? or value like ?) order by rowid desc",
                    (time.time(), "%" + query + "%", "%" + query + "%"),
                )
            )
            or "No matching memory"
        )

    def get(self, key, default=""):
        r = self.db.execute(
            "select value from memory where name=? and (expires=0 or expires>?)",
            (key.lower(), time.time()),
        ).fetchone()
        return r[0] if r else default

    def forget(self, name):
        if name == "last":
            item = self.db.execute(
                "select name from memory order by rowid desc limit 1"
            ).fetchone()
            if not item:
                return "No saved preferences"
            name = item[0]
        return (
            "Removed"
            if self.db.execute(
                "delete from memory where name=?", (name.lower(),)
            ).rowcount
            else "No match"
        )

    def choose(self, context, options):
        # Greedy contextual bandit. Two neutral prior observations, no live exploration.
        scores = dict(
            self.db.execute(
                "select action,sum(reward)/(2.0+count(*)) from trials where context=? group by action",
                (context,),
            )
        )
        return max(options, key=lambda x: scores.get(x, 0))

    def record(self, context, options, action, result, retries, seconds):
        r = self.c["rewards"]
        self.db.execute(
            "insert into trials values(?,?,?,?,?,?,?,?,?)",
            (
                time.time(),
                context,
                ",".join(options),
                action,
                result,
                retries,
                round(seconds, 2),
                r[result] + r["retry"] * retries,
                "",
            ),
        )

    def feedback(self, text, positive):
        bonus = self.c["rewards"]["positive" if positive else "negative"]
        if not self.db.execute(
            "update trials set feedback=?,reward=reward+? where rowid=(select max(rowid) from trials) and feedback=''",
            (redact(text), bonus),
        ).rowcount:
            return "No unrated last action"
        return "Feedback applied to last action"
