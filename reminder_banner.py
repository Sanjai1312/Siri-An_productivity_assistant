"""Siri calendar banner, independent of the hidden dashboard and native toast service."""

import winsound

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCursor, QGuiApplication
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout


class ReminderBanner(QFrame):
    def __init__(self):
        super().__init__(
            None,
            Qt.Tool
            | Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.WindowDoesNotAcceptFocus,
        )
        self.setWindowTitle("Siri Calendar Reminder")
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setObjectName("calendarBanner")
        self.setStyleSheet("""
            #calendarBanner { background: #101c30; border: 1px solid #496481; border-left: 5px solid #72e3d2; }
            #calendarBanner QLabel { background: transparent; color: #edf5ff; font: 11pt 'Segoe UI'; }
            #calendarBanner QLabel#brand { color: #72e3d2; font: bold 9pt 'Segoe UI'; }
            #calendarBanner QLabel#heading { font: bold 15pt 'Segoe UI'; }
            #calendarBanner QPushButton { padding: 4px 10px; color: #dceafb; background: #263c58; border-radius: 7px; }
            #calendarBanner QPushButton:hover { background: #395477; }
        """)
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 14, 16, 19)
        top = QHBoxLayout()
        brand = QLabel("SIRI   /   GOOGLE CALENDAR")
        brand.setObjectName("brand")
        top.addWidget(brand, 1)
        dismiss = QPushButton("Dismiss")
        dismiss.clicked.connect(self.hide)
        top.addWidget(dismiss)
        box.addLayout(top)
        self.heading = QLabel()
        self.heading.setObjectName("heading")
        self.body = QLabel()
        for field in (self.heading, self.body):
            field.setTextFormat(Qt.PlainText)
            field.setWordWrap(True)
            box.addWidget(field)
        self.expire = QTimer(self)
        self.expire.setSingleShot(True)
        self.expire.timeout.connect(self.hide)
        self.current = None

    def notify(self, heading, text):
        screen = (
            QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        )
        if not screen:
            return False
        area = screen.availableGeometry()
        if self.isVisible() and self.current == (heading, text):
            return self.windowHandle().isExposed()
        combined = (
            self.isVisible()
            and self.current
            and "interrupted" not in self.current[0]
            and "interrupted" not in heading
        )
        self.current = (heading, text)
        self.heading.setText(
            "Upcoming events" if combined else heading.removeprefix("Siri · ")
        )
        self.body.setText((self.body.text() + "\n" if combined else "") + text)
        self.setFixedWidth(min(420, area.width() - 32))
        self.setMaximumHeight(area.height() - 32)
        self.adjustSize()
        self.move(area.right() - self.width() - 18, area.bottom() - self.height() - 18)
        self.show()
        self.raise_()
        self.expire.start(90000)
        try:
            winsound.PlaySound(
                "SystemNotification", winsound.SND_ALIAS | winsound.SND_ASYNC
            )
        except RuntimeError:
            pass
        return self.isVisible() and self.windowHandle().isExposed()
