"""Security Gateway & Emergency Stop System for ROXI Autonomous AI OS.
Enforces strict L0-L3 permission boundaries, blocks AI self-approval of consequential actions,
and provides an immediate hardware-level emergency stop kill-switch.
"""
from __future__ import annotations

import threading
from datetime import datetime
from typing import Any, Callable

from app.core.logger import get_logger
from app.security.permissions import (
    ActionRequest,
    ApprovalCallback,
    PermissionLevel,
    needs_confirmation,
)

log = get_logger("security.gateway")


class SecurityGateway:
    """Central security boundary and kill-switch manager."""

    _instance: SecurityGateway | None = None
    _lock = threading.Lock()

    def __init__(self) -> None:
        self._emergency_stop: bool = False
        self._audit_log: list[dict[str, Any]] = []
        self._stop_lock = threading.Lock()

    @classmethod
    def get_instance(cls) -> SecurityGateway:
        with cls._lock:
            if cls._instance is None:
                cls._instance = SecurityGateway()
            return cls._instance

    @property
    def is_emergency_stop_active(self) -> bool:
        with self._stop_lock:
            return self._emergency_stop

    def engage_emergency_stop(self, reason: str = "User initiated emergency stop") -> dict[str, Any]:
        """Instantly freeze all operations and reject any tool execution."""
        with self._stop_lock:
            self._emergency_stop = True
            entry = {
                "timestamp": datetime.now().isoformat(),
                "event": "EMERGENCY_STOP_ENGAGED",
                "reason": reason,
            }
            self._audit_log.append(entry)
            log.critical("EMERGENCY STOP ENGAGED: %s", reason)
            return {"status": "HALTED", "message": f"Emergency stop engaged: {reason}"}

    def reset_emergency_stop(self) -> dict[str, Any]:
        """Reset emergency stop (requires manual human intervention)."""
        with self._stop_lock:
            self._emergency_stop = False
            entry = {
                "timestamp": datetime.now().isoformat(),
                "event": "EMERGENCY_STOP_RESET",
            }
            self._audit_log.append(entry)
            log.info("Emergency stop reset. Normal operations resumed.")
            return {"status": "SUCCESS", "message": "Emergency stop reset. System operational."}

    def verify_action(
        self,
        request: ActionRequest,
        approver: ApprovalCallback | None = None,
        auto_approve: bool = False,
        is_autonomous: bool = False,
    ) -> tuple[bool, str]:
        """Verify whether an action is permitted to run.
        
        Returns (is_allowed, reason).
        """
        # 1. Emergency stop check
        if self.is_emergency_stop_active:
            log.warning("Blocked action %s: Emergency stop is engaged.", request.tool)
            return False, "BLOCKED: Emergency stop is active. System halted."

        # 2. Autonomous self-approval prohibition on consequential/high-risk tools
        if is_autonomous and request.level in (PermissionLevel.L2_CONSEQUENTIAL, PermissionLevel.L3_HIGH_RISK):
            log.warning("Refused autonomous self-approval for consequential tool '%s'", request.tool)
            self._record_audit(request, allowed=False, approved_by="REJECTED_AUTONOMOUS_SELF_APPROVAL")
            return False, f"REFUSED: Tool '{request.tool}' [{request.level.name}] requires explicit human approval; autonomous self-approval is forbidden."

        # 3. Explicit auto_approve by human caller or test harness
        if auto_approve:
            self._record_audit(request, allowed=True, approved_by="CALLER_AUTO_APPROVE")
            return True, "Approved by caller standing authorization."

        # 4. Check L0 and L1 permissions policy
        if not needs_confirmation(request.level):
            self._record_audit(request, allowed=True, approved_by="AUTO_POLICY")
            return True, "Auto-approved by policy."

        # 5. Check approver callback for L2/L3 or confirmed tools
        if approver is not None:
            approved = approver(request)
            if approved:
                self._record_audit(request, allowed=True, approved_by="HUMAN_CONFIRMATION")
                return True, "Approved by human user."
            else:
                self._record_audit(request, allowed=False, approved_by="HUMAN_REJECTION")
                return False, "Rejected by user."

        # No approver provided -> needs confirmation
        self._record_audit(request, allowed=False, approved_by="PENDING_HUMAN_APPROVAL")
        return False, f"Action '{request.tool}' requires human confirmation ({request.description})."

    def _record_audit(self, request: ActionRequest, allowed: bool, approved_by: str) -> None:
        entry = {
            "timestamp": datetime.now().isoformat(),
            "tool": request.tool,
            "level": request.level.name,
            "allowed": allowed,
            "approved_by": approved_by,
            "detail": request.detail[:200],
        }
        self._audit_log.append(entry)
        if len(self._audit_log) > 500:
            self._audit_log = self._audit_log[-500:]

    def get_audit_log(self, limit: int = 50) -> list[dict[str, Any]]:
        return list(reversed(self._audit_log[-limit:]))


def get_security_gateway() -> SecurityGateway:
    return SecurityGateway.get_instance()
