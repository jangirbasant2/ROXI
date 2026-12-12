"""Active Windows Application Awareness Watcher for ROXI.

Tracks the current Windows foreground window (HWND, process name, title, bounds)
while preserving the last non-ROXI window (`target_app`) so clicking ROXI's floating
notch/bubble never erases context of the user's active application.
"""
from __future__ import annotations

import os
import time
from dataclasses import asdict, dataclass
from typing import Any

from app.core.logger import get_logger

log = get_logger("computer.watcher")

_PROCESS_CATEGORIES: dict[str, str] = {
    # IDEs & Editors
    "code.exe": "coding",
    "devenv.exe": "coding",
    "pycharm64.exe": "coding",
    "idea64.exe": "coding",
    "cursor.exe": "coding",
    "windsurf.exe": "coding",
    "antigravity.exe": "coding",
    "sublime_text.exe": "coding",
    "notepad++.exe": "coding",
    "notepad.exe": "coding",
    # Browsers
    "chrome.exe": "browser",
    "msedge.exe": "browser",
    "firefox.exe": "browser",
    "brave.exe": "browser",
    "opera.exe": "browser",
    # CAD / Engineering / Simulation
    "acad.exe": "engineering",
    "sldworks.exe": "engineering",
    "matlab.exe": "engineering",
    "ansysfw.exe": "engineering",
    "inventor.exe": "engineering",
    "fusion360.exe": "engineering",
    # Documents & Study
    "acrord32.exe": "study_docs",
    "acrobat.exe": "study_docs",
    "sumatrapdf.exe": "study_docs",
    "winword.exe": "study_docs",
    "powerpnt.exe": "study_docs",
    "excel.exe": "study_docs",
    "obsidian.exe": "study_docs",
    "notion.exe": "study_docs",
    # Terminals
    "windowsterminal.exe": "terminal",
    "wt.exe": "terminal",
    "powershell.exe": "terminal",
    "pwsh.exe": "terminal",
    "cmd.exe": "terminal",
    # File Management
    "explorer.exe": "files",
    # Comms & Media
    "telegram.exe": "comms",
    "discord.exe": "comms",
    "spotify.exe": "media",
    "vlc.exe": "media",
}

_CATEGORY_TO_AGENT: dict[str, str] = {
    "coding": "jarvis_dev",
    "engineering": "jarvis_dev",
    "study_docs": "athena",
    "browser": "friday",
    "terminal": "jarvis_dev",
    "files": "friday",
    "comms": "roxi",
    "media": "friday",
    "general": "roxi",
}


def classify_app(process_name: str, title: str = "") -> str:
    """Classify an active application into a lightweight semantic category."""
    proc = (process_name or "").lower().strip()
    if proc in _PROCESS_CATEGORIES:
        cat = _PROCESS_CATEGORIES[proc]
        # Refine browser category when reading PDF/docs/coding portals
        if cat == "browser" and title:
            tl = title.lower()
            if any(k in tl for k in (".pdf", "nptel", "gate", "syllabus", "wikipedia", "docs.python", "stackoverflow", "github")):
                return "study_docs" if any(x in tl for x in (".pdf", "nptel", "gate", "syllabus")) else "coding"
        return cat

    tl = (title or "").lower()
    if any(k in tl for k in ("visual studio code", "vscode", "github", ".py", ".js", ".rs")):
        return "coding"
    if any(k in tl for k in ("autocad", "solidworks", "matlab", "ansys")):
        return "engineering"
    if any(k in tl for k in (".pdf", "lecture", "notes", "powerpoint", "word")):
        return "study_docs"
    if any(k in tl for k in ("powershell", "command prompt", "terminal")):
        return "terminal"
    return "general"


def is_roxi_window(process_name: str, title: str) -> bool:
    """Detect whether the foreground window belongs to ROXI itself."""
    proc = (process_name or "").lower().strip()
    tl = (title or "").strip().lower()
    if proc in ("roxi.exe", "roxi"):
        return True
    if tl in ("roxi", "roxi bot", "roxi settings", "roxi floating bot", "roxi cursor"):
        return True
    return False


def _resolve_process_name(pid: int) -> str:
    if not pid or pid <= 0:
        return ""
    try:
        import psutil
        return psutil.Process(pid).name()
    except Exception:
        return ""


@dataclass
class ForegroundAppInfo:
    hwnd: int = 0
    pid: int = 0
    process_name: str = ""
    title: str = ""
    category: str = "general"
    suggested_agent: str = "roxi"
    rect: dict[str, int] | None = None
    is_self: bool = False
    timestamp: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class ForegroundAppWatcher:
    """Tracks foreground Windows applications and preserves last non-ROXI target."""

    def __init__(self) -> None:
        self.enabled: bool = True
        self._last_signature: tuple[int, str, str] | None = None
        self.current: ForegroundAppInfo = ForegroundAppInfo(timestamp=time.time())
        self.target_app: ForegroundAppInfo | None = None

    def set_enabled(self, enabled: bool) -> bool:
        self.enabled = bool(enabled)
        log.info("App-awareness watcher enabled=%s", self.enabled)
        return self.enabled

    def read_foreground_raw(self) -> dict[str, Any] | None:
        """Read current foreground HWND metadata on Windows."""
        from app.computer.windows import get_active_window
        return get_active_window()

    def poll_once(self) -> tuple[dict[str, Any], bool]:
        """Inspect current foreground window once.

        Returns (context_payload, changed_flag).
        """
        if not self.enabled:
            return self.get_context(), False

        raw = self.read_foreground_raw()
        if not raw:
            return self.get_context(), False

        hwnd = int(raw.get("hwnd", 0) or 0)
        pid = int(raw.get("pid", 0) or 0)
        title = str(raw.get("title", "") or "").strip()
        proc = str(raw.get("process_name") or _resolve_process_name(pid) or "").strip()
        rect = raw.get("rect")

        self_flag = is_roxi_window(proc, title)
        category = classify_app(proc, title) if not self_flag else (
            self.target_app.category if self.target_app else "general"
        )
        suggested = _CATEGORY_TO_AGENT.get(category, "roxi")

        info = ForegroundAppInfo(
            hwnd=hwnd,
            pid=pid,
            process_name=proc,
            title=title,
            category=category,
            suggested_agent=suggested,
            rect=rect,
            is_self=self_flag,
            timestamp=time.time(),
        )
        self.current = info

        if not self_flag and (proc or title):
            self.target_app = info

        effective = self.target_app or info
        sig = (effective.hwnd, effective.process_name, effective.title)
        changed = sig != self._last_signature
        if changed:
            self._last_signature = sig

        return self.get_context(), changed

    def get_context(self) -> dict[str, Any]:
        """Return merged context preferring last non-ROXI target window."""
        target = self.target_app or self.current
        return {
            "enabled": self.enabled,
            "current": self.current.to_dict(),
            "target": target.to_dict(),
            "process_name": target.process_name,
            "title": target.title,
            "category": target.category,
            "suggested_agent": target.suggested_agent,
            "hwnd": target.hwnd,
        }

    def focus_target_app(self) -> bool:
        """Restore focus to the last non-ROXI target window before dispatching actions."""
        if not self.target_app or not self.target_app.hwnd:
            return False
        from app.computer.windows import focus_window
        return focus_window(self.target_app.hwnd)


_watcher_singleton: ForegroundAppWatcher | None = None


def get_app_watcher() -> ForegroundAppWatcher:
    global _watcher_singleton
    if _watcher_singleton is None:
        _watcher_singleton = ForegroundAppWatcher()
    return _watcher_singleton
