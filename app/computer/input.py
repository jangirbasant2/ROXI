"""Mouse and Keyboard synthesis for ROXI Computer Control.
Provides safe, coordinate-checked cursor and keyboard automation with fail-safe boundaries.
"""
from __future__ import annotations

import time
from typing import Any

from app.core.logger import get_logger

log = get_logger("computer.input")

# Initialize PyAutoGUI safely
try:
    import pyautogui
    pyautogui.FAILSAFE = True  # Moving mouse to screen corner triggers fail-safe
    pyautogui.PAUSE = 0.05
except Exception as e:
    log.warning("PyAutoGUI initialization warning: %s", e)


def mouse_action(
    action: str = "click",
    x: int | None = None,
    y: int | None = None,
    button: str = "left",
    clicks: int = 1,
    duration: float = 0.2,
) -> dict[str, Any]:
    """Execute a mouse action: move, click, double_click, right_click."""
    import pyautogui

    action = action.lower().strip()
    curr_x, curr_y = pyautogui.position()
    target_x = curr_x if x is None else int(x)
    target_y = curr_y if y is None else int(y)

    # Sanity bounds check
    if not (0 <= target_x <= 15000 and 0 <= target_y <= 15000):
        return {"status": "ERROR", "message": f"Coordinates ({target_x}, {target_y}) out of realistic screen bounds"}

    try:
        if action == "move":
            pyautogui.moveTo(target_x, target_y, duration=duration)
        elif action == "click":
            pyautogui.click(target_x, target_y, button=button, clicks=clicks, duration=duration)
        elif action == "double_click":
            pyautogui.doubleClick(target_x, target_y)
        elif action == "right_click":
            pyautogui.rightClick(target_x, target_y)
        elif action == "middle_click":
            pyautogui.middleClick(target_x, target_y)
        else:
            return {"status": "ERROR", "message": f"Unsupported mouse action: {action}"}

        return {
            "status": "SUCCESS",
            "action": action,
            "x": target_x,
            "y": target_y,
            "message": f"Executed mouse {action} at ({target_x}, {target_y})",
        }
    except Exception as e:
        log.error("Mouse action failed: %s", e)
        return {"status": "ERROR", "message": str(e)}


def mouse_scroll(clicks: int) -> dict[str, Any]:
    """Scroll the mouse wheel up (positive) or down (negative)."""
    import pyautogui
    try:
        pyautogui.scroll(int(clicks))
        return {"status": "SUCCESS", "message": f"Scrolled mouse {clicks} clicks"}
    except Exception as e:
        log.error("Mouse scroll failed: %s", e)
        return {"status": "ERROR", "message": str(e)}


def mouse_drag(
    to_x: int,
    to_y: int,
    from_x: int | None = None,
    from_y: int | None = None,
    button: str = "left",
    duration: float = 0.5,
) -> dict[str, Any]:
    """Drag cursor from a source coordinate to destination."""
    import pyautogui
    try:
        if from_x is not None and from_y is not None:
            pyautogui.moveTo(from_x, from_y)
        pyautogui.dragTo(to_x, to_y, duration=duration, button=button)
        return {"status": "SUCCESS", "message": f"Dragged cursor to ({to_x}, {to_y})"}
    except Exception as e:
        log.error("Mouse drag failed: %s", e)
        return {"status": "ERROR", "message": str(e)}


def keyboard_type(text: str, interval: float = 0.02) -> dict[str, Any]:
    """Type arbitrary text into the active window with credential filtering."""
    if not text:
        return {"status": "ERROR", "message": "Text to type cannot be empty"}

    lowered = text.lower()
    if any(k in lowered for k in ("password", "passwd", "otp", "mfa", "pin", "captcha", "secret")):
        log.warning("Refused typing sensitive/credential content: %s", text[:20])
        return {"status": "REFUSED", "message": "Refused typing sensitive credential or CAPTCHA content"}

    import pyautogui
    try:
        pyautogui.write(text, interval=interval)
        return {"status": "SUCCESS", "typed_length": len(text), "message": f"Typed {len(text)} characters"}
    except Exception as e:
        log.error("Keyboard typing failed: %s", e)
        return {"status": "ERROR", "message": str(e)}


def keyboard_press(key: str) -> dict[str, Any]:
    """Press a single key (e.g. enter, tab, escape, backspace, space, up, down)."""
    clean_key = key.lower().strip()
    if clean_key == "esc":
        clean_key = "escape"

    allowed = {
        "enter", "return", "tab", "escape", "space", "backspace", "delete",
        "up", "down", "left", "right", "home", "end", "pageup", "pagedown",
        "f1", "f2", "f3", "f4", "f5", "f6", "f7", "f8", "f9", "f10", "f11", "f12",
    }
    if clean_key not in allowed and not (len(clean_key) == 1 and clean_key.isprintable()):
        return {"status": "ERROR", "message": f"Key '{key}' is not in the safe allowlist"}

    import pyautogui
    try:
        pyautogui.press(clean_key)
        return {"status": "SUCCESS", "key": clean_key, "message": f"Pressed key '{clean_key}'"}
    except Exception as e:
        log.error("Keyboard press failed: %s", e)
        return {"status": "ERROR", "message": str(e)}


def keyboard_hotkey(*keys: str) -> dict[str, Any]:
    """Execute a keyboard shortcut combination (e.g. ['ctrl', 'c'], ['alt', 'tab'], ['win', 'r'])."""
    if not keys:
        return {"status": "ERROR", "message": "No keys specified for hotkey"}

    clean_keys = [k.lower().strip() for k in keys]
    import pyautogui
    try:
        pyautogui.hotkey(*clean_keys)
        return {"status": "SUCCESS", "keys": clean_keys, "message": f"Executed shortcut {'+'.join(clean_keys)}"}
    except Exception as e:
        log.error("Keyboard hotkey failed: %s", e)
        return {"status": "ERROR", "message": str(e)}
