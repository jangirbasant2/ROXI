"""Permission levels enforced on every tool and computer-control action.

LEVEL 0 — read-only (read files, screenshots, inspect pages)
LEVEL 1 — low-risk (create file, type into non-sensitive field, navigate)
LEVEL 2 — consequential (send email/message, modify important files, run risky commands)
LEVEL 3 — high-risk (delete important data, money, security changes, exfiltrate secrets)

Levels 2 and 3 REQUIRE explicit user confirmation.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
from typing import Callable

from app.core.config import settings


class PermissionLevel(IntEnum):
    L0_READ = 0
    L1_LOW_RISK = 1
    L2_CONSEQUENTIAL = 2
    L3_HIGH_RISK = 3


@dataclass
class ActionRequest:
    tool: str
    description: str
    level: PermissionLevel
    detail: str = ""


ApprovalCallback = Callable[[ActionRequest], bool]


def needs_confirmation(level: PermissionLevel) -> bool:
    if level == PermissionLevel.L0_READ:
        return not settings.auto_approve_l0
    if level == PermissionLevel.L1_LOW_RISK:
        return not settings.auto_approve_l1
    if level == PermissionLevel.L2_CONSEQUENTIAL:
        return settings.require_confirm_l2
    return True  # L3 always confirms


def describe_level(level: PermissionLevel) -> str:
    return {
        PermissionLevel.L0_READ: "LEVEL 0 (read-only)",
        PermissionLevel.L1_LOW_RISK: "LEVEL 1 (low-risk)",
        PermissionLevel.L2_CONSEQUENTIAL: "LEVEL 2 (consequential — confirmation required)",
        PermissionLevel.L3_HIGH_RISK: "LEVEL 3 (high-risk — confirmation required)",
    }[level]


# Heuristics for classifying terminal commands (conservative).
_L3_PATTERNS = (
    "rm -rf", "rd /s", "format ", "diskpart", ":(){:|:&};:",
    "cipher /w", "vssadmin delete", "bcdedit", "reg delete",
    "net user", "net localgroup administrators",
)
_L2_PATTERNS = (
    "rm ", "del ", "remove-item", "uninstall", "pip uninstall",
    "shutdown", "restart", "reboot", "curl", "wget", "ssh ",
    "chmod", "chown", "set-executionpolicy", "invoke-webrequest",
)


def classify_terminal_command(command: str) -> PermissionLevel:
    c = command.strip().lower()
    if any(p in c for p in _L3_PATTERNS):
        return PermissionLevel.L3_HIGH_RISK
    if any(p in c for p in _L2_PATTERNS):
        return PermissionLevel.L2_CONSEQUENTIAL
    # Network exfiltration / credential access is high-risk
    if any(k in c for k in ("aws secret", "gcp secret", ".env", "id_rsa", "password")):
        return PermissionLevel.L3_HIGH_RISK
    # Anything that writes outside trivial echo/ls is at least L1/L2
    if any(k in c for k in (">", ">>", "pip install", "npm install", "playwright install")):
        return PermissionLevel.L2_CONSEQUENTIAL
    return PermissionLevel.L1_LOW_RISK
