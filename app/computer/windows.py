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


def _resolve_proc_name(pid: int) -> str:
    if not pid or pid <= 0:
        return ""
    try:
        import psutil
        return psutil.Process(pid).name()
    except Exception:
        return ""


def _is_dwm_cloaked(hwnd: int) -> bool:
    try:
        import ctypes
        cloaked = ctypes.c_int(0)
        hr = ctypes.windll.dwmapi.DwmGetWindowAttribute(
            ctypes.c_void_p(hwnd),
            14,  # DWMWA_CLOAKED
            ctypes.byref(cloaked),
            ctypes.sizeof(cloaked),
        )
        return hr == 0 and cloaked.value != 0
    except Exception:
        return False


def _is_roxi_or_shell_window(hwnd: int, title: str, process_name: str, class_name: str = "") -> bool:
    from app.computer.watcher import is_roxi_window
    if is_roxi_window(process_name, title):
        return True
    tl = (title or "").strip()
    cl = (class_name or "").strip()
    proc = (process_name or "").lower().strip()
    if tl in ("Program Manager", "Windows Input Experience", "Default IME", "MSCTFIME UI"):
        return True
    if cl in ("Progman", "WorkerW", "Shell_TrayWnd", "NotifyIconOverflowWindow"):
        return True
    if proc in ("textinputhost.exe", "shellexperiencehost.exe", "searchhost.exe", "startmenuexperiencehost.exe"):
        return True
    return False


def list_open_windows() -> list[dict[str, Any]]:
    """Enumerate visible desktop application windows in Z-order (topmost first)."""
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
                    try:
                        cls = win32gui.GetClassName(hwnd)
                    except Exception:
                        cls = ""
                    windows.append({
                        "hwnd": hwnd,
                        "title": title,
                        "pid": pid,
                        "process_name": _resolve_proc_name(pid),
                        "class_name": cls,
                        "rect": {"left": rect[0], "top": rect[1], "right": rect[2], "bottom": rect[3]},
                    })

        win32gui.EnumWindows(_enum_cb, None)
    except Exception as e:
        log.debug("Native win32 window enumeration returned: %s", e)

    return windows


def list_user_windows() -> list[dict[str, Any]]:
    """Enumerate visible, non-cloaked, non-ROXI interactive user windows (Z-order topmost first)."""
    out: list[dict[str, Any]] = []
    for w in list_open_windows():
        hwnd = w["hwnd"]
        if _is_dwm_cloaked(hwnd):
            continue
        r = w.get("rect") or {}
        if (r.get("right", 0) - r.get("left", 0)) < 40 or (r.get("bottom", 0) - r.get("top", 0)) < 40:
            continue
        if _is_roxi_or_shell_window(hwnd, w["title"], w.get("process_name", ""), w.get("class_name", "")):
            continue
        out.append(w)
    return out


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
            try:
                cls = win32gui.GetClassName(hwnd)
            except Exception:
                cls = ""
            return {
                "hwnd": hwnd,
                "title": title,
                "pid": pid,
                "process_name": _resolve_proc_name(pid),
                "class_name": cls,
                "rect": {"left": rect[0], "top": rect[1], "right": rect[2], "bottom": rect[3]},
            }
    except Exception as e:
        log.debug("Get active window failed: %s", e)
    return None


def get_target_non_roxi_window(prefer_folder: bool = False) -> dict[str, Any] | None:
    """Resolve the active/topmost non-ROXI desktop window or Explorer folder cleanly."""
    try:
        import win32gui
    except Exception:
        return None

    user_wins = list_user_windows()

    if prefer_folder:
        for w in user_wins:
            cls = (w.get("class_name") or "").lower()
            proc = (w.get("process_name") or "").lower()
            if cls in ("cabinetwclass", "explorewclass") or proc == "explorer.exe":
                return w

    fg = get_active_window()
    if fg and fg.get("hwnd"):
        hwnd = fg["hwnd"]
        if (
            fg.get("title")
            and not _is_roxi_or_shell_window(hwnd, fg.get("title", ""), fg.get("process_name", ""), fg.get("class_name", ""))
        ):
            return fg

    # Next check watcher's recorded last non-ROXI target window if still open
    try:
        from app.computer.watcher import get_app_watcher
        watcher = get_app_watcher()
        t_app = watcher.target_app
        if t_app and t_app.hwnd and win32gui.IsWindow(t_app.hwnd) and win32gui.IsWindowVisible(t_app.hwnd):
            if not _is_roxi_or_shell_window(t_app.hwnd, t_app.title, t_app.process_name, ""):
                return {
                    "hwnd": t_app.hwnd,
                    "title": t_app.title,
                    "pid": t_app.pid,
                    "process_name": t_app.process_name,
                    "class_name": "",
                    "rect": t_app.rect or {},
                }
    except Exception:
        pass

    # Fallback: topmost visible non-ROXI user window in Z-order
    return user_wins[0] if user_wins else None


