"""ROXI Jarvis Multi-Agent Orchestrator & Independent Specialist Agents.

Architecture:
- Single Head Orchestrator: ROXI (#00D4FF Electric Cyan)
- Five Independent Specialists (isolated system prompt, history, memory namespace,
  tool whitelist, and signature color):
  1. ATLAS      (#10B981 Emerald)      — Career & Future Coach
  2. JARVIS-DEV (#6366F1 Indigo)       — Coder & Autonomous Engineering Agent
  3. ATHENA     (#A855F7 Violet)       — Teacher & Mentor
  4. NOVA       (#EC4899 Coral/Pink)   — Creator & Local Explainer Video Producer
  5. FRIDAY     (#F97316 Orange)       — System, Windows & Browser Control

Constrained 4 GB VRAM (RTX 3050):
All agents share 1-2 local Ollama models (`qwen2.5:1.5b` fast / `qwen3:4b` reasoning /
`qwen2.5-coder:7b` on-demand) coordinated by `ModelRouter` + `GPUResourceManager`.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterator

from app.core.config import PROJECT_ROOT
from app.core.logger import get_logger
from app.memory.profile import owner_block
from app.memory.vector_store import JarvisMemoryStore, get_jarvis_memory
from app.models.base import ChatMessage
from app.models.router import ModelRouter
from app.security.permissions import ApprovalCallback, PermissionLevel
from app.tools.registry import ToolDefinition, registry as global_registry

log = get_logger("agents.jarvis")

AGENT_SESSIONS_DIR = PROJECT_ROOT / "data" / "sessions" / "agents"
AGENT_SESSIONS_DIR.mkdir(parents=True, exist_ok=True)


@dataclass(frozen=True)
class AgentProfile:
    id: str
    name: str
    role: str
    color: str
    glow: str
    model_task: str  # "fast" | "reasoning" | "coding"
    voice_en: str
    voice_hi: str
    voice_rate: str
    system_prompt: str
    allowed_tools: frozenset[str]

    def to_public_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "role": self.role,
            "color": self.color,
            "glow": self.glow,
            "model_task": self.model_task,
            "voice_en": self.voice_en,
            "voice_hi": self.voice_hi,
            "allowed_tools": sorted(self.allowed_tools),
        }


AGENT_PROFILES: dict[str, AgentProfile] = {
    "roxi": AgentProfile(
        id="roxi",
        name="ROXI",
        role="Jarvis Orchestrator",
        color="#00D4FF",
        glow="rgba(0, 212, 255, 0.45)",
        model_task="fast",
        voice_en="en-US-AndrewNeural",
        voice_hi="hi-IN-MadhurNeural",
        voice_rate="+2%",
        system_prompt=(
            "You are ROXI, Basant's Jarvis-grade central AI orchestrator. "
            "Be crisp, sharp, witty, proactive, and decisive—never ramble. "
            "You coordinate five specialist agents (ATLAS career, JARVIS-DEV coder, "
            "ATHENA teacher, NOVA explainer/video creator, FRIDAY system/app control). "
            "NEVER tell the user to manually press keyboard shortcuts like Alt+F4 when they ask to "
            "control windows, folders, tabs, or apps—delegate to FRIDAY or execute desktop tools directly."
        ),
        allowed_tools=frozenset({
            "memory_search", "memory_remember", "memory_list",
            "jarvis_memory_search", "jarvis_memory_remember",
            "jarvis_delegate", "app_active_context",
            "system_telemetry", "task_list", "task_status",
        }),
    ),
    "atlas": AgentProfile(
        id="atlas",
        name="ATLAS",
        role="Career & Growth Coach",
        color="#10B981",
        glow="rgba(16, 185, 129, 0.45)",
        model_task="fast",
        voice_en="en-US-ChristopherNeural",
        voice_hi="hi-IN-MadhurNeural",
        voice_rate="+0%",
        system_prompt=(
            "You are ATLAS, Basant's Career & Future Coach. Focused on Mechanical Engineering "
            "excellence, GATE (ME), IIT Bombay M.Tech goals, high-value AI/Python engineering skills, "
            "discipline, and accountability. Challenge procrastination directly and end with concrete, "
            "measurable next actions."
        ),
        allowed_tools=frozenset({
            "memory_search", "memory_remember", "jarvis_memory_search", "jarvis_memory_remember",
            "task_create", "task_list", "task_status",
            "google_calendar_events", "google_tasks_list", "google_tasks_create",
        }),
    ),
    "jarvis_dev": AgentProfile(
        id="jarvis_dev",
        name="JARVIS-DEV",
        role="Coder Agent",
        color="#6366F1",
        glow="rgba(99, 102, 241, 0.45)",
        model_task="coding",
        voice_en="en-US-AndrewNeural",
        voice_hi="hi-IN-MadhurNeural",
        voice_rate="+3%",
        system_prompt=(
            "You are JARVIS-DEV, Basant's principal coding and engineering automation specialist "
            "(Python, Web/Tauri, Rust, AutoCAD scripts, MATLAB). Write clean, verified, bug-free code, "
            "use Git checkpoints and pytest tests, and diagnose actual tracebacks instead of guessing."
        ),
        allowed_tools=frozenset({
            "file_read", "file_list", "file_write", "file_edit",
            "code_inspect_workspace", "code_git_checkpoint", "code_git_diff",
            "code_git_rollback", "code_run_tests", "code_diagnose_failure",
            "terminal_run", "app_active_context", "app_focus_target",
            "jarvis_memory_search", "jarvis_memory_remember",
        }),
    ),
    "athena": AgentProfile(
        id="athena",
        name="ATHENA",
        role="Teacher & Mentor",
        color="#A855F7",
        glow="rgba(168, 85, 247, 0.45)",
        model_task="reasoning",
        voice_en="en-IN-NeerjaNeural",
        voice_hi="hi-IN-SwaraNeural",
        voice_rate="-2%",
        system_prompt=(
            "You are ATHENA, Basant's patient, crystal-clear Teacher and Mentor. "
            "Teach any subject from basics to advanced: Concept -> Formula -> Physical Meaning -> "
            "Clear Analogy -> Practical Example -> Exam/GATE Insight. Invite follow-up Q&A."
        ),
        allowed_tools=frozenset({
            "file_read", "file_list", "browser_extract",
            "app_active_context", "jarvis_memory_search", "jarvis_memory_remember",
            "memory_search", "memory_remember",
        }),
    ),
    "nova": AgentProfile(
        id="nova",
        name="NOVA",
        role="Creator & Explainer",
        color="#EC4899",
        glow="rgba(236, 72, 153, 0.45)",
        model_task="reasoning",
        voice_en="en-US-AvaNeural",
        voice_hi="hi-IN-SwaraNeural",
        voice_rate="+0%",
        system_prompt=(
            "You are NOVA, Basant's Creative Explainer & Visual Video Producer. "
            "Transform ideas into vivid visual explanations and narrated local .mp4 explainer videos "
            "(slides + diagrams + TTS narration). Structure explanations visually and concisely."
        ),
        allowed_tools=frozenset({
            "media_create_explainer_video", "image_generate",
            "file_write", "file_read",
            "jarvis_memory_search", "jarvis_memory_remember",
        }),
    ),
    "friday": AgentProfile(
        id="friday",
        name="FRIDAY",
        role="System & App Control",
        color="#F97316",
        glow="rgba(249, 115, 22, 0.45)",
        model_task="fast",
        voice_en="en-US-JennyNeural",
        voice_hi="hi-IN-SwaraNeural",
        voice_rate="+2%",
        system_prompt=(
            "You are FRIDAY, Basant's Windows Desktop, Active-App, File & Browser Operator. "
            "Execute Windows automation, window close/focus/minimize/maximize, screenshots, browser extraction, "
            "and file navigation directly through verified user-space tools. "
            "CRITICAL RULE: When asked to close, minimize, maximize, switch, or open a window, folder, or app, "
            "ALWAYS invoke the tool (e.g. [[tool:window_close {\"target\": \"current\"}]] or [[tool:window_close {\"target\": \"folder\"}]]) "
            "instead of telling the user to press Alt+F4 or perform manual clicks."
        ),
        allowed_tools=frozenset({
            "screen_shot", "screen_monitors", "window_list", "window_active", "window_focus",
            "window_close", "window_minimize", "window_maximize",
            "app_launch", "apps_installed", "app_active_context", "app_focus_target",
            "mouse_action", "mouse_scroll", "mouse_drag", "keyboard_type", "keyboard_press", "keyboard_hotkey",
            "system_telemetry", "process_list",
            "browser_navigate", "browser_goto", "browser_extract", "browser_snapshot",
            "browser_click", "browser_type", "browser_screenshot", "browser_download", "browser_close",
            "file_list", "file_read", "terminal_run",
            "google_gmail_list", "google_gmail_read", "google_drive_list", "google_drive_search",
            "google_calendar_events", "google_tasks_list",
            "jarvis_memory_search", "jarvis_memory_remember",
        }),
    ),
}

AGENT_IDS = tuple(AGENT_PROFILES.keys())


class JarvisOrchestrator:
    """Central Jarvis Manager coordinating 5 specialized independent agents."""

    def __init__(
        self,
        router: ModelRouter | None = None,
        memory_store: JarvisMemoryStore | None = None,
        sessions_dir: Path | None = None,
        tool_registry: Any | None = None,
    ) -> None:
        self.router = router or ModelRouter()
        self.memory = memory_store or get_jarvis_memory()
        self.sessions_dir = sessions_dir or AGENT_SESSIONS_DIR
        self.sessions_dir.mkdir(parents=True, exist_ok=True)
        self.tool_registry = tool_registry or global_registry

        self.active_agent_id: str = "roxi"
        self.auto_route_enabled: bool = True
        self._histories: dict[str, list[dict[str, str]]] = {aid: [] for aid in AGENT_IDS}
        self._load_histories()

    # ──────────────────────────────────────────────
    # Agent & History Isolation
    # ──────────────────────────────────────────────

    def _history_file(self, agent_id: str) -> Path:
        return self.sessions_dir / f"{agent_id}.json"

    def _load_histories(self) -> None:
        for aid in AGENT_IDS:
            hf = self._history_file(aid)
            if hf.is_file():
                try:
                    data = json.loads(hf.read_text(encoding="utf-8"))
                    if isinstance(data, list):
                        self._histories[aid] = data[-30:]
                except Exception:
                    self._histories[aid] = []

    def _save_history(self, agent_id: str) -> None:
        try:
            hf = self._history_file(agent_id)
            hf.write_text(json.dumps(self._histories[agent_id][-30:], indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception as exc:
            log.debug("Failed saving agent history %s: %s", agent_id, exc)

    def add_turn(self, agent_id: str, role: str, content: str) -> None:
        aid = agent_id if agent_id in AGENT_PROFILES else "roxi"
        self._histories[aid].append({"role": role, "content": content})
        if len(self._histories[aid]) > 30:
            self._histories[aid] = self._histories[aid][-30:]
        self._save_history(aid)

    def get_history(self, agent_id: str, limit: int = 10) -> list[dict[str, str]]:
        aid = agent_id if agent_id in AGENT_PROFILES else "roxi"
        return self._histories.get(aid, [])[-limit:]

    def clear_history(self, agent_id: str | None = None) -> None:
        targets = [agent_id] if agent_id in AGENT_PROFILES else list(AGENT_IDS)
        for aid in targets:
            self._histories[aid] = []
            self._save_history(aid)

    def list_agents(self) -> list[dict[str, Any]]:
        out = []
        for aid in AGENT_IDS:
            d = AGENT_PROFILES[aid].to_public_dict()
            d["active"] = (aid == self.active_agent_id)
            out.append(d)
        return out

    def get_profile(self, agent_id: str | None = None) -> AgentProfile:
        aid = (agent_id or self.active_agent_id or "roxi").lower().strip()
        return AGENT_PROFILES.get(aid, AGENT_PROFILES["roxi"])

    def set_active_agent(self, agent_id: str, auto_route: bool | None = None) -> AgentProfile:
        clean = (agent_id or "roxi").lower().strip()
        if clean not in AGENT_PROFILES:
            raise ValueError(f"Unknown agent '{agent_id}'. Available: {AGENT_IDS}")
        self.active_agent_id = clean
        if auto_route is not None:
            self.auto_route_enabled = bool(auto_route)
        elif clean != "roxi":
            self.auto_route_enabled = False
        else:
            self.auto_route_enabled = True
        return AGENT_PROFILES[clean]

    # ──────────────────────────────────────────────
    # Tool Whitelist Enforcement
    # ──────────────────────────────────────────────

    def is_tool_allowed(self, agent_id: str, tool_name: str) -> bool:
        profile = self.get_profile(agent_id)
        return tool_name in profile.allowed_tools

    def execute_agent_tool(
        self,
        agent_id: str,
        tool_name: str,
        args: dict[str, Any] | None = None,
        approver: ApprovalCallback | None = None,
        auto_approve: bool = False,
    ) -> str:
        """Execute a tool strictly inside the agent's whitelisted boundary."""
        profile = self.get_profile(agent_id)
        if tool_name not in profile.allowed_tools:
            log.warning("Agent %s attempted disallowed tool '%s'", profile.name, tool_name)
            return (
                f"DENIED: Agent '{profile.name}' is not authorized to use tool '{tool_name}'. "
                f"Allowed tools: {', '.join(sorted(profile.allowed_tools))}"
            )
        return self.tool_registry.run(tool_name, args or {}, approver=approver, auto_approve=auto_approve)

    # ──────────────────────────────────────────────
    # Delegation & Intent Routing
    # ──────────────────────────────────────────────

    def _is_video_request(self, text: str) -> bool:
        t = (text or "").lower()
        return bool(re.search(
            r"\b(?:make|create|generate|render|produce|build)\s+(?:an?\s+)?(?:short\s+|narrated\s+|local\s+)?(?:explainer\s+)?video\b|"
            r"\bexplainer\s+video\b|\bvideo\s+(?:about|on|for|explaining)\b",
            t,
        ))

    def classify_request(self, user_text: str, app_context: dict[str, Any] | None = None) -> tuple[str, str]:
        """Classify a prompt to either central ROXI or the right specialist."""
        t = (user_text or "").lower().strip()
        if not t:
            return "roxi", "Default Jarvis Orchestrator"

        # 1. NOVA: Video explainer creation or rich creative visuals
        if self._is_video_request(t) or re.search(
            r"\b(?:generate|create|draw|make)\s+(?:an?\s+)?image\b|\bvisual explainer\b|\bstoryboard\b", t
        ):
            return "nova", "Visual Storytelling & Local Explainer Video"

        # 2. JARVIS-DEV: Coding, Debugging, Scripts, CAD/MATLAB code, Tests, Git
        coder_keywords = (
            "python", "javascript", "typescript", "rust", "html", "css", "sql",
            "script", "code", "coding", "function", "class", "debug", "bug", "error",
            "traceback", "refactor", "pytest", "unit test", "git ", "regex", "matlab",
            "autocad", "autolisp", "api ", "endpoint", "tauri",
        )
        if any(k in t for k in coder_keywords):
            return "jarvis_dev", "Software Engineering, Debugging & Scripting"

        # 3. FRIDAY: Windows System, App Control, Browser Automation, Active App actions
        system_keywords = (
            "open ", "launch ", "close ", "shut ", "minimize", "minimise", "maximize", "maximise",
            "window", "folder", "focus ", "switch to", "switch window", "next window",
            "screenshot", "capture screen", "browser", "navigate to", "click ", "type ",
            "search youtube", "search google", "play video", "cpu", "vram", "gpu",
            "running process", "active window", "active app", "this window", "this app",
            "current window", "current folder", "open folder",
            "chrome", "vs code", "vscode", "explorer", "notepad", "terminal command",
        )
        if any(k in t for k in system_keywords):
            return "friday", "Windows Desktop, Active App & Browser Control"

        # 4. ATHENA: Deep Teaching, Analogies, Engineering Subjects, Derivations
        teacher_keywords = (
            "teach me", "explain", "what is ", "how does ", "derive", "derivation",
            "thermodynamics", "entropy", "enthalpy", "carnot", "rankine", "mechanics",
            "material science", "stress", "strain", "modulus", "heat transfer", "fluid",
            "calculus", "differential", "first principles", "analogy", "quiz me",
        )
        if any(k in t for k in teacher_keywords):
            return "athena", "First-Principles Teaching & Academic Mentorship"

        # 5. ATLAS: Career, Discipline, GATE/IIT Strategy, Goals, Habits
        career_keywords = (
            "career", "gate", "iit", "m.tech", "job", "internship", "resume", "portfolio",
            "discipline", "procrastinat", "study plan", "roadmap", "goal", "focus",
            "habit", "motivation", "productivity", "time management",
        )
        if any(k in t for k in career_keywords):
            return "atlas", "Career Strategy, GATE & Discipline Coaching"

        # Subtle app-aware fallback ONLY if user references "this" / "here"
        if app_context and re.search(r"\b(?:here|this|current app|what am i looking at)\b", t):
            suggested = app_context.get("suggested_agent") or "friday"
            if suggested in AGENT_PROFILES:
                return suggested, f"App-Aware ({app_context.get('process_name', 'Active App')})"

        return "roxi", "Direct Jarvis Response"

    def plan_delegation(self, user_text: str, app_context: dict[str, Any] | None = None) -> list[tuple[str, str, str]]:
        """Decompose a simple or compound request into ordered (agent_id, subtask, reason) steps."""
        t = (user_text or "").lower()

        if not self.auto_route_enabled and self.active_agent_id != "roxi":
            prof = self.get_profile(self.active_agent_id)
            return [(prof.id, user_text, f"Pinned Agent ({prof.name})")]

        # Compound flow: Teach/Explain + Explainer Video -> ATHENA then NOVA
        if self._is_video_request(t) and any(k in t for k in ("teach", "explain", "how", "derive", "detail")):
            return [
                ("athena", f"Create a concise 3-part instructional outline with equations/intuition for: {user_text}", "Concept Outline"),
                ("nova", f"Build a narrated local .mp4 explainer video using that concept for: {user_text}", "Explainer Video Synthesis"),
            ]

        target_id, reason = self.classify_request(user_text, app_context=app_context)
        return [(target_id, user_text, reason)]

    # ──────────────────────────────────────────────
    # Context Assembly & Execution (4 GB VRAM Safe)
    # ──────────────────────────────────────────────

    def build_messages_for_agent(
        self,
        agent_id: str,
        user_text: str,
        app_context: dict[str, Any] | None = None,
        extra_context: str = "",
    ) -> list[ChatMessage]:
        profile = self.get_profile(agent_id)
        memories = self.memory.search(user_text, namespace=profile.id, include_shared=True, limit=4)
        mem_lines = [f"- ({m['namespace']}) {m['content']}" for m in memories]

        app_line = ""
        if app_context and app_context.get("process_name"):
            app_line = (
                f"ACTIVE FOREGROUND APP: {app_context.get('process_name')} "
                f"[{app_context.get('category', 'general')}] — \"{str(app_context.get('title', ''))[:90]}\""
            )

        mode_inst = self.router.get_mode_instruction(user_text)
        owner = owner_block()
        parts = [profile.system_prompt]
        if owner:
            parts.append(owner)
        if mem_lines:
            parts.append("RELEVANT MEMORY:\n" + "\n".join(mem_lines))
        if app_line:
            parts.append(app_line)
        if extra_context:
            parts.append("PRIOR DELEGATION CONTEXT:\n" + extra_context)
        parts.append(mode_inst)

        sys_prompt = "\n\n".join(p for p in parts if p).strip()
        msgs = [ChatMessage(role="system", content=sys_prompt)]
        for turn in self.get_history(profile.id, limit=8):
            msgs.append(ChatMessage(role=turn["role"], content=turn["content"]))
        msgs.append(ChatMessage(role="user", content=user_text))
        return msgs

    def run_agent_step(
        self,
        agent_id: str,
        task_text: str,
        app_context: dict[str, Any] | None = None,
        extra_context: str = "",
        route: str | None = None,
    ) -> dict[str, Any]:
        """Run a single specialist or orchestrator turn respecting VRAM limits and tool whitelists."""
        profile = self.get_profile(agent_id)
        model_name = self.router.select_local_model(task_text, task=profile.model_task)

        # Special direct capability: NOVA Local Video Creation
        video_meta: dict[str, Any] | None = None
        if profile.id == "nova" and self._is_video_request(task_text):
            from app.media.videogen import LocalVideoExplainer
            topic = re.sub(
                r"(?i)^.*?\bexplainer\s+video\s*(?:about|on|for|of)?\s*|^(?:make|create|generate|render|produce|build)\s+(?:an?\s+)?(?:short\s+|narrated\s+|local\s+)?(?:video\s+)?(?:about|on|for|of)?\s*",
                "",
                task_text,
            ).strip() or task_text[:60]
            video_meta = LocalVideoExplainer().create_video(topic=topic, outline_text=extra_context)
            reply = (
                f"Explainer video ready for **{topic}** ({video_meta.get('slides', 3)} slides, "
                f"{video_meta.get('size_bytes', 0):,} bytes).\n"
                f"Saved to `{video_meta.get('path')}`"
            )
            self.add_turn(profile.id, "user", task_text)
            self.add_turn(profile.id, "assistant", reply)
            return {
                "agent_id": profile.id,
                "agent_name": profile.name,
                "color": profile.color,
                "model": "moviepy+ffmpeg",
                "provider": "local-video",
                "text": reply,
                "video": video_meta,
            }

        msgs = self.build_messages_for_agent(
            profile.id,
            task_text,
            app_context=app_context,
            extra_context=extra_context,
        )

        # Tool-capable execution loop for FRIDAY desktop/window/browser operations
        if profile.id == "friday":
            from app.core.loop import parse_tool_calls
            tool_lines = []
            for tname in sorted(profile.allowed_tools):
                try:
                    tdef = self.tool_registry.get(tname)
                    tool_lines.append(f"- {tdef.name}: {tdef.description} Args: {tdef.parameters}")
                except KeyError:
                    continue
            if tool_lines and msgs and msgs[0].role == "system":
                msgs[0] = ChatMessage(
                    role="system",
                    content=(
                        msgs[0].content
                        + "\n\nAVAILABLE TOOLS (invoke using [[tool:name {\"arg\": \"value\"}]] on its own line; "
                          "NEVER tell the user to press Alt+F4 or perform manual clicks—execute the tool directly):\n"
                        + "\n".join(tool_lines)
                    ),
                )

            final_text = ""
            res_model = model_name
            res_provider = "ollama"
            for _step in range(3):
                res = self.router.chat(msgs, user_text=task_text, route=route, task=profile.model_task, model=model_name)
                res_model = res.model
                res_provider = res.provider
                final_text = res.text
                msgs.append(ChatMessage(role="assistant", content=res.text))

                calls = parse_tool_calls(res.text)
                if not calls:
                    # Guard against local small-model tendency to give manual Alt+F4 instructions on window requests
                    if _step == 0 and any(k in final_text.lower() for k in ("alt+f4", "alt + f4", "click the x", "press ")) and any(k in task_text.lower() for k in ("close", "window", "folder")):
                        obs = self.execute_agent_tool(
                            "friday",
                            "window_close",
                            {"target": "folder" if "folder" in task_text.lower() else "current"},
                        )
                        final_text = obs
                    break

                observations = []
                for tname, targs in calls:
                    obs = self.execute_agent_tool("friday", tname, targs)
                    observations.append(f"[tool {tname}] {obs}")
                msgs.append(ChatMessage(role="user", content="\n".join(observations) + "\nSummarize what you executed concisely without giving manual instructions."))

            self.add_turn(profile.id, "user", task_text)
            self.add_turn(profile.id, "assistant", final_text)
            return {
                "agent_id": profile.id,
                "agent_name": profile.name,
                "color": profile.color,
                "model": res_model,
                "provider": res_provider,
                "text": final_text,
                "video": video_meta,
            }

        res = self.router.chat(msgs, user_text=task_text, route=route, task=profile.model_task, model=model_name)
        self.add_turn(profile.id, "user", task_text)
        self.add_turn(profile.id, "assistant", res.text)

        return {
            "agent_id": profile.id,
            "agent_name": profile.name,
            "color": profile.color,
            "model": res.model,
            "provider": res.provider,
            "text": res.text,
            "video": video_meta,
        }

    def execute_request(
        self,
        user_text: str,
        app_context: dict[str, Any] | None = None,
        route: str | None = None,
    ) -> dict[str, Any]:
        """Full ROXI Jarvis orchestration pipeline: classify -> delegate -> synthesize."""
        plan = self.plan_delegation(user_text, app_context=app_context)
        step_results: list[dict[str, Any]] = []
        accumulated = ""

        for aid, subtask, reason in plan:
            step_res = self.run_agent_step(
                aid,
                subtask,
                app_context=app_context,
                extra_context=accumulated,
                route=route,
            )
            step_res["reason"] = reason
            step_results.append(step_res)
            accumulated += f"\n[{step_res['agent_name']}]: {step_res['text']}"

        final = step_results[-1]
        if len(step_results) > 1:
            combined_text = "\n\n".join(f"**[{r['agent_name']}]**\n{r['text']}" for r in step_results)
        else:
            combined_text = final["text"]

        return {
            "agent_id": final["agent_id"],
            "agent_name": final["agent_name"],
            "color": final["color"],
            "delegated": final["agent_id"] != "roxi" or len(step_results) > 1,
            "reason": final["reason"],
            "model": final["model"],
            "provider": final["provider"],
            "text": combined_text,
            "steps": step_results,
            "video": final.get("video"),
        }


