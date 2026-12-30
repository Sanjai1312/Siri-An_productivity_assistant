# Troubleshooting

- **No window.** Run the following from the project folder in PowerShell to see startup errors. Check %LOCALAPPDATA%\NOVA\errors.log. If custom settings are corrupt, close the app and rename the local settings.json to settings.backup.json.

      & "$env:LOCALAPPDATA\NOVA\venv\Scripts\python.exe" .\main.py

- **Model missing or checksum mismatch.** Check disk space and network access. Inspect the failing file in %LOCALAPPDATA%\NOVA. Move that file aside before rerunning setup. Check model.log for runtime failures. The default setup needs downloads from PyPI, GitHub, Hugging Face and alphacephei.com. Direct commands work without the language model.
- **Wake word misses.** Enable Windows microphone access for desktop apps. Select the right input, save and restart. Wait until the listening label appears. Separate the phrase and the command. Use Hold Talk in noise. During video playback, pause after the wake phrase and say “Click the skip ad button”. A Skip Ad dashboard button is also available. Keep the desired browser window above other browsers. If a video service exposes no enabled control, NOVA will not force a skip. Run check_voice.py to test synthetic audio independently. Shortcuts require an unused Windows key combination and a single app instance.
- **No sound.** Enable Speech and check the Windows output device, volume and installed SAPI voices. The assistant suppresses recognition during its own speech. The local wake toggle persists between launches. Stop switches it off until re-enabled. Stop immediately with Ctrl+Alt+Esc.
- **Browser fails.** Close conflicting NOVA instances and accept the browser's own setup prompts. Use /tabs, /tabs 1 and /web inspect. Check sign-in manually. Never retry a send or call until you know what happened.
- **Automation uncertain.** Use windows, then /controls with a unique window title. Keep the window visible, unlocked and at normal privileges. Avoid moving the mouse while an action runs. UI Automation cannot operate every app. Accessibility, language, display scaling and system prompts affect results.
- **File absent.** Check the roots setting and local availability, refresh index, then use fewer words. Scanned PDFs need OCR elsewhere. File opening is restricted to folders and selected extensions.
- **Unexpected plan.** Decline it. Try a direct command from /help. The small model may invent parameters or provide an answer instead of calling a tool. Use a stronger provider for complex reasoning. Confirmation dialogs have a timeout that counts against the task budget.
- **Pending stop.** A running library call can continue until its own timeout. Stop prevents subsequent checked steps. Check affected apps for partial effects before restarting a task.
