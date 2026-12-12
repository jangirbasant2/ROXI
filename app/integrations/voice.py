"""Voice pipeline — speech-to-text in, text-to-speech out.

- STT: faster-whisper, cached in memory (model ROXI_STT_MODEL, default "base").
  Uses singleton caching so latency drops from 25s cold load to <2s warm transcription.
- TTS: edge-tts (>=7.3.0) with natural voices for Hindi (hi-IN-SwaraNeural)
  and Indian English (en-IN-NeerjaNeural), with text sanitization, rate control (-4%),
  and high-bitrate MP3 generation.
- Piper offline fallback with 128 kbps MP3 quality.
"""
from __future__ import annotations

import asyncio
import os
import re
import threading
import time
from pathlib import Path

from app.core.logger import get_logger

log = get_logger("integrations.voice")

_WHISPER_LOCK = threading.Lock()
_WHISPER_INSTANCE = None
_WHISPER_MODEL_NAME = None


def stt_model() -> str:
    return os.getenv("ROXI_STT_MODEL", "base").strip() or "base"


def tts_voice() -> str:
    return os.getenv("ROXI_TTS_VOICE", "hi-IN-SwaraNeural").strip() or "hi-IN-SwaraNeural"


def clean_text_for_speech(text: str) -> str:
    """Sanitizes text for speech synthesis so neural voices speak clearly and naturally."""
    if not text:
        return ""
    # Remove code blocks
    t = re.sub(r"```[\s\S]*?```", " [code snippet] ", text)
    # Remove inline code backticks
    t = re.sub(r"`([^`]+)`", r"\1", t)
    # Remove URLs
    t = re.sub(r"https?://\S+", " link ", t)
    # Remove markdown headers and formatting markers
    t = re.sub(r"#{1,6}\s*", "", t)
    t = re.sub(r"[*_~]{1,3}", "", t)
    t = re.sub(r"^\s*[-*+]\s+", "", t, flags=re.MULTILINE)
    t = re.sub(r"^\s*\d+[.)]\s+", "", t, flags=re.MULTILINE)
    # Expand tech terms & abbreviations for natural pronunciation
    t = re.sub(r"\bAI\b", "A.I.", t)
    t = re.sub(r"\bOllama\b", "Oh-lama", t)
    t = re.sub(r"\be\.g\.", "for example", t)
    t = re.sub(r"\bi\.e\.", "that is", t)
    t = re.sub(r"\betc\.", "etcetera", t)
    t = re.sub(r"&", " and ", t)
    t = re.sub(r"%", " percent ", t)
    # Strip emojis and non-speech symbols while preserving letters, numbers, punctuation & Devanagari
    clean_chars = [c for c in t if c.isalnum() or c.isspace() or c in ".,!?:;-\"'।॥"]
    t = "".join(clean_chars)
    return " ".join(t.split())


def detect_voice_for_text(text: str, override: str | None = None) -> str:
    """Intelligently detects whether text is Hindi/Hinglish or English and assigns the ideal voice."""
    if override:
        return override

    env_voice = os.getenv("ROXI_TTS_VOICE", "").strip()
    if env_voice and env_voice != "hi-IN-SwaraNeural":
        return env_voice

    has_devanagari = any("\u0900" <= ch <= "\u097F" for ch in text)
    hindi_keywords = {
        "aap", "kya", "hai", "hain", "kaise", "karo", "batao", "nahi",
        "mera", "meri", "yeh", "woh", "accha", "shukriya", "namaste",
        "bhi", "kar", "sakte", "liye", "hoon", "dost", "samajh", "theek",
    }
    words = set(re.findall(r"\b[a-z]+\b", text.lower()))
    if has_devanagari or len(words.intersection(hindi_keywords)) >= 2:
        return "hi-IN-SwaraNeural"
    return "en-IN-NeerjaNeural"


def extract_first_sentence(text: str) -> tuple[str, str]:
    """Splits into (first_sentence, remainder) to support streaming voice replies."""
    m = re.search(r"([.!?।\n])\s+", text)
    if m:
        idx = m.end()
        return text[:idx].strip(), text[idx:].strip()
    return text.strip(), ""


def _can_use_cuda_whisper() -> bool:
    """Verify both CTranslate2 CUDA device availability and cuBLAS runtime DLL."""
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() <= 0:
            return False
    except Exception:
        return False
    if os.name == "nt":
        import ctypes
        for dll_name in ("cublas64_12.dll", "cublasLt64_12.dll"):
            try:
                ctypes.WinDLL(dll_name)
            except OSError:
                log.warning("CUDA STT disabled because %s could not be loaded; using CPU int8.", dll_name)
                return False
    return True


