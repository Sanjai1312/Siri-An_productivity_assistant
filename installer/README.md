# Siri Setup for Windows x64

[Get the Windows installer](https://github.com/Sanjai1312/Siri-An_productivity_assistant/releases/latest/download/Siri-Setup-x64.exe) · [Releases and checksums](https://github.com/Sanjai1312/Siri-An_productivity_assistant/releases)

## Install

1. On Windows 10 or 11 x64, quit Siri from the notification area if it is running. Open **Siri-Setup-x64.exe**. The installer is unsigned. Check the release source and SHA-256 before opening it.
2. Leave the standard selection for 3B and vision, or choose additional models. Select **Browse** to put 7B and 12B files on a different drive. Leave GPU acceleration off for CPU inference.
3. Click **Install Siri** and stay connected until verification completes. Click **Launch Siri** or find **Siri for Windows** in Start.

| Selection | Approximate download | Selected mode after a new install |
| --- | ---: | --- |
| Core application, English voice and Qwen2.5 3B | 2.73 GB | Fastest |
| Screen understanding, selected by default | +546 MB | SmolVLM for images |
| Qwen2.5 7B | +4.68 GB | Balanced |
| Mistral NeMo 12B | +7.48 GB | Hard problems |
| Both larger models | +12.16 GB | By task |
| Vulkan runtime | +32 MB | GPU acceleration where supported |

Allow at least 5.3 GB free on the Windows drive for standard setup and additional space for optional models. Both larger models together with the standard install need about 17.5 GB free. Selection does not guarantee sufficient RAM or GPU memory for inference. Start with 3B if unsure. The app loads one model at a time.

## Update or remove

Run the installer again to add models. Existing files are checked before reuse. If you close setup while it is downloading, it pauses after a safe checkpoint. Run it again with the same selections and paths to resume. A hash mismatch on an existing file requires reviewing or renaming that file before retrying.

The app uses a private runtime under `%LOCALAPPDATA%\Programs\Siri Assistant`. Existing source installations share the same user profile under `%LOCALAPPDATA%\NOVA`. Back up that folder before switching versions. The installer does not enable wake listening or change action approvals.

Use **Settings → Apps → Installed apps → Siri for Windows → Uninstall** to remove the program, private runtime and installer-created shortcuts. The profile, model files and setup cache remain. Review them separately if you need to reclaim space. The setup log is `%LOCALAPPDATA%\NOVA\setup.log`.

## Sources and notices

- The installer embeds [CPython 3.11.9 for Windows](https://www.python.org/downloads/release/python-3119/) and its [license](https://docs.python.org/3.11/license.html) in the runtime directory. No global Python installation is required.
- [Python package manifest](packages.json) lists pinned upstream distributions, sizes and SHA-256 digests. The installer extracts the Windows wheels and the pure Python files from seven source archives. Package notices are retained with the runtime.
- [Model manifest](models.json) pins the runtime and model downloads. These include [llama.cpp](https://github.com/ggml-org/llama.cpp), [Vosk](https://alphacephei.com/vosk/models), [Whisper](https://huggingface.co/Systran/faster-whisper-base.en), [speaker recognition](https://github.com/k2-fsa/sherpa-onnx), [Qwen 3B](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF), [Qwen 7B](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct-GGUF), [Mistral NeMo 12B](https://huggingface.co/bartowski/Mistral-Nemo-Instruct-2407-GGUF) and [SmolVLM](https://huggingface.co/ggml-org/SmolVLM-500M-Instruct-GGUF). Each download is subject to its upstream license. Review the relevant model card before deployment.
- The Windows installer includes English speech. Extra TinyASR language packs are a [separate installation](../INTEGRATIONS.md#multilingual-local-voice).

## Building from source

From a clean checkout on Windows x64, use Python 3.11 with Pillow and the Windows .NET Framework 4.x C# compiler. Run `py -3.11 installer/build.py D:\SiriBuild` from the repository root. The output folder must be outside the source tree. The builder verifies the embedded Python archive and emits the EXE and SHA256SUMS.txt.

For release testing, running the EXE with `/verify` installs all options in a separate SiriSetupTest folder beside the executable, without registering a Windows uninstall entry or real shortcuts. Allow space for all the models. This test downloads missing files and creates a test shortcut inside that folder.
