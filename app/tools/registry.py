"""Tool registry: every tool declares a name, permission level, schema, handler.

The LLM (or the CLI dispatcher) selects tools by name with JSON args.
Every execution goes through the permission gate + logging.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from app.core.logger import get_logger
from app.security.permissions import (
    ActionRequest,
    ApprovalCallback,
    PermissionLevel,
    needs_confirmation,
)

log = get_logger("tools.registry")

ToolHandler = Callable[[dict[str, Any]], str]


@dataclass
class ToolDefinition:
    name: str
    description: str
    level: PermissionLevel
    parameters: dict[str, Any]  # JSON-schema-ish
    handler: ToolHandler
    confirm_message: str = ""


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolDefinition] = {}

    def register(self, tool: ToolDefinition) -> None:
        self._tools[tool.name] = tool
        log.info("Tool registered: %s [%s]", tool.name, tool.level.name)

    def names(self) -> list[str]:
        return sorted(self._tools.keys())

    def get(self, name: str) -> ToolDefinition:
        if name not in self._tools:
            raise KeyError(f"Unknown tool '{name}'. Available: {', '.join(self.names())}")
        return self._tools[name]

    def describe_for_model(self) -> str:
        lines = []
        for t in (self._tools[n] for n in self.names()):
            lines.append(f"- {t.name} (level {t.level.value}): {t.description} Args: {t.parameters}")
        return "\n".join(lines)

    def run(
        self,
        name: str,
        args: dict[str, Any],
        approver: ApprovalCallback | None = None,
        auto_approve: bool = False,
    ) -> str:
        tool = self.get(name)
        effective_level = tool.level
        if name == "terminal_run":
            from app.security.permissions import classify_terminal_command
            cmd_lvl = classify_terminal_command(str((args or {}).get("command", "")))
            if cmd_lvl.value > effective_level.value:
                effective_level = cmd_lvl
        req = ActionRequest(
            tool=name,
            description=tool.confirm_message or tool.description,
            level=effective_level,
            detail=str(args)[:500],
        )
        log.info("Tool requested: %s args=%s level=%s", name, req.detail, effective_level.name)

        # Enforce Security Gateway verification
        try:
            from app.security.gateway import get_security_gateway
            gw = get_security_gateway()
            allowed, reason = gw.verify_action(req, approver=approver, auto_approve=auto_approve)
            if not allowed:
                return f"DENIED: {reason}"
        except Exception as gw_err:
            log.warning("Security gateway check bypassed: %s", gw_err)
            if not auto_approve and needs_confirmation(effective_level):
                approved = False
                if approver is not None:
                    approved = approver(req)
                if not approved:
                    return f"DENIED by user: {name} was not approved. No action was taken."
        try:
            result = tool.handler(args or {})
            log.info("Tool result: %s chars=%d", name, len(result))
            return result
        except Exception as e:
            log.error("Tool %s failed: %s", name, e)
            return f"ERROR in {name}: {e}"


registry = ToolRegistry()
