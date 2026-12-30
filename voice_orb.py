"""A non-activating, click-through voice indicator. No additional audio capture."""

from math import cos, pi, sin
from time import monotonic

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QConicalGradient,
    QCursor,
    QFont,
    QGuiApplication,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QWidget


def tint(rgb, alpha=255):
    c = QColor(rgb)
    c.setAlpha(max(0, min(255, int(alpha))))
    return c


def light(p, x, y, r, col, strength):
    grad = QRadialGradient(x, y, r)
    grad.setColorAt(0, tint(col, strength))
    grad.setColorAt(0.48, tint(col, strength * 0.43))
    grad.setColorAt(1, tint(col, 0))
    p.setPen(Qt.NoPen)
    p.setBrush(grad)
    p.drawEllipse(QPointF(x, y), r, r)


def spectrum(t):
    g = QConicalGradient(0, 0, t * 35)
    for i, col in enumerate(
        ("#65eeff", "#8d87ff", "#ff67ce", "#a35eff", "#448bff", "#42ffd6", "#65eeff")
    ):
        g.setColorAt(i / 6, QColor(col))
    return g


def orb(p, t, energy, thinking=False):
    # Coordinates are local to the sphere. Each strand has its own rotating plane.
    light(p, 0, 3, 85, "#6844fe", 70 + energy * 40)
    light(p, 0, 1, 68, "#339bfc", 60)
    radius = 48
    sphere = QPainterPath()
    sphere.addEllipse(QPointF(), radius, radius)
    p.save()
    p.setClipPath(sphere)
    fill = QRadialGradient(-6, -13, 70)
    fill.setColorAt(0, tint("#242761", 236))
    fill.setColorAt(0.74, tint("#090d32", 242))
    fill.setColorAt(1, tint("#252977", 222))
    p.fillPath(sphere, fill)
    p.setCompositionMode(QPainter.CompositionMode_Screen)
    for k, col in enumerate(("#14dcff", "#932afa", "#ff3199", "#3465ee")):
        a = t * 0.85 + pi * k / 2
        light(p, 34 * cos(a), 34 * sin(a), 43, col, 175)
    p.setBrush(Qt.NoBrush)
    base_opacity = p.opacity()
    for k, (col, end, angle) in enumerate(
        [
            ("#24f2ff", "#4373ff", -24),
            ("#ff368e", "#d12eff", 30),
            ("#7342ff", "#40edff", -42),
            ("#26ffce", "#59a5ff", 14),
        ]
    ):
        p.save()
        p.rotate(angle + 14 * sin(t * 0.84 + k) + (t * 54 if thinking else 0))
        g = QLinearGradient(-46, 0, 46, 0)
        g.setColorAt(0, QColor(col))
        g.setColorAt(0.58, QColor(end))
        g.setColorAt(1, QColor(col))
        phase = t * (1.7 + 0.2 * k) + k * 1.67
        height = (23 + 17 * energy) * (1 + 0.16 * cos(phase))
        # Cross-fade a fan of cubic splines to form translucent folds.
        for i in range(19):
            u = i / 18
            offset = (u - 0.5) * height * 1.32
            y = sin(phase) * 9
            path = QPainterPath(QPointF(-48, y))
            path.cubicTo(
                -30,
                -height + offset + 7 * cos(phase),
                -16,
                height * sin(phase + 0.4) + offset,
                0,
                offset * 0.2 + 7 * sin(phase + 0.6),
            )
            path.cubicTo(
                17,
                -height * cos(phase) - offset,
                26,
                height - offset + 7 * sin(phase),
                48,
                -y,
            )
            p.setOpacity(base_opacity * (0.09 + 0.48 * u**7))
            p.setPen(QPen(g, 1.35 if i < 18 else 1.75))
            p.drawPath(path)
        p.restore()
    light(p, 3 * sin(t), 4 * cos(t), 22 + energy * 9, "#a1fbff", 130 + energy * 70)
    light(p, 1, 0, 8 + energy * 4, "#ffffff", 150)
    light(p, -15, -34, 19, "#c0ecff", 100)
    p.restore()
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(spectrum(t), 1.3))
    p.drawEllipse(QPointF(), radius, radius)
    p.setPen(QPen(tint("#edfeff", 142), 1.4, Qt.SolidLine, Qt.RoundCap))
    p.drawArc(QRectF(-45, -45, 90, 90), 16 * 69, 16 * 55)
    if thinking:
        p.setPen(QPen(spectrum(-t), 2.2, Qt.SolidLine, Qt.RoundCap))
        for a in (0, 180):
            p.drawArc(QRectF(-53, -53, 106, 106), int((a - t * 168) * 16), 16 * 78)


