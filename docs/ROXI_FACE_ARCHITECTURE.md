# ROXI Digital Face — System Architecture & Integration Specification

**Date:** 2026-11-13  
**Status:** Architecture Approved  
**Author:** Senior Software Architect & AI Interface Engineer  

---

## 1. System Overview

The ROXI Digital Face system transforms ROXI from a terminal/Telegram assistant into a live, interactive, holographic desktop presence. It consists of three tightly coupled layers:

```
┌────────────────────────────────────────────────────────────────────────┐
│                        ROXI BACKEND RUNTIME                            │
│                                                                        │
│  [Ollama / Gemini]     [Whisper STT]     [Edge/Piper TTS]              │
│          ▲                   ▲                   ▲                     │
│          ▼                   ▼                   ▼                     │
│   [ModelRouter]      [Task Manager]     [Tool Registry]                │
│          ▲                   ▲                   ▲                     │
│          └───────────────────┼───────────────────┘                     │
│                              ▼                                         │
│                 [aiohttp WebSocket Server (8765)]                      │
│                  - Event Dispatcher & State Hub                        │
│                  - Live Hardware Telemetry Poller                      │
│                  - Static Asset HTTP Server                            │
└──────────────────────────────┬─────────────────────────────────────────┘
                               │ WebSocket (JSON + Base64 Audio)
                               ▼
┌────────────────────────────────────────────────────────────────────────┐
│                        FRONTEND HUD DESKTOP                            │
│                                                                        │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │ TOP BAR: Telemetry (CPU, RAM, GPU, VRAM), Active Model, Status   │  │
│  ├─────────────────┬──────────────────────────────┬─────────────────┤  │
│  │ LEFT PANEL      │ CENTER VIEWPORT              │ RIGHT PANEL     │  │
│  │ - Conversations │ - Three.js Holographic Face  │ - Active Agent  │  │
│  │ - Recent Tasks  │ - 7 Animation State Shaders  │ - Tool Audit    │  │
│  │ - Long Memory   │ - Gaze & Blinking Engine     │ - Routing Intel │  │
│  │ - Reminders     │ - Audio-Reactive Waveforms   │ - Settings      │  │
│  ├─────────────────┴──────────────────────────────┴─────────────────┤  │
│  │ BOTTOM BAR: Mic Audio In, Text Input, Stream Status, Mode Toggle │  │
│  └──────────────────────────────────────────────────────────────────┘  │
│                                                                        │
│  ┌───────────────────────┐          ┌───────────────────────────────┐  │
│  │ Web Audio Analyser    │◄─────────┤ HTML5 Audio Output Stream     │  │
│  │ - FFT Frequency Bins  │          │ - Real-time MP3 Decoder       │  │
│  │ - Bass / Mid / Treble │          └───────────────────────────────┘  │
│  └──────────┬────────────┘                                             │
│             ▼                                                          │
│  [Face Particle Shader & Jaw Displacement Engine (60 FPS)]             │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Component Architecture

### 2.1 Backend Server Extensions (`app/integrations/websocket_server.py`)
1. **HTTP Static File Provider:**
   - Serves the compiled HUD interface from `app/ui/web/` at `http://127.0.0.1:8765/`.
   - Exposes `/api/telemetry` and `/api/state` REST fallbacks.
2. **WebSocket State & Stream Hub (`/ws`):**
   - Receives user prompts, audio triggers, and command payloads.
   - Streams LLM output chunks token-by-token in real time.
   - Pushes synthesized TTS MP3 audio chunks as base64 payloads.
   - Emits system telemetry events every 1.5 seconds.
3. **Hardware Telemetry Worker:**
   - Asynchronously queries `psutil` (CPU%, RAM%) and `nvidia-smi` (GPU utilization %, VRAM used/total MiB).
   - Non-blocking execution to ensure zero interference with LLM inference.

### 2.2 3D Holographic Facial Engine (`app/ui/web/face.js`)
Built with vanilla Three.js using a modular OOP architecture:
- **`RoxiFace` Class:**
  - **`constructGeometry()`:** Computes procedural 3D coordinates for facial landmarks (symmetrical skull contour, cheek arcs, nasal ridge, lips, upper/lower eyelids, and dual pupil rings).
  - **`createParticleMaterial()`:** Custom GLSL `ShaderMaterial` with uniforms:
    - `uTime`: Running elapsed clock.
    - `uAudioBass`, `uAudioMid`, `uAudioTreble`: Normalized FFT frequency levels (0.0 to 1.0).
    - `uState`: Current active state ID (0 to 6).
    - `uBaseColor`, `uAccentColor`: Smoothly interpolated vec3 color targets.
    - `uBlink`: Eyelid vertical scale factor (0.0 = fully closed, 1.0 = open).
  - **`OrbitalSystem`:** Concentric orbital telemetry rings with dashed coordinate markers and floating ambient particles.
  - **`GazeController`:** Tracks mouse/pointer coordinates smoothly with easing dampening to create natural conversational eye contact.
  - **`BlinkController`:** Procedural Poisson-distributed blinking with realistic quick close (80ms) and natural ease-out opening (160ms).

---

## 3. The 7 Animation States Specification

