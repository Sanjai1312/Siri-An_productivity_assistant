"""Non-browser regression using only an isolated Notepad file and Calculator."""

import subprocess
import tempfile
import time
import uuid
from pathlib import Path

import win32api
import win32con
import win32gui
from pywinauto import Desktop

import desktop
from agent import Agent
from store import settings


def run():
    if any(t == "Calculator" for t in desktop.windows().values()):
        raise RuntimeError("Close Calculator before this test.")
    marker = "NOVA-" + uuid.uuid4().hex[:10]
    folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    doc = Path(folder.name) / (marker + ".txt")
    doc.write_text("", "utf8")
    mouse = win32api.GetCursorPos()

    prompts = []

    def approve(prompt):
        prompts.append(prompt)
        print("Approval", ascii(prompt[:100]))
        return marker in prompt and ("ctrl+s" in prompt or "ctrl+w" in prompt)

    a = Agent(settings(), lambda k, v: print(k, ascii(v[:120]), flush=True), approve)
    calc = editor = None
    try:
        subprocess.Popen(["notepad.exe", str(doc)])
        for i in range(70):
            editors = [h for h, t in desktop.windows().items() if marker in t]
            if len(editors) == 1:
                break
            time.sleep(0.15)
        assert len(editors) == 1
        editor = editors[0]
        desktop.focus(editor)

        def send(text):
            assert marker in win32gui.GetWindowText(editor)
            assert a.run(text), text
            time.sleep(0.35)
            if win32gui.GetForegroundWindow() == editor:
                from pywinauto.uia_defines import IUIA

                field = IUIA().iuia.GetFocusedElement()
                print(
                    "Focused control:", field.CurrentControlType, field.CurrentClassName
                )

        send("type NOVA keyboard test")
        desktop.open_app("calculator")
        time.sleep(1)
        calc = desktop.target("Calculator")
        desktop.focus(calc)
        send("In Notepad, press Control A")
        assert win32gui.GetForegroundWindow() == editor
        send("type Working across Windows!")
        send("press Control S")
        time.sleep(0.7)
        assert doc.read_text("utf-8-sig") == "Working across Windows!"
        print("Verified Notepad saved the exact replacement text.")
        send("In Calculator, click Seven")
        root = Desktop(backend="uia").window(handle=calc)
        display = root.child_window(auto_id="CalculatorResults")
        assert display.window_text().endswith("7"), display.window_text()
        send("click here")
        assert display.window_text().endswith("77"), display.window_text()
        send("press backspace")
        assert display.window_text().endswith("7"), display.window_text()
        assert len(prompts) == 1 and "ctrl+s" in prompts[0], prompts
        print(
            "Verified Calculator display 7, 77, 7. Only Save prompted before cleanup."
        )
    finally:
        if calc and win32gui.GetWindowText(calc) == "Calculator":
            win32gui.PostMessage(calc, win32con.WM_CLOSE, 0, 0)
        if (
            editor
            and marker in win32gui.GetWindowText(editor)
            and not win32gui.GetWindowText(editor).startswith("*")
        ):
            desktop.focus(editor)
            if marker in win32gui.GetWindowText(editor):
                a.run("press control w")
        win32api.SetCursorPos(mouse)
        a.close()
        folder.cleanup()


if __name__ == "__main__":
    run()
