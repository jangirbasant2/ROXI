# ROXI — local-first personal AI assistant (Windows)

Modular, permission-gated assistant: chat → supervisor → specialists → tools,
with local Ollama models by default and optional Gemini cloud routing.

## Screenshots

| Floating Overlay (Idle) | Expanded Chat & App Awareness |
| :---: | :---: |
| ![ROXI Floating Face Idle](docs/screenshots/floating-face-idle.png) | ![ROXI Expanded Chat Panel](docs/screenshots/floating-chat-panel.png) |

| Typing Feedback Animation | ROXI Controls & Settings |
| :---: | :---: |
| ![ROXI Typing Keyboard Animation](docs/screenshots/floating-typing-keyboard.png) | ![ROXI Controls Settings](docs/screenshots/roxi-controls-settings.png) |

## Status (honest)

| Phase | Scope | State |
|---|---|---|
| 1 | Local assistant (Ollama, CLI loop, logging) | ✅ working |
| 2 | Tool system (files, terminal, permissions) | ✅ working |
| 3 | Agent system (supervisor + frontend/backend/QA/reviewer) | ✅ working |
| 4 | Browser (Playwright, sandboxed) | 🧪 scaffold — works after `playwright install chromium` |
| 5 | Computer control (screenshot/mouse/keyboard) | 🧪 scaffold — works after `pip install mss Pillow pyautogui` |
| 6 | Gemini cloud routing | 🧪 ready — set `GEMINI_API_KEY` in `.env` |
| 7 | Telegram | ✅ connected — chat + photos + voice notes + links, via Bot API |
| 7 | Study pipeline | ✅ PDFs/DOCX/PPTX sessions → notes/PYQ/PDF, web research, reminders |
| 7 | Visual Engine | ✅ text→image, bg remove/replace, enhance, A4 sheets, diagrams |
| 7 | Phone calls (Twilio voice) | 🧪 ready — needs your free Twilio account (see Phone calls) |
| 7 | Gmail/Calendar/Drive/GitHub | 🔜 stubs report config status; official-API only |
| 8 | Memory + orchestration | ✅ short/long-term memory working |

Nothing is marked complete without a passing test or a live run.

## Requirements

