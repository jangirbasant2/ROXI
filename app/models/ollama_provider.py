"""Local LLM via Ollama HTTP API. No hard-coded model — uses settings.ollama_model."""
from __future__ import annotations

import json
import os
import time
from typing import Iterator

import requests

from app.core.config import settings
from app.core.logger import get_logger
from app.models.base import ChatMessage, ChatResult
from app.models.thinking import ThinkingStreamFilter, strip_think

log = get_logger("models.ollama")


class OllamaProvider:
    name = "ollama"

    def __init__(self, host: str | None = None, model: str | None = None, timeout: int | None = None):
        raw_host = (host or settings.ollama_host).rstrip("/")
        # Avoid Windows IPv6 localhost resolution delay when Ollama daemon is local
        self.host = raw_host.replace("://localhost", "://127.0.0.1")
        self.model = model or settings.ollama_model
        self.timeout = timeout or settings.ollama_timeout

    def is_available(self) -> bool:
        try:
            r = requests.get(f"{self.host}/api/tags", timeout=1.5)
            return r.status_code == 200
        except Exception as e:
            log.warning("Ollama not reachable at %s: %s", self.host, e)
            return False

    def list_models(self) -> list[str]:
        try:
            r = requests.get(f"{self.host}/api/tags", timeout=2.0)
            r.raise_for_status()
            return [m.get("name", "") for m in r.json().get("models", [])]
        except Exception as e:
            log.error("Could not list Ollama models: %s", e)
            return []

    def stream_chat(self, messages: list[ChatMessage], **kwargs) -> Iterator[str]:
        """Stream safe output tokens as they become available.
        
        Applies ThinkingStreamFilter in real time so internal <think> reasoning
        is filtered before yielding to consumers.
        """
        model_name = kwargs.get("model", self.model)
        num_ctx = kwargs.get("num_ctx", int(os.getenv("OLLAMA_CTX", "2048")))
        keep_alive = os.getenv("OLLAMA_KEEP_ALIVE", "30m")
        timeout = kwargs.get("timeout", self.timeout)

        payload = {
            "model": model_name,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": True,
            "keep_alive": keep_alive,
            "options": {
                "temperature": kwargs.get("temperature", 0.3),
                "num_ctx": num_ctx,
            },
        }
        log.info("Ollama stream_chat model=%s msgs=%d ctx=%d", model_name, len(messages), num_ctx)
        
        # Only probe for orphan closing tags if model is an explicit reasoning model
        is_reasoning_model = any(k in model_name.lower() for k in ("qwq", "deepseek", "r1", "reasoning", "thinking"))
        filt = ThinkingStreamFilter(probe_for_orphan=is_reasoning_model)
        t0 = time.time()
        ttft = None
        token_count = 0

        try:
            r = requests.post(
                f"{self.host}/api/chat",
                json=payload,
                timeout=timeout,
                stream=True
            )
            r.raise_for_status()

            for line in r.iter_lines():
                if not line:
                    continue
                try:
                    data = json.loads(line)
                except Exception:
                    continue
                
                raw_chunk = data.get("message", {}).get("content", "")
                if raw_chunk:
                    clean = filt.feed(raw_chunk)
                    if clean:
                        if ttft is None:
                            ttft = time.time() - t0
                            log.info("Ollama TTFT for %s: %.3fs", model_name, ttft)
                        token_count += 1
                        yield clean

            tail = filt.finish()
            if tail:
                token_count += 1
                yield tail

            total_time = time.time() - t0
            tps = token_count / total_time if total_time > 0 else 0
            log.info("Ollama stream done (%s): tokens=%d, total=%.2fs, speed=%.1f t/s",
                     model_name, token_count, total_time, tps)

        except requests.Timeout as e:
            raise RuntimeError(f"Ollama stream timed out after {timeout}s with model {model_name}. ({e})")
        except Exception as e:
            raise RuntimeError(f"Ollama stream failed with model {model_name}: {e}")

    def chat(self, messages: list[ChatMessage], **kwargs) -> ChatResult:
        model_name = kwargs.get("model", self.model)
        # Use stream_chat to accumulate response while keeping filter logic unified and TTFT logged
        chunks: list[str] = []
        for chunk in self.stream_chat(messages, **kwargs):
            chunks.append(chunk)

        text = "".join(chunks).strip()
        if not text:
            # Fallback direct call if streaming returned empty
            num_ctx = kwargs.get("num_ctx", int(os.getenv("OLLAMA_CTX", "2048")))
            payload = {
                "model": model_name,
                "messages": [{"role": m.role, "content": m.content} for m in messages],
                "stream": False,
                "keep_alive": os.getenv("OLLAMA_KEEP_ALIVE", "30m"),
                "options": {
                    "temperature": kwargs.get("temperature", 0.3),
                    "num_ctx": num_ctx,
                },
            }
            try:
                r = requests.post(f"{self.host}/api/chat", json=payload, timeout=self.timeout)
                r.raise_for_status()
                data = r.json()
                text = strip_think(data.get("message", {}).get("content", "").strip())
            except Exception as e:
                raise RuntimeError(f"Ollama chat failed: {e}")

        if not text:
            raise RuntimeError(f"Empty response from Ollama model {model_name}")

        return ChatResult(text=text, model=model_name, provider="ollama")
