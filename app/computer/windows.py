"""Windows & Application Management for ROXI Computer Control.
Discovers windows, manages application lifecycles, and launches native desktop tools.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import winreg
from pathlib import Path
from typing import Any

from app.core.logger import get_logger

log = get_logger("computer.windows")

# Standard application binary mapping on Windows
KNOWN_APP_BINARIES: dict[str, list[str]] = {
    "chrome": ["chrome.exe", r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"],
    "edge": ["msedge.exe", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"],
    "firefox": ["firefox.exe", r"C:\Program Files\Mozilla Firefox\firefox.exe"],
    "code": ["code.cmd", "code.exe", r"C:\Users\%USERNAME%\AppData\Local\Programs\Microsoft VS Code\Code.exe"],
    "notepad": ["notepad.exe"],
    "explorer": ["explorer.exe"],
    "powershell": ["powershell.exe"],
    "terminal": ["wt.exe", "powershell.exe"],
    "calculator": ["calc.exe"],
    "paint": ["mspaint.exe"],
    "cmd": ["cmd.exe"],
}


def list_open_windows() -> list[dict[str, Any]]:
    """Enumerate visible desktop application windows."""
    windows: list[dict[str, Any]] = []
    try:
        import win32gui
        import win32process

        def _enum_cb(hwnd: int, _: Any) -> None:
            if win32gui.IsWindowVisible(hwnd):
                title = win32gui.GetWindowText(hwnd).strip()
                if title:
                    rect = win32gui.GetWindowRect(hwnd)
                    _, pid = win32process.GetWindowThreadProcessId(hwnd)
                    windows.append({
                        "hwnd": hwnd,
                        "title": title,
                        "pid": pid,
                        "rect": {"left": rect[0], "top": rect[1], "right": rect[2], "bottom": rect[3]},
                    })

        win32gui.EnumWindows(_enum_cb, None)
    except Exception as e:
        log.debug("Native win32 window enumeration returned: %s", e)

    return windows


def get_active_window() -> dict[str, Any] | None:
    """Return title, hwnd, and PID of the current foreground window."""
    try:
        import win32gui
        import win32process
        hwnd = win32gui.GetForegroundWindow()
        if hwnd:
            title = win32gui.GetWindowText(hwnd).strip()
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            rect = win32gui.GetWindowRect(hwnd)
            return {
                "hwnd": hwnd,
                "title": title,
                "pid": pid,
                "rect": {"left": rect[0], "top": rect[1], "right": rect[2], "bottom": rect[3]},
            }
    except Exception as e:
        log.debug("Get active window failed: %s", e)
    return None


def focus_window(title_or_hwnd: str | int) -> bool:
    """Bring a window to the foreground by title substring or hwnd."""
    try:
        import win32gui
        import win32con

        target_hwnd = None
        if isinstance(title_or_hwnd, int):
            target_hwnd = title_or_hwnd
        else:
            search_str = str(title_or_hwnd).lower()
            for win in list_open_windows():
                if search_str in win["title"].lower():
                    target_hwnd = win["hwnd"]
                    break

        if target_hwnd:
            win32gui.ShowWindow(target_hwnd, win32con.SW_RESTORE)
            win32gui.SetForegroundWindow(target_hwnd)
            log.info("Focused window hwnd=%s", target_hwnd)
            return True
    except Exception as e:
        log.error("Failed to focus window '%s': %s", title_or_hwnd, e)
    return False


def close_window(title_or_hwnd: str | int) -> bool:
    """Close a window gracefully via WM_CLOSE."""
    try:
        import win32gui
        import win32con

        target_hwnd = None
        if isinstance(title_or_hwnd, int):
            target_hwnd = title_or_hwnd
        else:
            search_str = str(title_or_hwnd).lower()
            for win in list_open_windows():
                if search_str in win["title"].lower():
                    target_hwnd = win["hwnd"]
                    break

        if target_hwnd:
            win32gui.PostMessage(target_hwnd, win32con.WM_CLOSE, 0, 0)
            log.info("Posted WM_CLOSE to hwnd=%s", target_hwnd)
            return True
    except Exception as e:
        log.error("Failed to close window '%s': %s", title_or_hwnd, e)
    return False


def find_app_path(app_name: str) -> str | None:
    """Find executable path for an application name via PATH, App Paths registry, or heuristics."""
    clean_name = app_name.lower().strip()

    # 1. Check known binary table
    if clean_name in KNOWN_APP_BINARIES:
        for candidate in KNOWN_APP_BINARIES[clean_name]:
            expanded = os.path.expandvars(candidate)
            if shutil.which(candidate) or os.path.isfile(expanded):
                return shutil.which(candidate) or expanded

    # 2. Check PATH directly
    which_path = shutil.which(clean_name) or shutil.which(f"{clean_name}.exe")
    if which_path:
        return which_path

    # 3. Query Windows App Paths Registry
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        app_paths_key = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"
        try:
            with winreg.OpenKey(root, app_paths_key) as key:
                for sub in [clean_name, f"{clean_name}.exe"]:
                    try:
                        with winreg.OpenKey(key, sub) as skey:
                            val, _ = winreg.QueryValueEx(skey, "")
                            if val and os.path.exists(val):
                                return val
                    except Exception:
                        pass
        except Exception:
            pass

    return None


def launch_application(app_name_or_path: str, args: list[str] | None = None) -> dict[str, Any]:
    """Launch a desktop application or open a file/folder."""
    target = app_name_or_path.strip()
    cmd_args = args or []

    # Check if target is a local folder or document
    expanded_path = os.path.expandvars(target)
    if os.path.exists(expanded_path):
        try:
            os.startfile(expanded_path)
            log.info("Opened path via os.startfile: %s", expanded_path)
            return {"status": "SUCCESS", "message": f"Opened {expanded_path}"}
        except Exception as e:
            return {"status": "ERROR", "message": f"Failed to open {expanded_path}: {e}"}

    # Locate executable
    exe_path = find_app_path(target) or target

    try:
        # Launch detached from current process
        full_cmd = [exe_path] + cmd_args
        proc = subprocess.Popen(
            full_cmd,
            shell=True if not os.path.isabs(exe_path) else False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            creationflags=subprocess.DETACHED_PROCESS if os.name == "nt" else 0,
        )
        log.info("Launched application %s (PID: %s)", exe_path, proc.pid)
        return {
            "status": "SUCCESS",
            "app": target,
            "executable": exe_path,
            "pid": proc.pid,
            "message": f"Launched {target} successfully (PID {proc.pid})",
        }
    except Exception as e:
        log.error("Failed to launch application %s: %s", target, e)
        return {"status": "ERROR", "message": f"Failed to launch {target}: {e}"}
