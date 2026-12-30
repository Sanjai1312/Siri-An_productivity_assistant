"""Siri's local plugin and authorization controls."""

import json
import os
import threading

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

import google_link
from store import save, settings


class Plugins(QWidget):
    finished = Signal(bool)

    def __init__(self, dashboard):
        super().__init__()
        self.dashboard = dashboard
        self.connecting = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        def note(text, style="hint"):
            widget = QLabel(text)
            widget.setTextFormat(Qt.PlainText)
            widget.setWordWrap(True)
            widget.setObjectName(style)
            layout.addWidget(widget)
            return widget

        def row():
            line = QHBoxLayout()
            layout.addLayout(line)
            return line

        def action(line, text, fn, primary=False):
            b = QPushButton(text)
            if primary:
                b.setObjectName("go")
            b.clicked.connect(fn)
            line.addWidget(b)
            return b

        note("GOOGLE CALENDAR", "label")
        self.status = note("", "green")
        note(
            "Read your primary calendar for today or tomorrow. Siri cannot edit events. Use the same Google Cloud project for each step."
        )
        links = row()
        for title, path in [
            ("1  Enable API", "apis/library/calendar-json.googleapis.com"),
            ("2  Consent", "auth/overview"),
            ("3  Desktop client", "auth/clients/create"),
        ]:
            action(
                links,
                title,
                lambda _, p=path: QDesktopServices.openUrl(
                    QUrl("https://console.cloud.google.com/" + p)
                ),
            )
        note(
            "Choose External for a personal account and add yourself as a test user under Audience. Create a Desktop app client and download its JSON file."
        )
        controls = row()
        self.login = action(controls, "Connect Google", self.sign_in, True)
        self.unlink = action(controls, "Disconnect", self.unlink_local)
        action(
            controls,
            "Check tomorrow",
            lambda: self.dashboard.submit(
                "Check tomorrow's schedule in Google Calendar"
            ),
        )
        note("MCP PLUGINS", "label")
        self.servers = QComboBox()
        self.servers.addItems(list(dashboard.c["servers"]))
        controls = row()
        controls.addWidget(self.servers, 1)
        action(controls, "List tools", lambda: self.invoke(False))
        action(controls, "Run tool", lambda: self.invoke(True))
        self.tool = QLineEdit()
        self.tool.setPlaceholderText("Tool name, e.g. system_status")
        self.args = QLineEdit()
        self.args.setPlaceholderText("Arguments as JSON, e.g. {}")
        controls = row()
        controls.addWidget(self.tool)
        controls.addWidget(self.args)
        self.name = QLineEdit()
        self.name.setPlaceholderText("Plugin name")
        self.url = QLineEdit()
        self.url.setPlaceholderText("https://…/mcp")
        self.env = QLineEdit()
        self.env.setPlaceholderText("Token variable (optional)")
        controls = row()
        for field in (self.name, self.url, self.env):
            controls.addWidget(field)
        controls = row()
        action(controls, "Add HTTPS plugin", lambda: self.edit(False))
        action(controls, "Remove selected", lambda: self.edit(True))
        note(
            "Only add trusted servers. Enter an environment variable name, never a secret. Review each tool request before approving."
        )
        layout.addStretch()
        self.finished.connect(self.complete)
        self.refresh()

    def refresh(self):
        local = google_link.FILE.exists()
        self.unlink.setEnabled(local and not self.connecting)
        self.login.setEnabled(not self.connecting)
        self.status.setText(
            "Connected · Read only"
            if local
            else "Environment access configured"
            if os.getenv("GOOGLE_CALENDAR_TOKEN")
            else "Not connected · Browser preview only"
        )

    def sign_in(self):
        if self.connecting or self.dashboard.busy:
            return
        if "api" in self.dashboard.c["disabled"]:
            self.status.setText("API access is disabled in Settings.")
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Google Desktop client JSON", "", "JSON (*.json)"
        )
        if not path:
            return
        self.connecting = True
        self.refresh()
        self.status.setText(
            "Approve Calendar access in your browser within three minutes."
        )

        def link():
            try:
                google_link.connect(path)
            except Exception:  # noqa: BLE001 - never show OAuth errors containing credentials
                self.finished.emit(False)
            else:
                self.finished.emit(True)

        threading.Thread(target=link, daemon=True).start()

    def complete(self, success):
        self.connecting = False
        self.refresh()
        if not success:
            self.status.setText(
                "Connection failed. Check the Desktop client, test user and API, then retry. Existing settings were kept."
            )

    def unlink_local(self):
        if (
            QMessageBox.question(
                self,
                "Disconnect Google",
                "Remove the saved sign-in from this PC? Revoke access separately in your Google account.",
            )
            == QMessageBox.Yes
        ):
            google_link.disconnect()
            self.refresh()

    def invoke(self, run):
        request = ["mcp", self.servers.currentText()]
        if run:
            try:
                args = json.loads(self.args.text() or "{}")
                if not isinstance(args, dict) or not self.tool.text().strip():
                    raise ValueError
            except ValueError:
                QMessageBox.warning(
                    self, "Plugin", "Enter a tool name and a JSON object."
                )
                return
            request.extend([self.tool.text().strip(), args])
        self.dashboard.submit("/" + json.dumps(request))

    def edit(self, remove):
        import re

        d = self.dashboard
        if d.busy:
            return
        servers = dict(d.c["servers"])
        name = self.servers.currentText() if remove else self.name.text().strip()
        if remove:
            if name not in servers or servers[name].get("builtin"):
                return
            if (
                QMessageBox.question(
                    self, "Remove plugin", "Remove " + name + " from Siri?"
                )
                != QMessageBox.Yes
            ):
                return
            del servers[name]
        else:
            url = self.url.text().strip()
            endpoint = QUrl(url)
            env = self.env.text().strip()
            if (
                not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", name)
                or name in servers
                or not endpoint.isValid()
                or not endpoint.host()
                or endpoint.scheme() != "https"
                or endpoint.userInfo()
                or endpoint.hasQuery()
                or endpoint.hasFragment()
                or (env and not re.fullmatch(r"[A-Z_][A-Z0-9_]*", env))
            ):
                QMessageBox.warning(
                    self,
                    "Plugin",
                    "Use a unique name, an HTTPS URL without credentials or query, and an optional uppercase variable name.",
                )
                return
            servers[name] = {"url": url, "env": env}
        try:
            config = json.loads(d.config.toPlainText())
            disk = settings()
            if (
                config.get("servers") != d.c["servers"]
                or disk["servers"] != d.c["servers"]
            ):
                raise ValueError
            disk["servers"] = servers
            save(disk)
        except (ValueError, OSError, AttributeError):
            QMessageBox.warning(
                self,
                "Settings",
                "Check your pending server settings before editing plugins.",
            )
            return
        config["servers"] = servers
        d.config.setPlainText(json.dumps(config, indent=2))
        d.c["servers"] = servers
        self.servers.clear()
        self.servers.addItems(list(servers))
        if not remove:
            self.servers.setCurrentText(name)
            for field in (self.name, self.url, self.env):
                field.clear()
