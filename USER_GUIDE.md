# Siri for Windows - User guide

Siri is a Python 3.11 and PySide6 desktop assistant. It runs locally by default. It can plan and perform supported actions with supervision. Read [verification and limits](BUILD_STATUS.md) before relying on an action.

## Build a runnable app

Use **Build app** beside the quick actions, type `/build a tally counter with plus, minus and reset`, or say “Hey Siri, build a calculator with a GUI.” To get a code answer in chat, ask for source code explicitly.

The builder targets small offline browser apps with a graphical interface. It generates markup, CSS, JavaScript and a browser test. Edge runs the test in an isolated session. Siri can revise the code twice after a failure. If checks still fail, the build stays in Projects with its diagnostics and does not launch. A passing smoke test covers only the interactions in `tests.json`.

Click **Projects** for the source, screenshot, test steps and ZIP. Extract the ZIP before using **Launch.exe**, which opens the included page in a dedicated Edge window. You can also open **index.html** directly. Keep the files together. App data lasts for the current session. The builder does not provide native backends, online services or arbitrary package installation. Requests specifying other languages such as Python continue to use coding chat.

## Choosing a local model

Choose **By task** to let Siri select a model. Simple prompts and planning use Qwen 7B. More detailed explanations and reasoning use Mistral Nemo 12B. Short programming requests and routine edits use DeepSeek Coder V2 Lite 16B. Algorithms, debugging, longer programming tasks and code reviews use Qwen2.5 Coder 14B. If only one coder is configured, it takes both roles. With neither configured, code uses the general model.

Click a model size to keep that text model selected across restarts. If a manually selected coding model fails to load, Siri reports the error. In By task mode it can recover with a general model. Image generation uses its separate image settings. Switching releases the previous local model and adds startup time.

