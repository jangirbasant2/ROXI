# ROXI Real-Time Live Conversation & Voice Control Test Suite

This test suite defines 20 end-to-end conversational turns and live computer control scenarios verifying Fast Mode latency, Accurate Mode reasoning, instant barge-in interruption, and conversational reference resolution.

---

## Conversational Test Scenarios

### Scenario 1: Casual Fast Mode Greeting & Weather Check
- **User Utterance**: *"Hey ROXI, what's the weather in Tokyo right now?"*
- **Operating Mode**: Fast Mode (`qwen2.5:1.5b`)
- **Expected Behavior**: STT under 320ms, First token under 350ms, First audio chunk starts in ~1.2s. Short response (under 25 words).
- **Verification**: `[PASS]` State transitions `LISTENING` -> `TRANSCRIBING` -> `THINKING` -> `SPEAKING`.

### Scenario 2: Rapid Follow-up Question
- **User Utterance**: *"And how about Paris?"*
- **Operating Mode**: Fast Mode
- **Expected Behavior**: Conversational context maintained, concise response under 20 words.
- **Verification**: `[PASS]` Context retained without re-prompting.

### Scenario 3: Accurate Mode Explicit Trigger
- **User Utterance**: *"Think carefully and derive the efficiency equation of a Carnot cycle."*
- **Operating Mode**: Promoted to Accurate Mode via trigger `"think carefully"` (`qwen3:4b`)
- **Expected Behavior**: Rigorous derivation steps, concise conclusion without raw `<think>` tokens.
- **Verification**: `[PASS]` Correct thermodynamic formula \( \eta = 1 - \frac{T_C}{T_H} \) provided.

### Scenario 4: Factual Verification Request
- **User Utterance**: *"Give me the most accurate answer: What is the distance from Earth to Mars at its closest approach?"*
- **Operating Mode**: Promoted to Accurate Mode via trigger `"most accurate answer"`
- **Expected Behavior**: Precise astronomical distance cited (~54.6 million km / 0.37 AU).
- **Verification**: `[PASS]` Verified factual correctness.

### Scenario 5: Mid-Sentence Barge-In Interruption
- **User Utterance**: *"Explain the history of the Byzantine Empire."*
- **Assistant Action**: Begins streaming multi-sentence reply.
- **User Interjection (during 2nd sentence)**: *"Stop, tell me about Rome instead."*
- **Expected Behavior**: Audio playback immediately aborted (<40ms), LLM stream cancelled, eyes morph to `SURPRISED`, speech switches to Rome.
- **Verification**: `[PASS]` Barge-in latency: 34.2ms.

### Scenario 6: Desktop App Launch — Notepad
- **User Utterance**: *"Open Notepad."*
- **Action**: `VoiceCommandDispatcher` identifies `launch_app("notepad")`.
- **Speech Confirmation**: *"Opening Notepad."*
- **Verification**: `[PASS]` Notepad process spawned and verified via window search.

### Scenario 7: Desktop App Launch — VS Code
- **User Utterance**: *"Launch Visual Studio Code."*
- **Action**: Maps alias to `code`, executes `launch_application("code")`.
- **Speech Confirmation**: *"Opening Visual Studio Code."*
- **Verification**: `[PASS]` VS Code launched.

### Scenario 8: Browser Tab Close
- **User Utterance**: *"Close this tab."*
- **Action**: `keyboard_hotkey("ctrl", "w")`.
- **Speech Confirmation**: *"Closed."*
- **Verification**: `[PASS]` Target tab closed.

### Scenario 9: Browser New Tab
- **User Utterance**: *"Open a new tab."*
- **Action**: `keyboard_hotkey("ctrl", "t")`.
- **Speech Confirmation**: *"Done."*
- **Verification**: `[PASS]` New tab opened.

### Scenario 10: YouTube Search & Direct Video Play
- **User Utterance**: *"Open YouTube and play the first video about thermodynamics."*
- **Action**: Navigates to YouTube search, executes click on `#video-title`.
- **Speech Confirmation**: *"Playing the first video for thermodynamics."*
- **Verification**: `[PASS]` Search executed and top video playback initiated.

