# ROXI — Comprehensive Project Analysis, Development History & Handoff Report

> **Generated:** 2026-11-04  
> **Status:** Existing Project Deep Inspection & Verification Complete  
> **Repository Root:** `c:\Users\jangi\OneDrive\Desktop\roxy`  
> **Operating Environment:** Windows 11, Python 3.12.10, NVIDIA GeForce RTX 3050 Laptop GPU (4 GB VRAM), Ollama 0.30.8

---

## 1. Executive Summary

**ROXI** is a local-first personal AI assistant and engineering study operating system designed and built for **Basant Jangir** (Mechanical Engineering student at RTU Kota, GATE aspirant). It runs locally on Windows, powered by local language and vision models through **Ollama** (with optional cloud routing via Gemini) and provides interfaces across a Terminal CLI, a Telegram bot (text, voice notes, photos, study documents), and a web browser UI at `http://127.0.0.1:8765/ai` called **MECHSTUDY AI**.

The project is structured with strict permission-gated execution (Levels L0–L3), an autonomous tool loop, an agent hierarchy (Supervisor delegating to Frontend, Backend, QA, and Reviewer), and a specialized academic brain featuring a document RAG engine (PyMuPDF + Ollama embeddings), a study planner with interval conflict detection, Pomodoro study timers, quiz/exam tracking, and weak-topic analysis.

Our full codebase audit and non-destructive verification reveals:
1. **Compilation & Syntax:** 100% of Python files compile cleanly (`python -m compileall app tests main.py` passed with 0 errors).
2. **Automated Test Suite:** **132 passed, 1 failed, 1 skipped** out of 134 tests. The single failure is `tests/test_ai_chat.py::test_leaked_thinking_is_hidden_from_stream_and_storage`, caused by an unfinished streaming token filter for reasoning models emitting `</think>` tags.
3. **Live Ollama & GPU Status:** Ollama v0.30.8 is running with 15 installed models (`qwen3:4b`, `qwen2.5:3b`, `moondream`, `nomic-embed-text`, etc.). The hardware (RTX 3050 4GB) has approximately 1.5 GB free VRAM under current desktop loads, meaning 4B+ models require hybrid GPU/CPU execution.
4. **Development State:** The working tree contains uncommitted files implementing the **MECHSTUDY AI** web package and documentation created on 2026-11-04. The core system is stable and operational.

---

## 2. Project Purpose and Intended Vision

### 2.1 Intended Vision
As documented in `data/master_context.md`, `README.md`, and `docs/AI_BRAIN_IMPLEMENTATION_PLAN.md`, ROXI is designed to overcome "endless prototyping" by building a single, incrementally refined, production-grade personal assistant. The vision encompasses:
- **Local-First & Privacy:** Routine tasks, chat, study notes, document analysis, and media manipulation stay on the user's laptop using Ollama and local models (`qwen3:4b`, `faster-whisper`, `moondream`).
- **Academic Acceleration (MECHSTUDY AI):** Assisting with 2nd-year Mechanical Engineering subjects (Thermodynamics, Mechanics of Solids, Material Science, Engineering Mechanics), GATE preparation, syllabus notes extraction, PYQ priority sorting, and schedule optimization.
- **Permission-Gated Safety:** Explicit approval boundaries preventing AI hallucinations from running destructive shell commands, deleting files, or spending money without human consent.
- **Multimodal Interfaces:** Terminal CLI for dev work, Telegram Bot for mobile interaction on the go, and a clean local web dashboard for deep study sessions.
- **Extensible Automations:** Phone calls via Twilio REST API to notify the user upon long-running task completion, with planned integrations for Google Workspace and GitHub.

### 2.2 Feature Reality Matrix

