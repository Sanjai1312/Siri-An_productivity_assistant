"""Exercise a running Siri through real speakers. No direct command injection."""

import time

import win32com.client
from pycaw.pycaw import AudioUtilities
from pywinauto import Desktop


def check():
    app = Desktop(backend="uia").window(title="Siri")

    def labels():
        return [e.window_text() for e in app.descendants() if e.is_visible()]

    def wait_for(pred, limit=12):
        end = time.monotonic() + limit
        while time.monotonic() < end:
            if pred(labels()):
                return True
            time.sleep(0.12)
        return False

    assert wait_for(lambda ls: "Listening for hey siri" in ls), (
        "Enable local wake first"
    )
    assert not AudioUtilities.GetSpeakers().EndpointVolume.GetMute()
    before = sum(t.count("CPU ") for t in labels())
    voice = win32com.client.Dispatch("SAPI.SpVoice")
    voice.Volume = 85
    voice.Speak("Hey Siri", 16)
    assert wait_for(lambda ls: any(t.startswith("Recording") for t in ls), 5), (
        "Wake not detected"
    )
    print("Wake detected by dashboard")
    voice.Speak("Status.", 16)
    assert wait_for(
        lambda ls: sum(t.count("CPU ") for t in ls) > before and "Completed" in ls, 22
    ), "Status response missing"
    print("Completed live voice request")
    assert wait_for(lambda ls: "Listening for hey siri" in ls, 22), (
        "Listener did not rearm"
    )
    print("Wake listener rearmed")


if __name__ == "__main__":
    check()
