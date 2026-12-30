"""Drive enrollment with synthetic samples, isolated from the real profile."""

import io
import os
import tempfile
from pathlib import Path
from unittest.mock import patch


def check():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QWidget

    from check_speaker import say
    from enroll import Enrollment
    from speaker import Speaker
    from store import settings
    from voice import Voice

    _app = QApplication([])
    parent = QWidget()
    parent.c = settings()
    dlg = Enrollment(parent)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        path = folder / "sample.dpapi"
        clips = [say(folder / "test.wav", 0, phrase) for phrase in dlg.prompts]
        original = Speaker.save

        class Mic:
            def __init__(self, **kwargs):
                self.pcm = io.BytesIO(bytes(6400) + clips[len(dlg.vectors)])

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def read(self, n):
                return self.pcm.read(n * 2).ljust(n * 2, b"\0"), False

        def advance():
            if dlg.recording:
                return
            if dlg.status.text().startswith(("Ready", "Sample accepted")):
                dlg.record.click()
            else:
                dlg.reject()

        tick = QTimer()
        tick.timeout.connect(advance)
        with (
            patch("enroll.sd.RawInputStream", Mic),
            patch("enroll.Playback") as playback,
            patch.object(Speaker, "save", lambda self, x: original(self, x, path)),
        ):
            playback.return_value.__enter__.return_value.reference.return_value = None
            tick.start(100)
            assert dlg.exec() == 1, dlg.status.text()
            tick.stop()
        s = Speaker()
        s.load(path)
        assert s.matches(clips[0], True)
        assert s.matches(say(folder / "test.wav", 0, "open WhatsApp"))
        assert not s.matches(say(folder / "test.wav", 1, "open WhatsApp"))
        print("Five enrollment steps and encrypted reload passed")
        owner = say(folder / "test.wav", 0, "Open WhatsApp")
        other = say(folder / "test.wav", 1, "Open WhatsApp")
        for command in [owner, other]:
            events = []
            v = Voice(parent.c, lambda k, x: events.append((k, x)))
            v.c["owner_only"] = True
            v.owner = s
            v.wake.set()

            class Replay(Mic):
                def __init__(self, **kwargs):
                    self.pcm = io.BytesIO(
                        bytes(9600) + clips[0] + bytes(22400) + command + bytes(64000)
                    )

                def __exit__(self, *args):
                    v.wake.clear()

                def read(self, n):
                    if self.pcm.tell() >= len(self.pcm.getbuffer()):
                        raise AssertionError("No wake")
                    return super().read(n)

            with (
                patch("voice.PROFILE", path),
                patch("voice.sd.RawInputStream", Replay),
                patch("voice.Playback") as p,
                patch.object(
                    v, "transcribe", return_value="Open WhatsApp"
                ) as transcribe,
            ):
                p.return_value.__enter__.return_value.reference.return_value = None
                p.return_value.__enter__.return_value.clean.side_effect = lambda x: (
                    x,
                    False,
                )
                with patch.object(
                    v,
                    "live",
                    side_effect=lambda: True if v.wake.is_set() else v.quit.set(),
                ):
                    v.listen()
                assert any(
                    k == "MIC" and x.startswith("Recording") for k, x in events
                ), events[-4:]
                assert transcribe.called == (command == owner), events[-4:]
                assert any(k == "HEARD" for k, x in events) == (command == owner)
        print("Verified wake and command gate passed")


if __name__ == "__main__":
    check()
