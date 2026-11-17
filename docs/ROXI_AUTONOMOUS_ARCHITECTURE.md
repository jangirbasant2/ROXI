# ROXI Autonomous Personal AI Operating System — System Architecture

**Date:** 2026-11-14  
**Project:** ROXI — Autonomous Personal AI Operating System  
**Author:** Principal AI Systems Architect  
**Status:** ARCHITECTURE DESIGN BASELINE

---

## 1. System Overview

ROXI is engineered as an **Autonomous Personal AI Operating System** that sits as an intelligent orchestration layer on top of Windows 11. It transforms natural language instructions into verified autonomous actions across desktop applications, web environments, the Google Workspace ecosystem, and local software development workspaces.

```
┌───────────────────────────────────────────────────────────────────────────────────────┐
│                           ROXI CYBER-HUD WORKSTATION                                 │
│    Left Panel: Rails & Companions │ Center: OLED Eyes & Chat │ Right: Ops & Status    │
└──────────────────────────────────────────┬────────────────────────────────────────────┘
                                           │ WebSocket / REST API
┌──────────────────────────────────────────▼────────────────────────────────────────────┐
│                              ROXI CORE RUNTIME                                        │
│  ┌────────────────────────┐  ┌────────────────────────┐  ┌────────────────────────┐  │
│  │   Supervisor Agent     │  │     Model Router       │  │    FastText Intent     │  │
│  │   & Task State Machine │  │  (Ollama / Gemini API) │  │       Classifier       │  │
│  └───────────┬────────────┘  └───────────┬────────────┘  └───────────┬────────────┘  │
└──────────────┼───────────────────────────┼───────────────────────────┼────────────────┘
               │                           │                           │
┌──────────────▼───────────────────────────▼───────────────────────────▼────────────────┐
│                       UNIVERSAL TOOL REGISTRY & PERMISSION GATE                       │
│                       L0 (Read) | L1 (Low) | L2 (Confirm) | L3 (Strict)               │
└──────────────┬───────────────────────────┬───────────────────────────┬────────────────┘
               │                           │                           │
    ┌──────────▼──────────┐     ┌──────────▼──────────┐     ┌──────────▼──────────┐
    │  Computer Agent     │     │   Browser Agent     │     │  Google Ecosystem   │
    │  - mss Screenshots │     │   - Playwright Async│     │  - OAuth 2.0 Loopback│
    │  - pywin32 Windows  │     │   - DOM Extraction  │     │  - DPAPI Token Store│
    │  - pyautogui Keys   │     │   - Form Automation │     │  - Gmail / Drive    │
    │  - psutil Processes │     │   - File Downloads  │     │  - Docs / Sheets    │
    └─────────────────────┘     └─────────────────────┘     │  - Calendar / Tasks │
                                                            └─────────────────────┘
               │                           │                           │
    ┌──────────▼──────────┐     ┌──────────▼──────────┐     ┌──────────▼──────────┐
    │ Autonomous Coding   │     │ Document Engine     │     │ Memory & Context    │
    │ - Git Checkpoints   │     │ - PyMuPDF (PDF OCR) │     │ - User Profile JSON │
    │ - AST Code Analysis │     │ - python-docx (Doc) │     │ - Episodic Tasks    │
    │ - Subprocess Tests  │     │ - python-pptx (PPT) │     │ - Short-term Scratch│
    │ - Self-Healing Loop │     │ - xlsxwriter (XLSX) │     │ - Audit Logs        │
    └─────────────────────┘     └─────────────────────┘     └─────────────────────┘
```

---

## 2. Architectural Subsystems

### 2.1 Subsystem 1: Computer Control Engine (`app/computer/`)

The Computer Control Engine provides full-stack desktop agency on Windows 11.

- **`screen.py` — Screen Perception:**
  - High-speed screen grabbing via `mss`.
  - Multi-monitor resolution mapping.
  - Per-monitor DPI awareness enforcement via `ctypes.windll.shcore.SetProcessDpiAwareness(2)`.
  - Cropping, downsampling, and visual coordinate translation.
- **`windows.py` — Window & Application Management:**
  - Enumerate visible desktop windows (`win32gui.EnumWindows`).
  - Active foreground window detection (`win32gui.GetForegroundWindow`).
  - Window focus, minimize, maximize, restore, and close (`win32gui.ShowWindow`, `win32gui.SetForegroundWindow`).
  - Application launcher via Windows Registry `App Paths` and `Start-Process`.
- **`input.py` — Input Synthesis:**
  - Mouse click, double click, right click, drag, and scroll via `pyautogui` with fail-safe boundaries.
  - Keyboard typing with humanized delay and key down/up events.
  - Shortcut dispatch (`Ctrl+C`, `Ctrl+V`, `Win+R`, `Alt+Tab`, etc.).