def get_whisper_model(force_cpu: bool = False):
    """Returns singleton WhisperModel instance, avoiding expensive 20s+ re-loads."""
    global _WHISPER_INSTANCE, _WHISPER_MODEL_NAME
    req = stt_model()
    with _WHISPER_LOCK:
        if not force_cpu and _WHISPER_INSTANCE is not None and _WHISPER_MODEL_NAME == req:
            return _WHISPER_INSTANCE
        try:
            from faster_whisper import WhisperModel
        except Exception:
            raise RuntimeError("Voice input needs: pip install faster-whisper")

        device = "cpu" if force_cpu else ("cuda" if _can_use_cuda_whisper() else "cpu")
        compute_type = "float16" if device == "cuda" else "int8"

        log.info("Loading WhisperModel '%s' on %s (%s)...", req, device, compute_type)
        t0 = time.time()
        try:
            _WHISPER_INSTANCE = WhisperModel(req, device=device, compute_type=compute_type)
        except Exception as exc:
            if device == "cuda":
                log.warning("CUDA WhisperModel load failed (%s); falling back to CPU int8.", exc)
                _WHISPER_INSTANCE = WhisperModel(req, device="cpu", compute_type="int8")
            else:
                raise
        _WHISPER_MODEL_NAME = req
        log.info("WhisperModel '%s' loaded in %.2fs", req, time.time() - t0)
        return _WHISPER_INSTANCE


def transcribe_file(path: str | Path, language: str | None = None, beam_size: int = 1) -> str:
    """Speech → text. Uses cached Whisper model with greedy/low beam for conversational speed."""
    p = str(path)
    log.info("Transcribing %s with faster-whisper/%s (beam=%d)", Path(p).name, stt_model(), beam_size)
    t0 = time.time()
    try:
        model = get_whisper_model()
        try:
            segments, info = model.transcribe(p, language=language, beam_size=beam_size)
            text = " ".join(s.text.strip() for s in segments).strip()
            if not text and language is not None:
                # retry with auto-detect if initial language assumption was empty
                segments, info = model.transcribe(p, beam_size=beam_size)
                text = " ".join(s.text.strip() for s in segments).strip()
        except Exception as transcribe_err:
            err_msg = str(transcribe_err).lower()
            if any(tok in err_msg for tok in ("cublas", "cuda", "cudnn", "curand")):
                log.warning("Whisper CUDA inference failed (%s); reloading CPU int8 model.", transcribe_err)
                model = get_whisper_model(force_cpu=True)
                segments, info = model.transcribe(p, language=language, beam_size=beam_size)
                text = " ".join(s.text.strip() for s in segments).strip()
                if not text and language is not None:
                    segments, info = model.transcribe(p, beam_size=beam_size)
                    text = " ".join(s.text.strip() for s in segments).strip()
            else:
                raise
        elapsed = time.time() - t0
        log.info("Transcribed (%s, %.1fs audio) chars=%d in %.2fs",
                 info.language, info.duration, len(text), elapsed)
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
    # High-quality 128 kbps MP3 encoding
    enc.set_bit_rate(128)
    enc.set_in_sample_rate(rate)
    enc.set_channels(1)
    enc.set_quality(2)
    out.write_bytes(enc.encode(pcm) + enc.flush())
    wav_path.unlink(missing_ok=True)
    return out


def speak_to_mp3(text: str, out_path: str | Path, voice: str | None = None, rate: str = "-4%", pitch: str = "+0Hz", volume: str = "+0%") -> Path:
    """Text → high-quality MP3 file. Sanitizes text, auto-selects voice, uses edge-tts with Piper fallback."""
    clean = clean_text_for_speech(text)
    if not clean:
        clean = "Main sun raha hoon."
    if len(clean) > 2000:
        clean = clean[:2000] + "…"
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    chosen_voice = detect_voice_for_text(clean, voice)

    try:
        import edge_tts
    except Exception:
        edge_tts = None

    if edge_tts is not None:
        log.info("Synthesizing speech (edge-tts) voice=%s chars=%d rate=%s pitch=%s", chosen_voice, len(clean), rate, pitch)
        t0 = time.time()

        async def _run() -> None:
            communicate = edge_tts.Communicate(clean, chosen_voice, rate=rate, pitch=pitch, volume=volume)
            await communicate.save(str(out))

        try:
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = None

            if loop and loop.is_running():
                # Running loop exists; execute in separate worker thread to prevent event loop collision
                import concurrent.futures
                with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                    pool.submit(lambda: asyncio.run(_run())).result(timeout=45)
            else:
                asyncio.run(_run())

            log.info("Voice reply saved in %.2fs (edge-tts): %s", time.time() - t0, out.name)
            return out
        except Exception as e:
            log.warning("edge-tts failed (%s: %s) — falling back to offline Piper", type(e).__name__, e)

    log.info("Synthesizing speech (piper offline) chars=%d", len(clean))
    try:
        return _speak_piper(clean, out)
    except Exception as e:
        log.error("Piper TTS failed: %s", e)
        raise RuntimeError(f"Could not synthesize voice reply: {e}")
