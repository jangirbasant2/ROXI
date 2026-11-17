"""Autonomous Task Execution Engine for ROXI OS.
Coordinates multi-step autonomous plans with tool dispatch, state transitions,
verification, and user approval gating for consequential actions.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from app.core.logger import get_logger
from app.security.permissions import PermissionLevel
from app.tasks.state import AutonomousTask, AutonomousTaskState
from app.tasks.store import TaskStore, get_task_store
from app.tools.registry import registry as global_registry

log = get_logger("tasks.engine")


class AutonomousTaskEngine:
    """Orchestrates execution of multi-step autonomous tasks."""

    def __init__(self, store: TaskStore | None = None) -> None:
        self.store = store or get_task_store()

    def create_task(self, goal: str, steps: list[dict[str, Any]]) -> AutonomousTask:
        """Create and initialize a new autonomous task."""
        task_id = f"task_{uuid.uuid4().hex[:8]}"
        task = AutonomousTask(
            task_id=task_id,
            goal=goal,
            state=AutonomousTaskState.PLANNING,
            steps=steps,
            current_step_index=0,
        )
        # Advance from PLANNING to READY
        task.transition_to(AutonomousTaskState.READY)
        self.store.save(task)
        log.info("Initialized autonomous task %s with %d steps", task_id, len(steps))
        return task

    def step(self, task_id: str, reg: Any = None) -> dict[str, Any]:
        """Execute the next step of an autonomous task."""
        tool_reg = reg or global_registry
        task = self.store.get(task_id)
        if not task:
            return {"status": "ERROR", "message": f"Task {task_id} not found"}

        if task.state in (AutonomousTaskState.COMPLETED, AutonomousTaskState.FAILED, AutonomousTaskState.CANCELLED):
            return {"status": "FINISHED", "task_state": task.state.value, "message": f"Task is already {task.state.value}"}

        # If waiting for approval, do not execute without explicit approval
        if task.state == AutonomousTaskState.WAITING_FOR_APPROVAL:
            return {
                "status": "WAITING_FOR_APPROVAL",
                "task_id": task_id,
                "pending_approval": task.pending_approval,
                "message": "Task is waiting for user approval to proceed with high-risk action.",
            }

        # Transition to RUNNING
        if task.state == AutonomousTaskState.READY:
            task.transition_to(AutonomousTaskState.RUNNING)

        if task.current_step_index >= len(task.steps):
            task.transition_to(AutonomousTaskState.COMPLETED)
            self.store.save(task)
            return {"status": "COMPLETED", "task_id": task_id, "message": "All steps finished."}

        current_step = task.steps[task.current_step_index]
        tool_name = current_step.get("tool")
        tool_args = current_step.get("args", {})

        # Check tool in registry
        try:
            tool_def = tool_reg.get(tool_name)
        except KeyError:
            err_msg = f"Unknown tool '{tool_name}' in step {task.current_step_index}"
            task.transition_to(AutonomousTaskState.FAILED, error=err_msg)
            self.store.save(task)
            return {"status": "FAILED", "error": err_msg}

        # Check permission level: L2 and L3 require approval unless already approved
        if tool_def.level in (PermissionLevel.L2_CONSEQUENTIAL, PermissionLevel.L3_HIGH_RISK):
            if not task.pending_approval or not task.pending_approval.get("approved"):
                task.pending_approval = {
                    "tool": tool_name,
                    "level": tool_def.level.name,
                    "description": tool_def.confirm_message or tool_def.description,
                    "args": tool_args,
                    "step_index": task.current_step_index,
                    "approved": False,
                }
                task.transition_to(AutonomousTaskState.WAITING_FOR_APPROVAL)
                self.store.save(task)
                return {
                    "status": "WAITING_FOR_APPROVAL",
                    "task_id": task_id,
                    "pending_approval": task.pending_approval,
                    "message": f"Action '{tool_name}' [{tool_def.level.name}] requires user approval.",
                }

        # Execute tool
        try:
            raw_result = tool_def.handler(tool_args)
            current_step["result"] = raw_result
            current_step["status"] = "COMPLETED"
        except Exception as e:
            current_step["error"] = str(e)
            current_step["status"] = "FAILED"
            task.transition_to(AutonomousTaskState.FAILED, error=str(e))
            self.store.save(task)
            return {"status": "FAILED", "error": str(e)}

        # Transition to VERIFYING
        task.transition_to(AutonomousTaskState.VERIFYING)

        # Verification check: inspect if raw_result indicated error
        is_error = raw_result.startswith("ERROR") if isinstance(raw_result, str) else False
        if is_error:
            current_step["error"] = raw_result
            current_step["status"] = "FAILED"
            task.transition_to(AutonomousTaskState.FAILED, error=raw_result)
            self.store.save(task)
            return {"status": "FAILED", "error": raw_result}

        # Advance step
        task.current_step_index += 1
        task.pending_approval = None

        if task.current_step_index >= len(task.steps):
            task.transition_to(AutonomousTaskState.COMPLETED)
            task.result = f"Completed all {len(task.steps)} steps successfully."
        else:
            task.transition_to(AutonomousTaskState.RUNNING)

        self.store.save(task)
        return {
            "status": "STEP_COMPLETE",
            "task_id": task_id,
            "completed_step": current_step.get("name", f"Step {task.current_step_index}"),
            "task_state": task.state.value,
            "next_step_index": task.current_step_index,
            "total_steps": len(task.steps),
        }

    def approve(self, task_id: str, reg: Any = None) -> dict[str, Any]:
        """Approve a paused task step."""
        task = self.store.get(task_id)
        if not task:
            return {"status": "ERROR", "message": f"Task {task_id} not found"}

        if task.state != AutonomousTaskState.WAITING_FOR_APPROVAL:
            return {"status": "ERROR", "message": f"Task is not waiting for approval (current state: {task.state.value})"}

        if task.pending_approval:
            task.pending_approval["approved"] = True

        task.transition_to(AutonomousTaskState.RUNNING)
        self.store.save(task)
        log.info("Task %s approved by user. Resuming execution.", task_id)
        # Execute the approved step immediately
        return self.step(task_id, reg=reg)

    def cancel(self, task_id: str) -> dict[str, Any]:
        """Cancel an autonomous task."""
        task = self.store.get(task_id)
        if not task:
            return {"status": "ERROR", "message": f"Task {task_id} not found"}

        if task.state in (AutonomousTaskState.COMPLETED, AutonomousTaskState.CANCELLED):
            return {"status": "NOOP", "message": f"Task is already {task.state.value}"}

        task.transition_to(AutonomousTaskState.CANCELLED)
        self.store.save(task)
        log.info("Task %s cancelled.", task_id)
        return {"status": "SUCCESS", "message": f"Task {task_id} cancelled."}


_default_engine = AutonomousTaskEngine()


def get_task_engine() -> AutonomousTaskEngine:
    return _default_engine
