"""Siri's local plugin and authorization controls."""

import json
import os
import threading

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

import free_search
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
            "Read, create, change and delete primary calendar events. Use the same Google Cloud project for each step."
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
        note("WHATSAPP DESKTOP", "label")
        note("Uses the WhatsApp account linked on this PC. Message commands including WhatsApp Web use Desktop. Siri checks the recipient and asks before typing or sending.")
        action(row(), "Check WhatsApp Desktop", lambda: dashboard.submit("check WhatsApp Desktop"))
        note("MCP PLUGINS", "label")
        action(row(), "Free search · Tavily and Exa", self.search_settings)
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

    def search_settings(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Free search")
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("Tavily Basic → Exa Auto → Wikipedia or Google News"))
        layout.addWidget(
            QLabel(
                "Monthly search attempts on this PC · " + free_search.month() + " UTC"
            )
        )
        fields = {}
        for name, info in free_search.status().items():
            line = QHBoxLayout()
            layout.addLayout(line)
            label = f"{name.title()}   {info['reserved']} / {info['limit']}"
            if info["exhausted"]:
                label += " · limit reached"
            line.addWidget(QLabel(label))
            link = QPushButton("Get free key")
            url = (
                "https://app.tavily.com/"
                if name == "tavily"
                else "https://dashboard.exa.ai/"
            )
            link.clicked.connect(lambda _, u=url: QDesktopServices.openUrl(QUrl(u)))
            line.addWidget(link)
            field = QLineEdit()
            field.setEchoMode(QLineEdit.Password)
            field.setPlaceholderText(
                "Saved · leave blank to keep"
                if info["configured"]
                else f"Optional {name.title()} API key"
            )
            layout.addWidget(field)
            remove = QCheckBox("Remove saved key")
            remove.setVisible(info["configured"])
            remove.toggled.connect(field.setDisabled)
            layout.addWidget(remove)
            fields[name] = field, remove
        layout.addWidget(
            QLabel(
                "Keys are encrypted for your Windows user. Searches send your question to providers."
            )
        )
        consent = QCheckBox(
            "I use free accounts with no payment method, paid credits, pay-as-you-go or auto-recharge."
        )
        layout.addWidget(consent)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        layout.addWidget(buttons)
        buttons.rejected.connect(dialog.reject)

        def commit():
            import pywintypes

            values = free_search.keys()
            for name, (field, remove) in fields.items():
                if remove.isChecked():
                    values.pop(name, None)
                elif field.text().strip():
                    if not consent.isChecked():
                        QMessageBox.warning(
                            dialog,
                            "Free search",
                            "Confirm free-only billing before adding a key.",
                        )
                        return
                    values[name] = field.text().strip()
            try:
                free_search.save_keys(values)
            except (ValueError, OSError, pywintypes.error):
                QMessageBox.warning(
                    dialog,
                    "Free search",
                    "Could not save. Check key format and Windows permissions.",
                )
                return
            dialog.accept()

        buttons.accepted.connect(commit)
        dialog.exec()
        for field, _ in fields.values():
            field.clear()
        dialog.deleteLater()

    def refresh(self):
        local = google_link.FILE.exists()
        self.unlink.setEnabled(local and not self.connecting)
        writable = google_link.writable()
        self.login.setText(
            "Enable event editing" if local and not writable else "Connect Google"
        )
        self.login.setEnabled(not self.connecting)
        self.status.setText(
            "Connected · Read and edit"
            if writable
            else "Connected · Read only"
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
        if success:
            self.dashboard.reminders.reset()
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
            self.dashboard.voice.cancel_announcements()
            self.dashboard.reminder_banner.hide()
            self.dashboard.reminders.reset()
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
