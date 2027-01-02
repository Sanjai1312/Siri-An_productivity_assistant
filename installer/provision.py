"""Runs inside the private embedded CPython shipped with Siri Setup."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request
import zipfile
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
CREATE = subprocess.CREATE_NO_WINDOW


def report(percent, message):
    print(f"{int(percent)}|{message}", flush=True)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fetch(asset, dest, low, high):
    if (SOURCE / "cancel").exists():
        raise InterruptedError("Paused")
    size = asset["size"]
    title = asset["name"]

    def valid(p):
        return p.is_file() and p.stat().st_size == size and digest(p) == asset["sha256"]

    report(low, "Checking " + title)
    if valid(dest):
        return
    if dest.exists():
        raise ValueError(
            f"Existing file differs from the pinned version. Rename it and retry: {dest}"
        )
    dest.parent.mkdir(exist_ok=True, parents=True)
    part = dest.with_name(dest.name + ".part")
    for attempt in range(3):
        offset = part.stat().st_size if part.exists() else 0
        if offset >= size:
            if valid(part):
                part.replace(dest)
                return
            part.unlink()
            offset = 0
        if shutil.disk_usage(dest.parent).free < size - offset + 100_000_000:
            raise OSError("Insufficient free space on " + dest.drive)
        try:
            req = urllib.request.Request(
                asset["url"],
                headers={"User-Agent": "SiriSetup/1.1", "Accept-Encoding": "identity"},
            )
            if offset:
                req.add_header("Range", f"bytes={offset}-")
            with urllib.request.urlopen(req, timeout=60) as r:
                if r.status == 206:
                    if not r.headers.get("Content-Range", "").startswith(
                        f"bytes {offset}-"
                    ):
                        raise OSError("Invalid resume range")
                else:
                    offset = 0
                last = 0
                with part.open("ab" if offset else "wb") as f:
                    while data := r.read(512 * 1024):
                        if (SOURCE / "cancel").exists():
                            raise InterruptedError("Paused")
                        offset += len(data)
                        if offset > size:
                            raise ValueError("Unexpected file size: " + title)
                        f.write(data)
                        if time.monotonic() - last > 0.4:
                            report(
                                low + (high - low) * offset / size,
                                f"{title}   {offset // 1000000} / {size // 1000000} MB",
                            )
                            last = time.monotonic()
            report(high, "Verifying " + title)
            if valid(part):
                part.replace(dest)
                return
            if offset == size:
                part.unlink()
                raise ValueError("SHA-256 mismatch for " + title)
            raise OSError("Incomplete download")
        except InterruptedError:
            raise
        except Exception as exc:
            if attempt == 2:
                raise RuntimeError(f"{title}: {exc}") from exc
            time.sleep(2 + attempt)


def unpack_package(file, runtime):
    site = runtime / "Lib/site-packages"
    if file.suffix == ".whl":
        with zipfile.ZipFile(file) as z:
            for item in z.infolist():
                if item.is_dir():
                    continue
                name = item.filename
                target = site / name
                if ".data/" in name:
                    kind, _, relative = name.split(".data/", 1)[1].partition("/")
                    if kind == "data" and relative.startswith("Scripts/"):
                        target = runtime / Path(relative).name
                    elif kind in ("platlib", "purelib"):
                        target = site / relative
                    else:
                        continue
                if not target.resolve().is_relative_to(runtime.resolve()):
                    raise ValueError(name)
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(item) as src, target.open("wb") as out:
                    shutil.copyfileobj(src, out)
        return
    # Seven pure-Python packages publish only source archives. Never run setup.py.
    package = file.name.split("-")[0].lower()
    with tarfile.open(file) as tar:
        for member in tar:
            if not member.isfile():
                continue
            name = member.name.partition("/")[2].removeprefix("src/")
            if name.startswith(package + "/") or name == package + ".py":
                target = site / name
            elif name.upper().startswith(("LICENSE", "COPYING", "PKG-INFO")):
                target = site / (package + "-notices") / Path(name).name
            else:
                continue
            if not target.resolve().is_relative_to(site.resolve()):
                raise ValueError(name)
            target.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(member) as src, target.open("wb") as out:
                shutil.copyfileobj(src, out)


def install(root, home, models, choices):
    cache = home / "setup-cache"
    cache.mkdir(exist_ok=True, parents=True)
    packages = json.loads((SOURCE / "packages.json").read_text())
    assets = json.loads((SOURCE / "models.json").read_text())
    stage = root / "pending"
    if stage.exists():
        # Discard incomplete application files, retaining only verified download cache.
        shutil.rmtree(stage)
    stage.mkdir(parents=True, exist_ok=True)
    runtime = stage / "runtime"
    shutil.copytree(SOURCE / "runtime", runtime, dirs_exist_ok=True)
    shutil.copytree(SOURCE / "app", stage / "app", dirs_exist_ok=True)
    for i, asset in enumerate(packages):
        path = cache / asset["name"]
        fetch(asset, path, 2 + 25 * i / len(packages), 2 + 25 * (i + 1) / len(packages))
        unpack_package(path, runtime)
    report(28, "Testing the private Python runtime")
    env = dict(os.environ, NOVA_HOME=str(home), PYTHONUTF8="1")
    probe = """
