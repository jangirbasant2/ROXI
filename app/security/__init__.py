"""Security & Permission Gateway Subsystem for ROXI Autonomous OS.
Enforces L0-L3 permissions, emergency stop kill-switch, and audit logging.
"""
from __future__ import annotations

import json
from typing import Any

from app.security.gateway import SecurityGateway, get_security_gateway
from app.security.permissions import (
    ActionRequest,
    ApprovalCallback,
    PermissionLevel,
    classify_terminal_command,
    describe_level,
    needs_confirmation,
)
from app.tools.registry import ToolDefinition


def _h_security_status(args: dict[str, Any]) -> str:
    gw = get_security_gateway()
    return json.dumps({
        "emergency_stop_active": gw.is_emergency_stop_active,
        "recent_audit_count": len(gw.get_audit_log(50)),
        "status": "HALTED" if gw.is_emergency_stop_active else "OPERATIONAL",
    }, indent=2)


def _h_emergency_stop(args: dict[str, Any]) -> str:
    reason = str(args.get("reason", "Manual trigger via emergency_stop tool"))
    gw = get_security_gateway()
    res = gw.engage_emergency_stop(reason=reason)
    return json.dumps(res, indent=2)


def _h_emergency_reset(args: dict[str, Any]) -> str:
    gw = get_security_gateway()
    res = gw.reset_emergency_stop()
    return json.dumps(res, indent=2)


def _h_audit_log(args: dict[str, Any]) -> str:
    limit = int(args.get("limit", 20))
    gw = get_security_gateway()
    logs = gw.get_audit_log(limit=limit)
    return json.dumps(logs, indent=2)


SECURITY_TOOLS = [
    ToolDefinition(
        name="security_status",
        description="Check current security gateway status and emergency stop state.",
        level=PermissionLevel.L0_READ,
        parameters={},
        handler=_h_security_status,
    ),
    ToolDefinition(
        name="security_emergency_stop",
        description="Immediately trigger hardware/software emergency stop kill-switch to halt all actions.",
        level=PermissionLevel.L0_READ,
        parameters={"reason": "Optional reason for triggering emergency stop"},
        handler=_h_emergency_stop,
    ),
    ToolDefinition(
        name="security_emergency_reset",
        description="Reset emergency stop and resume normal system operations (requires confirmation).",
        level=PermissionLevel.L2_CONSEQUENTIAL,
        parameters={},
        handler=_h_emergency_reset,
        confirm_message="Reset ROXI emergency stop kill-switch",
    ),
    ToolDefinition(
        name="security_audit_log",
        description="View recent security gateway authorization audit logs.",
        level=PermissionLevel.L0_READ,
        parameters={"limit": "Number of recent audit events (default 20)"},
        handler=_h_audit_log,
    ),
]


def register_security_tools(reg: Any) -> None:
    for tool in SECURITY_TOOLS:
        reg.register(tool)
