# ROXI Real-Time Voice Pipeline & Conversational Architecture

## 1. System Overview

ROXI's real-time voice pipeline provides a continuous, voice-first conversational experience comparable to ChatGPT Voice and Gemini Live. The architecture eliminates manual push-to-record friction through a full-duplex conversational loop featuring:

- **Continuous Voice Activity Detection (VAD)** with WebRTC VAD and energy-gated pre-speech buffering.
- **CUDA-Accelerated Faster-Whisper STT** kept resident in VRAM for sub-350ms transcription.
- **Dual Intelligence Operating Modes**:
  - **Fast Mode (Default)**: Optimized for sub-1.5s voice response latency using compact models (`qwen2.5:1.5b`, `llama3.2:1b`), tight word budgets (10–35 words, 1–2 sentences), and streaming sentence chunking.
  - **Accurate Mode**: Activated by trigger phrases ("think carefully", "verify this", "most accurate answer") or UI toggle, employing deeper reasoning models (`qwen3:4b`, `llama3.2:3b`, `qwen2.5-coder:7b`) with rigorous factual verification.
- **Incremental Streaming Sentence Chunker (`StreamingSentenceChunker`)**: Feeds completed sentence units directly into Edge TTS as tokens stream from the LLM, enabling audible playback to begin before the complete generation finishes.
- **Instant Barge-in Interruption**: Mid-sentence cancellation under 50ms when the user begins speaking during assistant speech.
- **Natural Language Live Computer Control**: Direct execution and conversational reference resolution ("open it", "play the second video", "close this tab") without round-tripping through heavy general-purpose prompts.

---

## 2. Full-Duplex Architecture Diagram

```
                  ┌──────────────────────────────────────────────┐
                  │          Continuous Microphone Stream        │
                  └──────────────────────┬───────────────────────┘
                                         │
                        [30ms 16kHz PCM Audio Frames]
                                         │
                                         ▼
                  ┌──────────────────────────────────────────────┐
                  │    VoiceActivityDetector (WebRTC + Energy)   │
                  │   - Ring buffer captures pre-speech audio    │
                  │   - Silence timeout detects pause / turn-end │
                  └──────────────────────┬───────────────────────┘
                                         │ Speech Onset / Silence End
                                         ▼
  ┌──────────────────────────────────────────────────────────────────────────────┐
  │                           Barge-In Check                                     │
  │   If ROXI is SPEAKING or GENERATING:                                         │
  │     1. Immediate abort signal to browser Web Audio buffer source             │
  │     2. Cancel active asyncio LLM stream task and TTS task (<50ms)            │
  │     3. State -> INTERRUPTED -> LISTENING                                     │
  └──────────────────────────────────────┬───────────────────────────────────────┘
                                         │ Turn-End Audio Chunk
                                         ▼
                  ┌──────────────────────────────────────────────┐
                  │    Faster-Whisper STT (CUDA float16)         │
                  │       Latency: 280ms – 340ms                 │
                  └──────────────────────┬───────────────────────┘
                                         │ Transcribed Text
                                         ▼
                  ┌──────────────────────────────────────────────┐
                  │      VoiceCommandDispatcher Check            │
                  │   Is this a direct computer instruction?     │
                  └──────────────┬───────────────────────────────┘
                                 │
                 ┌───────────────┴───────────────┐
           YES   │                               │  NO
                 ▼                               ▼
  ┌───────────────────────────────┐   ┌───────────────────────────────────┐
  │   Direct Computer Actions     │   │      ModelRouter Mode Check       │
  │   - Launch App (Notepad, etc.)│   │   [ FAST MODE | ACCURATE MODE ]   │
  │   - Tab Controls (Ctrl+T/W)   │   └─────────────────┬─────────────────┘
  │   - YouTube Search & Play     │                     │
  │   - File Search & Open        │                     ▼
  │   - Conversational Reference  │   ┌───────────────────────────────────┐
  │     Resolution ("open it")    │   │    Streaming LLM Generation       │
  └──────────────┬────────────────┘   │   (Fast: 1.5B / Accurate: 4B)     │
                 │ Short Feedback     └─────────────────┬─────────────────┘
                 │ Confirmation                         │ Streamed Tokens
                 └───────────────┬──────────────────────┘
                                 │
                                 ▼
                  ┌──────────────────────────────────────────────┐
                  │          StreamingSentenceChunker            │
                  │  Splits tokens on delimiters (. ! ? \n ।)    │
                  │  Yields early complete sentences for TTS     │
                  └──────────────────────┬───────────────────────┘
                                         │ Sentence String
                                         ▼
                  ┌──────────────────────────────────────────────┐
                  │       Streaming Edge TTS Synthesis           │
                  │  Synthesizes MP3 chunk per sentence in queue │
                  └──────────────────────┬───────────────────────┘
                                         │ MP3 Base64 Chunks
                                         ▼
                  ┌──────────────────────────────────────────────┐
                  │           Browser Web Audio API              │
                  │   - Gapless chunk queue playback             │
                  │   - Real-time FFT driving Robotic Display    │
                  └──────────────────────────────────────────────┘
```

