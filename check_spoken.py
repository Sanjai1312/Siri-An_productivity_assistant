"""Live acoustic command check, with an isolated Skip Ad button in the configured browser."""

import sys
import time

import win32com.client
import win32gui
from playwright.sync_api import sync_playwright
from pycaw.pycaw import AudioUtilities
from pywinauto import Desktop

import desktop


def say_command(command):
    w = Desktop(backend="uia").window(title="Siri")

    def labels():
        return [e.window_text() for e in w.descendants() if e.is_visible()]

    def until(needle, seconds=14):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if any(s.startswith(needle) for s in labels()):
                return
            time.sleep(0.15)
        raise RuntimeError("Did not observe " + needle)

    until("Listening for hey siri", 20)
    assert not AudioUtilities.GetSpeakers().EndpointVolume.GetMute()
    s = win32com.client.Dispatch("SAPI.SpVoice")
    s.Volume = 95
    s.Speak("Hey Siri", 16)
    until("Recording", 6)
    s.Rate = -2
    time.sleep(0.22)
    s.Speak(command, 16)
    print("Played", command)
    until("Transcribing", 5)
    until("Completed", 22)
    print("Dashboard reports completion")


def check():
    if "--chatgpt" in sys.argv:
        say_command("Open Chat GPT")
        for _ in range(30):
            if "ChatGPT" in win32gui.GetWindowText(win32gui.GetForegroundWindow()):
                print("ChatGPT tab visible")
                return
            time.sleep(0.3)
        raise RuntimeError("No ChatGPT tab detected")
    import gx
    from store import settings

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=False,
            **(
                {"executable_path": str(gx.executable())}
                if settings()["browser"] == "opera_gx"
                else {"channel": settings()["browser"]}
            ),
        )
        try:
            p = browser.new_page()
            p.set_content(
                """<title>Siri spoken skip test</title><video controls></video><button style="font:32px Arial" onclick="this.remove();document.querySelector('p').textContent='Resumed'">Skip Ad</button><p>Ad playing</p>"""
            )
            p.bring_to_front()
            p.wait_for_timeout(800)
            desktop.focus(desktop.target("Siri spoken skip test"))
            assert "Siri spoken skip test" in win32gui.GetWindowText(
                win32gui.GetForegroundWindow()
            )
            say_command(
                "Skip ad" if "--short" in sys.argv else "Click the skip ad button"
            )
            p.get_by_text("Resumed", exact=True).wait_for(timeout=10000)
            print("Verified button removed and page resumed")
        finally:
            browser.close()


if __name__ == "__main__":
    check()
