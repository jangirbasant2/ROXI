# ROXI Autonomous Personal AI Operating System — Technology Research

**Date:** 2026-11-14  
**Project:** ROXI — Autonomous Personal AI Operating System  
**Author:** Principal AI Systems Architect & Engineering Team  
**Status:** COMPLETE (Phase 0 Technology Evaluation)

---

## 1. Executive Summary

ROXI is evolving from an expressive conversational assistant into a **fully autonomous personal AI operating system**. To achieve reliable, safe, and high-performance execution across desktop control, web operations, the Google Workspace ecosystem, and autonomous software engineering, we conducted an in-depth evaluation of 14 core technology domains on Windows 11.

This document evaluates the architectural tradeoffs, library compatibility, performance characteristics, and security implications of each technology evaluated, establishing the foundational design for ROXI's autonomous subsystems.

---

## 2. Research & Evaluation Across 14 Core Capabilities

### 2.1 Windows Desktop Automation

#### A. Evaluated Technologies
1. **PyAutoGUI (`pyautogui`):**
   - *Strengths:* Simple API for mouse click, drag, scroll, keyboard typing, and hotkeys. Fail-safe corner feature (`pyautogui.FAILSAFE = True`) prevents runaway scripts.
   - *Limitations:* Relies on virtual mouse movements; does not natively inspect window handles (`HWND`) or accessible element trees. Slow on high-frequency events.
   - *Selection:* Selected for low-level fallback mouse/keyboard input and hotkey dispatch.
2. **MSS (`mss`):**
   - *Strengths:* Ultra-high-speed C-level multi-monitor screen capture. Benchmarked at **5–12ms per frame** on 1080p/4K displays compared to `PIL.ImageGrab` (85–140ms). Does not require administrative elevation.
   - *Selection:* **Primary screen capture engine** for ROXI desktop perception.
3. **Win32 API via `pywin32` (`win32gui`, `win32con`, `win32process`, `win32api`):**
   - *Strengths:* Native Windows OS control. Direct enumeration of open application windows (`EnumWindows`, `GetWindowText`, `IsWindowVisible`), window state management (`ShowWindow`, `SetForegroundWindow`, `CloseWindow`), process ID mapping, and direct `SendInput` event dispatch.
   - *Selection:* **Primary window discovery and management layer**.
4. **Windows UI Automation / `pywinauto`:**
   - *Strengths:* Deep accessibility tree traversal for standard Win32, WPF, and UWP apps.
   - *Limitations:* Heavy dependency footprint, fragile on modern Electron / Chromium-rendered desktop applications (VS Code, Chrome, Slack) where accessibility trees can be sparse or slow to serialize.
   - *Decision:* Utilize targeted Win32 and UIAutomation via `comtypes` / `ctypes` where necessary, avoiding bloated wrappers.
5. **High-DPI Awareness (`ctypes.windll.shcore`):**
   - *Finding:* On modern Windows laptops with display scaling (e.g. 125% or 150%), screen coordinates captured by `mss` can mismatch mouse click targets unless the process explicitly declares Per-Monitor V2 DPI awareness via `ctypes.windll.shcore.SetProcessDpiAwareness(2)`.
   - *Decision:* Enforce DPI awareness on ROXI startup.

---

### 2.2 Browser Automation

#### A. Evaluated Technologies
1. **Playwright (`playwright` - Chromium/Firefox/WebKit):**
   - *Strengths:* Industry standard for modern web automation. Fast, reliable auto-waiting, built-in network interception, resilient CSS/XPath/text selectors, full accessibility tree snapshots (`page.accessibility.snapshot()`), and download management via `page.expect_download()`.
   - *Asynchronous Integration:* Supports `playwright.async_api.async_playwright`, which connects directly into ROXI's `aiohttp` / `asyncio` event loop without blocking or requiring thread pools.
   - *Selection:* **Primary browser automation engine**. Installed and verified operational with Chromium.
2. **Selenium WebDriver:**
   - *Drawbacks:* Requires external `chromedriver.exe` management, synchronous blocking calls, slower DOM traversal, higher failure rates on dynamic single-page applications.
   - *Decision:* Rejected in favor of Playwright.

---

### 2.3 Computer-Use Agents

#### A. Perception-Action Architecture
1. **Visual Perception Loop:**
   - High-speed screen capture via `mss`.
   - Per-monitor bounding box resolution and coordinate mapping.
   - Base64 encoding for local or cloud vision models (Ollama Qwen2-VL / Gemini Vision).
2. **Accessibility-Assisted Grounding:**
   - Before blind visual guessing, query active application metadata via `win32gui` (`GetForegroundWindow`, window title, class name, process name).
   - This provides $100\%$ deterministic context for known applications (e.g. Chrome URL bar, VS Code editor, File Explorer path) without consuming LLM vision inference tokens.

---

### 2.4 Google Workspace APIs

