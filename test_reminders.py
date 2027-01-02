import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch


class Reminders(unittest.TestCase):
    def setUp(self):
        from PySide6.QtCore import QCoreApplication

        import calendar_reminders as mod

        self.app = QCoreApplication.instance() or QCoreApplication([])
        self.mod = mod
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        for obj, name in [
            (mod, "SENT"),
            (mod, "PAUSED"),
            (mod, "SILENT"),
            (mod.google_link, "FILE"),
        ]:
            self.enterContext(patch.object(obj, name, root / name))
        mod.google_link.FILE.touch()
        self.notify = Mock()
        self.r = mod.CalendarReminders(None, {"disabled": []}, self.notify)
        self.addCleanup(self.r.stop)

    def test_before_and_restart(self):
        self.r.pending = {"event": (3000, "Demo", False)}
        self.r.deliver(2399)
        self.notify.assert_not_called()
        self.r.deliver(2400)
        self.assertIn("10 minutes", self.notify.call_args.args[0])
        self.assertNotIn("Demo", self.mod.SENT.read_text())
        self.r.sent = self.mod.load_sent()
        self.r.deliver(2550)
        self.notify.assert_called_once()
        self.r.pending = {"moved": (3300, "Demo", False)}
        self.r.deliver(2700)
        self.assertEqual(self.notify.call_count, 2)

    def test_unshown_banner_retries(self):
        self.r.pending = {"event": (3000, "Demo", False)}
        self.notify.side_effect = [False, True]
        self.r.deliver(2400)
        self.assertFalse(self.r.sent)
        self.r.deliver(2401)
        self.r.deliver(2402)
        self.assertEqual(self.notify.call_count, 2)
        self.assertIn("event", self.mod.load_sent())

    def test_late_group_and_expired(self):
        self.r.pending = {
            "a": (3300, "Call", False),
            "b": (3300, "Workshop", False),
            "c": (2999, "Expired", False),
        }
        self.r.deliver(3000)
        self.notify.assert_called_once()
        body = self.notify.call_args.args[1]
        self.assertIn("Workshop", body)
        self.assertIn("Call", body)
        self.assertNotIn("Expired", body)

    def test_spoken_events(self):
        stamp = int(datetime(2030, 5, 3, 15, 30).timestamp())
        self.r.announce = Mock()
        self.r.pending = {"a": (stamp, "Study time", False), "b": (stamp, "Lab", False)}
        self.notify.side_effect = [False, True]
        self.r.deliver(stamp - 600)
        self.r.announce.assert_not_called()
        self.r.deliver(stamp - 599)
        self.r.deliver(stamp - 598)
        self.r.announce.assert_called_once()
        spoken, deadline = self.r.announce.call_args.args
        self.assertIn("Study time starts at 3:30 PM", spoken)
        self.assertIn("Lab starts at 3:30 PM", spoken)
        self.assertEqual(deadline, stamp)

    def test_silent_reminder(self):
        self.r.announce = Mock()
        self.r.toggle_speech(False)
        self.assertTrue(self.mod.SILENT.exists())
        self.r.pending = {"a": (3000, "Study", False)}
        self.r.deliver(2400)
        self.r.toggle_speech(True)
        self.r.config["speak"] = False
        self.r.pending = {"b": (3001, "Lab", False)}
        self.r.deliver(2401)
        self.r.announce.assert_not_called()
        self.assertEqual(self.notify.call_count, 2)

    def test_disconnected_and_paused(self):
        self.r.toggle(False)
        self.assertFalse(self.r.active())
        self.r.toggle(True)
        self.assertTrue(self.r.active())
        self.r.receive(0, {"event": (3000, "Outdated", False)})
        self.assertFalse(self.r.pending)
        self.r.config["disabled"] = ["api"]
        self.assertFalse(self.r.active())
        self.r.config["disabled"] = []
        self.mod.google_link.FILE.unlink()
        self.assertFalse(self.r.active())

    def test_pages_and_midnight(self):
        tomorrow = datetime.now().date() + timedelta(days=1)
        start = datetime.combine(tomorrow, datetime.min.time()).astimezone()
        event = {"id": "r1", "start": {"dateTime": start.astimezone(UTC).isoformat()}}
        with (
            patch.object(self.mod.google_link, "token", return_value="test"),
            patch.object(
                self.mod,
                "get",
                side_effect=[
                    {
                        "items": [
                            event,
                            dict(event, status="cancelled", id="cancelled"),
                        ],
                        "nextPageToken": "p",
                    },
                    {
                        "items": [
                            {
                                "id": "a",
                                "start": {"date": str(tomorrow)},
                                "summary": "Holiday",
                            }
                        ]
                    },
                ],
            ) as get,
        ):
            now = start.timestamp() - 600
            self.r.pending = self.mod.upcoming(now)
            self.assertEqual(len(self.r.pending), 2)
            self.assertEqual(get.call_args.args[1]["pageToken"], "p")
            self.r.announce = Mock()
            self.r.deliver(now)
            self.assertIn(
                "Holiday is an all-day event tomorrow, starting at midnight",
                self.r.announce.call_args.args[0],
            )
            self.assertIn("All day tomorrow", self.notify.call_args.args[1])
