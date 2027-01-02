"""Planner and Studio pages. Network and document work stays off the GUI thread."""

import sqlite3
import sys
import threading
import time
from contextlib import closing
from datetime import datetime

import psutil
from PySide6.QtCore import QDateTime, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateTimeEdit,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

import productivity as p
import work_files as files
import work_links as links
from store import HOME


def bar(layout):
    line = QHBoxLayout()
    layout.addLayout(line)
    return line


def button(layout, text, callback, primary=False):
    b = QPushButton(text)
    if primary:
        b.setObjectName("go")
    b.clicked.connect(lambda: callback())
    layout.addWidget(b)
    return b


def caption(layout, text):
    q = QLabel(text)
    q.setObjectName("hint")
    q.setWordWrap(True)
    layout.addWidget(q)
    return q


class Page(QWidget):
    ready = Signal(str)

    def __init__(self, w, studio=False):
        super().__init__(w)
        self.w = w
        self.running = False
        self.studio = studio
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        self.head = caption(layout, "")
        self.head.setObjectName("green")
        if studio:
            line = bar(layout)
            button(line, "Open TwinDesk", self.launch_twindesk)
            button(line, "Connect TwinDesk", lambda: w.submit("connect twindesk"))
            button(line, "Phone status", lambda: w.submit("phone status"), True)
            line = bar(layout)
            self.services = QComboBox()
            self.services.addItems([*links.SCOPES, "GitHub", "Notion"])
            line.addWidget(self.services, 1)
            button(line, "Connect", self.link, True)
            button(line, "Disconnect", self.unlink)
            button(line, "Commands", self.help)
            caption(
                layout,
                "Google uses your Calendar desktop client with a separate permission for each service. GitHub and Notion use your own token.",
            )
            line = bar(layout)
            self.projects = QComboBox()
            self.projects.setSizeAdjustPolicy(
                QComboBox.AdjustToMinimumContentsLengthWithIcon
            )
            self.projects.setMinimumContentsLength(8)
            line.addWidget(self.projects, 1)
            for key in ["Test", "Snapshot", "Restore", "Git status"]:
                button(line, key, lambda a=key: self.project(a))
            if not (files.ROOT / "model_quantized.onnx").exists():
                button(
                    layout, "Install local semantic search · 23 MB", self.install_search
                )
            self.auto = QCheckBox("Release idle local model after 15 minutes")
            self.auto.setChecked((HOME / "release-idle").exists())
            self.auto.toggled.connect(self.release)
            layout.addWidget(self.auto)
        else:
            line = bar(layout)
            for key, cmd in [
                ("Plan today", "plan today"),
                ("Tomorrow", "plan tomorrow"),
                ("Focus 25 min", "start pomodoro"),
                ("Weekly review", "weekly review"),
            ]:
                button(line, key, lambda c=cmd: w.submit(c), key == "Plan today")
            line = bar(layout)
            button(line, "Overview", self.refresh)
            button(line, "Study", self.study)
            button(line, "Import text", self.ingest)
            button(line, "Notes", self.notes)
            button(line, "Commands", self.help)
            line = bar(layout)
            self.tasks = QComboBox()
            self.tasks.setSizeAdjustPolicy(
                QComboBox.AdjustToMinimumContentsLengthWithIcon
            )
            self.tasks.setMinimumContentsLength(9)
            line.addWidget(self.tasks, 1)
            button(line, "New task", lambda: self.edit_task(False), True)
            self.edit_button = button(line, "Edit", lambda: self.edit_task(True))
            self.done_button = button(
                line,
                "Complete",
                lambda: w.submit(f"complete task {self.tasks.currentData()}"),
            )
            self.daily = QCheckBox("Morning and evening reminders")
            with closing(p.connect()) as db:
                self.daily.setChecked(bool(p.rows(db, "routine")))
            self.daily.toggled.connect(self.routines)
            layout.addWidget(self.daily)
        self.out = QPlainTextEdit()
        self.out.setReadOnly(True)
        layout.addWidget(self.out, 1)
        line = bar(layout)
        self.entry = QLineEdit()
        self.entry.setPlaceholderText(
            "Enter a command or select Commands for examples"
            if studio
            else "Add task revise algorithms due tomorrow at 5 pm high"
        )
        line.addWidget(self.entry, 1)
        self.entry.returnPressed.connect(self.send)
        button(line, "Run", self.send, True)
        self.ready.connect(self.finish)

    def edit_task(self, existing):
        if self.w.busy or self.running:
            return
        task_id = self.tasks.currentData() if existing else None
        with closing(p.connect()) as db:
            record = dict(p.pending(db)).get(task_id, {})
        if existing and not record:
            self.refresh()
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Edit task" if existing else "New task")
        dialog.setMinimumWidth(420)
        form = QFormLayout(dialog)
        name = QLineEdit(record.get("name", ""))
        form.addRow("Task", name)
        priority = QComboBox()
        priority.addItems(["High", "Medium", "Low"])
        priority.setCurrentIndex(record.get("priority", 1))
        form.addRow("Priority", priority)
        minutes = QSpinBox()
        minutes.setRange(1, 720)
        minutes.setValue(record.get("minutes", 30))
        minutes.setSuffix(" minutes")
        form.addRow("Duration", minutes)
        enabled = QCheckBox("Deadline")
        enabled.setChecked(bool(record.get("due")))
        due = QDateTimeEdit(
            QDateTime.fromString(record["due"], "yyyy-MM-dd HH:mm")
            if enabled.isChecked()
            else QDateTime.currentDateTime().addDays(1)
        )
        due.setDisplayFormat("yyyy-MM-dd HH:mm")
        due.setCalendarPopup(True)
        due.setEnabled(enabled.isChecked())
        enabled.toggled.connect(due.setEnabled)
        form.addRow(enabled, due)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        buttons.button(QDialogButtonBox.Save).setEnabled(bool(name.text()))
        name.textChanged.connect(
            lambda t: buttons.button(QDialogButtonBox.Save).setEnabled(bool(t.strip()))
        )
        form.addRow(buttons)
        if dialog.exec() != QDialog.Accepted:
            return
        data = {
            "name": name.text().strip(),
            "minutes": minutes.value(),
            "priority": priority.currentIndex(),
            "due": due.dateTime().toString("yyyy-MM-dd HH:mm")
            if enabled.isChecked()
            else "",
        }
        with closing(p.connect()) as db, db:
            db.execute("begin immediate")
            if existing:
                if dict(p.pending(db)).get(task_id) != record:
                    self.out.setPlainText(
                        "This task changed. Refresh Overview and retry."
                    )
                    return
                p.save(db, task_id, dict(record, **data))
            else:
                p.add(db, "task", **data)
        self.refresh()

    def send(self):
        t = self.entry.text().strip()
        if self.w.busy or self.running:
            return
        import mobile_agent

        if not (p.request(t) or mobile_agent.request(t)):
            self.help()
            return
        self.entry.clear()
        self.w.submit(t)

    def release(self, checked):
        flag = HOME / "release-idle"
        if checked:
            flag.touch()
        else:
            flag.unlink(missing_ok=True)

    def routines(self, checked):
        with closing(p.connect()) as db, db:
            db.execute("delete from records where kind='routine'")
            if checked:
                p.add(db, "routine")

    def refresh(self):
        if self.running:
            return
        if self.studio:
            vm = psutil.virtual_memory()
            self.head.setText(
                f"CPU {psutil.cpu_percent()}%    ·    RAM {vm.percent}%    ·    {vm.available / 2**30:.1f} GB available"
            )
            self.projects.clear()
            self.projects.addItems(
                sorted(
                    [
                        x.name
                        for x in (HOME / "Projects").glob("*")
                        if x.is_dir() and (x / "tests.json").exists()
                    ],
                    reverse=True,
                )
            )
            accounts = [
                name
                for name in [*links.SCOPES, "GitHub", "Notion"]
                if links.path(name).exists()
            ]
            self.out.setPlainText(
                "Saved connections  ·  "
                + (", ".join(accounts) or "None")
                + "\n\nProjects  ·  "
                + str(self.projects.count())
                + "\nSnapshots include web source and tests. Restore makes a backup first. Rebuild packaged files separately.\n\n"
                + STUDIO
            )
        else:
            with closing(p.connect()) as db:
                tasks = p.pending(db)
                self.tasks.clear()
                for i, r in tasks:
                    self.tasks.addItem(p.title(i, r), i)
                self.done_button.setEnabled(bool(tasks))
                self.edit_button.setEnabled(bool(tasks))
                self.head.setText(
                    f"{datetime.now():%A, %d %B}    ·    {len(tasks)} open tasks    ·    {len(p.rows(db, 'note'))} notes"
                )
                timers = [
                    r["end"][11:16]
                    for _, r in p.rows(db, "focus")
                    if r["end"] > datetime.now().isoformat()
                ]
                self.out.setPlainText(
                    ("Focus until " + timers[0] + "\n\n" if timers else "")
                    + p.review(db, datetime.now())
                    + "\n\n"
                    + (
                        "Select Commands to explore study, notes and exports."
                        if tasks
                        else PLANNER
                    )
                )

    def help(self):
        self.out.setPlainText(STUDIO if self.studio else PLANNER)

    def study(self):
        with closing(p.connect()) as db:
            self.out.setPlainText(p.study(db) + "\n\n" + STUDY)

    def notes(self):
        with closing(p.connect()) as db:
            self.out.setPlainText(
                "\n".join(
                    r.get("category", "Document") + " · " + p.title(i, r)
                    for kind in ("note", "document")
                    for i, r in p.rows(db, kind)
                )
                or "No saved notes or documents."
            )

    def later(self, fn):
        if self.running:
            return
        self.running = True
        self.out.setPlainText("Working…")

        def work():
            try:
                message = fn()
            except Exception as e:
                message = f"{type(e).__name__}. Check the file, API access or credentials and try again."
            try:
                self.ready.emit(message)
            except RuntimeError:
                pass

        threading.Thread(target=work, daemon=True).start()

    def finish(self, message):
        self.running = False
        self.refresh()
        self.out.setPlainText(message + "\n\n" + self.out.toPlainText())

    def launch_twindesk(self):
        import hashlib
        import subprocess

        exe = HOME / "TwinDesk-Portable-3.6.5.exe"

        def launch():
            if not exe.is_file():
                return "Open your installed TwinDesk app, then enable the AI agents plugin."
            with exe.open("rb") as f:
                checksum = hashlib.file_digest(f, "sha256").hexdigest()
            if (
                checksum
                != "951156153aff242938182742f0ad8936d72be611c6c69e5f2ea86886808e28c5"
            ):
                return "TwinDesk file differs from the official Windows build. Launch cancelled."
            subprocess.Popen([str(exe)], cwd=HOME)
            return "TwinDesk launch requested. Choose Connection to pair your Android phone."

        self.later(launch)

    def install_search(self):
        from install_memory import install

        def download():
            install()
            return "Semantic search installed."

        self.later(download)

    def ingest(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Import local text", "", "Documents (*.pdf *.docx *.md *.txt)"
        )
        if path:
            self.later(lambda: "Saved document #" + str(files.ingest(path)))

    def project(self, action):
        name = self.projects.currentText()
        if not name:
            return
        if (
            action == "Restore"
            and QMessageBox.question(
                self,
                "Restore source",
                "Replace current web source and tests with the last snapshot of "
                + name
                + "?",
            )
            != QMessageBox.Yes
        ):
            return
        self.later(lambda: files.project(HOME / "Projects" / name, action))

    def link(self):
        name = self.services.currentText()
        if self.running:
            return
        if name in links.SCOPES:
            import google_link

            if not google_link.FILE.exists():
                self.out.setPlainText("Connect Google Calendar in Plugins first.")
                return

            def work():
                links.authorize(name)
                return "Connected " + name

            self.later(work)
        else:
            token, ok = QInputDialog.getText(
                self,
                name,
                "Personal access token" if name == "GitHub" else "Integration token",
                QLineEdit.Password,
            )
            if ok and token.strip():
                links.store_key(name, token.strip())
                self.refresh()

    def unlink(self):
        name = self.services.currentText()
        if (
            not self.running
            and QMessageBox.question(
                self,
                "Disconnect",
                "Remove local credentials for "
                + name
                + "? This does not revoke provider access.",
            )
            == QMessageBox.Yes
        ):
            links.path(name).unlink(missing_ok=True)
            self.refresh()


