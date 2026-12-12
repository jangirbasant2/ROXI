# ROXI Evolution Plan: Jarvis Multi-Agent OS + Floating Always-On-Top Bot/Notch

**Phase 0 Gate Deliverable**  
**Date:** 2026-12-06  
**Target Hardware:** Windows 11, Intel Core i7 12th Gen, NVIDIA RTX 3050 Laptop GPU (`4,096 MiB` VRAM), 16 GB RAM  
**Skill References Created:**
1. [`docs/plans/01_tauri_transparent_overlay.md`](file:///c:/Users/jangi/OneDrive/Desktop/roxy/docs/plans/01_tauri_transparent_overlay.md)
2. [`docs/plans/02_windows_app_awareness.md`](file:///c:/Users/jangi/OneDrive/Desktop/roxy/docs/plans/02_windows_app_awareness.md)
3. [`docs/plans/03_multi_agent_vram_orchestration.md`](file:///c:/Users/jangi/OneDrive/Desktop/roxy/docs/plans/03_multi_agent_vram_orchestration.md)
4. [`docs/plans/04_local_video_explainer_pipeline.md`](file:///c:/Users/jangi/OneDrive/Desktop/roxy/docs/plans/04_local_video_explainer_pipeline.md)
5. [`docs/plans/05_windows_autostart_and_automation.md`](file:///c:/Users/jangi/OneDrive/Desktop/roxy/docs/plans/05_windows_autostart_and_automation.md)

---

## 1. Exact Inventory of Files to Delete, Create, and Modify

### A. Files to DELETE (Old Multi-Page Cyber-HUD)
All old multi-view Cyber-HUD pages, procedural eye/face/orb scripts, screenshots, and vendor 3D bloat under `app/ui/web/`:
- `app/ui/web/index.html` *(replaced cleanly by minimal floating bot/notch `index.html`)*
- `app/ui/web/dashboard.html`
- `app/ui/web/personality-studio.html`
- `app/ui/web/settings.html`
- `app/ui/web/telegram.html`
- `app/ui/web/eyes.js`
- `app/ui/web/face.js`
- `app/ui/web/orb.js`
- `app/ui/web/character.js`
- `app/ui/web/app.js` *(replaced by minimal bot/notch `bot.js`)*
- `app/ui/web/style.css` *(replaced cleanly by minimal transparent overlay `style.css`)*
- `app/ui/web/vendor/three.module.js` (and `vendor/` directory)
- `app/ui/web/assets/screenshots/` (entire directory: `dashboard.png`, `personality-studio.png`, `settings.png`, `telegram.png`)
- `app/ui/web/assets/avatars/` (unused old HUD portrait images)

### B. Files to CREATE
1. **Frontend (Minimal Floating Bot / Notch UI):**
   - `app/ui/web/index.html` — Single minimal transparent shell supporting Notch/Float bot view AND on-demand lightweight Settings view (`?view=settings`).
   - `app/ui/web/bot.js` — 60 FPS Canvas cute animated character (`idle`, `listening`, `thinking`, `speaking`, `delegating`, `app-reacting`), dynamic agent color palettes, quick speech/input bubble, WebSocket client (`ws://127.0.0.1:8765/ws`), right-click menu integration, and Settings popover controller.
   - `app/ui/web/style.css` — Pure transparent root (`background: transparent !important`), compact pill/orb styling, glassmorphic dark translucent speech/command bubble.
2. **Backend — Jarvis Multi-Agent OS:**
   - `app/agents/jarvis.py` — `JarvisOrchestrator` + `AgentProfile` definitions for **ROXI** (Head `#00D4FF`) + 5 independent specialists: **ATLAS** (`#10B981`), **JARVIS-DEV** (`#6366F1`), **ATHENA** (`#A855F7`), **NOVA** (`#EC4899`), **FRIDAY** (`#F97316`), each with isolated system prompts, per-agent transcripts, tool whitelists, and coordinated multi-agent execution.
   - `app/agents/proactive.py` — `ProactiveCareerCoach` (`ATLAS`) randomized startup check-in scheduler, cooldown guard (`data/atlas_checkin_state.json`), and varied career/engineering nudges.
   - `app/memory/vector_store.py` — `JarvisMemoryStore` SQLite-backed (`data/memory/jarvis_memory.db`) persistent hybrid vector + lexical memory with per-agent isolated namespaces (`atlas`, `jarvis_dev`, `athena`, `nova`, `friday`, `roxi`) and shared user memory (`shared`), powered by local `nomic-embed-text` when Ollama is up + lexical fallback offline.
   - `app/computer/watcher.py` — `ForegroundAppWatcher` tracking active Windows foreground window + last non-ROXI target window (`hwnd`, `process`, `title`, `category`, `rect`).
   - `app/media/videogen.py` — `LocalVideoExplainer` offline programmatic `.mp4` generator (`Pillow`/`matplotlib` slides + `edge-tts`/fallback narration + `moviepy`/`imageio_ffmpeg` H.264 export to `data/media/videos/`).
   - `app/core/autostart.py` — Clean Windows `HKCU\...\Run` auto-start manager + persisted desktop preferences (`data/bot_settings.json`).
3. **Tests:**
   - `tests/test_jarvis_orchestrator.py` — Delegation across all 5 specialists + ROXI, per-agent tool whitelists, VRAM model tier mapping, per-agent isolated memory + shared memory, proactive ATLAS check-in cooldown/randomization.
   - `tests/test_app_watcher.py` — Foreground window tracking, non-ROXI target preservation, app category classification.
   - `tests/test_video_explainer.py` — Real end-to-end `.mp4` generation & verification via `moviepy` + bundled `ffmpeg`.
   - `tests/test_bot_ui.py` — Replaces obsolete Cyber-HUD tests (`test_face_ui.py` / `test_robotic_eyes.py`); verifies deleted HUD routes return 404, minimal bot/notch UI serves cleanly, and WebSocket endpoints/events work.
   - `tests/test_autostart.py` — Isolated Windows auto-start registry helper (sandboxed/mocked cleanly) and settings persistence + security smooth local trust profile.

### C. Files to MODIFY
1. `src-tauri/tauri.conf.json` — Shrink `main` window to `184×62` transparent frameless always-on-top `skipTaskbar: true`, `shadow: false`, `noRedirectionBitmap: true`, `resizable: false`, product title `"ROXI"`.
2. `src-tauri/src/lib.rs` — WebView2 zero-alpha background setup, top-center Notch docking & Free-Float dragging/positioning, dynamic resize commands (`set_bot_layout`, `set_bot_mode`, `set_autostart`, `open_settings_window`, `show_context_menu`), native Tauri right-click context menu (`Menu`/`popup_menu`), improved `find_project_root()` for auto-start working-directory resilience, and tray integration.
3. `src-tauri/capabilities/default.json` — Include `"settings"` alongside `"main"` window label.
4. `app/integrations/websocket_server.py` — Remove deleted `/dashboard`, `/personality-studio`, `/settings`, `/telegram`, and `AVATARS_DIR` static route; connect `JarvisOrchestrator`, `ForegroundAppWatcher`, `ProactiveCareerCoach`, `autostart`, and new WS events (`roxi:app_context`, `roxi:agent_changed`, `roxi:proactive_checkin`, `bot:set_mode`, `bot:get_settings`, `bot:save_settings`, `bot:action`). Preserve `/ws`, `/health`, `/`, and existing `voice_profile:*`, `gpu:*`, `task:*`, `security:*`, `voice:*` messages.
5. `app/models/router.py` — Add offline Ollama manifest discovery fallback (`~/.ollama/models/manifests`) so fast/accurate/coder selection works accurately even when Ollama daemon is cold or in offline tests; keep `qwen2.5:1.5b` (fast), `qwen3:4b` (reasoning/teacher/creator), `qwen2.5-coder:7b` (coder on-demand via `GPUResourceManager`).
6. `app/agents/supervisor.py` & `app/app.py` — Register `media_create_explainer_video`, `jarvis_delegate`, `app_active_context`, `jarvis_memory_remember`, `jarvis_memory_search` cleanly into `ToolRegistry` (keeping all existing 81 tools intact); allow CLI `/delegate` and `Supervisor` to interoperate cleanly with `JarvisOrchestrator`.
7. `app/security/gateway.py` — Add `local_trust_mode` smooth policy for everyday interactive `L0`/`L1` & safe user-initiated window/focus actions while preserving strict `emergency_stop`, credential refusal, and `L2`/`L3` confirmation on destructive/external actions.
8. `tests/test_face_ui.py`, `tests/test_robotic_eyes.py`, `tests/test_personalities.py` — Remove obsolete assertions for deleted HUD files (`face.js`, `eyes.js`, `orb.js`, `character.js`, `/dashboard`, `/settings`, etc.) while keeping valid backend personality/telemetry tests clean (merging/replacing obsolete UI tests into `tests/test_bot_ui.py`).
9. `requirements.txt` — Document `moviepy>=1.0.3`, `imageio-ffmpeg>=0.4.9`, `matplotlib>=3.8.0`, `pywin32>=306; sys_platform == 'win32'`, `webrtcvad>=2.0.10`.
10. `docs/ROXI_FINAL_TEST_REPORT.md` — Final Phase 4 test and VRAM audit update.

---

## 2. Dependencies Audit
All required packages are **already installed** in the active Python `3.12.10` environment:
- **Overlay & Tray:** Tauri `2.12.5` (Rust Cargo dependencies already cached; no new Cargo crates needed).
- **App Awareness & Windows Automation:** `pywin32` (`win32gui`, `win32process`, `win32con`, `winreg`), `psutil 7.2.2`, `pyautogui 0.9.54`, `mss 10.2.0`, `playwright`.
- **Video Generation Pipeline:** `Pillow 12.2.0`, `matplotlib 3.11.0`, `numpy 2.4.6`, `moviepy 1.0.3`, `imageio_ffmpeg 0.6.0` (bundled `ffmpeg-win-x86_64-v7.1.exe`), `edge-tts 7.3.1`.
- **Vector Memory & Classification:** `sqlite3` (stdlib), `scikit-learn 1.9.0`, `requests 2.34.2`.

---

## 3. Constrained 4 GB VRAM Budget (`RTX 3050 4,096 MiB`)

| Workload / Agent | Active Model(s) | Estimated VRAM Usage | Lease Policy (`GPUResourceManager`) |
| :--- | :--- | :--- | :--- |
| Windows Desktop + WebView2 Overlay + Tray | N/A | ~200–450 MiB | System baseline |
| **ROXI / FRIDAY / ATLAS** (Fast Routing & Chat) | `qwen2.5:1.5b` | ~1,100–1,400 MiB | Kept warm for snappy sub-2s TTFT |
| **ATHENA / NOVA** (Deep Teaching / Storyboard) | `qwen3:4b` | ~2,700–3,000 MiB | Evicts `qwen2.5:1.5b` if free VRAM < `required + 350 MiB` |
| **JARVIS-DEV** (Heavy Coding) | `qwen2.5-coder:7b` (on-demand) | ~3,500+ MiB (partial offload) | Explicitly calls `unload_idle_models()` first; CPU fallback supported |
| **Vector Embeddings** | `nomic-embed-text:latest` | ~300 MiB (or CPU) | Quick embed or offline lexical fallback |
| **NOVA Video Creation (`videogen.py`)** | Pillow + Matplotlib + FFmpeg | **0 MiB GPU** | Pure CPU 720p H.264 pipeline — zero LLM eviction needed |
| **Peak Safe Envelope** | 1 LLM active at a time | **< 3,746 MiB** (`>= 350 MiB` headroom) | Never co-loads `4b`/`7b` alongside another LLM |

---

## 4. Test Plan (Phase 4 Target: 100% Pass Rate)

1. **Removed HUD Verification (`tests/test_bot_ui.py`):**
   - Assert old HUD files are deleted and `/dashboard`, `/settings`, `/personality-studio`, `/telegram`, `/eyes.js`, `/face.js`, `/orb.js`, `/character.js` return `404`.
   - Assert `/` returns minimal floating bot/notch HTML containing `bot.js`, `style.css`, Canvas character, quick bubble, and WebSocket hooks.
2. **Jarvis Multi-Agent Orchestrator (`tests/test_jarvis_orchestrator.py`):**
   - Verify **ROXI** and all 5 specialists (**ATLAS**, **JARVIS-DEV**, **ATHENA**, **NOVA**, **FRIDAY**) have distinct IDs, colors, prompts, tool whitelists, and delegation routing accuracy.
   - Verify tool whitelist enforcement blocks unauthorized tools per specialist.
   - Verify `GPUResourceManager` prevents simultaneous heavy LLM loading under 4 GB budget.
   - Verify isolated per-agent memory namespaces (`SQLite`) + shared user memory (`shared`) and secret rejection.
   - Verify **ATLAS** proactive startup trigger randomization + anti-spam cooldown persistence.
3. **App Watcher (`tests/test_app_watcher.py`):**
   - Verify foreground window parsing, self-window filtering (`roxi.exe` excluded from `target_app`), and category classification (`coding`, `browser`, `engineering`, `study_docs`, `terminal`, `files`).
4. **Local Video Explainer (`tests/test_video_explainer.py`):**
   - Verify slide storyboard normalization, 1280×720 frame rendering, audio/fallback track generation, and real `.mp4` output file existence (`size > 10 KB`, valid MP4 container).
5. **Auto-Start & Trust Profile (`tests/test_autostart.py`):**
   - Verify Windows auto-start registry helper, settings persistence (`data/bot_settings.json`), and `SecurityGateway` smooth local trust mode while preserving `emergency_stop` and `L3` protections.
6. **Full Suite & Release Build:**
   - Run `pytest tests/ -v` across all tests (100% pass rate) and verify `cargo build --release --target x86_64-pc-windows-gnu` builds `roxi.exe` cleanly.
