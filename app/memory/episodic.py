"""Episodic Task & Experience Memory for ROXI Autonomous OS.
Records completed autonomous tasks, tools utilized, errors encountered, and solutions.
Enables ROXI to recall how prior tasks were executed.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from app.core.config import PROJECT_ROOT
from app.core.logger import get_logger

log = get_logger("memory.episodic")

EPISODES_FILE = PROJECT_ROOT / "data" / "memory_episodes.json"


class EpisodicMemory:
    """Stores and queries episodic records of past tasks and engineering executions."""

    def __init__(self, file_path: Path | None = None) -> None:
        self.file_path = file_path or EPISODES_FILE
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        self._items: list[dict[str, Any]] = self._load()

    def _load(self) -> list[dict[str, Any]]:
        if not self.file_path.exists():
            return []
        try:
            return json.loads(self.file_path.read_text(encoding="utf-8"))
        except Exception as e:
            log.warning("Could not load episodic memory: %s", e)
            return []

    def _save(self) -> None:
        try:
            self.file_path.write_text(json.dumps(self._items, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception as e:
            log.error("Failed to save episodic memory: %s", e)

    def record_episode(
        self,
        task_id: str,
        goal: str,
        tools_used: list[str],
        outcome: str,
        notes: str = "",
    ) -> dict[str, Any]:
        """Record an episodic memory event."""
        episode = {
            "task_id": task_id,
            "goal": goal,
            "tools_used": sorted(list(set(tools_used))),
            "outcome": outcome,
            "notes": notes,
            "timestamp": datetime.now().isoformat(),
        }
        self._items.append(episode)
        if len(self._items) > 1000:
            self._items = self._items[-1000:]
        self._save()
        log.info("Recorded episodic memory for task %s", task_id)
        return episode

    def search_episodes(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        """Search episodes matching a query in goal, outcome, notes, or tools."""
        q = query.lower().strip()
        matches = []
        for ep in reversed(self._items):
            text_corpus = f"{ep.get('goal', '')} {ep.get('outcome', '')} {ep.get('notes', '')} {' '.join(ep.get('tools_used', []))}".lower()
            if q in text_corpus:
                matches.append(ep)
                if len(matches) >= limit:
                    break
        return matches

    def list_recent(self, limit: int = 10) -> list[dict[str, Any]]:
        return list(reversed(self._items[-limit:]))


_default_episodic = EpisodicMemory()


def get_episodic_memory() -> EpisodicMemory:
    return _default_episodic
