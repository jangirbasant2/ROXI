"""Role-based authorization for Telegram (and future interfaces).

Roles: OWNER > AUTHORIZED > NORMAL.
- Identity is by numeric Telegram user ID, never username alone.
- Owner binds on first sighting: if the message comes from the configured
  owner USERNAME and no ID is bound yet, we bind that numeric ID to the owner
  (persisted in data/owner_binding.json) and enforce the ID afterwards.
- AUTHORIZED_USER_IDS (comma ids in .env) get file/study powers, no dangerous ops.
- NORMAL: locked-down chat only (stranger policy), uploads refused.
"""
from __future__ import annotations

import json
import os
from enum import Enum
from pathlib import Path

from app.core.config import PROJECT_ROOT
from app.core.logger import get_logger
from app.memory.profile import owner_username

log = get_logger("security.roles")

BINDING = PROJECT_ROOT / "data" / "owner_binding.json"


class Role(str, Enum):
    OWNER = "owner"
    AUTHORIZED = "authorized"
    NORMAL = "normal"


def _env_owner_id() -> str:
    return os.getenv("OWNER_TELEGRAM_ID", "").strip()


def _authorized_ids() -> set[str]:
    raw = os.getenv("AUTHORIZED_USER_IDS", "").strip()
    return {x.strip() for x in raw.split(",") if x.strip()} if raw else set()


def _bound_owner_id() -> str:
    for src in (_env_owner_id(),):
        if src:
            return src
    try:
        return str(json.loads(BINDING.read_text(encoding="utf-8")).get("owner_id", ""))
    except Exception:
        return ""


def _bind_owner(user_id: str) -> None:
    BINDING.parent.mkdir(parents=True, exist_ok=True)
    BINDING.write_text(json.dumps({"owner_id": str(user_id)}))
    log.info("Owner ID bound: %s", str(user_id)[:4] + "***")


def resolve_role(user_id: str | int, username: str = "") -> Role:
    uid = str(user_id or "")
    bound = _bound_owner_id()
    if bound and uid == bound:
        return Role.OWNER
    if not bound and uid and username and username.strip().lstrip("@").lower() == owner_username():
        _bind_owner(uid)  # first sighting: bind numeric ID, enforce it after
        return Role.OWNER
    if uid and uid in _authorized_ids():
        return Role.AUTHORIZED
    return Role.NORMAL


def can_upload(role: Role) -> bool:
    return role in (Role.OWNER, Role.AUTHORIZED)


def can_dangerous(role: Role) -> bool:
    return role == Role.OWNER
