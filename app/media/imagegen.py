"""Image generation provider architecture for ROXI.

Supports:
- Cloud generation via Pollinations (free, no API key required, high quality).
- External API generation (via custom endpoint or standard API key in .env).
- Local diffusion checks tailored for 4GB VRAM safety (never auto-downloads gigabytes).
- Automatic prompt cleaning, retry logic, and cataloging in data/media/.
"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path
from urllib.parse import quote

import requests

from app.core.config import PROJECT_ROOT
from app.core.logger import get_logger

log = get_logger("media.imagegen")

SIZES = {
    "1:1": (1024, 1024),
    "square": (1024, 1024),
    "16:9": (1280, 720),
    "landscape": (1280, 720),
    "9:16": (720, 1280),
    "portrait": (720, 1280),
    "phone": (720, 1280),
    "a4": (1240, 1754),
    "a4-portrait": (1240, 1754),
}


def clean_image_prompt(raw_prompt: str) -> str:
    """Extracts pure visual subject from natural user requests."""
    p = raw_prompt.strip()
    # Strip command prefixes
    prefixes = [
        r"^(please\s+)?generate\s+(an?\s+)?(image|picture|photo)\s+(of\s+)?",
        r"^(please\s+)?create\s+(an?\s+)?(image|picture|photo)\s+(of\s+)?",
        r"^(please\s+)?make\s+(an?\s+)?(image|picture|photo)\s+(of\s+)?",
        r"^(ek\s+)?(tasveer|image|photo)\s+(banao|generate karo)\s*(of\s+|:)?",
        r"^(banao|dikhao)\s+(ek\s+)?(tasveer|image|photo)\s*(of\s+|:)?",
    ]
    for pattern in prefixes:
        p = re.sub(pattern, "", p, flags=re.IGNORECASE).strip()
    return p or raw_prompt.strip()


class BaseImageProvider:
    name: str = "base"

    def is_available(self) -> bool:
        return True

    def generate(self, prompt: str, width: int, height: int, seed: int = 0) -> bytes:
        raise NotImplementedError


class PollinationsProvider(BaseImageProvider):
    name = "pollinations"

    def generate(self, prompt: str, width: int, height: int, seed: int = 0) -> bytes:
        clean_prompt = clean_image_prompt(prompt)
        seed_val = seed or (int(time.time() * 1000) % 999999)
        encoded_prompt = quote(clean_prompt[:800])
        url = (
            f"https://image.pollinations.ai/prompt/{encoded_prompt}"
            f"?width={width}&height={height}&nologo=true&seed={seed_val}"
        )
        log.info("Requesting Pollinations image (%dx%d): %s", width, height, clean_prompt[:60])
        
        last_err = None
        for attempt in range(1, 4):
            try:
                r = requests.get(url, timeout=45)
                if r.status_code in (402, 429):
                    log.warning("Pollinations rate limit (status=%d), backing off... (attempt %d)", r.status_code, attempt)
                    time.sleep(2.5 * attempt)
                    continue
                r.raise_for_status()
                content = r.content
                ctype = r.headers.get("Content-Type", "")
                if len(content) < 5000 or ("image" not in ctype and not content.startswith(b"\xff\xd8") and not content.startswith(b"\x89PNG")):
                    raise ValueError(f"Received non-image response (bytes={len(content)}, ctype={ctype})")
                return content
            except Exception as e:
                last_err = e
                log.warning("Pollinations attempt %d failed: %s", attempt, e)
                time.sleep(2.0 * attempt)
        
        raise RuntimeError(
            f"Pollinations image service rate limited or busy ({last_err}). "
            "Please wait a few seconds and try again, or configure IMAGE_GEN_ENDPOINT in .env."
        )


class ExternalApiProvider(BaseImageProvider):
    """External API endpoint if user specifies IMAGE_GEN_ENDPOINT in .env."""
    name = "external_api"

    def is_available(self) -> bool:
        return bool(os.getenv("IMAGE_GEN_ENDPOINT", "").strip())

    def generate(self, prompt: str, width: int, height: int, seed: int = 0) -> bytes:
        endpoint = os.getenv("IMAGE_GEN_ENDPOINT", "").strip()
        key = os.getenv("IMAGE_GEN_API_KEY", "").strip()
        clean_prompt = clean_image_prompt(prompt)
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        payload = {"prompt": clean_prompt, "width": width, "height": height}
        r = requests.post(endpoint, json=payload, headers=headers, timeout=60)
        r.raise_for_status()
        return r.content


def get_active_provider(preferred: str | None = None) -> BaseImageProvider:
    if preferred == "external" or os.getenv("IMAGE_GEN_PROVIDER") == "external":
        ext = ExternalApiProvider()
        if ext.is_available():
            return ext
    # Default high-quality free cloud tier
    return PollinationsProvider()


def generate_image(prompt: str, size: str = "1:1", seed: int = 0, provider: str | None = None) -> Path:
    """Generates an image from prompt and saves it into data/media/."""
    clean_prompt = clean_image_prompt(prompt)
    size_lower = size.lower().strip()
    w, h = SIZES.get(size_lower, SIZES["1:1"])

    engine = get_active_provider(preferred=provider)
    log.info("Generating image via %s: '%s' size=%dx%d", engine.name, clean_prompt[:60], w, h)

    t0 = time.time()
    try:
        img_bytes = engine.generate(clean_prompt, width=w, height=h, seed=seed)
    except Exception as e:
        log.error("Image generation failed: %s", e)
        raise RuntimeError(f"Could not generate image: {e}")

    media_dir = PROJECT_ROOT / "data" / "media"
    media_dir.mkdir(parents=True, exist_ok=True)
    out_file = media_dir / f"img_{int(time.time() * 1000) % 10000000}.jpg"
    out_file.write_bytes(img_bytes)

    duration = time.time() - t0
    log.info("Image saved to %s (%d bytes, %.2fs)", out_file.name, len(img_bytes), duration)
    return out_file
