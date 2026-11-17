"""Unit tests for ROXI Personal Voice Studio, Audio Quality Validation, and Profile Persistence."""
import array
import json
import wave
import pytest
from pathlib import Path

from app.voice.profiles import PersonalVoiceStudio, AudioQualityMetrics


def _create_synthetic_wav(path: Path, duration_sec: float = 4.0, sample_rate: int = 16000, clip: bool = False) -> None:
    """Helper to synthesize a test 16-bit mono WAV file with realistic signal and noise floor."""
    n_samples = int(duration_sec * sample_rate)
    samples = array.array("h")
    for i in range(n_samples):
        # 70% active speech (12000), 30% background silence/floor (100)
        is_speech = (i % 16000) < 11200
        if is_speech:
            val = int(12000 * (1 if (i % 36) < 18 else -1))
        else:
            val = int(80 * (1 if (i % 10) < 5 else -1))

        if clip and (i % 20 == 0):
            val = 32767
        samples.append(val)

    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(samples.tobytes())


def test_audio_quality_validation_valid(tmp_path: Path):
    studio = PersonalVoiceStudio(profiles_dir=tmp_path)
    test_wav = tmp_path / "test_clean.wav"
    _create_synthetic_wav(test_wav, duration_sec=5.0, sample_rate=16000, clip=False)

    metrics = studio.validate_wav_audio(test_wav)
    assert metrics.is_valid is True
    assert metrics.duration_sec >= 4.9
    assert metrics.clipping_ratio < 0.01
    assert metrics.snr_db > 10.0
    assert metrics.sample_rate == 16000
    assert metrics.channels == 1


def test_audio_quality_validation_too_short(tmp_path: Path):
    studio = PersonalVoiceStudio(profiles_dir=tmp_path)
    test_wav = tmp_path / "test_short.wav"
    _create_synthetic_wav(test_wav, duration_sec=1.5, sample_rate=16000)

    metrics = studio.validate_wav_audio(test_wav)
    assert metrics.is_valid is False
    assert "too short" in metrics.status_message.lower()


def test_create_and_list_voice_profiles(tmp_path: Path):
    studio = PersonalVoiceStudio(profiles_dir=tmp_path)
    test_wav = tmp_path / "ref.wav"
    _create_synthetic_wav(test_wav, duration_sec=4.0)

    profile = studio.create_voice_profile(
        name="Rex Custom Voice",
        wav_bytes=test_wav.read_bytes(),
        description="Studio reference sample",
        fallback_voice="en-IN-NeerjaNeural"
    )

    assert "profile_rex_custom_voice" in profile["profile_id"]
    assert profile["name"] == "Rex Custom Voice"
    assert profile["metrics"]["is_valid"] is True

    # List profiles
    profiles = studio.list_voice_profiles()
    ids = [p["profile_id"] for p in profiles]
    assert "default_neural" in ids
    assert profile["profile_id"] in ids

    # Active profile selection
    set_res = studio.set_active_profile(profile["profile_id"])
    assert set_res["status"] == "SUCCESS"
    assert studio.get_active_profile()["profile_id"] == profile["profile_id"]
