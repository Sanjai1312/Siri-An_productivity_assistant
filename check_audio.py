"""Short acoustic test. Keep PCM in memory and never dispatch recognized commands."""

import time

import numpy as np
import sounddevice as sd
import win32com.client
from pycaw.pycaw import AudioUtilities

from store import settings
from voice import Voice


def test():
    c = settings()
    c.update(speech="local", language="en", whisper="tiny", phrase="hey siri")
    v = Voice(c, print)
    v.recognizer()
    out = AudioUtilities.GetSpeakers().EndpointVolume
    if out.GetMute() or not out.GetMasterVolumeLevelScalar():
        raise RuntimeError("Speakers muted or at zero. System settings left unchanged.")
    speaker = win32com.client.Dispatch("SAPI.SpVoice")
    speaker.Volume = c["volume"]
    speaker.Rate = c["rate"]

    def capture(message):
        device = c["microphone"]
        pcm = sd.rec(
            64000,
            samplerate=16000,
            device=None if device < 0 else device,
            channels=1,
            dtype="int16",
        )
        time.sleep(0.65)
        speaker.Speak(message, 16)
        sd.wait()
        x = pcm.astype(float).reshape(-1, 1600)
        rms = x.std(axis=1)
        print(
            message,
            "ambient RMS",
            round(np.median(rms[:5])),
            "max RMS",
            round(max(rms)),
            "peak",
            round(abs(x).max()),
        )
        return pcm.tobytes()

    samples = capture("Hey Siri")
    hit = any(v.detected(samples[i : i + 3200]) for i in range(0, len(samples), 3200))
    command = capture("Open the calculator.")
    text = v.transcribe(command).lower()
    print("Wake matched:", hit, "Command matched:", "calculator" in text)
    assert hit and "calculator" in text


if __name__ == "__main__":
    test()
