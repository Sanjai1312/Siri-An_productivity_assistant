import os
import re
import time
from pathlib import Path

from store import HOME


def extract(p):
    if p.stat().st_size > 12000000:
        return ""
    ext = p.suffix.lower()
    if ext == ".pdf":
        from pypdf import PdfReader

        return "\n".join(page.extract_text() or "" for page in PdfReader(p).pages[:40])[
            :150000
        ]
    if ext == ".docx":
        from docx import Document

        return "\n".join(x.text for x in Document(p).paragraphs)[:150000]
    if (
        ext
        in ".txt .md .csv .log .js .py .html .java .cpp .cs .ts .rs .json .css .yaml".split()
    ):
        with p.open(encoding="utf8", errors="replace") as f:
            return f.read(150000)
    return ""


def allowed(p):
    return not (
        p.is_symlink()
        or p.stat().st_file_attributes & (0x1000 | 0x40000 | 0x400000)
        or p.name.startswith(".")
        or re.search("password|credential|secret|token", p.name, re.I)
        or p.is_relative_to(HOME)
    )


class Library:
    def __init__(self, agent):
        self.a = agent
        self.db = agent.store.db
        self.results = []

    def index(self):
        old = {p: (t, s) for p, t, s in self.db.execute("select * from files")}
        seen = set()
        updates = 0
        self.db.execute("begin")
        try:
            for root in self.a.c["roots"]:
                for base, dirs, files in os.walk(Path(root).expanduser().resolve()):
                    self.a.check()
                    keep = []
                    for n in dirs:
                        if n.startswith(".") or n.lower() in (
                            "node_modules",
                            "venv",
                            "__pycache__",
                            "appdata",
                        ):
                            continue
                        try:
                            info = os.stat(os.path.join(base, n), follow_symlinks=False)
                            if getattr(info, "st_reparse_tag", 0) not in (
                                0xA0000003,
                                0xA000000C,
                            ) and allowed(Path(base) / n):
                                keep.append(n)
                        except OSError:
                            continue
                    dirs[:] = keep
                    for n in dirs + files:
                        self.a.check()
                        p = Path(base) / n
                        try:
                            if not allowed(p) or not os.access(p, os.R_OK):
                                continue
                            stat = p.stat()
                            key = str(p)
                            seen.add(key)
                            meta = stat.st_mtime, stat.st_size
                            if old.get(key) == meta:
                                continue
                            try:
                                body = extract(p) if p.is_file() else ""
                            except Exception:
                                body = ""
                            self.remove(key)
                            i = self.db.execute(
                                "insert into files values(?,?,?)", (key, *meta)
                            ).lastrowid
                            self.db.execute(
                                "insert into docs(rowid,name,body) values(?,?,?)",
                                (i, n, body),
                            )
                            updates += 1
                            if updates % 100 == 0:
                                self.a.emit("INDEX", f"{updates} changes")
                        except OSError:
                            continue
            for k in old.keys() - seen:
                self.remove(k)
            self.db.execute("commit")
        except BaseException:
            self.db.execute("rollback")
            raise
        return f"{len(seen)} entries · {updates} updated"

    def remove(self, key):
        self.db.execute(
            "delete from docs where rowid=(select rowid from files where path=?)",
            (key,),
        )
        self.db.execute("delete from files where path=?", (key,))

    def related(self, query):
        import json

        reply = self.a.brain.ask(
            'Expand the user search into at most six short specific synonyms or related keywords. JSON only: {"terms":["keyword"]}',
            query,
            structured=True,
        )
        words = json.loads(reply)["terms"]
        if not isinstance(words, list) or not all(isinstance(w, str) for w in words):
            raise ValueError("Invalid keywords")
        return self.find(query + " " + " ".join(words[:6]), broad=True)

    def find(self, query, extension="", days=0, latest=False, broad=False):
        if not self.db.execute("select 1 from files limit 1").fetchone():
            self.index()
        terms = re.findall(r"\w+", query)
        match = (" OR " if broad else " AND ").join('"' + t + '"*' for t in terms)
        sql = """select path,datetime(stamp,'unixepoch','localtime'),size from files join docs on docs.rowid=files.rowid where path like ? and stamp>=?"""
        args = [
            "%" + ("." + extension.lstrip(".") if extension else ""),
            time.time() - float(days) * 86400 if days else 0,
        ]
        if match:
            sql += " and docs match ?"
            args.append(match)
        sql += (
            " order by "
            + ("bm25(docs,8,1)," if match and not latest else "")
            + "stamp desc limit 25"
        )
        self.results = [
            row
            for row in self.db.execute(sql, args)
            if Path(row[0]).exists() and os.access(row[0], os.R_OK)
        ]
        return (
            "\n".join(
                f"{i}. {p} · {t} · {s} B" for i, (p, t, s) in enumerate(self.results, 1)
            )
            or "No matches. Try fewer words or refresh index."
        )

    def path(self, number):
        if not 1 <= int(number) <= len(self.results):
            raise ValueError("Choose a listed result number")
        p = Path(self.results[int(number) - 1][0])
        if not any(
            p.resolve().is_relative_to(Path(root).expanduser().resolve())
            for root in self.a.c["roots"]
        ) or not allowed(p):
            raise ValueError("Unavailable")
        return p

    def read(self, number=1):
        return extract(self.path(number))[:12000] or "No extractable text"

    def open_file(self, number=1):
        p = self.path(number)
        if (
            not p.is_dir()
            and p.suffix.lower()
            not in ".txt .pdf .docx .xlsx .png .jpg .jpeg .md .csv".split()
        ):
            raise ValueError("Unsupported file type for opening")
        self.a.approve("Open " + str(p))
        os.startfile(p)
        return "Requested Windows open " + str(p) + " (unverified)"
