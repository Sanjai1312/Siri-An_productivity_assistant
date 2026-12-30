"""Exercise the native GX tab switcher against a real, disposable website tabs."""

import tempfile
from pathlib import Path
from unittest.mock import patch

import desktop
from agent import Agent
from store import settings


def check(name="YouTube", url="https://www.youtube.com/"):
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
            q = a.browser.ctx.new_page()
            q.set_content("<title>Other tab test 912</title><p>Another tab</p>")
            q.bring_to_front()
            q.wait_for_timeout(1400)
            h = desktop.target("Other tab test 912")
            desktop.focus(h)
            n = len(a.browser.ctx.pages)
            with (
                patch("gx_tabs.windows", return_value=[h]),
                patch("gx.subprocess") as launch,
                patch("installed_apps.enumerate_apps", return_value={}),
                patch("installed_apps.scan", return_value=[]),
            ):
                for i in range(2):
                    response = a.run("Hey Siri, open " + name)
                    p.wait_for_timeout(500)
                    print(
                        "Visible",
                        p.evaluate("document.visibilityState"),
                        "preserved",
                        p.evaluate("window.siriMarker===42"),
                        "same count",
                        len(a.browser.ctx.pages) == n,
                    )
                    assert (
                        not launch.Popen.called
                        and response
                        and "existing" in response
                        and p.evaluate(
                            "document.visibilityState==='visible' && window.siriMarker===42"
                        )
                        and len(a.browser.ctx.pages) == n
                    )
                p.close()
                q.bring_to_front()
                q.wait_for_timeout(550)
                import gx_tabs

                assert gx_tabs.reuse(a, url) is None
                assert gx_tabs.reuse(a, "https://example.org/") is None
                print("Closed and missing tabs ignored.")
        finally:
            a.close()


if __name__ == "__main__":
    check()
    check("Example", "https://example.org/")
    check("Wikipedia", "https://en.wikipedia.org/wiki/Opera_(web_browser)")
