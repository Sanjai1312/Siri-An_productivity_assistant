"""Opt-in live playback regression. No ad insertion or playback manipulation."""

import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import desktop
import perception
from agent import Agent
from store import settings


def state(p):
    return p.evaluate("""() => {
        let root=document.querySelector('#movie_player'), v=root?.querySelector('video');
        let visible=e=>e.getClientRects().length && getComputedStyle(e).visibility==='visible';
        let buttons=[...(root?.querySelectorAll('button,[role=button]')||[])].filter(visible)
          .map(e=>[e.getAttribute('aria-label'),e.innerText,e.disabled,e.className])
          .filter(r=>/skip/i.test(r.join(' ')));
        return {ad:!!root?.classList.contains('ad-showing'),t:v?.currentTime,playing:!!v&&!v.paused&&!v.ended, audible:!!v&&!v.muted&&v.volume>0,
          error:root?.querySelector('.ytp-error')?.innerText?.slice(0,150), buttons};
    }""")


def request_by_voice(p):
    import win32com.client
    from pycaw.pycaw import AudioUtilities
    from pywinauto import Desktop

    w = Desktop(backend="uia").window(title="Siri")

    def live():
        return [e.window_text() for e in w.descendants() if e.is_visible()]

    if "Listening for hey siri" not in live():
        raise RuntimeError("Listener is not ready")
    assert not AudioUtilities.GetSpeakers().EndpointVolume.GetMute()
    voice = win32com.client.Dispatch("SAPI.SpVoice")
    voice.Volume = 95
    voice.Speak("Hey Siri", 16)
    end = time.monotonic() + 4
    while not any(t.startswith("Recording") for t in live()):
        if time.monotonic() > end:
            print("Wake missed")
            return False
        p.wait_for_timeout(100)
    if not state(p)["ad"]:
        return False
    print("Wake detected, issuing spoken command during ad", state(p))
    voice.Speak("Click the skip ad button.", 16)
    end = time.monotonic() + 14
    while time.monotonic() < end:
        p.wait_for_timeout(200)
        if p.evaluate("window.novaObservedClick"):
            return True
        if not state(p)["ad"]:
            break
    print("No click observed")
    return False


def run(ids):
    with tempfile.TemporaryDirectory() as profile, patch("browser.HOME", Path(profile)):
        a = Agent(
            settings(), lambda k, v: print(k, v[:180], flush=True), lambda _: False
        )
        try:
            for vid in ids:
                p = a.browser.current()
                a.browser.visit("https://www.youtube.com/watch?v=" + vid, new=False)
                p.bring_to_front()
                print(p.title(), flush=True)
                end = time.monotonic() + 36
                last = None
                started = False
                while time.monotonic() < end:
                    p.wait_for_timeout(400)
                    st = state(p)
                    key = st["ad"], st["playing"], str(st["buttons"]), st.get("error")
                    if key != last:
                        print(st, flush=True)
                        last = key
                    if st.get("error"):
                        break
                    if (
                        not started
                        and not st["playing"]
                        and p.locator(".ytp-large-play-button:visible").count() == 1
                    ):
                        p.locator(".ytp-large-play-button:visible").click(timeout=2200)
                        started = True
                    if (
                        st["ad"]
                        and st["playing"]
                        and any(not x[2] and (x[0] or x[1]) for x in st["buttons"])
                    ):
                        h = perception.selected_browser()
                        if p.title().split(" - YouTube")[
                            0
                        ] not in desktop.gui.GetWindowText(h):
                            raise RuntimeError("Test player not selected")
                        desktop.focus(h)
                        p.evaluate("""() => {
                          window.novaObservedClick=null;
                          document.addEventListener('click',e=>{
                            const el=e.target.closest('.ytp-skip-ad-button, .ytp-ad-skip-button, .ytp-ad-skip-button-modern');
                            if(el) window.novaObservedClick={label:el.innerText,trusted:e.isTrusted,time:document.querySelector('#movie_player video')?.currentTime};
                          },true);
                        }""")
                        result = (
                            request_by_voice(p)
                            if "--voice" in sys.argv
                            else a.run("click the skip ad button")
                        )
                        click = p.evaluate("window.novaObservedClick")
                        print("Click event", click)
                        p.wait_for_timeout(1500)
                        first = state(p)
                        p.wait_for_timeout(1800)
                        after = state(p)
                        print("After", first, after, flush=True)
                        if (
                            result
                            and click
                            and click["trusted"]
                            and not first["ad"]
                            and not after["ad"]
                            and after["playing"]
                            and after["t"] > first["t"]
                        ):
                            print("VERIFIED")
                            return
                        break
                    if not st["ad"] and st.get("t", 0) > 10:
                        break
                print("Final", state(p), flush=True)
            raise SystemExit("No verified live skip")
        finally:
            a.close()


if __name__ == "__main__":
    run([x for x in sys.argv[1:] if x != "--voice"] or ["MFzDaBzBlL0", "evQsOFQju08"])