- Windows 10/11, Python 3.11+
- [Ollama](https://ollama.com) running locally (`ollama serve`)
- At least one pulled model, e.g. `ollama pull qwen2.5:3b`

Default model is configured in `.env` (`OLLAMA_MODEL=qwen3:4b`, never hard-coded).
qwen3:4b tested best for Hindi/Hinglish + following instructions on 4 GB VRAM.

## Install

```powershell
cd C:\Users\jangi\OneDrive\Desktop\roxy
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# edit .env -> set OLLAMA_MODEL to one you have (e.g. qwen2.5:3b)
ollama serve   # in a separate terminal (or it may already run as a service)
```

Optional (later phases):

```powershell
pip install playwright mss Pillow pyautogui google-genai
playwright install chromium
```

## Run

```powershell
python main.py
```

Commands inside ROXI: `/help /tools /model /route /memory /remember /forget /clear /delegate /stop /exit`

Examples:

```text
you> list the files in this project
you> read main.py and explain what it does
you> /delegate add a --version flag to the CLI
```

- LEVEL 0/1 tools run directly; LEVEL 2/3 always ask `Approve? (y/N)`.
- Logs go to `logs/roxi.log` (secrets redacted). Tool use, model used, approvals, errors are all logged.

## Conversation mode (ROXI replies on Telegram)

While your laptop is on and Ollama is running, ROXI can hold real
back-and-forth conversations using your **local** model:

```powershell
python main.py --serve telegram   # reply to anyone messaging @YourBot
```

ROXI on Telegram understands four things:
- **Text** — friendly replies with emojis 🙂; deep, organized answers by
  default (short only when you ask: "short me batao")
- **Links** — paste any article/link, ROXI opens it and discusses the content
  (login/JS-only pages like ChatGPT shares are reported honestly if unreadable)
- **Photos** — send any photo, ROXI describes objects, people, text, scene
  (local `moondream` vision model: one-time `ollama pull moondream`)
- **Voice notes** 🎤 — hold the mic button and speak; ROXI transcribes
  (local whisper), thinks, and replies back in **voice (MP3) + text**

First voice use downloads whisper (~145 MB) + Hindi voice (~63 MB) once.
Tune via `.env`: `ROXI_VISION_MODEL`, `ROXI_STT_MODEL`, `ROXI_TTS_VOICE`,
`TELEGRAM_ALLOWED_CHATS`.

## Study mode (Telegram file sessions)

Send PDFs/DOCX/PPTX (they pile into a per-chat session), then say what to do:

```text
[5 PDFs] → "Make Unit 1 notes. Exam tomorrow."
```

- File without instruction → ROXI asks what to do (summarize/notes/PYQ/PDF…).
- Scanned PDFs auto-OCR via local vision (no Tesseract needed).
- PYQ analysis with Priority A/B/C (honest frequency wording).
- "Make PDF" → validated, formatted PDF sent back.
- `⏰ remind me in 10 minutes / at 8 PM / every day at 7 AM` — persisted,
  survives restarts. Commands: `/tasks /cancel /reminders /files /status /models /id /help`.
- Tune via `.env`: `TELEGRAM_ALLOWED_CHATS`.

## Visual Engine (Telegram images)

Natural language — sizes auto-detected (A4, 16:9, 1:1, phone wallpaper…):

```text
Generate an A4 portrait Unit 1 cheat sheet      (text-exact sheets)
Make this cinematic / background blur / white   (photo + caption, or "it")
Remove the background → transparent PNG
Upscale this image                               (local enhance)
Create 3 versions                                (album delivery)
Make version 2 more realistic                    (session context)
```

- Text-heavy sheets/diagrams render **programmatically** (formulas never garbled).
- Background ops keep original pixels — faces safe by design.
- Honest limits: object removal, shirt recolor, face-swap need inpainting AI
  (not available) — ROXI says so + offers what IS possible, never fakes it.
- First bg-removal downloads u2net (~170MB) once. Generations use the free
  cloud tier (labeled as cloud).
- Safety: serve mode only **chats** — incoming messages can never trigger file,
  terminal, or other tool actions. Running `--serve` is your standing approval
  for auto-sends; the interactive CLI still asks before every send.

## Phone calls ("call me when done")

ROXI can dial your real phone and speak a message, via Twilio voice:

1. Create a **free trial** at twilio.com/try-twilio (no card needed for trial).
2. In the Twilio console: get a **phone number**, and verify YOUR mobile under
   **Phone Numbers → Verified Caller IDs** (trial accounts can only call
   numbers you verify — that's exactly your use case).
3. Copy **Account SID** + **Auth Token** (console dashboard) into `.env`:
   `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER` (your new
   Twilio number), `MY_PHONE_NUMBER` (your mobile, e.g. `+91...`).
4. In ROXI: `check my phone setup` (uses `phone_status` — places NO call), then
   `call me and say test` (asks `Approve?` first unless you set
   `PHONE_AUTO_APPROVE=true`).

Usage — just tell ROXI:

```text
you> compile the monthly report and call me when done
```

ROXI does the task, then calls you and speaks the result summary. Trial calls
prepend a short "trial account" notice and are free; paid numbers/calls cost a
few cents (see twilio.com/pricing).

## Tests

```powershell
pytest -q
```

## Safety model

- L0 read-only · L1 low-risk · L2 consequential (confirm) · L3 high-risk (confirm).
- File tools are confined to `ROXI_WORKSPACE` (+ `ROXI_EXTRA_ALLOWED_DIRS`).
- Destructive terminal patterns are blocked outright.
- No passwords/keys in code or logs; `.env` is git-ignored.
- Integrations use official APIs only — no screen-scraping of Gmail/Telegram/Twilio.

## Project layout

```text
ROXI/
  .opencode/agents/   supervisor + 4 specialist definitions
  app/
    core/         config, logging, autonomous loop (max steps/timeout/cancel)
    security/     permission levels + approval gate
    models/       ollama provider, gemini provider, router
    tools/        registry, files, terminal
    agents/       supervisor, frontend, backend, qa, reviewer
    memory/       short-term window + long-term JSON store
    browser/      Playwright sandbox (Phase 4)
    computer/     screenshots/mouse/keyboard (Phase 5)
    integrations/ gmail/calendar/drive/github stubs, telegram + phone (Twilio) live (Phase 7)
    ui/           terminal chat CLI
  tests/  main.py  requirements.txt  .env.example
```

## What needs YOUR action

1. `ollama serve` running + model pulled (see Install).
2. For cloud routing: `GEMINI_API_KEY` in `.env` (get one at https://aistudio.google.com/app/apikey).
3. For phone calls: free Twilio trial + your verified mobile (see Phone calls above).
4. For Gmail/GitHub: OAuth tokens / PATs (Phase 7 will walk you through each).
