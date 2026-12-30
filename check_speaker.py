"""Synthetic speaker and echo regression tests. No user profile is accessed."""

import tempfile
import wave
from pathlib import Path

import numpy as np
import win32com.client

from speaker import Playback, Speaker, unit


def say(path, speaker, text, rate=0):
    v = win32com.client.Dispatch("SAPI.SpVoice")
    v.Voice = v.GetVoices().Item(speaker)
    v.Rate = rate
    file = win32com.client.Dispatch("SAPI.SpFileStream")
    file.Format.Type = 18
    file.Open(str(path), 3, False)
    v.AudioOutputStream = file
    v.Speak(text, 16)
    file.Close()
    with wave.open(str(path)) as f:
        return f.readframes(f.getnframes())


def check():
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)

        def voice(*args):
            return say(tmp / "speech.wav", *args)

        model = Speaker()
        phrase = "Hey Siri"
        samples = [voice(0, phrase, i) for i in (-1, 0, 1)] + [
            voice(0, "Please show me the weather today"),
            voice(0, "Set a timer for five minutes"),
        ]
        vectors = [model.vector(s) for s in samples]
        assert all(v is not None for v in vectors)
        model.save(vectors, tmp / "profile")
        model = Speaker()
        model.load(tmp / "profile")
        print("Enrollment similarities", np.round(model.profile @ model.profile.T, 2))
        assert not model.matches(bytes(32000))
        for i in range(3):
            for wake, txt in [(True, phrase), (False, "Open the WhatsApp")]:
                x = voice(i, txt, -2)
                print(
                    i,
                    txt,
                    round(float(model.vector(x) @ unit(model.profile.mean(axis=0))), 3),
                    model.matches(x, wake),
                )
                assert model.matches(x, wake) == (i == 0)
        own = np.frombuffer(voice(0, phrase, -1), np.int16).astype(float)
        other = np.frombuffer(
            voice(1, "The next video starts in five seconds."), np.int16
        ).astype(float)
        p = Playback()

        def mixed(level):
            result = []
            for i in range(0, len(own) - 1599, 1600):
                ref = other[i : i + 1600]
                data = (
                    (own[i : i + 1600] * level + ref * 0.45)
                    .clip(-32768, 32767)
                    .astype(np.int16)
                )
                result.append(p.filter(data.tobytes(), np.pad(ref, (342, 431)))[0])
            return b"".join(result)

        assert np.frombuffer(mixed(0), np.int16).std() < 30
        assert model.matches(mixed(1), True)
        print("Overlapping speech passed")


if __name__ == "__main__":
    check()
