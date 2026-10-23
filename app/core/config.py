"""Central configuration. Model names are NEVER hard-coded — they come from env."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _workspace_default() -> Path:
    override = os.getenv("ROXI_WORKSPACE", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return PROJECT_ROOT


def _extra_dirs() -> list[Path]:
    raw = os.getenv("ROXI_EXTRA_ALLOWED_DIRS", "").strip()
    if not raw:
        return []
    parts = [p.strip().strip('"') for p in raw.replace(",", ";").split(";")]
    out: list[Path] = []
    for p in parts:
        if p:
            try:
                out.append(Path(p).expanduser().resolve())
            except Exception:
                continue
    return out


@dataclass
class Settings:
    ollama_host: str = field(default_factory=lambda: os.getenv("OLLAMA_HOST", "http://localhost:11434"))
    ollama_model: str = field(default_factory=lambda: os.getenv("OLLAMA_MODEL", "qwen2.5:3b"))
    ollama_timeout: int = field(default_factory=lambda: int(os.getenv("OLLAMA_TIMEOUT_SECONDS", "120")))

    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    gemini_model: str = field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-2.5-flash"))

    model_route: str = field(default_factory=lambda: os.getenv("MODEL_ROUTE", "auto").lower())

    workspace: Path = field(default_factory=_workspace_default)
    extra_allowed_dirs: list[Path] = field(default_factory=_extra_dirs)

    auto_approve_l0: bool = field(default_factory=lambda: os.getenv("AUTO_APPROVE_LEVEL0", "true").lower() == "true")
    auto_approve_l1: bool = field(default_factory=lambda: os.getenv("AUTO_APPROVE_LEVEL1", "true").lower() == "true")
    require_confirm_l2: bool = field(default_factory=lambda: os.getenv("REQUIRE_CONFIRMATION_LEVEL2", "true").lower() == "true")
    require_confirm_l3: bool = field(default_factory=lambda: os.getenv("REQUIRE_CONFIRMATION_LEVEL3", "true").lower() == "true")

    max_steps: int = field(default_factory=lambda: int(os.getenv("MAX_STEPS", "12")))
    task_timeout: int = field(default_factory=lambda: int(os.getenv("TASK_TIMEOUT_SECONDS", "300")))

    log_level: str = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO"))

    @property
    def has_gemini(self) -> bool:
        return bool(self.gemini_api_key.strip())


settings = Settings()
