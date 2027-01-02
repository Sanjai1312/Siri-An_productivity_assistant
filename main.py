import ctypes
import ctypes.wintypes
import html
import json
import math
import os
import queue
from pathlib import Path
import subprocess
import sys
import threading
import time

sys.coinit_flags = 2
import workspace_ui
from PySide6.QtCore import QLocale, QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
    QTextCursor,
)
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QGridLayout,
    QListWidget,
    QListWidgetItem,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QScrollArea,
    QPushButton,
    QStackedWidget,
    QSystemTrayIcon,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from store import HOME, Store, save, settings

if sys.stderr is None:
    sys.stderr = open(HOME / "errors.log", "a", encoding="utf8")
if sys.stdout is None:
    sys.stdout = sys.stderr
import inputs
import startup
import install_qwen3
from calendar_reminders import CalendarReminders
from reminder_banner import ReminderBanner
from agent import Agent
from image_ui import ImageWait, PicturePanel, Prompt, image_mime
from brain import MODEL_NAMES, chosen_model
from chat_render import message_html
from chats import CHAT_ERRORS, Chats
from enroll import Enrollment
from keypad import KeypadWake
from plugins_ui import Plugins
from model_keys_ui import ModelKeys
from speaker import PROFILE
from voice import Voice, devices
from voice_orb import VoiceOrb

STYLE = """
* {color:#e8edf9;font: 10pt "Segoe UI";outline:none}
QMainWindow,QStackedWidget,#base {background:#0b101c}
#side,#rail {background:#101726;border:1px solid #202a40;border-radius:16px}
#logo {font: 800 17pt "Segoe UI";letter-spacing:4px}
#title {font: 650 20pt "Segoe UI"}
#label {font: 650 8pt "Segoe UI";letter-spacing:1.6px;color:#8899b9}
#hint {color:#a5b5d1;font: 9pt "Segoe UI"}
#green {color:#64e3c0;font: 600 10pt "Segoe UI"}
QPushButton {border-radius:9px;background:#1c2840;padding:10px 14px;font-weight:550}
QPushButton:hover {background:#303e5c}
QPushButton:checked,#go {background:#72e3d2;color:#082622}
#go:hover {background:#a1f7e6}
#model {padding:7px 12px}
#autoApprove:checked {background:#ffc478;color:#33200b}
#autoApprove:checked:hover {background:#ffd39a}
#nav {text-align:left;background:transparent;color:#b0bed6;padding:7px 8px}
#nav:hover {background:#192338}
#nav:checked {background:#23344a;color:#82ecdb}
#stop {background:#382031;color:#ff9baa;border:1px solid #632c42}
#stop:hover {background:#66293b}
QTextBrowser,QPlainTextEdit,QLineEdit,QComboBox {background:#141e30;border:1px solid #263553;border-radius:10px;padding:10px;selection-background-color:#236858}
#chat {border:none;background:transparent;font-size:11pt}
QListWidget {background:transparent;border:0;color:#c9d5e9;outline:none}
QListWidget::item {padding:8px 7px;border-radius:7px}
QListWidget::item:hover {background:#192338}
QListWidget::item:selected {background:#23344a;color:#82ecdb}
QPushButton:disabled {color:#78889f}
QLineEdit:focus {border:1px solid #6edacb}
QMenu,QComboBox QAbstractItemView {background:#182338}
QProgressBar {border:0;background:#26344b;border-radius:3px;max-height:6px}
QProgressBar::chunk {background:#65dfc8;border-radius:3px}
QScrollBar:vertical {width:7px;background:transparent}
QScrollBar::handle:vertical {background:#394766;border-radius:3px;min-height:20px}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0}
"""


def label(t, name="hint"):
    w = QLabel(t)
    w.setObjectName(name)
    w.setTextFormat(Qt.PlainText)
    w.setWordWrap(True)
    return w


def button(t, fn, name=""):
    w = QPushButton(t)
    w.setObjectName(name)
    w.clicked.connect(fn)
    w.setCursor(Qt.PointingHandCursor)
    return w


def box(parent=None, h=False, margin=0, gap=10):
    b = (QHBoxLayout if h else QVBoxLayout)(parent)
    b.setContentsMargins(*([margin] * 4))
    b.setSpacing(gap)
    return b


def art(p, w, h, phase=0, level=0):
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(w / 2, h / 2)
    grad = QLinearGradient(-h * 0.4, -h * 0.4, h * 0.4, h * 0.4)
    grad.setColorAt(0, QColor("#67ffe1"))
    grad.setColorAt(1, QColor("#9275ff"))
    p.setPen(QPen(grad, h * 0.048))
    for i in range(3):
        p.rotate(60)
        p.drawEllipse(QRectF(-h * 0.42, -h * 0.19, h * 0.84, h * 0.38))
    p.setBrush(QColor("#91fff0"))
    p.setPen(Qt.NoPen)
    p.drawEllipse(QPointF(), h * 0.065, h * 0.065)


class Wave(QWidget):
    level = 0

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        for i in range(39):
            size = (4 + self.level * 0.27) * (
                0.45 + 0.55 * math.sin(time.time() * 4 + i * 0.44) ** 2
            ) * math.sin(math.pi * i / 39) + 1
            p.setPen(
                QPen(
                    QColor.fromHsv(169 + i * 2, 122, 230), 3, Qt.SolidLine, Qt.RoundCap
                )
            )
            x = int((i + 1) * self.width() / 40)
            y = self.height() // 2
            p.drawLine(x, int(y - size), x, int(y + size))
        self.level *= 0.87


class Bus(QObject):
    event = Signal(str, str)


