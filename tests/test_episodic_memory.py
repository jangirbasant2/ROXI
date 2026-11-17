"""Tests for ROXI Episodic Task Memory and Experience Recall."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.memory.episodic import EpisodicMemory
from app.memory import EPISODIC_MEMORY_TOOLS, register_episodic_tools
from app.security.permissions import PermissionLevel
from app.tools.registry import ToolRegistry


def test_episodic_memory_recording_and_search(tmp_path):
    mem_file = tmp_path / "episodes.json"
    mem = EpisodicMemory(file_path=mem_file)

    assert len(mem.list_recent()) == 0

    # Record two episodes
    ep1 = mem.record_episode(
        task_id="task_101",
        goal="Configure Google OAuth loopback",
        tools_used=["google_auth_login", "token_store"],
        outcome="SUCCESS",
        notes="Port 8085 worked reliably with loopback flow",
    )
    assert ep1["task_id"] == "task_101"

    ep2 = mem.record_episode(
        task_id="task_102",
        goal="Automate Chromium browser tests",
        tools_used=["browser_navigate", "browser_extract"],
        outcome="SUCCESS",
        notes="Used bs4 for clean Markdown extraction",
    )

    # Search by keyword
    results_oauth = mem.search_episodes("OAuth")
    assert len(results_oauth) == 1
    assert results_oauth[0]["task_id"] == "task_101"

    results_browser = mem.search_episodes("Chromium")
    assert len(results_browser) == 1
    assert results_browser[0]["task_id"] == "task_102"

    # Search by tool
    results_tool = mem.search_episodes("browser_extract")
    assert len(results_tool) == 1


def test_episodic_tools_registration():
    reg = ToolRegistry()
    register_episodic_tools(reg)

    names = {t.name for t in EPISODIC_MEMORY_TOOLS}
    assert "memory_record_episode" in names
    assert "memory_search_episodes" in names

    assert reg.get("memory_record_episode").level == PermissionLevel.L1_LOW_RISK
    assert reg.get("memory_search_episodes").level == PermissionLevel.L0_READ

    # Test record handler
    t_rec = reg.get("memory_record_episode")
    res_rec = json.loads(t_rec.handler({
        "task_id": "test_t99",
        "goal": "Test registration tool",
        "outcome": "OK",
        "tools_used": ["test_tool"],
    }))
    assert res_rec["task_id"] == "test_t99"

    # Test search handler
    t_search = reg.get("memory_search_episodes")
    res_search = json.loads(t_search.handler({"query": "registration"}))
    assert len(res_search) >= 1
