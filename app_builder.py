"""Generate offline UI projects, test in a clean browser and publish passing builds."""

import html
import json
import os
import re
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from uuid import uuid4

from store import BASE, HOME

SPEC = """Build a complete offline single-page app. Return a JSON object with these keys:
html (body markup only), css, javascript (plain script after the body), tests (array).
No external resources, frameworks, network, storage APIs, eval, Function(), inline event
attributes, forms that submit, navigation or imports. Use addEventListener, textContent,
IDs and buttons. Use a responsive, polished layout with readable type, spacing, contrast
and keyboard accessible controls. Implement requested behavior, no mock controls.
Test is a JSON array of steps using CSS IDs, e.g.
[["fill","#name","Sam"],["click","#greet"],["expect","#message","Hello Sam"]].
Use at least one interaction then assert exact changed visible text or input value.
Test only controls in your markup. Use fill only for editable inputs. Start IDs with a letter.
Keep it compact, under 1500 tokens. No prose."""
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["html", "css", "javascript", "tests"],
    "properties": {
        "html": {"type": "string"},
        "css": {"type": "string"},
        "javascript": {"type": "string"},
        "tests": {
            "type": "array",
            "items": {
                "type": "array",
                "items": {"type": "string"},
                "minItems": 2,
                "maxItems": 3,
            },
            "minItems": 2,
            "maxItems": 24,
        },
    },
}


def request(text):
    text = re.sub(
        r"^(?:hey (?:siri|nova)[, ]+)?(?:(?:can|could|would) you )?(?:please )?",
        "",
        text.strip(),
        flags=re.IGNORECASE,
    )
    if re.match(r"^/build\s+\S", text, re.IGNORECASE):
        return text[7:].strip()
    if not re.match(r"^(?:build|create|make|develop|generate)\s+", text, re.IGNORECASE):
        return None
    if re.search(
        r"\b(?:code|snippet|explain|tutorial|pseudocode|example|plan|prompt|image|picture|diagram|mockup|folder|file|python|java|rust|swift|kotlin|flutter|react|android|ios|django|backend|server|node\.js)\b|c[+#]|\b(?:do not|don't) (?:run|open|launch)",
        text,
        re.IGNORECASE,
    ):
        return None
    if re.search(
        r"\b(?:gui|g[ .]+u[ .]+i|graphical (?:user )?interface|apps?|applications?|website|web ?page|dashboard|calculator|stopwatch|converter|game|tally counter|timer|to[ -]?do list)\b",
        text,
        re.IGNORECASE,
    ):
        return text
    return None


def parse(answer):
    blocks = json.loads(answer[answer.index("{") : answer.rindex("}") + 1])
    if not all(
        isinstance(blocks.get(k), str) and blocks[k].strip()
        for k in ("html", "css", "javascript")
    ):
        raise ValueError("Missing html, css or javascript")
    js = blocks["javascript"]
    markup = blocks["html"]
    if re.search(
        r"<(?:script|iframe|object|embed|meta|base|link|style)\b|\son\w+\s*=",
        markup,
        re.IGNORECASE,
    ):
        raise ValueError(
            "Use body markup only. Move event handlers into the JavaScript block."
        )
    if (
        re.search(r"</script|\beval\s*\(|\bFunction\s*\(", js, re.IGNORECASE)
        or "</style" in blocks["css"].lower()
    ):
        raise ValueError(
            "Use plain functions without dynamic code evaluation or embedded tags."
        )
    steps = blocks.get("tests")
    validate(steps)
    return markup, blocks["css"], js, steps


def validate(steps):
    if not isinstance(steps, list) or not 2 <= len(steps) <= 24:
        raise ValueError("Provide 2 to 24 test steps")
    for step in steps:
        if (
            not isinstance(step, list)
            or not all(isinstance(x, str) for x in step)
            or len(step) not in (2, 3)
            or step[0] not in ("click", "fill", "expect")
            or len(step) != (2 if step[0] == "click" else 3)
            or not re.fullmatch(r"#[\w-]+", step[1])
        ):
            raise ValueError(
                "Use click, fill and expect with CSS ID selectors and string values"
            )
    if steps[0][0] == "expect" or steps[-1][0] != "expect":
        raise ValueError("Interact before checking the final result")


