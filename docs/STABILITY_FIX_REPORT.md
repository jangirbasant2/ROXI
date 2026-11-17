# ROXI — Stability Fix Report (P0 Logging & P1 Thinking Stream Filter)

> **Date:** 2026-11-05  
> **Author:** Senior Python Software Engineer & AI Systems Architect  
> **Repository Root:** `c:\Users\jangi\OneDrive\Desktop\roxy`  
> **Scope:** Fix critical P0 logging runaway and P1 streaming reasoning leak; verify zero regressions across all modules.

---

## 1. Problems Identified

1. **[P0] Unbounded Log File Growth (`logs/roxi.log` = 1.47 GB):**
   - The primary application log had grown to over 1,473 MB because `app/core/logger.py` used an unbounded `logging.FileHandler` without rotation or size caps.
   - Every invocation of `get_logger(name)` attached a separate `FileHandler` pointing to the same file, resulting in redundant file handles, lock contention, and excessive I/O overhead.
2. **[P1] Leaked Chain-of-Thought Reasoning in Streaming Responses:**
   - In `app/ai/orchestrator.py`, streaming tokens from Ollama were forwarded directly to the web client via SSE without filtering `<think>...</think>` or leaked reasoning blocks.
   - When running reasoning models (such as Qwen3 with templates that output reasoning before `</think>`), internal monologue leaked to the browser UI and was persisted to SQLite.
   - This caused `tests/test_ai_chat.py::test_leaked_thinking_is_hidden_from_stream_and_storage` to fail.

---

## 2. Root Causes

1. **Logging Root Cause:**
   - `get_logger()` created a new `logging.FileHandler(log_dir / "roxi.log", encoding="utf-8")` each time a logger with a new name was initialized.
   - Standard `FileHandler` does not implement file rotation; logs appended indefinitely across hundreds of test executions and serve-mode runs.
2. **Thinking Leak Root Cause:**
   - While `app/ai/ollama.py` had a non-streaming helper `strip_think()`, `Orchestrator.stream()` in `app/ai/orchestrator.py` only passed tokens through `ToolCallStreamFilter` (which only stripped `[[tool:...]]` blocks).
   - No stream filter was present to handle tags split across chunk boundaries or orphan `</think>` tags emitted by Qwen3 templates.

---

## 3. Files Modified & Created

