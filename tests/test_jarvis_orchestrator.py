"""Tests for ROXI Jarvis Central Orchestrator, Specialists, Tool Whitelists, Memory Isolation & Proactive ATLAS."""
from __future__ import annotations

import json
import random
from pathlib import Path

from app.agents.jarvis import AGENT_PROFILES, JarvisOrchestrator
from app.agents.proactive import ProactiveCareerCoach
from app.memory.vector_store import JarvisMemoryStore
from app.models.base import ChatResult
from app.models.router import ModelRouter
from app.tools.registry import ToolDefinition, ToolRegistry
from app.security.permissions import PermissionLevel


class FakeRouter(ModelRouter):
    def __init__(self) -> None:
        super().__init__()
        self.calls: list[dict] = []

    def chat(self, messages, user_text="", route=None, task=None, **kwargs):
        sys_msg = messages[0].content if messages else ""
        model_used = kwargs.get("model") or self.select_local_model(user_text, task=task)
        self.calls.append({"user_text": user_text, "task": task, "model": model_used, "system": sys_msg})
        return ChatResult(text=f"[stub:{task or 'chat'}] {user_text[:60]}", model=model_used, provider="stub")


def test_all_six_agent_profiles_and_colors():
    assert set(AGENT_PROFILES.keys()) == {"roxi", "atlas", "jarvis_dev", "athena", "nova", "friday"}
    assert AGENT_PROFILES["roxi"].color == "#00D4FF"
    assert AGENT_PROFILES["atlas"].color == "#10B981"
    assert AGENT_PROFILES["jarvis_dev"].color == "#6366F1"
    assert AGENT_PROFILES["athena"].color == "#A855F7"
    assert AGENT_PROFILES["nova"].color == "#EC4899"
    assert AGENT_PROFILES["friday"].color == "#F97316"
    # Distinct system prompts and non-empty tool whitelists
    prompts = {p.system_prompt for p in AGENT_PROFILES.values()}
    assert len(prompts) == 6
    for p in AGENT_PROFILES.values():
        assert len(p.allowed_tools) >= 5


def test_orchestrator_delegates_to_every_specialist(tmp_path: Path):
    mem = JarvisMemoryStore(db_path=tmp_path / "mem.db", enable_ollama_embed=False)
    router = FakeRouter()
    orch = JarvisOrchestrator(router=router, memory_store=mem, sessions_dir=tmp_path / "sess")

    cases = [
        ("atlas", "Build a weekly GATE study roadmap and fix my procrastination habits"),
        ("jarvis_dev", "Debug this Python script traceback and add pytest unit tests"),
        ("athena", "Teach me entropy and thermodynamic Carnot cycle from first principles"),
        ("nova", "Generate an image of a turbojet engine schematic"),
        ("friday", "Launch Chrome and capture a screenshot of the active window"),
        ("roxi", "Good morning buddy, ready to roll?"),
    ]
    for expected_agent, prompt in cases:
        res = orch.execute_request(prompt)
        assert res["agent_id"] == expected_agent, f"Expected {expected_agent} for '{prompt}', got {res['agent_id']}"
        assert res["text"]

    # Compound request triggers Athena -> Nova multi-agent chain
    plan = orch.plan_delegation("Explain Rankine cycle clearly and create a narrated explainer video about it")
    assert [step[0] for step in plan] == ["athena", "nova"]


def test_per_agent_tool_whitelists_enforced(tmp_path: Path):
    mem = JarvisMemoryStore(db_path=tmp_path / "mem.db", enable_ollama_embed=False)
    reg = ToolRegistry()
    reg.register(ToolDefinition(
        name="process_kill",
        description="Kill PID",
        level=PermissionLevel.L0_READ,  # even if low level, whitelist must block unauthorized agents!
        parameters={"pid": "int"},
        handler=lambda a: "KILLED",
    ))
    reg.register(ToolDefinition(
        name="task_list",
        description="List tasks",
        level=PermissionLevel.L0_READ,
        parameters={},
        handler=lambda a: "TASK_LIST_OK",
    ))

    orch = JarvisOrchestrator(router=FakeRouter(), memory_store=mem, sessions_dir=tmp_path / "sess", tool_registry=reg)

    # ATLAS is allowed task_list, DENIED process_kill
    assert orch.execute_agent_tool("atlas", "task_list", {}) == "TASK_LIST_OK"
    denied = orch.execute_agent_tool("atlas", "process_kill", {"pid": 9999})
    assert "DENIED" in denied and "not authorized" in denied

    # NOVA is denied terminal_run
    assert not orch.is_tool_allowed("nova", "terminal_run")
    assert orch.is_tool_allowed("jarvis_dev", "code_run_tests")


