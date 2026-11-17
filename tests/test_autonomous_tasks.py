"""Tests for ROXI Autonomous Task State Machine & Execution Engine."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app.security.permissions import PermissionLevel
from app.tasks.engine import AutonomousTaskEngine
from app.tasks.state import AutonomousTask, AutonomousTaskState
from app.tasks.store import TaskStore
from app.tasks import TASK_TOOLS, register_task_tools
from app.tools.registry import ToolDefinition, ToolRegistry


# ==============================================================================
# State Machine & Transitions Tests
# ==============================================================================

def test_task_state_transitions():
    t = AutonomousTask(task_id="t1", goal="Test Plan")
    assert t.state == AutonomousTaskState.PLANNING

    # Valid transitions
    t.transition_to(AutonomousTaskState.READY)
    assert t.state == AutonomousTaskState.READY

    t.transition_to(AutonomousTaskState.RUNNING)
    assert t.state == AutonomousTaskState.RUNNING

    t.transition_to(AutonomousTaskState.WAITING_FOR_APPROVAL)
    assert t.state == AutonomousTaskState.WAITING_FOR_APPROVAL

    t.transition_to(AutonomousTaskState.RUNNING)
    t.transition_to(AutonomousTaskState.VERIFYING)
    t.transition_to(AutonomousTaskState.COMPLETED)
    assert t.state == AutonomousTaskState.COMPLETED

    # Invalid transition from COMPLETED
    with pytest.raises(ValueError):
        t.transition_to(AutonomousTaskState.RUNNING)


# ==============================================================================
# Persistent Store Tests
# ==============================================================================

def test_task_store_persistence(tmp_path):
    store_file = tmp_path / "queue.json"
    store = TaskStore(file_path=store_file)

    t = AutonomousTask(task_id="task_abc", goal="Deploy project", steps=[{"name": "step1"}])
    store.save(t)

    loaded = store.get("task_abc")
    assert loaded is not None
    assert loaded.task_id == "task_abc"
    assert loaded.goal == "Deploy project"

    all_tasks = store.list_all()
    assert len(all_tasks) == 1

    assert store.delete("task_abc") is True
    assert store.get("task_abc") is None


# ==============================================================================
# Execution Engine & Safety Approval Gating Tests
# ==============================================================================

def test_engine_execution_and_approval_gate(tmp_path):
    store_file = tmp_path / "queue.json"
    store = TaskStore(file_path=store_file)
    engine = AutonomousTaskEngine(store=store)

    # Set up mock tool registry with an L0 read tool and an L2 high-risk tool
    reg = ToolRegistry()
    reg.register(ToolDefinition(
        name="tool_read",
        description="Safe read tool",
        level=PermissionLevel.L0_READ,
        parameters={},
        handler=lambda a: "READ_OK",
    ))
    reg.register(ToolDefinition(
        name="tool_modify",
        description="Consequential tool",
        level=PermissionLevel.L2_CONSEQUENTIAL,
        parameters={},
        handler=lambda a: "MODIFY_OK",
        confirm_message="Execute state modification",
    ))

    # Create task with 2 steps
    steps = [
        {"name": "Step 1: Read data", "tool": "tool_read", "args": {}},
        {"name": "Step 2: Modify data", "tool": "tool_modify", "args": {}},
    ]
    task = engine.create_task(goal="Read then modify", steps=steps)
    assert task.state == AutonomousTaskState.READY

    # Execute step 1 (L0 -> runs immediately)
    res1 = engine.step(task.task_id, reg=reg)
    assert res1["status"] == "STEP_COMPLETE"
    assert res1["next_step_index"] == 1

    # Execute step 2 (L2 -> must pause for approval)
    res2 = engine.step(task.task_id, reg=reg)
    assert res2["status"] == "WAITING_FOR_APPROVAL"
    assert "pending_approval" in res2

    # Verify task state in store is WAITING_FOR_APPROVAL
    t_paused = store.get(task.task_id)
    assert t_paused.state == AutonomousTaskState.WAITING_FOR_APPROVAL

    # Approve step 2
    res_app = engine.approve(task.task_id, reg=reg)
    assert res_app["status"] == "STEP_COMPLETE" or res_app["status"] == "COMPLETED"

    # Verify task completed
    t_done = store.get(task.task_id)
    assert t_done.state == AutonomousTaskState.COMPLETED
    assert t_done.current_step_index == 2


def test_engine_cancellation(tmp_path):
    store_file = tmp_path / "queue.json"
    store = TaskStore(file_path=store_file)
    engine = AutonomousTaskEngine(store=store)

    task = engine.create_task(goal="Task to cancel", steps=[{"tool": "dummy"}])
    res = engine.cancel(task.task_id)
    assert res["status"] == "SUCCESS"

    cancelled_t = store.get(task.task_id)
    assert cancelled_t.state == AutonomousTaskState.CANCELLED


# ==============================================================================
# Task Tools Registration Tests
# ==============================================================================

def test_task_tools_registration():
    reg = ToolRegistry()
    register_task_tools(reg)

    names = {t.name for t in TASK_TOOLS}
    assert "task_create" in names
    assert "task_step" in names
    assert "task_approve" in names
    assert "task_cancel" in names
    assert "task_list" in names
    assert "task_status" in names

    assert reg.get("task_approve").level == PermissionLevel.L2_CONSEQUENTIAL
