"""Routes each task to LOCAL (Ollama) or CLOUD (Gemini) with task-based model selection.

Default policy (auto):
- Simple chat, quick Q&A, greetings -> fast lightweight local model (e.g. qwen2.5:1.5b / llama3.2:1b)
- Coding / programming -> specialized coding model (e.g. qwen2.5-coder:7b)
- Complex reasoning / derivations -> reasoning model (e.g. qwen3:4b / llama3.2:3b)
- Explicit cloud hints or Gemini requested -> cloud (if configured)
"""
from __future__ import annotations

import re
import time
from typing import Iterator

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

_CODE_HINTS = (
    "def ", "class ", "import ", "function", "python", "javascript", "script",
    "bug", "syntax", "refactor", "sql", "coding", "algorithm", "regex",
    "fix this error", "traceback", "exception",
)

_REASONING_HINTS = (
    "derive", "derivation", "thermodynamics", "proof", "step by step",
    "calculate", "mathematical", "complex analysis", "compare in depth",
    "philosophical", "system design", "architecture",
)

_ACCURATE_TRIGGERS = (
    "most accurate answer", "think carefully", "verify this",
    "make sure this is correct", "research this properly",
    "need a reliable answer", "accurate mode", "accurate answer",
)

FAST_MODE_INSTRUCTION = (
    "FAST CONVERSATIONAL MODE: Prioritize minimum response latency. "
    "Default to one or two direct sentences (10–35 words). "
    "Be concise and natural. Never hallucinate; briefly acknowledge if uncertain. "
    "Expand only if user explicitly asks for detailed explanations."
)

ACCURATE_MODE_INSTRUCTION = (
    "ACCURATE MODE: Prioritize precision and correctness. Verify facts, calculations, "
    "and logic thoroughly. Provide concise conclusions and necessary explanations "
    "without exposing internal chain-of-thought tokens."
)