def _resolve_target_hwnd(title_or_hwnd: str | int | None) -> tuple[int | None, str]:
    """Resolve an explicit hwnd, title substring, or 'current'/'folder' alias (never ROXI)."""
    import win32gui
    import win32process

    current_aliases = {
        "", "current", "active", "this", "this window", "current window",
        "active window", "the current window", "folder", "current folder",
        "this folder", "open folder", "current open folder", "the current open folder",
    }

    if isinstance(title_or_hwnd, int):
        try:
            title = win32gui.GetWindowText(title_or_hwnd).strip()
            _, pid = win32process.GetWindowThreadProcessId(title_or_hwnd)
            proc = _resolve_proc_name(pid)
            from app.computer.watcher import is_roxi_window
            if is_roxi_window(proc, title):
                log.warning("Refused targeting ROXI own window hwnd=%s (%s)", title_or_hwnd, title)
                return None, title
            return title_or_hwnd, title or str(title_or_hwnd)
        except Exception:
            return title_or_hwnd, str(title_or_hwnd)

    raw = str(title_or_hwnd or "").strip()
    low = raw.lower()
    if low in current_aliases:
        target = get_target_non_roxi_window(prefer_folder=("folder" in low))
        if target:
            return int(target["hwnd"]), str(target.get("title") or target.get("process_name") or "Window")
        return None, ""

    # Match user windows first by title or process name (never targeting ROXI)
    for win in list_user_windows():
        if low in win["title"].lower() or low in (win.get("process_name") or "").lower():
            return int(win["hwnd"]), win["title"]

    # Special alias matching Explorer folders
    if "folder" in low or "explorer" in low:
        target = get_target_non_roxi_window(prefer_folder=True)
        if target:
            return int(target["hwnd"]), str(target.get("title") or "Folder")

    return None, ""


def focus_window(title_or_hwnd: str | int | None = "current") -> bool:
    """Bring a non-ROXI window to the foreground by title substring, alias, or hwnd."""
    try:
        import win32gui
        import win32con

        target_hwnd, _ = _resolve_target_hwnd(title_or_hwnd)
        if target_hwnd:
            win32gui.ShowWindow(target_hwnd, win32con.SW_RESTORE)
            win32gui.SetForegroundWindow(target_hwnd)
            log.info("Focused window hwnd=%s", target_hwnd)
            return True
    except Exception as e:
        log.error("Failed to focus window '%s': %s", title_or_hwnd, e)
    return False


def minimize_window(title_or_hwnd: str | int | None = "current") -> bool:
    """Minimize a non-ROXI window by title substring, 'current', 'folder', or hwnd."""
    try:
        import win32gui
        import win32con

        target_hwnd, title = _resolve_target_hwnd(title_or_hwnd)
        if target_hwnd:
            win32gui.ShowWindow(target_hwnd, win32con.SW_MINIMIZE)
            log.info("Minimized window hwnd=%s (%s)", target_hwnd, title)
            return True
    except Exception as e:
        log.error("Failed to minimize window '%s': %s", title_or_hwnd, e)
    return False


def maximize_window(title_or_hwnd: str | int | None = "current") -> bool:
    """Maximize a non-ROXI window by title substring, 'current', 'folder', or hwnd."""
    try:
        import win32gui
        import win32con

        target_hwnd, title = _resolve_target_hwnd(title_or_hwnd)
        if target_hwnd:
            win32gui.ShowWindow(target_hwnd, win32con.SW_MAXIMIZE)
            log.info("Maximized window hwnd=%s (%s)", target_hwnd, title)
            return True
    except Exception as e:
        log.error("Failed to maximize window '%s': %s", title_or_hwnd, e)
    return False


def close_window(title_or_hwnd: str | int | None = "current") -> bool:
    """Close a non-ROXI window gracefully via WM_CLOSE (never closes ROXI itself)."""
    try:
        import time as _time
        import win32gui
        import win32con

        target_hwnd, title = _resolve_target_hwnd(title_or_hwnd)
        if target_hwnd:
            win32gui.PostMessage(target_hwnd, win32con.WM_CLOSE, 0, 0)
            log.info("Posted WM_CLOSE to hwnd=%s (%s)", target_hwnd, title)
            # Wait up to 1.5s so modern WinUI3 / Explorer windows finish teardown before returning
            for i in range(30):
                if not win32gui.IsWindow(target_hwnd) or not win32gui.IsWindowVisible(target_hwnd):
                    return True
                if i == 10:
                    try:
                        win32gui.PostMessage(target_hwnd, win32con.WM_SYSCOMMAND, win32con.SC_CLOSE, 0)
                    except Exception:
                        pass
                _time.sleep(0.05)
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
    """Launch a desktop application or open a file/folder safely (without shell=True)."""
    target = app_name_or_path.strip()
    cmd_args = [str(a) for a in (args or [])]

    if not target or any(ch in target for ch in ("&", "|", ";", ">", "<", "`", "\n", "\r", "$(")):
        return {"status": "ERROR", "message": "Rejected potentially unsafe application command string."}

    # Check if target is a local folder or document
    expanded_path = os.path.expandvars(target)
    if os.path.exists(expanded_path):
        try:
            os.startfile(expanded_path)
            log.info("Opened path via os.startfile: %s", expanded_path)
            return {"status": "SUCCESS", "message": f"Opened {expanded_path}"}
        except Exception as e:
            return {"status": "ERROR", "message": f"Failed to open {expanded_path}: {e}"}

    # Locate executable explicitly (zero shell=True command execution)
    exe_path = find_app_path(target) or target

    try:
        full_cmd = [exe_path] + cmd_args
        proc = subprocess.Popen(
            full_cmd,
            shell=False,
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
