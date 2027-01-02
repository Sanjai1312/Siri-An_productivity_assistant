"""Local document recall and explicit, portable exports."""

import html
import re
import zipfile
from contextlib import closing
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from install_memory import ROOT
from productivity import add, connect, pending, rows, task_list
from store import HOME


@lru_cache(maxsize=1)
def encoder():
    import onnxruntime as ort
    from tokenizers import Tokenizer

    t = Tokenizer.from_file(str(ROOT / "tokenizer.json"))
    t.enable_truncation(max_length=192)
    t.enable_padding()
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    return t, ort.InferenceSession(
        str(ROOT / "model_quantized.onnx"), opts, providers=["CPUExecutionProvider"]
    )


def vectors(texts):
    import numpy as np

    tokenizer, model = encoder()
    encoded = tokenizer.encode_batch(texts)
    ids = np.array([t.ids for t in encoded], dtype=np.int64)
    mask = np.array([t.attention_mask for t in encoded], dtype=np.int64)
    features = model.run(
        None,
        {
            "input_ids": ids,
            "attention_mask": mask,
            "token_type_ids": np.zeros_like(ids),
        },
    )[0]
    avg = (features * mask[:, :, None]).sum(axis=1) / mask.sum(axis=1, keepdims=True)
    return avg / np.maximum(1e-8, np.linalg.norm(avg, axis=1, keepdims=True))


def ingest(path):
    from library import allowed, extract

    p = Path(path)
    if not allowed(p) or p.suffix.lower() not in (".pdf", ".docx", ".md", ".txt"):
        raise ValueError("Choose a local PDF, DOCX, Markdown or text file.")
    text = extract(p).strip()
    if not text:
        raise ValueError("No readable text. Scanned documents require OCR.")
    with closing(connect()) as db, db:
        return add(db, "document", name=p.name, text=text)


def search(query):
    with closing(connect()) as db:
        chunks = [(f"{r['category']} #{i}", r["name"]) for i, r in rows(db, "note")]
        for i, r in rows(db, "document"):
            chunks.extend(
                (f"{r['name']} #{i} · section {n // 600 + 1}", r["text"][n : n + 720])
                for n in range(0, len(r["text"]), 600)
            )
    if not chunks:
        return "Save a note or import a document in Planner first."

    def terms(t):
        return set(re.findall(r"\w+", t.casefold()))

    q = terms(query)
    scored = [(len(q & terms(t)) / max(1, len(q)), s, t) for s, t in chunks]
    scored = sorted(scored, reverse=True)[:128]
    mode = "Keyword"
    try:
        if (ROOT / "model_quantized.onnx").exists():
            v = vectors([query])[0]
            ranked = []
            for n in range(0, len(scored), 16):
                batch = scored[n : n + 16]
                for (score, s, t), sim in zip(
                    batch, vectors([t for _, _, t in batch]) @ v
                ):
                    ranked.append((score * 0.4 + sim, s, t))
            scored = ranked
            mode = "Semantic + keyword"
    except (ImportError, RuntimeError, OSError, ValueError):
        pass
    results = [
        f"{s}\n{t}" for score, s, t in sorted(scored, reverse=True)[:4] if score > 0.18
    ]
    return mode + " search\n\n" + ("\n\n".join(results) or "No relevant excerpts.")


def export(kind, ext):
    with closing(connect()) as db:
        lines = (
            [task_list([(i, r)]) for i, r in pending(db)]
            if kind == "tasks"
            else [r["category"] + " · " + r["name"] for _, r in rows(db, "note")]
        )
    if not lines:
        return "Nothing to export."
    folder = HOME / "Exports"
    folder.mkdir(exist_ok=True)
    out = folder / f"{kind}-{datetime.now():%Y%m%d-%H%M%S-%f}.{ext}"
    if ext == "xlsx":
        from openpyxl import Workbook

        w = Workbook()
        ws = w.active
        ws.column_dimensions["A"].width = 90
        for i, x in enumerate(lines, 1):
            c = ws.cell(i, 1, x)
            c.data_type = "s"
        w.save(out)
    elif ext == "docx":
        from docx import Document

        doc = Document()
        doc.add_heading(kind.title(), 0)
        for x in lines:
            doc.add_paragraph(x, style="List Bullet")
        doc.save(out)
    elif ext == "pptx":
        from pptx import Presentation
        from pptx.enum.text import MSO_AUTO_SIZE

        deck = Presentation()
        for i in range(0, len(lines), 5):
            slide = deck.slides.add_slide(deck.slide_layouts[1])
            slide.shapes.title.text = kind.title()
            frame = slide.placeholders[1].text_frame
            frame.text = "\n".join(lines[i : i + 5])
            frame.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
        deck.save(out)
    else:
        out.write_text(
            '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Siri · '
            + kind
            + "</title><style>body{background:#101827;color:#edf4ff;font:18px system-ui;margin:6% auto;padding:16px;max-width:680px}h1{color:#74e2d3}label{display:block;padding:18px;border-bottom:1px solid #304159}label:has(:checked){text-decoration:line-through;opacity:.55}input{accent-color:#74e2d3}</style><h1>"
            + kind.title()
            + "</h1>Offline copy · checks apply to this page only."
            + "".join(
                '<label><input type="checkbox"> ' + html.escape(x) + "</label>"
                for x in lines
            ),
            "utf8",
        )
    return "Exported " + str(out)


SOURCE = ("body.html.txt", "style.css", "app.js", "tests.json", "index.html")


def project(folder, action):
    import shutil
    import subprocess
    import tempfile

    root = HOME / "Projects"
    if (
        folder.resolve().parent != root.resolve()
        or folder.is_symlink()
        or any((folder / x).is_symlink() for x in SOURCE)
    ):
        raise ValueError("Choose a Siri project.")
    if action == "Test":
        from app_builder import browser_test

        with tempfile.TemporaryDirectory() as temp:
            for x in SOURCE:
                shutil.copyfile(folder / x, Path(temp) / x)
            browser_test(Path(temp))
        return "Browser tests passed."
    if action == "Git status":
        if not (folder / ".git").is_dir():
            return "This project has no Git repository."
        return (
            subprocess.run(
                [
                    "git",
                    "--no-optional-locks",
                    "-c",
                    "core.fsmonitor=false",
                    "status",
                    "--short",
                ],
                cwd=folder,
                timeout=10,
                capture_output=True,
                text=True,
                check=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
            ).stdout
            or "Clean working tree."
        )

    def snapshot():
        target = folder / f"snapshot-{datetime.now():%Y%m%d-%H%M%S-%f}.zip"
        with zipfile.ZipFile(target, "x", zipfile.ZIP_DEFLATED) as z:
            for x in SOURCE:
                z.write(folder / x, x)
        return target.name

    if action == "Snapshot":
        return snapshot()
    if action == "Restore":
        last = max(folder.glob("snapshot-*.zip"), default=None)
        if not last:
            return "No snapshot yet."
        with zipfile.ZipFile(last) as z:
            if sum(x.file_size for x in z.infolist()) > 10_000_000:
                raise ValueError("Archive too large.")
            files = {x: z.read(x) for x in SOURCE}
        snapshot()
        for name, data in files.items():
            (folder / name).write_bytes(data)
        return "Restored source from " + last.name
    raise ValueError("Unknown action")
