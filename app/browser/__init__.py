"""Browser automation (Phase 4). Playwright-backed, sandboxed, permission-gated.

Install: pip install playwright && playwright install chromium
If Playwright is missing, tools report a clear error instead of crashing.
"""
from __future__ import annotations

from typing import Any

from app.security.permissions import PermissionLevel
from app.tools.registry import ToolDefinition

_state: dict[str, Any] = {"browser": None, "page": None}


def _need_playwright():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
        return True
    except Exception:
        return False


def _h_goto(args: dict[str, Any]) -> str:
    if not _need_playwright():
        return "ERROR: Playwright not installed. Run: pip install playwright && playwright install chromium"
    from playwright.sync_api import sync_playwright
    url = str(args.get("url", "")).strip()
    if not url or not url.startswith(("http://", "https://")):
        return "ERROR: url must start with http:// or https://"
    try:
        if _state["browser"] is None:
            pw = sync_playwright().start()
            browser = pw.chromium.launch(headless=True)
            _state["pw"] = pw
            _state["browser"] = browser
            _state["page"] = browser.new_page()
        _state["page"].goto(url, timeout=30000)
        _state["page"].wait_for_timeout(1500)
        title = _state["page"].title()
        return f"OK: navigated to {url} (title: {title!r})"
    except Exception as e:
        return f"ERROR navigating: {e}"


def _h_snapshot(args: dict[str, Any]) -> str:
    page = _state.get("page")
    if page is None:
        return "ERROR: no browser session. Use browser_goto first."
    try:
        text = page.inner_text("body")[:8000]
        note = "screenshot skipped (headless text mode)"
        return f"--- page text (first 8000 chars) ---\n{text}\n[{note}]"
    except Exception as e:
        return f"ERROR reading page: {e}"


def _h_screenshot(args: dict[str, Any]) -> str:
    page = _state.get("page")
    if page is None:
        return "ERROR: no browser session. Use browser_goto first."
    try:
        path = str(args.get("path", "logs/browser.png"))
        page.screenshot(path=path)
        return f"OK: screenshot saved to {path}"
    except Exception as e:
        return f"ERROR taking screenshot: {e}"


def _h_close(args: dict[str, Any]) -> str:
    try:
        if _state.get("browser"):
            _state["browser"].close()
        if _state.get("pw"):
            _state["pw"].stop()
    except Exception:
        pass
    _state.update(browser=None, page=None)
    return "OK: browser closed."


BROWSER_TOOLS = [
    ToolDefinition(name="browser_goto", description="Navigate sandboxed Chromium to a URL.",
                   level=PermissionLevel.L1_LOW_RISK, parameters={"url": "https://..."},
                   handler=_h_goto, confirm_message="Navigate browser to URL"),
    ToolDefinition(name="browser_snapshot", description="Read current page text.",
                   level=PermissionLevel.L0_READ, parameters={},
                   handler=_h_snapshot),
    ToolDefinition(name="browser_screenshot", description="Save a screenshot of the page.",
                   level=PermissionLevel.L0_READ, parameters={"path": "optional output path"},
                   handler=_h_screenshot),
    ToolDefinition(name="browser_close", description="Close the browser session.",
                   level=PermissionLevel.L1_LOW_RISK, parameters={},
                   handler=_h_close),
]


def register_browser_tools(reg) -> None:
    for t in BROWSER_TOOLS:
        reg.register(t)