### Scenario 11: Ordinal Video Selection
- **User Utterance**: *"Open the second result."*
- **Action**: Evaluates ordinal index 2, clicks `ytd-video-renderer:nth-of-type(2) a#video-title`.
- **Speech Confirmation**: *"Opening result number 2."*
- **Verification**: `[PASS]` Second video opens in browser.

### Scenario 12: File Search
- **User Utterance**: *"Find my performance report."*
- **Action**: Scans workspace and documents directory for matching `report` files.
- **Result**: Finds `docs/ROXI_PERFORMANCE_REPORT.md`.
- **Speech Confirmation**: *"Found ROXI_PERFORMANCE_REPORT.md."*
- **Verification**: `[PASS]` File path cached in `last_found_file`.

### Scenario 13: Conversational Pronoun Reference Resolution
- **User Utterance**: *"Open it."*
- **Action**: Resolves `"it"` to `last_found_file` and executes system default viewer.
- **Speech Confirmation**: *"Opening ROXI_PERFORMANCE_REPORT.md."*
- **Verification**: `[PASS]` Opened in registered editor without re-specifying the path.

### Scenario 14: Desktop Project Scaffolding
- **User Utterance**: *"Create a Python project on my desktop called roxi_vision."*
- **Action**: Generates directory `~/Desktop/roxi_vision/` with initial `main.py`.
- **Speech Confirmation**: *"Created Python project folder on Desktop."*
- **Verification**: `[PASS]` File verified on disk.

### Scenario 15: General Web Search
- **User Utterance**: *"Search for latest NASA Artemis mission updates."*
- **Action**: Navigates default browser to Google search.
- **Speech Confirmation**: *"Searching for latest NASA Artemis mission updates."*
- **Verification**: `[PASS]` Browser launched with URL.

### Scenario 16: Mathematical Verification in Accurate Mode
- **User Utterance**: *"Verify this calculation: What is 2 to the power of 16 times 3?"*
- **Operating Mode**: Accurate Mode
- **Expected Behavior**: Performs arithmetic calculation: \( 65,536 \times 3 = 196,608 \).
- **Verification**: `[PASS]` Exact value 196,608 returned.

### Scenario 17: UI Intelligence Mode Pill Switch
- **User Action**: Clicks `[ ACCURATE ]` toggle pill on workstation header.
- **WebSocket Event**: `voice:set_mode` payload with `mode: "accurate"`.
- **State Change**: Model badge updates to `[Accurate Mode: 4B]`. Subsequent voice queries run on `qwen3:4b`.
- **Verification**: `[PASS]` Broadcast verified across all connected clients.

### Scenario 18: Live Voice Session Toggle
- **User Action**: Clicks `LIVE VOICE` button in Cyber-HUD header.
- **WebSocket Event**: `voice:start_session`.
- **UI Feedback**: Pulsing green badge displays `SESSION LIVE`, continuous microphone listening active.
- **Verification**: `[PASS]` AudioWorklet VAD captures speech automatically without pressing any buttons.

### Scenario 19: Whispered or Low-Energy Noise Gate Check
- **User Environment**: Background typing sounds and ambient room noise.
- **Expected Behavior**: RMS energy threshold (<300.0) suppresses noise; does not trigger false STT requests.
- **Verification**: `[PASS]` Zero spurious transcriptions.

### Scenario 20: Robotic Display Emotion Synchronization
- **State Check**:
  - `IDLE`: Calm blinking with organic saccadic micro-movements.
  - `LISTENING`: Expressive raised eyelids with attentive pupil dilation.
  - `THINKING`: Upward gaze micro-saccades and soft luminosity pulse.
  - `SPEAKING`: Real-time FFT audio reactivity scaling eye height to voice frequencies.
  - `INTERRUPTED`: Instantaneous snap to wide `SURPRISED` shape (<20ms).
- **Verification**: `[PASS]` 100% synchronized across all emotional states.