- **`system.py` — System Telemetry & Process Management:**
  - Real-time CPU, RAM, disk, and network stats via `psutil`.
  - GPU utilization and VRAM via `nvidia-smi` parser.
  - Process tree enumeration and graceful/forced termination (`process.terminate()`, `process.kill()`).

---

### 2.2 Subsystem 2: Web & Browser Automation Engine (`app/browser/`)

The Browser Automation Engine enables ROXI to navigate, search, read, and interact with the web autonomously.

- **`engine.py` — Playwright Lifecycle:**
  - Asynchronous Playwright browser management (`playwright.async_api`).
  - Shared persistent browser contexts with custom user agent and viewport settings.
  - Headless execution for background tasks; headful mode when user observation is requested.
- **`actions.py` — Page Actions:**
  - Navigation with intelligent network idle waiting (`page.goto(url, wait_until='domcontentloaded')`).
  - Content extraction: Markdown conversion, main content stripping (removing ads/nav bars), title and meta tag extraction.
  - Interactive element clicking, text input, dropdown selection, file upload (`page.set_input_files`), and download handling (`page.expect_download`).
  - Full-page and element screenshot capture.
- **`safety.py` — Browser Guardrails:**
  - Permission gating: read-only browsing (L0), form input (L1), form submission/checkout (L2/L3).
  - Explicit refusal of CAPTCHA/anti-bot bypasses per system guidelines.

---

### 2.3 Subsystem 3: Google Workspace Integration (`app/integrations/google/`)

A fully modular, independently testable Google Workspace ecosystem.

```
app/integrations/google/
├── __init__.py          # Exports unified GoogleClient
├── auth/
│   ├── oauth.py         # RFC 8252 Loopback OAuth 2.0 flow (http://127.0.0.1:8085/)
│   └── store.py         # Windows DPAPI encrypted token storage (~/.roxi/credentials)
├── common/
│   └── client.py        # Base Google API service factory & exponential backoff client
├── gmail/
│   └── service.py       # Read, search, filter, draft, send (L2), attachments
├── drive/
│   └── service.py       # Search, list, read, upload, download, create folders, share (L2), delete (L3)
├── docs/
│   └── service.py       # Create, read, batchUpdate formatting, generate reports, export
├── sheets/
│   └── service.py       # Create, read range, write range, formulas, data tables, export
├── slides/
│   └── service.py       # Create presentation, add slides, format text boxes, outlines
├── calendar/
│   └── service.py       # List events, create event (L2), check conflicts, update
├── tasks/
│   └── service.py       # List task lists, create tasks, update due dates, complete
├── contacts/
│   └── service.py       # Search contacts, retrieve details, create contact (L2)
├── meet/
│   └── service.py       # Create meeting link via Google Calendar conferenceData
├── maps/
│   └── service.py       # Places search, geocoding, directions, distance calculations
└── search/
    └── service.py       # Web research via Custom Search API / DuckDuckGo fallback
```

---

### 2.4 Subsystem 4: Autonomous Coding Engine (`app/coding/`)

A self-contained autonomous software engineer capable of building, modifying, and fixing software.

- **`workspace.py` — Project & Code Inspector:**
  - Directory tree scanning and `.gitignore` awareness.
  - Language detection across Python, TypeScript, JavaScript, HTML, CSS, C/C++, Java, SQL, Rust, Go.
  - Dependency detection (`requirements.txt`, `package.json`, `pyproject.toml`, `Cargo.toml`).
  - AST analysis for symbol mapping, imports, and syntax validation.
- **`git_guard.py` — Git Checkpoint Manager:**
  - Automated checkpoint commit/branch creation before substantial edits.
  - Clean rollback mechanism if test suite fails or regressions occur.
- **`executor.py` — Sandboxed Runner & Test Harness:**
  - Controlled subprocess execution of test suites (`pytest`, `npm test`, `python script.py`).
  - Strict timeout limits, stdout/stderr capture, returncode verification.
- **`healing.py` — Self-Healing Bug Fixer:**
  - Parse error outputs and stack traces.
  - Pinpoint failing source file and line numbers.
  - Formulate targeted surgical patches.
  - Apply edits, re-run tests, and verify fix before committing.

---

### 2.5 Subsystem 5: Multi-Agent Collaboration Network (`app/agents/`)

Expanded multi-agent architecture with specialized roles:

