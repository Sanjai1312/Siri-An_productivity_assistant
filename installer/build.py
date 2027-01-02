"""Build the x64 per-user web installer on Windows with Python 3.11 and Pillow."""

import hashlib
import os
from pathlib import Path
import subprocess
import sys
import urllib.request
from zipfile import ZipFile, ZIP_DEFLATED

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
PYTHON = "https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip"
SHA = "009d6bf7e3b2ddca3d784fa09f90fe54336d5b60f0e0f305c37f400bf83cfd3b"
out = Path(sys.argv[1]).resolve()
out.mkdir(exist_ok=True, parents=True)
runtime = out / "python.zip"
if not runtime.exists():
    urllib.request.urlretrieve(PYTHON, runtime)
if hashlib.sha256(runtime.read_bytes()).hexdigest() != SHA:
    raise ValueError("Invalid embedded runtime")
icon = Image.new("RGBA", (256, 256))
ImageDraw.Draw(icon).rounded_rectangle((0, 0, 255, 255), 52, "#101727")
for angle, color in zip((60, 120, 0), ("#998cff", "#60c9ff", "#6beada")):
    ring = Image.new("RGBA", icon.size)
    ImageDraw.Draw(ring).ellipse((21, 83, 235, 173), outline=color, width=10)
    icon.alpha_composite(ring.rotate(angle, resample=Image.Resampling.BICUBIC))
ImageDraw.Draw(icon).ellipse((113, 113, 143, 143), fill="#97ffee")
icon.save(out / "Siri.ico")
payload = out / "setup.zip"
with (
    ZipFile(payload, "w", compression=ZIP_DEFLATED) as package,
    ZipFile(runtime) as source,
):
    for name in source.namelist():
        if name == "python311._pth":
            continue
        package.writestr("runtime/" + name, source.read(name))
    package.writestr(
        "runtime/python311._pth",
        "python311.zip\n.\n../app\nLib/site-packages\nimport site\n",
    )
    for name in ("provision.py", "models.json", "packages.json"):
        package.write(HERE / name, name)
    for p in BASE.glob("*.py"):
        if not p.name.startswith(("test_", "check_", "probe_")):
            package.write(p, "app/" + p.name)
    for name in (
        "settings.json",
        "tinyasr_models.json",
        "image_setup.ps1",
        "models.ps1",
        "vision.ps1",
        "calculator.json",
        "README.md",
        "USER_GUIDE.md",
        "INTEGRATIONS.md",
        "TROUBLESHOOTING.md",
    ):
        package.write(BASE / name, "app/" + name)
    package.write(out / "Siri.ico", "app/Siri.ico")
if (HERE / "Setup.cs").exists():
    exe = out / "Siri-Setup-x64.exe"
    compiler = (
        Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    )
    subprocess.run(
        [
            compiler,
            "/nologo",
            "/optimize+",
            "/platform:x64",
            "/target:winexe",
            "/r:System.IO.Compression.dll",
            "/r:System.IO.Compression.FileSystem.dll",
            "/r:Microsoft.CSharp.dll",
            "/win32icon:Siri.ico",
            "/resource:setup.zip,payload",
            "/out:" + exe.name,
            HERE / "Setup.cs",
        ],
        cwd=out,
        check=True,
    )
    (out / "SHA256SUMS.txt").write_text(
        hashlib.sha256(exe.read_bytes()).hexdigest() + "  " + exe.name + "\n",
        encoding="ascii",
    )
