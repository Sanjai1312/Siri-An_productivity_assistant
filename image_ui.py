"""Transient, chat-scoped image controls for the desktop dashboard."""

from pathlib import Path
from random import choice
from time import monotonic
from typing import ClassVar

from PySide6.QtCore import QBuffer, QIODevice, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QKeySequence, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from image_tools import MAX_PIXELS, clean_image, png, read_image


class SnakeBoard(QWidget):
    cols, rows = 26, 12
    directions: ClassVar = {
        Qt.Key_Left: (-1, 0),
        Qt.Key_A: (-1, 0),
        Qt.Key_Right: (1, 0),
        Qt.Key_D: (1, 0),
        Qt.Key_Up: (0, -1),
        Qt.Key_W: (0, -1),
        Qt.Key_Down: (0, 1),
        Qt.Key_S: (0, 1),
    }

    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel
        self.setFocusPolicy(Qt.ClickFocus)
        self.setAccessibleName("Snake board")
        self.timer = QTimer(self, interval=155)
        self.timer.timeout.connect(self.step)
        self.reset()

    def reset(self):
        self.timer.stop()
        self.body = [(9, 6), (8, 6), (7, 6), (6, 6)]
        self.food = (15, 6)
        self.heading = self.turn = (1, 0)
        self.over = False
        self.update()

    def toggle(self):
        if self.timer.isActive():
            self.pause()
            return
        if self.over:
            self.reset()
            self.panel.score.setText("Score  0")
        self.setFocus()
        self.timer.start()
        self.panel.play.setText("Pause")
        self.panel.hint.setText("Arrows or WASD to steer   ·   Space to pause")

    def pause(self):
        if self.timer.isActive():
            self.timer.stop()
            self.panel.play.setText("Resume")

    def hideEvent(self, event):
        self.pause()
        super().hideEvent(event)

    def focusOutEvent(self, event):
        self.pause()
        super().focusOutEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Space:
            if not event.isAutoRepeat():
                self.toggle()
        elif event.key() in self.directions:
            dx, dy = self.directions[event.key()]
            if self.heading != (-dx, -dy):
                self.turn = (dx, dy)
        else:
            super().keyPressEvent(event)

    def step(self):
        self.heading = self.turn
        dx, dy = self.heading
        x, y = self.body[0]
        head = ((x + dx) % self.cols, (y + dy) % self.rows)
        if head in self.body[:-1]:
            self.finish("Game over")
            return
        self.body.insert(0, head)
        if head == self.food:
            self.panel.score.setText(f"Score  {len(self.body) - 4}")
            free = [
                (i, j)
                for i in range(self.cols)
                for j in range(self.rows)
                if (i, j) not in self.body
            ]
            if not free:
                self.finish("Board cleared")
                return
            self.food = choice(free)
        else:
            self.body.pop()
        self.update()

    def finish(self, message):
        self.timer.stop()
        self.over = True
        self.panel.play.setText("Play again")
        self.panel.hint.setText(message)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s = min(self.width() / self.cols, self.height() / self.rows, 22)
        if s <= 0:
            return
        p.translate(
            (self.width() - s * self.cols) / 2, (self.height() - s * self.rows) / 2
        )
        p.scale(s, s)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#121e32"))
        p.drawRoundedRect(QRectF(0, 0, self.cols, self.rows), 0.45, 0.45)
        p.setBrush(QColor("#304462"))
        for x in range(self.cols):
            for y in range(self.rows):
                p.drawEllipse(QRectF(x + 0.44, y + 0.44, 0.12, 0.12))
        x, y = self.food
        p.setBrush(QColor("#ff897c"))
        p.drawEllipse(QRectF(x + 0.12, y + 0.12, 0.76, 0.76))
        for i, (x, y) in enumerate(self.body):
            p.setBrush(QColor("#90ffeb" if i == 0 else "#35cbb5"))
            p.drawRoundedRect(QRectF(x + 0.04, y + 0.04, 0.92, 0.92), 0.28, 0.28)
        x, y = self.body[0]
        dx, dy = self.heading
        p.setBrush(QColor("#0c1726"))
        for sign in (-1, 1):
            p.drawEllipse(
                QRectF(
                    x + 0.41 + 0.18 * dx + sign * 0.2 * dy,
                    y + 0.41 + 0.18 * dy + sign * 0.2 * dx,
                    0.18,
                    0.18,
                )
            )