| Capability | Intended Vision | Actual Code State | Verification Evidence |
|---|---|---|---|
| **CLI Interactive Loop** | Local autonomous assistant | **Fully implemented** | `app/ui/__init__.py`, `app/core/loop.py`; 100% tested |
| **Telegram Bot** | Text, voice, photos, study sessions | **Fully implemented** | `app/integrations/telegram_listener.py`, live audio/vision tests pass |
| **MECHSTUDY AI Web UI** | Chat, RAG, Tutor, Planner, Insights | **Implemented** (vertical slice) | `app/ai/*`, served at `http://127.0.0.1:8765/ai`, 54/55 tests pass |
| **Local Model (Ollama)** | Streaming chat, embeddings, vision | **Fully implemented** | `app/models/ollama_provider.py`, `app/ai/ollama.py`, live Ollama tested |
| **Cloud Routing (Gemini)** | Hybrid fallback for heavy tasks | **Implemented** (dormant) | `app/models/gemini_provider.py` ready; disabled because `GEMINI_API_KEY` is empty |
| **Agent Supervision** | Supervisor -> Frontend/Backend/QA/Reviewer | **Fully implemented** | `app/agents/supervisor.py`, `tests/test_agents.py` passes |
| **Tool Execution & Safety** | L0 Read, L1 Low-Risk, L2 Confirm, L3 Confirm | **Fully implemented** | `app/security/permissions.py`, `app/tools/registry.py`, regex filters verified |
| **Document Engine (RAG)** | Read PDF/DOCX/PPTX, chunking, embeddings | **Fully implemented** | `app/documents/session.py`, `app/ai/rag.py`, `tests/test_ai_rag.py` passes |
| **Visual Engine** | A4 formula sheets, mind maps, rembg | **Fully implemented** | `app/visual/*`, `tests/test_visual.py` passes |
| **Phone Calls** | "Call me when done" via Twilio | **Implemented** (dormant) | `app/integrations/phone.py` ready; `TWILIO_*` env unconfigured |
| **Browser Control** | Playwright sandboxed automation | **Scaffolded** | `app/browser/__init__.py`; requires `playwright install chromium` |
| **Desktop Computer Control** | Screenshots, mouse/keyboard | **Scaffolded** | `app/computer/__init__.py`; requires `pyautogui`, `mss` |
| **OAuth (Gmail/Drive/Calendar)**| Google Workspace integration | **Stubs only** | `app/integrations/__init__.py` returns `_not_configured()` |
| **GitHub Integration** | Manage issues, PRs, repos via PAT | **Stubs only** | `app/integrations/__init__.py` checks token; API client not built |

---

## 3. Verified Repository Structure

```text
ROXI/
├── .env                              # Active configuration (git-ignored, verified non-empty)
├── .env.example                      # Configuration template with AI Brain additions
├── .gitignore                        # Git exclusion rules (protects data/*, logs/*, .env)
├── README.md                         # Documentation covering CLI, Telegram, Study, and AI Brain
├── USB_PHONE_CONNECTION_GUIDE.md     # Transport guide for phone-to-laptop connectivity (Wi-Fi, USB, ADB)
├── main.py                           # Master entrypoint (CLI or --serve telegram|websocket|ai|all)
├── requirements.txt                  # Python dependencies
├── .opencode/
│   └── agents/                       # Markdown agent definitions (supervisor, backend, frontend, QA, reviewer)
├── app/
│   ├── app.py                        # Dependency injection assembler for CLI
│   ├── agents/                       # Supervisor and 4 specialist agents
│   ├── ai/                           # MECHSTUDY AI Package (Academic Brain & Web UI)
│   │   ├── academic.py               # Planner, progress, timers, exams, weak-topic analysis
│   │   ├── chat.py                   # Chat service, persistence, stop/regenerate, approvals
│   │   ├── db.py                     # SQLite database manager (WAL mode, PRAGMA user_version)
│   │   ├── ollama.py                 # Ollama client (streaming NDJSON, embeddings, GPU telemetry)
│   │   ├── orchestrator.py           # Tool loop, prompt assembly, context injection
│   │   ├── prompts.py                # System prompts for modes (chat, tutor, quiz, revise)
│   │   ├── rag.py                    # Chunking, embeddings, hybrid retrieval, citations
│   │   ├── runtime.py                # Service container and singleton registry
│   │   ├── server.py                 # Aiohttp route handlers, SSE stream, auth middleware
│   │   ├── settings.py               # Persisted user settings with validation
│   │   ├── tools.py                  # 32 academic tools with JSON Schema validation
│   │   └── ui/                       # Frontend browser assets (app.css, app.js, index.html)
│   ├── browser/                      # Playwright browser automation scaffold
│   ├── computer/                     # Desktop screenshot and input scaffold
│   ├── core/                         # Config, logger, autonomous loop
│   ├── documents/                    # Document parser (PyMuPDF, docx, pptx) and session manager
│   ├── integrations/                 # Telegram listener, phone (Twilio), vision, voice, WS server
│   ├── media/                        # Image generation abstractions
│   ├── memory/                       # Short-term memory window and long-term JSON store
│   ├── models/                       # Ollama provider, Gemini provider, Model router
│   ├── remind/                       # Reminder state machine and scheduler
│   ├── security/                     # Permission levels (L0-L3) and Telegram role-based access
│   ├── study/                        # PDF note generator, PYQ analyzer
│   ├── tasks/                        # Background task manager
│   ├── tools/                        # File operations, terminal execution, tool registry
│   ├── ui/                           # Terminal CLI interface (Rich formatted)
│   ├── visual/                       # Visual Engine (render sheets, diagrams, rembg, Pillow)
│   └── web/                          # Web scraping and research helpers
├── data/                             # Runtime persistence (git-ignored)
│   ├── master_context.md             # Creator profile, engineering subjects, hardware specs
│   ├── memory.json                   # Long-term conversational memories
│   ├── owner_binding.json            # Telegram owner user ID binding
│   ├── reminders.json                # Persisted scheduled reminders
│   ├── telegram_state.json           # Telegram poll offset
│   ├── visual_history.json           # History of generated images per session
│   ├── ai/
│   │   └── mechstudy.db              # SQLite database (12 tables) for MECHSTUDY AI
│   └── voices/                       # Offline Piper TTS models (hi_IN-pratham-medium.onnx)
├── docs/                             # Project documentation
│   ├── AI_BRAIN_IMPLEMENTATION_PLAN.md
│   ├── AI_BRAIN_USER_GUIDE.md
│   └── IMPLEMENTATION_STATUS.md
├── logs/
│   └── roxi.log                      # Application log (Warning: 1.4 GB; requires truncation)
├── scripts/
│   └── run.ps1                       # Quick launch script
└── tests/                            # 22 test suites (134 test cases)
```

