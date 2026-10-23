"""Photo analysis via a local Ollama vision model.

Default model: `moondream` (~1.7 GB, fast on 4 GB VRAM laptops).
Override: ROXI_VISION_MODEL in .env (e.g. llava — only if you have VRAM).

This is the ONE justified extra download: none of the preinstalled text
models can see images. ~1.7 GB one-time pull: `ollama pull moondream`.
"""
from __future__ import annotations

import base64
import os
from pathlib import Path

import requests

from app.core.config import settings
from app.core.logger import get_logger

log = get_logger("integrations.vision")


def vision_model() -> str:
    return os.getenv("ROXI_VISION_MODEL", "moondream").strip() or "moondream"


def is_available() -> bool:
    try:
        r = requests.get(f"{settings.ollama_host}/api/tags", timeout=5)
        names = [m.get("name", "") for m in r.json().get("models", [])]
        want = vision_model()
        return any(n == want or n.startswith(want + ":") for n in names)
    except Exception:
        return False


def describe_image(path: str | Path, question: str = "") -> str:
    """Describe what's in a photo. Returns plain text (or honest error)."""
    p = Path(path)
    if not p.is_file():
        return "ERROR: image file not found."
    if p.stat().st_size > 15 * 1024 * 1024:
        return "ERROR: image too large (>15 MB)."
    model = vision_model()
    if not is_available():
        return (f"Vision model '{model}' is not installed. Run `ollama pull {model}` "
                "once, then send the photo again.")
    try:
        b64 = base64.b64encode(p.read_bytes()).decode()
    except Exception as e:
        return f"ERROR reading image: {e}"
    prompt = (question.strip() or
              "Describe this photo in detail: main objects, people, animals, text visible, "
              "setting, colors. Then list what is clearly NOT in the photo if asked.")
    try:
        r = requests.post(f"{settings.ollama_host}/api/generate",
                          json={"model": model, "prompt": prompt,
                                "images": [b64], "stream": False},
                          timeout=180)
        r.raise_for_status()
        text = (r.json().get("response") or "").strip()
        if not text:
            return "ERROR: vision model returned nothing."
        log.info("Vision described %s chars=%d", p.name, len(text))
        return text
    except Exception as e:
        log.error("Vision failed: %s", e)
        return f"ERROR analyzing photo: {e}"
