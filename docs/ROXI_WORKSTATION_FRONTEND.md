# ROXI Desktop AI Workstation — Frontend Integration & Architecture

**Design Source:** Google Stitch AI Desktop Workstation (`stitch_roxi_desktop_ai_workstation`)  
**Design System:** Synthetic Intelligence Shell (`docs/stitch_design/synthetic_intelligence_shell/DESIGN.md`)  
**Target Hardware:** Windows 11, Intel Core i7 12th Gen H-Series, NVIDIA RTX 3050 Laptop GPU (4 GB VRAM), 16 GB RAM  
**Status:** FULLY INTEGRATED & VERIFIED (115/115 TESTS GREEN)  

---

## 1. Executive Summary

ROXI's web frontend has been completely transitioned to the **Stitch Desktop AI Workstation**, a cyber-HUD desktop operating system interface.

The frontend is served locally by the aiohttp server at `http://127.0.0.1:8765/` and provides:
1. **Unified Multi-View Workspace:** Seamless tab switching via the left **Workspace Rails** among four core operational views without page reload or WebSocket disconnection.
2. **Dedicated Modular Endpoints:** Direct URLs for all primary workspaces:
   - `/` or `/dashboard`: The flagship **ROXI Workstation Dashboard**.
   - `/personality-studio`: The **Personality Studio** with synapse tuning, intent auto-routing, and persona gauges.
   - `/settings`: The **System & Companion Parameters** workspace with six subsystem domains.
   - `/telegram`: The **Telegram Server Control & Task History** interface.
3. **Real-Time Backend Synchronization:** Live WebSocket connection handling streaming text generation, tool execution status events, Web Audio microphone recording and voice synthesis playback, dynamic auto-routing, and 2-second hardware telemetry loops.

---

## 2. Workstation Views & Structure

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│  Top Header: ROXI v2.5 OS | ● ONLINE (14ms) | [Qwen 2.5 1.5B] | Voice Waves | Controls │
├──────────────┬─────────────────────────────────────────────────────────────────────────┤
│ Workspace    │ Multi-View Dynamic Workstation Viewport                                 │
│ Rails        │                                                                         │
│              │ [ View 1: Dashboard ]                                                   │
│ ⊞ Dashboard  │ ├─ Left: Core Status + 4 Archetypes (REX, ARIA, EVA, VICTOR)            │
│ 💬 Chat       │ ├─ Center: OLED Robotic Eyes Visor + Waveform + Live Chat + Input Deck  │
│ 🧠 Persona    │ └─ Right: Telegram Bridge Card + Tools Matrix + Hardware + Router       │
│ ⚡ Memory     │                                                                         │
│ ⏰ Reminders  │ [ View 2: Personality Studio ]                                          │
│ 📁 Files      │ └─ Synapse Classifier + 4 Archetype Cards with Sliders & Voice Engine   │
│ 📜 History    │                                                                         │
│ ⚙ Settings   │ [ View 3: System Settings ]                                             │
│              │ └─ 6 Domains: General, Models, Avatar & Ocular, Voice, Telegram, Security│
│              │                                                                         │
│ [Inference]  │ [ View 4: Telegram Server Control ]                                     │
│ Qwen 2.5     │ └─ Daemon Hook + 4-Stat Counters Bento + Interactive Terminal Log Feed  │
├──────────────┴─────────────────────────────────────────────────────────────────────────┤
│  Bottom Status: VRAM: 4.2/12GB | CPU: 18% | GPU: 41°C | Local Daemon | Encrypted Core  │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

### 2.1 View 1 — Workstation Dashboard (`/dashboard`)
- **Center OLED Visor:** Twin luminous robotic eyes displayed on an OLED black monitor with ambient horizon glow, scanlines, and expression buttons (`Idle`, `Listening`, `Thinking`, `Happy`, `Sarcastic`, `Focused`).
- **Live Chat Stream:** Markdown rendering, streaming cursor tokens, latency benchmarks, and tool execution status pills (`check_circle`, `Desktop Control`, etc.).
- **Input Deck:** Continuous prompt input with `>_` terminal prompt, voice synthesizer toggle (`VOICE: ON` / `VOICE: MUTED`), microphone button with pulsing audio aura, and tool attachment triggers.
- **Left Column:** ROXI Core Identity status, system navigation channels, and active companion cards with quick archetype switching.
- **Right Column:**
  - **Telegram Server Control Card:** Server toggle (`STOP SERVER` / `START SERVER`), state simulation pills (`STARTING`, `ONLINE`, `STOPPING`, `OFFLINE`, `ERROR`), and terminal daemon hook feed.
  - **Tools Matrix:** 8 dispatched system tools (File System, Terminal, Browser Auto, Desktop Ctrl, Image Gen, Doc Processor, Phone Relay, Neural Memory).
  - **Hardware Deck:** CPU utilization %, GPU temperature & load, System RAM, and VRAM gauges.
  - **Model Routing Monitor:** Dynamic query path classification, confidence scores, and target model dispatching.

