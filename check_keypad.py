"""Exercise Windows shortcut events over a disposable editor with Siri hidden."""

import ctypes
import time
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QLineEdit

from main import Dashboard, startup

user = ctypes.windll.user32


def test():
    session = startup.Session()
    assert not session.duplicate
    _app = QApplication([])

    def pump(ms):
        for _ in range(ms // 10):
            _app.processEvents()
            time.sleep(0.01)

    with patch.object(Dashboard, "submit"):
        w = Dashboard()
        pad = QLineEdit()
        pad.setWindowTitle("Siri keypad test")
        pad.show()
        pad.activateWindow()
        pump(1700)
        pad.raise_()
        pad.activateWindow()
        for _ in range(160):
            pump(100)
            if user.GetForegroundWindow() == int(pad.winId()):
                break

        def key(vk, scan, flags=0):
            assert user.GetForegroundWindow() == int(pad.winId())
            user.keybd_event(vk, scan, flags, 0)
            user.keybd_event(vk, scan, flags | 2, 0)
            pump(120)

        def chord(vk, scan, flags=0):
            user.keybd_event(160, 42, 0, 0)
            try:
                key(vk, scan, flags)
            finally:
                user.keybd_event(160, 42, 2, 0)
                pump(130)

        def lock():
            return user.GetKeyState(144) & 1

        initial = lock()
        try:
            assert w.shift_registered
            chord(50, 3)
            assert pad.text() == "@" and not w.voice.until
            chord(40, 80, 1)
            assert not w.voice.until
            print("Top-row @ and dedicated arrow preserved")
            for state in (initial, 1 - initial):
                if lock() != state:
                    key(144, 69, 1)
                assert lock() == state
                w.voice.until = 0
                chord(98, 80)
                print(
                    "Num Lock",
                    state,
                    "wake",
                    w.voice.until > time.monotonic(),
                    "orb",
                    w.orb.isVisible(),
                )
                assert w.voice.until > time.monotonic()
                for _ in range(30):
                    pump(100)
                    if w.orb.isVisible():
                        break
                print(
                    "visible",
                    w.orb.isVisible(),
                    w.isVisible(),
                    pad.text() == "@",
                    ascii(w.mic.text()),
                )
                assert w.orb.isVisible() and not w.isVisible() and pad.text() == "@"
            w.voice.until = 0
            w.call_button.click()
            assert w.voice.until > time.monotonic()
            print("Wake Siri button passed")
        finally:
            if initial != lock():
                user.keybd_event(144, 69, 1, 0)
                user.keybd_event(144, 69, 3, 0)
                pump(150)
            w.shutdown()
            w.worker_thread.join(3)
            if w.agent:
                w.agent.brain.close()
            pad.close()


if __name__ == "__main__":
    test()
