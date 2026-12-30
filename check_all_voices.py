"""Offline all-voice replay with real Vosk, Whisper and three Windows voices."""

import json
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from check_speaker import say
from inputs import parse
from store import settings
from voice import Voice


def check():
    config = settings()
    config.update(owner_only=False, speech="local", language="en", phrase="hey siri")
    heard = []

    def event(key, value):
        if key == "HEARD":
            heard.append(json.loads(value)[1])
            v.quit.set()
        if key == "MIC" and value.startswith("No speech"):
            v.quit.set()
        if key == "MIC" and value.startswith("Error"):
            raise AssertionError(value)

    v = Voice(config, event)
    with (
        tempfile.TemporaryDirectory() as td,
        patch("voice.PROFILE", Path(td) / "missing"),
        patch("voice.Speaker", side_effect=AssertionError("Voice check attempted")),
    ):

        def replay(data, manual=False):
            v.quit.clear()
            v.wake.clear() if manual else v.wake.set()
            v.until = time.monotonic() + 8 if manual else 0
            heard.clear()
            audio = iter(
                data[i : i + 3200].ljust(3200, b"\0") for i in range(0, len(data), 3200)
            )

            def read(n):
                frame = next(audio, None)
                if frame is None:
                    v.quit.set()
                    return bytes(3200), False
                return frame, False

            with (
                patch("voice.sd.RawInputStream") as mic,
                patch("voice.Playback") as playback,
            ):
                mic.return_value.__enter__.return_value.read.side_effect = read
                clean = playback.return_value.__enter__.return_value
                clean.clean.side_effect = lambda pcm: (pcm, False)
                clean.reference.return_value = None
                v.listen()
            return list(heard)

        for speaker in range(3):
            for manual in (False, True):
                words = "Open Opera" if manual else "Hey Siri open Opera"
                pcm = say(Path(td) / "test.wav", speaker, words) + bytes(32000 * 4)
                result = replay(pcm, manual)
                print(
                    "speaker",
                    speaker,
                    "manual" if manual else "wake",
                    ascii(result),
                    flush=True,
                )
                assert [parse(x) for x in result] == [["opera"]]
        assert not replay(bytes(32000 * 10), True)
        assert not v.match_wake_frames([pcm] * 11, [True] * 11)
        print("Silence and playback rejection passed")


if __name__ == "__main__":
    check()