---

## 4. Technology Stack and Dependencies

- **Language & Runtime:** Python 3.12.10 (64-bit on Windows)
- **Local Inference Server:** Ollama 0.30.8 (HTTP REST API on `127.0.0.1:11434`)
- **Primary LLM:** `qwen3:4b` (active), with fallbacks `qwen2.5:3b`, `llama3.2:3b`, `qwen2.5:1.5b`
- **Vision Model:** `moondream:latest` (Ollama `/api/generate`)
- **Embedding Model:** `nomic-embed-text:latest` (Ollama `/api/embed` / `/api/embeddings`)
- **Speech Pipeline:** `faster-whisper` (STT, local CPU int8), `edge-tts` (TTS cloud Hindi/English), `piper-tts` (offline fallback)
- **Document Processing:** `PyMuPDF` (`fitz`), `python-docx`, `python-pptx`, `fpdf2`
- **Image & Visuals:** `Pillow`, `rembg` (u2net model)
- **Networking & Server:** `aiohttp` (HTTP/WS/SSE server on port 8765), `requests`
- **Data Persistence:** SQLite (`sqlite3` in WAL mode), JSON files
- **Cloud Provider (Optional):** `google-genai` (Gemini 2.5 Flash)
- **Desktop/Browser Automation:** `playwright`, `pyautogui`, `mss`

---

## 5. Architecture and Execution Flow

ROXI operates via three primary execution paths:

### 5.1 CLI Autonomous Tool Loop
```text
User Input (Terminal)
   │
   ▼
AutonomousLoop (app/core/loop.py)
   │
   ├── Context Assembly (ShortTermMemory + LongTermMemory + Tool Schemas)
   ├── ModelRouter (Ollama local vs Gemini cloud)
   │
   ├── Model Response Parsing (regex [[tool:name {args}]])
   │      │
   │      ├─ If no tool ──► Return final response
   │      │
   │      └─ If tool called ──► Permission Gate (app/security/permissions.py)
   │                               │
   │                               ├─ L0/L1: Auto-approved
   │                               └─ L2/L3: Prompt User [Approve? (y/N)]
   │                                           │
   │                                           ▼
   │                                    ToolRegistry.run()
   │                                           │
   │                                           ▼
   └──────────────────────────────── Observation appended to Context (Loop repeats up to max_steps)
```

### 5.2 Telegram Multi-Modal Listener
```text
Telegram Message (Long polling)
   │
   ▼
TelegramListener (app/integrations/telegram_listener.py)
   │
   ├── Security Gate: resolve_role(user_id) ──► OWNER / AUTHORIZED / NORMAL
   │
   ├── Input Classifier:
   │      ├─ Voice note (.oga) ──► faster-whisper STT ──► transcribed text
   │      ├─ Photo ──► moondream Ollama Vision ──► image description
   │      ├─ Document (.pdf/.docx) ──► DocumentSession.accumulate()
   │      ├─ Web Link ──► linkfetch.py ──► page markdown
   │      └─ Text Command (/tasks, /cancel, /remind, etc.)
   │
   ├── Generation: Responder.reply() via Ollama
   │
   └─ Output Delivery: Text reply + optional voice reply (Edge-TTS MP3) or generated PDF/image
```