---

## 3. Subsystem Breakdown

### 3.1 Voice Activity Detector (`app/voice/vad.py`)
- Analyzes 30ms 16kHz mono PCM frames (960 bytes per frame).
- Aggressiveness level 2 with RMS energy thresholding (default 300.0) suppresses environmental hum, breathing, and mechanical keyboard clicks.
- Maintains a 300ms pre-speech ring buffer so initial plosive and unvoiced consonants (e.g., "P", "T", "C") are never clipped when speech starts.
- Detects utterance completion via a configurable silence window (500–600ms).

### 3.2 Streaming Sentence Chunker (`app/voice/chunker.py`)
- Processes token-by-token streams from local Ollama or cloud providers.
- Recognizes delimiters (`.`, `!`, `?`, `\n`, `।`) and filters out false sentence splits on abbreviations (`Dr.`, `e.g.`, `approx.`, `vs.`) and decimals (`3.14`).
- Ensures the first audio chunk contains sufficient words (`min_words_first_chunk=3`) to avoid awkward micro-utterances before natural speech flow.
- Flushes remaining buffered tokens on stream completion.

### 3.3 Natural Language Computer Dispatcher (`app/voice/commands.py`)
- Executes desktop, browser, and file actions directly in local subroutines:
  - **Desktop Apps**: Launch Chrome, Notepad, VS Code, Calculator, File Explorer.
  - **Browser Tabs**: Close tab (`Ctrl+W`), open new tab (`Ctrl+T`), navigate URLs.
  - **YouTube Automation**: Direct search, auto-play first video, or click ordinal results ("play the second video").
  - **Conversational Reference Resolution**: Tracks state (`last_found_file`, `last_opened_app`, `last_search_query`) to support conversational pronouns ("open it", "close that").
  - **Desktop Projects**: Creates structured project directories directly on Desktop.

### 3.4 Live Voice Pipeline & Session Manager (`app/voice/pipeline.py`)
- Orchestrates asynchronous state transitions: `IDLE` -> `LISTENING` -> `TRANSCRIBING` -> `THINKING` -> `SPEAKING` -> `EXECUTING` -> `INTERRUPTED`.
- Encapsulates `LatencyBenchmark` capturing:
  - `vad_time_ms`: Time to detect speech onset and pause.
  - `stt_time_ms`: Time spent in Whisper transcription.
  - `first_token_time_ms`: Time to first token from LLM.
  - `first_audio_time_ms`: Wall-clock latency until first playable audio chunk is emitted.
  - `total_response_duration_ms`: Total end-to-end turn time.
  - `interruption_latency_ms`: Time to abort on user barge-in (<50ms).

---

## 4. Frontend Workstation Integration (`app/ui/web/`)

- **Interactive Mode Pill Toggle**: `[ FAST | ACCURATE ]` positioned in the Cyber-HUD top bar.
- **Continuous Live Voice Button**: Hands-free conversation toggle with pulsing status indicator.
- **AudioWorklet / Web Audio VAD**: Detects speech onset locally in the browser to trigger instant client-side audio muting and dispatch `voice:interrupt` to the server before the first word is even uploaded.
- **Gapless Audio Chunk Queue (`enqueueAudioChunk`)**: Decodes and schedules consecutive MP3 audio buffers seamlessly without stutter.
- **Robotic Display Eyes Synchronization**:
  - `LISTENING`: Attentive, slightly raised eyes with soft pupil dilation.
  - `THINKING` / `TRANSCRIBING`: Upward gaze micro-saccades and pulsing pupil geometry.
  - `SPEAKING`: Real-time FFT audio reactivity morphing eye height and luminescence.
  - `INTERRUPTED`: Instant transition to `SURPRISED` (wide open eyes) within 30ms of barge-in.
  - `EXECUTING`: Focused cyan HUD display with narrowed apertures.
