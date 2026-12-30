"""Opt-in laptop playback test. Uses test speech only, no commands executed."""

import tempfile
from pathlib import Path

import numpy as np
import sounddevice as sd
import win32com.client
from pycaw.pycaw import AudioUtilities

from check_speaker import say
from speaker import Playback, Speaker
from store import settings
from voice import Voice


def check():
    assert not AudioUtilities.GetSpeakers().EndpointVolume.GetMute()
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)

        def sample(i, txt, rate=0):
            return say(tmp / "test.wav", i, txt, rate)

        s = Speaker()
        samples = [sample(0, "Hey Siri", i) for i in (-1, 0, 1)] + [
            sample(0, "Please open my calendar"),
            sample(0, "What is the weather like this morning?"),
        ]
        s.save([s.vector(x) for x in samples], tmp / "test.dpapi")
        v = Voice(settings(), lambda *_: None)
        v.recognizer()
        v.c["owner_only"] = True
        v.owner = s

        def verify(frames):
            recent = []
            hits = []
            v.rec.Reset()
            for i, (pcm, e) in enumerate(frames):
                recent = (recent + [(pcm, e)])[-12:]
                if v.detected(pcm):
                    v.rec.Reset()
                    window = recent + frames[i + 1 : i + 3]
                    if v.match_wake_frames(
                        [x[0] for x in window], [x[1] for x in window]
                    ):
                        hits.append(i)
            return hits

        sapi = win32com.client.Dispatch("SAPI.SpVoice")
        sapi.Volume = 88
        dev = settings()["microphone"]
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
            for i in range(2):
                sapi.Voice = sapi.GetVoices().Item(i)
                sapi.Speak(
                    "Hey Siri. Hey Siri."
                    if i == 0
                    else "This is a sample of a video playing on your laptop.",
                    17,
                )
                data = []
                output_hit = False
                for n in range(40):
                    frame = bytes(mic.read(1600)[0])
                    data.append((frame, p.reference()))
                    if n in (12, 18, 25):
                        output_hit |= v.playback_wake(p)

                def combine(added):
                    out = []
                    for j, (frame, ref) in enumerate(data):
                        x = np.frombuffer(frame, np.int16).astype(float)
                        if added and j >= 8:
                            part = np.frombuffer(
                                added[(j - 8) * 3200 : (j - 7) * 3200], np.int16
                            )
                            x[: len(part)] += part * 0.55
                        block = np.clip(x, -32768, 32767).astype(np.int16).tobytes()
                        out.append(
                            p.filter(block, ref) if ref is not None else (block, False)
                        )
                    return out

                clean = combine(None)
                print(
                    "Output reference blocks",
                    sum(r is not None for _, r in data),
                    "echo blocks",
                    sum(e for _, e in clean),
                    "mic levels",
                    int(np.frombuffer(b"".join(f for f, _ in data), np.int16).std()),
                    int(np.frombuffer(b"".join(f for f, _ in clean), np.int16).std()),
                )
                print(
                    "Raw wake",
                    verify([(f, False) for f, _ in data]),
                    "filtered wake",
                    verify(clean),
                )
                print("Digital playback wake detected", output_hit)
                assert output_hit == (i == 0)
                assert any(r is not None for _, r in data)
                assert not verify(clean)
                if i:
                    hits = verify(combine(samples[1]))
                    print("Overlapping simulated near voice", hits)
                    assert hits


if __name__ == "__main__":
    check()