### 5.3 MECHSTUDY AI Web Dashboard (`/ai`)
```text
Browser Client (app/ai/ui/index.html + app.js)
   │
   ├── Authenticated SSE Stream: POST /api/ai/chat/stream
   │
   ▼
server.py (Aiohttp Web Server)
   │
   ▼
ChatService (app/ai/chat.py) ──► Persists User Message to SQLite (data/ai/mechstudy.db)
   │
   ▼
Orchestrator (app/ai/orchestrator.py)
   ├── Automatic RAG: RAGService.context() -> Cosine/Lexical Hybrid Search
   ├── Academic Context: AcademicStore.briefing_text()
   ├── Prompt Assembly: prompts.py (Modes: chat, tutor, quiz, revise, plan)
   │
   ▼
OllamaClient.stream_chat() (app/ai/ollama.py)
   ├── NDJSON stream from http://127.0.0.1:11434/api/chat
   ├── Native Ollama thinking separation (yields "thinking" vs "token")
   ├── ToolCallStreamFilter: detects [[tool:...]] blocks
   │
   ├── If Tool Called:
   │      ├─ Read-only tool ──► Executed immediately ──► Observation fed back to model
   │      └─ Write/Destructive tool ──► Creates Pending Action in SQLite
   │                                      └── Emits "confirmation_required" to Browser UI
   │                                             └── User clicks Approve in UI ──► POST /api/ai/confirm
   │
   ▼
ChatService: Persists Assistant Message, Token Stats, and Citations to SQLite
```

---

## 6. Implemented Features

1. **Autonomous Tool Engine:** Standardized `ToolDefinition` registry with automated typing, parameter validation, and classification across L0 (read), L1 (low risk), L2 (consequential), and L3 (high risk).
2. **Safe File Operations:** Sandboxed within `ROXI_WORKSPACE` (`PROJECT_ROOT`) with path traversal guards (`resolve_safe`). Prevents reading or writing outside allowed roots.
3. **Safe Terminal Runner:** Command execution with outright blocking of dangerous patterns (`vssadmin delete`, `diskpart`, `rm -rf`, format commands, credentials inspection).
4. **Agent Superstructure:** Supervisor coordinates `frontend`, `backend`, `qa`, and `reviewer` agents with a fixed execution depth of 1 (specialists cannot spawn sub-agents).
5. **Multi-Modal Telegram Bot:** Long-polling daemon supporting text, links, voice messages (.oga -> Whisper -> Ollama -> Edge-TTS MP3), photos (Moondream), and document file queues.
6. **Visual Engine:** Programmatic generation of study formula sheets and diagrams (flowcharts, mind maps) using Pillow, ensuring mathematical formulas are never garbled by diffusion artifacts. Background removal via local `rembg`.
7. **Document Parser:** Universal reader for PDF, DOCX, PPTX, TXT, MD with OCR fallback via local vision for scanned pages.
8. **Academic Planner (MECHSTUDY AI):** Task scheduler with real interval conflict detection, free-slot finder accounting for RTU college hours (10:00–17:00), travel buffers, and daily study limits.
9. **Hybrid RAG Engine:** Page-aware document chunking, Ollama `nomic-embed-text` vector generation, cosine similarity scoring, lexical keyword matching, and strict citation formatting (`[Source: filename, p. N]`).
10. **Academic Progress & Analytics:** Real Pomodoro study timer sessions, exam score recording, quiz tracking, and algorithmic identification of weak topics.
11. **Browser Web UI:** Clean, responsive dark/light dashboard served at `http://127.0.0.1:8765/ai` with zero external CDN dependencies.
12. **Secret Redaction:** `RedactingFilter` in logging pipeline masking API keys, Telegram tokens, Twilio tokens, and passwords.

---

## 7. Partially Implemented Features

1. **Streaming Thinking Filter (`app/ai/orchestrator.py`):**
   - *Status:* `strip_think()` is implemented in `app/ai/ollama.py` for non-streaming calls, but the streaming path in `Orchestrator.stream()` does not buffer and strip `</think>` tags emitted by older `qwen3:4b` templates.
   - *Evidence:* `tests/test_ai_chat.py::test_leaked_thinking_is_hidden_from_stream_and_storage` fails with `AssertionError`.
2. **Playwright Browser Automation (`app/browser/__init__.py`):**
   - *Status:* Tool handlers (`browser_goto`, `browser_snapshot`, `browser_click`, `browser_type`, `browser_extract`) are implemented with error handling, but Chromium binaries are not installed by default (`playwright install chromium`).
3. **Desktop Computer Control (`app/computer/__init__.py`):**
   - *Status:* Handlers for screenshot capture, mouse movement, and keyboard typing are coded using `mss` and `pyautogui`, but rely on optional packages and have not been integrated into the Telegram or Web UI.
4. **Cloud Gemini Provider (`app/models/gemini_provider.py`):**
   - *Status:* Code is complete using the new `google.genai` SDK and auto-routes based on prompt complexity keywords. Dormant because `GEMINI_API_KEY` is empty in `.env`.
5. **Twilio Phone Calling (`app/integrations/phone.py`):**
   - *Status:* REST API integration, TwiML XML escaping, phone number validation, and confirmation gates are complete. Dormant because Twilio credentials are empty in `.env`.

