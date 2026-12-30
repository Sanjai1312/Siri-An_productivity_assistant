"""Opt-in speaker/microphone test for the running Siri window. No audio is saved."""

import time

import win32com.client
import win32gui as gui
from pycaw.pycaw import AudioUtilities


def visible():
    h = gui.FindWindow(None, "Siri Voice")
    return h if h and gui.IsWindowVisible(h) else None


def check():
    assert not AudioUtilities.GetSpeakers().EndpointVolume.GetMute(), "Speakers muted"
    dashboard = gui.FindWindow(None, "Siri")
    assert dashboard and not visible(), "Wait for standby with Siri open"
    minimized = gui.IsIconic(dashboard)
    speech = win32com.client.Dispatch("SAPI.SpVoice")
    speech.Volume = 88
    old = gui.GetForegroundWindow()
    start = time.monotonic()
    speech.Speak("Hey Siri", 16)
    until = time.monotonic() + 6
    while not visible() and time.monotonic() < until:
        time.sleep(0.05)
    h = visible()
    assert h, "Wake phrase was not detected"
    left, top, right, bottom = gui.GetWindowRect(h)
    print("Live wake triggered orb", left, top, right, bottom, flush=True)
    assert gui.GetForegroundWindow() != h
    print("Focus preserved", old == gui.GetForegroundWindow(), flush=True)
    assert gui.IsIconic(dashboard) == minimized
    assert gui.WindowFromPoint(((left + right) // 2, (top + bottom) // 2)) != h
    end = time.monotonic() + 28
    while visible() and time.monotonic() < end:
        time.sleep(0.12)
    assert not visible(), "Overlay did not return to standby"
    print("Duration", round(time.monotonic() - start, 1))
    print(
        "Returned to standby. Dashboard stayed minimized:",
        bool(gui.IsIconic(dashboard)),
    )


if __name__ == "__main__":
    check()