| State ID | State Name | Color Theme | Visual Behaviors & Shader Dynamics | Trigger Condition |
|---|---|---|---|---|
| **0** | `IDLE` | Electric Cyan (`#00D9FF`) + Deep Blue (`#168BFF`) | Soft pulsing eye glow, slow harmonic breathing oscillation (0.2 Hz), natural eye blinking, gentle floating orbital particles. | System idle, waiting for input. |
| **1** | `LISTENING` | Bright Cyan-White (`#E0F7FF`) | Eyes dilate and brighten; external audio-reactive orbital ring expands; subtle listening audio waveform activates. | User clicks microphone or speaks. |
| **2** | `THINKING` | Cyber Purple (`#795CFF`) + Cyan (`#00D9FF`) | Concentric orbital rings accelerate rotation; particle field spirals inward; focused eye gaze; holographic scanlines intensify. | LLM is generating tokens. |
| **3** | `SPEAKING` | Electric Cyan (`#00D9FF`) | Dynamic mouth and jaw vertex displacement driven by live Web Audio FFT analysis; responsive waveform visualizer; natural eye movement. | TTS MP3 audio is playing. |
| **4** | `EXECUTING` | Amber/Gold (`#FFB547`) + Cyan | Telemetry HUD overlays display active tool (`terminal_run`, `file_edit`, etc.); rotating azimuth indicators; progress bar animation. | Agent tool execution in progress. |
| **5** | `SUCCESS` | Emerald Green (`#00E5A0`) | Radiant emerald flash and expansion pulse; eyes brighten; holographic confirmation ring; fades smoothly to IDLE. | Task or command completes successfully. |
| **6** | `ERROR` | Warning Red (`#FF4545`) + Amber | Glitch shader effect, warning scanlines, amber-red warning hue; fades smoothly back to IDLE. | Exception or tool failure. |

---

## 4. Audio-Reactive Lip-Sync Engine (`app/ui/web/audio.js`)

1. **Audio Routing:**
   ```
   [WebSocket Base64 MP3] ──> [AudioContext.decodeAudioData] ──> [AudioBufferSourceNode]
                                                                        │
                                      ┌─────────────────────────────────┴───────────────────────────────┐
                                      ▼                                                                 ▼
                              [AnalyserNode]                                                    [ctx.destination]
                        (fftSize=256, 128 bins)                                                   (Speakers)
                                      │
                                      ▼
                        [Frequency Band Extraction]
                        - Bass: bins 1..8 (40-300 Hz)   --> Jaw Y-aperture
                        - Mid:  bins 9..35 (300-2 kHz)  --> Mouth width & aura
                        - Treble: bins 36..70 (2-5 kHz) --> Eye twinkle
   ```
2. **Smooth Interpolation:**
   - `jawHeight = lerp(jawHeight, targetHeight, 0.35)` to ensure organic, fluid mouth movements that match natural vocal phonetics without visual tearing.

---

## 5. Bidirectional Event Protocol

### 5.1 Backend to Frontend Events
- `{"type": "roxi:state", "state": "thinking" | "speaking" | "idle" | ...}`
- `{"type": "roxi:system_stats", "cpu": 12.5, "ram_used": 10.8, "ram_total": 15.6, "gpu_util": 15, "vram_used": 1420, "vram_total": 4096}`
- `{"type": "roxi:token", "text": "chunk"}`
- `{"type": "roxi:audio", "audio_base64": "...", "format": "mp3"}`
- `{"type": "roxi:response", "text": "Full answer", "model": "qwen2.5:1.5b", "provider": "ollama"}`
- `{"type": "roxi:tool_event", "tool": "file_write", "status": "running" | "done"}`

### 5.2 Frontend to Backend Events
- `{"type": "chat:message", "text": "user message"}`
- `{"type": "chat:voice", "audio_base64": "...", "format": "webm" | "wav"}`
- `{"type": "command:interrupt"}`
- `{"type": "request:telemetry"}`

---

## 6. Desktop UI Design Specifications

1. **Color Palette:**
   - Background Canvas: `#050608` (Obsidian Void)
   - Panel Surfaces: `rgba(16, 19, 24, 0.82)` with backdrop blur `12px` and 1px border `rgba(0, 217, 255, 0.18)`
   - Primary Accent: `#00D9FF` (Electric Cyan)
   - Secondary Accent: `#168BFF` (Deep Cyber Blue)
   - Text Primary: `#F5F7FA` (Crisp Titanium White)
   - Text Muted: `#7A889B` (Subtle Slate)
2. **Typography:**
   - Font family: `"JetBrains Mono", "SF Pro Display", "Segoe UI", monospace, sans-serif`
   - Numeric & Telemetry: Monospace tracking for aligned real-time stats.
3. **Layout Sections:**
   - **Header:** System status indicator, ROXI logo with breathing cyan bloom, live model badge, live CPU/GPU/VRAM telemetry chips, real-time clock.
   - **Center Viewport:** Seamless 3D WebGL Canvas containing the holographic face, audio visualizer bars, and status indicator badge.
   - **Collapsible Left Drawer:** Conversations, Recent Tasks, Long-term Memories, Active Reminders.
   - **Collapsible Right Drawer:** Model Routing panel, Specialist Agents status, Tool execution audit log.
   - **Footer:** Floating glass command bar with audio waveform visualizer, text input field, microphone button, voice audio toggle, and send button.
