"""Local TinyASR file decoder for 16 kHz mono float32 utterances."""

from pathlib import Path
import numpy as np
import gzip
import json
import time
from contextlib import contextmanager

import wasmtime as wasm


class TinyASR:
    def __init__(self, folder):
        engine = wasm.Engine()
        module = wasm.Module.from_file(engine, str(folder / "tinyasr.wasm"))
        self.store = wasm.Store(engine)
        self.store.set_limits(memory_size=384 * 1024 * 1024)
        clock = wasm.Func(
            self.store, wasm.FuncType([], [wasm.ValType.f64()]), time.monotonic
        )
        self.exports = wasm.Instance(self.store, module, [clock]).exports(self.store)
        self.memory = self.exports["memory"]
        self.folder = folder
        self.languages = json.loads(
            Path(__file__).with_name("tinyasr_models.json").read_text("utf8")
        )["languages"]
        self.model = self.loaded = None
        with self.buffer(self.read("tinylid.bin")) as lid:
            self.lid = self.lcall("load", *lid)
            if not self.lid:
                raise RuntimeError("Cannot load TinyLID")
        self.codes = [
            self.string(self.lcall("language", self.lid, i))
            for i in range(self.lcall("num_languages", self.lid))
        ]

    def lcall(self, name, *args):
        return self.exports["tinylid_" + name](self.store, *args)

    def read(self, name):
        return gzip.decompress((self.folder / (name + ".gz")).read_bytes())

    def predict(self, samples):
        size = len(self.codes) * 4
        clip = samples[: 16000 * 15]
        with (
            self.buffer(clip.astype("<f4", copy=False).tobytes()) as (p, _),
            self.buffer(bytes(size)) as (out, _),
        ):
            if self.lcall("predict", self.lid, p, len(clip), 16000, 0, out):
                raise RuntimeError("Language detection failed")
            probs = np.frombuffer(
                self.memory.read(self.store, out, out + size), dtype="<f4"
            )
        return dict(zip(self.codes, probs))

    def detect(self, samples, preferred):
        probs = self.predict(samples)
        for code in preferred:
            if code in probs:
                probs[code] *= (
                    4 if code == "hi" and probs.get("ur", 0) > probs[code] else 1.6
                )
        code = max(probs, key=probs.get)
        return {"zh": "zh-Hans", "no": "no-Bokm\u00e5l", "uz": "uz-Latn"}.get(
            code, code
        )

    def select(self, lang):
        filename = self.languages[lang]
        if self.loaded == filename:
            return
        if self.model:
            self.call("free", self.model)
            self.loaded = self.model = None
        with (
            self.buffer(self.read(filename)) as model,
            self.buffer(self.read("silero_vad.onnx")) as vad,
            self.buffer(bytes(512)) as error,
        ):
            self.model = self.call("load", *model, *vad, *error)
            if not self.model:
                raise RuntimeError(self.string(error[0]))
            self.loaded = filename

    def call(self, name, *args):
        return self.exports["tinyasr_" + name](self.store, *args)

    @contextmanager
    def buffer(self, data):
        ptr = self.call("alloc", len(data))
        if not ptr:
            raise MemoryError("TinyASR allocation failed")
        try:
            self.memory.write(self.store, data, ptr)
            yield ptr, len(data)
        finally:
            self.call("dealloc", ptr, len(data))

    def string(self, ptr):
        raw = self.memory.read(self.store, ptr, ptr + 262144)
        return raw[: raw.index(0)].decode()

    def transcribe(self, samples, lang):
        self.select(lang)
        with (
            self.buffer(lang.encode() + b"\0") as lang,
            self.buffer(bytes(512)) as error,
        ):
            session = self.call("file_new", self.model, lang[0], 4, *error)
            if not session:
                raise RuntimeError(self.string(error[0]))
        words = []

        def drain():
            while ptr := self.call("file_next", session):
                words.extend(json.loads(self.string(ptr)))

        try:
            for i in range(0, len(samples), 80000):
                chunk = samples[i : i + 80000]
                with self.buffer(chunk.astype("<f4", copy=False).tobytes()) as (ptr, _):
                    self.call("file_push", session, ptr, len(chunk))
                drain()
            self.call("file_finish", session)
            drain()
            return " ".join(w["text"] for w in words).strip()
        finally:
            self.call("file_free", session)
