"""Autonomous Task State Machine for ROXI OS.
Defines the 8-state execution lifecycle, transition validation, and step models.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any

from app.core.logger import get_logger

log = get_logger("tasks.state")


class AutonomousTaskState(str, Enum):
    PLANNING = "PLANNING"
    READY = "READY"
    RUNNING = "RUNNING"
    WAITING_FOR_APPROVAL = "WAITING_FOR_APPROVAL"
    VERIFYING = "VERIFYING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


VALID_TRANSITIONS: dict[AutonomousTaskState, set[AutonomousTaskState]] = {
    AutonomousTaskState.PLANNING: {AutonomousTaskState.READY, AutonomousTaskState.FAILED, AutonomousTaskState.CANCELLED},
    AutonomousTaskState.READY: {AutonomousTaskState.RUNNING, AutonomousTaskState.CANCELLED},
    AutonomousTaskState.RUNNING: {
        AutonomousTaskState.WAITING_FOR_APPROVAL,
        AutonomousTaskState.VERIFYING,
        AutonomousTaskState.COMPLETED,
        AutonomousTaskState.FAILED,
        AutonomousTaskState.CANCELLED,
    },
    AutonomousTaskState.WAITING_FOR_APPROVAL: {
        AutonomousTaskState.RUNNING,
        AutonomousTaskState.CANCELLED,
        AutonomousTaskState.FAILED,
    },
    AutonomousTaskState.VERIFYING: {
        AutonomousTaskState.RUNNING,
        AutonomousTaskState.COMPLETED,
        AutonomousTaskState.FAILED,
        AutonomousTaskState.CANCELLED,
    },
    AutonomousTaskState.COMPLETED: set(),
    AutonomousTaskState.FAILED: {AutonomousTaskState.READY},  # Allows retry
    AutonomousTaskState.CANCELLED: set(),
}


@dataclass
class TaskStep:
    index: int
    name: str
    tool: str
    args: dict[str, Any]
    status: str = "PENDING"  # PENDING, RUNNING, COMPLETED, FAILED, SKIPPED
    result: str = ""
    error: str = ""


@dataclass
class AutonomousTask:
    task_id: str
    goal: str
    state: AutonomousTaskState = AutonomousTaskState.PLANNING
    steps: list[dict[str, Any]] = field(default_factory=list)
    current_step_index: int = 0
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    error: str = ""
    result: str = ""
    pending_approval: dict[str, Any] | None = None

    def can_transition_to(self, new_state: AutonomousTaskState) -> bool:
        return new_state in VALID_TRANSITIONS.get(self.state, set())

    def transition_to(self, new_state: AutonomousTaskState, error: str = "") -> None:
        if not self.can_transition_to(new_state):
            raise ValueError(f"Invalid state transition from {self.state.value} to {new_state.value}")
        old_state = self.state
        self.state = new_state
        self.updated_at = datetime.now().isoformat()
        if error:
            self.error = error
        log.info("Task %s: %s -> %s", self.task_id, old_state.value, new_state.value)

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "goal": self.goal,
            "state": self.state.value,
            "steps": self.steps,
            "current_step_index": self.current_step_index,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "error": self.error,
            "result": self.result,
            "pending_approval": self.pending_approval,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AutonomousTask:
        state_str = data.get("state", "PLANNING")
        state_enum = AutonomousTaskState(state_str) if state_str in AutonomousTaskState._value2member_map_ else AutonomousTaskState.PLANNING
        return cls(
            task_id=data["task_id"],
            goal=data.get("goal", ""),
            state=state_enum,
            steps=data.get("steps", []),
            current_step_index=data.get("current_step_index", 0),
            created_at=data.get("created_at", datetime.now().isoformat()),
            updated_at=data.get("updated_at", datetime.now().isoformat()),
            error=data.get("error", ""),
            result=data.get("result", ""),
            pending_approval=data.get("pending_approval"),
        )
