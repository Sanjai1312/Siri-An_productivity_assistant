"""Exercise repeat app launches against newly created test windows only."""

import time

import win32con as wc
import win32gui as gui

from agent import Agent
from installed_apps import key, scan
from store import settings


def check():
    agent = Agent(settings(), lambda *_: None, lambda _: False)
    try:
        for name in ("Character Map", "Clock", "File Explorer"):

            def windows():
                return [
                    w for w in scan() if key(w.name) == key(name) or w.title == name
                ]

            if windows():
                print("Skipped an existing window", name)
                continue
            cmd = "Hey Siri, open " + name
            first = agent.run(cmd)
            time.sleep(0.6)
            targets = windows()
            print(first, [(w.name, w.executable) for w in targets])
            assert len(targets) == 1
            h = targets[0].hwnd
            try:
                gui.ShowWindow(h, wc.SW_MINIMIZE)
                time.sleep(0.4)
                assert gui.IsIconic(h)
                for n in range(2):
                    result = agent.run(cmd)
                    time.sleep(0.4)
                    print(
                        name,
                        n + 1,
                        result,
                        "same window",
                        [w.hwnd for w in windows()] == [h],
                        "foreground",
                        gui.GetForegroundWindow() == h,
                    )
                    assert (
                        [w.hwnd for w in windows()] == [h]
                        and gui.GetForegroundWindow() == h
                        and not gui.IsIconic(h)
                    )
            finally:
                if targets[0] in windows():
                    gui.PostMessage(h, wc.WM_CLOSE, 0, 0)
                    time.sleep(0.4)
    finally:
        agent.close()


if __name__ == "__main__":
    check()
