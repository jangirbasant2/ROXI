"""Video analysis — audio transcript + sampled frames + combined summary.

ffmpeg (present) extracts audio → whisper transcribes; up to 3 frames
(1 per ~30s) → moondream describes; text model combines into notes with
timestamps where available. Honest fallback if ffmpeg/whisper missing.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from app.core.logger import get_logger

log = get_logger("media.video")

MAX_FRAMES = 3


def has_ffmpeg() -> bool:
    return shutil.which("ffmpeg") is not None


def analyze_video(path: str | Path, question: str = "") -> str:
    p = Path(path)
    if not p.is_file():
        return "ERROR: video file not found."
    if not has_ffmpeg():
        return ("ERROR: ffmpeg not found — video analysis needs it. "
                "Install: winget install Gyan.FFmpeg")
    from app.core.config import PROJECT_ROOT
    from app.integrations import vision as vision_mod
    from app.integrations import voice as voice_mod
    work = PROJECT_ROOT / "data" / "media" / f"vid_{p.stem[:20]}"
    work.mkdir(parents=True, exist_ok=True)
    try:
        dur = _duration(p)
        audio = work / "audio.mp3"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(p),
                        "-vn", "-ac", "1", "-ar", "16000", str(audio)],
                       timeout=300, check=True)
        transcript = voice_mod.transcribe_file(audio, language="hi")
    except Exception as e:
        return f"ERROR extracting/transcribing audio: {e}"
    frames_desc = []
    try:
        for i in range(min(MAX_FRAMES, max(int(dur // 30) + 1, 1))):
            ts = int(i * (dur / max(min(MAX_FRAMES, max(int(dur // 30) + 1, 1)), 1)))
            jpg = work / f"f{i}.jpg"
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", str(ts),
                            "-i", str(p), "-frames:v", "1", str(jpg)],
                           timeout=60, check=True)
            frames_desc.append(f"[{ts // 60}:{ts % 60:02d}] " +
                               vision_mod.describe_image(jpg, "Describe this lecture frame briefly."))
    except Exception as e:
        log.warning("Frame analysis partial: %s", e)
    return (f"VIDEO: {p.name} (~{int(dur // 60)} min)\n\n"
            f"TRANSCRIPT:\n{transcript[:6000]}\n\n"
            f"FRAMES:\n" + "\n".join(frames_desc[:3]) +
            (f"\n\nQUESTION: {question}" if question else ""))


def _duration(p: Path) -> float:
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(p)],
            capture_output=True, text=True, timeout=30)
        return max(float(out.stdout.strip()), 1)
    except Exception:
        return 60.0
