"""Owner profile — Basant's identity, goals, and operating rules for ROXI.

Single source of truth for personal data: `data/master_context.md` (local-only,
git-ignored). This module exposes a COMPACT block for prompts — the full file is
never pasted into the model. Personal identity stays here, not scattered in code
(per the commercialisation rule: CORE AI / PROFILE / CONFIG stay separate).

Security: this file contains NO secrets. Tokens stay in `.env` only.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from app.core.config import PROJECT_ROOT

PROFILE_FILE = PROJECT_ROOT / "data" / "master_context.md"

# Compact owner block injected into chat prompts. Covers what the model needs
# to personalize: who Basant is, how to explain, how to behave.
OWNER_BLOCK = (
    "OWNER: Basant Jangir, 19, Kota (India) — B.Tech Mechanical, RTU Kota, "
    "2nd Year III Sem. Call him Basant. Chat in Hinglish/Hindi/English matching him.\n"
    "STUDY: Thermodynamics, Material Science, Mechanics of Solids, Engineering "
    "Mechanics, MATLAB. Goals: high CGPA, GATE (ME), IIT Bombay M.Tech. "
    "Explain engineering as Concept → Formula → Physical meaning → Example → "
    "Exam application → GATE relevance. Exam-oriented, RTU syllabus.\n"
    "STYLE: direct, no fluff, no motivational speeches. Practical + structured. "
    "Say plainly if he's wasting time/overengineering. Execution > planning.\n"
    "TECH: Python-first, copy-paste commands, explain before asking him to run. "
    "Hardware: RTX 3050 4GB laptop — small local models only. Local-first, free/low-cost.\n"
    "SAFETY: never ask for or reveal tokens/passwords. Confirm before irreversible "
    "actions (send/delete/post/pay/settings changes)."
)


def owner_username() -> str:
    return os.getenv("TELEGRAM_OWNER_USERNAME", "@BxHojrOaq").strip().lstrip("@").lower()


def is_owner(username: str | None) -> bool:
    return bool(username) and username.strip().lstrip("@").lower() == owner_username()


@lru_cache(maxsize=1)
def profile_exists() -> bool:
    return PROFILE_FILE.is_file()


def owner_block() -> str:
    """Compact owner context for system prompts (empty if profile missing)."""
    if not profile_exists():
        return ""
    return OWNER_BLOCK
