<h1 align="center">
  <img src="docs/banner.png" width="100%" alt="Siri for Windows — Voice, chat and control for your PC">
</h1>

<h2 align="center"><a href="https://siri-workflow.vercel.app/">Explore Siri’s interactive multi-agent flowchart ↗</a></h2>

<p align="center">
  <a href="https://siri-workflow.vercel.app/"><img src="docs/workflow-preview.svg" width="100%" alt="Open the live Siri architecture map and animate a command from voice or chat through the supervisor, specialist tools and review"></a>
</p>

<p align="center">Pick a sample command, pause the animation, and click any Python file to inspect its source. <a href="https://github.com/Sanjai1312/Siri-An_productivity_assistant/raw/refs/heads/main/docs/Siri-Workflow.html">Download the offline map</a></p>

<p align="center">
  <a href="https://github.com/Sanjai1312/Siri-An_productivity_assistant/releases/latest/download/Siri-Setup-x64.exe"><strong>Download for Windows</strong></a> &nbsp; · &nbsp;
  <a href="#quick-start">Quick start</a> &nbsp; · &nbsp;
  <a href="#try-it">Try it</a> &nbsp; · &nbsp;
  <a href="#voice-and-languages">Voice</a> &nbsp; · &nbsp;
  <a href="#local-models">Models</a> &nbsp; · &nbsp;
  <a href="#how-it-works">Architecture</a> &nbsp; · &nbsp;
  <a href="USER_GUIDE.md">User guide</a> &nbsp; · &nbsp;
  <a href="TROUBLESHOOTING.md">Troubleshooting</a>
</p>

**Siri is a Windows assistant you can talk to or type to.** Ask a question, refine a piece of code, or switch to an open browser tab without leaving the keyboard. Chat and speech recognition run locally by default. You can get started without an API key.

![Siri dashboard showing saved conversations, a formatted reply, model choices and the task panel](docs/dashboard.png)

<p align="center"><em>The Windows dashboard with sample conversations. The right panel shows the current task, planned steps and tool activity.</em></p>

## Quick start

### Windows installer

