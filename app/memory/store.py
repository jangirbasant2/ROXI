"""Short-term (in-memory rolling window) + long-term (JSON file, explicit only).

Rules:
- Never store secrets (API keys, passwords, tokens) — values matching
  secret patterns are refused.
- Long-term writes should be user-approved; the CLI asks before `memory_remember`
  persists anything sensitive.
- Inspect/delete supported: memory_list / memory_forget / memory_clear.
"""
from __future__ import annotations

import json
import re
import time
from collections import deque
from pathlib import Path
from typing import Any

from app.core.config import PROJECT_ROOT
from app.core.logger import get_logger

log = get_logger("memory")

_SECRET_RE = re.compile(r"(?i)(api[_-]?key|password|secret|bearer|token\s*[:=]|xox[bpas]-|AIza)")

MEMORY_FILE = PROJECT_ROOT / "data" / "memory.json"


class ShortTermMemory:
    def __init__(self, max_messages: int = 40):
        self._buf: deque[dict[str, str]] = deque(maxlen=max_messages)

    def add(self, role: str, content: str) -> None:
        self._buf.append({"role": role, "content": content})

    def messages(self) -> list[dict[str, str]]:
        return list(self._buf)

    def clear(self) -> None:
        self._buf.clear()


class LongTermMemory:
    def __init__(self, path: Path = MEMORY_FILE):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.path.write_text("[]", encoding="utf-8")
        self._items: list[dict[str, Any]] = self._load()

    def _load(self) -> list[dict[str, Any]]:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            return []

    def _save(self) -> None:
        self.path.write_text(json.dumps(self._items, indent=2, ensure_ascii=False), encoding="utf-8")

    def remember(self, text: str, kind: str = "note") -> str:
        if _SECRET_RE.search(text):
            log.warning("Refused to store secret-like memory")
            return "REFUSED: that looks like a secret/credential — I will not store it."
        item = {"id": len(self._items) + 1, "kind": kind, "text": text.strip()[:2000], "ts": int(time.time())}
        self._items.append(item)
        self._save()
        log.info("Memory stored id=%d kind=%s", item["id"], kind)
        return f"OK: remembered (id {item['id']})."

    def list(self) -> str:
        if not self._items:
            return "(no long-term memories)"
        return "\n".join(f"[{m['id']}] ({m.get('kind','note')}) {m['text'][:200]}" for m in self._items)

    def search(self, query: str) -> str:
        q = query.lower()
        hits = [m for m in self._items if q in m["text"].lower() or q in str(m.get("kind", "")).lower()]
        if not hits:
            return "(no matches)"
        return "\n".join(f"[{m['id']}] {m['text'][:300]}" for m in hits)

    def forget(self, item_id: int) -> str:
        before = len(self._items)
        self._items = [m for m in self._items if m["id"] != item_id]
        self._save()
        return "OK: forgotten." if len(self._items) < before else f"No memory with id {item_id}."

    def clear(self) -> str:
        self._items = []
        self._save()
        return "OK: all long-term memories cleared."
