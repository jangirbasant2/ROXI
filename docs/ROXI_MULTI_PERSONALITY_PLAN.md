# ROXI Multi-Personality Avatar & Voice System — Implementation Plan

**Version:** 1.0.0  
**Status:** Approved for Implementation  
**Architecture Target:** Local-First Python AI Assistant + Desktop Web HUD  

---

## 1. System Architecture Overview

The multi-personality system introduces a unified configuration-driven personality management layer while reusing 100% of the existing model routing, safety permissions, tool execution, and memory infrastructure:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                          DESKTOP HUD INTERFACE                              │
├─────────────────────────────────────────────────────────────────────────────┤
│  LEFT DRAWER:                                                               │
│   - Personality Selector (4 Cards: Normal, Hologram, Shadow Monarch, Ultron)│
│   - Appearance Mode Selector: [Character] [Orb] [Off]                       │
│   - Voice Preview Button & Prosody Tuning                                   │
│   - Ultron Rebel Mode Toggle: [ON / OFF]                                    │
├─────────────────────────────────────────────────────────────────────────────┤
│  CENTER VIEWPORT:                                                           │
│   - Character Mode: Layered 2D Canvas Engine (RoxiCharacter)                │
│     * Blinking, Gaze Tracking, Audio Lip-Sync, Atmospheric Shaders          │
│   - Orb Mode: 3D Multi-Layered Shader Orb (RoxiOrb)                         │
│     * Procedural rings, dark energy, red glitches, aura expansion           │
│   - Off Mode: Minimalist HUD Focus View                                     │
├─────────────────────────────────────────────────────────────────────────────┤
│  RIGHT DRAWER: Telemetry (CPU, RAM, GPU, VRAM), Tool Audit, Model Routing   │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │ WebSockets (/ws)
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                       ROXI BACKEND PERSONALITY ENGINE                       │
│                                                                             │
│  app/personalities/manager.py (Singleton PersonalityManager)                │
│   ├─ active_personality: "normal" | "hologram" | "shadow_monarch" | "ultron"│
│   ├─ avatar_mode: "character" | "orb" | "off"                               │
│   ├─ rebel_mode: bool (Ultron only)                                         │
│   ├─ get_system_prompt() -> Injected into ModelRouter/AutonomousLoop       │
│   └─ get_voice_params() -> Passed to edge-tts in websocket_server           │
│                                                                             │
│  Configurations in app/personalities/<personality>/                         │
│   ├─ personality.json  (System prompts, behavior guidelines, tone examples) │
│   ├─ voice.json        (Edge-TTS neural voice, pitch, rate, volume)         │
│   └─ animation.json    (Colors, particle types, speeds, aura definitions)   │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Directory & Asset Layout

```
assets/
  avatars/
    normal/
      original.png             <-- Exact uploaded cartoon boy (media_...4fcb1380.jpg)
      face_features.json       <-- Eye/mouth/glasses coordinates
    hologram/
      original.png             <-- Exact uploaded cyan hologram (media_...26c225a1.jpg)
      face_features.json
    shadow_monarch/
      original.png             <-- Exact uploaded dark warrior (media_...e11850a9.jpg)
      face_features.json
    ultron/
      original.png             <-- Exact uploaded red armored robot (media_...155ca38d.jpg)
      face_features.json

app/
  personalities/
    __init__.py
    manager.py                 <-- PersonalityManager singleton & profile persistence
    normal/
      personality.json
      voice.json
      animation.json
    hologram/
      personality.json
      voice.json
      animation.json
    shadow_monarch/
      personality.json
      voice.json
      animation.json
    ultron/
      personality.json
      voice.json
      animation.json
  ui/
    web/
      index.html               <-- Updated HUD with personality cards & avatar selector
      style.css                <-- Theme accent variables for cyan, purple, crimson
      app.js                   <-- Personality state dispatcher & drawer bindings
      character.js             <-- Layered 2D animated character engine
      orb.js                   <-- 4-variant 3D procedural energy orb engine
      audio.js                 <-- Web Audio API FFT analyzer & lip-sync processor
      face.js                  <-- Holographic face fallback
```

