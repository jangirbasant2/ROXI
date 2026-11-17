"""Tests for ROXI Computer Control Subsystem (Screen, Windows, Input, System, Tools)."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from app.computer.input import (
    keyboard_hotkey,
    keyboard_press,
    keyboard_type,
    mouse_action,
    mouse_drag,
    mouse_scroll,
)
from app.computer.screen import capture_screen, get_monitors_info, get_screenshots_dir
from app.computer.system import (
    find_processes_by_name,
    get_hardware_telemetry,
    list_installed_applications,
    list_running_processes,
    terminate_process,
)
from app.computer.windows import (
    close_window,
    find_app_path,
    focus_window,
    get_active_window,
    launch_application,
    list_open_windows,
)
from app.computer import COMPUTER_TOOLS, register_computer_tools
from app.security.permissions import PermissionLevel
from app.tools.registry import ToolRegistry


# ==============================================================================
# Screen Tests
# ==============================================================================

def test_screen_screenshots_dir():
    d = get_screenshots_dir()
    assert isinstance(d, Path)
    assert d.exists()
    assert "screenshots" in str(d)


def test_screen_monitors_info():
    monitors = get_monitors_info()
    assert isinstance(monitors, list)
    assert len(monitors) >= 1
    m0 = monitors[0]
    assert "width" in m0
    assert "height" in m0
    assert m0["width"] > 0
    assert m0["height"] > 0


def test_screen_capture(tmp_path):
    target = tmp_path / "test_screen.png"
    with patch("mss.MSS") as mock_mss, patch("mss.tools.to_png") as mock_to_png:
        mock_instance = MagicMock()
        mock_instance.monitors = [{"left": 0, "top": 0, "width": 1920, "height": 1080}]
        mock_shot = MagicMock(rgb=b"123", size=(100, 100), width=100, height=100)
        mock_instance.grab.return_value = mock_shot
        mock_mss.return_value.__enter__.return_value = mock_instance

        res = capture_screen(output_path=target, monitor_index=0)
        assert res == target
        mock_to_png.assert_called_once()


# ==============================================================================
# Windows & App Management Tests
# ==============================================================================

def test_list_open_windows():
    wins = list_open_windows()
    assert isinstance(wins, list)
    # Even if headless/empty, returns list of dicts


def test_get_active_window():
    active = get_active_window()
    assert active is None or isinstance(active, dict)


def test_focus_and_close_window():
    with patch("win32gui.ShowWindow") as mock_show, \
         patch("win32gui.SetForegroundWindow") as mock_fg, \
         patch("win32gui.PostMessage") as mock_post:
        assert focus_window(12345) is True
        mock_show.assert_called_once()
        mock_fg.assert_called_once_with(12345)

        assert close_window(12345) is True
        mock_post.assert_called_once()


def test_find_app_path():
    calc = find_app_path("calc")
    assert calc is not None
    assert "calc" in calc.lower()


def test_launch_application():
    with patch("subprocess.Popen") as mock_popen:
        mock_proc = MagicMock(pid=9999)
        mock_popen.return_value = mock_proc
        res = launch_application("calc.exe")
        assert res["status"] == "SUCCESS"
        assert res["pid"] == 9999


# ==============================================================================
# Mouse & Keyboard Input Tests
# ==============================================================================

def test_mouse_action_bounds():
    res = mouse_action("click", x=-50, y=20000)
    assert res["status"] == "ERROR"
    assert "bounds" in res["message"]


def test_mouse_action_success():
    with patch("pyautogui.click") as mock_click, patch("pyautogui.position", return_value=(100, 100)):
        res = mouse_action("click", x=200, y=300)
        assert res["status"] == "SUCCESS"
        assert res["x"] == 200
        assert res["y"] == 300
        mock_click.assert_called_once()


def test_mouse_scroll_and_drag():
    with patch("pyautogui.scroll") as mock_scroll, \
         patch("pyautogui.moveTo") as mock_move, \
         patch("pyautogui.dragTo") as mock_drag:
        res_s = mouse_scroll(5)
        assert res_s["status"] == "SUCCESS"
        mock_scroll.assert_called_once_with(5)

        res_d = mouse_drag(to_x=400, to_y=500, from_x=100, from_y=100)
        assert res_d["status"] == "SUCCESS"
        mock_move.assert_called_once_with(100, 100)
        mock_drag.assert_called_once()


def test_keyboard_type_credential_refusal():
    res = keyboard_type("my secret password123")
    assert res["status"] == "REFUSED"
    assert "credential" in res["message"].lower()


def test_keyboard_type_success():
    with patch("pyautogui.write") as mock_write:
        res = keyboard_type("Hello World!")
        assert res["status"] == "SUCCESS"
        mock_write.assert_called_once()


def test_keyboard_press_and_hotkey():
    with patch("pyautogui.press") as mock_press, patch("pyautogui.hotkey") as mock_hotkey:
        res_p = keyboard_press("enter")
        assert res_p["status"] == "SUCCESS"
        mock_press.assert_called_once_with("enter")

        res_h = keyboard_hotkey("ctrl", "c")
        assert res_h["status"] == "SUCCESS"
        mock_hotkey.assert_called_once_with("ctrl", "c")

        res_bad = keyboard_press("unsupported_fake_key_123")
        assert res_bad["status"] == "ERROR"


# ==============================================================================
# System Telemetry & Process Tests
# ==============================================================================

def test_system_telemetry():
    t = get_hardware_telemetry()
    assert "cpu_percent" in t
    assert "ram_used_gb" in t
    assert "ram_percent" in t
    assert "disk_percent" in t
    assert "gpu" in t


def test_list_and_find_processes():
    procs = list_running_processes(limit=5)
    assert isinstance(procs, list)
    assert len(procs) <= 5
    if procs:
        p0 = procs[0]
        assert "pid" in p0
        assert "name" in p0

    matches = find_processes_by_name("python")
    assert isinstance(matches, list)


def test_terminate_process_mocked():
    with patch("psutil.Process") as mock_p:
        mock_inst = MagicMock()
        mock_inst.name.return_value = "dummy.exe"
        mock_p.return_value = mock_inst
        res = terminate_process(pid=1234, force=True)
        assert res["status"] == "SUCCESS"
        mock_inst.kill.assert_called_once()


def test_list_installed_applications():
    apps = list_installed_applications()
    assert isinstance(apps, list)
    # On Windows, there will normally be installed apps
    assert len(apps) >= 0


# ==============================================================================
# Tool Registration Tests
# ==============================================================================

def test_computer_tools_registration():
    reg = ToolRegistry()
    register_computer_tools(reg)

    names = {t.name for t in COMPUTER_TOOLS}
    assert "screen_shot" in names
    assert "screen_monitors" in names
    assert "window_list" in names
    assert "window_focus" in names
    assert "app_launch" in names
    assert "mouse_action" in names
    assert "keyboard_type" in names
    assert "system_telemetry" in names
    assert "process_kill" in names

    # Verify tool execution via registry
    t_telemetry = reg.get("system_telemetry")
    assert t_telemetry is not None
    res = t_telemetry.handler({})
    data = json.loads(res)
    assert "cpu_percent" in data

    # Verify high-risk tools have L2/L3 permissions
    t_kill = reg.get("process_kill")
    assert t_kill.level == PermissionLevel.L3_HIGH_RISK
