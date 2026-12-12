"""Desktop Computer Control Subsystem for ROXI Autonomous Personal AI OS.
Provides unified tools for screen perception, window management, input synthesis,
system hardware telemetry, and process management.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.computer.input import (
    keyboard_hotkey,
    keyboard_press,
    keyboard_type,
    mouse_action,
    mouse_drag,
    mouse_scroll,
)
from app.computer.screen import capture_screen, get_monitors_info
from app.computer.system import (
    find_processes_by_name,
    get_hardware_telemetry,
    list_installed_applications,
    list_running_processes,
    terminate_process,
)
from app.computer.windows import (
    close_window,
    focus_window,
    get_active_window,
    get_target_non_roxi_window,
    launch_application,
    list_open_windows,
    maximize_window,
    minimize_window,
)
from app.security.permissions import PermissionLevel
from app.tools.registry import ToolDefinition


# ==============================================================================
# Tool Handlers
# ==============================================================================

def _h_screen_shot(args: dict[str, Any]) -> str:
    path = args.get("path")
    monitor = int(args.get("monitor", 1))
    try:
        saved_path = capture_screen(output_path=path, monitor_index=monitor)
        return f"OK: Screenshot saved to {saved_path}"
    except Exception as e:
        return f"ERROR capturing screenshot: {e}"


def _h_screen_monitors(args: dict[str, Any]) -> str:
    monitors = get_monitors_info()
    return json.dumps(monitors, indent=2)


def _h_window_list(args: dict[str, Any]) -> str:
    windows = list_open_windows()
    if not windows:
        return "No visible desktop windows found."
    lines = [f"- [PID {w['pid']}] HWND {w['hwnd']}: {w['title']}" for w in windows]
    return "\n".join(lines)


def _h_window_active(args: dict[str, Any]) -> str:
    active = get_target_non_roxi_window() or get_active_window()
    if not active:
        return "No active non-ROXI foreground window detected."
    return f"Active Window: [PID {active['pid']}] {active['title']} (HWND: {active['hwnd']})"


def _h_window_focus(args: dict[str, Any]) -> str:
    target = args.get("target") or "current"
    success = focus_window(target)
    return f"OK: Focused window '{target}'" if success else f"FAILED: Could not find/focus window '{target}'"


def _h_window_minimize(args: dict[str, Any]) -> str:
    target = args.get("target") or "current"
    success = minimize_window(target)
    return f"OK: Minimized window '{target}'" if success else f"FAILED: Could not find/minimize window '{target}'"


def _h_window_maximize(args: dict[str, Any]) -> str:
    target = args.get("target") or "current"
    success = maximize_window(target)
    return f"OK: Maximized window '{target}'" if success else f"FAILED: Could not find/maximize window '{target}'"


def _h_window_close(args: dict[str, Any]) -> str:
    target = args.get("target") or "current"
    resolved = get_target_non_roxi_window(prefer_folder=("folder" in str(target).lower())) if str(target).lower() in ("current", "active", "this", "folder", "current folder", "current window") else None
    label = resolved.get("title") if resolved else str(target)
    success = close_window(target)
    return f"OK: Closed window '{label}'" if success else f"FAILED: Could not close window '{target}'"


def _h_app_launch(args: dict[str, Any]) -> str:
    app_name = args.get("app") or args.get("path") or ""
    if not app_name:
        return "ERROR: app name or executable path required"
    app_args = args.get("args") or []
    if isinstance(app_args, str):
        app_args = [app_args]
    res = launch_application(app_name, app_args)
    return json.dumps(res, indent=2)


def _h_mouse_action(args: dict[str, Any]) -> str:
    action = str(args.get("action", "click"))
    x = args.get("x")
    y = args.get("y")
    btn = str(args.get("button", "left"))
    clicks = int(args.get("clicks", 1))
    res = mouse_action(action=action, x=x, y=y, button=btn, clicks=clicks)
    return json.dumps(res)


def _h_mouse_scroll(args: dict[str, Any]) -> str:
    clicks = int(args.get("clicks", 0))
    res = mouse_scroll(clicks)
    return json.dumps(res)


def _h_mouse_drag(args: dict[str, Any]) -> str:
    to_x = int(args.get("to_x", 0))
    to_y = int(args.get("to_y", 0))
    from_x = args.get("from_x")
    from_y = args.get("from_y")
    res = mouse_drag(to_x=to_x, to_y=to_y, from_x=from_x, from_y=from_y)
    return json.dumps(res)


def _h_keyboard_type(args: dict[str, Any]) -> str:
    text = str(args.get("text", ""))
    res = keyboard_type(text)
    return json.dumps(res)


def _h_keyboard_press(args: dict[str, Any]) -> str:
    key = str(args.get("key", "enter"))
    res = keyboard_press(key)
    return json.dumps(res)


def _h_keyboard_hotkey(args: dict[str, Any]) -> str:
    keys = args.get("keys") or []
    if isinstance(keys, str):
        keys = [k.strip() for k in keys.split("+")]
    res = keyboard_hotkey(*keys)
    return json.dumps(res)


def _h_system_telemetry(args: dict[str, Any]) -> str:
    data = get_hardware_telemetry()
    return json.dumps(data, indent=2)


def _h_process_list(args: dict[str, Any]) -> str:
    limit = int(args.get("limit", 20))
    sort_by = str(args.get("sort_by", "cpu"))
    procs = list_running_processes(limit=limit, sort_by=sort_by)
    return json.dumps(procs, indent=2)


def _h_process_kill(args: dict[str, Any]) -> str:
    from app.computer.system import is_protected_roxi_pid
    pid = int(args.get("pid", 0))
    if pid <= 4 or is_protected_roxi_pid(pid):
        return f"REFUSED: Cannot kill protected ROXI or critical system process (PID {pid})"
    force = bool(args.get("force", False))
    res = terminate_process(pid, force=force)
    return json.dumps(res)


def _h_apps_installed(args: dict[str, Any]) -> str:
    filter_query = str(args.get("filter", "")).lower().strip()
    apps = list_installed_applications()
    if filter_query:
        apps = [a for a in apps if filter_query in a["name"].lower()]
    return json.dumps(apps[:50], indent=2)


def _h_app_active_context(args: dict[str, Any]) -> str:
    from app.computer.watcher import get_app_watcher
    watcher = get_app_watcher()
    ctx, _ = watcher.poll_once()
    return json.dumps(ctx, indent=2)


def _h_app_focus_target(args: dict[str, Any]) -> str:
    from app.computer.watcher import get_app_watcher
    watcher = get_app_watcher()
    ok = watcher.focus_target_app()
    ctx = watcher.get_context()
    return json.dumps({"focused": ok, "target": ctx.get("target")}, indent=2)


# ==============================================================================
# Tool Definitions Catalog
# ==============================================================================

COMPUTER_TOOLS = [
    ToolDefinition(
        name="screen_shot",
        description="Capture a desktop screenshot. Args: path (optional), monitor (default 1).",
        level=PermissionLevel.L0_READ,
        parameters={"path": "optional str", "monitor": "optional int"},
        handler=_h_screen_shot,
    ),
    ToolDefinition(
        name="screen_monitors",
        description="Get geometry and count of attached desktop monitors.",
        level=PermissionLevel.L0_READ,
        parameters={},
        handler=_h_screen_monitors,
    ),
    ToolDefinition(
        name="window_list",
        description="List all open visible desktop application windows.",
        level=PermissionLevel.L0_READ,
        parameters={},
        handler=_h_window_list,
    ),
    ToolDefinition(
        name="window_active",
        description="Get title and PID of current active foreground window.",
        level=PermissionLevel.L0_READ,
        parameters={},
        handler=_h_window_active,
    ),
    ToolDefinition(
        name="window_focus",
        description="Bring a window to foreground by title substring or hwnd. Args: target.",
        level=PermissionLevel.L1_LOW_RISK,
        parameters={"target": "str or int"},
        handler=_h_window_focus,
        confirm_message="Focus an application window",
    ),
    ToolDefinition(
        name="window_close",
        description="Gracefully close a non-ROXI desktop window or Explorer folder. Args: target (title substring, hwnd, 'current', or 'folder').",
        level=PermissionLevel.L2_CONSEQUENTIAL,
        parameters={"target": "str or int (defaults to 'current')"},
        handler=_h_window_close,
        confirm_message="Close a desktop application window",
    ),
    ToolDefinition(
        name="window_minimize",
        description="Minimize a non-ROXI desktop window. Args: target (title substring, hwnd, 'current', or 'folder').",
        level=PermissionLevel.L1_LOW_RISK,
        parameters={"target": "optional str or int (defaults to 'current')"},
        handler=_h_window_minimize,
        confirm_message="Minimize an application window",
    ),
    ToolDefinition(
        name="window_maximize",
        description="Maximize a non-ROXI desktop window. Args: target (title substring, hwnd, 'current', or 'folder').",
        level=PermissionLevel.L1_LOW_RISK,
        parameters={"target": "optional str or int (defaults to 'current')"},
        handler=_h_window_maximize,
        confirm_message="Maximize an application window",
    ),
    ToolDefinition(
        name="app_launch",
        description="Launch a desktop application or open a file/folder. Args: app, args (optional).",
        level=PermissionLevel.L1_LOW_RISK,
        parameters={"app": "str", "args": "optional list[str]"},
        handler=_h_app_launch,
        confirm_message="Launch a desktop application",
    ),
    ToolDefinition(
        name="mouse_action",
        description="Execute mouse click or movement. Args: action=click|double_click|right_click|move, x, y, button.",
        level=PermissionLevel.L2_CONSEQUENTIAL,
        parameters={"action": "str", "x": "optional int", "y": "optional int", "button": "optional str"},
        handler=_h_mouse_action,
        confirm_message="Control the mouse cursor",
    ),
    ToolDefinition(
        name="mouse_scroll",
        description="Scroll mouse wheel. Args: clicks (positive for up, negative for down).",
        level=PermissionLevel.L1_LOW_RISK,
        parameters={"clicks": "int"},
        handler=_h_mouse_scroll,
        confirm_message="Scroll mouse wheel",
    ),
    ToolDefinition(
        name="mouse_drag",
        description="Drag mouse from coordinates to target coordinates. Args: to_x, to_y, from_x, from_y.",
        level=PermissionLevel.L2_CONSEQUENTIAL,
        parameters={"to_x": "int", "to_y": "int", "from_x": "optional int", "from_y": "optional int"},
        handler=_h_mouse_drag,
        confirm_message="Drag mouse cursor",
    ),
    ToolDefinition(
        name="keyboard_type",
        description="Type text into active application (credential/secret text strictly blocked). Args: text.",
        level=PermissionLevel.L2_CONSEQUENTIAL,
        parameters={"text": "str"},
        handler=_h_keyboard_type,
        confirm_message="Type text via keyboard",
    ),
    ToolDefinition(
        name="keyboard_press",
        description="Press a keyboard key (enter, tab, esc, space, backspace, etc.). Args: key.",
        level=PermissionLevel.L1_LOW_RISK,
        parameters={"key": "str"},
        handler=_h_keyboard_press,
        confirm_message="Press a keyboard key",
    ),
    ToolDefinition(
        name="keyboard_hotkey",
        description="Trigger keyboard shortcut combination. Args: keys (e.g. ['ctrl', 'c'] or 'ctrl+shift+p').",
        level=PermissionLevel.L2_CONSEQUENTIAL,
        parameters={"keys": "list[str] or str"},
        handler=_h_keyboard_hotkey,
        confirm_message="Trigger keyboard shortcut",
    ),
    ToolDefinition(
        name="system_telemetry",
        description="Get real-time CPU, RAM, Disk, and GPU load and temperature.",
        level=PermissionLevel.L0_READ,
        parameters={},
        handler=_h_system_telemetry,
    ),
    ToolDefinition(
        name="process_list",
        description="List running processes. Args: limit (default 20), sort_by (cpu|memory).",
        level=PermissionLevel.L0_READ,
        parameters={"limit": "optional int", "sort_by": "optional str"},
        handler=_h_process_list,
    ),
    ToolDefinition(
        name="process_kill",
        description="Terminate a running process by PID. Args: pid, force (optional).",
        level=PermissionLevel.L3_HIGH_RISK,
        parameters={"pid": "int", "force": "optional bool"},
        handler=_h_process_kill,
        confirm_message="Terminate a running system process",
    ),
    ToolDefinition(
        name="apps_installed",
        description="List registered installed Windows applications. Args: filter (optional substring).",
        level=PermissionLevel.L0_READ,
        parameters={"filter": "optional str"},
        handler=_h_apps_installed,
    ),
    ToolDefinition(
        name="app_active_context",
        description="Get active foreground Windows application context (process, title, category, suggested agent).",
        level=PermissionLevel.L0_READ,
        parameters={},
        handler=_h_app_active_context,
    ),
    ToolDefinition(
        name="app_focus_target",
        description="Restore focus to the last non-ROXI active foreground Windows application before sending input.",
        level=PermissionLevel.L1_LOW_RISK,
        parameters={},
        handler=_h_app_focus_target,
        confirm_message="Focus active target Windows application",
    ),
]


def register_computer_tools(reg: Any) -> None:
    """Register all computer control tools into the central ToolRegistry."""
    for tool in COMPUTER_TOOLS:
        reg.register(tool)