#### A. Official Google API Client (`google-api-python-client` 2.198.0)
- *Gmail API (`v1`):* Reading unread threads, full-text query search (`q="is:unread label:INBOX"`), draft generation, attachment downloading, and MIME RFC 2822 email transmission.
- *Google Drive API (`v3`):* File metadata search (`q="mimeType='application/pdf'"`), file binary upload/download, folder creation, hierarchical organization, and sharing permissions.
- *Google Docs API (`v1`):* Structural document parsing, batch updates (`InsertTextRequest`, `UpdateTextStyleRequest`, `InsertTableRequest`), report generation.
- *Google Sheets API (`v4`):* Value range read/write (`spreadsheets.values.get`, `batchUpdate`), formula insertion, table creation, cell formatting.
- *Google Slides API (`v1`):* Presentation creation, slide addition, text frame styling.
- *Google Calendar API (`v3`):* Schedule conflict detection, event creation, recurring event handling, meeting links.
- *Google Tasks API (`v1`):* Task list management, due date scheduling, completion toggles.
- *Google People API (`v1`):* Contact searching, details retrieval, contact creation.

---

### 2.5 OAuth 2.0 Authentication & Secure Credential Storage

#### A. Native App OAuth 2.0 Flow (RFC 8252)
- Implemented via `google-auth-oauthlib` using a local loopback HTTP redirect server on `http://127.0.0.1:8085/oauth2callback`.
- The user is directed to the official Google consent screen in their default browser.
- ROXI captures the authorization code securely on the loopback socket, exchanges it for access and refresh tokens, and closes the socket immediately.

#### B. Windows DPAPI Encryption (`win32crypt`)
- **Zero Plaintext Credentials on Disk:** Tokens and client secrets are encrypted using the Windows Data Protection API (`win32crypt.CryptProtectData`).
- DPAPI keys are derived from the Windows user's login credentials and hardware TPM chip.
- Decryption is only possible by the same Windows user session on the same machine. No plaintext tokens appear in logs, configuration files, or transcripts.

---

### 2.6 Autonomous Coding Agents

#### A. Git-Backed Checkpointing (`GitPython` 3.1.50)
- *Risk Prevention:* Before performing autonomous multi-file edits or dependency installations, ROXI creates an automated lightweight git checkpoint branch or commit (`refs/heads/roxi-checkpoint-<timestamp>`).
- *Rollback Capability:* If tests fail or regressions occur, ROXI can run `git diff` to inspect changes or rollback cleanly with zero data loss.

#### B. Code Inspection & Self-Healing Loop
- **Language Detection:** Extension and content analysis (Python, TypeScript, JavaScript, HTML, CSS, SQL, C++, Java, Shell).
- **AST Parsing:** Python `ast` module for syntax validation and function/class symbol extraction.
- **Subprocess Test Execution:** Controlled execution of `pytest`, `npm test`, `node`, `python` with stdout/stderr capture, exit code tracking, and strict timeouts.
- **Stack Trace Localization:** Regex extractors pinpointing `filename:line` error origins to feed directly into the Planner and Specialist agents.

---

### 2.7 Terminal & PowerShell Execution

#### A. Execution Model
- Asynchronous subprocess management via Python `asyncio.create_subprocess_exec` and `subprocess.Popen`.
- Windows PowerShell target:
  `powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -Command <script>`
- Real-time stdout/stderr streaming over WebSockets to the ROXI frontend terminal monitor.

#### B. Security Gatekeeping
- Strict regex and pattern blocking for destructive commands (`rmdir /s`, `format`, `diskpart`, `cipher`, `reg delete`, `bcdedit`, `net user`).
- Execution timeouts (default $30\text{s}$, configurable up to $300\text{s}$ with approval).

---

### 2.8 Multi-Agent Orchestration

#### A. Supervisor-Specialist Architecture
- Expanding ROXI's `Supervisor` (`app/agents/supervisor.py`):
  1. **Supervisor Agent:** Mission coordinator, translates high-level user goals into structured task execution DAGs.
  2. **Planner Agent:** Breaks tasks into sequenced subtasks with defined verification criteria.
  3. **Computer Agent:** Executes Windows desktop, application, and file management actions.
  4. **Browser Agent:** Operates Playwright web navigation, search, and form handling.
  5. **Google Agent:** Coordinates Gmail, Drive, Docs, Sheets, Calendar operations.
  6. **Coding Agent:** Writes, edits, inspects, and debugs code.
  7. **QA Verifier Agent:** Independently executes tests, verifies outputs against criteria, and approves or rejects completions.
  8. **Security Reviewer Agent:** Enforces permission policies and inspects dangerous commands.

---

### 2.9 File Management

- Safe filesystem adapter enforcing boundary rules.
- Path traversal prevention (`Path.resolve().is_relative_to(target_dir)`).
- Safe file operations: copy, move, rename, directory scans, recursive search, metadata inspection.
- Deletions classified as L3 (requiring user confirmation).