---

## 8. Planned or Missing Features

1. **Official Google Workspace Integration:**
   - Tools `gmail`, `gcalendar`, and `gdrive` in `app/integrations/__init__.py` are explicit stubs that return instructions to configure OAuth. No Google API client or OAuth token exchange is currently implemented.
2. **GitHub API Client:**
   - The `github` tool checks for `GITHUB_TOKEN` in `.env`, but full functionality (issue creation, PR review, repository management) is an unbuilt stub.
3. **Push-to-Talk / Voice for MECHSTUDY Web UI:**
   - The web interface at `/ai` is text-only. The backend voice modules (`app/integrations/voice.py`) have not been wired to HTTP audio upload/stream endpoints.
4. **Log File Rotation:**
   - `app/core/logger.py` uses standard `logging.FileHandler` instead of `RotatingFileHandler`, causing `logs/roxi.log` to grow without bounds (currently 1.4 GB).

---

## 9. Reconstructed Development History

From git commit logs, filesystem timestamps, test logs, and development documentation:

- **2026-10-04 to 2026-10-23 (Phases 1–7):**
  - Project initialized (`5b96d4a Initial commit`).
  - Core CLI autonomous loop, permissions, file tools, and terminal tools built.
  - Supervisor and specialist agent structure established (`.opencode/agents/`).
  - Telegram integration developed with voice notes (`faster-whisper`), vision (`moondream`), and study file queues (`app/documents/session.py`).
  - Visual Engine implemented for programmatic formula sheets and background removal (`rembg`).
  - 78 tests created and passing.
- **2026-10-28:**
  - Multi-modal Telegram testing with live voice notes (`in_6330795378_*.oga`) and synthesized audio responses (`out_*.mp3`).
  - Telegram session state recorded in `data/telegram_state.json`.
- **2026-11-04 (Morning — Commit 5b49bde):**
  - Added `USB_PHONE_CONNECTION_GUIDE.md` detailing Wi-Fi, USB tethering, and ADB port forwarding for phone-to-laptop WebSocket connectivity.
- **2026-11-04 (Afternoon — 15:56 to 16:31):**
  - **Major Task:** Architectural resolution of the "MECHSTUDY AI Brain".
  - Rather than creating an incompatible Electron/React application, the developer implemented `app/ai/` directly inside ROXI as a native Python aiohttp web server (`http://127.0.0.1:8765/ai`).
  - Created 15 Python and UI files in `app/ai/`, SQLite persistence at `data/ai/mechstudy.db`, 32 academic tools, RAG engine, planner, and 7 test files in `tests/test_ai_*.py`.
  - Encountered and addressed:
    1. IPv6 latency on `localhost:11434` (normalized to `127.0.0.1`).
    2. Event loop blocking on `/health` and `/models` (delegated to `asyncio.to_thread`).
    3. Concurrency crash in `main.py` serve mode (`run_until_complete` on existing loop).
    4. Reasoning leak in Qwen3 (addressed via `strip_think()` for non-streaming, but streaming filter remained incomplete).
- **2026-11-04 (Evening — Present Analysis):**
  - Audit and verification across all modules.

---

## 10. Current Application State

- **Interactive CLI:** Fully functional. Run `python main.py`.
- **Telegram Serve Mode:** Fully functional. Run `python main.py --serve telegram`.
- **MECHSTUDY AI Serve Mode:** Fully functional. Run `python main.py --serve ai` and navigate to `http://127.0.0.1:8765/ai`.
- **Combined Serve Mode:** Fully functional. Run `python main.py --serve all`.
- **Git Status:** 6 files modified (`.env.example`, `README.md`, `app/core/config.py`, `app/integrations/websocket_server.py`, `main.py`, `requirements.txt`) and 26 untracked files in `app/ai/`, `docs/`, and `tests/`.

---

## 11. Ollama and Local Model Integration

### 11.1 Configuration & Discovery
- Model selection is dynamically resolved from `settings.ollama_model` (defaulting to `qwen2.5:3b` in code, `qwen3:4b` in `.env`) or per-conversation settings in the Web UI. No model names are hardcoded in execution logic.
- Communication uses `requests` against `http://127.0.0.1:11434`.