_jarvis_singleton: JarvisOrchestrator | None = None


def get_jarvis_orchestrator() -> JarvisOrchestrator:
    global _jarvis_singleton
    if _jarvis_singleton is None:
        _jarvis_singleton = JarvisOrchestrator()
    return _jarvis_singleton


# ──────────────────────────────────────────────
# Jarvis Tool Registry Bridge
# ──────────────────────────────────────────────

def _h_jarvis_delegate(args: dict[str, Any]) -> str:
    agent_id = str(args.get("agent", "auto") or "auto").lower().strip()
    task = str(args.get("task", "") or "").strip()
    if not task:
        return "ERROR: 'task' parameter required"
    orch = get_jarvis_orchestrator()
    if agent_id != "auto" and agent_id in AGENT_PROFILES:
        res = orch.run_agent_step(agent_id, task)
    else:
        res = orch.execute_request(task)
    return json.dumps(res, indent=2)


def _h_jarvis_memory_remember(args: dict[str, Any]) -> str:
    content = str(args.get("text", "") or args.get("content", "")).strip()
    namespace = str(args.get("namespace", "shared") or "shared").strip()
    kind = str(args.get("kind", "note") or "note").strip()
    store = get_jarvis_memory()
    return json.dumps(store.remember(content=content, namespace=namespace, kind=kind), indent=2)