**[Download Siri Setup for Windows x64](https://github.com/Sanjai1312/Siri-An_productivity_assistant/releases/latest/download/Siri-Setup-x64.exe)** · [Release notes and checksums](https://github.com/Sanjai1312/Siri-An_productivity_assistant/releases/latest)

Open the EXE, choose your models and click **Install Siri**. Setup includes its own Python runtime. No terminal commands are required. The EXE is unsigned and needs an internet connection to download and verify dependencies and model files.

The standard selection includes **3B**, English voice and screen understanding. Add **7B** (+4.68 GB), **12B** (+7.48 GB), or both for automatic switching. You can choose another drive for the larger models. [Installation details](installer/README.md)

### Install from source

Use **Windows 10 or 11 x64**, **Python 3.11 x64** with the `py` launcher, Git, PowerShell and `curl.exe`. Allow several gigabytes of free space and an internet connection for the downloads. Install Opera GX if you want to use its tab controls.

Run these commands in PowerShell. Review the [setup script](setup.ps1) and [model downloads](models.ps1) first.

```powershell
git clone https://github.com/Sanjai1312/Siri-An_productivity_assistant.git
cd Siri-An_productivity_assistant
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\models.ps1 -Upgrade3B
.\launch.cmd
```

The first script installs the per-user environment, speech tools, vision model and 1.5B backup. The second downloads the **3B model** selected by default. For later launches, double-click `launch.cmd`.

> [!TIP]
> Want multilingual voice from the start? Add `-TinyASR` to the `setup.ps1` command above. This downloads all language packs. You can still type in chat with the microphone off.

## Try it

Start with `status then show memory`. Watch the plan appear on the right, then try a conversation or a desktop task.

| Start with | Follow up with | What to look for |
| --- | --- | --- |
| “Write a Python calculator” | “Now add a GUI” | Siri revises the code in the same chat. |
| “Open Wikipedia” | “Close the Wikipedia tab” | Opera GX can reuse an open tab. Siri asks which one to close when several match. |
| “Will it rain in Chennai?” | “What about tomorrow?” | Siri keeps the location and fetches the next forecast. Internet required. |
| “Open Calculator” | “Close Calculator” | Siri can focus an existing window and ask you to choose between matches. |

Use **+ New Chat** to switch topics. Search or rename conversations in the sidebar. **Clear context** keeps the transcript visible while excluding earlier turns from future prompts.

## Voice and languages

Click **Wake Siri** for one request, or enable **Hey Siri** and wait for the floating indicator before speaking. The microphone starts off. The tray menu also lets you enable **Start at sign-in** or restrict wake requests to an enrolled voice.

| Shortcut | Action |
| --- | --- |
| <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>N</kbd> | Listen for one command |
| <kbd>Shift</kbd> + <kbd>Numpad 2</kbd> | Wake Siri from another app |
| <kbd>Ctrl</kbd> + <kbd>N</kbd> | Start a new chat |
| <kbd>F2</kbd> | Rename the selected chat |
| <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>Esc</kbd> | Request cancellation, interrupt speech and disarm listening |

With [TinyASR](INTEGRATIONS.md#multilingual-local-voice) installed, open **Settings** and use the menu below the microphone to detect languages automatically or pick one. Automatic detection favors English, Tamil and Hindi. The wake phrase stays in English. Short phrases can be ambiguous, and desktop commands work best in English.

## Local models

Choose a mode above the message box. Check **Local model** on the right to see what actually loaded. Siri runs one local model server at a time, so switching models can take a few seconds.

| Mode | Model | Best suited to |
| --- | --- | --- |
| **Fastest · 3B** | Qwen2.5 3B | Everyday chat and short answers |
| **Balanced · 7B** | Qwen2.5 7B | Longer explanations and code edits |
| **Hard problems · 12B** | Mistral NeMo 12B | Detailed reasoning and coding with 12B pinned for local text requests |
| **Advanced coding · 14B** | Qwen2.5 Coder | Larger code edits and debugging |
| **Efficient coding · 16B** | DeepSeek Coder V2 Lite | Iterative coding tasks |
| **Qwen3 Q8** | Qwen3 14B Q8_0 | Optional local model |
| **By task** | Available local models | Automatic selection for routine and demanding requests |

<details>
<summary><strong>Set up the optional 7B and 12B models</strong></summary>

Run the following from the project folder to download both 7B shards. The Vulkan runtime is optional on compatible hardware.

```powershell
$models = "$env:LOCALAPPDATA\NOVA\models"
powershell -NoProfile -ExecutionPolicy Bypass -File .\models.ps1 -Upgrade7B -ModelDir $models
```

In **Settings**, set `local_7b` to the full folder path. For 12B, supply a compatible Mistral NeMo Instruct GGUF and set `local_12b` to the full file path. For CPU-only 12B, set `gpu_layers_12b` to `0`. For GPU offloading, install the Vulkan runtime with `models.ps1 -Vulkan` and configure the layer counts. Use forward slashes or doubled backslashes in JSON. Save and restart before selecting the model.

See [integration setup](INTEGRATIONS.md) for Vulkan, provider options and model settings. Quit Siri before running [the local benchmark](check_dual_models.py).

</details>

## Privacy and control

> [!WARNING]
> Leave **Auto-approve** off while exploring. Turning it on lets voice commands and model-proposed actions skip Siri’s confirmation dialogs, including for messages and shutdown. Emergency stop cannot undo an action that already finished.

- **Stored locally.** Siri keeps settings, indexes, activity and saved chats under `%LOCALAPPDATA%\NOVA`. Windows DPAPI protects saved chat titles and messages. Other records, including file indexes, may contain readable text.
- **Connected services.** Weather, websites and integrations use the network. Configuring cloud speech or a cloud model can send audio or prompt content to that provider. Keep credentials outside the repository.
- **In the background.** Closing the window leaves Siri in the tray. Choose **Quit Siri** to exit. After pulling changes, use **Restart Siri** to load the update.

## How it works

The [live map](https://siri-workflow.vercel.app/) follows the current source tree. Try **Draft hello to Alex on WhatsApp** to see the desktop chat checks, **Sync Google Tasks** to trace a connected account request, or **Research solar energy** to follow the retrieval server and search providers. The examples run entirely in your browser and never access your accounts.

The latest source also includes TwinDesk mobile control, calendar reminders, local image generation and a project builder. Some features need separate setup and may be newer than the Windows release.

[![Siri architecture showing the task queue, agent, permission checks, model router, memory, tools and response signals](docs/architecture.png)](docs/architecture.png)

Siri uses a **multi-agent supervisor** to coordinate specialist agents. They share one model router and run in sequence to limit memory use. Direct commands can skip model inference. The supervisor checks permissions and stops dependent steps if a prerequisite fails.

Try **Write a Python function and verify it** in the [interactive flowchart](https://siri-workflow.vercel.app/). Watch the coding agent draft a solution, the reviewer flag a problem and the coding agent revise it. This example simulates the handoffs. In this code-reply path, Siri checks Python syntax without running the program.

[Explore the animated workflow online](https://siri-workflow.vercel.app/) or [download the offline version](https://github.com/Sanjai1312/Siri-An_productivity_assistant/raw/refs/heads/main/docs/Siri-Workflow.html) for your browser. Follow a simulated command through the Python files, pause at any step, or select a file to inspect its source.

[Open the full diagram](docs/architecture.png) / [Explore the architecture](ARCHITECTURE.md)

## Project guide

| I want to… | Open |
| --- | --- |
| Learn commands, workflows and voice controls | [User guide](USER_GUIDE.md) |
| Connect Google Calendar, model providers or tools | [Integrations](INTEGRATIONS.md) |
| Understand the agent, voice pipeline and storage | [Architecture](ARCHITECTURE.md) |
| Diagnose a setup or microphone issue | [Troubleshooting](TROUBLESHOOTING.md) |
| Check what has been tested and what remains limited | [Build status](BUILD_STATUS.md) |

<details>
<summary><strong>Run the Windows checks</strong></summary>

Quit Siri from the tray first. The test script runs the unit suite, speech checks, floating indicator and dashboard smoke test. Some checks open browser windows.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\test.ps1
```

See [test.ps1](test.ps1) for optional desktop and model checks.

</details>

---

<p align="center">An independent Windows project by <a href="https://github.com/Sanjai1312">Sanjai1312</a>. Unaffiliated with Apple.</p>
