"""ROXI Multi-Personality Management Engine & Intelligent Task Router.

Manages the 4 specialized AI companions:
- REX: The Brutally Honest Companion (Everyday questions, casual banter, productivity, roasts)
- ARIA: The Intelligent Mentor (Engineering, thermodynamics, mechanics, GATE prep, coding)
- EVA: The Social and Relationship Coach (Communication, social confidence, emotional intelligence, roleplay)
- VICTOR: The Business Strategist (Entrepreneurship, startup models, market validation, financial strategy)

Supports:
- Automatic task intent classification and dynamic companion routing
- Manual selection with user override
- Isolated per-character conversation transcripts
- Shared underlying user long-term memory
- Persistent state management across sessions
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

from app.core.config import PROJECT_ROOT

log = logging.getLogger("personalities.manager")

PERSONALITIES_DIR = Path(__file__).resolve().parent
STATE_FILE = PROJECT_ROOT / "data" / "personality_state.json"
TRANSCRIPTS_FILE = PROJECT_ROOT / "data" / "sessions" / "persona_transcripts.json"

AVAILABLE_PERSONALITIES = ("rex", "aria", "eva", "victor")
VALID_AVATAR_MODES = ("eyes", "character", "orb", "off")
VALID_ROUTING_MODES = ("auto", "manual")


class PersonalityManager:
    """Singleton manager for ROXI's multi-personality ecosystem and auto-routing."""

    def __init__(self) -> None:
        self._configs: dict[str, dict[str, Any]] = {}
        self._voices: dict[str, dict[str, Any]] = {}
        self._animations: dict[str, dict[str, Any]] = {}
        self._transcripts: dict[str, list[dict[str, str]]] = {p: [] for p in AVAILABLE_PERSONALITIES}

        self._load_all_configurations()

        # Default state
        self.active_id: str = "rex"
        self.avatar_mode: str = "eyes"
        self.routing_mode: str = "auto"
        self.last_routing_reason: str = "General Companion & Daily Assistance"

        self._load_state()
        self._load_transcripts()

    def _load_all_configurations(self) -> None:
        """Loads JSON configs from each personality directory."""
        for pid in AVAILABLE_PERSONALITIES:
            p_dir = PERSONALITIES_DIR / pid
            if not p_dir.is_dir():
                continue

            p_json = p_dir / "personality.json"
            v_json = p_dir / "voice.json"
            a_json = p_dir / "animation.json"

            if p_json.is_file():
                try:
                    self._configs[pid] = json.loads(p_json.read_text(encoding="utf-8"))
                except Exception as e:
                    log.warning("Failed to load personality.json for %s: %s", pid, e)

            if v_json.is_file():
                try:
                    self._voices[pid] = json.loads(v_json.read_text(encoding="utf-8"))
                except Exception as e:
                    log.warning("Failed to load voice.json for %s: %s", pid, e)

            if a_json.is_file():
                try:
                    self._animations[pid] = json.loads(a_json.read_text(encoding="utf-8"))
                except Exception as e:
                    log.warning("Failed to load animation.json for %s: %s", pid, e)

    def _load_state(self) -> None:
        """Loads persisted user selection from disk."""
        if STATE_FILE.is_file():
            try:
                data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
                saved_id = data.get("active_id", "rex")
                if saved_id in AVAILABLE_PERSONALITIES:
                    self.active_id = saved_id
                saved_mode = data.get("avatar_mode", "character")
                if saved_mode in VALID_AVATAR_MODES:
                    self.avatar_mode = saved_mode
                saved_routing = data.get("routing_mode", "auto")
                if saved_routing in VALID_ROUTING_MODES:
                    self.routing_mode = saved_routing
                self.last_routing_reason = data.get("last_routing_reason", "General Companion")
                log.info("Loaded personality state: id=%s mode=%s routing=%s", self.active_id, self.avatar_mode, self.routing_mode)
                return
            except Exception as e:
                log.warning("Could not read personality_state.json: %s", e)

        # Fallback to defaults
        self.active_id = "rex"
        self.avatar_mode = "eyes"
        self.routing_mode = "auto"
        self.last_routing_reason = "General Companion & Daily Assistance"

    def _save_state(self) -> None:
        """Persists current selection to disk."""
        try:
            STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "active_id": self.active_id,
                "avatar_mode": self.avatar_mode,
                "routing_mode": self.routing_mode,
                "last_routing_reason": self.last_routing_reason,
            }
            STATE_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except Exception as e:
            log.warning("Failed to save personality state: %s", e)

    def _load_transcripts(self) -> None:
        """Loads isolated per-character conversation histories from disk."""
        if TRANSCRIPTS_FILE.is_file():
            try:
                data = json.loads(TRANSCRIPTS_FILE.read_text(encoding="utf-8"))
                for pid in AVAILABLE_PERSONALITIES:
                    if pid in data and isinstance(data[pid], list):
                        self._transcripts[pid] = data[pid][-30:]
            except Exception as e:
                log.warning("Failed to load transcripts: %s", e)

    def _save_transcripts(self) -> None:
        """Persists conversation histories."""
        try:
            TRANSCRIPTS_FILE.parent.mkdir(parents=True, exist_ok=True)
            TRANSCRIPTS_FILE.write_text(json.dumps(self._transcripts, indent=2), encoding="utf-8")
        except Exception as e:
            log.warning("Failed to save transcripts: %s", e)

    def add_transcript_message(self, persona: str, role: str, content: str) -> None:
        """Appends a message to a specific companion's transcript."""
        pid = persona.lower().strip()
        if pid not in self._transcripts:
            pid = self.active_id
        self._transcripts[pid].append({"role": role, "content": content})
        if len(self._transcripts[pid]) > 40:
            self._transcripts[pid] = self._transcripts[pid][-40:]
        self._save_transcripts()

    def get_transcript(self, persona: str | None = None, limit: int = 12) -> list[dict[str, str]]:
        """Returns recent messages for the given or active companion."""
        pid = (persona or self.active_id).lower().strip()
        return self._transcripts.get(pid, [])[-limit:]

    def clear_transcript(self, persona: str | None = None) -> None:
        """Clears transcript for one or all personas."""
        if persona and persona in self._transcripts:
            self._transcripts[persona] = []
        else:
            self._transcripts[self.active_id] = []
        self._save_transcripts()

    # ──────────────────────────────────────────────
    # Intelligent Routing Engine
    # ──────────────────────────────────────────────

    def classify_intent(self, text: str) -> tuple[str, str]:
        """Analyzes query intent and identifies the best companion and rationale."""
        t = (text or "").lower()

        # 1. ARIA: Engineering, Science, Coding & Academics
        aria_keywords = [
            "thermodynamics", "carnot", "cycle", "entropy", "enthalpy", "refrigeration",
            "mechanics of solids", "som", "material science", "stress", "strain",
            "beam", "shear force", "bending moment", "young's modulus", "fluid mechanics",
            "heat transfer", "gate", "rtu", "b.tech", "engineering", "matlab",
            "python", "coding", "algorithm", "syntax", "debug", "function", "class",
            "calculus", "differential", "derivative", "integral", "formula", "derivation",
            "teach me", "explain concept", "tutor", "physics", "first principles", "quiz",
        ]
        if any(re.search(r"\b" + re.escape(k) + r"\b", t) for k in aria_keywords):
            return "aria", "Engineering & Technical Tutoring"

        # 2. EVA: Social Dynamics, Communication & Relationships
        eva_keywords = [
            "awkward", "social", "friend", "friends", "friendship", "dating", "relationship",
            "crush", "girlfriend", "boyfriend", "talk to", "stranger", "conversation practice",
            "communicate", "social skills", "confidence", "anxiety", "nervous", "introvert",
            "feelings", "emotions", "interview practice", "public speaking", "speech",
            "body language", "conflict", "boundaries", "roleplay", "role play",
        ]
        if any(re.search(r"\b" + re.escape(k) + r"\b", t) for k in eva_keywords):
            return "eva", "Social Intelligence & Relationship Coaching"

        # 3. VICTOR: Business Strategy, Startups & Entrepreneurship
        victor_keywords = [
            "startup", "business", "company", "founder", "investor", "pitch", "pitch deck",
            "revenue", "cost", "profit", "margins", "unit economics", "cac", "ltv",
            "finance", "financial model", "market research", "competitor", "tam", "sam",
            "sales", "pricing", "marketing strategy", "b2b", "b2c", "mvp", "venture",
            "negotiation", "business model", "equity", "valuation", "operations",
        ]
        if any(re.search(r"\b" + re.escape(k) + r"\b", t) for k in victor_keywords):
            return "victor", "Business Strategy & Startup Mentorship"

        # 4. REX: General Purpose, Everyday Assistance & Banter
        return "rex", "General Companion & Daily Assistance"

    def auto_route(self, text: str) -> tuple[dict[str, Any], str, bool]:
        """Automatically routes to the best companion if in auto mode.

        Returns (active_personality_dict, routing_reason, was_switched_flag).
        """
        if self.routing_mode == "auto":
            target_pid, reason = self.classify_intent(text)
            was_switched = False
            if target_pid != self.active_id:
                log.info("Auto-routing triggered: %s -> %s (Reason: %s)", self.active_id, target_pid, reason)
                self.active_id = target_pid
                self.last_routing_reason = reason
                self._save_state()
                was_switched = True
            else:
                self.last_routing_reason = reason
            return self.get_active_personality(), reason, was_switched

        # Manual mode: preserve user's explicit choice
        return self.get_active_personality(), f"Manual Mode ({self.active_id.upper()})", False

    # ──────────────────────────────────────────────
    # Companion Accessors & Control
    # ──────────────────────────────────────────────

    def list_personalities(self) -> list[dict[str, Any]]:
        """Returns metadata for all available personalities for UI cards."""
        out = []
        for pid in AVAILABLE_PERSONALITIES:
            cfg = self._configs.get(pid, {})
            voice = self._voices.get(pid, {})
            anim = self._animations.get(pid, {})
            out.append({
                "id": pid,
                "name": cfg.get("name", pid.upper()),
                "title": cfg.get("title", ""),
                "tagline": cfg.get("tagline", ""),
                "description": cfg.get("description", ""),
                "color_scheme": cfg.get("color_scheme", {}),
                "voice": {
                    "voice_en": voice.get("voice_en"),
                    "voice_hi": voice.get("voice_hi"),
                    "preview_text": voice.get("preview_text", ""),
                },
                "avatar_mode": self.avatar_mode if pid == self.active_id else anim.get("avatar_mode", "character"),
                "is_active": (pid == self.active_id),
            })
        return out

    def get_active_personality(self) -> dict[str, Any]:
        """Returns the full active personality bundle."""
        cfg = self._configs.get(self.active_id, {})
        voice = self._voices.get(self.active_id, {})
        anim = self._animations.get(self.active_id, {})
        return {
            "id": self.active_id,
            "name": cfg.get("name", self.active_id.upper()),
            "title": cfg.get("title", ""),
            "tagline": cfg.get("tagline", ""),
            "description": cfg.get("description", ""),
            "color_scheme": cfg.get("color_scheme", {}),
            "voice": voice,
            "animation": anim,
            "avatar_mode": self.avatar_mode,
            "routing_mode": self.routing_mode,
            "routing_reason": self.last_routing_reason,
        }

    def get_system_prompt(self, persona_id: str | None = None) -> str:
        """Returns the specialized system prompt for the specified or active companion."""
        pid = (persona_id or self.active_id).lower().strip()
        cfg = self._configs.get(pid, {})
        return cfg.get("system_prompt", "")

    def get_voice_params(self, text: str = "", persona_id: str | None = None) -> tuple[str, str, str, str]:
        """Returns (voice_name, rate, pitch, volume) for the specified or active companion."""
        pid = (persona_id or self.active_id).lower().strip()
        voice_cfg = self._voices.get(pid, {})
        rate = voice_cfg.get("rate", "+0%")
        pitch = voice_cfg.get("pitch", "+0Hz")
        volume = voice_cfg.get("volume", "+0%")

        # Language detection (Devanagari / Hinglish)
        has_devanagari = any("\u0900" <= ch <= "\u097F" for ch in text)
        is_hindi = has_devanagari
        if not is_hindi:
            hindi_keywords = {
                "aap", "kya", "hai", "hain", "kaise", "karo", "batao", "nahi",
                "mera", "meri", "yeh", "woh", "accha", "shukriya", "namaste",
            }
            words = set(text.lower().split())
            if len(words.intersection(hindi_keywords)) >= 2:
                is_hindi = True

        voice_name = voice_cfg.get("voice_hi" if is_hindi else "voice_en")
        if not voice_name:
            voice_name = "en-US-AndrewNeural" if pid in ("rex", "victor") else "en-US-AvaNeural"

        return voice_name, rate, pitch, volume

    def set_active_personality(self, personality_id: str) -> dict[str, Any]:
        """Manually switches active personality without restarting."""
        clean_id = personality_id.lower().strip()
        if clean_id not in AVAILABLE_PERSONALITIES:
            raise ValueError(f"Invalid personality '{personality_id}'. Available: {AVAILABLE_PERSONALITIES}")

        self.active_id = clean_id
        self.last_routing_reason = f"Manually Selected ({clean_id.upper()})"
        self._save_state()
        log.info("Active companion set to: %s", self.active_id)
        return self.get_active_personality()

    def set_avatar_mode(self, mode: str) -> dict[str, Any]:
        """Changes display appearance between Character, Orb, and Off."""
        clean_mode = mode.lower().strip()
        if clean_mode not in VALID_AVATAR_MODES:
            raise ValueError(f"Invalid avatar mode '{mode}'. Available: {VALID_AVATAR_MODES}")

        self.avatar_mode = clean_mode
        self._save_state()
        log.info("Avatar mode set to: %s", self.avatar_mode)
        return self.get_active_personality()

    def set_routing_mode(self, mode: str) -> dict[str, Any]:
        """Switches between Auto-Routing (AI Intent) and Manual Mode."""
        clean_mode = mode.lower().strip()
        if clean_mode not in VALID_ROUTING_MODES:
            raise ValueError(f"Invalid routing mode '{mode}'. Available: {VALID_ROUTING_MODES}")

        self.routing_mode = clean_mode
        self._save_state()
        log.info("Routing mode set to: %s", self.routing_mode)
        return self.get_active_personality()


# Singleton instance
personality_manager = PersonalityManager()
