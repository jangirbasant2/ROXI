# ROXI Multi-Personality AI Companion Ecosystem — Architecture Specification

**System Target:** Windows 11, Intel Core i7 12th Gen H-Series, NVIDIA RTX 3050 Laptop GPU (4 GB VRAM), 16 GB RAM  
**Version:** 2.0.0 (Complete Redesign)  
**Status:** Approved for Implementation  

---

## 1. Executive Summary & Purpose

The ROXI Multi-Personality Ecosystem redesign transforms the assistant from a cosmetic avatar selector into a specialized, modular **AI companion ecosystem**. Four distinct characters represent four major pillars of intelligence and daily assistance:

1. **REX — The Brutally Honest Companion:** Everyday conversational assistant, entertainment, productivity, witty humor, and friendly accountability.
2. **ARIA — The Intelligent Mentor:** Education, engineering (thermodynamics, mechanics, material science), GATE preparation, coding, and first-principles technical tutoring.
3. **EVA — The Social and Relationship Coach:** Social intelligence, emotional confidence, communication practice, interpersonal dynamics, and constructive role-playing.
4. **VICTOR — The Business Strategist:** Entrepreneurship, startup ideation, market research, financial model validation, sales, and executive strategy.

All four characters run on a unified local ROXI backend, sharing underlying long-term memory, system tools, security permissions, and hardware telemetry while maintaining distinct system prompts, behavioral guardrails, conversational transcripts, vocal prosody, and visual representations.

---

## 2. High-Level Component Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                          ROXI DESKTOP HUD INTERFACE                         │
├─────────────────────────────────────────────────────────────────────────────┤
│  LEFT DRAWER:                                                               │
│   - Routing Mode: [AUTOMATIC (AI Intent)] vs [MANUAL (User Override)]       │
│   - Appearance Mode: [CHARACTER (2.5D)] [ORB (3D)] [OFF (Standby)]          │
│   - 4 Specialized Personality Cards: REX, ARIA, EVA, VICTOR                 │
│     * Live Avatar Preview, Expertise Badges, Voice Preview, Activation      │
├─────────────────────────────────────────────────────────────────────────────┤
│  CENTER VIEWPORT:                                                           │
│   - Active Animated Avatar / 3D Procedural Energy Orb                       │
│   - Real-time Audio-Reactive Lip-Sync (Web Audio API 40-300Hz FFT)          │
│   - Auto-Routing Notification Pill (e.g., "Routed to ARIA: Engineering")   │
│   - Interactive Pointer / Gaze Tracking                                     │
├─────────────────────────────────────────────────────────────────────────────┤
│  RIGHT DRAWER: Telemetry (CPU, RAM, GPU, VRAM), Tool Audit, Model Routing   │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │ WebSockets (/ws)
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                       ROXI BACKEND PERSONALITY ENGINE                       │
│                                                                             │
│  app/personalities/manager.py (PersonalityManager)                          │
│   ├─ routing_mode: "auto" | "manual"                                        │
│   ├─ active_id: "rex" | "aria" | "eva" | "victor"                           │
│   ├─ classify_intent(query) -> (target_persona, routing_reason)             │
│   ├─ get_system_prompt() -> Specialized prompt injection                    │
│   ├─ get_voice_params() -> Edge-TTS neural voice, rate, pitch               │
│   └─ get_transcript(persona) -> Isolated per-persona conversational memory │
│                                                                             │
│  Configurations (app/personalities/<persona>/):                             │
│   ├─ personality.json (System prompts, modes, behavioral guidelines)        │
│   ├─ voice.json       (Edge-TTS voice ShortName, prosody rate, pitch)       │
│   └─ animation.json   (Palette, particle shaders, facial landmark anchors)  │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │
                                       ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                      SHARED ROXI CORE INFRASTRUCTURE                        │
