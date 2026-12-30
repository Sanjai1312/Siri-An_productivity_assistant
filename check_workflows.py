import tempfile
from pathlib import Path
from unittest.mock import patch

import win32con
import win32gui

import desktop
from agent import Agent
from store import settings


def run():
    if "Calculator" in desktop.windows().values():
        raise RuntimeError("Close Calculator before test")
    c = settings()
    c.update(regular_gx=False, provider="local", vision=True, history=False)

    def approve(p):
        return p.split(" ")[0] in (
            "calculate",
            "screen",
            "visit",
            "follow",
            "page_vision",
        )

    with tempfile.TemporaryDirectory() as folder, patch("browser.HOME", Path(folder)):
        a = Agent(c, lambda key, value: print(key, value[:340], flush=True), approve)
        try:
            r = a.run("calculate 37 times 12")
            print("Arithmetic", bool(r and "444" in r))
            a.run('/screen Calculator "What type of application is shown?"')
            a.run("/visit https://docs.python.org/3/")
            a.run('/follow "Tutorial" "The Python Tutorial"')
            a.run('/page_vision "What does this page show?"')
            a.run("open chatgpt")
        finally:
            a.close()
            for h, t in desktop.windows().items():
                if t == "Calculator":
                    win32gui.PostMessage(h, win32con.WM_CLOSE, 0, 0)


if __name__ == "__main__":
    run()