PLANNER = """Try these commands in chat or below

Add task submit report due tomorrow at 4 pm high for 45 minutes
Add subtask to 1 proofread
Edit task 1 submit report due 2027-12-15 at 16:00
Complete task 1
Morning briefing
Stop focus timer
Add habit Read 20 minutes
Log habit 2
Save project note Use Python for the lab
Search workspace Python
Ask my notes how does Python handle lists?
Quiz from notes Python
Viva from notes databases
Export tasks as xlsx

Use the numbers shown beside each record. Exports support tasks or notes in xlsx, docx, pptx and html. HTML is a portable offline checklist.

"""
STUDY = """Study commands

Add course Algorithms 32/40 4 9
Update course Algorithms 33/41 4 9
Revision plan graphs, trees, sorting by 2027-12-15
Add flashcard What does FIFO mean? | First in, first out
Quiz me
Show answer 3
Card 3 good

Course values are attendance, credits and grade out of 10. Rate answers again, good or easy."""
PLANNER += STUDY
STUDIO = """Android · TwinDesk

Enable AI agents in TwinDesk and choose Let an agent ask to be added.
Connect TwinDesk
Phone status
Open Maps on my phone
Check phone notifications
Ring my phone
Stop ringing my phone
Pause music on my phone
Copy to phone sample text

Account commands

Inbox digest
Archive mail MESSAGE_ID
Draft email recipient | subject | message
Drive search lecture
Google doc Title | text
Append doc DOCUMENT_ID | text
Append sheet SPREADSHEET_ID | cell one | cell two
Sync Google Tasks
GitHub notifications
Notion search project

Sync creates a dedicated Google Tasks list for phone access. Run it again to pull changes. Dates sync, time of day stays local. Deletions are never propagated."""


