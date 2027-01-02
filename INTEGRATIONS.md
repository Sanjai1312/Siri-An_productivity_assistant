# Integration setup

Use Settings, save and restart. Keep provider keys in environment variables or %LOCALAPPDATA%\NOVA\.env using the names in .env.example. This file is plaintext. Do not paste keys into the settings editor. The model field should be blank for defaults. Switching providers may require changing the model as well.

| Selection | Requirements |
| --- | --- |
| auto | Gemini slots 1 through 3, Groq slots 1 through 3, then local Qwen. Images use the local vision model. |
| local | CPU Qwen for text and SmolVLM for images. No key. The runtime switches models on demand. |
| ollama | Running local Ollama with an installed model. Default qwen2.5:3b via loopback port 11434. |
| openai | OPENAI_API_KEY and access to the selected chat model. Default gpt-4o-mini. |
| claude | ANTHROPIC_API_KEY and a model ID available to your Anthropic account. |
| compatible | Set compatible_url to the provider's HTTPS API base including /v1, set model, and use NOVA_API_KEY if required. |
| vision | Enabled locally by default. For a hosted provider, choose an image-capable model. Set vision to false to use Windows OCR alone. Try /screen Calculator "Describe this window". Visual questions use only the named window rectangle or active NOVA browser viewport. A separate screenshot command includes all monitors. Close private windows first. /visual_click Calculator Seven requires an exact unique OCR match and approval. Prefer /desktop Calculator click Seven. |
| speech | local by default. Use base.en for English or tiny for multilingual recognition. Set whisper to an available faster-whisper model size or directory. Non-bundled models may download on first use. Set language to an empty string for automatic detection. Device cuda needs matching CTranslate2 GPU libraries. speech set to openai uploads recorded requests using OPENAI_API_KEY. |
| voice output | Windows SAPI default voice. Rate from -10 to 10, volume from 0 to 100. The wake phrase must use words in the English Vosk vocabulary. |

## Image generation

