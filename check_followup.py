"""Run the actual listener with scripted audio and the real floating indicator."""

import os
import time
from types import SimpleNamespace
from unittest.mock import Mock, patch


def check():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtTest import QTest

    from main import Dashboard, QApplication, Voice, VoiceOrb, settings

    _app = QApplication([])
    v = Voice(settings(), Mock())
    v.wake.set()
    v.until = time.monotonic() + 9
    v.c["owner_only"] = True
    v.owner = Mock()
    v.owner.matches.side_effect = [False, True]

    class Mic:
        def __init__(self, **kwargs):
            self.index = 0

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self, n):
            self.index += 1
            if self.index > 40:
                raise AssertionError("No endpoint")
            return (
                b"\x00\x04" if self.index in (1, 2, 3, 4, 16, 17) else bytes(2)
            ) * n, False

    events = []

    def emit(k, x):
        events.append((k, x))
        if k == "HEARD" or x.startswith("Error"):
            v.quit.set()

    v.emit = emit
    with (
        patch("voice.PROFILE") as profile,
        patch("voice.Playback") as play,
        patch("voice.sd.RawInputStream", Mic),
        patch.object(v, "recognizer"),
        patch.object(v, "transcribe", return_value="status") as transcribe,
    ):
        profile.exists.return_value = True
        play.return_value.__enter__.return_value.clean.side_effect = lambda x: (
            x,
            False,
        )
        v.listen()
        assert v.owner.matches.call_count == 2, events[-4:]
        assert transcribe.call_count == 1
        assert ("MIC", "Recording · Say again") in events
        assert sum(k == "HEARD" for k, x in events) == 1
    v.quit.clear()
    orb = VoiceOrb()
    w = SimpleNamespace(
        voice=v,
        orb=orb,
        busy=False,
        c=v.c,
        follow_epoch=v.epoch,
        mic=Mock(),
        tray=Mock(),
    )
    w.begin_followup = lambda: Dashboard.begin_followup(w)

    def send(k, x):
        Dashboard.event_received(w, k, x)

    orb.display("Done", 0.1)
    send("TTS", "start")
    QTest.qWait(600)
    assert orb.isVisible() and orb.speaking
    send("TTS", "end")
    QTest.qWait(950)
    assert orb.isVisible() and orb.mode == "Listening" and v.until > time.monotonic()
    send("MIC", "Recording · Say again")
    assert orb.isVisible() and orb.mode == "Say again"
    send("MIC", "Transcribing · local")
    assert orb.mode == "Thinking"
    send("MIC", "Standby")
    QTest.qWait(700)
    assert not orb.isVisible()
    print(
        "Paused speech, rejected speaker retry, spoken reply, follow-up and idle fade passed."
    )


if __name__ == "__main__":
    check()
