import tempfile
import wave
from pathlib import Path

import win32com.client

from store import settings
from voice import Voice


def synth(path, text):
    voice = win32com.client.Dispatch("SAPI.SpVoice")
    stream = win32com.client.Dispatch("SAPI.SpFileStream")
    stream.Format.Type = 18
    stream.Open(str(path), 3, False)
    voice.AudioOutputStream = stream
    voice.Speak(text, 16)
    stream.Close()
    with wave.open(str(path)) as w:
        assert w.getframerate() == 16000
        return w.readframes(w.getnframes()) + bytes(32000)


def check():
    with tempfile.TemporaryDirectory() as d:
        c = settings()
        c.update(speech="local", phrase="hey siri", language="en")
        v = Voice(c, print)
        v.recognizer()
        pcm = synth(Path(d) / "wake.wav", "Hey Siri")
        hit = any(v.detected(pcm[i : i + 3200]) for i in range(0, len(pcm), 3200))
        text = v.transcribe(synth(Path(d) / "voice.wav", "Open the calculator."))
        print("Wake", hit, "Transcript", text)
        assert hit and "calculator" in text.lower()
        return text


if __name__ == "__main__":
    check()
