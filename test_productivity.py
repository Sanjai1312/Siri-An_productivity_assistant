import os
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch


class ProductivityTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        os.environ.setdefault("NOVA_HOME", tmp.name)
        import productivity as p
        import work_files
        import work_links

        self.p = p
        for module, name, value in [
            (p, "DB", self.home / "planner.db"),
            (work_files, "HOME", self.home),
            (work_links, "HOME", self.home),
        ]:
            changer = patch.object(module, name, value)
            changer.start()
            self.addCleanup(changer.stop)
        self.host = Mock(c={"disabled": []})

    def cmd(self, t):
        _, key, text = self.p.request(t)
        return self.p.run(self.host, key, text)

    def test_task(self):
        self.assertIn(
            "16:00",
            self.cmd(
                "Hey Siri, add task Revise math due tomorrow at 4 pm high for 45 minutes"
            ),
        )
        self.cmd("Add subtask to 1 Integration")
        with self.assertRaises(ValueError):
            self.cmd("complete task 1")
        self.cmd("finish task 2")
        self.cmd("complete task 1")
        self.assertIn("2 completed", self.cmd("weekly review"))
        self.assertNotIn(b"Revise math", self.p.DB.read_bytes())

    def test_schedule(self):
        self.cmd("add task Write for 55 minutes")
        now = datetime(2027, 1, 1, 7)
        with (
            patch("google_link.token", return_value="fake"),
            patch(
                "google_schedule.day_items",
                return_value=[
                    {
                        "start": {"dateTime": "2027-01-01T08:40:00"},
                        "end": {"dateTime": "2027-01-01T10:30:00"},
                    }
                ],
            ),
        ):
            self.assertIn("10:30", self.p.plan({}, now))
            self.assertIn("11:25", self.p.plan({}, now))
        with patch("google_link.token", return_value=None):
            self.assertIn("unverified", self.p.plan({}, now))

    def test_study(self):
        self.assertIn("80.0%", self.cmd("Add course Algorithms 32/40 4 9"))
        self.cmd("add course Science 18/20 4 8")
        self.assertIn("8.50", self.cmd("my gpa"))
        self.cmd("add flashcard FIFO | queue")
        self.assertIn("FIFO", self.cmd("quiz me"))
        self.assertEqual(self.cmd("show answer 3"), "queue")
        self.cmd("card 3 good")
        self.assertIn("No cards", self.cmd("quiz me"))
        self.assertIn(
            "Review trees", self.cmd("revision plan graphs, trees by 2099-02-01")
        )

    def test_reminders(self):
        import workspace_ui

        self.cmd("focus timer for 1 minute")
        w = Mock(busy=False, c={"speak": True})
        s = workspace_ui.Scheduler.__new__(workspace_ui.Scheduler)
        s.w = w
        s.idle = __import__("time").monotonic()
        with patch("workspace_ui.datetime") as clock:
            clock.now.return_value = datetime.now() + timedelta(minutes=2)
            s.tick()
            s.tick()
        w.voice.announce.assert_called_once()
        w.reminder_banner.notify.assert_called_once()

    def test_habits(self):
        self.cmd("add habit Read")
        self.cmd("log habit 1")
        self.cmd("log habit 1")
        self.assertIn("1/7", self.cmd("weekly review"))

    def test_exports(self):
        from zipfile import is_zipfile

        from openpyxl import load_workbook

        self.cmd("save note <script>bad</script>")
        for ext in ("pptx", "docx", "xlsx", "html"):
            path = Path(self.cmd("export notes as " + ext).removeprefix("Exported "))
            if ext == "html":
                self.assertNotIn("<script>", path.read_text())
            else:
                self.assertTrue(is_zipfile(path))
            if ext == "pptx":
                from pptx import Presentation

                self.assertEqual(len(Presentation(path).slides), 1)
            if ext == "docx":
                from docx import Document

                self.assertIn("bad", Document(path).paragraphs[-1].text)
            if ext == "xlsx":
                self.assertEqual(load_workbook(path).active["A1"].data_type, "s")
        self.assertEqual(self.host.approve.call_count, 4)

    def test_search(self):
        self.cmd("save project note Regression models predict values")
        self.assertIn("Regression", self.cmd("search workspace regression"))
        self.host.brain.ask.return_value = "answer"
        self.assertIn("Retrieved excerpts", self.cmd("ask my notes regression"))
        self.assertTrue(self.host.brain.ask.call_args.kwargs["local_only"])

    def test_project(self):
        import json

        import app_builder
        import work_files as wf
        from store import BASE

        f = self.home / "Projects" / "Example"
        f.mkdir(parents=True)
        body, css, js, steps = app_builder.parse((BASE / "calculator.json").read_text())
        for file, value in zip(
            wf.SOURCE,
            (
                body,
                css,
                js,
                json.dumps(steps),
                app_builder.render("Test", body, css, js),
            ),
        ):
            (f / file).write_text(value, encoding="utf8")
        wf.project(f, "Snapshot")
        (f / "app.js").write_text("bad")
        wf.project(f, "Restore")
        self.assertEqual((f / "app.js").read_text("utf8"), js)
        self.assertIn("passed", wf.project(f, "Test"))

    def test_sync(self):
        import work_links

        self.cmd("add task Local")
        items = {}

        def call(url, body=None, **kw):
            if url.endswith("lists"):
                return {"id": "abc"} if body else {}
            if body:
                item = dict(body, id="foo", etag="1")
                items["foo"] = item
                return item
            return {"items": list(items.values())}

        def sync():
            return work_links.sync(call, lambda: None)

        sync()
        items["foo"]["title"] = "Phone"
        sync()
        self.assertIn("Phone", self.cmd("show tasks"))
        self.cmd("edit task 1 Computer")
        items["foo"]["title"] = "Different"
        self.assertIn("conflict", sync())
        self.assertIn("Computer", self.cmd("show tasks"))
        self.assertEqual(items["foo"]["title"], "Different")

    def test_gmail(self):
        with patch("work_links.request_for") as client:
            client.return_value.return_value = {"id": "one"}
            self.assertIn(
                "unsent", self.cmd("draft email me@example.com | Update | Hello")
            )
            self.assertTrue(client.return_value.call_args.args[0].endswith("/drafts"))
            self.host.approve.assert_called_once()

    def test_guard(self):
        from brain import Brain

        obj = Mock()
        obj.a.c = {}
        obj.window.return_value = 8192
        with patch("brain.psutil.virtual_memory", return_value=Mock(available=100)):
            self.assertEqual(Brain.startup_window(obj), 4096)

    def test_verify(self):
        import desktop

        with (
            patch("desktop.target"),
            patch("desktop.focus"),
            patch("desktop.time.sleep"),
            patch("perception.guarded_click") as click,
            patch("perception.frame", return_value=(Mock(), (0, 0))),
            patch("perception.locate", side_effect=[[(4, 5)], [], [], [(6, 7)]]),
        ):
            self.assertIn(
                "Verified", desktop.vision(self.host, "sample", "Add", True, "Added")
            )
            click.assert_called_once()

    def test_forget(self):
        self.cmd("save note Only a test")
        self.cmd("forget note 1")
        self.host.approve.assert_called_once()
        self.assertNotIn("Only a test", self.cmd("search notes test"))

    def test_private_route(self):
        from agent import Agent
        from store import settings
        import store

        with patch.object(store, "HOME", self.home):
            a = Agent(settings(), lambda *args: None, lambda _: False)
            try:
                with patch.object(a.brain, "ask", side_effect=AssertionError):
                    self.assertIn("Saved note", a.run("Save note ProjectOtter"))
                    self.assertIn("ProjectOtter", a.run("Search notes ProjectOtter"))
                    self.assertIsNone(a.chat_update)
                    self.assertFalse(a.previous)
                    self.assertNotIn(
                        "ProjectOtter",
                        str(a.store.db.execute("select * from trace").fetchall()),
                    )
                    with self.assertRaises(PermissionError):
                        a.execute("workspace", "task", "add task demo")
            finally:
                a.close()

    def test_office_calls(self):
        with patch("work_links.request_for") as client:
            client.return_value.side_effect = [
                {"documentId": "sample"},
                {},
                {"updates": {"updatedRange": "A1:B1"}},
                {"files": [{"name": "Exam.pdf"}]},
            ]
            self.assertIn("sample", self.cmd("google doc Class | Notes"))
            self.assertIn("A1:B1", self.cmd("append sheet example | Name | Hours"))
            self.assertIn("Exam.pdf", self.cmd("drive search Exam"))
            self.assertEqual(self.host.approve.call_count, 2)

    def test_repeat_timer_after_restart(self):
        self.cmd("add task Test due 2026-01-01")
        import workspace_ui

        w = Mock(busy=False, c={"speak": False})
        for _ in range(2):
            s = workspace_ui.Scheduler.__new__(workspace_ui.Scheduler)
            s.w = w
            s.idle = __import__("time").monotonic()
            s.tick()
        w.reminder_banner.notify.assert_called_once()
        w.voice.announce.assert_not_called()
