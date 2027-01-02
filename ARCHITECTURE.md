# Architecture

[![Explore the animated multi-agent flowchart](docs/workflow-preview.svg)](https://siri-workflow.vercel.app/)

[Open the live source map](https://siri-workflow.vercel.app/) · [Offline flowchart](docs/Siri-Workflow.html)

## Core desktop architecture

[![Siri architecture showing the task queue, agent, permission checks, model router, memory, tools and response signals](docs/architecture.png)](docs/architecture.png)

[View full size](docs/architecture.png)

## Supervised execution

The desktop worker owns one Supervisor, one Brain and one Store per Agent. The agents run sequentially on the worker to preserve COM and Playwright thread affinity. Their separate policies and prompts share the same model router and cancellation state.

~~~mermaid
flowchart TD
    UI[Dashboard] -->|queued goal| A[Agent]
    A --> S[Supervisor]
    S -->|plan or draft| B[Shared Brain]
    S -->|validated assignments| T[Specialists]
    T -->|tool call| P[Agent permission checks]
    P --> R[Tool registry]
    R --> V[Reviewer]
    T -->|draft or excerpt| V
    V -->|bounded correction| T
    V -->|result or stop| S
    S -->|TEAM and progress events| UI
    S --> M[(Local SQLite)]
    M -->|recent check category| T
~~~

The supervisor validates the full tool queue and checks disabled tools before dispatch. Each specialist can use only its assigned handlers through the dispatcher. Browser navigation and visual workflows keep their internal observation loops. Conversation, code generation, planning and model review use separate calls to the shared Brain. A reviewer verdict can request one revised solution. It cannot supply an executable tool or change an approval decision.

The agent_checks table keeps the most recent outcome category and timestamp per role and tool. A prior coding issue can supply a fixed reminder to the next coding request across chats. Only chat history restores conversation text. The queue and pending approvals are never restored. Clear activity and learning removes the outcome categories.

## Request flow

main.py owns the Qt event loop. The dashboard queues one task at a time for an STA worker, which owns Agent, SQLite and synchronous Playwright. Qt signals carry plan, state, progress and approval prompts. The worker checks a cancellation flag and deadline while waiting for user decisions. Voice input and SAPI or eSpeak NG output run separately.

voice.py uses a local Vosk grammar, 16 kHz mono capture, amplitude endpoint detection, local Whisper or TinyASR transcription and optional cloud transcription. Speech suppresses recognition. An incrementing counter rejects stale transcription results after stop.

agent.py routes simple commands directly. For conversation it calls brain.py for an answer. For model-planned actions it requests structured JSON. The local model loads lazily on a random authenticated loopback port. The planner receives the registry signatures, limited memory and recent context. A plan contains at most 12 positional calls. Signature checks run before dispatch. The policy checks disabled tools and approvals, then records outcomes. Invalid model plans can be regenerated once. Only selected read operations retry transient OS errors. No automatic send retries.

browser.py manages a dedicated persistent browser, accessible selectors and bounded page observation. The browse tool can propose up to six actions with new accessibility snapshots. It checks a literal excerpt for reported evidence and flags the goal for review. desktop.py uses native Win32, UI Automation and optional vision. perception.py combines Windows OCR and local SmolVLM. Window-relative coordinates are translated to the virtual desktop. OCR clicks require an exact label, fresh capture, unchanged region and window ownership. Model descriptions never supply click coordinates. workflows.py checks arithmetic against the Calculator accessibility result and supports a five-action loop over uniquely named controls with an explicit final text check. Changed pixels provide weak evidence only.

input_policy.py assesses physical actions using the requested input, process, focused editor and accessible control under the cursor. agent.py distinguishes directly parsed requests from model plans and saved workflows. Both physical input tool names use inputs.py. An explicit confirmation override always wins. Unknown click effects require review.

gx.py locates the normal GX application for personal links. browser.py launches an isolated persistent GX context for structured page actions. inputs.py maps explicit navigation and pointer commands to Win32 and PyAutoGUI. It checks the target process, foreground window and cursor bounds before sending actions. Unicode typing emits keyboard packets one character at a time and checks the foreground window between characters. The operation may remain unverified if an application does not expose the resulting value.

library.py tracks size and modification time, reuses unchanged FTS5 entries and removes stale paths during refresh. A transaction rolls back on cancellation. BM25 favors filenames. Query expansion uses the model for related terms. PDF extraction reads up to 40 pages, text and DOCX up to 150,000 characters, with a 12 MB input limit. Direct read returns 12,000 characters and document questions send at most 5,000.

store.py separates explicit facts, audit events and learning trials. Explicit memory has confidence 1 and optional days to expiry. Each trial records a tool context, options, chosen action, elapsed time, retries, outcome and optional rating. The deterministic contextual policy ranks supported alternatives by total reward divided by trial count plus two neutral observations. It can choose between music services or web and configured API search. Explicit music choices override it. There is no random exploration or model training.

integrations.py handles JSON requests and runs MCP over stdio or streamable HTTP. Each MCP call has a fresh event loop in a separate thread to coexist with Playwright. The local server exposes read-only system_status. Approval for invoking the client is separate from the server's own policy. Server processes run with the user's privileges.
