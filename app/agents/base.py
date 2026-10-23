"""Base agent: wraps a system prompt + the shared ModelRouter."""
from __future__ import annotations

from dataclasses import dataclass

from app.core.logger import get_logger
from app.models.base import ChatMessage
from app.models.router import ModelRouter

log = get_logger("agents.base")


@dataclass
class AgentResult:
    agent: str
    output: str
    model: str
    provider: str


class Agent:
    name: str = "base"
    system_prompt: str = "You are a helpful assistant."

    def __init__(self, router: ModelRouter | None = None):
        self.router = router or ModelRouter()

    def run(self, task: str, context: str = "", route: str | None = None) -> AgentResult:
        messages = [
            ChatMessage(role="system", content=self.system_prompt),
            ChatMessage(role="user", content=f"Context:\n{context}\n\nTask:\n{task}" if context else task),
        ]
        log.info("Agent %s running task chars=%d", self.name, len(task))
        res = self.router.chat(messages, user_text=task, route=route)
        log.info("Agent %s done via %s/%s chars=%d", self.name, res.provider, res.model, len(res.text))
        return AgentResult(agent=self.name, output=res.text, model=res.model, provider=res.provider)