class ImageWait(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        title = QHBoxLayout()
        self.status = QLabel("Creating image")
        self.status.setStyleSheet("font-size: 17px; font-weight: 600; color: #83eddd")
        self.elapsed = QLabel()
        title.addWidget(self.status, 1)
        title.addWidget(self.elapsed)
        layout.addLayout(title)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(5)
        layout.addWidget(self.bar)
        self.board = SnakeBoard(self)
        layout.addWidget(self.board, 1)
        row = QHBoxLayout()
        self.play = QPushButton("Play Snake")
        self.play.setObjectName("model")
        self.play.setFocusPolicy(Qt.TabFocus)
        self.play.clicked.connect(self.board.toggle)
        self.score = QLabel()
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        row.addWidget(self.play)
        row.addWidget(self.hint, 1)
        row.addWidget(self.score)
        layout.addLayout(row)
        self.clock = QTimer(self, interval=500)
        self.clock.timeout.connect(self.tick)

    def begin(self):
        self.started = monotonic()
        self.board.reset()
        self.score.setText("Score  0")
        self.play.setText("Play Snake")
        self.hint.setText("Play while you wait")
        self.tick()
        self.clock.start()

    def tick(self):
        self.elapsed.setText(f"{int(monotonic() - self.started)} s")

    def end(self):
        self.clock.stop()
        self.board.timer.stop()


def image_mime(mime):
    return mime.hasImage() or (
        mime.hasUrls()
        and len(mime.urls()) == 1
        and mime.urls()[0].isLocalFile()
        and Path(mime.urls()[0].toLocalFile()).suffix.lower()
        in {".png", ".jpg", ".jpeg"}
    )


class Prompt(QLineEdit):
    def __init__(self, panel):
        super().__init__()
        self.panel = panel

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.Paste):
            mime = QApplication.clipboard().mimeData()
            if mime and image_mime(mime):
                self.panel.from_mime(mime)
                return
        super().keyPressEvent(event)

    def dragEnterEvent(self, event):
        if image_mime(event.mimeData()):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dropEvent(self, event):
        if image_mime(event.mimeData()):
            self.panel.from_mime(event.mimeData())
            event.acceptProposedAction()
        else:
            super().dropEvent(event)


class PicturePanel(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.host = window
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.preview = QPushButton()
        self.preview.setAccessibleName("View full image")
        self.preview.clicked.connect(self.view)
        row.addWidget(self.preview)
        self.info = QLabel()
        self.info.setWordWrap(True)
        row.addWidget(self.info, 1)
        self.ask = QPushButton("Ask")
        self.ask.clicked.connect(self.focus_question)
        self.retry = QPushButton("Regenerate")
        self.retry.clicked.connect(self.regenerate)
        self.save = QPushButton("Save as")
        self.save.clicked.connect(self.save_as)
        self.remove = QPushButton("Remove")
        self.remove.clicked.connect(self.clear)
        for button in [self.ask, self.retry, self.save, self.remove]:
            button.setObjectName("model")
            row.addWidget(button)
        self.clear()

    def clear(self):
        self.data = None
        self.generation = None
        self.pending = False
        self.preview.setIcon(QPixmap())
        self.hide()

    def focus_question(self):
        self.pending = True
        self.info.setText("Attached · Ask about this image")
        self.host.input.setFocus()

    def show_image(self, data, generation=None):
        pix = QPixmap()
        if not pix.loadFromData(data, "PNG"):
            raise ValueError("Cannot load this picture.")
        self.data = data
        self.generation = generation
        self.pending = not generation
        self.preview.setIcon(pix)
        self.preview.setIconSize(pix.size().scaled(140, 120, Qt.KeepAspectRatio))
        self.preview.setToolTip("Open preview")
        self.retry.setVisible(bool(generation))
        self.info.setText(
            "Click to enlarge. Save to keep."
            if generation
            else "Attached · Ask about this image"
        )
        self.show()
        self.host.input.setFocus()

    def choose(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Attach image", "", "Images (*.png *.jpg *.jpeg)"
        )
        if path:
            self.load(path)

    def load(self, path):
        if self.host.busy:
            return
        try:
            self.show_image(read_image(path))
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Attach image", str(exc))

    def from_mime(self, mime):
        if self.host.busy:
            return
        if mime.hasUrls() and len(mime.urls()) == 1 and mime.urls()[0].isLocalFile():
            self.load(mime.urls()[0].toLocalFile())
            return
        try:
            im = mime.imageData()
            if isinstance(im, QPixmap):
                im = im.toImage()
            if (
                not isinstance(im, QImage)
                or im.isNull()
                or im.width() * im.height() > MAX_PIXELS
            ):
                raise ValueError("Paste a still image up to 24 megapixels.")
            buf = QBuffer()
            buf.open(QIODevice.WriteOnly)
            if not im.save(buf, "PNG"):
                raise ValueError("Cannot read the clipboard picture.")
            self.show_image(png(clean_image(bytes(buf.data()))))
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Paste image", str(exc))

    def regenerate(self):
        if self.generation and not self.host.busy:
            self.host.submit(self.generation)

    def view(self):
        if not self.data:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Siri · Image preview")
        layout = QVBoxLayout(dialog)
        image = QLabel()
        pix = QPixmap()
        pix.loadFromData(self.data, "PNG")
        screen = self.screen().availableSize()
        image.setPixmap(
            pix.scaled(
                min(pix.width(), int(screen.width() * 0.85)),
                min(pix.height(), int(screen.height() * 0.8)),
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation,
            )
        )
        layout.addWidget(image)
        save = QPushButton("Save as")
        save.clicked.connect(self.save_as)
        layout.addWidget(save)
        dialog.exec()
        dialog.deleteLater()

    def save_as(self):
        if not self.data:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save image", "Siri-image.png", "PNG image (*.png)"
        )
        if not path:
            return
        if not path.lower().endswith(".png"):
            path += ".png"
        try:
            with Path(path).open("xb") as f:
                f.write(self.data)
        except FileExistsError:
            QMessageBox.warning(
                self, "Save image", "Choose a new name to keep the existing file."
            )
        except OSError as exc:
            QMessageBox.warning(self, "Save image", str(exc))
