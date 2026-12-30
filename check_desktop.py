import time

import win32con
import win32gui

import desktop
from agent import Agent
from check_voice import check
from store import settings


def run():
    transcript = check()
    before = desktop.windows()
    if any("calculator" in t.lower() for t in before.values()):
        raise RuntimeError("Calculator already open. Skipped to preserve session.")
    c = settings()
    a = Agent(c, print, lambda prompt: prompt.strip() == 'open_app ["calculator"]')
    try:
        result = a.run(transcript)
        assert result and "Window present" in result
        time.sleep(1.4)
        ui = a.run("/controls Calculator")
        assert ui and "Button" in ui
    finally:
        a.close()
        for h, t in desktop.windows().items():
            if h not in before and t == "Calculator":
                win32gui.PostMessage(h, win32con.WM_CLOSE, 0, 0)


if __name__ == "__main__":
    run()
