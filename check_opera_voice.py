"""Replay synthetic commands through the listener without using the microphone."""

import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from check_speaker import say
from inputs import parse
from speaker import Speaker
from store import settings
from voice import Voice


def check():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "voice.wav"

        def speech(text, rate=0):
            return say(path, 0, text, rate)

        owner = Speaker()
        samples = [speech("Hey Siri", r) for r in (-1, 0, 1)] + [
            speech("Please open my calendar"),
            speech("What is the weather like this morning?"),
        ]
        profile = path.with_suffix(".dpapi")
        owner.save([owner.vector(x) for x in samples], profile)
        c = settings()
        c.update(speech="local", language="en", phrase="hey siri")
        events = []

        def emit(key, value):
            if key in ("MIC", "HEARD"):
                events.append(value)
            if key == "HEARD" or value.startswith("Error"):
                v.quit.set()

        v = Voice(c, emit)
        v.c["owner_only"] = True
        v.owner = owner
        v.wake.set()
        for rate in (0, 2, 4, -1):
            events.clear()
            v.quit.clear()
            v.until = 0
            v.recognizer()
            stream = (
                speech("Hey Siri open Opera", rate)
                if rate != -1
                else speech("Hey Siri") + bytes(9600) + speech("Open Opera")
            )
            stream += bytes(32000 * 11)
            frames = iter(
                stream[i : i + 3200] for i in range(0, len(stream) - 3199, 3200)
            )

            def read(n, frames=frames):
                frame = next(frames, None)
                if frame is None:
                    v.quit.set()
                    frame = bytes(3200)
                return frame, False

            with (
                patch("voice.PROFILE", profile),
                patch("voice.sd.RawInputStream") as mic,
                patch("voice.Playback") as playback,
            ):
                mic.return_value.__enter__.return_value.read.side_effect = read
                clean = playback.return_value.__enter__.return_value
                clean.clean.side_effect = lambda data: (data, False)
                clean.reference.return_value = None
                v.listen()
            print(rate, ascii(events), flush=True)
            assert [parse(json.loads(e)[1]) for e in events if e.startswith("[")] == [
                ["opera"]
            ]


if __name__ == "__main__":
    check()
