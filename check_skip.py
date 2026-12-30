"""Test native accessibility on our own browser page. Never click in a user's session."""

import tempfile
from pathlib import Path
from unittest.mock import patch

import win32gui

import desktop
import perception
from agent import Agent
from store import settings


def test():
    with tempfile.TemporaryDirectory() as d, patch("browser.HOME", Path(d)):
        a = Agent(settings(), lambda k, v: print(k, v[:80]), lambda q: False)
        try:
            p = a.browser.current()
            p.set_content(
                """<title>NOVA skip test</title><video controls></video><button style='font:32px Arial' onclick="this.remove(); document.querySelector('p').textContent='Video resumed'">Skip ad</button><p>Ad playing</p>"""
            )
            p.bring_to_front()
            p.wait_for_timeout(700)
            h = desktop.target("NOVA skip test")
            assert perception.selected_browser() == h
            assert win32gui.GetWindowText(h).startswith("NOVA skip test")
            with patch("perception.selected_browser", return_value=h):
                assert a.run("click the skip add button")
                assert p.locator("p").inner_text() == "Video resumed"
                p.evaluate(
                    """document.body.innerHTML='<button disabled>Skip ad</button>'"""
                )
                assert a.run("skip ad") is None
                assert p.get_by_role("button").is_disabled()
        finally:
            a.close()


if __name__ == "__main__":
    test()
