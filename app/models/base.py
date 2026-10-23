"""Provider interface shared by Ollama (local) and Gemini (cloud)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass
class ChatMessage:
    role: str  # "system" | "user" | "assistant"
    content: str


@dataclass
class ChatResult:
    text: str
    model: str
    provider: str


class ChatProvider(Protocol):
    name: str

    def is_available(self) -> bool: ...
    def chat(self, messages: list[ChatMessage], **kwargs) -> ChatResult: ...
