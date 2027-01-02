"""Local routing and permission tests. No live phone or account required."""

import tempfile
import unittest
from unittest.mock import Mock, patch


class MobileTests(unittest.TestCase):
    def setUp(self):
        import mobile_agent as m

        self.m = m
        self.a = Mock()
        self.phone = {"name": "Pixel", "os": "android", "id": "phone1", "battery": 84}
        self.link = Mock()

    def run_cmd(self, cmd, *responses):
        self.link.call.side_effect = [{"devices": [self.phone]}, *responses]
        return self.m.operate(self.a, self.link, *self.m.request(cmd)[1:])

    def test_status(self):
        self.assertIn("84%", self.run_cmd("Hey Siri, what is my phone battery?"))
        self.link.call.assert_called_once_with("devices")

    def test_private(self):
        for text in (
            "type ring my phone",
            "summarize phone notifications",
            "open WhatsApp",
            "copy to phone",
            "send email to my phone",
        ):
            self.assertIsNone(self.m.request(text))

    def test_device(self):
        self.link.call.return_value = {
            "devices": [self.phone, dict(self.phone, id="two")]
        }
        with self.assertRaises(ValueError):
            self.m.operate(self.a, self.link, "ring", "ring")
        self.link.call.assert_called_once()

    def test_apps(self):
        self.run_cmd(
            "open Maps on my phone",
            {"items": [{"id": "maps", "name": "Maps"}]},
            {"opened": "maps"},
        )
        self.link.call.assert_called_with("phone_apps", device="phone1", open="maps")

    def test_copy(self):
        self.run_cmd("copy to phone Hello!", {"done": True})
        self.a.approve.assert_called_once()
        self.link.call.assert_called_with(
            "clipboard_write", device="phone1", text="Hello!"
        )

    def test_switch(self):
        self.assertIn(
            "accepted", self.run_cmd("turn off my phone flashlight", {"told": "Pixel"})
        )
        self.link.call.assert_called_with(
            "phone_control", device="phone1", what="torch", on=False
        )

    def test_no_repeat(self):
        with self.assertRaises(ValueError):
            self.run_cmd("ring my phone", ValueError("Denied"))
        self.assertEqual(self.link.call.call_count, 2)

    def test_no_server(self):
        with (
            tempfile.TemporaryDirectory() as root,
            patch.dict("os.environ", APPDATA=root),
        ):
            with self.assertRaises(ValueError):
                self.m.discovery()

    def test_join(self):
        self.link.call.return_value = {"code": "0012"}
        self.assertIn("0012", self.m.operate(self.a, self.link, "connect", ""))

    def test_iphone(self):
        self.link.call.return_value = {"devices": [dict(self.phone, os="ios")]}
        self.assertIn("unverified", self.m.operate(self.a, self.link, "ring", "ring"))
        self.link.call.assert_called_once()
