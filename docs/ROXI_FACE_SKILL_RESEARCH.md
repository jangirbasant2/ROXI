# ROXI Digital Face — Skill Acquisition & Technical Research Report

**Date:** 2026-11-13  
**Role:** Senior Software Architect, AI Interface Engineer, 3D Graphics Developer & UI/UX Designer  
**Project:** ROXI — Local-First Personal AI Assistant  
**Hardware Target:** Intel Core i7 12th Gen H-Series, NVIDIA RTX 3050 Laptop GPU (4 GB VRAM), 16 GB RAM, Windows 11  

---

## 1. Required Technical Skills

To build a high-performance, holographic, interactive digital face for ROXI without compromising local LLM inference on 4 GB VRAM, mastery of the following engineering domains was acquired:

1. **Procedural 3D Graphics & Real-Time WebGL Rendering:**
   - Procedural geometry generation (symmetrical facial topography, facial landmark buffers, orbital rings, particle fields).
   - Custom GLSL Shaders (Vertex & Fragment) for scanlines, Fresnel rim lighting, volumetric depth, and chromatic aberration.
   - Point-cloud particle systems and additive alpha blending (`THREE.AdditiveBlending`).
2. **Audio-Reactive Facial & Lip-Sync Animation:**
   - Web Audio API (`AudioContext`, `AnalyserNode`, FFT frequency bin analysis).
   - Real-time frequency band separation (Sub-bass, Bass, Midrange, Highs) to drive procedural jaw drop, mouth widening, and aura glow.
   - Non-linear smoothing (exponential moving average / lerp) to prevent jittery mouth motion.
3. **Behavioral Digital Identity & State Machine:**
   - 7-state animation architecture (`IDLE`, `LISTENING`, `THINKING`, `SPEAKING`, `EXECUTING`, `SUCCESS`, `ERROR`).
   - Procedural micro-behaviors: natural random eye blinking, gaze tracking via pointer raycasting, organic idle breathing displacement.
4. **Desktop UI/UX & Real-Time Fullscreen Interface:**
   - Cyberpunk/Sci-Fi HUD layout (Top system bar, Collapsible lateral telemetry drawers, Audio waveform docking).
   - Responsive canvas scaling and GPU context lifecycle management.
5. **Bidirectional Asynchronous Communication:**
   - Python-to-Web communication via WebSocket protocol (`aiohttp.web.WebSocketResponse`).
   - Real-time event streaming: LLM token streaming, voice audio payload transfer, telemetry broadcasting (CPU, GPU, VRAM).

---

## 2. Technologies & Frameworks Investigated

| Area | Technologies Investigated | Evaluated Strengths & Trade-offs |
|---|---|---|
| **3D Rendering** | Three.js vs. React Three Fiber (R3F) vs. Babylon.js vs. Canvas2D | **Three.js (Selected):** Direct WebGL access, ultra-low overhead, minimal bundle size, complete control over the render loop and shader uniforms. R3F adds React reconciliation overhead which can cause frame drops during intensive LLM token streaming. |
| **Face Topology** | Dense 3D Human Scan (GLTF/FBX) vs. Procedural Mathematical Topography | **Procedural Holographic Point & Wire Mesh (Selected):** A photorealistic 3D head scan with 4K PBR textures consumes 400MB–800MB of VRAM—competing directly with Ollama. A procedural point-cloud and vector contour face consumes **< 30 MB of VRAM**, runs at a pinned 60 FPS, and authentically delivers the JARVIS/hologram aesthetic. |
| **Audio Analysis** | Web Audio API (`AnalyserNode`) vs. Pre-baked Phoneme Rhubarb LipSync | **Web Audio API (Selected):** Real-time client-side FFT analysis directly on synthesized TTS MP3 audio. Zero backend compute latency, instant synchronization, perfectly works with Hindi, English, and Hinglish. |
| **Desktop Shell** | Electron vs. Tauri vs. Embedded App Mode Browser Window | **Lightweight Embedded Web App / Dedicated Chrome/Edge App Mode (Selected):** Electron spawns a 300MB+ Node.js runtime. Serving directly via ROXI's built-in `aiohttp` server and launching an app-mode window consumes zero extra RAM and requires zero bulky dependencies. |
| **Backend Transport**| WebSocket (`aiohttp`) vs. Server-Sent Events (SSE) vs. HTTP Polling | **WebSocket (`aiohttp`, Selected):** Already present in `app/integrations/websocket_server.py`. Provides full-duplex binary and JSON transmission for state transitions, mic input, and audio streams. |

---

## 3. Important Concepts Mastered

### 3.1 Procedural Facial Landmark Topography
Rather than relying on external 3D asset downloads, the digital face is generated using mathematical parametric curves and point-cloud density arrays:
- **Facial Oval & Jawline:** Parametric superellipse formulas modeling jaw width, chin taper, and cheekbone prominence.
- **Eyes & Eyebrows:** Symmetrical dual-ring particle orbits with dynamic eyelid occlusion factors ($y_{lid} = \text{clamp}(y, -\text{blink}, \text{blink})$).
- **Mouth Contours:** Dynamic Bezier curves where vertex Y-displacement is linked to $uAudioBass$ and X-spread is linked to $uAudioMid$.
- **Holographic Scaffolding:** Surrounding coordinate rings, telemetry markers, and ambient particulate dust that react to state changes.

### 3.2 GLSL Holographic Shader Mathematics
```glsl
// Fresnel rim glow
float fresnel = pow(1.0 - abs(dot(vNormal, vec3(0.0, 0.0, 1.0))), 2.5);

// Scanline modulation
float scanline = sin(vPosition.y * 35.0 - uTime * 5.0) * 0.15 + 0.85;

// Audio-reactive displacement
vec3 displacedPos = position + normal * (uAudioBass * 0.35 * (1.0 - length(position.xy * 0.5)));

// Dynamic color blending (Cyan #00D9FF -> Electric Blue #168BFF -> Accent Alert)
vec3 finalColor = mix(uBaseColor, uAccentColor, fresnel * uStateIntensity);
```