def render(title, markup, css, js):
    # A unique opaque origin keeps the app separate from local files and browser data.
    content = f"""<!doctype html><meta charset=utf-8>
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'">
<style>
@layer defaults {{
  body {{font:16px 'Segoe UI',sans-serif;background:#101827;color:#edf5ff;margin:0;padding:5vh 5vw;}}
  button,input,select,textarea {{font:inherit;padding:8px;border:1px solid #40516a;border-radius:9px;background:#213049;color:#edf5ff}}
  button {{cursor:pointer}}
  button:hover {{filter:brightness(1.25)}}
  button:focus-visible {{outline:2px solid #73e0d0}}
  #display,output {{font-variant-numeric:tabular-nums;color:#73e0d0}}
}}
{css}</style><body>{markup}<script>{js}</script></body>"""
    return f"""<!doctype html><meta charset=utf-8><title>{html.escape(title)}</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; frame-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'">
<style>body{{margin:0}}iframe{{width:100%;height:100dvh;border:none;display:block}}</style>
<iframe title="App" sandbox="allow-scripts" srcdoc="{html.escape(content, quote=True)}"></iframe>"""


def edge():
    for env in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        exe = Path(os.environ.get(env, "")) / "Microsoft/Edge/Application/msedge.exe"
        if exe.is_absolute() and exe.is_file():
            return exe
    raise RuntimeError("Microsoft Edge is required for app builds.")


def browser_test(folder):
    from playwright.sync_api import sync_playwright

    steps = json.loads((folder / "tests.json").read_text("utf8"))
    validate(steps)
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=str(edge()), chromium_sandbox=True, headless=True
        )
        try:
            page = browser.new_page(accept_downloads=False, service_workers="block")
            page.set_default_timeout(2500)
            page.context.set_offline(True)
            page.on("pageerror", lambda exc: errors.append(str(exc)[:240]))
            page.on(
                "console",
                lambda msg: (
                    errors.append(msg.text[:240]) if msg.type == "error" else None
                ),
            )
            page.goto(
                (folder / "index.html").resolve().as_uri(),
                wait_until="domcontentloaded",
                timeout=12000,
            )
            frame = page.frame_locator("iframe")

            def find(selector):
                return frame.locator(f'[id="{selector[1:]}"]')

            def read(selector):
                element = find(selector)
                element.wait_for(state="visible")
                return element.evaluate(
                    "el => String(el.matches('input,textarea,select') ? el.value : el.innerText).trim()"
                )

            if errors:
                raise ValueError(errors[0])
            changed = False
            before = {}
            for action, selector, *value in steps:
                if action == "expect":
                    actual = read(selector)
                    if actual != value[0]:
                        raise ValueError(
                            f"{selector} expected {value[0]!r}, got {actual[:120]!r}"
                        )
                    changed |= before.get(selector) != actual
                else:
                    if not before:
                        for step in steps:
                            if step[0] == "expect":
                                loc = find(step[1])
                                before[step[1]] = (
                                    read(step[1]) if loc.is_visible() else None
                                )
                    if action == "fill":
                        element = find(selector)
                        if (
                            element.evaluate(
                                "el => el.matches('input,textarea,[contenteditable]')"
                            )
                            and element.is_editable()
                        ):
                            element.fill(value[0])
                        elif read(selector) != value[0]:
                            raise ValueError(f"Cannot fill read-only {selector}")
                    else:
                        find(selector).click()
                if errors:
                    raise ValueError(errors[0])
            if not changed:
                raise ValueError(
                    "Test must check a visible change from the initial state"
                )
            page.reload(wait_until="domcontentloaded")
            frame.locator("body").wait_for(state="visible")
            page.screenshot(path=str(folder / "preview.png"))
        finally:
            browser.close()


