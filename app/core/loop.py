"""Autonomous loop: PLAN -> MODEL -> TOOL -> EXECUTE -> OBSERVE -> REASON -> VERIFY -> RESPOND.

Guardrails: max_steps, timeout, cancellation event, error capture, full logging.
The loop is tool-driven but conservative: it only calls tools whose usage is
declared in the model prompt, and every call passes the permission gate.
"""
from __future__ import annotations

import re
import threading
import time

from app.core.config import settings
from app.core.logger import get_logger
from app.memory.store import LongTermMemory, ShortTermMemory
from app.models.base import ChatMessage
from app.models.router import ModelRouter
from app.security.permissions import ActionRequest
from app.tools.registry import ToolRegistry

log = get_logger("core.loop")

TOOL_CALL_RE = re.compile(r"\[\[(?:tool:)?(?P<name>[a-z_]+)\s*(?P<args>\{.*?\})?\]\]", re.DOTALL)


class TaskCancelled(Exception):
    pass


def parse_tool_calls(text: str) -> list[tuple[str, dict]]:
    import json as _json
    calls = []
    for m in TOOL_CALL_RE.finditer(text):
        name = m.group("name")
        raw = (m.group("args") or "{}").strip()
        try:
            args = _json.loads(raw) if raw else {}
        except Exception:
            args = {}
        calls.append((name, args))
    return calls


SYSTEM_PROMPT = """You are ROXI, a local-first personal AI assistant running on the user's Windows PC.
You can use tools by emitting [[tool:name {"arg": "value"}]] on its own line
(the short form [[name {"arg": "value"}]] also works).
Available tools will be listed. Only use listed tools with valid JSON args.
Prefer read-only tools first. Explain what you will do before consequential actions.
Keep replies concise. Never reveal secrets. Never bypass permission prompts."""


class AutonomousLoop:
    def __init__(self, router: ModelRouter, tools: ToolRegistry,
                 short: ShortTermMemory, long: LongTermMemory):
        self.router = router
        self.tools = tools
        self.short = short
        self.long = long
        self.cancel = threading.Event()

    def stop(self) -> None:
        self.cancel.set()

    def run(self, user_text: str, approver=None, route: str | None = None,
            max_steps: int | None = None) -> str:
        max_steps = max_steps or settings.max_steps
        deadline = time.time() + settings.task_timeout
        self.cancel.clear()

        log.info("Task start: %s (max_steps=%d)", user_text[:120], max_steps)
        self.short.add("user", user_text)

        tool_help = self.tools.describe_for_model()
        transcript: list[ChatMessage] = [
            ChatMessage(role="system", content=SYSTEM_PROMPT + "\n\nTOOLS:\n" + tool_help),
        ]
        # include short-term context (last N) + long-term hints
        for m in self.short.messages()[-12:]:
            transcript.append(ChatMessage(role=m["role"], content=m["content"]))

        final = ""
        for step in range(1, max_steps + 1):
            if self.cancel.is_set():
                log.info("Task cancelled at step %d", step)
                raise TaskCancelled("Task stopped by user.")
            if time.time() > deadline:
                log.warning("Task timeout after %ds", settings.task_timeout)
                return final + f"\n\n[TIMEOUT after {settings.task_timeout}s — partial result above.]"

            log.info("Step %d/%d model=%s", step, max_steps, route or settings.model_route)
            try:
                res = self.router.chat(transcript, user_text=user_text, route=route)
            except Exception as e:
                log.error("Model error at step %d: %s", step, e)
                return f"Model error: {e}\n\nIs Ollama running? Try: ollama serve  (model: {settings.ollama_model})"

            log.info("Model used: %s/%s chars=%d", res.provider, res.model, len(res.text))
            transcript.append(ChatMessage(role="assistant", content=res.text))
            final = res.text

            calls = parse_tool_calls(res.text)
            if not calls:
                break  # no tool requested -> final answer
            for name, args in calls:
                if self.cancel.is_set():
                    raise TaskCancelled("Task stopped by user.")
                log.info("Action requested: %s args=%s", name, str(args)[:300])
                try:
                    tool_def = self.tools.get(name)
                    log.info("Tool used: %s level=%s", name, tool_def.level.name)
                except KeyError as e:
                    obs = f"ERROR: {e}"
                    transcript.append(ChatMessage(role="user", content=f"[tool {name} observation]\n{obs}"))
                    continue
                # refine terminal level per command
                if name == "terminal_run":
                    from app.security.permissions import classify_terminal_command
                    from app.security.permissions import PermissionLevel
                    lvl = classify_terminal_command(str(args.get("command", "")))
                    # temporarily enforce the stricter level for approval display
                    orig = tool_def.level
                    tool_def.level = lvl if lvl.value > orig.value else orig
                    try:
                        obs = self.tools.run(name, args, approver=approver)
                    finally:
                        tool_def.level = orig
                else:
                    obs = self.tools.run(name, args, approver=approver)
                log.info("Action result: %s chars=%d", name, len(obs))
                transcript.append(ChatMessage(role="user", content=f"[tool {name} observation]\n{obs}"))
                self.short.add("assistant", f"[used {name}] {obs[:500]}")

        self.short.add("assistant", final)
        log.info("Task done, final chars=%d", len(final))
        return final
