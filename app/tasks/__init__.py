"""Task state machine + registry. Every long task: QUEUED → … → COMPLETED.

States mirror the spec: QUEUED DOWNLOADING EXTRACTING OCR ANALYZING SEARCHING
PROCESSING GENERATING VALIDATING COMPLETED FAILED CANCELLED.
Workers run in background threads; the bot stays responsive. /cancel flips the
flag — workers check it between stages and stop.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from enum import Enum

from app.core.logger import get_logger

log = get_logger("tasks")


class TaskState(str, Enum):
    QUEUED = "QUEUED"
    DOWNLOADING = "DOWNLOADING"
    EXTRACTING = "EXTRACTING"
    OCR = "OCR"
    ANALYZING = "ANALYZING"
    SEARCHING = "SEARCHING"
    PROCESSING = "PROCESSING"
    GENERATING = "GENERATING"
    VALIDATING = "VALIDATING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


@dataclass
class Task:
    id: int
    chat_id: str
    title: str
    state: TaskState = TaskState.QUEUED
    progress: int = 0  # 0-100
    detail: str = ""
    started: float = field(default_factory=time.time)
    cancel: threading.Event = field(default_factory=threading.Event)

    @property
    def done(self) -> bool:
        return self.state in (TaskState.COMPLETED, TaskState.FAILED, TaskState.CANCELLED)


class TaskManager:
    def __init__(self):
        self._lock = threading.Lock()
        self._tasks: dict[int, Task] = {}
        self._next = 1

    def create(self, chat_id: str, title: str) -> Task:
        with self._lock:
            t = Task(id=self._next, chat_id=str(chat_id), title=title)
            self._tasks[t.id] = t
            self._next += 1
        log.info("Task #%d created: %s", t.id, title)
        return t

    def get(self, task_id: int) -> Task | None:
        return self._tasks.get(task_id)

    def latest_for(self, chat_id: str) -> Task | None:
        mine = [t for t in self._tasks.values() if t.chat_id == str(chat_id)]
        return max(mine, key=lambda t: t.id) if mine else None

    def active_for(self, chat_id: str) -> list[Task]:
        return [t for t in self._tasks.values()
                if t.chat_id == str(chat_id) and not t.done]

    def update(self, task_id: int, state: TaskState | None = None,
               progress: int | None = None, detail: str = "") -> None:
        t = self._tasks.get(task_id)
        if not t:
            return
        with self._lock:
            if state is not None:
                t.state = state
            if progress is not None:
                t.progress = max(0, min(100, progress))
            if detail:
                t.detail = detail[:300]
        log.info("Task #%d → %s %s%% %s", task_id, t.state.value, t.progress, t.detail)

    def cancel(self, task_id: int) -> bool:
        t = self._tasks.get(task_id)
        if not t or t.done:
            return False
        t.cancel.set()
        self.update(task_id, TaskState.CANCELLED, detail="cancelled by user")
        return True


manager = TaskManager()