### 2.2 View 2 — Personality Studio (`/personality-studio`)
- **Synapse Classifier:** FastText Intent auto-route toggle and active persona tracking.
- **Four Companion Columns:**
  - **REX (Companion):** Sarcasm Index, Humor Ratio, Formality Level, Expression Intensity, ElevenLabs Neural Echo-Banter.
  - **ARIA (Teacher):** Socratic Depth, Patience Factor, Step-by-Step Breakdown, VALL-E Structure Clara-Academic.
  - **EVA (Social Coach):** Empathetic Attunement, Conflict De-escalation, Emotional Nuance, Bark Vocal Serena-Calm.
  - **VICTOR (Strategist):** Bottom-Line Density, Risk Modeling, ROI Focus, Executive Voice.

### 2.3 View 3 — System & Companion Parameters (`/settings`)
- **6 Subsystem Domains:** General Preferences, AI & Local Models, Avatar & Robotic Eye Controls, Voice & Audio, Telegram Bridge, Security & Permissions.
- **Avatar & Ocular Section:** Full controls for eye shapes (`rounded-rect`, `oval`, `circle`, `curved`), photon wavelength color presets, scale slider ($70\%$ to $140\%$), glow bloom ($20\%$ to $180\%$), animation speed, organic blinking rate ($4$ to $16$ blinks/min), and an interactive 18-emotion tester dropdown.

### 2.4 View 4 — Telegram Server Control & Task History (`/telegram`)
- **Daemon Hook Strip:** Service PID, CPU %, Memory allocation (MB), Socket connection (`127.0.0.1:8081`).
- **Telemetry Counters Bento:** Incoming Packets ($1,428$), Tool Dispatches ($312$), Failed Requests ($0$), and Average Latency ($142\text{ms}$).
- **Interactive Terminal Feed:** Live tailing log stream of daemon updates.

---

## 3. Real-Time Backend Integration (`app.js`)

The client-side controller ([app.js](file:///c:/Users/jangi/OneDrive/Desktop/roxy/app/ui/web/app.js)) connects directly to ROXI's Python backend:

1. **WebSocket Communication (`/ws`):**
   - Handles `roxi:state` events to transition robotic eyes and UI state badges.
   - Handles `roxi:token` stream events for live token-by-token generation in chat.
   - Handles `roxi:tool_event` to render real-time tool execution pills.
   - Handles `roxi:audio` by playing synthesized TTS audio through Web Audio API while animating waveform bars.
   - Handles `system:telemetry` to keep hardware metrics (CPU, RAM, GPU, VRAM) updated every 2 seconds.
2. **Push-To-Talk Voice Input:**
   - Microphone input captured using the browser's `MediaRecorder` API.
   - Transmits `chat:voice` with Base64 audio payload directly to the local Faster-Whisper pipeline.
3. **Dynamic Archetype Synchronization:**
   - Clicking companion cards sends `personality:set` and updates the active personality, system prompts, voice engines, and eye colors seamlessly.

---

## 4. Test Verification Results

All unit and integration tests run cleanly with zero regressions:

```powershell
pytest tests/ -v
# Result: 115 passed in 36s
```

All 4 dedicated views and static assets are accessible:
- `GET /` $\rightarrow$ $200\text{ OK}$
- `GET /dashboard` $\rightarrow$ $200\text{ OK}$
- `GET /personality-studio` $\rightarrow$ $200\text{ OK}$
- `GET /settings` $\rightarrow$ $200\text{ OK}$
- `GET /telegram` $\rightarrow$ $200\text{ OK}$
