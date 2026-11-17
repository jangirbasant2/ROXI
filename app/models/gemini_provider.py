"""Optional cloud provider via the current official SDK (`google-genai`).

Only used when GEMINI_API_KEY is set. Never imported at module load in a way
that breaks local-only installs — import is lazy.
"""
from __future__ import annotations

from typing import Iterator

from app.core.config import settings
from app.core.logger import get_logger
from app.models.base import ChatMessage, ChatResult
from app.models.thinking import ThinkingStreamFilter

log = get_logger("models.gemini")


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str | None = None, model: str | None = None):
        self.api_key = api_key if api_key is not None else settings.gemini_api_key
        self.model = model or settings.gemini_model

    def is_available(self) -> bool:
        if not self.api_key.strip():
            return False
        try:
            import google.genai  # noqa: F401
            return True
        except Exception as e:
            log.warning("google-genai SDK not installed: %s", e)
            return False

    def stream_chat(self, messages: list[ChatMessage], **kwargs) -> Iterator[str]:
        if not self.api_key.strip():
            raise RuntimeError("GEMINI_API_KEY is not set. Add it to .env to enable cloud routing.")
        try:
            from google import genai
        except Exception as e:
            raise RuntimeError(f"google-genai SDK not installed. Run: pip install google-genai ({e})")
        model = kwargs.get("model", self.model)
        log.info("Gemini stream_chat model=%s msgs=%d", model, len(messages))
        try:
            client = genai.Client(api_key=self.api_key)
            parts: list[str] = []
            for m in messages:
                if m.role == "system":
                    parts.append(f"[System instructions]\n{m.content}")
                elif m.role == "user":
                    parts.append(f"[User]\n{m.content}")
                else:
                    parts.append(f"[Assistant]\n{m.content}")
            prompt = "\n\n".join(parts)
            
            filt = ThinkingStreamFilter(probe_for_orphan=True)
            response = client.models.generate_content_stream(model=model, contents=prompt)
            for chunk in response:
                chunk_text = getattr(chunk, "text", "") or ""
                if chunk_text:
                    clean = filt.feed(chunk_text)
                    if clean:
                        yield clean
            tail = filt.finish()
            if tail:
                yield tail
        except Exception as e:
            raise RuntimeError(f"Gemini stream failed: {e}")

    def chat(self, messages: list[ChatMessage], **kwargs) -> ChatResult:
        if not self.api_key.strip():
            raise RuntimeError("GEMINI_API_KEY is not set. Add it to .env to enable cloud routing.")
        try:
            from google import genai
        except Exception as e:
            raise RuntimeError(f"google-genai SDK not installed. Run: pip install google-genai ({e})")
        model = kwargs.get("model", self.model)
        log.info("Gemini chat model=%s msgs=%d", model, len(messages))
        try:
            client = genai.Client(api_key=self.api_key)
            parts: list[str] = []
            for m in messages:
                if m.role == "system":
                    parts.append(f"[System instructions]\n{m.content}")
                elif m.role == "user":
                    parts.append(f"[User]\n{m.content}")
                else:
                    parts.append(f"[Assistant]\n{m.content}")
            prompt = "\n\n".join(parts)
            resp = client.models.generate_content(model=model, contents=prompt)
            text = (getattr(resp, "text", "") or "").strip()
            if not text:
                raise RuntimeError("Empty response from Gemini")
            from app.models.thinking import strip_think
            text = strip_think(text)
            return ChatResult(text=text, model=model, provider="gemini")
        except Exception as e:
            raise RuntimeError(f"Gemini chat failed: {e}")