**Qwen3 Q8** selects [Huihui Qwen3 14B Abliterated Q8_0](https://huggingface.co/bartowski/huihui-ai_Qwen3-14B-abliterated-GGUF) for local text requests, including coding. The separate 14B button still selects Qwen2.5 Coder. Qwen3 Q8 is manual only. It uses a 4,096-token context by default, with thinking disabled for faster replies. The modification does not guarantee fewer refusals or better accuracy. Tool permissions are unchanged.

For a new installation, run `python install_qwen3.py D:\NOVA\Models` in the Siri environment, then set `local_qwen3` to the full GGUF path in Settings. The installer downloads the pinned 15.7 GB file in resumable ranges, verifies SHA-256 and publishes the final filename only on success. The app resumes a configured partial download at startup. Select Qwen3 Q8 after the status shows it is ready. Loading may be slow on a low-memory system.

The coding models use separate GGUF files. Set `local_14b` and `local_16b` to their full paths in Settings. The initial context for each is 8,192 tokens. The optional benchmark in `check_coders.py` uses quickjs-ng for isolated JavaScript checks. It measures first answers without a review pass. Passing small tests does not establish algorithmic complexity.

## Using the specialist agents

Watch **Agent activity** while Siri works. The supervisor assigns steps in sequence, and the reviewer checks each result before the next handoff. Try these requests.

- **Status then show memory** uses the Information and Memory specialists without a model call.
- **Summarize my latest campus PDF** searches your configured folders, reads the latest matching file and summarizes the first 5,000 characters. Siri checks that the supporting excerpt occurs in the document and allows one correction. This checks the quote, not every claim. Configured cloud providers may receive that excerpt under the existing sharing settings.
- **Write a Python function to merge sorted lists and verify it** requests an extra model review. Python code blocks are compiled for syntax without executing generated programs. A failed check can trigger one revision. The reviewer can miss bugs.

LeetCode and constraints-based prompts also trigger the extra review for code. Set code_review to false in Settings to skip that model pass. Syntax checks remain active. Coding drafts appear as they stream, while speech waits for the final result. Model review and revision can increase latency and provider usage.

A missing or uncertain result stops the remaining steps. Check the target before issuing another request. Actions already taken stay in effect. Use **Clear activity and learning** to remove remembered check categories. Your saved chats and explicit preferences have separate controls.

## Pictures

- Click **+**, drag in a PNG or JPEG, or paste an image with Ctrl+V. Enter a question and send it. Sending an empty prompt with an attachment asks for a description. Use **Ask** for another question about the picture. The image stays in this chat until you remove it, replace it, change chats or exit.
- Enter a description and click **Draw**, or say "Hey Siri, draw a sailboat under moonlight." You can also type `/image a red teapot on a table`. Generation uses text only. It does not modify your attachment.
- Click the preview to enlarge it. **Regenerate** uses a different seed. **Save as** writes a PNG to a new filename. Save before changing chats. Image turns and image bytes are excluded from saved conversation history.
- The installed local vision model handles attached images even when your text provider is hosted. Set vision to false for OCR only. Review the result before relying on small details or extracted text.
- Local generation requires the optional `image_setup.ps1` assets and a working Vulkan device or CPU backend. Set `image_quality` to `lightning` for SDXL Lightning (1024 by 1024, four steps). This selection never switches models after an error. In `auto`, Siri checks for Lightning first, then DreamShaper 8, then SD-Turbo. Choose `quality` for DreamShaper 8 (640 by 640, 16 steps) or `fast` for SD-Turbo (512 by 512, two steps by default). Each mode needs its own model file. Generation releases the loaded text model and the next text request loads it again. Use Stop to cancel. During generation, click **Play Snake** and steer with the arrow keys or WASD. Space pauses or resumes the game. Edges wrap around. The game closes when the request ends.
- Optional hosted generation requires explicitly setting `image_generation` to `openai` and providing OPENAI_API_KEY. Each paid request requires confirmation, including with auto-approval on. Only the prompt is sent. Stopping after submission cannot guarantee cancellation of provider charges.

## Action approvals

The **Auto-approve** switch beside **Hey Siri** starts off. Confirm once when turning it on. The choice applies immediately and persists across restarts. Click again to restore normal prompts. With auto-approval on, Siri skips its action permission dialogs for typed, spoken, model-proposed and workflow actions, including follow-up approvals, messages, shutdown and sharing data with configured cloud providers. A mistaken voice command can cause a real action. The activity log records auto-approval decisions without their prompt text.

Disabled tools, target checks, emergency stop, ambiguous choices, account sign-ins, Windows permissions and chat deletion dialogs still apply. The approval rules described below apply when auto-approval is off.

## Applying updates

Closing the window keeps Siri running in the notification area. After updating source files, use the restart button above the chat. Finish active tasks and clear or save drafts first. You can also choose **Quit Siri** from the tray and reopen the app.

## Choosing a model

Pick a model with the **MODEL** buttons above the message box. The choice is saved and the model starts loading immediately.

| Button | Model | Use it for |
| --- | --- | --- |
| By task | Qwen2.5 7B and Mistral NeMo 12B | Automatically switch to 12B for coding or detailed questions |
| Fastest · 3B | Qwen2.5 3B | Everyday questions and simple code. Default. |
| Balanced · 7B | Qwen2.5 7B | Longer or trickier code |
| Hard problems · 12B | Mistral NeMo 12B | Difficult reasoning when you can wait |

Only **By task** automatically selects 12B. Older model preferences default to 3B until you choose a button. Replies appear while they are being written, and the right panel shows the measured tokens per second. Selecting 12B pins all local text requests, including planning, to 12B. If loading fails, Siri reports the error instead of switching models. Screenshots use the vision model. Only one local model server runs at a time. Outside manual 12B mode, if a model fails to start, Siri falls back to 7B and then to the CPU.

`speed_mode` (default true) uses a smaller context window so more of the model fits on the GPU. Automatic GPU fitting can adjust the number of layers to available memory. Long messages switch to the larger window by themselves, which takes a few seconds. The smaller window can omit older messages from very long chats. Set `speed_mode` to false to restore the old behavior. `gpu_spare_mb` is the GPU memory left for other apps.

Set `local_12b` to the full GGUF file path and `local_7b` to the Qwen model folder. Quit Siri and run `check_dual_models.py` to measure each model. Add `--save` to keep the faster GPU setting for 7B and 12B. This test does not execute generated code.

## Model fallback

Select **Settings > Gemini and Groq API keys** to configure up to six keys. Auto tries Gemini, Groq and finally the local text model. See [Integration setup](INTEGRATIONS.md) for details.

## Saved chats

Use **+ New Chat**, **Ctrl+N**, or say **Start a new chat**. Choose a conversation under **Your Chats** in the left sidebar to reopen it. Search titles with **Search chats**. Compact mode uses a dropdown instead. Siri reopens the selected conversation after you quit or sign back into Windows. Siri creates titles locally from the opening exchanges. Select a chat and click **Rename** or press **F2** to give it a permanent custom title. Changing chats does not run past commands.

Siri saves completed exchanges eligible for model context, including code. It excludes failed and cancelled tasks, calendar details, dictation, desktop input and other private tool results. Titles and saved messages are encrypted with Windows DPAPI for the current account in `%LOCALAPPDATA%\NOVA\nova.db`. **Delete** removes the selected conversation after confirmation. Saved preferences and activity logs are separate.

## Follow-up questions

Ask **What is machine learning?**, then **How does it work?** and **Give me an example.** General answers use the conversation for context. Switching topics does not authorize new actions.


Ask **Will it rain in Chennai?** Then try **Why?**, **When exactly?**, **What about tomorrow?**, **And in London?**, **What about humidity?**, or **Back here today?**. Here means your configured weather location. Rain explanations use the same forecast. Changing dates or places requests fresh data. **What about tomorrow?** also follows date and Google Calendar questions.

Try **Create a calculator using Python**, **now add GUI**, then **convert it to C#**. Coding requests generate text in chat. Siri keeps eligible exchanges in memory during the session, including full code replies. The local model uses the most recent complete exchanges that fit, reserving space for the reply. Set `context_tokens` in the local settings to adjust the 7B window (4,096 to 32,768 including the prompt and answer). Larger prompts take longer to process. The CPU backup and vision model use 4,096. External model requests still use a shortened history and require approval.

Short-lived action and weather context expires after five minutes. Saved chats survive restarts. The model uses a rolling window within the selected conversation. **Clear context** excludes earlier messages from future prompts, including after restart, while keeping the transcript visible. Calendar follow-ups retain the requested day and exclude event details from model context.

## Start

After setup, double-click **launch.cmd** or use PowerShell from the project directory.

    .\launch.cmd

For a fresh install use 64-bit Python 3.11 with the py launcher, Windows 10/11 x64, Opera GX, curl.exe, internet access and several GB of free disk space. No administrator privileges required. The tested installation used Windows 11.

    powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1
    .\launch.cmd

Setup uses requirements.lock and installs into a per-user environment. It downloads Vosk small English US, faster-whisper base.en and tiny, llama.cpp CPU build b13729, SmolVLM 500M and Qwen2.5 1.5B Instruct Q4_K_M. Run the additional 3B installation step in the [quick start](README.md#quick-start) for the default model. Use -SkipBrain to omit local reasoning and image models. One Siri instance per Windows account is recommended.

## Wake Siri with a button or keyboard

Press **Shift+Numpad 2** on the numeric keypad or click **Wake Siri** on the dashboard or tray menu. Wait for the orb and speak your command without saying the wake phrase. All voices are accepted by default. The top-row Shift+2 and dedicated Down Arrow keep their usual functions. To turn off the global keypad shortcut, right-click the tray icon and uncheck **Shift+Numpad 2 wakes Siri**. Siri remembers this choice. **Ctrl+Alt+N** remains available.

## Closing one website tab

Say **close Wikipedia**, **close Stack Overflow**, or **close the YouTube tab**. Siri matches website names against the domain in Opera GX, including subdomains such as en.wikipedia.org. If the name differs from the domain, say the domain directly. For unfamiliar names shared with an open app, add **tab** to target the website. Siri checks the open Opera GX results and uses the close button on the matching row. With multiple matches, say **the second one**, select a numbered title or say **cancel**. For sites with a desktop app, use **close the ChatGPT tab** or **close the WhatsApp Web tab** to target the site. You can also specify a domain, such as **close example.org**. Keep Opera GX's English Ctrl+Space tab search available. If the results are obscured or change during selection, Siri may ask you to try again.

## Switching to open sites

Say **Hey Siri, open Wikipedia** to return to an open article, or **open YouTube** to return to a video without reloading it. Siri checks the domain shown in Opera GX. For other sites, say the name as it appears in the domain or use **open example.org**. Add **website** or **in Opera GX** if an installed app shares the name. If multiple tabs match, Siri uses the first match. When no tab matches, Siri opens a known address or asks for the full domain if the name is unfamiliar. For the regular Opera GX profile, Siri uses **Ctrl+Space** and reads the English Search tabs pop-up locally. Keep this shortcut enabled and wait for the popup to close. If the search cannot be verified, Siri may stop to avoid opening a duplicate. Explicit page links and searches still navigate to the requested destination.

## Opening installed apps

When an app already has an open window, Siri brings it forward and restores it if minimized. If several windows match, Siri prefers the frontmost matching one. If Windows blocks focus, Siri reports it without launching a duplicate. Tray-only apps may need their normal launch command to show a window.

Say **Hey Siri, open Clock**, **launch Character Map**, **open Microsoft Word**, or **start Notepad plus plus**. Siri looks up local Start menu and Store app entries, plus matching registered App Paths executables. Use the Windows display name when possible. If the name is ambiguous, say the number or click a choice within one minute. Maintenance shortcuts such as uninstallers require approval.

**Open ChatGPT** still opens the website in Opera GX. Say **open the ChatGPT app** for the installed desktop app. Portable programs without a registered entry may need a Start menu shortcut. The catalog refreshes on the next lookup after 45 seconds.

## Closing apps

Say **close WhatsApp**, **close Notepad** or **close File Explorer**. Siri looks for matching top-level windows by app name or executable, including minimized windows. With several matches you can say **the second one**, select a title in the picker or say **cancel**. The choices last one minute. An app that normally minimizes to its tray can keep running after the window closes. Siri never forces an app to quit and leaves save prompts for you. Background-only processes, inaccessible windows and some unusual app names may not be detected.

## Closing a browser

Say **close the browser** to close the only browser window, including its tabs. If several windows are open, choose by name or number or click the window title in the picker. Say **cancel** to leave them open. Choices expire after one minute. You can also ask for a browser by name, such as **close Opera GX**. Siri uses the normal Windows close request and leaves browser warnings for you to handle. Add \`window\` to the confirmation list to require a separate approval.

## Personal wake voice

Select **Set up my voice** in Siri or the tray menu. Pause laptop audio, make sure you are the only speaker and record all five prompts. The first three are the wake phrase. The last two help Siri recognize your commands. Setup enables wake listening. The encrypted speaker vectors are saved in %LOCALAPPDATA%\NOVA\voice-profile.dpapi using Windows DPAPI. Enrollment audio is discarded. Repeating setup replaces the profile. To remove it, quit Siri and delete the profile file.

By default anyone nearby can use Hey Siri, manual wake and follow-ups. To restrict them, set up your voice and enable **Only my voice** in the tray menu. Uncheck it to accept all speakers again without deleting your saved profile. Hold Talk is a manual override. Siri uses a rolling two-second reference from the default Windows playback device to reduce speaker echo and check for wake words coming from the laptop. Keep the same default output while listening. Toggle wake off and on after changing outputs. Loud playback, overlapping speech, short commands, recordings or a similar voice can cause mistakes. Voice matching is not secure authentication. Keep confirmation enabled for sensitive actions.

## Background listening at sign-in

Right-click Siri in the Windows notification area and enable **Start at sign-in** and **Hey Siri listening**. With local speech selected, Siri remembers wake listening and starts hidden on the next Windows sign-in. Keep this project and the installed runtime in place. Opening launch.cmd again restores the same dashboard.

Say “Hey Siri”, wait for the floating orb, then say “Open the WhatsApp” for WhatsApp Desktop or “Open WhatsApp Web” for the browser. Audio from nearby speakers can trigger listening. **Stop and disarm** switches off wake listening until you turn it back on. **Quit Siri** ends this session. Clear **Start at sign-in** to remove the startup shortcut.

## First session

1. Type **status then show memory**. Check the plan and activity on the right.
2. Hold **Hold Talk**, wait for Recording, say “Open the calculator” and release. Check the proposed action. Use **Ctrl+Alt+N** for one hands-free command.
3. To listen locally, switch **Hey Siri** on. Say “Hey Siri”, wait for Recording and then give the command. The recognition window reopens briefly after a voice request. Switch wake listening off for privacy. Speech toggles spoken replies.
4. **Ctrl+Alt+Esc** or Stop requests cancellation, interrupts speech and disarms listening. In-flight operations can finish. Verify their effects before retrying. Pause and resume work between checkpoints. Say “Hey Siri” before voice controls outside the follow-up window. Use the shortcut during speech.
5. Choose Settings to change microphone, provider or JSON settings. Save and restart. The app stays available when minimized. Closing the window hides it in the notification area. Use **Quit Siri** in the tray menu to exit.

## Examples

| Goal | Input |
| --- | --- |
| See supported functions | /help |
| Open ChatGPT in regular Opera GX | Open ChatGPT |
| Activate a visible browser skip control | Click the skip ad button |
| Check arithmetic in Windows Calculator | calculate 37 times 12 |
| Interpret a named window locally | describe Calculator window |
| Interpret a Siri browser page | describe page |
| Navigate to an exact link and check text | /follow "Tutorial" "The Python Tutorial" |
| Choose accessible controls until text appears | /operate Calculator "Press seven" "Display is 7" |
| Inspect a window | /controls Calculator |
| Click a named control | /desktop Calculator click Seven |
| Switch windows | /window switch Calculator |
| Open a site | /visit https://example.org |
| Inspect a page | /web inspect |
| Try guided navigation | browse find the documentation link |
| Select browser tab | /tabs 2 |
| Search files modified within 7 days | /find "project report" pdf 7 |
| Ask about a result | /document 1 "What is the conclusion?" |
| Expand a query | find related to offshore inspection |
| Choose music service | remember music = spotify |
| Remove preference | forget music |
| Save last successful plan | remember this workflow daily |
| Run saved plan | run workflow daily |
| Date and weekday | What day is it today? / What is tomorrow's date? |
| Check weather | What's the weather like? / Forecast for tomorrow in London |
| Inspect MCP | /mcp nova |
| Invoke MCP | /mcp nova system_status |
| Research a topic | /rag What is quantum computing? |
| Check recent headlines | /news ISRO |
| Check a public GitHub release | /release ollama/ollama |
| Check research sources | /mcp research research_status |
| Control Windows media | pause music |
| Control Siri browser media | /player resume |
| Change volume | set volume to 30 percent |

Use quotes for multiword slash arguments. For typed JSON arguments use /["find","report","pdf",7,true]. Model responses are labelled. Always check the actual action in the permission dialog. Decline unexpected targets. “Good job” or “That was wrong” rates the last action once. “Don't do that automatically” adds the last plan's tools to the confirmation list.

## Floating voice indicator

Keep Siri running, even minimized. Say **Hey Siri** and wait for the glowing orb in the lower-right corner of the monitor under the pointer. It sits just above the work area edge, passes pointer input through to the application underneath, and reacts to your microphone level. Listening, Thinking, Working, Permission and Speaking appear as the interaction progresses. The indicator fades at standby. Ctrl+Alt+Esc cancels and hides it immediately. Approvals still use the regular Siri dialog.

To start with the dashboard minimized from the project directory, run

    & "$env:LOCALAPPDATA\NOVA\venv\Scripts\pythonw.exe" main.py --minimized

## Windows-wide mouse and keyboard control

Siri prefers Opera GX by default. Windows default browser settings are unchanged. “Open ChatGPT”, “Open YouTube”, “search YouTube for planetary science” and ordinary website requests use the regular GX profile. Commands like /visit, /web, /player, /follow and /tabs use a separate GX automation profile. Sign in there yourself as needed. Set regular_gx to false to route ordinary links to that profile too. For Edge or Chrome change browser to msedge or chrome and restart.

Keyboard input and named controls use the foreground Windows app. When the dashboard has focus, Siri remembers the last external window and checks that the process is still the same. If no target is available, name the app. No keyboard shortcut falls back to Opera GX. Say “In Notepad, type hello”, “In Calculator, click Seven”, or “In File Explorer, press Control Shift N”. You can also give a unique portion of a window title. Multiple matching windows require a more precise title.

“Click here” and coordinate clicks use the window under the pointer or specified point, even when another window has keyboard focus. Drag within one window. Check the target in the approval prompt. Protected desktops, elevated programs, terminals and some custom controls may reject input. For dictation, focus an editable field first.

| Try saying | Action |
| --- | --- |
| Open Opera GX | Focus or launch GX |
| In Opera GX press Control L | Focus its address bar |
| New tab / Next tab / Previous tab | Operate browser tabs |
| Move my cursor right 100 | Move by 100 pixels |
| Move mouse to 600 400 | Move to a screen position |
| Click here / Double click / Right click | Use the pointer position captured before approval |
| Click Start typing | Find one visible control by its exact accessible name |
| Drag to 700 450 | Drag within the target window |
| Scroll down 4 | Send four wheel steps |
| Type Hello, how are you? | Enter literal text without using the clipboard |
| Press Control A / Press Enter | Send a supported key combination |

Dictation treats the rest of the utterance as text. Use **type** or **dictate** for exact wording. **Write a poem**, **write an email to my boss** and similar requests compose new text in chat instead. Request Enter separately. Direct mouse and keyboard requests are checked per step, including commands joined by “then”. Pointer moves, scrolling, right-clicks, ordinary dictation into a focused editor, familiar navigation and selection shortcuts, and recognized low-risk controls run without a Yes prompt. Enter inserts a line in Notepad but requires approval where it could submit a form. Sending, purchasing, deleting, saving over work, closing, dragging, sensitive text and uncertain controls can still prompt. Model-selected or replayed input is treated as higher risk. The confirmation dialog explains why. Detection uses the app, shortcut and Windows accessibility information. It cannot guarantee how a particular site will behave. Set input_control in confirm to always ask or in disabled to turn off the new controls. Stop with Ctrl+Alt+Esc. Use voice for “click here” so sending the command does not move the pointer. The shortcuts are allowlisted. Avoid typing secrets. Native input can affect real apps, and focus changes or administrative windows can block it.

## Voice and video controls

Say “Hey Siri”, pause for the Recording indicator, then say “Open ChatGPT” or “Click the skip ad button”. The dashboard also has dedicated buttons. A direct request for either action runs without an extra dialog unless chatgpt or skip_ad is listed in confirm. Disabled tools remain blocked. A proposed action from a model still needs approval. ChatGPT opens in your regular Opera GX profile by default.

Keep the video tab in the frontmost browser. Skip Ad inspects Windows accessibility buttons in visible Edge, Chrome, Brave, Opera, Vivaldi or Firefox windows. A bare “Skip” control is accepted only for a window whose title contains YouTube. A matching enabled button is invoked once. If no such control appears, a unique OCR text match needs confirmation. A disabled control is never forced. Disappearance of a button does not establish that a video resumed. Video audio can interfere with speech. Use the dashboard button or hold Talk if needed.

## Data and permissions

- Wake listening remembers the local toggle in %LOCALAPPDATA%\NOVA\wake.enabled. Emergency stop disables it across restarts. New installations start off. Cloud transcription never automatically arms wake listening on startup. Local recognition processes audio in memory. Selecting OpenAI speech explicitly enables uploading recorded commands and follow-ups. Avoid sensitive speech.
- Review roots before first file search. The initial search indexes configured folders. Use **refresh index** after changes. Indexing stores filenames and supported text locally in SQLite. It can include private content. Use narrow roots. Sync-only items, hidden names, selected secret-like filenames and junctions are skipped where detected. These checks cannot identify every secret.
- The database, browser profile, downloads, screenshots, logs and settings live under %LOCALAPPDATA%\NOVA. They rely on Windows account protection. The database is not independently encrypted. Keep API keys in environment variables or the local .env outside OneDrive. Never enter secrets in chat.
- Detailed activity logging defaults off and is separate from saved chats. State transitions and learning metadata are retained for 14 days by default, with pruning on startup. Setting history to true stores redacted requests and results. Recent conversation and saved preferences can inform a model request. External model requests require approval. Activity can be cleared from its panel. Forget removes the memory row. It does not scrub past logs or the in-session context. Delete any saved chats containing the information and clear activity if needed.
- Set disabled to a list of tool names to block direct calls. Set confirm to require extra prompts. These are application controls, not a security sandbox. Generic UI tools can still affect other apps. Avoid approving interactions with terminals, payment pages, account settings or untrusted content. No shell tool is registered.
- To reset personal data, close Siri and back up the local folder first. Removing nova.db and its associated -wal and -shm files resets memory, search and activity together. To clear browser sessions, review the browser profile used by Siri before removing any data. Review screenshots and downloads separately.

## Live YouTube check

With Siri running and listening, speakers unmuted at a comfortable level, and no other active browser task, run from PowerShell in the project directory.

    & "$env:LOCALAPPDATA\NOVA\venv\Scripts\python.exe" .\check_youtube.py --voice

The optional test plays public videos with audio in a temporary browser session. Leave the test window in front. It uses synthesized speech through the actual microphone, observes YouTube's Skip click, then checks that main playback advances. Without --voice the test sends the same command directly to the agent. Ad availability varies. It will report no verified skip if no skippable ad appears.

## Verification

    powershell -NoProfile -ExecutionPolicy Bypass -File .\test.ps1 -Desktop -Brain

The suite opens a temporary browser profile and serves a loopback page. Desktop runs a synthesized voice command and opens Calculator. Close Calculator first. Brain checks the local model. Run tests with Siri closed so hotkeys are available. The smoke run writes smoke.png to the local data folder.

Read [architecture](ARCHITECTURE.md), [provider setup](INTEGRATIONS.md), [troubleshooting](TROUBLESHOOTING.md) and [build status](BUILD_STATUS.md).

## Changing Google Calendar events

Ask “Do I have exams this month?” or “Check my calendar for interviews next week.” Siri searches your primary calendar using local dates. Weeks run Monday through Sunday. Follow up with “What about next month?” to keep the same filter. Exam searches flag practicals and assessments separately when their exam status is unclear.

Siri shows a topmost desktop banner and plays a Windows notification sound ten minutes before primary Calendar events, including individual recurring occurrences. All-day reminders arrive at 11:50 PM local time the previous night. Right-click Siri in the system tray to toggle **Calendar reminders · 10 minutes before**. Closing the window keeps Siri running. Quitting from the tray stops reminders.

Siri checks Google about once per minute and keeps the next two hours in memory. If the laptop wakes or Siri starts inside the ten-minute window, it can still remind you before the event starts. With Speech enabled, Siri also reads the event title and local start time aloud using the local Windows voice. Uncheck **Speak calendar reminders** in the tray menu to keep the banner and chime without reading event details aloud. The banner appears near the lower-right corner for 90 seconds or until you dismiss it. It is separate from Windows Notification Center. System volume and sound settings affect the chime. Only hashed occurrence identifiers and timestamps are stored for reminder deduplication.

Use **Plugins → Connect Google** or **Enable event editing**. Choose your Google Desktop OAuth JSON and grant access. Siri changes only your primary calendar. Use the event title and original date when editing.

- Add Study time tomorrow at 3 PM for 30 minutes to my calendar.
- Move Study time tomorrow to 4 PM.
- Rename Study time tomorrow to Group study.
- Delete Group study tomorrow at 4 PM from Google Calendar.
- Add Campus holiday on January 26 all day to my calendar.

Timed events default to one hour in laptop-local time. Use today, tomorrow, a weekday, a month and day, or YYYY-MM-DD. Say AM or PM or use a 24-hour time with minutes. Change titles and times separately. If multiple events match, repeat the request with the start time. Deleting requires confirmation even with Auto-approve enabled. Changes to a repeating event apply only to the matching occurrence. Use Google Calendar directly for invitations, shared events or series-wide changes.

## Planner and Studio

Select **Planner** in the sidebar. Use **New task** to set a priority, duration and optional local deadline. Pick a task to edit or complete it. **Commands** shows examples you can type or say. Use the ID from your own Planner in place of each example number.

| Goal | Example |
| --- | --- |
| Add work | Add task finish lab report due tomorrow at 4 pm high for 45 minutes |
| Split work | Add subtask to 1 proofread |
| Review the day | Plan today |
| Check tomorrow | Plan tomorrow |
| Get weather and a plan | Morning briefing |
| Focus | Start focus timer for 25 minutes |
| Record a habit | Add habit Walk |
| Check in | Log habit 3 |
| Review progress | Weekly review |
| Remember a decision | Save project note Use SQLite for the prototype |
| Find local content | Search workspace prototype |
| Ask the local model | Ask my notes which database did I choose? |
| Remove a stored copy | Forget document 9 |
| Study | Quiz from notes operating systems |
| Practice oral exams | Viva from notes database design |
| Schedule revision | Revision plan graphs, trees, sorting by 2027-12-15 |
| Track attendance and grades | Add course Algorithms 32/40 4 9 |
| Make a card | Add flashcard CPU stands for what? \| Central processing unit |
| Practice a card | Quiz me |
| Reveal the answer | Show answer 7 |
| Schedule the next review | Card 7 easy |
| Export a checklist | Export tasks as html |

Plans use your primary Google Calendar and suggest open periods between 08:00 and 21:00. They do not create calendar events. All-day events block the day. If Calendar cannot be checked, Planner shows your backlog. Set a deadline to receive a reminder ten minutes before it or at the next check if overdue. Siri must be running, including in the tray. Focus timers also work in the tray. The optional briefing runs once between 07:00 and noon, with a review between 19:00 and 23:00. Enabling it allows background Calendar and configured city weather lookups. Speech follows Siri's speech preference.

Course inputs are sessions attended/held, credits and grade points out of ten. Reuse the same course name to update it. Flashcard ratings are again, good and easy. Choose a future revision date and separate topics with commas.

**Import text** stores a local copy of readable PDF, DOCX, TXT or Markdown text. Extraction is limited to 12 MB, 40 PDF pages and 150,000 characters. Scans need OCR first. Notes, documents, tasks and study record contents use Windows account encryption. These commands stay out of ordinary chat history. Forgetting a document removes the Planner copy only. Semantic search reranks up to 128 candidate passages and returns up to four. On a new installation, select **Install local semantic search** if offered. Without the model, keyword search still works. The local model can make mistakes, so check the included excerpts.

**Export tasks** and **Export notes** support HTML, DOCX, PPTX and XLSX. Confirm to write an unencrypted copy under %LOCALAPPDATA%\NOVA\Exports. Open an HTML copy on a phone for a portable checklist. Checkmarks in that copy do not sync.

### Studio

Choose an account and select **Connect**. For Google, connect Calendar in Plugins first. Enable the corresponding Gmail, Drive, Docs, Sheets or Tasks API in the same Google Cloud project and approve each desired service separately. For GitHub use a personal token with notification read access. For Notion use an integration token and share the desired pages with the integration. Disconnect removes the local credential. Revoke provider access separately if needed.

| Service | Example |
| --- | --- |
| Gmail | Inbox digest |
| Gmail | Draft email person@example.com \| Subject \| Text |
| Gmail | Archive mail MESSAGE_ID |
| Drive | Drive search lecture |
| Docs | Google doc Title \| Content |
| Docs | Append doc DOCUMENT_ID \| Paragraph |
| Sheets | Append sheet SPREADSHEET_ID \| First cell \| Second cell |
| Google Tasks | Sync Google Tasks |
| GitHub | GitHub notifications |
| Notion | Notion search prototype |

Inbox digest lists up to six unread subjects and available snippets. Drafts stay unsent. Remote writes and task sync require explicit approval. Sync creates a dedicated Siri list visible in Google Tasks on your phone. Run sync again to exchange titles, completion and dates. Times, priorities and parent links stay local. New phone dates default to 18:00. Conflicts require review. Deletions are not propagated.

For Siri-built web projects, use **Snapshot** before editing. **Restore** saves the current source first and restores the latest source and tests. Rebuild any packaged copies separately. **Test** runs the saved UI tests in an offline browser. **Git status** reads an existing project repository. Studio also shows processor and memory use when opened. Optional idle unloading releases the local language model after 15 minutes without a task. Below 2 GiB of available RAM, new model sessions use at most 4096 context tokens unless memory_guard is disabled in settings.

For a visual click with an explicit follow-up check, use **/visual_click "Window title" "Button text" "Expected new text"**. Siri checks for newly visible text without repeating the click. Visible text alone cannot verify a remote transaction.

## Mobile control with TwinDesk

Use **Studio → Open TwinDesk** for the verified 3.6.5 portable Windows build if present. Otherwise launch [TwinDesk](https://github.com/InukaAsith/TwinDesk/releases) yourself. Use the standard Android app, open Connection, then pair by QR or Nearby. Compare the displayed codes on both devices. Only pair a device you recognize.

In TwinDesk, open **General → Plugins & Modules → Open → Browse**, install **AI agents** and restart TwinDesk if requested. Turn on **Let AI agents use TwinDesk** and choose **Let an agent ask to be added**. In Siri select **Studio → Connect TwinDesk**, compare the code with the prompt in TwinDesk, and accept only if they match. Choose **Phone status** to verify. The phone and computer must stay connected. The mobile agent uses the local TwinDesk MCP server and protects its agent key with Windows account encryption.

Start with device status only. Choose other permissions in TwinDesk as needed. If multiple Android phones are visible, limit Siri to one phone there before sending actions. Remove Siri in TwinDesk to revoke access.

Try “What is my phone battery?”, “Open Maps on my phone”, “Pause music on my phone”, “Turn on my phone flashlight”, “Ring my phone”, “Stop ringing my phone”, “Check phone notifications”, “Check missed calls”, “Copy to phone shopping list” or “Send file C:\Example\report.pdf to my phone”. TwinDesk requires separate app, file and Android permissions for some operations. An accepted command does not confirm its physical effect. Check the phone before retrying. Notification text stays out of the model context.