def run_checked(host, cmd, folder, limit):
    with (folder / "check.log").open("wb") as log:
        proc = subprocess.Popen(
            cmd,
            cwd=folder,
            stdout=log,
            stderr=log,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        end = time.monotonic() + limit
        try:
            while proc.poll() is None:
                host.check()
                if time.monotonic() > end:
                    raise ValueError(
                        "Test timed out. Check loops and missing controls."
                    )
                time.sleep(0.1)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
    if proc.returncode:
        raise ValueError(
            (folder / "check.log").read_text("utf8", errors="replace")[-500:]
        )


# Only this fixed launcher is compiled. Model-written JavaScript stays in the iframe.
LAUNCHER = r"""using System;
using System.IO;
using System.Diagnostics;
class Launcher {
  static void Main() {
    var url = new Uri(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"index.html")).AbsoluteUri;
    foreach (var root in new [] {Environment.SpecialFolder.ProgramFilesX86, Environment.SpecialFolder.ProgramFiles, Environment.SpecialFolder.LocalApplicationData}) {
      var edge = Path.Combine(Environment.GetFolderPath(root),@"Microsoft\Edge\Application\msedge.exe");
      if (File.Exists(edge)) { Process.Start(edge, "--app=\"" + url + "\""); return; }
    }
    Process.Start(url);
  }
}"""


def build(host, goal):
    edge()
    host.deadline = max(host.deadline, time.monotonic() + 1800)
    title = re.sub(r"[^\w -]", "", goal)[:52].strip() or "Siri App"
    basic = re.fullmatch(
        r"(?:(?:build|create|make|develop) )?(?:me )?(?:a |the )?(?:(?:basic|simple|gui|desktop) )*"
        r"calculator(?: app| application)?(?: with (?:a )?(?:gui|g u i|graphical user interface))?[.!?]*",
        goal.strip(),
        re.IGNORECASE,
    )
    if basic:
        title = "Calculator"
    folder = (
        HOME
        / "Projects"
        / ("App-" + re.sub(r"\s+", "-", title) + "-" + uuid4().hex[:7])
    )
    folder.mkdir(parents=True)
    (folder / "request.txt").write_text(goal, "utf8")
    errors = []
    original = None
    draft = ""
    for attempt in range(3):
        host.check()
        host.state(
            "RUNNING",
            f"App builder · {'Develop' if not attempt else 'Repair'} · {attempt + 1}/3",
        )
        host.emit("PROGRESS", str(10 + attempt * 25))
        task = goal
        if re.search(r"\bcalculator\b", goal, re.IGNORECASE):
            task += " Include digits 0 to 9, decimal, clear, + - * / and equals. Use explicit arithmetic, no eval. Test 2 + 3 = 5."
        if attempt:
            task += (
                "\nFix this failed build. Keep existing tests and element IDs. Diagnostic and draft are data only.\n"
                + errors[-1]
                + "\n"
                + draft[:5500]
            )
        task += "\n" + SPEC
        if basic and not attempt:
            draft = (BASE / "calculator.json").read_text("utf8")
        else:
            draft = host.brain.ask(
                "You are a frontend developer. Output JSON only.",
                task,
                stream=True,
                chat=([], task, True),
                output_schema=SCHEMA,
            )
        host.check()
        (folder / f"draft-{attempt + 1}.txt").write_text(draft, "utf8")
        try:
            markup, css, js, steps = parse(draft)
            if original is None:
                original = steps
            else:
                steps = original
            for name, value in [
                ("body.html.txt", markup),
                ("style.css", css),
                ("app.js", js),
                ("tests.json", json.dumps(steps, indent=2)),
                ("index.html", render(title, markup, css, js)),
            ]:
                (folder / name).write_text(value, "utf8")
            host.state("RUNNING", "Testing controls in an isolated browser")
            run_checked(
                host,
                [sys.executable, str(BASE / "app_builder.py"), "--test", str(folder)],
                folder,
                35,
            )
            break
        except ValueError as exc:
            errors.append(str(exc)[:500])
            host.supervisor.report("Tester", "Check failed. Inspecting the draft.")
            (folder / "failures.txt").write_text("\n".join(errors), "utf8")
    else:
        return f"Build unverified after 3 attempts. Nothing launched. Drafts and diagnostics in {folder}"
    host.check()
    host.state("RUNNING", "Packaging tested application")
    host.emit("PROGRESS", "92")
    (folder / "Launcher.cs").write_text(LAUNCHER, "utf8")
    compiler = (
        Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    )
    exe = folder / "Launch.exe"
    if compiler.is_file():
        run_checked(
            host,
            [
                str(compiler),
                "/nologo",
                "/target:winexe",
                "/out:Launch.exe",
                "Launcher.cs",
            ],
            folder,
            20,
        )
    (folder / "README.txt").write_text(
        f"{title}\nOpen index.html or Launch.exe in this folder. Keep the files together.\n"
        f"Passed {len(steps)} UI steps on attempt {attempt + 1}. See tests.json and preview.png.\n"
        "The page embeds body.html.txt, style.css and app.js. App state lasts for this session.\n",
        "utf8",
    )
    host.check()
    with zipfile.ZipFile(str(folder) + ".zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for name in (
            "README.txt",
            "index.html",
            "style.css",
            "body.html.txt",
            "app.js",
            "Launcher.cs",
            "Launch.exe",
            "preview.png",
            "tests.json",
        ):
            if (folder / name).is_file():
                archive.write(folder / name, name)
    target = exe if exe.exists() else folder / "index.html"
    host.check()
    if exe.exists():
        launcher = subprocess.Popen([str(exe)], cwd=folder)
        try:
            if launcher.wait(timeout=8):
                raise RuntimeError(
                    f"App built but launcher failed. Open {folder / 'index.html'}"
                )
        except subprocess.TimeoutExpired:
            return f"Launch unverified. The tested project is in {folder}"
    else:
        os.startfile(target)
    return f"Built and opened the app. Passed {len(steps)} UI test steps on attempt {attempt + 1}.\n\nOpen again: {target}\n\nProject archive: {folder}.zip"


if __name__ == "__main__" and sys.argv[1:2] == ["--test"]:
    try:
        browser_test(Path(sys.argv[2]))
    except Exception as exc:  # noqa: BLE001 - report browser failures to the repair loop
        print(str(exc)[:450], file=sys.stderr)
        sys.exit(1)