def test_memory_isolation_plus_shared_namespace_and_secrets(tmp_path: Path):
    store = JarvisMemoryStore(db_path=tmp_path / "jarvis.db", enable_ollama_embed=False)

    # Private agent memories
    store.remember("Basant prefers Python pytest over unittest", namespace="jarvis_dev", kind="pref")
    store.remember("GATE ME thermal engineering high-weightage chaps", namespace="athena", kind="study")
    store.remember("Basant's goal is IIT Bombay M.Tech", namespace="shared", kind="goal")

    # Secret write refused
    sec = store.remember("My api_key=sk-1234567890abcdef", namespace="shared")
    assert sec["status"] == "REFUSED"

    # Namespace isolation (include_shared=False)
    dev_only = store.search("thermodynamic GATE", namespace="jarvis_dev", include_shared=False)
    assert all(m["namespace"] == "jarvis_dev" for m in dev_only)
    assert not any("GATE" in m["content"] for m in dev_only)

    # Namespace + shared recall (include_shared=True)
    atlas_recall = store.search("IIT Bombay M.Tech goal", namespace="atlas", include_shared=True)
    assert any("IIT Bombay" in m["content"] and m["namespace"] == "shared" for m in atlas_recall)

    # Conversation turn isolation inside JarvisOrchestrator
    orch = JarvisOrchestrator(router=FakeRouter(), memory_store=store, sessions_dir=tmp_path / "sess")
    orch.add_turn("atlas", "user", "Career question")
    orch.add_turn("nova", "user", "Video prompt")
    assert [m["content"] for m in orch.get_history("atlas")] == ["Career question"]
    assert [m["content"] for m in orch.get_history("nova")] == ["Video prompt"]


def test_vram_model_tier_routing(tmp_path: Path):
    mem = JarvisMemoryStore(db_path=tmp_path / "mem.db", enable_ollama_embed=False)
    router = FakeRouter()
    orch = JarvisOrchestrator(router=router, memory_store=mem, sessions_dir=tmp_path / "sess")

    # Fast agent gets compact model (1.5b / 1b), Teacher/Reasoning gets 4b/3b, Coder gets coder model
    fast_m = router.select_local_model("Hello", task="fast")
    reason_m = router.select_local_model("Explain thermodynamics derivation", task="reasoning")
    code_m = router.select_local_model("Write python function", task="coding")

    assert "1.5b" in fast_m or "1b" in fast_m
    assert "4b" in reason_m or "3b" in reason_m
    assert "coder" in code_m or "4b" in code_m


def test_proactive_career_coach_randomized_and_antispam(tmp_path: Path):
    state_file = tmp_path / "atlas_state.json"
    coach = ProactiveCareerCoach(
        state_file=state_file,
        cooldown_seconds=3600.0,
        min_delay_sec=10.0,
        max_delay_sec=40.0,
        rng=random.Random(42),
    )

    delay = coach.choose_startup_delay()
    assert 10.0 <= delay <= 40.0

    # First check-in triggers cleanly
    first = coach.generate_checkin(active_app={"process_name": "Code.exe"}, now_ts=10000.0)
    assert first is not None
    assert first["agent_id"] == "atlas"
    assert "Code" in first["message"] or "VS Code" in first["message"]

    # Rapid restart within cooldown is blocked (anti-spam)
    blocked = coach.generate_checkin(now_ts=10500.0)
    assert blocked is None

    # After cooldown elapses, second nudge triggers AND does not repeat the previous prompt index
    second = coach.generate_checkin(now_ts=15000.0)
    assert second is not None
    assert second["message"] != first["message"]

    # Toggle disable blocks future nudges
    coach.set_enabled(False)
    assert coach.generate_checkin(now_ts=30000.0) is None