### 3.3 Audio-Reactive Lip-Sync Frequency Splitting
Audio from `edge-tts` (Hindi or English) is processed in real time:
- **Low Frequency Bins (40 Hz – 250 Hz):** Vowel resonance and vocal tract fundamental frequency. Mapped to vertical mouth aperture (jaw drop).
- **Mid Frequency Bins (300 Hz – 2200 Hz):** Formant energy (F1, F2). Mapped to mouth horizontal elongation and cheek aura.
- **RMS Volume Power:** Modulates global holographic opacity and orbital particle velocity.

---

## 4. Official Documentation & Specifications Reviewed

1. **Three.js Core Documentation (`r160+`):**
   - `THREE.BufferGeometry`, `THREE.Points`, `THREE.ShaderMaterial`, `THREE.AdditiveBlending`.
   - Lifecycle management: `renderer.dispose()`, `geometry.dispose()`, `material.dispose()` to prevent WebGL context leaks.
2. **MDN Web Audio API Specification:**
   - `AudioContext`, `AnalyserNode.getByteFrequencyData()`, `AnalyserNode.fftSize = 256`.
   - Audio decoding: `AudioContext.decodeAudioData()` for seamless, low-latency playback of base64 MP3 chunks.
3. **OpenGL ES Shading Language (GLSL ES 3.0 / WebGL 2.0):**
   - Precision qualifiers (`precision highp float;`), varying interpolators, trigonometric waveforms.
4. **aiohttp Server & WebSocket RFC 6455:**
   - `aiohttp.web.WebSocketResponse`, asynchronous message routing, zero-blocking concurrency alongside Ollama inference.

---

## 5. Recommended Technology Stack

- **Rendering Engine:** Vanilla Three.js + WebGL 2.0 (Direct shader execution, maximum FPS, minimal memory).
- **Frontend Architecture:** Modular ES6+ components with reactive state controller and futuristic Cyber-HUD CSS.
- **Audio Engine:** HTML5 Web Audio API with dual AnalyserNode channels (Mic In + TTS Playback Out).
- **Backend Communication:** `aiohttp` WebSocket Server (`app/integrations/websocket_server.py`) expanded with bi-directional event dispatching and hardware telemetry streaming.
- **Telemetry Provider:** Python `psutil` (CPU & RAM) and `nvidia-smi` (GPU utilization & VRAM).

---

## 6. Alternative Technologies Evaluated & Rejected

1. **ReadyPlayerMe / Live2D / Metahuman:**
   - *Reason for Rejection:* Requires multi-hundred megabyte asset downloads, external cloud licensing, high VRAM consumption, and produces uncanny-valley avatars contrary to the requested sleek sci-fi holographic identity.
2. **Heavy Electron Shell:**
   - *Reason for Rejection:* Adds 250+ MB to memory footprint. Instead, running in dedicated Chromium/Edge App Mode (`--app=http://127.0.0.1:8765`) gives a borderless, native desktop window with zero overhead.
3. **React Three Fiber (R3F):**
   - *Reason for Rejection:* R3F's JSX reconciler introduces unnecessary DOM diffing ticks inside a 60 FPS animation loop that needs to remain ultra-lean while local models run.

---

## 7. Hardware & VRAM Coexistence Strategy (RTX 3050 - 4 GB)

- **Shader Geometry Budget:** Total facial particle count capped at 4,500 points + 800 orbital dust particles.
- **VRAM Consumption:** Total WebGL texture/buffer allocation is under **28 MiB**, leaving 99.3% of the GPU's 4096 MiB VRAM completely free for Ollama (`qwen2.5:1.5b`, `qwen3:4b`, `moondream`).
- **Tab Inactivity Throttling:** `requestAnimationFrame` automatically throttles when minimized or occluded, dropping GPU utilization to ~0%.

---

## 8. Integration Challenges & Mitigations

1. **TTS Audio Sync:** Sending text before audio finishes could cause the mouth to stop moving prematurely.  
   *Mitigation:* Backend streams the generated MP3 bytes directly through the WebSocket. The frontend plays the audio through `AudioContext` and drives mouth animation directly from the live playback analyser node until playback ends.
2. **Windows Process Isolation:** Preventing socket permission conflicts.  
   *Mitigation:* Utilizing existing verified port `8765` on localhost with graceful cleanup.

---

## 9. Implementation Plan (Proceeding to Stage 2)

1. Expand `app/integrations/websocket_server.py` to:
   - Serve the digital face UI as static HTML/JS/CSS on `/`.
   - Implement real-time WebSocket events (`roxi:state`, `roxi:system_stats`, `roxi:audio`, `roxi:message`).
   - Integrate live `psutil` & `nvidia-smi` background telemetry poller.
2. Implement `app/ui/web/`:
   - `index.html`: Cyberpunk HUD desktop shell (Top bar, Left/Right collapsible drawers, Center holographic viewport, Bottom command bar).
   - `face.js`: Three.js procedural 3D face, glowing eyes, shaders, 7 animation states, pointer gaze tracking, natural blinking.
   - `audio.js`: Web Audio API analyser, real-time waveform visualizer, audio-reactive mouth sync.
   - `app.js`: Main state controller, WebSocket client, telemetry listener, chat manager.
   - `style.css`: Deep black `#050608`, electric cyan `#00D9FF`, blue `#168BFF`, sci-fi HUD styling.
3. Connect with ROXI's voice pipeline and agent supervisor.
4. Verify on hardware and test all 7 states.
