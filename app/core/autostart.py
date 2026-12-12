"""Windows User-Space Auto-Start & Bot Workstation Settings Manager.

Manages clean Windows login startup via HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run
(requires zero administrator elevation, triggers zero UAC/Defender heuristics)
and persists compact bot/notch preferences in `data/bot_settings.json`.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

from app.core.config import PROJECT_ROOT
from app.core.logger import get_logger

log = get_logger("core.autostart")

RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_VALUE_NAME = "ROXI"
SETTINGS_FILE = PROJECT_ROOT / "data" / "bot_settings.json"

DEFAULT_BOT_SETTINGS: dict[str, Any] = {
    "layout_mode": "notch",       # "notch" | "float"
    "active_agent": "roxi",       # "roxi" (Auto) | "atlas" | "jarvis_dev" | "athena" | "nova" | "friday"
    "intel_mode": "fast",         # "fast" | "accurate"
    "voice_enabled": True,
    "app_awareness": True,
    "desktop_mode": False,
    "position_locked": False,
    "window_x": None,
    "window_y": None,
    "proactive_career": True,
    "autostart": False,
    "local_trust_mode": True,
}


def resolve_launch_command(project_root: Path | None = None) -> str:
    """Resolve the cleanest silent executable launch command for Windows boot."""
    root = project_root or PROJECT_ROOT
    release_exe = root / "src-tauri" / "target" / "x86_64-pc-windows-gnu" / "release" / "roxi.exe"
    if release_exe.is_file():
        return f'"{release_exe}"'

    py_dir = Path(sys.executable).parent
    pythonw = py_dir / "pythonw.exe"
    py_bin = pythonw if pythonw.is_file() else Path(sys.executable)
    main_py = root / "main.py"
    return f'"{py_bin}" "{main_py}" --serve websocket'


def is_autostart_enabled(reg_path: str = RUN_REG_PATH, value_name: str = APP_VALUE_NAME) -> bool:
    """Check whether Windows HKCU Run contains the ROXI startup entry."""
    if os.name != "nt":
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, reg_path, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, value_name)
            return bool(str(val).strip())
    except FileNotFoundError:
        return False
    except Exception as exc:
        log.debug("Registry read autostart skipped: %s", exc)
        return False


def set_autostart(
    enabled: bool,
    command: str | None = None,
    reg_path: str = RUN_REG_PATH,
    value_name: str = APP_VALUE_NAME,
) -> dict[str, Any]:
    """Enable or disable clean user-space Windows boot auto-start."""
    if os.name != "nt":
        return {"status": "UNSUPPORTED", "enabled": False, "message": "Windows only."}

    import winreg
    try:
        if enabled:
            launch_cmd = command or resolve_launch_command()
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, reg_path, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, value_name, 0, winreg.REG_SZ, launch_cmd)
            log.info("Enabled Windows HKCU Run auto-start: %s", launch_cmd)
            return {"status": "ENABLED", "enabled": True, "command": launch_cmd}

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, reg_path, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, value_name)
        except FileNotFoundError:
            pass
        log.info("Disabled Windows HKCU Run auto-start.")
        return {"status": "DISABLED", "enabled": False}
    except Exception as exc:
        log.error("Failed updating autostart registry: %s", exc)
        return {"status": "ERROR", "enabled": is_autostart_enabled(reg_path, value_name), "error": str(exc)}


def load_bot_settings(path: Path | str | None = None) -> dict[str, Any]:
    """Load persisted floating bot settings merged with defaults."""
    cfg_path = Path(path) if path else SETTINGS_FILE
    merged = dict(DEFAULT_BOT_SETTINGS)
    if cfg_path.is_file():
        try:
            raw = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                merged.update(raw)
        except Exception as exc:
            log.warning("Could not parse bot_settings.json: %s", exc)
    merged["autostart"] = is_autostart_enabled()
    return merged


def save_bot_settings(patch: dict[str, Any], path: Path | str | None = None, sync_registry: bool = True) -> dict[str, Any]:
    """Merge settings patch, optionally apply OS auto-start change, and persist."""
    cfg_path = Path(path) if path else SETTINGS_FILE
    current = load_bot_settings(cfg_path)
    for key, val in (patch or {}).items():
        if key in DEFAULT_BOT_SETTINGS:
            current[key] = val

    if sync_registry and "autostart" in (patch or {}):
        res = set_autostart(bool(patch["autostart"]))
        current["autostart"] = bool(res.get("enabled", False))

    try:
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        cfg_path.write_text(json.dumps(current, indent=2), encoding="utf-8")
    except Exception as exc:
        log.error("Failed writing bot_settings.json: %s", exc)
    return current