The local generator uses [SDXL Lightning](https://huggingface.co/ByteDance/SDXL-Lightning) with the [four-step Q5_0 checkpoint](https://huggingface.co/mzwing/SDXL-Lightning-GGUF). It also supports [DreamShaper 8](https://huggingface.co/Lykon/DreamShaper) for detailed images and [SD-Turbo](https://huggingface.co/stabilityai/sd-turbo), a [quantized checkpoint](https://huggingface.co/Green-Sky/SD-Turbo-GGUF) and the Windows Vulkan build of [stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp). Review the model card and license before deployment. Weights and executables are separate downloads.

Run `.\image_setup.ps1` from the application folder to install DreamShaper 8. Use `-Model lightning` for SDXL Lightning and its [FP16-compatible decoder](https://huggingface.co/madebyollin/sdxl-vae-fp16-fix). Existing Lightning installations need to rerun this setup with the same destination. Use `-Model fast` for SD-Turbo alone or `-Model both` for DreamShaper and SD-Turbo. It verifies the runtime archive and model against pinned SHA-256 digests. To use another drive, pass `-Destination D:\NOVA\Models\SiriImage` and set image_model_dir in Settings to that directory. Restart Siri. The image_backend options are vulkan0, vulkan1 and cpu. Choose the GPU index shown by the runtime's --list-devices command. Set `image_quality` to `lightning` to select SDXL Lightning exclusively. Other options are `quality`, `fast` and `auto`. Auto chooses the first installed model in order of SDXL Lightning, DreamShaper 8 and SD-Turbo. The `image_steps` setting applies only to SD-Turbo and accepts 1 through 4. See the user guide for the optional hosted provider.

## Read APIs

- Weather queries use Open-Meteo geocoding and current conditions without a key. Specify the city or set city.
- /api github "desktop assistant" queries public repository search.
- /api news "technology" uses Google News and /api search "query" uses the free search chain below.
- /api calendar and /api mail require a valid delegated Microsoft Graph bearer token in GRAPH_TOKEN with calendar or mail read permission for the signed-in user. Supply and renew the token yourself. The adapter retrieves subject and date fields. No OAuth flow or sending is provided.
- Add an entry under apis in Settings for your trusted JSON GET service. Example shape follows. The URL is illustrative. Omit env for public APIs.

      {"myservice":{"url":"https://example.org/search","param":"q","env":"MY_SERVICE_TOKEN"}}

  Invoke with /api myservice "query". Requests use a bearer token when env is set. A short numeric Retry-After can be retried once.

## Browser and messaging

Opera GX is the default. Set browser to msedge for Edge or chrome for Google Chrome. Regular GX launches use the installed opera.exe. Playwright calls use the OperaGX directory in NOVA local data. Sign in manually in the dedicated NOVA profile. Complete challenges yourself. For a landing page with no verified login, do not assume your account is active. Inspect the account before proceeding.

Try /chat exact_username "Draft text" draft instagram. The adapter looks for English accessible search, chat, header and message controls. For an already open compatible page use /chat exact_username "Draft text" draft current. Other modes are read, send and call. Use an empty quoted message for read or call. Review account, recipient and content in the visible conversation before approving any action. A new visible message is not a delivery receipt. A call interface is not proof someone answered.

Music search uses YouTube or Spotify Web. YouTube requests confirmation of the selected result and checks for active video. That can include advertising. Spotify opens search for manual selection. No restrictions are bypassed.

## MCP

/mcp nova discovers the included server. /mcp nova system_status invokes it. Register only trusted programs or endpoints in the servers object. Keep the existing nova entry. A stdio registration contains command and an args array. A hosted registration contains url and optionally env naming a token environment variable. Supply structured arguments using /["mcp","serverName","toolName",{"field":"value"}].

Review the command or endpoint and arguments each time. Discovery itself can start a program. External servers are not sandboxed. To use the read-only server in another client, set command to the absolute path of %LOCALAPPDATA%\NOVA\venv\Scripts\python.exe and args to an array containing the absolute path of server.py. The built-in server denies status when disabled or set to interactive approval.


## Google Calendar

Say **check tomorrow’s schedule in Google Calendar** or **what’s on my calendar today**. Without a connection, Siri requests the day view in your browser and marks the result for review. The default Google web account may differ from the account used for the API.

For summaries, set GOOGLE_CALENDAR_TOKEN in the local environment to a valid Google OAuth access token with calendar.events.readonly access and restart Siri. Use a read-only token. It expires and must be renewed externally. Siri reads the primary calendar using laptop-local day boundaries and displays event times and titles. The existing Microsoft Graph calendar command is separate.

Use Plugins > Connect Google to select a Google OAuth Desktop app client JSON and approve event access on calendars you own. Siri uses only the primary calendar. Existing read-only connections keep working for summaries. Choose **Enable event editing** to upgrade. Siri stores the resulting authorization with Windows DPAPI and refreshes access locally. Disconnect removes this local authorization. To fully revoke it, use https://myaccount.google.com/connections and remove any separately configured environment access. A saved Google sign-in takes precedence over the environment variable.

## Automatic model fallback

Open Settings > Gemini and Groq API keys. Enter keys in the masked fields and select Save and use Auto. Saved secrets are encrypted using Windows DPAPI for this Windows user. Use Clear saved on individual rows to remove a saved key. The optional environment alternatives GEMINI_API_KEY_1 through GEMINI_API_KEY_3 and GROQ_API_KEY_1 through GROQ_API_KEY_3 fill empty slots. Never put raw keys in the settings JSON or chat.

Auto skips empty slots. Before cloud use, the app asks once per model request about the named providers and includes recent context in the request. Declining cancels. Each cloud attempt uses a four-second connection timeout and a ten-second read timeout (60 seconds for code and long answers). A reply that reaches the length limit is kept and labelled. An unavailable provider, empty reply or HTTP error advances to the next slot. Safety refusals stop the request. If every configured key fails, the text model runs on the laptop. Provider usage limits and charges still apply. Change gemini_model and groq_model in Settings if needed.

For a new installation run models.ps1 -Brain -Upgrade3B to download the CPU runtime and both Qwen models. To install 7B and the Vulkan runtime, run models.ps1 -Upgrade7B -Vulkan -ModelDir D:\NOVA\Models. Set local_7b to the folder containing both verified GGUF shards. The gpu_layers setting controls how many layers run on Vulkan0. On this laptop 19 layers fit the GTX 1650 Ti. Set local_7b to an empty string and gpu_layers to 99 to use GPU-accelerated 3B. For CPU only, use 0 layers. Restart after changing settings. If the configured model fails to start, Siri tries qwen-3b.gguf on CPU, or qwen.gguf if 3B is absent.

## Multilingual local voice

Select **Settings → Local speech recognition** (the menu below the microphone) and choose TinyASR automatic detection or a specific language. Save and restart. Keep speech set to local. Wake with **Hey Siri**, or use Wake Siri or Hold Talk. Speak one language per request for best results. Vosk still detects the English wake phrase. Speech recognition, chat generation and spoken output are separate. The chat model receives the detected language for voice replies. Direct Windows command patterns are primarily English.

To install all language packs on a fresh machine use setup.ps1 -TinyASR. To install them separately, run the venv Python with install_tinyasr.py and an optional destination folder, then set tinyasr_dir to that folder in Advanced settings. The default folder is %LOCALAPPDATA%\NOVA\tinyasr. The pinned [TinyASR runtime, TinyLID and models](https://github.com/dkaraush/tinyasr/tree/c2e03f26442ab2e4b9e14c3919a85eede2f86d84) are verified against the upstream Git blob IDs. Only one recognition pack is loaded at a time. Local multilingual Whisper tiny handles missing packs or an empty decode. preferred_languages biases language detection toward English, Tamil and Hindi. Pin a language for ambiguous short phrases or closely related languages like Hindi and Urdu.

English speech uses Windows SAPI. Other languages use eSpeak NG where supported and can sound synthetic. Text remains available when a voice is missing. Run check_tinyasr.py to test English recognition, fallback and Tamil/Hindi synthesis without playing audio. The optional test directory accepts 16 kHz mono signed 16-bit little-endian recordings named ta0.pcm, hi0.pcm and so on.

## Public research in Siri

Siri automatically checks public sources for questions such as “Who is the current prime minister of India?” and “What's happening with ISRO today?”. It uses English phrasing to recognize changing facts. Time, weather and calendar requests keep their dedicated tools. The automatic route sends the question to the selected search provider without chat history. Keep private details out of public questions.

Open **Plugins → Free search · Tavily and Exa**. Add either or both keys from [Tavily](https://app.tavily.com/) and [Exa](https://dashboard.exa.ai/). Use only free accounts without a payment method, paid credits, pay-as-you-go or auto-recharge. Confirm and save. The next lookup uses the new keys. Windows protects the keys for your user account. To disconnect, select the remove checkbox and save.

Siri tries Tavily Basic, then Exa Auto, then Google News India for current events or Wikipedia for other questions. An unavailable provider, exhausted quota or empty result moves the query to the next source. The same public question may reach multiple providers. Explicit news and GitHub release commands bypass both keys.

The local counters allow 1,000 Tavily attempts and 1,400 Exa attempts per UTC calendar month. Each search reserves a slot before dispatch, even if it times out. Quota refusals pause that provider for the month. Tavily's plan usage is checked before searches. The counters cannot verify Exa billing settings or account for other clients. Keep billing disabled at the providers. See [Tavily credits](https://docs.tavily.com/documentation/api-credits) and [Exa billing](https://exa.ai/docs/admin/billing).

Sources can lag events and do not supply guaranteed real-time market quotes or sports scores. For automatic questions Siri declines to present an offline copy as current. The corresponding MCP kinds are `current` and `office`.

Ask “Hey Siri, look up quantum computing” or type `/rag What is quantum computing?`. Siri starts the local **research** MCP server on demand over standard input and output. No listening port or separate background service is required.

* Check configured providers and local counters with `/mcp research research_status`. Search results identify the responding source.
* “Latest news about ISRO” or `/news ISRO` returns Google News India headlines from the past seven days with publication dates and links. These are headlines only.
* `/release ollama/ollama` checks the latest published release for a public GitHub repository.

Siri sends the search phrase to the selected source. Use public information only. SQLite FTS5 ranks passages with BM25 and returns up to four distinct HTTPS sources. For general lookups the configured language model receives the question and passages, which can leave the device in cloud mode. Siri shows excerpts if the generated answer lacks usable citations. Check the linked sources for important details.

The service tries a live lookup first. If the provider fails, it can return a dated offline copy for the same query and provider. The cache at `%LOCALAPPDATA%\NOVA\research.sqlite3` holds up to 100 results. Entries older than 24 hours expire on the next lookup. Chat history is separate.

In **Plugins → MCP**, choose **research** and list tools. Run `retrieve` with `{"query":"ISRO","kind":"news"}`. Supported kinds are `web`, `wiki`, `news` and `release`. To use this server from another local MCP client, set its command to the Siri environment's Python executable and pass the absolute path of `rag_server.py` as its sole argument.
