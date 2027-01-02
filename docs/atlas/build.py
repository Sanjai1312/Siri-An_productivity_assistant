"""Build the local code atlas with Python 3.11. Use --public DIR for the Git snapshot."""

from pathlib import Path
import ast, json, subprocess, argparse


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--public", type=Path, help="Write a Git-only export into this staging directory")
args = parser.parse_args()
here = Path(__file__).resolve().parent
root = here.parents[1]
tracked = set(
    subprocess.check_output(
        ["git", "ls-files", "*.py"], cwd=root, text=True
    ).splitlines()
)
files = sorted(
    [
        *root.glob("*.py"),
        *(root / "installer").glob("*.py"),
        *(root / "verification").rglob("*.py"),
    ]
)
roles = {}
groups = []
for line in (here / "modules.txt").read_text("utf-8-sig").splitlines():
    if line.startswith("@ "):
        groups.append(line[2:])
    elif line:
        k, t, d = line.split("|")
        roles[k] = (len(groups) - 1, t, d)
data = {}
trees = {}
edges = []
tools = []
for p in files:
    path = p.relative_to(root).as_posix()
    if args.public and path not in tracked:
        continue
    key = path[:-3]
    src = p.read_text("utf-8-sig")
    tree = trees[key] = ast.parse(src)
    g, title, desc = roles.get(
        key,
        (
            len(groups) - 1,
            p.stem.removeprefix("check_").replace("_", " ").capitalize(),
            ast.get_docstring(tree),
        ),
    )
    assert desc, key
    defs = []
    for n in tree.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            defs.append([n.name, n.lineno, n.end_lineno])
            if isinstance(n, ast.ClassDef):
                defs.extend(
                    [n.name + "." + m.name, m.lineno, m.end_lineno]
                    for m in n.body
                    if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))
                )
    data[key] = dict(
        path=path,
        group=g,
        title=title,
        desc=desc,
        lines=src.splitlines(),
        defs=defs,
        external=[],
        local=path not in tracked,
    )


def add(a, b, k, ln, label):
    if a != b and b in data:
        edges.append([a, b, k, ln, label])


for key, t in trees.items():
    aliases = {}
    external = set()
    for n in sorted(ast.walk(t), key=lambda x: getattr(x, "lineno", 0)):
        if isinstance(n, (ast.ImportFrom, ast.Import)):
            for alias in n.names:
                mod = (getattr(n, "module", None) or alias.name).split(".")[0]
                if mod not in data:
                    external.add(mod)
                    continue
                aliases[alias.asname or alias.name] = (
                    mod,
                    alias.name if isinstance(n, ast.ImportFrom) else "",
                )
                add(key, mod, "import", n.lineno, alias.name)
    data[key]["external"] = sorted(external)
    objects = {
        "main": {
            "self.agent": "agent",
            "self.agent.brain": "brain",
            "self.voice": "voice",
            "self.orb": "voice_orb",
            "self.chats": "chats",
            "self.db": "store",
            "self.keypad": "keypad",
        },
        "agent": {
            "self.supervisor": "supervisor",
            "self.images": "image_tools",
            "self.browser": "browser",
            "self.library": "library",
            "self.store": "store",
            "self.launcher": "installed_apps",
            "self.brain": "brain",
            "self.window_close": "browser_windows",
            "self.tab_close": "close_tabs",
            "self.topic": "conversation",
        },
        "supervisor": {"self.host":"agent","host":"agent","self.reviewer":"specialists","self.responder":"specialists","actor":"specialists","host.store":"store","self.host.brain":"brain"},
        "specialists": {"host":"agent","team":"supervisor","host.brain":"brain","host.store":"store","host.supervisor":"supervisor"},
        "voice": {"self.owner": "speaker", "self.tiny": "tiny_asr"},
    }.get(key, {})
    for n in ast.walk(t):
        if isinstance(n, ast.Call):
            fn = ast.unparse(n.func)
            parts = fn.split(".")
            if parts[0] in aliases and len(parts) <= 2:
                dest, name = aliases[parts[0]]
                add(
                    key,
                    dest,
                    "call",
                    n.lineno,
                    ".".join(filter(None, [name, *parts[1:]])) + "()",
                )
            elif "." in fn and data[key]["group"] != len(groups) - 1:
                owner, method = fn.rsplit(".", 1)
                dest = objects.get(owner)
                if owner in ("a", "self.a", "agent") and method in (
                    "check",
                    "state",
                    "execute",
                    "approve",
                    "validate",
                ):
                    dest = "agent"
                if owner in ("a.brain", "self.a.brain", "agent.brain"):
                    dest = "brain"
                if owner in ("a.store", "self.a.store", "agent.store"):
                    dest = "store"
                if dest and any(
                    d[0].split(".")[-1] == method for d in data[dest]["defs"]
                ):
                    add(key, dest, "call", n.lineno, fn + "()")
                if (
                    method == "emit"
                    and key in ("voice", "brain", "agent", "browser", "library", "supervisor")
                    and n.args
                ):
                    add(
                        key,
                        "main",
                        "signal",
                        n.lineno,
                        ast.unparse(n.args[0]).strip("'")
                        + " → Dashboard.event_received",
                    )
        if (
            key == "agent"
            and isinstance(n, ast.Assign)
            and ast.unparse(n.targets[0]) == "self.tools"
        ):
            for name, expr in zip(n.value.keys, n.value.values):
                handler = ast.unparse(expr)
                call = expr.body if isinstance(expr, ast.Lambda) else expr
                target = ast.unparse(call.func if isinstance(call, ast.Call) else call)
                prefix = target.rsplit(".", 1)[0]
                dest = {
                    "b": "browser",
                    "s": "store",
                    "l": "library",
                    "self": "agent",
                    "self.brain": "brain",
                    "self.launcher": "installed_apps",
                    "self.images": "image_tools",
                }.get(prefix, aliases.get(prefix, ("agent",))[0])
                add(key, dest, "tool", name.lineno, name.value + " → " + target)
                tools.append([name.value, dest, handler, name.lineno, target])