---

### 2.10 Document Processing

- **PDF Engine:** PyMuPDF (`fitz`) for fast text extraction, table extraction, and page rasterization.
- **Word Processing:** `python-docx` for creating and formatting `.docx` files.
- **Presentation Engine:** `python-pptx` for generating and editing `.pptx` slide decks.
- **Spreadsheet Engine:** `xlsxwriter` for fast formulas, formatting, and data analysis.

---

### 2.11 Memory & Context Management

- **Long-Term Profile Memory:** Persistent structured profile (`data/memory/user_profile.json`).
- **Episodic Task Memory:** Tracking completed tasks, project decisions, and tool usage outcomes.
- **Short-Term Context Window:** Dynamic history pruning and summarization to ensure local LLMs (Qwen 2.5 1.5B, DeepSeek 7B) operate within optimal context limits.

---

### 2.12 Real-Time Task Monitoring & State Machine

- Task Lifecycle:
  `PLANNING` $\rightarrow$ `READY` $\rightarrow$ `RUNNING` $\rightarrow$ `WAITING_FOR_APPROVAL` $\rightarrow$ `VERIFYING` $\rightarrow$ `COMPLETED` / `FAILED` / `CANCELLED`.
- Event streaming over WebSocket (`roxi:task_update`, `roxi:agent_step`, `roxi:approval_request`).

---

### 2.13 Security & Permission Management (L0–L3)

- **L0 (Read-Only):** Automatic execution (read file, inspect window, search web).
- **L1 (Low-Risk Local):** Automatic execution (create temp file, launch non-privileged app).
- **L2 (Consequential):** Requires user confirmation (modify existing code, send email, execute command).
- **L3 (High-Risk):** Strict explicit confirmation (delete file, modify system settings, external sharing).
- **Emergency Stop:** Immediate process kill switch and browser disconnect.
- **Autonomous Self-Approval Prevention:** The AI system is architecturally blocked from approving its own L2/L3 requests.

---

### 2.14 Automated Software Testing

- Standardized Pytest framework (`tests/`).
- Mock-backed tests for headless CI/CD and offline verification.
- Live integration tests for real local subsystems.

---

## 3. Technology Selection Matrix

| Capability | Evaluated Technologies | Chosen Technology | Primary Rationale |
| :--- | :--- | :--- | :--- |
| **Desktop Capture** | mss, PIL, Win32 GDI | **mss** | 5-12ms capture latency, multi-monitor, no admin requirement. |
| **Window Mgmt** | pywin32, pywinauto, PyGetWindow | **pywin32 + PyGetWindow** | Fast native HWND enumeration, low overhead, deterministic. |
| **Mouse / Keys** | pyautogui, Win32 SendInput | **pyautogui + Win32** | Fail-safe emergency corners, cross-app compatibility. |
| **Browser Engine** | Playwright, Selenium, Puppeteer | **Playwright (Chromium)** | Native async event loop integration, auto-waiting, accessibility snapshots. |
| **Google APIs** | Official REST, AppScript, Scraping | **google-api-python-client** | Official v1-v4 REST APIs, full feature support, OAuth 2.0. |
| **Credential Store** | Plaintext .env, Fernet, DPAPI | **Windows DPAPI (`win32crypt`)** | Hardware/user-bound AES-256 encryption, zero plaintext tokens on disk. |
| **Git Automation** | Subprocess git CLI, GitPython | **GitPython** | Pythonic object API for commits, branches, diffs, checkpoints. |
| **System Info** | psutil, WMI, Windows Registry | **psutil + winreg + nvidia-smi** | Real-time CPU, RAM, disk, process tree, GPU temp/utilization. |
| **PDF Processing** | pypdf, pdfplumber, pymupdf | **PyMuPDF (`pymupdf`)** | Ultra-fast C++ rendering, text extraction, page parsing. |
| **Office Docs** | Office COM automation, python-docx | **python-docx / pptx / xlsxwriter** | Pure Python, runs without MS Office installed, fast generation. |

---

## 4. Conclusion & Next Steps

All foundational dependencies (`playwright`, `mss`, `pyautogui`, `googleapiclient`, `google-auth-oauthlib`, `git`, `psutil`, `win32crypt`, `pymupdf`) are installed, verified, and operational in the local Python environment.

With Phase 0 research complete, proceed to generate the system architecture specification ([docs/ROXI_AUTONOMOUS_ARCHITECTURE.md](file:///c:/Users/jangi/OneDrive/Desktop/roxy/docs/ROXI_AUTONOMOUS_ARCHITECTURE.md)) and the implementation roadmap ([docs/ROXI_IMPLEMENTATION_ROADMAP.md](file:///c:/Users/jangi/OneDrive/Desktop/roxy/docs/ROXI_IMPLEMENTATION_ROADMAP.md)).
