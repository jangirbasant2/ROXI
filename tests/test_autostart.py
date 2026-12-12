"""Tests for Windows Auto-Start, Settings Persistence & Local Trust Security Profile."""
from __future__ import annotations

import os
from pathlib import Path

from app.core.autostart import (
    is_autostart_enabled,
    load_bot_settings,
    resolve_launch_command,
    save_bot_settings,
    set_autostart,
)
from app.security.gateway import SecurityGateway
from app.security.permissions import ActionRequest, PermissionLevel


def test_bot_settings_persistence(tmp_path: Path):
    cfg_file = tmp_path / "bot_settings.json"
    save_bot_settings({"layout_mode": "float", "proactive_career": False, "active_agent": "jarvis_dev"}, path=cfg_file, sync_registry=False)

    loaded = load_bot_settings(cfg_file)
    assert loaded["layout_mode"] == "float"
    assert loaded["proactive_career"] is False
    assert loaded["active_agent"] == "jarvis_dev"


def test_resolve_launch_command_points_to_roxi():
    cmd = resolve_launch_command()
    assert "roxi.exe" in cmd.lower() or "main.py" in cmd.lower()


def test_windows_autostart_registry_roundtrip():
    if os.name != "nt":
        return
    test_subkey = r"Software\ROXI_UnitTest_Run"
    res_on = set_autostart(True, command='"C:\\Test\\roxi.exe"', reg_path=test_subkey, value_name="ROXI_TEST")
    assert res_on["enabled"] is True
    assert is_autostart_enabled(reg_path=test_subkey, value_name="ROXI_TEST") is True

    res_off = set_autostart(False, reg_path=test_subkey, value_name="ROXI_TEST")
    assert res_off["enabled"] is False
    assert is_autostart_enabled(reg_path=test_subkey, value_name="ROXI_TEST") is False

    # Clean up test key itself
    import winreg
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, test_subkey)
    except OSError:
        pass


def test_security_gateway_smooth_local_trust_keeps_safety():
    gw = SecurityGateway()
    gw.reset_emergency_stop()
    gw.set_local_trust_mode(True)

    # Safe interactive local workflow tool runs seamlessly when approver is omitted
    safe_req = ActionRequest(tool="window_focus", description="Focus Chrome", level=PermissionLevel.L2_CONSEQUENTIAL)
    allowed, _ = gw.verify_action(safe_req, approver=None, is_autonomous=False)
    assert allowed is True

    # L3 High-Risk MUST NEVER auto-approve even in local trust mode!
    l3_req = ActionRequest(tool="file_delete", description="Delete system", level=PermissionLevel.L3_HIGH_RISK)
    allowed_l3, _ = gw.verify_action(l3_req, approver=None, is_autonomous=False)
    assert allowed_l3 is False

    # Autonomous background execution MUST NEVER self-approve L2
    allowed_auto, _ = gw.verify_action(safe_req, approver=None, is_autonomous=True)
    assert allowed_auto is False

    # Emergency stop overrides everything
    gw.engage_emergency_stop("Test freeze")
    allowed_stop, _ = gw.verify_action(safe_req, approver=lambda r: True, is_autonomous=False)
    assert allowed_stop is False
    gw.reset_emergency_stop()