def morning(c):
    import integrations

    now = datetime.now()
    lines = p.plan(c, now).splitlines()
    report = " · ".join(lines[:3])
    if "weather" not in c.get("disabled", []) and c.get("city"):
        try:
            report += "\n" + integrations.weather(
                c["city"], "current", c.get("weather_places")
            )
        except Exception:
            report += "\nWeather unavailable."
    return report[:400]


class Scheduler:
    def __init__(self, w):
        self.w = w
        self.idle = time.monotonic()
        self.brief = {}
        self.timer = QTimer(w)
        self.timer.timeout.connect(self.tick)
        if "--smoke" not in sys.argv:
            self.timer.start(10000)

    def tick(self):
        w = self.w
        if w.busy:
            self.idle = time.monotonic()
        if (
            w.agent
            and time.monotonic() - self.idle >= 900
            and (HOME / "release-idle").exists()
        ):
            self.idle = time.monotonic()
            w.jobs.put("idle-release")
        try:
            with closing(p.connect()) as db, db:
                for key, heading, text in p.alerts(db, datetime.now()):
                    if db.execute(
                        "select 1 from delivered where key=?", (key,)
                    ).fetchone():
                        continue
                    if key.startswith("am-"):
                        if key not in self.brief:
                            self.brief[key] = None

                            def build(k=key, fallback=text):
                                try:
                                    self.brief[k] = morning(w.c.copy())
                                except Exception:
                                    self.brief[k] = fallback

                            threading.Thread(target=build, daemon=True).start()
                        if not self.brief[key]:
                            continue
                        text = self.brief[key]
                    if w.reminder_banner.notify(heading, text):
                        db.execute("insert or ignore into delivered values(?)", (key,))
                        if w.c.get("speak"):
                            w.voice.announce(heading + ". " + text, time.time() + 120)
                    break
        except (sqlite3.Error, OSError):
            return
