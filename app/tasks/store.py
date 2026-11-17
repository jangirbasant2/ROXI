"""Persistent Task Queue Store for ROXI Autonomous OS.
Stores tasks in data/tasks/task_queue.json with atomic thread-safe updates.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any

from app.core.config import PROJECT_ROOT
from app.core.logger import get_logger
from app.tasks.state import AutonomousTask, AutonomousTaskState

log = get_logger("tasks.store")

QUEUE_FILE = PROJECT_ROOT / "data" / "tasks" / "task_queue.json"


class TaskStore:
    """Thread-safe persistent store for autonomous tasks."""

    def __init__(self, file_path: Path | None = None) -> None:
        self.file_path = file_path or QUEUE_FILE
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_file()

    def _init_file(self) -> None:
        if not self.file_path.exists():
            self._save_raw({})

    def _save_raw(self, data: dict[str, Any]) -> None:
        """Atomic write via tempfile."""
        tmp_fd, tmp_path = tempfile.mkstemp(dir=str(self.file_path.parent), prefix="tasks_", suffix=".tmp")
        try:
            with os.fdopen(tmp_fd, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            os.replace(tmp_path, str(self.file_path))
        except Exception as e:
            if os.path.exists(tmp_path):
                try:
                    os.unlink(tmp_path)
                except Exception:
                    pass
            log.error("Failed to write task queue atomically: %s", e)
            raise

    def _load_raw(self) -> dict[str, Any]:
        if not self.file_path.exists():
            return {}
        try:
            content = self.file_path.read_text(encoding="utf-8")
            return json.loads(content) if content.strip() else {}
        except Exception as e:
            log.warning("Could not read task queue file: %s", e)
            return {}

    def save(self, task: AutonomousTask) -> None:
        with self._lock:
            data = self._load_raw()
            data[task.task_id] = task.to_dict()
            self._save_raw(data)

    def get(self, task_id: str) -> AutonomousTask | None:
        with self._lock:
            data = self._load_raw()
            task_dict = data.get(task_id)
            if task_dict:
                return AutonomousTask.from_dict(task_dict)
            return None

    def list_all(self, state: AutonomousTaskState | str | None = None) -> list[AutonomousTask]:
        with self._lock:
            data = self._load_raw()
            tasks = [AutonomousTask.from_dict(td) for td in data.values()]
            if state:
                target_state = state.value if isinstance(state, AutonomousTaskState) else str(state)
                tasks = [t for t in tasks if t.state.value == target_state]
            tasks.sort(key=lambda t: t.created_at, reverse=True)
            return tasks

    def delete(self, task_id: str) -> bool:
        with self._lock:
            data = self._load_raw()
            if task_id in data:
                del data[task_id]
                self._save_raw(data)
                return True
            return False


_default_task_store = TaskStore()


def get_task_store() -> TaskStore:
    return _default_task_store
