# Siri for Windows - User guide

Siri is a Python 3.11 and PySide6 desktop assistant. It runs locally by default. It can plan and perform supported actions with supervision. Read [verification and limits](BUILD_STATUS.md) before relying on an action.

## Using the specialist agents

Watch **Agent activity** while Siri works. The supervisor assigns steps in sequence, and the reviewer checks each result before the next handoff. Try these requests.

- **Status then show memory** uses the Information and Memory specialists without a model call.
- **Summarize my latest campus PDF** searches your configured folders, reads the latest matching file and summarizes the first 5,000 characters. Siri checks that the supporting excerpt occurs in the document and allows one correction. This checks the quote, not every claim. Configured cloud providers may receive that excerpt under the existing sharing settings.
- **Write a Python function to merge sorted lists and verify it** requests an extra model review. Python code blocks are compiled for syntax without executing generated programs. A failed check can trigger one revision. The reviewer can miss bugs.

LeetCode and constraints-based prompts also trigger the extra review for code. Set code_review to false in Settings to skip that model pass. Syntax checks remain active. Coding drafts appear as they stream, while speech waits for the final result. Model review and revision can increase latency and provider usage.

A missing or uncertain result stops the remaining steps. Check the target before issuing another request. Actions already taken stay in effect. Use **Clear activity and learning** to remove remembered check categories. Your saved chats and explicit preferences have separate controls.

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
