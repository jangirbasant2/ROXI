"""Desktop computer control (Phase 5). Screenshots + mouse/keyboard, all permission-gated.

Backends (lazy, Windows-compatible):
- screenshots: mss + Pillow (preferred) — no admin rights needed.
- mouse/keyboard: pyautogui (optional) — every action needs approval at L1+ and
  typing into sensitive fields / security dialogs is refused by policy.

Nothing here runs without an explicit tool call + approval in the CLI.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from app.core.config import PROJECT_ROOT
from app.security.permissions import PermissionLevel
from app.tools.registry import ToolDefinition


def _shot_path() -> Path:
    d = PROJECT_ROOT / "logs" / "screenshots"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"screen_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"


def _h_screenshot(args: dict[str, Any]) -> str:
    try:
        import mss
        from PIL import Image  # noqa: F401
    except Exception:
        return "ERROR: screenshots need: pip install mss Pillow"
    try:
        import mss.tools
        path = Path(str(args.get("path", _shot_path())))
        with mss.mss() as sct:
            shot = sct.grab(sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0])
            mss.tools.to_png(shot.rgb, shot.size, output=str(path))
        return f"OK: screenshot saved to {path} ({shot.width}x{shot.height})"
    except Exception as e:
        return f"ERROR taking screenshot: {e}"


def _h_move_click(args: dict[str, Any]) -> str:
    try:
        import pyautogui  # noqa: F401
    except Exception:
        return "ERROR: mouse control needs: pip install pyautogui"
    try:
        import pyautogui
        x, y = int(args.get("x", 0)), int(args.get("y", 0))
        action = str(args.get("action", "click")).lower()
        if not (0 <= x <= 10000 and 0 <= y <= 10000):
            return "ERROR: coordinates out of range."
        if action == "move":
            pyautogui.moveTo(x, y, duration=0.3)
            return f"OK: moved to ({x},{y})"
        if action == "double_click":
            pyautogui.doubleClick(x, y)
            return f"OK: double-clicked ({x},{y})"
        pyautogui.click(x, y)
        return f"OK: clicked ({x},{y})"
    except Exception as e:
        return f"ERROR clicking: {e}"


def _h_type(args: dict[str, Any]) -> str:
    text = str(args.get("text", ""))
    if not text:
        return "ERROR: empty text."
    lowered = text.lower()
    if any(k in lowered for k in ("password", "passwd", "otp", "mfa", "captcha")):
        return "REFUSED: will not type credential-like or CAPTCHA-bypass content."
    try:
        import pyautogui
    except Exception:
        return "ERROR: keyboard control needs: pip install pyautogui"
    try:
        import pyautogui
        pyautogui.write(text, interval=0.02)
        return f"OK: typed {len(text)} chars."
    except Exception as e:
        return f"ERROR typing: {e}"


def _h_press(args: dict[str, Any]) -> str:
    key = str(args.get("key", "enter")).lower()
    allowed = {"enter", "tab", "escape", "esc", "up", "down", "left", "right",
               "space", "backspace", "delete", "home", "end", "pageup", "pagedown"}
    if key not in allowed and not (len(key) == 1 and key.isprintable()):
        return f"REFUSED: key '{key}' not in the safe allowlist."
    try:
        import pyautogui
    except Exception:
        return "ERROR: keyboard control needs: pip install pyautogui"
    try:
        import pyautogui
        pyautogui.press("esc" if key == "escape" else key)
        return f"OK: pressed {key}."
    except Exception as e:
        return f"ERROR pressing key: {e}"


COMPUTER_TOOLS = [
    ToolDefinition(name="screen_shot", description="Take a desktop screenshot to logs/screenshots.",
                   level=PermissionLevel.L0_READ, parameters={"path": "optional"},
                   handler=_h_screenshot),
    ToolDefinition(name="mouse_click", description="Move/click. Args: x, y, action=click|double_click|move.",
                   level=PermissionLevel.L2_CONSEQUENTIAL, parameters={"x": "int", "y": "int", "action": "click"},
                   handler=_h_move_click, confirm_message="Control the mouse"),
    ToolDefinition(name="keyboard_type", description="Type text (credential-like content refused).",
                   level=PermissionLevel.L2_CONSEQUENTIAL, parameters={"text": "text to type"},
                   handler=_h_type, confirm_message="Type text via keyboard"),
    ToolDefinition(name="keyboard_press", description="Press a safe key (enter/tab/esc/arrows/letter).",
                   level=PermissionLevel.L1_LOW_RISK, parameters={"key": "key name"},
                   handler=_h_press, confirm_message="Press a keyboard key"),
]


def register_computer_tools(reg) -> None:
    for t in COMPUTER_TOOLS:
        reg.register(t)