def line(key, needle):
    for i, s in enumerate(data[key]["lines"], 1):
        if needle in s and (not needle.startswith(" ") or s.startswith(needle)):
            return i
    raise ValueError(f"Update source anchor in {key}: {needle}")


for a, b, token, label in [
    ("agent", "main", "self.ask(mask_keys", "Approval callback → Dashboard.ask"),
    ("research", "agent", "host.mcp(", "Call the research MCP tool through the host"),
    ("install_memory", "work_files", "onnx/model_quantized.onnx", "Encoder weights on disk"),
    ("install_qwen3", "brain", "Q8_0.gguf", "Optional local model on disk"),
    ("calendar_reminders", "reminder_banner", "self.notify(heading", "Floating notification callback"),
    ("calendar_reminders", "voice", "self.announce(", "Spoken reminder callback"),
    ("integrations", "rag_server", "rag_server.py", "Research MCP subprocess"),
    ("integrations", "server", "server.py", "MCP subprocess · stdio"),
    (
        "installer/build",
        "installer/provision",
        '"provision.py"',
        "Setup payload → provision.py",
    ),
    ("installer/provision", "main", "import main", "Runtime import smoke check"),
    ("main", "voice", "self.voice.start()", "Listener and speech threads"),
    ("install_tinyasr", "tiny_asr", "tinyasr_models.json", "Model packs on disk"),
    ("main", "agent", "self.jobs.put(", "Job queue → worker → Agent.run"),
    (
        "main",
        "voice",
        "self.voice.say(self.answer_stream)",
        "Queue of streamed speech chunks",
    ),
    (
        "check_listener",
        "voice",
        'voice.Speak("Hey Siri"',
        "Acoustic test via speakers and microphone",
    ),
    ("check_wake_overlay", "voice", 'speech.Speak("Hey Siri"', "Acoustic wake test"),
    (
        "check_wake_overlay",
        "voice_orb",
        "gui.FindWindow",
        "Observe the floating window via Win32",
    ),
]:
    if a in data and b in data:
        add(a, b, "bridge", line(a, token), label)

flows = []
for row in (here / "flows.txt").read_text("utf-8-sig").splitlines():
    if not row:
        continue
    if row.startswith("@"):
        title, subtitle = row[1:].split("|")
        flows.append(dict(title=title, subtitle=subtitle, steps=[]))
    else:
        a, token, body = row.split("|")
        pos = line(a, token)
        fn = next(
            (d[0] for d in reversed(data[a]["defs"]) if d[1] <= pos <= d[2]), token
        )
        flows[-1]["steps"].append([a, pos, fn, body])

if args.public:
    data = {k: f for k, f in data.items() if not f["local"]}
    edges = [e for e in edges if e[0] in data and e[1] in data]
    for f in data.values():
        source = subprocess.check_output(["git", "show", "HEAD:" + f["path"]], cwd=root)
        if source.decode("utf-8-sig").splitlines() != f["lines"]:
            raise ValueError("Unpublished changes in " + f["path"])
assert len(tools) > 35
edges.sort(key=lambda e: (e[0], e[1], e[3]))
payload = json.dumps(
    dict(
        files=data,
        groups=groups,
        edges=edges,
        tools=tools,
        flows=flows,
        rev=subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], cwd=root, text=True
        ).strip(),
    ),
    ensure_ascii=False,
    separators=(",", ":"),
).replace("<", r"\u003c")
html = (
    (here / "template.html")
    .read_text("utf-8-sig")
    .replace("/*STYLES*/", (here / "style.css").read_text("utf-8-sig"))
    .replace("/*APP*/", (here / "app.js").read_text("utf-8-sig"))
    .replace("/*FLOW*/", (here / "flow.js").read_text("utf-8-sig"))
    .replace("/*CHART*/", (here / "chart.css").read_text("utf-8-sig"))
    .replace("/*DATA*/", payload)
)
out = here.parent / "Siri-Architecture.html"
if args.public:
    args.public.mkdir(parents=True, exist_ok=True)
    out = args.public / "index.html"
    html = html.replace("Local snapshot", "Git snapshot")
out.write_text(html, encoding="utf8")
print(len(data), len(tools), len(edges), len(flows), out.stat().st_size)
