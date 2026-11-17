"""Self-Healing Bug Diagnostic Engine for ROXI.
Parses failure logs, extracts stack traces, pinpoints root causes,
and provides structured remediation plans for the coding agents.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from app.core.logger import get_logger

log = get_logger("coding.healing")


class SelfHealingBugFixer:
    """Diagnoses test failures and runtime errors."""

    def parse_stack_trace(self, log_text: str) -> list[dict[str, Any]]:
        """Extract source file paths, line numbers, and error messages from stack traces."""
        frames: list[dict[str, Any]] = []

        # Python traceback pattern: File "c:\path\to\file.py", line 123, in func_name
        pattern = r'File\s+["\']([^"\']+)["\'],\s+line\s+(\d+)(?:,\s+in\s+([a-zA-Z0-9_<>]+))?'
        matches = re.finditer(pattern, log_text)
        for m in matches:
            filepath = m.group(1)
            line_no = int(m.group(2))
            func_name = m.group(3) or "module"
            frames.append({
                "file": filepath,
                "line": line_no,
                "function": func_name,
            })

        return frames

    def diagnose_test_failure(self, failure_output: str) -> dict[str, Any]:
        """Produce structured diagnostic summary from pytest/test output."""
        frames = self.parse_stack_trace(failure_output)

        # Detect error type and message: e.g. "AssertionError: assert 'ERROR' == 'SUCCESS'"
        error_type = "UnknownError"
        error_msg = ""
        for line in failure_output.splitlines():
            line_s = line.strip()
            if any(line_s.startswith(et + ":") for et in (
                "AssertionError", "TypeError", "ValueError", "KeyError",
                "AttributeError", "NameError", "ImportError", "FileNotFoundError",
                "RuntimeError", "TimeoutError"
            )):
                parts = line_s.split(":", 1)
                error_type = parts[0].strip()
                error_msg = parts[1].strip() if len(parts) > 1 else ""
                break

        # Failing test name detection: "FAILED tests/test_foo.py::test_bar - Error..."
        failing_tests = []
        for line in failure_output.splitlines():
            m = re.search(r"FAILED\s+([a-zA-Z0-9_/\\]+\.py::[a-zA-Z0-9_]+)", line)
            if m:
                failing_tests.append(m.group(1))

        # Primary suspect file (prefer files inside the workspace rather than site-packages)
        suspect_frame = None
        for frame in reversed(frames):
            if "site-packages" not in frame["file"] and not frame["file"].startswith("<"):
                suspect_frame = frame
                break

        return {
            "error_type": error_type,
            "error_message": error_msg,
            "failing_tests": failing_tests,
            "frames_count": len(frames),
            "primary_suspect": suspect_frame,
            "remediation_hint": self._generate_hint(error_type, error_msg, suspect_frame),
        }

    def _generate_hint(self, error_type: str, error_msg: str, suspect_frame: dict[str, Any] | None) -> str:
        if error_type == "AttributeError":
            return f"Check if object is missing attribute or method referenced in {suspect_frame.get('file', 'code') if suspect_frame else 'target'}."
        elif error_type == "AssertionError":
            return "Expected and actual values did not match. Inspect assertion condition and mock expectations."
        elif error_type == "ImportError" or error_type == "ModuleNotFoundError":
            return "Missing dependency or incorrect module import path. Check requirements.txt and sys.path."
        elif error_type == "KeyError":
            return f"Dictionary key {error_msg} was missing. Use .get() or ensure key exists prior to indexing."
        return "Review recent changes, verify variable types, and check input parameters."
