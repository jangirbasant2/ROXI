"""Image history + session context — "it" / "version 2" resolution.

Per chat: ordered entries {ts, prompt, intent, inputs[], outputs[], provider}.
last_image(chat) = latest output (generated OR uploaded ref) — what "it" means.
Temporary like sessions: cleared with /clear. No cross-user leakage (per-chat).
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from app.core.config import PROJECT_ROOT
from app.core.logger import get_logger

log = get_logger("visual.history")

STORE = PROJECT_ROOT / "data" / "visual_history.json"


def _load() -> dict:
    try:
        return json.loads(STORE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save(data: dict) -> None:
    STORE.parent.mkdir(parents=True, exist_ok=True)
    STORE.write_text(json.dumps(data, indent=2))


def add(chat_id: str | int, prompt: str, intent: str, inputs: list[str],
        outputs: list[str], provider: str) -> dict:
    data = _load()
    entry = {"ts": int(time.time()), "prompt": prompt[:300], "intent": intent,
             "inputs": [str(p) for p in inputs][-3:], "outputs": [str(p) for p in outputs],
             "provider": provider}
    data.setdefault(str(chat_id), []).append(entry)
    data[str(chat_id)] = data[str(chat_id)][-20:]  # cap per chat
    _save(data)
    return entry


def last_image(chat_id: str | int) -> str | None:
    data = _load()
    for e in reversed(data.get(str(chat_id), [])):
        if e.get("outputs"):
            return e["outputs"][-1]
    # fall back to uploaded reference
    ref = PROJECT_ROOT / "data" / "sessions" / str(chat_id) / "ref_last.jpg"
    return str(ref) if ref.is_file() else None


def entries(chat_id: str | int, n: int = 5) -> list[dict]:
    return _load().get(str(chat_id), [])[-n:]


def clear(chat_id: str | int) -> None:
    data = _load()
    data.pop(str(chat_id), None)
    _save(data)