### Files Modified:
- [`app/core/logger.py`](file:///c:/Users/jangi/OneDrive/Desktop/roxy/app/core/logger.py):
  - Replaced `FileHandler` with thread-safe `RotatingFileHandler` (10 MB cap, 5 backups, UTF-8, delayed file opening).
  - Implemented singleton `_get_shared_handlers()` to eliminate duplicate handlers across modules.
  - Safe attribute access for settings.
- [`app/ai/orchestrator.py`](file:///c:/Users/jangi/OneDrive/Desktop/roxy/app/ai/orchestrator.py):
  - Implemented stateful `ThinkingStreamFilter` handling explicit `<think>`, orphan `</think>`, chunk-split tags, empty blocks, and tail fragments.
  - Updated `stream()` to process tokens through `ThinkingStreamFilter` before passing them to `ToolCallStreamFilter`.
- [`app/ai/ollama.py`](file:///c:/Users/jangi/OneDrive/Desktop/roxy/app/ai/ollama.py):
  - Updated `strip_think()` to delegate to `ThinkingStreamFilter.filter_text()` for unified filtering.
- [`app/models/ollama_provider.py`](file:///c:/Users/jangi/OneDrive/Desktop/roxy/app/models/ollama_provider.py):
  - Applied `strip_think()` to non-streaming responses from Ollama, ensuring CLI and specialist agents receive clean text.
- [`app/integrations/responder.py`](file:///c:/Users/jangi/OneDrive/Desktop/roxy/app/integrations/responder.py):
  - Added `strip_think()` sanitization before delivering Telegram replies.
- [`docs/IMPLEMENTATION_STATUS.md`](file:///c:/Users/jangi/OneDrive/Desktop/roxy/docs/IMPLEMENTATION_STATUS.md):
  - Updated status to reflect 145 passed tests and verified thinking filter.

### Files Created:
- [`tests/test_ai_thinking_filter.py`](file:///c:/Users/jangi/OneDrive/Desktop/roxy/tests/test_ai_thinking_filter.py):
  - 12 comprehensive unit tests covering all required streaming edge cases.
- [`logs/roxi.log.archive_20261104`](file:///c:/Users/jangi/OneDrive/Desktop/roxy/logs/roxi.log.archive_20261104):
  - Safely preserved copy of the original 1.47 GB log file (non-destructive preservation).
- [`docs/STABILITY_FIX_REPORT.md`](file:///c:/Users/jangi/OneDrive/Desktop/roxy/docs/STABILITY_FIX_REPORT.md):
  - This document.

---

## 4. Technical Implementation Details

### 4.1 Log Rotation & Singleton Handler Architecture
In [`app/core/logger.py`](file:///c:/Users/jangi/OneDrive/Desktop/roxy/app/core/logger.py):
- Replaced per-logger handler instantiation with a thread-locked singleton helper `_get_shared_handlers()`.
- Configured `RotatingFileHandler(log_dir / "roxi.log", maxBytes=10*1024*1024, backupCount=5, encoding="utf-8", delay=True)`.
- The `delay=True` flag prevents creating or locking the file until the first actual log emit occurs.
- Redaction filter `RedactingFilter` and timestamp/level formatting are preserved identically.
- Preserved existing 1.47 GB log file by non-destructively renaming it to `logs/roxi.log.archive_20261104`. A fresh `logs/roxi.log` was initialized.

### 4.2 Stateful ThinkingStreamFilter Architecture
In [`app/ai/orchestrator.py`](file:///c:/Users/jangi/OneDrive/Desktop/roxy/app/ai/orchestrator.py):
- Implemented `ThinkingStreamFilter` with states:
  - `in_think` (boolean): `True` when currently parsing inside a `<think>` block. Discards all text and searches for `</think>`.
  - `probe_orphan` (boolean): `True` at the start of a response. Handles Qwen3 chat templates where `<think>` was emitted in the prompt prefix, causing the model completion to start directly with reasoning before `</think>`.
  - Prefix matching: Checks suffixes against longest prefixes of `<think>` and `</think>` (from length 6 down to 1) so tags split across chunk boundaries (e.g. `["<", "th", "ink>"]`) are buffered and never emitted.
  - Post-think whitespace cleanup: Automatically strips leading carriage returns and newlines following `</think>` so answers do not start with awkward blank lines.
- Pipeline in `Orchestrator.stream()`:
  1. Incoming tokens from `stream_chat()` are passed to `think_filter_.feed(token)`.
  2. Cleaned tokens are forwarded to `filter_.feed(clean_token)` (`ToolCallStreamFilter`).
  3. When the model stream completes, `think_filter_.finish()` flushes any valid non-thinking remainder into `filter_.feed()`, followed by `filter_.finish()`.
  4. Final aggregated `turn_text` emitted in `assistant_turn` event is guaranteed free of reasoning, ensuring SQLite message storage receives clean content.

---

## 5. Tests Executed & Results

| Check / Test Target | Command | Result | Duration | Notes |
|---|---|---|---|---|
| **Python Syntax Compilation** | `python -m compileall -q app tests main.py` | **PASS** | 0.4s | 0 syntax errors |
| **Target Failing Test** | `pytest tests/test_ai_chat.py -k test_leaked_thinking_is_hidden_from_stream_and_storage -vv` | **PASS** | 0.23s | Verified reasoning suppression and SQLite clean persistence |
| **Dedicated Thinking Filter Suite** | `pytest tests/test_ai_thinking_filter.py -vv` | **PASS** | 0.08s | All 12 edge-case scenarios passed |
| **All AI Test Suites** | `pytest tests/test_ai_*.py -q` | **PASS** | 8.29s | 67 passed, 1 skipped |
| **Full Regression Test Suite** | `pytest -q` | **PASS** | 79.77s | **145 passed, 1 skipped (0 failed)** |

### Edge-Case Scenarios Verified in `tests/test_ai_thinking_filter.py`:
1. Normal response without thinking tags.
2. Complete `<think>...</think>` block.
3. Thinking tags split across arbitrary token chunks (`["<", "th", "ink>", ... "k>"]`).
4. Multiple reasoning blocks (`<think>r1</think>a1<think>r2</think>a2`).
5. Empty thinking blocks (`<think></think>`).
6. Incomplete opening tag at end of stream (`x < thi`).
7. Incomplete closing tag at end of stream (`<think>... </thi`).
8. Empty stream (`""`).
9. Unicode and multiline responses (Hindi / Devanagari text).
10. Final answer immediately following `</think>`.
11. Orphan closing tag split across tokens (`["Let me think...\n", "</", "think>\n\n", ...]`).
12. Non-streaming `ThinkingStreamFilter.filter_text()` helper.

---

## 6. System-Wide Verification

- **AI Chat & SSE Streaming:** Verified streaming events (`token`, `assistant_turn`, `done`), stop flags, and SQLite conversation persistence.
- **Ollama Integration:** Verified `stream_chat()`, `strip_think()`, and model recommendations.
- **Telegram Bot:** Verified `Responder.reply()` strips reasoning before delivering messages.
- **Safety & Permissions:** Verified `ToolCallStreamFilter` and L0–L3 gates are untouched and active.
- **Logging:** Verified fresh `logs/roxi.log` creation, size cap enforcement, secret redaction, and zero handler duplication.

---

## 7. Remaining Issues & Recommendations

1. **Git Commit:** The working tree contains 32 modified/untracked files. A clean Git commit is recommended to preserve the verified state.
2. **Dual Model Abstractions:** `app/models/ollama_provider.py` and `app/ai/ollama.py` should be consolidated in a future refactoring session.
3. **Optional Service Credentials:** Twilio phone calling and Gemini cloud routing remain dormant until user configures API keys in `.env`.
