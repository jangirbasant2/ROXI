"""Proactive Career & Growth Check-In Scheduler (ATLAS Career Coach).

Triggers randomized, non-repetitive, helpful career & engineering nudges shortly
after startup while enforcing cooldown anti-spam guards.
"""
from __future__ import annotations

import json
import random
import time
from pathlib import Path
from typing import Any

from app.core.config import PROJECT_ROOT
from app.core.logger import get_logger

log = get_logger("agents.proactive")

DEFAULT_STATE_FILE = PROJECT_ROOT / "data" / "atlas_checkin_state.json"

CAREER_CHECKIN_PROMPTS: list[dict[str, str]] = [
    {
        "topic": "gate_consistency",
        "message": "ATLAS Check-In: What one Thermodynamics or Mechanics concept are you locking down today for GATE ME? 25 focused minutes beats 3 hours of passive scrolling.",
    },
    {
        "topic": "shipping_bias",
        "message": "ATLAS Check-In: Execution > planning. Pick one concrete coding or engineering task right now and get a working milestone in 30 minutes.",
    },
    {
        "topic": "rtu_exam_edge",
        "message": "ATLAS Check-In: Quick review check — can you write two core formulas from yesterday's lecture without looking at notes?",
    },
    {
        "topic": "ai_portfolio",
        "message": "ATLAS Check-In: What small engineering/AI capability are we shipping or testing today that strengthens your real-world portfolio?",
    },
    {
        "topic": "deep_work_sprint",
        "message": "ATLAS Check-In: First 45 minutes of the session set the tone. Close distractions and lock in one high-leverage study or build block.",
    },
    {
        "topic": "active_recall",
        "message": "ATLAS Check-In: Before starting new topics, spend 10 minutes solving one PYQ or writing a quick simulation script to test yesterday's grasp.",
    },
]


class ProactiveCareerCoach:
    """Manages ATLAS proactive randomized startup check-ins without repetitive spam."""

    def __init__(
        self,
        state_file: Path | str | None = None,
        cooldown_seconds: float = 4 * 3600.0,
        min_delay_sec: float = 18.0,
        max_delay_sec: float = 75.0,
        rng: random.Random | None = None,
    ) -> None:
        self.state_file = Path(state_file) if state_file else DEFAULT_STATE_FILE
        self.cooldown_seconds = float(cooldown_seconds)
        self.min_delay_sec = float(min_delay_sec)
        self.max_delay_sec = float(max_delay_sec)
        self.rng = rng or random.Random()
        self.state = self._load_state()

    def _load_state(self) -> dict[str, Any]:
        if self.state_file.is_file():
            try:
                return json.loads(self.state_file.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {
            "enabled": True,
            "last_checkin_ts": 0.0,
            "last_index": -1,
            "total_sent": 0,
        }

    def _save_state(self) -> None:
        try:
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            self.state_file.write_text(json.dumps(self.state, indent=2), encoding="utf-8")
        except Exception as exc:
            log.warning("Could not persist ATLAS check-in state: %s", exc)

    def set_enabled(self, enabled: bool) -> bool:
        self.state["enabled"] = bool(enabled)
        self._save_state()
        return self.state["enabled"]

    def is_enabled(self) -> bool:
        return bool(self.state.get("enabled", True))

    def choose_startup_delay(self) -> float:
        """Select a randomized startup delay in seconds."""
        lo = min(self.min_delay_sec, self.max_delay_sec)
        hi = max(self.min_delay_sec, self.max_delay_sec)
        return round(self.rng.uniform(lo, hi), 2)

    def can_trigger(self, now_ts: float | None = None) -> bool:
        """Return True only if enabled and cooldown has elapsed."""
        if not self.is_enabled():
            return False
        now = time.time() if now_ts is None else now_ts
        last_ts = float(self.state.get("last_checkin_ts", 0.0) or 0.0)
        return (now - last_ts) >= self.cooldown_seconds

    def generate_checkin(
        self,
        active_app: dict[str, Any] | None = None,
        now_ts: float | None = None,
        force: bool = False,
    ) -> dict[str, Any] | None:
        """Pick a non-repeating career coach check-in nudge and update cooldown state."""
        now = time.time() if now_ts is None else now_ts
        if not force and not self.can_trigger(now_ts=now):
            return None

        last_idx = int(self.state.get("last_index", -1))
        choices = [i for i in range(len(CAREER_CHECKIN_PROMPTS)) if i != last_idx]
        idx = self.rng.choice(choices) if choices else 0
        chosen = CAREER_CHECKIN_PROMPTS[idx]
        msg = chosen["message"]

        # Context-aware subtle tailoring without spam
        proc = (active_app or {}).get("process_name", "").lower()
        if "code" in proc:
            msg += " (Notice VS Code is open — ship one clean tested function today.)"
        elif "acad" in proc or "matlab" in proc:
            msg += " (Notice engineering CAD/MATLAB active — document your key assumption!)"

        self.state["last_checkin_ts"] = now
        self.state["last_index"] = idx
        self.state["total_sent"] = int(self.state.get("total_sent", 0)) + 1
        self._save_state()

        log.info("Generated ATLAS startup check-in [%s] (#%d)", chosen["topic"], self.state["total_sent"])
        return {
            "agent_id": "atlas",
            "agent_name": "ATLAS",
            "topic": chosen["topic"],
            "message": msg,
            "timestamp": now,
        }


_proactive_singleton: ProactiveCareerCoach | None = None


def get_proactive_coach() -> ProactiveCareerCoach:
    global _proactive_singleton
    if _proactive_singleton is None:
        _proactive_singleton = ProactiveCareerCoach()
    return _proactive_singleton
