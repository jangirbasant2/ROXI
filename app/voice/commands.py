"""Natural Language Voice Command & Computer Control Dispatcher for ROXI.
Translates spoken user instructions into verified desktop, browser, window, and file actions
with conversational reference resolution ("this tab", "first video", "open it").
"""
from __future__ import annotations

import os
import re
import urllib.parse
from pathlib import Path
from typing import Any

from app.browser.actions import click_element, close_session, navigate_to, take_screenshot
from app.computer.screen import capture_screen
from app.computer.system import get_hardware_telemetry
from app.computer.windows import (
    close_window,
    find_app_path,
    focus_window,
    get_active_window,
    get_target_non_roxi_window,
    launch_application,
    list_user_windows,
    maximize_window,
    minimize_window,
)
from app.core.config import PROJECT_ROOT
from app.core.logger import get_logger

log = get_logger("voice.commands")

# Known application names mapped to launch names
APP_ALIASES = {
    "chrome": "chrome",
    "google chrome": "chrome",
    "browser": "chrome",
    "edge": "edge",
    "microsoft edge": "edge",
    "vs code": "code",
    "visual studio code": "code",
    "vscode": "code",
    "code": "code",
    "notepad": "notepad",
    "calculator": "calc",
    "calc": "calc",
    "paint": "mspaint",
    "terminal": "terminal",
    "powershell": "powershell",
    "explorer": "explorer",
    "file explorer": "explorer",
}


