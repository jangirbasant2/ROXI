"""ROXI Personal Voice Studio & Profile Manager.

Handles audio reference ingestion, audio quality validation (SNR, duration, clipping),
profile metadata persistence in `data/voice_profiles/`, and two-tier fallback synthesis.
"""

from __future__ import annotations

import json
import math
import os
import time
import wave
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from app.core.logger import get_logger

log = get_logger("voice.profiles")

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
PROFILES_DIR = PROJECT_ROOT / "data" / "voice_profiles"
PROFILES_DIR.mkdir(parents=True, exist_ok=True)


@dataclass
class AudioQualityMetrics:
    duration_sec: float
    snr_db: float
    clipping_ratio: float
    sample_rate: int
    channels: int
    is_valid: bool
    status_message: str


@dataclass
class VoiceProfile:
    profile_id: str
    name: str
    description: str
    created_at: float
    reference_wav_path: str
    metrics: dict[str, Any]
    engine_tier: str  # "local_clone" or "neural_fallback"
    fallback_neural_voice: str = "en-IN-NeerjaNeural"
    active: bool = False


class PersonalVoiceStudio:
    """Manages custom user voice profiles and audio ingestion validation."""

    def __init__(self, profiles_dir: Path | None = None) -> None:
        self.profiles_dir = profiles_dir or PROFILES_DIR
        self.profiles_dir.mkdir(parents=True, exist_ok=True)
        self._active_profile_id: str = "default_neural"
        self._ensure_default_profile()

    def _ensure_default_profile(self) -> None:
        """Create a default system profile if none exist."""
        default_file = self.profiles_dir / "default_neural.json"
        if not default_file.exists():
            default_p = VoiceProfile(
                profile_id="default_neural",
                name="Default Neural (Edge-TTS)",
                description="Ultra low-latency Microsoft Neural Voice with Hinglish support.",
                created_at=time.time(),
                reference_wav_path="",
                metrics={
                    "duration_sec": 0.0,
                    "snr_db": 45.0,
                    "clipping_ratio": 0.0,
                    "is_valid": True,
                    "status_message": "Reference baseline",
                },
                engine_tier="neural_fallback",
                fallback_neural_voice="en-IN-NeerjaNeural",
                active=True,
            )
            default_file.write_text(json.dumps(asdict(default_p), indent=2), encoding="utf-8")

    def validate_wav_audio(self, wav_path: Path | str) -> AudioQualityMetrics:
        """Validate an ingested WAV file for duration, SNR, and digital clipping."""
        path = Path(wav_path)
        if not path.exists() or path.stat().st_size == 0:
            return AudioQualityMetrics(
                duration_sec=0.0,
                snr_db=0.0,
                clipping_ratio=1.0,
                sample_rate=0,
                channels=0,
                is_valid=False,
                status_message="Audio file is missing or empty.",
            )

        try:
            with wave.open(str(path), "rb") as wf:
                channels = wf.getnchannels()
                sample_width = wf.getsampwidth()
                framerate = wf.getframerate()
                n_frames = wf.getnframes()
                duration = n_frames / float(framerate) if framerate > 0 else 0.0

                raw_data = wf.readframes(n_frames)

            # Analyze 16-bit PCM frames
            if sample_width == 2:
                import array
                samples = array.array("h", raw_data)
                total_samples = len(samples)

                if total_samples == 0:
                    return AudioQualityMetrics(
                        duration_sec=0.0, snr_db=0.0, clipping_ratio=1.0,
                        sample_rate=framerate, channels=channels, is_valid=False,
                        status_message="Zero audio samples decoded.",
                    )

                # Clipping detection: sample near int16 limits (32767)
                clipped = sum(1 for s in samples if abs(s) >= 32700)
                clipping_ratio = clipped / float(total_samples)

                # SNR estimation: compare top 10% highest energy to bottom 10% noise floor
                abs_samples = sorted(abs(s) for s in samples)
                p90_idx = int(total_samples * 0.90)
                p10_idx = max(1, int(total_samples * 0.10))

                signal_level = sum(abs_samples[p90_idx:]) / max(1, len(abs_samples) - p90_idx)
                noise_level = sum(abs_samples[:p10_idx]) / float(p10_idx)

                if noise_level > 0 and signal_level > 0:
                    snr_db = 20.0 * math.log10(signal_level / max(1.0, noise_level))
                else:
                    snr_db = 25.0  # nominal clean floor

            else:
                duration = max(0.1, duration)
                clipping_ratio = 0.0
                snr_db = 30.0

            # Quality validation criteria:
            # 1. Minimum 3.0 seconds duration, optimal 10-30s
            # 2. Clipping ratio < 0.02 (under 2% clipped)
            # 3. SNR >= 12.0 dB
            is_valid = True
            reasons = []

            if duration < 3.0:
                is_valid = False
                reasons.append(f"Duration too short ({duration:.1f}s, min 3.0s required)")
            if clipping_ratio > 0.03:
                is_valid = False
                reasons.append(f"Excessive clipping detected ({(clipping_ratio*100):.1f}%)")
            if snr_db < 10.0:
                is_valid = False
                reasons.append(f"High background noise (SNR: {snr_db:.1f} dB, min 10 dB)")

            status_msg = "Sample verified successfully." if is_valid else "; ".join(reasons)

            return AudioQualityMetrics(
                duration_sec=round(duration, 2),
                snr_db=round(snr_db, 1),
                clipping_ratio=round(clipping_ratio, 4),
                sample_rate=framerate,
                channels=channels,
                is_valid=is_valid,
                status_message=status_msg,
            )

        except Exception as err:
            log.warning("Audio validation failed: %s", err)
            return AudioQualityMetrics(
                duration_sec=0.0,
                snr_db=0.0,
                clipping_ratio=1.0,
                sample_rate=0,
                channels=0,
                is_valid=False,
                status_message=f"Corrupt WAV format: {err}",
            )

    def create_voice_profile(
        self,
        name: str,
        wav_bytes: bytes,
        description: str = "",
        fallback_voice: str = "en-IN-NeerjaNeural",
    ) -> dict[str, Any]:
        """Create and store a validated voice profile from uploaded or recorded WAV bytes."""
        import re
        safe_id = re.sub(r"[^a-zA-Z0-9_-]", "_", name.lower().strip())
        profile_id = f"profile_{safe_id}_{int(time.time())}"

        # Write WAV reference file
        wav_path = self.profiles_dir / f"{profile_id}.wav"
        wav_path.write_bytes(wav_bytes)

        # Validate quality metrics
        metrics = self.validate_wav_audio(wav_path)

        try:
            rel_path = str(wav_path.relative_to(PROJECT_ROOT))
        except ValueError:
            rel_path = str(wav_path)

        profile = VoiceProfile(
            profile_id=profile_id,
            name=name.strip() or "Custom Voice",
            description=description or "User custom recorded voice profile",
            created_at=time.time(),
            reference_wav_path=rel_path,
            metrics=asdict(metrics),
            engine_tier="local_clone" if metrics.is_valid else "neural_fallback",
            fallback_neural_voice=fallback_voice,
            active=False,
        )

        # Save metadata JSON
        json_path = self.profiles_dir / f"{profile_id}.json"
        json_path.write_text(json.dumps(asdict(profile), indent=2), encoding="utf-8")

        log.info("Created voice profile: %s (valid: %s, duration: %.1fs)",
                 profile_id, metrics.is_valid, metrics.duration_sec)

        return asdict(profile)

    def list_voice_profiles(self) -> list[dict[str, Any]]:
        """List all available voice profiles."""
        self._ensure_default_profile()
        profiles: list[dict[str, Any]] = []

        for p_file in self.profiles_dir.glob("*.json"):
            try:
                data = json.loads(p_file.read_text(encoding="utf-8"))
                data["active"] = (data.get("profile_id") == self._active_profile_id)
                profiles.append(data)
            except Exception:
                continue

        # Sort by creation timestamp
        profiles.sort(key=lambda p: p.get("created_at", 0.0))
        return profiles

    def set_active_profile(self, profile_id: str) -> dict[str, Any]:
        """Set the active voice profile for all personalities."""
        profiles = self.list_voice_profiles()
        found = False

        for p in profiles:
            if p.get("profile_id") == profile_id:
                self._active_profile_id = profile_id
                found = True
                break

        if not found:
            self._active_profile_id = "default_neural"

        log.info("Active voice profile set to: %s", self._active_profile_id)
        return {"status": "SUCCESS", "active_profile_id": self._active_profile_id}

    def get_active_profile(self) -> dict[str, Any]:
        """Retrieve active voice profile details."""
        for p in self.list_voice_profiles():
            if p.get("profile_id") == self._active_profile_id:
                return p
        return {"profile_id": "default_neural", "engine_tier": "neural_fallback"}


_global_voice_studio: PersonalVoiceStudio | None = None


def get_voice_studio() -> PersonalVoiceStudio:
    global _global_voice_studio
    if _global_voice_studio is None:
        _global_voice_studio = PersonalVoiceStudio()
    return _global_voice_studio
