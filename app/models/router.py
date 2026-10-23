"""Routes each task to LOCAL (Ollama) or CLOUD (Gemini).

Default policy (auto):
- Code help, file ops, quick Q&A, offline-capable work -> local
- Long complex reasoning, large-context summarization, explicit user request
  for "gemini"/"cloud" -> cloud (only if configured, else falls back to local)

Respects MODEL_ROUTE=local|cloud|auto and per-request overrides.
"""
from __future__ import annotations

from app.core.config import settings
from app.core.logger import get_logger
from app.models.base import ChatMessage, ChatResult
from app.models.gemini_provider import GeminiProvider
from app.models.ollama_provider import OllamaProvider

log = get_logger("models.router")

_CLOUD_HINTS = (
    "gemini", "use cloud", "complex reasoning", "summarize these documents",
    "large context", "advanced reasoning",
)


class ModelRouter:
    def __init__(self) -> None:
        self.local = OllamaProvider()
        self.cloud = GeminiProvider()

    def pick(self, user_text: str, override: str | None = None) -> str:
        route = (override or settings.model_route or "auto").lower()
        if route == "local":
            return "ollama"
        if route == "cloud":
            return "gemini" if self.cloud.is_available() else "ollama"
        # auto
        lowered = user_text.lower()
        if any(h in lowered for h in _CLOUD_HINTS):
            if self.cloud.is_available():
                return "gemini"
            log.info("Cloud hinted but Gemini unavailable — staying local")
        return "ollama"

    def chat(self, messages: list[ChatMessage], user_text: str = "", route: str | None = None, **kwargs) -> ChatResult:
        choice = self.pick(user_text or (messages[-1].content if messages else ""), override=route)
        log.info("Routing decision: %s (route=%s)", choice, route or settings.model_route)
        if choice == "gemini":
            try:
                return self.cloud.chat(messages, **kwargs)
            except Exception as e:
                log.warning("Gemini failed, falling back to local: %s", e)
        return self.local.chat(messages, **kwargs)