import main, server, vosk, faster_whisper, sherpa_onnx, win32com.client, tiny_asr, pyautogui
import app_builder, image_tools, mobile_agent, whatsapp_desktop, calendar_reminders
import work_files, work_links, rag_server, openpyxl, pptx, docx, onnxruntime, tokenizers
from PySide6.QtWidgets import QApplication
app = QApplication([])
"""
    subprocess.run(
        [runtime / "python.exe", "-c", probe],
        cwd=stage / "app",
        env=env,
        timeout=150,
        creationflags=CREATE,
        check=True,
    )
    selected = [a for a in assets if a["group"] == "core" or a["group"] in choices]
    total = sum(a["size"] for a in selected)
    done = 0
    for a in selected:
        target = home / a["target"]
        if a["group"] in ("7b", "12b"):
            target = models / target.name
        archive = a["extract"]
        file = cache / a["name"] if archive else target
        fetch(a, file, 30 + 62 * done / total, 30 + 62 * (done + a["size"]) / total)
        if archive:
            report(30 + 62 * done / total, "Unpacking " + a["name"])
            with zipfile.ZipFile(file) as z:
                z.extractall(target if archive == "." else home)
        done += a["size"]
    if (SOURCE / "cancel").exists():
        raise InterruptedError("Paused")
    report(93, "Applying model choices")
    config = home / "settings.json"
    prefs = json.loads(config.read_text("utf8")) if config.exists() else {}
    heavy = choices & {"7b", "12b"}
    if "7b" in heavy:
        prefs["local_7b"] = str(models)
    if "12b" in heavy:
        prefs["local_12b"] = str(
            models / next(a["name"] for a in selected if a["group"] == "12b")
        )
    if heavy or not config.exists():
        prefs["local_mode"] = "adaptive" if len(heavy) == 2 else next(iter(heavy), "3b")
    if "vision" in choices:
        prefs["vision"] = True
    elif not config.exists():
        prefs["vision"] = False
    if "gpu" in choices:
        prefs.update(
            gpu_layers=19, gpu_layers_12b=16, auto_gpu_7b=True, auto_gpu_12b=True
        )
    elif not config.exists() or heavy:
        prefs.update(gpu_layers=0, gpu_layers_12b=0)
    pending = home / "settings.installing"
    pending.write_text(json.dumps(prefs, indent=2), "utf8")
    current = root / "current"
    old = root / "previous"
    if old.exists() and current.exists():
        shutil.rmtree(old)
    if current.exists():
        current.rename(old)
    try:
        stage.rename(current)
        pending.replace(config)
    except Exception:
        if current.exists():
            current.rename(stage)
        if old.exists():
            old.rename(current)
        raise
    if old.exists():
        shutil.rmtree(old, ignore_errors=True)
    for a in packages:
        (cache / a["name"]).unlink(missing_ok=True)
    report(98, "Runtime and models ready")


if __name__ == "__main__":
    install(*map(Path, sys.argv[1:4]), set(sys.argv[4:]))
