"""Opt-in personal wake test in an isolated GX session. No actions or audio files."""

import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import sounddevice as sd

from browser import Browser
from check_youtube import state
from speaker import Playback, Speaker, unit
from store import settings
from voice import Voice


def run(seconds):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QLabel

    app = QApplication([])
    cue = QLabel()
    cue.setWindowFlags(
        Qt.Tool
        | Qt.WindowStaysOnTopHint
        | Qt.FramelessWindowHint
        | Qt.WindowDoesNotAcceptFocus
    )
    cue.setStyleSheet(
        "background:#113c91;color:white;font: bold 15pt 'Segoe UI';padding:18px"
    )
    cue.move(42, 64)
    msg = "Listening for your voice..."

    def display():
        cue.setText(
            "VOICE TEST   •   Speak now\nSay 'Hey Siri' three times.\nPause 3 seconds between phrases.\n"
            + msg
        )
        cue.adjustSize()
        cue.show()
        app.processEvents()

    cfg = settings()
    owner = Speaker()
    owner.load()
    v = Voice(cfg, lambda *_: None)
    v.recognizer()
    import json

    import vosk

    def reset():
        v.rec = vosk.KaldiRecognizer(v.vosk, 16000, json.dumps(["hey siri", "[unk]"]))

    reset()
    dev = cfg["microphone"]
    with tempfile.TemporaryDirectory() as d, patch("browser.HOME", Path(d)):
        b = Browser(SimpleNamespace(c=cfg))
        try:
            page = b.current()
            b.visit("https://www.youtube.com/watch?v=MFzDaBzBlL0", new=False)
            page.bring_to_front()
            for _ in range(30):
                page.wait_for_timeout(500)
                st = state(page)
                if st["playing"] and st["audible"] and st["t"] > 0.4:
                    break
                play = page.locator(".ytp-large-play-button:visible")
                if play.count() == 1:
                    play.click(timeout=2000)
            print(page.title(), st, flush=True)
            if not st["playing"] or not st["audible"]:
                return
            with (
                Playback() as p,
                sd.RawInputStream(
                    device=None if dev < 0 else dev,
                    samplerate=16000,
                    channels=1,
                    dtype="int16",
                    blocksize=1600,
                ) as mic,
            ):
                display()
                start = time.monotonic()
                recent = []
                echoes = []
                levels = []
                refs = 0
                for i in range(seconds * 10):
                    app.processEvents()
                    raw = bytes(mic.read(1600)[0])
                    frame, echo = p.clean(raw)
                    refs += int(p.reference() is not None)
                    levels.append(np.frombuffer(frame, np.int16).std())
                    recent = (recent + [frame])[-12:]
                    echoes = (echoes + [echo])[-10:]
                    final = v.rec.AcceptWaveform(frame)
                    phrase = json.loads(
                        v.rec.Result() if final else v.rec.PartialResult()
                    ).get("text" if final else "partial", "")
                    for word in ("hey siri",):
                        if word in phrase:
                            v.c["owner_only"] = True
                            v.owner = owner
                            ok = v.verify_wake(mic, p, recent, echoes)
                            pcm = b"".join(recent[-11:])
                            vec = owner.vector(pcm)
                            output = v.playback_wake(p)
                            st = state(page)
                            msg = word.title() + (
                                "   •   Voice matched"
                                if ok
                                else "   •   Heard, voice not verified"
                            )
                            display()
                            scores = (
                                []
                                if vec is None
                                else [
                                    round(float(vec @ unit(a.mean(axis=0))), 2)
                                    for a in (owner.profile[:3], owner.profile)
                                ]
                            )
                            print(
                                round(time.monotonic() - start, 1),
                                word,
                                "scores",
                                scores,
                                "out",
                                output,
                                "echo",
                                sum(echoes),
                                "accepted",
                                ok,
                                "playing",
                                st["playing"],
                                round(st["t"], 1),
                                flush=True,
                            )
                            reset()
                            recent.clear()
                            echoes.clear()
                            break
                    if i % 50 == 49:
                        st = state(page)
                        print(
                            i // 10 + 1,
                            "video",
                            round(st["t"], 1),
                            st["playing"],
                            "ref",
                            refs,
                            "peak",
                            int(max(levels)),
                            flush=True,
                        )
                        refs = 0
                        levels.clear()
                        if not st["playing"] and i > 100:
                            page.wait_for_timeout(1200)
                            if not state(page)["playing"]:
                                break
        finally:
            b.close()


if __name__ == "__main__":
    run(int(sys.argv[1]) if len(sys.argv) > 1 else 55)