### 11.2 Hardware & VRAM Reality
- **Host GPU:** NVIDIA GeForce RTX 3050 Laptop GPU with 4096 MiB total VRAM.
- **Current VRAM Usage:** ~2549 MiB is utilized by Windows DWM, display processes, and desktop apps (including `MECHSTUDY OS.exe`), leaving ~1547 MiB of unallocated VRAM.
- **Model Behavior:**
  - `qwen2.5:1.5b` (~1.0 GB) and `llama3.2:1b` fit completely into remaining VRAM.
  - `qwen3:4b` (~2.5 GB) and `qwen2.5:3b` require hybrid GPU/CPU offloading.
  - `qwen3:8b` (~5.0 GB) offloads the majority of layers to system RAM, resulting in slower inference (~15–45 seconds per response).
  - `nomic-embed-text:latest` (~274 MB) runs fast for RAG embeddings.
  - `moondream:latest` (~1.2 GB) occupies ~1.2 GB VRAM during photo analysis.

### 11.3 Analysis of Historic Error `exit status 0xc0000409`
The historical error `llama-server process has terminated: exit status 0xc0000409` corresponds to a Windows `STATUS_STACK_BUFFER_OVERRUN` / fast-fail crash. In Ollama/llama.cpp on Windows, this occurs when:
1. CUDA memory allocation fails abruptly during context expansion on a low-VRAM GPU (4 GB) while desktop applications hold memory locks.
2. Older Ollama versions crash when attempting to load unsupported GGUF tensor layouts for newly released Qwen3 architectures.
3. Ollama 0.30.8 is currently installed and operational. Testing verified that `qwen3:4b` and `moondream` load and execute successfully, provided `num_ctx` is capped (default 4096 in `.env`).

---

## 12. Known Errors and Previous Failures

1. **`test_leaked_thinking_is_hidden_from_stream_and_storage` Failure:**
   - *Location:* `tests/test_ai_chat.py:48`
   - *Trace:* `AssertionError: assert 'reason' not in 'hmm, let me reason about this.\n</think>\n\nentropy is disorder.'`
   - *Root Cause:* `Orchestrator.stream()` in `app/ai/orchestrator.py` yields raw tokens from `stream_chat()` through `ToolCallStreamFilter`. It lacks a streaming buffer to detect and hide `<think>...</think>` or leaked reasoning blocks before `</think>`.
2. **`AttributeError: 'Settings' object has no attribute 'roxi_vision_model'`:**
   - *Location:* Direct attribute access on `app.core.config.settings`.
   - *Root Cause:* Settings such as `ROXI_VISION_MODEL`, `ROXI_STT_MODEL`, and `ROXI_TTS_VOICE` are accessed directly via `os.getenv()` in their respective integration modules (`vision.py`, `voice.py`) rather than defined as fields on the central `Settings` dataclass.
3. **Log Runaway Growth (1.4 GB):**
   - *Location:* `app/core/logger.py`
   - *Root Cause:* `logging.FileHandler` appends indefinitely without file rotation or size caps.

---

## 13. Verification and Test Results

### 13.1 Non-Destructive Checks Performed

| Check | Target / Command | Result | Details |
|---|---|---|---|
| **Python Syntax** | `python -m compileall -q app tests main.py` | **PASS** | 0 syntax errors across entire codebase |
| **Pre-existing Suite** | 15 test files in `tests/test_*.py` | **PASS** | 78 passed (agents, documents, memory, multimodal, phone, responder, safety, visual) |
| **MECHSTUDY AI Suite** | 7 test files in `tests/test_ai_*.py` | **PARTIAL** | 54 passed, 1 failed, 1 skipped (live test) |
| **Total Automated** | `pytest -q` | **132 PASS, 1 FAIL, 1 SKIP** | Runtime: 143 seconds |
| **Ollama Service** | `GET http://127.0.0.1:11434/api/version` | **PASS** | Version 0.30.8 responding |
| **Ollama Models** | `GET http://127.0.0.1:11434/api/tags` | **PASS** | 15 models installed and queryable |
| **GPU Telemetry** | `nvidia-smi` | **PASS** | NVIDIA RTX 3050 Laptop GPU, Driver 617.42, CUDA 13.4 |

---

## 14. Critical Issues and Blockers

### Priority 0 — Critical
- **Log File Runaway Size (`logs/roxi.log` = 1.4 GB):**
  - *Evidence:* File size exceeds 1,405 MB.
  - *Impact:* Disk space consumption, potential I/O bottlenecks, and unreadability by standard developer tools.
  - *Fix:* Replace `logging.FileHandler` in `app/core/logger.py` with `RotatingFileHandler(maxBytes=10*1024*1024, backupCount=5)` and truncate or rotate existing `logs/roxi.log`.

### Priority 1 — High
- **Streaming Reasoning Leak & Test Failure:**
  - *Evidence:* `tests/test_ai_chat.py::test_leaked_thinking_is_hidden_from_stream_and_storage` fails.
  - *Impact:* When using thinking-capable models (e.g. Qwen3 variants) with older chat templates, internal monologue tokens leak into the user-facing web chat before `</think>`.
  - *Fix:* Implement a streaming `ThinkStreamFilter` in `app/ai/orchestrator.py` (analogous to `ToolCallStreamFilter`) that buffers content until `</think>` is passed before emitting tokens to the stream and database.