class VoiceCommandDispatcher:
    """Classifies spoken utterances and executes verified computer actions."""

    def __init__(self) -> None:
        self.last_search_query: str = ""
        self.last_found_file: Path | None = None
        self.last_opened_app: str = ""

    def is_computer_command(self, text: str) -> bool:
        """Determines if the utterance is a computer/browser instruction."""
        t = text.lower().strip()

        # Command trigger patterns
        triggers = [
            r"^(?:please\s+|can\s+you\s+|could\s+you\s+)?(?:open|launch|start|run)\s+",
            r"\b(?:close|shut|exit)\s+(?:the\s+|this\s+|my\s+)?(?:(?:current|active|front|top|open)\s+)*(?:tab|window|folder|app|application)\b",
            r"^(?:please\s+|can\s+you\s+)?(?:close|shut)\s+(?:the\s+)?(?:chrome|edge|notepad|explorer|calculator|calc|paint|vscode|vs\s+code|code|terminal|powershell)\b",
            r"\b(?:minimize|minimise|maximize|maximise|restore)\s+(?:the\s+|this\s+|my\s+)?(?:(?:current|active|front|top|open)\s+)*(?:window|folder|app|application|[a-z0-9._-]+)\b",
            r"^(?:please\s+)?(?:switch\s+to|focus(?:\s+on)?|bring\s+up)\s+",
            r"\b(?:list|show|what\s+are)\s+(?:the\s+)?(?:open\s+windows|windows\s+open|active\s+window|current\s+window)\b",
            r"^(?:please\s+)?search\s+(?:for\s+|youtube\s+|google\s+)?",
            r"^(?:please\s+)?go\s+to\s+",
            r"^(?:please\s+)?play\s+(?:the\s+)?(?:first|second|next)?\s*(?:video|song)",
            r"\btake\s+(?:a\s+)?screenshot\b",
            r"^(?:please\s+)?find\s+(?:my\s+)?(?:file|report|document|code|notes)",
            r"^open\s+it\b",
            r"^close\s+it\b",
        ]
        return any(re.search(pat, t) for pat in triggers)

    def execute_voice_command(self, text: str) -> dict[str, Any] | None:
        """Parse natural language command and execute corresponding desktop or browser action.
        
        Returns dict with status, speech_reply, verified, and action_type if matched, or None.
        """
        from app.security.gateway import get_security_gateway
        gw = get_security_gateway()
        if gw.is_emergency_stop_active:
            return {
                "action": "blocked",
                "speech": "Blocked: Emergency stop is active.",
                "verified": False,
            }

        t = text.lower().strip()
        t = re.sub(r"^(?:hey\s+|ok\s+)?roxi[,.\s]*", "", t).strip()

        # 1. Screenshot command
        if re.search(r"\b(?:take\s+(?:a\s+)?screenshot|capture\s+screen)\b", t):
            shot_path = capture_screen()
            verified = shot_path.exists()
            return {
                "action": "screenshot",
                "speech": "Screenshot captured.",
                "verified": verified,
                "detail": str(shot_path),
            }

        # 2. Close Tab / Window / Folder / Specific App (executes directly; NEVER tells user to press Alt+F4)
        if re.search(r"\bclose\s+(?:the\s+|this\s+)?tab\b", t):
            from app.computer.input import keyboard_hotkey
            keyboard_hotkey("ctrl", "w")
            return {
                "action": "close_tab",
                "tool": "keyboard_hotkey",
                "speech": "Closed the active tab.",
                "verified": True,
            }

        if re.search(
            r"\b(?:close|shut|exit)\s+(?:the\s+|this\s+|my\s+)?(?:(?:current|active|front|top|open)\s+)*(?:window|folder|app|application)\b",
            t,
        ) or t in ("close it",):
            prefer_folder = "folder" in t
            target = get_target_non_roxi_window(prefer_folder=prefer_folder)
            if target and target.get("hwnd"):
                title = target.get("title") or target.get("process_name") or ("folder" if prefer_folder else "window")
                closed = close_window(int(target["hwnd"]))
                return {
                    "action": "close_window",
                    "tool": "window_close",
                    "target_hwnd": int(target["hwnd"]),
                    "target_title": title,
                    "speech": f"Closed '{title[:40]}'." if closed else f"Attempted closing '{title[:40]}', but it is still open.",
                    "verified": closed,
                }
            return {
                "action": "close_window",
                "tool": "window_close",
                "speech": "No non-ROXI open folder or window was found to close." if prefer_folder else "No active non-ROXI window was found to close.",
                "verified": False,
            }

        close_named = re.search(
            r"^\s*(?:please\s+|can\s+you\s+)?(?:close|shut)\s+(?:the\s+)?(chrome|edge|notepad|explorer|calculator|calc|paint|vscode|vs\s+code|code|terminal|powershell)\b",
            t,
        )
        if close_named:
            app_key = APP_ALIASES.get(close_named.group(1).strip(), close_named.group(1).strip())
            closed = close_window(app_key)
            return {
                "action": "close_window",
                "tool": "window_close",
                "speech": f"Closed {app_key}." if closed else f"Could not find an open {app_key} window.",
                "verified": closed,
            }

        if re.search(r"\b(?:minimize|minimise)\s+(?:the\s+|this\s+|my\s+)?(?:(?:current|active|front|top|open)\s+)*(?:window|folder|app|application)?", t):
            prefer_folder = "folder" in t
            target = get_target_non_roxi_window(prefer_folder=prefer_folder)
            if target and target.get("hwnd"):
                ok = minimize_window(int(target["hwnd"]))
                return {"action": "minimize_window", "tool": "window_minimize", "speech": f"Minimized '{target['title'][:40]}'.", "verified": ok}
            return {"action": "minimize_window", "tool": "window_minimize", "speech": "No window found to minimize.", "verified": False}

        if re.search(r"\b(?:maximize|maximise)\s+(?:the\s+|this\s+|my\s+)?(?:(?:current|active|front|top|open)\s+)*(?:window|folder|app|application)?", t):
            prefer_folder = "folder" in t
            target = get_target_non_roxi_window(prefer_folder=prefer_folder)
            if target and target.get("hwnd"):
                ok = maximize_window(int(target["hwnd"]))
                return {"action": "maximize_window", "tool": "window_maximize", "speech": f"Maximized '{target['title'][:40]}'.", "verified": ok}
            return {"action": "maximize_window", "tool": "window_maximize", "speech": "No window found to maximize.", "verified": False}

        focus_m = re.search(r"^\s*(?:please\s+)?(?:switch\s+to|focus(?:\s+on)?|bring\s+up)\s+(?:the\s+)?(.+)", t)
        if focus_m:
            raw_target = focus_m.group(1).strip()
            ok = focus_window(raw_target)
            return {
                "action": "focus_window",
                "tool": "window_focus",
                "speech": f"Focused {raw_target}." if ok else f"Could not find open window '{raw_target}'.",
                "verified": ok,
            }

        if re.search(r"\b(?:list|show|what\s+are)\s+(?:the\s+)?(?:open\s+windows|windows\s+open)\b", t):
            wins = list_user_windows()
            titles = [w["title"] for w in wins[:6]]
            speech = f"Open windows ({len(wins)}): {', '.join(titles)}." if wins else "No non-ROXI user windows are open."
            return {"action": "window_list", "tool": "window_list", "speech": speech, "verified": True}

        # 3. New Tab
        if re.search(r"\b(?:open\s+(?:a\s+)?new\s+tab|new\s+tab)\b", t):
            from app.computer.input import keyboard_hotkey
            keyboard_hotkey("ctrl", "t")
            return {
                "action": "new_tab",
                "speech": "Done.",
                "verified": True,
            }

        # 4. YouTube Video Search & Play: "Open YouTube and play the first video about thermodynamics"
        yt_play_match = re.search(r"(?:open\s+youtube\s+and\s+play|search\s+youtube\s+for|play\s+the\s+first\s+video\s+about)\s+(.+)", t)
        if yt_play_match:
            query = yt_play_match.group(1).strip()
            # Clean "the first video about", "tutorials", etc.
            query = re.sub(r"^(?:the\s+first\s+video\s+(?:about|on)\s+)", "", query)
            encoded = urllib.parse.quote(query)
            target_url = f"https://www.youtube.com/results?search_query={encoded}"
            log.info("Opening YouTube search: %s", target_url)
            
            # Navigate browser or launch
            nav_res = navigate_to(target_url)
            self.last_search_query = query
            
            # Click first video if available
            try:
                # Video link selector on YouTube desktop search
                click_element("ytd-video-renderer a#video-title, #video-title", timeout_ms=3000)
                speech = f"Playing the first video for {query}."
            except Exception:
                speech = f"Opened YouTube search for {query}."

            return {
                "action": "youtube_search_play",
                "speech": speech,
                "verified": nav_res.get("status") == "SUCCESS",
                "query": query,
            }

        # 5. Open First / Second Video or Result: "Open the first video", "Open the second result"
        ordinal_match = re.search(r"open\s+(?:the\s+)?(first|second|third|1st|2nd|3rd)\s+(?:video|result|link)", t)
        if ordinal_match:
            ordinal = ordinal_match.group(1).lower()
            idx = 1 if ordinal in ("first", "1st") else 2 if ordinal in ("second", "2nd") else 3
            try:
                selector = f"ytd-video-renderer:nth-of-type({idx}) a#video-title, a#video-title"
                click_element(selector, timeout_ms=3000)
                return {
                    "action": "open_ordinal_result",
                    "speech": f"Opening result number {idx}.",
                    "verified": True,
                }
            except Exception as click_err:
                log.warning("Could not click ordinal result %d: %s", idx, click_err)
                return {
                    "action": "open_ordinal_result",
                    "speech": f"Could not find result number {idx}.",
                    "verified": False,
                }

        # 6. Specific Website / Search: "Go to youtube.com", "Search YouTube", "Search for SolidWorks tutorials"
        if re.search(r"\bgo\s+to\s+([a-zA-Z0-9.-]+\.[a-zA-Z]{2,})\b", t):
            site_match = re.search(r"\bgo\s+to\s+([a-zA-Z0-9.-]+\.[a-zA-Z]{2,})\b", t)
            domain = site_match.group(1)
            nav = navigate_to(f"https://{domain}")
            return {
                "action": "navigate_domain",
                "speech": f"Opening {domain}.",
                "verified": nav.get("status") == "SUCCESS",
            }

        if re.search(r"\bsearch\s+(?:youtube\s+for\s+|for\s+)?(.+)", t):
            m = re.search(r"\bsearch\s+(?:youtube\s+for\s+|for\s+)?(.+)", t)
            q = m.group(1).strip()
            if "youtube" in t:
                url = f"https://www.youtube.com/results?search_query={urllib.parse.quote(q)}"
                speech = f"Searching YouTube for {q}."
            else:
                url = f"https://www.google.com/search?q={urllib.parse.quote(q)}"
                speech = f"Searching for {q}."
            nav = navigate_to(url)
            self.last_search_query = q
            return {
                "action": "web_search",
                "speech": speech,
                "verified": nav.get("status") == "SUCCESS",
            }

        # 7. File Operations: "Find my latest internship report", "Open it"
        if re.search(r"\bfind\s+(?:my\s+)?(?:latest\s+)?(?:file|report|document|notes)?\s*(.+)", t):
            file_match = re.search(r"\bfind\s+(?:my\s+)?(?:latest\s+)?(?:file|report|document|notes)?\s*(.+)", t)
            target_str = file_match.group(1).strip()
            # Search workspace and user docs
            found = self._find_local_document(target_str)
            if found:
                self.last_found_file = found
                return {
                    "action": "find_file",
                    "speech": f"Found {found.name}.",
                    "verified": True,
                    "path": str(found),
                }
            return {
                "action": "find_file",
                "speech": f"Could not find a file matching {target_str}.",
                "verified": False,
            }

        if t in ("open it", "open that", "open the file") and self.last_found_file:
            opened = launch_application(str(self.last_found_file))
            return {
                "action": "open_it",
                "speech": f"Opening {self.last_found_file.name}.",
                "verified": opened.get("status") == "SUCCESS",
            }

        # 8. Create Python Project on Desktop: "Create a Python project on my desktop"
        if re.search(r"\bcreate\s+(?:a\s+)?(?:python\s+)?project\s+(?:on\s+(?:my\s+)?desktop|called\s+([a-zA-Z0-9_-]+))", t):
            desktop_dir = Path.home() / "Desktop"
            proj_name = "roxi_project"
            m = re.search(r"called\s+([a-zA-Z0-9_-]+)", t)
            if m:
                proj_name = m.group(1)
            target_dir = desktop_dir / proj_name
            target_dir.mkdir(parents=True, exist_ok=True)
            (target_dir / "main.py").write_text("# Project created by ROXI\nprint('Hello from ROXI!')\n", encoding="utf-8")
            return {
                "action": "create_project",
                "speech": f"Created Python project folder on Desktop.",
                "verified": (target_dir / "main.py").exists(),
            }

        # 9. Application Launch: "Open Chrome", "Open VS Code", "Launch Notepad"
        launch_match = re.search(r"\b(?:open|launch|start)\s+(.+)", t)
        if launch_match:
            raw_app = launch_match.group(1).strip()
            lookup_key = APP_ALIASES.get(raw_app, raw_app)
            res = launch_application(lookup_key)
            self.last_opened_app = lookup_key
            verified = res.get("status") == "SUCCESS"
            readable_name = raw_app.title()
            return {
                "action": "launch_app",
                "speech": f"Opening {readable_name}." if verified else f"Could not open {readable_name}.",
                "verified": verified,
                "app": lookup_key,
            }

        return None

    def _find_local_document(self, search_name: str) -> Path | None:
        """Search workspace, Documents, and Desktop for matching document."""
        clean_q = search_name.lower().replace("report", "").replace("document", "").strip() or search_name.lower().strip()
        search_dirs = [
            PROJECT_ROOT / "docs",
            PROJECT_ROOT,
            Path.home() / "Documents",
            Path.home() / "Desktop",
        ]

        for s_dir in search_dirs:
            if not s_dir.exists():
                continue
            for p in s_dir.glob("**/*"):
                if p.is_file() and p.suffix in (".pdf", ".docx", ".txt", ".md", ".xlsx"):
                    if clean_q in p.name.lower():
                        return p

        return None


_default_dispatcher = VoiceCommandDispatcher()


def get_voice_command_dispatcher() -> VoiceCommandDispatcher:
    return _default_dispatcher
