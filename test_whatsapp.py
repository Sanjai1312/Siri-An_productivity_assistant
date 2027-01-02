import unittest
from unittest.mock import Mock, patch


class WhatsAppTest(unittest.TestCase):
    def setUp(self):
        import whatsapp_desktop as wa

        self.wa = wa

    def test_web_phrase(self):
        self.assertEqual(
            self.wa.request("Hey Siri, send hi to Alex Smith in WhatsApp Web"),
            ["whatsapp", "send", "Alex Smith", "hi"],
        )

    def test_forms(self):
        for text in (
            "WhatsApp Alex saying Hi!",
            "send a WhatsApp message to Alex saying Hi!",
            "send a WhatsApp message Hi! to Alex",
            "send to Alex saying Hi! on WhatsApp",
        ):
            self.assertEqual(self.wa.request(text), ["whatsapp", "send", "Alex", "Hi!"])

    def test_no_takeover(self):
        for text in (
            "open WhatsApp Web",
            "WhatsApp",
            "type send hi to Alex in WhatsApp",
            "open WhatsApp on my phone",
            "send hi to Alex",
        ):
            self.assertIsNone(self.wa.request(text))

    def test_help(self):
        self.assertEqual(self.wa.request("send a message on WhatsApp")[1], "help")

    def test_preview(self):
        host = Mock()
        host.approve.side_effect = PermissionError
        with (
            patch.object(self.wa, "Window") as init,
            patch("whatsapp_desktop.time.sleep"),
        ):
            window = init.return_value
            window.select.return_value = "Alex"
            with self.assertRaises(PermissionError):
                self.wa.run(host, "send", "Alex", "Hi")
            host.approve.assert_called_once_with(
                "WhatsApp Desktop · Send to Alex?\n\nHi", always=True
            )
            window.prepare.assert_not_called()
            window.send.assert_not_called()

    def test_mismatch(self):
        host = Mock()
        with (
            patch.object(self.wa, "Window") as init,
            patch("whatsapp_desktop.time.sleep"),
        ):
            window = init.return_value
            window.verify.side_effect = ValueError
            with self.assertRaises(ValueError):
                self.wa.run(host, "send", "Alex", "Hi")
            host.approve.assert_not_called()
            window.send.assert_not_called()

    def test_draft(self):
        with (
            patch.object(self.wa, "Window") as init,
            patch("whatsapp_desktop.time.sleep"),
            patch("desktop.focus"),
        ):
            w = init.return_value
            w.select.return_value = "Alex"
            self.wa.run(Mock(), "draft", "Alex", "Hi")
            w.prepare.assert_called_once_with("Alex", "Hi")
            w.send.assert_not_called()

    def test_duplicate(self):
        win = self.wa.Window.__new__(self.wa.Window)
        win.check = Mock()
        win.click = Mock()
        box = Mock(CurrentValue="")
        box.SetValue.side_effect = lambda x: setattr(box, "CurrentValue", x)
        win.search = Mock(return_value=box)
        win.matches = Mock(return_value=[("Alex", Mock()), ("Alex", Mock())])
        with self.assertRaises(ValueError):
            win.select("Alex")
        self.assertEqual(box.CurrentValue, "")
        win.click.assert_not_called()

    def test_focus_settles_after_dialog(self):
        import os

        w = self.wa.Window.__new__(self.wa.Window)
        w.h = 55
        w.host = Mock()
        with (
            patch("desktop.gui.GetForegroundWindow", side_effect=[77, 77, 55, 55, 55]),
            patch(
                "win32process.GetWindowThreadProcessId", return_value=(1, os.getpid())
            ),
            patch("desktop.focus") as focus,
            patch("whatsapp_desktop.time.sleep"),
        ):
            w.settle()
            focus.assert_called_once_with(55)

    def test_other_app_stops_input(self):
        w = self.wa.Window.__new__(self.wa.Window)
        w.h = 55
        w.host = Mock()
        with (
            patch("desktop.gui.GetForegroundWindow", return_value=77),
            patch("win32process.GetWindowThreadProcessId", return_value=(1, 0)),
            patch("desktop.focus") as focus,
            patch("whatsapp_desktop.time.sleep"),
        ):
            with self.assertRaises(ValueError):
                w.settle()
            focus.assert_not_called()

    def test_transient_com(self):
        from comtypes import COMError

        with (
            patch.object(
                self.wa,
                "Window",
                side_effect=[
                    COMError(-2147220991, "event failed", (None, None, None, 0, None)),
                    Mock(),
                ],
            ) as init,
            patch("whatsapp_desktop.time.sleep"),
        ):
            self.assertIn("linked", self.wa.run(Mock(), "status", "", ""))
            self.assertEqual(init.call_count, 2)

    def test_com_after_send_never_retries(self):
        from comtypes import COMError

        with (
            patch.object(self.wa, "Window") as init,
            patch("whatsapp_desktop.time.sleep"),
            patch("desktop.focus"),
        ):
            w = init.return_value
            w.send.side_effect = COMError(
                -2147220991, "event failed", (None, None, None, 0, None)
            )
            with self.assertRaisesRegex(ValueError, "No automatic resend"):
                self.wa.run(Mock(), "send", "Alex", "hi")
            w.send.assert_called_once()


class PersonalConversationTest(unittest.TestCase):
    def test_disclosure_uses_conversation_only(self):
        from agent import Agent, personal_check_in
        from store import settings
        import tempfile
        from pathlib import Path

        for text in (
            "feeling sad",
            "Hey Siri, I feel sad today",
            "I'm overwhelmed",
            "I need someone to talk to",
            "i am feeling really lonely",
        ):
            self.assertTrue(personal_check_in(text))
        for text in (
            "type feeling sad",
            "send feeling sad to Alex on WhatsApp",
            "system status",
        ):
            self.assertFalse(personal_check_in(text))
        with tempfile.TemporaryDirectory() as tmp, patch("store.HOME", Path(tmp)):
            a = Agent(settings(), lambda *x: None)
            try:
                a.code_active = True
                with (
                    patch.object(a.brain, "plan", side_effect=AssertionError),
                    patch.object(
                        a.brain, "answer", return_value="Want to talk about it?"
                    ) as reply,
                    patch.object(a, "execute", wraps=a.execute) as execute,
                ):
                    self.assertIn("Want to talk", a.run("feeling sad"))
                    self.assertIn("Listen first", reply.call_args.kwargs["guidance"])
                    self.assertEqual(
                        [c.args[0] for c in execute.call_args_list], ["answer"]
                    )
            finally:
                a.close()

    def test_personal_followup(self):
        from agent import Agent

        a = Mock()
        a.context = [("feeling sad", "Want to talk?")]
        a.code_active = False
        a.direct.return_value = None
        a.supervisor.answer.return_value = "Listening"
        self.assertEqual(
            Agent.route(a, "And at that time we argued."), [["answer", "Listening"]]
        )
        a.supervisor.delegate_plan.assert_not_called()
