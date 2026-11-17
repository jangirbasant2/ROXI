"""Memory Subsystem for ROXI Autonomous OS.
Provides short-term conversation buffers, long-term note persistence,
user profile attributes, and episodic task execution memory.
"""
from __future__ import annotations

import json
from typing import Any

from app.memory.episodic import EpisodicMemory, get_episodic_memory
from app.memory.profile import OWNER_BLOCK, is_owner, owner_username
from app.memory.store import LongTermMemory, ShortTermMemory
from app.security.permissions import PermissionLevel
from app.tools.registry import ToolDefinition


def _h_record_episode(args: dict[str, Any]) -> str:
    task_id = str(args.get("task_id", "manual"))
    goal = str(args.get("goal", ""))
    outcome = str(args.get("outcome", "SUCCESS"))
    notes = str(args.get("notes", ""))
    tools = args.get("tools_used", [])
    if isinstance(tools, str):
        tools = [tools]
    mem = get_episodic_memory()
    res = mem.record_episode(task_id=task_id, goal=goal, tools_used=tools, outcome=outcome, notes=notes)
    return json.dumps(res, indent=2)


def _h_search_episodes(args: dict[str, Any]) -> str:
    query = str(args.get("query", ""))
    limit = int(args.get("limit", 5))
    mem = get_episodic_memory()
    res = mem.search_episodes(query=query, limit=limit)
    return json.dumps(res, indent=2)


EPISODIC_MEMORY_TOOLS = [
    ToolDefinition(
        name="memory_record_episode",
        description="Store an episodic memory of a completed task and key learnings.",
        level=PermissionLevel.L1_LOW_RISK,
        parameters={"task_id": "Task ID", "goal": "Goal", "outcome": "Outcome", "tools_used": "List of tools", "notes": "Learnings"},
        handler=_h_record_episode,
        confirm_message="Record episodic memory",
    ),
    ToolDefinition(
        name="memory_search_episodes",
        description="Search past episodic task experiences by keyword.",
        level=PermissionLevel.L0_READ,
        parameters={"query": "Search keywords", "limit": "Max results (default 5)"},
        handler=_h_search_episodes,
    ),
]


def register_episodic_tools(reg: Any) -> None:
    for tool in EPISODIC_MEMORY_TOOLS:
        reg.register(tool)
