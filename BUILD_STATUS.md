# Siri verification report

## Opera GX ChatGPT dictation

The live microphone test used the actual dashboard, voice profile and normal Opera GX ChatGPT tab, with a test guard allowing only the requested weather draft. Opera exposed no editor in its accessibility tree. Local OCR and a guarded click located the empty composer. After adjusting for a blinking caret, the second live run typed and verified only weather without pressing Enter. The orb was visible on all 342 samples from recording through transcription. OCR can still fail with changed layouts, languages or obscured browser controls. check_chatgpt.py is read-only. check_live_weather.py requires an empty ChatGPT tab and the regular listener to be closed.

## Live personalized wake check

With an audible YouTube video playing in an isolated Opera GX test window, the original verifier rejected two Hey Nova samples and three Hey Siri samples. After recalibrating only the three wake embeddings, allowing 200 ms for a partial wake phrase to finish and weighting echo by energy, the shared verifier accepted three Hey Siri attempts at video times 10.8, 16.7 and 22.9 seconds. The diagnostic did not submit a command or save microphone recordings. The test is specific to this speaker, microphone and playback level. Earlier sections describe previous versions under the NOVA name.

## Personal wake voice and playback

The latest build requires enrollment before hands-free use. check_enroll.py exercises the five-step dialog, encrypted reload, wake and command verification with synthetic inputs. check_speaker.py compares three Windows voices and simulated overlap. check_overlap.py is an opt-in audible test using the real microphone and Realtek loopback plus a simulated near speaker. It never submits a command. This does not measure accuracy on the owner's voice. Previous tests that expected the laptop speakers to wake NOVA predate playback suppression.

“Close to Opera GX browser” now resolves to a confirmed Opera GX window action. The close test uses mock windows to avoid closing the user's browser.

## Background launch and WhatsApp Desktop

Launching the installed Startup shortcut opened NOVA hidden with local listening enabled. A repeat background launch kept the dashboard hidden. A manual launch restored the same window and closing it hid it again. This test did not reboot Windows.

The first speaker test did not detect the wake phrase in the test window. The next live speaker-to-microphone test displayed the orb and “Open the WhatsApp” brought the installed WhatsApp Desktop window to the foreground with NOVA hidden. No messages were sent. Wait for the orb before giving a command, especially with other audio playing.

Tested on this Windows 11 Home x64 laptop with Python 3.11.9, about 24 GiB RAM, CPU inference and installed Microsoft Edge. No external account, paid API or live recipient was used.

## Floating voice indicator

The Qt overlay test verified a transparent background, animation and microphone response, bottom-right placement, preserved foreground focus, Windows click-through hit testing, and timer shutdown after fade. A live acoustic wake test used Windows speech through the speakers and microphone with the dashboard minimized. The overlay appeared, focus stayed in the previous app and the overlay returned to standby. Only a single display at 125% scaling was available. Exclusive fullscreen software can cover desktop overlays.

## Mouse and keyboard approvals

Explicit low-risk input no longer needs a dialog. The Notepad and Calculator test checks that regular typing, Ctrl+A, named and pointer clicks and Calculator Backspace execute without prompts. Only Ctrl+S prompted before cleanup, and closing the temporary document needed approval. The disposable GX page rejected all approval requests. Routine input still worked, while Enter and the Send button each requested permission once and did not send anything. Input targeting relies on Windows accessibility labels, so unfamiliar or ambiguous controls can still need review.

## Windows-wide controls

Ordinary input no longer uses a browser fallback. An explicit app name, the active app or the last external window determines keyboard focus. Point clicks resolve the actual window at the captured screen position. The desktop integration test check_windows.py verified text replacement and the saved file contents in a temporary Notepad tab. Calculator accepted a named click, a pointer click and Backspace. The observed results were 7, 77 and 7. The first Notepad run did not verify its text during startup. Typing now waits for the focused editor, and the repeat check passed. Secure prompts and privileged targets are outside this verification.

## Opera GX and native input

Opera GX is selected in NOVA. Normal website launches use the installed GX application. Browser automation uses Playwright with an independent GX profile. Startup navigation was moved to a new tab after a Speed Dial redirect interrupted the initial test.

The check_gx.py integration test drove a visible, disposable Opera GX page. Page assertions verified a physical click by name, mixed-case Unicode typing, Ctrl+A and replacement text, pointer displacement and wheel scrolling. The test approves actions scoped to its own test window. Additional tests exercise focus loss, disabled tools, rejection and command parsing. Right-click, dragging, and other app-specific shortcuts require manual checks. No Windows-wide browser association was changed.

All 26 automated tests passed. In the acoustic GX fixture test the first attempts were misheard. A slower synthesized command after a short pause successfully triggered the running app, removed the enabled Skip Ad button and produced the expected page state. Live voice recognition remains sensitive to timing and noise.

Two real YouTube videos played with sound on in the separate GX profile. Neither served a skippable ad during the observed period. The earlier verified live ad skip below was in Edge.

## Live YouTube test · 27 December 2026

