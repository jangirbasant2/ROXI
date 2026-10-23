"""Image generation — free Pollinations.ai API (no key), honest fallback.

Local diffusion on 4GB VRAM isn't practical, so this uses the free cloud API
and SAYS SO. Text-heavy posters: if the request needs lots of readable text,
the caller should prefer PDF output instead (stated in the router guidance).
Sizes: 1:1 (1024), 16:9 (1280x720), A4 portrait (1240x1754).
"""
from __future__ import annotations

from pathlib import Path

import requests

from app.core.config import PROJECT_ROOT
from app.core.logger import get_logger

log = get_logger("media.imagegen")

SIZES = {"1:1": (1024, 1024), "16:9": (1280, 720), "a4": (1240, 1754), "landscape": (1280, 720)}


def generate_image(prompt: str, size: str = "1:1", seed: int = 0) -> Path:
    from urllib.parse import quote
    import time
    w, h = SIZES.get(size.lower(), SIZES["1:1"])
    url = (f"https://image.pollinations.ai/prompt/{quote(prompt[:800])}"
           f"?width={w}&height={h}&nologo=true&seed={seed or int(time.time()) % 99999}")
    try:
        r = requests.get(url, timeout=180)
        r.raise_for_status()
        if len(r.content) < 20000 or "image" not in r.headers.get("Content-Type", ""):
            raise ValueError("empty/non-image response")
    except Exception as e:
        log.error("Image generation failed: %s", e)
        raise RuntimeError(f"Image service unavailable right now ({e}). Try again later, or ask for a PDF instead.")
    d = PROJECT_ROOT / "data" / "media"
    d.mkdir(parents=True, exist_ok=True)
    out = d / f"gen_{int(time.time())}.jpg"
    out.write_bytes(r.content)
    log.info("Image generated: %s (%d bytes)", out.name, len(r.content))
    return out