```
                  ┌──────────────────────┐
                  │   SUPERVISOR AGENT   │  (Mission Orchestration)
                  └──────────┬───────────┘
                             │
         ┌───────────────────┼───────────────────┐
         │                   │                   │
┌────────▼────────┐ ┌────────▼────────┐ ┌────────▼────────┐
│  PLANNER AGENT  │ │ COMPUTER AGENT  │ │  BROWSER AGENT  │
│  (Decomposition)│ │ (Desktop Control│ │  (Web Automation│
└────────┬────────┘ └─────────────────┘ └─────────────────┘
         │
         ├───────────────────┬───────────────────┐
         │                   │                   │
┌────────▼────────┐ ┌────────▼────────┐ ┌────────▼────────┐
│  FRONTEND DEV   │ │   BACKEND DEV   │ │  GOOGLE AGENT   │
│  (UI / Web Apps)│ │  (Logic / APIs) │ │ (Workspace APIs)│
└────────┬────────┘ └────────┬────────┘ └─────────────────┘
         │                   │
         └─────────┬─────────┘
                   │
         ┌─────────▼─────────┐
         │     QA AGENT      │  (Independent Test Verification)
         └─────────┬─────────┘
                   │
         ┌─────────▼─────────┐
         │ SECURITY REVIEWER │  (L0-L3 Permission Compliance)
         └───────────────────┘
```

---

### 2.6 Subsystem 6: Autonomous Task Execution Engine (`app/tasks/`)

- **`engine.py` — Task State Machine:**
  - Manages complex multi-step tasks across application lifecycles.
  - States: `PLANNING`, `READY`, `RUNNING`, `WAITING_FOR_APPROVAL`, `VERIFYING`, `COMPLETED`, `FAILED`, `CANCELLED`.
  - Pause, resume, retry, cancel, and emergency stop.
- **`store.py` — Persistent Task Queue:**
  - Stores task states in `data/tasks/task_queue.json`.
  - Preserves task context across application restarts.

---

### 2.7 Subsystem 7: Security & Permission Gateway (`app/security/`)

- **Permission Tiers:**
  - **L0 (Read-Only):** Automatic approval.
  - **L1 (Low-Risk Local):** Automatic approval with audit log.
  - **L2 (Consequential / External):** Mandatory user confirmation via Web UI modal or Telegram.
  - **L3 (High-Risk / Destructive):** Mandatory explicit confirmation with specific warning.
- **DPAPI Credential Isolation:**
  - Credentials stored in hardware/user-bound encrypted format via `win32crypt`.
- **Emergency Stop:**
  - Immediate kill signal terminating all child subprocesses, browser instances, and active tasks.

---

## 3. Data & Event Communication

### 3.1 WebSocket Protocol (`/ws`)

| Event Type | Direction | Payload | Description |
| :--- | :--- | :--- | :--- |
| `task:plan` | Client $\rightarrow$ Server | `{ "goal": str }` | Initiate planning of autonomous goal |
| `task:update` | Server $\rightarrow$ Client | `{ "task_id": str, "state": str, "progress": float }` | Broadcast task progress |
| `task:approval_request` | Server $\rightarrow$ Client | `{ "request_id": str, "level": int, "tool": str, "detail": str }` | Request user approval for L2/L3 |
| `task:approval_response` | Client $\rightarrow$ Server | `{ "request_id": str, "approved": bool }` | User response from UI modal |
| `computer:state` | Server $\rightarrow$ Client | `{ "active_window": str, "processes": int }` | Desktop status update |
| `google:status` | Server $\rightarrow$ Client | `{ "connected": bool, "account": str, "services": list }` | Google connection state |
| `emergency_stop` | Client $\rightarrow$ Server | `{}` | Immediate kill switch |

---

## 4. Verification & Testing Strategy

Each subsystem is accompanied by comprehensive automated tests in `tests/`:
1. `tests/test_computer.py`: Screen capture, window enumeration, process monitoring, input generation.
2. `tests/test_browser.py`: Navigation, content extraction, download handling, error recovery.
3. `tests/test_google.py`: OAuth loopback mock, DPAPI encryption, Gmail/Drive/Docs/Sheets/Calendar operations.
4. `tests/test_coding_agent.py`: Project inspection, Git checkpoints, test execution, self-healing patch loop.
5. `tests/test_autonomous_tasks.py`: End-to-end task execution state machine and approval workflows.
6. `tests/test_security_gate.py`: L0-L3 enforcement, prompt injection defense, emergency stop.

Proceed to generate the implementation roadmap ([docs/ROXI_IMPLEMENTATION_ROADMAP.md](file:///c:/Users/jangi/OneDrive/Desktop/roxy/docs/ROXI_IMPLEMENTATION_ROADMAP.md)).
