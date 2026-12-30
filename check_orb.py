"""Exercise a real layered Windows overlay over a disposable test window."""

import win32con
import win32gui
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QCursor, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton

from main import STYLE
from store import HOME
from voice_orb import VoiceOrb


def check():
    app = QApplication([])
    app.setStyleSheet(STYLE)
    area = app.screenAt(QCursor.pos()).availableGeometry()
    under = QPushButton("NOVA overlay test")
    under.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
    under.setGeometry(area.right() - 270, area.bottom() - 250, 270, 250)
    under.show()
    under.activateWindow()
    QTest.qWait(400)
    orb = VoiceOrb()
    original = win32gui.GetForegroundWindow()
    try:
        orb.display("Listening")
        QTest.qWait(500)
        assert win32gui.GetForegroundWindow() == original, "Focus stolen"
        assert (
            area.contains(orb.geometry()) and area.right() - orb.geometry().right() == 6
        )
        flags = win32gui.GetWindowLong(int(orb.winId()), win32con.GWL_EXSTYLE)
        print("Windows extended style", hex(flags))
        assert flags & win32con.WS_EX_TRANSPARENT and flags & win32con.WS_EX_LAYERED
        x, y, r, b = win32gui.GetWindowRect(int(orb.winId()))
        point = ((x + r) // 2, (y + b) // 2)
        assert win32gui.WindowFromPoint(point) == int(under.winId()), (
            "Pointer intercepted"
        )
        first = orb.grab().toImage()
        assert first.pixelColor(0, 0).alpha() == 0
        assert first.pixelColor(first.width() // 2, first.height() // 2).alpha() > 180
        for _ in range(5):
            orb.level(70)
            QTest.qWait(65)
        assert orb.energy > 0.6 and orb.grab().toImage() != first
        previews = QImage(3 * 230, 240, QImage.Format_ARGB32)
        previews.fill(QColor("#0c1221"))
        painter = QPainter(previews)
        for i, state in enumerate(["Listening", "Thinking", "Speaking"]):
            orb.display(state)
            orb.speaking = state == "Speaking"
            QTest.qWait(180)
            frame = orb.grab()
            frame.setDevicePixelRatio(1)
            painter.drawPixmap(
                i * 230,
                0,
                frame.scaled(230, 240, Qt.KeepAspectRatio, Qt.SmoothTransformation),
            )
        painter.end()
        previews.save(str(HOME / "orb-preview.png"))
        orb.finish(0)
        QTest.qWait(550)
        assert not orb.isVisible() and not orb.timer.isActive()
        print(
            "Verified placement, transparency, click-through, focus, motion, audio level and fade."
        )
    finally:
        orb.dismiss()
        under.close()


if __name__ == "__main__":
    check()
