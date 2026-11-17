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


# ==============================================================================
# Autonomous Task Subsystem & Tool Definitions
# ==============================================================================

import json
from app.tasks.state import AutonomousTask, AutonomousTaskState
from app.tasks.store import TaskStore, get_task_store
from app.tasks.engine import AutonomousTaskEngine, get_task_engine
from app.security.permissions import PermissionLevel
from app.tools.registry import ToolDefinition


def _h_task_create(args: dict[str, Any]) -> str:
    goal = str(args.get("goal", "")).strip()
    steps = args.get("steps", [])
    if not goal:
        return "ERROR: goal is required"
    if not isinstance(steps, list):
        return "ERROR: steps must be a list of step dicts"
    engine = get_task_engine()
    task = engine.create_task(goal=goal, steps=steps)
    return json.dumps(task.to_dict(), indent=2)


def _h_task_step(args: dict[str, Any]) -> str:
    task_id = str(args.get("task_id", "")).strip()
    if not task_id:
        return "ERROR: task_id is required"
    engine = get_task_engine()
    res = engine.step(task_id=task_id)
    return json.dumps(res, indent=2)


def _h_task_approve(args: dict[str, Any]) -> str:
    task_id = str(args.get("task_id", "")).strip()
    if not task_id:
        return "ERROR: task_id is required"
    engine = get_task_engine()
    res = engine.approve(task_id=task_id)
    return json.dumps(res, indent=2)


def _h_task_cancel(args: dict[str, Any]) -> str:
    task_id = str(args.get("task_id", "")).strip()
    if not task_id:
        return "ERROR: task_id is required"
    engine = get_task_engine()
    res = engine.cancel(task_id=task_id)
    return json.dumps(res, indent=2)


def _h_task_list(args: dict[str, Any]) -> str:
    state = args.get("state")
    store = get_task_store()
    tasks = store.list_all(state=state)
    return json.dumps([t.to_dict() for t in tasks], indent=2)


def _h_task_status(args: dict[str, Any]) -> str:
    task_id = str(args.get("task_id", "")).strip()
    if not task_id:
        return "ERROR: task_id is required"
    store = get_task_store()
    task = store.get(task_id)
    if not task:
        return f"ERROR: Task {task_id} not found"
    return json.dumps(task.to_dict(), indent=2)


TASK_TOOLS = [
    ToolDefinition(
        name="task_create",
        description="Create an autonomous multi-step execution plan and task.",
        level=PermissionLevel.L1_LOW_RISK,
        parameters={"goal": "Overall objective", "steps": "List of {tool, args, name} step definitions"},
        handler=_h_task_create,
        confirm_message="Create autonomous task execution plan",
    ),
    ToolDefinition(
        name="task_step",
        description="Execute the next step of an autonomous task.",
        level=PermissionLevel.L1_LOW_RISK,
        parameters={"task_id": "Task ID"},
        handler=_h_task_step,
    ),
    ToolDefinition(
        name="task_approve",
        description="Approve a paused task waiting for user confirmation on a high-risk step.",
        level=PermissionLevel.L2_CONSEQUENTIAL,
        parameters={"task_id": "Task ID"},
        handler=_h_task_approve,
        confirm_message="Approve and execute high-risk task step",
    ),
    ToolDefinition(
        name="task_cancel",
        description="Cancel an active autonomous task.",
        level=PermissionLevel.L1_LOW_RISK,
        parameters={"task_id": "Task ID"},
        handler=_h_task_cancel,
    ),
    ToolDefinition(
        name="task_list",
        description="List autonomous tasks in the persistent queue.",
        level=PermissionLevel.L0_READ,
        parameters={"state": "Optional filter (PLANNING, READY, RUNNING, COMPLETED, etc.)"},
        handler=_h_task_list,
    ),
    ToolDefinition(
        name="task_status",
        description="Get detailed status and step progress of a specific autonomous task.",
        level=PermissionLevel.L0_READ,
        parameters={"task_id": "Task ID"},
        handler=_h_task_status,
    ),
]


def register_task_tools(reg: Any) -> None:
    for tool in TASK_TOOLS:
        reg.register(tool)
