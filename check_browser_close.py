"""Close only disposable browser windows in isolated Opera GX contexts."""

import time
import uuid
from unittest.mock import patch

from playwright.sync_api import sync_playwright

import browser_windows as bw
import gx
from agent import Agent
from store import settings


def check():
    tag = uuid.uuid4().hex
    scan = bw.scan

    def disposable():
        return [w for w in scan() if tag in w.title and w.name == "Opera GX"]

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=str(gx.executable()), headless=False
        )
        try:
            pages = []
            for i in (1, 2):
                p = browser.new_page()
                p.set_content(f"<title>Disposable {tag} {i}</title><p>Close test</p>")
                pages.append(p)
            for _ in range(40):
                if len(disposable()) == 2:
                    break
                time.sleep(0.15)
            windows = disposable()
            assert len(windows) == 2, len(windows)
            a = Agent(settings(), lambda *_: None, lambda _: False)
            try:
                with patch.object(bw, "scan", side_effect=disposable):
                    assert "Which browser" in a.run("close the browser")
                    choices = a.window_close.pending
                    assert len(choices) == 2 and len(disposable()) == 2
                    print("Two GX windows, chooser requested. Neither closed.")
                    assert "Closed" in a.run("the second one")
                    assert disposable() == choices[:1]
                    print("Second window closed. First intact.")
                    assert "Closed" in a.run("close the browser")
                    assert not disposable()
                    print("Single window closed.")
                    assert "couldn't find" in a.run("close the browser")
            finally:
                a.close()
        finally:
            browser.close()


if __name__ == "__main__":
    check()