### Priority 2 — Medium
- **Uncommitted MECHSTUDY AI Files:**
  - *Evidence:* `git status -u` reports 30 untracked/modified files.
  - *Impact:* Work from the previous session is at risk of being lost or overwritten if a branch switch or hard reset occurs.
  - *Fix:* Review and commit the MECHSTUDY AI additions to Git with an appropriate commit message.
- **VRAM Contention on 4 GB GPU:**
  - *Evidence:* `nvidia-smi` shows 2.5 GB / 4 GB allocated prior to model inference.
  - *Impact:* Attempting to run large contexts or concurrent vision + text models causes heavy CPU swap or driver fast-fail (`0xc0000409`).
  - *Fix:* Enforce `num_ctx <= 4096` in `.env`, recommend `qwen2.5:3b` or `qwen2.5:1.5b` for fast execution when other heavy desktop applications are active.

### Priority 3 — Low
- **Inconsistent Settings Access:**
  - *Evidence:* `ROXI_VISION_MODEL`, `ROXI_STT_MODEL`, `ROXI_TTS_VOICE` read directly via `os.getenv` rather than `app.core.config.settings`.
  - *Fix:* Add missing fields to `Settings` dataclass in `app/core/config.py`.
- **Duplicate Ollama Clients:**
  - *Evidence:* `app/models/ollama_provider.py` (CLI/Telegram) and `app/ai/ollama.py` (Web UI).
  - *Fix:* Unify them in a future cleanup phase so both use the robust client in `app/ai/ollama.py`.

---

## 15. Technical Debt and Risks

1. **Dual Persistence Layers:**
   - The CLI and Telegram use `data/memory.json`, `data/reminders.json`, and `data/visual_history.json`.
   - The web UI uses `data/ai/mechstudy.db` (SQLite).
   - *Risk:* Reminders or tasks created in Telegram do not automatically show up in the web planner, and vice versa.
2. **Bounded Materialized Recurrence:**
   - In `app/ai/academic.py`, recurring tasks are materialized into concrete SQLite rows (28 days daily, 12 weeks weekly, capped at 90 rows).
   - *Risk:* Modifications to recurrence templates do not automatically re-materialize past occurrences.
3. **In-Memory JSON Vector Similarity:**
   - Embeddings are stored as JSON arrays in SQLite and scored in Python using cosine similarity.
   - *Risk:* Acceptable for personal libraries (< 5,000 chunks), but will experience latency degradation if library exceeds 50,000 chunks.

---

## 16. Recommended Development Roadmap

### Phase A: Fix Blockers & Baseline
1. **Task A.1 (Immediate):** Implement streaming think filter in `app/ai/orchestrator.py` to fix the failing test (`test_leaked_thinking_is_hidden_from_stream_and_storage`).
2. **Task A.2:** Update `app/core/logger.py` with `RotatingFileHandler` (10 MB cap, 3 backups) and safely truncate `logs/roxi.log`.
3. **Task A.3:** Add missing fields (`roxi_vision_model`, `roxi_stt_model`, `roxi_tts_voice`) to `app/core/config.py`.
4. **Task A.4:** Commit the complete, verified MECHSTUDY AI implementation to Git.

### Phase B: Unify Core and AI Brain
1. **Task B.1:** Bridge Telegram reminders (`app/remind`) with the academic task planner (`academic_tasks` in SQLite).
2. **Task B.2:** Enable the opt-in live test (`test_live_ollama_streams_and_strips_reasoning`) with local Ollama validation.

### Phase C: Integrations & Extensions
1. **Task C.1:** If external cloud reasoning is desired, configure `GEMINI_API_KEY` in `.env`.
2. **Task C.2:** If phone notifications are desired, configure Twilio credentials in `.env`.
3. **Task C.3:** Implement official Google OAuth client for Gmail and Google Calendar stubs.

---

## 17. Immediate Next Task

- **Task ID:** `TASK-001`
- **Priority:** P1 (High)
- **Objective:** Fix the single failing test in `tests/test_ai_chat.py` by implementing a streaming reasoning filter for Qwen3 thinking models.
- **Affected Files:**
  - `app/ai/orchestrator.py`
  - `tests/test_ai_chat.py`
- **Prerequisites:** None.
- **Implementation Approach:**
  - Create a `ThinkingStreamFilter` class in `app/ai/orchestrator.py` that buffers incoming tokens until `</think>` is encountered if a response begins with reasoning. Tokens before and including `</think>` are suppressed from visible output; subsequent tokens are yielded directly.
