"""Exercise the native GX tab switcher against a disposable tabs."""

import tempfile
from pathlib import Path
from unittest.mock import patch

import desktop
from agent import Agent
from store import settings


def check(site="YouTube", url="https://www.youtube.com/"):
    with (
        tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d,
        patch("browser.HOME", Path(d)),
    ):
        a = Agent(
            settings(),
            lambda k, v: (
                print(k, ascii(v)[:145], flush=True)
                if k in ("FAILED", "COMPLETED")
                else None
            ),
            lambda _: False,
        )
        try:
            p = a.browser.current()
            p.goto(url, wait_until="domcontentloaded", timeout=35000)
            p.evaluate("window.siriMarker=42")
            second = a.browser.ctx.new_page()
            second.goto(url, wait_until="domcontentloaded", timeout=35000)
            p.evaluate("document.title='Original Test - Test page'")
            second.evaluate("document.title='Second Test - Test page'")
            q = a.browser.ctx.new_page()
            q.set_content("<title>Other tab test 912</title><p>Another tab</p>")
            q.bring_to_front()
            q.wait_for_timeout(1400)
            h = desktop.target("Other tab test 912")
            desktop.focus(h)
            with (
                patch("gx_tabs.windows", return_value=[h]),
                patch(
                    "browser_windows.gui.PostMessage",
                    side_effect=AssertionError("Window close not permitted"),
                ),
            ):

                def run(cmd):
                    result = a.run(cmd)
                    print(cmd, result, flush=True)
                    q.wait_for_timeout(450)
                    return result

                initial = len(a.browser.ctx.pages)
                run("Hey Siri, close " + site)
                assert (
                    len(a.tab_close.pending) == 2
                    and len(a.browser.ctx.pages) == initial
                )
                print("Titles", [t.title for t in a.tab_close.pending])
                run("the second one")
                assert second.is_closed() and not p.is_closed() and not q.is_closed()
                run(f"close the {site} tab")
                assert p.is_closed() and not q.is_closed()
                assert "No open" in run("close " + site)
                assert (
                    len(a.browser.ctx.pages) == initial - 2
                    and q.evaluate("document.visibilityState") == "visible"
                )
                print(
                    "Verified selected tab, single tab and no-match. Unrelated page preserved."
                )
        finally:
            a.close()


if __name__ == "__main__":
    check()
    check("Wikipedia", "https://www.wikipedia.org/")
