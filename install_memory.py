"""Download just the pinned CPU encoder and tokenizer for local semantic recall."""

import hashlib
from pathlib import Path

import httpx

from store import HOME

ROOT = HOME / "MiniLM"
FILES = {
    "onnx/model_quantized.onnx": "afdb6f1a0e45b715d0bb9b11772f032c399babd23bfc31fed1c170afc848bdb1",
    "tokenizer.json": "c17ed520ed8438736732a54957a69306b8822215",
}


def install():
    ROOT.mkdir(exist_ok=True)
    for name, digest in FILES.items():
        url = (
            "https://huggingface.co/Xenova/all-MiniLM-L6-v2/resolve/751bff37182d3f1213fa05d7196b954e230abad9/"
            + name
        )
        response = httpx.get(url, follow_redirects=True, timeout=120)
        response.raise_for_status()
        data = response.content
        actual = (
            hashlib.sha256(data).hexdigest()
            if name.endswith(".onnx")
            else hashlib.sha1(
                f"blob {len(data)}\0".encode() + data, usedforsecurity=False
            ).hexdigest()
        )
        if actual != digest:
            raise ValueError("Unexpected model file")
        target = ROOT / Path(name).name
        tmp = target.with_suffix(".tmp")
        tmp.write_bytes(data)
        tmp.replace(target)


if __name__ == "__main__":
    install()