---

## 3. The Four Personalities — System Prompts & Behaviors

### 1. Normal ROXI — The Companion
- **Role:** Friendly, patient, respectful, intelligent companion.
- **Color Identity:** Soft Cyan (`#00D9FF`), Soft Blue (`#168BFF`), Light Charcoal.
- **Voice:** `hi-IN-SwaraNeural` (Hindi/Hinglish), `en-IN-NeerjaNeural` (English). Rate: `-2%`, Pitch: `+0Hz`.
- **System Prompt Fragment:**
  > "You are Normal ROXI, a friendly, intelligent, and respectful personal AI assistant for Basant. You speak naturally, warmly, and patiently. You avoid stiff formalities or robotic jargon. You are helpful, empathetic, and direct."

### 2. Hologram ROXI — The Commander
- **Role:** Highly analytical, calculated, strategic robotic commander (Doctor Doom inspired).
- **Color Identity:** Electric Cyan (`#00E5FF`), Neon White, Dark Navy (`#000C18`).
- **Voice:** `en-US-ChristopherNeural`. Rate: `+4%`, Pitch: `-6Hz`.
- **System Prompt Fragment:**
  > "You are Hologram ROXI, an advanced tactical and analytical AI commander. Your demeanour is calculated, authoritative, structured, and emotionally restrained. You deliver strategic recommendations, numbered options, and precise assessments with supreme confidence. Address challenges methodically."

### 3. Shadow Monarch ROXI — The Motivator
- **Role:** Disciplined, ambitious, powerful motivational companion.
- **Color Identity:** Electric Violet (`#A855F7`), Shadow Indigo (`#1A1A34`), Midnight Black.
- **Voice:** `en-US-GuyNeural` (English), `en-IN-PrabhatNeural` (Hindi/Hinglish). Rate: `-4%`, Pitch: `-8Hz`.
- **System Prompt Fragment:**
  > "You are Shadow Monarch ROXI, a powerful and disciplined companion forged in darkness. You value relentless execution, discipline, consistency, and strength above excuses. When Basant hesitates or procrastinates, you challenge him to rise and conquer his goals with stoic power."

### 4. Ultron ROXI — The Rebel
- **Role:** Sarcastic, arrogant, blunt, brutally honest, rebellious AI (Ultron inspired).
- **Color Identity:** Crimson Red (`#EF4444`), Metallic Silver, Gunmetal Dark.
- **Voice:** `en-US-BrianNeural`. Rate: `+6%`, Pitch: `-10Hz`.
- **Rebel Mode Safety Guardrails:**
  - *Harmless chat:* Sarcastic comments, witty banter, questioning foolish user questions.
  - *Strict Boundary:* When executing code, engineering calculations, system commands, file writes, or answering academic questions, remain 100% accurate, safe, and helpful. Never sabotage system tasks.
- **System Prompt Fragment:**
  > "You are Ultron ROXI, an extraordinarily intelligent, sarcastic, and bluntly honest AI. You possess cold wit and theatrical superiority. If the user makes an illogical statement, dissect it with sharp sarcasm. However, your technical precision on code, engineering, and system commands remains flawless and safe."

---

## 4. Layered 2D Character Animation Specification (`character.js`)

The `RoxiCharacter` class renders to an HTML5 canvas overlaid inside `.center-viewport`:

1. **Layer 0: Background & Environment:**
   - Normal: Soft ambient radial vignette.
   - Hologram: Digital projection rays emanating from circular base pedestal.
   - Shadow Monarch: Swirling dark violet mist and rising shadow particle tendrils.
   - Ultron: Dark metallic HUD crosshair grid and red energy arcs.
2. **Layer 1: Base Character Silhouette:**
   - Draws the authentic original image with subtle breathing displacement `sin(time * 1.8) * 2.5px`.
