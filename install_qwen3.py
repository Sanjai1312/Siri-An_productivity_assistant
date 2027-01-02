"""Install the pinned Qwen3 14B Q8_0 GGUF without executing repository code."""

import hashlib
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import httpx

NAME = "huihui-ai_Qwen3-14B-abliterated-Q8_0.gguf"
URL = "https://huggingface.co/bartowski/huihui-ai_Qwen3-14B-abliterated-GGUF/resolve/623c0f3fc42a4699d4583fb16e022942c003d1b7/huihui-ai_Qwen3-14B-abliterated-Q8_0.gguf"
SIZE = 15698530368
SHA = "905faf8018ad511bc3c50e8930810883d8b519d33d23bd3bbd69ac6b7f8fc138"
CHUNK = 32 * 1024**2


def progress(target):
    record = target.with_suffix(".gguf.progress")
    if target.is_file() or target.name != NAME or not record.exists():
        return ""
    try:
        completed = len(set(record.read_text().split()))
    except OSError:
        return "Checking Qwen3 Q8 download"
    total = (SIZE + CHUNK - 1) // CHUNK
    if completed >= total:
        return "Verifying Qwen3 Q8 checksum"
    return f"Qwen3 Q8 · {completed / total:.1%} downloaded"


def resume(target, wait_pid=None):
    if not progress(target):
        return
    script = Path(__file__).resolve()
    with target.with_suffix(".download.log").open("a", encoding="utf8") as log:
        return subprocess.Popen(
            [
                sys.executable,
                str(script),
                str(target.parent),
                *([str(wait_pid)] if wait_pid else []),
            ],
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )


def install(folder):
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / NAME
    tmp = target.with_suffix(".gguf.part")
    record = tmp.with_suffix(".progress")
    if target.exists():
        if verify(target):
            return target
        raise ValueError("Existing model failed verification. Move it before retrying.")
    if not tmp.exists() or tmp.stat().st_size != SIZE:
        record.write_text("")
        with tmp.open("wb") as f:
            f.truncate(SIZE)
    done = set(record.read_text().split()) if record.exists() else set()
    total = (SIZE + CHUNK - 1) // CHUNK

    def chunk(i):
        start = i * CHUNK
        end = min(SIZE, start + CHUNK) - 1
        for attempt in range(9):
            try:
                with client.stream(
                    "GET", URL, headers={"Range": f"bytes={start}-{end}"}
                ) as r:
                    r.raise_for_status()
                    if r.headers.get("Content-Range") != f"bytes {start}-{end}/{SIZE}":
                        raise ValueError("Unexpected response range")
                    with tmp.open("r+b") as f:
                        f.seek(start)
                        for block in r.iter_bytes(1024**2):
                            if f.tell() + len(block) > end + 1:
                                raise ValueError("Excess bytes")
                            f.write(block)
                        if f.tell() != end + 1:
                            raise ValueError("Short chunk")
                return i
            except (httpx.HTTPError, ValueError) as exc:
                print("Retry", i, attempt, type(exc).__name__, flush=True)
                time.sleep(min(20, 2**attempt))
        raise RuntimeError(f"Download part {i} failed")

    with (
        httpx.Client(follow_redirects=True, timeout=60) as client,
        ThreadPoolExecutor(5) as pool,
    ):
        jobs = [pool.submit(chunk, i) for i in range(total) if str(i) not in done]
        with record.open("a") as f:
            for job in as_completed(jobs):
                i = job.result()
                f.write(str(i) + "\n")
                f.flush()
                done.add(str(i))
                if len(done) % 10 == 0 or len(done) == total:
                    print(f"{len(done)}/{total}", flush=True)
    if not verify(tmp):
        record.write_text("")
        raise ValueError("Model checksum mismatch")
    tmp.rename(target)
    record.unlink(missing_ok=True)
    return target


def verify(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == SHA


if __name__ == "__main__":
    import msvcrt

    import psutil

    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / (NAME + ".lock")).open("a+b") as lock:
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            sys.exit(0)
        if len(sys.argv) > 2:
            try:
                psutil.Process(int(sys.argv[2])).wait()
            except psutil.NoSuchProcess:
                pass
        if not (folder / NAME).exists():
            print(install(folder))