The installed app skipped a real YouTube ad in Edge on https://www.youtube.com/watch?v=evQsOFQju08 with sound enabled. A separate text-command run also passed. The first video played without a skippable ad and was not counted as a successful skip.

- Windows speech played “Hey Nova” through the speakers. After the microphone activated, it played “Click the skip ad button.” The ad was advancing with its visible Skip button enabled at 8.32 seconds.
- The page observed a trusted click on YouTube's own Skip control at 12.84 seconds. NOVA logged a successful skip_ad action in 0.95 seconds, excluding recognition. The player exited ad mode and the main video advanced from 1.16 to 2.97 seconds with sound on. Wake listening resumed.
- The app's existing button handling passed. The new opt-in check_youtube.py independently checks the click and actual playback. It uses a temporary Edge profile, and does not inject ads or change playback position. A run with no available Skip control is inconclusive. This test covers synthesized speech heard through the live microphone, not every voice, device, playback volume or browser.

## Live update

- The running Qt dashboard was tested acoustically with Windows speech played through this laptop’s Realtek speakers and picked up by the microphone array. No recorded audio was saved. The original direct wake and calculator recognition checks passed. A live status request executed and the wake listener rearmed. These tests use synthesized speech in the room, not a recording of the owner’s voice.
- After some unreliable tiny-model transcripts, the local English default was upgraded to faster-whisper base.en. The final running app recognized “Open ChatGPT”, opened chatgpt.com in Edge, then recognized “Click the Skip Ad button” in a separate live test. A controlled Edge page confirmed its button was removed and the resumed marker appeared. The listener rearmed. A separate disabled-control test stopped without clicking.
- The real Windows Calculator displayed 444 for 37 × 12. The workflow verified this against independent arithmetic. Windows OCR read 444 and SmolVLM identified Calculator. In real Edge, NOVA followed Tutorial from Python documentation, verified the heading and URL, and the local visual model described the Python tutorial. No private ChatGPT messages were sent.
- Reproduction commands use the virtual environment Python. Run check_spoken.py with the app listening to test the fixture, or add --chatgpt for real navigation. check_audio.py tests a direct acoustic round trip. Close NOVA first for that test. check_skip.py tests accessibility. check_workflows.py demonstrates real site, arithmetic and local vision activity. It prints observations for manual inspection and closes its temporary browser and Calculator. Use a quiet room and avoid changing focus during the test.
- Optional hosted vision, the owner’s accent, loud playback, other browsers and complex autonomous workflows still require independent verification.

## Earlier checks

- Installed a dedicated virtual environment. pip check reported no conflicts. Reran setup.ps1 against the installed environment and verified model checksums. Launched launch.cmd and observed the responding NOVA window. The dashboard smoke check executed a two-step task, checked both shortcut registrations, disarmed voice and rejected a stale transcript.
- 20 automated tests passed in test_nova.py. Coverage includes planning, permission denial, cloud consent, timeouts, cancellation, recovery, workflows, feedback, SQLite persistence across connections, incremental FTS updates, DOCX extraction, configuration, API mocks, low-confidence vision rejection, actual Edge on loopback and local MCP.
- Edge verified navigation, field entry, button effects, download, silent audio playback and pause, and a message on a local fixture. Guided browsing used simulated model decisions against that real page. MCP discovery and system_status worked before and after Playwright.
- Windows SAPI generated test audio. Local Vosk detected the wake phrase. CPU Whisper transcribed “Open the Calculator.” The desktop check passed it through the agent with narrowly scoped test approval, verified the window and read Calculator's accessible controls.
- llama.cpp served Qwen locally. Live inference produced valid plans for status, windows and opening Calculator. The status call executed. Open-Meteo returned live London conditions in a separate test. WinRT returned media session state. No personal playback was changed.

## Requires manual verification

Owner-specific speech accuracy, sustained wake reliability, noise handling, GPU, multiple displays, actual hotkey presses, non-English speech, remote model and vision providers, hosted MCP, authenticated messaging, calling, media services, external search, mail and calendar. Test unfamiliar workflows on disposable content first.

## Remaining gaps

- Supervised automation only. The small model has a limited context, and plans can be wrong. Browser observation is bounded. Desktop workflows can attempt up to five approved unique control actions before checking for target text. Visual verification cannot prove arbitrary task completion. Login and ambiguous recipients require manual resolution. No automatic background service or restart recovery.
- Stop is cooperative. Some OS, model, Playwright and server calls cannot be interrupted mid-call. Earlier actions are not rolled back. A visible change does not establish delivery, download safety or a successful business outcome.
- Local search uses FTS with optional model keyword expansion, without vector embeddings or document OCR. Refresh is manual. Learning ranks a small set of alternatives. It does not retrain models, infer long-term contact preferences or reconstruct past listening history.
- No dedicated credential vault, automatic token refresh, full OAuth, independently encrypted index, standalone installer executable or general-purpose file modification. Integration adapters require matching APIs and UI labels. No blanket claim of live site compatibility.

## Next improvements

Prioritize live voice calibration, a consented test account for site-specific validation, stronger per-action verification and isolated cancellable execution. Add encrypted storage and managed OAuth before retaining sensitive personal data.
