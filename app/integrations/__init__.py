"""Service integrations (Phase 7). Official-API-first stubs.

Each integration reports exactly what is / isn't configured so the system never
pretends something works. Browser automation is NOT used where an API applies.
"""
from __future__ import annotations

from typing import Any

from app.security.permissions import PermissionLevel
from app.tools.registry import ToolDefinition


def _not_configured(service: str, hint: str) -> str:
    return (f"{service} is not configured yet. {hint}\n"
            "No browser-click workaround is attempted — official API/OAuth only.")


def _h_gmail(args: dict[str, Any]) -> str:
    return _not_configured("Gmail",
        "To enable: create a Google Cloud OAuth client, download credentials.json, "
        "and run the Gmail OAuth flow (to be added in Phase 7).")


def _h_calendar(args: dict[str, Any]) -> str:
    return _not_configured("Google Calendar", "Same OAuth client as Gmail covers Calendar scope.")


def _h_drive(args: dict[str, Any]) -> str:
    return _not_configured("Google Drive", "Same OAuth client as Gmail covers Drive scope.")


def _h_github(args: dict[str, Any]) -> str:
    import os
    if os.getenv("GITHUB_TOKEN", "").strip():
        return "GitHub token found. Full API client (issues/PRs/repos) lands in Phase 7."
    return _not_configured("GitHub", "To enable: create a fine-grained PAT and set GITHUB_TOKEN in .env.")


INTEGRATION_TOOLS = [
    ToolDefinition(name="gmail", description="Gmail via official API (OAuth). Reports config status.",
                   level=PermissionLevel.L2_CONSEQUENTIAL, parameters={"action": "e.g. status"},
                   handler=_h_gmail, confirm_message="Access Gmail"),
    ToolDefinition(name="gcalendar", description="Google Calendar via official API.",
                   level=PermissionLevel.L1_LOW_RISK, parameters={"action": "e.g. status"},
                   handler=_h_calendar, confirm_message="Access Google Calendar"),
    ToolDefinition(name="gdrive", description="Google Drive via official API.",
                   level=PermissionLevel.L0_READ, parameters={"action": "e.g. status"},
                   handler=_h_drive),
    ToolDefinition(name="github", description="GitHub via official API (PAT).",
                   level=PermissionLevel.L1_LOW_RISK, parameters={"action": "e.g. status"},
                   handler=_h_github, confirm_message="Access GitHub"),
]


def register_integration_tools(reg) -> None:
    for t in INTEGRATION_TOOLS:
        reg.register(t)
