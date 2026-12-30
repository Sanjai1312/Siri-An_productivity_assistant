"""Exercise Siri's chat controls across fresh Windows processes in a temporary profile."""

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch


def check_upgrade():
    import sqlite3

    from chats import Chats, seal

    db = sqlite3.connect(":memory:", isolation_level=None)
    db.executescript("""
        CREATE TABLE conversations(id INTEGER PRIMARY KEY AUTOINCREMENT,
          title BLOB NOT NULL,updated REAL NOT NULL,cleared_through INTEGER DEFAULT 0);
        CREATE TABLE exchanges(id INTEGER PRIMARY KEY,conversation INTEGER NOT NULL,content BLOB NOT NULL);
    """)
    db.execute(
        "INSERT INTO conversations(title,updated) VALUES(?,1)", (seal("original name"),)
    )
    db.execute(
        "INSERT INTO exchanges(conversation,content) VALUES(1,?)",
        (seal(["create a calculator using python", "answer", True, True]),),
    )
    chats = Chats(db)
    assert next(chats.titles())[1] == "Python Calculator"
    chats.append(1, ("now add GUI", "revision", True, True))
    assert next(chats.titles())[1].endswith("GUI")
    chats.rename(1, "Calculator project")
    chats.append(1, ("add dark mode", "dark", True, True))
    assert next(Chats(db).titles())[1] == "Calculator project"
    assert len(chats.load(1)[0]) == 3
    for i in range(100):
        chats.append(None, (f"Explain item {i}", "answer", True, False))
    assert len(list(chats.titles())) == 101
    db.close()
    print("Upgrade and 101 conversations passed")


