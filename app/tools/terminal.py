"""Controlled terminal execution.

- Runs inside the workspace by default.
- Hard-blocked patterns (destructive / credential theft) are refused outright.
- Everything else is classified L1/L2/L3 and gated by the permission layer.
- Timeouts + output caps on every run.
"""
from __future__ import annotations

import subprocess
from typing import Any

from app.core.config import settings
from app.security.permissions import PermissionLevel, classify_terminal_command
from app.tools.registry import ToolDefinition

BLOCKED_SUBSTRINGS = (
    "vssadmin delete", "cipher /w", ":(){:|:&};", "mkfs.",
    "dd if=", "mimikatz", "sekurlsa", "ntdsutil",
    "rm -rf", "rm -fr", "rd /s", "rmdir /s", "del /f /s", "del /s /q",
    "format ", "diskpart", "bcdedit", "reg delete",
    "net user", "net localgroup administrators",
    "powershell -enc", "invoke-expression", "iex(",
    "owner_binding.json", "id_rsa", ".env",
)

MAX_OUTPUT_CHARS = 20_000


def classify(command: str) -> PermissionLevel:
    return classify_terminal_command(command)


def _h_run(args: dict[str, Any]) -> str:
    command = str(args.get("command", "")).strip()
    if not command:
        return "ERROR: empty command."
    lowered = command.lower()
    for b in BLOCKED_SUBSTRINGS:
        if b in lowered:
            return f"BLOCKED: command contains forbidden pattern '{b}'. Refused for safety."
    timeout = int(args.get("timeout_seconds", 60))
    timeout = max(5, min(timeout, settings.task_timeout))
    try:
        proc = subprocess.run(
            command, shell=True, capture_output=True, text=True,
            cwd=str(settings.workspace), timeout=timeout,
        )
        out = (proc.stdout or "") + (("\n[stderr]\n" + proc.stderr) if proc.stderr else "")
        if len(out) > MAX_OUTPUT_CHARS:
            out = out[:MAX_OUTPUT_CHARS] + "\n... [output truncated]"
        return f"[exit {proc.returncode}]\n{out.strip() or '(no output)'}"
    except subprocess.TimeoutExpired:
        return f"ERROR: command timed out after {timeout}s."
    except Exception as e:
        return f"ERROR running command: {e}"


def terminal_level_for(args: dict[str, Any]) -> PermissionLevel:
    return classify(str(args.get("command", "")))


class DynamicLevelTool(ToolDefinition):
    """ToolDefinition whose level is computed per-call for terminal commands."""


TERMINAL_TOOL = ToolDefinition(
    name="terminal_run",
    description="Run a shell command in the workspace. Output capped; destructive patterns blocked.",
    level=PermissionLevel.L2_CONSEQUENTIAL,  # registry default; refined per-command at dispatch
    parameters={"command": "shell command", "timeout_seconds": "optional 5-300"},
    handler=_h_run,
    confirm_message="Execute a terminal command",
)


def register_terminal_tools(reg) -> None:
    reg.register(TERMINAL_TOOL)