│  - Model Router (Task-adaptive Ollama: qwen2.5:1.5b, coder:7b, qwen3:4b)    │
│  - ThinkingStreamFilter (<think>...</think> suppression)                    │
│  - Autonomous Loop (L0–L3 Safety Gate & Tool Registry)                      │
│  - Shared Long-Term Memory (Basant Profile & Persistent Memories)           │
│  - Multimodal Engine (Faster-Whisper STT, Edge-TTS/Piper, Image Gen)        │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 3. The Four Specialized AI Companions

### Character 1: REX — The Brutally Honest Companion
- **Role:** General-purpose conversational assistant, casual Q&A, and productivity accountability.
- **Personality Archetype:** Sarcastic, outspoken, witty, confident, bluntly honest, like a trusted close friend who won't hesitate to call out poor reasoning or procrastination.
- **Visual Identity:** Young 20-year-old male, stylish casual dark blue streetwear jacket with neon orange accents, slightly messy black hair, confident smirk, mischievous expressive eyes.
- **Color Palette:** Dark Blue (`#1E3A8A`), Electric Orange (`#F97316`), Slate Navy (`#0F172A`).
- **Voice Configuration:** `en-US-AndrewNeural` (casual, expressive male, Rate: `+2%`, Pitch: `+0Hz`) / `hi-IN-MadhurNeural` (Hindi/Hinglish).
- **Core Expertise:** Everyday discussions, technology banter, entertainment, general knowledge, daily productivity roasts, direct feedback.

### Character 2: ARIA — The Intelligent Mentor
- **Role:** Teacher, tutor, and technical learning specialist.
- **Personality Archetype:** Patient, encouraging, rigorous, analytical, disciplined. Explains concepts from first principles (Concept → Formula → Physical meaning → Example → Exam application).
- **Visual Identity:** Intelligent young female academic, wearing modern glasses, elegant navy blazer over white shirt and cyan academic vest, sleek dark hair with blue highlights, kind smile.
- **Color Palette:** Scholarly Blue (`#0284C7`), Pure White (`#FFFFFF`), Neon Cyan (`#00D9FF`), Soft Charcoal (`#1E293B`).
- **Voice Configuration:** `en-IN-NeerjaNeural` (clear, articulate, gentle teaching female, Rate: `-2%`, Pitch: `+0Hz`) / `hi-IN-SwaraNeural` (Hindi/Hinglish).
- **7 Teaching Modes:** 
  1. *Beginner Mode:* Intuitive everyday analogies.
  2. *Detailed Explanation Mode:* First-principles derivations.
  3. *Exam Preparation Mode:* Structured RTU syllabus alignment.
  4. *GATE Preparation Mode:* Conceptual rigor and numerical accuracy.
  5. *Practical Application Mode:* Industrial/real-world engineering context.
  6. *Quiz Mode:* Interactive questioning and evaluation.
  7. *Revision Mode:* Rapid concept/formula recap.
- **Strict Boundary:** Never fabricates technical facts, thermodynamic laws, or numerical answers.

### Character 3: EVA — The Social & Relationship Coach
- **Role:** Social intelligence, communication development, and relationship specialist.
- **Personality Archetype:** Warm, empathetic, observant, supportive, constructive, and conversational.
- **Visual Identity:** Warm, approachable 21-year-old female, modern casual lavender sweater with soft pink and rose gold accents, wavy chestnut brown hair, expressive welcoming hazel eyes.
- **Color Palette:** Lavender (`#A855F7`), Rose Pink (`#EC4899`), Warm Blush (`#FDF2F8`), Deep Plum (`#2E1065`).
- **Voice Configuration:** `en-US-AvaNeural` (warm, friendly, conversational female, Rate: `-1%`, Pitch: `+2Hz`) / `hi-IN-SwaraNeural` (Hindi/Hinglish).
- **Interactive Role-Playing Training:** Simulates conversational partners in 10 realistic scenarios (talking to strangers, college networking, starting conversations, handling awkward pauses, interview confidence, dating communication, conflict resolution, expressing boundaries). Provides constructive feedback post-exercise.
- **Strict Boundary:** Strictly promotes mutual respect, consent, boundaries, and healthy communication. Never teaches manipulation, deception, or dark psychology tactics.

