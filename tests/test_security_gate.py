"""Tests for ROXI Security Gateway, Permission Enforcement, & Emergency Stop."""
from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest

from app.security.gateway import SecurityGateway, get_security_gateway
from app.security.permissions import ActionRequest, PermissionLevel
from app.security import SECURITY_TOOLS, register_security_tools
from app.tools.registry import ToolDefinition, ToolRegistry


@pytest.fixture(autouse=True)
def reset_gateway():
    gw = get_security_gateway()
    gw.reset_emergency_stop()
    yield
    gw.reset_emergency_stop()


def test_emergency_stop_lifecycle():
    gw = get_security_gateway()
    assert not gw.is_emergency_stop_active

    res_stop = gw.engage_emergency_stop("Safety boundary breached")
    assert res_stop["status"] == "HALTED"
    assert gw.is_emergency_stop_active is True

    # When emergency stop is active, verify_action refuses all actions
    req = ActionRequest(tool="test_tool", description="Test", level=PermissionLevel.L0_READ)
    allowed, reason = gw.verify_action(req)
    assert allowed is False
    assert "Emergency stop is active" in reason

    # Reset
    res_reset = gw.reset_emergency_stop()
    assert res_reset["status"] == "SUCCESS"
    assert not gw.is_emergency_stop_active


def test_refuse_autonomous_self_approval():
    gw = get_security_gateway()
    req_l2 = ActionRequest(tool="delete_file", description="Delete file", level=PermissionLevel.L2_CONSEQUENTIAL)

    # Autonomous self-approval (is_autonomous=True) must be REFUSED
    allowed, reason = gw.verify_action(req_l2, auto_approve=True, approver=None, is_autonomous=True)
    assert allowed is False
    assert "REFUSED" in reason
    assert "autonomous self-approval is forbidden" in reason


def test_human_approver_flow():
    gw = get_security_gateway()
    req = ActionRequest(tool="send_email", description="Send Email", level=PermissionLevel.L2_CONSEQUENTIAL)

    # Human approves
    approver_yes = lambda r: True
    allowed_yes, _ = gw.verify_action(req, approver=approver_yes)
    assert allowed_yes is True

    # Human denies
    approver_no = lambda r: False
    allowed_no, reason_no = gw.verify_action(req, approver=approver_no)
    assert allowed_no is False
    assert "Rejected by user" in reason_no


def test_registry_integration_with_gateway():
    reg = ToolRegistry()
    reg.register(ToolDefinition(
        name="risky_operation",
        description="Risky action",
        level=PermissionLevel.L2_CONSEQUENTIAL,
        parameters={},
        handler=lambda a: "RISKY_DONE",
        confirm_message="Confirm risky operation",
    ))

    # Without human approval, execution is denied
    res_denied = reg.run("risky_operation", {}, approver=lambda r: False)
    assert "DENIED" in res_denied

    # With human approval, execution succeeds
    res_ok = reg.run("risky_operation", {}, approver=lambda r: True)
    assert res_ok == "RISKY_DONE"

    # With emergency stop engaged, even with approver=True it is blocked
    gw = get_security_gateway()
    gw.engage_emergency_stop("Freeze")
    res_stopped = reg.run("risky_operation", {}, approver=lambda r: True)
    assert "DENIED" in res_stopped
    assert "Emergency stop" in res_stopped


def test_security_tools_registration():
    reg = ToolRegistry()
    register_security_tools(reg)

    names = {t.name for t in SECURITY_TOOLS}
    assert "security_status" in names
    assert "security_emergency_stop" in names
    assert "security_emergency_reset" in names
    assert "security_audit_log" in names

    assert reg.get("security_emergency_reset").level == PermissionLevel.L2_CONSEQUENTIAL

    # Test status handler
    t_status = reg.get("security_status")
    status_data = json.loads(t_status.handler({}))
    assert status_data["status"] == "OPERATIONAL"
