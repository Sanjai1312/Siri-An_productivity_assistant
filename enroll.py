"""Opt-in enrollment. No microphone recordings are written to disk."""

import threading

import sounddevice as sd
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QDialog, QLabel, QProgressBar, QPushButton, QVBoxLayout

from speaker import Playback, Speaker, unit


class Enrollment(QDialog):
    result_ready = Signal(object, str)
    progress = Signal(int)

    def __init__(self, parent, wake_only=False):
        super().__init__(parent)
        self.setWindowTitle("Siri · Set up my voice")
        self.setStyleSheet("QDialog {background:#101726}")
        self.setFixedWidth(490)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 26, 26, 26)
        layout.setSpacing(15)
        self.prompts = [parent.c["phrase"].title()] * 3 + [
            "Please open the browser and show my calendar.",
            "What is the weather like this morning?",
        ]
        self.wake_only = wake_only
        self.vectors = []
        self.device = parent.c["microphone"]
        self.model = None
        self.recording = False
        self.cancelled = threading.Event()
        self.step = QLabel()
        self.step.setObjectName("green")
        layout.addWidget(self.step)
        info = QLabel(
            "Pause all playback. Click Record for each phrase and speak naturally when the bar starts moving. Only an encrypted voice profile is saved on this PC. Completing setup replaces any previous profile."
        )
        if wake_only:
            info.setText(
                "Pause all playback. Click Record three times, saying Hey Siri once each time the bar starts moving. This updates just the encrypted wake samples and keeps your command samples."
            )
        info.setWordWrap(True)
        layout.addWidget(info)
        self.words = QLabel()
        self.words.setTextFormat(Qt.PlainText)
        self.words.setObjectName("title")
        self.words.setWordWrap(True)
        layout.addWidget(self.words)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        layout.addWidget(self.bar)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.record = QPushButton("Record")
        self.record.setObjectName("go")
        self.record.clicked.connect(self.start)
        layout.addWidget(self.record)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        layout.addWidget(cancel)
        self.result_ready.connect(self.finish)
        self.progress.connect(self.bar.setValue)
        self.bar.valueChanged.connect(
            lambda n: self.status.setText("Listening…") if n > 0 else None
        )
        self.next_step()

    def next_step(self):
        i = len(self.vectors)
        self.step.setText(f"YOUR VOICE    /    {i + 1} OF {3 if self.wake_only else 5}")
        self.words.setText(self.prompts[i])
        self.status.setText(
            "Ready when you are."
            if not i
            else "Sample accepted. Record the next phrase."
        )
        self.bar.setValue(0)
        self.record.setEnabled(True)

    def reject(self):
        self.cancelled.set()
        if not self.recording:
            super().reject()

    def start(self):
        self.recording = True
        self.record.setEnabled(False)
        self.status.setText("Starting microphone…")
        self.bar.setValue(0)

        threading.Thread(target=self.capture, daemon=True).start()

    def capture(self):
        try:
            if self.model is None:
                self.model = Speaker()
            blocks = 30 if len(self.vectors) < 3 else 55
            with (
                Playback() as playback,
                sd.RawInputStream(
                    device=None if self.device < 0 else self.device,
                    samplerate=16000,
                    channels=1,
                    dtype="int16",
                    blocksize=1600,
                ) as mic,
            ):
                frames = []
                for i in range(blocks):
                    if self.cancelled.is_set():
                        raise ValueError("Cancelled")
                    self.progress.emit(int((i + 1) * 100 / blocks))
                    frames.append(bytes(mic.read(1600)[0]))
                    if playback.reference() is not None:
                        raise ValueError(
                            "Laptop audio detected. Pause playback and try again."
                        )
            v = self.model.vector(b"".join(frames))
            if v is None:
                raise ValueError("Too little speech. Move closer and try again.")
            if self.vectors and v @ unit(sum(self.vectors)) < (
                0.46 if len(self.vectors) < 3 else 0.29
            ):
                raise ValueError(
                    "Voice did not match earlier samples. Try again in a quiet room."
                )
            self.result_ready.emit(v, "")
        except Exception as exc:
            self.result_ready.emit(None, str(exc))

    def finish(self, v, error):
        self.recording = False
        if self.cancelled.is_set():
            super().reject()
            return
        self.record.setEnabled(True)
        if v is None:
            self.status.setText(error or "Please try again.")
            return
        if self.wake_only and len(self.vectors) == 2:
            try:
                self.model.load()
                self.model.save(self.vectors + [v] + list(self.model.profile[3:]))
            except Exception as exc:
                self.status.setText(str(exc))
                return
            self.accept()
            return
        if len(self.vectors) == 4:
            try:
                self.model.save(self.vectors + [v])
            except Exception as exc:
                self.status.setText(str(exc))
                return
            self.accept()
        else:
            self.vectors.append(v)
            self.next_step()
