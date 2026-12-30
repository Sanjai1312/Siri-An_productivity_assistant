"""Exercise the native GX tab switcher against a real, disposable YouTube tab."""

import tempfile
from pathlib import Path
from unittest.mock import patch

import desktop
from agent import Agent
from store import settings


def check():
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
            p.goto(
                "https://www.youtube.com/", wait_until="domcontentloaded", timeout=35000
            )
            p.evaluate("window.siriMarker=42")
            second=a.browser.ctx.new_page()
            second.goto("https://www.youtube.com/",wait_until="domcontentloaded",timeout=35000)
            p.evaluate("document.title='Original Test - YouTube'")
            second.evaluate("document.title='Second Test - YouTube'")
            q = a.browser.ctx.new_page()
            q.set_content("<title>Other tab test 912</title><p>Another tab</p>")
            q.bring_to_front()
            q.wait_for_timeout(1400)
            h = desktop.target("Other tab test 912")
            desktop.focus(h)
            import pyautogui as keys,win32gui as gui,gx_tabs,inputs,time,perception
            keys.hotkey("ctrl","space")
            time.sleep(.6)
            panel=gx_tabs.popup(h)
            assert panel
            inputs.key_text(a,panel,'youtube.com')
            time.sleep(.6)
            im,rect=perception.frame(panel)
            lines=gx_tabs.rows(im)
            print(im.size,lines)
            x,y=gx_tabs.result(lines,'youtube.com',im.width)
            inputs.check(a,panel)
            keys.moveTo(rect[0]+x,rect[1]+y+57)
            time.sleep(.35)
            lines=gx_tabs.rows(perception.frame(panel)[0])
            print("hover",lines)
            for s,(l,t,r,b) in lines:
                if s=="x" and t>150:
                    inputs.check(a,panel)
                    keys.click(rect[0]+(l+r)//2,rect[1]+(t+b)//2)
                    break
            q.wait_for_timeout(750)
            print("middle click",len(a.browser.ctx.pages),p.is_closed(),second.is_closed(),gui.GetForegroundWindow()==panel)
            if gui.GetForegroundWindow()==panel:
                print(gx_tabs.rows(perception.frame(panel)[0]))
        finally:a.close()
check()
