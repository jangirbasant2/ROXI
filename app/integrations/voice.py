"""Voice pipeline — speech-to-text in, text-to-speech out.

- STT: faster-whisper, fully LOCAL (model ROXI_STT_MODEL, default "base" ~145 MB,
  downloaded once to ~/.cache). Handles Telegram .oga voice notes directly.
- TTS: edge-tts, natural voices incl. Hindi (voice ROXI_TTS_VOICE, default
  "hi-IN-SwaraNeural"). Needs internet — same as Telegram itself.
  Output is an MP3 file, sent via Telegram sendAudio.

Both libraries are imported LAZILY so the rest of ROXI works without them:
  pip install faster-whisper edge-tts
"""
from __future__ import annotations

import os
from pathlib import Path

from app.core.logger import get_logger

log = get_logger("integrations.voice")


def stt_model() -> str:
    return os.getenv("ROXI_STT_MODEL", "base").strip() or "base"


def tts_voice() -> str:
    return os.getenv("ROXI_TTS_VOICE", "hi-IN-SwaraNeural").strip() or "hi-IN-SwaraNeural"


def transcribe_file(path: str | Path, language: str = "hi") -> str:
    """Speech → text. language='hi' covers Hindi+Hinglish; falls back to auto."""
    try:
        from faster_whisper import WhisperModel
    except Exception:
        raise RuntimeError("Voice input needs: pip install faster-whisper")
    p = str(path)
    log.info("Transcribing %s with faster-whisper/%s", Path(p).name, stt_model())
    try:
        model = WhisperModel(stt_model(), device="cpu", compute_type="int8")
        segments, info = model.transcribe(p, language=language, beam_size=5)
        text = " ".join(s.text.strip() for s in segments).strip()
        log.info("Transcribed (%s, %.1fs audio) chars=%d",
                 info.language, info.duration, len(text))
        if not text:
            # retry with auto-detect (speaker may use pure English)
            segments, _ = model.transcribe(p, beam_size=5)
            text = " ".join(s.text.strip() for s in segments).strip()
        return text or "[inaudible]"
    except Exception as e:
        log.error("Transcription failed: %s", e)
        raise RuntimeError(f"Could not transcribe voice message: {e}")


PIPER_VOICE_URLS = (
    "https://huggingface.co/rhasspy/piper-voices/resolve/main/hi/hi_IN/pratham/medium/hi_IN-pratham-medium.onnx",
    "https://huggingface.co/rhasspy/piper-voices/resolve/main/hi/hi_IN/pratham/medium/hi_IN-pratham-medium.onnx.json",
)


def _download(url: str, dest: Path, retries: int = 4) -> None:
    """Resumable download with retries (for flaky connections)."""
    import requests
    import time
    part = dest.with_suffix(dest.suffix + ".part")
    for attempt in range(1, retries + 1):
        try:
            have = part.stat().st_size if part.is_file() else 0
            headers = {"Range": f"bytes={have}-"} if have else {}
            log.info("Downloading %s (attempt %d, resume from %d)", dest.name, attempt, have)
            with requests.get(url, headers=headers, timeout=120, stream=True) as r:
                r.raise_for_status()
                mode = "ab" if have and r.status_code == 206 else "wb"
                with part.open(mode) as f:
                    for chunk in r.iter_content(chunk_size=256 * 1024):
                        if chunk:
                            f.write(chunk)
            part.replace(dest)
            return
        except Exception as e:
            log.warning("Download attempt %d failed: %s", attempt, e)
            time.sleep(2 * attempt)
    raise RuntimeError(f"Could not download {dest.name} after {retries} tries.")


def _ensure_piper_voice() -> Path:
    """Download offline Hindi Piper voice once (~63 MB) to data/voices/."""
    from app.core.config import PROJECT_ROOT
    d = PROJECT_ROOT / "data" / "voices"
    d.mkdir(parents=True, exist_ok=True)
    for url in PIPER_VOICE_URLS:
        dest = d / url.rsplit("/", 1)[-1]
        if dest.is_file() and dest.stat().st_size > 1000 and not dest.with_suffix(dest.suffix + ".part").is_file():
            continue
        _download(url, dest)
    return d / "hi_IN-pratham-medium.onnx"


def _speak_piper(clean: str, out: Path) -> Path:
    try:
        import lameenc
        from piper import PiperVoice
    except Exception:
        raise RuntimeError("Offline voice needs: pip install piper-tts lameenc")
    import wave
    onnx = _ensure_piper_voice()
    v = PiperVoice.load(str(onnx))
    rate = v.config.sample_rate
    # synthesize sentence-by-sentence into one WAV (Piper likes short chunks)
    import re
    chunks = [c.strip() for c in re.split(r"(?<=[.!?।])\s+", clean) if c.strip()] or [clean]
    pcm_parts: list[bytes] = []
    for ch in chunks:
        for audio in v.synthesize(ch[:400]):
            pcm_parts.append(audio.audio_int16_bytes)
    pcm = b"".join(pcm_parts)
    if not pcm:
        raise RuntimeError("Piper produced no audio.")
    wav_path = out.with_suffix(".wav")
    with wave.open(str(wav_path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    with wave.open(str(wav_path), "rb") as w:
        pcm = w.readframes(w.getnframes())
    enc = lameenc.Encoder()
    enc.set_bit_rate(64)
    enc.set_in_sample_rate(rate)
    enc.set_channels(1)
    enc.set_quality(5)
    out.write_bytes(enc.encode(pcm) + enc.flush())
    wav_path.unlink(missing_ok=True)
    return out


def speak_to_mp3(text: str, out_path: str | Path, voice: str | None = None) -> Path:
    """Text → MP3 file. Tries edge-tts (natural), falls back to offline Piper."""
    clean = " ".join((text or "").split())
    if not clean:
        raise RuntimeError("Nothing to speak.")
    if len(clean) > 2000:
        clean = clean[:2000] + "…"
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    try:
        import asyncio
        import edge_tts
    except Exception:
        edge_tts = None
    if edge_tts is not None:
        log.info("Synthesizing speech (edge-tts) voice=%s chars=%d", voice or tts_voice(), len(clean))

        async def _run() -> None:
            await edge_tts.Communicate(clean, voice or tts_voice()).save(str(out))

        try:
            asyncio.run(_run())
            log.info("Voice reply saved (edge-tts): %s", out)
            return out
        except Exception as e:
            log.warning("edge-tts failed (%s) — falling back to offline Piper", type(e).__name__)
    else:
        log.info("edge-tts not installed — using offline Piper")

    log.info("Synthesizing speech (piper offline) chars=%d", len(clean))
    try:
        return _speak_piper(clean, out)
    except Exception as e:
        log.error("Piper TTS failed: %s", e)
        raise RuntimeError(f"Could not synthesize voice reply: {e}")