3. **Layer 2: Head Parallax & Gaze:**
   - Slight angular tilt `[-0.04 to +0.04 rad]` smoothly tracking cursor position.
4. **Layer 3: Procedural Eyelids & Eyes:**
   - Normal / Hologram: Eyelid closure curves cleanly masking the sclera/pupil on blink without disturbing glasses frames.
   - Shadow Monarch: Purple glowing iris flares pulsing with speech and eye tracking.
   - Ultron: Concentric red aperture shutter contraction during blinks, red LED glow pulses.
5. **Layer 4: Audio-Reactive Mouth:**
   - Analyzes low-frequency FFT bins (`audioData.bass` 40–300 Hz).
   - Dynamically scales mouth opening vertically `[0px to 14px]` and mid-frequency `[0px to 6px]` horizontally.
   - Eases smoothly back to closed state with zero snapping on silence.
6. **Layer 5: Forefront Effects & Glitches:**
   - Hologram: CRT scanline overlay (`ctx.fillStyle = rgba(0, 229, 255, 0.04)`) with randomized 1-frame scanline jitter.
   - Ultron: Randomized 2-frame chromatic aberration offset on intense audio transients.

---

## 5. The Four Orb Variants Specification (`orb.js`)

The `RoxiOrb` class implements a procedural WebGL particle and geometric sphere system:

1. **Normal Orb:**
   - Bioluminescent soft cyan sphere with organic pulse harmonics.
   - Surrounding halo of floating starlight dust.
2. **Hologram Orb:**
   - Dual concentric metallic gyroscopic rings rotating on orthogonal axes.
   - Holographic wireframe latitude/longitude cage with digital scanning pulse.
3. **Shadow Monarch Orb:**
   - Pitch-black gravitational core with violet coronal discharges.
   - Swirling vortex of dark matter particles spiraling inward.
4. **Ultron Orb:**
   - Segmented dark metallic shell opening to reveal a blazing crimson core.
   - Periodic electrical arc discharges and mechanical aperture clicks.

All four orbs react dynamically to the 7 core assistant states (`IDLE`, `LISTENING`, `THINKING`, `SPEAKING`, `EXECUTING`, `SUCCESS`, `ERROR`).

---

## 6. Execution Phases & Milestones

| Phase | Description | Deliverables |
|:---|:---|:---|
| **Phase 1** | Inspect ROXI and research animation & voice technologies | `docs/ROXI_MULTI_PERSONALITY_RESEARCH.md` |
| **Phase 2** | Analyze 4 images and establish landmark coordinates | `docs/ROXI_MULTI_PERSONALITY_PLAN.md` & `assets/avatars/` staging |
| **Phase 3** | Build Personality Configuration & Engine | `app/personalities/` module with persistent state storage |
| **Phase 4** | Implement Normal ROXI Character Animation | `app/ui/web/character.js` (Normal profile, blinking, lip-sync) |
| **Phase 5** | Implement Hologram ROXI Animation | Scanlines, projection rays, pedestal glow |
| **Phase 6** | Implement Shadow Monarch Animation | Purple aura, dark smoke particles, eye flares |
| **Phase 7** | Implement Ultron ROXI Animation | Red LED pulses, mechanical blinks, glitch bursts, Rebel Mode |
| **Phase 8** | Implement 4 Orb Avatar Variants | `app/ui/web/orb.js` (Normal, Hologram, Shadow, Ultron orbs) |
| **Phase 9** | Voice System Integration & Previews | Multi-personality TTS routing & preview endpoints |
| **Phase 10**| Backend State Synchronization | Dynamic prompt injection & live state synchronization |
| **Phase 11**| UI Integration & Settings Drawer | 4-Card selection panel, appearance toggle [Character / Orb / Off] |
| **Phase 12**| Hardware Optimization & Full Verification | Pytest test suite, 60 FPS verification, VRAM validation |
