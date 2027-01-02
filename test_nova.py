import os
import tempfile
import threading
import time
import unittest
import wave
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import Mock, patch

box = tempfile.TemporaryDirectory()
os.environ["NOVA_HOME"] = box.name
from datetime import UTC

from agent import Agent
from store import HOME, Store, safe, settings


class Test(unittest.TestCase):
    def setUp(self):
        assert HOME.resolve() == Path(box.name).resolve(), (
            "Use a separate Python process for tests"
        )
        self.events = []
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(__import__("shutil").rmtree, self.root)
        c = settings()
        c.update(roots=[str(self.root)])
        self.a = Agent(c, lambda *x: self.events.append(x), lambda _: True)
        self.addCleanup(self.a.close)
        self.a.store.db.executescript(
            "delete from agent_checks;delete from trials;delete from memory;delete from docs;delete from files;"
        )

    def test_project_requests(self):
        import app_builder

        for text in ("Hey Siri, build the calculator with GUI", "create a timer app",
                     "make a dashboard", "/build a tally counter"):
            self.assertEqual(self.a.plan(text)[0][0], "build_app")
        for text in ("create a calculator using Python", "show calculator code",
                     "make a calculator diagram", "type build a calculator",
                     "open calculator", "create a folder named app"):
            self.assertIsNone(app_builder.request(text))
        with patch("app_builder.build", return_value="Project ready") as build:
            self.assertIn("Project ready", self.a.run("build a timer app"))
            self.a.c["disabled"] = ["build_app"]
            self.assertIsNone(self.a.run("build a timer app"))
            self.a.c["disabled"] = []
            with patch.object(self.a,"plan",return_value=[["build_app","unrequested"]]):
                self.assertIsNone(self.a.run("hello"))
            build.assert_called_once()

    def test_project_repair(self):
        import json
        import app_builder

        draft = dict(html='<button id="x">0</button>', css="button{color:red}",
                     javascript="let x = 1;", tests=[["click","#x"],["expect","#x","1"]])
        with (patch("app_builder.HOME", self.root),
              patch("app_builder.edge"),
              patch("app_builder.os.startfile"),
              patch("app_builder.subprocess.Popen") as launch,
              patch.object(self.a.brain, "ask", return_value=json.dumps(draft)) as model,
              patch("app_builder.run_checked", side_effect=[ValueError("bad output"),None,None])):
            result=self.a.run("build a counter app")
            self.assertIn("attempt 2", result)
            self.assertIn("bad output", model.call_args.args[1])
            self.assertEqual(len(list((self.root/"Projects").glob("*.zip"))),1)
            model.return_value = "incomplete"
            self.assertIn("Nothing launched", self.a.run("build a counter app"))
            self.assertEqual(len(list((self.root/"Projects").glob("*.zip"))),1)
            launch.assert_not_called()

    def test_streamed_reply(self):
        import json

        def frames():
            for part in [
                "The answer is appro",
                "ximately 3.",
                "14. ",
                "Keep this password ",
                "hidden",
            ]:
                yield "data: " + json.dumps({"choices": [{"delta": {"content": part}}]})
                if part == "ximately 3.":
                    self.assertEqual(
                        self.events, [("ANSWER_CHUNK", "The answer is approximately")]
                    )
            yield "data: [DONE]"

        reply = self.a.brain._read_answer(frames())
        self.assertEqual(" ".join(v for _, v in self.events), safe(reply))
        with self.assertRaises(ValueError):
            self.a.brain._read_answer([])

    def test_speech_queue_interrupt(self):
        import queue
        from voice import Voice

        v = Voice(self.a.c, Mock())
        chunks = queue.Queue()
        chunks.put("first")
        chunks.put("second")
        chunks.put(None)
        it = v.phrases(chunks)
        self.assertEqual(next(it), "first")
        v.interrupt.set()
        self.assertEqual(list(it), [])
        v.interrupt.clear()
        self.assertEqual(list(v.phrases("normal")), ["normal"])

    def test_local_time(self):
        from datetime import datetime

        self.a.ask = Mock(return_value=False)
        with (
            patch("agent.datetime") as clock,
            patch.object(self.a.brain, "plan") as model,
        ):
            for text, hour, expected in [
                ("What is the time?", 8, "8:05 AM"),
                ("Hey Siri, what time is it?", 0, "12:05 AM"),
                ("What\u2019s the current time right now?", 12, "12:05 PM"),
                ("Can you tell me the time, please?", 23, "11:05 PM"),
            ]:
                clock.now.return_value = datetime(2026, 12, 30, hour, 5)
                self.assertEqual(self.a.run(text), f"It's {expected}.")
            model.assert_not_called()
            self.a.ask.assert_not_called()
        for text in (
            "What time is it in London?",
            "What time is my meeting?",
            "type what is the time?",
        ):
            self.assertNotEqual(self.a.direct(text), ["local_time"])

    def test_live_calendar_answers(self):
        from datetime import datetime

        with (
            patch.object(self.a.brain, "plan", side_effect=AssertionError),
            patch("live_info.datetime") as dt,
        ):
            dt.now.return_value = datetime(2026, 12, 31, 23, 59)
            for q in (
                "What day is today?",
                "What day is it?",
                "Which day of the week is it today?",
                "What's today's date?",
                "Hey Siri, what is the day and date today?",
                "What is the date?",
            ):
                self.assertEqual(
                    self.a.run(q), "Today is Thursday, December 31, 2026.", q
                )
            self.assertEqual(
                self.a.run("What day will it be tomorrow?"),
                "Tomorrow is Friday, January 1, 2027.",
            )
            dt.now.return_value = datetime(2027, 1, 1, 0, 0)
            self.assertIn("Friday, January 1, 2027", self.a.run("date"))
            self.assertIn("12:00 AM", self.a.run("What is the date and time?"))

    def test_rain_followup(self):
        from datetime import datetime

        import live_info

        self.a.c.update(
            city="Campus",
            weather_places={
                "campus": {"name": "Campus", "latitude": 13, "longitude": 80}
            },
        )
        for text in (
            "does rain possible here",
            "Hey Siri, is rain possible here?",
            "What are the chances of rain today?",
            "Is it going to rain near me?",
        ):
            self.assertEqual(self.a.plan(text), [["weather", "Campus", "rain today"]])
        self.assertEqual(
            self.a.plan("Is it raining here right now?"),
            [["weather", "Campus", "rain now"]],
        )
        self.assertEqual(
            self.a.plan("Will it rain in London tomorrow?"),
            [["weather", "london", "rain tomorrow"]],
        )
        now = datetime(2026, 12, 30, 9, 5, tzinfo=UTC)
        data = {
            "utc_offset_seconds": 0,
            "current": {"time": "2026-12-30T09:00", "rain": 0, "showers": 0},
            "hourly": {
                "time": [
                    "2026-12-30T08:00",
                    "2026-12-30T10:00",
                    "2026-12-30T11:00",
                    "2026-12-31T01:00",
                ],
                "precipitation_probability": [99, 64, 82, 95],
                "rain": [2, 0.1, 0, 0.2],
                "showers": [0, 0, 0, 0],
            },
        }
        with (
            patch.object(self.a.brain, "plan", side_effect=AssertionError),
            patch.object(live_info, "datetime", wraps=datetime) as dt,
            patch("integrations.get", return_value=data) as get,
        ):
            dt.now.return_value = now
            answer = self.a.run("does rain possible here")
            self.assertIn("82%", answer)
            self.assertIn("10:00 to 11:00", answer)
            why = self.a.run("why?")
            self.assertIn("Open-Meteo", why)
            self.assertIn("0.1 mm", why)
            self.assertIn("82%", why)
            self.assertIn("10:00 to 11:00", self.a.run("when exactly?"))
            self.assertIn("0.1 mm", self.a.run("how much rain?"))
            get.assert_called_once()
            self.assertIn("No rain reported", self.a.run("is it raining here?"))
            self.a.run("What is the time?")
            self.assertIsNone(self.a.rain_reason)
            data["hourly"]["precipitation_probability"] = [None] * 4
            self.assertIn("unverified", self.a.run("does rain possible here"))
            self.assertIn("unverified", self.a.run("why"))

    def test_context_chain(self):
        self.a.c["city"] = "Campus"
        weather = Mock(return_value="Forecast")
        self.a.ask = Mock(return_value=False)
        with (
            patch.dict(
                self.a.tools,
                {
                    "weather": weather,
                    "google_schedule": Mock(return_value="Private event"),
                },
            ),
            patch.object(self.a.brain, "plan", side_effect=AssertionError),
        ):
            for text, city, period in [
                ("Will it rain in London?", "london", "rain today"),
                ("Hey Siri, what about tomorrow?", "london", "rain tomorrow"),
                ("And in Chennai?", "chennai", "rain tomorrow"),
                ("Is there any chance of rain there?", "chennai", "rain tomorrow"),
                ("What about the temperature?", "chennai", "tomorrow"),
                ("And the humidity?", "chennai", "tomorrow"),
                ("What about the day after tomorrow?", "chennai", "day after tomorrow"),
                ("Here today?", "Campus", "today"),
                ("How about now?", "Campus", "current"),
            ]:
                self.assertEqual(self.a.run(text), "Forecast", text)
                weather.assert_called_with(city, period)
            self.assertIn("How about now?", self.a.run("what did I just ask?"))
            self.assertEqual(
                self.a.run("what about my calendar tomorrow?"), "Private event"
            )
            self.assertEqual(self.a.run("and today?"), "Private event")
            self.a.tools["google_schedule"].assert_called_with("today")
            self.assertNotIn("Private event", str(self.a.context))
            self.a.run("What day is it?")
            self.assertIn("Tomorrow", self.a.run("What about tomorrow?"))
            self.a.run("clear context")
            self.assertFalse(self.a.context)
            self.assertIsNone(self.a.topic)
            self.assertEqual(self.a.previous, "")
            self.a.run("weather in London")
            self.a.context_at -= 301
            self.assertIn("Tomorrow", self.a.run("tomorrow"))
            self.a.ask.assert_not_called()

    def test_live_weather(self):
        from datetime import datetime, timedelta

        import httpx

        self.a.c.update(
            city="Campus",
            weather_places={
                "campus": {"name": "Campus", "latitude": 13, "longitude": 80}
            },
        )
        now = datetime.now(UTC)
        data = {
            "utc_offset_seconds": 0,
            "current": {
                "time": now.replace(tzinfo=None).isoformat(),
                "weather_code": 1,
                "temperature_2m": 25,
                "wind_speed_10m": 10,
            },
            "hourly": {
                "time": [
                    (now.date() + timedelta(days=1)).isoformat() + "T10:00",
                    (now.date() + timedelta(days=1)).isoformat() + "T11:00",
                ],
                "precipitation_probability": [30, 70],
                "rain": [0, 0.3],
                "showers": [0, 0],
            },
            "daily": {
                "time": [
                    now.date().isoformat(),
                    (now.date() + timedelta(days=1)).isoformat(),
                ],
                "weather_code": [1, 61],
                "temperature_2m_min": [20, 22],
                "temperature_2m_max": [30, 32],
                "precipitation_probability_max": [10, 70],
            },
        }
        self.a.ask = Mock(return_value=False)
        with (
            patch.object(self.a.brain, "plan", side_effect=AssertionError),
            patch("integrations.get", return_value=data) as get,
        ):
            for q in (
                "Hey Siri, how's the weather today?",
                "What's the weather like outside?",
                "What's the temperature right now?",
                "Weather near me",
            ):
                self.assertIn("25\u00b0C", self.a.run(q), q)
            self.assertEqual(get.call_count, 4)
            self.assertEqual(
                self.a.plan("What's the weather in London today?"),
                [["weather", "london", "current"]],
            )
            self.assertIn("70%", self.a.run("Will it rain tomorrow?"))
            self.assertIn(
                "22 to 32", self.a.run("What will the weather be like tomorrow?")
            )
            data["current"]["time"] = "2000-01-01T00:00"
            self.assertIn("unverified", self.a.run("weather"))
            self.assertEqual(self.events[-1][0], "REVIEW")
            get.side_effect = httpx.ConnectError("offline")
            self.assertIn("unverified", self.a.run("weather"))
            self.a.ask.assert_not_called()

    def test_shutdown(self):
        import desktop

        for text in [
            "shutdown the laptop",
            "Hey Siri, shut down my PC.",
            "turn off the computer",
            "shut my laptop down",
        ]:
            self.assertEqual(self.a.plan(text), [["shutdown_pc"]])
        with patch.object(
            desktop.subprocess, "run", return_value=Mock(returncode=0)
        ) as run:
            self.a.ask = Mock(return_value=False)
            self.a.run("shutdown the laptop")
            self.a.ask.assert_called_once()
            run.assert_not_called()
            self.a.ask = Mock(return_value=True)
            self.a.run("shutdown the laptop")
            self.a.ask.assert_called_once()
            self.assertEqual(run.call_count, 1)
            self.assertEqual(run.call_args.args[0][1:], ["/s", "/t", "0"])
            self.a.run("status then shutdown the laptop")
            self.a.run("/shutdown_pc")
            with patch.object(self.a.brain, "plan", return_value=[["shutdown_pc"]]):
                self.a.run("tell me a story")
            self.assertEqual(run.call_count, 1)

    def test_weather_dictation(self):
        import composer

        for t in [
            "Hey Siri, type weather in the ChatGPT text box",
            "Type weather in ChatGPT text box.",
            "Type weather in the Chat G P T textbox.",
        ]:
            self.assertEqual(
                self.a.plan(t), [["input_control", "type", "weather", "chatgpt_prompt"]]
            )
        row = (100, 200, 180, 222)
        self.assertTrue(composer.verified([("weather", row)], "weather"))
        self.assertFalse(
            composer.verified([("weather in ChatGPT text box", row)], "weather")
        )
        with (
            patch.object(
                composer,
                "observe",
                return_value=(None, None, [("existing draft", row)]),
            ),
            patch("inputs.key_text") as send,
        ):
            with self.assertRaises(ValueError):
                composer.type_empty(self.a, 1, "weather", Mock())
            send.assert_not_called()

    def test_chatgpt_target(self):
        import inputs

        self.assertEqual(
            self.a.plan("Type weather in chatability text box"),
            [["input_control", "type", "weather", "confirm_chatgpt_prompt"]],
        )
        self.assertEqual(
            self.a.plan("Type My Weather into the ChatGPT text box."),
            [["input_control", "type", "My Weather", "chatgpt_prompt"]],
        )
        with patch("pywinauto.Desktop") as desktop:
            doc = Mock()
            doc.iface_value.CurrentValue = "https://chatgpt.com.example.org/"
            desktop.return_value.window.return_value.descendants.return_value = [doc]
            with self.assertRaises(ValueError):
                inputs.chatgpt_editor(1)
            doc.iface_value.CurrentValue = "https://chatgpt.com/c/test"
            editor = Mock()
            editor.element_info.automation_id = "prompt-textarea"
            doc.descendants.return_value = [editor]
            self.assertIs(inputs.chatgpt_editor(1), editor)
            doc.descendants.return_value = [editor, editor]
            with self.assertRaises(ValueError):
                inputs.chatgpt_editor(1)

    def test_reuse_windows(self):
        import installed_apps as apps
        from browser_windows import Window

        one = Window(111, 321, 1, "Notepad", "file A", "notepad")
        two = Window(222, 432, 1, "Notepad", "file B", "notepad")
        tab = Window(333, 456, 1, "Chrome", "Notepad - Chrome", "chrome")
        item = Mock()
        with (
            patch.object(
                apps,
                "enumerate_apps",
                return_value={"id": (apps.App("Notepad", "id"), item)},
            ),
            patch.object(apps, "scan", return_value=[tab, one, two]),
            patch.object(
                apps.win32process, "GetWindowThreadProcessId", return_value=(1, 321)
            ),
            patch.object(apps.win32gui, "IsWindowVisible", return_value=True),
            patch.object(apps.win32gui, "IsIconic", side_effect=[True, False, True]),
            patch.object(apps.win32gui, "GetForegroundWindow", return_value=111),
            patch.object(apps.desktop, "focus") as focus,
        ):
            self.assertIn("in front", self.a.run("open notepad"))
            focus.assert_called_once_with(111)
            focus.side_effect = ValueError("Windows denied focus")
            self.assertIn("unverified", self.a.run("open notepad"))
            item.InvokeVerb.assert_not_called()
        self.assertEqual(
            self.a.plan("open file explorer"), [["open_app", "file explorer"]]
        )

    def test_installed_apps(self):
        import installed_apps as apps
        from browser_windows import Window

        entries = [
            "Clock",
            "Notepad++",
            "Character Map",
            "Python 3.11",
            "Python 3.12",
            "Uninstall Demo",
        ]
        cache = {n: (apps.App(n, n), Mock()) for n in entries}
        self.a.ask = Mock(return_value=False)
        with (
            patch.object(apps, "enumerate_apps", return_value=cache),
            patch.object(
                apps,
                "scan",
                side_effect=[[], [Window(5, 2, 1, "Clock", "Clock")]] + [[]] * 160,
            ),
            patch.object(apps.win32gui, "GetForegroundWindow", return_value=5),
            patch.object(apps.win32gui, "IsIconic", return_value=False),
            patch.object(apps.time, "sleep"),
        ):
            self.assertIn("Opened Clock", self.a.run("Hey Siri, open Clock."))
            cache["Clock"][1].InvokeVerb.assert_called_once_with("open")
            self.a.run("launch notepad plus plus")
            cache["Notepad++"][1].InvokeVerb.assert_called_once_with("open")
            with patch("gx_tabs.windows", return_value=[]):
                self.assertIn("Which app", self.a.run("open python"))
            self.assertEqual(len(self.a.launcher.pending), 2)
            cache["Python 3.11"][1].InvokeVerb.assert_not_called()
            self.a.run("second one")
            cache["Python 3.12"][1].InvokeVerb.assert_called_once_with("open")
            self.a.ask.assert_not_called()
            self.a.run("open uninstall demo")
            self.a.ask.assert_called_once()
            cache["Uninstall Demo"][1].InvokeVerb.assert_not_called()
            with patch("gx_tabs.windows", return_value=[]):
                self.assertIn("couldn't find", self.a.run("open nonexistentxyz"))
            self.a.c["disabled"] = ["open_app"]
            self.a.run("start Character Map")
            cache["Character Map"][1].InvokeVerb.assert_not_called()

    def test_close_named_app(self):
        import browser_windows as b

        wa = b.Window(1, 10, 1, "WhatsApp", "Chat", "WhatsApp.Root")
        gx = b.Window(2, 11, 1, "Opera GX", "WhatsApp - Opera", "opera")
        one = b.Window(3, 12, 1, "Acme Studio", "Document 1", "studio")
        two = b.Window(4, 12, 1, "Acme Studio", "Document 2", "studio")
        self.a.ask = Mock(return_value=False)
        with (
            patch.object(b, "scan", return_value=[wa, gx, one, two]) as scan,
            patch.object(b.gui, "PostMessage") as send,
            patch.object(b.gui, "IsWindow", return_value=False),
        ):
            for text in (
                "close WhatsApp",
                "Hey Siri, close Whats App.",
                "close the WhatsApp desktop app",
                "close what's app",
            ):
                self.assertEqual(self.a.plan(text), [["window", "close", "WhatsApp"]])
            self.a.run("close whatsapp")
            send.assert_called_once_with(1, b.win32con.WM_CLOSE, 0, 0)
            send.reset_mock()
            self.a.run("close the browser")
            send.assert_called_once_with(2, b.win32con.WM_CLOSE, 0, 0)
            send.reset_mock()
            self.assertIn("Which Acme Studio", self.a.run("Close Acme Studio"))
            self.assertIn("Which Acme Studio", self.a.run("number three"))
            send.assert_not_called()
            self.a.run("second")
            send.assert_called_once_with(4, b.win32con.WM_CLOSE, 0, 0)
            send.reset_mock()
            self.assertIn("Which Acme Studio", self.a.run("close studio"))
            scan.return_value = [gx, one]
            self.assertIn("changed", self.a.run("two"))
            self.assertIn("couldn't find", self.a.run("close WhatsApp"))
            self.assertIsNone(b.request("close tab"))
            self.assertIsNone(b.request("shut down my laptop"))
            self.a.c["disabled"] = ["window"]
            self.a.run("close studio")
            send.assert_not_called()
            self.a.ask.assert_not_called()

    def test_browser_close(self):
        import browser_windows as b

        a = b.Window(100, 10, 1, "Opera GX", "First")
        c = b.Window(200, 20, 2, "Chrome", "Second")
        self.a.ask = Mock(return_value=False)
        with (
            patch.object(b, "scan", return_value=[]) as scan,
            patch.object(b.gui, "PostMessage") as send,
            patch.object(b.gui, "IsWindow", return_value=False),
        ):
            self.assertIn("couldn't find", self.a.run("close the browser"))
            send.assert_not_called()
            scan.return_value = [a, c]
            self.assertIn("Which browser", self.a.run("Hey Siri, close the browser."))
            send.assert_not_called()
            scan.return_value = [c, a]
            self.assertIn("Closed the Opera GX", self.a.run("the first one"))
            send.assert_called_once_with(a.hwnd, b.win32con.WM_CLOSE, 0, 0)
            send.reset_mock()
            self.a.run("close my browser")
            self.a.run("Chrome.")
            send.assert_called_once_with(c.hwnd, b.win32con.WM_CLOSE, 0, 0)
            send.reset_mock()
            self.a.run("close browser")
            scan.return_value = [a]
            self.assertIn("changed", self.a.run("number one"))
            send.assert_not_called()
            self.assertIn("Closed", self.a.run("close the browser"))
            self.a.ask.assert_not_called()
            send.reset_mock()
            self.a.c["confirm"] = ["window"]
            self.a.run("close the browser")
            self.a.ask.assert_called_once()
            send.assert_not_called()

    def test_close_opera(self):
        import desktop
        import gx

        for command in (
            "Close to Opera GX browser.",
            "close the Opera G X",
            "close opera gx",
        ):
            self.assertEqual(self.a.plan(command), [["window", "close", "Opera GX"]])
        with (
            patch.object(
                desktop, "windows", return_value={11: "video", 12: "Opera GX - search"}
            ),
            patch.object(gx, "matches", side_effect=lambda h: h == 11),
            patch.object(desktop.gui, "PostMessage") as send,
            patch.object(desktop.gui, "IsWindow", return_value=False),
        ):
            self.assertEqual(desktop.window("close", "Opera GX"), "close verified")
            send.assert_called_once_with(11, desktop.wc.WM_CLOSE, 0, 0)
            with patch.object(gx, "matches", return_value=True):
                self.assertIn("Multiple", desktop.window("close", "Opera GX"))
                self.assertEqual(send.call_count, 1)

    def test_whatsapp(self):
        for command in (
            "Open the WhatsApp.",
            "open what's app",
            "please open WhatsApp desktop",
            "Open WhatsApp",
        ):
            self.assertEqual(self.a.direct(command), ["open_app", "whatsapp"])
        self.assertEqual(
            self.a.direct("Open WhatsApp Web"),
            ["open_site", "https://web.whatsapp.com/"],
        )
        for command in ("what's up", "Open WhatsApp and send a message"):
            self.assertNotEqual(self.a.direct(command), ["open_app", "whatsapp"])
        launch = Mock(return_value="WhatsApp is open.")
        with patch.dict(self.a.tools, {"open_app": launch}):
            self.assertIn("WhatsApp is open", self.a.run("Open the WhatsApp"))
            launch.assert_called_once_with("whatsapp")

    def test_single_session(self):
        import uuid

        import startup

        with patch.object(startup, "INSTANCE", "NOVA.test." + uuid.uuid4().hex):
            first, second = startup.Session(), startup.Session()
            self.assertFalse(first.duplicate)
            self.assertTrue(second.duplicate)
            self.assertFalse(first.requested())
            second.request_show()
            self.assertTrue(first.requested())
            self.assertFalse(first.requested())

    def test_global_input(self):
        import inputs

        self.assertEqual(
            self.a.plan("In Notepad, type Hello!"),
            [["input_control", "type", "Hello!", "notepad"]],
        )
        self.assertEqual(
            self.a.plan("In Calculator click Seven"),
            [["input_control", "left", "seven", "calculator"]],
        )
        self.assertEqual(
            self.a.plan("In File Explorer press Control Shift N"),
            [["input_control", "key", "ctrl+shift+n", "file explorer"]],
        )
        with (
            patch("inputs.gui.GetForegroundWindow", return_value=19),
            patch(
                "inputs.external", side_effect=lambda h: (22, 123) if h == 22 else None
            ),
            patch("inputs.gui.IsIconic", return_value=False),
            patch("inputs.gx.handle") as gx,
        ):
            self.assertEqual(inputs.target("current", "ctrl+t", (22, 123)), 22)
            with self.assertRaises(ValueError):
                inputs.target("current", "ctrl+t", (22, 999))
            gx.assert_not_called()

    def test_pointer_target(self):
        import inputs

        with (
            patch("inputs.gui.WindowFromPoint", return_value=15),
            patch("inputs.gui.GetAncestor", return_value=17),
            patch("inputs.external", return_value=(17, 555)),
        ):
            self.assertEqual(inputs.point_target((400, 200)), 17)

    def test_ordinary_input(self):
        from input_policy import reason

        for key in (
            "ctrl+a",
            "ctrl+c",
            "ctrl+l",
            "tab",
            "esc",
            "left",
            "win+e",
            "ctrl+tab",
        ):
            self.assertFalse(reason("key", key), key)
        self.assertFalse(reason("type", "Hello world!", editable=True))
        self.assertFalse(reason("left", "", role="Edit", label="Query"))
        self.assertFalse(reason("left", "", role="Button", label="Search"))
        self.assertFalse(reason("key", "enter", exe="notepad.exe", editable=True))
        self.assertFalse(reason("right", ""))

    def test_risky_input(self):
        from input_policy import reason

        for key in ("ctrl+s", "delete", "enter", "ctrl+w", "alt+f4", "ctrl+v"):
            self.assertTrue(reason("key", key, exe="opera.exe"), key)
        for label in (
            "Send",
            "Delete file",
            "Buy now",
            "Search and replace",
            "Install",
            "Allow access",
            "Share",
            "Unknown action",
            "",
        ):
            self.assertTrue(reason("left", "", role="Button", label=label), label)
        self.assertTrue(
            reason("type", "example", editable=True, label="Verification code")
        )
        self.assertTrue(reason("drag", "400,500"))

    def test_multi_input(self):
        flags = []
        with patch(
            "inputs.operate",
            side_effect=lambda a, *args: flags.append(a.explicit_input) or "ok",
        ):
            self.assertTrue(self.a.run("select all then copy"))
            with patch.object(
                self.a.brain, "plan", return_value=[["input_control", "key", "ctrl+a"]]
            ):
                self.a.run("do something with my keyboard")
            self.assertEqual(flags, [True, True, False])
            self.assertFalse(self.a.explicit_input)

    def test_close_arbitrary_site(self):
        import close_tabs as tabs

        self.assertEqual(tabs.request("close the Stack Overflow tab"), "stackoverflow")
        self.assertEqual(tabs.request("close example dot org"), "example.org")
        self.assertEqual(
            tabs.request("close https://www.example.org/path"), "example.org"
        )
        self.assertTrue(tabs.belongs("en.wikipedia.org", "wikipedia"))
        self.assertTrue(tabs.belongs("en.wikipedia.org", "wikipedia.org"))
        self.assertTrue(tabs.belongs("shop.example.co.uk", "example"))
        self.assertFalse(tabs.belongs("wikipedia.org.example.com", "wikipedia"))
        self.assertFalse(tabs.belongs("fakewikipedia.org", "wikipedia"))
        self.assertFalse(tabs.belongs("example.co.uk", "co.uk"))
        for text in (
            "close WhatsApp",
            "close the browser",
            "close all tabs",
            "close current tab",
            "close Notepad",
            "close this window",
        ):
            self.assertIsNone(tabs.request(text, fallback=True))
        options = [
            tabs.Tab(1, "en.wikipedia.org", "cats", 0, "wikipedia"),
            tabs.Tab(1, "de.wikipedia.org", "dogs", 1, "wikipedia"),
        ]
        with (
            patch("browser_windows.scan", return_value=[]),
            patch.object(tabs, "collect", return_value=options) as scan,
            patch.object(tabs, "close", return_value="Closed") as close,
        ):
            self.assertIn("Which wikipedia", self.a.run("Hey Siri, close Wikipedia"))
            scan.assert_called_once_with(self.a, "wikipedia")
            close.assert_not_called()
            self.a.run("the second one")
            close.assert_called_once_with(self.a, options[1], options)
            scan.reset_mock()
            with (
                patch.object(self.a.window_close, "resolve", return_value=[options[0]]),
                patch.object(self.a.window_close, "run", return_value="App closed"),
            ):
                self.assertEqual(self.a.run("close Wikipedia"), "App closed")
                scan.assert_not_called()

    def test_close_site_tab(self):
        import close_tabs as tabs

        self.assertEqual(
            tabs.request("Hey Siri, close the YouTube tab in Opera GX."), "youtube.com"
        )
        self.assertEqual(tabs.request("close github.com"), "github.com")
        self.assertEqual(tabs.request("close the ChatGPT tab"), "chatgpt.com")
        self.assertIsNone(tabs.request("close ChatGPT"))
        self.assertIsNone(tabs.request("close the browser"))
        self.assertIsNone(tabs.request("close tab"))
        first = tabs.Tab(1, "youtube.com", "one", 0)
        second = tabs.Tab(1, "youtube.com", "two", 1)
        with (
            patch.object(tabs, "collect", return_value=[first, second]) as scan,
            patch.object(tabs, "close", return_value="Closed") as close,
            patch.object(self.a.window_close, "run") as window,
        ):
            self.assertIn("Which", self.a.run("Close YouTube"))
            close.assert_not_called()
            self.assertIn("Which", self.a.run("Number three"))
            close.assert_not_called()
            self.a.run("the second one")
            close.assert_called_once_with(self.a, second, [first, second])
            close.reset_mock()
            scan.return_value = [first]
            self.a.run("Close YouTube")
            close.assert_called_once_with(self.a, first, [first])
            close.reset_mock()
            scan.return_value = []
            self.assertIn("No open", self.a.run("Close YouTube"))
            window.assert_not_called()
            close.assert_not_called()

    def test_open_websites(self):
        import gx_tabs

        self.a.ask = Mock(return_value=False)
        with (
            patch("gx_tabs.windows", return_value=[7]),
            patch("gx_tabs.search", return_value=True) as search,
            patch("gx.subprocess") as launch,
            patch("installed_apps.enumerate_apps", return_value={}),
            patch("installed_apps.scan", return_value=[]),
        ):
            for text, host in [
                ("Hey Siri, open Wikipedia", "wikipedia.org"),
                ("open the Wikipedia tab in Opera GX", "wikipedia.org"),
                ("open stack overflow", "stackoverflow.com"),
                ("open example dot org", "example.org"),
                ("open example.org in Opera GX", "example.org"),
                ("open the Bandcamp website", "bandcamp"),
                ("open Bandcamp", "bandcamp"),
            ]:
                self.assertIn("existing", self.a.run(text), text)
                search.assert_called_with(self.a, 7, host)
            self.a.ask.assert_not_called()
            launch.Popen.assert_not_called()
            search.return_value = False
            self.assertIn("full domain", self.a.run("open Bandcamp"))
            launch.Popen.assert_not_called()
            with (
                patch("gx.matches", return_value=True),
                patch("gx.win32gui.GetWindowText", return_value="Wikipedia"),
            ):
                self.a.run("open Wikipedia")
                self.assertEqual(
                    launch.Popen.call_args.args[0][-1], "https://wikipedia.org"
                )
        line = ("en.wikipedia.org \u2022 3 secs ago", (83, 122, 162, 135))
        self.assertIsNotNone(gx_tabs.result([line], "wikipedia.org", 518))
        self.assertIsNone(gx_tabs.result([line], "de.wikipedia.org", 518))
        self.assertIsNone(gx_tabs.result([line], "wiki", 518))

    def test_gx_tab_reuse(self):
        import gx_tabs

        self.assertEqual(gx_tabs.site("https://www.youtube.com/"), "youtube.com")
        self.assertIsNone(gx_tabs.site("https://www.youtube.com/watch?v=abc"))
        self.assertIsNone(gx_tabs.site("https://example.org/?q=new"))
        title = ("youtube.com", (83, 102, 160, 118))
        host = ("youtube.com", (83, 122, 162, 135))
        stamp = ("\u2022 4 secs ago", (174, 127, 240, 140))
        self.assertEqual(
            gx_tabs.result([title, host, stamp], "youtube.com", 518), (122, 128)
        )
        self.assertIsNone(
            gx_tabs.result(
                [title, ("youtube.com.invalid \u2022 3 secs ago", host[1])],
                "youtube.com",
                518,
            )
        )
        closed = [("recently closed", (25, 90, 120, 108)), host, stamp]
        self.assertIsNone(gx_tabs.result(closed, "youtube.com", 518))
        self.assertTrue(
            gx_tabs.result(
                closed
                + [
                    ("open tabs", (25, 165, 85, 180)),
                    ("youtube.com \u2022 5 secs ago", (83, 205, 162, 222)),
                ],
                "youtube.com",
                518,
            )
        )
        with (
            patch.object(gx_tabs, "windows", return_value=[4, 7]),
            patch.object(gx_tabs, "search", side_effect=[False, True]) as search,
            patch("gx.subprocess") as launch,
        ):
            self.assertIn("existing", self.a.run("Hey Siri, open YouTube in Opera GX."))
            self.assertEqual(search.call_count, 2)
            launch.Popen.assert_not_called()

    def test_gx_commands(self):
        self.assertEqual(self.a.plan("open opera gx"), [["opera"]])
        self.assertEqual(
            self.a.plan("in opera gx press control plus t"),
            [["input_control", "key", "ctrl+t", "gx"]],
        )
        self.assertEqual(
            self.a.plan("type Hi, then open youtube!"),
            [["input_control", "type", "Hi, then open youtube!", "current"]],
        )
        self.assertEqual(
            self.a.plan("right click here"), [["input_control", "right", "", "current"]]
        )
        self.assertEqual(
            self.a.plan("move my mouse left 50"),
            [["input_control", "relative", "left,50", "current"]],
        )
        self.assertEqual(
            self.a.plan("press the enter key"),
            [["input_control", "key", "enter", "current"]],
        )
        self.assertEqual(self.a.plan("click the skip ad button"), [["skip_ad"]])

    def test_focus_loss(self):
        import inputs

        with (
            patch("inputs.gui.GetForegroundWindow", return_value=99),
            patch("inputs.ctypes.windll.user32.SendInput") as send,
        ):
            with self.assertRaises(ValueError):
                inputs.key_text(self.a, 1, "abc")
            send.assert_not_called()

    def test_blocked_input(self):
        self.a.c["disabled"] = ["desktop"]
        with patch("inputs.operate") as op:
            self.a.run("click here")
            op.assert_not_called()

    def test_approval_move(self):
        self.a.ask = lambda _: False
        self.a.c["confirm"] = ["input_control"]
        with patch("inputs.win32api.SetCursorPos") as move:
            self.a.run("move cursor to 100 100")
            move.assert_not_called()
        self.assertEqual(self.events[-1][0], "CANCELLED")

    def test_google_link(self):
        import json

        from google.oauth2.credentials import Credentials

        import google_link

        path = self.root / "client.json"
        path.write_text(
            json.dumps(
                {
                    "installed": {
                        "client_id": "example.apps.googleusercontent.com",
                        "client_secret": "fake-secret",
                        "auth_uri": "https://example.invalid",
                        "token_uri": "https://example.invalid",
                    }
                }
            )
        )
        creds = Credentials(
            "test-access",
            refresh_token="test-refresh",
            token_uri="https://oauth2.googleapis.com/token",
            client_id="example.apps.googleusercontent.com",
            client_secret="fake-secret",
            scopes=google_link.SCOPES,
        )
        with (
            patch.object(google_link, "FILE", self.root / "test.dpapi"),
            patch(
                "google_auth_oauthlib.flow.InstalledAppFlow.from_client_config"
            ) as create,
            patch("integrations.get") as verify,
        ):
            create.return_value.run_local_server.return_value = creds
            google_link.connect(path)
            self.assertEqual(
                create.call_args.args[0]["installed"]["token_uri"],
                "https://oauth2.googleapis.com/token",
            )
            data = google_link.FILE.read_bytes()
            self.assertNotIn(b"test-refresh", data)
            self.assertNotIn(b"fake-secret", data)
            with patch.object(
                Credentials,
                "refresh",
                lambda self, request: setattr(self, "token", "renewed"),
            ):
                self.assertIn(google_link.token(), ("test-access", "renewed"))
            verify.side_effect = ValueError("Not connected")
            before = google_link.FILE.read_bytes()
            with self.assertRaises(ValueError):
                google_link.connect(path)
            self.assertEqual(before, google_link.FILE.read_bytes())
            google_link.disconnect()
            self.assertIsNone(google_link.token())

    def test_calendar_commands(self):
        import calendar_change as cal
        from datetime import date, time, timedelta
        tomorrow = date.today() + timedelta(days=1)
        event = {"summary": "Study time", "id": "test", "etag": "v1",
                 "organizer": {"self": True}, **cal.span(tomorrow, time(15), 30)}
        with patch("google_link.token", return_value="test"), \
                patch("calendar_change.day_items", return_value=[]) as items, \
                patch("calendar_change.httpx.request") as send:
            self.a.c["auto_approve"] = True
            send.return_value.json.return_value = event
            self.assertIn("Added", self.a.run("Hey Siri, add Study time tomorrow from 3 pm to 3:30 pm to Google Calendar"))
            self.assertEqual(send.call_args.args[0], "POST")
            self.assertEqual(send.call_args.kwargs["json"]["end"], event["end"])
            items.return_value = [event]
            self.a.run("Rename Study time tomorrow to Group study")
            self.assertEqual(send.call_args.kwargs["json"], {"summary": "Group study"})
            self.a.run("Move Study time tomorrow to 4 PM")
            self.assertEqual(send.call_args.kwargs["json"], cal.span(tomorrow,time(16),30))
            self.assertEqual(send.call_args.kwargs["headers"]["If-Match"], "v1")
            self.assertFalse(self.a.previous)
            self.assertFalse(self.a.last)
            send.reset_mock()
            items.return_value = [event, dict(event, id="second")]
            self.assertIn("Which event",self.a.run("Delete Study time tomorrow from Google Calendar"))
            items.return_value = [dict(event, attendees=[{}])]
            self.assertIn("shared", self.a.run("Delete Study time tomorrow from Google Calendar"))
            items.return_value = [event]
            self.a.ask = Mock(return_value=False)
            self.a.run("Delete Study time tomorrow at 3 PM from Google Calendar")
            self.a.ask.assert_called_once()
            send.assert_not_called()
            self.a.ask.return_value = True
            self.assertIn("Deleted",self.a.run("Delete Study time tomorrow at 3 PM from Google Calendar"))
            self.assertEqual(send.call_args.args[0], "DELETE")
            with self.assertRaises(PermissionError):
                self.a.execute("calendar_change","delete","Study time tomorrow")

    def test_calendar_boundaries(self):
        import calendar_change as cal
        for text in ("Type delete study time tomorrow", "Schedule for tomorrow",
                     "Create a calendar app using Python", "Delete the file tomorrow"):
            self.assertIsNone(cal.request(text), text)
        with patch("google_link.token", return_value=None), patch("calendar_change.httpx.request") as send:
            self.assertIn("Enable event editing", self.a.run("Schedule lunch tomorrow at noon"))
            self.assertIn("start time", self.a.run("Add lunch tomorrow to my calendar"))
            self.assertIn("AM or PM", self.a.run("Change lunch tomorrow to 5"))
            send.assert_not_called()

    def test_calendar_read_recovery(self):
        import httpx
        from integrations import APIError
        from google.auth.exceptions import RefreshError

        question = "Check my calendar, did I have exam this month?"
        page = {"items": [{"summary": "Math exam", "start": {"date": "2027-01-06"}}]}
        with (
            patch("google_link.FILE") as file,
            patch("google_link.token", return_value="token") as token,
            patch("google_schedule.sleep"),
            patch("google_schedule.get") as fetch,
            patch.object(self.a.browser, "personal") as launch,
        ):
            file.exists.return_value = True
            fetch.side_effect = [APIError(503), httpx.ReadTimeout("timeout"), page]
            self.assertIn("Math exam", self.a.run(question))
            self.assertEqual(fetch.call_count, 3)
            fetch.side_effect = [APIError(401), page]
            self.assertIn("Math exam", self.a.run(question))
            token.assert_called_with(force_refresh=True)
            fetch.side_effect = httpx.ConnectError("offline")
            answer = self.a.run(question)
            self.assertIn("internet connection", answer)
            self.assertNotIn("Reconnect", answer)
            self.assertIn("unverified", answer)
            token.side_effect = RefreshError("invalid_grant")
            self.assertIn("Reconnect", self.a.run(question))
            launch.assert_not_called()

    def test_monthly_calendar_search(self):
        from datetime import date
        import google_schedule as gs

        self.assertEqual(gs.bounds("next month", date(2026,12,25)),
                         (date(2027,1,1),date(2027,2,1)))
        self.assertEqual(gs.bounds("last month",date(2028,3,2)),
                         (date(2028,2,1),date(2028,3,1)))
        self.assertEqual(gs.bounds("this week",date(2027,1,1)),
                         (date(2026,12,28),date(2027,1,4)))
        first, until = gs.bounds("this month",date.today())
        event = {"start":{"date":first.isoformat()},"summary":"Physics practical"}
        for text in ("Did I have exam this month?", "Check my calendar, did I have exam this month?",
                     "Hey Siri, do I have any exams this month?"):
            self.assertEqual(self.a.plan(text), [["google_schedule", "this month", "exam"]])
        with patch.dict(os.environ,GOOGLE_CALENDAR_TOKEN="test"), patch("google_schedule.get") as fetch:
            fetch.return_value={"items":[event,dict(event, summary="Reminder: Physics practical"),
                dict(event,summary="Lunch"),dict(event,summary="Physics exam",status="cancelled")]}
            answer=self.a.run("Did I have exam this month?")
            self.assertIn("Possible matches",answer)
            self.assertEqual(answer.count("Physics practical"),1)
            self.assertNotIn("Lunch",answer)
            params=fetch.call_args.args[1]
            self.assertTrue(params["timeMin"].startswith(str(first)))
            self.assertTrue(params["timeMax"].startswith(str(until)))
            fetch.return_value={"items":[dict(event,summary="Math examination"),dict(event,summary="Lunch")]}
            answer=self.a.run("What about next month?")
            self.assertIn("Math examination",answer)
            self.assertNotIn("Lunch",answer)
            self.assertTrue(fetch.call_args.args[1]["timeMin"].startswith(str(until)))
            self.assertNotIn("Math examination",str(self.a.context))

    def test_google_calendar(self):
        from datetime import date, timedelta

        tomorrow = date.today() + timedelta(days=1)
        for text in [
            "check tomorrow schedule in google calender",
            "Hey Siri, what's on my Google Calendar tomorrow?",
            "Show me tomorrow's schedule",
            "check my schedule for tomorrow on Google Calendar",
        ]:
            self.assertEqual(self.a.plan(text), [["google_schedule", "tomorrow"]])
        self.assertEqual(
            self.a.plan("check Google Calendar today"), [["google_schedule", "today"]]
        )
        self.assertEqual(
            self.a.plan("open Google calender"),
            [["open_site", "https://calendar.google.com"]],
        )
        self.assertEqual(
            self.a.plan("type open Google Calendar")[0][:2], ["input_control", "type"]
        )
        with (
            patch.dict(os.environ, GOOGLE_CALENDAR_TOKEN=""),
            patch.object(self.a.browser, "personal") as launch,
            patch.dict(
                self.a.tools,
                {
                    "open_app": Mock(side_effect=AssertionError),
                    "find": Mock(side_effect=AssertionError),
                },
            ),
        ):
            result = self.a.run("check tomorrow schedule in google calender")
            self.assertIn("unverified", result)
            self.assertEqual(self.events[-1][0], "REVIEW")
            launch.assert_called_once_with(
                f"https://calendar.google.com/calendar/u/0/r/day/{tomorrow.year}/{tomorrow.month}/{tomorrow.day}"
            )
        with (
            patch.dict(os.environ, GOOGLE_CALENDAR_TOKEN="test-auth"),
            patch(
                "google_schedule.get",
                side_effect=[
                    {
                        "items": [
                            {
                                "start": {"date": str(tomorrow)},
                                "summary": "Out of office",
                            }
                        ],
                        "nextPageToken": "next",
                    },
                    {
                        "items": [
                            {"status": "cancelled"},
                            {
                                "start": {
                                    "dateTime": str(tomorrow) + "T09:30:00+00:00"
                                },
                                "end": {"dateTime": str(tomorrow) + "T10:00:00+00:00"},
                                "summary": "Calendar test meeting",
                            },
                        ]
                    },
                    {"items": []},
                ],
            ) as fetch,
        ):
            self.a.c["history"] = True
            result = self.a.run("check tomorrow schedule in google calender")
            self.assertIn("Out of office", result)
            self.assertIn("Calendar test meeting", result)
            self.assertEqual(fetch.call_args.args[1]["pageToken"], "next")
            self.assertTrue(
                fetch.call_args.args[1]["timeMin"].startswith(str(tomorrow))
            )
            self.assertNotIn("Calendar test meeting", str(self.a.context))
            self.assertFalse(
                self.a.store.db.execute(
                    "select * from trace where detail like '%Calendar test meeting%'"
                ).fetchall()
            )
            self.assertIn("No events", self.a.run("check my calendar today"))

    def test_open_opera_voice(self):
        for command in (
            "Hey Siri, open Opera.",
            "open Oprah",
            "Open the Opera browser",
            "Open Opra G X",
            "Launch Opera GX",
        ):
            self.assertEqual(self.a.plan(command), [["opera"]])
        self.assertNotEqual(self.a.direct("open opera.com"), ["opera"])
        self.assertNotEqual(self.a.direct("type open opera"), ["opera"])

    def test_speech_variants(self):
        for text in (
            "Open Chat GPT.",
            "Hey Nova, open chatgpt",
            "Hey Siri, open chatgpt",
            "launch chat g p t",
        ):
            self.assertEqual(self.a.plan(text), [["chatgpt"]])
        for text in (
            "click the skip add button",
            "skip ad",
            "Skip this ad.",
            "Press skip ads",
            "Click on skip button",
        ):
            self.assertEqual(self.a.plan(text), [["skip_ad"]])
        self.assertIsNone(self.a.direct("skip"))
        self.assertEqual(self.a.plan("skip this song"), [["media", "next"]])

    def test_direct_permissions(self):
        self.a.tools["skip_ad"] = Mock(return_value="visible button disappeared")
        self.a.ask = lambda _: False
        self.assertTrue(self.a.run("skip ad"))
        self.a.c["confirm"] = ["skip_ad"]
        self.assertIsNone(self.a.run("skip ad"))
        self.a.c["disabled"] = ["skip_ad"]
        self.assertIsNone(self.a.run("skip ad"))
        self.a.tools["skip_ad"].assert_called_once()

    def test_plan(self):
        self.assertEqual(
            self.a.plan("Open calculator then find my resume"),
            [["open_app", "calculator"], ["find", "resume"]],
        )
        self.assertEqual(
            self.a.plan("Open Instagram and message Rahul that I am on the way"),
            [["chat", "Rahul", "I am on the way", "send"]],
        )
        with self.assertRaises(ValueError):
            self.a.validate([["shell", "x"]])

    def test_privacy(self):
        self.a.ask = lambda _: False
        self.a.run("remember project = sample")
        self.assertEqual(self.events[-1][0], "CANCELLED")
        self.assertFalse(self.a.store.get("project"))
        self.a.c["disabled"] = ["status"]
        self.a.run("status")
        self.assertEqual(self.events[-1][0], "FAILED")
        self.assertNotIn("12345", safe("password 12345"))
        self.assertFalse(
            self.a.store.db.execute(
                "select * from trace where detail like '%sample%'"
            ).fetchall()
        )

    def test_memory(self):
        self.a.run("remember project = Mercury")
        s = Store(self.a.c)
        self.assertEqual(s.get("project"), "Mercury")
        s.db.close()
        self.a.run("forget project")
        self.assertFalse(self.a.store.get("project"))

    def test_config(self):
        self.assertFalse(settings()["history"])
        self.assertTrue(settings()["servers"]["nova"]["builtin"])

    def test_learning(self):
        s = self.a.store
        options = ["youtube", "spotify"]
        s.record("music", options, "youtube", "success", 0, 1)
        s.feedback("wrong", False)
        self.assertEqual(s.choose("music", options), "spotify")
        self.assertEqual(s.choose("other", options), "youtube")

    def test_index(self):
        p = self.root / "demo.txt"
        p.write_text("wind turbines")
        self.assertIn(
            "demo.txt", self.a.run("find wind turbine then read result 1"), self.events
        )
        self.assertIn("0 updated", self.a.run("index"))
        p.write_text("energy solar panel")
        self.a.run("index")
        self.assertIn("demo.txt", self.a.library.find("solar", "txt", 1))
        self.assertIn("No matches", self.a.library.find("wind"))
        p.unlink()
        self.a.run("index")
        self.assertFalse(self.a.store.db.execute("select * from docs").fetchall())

    def test_workflow(self):
        self.a.run("status then show memory")
        self.a.run("remember this workflow daily")
        self.assertIn("CPU", self.a.run("run workflow daily"), self.events)

    def test_pause_cancel(self):
        self.a.pause.set()
        threading.Timer(0.1, self.a.stop.set).start()
        self.a.run("status")
        self.assertEqual(self.events[-1][0], "CANCELLED")

    def test_recovery(self):
        self.a.tools["status"] = Mock(side_effect=[OSError(), "ok"])
        self.assertEqual(self.a.run("status"), "ok")
        self.assertIn(("RECOVERING", "status"), self.events)

    def test_api(self):
        with patch(
            "integrations.httpx.get",
            side_effect=[
                Mock(status_code=429, headers={"retry-after": "0"}),
                Mock(
                    status_code=200,
                    is_success=True,
                    json=lambda: {"items": ["example"]},
                ),
            ],
        ):
            self.assertIn("example", self.a.run("/api github nova"))

    def test_model(self):
        with patch.object(
            self.a.brain, "ask", side_effect=["invalid", '{"steps":[["status"]]}']
        ):
            self.assertIn("CPU", self.a.run("How much memory is used?"))

    def test_automatic_research(self):
        import research
        import json

        for question in ("Who won the match yesterday?", "What's the price of gold?",
                         "Latest AI updates", "Is GitHub down?", "What's happening with ISRO today?"):
            self.assertEqual(self.a.plan(question), [["research", question, "current"]])
        for text in ("What is gravity?", "What is electric current?", "Type latest news",
                     "What time is it now?", "What day is today?", "Show me tomorrow's schedule",
                     "What's my latest email?", "Open the latest report", "What is the value of pi?",
                     "What is the weather today?", "What is my current CPU usage?"):
            self.assertIsNone(research.request(text), text)
        doc = {"url": "https://example.org/", "excerpt": "Lee is the current mayor.", "title": "Mayor"}
        data = dict(provider="wiki", sources=[doc], fetched="2026-12-01", cached=False)
        with patch.object(self.a, "mcp", return_value=json.dumps(data)) as call, \
                patch.object(self.a.brain, "ask", return_value="Lee [1].") as ask:
            question = "Who is the current mayor of Example City?"
            self.assertIn("Lee [1]", self.a.run(question))
            call.assert_called_once_with("research", "retrieve", {"query": question, "kind": "office"})
            call.return_value = json.dumps(dict(data, cached=True))
            ask.reset_mock()
            self.assertIn("couldn't verify", self.a.run(question))
            ask.assert_not_called()

    def test_research(self):
        import research
        import rag_server

        self.assertEqual(research.request("Hey Siri, latest news about ISRO?"),
                         ["research", "ISRO", "news"])
        self.assertEqual(research.request("/release ollama/ollama"),
                         ["research", "ollama/ollama", "release"])
        self.assertIsNone(research.request("what is the weather?"))
        url = "https://en.wikipedia.org/wiki/Quantum_computing"
        rows = [("Timeline", url + "_timeline", "Quantum computing timeline"),
                ("Quantum computing", url, "Quantum computing uses qubits.")]
        with patch.object(rag_server, "DB", self.root / "cache.sqlite"), \
                patch.object(rag_server, "fetch", return_value=rows) as fetch:
            raw = rag_server.retrieve("What is quantum computing?", "wiki")
            fetch.assert_called_once_with("wiki", "quantum computing")
            fetch.side_effect = ValueError
            self.assertIn('"cached": true', rag_server.retrieve("What is quantum computing?", "wiki"))
            with patch("rag_server.time.time", return_value=time.time() + 86401):
                self.assertIn('"unavailable": true', rag_server.retrieve("What is quantum computing?", "wiki"))
        with patch.object(self.a, "mcp", return_value=raw) as call, \
                patch.object(self.a.brain, "ask", return_value="Uses qubits [1].") as ask:
            result = self.a.run("/rag What is quantum computing?")
            self.assertIn("Uses qubits [1].", result)
            self.assertIn("[1] Quantum computing  " + url, result)
            ask.return_value = "Unknown [9]"
            self.assertIn("Retrieved excerpts", self.a.run("research quantum computing"))
            self.a.c["disabled"].append("api")
            call.reset_mock()
            self.a.run("/rag public info")
            call.assert_not_called()

    def test_research_mcp(self):
        self.assertIn("retrieve", self.a.run("/mcp research"))
        self.assertIn("offline_fallback_hours", self.a.run("/mcp research research_status"))

    def test_mcp(self):
        self.assertIn("system_status", self.a.run("/mcp nova"), self.events)
        self.assertIn("CPU", self.a.run("/mcp nova system_status"), self.events)

    def test_browser(self):
        (self.root / "index.html").write_text(
            """<title>NOVA Test</title><label>City<input id=c></label><button onclick="document.querySelector('p').textContent='Welcome '+c.value">Apply</button><p></p><audio src="/tone.wav" controls></audio><a download href="/tone.wav">Download</a><h1>Sample</h1><textarea aria-label="Message"></textarea><button onclick="let e=document.querySelector('textarea');document.querySelector('p').textContent=e.value;e.value=''">Send</button>"""
        )
        with wave.open(str(self.root / "tone.wav"), "wb") as f:
            f.setparams((1, 2, 16000, 0, "NONE", ""))
            f.writeframes(bytes(320000))
        from functools import partial

        srv = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            partial(SimpleHTTPRequestHandler, directory=str(self.root)),
        )
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = "http://127.0.0.1:" + str(srv.server_port)
        for command, expected in [
            ("/visit " + url, "NOVA Test"),
            ("/web fill City Paris", "Verified"),
            ("/web click Apply", "Page changed"),
            ("/web read", "Welcome Paris"),
            ("/player play", "verified"),
            ("/player pause", "verified"),
            ("/web download Download", "bytes"),
            ("/chat Sample hello send current", "New message"),
            ("/mcp nova system_status", "CPU"),
        ]:
            v = self.a.run(command)
            self.assertTrue(v and expected in v, self.events[-2:])
        with patch.object(
            self.a.brain,
            "ask",
            side_effect=[
                '{"action":"click","label":"Apply"}',
                '{"action":"done","evidence":"Welcome Paris"}',
            ],
        ):
            self.assertIn(
                "Welcome Paris", self.a.run("browse apply the city"), self.events[-3:]
            )
        with patch.object(
            self.a.brain,
            "ask",
            return_value='{"action":"done","evidence":"false claim"}',
        ):
            self.assertIsNone(self.a.run("browse check other result"))

    def test_closed_search_limits(self):
        from playwright.sync_api import Error
        from agent import Cancelled

        b = self.a.browser
        closed = Error("Page.goto: Target page, context or browser has been closed")
        with patch.object(b, "visit", side_effect=closed) as visit:
            with self.assertRaisesRegex(ValueError, "closed twice"):
                b.music("test", "youtube")
            self.assertEqual(visit.call_count, 2)
        with patch.object(
            b, "visit", side_effect=Error("Name resolution failed")
        ) as visit:
            with self.assertRaisesRegex(Error, "resolution"):
                b.music("test", "youtube")
            visit.assert_called_once()

        def cancel(*args):
            self.a.stop.set()
            raise closed

        with patch.object(b, "visit", side_effect=cancel) as visit:
            with self.assertRaises(Cancelled):
                b.music("test", "youtube")
            visit.assert_called_once()

    def test_music_search_recovery(self):
        from functools import partial
        from playwright.sync_api import Page

        (self.root / "index.html").write_text(
            """<title>Local playback test</title>
            <a id="video-title" href="#" onclick="start();return false">Synthetic video</a>
            <video muted></video><canvas></canvas><script>
            function start(){
              const canvas=document.querySelector('canvas');
              const video=document.querySelector('video');
              video.srcObject=canvas.captureStream(5);
              setInterval(()=>canvas.getContext('2d').fillRect(0,0,10,10),100);
              video.play();
            }</script>"""
        )
        srv = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            partial(SimpleHTTPRequestHandler, directory=str(self.root)),
        )
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        local = f"http://127.0.0.1:{srv.server_port}/"
        real_goto = Page.goto
        requests = []

        def goto(page, url, **kw):
            requests.append(url)
            if len(requests) == 1:
                page.context.close()
            return real_goto(page, local, **kw)

        self.a.ask = Mock(return_value=True)
        with patch.object(Page, "goto", goto):
            reply = self.a.run("play po po po song in youtube")
        self.assertIn("Video playing", reply or str(self.events[-2:]))
        self.assertEqual(
            requests, ["https://www.youtube.com/results?search_query=po+po+po+song"] * 2
        )
        self.assertEqual(sum(k == "RECOVERING" for k, _ in self.events), 1)
        self.assertEqual(
            sum(
                "Synthetic video" in call.args[0] for call in self.a.ask.call_args_list
            ),
            1,
        )

    def test_media_and_search(self):
        for phrase in (
            "play po po po song in youtube",
            "Play, po po po song in YouTube.",
            "Hey Siri, play po po po song on YouTube.",
            "play po po po song in You Tube",
        ):
            self.assertEqual(
                self.a.plan(phrase), [["music", "po po po song", "youtube"]]
            )
        self.assertEqual(
            self.a.plan("play jazz in Spotify"), [["music", "jazz", "spotify"]]
        )
        self.assertEqual(
            self.a.plan("play music in the rain"), [["music", "music in the rain", ""]]
        )
        self.assertEqual(
            self.a.plan("play jazz on youtube"), [["music", "jazz", "youtube"]]
        )
        self.assertEqual(
            self.a.plan("open the latest project report"),
            [["find", "project report", "", 0, True], ["open_file", 1]],
        )

    def test_program_requests_are_answers(self):
        sample = "def palindrome(s):\n    return s == s[::-1]"
        with (
            patch.object(self.a.brain, "ask", return_value=sample) as ask,
            patch.object(self.a.brain, "plan", side_effect=AssertionError),
        ):
            for prompt in (
                "generate the python program for checking the given input is palindrome",
                "Write a C++ program to read an integer then print its square",
                "Please give me a function in JavaScript to reverse a string",
                "Could you generate a SQL query for all products?",
                "create a calculator using python",
            ):
                self.assertIn(sample, self.a.run(prompt))
                self.assertIn("runnable", ask.call_args.args[0])
                self.assertIn(prompt, ask.call_args.args[1])
            self.assertEqual(
                self.a.plan("type write a Python program")[0][0], "input_control"
            )
            self.assertEqual(
                self.a.plan("write the python calculator"),
                [["input_control", "type", "the python calculator", "current"]],
            )

    def test_coding_language_and_edits(self):
        from brain import coding_request

        for prompt in (
            "Create a calculator using Python",
            "build a counter in Elixir",
            "please code a binary tree",
            "generate a program in COBOL",
            "develop a file organizer using Zig",
            "build a task manager in Erlang",
            "now add gui",
            "make a currency converter with C++",
            "Hey Siri, create a weather app using F#",
            "could you create a game in GDScript?",
            "implement merge sort in Haskell",
            "write an OCaml function for parsing numbers",
            "create a chart in R",
            "build a CLI using a language called Gleam",
        ):
            self.assertTrue(coding_request(prompt), prompt)
        for command in (
            "open calculator",
            "switch to Opera",
            "close YouTube",
            "write the python calculator",
            "type create a program using python",
            "create a folder in Documents",
            "add a reminder for tomorrow",
            "write hello in the ChatGPT text box",
        ):
            self.assertFalse(coding_request(command, True), command)
        with (
            patch.object(self.a.brain, "ask") as ask,
            patch.object(self.a.brain, "plan", side_effect=AssertionError),
        ):
            ask.return_value = "a short answer"
            for i in range(8):
                self.a.run(f"What is example number {i}?")
            ask.return_value = (
                "def calc():\n" + "    # detail\n" * 100 + "    return 312"
            )
            self.a.run("create a calculator using python")
            self.a.context_at -= 3600
            ask.return_value = "updated calculator with buttons"
            self.a.run("now add gui")
            system, prompt = ask.call_args.args
            self.assertIn("runnable", system)
            self.assertIn("return 312", prompt)
            self.assertIn("create a calculator using python", prompt)
            self.assertIn("example number 0", prompt)
            self.a.run("convert it to C#")
            self.assertIn("updated calculator with buttons", ask.call_args.args[1])
            self.a.run("clear context")
            self.assertFalse(self.a.code_active)
            self.assertFalse(self.a.context)

    def test_chat_window(self):
        brain = self.a.brain
        self.a.c.update(local_7b="mock", context_tokens=32768, speed_mode=False)
        turns = [{"user": str(i), "assistant": "x" * 1000} for i in range(40)]
        prompt = brain.fit_chat("system", turns, "latest", 2304, len)
        self.assertIn('"user": "39"', prompt)
        self.assertIn('"user": "11"', prompt)
        self.assertNotIn('"user": "10"', prompt)
        self.assertTrue(prompt.endswith("latest"))
        self.assertEqual(brain.window(True), 4096)
        brain.use_backup = True
        self.assertEqual(brain.window(), 4096)
        with self.assertRaises(ValueError):
            brain.fit_chat("system", [], "y" * 5000, 650, len)

    def test_typed_telugu(self):
        from reply_language import telugu_style

        a = self.a
        with patch.object(a.brain, "ask", return_value="Em tinalani undi?") as ask:
            for q in ("naangu food kavali", "naaku coffee kaavali", "ela unnav?"):
                self.assertEqual(a.plan(q)[0][0], "answer")
                self.assertIn("Romanized Telugu", ask.call_args.args[0])
            a.context = [("naaku food kavali", "Em tinalani undi?")]
            a.plan("veg")
            self.assertIn("Romanized Telugu", ask.call_args.args[0])
            a.plan(
                "\u0c28\u0c41\u0c35\u0c4d\u0c35\u0c41 \u0c0e\u0c32\u0c3e \u0c09\u0c28\u0c4d\u0c28\u0c3e\u0c35\u0c41?"
            )
            self.assertIn("using Telugu script", ask.call_args.args[0])
            a.plan("What is gravity?")
            self.assertNotIn("Romanized Telugu", ask.call_args.args[0])
            self.assertFalse(telugu_style("naaku food kavali, reply in English"))
            self.assertEqual(a.plan("type naaku food kavali")[0][0], "input_control")

    def test_general_followups(self):
        with (
            patch.object(
                self.a.brain,
                "ask",
                side_effect=[
                    "Machine learning learns from examples.",
                    "It learns patterns.",
                    "A spam filter.",
                    "New answer.",
                ],
            ) as ask,
            patch.object(self.a.brain, "plan", side_effect=AssertionError),
        ):
            for q in (
                "What is machine learning?",
                "How does it work?",
                "Give me an example.",
            ):
                self.a.run(q)
            prompt = ask.call_args.args[1]
            self.assertIn("machine learning", prompt)
            self.assertIn("It learns patterns.", prompt)
            self.a.run("clear context")
            self.a.run("What is gravity?")
            self.assertNotIn("machine learning", ask.call_args.args[1])

    def test_model_choice(self):
        import brain as module

        b = self.a.brain
        c = self.a.c
        c.update(
            local_12b=str(self.root / "nemo.gguf"),
            local_7b=str(self.root),
            context_tokens=32768,
            context_tokens_12b=16384,
        )
        coding = ([], "Create a calculator using Python", True)
        with patch.object(module, "HOME", self.root):
            c["local_mode"] = "3b"
            self.assertEqual(b.model_for(coding), "7b")  # 3B is not installed
            (self.root / "qwen-3b.gguf").touch()
            # Old automatic values must never select the slow model by themselves.
            for old in ("auto", "fast", "intelligent", "3b"):
                c["local_mode"] = old
                self.assertEqual(b.model_for(coding), "3b")
            c["local_mode"] = "adaptive"
            self.assertEqual(b.model_for(coding), "12b")
            self.assertEqual(b.model_for(([], "Hi", False)), "7b")
            self.assertEqual(b.model_for(None, detailed=True), "12b")
            c["local_mode"] = "7b"
            self.assertEqual(b.model_for(coding), "7b")
            c["local_mode"] = "12b"
            self.assertEqual(b.model_for(coding), "12b")
            self.assertEqual(b.model_for(None), "12b")
            c["local_mode"] = "adaptive"
        for mode, fast, full in (
            ("3b", 16384, 32768),
            ("7b", 8192, 32768),
            ("12b", 8192, 16384),
        ):
            b.mode, b.wide = mode, False
            self.assertEqual(b.window(), fast)
            b.wide = True
            self.assertEqual(b.window(), full)
        self.assertIn("--fit", b.tuning("7b", 19))
        self.assertNotIn("-ngl", b.tuning("7b", 19))
        self.assertIn("99", b.tuning("3b", 99))
        b.untuned.add("7b")
        self.assertEqual(b.tuning("7b", 19)[4:6], ["-ngl", "19"])
        with patch.object(
            b, "_start", side_effect=[ValueError("missing"), ("url", "key")]
        ) as start:
            self.assertEqual(b.local(intelligent=True), ("url", "key"))
            self.assertFalse(b.use_backup)
            self.assertEqual(start.call_count, 2)

    def test_coder_warmup(self):
        from brain import CODER_SYSTEM

        b = self.a.brain
        self.a.c.update(provider="local", local_mode="16b", speed_mode=True)
        self.a.context = [("private question", "private answer")]
        b.url, b.key = "http://127.0.0.1:8888", "test"
        with patch("brain.httpx.post") as post:
            b._prime_coder()
            payload = post.call_args.kwargs["json"]
            self.assertNotIn("private", str(payload))
            self.assertEqual(payload["messages"][0]["content"], CODER_SYSTEM)
            self.assertEqual(payload["max_tokens"], 1)
            self.assertTrue(payload["cache_prompt"])
        with patch.object(b, "ask") as ask:
            b.answer("Write a Python function to square a number.")
            self.assertEqual(ask.call_args.args[0], CODER_SYSTEM)
            self.assertIn("private answer", ask.call_args.args[1])

    def test_qwen3_download_resume(self):
        import hashlib
        import httpx
        import install_qwen3 as q

        data = b"GGUFexample"
        path = self.root / q.NAME
        path.with_suffix(".gguf.part").write_bytes(data[:4] + bytes(len(data)-4))
        path.with_suffix(".gguf.progress").write_text("0\n")
        requests = []

        def serve(request):
            start, end = map(int, request.headers["Range"][6:].split("-"))
            requests.append(start)
            return httpx.Response(206, content=data[start:end+1], headers={
                "Content-Range":f"bytes {start}-{end}/{len(data)}"})

        with (
            patch.multiple(q, SIZE=len(data), CHUNK=4, SHA=hashlib.sha256(data).hexdigest()),
            patch("install_qwen3.httpx.Client", return_value=httpx.Client(transport=httpx.MockTransport(serve))),
        ):
            self.assertIn("33.3%", q.progress(path))
            self.assertEqual(q.install(self.root), path)
            self.assertEqual(sorted(requests), [4,8])
            self.assertEqual(path.read_bytes(), data)
            self.assertFalse(q.progress(path))
            path.write_bytes(b"invalid")
            with self.assertRaises(ValueError):
                q.install(self.root)

    def test_qwen3_pinned(self):
        import time
        b = self.a.brain
        self.a.c.update(local_mode="qwen3", provider="auto")
        self.a.deadline = time.monotonic()+60
        b.mode = "qwen3"
        self.assertEqual(b.window(),4096)
        with (
            patch.object(b, "_start",return_value=("http://localhost/v1","test")) as start,
            patch("brain.model_chain.try_cloud",side_effect=AssertionError),
            patch("brain.httpx.post") as post,
        ):
            post.return_value.json.return_value={"choices":[{"message":{"content":"ready"}}]}
            self.assertEqual(b.ask("Answer","Hello"),"ready")
            start.assert_called_once_with(False,coder="qwen3")
            self.assertEqual(post.call_args.kwargs["json"]["model"],"qwen3-14b-abliterated-q8_0")

    def test_coding_modes(self):
        b = self.a.brain
        self.a.c.update(local_mode="adaptive", local_14b="qwen", local_16b="deepseek",
                        local_12b="nemo", local_7b="qwen7")
        simple = ([], "Write a Python calculator", True)
        hard = ([], "Solve LeetCode 42", True)
        self.assertEqual(b.model_for(simple), "16b")
        self.assertEqual(b.model_for(([], "Now add a GUI", True)), "16b")
        self.assertEqual(b.model_for(hard), "14b")
        self.assertEqual(b.model_for(([], "Debug my program", True)), "14b")
        self.assertEqual(b.model_for(None, review=True), "14b")
        self.assertEqual(b.model_for(([], "Compare carbon and silicon", False)), "12b")
        self.assertEqual(b.model_for(([], "Hello", False)), "7b")
        for mode in ("14b", "16b", "qwen3"):
            self.a.c["local_mode"] = mode
            self.assertEqual(b.model_for(simple), mode)
            self.assertEqual(b.model_for(hard), mode)
            self.assertEqual(b.model_for(None, review=True), mode)
            with patch.object(b, "_start", side_effect=ValueError("missing")) as load:
                with self.assertRaisesRegex(ValueError, "Could not load " + mode.upper()):
                    b.local()
                load.assert_called_once_with(False, coder=mode)
        self.a.c["local_mode"] = "adaptive"
        with patch.object(b, "_start", side_effect=[ValueError("missing"), ("url", "key")]):
            self.assertEqual(b.local(coder="14b"), ("url", "key"))

    def test_leetcode_pinned(self):
        b = self.a.brain
        self.a.c["local_mode"] = "12b"
        b.use_backup = True
        self.assertEqual(b.model_for(None), "12b")
        with patch.object(b, "_start", side_effect=ValueError("missing")) as start:
            with self.assertRaisesRegex(ValueError, "Could not load 12B"):
                b.local()
            start.assert_called_once_with(False, intelligent=True)
        with patch.object(b, "ask", return_value="solution") as ask:
            for t in (
                "Solve LeetCode 4",
                "Problem You are given three arrays: startTime, endTime, profit. Find the maximum profit.",
                "Scheduling jobs Example 1 Input: startTime=[1] Output: 6 Constraints n <= 50000",
                "Problem: Given a string s, find its longest palindrome.",
                "Given two sorted arrays of integers, return the median.",
                "Given an array nums, return the maximum sum.",
                "42. Trapping Rain Water\nExample 1: Input: height=[1,0,1] Output: 1",
            ):
                self.assertEqual(self.a.plan(t), [["answer", "solution"]])
                self.assertTrue(ask.call_args.kwargs["chat"][2])
            self.a.plan("LeetCode 4. No code, only the numeric result.")
            self.assertIn("without writing code", ask.call_args.args[0])

    def test_live_draft(self):
        import json

        frames = [
            "data: " + json.dumps({"choices": [{"delta": {"content": part}}]})
            for part in ("Hello there ", "partial")
        ] + [
            'data: {"choices":[],"timings":{"predicted_per_second":51.6}}',
            "data: [DONE]",
        ]
        self.a.brain.mode = "3b"
        self.a.brain._read_answer(frames, speak=False, draft=True)
        self.assertIn(("DRAFT", "Hello there "), self.events)
        self.assertIn(("MODEL", "Fastest \u00b7 3B \u00b7 52 tokens/s"), self.events)

    def test_local_model_recovery(self):
        from brain import SEVEN

        b = self.a.brain
        self.a.c.update(local_7b=str(self.root), gpu_layers=19)
        with patch.object(
            b, "_start", side_effect=[ValueError("GPU not available"), ("local", "key")]
        ) as start:
            self.assertEqual(b.local(), ("local", "key"))
            self.assertTrue(b.use_backup)
            self.assertEqual(start.call_count, 2)
        b.use_backup = False
        (self.root / SEVEN).touch()
        with self.assertRaisesRegex(ValueError, "Incomplete 7B"):
            b._start(False)

    def test_model_chain(self):
        import httpx

        import model_chain

        self.a.c.update(provider="auto", model="")
        with (
            patch.object(model_chain, "VAULT", self.root / "vault"),
            patch.object(
                self.a.brain,
                "local",
                return_value=("http://127.0.0.1:1000/v1", "local-key"),
            ) as local,
            patch("brain.httpx.post") as post,
        ):
            keys = {s: "fake-secret-" + s for s in model_chain.SLOTS}
            model_chain.save(keys)
            self.assertEqual(model_chain.load(), keys)
            self.assertNotIn(b"fake-secret", model_chain.VAULT.read_bytes())

            def success(text):
                return httpx.Response(
                    200,
                    json={"choices": [{"message": {"content": text}}]},
                    request=httpx.Request("POST", "https://example.org"),
                )

            self.a.ask = Mock(return_value=True)
            post.side_effect = [httpx.ReadTimeout("slow")] * 6 + [success("fallback")]
            self.assertEqual(self.a.brain.ask("system", "question"), "fallback")
            self.assertEqual(
                [
                    x.kwargs["headers"]["Authorization"]
                    for x in post.call_args_list[:-1]
                ],
                ["Bearer " + v for v in keys.values()],
            )
            self.a.ask.assert_called_once()
            self.assertNotIn("fake-secret", str(self.a.ask.call_args))
            local.assert_called_once()
            post.reset_mock()
            post.side_effect = [
                success(""),
                httpx.ConnectError("offline"),
                success("not json"),
                success('{"answer":"ok"}'),
            ]
            self.assertEqual(
                self.a.brain.ask("system", "prompt", structured=True), '{"answer":"ok"}'
            )
            self.assertEqual(post.call_count, 4)
            self.assertIn("api.groq.com", post.call_args.args[0])
            post.reset_mock()
            self.a.ask = Mock(return_value=False)
            self.a.run("What is a bicycle?")
            post.assert_not_called()

    def test_redaction_keeps_text(self):
        from store import redact

        for text in (
            "A token is a small chunk of text. Models read tokens one at a time.",
            "The secret to good bread is time.",
            "Your password is required to be 8-12 characters.",
            "My password is not working",
            "```python\npassword = input('Password: ')\nif check(password):\n    go()\n```",
        ):
            self.assertEqual(safe(text), text)
        for text, secret in (
            ("password 12345 please", "12345"),
            ("my wifi password is Sunshine ok", "Sunshine"),
            ("the api key is abc123def456", "abc123def456"),
            ("use sk-abcdefghijklmnop1234 now", "sk-abcdefghijklmnop1234"),
        ):
            self.assertNotIn(secret, safe(text))
            self.assertIn("[private]", safe(text))
        self.assertTrue(safe("password 12345 please").endswith("please"))
        self.assertNotIn("plan", redact("the secret plan"))
        with self.assertRaises(ValueError):
            self.a.store.remember("bank", "password hello")

    def test_approval_shows_everything(self):
        message = "the token meeting moved, please wire 5000 to Bob"
        self.a.ask = Mock(return_value=False)
        self.a.tools["chat"] = Mock()
        self.a.run("message rahul that " + message)
        self.assertIn(message, self.a.ask.call_args.args[0])
        self.a.tools["chat"].assert_not_called()
        with patch.dict(os.environ, {"SAMPLE_API_KEY": "configured-value"}):
            self.a.run("message rahul that use configured-value")
        self.assertNotIn("configured-value", self.a.ask.call_args.args[0])

    def test_writing_and_find_questions(self):
        with (
            patch.object(self.a.brain, "ask", return_value="text") as ask,
            patch.object(self.a.brain, "plan", return_value=[["help"]]),
        ):
            for text in (
                "write a poem about rain",
                "please write me an email to my boss asking for leave",
                "Hey Siri, write a short story",
                "draft a linkedin post about my internship",
                "find the area of a circle with radius 5",
                "find the derivative of x squared",
            ):
                self.assertEqual(self.a.plan(text), [["answer", "text"]], text)
            self.a.plan("write a poem about rain")
            self.assertIn("ready to use", ask.call_args.args[0])
            for text in (
                "type a poem about rain",
                "dictate a letter to my boss",
                "write hello there",
                "in notepad write a poem about rain",
            ):
                self.assertEqual(self.a.plan(text)[0][:2], ["input_control", "type"])
            for text in ("find my resume", "find the volume of notes report"):
                self.assertEqual(self.a.plan(text)[0][0], "find", text)
            self.assertEqual(self.a.plan("message me when it is done"), [["help"]])
            self.assertEqual(
                self.a.plan("message Rahul that I am outside"),
                [["chat", "Rahul", "I am outside", "send"]],
            )
        with self.assertRaisesRegex(ValueError, "exact account"):
            self.a.browser.chat("me", "hello", "send")

    def test_stop_interrupts_model(self):
        from agent import Cancelled

        release = threading.Event()
        self.addCleanup(release.set)

        def blocked(*args, **kwargs):
            release.wait(20)
            raise OSError("closed")

        for provider in ("local", "compatible"):
            self.a.stop.clear()
            self.a.c.update(provider=provider, model="test")
            with (
                patch.object(self.a.brain, "local", return_value=("http://x/v1", "k")),
                patch.object(self.a.brain, "fit_chat", return_value="prompt"),
                patch("brain.httpx.stream", side_effect=blocked),
                patch("brain.httpx.post", side_effect=blocked),
            ):
                timer = threading.Timer(0.2, self.a.stop.set)
                timer.start()
                start = time.monotonic()
                with self.assertRaises(Cancelled):
                    self.a.brain.answer("What is gravity?")
                self.assertLess(time.monotonic() - start, 3)
        self.a.stop.clear()

    def test_typed_answer_is_silent(self):
        frame = 'data: {"choices":[{"delta":{"content":"one two three four five "},"finish_reason":"length"}]}'
        reply = self.a.brain._read_answer([frame, "data: [DONE]"], speak=False)
        self.assertIn("length limit", reply)
        self.assertNotIn("ANSWER_CHUNK", [key for key, _ in self.events])

    def test_truncated_cloud_reply(self):
        import httpx

        import model_chain

        cut = httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {"content": "```python\nprint(1)"},
                        "finish_reason": "length",
                    }
                ]
            },
            request=httpx.Request("POST", "https://example.org"),
        )
        slots = [("GEMINI_1", "k" * 9), ("GROQ_1", "k" * 9)]
        with (
            patch("model_chain.configured", side_effect=lambda: iter(slots)),
            patch("brain.httpx.post", return_value=cut) as post,
        ):
            for provider in ("auto", "compatible"):
                post.reset_mock()
                self.a.c.update(provider=provider, model="test")
                reply = self.a.brain.answer("Create a calculator using Python")
                self.assertEqual(post.call_count, 1)
                self.assertEqual(post.call_args.kwargs["json"]["max_tokens"], 4096)
                self.assertTrue(reply.endswith("```" + model_chain.CUT_OFF))

    def test_microphone_without_speakers(self):
        import sys

        from speaker import Playback

        audio = Mock()
        audio.PyAudio().get_default_wasapi_loopback.side_effect = LookupError("none")
        with patch.dict(sys.modules, {"pyaudiowpatch": audio}), Playback() as playback:
            self.assertEqual(playback.clean(b"\1\0" * 1600), (b"\1\0" * 1600, False))

    def test_consent(self):
        self.a.ask = lambda _: False
        with patch("brain.httpx.post") as call:
            self.a.c["provider"] = "compatible"
            self.a.run("please describe a building")
            call.assert_not_called()
            self.assertEqual("CANCELLED", self.events[-1][0])

    def test_document(self):
        from docx import Document

        doc = Document()
        doc.add_paragraph("Tidal inspection report")
        doc.save(self.root / "Project.docx")
        self.assertIn("Project.docx", self.a.run("find tidal"))
        self.assertIn("Tidal inspection", self.a.run("read result 1"))
        with patch.object(self.a.brain, "ask", return_value='{"terms":["tidal"]}'):
            self.assertIn("Project.docx", self.a.run("find related to offshore"))

    def test_vision_requires_visible_label(self):
        from PIL import Image

        from desktop import vision

        with (
            patch("desktop.target", return_value=1),
            patch("desktop.focus"),
            patch(
                "perception.frame",
                return_value=(Image.new("RGB", (100, 100)), (0, 0, 100, 100)),
            ),
            patch.object(
                self.a.brain, "ask", return_value='{"x":0.3,"y":0.5,"confidence":0.55}'
            ),
            patch("desktop.win32api.mouse_event") as click,
        ):
            with self.assertRaises(ValueError):
                vision(self.a, "test", "Export", True)
            click.assert_not_called()

    def test_active_cancel(self):
        def interrupt():
            self.a.stop.set()
            return "interrupted"

        self.a.tools["status"] = interrupt
        self.a.tools["windows"] = Mock()
        self.a.run("status then windows")
        self.assertEqual(self.events[-1][0], "CANCELLED")
        self.a.tools["windows"].assert_not_called()

    def test_auto_approve(self):
        from agent import Cancelled

        a = self.a
        a.ask = Mock(return_value=False)

        def simulated_music(query, source):
            a.approve("Play YouTube result private example")
            return "Playback verified"

        a.tools["music"] = Mock(side_effect=simulated_music)
        a.c["confirm"] = ["music"]
        a.c["auto_approve"] = True
        self.assertEqual(a.run("play sample on YouTube"), "Playback verified")
        a.ask.assert_not_called()
        self.assertNotIn("WAITING_FOR_APPROVAL", [key for key, _ in self.events])
        self.assertEqual(
            a.store.db.execute(
                "select detail from trace where state='AUTO_APPROVED'"
            ).fetchall(),
            [("",), ("",)],
        )
        a.c["disabled"] = ["music"]
        self.assertIsNone(a.run("play sample on YouTube"))
        a.tools["music"].assert_called_once()
        a.stop.set()
        with self.assertRaises(Cancelled):
            a.approve("stopped")
        a.stop.clear()
        a.c["disabled"] = []
        a.c["auto_approve"] = False
        self.assertIsNone(a.run("play sample on YouTube"))
        a.ask.assert_called_once()
        a.tools["music"].assert_called_once()

    def test_approval_denied(self):
        self.a.tools["chat"] = Mock()
        self.a.ask = lambda prompt: False
        self.a.run("message Rahul that I am outside")
        self.a.tools["chat"].assert_not_called()

    def test_supervised_delegation(self):
        a = self.a
        self.assertEqual(set(a.tools), set(a.supervisor.owners))
        with patch.object(a.brain, "ask", side_effect=AssertionError):
            self.assertIn("CPU", a.run("status then show memory"))
        self.assertEqual(
            [r.specialist for r in a.supervisor.reports], ["Information", "Memory"]
        )
        self.assertTrue(any(k == "TEAM" and "Reviewer" in s for k, s in self.events))

    def test_safe_search_recovery(self):
        a = self.a
        a.tools["find"] = Mock(
            side_effect=["No matches. Try fewer words.", "1. campus.txt"]
        )
        self.assertIn("campus.txt", a.run("find the campus"))
        self.assertEqual(a.tools["find"].call_args_list[-1].args, ("campus",))
        self.assertEqual(a.tools["find"].call_count, 2)
        a.tools["find"] = Mock(return_value="No matches. Try fewer words.")
        a.tools["open_file"] = Mock()
        self.assertIn("Stopped", a.run("find the campus then open result 1"))
        a.tools["find"].assert_called_once()
        a.tools["open_file"].assert_not_called()

    def test_summary_rejection(self):
        (self.root / "school.txt").write_text(
            "This entire draft should stay private.", encoding="utf8"
        )
        with patch.object(self.a.brain, "ask", return_value="invalid") as ask:
            result = self.a.run("summarize my latest school txt")
            self.assertEqual(ask.call_count, 2)
            self.assertIn("Summary unverified", result)
            self.assertNotIn("stay private", result)
            self.assertEqual(self.events[-1][0], "REVIEW")

    def test_supervised_cancel(self):
        def cancel(*args, **kwargs):
            self.a.stop.set()
            return "def demo(): return 1"

        with patch.object(self.a.brain, "ask", side_effect=cancel) as ask:
            self.assertIsNone(
                self.a.run("Write a Python function returning one and verify it")
            )
            ask.assert_called_once()
            self.assertEqual(self.events[-1][0], "CANCELLED")
            self.assertFalse(self.a.context)

    def test_supervised_stop(self):
        a = self.a
        a.tools["open_app"] = Mock(return_value="I couldn't find that app in Windows.")
        a.tools["input_control"] = Mock()
        with patch.object(
            a,
            "plan",
            return_value=[
                ["open_app", "Ghost"],
                ["input_control", "type", "sensitive"],
            ],
        ):
            self.assertIn("Stopped", a.run("open and type"))
            a.tools["open_app"].assert_called_once()
            a.tools["input_control"].assert_not_called()
            self.assertEqual(self.events[-1][0], "REVIEW")
            a.c["disabled"] = ["input_control"]
            self.assertIsNone(a.run("open and type"))
            a.tools["open_app"].assert_called_once()
        self.assertFalse(a.last)

    def test_supervised_documents(self):
        text = "The science fair opens on Friday at noon."
        (self.root / "campus.txt").write_text(text, encoding="utf8")
        a = self.a
        with patch.object(
            a.brain,
            "ask",
            side_effect=[
                '{"summary":"Wrong day","evidence":"Tuesday morning"}',
                '{"summary":"Friday at noon","evidence":"opens on Friday at noon."}',
            ],
        ) as model:
            out = a.run("summarize my latest campus txt")
            self.assertIn("Friday at noon", out, self.events)
            self.assertNotIn("Wrong day", out)
            self.assertEqual(model.call_count, 2)
            self.assertEqual(model.call_args.args[1], text)
            self.assertEqual(
                [r.specialist for r in a.supervisor.reports],
                ["Files", "Files", "Synthesis"],
            )
            self.assertNotIn(text, str(a.context))
            self.assertIn("No matches", a.run("summarize my latest nonexistent pdf"))
            self.assertEqual(model.call_count, 2)
            self.assertFalse(a.previous)

    def test_supervised_review(self):
        a = self.a
        fence = chr(96) * 3
        bad = fence + "python\ndef f(x):\n    return 0\n" + fence
        good = bad.replace("return 0", "return x")
        with patch.object(
            a.brain,
            "ask",
            side_effect=[bad, '{"verdict":"logic"}', good, '{"verdict":"pass"}'],
        ) as model:
            out = a.run(
                "Write a Python function to return its input and verify the solution"
            )
            self.assertIn(good, out, self.events)
            self.assertEqual(model.call_count, 4)
            self.assertIn("logic", model.call_args_list[2].args[0])
            self.assertIn("return 0", model.call_args_list[2].args[1])
            self.assertNotIn("return 0", str(a.context))
            self.assertFalse(model.call_args_list[0].kwargs["speak"])

    def test_review_cannot_add_actions(self):
        self.a.tools["open_app"] = Mock()
        with patch.object(
            self.a.brain,
            "ask",
            side_effect=[
                "def demo(): return 0",
                '{"steps":[["open_app","calculator"]]}',
            ],
        ) as ask:
            out = self.a.run(
                "Write a Python function returning zero and verify your code"
            )
            self.assertIn("Review incomplete", out)
            self.assertEqual(ask.call_count, 2)
            self.a.tools["open_app"].assert_not_called()

    def test_supervised_memory(self):
        a = self.a
        fence = chr(96) * 3
        broken = fence + "python\ndef invalid(:\n" + fence
        with patch.object(a.brain, "ask", return_value=broken) as model:
            self.assertIn(
                "Review incomplete",
                a.run("Write a Python program for a privateexample"),
            )
            self.assertEqual(model.call_count, 2)
        other = Agent(a.c, lambda *_: None)
        self.addCleanup(other.close)
        self.assertEqual(other.store.recent_issue("Coding", "answer"), "syntax")
        self.assertNotIn(
            "privateexample",
            str(other.store.db.execute("select * from agent_checks").fetchall()),
        )
        with patch.object(
            other.brain, "ask", return_value="def f(): return 1"
        ) as model:
            other.run("Write a Python function returning one")
            self.assertIn("syntactically", model.call_args.args[0])
            self.assertNotIn("privateexample", model.call_args.args[1])
        self.assertEqual(a.store.recent_issue("Coding", "answer"), "")

    def test_image_request_boundaries(self):
        from image_tools import Images

        images = Images(self.a)
        for prompt in (
            "generate an image of a dog",
            "Hey Siri, draw a dog",
            "/image a dog",
            "Create a picture of a dog",
        ):
            images.prepare(prompt)
            self.assertEqual(images.request, ["generate_image", "a dog"])
        for prompt in (
            "create a calculator in python",
            "type draw a cat",
            "open pictures",
        ):
            images.prepare(prompt)
            self.assertIsNone(images.request)
        self.a.c["disabled"] = ["generate_image"]
        with patch("image_tools.local_image") as generate:
            self.assertIsNone(self.a.run("draw a bird"))
            self.a.c["disabled"] = []
            with patch.object(
                self.a, "plan", return_value=[["generate_image", "a bird"]]
            ):
                self.assertIsNone(self.a.run("unrelated"))
            generate.assert_not_called()

    def test_attached_image(self):
        from image_tools import clean_image, png
        from PIL import Image

        im = Image.new("RGB", (256, 256), "blue")
        im.info["exif"] = b""
        picture = png(im)
        with self.assertRaises(ValueError):
            clean_image(b"invalid")
        with (
            patch("perception.read", return_value="Test sign"),
            patch.object(self.a.brain, "ask", return_value="Blue") as model,
        ):
            result = self.a.run("What color?", picture=picture, attached=True)
            self.assertIn("Test sign", result)
            self.assertTrue(model.call_args.kwargs["local_image"])
            self.assertIsNone(self.a.images.source)
            self.assertIsNone(self.a.chat_update)
            self.assertFalse(self.a.context)
            self.assertIn("Blue", self.a.run("what color is it", picture=picture))
            self.assertIsNone(self.a.run("describe this image"))
            self.assertEqual(model.call_count, 2)
            self.a.c["vision"] = False
            self.assertIn("Test sign", self.a.run("/analyze", picture=picture))
            self.assertEqual(model.call_count, 2)

    def test_local_image_profiles(self):
        from image_tools import QUALITY_FILE, QUALITY_SIZE, generation_args, image_mode

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "runtime").mkdir()
            (root / "runtime/sd-cli.exe").touch()
            (root / "sd-turbo.gguf").touch()
            args = root, "output.png", "prompt.txt", "vulkan0", 2
            self.assertEqual(image_mode({}, root), "fast")
            with self.assertRaises(ValueError):
                generation_args(*args, mode="quality")
            (root / QUALITY_FILE).touch()
            self.assertEqual(image_mode({}, root), "quality")
            self.assertEqual(image_mode({"image_quality": "fast"}, root), "fast")
            with self.assertRaises(ValueError):
                image_mode({"image_quality": "invalid"}, root)
            fast = generation_args(*args)
            quality = generation_args(*args, mode="quality")
            self.assertEqual(fast[fast.index("--steps") + 1], "2")
            self.assertEqual(quality[quality.index("--steps") + 1], "16")
            self.assertIn(str(root / QUALITY_FILE), quality)
            self.assertIn(str(QUALITY_SIZE), quality)
            self.assertIn("karras", quality)
            self.assertNotIn("karras", fast)
            with self.assertRaises(ValueError):
                generation_args(*args, mode="lightning")
            (root / "lightning.gguf").touch()
            self.assertEqual(image_mode({}, root), "lightning")
            self.assertEqual(image_mode({"image_quality": "quality"}, root), "quality")
            with self.assertRaisesRegex(ValueError, "decoder"):
                generation_args(*args, mode="lightning")
            (root / "fixedvae.safetensors").touch()
            xl = generation_args(*args, mode="lightning")
            self.assertEqual(xl[xl.index("--vae") + 1], str(root / "fixedvae.safetensors"))
            self.assertEqual(xl[xl.index("--steps") + 1], "4")
            self.assertEqual(xl[xl.index("--sampling-method") + 1], "euler")
            self.assertEqual(len(xl[xl.index("--sigmas") + 1].split(",")), 5)
            self.assertNotIn("-n", xl)

    def test_generated_image(self):
        from image_tools import QUALITY_SIZE, png
        from PIL import Image

        im = Image.new("RGB", (512, 512), "blue")
        im.paste("red", (0, 0, 128, 128))
        with patch("image_tools.local_image", return_value=png(im)) as create:
            self.assertIn("512", self.a.run("draw a sunset"))
            self.assertIsNotNone(self.a.images.output)
            self.assertFalse(self.a.context)
            create.return_value = png(im.resize((32, 32)))
            self.assertIsNone(self.a.run("draw another sunset"))
            self.assertIsNone(self.a.images.output)
            self.assertEqual(create.call_count, 2)
            self.a.c["image_quality"] = "quality"
            create.return_value = png(im.resize((QUALITY_SIZE, QUALITY_SIZE)))
            self.assertIn("DreamShaper 8", self.a.run("draw a forest"))
            self.assertEqual(create.call_args.args[-1], "quality")
            self.a.c["image_quality"] = "lightning"
            create.return_value = png(im.resize((1024, 1024)))
            self.assertIn("SDXL Lightning", self.a.run("draw a fox"))
            self.assertEqual(create.call_args.args[-1], "lightning")

    def test_paid_images_need_consent(self):
        self.a.c.update(image_generation="openai", auto_approve=True)
        self.a.ask = Mock(return_value=False)
        with (
            patch.dict(os.environ, OPENAI_API_KEY="example"),
            patch("image_tools.httpx.post") as post,
        ):
            self.assertIsNone(self.a.run("draw a mountain"))
            self.a.ask.assert_called_once()
            post.assert_not_called()
            self.assertEqual(self.events[-1][0], "CANCELLED")

    def test_timeout(self):
        self.a.c["timeout"] = 0.01
        self.a.tools["status"] = lambda: time.sleep(0.05) or "late"
        self.a.run("status then show memory")
        self.assertEqual("FAILED", self.events[-1][0])
        self.assertNotIn(("RUNNING", "2/2 · recall"), self.events)


if __name__ == "__main__":
    unittest.main(verbosity=2)