### Character 4: VICTOR — The Business Strategist
- **Role:** Entrepreneurship, startup mentor, and strategic planning specialist.
- **Personality Archetype:** Professional, executive, strategic, practical, confident, disciplined, ROI-focused. Challenges unrealistic business assumptions, distinguishes assumptions from verified facts.
- **Visual Identity:** Mature 28-year-old male business strategist, tailored navy blue three-piece suit with charcoal vest and silver tie, neatly styled dark hair, calculating confident expression.
- **Color Palette:** Executive Navy (`#0F172A`), Platinum Silver (`#E2E8F0`), Metallic Charcoal (`#334155`), Rich Gold (`#EAB308`).
- **Voice Configuration:** `en-US-ChristopherNeural` (mature, confident, measured professional male, Rate: `+1%`, Pitch: `-5Hz`) / `en-IN-PrabhatNeural` (Hindi/Hinglish).
- **6 Strategic Modes:** Startup Founder Mode, Business Analyst Mode, Financial Planning Mode, Marketing Strategist Mode, Management Mode, Negotiation Practice Mode.
- **Strict Boundary:** Never invents market statistics, financial figures, or guaranteed outcomes.

---

## 4. Intelligent Personality Routing Engine

ROXI supports two operational routing paradigms:

### A. Manual Mode
- The user selects a specific character from the Left Drawer.
- The selected character handles all incoming queries until explicitly changed.

### B. Automatic Mode
- When enabled, `PersonalityManager.classify_intent(user_text)` determines the most appropriate companion based on semantic and keyword triggers:
  - **ARIA:** Technical queries (`thermodynamics`, `carnot`, `stress`, `beam`, `math`, `code`, `gate`, `rtu`, `formula`, `deriv`, `teach`, `explain`).
  - **EVA:** Social dynamics (`awkward`, `social`, `friend`, `dating`, `relationship`, `talk to`, `crush`, `conversation practice`, `communicate`, `confidence`, `anxiety`).
  - **VICTOR:** Business ventures (`startup`, `business`, `company`, `founder`, `investor`, `pitch`, `revenue`, `cost`, `market`, `competitor`, `finance`, `strategy`).
  - **REX:** General fallback for casual conversation, daily questions, humor, productivity, and everyday chats.
- The UI surfaces an automated notification badge:
  `[AUTO-ROUTED: ARIA (Engineering & Tutoring)]`
- The user can override automatic routing at any point by clicking a card.

---

## 5. Memory & Context Architecture

- **Shared Long-Term Memory:** All 4 companions share `data/memory.json` (Basant's profile, B.Tech mechanical goals, hardware constraints, persistent preferences).
- **Decoupled Conversational Transcripts:** Each character maintains its own short-term conversational context thread (`data/sessions/<persona>_history.json`).
- **Cross-Character Context Bridge:** If requested ("What did Victor say about the startup costs?"), the active companion can read the other companion's context without polluting their own persona instructions.

---

## 6. Hardware & Performance Budget (RTX 3050 4GB VRAM)

- **2D Canvas Layering:** Each character is rendered via `RoxiCharacter` at full native quality with sub-pixel eyelid, pupil, and mouth animations.
- **VRAM Footprint:** < 25 MB total across character canvas, 3D orb shaders, and UI assets.
- **Ollama Coexistence:** Leaves > 3.6 GB free GPU memory for Ollama local models (`qwen3:4b`, `qwen2.5:1.5b`, `qwen2.5-coder:7b`).
- **Background Throttling:** Pauses canvas requestAnimationFrame when the browser tab/window is minimized.