class Dashboard(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Siri")
        self.resize(1190, 765)
        self.c = settings()
        self.db = Store(self.c)
        self.bus = Bus()
        self.bus.event.connect(self.event_received)
        self.agent = None
        self.busy = False
        self.last = ""
        self.dialog = None
        self.window_picker = None
        self.answer_stream = None
        self.draft_at = None
        self.voice_request = False
        self.follow_epoch = None
        self.jobs = queue.Queue()
        self.decision = threading.Event()
        self.ok = False
        self.voice = Voice(self.c, self.bus.event.emit)
        self.orb = VoiceOrb()
        image = QPixmap(96, 96)
        image.fill(Qt.transparent)
        p = QPainter(image)
        art(p, 96, 96)
        p.end()
        self.setWindowIcon(QIcon(image))
        base = QWidget()
        base.setObjectName("base")
        self.setCentralWidget(base)
        shell = box(base, True, 16, 20)
        self.side = QFrame()
        self.side.setObjectName("side")
        self.side.setFixedWidth(238)
        shell.addWidget(self.side)
        left = box(self.side, margin=14)
        brand = box(h=True)
        mark = QLabel()
        mark.setPixmap(image.scaledToWidth(41, Qt.SmoothTransformation))
        brand.addWidget(mark)
        brand.addWidget(label("Siri", "logo"), 1)
        left.addLayout(brand)
        left.addSpacing(4)
        left.setSpacing(6)
        self.provider = label("\u25cf  " + self.c["provider"].title(), "green")
        brand.addWidget(self.provider)
        self.history_panel = QWidget()
        left.addWidget(self.history_panel, 1)
        panel = box(self.history_panel, gap=7)
        self.new_button = button("+ New Chat", lambda: self.open_chat(None), "go")
        self.new_button.setShortcut("Ctrl+N")
        self.new_button.setToolTip("Start a new chat (Ctrl+N)")
        panel.addWidget(self.new_button)
        panel.addSpacing(4)
        panel.addWidget(label("YOUR CHATS", "label"))
        self.chat_search = QLineEdit()
        self.chat_search.setPlaceholderText("Search chats")
        self.chat_search.setClearButtonEnabled(True)
        self.chat_search.textChanged.connect(self.filter_chats)
        panel.addWidget(self.chat_search)
        self.history_list = QListWidget()
        self.history_list.setAccessibleName("Saved chats")
        self.history_list.setMinimumHeight(96)
        self.history_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.history_list.setTextElideMode(Qt.ElideRight)
        self.history_list.itemSelectionChanged.connect(self.pick_chat)
        self.history_list.itemClicked.connect(lambda item: self.select(0))
        panel.addWidget(self.history_list, 1)
        self.empty_chats = label("Saved chats will appear here.")
        self.empty_chats.setAlignment(Qt.AlignCenter)
        panel.addWidget(self.empty_chats, 1)
        actions = box(h=True, gap=6)
        self.rename_button = button("Rename", self.rename_chat)
        self.rename_button.setToolTip("Rename selected chat (F2)")
        self.rename_button.setShortcut("F2")
        actions.addWidget(self.rename_button)
        self.delete_button = button("Delete", self.delete_chat, "stop")
        actions.addWidget(self.delete_button)
        panel.addLayout(actions)
        left.addSpacing(4)
        left.addWidget(label("WORKSPACE", "label"))
        nav = QGridLayout()
        nav.setSpacing(2)
        left.addLayout(nav)
        self.nav = []
        self.pages = QStackedWidget()
        shell.addWidget(self.pages, 1)
        self.views = []
        for i, name in enumerate(
            ["Assistant", "Memory", "Learning", "Activity", "Settings", "Plugins", "Planner", "Studio"]
        ):
            b = button(name, lambda _, n=i: self.select(n), "nav")
            b.setCheckable(True)
            nav.addWidget(b, i // 2, i % 2)
            self.nav.append(b)
            page = QWidget()
            self.pages.addWidget(page)
            l = box(page, margin=4, gap=14)
            self.views.append(l)
            if i:
                l.addWidget(label(name, "title"))
        left.addSpacing(4)
        self.enrolling = None
        self.call_button = button("Wake Siri", self.call_once, "go")
        self.call_button.setToolTip("Voice command (Ctrl+Alt+N)")
        left.addWidget(self.call_button)
        left.addWidget(button("Set up my voice", self.enroll))
        left.addWidget(button("Compact mode", self.compact))
        stop = button("Emergency stop", self.cancel, "stop")
        stop.setToolTip("Emergency stop (Ctrl+Alt+Esc)")
        left.addWidget(stop)
        center = self.views[0]
        head = box(h=True)
        center.addLayout(head)
        head.addWidget(label("Assistant", "title"), 1)
        self.auto_button = button(
            "Auto-approve", self.toggle_auto_approve, "autoApprove"
        )
        self.auto_button.setCheckable(True)
        self.sync_auto_approve()
        head.addWidget(self.auto_button)
        self.wake = button("Hey Siri", self.toggle)
        self.wake.setCheckable(True)
        self.wake.setText(self.c["phrase"].title() + "  ·  Off")
        head.addWidget(self.wake)
        self.tts = button("Speech", self.speech)
        self.tts.setCheckable(True)
        self.tts.setChecked(self.c["speak"])
        head.addWidget(self.tts)
        self.expand = button("Expand", self.compact)
        self.expand.hide()
        head.addWidget(self.expand)
        self.chats = Chats(self.db.db)
        self.chat_id = None
        self.drafts = {}
        self.pending_context = None
        self.chat_bar = QWidget()
        history = box(self.chat_bar, True, gap=8)
        self.chat_list = QComboBox()
        self.chat_list.setAccessibleName("Saved chats")
        self.chat_list.setMinimumContentsLength(10)
        self.chat_list.setSizeAdjustPolicy(
            QComboBox.AdjustToMinimumContentsLengthWithIcon
        )
        self.chat_list.activated.connect(
            lambda index: self.open_chat(self.chat_list.itemData(index))
        )
        history.addWidget(self.chat_list, 1)
        compact_new = button("+ New Chat", lambda: self.open_chat(None), "go")
        compact_new.setShortcut("Ctrl+N")
        history.addWidget(compact_new)
        self.compact_rename = button("Rename", self.rename_chat)
        history.addWidget(self.compact_rename)
        self.compact_delete = button("Delete", self.delete_chat, "stop")
        history.addWidget(self.compact_delete)
        center.addWidget(self.chat_bar)
        self.chat_bar.hide()
        self.wave = Wave()
        self.wave.setFixedHeight(56)
        center.addWidget(self.wave)
        self.mic = label("Microphone off   /   Hold Talk or type below")
        self.mic.setAlignment(Qt.AlignCenter)
        center.addWidget(self.mic)
        self.settings_pending = False
        self.restart_requested = False
        self.update_button = button(
            "Update available  -  Restart Siri", self.restart_updated
        )
        center.addWidget(self.update_button)
        self.update_button.hide()
        self.sources = startup.sources()
        self.update_timer = QTimer(self)
        self.update_timer.timeout.connect(self.check_update)
        self.update_timer.start(10000)
        self.chat = QTextBrowser()
        self.chat.setObjectName("chat")
        self.chat_stack = QStackedWidget()
        self.chat_stack.addWidget(self.chat)
        self.image_wait = ImageWait()
        self.chat_stack.addWidget(self.image_wait)
        center.addWidget(self.chat_stack, 1)
        self.examples = QWidget()
        row = box(self.examples, True)
        center.addWidget(self.examples)
        for t in ["Open Opera GX", "Open ChatGPT", "Skip Ad"]:
            row.addWidget(button(t, lambda _, q=t: self.submit(q)))
        row.addWidget(button("Build app", self.build_app))
        row.addWidget(button("Projects", self.open_projects))
        row.addWidget(button("Help", lambda: self.submit("Help")))
        self.model_bar = QWidget()
        models = box(self.model_bar, True, gap=5)
        models.addWidget(label("MODEL", "label"))
        self.model_buttons = {}
        for mode, tip in (
            (
                "adaptive",
                "7B for everyday tasks, 12B for reasoning, 14B for advanced code and 16B for quick edits.",
            ),
            ("3b", "Quickest replies and simple code."),
            ("7b", "Qwen 7B for everyday requests and voice commands."),
            ("12b", "Mistral Nemo 12B for detailed conversations and reasoning."),
            ("14b", "Qwen Coder 14B for complex algorithms, reviews and debugging."),
            ("16b", "DeepSeek Coder V2 Lite 16B for quick coding and edits."),
            ("qwen3", "Qwen3 14B Abliterated · Q8_0 · local general-purpose model (15.7 GB)."),
        ):
            b = button(
                "Qwen3 Q8" if mode == "qwen3" else mode.upper() if mode != "adaptive" else MODEL_NAMES[mode],
                lambda _, m=mode: self.select_model(m),
                "model",
            )
            b.setAccessibleName(MODEL_NAMES[mode])
            b.setCheckable(True)
            b.setToolTip(tip)
            models.addWidget(b)
            self.model_buttons[mode] = b
        models.addStretch(1)
        center.addWidget(self.model_bar)
        self.sync_model()
        self.picture = PicturePanel(self)
        center.addWidget(self.picture)
        self.setAcceptDrops(True)
        entry = box(h=True)
        center.addLayout(entry)
        self.ptt = QPushButton("Hold Talk")
        self.ptt.pressed.connect(self.push)
        self.ptt.released.connect(self.voice.push.clear)
        entry.addWidget(self.ptt)
        self.attach_button = button("+", self.picture.choose, "model")
        self.attach_button.setAccessibleName("Attach image")
        self.attach_button.setToolTip(
            "Attach PNG or JPEG, drop an image, or paste with Ctrl+V"
        )
        entry.addWidget(self.attach_button)
        self.image_button = button("Draw", self.draw, "model")
        self.image_button.setToolTip(
            "Write an image prompt and press Draw, or type /image followed by the description"
        )
        entry.addWidget(self.image_button)
        self.input = Prompt(self.picture)
        self.input.setPlaceholderText("Ask Siri, or type /help")
        self.input.returnPressed.connect(self.send)
        entry.addWidget(self.input, 1)
        entry.addWidget(button("Send", self.send, "go"))
        entry.addWidget(button("Stop", self.cancel, "stop"))
        self.rail = QFrame()
        self.rail.setFixedWidth(275)
        self.rail.setObjectName("rail")
        shell.addWidget(self.rail)
        right = box(self.rail, margin=16, gap=13)
        right.addWidget(label("LOCAL MODEL", "label"))
        self.model_status = label("Ready on demand")
        right.addWidget(self.model_status)
        self.qwen_download = label("", "green")
        right.addWidget(self.qwen_download)
        self.qwen_download.hide()
        self.qwen_target = Path(self.c.get("local_qwen3") or "")
        if "--smoke" not in sys.argv and install_qwen3.progress(self.qwen_target):
            self.qwen_timer = QTimer(self)
            self.qwen_timer.timeout.connect(self.refresh_qwen3)
            self.qwen_timer.start(10000)
            self.refresh_qwen3()
            try:
                install_qwen3.resume(self.qwen_target)
            except OSError:
                self.qwen_download.setText("Qwen3 download paused. Click Qwen3 Q8 to retry.")
        right.addWidget(label("CURRENT TASK", "label"))
        self.state = label("Ready", "green")
        right.addWidget(self.state)
        self.task = label("Waiting for a request")
        right.addWidget(self.task)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setValue(0)
        right.addWidget(self.progress)
        right.addWidget(label("EXECUTION PLAN", "label"))
        self.plan = QTextBrowser()
        right.addWidget(self.plan, 2)
        right.addWidget(label("AGENT ACTIVITY", "label"))
        self.log = QTextBrowser()
        right.addWidget(self.log, 3)
        self.pause = button("Pause task", lambda: self.pausing())
        right.addWidget(self.pause)
        right.addWidget(label("RATE LAST ACTION", "label"))
        rating = box(h=True)
        right.addLayout(rating)
        for title, q in [("Good", "Good job"), ("Wrong", "That was wrong")]:
            rating.addWidget(button(title, lambda _, q=q: self.submit(q)))
        self.reports = []
        for l in self.views[1:4]:
            report = QTextBrowser()
            self.reports.append(report)
            l.addWidget(report)
        self.views[1].addWidget(
            label(
                "To add or update, type “remember name = value”. To remove, type “forget name”."
            )
        )
        self.views[2].addWidget(
            label(
                "Scores affect search and music choices only. Rate the most recent action once."
            )
        )
        self.views[3].addWidget(button("Clear activity and learning", self.clear_logs))
        l = self.views[4]
        l.addWidget(label("MODEL PROVIDER", "label"))
        self.combo = QComboBox()
        self.combo.addItems(
            ["auto", "local", "ollama", "openai", "claude", "compatible"]
        )
        self.combo.setCurrentText(self.c["provider"])
        l.addWidget(self.combo)
        l.addWidget(button("Gemini and Groq API keys", self.manage_keys))
        self.device = QComboBox()
        self.device.addItem("Default microphone", -1)
        for n, d in devices():
            self.device.addItem(f"{n} · {d}", n)
        self.device.setCurrentIndex(max(0, self.device.findData(self.c["microphone"])))
        l.addWidget(self.device)
        self.asr_picker = QComboBox()
        self.asr_picker.setAccessibleName("Local speech recognition")
        self.asr_picker.addItem("Whisper (local)", "whisper")
        self.asr_picker.addItem("TinyASR - Detect language automatically", "auto")
        manifest = json.loads(
            Path(__file__).with_name("tinyasr_models.json").read_text("utf8")
        )

        def language_name(code):
            locale = QLocale(code.split("-")[0])
            return (
                QLocale.languageToString(locale.language())
                if locale.language() != QLocale.C
                else code
            )

        for code in sorted(
            manifest["languages"],
            key=lambda k: (k not in ("ta", "hi", "en"), language_name(k)),
        ):
            self.asr_picker.addItem(f"TinyASR - {language_name(code)} ({code})", code)
        choice = (
            self.c["tinyasr_language"]
            if self.c["local_asr"] == "tinyasr"
            else "whisper"
        )
        self.asr_picker.setCurrentIndex(max(0, self.asr_picker.findData(choice)))
        l.addWidget(self.asr_picker)
        l.addWidget(
            label(
                "Advanced settings · JSON. Provider and microphone use the menus above. Store API keys in "
                + str(HOME / ".env")
                + ". Cloud speech uploads recorded commands."
            )
        )
        self.config = QPlainTextEdit()
        self.config.setPlainText(
            json.dumps(
                {
                    k: v
                    for k, v in self.c.items()
                    if k
                    not in (
                        "provider",
                        "microphone",
                        "auto_approve",
                        "local_mode",
                        "local_asr",
                        "tinyasr_language",
                    )
                },
                indent=2,
            )
        )
        l.addWidget(self.config, 1)
        l.addWidget(button("Save for next launch", self.configure, "go"))
        self.plugins = Plugins(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(self.plugins)
        scroll.setStyleSheet(
            "QScrollArea, QScrollArea > QWidget > QWidget {background:#0b101c}"
        )
        self.views[5].addWidget(scroll)
        self.work_pages = [workspace_ui.Page(self, studio) for studio in (False, True)]
        for index, page in enumerate(self.work_pages, 6):
            self.views[index].addWidget(page)
        self.select(0)
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        menu = QMenu(self)
        menu.addAction("Show Siri", self.restore)
        menu.addAction("Wake Siri", self.call_once)
        self.shift_action = menu.addAction("Shift+Numpad 2 wakes Siri")
        self.shift_action.setCheckable(True)
        self.shift_action.triggered.connect(self.set_shift_wake)
        self.keypad = KeypadWake(int(self.winId()))
        self.shift_registered = False
        self.owner_action = menu.addAction("Only my voice")
        self.owner_action.setCheckable(True)
        self.owner_action.setChecked(self.c.get("owner_only", False))
        self.owner_action.triggered.connect(self.set_owner_only)
        menu.addAction("Set up my voice", self.enroll)
        self.wake_action = menu.addAction("Hey Siri listening")
        self.wake_action.setCheckable(True)
        self.wake_action.triggered.connect(self.wake.click)
        self.login_action = menu.addAction("Start at sign-in")
        self.login_action.setCheckable(True)
        self.login_action.setChecked(startup.shortcut_path().exists())
        self.login_action.triggered.connect(self.start_at_login)
        self.reminder_banner = ReminderBanner()
        self.scheduler = workspace_ui.Scheduler(self)
        self.reminders = CalendarReminders(
            self, self.c, self.reminder_banner.notify, self.voice.announce
        )
        if "--smoke" in sys.argv:
            self.reminders.stop()
        self.reminder_action = menu.addAction("Calendar reminders · 10 minutes before")
        self.reminder_action.setCheckable(True)
        self.reminder_action.setChecked(self.reminders.enabled)
        self.reminder_action.triggered.connect(self.toggle_reminders)
        self.reminder_speech = menu.addAction("Speak calendar reminders")
        self.reminder_speech.setCheckable(True)
        self.reminder_speech.setChecked(self.reminders.spoken)
        self.reminder_speech.triggered.connect(self.toggle_reminder_speech)
        menu.addSeparator()
        menu.addAction("Stop and disarm", self.cancel)
        menu.addAction("Quit Siri", QApplication.instance().quit)
        self.tray.setToolTip("Siri · Microphone off")
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda why: self.restore() if why == QSystemTrayIcon.Trigger else None
        )
        self.tray.show()
        self.previous_window = inputs.remember_foreground()
        self.target_timer = QTimer(self)
        self.target_timer.timeout.connect(self.track_window)
        self.target_timer.start(120)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.wave.update)
        self.timer.start(65)
        for i, key in [(1, 27), (2, 78)]:
            if not ctypes.windll.user32.RegisterHotKey(
                int(self.winId()), i, 0x4003, key
            ):
                self.post("System", f"Global shortcut {i} unavailable")
        if not (HOME / "keypad.disabled").exists() and "--smoke" not in sys.argv:
            self.set_shift_wake(True)
        if "--smoke" not in sys.argv:
            self.open_chat(self.chats.current(), startup=True)
        self.worker_thread = threading.Thread(target=self.worker, daemon=True)
        self.worker_thread.start()
        self.voice.start()
        if (
            (not self.c.get("owner_only") or PROFILE.exists())
            and (HOME / "wake.enabled").exists()
            and "--smoke" not in sys.argv
            and self.c["speech"] == "local"
        ):
            self.wake.setChecked(True)
            self.toggle()

    def refresh_qwen3(self):
        if self.qwen_target.is_file():
            self.qwen_timer.stop()
            self.qwen_download.setText("Qwen3 Q8 ready to select")
        else:
            self.qwen_download.setText(install_qwen3.progress(self.qwen_target) or "Qwen3 Q8 unavailable")
        self.qwen_download.show()

    def sync_model(self):
        for mode, b in self.model_buttons.items():
            b.setChecked(mode == chosen_model(self.c))

    def select_model(self, mode):
        try:
            if mode == "qwen3":
                state = install_qwen3.progress(self.qwen_target)
                if state:
                    install_qwen3.resume(self.qwen_target)
                    self.sync_model()
                    QMessageBox.information(self, "Qwen3 14B Abliterated", state + ". Select it once verification finishes.")
                    return
                if self.c["provider"] not in ("local", "auto"):
                    raise ValueError("Choose Local in Settings to use Qwen3 Q8.")
            if (
                mode in ("12b", "14b", "16b", "qwen3")
                and not Path(self.c.get("local_" + mode) or "").is_file()
            ):
                raise ValueError(
                    f"Set local_{mode} in Settings to your {mode.upper()} model file."
                )
            if mode == "3b" and not (HOME / "qwen-3b.gguf").is_file():
                raise ValueError("Run models.ps1 -Upgrade3B to download the 3B model.")
            config = settings()
            config["local_mode"] = mode
            save(config)
            self.c["local_mode"] = mode
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Local model", str(exc))
        self.sync_model()
        if self.agent and self.c["local_mode"] == mode and "--smoke" not in sys.argv:
            # Idle model changes must not inherit a stopped or expired task.
            if self.busy:
                return
            self.agent.stop.clear()
            self.agent.pause.clear()
            self.agent.deadline = time.monotonic() + (180 if mode == "qwen3" else 90)
            threading.Thread(
                target=self.agent.brain.preload, args=(True,), daemon=True
            ).start()

    def sync_auto_approve(self):
        enabled = self.c.get("auto_approve") is True
        self.auto_button.setChecked(enabled)
        self.auto_button.setText("Auto-approve \u00b7 " + ("On" if enabled else "Off"))
        self.auto_button.setToolTip(
            "Click to restore Siri's permission prompts."
            if enabled
            else "Allow all enabled actions without Siri's permission prompts."
        )

    def toggle_auto_approve(self, enabled):
        if enabled:
            self.sync_auto_approve()
            if (
                QMessageBox.warning(
                    self,
                    "Enable auto-approval?",
                    "Siri will run all enabled actions without asking, including sending messages, "
                    "sharing chat or screen content with configured providers, and shutting down this PC. "
                    "Voice recognition mistakes and model suggestions can trigger actions too.\n\n"
                    "This stays on after restart. Click Auto-approve again to turn it off.",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                != QMessageBox.Yes
            ):
                return
        try:
            config = settings()
            config["auto_approve"] = enabled
            save(config)
        except (OSError, ValueError):
            self.sync_auto_approve()
            QMessageBox.warning(
                self,
                "Auto-approve",
                "Could not save the change. The previous setting is still active.",
            )
            return
        self.c["auto_approve"] = enabled
        self.sync_auto_approve()

    def set_owner_only(self, enabled):
        if enabled and not PROFILE.exists():
            self.enroll()
            enabled = PROFILE.exists()
        self.owner_action.setChecked(enabled)
        self.voice.epoch += 1
        self.voice.owner = None
        self.c["owner_only"] = enabled
        config = settings()
        config["owner_only"] = enabled
        save(config)
        try:
            draft = json.loads(self.config.toPlainText())
            draft["owner_only"] = enabled
            self.config.setPlainText(json.dumps(draft, indent=2))
        except (ValueError, TypeError):
            pass

    def enroll(self):
        if self.enrolling:
            self.enrolling.raise_()
            return
        if self.busy:
            QMessageBox.information(
                self, "Voice setup", "Wait for the active task to finish first."
            )
            return
        previous = self.wake.isChecked()
        self.cancel_setup = False
        self.voice.epoch += 1
        self.voice.wake.clear()
        self.voice.until = 0
        self.voice.push.clear()
        self.voice.interrupt.set()
        self.orb.dismiss()
        self.enrolling = Enrollment(self)
        accepted = self.enrolling.exec()
        self.enrolling.deleteLater()
        self.enrolling = None
        self.voice.owner = None
        self.wake.setChecked(
            not self.cancel_setup and bool(accepted or previous) and PROFILE.exists()
        )
        self.toggle()

    def check_update(self):
        if self.isVisible():
            self.update_button.setVisible(
                self.settings_pending or self.sources != startup.sources()
            )

    def restart_updated(self):
        if (
            self.busy
            or self.voice.live()
            or self.input.text()
            or any(self.drafts.values())
            or any(page.running or page.entry.text() for page in self.work_pages)
        ):
            QMessageBox.information(
                self,
                "Restart Siri",
                "Finish the current task and save or clear chat drafts before restarting.",
            )
            return
        self.restart_requested = True
        QApplication.instance().quit()

    def restore(self):
        self.showNormal()
        self.check_update()
        self.raise_()
        self.activateWindow()

    def toggle_reminder_speech(self, enabled):
        try:
            self.reminders.toggle_speech(enabled)
            if not enabled:
                self.voice.cancel_announcements()
        except OSError:
            self.reminder_speech.setChecked(self.reminders.spoken)
            QMessageBox.warning(self, "Calendar", "Could not save the speech setting.")

    def toggle_reminders(self, enabled):
        try:
            self.reminders.toggle(enabled)
            if not enabled:
                self.voice.cancel_announcements()
                self.reminder_banner.hide()
        except OSError:
            self.reminder_action.setChecked(self.reminders.enabled)
            QMessageBox.warning(self, "Calendar", "Could not save the reminder setting.")

    def start_at_login(self, on):
        try:
            startup.configure(on)
        except Exception as exc:
            self.login_action.setChecked(startup.shortcut_path().exists())
            QMessageBox.warning(self, "Start at sign-in", str(exc))

    def track_window(self):
        self.previous_window = inputs.remember_foreground(self.previous_window)

    def set_shift_wake(self, on):
        if on != self.shift_registered:
            changed = self.keypad.enable() if on else self.keypad.disable()
            if changed:
                self.shift_registered = on
                flag = HOME / "keypad.disabled"
                if on:
                    flag.unlink(missing_ok=True)
                else:
                    flag.touch()
            else:
                self.tray.showMessage(
                    "Siri",
                    "Could not change Shift+Numpad 2. Use Ctrl+Alt+N.",
                    QSystemTrayIcon.Warning,
                )
        self.shift_action.setChecked(self.shift_registered)
        self.call_button.setToolTip(
            "Shift+Numpad 2 or Ctrl+Alt+N" if self.shift_registered else "Ctrl+Alt+N"
        )

    def call_once(self):
        if self.voice.quit.is_set() or self.dialog:
            return
        if self.enrolling or (self.c.get("owner_only") and not PROFILE.exists()):
            self.enroll()
            return
        self.follow_epoch = None
        self.voice.interrupt.set()
        self.voice.until = time.monotonic() + 8

    def nativeEvent(self, t, msg):
        m = ctypes.wintypes.MSG.from_address(int(msg))
        if m.message == 0x312 and m.wParam in (1, 2, 3):
            if m.wParam == 1:
                self.cancel()
            elif m.wParam == 2 or self.shift_registered:
                self.call_once()
            return True, 0
        return super().nativeEvent(t, msg)

    def select(self, n):
        for i, b in enumerate(self.nav):
            b.setChecked(i == n)
        self.pages.setCurrentIndex(n)
        if n in (6, 7):
            self.work_pages[n-6].refresh()
        if n in (1, 2, 3):
            sql = [
                "select name,value,confidence,expires from memory",
                'select datetime(t,"unixepoch","localtime"),context,action,result,seconds,reward,feedback from trials',
                'select datetime(t,"unixepoch","localtime"),state,detail from trace',
            ][n - 1]
            rows = self.db.db.execute(sql + " order by rowid desc limit 150")
            self.reports[n - 1].setPlainText(
                "\n\n".join(" · ".join(map(str, r)) for r in rows)
                or "Nothing recorded yet."
            )

    def filter_chats(self):
        query = self.chat_search.text().strip().casefold()
        visible = 0
        active = False
        for i in range(self.history_list.count()):
            row = self.history_list.item(i)
            hidden = query not in row.text().casefold()
            row.setHidden(hidden)
            if not hidden:
                visible += 1
                if row.data(Qt.UserRole) == self.chat_id:
                    active = True
        self.empty_chats.setText(
            "No matching chats." if query else "Saved chats will appear here."
        )
        self.empty_chats.setVisible(not visible)
        self.history_list.setVisible(bool(visible))
        self.rename_button.setEnabled(active)
        self.delete_button.setEnabled(active)

    def pick_chat(self):
        selected = self.history_list.selectedItems()
        if selected and selected[0].data(Qt.UserRole) != self.chat_id:
            self.open_chat(selected[0].data(Qt.UserRole))

    def rename_chat(self):
        key = self.chat_id
        if self.busy or key is None:
            return
        name, ok = QInputDialog.getText(
            self,
            "Rename chat",
            "Chat name (1 to 100 characters)",
            QLineEdit.Normal,
            self.chat_title,
        )
        if not ok or key != self.chat_id or self.busy:
            return
        if not 1 <= len(" ".join(name.split())) <= 100:
            QMessageBox.warning(
                self, "Rename chat", "Enter a name with 1 to 100 characters."
            )
            return
        try:
            self.chats.rename(key, name)
            self.chat_search.clear()
            self.refresh_chats()
        except CHAT_ERRORS:
            self.post("System", "Unable to rename this chat.")

    def refresh_chats(self):
        self.history_list.blockSignals(True)
        self.history_list.clear()
        self.chat_list.clear()
        self.chat_title = ""
        if self.chat_id is None:
            self.chat_list.addItem("New chat", None)
        for key, title, stamp in self.chats.titles():
            item = QListWidgetItem(title)
            item.setData(Qt.UserRole, key)
            item.setToolTip(f"<b>{html.escape(title)}</b><br>{stamp}")
            self.history_list.addItem(item)
            if key == self.chat_id:
                self.chat_title = title
                self.history_list.setCurrentItem(item)
            self.chat_list.addItem(f"{title}  ·  {stamp}", key)
            self.chat_list.setItemData(
                self.chat_list.count() - 1, f"{title}  ·  {stamp}", Qt.ToolTipRole
            )
        self.chat_list.setCurrentIndex(
            0 if self.chat_id is None else self.chat_list.findData(self.chat_id)
        )
        self.history_list.blockSignals(False)
        self.compact_delete.setEnabled(self.chat_id is not None)
        self.compact_rename.setEnabled(self.chat_id is not None)
        self.filter_chats()
        if self.history_list.currentItem():
            self.history_list.scrollToItem(self.history_list.currentItem())

    def open_chat(self, key, startup=False):
        if self.busy:
            return
        if not startup and key == self.chat_id and key is not None:
            return
        try:
            transcript, context, coding = self.chats.load(key)
            self.chats.select(key)
        except CHAT_ERRORS:
            self.refresh_chats()
            self.post(
                "System", "Could not open this saved chat under this Windows account."
            )
            return
        if not startup:
            self.voice.epoch += 1
            self.voice.interrupt.set()
            self.voice.until = 0
            self.follow_epoch = None
            self.orb.dismiss()
            self.hide_window_picker()
            self.drafts[self.chat_id] = self.input.text()
        self.picture.clear()
        self.pending_context = (context, coding)
        self.chat_id = key
        if key is None:
            self.chat_search.clear()
        self.chat.clear()
        self.draft_at = None
        self.last = ""
        if not transcript:
            self.post("Siri", "What can I help you with?")
        for question, reply in transcript:
            self.post("You", question)
            self.post("Siri", reply)
            self.last = reply
        self.log.clear()
        self.plan.clear()
        self.progress.setValue(0)
        self.state.setText("Ready")
        self.task.setText("Waiting for a request")
        self.input.setText(self.drafts.pop(key, ""))
        if (
            not startup
            and key is not None
            and self.history_list.currentItem()
            and self.history_list.currentItem().data(Qt.UserRole) == key
        ):
            self.chat_title = self.history_list.currentItem().text()
            self.chat_list.setCurrentIndex(self.chat_list.findData(key))
            self.compact_delete.setEnabled(True)
            self.compact_rename.setEnabled(True)
            self.filter_chats()
        else:
            self.refresh_chats()
        if not startup:
            self.select(0)
            self.input.setFocus()

    def delete_chat(self):
        key = self.chat_id
        if self.busy or key is None:
            return
        if (
            QMessageBox.question(
                self,
                "Delete chat",
                "Permanently delete this conversation from Siri? Saved preferences and activity logs are separate.",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            != QMessageBox.Yes
        ):
            return
        if self.busy or key != self.chat_id:
            return
        try:
            self.chats.delete(key)
            self.open_chat(None)
            self.drafts.pop(key, None)
        except CHAT_ERRORS:
            self.post("System", "Could not delete this chat.")

    def save_exchange(self):
        if "--smoke" in sys.argv:
            return
        update = self.agent.chat_update
        try:
            if update == ():
                self.chats.clear_context(self.chat_id)
            elif update:
                self.chat_id = self.chats.append(self.chat_id, update)
                self.refresh_chats()
        except CHAT_ERRORS:
            self.post(
                "System",
                "Could not save this exchange. It is available only in this session.",
            )

    def clear_logs(self):
        if (
            not self.busy
            and QMessageBox.question(
                self, "Clear", "Delete activity and learning history?"
            )
            == QMessageBox.Yes
        ):
            self.db.db.executescript(
                "delete from trace;delete from trials;delete from agent_checks;"
            )
            self.select(3)

    def manage_keys(self):
        dialog = ModelKeys(self)
        dialog.exec()
        dialog.deleteLater()

    def configure(self):
        try:
            c = json.loads(self.config.toPlainText())
            c.update(
                provider=self.combo.currentText(),
                microphone=self.device.currentData(),
                local_asr="whisper"
                if self.asr_picker.currentData() == "whisper"
                else "tinyasr",
                tinyasr_language="auto"
                if self.asr_picker.currentData() == "whisper"
                else self.asr_picker.currentData(),
                auto_approve=self.c.get("auto_approve") is True,
                local_mode=self.c["local_mode"],
            )
            for k, v in self.c.items():
                if type(c[k]) != type(v):
                    raise ValueError(k)
            if (
                c["speech"] not in ("local", "openai")
                or c["timeout"] <= 0
                or not c["phrase"].strip()
            ):
                raise ValueError("Check speech, phrase and timeout")
            save(c)
            self.settings_pending = True
            self.check_update()
            QMessageBox.information(
                self,
                "Saved",
                "Use Restart Siri on the Assistant page to apply your settings.",
            )
        except Exception as e:
            QMessageBox.warning(self, "Invalid settings", str(e))

    def compact(self):
        compact = self.side.isVisible()
        self.side.setVisible(not compact)
        self.rail.setVisible(not compact)
        self.expand.setVisible(compact)
        self.chat_bar.setVisible(compact)
        self.examples.setVisible(not compact)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, compact)
        self.resize(575 if compact else 1190, 445 if compact else 765)
        self.show()

    def clear_draft(self):
        if self.draft_at is None:
            return
        cursor = QTextCursor(self.chat.document())
        cursor.setPosition(self.draft_at)
        cursor.movePosition(QTextCursor.End, QTextCursor.KeepAnchor)
        cursor.removeSelectedText()
        self.draft_at = None

    def show_draft(self, text):
        """Replace the unfinished reply in place while the model writes it."""
        bar = self.chat.verticalScrollBar()
        position, follow = bar.value(), bar.value() >= bar.maximum() - 40
        self.clear_draft()
        start = self.chat.document().characterCount() - 1
        self.post("Siri", text)
        self.draft_at = start
        if not follow:
            bar.setValue(position)

    def post(self, name, text):
        self.chat.append(message_html(name, text))
        self.chat.verticalScrollBar().setValue(self.chat.verticalScrollBar().maximum())

    def speech(self):
        self.c["speak"] = self.tts.isChecked()
        self.voice.interrupt.set()

    def toggle(self):
        on = self.wake.isChecked()
        if on and self.c.get("owner_only") and not PROFILE.exists():
            self.wake.setChecked(False)
            self.enroll()
            return
        self.wake_action.setChecked(on)
        self.tray.setToolTip(
            "Siri · " + ("Starting listener" if on else "Microphone off")
        )
        if "--smoke" not in sys.argv and not self.voice.quit.is_set():
            flag = HOME / "wake.enabled"
            if on and self.c["speech"] == "local":
                flag.touch()
            else:
                flag.unlink(missing_ok=True)
        if on:
            self.mic.setText("Starting local wake listener…")
        else:
            self.voice.epoch += 1
        (self.voice.wake.set if on else self.voice.wake.clear)()
        self.wake.setText(self.c["phrase"].title() + ("  ·  On" if on else "  ·  Off"))
        if not on:
            self.voice.until = 0
            self.orb.dismiss()
            self.mic.setText("Microphone off")

    def push(self):
        self.voice.interrupt.set()
        self.voice.push.set()

    def dragEnterEvent(self, event):
        if image_mime(event.mimeData()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        if image_mime(event.mimeData()):
            self.picture.from_mime(event.mimeData())
            event.acceptProposedAction()

    def open_projects(self):
        folder = HOME / "Projects"
        try:
            folder.mkdir(exist_ok=True)
            os.startfile(folder)
        except OSError as exc:
            QMessageBox.warning(self, "Projects", str(exc))

    def build_app(self):
        if self.busy:
            return
        text = self.input.text().strip()
        if text and text != "/build":
            self.input.setText(text if text.startswith("/build ") else "/build " + text)
            self.send()
        else:
            self.input.setText("/build ")
            self.input.setFocus()

    def draw(self):
        if self.busy:
            return
        t = self.input.text().strip()
        if not t:
            self.input.setText("/image ")
            self.input.setFocus()
        elif t != "/image":
            if not t.startswith("/image "):
                self.input.setText("/image " + t)
            self.send()

    def send(self):
        t = self.input.text().strip()
        if not t and self.picture.pending:
            t = "Describe this image."
        if t:
            self.input.clear()
            self.submit(t)

    def hide_window_picker(self):
        if self.window_picker:
            picker, self.window_picker = self.window_picker, None
            picker.hide()
            picker.deleteLater()

    def pick_window(self, choices, opening=False, tabs=False):
        self.hide_window_picker()
        picker = self.window_picker = QDialog(self, Qt.Tool | Qt.WindowStaysOnTopHint)
        picker.setWindowTitle(
            "Siri - Choose a tab"
            if tabs
            else "Siri - Choose an app"
            if opening
            else "Siri - Choose a window"
        )
        picker.setStyleSheet("QDialog { background: #101726; }")
        picker.setAttribute(Qt.WA_ShowWithoutActivating)
        layout = QVBoxLayout(picker)
        layout.addWidget(
            label(
                "Which app should I open?"
                if opening
                else "Which tab should I close?"
                if tabs
                else "Which window should I close?",
                "title",
            )
        )
        layout.addWidget(label("Say a name or number, or select an option below."))
        for i, choice in enumerate(choices, 1):
            display_name = choice.name.replace("&", "&&")
            title = "" if opening else "   ·   " + choice.title[:65].replace("&", "&&")
            layout.addWidget(
                button(
                    f"{i}   {display_name}{title}",
                    lambda _, n=i: self.submit(f"number {n}"),
                )
            )

        def dismiss():
            if self.window_picker is picker:
                self.agent.tab_close.clear()
                self.agent.window_close.clear()
                self.agent.launcher.clear()
                self.hide_window_picker()

        picker.rejected.connect(dismiss)
        layout.addWidget(button("Cancel", dismiss))
        timer = QTimer(picker)
        timer.setSingleShot(True)
        timer.timeout.connect(dismiss)
        timer.start(60000)
        picker.show()

    def submit(self, t, voice=False):
        k = t.lower().strip(" .!?")
        if self.window_picker and k in (
            "cancel",
            "never mind",
            "nevermind",
            "neither",
            "none",
        ):
            self.agent.tab_close.clear()
            self.agent.window_close.clear()
            self.agent.launcher.clear()
            self.hide_window_picker()
            self.voice.interrupt.set()
            self.post("Siri", "Cancelled.")
            return
        if k in ("cancel", "emergency stop") or (
            k == "stop" and (self.busy or self.voice.muted.is_set())
        ):
            self.cancel()
            return
        if k == "repeat":
            self.voice.say(self.last[:450])
            return
        if self.busy:
            if k in ("pause", "resume", "continue"):
                self.pausing(k == "pause")
            else:
                self.post("System", "Task active. Wait or stop it first.")
            return
        if k in (
            "new chat",
            "start a new chat",
            "start new chat",
            "new conversation",
            "start a new conversation",
        ):
            self.open_chat(None)
            if voice:
                self.voice.say("New chat started.")
            return
        if not self.agent:
            self.post("System", "Starting up. Try again shortly.")
            return
        self.hide_window_picker()
        self.select(0)
        self.busy = True
        self.scheduler.idle = time.monotonic()
        self.chat_bar.setEnabled(False)
        self.history_panel.setEnabled(False)
        self.model_bar.setEnabled(False)
        language = (
            self.voice.asr_language
            if voice
            and self.c.get("local_asr") == "tinyasr"
            and self.c["speech"] == "local"
            else ""
        )
        self.voice.reply_language = self.agent.voice_language = language
        self.agent.stream_answer = voice and self.c["speak"]
        self.voice_request = voice
        self.agent.stop.clear()
        self.agent.pause.clear()
        self.progress.setValue(0)
        self.task.setText(t[:90])
        self.plan.clear()
        self.post("You", t)
        self.track_window()
        self.picture.setEnabled(False)
        self.attach_button.setEnabled(False)
        self.image_button.setEnabled(False)
        self.last_request = t
        self.jobs.put(
            (
                t,
                self.previous_window,
                self.pending_context,
                self.picture.data,
                self.picture.pending,
            )
        )
        if self.picture.pending:
            self.picture.pending = False
            self.picture.info.setText("Temporary image · Ask again")
        self.pending_context = None

    def pausing(self, value=None):
        if not self.busy:
            return
        pause = not self.agent.pause.is_set() if value is None else value
        (self.agent.pause.set if pause else self.agent.pause.clear)()
        self.pause.setText("Resume" if pause else "Pause task")
        self.state.setText("Pause requested" if pause else "Running")

    def cancel(self):
        if self.enrolling:
            self.cancel_setup = True
            self.enrolling.reject()
        if self.agent:
            self.agent.tab_close.clear()
            self.agent.window_close.clear()
            self.agent.launcher.clear()
            self.hide_window_picker()
            self.agent.stop.set()
            self.agent.pause.clear()
        self.follow_epoch = None
        self.voice.interrupt.set()
        self.voice.epoch += 1
        self.voice.until = 0
        self.voice.push.clear()
        self.wake.setChecked(False)
        self.toggle()
        if self.dialog:
            self.dialog.reject()
        if self.busy:
            self.state.setText("Stopping…")

    def worker(self):
        import pythoncom

        pythoncom.CoInitialize()
        try:
            self.agent = Agent(self.c, self.bus.event.emit, self.ask)
            if "--smoke" not in sys.argv:
                threading.Thread(target=self.agent.brain.preload, daemon=True).start()
            while (t := self.jobs.get()) is not None:
                if t == "idle-release":
                    if not self.busy:
                        self.agent.brain.close()
                        self.bus.event.emit("MODEL_IDLE", "")
                    continue
                text, self.agent.previous_window, context, picture, attached = t
                if context is not None:
                    self.agent.restore_chat(*context)
                self.agent.run(text, picture=picture, attached=attached)
                del picture, t
        finally:
            if self.agent:
                self.agent.close()
            pythoncom.CoUninitialize()

    def ask(self, prompt):
        self.decision.clear()
        self.ok = False
        self.bus.event.emit("APPROVE", prompt)
        while not self.decision.wait(0.1):
            self.agent.check()
        return self.ok

    def begin_followup(self):
        epoch, self.follow_epoch = self.follow_epoch, None
        if (
            epoch == self.voice.epoch
            and self.voice.wake.is_set()
            and not self.busy
            and self.c["follow_seconds"] > 0
        ):
            self.voice.until = time.monotonic() + self.c["follow_seconds"]
            self.orb.display("Listening")
            return True
        return False

    def event_received(self, key, value):
        if key == "IMAGE_STARTED":
            if self.busy and not self.agent.stop.is_set():
                self.image_wait.begin()
                self.chat_stack.setCurrentWidget(self.image_wait)
                self.state.setText("Creating image")
            return
        if key == "TEAM":
            self.log.append(html.escape(time.strftime("%H:%M:%S   ") + value))
            return
        if key == "MODEL_IDLE":
            self.model_status.setText("Idle · ready on demand")
            return
        if key == "MODEL_ERROR":
            self.model_status.setText(value)
            return
        if key == "MODEL":
            self.model_status.setText("Loaded: " + value)
            return
        if key == "RUNNING" and value.startswith("Loading "):
            self.model_status.setText(value)
            if not self.busy:
                return
        if key == "DRAFT":
            if self.busy and not self.agent.stop.is_set():
                self.show_draft(value)
            return
        if key == "ANSWER_CHUNK":
            if self.c["speak"] and not self.agent.stop.is_set():
                if self.answer_stream is None:
                    self.answer_stream = queue.Queue()
                    self.voice.say(self.answer_stream)
                self.answer_stream.put(value)
            return
        if key == "TTS":
            if value == "end":
                self.orb.speaking = False
                if self.begin_followup():
                    return
            if self.orb.isVisible():
                self.orb.speaking = value == "start"
                if self.orb.speaking:
                    self.orb.leave = 0
                elif not self.busy:
                    self.orb.finish(0.42)
            return
        if key == "LEVEL":
            self.orb.level(int(value))
            self.wave.level = int(value)
            return
        if key == "MIC":
            self.mic.setText(value)
            self.tray.setToolTip("Siri · " + value[:95])
            if self.voice.quit.is_set():
                return
            if value.startswith("Recording") and self.voice.live():
                self.orb.display("Say again" if "Say again" in value else "Listening")
            elif value == "Voice not matched" and self.orb.isVisible():
                self.orb.display("Voice locked", 2.2)
            elif value.startswith(("No speech", "No clear")) and self.orb.isVisible():
                self.orb.display("Speak again", 2.2)
            elif value.startswith("Transcribing") and self.orb.isVisible():
                self.orb.display("Thinking")
            elif value.startswith("Error") and self.orb.isVisible():
                self.orb.display("Check mic", 1.8)
            elif not self.busy and not self.orb.speaking and not self.orb.leave:
                self.orb.finish()
            if value.startswith("Error"):
                self.wake.setChecked(False)
                self.wake_action.setChecked(False)
                self.wake.setText("Wake off")
                self.tray.showMessage(
                    "Siri microphone", value[:200], QSystemTrayIcon.Warning
                )
            return
        if key == "HEARD":
            epoch, transcript = json.loads(value)
            if self.voice.epoch == epoch:
                self.submit(transcript, True)
            return
        if key == "PROGRESS":
            self.progress.setValue(int(value))
            return
        if key == "PLAN":
            self.plan.setPlainText(
                "\n\n".join(
                    f"{i}   "
                    + str(x[0])
                    + ("" + "  ·  " + ", ".join(map(str, x[1:]))[:120] if x[1:] else "")
                    for i, x in enumerate(json.loads(value), 1)
                )
            )
            return
        if self.orb.isVisible():
            if key in ("PLANNING", "RECOVERING"):
                self.orb.display("Thinking")
            elif key == "RUNNING":
                self.orb.display("Working")
            elif key == "WAITING_FOR_APPROVAL":
                self.orb.display("Permission")
            elif key == "CANCELLED":
                self.orb.dismiss()
            elif key in ("COMPLETED", "FAILED", "REVIEW"):
                self.orb.display(
                    {"COMPLETED": "Done", "FAILED": "Check Siri", "REVIEW": "Review"}[
                        key
                    ],
                    1.25,
                )
        if key == "APPROVE":
            if self.agent.stop.is_set():
                return
            d = self.dialog = QMessageBox(self)
            d.setWindowTitle("Siri · Permission")
            d.setTextFormat(Qt.PlainText)
            d.setText(
                "Allow this action?\n\n"
                + value[:600]
                + (
                    "\n\n… Not all shown. Choose Show Details to read the rest."
                    if len(value) > 600
                    else ""
                )
            )
            if len(value) > 600:
                d.setDetailedText(value)
            d.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
            d.setDefaultButton(QMessageBox.No)
            self.ok = d.exec() == QMessageBox.Yes
            self.dialog = None
            self.decision.set()
            return
        self.state.setText(key.replace("_", " ").title())
        self.log.append(
            html.escape(
                time.strftime("%H:%M:%S")
                + "   "
                + (value if key == "RUNNING" else key.title())
            )
        )
        if key in ("COMPLETED", "FAILED", "CANCELLED", "REVIEW"):
            if getattr(self.agent, "calendar_task", False):
                self.reminders.reset()
            if self.chat_stack.currentWidget() is self.image_wait:
                self.image_wait.end()
                self.chat_stack.setCurrentWidget(self.chat)
                self.input.setFocus()
            if self.dialog:
                self.dialog.reject()
            self.busy = False
            self.pause.setText("Pause task")
            self.last = value
            self.clear_draft()
            self.post("Siri", value)
            self.picture.setEnabled(True)
            self.attach_button.setEnabled(True)
            self.image_button.setEnabled(True)
            if key == "COMPLETED" and self.agent.images.output:
                self.picture.show_image(self.agent.images.output, self.last_request)
            self.agent.images.output = None
            self.last_request = ""
            self.chat_bar.setEnabled(True)
            self.history_panel.setEnabled(True)
            self.model_bar.setEnabled(True)
            if key in ("COMPLETED", "REVIEW"):
                self.save_exchange()
            if key == "COMPLETED" and self.agent.tab_close.pending:
                self.pick_window(self.agent.tab_close.pending, tabs=True)
            elif key == "COMPLETED" and self.agent.window_close.pending:
                self.pick_window(self.agent.window_close.pending)
            elif key == "COMPLETED" and self.agent.launcher.pending:
                self.pick_window(self.agent.launcher.pending, opening=True)
            stream, self.answer_stream = getattr(self, "answer_stream", None), None
            if stream is not None:
                if key in ("CANCELLED", "FAILED"):
                    self.voice.interrupt.set()
                stream.put(None)
            if key != "CANCELLED":
                if stream is None or key == "FAILED":
                    self.voice.say(
                        value.split(" \u00b7 ", 1)[-1]
                        if self.voice_request and value.startswith("Model response")
                        else value
                        if self.voice_request
                        and (len(value) < 180 or self.window_picker)
                        else {
                            "FAILED": "Please check the error.",
                            "REVIEW": "Please check the result.",
                        }.get(key, "Result ready.")
                    )
                if self.voice_request and self.voice.wake.is_set():
                    self.follow_epoch = self.voice.epoch
                    if not self.c["speak"]:
                        self.begin_followup()

    def closeEvent(self, event):
        if "--smoke" in sys.argv or not QSystemTrayIcon.isSystemTrayAvailable():
            event.accept()
            QApplication.instance().quit()
        else:
            event.ignore()
            self.hide()

    def shutdown(self):
        self.reminders.stop()
        self.scheduler.timer.stop()
        self.reminder_banner.close()
        self.voice.quit.set()
        self.orb.dismiss()
        self.cancel()
        self.voice.audio.put(None)
        self.jobs.put(None)
        self.tray.hide()
        self.keypad.disable()
        for i in [1, 2]:
            ctypes.windll.user32.UnregisterHotKey(int(self.winId()), i)


if __name__ == "__main__":
    session = startup.Session()
    if session.duplicate:
        if "--smoke" in sys.argv:
            raise SystemExit("Quit Siri from the tray before the smoke test")
        if "--background" not in sys.argv:
            session.request_show()
        sys.exit(0)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(STYLE)
    w = Dashboard()
    app.aboutToQuit.connect(w.shutdown)
    listener = QTimer(w)
    listener.timeout.connect(lambda: w.restore() if session.requested() else None)
    listener.start(300)
    if "--minimized" in sys.argv:
        w.showMinimized()
    elif "--background" not in sys.argv:
        w.show()
    if "--enroll" in sys.argv:
        QTimer.singleShot(350, w.enroll)
    if "--smoke" in sys.argv:
        QTimer.singleShot(650, lambda: w.submit("status then show memory"))
        QTimer.singleShot(2100, lambda: w.grab().save(str(HOME / "smoke.png")))

        def verify_stop():
            w.voice.until = time.monotonic() + 1
            w.cancel()
            w.event_received("HEARD", json.dumps([w.voice.epoch - 1, "stale command"]))

        QTimer.singleShot(2200, verify_stop)
        QTimer.singleShot(2500, w.close)
    code = app.exec()
    w.worker_thread.join(3)
    if w.agent:
        w.agent.brain.close()
    if "--smoke" in sys.argv:
        assert (
            "CPU" in w.chat.toPlainText()
            and "shortcut" not in w.chat.toPlainText()
            and "stale command" not in w.chat.toPlainText()
            and not w.voice.live()
        ), w.chat.toPlainText()
    if w.restart_requested:
        session.lock.Close()
        subprocess.Popen(
            [sys.executable, str(startup.BASE / "main.py")], cwd=startup.BASE
        )
    sys.exit(code)