def check(stage):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QInputDialog

    from brain import Brain
    from main import Dashboard, QApplication, QMessageBox, Voice
    from store import HOME

    app = QApplication([])
    (HOME / "keypad.disabled").touch()
    with (
        patch.object(Voice, "start"),
        patch.object(Brain, "preload"),
        patch.object(Brain, "ask") as model,
    ):
        w = Dashboard()
        w.show()
        w.activateWindow()
        QTest.qWait(80)

        def wait(predicate):
            limit = time.monotonic() + 8
            while not predicate():
                app.processEvents()
                time.sleep(0.01)
                assert time.monotonic() < limit, "UI timed out"

        def send(text, reply=""):
            model.return_value = reply
            w.input.setText(text)
            w.send()
            wait(lambda: not w.busy)
            assert w.chat_bar.isEnabled()
            if reply:
                assert reply in w.last, w.last

        try:
            wait(lambda: w.agent is not None)
            if stage == "create":
                assert w.chat_id is None
                for lang in ("auto", "ta", "hi", "en", "whisper"):
                    assert w.asr_picker.findData(lang) >= 0
                w.asr_picker.setCurrentIndex(w.asr_picker.findData("auto"))
                baseline = w.chat.toPlainText()
                w.show_draft("## Example\n1. **Title**: Definition")
                doc = w.chat.document()
                assert "**" not in doc.toPlainText()
                assert (
                    doc.find("Example").charFormat().fontPointSize()
                    > doc.find("Title").charFormat().fontPointSize()
                    > doc.find("Definition").charFormat().fontPointSize()
                )
                w.show_draft("```python\n    x = a ** 2  # <tag>")
                assert "Definition" not in doc.toPlainText()
                assert "    x = a ** 2  # <tag>" in doc.toPlainText()
                w.clear_draft()
                assert doc.toPlainText() == baseline
                assert not w.update_button.isVisible()
                with patch("startup.sources", return_value={"main.py": 1}):
                    w.check_update()
                    assert w.update_button.isVisible()
                    w.input.setText("unsent draft")
                    with patch.object(QMessageBox, "information"):
                        w.update_button.click()
                    assert not w.restart_requested
                    w.input.clear()
                w.check_update()
                assert not w.update_button.isVisible()
                assert w.model_buttons["3b"].isChecked()
                w.model_buttons["adaptive"].click()
                assert w.agent.c["local_mode"] == "adaptive"
                w.model_buttons["7b"].click()
                assert w.agent.c["local_mode"] == "7b"
                assert not w.auto_button.isChecked()
                with patch.object(QMessageBox, "warning", return_value=QMessageBox.No):
                    w.auto_button.click()
                assert not w.agent.c["auto_approve"] and not w.auto_button.isChecked()
                with patch.object(QMessageBox, "warning", return_value=QMessageBox.Yes):
                    w.auto_button.click()
                assert w.agent.c["auto_approve"] and w.auto_button.isChecked()
                with patch.object(QMessageBox, "information"):
                    w.configure()
                send(
                    "create a calculator using python",
                    "def cedar_add(x,y):\n    return x+y",
                )
                assert w.chat_id
                w.new_button.click()
                assert w.chat_id is None and "cedar_add" not in w.chat.toPlainText()
                send("What is blue?", "**A color**: A cool hue.")
                assert "cedar_add" not in model.call_args.args[1]
                assert w.chat_list.count() == 2
                assert w.history_list.count() == 2
                assert w.history_list.item(1).text() == "Python Calculator"
                w.chat_search.setText("calcul")
                assert w.history_list.item(0).isHidden()
                w.chat_search.clear()
                app.processEvents()
                rect = w.history_list.visualItemRect(w.history_list.item(1))
                QTest.mouseClick(
                    w.history_list.viewport(), Qt.LeftButton, pos=rect.center()
                )
                assert w.chat_title == "Python Calculator"
                with patch.object(
                    QInputDialog, "getText", return_value=("My Cedar Project", True)
                ) as rename:
                    QTest.keyClick(w, Qt.Key_F2)
                    QTest.qWait(200)
                    assert rename.called
                assert w.chat_title == "My Cedar Project"
                assert w.history_list.currentItem().text() == "My Cedar Project"
                assert "cedar_add" in w.chat.toPlainText()
                assert "A color" not in w.chat.toPlainText()
                assert all(
                    b"cedar_add" not in file.read_bytes()
                    for file in HOME.glob("nova.db*")
                )
            elif stage == "resume":
                assert (
                    w.asr_picker.currentData() == "auto"
                    and w.c["local_asr"] == "tinyasr"
                )
                assert w.model_buttons["7b"].isChecked()
                assert w.auto_button.isChecked() and w.agent.c["auto_approve"]
                w.auto_button.click()
                assert not w.auto_button.isChecked() and not w.agent.c["auto_approve"]
                assert "cedar_add" in w.chat.toPlainText()
                assert "A color" not in w.chat.toPlainText()
                assert w.chat_title == "My Cedar Project"
                send("now add GUI", "Updated GUI version")
                assert "cedar_add" in model.call_args.args[1]
                assert "runnable" in model.call_args.args[0]
                assert w.history_list.item(0).text() == "My Cedar Project"
                with patch.object(
                    QInputDialog, "getText", return_value=("Cancelled name", False)
                ):
                    w.rename_button.click()
                assert w.chat_title == "My Cedar Project"
                send("clear context")
            elif stage == "clear":
                assert (
                    w.asr_picker.currentData() == "auto"
                    and w.c["local_asr"] == "tinyasr"
                )
                assert w.model_buttons["7b"].isChecked()
                assert not w.auto_button.isChecked() and not w.agent.c["auto_approve"]
                assert "Updated GUI version" in w.chat.toPlainText()
                assert w.chat_title == "My Cedar Project"
                send("What did I ask?")
                assert "don't have" in w.last
                with patch.object(
                    QMessageBox, "question", return_value=QMessageBox.Yes
                ):
                    w.delete_button.click()
                assert w.chat_id is None and len(list(w.chats.titles())) == 1
                assert (
                    w.db.db.execute("SELECT count(*) FROM exchanges").fetchone()[0] == 1
                )
            else:
                assert w.chat_id is None and "Updated GUI" not in w.chat.toPlainText()
                w.chat_list.activated.emit(1)
                assert "A color" in w.chat.toPlainText()
                assert (
                    "**" not in w.chat.toPlainText()
                    and "A cool hue." in w.chat.toPlainText()
                )
                send("new chat")
                assert w.chat_id is None
            print(stage, "passed")
        finally:
            w.shutdown()
            w.worker_thread.join(4)
            w.db.db.close()


if __name__ == "__main__":
    if len(sys.argv) == 1:
        check_upgrade()
        with tempfile.TemporaryDirectory() as folder:
            for step in ("create", "resume", "clear", "blank"):
                subprocess.run(
                    [sys.executable, __file__, step],
                    env=dict(os.environ, NOVA_HOME=folder, QT_QPA_PLATFORM="offscreen"),
                    check=True,
                )
    else:
        assert os.environ.get("NOVA_HOME") and Path(
            os.environ["NOVA_HOME"]
        ).parent == Path(tempfile.gettempdir())
        check(sys.argv[1])
