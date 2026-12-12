"""Command & Test Suite Execution Engine for ROXI.
Executes test runners (pytest, npm test) and command scripts safely with
real-time stream capture, timeout protection, and exit-code parsing.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from app.core.config import PROJECT_ROOT
from app.core.logger import get_logger

log = get_logger("coding.executor")


class CommandExecutor:
    """Safely executes processes and test suites within the workspace."""

    def __init__(self, workspace_root: str | Path | None = None) -> None:
        self.root = Path(workspace_root or PROJECT_ROOT).resolve()

    def run_command(
        self,
        command: str | list[str],
        cwd: str | Path | None = None,
        timeout_seconds: float = 60.0,
        env: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Execute a shell command with timeout protection."""
        target_dir = Path(cwd) if cwd else self.root
        merged_env = os.environ.copy()
        if env:
            merged_env.update(env)

        is_list = isinstance(command, list)
        cmd_str = " ".join(command) if is_list else command
        from app.tools.terminal import BLOCKED_SUBSTRINGS
        low = cmd_str.lower()
        for pat in BLOCKED_SUBSTRINGS:
            if pat in low:
                return {
                    "exit_code": -1,
                    "stdout": "",
                    "stderr": f"BLOCKED: command contains forbidden pattern '{pat}'",
                    "success": False,
                    "timed_out": False,
                }
        log.info("Executing command: %s (cwd=%s)", cmd_str, target_dir)

        try:
            proc = subprocess.run(
                command,
                cwd=str(target_dir),
                shell=not is_list,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                env=merged_env,
            )
            return {
                "exit_code": proc.returncode,
                "stdout": proc.stdout,
                "stderr": proc.stderr,
                "success": proc.returncode == 0,
                "timed_out": False,
            }
        except subprocess.TimeoutExpired as exc:
            log.warning("Command timed out after %s seconds: %s", timeout_seconds, cmd_str)
            return {
                "exit_code": -1,
                "stdout": exc.stdout or "",
                "stderr": exc.stderr or "",
                "success": False,
                "timed_out": True,
                "error": f"Command timed out after {timeout_seconds}s",
            }
        except Exception as e:
            log.error("Command execution error: %s", e)
            return {
                "exit_code": -1,
                "stdout": "",
                "stderr": str(e),
                "success": False,
                "timed_out": False,
                "error": str(e),
            }

    def run_pytest(
        self,
        test_path: str | None = None,
        verbose: bool = True,
        extra_args: list[str] | None = None,
        timeout_seconds: float = 90.0,
    ) -> dict[str, Any]:
        """Run pytest test suite and parse output."""
        cmd = [sys.executable, "-m", "pytest"]
        if verbose:
            cmd.append("-v")
        if test_path:
            cmd.append(test_path)
        if extra_args:
            cmd.extend(extra_args)

        res = self.run_command(cmd, timeout_seconds=timeout_seconds)

        # Parse summary: "=== 19 passed in 5.73s ==="
        out = res["stdout"] + "\n" + res["stderr"]
        passed = 0
        failed = 0
        errors = 0

        match_p = re.search(r"(\d+)\s+passed", out)
        if match_p:
            passed = int(match_p.group(1))

        match_f = re.search(r"(\d+)\s+failed", out)
        if match_f:
            failed = int(match_f.group(1))

        match_e = re.search(r"(\d+)\s+error", out)
        if match_e:
            errors = int(match_e.group(1))

        return {
            "success": res["success"],
            "exit_code": res["exit_code"],
            "passed": passed,
            "failed": failed,
            "errors": errors,
            "stdout": res["stdout"][:4000],
            "stderr": res["stderr"][:4000],
            "summary": f"{passed} passed, {failed} failed, {errors} errors",
        }
