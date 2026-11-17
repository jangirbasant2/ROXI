"""Browser automation subsystem for ROXI Autonomous Personal AI OS.
Playwright-backed, sandboxed, high-level web agent with Markdown extraction,
form interaction, safe downloading, and screenshot capabilities.
"""
from __future__ import annotations

import json
from typing import Any

from app.browser.actions import (
    click_element,
    close_session,
    download_file,
    extract_content,
    navigate_to,
    take_screenshot,
    type_into_element,
)
from app.browser.engine import get_browser
from app.security.permissions import PermissionLevel
from app.tools.registry import ToolDefinition


# ==============================================================================
# Tool Handlers
# ==============================================================================

def _h_navigate(args: dict[str, Any]) -> str:
    url = str(args.get("url", "")).strip()
    if not url:
        return "ERROR: URL is required"
    try:
        res = navigate_to(url)
        return json.dumps(res, indent=2)
    except Exception as e:
        return f"ERROR navigating to {url}: {e}"


def _h_extract(args: dict[str, Any]) -> str:
    selector = args.get("selector")
    as_md = bool(args.get("markdown", True))
    max_chars = int(args.get("max_length", 10000))
    try:
        res = extract_content(selector=selector, as_markdown=as_md, max_chars=max_chars)
        return json.dumps(res, indent=2)
    except Exception as e:
        return f"ERROR extracting content: {e}"


def _h_click(args: dict[str, Any]) -> str:
    selector = str(args.get("selector", "")).strip()
    if not selector:
        return "ERROR: selector is required"
    try:
        res = click_element(selector)
        return json.dumps(res, indent=2)
    except Exception as e:
        return f"ERROR clicking element '{selector}': {e}"


def _h_type(args: dict[str, Any]) -> str:
    selector = str(args.get("selector", "")).strip()
    text = str(args.get("text", ""))
    if not selector:
        return "ERROR: selector is required"
    try:
        res = type_into_element(selector, text)
        return json.dumps(res, indent=2)
    except Exception as e:
        return f"ERROR typing into element '{selector}': {e}"


def _h_screenshot(args: dict[str, Any]) -> str:
    path = args.get("path")
    full_page = bool(args.get("full_page", False))
    try:
        res = take_screenshot(output_path=path, full_page=full_page)
        return json.dumps(res, indent=2)
    except Exception as e:
        return f"ERROR taking screenshot: {e}"


def _h_download(args: dict[str, Any]) -> str:
    url = str(args.get("url", "")).strip()
    path = args.get("path")
    if not url:
        return "ERROR: URL is required"
    try:
        res = download_file(url, output_path=path)
        return json.dumps(res, indent=2)
    except Exception as e:
        return f"ERROR downloading file: {e}"


def _h_close(args: dict[str, Any]) -> str:
    try:
        res = close_session()
        return json.dumps(res, indent=2)
    except Exception as e:
        return f"ERROR closing browser: {e}"


# ==============================================================================
# Tool Definitions
# ==============================================================================

BROWSER_TOOLS = [
    ToolDefinition(
        name="browser_navigate",
        description="Navigate sandboxed Chromium to a URL and wait for page load.",
        level=PermissionLevel.L1_LOW_RISK,
        parameters={"url": "https://... destination URL"},
        handler=_h_navigate,
        confirm_message="Navigate browser to URL",
    ),
    ToolDefinition(
        name="browser_extract",
        description="Extract page content as clean Markdown or raw text.",
        level=PermissionLevel.L0_READ,
        parameters={
            "selector": "Optional CSS selector to scope extraction",
            "markdown": "Whether to return clean Markdown (default true)",
            "max_length": "Maximum character length (default 10000)",
        },
        handler=_h_extract,
    ),
    ToolDefinition(
        name="browser_click",
        description="Click a button, link, or element by CSS selector or text.",
        level=PermissionLevel.L1_LOW_RISK,
        parameters={"selector": "CSS selector or text to click"},
        handler=_h_click,
        confirm_message="Click element in browser",
    ),
    ToolDefinition(
        name="browser_type",
        description="Type text into an input field or textarea.",
        level=PermissionLevel.L1_LOW_RISK,
        parameters={"selector": "CSS selector of input element", "text": "Text to type"},
        handler=_h_type,
        confirm_message="Type text into browser form",
    ),
    ToolDefinition(
        name="browser_screenshot",
        description="Capture a screenshot of the current page or full viewport.",
        level=PermissionLevel.L0_READ,
        parameters={"path": "Optional output path", "full_page": "Whether to capture full scrollable page"},
        handler=_h_screenshot,
    ),
    ToolDefinition(
        name="browser_download",
        description="Download a file from a URL to local storage.",
        level=PermissionLevel.L1_LOW_RISK,
        parameters={"url": "Download URL", "path": "Optional destination path"},
        handler=_h_download,
        confirm_message="Download file via browser",
    ),
    ToolDefinition(
        name="browser_close",
        description="Close the active browser session.",
        level=PermissionLevel.L1_LOW_RISK,
        parameters={},
        handler=_h_close,
    ),
    # Aliases for backwards compatibility
    ToolDefinition(
        name="browser_goto",
        description="Alias for browser_navigate.",
        level=PermissionLevel.L1_LOW_RISK,
        parameters={"url": "https://... destination URL"},
        handler=_h_navigate,
    ),
    ToolDefinition(
        name="browser_snapshot",
        description="Alias for browser_extract.",
        level=PermissionLevel.L0_READ,
        parameters={},
        handler=_h_extract,
    ),
]


def register_browser_tools(reg: Any) -> None:
    for tool in BROWSER_TOOLS:
        reg.register(tool)
