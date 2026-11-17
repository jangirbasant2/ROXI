"""Tests for ROXI Autonomous Coding Engine & Multi-Agent Collaboration."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from app.agents.specialists import BackendAgent, FrontendAgent, PlannerAgent, QAAgent, ReviewerAgent
from app.coding.executor import CommandExecutor
from app.coding.git_guard import GitGuard
from app.coding.healing import SelfHealingBugFixer
from app.coding.workspace import WorkspaceInspector
from app.coding import CODING_TOOLS, register_coding_tools
from app.security.permissions import PermissionLevel
from app.tools.registry import ToolRegistry


# ==============================================================================
# Workspace Inspector Tests
# ==============================================================================

def test_workspace_inspector():
    inspector = WorkspaceInspector()
    env = inspector.detect_languages_and_frameworks()
    assert "Python" in env["languages"]
    assert "pytest" in env["test_frameworks"]

    tree = inspector.get_structure_tree(max_depth=1)
    assert len(tree) > 0

    full = inspector.full_inspection()
    assert "environment" in full
    assert "structure" in full


# ==============================================================================
# Git Guard Tests
# ==============================================================================

def test_git_guard():
    guard = GitGuard()
    assert guard.is_git_repo() is True
    commit = guard.get_current_commit()
    assert len(commit) == 40  # SHA-1 hash length

    status = guard.get_status_summary()
    assert "clean" in status

    # Test diff
    diff = guard.get_diff()
    assert isinstance(diff, str)

    # Test checkpoint creation with mock git
    with patch.object(guard, "_run_git") as mock_git:
        mock_git.return_value = MagicMock(returncode=0, stdout="stash_sha_12345\n")
        cp = guard.create_checkpoint("Pre-feature test")
        assert cp["status"] == "SUCCESS"
        assert "roxi_cp_" in cp["checkpoint_id"]


# ==============================================================================
# Command & Test Executor Tests
# ==============================================================================

def test_command_executor_success():
    executor = CommandExecutor()
    res = executor.run_command(["python", "-c", "print('ROXI_CODE_TEST_OK')"])
    assert res["success"] is True
    assert "ROXI_CODE_TEST_OK" in res["stdout"]


def test_command_executor_timeout():
    executor = CommandExecutor()
    res = executor.run_command(["python", "-c", "import time; time.sleep(5)"], timeout_seconds=0.1)
    assert res["timed_out"] is True
    assert res["success"] is False


def test_executor_pytest_parse():
    executor = CommandExecutor()
    fake_pytest_out = """
    ============================= test session starts =============================
    collected 25 items
    tests/test_sample.py ......................... [100%]
    ============================= 25 passed in 2.30s ==============================
    """
    with patch.object(executor, "run_command") as mock_run:
        mock_run.return_value = {
            "success": True,
            "exit_code": 0,
            "stdout": fake_pytest_out,
            "stderr": "",
        }
        res = executor.run_pytest("tests/test_sample.py")
        assert res["passed"] == 25
        assert res["failed"] == 0
        assert res["success"] is True


# ==============================================================================
# Self-Healing Diagnostic Tests
# ==============================================================================

def test_self_healing_diagnosis():
    sample_trace = """
    Traceback (most recent call last):
      File "c:\\project\\roxi\\app\\computer\\windows.py", line 125, in focus_window
        win32gui.SetForegroundWindow(target_hwnd)
    AttributeError: type object 'PermissionLevel' has no attribute 'L2_STATE_CHANGE'
    FAILED tests/test_computer.py::test_computer_tools_registration - AttributeError: ...
    """
    fixer = SelfHealingBugFixer()
    diag = fixer.diagnose_test_failure(sample_trace)
    assert diag["error_type"] == "AttributeError"
    assert "L2_STATE_CHANGE" in diag["error_message"]
    assert len(diag["failing_tests"]) == 1
    assert "test_computer_tools_registration" in diag["failing_tests"][0]
    assert diag["primary_suspect"]["line"] == 125
    assert "attribute" in diag["remediation_hint"].lower()


# ==============================================================================
# Multi-Agent Specialists Tests
# ==============================================================================

def test_specialist_agents():
    planner = PlannerAgent()
    assert planner.name == "planner"
    assert "PLANNER" in planner.system_prompt

    frontend = FrontendAgent()
    assert frontend.name == "frontend"

    backend = BackendAgent()
    assert backend.name == "backend"

    qa = QAAgent()
    assert qa.name == "qa"

    reviewer = ReviewerAgent()
    assert reviewer.name == "reviewer"


# ==============================================================================
# Coding Tools Registration Tests
# ==============================================================================

def test_coding_tools_registration():
    reg = ToolRegistry()
    register_coding_tools(reg)

    names = {t.name for t in CODING_TOOLS}
    assert "code_inspect_workspace" in names
    assert "code_git_checkpoint" in names
    assert "code_git_diff" in names
    assert "code_git_rollback" in names
    assert "code_run_tests" in names
    assert "code_diagnose_failure" in names

    # Rollback must be L2
    assert reg.get("code_git_rollback").level == PermissionLevel.L2_CONSEQUENTIAL

    # Test inspect tool execution
    t_inspect = reg.get("code_inspect_workspace")
    res = json.loads(t_inspect.handler({}))
    assert "workspace_root" in res
    assert "environment" in res
