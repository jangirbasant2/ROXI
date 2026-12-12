"""Autonomous Coding Engine & Safe Development Subsystem for ROXI.
Provides codebase perception, AST/dependency inspection, Git safety checkpoints,
test suite execution, and self-healing diagnostic capabilities.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.coding.executor import CommandExecutor
from app.coding.git_guard import GitGuard
from app.coding.healing import SelfHealingBugFixer
from app.coding.workspace import WorkspaceInspector
from app.security.permissions import PermissionLevel
from app.tools.registry import ToolDefinition


# ==============================================================================
# Tool Handlers
# ==============================================================================

def _h_inspect_workspace(args: dict[str, Any]) -> str:
    path = args.get("path")
    if path:
        from app.tools.files import resolve_safe
        safe_path = resolve_safe(str(path))
        inspector = WorkspaceInspector(root_dir=safe_path)
    else:
        inspector = WorkspaceInspector()
    res = inspector.full_inspection()
    return json.dumps(res, indent=2)


def _h_git_checkpoint(args: dict[str, Any]) -> str:
    desc = str(args.get("description", "ROXI Pre-edit Checkpoint"))
    guard = GitGuard()
    res = guard.create_checkpoint(description=desc)
    return json.dumps(res, indent=2)


def _h_git_diff(args: dict[str, Any]) -> str:
    ref = args.get("ref")
    guard = GitGuard()
    diff = guard.get_diff(against_ref=ref)
    return diff


def _h_git_rollback(args: dict[str, Any]) -> str:
    files = args.get("files")
    if isinstance(files, str):
        files = [files]
    guard = GitGuard()
    res = guard.rollback(target_files=files)
    return json.dumps(res, indent=2)


def _h_run_tests(args: dict[str, Any]) -> str:
    target = args.get("target")
    timeout = float(args.get("timeout", 90.0))
    executor = CommandExecutor()
    res = executor.run_pytest(test_path=target, timeout_seconds=timeout)
    return json.dumps(res, indent=2)


def _h_diagnose_failure(args: dict[str, Any]) -> str:
    output = str(args.get("output", "")).strip()
    if not output:
        return "ERROR: test output required"
    fixer = SelfHealingBugFixer()
    res = fixer.diagnose_test_failure(output)
    return json.dumps(res, indent=2)


# ==============================================================================
# Tool Definitions
# ==============================================================================

CODING_TOOLS = [
    ToolDefinition(
        name="code_inspect_workspace",
        description="Inspect workspace project architecture, languages, dependencies, and structure.",
        level=PermissionLevel.L0_READ,
        parameters={"path": "Optional workspace root directory path"},
        handler=_h_inspect_workspace,
    ),
    ToolDefinition(
        name="code_git_checkpoint",
        description="Create a Git safety checkpoint before modifying codebase files.",
        level=PermissionLevel.L1_LOW_RISK,
        parameters={"description": "Reason or description for the checkpoint"},
        handler=_h_git_checkpoint,
        confirm_message="Create Git safety checkpoint",
    ),
    ToolDefinition(
        name="code_git_diff",
        description="View git diff between current workspace and HEAD or checkpoint ref.",
        level=PermissionLevel.L0_READ,
        parameters={"ref": "Optional commit/checkpoint ref to diff against"},
        handler=_h_git_diff,
    ),
    ToolDefinition(
        name="code_git_rollback",
        description="Roll back workspace files to checkpoint or clean git state.",
        level=PermissionLevel.L2_CONSEQUENTIAL,
        parameters={"files": "Optional list of specific files to revert"},
        handler=_h_git_rollback,
        confirm_message="Roll back code changes in workspace",
    ),
    ToolDefinition(
        name="code_run_tests",
        description="Run test suite (pytest) and parse passed/failed counts and failures.",
        level=PermissionLevel.L1_LOW_RISK,
        parameters={"target": "Optional test file or test path", "timeout": "Timeout in seconds (default 90)"},
        handler=_h_run_tests,
        confirm_message="Execute test suite",
    ),
    ToolDefinition(
        name="code_diagnose_failure",
        description="Parse test failure log or traceback and diagnose the root cause and fix hint.",
        level=PermissionLevel.L0_READ,
        parameters={"output": "Raw stdout/stderr test failure output"},
        handler=_h_diagnose_failure,
    ),
]


def register_coding_tools(reg: Any) -> None:
    for tool in CODING_TOOLS:
        reg.register(tool)