class ModelRouter:
    def __init__(self) -> None:
        self.local = OllamaProvider()
        self.cloud = GeminiProvider()
        self._installed_cache: list[str] = []
        self._cache_time: float = 0.0
        self._active_local_model: str = settings.ollama_model
        self.intelligence_mode: str = "fast"  # "fast" or "accurate"

    def set_intelligence_mode(self, mode: str) -> str:
        clean = mode.lower().strip()
        if clean in ("fast", "accurate"):
            self.intelligence_mode = clean
            log.info("Set intelligence mode: %s", self.intelligence_mode)
        return self.intelligence_mode

    def detect_mode(self, user_text: str = "") -> str:
        """Detect mode from user utterance or fall back to active setting."""
        lowered = (user_text or "").lower()
        if any(trig in lowered for trig in _ACCURATE_TRIGGERS):
            return "accurate"
        return self.intelligence_mode

    def get_mode_instruction(self, user_text: str = "") -> str:
        mode = self.detect_mode(user_text)
        return ACCURATE_MODE_INSTRUCTION if mode == "accurate" else FAST_MODE_INSTRUCTION

    def _discover_disk_manifests(self) -> list[str]:
        """Fallback: discover pulled Ollama models on disk when daemon is offline."""
        from pathlib import Path
        root = Path.home() / ".ollama" / "models" / "manifests" / "registry.ollama.ai" / "library"
        if not root.is_dir():
            return []
        found: list[str] = []
        try:
            for model_dir in root.iterdir():
                if not model_dir.is_dir():
                    continue
                for tag_file in model_dir.iterdir():
                    if tag_file.is_file():
                        found.append(f"{model_dir.name}:{tag_file.name}")
        except Exception:
            pass
        return sorted(found)

    def get_installed_models(self) -> list[str]:
        now = time.time()
        if not self._installed_cache or (now - self._cache_time) > 60:
            live = self.local.list_models()
            self._installed_cache = live if live else self._discover_disk_manifests()
            self._cache_time = now
        return self._installed_cache

    def ensure_vram_for_model(self, model_name: str) -> str:
        """Coordinate with GPUResourceManager so at most 1 heavy LLM occupies 4 GB VRAM."""
        if self._active_local_model and self._active_local_model != model_name:
            try:
                from app.models.gpu_manager import get_gpu_manager
                mgr = get_gpu_manager()
                req_mb = 2800.0 if ("4b" in model_name or "7b" in model_name or "8b" in model_name) else 1300.0
                if not mgr.can_allocate_vram(req_mb):
                    mgr.unload_idle_models(keep_models=[model_name])
            except Exception as exc:
                log.debug("VRAM coordination skipped: %s", exc)
        self._active_local_model = model_name
        return model_name

    def select_local_model(self, user_text: str = "", task: str | None = None) -> str:
        """Selects the best installed local model tailored for the task, mode, and 4GB VRAM."""
        installed = self.get_installed_models()
        t = (user_text or "").lower()
        mode = self.detect_mode(user_text)

        # Explicit task tag or detected intent
        is_coding = task == "coding" or any(h in t for h in _CODE_HINTS)
        is_reasoning = task == "reasoning" or any(h in t for h in _REASONING_HINTS) or mode == "accurate"

        if not installed:
            if mode == "fast" and not is_coding and not is_reasoning:
                return "qwen2.5:1.5b"
            return settings.ollama_model

        # 1. Coding: prefer coder model if installed
        if is_coding:
            for preferred in ("qwen2.5-coder:7b", "codellama", "deepseek-coder"):
                match = next((m for m in installed if preferred in m), None)
                if match:
                    log.info("Selected coding model: %s", match)
                    return self.ensure_vram_for_model(match)

        # 2. Complex Reasoning / ACCURATE MODE: prefer high-capability model
        if is_reasoning or mode == "accurate":
            for preferred in ("qwen3:4b", "llama3.2:3b", "qwen2.5:3b", "llama3:latest", "qwen3:8b"):
                match = next((m for m in installed if preferred in m), None)
                if match:
                    log.info("Selected accurate reasoning model: %s", match)
                    return self.ensure_vram_for_model(match)

        # 3. FAST MODE (Default): prefer small, lightweight, ultra-responsive model (60-75 tps)
        for fast in ("qwen2.5:1.5b", "llama3.2:1b"):
            match = next((m for m in installed if fast in m), None)
            if match:
                log.info("Selected fast chat model: %s", match)
                return self.ensure_vram_for_model(match)

        # 4. Fallback to settings.ollama_model
        return self.ensure_vram_for_model(settings.ollama_model)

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

    def stream_chat(self, messages: list[ChatMessage], user_text: str = "",
                    route: str | None = None, task: str | None = None, **kwargs) -> Iterator[str]:
        effective_text = user_text or (messages[-1].content if messages else "")
        choice = self.pick(effective_text, override=route)
        
        if choice == "gemini":
            try:
                yield from self.cloud.stream_chat(messages, **kwargs)
                return
            except Exception as e:
                log.warning("Gemini stream failed, falling back to local: %s", e)

        # Local streaming with task-optimized model
        if "model" not in kwargs:
            kwargs["model"] = self.select_local_model(effective_text, task=task)
        yield from self.local.stream_chat(messages, **kwargs)

    def chat(self, messages: list[ChatMessage], user_text: str = "",
             route: str | None = None, task: str | None = None, **kwargs) -> ChatResult:
        effective_text = user_text or (messages[-1].content if messages else "")
        choice = self.pick(effective_text, override=route)
        log.info("Routing decision: %s (route=%s)", choice, route or settings.model_route)

        if choice == "gemini":
            try:
                return self.cloud.chat(messages, **kwargs)
            except Exception as e:
                log.warning("Gemini failed, falling back to local: %s", e)

        # Local completion with task-optimized model
        if "model" not in kwargs:
            kwargs["model"] = self.select_local_model(effective_text, task=task)
        return self.local.chat(messages, **kwargs)