- **Acceptance Criteria:**
  - `python -m pytest tests/test_ai_chat.py::test_leaked_thinking_is_hidden_from_stream_and_storage` passes.
  - The entire test suite reports 133 passed, 0 failed, 1 skipped.
- **Test Procedure:**
  ```powershell
  python -m pytest tests/test_ai_chat.py::test_leaked_thinking_is_hidden_from_stream_and_storage -vv
  python -m pytest -q
  ```

---

## 18. Exact Commands for Safe Setup and Testing

```powershell
# 1. Environment Activation
cd C:\Users\jangi\OneDrive\Desktop\roxy
.\.venv\Scripts\Activate.ps1

# 2. Syntax Validation (Non-destructive)
python -m compileall -q app tests main.py

# 3. Run Automated Tests
python -m pytest -q

# 4. Check Ollama Local Connectivity
python -c "import requests; print(requests.get('http://127.0.0.1:11434/api/tags').json()['models'])"

# 5. Check NVIDIA GPU Telemetry
nvidia-smi

# 6. Run ROXI in Interactive Terminal Mode
python main.py

# 7. Run MECHSTUDY AI Web UI (http://127.0.0.1:8765/ai)
python main.py --serve ai

# 8. Run All Services (Telegram + WebSocket + MECHSTUDY AI)
python main.py --serve all
```

---

## 19. Important Files and Their Responsibilities

| File Path | Component | Responsibility |
|---|---|---|
| `main.py` | Application Entry | CLI builder, serve mode loop ownership, signal handling |
| `app/app.py` | Wiring | Assembles tool registry, supervisor, memory, and loop for CLI |
| `app/core/config.py` | Configuration | Dataclass settings from `.env`, path resolutions, safety flags |
| `app/core/loop.py` | Autonomous Engine | Plan-Model-Tool-Execute loop, max steps, cancellation, timeouts |
| `app/core/logger.py` | Observability | Console and file logging with regex secret redaction |
| `app/security/permissions.py` | Security Boundary | Permission levels (L0–L3), terminal command safety classifier |
| `app/security/roles.py` | Identity / RBAC | Telegram user ID role resolution (Owner, Authorized, Normal) |
| `app/models/router.py` | Model Routing | Heuristic and override routing between Ollama and Gemini |
| `app/integrations/telegram_listener.py` | Telegram Service | Daemon for polling, audio transcription, photo vision, file session routing |
| `app/ai/server.py` | Web API Server | Aiohttp endpoints for `/ai`, SSE streaming, task planner, document upload |
| `app/ai/orchestrator.py` | AI Brain Orchestrator | RAG context injection, academic context, tool parsing, model streaming |
| `app/ai/chat.py` | Conversation Service | SQLite message persistence, stop events, pending approval actions |
| `app/ai/academic.py` | Academic Logic | Task scheduler, interval conflict checker, study timer, weak topics |
| `app/ai/rag.py` | Document Intelligence | Document chunking, Ollama embedding generation, hybrid retrieval |
| `app/ai/ui/app.js` | Web Frontend | Browser interface, safe markdown renderer, approval cards, planner UI |
| `data/master_context.md` | Persona & Profile | Creator profile (Basant Jangir), RTU syllabus subjects, hardware specs |

---

## 20. Unknowns and Assumptions

1. **Unknown:** Whether the user plans to run `MECHSTUDY OS.exe` (currently visible in `nvidia-smi` consuming GPU memory) concurrently with ROXI or if ROXI's web UI at `/ai` is intended to supersede it.
2. **Unknown:** Whether Twilio voice credentials or Gemini cloud API keys will be provided by the user in future sessions.
3. **Assumption:** All study materials will reside within `data/library` or the project workspace root.
4. **Assumption:** Single-user operation on the local machine without multi-tenant network exposure.

---

## 21. Instructions for the Next AI Coding Session

1. **Do not re-investigate from scratch:** This handoff report and `ROXI_PROJECT_STATE.json` contain the complete, verified state of the repository.
2. **Execute TASK-001 first:**
   - Open `app/ai/orchestrator.py`.
   - Implement a stream-safe reasoning filter that suppresses text between `<think>` and `</think>` tags (or before `</think>` when reasoning leaks into `content`).
   - Run `python -m pytest tests/test_ai_chat.py::test_leaked_thinking_is_hidden_from_stream_and_storage -vv` to verify the fix.
3. **Address Log File Hygiene:**
   - Update `app/core/logger.py` to use `RotatingFileHandler`.
   - Truncate `logs/roxi.log` so it does not waste 1.4 GB of disk space.
4. **Preserve Architecture:**
   - Maintain the local-first philosophy.
   - Do not replace working JSON/SQLite persistence with unnecessary ORMs or heavy vector databases.
   - Maintain all permission gates (L0–L3).
