"""Install the pinned upstream TinyASR runtime and models, checking Git blob IDs."""

import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import httpx
from store import HOME


def install(folder):
    folder.mkdir(exist_ok=True, parents=True)
    manifest = json.loads(
        Path(__file__).with_name("tinyasr_models.json").read_text("utf8")
    )
    url = (
        "https://raw.githubusercontent.com/dkaraush/tinyasr/"
        + manifest["revision"]
        + "/"
    )

    def fetch(item):
        name, expected = item
        dest = folder / Path(name).name

        def valid(data):
            return (
                hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
                == expected
            )

        for existing in (dest, HOME / "tinyasr" / dest.name):
            if existing.is_file() and valid(data := existing.read_bytes()):
                if existing != dest:
                    dest.write_bytes(data)
                return
        for attempt in range(3):
            try:
                data = (
                    httpx.get(url + name, timeout=60, follow_redirects=True)
                    .raise_for_status()
                    .content
                )
                if not valid(data):
                    raise ValueError("Invalid TinyASR asset: " + name)
                tmp = dest.with_suffix(dest.suffix + ".part")
                tmp.write_bytes(data)
                tmp.replace(dest)
                print(dest.name, flush=True)
                return
            except (ValueError, httpx.HTTPError):
                if attempt == 2:
                    raise

    with ThreadPoolExecutor(max_workers=3) as pool:
        list(
            pool.map(
                fetch,
                sorted(
                    manifest["files"].items(),
                    key=lambda kv: (
                        not kv[0].startswith(
                            (
                                "web/",
                                "models/tinylid",
                                "models/ta-",
                                "models/hi-",
                                "models/en-ru",
                            )
                        )
                    ),
                ),
            )
        )
    print("Verified", len(manifest["files"]), "files")


if __name__ == "__main__":
    install(Path(sys.argv[1]) if len(sys.argv) > 1 else HOME / "tinyasr")