class VoiceOrb(QWidget):
    def __init__(self):
        super().__init__(
            None,
            Qt.FramelessWindowHint
            | Qt.Tool
            | Qt.WindowStaysOnTopHint
            | Qt.WindowDoesNotAcceptFocus
            | Qt.WindowTransparentForInput
            | Qt.NoDropShadowWindowHint,
        )
        self.setWindowTitle("Siri Voice")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_QuitOnClose, False)
        self.setFixedSize(184, 192)
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.setInterval(30)
        self.timer.timeout.connect(self.tick)
        self.mode = ""
        self.energy = self.peak = 0.0
        self.started = self.leave = 0.0
        self.speaking = False

    def place(self):
        screen = (
            QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        )
        area = screen.availableGeometry()
        self.move(
            area.right() + 1 - self.width() - 6, area.bottom() + 1 - self.height() - 8
        )

    def display(self, mode, hold=0):
        self.mode = mode
        self.leave = monotonic() + hold if hold else 0.0
        if not self.isVisible():
            self.started = monotonic()
            self.place()
            self.show()
            self.timer.start()
        self.update()

    def dismiss(self):
        self.timer.stop()
        self.hide()
        self.energy = self.peak = 0.0
        self.mode = ""
        self.speaking = False
        self.leave = 0.0

    def finish(self, delay=0.1):
        if self.isVisible():
            self.leave = monotonic() + delay

    def level(self, value):
        self.peak = min(1.0, (max(0, value) / 36) ** 0.65)

    def tick(self):
        now = monotonic()
        if self.leave and now >= self.leave + 0.34:
            self.dismiss()
            return
        self.energy += (self.peak - self.energy) * (
            0.52 if self.peak > self.energy else 0.19
        )
        self.peak *= 0.89
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        now = monotonic()
        t = now - self.started
        fade = min(1.0, t / 0.20) * max(
            0.0, 1 - max(0.0, now - self.leave) / 0.34 if self.leave else 1.0
        )
        speaking = self.speaking
        label = "Speaking" if speaking else self.mode
        power = 0.42 + 0.3 * sin(t * 9) ** 2 if speaking else self.energy
        p.setOpacity(fade)
        p.save()
        p.translate(92, 83 + 2 * sin(t * 2) + 14 * (1 - fade))
        scale = (0.73 + 0.27 * fade) * (1 + 0.035 * sin(t * 3) + 0.16 * power)
        p.scale(scale, scale)
        orb(p, t, power, label in ("Thinking", "Working"))
        p.restore()
        p.setPen(QPen(tint("#d9ebff", 68), 1))
        p.setBrush(tint("#0b1024", 214))
        rect = QRectF(22, 153, 140, 29)
        p.drawRoundedRect(rect, 14.5, 14.5)
        font = QFont("Segoe UI")
        font.setPixelSize(12)
        font.setWeight(QFont.DemiBold)
        p.setFont(font)
        p.setPen(tint("#eff9ff"))
        p.drawText(rect.adjusted(21, 0, 0, 0), Qt.AlignCenter, label)
        x = rect.center().x() - p.fontMetrics().horizontalAdvance(label) / 2 - 6
        for i in range(5):
            height = (2.3 + power * 5) * (1 + 0.5 * sin(6 * t + i * 1.4))
            p.setPen(
                QPen(
                    tint("#72fae7" if i < 3 else "#c1a3ff"),
                    1.8,
                    Qt.SolidLine,
                    Qt.RoundCap,
                )
            )
            p.drawLine(
                QPointF(x + i * 3, 167.5 - height), QPointF(x + i * 3, 167.5 + height)
            )
        p.end()
