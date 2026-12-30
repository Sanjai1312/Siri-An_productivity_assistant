"""Live test using the actual dashboard. Only a weather draft is permitted."""

import time

import inputs
from main import STYLE, Dashboard, QApplication, QLabel, Qt, QTimer, startup


class WeatherTest(Dashboard):
    monitoring = False
    samples = 0
    gaps = 0

    def submit(self, t, voice=False):
        parsed = inputs.parse(t)
        if "weather" in t.lower() and len(t) < 75:
            print("Test transcript", ascii(t), flush=True)
        if not voice or parsed != [
            "input_control",
            "type",
            "weather",
            "chatgpt_prompt",
        ]:
            print("Blocked non-test command", flush=True)
            self.orb.display("Try again", 2)
            return
        super().submit(t, voice)

    def observe(self):
        if self.monitoring:
            self.samples += 1
            self.gaps += int(not self.orb.isVisible())

    def event_received(self, key, value):
        super().event_received(key, value)
        if key == "MIC" and value.startswith("Recording"):
            self.monitoring = True
        if key in ("MIC", "COMPLETED", "FAILED", "REVIEW", "HEARD", "RUNNING"):
            self.observe()
            print(
                round(time.monotonic() - start, 1),
                key,
                ascii(value) if key != "HEARD" else "",
                self.orb.mode,
                self.samples,
                self.gaps,
                flush=True,
            )
            if key == "MIC" and value.startswith(("Standby", "Voice not matched")):
                self.monitoring = False
            if key in ("COMPLETED", "FAILED", "REVIEW"):
                QTimer.singleShot(4600, app.quit)
        if key == "LEVEL":
            self.observe()


if __name__ == "__main__":
    session = startup.Session()
    assert not session.duplicate
    start = time.monotonic()
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(STYLE)
    w = WeatherTest()
    app.aboutToQuit.connect(w.shutdown)
    timer = QTimer()
    timer.timeout.connect(w.observe)
    timer.start(40)
    cue = QLabel(
        "SIRI   /   LIVE TEST\nSay “Hey Siri, type weather in the ChatGPT text box”"
    )
    cue.setWindowFlags(
        Qt.Tool
        | Qt.WindowStaysOnTopHint
        | Qt.FramelessWindowHint
        | Qt.WindowDoesNotAcceptFocus
    )
    cue.setStyleSheet(
        "background:#174795;color:white;font:bold 14pt 'Segoe UI';padding:12px"
    )
    cue.move(48, 155)
    QTimer.singleShot(2000, cue.show)
    QTimer.singleShot(85000, app.quit)
    app.exec()
    w.worker_thread.join(3)
    print("Visibility checks", w.samples, "hidden", w.gaps)