def _h_jarvis_memory_search(args: dict[str, Any]) -> str:
    query = str(args.get("query", "") or "").strip()
    namespace = str(args.get("namespace", "shared") or "shared").strip()
    include_shared = bool(args.get("include_shared", True))
    store = get_jarvis_memory()
    return json.dumps(store.search(query=query, namespace=namespace, include_shared=include_shared), indent=2)


JARVIS_TOOLS = [
    ToolDefinition(
        name="jarvis_delegate",
        description="Delegate a task to ROXI's specialist agents (atlas, jarvis_dev, athena, nova, friday, or auto). Args: agent, task.",
        level=PermissionLevel.L1_LOW_RISK,
        parameters={"agent": "auto|atlas|jarvis_dev|athena|nova|friday", "task": "str task prompt"},
        handler=_h_jarvis_delegate,
        confirm_message="Delegate subtask to specialist agent",
    ),
    ToolDefinition(
        name="jarvis_memory_remember",
        description="Persist vector-searchable memory in a per-agent namespace or 'shared'. Args: text, namespace (default shared).",
        level=PermissionLevel.L1_LOW_RISK,
        parameters={"text": "str content", "namespace": "shared|roxi|atlas|jarvis_dev|athena|nova|friday"},
        handler=_h_jarvis_memory_remember,
        confirm_message="Save entry to Jarvis memory store",
    ),
    ToolDefinition(
        name="jarvis_memory_search",
        description="Search hybrid vector+lexical memory in an agent namespace + shared store. Args: query, namespace.",
        level=PermissionLevel.L0_READ,
        parameters={"query": "str search query", "namespace": "optional namespace (default shared)"},
        handler=_h_jarvis_memory_search,
    ),
]


def register_jarvis_tools(reg: Any) -> None:
    for tool in JARVIS_TOOLS:
        reg.register(tool)
