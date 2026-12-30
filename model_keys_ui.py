"""Local password fields. Stored secrets are never populated into the widgets."""

import pywintypes
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

import model_chain
from store import save, settings


class ModelKeys(QDialog):
    def __init__(self, dashboard):
        super().__init__(dashboard)
        self.dashboard = dashboard
        self.setWindowTitle("Siri · Model fallback")
        self.setMinimumWidth(510)
        self.setStyleSheet("QDialog {background:#0b101c}")
        layout = QVBoxLayout(self)
        hint = QLabel(
            "Gemini 1–3 → Groq 1–3 → local Qwen\nEmpty slots are skipped. Leave a saved field blank to keep its key."
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)
        configured = dict(model_chain.configured())
        self.rows = {}
        for slot in model_chain.SLOTS:
            row = QHBoxLayout()
            layout.addLayout(row)
            row.addWidget(QLabel(slot.replace("_", " ").title()))
            field = QLineEdit()
            field.setEchoMode(QLineEdit.Password)
            field.setPlaceholderText(
                "Configured" if slot in configured else "Paste API key"
            )
            field.setMaxLength(512)
            row.addWidget(field, 1)
            remove = QCheckBox("Clear saved")
            row.addWidget(remove)
            self.rows[slot] = (field, remove)
        details = QLabel(
            "Keys are encrypted for this Windows account. Siri asks before sharing prompts and recent context with cloud providers. Images stay local in Auto mode."
        )
        details.setWordWrap(True)
        layout.addWidget(details)
        button = QPushButton("Save and use Auto")
        button.setObjectName("go")
        button.clicked.connect(self.apply)
        layout.addWidget(button)

    def apply(self):
        if self.dashboard.busy:
            QMessageBox.information(self, "Siri", "Wait for the active task to finish.")
            return
        try:
            keys = model_chain.load()
            for slot, (field, remove) in self.rows.items():
                key = field.text().strip()
                if remove.isChecked():
                    keys.pop(slot, None)
                elif key:
                    if not key.isascii() or not key.isprintable() or " " in key:
                        QMessageBox.warning(
                            self,
                            "Check key",
                            "Use a key without spaces or control characters.",
                        )
                        return
                    keys[slot] = key
            model_chain.save(keys)
            c = settings()
            c["provider"] = "auto"
            save(c)
        except (OSError, ValueError, pywintypes.error):
            QMessageBox.warning(
                self,
                "Siri",
                "Could not save the configuration. Check your Windows account and local storage.",
            )
            return
        self.dashboard.c["provider"] = "auto"
        self.dashboard.combo.setCurrentText("auto")
        self.dashboard.provider.setText("●  Auto")
        self.accept()
