"""Local LLM via Ollama HTTP API. No hard-coded model — uses settings.ollama_model."""
from __future__ import annotations

import os

import requests

from app.core.config import settings
from app.core.logger import get_logger
from app.models.base import ChatMessage, ChatResult

log = get_logger("models.ollama")


class OllamaProvider:
    name = "ollama"

    def __init__(self, host: str | None = None, model: str | None = None, timeout: int | None = None):
        self.host = (host or settings.ollama_host).rstrip("/")
        self.model = model or settings.ollama_model
        self.timeout = timeout or settings.ollama_timeout

    def is_available(self) -> bool:
        try:
            r = requests.get(f"{self.host}/api/tags", timeout=5)
            return r.status_code == 200
        except Exception as e:
            log.warning("Ollama not reachable at %s: %s", self.host, e)
            return False

    def list_models(self) -> list[str]:
        try:
            r = requests.get(f"{self.host}/api/tags", timeout=10)
            r.raise_for_status()
            return [m.get("name", "") for m in r.json().get("models", [])]
        except Exception as e:
            log.error("Could not list Ollama models: %s", e)
            return []

    def chat(self, messages: list[ChatMessage], **kwargs) -> ChatResult:
        payload = {
            "model": kwargs.get("model", self.model),
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
            "keep_alive": os.getenv("OLLAMA_KEEP_ALIVE", "10m"),
            "options": {"temperature": kwargs.get("temperature", 0.3),
                        "num_ctx": int(os.getenv("OLLAMA_CTX", "4096"))},
        }
        log.info("Ollama chat model=%s msgs=%d", payload["model"], len(messages))
        try:
            r = requests.post(f"{self.host}/api/chat", json=payload, timeout=self.timeout)
            r.raise_for_status()
            data = r.json()
            text = data.get("message", {}).get("content", "").strip()
            if not text:
                raise RuntimeError(f"Empty response from Ollama: {data}")
            log.info("Ollama reply chars=%d", len(text))
            return ChatResult(text=text, model=payload["model"], provider="ollama")
        except requests.Timeout as e:
            raise RuntimeError(f"Ollama timed out after {self.timeout}s. Try a smaller model (e.g. qwen2.5:1.5b). ({e})")
        except Exception as e:
            raise RuntimeError(f"Ollama chat failed: {e}")
