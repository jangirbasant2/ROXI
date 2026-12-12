"""Supervisor: USER/CEO -> SUPERVISOR -> frontend/backend/qa/reviewer.

Pipeline:
1. Understand request, break into tasks.
2. Assign to specialist (heuristic + LLM fallback).
3. Collect results, track in TaskRecord list.
4. QA verifies, Reviewer inspects.
5. Report final result.

Specialists never spawn sub-agents — depth is fixed at 1.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from app.agents.base import Agent, AgentResult
from app.agents.specialists import BackendAgent, FrontendAgent, QAAgent, ReviewerAgent
from app.core.logger import get_logger
from app.models.base import ChatMessage
from app.models.router import ModelRouter

log = get_logger("agents.supervisor")


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


@dataclass
class TaskRecord:
    id: int
    title: str
    agent: str
    status: TaskStatus = TaskStatus.PENDING
    result: str = ""


class Supervisor(Agent):
    name = "supervisor"
    system_prompt = (
        "You are ROXI's SUPERVISOR, the orchestrator between the user and specialist "
        "agents (frontend, backend, qa, reviewer). Break requests into small tasks, "
        "assign each to exactly one specialist, track results, request corrections, "
        "and report a concise final summary. Do not do the specialist work yourself."
    )

    def __init__(self, router: ModelRouter | None = None):
        super().__init__(router)
        self.frontend = FrontendAgent(router=self.router)
        self.backend = BackendAgent(router=self.router)
        self.qa = QAAgent(router=self.router)
        self.reviewer = ReviewerAgent(router=self.router)
        self.tasks: list[TaskRecord] = []
        self._next_id = 1

    # -- planning ---------------------------------------------------------
    def _heuristic_split(self, request: str) -> list[tuple[str, str]]:
        """Cheap keyword split so delegation works even if the LLM is slow/offline."""
        r = request.lower()
        jobs: list[tuple[str, str]] = []
        if any(k in r for k in ("ui", "page", "button", "css", "frontend", "layout", "screen")):
            jobs.append(("frontend", request))
        if any(k in r for k in ("api", "database", "backend", "server", "llm", "tool", "script", "function", "bug", "error", "test", "code")):
            jobs.append(("backend", request))
        if not jobs:
            # Default: single backend task (most ROXI work is logic/tools).
            jobs.append(("backend", request))
        return jobs

    def plan(self, request: str) -> list[TaskRecord]:
        self.tasks = []
        for agent_name, title in self._heuristic_split(request):
            self.tasks.append(TaskRecord(id=self._next_id, title=title[:120], agent=agent_name))
            self._next_id += 1
        log.info("Supervisor planned %d tasks for: %s", len(self.tasks), request[:80])
        return self.tasks

    def _agent_for(self, name: str) -> Agent:
        return {"frontend": self.frontend, "backend": self.backend,
                "qa": self.qa, "reviewer": self.reviewer}[name]

    # -- execution --------------------------------------------------------
    def execute(self, request: str, context: str = "", route: str | None = None) -> dict:
        self.plan(request)
        specialist_outputs: list[AgentResult] = []
        for t in self.tasks:
            t.status = TaskStatus.RUNNING
            try:
                res = self._agent_for(t.agent).run(t.title, context=context, route=route)
                t.status = TaskStatus.DONE
                t.result = res.output
                specialist_outputs.append(res)
            except Exception as e:
                t.status = TaskStatus.FAILED
                t.result = f"ERROR: {e}"
                log.error("Task %d (%s) failed: %s", t.id, t.agent, e)

        combined = "\n\n".join(f"[{r.agent} via {r.provider}/{r.model}]\n{r.output}" for r in specialist_outputs)

        # QA verification
        try:
            qa_res = self.qa.run(f"Verify this work for request: {request}", context=combined, route=route)
        except Exception as e:
            qa_res = AgentResult(agent="qa", output=f"QA unavailable: {e}", model="-", provider="-")

        # Reviewer inspection
        try:
            rev_res = self.reviewer.run(f"Review this work for request: {request}", context=combined, route=route)
        except Exception as e:
            rev_res = AgentResult(agent="reviewer", output=f"Reviewer unavailable: {e}", model="-", provider="-")

        # Final supervisor summary via model (falls back to template on failure)
        try:
            summary = self.router.chat(
                [ChatMessage(role="system", content=self.system_prompt),
                 ChatMessage(role="user", content=f"Request: {request}\n\nSpecialist work:\n{combined}\n\nQA:\n{qa_res.output}\n\nReview:\n{rev_res.output}\n\nWrite the final report to the user: what was done, task table, QA verdict, review verdict.")],
                user_text=request, route=route,
            ).text
        except Exception as e:
            summary = (f"## Result\n\n{combined}\n\n## QA\n{qa_res.output}\n\n## Review\n{rev_res.output}\n\n"
                       f"(Supervisor summary model unavailable: {e})")

        return {
            "tasks": [{"id": t.id, "title": t.title, "agent": t.agent, "status": t.status.value,
                       "result": t.result[:2000]} for t in self.tasks],
            "qa": qa_res.output,
            "review": rev_res.output,
            "summary": summary,
        }

    def delegate_jarvis(self, request: str, app_context: dict | None = None, route: str | None = None) -> dict:
        """Delegate directly through ROXI's 5-specialist JarvisOrchestrator."""
        from app.agents.jarvis import get_jarvis_orchestrator
        orch = get_jarvis_orchestrator()
        return orch.execute_request(request, app_context=app_context, route=route)
