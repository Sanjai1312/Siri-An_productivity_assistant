"""Physical input test confined to a disposable GX window with local content."""

import tempfile
from pathlib import Path
from unittest.mock import patch

import win32api
import win32gui

import desktop
import gx
import inputs
from agent import Agent
from store import settings


def check():
    previous = win32api.GetCursorPos()
    with (
        tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d,
        patch("browser.HOME", Path(d)),
    ):
        c = settings()
        c.update(browser="opera_gx", history=False, regular_gx=False)
        prompts = []
        a = Agent(
            c,
            lambda k, v: print(k, ascii(v[:115]), flush=True),
            lambda q: prompts.append(q) or False,
        )
        try:
            p = a.browser.current()
            p.set_content("""<title>NOVA physical test</title>
            <style>body{min-height:2400px}button,input{font-size:28px}button{margin:18px}</style>
            <button onclick="document.body.dataset.clicked='yes';document.querySelector('input').focus()">Start typing</button><input aria-label="Sample field"><button onclick="document.body.dataset.sent='yes'">Send</button><hr>
            <script>document.addEventListener('keydown',e=>{if(e.ctrlKey&&e.key==='a')document.body.dataset.selected='yes'});</script>""")
            p.bring_to_front()
            p.wait_for_timeout(900)
            h = desktop.target("NOVA physical test")
            assert gx.matches(h)
            desktop.focus(h)

            def run(text):
                assert win32gui.GetForegroundWindow() == h
                assert inputs.target("current") == h
                assert a.run(text), text
                p.wait_for_timeout(260)

            run("click Start typing")
            assert p.locator("body").get_attribute("data-clicked") == "yes"
            run("type Hello GX, then test 42! Ω")
            assert p.locator("input").input_value() == "Hello GX, then test 42! Ω"
            run("in opera gx press control a")
            assert p.locator("body").get_attribute("data-selected") == "yes"
            run("type Replacement")
            assert p.locator("input").input_value() == "Replacement"
            assert not prompts, prompts
            assert a.run("press enter") is None
            assert a.run("click Send") is None
            assert len(prompts) == 2, prompts
            assert "enter" in prompts[0] and "Send" in prompts[1]
            assert p.locator("body").get_attribute("data-sent") is None
            print("Enter and Send each prompted once and were cancelled.")
            x, y = win32api.GetCursorPos()
            run("move the cursor right 12")
            assert win32api.GetCursorPos() == (x + 12, y)
            run("scroll down 4")
            p.wait_for_timeout(500)
            assert p.evaluate("window.scrollY") > 0
            print("Verified physical Opera GX inputs.")
        finally:
            a.close()
            win32api.SetCursorPos(previous)


if __name__ == "__main__":
    check()
